"""Relational store abstraction (plan §8.2).

Provides a uniform async CRUD surface used by the service layer. Backed by
PostgreSQL/Supabase via SQLAlchemy when ``DATABASE_URL`` is set, otherwise an
in-memory store so the whole product runs locally with zero infra.
"""

from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict
from functools import lru_cache
from typing import Any

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

# Tables whose primary key is a SERIAL integer (id auto-assigned by Postgres).
_SERIAL_ID_TABLES = {"districts", "offices", "sensitive_mappings"}
# Tables that have no ``created_at`` column.
_NO_CREATED_AT_TABLES = {"services", "districts", "offices"}
# Columns stored as JSONB that must be (de)serialised at the boundary.
_JSONB_COLUMNS = {"steps", "reporters", "meta", "timings"}


def new_id() -> str:
    return str(uuid.uuid4())


def now_ts() -> float:
    return time.time()


class InMemoryStore:
    """Dict-backed store. Each table is a list of row dicts with an ``id`` key."""

    def __init__(self) -> None:
        self._tables: dict[str, list[dict]] = defaultdict(list)

    async def insert(self, table: str, row: dict) -> dict:
        row = dict(row)
        row.setdefault("id", new_id())
        row.setdefault("created_at", now_ts())
        self._tables[table].append(row)
        return row

    async def get(self, table: str, row_id: str) -> dict | None:
        for r in self._tables.get(table, []):
            if r.get("id") == row_id:
                return r
        return None

    async def list(self, table: str, where: dict | None = None, limit: int | None = None,
                   order_by: str | None = None, desc: bool = True) -> list[dict]:
        rows = self._tables.get(table, [])
        if where:
            rows = [r for r in rows if all(r.get(k) == v for k, v in where.items())]
        if order_by:
            rows = sorted(rows, key=lambda r: r.get(order_by) or 0, reverse=desc)
        if limit:
            rows = rows[:limit]
        return list(rows)

    async def update(self, table: str, row_id: str, patch: dict) -> dict | None:
        for r in self._tables.get(table, []):
            if r.get("id") == row_id:
                r.update(patch)
                return r
        return None

    async def delete(self, table: str, row_id: str) -> bool:
        before = len(self._tables.get(table, []))
        self._tables[table] = [r for r in self._tables.get(table, []) if r.get("id") != row_id]
        return len(self._tables[table]) < before

    async def count(self, table: str, where: dict | None = None) -> int:
        return len(await self.list(table, where=where))


def _encode_row(row: dict) -> tuple[list[str], list[str], dict]:
    """Return (columns, value-placeholders, params) for an INSERT/SET clause,
    JSON-encoding dict/list values and casting them to ``jsonb``."""
    cols: list[str] = []
    placeholders: list[str] = []
    params: dict[str, Any] = {}
    for i, (k, v) in enumerate(row.items()):
        p = f"p{i}"
        cols.append(k)
        if isinstance(v, (dict, list)):
            params[p] = json.dumps(v)
            placeholders.append(f"cast(:{p} as jsonb)")
        else:
            params[p] = v
            placeholders.append(f":{p}")
    return cols, placeholders, params


def _decode_row(row: dict | None) -> dict | None:
    if row is None:
        return None
    out = dict(row)
    for col in _JSONB_COLUMNS:
        v = out.get(col)
        if isinstance(v, str):
            try:
                out[col] = json.loads(v)
            except (ValueError, TypeError):
                pass
    return out


class PostgresStore(InMemoryStore):
    """PostgreSQL/Supabase-backed store executing real SQL via SQLAlchemy +
    asyncpg. If the engine cannot be created or a query fails, it falls back to
    the in-memory behaviour so local dev is never hard-blocked."""

    def __init__(self) -> None:
        super().__init__()
        self._engine = None
        try:
            import ssl as ssl_lib
            import uuid as _uuid

            from sqlalchemy.ext.asyncio import create_async_engine

            url = settings.database_url
            if url and url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            # Supabase transaction pooler (pgBouncer) doesn't support cached/named
            # prepared statements. Disable the cache AND give every prepared
            # statement a unique name so names never collide across pooled server
            # backends. A normal connection pool is kept for low latency.
            ctx = ssl_lib.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl_lib.CERT_NONE
            self._engine = create_async_engine(
                url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=5,
                pool_recycle=900,
                connect_args={
                    "ssl": ctx,
                    "statement_cache_size": 0,
                    "prepared_statement_cache_size": 0,
                    "prepared_statement_name_func": lambda: f"__asyncpg_{_uuid.uuid4()}__",
                },
            )
            log.info("Postgres store initialised")
        except Exception as exc:  # pragma: no cover
            log.warning(f"Postgres unavailable, using in-memory store: {exc}")

    async def _exec(self, sql: str, params: dict | None = None, *, fetch: str = "none"):
        from sqlalchemy import text

        async with self._engine.begin() as conn:
            result = await conn.execute(text(sql), params or {})
            if fetch == "all":
                return [dict(m) for m in result.mappings().all()]
            if fetch == "one":
                m = result.mappings().first()
                return dict(m) if m is not None else None
            if fetch == "scalar":
                return result.scalar()
            return None

    async def insert(self, table: str, row: dict) -> dict:
        if self._engine is None:
            return await super().insert(table, row)
        row = dict(row)
        if table not in _SERIAL_ID_TABLES and "id" not in row:
            row["id"] = new_id()
        if table not in _NO_CREATED_AT_TABLES and "created_at" not in row:
            row["created_at"] = now_ts()
        cols, placeholders, params = _encode_row(row)
        sql = (f"insert into {table} ({', '.join(cols)}) "
               f"values ({', '.join(placeholders)}) returning *")
        try:
            out = await self._exec(sql, params, fetch="one")
            return _decode_row(out) or row
        except Exception as exc:
            log.warning(f"Postgres insert into {table} failed ({exc}); using memory")
            return await super().insert(table, row)

    async def get(self, table: str, row_id: str) -> dict | None:
        if self._engine is None:
            return await super().get(table, row_id)
        try:
            out = await self._exec(
                f"select * from {table} where id = :id", {"id": row_id}, fetch="one")
            return _decode_row(out)
        except Exception as exc:
            log.warning(f"Postgres get from {table} failed ({exc}); using memory")
            return await super().get(table, row_id)

    async def list(self, table: str, where: dict | None = None, limit: int | None = None,
                   order_by: str | None = None, desc: bool = True) -> list[dict]:
        if self._engine is None:
            return await super().list(table, where=where, limit=limit,
                                      order_by=order_by, desc=desc)
        sql = f"select * from {table}"
        params: dict[str, Any] = {}
        if where:
            conds = []
            for i, (k, v) in enumerate(where.items()):
                p = f"w{i}"
                conds.append(f"{k} = :{p}")
                params[p] = v
            sql += " where " + " and ".join(conds)
        if order_by:
            sql += f" order by {order_by} {'desc' if desc else 'asc'}"
        if limit:
            sql += f" limit {int(limit)}"
        try:
            rows = await self._exec(sql, params, fetch="all")
            return [_decode_row(r) for r in rows]
        except Exception as exc:
            log.warning(f"Postgres list from {table} failed ({exc}); using memory")
            return await super().list(table, where=where, limit=limit,
                                      order_by=order_by, desc=desc)

    async def update(self, table: str, row_id: str, patch: dict) -> dict | None:
        if self._engine is None:
            return await super().update(table, row_id, patch)
        cols, placeholders, params = _encode_row(patch)
        set_clause = ", ".join(f"{c} = {ph}" for c, ph in zip(cols, placeholders))
        params["id"] = row_id
        sql = f"update {table} set {set_clause} where id = :id returning *"
        try:
            out = await self._exec(sql, params, fetch="one")
            return _decode_row(out)
        except Exception as exc:
            log.warning(f"Postgres update {table} failed ({exc}); using memory")
            return await super().update(table, row_id, patch)

    async def delete(self, table: str, row_id: str) -> bool:
        if self._engine is None:
            return await super().delete(table, row_id)
        try:
            await self._exec(f"delete from {table} where id = :id", {"id": row_id})
            return True
        except Exception as exc:
            log.warning(f"Postgres delete from {table} failed ({exc}); using memory")
            return await super().delete(table, row_id)

    async def count(self, table: str, where: dict | None = None) -> int:
        if self._engine is None:
            return await super().count(table, where=where)
        sql = f"select count(*) from {table}"
        params: dict[str, Any] = {}
        if where:
            conds = []
            for i, (k, v) in enumerate(where.items()):
                p = f"w{i}"
                conds.append(f"{k} = :{p}")
                params[p] = v
            sql += " where " + " and ".join(conds)
        try:
            return int(await self._exec(sql, params, fetch="scalar") or 0)
        except Exception as exc:
            log.warning(f"Postgres count on {table} failed ({exc}); using memory")
            return await super().count(table, where=where)


@lru_cache
def get_store() -> InMemoryStore:
    if settings.database_url:
        return PostgresStore()
    log.info("Using in-memory relational store (no DATABASE_URL configured)")
    return InMemoryStore()
