"""Colors and number formats of all exported files. The same palette as the web application."""

from __future__ import annotations

NAVY, NAVY2, TEAL, BLUE, ORANGE, PURPLE, RED = (
    "#0B1F3A",
    "#17365F",
    "#00A19B",
    "#27559C",
    "#E0891B",
    "#8C5CC0",
    "#CF4D5E",
)
SERIES = [TEAL, BLUE, ORANGE, PURPLE, RED]
INK, INK2, INK3, LINE, GRID, SOFT, MUTED, WHITE = (
    "#10213A",
    "#4C5B72",
    "#647289",
    "#E1E7ED",
    "#E9EDF2",
    "#F4F7F9",
    "#B3BECB",
    "#FFFFFF",
)
BRAND, BRAND_SOFT = "#00726D", "#E2F3F1"
GOOD, GOOD_SOFT, BAD, BAD_SOFT, WARN, WARN_SOFT = "#0B6B1B", "#E4F4E7", "#B0242D", "#FBE8E9", "#855300", "#FDF1D7"
FONT = "Arial"

DISCLAIMER = (
    "Tyvek, FlexWrap and StraightFlash are trademarks of affiliates of DuPont de Nemours, Inc. "
    "This is an independent portfolio project. It is not connected with or endorsed by DuPont."
)
DEFINITIONS = [
    ("List sales", "Units times list price, before any discount"),
    ("Invoiced sales", "List sales less trade, volume, promotional and special discounts"),
    ("Net sales", "Invoiced sales less rebates, cash discounts and returns"),
    ("Gross profit", "Net sales less material, conversion and plant overhead"),
    ("Contribution", "Gross profit less freight and commission"),
    ("Price realization", "Net sales divided by list sales"),
    ("Discount leakage", "Special discounts without an approval code, or the part above the channel limit"),
    ("Volume effect", "Change in units at last year's average profit per unit"),
    ("Mix effect", "Change in the share of each product, channel and region at last year's profit per unit"),
]


def short(v: float, money: bool = True) -> str:
    """Axis label: 1.2M, 350K, 0."""
    a, mark, unit = abs(v), "-" if v < 0 else "", "$" if money else ""
    for size, letter in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= size:
            return f"{mark}{unit}{a / size:.3g}{letter}"
    return f"{mark}{unit}{a:.3g}"


def nice_step(span: float, ticks: int = 5) -> float:
    """Round distance between axis lines."""
    import math

    raw = max(span, 1e-12) / ticks
    size = 10 ** math.floor(math.log10(raw))
    return next(m * size for m in (1, 2, 2.5, 5, 10) if m * size >= raw * 0.999)


def floor_axis(least: float, share: float = 0.8) -> float:
    """Round start of a cut axis below the smallest total; charts that use it say so."""
    import math

    if least <= 0:
        return 0.0
    step = 10 ** math.floor(math.log10(least)) / 2
    return math.floor(least * share / step) * step


def axis_range(values: list[float], ticks: int = 5, zero: bool = True) -> tuple[float, float, float]:
    """Low end, high end and step of a value axis."""
    import math

    lo, hi = min(values), max(values)
    if zero:
        lo, hi = min(lo, 0), max(hi, 0)
    step = nice_step((hi - lo) or abs(hi) or 1, ticks)
    return math.floor(lo / step + 1e-9) * step, math.ceil(hi / step - 1e-9) * step, step


def center(ring: list[float]) -> tuple[float, float]:
    """Center of the area of a polygon given as x, y, x, y, ..."""
    xs, ys = ring[::2], ring[1::2]
    cross = [xs[i - 1] * ys[i] - xs[i] * ys[i - 1] for i in range(len(xs))]
    area = sum(cross) * 3
    return (
        sum((xs[i - 1] + xs[i]) * c for i, c in enumerate(cross)) / area,
        sum((ys[i - 1] + ys[i]) * c for i, c in enumerate(cross)) / area,
    )
