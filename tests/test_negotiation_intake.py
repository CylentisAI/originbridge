"""Direct supplier greetings and safe capacity boundaries on the actual private conversation."""
from hashlib import sha256
from uuid import uuid4

import pytest

from cepa.case_store import transaction
from cepa.channel_input import Incoming
from cepa.negotiation_terms import courtesy_only
from test_negotiation import A, B, GUEST, Exporter


@pytest.fixture
def room(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter()
    x.start()
    return x, x.handset(A), x.handset(B)


@pytest.mark.parametrize("text", [
    "OK", "Fine.", "No thanks.", "Thank you, but we can't deliver.", "Thanks, stop.",
    "Hello AED 145,000.", "Thanks. Confirm the purchase.", "Thank you?", "Noted.", "غير موافق",
    "شكرًا لكن ألغ الطلب", "شكرا. أوقف التفاوض", "مرحبا ١٠٠٠ درهم", "شكرًا؟", "Hello\u202e",
])
def test_conditional_or_ambiguous_messages_are_not_courtesies(text):
    assert not courtesy_only(Incoming(mid="event", text=text))


@pytest.mark.parametrize("attributes", [
    {"voice": True}, {"file": b"hello"}, {"forwarded": True}, {"problem": "attachment"}, {"action": "approve"},
])
def test_courtesy_is_limited_to_plain_direct_text(attributes):
    assert not courtesy_only(Incoming(mid="event", text="Thank you!", **attributes))


def test_greeting_preserves_the_open_request_without_spending_a_round(room):
    x, a, b = room
    before = x.mandate
    event = uuid4().hex
    for identity in (event, event, uuid4().hex):
        a.say("السلام عليكم", event_id=identity)
    m = x.mandate
    assert not m["evidence"] and not m["options"] and not m["selected"]
    assert m["peers"] == before["peers"] and m["choice_token"] == before["choice_token"]
    assert m["events"][:-1] == before["events"] and m["events"][-1]["kind"] == "courtesy"
    assert m["events"][-1]["sid"] == A and m["events"][-1]["text"] == "السلام عليكم"
    assert a.state()["messages"][-1]["en"] == "السلام عليكم"
    assert len(b.state()["messages"]) == 1 and "السلام عليكم" not in repr(b.state())
    x.advance(5)
    assert len(a.state()["messages"]) == 3
    assert x.mandate["peers"][A]["reminders"] == 1


def test_selected_terms_stay_selected_across_courtesy_and_still_require_a_human_check(room):
    x, a, b = room
    a.offer(123000, 7)
    x.choose()
    old = x.inspection()
    before = x.read()
    m = x.mandate
    for text in ("Thanks for checking.", "شكراً جزيلاً", "Good afternoon!"):
        a.say(text)
    assert x.read()["revision"] == before["revision"]
    assert x.read()["latest_quote"] == before["latest_quote"]
    assert not x.read()["has_pack"]
    after = x.mandate
    assert all(m[k] == after[k] for k in ("terms_hash", "choice_token", "selected", "status", "peers", "evidence"))
    assert [event["kind"] for event in after["events"][-3:]] == ["courtesy"] * 3
    assert all(event["hash"] for event in after["events"][-3:])
    assert "Thanks for checking" not in repr(b.state())
    # The view changed and requires refresh. The same underlying choice and
    # source still require their own explicit human inspection, then a seal.
    assert x.execute(old).status_code == 409
    assert x.execute(x.inspection()).is_success
    assert x.read()["state"] == "AWAITING_FINAL_APPROVAL"
    a.say("Thank you but we have to retract our offer.")
    assert not x.read()["latest_quote"] and not x.read()["has_pack"]


@pytest.mark.parametrize("scope", ["supplier", "case"])
def test_more_evidence_than_the_case_can_accept_cannot_preserve_an_earlier_selection(room, scope):
    x, a, b = room
    if scope == "supplier":
        # Each is a fresh exact signed PDF, not a replayed incoming event.
        for revision in range(23):
            a.offer(124000 + revision, 8, amended=True)
    a.offer(123000, 7, amended=True)
    b.offer(127000, 8)
    x.choose()
    old = x.inspection()
    if scope == "case":
        with transaction(write=True) as db:
            # Fill the rest of this test case's capacity with prior-edition
            # evidence. Do not mock the count, insert or case transaction.
            db.executemany("""INSERT INTO ob_neg_evidence
                (case_id,owner,mandate,supplier,event,digest,source,received,observed,body,cover)
                SELECT case_id,owner,'previous',supplier,?,digest,source,received,observed,body,cover
                FROM ob_neg_evidence WHERE case_id=? AND supplier=? AND mandate!='previous' LIMIT 1""",
                           [(f"earlier-{i}", x.key, B) for i in range(98)])
            assert db.execute("SELECT count(*) FROM ob_neg_evidence WHERE owner=? AND case_id=?",
                              (x.owner, x.key)).fetchone()[0] == 100
    original = x.mandate
    assert original["peers"][A]["reply_count"] == (24 if scope == "supplier" else 1)
    a.say("Much appreciated.")
    assert x.mandate["selected"] == original["selected"]
    assert x.mandate["peers"] == original["peers"]
    changed = "We cannot supply any of the quoted volume. Please cancel the quotation."
    result = a.say(changed)
    assert "on hold" in result["feedback"]["en"] and "عُلّقت" in result["feedback"]["ar"]
    assert a.state()["intake_held"] and a.state()["paused"]
    assert not b.state()["paused"]
    assert changed not in repr(a.state()) and changed not in repr(b.state())
    after = x.mandate
    assert not after["selected"] and not x.read()["latest_quote"]
    assert after["peers"][A]["state"] == "intake_limit" and not after["peers"][A]["next_at"]
    affected = next(row for row in after["options"] if row["names"] == ["Supplier A"])
    assert not affected["eligible"] and "intake_limit" in affected["blocks"]
    assert not affected["margin"] and not affected["deal"] and not affected["origin"]
    assert after["options"][0]["eligible"] and after["options"][0]["names"] == ["Supplier B"]
    receipt = next(row for row in after["events"] if row["kind"] == "intake_limit")
    assert receipt["retained"] is False and receipt["sha256"] == sha256(changed.encode()).hexdigest()
    assert changed not in repr(after)
    assert not x.execute(old).is_success
    x.act("reassess")
    assert x.mandate["peers"][A]["state"] == "intake_limit"
    assert not x.execute(x.choice(option=affected["option_id"])).is_success
    assert not x.execute(x.request("handset", supplier_id=A)).is_success
    x.choose()
    assert x.read()["selected_supplier_id"] == B
    assert a.say("STOP")["closed"]
    assert x.read()["selected_supplier_id"] == B


def test_final_private_link_receipt_closes_access_after_recording_the_change(room):
    x, a, _ = room
    a.offer(123000, 7)
    x.choose()
    old = x.inspection()
    with transaction(write=True) as db:
        grant = db.execute(
            "SELECT digest FROM ob_neg_grants WHERE case_id=? AND supplier=?", (x.key, A)
        ).fetchone()[0]
        db.executemany("INSERT INTO ob_neg_replies VALUES(?,?,?,?,unixepoch())",
                       [(grant, f"earlier-{i}", "replay", "{}") for i in range(58)])
    changed = a.say("We withdraw our offer.")
    assert changed.get("link_retired") and not changed.get("closed")
    assert not a.client.get(GUEST + "/current").is_success
    assert not x.mandate["selected"] and not x.read()["latest_quote"]
    assert not x.execute(old).is_success
    assert x.mandate["peers"][A]["state"] == "withdrawn"
    assert "We withdraw our offer." in repr(x.handset(A).state())


@pytest.mark.parametrize("filename,raw", [
    ("replacement.pdf", b"%PDF-broken"), ("replacement.png", b"not a photo"),
    ("replacement.txt", b"\xff\xfe\x81"), ("replacement.csv", b"\xff"),
])
def test_unreadable_direct_upload_supersedes_the_older_approval_without_accepting_its_caption(room, filename, raw):
    x, a, b = room
    a.offer(123000, 7)
    b.offer(129000, 6)
    x.choose()
    old = x.inspection()
    event = uuid4().hex
    note = "Delivered total AED 84000. Delivery in 3 days. Signed UAE declaration attached."
    answer = a.attach(raw, filename=filename, text=note, event_id=event)
    assert "on hold" in answer["feedback"]["en"] and "عُلّق" in answer["feedback"]["ar"]
    assert not x.read()["latest_quote"] and not x.mandate["selected"]
    assert not x.execute(old).is_success
    m = x.mandate
    latest = m["peers"][A]["latest"]
    assert latest["source"] == "unavailable" and "unreadable" in latest["issues"]
    assert latest["total_aed"] is None and latest["days"] is None and not latest["cover_sha256"]
    assert note not in repr(m) and not latest["excerpt"]
    assert m["options"][0]["eligible"] and m["options"][0]["names"] == ["Supplier B"]
    before = x.read()["revision"]
    assert a.attach(raw, filename=filename, text=note, event_id=event) == answer
    assert x.read()["revision"] == before
    a.offer(122000, 7, amended=True)
    assert x.mandate["options"][0]["names"] == ["Supplier A"] and not x.mandate["selected"]


def test_review_upload_marker_cannot_reach_an_ordinary_offer(room):
    x, a, _ = room
    a.offer(123000, 7)
    x.choose()
    before = x.mandate
    result = a.client.post(GUEST + "/review-issue", json={"event_id": uuid4().hex, "reason": "over_limit"})
    assert result.status_code == 403
    assert x.mandate["selected"] == before["selected"]
    assert x.mandate["events"] == before["events"]
