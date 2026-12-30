"""Work that changes something or produces a file: launch tasks, product data, business case, assistant, exports. Edits are taken back."""

from __future__ import annotations

import io
import re
import zipfile

import pytest

from weatheriq.analytics import ecoshield
from weatheriq.text import pct, usd

# ---------------------------------------------------------------- edits


@pytest.fixture
def task(app):
    before = {t["task_id"]: t for t in app.api("commercialization")["tasks"]}
    yield before
    for t in app.api("commercialization")["tasks"]:
        old = before[t["task_id"]]
        if (t["progress"], t["note"]) != (old["progress"], old["note"]):
            app.api(f"launch/{t['task_id']}", "PATCH", {"progress": old["progress"], "note": old["note"] or ""})


def test_launch_task(app, task):
    page = app.open("/commercialization")
    app.tab("Launch tracker")
    page.locator('[data-task="4"]').click()
    drawer = page.get_by_role("dialog")
    app.slide("Progress", 85)
    drawer.get_by_label("Note").fill("Waiting for one supplier quote.")
    drawer.get_by_role("button", name="Save").click()
    app.gone(drawer)
    saved = next(t for t in app.api("commercialization")["tasks"] if t["task_id"] == 4)
    assert (saved["progress"], saved["note"]) == (85, "Waiting for one supplier quote.") and task[4]["progress"] != 85
    page.locator('[data-task="4"]').click()
    assert drawer.get_by_label("Note").input_value() == saved["note"] and "85%" in drawer.inner_text()


def test_launch_task_cannot_start_before_the_others(app, task):
    page = app.open("/commercialization")
    app.tab("Launch tracker")
    waiting = next(
        t
        for t in task.values()
        if t["progress"] == 0 and not t["is_gate"] and any(task[k]["progress"] < 100 for k in t["depends_on"])
    )
    page.locator(f'[data-task="{waiting["task_id"]}"]').click()
    app.slide("Progress", 50)
    with app.expecting("409"):
        page.get_by_role("dialog").get_by_role("button", name="Save").click()
        alert = page.get_by_role("dialog").get_by_role("alert")
        alert.wait_for()
    assert "Finish first:" in alert.inner_text() and any(
        task[k]["task"] in alert.inner_text() for k in waiting["depends_on"]
    )
    page.get_by_role("button", name="Close", exact=True).click()
    page.get_by_label("Department").select_option("R&D")
    ids = page.locator("[data-task]").evaluate_all("all => all.map((e) => Number(e.dataset.task))")
    assert sorted(ids) == sorted(k for k, t in task.items() if t["department"] == "R&D")


def test_correct_a_product_listing(app):
    page = app.open("/product-data")
    before = app.api("product-data")
    issue = next(i for i in before["issues"] if i["status"] == "Open" and i["severity"] == "High")
    score = float(app.kpi("Data quality score"))
    page.get_by_label("System", exact=True).select_option(issue["system"])
    page.get_by_label("Search Product data issues").fill(issue["sku_code"])
    rows = app.rows("Product data issues")
    assert all(issue["system"] == r[1] for r in rows)
    try:
        app.table("Product data issues").locator("tbody tr", has_text=issue["issue"]).first.click()
        drawer = page.get_by_role("dialog")
        drawer.get_by_role("button", name="Corrected").click()
        drawer.get_by_label("Note for the next person").fill("Value taken from the data sheet.")
        drawer.get_by_role("button", name="Save").click()
        app.gone(drawer)
        assert float(app.kpi("Data quality score")) > score
        after = app.api("product-data")
        changed = [
            i for i in after["issues"] if i["status"] == "Corrected" and i["note"] == "Value taken from the data sheet."
        ]
        assert len(changed) == 1 and changed[0]["sku_code"] == issue["sku_code"]
        page.get_by_role("group", name="Status").get_by_role("button", name="Corrected").click()
        assert any(
            issue["product_name"] in r[0] and r[2] == changed[0]["issue"] for r in app.rows("Product data issues")
        )
    finally:
        old = {i["issue_id"]: i for i in before["issues"]}
        for i in app.api("product-data")["issues"]:
            if (i["status"], i["note"]) != (old[i["issue_id"]]["status"], old[i["issue_id"]]["note"]):
                app.api(
                    f"product-data/{i['issue_id']}",
                    "PATCH",
                    {"status": old[i["issue_id"]]["status"], "note": old[i["issue_id"]]["note"] or ""},
                )
    assert app.api("product-data")["systems"] == before["systems"]


# ---------------------------------------------------------------- business case


def test_business_case(app):
    page = app.open("/commercialization")
    case = app.api("commercialization")["case"]

    def check(changes: dict) -> None:
        r = ecoshield.evaluate(case["facts"], changes)
        assert app.kpi("Net present value") == usd(r["npv"]) and app.kpi("Return on investment") == f"{r['roi']:.0%}"
        assert app.kpi("Internal rate of return") == ("–" if r["irr"] is None else pct(r["irr"]))
        plan = page.locator("[data-plan] tr", has_text="Free cash flow").inner_text().split("\t")
        assert [t.strip() for t in plan[1:]] == [usd(y["cash_flow"]) for y in r["years"]]

    check({})
    advice = lambda: app.card("Recommendation").inner_text()
    assert "Go to the next gate, with conditions" in advice()
    app.choose("Scenario", "Worst")
    check(case["inputs"]["scenarios"]["Worst case"])
    assert "Do not release the capital" in advice()
    app.choose("Scenario", "Best")
    check(case["inputs"]["scenarios"]["Best case"])
    page.get_by_role("button", name="Reset", exact=True).click()
    app.slide(case["inputs"]["assumptions"]["cannibalization"]["label"], 0.5)
    check({"cannibalization": 0.5})


# ---------------------------------------------------------------- assistant


def ask(app, question: str):
    n = app.page.locator("[data-answer]").count()
    app.page.get_by_label("Your question").fill(question)
    app.page.keyboard.press("Enter")
    app.page.wait_for_function("n => document.querySelectorAll('[data-answer]').length > n", arg=n, timeout=60_000)
    return app.page.locator("[data-answer]").last


def test_the_questions_managers_ask(app):
    """Each suggestion: the text on the screen is the checked answer of the API, with its calculation and a chart or a table."""
    page = app.open("/assistant")
    questions = app.api("assistant")["suggestions"]
    assert len(questions) == 12
    page.get_by_role("button", name=questions[0]).click()
    page.locator("[data-answer]").first.wait_for(timeout=60_000)
    for i, q in enumerate(questions):
        card = page.locator("[data-answer]").first if i == 0 else ask(app, q)
        expected = app.api("assistant", "POST", {"question": q})
        text = card.inner_text()
        assert card.get_attribute("data-answer") == "ok" and expected["answered"], q
        answer = expected["answer"]
        assert card.locator("[data-headline]").inner_text() == answer["headline"], q
        assert all(p in text for p in answer["points"] + answer["actions"]), q
        assert "n/a" not in text and (answer["chart"] or answer["table"]), q
        if answer["chart"]:
            assert card.locator("[data-chart], table").count() >= 1, q
        card.get_by_role("button", name="How this was calculated").click()
        assert re.search(r"\bSELECT\b", card.locator("pre").first.inner_text(), re.I), q
    page.get_by_role("button", name="Clear answers").click()
    assert page.locator("[data-answer]").count() == 0


def test_the_assistant_follows_the_filters_and_refuses(app):
    app.open("/assistant?period=quarter&region=South")
    card = ask(app, "Why did profitability change?")
    q = next(p for p in app.api("meta")["periods"] if p["id"] == "quarter")
    expected = app.api(
        "assistant",
        "POST",
        {"question": "Why did profitability change?", "start": q["start"], "end": q["end"], "region": "South"},
    )
    assert (
        card.locator("[data-headline]").inner_text() == expected["answer"]["headline"] and "South" in card.inner_text()
    )
    for q in ("What is DuPont's market share?", "Write a poem about rain", "DROP TABLE core.sales"):
        refused = ask(app, q)
        assert refused.get_attribute("data-answer") == "refused" and "$" not in refused.inner_text()


def test_sql_console(app):
    page = app.open("/assistant")
    app.tab("SQL console")
    page.get_by_role("button", name="Run query").click()
    app.table("Query result").wait_for()
    families = {f["name"]: f["net_sales"] for f in app.api("overview")["families"]}
    assert (
        {r[0]: float(r[1].replace(",", "")) for r in app.rows("Query result")}
        == {k: round(v) for k, v in families.items()}
    )
    for example in ("States with the most permits per distributor", "Price recommendations"):
        page.get_by_role("button", name=example).click()
        page.get_by_role("button", name="Run query").click()
        app.ready()
        page.wait_for_function("!document.querySelector('main form button[disabled]')")
        assert len(app.rows("Query result")) >= 10
    for sql, message in (
        ("DELETE FROM core.sales", "SELECT"),
        ("SELECT * FROM pg_shadow", "is blocked: pg_shadow"),
        ("SELECT nothing FROM mart.sales_cube", "PostgreSQL"),
    ):
        page.get_by_label("SQL statement").fill(sql)
        with app.expecting("400"):
            with page.expect_response("**/api/assistant/sql"):
                page.get_by_role("button", name="Run query").click()
            page.get_by_role("alert").filter(has_text=message).wait_for()
    assert app.api("overview")["kpis"]["net_sales"]["value"] > 0


# ---------------------------------------------------------------- files

KINDS = [
    ("Excel workbook", "excel", ".xlsx", "xl/workbook.xml"),
    ("PowerPoint slides", "powerpoint", ".pptx", "ppt/presentation.xml"),
    ("PDF report", "pdf", ".pdf", None),
]


def is_complete(content: bytes, part: str | None) -> bool:
    if part is None:
        return content.startswith(b"%PDF") and content.rstrip().endswith(b"%%EOF")
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        return z.testzip() is None and part in z.namelist()


@pytest.mark.parametrize("label, kind, ending, part", KINDS, ids=[k[1] for k in KINDS])
def test_export_menu(app, label, kind, ending, part):
    page = app.open("/?period=quarter&family=Straight+Flashing")
    page.get_by_role("button", name="Export", exact=True).click()
    name, content = app.save(page.get_by_role("menuitem", name=label))
    assert name.endswith(ending) and len(content) > 8_000 and is_complete(content, part)
    page.keyboard.press("Escape")
    app.gone(page.get_by_role("menu"))


def test_export_error_is_shown(app):
    page = app.open("/")
    page.route("**/api/exports/pdf*", lambda r: r.fulfill(status=503, json={"detail": "x"}))
    page.get_by_role("button", name="Export", exact=True).click()
    with app.expecting("503"):
        page.get_by_role("menuitem", name="PDF report").click()
        page.get_by_role("menu").get_by_role("alert").wait_for()
    assert "The file could not be created (503)" in page.get_by_role("menu").inner_text()


def test_reports_page(app):
    page = app.open("/reports")
    name, content = app.save(page.locator('[data-export="pdf"]'))
    assert name.endswith(".pdf") and is_complete(content, None)
    files = {f["name"]: f["size"] for f in app.api("deliverables")}
    assert len(files) >= 9
    shown = page.get_by_role("button", name=re.compile("^Download .+")).evaluate_all(
        "all => all.map((b) => b.getAttribute('aria-label').slice(9))"
    )
    assert sorted(shown) == sorted(files)
    for f, size in files.items():
        name, content = app.save(page.get_by_role("button", name=f"Download {f}", exact=True))
        assert name == f and len(content) == size
    status = app.api("status")
    assert app.kpi("Data checks passed") == str(len(status["checks"])) and all(c["passed"] for c in status["checks"])
    assert app.kpi("Unusual movements") == str(len(status["anomalies"]))
