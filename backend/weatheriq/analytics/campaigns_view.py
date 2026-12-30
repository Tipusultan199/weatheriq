"""Campaign results joined with the campaign list."""

from __future__ import annotations

from .. import db


def campaigns() -> list[dict]:
    return db.rows(
        "SELECT c.*, r.* FROM core.campaigns c JOIN mart.campaign_results r USING (campaign_id) ORDER BY c.start_month"
        " DESC"
    )


def by_type() -> list[dict]:
    return db.rows(
        "SELECT campaign_type, count(*) AS campaigns, sum(r.spend) AS spend, sum(r.incremental_sales) AS"
        " incremental_sales, sum(r.incremental_profit) AS incremental_profit, (sum(r.incremental_profit) -"
        " sum(r.spend)) / sum(r.spend) AS roi, avg(r.uplift) AS uplift, sum(c.leads)::integer AS leads, sum(r.spend) /"
        " nullif(sum(c.leads), 0) AS cost_per_lead FROM core.campaigns c JOIN mart.campaign_results r USING"
        " (campaign_id) GROUP BY campaign_type ORDER BY roi DESC"
    )
