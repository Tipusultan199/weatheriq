"""Semantic model: tables, relationships and measures, written in Microsoft's TMDL format."""

from __future__ import annotations

import json
import re
import shutil
import uuid
from dataclasses import dataclass

from ..config import ROOT

SOURCE = ROOT / "powerbi"
FOLDER = SOURCE / "WeatherIQ.SemanticModel"
HOME = "Key Figures"  # home table of the measures
PARAMETERS = {"DataFolder": "Text", "ReadCsv": "Function"}
MONTH = "mmm yyyy"
FORMATS = {
    "money": r"\$#,0;(\$#,0);\$#,0",
    "money2": r"\$#,0.00",
    "money3": r"\$#,0.000",
    "number": "#,0",
    "number2": "#,0.00",
    "percent": "0.0%;-0.0%;0.0%",
    "change": "+0.0%;-0.0%;0.0%",
    "points": '+0.0 "pts";-0.0 "pts";0.0 "pts"',
    "boolean": "",
}


@dataclass(frozen=True)
class Column:
    name: str
    kind: str  # int64, double, string, dateTime, boolean
    hidden: bool = False
    format: str = ""
    sort_by: str = ""
    category: str = ""
    key: bool = False


@dataclass(frozen=True)
class Measure:
    name: str
    expression: str
    description: str
    folder: str
    format: str
    hidden: bool


def _hidden(kind: str, *names: str) -> list[Column]:
    return [Column(n, kind, hidden=True) for n in names]


C = Column
TABLES: dict[str, tuple[bool, list[Column]]] = (
    {  # name: (hidden, columns); a table with only hidden columns is hidden itself
        HOME: (False, _hidden("string", "Note")),
        "Date": (
            False,
            [
                C("Date", "dateTime", key=True, format="Short Date"),
                C("Month", "dateTime", format=MONTH),
                C("Year Month", "string"),
                C("Quarter", "string"),
                C("Year", "string"),
                C("Months Ago", "int64", hidden=True),
                C("Period", "string", sort_by="Period Order"),
                C("Period Order", "int64", hidden=True),
                C("Has Sales", "boolean", hidden=True),
            ],
        ),
        "Family": (
            False,
            [
                C("family_id", "int64", hidden=True, key=True),
                C("Family", "string"),
                C("Price Elasticity", "double", format="0.00"),
            ],
        ),
        "Product": (
            False,
            [
                C("sku_id", "int64", hidden=True, key=True),
                C("SKU", "string"),
                C("Product", "string"),
                C("Product Line", "string"),
                C("family_id", "int64", hidden=True),
                C("Unit", "string"),
                C("Width (in)", "double", format="#,0.##"),
                C("Length (ft)", "double", format="#,0.##"),
                C("Coverage (sq ft)", "double", format="#,0.0"),
            ],
        ),
        "Region": (False, [C("region_id", "int64", hidden=True, key=True), C("Region", "string")]),
        "Channel": (
            False,
            [
                C("channel_id", "int64", hidden=True, key=True),
                C("Channel", "string"),
                C("Description", "string"),
                C("Special Discount Limit", "double", format="0.0%"),
            ],
        ),
        "State": (
            False,
            [
                C("State Code", "string", key=True),
                C("State", "string", category="StateOrProvince"),
                C("region_id", "int64", hidden=True),
                C("Division", "string"),
                *_hidden("int64", "permits_12m", "permits_prior_12m", "distributors"),
                *_hidden("double", "net_sales_12m", "average_sales_12m", "headroom"),
                C("Market Rank", "int64"),
                C("Market Position", "string"),
            ],
        ),
        "Partner": (
            False,
            [
                C("partner_id", "string", hidden=True, key=True),
                C("Partner", "string"),
                C("Partner Type", "string"),
                C("State Code", "string", hidden=True),
            ],
        ),
        "Sales": (
            True,
            [
                *_hidden("dateTime", "month"),
                *_hidden("int64", "sku_id", "region_id", "channel_id", "units"),
                *_hidden(
                    "double",
                    "list_sales",
                    "trade_discount",
                    "volume_discount",
                    "promotions",
                    "special_discount",
                    "unapproved_discount",
                    "rebates",
                    "cash_discounts",
                    "returns",
                    "material_cost",
                    "conversion_cost",
                    "plant_overhead",
                    "freight",
                    "commission",
                ),
            ],
        ),
        "Budget": (
            True,
            [
                *_hidden("dateTime", "month"),
                *_hidden("int64", "family_id", "region_id"),
                *_hidden("double", "net_sales", "gross_profit"),
                *_hidden("int64", "units"),
            ],
        ),
        "Rebate Statements": (
            False,
            [
                *_hidden("dateTime", "quarter_start"),
                *_hidden("string", "partner_id"),
                C("Agreed Tier", "string"),
                C("Reached Tier", "string"),
                C("Status", "string"),
                *_hidden("double", "eligible_sales", "accrued", "earned", "paid"),
            ],
        ),
        "Price Actions": (
            False,
            [
                *_hidden("int64", "sku_id"),
                C("Decision", "string"),
                C("Reason", "string"),
                *_hidden("double", "list_price"),
                *_hidden("double", "price_change"),
                *_hidden("double", "new_price", "sales_effect", "contribution_effect", "effect_low", "effect_high"),
            ],
        ),
        "Forecast": (
            True,
            [
                *_hidden("dateTime", "month"),
                *_hidden("int64", "family_id", "units", "low_80", "high_80", "low_95", "high_95"),
            ],
        ),
        "Forecast Total": (
            True,
            [*_hidden("dateTime", "month"), *_hidden("int64", "units", "low_80", "high_80", "low_95", "high_95")],
        ),
        "Price Change": (False, [C("Price Change", "double", format=FORMATS["change"])]),
        "Waterfall Step": (
            False,
            [C("Waterfall Step", "string", sort_by="Step Order"), C("Step Order", "int64", hidden=True)],
        ),
        "Bridge Step": (
            False,
            [C("Bridge Step", "string", sort_by="Step Order"), C("Step Order", "int64", hidden=True)],
        ),
    }
)
RELATIONSHIPS = [  # many side, one side
    ("Sales", "month", "Date", "Date"),
    ("Sales", "sku_id", "Product", "sku_id"),
    ("Sales", "region_id", "Region", "region_id"),
    ("Sales", "channel_id", "Channel", "channel_id"),
    ("Product", "family_id", "Family", "family_id"),
    ("Budget", "month", "Date", "Date"),
    ("Budget", "family_id", "Family", "family_id"),
    ("Budget", "region_id", "Region", "region_id"),
    ("Forecast", "month", "Date", "Date"),
    ("Forecast", "family_id", "Family", "family_id"),
    ("Forecast Total", "month", "Date", "Date"),
    ("Rebate Statements", "quarter_start", "Date", "Date"),
    ("Rebate Statements", "partner_id", "Partner", "partner_id"),
    ("Partner", "State Code", "State", "State Code"),
    ("State", "region_id", "Region", "region_id"),
    ("Price Actions", "sku_id", "Product", "sku_id"),
]


def queries() -> dict[str, str]:
    """Power Query scripts by name: the parameter and the function first, then the tables."""
    return {n: (SOURCE / "queries" / f"{n}.pq").read_text(encoding="utf-8").strip() for n in [*PARAMETERS, *TABLES]}


def about(script: str) -> list[str]:
    """The comment lines at the top of a script describe the table."""
    out = []
    for line in script.splitlines():
        if not line.startswith("//"):
            break
        out.append(line[2:].strip())
    return out


def measures() -> list[Measure]:
    """Reads measures.dax. Every block starts with a /// description, then /// @folder ... @format ..."""
    text = (SOURCE / "measures.dax").read_text(encoding="utf-8")
    out = []
    for block in re.split(r"\n(?=/// (?!@))", text)[1:]:
        lines = block.strip().splitlines()
        tags = re.fullmatch(r"/// @folder (?P<folder>.+?) @format (?P<format>\w+)(?P<hidden> @hidden)?", lines[1])
        if not tags or tags["format"] not in FORMATS:
            raise ValueError(f"measures.dax: no valid @folder and @format line in\n{block}")
        name, expression = "\n".join(lines[2:]).split(" =", 1)
        out.append(
            Measure(
                name.strip(), expression.strip(), lines[0][4:], tags["folder"], tags["format"], bool(tags["hidden"])
            )
        )
    if len({m.name for m in out}) != len(out):
        raise ValueError("measures.dax: two measures have the same name")
    return out


def _name(n: str) -> str:
    return n if re.fullmatch(r"\w+", n) else "'" + n.replace("'", "''") + "'"


def _tag(*parts: str) -> str:
    """A fixed id for every object, so that a rebuild changes nothing."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "weatheriq/" + "/".join(parts)))


def _indent(text: str, tabs: int) -> str:
    return "\n".join("\t" * tabs + line if line.strip() else "" for line in text.splitlines())


def _table(name: str, script: str, found: list[Measure]) -> str:
    hidden, columns = TABLES[name]
    out = [*(f"/// {line}" for line in about(script)), f"table {_name(name)}"]
    out += (
        ["\tisHidden"] * hidden + [f"\tlineageTag: {_tag(name)}"] + ["\tdataCategory: Time"] * (name == "Date") + [""]
    )
    for m in found if name == HOME else []:
        out.append(f"\t/// {m.description}")
        many = "\n" in m.expression
        out.append(f"\tmeasure {_name(m.name)} =" + ("" if many else f" {m.expression}"))
        out += [_indent(m.expression, 3)] * many
        out += [f"\t\tformatString: {FORMATS[m.format]}"] * bool(FORMATS[m.format]) + ["\t\tisHidden"] * m.hidden
        out += [f"\t\tdisplayFolder: {m.folder}", f"\t\tlineageTag: {_tag(name, m.name)}", ""]
    for c in columns:
        out += [f"\tcolumn {_name(c.name)}", f"\t\tdataType: {c.kind}"]
        out += ["\t\tisHidden"] * c.hidden + ["\t\tisKey"] * c.key + [f"\t\tformatString: {c.format}"] * bool(c.format)
        out += [f"\t\tlineageTag: {_tag(name, 'column', c.name)}"] + [f"\t\tdataCategory: {c.category}"] * bool(
            c.category
        )
        out += (
            ["\t\tsummarizeBy: none", f"\t\tsourceColumn: {c.name}"]
            + [f"\t\tsortByColumn: {_name(c.sort_by)}"] * bool(c.sort_by)
            + [""]
        )
        out += ["\t\tannotation SummarizationSetBy = Automatic", ""] + [
            "\t\tannotation UnderlyingDateTimeDataType = Date",
            "",
        ] * (c.kind == "dateTime")
    out += [
        f"\tpartition {_name(name)} = m",
        "\t\tmode: import",
        "\t\tsource =",
        _indent(script, 4),
        "",
        "\tannotation PBI_ResultType = Table",
        "",
    ]
    return "\n".join(out)


def files() -> dict[str, str]:
    """All files of the semantic model by path."""
    scripts, found = queries(), measures()
    out = {
        "definition.pbism": (
            json.dumps(
                {
                    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
                    "version": "4.2",
                    "settings": {},
                },
                indent=2,
            )
            + "\n"
        ),
        "definition/database.tmdl": "database\n\tcompatibilityLevel: 1600\n",
        "definition/model.tmdl": "\n".join([
            "model Model",
            "\tculture: en-US",
            "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
            "\tdiscourageImplicitMeasures",
            "\tsourceQueryCulture: en-US",
            "\tdataAccessOptions",
            "\t\tlegacyRedirects",
            "\t\treturnErrorValuesAsNull",
            "",
            "annotation __PBI_TimeIntelligenceEnabled = 0",
            "",
            f"annotation PBI_QueryOrder = {json.dumps(list(scripts))}",
            "",
            *(f"ref table {_name(t)}" for t in TABLES),
            "",
        ]),
        "definition/relationships.tmdl": "\n".join(
            f"relationship {_tag('relationship', *r)}\n\tfromColumn: {_name(r[0])}.{_name(r[1])}\n\ttoColumn:"
            f" {_name(r[2])}.{_name(r[3])}\n"
            for r in RELATIONSHIPS
        ),
    }
    parts = []
    for name, kind in PARAMETERS.items():
        code = "\n".join(line for line in scripts[name].splitlines() if not line.startswith("//"))
        parts += [
            *(f"/// {line}" for line in about(scripts[name])),
            f"expression {name} =" + (f" {code}" if "\n" not in code else "\n" + _indent(code, 2)),
            f"\tlineageTag: {_tag('expression', name)}",
            "",
            f"\tannotation PBI_ResultType = {kind}",
            "",
        ]
    out["definition/expressions.tmdl"] = "\n".join(parts)
    return out | {f"definition/tables/{t}.tmdl": _table(t, scripts[t], found) for t in TABLES}


def build() -> dict:
    if FOLDER.exists():
        shutil.rmtree(FOLDER)
    for path, text in files().items():
        (FOLDER / path).parent.mkdir(parents=True, exist_ok=True)
        (FOLDER / path).write_text(text, encoding="utf-8", newline="\n")
    return {"tables": len(TABLES), "relationships": len(RELATIONSHIPS), "measures": len(measures())}
