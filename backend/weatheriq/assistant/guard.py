"""Checks for free SQL and for the numbers in generated text.

SQL protection has four layers: this parser, a read-only transaction, a database role without write rights, and a time limit.
"""

from __future__ import annotations

import re

from .. import db

SCHEMAS = {"mart", "core", "market", "audit"}
FORBIDDEN = {
    "insert",
    "update",
    "delete",
    "merge",
    "drop",
    "alter",
    "create",
    "grant",
    "revoke",
    "truncate",
    "copy",
    "do",
    "call",
    "set",
    "reset",
    "show",
    "listen",
    "notify",
    "vacuum",
    "analyze",
    "execute",
    "prepare",
    "deallocate",
    "lock",
    "refresh",
    "reindex",
    "cluster",
    "comment",
    "into",
    "begin",
    "commit",
    "rollback",
    "savepoint",
    "declare",
    "fetch",
    "move",
    "load",
    "discard",
    "security",
    "import",
}
BLOCKED_FUNCTIONS = re.compile(
    r"\b(pg_\w+|lo_\w+|dblink\w*|set_config|current_setting|query_to_xml\w*|table_to_xml\w*|xmltable|inet_\w+|version)\b"
)
MAX_ROWS = 200


class UnsafeQuery(ValueError):
    pass


def check_sql(text: str) -> str:
    """Returns the cleaned query or raises UnsafeQuery with a reason a user can understand."""
    q = text.strip().rstrip(";").strip()
    if not q:
        raise UnsafeQuery("The query is empty.")
    if len(q) > 4000:
        raise UnsafeQuery("The query is too long.")
    if "$$" in q or re.search(r"\$\w*\$", q) or "\\" in q or re.search(r"\b[eEuU]&?'", q):
        raise UnsafeQuery("Dollar quotes and escape strings are not allowed.")
    masked = re.sub(r"'(?:[^']|'')*'", "''", q)
    if "'" in masked.replace("''", ""):
        raise UnsafeQuery("A text value is not closed.")
    if "--" in masked or "/*" in masked:
        raise UnsafeQuery("Comments are not allowed.")
    if ";" in masked:
        raise UnsafeQuery("Only one statement is allowed.")
    low = masked.lower()
    words = set(re.findall(r"[a-z_][a-z0-9_]*", low))
    if not re.match(r"(select|with)\b", low):
        raise UnsafeQuery("Only SELECT queries are allowed.")
    if bad := sorted(words & FORBIDDEN):
        raise UnsafeQuery(f"Not allowed in a read-only query: {bad[0].upper()}.")
    if m := BLOCKED_FUNCTIONS.search(low.replace('"', " ")):
        raise UnsafeQuery(f"This function or system table is blocked: {m.group(0)}.")
    if "information_schema" in words:
        raise UnsafeQuery("System tables are blocked.")
    named = set(
        re.findall(
            r"(?:\bwith|,)\s*(?:recursive\s+)?([a-z_]\w*)\s*(?:\([^()]*\)\s*)?as\s*(?:not\s+)?(?:materialized\s*)?\(",
            low,
        )
    )
    for part in re.finditer(r"\b(?:from|join)\s+(?:lateral\s+|only\s+)?([a-z_\"][\w\".]*)(\s*\()?", low):
        name = part.group(1).replace('"', "")
        before = low[: part.start()]
        if (
            re.search(r"\b(extract|substring|trim|overlay)\s*\([^()]*$", before)
            or name in named
            or (part.group(2) and name in ("generate_series", "unnest"))
        ):
            continue
        if name.split(".")[0] not in SCHEMAS or "." not in name:
            raise UnsafeQuery(f"Unknown table: {name}. Use tables in {', '.join(sorted(SCHEMAS))}.")
    return q


def run_sql(text: str) -> dict:
    q = check_sql(text)
    with db.read_only(seconds=5):
        rows = db.rows(f"SELECT * FROM (\n{q}\n) AS q LIMIT {MAX_ROWS + 1}")
    return {"columns": list(rows[0]) if rows else [], "rows": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS}


# --- numbers in generated text --------------------------------------------------------------------
NUMBER = re.compile(
    r"(?<![\w.])([-+−]?)\$?\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?(%|percent\b|pts\b|points\b|[KMB]\b|thousand\b|million\b|billion\b)?",
    re.I,
)
SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}


def _values(x) -> list[float]:
    """All numbers in a result, including those inside its texts."""
    if isinstance(x, bool) or x is None:
        return []
    if isinstance(x, (int, float)):
        return [float(x)]
    if isinstance(x, str):
        return [v for v, _, _ in _numbers(x)]
    if isinstance(x, dict):
        return [v for y in x.values() for v in _values(y)]
    if isinstance(x, (list, tuple)):
        return [v for y in x for v in _values(y)]
    return []


def _numbers(text: str) -> list[tuple[float, float, str]]:
    """(value, half of the last shown digit, unit) of every number in a text."""
    out = []
    for m in NUMBER.finditer(re.sub(r"\b\d{4}-\d{2}(-\d{2})?\b", " ", text)):
        raw, unit = m.group(2).replace(",", ""), (m.group(3) or "").lower()
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        k = SCALE.get(unit, 1.0)
        out.append((float(raw) * k, 0.5 * 10**-decimals * k, unit))
    return out


def unverified_numbers(text: str, results: list, question: str = "") -> list[str]:
    """Numbers in the text that are not in the results. Years, small counts and numbers from the question are fine."""
    known = [abs(v) for v in _values(results)]
    asked = {v for v, _, _ in _numbers(question)}
    bad = []
    for value, half, unit in _numbers(text):
        if value in asked or (not unit and value == int(value) and (value <= 12 or 1990 <= value <= 2100)):
            continue
        percent = unit in ("%", "percent", "pts", "points")
        if not any(abs(k - value) <= half * 1.02 or (percent and abs(k * 100 - value) <= half * 1.02) for k in known):
            bad.append(f"{value:g}{unit}")
    return bad
