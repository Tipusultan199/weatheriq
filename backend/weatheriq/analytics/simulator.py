"""Pricing and rebate simulator. The base is the last 12 months, product by product.

The same calculation exists in TypeScript (frontend/src/lib/pricing.ts) and as Excel formulas
(pricing_and_rebate_simulator.xlsx). Tests compare all three.

Rules
  list price                    x (1 + price change)
  standard discount             same share of list sales + discount points
  special discount              same share of list sales, less the recovered part of the leakage
  rebate                        same share of invoiced sales + rebate points
  cash discount, returns, commission   same share of invoiced sales
  units                         x (new net price / old net price) ^ elasticity x (1 + market change)
  unit costs                    x (1 + cost change); plant overhead can be treated as fixed
"""

from __future__ import annotations

from .. import db
from .metrics import calendar, ratio
from .pricing import stressed

DEFAULTS = {
    "price": 0.0,
    "family_price": {},
    "sku_price": {},
    "discount_points": 0.0,
    "leakage_recovered": 0.0,
    "rebate_points": 0.0,
    "material": 0.0,
    "conversion": 0.0,
    "overhead": 0.0,
    "freight": 0.0,
    "market": 0.0,
    "reaction": "estimate",
    "fixed_overhead": False,
}
SCENARIOS = {  # added to the user's settings
    "Worst case": {
        "reaction": "low",
        "material": 0.03,
        "market": -0.05,
        "text": "Customers react as strongly as the data allows, resin costs 3 points more, market 5% smaller.",
    },
    "Expected case": {
        "reaction": "estimate",
        "material": 0.0,
        "market": 0.0,
        "text": "Customers react as measured. Costs and market as set.",
    },
    "Best case": {
        "reaction": "high",
        "material": -0.02,
        "market": 0.03,
        "text": "Customers react as weakly as the data allows, resin costs 2 points less, market 3% larger.",
    },
}
RESULTS = [
    "units",
    "gross_sales",
    "standard_discount",
    "special_discount",
    "invoiced_sales",
    "rebate",
    "cash_discount",
    "returns",
    "net_sales",
    "material_cost",
    "conversion_cost",
    "overhead_cost",
    "gross_profit",
    "freight_cost",
    "commission",
    "contribution",
]


def base() -> list[dict]:
    s = calendar()["periods"][0]["scope"]
    return db.rows(
        f"SELECT c.sku_code, p.product_name, c.family, {db.sql_text('_measures')} FROM mart.sales_cube c JOIN"
        " core.products p USING (sku_id) WHERE month BETWEEN CAST(:a AS date) AND CAST(:b AS date) GROUP BY"
        " c.sku_code, p.product_name, c.family ORDER BY min(c.sku_id)",
        a=s.start,
        b=s.end,
    )


def reaction(e: dict, kind: str) -> float:
    return {"low": stressed(e), "estimate": e["estimate"], "high": min(e["ci_high"], 0.0)}[kind]


def product(r: dict, e: dict, s: dict) -> dict:
    """Result of one product under the settings, and its volume-independent parts for the break-even."""
    price = s["sku_price"].get(r["sku_code"], s["family_price"].get(r["family"], s["price"]))
    gross, invoiced = r["gross_sales"], r["invoiced_sales"]
    listed = gross * (1 + price)
    standard = listed * (
        (r["trade_discount"] + r["volume_discount"] + r["promo_discount"]) / gross + s["discount_points"]
    )
    special = listed * (r["special_discount"] - r["leakage"] * s["leakage_recovered"]) / gross
    bill = listed - standard - special
    rebate, cash, returns = (
        bill * (r["rebate"] / invoiced + s["rebate_points"]),
        bill * r["cash_discount"] / invoiced,
        bill * r["returns"] / invoiced,
    )
    net = bill - rebate - cash - returns
    k = (net / r["net_sales"]) ** reaction(e, s["reaction"]) * (1 + s["market"])
    overhead = r["overhead_cost"] * (1 + s["overhead"])
    before_volume = {
        "units": r["units"],
        "gross_sales": listed,
        "standard_discount": standard,
        "special_discount": special,
        "invoiced_sales": bill,
        "rebate": rebate,
        "cash_discount": cash,
        "returns": returns,
        "net_sales": net,
        "material_cost": r["material_cost"] * (1 + s["material"]),
        "conversion_cost": r["conversion_cost"] * (1 + s["conversion"]),
        "overhead_cost": 0.0 if s["fixed_overhead"] else overhead,
        "freight_cost": r["freight_cost"] * (1 + s["freight"]),
        "commission": bill * r["commission"] / invoiced,
    }
    out = {key: v * k for key, v in before_volume.items()}
    fixed = overhead if s["fixed_overhead"] else 0.0
    out["overhead_cost"] += fixed
    out["gross_profit"] = out["net_sales"] - out["material_cost"] - out["conversion_cost"] - out["overhead_cost"]
    out["contribution"] = out["gross_profit"] - out["freight_cost"] - out["commission"]
    b = before_volume
    return out | {
        "price_change": price,
        "fixed": fixed,
        "at_old_volume": (
            b["net_sales"]
            - b["material_cost"]
            - b["conversion_cost"]
            - b["overhead_cost"]
            - b["freight_cost"]
            - b["commission"]
        ),
    }


def simulate(rows: list[dict], elastic: dict[str, dict], settings: dict | None = None) -> dict:
    s = DEFAULTS | (settings or {})
    products = [
        {
            "sku_code": r["sku_code"],
            "product_name": r["product_name"],
            "family": r["family"],
            "contribution_now": r["contribution"],
            "net_sales_now": r["net_sales"],
        }
        | product(r, elastic[r["family"]], s)
        for r in rows
    ]
    total = {k: sum(p[k] for p in products) for k in RESULTS}
    now, fixed = sum(r["contribution"] for r in rows), sum(p["fixed"] for p in products)
    margin = sum(p["at_old_volume"] for p in products)
    return {
        "products": products,
        "total": (
            total | {
                "gross_margin": ratio(total["gross_profit"], total["net_sales"]),
                "contribution_margin": ratio(total["contribution"], total["net_sales"]),
            }
        ),
        "contribution_change": total["contribution"] - now,
        "volume_change": total["units"] / sum(r["units"] for r in rows) - 1,
        # uniform change in volume at which contribution equals today's
        "break_even_volume": (now + fixed) / margin - 1 if margin > 0 else None,
    }


def scenarios(rows: list[dict], elastic: dict[str, dict], settings: dict | None = None) -> dict[str, dict]:
    s = DEFAULTS | (settings or {})
    return {
        name: simulate(
            rows,
            elastic,
            s | {
                "reaction": x["reaction"],
                "material": s["material"] + x["material"],
                "market": s["market"] + x["market"],
            },
        )
        for name, x in SCENARIOS.items()
    }


def rebate_program(
    partners: list[dict],
    tiers: list[dict],
    growth_bonus: float = 0.005,
    growth_hurdle: float = 0.05,
    automatic: bool = False,
) -> dict:
    """Yearly rebate cost of a tier table.

    Today's contracts pay the lower of the agreed tier and the tier the sales reach. With `automatic`, every
    distributor gets the tier its sales reach. Growth above the hurdle adds the bonus.
    """
    steps = sorted(tiers, key=lambda t: t["min_yearly_sales"])
    names = [t["tier"] for t in steps]
    out = []
    for p in partners:
        reached = max(sum(p["sales"] >= t["min_yearly_sales"] for t in steps) - 1, 0)
        level = reached if automatic else min(reached, names.index(p["agreement_tier"]))
        grows = p["prior_sales"] > 0 and p["sales"] / p["prior_sales"] - 1 > growth_hurdle
        rate = steps[level]["rebate_rate"] + growth_bonus * grows
        out.append(p | {"tier": names[level], "reached_tier": names[reached], "rate": rate, "cost": p["sales"] * rate})
    sales, cost = sum(p["sales"] for p in out), sum(p["cost"] for p in out)
    return {
        "partners": out,
        "cost": cost,
        "sales": sales,
        "rate": ratio(cost, sales),
        "tiers": [
            {
                "tier": n,
                "partners": sum(p["tier"] == n for p in out),
                "cost": sum(p["cost"] for p in out if p["tier"] == n),
            }
            for n in names
        ],
    }
