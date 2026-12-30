"""Global filters, drill-down, map, tables, drawers, and the loading, empty and error states."""

from __future__ import annotations

import csv
import io
import re

import pytest

from weatheriq.text import pct, usd

SHOWN = {
    "net_sales": "Net sales",
    "gross_profit": "Gross profit",
    "gross_margin": "Gross margin",
    "contribution_margin": "Contribution margin",
    "asp": "Average selling price",
    "realization": "Price realization",
}


def expected(k: dict) -> dict:
    """The KPI texts of the overview for an answer of the API."""
    text = {"net_sales": usd, "gross_profit": usd, "asp": lambda v: f"${v:,.2f}"}
    return {label: text.get(i, pct)(k[i]["value"]) for i, label in SHOWN.items()}


def shown(app) -> dict:
    return {label: app.kpi(label) for label in SHOWN.values()}


def amount(text: str) -> float:
    """$1.25M becomes 1250000, -3.4% becomes -0.034."""
    n = float(re.sub(r"[^\d.\-]", "", text))
    return n * {"B": 1e9, "M": 1e6, "K": 1e3, "%": 0.01}.get(text.strip()[-1], 1)


# ---------------------------------------------------------------- filters


@pytest.mark.parametrize("period", ["last_12", "quarter", "ytd", "last_year", "all"])
def test_every_period(app, period):
    page = app.open("/")
    dates = next(p for p in app.api("meta")["periods"] if p["id"] == period)
    if period != "last_12":
        app.filter("Period", period)
        assert f"period={period}" in page.url
    assert shown(app) == expected(app.api("overview", start=dates["start"], end=dates["end"])["kpis"])


def test_all_filters_together(app):
    page = app.open("/")
    everything = shown(app)
    q = next(p for p in app.api("meta")["periods"] if p["id"] == "quarter")
    for label, value in (
        ("Period", "quarter"),
        ("Product family", "Straight Flashing"),
        ("Region", "South"),
        ("Channel", "Pro Dealer"),
    ):
        app.filter(label, value)
    answer = app.api(
        "overview", start=q["start"], end=q["end"], family="Straight Flashing", region="South", channel="Pro Dealer"
    )
    filtered = shown(app)
    assert filtered == expected(answer["kpis"]) and filtered != everything
    assert "No budget at channel level" in page.locator('[data-kpi="Net sales"]').inner_text()
    assert {r[0] for r in app.rows("Product families")} == {"Straight Flashing"} and {
        r[0] for r in app.rows("Sales channels")
    } == {"Pro Dealer"}

    page.get_by_role("navigation", name="Pages").get_by_role(
        "link", name="Sales Analytics"
    ).click()  # the filters stay on the next page
    app.arrive("Sales Analytics")
    assert app.kpi("Net sales") == filtered["Net sales"]
    page.reload()  # and a filtered view can be shared as a link
    app.ready()
    assert app.kpi("Net sales") == filtered["Net sales"]
    assert page.get_by_label("Region", exact=True).input_value() == "South"

    page.get_by_role("button", name="Clear filters").click()
    app.ready()
    assert (
        app.kpi("Net sales") == everything["Net sales"]
        and "?" not in page.url
        and page.get_by_role("button", name="Clear filters").count() == 0
    )


def test_custom_period(app):
    page = app.open("/")
    app.filter("Period", "custom")
    app.filter("From", "2024-03")
    app.filter("to", "2024-05")
    assert shown(app) == expected(app.api("overview", start="2024-03", end="2024-05")["kpis"])
    app.filter("From", "2025-01")  # an end before the start moves with it
    assert page.get_by_label("to", exact=True).input_value() == "2025-01"
    assert app.kpi("Net sales") == usd(
        app.api("overview", start="2025-01", end="2025-01")["kpis"]["net_sales"]["value"]
    )


def test_first_year_has_no_comparison(app):
    app.open("/sales?period=custom&start=2021-01&end=2021-12")
    assert "No comparison" in app.page.locator('[data-kpi="Net sales"]').inner_text()
    assert app.page.get_by_text("No earlier year to compare with").is_visible()


# ---------------------------------------------------------------- drill-down


def test_from_region_to_state(app):
    page = app.open("/sales")
    regions = {r[0]: amount(r[1]) for r in app.rows("Sales by region")}
    assert sum(regions.values()) == pytest.approx(amount(app.kpi("Net sales")), rel=0.002)
    app.table("Sales by region").get_by_role("button", name="Midwest").click()
    states = {r[0]: amount(r[1]) for r in app.rows("Sales by state")}
    assert (
        len(states) == 12 and "Ohio" in states and sum(states.values()) == pytest.approx(regions["Midwest"], rel=0.005)
    )
    page.get_by_role("navigation", name="Drill-down level").get_by_role("button", name="All regions").click()
    assert len(app.rows("Sales by region")) == 4


def test_from_family_to_product(app):
    page = app.open("/sales")
    app.choose("Break down by", "Product")
    families = {r[0]: amount(r[1]) for r in app.rows("Sales by family")}
    assert len(families) == 7
    app.table("Sales by family").get_by_role("button", name="Residential Wraps").click()
    lines = {r[0]: amount(r[1]) for r in app.rows("Sales by product line")}
    assert sum(lines.values()) == pytest.approx(families["Residential Wraps"], rel=0.005)
    first = next(iter(lines))
    app.table("Sales by product line").get_by_role("button", name=first).click()
    products = {r[0]: amount(r[1]) for r in app.rows("Sales by product")}
    assert sum(products.values()) == pytest.approx(lines[first], rel=0.005)
    level = page.get_by_role("navigation", name="Drill-down level")
    assert level.inner_text().split("\n") == ["All families", "Residential Wraps", first]
    level.get_by_role("button", name="Residential Wraps").click()
    assert set(lines) == {r[0] for r in app.rows("Sales by product line")}
    app.choose("Break down by", "Channel")
    assert len(app.rows("Sales by channel")) == 5


def test_map(app):
    page = app.open("/")
    states = {s["name"]: s for s in app.api("overview")["states"]}
    chart = app.chart("Sales by state")
    box = chart.bounding_box()
    scale = min(
        box["width"] / 975, (box["height"] - 38) / 610
    )  # the map is drawn 975 x 610 and fitted into the chart, above the color scale
    chart.click(
        position={
            "x": (box["width"] - 975 * scale) / 2 + 430 * scale,
            "y": 2 + (box["height"] - 38 - 610 * scale) / 2 + 470 * scale,
        }
    )
    panel = page.locator("[data-state-panel]")
    assert panel.get_by_role("heading").inner_text() == "Texas South"
    assert (
        usd(states["TX"]["net_sales"]) in panel.inner_text()
        and pct(states["TX"]["contribution_margin"]) in panel.inner_text()
    )
    panel.get_by_role("button", name="Filter to South").click()
    app.ready()
    assert "region=South" in page.url and app.kpi("Net sales") == usd(
        app.api("overview", region="South")["kpis"]["net_sales"]["value"]
    )
    page.get_by_role("button", name="Close state details").click()
    app.gone(panel)
    page.get_by_role("button", name="Clear filters").click()
    app.ready()
    for option, key in (("Growth", "growth"), ("Margin", "contribution_margin"), ("Net sales", "net_sales")):
        app.choose("Map metric", option)
        best = max(states.values(), key=lambda s: s[key] if s[key] is not None else -9)["name"]
        name = next(s["state_name"] for s in app.api("meta")["states"] if s["state"] == best)
        assert (
            page.get_by_role("heading", name="Highest").locator("..").get_by_role("button").first.inner_text() == name
        )


# ---------------------------------------------------------------- tables and drawers


def test_sort_search_pages_and_csv(app):
    page = app.open("/products")
    table = app.table("Product portfolio")
    data = app.api("products")["products"]
    assert app.rows("Product portfolio")[0][0].startswith(max(data, key=lambda p: p["net_sales"])["product_name"])
    head = table.get_by_role("columnheader", name="Net sales")
    assert head.get_attribute("aria-sort") == "descending"
    head.get_by_role("button").click()
    assert head.get_attribute("aria-sort") == "ascending"
    assert app.rows("Product portfolio")[0][0].startswith(min(data, key=lambda p: p["net_sales"])["product_name"])
    page.get_by_role("button", name="Next page").click()
    assert (
        page.get_by_text(f"16 to 30 of {len(data)}").is_visible()
        and page.get_by_role("button", name="Previous page").is_enabled()
    )

    search = page.get_by_label("Search Product portfolio")
    search.fill("flexwrap")
    found = [
        p
        for p in data
        if "flexwrap" in f"{p['product_name']} {p['sku_code']} {p['family']} {p['product_line']}".lower()
    ]
    assert 0 < len(found) == len(app.rows("Product portfolio")) < len(data)
    name, content = app.save(page.get_by_role("button", name="CSV").first)
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    assert name == "product-portfolio.csv" and len(rows) == len(found)
    assert sum(float(r["Net sales"]) for r in rows) == pytest.approx(sum(p["net_sales"] for p in found))
    search.fill("no such product")
    assert page.get_by_text("Nothing matches").is_visible()


def test_price_action_filter(app):
    page = app.open("/products")
    data = app.api("products")["products"]
    group = page.get_by_role("group", name="Price action")
    for button in group.get_by_role("button").all():
        button.click()
        kind = next(k for k in ("Test first", "Catch up", "Raise", "Hold") if k in button.inner_text())
        assert button.get_attribute("aria-pressed") == "true"
        assert len(app.rows("Product portfolio")) == min(sum(p["decision"] == kind for p in data), 15)
        button.click()
        assert button.get_attribute("aria-pressed") == "false"


def test_product_details(app):
    page = app.open("/products")
    page.get_by_label("Search Product portfolio").fill("HW-108-150")
    row = app.table("Product portfolio").locator("tbody button").first
    row.click()
    drawer = page.get_by_role("dialog")
    drawer.get_by_role("heading", name="Specifications").wait_for()
    app.ready()
    p = app.api("products/HW-108-150")
    assert (
        "sku=HW-108-150" in page.url
        and p["product"]["product_name"] in drawer.get_by_role("heading").first.inner_text()
    )
    assert drawer.locator("[data-chart]").count() >= 1
    page.keyboard.press("Escape")
    app.gone(drawer)
    assert "sku=" not in page.url
    assert row.evaluate("e => e === document.activeElement"), "the focus returns to the row"


def test_unknown_product_shows_an_error(app):
    page = app.page
    with app.expecting("404"):
        page.goto(app.url + "/products?sku=NO-SUCH-SKU")
        page.get_by_role("dialog").get_by_role("alert").wait_for(timeout=30_000)
    assert "Unknown product code" in page.get_by_role("dialog").inner_text()
    page.get_by_role("button", name="Close", exact=True).click()
    app.gone(page.get_by_role("dialog"))


def test_customer_details(app):
    page = app.open("/customers")
    top = app.api("customers")["customers"][0]
    app.table("Customers").get_by_role("button", name=top["customer_name"]).click()
    drawer = page.get_by_role("dialog", name=top["customer_name"])
    drawer.get_by_role("heading", name="Last 12 months").wait_for()
    app.ready()
    text = drawer.inner_text()
    assert usd(top["net_sales"]) in text and pct(top["margin"]) in text
    page.get_by_role("button", name="Close details").click(position={"x": 20, "y": 300})
    app.gone(drawer)


def test_flagged_distributors(app):
    app.open("/customers")
    data = app.api("customers")["distributors"]
    flagged = [d for d in data if d["flagged"]]
    assert app.kpi("Distributors above policy") == str(len(flagged)) == str(len(app.rows("Distributors")))
    app.choose("Distributors", "All")
    app.page.get_by_label("Search Distributors").fill(flagged[0]["distributor_name"])
    assert "Above policy" in app.rows("Distributors")[0][1]


def test_charts_have_numbers_too(app):
    page = app.open("/")
    page.get_by_role("button", name=re.compile("^Show the numbers: Net sales by month")).click()
    months = app.api("overview")["trend"]
    rows = app.card("Net sales by month").locator("tbody tr").all_inner_texts()
    assert len(rows) == len(months) and usd(months[-1]["net_sales"]) in "".join(rows)
    page.get_by_role("button", name=re.compile("^Show the chart: Net sales by month")).click()
    app.choose("Compare with", "Last year")
    app.choose("Measure", "Gross profit")
    assert page.get_by_role("heading", name="Gross profit by month").is_visible()


# ---------------------------------------------------------------- loading, empty and error


def test_loading_and_error_states(app):
    page = app.open("/reports")
    held = []
    page.route("**/api/sales?*", lambda r: held.append(r))
    page.get_by_role("navigation", name="Pages").get_by_role("link", name="Sales Analytics").click()
    page.locator("[role=status]", has_text="Loading").wait_for()
    page.wait_for_function("document.querySelectorAll('[role=status]').length === 1")
    with app.expecting("503"):
        held.pop().fulfill(status=503, json={"detail": "The database could not answer this request."})
        for _ in range(8):  # the app tries again by itself before it shows an error
            page.wait_for_timeout(500)
            if held:
                held.pop().fulfill(status=503, json={"detail": "The database could not answer this request."})
            if page.get_by_role("alert").count():
                break
        assert "The database could not answer this request." in page.get_by_role("alert").inner_text()
    page.unroute("**/api/sales?*")
    page.get_by_role("button", name="Try again").click()
    app.ready()
    assert app.kpi("Net sales").startswith("$") and page.get_by_role("alert").count() == 0


def test_server_that_does_not_answer(app):
    page = app.open("/reports")
    page.route("**/api/overview?*", lambda r: r.abort())
    with app.expecting("ERR_FAILED"):
        page.get_by_role("navigation", name="Pages").get_by_role("link", name="Executive Overview").click()
        page.get_by_role("alert").wait_for(timeout=30_000)
        assert "The server does not answer" in page.get_by_role("alert").inner_text()
    page.unroute("**/api/overview?*")
    page.get_by_role("button", name="Try again").click()
    app.ready()
    assert app.kpi("Net sales").startswith("$")
