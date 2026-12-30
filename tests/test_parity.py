"""The numbers that the browser tests compare with are the numbers Python calculates today."""

from __future__ import annotations

import json

import parity
import pytest


def compare(a: object, b: object, at: str = "") -> None:
    if isinstance(a, dict):
        assert a.keys() == b.keys(), at
        for k in a:
            compare(a[k], b[k], f"{at}/{k}")
    elif isinstance(a, list):
        assert len(a) == len(b), at
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            compare(x, y, f"{at}/{i}")
    elif isinstance(a, float) or isinstance(b, float):
        assert a == pytest.approx(b, rel=1e-9, abs=1e-9), at
    else:
        assert a == b, at


def test_browser_fixture_is_current(database):
    stored = json.loads(parity.TARGET.read_text(encoding="utf-8"))
    compare(stored, json.loads(json.dumps(parity.build(), default=float)))
