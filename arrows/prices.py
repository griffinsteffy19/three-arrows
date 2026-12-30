"""Downloads a ticker's whole daily price history from Yahoo."""

import pandas as pd
import yfinance as yf

COLUMNS = ["open", "high", "low", "close", "volume"]


class PriceError(Exception):
    pass


def fetch_history(symbol: str) -> pd.DataFrame:
    """Every daily bar Yahoo has, dividend- and split-adjusted, indexed by date. During market hours the
    last row is today's unfinished one; the caller drops it."""
    try:
        raw = yf.Ticker(symbol).history(start="1950-01-01", auto_adjust=True, actions=False, timeout=30)
    except Exception as exc:  # yfinance raises many kinds, including its HTTP library's own
        raise PriceError(f"Yahoo download failed ({type(exc).__name__})") from exc
    if raw is None or raw.empty:
        raise PriceError("Yahoo returned no prices")
    prices = raw.rename(columns=str.lower)[COLUMNS].dropna()
    prices.index = pd.Index([stamp.date() for stamp in prices.index], name="date")
    return prices[~prices.index.duplicated(keep="last")].sort_index()
