"""Every address of the API: content, filters, errors and edits. Edits are taken back after each test."""

from __future__ import annotations

import pytest

from weatheriq import api, db
from weatheriq.analytics import metrics
from weatheriq.config import SYNTHETIC_NOTE

FILTERED = ["overview", "sales", "products", "profitability", "customers"]
FIXED = [
    "health",
    "meta",
    "pricing",
    "market",
    "forecast",
    "marketing",
    "commercialization",
    "product-data",
    "status",
    "assistant",
    "deliverables",
]


@pytest.fixture
def get(client):
    def call(path: str, code: int = 200, **params):
        r = client.get(f"/api/{path}", params=params)
        assert r.status_code == code, f"{path} {params}: {r.status_code} {r.text[:300]}"
        return r.json()

    return call


@pytest.fixture
def undo(client):
    """Keeps the editable tables and puts them back exactly as they were."""
    before = {t: db.rows(f"SELECT * FROM app.{t}") for t in ("listing_issues", "launch_tasks")}
    yield
    for r in before["listing_issues"]:
        db.execute(
            "UPDATE app.listing_issues SET status = :s, note = :n, updated_at = CAST(:u AS timestamptz) WHERE issue_id"
            " = :i",
            s=r["status"],
            n=r["note"],
            u=r["updated_at"],
            i=r["issue_id"],
        )
    for r in before["launch_tasks"]:
        db.execute(
            "UPDATE app.launch_tasks SET progress = :p, note = :n, updated_at = CAST(:u AS timestamptz) WHERE task_id"
            " = :i",
            p=r["progress"],
            n=r["note"],
            u=r["updated_at"],
            i=r["task_id"],
        )
    api._cache.clear()
    assert (
        {t: sorted(map(str, db.rows(f"SELECT * FROM app.{t}"))) for t in before}
        == {t: sorted(map(str, r)) for t, r in before.items()}
    )


# ---------------------------------------------------------------- content


@pytest.mark.parametrize("page", FILTERED + FIXED)
def test_every_page_answers(get, page):
    assert get(page)


def test_pages_agree_with_each_other(get):
    """The same figure must be the same on every page."""
    for f in (
        {},
        {"start": "2026-07", "end": "2026-09", "family": "Straight Flashing"},
        {"start": "2025-01", "end": "2025-12", "region": "Midwest", "channel": "Pro Dealer"},
    ):
        overview, sales, products, profit, customers = (get(p, **f) for p in FILTERED)
        net = overview["kpis"]["net_sales"]["value"]
        same = lambda v, net=net: v == pytest.approx(net, abs=0.05)
        assert same(sales["kpis"]["net_sales"]["value"]) and same(
            sum(r["net_sales"] or 0 for r in products["products"])
        )
        assert same(profit["totals"]["net_sales"]) and same(sum(s["net_sales"] for s in customers["segments"]))
        assert all(
            same(sum(r["net_sales"] or 0 for r in sales[f"by_{b}"]))
            for b in ("region", "state", "channel", "family", "product_line", "sku")
        )
        assert all(
            same(sum(r["net_sales"] or 0 for r in overview[k])) for k in ("families", "channels", "regions", "states")
        )
        assert same(sum(m["net_sales"] for m in overview["trend"] if m["in_period"]))
        assert sum(s["share"] for s in customers["segments"]) == pytest.approx(1)
        assert (
            profit["bridge"]["end"]
            == pytest.approx(profit["totals"]["gross_profit"], abs=0.01)
            == pytest.approx(overview["kpis"]["gross_profit"]["value"], abs=0.01)
        )


def test_waterfall_runs_from_list_sales_to_contribution(get):
    p = get("profitability")
    t, level = p["totals"], 0.0
    for step in p["waterfall"]:
        if step["kind"] == "total":
            assert step["value"] == pytest.approx(level or step["value"], abs=0.01)
            level = step["value"]
        else:
            level += step["value"]
    assert p["waterfall"][0]["value"] == pytest.approx(t["gross_sales"]) and level == pytest.approx(
        t["contribution"], abs=0.01
    )


def test_pricing_page_starts_from_the_booked_year(get):
    base, t = get("pricing")["base"], metrics.totals(metrics.calendar()["periods"][0]["scope"])
    for k in ("net_sales", "contribution", "units"):
        assert sum(r[k] for r in base) == pytest.approx(t[k], abs=0.05)


def test_product_and_customer_details(get):
    p = get("products/HW-108-150")
    total = db.rows("SELECT sum(net_sales) AS v FROM mart.sales_line WHERE sku_id = :i", i=p["product"]["sku_id"])[0][
        "v"
    ]
    assert (
        sum(h["net_sales"] for h in p["history"]) == pytest.approx(total, abs=0.05)
        and p["product"]["sku_code"] == "HW-108-150"
    )
    assert p["prices"] and all(x["url"].startswith("https://") for x in p["prices"])
    row = get("customers")["customers"][0]
    c = get(f"customers/{row['customer_id']}")
    assert c["customer"]["customer_name"] == row["customer_name"] and c["totals"]["net_sales"] == pytest.approx(
        row["net_sales"], abs=0.05
    )


def test_data_notice_and_sources(get):
    meta, status = get("meta"), get("status")
    assert meta["note"] == SYNTHETIC_NOTE and "synthetic" in SYNTHETIC_NOTE.lower()
    assert meta["size"]["order_lines"] == 500_000 and (
        meta["size"]["customers"],
        meta["size"]["distributors"],
        meta["size"]["products"],
    ) == (2_000, 150, 50)
    real = [s for s in status["sources"] if s["kind"] == "Real"]
    assert len(real) >= 5 and all(s["url"].startswith(("https://", "See market.")) and s["retrieved"] for s in real)
    market = get("market")
    for r in market["prices"]:
        assert r["url"].startswith("https://") and r["retrieved"]
    for r in market["specs"]:
        assert r["spec_url"].startswith("https://") and r["retrieved"]
    assert all(c["passed"] for c in status["checks"])


# ---------------------------------------------------------------- filters and errors


@pytest.mark.parametrize("name, options", [("family", "families"), ("region", "regions"), ("channel", "channels")])
def test_filter_options_split_the_total(get, name, options):
    choices = get("meta")[options]
    parts = [get("overview", **{name: c})["kpis"]["net_sales"]["value"] for c in choices]
    assert len(choices) in (4, 5, 7) and all(p > 0 for p in parts)
    assert sum(parts) == pytest.approx(get("overview")["kpis"]["net_sales"]["value"], abs=0.05)


def test_period_filter(get):
    months = [get("overview", start=m, end=m)["kpis"]["net_sales"]["value"] for m in ("2026-07", "2026-08", "2026-09")]
    assert sum(months) == pytest.approx(
        get("overview", start="2026-07", end="2026-09")["kpis"]["net_sales"]["value"], abs=0.01
    )
    assert (
        get("overview", start="2019-01", end="2030-12")["label"] == "Jan 2021 to Nov 2026"
    )  # cut to the months with data


@pytest.mark.parametrize(
    "path, code, params",
    [
        ("overview", 422, {"start": "2026-13"}),
        ("overview", 422, {"start": "July"}),
        ("overview", 422, {"start": "2026-05", "end": "2026-01"}),
        ("overview", 422, {"start": "2028-01", "end": "2028-03"}),
        ("overview", 422, {"family": "abc"}),
        ("sales", 422, {"region": "' OR 1=1 --"}),
        ("products/NOPE", 404, {}),
        ("customers/999999", 404, {}),
        ("customers/99999999999", 422, {}),
        ("customers/abc", 422, {}),
        ("nothing", 404, {}),
        ("deliverables/nothing.pdf", 404, {}),
        ("exports/word", 422, {}),
        ("exports/pdf", 422, {"end": "2026-00"}),
    ],
)
def test_wrong_requests_get_a_clear_answer(get, path, code, params):
    assert get(path, code, **params)["detail"]


def test_empty_selection_is_not_an_error(get):
    """A filter without sales gives empty lists and missing values, not a failure."""
    f = {
        "start": "2021-01",
        "end": "2021-01",
        "family": "Fluid-Applied & Accessories",
        "region": "Northeast",
        "channel": "Home Center",
    }
    n = db.rows(
        "SELECT count(*) AS n FROM mart.sales_line WHERE month = '2021-01-01' AND family = :f AND region = :r AND"
        " channel = :c",
        f=f["family"],
        r=f["region"],
        c=f["channel"],
    )[0]["n"]
    pages = [get(p, **f) for p in FILTERED]
    if n == 0:
        assert pages[0]["kpis"]["net_sales"]["value"] is None and pages[4]["customers"] == []


def test_database_problems_do_not_show_details(client, monkeypatch):
    def broken(*_, **__):
        raise db.pg8000.native.DatabaseError({"M": "password authentication failed for user postgres"})

    monkeypatch.setattr(api.pages.db, "rows", broken)
    r = client.get("/api/products/HW-036-100")
    assert r.status_code == 503 and "password" not in r.text and "could not answer" in r.json()["detail"]


# ---------------------------------------------------------------- edits


def test_correction_workflow(client, get, undo):
    before = get("product-data")
    issue = next(i for i in before["issues"] if i["status"] == "Open" and i["severity"] == "High")
    score = {s["system"]: s for s in before["systems"]}[issue["system"]]
    r = client.patch(
        f"/api/product-data/{issue['issue_id']}", json={"status": "Corrected", "note": "Checked against the data sheet"}
    )
    assert r.status_code == 200 and r.json()["issue"]["status"] == "Corrected"
    after = {s["system"]: s for s in get("product-data")["systems"]}[issue["system"]]
    assert after["score"] > score["score"]
    assert (
        client.patch(f"/api/product-data/{issue['issue_id']}", json={"status": "Open"}).json()["issue"]["note"]
        == "Checked against the data sheet"
    )
    assert client.patch("/api/product-data/99999", json={"status": "Open"}).status_code == 404
    assert client.patch(f"/api/product-data/{issue['issue_id']}", json={"status": "Deleted"}).status_code == 422


def test_launch_tracker_keeps_the_order_of_tasks(client, get, undo):
    tasks = {t["task_id"]: t for t in get("commercialization")["tasks"]}
    waiting = next(t for t in tasks.values() if any(tasks[d]["progress"] < 100 for d in t["depends_on"] or []))
    r = client.patch(f"/api/launch/{waiting['task_id']}", json={"progress": 10})
    assert r.status_code == 409 and all(
        tasks[d]["task"] in r.json()["detail"] for d in waiting["depends_on"] if tasks[d]["progress"] < 100
    )
    ready = next(
        t
        for t in tasks.values()
        if t["progress"] < 100 and all(tasks[d]["progress"] == 100 for d in t["depends_on"] or [])
    )
    assert (
        client.patch(f"/api/launch/{ready['task_id']}", json={"progress": 100, "note": "Done"}).json()["task"][
            "progress"
        ]
        == 100
    )
    assert next(t for t in get("commercialization")["tasks"] if t["task_id"] == ready["task_id"])["note"] == "Done"
    assert client.patch(f"/api/launch/{ready['task_id']}", json={"progress": 101}).status_code == 422
    assert client.patch("/api/launch/99999", json={"progress": 0}).status_code == 404


# ---------------------------------------------------------------- assistant, files and web app


def test_assistant_endpoints(client):
    r = client.post(
        "/api/assistant",
        json={"question": "How are net sales?", "start": "2026-07", "end": "2026-09", "region": "West"},
    ).json()
    assert r["answered"] and r["answer"]["scope"] == "Q3 2026, West" and r["evidence"]
    assert client.post("/api/assistant", json={"question": "x"}).status_code == 422
    r = client.post(
        "/api/assistant/sql",
        json={"sql": "SELECT family, sum(net_sales) AS net_sales FROM mart.sales_cube GROUP BY family"},
    ).json()
    assert r["columns"] == ["family", "net_sales"] and len(r["rows"]) == 7 and not r["truncated"]
    r = client.post("/api/assistant/sql", json={"sql": "SELECT * FROM core.customers"}).json()
    assert len(r["rows"]) == 200 and r["truncated"]
    for sql, words in (
        ("DROP TABLE core.customers", "Only SELECT"),
        ("SELECT nope FROM mart.sales_cube", "PostgreSQL"),
        ("SELECT * FROM app.launch_tasks", "Unknown table"),
    ):
        r = client.post("/api/assistant/sql", json={"sql": sql})
        assert r.status_code == 400 and words in r.json()["detail"]


def test_slow_sql_is_stopped(client):
    with db.read_only(seconds=5):
        limit, server = (
            db.rows(q)[0]["v"] for q in ("SELECT current_setting('statement_timeout') AS v", "SELECT version() AS v")
        )
    assert limit == "5s"
    if "emscripten" in server or "wasm" in server.lower():
        pytest.skip("PostgreSQL in WebAssembly cannot interrupt a query")
    r = client.post("/api/assistant/sql", json={"sql": "SELECT count(*) FROM generate_series(1, 100000000000)"})
    assert r.status_code == 400 and "timeout" in r.json()["detail"]


def test_deliverables_can_be_downloaded(client, get):
    files = get("deliverables")
    assert len(files) == 9
    for f in files:
        r = client.get(f"/api/deliverables/{f['name']}")
        assert (
            r.status_code == 200
            and len(r.content) == f["size"] > 10_000
            and f["name"] in r.headers["content-disposition"]
        )
        assert r.content[:4] in (b"PK\x03\x04", b"%PDF")


@pytest.mark.parametrize(
    "path",
    [
        "/api/deliverables/..%2FPROJECT_STATUS.md",
        "/..%2f..%2fPROJECT_STATUS.md",
        "/%2e%2e/%2e%2e/backend/weatheriq/config.py",
        "/assets/../../../sql/04_security.sql",
    ],
)
def test_files_outside_the_web_folder_stay_private(client, path):
    text = client.get(path).text
    assert "PROJECT_STATUS" not in text and "SYNTHETIC_NOTE" not in text and "weatheriq_reader" not in text


def test_page_links_open_the_web_app(client):
    if not (api.WEB / "index.html").is_file():
        pytest.skip("run: npm run build (in frontend/)")
    for path in ("/", "/pricing", "/products?sku=HW-108-150"):
        r = client.get(path)
        assert r.status_code == 200 and '<div id="root">' in r.text and r.headers["cache-control"] == "no-cache"
