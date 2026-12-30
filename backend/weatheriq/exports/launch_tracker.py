"""Launch tracker of WeatherIQ EcoShield as a workbook: tasks, roadmap, gates, responsibilities, risks and budget.

The rules are the ones of `analytics/launch.py`. Status and delays recalculate in Excel when progress, dates or delays change.
"""

from __future__ import annotations

import datetime as dt

from xlsxwriter.utility import xl_col_to_name

from ..analytics import ecoshield as eco, launch
from .excel import INPUT_BLUE, LINK_GREEN, Book
from .style import (
    BAD,
    BAD_SOFT,
    BRAND,
    BRAND_SOFT,
    DISCLAIMER,
    GOOD,
    GOOD_SOFT,
    INK,
    INK2,
    LINE,
    MUTED,
    NAVY,
    NAVY2,
    ORANGE,
    SERIES,
    SOFT,
    TEAL,
    WARN,
    WARN_SOFT,
    WHITE,
)

EPOCH = dt.date(1899, 12, 30)
FIRST = 6  # first task row on the sheet Tasks, counted from 0
PHASES = ["Discover", "Validate", "Build", "Launch", "Scale"]
DATE = {"num_format": "mmm d, yyyy", "align": "left"}


def serial(d: dt.date) -> int:
    return (d - EPOCH).days


def build() -> bytes:
    plan, rows, today = launch.plan(), launch.tasks(), dt.date.today()
    case = eco.business_case()
    states = [launch.state(t, rows, today) for t in rows]
    by_id = {t["task_id"]: t for t in rows}
    n, a, z = len(rows), FIRST + 1, FIRST + len(rows)
    line = {"bottom": 1, "bottom_color": LINE}
    b = Book("WeatherIQ EcoShield launch tracker", "Tasks, roadmap, decision gates, responsibilities, risks and budget")
    summary = b.sheet(
        "Summary",
        "WeatherIQ EcoShield: launch tracker",
        "Hypothetical product, planning example. Enter progress on the sheet Tasks; this page follows.",
        [38, 15, 13, 13, 14, 14, 14, 14, 3, 13, 13, 13, 13],
        "#00A19B",
    )
    work = b.sheet(
        "Tasks",
        "Tasks",
        "Change the yellow cells. A task can wait for tasks that are listed above it. Delays are working days and move"
        " every task that depends on them.",
        [5, 11, 44, 25, 20, 14, 14, 22, 8, 10, 13, 9, 13, 13, 10, 14, 14, 10, 40],
        "#E0891B",
    )
    road = b.sheet("Roadmap", "Launch roadmap", "", [42, 25, 12, 13, 13, 9, 3], "#27559C")
    gates = b.sheet(
        "Gates",
        "Decision gates",
        "A gate is passed only when every criterion is met. Set the result in the yellow column.",
        [31, 14, 62, 38, 25, 13, 44],
        "#27559C",
    )
    raci = b.sheet(
        "Responsibilities",
        "Who does what",
        "R: does the work. A: decides, exactly one per deliverable. C: is asked before. I: is told after. A/R: both.",
        [34] + [16] * len(plan["departments"]) + [10],
        "#27559C",
    )
    risk = b.sheet(
        "Risks",
        "Risks and responses",
        "Level = likelihood x impact, both from 1 (low) to 5 (high). 12 and more is high, 8 to 11 is medium. Four empty"
        " rows are ready for new risks.",
        [5, 46, 11, 11, 11, 11, 11, 23, 76],
        "#CF4D5E",
    )
    money = b.sheet(
        "Budget",
        "Budget by gate",
        "Money is released only when its gate is passed. Enter spending in the yellow cells.",
        [44, 28, 14, 11, 15, 15, 15, 15, 10, 24],
        "#E0891B",
    )
    notes = b.sheet("Notes", "Rules and checks", "", [44, 104], "#B3BECB")
    define = lambda name, sheet, row, col: b.wb.define_name(name, f"='{sheet}'!${xl_col_to_name(col)}${row + 1}")

    def cell(ws, row: int, col: int, value: object, kind: str = "text", formula: str | None = None, **more) -> None:
        b.put(ws, row, col, value, b.f(kind, **line, **more), formula)

    T = lambda col: f"Tasks!${col}${a}:${col}${z}"
    own = lambda col: f"${col}${a}:${col}${z}"

    # tasks ----------------------------------------------------------------------------------------
    b.legend(work, 3, 2)
    heads = [
        "No.",
        "Phase",
        "Task",
        "Department",
        "Owner",
        "Start",
        "Due",
        "Waits for",
        "Gate",
        "Progress",
        "Status",
        "Days left",
        "Unfinished before it",
        "Days to next task",
        "Delay, days",
        "New start",
        "New finish",
        "Moved by",
        "Note",
    ]
    left = {0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 15, 16, 18}
    for j, h in enumerate(heads):
        work.write_string(FIRST - 1, j, h, b.head(j not in left, **({"indent": 1} if j in (10, 15, 18) else {})))
    work.set_row(FIRST - 1, 32)
    helpers = ["Length", "Should be", "Order"]
    for j, h in enumerate(helpers):
        work.write_string(FIRST - 1, 20 + j, h, b.f(font_color=INK2, italic=True, align="right"))
    linked = (
        lambda ids, who: f'ISNUMBER(SEARCH(","&{ids}&",",","&SUBSTITUTE({who}," ","")&","))'
    )  # is the number in the list "2, 3, 4"?
    new = launch.schedule(rows)
    for i, t in enumerate(rows):
        r, x = FIRST + i, FIRST + 1 + i
        gate = {"bold": True} if t["is_gate"] else {}
        cell(work, r, 0, t["task_id"], "text", align="left", font_color=INK2)
        cell(work, r, 1, t["phase"])
        cell(work, r, 2, t["task"], **gate)
        cell(work, r, 3, t["department"])
        b.put(work, r, 4, None, b.input())
        b.put(work, r, 5, t["start"], b.input("text", **DATE))
        b.put(work, r, 6, t["due"], b.input("text", **DATE))
        b.put(work, r, 7, ", ".join(map(str, t["after"])) or None, b.input("text", num_format="@"))
        cell(work, r, 8, "Gate" if t["is_gate"] else None, font_color=INPUT_BLUE)
        b.put(work, r, 9, t["progress"] / 100, b.input("text", num_format="0%", align="right"))
        cell(
            work,
            r,
            10,
            states[i],
            "text",
            f'=IF(J{x}>=1,"Done",IF(G{x}<Status_date,"Late",IF(J{x}>0,"In progress",IF(M{x}>0,"Waiting","Planned"))))',
            indent=1,
        )
        cell(
            work,
            r,
            11,
            "" if t["progress"] >= 100 else (t["due"] - today).days,
            "text",
            f'=IF(J{x}>=1,"",G{x}-Status_date)',
            num_format="0;-0;0",
            align="right",
        )
        cell(
            work, r, 12, launch.open_before(t, rows), "num", f"=SUMPRODUCT({linked(own('A'), f'H{x}')}*({own('J')}<1))"
        )
        space = launch.room(t, rows)
        cell(
            work,
            r,
            13,
            "" if space is None else space,
            "text",
            f'=IFERROR(_xlfn.AGGREGATE(15,6,{own("F")}/{linked(f"A{x}", own("H"))},1)-G{x},"")',
            num_format="0;-0;0",
            align="right",
        )
        b.put(work, r, 14, 0, b.input("num"))
        start, finish = new[t["task_id"]]
        begin = (
            f"=F{x}"
            if i == 0
            else (
                f"=MAX(F{x},IFERROR(WORKDAY(_xlfn.AGGREGATE(14,6,$Q${a}:$Q{x - 1}/{linked(f'$A${a}:$A{x - 1}', f'H{x}')},1),1),0))"
            )
        )
        cell(work, r, 15, start, "text", begin, **DATE, indent=1)
        cell(work, r, 16, finish, "text", f"=WORKDAY(P{x}-1,NETWORKDAYS(F{x},G{x})+O{x})", **DATE)
        cell(
            work, r, 17, (finish - t["due"]).days, "text", f"=Q{x}-G{x}", num_format='+0" d";-0" d";"-"', align="right"
        )
        b.put(work, r, 18, t["note"] or None, b.input("text", text_wrap=True))
        grey = {"font_color": INK2}
        b.put(work, r, 20, launch.length(t), b.f("num", **grey), f"=MAX(G{x}-F{x},1)")
        b.put(
            work,
            r,
            21,
            launch.expected(t, today),
            b.f("pct", **grey),
            f"=MEDIAN(0,1,(Status_date-F{x}+1)/(G{x}-F{x}+1))",
        )
        b.put(
            work,
            r,
            22,
            "" if t["progress"] >= 100 else serial(t["due"]) + t["task_id"] / 1000,
            b.f("num2", **grey),
            f'=IF(J{x}>=1,"",G{x}+A{x}/1000)',
        )
    b.status(work, f"K{a}:K{z}", f"$K{a}", ["Done"], ["Waiting"], ["Late"])
    work.conditional_format(
        f"K{a}:K{z}",
        {
            "type": "formula",
            "criteria": f'=$K{a}="In progress"',
            "format": b.wb.add_format({"font_color": BRAND, "bg_color": BRAND_SOFT}),
        },
    )
    work.conditional_format(
        f"R{a}:R{z}",
        {"type": "cell", "criteria": ">", "value": 0, "format": b.wb.add_format({"font_color": BAD, "bold": True})},
    )
    work.conditional_format(
        f"J{a}:J{z}",
        {
            "type": "data_bar",
            "bar_color": "#9AD5D1",
            "bar_solid": True,
            "min_type": "num",
            "min_value": 0,
            "max_type": "num",
            "max_value": 1,
        },
    )
    work.data_validation(
        FIRST,
        9,
        FIRST + n - 1,
        9,
        {
            "validate": "decimal",
            "criteria": "between",
            "minimum": 0,
            "maximum": 1,
            "error_title": "Out of range",
            "error_message": "Enter a percentage from 0% to 100%.",
        },
    )
    work.data_validation(
        FIRST,
        14,
        FIRST + n - 1,
        14,
        {
            "validate": "integer",
            "criteria": "between",
            "minimum": 0,
            "maximum": 500,
            "input_title": "Delay",
            "input_message": "Extra working days this task needs. 5 days are one week.",
            "error_title": "Out of range",
            "error_message": "Enter whole working days from 0 to 500.",
        },
    )
    work.data_validation(
        FIRST,
        5,
        FIRST + n - 1,
        6,
        {
            "validate": "date",
            "criteria": ">=",
            "value": dt.date(2026, 1, 1),
            "error_title": "Not a date",
            "error_message": "Enter a date from 2026 on.",
        },
    )
    work.set_column(19, 19, 3, b.f())
    work.set_column(20, 22, 10, b.f())
    work.autofilter(FIRST - 1, 0, FIRST + n - 1, 18)
    work.freeze_panes(FIRST, 3)
    work.print_area(0, 0, FIRST + n - 1, 18)

    # gates ----------------------------------------------------------------------------------------
    total = sum(len(g["criteria"]) for g in plan["gates"])
    g0 = 4 + len(plan["gates"]) + 3  # first criterion row, counted from 0
    g1 = g0 + total - 1
    span = lambda col: f"${col}${g0 + 1}:${col}${g1 + 1}"
    for j, h in enumerate(["Gate", "Planned date", "Decision", "Result so far", "Criteria", "Met"]):
        gates.write_string(3, j, h, b.head(j in (4, 5)))
    r = g0
    for i, g in enumerate(plan["gates"]):
        q, x, t = 4 + i, 5 + i, by_id[g["task"]]
        met, failed = (sum(c["result"] == k for c in g["criteria"]) for k in ("Met", "Not met"))
        cell(gates, q, 0, g["name"], bold=True)
        cell(
            gates,
            q,
            1,
            t["due"],
            "text",
            f"=INDEX({T('G')},MATCH({g['task']},{T('A')},0))",
            **DATE,
        )
        cell(gates, q, 2, g["decision"])
        size, lost = len(g["criteria"]), f'COUNTIFS({span("A")},A{x},{span("F")},"Not met")'
        verdict = (
            f"Do not pass: {failed} not met"
            if failed
            else "Ready to pass" if met == size else f"Open: {met} of {size} met"
        )
        cell(
            gates,
            q,
            3,
            verdict,
            "text",
            f'=IF({lost}>0,"Do not pass: "&{lost}&" not met",IF(F{x}=E{x},"Ready to pass","Open: "&F{x}&" of "&E{x}&"'
            ' met"))',
            bold=True,
        )
        cell(gates, q, 4, size, "num", f"=COUNTIF({span('A')},A{x})")
        cell(gates, q, 5, met, "num", f'=COUNTIFS({span("A")},A{x},{span("F")},"Met")')
        for c in g["criteria"]:
            for j, v in enumerate((g["name"], t["due"], c["text"], c["evidence"], c["owner"])):
                formula = (
                    f"=INDEX($B$5:$B${4 + len(plan['gates'])},MATCH(A{r + 1},$A$5:$A${4 + len(plan['gates'])},0))"
                    if j == 1
                    else None
                )
                b.put(gates, r, j, v, b.f("text", **(DATE if j == 1 else {"text_wrap": True}), **line), formula)
            b.put(gates, r, 5, c["result"], b.input("center"))
            b.put(gates, r, 6, None, b.input("text", text_wrap=True))
            r += 1
    for j, h in enumerate(["Gate", "Planned date", "Criterion", "Evidence", "Responsible", "Result", "Comment"]):
        gates.write_string(g0 - 1, j, h, b.head(**({"align": "center"} if j == 5 else {})))
    gates.data_validation(g0, 5, g1, 5, {"validate": "list", "source": ["Open", "Met", "Not met"]})
    b.status(gates, f"F{g0 + 1}:F{g1 + 1}", f"$F{g0 + 1}", ["Met"], [], ["Not met"])
    for words, ink, fill in (("Do not", BAD, BAD_SOFT), ("Ready", GOOD, GOOD_SOFT), ("Open", WARN, WARN_SOFT)):
        gates.conditional_format(
            f"D5:D{4 + len(plan['gates'])}",
            {
                "type": "formula",
                "criteria": f'=LEFT($D5,{len(words)})="{words}"',
                "format": b.wb.add_format({"font_color": ink, "bg_color": fill}),
            },
        )
    gates.autofilter(g0 - 1, 0, g1, 6)
    all_met = sum(c["result"] == "Met" for g in plan["gates"] for c in g["criteria"])

    # responsibilities -----------------------------------------------------------------------------
    people, m = plan["departments"], len(plan["raci"])
    last = xl_col_to_name(len(people))
    for j, h in enumerate(["Deliverable", *people, "Check"]):
        raci.write_string(3, j, h, b.head(j > 0, **({"align": "center"} if j else {})))
    raci.set_row(3, 32)
    letters = {}
    for i, d in enumerate(plan["raci"]):
        r, x = 4 + i, 5 + i
        cell(raci, r, 0, d["deliverable"], bold=True)
        raci.set_row(r, 22)
        for j, p in enumerate(people):
            role = (
                "A/R"
                if d["A"] == p and p in d["R"]
                else (
                    "A" if d["A"] == p else "R" if p in d["R"] else "C" if p in d["C"] else "I" if p in d["I"] else None
                )
            )
            letters[i, j] = role
            b.put(raci, r, 1 + j, role, b.f("center", font_color=INPUT_BLUE, border=1, border_color=LINE))
        cell(
            raci,
            r,
            1 + len(people),
            "OK",
            "center",
            f'=IF(AND(COUNTIF(B{x}:{last}{x},"*A*")=1,COUNTIF(B{x}:{last}{x},"*R*")>=1),"OK","Check")',
        )
    for k, (label, mark) in enumerate((("Decides", "A"), ("Does the work", "R"))):
        r = 4 + m + k
        raci.write_string(
            r,
            0,
            f"{label}, number of deliverables",
            b.f(bold=True, bg_color=SOFT, **({"top": 1, "top_color": NAVY} if k == 0 else {})),
        )
        for j in range(len(people)):
            c = xl_col_to_name(1 + j)
            b.put(
                raci,
                r,
                1 + j,
                sum(mark in (letters[i, j] or "") for i in range(m)),
                b.f(
                    "num", bold=True, bg_color=SOFT, align="center", **({"top": 1, "top_color": NAVY} if k == 0 else {})
                ),
                f'=COUNTIF({c}5:{c}{4 + m},"*{mark}*")',
            )
    area = f"B5:{last}{4 + m}"
    raci.data_validation(area, {"validate": "list", "source": ["R", "A", "A/R", "C", "I"]})
    for letter, ink, fill in (
        ("A/R", WHITE, NAVY2),
        ("A", WHITE, NAVY2),
        ("R", "#06201F", TEAL),
        ("C", BRAND, BRAND_SOFT),
        ("I", INK2, SOFT),
    ):
        raci.conditional_format(
            area,
            {
                "type": "cell",
                "criteria": "==",
                "value": f'"{letter}"',
                "format": b.wb.add_format({"font_color": ink, "bg_color": fill, "bold": True}),
            },
        )
    b.status(
        raci,
        f"{xl_col_to_name(1 + len(people))}5:{xl_col_to_name(1 + len(people))}{4 + m}",
        f"${xl_col_to_name(1 + len(people))}5",
        ["OK"],
        [],
        ["Check"],
    )
    b.note(
        raci,
        7 + m,
        0,
        "You can change the letters. The check column shows whether each deliverable has exactly one A and at least"
        " one R.",
    )

    # risks ----------------------------------------------------------------------------------------
    risks = sorted(
        ({**k, "no": i + 1} for i, k in enumerate(plan["risks"])),
        key=lambda k: (-k["likelihood"] * k["impact"], k["no"]),
    )
    rating = lambda v: "High" if v >= 12 else "Medium" if v >= 8 else "Low"
    for j, h in enumerate(
        ["No.", "Risk", "Likelihood", "Impact", "Level", "Rating", "Status", "Responsible", "Response"]
    ):
        risk.write_string(3, j, h, b.head(j in (2, 3, 4), **({"align": "center"} if 2 <= j <= 6 else {})))
    k1 = 4 + len(risks) + 4  # one after the last row, four of them empty
    for i in range(len(risks) + 4):
        r, x, k = 4 + i, 5 + i, risks[i] if i < len(risks) else None
        risk.set_row(r, 28 if k else 20)
        b.put(risk, r, 0, k["no"] if k else i + 1, b.f("text", align="left", font_color=INK2, **line))
        b.put(risk, r, 1, k["risk"] if k else None, b.input("text", text_wrap=True))
        b.put(risk, r, 2, k["likelihood"] if k else None, b.input("center"))
        b.put(risk, r, 3, k["impact"] if k else None, b.input("center"))
        level = k["likelihood"] * k["impact"] if k else ""
        cell(risk, r, 4, level, "center", f'=IF(OR(C{x}="",D{x}=""),"",C{x}*D{x})', bold=True)
        cell(
            risk,
            r,
            5,
            rating(level) if k else "",
            "center",
            f'=IF(E{x}="","",IF(E{x}>=12,"High",IF(E{x}>=8,"Medium","Low")))',
        )
        b.put(risk, r, 6, "Open" if k else None, b.input("center"))
        b.put(risk, r, 7, k["owner"] if k else None, b.input("text", text_wrap=True))
        b.put(risk, r, 8, k["response"] if k else None, b.input("text", text_wrap=True))
    risk.data_validation(
        4,
        2,
        k1 - 1,
        3,
        {
            "validate": "integer",
            "criteria": "between",
            "minimum": 1,
            "maximum": 5,
            "error_title": "Out of range",
            "error_message": "Enter a whole number from 1 to 5.",
        },
    )
    risk.data_validation(4, 6, k1 - 1, 6, {"validate": "list", "source": ["Open", "In work", "Closed"]})
    b.status(risk, f"F5:F{k1}", "$F5", [], ["Medium"], ["High"])
    b.section(risk, k1 + 1, 1, "Risk map")
    b.note(
        risk,
        k1 + 2,
        1,
        "Up: likelihood. Across: impact. The numbers are the risks in the list; closed risks are left out.",
    )
    top = k1 + 3
    for i, up in enumerate((5, 4, 3, 2, 1)):
        r = top + i
        risk.set_row(r, 30)
        b.put(risk, r, 1, up, b.f("text", align="right", bold=True, font_color=INK2))
        for j in range(5):
            score = up * (j + 1)
            tone = (
                {"font_color": BAD, "bg_color": BAD_SOFT}
                if score >= 12
                else (
                    {"font_color": WARN, "bg_color": WARN_SOFT}
                    if score >= 8
                    else {"font_color": INK2, "bg_color": SOFT}
                )
            )
            here = [str(k["no"]) for k in risks if k["likelihood"] == up and k["impact"] == j + 1]
            formula = (
                "=TRIM("
                + "&".join(
                    f'IF(AND($C{q}=$B{r + 1},$D{q}={xl_col_to_name(2 + j)}${top + 6},$G{q}<>"Closed"),$A{q}&" ","")'
                    for q in range(5, k1 + 1)
                )
                + ")"
            )
            b.put(
                risk, r, 2 + j, " ".join(here), b.f("center", bold=True, border=1, border_color=WHITE, **tone), formula
            )
    for j in range(5):
        b.put(risk, top + 5, 2 + j, j + 1, b.f("center", bold=True, font_color=INK2))

    # budget ---------------------------------------------------------------------------------------
    items = [(x["item"], x["gate"], x["amount"]) for x in launch.budget(case["inputs"])]
    for j, h in enumerate(
        ["Item", "Released at", "Planned date", "Released", "Budget", "Spent", "Open orders", "Left", "Used", "Check"]
    ):
        money.write_string(
            3, j, h, b.head(4 <= j <= 8, **({"align": "center"} if j == 3 else {"indent": 1} if j == 9 else {}))
        )
    for i, (label, g, amount) in enumerate(items):
        r, x, gate = 4 + i, 5 + i, plan["gates"][g]
        cell(money, r, 0, label)
        cell(money, r, 1, gate["name"])
        cell(
            money,
            r,
            2,
            by_id[gate["task"]]["due"],
            "text",
            f"=INDEX({T('G')},MATCH({gate['task']},{T('A')},0))",
            **{**DATE, "font_color": LINK_GREEN},
        )
        cell(
            money,
            r,
            3,
            "Yes" if by_id[gate["task"]]["progress"] >= 100 else "No",
            "center",
            f'=IF(INDEX({T("J")},MATCH({gate["task"]},{T("A")},0))>=1,"Yes","No")',
            font_color=LINK_GREEN,
        )
        cell(money, r, 4, amount, "usd", font_color=INPUT_BLUE)
        b.put(money, r, 5, 0, b.input("usd"))
        b.put(money, r, 6, 0, b.input("usd"))
        cell(money, r, 7, amount, "usd", f"=E{x}-F{x}-G{x}")
        cell(money, r, 8, 0.0, "pct", f"=IF(E{x}=0,0,(F{x}+G{x})/E{x})")
        cell(
            money,
            r,
            9,
            "OK",
            "text",
            f'=IF(AND(D{x}="No",F{x}+G{x}>0),"Spent before release",IF(H{x}<0,"Over budget","OK"))',
            indent=1,
        )
    end = 4 + len(items)
    bold = {"bold": True, "bg_color": SOFT, "top": 1, "top_color": NAVY}
    totals = (
        ("Investment before the first sale", 5, 8, sum(v for _, _, v in items[:4])),
        ("All money in this table", 5, end, sum(v for _, _, v in items)),
    )
    for k, (label, lo, hi, v) in enumerate(totals):
        r, x = end + k, end + k + 1
        for j in range(10):
            money.write_blank(r, j, None, b.f(**bold))
        money.write_string(r, 0, label, b.f(**bold))
        for j in (4, 5, 6, 7):
            c = xl_col_to_name(j)
            b.put(money, r, j, v if j in (4, 7) else 0, b.f("usd", **bold), f"=SUM({c}{lo}:{c}{hi})")
        b.put(money, r, 8, 0.0, b.f("pct", **bold), f"=IF(E{x}=0,0,(F{x}+G{x})/E{x})")
    b.status(money, f"J5:J{end}", "$J5", ["OK"], [], ["Spent before release", "Over budget"])
    b.status(money, f"D5:D{end}", "$D5", ["Yes"], ["No"], [])
    b.note(
        money,
        end + 2,
        0,
        "The investment equals the one in the financial model. Work before Gate 1 is paid from the running department"
        " budgets.",
    )
    c0 = end + 5
    b.section(money, c0 - 1, 0, "Launch campaign by tactic, 2027 to 2029")
    for j, h in enumerate(
        ["Tactic", "Measured by", "", "Share", "Budget", "Spent", "", "Left", "Used", "Result so far"]
    ):
        money.write_string(c0, j, h, b.head(j in (3, 4, 5, 7, 8), **({"indent": 1} if j == 9 else {})))
    market = sum(v for _, _, v in items[3:])
    for i, t in enumerate(plan["campaign"]):
        r, x = c0 + 1 + i, c0 + 2 + i
        cell(money, r, 0, t["tactic"])
        cell(money, r, 1, t["measure"])
        cell(money, r, 2, None)
        cell(money, r, 3, t["share"], "text", num_format="0%", align="right", font_color=INPUT_BLUE)
        cell(money, r, 4, t["share"] * market, "usd", f"=D{x}*SUM($E$8:$E$10)")
        b.put(money, r, 5, 0, b.input("usd"))
        cell(money, r, 6, None)
        cell(money, r, 7, t["share"] * market, "usd", f"=E{x}-F{x}")
        cell(money, r, 8, 0.0, "pct", f"=IF(E{x}=0,0,F{x}/E{x})")
        b.put(money, r, 9, None, b.input())
    e = c0 + 1 + len(plan["campaign"])
    for j in range(10):
        money.write_blank(e, j, None, b.f(**bold))
    money.write_string(e, 0, "Campaign", b.f(**bold))
    for j, kind, v in ((3, "text", 1.0), (4, "usd", market), (5, "usd", 0), (7, "usd", market)):
        c = xl_col_to_name(j)
        b.put(
            money,
            e,
            j,
            v,
            b.f(kind, **bold, **({"num_format": "0%", "align": "right"} if j == 3 else {})),
            f"=SUM({c}{c0 + 2}:{c}{e})",
        )

    # roadmap --------------------------------------------------------------------------------------
    road.write_string(1, 0, "Show", b.f(bold=True))
    road.write_string(1, 1, "Plan", b.input(bold=True))
    road.write_string(1, 2, "Plan, or With delays from the sheet Tasks", b.f(font_color=INK2))
    road.data_validation(1, 1, 1, 1, {"validate": "list", "source": ["Plan", "With delays"]})
    define("Roadmap_view", "Roadmap", 1, 1)
    slots, d = [], dt.date(2026, 10, 1)
    while d <= dt.date(2029, 3, 31):
        half = d.replace(day=16)
        month_end = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - launch.DAY
        slots += [(d, half - launch.DAY), (half, month_end)]
        d = month_end + launch.DAY
    s0, top = 7, 6  # first timeline column, header row
    for j, h in enumerate(["Task", "Department", "Status", "Start", "Due", "Done"]):
        road.write_string(top - 1, j, h, b.head(j == 5))
    road.write_string(top - 1, 6, "", b.head())
    small = {"font_size": 7, "font_color": WHITE, "bg_color": NAVY, "align": "center", "bold": False}
    road.set_column(s0, s0 + len(slots) - 1, 1.7, b.f())
    for k in range(0, len(slots), 2):
        road.merge_range(top - 1, s0 + k, top - 1, s0 + k + 1, slots[k][0].strftime("%b"), b.f(**small))
    years = sorted({s[0].year for s in slots})
    for y in years:
        cols = [s0 + k for k, s in enumerate(slots) if s[0].year == y]
        road.merge_range(
            top - 2,
            cols[0],
            top - 2,
            cols[-1],
            str(y),
            b.f(bold=True, align="center", font_color=NAVY, bg_color=SOFT, border=1, border_color=WHITE),
        )
    for k, (lo, hi) in enumerate(slots):  # hidden rows with the dates of each half month
        b.put(road, 2, s0 + k, lo, b.f("text", num_format="d"))
        b.put(road, 3, s0 + k, hi, b.f("text", num_format="d"))
    road.set_row(2, None, None, {"hidden": True})
    road.set_row(3, None, None, {"hidden": True})
    for i, t in enumerate(rows):
        r, x, w = top + i, top + 1 + i, FIRST + 1 + i
        gate = {"bold": True} if t["is_gate"] else {}
        cell(road, r, 0, t["task"], "text", f"=Tasks!C{w}", **gate)
        cell(road, r, 1, t["department"], "text", f"=Tasks!D{w}", font_color=INK2)
        cell(road, r, 2, states[i], "text", f"=Tasks!K{w}")
        cell(road, r, 3, t["start"], "text", f'=IF(Roadmap_view="Plan",Tasks!F{w},Tasks!P{w})', **DATE)
        cell(road, r, 4, t["due"], "text", f'=IF(Roadmap_view="Plan",Tasks!G{w},Tasks!Q{w})', **DATE)
        cell(road, r, 5, t["progress"] / 100, "text", f"=Tasks!J{w}", num_format="0%", align="right")
        b.put(
            road,
            r,
            6,
            1 if t["is_gate"] else 0,
            b.f("text", font_color=WHITE, font_size=6),
            f'=IF(Tasks!I{w}="Gate",1,0)',
        )
        for k in range(len(slots)):
            road.write_blank(r, s0 + k, None, b.f(**line))
    c, end_row = xl_col_to_name(s0), top + n
    bars = f"{c}{top + 1}:{xl_col_to_name(s0 + len(slots) - 1)}{end_row}"
    x = top + 1
    fill = lambda color: b.wb.add_format({"bg_color": color})
    rules = [  # first match wins, except for the border of today
        (f"=AND({c}$3<=Status_date,{c}$4>=Status_date)", b.wb.add_format({"left": 4, "left_color": INK}), False),
        (f"=AND($G{x}=1,{c}$3<=$E{x},{c}$4>=$E{x})", fill(ORANGE), True),
        (f"=AND($G{x}=0,$F{x}>0,{c}$4>=$D{x},{c}$3<=$D{x}+($E{x}-$D{x}+1)*$F{x}-1)", fill(TEAL), True),
        (f'=AND($G{x}=0,$C{x}="Late",{c}$4>=$D{x},{c}$3<=$E{x})', fill("#E9A9B0"), True),
        (f"=AND($G{x}=0,{c}$4>=$D{x},{c}$3<=$E{x})", fill(MUTED), True),
    ]
    for criteria, fmt, stop in rules:
        road.conditional_format(bars, {"type": "formula", "criteria": criteria, "format": fmt, "stop_if_true": stop})
    b.status(road, f"C{x}:C{end_row}", f"$C{x}", ["Done"], ["Waiting"], ["Late"])
    road.conditional_format(
        f"C{x}:C{end_row}",
        {
            "type": "formula",
            "criteria": f'=$C{x}="In progress"',
            "format": b.wb.add_format({"font_color": BRAND, "bg_color": BRAND_SOFT}),
        },
    )
    for k, (color, text) in enumerate((
        (TEAL, "Finished part"),
        (MUTED, "Remaining part"),
        ("#E9A9B0", "Remaining part of a late task"),
        (ORANGE, "Decision gate"),
    )):
        at = s0 + k * 13
        road.merge_range(end_row + 1, at, end_row + 1, at + 1, "", b.f(bg_color=color))
        road.write_string(end_row + 1, at + 2, text, b.f(font_size=9, font_color=INK2, indent=1))
    road.write_string(
        end_row + 1, 0, "One column is half a month. The dashed line is the status date.", b.f(font_color=INK2)
    )
    road.freeze_panes(top, 1)
    road.fit_to_pages(1, 1)

    # summary --------------------------------------------------------------------------------------
    summary.write_string(3, 0, "Status date", b.f(bold=True))
    b.put(summary, 3, 1, None, b.input("text", **DATE))
    b.note(summary, 3, 2, "Leave empty for today")
    summary.write_string(4, 0, "Date used on all sheets", b.f(bold=True))
    b.put(summary, 4, 1, today, b.f("text", **DATE, bold=True), "=IF(ISNUMBER(B4),B4,TODAY())")
    define("Status_date", "Summary", 4, 1)
    summary.data_validation(
        3,
        1,
        3,
        1,
        {
            "validate": "date",
            "criteria": ">=",
            "value": dt.date(2026, 1, 1),
            "ignore_blank": True,
            "error_title": "Not a date",
            "error_message": "Enter a date, or leave the cell empty for today.",
        },
    )
    done = [t for t in rows if t["progress"] >= 100]
    late = [t for t, s in zip(rows, states) if s == "Late"]
    soon = sorted(
        (t for t in rows if t["progress"] < 100 and today <= t["due"] <= today + 60 * launch.DAY),
        key=lambda t: (t["due"], t["task_id"]),
    )
    gate = next((t for t in sorted(rows, key=lambda t: t["due"]) if t["is_gate"] and t["progress"] < 100), None)
    first_sales = next(t for t in rows if t["task"] == "First sales")
    high = sum(k["likelihood"] * k["impact"] >= 12 for k in risks)
    b.section(summary, 6, 0, "Where we stand")
    for j, h in enumerate(["Key figure", "Value", "Explanation"]):
        summary.write_string(7, j, h, b.head(j == 1, **({"indent": 1} if j == 2 else {})))
    for j in range(3, 8):
        summary.write_blank(7, j, None, b.head())
    facts = [
        (
            "Plan completed",
            "pct",
            launch.completed(rows),
            f"=SUMPRODUCT({T('J')},{T('U')})/SUM({T('U')})",
            f"{len(done)} of {n} tasks are done. Long tasks count more.",
            f'=COUNTIF({T("K")},"Done")&" of "&COUNT({T("A")})&" tasks are done. Long tasks count more."',
        ),
        (
            "Should be completed by now",
            "pct",
            launch.should_be(rows, today),
            f"=SUMPRODUCT({T('V')},{T('U')})/SUM({T('U')})",
            "If every task ran evenly from start to due date.",
            None,
        ),
        (
            "Late tasks",
            "num",
            len(late),
            f'=COUNTIF({T("K")},"Late")',
            late[0]["task"] if late else "Everything is on time.",
            f'=IF(B11=0,"Everything is on time.",INDEX({T("C")},MATCH("Late",{T("K")},0)))',
        ),
        (
            "Due in the next 60 days",
            "num",
            len(soon),
            f'=COUNTIFS({T("G")},">="&Status_date,{T("G")},"<="&Status_date+60,{T("J")},"<1")',
            f"First: {soon[0]['task']}" if soon else "Nothing is due.",
            (
                '=IF(B12=0,"Nothing is due.","First:'
                f' "&INDEX({T("C")},MATCH(_xlfn.AGGREGATE(15,6,{T("W")}/({T("G")}>=Status_date),1),{T("W")},0)))'
            ),
        ),
        (
            "Next gate",
            "date",
            gate["due"] if gate else "",
            f'=IFERROR(_xlfn.AGGREGATE(15,6,{T("G")}/(({T("I")}="Gate")*({T("J")}<1)),1),"")',
            gate["task"] if gate else "All gates are passed.",
            (
                '=IF(B13="","All gates are'
                f' passed.",INDEX({T("C")},MATCH(1,INDEX(({T("I")}="Gate")*({T("J")}<1)*({T("G")}=B13),0),0)))'
            ),
        ),
        (
            "Days to the next gate",
            "num",
            (gate["due"] - today).days if gate else 0,
            '=IF(B13="",0,B13-Status_date)',
            "Calendar days.",
            None,
        ),
        (
            "First sales, planned",
            "date",
            first_sales["due"],
            f'=INDEX({T("G")},MATCH("First sales",{T("C")},0))',
            "Date in the plan.",
            None,
        ),
        (
            "First sales, with the delays entered",
            "date",
            new[first_sales["task_id"]][1],
            f'=INDEX({T("Q")},MATCH("First sales",{T("C")},0))',
            "No change of the launch date.",
            (
                f'=IF(B16=B15,IF(SUM({T("O")})=0,"No change of the launch date.","The delays entered do not move the'
                ' launch date."),(B16-B15)&" days later than planned.")'
            ),
        ),
        (
            "Gate criteria met",
            "num",
            all_met,
            f"=COUNTIF(Gates!{span('F')},\"Met\")",
            f"of {total} criteria on the sheet Gates.",
            f'="of "&COUNTA(Gates!{span("A")})&" criteria on the sheet Gates."',
        ),
        (
            "High risks",
            "num",
            high,
            f'=COUNTIFS(Risks!$E$5:$E${k1},">=12",Risks!$G$5:$G${k1},"<>Closed")',
            "Level 12 or more, not closed.",
            None,
        ),
        (
            "Money spent or ordered",
            "usd",
            0,
            f"=Budget!F{end + 2}+Budget!G{end + 2}",
            f"of ${sum(v for _, _, v in items):,.0f} on the sheet Budget.",
            f'="of "&TEXT(Budget!E{end + 2},"$#,##0")&" on the sheet Budget."',
        ),
    ]
    for i, (label, kind, v, formula, text, live) in enumerate(facts):
        r = 8 + i
        cell(summary, r, 0, label)
        b.put(
            summary,
            r,
            1,
            v,
            b.f(
                "text" if kind == "date" else kind,
                **({**DATE, "align": "right"} if kind == "date" else {}),
                bold=True,
                **line,
            ),
            formula,
        )
        b.put(summary, r, 2, text, b.f(indent=1, font_color=INK2, **line), live)
        for j in range(3, 8):
            summary.write_blank(r, j, None, b.f(**line))
    summary.conditional_format(
        "B11", {"type": "cell", "criteria": ">", "value": 0, "format": b.wb.add_format({"font_color": BAD})}
    )
    summary.conditional_format(
        "B16", {"type": "formula", "criteria": "=$B$16>$B$15", "format": b.wb.add_format({"font_color": BAD})}
    )

    p0 = 8 + len(facts) + 2
    b.section(summary, p0 - 1, 0, "Phases")
    for j, h in enumerate(["Phase", "Tasks", "Done", "Late", "Completed", "Should be", "Start", "Due"]):
        summary.write_string(p0, j, h, b.head(1 <= j <= 5, **({"indent": 1} if j == 6 else {})))
    for i, name in enumerate(PHASES):
        r, x, mine = p0 + 1 + i, p0 + 2 + i, [t for t in rows if t["phase"] == name]
        here = f"({T('B')}=$A{x})"
        cell(summary, r, 0, name)
        cell(summary, r, 1, len(mine), "num", f"=COUNTIF({T('B')},$A{x})")
        cell(
            summary, r, 2, sum(t["progress"] >= 100 for t in mine), "num", f'=COUNTIFS({T("B")},$A{x},{T("K")},"Done")'
        )
        cell(
            summary,
            r,
            3,
            sum(launch.state(t, rows, today) == "Late" for t in mine),
            "num",
            f'=COUNTIFS({T("B")},$A{x},{T("K")},"Late")',
        )
        cell(
            summary,
            r,
            4,
            launch.completed(mine),
            "pct",
            f"=SUMPRODUCT({here}*{T('J')}*{T('U')})/SUMIFS({T('U')},{T('B')},$A{x})",
        )
        cell(
            summary,
            r,
            5,
            launch.should_be(mine, today),
            "pct",
            f"=SUMPRODUCT({here}*{T('V')}*{T('U')})/SUMIFS({T('U')},{T('B')},$A{x})",
        )
        cell(
            summary,
            r,
            6,
            min(t["start"] for t in mine),
            "text",
            f"=_xlfn.AGGREGATE(15,6,{T('F')}/{here},1)",
            **DATE,
            indent=1,
        )
        cell(summary, r, 7, max(t["due"] for t in mine), "text", f"=_xlfn.AGGREGATE(14,6,{T('G')}/{here},1)", **DATE)
    q0 = p0 + len(PHASES) + 3
    b.section(summary, q0 - 1, 0, "Departments")
    for j, h in enumerate(["Department", "Tasks", "Done", "Late", "In progress", "Not started", "Next due", ""]):
        summary.write_string(q0, j, h, b.head(1 <= j <= 5, **({"indent": 1} if j == 6 else {})))
    for i, name in enumerate(people):
        r, x, mine = q0 + 1 + i, q0 + 2 + i, [t for t in rows if t["department"] == name]
        count = lambda s, mine=mine: sum(launch.state(t, rows, today) == s for t in mine)
        open_ = [t["due"] for t in mine if t["progress"] < 100]
        cell(summary, r, 0, name)
        cell(summary, r, 1, len(mine), "num", f"=COUNTIF({T('D')},$A{x})")
        for j, s in ((2, "Done"), (3, "Late"), (4, "In progress")):
            cell(summary, r, j, count(s), "num", f'=COUNTIFS({T("D")},$A{x},{T("K")},"{s}")')
        cell(summary, r, 5, count("Waiting") + count("Planned"), "num", f"=B{x}-C{x}-D{x}-E{x}")
        cell(
            summary,
            r,
            6,
            min(open_) if open_ else "all done",
            "text",
            f'=IFERROR(_xlfn.AGGREGATE(15,6,{T("G")}/(({T("D")}=$A{x})*({T("J")}<1)),1),"all done")',
            **DATE,
            indent=1,
        )
        cell(summary, r, 7, None)
    for lo, hi in ((p0 + 2, p0 + 1 + len(PHASES)), (q0 + 2, q0 + 1 + len(people))):
        summary.conditional_format(
            f"D{lo}:D{hi}",
            {
                "type": "cell",
                "criteria": ">",
                "value": 0,
                "format": b.wb.add_format({"font_color": BAD, "bg_color": BAD_SOFT}),
            },
        )
    s0_ = q0 + len(people) + 3
    b.section(summary, s0_ - 1, 0, "Next eight tasks")
    for j, h in enumerate(["Task", "Due", "Days left", "Done", "Status", "Department", "", ""]):
        summary.write_string(s0_, j, h, b.head(j in (2, 3), **({"indent": 1} if j == 4 else {})))
    queue = sorted((t for t in rows if t["progress"] < 100), key=lambda t: (t["due"], t["task_id"]))
    for i in range(8):
        r, t = s0_ + 1 + i, queue[i] if i < len(queue) else None
        pick = lambda col, i=i: f'=IFERROR(INDEX({T(col)},MATCH(SMALL({T("W")},{i + 1}),{T("W")},0)),"")'
        cell(summary, r, 0, t["task"] if t else "", "text", pick("C"))
        cell(summary, r, 1, t["due"] if t else "", "text", pick("G"), **DATE)
        cell(summary, r, 2, (t["due"] - today).days if t else "", "text", pick("L"), num_format="0;-0;0", align="right")
        cell(summary, r, 3, t["progress"] / 100 if t else "", "text", pick("J"), num_format="0%", align="right")
        cell(summary, r, 4, launch.state(t, rows, today) if t else "", "text", pick("K"), indent=1)
        cell(summary, r, 5, t["department"] if t else "", "text", pick("D"))
        for j in (6, 7):
            cell(summary, r, j, None)
    b.status(summary, f"E{s0_ + 2}:E{s0_ + 9}", f"$E{s0_ + 2}", ["Done"], ["Waiting"], ["Late"])
    c = b.chart(
        "bar",
        "Completed and planned share by phase",
        fmt="0%",
        size=(560, 300),
        reverse=True,
        low=0,
        high=1.1,
        value_axis=False,
    )
    b.series(
        c,
        "Summary",
        "Completed",
        (p0 + 1, p0 + len(PHASES)),
        0,
        4,
        TEAL,
        gap=60,
        overlap=-5,
        labels={"num_format": "0%"},
    )
    b.series(
        c,
        "Summary",
        "Should be completed by now",
        (p0 + 1, p0 + len(PHASES)),
        0,
        5,
        MUTED,
        gap=60,
        overlap=-5,
        labels={"num_format": "0%"},
    )
    summary.insert_chart(
        "J4", c, {"object_position": 2, "description": "Completed and planned share of the work by phase"}
    )
    c = b.chart(
        "bar", "Tasks by department", subtype="stacked", fmt="0", size=(560, 420), reverse=True, low=0, value_axis=False
    )
    for name, col, color, ink in (
        ("Done", 2, SERIES[0], INK),
        ("Late", 3, SERIES[4], WHITE),
        ("In progress", 4, SERIES[1], WHITE),
        ("Not started", 5, MUTED, INK),
    ):
        b.series(
            c,
            "Summary",
            name,
            (q0 + 1, q0 + len(people)),
            0,
            col,
            color,
            gap=50,
            overlap=100,
            labels={"num_format": "0;;;", "position": "center", "font": {"name": "Arial", "size": 9, "color": ink}},
        )
    summary.insert_chart(
        f"J{p0 + 1}", c, {"object_position": 2, "description": "Number of tasks by department and status"}
    )

    # notes ----------------------------------------------------------------------------------------
    checks = [
        ("Every task waits only for tasks above it", f'=IF(SUMPRODUCT(--({T("P")}<{T("F")}))=0,"OK","Check")'),
        (
            "Every deliverable has one decision maker",
            f'=IF(COUNTIF(Responsibilities!{xl_col_to_name(1 + len(people))}5:{xl_col_to_name(1 + len(people))}{4 + m},"OK")={m},"OK","Check")',
        ),
        ("The shares of the campaign add up to 100%", f'=IF(ABS(Budget!D{e + 1}-1)<0.0001,"OK","Check")'),
        ("Money is spent only after its gate", f'=IF(COUNTIF(Budget!J5:J{end},"OK")={len(items)},"OK","Check")'),
    ]
    b.section(notes, 2, 0, "Checks")
    for i, (label, formula) in enumerate(checks):
        notes.write_string(3 + i, 0, label, b.f(**line))
        b.put(notes, 3 + i, 1, "OK", b.f(bold=True, **line), formula)
    b.status(notes, "B4:B7", "$B4", ["OK"], [], ["Check"])
    b.section(notes, 8, 0, "Rules")
    for i, (label, text) in enumerate((
        ("Done", "Progress is 100%. A gate is done when it is passed."),
        ("Late", "The due date is before the status date and the task is not done."),
        ("In progress", "Work has started and the due date is not over."),
        ("Waiting", "Not started, and at least one task it waits for is not done."),
        ("Planned", "Not started, but free to start."),
        (
            "Days to next task",
            "Calendar days from the due date to the start of the first task that waits for it. Weekends are included.",
        ),
        (
            "New start and new finish",
            (
                "A task starts on its planned date, or on the first working day after the last task it waits for. Its"
                " length in working days stays, plus the delay. Holidays are not included."
            ),
        ),
        ("Completed and should be completed", "Both are weighted by the length of the tasks in calendar days."),
        (
            "Same plan in the web application",
            (
                "The page Product Commercialization shows the same tasks. This file holds the progress of the day it"
                " was created and does not write back."
            ),
        ),
        (
            "Status of the example",
            (
                "EcoShield is a hypothetical product. The dates, budgets and criteria are a planning example, not a"
                " DuPont project."
            ),
        ),
        ("Trademarks", DISCLAIMER),
    )):
        r = 9 + i
        notes.write_string(r, 0, label, b.f(bold=True, valign="top", **line))
        notes.write_string(r, 1, text, b.f("wrap", **line))
        notes.set_row(r, 28 if len(text) > 105 else 16)
    summary.activate()
    return b.save()
