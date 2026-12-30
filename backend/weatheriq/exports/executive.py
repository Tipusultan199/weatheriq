"""Monthly executive report. Excel, PowerPoint and PDF show the same data for the filters chosen on screen."""

from __future__ import annotations

import datetime as dt

from .. import db
from ..analytics import metrics as m
from ..analytics.forecast_view import history, meta as forecast_meta, model_name, outlook
from ..analytics.insights import champion, market_note, opportunities, performance
from ..analytics.launch import workday
from ..analytics.metrics import Scope, ratio
from ..config import SYNTHETIC_NOTE
from ..text import listing, month, number, pct, plural, points, usd
from . import figures, pages
from .excel import Book, Col
from .slides import INNER, LEFT, Deck, Pt
from .style import BLUE, BRAND_SOFT, DEFINITIONS, DISCLAIMER, INK2, MUTED, SERIES, TEAL, floor_axis, short

KPIS = [  # key, label, format, has a budget
    ("net_sales", "Net sales", "usd", True),
    ("gross_profit", "Gross profit", "usd", True),
    ("contribution", "Contribution", "usd", False),
    ("units", "Units", "num", True),
    ("gross_margin", "Gross margin", "pct", False),
    ("contribution_margin", "Contribution margin", "pct", False),
    ("asp", "Average selling price", "usd2", False),
    ("realization", "Price realization", "pct", False),
]


class NoData(ValueError):
    """The filters leave no sales."""


def collect(s: Scope) -> dict:
    """Everything the report shows."""
    k = m.kpis(s)
    if not k["totals"].get("net_sales"):
        raise NoData("No sales match these filters.")
    wide = Scope(
        max(m.calendar()["first"], min(s.start, m.add_months(s.end, -11))), s.end, s.family, s.region, s.channel
    )
    plan = {b["month"]: b for b in m.budget(wide)}
    prior = {r["month"]: r for r in m.monthly(wide.shifted(-12))}
    months = []
    for r in m.monthly(wide):
        d = dt.date.fromisoformat(r["month"])
        months.append(
            r | {
                "in_period": "Yes" if d >= s.start else "No",
                "last": prior.get(m.add_months(d, -12).isoformat(), {}),
                "budget": plan.get(r["month"], {}),
            }
        )
    from ..api.pages import products

    skus = products(s)["products"]
    actions = {a["sku_code"]: a for a in db.rows("SELECT * FROM mart.price_actions")}
    risk = [r for r in db.query("inventory_plan", model=champion()) if not s.family or r["family"] == s.family]
    return {
        "scope": s,
        "label": s.label,
        "filters": ", ".join(v for v in (s.family, s.region, s.channel) if v) or "All products, regions and channels",
        "kpis": k["metrics"],
        "totals": k["totals"],
        "months": months,
        "bridge": m.bridge(s),
        "waterfall": m.waterfall(k["totals"]),
        "products": skus,
        "families": m.breakdown(s, "family"),
        "channels": m.breakdown(s, "channel"),
        "insights": performance(s, k) + [market_note(s)],
        "opportunities": opportunities(),
        "customers": m.fair(db.query("customers", **s.params), s)[:100],
        "distributors": db.query("distributors", **s.params),
        "review": [
            r
            for r in db.query(
                "distributors",
                **Scope(
                    m.add_months(m.calendar()["last"], -11), m.calendar()["last"], s.family, s.region, s.channel
                ).params,
            )
            if r["flagged"]
        ],
        "actions": sorted(
            (a for a in actions.values() if a["change_pct"] > 0 and (not s.family or a["family"] == s.family)),
            key=lambda a: -a["contribution_effect"],
        ),
        "meta": forecast_meta(),
        "outlook": outlook(s.family or "Total"),
        "history": history(s.family or "Total"),
        "stock": {
            k: [r for r in risk if r["status"] == k] for k in ("Stock-out risk", "Order now", "Healthy", "Overstock")
        },
        "checks": db.rows("SELECT count(*) AS n, count(*) FILTER (WHERE passed) AS passed FROM audit.checks")[0],
        "today": dt.date.today(),
    }


def excel(d: dict) -> bytes:
    b = Book("WeatherIQ executive report", d["label"])
    summary = b.sheet(
        "Summary",
        "WeatherIQ executive report",
        f"{d['label']}. {d['filters']}.",
        [30, 15, 15, 12, 15, 14, 3, 13, 13, 13, 13, 13],
        "#00A19B",
    )
    monthly = b.sheet(
        "Monthly",
        "Monthly results",
        "Last year and budget next to each month. The Summary adds up the months marked Yes.",
        tab="#27559C",
    )
    bridge = b.sheet(
        "Profit bridge",
        "Why gross profit changed",
        f"{d['label']} against {d['bridge']['prior_label']}",
        [30, 16, 16, 13, 13, 13, 13, 13, 10],
        "#27559C",
    )
    price = b.sheet("Price waterfall", "From list price to contribution", d["label"], [30, 16, 13, 12], "#27559C")
    products = b.sheet("Products", "Products", d["label"], tab="#27559C")
    customers = b.sheet(
        "Customers", "Largest customers", f"{d['label']}. The first {len(d['customers'])} by net sales.", tab="#27559C"
    )
    partners = b.sheet(
        "Distributors",
        "Distributors and special discounts",
        f"{d['label']}. Marked: far more special discount than other distributors.",
        tab="#27559C",
    )
    actions = b.sheet(
        "Actions",
        "Recommended price changes",
        "Based on the last 12 months and measured price elasticities. Contribution is per year.",
        tab="#E0891B",
    )
    notes = b.sheet("Notes", "Definitions and data", "", [26, 110], "#B3BECB")

    # monthly --------------------------------------------------------------------------------------
    rows = []
    for r in d["months"]:
        q = (
            {"month": r["month"], "in_period": r["in_period"]}
            | {k: r[k] for k in ("gross_sales", "net_sales", "gross_profit", "contribution", "units")}
        )
        q |= {
            f"last_{k}": r["last"].get(k) for k in ("gross_sales", "net_sales", "gross_profit", "contribution", "units")
        } | {f"plan_{k}": r["budget"].get(k) for k in ("net_sales", "gross_profit", "units")}
        q["growth"] = r["net_sales"] / q["last_net_sales"] - 1 if q["last_net_sales"] else "n/a"
        q["to_plan"] = r["net_sales"] / q["plan_net_sales"] - 1 if q["plan_net_sales"] else "n/a"
        q["margin"], q["last_margin"] = (
            ratio(r["gross_profit"], r["net_sales"]),
            ratio(q["last_gross_profit"], q["last_net_sales"]) or "n/a",
        )
        rows.append(q)
    amounts = [
        ("gross_sales", "List sales", "usd"),
        ("net_sales", "Net sales", "usd"),
        ("gross_profit", "Gross profit", "usd"),
        ("contribution", "Contribution", "usd"),
        ("units", "Units", "num"),
    ]
    cols = (
        [Col("month", "Month", "month", 11), Col("in_period", "In period", "center", 9)]
        + [Col(k, t, f, 13) for k, t, f in amounts]
        + [Col(f"last_{k}", f"Last year: {t.lower()}", f, 13) for k, t, f in amounts]
        + [
            Col("plan_net_sales", "Budget: net sales", "usd", 13),
            Col("plan_gross_profit", "Budget: gross profit", "usd", 13),
            Col("plan_units", "Budget: units", "num", 12),
        ]
        + [
            Col("growth", "Net sales vs. last year", "change", 11, lambda r: f'=IF(I{r}>0,D{r}/I{r}-1,"n/a")'),
            Col("to_plan", "Net sales vs. budget", "change", 11, lambda r: f'=IF(M{r}>0,D{r}/M{r}-1,"n/a")'),
            Col("margin", "Gross margin", "pct", 10, lambda r: f"=E{r}/D{r}"),
            Col("last_margin", "Gross margin last year", "pct", 10, lambda r: f'=IF(I{r}>0,J{r}/I{r},"n/a")'),
        ]
    )
    first, last = b.table(monthly, 3, 0, cols, rows)
    monthly.freeze_panes(4, 2)
    for c in "PQ":
        b.good_bad(monthly, f"{c}{first + 1}:{c}{last + 1}")
    has_last, has_plan = bool(rows[-1]["last_net_sales"]), bool(rows[-1]["plan_net_sales"])

    # summary --------------------------------------------------------------------------------------
    b.note(summary, 2, 0, SYNTHETIC_NOTE)
    for j, t in enumerate(["Key figure", "This period", "Last year", "Change", "Budget", "Against budget"]):
        summary.write_string(4, j, t, b.head(j > 0))
    total = lambda c: f'SUMIFS(Monthly!${c}${first + 1}:${c}${last + 1},Monthly!$B${first + 1}:$B${last + 1},"Yes")'
    now, before, plan = (
        dict(zip([a[0] for a in amounts], "CDEFG")),
        dict(zip([a[0] for a in amounts], "HIJKL")),
        {"net_sales": "M", "gross_profit": "N", "units": "O"},
    )
    parts = {
        "gross_margin": ("gross_profit", "net_sales"),
        "contribution_margin": ("contribution", "net_sales"),
        "asp": ("net_sales", "units"),
        "realization": ("net_sales", "gross_sales"),
    }
    for i, (k, label, kind, budgeted) in enumerate(KPIS):
        r, v = 5 + i, d["kpis"][k]
        line = {"bottom": 1, "bottom_color": "#E1E7ED"}
        b.put(summary, r, 0, label, b.f(bold=True, **line))
        make = lambda c, k=k: f"={'/'.join(total(c[x]) for x in parts.get(k, (k,)))}"
        b.put(summary, r, 1, v["value"], b.f(kind, bold=True, **line), make(now))
        known = v.get("prior") is not None
        b.put(
            summary,
            r,
            2,
            v["prior"] if known else "n/a",
            b.f(kind, align="right", **line),
            make(before) if known else None,
        )
        share = kind == "pct"
        change = (v["change"] * 100 if share else v["yoy"]) if known else "n/a"
        b.put(
            summary,
            r,
            3,
            change,
            b.f("pts" if share else "change", align="right", **line),
            (f"=(B{r + 1}-C{r + 1})*100" if share else f"=B{r + 1}/C{r + 1}-1") if known else None,
        )
        with_plan = budgeted and v.get("budget")
        b.put(
            summary,
            r,
            4,
            v["budget"] if with_plan else None,
            b.f(kind, **line),
            f"={total(plan[k])}" if with_plan else None,
        )
        b.put(
            summary,
            r,
            5,
            v["budget_variance"] if with_plan else None,
            b.f("change", **line),
            f"=B{r + 1}/E{r + 1}-1" if with_plan else None,
        )
    b.good_bad(summary, "D6:D13")
    b.good_bad(summary, "F6:F13")
    b.section(summary, 14, 0, "What happened")
    for i, x in enumerate(d["insights"]):
        summary.merge_range(15 + i, 0, 15 + i, 5, "", b.f("wrap"))
        summary.write_rich_string(15 + i, 0, b.f(bold=True), x["title"] + ". ", b.f(), x["detail"], b.f("wrap"))
        summary.set_row(15 + i, 28)
    at = 16 + len(d["insights"])
    b.section(summary, at, 0, "Opportunities, whole business")
    for i, x in enumerate(d["opportunities"]):
        r = at + 1 + i
        summary.merge_range(r, 0, r, 4, "", b.f("wrap"))
        summary.write_rich_string(r, 0, b.f(bold=True), x["title"] + ". ", b.f(), x["detail"], b.f("wrap"))
        b.put(summary, r, 5, x["impact_usd"], b.f("usd", valign="top"))
        summary.set_row(r, 28)
    b.note(
        summary,
        at + 1 + len(d["opportunities"]),
        0,
        "The amounts measure different things (contribution, net sales, stock value), so they are not added up.",
    )
    c = b.chart("column", "Net sales by month ($ million)", fmt="#,##0,,", size=(610, 270), cat_format="mmm \\'yy")
    b.series(c, "Monthly", "Net sales", (first, last), 0, 3, gap=60)
    if has_plan or has_last:
        extra = b.wb.add_chart({"type": "line"})
        if has_plan:
            b.series(extra, "Monthly", "Budget", (first, last), 0, 12, SERIES[1], line=True, dash=True)
        if has_last:
            b.series(extra, "Monthly", "Last year", (first, last), 0, 8, MUTED, line=True)
        c.combine(extra)
    summary.insert_chart("H5", c, {"object_position": 2, "description": "Net sales by month with budget and last year"})
    low = min(r["margin"] for r in rows)
    c = b.chart(
        "line",
        "Gross margin by month",
        fmt="0%",
        size=(610, 270),
        cat_format="mmm \\'yy",
        low=max(int(low * 20 - 1) / 20, 0),
    )
    b.series(c, "Monthly", "This year", (first, last), 0, 17, line=True)
    if has_last:
        b.series(c, "Monthly", "Last year", (first, last), 0, 18, MUTED, line=True)
    summary.insert_chart(f"H{17 + 3}", c, {"object_position": 2, "description": "Gross margin by month"})

    # bridge ---------------------------------------------------------------------------------------
    g = d["bridge"]
    if g["steps"]:
        items = (
            [{"label": g["prior_label"], "kind": "total", "value": float(g["start"]), "typed": True}]
            + [{"label": x["label"], "kind": "step", "value": x["value"], "typed": True} for x in g["steps"]]
        )
        end = 5 + len(items)
        items.append(
            {"label": g["label"], "kind": "total", "value": float(g["end"]), "formula": f"=SUM(B5:B{end - 1})"}
        )
        low = floor_axis(min(float(g["start"]), float(g["end"])))
        b.waterfall(bridge, "Profit bridge", "Gross profit", 3, 0, items, f"A{end + 5}", low=low)
        b.note(bridge, end + 1, 0, "Check: must be zero")
        b.put(bridge, end + 1, 1, 0.0, b.f("usd"), f"=ROUND(B{end}-Summary!B7,0)")
        b.note(
            bridge,
            end + 2,
            0,
            "Price and cost steps: change per unit times this period's units. Volume and mix: at last year's profit per"
            " unit. "
            + (f"The chart starts at ${low / 1e6:g} million." if low else ""),
        )
    else:
        b.note(bridge, 3, 0, "The data has no comparison period for this selection.")

    # price waterfall ------------------------------------------------------------------------------
    for j, t in enumerate(["Level", "Amount", "Share of list sales", "Per unit"]):
        price.write_string(3, j, t, b.head(j > 0))
    start = 5
    marks: dict[str, int] = {}
    formulas = {
        "invoiced_sales": ("gross_sales", ["trade_discount", "volume_discount", "promo_discount", "special_discount"]),
        "net_sales": ("invoiced_sales", ["rebate", "cash_discount", "returns"]),
        "gross_profit": ("net_sales", ["material_cost", "conversion_cost", "overhead_cost"]),
        "contribution": ("gross_profit", ["freight_cost", "commission"]),
    }
    units_row = start + len(d["waterfall"]) + 1
    for i, w in enumerate(d["waterfall"]):
        r = start - 1 + i
        marks[w["key"]] = r + 1
        bold = {"bold": True, "bg_color": BRAND_SOFT} if w["kind"] == "total" else {}
        line = {"bottom": 1, "bottom_color": "#E1E7ED"} | bold
        b.put(price, r, 0, w["label"], b.f(**line))
        formula = None
        if w["key"] in formulas:
            a, z = formulas[w["key"]]
            formula = f"=B{marks[a]}+SUM(B{marks[z[0]]}:B{marks[z[-1]]})"
        b.put(price, r, 1, w["value"], b.f("usd", **line), formula)
        b.put(price, r, 2, w["value"] / d["totals"]["gross_sales"], b.f("pct", **line), f"=B{r + 1}/B${start}")
        b.put(price, r, 3, w["value"] / d["totals"]["units"], b.f("usd2", **line), f"=B{r + 1}/B${units_row}")
    b.put(price, units_row - 1, 0, "Units", b.f(font_color=INK2))
    b.put(price, units_row - 1, 1, d["totals"]["units"], b.f("num", font_color=INK2))
    b.put(price, units_row, 0, "Of the special discounts: leakage", b.f(font_color=INK2))
    b.put(price, units_row, 1, d["totals"]["leakage"], b.f("usd", font_color=INK2))
    c = b.chart("bar", "Share of list sales", fmt="0%", legend=False, size=(620, 460), reverse=True, value_axis=False)
    b.series(
        c,
        "Price waterfall",
        "Share of list sales",
        (start - 1, start - 2 + len(d["waterfall"])),
        0,
        2,
        gap=35,
        labels={"num_format": "0.0%;-0.0%"},
        points=[{"fill": {"color": SERIES[1] if w["kind"] == "total" else SERIES[4]}} for w in d["waterfall"]],
    )
    price.insert_chart("F4", c, {"object_position": 2, "description": "Each level as a share of list sales"})

    # products -------------------------------------------------------------------------------------
    for r in d["products"]:
        a = next((x for x in d["actions"] if x["sku_code"] == r["sku_code"]), None)
        r["change_pct"] = a["change_pct"] if a else None
        r["share"] = r["net_sales"] / d["totals"]["net_sales"]
        r["growth_x"] = r["growth"] if r["growth"] is not None else "n/a"
        r["asp_x"] = r["asp"] if r["asp"] is not None else 0
    n = 5 + len(d["products"])
    first, last = b.table(
        products,
        3,
        0,
        [
            Col("sku_code", "Product code", width=14),
            Col("product_name", "Product", width=50),
            Col("family", "Family", width=25),
            Col("units", "Units", "num", 11, total="sum"),
            Col("net_sales", "Net sales", "usd", 14, total="sum"),
            Col("prior_net_sales", "Last year", "usd", 14, total="sum"),
            Col(
                "growth_x",
                "Change",
                "change",
                10,
                lambda r: f'=IF(F{r}>0,E{r}/F{r}-1,"n/a")',
                lambda a, z: f'=IF(F{z + 1}>0,E{z + 1}/F{z + 1}-1,"n/a")',
                d["kpis"]["net_sales"]["yoy"] if d["kpis"]["net_sales"]["prior"] else "n/a",
            ),
            Col(
                "share", "Share of net sales", "pct", 11, lambda r: f"=E{r}/E${n}", lambda a, z: f"=SUM(H{a}:H{z})", 1.0
            ),
            Col("gross_profit", "Gross profit", "usd", 14, total="sum"),
            Col("contribution", "Contribution", "usd", 14, total="sum"),
            Col(
                "gross_margin",
                "Gross margin",
                "pct",
                10,
                lambda r: f"=IF(E{r}>0,I{r}/E{r},0)",
                lambda a, z: f"=I{z + 1}/E{z + 1}",
                d["kpis"]["gross_margin"]["value"],
            ),
            Col(
                "contribution_margin",
                "Contribution margin",
                "pct",
                12,
                lambda r: f"=IF(E{r}>0,J{r}/E{r},0)",
                lambda a, z: f"=J{z + 1}/E{z + 1}",
                d["kpis"]["contribution_margin"]["value"],
            ),
            Col("asp_x", "Net price per unit", "usd2", 11, lambda r: f"=IF(D{r}>0,E{r}/D{r},0)"),
            Col("change_pct", "Recommended price change", "change", 14),
        ],
        d["products"],
        total="Total",
        filters=True,
    )
    products.freeze_panes(4, 2)
    b.good_bad(products, f"G{first + 1}:G{last + 1}")
    b.bars(products, f"H{first + 1}:H{last + 1}")
    products.conditional_format(
        f"L{first + 1}:L{last + 1}",
        {
            "type": "3_color_scale",
            "min_color": "#F4C7CB",
            "mid_color": "#FFFFFF",
            "max_color": "#BFE5E2",
            "mid_type": "formula",
            "mid_value": f"=$L${n}",
        },
    )

    # customers and distributors -------------------------------------------------------------------
    for r in d["customers"]:
        r["discount_rate"], r["growth_x"] = ratio(r["discounts"], r["gross_sales"]), m.growth(
            r["net_sales"], r["prior_net_sales"]
        )
        r["growth_x"] = "new" if r["growth_x"] is None else r["growth_x"]
    first, last = b.table(
        customers,
        3,
        0,
        [
            Col("customer_name", "Customer", width=36),
            Col("channel", "Channel", width=21),
            Col("state", "State", "center", 7),
            Col("segment", "Segment", width=20),
            Col("gross_sales", "List sales", "usd", 14),
            Col("discounts", "Discounts", "usd", 13),
            Col("net_sales", "Net sales", "usd", 14),
            Col("prior_net_sales", "Last year", "usd", 14),
            Col(
                "growth_x", "Change", "change", 10, lambda r: f'=IF(H{r}>0,G{r}/H{r}-1,"new")', style={"align": "right"}
            ),
            Col("discount_rate", "Discount rate", "pct", 10, lambda r: f"=F{r}/E{r}"),
            Col("contribution", "Contribution", "usd", 13),
            Col("margin", "Contribution margin", "pct", 12, lambda r: f"=K{r}/G{r}"),
            Col("rush_share", "Rush orders", "pct", 9),
        ],
        d["customers"],
        filters=True,
    )
    customers.freeze_panes(4, 1)
    b.good_bad(customers, f"I{first + 1}:I{last + 1}")
    b.bars(customers, f"G{first + 1}:G{last + 1}")
    average = d["totals"]["contribution"] / d["totals"]["net_sales"]
    customers.conditional_format(
        f"L{first + 1}:L{last + 1}",
        {
            "type": "cell",
            "criteria": "<",
            "value": "=Summary!$B$11*0.75",
            "format": b.wb.add_format({"font_color": "#B0242D", "bg_color": "#FBE8E9"}),
        },
    )
    b.note(customers, 2, 0, f"Red: contribution margin more than a quarter below the average of {pct(average)}.")
    for r in d["distributors"]:
        r["flag"], r["leak_share"] = "Check" if r["flagged"] else "", ratio(r["leakage"], r["special_discount"]) or 0
        r["special_rate"] = ratio(r["special_discount"], r["gross_sales"]) or 0
    first, last = (
        b.table(
            partners,
            3,
            0,
            [
                Col("distributor_name", "Distributor", width=34),
                Col("state", "State", "center", 7),
                Col("agreement_tier", "Rebate tier", width=12),
                Col("customers", "Customers", "num", 10),
                Col("gross_sales", "List sales", "usd", 14, total="sum"),
                Col("net_sales", "Net sales", "usd", 14, total="sum"),
                Col("special_discount", "Special discounts", "usd", 13, total="sum"),
                Col(
                    "special_rate",
                    "Share of list sales",
                    "pct2",
                    11,
                    lambda r: f"=IF(E{r}>0,G{r}/E{r},0)",
                    lambda a, z: f"=G{z + 1}/E{z + 1}",
                    sum(r["special_discount"] for r in d["distributors"])
                    / max(sum(r["gross_sales"] for r in d["distributors"]), 1),
                ),
                Col("leakage", "Leakage", "usd", 12, total="sum"),
                Col("leak_share", "Leakage share", "pct", 11, lambda r: f"=IF(G{r}>0,I{r}/G{r},0)"),
                Col("margin", "Contribution margin", "pct", 12),
                Col("flag", "Mark", "center", 9),
            ],
            sorted(d["distributors"], key=lambda r: -r["special_rate"]),
            total="Total",
            filters=True,
        )
        if d["distributors"]
        else (4, 4)
    )
    partners.freeze_panes(4, 1)
    b.bars(partners, f"H{first + 1}:H{last + 1}", "#F0C48A")
    b.status(partners, f"L{first + 1}:L{last + 1}", f"$L{first + 1}", [], [], ["Check"])

    # actions --------------------------------------------------------------------------------------
    if d["actions"]:
        first, last = b.table(
            actions,
            3,
            0,
            [
                Col("product_name", "Product", width=50),
                Col("family", "Family", width=25),
                Col("decision", "Action", width=12),
                Col("list_price", "List price", "usd2", 12),
                Col("change_pct", "Change", "change", 9, style={"font_color": "#0000FF"}),
                Col("new_price", "New price", "usd2", 12, lambda r: f"=D{r}*(1+E{r})"),
                Col("elasticity", "Elasticity", "num2", 10),
                Col("contribution_effect", "Contribution a year", "usd", 14, total="sum"),
                Col("effect_low", "Cautious", "usd", 13, total="sum"),
                Col("effect_high", "Favorable", "usd", 13, total="sum"),
                Col("reason", "Reason", width=70),
            ],
            [a | {"new_price": a["list_price"] * (1 + a["change_pct"])} for a in d["actions"]],
            total="Total",
            filters=True,
        )
        for i, (t, words) in enumerate(
            (("Of this: raise now", ("Raise", "Catch up")), ("Of this: test in one region first", ("Test first",)))
        ):
            r = last + 2 + i
            b.note(actions, r, 0, t)
            for j, k in ((7, "contribution_effect"), (8, "effect_low"), (9, "effect_high")):
                n = "ABCDEFGHIJ"[j]
                part = "+".join(f'SUMIFS({n}{first + 1}:{n}{last + 1},$C{first + 1}:$C{last + 1},"{w}")' for w in words)
                b.put(
                    actions,
                    r,
                    j,
                    sum(a[k] for a in d["actions"] if a["decision"] in words),
                    b.f("usd", font_color=INK2),
                    f"={part}",
                )
        actions.freeze_panes(4, 1)
        b.bars(actions, f"H{first + 1}:H{last + 1}")
        b.status(actions, f"C{first + 1}:C{last + 1}", f"$C{first + 1}", ["Raise", "Catch up"], ["Test first"], [])
    else:
        b.note(actions, 3, 0, "No price change is recommended for this selection.")

    for i, (a, t) in enumerate(
        DEFINITIONS
        + [
            ("Budget", "Has no channel level, so it is empty when a channel is selected"),
            ("Data", SYNTHETIC_NOTE),
            ("Checks", f"{d['checks']['passed']} of {d['checks']['n']} data checks passed on the last run"),
            ("Created", f"{d['today']:%B} {d['today'].day}, {d['today'].year}"),
            ("Trademarks", DISCLAIMER),
        ]
    ):
        b.put(notes, 3 + i, 0, a, b.f(bold=True, valign="top"))
        b.put(notes, 3 + i, 1, t, b.f("wrap"))
    summary.activate()
    return b.save()


# text for slides and pages ------------------------------------------------------------------------
def moved(v: float | None, up: str = "up", down: str = "down") -> str:
    return "" if v is None else f"{up if v >= 0 else down} {pct(abs(v))}"


def day(x: dt.date) -> str:
    return f"{x:%b} {x.day}, {x.year}"


def headline(d: dict) -> str:
    """One sentence for the whole period."""
    k = d["kpis"]
    sales, profit = k["net_sales"], k["gross_profit"]
    if sales["yoy"] is None:
        return f"Net sales of {usd(sales['value'])} with a gross margin of {pct(k['gross_margin']['value'])}"
    return f"Net sales {moved(sales['yoy'])}, gross profit {moved(profit['yoy'])} vs. last year"


def reasons(d: dict, side: int = 0) -> list[tuple[str, str]]:
    """The steps of the profit bridge in words, largest first. side -1: only what hurt, 1: only what helped."""
    say = {
        "Volume": ("Fewer units sold", "More units sold"),
        "Mix": ("Weaker product and channel mix", "Better product and channel mix"),
        "List price": ("Lower list prices", "Higher list prices"),
        "Standard discounts": ("More standard discounts", "Fewer standard discounts"),
        "Special discounts": ("More special discounts", "Fewer special discounts"),
        "Rebates and cash discounts": ("Higher rebates and cash discounts", "Lower rebates and cash discounts"),
        "Returns": ("More returns", "Fewer returns"),
        "Material cost": ("Higher material cost", "Lower material cost"),
        "Conversion and overhead": ("Higher conversion and overhead cost", "Lower conversion and overhead cost"),
    }
    return [
        (say[x["label"]][x["value"] > 0], usd(x["value"], True))
        for x in sorted(d["bridge"]["steps"], key=lambda x: -abs(x["value"]))
        if x["value"] * side >= 0
    ]


def because(d: dict) -> str:
    """One sentence with the two largest steps in the direction of the result and the largest step against it."""
    side = 1 if d["bridge"]["end"] >= d["bridge"]["start"] else -1
    main, other = [x for x, _ in reasons(d, side)[:2]], [x for x, _ in reasons(d, -side)[:1]]
    verb = {1: "helped", -1: "hurt"}
    parts = [
        f"{listing([x if i == 0 else x[0].lower() + x[1:] for i, x in enumerate(words)])} {verb[s]}"
        for words, s in ((main, side), (other, -side))
        if words
    ]
    return "; ".join(p if i == 0 else p[0].lower() + p[1:] for i, p in enumerate(parts)) + "."


def next_steps(d: dict, extra: list[dict] | None = None) -> list[dict]:
    """Action, responsible department and date, sorted by date. The dates count from the day of the report."""
    by = {x["id"]: x for x in d["opportunities"]}
    leak = d["review"]
    when = lambda days: workday(d["today"] + dt.timedelta(days=days - 1), 1)  # a weekend becomes the next Monday
    raise_ = [a for a in d["actions"] if a["decision"] in ("Raise", "Catch up")]
    out = []
    if raise_:
        out.append({
            "action": f"Announce the price increase on {plural(len(raise_), 'product')}",
            "owner": "Pricing",
            "due": when(30),
            "effect": f"{usd(sum(a['contribution_effect'] for a in raise_))} contribution a year",
        })
    if leak:
        out.append({
            "action": f"Stop special discounts without approval; review {plural(len(leak), 'distributor')}",
            "owner": "Sales",
            "due": when(14),
            "effect": f"up to {usd(by['leakage']['impact_usd'])} a year",
        })
    out.append({
        "action": (
            f"Order for the {len(d['stock']['Stock-out risk'])} stock positions that could run out; run down the"
            f" {len(d['stock']['Overstock'])} overstocked ones"
        ),
        "owner": "Supply Chain",
        "due": when(7),
        "effect": f"{usd(sum(r['stock_value'] for r in d['stock']['Overstock']))} tied up today",
    })
    if "customers" in by:
        out.append({
            "action": "Renegotiate discounts and rush freight with the 20 least profitable large customers",
            "owner": "Sales",
            "due": when(60),
            "effect": f"part of {usd(by['customers']['impact_usd'])} a year",
        })
    if "market" in by:
        states = by["market"]["title"].split(" build a lot")[0]
        out.append({
            "action": f"Add distributors in {states}",
            "owner": "Sales",
            "due": when(90),
            "effect": f"part of {usd(by['market']['impact_usd'])} net sales a year",
        })
    if "campaigns" in by:
        out.append({
            "action": f"Stop or redesign: {by['campaigns']['title'].split(' did not')[0].lower()}",
            "owner": "Marketing Communications",
            "due": when(45),
            "effect": f"{usd(by['campaigns']['impact_usd'])} not earned back",
        })
    return [x | {"due": day(x["due"])} for x in sorted([*out, *(extra or [])], key=lambda x: x["due"])]


def _tone(v: float | None, good_up: bool = True) -> str:
    return "neutral" if v is None or abs(v) < 0.0005 else "good" if (v > 0) == good_up else "bad"


def powerpoint(d: dict) -> bytes:
    k, t = d["kpis"], d["totals"]
    deck = Deck("WeatherIQ executive report")
    deck.section("Results")
    s = deck.open(
        "Executive report",
        f"{d['label']}. {d['filters']}",
        f"Purpose: agree on the actions of the last slide. {headline(d)}. {SYNTHETIC_NOTE}",
    )
    for i, (label, key, kind) in enumerate((
        ("Net sales", "net_sales", "usd"),
        ("Gross profit", "gross_profit", "usd"),
        ("Gross margin", "gross_margin", "pct"),
    )):
        change = k[key].get("yoy") if kind == "usd" else k[key].get("change")
        words = (
            "no comparison period"
            if change is None
            else f"{moved(change)} vs. last year" if kind == "usd" else f"{points(change)} vs. last year"
        )
        deck.text(
            s,
            0.8 + i * 3.1,
            4.65,
            2.9,
            1.5,
            [
                [(label, {"size": 14, "alpha": 80})],
                [(usd(k[key]["value"]) if kind == "usd" else pct(k[key]["value"]), {"size": 36, "bold": True})],
                [(words, {"size": 14, "alpha": 80})],
            ],
            color="white",
            space=2,
        )

    s = deck.slide(
        headline(d),
        f"{d['insights'][0]['detail'] if d['insights'] else ''} Budget exists by product family and region, not by"
        f" channel. All figures: {d['label']}.",
        f"{d['label']}, {d['filters'].lower()}",
    )
    for i, (key, label, kind, planned) in enumerate((KPIS[0], KPIS[1], KPIS[2], KPIS[6])):
        v = k[key]
        lines = (
            [(f"{pct(v['yoy'], True)} vs. last year", _tone(v["yoy"]))]
            if v.get("yoy") is not None
            else [("No comparison period", "neutral")]
        )
        if planned and v.get("budget_variance") is not None:
            lines.append((f"{pct(v['budget_variance'], True)} vs. budget", _tone(v["budget_variance"])))
        elif key == "contribution":
            lines.append((f"Margin {pct(k['contribution_margin']['value'])}", "neutral"))
        else:
            lines.append((f"{pct(k['realization']['value'])} of list price", "neutral"))
        deck.kpi(
            s,
            LEFT + i * 3.08,
            1.8,
            2.89,
            1.5,
            label,
            f"${v['value']:,.2f}" if kind == "usd2" else usd(v["value"]),
            lines,
        )
    rows = d["months"][-24:]
    names = [month(r["month"]) for r in rows]
    series = [("Net sales", [r["net_sales"] / 1e6 for r in rows], "teal")]
    if rows[-1]["budget"].get("net_sales"):
        series.append(("Budget", [(r["budget"].get("net_sales") or 0) / 1e6 for r in rows], "muted"))
    elif rows[-1]["last"].get("net_sales"):
        series.append(("Last year", [(r["last"].get("net_sales") or 0) / 1e6 for r in rows], "muted"))
    small = max(max(v) for _, v, _ in series) < 2
    deck.text(s, LEFT, 3.55, 8, 0.3, "Net sales by month, $ million", size=14, bold=True)
    deck.columns(
        s,
        (LEFT - 0.1, 3.8, INNER + 0.2, 3.05),
        names,
        series,
        "#,##0.0" if small else "#,##0",
        f"Net sales by month next to {series[-1][0].lower()}, in million dollars.",
        gap=45,
        overlap=0,
    )

    g = d["bridge"]
    if g["steps"]:
        change = float(g["end"] - g["start"])
        s = deck.slide(
            f"Why gross profit {'fell' if change < 0 else 'rose'} by {usd(abs(change))}",
            "Volume and mix are valued at last year's profit per unit; price and cost steps are the change per unit"
            " times this year's units. The steps add up exactly.",
            f"{g['label']} against {g['prior_label']}",
        )
        low = floor_axis(min(float(g["start"]), float(g["end"])))
        big = float(g["end"]) >= 5e6
        unit = 1e6 if big else 1e3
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
            s,
            LEFT,
            1.8,
            8,
            0.3,
            f"Gross profit, $ {'million' if big else 'thousand'}"
            + (f"; the axis starts at {low / unit:,.0f}" if low else ""),
            size=14,
            bold=True,
        )
        deck.waterfall(
            s,
            (LEFT - 0.1, 2.1, 8.6, 4.75),
            items,
            "Bridge from last year's to this year's gross profit.",
            unit=unit,
            low=low / unit,
            size=11,
            digits=1 if big else 0,
        )
        deck.card(s, 9.35, 1.9, 3.38, 4.75)
        words = [[("What moved it most", {"bold": True})]]
        for text, amount in reasons(d)[:4]:
            words += [[(amount, {"bold": True, "size": 20, "color": "navy"})], [(text, {})]]
        box = deck.text(s, 9.6, 2.1, 2.95, 4.4, words, size=14, space=2)
        for p in box.text_frame.paragraphs[1::2]:
            p.space_before = Pt(13)

    s = deck.slide(
        f"{pct(k['realization']['value'], digits=0)} of the list price becomes net sales",
        "Leakage is the part of the special discounts without an approval code or above the channel limit.",
        f"Share of list sales at each step, {d['label']}",
    )
    w = d["waterfall"]
    deck.waterfall(
        s,
        (LEFT - 0.1, 1.75, 8.7, 5.15),
        w,
        "Each level from list sales to contribution as a share of list sales.",
        unit=t["gross_sales"],
        bar=True,
        percent=True,
        size=11,
    )
    flagged = [r for r in d["distributors"] if r["flagged"]]
    deck.kpi(
        s,
        9.35,
        1.9,
        3.38,
        1.45,
        "Discount leakage",
        usd(t["leakage"]),
        [(
            (
                f"{pct((t['leakage'] or 0) / t['special_discount'], digits=0)} of all special discounts"
                if t["special_discount"]
                else "No special discounts"
            ),
            "neutral",
        )],
    )
    deck.kpi(
        s,
        9.35,
        3.55,
        3.38,
        1.45,
        "Distributors to review",
        str(len(flagged)),
        [("far more special discount than others", "neutral")],
    )
    deck.kpi(
        s,
        9.35,
        5.2,
        3.38,
        1.45,
        "Rebates",
        usd(t["rebate"]),
        [(f"{pct(t['rebate'] / t['invoiced_sales'])} of invoiced sales", "neutral")],
    )

    fam = sorted(d["families"], key=lambda r: -r["net_sales"])
    grown = [r for r in fam if r["growth"] is not None]
    title = (
        f"{max(grown, key=lambda r: r['growth'])['name']} grew best, {min(grown, key=lambda r: r['growth'])['name']}"
        " worst"
        if len(grown) > 1
        else "Product families and their margins"
    )
    s = deck.slide(
        title, "Sorted by net sales. Margins are calculated from sums, not averaged.", f"Product families, {d['label']}"
    )
    tones = {(i + 1, 2): _tone(r["growth"]) for i, r in enumerate(fam) if r["growth"] is not None}
    row = min(0.56, 4.3 / max(1, len(fam)))
    deck.table(
        s,
        LEFT,
        1.85,
        [2.72, 1.02, 1.3, 1.36],
        [
            ["Family", "Net sales", "vs. last year", "Gross margin"],
            *([r["name"], usd(r["net_sales"]), pct(r["growth"], True), pct(r["gross_margin"])] for r in fam),
        ],
        right=(1, 2, 3),
        tones=tones,
        row=row,
        head=0.44,
        size=13,
    )
    deck.text(s, 7.35, 1.93, 5.3, 0.3, "Contribution margin", size=14, bold=True)
    most = max(r["contribution_margin"] for r in fam)
    deck.columns(
        s,
        (7.25, 2.22, 5.5, row * len(fam) + 0.14),
        [r["name"] for r in fam],
        [("Contribution margin", [r["contribution_margin"] for r in fam], "teal")],
        "0%",
        "Contribution margin by product family.",
        bar=True,
        labels=True,
        label_fmt="0.0%",
        axis=False,
        gap=60,
        low=min(0, *(r["contribution_margin"] for r in fam)),
        high=most * 1.18 if most > 0 else None,
    )

    deck.section("Decisions")
    s = deck.slide(
        "Where to recover margin and where to grow",
        "The amounts measure different things (contribution, net sales, stock value), so they must not be added up."
        " Each one links to a page of the application.",
        "Opportunities for the whole business, per year",
    )
    kinds = {
        "price": "contribution",
        "customers": "contribution",
        "leakage": "discounts",
        "market": "net sales",
        "campaigns": "spend not earned back",
        "stock": "stock value",
    }
    for i, x in enumerate(d["opportunities"][:6]):
        x0, y0 = LEFT + (i % 3) * 4.11, 1.82 + (i // 3) * 2.6
        shape = deck.card(s, x0, y0, 3.91, 2.4, name=f"Opportunity {i + 1}")
        deck.write(
            shape.text_frame,
            [
                [
                    (usd(x["impact_usd"]), {"size": 28, "bold": True, "color": "navy"}),
                    (f"  {kinds[x['id']]}", {"size": 13, "alpha": 78}),
                ],
                [(x["title"], {"bold": True})],
                [(x["detail"], {"size": 12.5, "alpha": 85})],
            ],
            size=14,
            anchor="top",
            margin=0.22,
            space=7,
        )

    outlook_slide(deck, d)

    s = deck.slide(
        "Next steps",
        "Proposal for the meeting. Names and dates are confirmed in the discussion.",
        "Decisions needed today",
    )
    rows = [
        ["Action", "Responsible", "Due", "At stake"],
        *([x["action"], x["owner"], x["due"], x["effect"]] for x in next_steps(d)),
    ]
    deck.table(s, LEFT, 1.85, [5.6, 2.35, 1.45, 2.73], rows, size=13, row=0.68, head=0.42)
    return deck.save()


def outlook_slide(deck: Deck, d: dict) -> None:
    """Forecast of the next 12 months and what it means for the stock."""
    o = d["outlook"]
    move = (
        "stay level" if abs(o["growth"]) < 0.01 else f"{'grow' if o['growth'] > 0 else 'fall'} {pct(abs(o['growth']))}"
    )
    s = deck.slide(
        f"Demand should {move} in the next 12 months",
        f"Expected change: {pct(o['growth'], True)}. Model: {model_name(d['meta']['champion'])}, chosen on validation"
        f" data. In the 12-month test the error was {pct(d['meta']['test_wape'][d['meta']['champion']])} by family and"
        f" month, and {pct(d['meta']['test_wape_total'])} for the total. The models see only data that was published at"
        " the time of the forecast. The outer lines hold 80% of the likely outcomes; stock orders for the season"
        " follow the forecast, safety stock follows the range.",
        f"{o['family'] if o['family'] != 'Total' else 'All products'}: {number(o['next_12'])} units expected"
        f" ({pct(o['growth'], True)}); the dashed lines hold 80% of the likely outcomes",
    )
    past = d["history"][-24:]
    names = [month(r["month"]) for r in past + o["months"]]
    gap_ = [None] * (len(past) - 1)
    last = past[-1]["units"] / 1e3
    f = lambda key: [*gap_, last, *(r[key] / 1e3 for r in o["months"])]
    deck.text(s, LEFT, 1.8, 8, 0.3, "Units per month, thousand", size=14, bold=True)
    deck.lines(
        s,
        (LEFT - 0.1, 2.05, 8.9, 4.8),
        names,
        [
            ("Actual", [r["units"] / 1e3 for r in past] + [None] * 12, "blue", "solid"),
            ("Forecast", f("forecast"), "teal", "solid"),
            ("Low (80%)", f("lo80"), "muted", "thin"),
            ("High (80%)", f("hi80"), "muted", "thin"),
        ],
        "#,##0",
        "Units sold per month and the forecast for the next 12 months with an 80 percent range.",
        every=3,
    )
    peak = dt.date.fromisoformat(o["peak_month"])
    deck.kpi(s, 9.55, 1.9, 3.18, 1.45, "Peak month", f"{peak:%b %Y}", [(f"{number(o['peak_units'])} units", "neutral")])
    deck.kpi(
        s,
        9.55,
        3.55,
        3.18,
        1.45,
        "Could run out",
        str(len(d["stock"]["Stock-out risk"])),
        [("stock positions, before the next delivery", "neutral")],
    )
    deck.kpi(
        s,
        9.55,
        5.2,
        3.18,
        1.45,
        "Overstock",
        usd(sum(r["stock_value"] for r in d["stock"]["Overstock"])),
        [(f"in {plural(len(d['stock']['Overstock']), 'position')}", "neutral")],
    )


def pdf(d: dict) -> bytes:
    """Three pages: results, reasons, recommended actions."""
    k, t, w = d["kpis"], d["totals"], pages.WIDTH
    r = pages.Report(
        "Executive report",
        f"{d['label']}. {d['filters']}. Prepared {day(d['today'])}.",
        running=f"WeatherIQ executive report, {d['label']}",
    )
    r.p(f"**{headline(d)}.** {d['insights'][0]['detail'] if d['insights'] else ''}", style="lead")
    tiles = []
    for key, label, kind, planned in (KPIS[0], KPIS[1], KPIS[2], KPIS[6]):
        v = k[key]
        notes = (
            [(f"{pct(v['yoy'], True)} vs. last year", _tone(v["yoy"]))]
            if v.get("yoy") is not None
            else [("No comparison period", "neutral")]
        )
        if planned and v.get("budget_variance") is not None:
            notes.append((f"{pct(v['budget_variance'], True)} vs. budget", _tone(v["budget_variance"])))
        elif key == "contribution":
            notes.append((f"Margin {pct(k['contribution_margin']['value'])}", "neutral"))
        else:
            notes.append((f"{pct(k['realization']['value'])} of list price", "neutral"))
        tiles.append((label, f"${v['value']:,.2f}" if kind == "usd2" else usd(v["value"]), notes))
    r.kpis(tiles)
    rows = d["months"][-24:]
    series = [("Net sales", [x["net_sales"] for x in rows], TEAL)]
    other = "budget" if rows[-1]["budget"].get("net_sales") else "last" if rows[-1]["last"].get("net_sales") else None
    if other:
        series.append(
            ({"budget": "Budget", "last": "Last year"}[other], [x[other].get("net_sales") or 0 for x in rows], MUTED)
        )
    names = [month(x["month"]) for x in rows]
    r.figure("Net sales by month", figures.columns(w, 165, names, series, short, every=1 if len(rows) <= 13 else 3))
    fam = sorted(d["families"], key=lambda x: -x["net_sales"])
    tones = {(i + 1, 2): _tone(x["growth"]) for i, x in enumerate(fam) if x["growth"] is not None}
    r.table(
        [
            ["Product family", "Net sales", "vs. last year", "Gross profit", "Gross margin", "Contribution margin"],
            *(
                [
                    x["name"],
                    usd(x["net_sales"]),
                    pct(x["growth"], True),
                    usd(x["gross_profit"]),
                    pct(x["gross_margin"]),
                    pct(x["contribution_margin"]),
                ]
                for x in fam
            ),
            [
                "Total",
                usd(t["net_sales"]),
                pct(k["net_sales"]["yoy"], True),
                usd(t["gross_profit"]),
                pct(k["gross_margin"]["value"]),
                pct(k["contribution_margin"]["value"]),
            ],
        ],
        [2.5, 1.1, 1.2, 1.2, 1.2, 1.5],
        right=(1, 2, 3, 4, 5),
        tones=tones,
        total=True,
        title="Product families",
    )

    r.small(
        "Net sales = list sales less discounts, rebates and returns. Contribution = gross profit less freight and"
        " commission. "
        + DISCLAIMER
    )

    g = d["bridge"]
    r.h1("Why the result changed" if g["steps"] else "From list price to contribution", new_page=True)
    if g["steps"]:
        change = float(g["end"] - g["start"])
        top = reasons(d)[:3]
        r.p(
            f"Gross profit {'fell' if change < 0 else 'rose'} by **{usd(abs(change))}** ({g['label']} against"
            f" {g['prior_label']}). The largest steps: {listing([f'{a[0].lower()}{a[1:]} ({b})' for a, b in top])}."
        )
        low = floor_axis(min(float(g["start"]), float(g["end"])))
        items = [
            {"label": "Last year", "kind": "total", "value": float(g["start"])},
            *({"label": x["label"], "kind": "step", "value": x["value"]} for x in g["steps"]),
            {"label": "This year", "kind": "total", "value": float(g["end"])},
        ]
        r.figure(
            "Gross profit bridge",
            figures.waterfall(w, 185, items, lambda v, kind: usd(v, kind == "step"), low=low),
            "Volume and mix are valued at last year's profit per unit. The steps add up"
            f" exactly.{f' The axis starts at {short(low)}.' if low else ''}",
        )
    for x in d["insights"][1:4]:
        r.bullets([f"**{x['title']}.** {x['detail']}"])
    steps = d["waterfall"]
    flagged = [x["distributor_name"] for x in d["distributors"] if x["flagged"]]
    r.figure(
        "From list price to contribution, share of list sales",
        figures.cascade(
            w * 0.92,
            [x | {"value": x["value"] / t["gross_sales"]} for x in steps],
            lambda v, kind: pct(v, kind == "step", 2 if 0 < abs(v) < 0.0005 else 1),
            row=12.6 if g["steps"] else 15,
        ),
        f"Discount leakage: {usd(t['leakage'])}, which is"
        f" {pct((t['leakage'] or 0) / t['special_discount'], digits=0) if t['special_discount'] else 'none'} of the"
        f" special discounts. {plural(len(flagged), 'distributor')} received far more special discount than comparable"
        " ones.",
    )

    r.h1("Recommended actions", new_page=True)
    kinds = {
        "price": "contribution",
        "customers": "contribution",
        "leakage": "discounts",
        "market": "net sales",
        "campaigns": "spend not earned back",
        "stock": "stock value",
    }
    r.table(
        [
            ["Opportunity", "Size", "What it is", "Why"],
            *([x["title"], usd(x["impact_usd"]), kinds[x["id"]], x["detail"]] for x in d["opportunities"][:6]),
        ],
        [2.5, 0.8, 1.2, 3.6],
        right=(1,),
        title="Opportunities, per year",
        note="The amounts measure different things, so they must not be added up.",
    )
    r.table(
        [
            ["Next step", "Responsible", "Due", "At stake"],
            *([x["action"], x["owner"], x["due"], x["effect"]] for x in next_steps(d)),
        ],
        [3.6, 1.5, 1, 1.9],
        title="Next steps",
    )
    o, meta = d["outlook"], d["meta"]
    past = d["history"][-24:]
    gap = [None] * (len(past) - 1)
    line = lambda key: [*gap, past[-1]["units"], *(x[key] for x in o["months"])]
    names = [month(x["month"]) for x in past + o["months"]]
    r.figure(
        f"Demand: {number(o['next_12'])} units expected in the next 12 months ({pct(o['growth'], True)})",
        figures.lines(
            w,
            135,
            names,
            [("Actual units", [x["units"] for x in past] + [None] * 12, BLUE), ("Forecast", line("forecast"), TEAL)],
            lambda v: short(v, False),
            every=3,
            band=("80% of likely outcomes", line("lo80"), line("hi80"), "#CDE9E7"),
            zero=True,
        ),
        f"{o['family'] if o['family'] != 'Total' else 'All products'}. Model: {model_name(meta['champion'])}. Error in"
        f" an untouched 12-month test: {pct(meta['test_wape'][meta['champion']])} by family and month,"
        f" {pct(meta['test_wape_total'])} for the total.",
    )
    return r.save()
