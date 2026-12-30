"""Business case of the hypothetical WeatherIQ EcoShield wrap as PDF, from the need to the investment decision.

The numbers come from `analytics.ecoshield`, the plan from `data/reference/launch.json` and the progress from the launch tracker.
"""

from __future__ import annotations

import datetime as dt

from ..analytics import ecoshield as eco, launch, market_view
from ..text import listing, number, pct, plural, usd, word
from . import figures as fg, style as st
from .executive import _tone, day
from .pages import WIDTH, Report

DEPARTMENTS = {
    "Product Marketing": "Product Mktg.",
    "R&D": "R&D",
    "Manufacturing": "Manuf.",
    "Supply Chain": "Supply Chain",
    "Finance": "Finance",
    "Pricing": "Pricing",
    "Sales": "Sales",
    "Technical Service": "Tech. Service",
    "Legal & Regulatory": "Legal",
    "Marketing Communications": "Mktg. Comm.",
}


def money(v: float) -> str:
    """Thousands with parentheses for negative values, as in a finance table."""
    k = round(v / 1000)
    return "-" if k == 0 else f"({abs(k):,})" if k < 0 else f"{k:,}"


def given(v: float, unit: str) -> str:
    return usd(v) if unit == "$" else pct(v, digits=0)


def funnel(case: dict) -> list[dict]:
    """From all new walls to EcoShield, by year. Same formulas as the financial model."""
    f, a, base = case["inputs"]["fixed"], case["base"]["assumptions"], case["base"]
    out = []
    for t, y in enumerate(base["years"][1:], 1):
        walls = base["addressable_sqft"] * (1 + a["market_growth"]) ** t * f["waste"]
        green = walls * f["green_spec_share"][t - 1]
        ours = green * f["capture"][t - 1] * a["volume_factor"]
        out.append({
            "year": y["year"],
            "walls": walls,
            "green_share": f["green_spec_share"][t - 1],
            "green": green,
            "capture": f["capture"][t - 1],
            "ours": ours,
            "rolls": ours / f["roll_sqft"],
            "net_sales": y["net_sales"],
        })
    return out


def volume_needed(facts: dict, premium: float) -> float:
    """Share of the planned volume at which the net present value is zero, for one price premium."""
    low, high = 0.2, 3.0
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (
            (low, mid)
            if eco.evaluate(facts, {"price_premium": premium, "volume_factor": mid})["npv"] >= 0
            else (mid, high)
        )
    return (low + high) / 2


def build() -> bytes:
    case, plan, tasks, today = eco.business_case(), launch.plan(), launch.tasks(), dt.date.today()
    base, facts, inputs, zero, cases = case["base"], case["facts"], case["inputs"], case["npv_zero"], case["scenarios"]
    a, fixed, years, last = base["assumptions"], inputs["fixed"], base["years"], base["years"][-1]
    when = {t["task_id"]: t["due"] for t in tasks}
    gates = [g | {"due": when[g["task"]]} for g in plan["gates"]]
    first_sale = next(t["due"] for t in tasks if t["task"] == "First sales")
    invest = sorted(
        (s for s in market_view.states() if s["position"].startswith("Invest")), key=lambda s: -s["headroom_usd"]
    )[: launch.FOCUS_STATES]
    shelf = {r["product"]: r for r in market_view.shelf()}
    spec = {r["product"]: r for r in market_view.specs()}
    home = shelf["Tyvek HomeWrap"]["median"]
    eco_shelf = home * (1 + a["price_premium"])
    drain = sorted(r["median"] for r in shelf.values() if r["category"] == "Drainable wrap")
    low_cash = min(sum(y["cash_flow"] for y in years[: i + 1]) for i in range(len(years)))
    reach = next((y["year"] for y in years if y["rolls"] >= base["break_even_rolls"]), None)
    early, capital = fixed["development_phase_gate"], a["capex"]
    r = Report(
        "WeatherIQ EcoShield business case",
        f"A mechanically attached building wrap with recycled content. Investment proposal, prepared {day(today)}.",
        footer="Hypothetical product. Planning example with synthetic prices and costs. Not a DuPont project or plan.",
        running="WeatherIQ EcoShield business case",
        subject=inputs["note"],
    )

    # 1 recommendation -----------------------------------------------------------------------------
    r.p(
        f"**Recommendation: go to the next gate, with conditions.** Spend {usd(early)} on prototypes and trials now."
        f" Release {usd(capital)} for the line conversion on {day(gates[1]['due'])}, and only if dealers accept the"
        " premium and the home trial shows equal installation time.",
        style="lead",
    )
    r.kpis([
        (
            "Net present value",
            usd(base["npv"]),
            [(f"at {pct(a['discount_rate'], digits=0)}, five years of sales", "neutral")],
        ),
        ("Internal rate of return", pct(base["irr"]), [(f"required: {pct(a['discount_rate'], digits=0)}", "neutral")]),
        ("Payback", f"{base['payback_years']:.1f} years", [(f"from the start of {years[0]['year']}", "neutral")]),
        ("Investment", usd(base["investment"]), [("line, development, launch", "neutral")]),
    ])
    r.h2("Why it is worth a test")
    r.bullets([
        (
            "**A clear need.** Builders in green-building programs need points at low cost. Recycled content in the"
            " wrap gives them points without a new wall system."
        ),
        (
            "**Low risk for the crew.** Same fasteners, tape and flashing as standard wrap. No training, no new tools,"
            " no new sequence."
        ),
        (
            f"**Room on the shelf.** Drainable wraps sell for {pct(drain[0] / home - 1, digits=0)} to"
            f" {pct(drain[-1] / home - 1, digits=0)} more than HomeWrap. EcoShield asks for"
            f" {pct(a['price_premium'], digits=0)} more."
        ),
        (
            f"**A fair return.** Net sales grow to {usd(last['net_sales'])} in {last['year']}. The project earns back"
            f" its investment and {pct(base['roi'], digits=0)} on top, after the loss of own HomeWrap sales."
        ),
    ])
    r.table(
        [
            ["What must be true", "Plan", "Value is zero at", "How we find out before the capital is spent"],
            [
                "Dealers accept a higher list price",
                f"{pct(a['price_premium'], digits=0)} premium",
                pct(zero["price_premium"]),
                "Price test with dealers",
            ],
            [
                "The planned volume is reached",
                f"{number(round(last['rolls'], -2))} rolls in {last['year']}",
                f"{pct(zero['volume_factor'], digits=0)} of plan",
                "Installer trial, orders of the pilot dealers",
            ],
            [
                "EcoShield mostly wins new customers",
                f"{pct(a['cannibalization'], digits=0)} from own wraps",
                pct(zero["cannibalization"], digits=0),
                "Dealer price test and pilot orders",
            ],
        ],
        [0.28, 0.22, 0.17, 0.33],
        title="Three conditions carry the case",
    )
    r.callout(
        "Read this first",
        "EcoShield is an invented product. The number of permitted homes and the shelf prices are real public data. All"
        " other inputs are planning assumptions; the list of assumptions is on the last page. The case shows a method,"
        " not a DuPont plan.",
        "warn",
    )

    # 2 market -------------------------------------------------------------------------------------
    steps = funnel(case)
    end = steps[-1]
    r.h1("1. Market opportunity", new_page=True)
    homes = facts["units_1"] + facts["units_2to4"] + facts["units_5plus"]
    r.p(
        f"In the last 12 months, {number(homes)} homes were permitted in the United States: {number(facts['units_1'])}"
        f" single-family homes, {number(facts['units_2to4'])} in buildings with two to four units and"
        f" {number(facts['units_5plus'])} in larger buildings (US Census Bureau). With"
        f" {number(fixed['wall_area_single_family'])}, {number(fixed['wall_area_2to4'])} and"
        f" {number(fixed['wall_area_5plus'])} square feet of outside wall per home, this is a need of"
        f" {base['addressable_sqft'] / 1e9:.2f} billion square feet a year, before cutting waste."
    )
    r.p(
        "EcoShield does not aim at all of it. It aims at homes that are built to a green-building program. We assume"
        f" that their share grows from {pct(steps[0]['green_share'], digits=0)} to {pct(end['green_share'], digits=0)}"
        f" and that EcoShield wins {pct(steps[0]['capture'], digits=0)} of them in the first year and"
        f" {pct(end['capture'], digits=0)} in the fifth. That is {pct(end['ours'] / end['walls'])} of all new walls in"
        f" {end['year']}."
    )
    million = lambda v: f"{v / 1e6:,.0f}"
    r.table(
        [
            ["Million square feet a year", *[str(s["year"]) for s in steps]],
            ["All new outside walls, with waste", *[million(s["walls"]) for s in steps]],
            ["Share in green-building programs", *[pct(s["green_share"]) for s in steps]],
            ["Walls in green-building programs", *[million(s["green"]) for s in steps]],
            ["Share won by EcoShield", *[pct(s["capture"], digits=0) for s in steps]],
            ["EcoShield", *[million(s["ours"]) for s in steps]],
            ["EcoShield, rolls of 1,350 sq ft", *[number(round(s["rolls"], -2)) for s in steps]],
            ["Net sales, $ thousand", *[money(s["net_sales"]) for s in steps]],
        ],
        [0.36, *[0.128] * 5],
        title="From all new walls to EcoShield",
        right=(1, 2, 3, 4, 5),
        note="Waste: 10%. Growth of new construction: 1% a year. Rounded to hundreds of rolls.",
    )
    r.figure(
        f"Size of each step in {end['year']}, million square feet",
        fg.bars(
            WIDTH * 0.9,
            [
                {"label": n, "value": v, "text": million(v), "color": c}
                for n, v, c in (
                    ("All new walls", end["walls"], st.MUTED),
                    ("Green-building programs", end["green"], st.BLUE),
                    ("EcoShield", end["ours"], st.TEAL),
                )
            ],
            row=21,
        ),
    )
    r.h2("Where to start")
    r.p(
        f"The first {word(len(invest)).lower()} states are {listing([s['state_name'] for s in invest])}. They have a"
        " strong construction market, but we sell little for each home built there. A new product opens the door to"
        " new dealers, and it replaces fewer of our own rolls than in states where HomeWrap is already strong."
    )
    r.table(
        [
            ["State", "Homes permitted, 12 months", "Growth", "Own sales per permit (1.00 = average)", "Distributors"],
            *(
                [
                    s["state_name"],
                    number(s["permits_12m"]),
                    pct(s["permit_growth"], True),
                    f"{s['penetration_index']:.2f}",
                    str(s["distributors"]),
                ]
                for s in invest
            ),
        ],
        [0.22, 0.23, 0.13, 0.28, 0.14],
        right=(1, 2, 3, 4),
        tones={(i + 1, 2): _tone(s["permit_growth"]) for i, s in enumerate(invest)},
        note="Permits are real. Own sales and distributors are synthetic.",
    )

    # 3 customers ----------------------------------------------------------------------------------
    r.h1("2. Target customers", new_page=True)
    r.p(
        "We do not sell to every builder. The order below follows two questions: does the customer get a real advantage"
        " from recycled content, and can we reach many homes through few decision makers?"
    )
    who = sorted(plan["segments"], key=lambda s: s["priority"] or 9)
    r.table(
        [
            ["Priority", "Segment", "What they need", "Why this segment", "Channel"],
            *(
                [
                    str(s["priority"]) if s["priority"] else "No",
                    s["name"],
                    s["need"],
                    s["why"],
                    s["channel"] if s["priority"] else "-",
                ]
                for s in who
            ),
        ],
        [0.09, 0.24, 0.25, 0.26, 0.16],
        bold=(1,),
    )
    r.h1("3. Positioning")
    r.callout("Positioning statement", plan["positioning"], "brand")
    r.table(
        [
            ["Audience", "Message", "Proof we need"],
            *([m["audience"], m["message"], m["proof"]] for m in plan["messages"]),
        ],
        [0.2, 0.38, 0.42],
        title="Messages and proof",
    )
    r.h1("4. Competitors and price room", new_page=True)
    r.p(
        f"EcoShield would stand on the shelf at about ${eco_shelf:.2f} per square foot: the median HomeWrap price of"
        f" ${home:.3f} plus {pct(a['price_premium'], digits=0)}. That is above the basic wraps and below the drainable"
        " wraps, which already prove that builders pay more for a wrap with an extra function."
    )
    names = {
        "Barricade Wrap": "Barricade Wrap",
        "BenWrap (FlatWrap HP)": "Benjamin Obdyke BenWrap",
        "Tyvek HomeWrap": "Tyvek HomeWrap",
        "WeatherSmart": "Henry WeatherSmart",
        "Tyvek DrainWrap": "Tyvek DrainWrap",
        "HydroGap": "Benjamin Obdyke HydroGap",
        "PlyDry Woven": "Henry PlyDry Woven",
    }
    bars = [
        {
            "label": n,
            "value": shelf[p]["median"],
            "text": f"${shelf[p]['median']:.3f}",
            "color": st.BLUE if shelf[p]["own"] else st.MUTED,
        }
        for p, n in names.items()
        if p in shelf
    ] + [{"label": "EcoShield (planned)", "value": eco_shelf, "text": f"${eco_shelf:.3f}", "color": st.TEAL}]
    r.figure(
        "Shelf price per square foot",
        fg.bars(WIDTH * 0.9, sorted(bars, key=lambda x: x["value"]), row=16),
        "Teal: EcoShield. Blue: DuPont. Gray: other brands. Median of the public listings,"
        f" {market_view.prices_read():%B %Y}.",
    )
    r.table(
        [
            ["Alternative", "What the customer gets", "What EcoShield must show"],
            [
                "Standard wrap (HomeWrap, BenWrap, Barricade)",
                (
                    f"The lowest price for a proven product. HomeWrap: {spec['Tyvek HomeWrap']['perms']:.0f} perms,"
                    f" {spec['Tyvek HomeWrap']['uv_days']} days UV limit"
                ),
                "Same crew time, same water and air values, plus documented recycled content",
            ],
            [
                "Drainable wrap (DrainWrap, HydroGap)",
                f"Faster drainage behind siding and stucco, ${drain[0]:.2f} to ${drain[-1]:.2f}",
                "Lower price, and points that drainage does not give",
            ],
            [
                "Integrated sheathing (ZIP System)",
                f"Panel and barrier in one step, {spec['ZIP System 7/16 wall sheathing']['warranty'].lower()} warranty",
                "Works with the panels and crews the builder already has",
            ],
        ],
        [0.27, 0.38, 0.35],
    )
    r.small(
        "Recycled content was not part of our comparison of public data sheets. The competitor and claims scan (task 3"
        " of the plan) has to show whether another brand already makes this claim."
    )

    # 4 go to market -------------------------------------------------------------------------------
    r.h1("5. Go-to-market", new_page=True)
    r.table(
        [
            ["Stage", "When", "What we do", "Goal"],
            *([s["stage"], s["when"], s["what"], s["goal"]] for s in plan["go_to_market"]),
        ],
        [0.14, 0.15, 0.42, 0.29],
    )
    r.h1("6. Pricing")
    r.bullets(plan["pricing"])
    lost = a["cannibalization"] * facts["unit_contribution"]
    selling = base["net_price"] * facts["selling_rate"]
    own = base["net_price"] - selling - base["unit_cost"]
    r.figure(
        "Price and profit of one roll",
        fg.cascade(
            WIDTH * 0.92,
            [
                {"label": "List price", "kind": "total", "value": base["list_price"]},
                {
                    "label": "Discounts, rebates, returns",
                    "kind": "step",
                    "value": base["net_price"] - base["list_price"],
                },
                {"label": "Net price", "kind": "total", "value": base["net_price"]},
                {"label": "Freight and commission", "kind": "step", "value": -selling},
                {"label": "Unit cost", "kind": "step", "value": -base["unit_cost"]},
                {"label": "Contribution", "kind": "total", "value": own},
                {"label": "Lost HomeWrap contribution", "kind": "step", "value": -lost},
                {"label": "Contribution after lost sales", "kind": "total", "value": base["unit_contribution"]},
            ],
            lambda v, kind: f"${v:,.2f}" if kind == "total" else f"-${abs(v):,.2f}",
            row=16,
        ),
        "Roll of 9 ft x 150 ft at today's prices. Discounts, freight and commission as for HomeWrap"
        f" ({pct(facts['realization'])} of the list price is left after discounts)."
        f" {pct(a['cannibalization'], digits=0)} of the rolls replace a HomeWrap roll.",
    )
    r.h1("7. Launch campaign")
    total = sum(fixed["marketing"][:3])
    r.p(
        f"The campaign budget is {usd(total)} from {years[0]['year']} to {years[2]['year']}:"
        f" {usd(fixed['marketing'][0])}, {usd(fixed['marketing'][1])} and {usd(fixed['marketing'][2])}. More than half"
        " goes to trials and training, because crews trust what they have installed. Each tactic has one measure, and"
        " money moves to the tactics that reach it."
    )
    r.table(
        [
            ["Tactic", "Share", "Budget", "Measured by"],
            *(
                [c["tactic"], pct(c["share"], digits=0), usd(c["share"] * total), c["measure"]]
                for c in plan["campaign"]
            ),
        ],
        [0.34, 0.1, 0.14, 0.42],
        right=(1, 2),
    )

    # 5 finance ------------------------------------------------------------------------------------
    r.h1("8. Five-year financial plan", new_page=True)
    r.p(
        f"The model starts with the build year {years[0]['year']}. Net sales reach {usd(last['net_sales'])} in"
        f" {last['year']}. The operating profit is positive from"
        f" {next(y['year'] for y in years if y['operating_profit'] > 0)} on. The largest cash need is {usd(-low_cash)}."
        " The same model is available as an Excel workbook with live formulas."
    )
    show = {
        "volume_factor": "Sales volume against plan",
        "price_premium": "List price premium",
        "unit_cost_premium": "Unit cost premium",
        "cannibalization": "Share taken from own wraps",
        "market_growth": "Growth of new construction",
    }
    lines = [
        ("Rolls", "rolls", 1),
        ("Net sales", "net_sales", 1),
        ("Contribution before lost sales", "contribution", 1),
        ("Lost contribution of own wraps", "cannibalized", -1),
        ("Launch marketing", "marketing", -1),
        ("Team", "team", -1),
        ("Development", "development", -1),
        ("Depreciation", "depreciation", -1),
        ("Operating profit", "operating_profit", 1),
        ("Tax", "tax", -1),
        ("Depreciation added back", "depreciation", 1),
        ("Working capital", "working_capital", -1),
        ("Capital", "capex", -1),
        ("Free cash flow", "cash_flow", 1),
    ]
    table, tones, run = [["$ thousand", *[f"{y['year']}" for y in years]]], {}, 0.0
    for i, (label, key, sign) in enumerate(lines):
        table.append([
            label,
            *[
                (number(round(y[key], -1)) if y[key] else "-") if key == "rolls" else money(sign * y[key])
                for y in years
            ],
        ])
        if key in ("operating_profit", "cash_flow"):
            tones |= {(i + 1, j + 1): _tone(y[key]) for j, y in enumerate(years)}
    totals = []
    for y in years:
        run += y["cash_flow"]
        totals.append(run)
    table.append(["Running total of cash", *[money(v) for v in totals]])
    r.table(
        table,
        [0.34, *[0.11] * 6],
        right=(1, 2, 3, 4, 5, 6),
        tones=tones,
        total=True,
        note=(
            f"Tax {pct(fixed['tax_rate'], digits=0)}. Depreciation over {fixed['depreciation_years']} years. Working"
            f" capital {pct(fixed['working_capital_share'], digits=0)} of net sales, released in the last year."
            " Negative tax means a tax saving in other parts of the company. Rolls are not in thousands."
        ),
    )
    half = (WIDTH - 16) / 2
    short = lambda v: f"{v:g}"
    r.side(
        [
            ("h2", "Free cash flow, $ million"),
            fg.columns(
                half,
                140,
                [str(y["year"]) for y in years],
                [
                    ("Per year", [y["cash_flow"] / 1e6 for y in years], st.TEAL),
                    ("Running total", [v / 1e6 for v in totals], st.BLUE),
                ],
                short,
            ),
        ],
        [
            ("h2", "Rolls sold, thousand"),
            fg.columns(
                half,
                140,
                [str(y["year"]) for y in years[1:]],
                [("Rolls", [y["rolls"] / 1e3 for y in years[1:]], st.TEAL)],
                short,
                labels=True,
                value_text=lambda v: f"{v:.0f}",
            ),
        ],
    )
    r.p(
        f"**Break-even.** {number(round(base['break_even_rolls'], -2))} rolls a year cover the yearly cost of team,"
        f" marketing and depreciation in {last['year']}. "
        + (f"The plan passes this number in {reach}." if reach else "The plan does not reach this number.")
    )

    r.h1("9. Investment and return", new_page=True)
    r.p(
        "Money is released in steps. Each gate can stop the project, so a wrong assumption costs a trial, not a"
        " production line."
    )
    items, spent, table = launch.budget(inputs), 0.0, [["Item", "Released at", "Date", "Amount", "Running total"]]
    for x in items:
        spent += x["amount"]
        table.append([x["item"], gates[x["gate"]]["name"], day(gates[x["gate"]]["due"]), usd(x["amount"]), usd(spent)])
    r.table(
        table,
        [0.34, 0.26, 0.16, 0.12, 0.12],
        right=(3, 4),
        note=(
            f"The investment of {usd(base['investment'])} is the money before the first sale: development, line and"
            " launch preparation. Marketing after the first sale is paid from the yearly result."
        ),
    )
    look = lambda name: cases[name]
    order = ("Worst case", "Expected case", "Best case")
    row = lambda label, f: [label, *[f(look(n)) for n in order]]
    pay = lambda c: f"{c['payback_years']:.1f} years" if c["payback_years"] else "not in five years"
    r.table(
        [
            ["", *order],
            row("Net present value", lambda c: usd(c["npv"])),
            row("Internal rate of return", lambda c: pct(c["irr"])),
            row("Payback", pay),
            row("Return on investment", lambda c: pct(c["roi"], digits=0)),
            row(f"Net sales in {last['year']}", lambda c: usd(c["years"][-1]["net_sales"])),
            row("Sales volume against plan", lambda c: pct(c["assumptions"]["volume_factor"], digits=0)),
            row("List price premium", lambda c: pct(c["assumptions"]["price_premium"], digits=0)),
            row("Unit cost premium", lambda c: pct(c["assumptions"]["unit_cost_premium"], digits=0)),
            row("Taken from own wraps", lambda c: pct(c["assumptions"]["cannibalization"], digits=0)),
            row("Growth of new construction", lambda c: pct(c["assumptions"]["market_growth"], digits=0)),
        ],
        [0.34, 0.22, 0.22, 0.22],
        title="Three scenarios",
        right=(1, 2, 3),
        tones={(1, j + 1): _tone(look(n)["npv"]) for j, n in enumerate(order)},
        note=(
            "Return on investment: sum of all free cash flows divided by the investment. The worst case combines five"
            " bad values at the same time."
        ),
    )
    worst = look("Worst case")
    r.p(
        f"**The worst case loses {usd(-worst['npv'])}.** Most of it is the line conversion. The three tests before"
        f" {day(gates[1]['due'])} are there to see these values early. If the project stops at Gate 2, the loss is"
        f" {usd(early)} before tax."
    )
    r.h1("10. Sensitivity", new_page=True)
    first, second = case["tornado"][:2]
    r.p(
        "The bars show the net present value when one assumption moves to a bad or a good value and all others stay."
        f" {show.get(first['name'], first['label'])} and {show.get(second['name'], second['label']).lower()} matter"
        " most, so the tests before Gate 2 measure exactly these two."
    )
    r.figure(
        "Net present value when one assumption changes",
        fg.tornado(
            WIDTH,
            [
                {
                    "label": show.get(t["name"], t["label"]),
                    "low": t["npv_low"],
                    "high": t["npv_high"],
                    "low_text": given(t["low_input"], t["unit"]),
                    "high_text": given(t["high_input"], t["unit"]),
                }
                for t in case["tornado"]
            ],
            base["npv"],
            usd,
            row=20,
        ),
        "Red: unfavorable value. Teal: favorable value. The small number is the value of the assumption.",
    )

    premiums, volumes = (0.04, 0.08, 0.12, 0.16, 0.2), (0.7, 0.8, 0.9, 1.0, 1.1, 1.25)
    grid = [[eco.evaluate(facts, {"price_premium": p, "volume_factor": v})["npv"] for v in volumes] for p in premiums]
    r.table(
        [
            ["Price premium", *[f"Volume {pct(v, digits=0)}" for v in volumes]],
            *([pct(p, digits=0), *[usd(x) for x in row_]] for p, row_ in zip(premiums, grid)),
        ],
        [0.16, *[0.14] * 6],
        title="Net present value by price premium and sales volume",
        right=tuple(range(1, 7)),
        fills={
            (i + 1, j + 1): st.GOOD_SOFT if x >= 0 else st.BAD_SOFT
            for i, row_ in enumerate(grid)
            for j, x in enumerate(row_)
        },
        note=(
            f"Green: the project earns more than {pct(a['discount_rate'], digits=0)} a year. Red: it earns less. The"
            f" plan is {pct(a['price_premium'], digits=0)} premium and 100% of the volume."
        ),
    )
    r.p(
        "**How to read the table.** A lower premium can be right if it brings much more volume. At"
        f" {pct(.12, digits=0)} premium the project needs about {pct(volume_needed(facts, .12), digits=0)} of the"
        f" planned volume to earn the required return, at {pct(.2, digits=0)} premium about"
        f" {pct(volume_needed(facts, .2), digits=0)}. The dealer price test should therefore ask for quantity at three"
        " prices, not only for a yes or a no."
    )

    # 6 plan ---------------------------------------------------------------------------------------
    r.h1("11. Launch roadmap", new_page=True)
    done, target = launch.completed(tasks), launch.should_be(tasks, today)
    r.p(
        f"The plan has {len(tasks)} tasks in five phases. The first sale is planned for {day(first_sale)}. {pct(done)}"
        f" of the work is finished; the plan asks for {pct(target)} today. A delay of the line conversion by six weeks"
        f" moves the first sale to {day(launch.schedule(tasks, {13: 30})[25][1])}. The launch tracker workbook shows"
        " owners, dependencies and the effect of every delay."
    )
    r.story.append(
        fg.roadmap(
            WIDTH,
            [
                {
                    "name": t["task"],
                    "group": t["phase"],
                    "start": t["start"],
                    "end": t["due"],
                    "milestone": t["is_gate"],
                }
                for t in tasks
            ],
            row=13.4,
            today=today,
        )
    )
    r.space(6)
    soon = sorted((t for t in tasks if t["progress"] < 100), key=lambda t: t["due"])[:6]
    if soon:
        r.table(
            [
                ["Next tasks", "Department", "Due", "Progress"],
                *([t["task"], t["department"], day(t["due"]), f"{t['progress']}%"] for t in soon),
            ],
            [0.46, 0.26, 0.16, 0.12],
            right=(3,),
        )
    r.h1("12. Decision gates", new_page=True)
    r.p("A gate is passed only when every criterion is met. If one is open, the money stays where it is.")
    for g in gates:
        met = sum(c["result"] == "Met" for c in g["criteria"])
        r.table(
            [
                [f"{g['name']}, {day(g['due'])}", "Evidence", "Owner", "Result"],
                *([c["text"], c["evidence"], c["owner"], c["result"]] for c in g["criteria"]),
            ],
            [0.44, 0.27, 0.19, 0.1],
            bold=(),
            size=7.9,
            tones={(i + 1, 3): "good" for i, c in enumerate(g["criteria"]) if c["result"] == "Met"},
            note=(
                f"Decision: {g['decision'][0].lower()}{g['decision'][1:]}. {met} of"
                f" {plural(len(g['criteria']), 'criterion').replace('criterions', 'criteria')} met."
            ),
        )

    # 7 organisation -------------------------------------------------------------------------------
    r.h1("13. Who does what", new_page=True)
    r.p(
        "R: does the work. A: accountable, exactly one per line. C: is asked before a decision. I: is informed"
        " after it."
    )
    letters = lambda d, name: (
        "A, R"
        if d["A"] == name and name in d["R"]
        else (
            "A"
            if d["A"] == name
            else "R" if name in d["R"] else "C" if name in d["C"] else "I" if name in d["I"] else ""
        )
    )
    r.table(
        [
            ["Deliverable", *[DEPARTMENTS[x] for x in plan["departments"]]],
            *([d["deliverable"], *[letters(d, x) for x in plan["departments"]]] for d in plan["raci"]),
        ],
        [0.25, *[0.075] * 10],
        size=7.2,
        center=tuple(range(1, 11)),
        tones={
            (i + 1, j + 1): "good"
            for i, d in enumerate(plan["raci"])
            for j, x in enumerate(plan["departments"])
            if d["A"] == x
        },
    )
    r.h1("14. Risks")
    risks = sorted(enumerate(plan["risks"], 1), key=lambda x: -x[1]["likelihood"] * x[1]["impact"])
    r.side(
        [
            fg.matrix(
                half * 0.98,
                134,
                [{"id": i, "x": x["impact"], "y": x["likelihood"]} for i, x in enumerate(plan["risks"], 1)],
                "Impact (1 to 5)",
                "Likelihood (1 to 5)",
            )
        ],
        [
            (
                "p",
                (
                    "The numbers in the map belong to the risks in the table; the level is likelihood times impact. Red"
                    " fields need a response before Gate 2. The price premium is the largest single risk, because it is"
                    " likely enough to fail and the value depends on it."
                ),
            ),
            (
                "p",
                (
                    f"**Early exit.** Until Gate 2 only {usd(early)} is spent. After Gate 2 the line can still be used"
                    " for standard wrap, so a part of the investment keeps its value. This value is not in the"
                    " calculation."
                ),
            ),
        ],
    )
    r.table(
        [
            ["No.", "Risk", "Level", "Response", "Owner"],
            *([str(i), x["risk"], str(x["likelihood"] * x["impact"]), x["response"], x["owner"]] for i, x in risks),
        ],
        [0.06, 0.29, 0.08, 0.41, 0.16],
        bold=(1,),
        size=7.9,
        right=(2,),
    )

    # 8 decision -----------------------------------------------------------------------------------
    r.h1("15. Recommendation", new_page=True)
    r.callout(
        "Go to the next gate, with conditions",
        f"The expected return is above the required {pct(a['discount_rate'], digits=0)}, but the value depends on three"
        f" assumptions that nobody has tested yet. Testing them costs {usd(early)}, which is"
        f" {pct(early / base['investment'], digits=0)} of the investment. We recommend buying this knowledge first.",
        "brand",
    )
    r.table(
        [
            ["Decision", "Amount", "Date", "Condition"],
            [
                "Approve prototypes, lab tests, installer trial and dealer price test",
                usd(early),
                day(gates[0]["due"]),
                "Feasibility report on recycled feedstock",
            ],
            [
                "Release the line conversion and the certification",
                usd(capital + fixed["development_cost"] - early),
                day(gates[1]["due"]),
                (
                    f"Premium of at least {pct(zero['price_premium'])}, equal installation time, less than half of the"
                    " volume from own wraps"
                ),
            ],
            [
                "Start opening orders and the campaign",
                usd(fixed["marketing"][1]),
                day(gates[2]["due"]),
                "Quality, approved claims, complete product data, stock",
            ],
            [
                "Expand to further states",
                usd(fixed["marketing"][2]),
                day(gates[3]["due"]),
                "Net price, repeat orders and switching as planned",
            ],
        ],
        [0.38, 0.11, 0.14, 0.37],
        right=(1,),
    )
    r.h2("Assumptions")
    basis = [["Assumption", "Bad value", "Plan", "Good value", "Basis"]]
    for x in inputs["assumptions"].values():
        basis.append([
            x["label"],
            given(x["low"], x["unit"]),
            given(x["value"], x["unit"]),
            given(x["high"], x["unit"]),
            (lambda b: b[0].upper() + b[1:])(
                x["basis"].removeprefix("Assumption: ").replace("Assumption", "Planning value")
            ),
        ])
    r.table(basis, [0.31, 0.1, 0.1, 0.11, 0.38], right=(1, 2, 3), size=7.9)
    r.small(
        f"Fixed inputs: wall area per home {number(fixed['wall_area_single_family'])},"
        f" {number(fixed['wall_area_2to4'])} and {number(fixed['wall_area_5plus'])} sq ft; prices and costs grow"
        f" {pct(fixed['price_growth'])} a year; learning lowers the unit cost by {pct(fixed['learning_rate'])} a year;"
        f" team {usd(fixed['team_cost'])} a year. Sales after {last['year']} have no value in the calculation, which is"
        " cautious. HomeWrap price and cost are synthetic; they start from public reseller prices and are not DuPont"
        " data."
    )
    r.small(st.DISCLAIMER)
    return r.save()
