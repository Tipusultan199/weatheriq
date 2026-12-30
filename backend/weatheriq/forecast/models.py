"""The four models. Each one receives only data up to the forecast origin."""

from __future__ import annotations

import os
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import HORIZON

ORDERS = [
    ((0, 1, 1), (0, 1, 1, 12)),
    ((1, 1, 1), (0, 1, 1, 12)),
    ((1, 0, 1), (0, 1, 1, 12)),
    ((1, 1, 0), (1, 1, 0, 12)),
]
TREES = 300
XGB = {
    "objective": "reg:squarederror",
    "learning_rate": 0.05,
    "max_depth": 3,
    "min_child_weight": 5,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_lambda": 2.0,
    "seed": 2512,
    "nthread": 1,
}


def seasonal_naive(history: pd.DataFrame) -> pd.DataFrame:
    """Same month of last year."""
    return pd.DataFrame(history.iloc[-12:].to_numpy(), columns=history.columns)


def _best_sarima(values: np.ndarray) -> np.ndarray:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    best = None
    for order, seasonal in ORDERS:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = SARIMAX(np.log(values), order=order, seasonal_order=seasonal).fit(disp=False, maxiter=200)
        if np.isfinite(fit.aicc) and (best is None or fit.aicc < best.aicc):
            best = fit
    return np.exp(best.forecast(HORIZON))


def sarima(history: pd.DataFrame) -> pd.DataFrame:
    """Seasonal ARIMA on logs. The order is chosen by AICc on the training window only."""
    with ProcessPoolExecutor(max_workers=min(len(history.columns), os.cpu_count() or 1)) as pool:
        return pd.DataFrame(
            dict(zip(history.columns, pool.map(_best_sarima, [history[f].to_numpy() for f in history]), strict=True))
        )


def prophet(history: pd.DataFrame) -> pd.DataFrame:
    """Prophet with yearly seasonality that scales with the level."""
    from prophet import Prophet

    out = {}
    for family in history:
        m = Prophet(
            seasonality_mode="multiplicative",
            yearly_seasonality=5,
            weekly_seasonality=False,
            daily_seasonality=False,
            uncertainty_samples=0,
        )
        m.fit(pd.DataFrame({"ds": history.index, "y": history[family].to_numpy()}), algorithm="LBFGS")
        future = pd.DataFrame({"ds": pd.date_range(history.index[-1], periods=HORIZON + 1, freq="MS")[1:]})
        out[family] = m.predict(future)["yhat"].clip(lower=0).to_numpy()
    return pd.DataFrame(out)


def features(history: pd.DataFrame, known: pd.DataFrame, origin: int, horizon: int) -> pd.DataFrame:
    """One row per family for one origin and horizon. Uses rows 0..origin of the history and nothing later."""
    past = history.iloc[: origin + 1]
    mean12 = past.iloc[-12:].mean()
    mean3 = past.iloc[-3:].mean()
    month = (past.index[-1].month - 1 + horizon) % 12 + 1
    same_month = past.iloc[origin + horizon - 12]
    older = (
        past.iloc[origin + horizon - 24] / past.iloc[-24:-12].mean()
        if origin >= 23
        else pd.Series(np.nan, index=past.columns)
    )
    before = past.iloc[-15:-12].mean() if origin >= 14 else pd.Series(np.nan, index=past.columns)
    row = pd.DataFrame({
        "last_year_shape": np.log(same_month / mean12),
        "two_years_shape": np.log(older),
        "momentum": np.log(mean3 / mean12),
        "yearly_growth": np.log(mean3 / before),
    })
    row["horizon"], row["month_sin"], row["month_cos"] = (
        horizon,
        np.sin(2 * np.pi * month / 12),
        np.cos(2 * np.pi * month / 12),
    )
    for name, value in known.iloc[origin].items():
        row[name] = value
    for f in past.columns:
        row[f"family: {f}"] = (row.index == f).astype(int)
    return row


def xgboost(history: pd.DataFrame, known: pd.DataFrame, external: bool = True) -> tuple[pd.DataFrame, pd.Series]:
    """One model for all families and horizons. The target is the log ratio to the average of the last 12 months.

    Training pairs (origin, horizon) are used only when the target month is inside the history. Returns the forecast and
    the mean absolute contribution of each feature (TreeSHAP) on that forecast.
    """
    from xgboost import DMatrix, train as boost

    if not external:
        known = known.iloc[:, :0]
    last = len(history) - 1
    x, y = [], []
    for origin in range(11, last):
        base = np.log(history.iloc[origin - 11 : origin + 1].mean())
        for h in range(1, min(HORIZON, last - origin) + 1):
            x.append(features(history, known, origin, h))
            y.append(np.log(history.iloc[origin + h]) - base)
    train = pd.concat(x, ignore_index=True)
    model = boost(XGB, DMatrix(train, label=pd.concat(y, ignore_index=True)), num_boost_round=TREES)
    future = DMatrix(pd.concat([features(history, known, last, h) for h in range(1, HORIZON + 1)]))
    ratio = model.predict(future).reshape(HORIZON, -1)
    base = history.iloc[-12:].mean().to_numpy()
    shap = model.predict(future, pred_contribs=True)[:, :-1]
    return pd.DataFrame(np.exp(ratio) * base, columns=history.columns), pd.Series(
        np.abs(shap).mean(axis=0), index=train.columns
    )
