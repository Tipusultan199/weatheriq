"""Periods, key figures, breakdowns, the price waterfall and the price-volume-mix bridge."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace

import pandas as pd

from .. import db

ADDITIVE = [
    "units",
    "sqft",
    "gross_sales",
    "trade_discount",
    "volume_discount",
    "promo_discount",
    "special_discount",
    "leakage",
    "invoiced_sales",
    "rebate",
    "cash_discount",
    "returns",
    "net_sales",
    "material_cost",
    "conversion_cost",
    "overhead_cost",
    "cogs",
    "gross_profit",
    "freight_cost",
    "commission",
    "contribution",
]
WATERFALL = [  # key, label, sign, kind
    ("gross_sales", "List sales", 1, "total"),
    ("trade_discount", "Trade discount", -1, "step"),
    ("volume_discount", "Volume discount", -1, "step"),
    ("promo_discount", "Promotions", -1, "step"),
    ("special_discount", "Special discounts", -1, "step"),
    ("invoiced_sales", "Invoiced sales", 1, "total"),
    ("rebate", "Rebates", -1, "step"),
    ("cash_discount", "Cash discounts", -1, "step"),
    ("returns", "Returns", -1, "step"),
    ("net_sales", "Net sales", 1, "total"),
    ("material_cost", "Material", -1, "step"),
    ("conversion_cost", "Conversion", -1, "step"),
    ("overhead_cost", "Plant overhead", -1, "step"),
    ("gross_profit", "Gross profit", 1, "total"),
    ("freight_cost", "Freight", -1, "step"),
    ("commission", "Commission", -1, "step"),
    ("contribution", "Contribution", 1, "total"),
]
BRIDGE = [  # step, label, measures that move it, sign on profit
    ("list_price", "List price", ["gross_sales"], 1),
    ("standard_discounts", "Standard discounts", ["trade_discount", "volume_discount", "promo_discount"], -1),
    ("special_discounts", "Special discounts", ["special_discount"], -1),
    ("rebates", "Rebates and cash discounts", ["rebate", "cash_discount"], -1),
    ("returns", "Returns", ["returns"], -1),
    ("material_cost", "Material cost", ["material_cost"], -1),
    ("plant_cost", "Conversion and overhead", ["conversion_cost", "overhead_cost"], -1),
    ("freight", "Freight", ["freight_cost"], -1),
    ("commission", "Commission", ["commission"], -1),
]


def add_months(d: dt.date, n: int) -> dt.date:
    k = d.year * 12 + d.month - 1 + n
    return dt.date(k // 12, k % 12 + 1, 1)


@dataclass(frozen=True)
class Scope:
    """A period (first and last month) and optional filters."""

    start: dt.date
    end: dt.date
    family: str | None = None
    region: str | None = None
    channel: str | None = None

    @property
    def months(self) -> int:
        return (self.end.year - self.start.year) * 12 + self.end.month - self.start.month + 1

    @property
    def params(self) -> dict:
        return {
            "start": self.start,
            "end": self.end,
            "family": self.family,
            "region": self.region,
            "channel": self.channel,
        }

    @property
    def filters(self) -> dict:
        return {"family": self.family, "region": self.region, "channel": self.channel}

    def shifted(self, n: int) -> Scope:
        return replace(self, start=add_months(self.start, n), end=add_months(self.end, n))

    @property
    def label(self) -> str:
        a, b = self.start, self.end
        if a.month in (1, 4, 7, 10) and self.months == 3:
            return f"Q{(a.month + 2) // 3} {a.year}"
        if a.month == 1 and self.months == 12:
            return f"FY {a.year}"
        return f"{a:%b %Y} to {b:%b %Y}" if a != b else f"{a:%b %Y}"


def calendar() -> dict:
    """First and last month in the data and the usual periods."""
    r = db.rows("SELECT min(month) AS first, max(month) AS last FROM mart.sales_cube")[0]
    first, last = (dt.date.fromisoformat(r[k]) for k in ("first", "last"))
    quarter_end = add_months(last, -(last.month % 3)) if last.month % 3 else last
    q = Scope(add_months(quarter_end, -2), quarter_end)
    periods = [
        {"id": "last_12", "label": "Last 12 months", "scope": Scope(add_months(last, -11), last)},
        {"id": "quarter", "label": q.label, "scope": q},
        {"id": "ytd", "label": f"Year to date {last.year}", "scope": Scope(dt.date(last.year, 1, 1), last)},
        {
            "id": "last_year",
            "label": f"FY {last.year - 1}",
            "scope": Scope(dt.date(last.year - 1, 1, 1), dt.date(last.year - 1, 12, 1)),
        },
        {"id": "all", "label": "All years", "scope": Scope(first, last)},
    ]
    return {"first": first, "last": last, "quarter": q, "periods": periods}


def comparable(s: Scope, prior: Scope | None = None) -> bool:
    """False when the comparison period is not completely in the data; a growth rate would then compare periods of different length."""
    return (prior or s.shifted(-12)).start >= calendar()["first"]


def fair(rows: list[dict], s: Scope) -> list[dict]:
    """Removes last year's values when they do not cover the whole period."""
    return rows if comparable(s) else [r | {k: None for k in r if k.startswith("prior_")} for r in rows]


def ratio(a: float | None, b: float | None) -> float | None:
    return a / b if a is not None and b else None


def growth(a: float | None, b: float | None) -> float | None:
    return a / b - 1 if a is not None and b else None


def with_ratios(r: dict) -> dict:
    """Ratios are always recomputed from sums, never averaged."""
    return r | {
        "gross_margin": ratio(r.get("gross_profit"), r.get("net_sales")),
        "contribution_margin": ratio(r.get("contribution"), r.get("net_sales")),
        "asp": ratio(r.get("net_sales"), r.get("units")),
        "price_per_sqft": ratio(r.get("net_sales"), r.get("sqft")),
        "realization": ratio(r.get("net_sales"), r.get("gross_sales")),
    }


def totals(s: Scope) -> dict:
    return with_ratios(db.one("totals", **s.params))


def monthly(s: Scope) -> list[dict]:
    return [with_ratios(r) for r in db.query("monthly", **s.params)]


def budget(s: Scope) -> list[dict]:
    """Budgets have no channel level, so a channel filter returns nothing."""
    if s.channel:
        return []
    return db.query("budget", start=s.start, end=s.end, family=s.family, region=s.region)


def kpis(s: Scope) -> dict:
    now, prior = totals(s), totals(s.shifted(-12))
    if prior.get("net_sales") is None or not comparable(s):
        prior = {}
    before = totals(Scope(add_months(s.end, -1), add_months(s.end, -1), s.family, s.region, s.channel))
    last = totals(Scope(s.end, s.end, s.family, s.region, s.channel))
    plan = budget(s)
    out = {}
    for k in ("net_sales", "gross_profit", "contribution", "units", "asp", "price_per_sqft"):
        out[k] = {
            "value": now.get(k),
            "prior": prior.get(k),
            "yoy": growth(now.get(k), prior.get(k)),
            "mom": growth(last.get(k), before.get(k)),
        }
    for k in ("gross_margin", "contribution_margin", "realization"):
        change = None if prior.get(k) is None else now[k] - prior[k]
        out[k] = {
            "value": now.get(k),
            "prior": prior.get(k),
            "change": change,
            "mom": None if before.get(k) is None or last.get(k) is None else last[k] - before[k],
        }
    for k in ("net_sales", "gross_profit", "units"):
        total = sum(b[k] for b in plan) if plan else None
        out[k] |= {"budget": total, "budget_variance": growth(now.get(k), total)}
    return {"label": s.label, "last_month": s.end.isoformat(), "metrics": out, "totals": now, "prior_totals": prior}


def breakdown(s: Scope, by: str) -> list[dict]:
    out = []
    for r in fair(db.query("breakdown", by=by, **s.params), s):
        r["gross_margin"], r["contribution_margin"] = ratio(r["gross_profit"], r["net_sales"]), ratio(
            r["contribution"], r["net_sales"]
        )
        r["prior_gross_margin"] = ratio(r["prior_gross_profit"], r["prior_net_sales"])
        r["growth"], r["asp"] = growth(r["net_sales"], r["prior_net_sales"]), ratio(r["net_sales"], r["units"])
        out.append(r)
    return out


def waterfall(t: dict) -> list[dict]:
    return [
        {
            "key": k,
            "label": label,
            "kind": kind,
            "value": sign * (t[k] or 0),
            "share_of_list": ratio(t[k], t["gross_sales"]),
        }
        for k, label, sign, kind in WATERFALL
    ]


def bridge(s: Scope, prior: Scope | None = None, measure: str = "gross_profit") -> dict:
    """Price-volume-mix bridge between two periods.

    Volume: change in total units at last period's average profit per unit.
    Mix: change in the share of each product-channel-region at last period's profit per unit
         (combinations sold in only one period also land here).
    Price and cost steps: change per unit, times this period's units.
    The steps add up to the total change exactly.
    """
    prior = prior or s.shifted(-12)
    data = (
        db.query("bridge_base", prior_start=prior.start, prior_end=prior.end, **s.params)
        if comparable(s, prior)
        else []
    )
    df = pd.DataFrame(data)
    keys = ["sku_code", "family", "channel", "region"]
    if df.empty or df["now"].nunique() < 2:
        return {
            "steps": [],
            "start": None,
            "end": None,
            "prior_label": prior.label,
            "label": s.label,
            "measure": measure,
        }
    a = df[~df["now"]].set_index(keys)[ADDITIVE].astype(float)
    b = df[df["now"]].set_index(keys)[ADDITIVE].astype(float)
    both = a.index.intersection(b.index)
    u0, u1 = a["units"].sum(), b["units"].sum()
    unit0 = a[measure] / a["units"]
    volume = (u1 - u0) * a[measure].sum() / u0
    shift = b["units"].reindex(a.index).fillna(0) - a["units"] * u1 / u0
    mix = (shift * unit0).sum() + b.loc[b.index.difference(both), measure].sum()
    ca, cb = a.loc[both], b.loc[both]
    steps = [{"key": "volume", "label": "Volume", "value": volume}, {"key": "mix", "label": "Mix", "value": mix}]
    for key, label, columns, sign in BRIDGE:
        if measure == "gross_profit" and key in ("freight", "commission"):
            continue
        change = cb[columns].sum(axis=1) / cb["units"] - ca[columns].sum(axis=1) / ca["units"]
        steps.append({"key": key, "label": label, "value": sign * (change * cb["units"]).sum()})
    start, end = a[measure].sum(), b[measure].sum()
    return {
        "measure": measure,
        "label": s.label,
        "prior_label": prior.label,
        "start": start,
        "end": end,
        "change": end - start,
        "steps": [x | {"value": float(x["value"])} for x in steps],
        "unexplained": float(end - start - sum(x["value"] for x in steps)),
    }
