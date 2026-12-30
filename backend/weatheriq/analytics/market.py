"""State opportunity score: real construction indicators first, then our own (synthetic) position."""

from __future__ import annotations

import pandas as pd

from .. import db

ATTRACTIVENESS = {
    "size_score": 0.45,
    "growth_score": 0.25,
    "intensity_score": 0.15,
    "weather_score": 0.15,
}  # real public data
OPPORTUNITY = {"gap_score": 0.65, "access_score": 0.35}  # synthetic sales against real activity
BLEND = (0.6, 0.4)


def _score(v: pd.Series) -> pd.Series:
    return (v.rank(method="average") - 1) / (v.notna().sum() - 1) * 100


def market_scores() -> list[dict]:
    d = pd.DataFrame(db.query("market_base"))
    num = [c for c in d.columns if c not in ("state", "state_name", "fips", "region", "division")]
    d[num] = d[num].astype(float)
    d["permit_growth"] = d["permits_12m"] / d["permits_prior_12m"] - 1
    d["permits_per_1000"] = d["permits_12m"] / d["population"] * 1000
    d["single_family_share"] = d["single_family"] / d["permits_12m"]
    d["sales_growth"] = d["net_sales_12m"] / d["net_sales_prior"] - 1
    d["sales_per_permit"] = d["net_sales_12m"] / d["equivalents"]
    average = d["net_sales_12m"].sum() / d["equivalents"].sum()
    d["penetration_index"] = d["sales_per_permit"] / average
    d["permits_per_distributor"] = d["permits_12m"] / d["distributors"].clip(lower=0.5)
    d["headroom_usd"] = ((average - d["sales_per_permit"]) * d["equivalents"]).clip(lower=0)
    d["size_score"] = _score(d["equivalents"])
    d["growth_score"] = _score(d["permit_growth"])
    d["intensity_score"] = _score(d["permits_per_1000"])
    d["weather_score"] = _score(d["precip_normal_in"].fillna(d["precip_normal_in"].median()))
    d["gap_score"] = _score(-d["penetration_index"])
    d["access_score"] = _score(d["permits_per_distributor"])
    d["attractiveness"] = sum(d[k] * w for k, w in ATTRACTIVENESS.items())
    d["opportunity"] = sum(d[k] * w for k, w in OPPORTUNITY.items())
    d["score"] = BLEND[0] * d["attractiveness"] + BLEND[1] * d["opportunity"]
    d["rank"] = d["score"].rank(ascending=False, method="first").astype(int)
    strong, thin = d["attractiveness"] >= 55, d["penetration_index"] < 0.85
    d["position"] = "Maintain"
    d.loc[strong & thin, "position"] = "Invest: close the gap"
    d.loc[strong & ~thin, "position"] = "Defend and grow"
    d.loc[~strong & thin, "position"] = "Selective"
    d = d.rename(columns={"precip_normal_in": "precip_in"})
    for c in ("population", "permits_12m", "permits_prior_12m", "distributors"):
        d[c] = d[c].astype(int)
    keep = [
        "state",
        "state_name",
        "region",
        "division",
        "population",
        "permits_12m",
        "permits_prior_12m",
        "permit_growth",
        "permits_per_1000",
        "value_12m_musd",
        "single_family_share",
        "precip_in",
        "net_sales_12m",
        "sales_growth",
        "sales_per_permit",
        "penetration_index",
        "distributors",
        "permits_per_distributor",
        *ATTRACTIVENESS,
        *OPPORTUNITY,
        "attractiveness",
        "opportunity",
        "score",
        "rank",
        "headroom_usd",
        "position",
    ]
    return d.sort_values("rank")[keep].to_dict("records")
