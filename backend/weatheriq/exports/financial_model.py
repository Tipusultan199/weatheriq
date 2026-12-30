"""Five-year financial model of WeatherIQ EcoShield as a workbook with live formulas.

The formulas repeat `analytics/ecoshield.py`. Python stores its own result next to every formula, and
`tools/check_workbooks.py` lets Excel recalculate the file and compares both.
"""

from __future__ import annotations

import re

from xlsxwriter.utility import xl_col_to_name

from ..analytics import ecoshield as eco
from ..text import number, pct, usd
from .excel import INPUT_BLUE, LINK_GREEN, Book, Col
from .style import BAD, BAD_SOFT, DISCLAIMER, GOOD, GOOD_SOFT, INK2, LINE, NAVY, RED, SERIES, SOFT, TEAL

NAMES = {  # assumption: Excel name of its live value
    "market_growth": "Market_growth",
    "volume_factor": "Volume_factor",
    "price_premium": "Price_premium",
    "unit_cost_premium": "Cost_premium",
    "cannibalization": "Cannibalization",
    "capex": "Capex",
    "marketing_factor": "Marketing_factor",
    "discount_rate": "Discount_rate",
}
KIND = {"%": "pct", "x": "x", "$": "usd"}
FIXED = [  # key, Excel name, label, format, unit, basis
    (
        "wall_area_single_family",
        "Wall_single",
        "Wall area of a single-family home",
        "num",
        "sq ft",
        "Assumption: two stories, about 2,300 sq ft of floor",
    ),
    ("wall_area_2to4", "Wall_small", "Wall area per home, 2 to 4 units", "num", "sq ft", "Assumption"),
    (
        "wall_area_5plus",
        "Wall_large",
        "Wall area per home, 5 or more units",
        "num",
        "sq ft",
        "Assumption: shared walls and floors",
    ),
    ("waste", "Waste", "Overlap and waste", "num2", "factor", "Assumption: 10% on top of the wall area"),
    ("roll_sqft", "Roll_area", "Roll size", "num", "sq ft", "9 ft x 150 ft, the same as the reference product"),
    ("development_cost", "Development", "Development and certification", "usd", "$", "Assumption"),
    ("team_cost", "Team_cost", "Product team per year", "usd", "$", "Assumption"),
    (
        "working_capital_share",
        "Working_capital",
        "Working capital, share of net sales",
        "pct",
        "%",
        "Assumption: stock plus receivables less payables",
    ),
    (
        "tax_rate",
        "Tax_rate",
        "Tax rate",
        "pct",
        "%",
        "Assumption: federal and state. A loss lowers the tax of the company",
    ),
    ("depreciation_years", "Depreciation_years", "Depreciation", "num", "years", "Assumption: straight line"),
    ("price_growth", "Price_growth", "Price growth per year", "pct", "%", "Assumption"),
    ("cost_growth", "Cost_growth", "Cost growth per year", "pct", "%", "Assumption"),
    ("learning_rate", "Learning_rate", "Cost reduction through experience, per year", "pct", "%", "Assumption"),
]
FACTS = [
    (
        "units_1",
        "Permits_single",
        "Permits: single-family homes",
        "num",
        "homes",
        "US Census Bureau, last 12 months (real data)",
    ),
    (
        "units_2to4",
        "Permits_small",
        "Permits: homes in buildings with 2 to 4 units",
        "num",
        "homes",
        "US Census Bureau, last 12 months (real data)",
    ),
    (
        "units_5plus",
        "Permits_large",
        "Permits: homes in buildings with 5 or more units",
        "num",
        "homes",
        "US Census Bureau, last 12 months (real data)",
    ),
    (
        "list_price",
        "Ref_list_price",
        "List price of the reference roll",
        "usd2",
        "$ per roll",
        "HomeWrap 9 ft x 150 ft, synthetic price list",
    ),
    (
        "realization",
        "Ref_realization",
        "Net price as a share of list price",
        "pct",
        "%",
        "Same roll, last 12 months, synthetic",
    ),
    (
        "unit_cost",
        "Ref_unit_cost",
        "Unit cost of the reference roll",
        "usd2",
        "$ per roll",
        "Same roll, synthetic cost list",
    ),
    (
        "selling_rate",
        "Selling_rate",
        "Freight and commission, share of net sales",
        "pct",
        "%",
        "Same roll, last 12 months, synthetic",
    ),
    (
        "unit_contribution",
        "Ref_contribution",
        "Contribution of the reference roll",
        "usd2",
        "$ per roll",
        "Same roll, last 12 months, synthetic",
    ),
]
CHOICES = ["Expected case", "Worst case", "Best case", "My values"]


def build() -> bytes:
    facts, cfg = eco.base_facts(), eco.inputs()
    case = eco.business_case()
    base, assume, fixed = case["base"], cfg["assumptions"], cfg["fixed"]
    names = list(assume)
    years = [str(y["year"]) for y in base["years"]]
    n = len(years)
    b = Book("WeatherIQ EcoShield financial model", "Five-year business case with scenarios and sensitivity")
    summary = b.sheet(
        "Summary",
        "WeatherIQ EcoShield: five-year financial model",
        "Hypothetical product. Prices, costs and volumes are planning assumptions; the permit counts are real data of"
        " the US Census Bureau.",
        [40, 17, 15, 15, 15, 15, 3, 14, 14, 14, 14],
        "#00A19B",
    )
    ins = b.sheet(
        "Inputs",
        "Inputs",
        "Choose the scenario on the sheet Summary. The model uses the column Live value.",
        [44, 14, 12, 14, 14, 14, 14, 14, 14, 74],
        "#E0891B",
    )
    model = b.sheet(
        "Model",
        "Five-year plan",
        "All figures come from the sheet Inputs. $ unless noted. Costs are negative.",
        [58] + [14] * 6,
        "#27559C",
    )
    model.fit_to_pages(1, 1)
    sens = b.sheet(
        "Sensitivity",
        "What the value depends on",
        "Net present value when one input moves and all others keep their live value.",
        [44, 15, 15, 15, 15, 15, 15, 15, 15],
        "#27559C",
    )
    cases = b.sheet(
        "Cases",
        "Cases behind the sensitivity and the scenarios",
        "One row is one complete calculation of the model. The first row must equal the sheet Model.",
        None,
        "#B3BECB",
    )
    notes = b.sheet("Notes", "Method and checks", "", [44, 100], "#B3BECB")
    define = lambda name, sheet, row, col: b.wb.define_name(name, f"='{sheet}'!${xl_col_to_name(col)}${row + 1}")

    # inputs ---------------------------------------------------------------------------------------
    b.legend(ins, 2, 0)
    top = 4
    heads = ["Assumption", "Live value", "Unit", *CHOICES, "Unfavorable", "Favorable", "Basis"]
    for j, h in enumerate(heads):
        ins.write_string(top, j, h, b.head(0 < j < 9 and j != 2, **({"indent": 1} if j in (2, 9) else {})))
    unit = {"%": "%", "x": "of plan", "$": "$"}
    for i, k in enumerate(names):
        a, r = assume[k], top + 1 + i
        kind, line = KIND[a["unit"]], {"bottom": 1, "bottom_color": LINE}
        ins.write_string(r, 0, a["label"], b.f(**line))
        b.put(
            ins,
            r,
            1,
            a["value"],
            b.f(kind, bold=True, **line),
            f"=INDEX(D{r + 1}:G{r + 1},MATCH(Scenario,$D${top + 1}:$G${top + 1},0))",
        )
        ins.write_string(r, 2, unit[a["unit"]], b.f(indent=1, font_color=INK2, **line))
        for j, name in enumerate(CHOICES):
            v = cfg["scenarios"].get(name, {}).get(k, a["value"])
            b.put(ins, r, 3 + j, v, b.input(kind) if name == "My values" else b.f(kind, font_color=INPUT_BLUE, **line))
        b.put(ins, r, 7, a["low"], b.f(kind, font_color=INPUT_BLUE, **line))
        b.put(ins, r, 8, a["high"], b.f(kind, font_color=INPUT_BLUE, **line))
        ins.write_string(r, 9, a["basis"], b.f(indent=1, font_color=INK2, **line))
        define(NAMES[k], "Inputs", r, 1)
    first_input = top + 1
    r = top + len(names) + 2
    b.note(ins, r, 0, "Unfavorable and favorable values are used on the sheet Sensitivity.")
    r += 2
    b.section(ins, r, 0, "Values per year")
    r += 1
    ins.write_string(r, 0, "Year", b.head())
    for t, y in enumerate(years):
        ins.write_string(r, 1 + t, y, b.head(True))
    by_year = {
        "green": ("Share of new homes that specify a green wrap", [None, *fixed["green_spec_share"]], "pct"),
        "capture": ("Share of that demand we win", [None, *fixed["capture"]], "pct"),
        "marketing": ("Launch marketing", fixed["marketing"], "usd"),
    }
    year_row = {}
    for k, (label, values, kind) in by_year.items():
        r += 1
        year_row[k] = r
        ins.write_string(r, 0, label, b.f(bottom=1, bottom_color=LINE))
        for t, v in enumerate(values):
            b.put(ins, r, 1 + t, 0 if v is None else v, b.f(kind, font_color=INPUT_BLUE, bottom=1, bottom_color=LINE))
        ins.write_string(r, 7, "Assumption: planned ramp-up", b.f(indent=1, font_color=INK2))
    for title, table, source in (("Fixed inputs", FIXED, fixed), ("Starting point from the data", FACTS, facts)):
        r += 2
        b.section(ins, r, 0, title)
        for key, name, label, kind, u, basis in table:
            r += 1
            line = {"bottom": 1, "bottom_color": LINE}
            ins.write_string(r, 0, label, b.f(**line))
            b.put(ins, r, 1, source[key], b.f(kind, font_color=INPUT_BLUE, **line))
            ins.write_string(r, 2, u, b.f(indent=1, font_color=INK2, **line))
            for j in range(4, 10):
                ins.write_blank(r, j, None, b.f(**line))
            ins.write_string(r, 3, basis, b.f(indent=1, font_color=INK2, **line))
            define(name, "Inputs", r, 1)
    ins.freeze_panes(top + 1, 1)

    # model ----------------------------------------------------------------------------------------
    y, a = base["years"], base["assumptions"]
    area = [
        0.0 if t == 0 else base["addressable_sqft"] * (1 + a["market_growth"]) ** t * fixed["waste"] for t in range(n)
    ]
    list_price = [base["list_price"] * (1 + fixed["price_growth"]) ** t for t in range(n)]
    net_price = [base["net_price"] * (1 + fixed["price_growth"]) ** t for t in range(n)]
    cost = [base["unit_cost"] * (1 + fixed["cost_growth"] - fixed["learning_rate"]) ** t for t in range(n)]
    made = [-x["rolls"] * c for x, c in zip(y, cost)]
    selling = [-x["net_sales"] * facts["selling_rate"] for x in y]
    profit, tax = [x["operating_profit"] for x in y], [-x["tax"] for x in y]
    level = [x["net_sales"] * fixed["working_capital_share"] for x in y]
    flow = [x["cash_flow"] for x in y]
    total = [sum(flow[: t + 1]) for t in range(n)]
    factor = [1 / (1 + a["discount_rate"]) ** t for t in range(n)]
    pay = [t - 1 + -total[t - 1] / flow[t] if t and total[t - 1] < 0 <= total[t] else 0.0 for t in range(n)]
    share = lambda up: [u / x["net_sales"] if x["net_sales"] else 0.0 for u, x in zip(up, y)]
    gross = [x["net_sales"] + m for x, m in zip(y, made)]
    cell = lambda k: f"Inputs!{{c}}{year_row[k] + 1}"  # both sheets start the years in column B
    rows = [  # key, label, format, formula ([x] = row x in the same column, [x:-1] = one column to the left), values, look
        ("", "Market and volume", None, None, None, "head"),
        ("t", "Years after the start of spending", "num", None, list(range(n)), ""),
        (
            "area",
            "Wall area of new homes with waste, sq ft",
            "num",
            "=(Permits_single*Wall_single+Permits_small*Wall_small+Permits_large*Wall_large)*(1+Market_growth)^[t]*Waste*([t]>0)",
            area,
            "",
        ),
        ("green", "Share with a green wrap", "pct", f"={cell('green')}", [0, *fixed["green_spec_share"]], "link"),
        ("capture", "Share we win", "pct", f"={cell('capture')}", [0, *fixed["capture"]], "link"),
        (
            "rolls",
            "Rolls sold",
            "num",
            "=[area]*[green]*[capture]*Volume_factor/Roll_area",
            [x["rolls"] for x in y],
            "bold",
        ),
        ("", "Price and cost per roll", None, None, None, "head"),
        ("list", "List price", "usd2", "=Ref_list_price*(1+Price_premium)*(1+Price_growth)^[t]", list_price, ""),
        ("price", "Net price", "usd2", "=[list]*Ref_realization", net_price, ""),
        ("cost", "Unit cost", "usd2", "=Ref_unit_cost*(1+Cost_premium)*(1+Cost_growth-Learning_rate)^[t]", cost, ""),
        ("", "Profit and loss", None, None, None, "head"),
        ("sales", "Net sales", "usd", "=[rolls]*[price]", [x["net_sales"] for x in y], "bold"),
        ("made", "Product cost", "usd", "=-[rolls]*[cost]", made, ""),
        ("gross", "Gross profit", "usd", "=[sales]+[made]", gross, "bold"),
        ("selling", "Freight and commission", "usd", "=-[sales]*Selling_rate", selling, ""),
        (
            "lost",
            "Contribution lost on our own wraps",
            "usd",
            "=-[rolls]*Cannibalization*Ref_contribution*(1+Price_growth)^[t]",
            [-x["cannibalized"] for x in y],
            "",
        ),
        ("marketing", "Marketing", "usd", f"=-{cell('marketing')}*Marketing_factor", [-x["marketing"] for x in y], ""),
        ("team", "Product team", "usd", "=-Team_cost*([t]>0)", [-x["team"] for x in y], ""),
        (
            "development",
            "Development and certification",
            "usd",
            "=-Development*([t]=0)",
            [-x["development"] for x in y],
            "",
        ),
        ("dep", "Depreciation", "usd", "=-Capex/Depreciation_years*([t]>0)", [-x["depreciation"] for x in y], ""),
        ("profit", "Operating profit", "usd", "=SUM([gross]:[dep])", profit, "bold"),
        ("tax", "Tax", "usd", "=-[profit]*Tax_rate", tax, ""),
        ("", "Cash flow", None, None, None, "head"),
        ("after", "Profit after tax", "usd", "=[profit]+[tax]", [p + x for p, x in zip(profit, tax)], ""),
        ("back", "Depreciation, no cash", "usd", "=-[dep]", [x["depreciation"] for x in y], ""),
        ("capex", "Line conversion", "usd", "=-Capex*([t]=0)", [-x["capex"] for x in y], ""),
        (
            "change",
            "Change in working capital, released in the last year",
            "usd",
            "=[level:-1]-[level]+[level]*([t]=MAX($B$[t#]:$G$[t#]))",
            [-x["working_capital"] for x in y],
            "",
        ),
        ("flow", "Free cash flow", "usd", "=SUM([after]:[change])", flow, "bold"),
        ("total", "Running total", "usd", "=SUM($B$[flow#]:[flow])", total, ""),
        ("factor", "Discount factor", "num2", "=1/(1+Discount_rate)^[t]", factor, ""),
        ("present", "Present value", "usd", "=[flow]*[factor]", [f * k for f, k in zip(flow, factor)], ""),
        ("", "Ratios and helper rows", None, None, None, "head"),
        ("gm", "Gross margin", "pct", "=IF([sales]=0,0,[gross]/[sales])", share(gross), ""),
        ("om", "Operating margin", "pct", "=IF([sales]=0,0,[profit]/[sales])", share(profit), ""),
        ("level", "Working capital at year end", "usd", "=[sales]*Working_capital", level, ""),
        (
            "pay",
            "Payback reached in this year",
            "num2",
            "=IF(AND([t]>0,[total]>=0,[total]-[flow]<0),[t]-1-([total]-[flow])/[flow],0)",
            pay,
            "",
        ),
    ]
    head = 3
    at = {key: head + 2 + i for i, (key, *_) in enumerate(rows) if key}  # Excel row numbers

    def resolve(text: str, col: int) -> str:
        text = re.sub(r"\[(\w+)#\]", lambda m: str(at[m[1]]), text)
        text = re.sub(r"\[(\w+)(?::(-?\d+))?\]", lambda m: f"{xl_col_to_name(col + int(m[2] or 0))}{at[m[1]]}", text)
        return text.replace("{c}", xl_col_to_name(col))

    model.write_string(head, 0, "Year", b.head())
    for t, name in enumerate(years):
        model.write_string(head, 1 + t, f"{name} (build)" if t == 0 else name, b.head(True))
    for i, (key, label, kind, formula, values, look) in enumerate(rows):
        r = head + 1 + i
        if look == "head":
            for j in range(n + 1):
                model.write_string(r, j, label if j == 0 else "", b.f(bold=True, font_color=NAVY, bg_color=SOFT))
            continue
        bold = {"bold": True, "top": 1, "top_color": INK2} if look == "bold" else {}
        model.write_string(r, 0, label, b.f(**bold))
        for t, v in enumerate(values):
            text = None if formula is None else resolve(formula, 1 + t)
            if key == "change" and t == 0:
                text = resolve("=-[level]", 1)  # there is no year before
            b.put(
                model,
                r,
                1 + t,
                v,
                b.f(
                    kind,
                    **bold,
                    **(
                        {"font_color": LINK_GREEN}
                        if look == "link"
                        else {"font_color": INPUT_BLUE} if formula is None else {}
                    ),
                ),
                text,
            )
    row = lambda k: f"Model!$B${at[k]}:$G${at[k]}"
    kpi_row = head + len(rows) + 3
    b.section(model, kpi_row - 1, 0, "Results")
    invested = base["investment"]
    results = [
        ("NPV_live", "Net present value", "usd", f"=SUM({row('present')})", base["npv"]),
        (
            "IRR_live",
            "Internal rate of return",
            "pct",
            f'=IFERROR(IRR({row("flow")},0.1),IFERROR(IRR({row("flow")},-0.2),"n/a"))',
            base["irr"],
        ),
        (
            "Payback_live",
            "Payback, years after the start of spending",
            "num1",
            f'=IF(MAX({row("pay")})=0,"not within 5 years",MAX({row("pay")}))',
            base["payback_years"],
        ),
        (
            "Investment_live",
            "Investment before the first sale",
            "usd",
            f"=Capex+Development+Inputs!$B${year_row['marketing'] + 1}*Marketing_factor",
            invested,
        ),
        (
            "ROI_live",
            "Return on investment (sum of cash flows / investment)",
            "pct",
            f"=SUM({row('flow')})/Investment_live",
            base["roi"],
        ),
        ("Cash_need_live", "Largest cash need (lowest running total)", "usd", f"=MIN({row('total')})", min(total)),
        (
            "Unit_live",
            "Contribution per roll after lost own sales, first-year basis",
            "usd2",
            "=Ref_list_price*(1+Price_premium)*Ref_realization*(1-Selling_rate)-Ref_unit_cost*(1+Cost_premium)-Cannibalization*Ref_contribution",
            base["unit_contribution"],
        ),
        (
            "Break_even_live",
            "Rolls a year that cover team, marketing and depreciation",
            "num",
            f'=IF(Unit_live<=0,"never",(Team_cost+Inputs!$G${year_row["marketing"] + 1}*Marketing_factor+Capex/Depreciation_years)/Unit_live)',
            base["break_even_rolls"],
        ),
        (
            "NPV_check",
            "Check: NPV function of Excel less the sum above (must be zero)",
            "usd",
            f"=ROUND(B{at['flow']}+NPV(Discount_rate,C{at['flow']}:G{at['flow']})-NPV_live,4)",
            0.0,
        ),
    ]
    for i, (name, label, kind, formula, value) in enumerate(results):
        r = kpi_row + i
        model.write_string(r, 0, label, b.f(bottom=1, bottom_color=LINE))
        b.put(model, r, 1, value, b.f(kind, bold=True, bottom=1, bottom_color=LINE), formula)
        define(name, "Model", r, 1)
    model.freeze_panes(head + 1, 1)
    model.conditional_format(
        f"B{at['flow']}:G{at['total']}",
        {"type": "cell", "criteria": "<", "value": 0, "format": b.wb.add_format({"font_color": BAD})},
    )

    # cases ----------------------------------------------------------------------------------------
    plans = [("Live case", {}, None)]
    plans += [
        (f"{assume[k]['label']}: {word}", {k: assume[k][side]}, (k, side))
        for k in names
        for side, word in (("low", "unfavorable"), ("high", "favorable"))
    ]
    plans += [(c, cfg["scenarios"][c], ("scenario", c)) for c in ("Worst case", "Expected case", "Best case")]
    plans += [
        ("Helper: no volume", {"volume_factor": 0.0}, ("volume_factor", 0)),
        ("Helper: full volume, no premium", {"volume_factor": 1.0, "price_premium": 0.0}, ("grid", 0)),
        ("Helper: full volume, 20% premium", {"volume_factor": 1.0, "price_premium": 0.2}, ("grid", 0.2)),
    ]
    cases.set_column(0, 0, 58, b.f())
    cases.set_column(1, 60, 13, b.f())
    c0 = {"in": 1, "rolls": 9, "sales": 14, "flow": 19, "out": 25}
    for col, width, text in (
        (1, 8, "Inputs of the case"),
        (9, 5, "Rolls sold"),
        (14, 5, "Net sales"),
        (19, 6, "Free cash flow"),
        (25, 4, "Results"),
    ):
        cases.merge_range(
            3, col, 3, col + width - 1, text, b.f(bold=True, font_color=NAVY, bg_color=SOFT, align="center")
        )
    labels = [
        "Case",
        *(assume[k]["label"] for k in names),
        *years[1:],
        *years[1:],
        *years,
        "Net present value",
        "Internal rate of return",
        "Payback, years",
        "Return on investment",
    ]
    cases.set_row(4, 58)
    for j, text in enumerate(labels):
        cases.write_string(4, j, text, b.head(j > 0))
    L = lambda col: xl_col_to_name(col)
    first_case, where, results_of = 5, {}, []
    for i, (label, changes, how) in enumerate(plans):
        r, x = first_case + i, first_case + i + 1
        where[how[1] if how and how[0] == "scenario" else how] = x
        out = eco.evaluate(facts, changes)
        results_of.append(out)
        line = {"bottom": 1, "bottom_color": LINE}
        cases.write_string(r, 0, label, b.f(**line))
        ref = {k: f"${L(1 + j)}{x}" for j, k in enumerate(names)}
        for j, k in enumerate(names):
            formula = f"={NAMES[k]}"
            if how and how[0] == "scenario":
                formula = f"=Inputs!${L(3 + CHOICES.index(how[1]))}${first_input + j + 1}"
            elif how and how[0] == k:
                formula = (
                    f"=Inputs!${'H' if how[1] == 'low' else 'I'}${first_input + j + 1}"
                    if isinstance(how[1], str)
                    else None
                )
            elif how and how[0] == "grid" and k in ("volume_factor", "price_premium"):
                formula = None
            v = out["assumptions"][k]
            b.put(
                cases,
                r,
                1 + j,
                v,
                b.f(KIND[assume[k]["unit"]], font_color=INPUT_BLUE if formula is None else LINK_GREEN, **line),
                formula,
            )
        year = lambda t: f"Model!${L(1 + t)}${at['t']}"
        for t in range(1, n):
            y_col = L(1 + t)
            b.put(
                cases,
                r,
                c0["rolls"] + t - 1,
                out["years"][t]["rolls"],
                b.f("num", **line),
                f"=(Permits_single*Wall_single+Permits_small*Wall_small+Permits_large*Wall_large)*(1+{ref['market_growth']})^{year(t)}*Waste*Inputs!${y_col}${year_row['green'] + 1}*Inputs!${y_col}${year_row['capture'] + 1}*{ref['volume_factor']}/Roll_area",
            )
            b.put(
                cases,
                r,
                c0["sales"] + t - 1,
                out["years"][t]["net_sales"],
                b.f("usd", **line),
                f"={L(c0['rolls'] + t - 1)}{x}*Ref_list_price*(1+{ref['price_premium']})*Ref_realization*(1+Price_growth)^{year(t)}",
            )
        for t in range(n):
            y_col = L(1 + t)
            spend = f"Inputs!${y_col}${year_row['marketing'] + 1}*{ref['marketing_factor']}"
            if t == 0:
                formula = f"=-(Development+{spend})*(1-Tax_rate)-{ref['capex']}"
            else:
                rolls, sales = f"{L(c0['rolls'] + t - 1)}{x}", f"{L(c0['sales'] + t - 1)}{x}"
                before = f"{L(c0['sales'] + t - 2)}{x}" if t > 1 else "0"
                formula = (
                    f"=({sales}*(1-Selling_rate)-{rolls}*(Ref_unit_cost*(1+{ref['unit_cost_premium']})*(1+Cost_growth-Learning_rate)^{year(t)}+{ref['cannibalization']}*Ref_contribution*(1+Price_growth)^{year(t)})"
                    f"-{spend}-Team_cost-{ref['capex']}/Depreciation_years)*(1-Tax_rate)+{ref['capex']}/Depreciation_years-Working_capital*"
                    + (f"({sales}-{before})" if t < n - 1 else f"(0-{before})")
                )
            b.put(cases, r, c0["flow"] + t, out["years"][t]["cash_flow"], b.f("usd", **line), formula)
        f0, f1 = L(c0["flow"]), L(c0["flow"] + n - 1)
        flows = f"${f0}{x}:${f1}{x}"
        b.put(
            cases,
            r,
            25,
            out["npv"],
            b.f("usd", bold=True, **line),
            f"={f0}{x}+NPV({ref['discount_rate']},{L(c0['flow'] + 1)}{x}:{f1}{x})",
        )
        b.put(
            cases,
            r,
            26,
            out["irr"] if out["irr"] is not None else "n/a",
            b.f("pct", align="right", **line),
            f'=IFERROR(IRR({flows},0.1),IFERROR(IRR({flows},-0.2),"n/a"))',
        )
        nested = '"none"'
        for t in range(n - 1, 0, -1):
            nested = (
                f"IF(SUM(${f0}{x}:{L(c0['flow'] + t)}{x})>=0,{t - 1}-SUM(${f0}{x}:{L(c0['flow'] + t - 1)}{x})/{L(c0['flow'] + t)}{x},{nested})"
            )
        b.put(
            cases,
            r,
            27,
            out["payback_years"] if out["payback_years"] is not None else "none",
            b.f("num1", align="right", **line),
            f"={nested}",
        )
        spend = f"Inputs!$B${year_row['marketing'] + 1}*{ref['marketing_factor']}"
        b.put(cases, r, 28, out["roi"], b.f("pct", **line), f"=SUM({flows})/({ref['capex']}+Development+{spend})")
    cases.freeze_panes(5, 1)
    NPV = lambda key: f"Cases!$Z${where[key]}"

    # sensitivity ----------------------------------------------------------------------------------
    live = f"Cases!$Z${first_case + 1}"
    b.section(sens, 3, 0, "Each input alone")
    by = {p[2]: res for p, res in zip(plans, results_of) if p[2]}
    rows_ = []
    for k in names:
        lo, hi = by[k, "low"]["npv"], by[k, "high"]["npv"]
        rows_.append({
            "label": assume[k]["label"],
            "low_in": assume[k]["low"],
            "high_in": assume[k]["high"],
            "low": lo,
            "high": hi,
            "range": abs(hi - lo),
            "k": k,
        })
    heads = ["Input", "Unfavorable value", "Favorable value", "NPV, unfavorable", "NPV, favorable", "Range"]
    sens.set_row(4, 32)
    for j, h in enumerate(heads):
        sens.write_string(4, j, h, b.head(j > 0))
    for i, q in enumerate(rows_):
        r, k, line = 5 + i, q["k"], {"bottom": 1, "bottom_color": LINE}
        sens.write_string(r, 0, q["label"], b.f(**line))
        kind = KIND[assume[k]["unit"]]
        b.put(sens, r, 1, q["low_in"], b.f(kind, font_color=LINK_GREEN, **line), f"=Inputs!H{first_input + i + 1}")
        b.put(sens, r, 2, q["high_in"], b.f(kind, font_color=LINK_GREEN, **line), f"=Inputs!I{first_input + i + 1}")
        b.put(sens, r, 3, q["low"], b.f("usd", font_color=LINK_GREEN, **line), f"={NPV((k, 'low'))}")
        b.put(sens, r, 4, q["high"], b.f("usd", font_color=LINK_GREEN, **line), f"={NPV((k, 'high'))}")
        b.put(sens, r, 5, q["range"], b.f("usd", **line), f"=ABS(E{r + 1}-D{r + 1})")
    b.section(sens, 14, 0, "Sorted for the chart: change of the net present value")
    sens.set_row(15, 32)
    for j, h in enumerate(["Input", "Unfavorable", "Favorable", "Rank of the range"]):
        sens.write_string(15, j, h, b.head(j > 0))
    ranked = sorted(rows_, key=lambda q: -q["range"])
    for i, q in enumerate(ranked):
        r, x = 16 + i, 17 + i
        pick = f"MATCH(LARGE($F$6:$F$13,D{x}),$F$6:$F$13,0)"
        b.put(sens, r, 0, q["label"], b.f(), f"=INDEX($A$6:$A$13,{pick})")
        b.put(sens, r, 1, q["low"] - base["npv"], b.f("usd"), f"=INDEX($D$6:$D$13,{pick})-{live}")
        b.put(sens, r, 2, q["high"] - base["npv"], b.f("usd"), f"=INDEX($E$6:$E$13,{pick})-{live}")
        b.put(sens, r, 3, i + 1, b.f("num", font_color=INPUT_BLUE))
    c = b.chart(
        "bar",
        "Change of the net present value ($ million)",
        fmt="#,##0.0,,;-#,##0.0,,;0",
        size=(760, 380),
        reverse=True,
    )
    b.series(
        c,
        "Sensitivity",
        "Unfavorable value",
        (16, 23),
        0,
        1,
        RED,
        gap=45,
        overlap=100,
        labels={"num_format": "#,##0.0,,;-#,##0.0,,;0"},
    )
    b.series(
        c,
        "Sensitivity",
        "Favorable value",
        (16, 23),
        0,
        2,
        TEAL,
        gap=45,
        overlap=100,
        labels={"num_format": "+#,##0.0,,;-#,##0.0,,;0"},
    )
    sens.insert_chart("H4", c, {"object_position": 2, "description": "Tornado chart of the inputs"})

    b.section(sens, 26, 0, "Where the value becomes zero")
    for j, h in enumerate(["Input, all others unchanged", "Live value", "Value at NPV = 0", "Room"]):
        sens.write_string(27, j, h, b.head(j > 0))
    for i, k in enumerate(("volume_factor", "price_premium", "cannibalization")):
        r, x, j = 28 + i, 29 + i, names.index(k)
        zero, lo, hi = case["npv_zero"][k], f"Inputs!$H${first_input + j + 1}", f"Inputs!$I${first_input + j + 1}"
        line, kind = {"bottom": 1, "bottom_color": LINE}, "pct"
        sens.write_string(r, 0, assume[k]["label"], b.f(**line))
        b.put(sens, r, 1, assume[k]["value"], b.f(kind, **line), f"={NAMES[k]}")
        b.put(
            sens,
            r,
            2,
            zero,
            b.f(kind, bold=True, **line),
            f"={lo}-{NPV((k, 'low'))}*({hi}-{lo})/({NPV((k, 'high'))}-{NPV((k, 'low'))})",
        )
        b.put(sens, r, 3, zero - assume[k]["value"], b.f("change", **line), f"=C{x}-B{x}")
    b.note(sens, 31, 0, "The value changes in a straight line with these three inputs, so the crossing point is exact.")

    b.section(sens, 33, 0, "Net present value for sales volume and price premium")
    b.note(
        sens,
        34,
        0,
        "Rows: sales volume against plan. Columns: list price premium over HomeWrap. You can change the blue numbers.",
    )
    premiums, volumes = [0, 0.04, 0.08, 0.12, 0.16, 0.2, 0.24], [0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.25]
    sens.write_string(35, 0, "Sales volume against plan", b.head())
    for j, p in enumerate(premiums):
        b.put(sens, 35, 1 + j, p, b.input("pct"))
    zero_v, p0, p1 = (NPV(k) for k in (("volume_factor", 0), ("grid", 0), ("grid", 0.2)))
    for i, v in enumerate(volumes):
        r = 36 + i
        b.put(sens, r, 0, v, b.input("pct", align="left"))
        for j, p in enumerate(premiums):
            value = eco.evaluate(facts, {"volume_factor": v, "price_premium": p})["npv"]
            b.put(
                sens,
                r,
                1 + j,
                value,
                b.f("usd", bottom=1, bottom_color=LINE),
                f"={zero_v}+$A{r + 1}*({p0}+({p1}-{p0})*{L(1 + j)}$36/0.2-{zero_v})",
            )
    grid = f"B37:{L(len(premiums))}{36 + len(volumes)}"
    sens.conditional_format(
        grid,
        {
            "type": "cell",
            "criteria": "<",
            "value": 0,
            "format": b.wb.add_format({"font_color": BAD, "bg_color": BAD_SOFT}),
        },
    )
    sens.conditional_format(
        grid,
        {
            "type": "cell",
            "criteria": ">=",
            "value": 0,
            "format": b.wb.add_format({"font_color": GOOD, "bg_color": GOOD_SOFT}),
        },
    )

    # summary --------------------------------------------------------------------------------------
    summary.write_string(3, 0, "Scenario (choose from the list)", b.f(bold=True))
    summary.write_string(3, 1, "Expected case", b.input(bold=True))
    summary.data_validation(
        3,
        1,
        3,
        1,
        {
            "validate": "list",
            "source": CHOICES,
            "input_title": "Scenario",
            "input_message": (
                "All sheets follow this choice. Enter your own numbers in the column My values on the sheet Inputs."
            ),
        },
    )
    define("Scenario", "Summary", 3, 1)
    b.note(summary, 3, 2, "All sheets follow this choice. Yellow cells can be changed.", indent=1)
    for j, h in enumerate(["Key result", "Value", "Meaning"]):
        summary.write_string(5, j, h, b.head(j == 1, **({"indent": 1} if j == 2 else {})))
    for j in range(3, 6):
        summary.write_blank(5, j, None, b.head())
    meaning = [
        (
            "Net present value",
            "NPV_live",
            "usd",
            base["npv"],
            "Value today of all cash flows; above zero earns more than the cost of capital",
        ),
        (
            "Internal rate of return",
            "IRR_live",
            "pct",
            base["irr"],
            "Compare it with the discount rate on the sheet Inputs",
        ),
        ("Payback, years", "Payback_live", "num1", base["payback_years"], "Years after the start of spending"),
        ("Return on investment", "ROI_live", "pct", base["roi"], "Sum of the cash flows divided by the investment"),
        (
            "Investment before the first sale",
            "Investment_live",
            "usd",
            invested,
            "Line conversion, development and first marketing",
        ),
        ("Largest cash need", "Cash_need_live", "usd", min(total), "Lowest running total of the cash flows"),
        (
            "Break-even, rolls a year",
            "Break_even_live",
            "num",
            base["break_even_rolls"],
            f"The plan reaches {number(base['years'][-1]['rolls'])} rolls in {years[-1]} (expected case)",
        ),
    ]
    for i, (label, name, kind, value, text) in enumerate(meaning):
        r, line = 6 + i, {"bottom": 1, "bottom_color": LINE}
        summary.write_string(r, 0, label, b.f(**line))
        b.put(summary, r, 1, value, b.f(kind, bold=True, font_color=LINK_GREEN, **line), f"={name}")
        summary.write_string(r, 2, text, b.f(indent=1, font_color=INK2, **line))
        for j in range(3, 6):
            summary.write_blank(r, j, None, b.f(**line))
    b.section(summary, 14, 0, "Recommendation")
    good, close, no = (
        "Go to the next gate, with conditions",
        "Too close to call: improve price or cost before Gate 2",
        "Do not release the capital",
    )
    b.put(
        summary,
        15,
        0,
        good,
        b.f(bold=True, font_size=12),
        f'=IF(OR(NPV_live<=0,NOT(ISNUMBER(IRR_live))),"{no}",IF(IRR_live<Discount_rate+0.03,"{close}","{good}"))',
    )
    for text, ink, fill in ((good, GOOD, GOOD_SOFT), (close, "#855300", "#FDF1D7"), (no, BAD, BAD_SOFT)):
        summary.conditional_format(
            "A16",
            {
                "type": "formula",
                "criteria": f'=$A$16="{text}"',
                "format": b.wb.add_format({"font_color": ink, "bg_color": fill}),
            },
        )
    zero = case["npv_zero"]
    for i, text in enumerate((
        (
            f"Spend {usd(fixed['development_phase_gate'])} on prototypes, tests and the dealer price test first. This"
            " is the money at risk before Gate 2."
        ),
        (
            f"Release {usd(assume['capex']['value'])} for the line only if dealers accept the premium and the home"
            " trial shows equal installation time."
        ),
        (
            f"The value is zero at {pct(zero['volume_factor'], digits=0)} of planned volume, a premium of"
            f" {pct(zero['price_premium'])}, or if {pct(zero['cannibalization'], digits=0)} of sales replace our own"
            " wraps."
        ),
    )):
        summary.write_string(16 + i, 0, text, b.f())
    b.note(summary, 19, 0, "The last line describes the expected case. The sheet Sensitivity shows it for your choice.")
    b.section(summary, 21, 0, "Three scenarios")
    for j, h in enumerate(["Scenario", "Net present value", "IRR", "Payback, years", "ROI", f"Net sales {years[-1]}"]):
        summary.write_string(22, j, h, b.head(j > 0))
    for i, name in enumerate(("Worst case", "Expected case", "Best case")):
        r, x, res, line = 23 + i, where[name], by["scenario", name], {"bottom": 1, "bottom_color": LINE}
        summary.write_string(r, 0, name, b.f(**line))
        for j, (col, kind, v) in enumerate((
            ("Z", "usd", res["npv"]),
            ("AA", "pct", res["irr"] if res["irr"] is not None else "n/a"),
            ("AB", "num1", res["payback_years"] if res["payback_years"] is not None else "none"),
            ("AC", "pct", res["roi"]),
            (L(c0["sales"] + n - 2), "usd", res["years"][-1]["net_sales"]),
        )):
            b.put(summary, r, 1 + j, v, b.f(kind, align="right", font_color=LINK_GREEN, **line), f"=Cases!{col}{x}")
    sheet_row = lambda k: ["Model", at[k] - 1, 1, at[k] - 1, n]
    heads_ = ["Model", head, 1, head, n]
    c = b.chart("column", "Free cash flow and running total ($ million)", fmt="#,##0.0,,;-#,##0.0,,;0", size=(620, 270))
    b.ranges(c, "Per year", heads_, sheet_row("flow"), TEAL, gap=70)
    line_chart = b.wb.add_chart({"type": "line"})
    b.ranges(line_chart, "Running total", heads_, sheet_row("total"), SERIES[1], line=True)
    c.combine(line_chart)
    summary.insert_chart("H4", c, {"object_position": 2, "description": "Free cash flow per year and running total"})
    c = b.chart("column", "Net sales and operating profit ($ million)", fmt="#,##0,,;-#,##0,,;0", size=(620, 270))
    b.ranges(c, "Net sales", heads_, sheet_row("sales"), SERIES[1], gap=70)
    b.ranges(c, "Operating profit", heads_, sheet_row("profit"), TEAL, gap=70)
    summary.insert_chart("H18", c, {"object_position": 2, "description": "Net sales and operating profit per year"})
    c = b.chart(
        "column",
        "Net present value by scenario ($ million)",
        fmt="#,##0,,;-#,##0,,;0",
        legend=False,
        size=(620, 250),
        low=-6e6,
    )
    b.series(
        c,
        "Summary",
        "Net present value",
        (23, 25),
        0,
        1,
        TEAL,
        gap=120,
        labels={"num_format": "#,##0.0,,;-#,##0.0,,;0"},
        points=[{"fill": {"color": RED}}, {"fill": {"color": SERIES[1]}}, {"fill": {"color": TEAL}}],
    )
    summary.insert_chart("A29", c, {"object_position": 2, "description": "Net present value of the three scenarios"})

    # notes ----------------------------------------------------------------------------------------
    checks = [
        ("Model and Cases give the same NPV", f'=IF(ABS(NPV_live-{live})<0.01,"OK","Check")', "OK"),
        ("Sum of present values equals Excel's NPV function", '=IF(NPV_check=0,"OK","Check")', "OK"),
        (
            "Expected case equals the live case (only while Expected case is chosen)",
            f'=IF(Scenario<>"Expected case","not tested",IF(ABS(NPV_live-{NPV("Expected case")})<0.01,"OK","Check"))',
            "OK",
        ),
    ]
    b.section(notes, 2, 0, "Checks")
    for i, (label, formula, value) in enumerate(checks):
        notes.write_string(3 + i, 0, label, b.f(text_wrap=True, bottom=1, bottom_color=LINE))
        b.put(notes, 3 + i, 1, value, b.f(bold=True, bottom=1, bottom_color=LINE), formula)
        notes.set_row(3 + i, 28)
    b.status(notes, "B4:B6", "$B4", ["OK"], ["not tested"], ["Check"])
    b.section(notes, 7, 0, "Method")
    for i, (label, text) in enumerate((
        (
            "Volume",
            (
                "Permits x wall area x waste x share with a green wrap x share we win / roll size. Permits are the last"
                " 12 months, then grow at the chosen rate."
            ),
        ),
        (
            "Lost own sales",
            "A share of the EcoShield rolls replaces our own HomeWrap. Its contribution is taken off the project.",
        ),
        ("Tax", "Losses lower the tax of the whole company in the same year, so a loss gives a positive tax line."),
        ("Working capital", "Grows with sales and is released in the last year."),
        ("No value after five years", "The model leaves out sales after the last year. This is cautious."),
        ("Net present value", f"Discounts each cash flow to the start of spending ({years[0]} is year 0)."),
        (
            "Sensitivity",
            "The sheet Cases calculates the full model once per row. No macros and no data tables are needed.",
        ),
        (
            "Source of the permits",
            "US Census Bureau, Building Permits Survey, https://www.census.gov/construction/bps/",
        ),
        ("Trademarks", DISCLAIMER),
    )):
        r = 8 + i
        notes.write_string(r, 0, label, b.f(bold=True, valign="top", bottom=1, bottom_color=LINE))
        notes.write_string(r, 1, text, b.f("wrap", bottom=1, bottom_color=LINE))
        notes.set_row(r, 28)
    summary.activate()
    return b.save()


__all__ = ["Col", "build"]
