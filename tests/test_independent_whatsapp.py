"""Independent, offline WhatsApp contract and recovery checks.

All addresses, messages and shared journals are synthetic. We verify the HTTP
ingress and the durable worker separately, without application lifespan or a
provider client. The disposable signature fixture only exists in this process.
"""
from __future__ import annotations

import base64
from hashlib import sha256
import hmac
from http.client import IncompleteRead
import json
from pathlib import Path
import secrets
from types import SimpleNamespace
import time

import pytest
from fastapi.testclient import TestClient

from cepa import negotiation, ops_store, paired, whatsapp_graph as graph
from cepa.case_store import get_case, list_cases, transaction
from cepa.channel_worker import run_once
from cepa.negotiation_link import pending_evidence
from cepa.schedules import as_of_today
from cepa.web_app import app

PHONE, SECOND, A, B = (f"9710000000{i:02}" for i in range(71, 75))
BUSINESS = "990000071"
SID_A, SID_B = "AE-SAMPLE-A", "AE-SAMPLE-B"
LINK = "/api/cases/ops/whatsapp-link"
SESSION = "/api/cases/ops/session"
WEBHOOK = "/api/webhooks/whatsapp"
SHEET = Path(__file__).resolve().parents[1] / "cepa" / "static" / "OriginBridge-shipment.xlsx"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Recorder:
    def __init__(self, key):
        self.key = key
        self.client = TestClient(app)
        self.in_count = 0
        self.files = {}
        self.sent = []
        self.reads = []
        self.spec = graph.Sandbox(BUSINESS, frozenset({PHONE, SECOND}), {SID_A: A, SID_B: B})

    def for_exporters(self, monkeypatch):
        monkeypatch.setenv("ORIGINBRIDGE_WHATSAPP_MODE", "exporter")
        self.spec = graph.Sandbox(BUSINESS, frozenset({PHONE, SECOND}), {}, mode="exporter")

    def message(self, text="", *, phone=PHONE, when=None, reply=None, action=None, media=None):
        self.in_count += 1
        event = {"id": f"wamid.i{self.in_count}", "from": phone,
                 "timestamp": str(int(time.time() if when is None else when))}
        if reply:
            event["context"] = {"id": reply}
        if action:
            event.update(type="interactive", interactive={"type": "button_reply",
                         "button_reply": {"id": action, "title": "Review"}})
        elif media is not None:
            event.update(media)
        else:
            event.update(type="text", text={"body": text})
        return event

    def post(self, *events, statuses=(), business=BUSINESS, signed=True):
        value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": business},
                 "messages": list(events), "statuses": list(statuses)}
        payload = {"object": "whatsapp_business_account",
                   "entry": [{"changes": [{"field": "messages", "value": value}]}]}
        blob = json.dumps(payload, ensure_ascii=False).encode()
        signature = "sha256=" + hmac.new(self.key.encode(), blob, sha256).hexdigest()
        response = self.client.post(WEBHOOK, content=blob,
                                    headers={"X-Hub-Signature-256": signature if signed else ""})
        assert response.status_code == (200 if signed else 403)
        return response.json()

    def step(self, text="", **kw):
        event = self.message(text, **kw)
        result = self.post(event)
        assert result["handled_count"] == 1
        self.drain()
        return event

    def send(self, address, payload):
        mid = f"wamid.o{len(self.sent)+1}"
        self.sent.append((mid, address, payload))
        return graph.Receipt(mid, "accepted")

    def file(self, data, *, name, mime, kind="document"):
        media_id = str(3100 + len(self.files))
        item = {"id": media_id, "mime_type": mime,
                "sha256": base64.b64encode(sha256(data).digest()).decode()}
        self.files[media_id] = ({**item, "file_size": len(data)}, data)
        return {"type": kind, kind: {**item, **({"filename": name} if kind == "document" else {})}}

    def retrieve(self, media_id):
        self.reads.append(media_id)
        return self.files[media_id]

    def drain(self, advance=0):
        for _ in range(100):
            if not (run_once(remote=True, now=time.time()+advance, client=self)
                    or run_once(now=time.time()+advance)):
                return
        pytest.fail("Unexpected worker loop.")

    def owner(self, phone=PHONE):
        with transaction() as db:
            return paired.owner_for(db, self.spec, phone)

    def case(self, phone=PHONE):
        owner = self.owner(phone)
        return get_case(list_cases(owner=owner)[0]["case_id"], owner=owner)

    def texts(self, phone=PHONE):
        return [p["text"]["body"] for _, recipient, p in self.sent
                if recipient == phone and p["type"] == "text"]

    def decision(self):
        mid, _, payload = next(row for row in reversed(self.sent)
                               if row[1] == PHONE and row[2]["type"] == "interactive")
        action = payload["interactive"]["action"]["buttons"][0]["reply"]["id"]
        return self.message(reply=mid, action=action)

    def negotiate(self):
        for phone, suffix in ((A, "A"), (B, "B")):
            self.step(f"JOIN TEST {suffix}", phone=phone)
        self.step("Demo serum paired")
        self.step("Negotiate with A and B, extra AED 15000, 4 rounds.")
        assert self.case()["negotiation"]["status"] == "draft"
        self.post(self.decision())
        self.drain()
        assert self.case()["negotiation"]["status"] == "active"
        return {who: mid for mid, who, _ in self.sent if who in {A, B}}

    def boundary(self, phone=PHONE):
        with transaction() as db:
            return db.execute("SELECT changed FROM ob_wa_cutovers WHERE account=? AND subject=?",
                              (self.spec.account, self.spec.subject(phone))).fetchone()[0]

    def claim(self, *, when=None):
        """Start a fresh synthetic private journal and prove control of the test phone."""
        web = TestClient(app)
        before = web.get(SESSION).json()
        upgrade = web.post(SESSION, json={"action": "private", "confirm": True, "days": 30,
                                         "room": before["kind"], "revision": before["revision"]})
        assert upgrade.is_success
        request = web.post(LINK, json={"action": "begin", "days": 1, "confirm": True})
        assert request.is_success
        self.step(request.json()["command"], when=when)
        claim = web.get(LINK).json()
        return web, {"action": "confirm", "link_id": claim["id"], "claim_id": claim["claim"], "confirm": True}

    def link(self, *, when=None):
        web, confirm = self.claim(when=when)
        confirmation = web.post(LINK, json=confirm)
        assert confirmation.is_success and confirmation.json()["state"] == "linked"
        return web


@pytest.fixture
def wa(monkeypatch):
    def forbid(*_, **__):
        pytest.fail("Provider network must remain disabled.")

    monkeypatch.setattr(graph, "build_opener", forbid)
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "0")
    monkeypatch.setenv("ORIGINBRIDGE_WHATSAPP_MODE", "sandbox")
    monkeypatch.delenv("WHATSAPP_STATUS_TEMPLATES", raising=False)
    monkeypatch.delenv("WHATSAPP_SUPPORT_CONTACT", raising=False)
    recorder = Recorder(secrets.token_hex(16))
    monkeypatch.setenv("WHATSAPP_APP_SECRET", recorder.key)
    monkeypatch.setattr(graph.Sandbox, "configured", classmethod(lambda cls: recorder.spec))
    return recorder


def test_delayed_message_from_before_pairing_never_enters_new_journal(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    older = wa.message("Demo serum 9 days", when=time.time()-600)
    journal = wa.link()
    owner = wa.owner()
    assert owner != wa.spec.owner(PHONE)
    wa.post(older)
    wa.drain()
    assert list_cases(owner=owner) == []
    assert journal.get("/api/cases").json()["cases"] == []
    wa.step("Demo serum 14 days", when=time.time()+1)
    assert len(list_cases(owner=owner)) == 1


def test_delayed_supplier_join_cannot_reverse_a_later_stop(wa):
    t = int(time.time()) - 30
    wa.step("JOIN TEST A", phone=A, when=t)
    delayed = wa.message("JOIN TEST A", phone=A, when=t+2)
    wa.step("STOP", phone=A, when=t+12)
    wa.post(delayed)
    wa.drain()
    with transaction() as db:
        assert paired.blocked(db, wa.spec, A)
    assert len(wa.texts(A)) == 1


def test_delayed_message_from_before_stop_does_not_replay_after_restart(wa):
    t = int(time.time()) - 30
    wa.step("Hello", when=t)
    older = wa.message("Demo serum", when=t+2)
    wa.step("STOP", when=t+10)
    wa.step("START", when=t+20)
    wa.post(older)
    wa.drain()
    assert not list_cases(owner=wa.owner())
    wa.step("Demo serum")
    assert len(list_cases(owner=wa.owner())) == 1


def test_read_receipt_alone_informs_exporter_once_even_if_delivered_is_omitted(wa):
    sent = wa.negotiate()
    before = len(wa.sent)
    success = {"id": sent[A], "recipient_id": A, "timestamp": str(int(time.time())), "status": "read"}
    wa.post(statuses=[success, success, {**success, "status": "sent"}])
    wa.drain()
    assert any(who == PHONE and "delivery" in str(payload).lower()
               for _, who, payload in wa.sent[before:])
    count = len(wa.sent)
    wa.post(statuses=[{**success, "status": "delivered"}])
    wa.drain()
    assert len(wa.sent) == count


def _unlink(journal):
    current = journal.get(LINK).json()
    response = journal.post(LINK, json={"action": "unlink", "link_id": current["id"], "confirm": True})
    assert response.is_success and response.json()["state"] == "disconnected"


def _sheet(wa):
    return wa.file(SHEET.read_bytes(), name="fictional.xlsx", mime=XLSX)


@pytest.mark.parametrize("phone,opt_in", [(PHONE, "START"), (A, "JOIN TEST A")])
def test_consent_change_whole_seconds_prefer_stop_even_when_join_arrives_later(wa, phone, opt_in):
    t = int(time.time()) - 60
    wa.step(opt_in, phone=phone, when=t-1)
    wa.step("STOP", phone=phone, when=t)
    before = len(wa.sent)
    result = wa.post(wa.message(opt_in, phone=phone, when=t))
    assert result["handled_count"] == 0 and result["ignored_at_boundary"] == 1
    wa.drain()
    with transaction() as db:
        assert paired.blocked(db, wa.spec, phone)
    assert len(wa.sent) == before

    wa.step(opt_in, phone=phone, when=t+1)
    with transaction() as db:
        assert not paired.blocked(db, wa.spec, phone)
    # Re-entry is a second boundary, distinct from the earlier STOP.
    equal = wa.message(media=_sheet(wa), phone=phone, when=t+1)
    assert wa.post(equal)["ignored_at_boundary"] == 1
    wa.drain()
    assert not wa.reads
    wa.step("STOP", phone=phone, when=t+1)
    with transaction() as db:
        assert paired.blocked(db, wa.spec, phone)


def test_same_second_pairing_ignores_data_without_establishing_alias_or_opening_window(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    wa.link()
    owner = wa.owner()
    boundary = wa.boundary()
    with transaction() as db:
        last = paired.sender(db, owner)["last_in"]
    text = {**wa.message("Demo serum", when=boundary), "from_user_id": "AE.Previous99"}
    file = wa.message(media=_sheet(wa), when=boundary)
    count = len(wa.sent)
    result = wa.post(text, file)
    assert result == {"ok": True, "handled_count": 0, "results": [], "ignored_at_boundary": 2}
    wa.drain()
    assert len(wa.sent) == count and not wa.reads
    with transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_wa_aliases").fetchone()
        assert paired.sender(db, owner)["last_in"] == last
        assert not db.execute("SELECT 1 FROM ob_tasks WHERE owner=?", (owner,)).fetchone()
    # A distinct later direct message is eligible. A status never establishes the alias.
    fresh = {**wa.message("Demo serum", when=boundary+1), "from_user_id": "AE.Current17"}
    assert wa.post(text, fresh, fresh)["ignored_at_boundary"] == 1
    wa.drain()
    assert len(list_cases(owner=owner)) == 1
    with transaction() as db:
        assert paired.observed_address(db, wa.spec, {"recipient_user_id": "AE.Current17"}, status=True) == PHONE


@pytest.mark.parametrize("busy", [False, True])
def test_confirming_link_retires_pending_standalone_media_without_reassigning_it(wa, monkeypatch, busy):
    wa.for_exporters(monkeypatch)
    journal, confirm = wa.claim()
    media = wa.message(media=_sheet(wa))
    assert wa.post(media)["handled_count"] == 1
    old = wa.owner()
    if busy:
        original = wa.retrieve

        def finish_with_browser_change(media_id):
            assert journal.post(LINK, json=confirm).is_success
            return original(media_id)

        monkeypatch.setattr(wa, "retrieve", finish_with_browser_change)
    else:
        assert journal.post(LINK, json=confirm).is_success
    wa.drain()
    assert wa.owner() != old
    assert not list_cases(owner=wa.owner()) and not list_cases(owner=old)
    with transaction() as db:
        pending = db.execute("SELECT state,data FROM ob_tasks WHERE owner=? AND kind='inbound' ORDER BY id DESC",
                             (old,)).fetchone()
        assert (pending["state"], pending["data"]) == ("retired", "{}")
    assert wa.post(media)["results"] == [{"state": "HANDLED", "sent": False}]
    wa.drain()
    assert len(wa.reads) == int(busy)


def test_earlier_journal_media_never_leaks_into_replacement_or_standalone(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    journal = wa.link()
    old = wa.owner()
    previous = wa.message(media=_sheet(wa), when=wa.boundary()+1)
    wa.post(previous)
    _unlink(journal)
    assert wa.owner() == wa.spec.owner(PHONE)
    late = wa.message("Demo serum 15 days", when=wa.boundary())
    assert wa.post(late)["ignored_at_boundary"] == 1
    replacement = wa.link(when=wa.boundary()+1)
    assert old != wa.owner() and wa.owner() != wa.spec.owner(PHONE)
    wa.post(previous, late)
    wa.drain()
    assert not wa.reads
    assert all(not list_cases(owner=k) for k in (old, wa.owner(), wa.spec.owner(PHONE)))
    wa.step("Demo serum", when=wa.boundary()+2)
    assert not journal.get("/api/cases").json()["cases"]
    assert len(replacement.get("/api/cases").json()["cases"]) == 1


def test_closed_journal_rejects_old_alias_even_after_live_association_expires(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    uid = "AE.Broker17"
    initial = {**wa.message("Help"), "from_user_id": uid}
    wa.post(initial)
    wa.drain()
    journal = wa.link()
    _unlink(journal)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_wa_aliases SET expires=unixepoch()-1")
        paired.expire_links(db)
        assert not db.execute("SELECT 1 FROM ob_wa_aliases").fetchone()
    event = wa.message("Demo serum", when=wa.boundary())
    del event["from"]
    event["from_user_id"] = uid
    # The public route may legitimately recognise a BSUID on its own now.
    wa.spec = graph.Sandbox(BUSINESS, frozenset(), {}, mode="exporter")
    assert wa.post(event)["ignored_at_boundary"] == 1
    assert not list_cases(owner=wa.spec.owner(uid))


def test_no_media_read_for_retired_provider_role_or_business(wa):
    first = wa.message(media=_sheet(wa))
    wa.post(first)
    account = wa.spec
    wa.spec = graph.Sandbox("990000072", frozenset({PHONE, SECOND}), {})
    wa.drain()
    assert not wa.reads and not wa.sent
    assert wa.post(wa.message("Hello"), business=BUSINESS)["handled_count"] == 0
    wa.spec = account
    assert wa.post(first)["results"] == [{"state": "HANDLED", "sent": False}]
    second = wa.message(media=_sheet(wa))
    wa.post(second)
    wa.spec = graph.Sandbox(BUSINESS, frozenset({SECOND}), {SID_A: PHONE})
    wa.drain()
    assert not wa.reads and not wa.sent
    assert not list_cases(owner=account.owner(PHONE))


def test_reordered_batch_inside_current_consent_remains_eligible_and_deduplicated(wa):
    t = int(time.time()) - 90
    wa.step("STOP", when=t)
    wa.step("START", when=t+10)
    recent = wa.message("مساعدة", when=t+50)
    older = wa.message("Demo serum", when=t+20)
    peer = wa.message("Demo serum", when=t+25, phone=SECOND)
    assert wa.post(older, signed=False).get("detail")
    assert wa.post(older, business="123456")["handled_count"] == 0
    wa.post(recent, older, older, peer)
    wa.drain()
    assert len(list_cases(owner=wa.owner())) == len(list_cases(owner=wa.owner(SECOND))) == 1
    assert wa.case()["case_id"] != wa.case(SECOND)["case_id"]
    with transaction() as db:
        assert paired.sender(db, wa.owner())["last_in"] == t+50
    before = len(wa.sent)
    assert [r["state"] for r in wa.post(older, peer)["results"]] == ["HANDLED"] * 2
    wa.drain()
    assert len(wa.sent) == before


def test_upgrade_quarantines_pending_media_and_does_not_reopen_the_boundary(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    wa.link()
    event = wa.message(media=_sheet(wa), when=wa.boundary()+1)
    wa.post(event)
    with transaction(write=True) as db:
        # A pre-upgrade active link had no recorded activation time. Its old
        # pending work predates the first reliably observed current authority.
        db.execute("DELETE FROM ob_wa_cutovers")
        db.execute("""UPDATE ob_tasks SET data=json_set(data, '$.message.timestamp', ?)
                      WHERE state='ready' AND kind='inbound'""", (str(int(time.time())-20),))
    wa.drain()
    assert not wa.reads and not list_cases(owner=wa.owner())
    cutoff = wa.boundary()
    wa.step("Demo serum", when=cutoff+1)
    assert wa.boundary() == cutoff and len(list_cases(owner=wa.owner())) == 1


def test_old_boundary_digest_expires_without_cancelling_suppression(wa):
    wa.step("STOP", when=time.time()-40)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_wa_cutovers SET changed=unixepoch()-86402")
        paired.expire_links(db)
        assert not db.execute("SELECT 1 FROM ob_wa_cutovers").fetchone()
        assert paired.blocked(db, wa.spec, PHONE)
    assert wa.post(wa.message("Hello"))["handled_count"] == 0


def test_confirmed_link_same_second_stop_still_revokes_and_cancels_waiting_media(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    journal = wa.link()
    mark = wa.boundary()
    wa.post(wa.message(media=_sheet(wa), when=mark+1))
    wa.post(wa.message("STOP", when=mark))
    wa.drain()
    assert journal.get(LINK).json()["state"] == "disconnected"
    assert wa.owner() == wa.spec.owner(PHONE)
    assert not wa.reads
    with transaction() as db:
        assert paired.blocked(db, wa.spec, PHONE)


def _terms(wa, total=124000):
    return (f"All-in delivered total AED {total}. Delivery in 8 calendar days. "
            f"Signed UAE origin declaration attached. Origin declaration valid until {wa.case()['ship_by']}.")


def _offer(wa, phone=A, *, with_second=False):
    destinations = wa.negotiate()
    wa.step(_terms(wa), phone=phone, reply=destinations[phone])
    if with_second:
        wa.step(_terms(wa, 127300), phone=B, reply=destinations[B])
    assert _view(wa)["preferred"]
    return destinations, wa.decision()


def _view(wa):
    return negotiation.view("negotiate", owner=wa.owner(), case=wa.case(), passports=[],
                            day=as_of_today())["mandate"]


def _waiting(wa, supplier_id=SID_A, **override):
    c = wa.case()
    scope = dict(owner=wa.owner(), case_id=c["case_id"], mandate_id=c["negotiation"]["id"],
                 supplier_id=supplier_id)
    with transaction() as db:
        return pending_evidence(db, **{**scope, **override})


def _revision(wa, reply, *, phone=A, total=125600):
    revised = ("Revised. " + _terms(wa, total)).encode()
    return wa.message(media=wa.file(revised, name="revision.txt", mime="text/plain"), phone=phone, reply=reply)


def _attempts(wa, monkeypatch, errors):
    attempts, retrieve = [], wa.retrieve

    def observe(mid):
        attempts.append(mid)
        if errors:
            raise errors.pop(0)
        return retrieve(mid)

    monkeypatch.setattr(wa, "retrieve", observe)
    return attempts


@pytest.mark.parametrize("mode,expected", [("refused", 1), ("invalid_digest", 1),
                                           ("temporary", 3), ("truncated", 3), ("excessive_delay", 1)])
def test_direct_failed_amendment_retires_earlier_choice_and_requests_evidence(wa, monkeypatch, mode, expected):
    ids, obsolete = _offer(wa)
    faults = {
        "refused": [graph.Rejected()],
        "invalid_digest": [],
        "temporary": [graph.TemporaryRefusal(seconds=1) for _ in range(3)],
        "truncated": [IncompleteRead(b"") for _ in range(3)],
        "excessive_delay": [graph.TemporaryRefusal(seconds=7200)],
    }
    seen = _attempts(wa, monkeypatch, faults[mode])
    document = wa.file(b"%PDF-incomplete", name="price-revision.pdf", mime="application/pdf")
    if mode == "invalid_digest":
        document["document"]["sha256"] = "0"*64
    document["document"]["caption"] = "Revised. " + _terms(wa, 121900)
    incoming = wa.message(media=document, phone=A, reply=ids[A])
    wa.post(incoming, incoming)
    assert _waiting(wa)
    wa.drain(advance=180)
    assert len(seen) == expected and not _waiting(wa)
    review = _view(wa)
    assert review["peers"][SID_A]["reply_count"] == 2
    assert "unreadable" in review["peers"][SID_A]["latest"]["issues"]
    assert not review["preferred"]
    wa.post(obsolete, incoming)
    wa.drain(advance=300)
    assert not wa.case()["selected_supplier_id"] and wa.case()["state"] == "WAITING_FOR_QUOTES"
    assert len(seen) == expected
    assert _view(wa)["peers"][SID_A]["reply_count"] == 2


def test_retry_success_holds_approval_until_revised_terms_applied_exactly_once(wa, monkeypatch):
    ids, old = _offer(wa)
    seen = _attempts(wa, monkeypatch, [graph.TemporaryRefusal(seconds=180)])
    amended = _revision(wa, ids[A])
    wa.post(amended)
    wa.drain()
    assert _waiting(wa) and not _view(wa)["preferred"]
    assert not _waiting(wa, SID_B)
    assert not _waiting(wa, owner=wa.owner(SECOND))
    assert not _waiting(wa, case_id="different")
    assert not _waiting(wa, mandate_id="retired")
    wa.post(old, amended)
    wa.drain(advance=90)
    assert len(seen) == 1 and not wa.case()["selected_supplier_id"]
    assert _waiting(wa)
    wa.drain(advance=200)
    assert len(seen) == 2 and not _waiting(wa)
    corrected = _view(wa)
    assert corrected["preferred"]
    assert corrected["peers"][SID_A]["latest"]["total_aed"] == 125600
    assert corrected["peers"][SID_A]["reply_count"] == 2
    wa.post(amended, old)
    wa.drain()
    assert not wa.case()["selected_supplier_id"]
    wa.post(wa.decision())
    wa.drain()
    assert wa.case()["selected_supplier_id"] == SID_A
    assert wa.case()["latest_quote"]["quoted_price_aed"] == 125600


def test_pending_media_cannot_hold_a_competing_supplier_or_an_unrelated_reply(wa, monkeypatch):
    ids, _ = _offer(wa, with_second=True)
    assert {row["names"][0] for row in _view(wa)["options"] if row["eligible"]} == {"Supplier A", "Supplier B"}
    cross = _revision(wa, ids[B], phone=A)
    relayed = _revision(wa, ids[A])
    relayed["context"]["frequently_forwarded"] = True
    unrelated = _revision(wa, "wamid.unrelated")
    wa.post(cross, relayed, unrelated)
    assert not _waiting(wa) and not _waiting(wa, SID_B)
    wa.drain()
    assert not wa.reads
    seen = _attempts(wa, monkeypatch, [graph.TemporaryRefusal(seconds=60)])
    wa.post(_revision(wa, ids[A]))
    wa.drain()
    assert len(seen) == 1 and _waiting(wa)
    current = _view(wa)
    assert {row["names"][0] for row in current["options"] if row["eligible"]} == {"Supplier B"}
    wa.drain(advance=120)
    assert not _waiting(wa)
    assert len([row for row in _view(wa)["options"] if row["eligible"]]) == 2


def test_two_files_keep_the_hold_until_the_last_one_resolves(wa, monkeypatch):
    ids, _ = _offer(wa)
    earlier = _revision(wa, ids[A], total=125100)
    later = _revision(wa, ids[A], total=125800)
    original = wa.retrieve
    attempts = []

    def delay_second(key):
        attempts.append(key)
        if len(attempts) == 2:
            raise graph.TemporaryRefusal(seconds=90)
        return original(key)

    monkeypatch.setattr(wa, "retrieve", delay_second)
    wa.post(earlier, later)
    wa.drain()
    assert len(attempts) == 2 and _waiting(wa)
    assert not _view(wa)["preferred"]
    wa.drain(advance=100)
    assert not _waiting(wa) and len(attempts) == 3
    current = _view(wa)
    assert current["peers"][SID_A]["reply_count"] == 3
    assert current["peers"][SID_A]["latest"]["total_aed"] == 125800
    assert current["preferred"]


def test_stop_while_file_waits_retires_retry_and_cannot_be_overridden_by_late_receipt(wa, monkeypatch):
    ids, obsolete = _offer(wa)
    seen = _attempts(wa, monkeypatch, [graph.TemporaryRefusal(seconds=120)])
    pending = _revision(wa, ids[A])
    wa.post(pending)
    wa.drain()
    assert _waiting(wa)
    wa.step("STOP", phone=A)
    assert not _waiting(wa)
    wa.post(pending, obsolete, statuses=[{"id": ids[A], "recipient_id": A, "status": "read"}])
    wa.drain(advance=240)
    assert len(seen) == 1
    assert _view(wa)["peers"][SID_A]["stopped"]
    assert not wa.case()["selected_supplier_id"]


def test_interrupted_messages_post_remains_uncertain_without_replay(wa, monkeypatch):
    attempts = []

    def interrupted(_address, _payload):
        attempts.append(1)
        raise IncompleteRead(b"")

    monkeypatch.setattr(wa, "send", interrupted)
    wa.step("Hello")
    wa.drain(advance=400)
    assert len(attempts) == 1
    with transaction() as db:
        task = db.execute("SELECT state,result,tries FROM ob_tasks WHERE kind='outbound'").fetchone()
        assert tuple(task) == ("uncertain", "uncertain", 1)


def test_exporter_gets_one_safe_request_to_resend_after_exhausted_media(wa, monkeypatch):
    seen = _attempts(wa, monkeypatch, [IncompleteRead(b"") for _ in range(3)])
    event = wa.message(media=_sheet(wa))
    wa.post(event)
    wa.drain(advance=200)
    wa.post(event)
    wa.drain(advance=500)
    assert len(seen) == 3
    assert len(wa.texts()) == 1 and "attachment" in wa.texts()[0]
    assert not list_cases(owner=wa.owner())


def test_new_scoped_file_after_unreadable_revision_is_the_only_actionable_price(wa, monkeypatch):
    ids, old = _offer(wa)
    attempts = _attempts(wa, monkeypatch, [graph.TemporaryRefusal() for _ in range(3)])
    unreadable = _revision(wa, ids[A], total=123100)
    wa.post(unreadable)
    wa.drain(advance=240)
    assert "unreadable" in _view(wa)["peers"][SID_A]["latest"]["issues"]
    # A direct reply to a competing request cannot undo the hold.
    wa.post(_revision(wa, ids[B], phone=A))
    wa.drain()
    assert not _view(wa)["preferred"]
    assert len(attempts) == 3
    replacement = _revision(wa, ids[A], total=125900)
    wa.post(replacement, unreadable)
    wa.drain()
    assert len(attempts) == 4
    current = _view(wa)
    assert current["preferred"] and current["peers"][SID_A]["reply_count"] == 3
    assert current["peers"][SID_A]["latest"]["total_aed"] == 125900
    wa.post(old)
    wa.drain()
    assert not wa.case()["selected_supplier_id"]
    wa.post(wa.decision())
    wa.drain()
    assert wa.case()["latest_quote"]["quoted_price_aed"] == 125900


def test_late_former_consent_reply_never_holds_or_fetches_an_old_request(wa):
    ids, _ = _offer(wa)
    wa.step("STOP", phone=A)
    wa.step("JOIN TEST A", phone=A, when=wa.boundary(A)+1)
    stale = _revision(wa, ids[A])
    stale["timestamp"] = str(wa.boundary(A)+1)
    wa.post(stale)
    assert not _waiting(wa)
    wa.drain()
    assert not wa.reads
    assert _view(wa)["peers"][SID_A]["stopped"]


def test_read_beats_message_post_then_duplicate_late_delivery_does_not_notify_again(wa, monkeypatch):
    send = wa.send

    def early(address, payload):
        mid = send(address, payload)
        if address == A and "SIMULATED TEST" in str(payload):
            wa.post(statuses=[{"id": str(mid), "recipient_id": A, "status": "read"}])
        return mid

    monkeypatch.setattr(wa, "send", early)
    ids = wa.negotiate()
    assert sum("WhatsApp reports delivery" in text for text in wa.texts()) == 1
    wa.post(statuses=[{"id": ids[A], "recipient_id": A, "status": state}
                      for state in ("sent", "delivered", "read", "failed")])
    wa.drain()
    assert sum("WhatsApp reports delivery" in text for text in wa.texts()) == 1
    with transaction() as db:
        assert db.execute("SELECT result FROM ob_tasks WHERE external=?", (ids[A],)).fetchone()[0] == "read"
        assert not db.execute("SELECT 1 FROM ob_wa_callbacks").fetchone()


def test_an_exact_duplicate_file_releases_only_its_owning_desk_hold(wa):
    ids, _ = _offer(wa)
    accepted = _revision(wa, ids[A])
    wa.post(accepted)
    wa.drain()
    owner, other = wa.owner(), wa.owner(SECOND)
    with transaction(write=True) as db:
        for code in (owner, other):
            ops_store.ensure(db, code)

    def pulse():
        with transaction() as db:
            return tuple(ops_store.workspace(db, code)["revision"] for code in (owner, other))

    initial, untouched = pulse()
    wrong = _revision(wa, ids[B])
    wa.post(wrong)
    wa.drain()
    assert pulse() == (initial, untouched)
    copy = _revision(wa, ids[A])
    wa.post(copy, copy)
    assert _waiting(wa) and pulse() == (initial+1, untouched)
    wa.drain()
    assert not _waiting(wa)
    changed, bystander = pulse()
    assert changed > initial+1 and bystander == untouched
    assert _view(wa)["peers"][SID_A]["reply_count"] == 2


@pytest.mark.parametrize("value", [
    "", "not an address", "+0000000", "123", "+1234567890123456", "someone@localhost", "x@-.com",
    "two..dots@example.invalid", "a@bad_domain.invalid", "x@example.invalid\r\nsecond",
    "help@example.invalid,other@example.invalid", "https://example.invalid", "x"*65 + "@example.invalid",
])
def test_support_only_accepts_a_single_plain_phone_or_email(wa, monkeypatch, value):
    monkeypatch.setenv("WHATSAPP_SUPPORT_CONTACT", value)
    assert not graph.support_contact()


@pytest.mark.parametrize("valid", ["+971000000071", "971000000071", "support+desk@example.invalid"])
def test_live_graph_and_public_health_need_a_contact_without_an_actual_transport(wa, monkeypatch, valid):
    # Substitute a configuration object local to the adapter. No process
    # leaves offline mode and the test transport has no network method.
    wa.for_exporters(monkeypatch)
    config = {"CEPA_OFFLINE_ONLY": "0", "WHATSAPP_ACCESS_TOKEN": "disabled-fixture",
              "WHATSAPP_GRAPH_VERSION": "v21.0"}
    monkeypatch.setattr(graph, "os", SimpleNamespace(getenv=config.get))
    assert not graph.graph_ready()
    assert wa.client.get("/api/health").json()["outbound"] is False
    with pytest.raises(graph.Rejected):
        graph.Graph()
    config["WHATSAPP_SUPPORT_CONTACT"] = valid
    assert graph.support_contact() == valid and graph.graph_ready()
    health = wa.client.get("/api/health").json()
    assert health["outbound"] and valid not in json.dumps(health)
    monkeypatch.setattr(graph, "build_opener", lambda *_: object())
    client = graph.Graph()
    config["WHATSAPP_SUPPORT_CONTACT"] = "rotated@example.invalid"
    with pytest.raises(graph.Rejected):
        client.retrieve("100")
    config["WHATSAPP_SUPPORT_CONTACT"] = ""
    assert wa.client.get("/api/health").json()["outbound"] is False


@pytest.mark.parametrize("private", ["WHATSAPP_ACCESS_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN"])
def test_mistakenly_reused_configuration_cannot_be_published(wa, monkeypatch, private):
    value = "not-public@example.invalid"
    monkeypatch.setenv("WHATSAPP_SUPPORT_CONTACT", value)
    monkeypatch.setenv(private, value)
    assert not graph.support_contact()


@pytest.mark.parametrize("first,keyword,word", [("Hello", "HUMAN", "human"), ("مرحبا", "موظف", "موظف")])
def test_human_help_is_discoverable_once_and_contact_is_resolved_only_on_dispatch(
        wa, monkeypatch, first, keyword, word):
    wa.for_exporters(monkeypatch)
    old, current = "earlier@example.invalid", "assistance@example.invalid"
    monkeypatch.setenv("WHATSAPP_SUPPORT_CONTACT", old)
    wa.step(first)
    wa.step(first)
    assert sum("HUMAN" in body for body in wa.texts()) == 1
    assert old not in str(wa.sent)
    # The phone can explicitly ask before it has any active shipment.
    event = wa.message(keyword)
    wa.post(event)
    assert run_once(remote=True, client=wa)
    monkeypatch.setenv("WHATSAPP_SUPPORT_CONTACT", current)
    wa.drain()
    outgoing = wa.texts()[-1]
    assert word in outgoing and current in outgoing and old not in str(wa.sent)
    assert not list_cases(owner=wa.owner())
    with transaction() as db:
        for table, col in (("ob_turns", "body"), ("ob_tasks", "data"), ("ob_handled", "reply")):
            assert not db.execute(f"SELECT 1 FROM {table} WHERE instr({col}, ?) OR instr({col}, ?)",
                                  (old, current)).fetchone()


def test_discovery_does_not_modify_authority_buttons_or_other_devices(wa, monkeypatch):
    wa.for_exporters(monkeypatch)
    monkeypatch.setenv("WHATSAPP_SUPPORT_CONTACT", "assistance@example.invalid")
    wa.step("Demo serum manual")
    first = [p for _, recipient, p in wa.sent if recipient == PHONE]
    assert sum("HUMAN" in str(payload) for payload in first) == 1
    gate = next(p["interactive"] for p in first if p["type"] == "interactive")
    assert len(gate["body"]["text"]) <= 1024
    wa.post(wa.decision())
    wa.drain()
    assert wa.case()["state"] == "WAITING_FOR_QUOTES"
    wa.step("Hello", phone=SECOND)
    assert any("HUMAN" in text for text in wa.texts(SECOND))
    wa.step("HUMAN")
    assert wa.case()["conversation"]["paused"]
    assert "assistance@example.invalid" in wa.texts()[-1]


def test_opt_out_and_pause_still_run_when_support_or_outbound_transport_is_unavailable(wa):
    ids, _ = _offer(wa)
    assert ids[A] and not graph.graph_ready()
    wa.post(wa.message("STOP", phone=A), wa.message("HUMAN"))
    # No injected recorder here. The live client remains unavailable.
    for _ in range(12):
        if not run_once(remote=True):
            break
    assert wa.case()["conversation"]["paused"]
    with transaction() as db:
        assert paired.blocked(db, wa.spec, A)
        assert db.execute("SELECT 1 FROM ob_neg_stops WHERE supplier=?", (SID_A,)).fetchone()
