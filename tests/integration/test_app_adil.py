"""Dashboard: every page renders without errors, offline (no database)."""
import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[2] / "app" / "adil_app.py")
ROUTES = ["overview", "portfolio", "company/AMZN", "company/MSFT", "company/NVDA", "company/AMZN/f/0", "company/BA/f/5", "events", "event/2.02", "event/1.05", "event/1.03"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("ADIL_NO_BRIEFING", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:x@127.0.0.1:1/x")


@pytest.mark.parametrize("route", ROUTES)
def test_page_renders(route):
    at = AppTest.from_file(APP, default_timeout=90)
    at.query_params["r"] = route
    at.run()
    assert not at.exception, [e.message for e in at.exception]


def test_demo_date_moves_the_clock():
    at = AppTest.from_file(APP, default_timeout=90)
    at.session_state["as_of"] = "2008-10-15"
    at.run()
    assert not at.exception
    assert any("2008" in e.value for e in at.markdown) or any("2008" in str(h.proto) for h in at.get("html"))


def test_remove_and_add_company():
    at = AppTest.from_file(APP, default_timeout=90)
    at.query_params["r"] = "portfolio"
    at.run()
    at.button(key="tg_AMZN").click().run()
    assert "AMZN" not in at.session_state["port"]
    at.button(key="add_AMZN").click().run()  # a removed company appears as a chip under the search bar
    assert "AMZN" in at.session_state["port"]
