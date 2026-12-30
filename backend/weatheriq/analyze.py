"""Runs every analysis once and stores the results, then runs the audit checks."""

from __future__ import annotations

import io
import json
import time

import pandas as pd

from . import db
from .analytics import anomalies, campaigns, market, pricing
from .config import N_TRANSACTIONS, REFERENCE, SQL


def store(table: str, records: list[dict]) -> int:
    db.execute(f"TRUNCATE {table}")
    df = pd.DataFrame(records)
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False)
    db.copy(table, df.columns, io.BytesIO(buffer.getvalue().encode()))
    return len(df)


def seed_app_state() -> dict:
    """Fills the product data workflow and the launch plan. Progress made in the app is kept."""
    found = db.query("listing_checks")
    if not db.rows("SELECT 1 FROM app.listing_issues LIMIT 1"):
        store("app.listing_issues", [{"issue_id": i + 1} | x for i, x in enumerate(found)])
    if not db.rows("SELECT 1 FROM app.launch_tasks LIMIT 1"):
        tasks = json.loads((REFERENCE / "launch.json").read_text(encoding="utf-8"))["tasks"]
        store(
            "app.launch_tasks",
            [
                {
                    "task_id": t["id"],
                    "phase": t["phase"],
                    "task": t["task"],
                    "department": t["dept"],
                    "start_date": t["start"],
                    "due_date": t["due"],
                    "depends_on": "{" + ",".join(map(str, t["after"])) + "}",
                    "is_gate": t.get("gate", False),
                    "progress": t["progress"],
                }
                for t in tasks
            ],
        )
    return {"listing_issues": len(found)}


def checks() -> list[dict]:
    months = len(
        pd.period_range("2019-01", db.rows("SELECT max(month) AS m FROM market.permits")[0]["m"][:7], freq="M")
    )
    text = (SQL / "checks.sql").read_text(encoding="utf-8")
    result = [{"check_id": i + 1} | r for i, r in enumerate(db.rows(text, lines=N_TRANSACTIONS, permit_months=months))]
    store("audit.checks", result)
    return result


def run() -> dict:
    began = time.time()
    db.script("05_models.sql")
    db.script("04_security.sql")
    elastic = pricing.elasticities()
    out = {
        "elasticity": store("mart.elasticity", elastic),
        "price_actions": store("mart.price_actions", pricing.price_actions(elastic)),
        "campaign_results": store("mart.campaign_results", campaigns.campaign_results()),
        "market_scores": store("mart.market_scores", market.market_scores()),
        "anomalies": store("mart.anomalies", anomalies.anomalies()),
    } | seed_app_state()
    result = checks()
    failed = [c for c in result if not c["passed"]]
    return {
        "rows": out,
        "checks": f"{len(result) - len(failed)} of {len(result)} passed",
        "failed": failed,
        "seconds": round(time.time() - began, 1),
    }
