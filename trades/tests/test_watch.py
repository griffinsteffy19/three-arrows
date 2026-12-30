from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest
import requests

from trades import alerts, market, watch
from trades.models import Company, Monitor, Position

from .test_rules import make_chain

URL = "https://kuma.example.com/api/push/secret-token"
MIDDAY = datetime(2027, 1, 20, 17, 0, tzinfo=timezone.utc)  # a Wednesday, 30 days before expiry


@pytest.fixture
def pushes(monkeypatch, rulebook):
    sent = []

    class Response:
        def raise_for_status(self):
            pass

    def get(url, params, timeout):
        sent.append((params["status"], params["msg"]))
        return Response()

    monkeypatch.setattr(requests, "get", get)
    Monitor.objects.update(kuma_push_url=URL)
    return sent


@pytest.fixture
def prices(monkeypatch):
    """Set prices["KO"] to what the next quote returns."""
    table = {}

    def quote(symbol, full=False):
        if symbol not in table:
            raise market.MarketError("down")
        return market.Quote(table[symbol], table[symbol], False, 0, 0)

    monkeypatch.setattr(market, "quote", quote)
    return table


def check(company, prices, price):
    prices[company.symbol] = price
    watch.check_company(company)
    alerts.push_all()


def company_pushes(pushes):
    return [push for push in pushes if "Open trades" not in push[1]]


def test_company_alerts(pushes, prices):
    ko = Company.objects.create(symbol="KO", name="Coca-Cola", floor=60, ceiling=80, sticker_price=100)
    check(ko, prices, 70)
    assert company_pushes(pushes)[-1] == ("up", "Every company is inside its limits. Watching 1")
    check(ko, prices, 59.4)
    assert company_pushes(pushes)[-1] == (
        "down",
        "KO (Coca-Cola) 59.40 is below your floor of 60.00 (1.0%). Cheap: 59% of the 100.00 sticker",
    )
    check(ko, prices, 60.5)  # back over, but not by enough to stop hovering
    assert company_pushes(pushes)[-1][0] == "down"
    check(ko, prices, 61.5)
    assert company_pushes(pushes)[-1][0] == "up"
    check(ko, prices, 80)
    assert "above your ceiling of 80.00" in company_pushes(pushes)[-1][1]


def test_a_second_alert_is_heard_while_the_first_stands(pushes, prices):
    ko, pep = (Company.objects.create(symbol=symbol, floor=60) for symbol in ("KO", "PEP"))
    check(ko, prices, 50)
    check(pep, prices, 70)
    before = len(company_pushes(pushes))
    check(pep, prices, 55)
    states = company_pushes(pushes)[before:]
    assert [state for state, _ in states] == ["up", "down"]
    assert states[-1][1].startswith("PEP 55.00") and "KO 50.00" in states[-1][1]
    alerts.push_all()
    assert company_pushes(pushes)[-1][0] == "down" and len(company_pushes(pushes)) == before + 3


def test_a_failed_push_is_tried_again(pushes, prices, monkeypatch):
    ko = Company.objects.create(symbol="KO", floor=60)
    working = requests.get

    def refuse(*args, **kwargs):
        raise requests.ConnectionError

    monkeypatch.setattr(requests, "get", refuse)
    check(ko, prices, 50)
    assert Monitor.objects.get(key="companies").reported == []
    monkeypatch.setattr(requests, "get", working)
    alerts.push_all()
    assert company_pushes(pushes)[-1][0] == "down"


def spread(**values):
    values = {"short_put": 2300, "long_put": 2295, "credit": 0.3} | values
    return Position.objects.create(kind="put_spread", symbol="^RUT", expiry=date(2027, 2, 19), **values)


def test_an_exit_is_raised_and_kept(pushes, monkeypatch):
    position = spread()
    monkeypatch.setattr(market, "chain", lambda *args: make_chain(price=2650))
    watch.check_position(position, MIDDAY)
    assert position.alert == "" and position.delta < 0.15 and position.profit is not None
    monkeypatch.setattr(market, "chain", lambda *args: make_chain(price=2300))
    watch.check_position(position, MIDDAY)
    assert position.alert.startswith("EXIT, delta 0.4") and "reached 0.45" in position.alert
    monkeypatch.setattr(market, "chain", lambda *args: make_chain(price=2650))
    watch.check_position(position, MIDDAY)
    assert position.alert.startswith("EXIT")


def test_exits_by_delta_and_by_probability(rulebook):
    def reason(kind, delta, prob=0.9):
        position = Position(kind=kind, symbol="^RUT", expiry=date(2027, 2, 19))
        position.price, position.delta, position.prob_otm, position.cost_to_close = 2650, delta, prob, 1.0
        return watch.exit_reason(position, MIDDAY.date())

    assert reason("put_spread", 0.44, 0.49) == "" and "0.45" in reason("put_spread", 0.45)
    assert "49%, under 50%" in reason("call_spread", 0.44, 0.49)


def test_the_last_day_rule(rulebook):
    position = Position(
        kind="put_spread", symbol="^RUT", expiry=date(2027, 2, 19), short_put=2300, long_put=2295
    )
    position.price, position.delta, position.prob_otm, position.cost_to_close = 2320, 0.1, 0.9, 0.5
    assert watch.exit_reason(position, date(2027, 2, 17)) == ""
    assert "within 1%" in watch.exit_reason(position, date(2027, 2, 18))
    position.price = 2330
    assert watch.exit_reason(position, date(2027, 2, 18)) == ""


def test_the_hedge_exits_on_a_vix_spike(prices, rulebook):
    position = Position(
        kind="crash_put", symbol="^SPX", expiry=date(2028, 12, 15), long_put=5500, credit=-168
    )
    position.price, position.cost_to_close, position.opened_on = 6000, -900, date(2027, 1, 4)
    prices["^VIX"] = 49.9
    assert watch.exit_reason(position, MIDDAY.date()) == ""
    prices["^VIX"] = 50
    assert "VIX reached 50.0" in watch.exit_reason(position, MIDDAY.date())


def test_company_trades_say_what_happens_next(rulebook):
    position = Position(
        kind="strangle", symbol="KO", expiry=date(2027, 2, 19), short_put=60, short_call=80, credit=2
    )
    for price, words in (
        (55, "buy at 60. Then sell calls"),
        (85, "sell at 80. Then sell a put"),
        (70, "worthless"),
    ):
        position.price = price
        assert watch.exit_reason(position, date(2027, 2, 18)) == ""
        assert words in watch.exit_reason(position, date(2027, 2, 19))


def test_checks_that_stop_are_a_problem_but_name_nothing(rulebook):
    spread()
    Company.objects.create(symbol="KO", floor=60)
    opened = datetime(2027, 1, 20, 14, 30, tzinfo=timezone.utc)
    assert watch.problems(opened + timedelta(minutes=30)) == []
    found = watch.problems(MIDDAY)
    assert found == [
        "1 of 1 companies not checked in the last hour",
        "1 of 1 open trades not checked in the last hour",
    ]
    assert watch.problems(datetime(2027, 1, 23, 17, 0, tzinfo=timezone.utc)) == []  # a Saturday


def test_one_failing_check_does_not_stop_the_rest(prices, db):
    Company.objects.create(symbol="AAA", floor=60)
    ko = Company.objects.create(symbol="KO", floor=60)
    prices["KO"] = 70
    watch.check_all()
    ko.refresh_from_db()
    assert ko.price == 70


def test_an_unforeseen_error_leaves_the_others_watched(prices, db, monkeypatch):
    for symbol in ("AAA", "KO"):
        Company.objects.create(symbol=symbol, floor=60)
        prices[symbol] = 70
    working = watch.check_company
    monkeypatch.setattr(
        watch, "check_company", lambda c, now: 1 / 0 if c.symbol == "AAA" else working(c, now)
    )
    watch.check_all()
    assert Company.objects.get(symbol="KO").price == 70


def test_a_chain_with_only_one_side(monkeypatch):
    contract = {"contractSymbol": "KO270219P00060000", "strike": 60.0, "bid": 1.0, "ask": 1.1}
    raw = SimpleNamespace(
        puts=pd.DataFrame([contract]),
        calls=pd.DataFrame([], columns=list(contract), dtype=float),
        underlying={"regularMarketPrice": 62.0},
    )
    monkeypatch.setattr(market, "_ask", lambda symbol, what: raw)
    chain = market.chain("KO", date(2027, 2, 19), MIDDAY)
    assert chain.calls.empty and 0 < chain.puts.at[60, "delta"] < 0.5
