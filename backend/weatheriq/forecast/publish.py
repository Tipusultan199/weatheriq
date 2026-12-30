"""Loads the saved forecast results into the database, so the app starts without retraining."""

from __future__ import annotations

import pandas as pd

from .. import db
from ..analyze import store
from ..config import RESULTS


def run() -> dict:
    db.script("06_forecast.sql")
    db.script("04_security.sql")
    out = {}
    for table, name in (
        ("forecast", "forecast"),
        ("forecast_scores", "forecast_scores"),
        ("forecast_importance", "forecast_importance"),
    ):
        out[table] = store(f"mart.{table}", pd.read_csv(RESULTS / f"{name}.csv").to_dict("records"))
    sold = db.rows("SELECT max(month) AS m, sum(units)::bigint AS u FROM mart.sales_cube")[0]
    used = pd.read_csv(RESULTS / "demand_monthly.csv")
    if used["month"].max() != sold["m"] or abs(used["units"].sum() / sold["u"] - 1) > 0.001:
        return {
            "rows": out,
            "failed": "The saved forecast belongs to other demand data. Run: python -m weatheriq forecast publish",
        }
    return {"rows": out}
