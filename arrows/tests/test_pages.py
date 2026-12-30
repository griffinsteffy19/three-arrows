from datetime import datetime, timedelta, timezone

import pytest

from arrows import health, sessions, tasks
from arrows.models import Ticker
from arrows.refresh import refresh

from .conftest import history


@pytest.fixture
def filled(ticker, yahoo):
    yahoo.table = history(end=sessions.latest_finished())
    ticker.kuma_push_url = "https://kuma.example.com/api/push/secret-token"
    ticker.save()
    refresh(ticker)
    health.beat()
    return ticker


@pytest.mark.parametrize("path", ["/", "/arrows/", "/t/SPY/", "/t/spy/", "/status/"])
def test_pages_open_with_and_without_data(client, ticker, yahoo, path):
    assert client.get(path).status_code == 200
    refresh(ticker)
    assert client.get(path).status_code == 200


def test_push_url_never_reaches_a_page(client, filled):
    for path in ["/", "/arrows/", "/t/SPY/", "/status/", "/t/SPY/data.json", "/healthz/full/"]:
        assert b"secret-token" not in client.get(path).content


def test_chart_data(client, filled):
    data = client.get("/t/SPY/data.json?range=max").json()
    assert len(data["date"]) == len(data["close"])
    months = {(day.year, day.month) for day in filled.bars.values_list("date", flat=True)}
    assert len(data["date"]) == len(months) and data["date"][-1] == filled.bars.last().date.isoformat()
    assert len(client.get("/t/SPY/data.json?range=5y").json()["date"]) == len(data["date"])
    assert client.get("/t/SPY/data.json?range=nonsense").status_code == 200
    assert client.get("/t/NOPE/").status_code == 404


def test_health(client, filled):
    assert client.get("/healthz/").json() == {"status": "ok"}
    assert client.get("/healthz/full/").status_code == 200
    now = datetime.now(timezone.utc)
    assert "The worker has stopped" in health.problems(now + timedelta(minutes=21))
    filled.bars.filter(date__gt=filled.bars.last().date - timedelta(days=6)).delete()
    response = client.get("/healthz/full/")
    assert response.status_code == 503 and "SPY prices stop at" in response.json()["problems"][0]


def test_the_schedule_updates_what_is_due_and_only_that(ticker, yahoo):
    yahoo.table = history(end=sessions.latest_finished())
    tasks.update_prices.call_local()
    tasks.update_prices.call_local()
    assert yahoo.calls == 1 and ticker.bars.exists()


@pytest.mark.django_db
def test_default_tickers_are_there():
    assert list(Ticker.objects.values_list("symbol", flat=True)) == ["SPY", "QQQ", "VTI", "IWM", "DIA"]
