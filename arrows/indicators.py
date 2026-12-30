"""The three arrows, read off a monthly chart (docs/strategy.md). Pure functions over a daily price table,
oldest row first.

Each day's row holds what the monthly chart showed at that day's close: finished months, plus the current
month so far as its last bar. On a month's final day that is simply the finished monthly bar."""

import numpy as np
import pandas as pd

from .models import GREEN, MIXED, RED

SMA_MONTHS = 10
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 8, 17, 9
STOCH_MONTHS, STOCH_SMOOTH = 14, 3
OVERBOUGHT, OVERSOLD = 80, 20
# The MACD signal line is an average of an average, so it needs the longest run-up.
WARMUP_MONTHS = MACD_SLOW + MACD_SIGNAL - 1


def _ema(values, span):
    return values.ewm(span=span, adjust=False).mean()


def _ema_step(previous, value, span):
    return previous + (value - previous) * 2 / (span + 1)


def add_indicators(prices: pd.DataFrame) -> pd.DataFrame:
    """Returns `prices` (high, low, close columns, indexed by date) with indicator, arrow and alignment
    columns added."""
    out = prices.copy()
    close = out["close"]
    month = pd.PeriodIndex(pd.to_datetime(out.index), freq="M")
    months = out.groupby(month).agg({"high": "max", "low": "min", "close": "last"})
    position = months.index.get_indexer(month)

    def before(series, back=1):
        """The monthly value `back` months before each day's own month."""
        return pd.Series(series.shift(back).to_numpy()[position], index=out.index)

    out["sma"] = (before(months["close"].rolling(SMA_MONTHS - 1).sum()) + close) / SMA_MONTHS

    fast, slow = _ema(months["close"], MACD_FAST), _ema(months["close"], MACD_SLOW)
    signal = _ema(fast - slow, MACD_SIGNAL)
    macd = _ema_step(before(fast), close, MACD_FAST) - _ema_step(before(slow), close, MACD_SLOW)
    out["macd_hist"] = macd - _ema_step(before(signal), macd, MACD_SIGNAL)

    # A range with no movement has nothing to measure against: keep the previous reading.
    lowest = months["low"].rolling(STOCH_MONTHS).min()
    spread = months["high"].rolling(STOCH_MONTHS).max() - lowest
    raw = (100 * (months["close"] - lowest) / spread.where(spread > 0)).ffill()
    low_so_far = out["low"].groupby(month).cummin()
    high_so_far = out["high"].groupby(month).cummax()
    lowest = np.fmin(before(months["low"].rolling(STOCH_MONTHS - 1).min()), low_so_far)
    spread = np.fmax(before(months["high"].rolling(STOCH_MONTHS - 1).max()), high_so_far) - lowest
    raw_today = (100 * (close - lowest) / spread.where(spread > 0)).fillna(before(raw))
    out["stoch_k"] = (before(raw.rolling(STOCH_SMOOTH - 1).sum()) + raw_today) / STOCH_SMOOTH
    k, k_last_month = out["stoch_k"], before(raw.rolling(STOCH_SMOOTH).mean())

    sma_green, macd_green = close > out["sma"], out["macd_hist"] > 0
    # Between 20 and 80 the stochastic follows the other two; if they disagree, its own direction decides.
    follows = np.where(sma_green == macd_green, sma_green, k > k_last_month)
    stoch_green = pd.Series(np.select([k > OVERBOUGHT, k < OVERSOLD], [True, False], follows), out.index)

    greens = {"sma_arrow": sma_green, "macd_arrow": macd_green, "stoch_arrow": stoch_green.astype(bool)}
    ready = position >= WARMUP_MONTHS - 1
    for name, green in greens.items():
        out[name] = np.where(ready, np.where(green, GREEN, RED), "")
    count = sum(green.astype(int) for green in greens.values())
    out["alignment"] = np.where(ready, np.select([count == 3, count == 0], [GREEN, RED], MIXED), "")
    return out
