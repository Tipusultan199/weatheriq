"""Campaign return, measured against regions that did not run the campaign (difference in differences)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import db


def campaign_results() -> list[dict]:
    """For each product family: log orders by region and month, minus the region's usual season, its level that year
    and the month's national level.

    What remains during a campaign, compared with quiet months, is the uplift. Orders are used because a few very large
    order lines make dollars much noisier. One campaign alone is still a noisy measurement, so each estimate is pulled
    towards the average of its campaign type (empirical Bayes). Carry-over after the campaign is not counted.
    """
    panel = pd.DataFrame(db.query("campaign_panel"))
    panel["month"] = pd.to_datetime(panel["month"])
    campaigns = pd.DataFrame(db.rows("SELECT * FROM core.campaigns ORDER BY campaign_id"))
    out = []
    for family, group in campaigns.groupby("family"):
        d = panel[panel["family"] == family].reset_index(drop=True)
        season = pd.get_dummies(d["region"] + d["month"].dt.month.astype(str), dtype=float)
        month = pd.get_dummies(d["month"], drop_first=True, dtype=float)
        flags = np.column_stack(
            [(d["region"] == c.region) & d["month"].between(c.start_month, c.end_month) for c in group.itertuples()]
        ).astype(float)
        after = np.column_stack([  # carry-over months get their own term so they do not count as quiet months
            (d["region"] == c.region) & (d["month"] == pd.Timestamp(c.end_month) + pd.DateOffset(months=1))
            for c in group.itertuples()
        ]).astype(float)
        after = after[:, after.any(axis=0)]
        year = pd.get_dummies(
            d["region"] + d["month"].dt.year.astype(str), dtype=float
        )  # regions grow at different speeds
        x = np.column_stack([flags, after, season, month, year])
        y = np.log(d["lines"].to_numpy())
        inverse = np.linalg.pinv(x.T @ x)
        beta = inverse @ x.T @ y
        resid = y - x @ beta
        sigma2 = resid @ resid / (len(y) - np.linalg.matrix_rank(x))
        margin = d["contribution"].to_numpy()
        for j, c in enumerate(group.itertuples()):
            on = flags[:, j] == 1
            actual = d.loc[on, "net_sales"].sum()
            out.append({
                "campaign_id": c.campaign_id,
                "type": c.campaign_type,
                "raw": beta[j],
                "raw_se": np.sqrt(sigma2 * inverse[j, j]),
                "actual_sales": actual,
                "rate": margin[on].sum() / actual,
                "spend": c.actual_spend_usd,
            })
    r = pd.DataFrame(out).sort_values("campaign_id", ignore_index=True)
    return [_judge(x) for x in _shrink(r).to_dict("records")]


def _shrink(r: pd.DataFrame) -> pd.DataFrame:
    w = 1 / r["raw_se"] ** 2
    mean = (r["raw"] * w).groupby(r["type"]).transform("sum") / w.groupby(r["type"]).transform("sum")
    between = max(((r["raw"] - mean) ** 2 - r["raw_se"] ** 2).mean(), 0.02**2)
    mean_var = 1 / w.groupby(r["type"]).transform("sum")
    weight = between / (between + r["raw_se"] ** 2)
    r["log_uplift"] = weight * r["raw"] + (1 - weight) * mean
    r["std_error"] = np.sqrt(weight * r["raw_se"] ** 2 + (1 - weight) ** 2 * mean_var)
    return r


def _judge(x: dict) -> dict:
    b, se, actual, spend = x["log_uplift"], x["std_error"], x["actual_sales"], x["spend"]
    extra = {k: actual * (1 - np.exp(-v)) for k, v in (("mid", b), ("low", b - 1.28 * se), ("high", b + 1.28 * se))}
    profit = {k: v * x["rate"] for k, v in extra.items()}
    if profit["low"] > spend:
        verdict = "Repeat"
    elif profit["high"] < spend:
        verdict = "Stop or redesign"
    else:
        verdict = "Promising, test again" if profit["mid"] > spend else "Unproven, test again"
    return {
        "campaign_id": x["campaign_id"],
        "baseline_sales": actual - extra["mid"],
        "actual_sales": actual,
        "uplift": np.exp(b) - 1,
        "std_error": se,
        "incremental_sales": extra["mid"],
        "incremental_profit": profit["mid"],
        "profit_low": profit["low"],
        "profit_high": profit["high"],
        "spend": spend,
        "roi": (profit["mid"] - spend) / spend,
        "verdict": verdict,
    }
