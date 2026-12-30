"""The worker's schedule. Nothing in the app needs a button."""

from huey.contrib.djhuey import db_periodic_task, db_task, on_startup

from huey import crontab

from . import health, kuma
from .models import Ticker
from .refresh import is_due, refresh


@db_periodic_task(crontab(minute="*/15"))
def update_prices():
    """Runs all day but only downloads when a finished session is missing (refresh.is_due). That one rule
    covers the daily update, retries, holidays, early closes, new tickers and catching up after downtime.

    No huey lock_task here: a worker stopped mid-update would leave the lock behind and block every later
    update. The worker runs one task at a time, and refresh.py locks the ticker's row while it writes."""
    for ticker in Ticker.objects.filter(is_active=True):
        if is_due(ticker):
            refresh(ticker)
            kuma.push_stance(ticker)


@db_periodic_task(crontab(minute="*/5"))
def heartbeat():
    health.beat()
    for ticker in Ticker.objects.filter(is_active=True):
        kuma.push_stance(ticker)


@db_task()
def start_up():
    health.beat()
    update_prices.call_local()


@on_startup()
def queue_start_up():
    start_up()
