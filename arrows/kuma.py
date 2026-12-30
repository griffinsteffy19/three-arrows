"""Reports each ticker's stance to its Uptime Kuma push monitor: BUY is "up", SELL is "down".

Kuma notifies when a monitor changes state, so repeating the stance on every heartbeat is quiet and also
retries any push that failed. See docs/uptime-kuma.md."""

import logging

import requests

from .models import GREEN, Ticker
from .signals import current_stance, latest_bar

log = logging.getLogger(__name__)


def send(url: str, label: str, status: str, message: str) -> bool:
    try:
        response = requests.get(url, params={"status": status, "msg": message}, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        # Not the exception text: it contains the URL, which is the monitor's secret.
        log.warning("%s: Uptime Kuma push failed (%s)", label, type(exc).__name__)
        return False
    return True


def push_stance(ticker: Ticker) -> bool | None:
    """None when there is nothing to send (no URL, or no signal yet)."""
    if not ticker.kuma_push_url:
        return None
    stance, bar = current_stance(ticker), latest_bar(ticker)
    if stance is None:
        return None
    message = (
        f"{ticker.symbol} {stance.signal}: all three arrows turned {stance.color} on {stance.since}. "
        f"Close {bar.close:,.2f} on {bar.date}."
    )
    return send(ticker.kuma_push_url, ticker.symbol, "up" if stance.color == GREEN else "down", message)
