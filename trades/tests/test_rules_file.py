import json
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from arrows.models import Ticker
from trades import rules
from trades.models import Candidate, Company, Position, RulesFile, book, install


@pytest.fixture
def upload(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x"))

    def send(content):
        body = content if isinstance(content, bytes) else json.dumps(content).encode()
        return client.post("/rules/", {"file": SimpleUploadedFile("mine.json", body)})

    send.client = client
    return send


def test_upload_and_download(upload, example):
    assert b"No trade rules yet" in upload.client.get("/trades/").content
    Candidate.objects.create(kind="old", symbol="^RUT", qualifies=False, data={})
    assert upload(example).status_code == 302
    assert len(book().trades) == 7 and not Candidate.objects.exists()
    assert Company.objects.get().floor == 50
    assert Ticker.objects.get(symbol="SPY").index_symbol == "^GSPC" and Ticker.objects.count() == 5
    assert b"mine.json" in upload.client.get("/rules/").content
    assert upload.client.get("/rules/download/").json() == example


def test_what_the_file_leaves_out_is_kept(db, example):
    install(example, "a")
    Company.objects.update(floor=61)
    Ticker.objects.update(kuma_push_url="https://kuma.example.com/api/push/x")
    install({"companies": [{"symbol": "KO", "ceiling": 90}], "tickers": [{"symbol": "SPY"}]}, "b")
    company, spy = Company.objects.get(), Ticker.objects.get(symbol="SPY")
    assert (company.floor, company.ceiling, company.name) == (61, 90, "Coca-Cola")
    assert spy.index_symbol == "^GSPC" and spy.kuma_push_url


@pytest.mark.parametrize(
    "content", [b"{", b"\xff\xfe", b"[]", b'{"buy_share": NaN}', b"[" * 5000, {"trade": []}]
)
def test_broken_files_change_nothing(upload, example, content):
    upload(example)
    assert upload(content).status_code == 200
    assert RulesFile.objects.get().data == example


@pytest.mark.parametrize(
    "change, reason",
    [
        (lambda e: e["trades"][0].pop("max_delta"), "Trade 1 (put_spread): max_delta is missing"),
        (lambda e: e["trades"][0].update(max_delta="0.1"), "max_delta has the wrong kind"),
        (lambda e: e["trades"][0].update(max_delta=True), "max_delta has the wrong kind"),
        (lambda e: e["trades"][0].update(max_dleta=1), "unknown setting max_dleta"),
        (lambda e: e["trades"][0].update(max_delta=12), "between 0 and 1"),
        (lambda e: e["trades"][0].update(min_days=80), "min_days"),
        (lambda e: e["trades"][0].update(type="magic"), "type must be one of"),
        (lambda e: e["trades"][0].update(symbols=["rut!"]), "isn't a symbol"),
        (lambda e: e["trades"][1].update(key="put_spread"), "key must be unique"),
        (lambda e: e["trades"][2].update(call_side="put_spread"), "isn't a call spread"),
        (lambda e: e["zones"].reverse(), "lowest up_to"),
        (lambda e: e["companies"].append({"symbol": "KO"}), "KO appears twice"),
        (lambda e: e["companies"][0].update(floor=200), "above its floor"),
        (lambda e: e.update(buy_share=60), "buy_share"),
    ],
)
def test_mistakes_are_explained(example, change, reason):
    change(example)
    with pytest.raises(rules.RulesError) as caught:
        rules.parse(example)
    assert reason in str(caught.value)


def test_a_file_must_cover_the_open_trades(db, example):
    install(example, "a")
    position = Position.objects.create(
        kind="put_spread", symbol="^RUT", expiry=date(2027, 2, 19), short_put=2300, long_put=2290, credit=0.4
    )
    example["trades"] = example["trades"][3:]
    with pytest.raises(rules.RulesError, match="Example put spread"):
        install(example, "b")
    position.closed_on = date(2027, 1, 20)
    position.save()
    install(example, "b")
    assert str(position) == "put_spread RUT 2300/2290, Feb 19 2027"
