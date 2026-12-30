"""Lets Excel recalculate every formula and compares the results with the values Python stored in the file.

    python tools/check_workbooks.py deliverables/*.xlsx [--pdf folder]

Needs Windows with Excel. The files are opened read-only in a separate Excel instance and are not changed.
Formulas with TODAY() are compared on the day the file was created.
"""

from __future__ import annotations

import datetime as dt
import sys
import warnings
from pathlib import Path

import openpyxl
import win32com.client

warnings.filterwarnings("ignore", module="openpyxl")  # it does not know data bars; only the cell values matter here
ERRORS = {
    -2146826281: "#DIV/0!",
    -2146826246: "#N/A",
    -2146826259: "#NAME?",
    -2146826288: "#NULL!",
    -2146826252: "#NUM!",
    -2146826265: "#REF!",
    -2146826273: "#VALUE!",
}


def plain(v: object) -> object:
    if isinstance(v, (dt.datetime, dt.date)):
        base = v if isinstance(v, dt.datetime) else dt.datetime(v.year, v.month, v.day)
        return (base - dt.datetime(1899, 12, 30)).total_seconds() / 86400
    if isinstance(v, dt.timedelta):
        return v.total_seconds() / 86400
    return "" if v is None else float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v


def same(a: object, b: object) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 1e-6 * max(abs(a), abs(b), 1)
    return a == b


def check(excel, path: Path, pdf: Path | None) -> int:
    formulas, stored = openpyxl.load_workbook(path), openpyxl.load_workbook(path, data_only=True)
    book = excel.Workbooks.Open(str(path.resolve()), UpdateLinks=0, ReadOnly=True)
    excel.CalculateFullRebuild()
    count, bad = 0, []
    for ws in formulas.worksheets:
        cells = [(c.row, c.column) for row in ws.iter_rows() for c in row if c.data_type == "f"]
        if not cells:
            continue
        sheet = book.Worksheets(ws.title)
        rows, columns = max(r for r, _ in cells), max(c for _, c in cells)
        block = sheet.Range(sheet.Cells(1, 1), sheet.Cells(rows, max(columns, 2))).Value2
        for r, c in cells:
            count += 1
            got, want = block[r - 1][c - 1], plain(stored[ws.title].cell(r, c).value)
            if isinstance(got, int) and got in ERRORS:
                bad.append(
                    f"{ws.title}!{openpyxl.utils.get_column_letter(c)}{r}: Excel shows {ERRORS[got]}, Python {want!r}"
                )
            elif not same(plain(got), want):
                bad.append(f"{ws.title}!{openpyxl.utils.get_column_letter(c)}{r}: Excel {got!r}, Python {want!r}")
    if pdf:
        pdf.mkdir(parents=True, exist_ok=True)
        book.ExportAsFixedFormat(0, str((pdf / f"{path.stem}.pdf").resolve()))
    book._FlagAsMethod("Close")  # pywin32 sometimes takes it for a property
    book.Close(False)
    print(f"{path.name}: {count:,} formulas, {len(bad)} different" + "".join(f"\n   {b}" for b in bad[:25]), flush=True)
    return len(bad)


def main(args: list[str]) -> int:
    pdf = Path(args[args.index("--pdf") + 1]) if "--pdf" in args else None
    files = [Path(a) for a in args if a.endswith(".xlsx")]
    excel = win32com.client.DispatchEx("Excel.Application")
    try:
        excel.Visible, excel.DisplayAlerts, excel.AskToUpdateLinks = False, False, False
        excel.AutomationSecurity = 3  # no macros
        return 1 if sum(check(excel, f, pdf) for f in files) else 0
    finally:
        excel.Quit()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
