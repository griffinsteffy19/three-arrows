from datetime import date, datetime, timedelta, timezone

import pytest

from arrows import sessions
from arrows.models import FetchRun
from arrows.refresh import is_due, missing_days, refresh

from .conftest import NOW, history


def test_first_refresh_fills_everything(ticker, yahoo):
    run = refresh(ticker, NOW)
    assert run.result == FetchRun.OK
    assert ticker.bars.count() == len(yahoo.table)
    assert missing_days(ticker) == []
    newest = ticker.bars.last()
    assert newest.date == date(2026, 12, 23) and newest.alignment
    assert ticker.bars.first().sma is None


def test_a_gap_repairs_itself(ticker, yahoo):
    refresh(ticker, NOW)
    ticker.bars.filter(date__range=(date(2026, 9, 7), date(2026, 9, 18))).delete()
    assert len(missing_days(ticker)) == 9  # Labor Day isn't one
    refresh(ticker, NOW)
    assert missing_days(ticker) == []


def test_refreshing_twice_changes_nothing(ticker, yahoo):
    def snapshot():
        return list(ticker.bars.values_list("date", "close", "macd_hist", "alignment"))

    refresh(ticker, NOW)
    before = snapshot()
    refresh(ticker, NOW)
    assert snapshot() == before


@pytest.mark.parametrize(
    "bad",
    [
        history(start=date(2026, 11, 1)),  # much shorter
        history(start=date(2023, 12, 1), end=date(2026, 12, 18)),  # stale
        history().iloc[:0],
    ],
)
def test_a_bad_download_keeps_the_stored_days(ticker, yahoo, bad):
    refresh(ticker, NOW)
    before = ticker.bars.count()
    yahoo.table = bad
    assert refresh(ticker, NOW).result == FetchRun.FAILED
    assert ticker.bars.count() == before


def test_the_index_supplies_the_years_before_the_fund(ticker, yahoo, monkeypatch):
    tables = {"SPY": history(start=date(2025, 1, 2)), "^GSPC": history(start=date(2020, 1, 2))}
    monkeypatch.setattr("arrows.prices.fetch_history", lambda symbol: tables[symbol])
    ticker.index_symbol = "^GSPC"
    ticker.save()
    assert refresh(ticker, NOW).result == FetchRun.OK
    ticker.refresh_from_db()
    assert ticker.own_since == date(2025, 1, 2)
    assert ticker.bars.first().date == date(2020, 1, 2)
    assert missing_days(ticker) == []


def test_a_failed_download_is_recorded(ticker, yahoo):
    yahoo.error = "Yahoo returned no prices"
    run = refresh(ticker, NOW)
    assert (run.result, run.detail) == (FetchRun.FAILED, "Yahoo returned no prices")


def test_todays_unfinished_day_is_left_out(ticker, yahoo):
    midday = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)
    assert refresh(ticker, midday).result == FetchRun.OK
    assert ticker.bars.last().date == date(2026, 12, 22)


def test_due_until_the_day_arrives_with_pauses_between_tries(ticker, yahoo):
    now = datetime.now(timezone.utc)
    finished = sessions.latest_finished(now)
    assert is_due(ticker, now)
    yahoo.table = history(end=sessions.session_dates(finished - timedelta(days=10), finished)[-2])
    assert refresh(ticker, now).result == FetchRun.WAITING
    assert not is_due(ticker, now)
    assert is_due(ticker, now + timedelta(minutes=31))
    yahoo.table = history(end=finished)
    assert refresh(ticker, now).result == FetchRun.OK
    assert not is_due(ticker, now + timedelta(minutes=31))


def test_calendar_knows_holidays_and_early_closes():
    # Christmas Eve closes at 1 PM; Christmas is closed.
    christmas_eve = datetime(2026, 12, 24, 18, 45, tzinfo=timezone.utc)
    assert sessions.latest_finished(christmas_eve) == date(2026, 12, 24)
    assert sessions.latest_finished(datetime(2026, 12, 26, 12, tzinfo=timezone.utc)) == date(2026, 12, 24)
    assert date(2001, 9, 12) not in sessions.session_dates(date(2001, 9, 10), date(2001, 9, 18))
