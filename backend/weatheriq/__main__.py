"""Command line: python -m weatheriq <step> [<step> ...]

ingest     download the public data (keeps the saved copy when a source is down)
generate   build the synthetic commercial data from the seed
load       create the database and load everything
analyze    elasticity, price actions, campaigns, market scores, product data, anomalies, audit checks
forecast   train, validate and test the demand models (needs prophet and xgboost)
publish    load the saved forecasts into the database
exports    write the Excel, PowerPoint and PDF files
powerbi    write the data extracts, the semantic model and the report pages of the Power BI project
serve      start the API and the web application
build      generate + load + analyze + publish (offline, from the saved public data)
ensure     build, but only when the database is still empty
"""

from __future__ import annotations

import json
import sys


def filled() -> bool:
    from . import db

    try:
        return db.rows("SELECT count(*) AS n FROM mart.sales_cube")[0]["n"] > 0
    except db.pg8000.native.DatabaseError:  # the table does not exist yet
        return False


def main(steps: list[str]) -> int:
    if not steps or set(steps) & {"-h", "--help"}:
        print(__doc__)
        return 0
    if "ensure" in steps:
        i = steps.index("ensure")
        steps[i : i + 1] = [] if filled() else ["build"]
    if "build" in steps:
        i = steps.index("build")
        steps[i : i + 1] = ["generate", "load", "analyze", "publish"]
    for step in steps:
        if step == "ingest":
            from .ingest import run
        elif step == "generate":
            from .synth import run
        elif step == "load":
            from .load import run
        elif step == "analyze":
            from .analyze import run
        elif step == "forecast":
            from .forecast.train import run
        elif step == "publish":
            from .forecast.publish import run
        elif step == "powerbi":
            from .powerbi import run
        elif step == "exports":
            from .exports import run
        elif step == "serve":
            from .api import serve as run
        else:
            print(f"Unknown step: {step}\n{__doc__}")
            return 2
        result = run()
        print(step, json.dumps(result, indent=1, default=str), flush=True)
        if isinstance(result, dict) and result.get("failed"):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
