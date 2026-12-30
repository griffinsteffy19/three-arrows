import json
from pathlib import Path

import pytest

from trades import rules
from trades.models import install

EXAMPLE = Path(__file__).parents[2] / "docs" / "example-rules.json"
BOOK = rules.parse(json.loads(EXAMPLE.read_text()))


@pytest.fixture
def example():
    return json.loads(EXAMPLE.read_text())


@pytest.fixture
def rulebook(db, example):
    """The example's trades and zones, installed."""
    install(
        {name: part for name, part in example.items() if name not in ("tickers", "companies")}, "example.json"
    )
