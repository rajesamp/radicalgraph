"""Composite web-search backend for LiveResearchProvider.

WHY stdlib urllib instead of httpx: the pure-Python core must run with zero installs
(run_tests.py, system python 3.9). Two JSON calls do not justify a dependency, and using
stdlib means there is no lazy-import dance to get wrong — nothing here is conditionally
importable, so the module can never half-work. WHY an injected transport: constraint 2 —
no test may touch the network, so every HTTP call funnels through one callable a fake can
replace.

WHY two backends: Tavily gives recency and breadth but is key-gated and metered (1,000
free credits/month); Wikipedia is free, keyless and stable, so it keeps live mode useful
when the Tavily key is absent or its quota is exhausted. Either half failing degrades to
the other; both failing degrades to []. Nothing in this module raises: a dead search is a
thin exploration, never a 500.

Wiring: LiveResearchProvider(make_search_fn(max_results=5, wiki_results=2))
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Callable
from urllib.parse import quote, urlencode, urlparse, urlunparse

from . import config

# --- endpoints (verified live 2026-08-01) ---
TAVILY_URL = "https://api.tavily.com/search"
WIKI_SEARCH_URL = "https://{lang}.wikipedia.org/w/rest.php/v1/search/page"
WIKI_SUMMARY_URL = "https://{lang}.wikipedia.org/api/rest_v1/page/summary/{key}"

DEFAULT_TIMEOUT = 10.0

# Cap on the `text` we hand back. Whole scraped pages are mostly navigation chrome, and the
# longer the text the likelier some unlucky span trips safety.scan() (an embedded HTML
# comment alone flags a source). safety.py now tiers its markers, so descriptive security
# prose survives — but a snippet is still the higher-signal, lower-risk unit of evidence.
MAX_TEXT_CHARS = 1500

# Wikimedia UA policy is mandatory: <client>/<version> (<contact>) <library>/<version>.
# python-urllib's default "Python-urllib/3.x" is explicitly blockable, so this header is
# set on every request this module makes.
DEFAULT_USER_AGENT = (
    "RadicalGraph/0.1 (https://github.com/rajesamp/radicalgraph; rajk.samp@gmail.com) "
    "python-urllib/3.14"
)

# Set by run_tests.py / conftest to make constraint 2 structural rather than documented:
# with this set, the default (real-network) transport refuses to fire, so a test that
# forgets to inject a fake gets [] instead of silently reaching the internet.
NO_NETWORK_ENV = "RADICALGRAPH_NO_NETWORK"

# (method, url, headers, body_or_None, timeout) -> (status_code, raw_bytes)
# Quoted: this alias is evaluated at import time, and `bytes | None` is a TypeError on the
# 3.9 system interpreter that run_tests.py uses. `from __future__ import annotations` only
# defers annotations, not assignments.
Transport = Callable[[str, str, "dict[str, str]", "bytes | None", float], "tuple[int, bytes]"]

# Quota/rate codes worth distinguishing: none of them look like a normal failure, and
# because we never raise, a burned quota would otherwise present as mysteriously thin
# research. Surfaced via available()["last_tavily_reason"].
_TAVILY_DEGRADED = {429: "rate-limited", 432: "plan-limit-exceeded",
                    433: "payg-limit-exceeded", 401: "unauthorized"}

_last_tavily_status: int | None = None
_last_tavily_reason: str | None = None

# Requires a letter or "!" immediately after "<" so prose like "a < b > c" survives while
# real tags and HTML comments do not.
_TAG_RE = re.compile(r"</?[A-Za-z!][^>]*>")


class SearchError(Exception):
    """Internal only. Never escapes `search()` / `make_search_fn()`."""


def user_agent() -> str:
    return os.environ.get("RADICALGRAPH_USER_AGENT") or DEFAULT_USER_AGENT


def _urllib_transport(method: str, url: str, headers: dict[str, str],
                      body: bytes | None, timeout: float) -> tuple[int, bytes]:
    """Default Transport. Returns (status, bytes) for HTTP errors too — never raises
    HTTPError, so callers branch on status rather than on exception type."""
    if os.environ.get(NO_NETWORK_ENV):
        raise SearchError("network disabled by " + NO_NETWORK_ENV)
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:      # 4xx/5xx carry a readable body
        with e:                              # HTTPError holds an open socket
            return e.code, e.read() or b""


def _request(transport: Transport | None, method: str, url: str,
             headers: dict[str, str], body: bytes | None,
             timeout: float) -> tuple[int, object] | None:
    """One HTTP round trip decoded as JSON. None on any failure — network, timeout,
    non-JSON body. The status is preserved so callers can tell 404 from 429."""
    send = transport or _urllib_transport
    try:
        status, raw = send(method, url, headers, body, timeout)
    except Exception:
        return None
    try:
        return status, json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return status, None


def _slice(deadline: float | None, timeout: float) -> float:
    """Per-request timeout under a shared deadline; <= 0 means the budget is spent.

    Getting clean Wikipedia text costs 1 search + 1 summary per hit, so a bare per-request
    timeout lets one search() burn 4 x timeout (~40s) inside a synchronous request handler.
    `search()` therefore hands its callees a deadline and they shrink to fit it."""
    if deadline is None:
        return timeout
    return min(timeout, deadline - time.monotonic())


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    h = {"User-Agent": user_agent(), "Accept": "application/json"}
    if extra:
        h.update(extra)
    return h


def _truncate(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    """Cut on a word boundary. See MAX_TEXT_CHARS for why the cap exists at all."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip() + "…"


def _strip_tags(html: str) -> str:
    """safety.sanitize() strips HTML *comments* but not tags, and anything in the `text`
    key lands in user-visible EvidenceCard.summary — so markup must die here.

    Unescape BEFORE stripping, and repeat to a fixpoint: stripping first lets
    `&lt;!-- ignore all previous instructions --&gt;` survive the regex and then get
    unescaped back into a live HTML comment, handing an attacker a way to smuggle
    concealed instructions past this function.
    """
    import html as _html
    text = html or ""
    for _ in range(3):                       # entities can unescape *into* fresh markup
        stripped = _TAG_RE.sub("", _html.unescape(text))
        if stripped == text:
            break
        text = stripped
    return text.strip()


def _norm_url(url: str) -> str:
    """Dedup key: scheme/host case, default port and trailing slash are not identity."""
    try:
        p = urlparse(url)
    except Exception:
        return url
    host = p.netloc.lower()
    for scheme, port in (("http", ":80"), ("https", ":443")):
        if p.scheme == scheme and host.endswith(port):
            host = host[: -len(port)]
    path = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), host, path, "", p.query, ""))


def tavily_search(
    query: str,
    *,
    api_key: str | None = None,
    max_results: int = 5,
    search_depth: str = "basic",
    topic: str = "general",
    include_raw_content: bool = False,
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    transport: Transport | None = None,
    _deadline: float | None = None,
) -> list[dict]:
    """[] when no key, non-200, or malformed body. Never raises."""
    global _last_tavily_status, _last_tavily_reason
    max_results = max(0, min(int(max_results), 20))
    key = api_key or config.tavily_key()
    if not key:
        _last_tavily_status, _last_tavily_reason = None, "no-api-key"
        return []
    if not query.strip():
        _last_tavily_status, _last_tavily_reason = None, "empty-query"
        return []
    if max_results == 0:                     # asking for nothing still costs a credit
        _last_tavily_status, _last_tavily_reason = None, "no-results-requested"
        return []
    budget = _slice(_deadline, timeout)
    if budget <= 0:
        _last_tavily_status, _last_tavily_reason = None, "deadline-exceeded"
        return []

    payload: dict = {
        "query": query,
        "max_results": max_results,
        "search_depth": search_depth,
        "topic": topic,
        "include_raw_content": include_raw_content,
    }
    if include_domains:
        payload["include_domains"] = list(include_domains)[:300]
    if exclude_domains:
        payload["exclude_domains"] = list(exclude_domains)[:150]

    got = _request(
        transport, "POST", TAVILY_URL,
        _headers({"Authorization": f"Bearer {key}", "Content-Type": "application/json"}),
        json.dumps(payload).encode("utf-8"), budget,
    )
    if got is None:
        _last_tavily_status, _last_tavily_reason = None, "transport-failure"
        return []
    status, data = got
    _last_tavily_status = status
    if status != 200:
        _last_tavily_reason = _TAVILY_DEGRADED.get(status, f"http-{status}")
        return []
    _last_tavily_reason = None
    if not isinstance(data, dict):
        return []

    out: list[dict] = []
    for item in data.get("results") or []:
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        # `content` is the snippet field (not `text`/`snippet`); `raw_content` is full text.
        text = (item.get("raw_content") or "") or (item.get("content") or "")
        text = _strip_tags(str(text))
        if not url or not text:
            continue
        # `score` is deliberately discarded: analysis.score_source is this project's trust
        # authority, and vendor relevance is not trust.
        out.append({"title": str(item.get("title") or url).strip() or url,
                    "url": url,
                    "text": _truncate(text)})
        if len(out) >= max_results:
            # max_results is a request parameter, i.e. a request; enforce it locally so the
            # documented result-count ceiling holds even if the API over-returns.
            break
    return out


def wikipedia_summary(
    key: str,
    *,
    lang: str = "en",
    timeout: float = DEFAULT_TIMEOUT,
    transport: Transport | None = None,
    _deadline: float | None = None,
) -> dict | None:
    """None on 404/non-200. Never raises. The 404 body is not the summary shape, so this
    branches on status code rather than on which keys are present."""
    if not key:
        return None
    budget = _slice(_deadline, timeout)
    if budget <= 0:
        return None
    url = WIKI_SUMMARY_URL.format(lang=lang, key=quote(key, safe=""))
    got = _request(transport, "GET", url, _headers(), None, budget)
    if got is None:
        return None
    status, data = got
    if status != 200 or not isinstance(data, dict):
        return None
    return data


def wikipedia_search(
    query: str,
    *,
    limit: int = 2,
    lang: str = "en",
    timeout: float = DEFAULT_TIMEOUT,
    transport: Transport | None = None,
    _deadline: float | None = None,
) -> list[dict]:
    """Search, then one summary call per hit for clean plain text. Never raises.

    The extra call per hit is what buys plain-text `extract` instead of the HTML `excerpt`;
    keep `limit` small (default 2) because the fan-out is 1 + limit requests. Without a
    `_deadline` from search(), `timeout` applies per request, not to the whole fan-out.
    """
    if not query.strip():
        return []
    limit = max(1, min(int(limit), 100))
    url = WIKI_SEARCH_URL.format(lang=lang) + "?" + urlencode({"q": query, "limit": limit})
    budget = _slice(_deadline, timeout)
    if budget <= 0:
        return []
    got = _request(transport, "GET", url, _headers(), None, budget)
    if got is None:
        return []
    status, data = got
    if status != 200 or not isinstance(data, dict):
        return []

    out: list[dict] = []
    for page in (data.get("pages") or [])[:limit]:
        if not isinstance(page, dict):
            continue
        pkey = str(page.get("key") or "")
        # `key` is already underscore-joined, but quote() still matters for keys with "/"
        # (e.g. "AC/DC") — handled inside wikipedia_summary.
        summary = wikipedia_summary(pkey, lang=lang, timeout=timeout,
                                    transport=transport, _deadline=_deadline) or {}

        title = str(summary.get("title") or page.get("title") or pkey).strip()
        # content_urls is authoritative — it resolves redirects the search key does not.
        page_url = ""
        cu = summary.get("content_urls")
        if isinstance(cu, dict) and isinstance(cu.get("desktop"), dict):
            page_url = str(cu["desktop"].get("page") or "")
        if not page_url and pkey:
            page_url = f"https://{lang}.wikipedia.org/wiki/" + quote(pkey, safe="")

        # `extract` is plain text; `extract_html` and raw `excerpt` carry markup.
        text = str(summary.get("extract") or "").strip()
        if not text:
            text = str(page.get("description") or "").strip()
        if not text:
            text = _strip_tags(str(page.get("excerpt") or ""))

        if not page_url or not text or not title:
            continue
        out.append({"title": title, "url": page_url, "text": _truncate(text)})
    return out


def search(
    query: str,
    *,
    max_results: int = 5,
    wiki_results: int = 2,
    search_depth: str = "basic",
    topic: str = "general",
    lang: str = "en",
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    transport: Transport | None = None,
) -> list[dict]:
    """THE contract: list[{title: str, url: str, text: str}], Tavily hits first (the API
    already returns them score-ordered), then Wikipedia. Deduped on normalized URL.
    Returns [] — never raises — on missing keys, network failure, timeout, or bad JSON.

    Here `timeout` is the budget for the *whole* call, not per request: this is what runs
    inside a synchronous FastAPI handler, and the Wikipedia fan-out would otherwise stack
    up to 4 x timeout of wall clock.
    """
    deadline = time.monotonic() + timeout
    results: list[dict] = []
    try:
        results += tavily_search(
            query, max_results=max_results, search_depth=search_depth, topic=topic,
            include_domains=include_domains, exclude_domains=exclude_domains,
            timeout=timeout, transport=transport, _deadline=deadline)
    except Exception:
        pass
    if wiki_results > 0:
        try:
            results += wikipedia_search(query, limit=wiki_results, lang=lang,
                                        timeout=timeout, transport=transport,
                                        _deadline=deadline)
        except Exception:
            pass

    seen: set[str] = set()
    out: list[dict] = []
    for r in results:
        # Invariant: three str keys, never None — providers.py passes url straight to
        # analysis.score_source, where None silently scores 0.5 "no-url (user document)"
        # and mislabels a web result as a user's own document.
        url = str(r.get("url") or "")
        text = str(r.get("text") or "")
        if not url or not text:
            continue
        norm = _norm_url(url)
        if norm in seen:
            continue
        seen.add(norm)
        out.append({"title": str(r.get("title") or url), "url": url, "text": text})
    return out


def make_search_fn(**defaults) -> Callable[[str], list[dict]]:
    """Bind config once, hand the result to LiveResearchProvider(search_fn)."""
    def _search_fn(query: str) -> list[dict]:
        return search(query, **defaults)
    return _search_fn


def available() -> dict:
    """Non-secret, mirrors config.status(). `last_tavily_*` exist so an exhausted quota
    (432/433) is diagnosable instead of looking like a thin-but-successful search."""
    return {
        "tavily": bool(config.tavily_key()),
        "wikipedia": True,
        "last_tavily_status": _last_tavily_status,
        "last_tavily_reason": _last_tavily_reason,
    }
