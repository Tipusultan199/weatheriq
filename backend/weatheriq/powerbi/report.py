"""Report pages in Microsoft's PBIR format: six pages, one JSON file per visual."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..config import SYNTHETIC_NOTE
from .model import HOME, SOURCE, TABLES, measures

FOLDER = SOURCE / "WeatherIQ.Report"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/"
BASE_THEME = Path(__file__).with_name(
    "CY24SU10.json"
)  # Microsoft's default theme of October 2024, from microsoft/fabric-cicd (MIT license)
WIDTH, HEIGHT = 1280, 720
NAVY, GRAY, LIGHT = "#0B1F3A", "#647289", "#B3BECB"


# ---------------------------------------------------------------- building blocks


def lit(v) -> dict:
    """A constant in Power BI's expression syntax: 'text', true, 5L (whole number), 2D (decimal)."""
    text = {
        bool: lambda: str(v).lower(),
        int: lambda: f"{v}L",
        float: lambda: f"{v:g}D",
        str: lambda: "'" + v.replace("'", "''") + "'",
    }[type(v)]()
    return {"expr": {"Literal": {"Value": text}}}


def fill(color: str) -> dict:
    return {"solid": {"color": lit(color)}}


def field(name: str) -> tuple[dict, str, str]:
    """'Net Sales' is a measure, 'Family[Family]' a column. Returns the expression, its unique name and its short name."""
    if name.endswith("]"):
        table, column = name[:-1].split("[")
        if column not in {c.name for c in TABLES[table][1]}:
            raise ValueError(f"No column {name}")
        return (
            {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}},
            f"{table}.{column}",
            column,
        )
    if name not in {m.name for m in measures()}:
        raise ValueError(f"No measure {name}")
    return {"Measure": {"Expression": {"SourceRef": {"Entity": HOME}}, "Property": name}}, f"{HOME}.{name}", name


def role(*fields: str | tuple[str, str]) -> dict:
    """Fields of one role; a pair is (field, label)."""
    out = []
    for f in fields:
        name, label = f if isinstance(f, tuple) else (f, None)
        expression, ref, native = field(name)
        out.append(
            {"field": expression, "queryRef": ref, "nativeQueryRef": native}
            | ({"displayName": label} if label else {})
            | ({"active": True} if "Column" in expression else {})
        )
    return {"projections": out}


def only(name: str, *values) -> dict:
    """Filter: the column has one of the values."""
    expression = field(name)[0]
    table = expression["Column"]["Expression"]["SourceRef"]["Entity"]
    source = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": expression["Column"]["Property"]}}
    return {
        "Version": 2,
        "From": [{"Name": "t", "Entity": table, "Type": 0}],
        "Where": [{"Condition": {"In": {"Expressions": [source], "Values": [[lit(v)["expr"]] for v in values]}}}],
    }


def visual(
    kind: str,
    box: tuple[int, int, int, int],
    roles: dict | None = None,
    title: str = "",
    note: str = "",
    alt: str = "",
    sort: str = "",
    objects: dict | None = None,
    filters: list | None = None,
    sync: str = "",
) -> dict:
    x, y, w, h = box
    v: dict = {"visualType": kind}
    if roles:
        v["query"] = {"queryState": roles}
        if sort:
            v["query"]["sortDefinition"] = {
                "sort": [{"field": field(sort)[0], "direction": "Descending"}],
                "isDefaultSort": False,
            }
    if objects:
        v["objects"] = objects
    frame = {"title": [{"properties": {"show": lit(True), "text": lit(title)}}]} if title else {}
    frame |= {"subTitle": [{"properties": {"show": lit(True), "text": lit(note)}}]} if note else {}
    frame |= {"general": [{"properties": {"altText": lit(alt or title)}}]} if alt or title else {}
    if frame:
        v["visualContainerObjects"] = frame
    if sync:
        v["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
    v["drillFilterOtherVisuals"] = True
    return {"position": {"x": x, "y": y, "width": w, "height": h}, "visual": v} | (
        {"filterConfig": {"filters": filters}} if filters else {}
    )


def text(box: tuple[int, int, int, int], *lines: tuple[str, str, str, str]) -> dict:
    """Text box; every line is (text, font, size, color)."""
    paragraphs = [
        {"textRuns": [{"value": t, "textStyle": {"fontFamily": font, "fontSize": size, "color": color}}]}
        for t, font, size, color in lines
    ]
    return visual("textbox", box, objects={"general": [{"properties": {"paragraphs": paragraphs}}]})


def cards(box: tuple[int, int, int, int], *fields: str | tuple[str, str], columns: int = 0) -> dict:
    names = ", ".join(f if isinstance(f, str) else f[1] for f in fields)
    return visual(
        "cardVisual",
        box,
        {"Data": role(*fields)},
        alt=f"Key figures: {names}",
        objects={
            "layout": [{
                "properties": {
                    "orientation": lit(0.0),
                    "columnCount": lit(columns or len(fields)),
                    "cellPadding": lit(8),
                }
            }]
        },
    )


def slicer(box: tuple[int, int, int, int], name: str, start=None, one: bool = False) -> dict:
    column = field(name)[2]
    objects = {
        "data": [{"properties": {"mode": lit("Dropdown")}}],
        "selection": [{"properties": {"singleSelect": lit(one)}}],
    }
    if start is not None:
        objects["general"] = [{"properties": {"filter": {"filter": only(name, start)}}}]
    return visual("slicer", box, {"Values": role(name)}, objects=objects, alt=f"Filter: {column}", sync=column)


def series(*styles: tuple[str, str, bool]) -> dict:
    """Line colors by measure: (measure, color, dashed)."""
    points, lines = [], []
    for name, color, dashed in styles:
        ref = {"metadata": field(name)[1]}
        points.append({"properties": {"fill": fill(color)}, "selector": ref})
        lines.append({
            "properties": {
                "lineStyle": lit("dashed" if dashed else "solid"),
                "strokeWidth": lit(1.5 if dashed else 2.5),
            },
            "selector": ref,
        })
    return {"dataPoint": points, "lineStyles": lines}


# ---------------------------------------------------------------- pages

SLICERS = {
    "Period": ("Date[Period]", "Last 12 months"),
    "Region": ("Region[Region]", None),
    "Family": ("Family[Family]", None),
    "Channel": ("Channel[Channel]", None),
}


def page(title: str, note: str, filters: list[str], body: dict) -> dict:
    """Title, filters and footer are the same on every page."""
    left = WIDTH - 24 - 158 * len(filters) + 8
    head = {
        "title": text(
            (24, 14, left - 48, 56), (title, "Segoe UI Semibold", "18pt", NAVY), (note, "Segoe UI", "10pt", GRAY)
        )
    }
    head |= {f"filter-{f.lower()}": slicer((left + 158 * i, 14, 150, 54), *SLICERS[f]) for i, f in enumerate(filters)}
    return {
        "title": title,
        "visuals": head | body | {"footer": text((24, 694, 1232, 20), (SYNTHETIC_NOTE, "Segoe UI", "8pt", GRAY))},
    }


def pages() -> dict[str, dict]:
    every = ["Period", "Region", "Family", "Channel"]
    growth = ("Net Sales vs Last Year", "vs. last year")
    recent = {
        "name": "recent-periods",
        "field": field("Date[Period]")[0],
        "type": "Categorical",
        "filter": only("Date[Period]", "Prior 12 months", "Last 12 months", "Next 12 months"),
        "howCreated": "User",
    }
    return {
        "overview": page(
            "Executive overview",
            "Results against last year and budget",
            every,
            {
                "key-figures": cards(
                    (24, 80, 1232, 92),
                    "Net Sales",
                    "Gross Profit",
                    "Gross Margin",
                    "Contribution Margin",
                    "Price Realization",
                ),
                "changes": cards(
                    (24, 180, 1232, 76),
                    ("Net Sales vs Last Year", "Net sales vs. last year"),
                    ("Gross Profit vs Last Year", "Gross profit vs. last year"),
                    ("Gross Margin Change", "Gross margin vs. last year"),
                    ("Net Sales vs Budget", "Net sales vs. budget"),
                    ("Gross Profit vs Budget", "Gross profit vs. budget"),
                ),
                "trend": visual(
                    "lineChart",
                    (24, 268, 760, 420),
                    {
                        "Category": role("Date[Month]"),
                        "Y": role(
                            ("Net Sales", "Actual"),
                            ("Net Sales Last Year", "Last year"),
                            ("Budget Net Sales", "Budget"),
                        ),
                    },
                    "Net sales by month",
                    "The budget has no product or channel level. It disappears when you filter by channel.",
                    objects=series(
                        ("Net Sales", "#00A19B", False),
                        ("Net Sales Last Year", LIGHT, False),
                        ("Budget Net Sales", NAVY, True),
                    ),
                ),
                "families": visual(
                    "clusteredBarChart",
                    (796, 268, 460, 204),
                    {"Category": role("Family[Family]"), "Y": role("Net Sales")},
                    "Net sales by product family",
                    sort="Net Sales",
                ),
                "channels": visual(
                    "tableEx",
                    (796, 484, 460, 204),
                    {"Values": role("Channel[Channel]", "Net Sales", growth, "Contribution Margin")},
                    "Sales channels",
                    sort="Net Sales",
                ),
            },
        ),
        "profit": page(
            "Price and profit",
            "Where the list price goes, and why profit changed",
            every,
            {
                "waterfall": visual(
                    "waterfallChart",
                    (24, 80, 1232, 284),
                    {"Category": role("Waterfall Step[Waterfall Step]"), "Y": role(("Waterfall Value", "Amount"))},
                    "From list sales to contribution",
                    "The total is the contribution.",
                ),
                "bridge": visual(
                    "waterfallChart",
                    (24, 376, 760, 312),
                    {"Category": role("Bridge Step[Bridge Step]"), "Y": role(("Bridge Value", "Amount"))},
                    "Gross profit: from last year to this year",
                    "Price, volume and mix by product, region and channel. The total is this year's gross profit.",
                ),
                "price-change": slicer((796, 376, 460, 54), "Price Change[Price Change]", 0.03, one=True),
                "what-if": cards(
                    (796, 438, 460, 250),
                    ("Simulated Net Sales", "Net sales after the change"),
                    ("Simulated Contribution", "Contribution after the change"),
                    ("Contribution Effect of Price", "Effect on contribution"),
                    ("Simulated Units", "Units after the change"),
                    columns=2,
                ),
            },
        ),
        "products": page(
            "Products and prices",
            "Results by product and recommended price changes",
            every,
            {
                "matrix": visual(
                    "pivotTable",
                    (24, 80, 760, 608),
                    {
                        "Rows": role("Family[Family]", "Product[Product]"),
                        "Values": role("Net Sales", growth, "Gross Margin", "Contribution Margin", "Price Realization"),
                    },
                    "Product families and products",
                    sort="Net Sales",
                ),
                "price-actions": visual(
                    "tableEx",
                    (796, 80, 460, 316),
                    {
                        "Values": role(
                            "Product[Product]",
                            "Price Actions[Decision]",
                            ("Recommended Price Change", "Price change"),
                            ("Expected Price Effect", "Yearly effect"),
                        )
                    },
                    "Recommended price changes",
                    "Estimated effect on contribution in one year.",
                    sort="Expected Price Effect",
                ),
                "price-total": cards(
                    (796, 408, 460, 84),
                    ("Products to Reprice", "Products to reprice"),
                    ("Yearly Price Effect", "Expected yearly effect"),
                ),
                "elasticity": visual(
                    "clusteredBarChart",
                    (796, 504, 460, 184),
                    {"Category": role("Family[Family]"), "Y": role("Elasticity")},
                    "Price elasticity by family",
                    "Change in volume, in percent, when the price rises 1%.",
                    sort="Elasticity",
                ),
            },
        ),
        "rebates": page(
            "Discounts and rebates",
            "Statements follow the period and region filters, discounts follow all filters",
            every,
            {
                "key-figures": cards(
                    (24, 80, 1232, 92),
                    ("Rebates Accrued", "Accrued"),
                    ("Rebates Earned", "Earned"),
                    ("Rebates Paid", "Paid"),
                    ("Rebates Due", "Due"),
                    ("Rebates Overpaid", "Overpaid"),
                    ("Unapproved Discounts", "Unapproved discounts"),
                ),
                "quarters": visual(
                    "clusteredColumnChart",
                    (24, 184, 760, 240),
                    {
                        "Category": role("Date[Quarter]"),
                        "Y": role(("Rebates Accrued", "Accrued"), ("Rebates Earned", "Earned")),
                    },
                    "Rebates accrued and earned by quarter",
                ),
                "leakage": visual(
                    "clusteredBarChart",
                    (796, 184, 460, 240),
                    {"Category": role("Channel[Channel]"), "Y": role("Unapproved Discounts")},
                    "Special discounts without approval",
                    "Includes the part above the limit of the channel.",
                    sort="Unapproved Discounts",
                ),
                "statements": visual(
                    "tableEx",
                    (24, 436, 1232, 252),
                    {
                        "Values": role(
                            "Partner[Partner]",
                            "Partner[Partner Type]",
                            "Eligible Sales",
                            ("Rebates Accrued", "Accrued"),
                            ("Rebates Earned", "Earned"),
                            ("Rebates Paid", "Paid"),
                            ("Rebates Due", "Due"),
                            ("Rebates Overpaid", "Overpaid"),
                        )
                    },
                    "Rebate statements by partner",
                    sort="Eligible Sales",
                ),
            },
        ),
        "markets": page(
            "Markets",
            "Real building permits next to synthetic sales, last 12 months",
            ["Region"],
            {
                "key-figures": cards(
                    (24, 80, 1232, 92),
                    "Permits",
                    ("Permit Growth", "Permits vs. prior 12 months"),
                    "Distributors",
                    ("Permits per Distributor", "Permits per distributor"),
                    ("Sales Potential", "Sales potential"),
                ),
                "states": visual(
                    "scatterChart",
                    (24, 184, 760, 504),
                    {
                        "Category": role("State[State]"),
                        "Series": role("State[Market Position]"),
                        "X": role("Permits per Distributor"),
                        "Y": role("Penetration Index"),
                        "Size": role("Sales Potential"),
                    },
                    "Coverage and penetration by state",
                    "Lower right: many permits per distributor, few sales. Bubble size: sales potential. 1.00 is the"
                    " national average.",
                ),
                "ranking": visual(
                    "tableEx",
                    (796, 184, 460, 504),
                    {
                        "Values": role(
                            "State[State]",
                            "State[Market Position]",
                            "Permits",
                            ("Permit Growth", "Growth"),
                            "Distributors",
                            ("Penetration Index", "Penetration"),
                            ("Sales Potential", "Potential"),
                        )
                    },
                    "States by sales potential",
                    sort="Sales Potential",
                ),
            },
        ),
        "forecast": page(
            "Demand forecast",
            "Units for the next 12 months with an 80% interval",
            ["Family"],
            {
                "key-figures": cards(
                    (24, 80, 1232, 92), "Units Last 12 Months", "Forecast Next 12 Months", ("Forecast Growth", "Growth")
                ),
                "forecast": visual(
                    "lineChart",
                    (24, 184, 760, 504),
                    {
                        "Category": role("Date[Month]"),
                        "Y": role(
                            ("Units", "Actual"),
                            ("Forecast Units", "Forecast"),
                            ("Forecast Low 80%", "Low"),
                            ("Forecast High 80%", "High"),
                        ),
                    },
                    "Units by month",
                    "In 8 of 10 months the result should lie between low and high. The interval is shown for all"
                    " products or for one family.",
                    objects=series(
                        ("Units", NAVY, False),
                        ("Forecast Units", "#00A19B", False),
                        ("Forecast Low 80%", LIGHT, True),
                        ("Forecast High 80%", LIGHT, True),
                    ),
                    filters=[recent],
                ),
                "families": visual(
                    "tableEx",
                    (796, 184, 460, 504),
                    {
                        "Values": role(
                            "Family[Family]",
                            ("Units Last 12 Months", "Last 12 months"),
                            ("Forecast Next 12 Months", "Next 12 months"),
                            ("Forecast Growth", "Growth"),
                        )
                    },
                    "Forecast by product family",
                    sort="Forecast Next 12 Months",
                ),
            },
        ),
    }


# ---------------------------------------------------------------- files


def files() -> dict[str, dict]:
    """All JSON files of the project by path below powerbi/."""
    package = [
        {
            "name": "SharedResources",
            "type": "SharedResources",
            "items": [{"name": BASE_THEME.stem, "path": f"BaseThemes/{BASE_THEME.name}", "type": "BaseTheme"}],
        },
        {
            "name": "RegisteredResources",
            "type": "RegisteredResources",
            "items": [{"name": "WeatherIQ.json", "path": "WeatherIQ.json", "type": "CustomTheme"}],
        },
    ]
    version = {"visual": "2.0.0", "report": "3.0.0", "page": "2.0.0"}
    out = {
        "WeatherIQ.pbip": {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
            "version": "1.0",
            "artifacts": [{"report": {"path": "WeatherIQ.Report"}}],
            "settings": {"enableAutoRecovery": True},
        },
        "WeatherIQ.Report/definition.pbir": {
            "$schema": f"{SCHEMA}definitionProperties/2.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byPath": {"path": "../WeatherIQ.SemanticModel"}},
        },
        "WeatherIQ.Report/definition/version.json": {
            "$schema": f"{SCHEMA}definition/versionMetadata/1.0.0/schema.json",
            "version": "2.0.0",
        },
        "WeatherIQ.Report/definition/report.json": {
            "$schema": f"{SCHEMA}definition/report/3.0.0/schema.json",
            "themeCollection": {
                "baseTheme": {"name": BASE_THEME.stem, "reportVersionAtImport": version, "type": "SharedResources"},
                "customTheme": {
                    "name": "WeatherIQ.json",
                    "reportVersionAtImport": version,
                    "type": "RegisteredResources",
                },
            },
            "resourcePackages": package,
            "settings": {
                "useStylableVisualContainerHeader": True,
                "exportDataMode": "AllowSummarized",
                "defaultDrillFilterOtherVisuals": True,
                "useEnhancedTooltips": True,
            },
        },
        "WeatherIQ.Report/definition/pages/pages.json": {
            "$schema": f"{SCHEMA}definition/pagesMetadata/1.0.0/schema.json",
            "pageOrder": list(pages()),
            "activePageName": "overview",
        },
    }
    for name, p in pages().items():
        folder = f"WeatherIQ.Report/definition/pages/{name}"
        out[f"{folder}/page.json"] = {
            "$schema": f"{SCHEMA}definition/page/2.0.0/schema.json",
            "name": name,
            "displayName": p["title"],
            "displayOption": "FitToPage",
            "height": HEIGHT,
            "width": WIDTH,
        }
        for i, (key, v) in enumerate(p["visuals"].items()):
            unique = f"{name}-{key}"
            v = v | {"position": v["position"] | {"z": i * 100, "tabOrder": i * 100}}
            out[f"{folder}/visuals/{unique}/visual.json"] = {
                "$schema": f"{SCHEMA}definition/visualContainer/2.0.0/schema.json",
                "name": unique,
            } | v
    return out


def build() -> dict:
    if FOLDER.exists():
        shutil.rmtree(FOLDER)
    made = files()
    for path, content in made.items():
        (SOURCE / path).parent.mkdir(parents=True, exist_ok=True)
        (SOURCE / path).write_text(
            json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )
    resources = FOLDER / "StaticResources"
    for source, target in (
        (BASE_THEME, resources / "SharedResources" / "BaseThemes" / BASE_THEME.name),
        (SOURCE / "theme.json", resources / "RegisteredResources" / "WeatherIQ.json"),
    ):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source.read_text(encoding="utf-8-sig"), encoding="utf-8", newline="\n")
    return {"pages": len(pages()), "visuals": sum(p.endswith("visual.json") for p in made)}
