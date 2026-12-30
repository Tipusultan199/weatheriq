"""Builds and tests powerbi/weatheriq_data_model.xlsx with the same queries, relationships and measures as the Power BI project.

    python tools/excel_data_model.py build     Excel for Windows runs every Power Query script and every measure (about three minutes)
    python tools/excel_data_model.py check     compares the measures with the platform's own Python and SQL results

Excel and Power BI share the Power Query language and the DAX engine. The workbook is therefore the test bench for the
project files, a data model that opens without Power BI, and a file that Power BI Desktop can import.
"""

from __future__ import annotations

import datetime as dt
import getpass
import re
import shutil
import sys
import tempfile
import time
import zipfile
import zlib
from decimal import Decimal
from pathlib import Path

import pythoncom
import win32api
import win32com.client
import win32con
import win32event
import win32process

from weatheriq import db
from weatheriq.analytics import forecast_view, metrics, pricing, simulator
from weatheriq.config import SYNTHETIC_NOTE
from weatheriq.powerbi import extracts, model

TARGET = model.SOURCE / "weatheriq_data_model.xlsx"
SOFT_TEAL = 0x8A8F3F  # BGR
NAVY, TEAL, INK, MUTED, LINE, SOFT = 0x3F1F0B, 0x6D7200, 0x3A2110, 0x726B4C, 0xEDE7E1, 0xF9F7F4  # BGR
CUBE = "ThisWorkbookDataModel"
BUSY = (
    -2147418111,
    -2147417846,
    -2146777998,
)  # Excel answers one of these while it is still working on the call before
START = time.time()


def say(text: str) -> None:
    print(f"{time.time() - START:6.1f} s  {text}", flush=True)


def patient(call, *args):
    """Repeats a call while Excel is busy, for at most two minutes."""
    for _ in range(240):
        try:
            return call(*args)
        except pythoncom.com_error as e:
            if e.hresult not in BUSY and (e.excepinfo or [0])[-1] not in BUSY:
                raise
            time.sleep(0.5)
    raise TimeoutError("Excel did not answer for two minutes")


def close(book) -> None:
    book._FlagAsMethod("Close")
    patient(book.Close, False)


class Excel:
    """An own hidden Excel instance. It is closed even when something fails."""

    def __enter__(self):
        self.app = win32com.client.DispatchEx("Excel.Application")
        self.process = win32api.OpenProcess(
            win32con.SYNCHRONIZE | win32con.PROCESS_TERMINATE,
            False,
            win32process.GetWindowThreadProcessId(self.app.Hwnd)[1],
        )
        self.app.Visible = False
        self.app.DisplayAlerts = False
        self.app.ScreenUpdating = False
        return self.app

    def __exit__(self, *_):
        try:
            for book in patient(lambda: list(self.app.Workbooks)):
                close(book)
            patient(self.app.Quit)
        finally:
            del self.app
            if win32event.WaitForSingleObject(self.process, 20_000) != win32event.WAIT_OBJECT_0:
                win32process.TerminateProcess(self.process, 1)  # only the instance started above


def _format(m, kind: str):
    """Number format object of a measure. These properties take arguments, which pywin32 only passes with a direct call."""
    name, args = {
        "money": ("ModelFormatCurrency", ("$", 0)),
        "money2": ("ModelFormatCurrency", ("$", 2)),
        "money3": ("ModelFormatCurrency", ("$", 3)),
        "number": ("ModelFormatWholeNumber", (True,)),
        "number2": ("ModelFormatDecimalNumber", (True, 2)),
        "points": ("ModelFormatDecimalNumber", (True, 1)),
        "percent": ("ModelFormatPercentageNumber", (False, 1)),
        "change": ("ModelFormatPercentageNumber", (False, 1)),
        "boolean": ("ModelFormatBoolean", ()),
    }[kind]
    return m._oleobj_.Invoke(m._oleobj_.GetIDsOfNames(name), 0, pythoncom.DISPATCH_PROPERTYGET, 1, *args)


def load(book) -> None:
    scripts = model.queries()
    default = scripts["DataFolder"]
    scripts["DataFolder"] = default.replace("C:\\weatheriq\\powerbi\\data\\", str(extracts.FOLDER) + "\\")
    for name, script in scripts.items():
        book.Queries.Add(name, script)
    for name in model.TABLES:
        source = (
            f'OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location="{name}";Extended Properties=""'
        )
        book.Connections.Add2(f"Query - {name}", "", source, f'"{name}"', 6, True, False)
    say(f"{book.Model.ModelTables.Count} tables loaded")
    book.Queries("DataFolder").Formula = default  # no private path in the finished file
    tables = {t.Name: t for t in book.Model.ModelTables}
    for a, b, c, d in model.RELATIONSHIPS:
        book.Model.ModelRelationships.Add(tables[a].ModelTableColumns(b), tables[c].ModelTableColumns(d))
    say(f"{book.Model.ModelRelationships.Count} relationships")
    for m in model.measures():
        book.Model.ModelMeasures.Add(
            m.name, tables[model.HOME], m.expression, _format(book.Model, m.format), m.description
        )
    say(f"{book.Model.ModelMeasures.Count} measures")


def _text(cell, value, size=10, bold=False, color=INK):
    cell.Value = value
    cell.Font.Size, cell.Font.Bold, cell.Font.Color = size, bold, color


def _sheet(book, name: str, title: str, subtitle: str):
    ws = book.Worksheets.Add(After=book.Worksheets(book.Worksheets.Count))
    ws.Name = name
    ws.Activate()
    book.Application.ActiveWindow.DisplayGridlines = False
    ws.Cells.Font.Name, ws.Cells.Font.Size, ws.Cells.Font.Color = "Arial", 10, INK
    ws.Columns(1).ColumnWidth = 2
    page = ws.PageSetup
    page.Orientation, page.Zoom, page.FitToPagesWide, page.FitToPagesTall = 2, False, 1, False
    _text(ws.Range("B2"), title, 18, True, NAVY)
    _text(ws.Range("B3"), subtitle, 10, False, MUTED)
    return ws


def _pivot(book, ws, cell: str, name: str, row: str, values: list[tuple[str, str]], total: bool = True):
    cache = book.PivotCaches().Create(2, book.Connections(CUBE))
    table = cache.CreatePivotTable(ws.Range(cell), name)
    table.CubeFields(row).Orientation = 1
    for measure, caption in values:
        table.AddDataField(table.CubeFields(f"[Measures].[{measure}]"), caption)
    table.RowAxisLayout(1)
    table.ColumnGrand = table.RowGrand = total
    table.TableStyle2 = "PivotStyleLight1"
    table.HasAutoFormat = False
    table.CompactLayoutRowHeader = row.split(".")[-1].strip("[]")
    return table


def overview(book) -> None:
    ws = _sheet(
        book,
        "Overview",
        "WeatherIQ data model",
        "PivotTables and cube formulas on one data model. Click the buttons on the right to filter everything on this"
        " sheet.",
    )
    families = _pivot(
        book,
        ws,
        "B12",
        "ByFamily",
        "[Family].[Family]",
        [
            ("Net Sales", "Net sales"),
            ("Net Sales vs Last Year", "vs. last year"),
            ("Gross Margin", "Gross margin"),
            ("Contribution Margin", "Contribution margin"),
            ("Price Realization", "Price realization"),
        ],
    )
    channels = _pivot(
        book,
        ws,
        "B25",
        "ByChannel",
        "[Channel].[Channel]",
        [
            ("Net Sales", "Net sales "),
            ("Net Sales vs Last Year", "vs. last year "),
            ("Special Discount Rate", "Special discount rate"),
            ("Unapproved Discounts", "Unapproved discounts"),
            ("Contribution Margin", "Contribution margin "),
        ],
    )
    months = _pivot(
        book,
        ws,
        "B53",
        "ByMonth",
        "[Date].[Year Month]",
        [("Net Sales", "This year"), ("Net Sales Last Year", "Last year")],
        total=False,
    )
    _text(ws.Range("B11"), "Product families", 12, True, NAVY)
    _text(ws.Range("B24"), "Channels", 12, True, NAVY)
    _text(ws.Range("B34"), "Net sales by month, US dollars", 12, True, NAVY)
    _text(ws.Range("B52"), "Values behind the chart", 12, True, NAVY)
    first = None
    left, top = ws.Range("J2").Left, ws.Range("J2").Top
    for i, (table, column, start) in enumerate((
        ("Date", "Period", "Last 12 months"),
        ("Region", "Region", None),
        ("Family", "Family", None),
        ("Channel", "Channel", None),
    )):
        cache = book.SlicerCaches.Add2(families, f"[{table}].[{column}]")
        height = (138, 126, 196, 142)[i]
        slicer = cache.Slicers.Add(ws, f"[{table}].[{column}].[{column}]", column, column, top, left, 170, height)
        slicer.Style = "SlicerStyleLight1"
        slicer.Shape.Placement = 3  # keeps its size when rows and columns change
        top += height + 10
        for other in (channels, months):
            cache.PivotTables.AddPivotTable(other)
        if start:
            first = cache
            cache.VisibleSlicerItemsList = (f"[{table}].[{column}].&[{start}]",)
    names = ",".join(c.Name for c in book.SlicerCaches)
    for cell, (label, measure, change, note) in zip(
        ("B", "C", "E", "G"),
        (
            ("Net sales", "Net Sales", "Net Sales vs Last Year", "vs. last year"),
            ("Gross profit", "Gross Profit", "Gross Profit vs Last Year", "vs. last year"),
            ("Gross margin", "Gross Margin", "Gross Margin Change", "pts vs. last year"),
            ("Contribution", "Contribution", "Contribution vs Last Year", "vs. last year"),
        ),
        strict=True,
    ):
        _text(ws.Range(f"{cell}5"), label, 10, True, MUTED)
        ws.Range(f"{cell}6").Formula = f'=CUBEVALUE("{CUBE}","[Measures].[{measure}]",{names})'
        ws.Range(f"{cell}6").Font.Size, ws.Range(f"{cell}6").Font.Bold, ws.Range(f"{cell}6").Font.Color = 18, True, NAVY
        ws.Range(f"{cell}6").NumberFormat = "0.0%" if "Margin" in measure else '$#,##0.0,,"M"'
        ws.Range(f"{cell}7").Formula = f'=IFERROR(CUBEVALUE("{CUBE}","[Measures].[{change}]",{names})+0,"")'
        ws.Range(f"{cell}7").NumberFormat = (
            f'+0.0 "{note}";-0.0 "{note}"' if "pts" in note else f'+0.0% "{note}";-0.0% "{note}"'
        )
        for r in (5, 6, 7):
            ws.Range(f"{cell}{r}").HorizontalAlignment = -4131
    _text(ws.Range("B9"), SYNTHETIC_NOTE, 9, False, MUTED)
    for table in (families, channels, months):
        head = table.TableRange1.Rows(1)
        head.WrapText, head.VerticalAlignment, head.HorizontalAlignment = True, -4107, -4152
        head.Cells(1, 1).HorizontalAlignment = -4131
        table.TableRange1.Columns(1).HorizontalAlignment = -4131
    for letter, width in zip(
        "BCDEFGHI", (29, 16, 15, 21, 21, 21, 4, 2), strict=True
    ):  # PivotTables change the widths when they are created
        ws.Columns(letter).ColumnWidth = width
    left = ws.Range("I2").Left
    for cache in book.SlicerCaches:
        for slicer in cache.Slicers:
            slicer.Left = left
    place = ws.Range("B35:G50")
    shape = ws.Shapes.AddChart2(227, 4, place.Left, place.Top, place.Width, place.Height)
    chart = shape.Chart
    chart.SetSourceData(months.TableRange1)
    chart.HasTitle, chart.HasLegend = False, True
    chart.Legend.Position = -4160
    chart.ShowAllFieldButtons = False
    for i, color in ((1, TEAL), (2, 0xCBBEB3)):
        line = chart.SeriesCollection(i).Format.Line
        line.ForeColor.RGB, line.Weight = color, 2
    chart.ChartArea.Font.Name, chart.ChartArea.Font.Size = "Arial", 9
    chart.Axes(2).TickLabels.NumberFormat = '$#,##0,,"M"'
    chart.Axes(2).MajorGridlines.Format.Line.ForeColor.RGB = LINE
    shape.Name, shape.AlternativeText = (
        "Net sales by month",
        "Line chart of net sales by month, this year and last year",
    )
    say(f"overview with {book.SlicerCaches.Count} slicers, first filter {first.VisibleSlicerItemsList[0]}")


def documentation(book) -> None:
    ws = _sheet(
        book,
        "Measures",
        "Measures",
        "Every measure of the model with its DAX. The same text is in powerbi/measures.dax.",
    )
    rows = (
        [("Folder", "Measure", "What it shows", "DAX")]
        + [(m.folder, m.name, m.description, m.expression) for m in model.measures()]
    )
    area = ws.Range(ws.Cells(5, 2), ws.Cells(4 + len(rows), 5))
    area.NumberFormat = "@"
    area.Value = rows
    area.VerticalAlignment, area.WrapText = -4160, True
    for letter, width in zip("BCDE", (20, 28, 52, 96), strict=True):
        ws.Columns(letter).ColumnWidth = width
    ws.Range(ws.Cells(6, 5), ws.Cells(4 + len(rows), 5)).Font.Name = "Consolas"
    ws.Range(ws.Cells(6, 5), ws.Cells(4 + len(rows), 5)).Font.Size = 9
    head = ws.Range("B5:E5")
    head.Font.Bold, head.Font.Color, head.Interior.Color = True, 0xFFFFFF, NAVY
    area.Borders(12).Color = area.Borders(9).Color = LINE
    ws.Range("B6").Select()
    book.Application.ActiveWindow.FreezePanes = True

    ws = _sheet(book, "Read me", "Read me", SYNTHETIC_NOTE)
    ws.Columns("B").ColumnWidth, ws.Columns("C").ColumnWidth = 30, 100
    lines = [
        (
            "What it is",
            (
                "An Excel data model with the same tables, relationships and measures as the Power BI project in this"
                " folder."
            ),
        ),
        ("Look inside", "Power Pivot tab, Manage. Or Data tab, Queries & Connections, for the Power Query scripts."),
        (
            "Use a measure in a cell",
            'Example: =CUBEVALUE("ThisWorkbookDataModel","[Measures].[Net Sales]","[Date].[Year].&[2025]")',
        ),
        (
            "Refresh the data",
            (
                "1. Data tab, Queries & Connections, open DataFolder and enter the folder with the CSV files.  2. Data"
                " tab, Refresh All."
            ),
        ),
        (
            "Import into Power BI Desktop",
            (
                "File, Import, Power Query, Power Pivot, Power View, then choose this workbook. Queries, relationships"
                " and measures are taken over."
            ),
        ),
        ("Real data", "Building permits (US Census Bureau), product names and sizes (public DuPont pages)."),
        (
            "Synthetic data",
            (
                "Sales, prices, discounts, costs, rebates, budget, partners and the forecast based on them. Built from"
                " a fixed seed for this case study."
            ),
        ),
    ]
    for i, (what, text) in enumerate(lines, start=5):
        _text(ws.Cells(i, 2), what, 10, True, NAVY)
        ws.Cells(i, 3).NumberFormat = "@"
        _text(ws.Cells(i, 3), text)
        ws.Range(ws.Cells(i, 2), ws.Cells(i, 3)).VerticalAlignment, ws.Cells(i, 3).WrapText = -4160, True
        ws.Rows(i).RowHeight = 32


FLIP = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))


def _checksum(data: bytes) -> bytes:
    """CRC-32 with the highest bit first. Excel ends every part of the data model file with it."""
    return int(f"{zlib.crc32(data.translate(FLIP)):032b}"[::-1], 2).to_bytes(4, "little")


def _neutral_model(data: bytes, user: str) -> bytes:
    """Excel logs the temporary folder of the current user inside the model. This replaces the user name with one of equal length."""
    text = "utf-16-le"
    head = data[72:4096].decode(text, "ignore")
    start, size = (int(re.search(f"<{k}>(\\d+)</{k}>", head)[1]) for k in ("m_cbOffsetHeader", "DataSize"))
    out, name, other = bytearray(data), user.encode(text), ("user" * len(user))[: len(user)].encode(text)
    for n, at in re.findall(
        r"<Size>(\d+)</Size><m_cbOffsetHeader>(\d+)</m_cbOffsetHeader>", data[start : start + size].decode(text)
    ):
        first, last = int(at), int(at) + int(n) - 4
        part = bytes(out[first:last])
        if name in part:
            if _checksum(part) != out[last : last + 4]:
                raise ValueError("Unknown checksum in the data model file")
            part = part.replace(name, other)
            out[first : last + 4] = part + _checksum(part)
    return bytes(out)


def neutral_copy(source: Path, target: Path) -> None:
    """Copies the workbook without the Windows user name and the local folder."""
    user = getpass.getuser()
    with zipfile.ZipFile(source) as a, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as b:
        for item in a.infolist():
            data = a.read(item)
            if item.filename == "xl/model/item.data":
                data = _neutral_model(data, user)
            elif item.filename.endswith(".xml"):
                code = "utf-16" if data.startswith(b"\xff\xfe") else "utf-8"
                text = re.sub(
                    r"<mc:AlternateContent[^>]*><mc:Choice Requires=\"x15\"><x15ac:absPath.*?</mc:AlternateContent>",
                    "",
                    data.decode(code),
                    flags=re.S,
                )
                data = text.replace(user, "WeatherIQ").encode(code)
            if any(user.lower().encode(e) in data.lower() for e in ("utf-8", "utf-16-le")):
                raise ValueError(f"The user name is still in {item.filename}")
            b.writestr(item, data)


def build() -> int:
    with Excel() as app:
        book = app.Workbooks.Add()
        normal = book.Styles("Normal").Font
        normal.Name, normal.Size = "Arial", 10
        book.Theme.ThemeColorScheme.Colors(5).RGB = SOFT_TEAL  # accent 1; Excel lightens it for the slicer buttons
        load(book)
        overview(book)
        documentation(book)
        for name in [s.Name for s in book.Worksheets if s.Name not in ("Overview", "Measures", "Read me")]:
            book.Worksheets(name).Delete()
        for name in ("Measures", "Read me", "Overview"):  # every sheet opens at the top
            book.Worksheets(name).Activate()
            app.ActiveWindow.ScrollRow = app.ActiveWindow.ScrollColumn = 1
            book.Worksheets(name).Range("A1").Select()
        book.BuiltinDocumentProperties("Title").Value = "WeatherIQ data model"
        patient(app.CalculateFullRebuild)  # cube formulas run in the background; wait before saving
        patient(app.CalculateUntilAsyncQueriesDone)
        shown = [
            patient(lambda c=c: book.Worksheets("Overview").Range(c).Value)
            for c in ("B6", "C6", "E6", "G6", "B7", "C7", "E7", "G7")
        ]
        if not all(isinstance(v, (float, Decimal)) for v in shown):  # an Excel error arrives as a whole number
            raise ValueError(f"A key figure has no value: {shown}")
        if narrow := [
            c.Address for c in book.Worksheets("Overview").Range("B5:G70").Cells if str(c.Text).startswith("#")
        ]:
            raise ValueError(f"A column is too narrow: {narrow}")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / TARGET.name
            patient(book.SaveAs, str(path), 51)
            close(book)
            neutral_copy(path, clean := Path(folder) / "clean.xlsx")
            shutil.copyfile(clean, TARGET)  # only a finished file replaces the old one
    say(f"saved {TARGET.name}, {TARGET.stat().st_size / 1e6:.1f} MB")
    return 0


# ---------------------------------------------------------------- checks against Python and SQL


def _scopes() -> list[tuple[str, metrics.Scope, list[str]]]:
    """Periods and filters to compare, each as a platform scope and as DAX filters."""
    cal = metrics.calendar()
    last, q = cal["last"], cal["quarter"]
    period = {p["id"]: p["scope"] for p in cal["periods"]}
    periods = [
        ("Last 12 months", period["last_12"], "'Date'[Period] = \"Last 12 months\""),
        ("Year to date", period["ytd"], f"'Date'[Year] = \"{last.year}\""),
        ("Last closed quarter", period["quarter"], f"'Date'[Quarter] = \"{q.end.year} Q{(q.end.month + 2) // 3}\""),
        ("Full year", period["last_year"], f"'Date'[Year] = \"{last.year - 1}\""),
        ("All years", period["all"], "'Date'[Has Sales] = TRUE ()"),
        ("One month", metrics.Scope(dt.date(2024, 3, 1), dt.date(2024, 3, 1)), "'Date'[Month] = DATE ( 2024, 3, 1 )"),
    ]
    filters = [
        {},
        {"family": "Residential Wraps"},
        {"region": "South"},
        {"channel": "Pro Dealer"},
        {"family": "Seam Tapes", "region": "West", "channel": "E-commerce"},
    ]
    column = {"family": "Family[Family]", "region": "Region[Region]", "channel": "Channel[Channel]"}
    out = []
    for name, s, dax in periods:
        for f in filters:
            scope = metrics.Scope(s.start, s.end, **f)
            out.append((" / ".join([name, *f.values()]), scope, [dax, *(f'{column[k]} = "{v}"' for k, v in f.items())]))
    return out


def _expected(s: metrics.Scope) -> dict[str, float | None]:
    k = metrics.kpis(s)
    t, before, m = k["totals"], k["prior_totals"], k["metrics"]
    r = metrics.ratio
    get = before.get
    return {
        "List Sales": t["gross_sales"],
        "Standard Discounts": t["trade_discount"] + t["volume_discount"] + t["promo_discount"],
        "Special Discounts": t["special_discount"],
        "Invoiced Sales": t["invoiced_sales"],
        "Rebates": t["rebate"],
        "Cash Discounts": t["cash_discount"],
        "Returns": t["returns"],
        "Net Sales": t["net_sales"],
        "Units": t["units"],
        "Area Sold": t["sqft"],
        "Average Net Price": t["asp"],
        "Net Price per Sq Ft": t["price_per_sqft"],
        "Price Realization": t["realization"],
        "Material Cost": t["material_cost"],
        "Plant Cost": t["conversion_cost"] + t["overhead_cost"],
        "Cost of Goods Sold": t["cogs"],
        "Gross Profit": t["gross_profit"],
        "Gross Margin": t["gross_margin"],
        "Freight": t["freight_cost"],
        "Commission": t["commission"],
        "Contribution": t["contribution"],
        "Contribution Margin": t["contribution_margin"],
        "Net Sales Last Year": get("net_sales"),
        "Net Sales vs Last Year": m["net_sales"]["yoy"],
        "Gross Profit Last Year": get("gross_profit"),
        "Gross Profit vs Last Year": m["gross_profit"]["yoy"],
        "Gross Margin Last Year": get("gross_margin"),
        "Gross Margin Change": None if m["gross_margin"]["change"] is None else m["gross_margin"]["change"] * 100,
        "Contribution Last Year": get("contribution"),
        "Contribution vs Last Year": m["contribution"]["yoy"],
        "Units Last Year": get("units"),
        "Units vs Last Year": m["units"]["yoy"],
        "Net Sales vs Prior Month": m["net_sales"]["mom"],
        "Budget Net Sales": m["net_sales"]["budget"],
        "Budget Gross Profit": m["gross_profit"]["budget"],
        "Net Sales vs Budget": m["net_sales"]["budget_variance"],
        "Gross Profit vs Budget": m["gross_profit"]["budget_variance"],
        "Special Discount Rate": r(t["special_discount"], t["gross_sales"]),
        "Unapproved Discounts": t["leakage"],
        "Unapproved Share": r(t["leakage"], t["special_discount"]),
        "Rebate Rate": r(t["rebate"], t["invoiced_sales"]),
    }


class Checker:
    def __init__(self, book):
        self.ado = book.Model.DataModelConnection.ModelConnection.ADOConnection
        self.done, self.wrong = 0, []

    def dax(self, text: str) -> list[dict]:
        found = self.ado.Execute(f"EVALUATE {text}")
        found = found[0] if isinstance(found, tuple) else found
        names = [f.Name.strip("[]") for f in found.Fields]
        values = [] if found.EOF else zip(*found.GetRows(), strict=True)
        return [dict(zip(names, (float(v) if isinstance(v, Decimal) else v for v in r), strict=True)) for r in values]

    def same(self, where: str, name: str, got, want, tolerance: float = 1e-6) -> None:
        """Equal to six digits or within the tolerance. DAX shows an empty result where SQL returns zero."""
        self.done += 1
        a, b = (None if v is None else float(v) for v in (got, want))
        fits = (
            a is b
            or (a is None and abs(b) < 1e-9)
            or (a is not None and b is not None and abs(a - b) <= max(1e-6 * abs(b), tolerance))
        )
        if not fits:
            self.wrong.append(f"{where}: {name} is {a}, expected {b}")


def _results(c: Checker) -> None:
    """Key figures, bridge and waterfall for 30 combinations of period and filter."""
    for where, s, filters in _scopes():
        want, apply = _expected(s), ", ".join(filters)
        row = c.dax("CALCULATETABLE ( ROW ( " + ", ".join(f'"{n}", [{n}]' for n in want) + f" ), {apply} )")[0]
        for n, v in want.items():
            c.same(where, n, row[n], v)
        for table, value, steps in (
            (
                "Bridge Step",
                "Bridge Value",
                [
                    ("Last year", metrics.bridge(s)["start"]),
                    *((x["label"], x["value"]) for x in metrics.bridge(s)["steps"]),
                ],
            ),
            (
                "Waterfall Step",
                "Waterfall Value",
                [
                    (x["label"], x["value"])
                    for x in metrics.waterfall(metrics.totals(s))
                    if x["kind"] == "step" or x["key"] == "gross_sales"
                ],
            ),
        ):
            got = {
                r[f"{table}[{table}" if f"{table}[{table}" in r else next(iter(r))]: r["v"]
                for r in c.dax(
                    f"CALCULATETABLE ( ADDCOLUMNS ( VALUES ( '{table}'[{table}] ), \"v\", [{value}] ), {apply} )"
                )
            }
            for label, v in steps if len(steps) > 1 else []:
                c.same(where, f"{value}, {label}", got[label], v)
        if metrics.bridge(s)["steps"]:
            c.same(
                where,
                "Bridge total",
                c.dax(f'CALCULATETABLE ( ROW ( "v", [Bridge Value] ), {apply} )')[0]["v"],
                want["Gross Profit"],
            )
        c.same(
            where,
            "Waterfall total",
            c.dax(f'CALCULATETABLE ( ROW ( "v", [Waterfall Value] ), {apply} )')[0]["v"],
            want["Contribution"],
        )


def _others(c: Checker) -> None:
    """Price what-if, price actions, rebates, market, forecast and trend measures."""
    recent = "'Date'[Period] = \"Last 12 months\""
    base, elastic = simulator.base(), {e["family"]: e for e in pricing.elasticities()}
    for change in (-0.05, 0.03, 0.1):
        want = simulator.simulate(base, elastic, {"price": change})
        got = c.dax(
            f'CALCULATETABLE ( ROW ( "u", [Simulated Units], "n", [Simulated Net Sales], "c", [Simulated Contribution],'
            f' "e", [Contribution Effect of Price] ), '
            f"{recent}, 'Price Change'[Price Change] = {change} )"
        )[0]
        for key, v in (
            ("u", want["total"]["units"]),
            ("n", want["total"]["net_sales"]),
            ("c", want["total"]["contribution"]),
            ("e", want["contribution_change"]),
        ):
            c.same(f"Price {change:+.0%}", key, got[key], v)
    sql = db.rows(
        """SELECT count(*) AS n, sum(contribution_effect) AS e FROM mart.price_actions WHERE decision IN ('Raise', 'Catch up')"""
    )[0]
    got = c.dax('ROW ( "n", [Products to Reprice], "e", [Yearly Price Effect] )')[0]
    c.same("Price actions", "products", got["n"], sql["n"])
    c.same("Price actions", "effect", got["e"], sql["e"], tolerance=1)
    for where, dax, condition in (
        ("Rebates, all", "ALL ( 'Rebate Statements' )", "TRUE"),
        ("Rebates 2026", "'Date'[Year] = \"2026\"", "quarter_start >= '2026-01-01'"),
        ("Rebates of distributors", 'Partner[Partner Type] = "Distributor"', "partner_type = 'D'"),
    ):
        sql = db.rows(
            f"""SELECT sum(eligible_sales) AS "Eligible Sales", sum(accrued) AS "Rebates Accrued", sum(earned) AS "Rebates Earned", sum(paid) AS "Rebates Paid",
                          sum(earned - paid) FILTER (WHERE status = 'Open') AS "Rebates Due", sum(greatest(paid - earned, 0)) FILTER (WHERE status = 'Paid') AS "Rebates Overpaid"
                          FROM core.rebates WHERE {condition}"""
        )[0]
        got = c.dax("CALCULATETABLE ( ROW ( " + ", ".join(f'"{n}", [{n}]' for n in sql) + f" ), {dax} )")[0]
        for n, v in sql.items():
            c.same(where, n, got[n], v)
    for r in db.rows(
        "SELECT state_name, permits_12m, permit_growth, distributors, penetration_index, headroom_usd FROM"
        " mart.market_scores ORDER BY rank LIMIT 12"
    ):
        got = c.dax(
            'CALCULATETABLE ( ROW ( "p", [Permits], "g", [Permit Growth], "d", [Distributors], "i",'
            f" [Penetration Index], \"h\", [Sales Potential] ), State[State] = \"{r['state_name']}\" )"
        )[0]
        for key, column in (("p", "permits_12m"), ("g", "permit_growth"), ("d", "distributors")):
            c.same(r["state_name"], column, got[key], r[column])
        c.same(r["state_name"], "penetration", got["i"], r["penetration_index"])
        c.same(r["state_name"], "headroom", got["h"], r["headroom_usd"], tolerance=1)
    for family in ("Total", "Residential Wraps", "Seam Tapes"):
        want = forecast_view.outlook(family)
        only = "" if family == "Total" else f', Family[Family] = "{family}"'
        got = c.dax(
            'CALCULATETABLE ( ROW ( "n", [Forecast Next 12 Months], "l", [Units Last 12 Months] ), ALL ( Region'
            f" ){only} )"
        )[0]
        c.same(
            f"Forecast {family}", "next 12 months", got["n"], want["next_12"], tolerance=6
        )  # the extract holds whole units
        c.same(f"Forecast {family}", "last 12 months", got["l"], want["last_12"])
        for m in want["months"][:3]:
            day = dt.date.fromisoformat(m["month"])
            got = c.dax(
                'CALCULATETABLE ( ROW ( "a", [Forecast Low 80%], "b", [Forecast High 80%] ), \'Date\'[Month] = DATE ('
                f" {day.year}, {day.month}, 1 ){only} )"
            )[0]
            c.same(f"Forecast {family} {m['month']}", "low", got["a"], m["lo80"], tolerance=0.5)
            c.same(f"Forecast {family} {m['month']}", "high", got["b"], m["hi80"], tolerance=0.5)
    cal = metrics.calendar()
    for end in (cal["last"], dt.date(2025, 6, 1), dt.date(2022, 12, 1)):
        got = c.dax(
            'CALCULATETABLE ( ROW ( "r", [Net Sales Rolling 12 Months], "y", [Net Sales Year to Date] ),'
            f" 'Date'[Month] = DATE ( {end.year}, {end.month}, 1 ) )"
        )[0]
        c.same(
            f"Rolling {end}",
            "12 months",
            got["r"],
            metrics.totals(metrics.Scope(metrics.add_months(end, -11), end))["net_sales"],
        )
        c.same(
            f"Year to date {end}",
            "sum",
            got["y"],
            metrics.totals(metrics.Scope(dt.date(end.year, 1, 1), end))["net_sales"],
        )


def check(source: str | Path = TARGET) -> int:
    with Excel() as app, tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / TARGET.name
        shutil.copyfile(source, path)
        c = Checker(app.Workbooks.Open(str(path), 0, True))
        say("workbook open")
        _results(c)
        say(f"{c.done} key figures compared")
        _others(c)
    print("\n".join(c.wrong[:40]))
    say(f"{c.done} values compared with Python and SQL, {len(c.wrong)} different")
    return bool(c.wrong)


if __name__ == "__main__":
    sys.exit({"build": build, "check": check}[sys.argv[1]](*sys.argv[2:]))
