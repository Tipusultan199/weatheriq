"""The Power BI project: complete, consistent, valid under Microsoft's schemas, and built from the current data."""

from __future__ import annotations

import csv
import json
import re
import warnings
from pathlib import Path

import openpyxl
import pytest

from weatheriq import db
from weatheriq.analytics import metrics
from weatheriq.powerbi import extracts, model, report

FOLDER, SCHEMAS, ADDRESS = (
    model.SOURCE,
    Path(__file__).parent / "schemas" / "powerbi",
    "https://developer.microsoft.com/json-schemas/",
)
KINDS = {
    "Int64.Type": "int64",
    "Percentage.Type": "double",
    "type number": "double",
    "type text": "string",
    "type date": "dateTime",
    "type logical": "boolean",
    "number": "double",
    "text": "string",
    "date": "dateTime",
}
TYPE = r"(Int64\.Type|Percentage\.Type|type \w+)"


def columns_of(script: str) -> dict[str, str]:
    """Column names and types that a Power Query script produces."""
    found = dict(re.findall(rf'\{{"([^"]+)", {TYPE}\}}', script))
    if amounts := re.search(r"AmountNames = \{(.*?)\}", script, re.S):
        found |= dict.fromkeys(re.findall(r'"([^"]+)"', amounts[1]), "type number")
    if table := re.search(r"type table \[(.*?)\]", script):
        found |= dict(part.strip().split(" = ") for part in table[1].split(","))
    found |= dict(re.findall(rf'Table\.AddColumn\(\s*\w+, "([^"]+)",.*?{TYPE}\s*\)(?=,?\n)', script, re.S))
    renamed = dict(re.findall(r'\{"([^"]+)", "([^"]+)"\}', script))
    return {renamed.get(n, n): KINDS[k] for n, k in found.items()}


# ---------------------------------------------------------------- the files belong together


def test_project_files_are_current():
    """Nobody edited the generated files by hand, and nobody forgot to run: python -m weatheriq powerbi"""
    for path, text in model.files().items():
        assert (model.FOLDER / path).read_text(encoding="utf-8") == text, path
    for path, content in report.files().items():
        assert json.loads((FOLDER / path).read_text(encoding="utf-8")) == content, path
    on_disk = {
        p.relative_to(FOLDER).as_posix() for p in report.FOLDER.rglob("*.json") if "StaticResources" not in p.parts
    }
    assert on_disk == {p for p in report.files() if p.startswith("WeatherIQ.Report/") and p.endswith(".json")}


@pytest.mark.parametrize("table", model.TABLES)
def test_query_and_model_have_the_same_columns(table):
    assert columns_of(model.queries()[table]) == {c.name: c.kind for c in model.TABLES[table][1]}


def test_csv_headers_match_the_queries():
    for script in model.queries().values():
        if name := re.search(r'ReadCsv\("(\w+)\.csv"', script):
            with open(FOLDER / "data" / f"{name[1]}.csv", encoding="utf-8", newline="") as f:
                header = next(csv.reader(f))
            source = columns_of(re.sub(r"Table\.RenameColumns\(.*", "", script, flags=re.S))
            assert set(header) == set(source), name[1]


def test_names_in_measures_exist():
    names = {m.name for m in model.measures()}
    assert len(names) == 79
    for m in model.measures():
        for table, column in re.findall(r"(?:'([^']+)'|\b\w+)\[([^\]]+)\]", m.expression):
            owner = table or re.search(rf"(\w+)\[{re.escape(column)}\]", m.expression)[1]
            assert owner in model.TABLES and column in {
                c.name for c in model.TABLES[owner][1]
            }, f"{m.name}: {owner}[{column}]"
        for used in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", m.expression):
            assert used in names or used.startswith("@"), f"{m.name}: [{used}]"


def test_steps_of_the_charts_have_a_formula():
    """Every step of the bridge and the waterfall appears in the measure that calculates it."""
    dax = (FOLDER / "measures.dax").read_text(encoding="utf-8")
    for table in ("Bridge Step", "Waterfall Step"):
        steps = re.findall(r'"([^"]+)"', re.search(r"Steps = \{(.*?)\}", model.queries()[table], re.S)[1])
        assert len(steps) >= 10 and all(f'"{s}"' in dax for s in steps), table


def test_relationships_use_real_columns():
    for one, a, other, b in model.RELATIONSHIPS:
        assert a in {c.name for c in model.TABLES[one][1]} and b in {c.name for c in model.TABLES[other][1] if c.key}


# ---------------------------------------------------------------- Microsoft's schemas


def problems(content: dict) -> list[str]:
    """Violations of the schema that the file names in $schema."""
    jsonschema = pytest.importorskip("jsonschema")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        store = {}
        for f in SCHEMAS.rglob("*.json"):
            s = json.loads(f.read_text(encoding="utf-8"))
            store[ADDRESS + f.relative_to(SCHEMAS).as_posix()] = s
        schema = store[content["$schema"]] | {"$id": content["$schema"]}
        resolver = jsonschema.RefResolver(content["$schema"], schema, store=store | {content["$schema"]: schema})
        return [
            f"{'/'.join(map(str, e.absolute_path))}: {e.message[:200]}"
            for e in jsonschema.Draft7Validator(schema, resolver=resolver).iter_errors(content)
        ]


def test_every_project_file_is_valid():
    files = [
        p
        for p in sorted(FOLDER.rglob("*"))
        if p.suffix in (".json", ".pbip", ".pbir", ".pbism")
        and "StaticResources" not in p.parts
        and p.name != "theme.json"
    ]
    assert len(files) > 60
    bad = {
        p.relative_to(FOLDER).as_posix(): found
        for p in files
        if (found := problems(json.loads(p.read_text(encoding="utf-8"))))
    }
    assert not bad


def test_the_schema_check_finds_a_mistake():
    good = report.files()["WeatherIQ.Report/definition/pages/overview/page.json"]
    assert problems(good) == []
    assert problems(good | {"height": "tall"}) and problems({k: v for k, v in good.items() if k != "name"})


def test_visuals_stay_on_the_page_and_do_not_overlap():
    for name, page in report.pages().items():
        boxes = [
            (key, *(v["position"][k] for k in ("x", "y", "width", "height"))) for key, v in page["visuals"].items()
        ]
        for key, x, y, w, h in boxes:
            assert x >= 0 and y >= 0 and x + w <= report.WIDTH and y + h <= report.HEIGHT, f"{name}/{key}"
        for i, (a, ax, ay, aw, ah) in enumerate(boxes):
            for b, bx, by, bw, bh in boxes[i + 1 :]:
                assert ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay, f"{name}: {a} covers {b}"


# ---------------------------------------------------------------- data


def test_extracts_equal_the_database(database):
    def total(name: str, column: str) -> float:
        with open(FOLDER / "data" / f"{name}.csv", encoding="utf-8", newline="") as f:
            return sum(float(r[column] or 0) for r in csv.DictReader(f))

    t = metrics.totals(metrics.Scope(metrics.calendar()["first"], metrics.calendar()["last"]))
    assert (
        total("sales", "list_sales") == pytest.approx(t["gross_sales"], abs=0.5)
        and total("sales", "units") == t["units"]
    )
    costs = (
        "trade_discount",
        "volume_discount",
        "promotions",
        "special_discount",
        "rebates",
        "cash_discounts",
        "returns",
        "material_cost",
        "conversion_cost",
        "plant_overhead",
        "freight",
        "commission",
    )
    assert total("sales", "list_sales") - sum(total("sales", c) for c in costs) == pytest.approx(
        t["contribution"], abs=0.5
    )
    assert total("budget", "net_sales") == pytest.approx(
        db.rows("SELECT sum(net_sales) AS v FROM core.budget")[0]["v"], abs=0.5
    )
    assert total("forecast_total", "units") == pytest.approx(
        db.rows(
            "SELECT sum(round(forecast)) AS v FROM mart.forecast WHERE split = 'future' AND family = 'Total' AND model"
            " = 'Average'"
        )[0]["v"],
        abs=12,
    )
    assert len(extracts.FILES) == len(list((FOLDER / "data").glob("*.csv"))) == 12


def test_excel_version_has_the_same_measures():
    book = openpyxl.load_workbook(FOLDER / "weatheriq_data_model.xlsx", read_only=True)
    listed = {r[2]: r[4] for r in book["Measures"].iter_rows(min_row=6, values_only=True) if r[2]}
    clean = lambda text: re.sub(r"\s+", " ", text).strip()
    assert {k: clean(v) for k, v in listed.items()} == {m.name: clean(m.expression) for m in model.measures()}
