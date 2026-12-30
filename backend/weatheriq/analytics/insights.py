"""Turns the results into short statements for managers. Every figure comes from the same functions as the charts."""

from __future__ import annotations

from .. import db
from ..text import listing, number, pct, points, usd
from .metrics import Scope, breakdown, bridge, growth, kpis


def _insight(key: str, tone: str, title: str, detail: str, page: str, impact: float | None = None) -> dict:
    return {"id": key, "tone": tone, "title": title, "detail": detail, "page": page, "impact_usd": impact}


def performance(s: Scope, k: dict | None = None) -> list[dict]:
    """What happened in the period."""
    k = k or kpis(s)
    m, out = k["metrics"], []
    gp, gm = m["gross_profit"], m["gross_margin"]
    if gp["prior"]:
        b = bridge(s)
        worst = min(b["steps"], key=lambda x: x["value"])
        best = max(b["steps"], key=lambda x: x["value"])
        change = gp["value"] - gp["prior"]
        down = change < 0
        lead, other = (worst, best) if down else (best, worst)
        out.append(
            _insight(
                "profit",
                "bad" if down else "good",
                f"Gross profit is {'down' if down else 'up'} {pct(abs(gp['yoy']))} vs. last year",
                f"{usd(gp['value'])} against {usd(gp['prior'])}. Biggest driver: {lead['label'].lower()}"
                f" ({usd(lead['value'], True)}). {other['label']} {'offset' if down else 'cost'}"
                f" {usd(abs(other['value']))}. Gross margin moved {points(gm['change'])} to {pct(gm['value'])}.",
                "profitability",
                change,
            )
        )
    if gp.get("budget"):
        gap = gp["value"] - gp["budget"]
        out.append(
            _insight(
                "budget",
                "good" if gap >= 0 else "bad",
                f"Gross profit is {pct(abs(gp['budget_variance']))} {'above' if gap >= 0 else 'below'} budget",
                f"{usd(gp['value'])} against a budget of {usd(gp['budget'])}. Net sales are"
                f" {pct(m['net_sales']['budget_variance'], True)} vs. budget.",
                "sales",
                gap,
            )
        )
    if not s.family and m["net_sales"]["prior"]:
        f = [x for x in breakdown(s, "family") if x["growth"] is not None]
        up, low = max(f, key=lambda x: x["growth"]), min(f, key=lambda x: x["growth"])
        out.append(
            _insight(
                "families",
                "neutral",
                f"{up['name']} grew fastest, {low['name']} slowest",
                f"{up['name']}: {pct(up['growth'], True)} to {usd(up['net_sales'])}. {low['name']}:"
                f" {pct(low['growth'], True)} to {usd(low['net_sales'])}.",
                "products",
            )
        )
    return out


def opportunities() -> list[dict]:
    """What could be done, with the yearly contribution at stake. Independent of the page filters."""
    from .campaigns_view import by_type
    from .pricing import customer_prices

    out = []
    raise_ = db.rows(
        "SELECT count(*) AS n, sum(contribution_effect) AS v, sum(effect_low) AS lo, sum(effect_high) AS hi "
        "FROM mart.price_actions WHERE decision IN ('Raise', 'Catch up')"
    )[0]
    out.append(
        _insight(
            "price",
            "good",
            f"{raise_['n']} products can take a price increase",
            f"Worth {usd(raise_['v'])} of contribution a year ({usd(raise_['lo'])} to {usd(raise_['hi'])}), using"
            " measured elasticities and guardrails.",
            "pricing",
            raise_["v"],
        )
    )
    fix = [c for c in customer_prices() if c["action"] != "Keep"]
    value = sum(c["contribution_effect"] for c in fix)
    out.append(
        _insight(
            "customers",
            "good",
            f"{len(fix)} customers cost more to serve than their peers",
            f"Closing half of the discount gap and charging for rush freight is worth {usd(value)} a year.",
            "customers",
            value,
        )
    )
    leak = db.rows(
        "SELECT sum(leakage) AS v FROM mart.sales_cube WHERE month > (SELECT max(month) FROM mart.sales_cube) -"
        " interval '12 months'"
    )[0]["v"]
    out.append(
        _insight(
            "leakage",
            "bad",
            "Special discounts leak outside the policy",
            f"{usd(leak)} in the last 12 months had no approval code or was above the channel limit.",
            "profitability",
            leak,
        )
    )
    top = db.rows(
        "SELECT state_name, headroom_usd FROM mart.market_scores WHERE position = 'Invest: close the gap' ORDER BY rank"
    )
    out.append(
        _insight(
            "market",
            "good",
            f"{listing([t['state_name'] for t in top[:3]])} build a lot but buy little from us",
            f"Reaching our average sales per permit in {len(top)} such states would add"
            f" {usd(sum(t['headroom_usd'] for t in top))} of net sales a year.",
            "market",
            sum(t["headroom_usd"] for t in top),
        )
    )
    bad = [t for t in by_type() if t["roi"] < 0]
    if bad:
        out.append(
            _insight(
                "campaigns",
                "neutral",
                f"{listing([t['campaign_type'] for t in bad]).capitalize()} campaigns did not pay back",
                f"Spend of {usd(sum(t['spend'] for t in bad))} returned"
                f" {usd(sum(t['incremental_profit'] for t in bad))} of extra contribution.",
                "campaigns",
                sum(t["spend"] - t["incremental_profit"] for t in bad),
            )
        )
    stock = db.query("inventory_plan", model=champion())
    risk, over = [x for x in stock if x["status"] == "Stock-out risk"], [x for x in stock if x["status"] == "Overstock"]
    out.append(
        _insight(
            "stock",
            "bad",
            f"{len(risk)} of {len(stock)} stock positions could run out before the next delivery",
            f"At the same time {usd(sum(x['stock_value'] for x in over))} is tied up in {len(over)} overstocked"
            " positions.",
            "forecast",
            sum(x["stock_value"] for x in over),
        )
    )
    return sorted(out, key=lambda x: -(x["impact_usd"] or 0))


def champion() -> str:
    """The model chosen on validation data."""
    from .forecast_view import meta

    return meta()["champion"]


def market_note(s: Scope) -> dict:
    """Real construction activity for the same months."""
    r = db.rows(
        "SELECT sum(units_1 + units_2to4 + units_5plus) FILTER (WHERE month >= CAST(:a AS date)) AS now, "
        "sum(units_1 + units_2to4 + units_5plus) FILTER (WHERE month <= CAST(:b AS date) - interval '1 year') AS prior "
        "FROM market.permits WHERE month BETWEEN CAST(:a AS date) AND CAST(:b AS date) "
        "OR month BETWEEN CAST(:a AS date) - interval '1 year' AND CAST(:b AS date) - interval '1 year'",
        a=s.start,
        b=s.end,
    )[0]
    change = growth(r["now"], r["prior"])
    return _insight(
        "permits",
        "neutral",
        f"US building permits: {number(r['now'])} homes ({pct(change, True)})",
        "Real data from the US Census Bureau for the same months, all states.",
        "market",
    )
