"""The documents: links lead somewhere, the data dictionary matches the database, and the README quotes current numbers."""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest

from weatheriq import db
from weatheriq.assistant import SUGGESTIONS, ask, guard

ROOT = Path(__file__).resolve().parents[1]
PAGES = [*sorted(ROOT.glob("*.md")), *sorted((ROOT / "docs").glob("*.md")), ROOT / "powerbi" / "README.md"]


def text_of(page: Path) -> str:
    return page.read_text(encoding="utf-8")


def anchors(text: str) -> set[str]:
    """The names GitHub gives to the headings of a page."""
    titles = [re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t) for t in re.findall(r"^#+ (.+)$", text, re.M)]
    return {re.sub(r"[^\w\- ]", "", t.lower()).strip().replace(" ", "-") for t in titles}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_links_lead_somewhere(page):
    text = re.sub(r"```.*?```", "", text_of(page), flags=re.S)
    broken = []
    for target in re.findall(r'(?:\]\(|(?:src|href|srcset)=")([^)"\s]+)', text):
        if re.match(r"https?:|mailto:", target):
            continue
        path, _, anchor = target.partition("#")
        file = page.parent / path if path else page
        if not file.exists() or (anchor and file.suffix == ".md" and anchor not in anchors(text_of(file))):
            broken.append(target)
    assert not broken


def test_data_dictionary_describes_every_column(database):
    tool = runpy.run_path(str(ROOT / "tools" / "data_dictionary.py"))
    columns = db.rows(tool["COLUMNS"])
    assert len({(c["schema"], c["name"]) for c in columns}) > 30
    assert [f"{c['schema']}.{c['name']}.{c['field']}" for c in columns if not (c["about"] and c["meaning"])] == []
    without_numbers = lambda text: re.sub(r"\d[\d,\-]*", "0", text).split("\n")
    stored = without_numbers(text_of(ROOT / "docs" / "data_dictionary.md").rstrip())
    assert stored == without_numbers(tool["document"]().rstrip()), "Run: python tools/data_dictionary.py"


def test_readme_quotes_the_answers_of_the_assistant(database):
    """The same check that keeps a language model from inventing numbers also watches the README."""
    rows = re.findall(r"^\| ([^|]+\?) \| ([^|]+) \|", text_of(ROOT / "README.md"), re.M)
    assert len(rows) >= 7
    wrong = {}
    for question, quoted in rows:
        assert question in SUGGESTIONS, question
        found = ask(question)["answer"]
        if missing := guard.unverified_numbers(quoted, [found], question):
            wrong[question] = missing
    assert wrong == {}
