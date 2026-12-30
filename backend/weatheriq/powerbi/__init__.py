"""Power BI project: CSV extracts, semantic model (TMDL) and report pages (PBIR).

The Power Query scripts (powerbi/queries) and the measures (powerbi/measures.dax) are written by hand.
This package reads them and writes the project files around them, so both exist in one place only.
"""

from __future__ import annotations

from . import extracts, model, report


def run() -> dict:
    rows = extracts.build()
    return {"rows": rows} | model.build() | report.build()
