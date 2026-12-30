"""The database against the source files, and every key figure against a second calculation in pandas."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter

import pandas as pd
import pytest

from weatheriq import db
from weatheriq.analytics import metrics, pricing, simulator
from weatheriq.analytics.metrics import Scope
from weatheriq.config import GENERATED, RESULTS
from weatheriq.geo import BY_CODE

pytestmark = [
    pytest.mark.usefixtures("database"),
    pytest.mark.skipif(not (GENERATED / "order_lines.parquet").exists(), reason="run: python -m weatheriq generate"),
]
CHANNEL = {1: "Pro Dealer", 2: "Wholesale Distributor", 3: "Home Center", 4: "Direct Builder", 5: "E-commerce"}


@pytest.fixture(scope="module")
def truth() -> dict:
    return json.loads((GENERATED / "truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def orders() -> pd.DataFrame:
    """Order lines with every filter column and result, built from the files without SQL."""
    read = lambda name: pd.read_parquet(GENERATED / f"{name}.parquet")
    d = read("order_lines")
    d["returns"] = d["line_id"].map(read("returns").set_index("line_id")["credit"]).fillna(0)
    d["family"] = d["sku_id"].map(read("products").set_index("sku_id")["family"])
    d["region"] = (
        d["customer_id"].map(read("customers").set_index("customer_id")["state"]).map(lambda s: BY_CODE[s]["region"])
    )
    d["channel"] = d["channel_id"].map(CHANNEL)
    d["month"] = d["order_date"].dt.to_period("M").dt.to_timestamp()
    d["net_sales"] = d["invoiced_sales"] - d["rebate"] - d["cash_discount"] - d["returns"]
    d["gross_profit"] = d["net_sales"] - d["material_cost"] - d["conversion_cost"] - d["overhead_cost"]
    d["contribution"] = d["gross_profit"] - d["freight_cost"] - d["commission"]
    return d


def picked(orders: pd.DataFrame, s: Scope) -> pd.DataFrame:
    keep = orders["month"].between(pd.Timestamp(s.start), pd.Timestamp(s.end))
    for column, value in s.filters.items():
        if value:
            keep &= orders[column] == value
    return orders[keep]


def test_all_audit_checks_pass():
    checks = db.rows("SELECT check_name, passed, detail FROM audit.checks")
    assert len(checks) == 19
    assert [c for c in checks if not c["passed"]] == []


SCOPES = [
    Scope(dt.date(2025, 12, 1), dt.date(2026, 11, 1)),
    Scope(dt.date(2026, 7, 1), dt.date(2026, 9, 1), family="Seam Tapes"),
    Scope(dt.date(2024, 1, 1), dt.date(2024, 12, 1), region="South"),
    Scope(dt.date(2023, 5, 1), dt.date(2023, 5, 1), channel="E-commerce"),
    Scope(dt.date(2025, 1, 1), dt.date(2025, 12, 1), "Commercial Wraps", "West", "Pro Dealer"),
]


@pytest.mark.parametrize("scope", SCOPES, ids=lambda s: " ".join([s.label, *(v for v in s.filters.values() if v)]))
def test_key_figures_equal_a_second_calculation(orders, scope):
    k = metrics.kpis(scope)
    now, before = picked(orders, scope), picked(orders, scope.shifted(-12))
    for name in ("net_sales", "gross_profit", "contribution"):
        assert k["metrics"][name]["value"] == pytest.approx(now[name].sum(), abs=0.01)
        assert k["metrics"][name]["yoy"] == pytest.approx(now[name].sum() / before[name].sum() - 1)
    assert k["metrics"]["units"]["value"] == now["quantity"].sum()
    assert k["metrics"]["asp"]["value"] == pytest.approx(now["net_sales"].sum() / now["quantity"].sum())
    assert k["metrics"]["gross_margin"]["value"] == pytest.approx(now["gross_profit"].sum() / now["net_sales"].sum())
    assert k["metrics"]["realization"]["value"] == pytest.approx(now["net_sales"].sum() / now["gross_sales"].sum())
    last, prior = (
        picked(orders, Scope(m, m, *scope.filters.values()))["net_sales"].sum()
        for m in (scope.end, metrics.add_months(scope.end, -1))
    )
    assert k["metrics"]["net_sales"]["mom"] == pytest.approx(last / prior - 1)


@pytest.mark.parametrize("by", ["family", "region", "channel", "state", "product_line", "sku"])
def test_every_breakdown_adds_up_to_the_total(by):
    for scope in SCOPES[:3]:
        total, parts = metrics.totals(scope), metrics.breakdown(scope, by)
        for name in ("net_sales", "gross_profit", "contribution", "units"):
            assert sum(p[name] or 0 for p in parts) == pytest.approx(total[name], abs=0.01)


def test_budget_comparison():
    s = SCOPES[0]
    plan = pd.read_parquet(GENERATED / "budget.parquet")
    plan = plan[pd.to_datetime(plan["month"]).between(pd.Timestamp(s.start), pd.Timestamp(s.end))]
    found = metrics.kpis(s)["metrics"]["net_sales"]
    assert found["budget"] == pytest.approx(plan["net_sales"].sum(), abs=0.01)
    assert found["budget_variance"] == pytest.approx(found["value"] / plan["net_sales"].sum() - 1)


@pytest.mark.parametrize("measure", ["gross_profit", "contribution"])
def test_bridge_explains_the_whole_change(measure):
    for scope in SCOPES[:4]:
        b = metrics.bridge(scope, measure=measure)
        assert b["unexplained"] == pytest.approx(0, abs=0.01)
        assert b["start"] + sum(s["value"] for s in b["steps"]) == pytest.approx(
            metrics.totals(scope)[measure], abs=0.01
        )


def test_bridge_volume_and_price_steps_by_hand(orders):
    """One product, channel and region: volume at last year's profit per unit, then the change per unit at this year's units."""
    s = Scope(dt.date(2026, 1, 1), dt.date(2026, 6, 1), "Seam Tapes", "South", "Pro Dealer")
    a, b = (
        picked(orders, x).groupby("sku_id")[["quantity", "gross_sales", "gross_profit"]].sum()
        for x in (s.shifted(-12), s)
    )
    steps = {x["key"]: x["value"] for x in metrics.bridge(s)["steps"]}
    assert steps["volume"] == pytest.approx(
        (b["quantity"].sum() - a["quantity"].sum()) * a["gross_profit"].sum() / a["quantity"].sum()
    )
    assert steps["list_price"] == pytest.approx(
        ((b["gross_sales"] / b["quantity"] - a["gross_sales"] / a["quantity"]) * b["quantity"]).sum()
    )


def test_growth_is_hidden_when_last_year_is_incomplete():
    k = metrics.kpis(metrics.calendar()["periods"][-1]["scope"])
    assert k["metrics"]["net_sales"]["yoy"] is None


# the platform finds what the generator planted ----------------------------------------------------


def test_distributors_with_excessive_discounts(truth):
    s = SCOPES[0]
    flagged = {r["distributor_id"] for r in db.query("distributors", **s.params) if r["flagged"]}
    assert flagged == set(truth["leaky_distributors"])


def test_product_data_errors(truth):
    key = lambda r: (r["system"], r["sku_code"], r["issue"], r["field"])
    found = Counter(map(key, db.query("listing_checks")))
    assert found == Counter(map(key, truth["listing_errors"]))
    assert sum(found.values()) == 70


def test_elasticities_are_close_to_the_planted_values(truth, orders):
    multiplier = orders["channel_id"].astype(str).map(truth["elasticity_channel_multiplier"])
    weight = (multiplier * orders["quantity"]).groupby(orders["family"]).sum() / orders["quantity"].groupby(
        orders["family"]
    ).sum()
    inside = 0
    for e in pricing.elasticities():
        real = truth["elasticity_by_family"][e["family"]] * weight[e["family"]]
        assert abs(e["estimate"] - real) < 3 * e["std_error"], e["family"]
        assert abs(e["estimate"] - real) < abs(e["naive_estimate"] - real), e["family"]
        inside += e["ci_low"] <= real <= e["ci_high"]
    assert inside >= 6  # of 7


def test_overpaid_rebates(truth):
    found = db.rows("SELECT count(*) AS n FROM core.rebates WHERE status = 'Paid' AND paid > earned")[0]["n"]
    assert found == truth["overpaid_rebates"]


# stored results belong to this data ---------------------------------------------------------------


def test_price_actions_follow_the_rules():
    rows = db.rows("SELECT * FROM mart.price_actions")
    elastic = {e["family"]: e for e in db.rows("SELECT * FROM mart.elasticity")}
    assert len(rows) == 50
    for r in rows:
        e = elastic[r["family"]]
        assert 0 <= r["change_pct"] <= pricing.MAX_STEP + pricing.CATCH_UP
        if r["market_gap_pct"] is not None and r["market_gap_pct"] > pricing.MAX_PREMIUM:
            assert r["decision"] == "Hold"
        if r["decision"] == "Raise":
            assert e["ci_low"] > -1
        if r["decision"] in ("Raise", "Catch up", "Test first"):
            assert 0 < r["effect_low"] <= r["contribution_effect"] <= r["effect_high"]
        else:
            assert r["contribution_effect"] == r["change_pct"] == 0


def test_recommended_prices_give_the_same_result_in_the_simulator():
    base, elastic = simulator.base(), {e["family"]: e for e in db.rows("SELECT * FROM mart.elasticity")}
    go = db.rows(
        "SELECT sku_code, change_pct, contribution_effect FROM mart.price_actions WHERE decision IN ('Raise', 'Catch"
        " up')"
    )
    result = simulator.simulate(base, elastic, {"sku_price": {r["sku_code"]: r["change_pct"] for r in go}})
    assert result["contribution_change"] == pytest.approx(sum(r["contribution_effect"] for r in go), rel=1e-6)


def test_eight_percent_higher_manufacturing_cost():
    base, elastic = simulator.base(), {e["family"]: e for e in db.rows("SELECT * FROM mart.elasticity")}
    t = metrics.totals(metrics.calendar()["periods"][0]["scope"])
    result = simulator.simulate(base, elastic, {"material": 0.08, "conversion": 0.08, "overhead": 0.08})
    assert result["contribution_change"] == pytest.approx(-0.08 * t["cogs"], rel=1e-6)


def test_market_scores():
    rows = db.rows("SELECT * FROM mart.market_scores ORDER BY rank")
    assert [r["rank"] for r in rows] == list(range(1, 51))
    assert all(0 <= r["score"] <= 100 for r in rows)
    assert all(a["score"] >= b["score"] for a, b in zip(rows, rows[1:], strict=False))


def test_stored_forecast_equals_the_files():
    f = pd.read_csv(RESULTS / "forecast.csv")
    stored = db.rows("SELECT count(*) AS n, sum(forecast) AS v FROM mart.forecast")[0]
    assert stored["n"] == len(f)
    assert stored["v"] == pytest.approx(f["forecast"].sum(), rel=1e-9)
