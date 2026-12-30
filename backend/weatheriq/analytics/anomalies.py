"""Finds ratios that moved far outside their own usual range in the last six months."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from .. import db

RULES = {  # area: (smallest z, smallest spread, smallest dollar impact, months needed)
    "Returns": (3.0, 0.0, 3_000, 2),
    "Discounts": (5.0, 0.006, 5_000, 2),
    "Material cost": (3.5, 0.006, 50_000, 1),
    "Freight": (3.0, 0.002, 15_000, 1),
}


def anomalies() -> list[dict]:
    """Compares each recent month with the 18 months before.

    The spread is the median absolute deviation, so old outliers do not hide new ones. Returns are counts, so their
    spread comes from the binomial distribution: a small product needs a much larger jump to be flagged.
    """
    d = pd.DataFrame(db.query("anomaly_series"))
    d["month"] = pd.to_datetime(d["month"])
    last = d["month"].max()
    out = []
    for (area, item), g in d.groupby(["area", "item"], sort=False):
        z_min, floor, dollars, needed = RULES[area]
        g = g.sort_values("month")
        old = g[g["month"] <= last - pd.DateOffset(months=6)].tail(18)
        new = g[g["month"] > last - pd.DateOffset(months=6)]
        if len(old) < 9 or new.empty:
            continue
        usual = float(np.average(old["value"], weights=old["weight"]))
        if area == "Returns":
            usual = float(np.average(old["value"], weights=old["lines"]))
            spread = np.sqrt(max(usual, 0.01) * (1 - usual) / new["lines"])
        else:
            spread = max(1.4826 * float((old["value"] - old["value"].median()).abs().median()), floor)
        excess = (new["value"] - usual) * new["weight"]
        z = (new["value"] - usual) / spread
        hit = z >= z_min
        impact = float(excess[hit].sum())
        if hit.sum() < needed or impact < dollars:
            continue
        months = new.loc[hit, "month"]
        value = float(np.average(new.loc[hit, "value"], weights=new.loc[hit, "weight"]))
        when = f"{months.min():%b %Y}" if len(months) == 1 else f"{months.min():%b} to {months.max():%b %Y}"
        out.append({
            "month": dt.date(months.max().year, months.max().month, 1),
            "area": area,
            "item": item,
            "measure": g["measure"].iloc[0],
            "value": value,
            "usual": usual,
            "z": float(z.max()),
            "impact_usd": impact,
            "message": (
                f"{item}: {g['measure'].iloc[0].split(',')[0].lower()} at {value:.1%} against a usual {usual:.1%}"
                f" ({when})."
            ),
        })
    out.sort(key=lambda x: -x["impact_usd"])
    return [{"anomaly_id": i + 1} | x for i, x in enumerate(out[:24])]
