"""Optional: Claude picks the analyses and writes the explanation. It never calculates and never sees customer-level tables in bulk.

The answer is only shown when every number in it is found in the results of the analyses that were run.
"""

from __future__ import annotations

import datetime as dt
import json

from ..analytics.metrics import Scope, calendar
from ..config import LLM_MODEL
from .analyses import ANALYSES
from .guard import UnsafeQuery, run_sql, unverified_numbers

MAX_TURNS = 6
SYSTEM = """You answer questions from product and marketing managers about a building-materials business.
The commercial data is synthetic; never present it as real results of any company.
Use the tools for every figure. Write a number only if a tool returned it, in the same rounding; do not add, divide or estimate yourself.
If the tools cannot answer the question, say so in one sentence.
Write at most 120 words of plain English: the answer first, then the two or three reasons that matter, then what to do. No headings, no tables."""
NULLABLE = {"type": ["string", "null"]}
TOOLS = [
    {
        "name": "run_analysis",
        "strict": True,
        "description": (
            "Runs one checked analysis and returns its numbers. profit_change compares a period with the same period"
            " last year (or the previous period). cost_change and price_change need change_percent. state_profile needs"
            " a two-letter state."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "analysis": {"type": "string", "enum": list(ANALYSES)},
                "first_month": NULLABLE | {"description": "YYYY-MM, null for the default period"},
                "last_month": NULLABLE | {"description": "YYYY-MM"},
                "family": NULLABLE | {"description": "Product family name exactly as listed, or null"},
                "region": NULLABLE | {"description": "Northeast, Midwest, South, West or null"},
                "change_percent": {
                    "type": ["number", "null"],
                    "description": "For cost_change and price_change, for example 8 or -3",
                },
                "cost_part": NULLABLE | {"description": "manufacturing, material or freight; for cost_change only"},
                "breakdown": (
                    NULLABLE | {"description": "family, sku, state, region or channel; for sales_performance only"}
                ),
                "state": NULLABLE,
            },
            "required": [
                "analysis",
                "first_month",
                "last_month",
                "family",
                "region",
                "change_percent",
                "cost_part",
                "breakdown",
                "state",
            ],
        },
    },
    {
        "name": "query_database",
        "strict": True,
        "description": (
            "Runs one read-only SELECT in PostgreSQL when no analysis fits. Main view: mart.sales_cube (month,"
            " sku_code, family, channel, state, region, units, gross_sales, special_discount, leakage, net_sales, cogs,"
            " gross_profit, freight_cost, contribution). Returns at most 200 rows."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
]


def _month(v: str | None) -> dt.date | None:
    return dt.date.fromisoformat(f"{v}-01") if v else None


def run_tool(name: str, args: dict, default: Scope) -> dict:
    if name == "query_database":
        return run_sql(args["sql"])
    scope = Scope(
        _month(args["first_month"]) or default.start,
        _month(args["last_month"]) or default.end,
        args["family"],
        args["region"],
    )
    extra: dict = {}
    if args["analysis"] in ("cost_change", "price_change") and args["change_percent"] is not None:
        extra["change"] = args["change_percent"] / 100
    if args["analysis"] == "cost_change" and args["cost_part"]:
        extra["part"] = args["cost_part"]
    if args["analysis"] == "sales_performance" and args["breakdown"]:
        extra["by"] = args["breakdown"]
    if args["analysis"] == "state_profile":
        extra["state"] = args["state"]
    return ANALYSES[args["analysis"]](scope, **extra)


def ask(question: str, default: Scope, client=None) -> dict | None:
    """Returns {text, results} or None when the model declined, ran out of turns, or used a number that is not in the results."""
    if client is None:
        import anthropic

        client = anthropic.Anthropic(timeout=90.0)
    c = calendar()
    context = (
        f"Data runs from {c['first']:%Y-%m} to {c['last']:%Y-%m}. Last complete quarter: {c['quarter'].label}. Default"
        f" period: {default.label}. Product families: Residential Wraps, Commercial Wraps, Straight Flashing, Flexible"
        f" Flashing, Seam Tapes, Roofing Underlayments, Fluid-Applied & Accessories.\n\nQuestion: {question}"
    )
    messages: list = [{"role": "user", "content": context}]
    results: list[dict] = []
    for _ in range(MAX_TURNS):
        reply = client.beta.messages.create(
            model=LLM_MODEL,
            max_tokens=16000,
            system=SYSTEM,
            tools=TOOLS,
            messages=messages,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if reply.stop_reason == "end_turn":
            text = "\n".join(b.text for b in reply.content if b.type == "text").strip()
            bad = unverified_numbers(text, results, question)
            return {"text": text, "results": results} if text and results and not bad else None
        if reply.stop_reason != "tool_use":  # refusal, max_tokens, schema_enforcement_failed: the local answer is used
            return None
        messages.append({"role": "assistant", "content": reply.content})
        answers = []
        for block in reply.content:
            if block.type != "tool_use":
                continue
            try:
                result = run_tool(block.name, block.input, default)
                results.append(result)
                answers.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps({k: v for k, v in result.items() if k != "chart"}, default=str),
                })
            except (UnsafeQuery, KeyError, ValueError, TypeError) as error:
                answers.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": str(error), "is_error": True}
                )
        messages.append({"role": "user", "content": answers})
    return None
