"""Keeps each ticker's bars complete. Every update replaces the full history, so gaps can't survive one."""

import logging
from datetime import date, datetime, timedelta

from django.db import transaction
from django.utils import timezone

from . import prices, sessions
from .indicators import add_indicators
from .models import DailyBar, FetchRun, Ticker

log = logging.getLogger(__name__)

RETRY_AFTER = timedelta(minutes=30)
KEEP_RUNS = timedelta(days=90)
# A download this much shorter than what is stored is a bad download, not a correction.
MIN_KEPT = 0.99


def is_due(ticker: Ticker, now: datetime | None = None) -> bool:
    """True when a finished session is missing and the last try wasn't just now."""
    now = now or timezone.now()
    newest = ticker.bars.order_by("-date").values_list("date", flat=True).first()
    if newest and newest >= sessions.latest_finished(now):
        return False
    return not ticker.runs.filter(ran_at__gt=now - RETRY_AFTER).exists()


def refresh(ticker: Ticker, now: datetime | None = None) -> FetchRun:
    """Downloads, checks and stores one ticker. A bad download leaves the stored bars untouched."""
    expected = sessions.latest_finished(now)
    try:
        history, own_since = prices.fetch_history(ticker.symbol), None
        if ticker.index_symbol:
            history, own_since = prices.extend(history, prices.fetch_history(ticker.index_symbol))
        history = history[history.index <= expected]
        newest = _store(ticker, history, own_since)
    except prices.PriceError as exc:
        log.warning("%s: %s", ticker.symbol, exc)
        result, detail = FetchRun.FAILED, str(exc)
    else:
        result = FetchRun.OK if newest >= expected else FetchRun.WAITING
        detail = f"{len(history):,} days, through {newest}"
        log.info("%s: %s", ticker.symbol, detail)
    ticker.runs.filter(ran_at__lt=timezone.now() - KEEP_RUNS).delete()
    return ticker.runs.create(result=result, detail=detail[:300])


def _store(ticker: Ticker, history, own_since: date | None) -> date:
    if history.empty:
        raise prices.PriceError("Yahoo returned no finished days")
    with transaction.atomic():
        # Serializes a manual update with the worker's.
        Ticker.objects.select_for_update().get(pk=ticker.pk)
        stored = ticker.bars.count()
        newest_stored = ticker.bars.order_by("-date").values_list("date", flat=True).first()
        if len(history) < stored * MIN_KEPT:
            raise prices.PriceError(f"Yahoo returned only {len(history):,} of {stored:,} known days")
        if newest_stored and history.index[-1] < newest_stored:
            raise prices.PriceError(
                f"Yahoo's data ends {history.index[-1]}, before the stored {newest_stored}"
            )
        Ticker.objects.filter(pk=ticker.pk).update(own_since=own_since)
        table = add_indicators(history).astype(object)
        table = table.where(table.notna(), None)
        ticker.bars.all().delete()
        DailyBar.objects.bulk_create(
            (
                DailyBar(ticker=ticker, date=day, **row)
                for day, row in zip(table.index, table.to_dict("records"))
            ),
            batch_size=2000,
        )
    return history.index[-1]


def missing_days(ticker: Ticker) -> list[date]:
    """Trading days between the first and last stored bar that have no bar. Yahoo leaves out the Saturday
    sessions held until 1952, which make no difference on a monthly chart."""
    have = set(ticker.bars.values_list("date", flat=True))
    if not have:
        return []
    days = sessions.session_dates(min(have), max(have))
    return [day for day in days if day not in have and day.weekday() != 5]
