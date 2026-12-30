"""One look for all workbooks.

Every formula is written together with the value Python calculated. The files therefore show numbers in any
viewer, and `tools/check_workbooks.py` can let Excel recalculate them and compare both results cell by cell.
"""

from __future__ import annotations

import datetime as dt
import io
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from ..config import SYNTHETIC_NOTE
from .style import (
    BAD,
    BAD_SOFT,
    FONT,
    GOOD,
    GOOD_SOFT,
    GRID,
    INK,
    INK2,
    LINE,
    MUTED,
    NAVY,
    SERIES,
    SOFT,
    WARN,
    WARN_SOFT,
    WHITE,
)

NUMBERS = {
    "text": {},
    "wrap": {"text_wrap": True, "valign": "top"},
    "center": {"align": "center"},
    "usd": {"num_format": '$#,##0;($#,##0);"-"'},
    "usd2": {"num_format": '$#,##0.00;($#,##0.00);"-"'},
    "usd3": {"num_format": '$#,##0.000;($#,##0.000);"-"'},
    "num": {"num_format": '#,##0;(#,##0);"-"'},
    "num1": {"num_format": '#,##0.0;(#,##0.0);"-"'},
    "num2": {"num_format": "#,##0.00;-#,##0.00;0.00"},
    "pct": {"num_format": '0.0%;(0.0%);"-"'},
    "pct2": {"num_format": '0.00%;(0.00%);"-"'},
    "change": {"num_format": "+0.0%;-0.0%;0.0%"},
    "pts": {"num_format": '+0.0" pts";-0.0" pts";0.0" pts"'},
    "x": {"num_format": '0.00"x"'},
    "year": {"num_format": "0", "align": "right"},
    "years": {"num_format": '0.0" years"'},
    "month": {"num_format": "mmm yyyy", "align": "left"},
    "date": {"num_format": "mmm d, yyyy", "align": "left"},
}
INPUT_BLUE, LINK_GREEN, INPUT_FILL = "#0000FF", "#008000", "#FFFF99"


@dataclass
class Col:
    """Table column. `formula` gets the Excel row number and returns a formula; the row's own value is stored as its result."""

    key: str
    label: str
    kind: str = "text"
    width: float = 12
    formula: Callable[[int], str] | None = None
    total: str | Callable[[int, int], str] | None = None
    total_value: object = None
    style: dict = field(default_factory=dict)


def day(v: str | dt.date | None) -> dt.date | None:
    return dt.date.fromisoformat(v[:10]) if isinstance(v, str) else v


class Book:
    def __init__(self, title: str, subject: str = "") -> None:
        self.out = io.BytesIO()
        self.wb = xlsxwriter.Workbook(self.out, {"in_memory": True})
        self.wb.set_properties({"title": title, "subject": subject, "author": "WeatherIQ", "comments": SYNTHETIC_NOTE})
        self.wb.set_calc_mode("auto")
        self.title = title
        self._formats: dict[tuple, object] = {}

    def f(self, kind: str = "text", **more):
        """Cell format, created once."""
        props = {"font_name": FONT, "font_size": 10, "font_color": INK, "valign": "vcenter"} | NUMBERS[kind] | more
        key = tuple(sorted(props.items()))
        if key not in self._formats:
            self._formats[key] = self.wb.add_format(props)
        return self._formats[key]

    def head(self, right: bool = False, **more):
        return self.f(
            **{
                "bold": True,
                "font_color": WHITE,
                "bg_color": NAVY,
                "text_wrap": True,
                "align": "right" if right else "left",
            }
            | more
        )

    def sheet(
        self,
        name: str,
        title: str,
        sub: str = "",
        widths: list[float] | None = None,
        tab: str | None = None,
        landscape: bool = True,
        zoom: int = 100,
    ):
        ws = self.wb.add_worksheet(name)
        ws.hide_gridlines(2)
        ws.set_zoom(zoom)
        for i, w in enumerate(widths or []):
            ws.set_column(i, i, w, self.f())
        ws.set_row(0, 26)
        ws.write_string(0, 0, title, self.f(bold=True, font_size=16, font_color=NAVY))
        ws.write_string(1, 0, sub, self.f(font_color=INK2))
        if tab:
            ws.set_tab_color(tab)
        if landscape:
            ws.set_landscape()
        ws.set_paper(1)
        ws.fit_to_pages(1, 0)
        ws.set_margins(0.5, 0.5, 0.6, 0.6)
        ws.set_footer(f"&L&8{SYNTHETIC_NOTE}&R&8&A, page &P of &N")
        return ws

    def put(self, ws, row: int, col: int, value: object, fmt=None, formula: str | None = None) -> None:
        """Write a value, or a formula with its expected result."""
        fmt = fmt or self.f()
        if formula:
            if isinstance(value, dt.date):
                value = (value - dt.date(1899, 12, 30)).days  # Excel stores dates as day numbers
            ws.write_formula(row, col, formula, fmt, "" if value is None else value)
        elif value is None:
            ws.write_blank(row, col, None, fmt)
        elif isinstance(value, bool):
            ws.write_boolean(row, col, value, fmt)
        elif isinstance(value, (dt.date, dt.datetime)):
            ws.write_datetime(row, col, value, fmt)
        elif isinstance(value, (int, float)) or hasattr(value, "item"):
            ws.write_number(row, col, float(value), fmt)
        else:
            ws.write_string(row, col, str(value), fmt)

    def table(
        self,
        ws,
        top: int,
        left: int,
        cols: list[Col],
        rows: list[dict],
        *,
        total: str | None = None,
        filters: bool = False,
        height: float | None = None,
        set_widths: bool = True,
    ) -> tuple[int, int]:
        """Header, rows and an optional total. Returns the first and last data row (0-based)."""
        words = ("text", "wrap", "month", "date")
        lines = max(math.ceil(len(c.label) * 1.2 / c.width) for c in cols)
        ws.set_row(top, 5 + 13 * lines)
        for j, c in enumerate(cols):
            if j and c.kind in words and cols[j - 1].kind not in words:
                c.style = {"indent": 1} | c.style  # keeps text away from the number on its left
            if set_widths:
                ws.set_column(left + j, left + j, c.width, self.f())
            ws.write_string(
                top,
                left + j,
                c.label,
                self.head(
                    c.kind not in (*words, "center"),
                    **({"align": "center"} if c.kind == "center" else {"indent": 1} if c.style.get("indent") else {}),
                ),
            )
        first = top + 1
        if len(rows) > 35:
            ws.repeat_rows(top)  # header on every printed page
        for i, r in enumerate(rows):
            if height:
                ws.set_row(first + i, height)
            for j, c in enumerate(cols):
                v = r.get(c.key)
                if c.kind in ("month", "date"):
                    v = day(v)
                fmt = self.f(c.kind, bottom=1, bottom_color=LINE, **c.style)
                self.put(ws, first + i, left + j, v, fmt, c.formula(first + i + 1) if c.formula else None)
        last = first + len(rows) - 1
        if total is not None:
            for j, c in enumerate(cols):
                fmt = self.f(c.kind, bold=True, top=1, top_color=NAVY, bg_color=SOFT)
                name = xl_col_to_name(left + j)
                if j == 0:
                    ws.write_string(last + 1, left, total, fmt)
                elif c.total == "sum":
                    ws.write_formula(
                        last + 1,
                        left + j,
                        f"=SUM({name}{first + 1}:{name}{last + 1})",
                        fmt,
                        c.total_value if c.total_value is not None else sum(r.get(c.key) or 0 for r in rows),
                    )
                elif callable(c.total):
                    ws.write_formula(
                        last + 1,
                        left + j,
                        c.total(first + 1, last + 1),
                        fmt,
                        c.total_value if c.total_value is not None else "",
                    )
                else:
                    ws.write_blank(last + 1, left + j, None, fmt)
        if filters and rows:
            ws.autofilter(top, left, last, left + len(cols) - 1)
        return first, last

    def input(self, kind: str = "text", **more):
        """Format of a cell the user may change: blue on yellow."""
        return self.f(
            kind, **{"font_color": INPUT_BLUE, "bg_color": INPUT_FILL, "border": 1, "border_color": MUTED} | more
        )

    def legend(self, ws, row: int, col: int, inputs: str = "Cell you can change") -> None:
        for i, (text, fmt) in enumerate((
            (inputs, self.input()),
            ("Fixed input", self.f(font_color=INPUT_BLUE)),
            ("Formula", self.f()),
            ("Link to another sheet", self.f(font_color=LINK_GREEN)),
        )):
            ws.write_string(row, col + i, text, fmt)

    def note(self, ws, row: int, col: int, text: str, **more) -> None:
        ws.write_string(row, col, text, self.f(font_color=INK2, **more))

    def section(self, ws, row: int, col: int, text: str) -> None:
        ws.write_string(row, col, text, self.f(bold=True, font_size=12, font_color=NAVY))

    # conditional formats --------------------------------------------------------------------------
    def good_bad(self, ws, rng: str, good_up: bool = True) -> None:
        """Green and red text for a change; the sign stays visible, so color is not the only cue."""
        up, down = (GOOD, BAD) if good_up else (BAD, GOOD)
        ws.conditional_format(
            rng, {"type": "cell", "criteria": ">", "value": 0.0005, "format": self.wb.add_format({"font_color": up})}
        )
        ws.conditional_format(
            rng, {"type": "cell", "criteria": "<", "value": -0.0005, "format": self.wb.add_format({"font_color": down})}
        )

    def bars(self, ws, rng: str, color: str = "#9AD5D1") -> None:
        ws.conditional_format(
            rng,
            {
                "type": "data_bar",
                "bar_color": color,
                "bar_solid": True,
                "bar_negative_color": "#E9A9B0",
                "bar_axis_color": MUTED,
                "min_type": "num",
                "min_value": 0,
            },
        )

    def status(self, ws, rng: str, cell: str, good: list[str], warn: list[str], bad: list[str]) -> None:
        for words, ink, fill in ((good, GOOD, GOOD_SOFT), (warn, WARN, WARN_SOFT), (bad, BAD, BAD_SOFT)):
            for w in words:
                ws.conditional_format(
                    rng,
                    {
                        "type": "formula",
                        "criteria": f'={cell}="{w}"',
                        "format": self.wb.add_format({"font_color": ink, "bg_color": fill}),
                    },
                )

    # charts ---------------------------------------------------------------------------------------
    def chart(
        self,
        kind: str,
        title: str,
        *,
        subtype: str | None = None,
        fmt: str = "$#,##0",
        legend: bool = True,
        size: tuple[int, int] = (720, 300),
        low: float | None = None,
        high: float | None = None,
        cat_format: str | None = None,
        reverse: bool = False,
        value_axis: bool = True,
        x_title: str | None = None,
        y_title: str | None = None,
    ):
        c = self.wb.add_chart({"type": kind, **({"subtype": subtype} if subtype else {})})
        small = {"name": FONT, "size": 9, "color": INK2, "bold": False}
        c.set_title({
            "name": title,
            "name_font": {"name": FONT, "size": 11, "bold": True, "color": INK},
            "overlay": False,
            "layout": {"x": 0.012, "y": 0.03},
        })
        c.set_legend({"position": "top", "font": small} if legend else {"none": True})
        values = {
            "num_font": small,
            "num_format": fmt,
            "line": {"none": True},
            "visible": value_axis,
            "major_gridlines": {"visible": value_axis, "line": {"color": GRID, "width": 0.75}},
        }
        values |= {k: v for k, v in (("min", low), ("max", high)) if v is not None}
        cats = {
            "num_font": small,
            "line": {"color": MUTED, "width": 0.75},
            "major_tick_mark": "none",
            "label_position": "low",
        }
        cats |= {k: v for k, v in (("num_format", cat_format), ("reverse", reverse)) if v}
        for axis, text in ((cats, x_title), (values, y_title)):
            if text:
                axis |= {"name": text, "name_font": small}
        c.set_x_axis(values if kind == "bar" else cats)
        c.set_y_axis(cats if kind == "bar" else values)
        c.set_chartarea({"border": {"none": True}, "fill": {"color": WHITE}})
        c.set_plotarea({"fill": {"none": True}})
        c.set_size({"width": size[0], "height": size[1]})
        return c

    @staticmethod
    def series(
        c,
        sheet: str,
        name: str | list,
        rows: tuple[int, int],
        cats: int,
        values: int,
        color: str | None = SERIES[0],
        *,
        line: bool = False,
        dash: bool = False,
        width: float = 2.25,
        gap: int = 60,
        overlap: int | None = None,
        labels: dict | None = None,
        points: list | None = None,
    ) -> None:
        """Rows are (first, last), `cats` and `values` are column numbers. `color=None` hides the series."""
        Book.ranges(
            c,
            name,
            [sheet, rows[0], cats, rows[1], cats],
            [sheet, rows[0], values, rows[1], values],
            color,
            line=line,
            dash=dash,
            width=width,
            gap=gap,
            overlap=overlap,
            labels=labels,
            points=points,
        )

    @staticmethod
    def ranges(
        c,
        name: str | list,
        categories: list,
        values: list,
        color: str | None = SERIES[0],
        *,
        line: bool = False,
        dash: bool = False,
        width: float = 2.25,
        gap: int = 60,
        overlap: int | None = None,
        labels: dict | None = None,
        points: list | None = None,
    ) -> None:
        """The same with free ranges [sheet, first row, first column, last row, last column], for tables that run across."""
        s = {"name": name, "categories": categories, "values": values}
        if line:
            s |= {
                "line": (
                    {"none": True}
                    if color is None
                    else {"color": color, "width": width, **({"dash_type": "dash"} if dash else {})}
                )
            }
        else:
            s |= {"fill": {"color": color} if color else {"none": True}, "border": {"none": True}, "gap": gap}
        if overlap is not None:
            s["overlap"] = overlap
        if labels:
            s["data_labels"] = {"value": True, "font": {"name": FONT, "size": 9, "color": INK}} | labels
        if points:
            s["points"] = points
        c.add_series(s)

    def waterfall(
        self,
        ws,
        sheet: str,
        title: str,
        top: int,
        left: int,
        items: list[dict],
        at: str,
        *,
        size: tuple[int, int] = (860, 340),
        low: float = 0,
    ) -> tuple[int, int]:
        """Table with live formulas and the waterfall chart that uses it.

        Items: {label, kind: total|step, value, formula?}. A total without a formula is typed in; steps add up to the next total.
        Columns: step, amount, running total and four helper columns for the chart.
        """
        cols = ["Step", "Amount", "Running total", "Base", "Total", "Increase", "Decrease", "Top", "Label"]
        for j, name in enumerate(cols):
            ws.write_string(
                top, left + j, name, self.head(j > 0) if j < 3 else self.f(font_color=INK2, italic=True, align="right")
            )
        n = [xl_col_to_name(left + j) for j in range(len(cols))]
        run = 0.0
        for i, it in enumerate(items):
            r, x = top + 1 + i, top + 2 + i
            total = it["kind"] == "total"
            start, run = run, (it["value"] if total else run + it["value"])
            lo, hi = (0.0, run) if total else (min(start, run), max(start, run))
            line = {"bottom": 1, "bottom_color": LINE, **({"bold": True} if total else {})}
            self.put(ws, r, left, it["label"], self.f(**line))
            self.put(
                ws,
                r,
                left + 1,
                it["value"],
                self.f(
                    "usd",
                    **line,
                    **({} if it.get("formula") else {"font_color": INPUT_BLUE} if it.get("typed") else {}),
                ),
                it.get("formula"),
            )
            self.put(
                ws, r, left + 2, run, self.f("usd", **line), f"={n[1]}{x}" if total else f"={n[2]}{x - 1}+{n[1]}{x}"
            )
            grey = self.f("usd", font_color=INK2)
            self.put(
                ws,
                r,
                left + 3,
                0.0 if total else max(lo, low),
                grey,
                "=0" if total else f"=MAX(MIN({n[2]}{x - 1},{n[2]}{x}),{low:g})",
            )
            self.put(ws, r, left + 4, run if total else 0.0, grey, f"={n[1]}{x}" if total else "=0")
            self.put(
                ws,
                r,
                left + 5,
                it["value"] if not total and it["value"] > 0 else 0.0,
                grey,
                "=0" if total else f"=MAX({n[1]}{x},0)",
            )
            self.put(
                ws,
                r,
                left + 6,
                -it["value"] if not total and it["value"] < 0 else 0.0,
                grey,
                "=0" if total else f"=MAX(-{n[1]}{x},0)",
            )
            self.put(ws, r, left + 7, hi, grey, f"={n[2]}{x}" if total else f"=MAX({n[2]}{x - 1},{n[2]}{x})")
            big = max(abs(q["value"]) for q in items) >= 1e6
            text = (
                f"{it['value'] / 1e6:{'' if total else '+'}.2f}"
                if big
                else f"{it['value'] / 1e3:{'' if total else '+'}.0f}"
            )
            self.put(
                ws,
                r,
                left + 8,
                text,
                self.f(font_color=INK2, align="right"),
                f'=TEXT({n[1]}{x}/{1000000 if big else 1000},"{"" if total else "+"}0{".00" if big else ""};-0{".00" if big else ""}")',
            )
        rows = (top + 1, top + len(items))
        unit = "$ million" if big else "$ thousand"
        c = self.chart(
            "column", f"{title} ({unit})", subtype="stacked", fmt="#,##0,," if big else "#,##0,", size=size, low=low
        )
        self.series(c, sheet, "Base", rows, left, left + 3, None, gap=45)
        for name, k, color in (("Total", 4, SERIES[1]), ("Increase", 5, SERIES[0]), ("Decrease", 6, SERIES[4])):
            self.series(c, sheet, name, rows, left, left + k, color, gap=45)
        tops = self.wb.add_chart({"type": "line"})
        quoted = f"'{sheet}'"
        self.series(
            tops,
            sheet,
            "Labels",
            rows,
            left,
            left + 7,
            None,
            line=True,
            labels={
                "position": "above",
                "custom": [{"value": f"={quoted}!${n[8]}${r + 1}"} for r in range(rows[0], rows[1] + 1)],
            },
        )
        c.combine(tops)
        c.set_legend({"position": "top", "font": {"name": FONT, "size": 9, "color": INK2}, "delete_series": [0, 4]})
        ws.insert_chart(at, c, {"object_position": 2, "description": title})
        return rows

    def save(self) -> bytes:
        self.wb.close()
        return self.out.getvalue()
