"""On-disk cache for the paid calls — free-tier quota is the scarcest resource here.

Tavily gives 1,000 credits/month and Gemini ~1,000 requests/day, both with a per-minute
cap. A divergent research tool re-asks the same question constantly (the user reruns a
branch, a test exercises the live path, two sessions chase the same intent), so an
unguarded live mode burns a month of credits in an afternoon. This module puts a sqlite
file in front of those calls.

Three properties matter more than hit rate:

- **It cannot break a request.** Every sqlite error — read-only filesystem, locked
  database, corrupt file, missing parent dir — degrades to a cache miss. A caching layer
  that can 500 a request is worse than no caching layer. Only `make_key()` can raise, and
  only on params that are not JSON-serializable, which is a caller bug.
- **It cannot freeze a safety verdict.** `wrap_search()` sits *below*
  `LiveResearchProvider`, caching the raw `search_fn` payload pre-scan. Caching
  ResearchSource/EvidenceCard objects instead would pin `safety.scan()` and
  `analysis.score_source()` results for the whole TTL, so content that today's scanner
  calls clean stays clean for 7 days after safety.py gains a new signature — inverting the
  threat-model T1 guarantee. `wrap_search()` is the only sanctioned integration point.
- **It cannot leak what was researched.** Only the sha256 of (namespace, query, params) is
  stored; there is no raw-query column. The file still holds retrieved *content* in the
  clear and sits outside `Store.delete_project()`'s cascade, so `clear()` is the
  user-facing forget lever and the file must stay out of git.

Zero installs: stdlib sqlite3 only. The zero-dependency path runs on Python 3.9 / sqlite
3.35, so no STRICT tables, no `connect(autocommit=...)`, and PEP 604 unions stay inside
annotations behind the `__future__` import.

Cloud Run note: the container filesystem is tmpfs, so the cache would live in container
RAM, die on every cold start, and never be shared between instances — the savings mostly
evaporate while the memory bill grows. Point RESEARCH_CACHE_PATH at a mounted volume or
set RESEARCH_CACHE_DISABLED=1 there and treat this as a local-development optimization.
"""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

DEFAULT_TTL_SECONDS: int = 7 * 24 * 3600          # 7 days
NS_SEARCH: str = "search"                          # value = list[dict{title,url,text}]
NS_SYNTHESIS: str = "synthesis"                    # value = dict{text,model,finish_reason}

_PATH_ENV = "RESEARCH_CACHE_PATH"
_DISABLE_ENV = "RESEARCH_CACHE_DISABLED"
_DEFAULT_FILE = Path(__file__).resolve().parents[1] / ".research_cache.db"

# TTL is the only eviction policy, and a long-lived server would otherwise never sweep.
# Purging every Nth write keeps the file bounded without a background thread. (sqlite
# still needs VACUUM to hand freed pages back to the filesystem.)
_PURGE_EVERY = 50

_DDL = """
CREATE TABLE IF NOT EXISTS rg_cache (
  key        TEXT PRIMARY KEY,
  namespace  TEXT NOT NULL,
  value      TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rg_cache_expires ON rg_cache(expires_at);
CREATE INDEX IF NOT EXISTS ix_rg_cache_ns      ON rg_cache(namespace);
"""

_UPSERT = (
    "INSERT INTO rg_cache(key,namespace,value,created_at,expires_at) VALUES(?,?,?,?,?) "
    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
    "created_at=excluded.created_at, expires_at=excluded.expires_at"
)

_LOCK = threading.Lock()
_READY: set = set()          # cache-file paths whose DDL has already run this process
_BROKEN: bool = False        # sticky: one failed open disables the cache for the process
_HITS = _MISSES = _ERRORS = _WRITES = _PUTS_SINCE_PURGE = 0


def enabled() -> bool:
    """On by default — inverted from `db.enabled()`, because a quota guard nobody opts
    into guards nobody's quota."""
    return os.environ.get(_DISABLE_ENV) != "1"


def cache_path() -> Path:
    """Read per call, never memoized at import, so conftest can monkeypatch it to a
    tmpdir before the first use."""
    raw = os.environ.get(_PATH_ENV)
    return Path(raw) if raw else _DEFAULT_FILE


def make_key(namespace: str, query: str, params: Optional[dict] = None) -> str:
    """sha256 of (namespace, whitespace-collapsed query, params).

    Not lowercased: casefolding an LLM prompt changes its meaning. The cost is that
    'Cloud Security' and 'cloud security' are separate entries. `params` must carry every
    input that changes the upstream response — max_results/search_depth for Tavily,
    model/temperature/system_prompt_sha256 for synthesis — or a prompt edit silently
    serves a stale generation. Keep `params` JSON-native: anything else falls through to
    `str()`, and a repr carrying a memory address does not key stably between calls.
    """
    payload = json.dumps([namespace, " ".join(query.split()), params or {}],
                         sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get(namespace: str, query: str, params: Optional[dict] = None) -> Optional[Any]:
    """Cached value, or None on miss/expiry/disabled/broken/corrupt. Never raises."""
    global _HITS, _MISSES, _ERRORS
    key = _safe_key(namespace, query, params)
    if key is None:
        return None
    conn = _connect()
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT value FROM rg_cache WHERE key=? AND (expires_at=0 OR expires_at>?)",
            (key, time.time())).fetchone()
        if row is None:
            _MISSES += 1
            return None
        try:
            value = json.loads(row[0])
        except ValueError:
            # Truncated or hand-edited payload: drop it so the next call re-fetches.
            conn.execute("DELETE FROM rg_cache WHERE key=?", (key,))
            conn.commit()
            _MISSES += 1
            return None
        _HITS += 1
        return value
    except (sqlite3.Error, OSError):
        _ERRORS += 1
        return None
    finally:
        _close(conn)


def put(namespace: str, query: str, value: Any, params: Optional[dict] = None,
        ttl: int = DEFAULT_TTL_SECONDS) -> None:
    """Store a value. `ttl <= 0` means never expire. No-op when disabled or broken.

    Only successful (200-level) payloads belong here. Persisting a 429 or 5xx would pin
    the failure for the whole TTL — exactly when the quota comes back next month.
    """
    global _WRITES, _ERRORS, _PUTS_SINCE_PURGE
    key = _safe_key(namespace, query, params)
    if key is None:
        return
    try:
        # No `default=` here, unlike make_key: stringifying part of a payload would store
        # something that comes back a different shape than it went in. Better not cached.
        blob = json.dumps(value)
    except (TypeError, ValueError):
        return
    conn = _connect()
    if conn is None:
        return
    now = time.time()
    try:
        conn.execute(_UPSERT, (key, namespace, blob, now, 0.0 if ttl <= 0 else now + ttl))
        conn.commit()
        _WRITES += 1
        _PUTS_SINCE_PURGE += 1
        if _PUTS_SINCE_PURGE >= _PURGE_EVERY:
            _PUTS_SINCE_PURGE = 0
            _purge(conn)
    except (sqlite3.Error, OSError):
        _ERRORS += 1
    finally:
        _close(conn)


def get_or_call(namespace: str, query: str, fn: Callable[[], Any],
                params: Optional[dict] = None, ttl: int = DEFAULT_TTL_SECONDS,
                cache_empty: bool = False) -> Any:
    """Return the cached value, else call `fn()` and cache what it returns.

    Exceptions from `fn` propagate untouched and are never cached. Falsy results are
    returned but not stored unless `cache_empty=True`: a caller that swallows a Tavily 429
    into `[]` would otherwise suppress every real search for that query for a week. The
    inverse cost is real — a genuinely empty result set is re-fetched, and re-billed,
    every time.
    """
    hit = get(namespace, query, params)
    if hit is not None:
        return hit
    value = fn()
    if value or cache_empty:
        put(namespace, query, value, params=params, ttl=ttl)
    return value


def wrap_search(search_fn: Callable[[str], list], ttl: int = DEFAULT_TTL_SECONDS,
                namespace: str = NS_SEARCH,
                params: Optional[dict] = None) -> Callable[[str], list]:
    """Wrap a `search_fn(query) -> [{title,url,text}]` in the cache, same signature out.

    Drops into the live wiring with no provider change:
        LiveResearchProvider(research_cache.wrap_search(tavily_search))
    Wrapping here caches the raw pre-scan payload, so `safety.scan()` and
    `analysis.score_source()` still run on every retrieval. `params` should describe the
    search settings the wrapped fn uses (max_results, search_depth, include_domains…),
    since two differently-configured searches for one query are different results.

    The wrapped callable's identity is folded into the key automatically, so two wrapped
    backends never serve each other's results even if the caller forgets `params` —
    correctness should not depend on remembering an optional argument.
    """
    fn_id = "%s.%s" % (getattr(search_fn, "__module__", ""),
                       getattr(search_fn, "__qualname__", repr(search_fn)))
    key_params = dict(params or {})
    key_params.setdefault("__fn__", fn_id)

    def cached_search(query: str) -> list:
        return get_or_call(namespace, query, lambda: search_fn(query),
                           params=key_params, ttl=ttl)

    cached_search.__name__ = getattr(search_fn, "__name__", "cached_search")
    cached_search.__doc__ = getattr(search_fn, "__doc__", None)
    return cached_search


def purge_expired() -> int:
    """Delete expired rows; returns how many. 0 when disabled or broken."""
    conn = _connect()
    if conn is None:
        return 0
    try:
        return _purge(conn)
    finally:
        _close(conn)


def clear(namespace: Optional[str] = None) -> int:
    """Delete one namespace, or everything. The user-facing 'forget my research' lever —
    nothing else in the deletion path reaches this file."""
    conn = _connect()
    if conn is None:
        return 0
    try:
        if namespace is None:
            cur = conn.execute("DELETE FROM rg_cache")
        else:
            cur = conn.execute("DELETE FROM rg_cache WHERE namespace=?", (namespace,))
        conn.commit()
        return max(cur.rowcount, 0)
    except (sqlite3.Error, OSError):
        return 0
    finally:
        _close(conn)


def stats() -> dict:
    """Counts and sizes only — no query text, no keys. Safe to expose at /config.

    Hit/miss/error/write counters are per process and reset on restart; they are the only
    way to tell a working cache from an expensively pointless one. `broken` separates "the
    operator turned it off" from "it died and every search now bills the API" — both of
    which report `enabled: False`, and only one of which is a problem.
    """
    base = {"enabled": enabled() and not _BROKEN, "broken": _BROKEN, "path": None,
            "entries": 0, "expired": 0, "namespaces": {}, "bytes": 0,
            "hits": _HITS, "misses": _MISSES, "errors": _ERRORS, "writes": _WRITES}
    conn = _connect()
    if conn is None:
        return base
    try:
        now = time.time()
        base["path"] = str(cache_path())
        base["entries"] = conn.execute("SELECT COUNT(*) FROM rg_cache").fetchone()[0]
        base["expired"] = conn.execute(
            "SELECT COUNT(*) FROM rg_cache WHERE expires_at!=0 AND expires_at<=?",
            (now,)).fetchone()[0]
        base["namespaces"] = {ns: n for ns, n in conn.execute(
            "SELECT namespace, COUNT(*) FROM rg_cache GROUP BY namespace")}
        base["bytes"] = _file_bytes()
    except (sqlite3.Error, OSError):
        pass
    finally:
        _close(conn)
    return base


def _safe_key(namespace: str, query: str, params: Optional[dict]) -> Optional[str]:
    # Non-serializable params mean no stable key, so there is nothing to cache under.
    # Callers get a silent bypass rather than an exception out of a caching layer.
    try:
        return make_key(namespace, query, params)
    except (AttributeError, TypeError, ValueError):
        # AttributeError included: make_key calls query.split(), so a non-str query
        # (an int straight off an unvalidated query parameter) would otherwise raise
        # out of a function documented as never raising, turning the cache into a 500.
        return None


def _connect() -> Optional[sqlite3.Connection]:
    """A fresh short-lived connection per call; the caller closes it. None when the cache
    is disabled or has been marked broken.

    FastAPI runs sync endpoints on an anyio threadpool (~40 threads) and uvicorn may run
    several workers, so one shared connection would need `check_same_thread=False` plus a
    module lock held across every statement. Opening per call costs microseconds against a
    local file, removes that whole class of bug, and lets sqlite's own WAL locking do the
    serializing it was going to do anyway.
    """
    global _BROKEN, _ERRORS
    if _BROKEN or not enabled():
        return None
    path = cache_path()
    conn = None
    try:
        # A RESEARCH_CACHE_PATH pointing into a not-yet-existing directory would otherwise
        # raise "unable to open database file", be classed permanent, and kill the cache
        # for the whole process over a missing mkdir.
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=5.0)
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")   # cache data is disposable
        _ensure_schema(conn, str(path))
        return conn
    except (sqlite3.Error, OSError) as exc:
        if conn is not None:
            _close(conn)
        if _transient(exc):
            # Contention, not damage. Marking the cache broken here would let one crowded
            # moment at startup cost the process its cache for good.
            _ERRORS += 1
            return None
        # Unwritable dir, corrupt file, missing parent — all permanent for this process.
        # Retrying per request would turn a broken cache into a per-request stall.
        _BROKEN = True
        return None


def _transient(exc: BaseException) -> bool:
    """True for lock contention, which passes; false for damage, which does not.

    The distinction is the difference between a cache that dips and one that quietly stops
    caching: `_BROKEN` is forever, so only genuinely unusable files may set it.
    """
    return isinstance(exc, sqlite3.OperationalError) and (
        "locked" in str(exc).lower() or "busy" in str(exc).lower())


def _ensure_schema(conn: sqlite3.Connection, path_key: str) -> None:
    """Raises on an unusable file — `_connect()` decides transient vs permanent.

    The DDL runs on EVERY connect, not once per process. Memoizing it looked free (every
    statement is IF NOT EXISTS) but meant that if the cache file was deleted or evicted
    mid-process, sqlite would recreate an empty file, the memo would skip the DDL, and
    every later call would raise "no such table: rg_cache" — a permanently dead cache,
    silently. The purge stays memoized; only the DDL is unconditional.
    """
    with _LOCK:
        try:
            conn.execute("PRAGMA journal_mode=WAL")   # multi-worker uvicorn safety
        except sqlite3.Error:
            # Switching journal mode needs an exclusive lock and, unlike ordinary
            # statements, returns BUSY immediately rather than waiting out busy_timeout —
            # so several workers booting against one fresh file will lose this race by
            # design. WAL is a persistent property of the file, so whichever worker wins
            # sets it for all of them; a cache left in rollback-journal mode is slower,
            # not wrong. Never fail the open over it.
            pass
        conn.executescript(_DDL)
        conn.commit()
        first_open = path_key not in _READY
        _READY.add(path_key)
    if first_open:                 # sweeping expired rows once per process is enough
        _purge(conn)


def _purge(conn: sqlite3.Connection) -> int:
    try:
        cur = conn.execute(
            "DELETE FROM rg_cache WHERE expires_at!=0 AND expires_at<=?", (time.time(),))
        conn.commit()
        return max(cur.rowcount, 0)
    except (sqlite3.Error, OSError):
        return 0


def _file_bytes() -> int:
    total = 0
    base = cache_path()
    for p in (base, Path(str(base) + "-wal")):
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return total


def _close(conn: sqlite3.Connection) -> None:
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _reset() -> None:
    """Test hook: forget the schema/broken state and zero the counters.

    db.py's module-level `_ENGINE` forced tests/test_persistence_db.py to poke privates
    (`db._ENGINE = None`); this is the same seam, named. Connections are per call, so
    there is nothing to close. Any cache test should monkeypatch RESEARCH_CACHE_PATH to a
    tempfile and call this, and conftest.py should set RESEARCH_CACHE_DISABLED=1 so a
    stray cache file never makes the suite order-dependent.
    """
    global _BROKEN, _HITS, _MISSES, _ERRORS, _WRITES, _PUTS_SINCE_PURGE
    with _LOCK:
        _BROKEN = False
        _READY.clear()
        _HITS = _MISSES = _ERRORS = _WRITES = _PUTS_SINCE_PURGE = 0
