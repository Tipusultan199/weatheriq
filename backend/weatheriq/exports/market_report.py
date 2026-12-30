"""Market research report as PDF: demand, costs, states, distribution, competing products, prices, positioning, sources.

Market facts are real public data. The only synthetic inputs are our own sales and distributors; the text marks them.
"""

from __future__ import annotations

import datetime as dt

from .. import db
from ..analytics import market_view
from ..analytics.market import ATTRACTIVENESS, BLEND, OPPORTUNITY
from ..text import listing, month, number, pct, plural, usd, word
from . import figures as fg, style as st
from .executive import _tone, day
from .pages import WIDTH, Report

WRAPS = ("Mechanically attached wrap", "Drainable wrap", "Commercial wrap")
SHORT = {
    "Benjamin Obdyke BenWrap (FlatWrap HP)": "BenWrap",
    "Benjamin Obdyke HydroGap": "HydroGap",
    "Benjamin Obdyke HydroGap SA": "HydroGap SA",
    "Benjamin Obdyke HydroFlash GP": "HydroFlash GP",
    "Huber ZIP System 7/16 wall sheathing": "ZIP System 7/16 sheathing",
    "Huber ZIP System flashing tape": "ZIP System flashing tape",
    "Huber ZIP System stretch tape": "ZIP System stretch tape",
    "Henry Blueskin VP100": "Blueskin VP100",
    "Henry Blueskin ZeroFlash": "Blueskin ZeroFlash",
    "DuPont Flashing Tape": "DuPont Flashing Tape",
}
INDICATORS = [  # series, label, digits, higher is good for us, what it means
    ("HOUST", "Housing starts", 0, True, "All new homes, the main driver of wrap demand"),
    ("HOUST1F", "Single-family starts", 0, True, "HomeWrap, tapes and flashing"),
    ("PERMIT", "Building permits", 0, True, "Leads starts by one to two months"),
    ("C30_SF", "Single-family spending", 1, True, "Value of single-family work in place"),
    ("C30_NONRES", "Private nonresidential spending", 1, True, "CommercialWrap and fluid-applied products"),
    ("MORTGAGE30US", "30-year mortgage rate", 2, False, "Affordability; moves single-family starts"),
    ("WPU066", "Plastic resin prices", 1, False, "Largest material input of wraps and tapes"),
    ("WPU3012", "Truck freight prices", 1, False, "Cost to serve; high for light, bulky rolls"),
    ("WPUSI012011", "Construction material prices", 1, True, "What builders pay for everything else"),
]


def short(name: str) -> str:
    return SHORT.get(name, name.replace("DuPont ", ""))


def value(r: dict, digits: int, key: str = "value") -> str:
    v = r[key]
    if r["unit"] == "percent":
        return f"{v:.{digits}f}%"
    if r["unit"].startswith("thousand"):
        return f"{v:,.0f}K"
    return f"${v / 1000:,.{digits}f}B" if r["unit"].startswith("million USD") else f"{v:,.{digits}f}"


def change(r: dict) -> str:
    return f"{r['change']:+.2f} pts" if r["unit"] == "percent" else pct(r["change"], True)


def indexed(series_id: str) -> list[float]:
    rows = market_view.series(series_id)
    return [r["value"] / rows[0]["value"] * 100 for r in rows]


def facts() -> dict:
    """Everything the report says, so that tests can check it without reading the PDF."""
    ind, states, shelf, specs = market_view.indicators(), market_view.states(), market_view.shelf(), market_view.specs()
    invest = sorted((r for r in states if r["position"].startswith("Invest")), key=lambda r: -r["headroom_usd"])
    homes, prior = sum(r["permits_12m"] for r in states), sum(r["permits_prior_12m"] for r in states)
    regions = {
        k: {"now": v[-1]["homes"], "before": v[-13]["homes"]} for k, v in market_view.permits_by_region().items()
    }
    gaps = {r["product"]: r for r in db.query("market_gap") if r["gap"] is not None}
    home = next(r for r in shelf if r["product"] == "Tyvek HomeWrap")
    return {
        "ind": ind,
        "states": states,
        "shelf": shelf,
        "specs": specs,
        "invest": invest,
        "homes": homes,
        "homes_change": homes / prior - 1,
        "regions": regions,
        "gaps": gaps,
        "home": home,
        "home_spec": next(r for r in specs if r["product"] == "Tyvek HomeWrap"),
        "by": {r["product"]: r for r in specs},
        "price": {r["product"]: r["median"] for r in shelf},
        "headroom": sum(r["headroom_usd"] for r in invest),
        "invest_homes": sum(r["permits_12m"] for r in invest),
        "invest_partners": sum(r["distributors"] for r in invest),
        "per_partner": homes / sum(r["distributors"] for r in states),
        "sources": db.rows("SELECT * FROM audit.sources"),
        "read": max(r["retrieved"] for r in specs),
        "reaction": [r["family"].lower() for r in db.rows("SELECT family FROM mart.elasticity ORDER BY estimate")],
        **db.rows(
            "SELECT count(*)::integer AS listings, count(DISTINCT retailer)::integer AS sellers FROM"
            " market.retail_prices"
        )[0],
    }


def first_step(r: dict, average: float) -> str:
    """Rule for the first action in a state, from coverage and building mix."""
    if r["permits_per_distributor"] > 1.5 * average:
        return f"Add a distributor: one serves {number(r['permits_per_distributor'])} homes"
    if r["single_family_share"] < 0.6:
        return "Win multifamily work: call on architects with CommercialWrap"
    return "Joint growth plan with the present distributors"


def build() -> bytes:
    f = facts()
    ind, states, invest, by, price, home = f["ind"], f["states"], f["invest"], f["by"], f["price"], f["home"]
    starts, single, mortgage, resin, freight, material = (
        ind[k] for k in ("HOUST", "HOUST1F", "MORTGAGE30US", "WPU066", "WPU3012", "WPUSI012011")
    )
    latest, read = dt.date.fromisoformat(starts["last_month"]), dt.date.fromisoformat(f["read"][:10])
    south = f["regions"]["South"]
    rivals = [r for r in f["shelf"] if r["category"] == home["category"] and not r["own"]]
    gap = f["gaps"]["Tyvek HomeWrap"]["gap"]
    top = f["home_spec"]["perms"] >= max(r["perms"] for r in f["specs"] if r["perms"])
    permits, mood = ind["PERMIT"], market_view.mood(ind)
    way = lambda x: f"{'up' if x > 0 else 'down'} {pct(abs(x))}"
    r = Report(
        "U.S. weatherization market report",
        "Construction demand, state opportunities, competing products and shelf prices. Public data through"
        f" {latest:%B %Y}, read on {read:%B} {read.day}, {read.year}.",
        running="WeatherIQ market report",
        subject="Market research for building wraps, flashing and tapes",
    )

    # 1 summary ------------------------------------------------------------------------------------
    r.p(
        f"**{ {'weak': 'New construction does not carry growth now', 'mixed': 'New construction sends mixed signals', 'strong': 'New construction supports growth now'}[mood]}.**"
        f" Housing starts are {way(starts['change'])} and building permits {way(permits['change'])} from a year ago,"
        f" the mortgage rate is {mortgage['value']:.2f}%, and plastic resin costs {pct(abs(resin['change']))}"
        f" {'more' if resin['change'] > 0 else 'less'}."
        f" {'The growth we can steer comes' if mood == 'strong' else 'Growth has to come'} from"
        f" {word(len(invest)).lower()} states where we sell little for each home built, and from a price position that"
        " the product data supports.",
        style="lead",
    )
    r.kpis([
        (
            "Housing starts, yearly rate",
            value(starts, 0),
            [(f"{change(starts)} vs. last year", _tone(starts["change"]))],
        ),
        (
            "Homes permitted, 12 months",
            number(f["homes"]),
            [(f"{pct(f['homes_change'], True)} vs. last year", _tone(f["homes_change"]))],
        ),
        (
            "30-year mortgage rate",
            value(mortgage, 2),
            [(f"{change(mortgage)} vs. last year", _tone(mortgage["change"], False))],
        ),
        (
            "Plastic resin prices, index",
            value(resin, 1),
            [(f"{change(resin)} vs. last year", _tone(resin["change"], False))],
        ),
    ])
    one_, all_ = single["change"], starts["change"]
    pace = (
        f"while all homes are {way(all_)}"
        if one_ * all_ <= 0
        else f"{'faster' if abs(one_) > abs(all_) else 'more slowly'} than all homes"
    )
    r.h2("What we found")
    r.bullets([
        (
            f"**Demand.** Single-family starts are {way(one_)}, {pace}. The South has"
            f" {pct(south['now'] / f['homes'], digits=0)} of all permitted homes,"
            f" {pct(abs(south['now'] / south['before'] - 1))} {'fewer' if south['now'] < south['before'] else 'more'}"
            " than a year ago."
        ),
        (
            f"**States.** {listing([x['state_name'] for x in invest])} build a lot but buy little from us. At our"
            f" average sales per permit they would add {usd(f['headroom'])} net sales a year (own sales are synthetic)."
        ),
        (
            "**Coverage.** Those states have one distributor for"
            f" {number(f['invest_homes'] / max(f['invest_partners'], 1))} permitted homes. The national average is one"
            f" for {number(f['per_partner'])}."
        ),
        (
            f"**Price.** HomeWrap sells for ${home['median']:.3f} per square foot, {pct(abs(gap), digits=0)}"
            f" {'above' if gap > 0 else 'below'} the median of other mechanically attached wraps"
            f" ({plural(len(rivals), 'product')})."
        ),
        (
            "**Product.** HomeWrap"
            f" {'has the highest published vapor permeance of the products we compared' if top else 'has a high published vapor permeance'}"
            f" ({home['perms']:.0f} perms). Its weak points are time without cladding ({f['home_spec']['uv_days']}"
            f" days, against up to {max(x['uv_days'] for x in f['specs'] if x['uv_days'] and not x['own'])}) and"
            " warranty length."
        ),
    ])
    r.table(
        [
            ["What we recommend", "Why", "Lead"],
            [
                (
                    "Add distributors in"
                    f" {listing([x['state_name'] for x in invest if x['permits_per_distributor'] > 1.5 * f['per_partner']])}"
                ),
                "Strong building activity, thin coverage, low sales per permit",
                "Sales",
            ],
            [
                "Defend the HomeWrap premium with permeance and installed cost, not with discounts",
                f"The gap of {pct(gap, digits=0)} needs a reason that crews and dealers can repeat",
                "Product Marketing",
            ],
            [
                "Use DrainWrap against drainable wraps",
                (
                    f"{by['Tyvek DrainWrap']['perms']:.0f} against {by['HydroGap']['perms']:.0f} perms at a"
                    f" {pct(abs(f['gaps']['Tyvek DrainWrap']['gap']), digits=0)}"
                    f" {'lower' if f['gaps']['Tyvek DrainWrap']['gap'] < 0 else 'higher'} shelf price"
                ),
                "Product Marketing",
            ],
            [
                "Test a longer UV exposure rating for HomeWrap",
                "Builders with slow cladding schedules see 120 days as a risk",
                "R&D, Technical Service",
            ],
        ],
        [0.44, 0.4, 0.16],
    )
    r.callout(
        "What this report does not say",
        "It makes no statement about market shares. No public source gives reliable shares for these products, so none"
        " are shown. Shelf prices are offers of single sellers on one day, not contract prices.",
        "soft",
    )

    # 2 demand -------------------------------------------------------------------------------------
    r.h1(
        "Demand: "
        + ("single-family building is falling" if single["change"] < 0 else "single-family building is growing"),
        new_page=True,
    )
    r.p(
        "Building wraps, tapes and flashing are sold when walls go up, so housing starts and permits are the best"
        f" public signals of demand. Starts were {value(starts, 0)} homes (yearly rate) in {latest:%B %Y}, against"
        f" {value(starts, 0, 'year_ago')} a year before. The mortgage rate of {mortgage['value']:.2f}% is"
        f" {abs(mortgage['change']):.2f} points {'higher' if mortgage['change'] > 0 else 'lower'} than a year ago."
        " Private nonresidential building is the"
        f" {'stronger' if ind['C30_NONRES']['change'] > ind['C30_SF']['change'] else 'weaker'} part of the market:"
        f" {value(ind['C30_NONRES'], 1)} a year, {change(ind['C30_NONRES'])}."
    )
    rows, one = market_view.series("HOUST"), {x["month"]: x["value"] for x in market_view.series("HOUST1F")}
    names = [month(x["month"]) for x in rows]
    rates = market_view.series("MORTGAGE30US")
    half = (WIDTH - 16) / 2
    r.side(
        [
            ("h2", "Housing starts, thousand a year"),
            fg.lines(
                half,
                128,
                names,
                [
                    ("All homes", [x["value"] for x in rows], st.TEAL),
                    ("Single-family", [one.get(x["month"]) for x in rows], st.BLUE),
                ],
                lambda v: f"{v:,.0f}",
                every=24,
                zero=True,
            ),
        ],
        [
            ("h2", "30-year mortgage rate, percent"),
            fg.lines(
                half,
                128,
                [month(x["month"]) for x in rates],
                [("Mortgage rate", [x["value"] for x in rates], st.TEAL)],
                lambda v: f"{v:.0f}%",
                every=24,
                zero=True,
            ),
        ],
    )
    regions = market_view.permits_by_region()
    months = [month(x["month"]) for x in regions["South"]]
    r.figure(
        "Homes permitted in the last 12 months, by region",
        fg.lines(
            WIDTH,
            124,
            months,
            [(n, [x["homes"] for x in v], c) for (n, v), c in zip(regions.items(), st.SERIES)],
            lambda v: f"{v / 1000:,.0f}K" if v else "0",
            every=12,
            zero=True,
            ends=True,
        ),
        "Sum of the last 12 months, all building types. US Census Bureau, Building Permits Survey.",
    )
    table, tones = [["Indicator", "Latest", "Year before", "Change", "Why it matters for us"]], {}
    for i, (key, label, digits, good, why) in enumerate(INDICATORS):
        table.append([label, value(ind[key], digits), value(ind[key], digits, "year_ago"), change(ind[key]), why])
        tones[i + 1, 3] = "neutral" if key == "WPUSI012011" else _tone(ind[key]["change"], good)
    spending = dt.date.fromisoformat(ind["C30_SF"]["last_month"])
    r.table(
        table,
        [0.25, 0.11, 0.12, 0.12, 0.4],
        title="Construction and cost indicators",
        right=(1, 2, 3),
        tones=tones,
        note=(
            f"Starts, permits and spending are seasonally adjusted yearly rates. Latest month: {latest:%B %Y};"
            f" construction spending {spending:%B %Y}; mortgage rate"
            f" {dt.date.fromisoformat(mortgage['last_month']):%B %Y}. Sources: US Census Bureau, FRED, US Bureau of"
            " Labor Statistics."
        ),
    )

    # 3 cost ---------------------------------------------------------------------------------------
    r.h1(
        f"Cost: resin and freight prices are {'rising' if resin['change'] > 0 and freight['change'] > 0 else 'moving'}",
        new_page=True,
    )
    parts = [
        ("Plastic resins", "WPU066", st.TEAL),
        ("Plastic film and sheet", "WPU0722", st.BLUE),
        ("Truck freight", "WPU3012", st.ORANGE),
        ("Construction materials", "WPUSI012011", st.PURPLE),
    ]
    series = [(n, indexed(k), c) for n, k, c in parts]
    r.figure(
        "Producer price indices, January 2021 = 100",
        fg.lines(
            WIDTH,
            190,
            [month(x["month"]) for x in market_view.series("WPU066")],
            series,
            lambda v: f"{v:.0f}",
            every=12,
        ),
        "US Bureau of Labor Statistics, not seasonally adjusted. Index values, not our own cost.",
    )
    r.p(
        f"Wraps, films and tapes are made of plastics, so resin prices ({change(resin)}) reach the unit cost with a"
        f" delay. Rolls are light and bulky, so truck freight ({change(freight)}) weighs more than for most building"
        f" materials. Construction materials as a whole cost {pct(abs(material['change']))}"
        f" {'more' if material['change'] > 0 else 'less'} than a year ago."
    )
    r.h2("What this means for our prices")
    r.bullets([
        (
            "**Announce increases early and tie them to a public index.** A buyer accepts a resin or freight index more"
            ' easily than "higher cost".'
        ),
        (
            "**Raise prices where buyers react least.** Our (synthetic) sales data shows the weakest reaction for"
            f" {listing(f['reaction'][-2:])}, the strongest for {listing(f['reaction'][:2])}. The pricing page gives"
            " the value for each product."
        ),
        (
            "**Protect freight terms.** Rush orders and small deliveries to distant states cost most when truck prices"
            " rise. A minimum order for free freight is worth more than a list price step there."
        ),
    ])

    # 4 states -------------------------------------------------------------------------------------
    r.h1("States: where to grow", new_page=True)
    share = lambda d, k: pct(d[k], digits=0)
    r.p(
        f"The score ranks the 50 states from 0 to 100. {pct(BLEND[0], digits=0)} of it is the strength of the"
        f" construction market: market size ({share(ATTRACTIVENESS, 'size_score')}), growth of permits"
        f" ({share(ATTRACTIVENESS, 'growth_score')}), homes per 1,000 people"
        f" ({share(ATTRACTIVENESS, 'intensity_score')}) and rainfall ({share(ATTRACTIVENESS, 'weather_score')}). The"
        f" other {pct(BLEND[1], digits=0)} is our own gap: low sales per permit ({share(OPPORTUNITY, 'gap_score')}) and"
        f" few distributors ({share(OPPORTUNITY, 'access_score')})."
    )
    r.figure(
        "Market opportunity score",
        fg.states(
            WIDTH * 0.86,
            {s["state"]: s["score"] for s in states},
            lambda v: f"{v:.0f}",
            "Score",
            label={s["state"] for s in invest},
        ),
        "States with a label: strong market, but our sales per permit are below 85% of our average. Permits: 12 months"
        f" to {latest:%B %Y}.",
    )
    table = [[
        "Rank",
        "State",
        "Score",
        "Homes permitted",
        "Growth",
        "Per 1,000 people",
        "Sales per permit",
        "Distributors",
        "Position",
    ]]
    tones = {}
    for i, s in enumerate(states[:12]):
        table.append([
            str(s["rank"]),
            s["state_name"],
            f"{s['score']:.0f}",
            number(s["permits_12m"]),
            pct(s["permit_growth"], True),
            f"{s['permits_per_1000']:.1f}",
            f"{s['penetration_index']:.2f}",
            str(s["distributors"]),
            s["position"],
        ])
        tones[i + 1, 4] = _tone(s["permit_growth"])
    r.table(
        table,
        [0.06, 0.15, 0.07, 0.12, 0.1, 0.1, 0.1, 0.12, 0.22],
        title="The 12 highest scores",
        right=(0, 2, 3, 4, 5, 6, 7),
        bold=(1,),
        tones=tones,
        size=7.8,
        note=(
            "Sales per permit: 1.00 is our national average. Sales and distributors are synthetic; permits, population"
            " and rainfall are real."
        ),
    )

    # 5 distribution -------------------------------------------------------------------------------
    r.h1("Distribution: thin coverage in the strongest gaps", new_page=True)
    thin = sorted((s for s in states if s["permits_12m"] > 8000), key=lambda s: -s["permits_per_distributor"])[:10]
    r.p(
        f"On average one distributor serves {number(f['per_partner'])} permitted homes. In the"
        f" {word(len(invest)).lower()} states to invest in, one serves"
        f" {number(f['invest_homes'] / max(f['invest_partners'], 1))}. A long bar on the left means that contractors"
        " have few places to buy. The right chart shows the net sales a year if the state reached our average sales"
        " per permit. It is the size of the gap, not a forecast."
    )
    wanted = {s["state"] for s in invest}
    r.side(
        [
            ("h2", "Permitted homes per distributor"),
            fg.bars(
                half,
                [
                    {
                        "label": s["state_name"],
                        "value": s["permits_per_distributor"],
                        "text": f"{number(s['permits_per_distributor'])}  ({s['distributors']})",
                        "color": st.TEAL if s["state"] in wanted else st.MUTED,
                    }
                    for s in thin
                ],
            ),
        ],
        [
            ("h2", "Extra net sales a year at our average"),
            fg.bars(
                half,
                [
                    {
                        "label": s["state_name"],
                        "value": s["headroom_usd"],
                        "text": usd(s["headroom_usd"]),
                        "color": st.TEAL if s["state"] in wanted else st.MUTED,
                    }
                    for s in sorted(states, key=lambda s: -s["headroom_usd"])[:10]
                ],
            ),
        ],
    )
    r.small("Teal: states to invest in. In brackets: number of distributors. States with more than 8,000 permits.")
    table = [["State", "Homes permitted", "Single-family", "Sales per permit", "Gap a year", "First step"]]
    table += [
        [
            s["state_name"],
            number(s["permits_12m"]),
            pct(s["single_family_share"], digits=0),
            f"{s['penetration_index']:.2f}",
            usd(s["headroom_usd"]),
            first_step(s, f["per_partner"]),
        ]
        for s in invest
    ]
    table.append(["Total", number(f["invest_homes"]), "", "", usd(f["headroom"]), ""])
    r.table(
        table,
        [0.16, 0.12, 0.13, 0.12, 0.1, 0.37],
        title=f"First steps in the {word(len(invest)).lower()} states",
        right=(1, 2, 3, 4),
        total=True,
    )
    r.p(
        "**Before a new distributor is signed,** Sales should check three things that public data cannot show: whether"
        " a present partner has a regional agreement, whether large builders in the state buy direct, and which"
        " competing brand the local lumberyards already carry."
    )

    # 6 specifications -----------------------------------------------------------------------------
    r.h1("Products: published specifications side by side", new_page=True)
    r.p(
        "All values come from the manufacturers' own pages and data sheets. Where a page gives no number, the table"
        " repeats its statement. Test methods differ, so small differences should not be used in advertising."
    )
    order = {
        "Mechanically attached wrap": 0,
        "Drainable wrap": 1,
        "Commercial wrap": 2,
        "Self-adhered membrane": 3,
        "Integrated sheathing": 4,
    }
    table, tones = [
        ["Product", "Vapor permeance", "Water resistance", "UV limit, days", "Warranty", "Installation", "Sold through"]
    ], {}
    for s in sorted(f["specs"], key=lambda s: (order[s["category"]], not s["own"], s["name"])):
        water = f"{s['water_resistance_cm']:.0f} cm. {s['water_note']}" if s["water_resistance_cm"] else s["water_note"]
        table.append([
            s["name"].replace("Benjamin Obdyke BenWrap (FlatWrap HP)", "Benjamin Obdyke BenWrap"),
            (
                f"{s['perms']:.4g} perms"
                f" ({s['perms_note'].replace('ASTM E96 ', 'E96\u00a0').replace('ASTM ', '').replace(', published by Barricade', '').replace('US perms', 'published').replace('Published by CertainTeed', 'published').replace(', published as >5', ', at least')})"
            ),
            water.replace("Published by CertainTeed", "Published value"),
            str(s["uv_days"]),
            s["warranty"]
            .replace(" (search result, not checked)", " (not verified)")
            .replace("(terms not checked)", "(terms not verified)"),
            s["labor_note"],
            s["distribution_note"],
        ])
    r.table(
        table,
        [0.17, 0.13, 0.165, 0.06, 0.155, 0.17, 0.15],
        size=7,
        keep=False,
        right=(3,),
        note=(
            "Water resistance in cm is the height of a water column in the AATCC 127 test. The UV limit is the number"
            ' of days the product may stay without cladding. "Not verified" means that we found the term on a reseller'
            " page only."
        ),
    )
    r.h2("What the numbers mean on a jobsite")
    r.bullets([
        (
            "**Vapor permeance** lets a wet wall dry to the outside. It matters most in humid and cold climates and for"
            " walls with wet lumber."
        ),
        (
            "**UV limit** matters when brick, stone or stucco crews come late. A wrap that is past its limit has to be"
            " replaced."
        ),
        (
            "**Self-adhered** membranes need a clean, dry surface but no fasteners. **Integrated sheathing** replaces"
            " both the wrap and the panel behind it, so the builder compares whole walls, not rolls."
        ),
    ])

    # 7 shelf prices -------------------------------------------------------------------------------
    r.h1("Shelf prices per square foot", new_page=True)
    r.p(
        f"We read {number(f['listings'])} listings of {plural(f['sellers'], 'independent seller')} on {read:%B}"
        f" {read.day}, {read.year}, and divided each price by the area of the roll. The charts show the median: half of"
        " the prices are lower, half are higher. Teal: DuPont. Gray: other brands. The number of listings is in"
        " brackets; with one listing the value is only a signal."
    )

    def price_rows(groups: tuple[str, ...]) -> list[dict]:
        found = sorted((x for x in f["shelf"] if x["category"] in groups), key=lambda x: x["median"])
        return [
            {
                "label": short(x["name"]),
                "value": x["median"],
                "text": (
                    f"${x['median']:.2f} ({x['listings']})"
                    if x["median"] >= 1
                    else f"${x['median']:.3f} ({x['listings']})"
                ),
                "color": st.TEAL if x["own"] else st.MUTED,
            }
            for x in found
        ]

    r.side(
        [
            ("h2", "Wraps, membranes and sheathing"),
            fg.bars(half, price_rows((*WRAPS, "Self-adhered membrane", "Integrated sheathing")), row=15.5),
        ],
        [
            ("h2", "Flashing"),
            fg.bars(half, price_rows(("Flashing", "Flexible flashing")), row=15.5),
            ("h2", "Seam tape and roofing underlayment"),
            fg.bars(half, price_rows(("Seam tape", "Roofing underlayment")), row=15.5),
        ],
    )
    table = [["Our product", "Our price", "Other brands", "Difference", "Brands", "Reading"]]
    reading = {
        "Tyvek HomeWrap": "Premium: prove it with permeance and installed cost",
        "Tyvek DrainWrap": "Below the only drainable rival: room for a price step",
        "Tyvek StuccoWrap": "Below the only drainable rival: room for a price step",
        "DuPont Flashing Tape": "At the level of the group",
        "StraightFlash": "Premium: 270 days UV limit, against 120 for our Flashing Tape",
        "FlexWrap": "Below the only stretch-tape rival",
        "FlexWrap EZ": "Above the only stretch-tape rival: show the installed cost",
    }
    cents = lambda v: f"${v:.3f}" if v < 1 else f"${v:.2f}"
    for name, g in sorted(f["gaps"].items(), key=lambda x: -x[1]["gap"]):
        table.append([
            name,
            cents(g["own_price"]),
            cents(g["other_price"]),
            pct(g["gap"], True, 0),
            str(g["brands"]),
            reading.get(name, ""),
        ])
    r.table(
        table,
        [0.2, 0.1, 0.13, 0.11, 0.08, 0.38],
        title="Price position against other brands of the same type",
        right=(1, 2, 3, 4),
        note=(
            "Other brands: median of the brand prices for the same type of product. Per square foot, also for flashing."
        ),
    )

    # 8 positioning --------------------------------------------------------------------------------
    r.h1("Competitors: what they offer and how we answer", new_page=True)
    r.p(
        "The chart and the table use only published product facts and shelf prices. The answers are our proposals for"
        " sales tools and product work."
    )
    points = [
        x for x in f["shelf"] if x["perms"] and x["category"] in (*WRAPS, "Self-adhered membrane") and x["median"] < 1.2
    ]
    left = {"Tyvek CommercialWrap"}
    group = lambda own: [
        {"x": x["median"], "y": x["perms"], "label": short(x["name"]), "side": "left" if x["product"] in left else None}
        for x in points
        if x["own"] == own
    ]
    r.figure(
        "Vapor permeance against shelf price",
        fg.dots(
            WIDTH,
            158,
            [("DuPont", group(True), st.TEAL), ("Other brands", group(False), st.ORANGE)],
            lambda v: f"${v:.2f}",
            lambda v: f"{v:.0f}",
            "Median shelf price, $ per square foot",
            "Vapor permeance, perms",
        ),
        "Products with a published permeance and a public price. We found no public price for"
        f" {listing([short(x['name']) for x in f['specs'] if x['product'] not in price])}.",
    )
    p = lambda name: (
        f"${price[name]:.2f}"
        if price[name] >= 0.995
        else f"${price[name]:.3f}".rstrip("0") if price[name] >= 0.1 else f"${price[name]:.3f}"
    )
    hw, cw, count = home["perms"], by["CertaWrap"], {x["product"]: x["listings"] for x in f["shelf"]}
    r.table(
        [
            ["Competitor", "What they offer", "Where we are stronger", "Our answer"],
            [
                "Henry",
                (
                    f"Self-adhered Blueskin VP100 ({by['Blueskin VP100']['perms']:.0f} perms,"
                    f" {by['Blueskin VP100']['uv_days']} days UV, can be part of a 15-year system warranty) and"
                    f" low-priced woven wraps ({p('PlyDry Woven')} to {p('WeatherSmart')})"
                ),
                (
                    f"Material price: {p('Tyvek HomeWrap')} against {p('Blueskin VP100')}. No clean, dry surface"
                    f" needed. {hw:.0f} perms"
                ),
                (
                    "Installed-cost sheet: wrap with taped seams against peel-and-stick. Offer CommercialWrap with the"
                    " fluid-applied system where air tightness decides"
                ),
            ],
            [
                "Benjamin Obdyke",
                (
                    f"HydroGap with a 1 mm drainage gap ({by['HydroGap']['perms']:.0f} perms, {p('HydroGap')}), a"
                    f" self-adhered version ({p('HydroGap SA')}) and BenWrap ({p('BenWrap (FlatWrap HP)')})"
                ),
                f"DrainWrap: {by['Tyvek DrainWrap']['perms']:.0f} perms at {p('Tyvek DrainWrap')}, drainage above 98%",
                "Lead with DrainWrap behind siding and stucco. Show drainage and permeance on one page",
            ],
            [
                "CertainTeed",
                (
                    f"CertaWrap: water column of {cw['water_resistance_cm']:.0f} cm, {cw['uv_days']} days UV, lifetime"
                    " limited warranty, sold with roofing and siding"
                ),
                f"Vapor permeance: {hw:.0f} against {cw['perms']:.4g} perms. Also sold in home centers",
                (
                    'Explain drying capacity to siding distributors. Review our warranty wording: "lifetime" is easy to'
                    " sell"
                ),
            ],
            [
                "Barricade",
                (
                    f"Woven wrap at {p('Barricade Wrap')} with {by['Barricade Wrap']['uv_days']} days UV, and R-Wrap"
                    f" ({by['Barricade R-Wrap']['perms']:.0f} perms, {by['Barricade R-Wrap']['uv_days']} days UV)"
                ),
                (
                    f"{hw:.0f} against {by['Barricade Wrap']['perms']:.0f} perms for the low-priced wrap. Easier to"
                    f" find: {count['Tyvek HomeWrap']} public offers against {count['Barricade Wrap']}"
                ),
                (
                    "Treat R-Wrap as the closest rival: similar permeance, longer UV limit. Track its price in our main"
                    " regions"
                ),
            ],
            [
                "Huber ZIP System",
                (
                    f"Panel with built-in barrier ({by['ZIP System 7/16 wall sheathing']['perms']:.0f} perms,"
                    f" {by['ZIP System 7/16 wall sheathing']['uv_days']} days UV, 30-year system warranty) at"
                    f" {p('ZIP System 7/16 wall sheathing')} including the panel"
                ),
                (
                    f"Not tied to one panel. {hw:.0f} perms. FlexWrap costs {p('FlexWrap')} against"
                    f" {p('ZIP System stretch tape')} for their stretch tape"
                ),
                "Compare finished walls, not rolls. Sell flashing and tapes to crews that already use panels",
            ],
        ],
        [0.13, 0.32, 0.24, 0.31],
        size=7.9,
    )
    r.h2("Risks we should watch")
    r.table(
        [
            ["Risk", "Early sign", "Response"],
            [
                "Builders move from wraps to integrated panels",
                "Panel listings and promotions grow at lumberyards in the South",
                "Installed-cost comparison and trial homes with three builders",
            ],
            [
                "Dealers move price-sensitive builders to cheaper wraps",
                f"Dealers quote wraps near {p('Barricade Wrap')} per square foot",
                "Give dealers a good-better-best line instead of discounts",
            ],
            [
                "Resin rises faster than our prices",
                f"Resin index above {resin['value'] * 1.05:,.0f} for two months",
                "Index clause in contracts; price step with 60 days notice",
            ],
            [
                f"Single-family building {'stays weak' if single['change'] < 0 else 'turns down'}",
                f"Starts below {single['value'] * .95:,.0f}K for three months",
                "Shift campaigns to commercial, multifamily and repair work",
            ],
        ],
        [0.34, 0.33, 0.33],
        size=7.9,
    )

    # 9 method -------------------------------------------------------------------------------------
    r.h1("Method, sources and limits", new_page=True)
    r.bullets([
        (
            "**Scores.** Each measure is turned into a rank from 0 to 100, so that one very large state does not decide"
            " the result. The weights are our judgment. On the market page of the application they can be moved, and"
            " the ranking changes at once."
        ),
        (
            "**Building activity.** Homes in large buildings need less wall area per home, so sales per permit use"
            " weighted permits: single-family 1.0, homes in buildings with two to four units 0.55, homes in larger"
            " buildings 0.35."
        ),
        (
            "**Shelf prices.** Price divided by the area of the roll or strip. We take the median per product, then the"
            " median of the other brands. Several home centers do not allow automated reading of their pages, so they"
            " are missing."
        ),
        (
            "**Specifications.** Read from public pages and data sheets. Before use in sales material, each value needs"
            " a check by Technical Service."
        ),
        (
            "**Revisions.** The Census Bureau and the Bureau of Labor Statistics revise recent months. A later run of"
            " this report can show slightly different values."
        ),
        (
            "**Synthetic data.** Own sales, distributors and price elasticities are generated for this project. They"
            " are not results of DuPont."
        ),
    ])
    table = [["Data", "Provider", "Type", "Until", "Read"]]
    for s in f["sources"]:
        if s["kind"] == "Real":
            until = str(s["last_period"] or "")
            table.append([
                s["dataset"],
                s["provider"],
                s["kind"],
                f"{dt.date.fromisoformat(until):%b %Y}" if len(until) == 10 and until[4] == "-" else until or "-",
                day(dt.date.fromisoformat(s["retrieved"][:10])),
            ])
    r.table(table, [0.27, 0.41, 0.08, 0.12, 0.12], title="Sources")
    links = [
        ("Building permits", "www2.census.gov/econ/bps/State/"),
        ("Construction spending", "census.gov/construction/c30/c30index.html"),
        ("Housing starts, mortgage rate", "fred.stlouisfed.org"),
        ("Producer prices", "bls.gov/ppi"),
        ("Product data", "dupont.com/building/weatherization.html"),
    ]
    r.small(
        "Links: "
        + "; ".join(f"{a}: {b}" for a, b in links)
        + ". The data dictionary of the project lists every page with its date."
    )
    r.small(st.DISCLAIMER + " Other product names are trademarks of their owners.")
    return r.save()
