"""Demand history and the public indicators that were already published at each forecast date."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import GENERATED, REAL, RESULTS

SIGNALS = {  # series: (feature name, months between the reference month and its publication)
    "PERMIT": "permits",
    "HOUST1F": "single_family_starts",
    "C30_NONRES": "nonresidential_spending",
    "MORTGAGE30US": "mortgage_rate",
    "WPU066": "resin_price",
}


def prepare() -> pd.DataFrame:
    """Units sold per family and month, from the order lines."""
    lines = pd.read_parquet(GENERATED / "order_lines.parquet", columns=["order_date", "sku_id", "quantity"])
    family = pd.read_parquet(GENERATED / "products.parquet", columns=["sku_id", "family"]).set_index("sku_id")["family"]
    d = lines.assign(family=lines["sku_id"].map(family), month=lines["order_date"].dt.strftime("%Y-%m-01"))
    d = d.groupby(["family", "month"], as_index=False)["quantity"].sum().rename(columns={"quantity": "units"})
    RESULTS.mkdir(parents=True, exist_ok=True)
    d.to_csv(RESULTS / "demand_monthly.csv", index=False)
    return d


def demand() -> pd.DataFrame:
    """Months in rows, families in columns."""
    d = pd.read_csv(RESULTS / "demand_monthly.csv", parse_dates=["month"])
    return d.pivot(index="month", columns="family", values="units").astype(float)


def signals(months: pd.DatetimeIndex) -> pd.DataFrame:
    """Indicator values as known at the end of each month.

    A series with a two-month release lag contributes its value from two months earlier. The files hold today's revised
    figures, not the first releases; that limitation is documented.
    """
    macro = pd.read_csv(REAL / "macro_monthly.csv", parse_dates=["month"])
    lag = pd.read_csv(REAL / "series_catalog.csv").set_index("series_id")["release_lag_months"]
    out = {}
    for series, name in SIGNALS.items():
        s = macro[macro["series_id"] == series].set_index("month")["value"].asfreq("MS").ffill()
        known = s.shift(
            int(lag[series]), freq="MS"
        )  # moves the dates, so the newest published value reaches the last month
        if name == "mortgage_rate":
            out[name] = known
            out[f"{name}_change"] = known.diff(3)
        else:
            out[f"{name}_trend"] = np.log(known.rolling(3).mean() / known.rolling(12).mean())
    table = pd.DataFrame(out).reindex(months)
    if table.isna().any(axis=None):  # XGBoost would accept a gap silently and give a wrong forecast
        raise ValueError(f"An indicator has no published value: {', '.join(table.columns[table.isna().any()])}")
    return table
