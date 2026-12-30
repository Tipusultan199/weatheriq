"""Paths and settings. Every setting can be changed with an environment variable (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("WEATHERIQ_ROOT", Path(__file__).resolve().parents[2]))
SQL = ROOT / "sql"
DATA = ROOT / "data"
RAW = DATA / "raw"  # untouched downloads, not in git
REAL = DATA / "real"  # tidy public data, committed so the project also builds offline
REFERENCE = DATA / "reference"  # hand-checked product and competitor facts with their sources
GENERATED = DATA / "generated"  # synthetic commercial data, rebuilt from a seed
RESULTS = DATA / "results"  # model results (forecasts, validation)

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://weatheriq:weatheriq@localhost:5432/weatheriq")
POOL_SIZE = int(os.environ.get("WEATHERIQ_POOL", "4"))
SEED = int(os.environ.get("WEATHERIQ_SEED", "2512"))
N_TRANSACTIONS = int(os.environ.get("WEATHERIQ_TRANSACTIONS", "500000"))
FIRST_MONTH = "2021-01"

# Optional language model. Without it the assistant uses its built-in rules. The Anthropic SDK finds the credentials itself.
LLM_ENABLED = os.environ.get("WEATHERIQ_LLM", "1" if os.environ.get("ANTHROPIC_API_KEY") else "0") == "1"
LLM_MODEL = os.environ.get("WEATHERIQ_LLM_MODEL", "claude-opus-5-6")

SYNTHETIC_NOTE = (
    "Synthetic commercial data. Not DuPont financial results. "
    "Product specifications and market indicators are real public data."
)
