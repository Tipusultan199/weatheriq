"""Scores, model choice, prediction intervals and the final forecast."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import RESULTS
from . import MODELS
from .data import demand

LEVELS = {"80": 0.80, "95": 0.95}
BUCKETS = [(1, 3), (4, 6), (7, 12)]


def read(name: str) -> pd.DataFrame:
    slug = name.lower().replace(" ", "_")
    return pd.read_csv(RESULTS / f"predictions_{slug}.csv", parse_dates=["origin", "month"]).assign(model=name)


def scores(d: pd.DataFrame) -> dict:
    error = d["forecast"] - d["actual"]
    return {
        "mae": error.abs().mean(),
        "rmse": np.sqrt((error**2).mean()),
        "wape": error.abs().sum() / d["actual"].sum(),
        "bias": error.sum() / d["actual"].sum(),
        "n": len(d),
    }


def with_total(d: pd.DataFrame) -> pd.DataFrame:
    keys = ["model", "split", "origin", "month", "horizon"]
    total = d.groupby(keys, as_index=False)[["forecast", "actual"]].sum(min_count=7).assign(family="Total")
    return pd.concat([d, total], ignore_index=True)


def bucket(h: pd.Series) -> pd.Series:
    return h.map(lambda v: next(i for i, (a, b) in enumerate(BUCKETS) if a <= v <= b))


def widths(validation: pd.DataFrame) -> pd.DataFrame:
    """Half-width of the interval in logs, from the validation errors of the same model at a similar horizon.

    Families are pooled; the total has its own, smaller errors. The finite-sample correction (n + 1) / n is applied.
    """
    v = validation.assign(
        error=np.log(validation["actual"] / validation["forecast"]).abs(),
        bucket=bucket(validation["horizon"]),
        level=np.where(validation["family"] == "Total", "Total", "Family"),
    )
    out = []
    for (model, level, b), g in v.groupby(["model", "level", "bucket"]):
        q = {f"w{k}": g["error"].quantile(min(p * (len(g) + 1) / len(g), 1)) for k, p in LEVELS.items()}
        out.append({"model": model, "level": level, "bucket": b} | q)
    return pd.DataFrame(out)


def with_intervals(d: pd.DataFrame, w: pd.DataFrame) -> pd.DataFrame:
    d = d.assign(bucket=bucket(d["horizon"]), level=np.where(d["family"] == "Total", "Total", "Family"))
    d = d.merge(w, on=["model", "level", "bucket"])
    for k in LEVELS:
        d[f"lo{k}"], d[f"hi{k}"] = d["forecast"] * np.exp(-d[f"w{k}"]), d["forecast"] * np.exp(d[f"w{k}"])
    return d.drop(columns=["bucket", "level", *[f"w{k}" for k in LEVELS]])


def evaluate() -> dict:
    actual = demand().rename_axis(columns="family").stack().rename("actual").reset_index()
    parts = [read(m) for m in MODELS[:-1]]
    keys = ["split", "origin", "family", "month", "horizon"]
    average = (
        pd.concat([p for p in parts if p["model"].iloc[0] != "Seasonal naive"])
        .groupby(keys, as_index=False)["forecast"]
        .mean()
    )
    ablation = read("XGBoost without indicators")
    d = pd.concat([*parts, average.assign(model="Average"), ablation], ignore_index=True)
    d = with_total(d.merge(actual, on=["family", "month"], how="left"))

    table = []
    for split in ("validation", "test"):
        for (model, family), g in d[d["split"] == split].groupby(["model", "family"]):
            table.append({"split": split, "model": model, "family": family} | scores(g))
        for model, g in d[(d["split"] == split) & (d["family"] != "Total")].groupby("model"):
            table.append({"split": split, "model": model, "family": "All families"} | scores(g))
    table = pd.DataFrame(table)
    table.round(5).to_csv(RESULTS / "forecast_scores.csv", index=False)

    ranking = table[
        (table["split"] == "validation") & (table["family"] == "All families") & table["model"].isin(MODELS)
    ]
    champion = ranking.sort_values("wape")["model"].iloc[0]  # chosen before looking at the test year
    w = widths(d[d["split"] == "validation"])
    out = with_intervals(d[d["split"].isin(["test", "future"]) & d["model"].isin(MODELS)], w)
    numbers = out.select_dtypes("number").columns
    out[numbers] = out[numbers].round(1)
    out.to_csv(RESULTS / "forecast.csv", index=False, date_format="%Y-%m-%d")
    t = out[(out["split"] == "test") & (out["model"] == champion)]
    inside = {k: t["actual"].between(t[f"lo{k}"], t[f"hi{k}"]) for k in LEVELS}

    def wape(split: str, model: str) -> float:
        return float(table.query("split == @split and model == @model and family == 'All families'")["wape"].iloc[0])

    meta = {
        "champion": champion,
        "validation_origins": [f"{o:%Y-%m}" for o in sorted(d.loc[d["split"] == "validation", "origin"].unique())],
        "test_months": [f"{t['month'].min():%Y-%m}", f"{t['month'].max():%Y-%m}"],
        "validation_wape": {m: round(wape("validation", m), 4) for m in [*MODELS, "XGBoost without indicators"]},
        "test_wape": {m: round(wape("test", m), 4) for m in [*MODELS, "XGBoost without indicators"]},
        "test_coverage": {k: round(float(v.mean()), 3) for k, v in inside.items()},
        "test_wape_total": round(
            float(table.query("split == 'test' and model == @champion and family == 'Total'")["wape"].iloc[0]), 4
        ),
        "test_bias": round(
            float(table.query("split == 'test' and model == @champion and family == 'All families'")["bias"].iloc[0]), 4
        ),
    }
    (RESULTS / "forecast_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta
