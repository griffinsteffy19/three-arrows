"""Reports each ticker's stance to its Uptime Kuma push monitor: BUY is "up", SELL is "down".

Kuma notifies when a monitor changes state, so repeating the stance on every heartbeat is quiet and also
retries any push that failed. See docs/uptime-kuma.md."""

import logging

import requests

from .models import GREEN, Ticker
from .signals import latest_bar, stance_changes

log = logging.getLogger(__name__)


def send(ticker: Ticker, status: str, message: str) -> bool:
    try:
        response = requests.get(ticker.kuma_push_url, params={"status": status, "msg": message}, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        # Not the exception text: it contains the URL, which is the monitor's secret.
        log.warning("%s: Uptime Kuma push failed (%s)", ticker.symbol, type(exc).__name__)
        return False
    return True


def push_stance(ticker: Ticker) -> bool | None:
    """None when there is nothing to send (no URL, or no signal yet)."""
    if not ticker.kuma_push_url:
        return None
    changes = stance_changes(ticker)
    if not changes:
        return None
    stance, bar = changes[-1], latest_bar(ticker)
    message = (
        f"{ticker.symbol} {stance.signal}: all three arrows turned {stance.color} on {stance.since}. "
        f"Close {bar.close:,.2f} on {bar.date}."
    )
    return send(ticker, "up" if stance.color == GREEN else "down", message)
