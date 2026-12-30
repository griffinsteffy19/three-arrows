"""Downloads a ticker's whole daily price history from Yahoo."""

from datetime import date

import pandas as pd
import yfinance as yf

COLUMNS = ["open", "high", "low", "close", "volume"]


class PriceError(Exception):
    pass


def fetch_history(symbol: str) -> pd.DataFrame:
    """Every daily bar Yahoo has, as quoted at the time (adjusted for splits, not dividends), indexed by
    date. During market hours the last row is today's unfinished one; the caller drops it."""
    try:
        raw = yf.Ticker(symbol).history(start="1900-01-01", auto_adjust=False, actions=False, timeout=30)
    except Exception as exc:  # yfinance raises many kinds, including its HTTP library's own
        raise PriceError(f"Yahoo download failed for {symbol} ({type(exc).__name__})") from exc
    if raw is None or raw.empty:
        raise PriceError(f"Yahoo returned no prices for {symbol}")
    prices = raw.rename(columns=str.lower)[COLUMNS].dropna()
    prices.index = pd.Index([stamp.date() for stamp in prices.index], name="date")
    return prices[~prices.index.duplicated(keep="last")].sort_index()


def extend(fund: pd.DataFrame, index: pd.DataFrame) -> tuple[pd.DataFrame, date]:
    """Puts the index's days before the fund's first one, scaled to meet the fund's price. Returns the
    joined table and the fund's own first day."""
    shared = fund.index.intersection(index.index)
    if shared.empty:
        raise PriceError("The index and the fund have no days in common")
    scale = fund.at[shared[0], "close"] / index.at[shared[0], "close"]
    earlier = index[index.index < fund.index[0]].copy()
    earlier[["open", "high", "low", "close"]] *= scale
    return pd.concat([earlier, fund]), fund.index[0]
