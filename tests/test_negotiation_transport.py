"""Signed webhook, simulated handsets and isolated shared-journal transport.

All addresses and credentials are test fixtures. Nothing opens a network connection.
"""
from hashlib import sha256
from io import BytesIO
import json
import time
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from cepa import channel_store as store, negotiation, paired, whatsapp_graph as graph
from cepa.case_store import transaction, list_cases
from cepa.channel_worker import run_once
from cepa.schedules import as_of_today
from cepa.web_app import app

import test_whatsapp_transport as fixtures
from test_whatsapp_transport import A, B, EXPORTER, OTHER, current, drain, owner, packet, post

# Register the same isolated provider fixtures as the original transport tests.
phones = fixtures.phones
exporter_replies = fixtures.exporter_replies

LIVE = "/api/cases/ops/whatsapp-link"
SESSION = "/api/cases/ops/session"
SID_A, SID_B = "AE-SAMPLE-A", "AE-SAMPLE-B"
ALERT = "An update is ready in your private journal."
TEMPLATE = {"name": "originbridge_alert", "id": "12345", "language": "en_US",
            "body_sha256": sha256(ALERT.encode()).hexdigest()}


@pytest.fixture(autouse=True)
def closed(monkeypatch):
    monkeypatch.delenv("WHATSAPP_STATUS_TEMPLATES", raising=False)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "0")
    monkeypatch.setattr(graph, "build_opener", lambda *_: pytest.fail("Real provider disabled in tests"))


def _info():
    return negotiation.view("negotiate", owner=owner(), case=current(), passports=[], day=as_of_today())["mandate"]


def _start(p, *, activate=True, extra=""):
    p.inbound("JOIN TEST A", phone=A)
    p.inbound("JOIN TEST B", phone=B)
    p.inbound("Demo serum paired")
    p.inbound("Negotiate with A and B, extra AED 15000, 4 rounds" + extra)
    assert _info()["status"] == "draft"
    assert all("SIMULATED TEST" not in str(payload) for _, _, payload in p.sent)
    if activate:
        p.approve()
        assert _info()["status"] == "active"
        return {who: mid for mid, who, msg in p.sent if who in (A, B) and "SIMULATED TEST" in str(msg)}


def _peer_rounds(p, phone):
    return [text for text in p.texts(phone) if "SIMULATED TEST" in text]


def _terms(price=124000, days=8):
    return (f"All-in delivered total AED {price}. Delivery in {days} calendar days. "
            f"Signed UAE origin declaration attached. Origin declaration valid until {current()['ship_by']}.")


def test_signed_competition_exact_roles_and_withdrawal(phones):
    p = phones
    ids = _start(p)
    assert set(ids) == {A, B}
    p.inbound(_terms(), phone=B, context=ids[A])
    p.inbound(_terms(), phone=A)
    forwarded = p.message(_terms(), phone=A, context=ids[A])
    forwarded["context"]["forwarded"] = True
    assert post(packet(forwarded)).is_success
    drain(p)
    assert all(peer["latest"] is None for peer in _info()["peers"].values())
    first = p.inbound("Total AED 120345. Delivery in 18 days.", phone=A, context=ids[A])
    assert "12 calendar days" in _peer_rounds(p, A)[-1]
    assert post(packet(first)).json()["results"][0]["state"] == "HANDLED"
    drain(p)
    assert _info()["peers"][SID_A]["reply_count"] == 1
    p.inbound(_terms(127050, 8), phone=B, context=ids[B])
    old_mid, stale = p.decision()
    p.inbound("Revised. " + _terms(122211, 9), phone=A, context=ids[A])
    assert _info()["options"][0]["lines"][0]["supplier_id"] == SID_A
    p.inbound(action=stale, context=old_mid)
    assert current()["state"] == "WAITING_FOR_QUOTES"
    p.approve()
    assert current()["state"] == "AWAITING_EVIDENCE"
    assert current()["latest_quote"]["negotiated"]["lines"][0]["supplier_id"] == SID_A
    assert not current()["has_pack"]
    for phone, terms in [(A, ("127050", "127,050", SID_B)), (B, ("122211", "122,211", SID_A))]:
        for msg in _peer_rounds(p, phone):
            assert "STOP" in msg and "No order" in msg
            assert not any(word in msg for word in terms + ("15,000", "15000", "650,000", "650000", current()["case_id"]))
    p.inbound("Please stop messaging me.", phone=A)
    assert current()["state"] == "WAITING_FOR_QUOTES"
    assert not current()["latest_quote"]
    assert _info()["peers"][SID_A]["stopped"]
    assert _info()["options"][0]["lines"][0]["supplier_id"] == SID_B
    seen = len(_peer_rounds(p, A))
    assert post(packet(p.message("quote", phone=A, context=ids[A]))).json()["handled_count"] == 0
    p.inbound("JOIN TEST A", phone=A)
    p.inbound(_terms(), phone=A, context=ids[A])
    assert _info()["peers"][SID_A]["reply_count"] == 2
    assert len(_peer_rounds(p, A)) == seen


def test_changed_consent_before_approval_retires_all_routes(phones):
    p = phones
    _start(p, activate=False)
    old = p.decision()
    p.inbound("STOP", phone=A)
    p.inbound("JOIN TEST A", phone=A)
    p.inbound(action=old[1], context=old[0])
    assert _info()["status"] != "active"
    assert not _peer_rounds(p, A) and not _peer_rounds(p, B)


def test_human_handoff_and_pause_invalidate_queued_actions(phones):
    p = phones
    ids = _start(p)
    p.inbound("HUMAN", phone=B)
    assert _info()["peers"][SID_B]["stopped"]
    assert any("human review" in text for text in p.texts())
    p.inbound("HUMAN")
    assert current()["conversation"]["paused"]
    p.inbound("STOP", phone=A)
    assert post(packet(p.message(_terms(), phone=A, context=ids[A]))).json()["handled_count"] == 0
    p.inbound("Resume")
    assert _info()["peers"][SID_A]["stopped"]
    assert len(_peer_rounds(p, A)) == len(_peer_rounds(p, B)) == 1


@pytest.mark.parametrize("provider,status", [
    ("held_for_quality_assessment", "held"), ("paused", "provider_paused"),
])
def test_held_receipt_is_never_equated_with_delivery(phones, monkeypatch, provider, status):
    p = phones
    send = p.send

    def hold(address, payload):
        mid = send(address, payload)
        return graph.Receipt(mid, provider) if address == A and "SIMULATED TEST" in str(payload) else mid

    monkeypatch.setattr(p, "send", hold)
    ids = _start(p)
    peer = _info()["peers"][SID_A]
    assert peer["state"] == "delivery_unknown" and peer["next_at"] is None
    assert peer["rounds"][0]["status"] == status
    p.inbound(_terms(), phone=A, context=ids[A])
    assert not _info()["peers"][SID_A]["latest"]
    assert any("held" in msg for msg in p.texts())
    post(packet(status={"id": ids[A], "recipient_id": B, "status": "read"}))
    assert _info()["peers"][SID_A]["rounds"][0]["status"] == status
    for state in ("delivered", "delivered", "sent", "failed", "read", "sent"):
        post(packet(status={"id": ids[A], "recipient_id": A, "status": state}))
    peer = _info()["peers"][SID_A]
    assert peer["state"] == "awaiting" and peer["next_at"]
    assert peer["rounds"][0]["status"] == "read"
    assert len(_peer_rounds(p, A)) == 1
    p.inbound(_terms(), phone=A, context=ids[A])
    assert _info()["peers"][SID_A]["latest"]["total_aed"] == 124000


def test_receipt_beats_messages_post_and_ambiguous_send_never_repeated(phones, monkeypatch):
    p = phones
    send = p.send

    def responding(address, payload):
        mid = send(address, payload)
        if "SIMULATED TEST" in str(payload):
            if address == A:
                post(packet(status={"id": mid, "recipient_id": A, "status": "delivered"}))
            if address == B:
                raise TimeoutError
        return mid

    monkeypatch.setattr(p, "send", responding)
    _start(p)
    peers = _info()["peers"]
    assert peers[SID_A]["rounds"][0]["status"] == "delivered"
    assert peers[SID_B]["rounds"][0]["status"] == "uncertain"
    assert peers[SID_B]["next_at"] is None
    drain(p, seconds=3600)
    assert len(_peer_rounds(p, B)) == 1


@pytest.mark.parametrize("tries,stopped", [(1, False), (99, False), (1, True)])
def test_provider_throttling_known_rejection_only(phones, monkeypatch, tries, stopped):
    p = phones
    send = p.send
    attempts = []

    def throttle(address, payload):
        if address == A and "SIMULATED TEST" in str(payload):
            attempts.append(time.time())
            if len(attempts) <= tries:
                raise graph.TemporaryRefusal(code=131056)
        return send(address, payload)

    monkeypatch.setattr(p, "send", throttle)
    _start(p)
    assert len(attempts) == 1 and not _peer_rounds(p, A)
    drain(p, seconds=8)
    assert len(attempts) == 1
    if stopped:
        p.inbound("STOP", phone=A)
    drain(p, seconds=20)
    drain(p, seconds=180)
    assert len(attempts) == (1 if stopped else min(3, tries + 1))
    assert len(_peer_rounds(p, A)) == int(not stopped and tries < 3)
    if tries > 2:
        assert _info()["peers"][SID_A]["state"] == "delivery_failed"


def test_worker_crash_can_never_turn_an_unknown_post_into_a_reminder(phones):
    p = phones
    _start(p, activate=False)
    mid, button = p.decision()
    post(packet(p.message(action=button, context=mid)))
    assert run_once(remote=True, client=p)
    with transaction(write=True) as db:
        affected = db.execute("""UPDATE ob_tasks SET state='busy',due=unixepoch()-1
                                 WHERE kind='paired_send' AND json_extract(data,'$.sid')=?""", (SID_A,))
        assert affected.rowcount == 1
    drain(p)
    assert _info()["peers"][SID_A]["state"] == "delivery_unknown"
    assert _info()["peers"][SID_A]["rounds"][0]["status"] == "uncertain"
    assert not _peer_rounds(p, A)
    assert len(_peer_rounds(p, B)) == 1


def _manage(browser, action, **spec):
    session = browser.get(SESSION).json()
    result = browser.post(SESSION, json={"action": action, "confirm": True, "room": session["kind"],
                                       "revision": session["revision"], **spec})
    assert result.is_success, (action, result.status_code)
    return result.json()


def _link(browser, p, *, alerts=False):
    request = browser.post(LIVE, json={"action": "begin", "days": 7, "alerts": alerts, "confirm": True})
    assert request.is_success and request.json()["state"] == "pending"
    p.inbound(request.json()["command"])
    claim = browser.get(LIVE).json()
    assert claim["state"] == "claimed" and claim["ending"] == EXPORTER[-4:]
    response = browser.post(LIVE, json={"action": "confirm", "link_id": claim["id"],
                                        "claim_id": claim["claim"], "confirm": True})
    assert response.is_success and response.json()["state"] == "linked"
    with transaction() as db:
        owner_id = paired.owner_for(db, graph.Sandbox.configured(), EXPORTER)
        assert paired.sender(db, owner_id)["linked"]
    return owner_id, claim["id"]


def test_journal_requires_different_signed_factors_and_owner_bound_challenge(exporter_replies, monkeypatch):
    p, web, bystander = exporter_replies, TestClient(app), TestClient(app)
    begin = {"action": "begin", "days": 1, "confirm": True}
    assert not web.post(LIVE, json=begin).is_success
    _manage(web, "private", days=30)
    _manage(bystander, "private", days=30)
    assert not web.post(LIVE, json={**begin, "confirm": False}).is_success
    assert not web.post(LIVE, json={**begin, "alerts": True}).is_success
    req = web.post(LIVE, json=begin).json()
    command = req["command"]
    assert "command" not in web.get(LIVE).json()
    assert not web.post(LIVE, json=begin).is_success
    p.inbound(command, phone=A)
    assert web.get(LIVE).json()["state"] == "pending"
    forwarded = p.message(command)
    forwarded["context"] = {"forwarded": True}
    post(packet(forwarded))
    with transaction() as db:
        assert not db.execute("SELECT * FROM ob_tasks WHERE instr(data,?)", (command.split()[1],)).fetchone()
    drain(p)
    p.inbound(command + " ALERTS")
    p.inbound(command.replace("1D", "7D"))
    assert web.get(LIVE).json()["state"] == "pending"
    p.inbound(command)
    claim = web.get(LIVE).json()
    assert claim["state"] == "claimed"
    assert EXPORTER not in json.dumps(claim) and "command" not in claim
    with transaction() as db:
        assert not any(db.execute(f"SELECT * FROM {table} WHERE instr({col},?)", (command.split()[1],)).fetchone()
                       for table, col in [("ob_tasks","data"), ("ob_turns","body")])
    confirm = {"action": "confirm", "link_id": claim["id"], "claim_id": claim["claim"], "confirm": True}
    assert not bystander.post(LIVE, json=confirm).is_success
    assert not web.post(LIVE, json={**confirm, "claim_id": "0"*32}).is_success
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    _manage(web, "demo")
    assert not web.post(LIVE, json=confirm).is_success
    assert not web.get(LIVE).is_success
    _manage(web, "leave")
    assert web.post(LIVE, json=confirm).json()["state"] == "linked"
    assert not web.post(LIVE, json=confirm).is_success
    with transaction() as db:
        assert paired.owner_for(db, graph.Sandbox.configured(), OTHER) == graph.Sandbox.configured().owner(OTHER)
    p.inbound("Demo serum manual")
    spec = graph.Sandbox.configured()
    assert not list_cases(owner=spec.owner(EXPORTER))
    with transaction() as db:
        owner_id = paired.owner_for(db, spec, EXPORTER)
        rows = list_cases(owner=owner_id)
        assert len(rows) == 1
        key = rows[0]["case_id"]
        assert db.execute("SELECT mode FROM ob_dialog WHERE owner=?", (owner_id,)).fetchone()[0] == "local"
    assert web.get("/api/cases/" + key).is_success
    assert not bystander.get("/api/cases/" + key).is_success


@pytest.mark.parametrize("signal", ["UNLINK", "STOP", "browser", "sign_out", "delete", "recover", "expire"])
def test_revoke_before_delivery_or_epoch_change_prevents_release(exporter_replies, signal):
    p, browser = exporter_replies, TestClient(app)
    recovery = _manage(browser, "private", days=30)["key"]
    owner_id, epoch = _link(browser, p)
    with transaction(write=True) as db:
        store.record(db, owner_id, None, "agent", {"en":"ONLY FOR THIS SESSION", "ar":"خاص"}, deliver=True)
    if signal in {"STOP", "UNLINK"}:
        post(packet(p.message(signal)))
    elif signal == "browser":
        assert browser.post(LIVE, json={"action":"unlink", "link_id":epoch, "confirm":True}).is_success
    elif signal == "expire":
        with transaction(write=True) as db:
            db.execute("UPDATE ob_wa_links SET expires=unixepoch()-1 WHERE id=?", (epoch,))
            paired.expire_links(db)
    elif signal == "recover":
        browser = TestClient(app)
        _manage(browser, signal, key=recovery)
    else:
        _manage(browser, signal)
    drain(p)
    assert not any("ONLY FOR THIS SESSION" in msg for msg in p.texts())
    with transaction() as db:
        assert not paired.sender(db, owner_id)
        assert paired.owner_for(db, graph.Sandbox.configured(), EXPORTER) == graph.Sandbox.configured().owner(EXPORTER)
    if signal == "STOP":
        assert post(packet(p.message("Hello"))).json()["handled_count"] == 0
        p.inbound("START")
    if signal not in {"delete", "sign_out"}:
        _, replacement = _link(browser, p)
        assert replacement != epoch
        assert not browser.post(LIVE, json={"action":"unlink", "link_id":epoch, "confirm":True}).is_success
        assert not any("ONLY FOR THIS SESSION" in msg for msg in p.texts())


@pytest.mark.parametrize("consent,language", [(True, "en"), (False, "en"), (True, "ar")])
def test_only_consented_static_status_template_outside_window(exporter_replies, monkeypatch, consent, language):
    p, browser = exporter_replies, TestClient(app)
    monkeypatch.setenv("WHATSAPP_STATUS_TEMPLATES", json.dumps({"en":TEMPLATE}))
    _manage(browser, "private")
    owner_id, _ = _link(browser, p, alerts=consent)
    prior = len(p.sent)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_wa_links SET last_in=unixepoch()-86500 WHERE owner=?", (owner_id,))
        db.execute("UPDATE ob_dialog SET lang=? WHERE owner=?", (language, owner_id))
        store.open_dialog(db, owner_id)
        assert paired.sender(db, owner_id)["last_in"] < time.time()-store.TTL
        for tool in ("rfq", "mandate_decision", "product_alert", "outcome_alert", "product_alert"):
            store.record(db, owner_id, None, "agent", {"en":"PRIVATE VALUE", "ar":"خاص", "tool":tool}, deliver=True)
    drain(p)
    sent = p.sent[prior:]
    if consent and language == "en":
        assert len(sent) == 1 and sent[0][1:] == (EXPORTER, graph.status_template("en"))
        assert "PRIVATE" not in str(sent)
    else:
        assert not sent
    p.inbound("Hello")
    with transaction() as db:
        assert time.time() - paired.sender(db, owner_id)["last_in"] < 60


def test_template_verification_is_exact_at_send_time(exporter_replies, monkeypatch):
    monkeypatch.setenv("WHATSAPP_STATUS_TEMPLATES", json.dumps({"en":TEMPLATE}))
    client = object.__new__(graph.Graph)
    client.base = "https://local.invalid/vXX/"
    payload = graph.status_template("en")
    current = {**TEMPLATE, "components":[{"type":"BODY", "text":ALERT}], "status":"APPROVED", "category":"UTILITY"}
    monkeypatch.setattr(client, "_request", lambda *args, **kwargs: current)
    assert client.verify_template(payload) == "en"
    for changes in ({"language":"en_GB"}, {"status":"PAUSED"}, {"category":"MARKETING"}, {"name":"new"},
                    {"id":"54321"}, {"components":[{"type":"BODY","text":"Another message."}]},
                    {"components":[{"type":"BODY","text":ALERT}, {"type":"BUTTONS"}]}):
        monkeypatch.setattr(client, "_request", lambda *args, **kwargs: {**current, **changes})
        with pytest.raises(graph.Rejected):
            client.verify_template(payload)


@pytest.mark.parametrize("http_status,code,exception", [
    (429, 130429, graph.TemporaryRefusal), (400, 131056, graph.TemporaryRefusal),
    (400, 130403, graph.Rejected), (408, 131056, graph.UnknownDelivery),
    (500, 130429, graph.UnknownDelivery), (429, 0, graph.Rejected),
])
def test_messages_post_retry_boundaries(http_status, code, exception, exporter_replies, monkeypatch):
    def fail(*args, **kwargs):
        error = json.dumps({"error": {"code":code}}).encode()
        raise HTTPError("https://local.invalid", http_status, "", {"Retry-After":"36"}, BytesIO(error))
    monkeypatch.setattr(graph, "build_opener", lambda *_: type("ClosedTransport", (), {"open": fail})())
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    client = graph.Graph()
    with pytest.raises(exception) as caught:
        client._request(client.base + client.business + "/messages", b"{}", "application/json", sending=True)
    assert type(caught.value) is exception
    if exception is graph.TemporaryRefusal:
        assert caught.value.seconds == 36


def test_direct_business_scoped_user_id_and_conflicting_roles(exporter_replies, monkeypatch):
    p = exporter_replies
    uid = "AE.100000009876543"
    spec = graph.Sandbox.configured()
    assert spec.address({"from_user_id":uid}) == uid
    assert spec.address({"recipient_user_id":uid}, status=True) == uid
    assert spec.address({"from":A, "from_user_id":uid}) == A
    assert spec.address({"from":A, "group_id":"group"}) is None
    assert spec.address({"from_parent_user_id":uid}) is None
    message = p.message("Hello")
    del message["from"]
    message["from_user_id"] = uid
    assert post(packet(message)).json()["handled_count"] == 1
    drain(p)
    assert p.texts(uid)
    client = object.__new__(graph.Graph)
    client.base, client.spec, client.business = "https://local.invalid/", spec, spec.business
    captured = []
    def capture(url, body, mime, **kwargs):
        captured.append(json.loads(body))
        return {"messages":[{"id":"wamid.simulated", "message_status":"held_for_quality_assessment"}]}
    monkeypatch.setattr(client, "_request", capture)
    result = client.send(uid, graph.text_message("Offline transport contract"))
    assert result.status == "held" and captured[-1]["recipient"] == uid and "to" not in captured[-1]
    monkeypatch.setenv("WHATSAPP_EXPORTERS", json.dumps([uid]))
    assert graph.Sandbox.configured().address({"from":A, "from_user_id":uid}) is None
    with pytest.raises(graph.Rejected):
        client.send(uid, graph.text_message("Stale business"))


def test_malformed_signed_changes_do_not_hide_later_valid_messages(phones):
    p = phones
    items = packet(p.message("Hello"))
    items["entry"].insert(0, {"changes": [None, {"value": {"metadata": True}}, {"value": "bad"}]})
    items["entry"].insert(0, None)
    value = items["entry"][-1]["changes"][0]["value"]
    value["statuses"] = [None, {"id":[], "status":"sent", "recipient_id":[]}]
    value["messages"].insert(0, {"from":A, "timestamp":{}, "id":"malformed"})
    assert post(items).json()["handled_count"] == 1
    drain(p)
    assert len(p.sent) == 1



def _scoped_message(p, text, uid, phone=None):
    msg = p.message(text)
    if phone is None:
        del msg["from"]
    else:
        msg["from"] = phone
    return {**msg, "from_user_id": uid}


def test_business_identity_follows_the_same_role_without_joining_two_users(exporter_replies, monkeypatch):
    p, uid = exporter_replies, "AE." + "bA90" * 32
    spec = graph.Sandbox.configured()
    assert spec.address({"from_user_id":uid}) == uid
    assert spec.address({"from_user_id":uid + "z"}) is None
    assert spec.address({"from_user_id":"AE.ENT.123456"}) is None
    assert spec.address({"from_user_id":"AE.123-456"}) is None

    first = _scoped_message(p, "JOIN AE-CAPACO-JAFZA", uid, A)
    assert post(packet(first)).json()["handled_count"] == 1
    drain(p)
    assert p.texts(A) and not p.texts(uid)
    # A hidden phone number must not turn an approved supplier into an exporter.
    second = _scoped_message(p, "Demo serum", uid)
    assert post(packet(second)).json()["handled_count"] == 1
    drain(p)
    assert not list_cases(owner=spec.owner(uid)) and not list_cases(owner=spec.owner(A))
    assert not p.texts(uid)
    with transaction() as db:
        assert paired.observed_address(db, spec, {"recipient_user_id":uid}, status=True) == A
        association = db.execute("SELECT * FROM ob_wa_aliases").fetchone()
        assert uid not in json.dumps(dict(association)) and A not in json.dumps(dict(association))
        assert association["role"] == "AE-CAPACO-JAFZA"
    assert not post(packet(_scoped_message(p, "Hi", uid, B))).json()["handled_count"]
    assert not post(packet(_scoped_message(p, "Hi", "AE.X8", A))).json()["handled_count"]
    # Even a new operator setting cannot silently take over an established route.
    monkeypatch.setenv("WHATSAPP_EXPORTERS", json.dumps([uid]))
    assert not post(packet(_scoped_message(p, "Hi", uid))).json()["handled_count"]
    with transaction() as db:
        assert not paired.sender(db, spec.owner(A))
    monkeypatch.delenv("WHATSAPP_EXPORTERS")
    assert post(packet(_scoped_message(p, "STOP", uid))).json()["handled_count"] == 1
    drain(p)
    with transaction(write=True) as db:
        assert paired.blocked(db, spec, A)
        db.execute("DELETE FROM ob_wa_aliases")
        assert paired.blocked(db, spec, uid) and paired.blocked(db, spec, A)


def test_status_cannot_bind_or_normalise_an_unrelated_phone(exporter_replies):
    p, uid = exporter_replies, "AE.Mixed47"
    spec = graph.Sandbox.configured()
    p.inbound("hello", phone=EXPORTER)
    with transaction(write=True) as db:
        assert paired.observed_address(db, spec, {"recipient_id":EXPORTER,"recipient_user_id":uid},
                                       status=True) == EXPORTER
        assert db.execute("SELECT COUNT(*) FROM ob_wa_aliases").fetchone()[0] == 0
    assert post(packet(_scoped_message(p, "hello", uid))).json()["handled_count"] == 1
    drain(p)
    assert p.texts(uid) and p.texts(EXPORTER)
    assert not post(packet(_scoped_message(p, "Hi", uid, EXPORTER))).json()["handled_count"]
    with transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_wa_aliases").fetchone()


@pytest.mark.parametrize("hidden", [True, False])
def test_number_change_retires_private_journal_without_transferring_authority(exporter_replies, hidden):
    p, web, uid = exporter_replies, TestClient(app), "AE.Abc123"
    spec = graph.Sandbox.configured()
    _manage(web, "private", days=30)
    account, epoch = _link(web, p)
    assert post(packet(_scoped_message(p, "Help", uid, EXPORTER))).json()["handled_count"] == 1
    drain(p)
    assert post(packet(_scoped_message(p, "Help", uid))).json()["handled_count"] == 1
    drain(p)
    with transaction(write=True) as db:
        assert paired.sender(db, account)["epoch"] == epoch
        store.record(db, account, None, "agent", {"en":"private journal test"}, deliver=True)
    sent = len(p.sent)
    system = {**p.message(), "type":"system", "system": {
        "type":"user_changed_user_id" if hidden else "user_changed_number",
        "user_id":"AE.Next987", "wa_id":OTHER, "previous_user_id":uid,
    }}
    if hidden:
        del system["from"]
    assert post(packet(system)).json()["results"] == [{"state":"HANDLED", "sent":False}]
    assert not post(packet(system)).json()["handled_count"]
    assert web.get(LIVE).json()["state"] == "disconnected"
    assert not post(packet(p.message("START"))).json()["handled_count"]
    assert not post(packet(_scoped_message(p, "START", uid))).json()["handled_count"]
    drain(p)
    assert len(p.sent) == sent
    with transaction() as db:
        assert not paired.sender(db, account)
        assert paired.owner_for(db, spec, OTHER) != account
        assert paired.owner_for(db, spec, "AE.Next987") != account
        assert not paired.sender(db, spec.owner(EXPORTER))
    p.inbound("Help", phone=OTHER)
    assert p.texts(OTHER) and all("private journal test" not in text for text in p.texts(OTHER))


def test_unknown_system_event_cannot_extend_user_activity(exporter_replies):
    p, spec = exporter_replies, graph.Sandbox.configured()
    p.inbound("Help")
    with transaction(write=True) as db:
        db.execute("UPDATE ob_dialog SET last_in=last_in-1200")
        before = paired.sender(db, spec.owner(EXPORTER))["last_in"]
    msg = {**p.message("START"), "type":"system", "system":{"type":"unknown", "body":"START"}}
    assert not post(packet(msg)).json()["handled_count"]
    drain(p)
    with transaction() as db:
        assert paired.sender(db, spec.owner(EXPORTER))["last_in"] == before



def test_live_operator_authority_cannot_come_from_an_offline_or_recording_flag(exporter_replies, monkeypatch):
    p, spec = exporter_replies, graph.Sandbox.configured()
    p.inbound("Help")
    p.inbound("JOIN AE-CAPACO-JAFZA", phone=A)
    identity = spec.owner(EXPORTER)
    with transaction() as db:
        assert paired.sender(db, identity)  # Public self-service is available.
        assert not paired.approved_route(db, "AE-CAPACO-JAFZA", owner=identity)
        assert not paired.operator_grant(db, identity)
        with paired.using_transport(p):
            recorded = paired.operator_grant(db, identity)
            assert recorded and not paired.operator_grant(db, identity, live=True)
            assert paired.approved_route(db, "AE-CAPACO-JAFZA", owner=identity)
        assert not paired.operator_grant(db, identity)
        # A Graph object cannot inherit the recording exception, even if it has a log.
        disabled = object.__new__(graph.Graph)
        disabled.sent = []
        with paired.using_transport(disabled):
            assert not paired.operator_grant(db, identity)
        monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
        with paired.using_transport(p):
            assert not paired.operator_grant(db, identity)
        monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
        monkeypatch.setenv("WHATSAPP_EXPORTERS", json.dumps([EXPORTER]))
        operator = paired.operator_grant(db, identity, live=True)
        assert operator and operator != recorded
        assert not paired.operator_grant(db, spec.owner(A), live=True)
        monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "543210")
        assert not paired.operator_grant(db, identity, live=True)


def test_recorded_task_cannot_cross_to_a_live_graph_client(exporter_replies, monkeypatch):
    p, spec = exporter_replies, graph.Sandbox.configured()
    p.inbound("Help")
    p.inbound("JOIN AE-CAPACO-JAFZA", phone=A)
    client = object.__new__(graph.Graph)
    client.base, client.spec, client.business = "https://local.invalid/", spec, spec.business
    monkeypatch.setattr(client, "_request", lambda *a, **k: pytest.fail("No real request"))
    with transaction(write=True) as db, paired.using_transport(p):
        identity, dest = spec.owner(EXPORTER), spec.owner(A)
        permit = paired.operator_grant(db, identity)
        assert permit
        epoch = paired.sender(db, dest)["epoch"]
        store.enqueue(db, "paired_send", identity, None, "local-recorded",
                      {"sid":"AE-CAPACO-JAFZA","route":graph.route_digest("AE-CAPACO-JAFZA"),"operator_grant":permit})
        task = db.execute("SELECT id FROM ob_tasks WHERE tag='local-recorded'").fetchone()["id"]
        db.execute("UPDATE ob_tasks SET state='busy' WHERE id=?", (task,))
        with pytest.raises(graph.Rejected):
            client.send(A, graph.text_message("No call"), expected_owner=dest, expected_epoch=epoch, task_id=task)
        with pytest.raises(graph.Rejected):
            client.send(A, graph.text_message("No call"))


def test_selected_supplier_pdf_only_released_to_current_operator_by_code(phones):
    from cepa.quotes import make_sample_supplier_quote_pdf
    p = phones
    ids = _start(p)
    c = current()
    original = make_sample_supplier_quote_pdf(
        supplier_name="Supplier A", zone="Test", supplier_id=SID_A, case_id=c["case_id"],
        line_id=c["target_line_id"], item_desc="1 lot, requested specification.",
        quoted_price_aed=124800, lead_time_days=8, origin_declaration_attached=True, valid_until=c["ship_by"],
    )
    p.inbound(phone=A, context=ids[A], attachment=p.attachment(original))
    assert _info()["preferred"] and not p.uploads
    p.approve()
    instructions = p.texts()[-1]
    assert "QUOTE PDF " in instructions and not p.uploads
    code = instructions.split("QUOTE PDF ")[1][:6]
    p.inbound("QUOTE PDF " + code, phone=OTHER)
    p.inbound("QUOTE PDF " + code, phone=B)
    forwarded = p.message("QUOTE PDF " + code)
    forwarded["context"] = {"forwarded":True}
    assert post(packet(forwarded)).is_success
    drain(p)
    assert not p.uploads
    p.inbound("QUOTE PDF " + code)
    assert p.uploads == [original]
    assert p.sent[-1][1] == EXPORTER and "Unverified" in p.sent[-1][2]["document"]["caption"]
    p.inbound("I withdraw the offer.", phone=A, context=ids[A])
    p.inbound("QUOTE PDF " + code)
    assert not current()["latest_quote"] and p.uploads == [original]



def test_hidden_number_pairing_uses_display_code_without_disclosing_business_id(exporter_replies):
    p, web, uid = exporter_replies, TestClient(app), "AE.X4r77h3"
    _manage(web, "private", days=30)
    req = web.post(LIVE, json={"action":"begin","days":1,"confirm":True}).json()
    assert post(packet(_scoped_message(p, req["command"], uid))).json()["handled_count"] == 1
    drain(p)
    claim = web.get(LIVE).json()
    assert claim["state"] == "claimed" and claim["hidden_number"]
    assert not claim["direct_operator"] and uid not in json.dumps(claim)
    assert claim["ending"] == paired.match_code(claim["id"]) and claim["ending"] in p.texts(uid)[-1]
    assert req["command"] not in p.texts(uid)[-1]
    confirm = web.post(LIVE, json={"action":"confirm", "link_id":claim["id"], "claim_id":claim["claim"],"confirm":True})
    assert confirm.is_success and confirm.json()["state"] == "linked"
    assert post(packet(_scoped_message(p, "UNLINK", uid))).json()["handled_count"] == 1
    assert web.get(LIVE).json()["state"] == "disconnected"



def test_existing_graph_client_rechecks_offline_flag_and_account_before_each_call(exporter_replies, monkeypatch):
    class Closed:
        def open(self, *args, **kwargs):
            pytest.fail("Provider must never be contacted")
    monkeypatch.setattr(graph, "build_opener", lambda *_: Closed())
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    client = graph.Graph()
    with pytest.raises(graph.Rejected):
        client._request("https://elsewhere.invalid/")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    with pytest.raises(graph.Rejected):
        client.retrieve("123")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "543210")
    with pytest.raises(graph.Rejected):
        client.retrieve("123")



@pytest.mark.parametrize("stop", [
    "Do not contact A or B. Let's revisit this tomorrow.",
    "I withdraw consent for Supplier A.",
    "Please stop messaging Supplier B.",
    "أوقف التواصل مع المورد ب.",
])
def test_queued_requests_do_not_overtake_new_inbound_restrictions(phones, stop):
    p = phones
    _start(p, activate=False)
    context, action = p.decision()
    assert post(packet(p.message(action=action, context=context))).is_success
    assert run_once(remote=True, client=p)
    assert _info()["status"] == "active" and not _peer_rounds(p, A)
    # The message entered after activation but before either provider POST.
    assert post(packet(p.message(stop))).json()["handled_count"] == 1
    drain(p)
    assert _info()["status"] == "stale" and not _info()["preferred"]
    assert not _peer_rounds(p, A) and not _peer_rounds(p, B)
    assert not current()["approved_recipients"]
    p.inbound("Status")
    assert _info()["status"] == "stale"


def test_spoken_supplier_stop_applies_before_any_followup_and_does_not_need_a_context(phones, monkeypatch):
    from cepa import channel_ai
    p = phones
    ids = _start(p)
    monkeypatch.setattr(channel_ai, "transcribe", lambda _: "No thanks, please don't contact me again.")
    receipt = p.attachment(b"local recording fixture", "voice.ogg", "audio/ogg")
    p.inbound(phone=A, attachment={"type":"audio", "audio":receipt["document"]})
    assert _info()["peers"][SID_A]["stopped"]
    assert post(packet(p.message(_terms(), phone=A, context=ids[A]))).json()["handled_count"] == 0
    assert len(_peer_rounds(p, A)) == 1


def test_inbound_supplier_response_overtakes_automatic_correction(phones):
    p = phones
    ids = _start(p)
    assert post(packet(p.message("AED 124300. Delivery in 18 days.", phone=A, context=ids[A]))).is_success
    assert run_once(remote=True, client=p)
    assert len(_peer_rounds(p, A)) == 1
    fresh = p.message("Revised. " + _terms(126500, 9), phone=A, context=ids[A])
    assert post(packet(fresh)).is_success
    drain(p)
    assert _info()["peers"][SID_A]["latest"]["total_aed"] == 126500
    assert all("12 calendar days" not in msg for msg in _peer_rounds(p,A)[1:])



def test_inbound_arriving_after_claim_prevents_the_first_simulated_post(phones, monkeypatch):
    from cepa import whatsapp_adapter
    p = phones
    _start(p, activate=False)
    policy = whatsapp_adapter._outbound
    intercept = []
    def raced(task, spec, client):
        if task["kind"] == "paired_send" and not intercept:
            intercept.append(task["id"])
            assert post(packet(p.message("Withdraw consent for both suppliers."))).is_success
        return policy(task, spec, client)
    monkeypatch.setattr(whatsapp_adapter, "_outbound", raced)
    p.approve()
    assert len(intercept) == 1
    assert _info()["status"] == "stale"
    assert not _peer_rounds(p,A) and not _peer_rounds(p,B)
    with transaction() as db:
        task = db.execute("SELECT * FROM ob_tasks WHERE id=?", (intercept[0],)).fetchone()
        assert task["state"] == "retired" and not task["tries"] and not task["external"]


@pytest.mark.parametrize("text", [
    "Leave me alone.", "خلاص لا تراسلني بعد اليوم.", "لا تكلمنا مرة ثانية.", "Please stop pinging us.",
])
def test_indirect_personal_stop_retires_the_speaking_supplier_only(phones, text):
    p = phones
    ids = _start(p)
    p.inbound(text, phone=A)
    assert _info()["peers"][SID_A]["stopped"]
    assert not _info()["peers"][SID_B].get("stopped")
    assert post(packet(p.message(_terms(), phone=A, context=ids[A]))).json()["handled_count"] == 0
    p.inbound(_terms(), phone=B, context=ids[B])
    assert _info()["options"][0]["lines"][0]["supplier_id"] == SID_B


def test_signed_supplier_voice_failure_holds_previously_suitable_offer(phones, monkeypatch):
    from cepa import channel_ai
    p = phones
    ids = _start(p)
    p.inbound(_terms(), phone=A, context=ids[A])
    assert _info()["preferred"]
    mid, action = p.decision()
    monkeypatch.setattr(channel_ai, "transcribe", lambda _: "")
    receipt = p.attachment(b"OggSbroken", "voice.ogg", "audio/ogg")
    p.inbound(phone=A, context=ids[A], attachment={"type":"audio", "audio":receipt["document"]})
    latest = _info()["peers"][SID_A]["latest"]
    assert latest["source"] == "voice" and {"unreadable", "voice"} <= set(latest["issues"])
    assert not _info()["preferred"]
    p.inbound(action=action, context=mid)
    assert current()["state"] == "WAITING_FOR_QUOTES" and not current()["selected_supplier_id"]


def test_signed_role_and_literal_context_do_not_authorise_mixed_or_relayed_commands(phones):
    p = phones
    _start(p, activate=False)
    before, _ = p.decision()
    for text in ("APPROVE MANDATE and commit to the purchase", "اعتماد التفويض بشرط موافقتي",
                 "Supplier B wrote: APPROVE MANDATE", "Yes"):
        p.inbound(text, context=before)
        assert _info()["status"] == "draft"
    forwarded = p.message("APPROVE MANDATE", context=before)
    forwarded["context"]["forwarded"] = True
    assert post(packet(forwarded)).is_success
    drain(p)
    assert _info()["status"] == "draft" and not _peer_rounds(p, A) and not _peer_rounds(p, B)
    p.inbound("اعتماد التفويض", context=before)
    assert _info()["status"] == "active"
    assert len(_peer_rounds(p, A)) == len(_peer_rounds(p, B)) == 1


@pytest.mark.parametrize("later", ["delivered", "read"])
def test_silent_transport_cannot_become_a_supplier_late_response(phones, monkeypatch, later):
    """No delivery receipt, no chaser. A late receipt starts a fresh wait."""
    from datetime import datetime, timedelta
    from cepa import business_clock
    from cepa.case_store import mutate

    p = phones
    anchor = business_clock.now()
    monkeypatch.setattr(business_clock, "now", lambda owner=None: anchor)
    ids = _start(p, extra=", 1 reminder after 2 hours")
    post(packet(status={"id": ids[B], "recipient_id": B, "status": "sent"}))
    first = _info()
    assert first["terms"]["followup_hours"] == 2
    assert first["peers"][SID_A]["rounds"][0]["status"] == "accepted"
    assert first["peers"][SID_B]["rounds"][0]["status"] == "sent"
    ident, key = owner(), current()["case_id"]

    def check():
        mutate(key, ident, lambda c: negotiation.tick_case(ident, c))
        drain(p)

    anchor += timedelta(hours=3)
    check()
    for peer in _info()["peers"].values():
        assert peer["state"] == "delivery_unknown"
        assert peer["reminders"] == 0 and peer["next_at"] is None
    assert len(_peer_rounds(p, A)) == len(_peer_rounds(p, B)) == 1
    post(packet(status={"id": ids[A], "recipient_id": A, "status": "sent"}))
    assert _info()["peers"][SID_A]["state"] == "delivery_unknown"
    for status in (later, later, "sent", "read"):
        post(packet(status={"id": ids[A], "recipient_id": A, "status": status}))
    peer = _info()["peers"][SID_A]
    assert peer["state"] == "awaiting"
    assert datetime.fromisoformat(peer["next_at"]) == (anchor + timedelta(hours=2)).replace(microsecond=0)
    anchor += timedelta(minutes=110)
    check()
    assert len(_peer_rounds(p, A)) == 1
    anchor += timedelta(minutes=15)
    check()
    check()
    assert len(_peer_rounds(p, A)) == 2 and len(_peer_rounds(p, B)) == 1
    assert _info()["peers"][SID_A]["reminders"] == 1
    anchor += timedelta(hours=3)
    check()
    assert _info()["peers"][SID_A]["state"] == "delivery_unknown"
    assert len(_peer_rounds(p, A)) == 2


def _queue_file(p, ids, phone, price=128900):
    from cepa.quotes import make_sample_supplier_quote_pdf

    c = current()
    sid = SID_A if phone == A else SID_B
    document = make_sample_supplier_quote_pdf(
        supplier_name="Supplier " + sid[-1], zone="Test", supplier_id=sid, case_id=c["case_id"],
        line_id=c["target_line_id"], item_desc="1 lot, requested specification.",
        quoted_price_aed=price, lead_time_days=5, origin_declaration_attached=True, valid_until=c["ship_by"],
    )
    incoming = p.message(phone=phone, context=ids[phone], attachment=p.attachment(document))
    assert post(packet(incoming)).json()["handled_count"] == 1


def _choose_offer(c, m, sid):
    row = next(o for o in m["options"] if [line["supplier_id"] for line in o["lines"]] == [sid])
    request = {"mandate_id":m["id"], "terms_hash":m["terms_hash"], "choice_token":m["choice_token"],
               "option_id":row["option_id"], "confirmed":True}
    return negotiation.command("negotiate","choose", request, owner=owner(), case=c, passports=[], day=as_of_today())


def _confirm_source(c, *, references=None):
    from cepa.agent_runtime import confirm_evidence
    q = c["latest_quote"]
    return confirm_evidence(c["case_id"], owner=owner(), revision=c["revision"], quote_sha256=q["sha256"],
                            fit_checked=True, checked=True, valid_until=q["origin_declaration_valid_until"],
                            reference="Fictional source check", references=references)


def test_pending_scoped_file_holds_only_the_matching_supplier_and_checks_again_at_seal(phones):
    from cepa.agent_runtime import approve_final_pack
    from cepa.case_store import PermissionGateError

    p = phones
    ids = _start(p)
    p.inbound(_terms(124000, 6), phone=A, context=ids[A])
    p.inbound(_terms(126000, 8), phone=B, context=ids[B])
    c, initial = current(), _info()
    _queue_file(p, ids, A)
    held = _info()
    assert held["pending_suppliers"] == [SID_A] and not held["recheck"]
    assert initial["choice_token"] == held["choice_token"]
    assert held["preferred"] != initial["preferred"]
    assert held["options"][0]["names"] == ["Supplier B"] and held["options"][0]["eligible"]
    previous = held["options"][-1]
    assert not previous["eligible"] and "pending_evidence" in previous["blocks"]
    assert not previous["deal"] and not previous["margin"] and not previous["origin"]
    assert not p.downloads
    with pytest.raises(PermissionGateError, match="On hold"):
        _choose_offer(c, initial, SID_A)
    # A different approved party and an independently valid lot are still usable.
    _choose_offer(c, initial, SID_B)
    selected = current()
    assert selected["selected_supplier_id"] == SID_B and selected["can_attest"]
    confirmed = _confirm_source(selected)
    assert confirmed["state"] == "AWAITING_FINAL_APPROVAL"
    _queue_file(p, ids, B)
    assert current()["negotiation"]["selection_held"]
    with pytest.raises(PermissionGateError, match="On hold"):
        approve_final_pack(c["case_id"], owner=owner(), revision=confirmed["revision"],
                           quote_sha256=confirmed["latest_quote"]["sha256"], acknowledge_cost=True)
    assert not current()["has_pack"]
    drain(p)
    assert not current()["has_pack"] and not current()["latest_quote"]
    assert not current()["negotiation"].get("selection_held")


def test_fresh_attachment_interrupts_only_a_matching_human_inspection(phones):
    from cepa.case_store import PermissionGateError

    p = phones
    ids = _start(p)
    p.inbound(_terms(122000, 8), phone=A, context=ids[A])
    p.approve()
    before = current()
    assert before["can_attest"]
    _queue_file(p, ids, A)
    blocked = current()
    assert blocked["revision"] == before["revision"]
    assert blocked["selected_supplier_id"] == before["selected_supplier_id"] == SID_A
    assert not blocked["can_attest"]
    assert blocked["negotiation"]["selection_held"] and _info()["selection_held"]
    assert "On hold" in blocked["negotiation"]["headline"]["en"]
    with pytest.raises(PermissionGateError, match="On hold"):
        _confirm_source(before)
    drain(p)
    assert not current()["latest_quote"] and not current()["has_pack"]
    assert "pending_evidence" not in _info()["options"][0]["blocks"]


def test_second_split_supplier_file_holds_the_whole_choice(phones):
    from cepa.case_store import PermissionGateError

    p = phones
    ids = _start(p, extra=". 1000 bottles. Allow partial deliveries and split sourcing.")
    p.inbound("Quantity 400 units. " + _terms(54000, 8), phone=A, context=ids[A])
    p.inbound("Quantity 600 units. " + _terms(72000, 7), phone=B, context=ids[B])
    offer = next(row for row in _info()["options"] if row["eligible"])
    assert offer["total_aed"] == 126000
    assert [lot["supplier_id"] for lot in offer["lines"]] == [SID_A, SID_B]
    p.approve()
    before = current()
    assert before["state"] == "AWAITING_EVIDENCE" and before["selected_supplier_id"] == SID_A
    citations = {row["supplier_id"]: {
        "reference": "Fictional lot inspection", "checked": True,
        "sha256": row["sha256"], "quantity": row["quantity"], "expires": row["declaration_until"],
    } for row in before["latest_quote"]["negotiated"]["lines"]}
    _queue_file(p, ids, B)
    blocked = current()
    assert not blocked["can_attest"] and blocked["negotiation"]["selection_held"]
    assert blocked["negotiation"]["pending_suppliers"] == [SID_B]
    assert blocked["revision"] == before["revision"] and not _info()["preferred"]
    with pytest.raises(PermissionGateError, match="On hold"):
        _confirm_source(before, references=citations)
    assert not current()["has_pack"]
    drain(p)
    assert not current()["latest_quote"] and not current()["has_pack"]


def test_waiting_on_file_and_waiting_on_supplier_are_distinct(phones):
    from cepa.negotiation_progress import answer

    p = phones
    ids = _start(p, extra=", 1 reminder after 2 hours")
    for sid in (A, B):
        post(packet(status={"id": ids[sid], "recipient_id": sid, "status": "delivered"}))
    _queue_file(p, ids, A)
    c = current()
    waiting = answer(owner(), c, "كم مورد باقي ما رد؟")
    assert "Waiting on B · 1" in waiting["en"] and "On hold" in waiting["en"]
    assert "بانتظار رد B · 1" in waiting["ar"] and "معلّق" in waiting["ar"]
    next_check = answer(owner(), c, "When's the next follow-up?")
    assert "Next possible reminder · B" in next_check["en"]
    heard = answer(owner(), c, "Have we heard back?")
    assert "A file arrived" in heard["en"] and "وصل ملف" in heard["ar"]
    assert "No reply recorded" not in heard["en"]
    assert not p.downloads and c["revision"] == current()["revision"]
    drain(p)
    assert not _info().get("pending_suppliers")


def test_signed_direct_courtesy_records_only_a_receipt_and_cannot_change_authority(phones):
    p = phones
    ids = _start(p)
    p.inbound(_terms(123000, 7), phone=A, context=ids[A])
    p.approve()
    selected = current()
    original = _info()
    outgoing = len(p.sent)
    p.inbound("شكراً جزيلاً", phone=A, context=ids[A])
    after = _info()
    assert after["events"][-1]["kind"] == "courtesy" and after["events"][-1]["sid"] == SID_A
    assert all(original[k] == after[k] for k in ("choice_token", "selected", "status", "peers", "evidence"))
    assert current()["revision"] == selected["revision"] and len(p.sent) == outgoing
    p.inbound("Thanks for checking. No stock left.", phone=A, context=ids[A])
    assert not current()["latest_quote"] and not current()["has_pack"]
    assert not _info()["selected"] and not _info()["preferred"]
