"""Changes the inputs of the model workbooks in Excel and compares the results with the Python functions.

    python tools/check_models.py deliverables [financial | pricing | launch]

Needs Windows with Excel, and the database for the starting values. The files are opened read-only and not saved.
"""

from __future__ import annotations

import datetime as dt
import random
import sys
from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from weatheriq import db  # noqa: E402
from weatheriq.analytics import ecoshield as eco, launch, simulator  # noqa: E402


def close(a: object, b: object) -> bool:
    return (
        abs(a - b) <= 1e-6 * max(abs(a), abs(b), 1)
        if isinstance(a, (int, float)) and isinstance(b, (int, float))
        else a == b
    )


def financial_model(excel, path: Path) -> list[str]:
    facts, cfg, bad = eco.base_facts(), eco.inputs(), []
    names = list(cfg["assumptions"])
    book = excel.Workbooks.Open(str(path.resolve()), UpdateLinks=0, ReadOnly=True)
    value = lambda name: book.Names(name).RefersToRange.Value2
    rng, tests = random.Random(7), [(name, changes) for name, changes in cfg["scenarios"].items()]
    for _ in range(12):
        tests.append(
            ("My values", {k: rng.uniform(*sorted((v["low"], v["high"]))) for k, v in cfg["assumptions"].items()})
        )
    for i, (scenario, changes) in enumerate(tests):
        if scenario == "My values":
            for j, k in enumerate(names):
                book.Worksheets("Inputs").Cells(6 + j, 7).Value2 = changes[k]
        book.Worksheets("Summary").Range("B4").Value2 = scenario
        excel.Calculate()
        want = eco.evaluate(facts, changes)
        pairs = {
            "NPV_live": want["npv"],
            "IRR_live": want["irr"] if want["irr"] is not None else "n/a",
            "Payback_live": want["payback_years"] or "not within 5 years",
            "ROI_live": want["roi"],
            "Investment_live": want["investment"],
            "Break_even_live": want["break_even_rolls"] or "never",
            "NPV_check": 0.0,
        }
        for name, w in pairs.items():
            if not close(value(name), w):
                bad.append(f"{scenario} {i}: {name} Excel {value(name)}, Python {w}")
        sheet = book.Worksheets("Sensitivity")
        for row, k in ((29, "volume_factor"), (30, "price_premium"), (31, "cannibalization")):
            x = sheet.Cells(row, 3).Value2
            if abs(eco.evaluate(facts, {**changes, k: x})["npv"]) > 1:
                bad.append(f"{scenario} {i}: NPV is not zero at {k} = {x}")
        for row, column in ((37, 2), (40, 6), (43, 8)):  # corners and middle of the volume and premium table
            v, p = sheet.Cells(row, 1).Value2, sheet.Cells(36, column).Value2
            w = eco.evaluate(facts, {**changes, "volume_factor": v, "price_premium": p})["npv"]
            if not close(sheet.Cells(row, column).Value2, w):
                bad.append(f"{scenario} {i}: table at {v}, {p}: Excel {sheet.Cells(row, column).Value2}, Python {w}")
        ranges = [sheet.Cells(r, 3).Value2 - sheet.Cells(r, 2).Value2 for r in range(17, 25)]
        if any(abs(a) < abs(b) - 0.01 for a, b in zip(ranges, ranges[1:])):
            bad.append(f"{scenario} {i}: tornado is not sorted")
    book._FlagAsMethod("Close")  # pywin32 sometimes takes it for a property
    book.Close(False)
    print(f"{path.name}: {len(tests)} settings tested, {len(bad)} differences")
    return bad


def pricing_model(excel, path: Path) -> list[str]:
    base, elastic, bad = simulator.base(), {e["family"]: e for e in db.rows("SELECT * FROM mart.elasticity")}, []
    partners, tiers = db.query("rebate_partners"), db.rows("SELECT * FROM core.rebate_tiers ORDER BY min_yearly_sales")
    book = excel.Workbooks.Open(str(path.resolve()), UpdateLinks=0, ReadOnly=True)
    excel.Calculation = -4135  # manual, so that every setting is calculated once
    main, products = book.Worksheets("Simulator"), book.Worksheets("Products")
    top = next(r for r in range(30, 60) if main.Cells(r, 1).Value2 == "Units")
    families = [main.Cells(r, 1).Value2 for r in range(25, 25 + len(elastic))]
    rng, tests = random.Random(11), 8
    for i in range(tests):
        plan = {
            "price": rng.uniform(-0.08, 0.08),
            "discount_points": rng.uniform(-0.03, 0.03),
            "leakage_recovered": rng.random(),
            "rebate_points": rng.uniform(-0.01, 0.01),
            "material": rng.uniform(-0.1, 0.1),
            "conversion": rng.uniform(-0.1, 0.1),
            "overhead": rng.uniform(-0.1, 0.1),
            "freight": rng.uniform(-0.2, 0.2),
            "market": rng.uniform(-0.1, 0.1),
            "fixed_overhead": bool(i % 2),
        }
        plan["family_price"] = {f: rng.uniform(-0.05, 0.05) for f in rng.sample(families, 3)}
        plan["sku_price"] = {r["sku_code"]: rng.choice([0.0, 0.04, -0.03]) for r in rng.sample(base, 6)}
        main.Range("B6").Value2 = "My plan"
        for k, key in enumerate((
            "price",
            "discount_points",
            "leakage_recovered",
            "rebate_points",
            "material",
            "conversion",
            "overhead",
            "freight",
            "market",
        )):
            main.Cells(7 + k, 2).Value2 = plan[key]
        main.Range("B16").Value2 = "Yes" if plan["fixed_overhead"] else "No"
        for k, f in enumerate(families):
            main.Cells(25 + k, 2).Value2 = plan["family_price"].get(f)
        for k, r in enumerate(base):
            products.Cells(5 + k, 5).Value2 = plan["sku_price"].get(r["sku_code"])
        excel.Calculate()
        want = simulator.scenarios(base, elastic, plan)
        block = main.Range(main.Cells(top, 1), main.Cells(top + 19, 6)).Value2
        for j, case in enumerate(simulator.SCENARIOS):
            for k, key in enumerate(simulator.RESULTS):
                got = abs(block[k][2 + j]) if key not in ("gross_profit", "contribution") else block[k][2 + j]
                if not close(got, want[case]["total"][key]):
                    bad.append(f"plan {i}, {case}, {key}: Excel {got}, Python {want[case]['total'][key]}")
            for k, key in ((18, "volume_change"), (19, "break_even_volume")):
                if not close(block[k][2 + j], want[case][key] if want[case][key] is not None else "n/a"):
                    bad.append(f"plan {i}, {case}, {key}: Excel {block[k][2 + j]}, Python {want[case][key]}")
        grid = book.Worksheets("Price and cost")
        for row, column in ((6, 2), (9, 6), (12, 8)):  # every product moves by the same percentage here
            p, m = grid.Cells(5, column).Value2, grid.Cells(row, 1).Value2
            w = simulator.simulate(
                base,
                elastic,
                {**plan, "price": p, "family_price": {}, "sku_price": {}, "material": plan["material"] + m},
            )["total"]["contribution"] - sum(r["contribution"] for r in base)
            if not close(grid.Cells(row, column).Value2, w):
                bad.append(f"plan {i}, price {p}, cost {m}: Excel {grid.Cells(row, column).Value2}, Python {w}")
    sheet = book.Worksheets("Rebate program")
    for i in range(6):
        table = [
            t | {
                "min_yearly_sales": round(t["min_yearly_sales"] * rng.uniform(0.6, 1.4), -3),
                "rebate_rate": round(t["rebate_rate"] * rng.uniform(0.6, 1.4), 4),
            }
            for t in tiers
        ]
        bonus, hurdle, automatic = round(rng.uniform(0, 0.01), 4), round(rng.uniform(0, 0.1), 3), bool(i % 2)
        for k, t in enumerate(table):
            sheet.Cells(6 + k, 2).Value2, sheet.Cells(6 + k, 3).Value2 = t["min_yearly_sales"], t["rebate_rate"]
        sheet.Range("C11").Value2, sheet.Range("C12").Value2, sheet.Range("C13").Value2 = (
            bonus,
            hurdle,
            "Reached tier" if automatic else "Agreed tier",
        )
        excel.Calculate()
        want = simulator.rebate_program(partners, table, bonus, hurdle, automatic)
        got = [
            sheet.Cells(21, 3).Value2,
            *(sheet.Cells(17 + k, 2).Value2 for k in range(4)),
            *(sheet.Cells(17 + k, 3).Value2 for k in range(4)),
        ]
        for g, w in zip(
            got, [want["cost"], *(t["partners"] for t in want["tiers"]), *(t["cost"] for t in want["tiers"])]
        ):
            if not close(g, w):
                bad.append(f"rebate program {i}: Excel {g}, Python {w}")
    tables = 0
    for name in ("Pivot sales", "Pivot margin"):
        pivot = book.Worksheets(name).PivotTables(1)
        before = pivot.TableRange1.Value2
        pivot.RefreshTable()
        after = pivot.TableRange1.Value2
        tables += 1
        for a, b in zip(before, after):
            for x, y in zip(a, b):
                if isinstance(y, (int, float)) and not close(x, y):
                    bad.append(f"{name}: stored {x}, PivotTable {y}")
        if len(before) != len(after) or len(before[0]) != len(after[0]):
            bad.append(
                f"{name}: size {len(before)} x {len(before[0])} before and {len(after)} x {len(after[0])} after the"
                " refresh"
            )
    book._FlagAsMethod("Close")  # pywin32 sometimes takes it for a property
    book.Close(False)
    print(
        f"{path.name}: {tests} price plans x 3 cases, 6 rebate programs and {tables} PivotTables tested, {len(bad)}"
        " differences"
    )
    return bad


def launch_tracker(excel, path: Path) -> list[str]:
    plan, bad, rng, tests = launch.tasks(), [], random.Random(5), 12
    book = excel.Workbooks.Open(str(path.resolve()), UpdateLinks=0, ReadOnly=True)
    summary, work = book.Worksheets("Summary"), book.Worksheets("Tasks")
    serial = lambda d: (d - dt.date(1899, 12, 30)).days
    first = 7
    figure = {summary.Cells(r, 1).Value2: r for r in range(9, 20)}
    for i in range(tests):
        today = dt.date(2026, 11, 2) + dt.timedelta(days=rng.randrange(900))
        shift = {t["task_id"]: rng.randrange(-20, 60) for t in rng.sample(plan, 5)}
        done = rng.randrange(len(plan) + 1)
        rows = [
            t | {
                "due": max(t["due"] + dt.timedelta(days=shift.get(t["task_id"], 0)), t["start"]),
                "progress": 100 if k < done else rng.choice([0, 0, 0, 25, 60]),
            }
            for k, t in enumerate(plan)
        ]
        delays = {t["task_id"]: rng.randrange(1, 60) for t in rng.sample(plan, 6)} if i else {}
        summary.Range("B4").Value2 = serial(today)
        for k, t in enumerate(rows):
            work.Cells(first + k, 7).Value2, work.Cells(first + k, 10).Value2, work.Cells(first + k, 15).Value2 = (
                serial(t["due"]),
                t["progress"] / 100,
                delays.get(t["task_id"], 0),
            )
        excel.Calculate()
        block, new = work.Range(work.Cells(first, 1), work.Cells(first + len(rows) - 1, 18)).Value2, launch.schedule(
            rows, delays
        )
        for t, row in zip(rows, block):
            start, finish = new[t["task_id"]]
            space = launch.room(t, rows)
            pairs = {
                "status": (row[10], launch.state(t, rows, today)),
                "unfinished": (row[12], launch.open_before(t, rows)),
                "room": (row[13], "" if space is None else space),
                "new start": (row[15], serial(start)),
                "new finish": (row[16], serial(finish)),
                "moved": (row[17], (finish - t["due"]).days),
            }
            bad += [
                f"plan {i}, task {t['task_id']}, {k}: Excel {g}, Python {w}"
                for k, (g, w) in pairs.items()
                if not close(g, w)
            ]
        gate = min((t["due"] for t in rows if t["is_gate"] and t["progress"] < 100), default=None)
        want = {
            "Plan completed": launch.completed(rows),
            "Should be completed by now": launch.should_be(rows, today),
            "Late tasks": sum(launch.state(t, rows, today) == "Late" for t in rows),
            "Next gate": serial(gate) if gate else "",
            "Due in the next 60 days": sum(
                t["progress"] < 100 and today <= t["due"] <= today + 60 * launch.DAY for t in rows
            ),
            "First sales, with the delays entered": serial(new[25][1]),
        }
        bad += [
            f"plan {i}, {k}: Excel {summary.Cells(figure[k], 2).Value2}, Python {w}"
            for k, w in want.items()
            if not close(summary.Cells(figure[k], 2).Value2, w)
        ]
    book._FlagAsMethod("Close")  # pywin32 sometimes takes it for a property
    book.Close(False)
    print(f"{path.name}: {tests} plans with other dates, progress and delays tested, {len(bad)} differences")
    return bad


def main(folder: str, only: str | None = None) -> int:
    excel = win32com.client.DispatchEx("Excel.Application")
    bad: list[str] = []
    try:
        excel.Visible, excel.DisplayAlerts = False, False
        if only in (None, "launch"):
            bad += launch_tracker(excel, Path(folder) / "launch_tracker.xlsx")
        if only in (None, "financial"):
            bad += financial_model(excel, Path(folder) / "weatheriq_financial_model.xlsx")
        if only in (None, "pricing"):
            bad += pricing_model(excel, Path(folder) / "pricing_and_rebate_simulator.xlsx")
    finally:
        excel.Quit()
    print("\n".join(bad[:30]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*(sys.argv[1:] or ["deliverables"])))
