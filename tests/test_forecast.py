"""The forecast uses no future information, compares all models on the same months, and its stored numbers can be recomputed."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from weatheriq.config import GENERATED, REAL, RESULTS
from weatheriq.forecast import HORIZON, MODELS, data, evaluate, models, train

TRAINED = [m for m in MODELS if m != "Average"]


@pytest.fixture(scope="module")
def history() -> pd.DataFrame:
    return data.demand()


@pytest.fixture(scope="module")
def predictions() -> pd.DataFrame:
    return pd.concat([evaluate.read(m) for m in [*TRAINED, "XGBoost without indicators"]], ignore_index=True)


def test_the_test_year_is_never_used_for_the_choice(history):
    splits = train.origins(len(history))
    test = next(o for o, s in splits.items() if s == "test")
    assert test == len(history) - 1 - HORIZON
    for origin, split in splits.items():
        if split == "validation":
            assert origin + HORIZON <= test  # the last validation target is not later than the start of the test


def test_future_demand_does_not_change_the_inputs(history):
    known = data.signals(history.index)
    origin = len(history) - 1 - HORIZON
    spoiled = history.copy()
    spoiled.iloc[origin + 1 :] *= 5
    for horizon in range(1, HORIZON + 1):
        pd.testing.assert_frame_equal(
            models.features(history, known, origin, horizon), models.features(spoiled, known, origin, horizon)
        )


def test_indicators_wait_for_their_publication(history):
    raw = pd.read_csv(REAL / "macro_monthly.csv", parse_dates=["month"]).pivot(
        index="month", columns="series_id", values="value"
    )
    lag = pd.read_csv(REAL / "series_catalog.csv").set_index("series_id")["release_lag_months"]
    known = data.signals(history.index)
    for series, name in data.SIGNALS.items():
        for date in history.index[[20, 40, -13, -1]]:
            past = raw[series].loc[: date - pd.DateOffset(months=int(lag[series]))].asfreq("MS").ffill()
            if name == "mortgage_rate":
                assert known.loc[date, name] == pytest.approx(past.iloc[-1])
            else:
                assert known.loc[date, f"{name}_trend"] == pytest.approx(
                    np.log(past.iloc[-3:].mean() / past.iloc[-12:].mean())
                )


def test_every_forecast_date_has_all_indicators(history):
    assert data.signals(history.index).notna().all(axis=None)


def test_a_missing_indicator_stops_the_forecast(history):
    later = history.index.append(pd.DatetimeIndex([history.index[-1] + pd.DateOffset(months=m) for m in range(1, 7)]))
    with pytest.raises(ValueError, match="no published value"):
        data.signals(later)


def test_every_model_forecasts_the_same_months(predictions):
    keys = ["split", "origin", "family", "month", "horizon"]
    sets = [set(map(tuple, d[keys].to_numpy().tolist())) for _, d in predictions.groupby("model")]
    assert all(s == sets[0] for s in sets)
    assert len(sets[0]) == 7 * 7 * HORIZON  # seven dates, seven families
    assert not predictions.duplicated([*keys, "model"]).any()
    ahead = (
        (predictions["month"].dt.year - predictions["origin"].dt.year) * 12
        + predictions["month"].dt.month
        - predictions["origin"].dt.month
    )
    assert (ahead == predictions["horizon"]).all()


def test_the_simple_rule_is_last_years_month(history, predictions):
    naive = predictions[predictions["model"] == "Seasonal naive"]
    last_year = [
        history.loc[m - pd.DateOffset(years=1), f] for m, f in zip(naive["month"], naive["family"], strict=True)
    ]
    assert np.allclose(naive["forecast"], last_year)


def test_scores_and_choice_can_be_recomputed(history, predictions):
    actual = history.stack().rename("actual").rename_axis(["month", "family"]).reset_index()
    average = (
        predictions[predictions["model"].isin(["SARIMA", "Prophet", "XGBoost"])]
        .groupby(["split", "origin", "family", "month", "horizon"], as_index=False)["forecast"]
        .mean()
    )
    d = pd.concat([predictions, average.assign(model="Average")]).merge(actual, on=["month", "family"])
    meta = json.loads((RESULTS / "forecast_meta.json").read_text(encoding="utf-8"))
    for split in ("validation", "test"):
        for model, saved in meta[f"{split}_wape"].items():
            x = d[(d["split"] == split) & (d["model"] == model)]
            assert (x["forecast"] - x["actual"]).abs().sum() / x["actual"].sum() == pytest.approx(saved, abs=6e-5)
    choice = {m: meta["validation_wape"][m] for m in MODELS}
    assert meta["champion"] == min(choice, key=choice.get)


def test_ranges_and_totals():
    f = pd.read_csv(RESULTS / "forecast.csv")
    assert (f["lo95"] <= f["lo80"]).all()
    assert (f["lo80"] < f["forecast"]).all()
    assert (f["forecast"] < f["hi80"]).all()
    assert (f["hi80"] <= f["hi95"]).all()
    families = f[f["family"] != "Total"].groupby(["model", "split", "month"])["forecast"].sum()
    total = f[f["family"] == "Total"].set_index(["model", "split", "month"])["forecast"]
    assert np.allclose(families.sort_index(), total.sort_index(), atol=1)


@pytest.mark.skipif(not (GENERATED / "order_lines.parquet").exists(), reason="run: python -m weatheriq generate")
def test_saved_demand_equals_the_orders(history):
    lines = pd.read_parquet(GENERATED / "order_lines.parquet", columns=["order_date", "quantity"])
    sold = lines.groupby(lines["order_date"].dt.to_period("M").dt.to_timestamp())["quantity"].sum()
    assert (sold == history.sum(axis=1)).all()
