"""Reads the stored forecast results."""

from __future__ import annotations

import json
from functools import lru_cache

from .. import db
from ..config import RESULTS


def model_name(model: str) -> str:
    """Name of a forecasting model inside a sentence."""
    return {"Average": "average of SARIMA, Prophet and XGBoost", "Seasonal naive": "same month of last year"}.get(
        model, model
    )


@lru_cache(maxsize=1)
def meta() -> dict:
    return json.loads((RESULTS / "forecast_meta.json").read_text(encoding="utf-8"))


def history(family: str = "Total") -> list[dict]:
    return db.query("units_by_month", family=family)


def outlook(family: str = "Total") -> dict:
    """Next 12 months of the chosen model against the last 12 months."""
    rows = db.query("forecast_outlook", model=meta()["champion"], family=family)
    past = history(family)[-12:]
    now, before = sum(r["forecast"] for r in rows), sum(r["units"] for r in past)
    peak = max(rows, key=lambda r: r["forecast"])
    return {
        "family": family,
        "months": rows,
        "next_12": now,
        "last_12": before,
        "growth": now / before - 1,
        "peak_month": peak["month"],
        "peak_units": peak["forecast"],
    }
