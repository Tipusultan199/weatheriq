"""Vector charts for the PDF reports. Each function returns a reportlab Drawing.

The rules are those of the web application: one axis, thin marks, text in ink colors, a legend for two or more series.
"""

from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache
from pathlib import Path

from reportlab.graphics.shapes import Circle, Drawing, Group, Line, Polygon, PolyLine, Rect, String
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth

from . import style as st

REGULAR, BOLD = "Helvetica", "Helvetica-Bold"
SEQUENTIAL = ["#E2F3F1", "#B5DEDA", "#7CC4BF", "#3BA6A0", "#00827D", "#005A57"]


def _c(color: str) -> HexColor:
    return HexColor(color)


def _text(
    d: Drawing,
    x: float,
    y: float,
    text: str,
    size: float = 8,
    color: str = st.INK2,
    anchor: str = "start",
    bold: bool = False,
) -> None:
    d.add(String(x, y, text, fontName=BOLD if bold else REGULAR, fontSize=size, fillColor=_c(color), textAnchor=anchor))


def width(text: str, size: float = 8, bold: bool = False) -> float:
    return stringWidth(text, BOLD if bold else REGULAR, size)


def wrap(text: str, room: float, size: float = 8, bold: bool = False) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and width(f"{lines[-1]} {word}", size, bold) <= room:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def _legend(d: Drawing, x: float, y: float, items: list[tuple[str, str, str]]) -> None:
    """Items are (name, color, look) with look box, line or dash."""
    for name, color, look in items:
        if look == "box":
            d.add(Rect(x, y - 0.5, 7, 7, fillColor=_c(color), strokeColor=None))
        else:
            d.add(
                Line(
                    x,
                    y + 3,
                    x + 12,
                    y + 3,
                    strokeColor=_c(color),
                    strokeWidth=1.8,
                    strokeDashArray=[2.5, 2] if look == "dash" else None,
                )
            )
        gap = 10 if look == "box" else 15
        _text(d, x + gap, y, name)
        x += gap + width(name) + 14


def _frame(d: Drawing, x0: float, y0: float, w: float, h: float, low: float, high: float, step: float, fmt) -> callable:
    """Horizontal grid with labels on the left. Returns the scale."""
    at = lambda v: y0 + (v - low) / (high - low) * h
    v = low
    while v <= high + step * 0.01:
        d.add(
            Line(
                x0,
                at(v),
                x0 + w,
                at(v),
                strokeColor=_c(st.MUTED if abs(v - max(low, 0)) < step * 0.01 else st.GRID),
                strokeWidth=0.6,
            )
        )
        _text(d, x0 - 5, at(v) - 2.8, fmt(v), anchor="end")
        v += step
    return at


def columns(
    w: float,
    h: float,
    cats: list[str],
    series: list[tuple[str, list[float | None], str]],
    fmt,
    *,
    every: int = 1,
    labels: bool = False,
    value_text=None,
) -> Drawing:
    d = Drawing(w, h)
    values = [v for _, vs, _ in series for v in vs if v is not None]
    low, high, step = st.axis_range(values)
    left = max(width(fmt(v)) for v in (low, high, low + step)) + 8
    top = 16 if len(series) > 1 else 6
    at = _frame(d, left, 16, w - left, h - 16 - top, low, high, step, fmt)
    slot = (w - left) / len(cats)
    group = slot * (0.72 if len(series) > 1 else 0.58)
    bar = group / len(series)
    for k, (_, vs, color) in enumerate(series):
        for i, v in enumerate(vs):
            if v is None:
                continue
            x = left + slot * i + (slot - group) / 2 + bar * k
            y0, y1 = sorted((at(max(low, 0)), at(v)))
            d.add(
                Rect(
                    x, y0, bar - (1 if len(series) > 1 else 0), max(y1 - y0, 0.4), fillColor=_c(color), strokeColor=None
                )
            )
            if labels and len(series) == 1:
                _text(d, x + bar / 2, y1 + 3 if v >= 0 else y0 - 9, (value_text or fmt)(v), 7.5, st.INK, "middle")
    for i, c in enumerate(cats):
        if i % every == 0:
            _text(d, left + slot * (i + 0.5), 4, c, 7.5, anchor="middle")
    if len(series) > 1:
        _legend(d, left, h - 8, [(n, c, "box") for n, _, c in series])
    return d


def lines(
    w: float,
    h: float,
    cats: list[str],
    series: list[tuple[str, list[float | None], str]],
    fmt,
    *,
    every: int = 1,
    band: tuple[str, list[float | None], list[float | None], str] | None = None,
    zero: bool = False,
    marks: list[tuple[int, str]] | None = None,
    ends: bool = False,
) -> Drawing:
    """`band` is (name, low, high, color). `ends` writes the name at the last point instead of a legend."""
    d = Drawing(w, h)
    values = [v for _, vs, _ in series for v in vs if v is not None] + (
        [v for side in band[1:3] for v in side if v is not None] if band else []
    )
    low, high, step = st.axis_range(values, zero=zero)
    left = max(width(fmt(v)) for v in (low, high, low + step)) + 8
    right = max(width(n) for n, _, _ in series) + 8 if ends else 6
    legend = not ends and (len(series) > 1 or band)
    at = _frame(d, left, 16, w - left - right, h - 16 - (16 if legend else 6), low, high, step, fmt)
    px = lambda i: left + (w - left - right) * i / max(1, len(cats) - 1)
    if band:
        idx = [i for i, v in enumerate(band[1]) if v is not None]
        points = (
            [p for i in idx for p in (px(i), at(band[1][i]))]
            + [p for i in reversed(idx) for p in (px(i), at(band[2][i]))]
        )
        d.add(Polygon(points, fillColor=_c(band[3]), strokeColor=None))
    for i, text in marks or []:
        d.add(
            Line(
                px(i),
                16,
                px(i),
                h - (16 if legend else 6),
                strokeColor=_c(st.MUTED),
                strokeWidth=0.6,
                strokeDashArray=[2, 2],
            )
        )
        _text(d, px(i) + 3, h - (25 if legend else 14), text, 7.5)
    names = []
    for name, vs, color in series:
        points = [p for i, v in enumerate(vs) if v is not None for p in (px(i), at(v))]
        d.add(PolyLine(points, strokeColor=_c(color), strokeWidth=1.7, strokeLineJoin=1, strokeLineCap=1))
        names.append((points[-1], points[-2], name))
    if ends:
        above = float("inf")
        for y, x, name in sorted(names, reverse=True):  # from the top down, each at least one line below the last
            above = min(y - 2.8, above - 9.5)
            _text(d, x + 5, above, name, 8, st.INK)
    for i, c in enumerate(cats):
        if i % every == 0:
            half = width(c, 7.5) / 2
            _text(d, px(i), 4, c, 7.5, anchor="start" if px(i) < half else "end" if px(i) > w - half else "middle")
    if legend:
        _legend(
            d, left, h - 8, [*((n, c, "line") for n, _, c in series), *([(band[0], band[3], "box")] if band else [])]
        )
    return d


def bars(
    w: float, rows: list[dict], *, row: float = 17, size: float = 8, names: float | None = None, value_room: float = 0
) -> Drawing:
    """Rows: {label, value, text, color, note}. Negative values go to the left of zero."""
    h = row * len(rows) + 4
    d = Drawing(w, h)
    left = min(names or max(width(r["label"], size) for r in rows) + 8, w * 0.5)
    most, least = max(0, *(r["value"] for r in rows)), min(0, *(r["value"] for r in rows))
    room = max(width(r["text"], size) for r in rows) + 6 + value_room
    x0, x1 = left + (room if least < 0 else 0), w - (room if most > 0 else 4)
    at = lambda v: x0 + (v - least) / ((most - least) or 1) * (x1 - x0)
    for i, r in enumerate(rows):
        y = h - 2 - row * (i + 1)
        a, b = sorted((at(0), at(r["value"])))
        d.add(
            Rect(a, y + row * 0.2, max(b - a, 0.5), row * 0.6, fillColor=_c(r.get("color", st.TEAL)), strokeColor=None)
        )
        lines_ = wrap(r["label"], left - 6, size)
        for k, line in enumerate(lines_[:2]):
            _text(
                d,
                left - 6,
                y + row / 2 - size * 0.35 + (size * 0.55 * (1 if k == 0 else -1) if len(lines_) > 1 else 0),
                line,
                size,
                anchor="end",
            )
        _text(
            d,
            b + 4 if r["value"] >= 0 else a - 4,
            y + row / 2 - size * 0.35,
            r["text"],
            size,
            st.INK,
            "start" if r["value"] >= 0 else "end",
        )
    d.add(Line(at(0), 2, at(0), h - 2, strokeColor=_c(st.MUTED), strokeWidth=0.6))
    return d


def waterfall(w: float, h: float, steps: list[dict], text, *, low: float = 0, fmt=None) -> Drawing:
    """Steps: {label, kind: total|step, value}. `text(value, kind)` writes the label above a bar."""
    d = Drawing(w, h)
    spans, run = [], 0.0
    for x in steps:
        start, run = (low, x["value"]) if x["kind"] == "total" else (run, run + x["value"])
        spans.append((min(start, run), max(start, run)))
    peak = max(b for _, b in spans)
    _, high, step = st.axis_range([low, peak + (peak - low) * 0.08], 5, zero=False)
    fmt = fmt or st.short
    left = max(width(fmt(v)) for v in (low, high)) + 8
    at = _frame(d, left, 28, w - left, h - 28 - 14, low, high, step, fmt)
    slot = (w - left) / len(steps)
    for i, (x, (a, b)) in enumerate(zip(steps, spans)):
        color = st.BLUE if x["kind"] == "total" else st.TEAL if x["value"] >= 0 else st.RED
        px = left + slot * i + slot * 0.16
        d.add(Rect(px, at(a), slot * 0.68, max(at(b) - at(a), 0.6), fillColor=_c(color), strokeColor=None))
        _text(d, px + slot * 0.34, at(b) + 3, text(x["value"], x["kind"]), 7.5, st.INK, "middle")
        if i + 1 < len(steps):
            level = at(b if x["kind"] == "total" or x["value"] >= 0 else a)
            d.add(Line(px + slot * 0.68, level, px + slot, level, strokeColor=_c(st.MUTED), strokeWidth=0.5))
        for k, line in enumerate(wrap(x["label"], slot - 3, 7)[:3]):
            _text(d, left + slot * (i + 0.5), 18 - 8 * k, line, 7, anchor="middle")
    kinds = [
        ("Total", st.BLUE, any(x["kind"] == "total" for x in steps)),
        ("Increase", st.TEAL, any(x["kind"] == "step" and x["value"] > 0 for x in steps)),
        ("Decrease", st.RED, any(x["kind"] == "step" and x["value"] < 0 for x in steps)),
    ]
    _legend(d, left, h - 8, [(n, c, "box") for n, c, on in kinds if on])
    return d


def cascade(w: float, steps: list[dict], text, *, row: float = 14) -> Drawing:
    """The waterfall turned on its side, for many steps with long names."""
    h = row * len(steps) + 4
    d = Drawing(w, h)
    left = max(width(x["label"], 8, x["kind"] == "total") for x in steps) + 8
    room = max(width(text(x["value"], x["kind"]), 8) for x in steps) + 6
    peak = max(x["value"] for x in steps if x["kind"] == "total")
    at = lambda v: left + v / peak * (w - left - room)
    run = 0.0
    for i, x in enumerate(steps):
        total = x["kind"] == "total"
        start, run = (0, x["value"]) if total else (run, run + x["value"])
        a, b = sorted((start, run))
        y = h - 2 - row * (i + 1)
        d.add(
            Rect(
                at(a),
                y + row * 0.2,
                max(at(b) - at(a), 0.6),
                row * 0.6,
                fillColor=_c(st.BLUE if total else st.TEAL if x["value"] >= 0 else st.RED),
                strokeColor=None,
            )
        )
        _text(d, left - 6, y + row * 0.3, x["label"], 8, st.INK if total else st.INK2, "end", total)
        _text(d, at(b) + 4, y + row * 0.3, text(x["value"], x["kind"]), 8, st.INK, bold=total)
    d.add(Line(left, 2, left, h - 2, strokeColor=_c(st.MUTED), strokeWidth=0.6))
    return d


def tornado(w: float, rows: list[dict], base: float, text, *, row: float = 21) -> Drawing:
    """Rows: {label, low, high, low_text, high_text}: the result with the cautious and the good value of one input."""
    h = row * len(rows) + 30
    d = Drawing(w, h)
    left = max(width(r["label"], 8) for r in rows) + 10
    ends = [v for r in rows for v in (r["low"], r["high"])]
    lo, hi = min(*ends, base), max(*ends, base)
    room = 36
    at = lambda v: left + room + (v - lo) / (hi - lo) * (w - left - 2 * room)
    if lo < 0 < hi:
        d.add(Line(at(0), 12, at(0), h - 14, strokeColor=_c(st.INK3), strokeWidth=0.6, strokeDashArray=[2, 2]))
        _text(d, at(0), 3, "0", 7.5, anchor="middle")
    for i, r in enumerate(rows):
        y = h - 14 - row * (i + 1)
        for v, color, note in ((r["low"], st.RED, r["low_text"]), (r["high"], st.TEAL, r["high_text"])):
            a, b = sorted((at(base), at(v)))
            d.add(Rect(a, y + 5, max(b - a, 0.5), row - 9, fillColor=_c(color), strokeColor=None))
            side = "end" if v < base else "start"
            room_ = max(width(text(v), 7.5, True), width(note, 6.5)) + 2
            d.add(
                Rect(
                    a - 4 - room_ if v < base else b + 3,
                    y + 1,
                    room_ + 1,
                    row - 3,
                    fillColor=_c(st.WHITE),
                    strokeColor=None,
                )
            )
            _text(d, (a - 4) if v < base else (b + 4), y + row / 2 - 1.5, text(v), 7.5, st.INK, side, True)
            _text(d, (a - 4) if v < base else (b + 4), y + row / 2 - 9, note, 6.5, st.INK2, side)
        _text(d, left - 6, y + row / 2 - 3, r["label"], 8, st.INK, "end")
    d.add(Line(at(base), 12, at(base), h - 12, strokeColor=_c(st.INK), strokeWidth=0.8))
    _text(d, at(base), h - 8, f"Base case {text(base)}", 8, st.INK, "middle", True)
    return d


def roadmap(w: float, tasks: list[dict], *, row: float = 13, today: dt.date | None = None) -> Drawing:
    """Tasks: {name, group, start, end, milestone}. One row per task, colored by group."""
    h = row * len(tasks) + 34
    d = Drawing(w, h)
    left = max(width(t["name"], 7.5) for t in tasks) + 10
    first = min(t["start"] for t in tasks).replace(day=1)
    last = max(t["end"] for t in tasks)
    days = (last - first).days + 12
    at = lambda x: left + (x - first).days / days * (w - left)
    groups = list(dict.fromkeys(t["group"] for t in tasks))
    palette = {g: st.SERIES[i % len(st.SERIES)] for i, g in enumerate(groups)}
    x = first
    while x <= last:
        if x.month in (1, 4, 7, 10):
            d.add(Line(at(x), 6, at(x), h - 28, strokeColor=_c(st.GRID), strokeWidth=0.6))
            label = f"Q{(x.month - 1) // 3 + 1} {x.year}"
            if at(x) + 2 + width(label, 7.5) <= w:
                _text(d, at(x) + 2, h - 25, label, 7.5)
        x = (x.replace(day=28) + dt.timedelta(days=5)).replace(day=1)
    for i, t in enumerate(tasks):
        y = h - 30 - row * (i + 1)
        color = palette[t["group"]]
        if t.get("milestone"):
            cx, cy, r = at(t["end"]), y + row / 2, 4
            d.add(Polygon([cx - r, cy, cx, cy + r, cx + r, cy, cx, cy - r], fillColor=_c(st.NAVY), strokeColor=None))
        else:
            d.add(
                Rect(
                    at(t["start"]),
                    y + row * 0.25,
                    max(at(t["end"]) - at(t["start"]), 2),
                    row * 0.5,
                    fillColor=_c(color),
                    strokeColor=None,
                )
            )
        _text(
            d,
            left - 6,
            y + row * 0.3,
            t["name"],
            7.5,
            st.INK if t.get("milestone") else st.INK2,
            "end",
            bool(t.get("milestone")),
        )
    if today and first <= today <= last:
        d.add(Line(at(today), 8, at(today), h - 28, strokeColor=_c(st.RED), strokeWidth=0.8))
        _text(d, at(today), 0, "Today", 7.5, st.INK, "middle")
    _legend(d, 0, h - 9, [(g, palette[g], "box") for g in groups])
    return d


def matrix(w: float, h: float, points: list[dict], x_name: str, y_name: str) -> Drawing:
    """Risk map. Points: {id, x, y} on a scale of 1 to 5."""
    d = Drawing(w, h)
    left, low = 30, 28
    cw, ch = (w - left) / 5, (h - low) / 5
    for i in range(5):
        for j in range(5):
            score = (i + 1) * (j + 1)
            color = (
                st.BAD_SOFT if score >= 12 else st.WARN_SOFT if score >= 8 else st.SOFT
            )  # same limits as the launch tracker
            d.add(
                Rect(left + cw * i + 0.7, low + ch * j + 0.7, cw - 1.4, ch - 1.4, fillColor=_c(color), strokeColor=None)
            )
        _text(d, left + cw * (i + 0.5), low - 10, str(i + 1), 8, anchor="middle")
        _text(d, left - 6, low + ch * (i + 0.5) - 3, str(i + 1), 8, anchor="end")
    cells: dict[tuple[int, int], list[str]] = {}
    for p in points:
        cells.setdefault((p["x"], p["y"]), []).append(str(p["id"]))
    for (x, y), ids in cells.items():
        for k, name in enumerate(ids):
            cx = left + cw * (x - 0.5) + (k - (len(ids) - 1) / 2) * 17
            cy = low + ch * (y - 0.5)
            d.add(Circle(cx, cy, 7.5, fillColor=_c(st.NAVY), strokeColor=None))
            _text(d, cx, cy - 2.8, name, 8, st.WHITE, "middle", True)
    _text(d, left + (w - left) / 2, 5, x_name, 8, anchor="middle")
    g = Group(String(0, 0, y_name, fontName=REGULAR, fontSize=8, fillColor=_c(st.INK2), textAnchor="middle"))
    g.translate(9, low + (h - low) / 2)
    g.rotate(90)
    d.add(g)
    return d


@lru_cache(maxsize=1)
def _shapes() -> dict:
    return json.loads((Path(__file__).parent / "us_states.json").read_text(encoding="utf-8"))


def states(
    w: float, values: dict[str, float], text, title: str, *, ramp: list[str] = SEQUENTIAL, label: set[str] | None = None
) -> Drawing:
    """Map of the United States in six equal-count classes."""
    shapes = _shapes()
    scale = w / shapes["width"]
    h = shapes["height"] * scale + 24
    d = Drawing(w, h)
    ranked = sorted(values.values())
    cut = [ranked[min(len(ranked) - 1, round(len(ranked) * k / len(ramp)))] for k in range(1, len(ramp))]
    centers = []
    for code, rings in shapes["states"].items():
        v = values.get(code)
        color = st.LINE if v is None else ramp[sum(v >= c for c in cut)]
        biggest, box = 0, None
        for ring in rings:
            xs, ys = [x * scale for x in ring[::2]], [h - y * scale for y in ring[1::2]]
            d.add(
                Polygon(
                    [p for pair in zip(xs, ys) for p in pair],
                    fillColor=_c(color),
                    strokeColor=_c(st.WHITE),
                    strokeWidth=0.5,
                )
            )
            size = abs(sum(xs[i] * ys[i - 1] - xs[i - 1] * ys[i] for i in range(len(xs)))) / 2
            if size > biggest:
                biggest, box = size, st.center([p for pair in zip(xs, ys) for p in pair])
        if label and code in label and box:
            centers.append((code, box, color in ramp[4:]))
    for code, (x, y), dark in centers:
        _text(d, x, y - 3, code, 8, st.WHITE if dark else st.INK, "middle", True)
    _text(d, 0, 9, title, 8)
    x = width(title, 8) + 12
    edges = [ranked[0], *cut, ranked[-1]]
    for k, color in enumerate(ramp):
        name = f"{text(edges[k])} to {text(edges[k + 1])}"
        d.add(Rect(x, 8, 8, 8, fillColor=_c(color), strokeColor=None))
        _text(d, x + 11, 9, name, 7)
        x += 18 + width(name, 7)
    return d


def dots(
    w: float,
    h: float,
    groups: list[tuple[str, list[dict], str]],
    x_fmt,
    y_fmt,
    x_name: str,
    y_name: str,
    *,
    zero: bool = True,
) -> Drawing:
    """Points: {x, y, label, side}. The name goes to the right of the point, or to the side given (left, above, below)."""
    d = Drawing(w, h)
    xs, ys = [p["x"] for _, ps, _ in groups for p in ps], [p["y"] for _, ps, _ in groups for p in ps]
    x_low, x_high, x_step = st.axis_range(xs, zero=zero)
    y_low, y_high, y_step = st.axis_range(ys, zero=zero)
    left = max(width(y_fmt(v)) for v in (y_low, y_high)) + 8
    top = 30 if len(groups) > 1 else 16
    at_y = _frame(d, left, 28, w - left - 8, h - 28 - top, y_low, y_high, y_step, y_fmt)
    at_x = lambda v: left + (v - x_low) / (x_high - x_low) * (w - left - 8)
    v = x_low
    while v <= x_high + x_step * 0.01:
        _text(d, at_x(v), 17, x_fmt(v), 7.5, anchor="middle")
        v += x_step
    _text(d, left + (w - left) / 2, 5, x_name, 8, anchor="middle")
    _text(d, 0, h - top + 6, y_name, 8)
    for _, points, color in groups:
        for p in points:
            x, y = at_x(p["x"]), at_y(p["y"])
            d.add(Circle(x, y, 3.6, fillColor=_c(color), strokeColor=_c(st.WHITE), strokeWidth=0.7))
            if p.get("label"):
                side = p.get("side") or ("right" if x + 6 + width(p["label"], 7.5) < w else "left")
                dx, dy, anchor = {
                    "right": (6, -2.6, "start"),
                    "left": (-6, -2.6, "end"),
                    "above": (0, 6, "middle"),
                    "below": (0, -11.5, "middle"),
                }[side]
                _text(d, x + dx, y + dy, p["label"], 7.5, st.INK, anchor)
    if len(groups) > 1:
        _legend(d, left, h - 8, [(n, c, "box") for n, _, c in groups])
    return d
