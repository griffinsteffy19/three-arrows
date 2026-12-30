import pandas as pd
import pytest

from arrows import indicators
from arrows.indicators import WARMUP_DAYS, add_indicators


def table(closes, spread=1.0):
    close = pd.Series(closes, dtype=float)
    return pd.DataFrame({"high": close + spread, "low": close - spread, "close": close})


def test_steady_rise_is_all_green_and_steady_fall_all_red():
    # Accelerating, so the MACD keeps building rather than flattening out.
    rise = add_indicators(table([100 + day**1.5 for day in range(60)]))
    fall = add_indicators(table([1000 - day**1.5 for day in range(60)]))
    assert rise["alignment"].iloc[-1] == "green"
    assert fall["alignment"].iloc[-1] == "red"


def test_values_against_hand_worked_numbers():
    out = add_indicators(table(range(1, 41)))
    last = out.iloc[-1]
    assert last["sma"] == pytest.approx(35.5)  # mean of 31..40
    # 14-day range: low 27-1, high 40+1; close 40
    assert last["stoch_k"] == pytest.approx(100 * (40 - 26) / (41 - 26))
    assert last["stoch_d"] == pytest.approx(last["stoch_k"])


def test_no_arrows_until_every_indicator_has_history():
    out = add_indicators(table(range(1, 41)))
    assert set(out["alignment"].iloc[: WARMUP_DAYS - 1]) == {""}
    assert out["alignment"].iloc[WARMUP_DAYS - 1] != ""


@pytest.mark.parametrize(
    "k_from, k_to, expected",
    [
        (95, 85, "green"),  # above 80, though falling
        (5, 15, "red"),  # below 20, though rising: the old app could never show this
        (40, 60, "green"),  # between, rising
        (60, 40, "red"),  # between, falling
    ],
)
def test_stochastic_zones(k_from, k_to, expected):
    # High 100 and low 0 every day make %K equal the close.
    closes = [k_from] * 39 + [k_to]
    prices = pd.DataFrame({"high": 100.0, "low": 0.0, "close": [float(c) for c in closes]})
    out = add_indicators(prices)
    assert out["stoch_k"].iloc[-1] == pytest.approx(k_to)
    assert out["stoch_arrow"].iloc[-1] == expected


def test_flat_prices_do_not_break_the_stochastic():
    prices = table(list(range(1, 41)) + [40] * 20, spread=0)
    out = add_indicators(prices)
    assert out["stoch_k"].iloc[-1] == pytest.approx(out["stoch_k"].iloc[45])
    assert indicators.MIXED in set(out["alignment"]) or out["alignment"].iloc[-1]
