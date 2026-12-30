"""PostgreSQL access. SQL lives in `sql/`; Python only passes parameters."""

from __future__ import annotations

import datetime as dt
import queue
import threading
from collections.abc import Iterable
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from functools import cache
from urllib.parse import unquote, urlparse

import pg8000.native

from .config import DATABASE_URL, POOL_SIZE, SQL

_pool: queue.LifoQueue = queue.LifoQueue()
_made = 0
_lock = threading.Lock()
_current: ContextVar = ContextVar("current", default=None)  # set inside read_only()


def connect() -> pg8000.native.Connection:
    u = urlparse(DATABASE_URL)
    con = pg8000.native.Connection(
        unquote(u.username or "weatheriq"),
        host=u.hostname or "localhost",
        port=u.port or 5432,
        database=(u.path or "/weatheriq").lstrip("/"),
        password=unquote(u.password or ""),
        timeout=120,
    )
    con.run("SET datestyle = 'ISO, YMD'")
    return con


@contextmanager
def connection():
    """Borrow a pooled connection. A broken one is closed instead of being returned."""
    global _made
    if (con := _current.get()) is not None:
        yield con
        return
    try:
        con = _pool.get_nowait()
    except queue.Empty:
        with _lock:
            room = _made < POOL_SIZE
            _made += room
        if room:
            try:
                con = connect()
            except Exception:
                with _lock:
                    _made -= 1
                raise
        else:
            con = _pool.get(timeout=60)
    try:
        yield con
    except pg8000.native.DatabaseError:
        _pool.put(con)
        raise
    except Exception:
        with _lock:
            _made -= 1
        try:
            con.close()
        finally:
            raise
    else:
        _pool.put(con)


@contextmanager
def read_only(seconds: int = 10):
    """Everything inside runs as the reader role, in a read-only transaction with a time limit that is always rolled back."""
    with connection() as con:
        con.run("BEGIN TRANSACTION READ ONLY")
        token = _current.set(con)
        try:
            con.run("SET LOCAL ROLE weatheriq_reader")
            con.run(f"SET LOCAL statement_timeout = '{int(seconds)}s'")
            yield
        finally:
            _current.reset(token)
            con.run("ROLLBACK")


def close_pool() -> None:
    global _made
    while True:
        try:
            _pool.get_nowait().close()
        except queue.Empty:
            break
        except Exception:  # the connection is gone already
            continue
    _made = 0


def plain(v):
    """Database types to JSON types."""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, dt.datetime):
        return v.isoformat(timespec="seconds")
    if isinstance(v, dt.date):
        return v.isoformat()
    return v


@cache
def sql_text(name: str) -> str:
    """Query text with the two shared parts filled in: the page filters and the list of measures."""
    folder = SQL / "queries"
    text = (folder / f"{name}.sql").read_text(encoding="utf-8")
    for part in ("filter", "measures"):
        text = text.replace(f"{{{part}}}", (folder / f"_{part}.sql").read_text(encoding="utf-8").strip())
    return text


def rows(text: str, **params) -> list[dict]:
    with connection() as con:
        data = con.run(text, **params)
        names = [c["name"] for c in con.columns or []]
    return [dict(zip(names, map(plain, r), strict=True)) for r in data or []]


def query(name: str, **params) -> list[dict]:
    """Run sql/queries/<name>.sql with named parameters."""
    return rows(sql_text(name), **params)


def one(name: str, **params) -> dict:
    found = query(name, **params)
    return found[0] if found else {}


def execute(text: str, **params) -> None:
    with connection() as con:
        con.run(text, **params)


def script(path: str) -> None:
    """Run a .sql file. Statements end with a semicolon at the end of a line; DO blocks stay whole."""
    block: list[str] = []
    inside = False
    with connection() as con:
        for line in (SQL / path).read_text(encoding="utf-8").splitlines():
            block.append(line)
            inside ^= line.count("$$") % 2 == 1
            code = line.split("--")[0].rstrip()
            if code.endswith(";") and not inside:
                con.run("\n".join(block))
                block = []


def copy(table: str, columns: Iterable[str], stream) -> None:
    with connection() as con:
        con.run(f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT CSV)", stream=stream)
