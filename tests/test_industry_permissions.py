"""Institutional research permissions stay separate from shipment and outreach instructions."""

from uuid import uuid4

import pytest

from cepa import channel, industry_chat, ops_access
from cepa.channel_input import Incoming
from test_independent_commercial import Desk
from test_independent_operations import _assemble_private
from test_product_operations import act, state
from test_study import BRIEF, REQUEST, TAB, consent, get, invite, row, token


@pytest.fixture
def desk(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    room = Desk(shipment=False)
    command, _ = consent(room.web)
    room.act(TAB, "consent", command)
    yield room
    room.web.close()


def visible(desk):
    return desk.data(TAB)["current"]


def chat(desk, question):
    return desk.ask(question)["messages"][-1]


@pytest.mark.parametrize("text", [
    "Withdraw research consent", "Withdraw research consent.", "Please withdraw my research consent.",
    "PLEASE, revoke my consent to the study!", "Withdraw my consent for research sharing.",
    "Withdraw our consent to share data for the study now", "Remove our company from shared demand.",
    "Stop sharing my data with Dubai Chambers", "Please withdraw me from the study.",
    "اسحب موافقة الدراسة", "اِسْحب مُوافَقة الدِّراسة من فضلك.", "ألغ موافقتي على المشاركة في الدراسة!",
    "أوقف مشاركة بياناتي مع غرف دبي.", "لو سمحت، اسحب موافقة الدراسة الآن",
])
def test_only_complete_direct_instructions_are_recognised(text):
    assert industry_chat.intent(text) == "withdraw"


@pytest.mark.parametrize("text", [
    "STOP", "Stop product alerts", "Withdraw mandate", "Do not approach Supplier A",
    "Which certificate is issued by Dubai Chambers?", "Revoke reviewer access", "أوقف تنبيهات المنتجات",
    "Ask the manufacturer about annual shipping volumes.", "How should I invest if manufacturing demand doubles?",
    "Withdraw research consent and stop contacting Supplier A.",
])
def test_research_cannot_take_over_other_authority(text):
    assert industry_chat.intent(text) is None


def test_research_question_does_not_trigger_real_mandate_change(desk):
    desk.setup()
    before = desk.mandate()
    for q in (
        "Please do not withdraw research consent", "If I withdraw my research consent what happens?",
        "Withdraw research consent?", "Should I withdraw research consent now?",
        "If I withdraw research consent, will my supplier mandate stay active?",
        "A colleague wrote ‘withdraw research consent’.", "Approve research sharing",
        "Don't revoke study consent, please.", "I want to withdraw research consent next month.",
        "What about my contact details in Shared demand?", "لا تسحب موافقة الدراسة",
        "هل تسحب موافقة الدراسة؟", "ماذا يحدث لو سحبت موافقة الدراسة؟",
    ):
        message = chat(desk, q)
        assert message["read_only"] and "No permissions changed" in message["en"], (q, message["en"])
        assert visible(desk) and desk.mandate()["status"] == "active"
    assert desk.mandate()["terms_hash"] == before["terms_hash"]
    assert not desk.shipment()["has_pack"]


@pytest.mark.parametrize("instruction", [
    "Withdraw research consent.", "Please withdraw my research consent.", "اسحب موافقة الدراسة من فضلك",
])
def test_dedicated_permission_not_misdirected_to_supplier_contacts(desk, instruction):
    desk.setup()
    before = desk.mandate()
    response = chat(desk, instruction)
    assert "I withdrew your contribution" in response["en"]
    assert not visible(desk)
    after = desk.mandate()
    for k in ("status", "terms_hash", "id", "events"):
        assert after[k] == before[k]
    assert "no active contribution" in chat(desk, instruction)["en"]


def test_study_withdrawal_works_while_shipment_is_paused_and_leaves_it_paused(desk):
    assert "Paused" in chat(desk, "Pause")["en"]
    assert "I withdrew" in chat(desk, "Withdraw research consent")["en"]
    assert not visible(desk)
    assert "paused" in chat(desk, "status")["en"].lower()


def test_no_authority_from_forwarded_text_voice_or_file_and_no_replay_after_reconsent(desk):
    owner = ops_access.resolve(desk.web.cookies.get("ob_session"), desk.web.cookies.get("ob_exercise"), True)[0]
    cmd = "Withdraw research consent"
    for flags in ({"forwarded": True}, {"voice": True}, {"filename": "note.txt", "file": cmd.encode()}):
        channel.receive(owner, Incoming(uuid4().hex, text=cmd, **flags))
        assert visible(desk)
    message = Incoming(uuid4().hex, text=cmd)
    channel.receive(owner, message)
    assert not visible(desk)
    # There has been no protected release. A second explicit, independent consent is allowed.
    grant, _ = consent(desk.web)
    desk.act(TAB, "consent", grant)
    current = visible(desk)
    channel.receive(owner, message)
    assert current and visible(desk) == current


def test_active_contacts_counted_without_identity_and_duplicates_are_private(desk):
    desk.act(TAB, "create")
    research = token(desk.web)
    guest, first, command = invite(desk.web)
    second = token(desk.web, "introductions")
    assert guest.post(REQUEST, headers=first, json=command).json() == {"accepted": True, "sent": False}
    other = {**command, "panel": row(get(second))["id"]}
    assert guest.post(REQUEST, headers=second, json=other).json() == {"accepted": False, "sent": False}
    assert row(get(second))["requests"] == []
    info = desk.data(TAB)
    assert info["current"]["pending"] == 1 and info["current"]["released"] == 0
    assert len(info["invitations"]) == 1
    approval = {"id": info["invitations"][0]["id"], "decision": "approve", "confirm": True}
    assert desk.act(TAB, "answer", approval)["sent"] is False
    assert visible(desk)["released"] == 1 and visible(desk)["pending"] == 0
    response = chat(desk, "Who can see my Chambers data?")
    assert "1 active introduction" in response["en"] and "No requests are pending" in response["en"]
    assert "للمنسقين" in response["ar"] and "@" not in str(response)
    assert len(row(get(first))["requests"][0]["contacts"]) == 1
    assert "mailbox" not in str(get(second)) and "mailbox" not in str(get(research))
    desk.act(TAB, "answer", {**approval, "decision": "retract"})
    assert "No coordinator has access" in chat(desk, "Shared demand")["en"]
    desk.act(TAB, "answer", approval)
    version = desk.page(TAB)["session"]["revision"]
    assert guest.post("/api/industry/end", headers=first, json={}).json() == {"ended": True}
    assert guest.get(BRIEF, headers=first).status_code == 403
    assert desk.page(TAB)["session"]["revision"] > version and not desk.data(TAB)["invitations"]
    assert visible(desk)["released"] == 0
    assert guest.post(REQUEST, headers=second, json=other).json() == {"accepted": True, "sent": False}
    assert not row(get(second))["requests"][0]["contacts"]
    assert visible(desk)["pending"] == 1 and visible(desk)["released"] == 0
    assert desk.post(TAB, "answer", approval).status_code == 403


def test_independent_withdrawal_closes_group_without_identifying_who(monkeypatch):
    owners, guest, research, liaison = _assemble_private(monkeypatch)
    before = state(owners[0], TAB)
    assert before["data"]["current"]["protected"]
    assert act(owners[-1], TAB, "withdraw")["deleted"]
    after = state(owners[0], TAB)
    assert after["session"]["revision"] > before["session"]["revision"]
    info = after["data"]["current"]
    assert info["closed"] and not info["protected"]
    # The private portal and the phone need not have the same shipment selected.
    phone = owners[0].get("/api/cases/chat/state").json()
    response = owners[0].post("/api/cases/chat/message", json={
        "mid": uuid4().hex, "text": "Shared demand", "expected": phone.get("active") or "",
    })
    assert "group has closed" in response.json()["messages"][-1]["en"]
    assert not get(research, guest)["groups"] and not get(liaison, guest)["groups"]
    assert act(owners[0], TAB, "withdraw")["deleted"]
