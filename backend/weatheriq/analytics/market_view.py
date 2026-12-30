"""Public market data in the form the reports need. Everything here is real data, no synthetic sales."""

from __future__ import annotations

import datetime as dt

from .. import db
from ..text import full_name


def mood(ind: dict) -> str:
    """Do housing starts and building permits grow? Both: strong, one of them: mixed, none: weak."""
    return ("weak", "mixed", "strong")[sum(ind[k]["change"] > 0 for k in ("HOUST", "PERMIT"))]


def indicators() -> dict[str, dict]:
    """Latest value and change over one year by series id. For percentages the change is in points."""
    return {r["series_id"]: r for r in db.query("indicators")}


def series(series_id: str) -> list[dict]:
    return db.rows(
        "SELECT month, value FROM market.macro WHERE series_id = :s AND month >= '2021-01-01' ORDER BY month",
        s=series_id,
    )


def shelf() -> list[dict]:
    return [
        r | {"name": full_name(r["brand"], r["product"]), "own": r["brand"] == "DuPont"}
        for r in db.query("shelf_prices")
    ]


def prices_read() -> dt.date:
    """Day on which the reseller pages were read."""
    return dt.date.fromisoformat(db.rows("SELECT max(retrieved) AS day FROM market.retail_prices")[0]["day"][:10])


def specs() -> list[dict]:
    return [
        r | {"name": full_name(r["brand"], r["product"]), "own": r["brand"] == "DuPont"}
        for r in db.rows("SELECT * FROM market.competitor_specs")
    ]


def permits_by_region() -> dict[str, list[dict]]:
    """Homes permitted per region, sum of twelve months, from the first full year on."""
    rows = db.rows(
        "SELECT s.region, p.month, sum(p.units_1 + p.units_2to4 + p.units_5plus)::integer AS homes FROM market.permits"
        " p JOIN market.states s USING (state) GROUP BY 1, 2 ORDER BY 1, 2"
    )
    out: dict[str, list[dict]] = {}
    for region in ("South", "West", "Midwest", "Northeast"):
        mine = [r for r in rows if r["region"] == region]
        out[region] = [
            {"month": mine[i]["month"], "homes": sum(r["homes"] for r in mine[i - 11 : i + 1])}
            for i in range(11, len(mine))
        ]
    return out


def states() -> list[dict]:
    return db.rows("SELECT * FROM mart.market_scores ORDER BY rank")
