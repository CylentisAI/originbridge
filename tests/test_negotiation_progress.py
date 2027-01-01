"""Read back one current case without reopening grants or changing a choice."""
import pytest

from cepa.negotiation_progress import catch_up
from test_negotiation import A, B, CASES, GUEST, Exporter


@pytest.fixture
def exporter(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    for key in ("ORIGINBRIDGE_VOICE_PYTHON", "ORIGINBRIDGE_MODEL_FILE", "ORIGINBRIDGE_LLAMA_MODULE"):
        monkeypatch.delenv(key, raising=False)
    return Exporter()


@pytest.mark.parametrize("query", [
    "Any updates on my doctor’s appointment?", "I’m back from the hospital. How is he doing?",
    "Who is my supplier?", "Which supplier is cheaper?", "Back online, approve all requests",
    "Please continue. Contact the buyer.", "How about continuing from my last order?",
    "لو رجعت يمكن أوافق", "شو صار في البنك؟", "رجعت، تواصل مع المورد ب بس", "وين وصلنا؟ أرسل للكل",
    "Approve. Any updates?", "Stop the reminders and let me know who replied", "How do I pick up a parcel?",
])
def test_read_only_progress_needs_a_complete_and_unambiguous_question(query):
    assert not catch_up(query)


@pytest.mark.parametrize("query", [
    "Just landed. Could you pick up where we left off?", "Hey, what have I missed while I was offline?",
    "Where do we stand with our shipment today?", "Have we heard back?", "كم مورد باقي ما رد؟",
    "انقطع الاتصال. وين وقفنا؟", "أنا رجعت، مين اللي رد علينا؟", "When's the next follow-up?",
    "متى موعد المتابعة القادمة؟", "Who’s waiting, المورد أ ولا ب؟", "رجعت، any news from the suppliers?",
])
def test_phrasing_is_independent_of_the_case_answers(query):
    assert catch_up(query)


def _ask(x, text, *, desk=True):
    previous = x.read()["revision"]
    result = x.chat(text)
    turn = result["messages"][-1]
    assert turn["tool"] == "negotiation_progress" and turn["read_only"]
    assert x.key[-8:] in turn["ar"] and x.key[-8:] in turn["en"]
    if desk:
        for language in ("ar", "en"):
            reply = x.desk(text, language)
            assert reply["tool"] == turn["tool"] and reply["answer"] == turn[language]
    assert x.read()["revision"] == previous
    return turn


def test_no_silent_contact_or_spurious_late_supplier_for_drafts(exporter):
    x = exporter
    x.start(channel="draft", followup_hours=2)
    assert x.chat("Pause")["paused"]
    assert "Shipment paused" in _ask(x, "هل التزمنا بشي؟", desk=False)["en"]
    assert x.chat("Resume")["gate"]["type"] == "mandate"
    assert x.chat(approve=True)["case"]["negotiation"]["status"] == "active"
    x.advance(4)
    peer = x.mandate["peers"][A]
    assert peer["next_at"] is None and len(peer["rounds"]) == 1 and not peer["reminders"]
    answer = _ask(x, "Who are we waiting on?")
    assert answer["en"].count("Unsent request for your review.") == 2
    assert "Waiting on A" not in answer["en"] and "No response" not in answer["en"]
    assert "No reminder due" in _ask(x, "متى موعد المتابعة القادمة؟")["en"]


def test_progress_separates_replied_waiting_and_optional_then_freezes_on_pause(exporter):
    x = exporter
    x.start(max_followups=1, followup_hours=2)
    a, b = x.handset(A), x.handset(B)
    a.offer(124500, 5)
    assert "Replies received from A." in _ask(x, "Have we heard back?")["en"]
    assert "Waiting on B · 1." in _ask(x, "كم مورد باقي ما رد؟")["en"]
    assert "Next possible reminder · B" in _ask(x, "متى التذكير التالي؟")["en"]
    assert x.chat("Pause")["paused"]
    before = b.state()["messages"]
    x.advance(3)
    assert b.state()["messages"] == before
    assert "Shipment paused" in _ask(x, "أنا رجعت. وين وصلنا؟", desk=False)["en"]
    assert x.chat("Resume")["gate"]["type"] == "mandate"
    assert b.state()["paused"]
    assert "Negotiation paused" in _ask(x, "Have we committed to anything?")["en"]
    assert x.chat(approve=True)["case"]["negotiation"]["status"] == "active"
    assert not b.state()["paused"] and b.state()["messages"] == before
    b.offer(129000, 6)
    reply = _ask(x, "Who hasn't answered us yet?")
    assert "No required reply outstanding" in reply["en"]
    assert "No supplier selected" in reply["en"] and "No order placed" in reply["en"]
    x.choose()
    assert "selected for inspection" in _ask(x, "Which quote have I signed off on?")["en"]
    assert x.execute(x.inspection()).is_success
    assert "before sealing" in _ask(x, "شو باقي علي؟")["en"]
    assert x.chat(approve=True)["case"]["state"] == "PACK_GENERATED"
    assert "Review copy sealed" in _ask(x, "I'm back. Did we hear back?")["en"]


def test_progress_reports_expiry_and_does_not_reopen_any_route(exporter):
    x = exporter
    x.start()
    phone = x.handset(A)
    x.advance(72)
    assert "no longer current" in _ask(x, "Can we pick up where we left off?")["en"]
    assert x.mandate["status"] == "expired" and not phone.client.get(GUEST + "/current").is_success


def test_progress_reports_approval_loss_and_ignores_old_codes(exporter):
    x = exporter
    defaults = x.state()["data"]["defaults"]
    x.act("propose", terms={**defaults, "max_extra_aed": 15000, "approved": [A, B]})
    assert "Draft only" in _ask(x, "What is holding this up?")["en"]
    gate = x.web.get(CASES + "/chat/state").json()["gate"]
    assert not x.chat("Don't approach Supplier B. Any updates?").get("gate")
    assert "no longer current" in _ask(x, "What have I missed?")["en"]
    x.chat(gate["command"])
    assert x.mandate["status"] == "stale"
    assert not any(p["rounds"] for p in x.mandate["peers"].values())
