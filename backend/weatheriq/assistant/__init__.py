"""AI business assistant: checked analyses first, a language model only for the wording, and only when it is configured."""

from __future__ import annotations

import logging

from .. import db
from ..analytics.metrics import Scope, calendar
from ..config import LLM_ENABLED, LLM_MODEL
from .analyses import ANALYSES
from .router import understand

log = logging.getLogger("weatheriq.assistant")
SUGGESTIONS = [
    "Why did profitability decline last quarter?",
    "Which distributors receive excessive discounts?",
    "Which products should receive a price increase?",
    "What happens if manufacturing costs increase by 8%?",
    "Which states offer the greatest market opportunities?",
    "What is our expected demand for the next 12 months?",
    "Which customers generate high revenue but low profitability?",
    "Which marketing campaigns paid back?",
    "Where could we run out of stock?",
    "How does our price compare with competitors?",
    "Is the EcoShield investment worth it?",
    "Are there unusual movements in the data?",
]
REASONS = {
    "read_only": "I can only read data. I cannot change or delete anything, and I do not have access to passwords.",
    "real_company": (
        "I cannot answer that. This project has no real DuPont or competitor financial data and does not estimate"
        " market share. I can answer questions about the synthetic demo business and about public market data."
    ),
    "unknown": (
        "I am not sure what you mean, so I will not guess. Try one of the questions below, or name a topic such as"
        " profit, prices, customers, distributors, states, demand, stock or campaigns."
    ),
}


def _evidence(names: list[str]) -> list[dict]:
    """The query files behind an answer, as they ran."""
    return [{"name": name, "sql": db.sql_text(name).strip()} for name in names]


def ask(question: str, context: Scope | None = None, client=None) -> dict:
    question = question.strip()[:500]
    u = understand(question, context)
    base = {"question": question, "mode": "rules", "suggestions": SUGGESTIONS[:6]}
    if u["analysis"] is None and u["reason"] != "unknown":
        return base | {"answered": False, "message": REASONS[u["reason"]]}
    if LLM_ENABLED or client is not None:
        from .llm import ask as ask_model

        try:
            with db.read_only():
                found = ask_model(question, u.get("scope") or context or calendar()["periods"][0]["scope"], client)
            if found:
                main = next((r for r in found["results"] if "headline" in r), None) or {
                    "title": "Database query",
                    "headline": "",
                    "points": [],
                    "actions": [],
                    "table": None,
                    "chart": None,
                    "sql": [],
                    "scope": "",
                    "page": "",
                    "note": "",
                }
                return base | {
                    "mode": "model",
                    "model": LLM_MODEL,
                    "answered": True,
                    "answer": main | {"narrative": found["text"]},
                    "evidence": _evidence(main["sql"]),
                }
            log.info("Model answer not used; the built-in answer is shown instead")
        except Exception:  # network, key or package problems must not break the assistant
            log.exception("Language model unavailable; the built-in answer is shown instead")
    if u["analysis"] is None:
        return base | {"answered": False, "message": REASONS["unknown"]}
    with db.read_only():
        result = ANALYSES[u["analysis"]](u["scope"], **u["args"])
        evidence = _evidence(result["sql"])
    return base | {"answered": True, "analysis": u["analysis"], "answer": result, "evidence": evidence}
