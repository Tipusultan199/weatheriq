"""Star schema extracts in powerbi/data. One SQL file per CSV file: sql/queries/powerbi/<name>.sql."""

from __future__ import annotations

import csv

from .. import db
from ..analytics import forecast_view
from ..config import ROOT

FOLDER = ROOT / "powerbi" / "data"
FILES = [
    "sales",
    "budget",
    "forecast",
    "forecast_total",
    "rebates",
    "price_actions",
    "families",
    "products",
    "regions",
    "channels",
    "states",
    "partners",
]
NEEDS_MODEL = {"forecast", "forecast_total"}


def build() -> dict[str, int]:
    FOLDER.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name in FILES:
        rows = db.query(
            f"powerbi/{name}", **({"model": forecast_view.meta()["champion"]} if name in NEEDS_MODEL else {})
        )
        with open(FOLDER / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(rows[0])
            out.writerows([int(v) if isinstance(v, float) and v.is_integer() else v for v in r.values()] for r in rows)
        counts[name] = len(rows)
    return counts
