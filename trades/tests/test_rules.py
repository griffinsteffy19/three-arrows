from dataclasses import replace
from datetime import date

import pandas as pd
import pytest

from trades import market, options, scan

from .conftest import BOOK

PUT, CALL, BOTH = (BOOK.trades[key] for key in ("put_spread", "call_spread", "both"))


def test_formulas():
    # 2000 -> 1800 is 10% in 30 days; 0.50 on a $10 spread risks 9.50.
    assert options.adjusted_otm(2000, 1800, 30) == pytest.approx(0.15)
    assert options.arorc(0.5, 9.5, 30) == pytest.approx(0.6404, abs=1e-4)
    # An average loss of 40% of 9.50 is 3.80, so R = 0.1316 and Kelly = 0.95 - 0.05 / R.
    assert options.kelly(0.95, 0.5, 9.5, 0.4) == pytest.approx(0.57)


def test_second_floor_and_ceiling():
    # Swing 1000-2000: levels at 1764, 1618, 1500, 1382, 1214.
    assert options.second_floor(1700, 2000, 1000) == pytest.approx(1500)
    assert options.second_ceiling(1700, 2000, 1000) == pytest.approx(2000)
    assert options.second_floor(1010, 2000, 1000) == pytest.approx(728)  # past the low: an extension


def test_volatility_round_trip():
    for is_put, strike in ((True, 2300), (False, 2900)):
        premium = options.premium(2650, strike, 45 / 365, 0.24, is_put)
        assert options.implied_volatility(premium, 2650, strike, 45 / 365, is_put) == pytest.approx(
            0.24, abs=1e-4
        )
        chance = options.prob_otm(2650, strike, 45 / 365, 0.24, is_put)
        assert options.delta(2650, strike, 45 / 365, 0.24, is_put) < 1 - chance + 0.03 and chance > 0.8
    assert options.implied_volatility(0, 2650, 2300, 45 / 365, True) is None


def test_last_trading_days():
    assert market.is_monthly(date(2027, 2, 19)) and not market.is_monthly(date(2027, 2, 26))
    assert market.is_monthly(date(2026, 6, 18))  # that Friday is Juneteenth
    assert market.last_trading_day("^RUT", date(2027, 2, 19)) == date(2027, 2, 18)
    assert market.last_trading_day("^RUT", date(2027, 2, 26)) == date(2027, 2, 26)
    assert market.last_trading_day("KO", date(2027, 2, 19)) == date(2027, 2, 19)


def make_chain(days=30, price=2650.0, sigma=0.24, nickel=0.05):
    strikes = pd.Index(range(1900, 3400, 5), name="strike", dtype=float)
    sides = []
    for is_put in (True, False):
        exact = [options.premium(price, k, days / 365, sigma, is_put) for k in strikes]
        mark = pd.Series([max(round(p / nickel) * nickel, 0.025) for p in exact], strikes)
        sides.append(pd.DataFrame({"mark": mark, "bid": mark - 0.02}))
    return market.price_chain(date(2027, 2, 19), days, price, *sides)


def test_spreads_are_priced_through_the_rounding():
    chain = make_chain(nickel=0.5)
    exact = options.premium(2650, 2400, 30 / 365, 0.24, True) - options.premium(
        2650, 2395, 30 / 365, 0.24, True
    )
    found = {item["legs"]["short_put"]: item for item in scan.spreads(PUT, chain, 2400)}
    assert found[2400]["credit"] == pytest.approx(exact, abs=0.02)
    assert found[2400]["legs"]["long_put"] == 2395


@pytest.mark.parametrize("kind", [PUT, CALL])
def test_the_best_spread(kind):
    chain, level = make_chain(), 2850 if kind is CALL else 2450
    everything = scan.spreads(kind, chain, level)
    good = [item for item in everything if scan.passes(item)]
    found = scan.best(kind, everything)
    assert found in good and found["delta"] <= kind.max_delta and found["arorc"] >= kind.min_arorc
    if kind.target_arorc:
        assert all(abs(found["arorc"] - 0.35) <= abs(item["arorc"] - 0.35) for item in good)
    else:
        assert found["distance"] == max(item["distance"] for item in good)


def test_without_a_qualifying_spread_the_nearest_miss_says_why():
    strict = replace(PUT, min_arorc=5.0)
    found = scan.best(strict, scan.spreads(strict, make_chain(), 2450))
    assert not scan.passes(found)
    assert [item["name"] for item in found["checks"] if item["required"] and not item["ok"]] == ["ARORC"]


def test_a_missed_floor_only_matters_where_required():
    for required in (True, False):
        kind = replace(PUT, level_required=required)
        found = scan.spreads(kind, make_chain(), 1000)
        assert any(scan.passes(item) for item in found) is not required


def test_condor_adds_both_sides_over_one_risk():
    chain = make_chain()
    condor = scan.condors(BOTH, PUT, CALL, chain, 2450, 2850)[0]
    put, call = (
        scan.best(PUT, scan.spreads(PUT, chain, 2450)),
        scan.best(CALL, scan.spreads(CALL, chain, 2850)),
    )
    assert condor["credit"] == pytest.approx(put["credit"] + call["credit"], abs=0.011)
    assert condor["legs"] == put["legs"] | call["legs"]


def test_zones():
    assert [BOOK.zone(price, 100)[0] for price in (70, 71)] == [1, 2]
