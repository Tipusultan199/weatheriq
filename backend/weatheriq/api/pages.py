"""Data for each page of the application. One function per page; the exports use the same functions."""

from __future__ import annotations

import datetime as dt

from .. import db
from ..analytics import launch, metrics as m, simulator
from ..analytics.campaigns_view import by_type, campaigns
from ..analytics.ecoshield import business_case
from ..analytics.forecast_view import meta as forecast_meta
from ..analytics.insights import champion, market_note, opportunities, performance
from ..analytics.metrics import Scope, ratio
from ..analytics.pricing import customer_prices
from ..config import SYNTHETIC_NOTE


def meta() -> dict:
    c = m.calendar()
    size = db.rows(
        "SELECT (SELECT count(*) FROM core.order_lines) AS order_lines, (SELECT count(*) FROM core.customers) AS"
        " customers, (SELECT count(*) FROM core.distributors) AS distributors, (SELECT count(*) FROM core.products) AS"
        " products, (SELECT max(retrieved) FROM audit.sources) AS retrieved"
    )[0]
    return {
        "first_month": f"{c['first']:%Y-%m}",
        "last_month": f"{c['last']:%Y-%m}",
        "note": SYNTHETIC_NOTE,
        "size": size,
        "periods": [
            {"id": p["id"], "label": p["label"], "start": f"{p['scope'].start:%Y-%m}", "end": f"{p['scope'].end:%Y-%m}"}
            for p in c["periods"]
        ],
        "families": [
            r["family"]
            for r in db.rows("SELECT DISTINCT family, min(sku_id) AS k FROM core.products GROUP BY family ORDER BY k")
        ],
        "regions": ["Northeast", "Midwest", "South", "West"],
        "channels": [r["channel_name"] for r in db.rows("SELECT channel_name FROM core.channels ORDER BY channel_id")],
        "states": db.rows("SELECT state, state_name, fips, region FROM market.states ORDER BY state"),
        "skus": db.rows("SELECT sku_code, product_name, product_line, family FROM core.products ORDER BY sku_id"),
    }


def _trend(s: Scope, least: int = 12) -> list[dict]:
    """Months of the period (at least 12, ending with the period) next to budget and last year."""
    first = m.calendar()["first"]
    start = max(first, min(s.start, m.add_months(s.end, 1 - least)))
    wide = Scope(start, s.end, s.family, s.region, s.channel)
    plan = {b["month"]: b for b in m.budget(wide)}
    prior = {r["month"]: r for r in m.monthly(wide.shifted(-12))}
    out = []
    for r in m.monthly(wide):
        d = dt.date.fromisoformat(r["month"])
        p, b = prior.get(m.add_months(d, -12).isoformat(), {}), plan.get(r["month"], {})
        out.append(
            {
                k: r[k]
                for k in (
                    "month",
                    "net_sales",
                    "gross_profit",
                    "contribution",
                    "units",
                    "gross_margin",
                    "contribution_margin",
                    "asp",
                )
            }
            | {
                "budget_net_sales": b.get("net_sales"),
                "budget_gross_profit": b.get("gross_profit"),
                "prior_net_sales": p.get("net_sales"),
                "prior_gross_profit": p.get("gross_profit"),
                "prior_units": p.get("units"),
                "in_period": d >= s.start,
            }
        )
    return out


def overview(s: Scope) -> dict:
    k = m.kpis(s)
    return {
        "label": s.label,
        "kpis": k["metrics"],
        "last_month": k["last_month"],
        "trend": _trend(s),
        "families": m.breakdown(s, "family"),
        "channels": m.breakdown(s, "channel"),
        "regions": m.breakdown(s, "region"),
        "states": m.breakdown(s, "state"),
        "insights": performance(s, k) + [market_note(s)],
        "opportunities": opportunities(),
    }


def sales(s: Scope) -> dict:
    season = db.rows(
        "SELECT date_part('year', month)::integer AS year, date_part('month', month)::integer AS month, sum(net_sales)"
        f" AS net_sales, sum(units)::bigint AS units FROM mart.sales_cube WHERE {db.sql_text('_filter')} GROUP BY 1, 2"
        " ORDER BY 1, 2",
        **s.filters,
    )
    return {
        "label": s.label,
        "kpis": m.kpis(s)["metrics"],
        "trend": _trend(s, 24),
        "season": season,
        **{f"by_{b}": m.breakdown(s, b) for b in ("region", "state", "channel", "family", "product_line", "sku")},
    }


def products(s: Scope) -> dict:
    rows = m.fair(db.query("skus", **s.params), s)
    actions = {r["sku_id"]: r for r in db.rows("SELECT sku_id, decision, change_pct FROM mart.price_actions")}
    for r in rows:
        r["gross_margin"], r["contribution_margin"] = ratio(r["gross_profit"], r["net_sales"]), ratio(
            r["contribution"], r["net_sales"]
        )
        r["growth"], r["asp"] = m.growth(r["net_sales"], r["prior_net_sales"]), ratio(r["net_sales"], r["units"])
        r["return_rate"] = ratio(r["returns"], r["net_sales"])
        r["price_per_sqft"] = ratio(r["asp"], r["coverage_sqft"])
        r["abc"] = "A" if r["cumulative_share"] <= 0.8 else "B" if r["cumulative_share"] <= 0.95 else "C"
        r["decision"] = actions[r["sku_id"]]["decision"]
    return {"label": s.label, "products": rows, "families": m.breakdown(s, "family")}


def product(sku: str) -> dict | None:
    found = db.rows(
        "SELECT p.*, sp.perms_method_a, sp.perms_method_b, sp.water_resistance_cm, sp.water_note, sp.uv_days,"
        " sp.basis_weight_oz_yd2, sp.air_note, sp.warranty, sp.install_method, sp.retrieved FROM core.products p LEFT"
        " JOIN market.product_specs sp USING (product_line) WHERE sku_code = :sku",
        sku=sku,
    )
    if not found:
        return None
    p = found[0]
    history = db.rows(
        "SELECT c.month, sum(c.units)::bigint AS units, sum(c.net_sales) AS net_sales, sum(c.contribution) /"
        " nullif(sum(c.net_sales), 0) AS margin, (SELECT avg(list_price) FROM core.price_list l WHERE l.sku_id = :id"
        " AND l.month = c.month) AS list_price, (SELECT avg(unit_cost) FROM core.price_list l WHERE l.sku_id = :id AND"
        " l.month = c.month) AS unit_cost FROM mart.sales_cube c WHERE c.sku_id = :id GROUP BY c.month ORDER BY"
        " c.month",
        id=p["sku_id"],
    )
    return {
        "product": p,
        "history": history,
        "prices": db.rows(
            "SELECT retailer, size, price_usd, usd_per_sqft, url, retrieved FROM market.retail_prices WHERE product ="
            " :line OR product LIKE :line || '%' ORDER BY usd_per_sqft",
            line=p["product_line"],
        ),
        "stock": [r for r in db.query("inventory_plan", model=champion()) if r["sku_id"] == p["sku_id"]],
        "issues": db.rows(
            "SELECT issue_id, system, issue, field, severity, found, expected, status FROM app.listing_issues WHERE"
            " sku_code = :sku ORDER BY severity",
            sku=sku,
        ),
        "action": db.rows("SELECT * FROM mart.price_actions WHERE sku_id = :id", id=p["sku_id"])[0],
    }


def pricing() -> dict:
    """Everything the simulator needs in the browser: the last 12 months per product, elasticities, actions and the rebate program."""
    return {
        "label": m.calendar()["periods"][0]["scope"].label,
        "base": simulator.base(),
        "elasticity": db.rows("SELECT * FROM mart.elasticity ORDER BY estimate"),
        "scenarios": simulator.SCENARIOS,
        "partners": db.query("rebate_partners"),
        "actions": db.rows("SELECT * FROM mart.price_actions ORDER BY contribution_effect DESC"),
        "customers": [c for c in customer_prices() if c["action"] != "Keep"][:200],
        "market_gap": db.query("market_gap"),
        "tiers": db.rows("SELECT * FROM core.rebate_tiers ORDER BY min_yearly_sales"),
        "policy": db.rows(
            "SELECT channel_name AS channel, special_limit FROM core.discount_policy JOIN core.channels USING"
            " (channel_id) ORDER BY channel_id"
        ),
    }


def profitability(s: Scope) -> dict:
    t = m.totals(s)
    wide = Scope(
        max(m.calendar()["first"], min(s.start, m.add_months(s.end, -23))), s.end, s.family, s.region, s.channel
    )
    months = [
        {
            "month": r["month"],
            **{
                k: ratio(r[k], r["units"])
                for k in (
                    "gross_sales",
                    "net_sales",
                    "material_cost",
                    "conversion_cost",
                    "overhead_cost",
                    "freight_cost",
                )
            },
            "gross_margin": r["gross_margin"],
            "contribution_margin": r["contribution_margin"],
        }
        for r in m.monthly(wide)
    ]
    resin = {
        r["month"]: r["value"] for r in db.rows("SELECT month, value FROM market.macro WHERE series_id = 'WPU066'")
    }
    for r in months:
        r["resin_index"] = resin.get(r["month"])
    leak = db.query("leakage", **wide.params)
    for r in leak:
        r["leakage_rate"], r["special_rate"] = ratio(r["leakage"], r["gross_sales"]), ratio(
            r["special_discount"], r["gross_sales"]
        )
    quarter = m.Scope(m.dt.date(s.start.year, (s.start.month - 1) // 3 * 3 + 1, 1), s.end)
    rebates = db.query("rebates", start=quarter.start, end=quarter.end)
    return {
        "label": s.label,
        "totals": t,
        "waterfall": m.waterfall(t),
        "bridge": m.bridge(s),
        "bridge_contribution": m.bridge(s, measure="contribution"),
        "bridge_previous": m.bridge(s, s.shifted(-s.months)),
        "unit_economics": months,
        "leakage": leak,
        "leakage_by_channel": [
            {
                "name": r["name"],
                "leakage": r["leakage"],
                "special_discount": r["special_discount"],
                "rate": ratio(r["leakage"], r["gross_sales"]),
            }
            for r in sorted(m.breakdown(s, "channel"), key=lambda r: -r["leakage"])
        ],
        "families": [
            {
                "name": f["name"],
                **{
                    k: v
                    for k, v in m.totals(Scope(s.start, s.end, f["name"], s.region, s.channel)).items()
                    if v is not None
                },
            }
            for f in m.breakdown(s, "family")
        ],
        "rebates": rebates[:80],
        "rebate_totals": {
            k: sum(r[k] or 0 for r in rebates)
            for k in ("eligible_sales", "accrued", "earned", "paid", "overpaid", "over_accrued")
        },
        "rebate_label": quarter.label,
    }


def customers(s: Scope) -> dict:
    rows = m.fair(db.query("customers", **s.params), s)
    total = sum(r["net_sales"] for r in rows) or 1
    segments: dict[str, dict] = {}
    for r in rows:
        g = segments.setdefault(
            r["segment"],
            {
                "segment": r["segment"],
                "customers": 0,
                "net_sales": 0.0,
                "contribution": 0.0,
                "discounts": 0.0,
                "gross_sales": 0.0,
            },
        )
        g["customers"] += 1
        for k in ("net_sales", "contribution", "discounts", "gross_sales"):
            g[k] += r[k]
        r["growth"], r["discount_rate"] = m.growth(r["net_sales"], r["prior_net_sales"]), ratio(
            r["discounts"], r["gross_sales"]
        )
    top = rows[: -(-len(rows) // 10)]  # sorted by net sales; a tenth, rounded up
    keep = (
        "customer_id",
        "customer_name",
        "customer_type",
        "channel",
        "state",
        "distributor_name",
        "segment",
        "net_sales",
        "contribution",
        "margin",
        "growth",
        "discount_rate",
        "rush_share",
        "returns",
        "orders",
        "last_order",
    )
    return {
        "label": s.label,
        "count": len(rows),
        "segments": sorted(
            (
                {**g, "margin": g["contribution"] / g["net_sales"], "share": g["net_sales"] / total}
                for g in segments.values()
            ),
            key=lambda g: -g["net_sales"],
        ),
        "customers": [{k: r[k] for k in keep} for r in rows[:400]],
        "points": [
            [round(r["net_sales"]), round(r["margin"], 4), r["segment"], r["customer_name"]]
            for r in rows[:1200]
            if r["margin"] is not None
        ],
        "top_tenth": {"customers": len(top), "share": sum(r["net_sales"] for r in top) / total},
        "distributors": db.query("distributors", **s.params),
        "average_margin": rows[0]["average_margin"] if rows else None,
    }


def customer(customer_id: int) -> dict | None:
    s = m.calendar()["periods"][0]["scope"]
    found = db.rows(
        "SELECT c.*, ch.channel_name, d.distributor_name, s.state_name FROM core.customers c JOIN core.channels ch"
        " USING (channel_id) JOIN market.states s ON s.state = c.state LEFT JOIN core.distributors d USING"
        " (distributor_id) WHERE customer_id = CAST(:id AS integer)",
        id=customer_id,
    )
    if not found:
        return None
    return {
        "customer": found[0],
        "months": db.rows(
            "SELECT month, sum(net_sales) AS net_sales, sum(contribution) AS contribution FROM mart.sales_line WHERE"
            " customer_id = :id GROUP BY month ORDER BY month",
            id=customer_id,
        ),
        "families": db.rows(
            "SELECT family AS name, sum(net_sales) AS net_sales, sum(contribution) / sum(net_sales) AS margin FROM"
            " mart.sales_line WHERE customer_id = :id AND month >= CAST(:a AS date) GROUP BY family ORDER BY net_sales"
            " DESC",
            id=customer_id,
            a=s.start,
        ),
        "totals": m.with_ratios(
            db.rows(
                f"SELECT {db.sql_text('_measures')} FROM mart.sales_line WHERE customer_id = :id AND month >= CAST(:a"
                " AS date)",
                id=customer_id,
                a=s.start,
            )[0]
        ),
        "price": next((c for c in customer_prices() if c["customer_id"] == customer_id), None),
    }


def market() -> dict:
    return {
        "states": db.rows("SELECT * FROM mart.market_scores ORDER BY rank"),
        "permits": db.rows(
            "SELECT p.month, s.region, sum(units_1)::integer AS single, sum(units_1 + units_2to4 +"
            " units_5plus)::integer AS total FROM market.permits p JOIN market.states s USING (state) GROUP BY p.month,"
            " s.region ORDER BY p.month"
        ),
        "series": db.rows("SELECT * FROM market.series ORDER BY series_id"),
        "macro": db.rows(
            "SELECT series_id, month, value FROM market.macro WHERE month >= '2021-01-01' ORDER BY series_id, month"
        ),
        "specs": db.rows("SELECT * FROM market.competitor_specs"),
        "prices": db.rows("SELECT * FROM market.retail_prices ORDER BY category, brand, product, usd_per_sqft"),
        "gaps": db.query("market_gap"),
    }


def forecast() -> dict:
    return {
        "meta": forecast_meta(),
        "scores": db.rows("SELECT * FROM mart.forecast_scores ORDER BY split, family, wape"),
        "history": db.rows(
            "SELECT family, month, sum(units)::bigint AS units FROM mart.sales_cube GROUP BY family, month UNION ALL "
            "SELECT 'Total', month, sum(units)::bigint FROM mart.sales_cube GROUP BY month ORDER BY 1, 2"
        ),
        "forecast": db.rows(
            "SELECT split, model, family, month, forecast, actual, lo80, hi80, lo95, hi95 FROM mart.forecast ORDER BY"
            " model, family, month"
        ),
        "importance": db.rows("SELECT * FROM mart.forecast_importance ORDER BY importance DESC"),
        "inventory": db.query("inventory_plan", model=champion()),
    }


def marketing() -> dict:
    return {"campaigns": campaigns(), "types": by_type()}


def commercialization() -> dict:
    return {
        "plan": {k: v for k, v in launch.plan().items() if k != "tasks"},
        "tasks": db.rows("SELECT * FROM app.launch_tasks ORDER BY task_id"),
        "case": business_case(),
        "states": db.rows(
            "SELECT state, state_name, score, permits_12m, penetration_index, distributors, position FROM"
            " mart.market_scores WHERE position LIKE 'Invest%' ORDER BY headroom_usd DESC LIMIT :n",
            n=launch.FOCUS_STATES,
        ),
    }


def product_data() -> dict:
    return {
        "systems": db.query("listing_score"),
        "issues": db.rows(
            "SELECT i.*, l.product_name FROM app.listing_issues i JOIN core.listings l USING (listing_id) ORDER BY"
            " issue_id"
        ),
        "findings": db.rows("SELECT * FROM market.page_findings ORDER BY finding_id"),
    }


def status() -> dict:
    return {
        "sources": db.rows("SELECT * FROM audit.sources ORDER BY kind DESC, dataset"),
        "checks": db.rows("SELECT * FROM audit.checks ORDER BY check_id"),
        "anomalies": db.rows("SELECT * FROM mart.anomalies ORDER BY impact_usd DESC"),
    }
