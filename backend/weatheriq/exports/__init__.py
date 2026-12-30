"""Files for managers: the executive report in three formats and the larger deliverables."""

from __future__ import annotations

from importlib import import_module

from ..analytics.metrics import Scope
from ..config import ROOT
from .executive import NoData, collect

MEDIA = {
    "excel": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "powerpoint": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    "pdf": ("pdf", "application/pdf"),
}
BUILDERS = {  # file: module with a build() function
    "weatheriq_executive_presentation.pptx": "presentation",
    "market_research_report.pdf": "market_report",
    "ecoshield_business_case.pdf": "business_case",
    "weatheriq_financial_model.xlsx": "financial_model",
    "pricing_and_rebate_simulator.xlsx": "pricing_model",
    "launch_tracker.xlsx": "launch_tracker",
}
FOLDER = ROOT / "deliverables"
__all__ = ["BUILDERS", "FOLDER", "NoData", "report", "run"]


def report(kind: str, scope: Scope) -> tuple[bytes, str, str]:
    """Executive report for the chosen filters: file content, file name and media type."""
    from . import executive

    ending, media = MEDIA[kind]
    return getattr(executive, kind)(collect(scope)), f"weatheriq_executive_report.{ending}", media


def run() -> dict:
    """Writes every document into deliverables/. The executive report covers the last twelve months."""
    from .presentation import last_year

    FOLDER.mkdir(exist_ok=True)
    out = {}
    for kind in MEDIA:
        data, name, _ = report(kind, last_year())
        out[name] = data
    for name, module in BUILDERS.items():
        out[name] = import_module(f".{module}", __package__).build()
    for name, data in out.items():
        (FOLDER / name).write_bytes(data)
    return {name: f"{len(data) / 1000:,.0f} KB" for name, data in out.items()}
