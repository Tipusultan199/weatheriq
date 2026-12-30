"""Business case for the hypothetical WeatherIQ EcoShield wrap.

The same calculation exists in TypeScript (frontend/src/lib/ecoshield.ts) and as Excel formulas; tests compare all three.
"""

from __future__ import annotations

import json
from functools import lru_cache

from .. import db
from ..config import REFERENCE

YEARS = 5


@lru_cache(maxsize=1)
def inputs() -> dict:
    return json.loads((REFERENCE / "ecoshield.json").read_text(encoding="utf-8"))


def base_facts() -> dict:
    """Real permits and the reference product's price and cost from the (synthetic) price list."""
    return db.one("ecoshield_base")


def npv(rate: float, flows: list[float]) -> float:
    return sum(v / (1 + rate) ** t for t, v in enumerate(flows))


def irr(flows: list[float]) -> float | None:
    """Bisection between -90% and +300%. None when the flows never change sign in that range."""
    lo, hi = -0.9, 3.0
    if npv(lo, flows) * npv(hi, flows) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo, flows) * npv(mid, flows) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def evaluate(facts: dict, changes: dict | None = None) -> dict:
    cfg = inputs()
    f = cfg["fixed"]
    a = {k: v["value"] for k, v in cfg["assumptions"].items()} | (changes or {})
    area = (
        facts["units_1"] * f["wall_area_single_family"]
        + facts["units_2to4"] * f["wall_area_2to4"]
        + facts["units_5plus"] * f["wall_area_5plus"]
    )
    price0 = facts["list_price"] * (1 + a["price_premium"]) * facts["realization"]
    cost0 = facts["unit_cost"] * (1 + a["unit_cost_premium"])
    dep = a["capex"] / f["depreciation_years"]
    marketing = [m * a["marketing_factor"] for m in f["marketing"]]
    first = -(f["development_cost"] + marketing[0]) * (1 - f["tax_rate"]) - a["capex"]
    years = [{
        "year": cfg["first_sales_year"] - 1,
        "rolls": 0,
        "net_sales": 0,
        "contribution": 0,
        "cannibalized": 0,
        "marketing": marketing[0],
        "team": 0,
        "development": f["development_cost"],
        "depreciation": 0,
        "operating_profit": -f["development_cost"] - marketing[0],
        "tax": -(f["development_cost"] + marketing[0]) * f["tax_rate"],
        "working_capital": 0,
        "capex": a["capex"],
        "cash_flow": first,
    }]
    held = 0.0
    for t in range(1, YEARS + 1):
        market = area * (1 + a["market_growth"]) ** t * f["waste"]
        rolls = market * f["green_spec_share"][t - 1] * f["capture"][t - 1] * a["volume_factor"] / f["roll_sqft"]
        price = price0 * (1 + f["price_growth"]) ** t
        cost = cost0 * (1 + f["cost_growth"] - f["learning_rate"]) ** t
        sales = rolls * price
        contribution = sales * (1 - facts["selling_rate"]) - rolls * cost
        lost = rolls * a["cannibalization"] * facts["unit_contribution"] * (1 + f["price_growth"]) ** t
        profit = contribution - lost - marketing[t] - f["team_cost"] - dep
        tax = profit * f["tax_rate"]
        need = sales * f["working_capital_share"]
        change = need - held
        held = need
        release = held if t == YEARS else 0.0
        years.append({
            "year": cfg["first_sales_year"] + t - 1,
            "rolls": rolls,
            "net_sales": sales,
            "contribution": contribution,
            "cannibalized": lost,
            "marketing": marketing[t],
            "team": f["team_cost"],
            "development": 0,
            "depreciation": dep,
            "operating_profit": profit,
            "tax": tax,
            "working_capital": change - release,
            "capex": 0,
            "cash_flow": profit - tax + dep - change + release,
        })
    flows = [y["cash_flow"] for y in years]
    total, payback = 0.0, None
    for t, v in enumerate(flows):
        if total < 0 <= total + v and t:
            payback = t - 1 + -total / v
        total += v
    invested = a["capex"] + f["development_cost"] + marketing[0]
    unit = price0 * (1 - facts["selling_rate"]) - cost0 - a["cannibalization"] * facts["unit_contribution"]
    fixed = f["team_cost"] + marketing[YEARS] + dep
    return {
        "assumptions": a,
        "years": years,
        "npv": npv(a["discount_rate"], flows),
        "irr": irr(flows),
        "payback_years": payback,
        "roi": sum(flows) / invested,
        "investment": invested,
        "addressable_sqft": area,
        "net_price": price0,
        "list_price": facts["list_price"] * (1 + a["price_premium"]),
        "unit_cost": cost0,
        "unit_contribution": unit,
        "break_even_rolls": fixed / unit if unit > 0 else None,
    }


def solve(facts: dict, name: str, low: float, high: float) -> float | None:
    """Value of one assumption at which the net present value is zero."""

    def value(x: float) -> float:
        return evaluate(facts, {name: x})["npv"]

    a, b = value(low), value(high)
    if a * b > 0:
        return None
    for _ in range(80):
        mid = (low + high) / 2
        if a * value(mid) <= 0:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def business_case() -> dict:
    facts, cfg = base_facts(), inputs()
    base = evaluate(facts)
    tornado = []
    for name, spec in cfg["assumptions"].items():
        lo, hi = (evaluate(facts, {name: spec[k]})["npv"] for k in ("low", "high"))
        tornado.append({
            "name": name,
            "label": spec["label"],
            "unit": spec["unit"],
            "low_input": spec["low"],
            "high_input": spec["high"],
            "npv_low": lo,
            "npv_high": hi,
            "range": abs(hi - lo),
        })
    scenarios = {}
    for k, v in cfg["scenarios"].items():
        r = evaluate(facts, v)
        scenarios[k] = {x: r[x] for x in ("npv", "irr", "payback_years", "roi", "investment", "assumptions", "years")}
    return {
        "inputs": cfg,
        "facts": facts,
        "base": base,
        "scenarios": scenarios,
        "tornado": sorted(tornado, key=lambda r: -r["range"]),
        "npv_zero": {
            "volume_factor": solve(facts, "volume_factor", 0.2, 2),
            "price_premium": solve(facts, "price_premium", -0.2, 0.6),
            "cannibalization": solve(facts, "cannibalization", 0, 1),
        },
    }
