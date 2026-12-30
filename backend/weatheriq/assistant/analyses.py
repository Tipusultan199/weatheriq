"""The questions the assistant can answer. Each analysis runs checked SQL or model results and returns numbers, never guesses.

An answer has: headline, points, actions, table, chart, and sql (the names of the query files used as evidence).
"""

from __future__ import annotations

from .. import db
from ..analytics import market_view, metrics as m
from ..analytics.campaigns_view import by_type
from ..analytics.forecast_view import meta, model_name, outlook
from ..analytics.insights import champion, opportunities, performance
from ..analytics.metrics import Scope
from ..analytics.pricing import customer_prices, profit_effect
from ..text import full_name, listing, number, pct, plural, points, usd


def answer(
    title: str,
    headline: str,
    points_: list[str],
    actions: list[str],
    *,
    table: dict | None = None,
    chart: dict | None = None,
    sql: list[str] | None = None,
    scope: str = "",
    page: str = "",
    note: str = "",
) -> dict:
    return {
        "title": title,
        "headline": headline,
        "points": points_,
        "actions": actions,
        "table": table,
        "chart": chart,
        "sql": sql or [],
        "scope": scope,
        "page": page,
        "note": note,
    }


def table(columns: list[tuple[str, str, str]], rows: list[dict], limit: int = 10) -> dict:
    """columns: (key, label, format)."""
    return {
        "columns": [{"key": k, "label": label, "format": f} for k, label, f in columns],
        "rows": [{k: r.get(k) for k, _, _ in columns} for r in rows[:limit]],
    }


def bars(rows: list[dict], x: str, y: str, name: str, fmt: str, horizontal: bool = True) -> dict:
    return {
        "kind": "bar",
        "horizontal": horizontal,
        "format": fmt,
        "categories": [str(r[x]) for r in rows],
        "series": [{"name": name, "data": [r[y] for r in rows]}],
    }


def _filters(s: Scope) -> str:
    return s.label + "".join(f", {v}" for v in s.filters.values() if v)


def _national(s: Scope, what: str) -> str:
    """Says so when a chosen region or channel cannot be applied to a figure."""
    chosen = [v for v in (s.region, s.channel) if v]
    return f"{what} for the whole country; the filter {listing(chosen)} does not apply." if chosen else ""


def _last_12() -> Scope:
    return m.calendar()["periods"][0]["scope"]


def profit_change(s: Scope, compare: str = "last_year") -> dict:
    prior = s.shifted(-s.months) if compare == "previous" else s.shifted(-12)
    b = m.bridge(s, prior)
    if not b["steps"]:
        return answer(
            "Profit change", f"There is no data for {prior.label} to compare with.", [], [], scope=_filters(s)
        )
    now, before = m.totals(s), m.totals(prior)
    steps = sorted(b["steps"], key=lambda x: x["value"])
    lost, won = [x for x in steps if x["value"] < 0], [x for x in reversed(steps) if x["value"] > 0]
    word = "fell" if b["change"] < 0 else "rose"
    resin = db.rows(
        "SELECT avg(value) FILTER (WHERE month BETWEEN CAST(:a AS date) AND CAST(:b AS date)) AS now, "
        "avg(value) FILTER (WHERE month BETWEEN CAST(:c AS date) AND CAST(:d AS date)) AS before FROM market.macro "
        "WHERE series_id = 'WPU066'",
        a=s.start,
        b=s.end,
        c=prior.start,
        d=prior.end,
    )[0]
    detail = [
        (
            f"Gross margin moved {points(now['gross_margin'] - before['gross_margin'])} to {pct(now['gross_margin'])};"
            f" net sales changed {pct(m.growth(now['net_sales'], before['net_sales']), True)} to"
            f" {usd(now['net_sales'])}."
        ),
        "What took profit away: "
        + (", ".join(f"{x['label'].lower()} {usd(x['value'], True)}" for x in lost[:4]) or "nothing")
        + ".",
        "What added profit: "
        + (", ".join(f"{x['label'].lower()} {usd(x['value'], True)}" for x in won[:3]) or "nothing")
        + ".",
        (
            "Outside view: the real producer price index for plastic resins changed"
            f" {pct(m.growth(resin['now'], resin['before']), True)} between the two periods."
        ),
    ]
    actions = []
    if any(x["key"] == "material_cost" for x in lost[:2]):
        actions.append("Recover cost where demand is least price-sensitive first: flashing and fluid-applied products.")
    if any(x["key"] == "special_discounts" for x in lost):
        actions.append("Stop special discounts without an approval code; start with the flagged distributors.")
    if any(x["key"] == "volume" for x in lost[:3]):
        actions.append("Put growth effort into states with many permits and thin coverage.")
    actions.append("Review resin contracts and index clauses before the next price round.")
    chart = {
        "kind": "waterfall",
        "format": "usd",
        "start": {"name": b["prior_label"], "value": b["start"]},
        "steps": [{"name": x["label"], "value": x["value"]} for x in b["steps"]],
        "end": {"name": b["label"], "value": b["end"]},
    }
    return answer(
        "Why gross profit changed",
        f"Gross profit {word} {pct(abs(b['change'] / b['start']))} from {usd(b['start'])} ({b['prior_label']}) to "
        f"{usd(b['end'])} ({b['label']}).",
        detail,
        actions[:3],
        chart=chart,
        sql=["bridge_base", "totals"],
        scope=_filters(s),
        page="profitability",
        table=table([("label", "Driver", "text"), ("value", "Effect on gross profit", "usd")], b["steps"], 12),
    )


def distributor_discounts(s: Scope) -> dict:
    rows = db.query("distributors", **s.params)
    flagged = [r for r in rows if r["flagged"]]
    if not flagged:
        return answer(
            "Distributor discounts",
            "No distributor is far above the usual special discount rate in this selection.",
            [],
            [],
            sql=["distributors"],
            scope=_filters(s),
            page="customers",
        )
    leak = sum(r["leakage"] for r in flagged)
    total = m.totals(s)["leakage"]
    top = flagged[0]
    return answer(
        "Distributors with excessive discounts",
        f"{len(flagged)} of {len(rows)} distributors get special discounts more than three times the usual rate. They"
        f" account for {usd(leak)} of discount outside the policy.",
        [
            (
                f"The median distributor gets {pct(top['median_rate'], digits=2)} of list sales as special discount."
                f" {top['distributor_name']} ({top['state']}) gets {pct(top['special_rate'])}."
            ),
            (
                f"These {len(flagged)} distributors cause {pct(leak / total, digits=0)} of all special discount outside"
                " the policy."
            ),
            (
                "A discount counts as outside the policy when it has no approval code or is above the limit of its"
                " channel."
            ),
        ],
        [
            "Block special discounts without an approval code in the order system.",
            f"Review the terms of {listing([r['distributor_name'] for r in flagged[:3]])} first.",
            "Replace ad-hoc discounts with a rebate that is paid only when a growth target is met.",
        ],
        table=table(
            [
                ("distributor_name", "Distributor", "text"),
                ("state", "State", "text"),
                ("agreement_tier", "Tier", "text"),
                ("net_sales", "Net sales", "usd"),
                ("special_rate", "Special discount", "pct"),
                ("leakage", "Outside policy", "usd"),
                ("margin", "Contribution margin", "pct"),
            ],
            flagged,
            15,
        ),
        chart=bars(flagged[:12], "distributor_name", "leakage", "Discount outside policy", "usd"),
        sql=["distributors", "totals"],
        scope=_filters(s),
        page="customers",
    )


def price_increases(s: Scope) -> dict:
    rows = db.rows(
        "SELECT * FROM mart.price_actions WHERE decision IN ('Raise', 'Catch up') AND (CAST(:f AS text) IS NULL OR"
        " family = CAST(:f AS text)) ORDER BY contribution_effect DESC",
        f=s.family,
    )
    test = db.rows(
        "SELECT count(*) AS n FROM mart.price_actions WHERE decision = 'Test first' AND (CAST(:f AS text) IS NULL OR"
        " family = CAST(:f AS text))",
        f=s.family,
    )[0]["n"]
    if not rows:
        return answer(
            "Price increases",
            f"No product in {s.family} passes the guardrails for a price increase now.",
            (
                [
                    f"{plural(test, 'product')} could be tested in two regions first, because the data cannot show"
                    " whether sales would hold."
                ]
                if test
                else []
            ),
            [],
            sql=["price_base"],
            page="pricing",
            scope=f"Next 12 months, {s.family}",
        )
    total, low, high = (sum(r[k] for r in rows) for k in ("contribution_effect", "effect_low", "effect_high"))
    names = [r["product_name"] for r in rows[:3]]
    least, most = (pct(f(r["change_pct"] for r in rows), digits=0) for f in (min, max))
    return answer(
        "Products that should receive a price increase",
        f"{plural(len(rows), 'product')} can take an increase of {least if least == most else f'{least} to {most}'},"
        f" worth {usd(total)} of contribution a year (range {usd(low)} to {usd(high)}).",
        [
            f"The largest gains come from {listing(names)}.",
            (
                "The low end of the range assumes customers react 1.5 times more strongly than measured, or as strongly"
                " as the confidence interval allows."
            ),
        ]
        + (
            [
                f"{plural(test, 'more product')} need a regional test first, because the data cannot show whether sales"
                " would hold."
            ]
            if test
            else []
        )
        + ["Products already far above other brands on public reseller pages are left out."],
        [
            "Announce the increase for"
            f" {'these products' if s.family else 'flashing and fluid-applied products first'}, with 60 days of notice."
        ]
        + (["Run a two-region test for the products marked 'Test first'."] if test else [])
        + ["Track units weekly for eight weeks and stop if the drop is larger than planned."],
        table=table(
            [
                ("product_name", "Product", "text"),
                ("list_price", "List price", "usd2"),
                ("change_pct", "Change", "pct"),
                ("new_price", "New price", "usd2"),
                ("elasticity", "Elasticity", "num2"),
                ("contribution_effect", "Contribution a year", "usd"),
                ("reason", "Reason", "text"),
            ],
            rows,
            12,
        ),
        chart=bars(rows[:10], "sku_code", "contribution_effect", "Contribution a year", "usd"),
        sql=["elasticity_panel", "price_base", "market_gap"],
        scope="Next 12 months" + (f", {s.family}" if s.family else ""),
        page="pricing",
        note=_national(s, "List prices are set"),
    )


COST_PARTS = {
    "manufacturing": ["material_cost", "conversion_cost", "overhead_cost"],
    "material": ["material_cost"],
    "freight": ["freight_cost"],
}
SUPPLY = {
    "manufacturing": "Ask Supply Chain for index-linked resin contracts.",
    "material": "Ask Supply Chain for index-linked resin contracts.",
    "freight": "Ask Supply Chain to compare carrier contracts for the longest lanes.",
}


def cost_change(s: Scope, change: float = 0.08, part: str = "manufacturing") -> dict:
    base = Scope(_last_12().start, _last_12().end, s.family, s.region, s.channel)
    t = m.totals(base)
    extra = sum(t[k] for k in COST_PARTS[part]) * change
    gp = t["gross_profit"] - (0 if part == "freight" else extra)
    cm = t["contribution"] - extra
    offset = extra / (t["net_sales"])
    families = m.breakdown(base, "family") if not s.family else []
    hit = []
    for f in families:
        x = m.totals(Scope(base.start, base.end, f["name"], s.region, s.channel))
        e = sum(x[k] for k in COST_PARTS[part]) * change
        hit.append({
            "name": f["name"],
            "effect": -e,
            "before": x["contribution_margin"],
            "after": (x["contribution"] - e) / x["net_sales"],
        })
    hit.sort(key=lambda x: x["after"] - x["before"], reverse=change < 0)  # the most affected family first
    word = "increases" if change >= 0 else "decreases"
    detail = [
        (
            f"Gross margin would move from {pct(t['gross_margin'])} to {pct(gp / t['net_sales'])}, contribution margin"
            f" from {pct(t['contribution_margin'])} to {pct(cm / t['net_sales'])}."
        ),
        (
            f"An average net price increase of {pct(offset)} would cover it if volumes stayed the same."
            if change >= 0
            else (
                f"Net prices could be {pct(-offset)} lower on average before contribution falls below today, if volumes"
                " stayed the same."
            )
        ),
    ]
    if hit:
        detail.append(
            f"{hit[0]['name']} would {'be hit hardest' if change >= 0 else 'gain most'}: contribution margin"
            f" {pct(hit[0]['before'])} to {pct(hit[0]['after'])}."
        )
    detail.append("This is arithmetic on the last 12 months, with prices and volumes unchanged.")
    return answer(
        f"What if {part} cost changes by {pct(change, True, 0)}",
        f"If {part} cost {word} by {pct(abs(change), digits=1 if change * 100 % 1 else 0)}, yearly contribution changes"
        f" by {usd(-extra, True)}, from {usd(t['contribution'])} to {usd(cm)}.",
        detail,
        (
            [
                "Pass the cost on first where demand is inelastic; see the price list on the Pricing page.",
                "Move low-margin roofing products to full truckloads or raise their price.",
                SUPPLY[part],
            ]
            if change >= 0
            else [
                "Keep list prices and let the saving rebuild the margin first.",
                "Offer part of it only where demand is price-sensitive, after a test.",
                "Fix the lower cost in the next supply contract.",
            ]
        ),
        table=table(
            [
                ("name", "Product family", "text"),
                ("effect", "Contribution effect", "usd"),
                ("before", "Margin now", "pct"),
                ("after", "Margin after", "pct"),
            ],
            hit,
        ),
        chart=bars(hit, "name", "effect", "Contribution effect", "usd") if hit else None,
        sql=["totals", "breakdown"],
        scope=_filters(base),
        page="pricing",
    )


def price_change(s: Scope, change: float = 0.03) -> dict:
    base = Scope(_last_12().start, _last_12().end, s.family, s.region, s.channel)
    e = {x["family"]: x for x in db.rows("SELECT * FROM mart.elasticity")}
    rows = []
    for f in m.breakdown(base, "family"):
        x = m.totals(Scope(base.start, base.end, f["name"], s.region, s.channel))
        b = e[f["name"]]["estimate"]
        sales, profit = profit_effect(x, change, b)
        rows.append(
            {"name": f["name"], "elasticity": b, "units": (1 + change) ** b - 1, "sales": sales, "contribution": profit}
        )
    sales, profit = sum(r["sales"] for r in rows), sum(r["contribution"] for r in rows)
    what = s.family or "all product families"
    return answer(
        f"What if prices change by {pct(change, True, 0)}",
        f"A {pct(change, True)} price change on {what} would change net sales by {usd(sales, True)} and contribution by"
        f" {usd(profit, True)} a year.",
        [
            f"{r['name']}: units {pct(r['units'], True)}, contribution {usd(r['contribution'], True)} (elasticity"
            f" {r['elasticity']:.2f})."
            for r in rows[:4]
        ]
        + [
            "Volumes react according to the elasticities measured on"
            f" {Scope(m.calendar()['first'], m.calendar()['last']).months} months of sales; competitors are assumed not"
            " to react."
        ],
        [
            "Use the Pricing Simulator to set a different change per family.",
            "Prefer selective increases over one change for the whole portfolio.",
        ],
        table=table(
            [
                ("name", "Product family", "text"),
                ("elasticity", "Elasticity", "num2"),
                ("units", "Units", "pct"),
                ("sales", "Net sales", "usd"),
                ("contribution", "Contribution", "usd"),
            ],
            rows,
        ),
        chart=bars(rows, "name", "contribution", "Contribution effect", "usd"),
        sql=["totals", "elasticity_panel"],
        scope=_filters(base),
        page="pricing",
    )


def market_opportunities(s: Scope) -> dict:
    rows = db.rows(
        "SELECT * FROM mart.market_scores WHERE CAST(:r AS text) IS NULL OR region = CAST(:r AS text) ORDER BY rank",
        r=s.region,
    )
    top = rows[:3]
    invest = [r for r in rows if r["position"] == "Invest: close the gap"]
    return answer(
        "States with the greatest market opportunity",
        f"{listing([r['state_name'] for r in top])} score highest" + (f" in the {s.region}." if s.region else "."),
        [
            f"{r['state_name']}: {number(r['permits_12m'])} homes permitted in 12 months"
            f" ({pct(r['permit_growth'], True)}), our sales per permit are {pct(r['penetration_index'], digits=0)} of"
            f" the US average, {plural(r['distributors'], 'local distributor')}."
            for r in top
        ]
        + (
            [
                f"Closing the gap to our US average in {plural(len(invest), 'under-served state')} would add about"
                f" {usd(sum(r['headroom_usd'] for r in invest))} of net sales a year."
            ]
            if invest
            else []
        ),
        [
            "Recruit a distributor in the states with fewer than three.",
            "Send the contractor training program there; it has the best measured return with jobsite trials.",
            "Set permit-based sales targets by state.",
        ],
        table=table(
            [
                ("rank", "Rank", "int"),
                ("state_name", "State", "text"),
                ("score", "Score", "num0"),
                ("permits_12m", "Permits, 12 months", "int"),
                ("permit_growth", "Permit growth", "pct"),
                ("penetration_index", "Sales per permit vs US", "pct0"),
                ("distributors", "Distributors", "int"),
                ("headroom_usd", "Sales gap", "usd"),
                ("position", "Position", "text"),
            ],
            rows,
            10,
        ),
        chart=bars(rows[:10], "state_name", "score", "Opportunity score", "num0"),
        sql=["market_base"],
        scope=s.region or "United States",
        page="market",
        note=(
            "Permits, population and rainfall are real public data. Sales, penetration and distributors are synthetic."
        ),
    )


def demand_forecast(s: Scope) -> dict:
    family = s.family or "Total"
    o, info = outlook(family), meta()
    families = [outlook(f["name"]) for f in m.breakdown(_last_12(), "family")] if family == "Total" else []
    peak = m.dt.date.fromisoformat(o["peak_month"])
    detail = [
        f"Demand peaks in {peak:%B %Y} with {number(o['peak_units'])} units.",
        (
            f"The model ({model_name(info['champion'])}) had an error of {pct(info['test_wape'][info['champion']])} per"
            " family and month on a test year it had never seen; the simple 'same as last year' forecast had"
            f" {pct(info['test_wape']['Seasonal naive'])}."
        ),
        f"In that test year {pct(info['test_coverage']['80'], digits=0)} of the months fell inside the 80% range.",
    ]
    if families:
        up, low = max(families, key=lambda x: x["growth"]), min(families, key=lambda x: x["growth"])
        detail.insert(
            1,
            f"Strongest: {up['family']} ({pct(up['growth'], True)}). Weakest: {low['family']}"
            f" ({pct(low['growth'], True)}).",
        )
    lines = [
        {"month": r["month"][:7], "forecast": r["forecast"], "low": r["lo80"], "high": r["hi80"]} for r in o["months"]
    ]
    return answer(
        "Expected demand for the next 12 months",
        f"{'Total demand' if family == 'Total' else family + ' demand'} is expected to be {number(o['next_12'])} units,"
        f" {pct(o['growth'], True)} against the last 12 months.",
        detail,
        [
            "Plan material and shifts for the peak from three months before.",
            "Use the order proposals on the Forecast page for positions at risk.",
            "Refresh the forecast each month when new permit data arrives.",
        ],
        table=table(
            [
                ("month", "Month", "text"),
                ("forecast", "Forecast", "int"),
                ("low", "Low (80%)", "int"),
                ("high", "High (80%)", "int"),
            ],
            lines,
            12,
        ),
        chart={
            "kind": "line",
            "format": "int",
            "categories": [r["month"] for r in lines],
            "series": [
                {"name": "Forecast", "data": [r["forecast"] for r in lines]},
                {"name": "Low (80%)", "data": [r["low"] for r in lines], "light": True},
                {"name": "High (80%)", "data": [r["high"] for r in lines], "light": True},
            ],
        },
        sql=["forecast_outlook", "units_by_month"],
        scope=f"{lines[0]['month']} to {lines[-1]['month']}" + (f", {s.family}" if s.family else ""),
        page="forecast",
        note=_national(s, "Demand is forecast"),
    )


def low_profit_customers(s: Scope) -> dict:
    everyone = db.query("customers", **s.params)
    rows = [r for r in everyone if r["segment"] == "Fix profitability"]
    others = [r for r in everyone if r["segment"] != "Fix profitability"]
    if not rows:
        return answer(
            "Customers with high revenue and low profit",
            "No large customer earns clearly less than average in this selection.",
            [],
            [],
            sql=["customers"],
            scope=_filters(s),
            page="customers",
        )
    average = rows[0]["average_margin"]
    sales = sum(r["net_sales"] for r in rows)
    margin = sum(r["contribution"] for r in rows) / sales
    top = sorted(rows, key=lambda r: -r["net_sales"])[:12]
    plan = {c["customer_id"]: c for c in customer_prices()}
    value = sum(plan[r["customer_id"]]["contribution_effect"] for r in rows if r["customer_id"] in plan)
    return answer(
        "Customers with high revenue and low profit",
        f"{len(rows)} of the largest 20% of customers earn a contribution margin of {pct(margin)}; the average is"
        f" {pct(average)}. They buy {usd(sales)}.",
        [
            (
                f"Largest: {top[0]['customer_name']} ({top[0]['state']}) with {usd(top[0]['net_sales'])} of net sales"
                f" at {pct(top[0]['margin'])}."
            ),
            (
                f"Rush orders are {pct(sum(r['rush_share'] for r in rows) / len(rows), digits=0)} of their order lines"
                " on average; for other customers it is"
                f" {pct(sum(r['rush_share'] for r in others) / max(len(others), 1), digits=0)}. Returns and discounts"
                " also play a part."
            ),
            f"Bringing discounts and rush freight closer to their peers is worth {usd(value)} a year.",
        ],
        [
            "Charge for rush orders or set a minimum order size.",
            "Tie the next discount round to order size and return rate.",
            "Give each of these accounts an owner and a margin target.",
        ],
        table=table(
            [
                ("customer_name", "Customer", "text"),
                ("state", "State", "text"),
                ("net_sales", "Net sales", "usd"),
                ("margin", "Contribution margin", "pct"),
                ("rush_share", "Rush orders", "pct"),
                ("returns", "Returns", "usd"),
                ("distributor_name", "Distributor", "text"),
            ],
            top,
            12,
        ),
        chart=bars(top[:10], "customer_name", "margin", "Contribution margin", "pct"),
        sql=["customers", "customer_prices"],
        scope=_filters(s),
        page="customers",
    )


def sales_performance(s: Scope, by: str = "family") -> dict:
    k = m.kpis(s)["metrics"]
    if k["net_sales"]["value"] is None:
        return answer("Sales", "There are no sales in this selection.", [], [], scope=_filters(s))
    rows = m.breakdown(s, by)
    grown = [r for r in rows if r["growth"] is not None and r["net_sales"] > 0.01 * k["net_sales"]["value"]]
    detail = [
        (
            f"Gross profit: {usd(k['gross_profit']['value'])} ({pct(k['gross_margin']['value'])}). Contribution:"
            f" {usd(k['contribution']['value'])} ({pct(k['contribution_margin']['value'])})."
        ),
        f"Units: {number(k['units']['value'])}. Average net price: {usd(k['asp']['value'])} per unit.",
    ]
    if grown:
        up, low = max(grown, key=lambda r: r["growth"]), min(grown, key=lambda r: r["growth"])
        detail.append(
            f"Fastest growth: {up['name']} ({pct(up['growth'], True)}). Slowest: {low['name']}"
            f" ({pct(low['growth'], True)})."
        )
    if k["net_sales"].get("budget"):
        detail.append(f"Against budget: {pct(k['net_sales']['budget_variance'], True)}.")
    label = {"family": "Product family", "state": "State", "region": "Region", "channel": "Channel", "sku": "SKU"}[by]
    yoy = k["net_sales"]["yoy"]
    return answer(
        f"Sales by {label.lower()}",
        f"Net sales were {usd(k['net_sales']['value'])}"
        + (f", {pct(yoy, True)} vs. the year before." if yoy is not None else "."),
        detail,
        ["Open the Sales page to drill down from region to state and from family to product."],
        table=table(
            [
                ("name", label, "text"),
                ("net_sales", "Net sales", "usd"),
                ("growth", "Growth", "pct"),
                ("gross_margin", "Gross margin", "pct"),
                ("contribution", "Contribution", "usd"),
            ],
            rows,
            12,
        ),
        chart=bars(rows[:10], "name", "net_sales", "Net sales", "usd"),
        sql=["totals", "breakdown"],
        scope=_filters(s),
        page="sales",
    )


def inventory_risks(s: Scope) -> dict:
    rows = [r for r in db.query("inventory_plan", model=champion()) if not s.family or r["family"] == s.family]
    risk = sorted((r for r in rows if r["status"] == "Stock-out risk"), key=lambda r: r["days_of_supply"] or 0)
    over = sorted((r for r in rows if r["status"] == "Overstock"), key=lambda r: -r["stock_value"])
    lines = [r | {"item": f"{r['sku_code']} in {r['location']}"} for r in risk]
    return answer(
        "Inventory risks",
        f"{len(risk)} of {len(rows)} stock positions could run out before a new order arrives, while"
        f" {usd(sum(r['stock_value'] for r in over))} is tied up in {len(over)} overstocked positions.",
        (
            [
                f"Most urgent: {lines[0]['item']} with {number(lines[0]['days_of_supply'])} days of supply and a lead"
                f" time of {lines[0]['lead_time_days']} days."
            ]
            if lines
            else []
        )
        + (
            [f"Largest overstock: {over[0]['sku_code']} in {over[0]['location']} ({usd(over[0]['stock_value'])})."]
            if over
            else []
        )
        + ["Supply is measured against the demand forecast, not past sales."],
        [
            "Place the proposed orders for the urgent positions this week.",
            "Move overstock between centers before buying more.",
            "Use overstock for a short promotion in a price-sensitive family.",
        ],
        table=table(
            [
                ("item", "Position", "text"),
                ("closing_units", "On hand", "int"),
                ("days_of_supply", "Days of supply", "int"),
                ("lead_time_days", "Lead time", "int"),
                ("order_units", "Order proposal", "int"),
            ],
            lines,
            12,
        ),
        chart=bars(lines[:10], "item", "days_of_supply", "Days of supply", "int") if lines else None,
        sql=["inventory_plan"],
        scope="End of last month",
        page="forecast",
    )


def campaign_returns(s: Scope) -> dict:
    rows = by_type()
    good, bad = [r for r in rows if r["roi"] > 0], [r for r in rows if r["roi"] <= 0]
    return answer(
        "Marketing campaign return",
        f"{rows[0]['campaign_type']} campaigns returned most: {pct(rows[0]['roi'], digits=0)} on spend. "
        + (
            f"{listing([r['campaign_type'] for r in bad]).capitalize()} campaigns did not pay back."
            if bad
            else "Every campaign type paid back."
        ),
        [
            f"{r['campaign_type']}: {r['campaigns']} campaigns, uplift {pct(r['uplift'])}, {usd(r['spend'])} spent,"
            f" {usd(r['incremental_profit'])} of extra contribution."
            for r in rows[:4]
        ]
        + [
            "Uplift is measured against regions without the campaign. A single campaign is a noisy measurement; judge"
            " by type."
        ],
        (
            [
                f"Move budget from {listing([r['campaign_type'].lower() for r in bad])} to"
                f" {listing([r['campaign_type'].lower() for r in good[:2]])}."
            ]
            if bad and good
            else []
        )
        + ["Keep one region without the campaign each time, so the effect can be measured."],
        table=table(
            [
                ("campaign_type", "Campaign type", "text"),
                ("campaigns", "Campaigns", "int"),
                ("spend", "Spend", "usd"),
                ("uplift", "Order uplift", "pct"),
                ("incremental_profit", "Extra contribution", "usd"),
                ("roi", "Return on spend", "pct0"),
            ],
            rows,
        ),
        chart=bars(rows, "campaign_type", "roi", "Return on spend", "pct"),
        sql=["campaign_panel"],
        scope="All campaigns since 2021",
        page="campaigns",
    )


def product_data(s: Scope) -> dict:
    score = db.query("listing_score")
    issues = db.rows(
        "SELECT issue, count(*) AS n, count(*) FILTER (WHERE severity = 'High') AS high FROM app.listing_issues WHERE"
        " status IN ('Open', 'In review') GROUP BY issue ORDER BY n DESC"
    )
    total = sum(r["score"] * r["listings"] for r in score) / sum(r["listings"] for r in score)
    n = sum(r["n"] for r in issues)
    detail = [f"Weakest system: {score[0]['system']} with a score of {number(score[0]['score'])}."]
    if issues:
        detail.append(
            f"Most common problem: {issues[0]['issue'].lower()} ({issues[0]['n']}). {sum(r['high'] for r in issues)}"
            " issues have high severity."
        )
    return answer(
        "Product data quality",
        f"The product data score is {number(total, 1)} of 100, with {n} open issues in"
        f" {sum(r['listings'] for r in score)} listings.",
        detail,
        [
            "Correct high-severity specification errors first; they reach customers.",
            "Remove discontinued products from distributor portals.",
        ],
        table=table(
            [("issue", "Problem", "text"), ("n", "Open issues", "int"), ("high", "High severity", "int")], issues
        ),
        chart=bars(score, "system", "score", "Score", "num0"),
        sql=["listing_checks", "listing_score"],
        scope="All listing systems",
        page="product-data",
    )


def ecoshield(s: Scope) -> dict:
    from ..analytics.ecoshield import business_case

    c = business_case()
    b, worst, best = c["base"], c["scenarios"]["Worst case"], c["scenarios"]["Best case"]
    return answer(
        "EcoShield business case",
        f"The expected case has a net present value of {usd(b['npv'])} and an internal rate of return of"
        f" {pct(b['irr'])}, with payback after {number(b['payback_years'], 1)} years.",
        [
            f"Range: {usd(worst['npv'])} in the worst case to {usd(best['npv'])} in the best case.",
            (
                f"The case breaks even at {pct(c['npv_zero']['volume_factor'], digits=0)} of planned volume or a price"
                f" premium of {pct(c['npv_zero']['price_premium'])}."
            ),
            f"Investment before the first sale: {usd(b['investment'])}.",
        ],
        [
            "Approve the validation phase only; release the line conversion at Gate 2.",
            "Measure the accepted price premium and the switching from HomeWrap in the pilot.",
        ],
        table=table(
            [
                ("year", "Year", "year"),
                ("rolls", "Rolls", "int"),
                ("net_sales", "Net sales", "usd"),
                ("operating_profit", "Operating profit", "usd"),
                ("cash_flow", "Cash flow", "usd"),
            ],
            b["years"],
        ),
        chart=bars(
            [y | {"year": str(y["year"])} for y in b["years"]],
            "year",
            "cash_flow",
            "Cash flow",
            "usd",
            horizontal=False,
        ),
        sql=["ecoshield_base"],
        scope="2027 to 2032",
        page="commercialization",
        note="EcoShield is a hypothetical product. All inputs are planning assumptions.",
    )


def competitors(s: Scope) -> dict:
    walls = (
        "Mechanically attached wrap",
        "Drainable wrap",
        "Commercial wrap",
        "Self-adhered membrane",
        "Integrated sheathing",
    )
    rows = sorted(
        (r | {"price": r["median"], "n": r["listings"]} for r in db.query("shelf_prices") if r["category"] in walls),
        key=lambda r: r["price"],
    )
    own = next(r for r in rows if r["product"] == "Tyvek HomeWrap")
    peers = [r for r in rows if r["category"] == own["category"] and r["brand"] != "DuPont"]
    specs, read = db.query("published_permeance"), market_view.prices_read()
    return answer(
        "Competitor comparison",
        f"On public reseller pages Tyvek HomeWrap costs ${own['price']:.3f} per square foot (median of {own['n']}"
        f" prices). Comparable wraps cost ${min(p['price'] for p in peers):.3f} to"
        f" ${max(p['price'] for p in peers):.3f}.",
        [f"{full_name(p['brand'], p['product'])}: ${p['price']:.3f} per square foot." for p in peers]
        + [
            (
                f"Highest vapor permeance in the comparison: {full_name(specs[0]['brand'], specs[0]['product'])} with"
                f" {number(specs[0]['perms'])} perms."
            ),
            "Sheathing with a built-in barrier replaces a structural panel, so its price is not like for like.",
        ],
        [
            "Defend the premium with permeance, installation speed and warranty, not with discounts.",
            "Check prices again each quarter; public prices change often.",
        ],
        table=table(
            [
                ("brand", "Brand", "text"),
                ("product", "Product", "text"),
                ("category", "Category", "text"),
                ("price", "$ per sq ft", "usd3"),
                ("n", "Prices read", "int"),
            ],
            rows,
            14,
        ),
        chart=bars(
            [r | {"label": full_name(r["brand"], r["product"])} for r in rows], "label", "price", "$ per sq ft", "usd3"
        ),
        sql=["shelf_prices", "published_permeance"],
        scope=f"Public prices read on {read:%B} {read.day}, {read.year}",
        page="market",
        note="Real public data. No market share is estimated.",
    )


CHECKS = {
    "Material cost": "Ask Purchasing which resin and film prices changed, and check the index clauses.",
    "Freight": "Ask Logistics for the lanes and carriers behind the higher freight.",
    "Returns": "Ask Quality to check the products with a jump in returns.",
    "Discounts": "Ask Sales Operations to confirm the new special discounts.",
}


def anomalies(s: Scope) -> dict:
    rows = db.rows("SELECT * FROM mart.anomalies ORDER BY impact_usd DESC")
    return answer(
        "Unusual movements",
        f"{len(rows)} measures moved far outside their usual range in the last six months.",
        [r["message"] for r in rows[:5]],
        [CHECKS[a] for a in dict.fromkeys(r["area"] for r in rows) if a in CHECKS],
        table=table(
            [
                ("area", "Area", "text"),
                ("item", "Item", "text"),
                ("value", "Now", "pct"),
                ("usual", "Usual", "pct"),
                ("impact_usd", "Impact", "usd"),
            ],
            rows,
            15,
        ),
        chart=bars(rows[:8], "item", "impact_usd", "Impact", "usd"),
        sql=["anomaly_series"],
        scope="Last six months",
        page="reports",
    )


def rebates(s: Scope) -> dict:
    rows = db.query("rebates", start=s.start, end=s.end)
    if not rows:
        return answer(
            "Rebates",
            "There are no rebate statements in this period.",
            [],
            [],
            sql=["rebates"],
            scope=s.label,
            page="profitability",
        )
    total = {
        k: sum(r[k] or 0 for r in rows)
        for k in ("eligible_sales", "accrued", "earned", "paid", "overpaid", "over_accrued")
    }
    wrong = sorted((r for r in rows if (r["overpaid"] or 0) > 0), key=lambda r: -r["overpaid"])
    over = sorted(rows, key=lambda r: -r["over_accrued"])[:10]
    return answer(
        "Customer rebates",
        f"{usd(total['accrued'])} of rebates was accrued and {usd(total['earned'])} was earned on"
        f" {usd(total['eligible_sales'])} of sales.",
        [
            (
                f"{len(wrong)} partners were paid {usd(total['overpaid'])} more than they earned."
                if wrong
                else "No partner was paid more than earned."
            ),
            f"Accruals are {usd(abs(total['over_accrued']))} "
            + (
                "above earned rebates, because some partners miss the volume of their tier."
                if total["over_accrued"] >= 0
                else "below earned rebates, because growth bonuses are not accrued on orders."
            ),
        ],
        [
            "Recover the overpaid amounts in the next statement.",
            "Move partners to the tier they reach, at the yearly review.",
        ],
        table=table(
            [
                ("partner", "Partner", "text"),
                ("agreement_tier", "Contract tier", "text"),
                ("earned_tier", "Tier reached", "text"),
                ("accrued", "Accrued", "usd"),
                ("earned", "Earned", "usd"),
                ("paid", "Paid", "usd"),
                ("overpaid", "Overpaid", "usd"),
            ],
            wrong or over,
            12,
        ),
        chart=bars(over, "partner", "over_accrued", "Accrued above earned", "usd"),
        sql=["rebates"],
        scope=s.label,
        page="profitability",
    )


def executive_summary(s: Scope) -> dict:
    k = m.kpis(s)
    happened, ideas = performance(s, k), opportunities()
    n = k["metrics"]
    yoy = n["net_sales"]["yoy"]
    return answer(
        f"Executive summary for {s.label}",
        f"Net sales {usd(n['net_sales']['value'])}"
        + (f" ({pct(yoy, True)})" if yoy is not None else "")
        + f", gross profit {usd(n['gross_profit']['value'])}, contribution margin"
        f" {pct(n['contribution_margin']['value'])}.",
        [f"{x['title']}. {x['detail']}" for x in happened],
        [f"{x['title']}: {usd(x['impact_usd'])}." for x in ideas[:4]],
        table=table([("title", "Opportunity", "text"), ("impact_usd", "Yearly value", "usd")], ideas),
        sql=["totals", "budget", "bridge_base"],
        chart=bars(ideas, "title", "impact_usd", "Yearly value", "usd"),
        scope=_filters(s),
        page="overview",
    )


def state_profile(s: Scope, state: str = "TX") -> dict:
    r = db.rows("SELECT * FROM mart.market_scores WHERE state = :s", s=state)[0]
    top = db.rows(
        "SELECT family AS name, sum(net_sales) AS net_sales, sum(contribution) / sum(net_sales) AS margin FROM"
        " mart.sales_cube WHERE state = :s AND month BETWEEN CAST(:a AS date) AND CAST(:b AS date) GROUP BY family"
        " ORDER BY net_sales DESC",
        s=state,
        a=s.start,
        b=s.end,
    )
    now, before = (
        db.rows(
            "SELECT sum(net_sales) AS net_sales, sum(contribution) AS contribution FROM mart.sales_cube WHERE state ="
            " :s AND month BETWEEN CAST(:a AS date) AND CAST(:b AS date)",
            s=state,
            a=x.start,
            b=x.end,
        )[0]
        for x in (s, s.shifted(-12))
    )
    grown = m.growth(now["net_sales"], before["net_sales"])
    asked = (
        [
            f"{s.label}: net sales {usd(now['net_sales'])}"
            + (f" ({pct(grown, True)} vs. last year)" if grown is not None else "")
            + f", contribution margin {pct(m.ratio(now['contribution'], now['net_sales']))}."
        ]
        if now["net_sales"] and s.label != _last_12().label
        else []
    )
    return answer(
        f"{r['state_name']} market profile",
        f"{r['state_name']} ranks {r['rank']} of 50 with a score of {number(r['score'])}. Position:"
        f" {r['position'].lower()}.",
        asked
        + [
            (
                f"Real activity: {number(r['permits_12m'])} homes permitted in 12 months"
                f" ({pct(r['permit_growth'], True)}), {number(r['permits_per_1000'], 1)} per 1,000 residents."
            ),
            (
                f"Our sales in 12 months: {usd(r['net_sales_12m'])} ({pct(r['sales_growth'], True)}),"
                f" {pct(r['penetration_index'], digits=0)} of the US average per permit."
            ),
            (
                f"{plural(r['distributors'], 'local distributor')}. Sales gap to the US average:"
                f" {usd(r['headroom_usd'])} a year."
            ),
        ],
        [
            (
                "Recruit a local distributor."
                if r["distributors"] < 3
                else "Work with the existing distributors on share of wallet."
            ),
            "Compare with neighboring states on the Market page.",
        ],
        table=table(
            [
                ("name", "Product family", "text"),
                ("net_sales", "Net sales", "usd"),
                ("margin", "Contribution margin", "pct"),
            ],
            top,
        ),
        chart=bars(top, "name", "net_sales", "Net sales", "usd"),
        sql=["market_base"],
        scope=s.label,
        page="market",
        note="Permits and population are real public data. Sales and distributors are synthetic.",
    )


ANALYSES = {
    "profit_change": profit_change,
    "distributor_discounts": distributor_discounts,
    "price_increases": price_increases,
    "cost_change": cost_change,
    "price_change": price_change,
    "market_opportunities": market_opportunities,
    "state_profile": state_profile,
    "demand_forecast": demand_forecast,
    "low_profit_customers": low_profit_customers,
    "sales_performance": sales_performance,
    "inventory_risks": inventory_risks,
    "campaign_returns": campaign_returns,
    "product_data": product_data,
    "ecoshield": ecoshield,
    "competitors": competitors,
    "anomalies": anomalies,
    "rebates": rebates,
    "executive_summary": executive_summary,
}
