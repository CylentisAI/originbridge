"""Read-only delivery and event projections across phone and owner views."""
import json

import pytest

from cepa.case_activity import receipts, timeline
from cepa.case_store import transaction, _fetch
from cepa.desk import answer
from test_whatsapp_transport import A, B, OTHER, current, drain, owner, packet, paired_start, phones, post
from test_channel_agent import send, state, case, tap


def test_one_provider_receipt_shared_by_phone_and_desk(phones):
    request = paired_start(phones)
    published = current()
    latest = published["conversation"]["receipts"]
    assert len(latest) == 1
    assert latest[0]["en"] == "A · request · accepted, delivery unconfirmed"
    phones.inbound("Delivery receipts")
    assert latest[0]["en"] in phones.texts()[-1]
    for msg, lang in [("Who did you message?", "en"), ("إيصالات التسليم", "ar"), ("Has my supplier received the request?", "en")]:
        reply = answer(msg, case=published, language=lang)
        assert reply["read_only"] and latest[0][lang] in reply["answer"]
    key = published["case_id"]
    with transaction() as db:
        assert not receipts(db, owner(OTHER), key)
        raw = _fetch(db, key, owner())
    post(packet(status={"recipient_id": A, "status": "delivered", "id": request}))
    drain(phones)
    refreshed = current()
    assert refreshed["revision"] == published["revision"]
    with transaction() as db:
        assert raw == _fetch(db, key, owner())
    updated = refreshed["conversation"]["receipts"][0]
    assert updated["en"] == "A · request · delivered" and "تم التسليم" in updated["ar"]
    assert not any(private in json.dumps(updated) for private in (A, B, request, "body", "address"))
    phones.inbound("هل استلم المورد الرسالة؟")
    assert updated["ar"] in phones.texts()[-1]


def test_receipts_are_not_implied_by_consent_or_simulation():
    send("Original rescue")
    tap()
    row = case()
    assert row["approved_recipients"]
    assert row["conversation"]["receipts"] == [] and state()["case"]["receipts"] == []
    send("Activity")
    assert "drafts or simulations" in state()["messages"][-1]["en"]
    answer_text = answer("Delivery receipts", case=row)["answer"]
    assert "No WhatsApp delivery receipt" in answer_text
    assert row == case()


def test_figures_have_no_nested_payload_or_owner_identifiers():
    regular = {"seq": 9, "summary": "Commercial terms read.", "actor": "Agent", "created_at": "2026-12-28T06:00:00Z",
               "event_type": "RECHECK_TERMS", "from_state": "QUOTE_RECEIVED", "to_state": "REVALIDATING"}
    private = dict(quoted_price_aed=124500, available_days=15, lead_time_days=18, ship_by={"key": "secret"},
                   deadline_slack_days=True, joint_aed="123", supply_days=float("inf"), address=OTHER,
                   reviewer_key="secret", origin_source_hint="private")
    assert timeline({**regular, "payload": private}) == {
        **regular, "figures": {"quoted_price_aed": 124500, "available_days": 15, "lead_time_days": 18}
    }


@pytest.mark.parametrize("text", ["What if we added 4 days?", "Delivery in 16 days. AED 124900.",
                                  "I want to contact a supplier", "Which receipt contains the challenge?"])
def test_no_incidental_receipt_request(text):
    from cepa.case_activity import requested
    assert not requested(text)
