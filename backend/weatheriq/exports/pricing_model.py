"""Pricing and rebate simulator as a workbook with live formulas, lookups, scenarios and PivotTables.

The formulas repeat `analytics/simulator.py` and `analytics/pricing.py`. Python stores its own result next to every
formula; `tools/check_workbooks.py` and `tools/check_models.py` compare both in Excel.
"""

from __future__ import annotations

import datetime as dt

from xlsxwriter.utility import xl_col_to_name as L

from .. import db
from ..analytics import pricing, simulator
from ..analytics.metrics import calendar
from ..text import usd
from .excel import INPUT_BLUE, LINK_GREEN, Book, Col
from .pivot import Field, Pivot, add
from .style import (
    BLUE,
    DEFINITIONS,
    DISCLAIMER,
    LINE,
    NAVY,
    ORANGE,
    PURPLE,
    RED,
    SOFT,
    TEAL,
)

CASES = ["Worst case", "Expected case", "Best case"]
REACTIONS = {"low": "Strong", "estimate": "Measured", "high": "Weak"}
PLAN = [  # setting, Excel name, label, format, help shown when the cell is selected
    ("price", "Plan_price", "List price, all products", "change", "Used when a family or a product has no own value."),
    (
        "discount_points",
        "Plan_discount",
        "Standard discounts, points of list sales",
        "change",
        "+1% means one more point of discount.",
    ),
    (
        "leakage_recovered",
        "Plan_leakage",
        "Share of the discount leakage that is stopped",
        "pct",
        "Leakage: special discounts without approval or above the limit.",
    ),
    (
        "rebate_points",
        "Plan_rebate",
        "Rebates, points of invoiced sales",
        "change",
        "+1% means one more point of rebate.",
    ),
    ("material", "Plan_material", "Material cost (resin, film, adhesives)", "change", "Change of the cost per unit."),
    (
        "conversion",
        "Plan_conversion",
        "Conversion cost (energy, labor, maintenance)",
        "change",
        "Change of the cost per unit.",
    ),
    (
        "overhead",
        "Plan_overhead",
        "Plant overhead",
        "change",
        "Change of the cost per unit, or of the total when overhead is fixed.",
    ),
    ("freight", "Plan_freight", "Freight cost", "change", "Change of the cost per unit."),
    (
        "market",
        "Plan_market",
        "Market volume (not caused by our prices)",
        "change",
        "Demand change from construction activity, for example.",
    ),
]
LINES = [  # result key, label, sign in the table
    ("units", "Units", 1),
    ("gross_sales", "List sales", 1),
    ("standard_discount", "Standard discounts", -1),
    ("special_discount", "Special discounts", -1),
    ("invoiced_sales", "Invoiced sales", 1),
    ("rebate", "Rebates", -1),
    ("cash_discount", "Cash discounts", -1),
    ("returns", "Returns", -1),
    ("net_sales", "Net sales", 1),
    ("material_cost", "Material", -1),
    ("conversion_cost", "Conversion", -1),
    ("overhead_cost", "Plant overhead", -1),
    ("gross_profit", "Gross profit", 1),
    ("freight_cost", "Freight", -1),
    ("commission", "Commission", -1),
    ("contribution", "Contribution", 1),
]
TOTALS = {"gross_sales", "invoiced_sales", "net_sales", "gross_profit", "contribution"}


def build() -> bytes:
    base, elastic = simulator.base(), db.rows("SELECT * FROM mart.elasticity ORDER BY estimate")
    by_family = {e["family"]: e for e in elastic}
    actions = {a["sku_code"]: a for a in db.rows("SELECT * FROM mart.price_actions")}
    recommended = {k: a["change_pct"] for k, a in actions.items() if a["decision"] in ("Raise", "Catch up")}
    settings = simulator.DEFAULTS | {"sku_price": {r["sku_code"]: recommended.get(r["sku_code"], 0.0) for r in base}}
    results = simulator.scenarios(base, by_family, settings)
    now = {
        k: sum(simulator.product(r, by_family[r["family"]], simulator.DEFAULTS)[k] for r in base)
        for k in simulator.RESULTS
    }
    period = calendar()["periods"][0]["scope"]
    b = Book("WeatherIQ pricing and rebate simulator", period.label)
    line = {"bottom": 1, "bottom_color": LINE}
    main = b.sheet(
        "Simulator",
        "Pricing and rebate simulator",
        f"Starting point: {period.label}. Change the yellow cells; everything else follows.",
        [46, 16, 16, 16, 16, 17, 3, 13, 13, 13, 13, 13, 13],
        "#00A19B",
    )
    prod = b.sheet(
        "Products",
        "Products",
        "Enter an own price change in the yellow column to overrule the plan for one product. 0% keeps the price.",
        None,
        "#E0891B",
    )
    one = b.sheet(
        "One product",
        "One product: price curve and break-even",
        "Choose a product from the list. Only the price changes here; discounts, costs and the market stay as today.",
        [30, 15, 15, 15, 15, 15, 15, 17, 3, 13, 13, 13],
        "#27559C",
    )
    grid = b.sheet(
        "Price and cost",
        "Price against material cost",
        "Change of the yearly contribution when all list prices move by the same percentage. Discounts, rebates and"
        " other costs as in the plan, reaction as measured.",
        [36] + [14] * 9,
        "#27559C",
    )
    fall = b.sheet(
        "Price waterfall",
        "From list price to contribution",
        "Today and the expected case",
        [28, 16, 16, 12, 12, 14, 12, 12, 3, 13],
        "#27559C",
    )
    reb = b.sheet(
        "Rebate program",
        "Rebate program",
        "Last four closed quarters. Change tiers and rates in the yellow table and compare with today's program.",
        None,
        "#E0891B",
    )
    stm = b.sheet(
        "Rebate statements",
        "Rebate statements",
        "Accrued, earned and paid per partner and quarter. The last column marks statements that need a check.",
        None,
        "#27559C",
    )
    cus = b.sheet(
        "Customers",
        "Customer prices",
        "Discount and freight of each customer against customers of the same channel and size.",
        None,
        "#27559C",
    )
    ela = b.sheet(
        "Elasticity",
        "Price elasticities",
        "Percent change in units for a 1% higher price, measured on five years of sales by product and region.",
        None,
        "#B3BECB",
    )
    pv1 = b.sheet(
        "Pivot sales",
        "PivotTable: net sales by family and year",
        "Filter by channel and region, or change the fields with the PivotTable pane.",
        [30] + [15] * 9,
        "#8C5CC0",
    )
    pv2 = b.sheet(
        "Pivot margin",
        "PivotTable: margins by channel",
        "Margins are calculated fields: they use the sums, not the average of the rows.",
        [30] + [17] * 6,
        "#8C5CC0",
    )
    data = b.wb.add_worksheet("Data")
    data.set_tab_color("#B3BECB")
    notes = b.sheet("Notes", "Method and checks", "", [52, 110], "#B3BECB")
    define = lambda name, sheet, row, col: b.wb.define_name(name, f"='{sheet}'!${L(col)}${row + 1}")
    cell = lambda ws, r, c, v, kind="text", formula=None, **look: b.put(ws, r, c, v, b.f(kind, **line, **look), formula)

    # elasticity -----------------------------------------------------------------------------------
    e_cols = [
        Col("family", "Product family", "text", 30),
        Col("estimate", "Measured", "num2", 12),
        Col("ci_low", "95% interval, low", "num2", 13),
        Col("ci_high", "95% interval, high", "num2", 13),
        Col("strong", "Strong reaction", "num2", 13, lambda r: f"=MIN(C{r},1.5*B{r})"),
        Col("weak", "Weak reaction", "num2", 13, lambda r: f"=MIN(D{r},0)"),
        Col("naive_estimate", "Without controls", "num2", 13),
        Col("observations", "Observations", "num", 13),
        Col("rule", "Price rule", "wrap", 60),
    ]
    rules = lambda e: (
        "Raise: customers react little"
        if e["ci_low"] > -1
        else "Test in one region first" if e["ci_high"] > -1 else "Only catch up where a product lags its family"
    )
    e_rows = [e | {"strong": pricing.stressed(e), "weak": min(e["ci_high"], 0.0), "rule": rules(e)} for e in elastic]
    b.table(ela, 3, 0, e_cols, e_rows)
    e_first, e_last = 5, 4 + len(e_rows)
    b.note(
        ela,
        e_last + 1,
        0,
        "Method: weighted fixed effects (product x region and region x month). Without controls the sign of seasons and"
        " price lists distorts the result.",
    )
    b.note(
        ela,
        e_last + 2,
        0,
        "Strong reaction: the low end of the interval or 1.5 times the measured value, whichever is lower. Weak"
        " reaction: the high end of the interval.",
    )
    look = lambda col, row: (
        f"INDEX(Elasticity!${col}${e_first}:${col}${e_last},MATCH($C{row},Elasticity!$A${e_first}:$A${e_last},0))"
    )

    # simulator: plan ------------------------------------------------------------------------------
    b.section(main, 3, 0, "1. Your plan")
    for j, h in enumerate(["Setting", "Your plan", *CASES]):
        main.write_string(4, j, h, b.head(j > 0))
    main.write_string(5, 0, "Price changes: Recommended or My plan", b.f(**line))
    main.write_string(5, 1, "Recommended", b.input(align="right"))
    main.data_validation(
        5,
        1,
        5,
        1,
        {
            "validate": "list",
            "source": ["Recommended", "My plan"],
            "input_title": "Price changes",
            "input_message": (
                "Recommended: the price actions of the platform. My plan: the values you enter below and on the sheet"
                " Products."
            ),
        },
    )
    define("Price_source", "Simulator", 5, 1)
    for j in range(2, 5):
        main.write_blank(5, j, None, b.f(**line))
    at = {}
    for i, (key, name, label, kind, help_) in enumerate(PLAN):
        r = 6 + i
        at[key] = r + 1
        main.write_string(r, 0, label, b.f(**line))
        b.put(main, r, 1, 0.0, b.input(kind))
        define(name, "Simulator", r, 1)
        for j, case in enumerate(CASES):
            extra = simulator.SCENARIOS[case].get(key, 0.0)
            cell(
                main,
                r,
                2 + j,
                extra,
                kind,
                (
                    f"=$B{r + 1}+{L(2 + j)}${19 + (0 if key == 'material' else 1)}"
                    if key in ("material", "market")
                    else f"=$B{r + 1}"
                ),
            )
        main.data_validation(
            r,
            1,
            r,
            1,
            {
                "validate": "decimal",
                "criteria": "between",
                "minimum": -1,
                "maximum": 1,
                "input_title": label.split(" (")[0][:32],
                "input_message": help_,
                "error_title": "Out of range",
                "error_message": "Enter a percentage between -100% and 100%.",
            },
        )
    main.write_string(15, 0, "Plant overhead stays the same when volume changes", b.f(**line))
    main.write_string(15, 1, "No", b.input(align="right"))
    main.data_validation(15, 1, 15, 1, {"validate": "list", "source": ["No", "Yes"]})
    define("Overhead_fixed", "Simulator", 15, 1)
    for j in range(2, 5):
        main.write_blank(15, j, None, b.f(**line))
    main.write_string(17, 0, "Added in each case", b.head())
    main.write_blank(17, 1, None, b.head())
    for j, h in enumerate(CASES):
        main.write_string(17, 2 + j, h, b.head(True))
    for r, key, label in ((18, "material", "Material cost"), (19, "market", "Market volume")):
        main.write_string(r, 0, label, b.f(**line))
        for j, case in enumerate(CASES):
            b.put(main, r, 2 + j, simulator.SCENARIOS[case][key], b.input("change"))
    main.write_string(20, 0, "Customer reaction to price", b.f(**line))
    for j, case in enumerate(CASES):
        main.write_string(20, 2 + j, REACTIONS[simulator.SCENARIOS[case]["reaction"]], b.input(align="right"))
    main.data_validation(20, 2, 20, 4, {"validate": "list", "source": list(REACTIONS.values())})

    # products -------------------------------------------------------------------------------------
    first, last = 5, 4 + len(base)  # Excel row numbers
    P = lambda col: f"Products!${col}${first}:${col}${last}"
    fam_first, fam_last = 25, 24 + len(elastic)
    exp = {p["sku_code"]: p for p in results["Expected case"]["products"]}
    rows = []
    for r in base:
        e, q = by_family[r["family"]], exp[r["sku_code"]]
        raw = simulator.product(r, e, settings)
        k = {
            c: (
                (raw_net := raw["net_sales"] / (raw["units"] / r["units"]))
                and (raw_net / r["net_sales"]) ** simulator.reaction(e, simulator.SCENARIOS[c]["reaction"])
                * (1 + simulator.SCENARIOS[c]["market"])
            )
            for c in CASES
        }
        old = {
            x: raw[x] / (raw["units"] / r["units"])
            for x in (
                "gross_sales",
                "standard_discount",
                "special_discount",
                "invoiced_sales",
                "rebate",
                "cash_discount",
                "returns",
                "net_sales",
                "commission",
            )
        }
        rows.append({
            "code": r["sku_code"],
            "name": r["product_name"],
            "family": r["family"],
            "rec": recommended.get(r["sku_code"], 0.0),
            "own": None,
            "used": recommended.get(r["sku_code"], 0.0),
            "units": r["units"],
            "list": r["gross_sales"],
            "standard": r["trade_discount"] + r["volume_discount"] + r["promo_discount"],
            "special": r["special_discount"],
            "leakage": r["leakage"],
            "invoiced": r["invoiced_sales"],
            "rebate": r["rebate"],
            "cash": r["cash_discount"],
            "returns": r["returns"],
            "net": r["net_sales"],
            "material": r["material_cost"],
            "conversion": r["conversion_cost"],
            "overhead": r["overhead_cost"],
            "freight": r["freight_cost"],
            "commission": r["commission"],
            "contribution": r["contribution"],
            **{f"p_{x}": v for x, v in old.items()},
            "strong": pricing.stressed(e),
            "measured": e["estimate"],
            "weak": min(e["ci_high"], 0.0),
            "k0": k[CASES[0]],
            "k1": k[CASES[1]],
            "k2": k[CASES[2]],
            "new_net": q["net_sales"],
            "new_contribution": q["contribution"],
            "change": q["contribution"] - r["contribution"],
            "margin": q["contribution"] / q["net_sales"],
        })
    fixed = '(Overhead_fixed="Yes")'
    factor = lambda j: lambda r: (
        f"=(AD{r}/P{r})^INDEX($AF{r}:$AH{r},MATCH(Simulator!${L(2 + j)}$21,{{\"Strong\",\"Measured\",\"Weak\"}},0))*(1+Simulator!${L(2 + j)}${at['market']})"
    )
    money = lambda key, label, formula=None, total="sum", width=13: Col(key, label, "usd", width, formula, total)
    p_cols = [
        Col("code", "Code", "text", 13),
        Col("name", "Product", "text", 42),
        Col("family", "Family", "text", 26),
        Col("rec", "Recommended change", "change", 15, style={"font_color": INPUT_BLUE}),
        Col("own", "Own change", "change", 10),
        Col(
            "used",
            "Change used",
            "change",
            10,
            lambda r: f'=IF(Price_source="Recommended",D{r},IF(E{r}<>"",E{r},IF(INDEX(Simulator!$B${fam_first}:$B${fam_last},MATCH(C{r},Simulator!$A${fam_first}:$A${fam_last},0))<>"",INDEX(Simulator!$B${fam_first}:$B${fam_last},MATCH(C{r},Simulator!$A${fam_first}:$A${fam_last},0)),Plan_price)))',
        ),
        Col("units", "Units", "num", 11, total="sum"),
        money("list", "List sales"),
        money("standard", "Standard discounts"),
        money("special", "Special discounts"),
        money("leakage", "of which leakage"),
        money("invoiced", "Invoiced sales", lambda r: f"=H{r}-I{r}-J{r}"),
        money("rebate", "Rebates"),
        money("cash", "Cash discounts"),
        money("returns", "Returns"),
        money("net", "Net sales", lambda r: f"=L{r}-M{r}-N{r}-O{r}"),
        money("material", "Material"),
        money("conversion", "Conversion"),
        money("overhead", "Plant overhead"),
        money("freight", "Freight"),
        money("commission", "Commission"),
        money("contribution", "Contribution today", lambda r: f"=P{r}-Q{r}-R{r}-S{r}-T{r}-U{r}"),
        money("p_gross_sales", "List sales", lambda r: f"=H{r}*(1+F{r})"),
        money("p_standard_discount", "Standard discounts", lambda r: f"=W{r}*(I{r}/H{r}+Plan_discount)"),
        money("p_special_discount", "Special discounts", lambda r: f"=W{r}*(J{r}-K{r}*Plan_leakage)/H{r}"),
        money("p_invoiced_sales", "Invoiced sales", lambda r: f"=W{r}-X{r}-Y{r}"),
        money("p_rebate", "Rebates", lambda r: f"=Z{r}*(M{r}/L{r}+Plan_rebate)"),
        money("p_cash_discount", "Cash discounts", lambda r: f"=Z{r}*N{r}/L{r}"),
        money("p_returns", "Returns", lambda r: f"=Z{r}*O{r}/L{r}"),
        money("p_net_sales", "Net sales", lambda r: f"=Z{r}-AA{r}-AB{r}-AC{r}"),
        money("p_commission", "Commission", lambda r: f"=Z{r}*U{r}/L{r}"),
        Col("strong", "Strong", "num2", 10, lambda r: "=" + look("E", r)),
        Col("measured", "Measured", "num2", 10, lambda r: "=" + look("B", r)),
        Col("weak", "Weak", "num2", 10, lambda r: "=" + look("F", r)),
        *(Col(f"k{j}", c, "num2", 11, factor(j)) for j, c in enumerate(CASES)),
        money("new_net", "Net sales", lambda r: f"=AD{r}*AJ{r}"),
        money(
            "new_contribution",
            "Contribution",
            lambda r: f"=AJ{r}*(AD{r}-Q{r}*(1+Simulator!$D${at['material']})-R{r}*(1+Plan_conversion)-S{r}*(1+Plan_overhead)*(1-{fixed})-T{r}*(1+Plan_freight)-AE{r})-S{r}*(1+Plan_overhead)*{fixed}",
        ),
        money("change", "Change", lambda r: f"=AM{r}-V{r}"),
        Col(
            "margin",
            "Contribution margin",
            "pct",
            12,
            lambda r: f"=IF(AL{r}=0,0,AM{r}/AL{r})",
            lambda a, z: f"=AM{z + 1}/AL{z + 1}",
            results["Expected case"]["total"]["contribution_margin"],
        ),
    ]
    b.table(prod, 3, 0, p_cols, rows, total="Total", filters=True)
    for i in range(len(rows)):
        prod.write_blank(4 + i, 4, None, b.input("change"))
    for col, n, text in (
        (6, 16, "Today"),
        (22, 9, "Plan at today's volume"),
        (31, 3, "Elasticity of the family"),
        (34, 3, "Volume factor"),
        (37, 4, "Expected case"),
    ):
        prod.merge_range(2, col, 2, col + n - 1, text, b.f(bold=True, font_color=NAVY, bg_color=SOFT, align="center"))
    prod.freeze_panes(4, 2)
    b.good_bad(prod, f"AN5:AN{last}")
    b.good_bad(prod, f"F5:F{last}")
    prod.data_validation(
        4,
        4,
        last - 1,
        4,
        {
            "validate": "decimal",
            "criteria": "between",
            "minimum": -0.5,
            "maximum": 0.5,
            "ignore_blank": True,
            "error_message": "Enter a change between -50% and 50%, or leave the cell empty.",
        },
    )

    # simulator: families --------------------------------------------------------------------------
    b.section(main, 22, 0, "2. Product families")
    for j, h in enumerate(
        ["Family", "Own price change", "Measured elasticity", "Contribution today", "Contribution expected", "Change"]
    ):
        main.write_string(23, j, h, b.head(j > 0))
    fam_order = [
        e["family"]
        for e in sorted(elastic, key=lambda e: -sum(r["contribution"] for r in base if r["family"] == e["family"]))
    ]
    for i, f in enumerate(fam_order):
        r, x = 24 + i, 25 + i
        a, z = sum(q["contribution"] for q in rows if q["family"] == f), sum(
            q["new_contribution"] for q in rows if q["family"] == f
        )
        main.write_string(r, 0, f, b.f(**line))
        main.write_blank(r, 1, None, b.input("change"))
        cell(
            main,
            r,
            2,
            by_family[f]["estimate"],
            "num2",
            f"=INDEX(Elasticity!$B${e_first}:$B${e_last},MATCH(A{x},Elasticity!$A${e_first}:$A${e_last},0))",
            font_color=LINK_GREEN,
        )
        cell(main, r, 3, a, "usd", f"=SUMIFS({P('V')},{P('C')},A{x})", font_color=LINK_GREEN)
        cell(main, r, 4, z, "usd", f"=SUMIFS({P('AM')},{P('C')},A{x})", font_color=LINK_GREEN)
        cell(main, r, 5, z - a, "usd", f"=E{x}-D{x}")
    b.note(
        main,
        fam_last,
        0,
        "Leave a family empty to use the general price change. Own changes work with My plan in cell B6.",
    )
    b.good_bad(main, f"F{fam_first}:F{fam_last}")

    # simulator: results ---------------------------------------------------------------------------
    top = fam_last + 3
    b.section(main, top - 1, 0, "3. Result per year")
    for j, h in enumerate(["", "Today", *CASES, "Expected vs. today"]):
        main.write_string(top, j, h, b.head(j > 0))
    source = {
        "units": "G",
        "gross_sales": "W",
        "standard_discount": "X",
        "special_discount": "Y",
        "invoiced_sales": "Z",
        "rebate": "AA",
        "cash_discount": "AB",
        "returns": "AC",
        "net_sales": "AD",
        "material_cost": "Q",
        "conversion_cost": "R",
        "overhead_cost": "S",
        "freight_cost": "T",
        "commission": "AE",
    }
    today = {
        "units": "G",
        "gross_sales": "H",
        "standard_discount": "I",
        "special_discount": "J",
        "invoiced_sales": "L",
        "rebate": "M",
        "cash_discount": "N",
        "returns": "O",
        "net_sales": "P",
        "material_cost": "Q",
        "conversion_cost": "R",
        "overhead_cost": "S",
        "freight_cost": "T",
        "commission": "U",
    }
    cost = {
        "material_cost": "material",
        "conversion_cost": "conversion",
        "overhead_cost": "overhead",
        "freight_cost": "freight",
    }
    row_of = {key: top + 2 + i for i, (key, *_) in enumerate(LINES)}
    for i, (key, label, sign) in enumerate(LINES):
        r = top + 1 + i
        bold = {"bold": True, "bg_color": SOFT} if key in TOTALS else {}
        kind, s = "num" if key == "units" else "usd", "-" if sign < 0 else ""
        cell(main, r, 0, label, **bold)
        formulas = {
            "gross_profit": lambda c: f"=SUM({c}{row_of['net_sales']}:{c}{row_of['overhead_cost']})",
            "contribution": lambda c: f"=SUM({c}{row_of['gross_profit']}:{c}{row_of['commission']})",
        }
        cell(
            main,
            r,
            1,
            sign * now[key],
            kind,
            formulas[key]("B") if key in formulas else f"={s}SUM({P(today[key])})",
            **bold,
        )
        for j, case in enumerate(CASES):
            c, k = L(2 + j), P(["AI", "AJ", "AK"][j])
            if key in formulas:
                text = formulas[key](c)
            elif key == "overhead_cost":
                text = f'=-IF(Overhead_fixed="Yes",SUM({P("S")}),SUMPRODUCT({P("S")},{k}))*(1+{c}${at["overhead"]})'
            else:
                text = f"={s}SUMPRODUCT({P(source[key])},{k})" + (f"*(1+{c}${at[cost[key]]})" if key in cost else "")
            cell(main, r, 2 + j, sign * results[case]["total"][key], kind, text, **bold)
        cell(
            main, r, 5, sign * (results["Expected case"]["total"][key] - now[key]), kind, f"=D{r + 1}-B{r + 1}", **bold
        )
    r = top + 1 + len(LINES)
    ratios = [("Gross margin", "gross_profit"), ("Contribution margin", "contribution")]
    for i, (label, key) in enumerate(ratios):
        cell(main, r + i, 0, label)
        values = [
            now[key] / now["net_sales"],
            *(results[c]["total"][key] / results[c]["total"]["net_sales"] for c in CASES),
        ]
        for j, v in enumerate(values):
            c = L(1 + j)
            cell(
                main,
                r + i,
                1 + j,
                v,
                "pct",
                f"=IF({c}{row_of['net_sales']}=0,0,{c}{row_of[key]}/{c}{row_of['net_sales']})",
            )
        cell(main, r + i, 5, (values[2] - values[0]) * 100, "pts", f"=(D{r + i + 1}-B{r + i + 1})*100")
    r += 2
    cell(main, r, 0, "Volume change")
    cell(main, r, 1, None)
    cell(main, r + 1, 0, "Volume change at which contribution stays the same")
    cell(main, r + 1, 1, None)
    for j, case in enumerate(CASES):
        c = L(2 + j)
        cell(main, r, 2 + j, results[case]["volume_change"], "change", f"={c}{row_of['units']}/$B{row_of['units']}-1")
        old = f"SUM({P('AD')})-SUM({P('Q')})*(1+{c}{at['material']})-SUM({P('R')})*(1+{c}{at['conversion']})-SUM({P('S')})*(1+{c}{at['overhead']})*(1-{fixed})-SUM({P('T')})*(1+{c}{at['freight']})-SUM({P('AE')})"
        cell(
            main,
            r + 1,
            2 + j,
            results[case]["break_even_volume"],
            "change",
            f'=IFERROR(($B{row_of["contribution"]}+SUM({P("S")})*(1+{c}{at["overhead"]})*{fixed})/({old})-1,"n/a")',
        )
    cell(main, r, 5, None)
    cell(main, r + 1, 5, None)
    b.note(main, r + 2, 0, "If the volume change is above the last line, the case earns more than today.")
    contribution = row_of["contribution"]
    b.good_bad(main, f"F{contribution}")
    c = b.chart("column", "Contribution per year ($ million)", fmt="#,##0,,", legend=False, size=(560, 260), low=0)
    b.ranges(
        c,
        "Contribution",
        ["Simulator", top, 1, top, 4],
        ["Simulator", contribution - 1, 1, contribution - 1, 4],
        BLUE,
        gap=80,
        labels={"num_format": "#,##0.0,,"},
        points=[
            {"fill": {"color": BLUE}},
            {"fill": {"color": RED}},
            {"fill": {"color": TEAL}},
            {"fill": {"color": TEAL}},
        ],
    )
    main.insert_chart("H4", c, {"object_position": 2, "description": "Contribution today and in the three cases"})
    c = b.chart(
        "bar",
        "Expected change of the contribution by family ($ thousand)",
        fmt="#,##0,;-#,##0,;0",
        legend=False,
        size=(560, 300),
        reverse=True,
        value_axis=False,
    )
    b.series(
        c,
        "Simulator",
        "Change",
        (fam_first - 1, fam_last - 1),
        0,
        5,
        TEAL,
        gap=50,
        labels={"num_format": "+#,##0,;-#,##0,;0"},
    )
    main.insert_chart("H18", c, {"object_position": 2, "description": "Expected change of the contribution by family"})
    main.freeze_panes(5, 1)

    # one product ----------------------------------------------------------------------------------
    chosen = "Tyvek HomeWrap 9 ft x 150 ft"
    q = next(x for x in rows if x["name"] == chosen)
    a = actions[q["code"]]
    one.write_string(3, 0, "Product", b.f(bold=True))
    one.merge_range(3, 1, 3, 3, chosen, b.input(bold=True))
    one.data_validation(
        3,
        1,
        3,
        1,
        {
            "validate": "list",
            "source": f"=Products!$B${first}:$B${last}",
            "input_title": "Product",
            "input_message": "Choose a product from the list.",
        },
    )
    pick = lambda col: f"INDEX({P(col)},MATCH($B$4,{P('B')},0))"
    unit = q["material"] + q["conversion"] + q["overhead"] + q["freight"]
    facts = [
        ("Family", "text", q["family"], f"={pick('C')}"),
        ("Units per year", "num", q["units"], f"={pick('G')}"),
        ("List price per unit", "usd2", q["list"] / q["units"], f"={pick('H')}/B7"),
        ("Net price per unit", "usd2", q["net"] / q["units"], f"={pick('P')}/B7"),
        ("Commission per unit", "usd2", q["commission"] / q["units"], f"={pick('U')}/B7"),
        (
            "Material, conversion, overhead and freight per unit",
            "usd2",
            unit / q["units"],
            f"=({pick('Q')}+{pick('R')}+{pick('S')}+{pick('T')})/B7",
        ),
        ("Contribution per unit", "usd2", q["contribution"] / q["units"], "=B9-B10-B11"),
        ("Contribution margin", "pct", q["contribution"] / q["net"], "=IF(B9=0,0,B12/B9)"),
        ("Elasticity: strong", "num2", q["strong"], f"={pick('AF')}"),
        ("Elasticity: measured", "num2", q["measured"], f"={pick('AG')}"),
        ("Elasticity: weak", "num2", q["weak"], f"={pick('AH')}"),
        ("Recommended price change", "change", q["rec"], f"={pick('D')}"),
    ]
    for i, (label, kind, v, formula) in enumerate(facts):
        cell(one, 5 + i, 0, label, "wrap" if len(label) > 34 else "text")
        cell(
            one,
            5 + i,
            1,
            v,
            kind,
            formula,
            align="right",
            **({"font_color": LINK_GREEN} if "Products" in formula else {}),
        )
    one.set_row(10, 26)
    h0 = 19
    for j, h in enumerate([
        "Price change",
        "Expected volume change",
        "Volume change at break-even",
        "Contribution, measured",
        "Contribution, strong",
        "Contribution, weak",
        "Change, measured",
        "Result",
    ]):
        one.write_string(h0, j, h, b.head(0 < j < 7, **({"indent": 1} if j == 7 else {})))
    one.set_row(h0, 32)
    net, com, var, u0, c0 = (
        q["net"] / q["units"],
        q["commission"] / q["units"],
        unit / q["units"],
        q["units"],
        q["contribution"],
    )
    steps = [-0.1, -0.08, -0.06, -0.04, -0.02, 0, 0.02, 0.04, 0.06, 0.08, 0.1]
    for i, p in enumerate(steps):
        r, x = h0 + 1 + i, h0 + 2 + i
        per_unit = (net - com) * (1 + p) - var
        money_at = lambda e, p=p, per_unit=per_unit: u0 * (1 + p) ** e * per_unit
        b.put(one, r, 0, p, b.input("change", align="left"))
        cell(one, r, 1, (1 + p) ** q["measured"] - 1, "change", f"=(1+A{x})^$B$15-1")
        cell(
            one,
            r,
            2,
            c0 / (u0 * per_unit) - 1 if per_unit > 0 else "never",
            "change",
            f'=IF(($B$9-$B$10)*(1+A{x})-$B$11<=0,"never",$B$12/(($B$9-$B$10)*(1+A{x})-$B$11)-1)',
            align="right",
        )
        for j, (e, ref) in enumerate(((q["measured"], "$B$15"), (q["strong"], "$B$14"), (q["weak"], "$B$16"))):
            cell(one, r, 3 + j, money_at(e), "usd", f"=$B$7*(1+A{x})^{ref}*(($B$9-$B$10)*(1+A{x})-$B$11)")
        cell(one, r, 6, money_at(q["measured"]) - c0, "usd", f"=D{x}-$B$7*$B$12")
        verdict = (
            "Today"
            if p == 0
            else (
                "Raises profit"
                if money_at(q["strong"]) > c0
                else (
                    "Raises profit only if customers react as measured"
                    if money_at(q["measured"]) > c0
                    else "Lowers profit"
                )
            )
        )
        cell(
            one,
            r,
            7,
            verdict,
            "text",
            f'=IF(A{x}=0,"Today",IF(E{x}>$B$7*$B$12,"Raises profit",IF(D{x}>$B$7*$B$12,"Raises profit only if customers'
            ' react as measured","Lowers profit")))',
            indent=1,
        )
    one.set_column(7, 7, 46, b.f())
    b.good_bad(one, f"G{h0 + 2}:G{h0 + 1 + len(steps)}")
    b.note(
        one,
        h0 + 1 + len(steps) + 1,
        0,
        "Break-even: if a price increase loses less volume than the third column, it pays. Profit alone is not the"
        " rule: large steps can push customers to other brands.",
    )
    c = b.chart(
        "line",
        "Contribution per year by price change ($ thousand)",
        fmt="#,##0,",
        size=(700, 268),
        cat_format="+0%;-0%;0%",
        x_title="Change of the list price",
    )
    for j, (name, color, dash) in enumerate(
        (("Measured reaction", TEAL, False), ("Strong reaction", RED, True), ("Weak reaction", BLUE, True))
    ):
        b.series(c, "One product", name, (h0 + 1, h0 + len(steps)), 0, 3 + j, color, line=True, dash=dash)
    one.insert_chart(
        "D6", c, {"object_position": 2, "description": "Contribution by price change for three customer reactions"}
    )

    # price and cost -------------------------------------------------------------------------------
    prices, costs = [-0.06, -0.04, -0.02, 0, 0.02, 0.04, 0.06], [-0.06, -0.03, 0, 0.03, 0.06, 0.09, 0.12]
    b.section(grid, 3, 0, "Change of the yearly contribution against today")
    grid.write_string(4, 0, "Material cost (rows), list price (columns)", b.head())
    for j, p in enumerate(prices):
        b.put(grid, 4, 1 + j, p, b.input("change"))
    grid.write_string(4, 8, "Price increase that covers the cost", b.head(True))
    grid.set_row(4, 44)
    rng = {
        k: P(v)
        for k, v in {
            "H": "H",
            "F": "F",
            "P": "P",
            "Q": "Q",
            "R": "R",
            "S": "S",
            "T": "T",
            "W": "W",
            "AD": "AD",
            "AE": "AE",
            "AG": "AG",
        }.items()
    }
    total_now = f"Simulator!$B${contribution}"
    all_price = (
        lambda p, m: simulator.simulate(base, by_family, {"price": p, "material": m})["total"]["contribution"]
        - now["contribution"]
    )
    for i, m in enumerate(costs):
        r, x = 5 + i, 6 + i
        b.put(grid, r, 0, m, b.input("change", align="left"))
        for j, p in enumerate(prices):
            ref = f"{L(1 + j)}$5"
            net_at = f"{rng['H']}*(1+{ref})*{rng['AD']}/{rng['W']}"
            formula = (
                f"=SUMPRODUCT(({net_at}/{rng['P']})^{rng['AG']}*(1+Plan_market),{net_at}-{rng['Q']}*(1+Plan_material+$A{x})-{rng['R']}*(1+Plan_conversion)-{rng['S']}*(1+Plan_overhead)*(1-{fixed})"
                f"-{rng['T']}*(1+Plan_freight)-{rng['H']}*(1+{ref})*{rng['AE']}/{rng['W']})-SUM({rng['S']})*(1+Plan_overhead)*{fixed}-{total_now}"
            )
            cell(grid, r, 1 + j, all_price(p, m), "usd", formula)
        cell(
            grid,
            r,
            8,
            now["material_cost"] * m / (now["net_sales"] - now["commission"]),
            "change",
            f"=SUM({rng['Q']})*$A{x}/(SUM({rng['P']})-SUM({P('U')}))",
        )
    area = f"B6:{L(len(prices))}{5 + len(costs)}"
    grid.conditional_format(
        area,
        {
            "type": "3_color_scale",
            "min_color": "#F2C4C9",
            "mid_color": "#FFFFFF",
            "max_color": "#A9DCD8",
            "mid_type": "num",
            "mid_value": 0,
        },
    )
    b.note(
        grid,
        6 + len(costs),
        0,
        "Last column: price increase that pays for the higher material cost if no customer leaves.",
    )
    c = b.chart(
        "line",
        "Change of the contribution by list price ($ million)",
        fmt="#,##0.0,,;-#,##0.0,,;0",
        size=(760, 320),
        cat_format="+0%;-0%;0%",
        x_title="Change of all list prices",
    )
    for i, color in ((2, TEAL), (4, ORANGE), (6, RED)):
        b.ranges(
            c,
            ["Price and cost", 5 + i, 0],
            ["Price and cost", 4, 1, 4, len(prices)],
            ["Price and cost", 5 + i, 1, 5 + i, len(prices)],
            color,
            line=True,
        )
    grid.insert_chart(
        f"A{9 + len(costs)}",
        c,
        {
            "object_position": 2,
            "description": "Change of the contribution by list price for three material cost levels",
        },
    )

    # price waterfall ------------------------------------------------------------------------------
    for j, h in enumerate([
        "Level",
        "Today",
        "Expected case",
        "Today, share of list",
        "Expected, share of list",
        "Change in points",
        "Today per unit",
        "Expected per unit",
    ]):
        fall.write_string(3, j, h, b.head(j > 0))
    fall.set_row(3, 32)
    want = results["Expected case"]["total"]
    for i, (key, label, sign) in enumerate(LINES[1:]):
        r, x, s = 4 + i, 5 + i, row_of[key]
        bold = {"bold": True, "bg_color": SOFT} if key in TOTALS else {}
        a_, z_ = sign * now[key], sign * want[key]
        cell(fall, r, 0, label, **bold)
        cell(fall, r, 1, a_, "usd", f"=Simulator!B{s}", font_color=LINK_GREEN, **bold)
        cell(fall, r, 2, z_, "usd", f"=Simulator!D{s}", font_color=LINK_GREEN, **bold)
        cell(fall, r, 3, a_ / now["gross_sales"], "pct", f"=B{x}/B$5", **bold)
        cell(fall, r, 4, z_ / want["gross_sales"], "pct", f"=C{x}/C$5", **bold)
        cell(fall, r, 5, (z_ / want["gross_sales"] - a_ / now["gross_sales"]) * 100, "pts", f"=(E{x}-D{x})*100", **bold)
        cell(fall, r, 6, a_ / now["units"], "usd2", f"=B{x}/Simulator!$B${row_of['units']}", **bold)
        cell(fall, r, 7, z_ / want["units"], "usd2", f"=C{x}/Simulator!$D${row_of['units']}", **bold)
    b.section(fall, 21, 0, "Waterfall of the expected case")
    items = [
        {
            "label": label,
            "kind": "total" if key in TOTALS else "step",
            "value": sign * want[key],
            "formula": f"=C{5 + i}",
        }
        for i, (key, label, sign) in enumerate(LINES[1:])
    ]
    b.waterfall(
        fall, "Price waterfall", "Expected case: from list sales to contribution", 22, 0, items, "K4", size=(940, 400)
    )
    fall.set_column(8, 8, 12, b.f())

    # rebate program -------------------------------------------------------------------------------
    partners, tiers = db.query("rebate_partners"), db.rows("SELECT * FROM core.rebate_tiers ORDER BY min_yearly_sales")
    program = simulator.rebate_program(partners, tiers)
    reb.set_row(4, 28)
    b.section(reb, 3, 0, "Your program")
    b.section(reb, 3, 4, "Today's program")
    for j, h in enumerate(["Tier", "Sales per year from", "Rebate rate"]):
        for left in (0, 4):
            reb.write_string(4, left + j, h, b.head(j > 0))
    for i, t in enumerate(tiers):
        for left, look_ in ((0, b.input), (4, b.f)):
            blue = {} if left == 0 else {"font_color": INPUT_BLUE, **line}
            reb.write_string(5 + i, left, t["tier"], b.f(**line))
            b.put(reb, 5 + i, left + 1, t["min_yearly_sales"], look_("usd", **blue))
            b.put(reb, 5 + i, left + 2, t["rebate_rate"], look_("pct", **blue))
    for i, (name, label, yours, kind) in enumerate((
        ("Bonus", "Growth bonus", 0.005, "pct"),
        ("Hurdle", "Bonus if growth is above", 0.05, "pct"),
        ("Rule", "Tier that counts", "Agreed tier", "text"),
    )):
        r = 10 + i
        for left, look_ in ((0, b.input), (4, b.f)):
            reb.merge_range(r, left, r, left + 1, label, b.f(**line))
            b.put(
                reb,
                r,
                left + 2,
                yours,
                look_(kind, align="right", **({} if left == 0 else {"font_color": INPUT_BLUE, **line})),
            )
            define(f"{'Rebate' if left == 0 else 'Today'}_{name.lower()}", "Rebate program", r, left + 2)
    reb.data_validation(
        12,
        2,
        12,
        2,
        {
            "validate": "list",
            "source": ["Agreed tier", "Reached tier"],
            "input_title": "Tier",
            "input_message": (
                "Agreed tier: a partner never gets more than its contract says. Reached tier: every partner gets the"
                " tier its sales reach."
            ),
        },
    )
    head, n = 24, len(partners)
    a0, z0 = head + 2, head + 1 + n
    column = lambda c: f"${c}${a0}:${c}${z0}"
    names = [t["tier"] for t in tiers]
    out = []
    for p in program["partners"]:
        up = names.index(p["reached_tier"]) + 1
        out.append(
            p | {
                "growth": p["sales"] / p["prior_sales"] - 1 if p["prior_sales"] else "new",
                "reached": p["reached_tier"],
                "yours": p["tier"],
                "your_rate": p["rate"],
                "your_cost": p["cost"],
                "now": p["cost"],
                "diff": 0.0,
                "gap": tiers[up]["min_yearly_sales"] - p["sales"] if up < len(tiers) else 0.0,
                "near": (
                    "Yes"
                    if up < len(tiers) and (tiers[up]["min_yearly_sales"] - p["sales"]) / p["sales"] <= 0.1
                    else ""
                ),
            }
        )
    tier_at = lambda x, col: f"MATCH(D{x},${col}$6:${col}$9,1)"
    used = lambda x, col, rule: (
        f'IF({rule}="Reached tier",{tier_at(x, col)},MIN({tier_at(x, col)},MATCH(C{x},$A$6:$A$9,0)))'
    )
    bonus = lambda x, side: f"{side}_bonus*(IF(E{x}>0,D{x}/E{x}-1,0)>{side}_hurdle)"
    r_cols = [
        Col("partner", "Distributor", "text", 34),
        Col("state", "State", "center", 17),
        Col("agreement_tier", "Agreed tier", "text", 13),
        Col("sales", "Sales, last four quarters", "usd", 15, total="sum"),
        Col("prior_sales", "Four quarters before", "usd", 15, total="sum"),
        Col("growth", "Growth", "change", 11, lambda x: f'=IF(E{x}>0,D{x}/E{x}-1,"new")', style={"align": "right"}),
        Col("reached", "Reached tier", "text", 13, lambda x: f"=INDEX($A$6:$A$9,{tier_at(x, 'B')})"),
        Col("yours", "Tier that counts", "text", 13, lambda x: f"=INDEX($A$6:$A$9,{used(x, 'B', 'Rebate_rule')})"),
        Col(
            "your_rate",
            "Rebate rate",
            "pct",
            10,
            lambda x: f"=INDEX($C$6:$C$9,{used(x, 'B', 'Rebate_rule')})+{bonus(x, 'Rebate')}",
        ),
        Col("your_cost", "Cost, your program", "usd", 13, lambda x: f"=D{x}*I{x}", "sum"),
        Col(
            "now",
            "Cost, today",
            "usd",
            13,
            lambda x: f"=D{x}*(INDEX($G$6:$G$9,{used(x, 'F', 'Today_rule')})+{bonus(x, 'Today')})",
            "sum",
        ),
        Col("diff", "Difference", "usd", 12, lambda x: f"=J{x}-K{x}", "sum"),
        Col(
            "gap",
            "Sales missing to the next tier",
            "usd",
            14,
            lambda x: f"=IF({tier_at(x, 'B')}=4,0,INDEX($B$6:$B$9,{tier_at(x, 'B')}+1)-D{x})",
        ),
        Col("near", "Within 10% of the next tier", "center", 13, lambda x: f'=IF(AND(M{x}>0,M{x}/D{x}<=0.1),"Yes","")'),
    ]
    b.table(reb, head, 0, r_cols, out, total="Total", filters=True)
    reb.set_column(3, 3, 17, b.f())
    b.good_bad(reb, f"L{a0}:L{z0}", good_up=False)
    b.status(reb, f"N{a0}:N{z0}", f"$N{a0}", ["Yes"], [], [])
    reb.set_row(15, 28)
    b.section(reb, 14, 0, "Result")
    for j, h in enumerate(["Tier", "Distributors", "Cost, your program", "Share of sales"]):
        reb.write_string(15, j, h, b.head(j > 0))
    for i, t in enumerate(program["tiers"]):
        r, x = 16 + i, 17 + i
        members = [p for p in program["partners"] if p["tier"] == t["tier"]]
        cell(reb, r, 0, t["tier"])
        cell(reb, r, 1, t["partners"], "num", f"=COUNTIF({column('H')},A{x})")
        cell(reb, r, 2, t["cost"], "usd", f"=SUMIFS({column('J')},{column('H')},A{x})")
        cell(
            reb,
            r,
            3,
            t["cost"] / sum(p["sales"] for p in members) if members else 0,
            "pct",
            f"=IF(B{x}=0,0,C{x}/SUMIFS({column('D')},{column('H')},A{x}))",
        )
    bold = {"bold": True, "top": 1, "top_color": NAVY, "bg_color": SOFT}
    for r, label, cost_, formula in (
        (20, "Your program", program["cost"], "=SUM(C17:C20)"),
        (21, "Today's program", program["cost"], f"=SUM({column('K')})"),
    ):
        reb.write_string(r, 0, label, b.f(**bold))
        b.put(reb, r, 1, n, b.f("num", **bold), f"=COUNTA({column('A')})")
        b.put(reb, r, 2, cost_, b.f("usd", **bold), formula)
        b.put(reb, r, 3, cost_ / program["sales"], b.f("pct2", **bold), f"=C{r + 1}/SUM({column('D')})")
    reb.write_string(22, 0, "Difference per year", b.f(bold=True))
    b.put(reb, 22, 2, 0.0, b.f("usd", bold=True), "=C21-C22")
    b.good_bad(reb, "C23", good_up=False)
    c = b.chart(
        "column", "Rebate cost by tier, your program ($ thousand)", fmt="#,##0,", legend=False, size=(620, 280), low=0
    )
    b.series(c, "Rebate program", "Cost", (16, 19), 0, 2, TEAL, gap=80, labels={"num_format": "#,##0,"})
    reb.insert_chart("I4", c, {"object_position": 2, "description": "Rebate cost by tier"})
    reb.freeze_panes(head + 1, 1)

    # rebate statements ----------------------------------------------------------------------------
    s_rows = db.query("rebate_statements")
    quarters = list(dict.fromkeys(r["quarter_start"] for r in s_rows))
    q_name = lambda d: f"Q{(dt.date.fromisoformat(d).month + 2) // 3} {d[:4]}"
    n = len(s_rows)
    top = 13
    a1, z1 = top + 2, top + 1 + n
    column = lambda c: f"${c}${a1}:${c}${z1}"
    mark = lambda r: (
        "Open"
        if r["status"] != "Paid"
        else "Overpaid" if r["paid"] - r["earned"] > 1 else "Underpaid" if r["paid"] - r["earned"] < -1 else "OK"
    )
    gap = lambda x, y: 0.0 if abs(x - y) < 0.5 else x - y  # cents from rounding
    for r in s_rows:
        r |= {
            "quarter": q_name(r["quarter_start"]),
            "accrual_gap": gap(r["accrued"], r["earned"]),
            "paid_gap": gap(r["paid"], r["earned"]) if r["status"] == "Paid" else 0.0,
            "mark": mark(r),
        }
    s_cols = [
        Col("quarter", "Quarter", "text", 14),
        Col("partner", "Partner", "text", 36),
        Col("partner_type", "Type", "text", 16),
        Col("agreement_tier", "Agreed tier", "text", 16),
        Col("earned_tier", "Reached tier", "text", 16),
        Col("eligible_sales", "Eligible sales", "usd", 15, total="sum"),
        Col("accrued", "Accrued", "usd", 13, total="sum"),
        Col("earned", "Earned", "usd", 13, total="sum"),
        Col("paid", "Paid", "usd", 13, total="sum"),
        Col("status", "Status", "text", 10),
        Col("accrual_gap", "Accrued less earned", "usd", 13, lambda x: f"=IF(ABS(G{x}-H{x})<0.5,0,G{x}-H{x})", "sum"),
        Col(
            "paid_gap",
            "Paid less earned",
            "usd",
            13,
            lambda x: f'=IF(OR(J{x}<>"Paid",ABS(I{x}-H{x})<0.5),0,I{x}-H{x})',
            "sum",
        ),
        Col(
            "mark",
            "Check",
            "text",
            12,
            lambda x: f'=IF(J{x}<>"Paid","Open",IF(L{x}>1,"Overpaid",IF(L{x}<-1,"Underpaid","OK")))',
        ),
    ]
    b.table(stm, top, 0, s_cols, s_rows, total="Total", filters=True)
    b.status(stm, f"M{a1}:M{z1}", f"$M{a1}", ["OK"], ["Underpaid", "Open"], ["Overpaid"])
    stm.set_row(4, 28)
    b.section(stm, 3, 0, "Per quarter")
    for j, h in enumerate([
        "Quarter",
        "Statements",
        "Eligible sales",
        "Accrued",
        "Earned",
        "Paid",
        "Paid less earned",
        "Overpaid statements",
    ]):
        stm.write_string(4, j, h, b.head(j > 0))
    for i, d in enumerate(quarters):
        r, x, mine = 5 + i, 6 + i, [s for s in s_rows if s["quarter_start"] == d]
        cell(stm, r, 0, q_name(d))
        cell(stm, r, 1, len(mine), "num", f"=COUNTIF({column('A')},$A{x})")
        for j, (c, k) in enumerate(
            (("F", "eligible_sales"), ("G", "accrued"), ("H", "earned"), ("I", "paid"), ("L", "paid_gap"))
        ):
            cell(stm, r, 2 + j, sum(s[k] for s in mine), "usd", f"=SUMIFS({column(c)},{column('A')},$A{x})")
        cell(
            stm,
            r,
            7,
            sum(s["mark"] == "Overpaid" for s in mine),
            "num",
            f'=COUNTIFS({column("A")},$A{x},{column("M")},"Overpaid")',
        )
    b.note(
        stm,
        11,
        0,
        "Filter the last column by Overpaid to see the statements to correct. The newest quarter is still open."
        " Differences below 50 cents come from rounding and count as zero.",
    )
    stm.freeze_panes(top + 1, 2)

    # customers ------------------------------------------------------------------------------------
    found = {c["customer_id"]: c for c in pricing.customer_prices(elastic)}
    raw = db.query("customer_prices")
    n, top = len(raw), 20
    a2, z2 = top + 2, top + 1 + n
    b.section(cus, 3, 0, "Rules")
    for i, (name, label, v, kind) in enumerate((
        ("Close_share", "Share of the discount gap to close", 0.5, "pct"),
        ("Largest_step", "Largest step in one year, points of list price", pricing.CUSTOMER_STEP, "pct"),
        ("Smallest_gap", "Ignore gaps below", 0.015, "pct"),
        ("Rush_share", "Share of extra rush freight to charge", 0.5, "pct"),
    )):
        cus.write_string(4 + i, 0, label, b.f(**line))
        b.put(cus, 4 + i, 1, v, b.input(kind))
        define(name, "Customers", 4 + i, 1)
    c_rows = []
    for r in raw:
        x = found[r["customer_id"]]
        c_rows.append(
            {
                k: r[k]
                for k in (
                    "customer_name",
                    "channel",
                    "state",
                    "main_family",
                    "gross_sales",
                    "net_sales",
                    "commission",
                    "contribution",
                    "discount_rate",
                    "peer_discount",
                    "freight_rate",
                    "peer_freight",
                    "rush_share",
                    "peer_count",
                )
            }
            | {
                "e": by_family[r["main_family"]]["estimate"],
                "gap": x["discount_gap"],
                "step": -x["discount_change"],
                "extra": max(r["freight_rate"] - 1.5 * r["peer_freight"], 0) * r["net_sales"],
                "effect": x["contribution_effect"],
                "action": x["action"],
            }
        )
    span = lambda c: f"${c}${a2}:${c}${z2}"
    c_cols = [
        Col("customer_name", "Customer", "text", 44),
        Col("channel", "Channel", "text", 22),
        Col("state", "State", "center", 9),
        Col("main_family", "Main family", "text", 26),
        Col("gross_sales", "List sales", "usd", 13),
        Col("net_sales", "Net sales", "usd", 13),
        Col("commission", "Commission", "usd", 12),
        Col("contribution", "Contribution", "usd", 13),
        Col("discount_rate", "Total discount", "pct", 10),
        Col("peer_discount", "Discount of similar customers", "pct", 12),
        Col("freight_rate", "Freight share", "pct", 10),
        Col("peer_freight", "Freight of similar customers", "pct", 12),
        Col("rush_share", "Rush orders", "pct", 10),
        Col(
            "e",
            "Elasticity",
            "num2",
            10,
            lambda x: f"=INDEX(Elasticity!$B${e_first}:$B${e_last},MATCH(D{x},Elasticity!$A${e_first}:$A${e_last},0))",
        ),
        Col("gap", "Discount gap", "change", 10, lambda x: f"=I{x}-J{x}"),
        Col(
            "step",
            "Reduce discount by",
            "pct",
            11,
            lambda x: f"=IF(O{x}>Smallest_gap,MAX(MIN(O{x}*Close_share,Largest_step),0),0)",
        ),
        Col("extra", "Extra freight", "usd", 11, lambda x: f"=MAX(K{x}-1.5*L{x},0)*F{x}"),
        Col(
            "effect",
            "Contribution a year",
            "usd",
            13,
            lambda x: f"=(F{x}-G{x})*((1+P{x}*E{x}/F{x})^(N{x}+1)-1)-(F{x}-G{x}-H{x})*((1+P{x}*E{x}/F{x})^N{x}-1)+Rush_share*Q{x}",
        ),
        Col(
            "action",
            "Suggestion",
            "text",
            44,
            lambda x: (
                f'=IF(AND(P{x}>0,Q{x}>0),"Reduce discount and charge for rush orders",IF(P{x}>0,"Reduce discount at the'
                f' next price review",IF(Q{x}>2000,"Charge for rush orders","Keep")))'
            ),
        ),
    ]
    b.table(cus, top, 0, c_cols, c_rows, filters=True)
    b.section(cus, 9, 0, "Look up a customer")
    best = max(c_rows, key=lambda r: r["effect"])
    cus.write_string(10, 0, "Customer (choose or type the name)", b.f(**line))
    cus.merge_range(10, 1, 10, 3, best["customer_name"], b.input(bold=True))
    cus.data_validation(
        10,
        1,
        10,
        1,
        {
            "validate": "list",
            "source": f"={span('A')}",
            "error_type": "warning",
            "error_message": "This name is not in the list below.",
        },
    )
    get = lambda c: f'=IFERROR(INDEX({span(c)},MATCH($B$11,{span("A")},0)),"not found")'
    for i, items in enumerate((
        ((0, "Channel", "B", "channel", "text"), (4, "Total discount", "I", "discount_rate", "pct")),
        ((0, "Main family", "D", "main_family", "text"), (4, "Similar customers", "J", "peer_discount", "pct")),
        ((0, "Net sales", "F", "net_sales", "usd"), (4, "Reduce discount by", "P", "step", "pct")),
        ((0, "Contribution", "H", "contribution", "usd"), (4, "Extra freight", "Q", "extra", "usd")),
        ((0, "Rush orders", "M", "rush_share", "pct"), (4, "Contribution a year", "R", "effect", "usd")),
    )):
        for left, label, col, key, kind in items:
            if left:
                cus.merge_range(11 + i, left, 11 + i, left + 1, label, b.f(**line))
            else:
                cell(cus, 11 + i, 0, label)
            cell(
                cus,
                11 + i,
                left + (2 if left else 1),
                best[key],
                kind,
                get(col),
                bold=True,
                align="right" if left else "left",
            )
    cell(cus, 16, 0, "Suggestion")
    cell(cus, 16, 1, best["action"], "text", get("S"), bold=True)
    b.section(cus, 3, 4, "Total of all suggestions")
    picks = [r for r in c_rows if r["action"] != "Keep"]
    for i, (label, v, kind, formula) in enumerate((
        ("Customers with a suggestion", len(picks), "num", f'=COUNTIF({span("S")},"<>Keep")'),
        ("Contribution a year", sum(r["effect"] for r in picks), "usd", f'=SUMIFS({span("R")},{span("S")},"<>Keep")'),
        (
            "of which lower discounts",
            sum(r["effect"] - 0.5 * r["extra"] for r in picks),
            "usd",
            f'=F6-Rush_share*SUMIFS({span("Q")},{span("S")},"<>Keep")',
        ),
    )):
        cus.write_string(4 + i, 4, label, b.f())
        b.put(cus, 4 + i, 6, v, b.f(kind, bold=True), formula.replace("F6", "G6"))
    b.status(
        cus,
        f"S{a2}:S{z2}",
        f"$S{a2}",
        [],
        [
            "Reduce discount and charge for rush orders",
            "Reduce discount at the next price review",
            "Charge for rush orders",
        ],
        [],
    )
    b.good_bad(cus, f"O{a2}:O{z2}", good_up=False)
    b.bars(cus, f"R{a2}:R{z2}")
    cus.freeze_panes(top + 1, 1)

    # data and pivot tables ------------------------------------------------------------------------
    cube = db.query("pivot_data")
    fields = [
        "Year",
        "Month",
        "Family",
        "Channel",
        "Region",
        "Units",
        "List sales",
        "Discounts",
        "Rebates",
        "Returns",
        "Net sales",
        "Gross profit",
        "Contribution",
    ]
    keys = ["units", "gross_sales", "discounts", "rebates", "returns", "net_sales", "gross_profit", "contribution"]
    table = [
        [
            int(r["month"][:4]),
            int(r["month"][5:7]),
            r["family"],
            r["channel"],
            r["region"],
            *(round(float(r[k]), 2) for k in keys),
        ]
        for r in cube
    ]
    for j, h in enumerate(fields):
        data.write_string(0, j, h, b.head(j > 4 or j < 2))
    for i, row in enumerate(table):
        for j, v in enumerate(row):
            data.write(i + 1, j, v, b.f("text" if j < 5 else "num"))
    for j, w in enumerate([8, 8, 27, 23, 12, 11, *[14] * 7]):
        data.set_column(j, j, w)
    data.freeze_panes(1, 0)
    data.autofilter(0, 0, len(table), len(fields) - 1)
    unique = lambda j: sorted({r[j] for r in table})
    span_of = lambda j: (min(r[j] for r in table), max(r[j] for r in table))
    defs = [
        Field("Year", unique(0)),
        Field("Month", unique(1)),
        Field("Family", unique(2)),
        Field("Channel", unique(3)),
        Field("Region", unique(4)),
        *(Field(fields[j], None, *span_of(j)) for j in range(5, 13)),
        Field("Gross margin", formula="'Gross profit'/'Net sales'"),
        Field("Contribution margin", formula="Contribution/'Net sales'"),
        Field("Price realization", formula="'Net sales'/'List sales'"),
    ]
    years = unique(0)
    strong = {"bold": True, "bg_color": SOFT}
    total_of = lambda rows_, j: sum(r[j] for r in rows_)
    # sales pivot: page filters in rows 4 and 5, table from row 7
    for r, name in ((3, "Channel"), (4, "Region")):
        pv1.write_string(r, 0, name, b.f(bold=True))
        pv1.write_string(r, 1, "(All)", b.f())
    pv1.write_string(6, 0, "Net sales, $", b.f(**strong))
    pv1.write_string(6, 1, "Year", b.f(**strong))
    for j in range(2, len(years) + 2):
        pv1.write_blank(6, j, None, b.f(**strong))
    pv1.write_string(7, 0, "Family", b.f(**strong))
    for j, y in enumerate([*years, "Grand Total"]):
        b.put(pv1, 7, 1 + j, y, b.f("year" if isinstance(y, int) else "text", align="right", **strong))
    families = unique(2)
    for i, f in enumerate([*families, "Grand Total"]):
        fmt = strong if f == "Grand Total" else {}
        mine = [r for r in table if f in (r[2], "Grand Total")]
        pv1.write_string(8 + i, 0, f, b.f(**fmt))
        for j, y in enumerate([*years, None]):
            b.put(pv1, 8 + i, 1 + j, total_of([r for r in mine if y in (r[0], None)], 10), b.f("num", **fmt))
    c = b.chart("column", "Net sales by year ($ million)", subtype="stacked", fmt="#,##0,,", size=(760, 330), low=0)
    by_size = sorted(families, key=lambda f: -total_of([r for r in table if r[2] == f], 10))
    palette = [[TEAL, BLUE, ORANGE, PURPLE, RED, "#7F8FA6", NAVY][by_size.index(f)] for f in families]
    for i in range(len(families)):
        b.ranges(
            c,
            ["Pivot sales", 8 + i, 0],
            ["Pivot sales", 7, 1, 7, len(years)],
            ["Pivot sales", 8 + i, 1, 8 + i, len(years)],
            palette[i],
            gap=60,
            overlap=100,
        )
    pv1.insert_chart(f"A{11 + len(families)}", c, {"object_position": 2, "description": "Net sales by year and family"})
    b.note(pv1, 9 + len(families) + 19, 0, f"{years[-1]} ends in {period.end:%B}.")
    # margin pivot
    for r, name in ((3, "Year"), (4, "Family"), (5, "Region")):
        pv2.write_string(r, 0, name, b.f(bold=True))
        pv2.write_string(r, 1, "(All)", b.f())
    shown = [
        ("Net sales", "Net sales, $", 3),
        ("Contribution", "Contribution, $", 3),
        ("Gross margin", "Gross margin, %", 10),
        ("Contribution margin", "Contribution margin, %", 10),
        ("Price realization", "Price realization, %", 10),
    ]
    pv2.write_string(7, 0, "Channel", b.f(**strong))
    for j, (_, caption, _) in enumerate(shown):
        pv2.write_string(7, 1 + j, caption, b.f(align="right", **strong))
    channels = unique(3)
    for i, ch in enumerate([*channels, "Grand Total"]):
        fmt = strong if ch == "Grand Total" else {}
        mine = [r for r in table if ch in (r[3], "Grand Total")]
        ns, cb, gp, ls = (total_of(mine, j) for j in (10, 12, 11, 6))
        pv2.write_string(8 + i, 0, ch, b.f(**fmt))
        for j, (v, kind) in enumerate(
            ((ns, "num"), (cb, "num"), (gp / ns, "pct2"), (cb / ns, "pct2"), (ns / ls, "pct2"))
        ):
            b.put(pv2, 8 + i, 1 + j, v, b.f(kind, **fmt))

    # notes ----------------------------------------------------------------------------------------
    start = f"{period.start.year}*100+{period.start.month}"
    b.section(notes, 2, 0, "Checks")
    d_col = lambda j: f"Data!${L(j)}$2:${L(j)}${len(table) + 1}"
    checks = [
        (
            "Net sales of the products equal the data sheet for the same 12 months",
            f'=IF(ABS(SUMPRODUCT(({d_col(0)}*100+{d_col(1)}>={start})*{d_col(10)})-SUM({P("P")}))<1,"OK","Check")',
        ),
        (
            "Contribution of the products equals the data sheet for the same 12 months",
            f'=IF(ABS(SUMPRODUCT(({d_col(0)}*100+{d_col(1)}>={start})*{d_col(12)})-SUM({P("V")}))<1,"OK","Check")',
        ),
        (
            "Contribution on the sheet Simulator equals the sum of the products",
            f'=IF(ABS(Simulator!$D${contribution}-SUM({P("AM")}))<1,"OK","Check")',
        ),
        (
            "PivotTable total equals the data sheet (after filters are removed)",
            f'=IF(ABS(\'Pivot sales\'!${L(1 + len(years))}${9 + len(families)}-SUM({d_col(10)}))<1,"OK","Check")',
        ),
    ]
    for i, (label, formula) in enumerate(checks):
        notes.write_string(3 + i, 0, label, b.f(text_wrap=True, **line))
        b.put(notes, 3 + i, 1, "OK", b.f(bold=True, **line), formula)
        notes.set_row(3 + i, 28)
    b.status(notes, f"B4:B{3 + len(checks)}", "$B4", ["OK"], [], ["Check"])
    b.section(notes, 8, 0, "Rules of the calculation")
    text = [
        (
            "Volume",
            "Units change with the net price: (new net price / old net price) ^ elasticity x (1 + market change).",
        ),
        (
            "Discounts",
            (
                "Standard discounts keep their share of list sales plus your points. Special discounts keep their share"
                " less the stopped leakage."
            ),
        ),
        (
            "Rebates, cash discounts, returns, commission",
            "Keep their share of invoiced sales; rebates also get your points.",
        ),
        (
            "Costs",
            (
                "Unit costs change by the percentages of the plan. Plant overhead follows the volume unless you choose"
                " Yes in cell B16 of the sheet Simulator."
            ),
        ),
        (
            "Recommended prices",
            (
                "Products marked Raise or Catch up. Together they are worth"
                f" {usd(sum(a['contribution_effect'] for a in actions.values() if a['decision'] in ('Raise', 'Catch up')))}"
                " of contribution a year if customers react as measured."
            ),
        ),
        (
            "Rebate program",
            (
                "Today's contracts pay the lower of the agreed tier and the tier the sales reach, plus a bonus for"
                " growth. The model works with yearly sales; real statements are quarterly."
            ),
        ),
        ("PivotTables", "Right-click a table and choose Refresh after you change the sheet Data."),
        *DEFINITIONS,
        ("Trademarks", DISCLAIMER),
    ]
    for i, (label, words) in enumerate(text):
        notes.write_string(9 + i, 0, label, b.f(bold=True, valign="top", **line))
        notes.write_string(9 + i, 1, words, b.f("wrap", **line))
        notes.set_row(9 + i, 28 if len(words) > 105 else 16)
    main.activate()
    return add(
        b.save(),
        "Data",
        defs,
        table,
        [
            Pivot(
                "Pivot sales",
                "Net sales by family and year",
                6,
                0,
                "Family",
                [("Net sales", "Net sales, $", 3)],
                "Year",
                ["Channel", "Region"],
            ),
            Pivot("Pivot margin", "Margins by channel", 7, 0, "Channel", shown, None, ["Year", "Family", "Region"]),
        ],
    )
