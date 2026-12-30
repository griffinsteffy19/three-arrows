"""Reads signals from stored bars. A ticker's *stance* is its last full alignment: all green (BUY) holds
through mixed days until all three arrows turn red (SELL), and the other way around."""

from dataclasses import dataclass
from datetime import date

from .models import GREEN, RED, SIGNAL_NAMES, DailyBar, Ticker


@dataclass
class Stance:
    color: str
    since: date
    close: float  # on the day it started

    @property
    def signal(self):
        return SIGNAL_NAMES[self.color]


def stance_changes(ticker: Ticker) -> list[Stance]:
    """Every change of stance, oldest first."""
    changes: list[Stance] = []
    aligned = ticker.bars.filter(alignment__in=[GREEN, RED]).order_by("date")
    for day, color, close in aligned.values_list("date", "alignment", "close"):
        if not changes or changes[-1].color != color:
            changes.append(Stance(color, day, close))
    return changes


def latest_bar(ticker: Ticker) -> DailyBar | None:
    return ticker.bars.order_by("-date").first()
