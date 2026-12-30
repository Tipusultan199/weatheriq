"""Runs every model for the validation origins, the test origin and the future, then evaluates them."""

from __future__ import annotations

import time

import pandas as pd

from ..config import GENERATED, RESULTS
from . import HORIZON, models
from .data import demand, prepare, signals

FOLDS = 5  # validation origins
STEP = 3  # months between them


def origins(n: int) -> dict[int, str]:
    """Row numbers of the last known month. The last 12 months are the test; every validation target ends before it."""
    test = n - 1 - HORIZON
    validation = [test - HORIZON - STEP * i for i in range(FOLDS)][::-1]
    return {o: "validation" for o in validation} | {test: "test", n - 1: "future"}


def predict(names: list[str]) -> dict:
    """Writes data/results/predictions_<model>.csv for the named models."""
    history = demand()
    known = signals(history.index)
    importance, spent = [], {}
    for name in names:
        began, rows = time.time(), []
        for origin, split in origins(len(history)).items():
            past, seen = history.iloc[: origin + 1], known.iloc[: origin + 1]
            if name == "Seasonal naive":
                f = models.seasonal_naive(past)
            elif name == "SARIMA":
                f = models.sarima(past)
            elif name == "Prophet":
                f = models.prophet(past)
            else:
                f, weight = models.xgboost(past, seen, external=name == "XGBoost")
                if name == "XGBoost" and split == "future":
                    importance.append(weight)
            f.index = pd.date_range(past.index[-1], periods=HORIZON + 1, freq="MS")[1:]
            long = f.rename_axis("month").reset_index().melt("month", var_name="family", value_name="forecast")
            long["horizon"] = long.groupby("family").cumcount() + 1
            rows.append(long.assign(split=split, origin=past.index[-1]))
        out = pd.concat(rows)[["split", "origin", "family", "month", "horizon", "forecast"]]
        out["forecast"] = out["forecast"].round(1)
        slug = name.lower().replace(" ", "_")
        out.to_csv(RESULTS / f"predictions_{slug}.csv", index=False, date_format="%Y-%m-%d")
        spent[name] = round(time.time() - began, 1)
    if importance:
        importance[0].rename_axis("feature").rename("importance").sort_values(ascending=False).round(5).to_csv(
            RESULTS / "forecast_importance.csv"
        )
    return spent


def run() -> dict:
    from .evaluate import evaluate

    if (GENERATED / "order_lines.parquet").exists():
        prepare()
    spent = predict(["Seasonal naive", "SARIMA", "Prophet", "XGBoost", "XGBoost without indicators"])
    return {"seconds": spent} | evaluate()
