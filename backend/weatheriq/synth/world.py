"""The synthetic business: products, price lists, costs, customers, distributors and campaigns.

Nothing in this file describes DuPont's real business. Product names and sizes are public;
prices to customers, costs, customers and results are invented. The hidden settings ("truth")
are saved so the tests can check whether the analytics find what was planted.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import FIRST_MONTH, REAL, REFERENCE
from ..geo import REGIONS, STATES

FAMILIES = [
    "Residential Wraps",
    "Commercial Wraps",
    "Straight Flashing",
    "Flexible Flashing",
    "Seam Tapes",
    "Roofing Underlayments",
    "Fluid-Applied & Accessories",
]
CHANNELS = [
    (1, "Pro Dealer", "Lumberyards and building material dealers"),
    (2, "Wholesale Distributor", "Two-step distribution to installers and small dealers"),
    (3, "Home Center", "National and regional retail accounts"),
    (4, "Direct Builder", "Production builders and commercial contractors, shipped direct"),
    (5, "E-commerce", "Online resellers and marketplaces"),
]
TYPES = [
    "Lumberyard",
    "Specialty installer",
    "Retail account",
    "Production builder",
    "Commercial contractor",
    "Online reseller",
]
TYPE_CHANNEL = np.array([1, 2, 3, 4, 4, 5])
# share of order lines by customer type (rows) and family (columns)
MIX = np.array([
    [0.34, 0.06, 0.20, 0.08, 0.20, 0.08, 0.04],
    [0.26, 0.10, 0.22, 0.12, 0.14, 0.08, 0.08],
    [0.36, 0.02, 0.14, 0.10, 0.28, 0.09, 0.01],
    [0.42, 0.02, 0.22, 0.10, 0.16, 0.07, 0.01],
    [0.05, 0.36, 0.16, 0.07, 0.08, 0.08, 0.20],
    [0.22, 0.05, 0.20, 0.16, 0.26, 0.09, 0.02],
])
# Assumptions per family: price elasticity, cost as a share of list price, list value of a typical order line
ELASTICITY = np.array([-1.35, -0.85, -0.80, -0.55, -1.70, -1.90, -0.70])
CHANNEL_SENSITIVITY = {1: 1.0, 2: 0.9, 3: 1.25, 4: 0.85, 5: 1.4}
COST_SHARE = np.array([0.470, 0.425, 0.455, 0.400, 0.500, 0.590, 0.465])
LINE_VALUE = np.array([2700, 3500, 1500, 1250, 720, 2300, 2500])
TRADE_DISCOUNT = {1: 0.115, 2: 0.170, 3: 0.195, 4: 0.145, 5: 0.080}
COMMISSION = {1: 0.020, 2: 0.015, 3: 0.012, 4: 0.028, 5: 0.010}
RESELLER_MARGIN = 0.28  # assumed margin between the public retail price and the price to resellers
DCS = [
    ("RIC", "Richmond, VA", ["South Atlantic"]),
    ("SCR", "Scranton, PA", ["New England", "Middle Atlantic"]),
    ("IND", "Indianapolis, IN", ["East North Central", "West North Central"]),
    ("DAL", "Dallas, TX", ["West South Central", "East South Central"]),
    ("RNO", "Reno, NV", ["Mountain", "Pacific"]),
]
GAP_STATES = {"ID": 0.52, "UT": 0.58, "SC": 0.60, "TN": 0.62, "AZ": 0.60, "DE": 0.55}  # planted distribution gaps

WORDS_A = """Cedar Granite Harbor Summit Prairie Juniper Copper Maple Birch Slate Willow Aspen Redstone Bluewater
Northfield Eastgate Westbrook Southport Lakeview Ridgeline Millbrook Fairmont Oakhurst Pinecrest Riverbend Stonegate
Clearfield Highland Meadow Canyon Bayfield Glenwood Ironwood Larkspur Moss Orchard Quarry Sable Timber Valley Windrow
Amber Beacon Compass Drift Ember Falcon Gable Heron Keystone""".split()
WORDS_B = """Ridge Creek Point Hollow Grove Crossing Landing Bluff Bend Field Gate Hill Park Station Trail View Yard
Bridge Cove Forge Glen Heights Junction Knoll Mill Pass Reach Spring Terrace Wharf""".split()
SUFFIX = {
    1: ["Building Supply", "Lumber", "Lumber & Supply", "Building Materials"],
    2: ["Exteriors", "Installers", "Envelope Services", "Contracting"],
    3: ["Home Centers", "Home Improvement", "Hardware & Home"],
    4: ["Homes", "Builders", "Construction", "General Contractors"],
    5: ["Online Supply", "Direct Supply", "Supply Marketplace"],
    0: ["Distribution", "Wholesale", "Building Products", "Supply Partners"],
}


@dataclass
class World:
    rng: np.random.Generator
    months: pd.PeriodIndex
    macro: pd.DataFrame
    sku: pd.DataFrame
    list_price: np.ndarray  # sku x region x month
    unit_cost: np.ndarray  # sku x (material, conversion, overhead) x month
    relative_price: np.ndarray  # sku x region x month, against the market price of the family
    residential: np.ndarray  # state x month, lagged permits in single-family equivalents
    commercial: np.ndarray  # month, relative private nonresidential construction
    states: pd.DataFrame
    customers: pd.DataFrame
    distributors: pd.DataFrame
    campaigns: pd.DataFrame
    truth: dict = field(default_factory=dict)


def _names(rng: np.random.Generator, n: int, channel: np.ndarray) -> list[str]:
    """Random word pairs, unique. Any resemblance to a real company is a coincidence."""
    pairs = [f"{a} {b}" for a in WORDS_A for b in WORDS_B]
    pick = rng.permutation(len(pairs))
    seen, names = set(), []
    for i in range(n):
        options = SUFFIX[int(channel[i])]
        k = i
        while True:
            name = f"{pairs[pick[k % len(pairs)]]} {options[(k // len(pairs) + i) % len(options)]}"
            if name not in seen:
                break
            k += 1
        seen.add(name)
        names.append(name)
    return names


def _smooth(x: np.ndarray, width: int) -> np.ndarray:
    return pd.Series(x).rolling(width, min_periods=1).mean().to_numpy()


def build(seed: int) -> World:
    rng = np.random.default_rng(seed)
    macro = pd.read_csv(REAL / "macro_monthly.csv").pivot(index="month", columns="series_id", values="value")
    macro.index = pd.PeriodIndex([m[:7] for m in macro.index], freq="M")
    permits = pd.read_csv(REAL / "permits_state_month.csv")
    last = pd.Period(permits["month"].max()[:7], freq="M")
    months = pd.period_range(FIRST_MONTH, last, freq="M")
    n_t = len(months)
    macro = macro.reindex(pd.period_range(macro.index[0], last, freq="M")).ffill()

    # --- market activity from real data -----------------------------------------------------------
    permits["eq"] = permits["units_1"] + 0.55 * permits["units_2to4"] + 0.35 * permits["units_5plus"]
    grid = permits.pivot(index="month", columns="state", values="eq")
    grid.index = pd.PeriodIndex([m[:7] for m in grid.index], freq="M")
    codes = [s["state"] for s in STATES]
    grid = grid[codes].fillna(0)
    lagged = 0.5 * grid.shift(1) + 0.3 * grid.shift(2) + 0.2 * grid.shift(3)  # wrap goes on 1-3 months after the permit
    residential = lagged.reindex(months).to_numpy().T
    nonres = macro["C30_NONRES"].shift(2).reindex(months).to_numpy()
    commercial = nonres / nonres.mean()

    states = pd.DataFrame(STATES).merge(pd.read_csv(REAL / "state_profile.csv")[["state", "population"]], on="state")
    states["level"] = residential.mean(axis=1)
    noise = np.exp(rng.normal(0, 0.12, len(states)))
    states["penetration"] = [GAP_STATES.get(s, 1.0) for s in states["state"]] * noise
    states["dc"] = [next(c for c, _, d in DCS if v in d) for v in states["division"]]
    dc_distance = {
        "South Atlantic": 1.0,
        "New England": 1.15,
        "Middle Atlantic": 0.9,
        "East North Central": 0.9,
        "West North Central": 1.2,
        "West South Central": 0.95,
        "East South Central": 1.1,
        "Mountain": 1.25,
        "Pacific": 1.2,
    }
    states["freight_zone"] = [
        dc_distance[v] * (2.6 if s in ("AK", "HI") else 1)
        for v, s in zip(states["division"], states["state"], strict=True)
    ]

    # --- products, prices, costs ------------------------------------------------------------------
    sku = pd.read_csv(REFERENCE / "products.csv")
    sku["f"] = sku["family"].map({f: i for i, f in enumerate(FAMILIES)})
    n_k = len(sku)
    sku["list_now"] = (sku["retail_anchor_usd"] * (1 - RESELLER_MARGIN)).round(2)
    # Announced list price changes; each family follows with its own delay
    events = [
        ("2021-04", 0.040),
        ("2021-09", 0.050),
        ("2022-03", 0.060),
        ("2022-08", 0.030),
        ("2023-03", 0.015),
        ("2023-10", 0.000),
        ("2024-04", 0.015),
        ("2024-10", 0.000),
        ("2025-04", 0.020),
        ("2025-10", 0.000),
        ("2026-07", 0.030),
    ]
    delay = rng.integers(0, 3, len(FAMILIES))
    base_path = np.zeros((len(FAMILIES), n_t))
    own_path = np.zeros((n_k, len(REGIONS), n_t))
    for date, step in events:
        e = months.get_loc(pd.Period(date, freq="M"))
        for f in range(len(FAMILIES)):
            base_path[f, min(e + delay[f], n_t - 1) :] += np.log1p(step + rng.normal(0, 0.006))
        k_step = rng.normal(0, 0.030, (n_k, 1)) + rng.normal(0, 0.024, (n_k, len(REGIONS)))
        starts = e + rng.integers(0, 4, (n_k, len(REGIONS)))
        for k in range(n_k):
            for r in range(len(REGIONS)):
                own_path[k, r, min(starts[k, r], n_t - 1) :] += k_step[k, r]
    own_path -= own_path.mean(axis=2, keepdims=True)
    log_index = base_path[sku["f"]][:, None, :] + own_path
    log_index -= base_path[sku["f"]][:, None, -1:]  # today's general level equals list_now
    list_price = np.round(sku["list_now"].to_numpy()[:, None, None] * np.exp(log_index), 2)
    # The market price of each family follows a month later and has risen a little less since 2024
    drift = np.clip(np.arange(n_t) - 40, 0, None) * 0.0011
    market = np.concatenate([base_path[:, :1], base_path[:, :-1]], axis=1) - drift
    market -= market.mean(axis=1, keepdims=True)
    relative = np.log(list_price) - np.log(list_price).mean(axis=2, keepdims=True) - market[sku["f"]][:, None, :]

    resin = 0.6 * macro["WPU066"] / macro["WPU066"].reindex(months).mean()
    film = 0.4 * macro["WPU0722"] / macro["WPU0722"].reindex(months).mean()
    index = pd.Series(_smooth((resin + film).to_numpy(), 2), index=macro.index).shift(1).reindex(months).to_numpy()
    material = 1 + 0.72 * (index - 1)  # supply contracts pass on part of the market move
    labor = 1.034 ** ((np.arange(n_t) - n_t / 2) / 12)
    share = np.array([0.62, 0.26, 0.12])
    base_cost = COST_SHARE[sku["f"]] * sku["list_now"].to_numpy() * 0.955 * np.exp(rng.normal(0, 0.035, n_k))
    unit_cost = np.stack(
        [
            base_cost[:, None] * share[0] * material,
            base_cost[:, None] * share[1] * labor,
            base_cost[:, None] * share[2] * np.ones(n_t),
        ],
        axis=1,
    )
    unit_cost *= np.exp(rng.normal(0, 0.004, unit_cost.shape))

    popularity = {
        "HW-108-150": 5.0,
        "HW-108-100": 2.6,
        "HW-120-150": 2.4,
        "HW-060-200": 1.2,
        "HW-036-100": 0.8,
        "HW-036-165": 0.5,
        "HW-120-100": 1.1,
        "DW-108-125": 1.3,
        "DW-120-125": 0.5,
        "SW-060-200": 0.7,
        "TW-108-100": 0.35,
        "WM-108-150": 1.5,
        "WM-108-100": 1.0,
        "WM-120-150": 0.7,
        "CW-060-200": 2.6,
        "CW-120-125": 1.6,
        "CD-060-200": 1.2,
        "CD-120-125": 0.8,
        "SF-004-150": 2.2,
        "SF-009-125": 1.8,
        "FT-004-075": 2.4,
        "FT-006-075": 2.6,
        "FT-009-075": 1.5,
        "FT-012-075": 0.8,
        "FW-006-075": 1.6,
        "FW-009-075": 1.8,
        "FE-275-015": 1.4,
        "TT-188-164": 2.6,
        "TT-282-164": 2.2,
        "TT-200-164": 0.8,
        "RP-120-250": 1.6,
        "RP-160-250": 1.5,
        "RP-200-250": 0.9,
        "RU-036-067": 0.9,
        "RR-042-286": 0.8,
        "FA-PAIL-05": 1.1,
    }
    sku["popularity"] = sku["sku_code"].map(popularity).fillna(0.6)
    sku["base_qty"] = np.maximum(LINE_VALUE[sku["f"]] / sku["list_now"], 2.0)

    # --- distributors -----------------------------------------------------------------------------
    n_d = 150
    want = states["level"] ** 0.72 * np.where(states["state"].isin(list(GAP_STATES)), 0.30, 1.0)
    count = np.maximum(
        np.floor(want / want.sum() * n_d), np.where(states["state"].isin(list(GAP_STATES)), 0, 1)
    ).astype(int)
    while count.sum() != n_d:
        i = int(np.argmax(want / want.sum() * n_d - count)) if count.sum() < n_d else int(np.argmax(count))
        count[i] += 1 if count.sum() < n_d else -1
    d_state = np.repeat(np.arange(len(states)), count)
    strength = np.exp(rng.normal(0, 0.5, n_d))
    leaky = rng.choice(n_d, 12, replace=False, p=strength**1.5 / (strength**1.5).sum())
    distributors = pd.DataFrame({
        "distributor_id": np.arange(1, n_d + 1),
        "distributor_name": _names(rng, n_d, np.zeros(n_d)),
        "s": d_state,
        "state": states["state"].to_numpy()[d_state],
        "dc": states["dc"].to_numpy()[d_state],
        "strength": strength,
        "leak_rate": 0.0,
        "leak_start": n_t,
    })
    distributors.loc[leaky, "leak_rate"] = rng.uniform(0.38, 0.62, len(leaky))
    distributors.loc[leaky, "leak_start"] = rng.choice([48, 54, 60, 64, 65], len(leaky))
    distributors["agreement_tier"] = pd.qcut(
        distributors["strength"], [0, 0.4, 0.75, 0.93, 1], labels=["Standard", "Silver", "Gold", "Platinum"]
    ).astype(str)

    # --- customers --------------------------------------------------------------------------------
    n_c = 2000
    kind = rng.choice(6, n_c, p=[0.36, 0.25, 0.05, 0.15, 0.08, 0.11])
    weight = states["level"] ** 0.85 * states["penetration"] ** 0.6
    p_state = (weight / weight.sum()).to_numpy()
    c_state = np.concatenate([np.repeat(np.arange(50), 3), rng.choice(50, n_c - 150, p=p_state)])
    channel = TYPE_CHANNEL[kind]
    size = np.exp(rng.normal(0, 1.05, n_c)) * np.array([1.0, 0.75, 5.0, 1.7, 1.5, 0.5])[kind]
    start = np.where(rng.random(n_c) < 0.88, 0, rng.integers(1, n_t - 6, n_c))
    end = np.where(rng.random(n_c) < 0.17, start + rng.integers(8, n_t, n_c), n_t + 1)
    end = np.where(end >= n_t, n_t + 1, end)
    target = (states["level"] * states["penetration"]).to_numpy()
    in_state = np.bincount(c_state, weights=size, minlength=50)
    size = size * (target / in_state)[c_state] / (target / in_state).mean()
    size /= size.mean()
    rank = pd.Series(size).rank(pct=True).to_numpy()
    base_discount = np.array([TRADE_DISCOUNT[int(c)] for c in channel])
    costly = rng.random(n_c) < np.where(rank > 0.85, 0.22, 0.02)  # high revenue, low profit: rush orders and returns
    trade = np.clip(base_discount + 0.05 * (rank - 0.5) + 0.03 * costly + rng.normal(0, 0.011, n_c), 0.02, 0.32).round(
        3
    )
    routed = np.isin(channel, [1, 2, 5])
    distributor = np.zeros(n_c, dtype=int)
    division = states["division"].to_numpy()
    for i in np.flatnonzero(routed):
        pool = distributors.index[distributors["s"] == c_state[i]]
        if len(pool) == 0 or rng.random() < 0.06:
            pool = distributors.index[division[distributors["s"]] == division[c_state[i]]]
        w = distributors.loc[pool, "strength"].to_numpy()
        distributor[i] = distributors.at[rng.choice(pool, p=w / w.sum()), "distributor_id"]
    customers = pd.DataFrame({
        "customer_id": np.arange(1, n_c + 1),
        "customer_name": _names(rng, n_c, channel),
        "customer_type": np.array(TYPES)[kind],
        "kind": kind,
        "channel_id": channel,
        "s": c_state,
        "state": states["state"].to_numpy()[c_state],
        "distributor_id": distributor,
        "size": size,
        "start": start,
        "end": end,
        "trade_discount": trade,
        "costly": costly,
        "cash_discount": rng.choice([0, 0.01, 0.015, 0.02], n_c, p=[0.42, 0.28, 0.18, 0.12]),
        "growth": rng.normal(0.010, 0.07, n_c),
        "sensitivity": np.array([CHANNEL_SENSITIVITY[int(c)] for c in channel]) * np.exp(rng.normal(0, 0.08, n_c)),
    })

    campaigns = _campaigns(rng, months)
    truth = {
        "elasticity_by_family": dict(zip(FAMILIES, ELASTICITY.tolist(), strict=True)),
        "elasticity_channel_multiplier": CHANNEL_SENSITIVITY,
        "leaky_distributors": sorted(distributors.loc[leaky, "distributor_id"].tolist()),
        "gap_states": sorted(GAP_STATES),
        "costly_customers": customers.loc[customers["costly"], "customer_id"].tolist(),
        "campaign_uplift": dict(
            zip(campaigns["campaign_id"].tolist(), campaigns["uplift"].round(4).tolist(), strict=True)
        ),
    }
    return World(
        rng,
        months,
        macro,
        sku,
        list_price,
        unit_cost,
        relative,
        residential,
        commercial,
        states,
        customers,
        distributors,
        campaigns,
        truth,
    )


def _campaigns(rng: np.random.Generator, months: pd.PeriodIndex) -> pd.DataFrame:
    kinds = [  # type, short name, months, spend range (thousand USD), true uplift range, price promotion
        ("Contractor training roadshow", "Wrap It Right training", 3, (35, 80), (0.08, 0.22), 0.0),
        ("Digital lead generation", "Digital leads", 3, (20, 60), (0.03, 0.15), 0.0),
        ("Dealer co-op advertising", "Dealer co-op", 2, (25, 70), (0.05, 0.16), 0.0),
        ("Seasonal price promotion", "Seasonal promotion", 2, (10, 30), (0.05, 0.13), 0.05),
        ("Trade show", "Trade show", 1, (60, 140), (-0.02, 0.12), 0.0),
        ("Sample and trial program", "Jobsite trial", 3, (15, 45), (0.06, 0.24), 0.0),
    ]
    rows, busy = [], set()
    while len(rows) < 40:
        i = len(rows)
        kind, short, length, spend, uplift, promo = kinds[i % len(kinds)]
        start = int(np.clip(4 + i * 1.62 + rng.integers(-2, 3), 3, len(months) - length - 1))
        f = int(rng.choice(7, p=[0.26, 0.14, 0.16, 0.12, 0.12, 0.10, 0.10]))
        region = REGIONS[int(rng.integers(0, 4))]
        window = {(f, region, t) for t in range(start - 1, start + length + 2)}
        if window & busy:
            continue
        busy |= window
        budget = float(np.round(rng.uniform(*spend) * [1.5, 1, 0.8, 0.7, 0.7, 0.7, 0.7][f], 1)) * 1000
        rows.append({
            "campaign_id": i + 1,
            "campaign_name": f"{short}: {FAMILIES[f]}, {region} {months[start].strftime('%b %Y')}",
            "campaign_type": kind,
            "family": FAMILIES[f],
            "region": region,
            "start": start,
            "length": length,
            "start_month": f"{months[start]}-01",
            "end_month": f"{months[start + length - 1]}-01",
            "budget_usd": budget,
            "actual_spend_usd": round(budget * rng.uniform(0.88, 1.18), 0),
            "leads": int(budget / 1000 * rng.uniform(2.5, 9)),
            "promo_discount": promo,
            "uplift": float(rng.uniform(*uplift)),
        })
    return pd.DataFrame(rows)
