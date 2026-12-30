"""Download real public data and write tidy CSV files to data/real.

Every source is fetched on its own. If one is offline, the committed copy of the last
good download stays in place and the run says so, so the pipeline never stops half way.
"""

from __future__ import annotations

import io
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pandas as pd

from ..config import RAW, REAL
from ..geo import BY_FIPS, STATES

AGENT = "weatheriq-pipeline/1.0"
START, HISTORY = "2019-01", 2019

# series, name, unit, seasonally adjusted, months between a month's end and its first release
FRED = [
    ("HOUST", "Housing starts, US total", "thousand units, annual rate", True, 1),
    ("HOUST1F", "Housing starts, single-family", "thousand units, annual rate", True, 1),
    ("PERMIT", "Building permits, US total", "thousand units, annual rate", True, 1),
    ("COMPUTSA", "Housing completions, US total", "thousand units, annual rate", True, 1),
    ("HOUSTNE", "Housing starts, Northeast", "thousand units, annual rate", True, 1),
    ("HOUSTMW", "Housing starts, Midwest", "thousand units, annual rate", True, 1),
    ("HOUSTS", "Housing starts, South", "thousand units, annual rate", True, 1),
    ("HOUSTW", "Housing starts, West", "thousand units, annual rate", True, 1),
    ("MORTGAGE30US", "30-year fixed mortgage rate (monthly mean)", "percent", False, 0),
]
BLS = [
    ("WPU066", "PPI: plastic resins and materials", "index 1982=100", False, 1),
    ("WPU0721", "PPI: plastic construction products", "index", False, 1),
    ("WPU0722", "PPI: unsupported plastic film and sheet", "index", False, 1),
    ("WPU1361", "PPI: prepared asphalt roofing and siding", "index", False, 1),
    ("WPUSI012011", "PPI: construction materials", "index 1982=100", False, 1),
    ("WPU3012", "PPI: truck transportation of freight", "index", False, 1),
]
C30 = [
    ("C30_PRIVATE", "Total\nPrivate Construction", "Construction spending, private total"),
    ("C30_RES", "Residential", "Construction spending, private residential"),
    ("C30_SF", "New single family", "Construction spending, new single-family"),
    ("C30_MF", "New multifamily", "Construction spending, new multifamily"),
    ("C30_NONRES", "Nonresidential", "Construction spending, private nonresidential"),
]


def fetch(url: str, data: bytes | None = None, tries: int = 3) -> bytes:
    headers = {"User-Agent": AGENT, "Accept": "*/*"}
    if data:
        headers["Content-Type"] = "application/json"
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read()
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise OSError(url)


def keep_raw(name: str, content: bytes) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / name).write_bytes(content)


def permits() -> tuple[pd.DataFrame, dict]:
    """Census Building Permits Survey: one small file per month with every state.

    Months already saved are kept. The last four are fetched again because Census revises them.
    """
    base = "https://www2.census.gov/econ/bps/State/"
    saved_path = REAL / "permits_state_month.csv"
    saved = pd.read_csv(saved_path) if saved_path.exists() else pd.DataFrame(columns=["month"])
    kept = saved[saved["month"].isin(sorted(saved["month"].unique())[:-4])]
    have = set(kept["month"])
    months = pd.period_range(START, pd.Timestamp.today().to_period("M"), freq="M")
    months = [m for m in months if f"{m}-01" not in have]

    def one(month: pd.Period):
        name = f"st{month.strftime('%y%m')}c.txt"
        try:
            return month, fetch(base + name)
        except OSError:
            return month, None  # not published yet

    with ThreadPoolExecutor(6) as pool:
        files = dict(pool.map(one, months))
    rows = []
    for month, content in files.items():
        if not content or not content.lstrip().startswith(b"Survey"):
            continue
        for line in content.decode("latin-1").splitlines()[2:]:
            cells = [c.strip() for c in line.split(",")]
            if len(cells) < 17 or cells[1] not in BY_FIPS:
                continue
            n = [int(x or 0) for x in cells[5:17]]  # buildings, units, value for four sizes
            rows.append({
                "month": f"{month}-01",
                "state": BY_FIPS[cells[1]]["state"],
                "units_1": n[1],
                "units_2to4": n[4] + n[7],
                "units_5plus": n[10],
                "value_1_kusd": n[2],
                "value_total_kusd": n[2] + n[5] + n[8] + n[11],
            })
    df = pd.concat([kept, pd.DataFrame(rows)]) if len(kept) else pd.DataFrame(rows)
    return df.sort_values(["month", "state"]).reset_index(drop=True), {"url": base}


def fred(series: str) -> pd.DataFrame:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
    df = pd.read_csv(io.BytesIO(fetch(url)), na_values=".")
    df.columns = ["month", "value"]
    df["month"] = pd.to_datetime(df["month"]).dt.to_period("M").astype(str) + "-01"
    df = df.dropna().groupby("month", as_index=False)["value"].mean().round(3)
    return df[df["month"] >= START].assign(series_id=series)


def bls(ids: list[str]) -> pd.DataFrame:
    body = {"seriesid": ids, "startyear": str(HISTORY), "endyear": str(pd.Timestamp.today().year)}
    raw = fetch("https://api.bls.gov/publicAPI/v1/timeseries/data/", json.dumps(body).encode())
    keep_raw("bls_ppi.json", raw)
    reply = json.loads(raw)
    if reply["status"] != "REQUEST_SUCCEEDED":
        raise OSError(f"BLS: {reply['message']}")
    rows = [
        {"series_id": s["seriesID"], "month": f"{d['year']}-{d['period'][1:]}-01", "value": float(d["value"])}
        for s in reply["Results"]["series"]
        for d in s["data"]
        if d["period"].startswith("M") and d["period"] != "M13" and d["value"] not in ("", "-")
    ]
    return pd.DataFrame(rows)


def construction_spending() -> pd.DataFrame:
    url = "https://www.census.gov/construction/c30/xls/privsatime.xlsx"
    raw = fetch(url)
    keep_raw("c30_privsatime.xlsx", raw)
    sheet = pd.read_excel(io.BytesIO(raw), header=None)
    top = next(i for i in range(12) if str(sheet.iat[i, 0]).strip() == "Date")

    def clean(x) -> str:
        text = str(x).replace("_x000D_", "").replace("\r", "")
        return "".join(ch for ch in text if not ch.isdigit()).strip()

    heads = [clean(x) for x in sheet.iloc[top]]
    body = sheet.iloc[top + 1 :]
    month = pd.to_datetime(body[0].astype(str).str.strip().str.slice(0, 6), format="%b-%y", errors="coerce")
    out = []
    for series, label, _ in C30:
        col = next(i for i, h in enumerate(heads) if h.replace(" ", "").startswith(label.replace(" ", "")))
        frame = pd.DataFrame({"month": month, "value": pd.to_numeric(body[col], errors="coerce")}).dropna()
        frame["month"] = frame["month"].dt.strftime("%Y-%m-01")
        out.append(frame[frame["month"] >= START].assign(series_id=series))
    return pd.concat(out)


def state_profile() -> tuple[pd.DataFrame, dict]:
    """Population (Census Population Estimates) and yearly precipitation (NOAA)."""
    this_year = pd.Timestamp.today().year
    for year in (this_year, this_year - 1):
        url = (
            "https://www2.census.gov/programs-surveys/popest/datasets/"
            f"2020-{year}/state/totals/NST-EST{year}-ALLDATA.csv"
        )
        try:
            raw = fetch(url, tries=1)
            break
        except OSError:
            continue
    else:
        raise OSError("population file not found")
    keep_raw("population.csv", raw)
    pop = pd.read_csv(io.BytesIO(raw), dtype={"STATE": str})
    pop["STATE"] = pop["STATE"].str.zfill(2)
    pop = pop[(pop["SUMLEV"].astype(int) == 40) & pop["STATE"].isin(BY_FIPS)].set_index("STATE")
    rain_url = (
        "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/statewide/mapping/110/pcp/"
        f"{this_year - 1}12/12/data.csv"
    )
    rain = pd.read_csv(io.BytesIO(fetch(rain_url)), comment="#")
    rain = rain.rename(columns={"1901-2000 Mean": "normal"}).set_index("Name")
    rows = []
    for s in STATES:
        p = pop.loc[s["fips"]]
        wet = rain["normal"].get(s["state_name"])
        rows.append({
            **{k: s[k] for k in ("state", "state_name", "region", "division")},
            "population": int(p[f"POPESTIMATE{year}"]),
            "population_2020": int(p["ESTIMATESBASE2020"]),
            "population_year": year,
            "precip_normal_in": None if wet is None else round(float(wet), 1),
        })
    return pd.DataFrame(rows), {"url": url, "rain_url": rain_url}


def run() -> dict:
    """Fetch everything and record where and when each file came from."""
    REAL.mkdir(parents=True, exist_ok=True)
    log_path = REAL / "sources.json"
    log = json.loads(log_path.read_text("utf-8")) if log_path.exists() else {}
    now = f"{datetime.now():%Y-%m-%d}"

    def save(name: str, df: pd.DataFrame, **info) -> None:
        df.to_csv(REAL / f"{name}.csv", index=False, lineterminator="\n")
        months = {"first": df["month"].min(), "last": df["month"].max()} if "month" in df else {}
        log[name] = {**info, **months, "rows": len(df), "retrieved": now}
        print(f"  {name}: {len(df):,} rows {months.get('first', '')} to {months.get('last', '')}")

    def attempt(label: str, job) -> None:
        try:
            job()
        except Exception as error:  # any failure keeps the last good copy
            print(f"  {label}: not refreshed ({error}); keeping the saved copy")

    def macro() -> None:
        with ThreadPoolExecutor(5) as pool:
            frames = list(pool.map(fred, [s[0] for s in FRED]))
        frames += [bls([s[0] for s in BLS]), construction_spending()]
        df = pd.concat(frames)[["series_id", "month", "value"]].sort_values(["series_id", "month"])
        save("macro_monthly", df, url="FRED, BLS and Census; see series_catalog.csv")
        last = df.groupby("series_id")["month"].max()
        rows = [
            (s, n, "FRED (Federal Reserve Bank of St. Louis)", u, a, lag, f"https://fred.stlouisfed.org/series/{s}")
            for s, n, u, a, lag in FRED
        ]
        rows += [
            (s, n, "US Bureau of Labor Statistics", u, a, lag, f"https://data.bls.gov/timeseries/{s}")
            for s, n, u, a, lag in BLS
        ]
        rows += [
            (
                s,
                n,
                "US Census Bureau, Value of Construction Put in Place",
                "million USD, annual rate",
                True,
                2,
                "https://www.census.gov/construction/c30/xls/privsatime.xlsx",
            )
            for s, _, n in C30
        ]
        cat = pd.DataFrame(
            rows, columns=["series_id", "name", "source", "unit", "seasonally_adjusted", "release_lag_months", "url"]
        )
        save("series_catalog", cat.assign(last_month=cat["series_id"].map(last), retrieved=now))

    def one_table(name: str, source) -> None:
        df, info = source()
        save(name, df, **info)

    with ThreadPoolExecutor(3) as pool:
        pool.submit(attempt, "permits_state_month", lambda: one_table("permits_state_month", permits))
        pool.submit(attempt, "macro_monthly", macro)
        pool.submit(attempt, "state_profile", lambda: one_table("state_profile", state_profile))
    log_path.write_text(json.dumps(dict(sorted(log.items())), indent=1) + "\n", "utf-8", newline="\n")
    return log
