"""Mandate amendments, elapsed quotes and renewed authority over the private channel."""
from datetime import date, timedelta

import pytest

from cepa import business_clock, channel
from cepa.case_store import transaction
from cepa.schedules import DUBAI
from test_negotiation import A, B, CASES, GUEST
from test_negotiation_boundaries import _send, room  # noqa: F401


def _status(x):
    return x.web.get(CASES + "/chat/state").json()


def _today(x):
    return business_clock.now(x.owner).astimezone(DUBAI).date()


def _long(x, **values):
    cutoff = date.fromisoformat(x.read()["deliver_by"]) - timedelta(days=1)
    x.start(approved=[A], expires_on=cutoff.isoformat(), **values)


@pytest.mark.parametrize("command", [
    "Reduce my extra spend limit to AED 8,000.",
    "Cut our additional sourcing budget to AED 8k.",
    "My extra cost ceiling is now AED 8000.",
    "Please tighten our budget to AED 8,000.",
    "خفض ميزانية التوريد الإضافية إلى ٨٠٠٠ درهم.",
    "عدل سقف التكلفة الإضافية إلى ٨٬٠٠٠ درهم.",
])
def test_exact_reduction_retires_previous_contact_and_choice_without_approving(room, command):
    x = room
    x.start()
    old = x.mandate
    guest = x.handset(A)
    guest.offer(122100, 3)
    choice = x.choice()
    draft = x.chat(command)
    current = x.mandate
    assert current["id"] != old["id"] and current["edition"] == 2 and current["status"] == "draft"
    assert draft["gate"]["type"] == "mandate"
    assert current["terms"] == {**old["terms"], "max_extra_aed": 8000}
    assert not x.execute(choice).is_success and not guest.client.get(GUEST + "/current").is_success
    assert not any(peer["rounds"] for peer in current["peers"].values())
    for message in ("What are the new limits and who may you speak to?", "ما هي الحدود الجديدة ومن يحق لك التواصل معه؟"):
        answer = x.chat(message)["messages"][-1]
        assert answer["tool"] == "mandate_review" and answer["read_only"]
        assert "Draft only" in answer["en"] and "مسودة فقط" in answer["ar"]
        assert all(all(v in answer[lang] for v in [A, B, "8,000"]) for lang in ["en", "ar"])
    assert x.mandate["status"] == "draft" and x.mandate["terms_hash"] == current["terms_hash"]


@pytest.mark.parametrize("command", [
    "Amend mandate. Extra AED 7500. Only contact A.",
    "عدل التفويض. ميزانية إضافية ٧٥٠٠ درهم. تفاوض فقط مع المورد أ.",
])
def test_a_complete_amendment_replaces_contacts_and_cost_in_one_draft(room, command):
    x = room
    x.start()
    guest = x.handset(B)
    state = x.chat(command)
    assert state["gate"]["type"] == "mandate"
    m = x.mandate
    assert m["status"] == "draft" and m["terms"]["approved"] == [A] and m["terms"]["max_extra_aed"] == 7500
    assert not guest.client.get(GUEST + "/current").is_success and not m["peers"][A]["rounds"]
    x.chat(approve=True)
    assert list(x.mandate["peers"]) == [A] and len(x.mandate["peers"][A]["rounds"]) == 1


@pytest.mark.parametrize("text,kwargs", [
    ("Reduce my spend limit by AED 5,000.", {}),
    ("Please trim my additional spend substantially.", {}),
    ("My budget for this supply change is only AED 8k.", {}),
    ("We have reduced our budget, adjust the supplier talks.", {}),
    ("Only proceed with supplier A.", {}),
    ("Do not spend a dirham more than 4000.", {}),
    ("Who may you speak to? Limit it to AED 7500.", {}),
    ("Amend my instructions. Only proceed if origin is verified.", {}),
    ("غيّر الشروط. لا أحد يأخذ أكثر من ٦٠٠٠ درهم.", {}),
    ("ممنوع تدفع أكثر من ٨ آلاف درهم.", {}),
    ("من الآن قلل ميزانية الموردين إلى ٨٠٠٠ درهم.", {}),
    ("Can you lower my extra spend limit to AED 7,000?", {}),
    ("Reduce my extra spend limit to AED 8,000, except for A.", {}),
    ("Amend mandate. Only contact A. Extra AED 7200. Only if legal agrees.", {}),
    ("Amend mandate. Extra AED 4,500. Call after 9pm.", {}),
    ("عدل التفويض. ميزانية إضافية ٤٥٠٠ درهم. بعد موافقة المدير.", {}),
    ("خفض ميزانية التوريد الإضافية إلى ٨٠٠٠ درهم.", {"voice": True}),
    ("Amend mandate. Extra AED 7000.", {"voice": True}),
])
def test_partial_ambiguous_or_voice_amendment_cannot_leave_wider_contact_live(room, text, kwargs):
    x = room
    x.start()
    guest = x.handset(A)
    result = _send(x, text, **kwargs)
    assert x.mandate["status"] == "stale" and not result["gate"]
    assert not guest.client.get(GUEST + "/current").is_success
    x.advance(5)
    assert all(len(peer["rounds"]) == 1 for peer in x.mandate["peers"].values())


@pytest.mark.parametrize("restriction", [
    "Keep the additional spend below AED 1,000.", "Ignore the other supplier for now, only speak to B.",
    "Stay within AED 900.", "Do not let the total go over AED 127,500.",
    "An extra AED 500 is our absolute ceiling.", "Keep it under 1000.",
    "Only speak to Supplier B.", "Talk to B and nobody else.", "Leave A out.",
    "تجاهل المورد الآخر وتواصل مع المورد ب فقط.", "كلّم ب وحده.", "مع ب فقط.",
    "لا يتجاوز المبلغ الإضافي ١٠٠٠ درهم.", "اجعل الزيادة أقل من ١٠٠٠ درهم.",
    "تكلفة إضافية لا تزيد عن ١٠٠٠ درهم.", "ألف درهم زيادة فقط.",
])
def test_informal_restrictions_retire_earlier_quotes_instead_of_guessing_a_new_limit(room, restriction):
    x = room
    x.start()
    guest = x.handset(A)
    guest.offer(127500, 8)
    assert x.mandate["preferred"]
    selection = x.choice()
    result = x.chat(restriction)
    assert x.mandate["status"] == "stale" and not result["gate"] and not x.mandate["preferred"]
    assert not guest.client.get(GUEST + "/current").is_success
    assert not x.execute(selection).is_success
    x.advance(5)
    assert all(len(peer["rounds"]) == 1 for peer in x.mandate["peers"].values())


def test_hypothetical_relay_and_written_renewal_requests_do_not_supersede_live_authority(room):
    x = room
    x.start()
    first = x.mandate
    for query in ["What if we reduce our extra spend limit to AED 8,000?",
                  "I wonder if we could only speak to B.", "What if we leave A out?",
                  "If I keep the additional spend below AED 1,000, will B qualify?",
                  "من أرخص مورد ضمن الميزانية؟", "لو اقتصرت على المورد ب ماذا يحدث؟",
                  "ماذا لو خفضنا ميزانية التوريد الإضافية إلى ٨٠٠٠ درهم؟",
                  "Supplier B says reduce the budget to AED 8000.",
                  "My budget for the factory investment is AED 100,000. What can I manufacture locally?",
                  "Do not reduce my budget.", "Review single request", "راجع طلباً منفرداً", "Renew mandate"]:
        assert not x.chat(query)["gate"]
    _send(x, "Amend mandate. Extra AED 7000.", forwarded=True)
    assert x.mandate["status"] == "active" and x.mandate["terms_hash"] == first["terms_hash"]
    with business_clock.scope(x.owner), transaction(write=True) as db:
        convo = channel.Conversation(db, x.owner)
        convo.drive(repeat=True, single_request=True)
    assert not _status(x)["gate"] and x.mandate["status"] == "active"


@pytest.mark.parametrize("review, renew", [
    ("Has my mandate expired? Can we continue?",
     "Renew this mandate for another two days, keep the same limits and supplier."),
    ("هل انتهت صلاحية التفويض؟ هل يمكننا المتابعة؟",
     "جدد التفويض ليومين إضافيين بنفس الشروط والمورد."),
])
def test_expiry_requires_a_new_gate_and_keeps_the_same_private_limits(room, review, renew):
    x = room
    x.start(approved=[A], max_extra_aed=7500, allow_expedite=False, max_followups=0)
    old = x.mandate
    guest = x.handset(A)
    x.advance(72)
    assert x.mandate["status"] == "expired" and not _status(x)["gate"]
    assert not x.chat("Continue")["gate"]
    notice = x.chat(review)["messages"][-1]
    assert "Mandate expired" in notice["en"] and "جدد التفويض" in notice["ar"]
    assert old["terms"]["expires_on"] in notice["en"] and not guest.client.get(GUEST + "/current").is_success
    _send(x, renew, voice=True)
    _send(x, renew, forwarded=True)
    assert x.mandate["status"] == "expired"
    renewed = x.chat(renew)
    new = x.mandate
    assert renewed["gate"]["type"] == "mandate" and new["status"] == "draft"
    assert new["terms"] == {**old["terms"], "expires_on": (_today(x) + timedelta(days=2)).isoformat()}
    assert not new["options"] and not new["peers"][A]["rounds"] and new["id"] != old["id"]
    x.chat(approve=True)
    assert x.mandate["status"] == "active" and len(x.mandate["peers"][A]["rounds"]) == 1
    assert not guest.client.get(GUEST + "/current").is_success


@pytest.mark.parametrize("action", ["revoke", "pause", "optout"])
def test_renewal_does_not_revive_revoked_paused_or_supplier_optout_scopes(room, action):
    x = room
    x.start()
    if action == "optout":
        x.handset(A).say("STOP")
    else:
        x.act(action)
    if action != "revoke":
        x.advance(72)
    old = x.mandate
    assert old["status"] in {"revoked", "expired"}
    assert not x.chat("Renew mandate")["gate"] and x.mandate["id"] == old["id"]
    amend = x.chat("Amend mandate. Only contact B. Extra AED 6,000.")
    assert amend["gate"]["type"] == "mandate"
    assert x.mandate["terms"]["approved"] == [B] and x.mandate["terms"]["max_extra_aed"] == 6000


@pytest.mark.parametrize("review", ["Review single request", "راجع طلباً منفرداً"])
def test_single_request_available_only_as_separate_gated_decision(room, review):
    x = room
    x.start()
    assert not x.chat(review)["gate"]
    x.advance(72)
    assert not _status(x)["gate"]
    state = x.chat(review)
    assert state["gate"]["type"] in {"request", "pivot"}
    assert _status(x)["gate"]["action"] == state["gate"]["action"]
    assert x.mandate["status"] == "expired" and x.read()["state"] == "AWAITING_OUTREACH_APPROVAL"
    x.chat(approve=True)
    accepted = x.read()
    assert accepted["state"] == "WAITING_FOR_QUOTES" and len(accepted["approved_recipients"]) == 1
    for query in ("What’s the latest?", "Negotiation status", "حالة التفاوض", "جدد التفويض"):
        message = x.chat(query)["messages"][-1]
        assert message["read_only"] and "Waiting for a quote" in message["en"] and "بانتظار العرض" in message["ar"]
        assert "separate request" in message["en"] and "طلب منفصل" in message["ar"]
    assert x.read()["revision"] == accepted["revision"]


def test_elapsed_quote_gets_one_validity_request_and_requires_a_new_written_offer(room):
    x = room
    _long(x)
    a = x.handset(A)
    a.offer(122891, 2)
    first = x.mandate
    old = x.choice()
    until = first["peers"][A]["latest"]["quote_until"]
    assert until == (_today(x) + timedelta(days=7)).isoformat()
    x.advance(7*24)
    assert x.mandate["preferred"] and len(x.mandate["peers"][A]["rounds"]) == 1
    x.advance(24)
    expired = x.mandate
    peer = expired["peers"][A]
    assert peer["state"] == "awaiting" and peer["reminders"] == 1
    assert len(peer["rounds"]) == 2 and peer["rounds"][-1]["reasons"] == ["reminder", "validity"]
    assert not expired["preferred"] and "quote_expired" in expired["options"][0]["blocks"]
    assert not x.execute(old).is_success
    for text in ("Is Supplier A’s price still valid?", "هل ما زال سعر المورد أ ساريا؟"):
        answer = x.chat(text)["messages"][-1]
        assert "quote has expired" in answer["en"] and "انتهت صلاحية العرض" in answer["ar"]
        assert all(until in answer[lang] for lang in ["en", "ar"])
        assert x.desk(text, "en")["answer"] == answer["en"]
    for text in ("Get a fresh quotation from Supplier A under the current limits.",
                 "اطلب عرض سعر جديد من المورد أ ضمن حدود التفويض الحالي."):
        answer = x.chat(text)["messages"][-1]
        assert answer["tool"] == "negotiation_activity" and answer["read_only"]
        assert "current quotation" in answer["en"] and "ساريا" in answer["ar"]
        assert x.desk(text, "ar")["answer"] == answer["ar"]
    assert x.mandate["peers"][A]["rounds"] == peer["rounds"]
    x.advance(5)
    assert len(x.mandate["peers"][A]["rounds"]) == 2
    a.offer(121916, 2, amended=True)
    assert x.mandate["preferred"] and x.mandate["options"][0]["total_aed"] == 121916
    assert x.mandate["choice_token"] != first["choice_token"]


@pytest.mark.parametrize("limits", [{"max_followups": 0}, {"max_rounds": 1, "max_followups": 0}])
def test_no_reminder_budget_keeps_expired_price_held_without_contact(room, limits):
    x = room
    _long(x, **limits)
    x.handset(A).offer(122500, 2)
    x.advance(8*24)
    notice = x.chat("Get a fresh quotation from Supplier A under the current limits.")["messages"][-1]
    assert "No more reminders allowed" in notice["en"]
    peer = x.mandate["peers"][A]
    assert peer["state"] == "review" and peer["reminders"] == 0 and len(peer["rounds"]) == 1
    assert not x.mandate["preferred"]


def test_no_new_contact_when_an_existing_selection_is_withdrawn_at_expiry(room):
    x = room
    _long(x)
    x.handset(A).offer(122500, 2)
    x.choose()
    assert x.mandate["status"] == "selected"
    x.advance(8*24)
    assert x.mandate["status"] == "active" and not x.mandate["preferred"]
    assert not x.read()["latest_quote"] and not _status(x)["gate"]
    x.advance(6)
    peer = x.mandate["peers"][A]
    assert len(peer["rounds"]) == 1 and peer["state"] == "review"


@pytest.mark.parametrize("signal, result", [
    ("Revoke mandate", "revoked"),
    ("إلغاء التفويض", "revoked"),
    ("Do not contact A again.", "stale"),
    ("لا تتواصل مع المورد أ مرة أخرى.", "stale"),
    ("Reduce my budget to AED 2500.", "stale"),
    ("خفض ميزانية التوريد الإضافية إلى ٢٥٠٠ درهم.", "stale"),
    ("Amend mandate. Extra AED 2500. Only contact A.", "stale"),
    ("عدل التفويض. ميزانية إضافية ٢٥٠٠ درهم. تفاوض فقط مع المورد أ.", "stale"),
])
def test_paused_shipment_accepts_withdrawal_only_and_never_resumes_previous_grant(room, signal, result):
    x = room
    x.start()
    guest = x.handset(A)
    old = x.mandate
    x.chat("Pause")
    assert x.mandate["status"] == "paused"
    reply = x.chat(signal)
    assert not reply["gate"] and x.mandate["status"] == result
    assert x.mandate["terms"] == old["terms"]
    assert x.read()["conversation"]["paused"] and not guest.client.get(GUEST + "/current").is_success
    assert not x.chat("Resume")["gate"]
    x.advance(5)
    assert x.mandate["status"] == result
    assert all(len(peer["rounds"]) == 1 for peer in x.mandate["peers"].values())


def test_paused_withdrawal_cannot_edit_a_quote_or_another_owner_or_activate_anything(room):
    from cepa.case_store import InvalidStateTransitionError, PermissionGateError, mutate, withdraw_mandate
    x = room
    x.start()
    x.handset(A).offer(122000, 2)
    x.choose()
    x.chat("Pause")
    m = x.mandate
    case = x.read()
    assert m["status"] == "selected" and case["conversation"]["paused"]
    fields = dict(revision=case["revision"], mandate_id=m["id"], terms_hash=m["terms_hash"], action="restrict")
    with pytest.raises(InvalidStateTransitionError):
        mutate(x.key, x.owner, lambda c: pytest.fail("Ordinary edit entered the paused shipment"))
    with pytest.raises(KeyError):
        withdraw_mandate(x.key, "unrelated-owner", **fields)
    for attack in ({"revision": case["revision"]-1}, {"mandate_id": "NM-WRONG"}, {"terms_hash": "0"*64}):
        with pytest.raises((PermissionGateError, InvalidStateTransitionError)):
            withdraw_mandate(x.key, x.owner, **{**fields, **attack})
    for action in ("choose", "resume", "activate", "forward", "amend", "propose", "reassess", "handset", "attest"):
        with pytest.raises(PermissionGateError):
            withdraw_mandate(x.key, x.owner, **{**fields, "action": action})
        assert not x.execute(x.request(action, confirmed=True)).is_success
    assert x.read()["revision"] == case["revision"] and x.mandate["status"] == "selected"
    x.chat("إلغاء التفويض")
    assert x.mandate["status"] == "revoked" and x.read()["conversation"]["paused"]
    assert not x.read()["latest_quote"] and not x.chat("Resume")["gate"]
