"""Number formats shared by insights, the assistant and the exports."""

from __future__ import annotations

import datetime as dt


def usd(v: float | None, sign: bool = False) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    if a < 0.005:
        return "$0"
    mark = "-" if v < 0 else "+" if sign else ""
    if a >= 999_500_000:
        return f"{mark}${a / 1e9:.2f}B"
    if a >= 999_500:
        return f"{mark}${a / 1e6:.1f}M" if a >= 9_950_000 else f"{mark}${a / 1e6:.2f}M"
    if a >= 999.5:
        return f"{mark}${a / 1e3:.0f}K"
    return f"{mark}${a:.0f}" if a >= 100 else f"{mark}${a:.2f}"


def pct(v: float | None, sign: bool = False, digits: int = 1) -> str:
    return "n/a" if v is None else f"{v:+.{digits}%}" if sign else f"{v:.{digits}%}"


def points(v: float | None) -> str:
    """Change of a ratio in percentage points."""
    return "n/a" if v is None else f"{v * 100:+.1f} pts"


def number(v: float | None, digits: int = 0) -> str:
    return "n/a" if v is None else f"{v:,.{digits}f}"


def listing(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else "none"


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def month(day: str) -> str:
    """Short name for chart axes: 2026-11-01 becomes Nov '26. The apostrophe keeps readers from taking 26 for a day."""
    return f"{dt.date.fromisoformat(day[:10]):%b '%y}"


def word(n: int) -> str:
    """Small numbers as words, for the start of a sentence."""
    return (
        ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"][n]
        if 0 <= n <= 12
        else f"{n:,}"
    )


def full_name(brand: str, product: str) -> str:
    """Brand and product without saying the brand twice."""
    words = brand.split()
    same = next(
        (i for i in range(len(words)) if f"{product} ".lower().startswith(" ".join(words[i:]).lower() + " ")),
        len(words),
    )
    return " ".join([*words[:same], product])
