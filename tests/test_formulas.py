"""Formulas checked against numbers that can be recalculated by hand. No database needed."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from weatheriq import text
from weatheriq.analytics import ecoshield, launch, market_view, metrics, pricing, simulator
from weatheriq.exports import executive
from weatheriq.forecast import evaluate

PRODUCT = {  # 100 units at a list price of $10
    "sku_code": "X",
    "product_name": "Example",
    "family": "F",
    "units": 100.0,
    "gross_sales": 1000.0,
    "trade_discount": 100.0,
    "volume_discount": 30.0,
    "promo_discount": 20.0,
    "special_discount": 50.0,
    "leakage": 20.0,
    "invoiced_sales": 800.0,
    "rebate": 16.0,
    "cash_discount": 8.0,
    "returns": 8.0,
    "net_sales": 768.0,
    "material_cost": 240.0,
    "conversion_cost": 80.0,
    "overhead_cost": 60.0,
    "gross_profit": 388.0,
    "freight_cost": 40.0,
    "commission": 16.0,
    "contribution": 332.0,
}
ELASTIC = {"F": {"estimate": -1.5, "ci_low": -2.0, "ci_high": -1.0}}
NO_REACTION = {"F": {"estimate": 0.0, "ci_low": 0.0, "ci_high": 0.0}}


def run(elastic=ELASTIC, **settings) -> dict:
    return simulator.simulate([PRODUCT], elastic, settings)


# ---------------------------------------------------------------- pricing simulator


def test_no_change_returns_todays_numbers():
    total = run()["total"]
    for key in (
        "units",
        "gross_sales",
        "special_discount",
        "invoiced_sales",
        "rebate",
        "net_sales",
        "material_cost",
        "gross_profit",
        "contribution",
    ):
        assert total[key] == pytest.approx(PRODUCT[key])
    assert total["standard_discount"] == pytest.approx(150)


def test_price_increase_with_customer_reaction():
    volume = 1.1**-1.5
    total = run(price=0.1)["total"]
    assert total["units"] == pytest.approx(100 * volume)
    assert total["net_sales"] == pytest.approx(768 * 1.1 * volume)
    assert total["contribution"] == pytest.approx(((768 - 16) * 1.1 - 240 - 80 - 60 - 40) * volume)


def test_two_points_more_standard_discount():
    total = run(discount_points=0.02)["total"]
    volume = (748.8 / 768) ** -1.5
    assert total["standard_discount"] == pytest.approx(170 * volume)
    assert total["invoiced_sales"] == pytest.approx(780 * volume)
    assert total["net_sales"] == pytest.approx((780 - 15.6 - 7.8 - 7.8) * volume)


def test_recovered_leakage_lowers_only_the_special_discount():
    total = run(NO_REACTION, leakage_recovered=1.0)["total"]
    assert total["special_discount"] == pytest.approx(30)
    assert total["invoiced_sales"] == pytest.approx(820)


def test_cost_changes_do_not_move_volume():
    r = run(material=0.08, conversion=0.08, overhead=0.08)
    assert r["volume_change"] == pytest.approx(0)
    assert r["contribution_change"] == pytest.approx(-0.08 * (240 + 80 + 60))


def test_fixed_overhead_does_not_fall_with_volume():
    assert run(market=-0.1, fixed_overhead=True)["total"]["overhead_cost"] == pytest.approx(60)
    assert run(market=-0.1)["total"]["overhead_cost"] == pytest.approx(54)


@pytest.mark.parametrize("fixed", [False, True])
def test_break_even_volume_brings_todays_contribution(fixed):
    needed = run(NO_REACTION, price=-0.05, fixed_overhead=fixed)["break_even_volume"]
    assert needed > 0
    assert run(NO_REACTION, price=-0.05, fixed_overhead=fixed, market=needed)["contribution_change"] == pytest.approx(
        0, abs=1e-9
    )


def test_product_price_beats_family_price_beats_general_price():
    settings = {"price": 0.01, "family_price": {"F": 0.02}, "sku_price": {"X": 0.03}}
    assert run(**settings)["products"][0]["price_change"] == 0.03
    assert run(price=0.01, family_price={"F": 0.02})["products"][0]["price_change"] == 0.02


def test_scenarios_are_ordered():
    found = simulator.scenarios([PRODUCT], ELASTIC, {"price": 0.03})
    assert (
        found["Worst case"]["contribution_change"]
        < found["Expected case"]["contribution_change"]
        < found["Best case"]["contribution_change"]
    )


def test_rebate_program():
    tiers = [
        {"tier": "Silver", "min_yearly_sales": 250_000, "rebate_rate": 0.02},
        {"tier": "Base", "min_yearly_sales": 0, "rebate_rate": 0.01},
        {"tier": "Gold", "min_yearly_sales": 1_000_000, "rebate_rate": 0.03},
    ]
    partners = [
        {"sales": 100_000, "prior_sales": 100_000, "agreement_tier": "Gold"},  # agreed Gold, reached Base
        {"sales": 1_200_000, "prior_sales": 1_190_000, "agreement_tier": "Silver"},  # reached Gold, agreed Silver
        {"sales": 300_000, "prior_sales": 200_000, "agreement_tier": "Silver"},  # grew by 50%
    ]
    today = simulator.rebate_program(partners, tiers)
    assert [p["tier"] for p in today["partners"]] == ["Base", "Silver", "Silver"]
    assert today["cost"] == pytest.approx(1_000 + 24_000 + 300_000 * 0.025)
    automatic = simulator.rebate_program(partners, tiers, automatic=True)
    assert automatic["cost"] == pytest.approx(1_000 + 36_000 + 300_000 * 0.025)


# ---------------------------------------------------------------- elasticity


def _panel(rng: np.random.Generator, beta: float) -> pd.DataFrame:
    """12 products, 4 regions, 36 months. Pack size and season move both price and demand, which misleads a simple regression."""
    product, region, month = (v.ravel() for v in np.meshgrid(np.arange(12), np.arange(4), np.arange(36), indexing="ij"))
    size, season = rng.normal(0, 0.8, 12)[product], rng.normal(0, 0.15, (4, 36))[region, month]
    price = np.exp(3 + 0.9 * size + 0.6 * season + rng.normal(0, 0.05, len(product)))
    units = np.exp(8 - 1.5 * size + season + beta * np.log(price) + rng.normal(0, 0.08, len(product)))
    return pd.DataFrame({
        "sku_id": product,
        "region": region,
        "month": month,
        "units": units,
        "price": price,
        "lines": rng.integers(5, 60, len(product)),
    })


def test_elasticity_method_finds_the_true_value_and_its_range_holds():
    rng = np.random.default_rng(7)
    found = [pricing.estimate_elasticity(_panel(rng, -1.2)) for _ in range(80)]
    estimates = np.array([e["estimate"] for e in found])
    covered = np.mean([e["ci_low"] <= -1.2 <= e["ci_high"] for e in found])
    assert estimates.mean() == pytest.approx(-1.2, abs=0.03)
    assert covered >= 0.88  # 95% expected
    assert abs(np.mean([e["naive_estimate"] for e in found]) + 1.2) > 0.5  # the simple line is far off


def test_profit_effect_equals_a_direct_calculation():
    sales, profit = pricing.profit_effect(PRODUCT, 0.03, -1.5)
    units = 1.03**-1.5
    after = 768 * 1.03 * units
    assert sales == pytest.approx(after - 768)
    assert profit == pytest.approx(after - 16 * 1.03 * units - (240 + 80 + 60 + 40) * units - 332)


def test_cautious_case_is_never_weaker_than_the_estimate():
    assert pricing.stressed({"estimate": -1.0, "ci_low": -1.2}) == -1.5
    assert pricing.stressed({"estimate": -1.0, "ci_low": -1.9}) == -1.9


# ---------------------------------------------------------------- periods, ratios, waterfall


def test_periods():
    s = metrics.Scope(dt.date(2025, 12, 1), dt.date(2026, 11, 1))
    assert s.months == 12
    assert (s.shifted(-12).start, s.shifted(-12).end) == (dt.date(2024, 12, 1), dt.date(2025, 11, 1))
    assert s.label == "Dec 2025 to Nov 2026"
    assert metrics.Scope(dt.date(2026, 7, 1), dt.date(2026, 9, 1)).label == "Q3 2026"
    assert metrics.Scope(dt.date(2025, 1, 1), dt.date(2025, 12, 1)).label == "FY 2025"
    assert metrics.add_months(dt.date(2026, 1, 1), -1) == dt.date(2025, 12, 1)


def test_ratios_without_a_base_stay_empty():
    assert metrics.ratio(5, 0) is None
    assert metrics.growth(5, None) is None
    assert metrics.growth(110, 100) == pytest.approx(0.1)


def test_waterfall_steps_lead_to_each_total():
    running = 0.0
    for step in metrics.waterfall(PRODUCT):
        if step["kind"] == "step":
            running += step["value"]
        else:
            assert step["key"] == "gross_sales" or running == pytest.approx(step["value"])
            running = step["value"]


# ---------------------------------------------------------------- investment case


def test_npv_and_irr():
    flows = [-100.0, 60.0, 60.0]
    assert ecoshield.npv(0.1, flows) == pytest.approx(-100 + 60 / 1.1 + 60 / 1.21)
    assert ecoshield.irr(flows) == pytest.approx(0.130662, abs=1e-5)
    assert ecoshield.irr([10.0, 20.0]) is None


FACTS = {
    "units_1": 900_000,
    "units_2to4": 50_000,
    "units_5plus": 400_000,
    "list_price": 190.0,
    "unit_cost": 85.0,
    "realization": 0.77,
    "selling_rate": 0.06,
    "unit_contribution": 48.0,
}


def test_business_case_is_consistent():
    r = ecoshield.evaluate(FACTS)
    flows = [y["cash_flow"] for y in r["years"]]
    assert len(flows) == 6
    assert r["npv"] == pytest.approx(ecoshield.npv(r["assumptions"]["discount_rate"], flows))
    assert sum(y["working_capital"] for y in r["years"]) == pytest.approx(0, abs=1e-6)  # released at the end
    assert sum(y["capex"] for y in r["years"]) == pytest.approx(r["assumptions"]["capex"])
    for y in r["years"][1:]:
        profit = y["contribution"] - y["cannibalized"] - y["marketing"] - y["team"] - y["depreciation"]
        assert y["operating_profit"] == pytest.approx(profit)
        assert y["cash_flow"] == pytest.approx(profit - y["tax"] + y["depreciation"] - y["working_capital"])


def test_more_volume_is_better_and_the_zero_point_is_right():
    assert ecoshield.evaluate(FACTS, {"volume_factor": 1.1})["npv"] > ecoshield.evaluate(FACTS)["npv"]
    zero = ecoshield.solve(FACTS, "volume_factor", 0.1, 5)
    assert zero is not None
    assert ecoshield.evaluate(FACTS, {"volume_factor": zero})["npv"] == pytest.approx(0, abs=1)


# ---------------------------------------------------------------- launch plan

PLAN = [
    {"task_id": 1, "start": dt.date(2027, 1, 4), "due": dt.date(2027, 1, 8), "after": [], "progress": 100},
    {"task_id": 2, "start": dt.date(2027, 1, 11), "due": dt.date(2027, 1, 15), "after": [1], "progress": 40},
    {"task_id": 3, "start": dt.date(2027, 1, 25), "due": dt.date(2027, 1, 29), "after": [2], "progress": 0},
]


def test_schedule_moves_only_what_must_move():
    assert launch.schedule(PLAN) == {t["task_id"]: (t["start"], t["due"]) for t in PLAN}
    late = launch.schedule(PLAN, {1: 3})
    assert late[1] == (dt.date(2027, 1, 4), dt.date(2027, 1, 13))  # three working days more, over the weekend
    assert late[2] == (dt.date(2027, 1, 14), dt.date(2027, 1, 20))
    assert late[3] == (PLAN[2]["start"], PLAN[2]["due"])  # the free week absorbs the delay


def test_due_dates_are_working_days():
    friday, monday = dt.date(2027, 2, 12), dt.date(2027, 2, 15)
    due = [launch.workday(friday + dt.timedelta(days=n - 1), 1) for n in range(4)]
    assert due == [friday, monday, monday, monday]


def test_task_states():
    today = dt.date(2027, 1, 13)
    assert [launch.state(t, PLAN, today) for t in PLAN] == ["Done", "In progress", "Waiting"]
    assert launch.state(PLAN[1], PLAN, dt.date(2027, 1, 16)) == "Late"
    assert launch.room(PLAN[1], PLAN) == 10


# ---------------------------------------------------------------- forecast scores and texts


def test_forecast_scores():
    s = evaluate.scores(pd.DataFrame({"forecast": [110.0, 80.0], "actual": [100.0, 100.0]}))
    assert s["mae"] == 15
    assert s["rmse"] == pytest.approx(np.sqrt(250))
    assert s["wape"] == pytest.approx(0.15)
    assert s["bias"] == pytest.approx(-0.05)


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (198_754_288, "$198.8M"),
        (-2_990_000, "-$2.99M"),
        (9_960_000, "$10.0M"),
        (580_123, "$580K"),
        (999_600, "$1.00M"),
        (42.5, "$42.50"),
        (0, "$0"),
        (None, "n/a"),
    ],
)
def test_money(value, shown):
    assert text.usd(value) == shown


def test_words():
    assert text.word(12) == "Twelve"
    assert text.word(1413) == "1,413"
    assert text.month("2026-11-01") == "Nov '26"
    assert text.points(-0.012) == "-1.2 pts"
    assert text.listing(["a", "b", "c"]) == "a, b and c"
    assert text.full_name("DuPont Tyvek", "Tyvek HomeWrap") == "DuPont Tyvek HomeWrap"


def test_market_mood_follows_starts_and_permits():
    mood = lambda starts, permits: market_view.mood({"HOUST": {"change": starts}, "PERMIT": {"change": permits}})
    assert (
        [mood(-0.1, -0.1), mood(0.01, -0.1), mood(-0.01, 0.1), mood(0.1, 0.1)]
        == ["weak", "mixed", "mixed", "strong"]
    )


@pytest.mark.parametrize(
    ("steps", "text"),
    [
        (
            {"Volume": -3, "Material cost": -2, "List price": 4, "Mix": -1},
            "Fewer units sold and higher material cost hurt; higher list prices helped.",
        ),
        (
            {"Volume": 5, "List price": 2, "Material cost": -1},
            "More units sold and higher list prices helped; higher material cost hurt.",
        ),
        ({"Returns": -2}, "More returns hurt."),
    ],
)
def test_reason_sentence_names_the_largest_steps(steps, text):
    bridge = {
        "start": 10,
        "end": 10 + sum(steps.values()),
        "steps": [{"label": k, "value": v} for k, v in steps.items()],
    }
    assert executive.because({"bridge": bridge}) == text
