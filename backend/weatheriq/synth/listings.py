"""Product listings as they appear in five systems, with planted data errors.

The checker in `weatheriq.analytics.product_data` never sees the error list; the tests compare the two.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import REFERENCE

SYSTEMS = ["ERP item master", "Product website", "Distributor portal", "Retailer feed", "Sales catalog"]
LEGACY = [  # invented predecessor codes, used only to test the "discontinued but still listed" rule
    ("HW-108-195X", "House wrap 9 ft x 195 ft (discontinued demo item)", "HW-108-150", "2023-06-30"),
    ("FT-007-075X", "Flashing tape 7 in x 75 ft (discontinued demo item)", "FT-006-075", "2024-03-31"),
    ("TT-200-100X", "Seam tape 2 in x 100 ft (discontinued demo item)", "TT-200-164", "2022-12-31"),
    ("RU-036-040X", "Roof underlayment 36 in x 40 ft (discontinued demo item)", "RU-036-067", "2025-01-31"),
]


def make_listings(w) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = w.rng
    specs = pd.read_csv(REFERENCE / "product_specs.csv").set_index("product_line")
    specs["perm_rating"] = specs["perms_method_b"].fillna(specs["perms_method_a"])
    now = w.list_price[:, :, -1].mean(axis=1)
    rows, errors = [], []
    for i, p in enumerate(w.sku.itertuples()):
        spec = specs.loc[p.product_line] if p.product_line in specs.index else {}
        for system in SYSTEMS:
            listed = system in ("ERP item master", "Product website", "Sales catalog") or rng.random() < 0.86
            if not listed:
                continue
            retail = system == "Retailer feed"
            rows.append({
                "system": system,
                "sku_code": p.sku_code,
                "product_name": p.product_name,
                "status": "Active",
                "width_value": p.width_in,
                "width_unit": "in",
                "length_value": p.length_ft,
                "length_unit": "ft",
                "perm_rating": spec.get("perm_rating"),
                "weight_lb": p.weight_lb,
                "uv_days": spec.get("uv_days"),
                "warranty": spec.get("warranty"),
                "price_usd": round(float(p.retail_anchor_usd if retail else now[i]), 2),
                "distributor": (
                    ""
                    if system != "Distributor portal"
                    else w.distributors["distributor_name"].iloc[int(rng.integers(0, len(w.distributors)))]
                ),
                "image_url": f"img/{p.sku_code.lower()}.jpg",
                "updated_on": (w.months[-1].end_time - pd.Timedelta(days=int(rng.integers(3, 420)))).date(),
            })
    x = pd.DataFrame(rows)
    numeric = ["width_value", "length_value", "perm_rating", "weight_lb", "uv_days", "price_usd"]
    x[numeric] = x[numeric].astype(float)
    for c in ("warranty", "distributor", "image_url"):
        x[c] = x[c].astype(object).where(x[c].notna(), None)
    free = set(range(len(x)))

    def pick(n: int, ok) -> list[int]:
        pool = [i for i in sorted(free) if x.at[i, "system"] != "ERP item master" and ok(i)]
        chosen = [int(i) for i in rng.choice(pool, n, replace=False)]
        free.difference_update(chosen)
        return chosen

    def note(i: int, kind: str, column: str) -> None:
        errors.append({"system": x.at[i, "system"], "sku_code": x.at[i, "sku_code"], "issue": kind, "field": column})

    for i in pick(5, lambda i: x.at[i, "perm_rating"] > 9):  # digits swapped or decimal point lost
        v = x.at[i, "perm_rating"]
        swapped = float(str(int(v))[::-1])
        x.at[i, "perm_rating"] = swapped if swapped != v else v * 10
        note(i, "Incorrect specification", "perm_rating")
    for i in pick(4, lambda i: x.at[i, "weight_lb"] > 3):
        x.at[i, "weight_lb"] = round(x.at[i, "weight_lb"] / 2.2046, 1)  # kilograms in a pounds field
        note(i, "Incorrect specification", "weight_lb")
    for i in pick(3, lambda i: x.at[i, "length_value"] == 150):
        x.at[i, "length_value"] = 100.0
        note(i, "Incorrect specification", "length_value")
    for column, n in (("perm_rating", 4), ("warranty", 5), ("image_url", 7), ("weight_lb", 4), ("uv_days", 4)):
        for i in pick(n, lambda i, c=column: pd.notna(x.at[i, c])):
            x.at[i, column] = None if x[column].dtype == object else np.nan
            note(i, "Missing information", column)
    for i in pick(9, lambda i: True):
        x.at[i, "width_value"], x.at[i, "width_unit"] = round(x.at[i, "width_value"] * 25.4, 0), "mm"
        note(i, "Inconsistent unit", "width_value")
    for i in pick(6, lambda i: True):
        x.at[i, "price_usd"] = round(x.at[i, "price_usd"] * float(rng.choice([0.80, 0.85, 1.18, 1.25])), 2)
        note(i, "Price inconsistency", "price_usd")
    for i in pick(5, lambda i: x.at[i, "system"] == "Distributor portal"):
        x.at[i, "distributor"] = str(
            rng.choice(["Old Harbor Wholesale", "Granite Peak Distribution (closed)", "Test Distributor"])
        )
        note(i, "Incorrect distributor listing", "distributor")
    extra = []
    for i in pick(6, lambda i: True):
        row = x.loc[i].copy()
        row["sku_code"] = row["sku_code"].replace("-", "") if rng.random() < 0.5 else row["sku_code"] + "-A"
        extra.append(row)
        errors.append(
            {"system": row["system"], "sku_code": row["sku_code"], "issue": "Duplicate SKU", "field": "sku_code"}
        )
    for code, name, successor, _ in LEGACY:
        base = x[(x["sku_code"] == successor) & (x["system"] == "Product website")].iloc[0]
        for system in rng.choice(["Product website", "Distributor portal", "Retailer feed"], 2, replace=False):
            row = base.copy()
            row["system"], row["sku_code"], row["product_name"] = str(system), code, name
            if system == "Distributor portal":
                row["distributor"] = w.distributors["distributor_name"].iloc[int(rng.integers(0, len(w.distributors)))]
            extra.append(row)
            errors.append(
                {"system": str(system), "sku_code": code, "issue": "Discontinued product listed", "field": "status"}
            )
    x = pd.concat([x, pd.DataFrame(extra)], ignore_index=True)
    x.insert(0, "listing_id", np.arange(1, len(x) + 1))
    w.truth["listing_errors"] = errors
    legacy = pd.DataFrame(LEGACY, columns=["sku_code", "product_name", "replaced_by", "discontinued_on"])
    return x, legacy
