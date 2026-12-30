"""Loads public and synthetic data into PostgreSQL and builds the marts."""

from __future__ import annotations

import io
import json
import time

import pandas as pd

from . import db
from .config import GENERATED, REAL, REFERENCE
from .geo import STATES

REAL_TABLES = {
    "market.permits": "permits_state_month.csv",
    "market.series": "series_catalog.csv",
    "market.macro": "macro_monthly.csv",
}
REFERENCE_TABLES = {
    "market.product_specs": "product_specs.csv",
    "market.competitor_specs": "competitor_specs.csv",
    "market.retail_prices": "retail_prices.csv",
    "market.page_findings": "public_page_findings.csv",
}
CORE_TABLES = [
    "channels",
    "distribution_centers",
    "products",
    "legacy_products",
    "distributors",
    "customers",
    "campaigns",
    "discount_policy",
    "rebate_tiers",
    "price_list",
    "order_lines",
    "returns",
    "rebates",
    "inventory",
    "budget",
    "listings",
]
INTEGERS = ["water_resistance_cm", "uv_days", "warranty_years"]


def _copy(table: str, df: pd.DataFrame) -> int:
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False)
    db.copy(table, df.columns, io.BytesIO(buffer.getvalue().encode()))
    return len(df)


def sources(counts: dict[str, int]) -> pd.DataFrame:
    info = json.loads((REAL / "sources.json").read_text(encoding="utf-8"))
    got = {k: v.get("retrieved") for k, v in info.items()}
    catalog = pd.read_csv(REAL / "series_catalog.csv")[["series_id", "source"]]
    macro = pd.read_csv(REAL / "macro_monthly.csv").merge(catalog, on="series_id")
    macro = macro.groupby(macro["source"].str.extract("(FRED|Labor|Census)")[0])["month"].agg(["size", "max"])
    ref = pd.read_csv(REFERENCE / "product_specs.csv")["retrieved"].max()
    real = "Real"
    table = [
        (
            "Building permits by state",
            "US Census Bureau, Building Permits Survey",
            real,
            info["permits_state_month"]["url"],
            counts["market.permits"],
            info["permits_state_month"]["last"],
            got["permits_state_month"],
            "Market scores, demand driver, forecasting",
        ),
        (
            "Construction spending",
            "US Census Bureau, Value of Construction Put in Place",
            real,
            "https://www.census.gov/construction/c30/c30index.html",
            *macro.loc["Census"],
            got["macro_monthly"],
            "Commercial demand driver",
        ),
        (
            "Housing starts and mortgage rate",
            "FRED, Federal Reserve Bank of St. Louis",
            real,
            "https://fred.stlouisfed.org/",
            *macro.loc["FRED"],
            got["macro_monthly"],
            "Market view, forecasting",
        ),
        (
            "Producer price indices",
            "US Bureau of Labor Statistics",
            real,
            "https://www.bls.gov/ppi/",
            *macro.loc["Labor"],
            got["macro_monthly"],
            "Material and freight cost index",
        ),
        (
            "State population",
            "US Census Bureau, Population Estimates",
            real,
            info["state_profile"]["url"],
            len(STATES),
            "2026",
            got["state_profile"],
            "Market scores",
        ),
        (
            "State precipitation normals",
            "NOAA National Centers for Environmental Information",
            real,
            info["state_profile"]["rain_url"],
            len(STATES) - 2,
            "1901-2000 mean",
            got["state_profile"],
            "Market scores",
        ),
        (
            "Product specifications",
            "DuPont public product pages and data sheets",
            real,
            "https://www.dupont.com/building/weatherization.html",
            counts["market.product_specs"],
            None,
            ref,
            "Product portfolio, product data checks",
        ),
        (
            "Competitor specifications",
            "Public pages of the manufacturers",
            real,
            "See market.competitor_specs.spec_url",
            counts["market.competitor_specs"],
            None,
            ref,
            "Competitive comparison",
        ),
        (
            "Retail prices",
            "Public reseller pages",
            real,
            "See market.retail_prices.url",
            counts["market.retail_prices"],
            None,
            ref,
            "Price per square foot, starting point of the synthetic price list",
        ),
        (
            "Price list and unit costs",
            "Estimated in this project",
            "Estimated",
            "docs/methodology.md",
            counts["core.price_list"],
            None,
            ref,
            "List price = public retail price x 0.72; costs follow real price indices",
        ),
        (
            "Orders, customers, distributors, rebates, returns",
            "Generated by weatheriq.synth",
            "Synthetic",
            "docs/methodology.md",
            counts["core.order_lines"],
            None,
            None,
            "All sales and profit figures",
        ),
        (
            "Inventory, budgets, campaigns, product listings",
            "Generated by weatheriq.synth",
            "Synthetic",
            "docs/methodology.md",
            counts["core.inventory"],
            None,
            None,
            "Inventory, budget variance, campaign return, product data quality",
        ),
    ]
    return pd.DataFrame(
        table, columns=["dataset", "provider", "kind", "url", "rows_loaded", "last_period", "retrieved", "used_for"]
    )


def run() -> dict:
    began = time.time()
    db.script("01_schema.sql")
    profile = pd.read_csv(REAL / "state_profile.csv")
    states = pd.DataFrame(STATES).merge(profile[["state", "population", "precip_normal_in"]], on="state")
    counts = {
        "market.states": _copy(
            "market.states",
            states[["state", "state_name", "fips", "region", "division", "population", "precip_normal_in"]],
        )
    }
    for folder, tables in ((REAL, REAL_TABLES), (REFERENCE, REFERENCE_TABLES)):
        for table, name in tables.items():
            df = pd.read_csv(folder / name)
            for c in df.columns.intersection(INTEGERS):
                df[c] = df[c].astype("Int64")
            counts[table] = _copy(table, df)
    for name in CORE_TABLES:
        counts[f"core.{name}"] = _copy(f"core.{name}", pd.read_parquet(GENERATED / f"{name}.parquet"))
    loaded = time.time()
    db.script("02_constraints.sql")
    db.execute("ANALYZE core.order_lines")
    db.script("03_marts.sql")
    db.script("07_descriptions.sql")
    s = sources(counts)
    s["rows_loaded"] = s["rows_loaded"].astype("Int64")
    _copy("audit.sources", s)
    db.script("04_security.sql")
    db.execute("ANALYZE")
    return {"rows": counts, "copy_seconds": round(loaded - began, 1), "seconds": round(time.time() - began, 1)}
