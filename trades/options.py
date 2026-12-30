"""Option arithmetic: delta and probability from a quote, and the Rule One worksheet's formulas.
Prices are per share. Pure functions, no data access."""

from math import erf, exp, log, sqrt

RATE = 0.04  # only discounts the premium; delta barely notices it
YEAR = 365


def _normal(x):
    return (1 + erf(x / sqrt(2))) / 2


def _price(forward, strike, years, sigma, is_put):
    spread = sigma * sqrt(years)
    d1 = log(forward / strike) / spread + spread / 2
    call = forward * _normal(d1) - strike * _normal(d1 - spread)
    return exp(-RATE * years) * (call - forward + strike if is_put else call)


def implied_volatility(premium, forward, strike, years, is_put) -> float | None:
    """None when no volatility explains the premium (a stale or crossed quote)."""
    low, high = 0.01, 5.0
    if (
        not _price(forward, strike, years, low, is_put)
        < premium
        < _price(forward, strike, years, high, is_put)
    ):
        return None
    for _ in range(50):
        middle = (low + high) / 2
        if _price(forward, strike, years, middle, is_put) < premium:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def premium(forward, strike, years, sigma, is_put) -> float:
    return _price(forward, strike, years, sigma, is_put)


def delta(forward, strike, years, sigma, is_put) -> float:
    """As a positive number for puts and calls alike, the way the rules state it."""
    spread = sigma * sqrt(years)
    d1 = log(forward / strike) / spread + spread / 2
    return _normal(-d1) if is_put else _normal(d1)


def prob_otm(forward, strike, years, sigma, is_put) -> float:
    spread = sigma * sqrt(years)
    d2 = log(forward / strike) / spread - spread / 2
    return _normal(d2) if is_put else _normal(-d2)


def adjusted_otm(price, strike, days) -> float:
    """How far out of the money, scaled to a 45-day trade."""
    return abs(1 - strike / price) / (days / 45)


def arorc(credit, risk, days) -> float:
    """Annualized return on risk capital."""
    return credit / risk * YEAR / days


def kelly(probability, credit, risk, loss_share) -> float:
    """`loss_share` is the part of the risk capital an average losing trade costs."""
    return probability - (1 - probability) / (credit / (risk * loss_share))


# Fibonacci levels between a swing's high (0) and low (1), with the usual extensions for a price at its edge.
LEVELS = [-0.618, -0.272, 0, 0.236, 0.382, 0.5, 0.618, 0.786, 1, 1.272, 1.618]


def second_floor(price, high, low) -> float | None:
    below = [level for level in (high - part * (high - low) for part in LEVELS) if level < price]
    return below[1] if len(below) > 1 else None


def second_ceiling(price, high, low) -> float | None:
    above = [level for level in (high - part * (high - low) for part in reversed(LEVELS)) if level > price]
    return above[1] if len(above) > 1 else None
