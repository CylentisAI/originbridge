"""The control is a surveillance document threshold, never a second tax."""
from datetime import date, timedelta

import pytest

from cepa import import_surveillance as measure
from cepa import market_chat, market_shipment, national
from cepa.review_evidence import duty_context

DAY = "2026-12-29"
VALVE = "848180400000"
READ = "/api/cases/markets/UAE-TR/surveillance"


def test_official_scope_and_exceptions():
    assert measure.control(VALVE, measure.START - timedelta(days=1)) is None
    assert measure.control("848180", measure.START) is None
    item = measure.control(VALVE, measure.START)
    assert not item["clearance_determined"]
    assert item["source"]["url"].endswith("/20260409-15.htm")
    assert item["source"]["sha256"] == "25248d23bf17eb6526df6eb6de0220637f5ea62294167d833f13d565562e75ec"
    assert item["usd_per_gross_kg"] == 15
    assert "aerosol" in item["exceptions"][0]
    assert "making lighters" in measure.control("848130990000", measure.START)["exceptions"][0]
    assert measure.control("842490800012", measure.START)["exceptions"] == ["", ""]
    assert measure.control("842490800012", measure.START)["usd_per_gross_kg"] == 12
    assert measure.control("848110050000", measure.START)["usd_per_gross_kg"] == 30
    assert measure.control("848190000011", measure.START)["usd_per_gross_kg"] == 5


@pytest.mark.parametrize("amount,kg,below", [
    ("1499.99", "100", True), ("1500", "100", False), ("1500.01", "100", False),
    ("1500", "100.000001", True), ("1500", "99.999999", False),
])
def test_private_amounts_and_unrounded_boundary(client, amount, kg, below):
    body = dict(code=VALVE, on=DAY, usd=amount, gross=kg, edition=measure.PIN)
    call = client.post(READ, json=body)
    assert call.status_code == 200 and call.headers["Cache-Control"] == "no-store"
    reply = call.json()
    assert reply["read_only"] and not reply["case_changed"]
    assert reply["below"] is below
    en, ar = reply["answer"]
    assert ("six-month" in en) is below and ("لستة أشهر" in ar) is below
    assert "customs value" in en and "التخليص" in ar
    assert client.get("/api/cases").json() == {"cases": []}


@pytest.mark.parametrize("values", [
    {"usd": "-100"}, {"gross": "0"}, {"usd": "1,000"}, {"gross": "100 kg"},
    {"usd": "1e3"}, {"gross": "100.0000001"}, {"usd": "100.005"}, {"usd": True},
    {"usd": "NaN"}, {"code": "8481804000"}, {"code": "848180400001"}, {"gross": None},
    {"on": "2026-04-08"}, {"on": "2026-02-31"}, {"approved": True}, {"gross": "٠٠٠"},
])
def test_bad_input_cannot_produce_a_result(client, values):
    body = dict(code=VALVE, on=DAY, usd="1500", gross="100", edition=measure.PIN)
    assert client.post(READ, json={**body, **values}).status_code in (400, 422)


def test_scope_and_stale_pin(client):
    body = dict(code=VALVE, on=DAY, usd="1500", gross="100", edition=measure.PIN)
    assert client.post(READ.replace("-TR", "-IN"), json=body).status_code == 400
    assert client.post(READ, json={**body, "edition": "0"*64}).status_code == 409


@pytest.mark.parametrize("on", [DAY, "2026-12-30", "2027-01-11"])
def test_notice_follows_national_reader_shipment_chat_and_authorised_review(on):
    current = national.reading("UAE-TR", VALVE, date.fromisoformat(on))
    assert current["surveillance"]["as_of"] == on
    assert current["shipment_scope"] == ("full" if on == DAY else "forecast")
    trial = market_shipment.preview("UAE-TR", on=on)
    result = trial["result"]
    assert result["status"] == "QUALIFIES"
    assert result["duty_at_stake_per_shipment_aed"] == 2464
    assert "2026/37" in result["plain_english_summary"]
    assert all("2026/37" in text for text in trial["summary"].values())
    assert any(v["url"] == measure.SOURCE["url"] for v in result["evidence"]["sources"])
    _, answers, extra = market_chat.query(f"Market TR {VALVE} {on}", None)
    assert all("2026/37" in text for text in answers)
    assert any(v["url"] == measure.SOURCE["url"] for v in extra["sources"])
    calc = dict(mode="signed", rule={"evidence":result["evidence"]}, dates={"expected_import_date": on},
                hs=VALVE, economics=result["economics"])
    en, ar, refs = duty_context(calc)
    assert "surveillance" in en and "المراقبة" in ar and refs[0]["url"] == measure.SOURCE["url"]
    assert duty_context({**calc, "mode": "redacted"}) is None
    assert duty_context({**calc, "hs": "848180810000"}) is None


def test_arabic_digits_english_and_malformed_actions():
    for message in (
        "Surveillance TR 848180400000 2026-12-29 USD 1499.99 gross 100 kg",
        "رقابة TR ٨٤٨١٨٠٤٠٠٠٠٠ ٢٠٢٦-١٢-٢٩ دولار ١٤٩٩٫٩٩ إجمالي ١٠٠ كغ",
    ):
        event, lines, meta = market_chat.query(message, None)
        assert event == "market_detail" and meta["surveillance"]["below"]
        assert all(measure.SOURCE["url"] in line for line in lines)
    for error in ("Surveillance USD 130 gross 100 kg", "رقابة ٨٤٨١", "Surveillance"):
        assert market_chat.query(error, None)[2] == {}
    assert not market_chat.query("Surveillance TR 848180400000 2026-12-29 USD 1500 gross 100 kg approve", None)


def test_private_whatsapp_question_cannot_grant_permission_or_change_a_bill(monkeypatch):
    from test_negotiation import Exporter
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    account = Exporter(create=False)
    trial = account.chat("Shipment example TR")
    assert "2026/37" in trial["messages"][-1]["en"]
    account.chat("Demo serum")
    original = account.read()
    for prompt, language, expected in [
        ("Surveillance TR 848180400000 2026-12-29 USD 1499 gross 100 kg", "en", "six-month"),
        ("رقابة TR ٨٤٨١٨٠٤٠٠٠٠٠ ٢٠٢٦-١٢-٢٩ دولار ١٥٠٠ إجمالي ١٠٠ كغ", "ar", "تساوي الحدّ"),
    ]:
        view = account.chat(prompt)
        reply = view["messages"][-1][language]
        assert expected in reply, reply
        assert measure.SOURCE["url"] in reply
        assert account.read() == original
