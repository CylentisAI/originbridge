"""Private pre-terms quote arithmetic never confers commercial authority."""
from datetime import datetime, timezone
from uuid import uuid4

from cepa import business_clock, channel
from cepa.channel_input import Incoming
from test_negotiation import A, B, Exporter
from test_partner_east_flow import NOTE, workbook
from test_product_operations import state


def test_korea_live_quote_and_withdrawal_without_importer_assumptions(monkeypatch, tmp_path):
    class Anchor(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 30, 6, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(business_clock, "datetime", Anchor)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter(create=False)
    x.chat("Demo negotiation")
    channel.receive(x.owner, Incoming(uuid4().hex, text=NOTE, voice=True))
    x.chat(file=workbook(tmp_path))
    x.chat(approve=True)
    a, b = x.handset(A), x.handset(B)
    a.offer(122400, 5, amended=True, expiry="2027-01-19")
    b.offer(123500, 8)
    untouched = x.read()["revision"]

    def ask(prompt):
        reply = x.chat(prompt)["messages"][-1]
        assert reply["tool"] == "commercial_advice" and reply["read_only"]
        return reply

    en = ask("What do I keep on Supplier A’s price?")["en"]
    ar = ask("شو يطلع لي لو مشيت مع المورد أ؟")["ar"]
    for text in (en, ar):
        assert all(k in text for k in ("Supplier A", "118,000", "122,400", "4,400", "16,900", "12,500"))
        assert "5,500" not in text and "7,080" not in text
    assert "margin falls" in en and "Provisional" in en and "forecasts" in en and "Buyer terms" in en
    assert "ينخفض" in ar and "مبدئي" in ar and "توقع" in ar and "شروط المشتري" in ar
    other = ask("How much do I make on Supplier B's offer?")["en"]
    assert all(k in other for k in ("Supplier B", "123,500", "5,500", "11,400"))
    assert "4,400" not in other
    assert x.read()["revision"] == untouched
    model = state(x.web, "margin")["data"]
    assert model["sourcing_trial"]["split"]["exporter_delta_aed"] == -4400
    assert model["sourcing_note"][0] in en
    assert not model["available"] and not model["can_approve"] and not model["buyer"]
    assert "value_link" in model["issues"] and model["terms"]["value_link"] is None
    a.say("I withdraw my entire offer. I cannot supply this lot.")
    assert x.mandate["peers"][A]["state"] == "withdrawn"
    denied = ask("What do I keep on Supplier A’s price?")["en"]
    assert all(k not in denied for k in ("4,400", "5,500", "12,500", "11,400"))
    assert state(x.web, "margin")["data"]["sourcing_trial"]["cost_change_aed"] == 5500
    assert x.chat(approve=True)["case"]["state"] == "AWAITING_EVIDENCE"
    assert "5,500" in ask("How much do I make on Supplier B's offer?")["en"]
    outcome = state(x.web, "outcomes")["data"]
    assert outcome["forecast"]["revised"] is None
    assert not outcome["book"]["closed"] and outcome["book"]["metrics"]["net_combined_aed"] is None
