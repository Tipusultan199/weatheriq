"""The data files themselves: public data with sources, synthetic data with the promised size, structure and planted effects."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from weatheriq.config import FIRST_MONTH, GENERATED, N_TRANSACTIONS, REAL, REFERENCE
from weatheriq.geo import STATES

generated = pytest.mark.skipif(
    not (GENERATED / "order_lines.parquet").exists(), reason="run: python -m weatheriq generate"
)


# ---------------------------------------------------------------- public data


def test_permits_cover_every_state_and_month():
    p = pd.read_csv(REAL / "permits_state_month.csv", parse_dates=["month"])
    months = pd.date_range(p["month"].min(), p["month"].max(), freq="MS")
    assert set(p["state"]) == {s["state"] for s in STATES}
    assert len(STATES) == 50
    assert len(p) == 50 * len(months)
    assert not p.duplicated(["month", "state"]).any()
    assert (p.select_dtypes("number") >= 0).all(axis=None)


def test_every_public_file_names_its_source():
    catalog = pd.read_csv(REAL / "series_catalog.csv")
    macro = pd.read_csv(REAL / "macro_monthly.csv")
    assert set(macro["series_id"]) == set(catalog["series_id"])
    assert catalog["url"].str.startswith("https://").all()
    assert catalog["retrieved"].notna().all()
    for name, column in (
        ("products", "spec_url"),
        ("product_specs", "spec_url"),
        ("competitor_specs", "spec_url"),
        ("retail_prices", "url"),
    ):
        d = pd.read_csv(REFERENCE / f"{name}.csv")
        assert d[column].str.startswith("https://").all(), name
        assert d["retrieved"].notna().all(), name


def test_price_per_square_foot():
    r = pd.read_csv(REFERENCE / "retail_prices.csv").dropna(subset=["coverage_sqft"])
    assert np.allclose(r["price_usd"] / r["coverage_sqft"], r["usd_per_sqft"], atol=6e-5)


def test_product_list():
    p = pd.read_csv(REFERENCE / "products.csv")
    assert len(p) == p["sku_code"].nunique() == p["sku_id"].nunique() == 50
    assert p["family"].nunique() == 7
    rolls = p.dropna(subset=["width_in", "length_ft", "coverage_sqft"])
    rolls = rolls[rolls["unit"] == "roll"]
    assert np.allclose(rolls["width_in"] / 12 * rolls["length_ft"], rolls["coverage_sqft"], rtol=0.01)


# ---------------------------------------------------------------- synthetic data


@pytest.fixture(scope="module")
def lines() -> pd.DataFrame:
    return pd.read_parquet(GENERATED / "order_lines.parquet")


@generated
def test_size(lines):
    count = {
        n: len(pd.read_parquet(GENERATED / f"{n}.parquet"))
        for n in ("products", "customers", "distributors", "channels")
    }
    assert len(lines) == N_TRANSACTIONS
    assert count == {"products": 50, "customers": 2000, "distributors": 150, "channels": 5}
    assert f"{lines['order_date'].min():%Y-%m}" == FIRST_MONTH
    last = pd.read_csv(REAL / "permits_state_month.csv")["month"].max()[:7]
    assert f"{lines['order_date'].max():%Y-%m}" == last  # never beyond the public data


@generated
def test_no_duplicates(lines):
    assert lines["line_id"].is_unique
    assert not lines.duplicated(["order_id", "sku_id"]).any()
    assert not lines.drop(columns="line_id").duplicated().any()


@generated
def test_every_line_adds_up(lines):
    cents = (lines.select_dtypes("number") * 100).round()
    assert (cents["gross_sales"] == (lines["list_price"] * lines["quantity"] * 100).round()).mean() > 0.9999
    discounts = cents[["trade_discount", "volume_discount", "promo_discount", "special_discount"]].sum(axis=1)
    assert (cents["gross_sales"] - discounts == cents["invoiced_sales"]).all()
    amounts = [
        "gross_sales",
        "invoiced_sales",
        "rebate",
        "cash_discount",
        "material_cost",
        "conversion_cost",
        "overhead_cost",
        "freight_cost",
        "commission",
    ]
    assert (lines[amounts] >= 0).all(axis=None)


@generated
def test_returns_belong_to_orders(lines):
    r = pd.read_parquet(GENERATED / "returns.parquet").merge(
        lines, on="line_id", suffixes=("_returned", ""), validate="one_to_one"
    )
    assert (r["quantity_returned"] <= r["quantity"]).all()
    assert (r["credit"] <= r["invoiced_sales"] + 0.005).all()
    assert (r["return_date"] >= r["order_date"]).all()


@generated
def test_demand_follows_permits_and_season(lines):
    """The links that make the data realistic: more construction, more sales; more sales in summer than in winter."""
    customers = pd.read_parquet(GENERATED / "customers.parquet").set_index("customer_id")["state"]
    sold = lines["quantity"].groupby(lines["customer_id"].map(customers)).sum()
    permits = (
        pd.read_csv(REAL / "permits_state_month.csv")
        .query("month >= '2021-01-01'")
        .groupby("state")[["units_1", "units_2to4", "units_5plus"]]
        .sum()
        .sum(axis=1)
    )
    assert np.corrcoef(np.log(sold), np.log(permits.reindex(sold.index)))[0, 1] > 0.85
    month = lines["order_date"].dt.month
    assert (
        lines.loc[month.isin([6, 7, 8]), "quantity"].sum() > 1.15 * lines.loc[month.isin([12, 1, 2]), "quantity"].sum()
    )


@generated
def test_unapproved_discounts_come_from_the_planted_distributors(lines):
    truth = json.loads((GENERATED / "truth.json").read_text(encoding="utf-8"))
    unapproved = (lines["special_discount"] > 0) & lines["approval_code"].isna()
    share = (
        unapproved.groupby(lines["distributor_id"]).mean().sort_values(ascending=False)
    )  # lines without a distributor are left out
    planted = len(truth["leaky_distributors"])
    assert set(share.index[:planted].astype(int)) == set(truth["leaky_distributors"])
    assert share.iloc[planted - 1] > 2 * share.iloc[planted]  # a clear gap to everyone else


@generated
def test_same_seed_same_data(lines, tmp_path, monkeypatch):
    """A new run from the seed gives the same orders, so results can be reproduced on another computer."""
    from weatheriq.synth import generate

    if not hasattr(generate, "GENERATED"):
        pytest.skip("generator writes elsewhere")
    monkeypatch.setattr(generate, "GENERATED", tmp_path)
    generate.run()
    again = pd.read_parquet(tmp_path / "order_lines.parquet")
    pd.testing.assert_frame_equal(again, lines)
