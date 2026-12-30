"""Files for managers: they open without errors, and their numbers are the numbers of the database."""

from __future__ import annotations

import datetime as dt
import io
import json
import re
import warnings
import zipfile

import openpyxl
import pytest
from pptx import Presentation
from pypdf import PdfReader

from weatheriq import db
from weatheriq.analytics import launch, metrics
from weatheriq.analytics.ecoshield import business_case
from weatheriq.analytics.metrics import Scope
from weatheriq.config import SYNTHETIC_NOTE
from weatheriq.exports import BUILDERS, FOLDER, MEDIA
from weatheriq.exports.business_case import funnel
from weatheriq.exports.market_report import facts
from weatheriq.text import number, pct, usd

pytestmark = pytest.mark.usefixtures("database")
warnings.filterwarnings("ignore", module="openpyxl")  # it does not know data bars; only the cell values matter here
YEAR = Scope(dt.date(2025, 12, 1), dt.date(2026, 11, 1))
CASES = [YEAR, Scope(dt.date(2026, 7, 1), dt.date(2026, 9, 1), "Straight Flashing", "Midwest", "Pro Dealer")]
FILES = [f"weatheriq_executive_report.{ending}" for ending, _ in MEDIA.values()] + list(BUILDERS)


def filters(s: Scope) -> dict:
    return {"start": f"{s.start:%Y-%m}", "end": f"{s.end:%Y-%m}"} | {k: v for k, v in s.filters.items() if v}


def words(shape) -> list[str]:
    if shape.shape_type == 6:
        return [w for x in shape.shapes for w in words(x)]
    if getattr(shape, "has_table", False) and shape.has_table:
        return [c.text for r in shape.table.rows for c in r.cells]
    return [shape.text_frame.text] if shape.has_text_frame else []


def deck_text(deck) -> str:
    return "\n".join(w for s in deck.slides for x in s.shapes for w in words(x))


def pdf_text(data: bytes) -> list[str]:
    return [re.sub(r"\s+", " ", p.extract_text()) for p in PdfReader(io.BytesIO(data)).pages]


def book(data: bytes):
    """Stored values and the number of formulas. Every formula must have a stored value, and no cell may hold an error."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        sheets = {n: z.read(n).decode("utf-8") for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)}
    for name, x in sheets.items():
        assert not re.findall(r'<c r="(\w+)"[^>]*t="e"', x), f"{name} has error values"
        assert "</f></c>" not in x, f"{name} has a formula without a stored value"
    return openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True), sum(
        x.count("</f>") for x in sheets.values()
    )


# the executive report for any filter --------------------------------------------------------------


@pytest.mark.parametrize("s", CASES, ids=["all", "filtered"])
def test_excel_report(client, s):
    r = client.get("/api/exports/excel", params=filters(s))
    assert (
        r.status_code == 200
        and r.headers["content-type"] == MEDIA["excel"][1]
        and "weatheriq_executive_report.xlsx" in r.headers["content-disposition"]
    )
    b, count = book(r.content)
    assert count > 100
    k = metrics.kpis(s)["metrics"]
    summary = {row[0]: row for row in b["Summary"].iter_rows(values_only=True) if row[0]}
    for label, key in (
        ("Net sales", "net_sales"),
        ("Gross profit", "gross_profit"),
        ("Contribution", "contribution"),
        ("Units", "units"),
        ("Gross margin", "gross_margin"),
        ("Average selling price", "asp"),
        ("Price realization", "realization"),
    ):
        assert summary[label][1] == pytest.approx(k[key]["value"], rel=1e-6), label
    assert summary["Net sales"][3] == pytest.approx(k["net_sales"]["yoy"]) and summary["Net sales"][5] == pytest.approx(
        k["net_sales"]["budget_variance"]
    )
    head, *rows = list(b["Products"].iter_rows(values_only=True))[3:]
    at = head.index("Net sales")
    assert sum(
        r[at] for r in rows if r[0] in {p["sku_code"] for p in db.rows("SELECT sku_code FROM core.products")}
    ) == pytest.approx(k["net_sales"]["value"], abs=0.05)
    assert SYNTHETIC_NOTE in "\n".join(str(c) for row in b["Summary"].iter_rows(values_only=True) for c in row)
    zero = next(row for row in b["Profit bridge"].iter_rows(values_only=True) if str(row[0]).startswith("Check"))
    assert zero[1] == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize("s", CASES, ids=["all", "filtered"])
def test_powerpoint_report(client, s):
    r = client.get("/api/exports/powerpoint", params=filters(s))
    assert r.status_code == 200 and r.headers["content-type"] == MEDIA["powerpoint"][1]
    deck, k = Presentation(io.BytesIO(r.content)), metrics.kpis(s)["metrics"]
    text = deck_text(deck)
    for shown in (
        usd(k["net_sales"]["value"]),
        usd(k["gross_profit"]["value"]),
        pct(k["gross_margin"]["value"]),
        s.label,
    ):
        assert shown in text, shown
    assert all(x.shapes.title.text_frame.text and x.has_notes_slide for x in deck.slides)
    assert "None" not in text and "nan" not in text.lower().replace("finan", "")


@pytest.mark.parametrize("s", CASES, ids=["all", "filtered"])
def test_pdf_report(client, s):
    r = client.get("/api/exports/pdf", params=filters(s))
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    sheets, k = pdf_text(r.content), metrics.kpis(s)["metrics"]
    text = " ".join(sheets)
    for shown in (
        usd(k["net_sales"]["value"]),
        usd(k["gross_profit"]["value"]),
        usd(k["contribution"]["value"]),
        pct(k["gross_margin"]["value"]),
    ):
        assert shown in text, shown
    assert all("Synthetic commercial data" in p for p in sheets)


def test_no_report_without_sales(client):
    empty = db.rows(
        "SELECT f.family, r.region, c.channel_name AS channel, m.month FROM (SELECT DISTINCT family FROM core.products)"
        " f CROSS JOIN (SELECT DISTINCT region FROM market.states) r CROSS JOIN core.channels c CROSS JOIN (SELECT"
        " DISTINCT month FROM mart.sales_cube) m LEFT JOIN mart.sales_cube s ON s.family = f.family AND s.region ="
        " r.region AND s.channel = c.channel_name AND s.month = m.month WHERE s.month IS NULL ORDER BY m.month,"
        " r.region LIMIT 1"
    )[0]
    f = {
        "start": empty["month"][:7],
        "end": empty["month"][:7],
        "family": empty["family"],
        "region": empty["region"],
        "channel": empty["channel"],
    }
    for kind in MEDIA:
        r = client.get(f"/api/exports/{kind}", params=f)
        assert r.status_code == 404 and r.json()["detail"] == "No sales match these filters."
    for page in ("overview", "sales", "products", "profitability", "customers"):  # the pages show their empty state
        assert client.get(f"/api/{page}", params=f).status_code == 200


# ---------------------------------------------------------------- the nine files in deliverables/


@pytest.fixture(scope="module")
def stored() -> dict[str, bytes]:
    if missing := [n for n in FILES if not (FOLDER / n).is_file()]:
        pytest.skip(f"run: python -m weatheriq exports (missing: {', '.join(missing)})")
    return {n: (FOLDER / n).read_bytes() for n in FILES}


def test_files_are_complete_and_clean(stored):
    for name, data in stored.items():
        if name.endswith(".pdf"):
            assert len(PdfReader(io.BytesIO(data)).pages) >= 2
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            assert z.testzip() is None
            parts = {n: z.read(n) for n in z.namelist()}
        assert not [
            n
            for n in parts
            if "externalLink" in n
            or n.endswith((".vml", "vbaProject.bin"))
            and "comments" not in n.lower()
            and "vmlDrawing" not in n
        ], name
        assert not [
            n for n, x in parts.items() if re.search(rb"[A-Z]:\\\\?Users|/home/|/Users/", x)
        ], f"{name} contains a private path"


@pytest.mark.parametrize("name", [n for n in FILES if n.endswith(".xlsx")])
def test_workbooks_have_live_formulas_without_errors(stored, name):
    _, count = book(stored[name])
    assert count > 100


def test_executive_presentation(stored):
    deck = Presentation(io.BytesIO(stored["weatheriq_executive_presentation.pptx"]))
    text, k = deck_text(deck), metrics.kpis(YEAR)["metrics"]
    assert 12 <= len(deck.slides) <= 15
    titles = [s.shapes.title.text_frame.text for s in deck.slides]
    assert len(set(titles)) == len(titles) and not [t for t in titles if t.endswith(".")]
    assert all(len(s.notes_slide.notes_text_frame.text) > 100 for s in deck.slides)
    assert sum(x.has_chart for s in deck.slides for x in s.shapes) >= 6
    case = business_case()["base"]
    forecast = db.rows(
        "SELECT sum(forecast) AS v FROM mart.forecast WHERE split = 'future' AND family = 'Total' AND model = 'Average'"
    )[0]["v"]
    for shown in (usd(k["net_sales"]["value"]), usd(k["gross_profit"]["value"]), usd(case["npv"]), pct(case["irr"])):
        assert shown in text, shown
    assert number(forecast) in text or f"{forecast / 1e6:.2f}M" in text or f"{forecast / 1e6:.1f}M" in text


def test_financial_model_equals_the_app(stored):
    b, _ = book(stored["weatheriq_financial_model.xlsx"])
    shown = {r[0]: r for r in b["Summary"].iter_rows(values_only=True) if r[0]}
    c = business_case()
    base = c["base"]
    for label, key in (
        ("Net present value", "npv"),
        ("Internal rate of return", "irr"),
        ("Payback, years", "payback_years"),
        ("Return on investment", "roi"),
        ("Investment before the first sale", "investment"),
    ):
        assert shown[label][1] == pytest.approx(base[key], rel=1e-6), label
    for name in ("Worst case", "Best case"):
        assert shown[name][1] == pytest.approx(c["scenarios"][name]["npv"], rel=1e-6)


def test_pricing_simulator_equals_the_app(stored):
    b, _ = book(stored["pricing_and_rebate_simulator.xlsx"])
    rows = {r[0]: r for r in b["Simulator"].iter_rows(values_only=True) if r[0]}
    t = metrics.totals(YEAR)
    assert rows["Units"][1] == t["units"] and rows["List sales"][1] == pytest.approx(t["gross_sales"], abs=0.05)
    gain = db.rows(
        "SELECT sum(contribution_effect) AS v FROM mart.price_actions WHERE decision IN ('Raise', 'Catch up')"
    )[0]["v"]
    label = next(k for k in rows if k.startswith("Contribution") and "margin" not in k)
    assert rows[label][3] - rows[label][1] == pytest.approx(gain, rel=1e-6)
    with zipfile.ZipFile(io.BytesIO(stored["pricing_and_rebate_simulator.xlsx"])) as z:
        assert sum(bool(re.fullmatch(r"xl/pivotTables/pivotTable\d+\.xml", n)) for n in z.namelist()) == 2


def test_market_report_uses_the_public_data(stored):
    f, text = facts(), " ".join(pdf_text(stored["market_research_report.pdf"]))
    homes = db.rows(
        "SELECT sum(units_1 + units_2to4 + units_5plus) AS n FROM market.permits WHERE month > (SELECT max(month) FROM"
        " market.permits) - interval '12 months'"
    )[0]["n"]
    assert f["homes"] == homes and number(homes) in text
    price = db.rows(
        "SELECT percentile_cont(.5) WITHIN GROUP (ORDER BY usd_per_sqft) AS v FROM market.retail_prices WHERE product ="
        " 'Tyvek HomeWrap'"
    )[0]["v"]
    assert f["home"]["median"] == pytest.approx(price) and f"${price:.3f}" in text
    assert usd(f["headroom"]) in text and "market share" in text.lower()
    for s in f["sources"]:
        assert s["kind"] != "Real" or s["provider"].split(",")[0] in text, s["provider"]


def test_business_case_document(stored):
    case, text = business_case(), " ".join(pdf_text(stored["ecoshield_business_case.pdf"]))
    base = case["base"]
    for shown in (
        usd(base["npv"]),
        pct(base["irr"]),
        usd(case["scenarios"]["Worst case"]["npv"]),
        usd(case["scenarios"]["Best case"]["npv"]),
        "Hypothetical",
    ):
        assert shown.lower() in text.lower(), shown
    for row, year in zip(funnel(case), base["years"][1:], strict=True):
        assert row["rolls"] == pytest.approx(year["rolls"], rel=1e-9)


def test_launch_plan_names_the_values_of_the_business_case():
    text, case = json.dumps(launch.plan()), business_case()
    assert not re.search(r"\{\w+\}", text), "a placeholder was not filled"
    assert f"premium of at least {pct(case['npv_zero']['price_premium'])}" in text
    assert f"{round(case['base']['years'][1]['rolls'], -2):,.0f} rolls in 2028" in text


def test_launch_tracker(stored):
    b, _ = book(stored["launch_tracker.xlsx"])
    tasks = db.rows("SELECT * FROM app.launch_tasks ORDER BY task_id")
    cells = {str(c) for row in b["Tasks"].iter_rows(values_only=True) for c in row if c is not None}
    assert all(t["task"] in cells for t in tasks) and len(tasks) == 28
