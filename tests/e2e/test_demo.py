"""The static demo: recorded answers instead of a server. It is served from a subfolder, as on a website with other pages.

Needs frontend/dist-demo, see tools/record_demo.py.
"""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from weatheriq.text import usd

from .test_pages import BROKEN, CHARTS, PAGES
from .test_workflows import ask, is_complete

DEMO = Path(__file__).parents[2] / "frontend" / "dist-demo"
pytestmark = pytest.mark.skipif(
    not (DEMO / "demo" / "meta.json").is_file(), reason="The demo is not recorded. See tools/record_demo.py"
)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


@pytest.fixture(scope="session")
def url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(DEMO.parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/{DEMO.name}/#"
    server.shutdown()


def recorded(name: str):
    return json.loads((DEMO / "demo" / f"{name}.json").read_text(encoding="utf-8"))


def period(name: str) -> str:
    p = next(p for p in recorded("meta")["periods"] if p["id"] == name)
    return f"{p['start']}_{p['end']}"


@pytest.mark.parametrize("path", PAGES)
def test_page(app, path):
    page = app.open(path)
    assert page.get_by_role("heading", level=1).inner_text() == PAGES[path]
    text = page.locator("body").inner_text()
    assert not BROKEN.search(text), BROKEN.search(text)
    assert "Online demo with recorded answers" in text and "synthetic" in text
    assert page.locator("[data-chart]").count() >= CHARTS.get(path, 0)


def test_one_filter_at_a_time(app):
    page = app.open("/sales")
    app.filter("Product family", "Straight Flashing")
    assert app.kpi("Net sales") == usd(
        recorded(f"sales_{period('last_12')}_straight-flashing")["kpis"]["net_sales"]["value"]
    )
    app.filter("Region", "South")
    filters = page.get_by_role("group", name="Filters")
    assert filters.get_by_label("Product family", exact=True).input_value() == ""
    assert app.kpi("Net sales") == usd(recorded(f"sales_{period('last_12')}_south")["kpis"]["net_sales"]["value"])
    app.filter("Period", "quarter")
    assert filters.get_by_label("Region", exact=True).input_value() == ""
    assert app.kpi("Net sales") == usd(recorded(f"sales_{period('quarter')}")["kpis"]["net_sales"]["value"])
    page.get_by_role("button", name="Clear filters").click()
    app.ready()
    assert app.kpi("Net sales") == usd(recorded(f"sales_{period('last_12')}")["kpis"]["net_sales"]["value"])


def test_a_link_with_two_filters_says_what_to_do(app):
    with app.expecting("404"):
        page = app.open("/sales?family=Straight+Flashing&region=South")
        page.get_by_role("alert").first.wait_for()
    assert "Clear the filters and choose one" in page.get_by_role("alert").first.inner_text()
    page.get_by_role("button", name="Clear filters").click()
    app.ready()
    assert page.get_by_role("alert").count() == 0 and app.kpi("Net sales")


def test_product_and_customer_details(app):
    page = app.open("/products")
    app.table("Product portfolio").locator("tbody tr").first.click()
    page.get_by_role("dialog").get_by_role("heading").first.wait_for()
    page.get_by_role("button", name="Close", exact=True).click()
    app.gone(page.get_by_role("dialog"))
    page = app.open("/customers")
    app.table("Customers").locator("tbody tr").first.click()
    page.get_by_role("dialog").get_by_role("heading").first.wait_for()


def test_the_assistant_answers_the_recorded_questions(app):
    page = app.open("/assistant")
    answers = recorded("answers")
    for question in list(answers)[:4]:
        card = ask(app, question)
        assert card.get_attribute("data-answer") == "ok"
        assert card.locator("[data-headline]").inner_text() == answers[question]["answer"]["headline"]
    other = ask(app, "What is the capital of France?")
    assert "recorded answers to the suggested questions" in other.inner_text()
    app.tab("SQL console")
    page.get_by_role("button", name="Run query").click()
    page.get_by_role("alert").wait_for()
    assert "needs the full version" in page.get_by_role("alert").inner_text()


def test_edits_stay_in_the_browser(app):
    page = app.open("/commercialization")
    app.tab("Launch tracker")
    page.locator('[data-task="4"]').click()
    drawer = page.get_by_role("dialog")
    app.slide("Progress", 85)
    drawer.get_by_role("button", name="Save").click()
    app.gone(drawer)
    page.locator('[data-task="4"]').click()
    assert "85%" in drawer.inner_text()


def test_downloads(app):
    page = app.open("/reports")
    page.get_by_role("button", name="Export", exact=True).click()
    assert "last 12 months" in page.get_by_role("menu").inner_text()
    name, content = app.save(page.get_by_role("menuitem", name="PDF report"))
    assert name == "weatheriq_executive_report.pdf" and is_complete(content, None)
    page.keyboard.press("Escape")
    name, content = app.save(page.get_by_role("button", name="Download weatheriq_financial_model.xlsx", exact=True))
    assert name == "weatheriq_financial_model.xlsx" and is_complete(content, "xl/workbook.xml")
