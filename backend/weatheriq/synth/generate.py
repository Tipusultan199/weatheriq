"""Draws order lines, returns, rebates, inventory and budgets from the synthetic world.

Every money component is rounded to cents on the line, so all totals are plain sums and the
database, the dashboard and the Excel files can be reconciled to the cent.
"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from ..config import GENERATED, N_TRANSACTIONS, SEED
from ..geo import REGIONS
from .listings import make_listings
from .world import CHANNELS, COMMISSION, DCS, ELASTICITY, FAMILIES, MIX, World, build

# Weight of each demand driver: residential permits, private nonresidential construction, steady repair demand
DRIVER = np.array([
    [1, 0, 0],
    [0.05, 0.95, 0],
    [0.75, 0.20, 0.05],
    [0.80, 0.15, 0.05],
    [0.75, 0.15, 0.10],
    [0.45, 0.10, 0.45],
    [0.20, 0.70, 0.10],
])
TREND = np.array([0.000, 0.020, 0.005, 0.035, 0.000, -0.010, 0.060])  # yearly change in demand
SEASON = {
    "New England": 0.15,
    "Middle Atlantic": 0.12,
    "East North Central": 0.15,
    "West North Central": 0.16,
    "South Atlantic": 0.04,
    "East South Central": 0.05,
    "West South Central": 0.04,
    "Mountain": 0.10,
    "Pacific": 0.06,
}
VOLUME_TIERS = [(0, 0.0), (2500, 0.01), (5000, 0.02), (10000, 0.03), (20000, 0.04)]  # list value of the order line
REBATE_TIERS = [
    ("Standard", 0, 0.010),
    ("Silver", 250_000, 0.020),
    ("Gold", 750_000, 0.030),
    ("Platinum", 2_000_000, 0.040),
]
GROWTH_BONUS = (0.05, 0.005)  # growth over the same quarter last year, extra rebate rate
SPECIAL_LIMIT = {1: 0.05, 2: 0.05, 3: 0.02, 4: 0.06, 5: 0.03}  # highest special discount a sales manager may approve
FREIGHT_PER_LB = 0.20
RETURN_REASONS = [
    "Damaged in transit",
    "Over-ordered",
    "Wrong item shipped",
    "Quality complaint",
    "Wrong product specified",
]


def _cents(x: np.ndarray) -> np.ndarray:
    return np.round(x, 2)


def _demand(w: World) -> np.ndarray:
    """Expected order activity per customer, family and month."""
    rng, n_t = w.rng, len(w.months)
    c, st = w.customers, w.states
    own = w.residential / w.residential.mean(axis=1, keepdims=True)
    us = w.residential.sum(axis=0) / w.residential.sum(axis=0).mean()
    res = (0.7 * own + 0.3 * us) ** 0.9
    month = w.months.month.to_numpy()
    season = np.exp(np.array([SEASON[d] for d in st["division"]])[:, None] * np.cos(2 * np.pi * (month - 7) / 12))
    years = (np.arange(n_t) - n_t / 2) / 12
    cube = np.empty((len(c), len(FAMILIES), n_t))
    s = c["s"].to_numpy()
    active = (np.arange(n_t) >= c["start"].to_numpy()[:, None]) & (np.arange(n_t) < c["end"].to_numpy()[:, None])
    growth = np.exp(np.log1p(c["growth"].to_numpy())[:, None] * years)
    base = c["size"].to_numpy()[:, None] ** 0.6 * active * growth
    mood = rng.gamma(30, 1 / 30, (len(c), n_t))
    for f in range(len(FAMILIES)):
        level = DRIVER[f, 0] * res + DRIVER[f, 1] * w.commercial + DRIVER[f, 2]
        cube[:, f] = base * mood * MIX[c["kind"], f][:, None] * (level * season)[s] * (1 + TREND[f]) ** years
    region = st["region"].to_numpy()[s]
    for x in w.campaigns.itertuples():
        hit = region == x.region
        f, end = FAMILIES.index(x.family), min(x.start + x.length, n_t)
        cube[hit, f, x.start : end] *= 1 + x.uplift
        if end < n_t:
            cube[hit, f, end] *= 1 + x.uplift / 2
    return cube


def _order_lines(w: World, n: int) -> pd.DataFrame:
    rng, n_t = w.rng, len(w.months)
    c, st, sku = w.customers, w.states, w.sku
    cube = _demand(w)
    count = rng.multinomial(n, (cube / cube.sum()).ravel())
    cell = np.repeat(np.arange(cube.size), count)
    ci, f, t = np.unravel_index(cell, cube.shape)
    s = c["s"].to_numpy()[ci]
    r = st["region"].map({x: i for i, x in enumerate(REGIONS)}).to_numpy()[s]

    # product within the family: popularity with a stable regional taste
    taste = sku["popularity"].to_numpy()[:, None] * np.exp(rng.normal(0, 0.18, (len(sku), len(REGIONS))))
    k = np.empty(n, dtype=int)
    for fi in range(len(FAMILIES)):
        items = np.flatnonzero(sku["f"] == fi)
        for ri in range(len(REGIONS)):
            m = np.flatnonzero((f == fi) & (r == ri))
            p = taste[items, ri]
            k[m] = rng.choice(items, len(m), p=p / p.sum())

    # quantity: customer size, price response, product-region-month shocks
    size = c["size"].to_numpy()
    sens = c["sensitivity"].to_numpy()[ci]
    shock = rng.normal(0, 0.06, (len(sku), len(REGIONS), n_t))
    q = sku["base_qty"].to_numpy()[k] * (size[ci] / np.median(size)) ** 0.4
    q *= np.exp(ELASTICITY[f] * sens * w.relative_price[k, r, t] + shock[k, r, t] + rng.normal(-0.08, 0.4, n))
    q = np.maximum(np.floor(q + rng.random(n)), 1).astype(int)

    # orders: lines of the same customer and month are grouped, no product twice in one order
    lines = pd.DataFrame({"ci": ci, "f": f, "t": t, "s": s, "r": r, "k": k, "quantity": q})
    per = lines.groupby(["ci", "t"])["k"].transform("size").to_numpy()
    lines["slot"] = rng.integers(0, np.ceil(per / 2.6).astype(int))
    while True:
        dup = lines.duplicated(["ci", "t", "slot", "k"])
        if not dup.any():
            break
        lines.loc[dup, "slot"] = lines.loc[dup, "slot"] + rng.integers(1, 40, int(dup.sum())) * 100
    lines["order_key"] = lines.groupby(["t", "ci", "slot"]).ngroup()
    n_orders = lines["order_key"].max() + 1
    first = lines.drop_duplicates("order_key").set_index("order_key").sort_index()
    days = w.months.days_in_month.to_numpy()[first["t"]]
    day = np.minimum((rng.beta(1.25, 1.0, n_orders) * days).astype(int), days - 1)
    date = w.months.to_timestamp().to_numpy()[first["t"]] + day.astype("timedelta64[D]")
    weekday = (date.astype("datetime64[D]").astype(int) + 3) % 7  # Monday is 0
    office = c["channel_id"].to_numpy()[first["ci"]] != 5
    shift = np.where(office & (weekday > 4), np.where(day >= 2, 4 - weekday, 7 - weekday), 0)
    date = date + shift.astype("timedelta64[D]")
    order = np.argsort(date, kind="stable")
    rank = np.empty(n_orders, dtype=int)
    rank[order] = np.arange(n_orders)
    lines["order_id"] = 100_000 + rank[lines["order_key"]]
    lines["order_date"] = date[lines["order_key"]].astype("datetime64[D]")
    lines = lines.sort_values(["order_id", "k"], kind="stable", ignore_index=True)
    lines["line_no"] = lines.groupby("order_id").cumcount() + 1
    lines.insert(0, "line_id", np.arange(1, n + 1))
    return lines


def _money(w: World, x: pd.DataFrame) -> pd.DataFrame:
    """Prices, discounts, rebates, costs and freight of every line."""
    rng, n = w.rng, len(x)
    c, d, sku = w.customers, w.distributors, w.sku
    ci, k, r, t, s = (x[a].to_numpy() for a in ("ci", "k", "r", "t", "s"))
    q = x["quantity"].to_numpy()
    channel = c["channel_id"].to_numpy()[ci]
    dist = c["distributor_id"].to_numpy()[ci]
    costly = c["costly"].to_numpy()[ci]
    x["customer_id"], x["sku_id"], x["channel_id"] = ci + 1, sku["sku_id"].to_numpy()[k], channel
    x["distributor_id"] = pd.array(np.where(dist > 0, dist, 0), dtype="Int64")
    x.loc[dist == 0, "distributor_id"] = pd.NA
    x["dc"] = w.states["dc"].to_numpy()[s]
    x["list_price"] = w.list_price[k, r, t]
    x["gross_sales"] = _cents(x["list_price"] * q)
    gross = x["gross_sales"].to_numpy()

    trade = c["trade_discount"].to_numpy()[ci]
    volume = np.select([gross >= v for v, _ in VOLUME_TIERS[::-1]], [p for _, p in VOLUME_TIERS[::-1]])
    promo, region = np.zeros(n), np.array(REGIONS)[r]
    for p in w.campaigns[w.campaigns["promo_discount"] > 0].itertuples():
        hit = (x["f"] == FAMILIES.index(p.family)) & (region == p.region)
        promo[hit & (t >= p.start) & (t < p.start + p.length)] = p.promo_discount

    # special discounts: normally rare, small and approved; at some distributors frequent and unapproved
    rate, start = np.r_[0.0, d["leak_rate"]], np.r_[99, d["leak_start"]]
    leaking = (rate[dist] > 0) & (t >= start[dist])
    limit = np.array([SPECIAL_LIMIT[i] for i in range(1, 6)])[channel - 1]
    chance = np.where(leaking, rate[dist], np.where(costly, 0.24, 0.12)) * (channel != 3)
    given = rng.random(n) < chance
    size = np.where(leaking, limit + rng.uniform(0.02, 0.10, n), rng.uniform(0.01, 1, n) * limit)
    special = np.where(given, size, 0).round(4)
    approved = given & (rng.random(n) < np.where(leaking, 0.12, 0.97))
    x["approval_code"] = np.where(approved, "SPA-" + pd.Series(rng.integers(10000, 99999, n)).astype(str), None)
    for name, pct in (("trade", trade), ("volume", volume), ("promo", promo), ("special", special)):
        x[f"{name}_discount"] = _cents(gross * pct)
    x["special_discount_pct"] = special
    invoiced = _cents(
        gross - x[["trade_discount", "volume_discount", "promo_discount", "special_discount"]].sum(axis=1)
    )
    x["invoiced_sales"] = invoiced

    tier_rate = {name: p for name, _, p in REBATE_TIERS}
    own_rate = np.where(channel == 3, 0.030, np.where(c["size"].to_numpy()[ci] > 3, 0.015, 0))
    dist_rate = np.r_[0.0, d["agreement_tier"].map(tier_rate)][dist]
    x["rebate"] = _cents(invoiced * np.where(dist > 0, dist_rate, own_rate))
    x["cash_discount"] = _cents(invoiced * c["cash_discount"].to_numpy()[ci] * (rng.random(n) < 0.8))

    truck = w.macro["WPU3012"].reindex(w.months).to_numpy()
    truck = 1 + 0.8 * (truck / truck.mean() - 1)
    rush = rng.random(n) < np.where(costly, 0.65, 0.035)
    mode = np.array([1.0, 1.0, 0.85, 0.8, 1.5])[channel - 1]
    pounds = sku["weight_lb"].to_numpy()[k] * q
    freight = FREIGHT_PER_LB * pounds * w.states["freight_zone"].to_numpy()[s] * mode * truck[t]
    freight = np.maximum(freight * np.where(pounds > 2000, 0.8, 1), 9.5 * truck[t]) * np.where(rush, 2.6, 1)
    x["rush_order"] = rush
    x["freight_cost"] = _cents(freight * np.exp(rng.normal(0, 0.10, n)))
    x["commission"] = _cents(invoiced * np.array([COMMISSION[i] for i in range(1, 6)])[channel - 1])
    for j, name in enumerate(("material", "conversion", "overhead")):
        x[f"{name}_cost"] = _cents(w.unit_cost[k, j, t] * q)
    return x


def _returns(w: World, x: pd.DataFrame) -> pd.DataFrame:
    rng, n = w.rng, len(x)
    costly = w.customers["costly"].to_numpy()[x["ci"]]
    defect = (x["k"] == w.sku.index[w.sku["sku_code"] == "FW-009-075"][0]) & (x["dc"] == "DAL") & x["t"].isin([66, 67])
    p = np.where(
        defect, 0.16, np.where(costly, 0.13, np.array([0.014, 0.012, 0.018, 0.022, 0.013, 0.015, 0.012])[x["f"]])
    )
    hit = np.flatnonzero(rng.random(n) < p)
    r = x.iloc[hit]
    share = np.where(rng.random(len(hit)) < 0.35, 1.0, rng.uniform(0.1, 0.8, len(hit)))
    qty = np.maximum(np.round(r["quantity"].to_numpy() * share), 1).astype(int)
    lag = rng.integers(6, 46, len(hit)).astype("timedelta64[D]")
    end = np.datetime64(w.months[-1].end_time.date())
    reason = rng.choice(RETURN_REASONS, len(hit), p=[0.30, 0.27, 0.16, 0.15, 0.12])
    reason = np.where(defect.to_numpy()[hit] & (rng.random(len(hit)) < 0.85), "Quality complaint", reason)
    return pd.DataFrame({
        "return_id": np.arange(1, len(hit) + 1),
        "line_id": r["line_id"].to_numpy(),
        "return_date": np.minimum(r["order_date"].to_numpy().astype("datetime64[D]") + lag, end),
        "quantity": qty,
        "reason": reason,
        "credit": _cents(r["invoiced_sales"].to_numpy() * qty / r["quantity"].to_numpy()),
    })


def _rebates(w: World, x: pd.DataFrame) -> pd.DataFrame:
    """Quarterly rebate statements: what was accrued on orders, what the partner really earned, what was paid."""
    rng = w.rng
    q = x["order_date"].dt.to_period("Q")
    partner = np.where(x["distributor_id"].notna(), "D", "C")
    pid = x["distributor_id"].astype("float").fillna(x["customer_id"]).astype(int)
    g = x.groupby([pd.Series(partner, name="partner_type"), pid.rename("partner_id"), q.rename("quarter")])
    led = g.agg(eligible_sales=("invoiced_sales", "sum"), accrued=("rebate", "sum")).reset_index()
    led = led[led["accrued"] > 0].reset_index(drop=True)
    key = ["partner_type", "partner_id"]
    led = led.sort_values([*key, "quarter"], ignore_index=True)
    prior = led.assign(quarter=led["quarter"] + 4)[[*key, "quarter", "eligible_sales"]]
    led = led.merge(prior.rename(columns={"eligible_sales": "prior"}), on=[*key, "quarter"], how="left")
    yearly = led.groupby(key)["eligible_sales"].transform(lambda v: v.rolling(4, min_periods=1).mean() * 4)
    tiers = w.distributors.set_index("distributor_id")["agreement_tier"]
    is_d = led["partner_type"] == "D"
    led["agreement_tier"] = np.where(is_d, led["partner_id"].map(tiers), "Account program")
    names, limits, rates = zip(*REBATE_TIERS, strict=True)
    level = np.searchsorted(limits, yearly, side="right") - 1
    led["earned_tier"] = np.where(is_d, np.array(names)[level], "Account program")
    bonus = np.where(led["eligible_sales"] > (1 + GROWTH_BONUS[0]) * led["prior"].fillna(np.inf), GROWTH_BONUS[1], 0)
    contract = led["accrued"] / led["eligible_sales"]
    rate = np.where(is_d, np.minimum(np.array(rates)[level], contract.round(3)) + bonus, contract)
    led["earned"] = _cents(led["eligible_sales"] * rate)
    closed = led["quarter"] < w.months[-1].asfreq("Q")
    over = rng.random(len(led)) < 0.022
    led["paid"] = np.where(closed, _cents(led["earned"] * np.where(over, rng.uniform(1.12, 1.5, len(led)), 1)), 0)
    led["status"] = np.where(closed, "Paid", "Open")
    led["quarter_start"] = led["quarter"].dt.start_time.dt.date
    w.truth["overpaid_rebates"] = int((over & closed).sum())
    led.insert(0, "rebate_id", np.arange(1, len(led) + 1))
    return led.drop(columns=["quarter", "prior"])


def _inventory(w: World, x: pd.DataFrame) -> pd.DataFrame:
    """Monthly stock per distribution center and product. Shipments equal the units sold from that center."""
    rng, n_t = w.rng, len(w.months)
    codes = [d[0] for d in DCS]
    dc = x["dc"].map({c: i for i, c in enumerate(codes)}).to_numpy()
    ship = np.zeros((len(codes), len(w.sku), n_t))
    np.add.at(ship, (dc, x["k"].to_numpy(), x["t"].to_numpy()), x["quantity"].to_numpy())
    lead = rng.choice([18, 24, 30, 35, 42], len(w.sku), p=[0.2, 0.3, 0.25, 0.15, 0.1])
    cover = 1.35 + rng.normal(0, 0.16, ship.shape[:2])
    slow = rng.choice(len(w.sku), 6, replace=False)
    cover[:, slow] += rng.uniform(1.5, 3.2, (len(codes), 6))  # planted: overstock
    short = rng.choice(np.setdiff1d(np.arange(len(w.sku)), slow), 7, replace=False)
    cover[:, short] -= 0.55  # planted: too little cover
    rows, on_hand = [], ship[:, :, :6].mean(axis=2) * cover
    for t in range(n_t):
        past = ship[:, :, max(0, t - 3) : t].mean(axis=2) if t else ship[:, :, :3].mean(axis=2)
        ago = ship[:, :, t - 12] / np.maximum(ship[:, :, max(0, t - 15) : t - 12].mean(axis=2), 1) if t >= 15 else 1.0
        plan = past * np.clip(ago, 0.6, 1.6)
        receipts = np.maximum(np.round(plan * (1 + cover) - on_hand), 0)
        expedited = np.maximum(ship[:, :, t] - on_hand - receipts, 0)
        end = on_hand + receipts + expedited - ship[:, :, t]
        rows.append(np.stack([np.round(on_hand), receipts, expedited, ship[:, :, t]], axis=-1))
        on_hand = np.round(end)
    cube = np.round(np.stack(rows, axis=2)).astype(int)
    d, k, t = (a.ravel() for a in np.meshgrid(range(len(codes)), range(len(w.sku)), range(n_t), indexing="ij"))
    inv = pd.DataFrame(
        cube.reshape(-1, 4), columns=["opening_units", "received_units", "expedited_units", "shipped_units"]
    )
    inv.insert(0, "sku_id", w.sku["sku_id"].to_numpy()[k])
    inv.insert(0, "dc", np.array(codes)[d])
    inv.insert(0, "month", w.months.to_timestamp().to_numpy()[t])
    inv["opening_units"] = inv.groupby(["dc", "sku_id"])["opening_units"].transform("first").where(t == 0, 0)
    flow = inv["received_units"] + inv["expedited_units"] - inv["shipped_units"]
    inv["closing_units"] = (
        inv["opening_units"].groupby([inv["dc"], inv["sku_id"]]).transform("sum")
        + flow.groupby([inv["dc"], inv["sku_id"]]).cumsum()
    )
    inv["opening_units"] = inv["closing_units"] - flow
    inv["lead_time_days"] = lead[k]
    w.truth["overstock_skus"] = sorted(w.sku["sku_id"].to_numpy()[slow].tolist())
    w.truth["thin_stock_skus"] = sorted(w.sku["sku_id"].to_numpy()[short].tolist())
    return inv


def _budget(w: World, x: pd.DataFrame, returns: pd.DataFrame) -> pd.DataFrame:
    """Set each November from the previous 12 months, a growth target and the usual seasonal shape."""
    rng = w.rng
    credit = x["line_id"].map(returns.set_index("line_id")["credit"]).fillna(0)
    net = x["invoiced_sales"] - x["rebate"] - x["cash_discount"] - credit
    cogs = x["material_cost"] + x["conversion_cost"] + x["overhead_cost"]
    m = pd.DataFrame({"f": x["f"], "r": x["r"], "t": x["t"], "net": net, "gp": net - cogs, "units": x["quantity"]})
    cube = m.groupby(["f", "r", "t"]).sum().unstack("t").fillna(0)
    target = np.array([0.035, 0.05, 0.04, 0.07, 0.03, 0.02, 0.09])
    rows = []
    month = w.months.month.to_numpy()
    for (f, r), row in cube.iterrows():
        for name in ("net", "gp", "units"):
            v = row[name].to_numpy()
            shape = np.array([v[month == i].mean() for i in range(1, 13)])
            shape = shape / shape.mean()
            for t in range(len(v)):
                jan = t - (month[t] - 1)
                base = v[jan - 13 : jan - 1].mean() if jan >= 13 else v[:12].mean() * (0.97 if jan == 0 else 1.0)
                rows.append(
                    (f, r, t, name, base * (1 + target[f] - (0.02 if name == "units" else 0)) * shape[month[t] - 1])
                )
    b = pd.DataFrame(rows, columns=["f", "r", "t", "name", "value"]).pivot(
        index=["f", "r", "t"], columns="name", values="value"
    )
    b = b.reset_index()
    b[["net", "gp"]] = b[["net", "gp"]].mul(np.exp(rng.normal(0, 0.012, len(b))), axis=0)
    return pd.DataFrame({
        "month": w.months.to_timestamp().to_numpy()[b["t"]],
        "family": np.array(FAMILIES)[b["f"]],
        "region": np.array(REGIONS)[b["r"]],
        "net_sales": b["net"].round(0),
        "gross_profit": b["gp"].round(0),
        "units": b["units"].round(0).astype(int),
    })


def run(seed: int = SEED, n: int = N_TRANSACTIONS) -> dict:
    began = time.time()
    w = build(seed)
    x = _money(w, _order_lines(w, n))
    returns = _returns(w, x)
    rebates, inventory, budget = _rebates(w, x), _inventory(w, x), _budget(w, x, returns)
    listings, legacy = make_listings(w)
    t = w.months.to_timestamp()
    c = w.customers
    start = t.to_numpy()[np.minimum(c["start"], len(t) - 1)]
    customers = c[
        ["customer_id", "customer_name", "customer_type", "channel_id", "state", "trade_discount", "cash_discount"]
    ].copy()
    customers["distributor_id"] = c["distributor_id"].where(c["distributor_id"] > 0).astype("Int64")
    customers["customer_since"], customers["active"] = start, c["end"] > len(t)
    products = w.sku[[
        "sku_id",
        "sku_code",
        "product_name",
        "product_line",
        "family",
        "width_in",
        "length_ft",
        "unit",
        "coverage_sqft",
        "weight_lb",
        "retail_anchor_usd",
        "price_basis",
        "spec_url",
    ]]
    k, r, m = (a.ravel() for a in np.meshgrid(range(len(w.sku)), range(len(REGIONS)), range(len(t)), indexing="ij"))
    prices = pd.DataFrame({
        "month": t.to_numpy()[m],
        "sku_id": w.sku["sku_id"].to_numpy()[k],
        "region": np.array(REGIONS)[r],
        "list_price": w.list_price[k, r, m],
        "unit_cost": w.unit_cost.sum(axis=1)[k, m].round(4),
    })
    lines = x[[
        "line_id",
        "order_id",
        "line_no",
        "order_date",
        "customer_id",
        "distributor_id",
        "sku_id",
        "channel_id",
        "dc",
        "quantity",
        "list_price",
        "gross_sales",
        "trade_discount",
        "volume_discount",
        "promo_discount",
        "special_discount",
        "special_discount_pct",
        "approval_code",
        "invoiced_sales",
        "rebate",
        "cash_discount",
        "material_cost",
        "conversion_cost",
        "overhead_cost",
        "freight_cost",
        "commission",
        "rush_order",
    ]]
    tables = {
        "channels": pd.DataFrame(CHANNELS, columns=["channel_id", "channel_name", "description"]),
        "distribution_centers": pd.DataFrame([(a, b) for a, b, _ in DCS], columns=["dc", "location"]),
        "products": products,
        "legacy_products": legacy,
        "customers": customers,
        "distributors": w.distributors[["distributor_id", "distributor_name", "state", "dc", "agreement_tier"]],
        "campaigns": w.campaigns.drop(columns=["start", "length", "uplift"]),
        "discount_policy": pd.DataFrame(
            [(a, SPECIAL_LIMIT[a]) for a in SPECIAL_LIMIT], columns=["channel_id", "special_limit"]
        ),
        "rebate_tiers": pd.DataFrame(REBATE_TIERS, columns=["tier", "min_yearly_sales", "rebate_rate"]),
        "price_list": prices,
        "order_lines": lines,
        "returns": returns,
        "rebates": rebates,
        "inventory": inventory,
        "budget": budget,
        "listings": listings,
    }
    GENERATED.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(GENERATED / f"{name}.parquet", index=False)
    (GENERATED / "truth.json").write_text(json.dumps(w.truth, indent=1, default=int), encoding="utf-8")
    return {"rows": {name: len(df) for name, df in tables.items()}, "seconds": round(time.time() - began, 1)}
