"""Shared fixtures. Tests that need PostgreSQL are skipped when it is not reachable; with WEATHERIQ_REQUIRE_DB=1 they fail instead."""

from __future__ import annotations

import os

import pytest

from weatheriq import db


@pytest.fixture(scope="session")
def database() -> None:
    try:
        ready = db.rows("SELECT count(*) AS n FROM mart.sales_cube")[0]["n"] > 0
    except Exception as error:  # any reason means "no database"
        if os.environ.get("WEATHERIQ_REQUIRE_DB") == "1":
            raise
        pytest.skip(f"PostgreSQL is not ready: {error!r}")
    assert ready, "The database is empty. Run: python -m weatheriq build"


@pytest.fixture(scope="session")
def client(database):
    from fastapi.testclient import TestClient

    from weatheriq.api import create_app

    with TestClient(create_app()) as c:
        yield c
