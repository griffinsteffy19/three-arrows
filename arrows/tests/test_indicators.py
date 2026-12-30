from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from arrows.indicators import WARMUP_MONTHS, add_indicators
from arrows.prices import PriceError, extend

from .conftest import history


@pytest.fixture(scope="module")
def dow():
    """The Dow's monthly bars. The expected values below were read off a thinkorswim chart."""
    table = pd.read_csv(Path(__file__).parent / "dow_monthly.csv", parse_dates=["date"])
    table.index = table.pop("date").dt.date
    return add_indicators(table)


def test_values_match_the_reference_chart(dow):
    march = dow.loc[date(2011, 3, 31)]
    assert march["sma"] == pytest.approx(11118.27, abs=0.02)
    assert march["macd_hist"] == pytest.approx(229.08, abs=0.02)
    assert march["stoch_k"] == pytest.approx(95.38, abs=0.01)
    unfinished = dow.loc[date(2020, 7, 24)]
    assert unfinished["macd_hist"] == pytest.approx(-198.53, abs=0.02)
    assert unfinished["stoch_k"] == pytest.approx(67.59, abs=0.01)


def test_the_2008_crash_was_one_sell_and_one_buy(dow):
    full = dow.loc[date(2007, 12, 1) : date(2009, 12, 31), "alignment"]
    full = full[full != "mixed"]
    turns = full[full != full.shift()]
    assert list(turns.items()) == [(date(2007, 12, 31), "red"), (date(2009, 7, 31), "green")]


def test_each_day_reads_the_chart_as_it_stood(dow):
    """A day's row must not change once later days arrive."""
    days = history(start=date(2020, 1, 1), end=date(2024, 6, 28), step=0.3)
    days["close"] += pd.Series(range(len(days)), days.index).mod(37) * 3
    whole = add_indicators(days)
    for cut in (700, 811, 1000):
        partial = add_indicators(days.iloc[:cut])
        pd.testing.assert_series_equal(partial.iloc[-1], whole.iloc[cut - 1])


def test_no_arrows_until_every_indicator_has_history():
    out = add_indicators(history(start=date(2020, 1, 1), end=date(2023, 12, 29)))
    months = pd.PeriodIndex(pd.to_datetime(out.index), freq="M")
    ready = months >= months[0] + WARMUP_MONTHS - 1
    assert set(out["alignment"][~ready]) == {""}
    assert "" not in set(out["alignment"][ready])


@pytest.mark.parametrize(
    "closes, expected",
    [([100 + n**1.5 for n in range(60)], "green"), ([1000 - n**1.5 for n in range(60)], "red")],
)
def test_steady_trends(closes, expected):
    out = add_indicators(monthly(closes))
    assert out["alignment"].iloc[-1] == expected


def monthly(closes, high=None, low=None):
    close = pd.Series(
        closes,
        dtype=float,
        index=pd.period_range("2010-01", periods=len(closes), freq="M").to_timestamp().date,
    )
    return pd.DataFrame(
        {
            "high": close + 1 if high is None else high,
            "low": close - 1 if low is None else low,
            "close": close,
        }
    )


def test_an_extreme_stochastic_overrules_the_other_two():
    # A crash from the top of the range, then a bounce: above its average again, but still near the low.
    out = add_indicators(monthly([100] * 30 + [20, 5] + [5] * 12 + [8, 12, 16], high=100.0, low=0.0))
    last = out.iloc[-1]
    assert last["sma_arrow"] == last["macd_arrow"] == "green"
    assert last["stoch_k"] < 20 and last["stoch_arrow"] == "red" and last["alignment"] == "mixed"


def test_flat_prices_do_not_break_the_stochastic():
    out = add_indicators(
        monthly([*range(1, 41), *[40] * 20], high=None, low=None).assign(
            high=lambda t: t["close"], low=lambda t: t["close"]
        )
    )
    assert out["stoch_k"].iloc[-1] == pytest.approx(100)


def test_the_index_is_scaled_to_meet_the_fund():
    index = history(start=date(2026, 1, 2)) * 10
    fund = history(start=date(2026, 6, 1))
    fund.loc[:, "close"] = index["close"].reindex(fund.index) / 10
    joined, own_since = extend(fund, index)
    assert own_since == fund.index[0] and joined.index[0] == index.index[0]
    assert joined["close"].iloc[0] == pytest.approx(index["close"].iloc[0] / 10)
    assert joined.index.is_unique and len(joined) == len(index)
    with pytest.raises(PriceError):
        extend(fund, index.iloc[:5])
