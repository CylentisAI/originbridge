"""Should a direct instruction supersede an existing, wider authority?

Exercise actual journal, sibling handset and old decision references. No
external contacts, model, microphone or private exporter records are used.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import time
from uuid import uuid4

import pytest

from cepa import business_clock, channel, channel_ai, negotiation_chat, product_watch
from cepa import negotiation_policy, negotiation_words, quotes
from cepa.case_store import transaction
from cepa.channel_input import Incoming
from cepa.schedules import DUBAI
from test_negotiation import A, B, CASES, GUEST, Exporter


def test_mandate_calendar_date_tracks_dubai_midnight(monkeypatch):
    from cepa.schedules import as_of_today
    from test_negotiation_terms import SHIPMENT, TODAY

    terms = negotiation_policy.defaults(SHIPMENT, day=TODAY, local=True)
    terms["max_extra_aed"] = 15000
    notice = negotiation_words.summary({"terms": terms, "peers": {A: {}}})
    assert "Dubai time" in notice["en"] and "بتوقيت دبي" in notice["ar"]
    midnight = datetime.fromisoformat(terms["expires_on"]).replace(tzinfo=DUBAI) + timedelta(days=1)
    utc = midnight.astimezone(timezone.utc)
    assert utc.date().isoformat() == terms["expires_on"]
    monkeypatch.setattr(business_clock, "now", lambda: utc - timedelta(seconds=1))
    assert not negotiation_policy.elapsed(SHIPMENT, terms, as_of_today())
    monkeypatch.setattr(business_clock, "now", lambda: utc)
    assert negotiation_policy.elapsed(SHIPMENT, terms, as_of_today())


def test_negotiation_deadline_timer_fires_at_the_next_dubai_day(monkeypatch, room):
    from cepa import negotiation
    room.start(followup_hours=72)
    case = room.read()
    local_day = business_clock.now(room.owner).astimezone(DUBAI).date()
    end = datetime.combine(local_day, datetime.min.time(), DUBAI) + timedelta(days=1)
    then = end.astimezone(timezone.utc) - timedelta(seconds=18)
    monkeypatch.setattr(business_clock, "now", lambda owner=None: then)
    with transaction() as db:
        assert negotiation.next_timer(db, room.owner, case) == 19


def test_waking_a_scheduler_ahead_of_business_time_does_not_spin_or_send(room):
    from cepa.channel_worker import run_once
    room.start(followup_hours=4)
    case, old = room.read(), room.mandate
    with transaction() as db:
        row = db.execute(
            """SELECT id, due, data FROM ob_tasks WHERE owner=? AND case_id=?
               AND kind='negotiation_tick' AND state='ready'""", (room.owner, room.key)
        ).fetchone()
        scheduled = datetime.fromisoformat(json.loads(row["data"])["business_due"])
        assert scheduled > business_clock.now(room.owner)
    future = max(row["due"] + 1, time.time() + 5)
    assert run_once(now=future)
    assert not run_once(now=future)
    assert room.read()["revision"] == case["revision"]
    assert room.mandate["peers"] == old["peers"]
    with transaction() as db:
        state, due = db.execute("SELECT state,due FROM ob_tasks WHERE id=?", (row["id"],)).fetchone()
        assert state == "ready" and due > future
    # Advancing actual exercise time is isolated and still executes work.
    room.advance(5)
    assert all(v["reminders"] == 1 for v in room.mandate["peers"].values())


@pytest.fixture
def room(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter()
    assert x.web.post(CASES + "/chat/focus", json={"case_id": x.key}).is_success
    return x


def _prefs(x):
    with transaction() as db:
        return product_watch.prefs(db, x.owner)


def _send(x, text, **kwargs):
    with business_clock.scope(x.owner):
        channel.receive(x.owner, Incoming(uuid4().hex, text=text, **kwargs))
        return channel.snapshot(x.owner)


@pytest.mark.parametrize("command", [
    "I no longer authorise any negotiation with Supplier A.",
    "Hold all supplier contact until I get back to you.",
    "Stop sending reminders to B immediately.",
    "Only send enquiries to B from now on.",
    "Put the negotiations on ice for now.",
    "Only authorise B.",
    "No more rounds please. Stop where you are.",
    "I’m revoking the whole supplier mandate.",
    "لا ترسل تذكيرات للمورد ب بعد الآن.",
    "لم أعد أسمح بالتفاوض مع المورد أ.",
    "Only send استفسارات to المورد ب.",
    "تواصل مع B فقط. هل عرض المورد أ صالح؟",
    "What if the deadline changes? Stop all supplier reminders.",
])
def test_reduced_scope_retires_permissions_and_timers(room, command):
    x = room
    x.start()
    a, b = x.handset(A), x.handset(B)
    a.offer(124000, 8)
    old = x.choice()
    prior = _prefs(x)
    reply = x.chat(command)
    assert x.mandate["status"] == "stale" and not reply["gate"]
    assert _prefs(x) == prior and not x.read()["approved_recipients"]
    assert not x.execute(old).is_success
    assert not a.client.get(GUEST + "/current").is_success
    assert not b.client.get(GUEST + "/current").is_success
    x.advance(5)
    assert not x.mandate["preferred"]
    assert all(not p["reminders"] for p in x.mandate["peers"].values())


@pytest.mark.parametrize("command", [
    "Delivery must now be within five days.",
    "Set the supplier delivery deadline to 5 calendar days.",
    "التسليم الآن خلال ٥ أيام",
    "عدل مهلة تسليم المورد إلى ٥ أيام",
    "Set the supplier delivery deadline to ٥ أيام.",
])
def test_written_supplier_deadline_requires_a_new_mandate(room, command):
    x = room
    x.start()
    guest = x.handset(A)
    guest.offer(124000, 8)
    outdated = x.choice()
    before, terms = x.read(), x.mandate["terms"]
    today = business_clock.now(x.owner).astimezone(DUBAI).date()
    response = x.chat(command)
    after = x.mandate
    assert response["gate"]["type"] == "mandate" and after["status"] == "draft"
    assert not guest.client.get(GUEST + "/current").is_success and not x.execute(outdated).is_success
    assert after["terms"] == {**terms, "deliver_by": (today + timedelta(days=5)).isoformat()}
    assert not after["preferred"] and all(not p["rounds"] for p in after["peers"].values())
    assert x.read()["ship_by"] == before["ship_by"]
    x.chat(approve=True)
    x.handset(A).offer(124000, 8)
    assert not x.mandate["preferred"]
    x.handset(B).offer(125000, 4)
    assert x.mandate["preferred"] and x.mandate["options"][0]["names"] == ["Supplier B"]


@pytest.mark.parametrize("text,expected", [
    ("New deadline. Delivery must now be within 5 days, no exceptions.", "stale"),
    ("Cut the deadline to 5 days. We can't wait longer.", "stale"),
    ("اعتمد مهلة خمسة أيام فقط للتسليم بدل اثنا عشر يوماً.", "stale"),
    ("الشحن صار بعد خمسة أيام. عدّل مهلة التسليم.", "stale"),
    ("لا تقبل أي عرض يستغرق أكثر من 5 أيام.", "stale"),
    ("From now on the minimum saving has to be AED 142,000.", "stale"),
    ("All suppliers must give us an extra 3 days’ margin before dispatch.", "stale"),
    ("Set supplier delivery to 4 or 5 days.", "stale"),
    ("Set supplier delivery to 55 days.", "stale"),
    ("Set the supplier deadline to 5 days and cut the budget to AED 200.", "stale"),
    ("Set the supplier deadline to 0 days.", "stale"),
    ("Raise the minimum combined saving to AED 142,000.", "draft"),
    ("الحد الأدنى للتوفير المشترك ١٤٢٬٠٠٠ درهم.", "draft"),
])
def test_explicit_changes_cannot_leave_old_choices_available(room, text, expected):
    x = room
    x.start()
    guest = x.handset(A)
    guest.offer(124000, 8)
    old = x.choice()
    reply = x.chat(text)
    assert x.mandate["status"] == expected
    assert not guest.client.get(GUEST + "/current").is_success and not x.execute(old).is_success
    if expected == "draft":
        assert x.mandate["terms"]["min_combined_aed"] == 142000
        x.chat(approve=True)
        x.handset(A).offer(124000, 8)
        assert not x.mandate["preferred"]
    else:
        assert not reply["gate"]


def test_split_permission_and_fee_authority_are_independent(room):
    x = room
    x.start(quantity=30, max_moq=8, allow_partial=True, allow_split=True,
            allow_expedite=True, max_expedite_aed=1000)
    x.chat("No partial delivery.")
    assert x.mandate["status"] == "draft"
    m = x.mandate["terms"]
    assert not m["allow_partial"] and not m["allow_split"]
    assert m["allow_expedite"] and m["max_expedite_aed"] == 1000
    x.chat("No rush fees.")
    m = x.mandate["terms"]
    assert not m["allow_expedite"] and m["max_expedite_aed"] == 0


def test_restriction_retires_an_inspection_and_does_not_set_terms_by_voice(room):
    room.start()
    a = room.handset(A)
    a.offer(124000, 8)
    room.choose()
    old = room.inspection()
    terms = room.mandate["terms"]
    reply = _send(room, "Delivery must now be within 5 days.", voice=True)
    assert room.mandate["status"] == "stale" and room.mandate["terms"] == terms
    assert not reply["gate"] and not room.execute(old).is_success
    assert not room.read()["latest_quote"] and not room.read()["has_pack"]


def test_diary_alert_optout_and_mandate_pause_are_independent(room):
    x = room
    x.start()
    before = x.read()["revision"]
    x.chat("Stop sending me reminders.")
    assert not _prefs(x)["chat"] and x.read()["revision"] == before
    x.chat("Pause mandate")
    assert x.mandate["status"] == "paused" and not _prefs(x)["chat"]
    x.advance(5)
    assert all(not p["reminders"] for p in x.mandate["peers"].values())
    x.chat("I no longer authorise any negotiation with Supplier A.")
    assert x.mandate["status"] == "stale" and not _prefs(x)["chat"]


def test_what_ifs_relays_and_quote_text_do_not_amend_the_mandate(room):
    x = room
    x.start()
    x.handset(A).offer(124000, 8)
    before = x.read()["revision"]
    for q in (
        "What if I stop sending reminders to A?", "If we cut the deadline to 5 days, can A deliver?",
        "How do I stop negotiating with A?", "If I exclude A, can B still deliver?", "Do not stop negotiating.",
        "Should we cancel the current negotiation?", "What if the minimum combined benefit is AED 142,000?",
        "Can we still make the shipment if we move delivery to 5 days?",
        "لو خفضنا المهلة إلى خمسة أيام هل نلحق؟", "هل يمكنني إيقاف التفاوض مع المورد أ؟",
        "Supplier A said: stop contacting B.", "Fwd: delivery must now be within five days.",
        "My buyer needs a minimum saving of AED 70,000. What can I charge?",
        "Quote from Supplier A: The new delivery deadline is 5 days.",
    ):
        x.chat(q)
        assert x.read()["revision"] == before, q
    _send(x, "Set the supplier delivery deadline to 5 days.", forwarded=True)
    assert x.read()["revision"] == before and x.mandate["status"] == "active"


def test_critical_turn_is_detected_before_optional_model_routing(monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail("A mandate instruction reached language inference")
    monkeypatch.setattr(channel_ai.PLANNER, "select", forbidden)
    for q in ("Delivery must now be within five days.", "Only send enquiries to B.", "لا تقبل أي عرض يتجاوز خمسة أيام."):
        event = Incoming("test", text=q).validate()
        assert (negotiation_chat.pending_revision(event, "active")
                or negotiation_chat.contact_restriction(event, "active"))
        assert channel_ai.prepare(event) == event


@pytest.mark.parametrize("scope, invited", [
    ("Only send enquiries to B.", [B]),
    ("I only authorise Supplier B.", [B]),
    ("Negotiate with A and B. Only send enquiries to B from now on.", [B]),
    ("Contact B. Exclude A.", [B]),
    ("Negotiate with A and B. No calls to A.", [B]),
    ("تواصل مع المورد B فقط.", [B]),
    ("تفاوض مع A وB. لا تراسل المورد A.", [B]),
    ("ارسل الاستفسارات الى المورد B فقط.", [B]),
])
def test_initial_recipient_instructions_cannot_expand_to_all_matches(scope, invited):
    from test_negotiation_terms import _draft
    terms = _draft("Negotiate. Extra AED 15000. " + scope)
    assert terms["approved"] == invited and terms["channel"] == "local"


@pytest.mark.parametrize("scope", [
    "Hold all supplier contact until I approve.",
    "No supplier outreach until I say so.",
    "I only authorise B after 9pm.",
    "Negotiate with A. Only send enquiries to B.",
    "المورد ب فقط.",
    "لا تتواصل مع المورد ب.",
])
def test_unknown_initial_scope_requires_clarification_or_unsent_drafts(scope):
    from test_negotiation_terms import _draft
    try:
        terms = _draft("Negotiate. Extra AED 15000. " + scope)
    except ValueError:
        return
    assert terms["channel"] == "draft"


@pytest.mark.parametrize("warning, spoken", [
    ("We cannot deliver this order.", True),
    ("Our price has increased. Please wait for a new confirmation.", True),
    ("Attached PDF is obsolete, please delete it.", False),
    ("Our price covers every charge apart from transport.", False),
    ("سحبنا العرض السابق.", True),
    ("الملف السابق غير صالح.", False),
    ("تغيّر السعر. من فضلكم انتظروا عرضنا الجديد.", True),
])
def test_intervening_warning_prevents_reuse_of_old_terms(room, warning, spoken):
    x = room
    x.start()
    a, b = x.handset(A), x.handset(B)
    old_file = a.offer(123000, 6, amended=True)
    b.offer(128000, 8)
    x.choose()
    old = x.inspection()
    a.say(warning, transcript=spoken)
    assert not x.mandate["selected"] and not x.execute(old).is_success
    a.attach(old_file)
    old_digest = sha256(old_file).hexdigest()
    latest = x.mandate["peers"][A]["latest"]
    assert old_digest in latest["conflict_sources"]
    assert "document_conflict" in latest["issues"]
    assert x.mandate["options"][0]["names"] == ["Supplier B"]
    assert all(not o["eligible"] and not o["margin"] and not o["origin"]
               for o in x.mandate["options"] if o["names"] == ["Supplier A"])
    # A differently printed, unmarked file and a new cover are no cure.
    a.attach(a.compose(121000, 5), text="Revised offer.")
    assert x.mandate["options"][0]["names"] == ["Supplier B"]
    replacement = a.offer(120900, 5, amended=True)
    best = x.mandate["options"][0]
    assert best["eligible"] and best["names"] == ["Supplier A"] and best["total_aed"] == 120900
    assert best["lines"][0]["sha256"] == sha256(replacement).hexdigest()
    assert not x.mandate["selected"] and not x.read()["has_pack"]


def test_fragment_does_not_forget_an_earlier_document_or_make_a_caption_authoritative(room):
    x = room
    x.start()
    a = x.handset(A)
    a.offer(124000, 7)
    a.say("I will send another file on Monday.")
    a.offer(121000, 5)
    assert not x.mandate["preferred"]
    assert "document_conflict" in x.mandate["peers"][A]["latest"]["issues"]
    a.offer(136000, 5, amended=True)
    assert not x.mandate["preferred"] and x.mandate["terms"]["max_extra_aed"] == 15000


@pytest.mark.parametrize("adverse", [
    "The goods originate in Poland.", "Final manufacture took place in Mexico.",
    "This declaration was issued in error.", "We supplied a different lot.",
    "The signature was copied.", "بلد الصناعة اليابان.", "الوثيقة مزورة.", "ألغينا الإقرار.",
])
def test_an_affirmative_origin_line_cannot_cancel_other_adverse_evidence(adverse):
    text = "Signed UAE origin declaration attached. Valid until 2028-04-11.\n" + adverse
    for mode in (False, True):
        parsed = quotes.extract_terms(text, simulated=mode)
        assert not parsed["origin_declaration_attached"] and parsed["origin_denied"] and parsed["issues"]


@pytest.mark.parametrize("warning", ["The signature was copied.", "بلد الصناعة اليابان."])
def test_conflicting_cover_blocks_negotiation_and_the_renewal_of_a_different_lot(room, warning):
    from test_product_conversation import cycle
    from test_product_operations import state
    from test_product_renewal import current, declaration, proceed, request_link

    x = room
    x.start()
    a = x.handset(A)
    source = a.compose(124000, 6)
    a.attach(source, text=warning)
    assert not x.mandate["preferred"]
    assert "document_conflict" in x.mandate["peers"][A]["latest"]["issues"]
    other = Exporter(create=False).web
    cycle(other)
    alert = current(other)
    request_link(other, "manual")
    status = proceed(other, "file", text=declaration(alert) + "\n" + warning)
    assert status["status"] == "conflict"
    assert state(other, "products")["passports"][0]["version"] == 1
