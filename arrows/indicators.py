"""The three indicators and their arrows (docs/strategy.md). Pure functions over a price table, oldest row first."""

import numpy as np
import pandas as pd

from .models import GREEN, MIXED, RED

SMA_DAYS = 10
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 8, 17, 9
STOCH_DAYS, STOCH_SMOOTH = 14, 5
OVERBOUGHT, OVERSOLD = 80, 20
# The MACD signal line is an average of an average, so it needs the longest run-up.
WARMUP_DAYS = MACD_SLOW + MACD_SIGNAL - 1


def add_indicators(prices: pd.DataFrame) -> pd.DataFrame:
    """Returns `prices` (high, low, close columns) with indicator, arrow and alignment columns added."""
    out = prices.copy()
    close = out["close"]

    out["sma"] = close.rolling(SMA_DAYS).mean()

    out["macd"] = close.ewm(span=MACD_FAST).mean() - close.ewm(span=MACD_SLOW).mean()
    out["macd_signal"] = out["macd"].ewm(span=MACD_SIGNAL).mean()

    lowest = out["low"].rolling(STOCH_DAYS).min()
    spread = out["high"].rolling(STOCH_DAYS).max() - lowest
    # A perfectly flat fortnight has no range to measure against: keep the previous reading.
    out["stoch_k"] = (100 * (close - lowest) / spread.where(spread > 0)).ffill()
    out["stoch_d"] = out["stoch_k"].rolling(STOCH_SMOOTH).mean()

    k, d = out["stoch_k"], out["stoch_d"]
    greens = {
        "sma_arrow": close > out["sma"],
        # Momentum above zero and still building.
        "macd_arrow": (out["macd"] > 0) & (out["macd"] > out["macd_signal"]),
        # Above 80 is green and below 20 is red whatever the direction; in between, the trend decides.
        "stoch_arrow": (k > OVERBOUGHT) | ((k >= OVERSOLD) & (k > d)),
    }
    ready = pd.Series(np.arange(len(out)) >= WARMUP_DAYS - 1, index=out.index) & d.notna()
    for name, green in greens.items():
        out[name] = np.where(ready, np.where(green, GREEN, RED), "")
    count = sum(green.astype(int) for green in greens.values())
    out["alignment"] = np.where(ready, np.select([count == 3, count == 0], [GREEN, RED], MIXED), "")
    return out
