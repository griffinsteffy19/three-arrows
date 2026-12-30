from datetime import date

import pytest

from trades.models import Candidate, Company, Position

from .conftest import BOOK


@pytest.fixture
def owner(client, django_user_model, rulebook):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x"))
    return client


@pytest.mark.django_db
def test_trades_and_companies_need_a_login(client):
    company = Company.objects.create(symbol="KO")
    for path in (
        "/trades/",
        "/trades/add/put_spread/",
        "/companies/",
        "/companies/add/",
        f"/companies/{company.pk}/",
    ):
        assert client.get(path).status_code == 302
    assert client.post(f"/companies/{company.pk}/remove/").status_code == 302 and Company.objects.exists()


SPREAD = {"symbol": "^RUT", "expiry": "2027-02-19", "short_put": 2300, "long_put": 2290, "money": 0.4,
          "contracts": 2, "opened_on": "2027-01-15"}  # fmt: skip


def test_a_trade_from_start_to_finish(owner):
    assert owner.post("/trades/add/put_spread/", SPREAD).status_code == 302
    position = Position.objects.get()
    assert (
        position.risk == pytest.approx(1920)
        and str(position) == "Example put spread RUT 2300/2290, Feb 19 2027"
    )
    assert owner.get("/trades/").status_code == 200
    assert owner.post(f"/trades/{position.pk}/", SPREAD | {"money": 0.5}).status_code == 302
    assert (
        owner.post(f"/trades/{position.pk}/close/", {"closed_on": "2027-02-01", "money": 0.1}).status_code
        == 302
    )
    position.refresh_from_db()
    assert position.profit == pytest.approx(80)
    assert b"Closed" in owner.get("/trades/").content


def test_bought_options_are_stored_as_money_out(owner):
    trade = {
        "symbol": "^SPX",
        "expiry": "2028-12-15",
        "long_put": 505,
        "money": 23.7,
        "contracts": 1,
        "opened_on": "2027-01-15",
    }
    owner.post("/trades/add/crash_put/", trade)
    position = Position.objects.get()
    owner.post(f"/trades/{position.pk}/close/", {"closed_on": "2027-06-01", "money": 60})
    position.refresh_from_db()
    assert position.credit == -23.7 and position.profit == pytest.approx(3630)


@pytest.mark.parametrize("wrong", [{"long_put": 2310}, {"money": 10}, {"short_put": ""}])
def test_impossible_spreads_are_refused(owner, wrong):
    assert owner.post("/trades/add/put_spread/", SPREAD | wrong).status_code == 200
    assert not Position.objects.exists()


def test_every_kind_has_a_form_and_a_candidate_fills_it_in(owner):
    for kind in BOOK.trades:
        assert owner.get(f"/trades/add/{kind}/").status_code == 200
    assert owner.get("/trades/add/nonsense/").status_code == 404
    data = {
        "expiry": "2027-02-19",
        "days": 30,
        "legs": {"short_put": 2300.0, "long_put": 2295.0},
        "credit": 0.3,
        "checks": [],
        "facts": [],
    }
    found = Candidate.objects.create(kind="put_spread", symbol="^RUT", qualifies=True, data=data)
    assert b'value="2300.0"' in owner.get(f"/trades/add/put_spread/?from={found.pk}").content
    assert b"RUT 2300/2295, Feb 19 2027" in owner.get("/trades/").content


def test_companies(owner):
    owner.post(
        "/companies/add/",
        {"symbol": "ko", "floor": 60, "ceiling": 80, "sticker_price": 100, "is_active": "on"},
    )
    company = Company.objects.get()
    assert company.symbol == "KO" and company.target == 60
    assert owner.post("/companies/add/", {"symbol": "PEP", "floor": 90, "ceiling": 80}).status_code == 200
    Company.objects.update(price=59, outside="below", outside_since=date(2027, 1, 4))
    page = owner.get("/companies/").content
    assert b"Below since Jan 4" in page and b"cheap" in page
    owner.post(f"/companies/{company.pk}/remove/")
    assert not Company.objects.exists()


def test_the_overview_shows_what_needs_you(owner):
    assert b"Nothing needs you" in owner.get("/").content
    values = {"expiry": date(2099, 2, 20), "short_put": 2300, "long_put": 2295, "credit": 0.3}
    Position.objects.create(kind="put_spread", symbol="^RUT", alert="EXIT, delta 0.46", **values)
    Position.objects.create(kind="put_spread", symbol="^RUT", **values | {"expiry": date(2026, 2, 20)})
    Company.objects.create(symbol="KO", floor=60, ceiling=100, price=59, outside="below")
    Company.objects.create(symbol="PEP", floor=60, ceiling=200, price=80)
    page = owner.get("/").content.decode()
    for words in ("EXIT, delta 0.46", "Close it to record", "KO 59.00 is below your floor", "25% from floor"):
        assert words in page


@pytest.mark.django_db
def test_the_overview_hides_trades_and_companies_from_strangers(client, rulebook):
    Company.objects.create(symbol="KO", floor=60, price=59, outside="below")
    Position.objects.create(
        kind="put_spread",
        symbol="^RUT",
        expiry=date(2099, 2, 20),
        short_put=2300,
        long_put=2295,
        credit=0.3,
        alert="EXIT",
    )
    page = client.get("/").content
    assert b"Sign in" in page and b"KO" not in page and b"RUT" not in page and b"EXIT" not in page
