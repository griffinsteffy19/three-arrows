"""Whether the app is doing its job, for the status page and /healthz/full/."""

from datetime import datetime, timedelta

from django.utils import timezone

from trades import watch

from . import sessions
from .models import Ticker, WorkerHeartbeat

WORKER_SILENT = timedelta(minutes=20)
# How long after a day's price should be out before its absence is a problem.
PRICES_LATE = timedelta(hours=6)


def beat():
    WorkerHeartbeat.objects.update_or_create(pk=1, defaults={"beat_at": timezone.now()})


def problems(now: datetime | None = None) -> list[str]:
    now = now or timezone.now()
    found = []
    heartbeat = WorkerHeartbeat.objects.filter(pk=1).first()
    if heartbeat is None:
        found.append("The worker has never run")
    elif now - heartbeat.beat_at > WORKER_SILENT:
        found.append("The worker has stopped")

    overdue = [day for day, ready in sessions.finished_sessions(now) if now - ready > PRICES_LATE]
    for ticker in Ticker.objects.filter(is_active=True):
        newest = ticker.bars.order_by("-date").values_list("date", flat=True).first()
        if newest is None:
            found.append(f"{ticker.symbol} has no prices")
        elif overdue and newest < overdue[-1]:
            found.append(f"{ticker.symbol} prices stop at {newest}")
    return found + watch.problems(now)
