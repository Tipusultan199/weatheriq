"""Results of the Python calculations for the browser tests (frontend/src/lib/*.test.ts).

The simulator and the business case run in the browser, so that a slider reacts at once. This file keeps both versions equal.
After a change of the data or the formulas:  python tests/parity.py
"""

from __future__ import annotations

import json
from pathlib import Path

from weatheriq import db
from weatheriq.analytics import ecoshield, simulator
from weatheriq.text import pct, points, usd

TARGET = Path(__file__).parents[1] / "frontend" / "src" / "lib" / "parity.json"
SETTINGS = [
    {},
    {"price": 0.03},
    {"price": -0.05, "reaction": "low"},
    {"family_price": {"Straight Flashing": 0.05, "Seam Tapes": -0.02}, "price": 0.01, "reaction": "high"},
    {"sku_price": {"HW-108-150": 0.04}, "discount_points": 0.01, "leakage_recovered": 0.5, "rebate_points": -0.005},
    {"material": 0.08, "conversion": 0.08, "overhead": 0.08},
    {"market": -0.1, "fixed_overhead": True, "freight": 0.15},
    {
        "price": 0.06,
        "market": 0.04,
        "material": 0.12,
        "fixed_overhead": True,
        "leakage_recovered": 1,
        "reaction": "low",
    },
]
RULES = [{}, {"growth_bonus": 0.01, "growth_hurdle": 0.1}, {"automatic": True}]
CHANGES = [
    {},
    {"price_premium": 0.05},
    {"volume_factor": 0.6, "cannibalization": 0.5},
    {"capex": 4_000_000, "discount_rate": 0.12, "market_growth": -0.02},
    {"volume_factor": 0.1},
]
AMOUNTS = [
    0,
    0.004,
    7.5,
    58.4847,
    99.996,
    100,
    999.4,
    999.5,
    1_234.5,
    579_585.96,
    999_499,
    999_500,
    1_569_865.89,
    9_949_999,
    9_950_000,
    66_413_818.99,
    999_499_999,
    1_234_567_890,
    -4_631.2,
    -2_989_264.13,
    -0.42,
]
SHARES = [0, 0.3967, -0.0264, 0.0004, -0.0004, 1, 0.0055, -0.12349]


def build() -> dict:
    base, elastic = simulator.base(), {e["family"]: e for e in db.rows("SELECT * FROM mart.elasticity")}
    partners, tiers = db.query("rebate_partners"), db.rows("SELECT * FROM core.rebate_tiers ORDER BY min_yearly_sales")
    facts = ecoshield.base_facts()
    keep = ("total", "contribution_change", "volume_change", "break_even_volume")
    return {
        "pricing": {
            "base": base,
            "elastic": elastic,
            "scenarios": simulator.SCENARIOS,
            "cases": [
                {"settings": s, "result": {k: simulator.simulate(base, elastic, s)[k] for k in keep}} for s in SETTINGS
            ],
            "partners": partners,
            "tiers": tiers,
            "programs": [
                {
                    "rules": r,
                    "result": {
                        k: v for k, v in simulator.rebate_program(partners, tiers, **r).items() if k != "partners"
                    },
                }
                for r in RULES
            ],
        },
        "ecoshield": {
            "inputs": ecoshield.inputs(),
            "facts": facts,
            "cases": [
                {"changes": c, "result": {k: v for k, v in ecoshield.evaluate(facts, c).items() if k != "assumptions"}}
                for c in CHANGES
            ],
        },
        "text": {
            "usd": [[v, usd(v), usd(v, True)] for v in AMOUNTS],
            "pct": [[v, pct(v), pct(v, True), points(v)] for v in SHARES],
        },
    }


if __name__ == "__main__":
    TARGET.write_text(
        json.dumps(build(), indent=1, ensure_ascii=False, default=float) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {TARGET.name}, {TARGET.stat().st_size / 1000:.0f} KB")
