"""The pricing simulator: what the browser shows must equal the Python calculation for the same settings."""

from __future__ import annotations

import csv
import io

import pytest

from weatheriq.analytics import simulator
from weatheriq.text import pct, usd


@pytest.fixture
def sim(app):
    app.open("/pricing")
    app.data = app.api("pricing")
    app.elastic = {e["family"]: e for e in app.data["elasticity"]}
    app.now = simulator.simulate(app.data["base"], app.elastic)
    return app


def check(app, settings: dict, scenario: str = "Expected case") -> dict:
    """Compares the result table and the three scenario cards with Python."""
    results = simulator.scenarios(app.data["base"], app.elastic, settings)
    for name, r in results.items():
        change = r["contribution_change"]
        card = app.page.locator(f'[data-scenario="{name}"]').inner_text()
        assert ("$0" if abs(change) < 0.5 else usd(change, True)) in card.split(
            "\n"
        ) and f"margin {pct(r['total']['contribution_margin'])}" in card, (name, card)
    t = results[scenario]["total"]
    new = lambda label: app.page.locator(f'[data-new="{label}"]').inner_text()
    for label, key in (
        ("List sales", "gross_sales"),
        ("Rebates", "rebate"),
        ("Net sales", "net_sales"),
        ("Gross profit", "gross_profit"),
        ("Contribution", "contribution"),
    ):
        assert new(label) == usd(t[key]), label
    assert (
        new("Discounts") == usd(t["standard_discount"] + t["special_discount"]) and new("Units") == f"{t['units']:,.0f}"
    )
    assert new("Gross margin") == pct(t["gross_margin"]) and new("Contribution margin") == pct(t["contribution_margin"])
    return results[scenario]


def test_start_equals_the_last_12_months(sim):
    r = check(sim, {})
    assert r["contribution_change"] == pytest.approx(0, abs=0.01)
    assert sim.page.get_by_text("Nothing is changed yet").is_visible()
    assert usd(r["total"]["net_sales"]) == usd(sim.api("overview")["kpis"]["net_sales"]["value"])


@pytest.mark.parametrize(
    "changes",
    [
        {"price": 0.03},
        {"material": 0.08, "conversion": 0.08, "overhead": 0.08},
        {"price": -0.05, "market": 0.1, "freight": -0.1},
        {"discount_points": -0.0125, "leakage_recovered": 0.5, "rebate_points": 0.005},
        {"price": 0.1, "fixed_overhead": True, "market": -0.15},
    ],
    ids=["price", "manufacturing cost", "price cut", "discounts", "fixed overhead"],
)
def test_sliders(sim, changes):
    names = {
        "price": "List price, all products",
        "material": "Material cost",
        "conversion": "Conversion cost",
        "overhead": "Plant overhead",
        "freight": "Freight cost",
        "market": "Expected sales volume",
        "discount_points": "Standard discounts",
        "leakage_recovered": "Discount leakage recovered",
        "rebate_points": "Rebate rate",
    }
    for key, value in changes.items():
        if key == "fixed_overhead":
            sim.page.get_by_label("Plant overhead stays the same when volume changes").check()
        else:
            sim.slide(names[key], value)
    r = check(sim, changes)
    text = sim.page.locator("[data-break-even]").inner_text()
    even = r["break_even_volume"]
    assert pct(abs(even)) in text and ("may fall" in text) == (even < 0)
    for name in ("Worst case", "Best case"):
        sim.page.locator(f'[data-scenario="{name}"]').click()
        check(sim, changes, name)
    assert sim.page.get_by_role("heading", name="Where the change comes from").is_visible()
    sim.page.get_by_role("button", name="Reset", exact=True).click()
    check(sim, {}, "Best case")


def test_family_and_product_prices(sim):
    page = sim.page
    page.get_by_role("button", name="List price by product family").click()
    sim.slide("Straight Flashing", 0.05)
    sim.slide("Seam Tapes", -0.02)
    settings = {"family_price": {"Straight Flashing": 0.05, "Seam Tapes": -0.02}, "sku_price": {}}
    check(sim, settings)
    p = sim.data["base"][0]
    page.get_by_label("Search Simulation by product").fill(p["sku_code"])
    page.get_by_label(f"List price change of {p['product_name']} in percent").fill("4")
    settings["sku_price"][p["sku_code"]] = 0.04
    r = check(sim, settings)
    row = sim.rows("Simulation by product")[0]
    one = next(x for x in r["products"] if x["sku_code"] == p["sku_code"])
    assert (
        usd(one["contribution"]) in row
        and usd(one["contribution_now"]) in row
        and f"{one['units'] / p['units'] - 1:+.1%}" in row
    )
    sim.slide("List price, all products", 0.02)  # one price for all replaces the single prices
    check(sim, {"price": 0.02})


def test_recommended_prices(sim):
    page = sim.page
    page.get_by_role("button", name="Use the recommended prices").click()
    good = [a for a in sim.data["actions"] if a["change_pct"] > 0 and a["decision"] != "Test first"]
    assert page.get_by_text(f"{len(good)} recommended price changes are set").is_visible()
    r = check(sim, {"sku_price": {a["sku_code"]: a["change_pct"] for a in good}})
    assert r["contribution_change"] == pytest.approx(sum(a["contribution_effect"] for a in good), rel=0.02)


def test_best_prices_keep_the_limits(sim):
    page = sim.page
    sim.slide("Largest change per product", 0.03)
    sim.slide("Keep net sales at", 1)
    page.get_by_role("button", name="Find best prices").click()
    page.get_by_text("price changes set, within").wait_for()
    prices = {}
    while True:
        for box in page.get_by_label("List price change of").all():
            prices[
                box.get_attribute("aria-label").removeprefix("List price change of ").removesuffix(" in percent")
            ] = (float(box.input_value()) / 100)
        if page.get_by_role("button", name="Next page").first.is_disabled():
            break
        page.get_by_role("button", name="Next page").first.click()
    codes = {p["product_name"]: p["sku_code"] for p in sim.data["base"]}
    r = check(sim, {"sku_price": {codes[n]: v for n, v in prices.items()}})
    assert len(prices) == 50 and max(map(abs, prices.values())) <= 0.03 + 1e-9
    assert r["total"]["net_sales"] >= sim.now["total"]["net_sales"] * 0.9995 and r["contribution_change"] > 1e6
    capped = {a["product_name"] for a in sim.data["actions"] if (a["market_gap_pct"] or 0) > 0.3}
    assert capped and all(
        prices[n] <= 0 for n in capped
    ), "no increase where the shelf price is already far above other brands"


def test_rebate_program(sim):
    page, d = sim.page, sim.data
    sim.tab("Rebate program")
    cost = lambda: page.locator("[data-rebate-cost]").inner_text()
    now = simulator.rebate_program(d["partners"], d["tiers"])
    assert cost() == usd(now["cost"])
    page.get_by_label("Gold: rebate rate in percent").fill("4")
    page.get_by_label("Silver: yearly sales from").fill("400000")
    tiers = [
        t
        | (
            {"rebate_rate": 0.04}
            if t["tier"] == "Gold"
            else {"min_yearly_sales": 400_000} if t["tier"] == "Silver" else {}
        )
        for t in d["tiers"]
    ]
    assert cost() == usd(simulator.rebate_program(d["partners"], tiers)["cost"])
    sim.slide("Growth bonus", 0.01)
    sim.slide("Growth needed for the bonus", 0.1)
    page.get_by_label("Upgrade automatically").check()
    new = simulator.rebate_program(d["partners"], tiers, 0.01, 0.1, automatic=True)
    assert (
        cost() == usd(new["cost"])
        and usd(new["cost"] - now["cost"])
        in sim.card("Assumptions").locator("xpath=following::*[@data-rebate-cost]/..").inner_text()
    )
    page.get_by_role("button", name="Today’s program").click()
    assert cost() == usd(now["cost"])


def test_save_load_and_delete_a_scenario(sim):
    page = sim.page
    sim.slide("List price, all products", 0.04)
    sim.tab("Saved")
    page.get_by_label("Scenario name").fill("Spring increase")
    page.get_by_role("button", name="Save current settings").click()
    page.reload()
    sim.ready()
    check(sim, {})
    sim.tab("Saved (1)")
    assert usd(simulator.simulate(sim.data["base"], sim.elastic, {"price": 0.04})["contribution_change"]) in " ".join(
        sim.rows("Saved scenarios")[0]
    )
    page.get_by_role("button", name="Load", exact=True).click()
    check(sim, {"price": 0.04})
    page.get_by_role("button", name="Delete Spring increase").click()
    assert (
        page.get_by_text("No scenario saved yet").is_visible()
        and page.evaluate("localStorage.getItem('scenarios')") == "[]"
    )


@pytest.mark.parametrize(
    "tab, table, key",
    [
        ("Recommended", "Recommended prices", "actions"),
        ("By customer", "Customer prices", "customers"),
        ("Elasticity", "Price elasticity", "elasticity"),
    ],
)
def test_lists_can_be_downloaded(sim, tab, table, key):
    sim.tab(tab)
    name, content = sim.save(
        sim.page.get_by_role("tablist", name="Details").locator("xpath=../..").get_by_role("button", name="CSV")
    )
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    assert name == table.lower().replace(" ", "-") + ".csv" and len(rows) == len(sim.data[key])
    if key != "elasticity":
        assert sum(float(r["Contribution a year"]) for r in rows) == pytest.approx(
            sum(r["contribution_effect"] for r in sim.data[key])
        )
