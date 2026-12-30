"""HTTP API and web server. Interactive documentation: /docs"""

from __future__ import annotations

import datetime as dt
import mimetypes
import threading
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path as InPath, Query, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import __version__, assistant, db
from ..analytics import metrics as m
from ..assistant import guard
from ..config import ROOT
from . import pages

Family = Literal[
    "Residential Wraps",
    "Commercial Wraps",
    "Straight Flashing",
    "Flexible Flashing",
    "Seam Tapes",
    "Roofing Underlayments",
    "Fluid-Applied & Accessories",
]
Region = Literal["Northeast", "Midwest", "South", "West"]
Channel = Literal["Pro Dealer", "Wholesale Distributor", "Home Center", "Direct Builder", "E-commerce"]
Month = Annotated[str | None, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$", description="YYYY-MM")]
Key = Annotated[int, InPath(ge=0, le=2_000_000_000)]
WEB, DELIVERABLES = ROOT / "frontend" / "dist", ROOT / "deliverables"

_cache: dict[tuple, object] = {}
_lock = threading.Lock()


def cached(key: tuple, build):
    """Analytical data changes only when the pipeline runs, so each answer is computed once. Edits clear the cache."""
    with _lock:
        if key in _cache:
            return _cache[key]
    value = build()
    with _lock:
        if len(_cache) > 400:
            _cache.clear()
        _cache[key] = value
    return value


def scope(
    start: Month = None,
    end: Month = None,
    family: Family | None = None,
    region: Region | None = None,
    channel: Channel | None = None,
) -> m.Scope:
    c = cached(("calendar",), m.calendar)
    default = c["periods"][0]["scope"]
    a = dt.date.fromisoformat(f"{start}-01") if start else default.start
    b = dt.date.fromisoformat(f"{end}-01") if end else default.end
    a, b = max(a, c["first"]), min(b, c["last"])
    if a > b:
        raise HTTPException(
            422, f"The period must lie between {c['first']:%Y-%m} and {c['last']:%Y-%m}, and start before it ends."
        )
    return m.Scope(a, b, family, region, channel)


Filters = Annotated[m.Scope, Depends(scope)]


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    start: str | None = Field(None, pattern=r"^20\d\d-(0[1-9]|1[0-2])$")
    end: str | None = Field(None, pattern=r"^20\d\d-(0[1-9]|1[0-2])$")
    family: Family | None = None
    region: Region | None = None
    channel: Channel | None = None


class Sql(BaseModel):
    sql: str = Field(min_length=6, max_length=4000)


class IssueUpdate(BaseModel):
    status: Literal["Open", "In review", "Corrected", "Dismissed"]
    note: str | None = Field(None, max_length=500)


class TaskUpdate(BaseModel):
    progress: int = Field(ge=0, le=100)
    note: str = Field("", max_length=500)


def _filtered(name: str):
    """A page that follows the global filters."""

    def endpoint(s: Filters) -> dict:
        return cached((name, s), lambda: getattr(pages, name)(s))

    return endpoint


def _fixed(name: str):
    """A page with its own fixed period."""

    def endpoint() -> dict:
        return cached((name,), getattr(pages, name))

    return endpoint


def create_app() -> FastAPI:
    app = FastAPI(
        title="WeatherIQ API",
        version=__version__,
        description="Synthetic commercial data and real public market data. Not DuPont results.",
    )
    app.add_middleware(GZipMiddleware, minimum_size=2000)

    @app.exception_handler(db.pg8000.native.DatabaseError)
    def database_error(_, error):  # details stay in the log
        app.state.last_error = repr(error)
        return JSONResponse({"detail": "The database could not answer this request."}, 503)

    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "last_month": cached(("calendar",), m.calendar)["last"].isoformat(),
        }

    @app.get("/api/meta")
    def meta() -> dict:
        return cached(("meta",), pages.meta)

    for name in ("overview", "sales", "products", "profitability", "customers"):
        app.get(f"/api/{name}", name=name)(_filtered(name))
    for name in ("pricing", "market", "forecast", "marketing", "commercialization", "product_data", "status"):
        app.get(f"/api/{name.replace('_', '-')}", name=name)(_fixed(name))

    @app.get("/api/products/{sku}")
    def product(sku: str) -> dict:
        found = cached(("product", sku), lambda: pages.product(sku))
        if found is None:
            raise HTTPException(404, "Unknown product code.")
        return found

    @app.get("/api/customers/{customer_id}")
    def customer(customer_id: Key) -> dict:
        found = cached(("customer", customer_id), lambda: pages.customer(customer_id))
        if found is None:
            raise HTTPException(404, "Unknown customer.")
        return found

    @app.patch("/api/product-data/{issue_id}")
    def update_issue(issue_id: Key, change: IssueUpdate) -> dict:
        rows = db.rows(
            "UPDATE app.listing_issues SET status = :s, note = coalesce(:n, note), updated_at = now() WHERE issue_id ="
            " :i RETURNING *",
            s=change.status,
            n=change.note,
            i=issue_id,
        )
        if not rows:
            raise HTTPException(404, "Unknown issue.")
        _cache.clear()
        return {"issue": rows[0], "systems": db.query("listing_score")}

    @app.patch("/api/launch/{task_id}")
    def update_task(task_id: Key, change: TaskUpdate) -> dict:
        blocked = db.rows(
            "SELECT p.task FROM app.launch_tasks t JOIN app.launch_tasks p ON p.task_id = ANY(t.depends_on) WHERE"
            " t.task_id = CAST(:i AS integer) AND p.progress < 100",
            i=task_id,
        )
        if change.progress > 0 and blocked:
            raise HTTPException(409, f"Finish first: {', '.join(b['task'] for b in blocked)}.")
        rows = db.rows(
            "UPDATE app.launch_tasks SET progress = :p, note = :n, updated_at = now() WHERE task_id = CAST(:i AS"
            " integer) RETURNING *",
            p=change.progress,
            n=change.note,
            i=task_id,
        )
        if not rows:
            raise HTTPException(404, "Unknown task.")
        _cache.clear()
        return {"task": rows[0]}

    @app.get("/api/assistant")
    def suggestions() -> dict:
        return {"suggestions": assistant.SUGGESTIONS, "mode": "model" if assistant.LLM_ENABLED else "rules"}

    @app.post("/api/assistant")
    def ask(q: Question) -> dict:
        context = (
            scope(q.start, q.end, q.family, q.region, q.channel)
            if any((q.start, q.end, q.family, q.region, q.channel))
            else None
        )
        return assistant.ask(q.question, context)

    @app.post("/api/assistant/sql")
    def run_sql(q: Sql) -> dict:
        try:
            return guard.run_sql(q.sql)
        except guard.UnsafeQuery as error:
            raise HTTPException(400, str(error)) from error
        except db.pg8000.native.DatabaseError as error:
            detail = error.args[0].get("M", "error") if error.args and isinstance(error.args[0], dict) else "error"
            raise HTTPException(400, f"PostgreSQL: {detail}") from error

    @app.get("/api/exports/{kind}")
    def export(kind: Literal["excel", "pdf", "powerpoint"], s: Filters) -> Response:
        from ..exports import NoData, report

        try:
            data, name, media = report(kind, s)
        except NoData as error:
            raise HTTPException(404, str(error)) from error
        return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/deliverables")
    def deliverables() -> list[dict]:
        return [
            {"name": p.name, "size": p.stat().st_size}
            for p in sorted(DELIVERABLES.glob("*"))
            if p.is_file() and not p.name.startswith(("~", "."))
        ]

    @app.get("/api/deliverables/{name}")
    def deliverable(name: str) -> FileResponse:
        path = DELIVERABLES / Path(name).name
        if not path.is_file():
            raise HTTPException(404, "Unknown file.")
        return FileResponse(path, filename=path.name)

    @app.get("/api/{rest:path}")
    def unknown(rest: str) -> None:
        raise HTTPException(404, "Unknown address.")

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str) -> FileResponse:
        """The built React app. Unknown paths return index.html so page links can be opened directly."""
        file = (WEB / path).resolve()
        if not file.is_file() or WEB.resolve() not in file.parents:
            file = WEB / "index.html"
        if not file.is_file():
            raise HTTPException(404, "The web app is not built yet. Run: npm ci && npm run build (in frontend/).")
        fixed = file.parent.name == "assets"  # file names carry a content hash
        return FileResponse(
            file,
            media_type=mimetypes.guess_type(file.name)[0],
            headers={"Cache-Control": "public, max-age=31536000" if fixed else "no-cache"},
        )

    return app


def serve() -> None:
    import os

    import uvicorn

    uvicorn.run(
        create_app(),
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        log_level="warning",
    )
