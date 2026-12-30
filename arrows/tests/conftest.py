from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from arrows import prices, sessions
from arrows.models import Ticker

# Wednesday 2026-12-23, 6 PM in New York: that day's session is finished.
NOW = datetime(2026, 12, 23, 23, 0, tzinfo=timezone.utc)


def history(start=date(2024, 1, 2), end=date(2026, 12, 23), step=1.0):
    days = sessions.session_dates(start, end)
    close = pd.Series(
        [500 + step * n for n in range(len(days))], index=pd.Index(days, name="date"), dtype=float
    )
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000})


@pytest.fixture
def ticker(db):
    Ticker.objects.all().delete()
    return Ticker.objects.create(symbol="SPY", name="S&P 500")


@pytest.fixture
def yahoo(monkeypatch):
    """Set yahoo.table to what the next download returns, or yahoo.error to make it fail."""

    class Yahoo:
        table = history()
        error = None
        calls = 0

        def fetch(self, symbol):
            self.calls += 1
            if self.error:
                raise prices.PriceError(self.error)
            return self.table

    fake = Yahoo()
    monkeypatch.setattr(prices, "fetch_history", fake.fetch)
    return fake


@pytest.fixture
def later():
    return NOW + timedelta(hours=1)
