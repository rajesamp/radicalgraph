"""Optional Postgres-backed durability for the Store.

Design goal: the pure-Python core (`run_tests.py`, the 38+ existing tests) must keep
running with zero installs, exactly as before. So this module is a no-op — every
function returns immediately — unless the `DATABASE_URL` env var is set. sqlalchemy is
imported lazily inside `_lazy_setup()`, not at module import time, so importing `db.py`
never requires the dependency to be installed.

When `DATABASE_URL` is set (Cloud Run production: a Cloud SQL Postgres instance reached
via the Cloud SQL Auth Proxy / connector), every entity add/mutate is written through to
a single generic table, and `Store._hydrate()` reads it all back on process start — so
state survives a restart/redeploy instead of living only in one process's memory
(clarify.md Q6 / plan.md's "primary database (managed Postgres)" target).

Schema is deliberately a single generic JSON-blob table rather than one table per entity.
The engine/orchestrator layer already treats entities as plain dataclasses serialized via
`models.to_dict()` (see persistence.py's pre-existing snapshot/restore pattern); mirroring
that here means zero risk to the tested engine logic, at the cost of losing SQL-level
querying into individual fields. `owner_id` / `session_id` are pulled out as real indexed
columns specifically so ownership and per-session lookups stay fast.
"""
from __future__ import annotations
import json
import os
from typing import Optional

_ENGINE = None
_METADATA = None
_TABLE = None


def enabled() -> bool:
    return bool(os.environ.get("DATABASE_URL"))


def _lazy_setup():
    global _ENGINE, _METADATA, _TABLE
    if _ENGINE is not None:
        return
    from sqlalchemy import create_engine, MetaData, Table, Column, String, Text, Index
    url = os.environ["DATABASE_URL"]
    _ENGINE = create_engine(url, pool_pre_ping=True, future=True)
    _METADATA = MetaData()
    _TABLE = Table(
        "rg_entities", _METADATA,
        Column("kind", String(64), primary_key=True),
        Column("id", String(64), primary_key=True),
        Column("owner_id", String(128)),
        Column("session_id", String(64)),
        Column("data", Text, nullable=False),
        Column("updated_at", String(32)),
        Index("ix_rg_entities_owner", "owner_id"),
        Index("ix_rg_entities_session", "session_id"),
    )
    _METADATA.create_all(_ENGINE)


def upsert(kind: str, id_: str, data: dict, owner_id: Optional[str] = None,
           session_id: Optional[str] = None) -> None:
    """Write-through upsert. No-op unless DATABASE_URL is set."""
    if not enabled():
        return
    _lazy_setup()
    from sqlalchemy import insert as sa_insert, delete as sa_delete
    from .models import now_iso
    payload = dict(kind=kind, id=id_, owner_id=owner_id, session_id=session_id,
                   data=json.dumps(data), updated_at=now_iso())
    with _ENGINE.begin() as conn:
        if _ENGINE.dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            stmt = pg_insert(_TABLE).values(**payload)
            stmt = stmt.on_conflict_do_update(
                index_elements=["kind", "id"],
                set_={"data": stmt.excluded.data, "owner_id": stmt.excluded.owner_id,
                      "session_id": stmt.excluded.session_id,
                      "updated_at": stmt.excluded.updated_at})
            conn.execute(stmt)
        else:
            # Dev/test fallback dialects (e.g. sqlite) — emulate upsert.
            conn.execute(sa_delete(_TABLE).where(_TABLE.c.kind == kind, _TABLE.c.id == id_))
            conn.execute(sa_insert(_TABLE).values(**payload))


def delete(kind: str, id_: str) -> None:
    if not enabled():
        return
    _lazy_setup()
    from sqlalchemy import delete as sa_delete
    with _ENGINE.begin() as conn:
        conn.execute(sa_delete(_TABLE).where(_TABLE.c.kind == kind, _TABLE.c.id == id_))


def load_all(kind: str) -> list[dict]:
    if not enabled():
        return []
    _lazy_setup()
    from sqlalchemy import select
    with _ENGINE.begin() as conn:
        rows = conn.execute(select(_TABLE).where(_TABLE.c.kind == kind)).fetchall()
    return [json.loads(r.data) for r in rows]


def load_owned(kind: str, owner_id: str) -> list[dict]:
    if not enabled():
        return []
    _lazy_setup()
    from sqlalchemy import select
    with _ENGINE.begin() as conn:
        rows = conn.execute(select(_TABLE).where(_TABLE.c.kind == kind,
                                                  _TABLE.c.owner_id == owner_id)).fetchall()
    return [json.loads(r.data) for r in rows]
