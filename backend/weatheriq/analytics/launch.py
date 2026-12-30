"""Launch plan of EcoShield: status, completion and the effect of delays.

The web page and the launch tracker workbook use the same rules; `tools/check_models.py` compares the workbook with this file.
"""

from __future__ import annotations

import datetime as dt
import json

import numpy as np

from .. import db
from ..config import REFERENCE
from ..text import number, pct
from . import ecoshield

STATES = ["Done", "Late", "In progress", "Waiting", "Planned"]
DAY = dt.timedelta(days=1)
FOCUS_STATES = 6  # the launch starts in this many states


def plan() -> dict:
    """The plan. Its gates and goals name values of the business case, so they follow every update."""
    case = ecoshield.business_case()
    years, zero = case["base"]["years"], case["npv_zero"]["price_premium"]
    premium = case["inputs"]["assumptions"]["price_premium"]["value"] if zero is None else zero
    text = (REFERENCE / "launch.json").read_text(encoding="utf-8")
    for name, value in {
        "premium": pct(premium),
        "rolls_first": number(round(years[1]["rolls"], -2)),
        "rolls_second": number(round(years[2]["rolls"], -3)),
    }.items():
        text = text.replace(f"{{{name}}}", value)
    return json.loads(text)


def budget(inputs: dict) -> list[dict]:
    """Money by the gate (0 to 3) that releases it. `inputs` is data/reference/ecoshield.json."""
    fixed, early = inputs["fixed"], inputs["fixed"]["development_phase_gate"]
    return [
        {"item": "Prototypes, tests and trials", "gate": 0, "amount": early},
        {"item": "Certification and remaining development", "gate": 1, "amount": fixed["development_cost"] - early},
        {"item": "Line conversion", "gate": 1, "amount": inputs["assumptions"]["capex"]["value"]},
        {"item": "Launch preparation in 2027", "gate": 1, "amount": fixed["marketing"][0]},
        {"item": "Launch marketing in 2028", "gate": 2, "amount": fixed["marketing"][1]},
        {"item": "Launch marketing in 2029", "gate": 3, "amount": fixed["marketing"][2]},
    ]


def tasks() -> list[dict]:
    """Tasks with the progress entered in the application."""
    return [
        t | {
            "start": dt.date.fromisoformat(t["start_date"][:10]),
            "due": dt.date.fromisoformat(t["due_date"][:10]),
            "after": list(t["depends_on"]),
        }
        for t in db.rows("SELECT * FROM app.launch_tasks ORDER BY task_id")
    ]


def open_before(task: dict, rows: list[dict]) -> int:
    """Number of unfinished tasks this one waits for."""
    return sum(r["task_id"] in task["after"] and r["progress"] < 100 for r in rows)


def state(task: dict, rows: list[dict], today: dt.date) -> str:
    if task["progress"] >= 100:
        return "Done"
    if task["due"] < today:
        return "Late"
    if task["progress"] > 0:
        return "In progress"
    return "Waiting" if open_before(task, rows) else "Planned"


def length(task: dict) -> int:
    """Calendar days, at least one. Long tasks count more in the completion rate."""
    return max((task["due"] - task["start"]).days, 1)


def expected(task: dict, today: dt.date) -> float:
    """Share that should be finished when the work runs evenly from start to due date."""
    return min(max(((today - task["start"]).days + 1) / ((task["due"] - task["start"]).days + 1), 0), 1)


def completed(rows: list[dict]) -> float:
    return sum(t["progress"] / 100 * length(t) for t in rows) / sum(length(t) for t in rows)


def should_be(rows: list[dict], today: dt.date) -> float:
    return sum(expected(t, today) * length(t) for t in rows) / sum(length(t) for t in rows)


def room(task: dict, rows: list[dict]) -> int | None:
    """Calendar days from the due date to the start of the first task that waits for it."""
    starts = [r["start"] for r in rows if task["task_id"] in r["after"]]
    return (min(starts) - task["due"]).days if starts else None


def workday(day: dt.date, n: int) -> dt.date:
    """Same as WORKDAY in Excel for n > 0: Monday to Friday, no holidays."""
    return np.busday_offset(day, n, roll="backward").astype(object)


def schedule(rows: list[dict], delays: dict[int, int] | None = None) -> dict[int, tuple[dt.date, dt.date]]:
    """New start and finish of every task when some take longer. Delays are working days.

    A task never starts before its planned date or before the tasks it waits for are finished. Those tasks must have lower numbers.
    """
    out: dict[int, tuple[dt.date, dt.date]] = {}
    for t in rows:
        start = max([t["start"], *(workday(out[k][1], 1) for k in t["after"])])
        days = int(np.busday_count(t["start"], t["due"] + DAY)) + (delays or {}).get(t["task_id"], 0)
        out[t["task_id"]] = (start, workday(start - DAY, days))
    return out
