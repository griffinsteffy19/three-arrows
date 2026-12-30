from datetime import date, timedelta

import pytest
import requests

from arrows import kuma
from arrows.models import DailyBar, Ticker
from arrows.signals import current_stance, stance_changes

URL = "https://kuma.example.com/api/push/secret-token"


@pytest.fixture
def pushes(monkeypatch):
    sent = []

    class Response:
        def raise_for_status(self):
            pass

    def get(url, params, timeout):
        sent.append((url, params["status"], params["msg"]))
        return Response()

    monkeypatch.setattr(requests, "get", get)
    return sent


def add_days(ticker, alignments):
    start = ticker.bars.last().date + timedelta(days=1) if ticker.bars.exists() else date(2026, 12, 1)
    for n, alignment in enumerate(alignments):
        price = 100 + n
        DailyBar.objects.create(
            ticker=ticker,
            date=start + timedelta(days=n),
            open=price,
            high=price,
            low=price,
            close=price,
            volume=1,
            alignment=alignment,
        )


@pytest.fixture
def watched(ticker):
    ticker.kuma_push_url = URL + "?status=up&msg=OK&ping="
    ticker.save()
    return ticker


def test_mixed_days_hold_the_last_signal(watched, pushes):
    add_days(watched, ["green", "mixed", "green", "mixed"])
    kuma.push_stance(watched)
    assert [status for _, status, _ in pushes] == ["up"]
    assert stance_changes(watched) == [current_stance(watched)]
    add_days(watched, ["red", "mixed"])
    kuma.push_stance(watched)
    assert stance_changes(watched)[-1] == current_stance(watched)
    url, status, message = pushes[-1]
    assert (url, status) == (URL, "down")
    assert message == "SPY SELL: all three arrows turned red on 2026-12-05. Close 101.00 on 2026-12-06."


def test_nothing_sent_without_a_signal_or_url(watched, pushes):
    assert kuma.push_stance(watched) is None
    add_days(watched, ["mixed"])
    assert kuma.push_stance(watched) is None
    add_days(watched, ["green"])
    Ticker.objects.update(kuma_push_url="")
    watched.refresh_from_db()
    assert kuma.push_stance(watched) is None
    assert pushes == []


def test_a_failed_push_is_survived_and_keeps_the_url_out_of_the_log(watched, monkeypatch, caplog):
    def refuse(url, **kwargs):
        raise requests.ConnectionError(f"can't reach {url}")

    monkeypatch.setattr(requests, "get", refuse)
    add_days(watched, ["green"])
    monkeypatch.setattr(kuma.log, "propagate", True)
    assert kuma.push_stance(watched) is False
    assert "push failed" in caplog.text and "secret-token" not in caplog.text
