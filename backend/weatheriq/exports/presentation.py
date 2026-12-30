"""Leadership presentation: business today, growth, EcoShield and the decisions. 15 slides with native charts and notes.

Every number and every word that depends on a number comes from the database, so the deck stays right after a refresh.
"""

from __future__ import annotations

import datetime as dt

from .. import db
from ..analytics import ecoshield as eco, launch, market_view, metrics as m
from ..analytics.forecast_view import model_name
from ..analytics.metrics import Scope
from ..analytics.pricing import CATCH_UP, MAX_PREMIUM, MAX_STEP, customer_prices
from ..config import SYNTHETIC_NOTE
from ..text import listing, month, number, pct, plural, usd, word
from .executive import KPIS, _tone, because, collect, day, headline, moved, next_steps, outlook_slide, reasons
from .slides import INNER, LEFT, Deck
from .style import DISCLAIMER, floor_axis


def last_year() -> Scope:
    end = m.calendar()["last"]
    return Scope(m.add_months(end, -11), end)


def build() -> bytes:
    d, case, plan, tasks = collect(last_year()), eco.business_case(), launch.plan(), launch.tasks()
    ind, shelf, states = market_view.indicators(), market_view.shelf(), market_view.states()
    k, t, by = d["kpis"], d["totals"], {x["id"]: x for x in d["opportunities"]}
    base, zero = case["base"], case["npv_zero"]
    when = {task["task_id"]: task["due"] for task in tasks}
    deck = Deck("WeatherIQ leadership presentation")

    # 1 opening
    deck.section("Summary")
    s = deck.open(
        "Weatherization review and EcoShield decision",
        f"Results {d['label']}, opportunities and next steps",
        "Purpose of the meeting: agree on the price and coverage actions, and decide whether EcoShield moves to the"
        f" next gate. {SYNTHETIC_NOTE} Shelf prices are real too; they come from public reseller pages.",
    )
    facts = (
        ("Net sales", usd(t["net_sales"]), f"{moved(k['net_sales']['yoy'])} vs. last year"),
        ("Gross profit", usd(t["gross_profit"]), f"{moved(k['gross_profit']['yoy'])} vs. last year"),
        ("EcoShield net present value", usd(base["npv"]), f"IRR {pct(base['irr'])}"),
    )
    for i, (label, value, words) in enumerate(facts):
        deck.text(
            s,
            0.8 + i * 3.4,
            4.65,
            3.2,
            1.5,
            [
                [(label, {"size": 14, "alpha": 80})],
                [(value, {"size": 36, "bold": True})],
                [(words, {"size": 14, "alpha": 80})],
            ],
            color="white",
            space=2,
        )

    # 2 summary
    price, market, leak = by["price"], by["market"], by["leakage"]
    raised = [a for a in d["actions"] if a["decision"] in ("Raise", "Catch up")]
    s = deck.slide(
        "Fix price and coverage now, take EcoShield one gate further",
        "The four boxes are the four parts of this presentation. Gross profit is the problem:"
        f" {d['insights'][0]['detail']} The recovery comes first from price and discount discipline, then from states"
        " where we are thin. EcoShield is attractive but not proven, so we ask only for the money for the trials. The"
        " amounts measure different things and must not be added up.",
        f"{d['label']} in four numbers",
    )
    boxes = [
        ("Where we stand", pct(k["gross_profit"]["yoy"], True), f"gross profit vs. last year. {because(d)}"),
        (
            "What to fix",
            usd(price["impact_usd"]),
            (
                f"more contribution a year from {plural(len(raised), 'price increase')}, plus {usd(leak['impact_usd'])}"
                " of discounts without approval."
            ),
        ),
        (
            "Where to grow",
            usd(market["impact_usd"]),
            (
                f"net sales a year if {plural(sum(r['position'].startswith('Invest') for r in states), 'state')} with"
                " many permits reach our average sales per permit."
            ),
        ),
        (
            "What to build",
            usd(base["npv"]),
            (
                f"net present value of EcoShield, a wrap with recycled content. Payback in {base['payback_years']:.1f}"
                " years."
            ),
        ),
    ]
    for i, (label, value, words) in enumerate(boxes):
        shape = deck.card(s, LEFT + i * 3.08, 1.8, 2.89, 2.75, name=label)
        deck.write(
            shape.text_frame,
            [[(label, {"bold": True})], [(value, {"size": 32, "bold": True, "color": "navy"})], [(words, {})]],
            size=14,
            anchor="top",
            margin=0.2,
            space=7,
        )
    shape = deck.card(s, LEFT, 4.85, INNER, 1.95, "navy", "Decisions card")
    deck.write(
        shape.text_frame,
        [
            [("We ask for three decisions today", {"bold": True, "size": 18})],
            (
                f"1.  Release the price list with {plural(len(raised), 'increase')} and stop special discounts without"
                " approval"
            ),
            (
                "2.  Add distributors in"
                f" {listing([r['state_name'] for r in states if r['position'].startswith('Invest')][:3])}"
            ),
            (
                f"3.  Reserve {usd(case['inputs']['fixed']['development_phase_gate'])} for EcoShield trials, to be"
                f" released at Gate 1 on {day(when[5])}"
            ),
        ],
        size=16,
        color="white",
        anchor="middle",
        margin=0.3,
        space=7,
    )

    # 3 market
    deck.section("Business today")
    starts, resin = ind["HOUST"], ind["WPU066"]
    dear, view = (
        resin["change"] > 0,
        {
            "weak": (
                "volume will not come from the market, so growth must come from coverage and share",
                "Growth must come from coverage and share",
            ),
            "mixed": (
                "starts and permits point in different directions, so growth must come from coverage and share",
                "The market gives little help: growth must come from coverage and share",
            ),
            "strong": (
                "the market supports growth, coverage decides how much of it we get",
                "The market supports growth: coverage decides how much of it we get",
            ),
        }[market_view.mood(ind)],
    )
    s = deck.slide(
        f"Housing starts {'fell' if starts['change'] < 0 else 'rose'} {pct(abs(starts['change']))}"
        f" {'and' if (starts['change'] > 0) == dear else 'while'} resin prices {'rose' if dear else 'fell'}"
        f" {pct(abs(resin['change']))}",
        "All numbers on this slide are real public data. Starts and permits: US Census Bureau, by way of FRED."
        " Mortgage rate: Freddie Mac survey, by way of FRED. Price indices: US Bureau of Labor Statistics. The"
        f" message: {view[0]}, and"
        f" {'cost increases need a price answer' if dear else 'lower resin cost gives room to defend prices'}. Monthly"
        " data is revised by the agencies.",
        f"{view[1]}, and {'higher cost needs a price answer' if dear else 'lower resin cost gives room'}",
    )
    rows = market_view.series("HOUST")
    names = [month(r["month"]) for r in rows]
    one = {r["month"]: r["value"] for r in market_view.series("HOUST1F")}
    deck.text(s, LEFT, 1.8, 6.2, 0.3, "Housing starts, thousand a year, seasonally adjusted", size=14, bold=True)
    deck.lines(
        s,
        (LEFT - 0.1, 2.05, 6.5, 4.8),
        names,
        [
            ("All homes", [r["value"] for r in rows], "teal", "solid"),
            ("Single-family homes", [one.get(r["month"]) for r in rows], "blue", "solid"),
        ],
        "#,##0",
        "Housing starts in the United States since 2021, all homes and single-family homes.",
        every=12,
        low=0,
    )
    table, tones = [["Indicator", "Latest", "Year before", "Change"]], {}
    for i, (key, label, digits, good_up) in enumerate((
        ("HOUST", "Housing starts, thousand", 0, True),
        ("HOUST1F", "Single-family starts, thousand", 0, True),
        ("PERMIT", "Building permits, thousand", 0, True),
        ("MORTGAGE30US", "30-year mortgage rate", 2, False),
        ("C30_NONRES", "Private nonresidential, $ billion", 0, True),
        ("WPU066", "Plastic resin prices, index", 0, False),
        ("WPU3012", "Truck freight prices, index", 0, False),
    )):
        r = ind[key]
        unit, scale = ("%", 1) if key == "MORTGAGE30US" else ("", 1000 if key.startswith("C30") else 1)
        table.append([
            label,
            f"{r['value'] / scale:,.{digits}f}{unit}",
            f"{r['year_ago'] / scale:,.{digits}f}{unit}",
            f"{r['change']:+.2f} pts" if unit else pct(r["change"], True),
        ])
        tones[i + 1, 3] = _tone(r["change"], good_up)
    deck.table(
        s, 7.2, 1.85, [2.62, 0.85, 0.96, 1.1], table, right=(1, 2, 3), tones=tones, row=0.46, head=0.42, size=12.5
    )
    latest = dt.date.fromisoformat(starts["last_month"])
    deck.text(
        s,
        7.2,
        5.85,
        5.5,
        0.9,
        [
            f"Latest month: {latest:%B %Y}; construction spending one month earlier, mortgage rate one month later."
            " Starts, permits and spending are yearly rates."
        ],
        size=12,
        alpha=78,
    )

    # 4 results
    g = d["bridge"]
    change = float(g["end"] - g["start"])
    s = deck.slide(
        headline(d),
        f"{d['insights'][0]['detail']} Volume and mix are valued at last year's profit per unit; price and cost steps"
        " are the change per unit times this year's units. The steps add up exactly. Budget exists by product family"
        " and region.",
        f"{d['label']}. Gross profit {'fell' if change < 0 else 'rose'} by {usd(abs(change))}",
    )
    for i, (key, label, kind, planned) in enumerate((KPIS[0], KPIS[1], KPIS[2], KPIS[6])):
        v = k[key]
        lines = [(f"{pct(v['yoy'], True)} vs. last year", _tone(v["yoy"]))]
        lines.append(
            (f"{pct(v['budget_variance'], True)} vs. budget", _tone(v["budget_variance"]))
            if planned and v.get("budget_variance") is not None
            else (
                (f"Margin {pct(k['contribution_margin']['value'])}", "neutral")
                if key == "contribution"
                else (f"{pct(k['realization']['value'])} of list price", "neutral")
            )
        )
        deck.kpi(
            s,
            LEFT + i * 3.08,
            1.72,
            2.89,
            1.32,
            label,
            f"${v['value']:,.2f}" if kind == "usd2" else usd(v["value"]),
            lines,
            size=26,
        )
    low = floor_axis(min(float(g["start"]), float(g["end"])))
    items = [
        {"label": "Last year", "kind": "total", "value": float(g["start"])},
        *(
            {
                "label": (
                    x["label"]
                    .replace("Rebates and cash discounts", "Rebates, cash")
                    .replace("Conversion and overhead", "Conversion, overhead")
                ),
                "kind": "step",
                "value": x["value"],
            }
            for x in g["steps"]
        ),
        {"label": "This year", "kind": "total", "value": float(g["end"])},
    ]
    deck.text(
        s, LEFT, 3.25, 8.4, 0.3, f"Gross profit, $ million; the axis starts at {low / 1e6:,.0f}", size=14, bold=True
    )
    deck.waterfall(
        s,
        (LEFT - 0.1, 3.5, 8.7, 3.4),
        items,
        "Bridge from last year's to this year's gross profit.",
        unit=1e6,
        low=low / 1e6,
        size=11,
    )
    words = [[("What moved it most", {"bold": True})]]
    for text, amount in reasons(d)[:4]:
        words += [[(amount + "  ", {"bold": True, "size": 18, "color": "navy"}), (text, {})]]
    deck.card(s, 9.35, 3.35, 3.38, 3.45)
    deck.text(s, 9.57, 3.55, 2.98, 3.1, words, size=14, space=10)

    # 5 discounts
    flagged = sorted((r for r in d["distributors"] if r["flagged"]), key=lambda r: -r["leakage"])
    share = sum(r["leakage"] for r in flagged) / t["leakage"]
    s = deck.slide(
        f"{word(len(flagged))} distributors cause {pct(share, digits=0)} of the discount leakage",
        "Leakage is the part of the special discounts without an approval code or above the channel limit:"
        f" {usd(t['leakage'])} in {d['label']}, which is {pct(t['leakage'] / t['special_discount'], digits=0)} of all"
        " special discounts. The distributors on the right are found by a statistical rule: their special discount"
        " rate is far above the rate of other distributors. Before we act, Sales checks each account; some may have"
        " project approvals that never reached the system.",
        f"Only {pct(k['realization']['value'], digits=0)} of the list price becomes net sales; {usd(t['leakage'])} of"
        " the difference has no approval",
    )
    deck.text(s, LEFT, 1.8, 6.6, 0.3, "From list price to contribution, share of list sales", size=14, bold=True)
    deck.waterfall(
        s,
        (LEFT - 0.1, 2.05, 6.9, 4.85),
        d["waterfall"],
        "Each level from list sales to contribution as a share of list sales.",
        unit=t["gross_sales"],
        bar=True,
        percent=True,
        size=11,
    )
    deck.text(s, 7.6, 1.8, 5.1, 0.3, "Largest leakage by distributor", size=14, bold=True)
    normal = [r for r in d["distributors"] if not r["flagged"]]
    usual = sum(r["special_discount"] for r in normal) / sum(r["gross_sales"] for r in normal)
    deck.table(
        s,
        7.6,
        2.15,
        [2.6, 0.62, 0.93, 0.98],
        [
            ["Distributor", "State", "Special discount", "Leakage"],
            *([r["distributor_name"], r["state"], pct(r["special_rate"]), usd(r["leakage"])] for r in flagged[:6]),
        ],
        right=(2, 3),
        row=0.5,
        head=0.52,
        size=12.5,
    )
    deck.text(
        s,
        7.6,
        5.95,
        5.13,
        0.9,
        [[
            ("Rule for the future: ", {"bold": True}),
            ("no approval code, no special discount. ", {}),
            (f"Other distributors get {pct(usual)} of list sales as special discount.", {}),
        ]],
        size=14,
    )

    # 6 prices
    acts = sorted(raised, key=lambda a: -a["contribution_effect"])
    test = [a for a in d["actions"] if a["decision"] == "Test first"]
    low_, high_ = sum(a["effect_low"] for a in acts), sum(a["effect_high"] for a in acts)
    s = deck.slide(
        f"{plural(len(acts), 'price increase')} would add {usd(sum(a['contribution_effect'] for a in acts))} a year",
        "The elasticities come from five years of monthly sales by product and region, compared with other products of"
        f" the same family in the same region and month. The range of {usd(low_)} to {usd(high_)} uses the statistical"
        " uncertainty of the elasticities. We also tested a reaction that is 50% stronger."
        f" {word(len(test)).capitalize()} more {'product carries' if len(test) == 1 else 'products carry'} more value"
        f" but also more risk ({listing([a['product_name'].replace('Tyvek ', '') for a in test])}): there the"
        " elasticity may be above or below one, so we test in one region first.",
        f"The ten largest increases; expected range for all of them: {usd(low_)} to {usd(high_)}",
    )
    deck.text(s, LEFT, 1.8, 7.5, 0.3, "Extra contribution a year, $ thousand", size=14, bold=True)
    ten = acts[:10]
    deck.columns(
        s,
        (LEFT - 0.1, 2.05, 7.9, 4.85),
        [
            f"{a['product_name'].replace('Tyvek Fluid Applied Flashing & Joint Compound+', 'Fluid Applied Compound+').replace('LiquidArmor LT Flashing & Sealant', 'LiquidArmor LT').replace('Tyvek Fluid Applied', 'Fluid Applied').replace(' pail', '')}"
            f" ({pct(a['change_pct'], True, 0)})"
            for a in ten
        ],
        [("Extra contribution", [a["contribution_effect"] / 1e3 for a in ten], "teal")],
        "#,##0",
        "Extra contribution a year of the ten largest price increases.",
        bar=True,
        labels=True,
        axis=False,
        gap=45,
        size=12,
    )
    deck.card(s, 8.75, 1.9, 3.98, 2.6, name="Rules card")
    deck.text(s, 8.97, 2.08, 3.55, 0.3, [[("Rules that keep it safe", {"bold": True})]], size=14)
    deck.text(
        s,
        8.97,
        2.45,
        3.55,
        2.1,
        [
            (
                f"At most {pct(MAX_STEP, digits=0)} per step, {pct(MAX_STEP + CATCH_UP, digits=0)} for products that"
                " lag their family"
            ),
            f"No increase when the shelf price is {pct(MAX_PREMIUM, digits=0)} above other brands",
            "Still profitable when customers react 50% more strongly",
        ],
        size=14,
        bullets=True,
        space=5,
    )
    deck.kpi(
        s,
        8.75,
        4.75,
        3.98,
        2.05,
        "Test in one region first",
        usd(sum(a["contribution_effect"] for a in test)),
        [(
            (
                f"possible contribution from {plural(len(test), 'commercial wrap')}; the customer reaction is not"
                " clear yet"
            ),
            "neutral",
        )],
    )

    # 7 customers
    from ..api.pages import customers as customer_page

    page = customer_page(d["scope"])
    seg = page["segments"]
    weak = next(x for x in seg if x["segment"] == "Fix profitability")
    advice = [r for r in customer_prices() if r["action"] != "Keep"]
    s = deck.slide(
        f"{weak['customers']} large customers earn {pct(weak['margin'], digits=0)} contribution, the average is"
        f" {pct(page['average_margin'], digits=0)}",
        f"They bring {pct(weak['share'], digits=0)} of net sales. Reasons: discounts above those of customers of the"
        " same channel and size, and rush orders that cost extra freight. The suggestion per customer closes half of"
        f" the discount gap, at most two points in one step, and charges half of the extra freight. All {len(advice)}"
        f" suggestions together are worth {usd(by['customers']['impact_usd'])} a year. The names are invented.",
        f"Closing half of the gap at {plural(len(advice), 'customer')} is worth {usd(by['customers']['impact_usd'])} a"
        " year",
    )
    deck.text(s, LEFT, 1.8, 5.5, 0.3, "Contribution margin by customer segment", size=14, bold=True)
    order = sorted(seg, key=lambda x: -x["net_sales"])
    deck.columns(
        s,
        (LEFT - 0.1, 2.05, 5.5, 4.0),
        [f"{x['segment']} ({x['customers']})" for x in order],
        [("Contribution margin", [x["margin"] for x in order], "teal")],
        "0%",
        "Contribution margin by customer segment.",
        bar=True,
        labels=True,
        label_fmt="0.0%",
        axis=False,
        gap=60,
        low=0,
        high=max(x["margin"] for x in order) * 1.2,
        colors=["orange" if x is weak else "teal" for x in order],
    )
    deck.text(
        s,
        LEFT,
        6.15,
        5.3,
        0.7,
        "Number of customers in brackets, sorted by net sales. Segments use size, growth and margin.",
        size=12,
        alpha=78,
    )
    deck.text(s, 6.4, 1.8, 6.3, 0.3, "First six talks", size=14, bold=True)
    deck.table(
        s,
        6.4,
        2.15,
        [2.2, 0.95, 0.8, 1.55, 0.83],
        [
            ["Customer", "Net sales", "Margin", "Action", "Per year"],
            *(
                [
                    r["customer_name"],
                    usd(r["net_sales"]),
                    pct(r["margin"], digits=0),
                    {
                        "Reduce discount and charge for rush orders": "Discount and rush fee",
                        "Reduce discount at the next price review": "Lower discount",
                        "Charge for rush orders": "Rush fee",
                    }.get(r["action"], r["action"]),
                    usd(r["contribution_effect"]),
                ]
                for r in advice[:6]
            ),
        ],
        right=(1, 2, 4),
        row=0.56,
        head=0.42,
        size=12.5,
    )

    # 8 states
    deck.section("Growth")
    invest = sorted((r for r in states if r["position"].startswith("Invest")), key=lambda r: -r["headroom_usd"])
    defend = [r for r in states if r["position"].startswith("Defend")]
    s = deck.slide(
        f"{word(len(invest))} states build a lot but buy little from us",
        "Teal: strong construction market, low own sales per permit. The score uses real data for size, growth,"
        " building intensity and rainfall (60%) and our own gap in sales and distributor coverage (40%). The amount on"
        " the right is the extra net sales a year if the state reached our average sales per permit:"
        f" {usd(sum(r['headroom_usd'] for r in invest))} together. It is a size of the opportunity, not a forecast. Own"
        " sales are synthetic; permits, population and rainfall are real.",
        f"Reaching our average sales per permit there would add {usd(market['impact_usd'])} net sales a year",
    )
    high = deck.map(
        s,
        LEFT,
        1.95,
        6.9,
        {r["state"]: "teal" for r in invest} | {r["state"]: "#A9B9DC" for r in defend},
        "Map of the United States. States to invest in are teal, states to defend are light blue.",
        label={r["state"]: "white" if r["state"] not in ("DE", "RI") else "ink" for r in invest},
        size=11,
    )
    for at, color, words in (
        (0, "teal", "Strong market, we are thin"),
        (2.7, "#A9B9DC", "Strong market, good position"),
        (5.6, "#E1E7ED", "Other states"),
    ):
        box = deck.card(s, LEFT + at, 1.95 + high + 0.22, 0.2, 0.2, color, "Legend")
        box.adjustments[0] = 0.1
        deck.text(s, LEFT + at + 0.27, 1.95 + high + 0.17, 2.4, 0.3, words, size=12, anchor="middle")
    deck.text(s, 7.9, 1.8, 4.8, 0.3, "Extra net sales a year at our average, $ million", size=14, bold=True)
    deck.columns(
        s,
        (7.8, 2.05, 4.95, 3.1),
        [r["state_name"] for r in invest],
        [("Extra net sales", [r["headroom_usd"] / 1e6 for r in invest], "teal")],
        "0.0",
        "Extra net sales a year by state at average sales per permit.",
        bar=True,
        labels=True,
        axis=False,
        gap=50,
    )
    few = sum(r["distributors"] for r in invest)
    deck.card(s, 7.9, 5.3, 4.83, 1.5, name="Coverage card")
    deck.text(
        s,
        8.12,
        5.42,
        4.4,
        1.3,
        [
            [("Coverage is the lever", {"bold": True})],
            (
                f"These states have {plural(few, 'distributor')} for {number(sum(r['permits_12m'] for r in invest))}"
                f" permitted homes a year: one for {number(sum(r['permits_12m'] for r in invest) / max(few, 1), 0)}"
                " homes. The national average is one for"
                f" {number(sum(r['permits_12m'] for r in states) / sum(r['distributors'] for r in states), 0)}."
            ),
        ],
        size=14,
        space=4,
    )

    # 9 competition
    pairs = [
        r
        for r in shelf
        if r["perms"] and r["category"] in ("Mechanically attached wrap", "Drainable wrap", "Commercial wrap")
    ]
    home = next(r for r in shelf if r["product"] == "Tyvek HomeWrap")
    rivals = [r for r in shelf if r["category"] == home["category"] and not r["own"]]
    gap = next(r for r in db.query("market_gap") if r["product"] == "Tyvek HomeWrap")["gap"]
    longest = max(
        (r for r in market_view.specs() if r["category"] == home["category"] and not r["own"] and r["uv_days"]),
        key=lambda r: r["uv_days"],
    )
    best = all(home["perms"] >= r["perms"] for r in market_view.specs() if r["perms"])
    drain, read = {
        r["name"]: r["median"] for r in shelf if r["category"] == "Drainable wrap"
    }, market_view.prices_read()
    s = deck.slide(
        f"HomeWrap {'leads on vapor permeance' if best else 'is strong on vapor permeance'} and costs"
        f" {pct(abs(gap), digits=0)} {'more' if gap > 0 else 'less'}",
        f"Public data only: published specifications and shelf prices of independent sellers, read on {read:%B}"
        f" {read.day}, {read.year}. HomeWrap's median shelf price is {home['median']:.3f} dollars per square foot; the"
        f" median of the other mechanically attached wraps is {home['median'] / (1 + gap):.3f}, from {len(rivals)}"
        " products with one listing each, so treat it as a signal. Permeance test methods differ (ASTM E96 A or B)."
        " Self-adhered membranes and integrated sheathing are left out of the chart because they cost several times"
        " more and replace more than the wrap. This project makes no statement about market shares.",
        "Published vapor permeance and shelf price of building wraps; the price gap is against other mechanically"
        " attached wraps",
    )
    show = lambda r: (
        r["median"],
        r["perms"],
        r["name"]
        .replace("DuPont Tyvek ", "")
        .replace("Benjamin Obdyke ", "")
        .replace("BenWrap (FlatWrap HP)", "BenWrap")
        .replace(" D", "\u00a0D"),
        "left" if r["product"] == "Tyvek CommercialWrap" else "right",
    )
    deck.dots(
        s,
        (LEFT - 0.1, 1.75, 7.6, 5.15),
        [
            ("DuPont", [show(r) for r in pairs if r["own"]], "teal"),
            ("Other brands", [show(r) for r in pairs if not r["own"]], "orange"),
        ],
        "$0.00",
        "0",
        "Shelf price per square foot and published vapor permeance of building wraps.",
        x_name="Median shelf price, $ per sq ft",
        y_name="Vapor permeance, perms",
        low=0,
        high=60,
        step=10,
        x_high=0.6,
    )
    parts = [
        (
            "Lead with",
            (
                f"Breathability: {home['perms']:.0f} perms, the highest published value among the products we compared"
                if best
                else f"Breathability: {home['perms']:.0f} perms"
            ),
        ),
        (
            "Defend against",
            (
                f"Longer exposure: {longest['name']} may stay uncovered for {longest['uv_days']} days, HomeWrap for"
                f" {home['uv_days']}"
            ),
        ),
        (
            "Room for EcoShield",
            (
                f"Drainable wraps sell for ${min(drain.values()):.2f} to ${max(drain.values()):.2f} per sq ft, HomeWrap"
                f" for ${home['median']:.2f}: the shelf already has a price step for an extra function"
            ),
        ),
    ]
    for i, (label, words) in enumerate(parts):
        shape = deck.card(s, 8.35, 1.9 + i * 1.66, 4.38, 1.51, name=label)
        deck.write(shape.text_frame, [[(label, {"bold": True})], words], size=14, anchor="middle", margin=0.2, space=3)

    # 10 forecast
    outlook_slide(deck, d)

    # 11 EcoShield case
    deck.section("EcoShield")
    years = base["years"]
    s = deck.slide(
        f"EcoShield is worth {usd(base['npv'])} and pays back in {base['payback_years']:.1f} years",
        f"{case['inputs']['note']} The net present value uses {pct(base['assumptions']['discount_rate'], digits=0)} and"
        f" leaves out sales after {years[-1]['year']}, which is cautious."
        f" {pct(base['assumptions']['cannibalization'], digits=0)} of the volume is assumed to replace our own"
        " HomeWrap; that loss is already taken off. Largest cash need:"
        f" {usd(-min(sum(y['cash_flow'] for y in years[:i + 1]) for i in range(len(years))))}.",
        "A mechanically attached wrap with recycled content that installs like the wrap crews already know",
    )
    for i, (label, value, words) in enumerate((
        (
            "Net present value",
            usd(base["npv"]),
            f"at {pct(base['assumptions']['discount_rate'], digits=0)} discount rate",
        ),
        ("IRR", pct(base["irr"]), "yearly return"),
        ("Investment", usd(base["investment"]), "line, development, launch"),
        (
            "Break-even",
            f"{number(round(base['break_even_rolls'], -2))}",
            f"rolls a year; plan {years[-1]['year']}: {number(round(years[-1]['rolls'], -2))}",
        ),
    )):
        deck.kpi(s, LEFT + i * 3.08, 1.8, 2.89, 1.35, label, value, [(words, "neutral")], size=26)
    total, run = [], 0.0
    for y in years:
        run += y["cash_flow"]
        total.append(run / 1e6)
    deck.text(s, LEFT, 3.4, 6.6, 0.3, "Free cash flow, $ million", size=14, bold=True)
    deck.columns(
        s,
        (LEFT - 0.1, 3.65, 6.9, 3.25),
        [str(y["year"]) for y in years],
        [("Per year", [y["cash_flow"] / 1e6 for y in years], "teal"), ("Running total", total, "blue")],
        "0.0",
        "Free cash flow of EcoShield per year and running total.",
        labels=True,
        gap=45,
        axis=False,
    )
    deck.text(s, 7.6, 3.4, 5.1, 0.3, "Who buys it, in this order", size=14, bold=True)
    target = sorted((x for x in plan["segments"] if x["priority"]), key=lambda x: x["priority"])
    deck.table(
        s,
        7.6,
        3.75,
        [2.6, 2.53],
        [
            ["Segment", "Need"],
            *(
                [
                    x["name"].replace("Architects of multifamily and light commercial", "Architects, multifamily"),
                    x["need"].replace(
                        "Points in green-building programs at low cost", "Green-program points at low cost"
                    ),
                ]
                for x in target
            ),
        ],
        row=0.6,
        head=0.4,
        size=12.5,
    )

    # 12 sensitivity
    s = deck.slide(
        f"The case holds as long as dealers accept a premium of {pct(zero['price_premium'])}",
        "Each bar changes one assumption and keeps the others. The plan assumes a list price premium of"
        f" {pct(base['assumptions']['price_premium'], digits=0)}. The net present value is zero at"
        f" {pct(zero['price_premium'])} premium, at {pct(zero['volume_factor'], digits=0)} of the planned volume, or"
        f" when {pct(zero['cannibalization'], digits=0)} of the volume replaces our own wraps. These three numbers"
        " become the exam questions of the dealer price test and the home trial.",
        "Net present value when one assumption moves to its unfavorable or favorable value, $ million",
    )
    label = (
        lambda r: r["label"]
        .replace("List price premium over HomeWrap 9 x 150", "Price premium")
        .replace("Unit cost premium over HomeWrap", "Unit cost premium")
        .replace("Share of volume taken from own wraps", "Taken from own wraps")
        .replace("Yearly growth of new construction", "Construction growth")
        .replace("Sales volume against plan", "Sales volume")
        .replace("Launch marketing against plan", "Launch marketing")
        .replace("Line conversion (capital)", "Line conversion")
    )
    show_ = lambda v, u: usd(v) if u == "$" else pct(v, digits=0)
    deck.tornado(
        s,
        (LEFT - 0.1, 1.75, 7.9, 5.15),
        [
            {
                "label": f"{label(r)}: {show_(r['low_input'], r['unit'])} or {show_(r['high_input'], r['unit'])}",
                "low": r["npv_low"],
                "high": r["npv_high"],
            }
            for r in case["tornado"]
        ],
        base["npv"],
        "Net present value when one assumption moves.",
        text=lambda v: f"{v / 1e6:.1f}",
    )
    for i, name in enumerate(("Worst case", "Expected case", "Best case")):
        r = case["scenarios"][name]
        deck.kpi(
            s,
            8.75,
            1.9 + i * 1.66,
            3.98,
            1.51,
            name,
            usd(r["npv"]),
            [(
                f"IRR {pct(r['irr'])}, "
                + (f"payback {r['payback_years']:.1f} years" if r["payback_years"] else "no payback in five years"),
                "neutral",
            )],
            size=28,
        )

    # 13 roadmap
    fixed = case["inputs"]["fixed"]
    s = deck.slide(
        f"Only {usd(fixed['development_phase_gate'])} is at risk before the capital decision",
        f"The plan has {len(tasks)} tasks in five phases; the launch tracker workbook holds dates, owners, dependencies"
        f" and progress. {pct(launch.completed(tasks), digits=0)} of the work is done. A gate is passed only when every"
        f" criterion is met. A delay of the line conversion by six weeks would move the first sale from {day(when[25])}"
        f" to {day(launch.schedule(tasks, {13: 30})[25][1])}.",
        f"First sales on {day(when[25])}; every gate has criteria that can stop the project",
    )
    phases = []
    for name in dict.fromkeys(x["phase"] for x in tasks):
        mine = [x for x in tasks if x["phase"] == name]
        phases.append({
            "name": name,
            "start": min(x["start"] for x in mine),
            "end": max(x["due"] for x in mine),
            "done": launch.completed(mine),
        })
    row_of = {p["name"]: i for i, p in enumerate(phases)}
    marks = [{"name": x["task"], "date": x["due"], "row": row_of[x["phase"]]} for x in tasks if x["is_gate"]]
    high = deck.roadmap(s, LEFT, 1.75, INNER, phases, marks, dt.date(2026, 10, 1), dt.date(2029, 3, 1), label=1.15)
    y0 = 1.75 + high + 0.08
    for i, (color, words) in enumerate(
        (("teal", "Finished work"), ("muted", "Planned work"), ("orange", "Gate or first sale"))
    ):
        box = deck.card(s, LEFT + 1.15 + i * 2.0, y0 + 0.04, 0.18, 0.18, color, "Legend")
        box.adjustments[0] = 0.1
        deck.text(s, LEFT + 1.42 + i * 2.0, y0, 1.7, 0.26, words, size=12, anchor="middle")
    for i, gate in enumerate(plan["gates"][:3]):
        shape = deck.card(s, LEFT + i * 4.11, 4.9, 3.91, 1.95, name=gate["name"])
        first = {
            0: "Need confirmed, feedstock feasible, positive business case",
            1: (
                f"Dealers accept at least {pct(zero['price_premium'])} premium, trial shows equal installation time,"
                " two suppliers qualified"
            ),
            2: "Trial runs meet quality, claims approved, product data complete, stock planned",
        }[i]
        deck.write(
            shape.text_frame,
            [
                [(gate["name"].split(":")[0], {"bold": True}), (f"   {day(when[gate['task']])}", {"alpha": 85})],
                [(gate["decision"], {"bold": True, "color": "navy"})],
                [(first, {})],
            ],
            size=14,
            anchor="top",
            margin=0.2,
            space=5,
        )

    # 14 decisions
    deck.section("Decisions")
    s = deck.slide(
        "What we decide today",
        "Go through the table line by line. Every line needs a yes, a no or a name that answers by a date. The amounts"
        " measure different things and must not be added up.",
        "Each line needs a yes, a no or a name and a date",
    )
    ask = {
        "action": (
            f"Reserve {usd(fixed['development_phase_gate'])} for the EcoShield trials, released when Gate 1 is passed"
        ),
        "owner": "Product Marketing",
        "due": when[5],
        "effect": f"{usd(base['npv'])} net present value",
    }
    deck.table(
        s,
        LEFT,
        1.8,
        [5.75, 2.25, 1.45, 2.68],
        [
            ["Decision", "Responsible", "Due", "At stake"],
            *([x["action"], x["owner"], x["due"], x["effect"]] for x in next_steps(d, [ask])),
        ],
        size=13,
        row=0.62,
        head=0.42,
    )

    # 15 appendix
    deck.section("Appendix")
    s = deck.slide(
        "What is real, what is synthetic, how it was checked",
        f"{SYNTHETIC_NOTE} {DISCLAIMER} The full list of sources with links and dates is in the data dictionary of the"
        " project.",
        "Data and method of this presentation",
    )
    meta = d["meta"]
    columns = [
        (
            "Real public data",
            [
                "Building permits by state, construction spending: US Census Bureau",
                "Housing starts, mortgage rates: FRED",
                "Producer prices: US Bureau of Labor Statistics",
                "Product specifications: DuPont and competitor pages",
                "Shelf prices: public pages of independent sellers",
            ],
        ),
        (
            "Synthetic data",
            [
                "500,000 sales lines, 50 products, 2,000 customers, 150 distributors, 2021 to today",
                "Costs, discounts, rebates, returns, freight, stock, campaigns and budget",
                "Demand follows the real permits and seasons; prices follow the real cost indices",
                "EcoShield is a hypothetical product",
            ],
        ),
        (
            "Method and checks",
            [
                f"{d['checks']['passed']} of {d['checks']['n']} data checks passed",
                "Elasticities: fixed effects by product, region and month",
                (
                    f"Forecast: {model_name(meta['champion'])}, error {pct(meta['test_wape'][meta['champion']])} by"
                    f" family and {pct(meta['test_wape_total'])} in total in an untouched year"
                ),
                "Limit: findings show the method, not DuPont's business",
            ],
        ),
    ]
    for i, (label_, lines) in enumerate(columns):
        deck.card(s, LEFT + i * 4.11, 1.85, 3.91, 4.25, name=label_)
        deck.text(s, LEFT + i * 4.11 + 0.22, 2.05, 3.5, 0.35, label_, size=18, bold=True, color="navy")
        deck.text(s, LEFT + i * 4.11 + 0.22, 2.55, 3.5, 3.4, lines, size=14, bullets=True, space=8)
    deck.text(s, LEFT, 6.3, INNER, 0.5, DISCLAIMER, size=12, alpha=78)
    return deck.save()
