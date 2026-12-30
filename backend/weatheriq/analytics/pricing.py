"""Price elasticity, price recommendations and customer-specific pricing."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import db

MAX_STEP = 0.03  # largest list price change recommended in one step
CATCH_UP = 0.02  # extra room for products whose price has lagged their family
STRESS = 1.5  # customers may react more strongly over a longer time than the monthly data shows
MAX_PREMIUM = 0.30  # no increase when the public shelf price is already this far above other brands
CUSTOMER_STEP = 0.02  # largest change of a customer's total discount in one negotiation


def _demean(v: np.ndarray, w: np.ndarray, groups: list[np.ndarray]) -> np.ndarray:
    """Weighted removal of several sets of fixed effects by repeated averaging."""
    v = v.copy()
    for _ in range(200):
        before = v.copy()
        for g in groups:
            v -= (np.bincount(g, v * w) / np.bincount(g, w))[g]
        if np.abs(v - before).max() < 1e-10:
            break
    return v


def estimate_elasticity(panel: pd.DataFrame) -> dict:
    """Fixed-effects estimate for one family.

    Compares each product with other products of the family in the same region and month, so season, construction
    activity, inflation and campaigns cannot be mistaken for a price effect. Robust standard errors.
    """
    w = panel["lines"].to_numpy(float)
    y, x = np.log(panel["units"].to_numpy(float)), np.log(panel["price"].to_numpy(float))
    item = panel.groupby(["sku_id", "region"]).ngroup().to_numpy()
    time = panel.groupby(["region", "month"]).ngroup().to_numpy()
    ry, rx = _demean(y, w, [item, time]), _demean(x, w, [item, time])
    sxx = (w * rx**2).sum()
    beta = (w * rx * ry).sum() / sxx
    n, k = len(panel), item.max() + time.max() + 2
    resid = ry - beta * rx
    se = np.sqrt((w**2 * rx**2 * resid**2).sum() * n / (n - k)) / sxx
    return {
        "estimate": beta,
        "std_error": se,
        "ci_low": beta - 1.96 * se,
        "ci_high": beta + 1.96 * se,
        "naive_estimate": float(np.polyfit(x, y, 1)[0]),
        "observations": n,
        "method": "Weighted fixed effects: product x region and region x month",
    }


def elasticities() -> list[dict]:
    panel = pd.DataFrame(db.query("elasticity_panel"))
    return [{"family": f} | estimate_elasticity(g) for f, g in panel.groupby("family", sort=False)]


def profit_effect(r: dict, change: float, elasticity: float) -> tuple[float, float]:
    """Yearly change in net sales and contribution when the net price changes and volume reacts with constant elasticity.

    Commission is a share of sales; every other cost follows the units.
    """
    units, sales = (1 + change) ** elasticity, (1 + change) ** (elasticity + 1)
    earned = r["net_sales"] - r["commission"]
    return r["net_sales"] * (sales - 1), earned * (sales - 1) - (earned - r["contribution"]) * (units - 1)


def stressed(e: dict) -> float:
    """Elasticity for the cautious case: the low end of the interval, or 1.5 x the estimate if that is lower."""
    return min(e["ci_low"], STRESS * e["estimate"])


def price_actions(elastic: list[dict]) -> list[dict]:
    """List price change per product inside commercial guardrails.

    A rise can raise profit even when customers leave, so profit alone is not the rule. The rules:
    1. Full step only where sales do not fall either (elasticity above -1).
    2. If the estimate cannot rule out -1, test in one region first.
    3. Price-sensitive families only catch up when a product has lagged its family.
    4. No rise where the public shelf price is already far above other brands.
    5. The gain must survive a stress test: the low end of the confidence interval or 1.5 x the estimate.
    """
    by_family = {e["family"]: e for e in elastic}
    gaps = {g["product"]: g["gap"] for g in db.query("market_gap")}
    out = []
    for r in db.query("price_base"):
        e = by_family[r["family"]]
        b, gap, lagging = e["estimate"], gaps.get(r["product_line"]), r["move_vs_family"] <= -0.02
        if gap is not None and gap > MAX_PREMIUM:
            decision, step = "Hold", 0.0
            reason = f"Public shelf price is already {gap:.0%} above other brands."
        elif e["ci_low"] > -1:
            decision, step = "Raise", MAX_STEP + (CATCH_UP if lagging else 0)
            reason = f"Demand reacts little to price (elasticity {b:.2f})" + (
                " and the price has lagged its family." if lagging else "."
            )
        elif e["ci_high"] > -1:
            decision, step = "Test first", MAX_STEP
            reason = f"Elasticity {b:.2f} may be above or below -1; test in one region before a national change."
        elif lagging:
            decision, step = "Catch up", CATCH_UP
            reason = (
                f"Price-sensitive (elasticity {b:.2f}), but the price has lagged its family by"
                f" {-r['move_vs_family']:.1%}."
            )
        else:
            decision, step = "Hold", 0.0
            reason = (
                f"Price-sensitive (elasticity {b:.2f}); a rise would cost sales. Work on cost and discounts instead."
            )
        sales, profit = profit_effect(r, step, b)
        low, high = sorted((profit_effect(r, step, stressed(e))[1], profit_effect(r, step, min(e["ci_high"], 0))[1]))
        if step and low <= 0:
            decision, step, sales, profit, low, high = "Hold", 0.0, 0.0, 0.0, 0.0, 0.0
            reason = "The gain disappears if customers react more strongly than estimated."
        out.append({
            "sku_id": r["sku_id"],
            "sku_code": r["sku_code"],
            "product_name": r["product_name"],
            "family": r["family"],
            "list_price": r["list_price"],
            "change_pct": step,
            "new_price": round(r["list_price"] * (1 + step), 2),
            "elasticity": b,
            "market_gap_pct": gap,
            "contribution_margin": r["contribution"] / r["net_sales"],
            "contribution_now": r["contribution"],
            "sales_effect": sales,
            "contribution_effect": profit,
            "effect_low": low,
            "effect_high": high,
            "decision": decision,
            "reason": reason,
        })
    return sorted(out, key=lambda x: -x["contribution_effect"])


def customer_prices(elastic: list[dict] | None = None) -> list[dict]:
    """Suggested change of the total discount for customers far from their peers."""
    e = {x["family"]: x["estimate"] for x in (elastic or db.rows("SELECT * FROM mart.elasticity"))}
    out = []
    for r in db.query("customer_prices"):
        gap = r["discount_rate"] - r["peer_discount"]
        extra_freight = max(r["freight_rate"] - 1.5 * r["peer_freight"], 0) * r["net_sales"]
        step = float(np.clip(gap / 2, 0, CUSTOMER_STEP)) if gap > 0.015 else 0.0
        change = step * r["gross_sales"] / r["net_sales"]
        sales, profit = profit_effect(r, change, e[r["main_family"]])
        if step and extra_freight:
            action = "Reduce discount and charge for rush orders"
        elif step:
            action = "Reduce discount at the next price review"
        elif extra_freight > 2000:
            action = "Charge for rush orders"
        else:
            action = "Keep"
        out.append(
            {
                k: r[k]
                for k in (
                    "customer_id",
                    "customer_name",
                    "channel",
                    "state",
                    "net_sales",
                    "discount_rate",
                    "peer_discount",
                    "peer_count",
                    "rush_share",
                    "return_rate",
                    "freight_rate",
                    "peer_freight",
                )
            }
            | {
                "margin": r["contribution"] / r["net_sales"],
                "discount_gap": gap,
                "discount_change": -step,
                "sales_effect": sales,
                "contribution_effect": profit + 0.5 * extra_freight,
                "action": action,
            }
        )
    return sorted(out, key=lambda x: -x["contribution_effect"])
