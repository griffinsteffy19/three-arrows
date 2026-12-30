"""Live prices and option chains from Yahoo, which runs up to 15 minutes behind."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import yfinance as yf
from django.utils import timezone

from arrows import sessions

from . import options


class MarketError(Exception):
    pass


@dataclass
class Quote:
    price: float
    day_high: float
    record: bool  # the day's high is the highest ever
    swing_high: float  # over the last six months
    swing_low: float


@dataclass
class Chain:
    """`puts` and `calls` are indexed by strike: mark, bid, delta, prob_otm and fair. Quotes are rounded to
    the nickel or more, which on a $5 spread swings the return wildly from one strike to the next. `fair` is
    the premium on a smooth volatility curve through all of them; where none fits, it is the mark."""

    expiry: date
    days: int
    price: float
    puts: pd.DataFrame
    calls: pd.DataFrame


def _ask(symbol, what):
    try:
        return what(yf.Ticker(symbol))
    except Exception as exc:  # yfinance raises many kinds, including its HTTP library's own
        raise MarketError(f"Yahoo download failed for {symbol} ({type(exc).__name__})") from exc


def quote(symbol: str, full: bool = False) -> Quote:
    """`full` reads the whole history, which `record` needs."""
    bars = _ask(
        symbol, lambda t: t.history(period="max" if full else "6mo", auto_adjust=False, actions=False)
    )
    if bars is None or bars.empty:
        raise MarketError(f"Yahoo returned no price for {symbol}")
    bars = bars.dropna(subset=["High", "Low", "Close"])
    swing = bars[bars.index >= bars.index[-1] - pd.DateOffset(months=6)]
    last = bars.iloc[-1]
    return Quote(
        price=float(last["Close"]),
        day_high=float(last["High"]),
        record=bool(full and last["High"] >= bars["High"].max()),
        swing_high=float(swing["High"].max()),
        swing_low=float(swing["Low"].min()),
    )


def expiries(symbol: str) -> list[date]:
    return [date.fromisoformat(day) for day in _ask(symbol, lambda t: t.options)]


def is_monthly(day: date) -> bool:
    """The third Friday, or the Thursday before when that Friday is a holiday."""
    first = day.replace(day=1)
    friday = first + timedelta(days=(4 - first.weekday()) % 7 + 14)
    return day == (sessions.session_dates(friday - timedelta(days=4), friday) or [friday])[-1]


def last_trading_day(symbol: str, expiry: date) -> date:
    """Monthly index options stop trading the day before they expire; everything else trades to the end."""
    end = expiry - timedelta(days=1) if symbol.startswith("^") and is_monthly(expiry) else expiry
    return (sessions.session_dates(end - timedelta(days=7), end) or [end])[-1]


def _side(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """The usable quotes. An index's monthly and weekly contracts can share a date and a strike but are
    different contracts; the monthly ones win."""
    if raw.empty:  # Yahoo sometimes lists only puts or only calls
        return pd.DataFrame({"mark": [], "bid": []}, index=pd.Index([], name="strike"), dtype=float)
    roots = raw["contractSymbol"].str.extract(r"^([A-Z]+)")[0]
    if symbol.startswith("^") and (roots == symbol[1:]).any():
        raw = raw[roots == symbol[1:]]
    raw = raw[(raw["ask"] > 0) & (raw["bid"] >= 0) & (raw["ask"] >= raw["bid"])]
    raw = raw.drop_duplicates("strike").set_index("strike").sort_index()
    return pd.DataFrame({"mark": (raw["bid"] + raw["ask"]) / 2, "bid": raw["bid"]})


def chain(symbol: str, expiry: date, now: datetime | None = None) -> Chain:
    raw = _ask(symbol, lambda t: t.option_chain(expiry.isoformat()))
    price = raw.underlying.get("regularMarketPrice")
    if not price:
        raise MarketError(f"Yahoo returned no price for {symbol}")
    puts, calls = _side(raw.puts, symbol), _side(raw.calls, symbol)
    days = (expiry - timezone.localdate(now)).days
    return price_chain(expiry, days, float(price), puts, calls)


def price_chain(expiry, days, price, puts, calls) -> Chain:
    """Adds delta and prob_otm. The forward price comes from put-call parity near the money, so dividends
    and interest are the market's own."""
    years = max(days, 0.5) / options.YEAR
    near = puts.join(calls, how="inner", suffixes=("_p", "_c"))
    near = near[(near["bid_p"] > 0) & (near["bid_c"] > 0) & (abs(near.index / price - 1) < 0.05)]
    if len(near) and days > 0:
        carried = near.index + np.exp(options.RATE * years) * (near["mark_c"] - near["mark_p"])
        forward = float(np.median(carried))
    else:
        forward = price
    for side, is_put in ((puts, True), (calls, False)):
        _add_greeks(side, forward, years, is_put)
    return Chain(expiry, days, price, puts, calls)


def _add_greeks(side, forward, years, is_put):
    volatility = pd.Series(
        [
            options.implied_volatility(mark, forward, strike, years, is_put)
            for strike, mark in side["mark"].items()
        ],
        side.index,
        float,
    )
    known = volatility.dropna()
    side["delta"] = pd.Series(
        {strike: options.delta(forward, strike, years, sigma, is_put) for strike, sigma in known.items()},
        dtype=float,
    )
    side["prob_otm"] = pd.Series(
        {strike: options.prob_otm(forward, strike, years, sigma, is_put) for strike, sigma in known.items()},
        dtype=float,
    )
    side["fair"] = side["mark"]
    wing = known[side["delta"].reindex(known.index).between(0.02, 0.45)]
    if len(wing) >= 10:
        curve = np.polyfit(np.log(wing.index / forward), wing, 3)
        for strike in wing.index:
            sigma = max(float(np.polyval(curve, np.log(strike / forward))), 0.01)
            side.loc[strike, "fair"] = options.premium(forward, strike, years, sigma, is_put)
