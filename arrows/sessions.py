"""Which trading days exist, and which are finished (NYSE calendar: holidays, early closes, special closures)."""

from datetime import date, datetime, timedelta
from functools import lru_cache

import pandas_market_calendars as mcal
from django.utils import timezone

# Yahoo needs a little time after the bell to publish the final price.
SETTLE = timedelta(minutes=30)


@lru_cache(maxsize=1)
def _calendar():
    return mcal.get_calendar("NYSE")


def session_dates(start: date, end: date) -> list[date]:
    return [day.date() for day in _calendar().valid_days(start, end)]


def finished_sessions(now: datetime | None = None, days_back: int = 14) -> list[tuple[date, datetime]]:
    """Recent sessions whose closing price should be out: (date, when it became ready), oldest first."""
    now = now or timezone.now()
    today = now.date()
    schedule = _calendar().schedule(today - timedelta(days=days_back), today + timedelta(days=1))
    ready = [(day.date(), close.to_pydatetime() + SETTLE) for day, close in schedule["market_close"].items()]
    return [(day, at) for day, at in ready if at <= now]


def latest_finished(now: datetime | None = None) -> date:
    return finished_sessions(now)[-1][0]


def open_since(now: datetime | None = None) -> datetime | None:
    """When today's session opened, if it is under way."""
    now = now or timezone.now()
    today = timezone.localdate(now, _calendar().tz)
    schedule = _calendar().schedule(today, today)
    if schedule.empty:
        return None
    opened, closes = (schedule[name].iloc[0].to_pydatetime() for name in ("market_open", "market_close"))
    return opened if opened <= now <= closes else None
