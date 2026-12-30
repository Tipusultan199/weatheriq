"""Native Excel PivotTables, added to a finished workbook.

xlsxwriter cannot create PivotTables. This module adds the needed parts to the file: one pivot cache for the data
sheet and one definition per table. Excel also refreshes the tables when the file is opened (refreshOnLoad).
The cells already hold the same numbers, so viewers without PivotTables show them too.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import quoteattr

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
SHEETS = "application/vnd.openxmlformats-officedocument.spreadsheetml"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


@dataclass
class Field:
    """Column of the data sheet.

    `items` lists the values of a grouping column; numbers have `low` and `high`; `formula` makes a calculated field.
    """

    name: str
    items: list | None = None
    low: float = 0
    high: float = 0
    formula: str | None = None


@dataclass
class Pivot:
    sheet: str
    name: str
    top: int  # 0-based row and column of the first cell of the table (not the page filters)
    left: int
    row: str
    values: list[tuple[str, str, int]]  # source field, caption, number format id
    column: str | None = None
    pages: list[str] = field(default_factory=list)


def tag(name: str, /, *content: str, **attributes) -> str:
    """An XML element. Attributes without a value (None) are left out; two underscores in a name become a colon."""
    head = "".join(f" {k.replace('__', ':')}={quoteattr(str(v))}" for k, v in attributes.items() if v is not None)
    return f"<{name}{head}>{''.join(content)}</{name}>" if content else f"<{name}{head}/>"


def _number(v) -> bool:
    return isinstance(v, (int, float))


def _records(rows: list[list], fields: list[Field]) -> str:
    places = [{v: i for i, v in enumerate(f.items)} if f.items is not None else None for f in fields if not f.formula]
    lines = [
        tag("r", *(tag("x", v=at[v]) if at else tag("n", v=repr(v)) for v, at in zip(row, places))) for row in rows
    ]
    return HEAD + tag("pivotCacheRecords", *lines, xmlns=MAIN, xmlns__r=REL, count=len(rows))


def _cache(sheet: str, ref: str, fields: list[Field], count: int) -> str:
    out = []
    for f in fields:
        if f.formula:
            out.append(tag("cacheField", name=f.name, numFmtId=0, formula=f.formula, databaseField=0))
            continue
        numbers = {"containsSemiMixedTypes": 0, "containsString": 0, "containsNumber": 1}
        if f.items is None:
            shared = tag("sharedItems", **numbers, minValue=f.low, maxValue=f.high)
        elif all(_number(v) for v in f.items):
            limits = {"containsInteger": 1, "minValue": min(f.items), "maxValue": max(f.items)}
            shared = tag("sharedItems", *(tag("n", v=v) for v in f.items), **numbers, **limits, count=len(f.items))
        else:
            values = (tag("n" if _number(v) else "s", v=v) for v in f.items)
            shared = tag("sharedItems", *values, count=len(f.items))
        out.append(tag("cacheField", shared, name=f.name, numFmtId=0))
    return HEAD + tag(
        "pivotCacheDefinition",
        tag("cacheSource", tag("worksheetSource", ref=ref, sheet=sheet), type="worksheet"),
        tag("cacheFields", *out, count=len(fields)),
        xmlns=MAIN,
        xmlns__r=REL,
        r__id="rId1",
        refreshOnLoad=1,
        refreshedBy="WeatherIQ",
        createdVersion=6,
        refreshedVersion=6,
        minRefreshableVersion=3,
        recordCount=count,
    )


def _table(p: Pivot, fields: list[Field], cell) -> str:
    names = [f.name for f in fields]
    rows = len(fields[names.index(p.row)].items)
    columns = len(fields[names.index(p.column)].items) + 1 if p.column else len(p.values)
    axis = {p.row: "axisRow", **({p.column: "axisCol"} if p.column else {}), **{x: "axisPage" for x in p.pages}}
    used = {v[0] for v in p.values}
    parts = []
    for f in fields:
        if f.name in axis:
            items = [tag("item", x=i) for i in range(len(f.items))] + [tag("item", t="default")]
            parts.append(tag("pivotField", tag("items", *items, count=len(items)), axis=axis[f.name], showAll=0))
        else:
            fixed = {"dragToRow": 0, "dragToCol": 0, "dragToPage": 0} if f.formula else {}
            parts.append(tag("pivotField", dataField=1 if f.name in used else None, **fixed, showAll=0))

    total = tag("i", tag("x"), t="grand")
    line = lambda n: [tag("i", tag("x", v=i or None)) for i in range(n)]
    two = 1 if p.column else 0  # header rows: field names and column items
    ref = f"{cell(p.top, p.left)}:{cell(p.top + two + rows + 1, p.left + columns)}"
    if p.column:
        across = tag("colFields", tag("field", x=names.index(p.column)), count=1)
        across += tag("colItems", *line(columns - 1), total, count=columns)
    elif len(p.values) > 1:
        items = (tag("i", tag("x", v=i or None), i=i or None) for i in range(len(p.values)))
        across = tag("colFields", tag("field", x=-2), count=1) + tag("colItems", *items, count=len(p.values))
    else:
        across = tag("colItems", tag("i"), count=1)
    pages = [tag("pageField", fld=names.index(x), hier=-1) for x in p.pages]
    data = [
        tag("dataField", name=caption, fld=names.index(source), baseField=0, baseItem=0, numFmtId=number)
        for source, caption, number in p.values
    ]
    several = bool(p.column) or len(p.values) > 1
    return HEAD + tag(
        "pivotTableDefinition",
        tag(
            "location",
            ref=ref,
            firstHeaderRow=0 if several and not p.column else 1,
            firstDataRow=1 + two,
            firstDataCol=1,
            rowPageCount=len(p.pages) or None,
            colPageCount=1 if p.pages else None,
        ),
        tag("pivotFields", *parts, count=len(fields)),
        tag("rowFields", tag("field", x=names.index(p.row)), count=1),
        tag("rowItems", *line(rows), total, count=rows + 1),
        across,
        tag("pageFields", *pages, count=len(pages)) if pages else "",
        tag("dataFields", *data, count=len(data)),
        tag(
            "pivotTableStyleInfo",
            name="PivotStyleLight16",
            showRowHeaders=1,
            showColHeaders=1,
            showRowStripes=0,
            showColStripes=0,
            showLastColumn=1,
        ),
        xmlns=MAIN,
        name=p.name,
        cacheId=1,
        applyNumberFormats=0,
        applyBorderFormats=0,
        applyFontFormats=0,
        applyPatternFormats=0,
        applyAlignmentFormats=0,
        applyWidthHeightFormats=1,
        dataCaption="Values",
        updatedVersion=6,
        minRefreshableVersion=3,
        useAutoFormatting=1,
        itemPrintTitles=1,
        createdVersion=6,
        indent=0,
        outline=1,
        outlineData=1,
        multipleFieldFilters=0,
        rowHeaderCaption=p.row,
        colHeaderCaption=p.column,
    )


def add(book: bytes, data_sheet: str, fields: list[Field], rows: list[list], pivots: list[Pivot]) -> bytes:
    """Returns the workbook with the PivotTables.

    `rows` repeats the data sheet, which starts in cell A1 with the field names.
    """
    from xlsxwriter.utility import xl_rowcol_to_cell

    source = zipfile.ZipFile(io.BytesIO(book))
    files = {n: source.read(n) for n in source.namelist()}
    text = lambda n: files[n].decode("utf-8")
    link = lambda key, kind, target: tag("Relationship", Id=key, Type=f"{REL}/{kind}", Target=target)
    links_file = lambda *all_links: (HEAD + tag("Relationships", *all_links, xmlns=PKG)).encode()
    override = lambda part, kind: tag("Override", PartName=f"/{part}", ContentType=f"{SHEETS}.{kind}+xml")

    workbook, links = text("xl/workbook.xml"), text("xl/_rels/workbook.xml.rels")
    ids = dict(re.findall(r'<sheet name="([^"]+)"[^>]*r:id="([^"]+)"', workbook))
    targets = dict(re.findall(r'<Relationship Id="([^"]+)"[^>]*Target="([^"]+)"', links))

    cache = "xl/pivotCache/pivotCache"
    area = f"A1:{xl_rowcol_to_cell(len(rows), sum(not f.formula for f in fields) - 1)}"
    files[f"{cache}Definition1.xml"] = _cache(data_sheet, area, fields, len(rows)).encode("utf-8")
    files[f"{cache}Records1.xml"] = _records(rows, fields).encode("utf-8")
    files["xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels"] = links_file(
        link("rId1", "pivotCacheRecords", "pivotCacheRecords1.xml")
    )
    to_cache = link("rIdPivot1", "pivotCacheDefinition", "pivotCache/pivotCacheDefinition1.xml")
    links = links.replace("</Relationships>", f"{to_cache}</Relationships>")
    caches = tag("pivotCaches", tag("pivotCache", cacheId=1, r__id="rIdPivot1"))
    workbook = re.sub(r"(<calcPr[^>]*/>)", lambda m: m[1] + caches, workbook, count=1)
    added = "".join(override(f"{cache}{x}1.xml", f"pivotCache{x}") for x in ("Definition", "Records"))
    for i, p in enumerate(pivots, 1):
        part = f"xl/pivotTables/pivotTable{i}.xml"
        files[part] = _table(p, fields, xl_rowcol_to_cell).encode("utf-8")
        files[f"xl/pivotTables/_rels/pivotTable{i}.xml.rels"] = links_file(
            link("rId1", "pivotCacheDefinition", "../pivotCache/pivotCacheDefinition1.xml")
        )
        added += override(part, "pivotTable")
        name = f"xl/worksheets/_rels/{targets[ids[p.sheet]].split('/')[-1]}.rels"
        old = files[name].decode("utf-8") if name in files else f'{HEAD}<Relationships xmlns="{PKG}"></Relationships>'
        to_table = link(f"rIdPivot{i}", "pivotTable", f"../pivotTables/pivotTable{i}.xml")
        files[name] = old.replace("</Relationships>", f"{to_table}</Relationships>").encode("utf-8")
    files["[Content_Types].xml"] = text("[Content_Types].xml").replace("</Types>", f"{added}</Types>").encode("utf-8")
    files["xl/workbook.xml"], files["xl/_rels/workbook.xml.rels"] = workbook.encode("utf-8"), links.encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, content in files.items():
            info = zipfile.ZipInfo(n, (2020, 1, 1, 0, 0, 0))  # a fixed date: the same data gives the same file
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, content)
    return out.getvalue()
