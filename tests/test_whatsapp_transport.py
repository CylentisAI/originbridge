"""Exercise the signed ingress and worker against a recording Graph double only."""
import base64
from hashlib import sha256
import hmac
import json
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from cepa.case_store import get_case, list_cases, owner_digest, transaction
from cepa.channel import snapshot
from cepa.channel_worker import run_once
from cepa.web_app import app
from cepa.whatsapp_adapter import handle_whatsapp_webhook_payload
from cepa.whatsapp_graph import Graph, Rejected, UnknownDelivery, parse_message

EXPORTER = "971000000001"
OTHER = "971000000002"
A, B = "971000000003", "971000000004"
BIZ = "109999001"
SHEET = Path(__file__).parents[1] / "cepa" / "static" / "OriginBridge-shipment.xlsx"
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def owner(phone=EXPORTER):
    return owner_digest("whatsapp:" + phone)


def packet(msg=None, *, business=BIZ, status=None):
    val = {"metadata": {"phone_number_id": business}, "messaging_product": "whatsapp"}
    if msg:
        val["messages"] = [msg]
    if status:
        val["statuses"] = [status]
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"field": "messages", "value": val}]}],
    }


def post(payload, valid=True):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"local-check", body, sha256).hexdigest()
    # Deliberately no application lifespan. Tests drive the two queues independently.
    return TestClient(app).post(
        "/api/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": sig if valid else "sha256=no"}
    )


def drain(client, seconds=0):
    # Scheduler advances, but user decisions and expiry remain tied to the business clock.
    now = time.time() + seconds
    for i in range(80):
        if not (
            run_once(remote=True, client=client, now=max(now, time.time()))
            or run_once(now=max(now, time.time()))
        ):
            return
    raise AssertionError("agent did not yield")


class Handsets:
    def __init__(self):
        self.files, self.sent, self.downloads, self.uploads = {}, [], [], []
        self.count = 0
        self.unknown = False

    def send(self, address, payload):
        mid = f"wamid.sent.{len(self.sent)+1}"
        self.sent.append((mid, address, payload))
        if self.unknown:
            raise UnknownDelivery
        return mid

    def upload(self, data):
        self.uploads.append(data)
        return str(len(self.uploads))

    def upload_reviewer(self, data):
        return self.upload(data)

    def retrieve(self, media_id):
        self.downloads.append(media_id)
        return self.files[media_id]

    def attachment(self, data, name="offer.pdf", mime="application/pdf"):
        key = str(8000 + len(self.files))
        proof = {"id": key, "mime_type": mime, "sha256": base64.b64encode(sha256(data).digest()).decode()}
        self.files[key] = ({**proof, "file_size": len(data)}, data)
        return {"type": "document", "document": {"filename": name, **proof}}

    def message(self, text="", *, phone=EXPORTER, context=None, action=None, attachment=None):
        self.count += 1
        # The recorder compresses multi-step user actions into milliseconds.
        # Advance only past actual opt-out, re-entry and journal transitions.
        # test_independent_whatsapp uses raw, same-second timestamps as well.
        from cepa.whatsapp_graph import Sandbox
        at = int(time.time())
        spec = Sandbox.configured()
        if spec and spec.accepts(phone):
            with transaction() as db:
                boundary = db.execute("SELECT changed FROM ob_wa_cutovers WHERE account=? AND subject=?",
                                      (spec.account, spec.subject(phone))).fetchone()
            if boundary:
                at = max(at, boundary["changed"] + 1)
        msg = {"id": f"wamid.recv.{self.count}", "from": phone, "timestamp": str(at)}
        if context:
            msg["context"] = {"id": context}
        if action:
            msg.update(
                type="interactive",
                interactive={"type": "button_reply", "button_reply": {"id": action, "title": "X"}},
            )
        elif attachment:
            msg.update(attachment)
        else:
            msg.update(type="text", text={"body": text})
        return msg

    def inbound(self, *args, **kwargs):
        msg = self.message(*args, **kwargs)
        r = post(packet(msg))
        assert r.status_code == 200 and r.json()["results"] == [{"state": "QUEUED", "sent": False}]
        drain(self)
        return msg

    def decision(self, phone=EXPORTER):
        mid, _, payload = next(
            row for row in reversed(self.sent) if row[1] == phone and row[2]["type"] == "interactive"
        )
        button = payload["interactive"]["action"]["buttons"][0]["reply"]
        assert len(button["title"]) <= 20
        return mid, button["id"]

    def approve(self):
        mid, token = self.decision()
        return self.inbound(action=token, context=mid)

    def texts(self, phone=EXPORTER):
        return [p["text"]["body"] for _, addr, p in self.sent if addr == phone and p["type"] == "text"]


@pytest.fixture
def phones(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_WHATSAPP_MODE", "sandbox")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", BIZ)
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "local-check")
    monkeypatch.setenv("WHATSAPP_SUPPORT_CONTACT", "helpdesk@example.invalid")
    monkeypatch.setenv(
        "WHATSAPP_TEST_CONTACTS",
        json.dumps({"exporters": [EXPORTER, OTHER], "suppliers": {"AE-SAMPLE-A": A, "AE-SAMPLE-B": B}}),
    )
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    return Handsets()


def current(phone=EXPORTER):
    cases = list_cases(owner=owner(phone))
    return get_case(cases[0]["case_id"], owner=owner(phone))


def test_hmac_allowlist_business_and_duplicate_ingress(phones):
    msg = phones.message("Demo serum")
    assert post(packet(msg), False).status_code == 403
    assert post(packet(msg, business="123456")).json()["handled_count"] == 0
    assert post(packet(phones.message("demo", phone="971000000099"))).json()["handled_count"] == 0
    assert post(packet({**msg, "timestamp": str(int(time.time() - 86501))})).json()["handled_count"] == 0
    for _ in range(2):
        assert post(packet(msg)).json()["handled_count"] == 1
    assert not phones.sent and not list_cases(owner=owner())
    drain(phones)
    assert len(list_cases(owner=owner())) == 1
    assert len(phones.sent) == 2
    assert not snapshot(owner())["case"]
    assert not TestClient(app).get("/api/cases").json()["cases"]
    assert post(packet(msg)).json()["results"][0]["state"] == "HANDLED"
    drain(phones)
    assert len(phones.sent) == 2


def test_meta_buttons_deadline_recovery_and_returned_pdf(phones):
    phones.inbound("Demo serum")
    first, old = phones.decision()
    phones.inbound("Demo serum", phone=OTHER)
    phones.inbound(action=old, context=first, phone=OTHER)
    assert current(OTHER)["approved_recipients"] == []
    phones.inbound("yes")
    assert not current()["approved_recipients"]
    phones.inbound("APPROVE", context=first)
    assert current()["state"] == "WAITING_FOR_QUOTES"
    drain(phones, 5)
    assert current()["state"] == "AWAITING_REPLAN_APPROVAL"
    pivot, button = phones.decision()
    assert pivot != first
    phones.inbound(action=button, context=first)
    phones.inbound("APPROVE PIVOT")
    assert current()["approved_recipients"] == ["AE-SAMPLE-A"]
    phones.inbound("APPROVE PIVOT", context=pivot)
    drain(phones, 20)
    assert current()["state"] == "AWAITING_FINAL_APPROVAL"
    final, _ = phones.decision()
    phones.inbound("APPROVE PACK", context=pivot)
    assert not phones.uploads
    event = phones.inbound("APPROVE PACK", context=final)
    assert current()["has_pack"]
    assert len(phones.uploads) == 1
    assert sha256(phones.uploads[0]).hexdigest() == current()["pdf_sha256"]
    assert phones.sent[-1][1:] == (
        EXPORTER,
        {
            "type": "document",
            "document": {
                "id": "1",
                "filename": f"OriginBridge-{current()['case_id'][-8:]}.pdf",
                "caption": "Review copy only",
            },
        },
    )
    post(packet(event))
    drain(phones)
    assert len(phones.uploads) == 1 and not [addr for _, addr, _ in phones.sent if addr in (A, B)]


def test_cloud_file_ingress_and_wrong_hash(phones):
    phones.inbound("India shipment in 12 days")
    corrupt = phones.attachment(SHEET.read_bytes(), SHEET.name, MIME)
    corrupt["document"]["sha256"] = "invalid"
    phones.inbound(attachment=corrupt)
    assert not list_cases(owner=owner())
    assert "couldn’t read" in phones.texts()[-1]
    clean = phones.attachment(SHEET.read_bytes(), SHEET.name, MIME)
    event = phones.inbound(attachment=clean)
    assert current()["channel"] == "whatsapp_forward"
    post(packet(event))
    drain(phones)
    assert len(phones.downloads) == 2
    phones.approve()
    drain(phones, 100)
    assert not current()["quotes"]  # no synthetic evidence inserted
    assert any("Dear Supplier A" in text for text in phones.texts())
    with transaction() as db:
        assert all(r[0] == "{}" for r in db.execute("SELECT data FROM ob_tasks WHERE kind='inbound'"))


def test_test_handsets_supplier_reply_is_tied_to_one_request(phones):
    from fpdf import FPDF

    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("JOIN TEST B", phone=B)
    phones.inbound("Demo serum paired")
    assert not any("Dear Supplier" in t for t in phones.texts(A))
    phones.approve()
    sent_request = next(r[0] for r in phones.sent if r[1] == A and "Dear Supplier A" in str(r[2]))
    assert "Delivery is unconfirmed" in phones.texts()[-1]
    for number, state in ((B, "delivered"), (A, "sent")):
        post(packet(status={"recipient_id": number, "status": state, "id": sent_request}))
    drain(phones)
    assert not any("reports delivery" in t for t in phones.texts())
    for state in ("delivered", "read", "sent", "delivered"):
        post(packet(status={"recipient_id": A, "status": state, "id": sent_request}))
    drain(phones)
    assert len([t for t in phones.texts() if "reports delivery" in t]) == 1
    terms = "Price AED 123,400. Quote valid for 7 days. Delivery in 18 calendar days."
    phones.inbound(terms, phone=A)
    phones.inbound(terms, phone=B, context=sent_request)
    phones.inbound(terms, phone=EXPORTER)
    assert not current()["quotes"]
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(170, 7, terms)
    phones.inbound(phone=A, context=sent_request, attachment=phones.attachment(bytes(pdf.output())))
    c = current()
    assert c["latest_quote"]["source"] == "uploaded_pdf" and c["latest_quote"]["lead_time_days"] == 18
    assert c["state"] == "AWAITING_REPLAN_APPROVAL"
    assert not any("Dear Supplier" in t for t in phones.texts(B))
    phones.approve()
    sent_b = next(r[0] for r in phones.sent if r[1] == B and "Dear Supplier B" in str(r[2]))
    phones.inbound(terms, phone=A, context=sent_request)
    assert len(current()["quotes"]) == 1
    phones.inbound("Total AED 125,000. Delivery in 9 calendar days. No declaration.", phone=B, context=sent_b)
    assert current()["state"] == "AWAITING_EVIDENCE" and len(current()["quotes"]) == 2
    assert not current()["has_pack"]


def test_no_join_no_send_and_unconfirmed_delivery_never_retried(phones):
    phones.inbound("Demo serum paired")
    phones.approve()
    assert not phones.texts(A) and "couldn’t send" in phones.texts()[-1]
    phones.unknown = True
    phones.inbound("Status")
    sends = len(phones.sent)
    drain(phones, 200)
    assert len(phones.sent) == sends
    with transaction() as db:
        assert db.execute("SELECT 1 FROM ob_tasks WHERE state='uncertain'").fetchone()


def test_unconfigured_is_closed(phones, monkeypatch):
    with pytest.raises(Rejected):
        Graph()
    monkeypatch.setenv("WHATSAPP_TEST_CONTACTS", "{}")
    assert not handle_whatsapp_webhook_payload(packet(phones.message("Demo serum")))["handled_count"]
    with pytest.raises(Rejected):
        Graph()


def test_mime_mismatch_and_unsupported_media(phones):
    bad = phones.attachment(b"fake", "wrong.csv", "application/pdf")
    with pytest.raises(Rejected):
        parse_message(phones.message(attachment=bad), phones)
    assert not phones.downloads
    phones.inbound(attachment={"type": "image", "image": {"caption": "APPROVE"}})
    assert not list_cases(owner=owner()) and "couldn’t read" in phones.texts()[-1]


def test_no_reissue_during_document_recheck_or_after_contact_change(phones, monkeypatch):
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("Demo serum paired")
    config = {"exporters": [EXPORTER, OTHER], "suppliers": {"AE-SAMPLE-A": "971000000007", "AE-SAMPLE-B": B}}
    monkeypatch.setenv("WHATSAPP_TEST_CONTACTS", json.dumps(config))
    phones.approve()
    assert not current()["approved_recipients"]
    config["suppliers"]["AE-SAMPLE-A"] = A
    monkeypatch.setenv("WHATSAPP_TEST_CONTACTS", json.dumps(config))
    phones.inbound("Status")
    phones.approve()
    assert sum("Dear Supplier A" in text for text in phones.texts(A)) == 1
    from cepa.agent_runtime import refresh_clock

    c = current()
    refresh_clock(c["case_id"], owner=owner(), revision=c["revision"])
    drain(phones)
    phones.inbound("Status")
    drain(phones, 60)
    assert sum("Dear Supplier A" in text for text in phones.texts(A)) == 1
    with transaction() as db:
        assert db.execute("SELECT COUNT(*) FROM ob_tasks WHERE kind='paired_send'").fetchone()[0] == 1


def test_stale_service_window_blocks_outbound_without_calling_graph(phones):
    msg = phones.message("Demo serum")
    assert post(packet(msg)).json()["handled_count"] == 1
    assert run_once(remote=True, client=phones)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_dialog SET last_in=?", (time.time() - 86388,))
    drain(phones)
    assert not phones.sent


def test_restart_does_not_replay_uncertain_post(phones):
    msg = phones.message("Hello")
    post(packet(msg))
    assert run_once(remote=True, client=phones)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_tasks SET state='busy',due=0 WHERE kind='outbound'")
    drain(phones)
    assert not phones.sent
    with transaction() as db:
        assert db.execute("SELECT state FROM ob_tasks WHERE kind='outbound'").fetchone()[0] == "uncertain"


def test_graph_wire_contract_and_no_untrusted_media_redirect(phones, monkeypatch):
    from cepa import whatsapp_graph as wire
    from io import BytesIO

    class FakeHTTP:
        def __init__(self):
            self.requests = []
            self.responses = []

        def open(self, req, timeout):
            assert timeout <= 15
            self.requests.append(req)
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return BytesIO(response if isinstance(response, bytes) else json.dumps(response).encode())

    http = FakeHTTP()
    monkeypatch.setattr(wire, "build_opener", lambda *args: http)
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "synthetic-token")
    monkeypatch.setenv("WHATSAPP_GRAPH_VERSION", "v25.0")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    graph = Graph()
    data = b"%PDF-1.7 fixture"
    url = "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=123"
    proof = {
        "id": "123",
        "file_size": len(data),
        "mime_type": "application/pdf",
        "sha256": sha256(data).hexdigest(),
    }
    http.responses.extend([{**proof, "url": url}, data, {"id": "555"}, {"messages": [{"id": "wamid.local"}]}])
    assert graph.retrieve("123")[1] == data
    assert graph.upload(data) == "555"
    assert graph.send(EXPORTER, wire.text_message("review")) == "wamid.local"
    assert [r.full_url for r in http.requests] == [
        f"https://graph.facebook.com/v25.0/123?phone_number_id={BIZ}",
        url,
        f"https://graph.facebook.com/v25.0/{BIZ}/media",
        f"https://graph.facebook.com/v25.0/{BIZ}/messages",
    ]
    assert all(r.get_header("Authorization") == "Bearer synthetic-token" for r in http.requests)
    assert b'name="messaging_product"' in http.requests[2].data and data in http.requests[2].data
    assert json.loads(http.requests[3].data)["to"] == EXPORTER
    http.responses.append({**proof, "url": "https://media.invalid/whatsapp_business/file"})
    with pytest.raises(Rejected):
        graph.retrieve("123")
    assert len(http.requests) == 5
    with pytest.raises(Rejected):
        graph.send("971000000009", wire.text_message("review"))
    http.responses.append(TimeoutError())
    with pytest.raises(UnknownDelivery):
        graph.send(EXPORTER, wire.text_message("review"))
    assert len(http.requests) == 6


def paired_start(phones):
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("Demo serum paired")
    phones.approve()
    return next(mid for mid, addr, p in phones.sent if addr == A and "Dear Supplier A" in str(p))


def test_single_correction_replied_to_then_supplier_pdf_and_pack_returned_to_owner(phones):
    from cepa.agent_runtime import _quote_from_fixture

    request = paired_start(phones)
    bad = _quote_from_fixture(current(), "expired_declaration")
    phones.inbound(phone=A, context=request, attachment=phones.attachment(bad))
    assert current()["state"] == "AWAITING_EVIDENCE"
    correction = next(
        mid for mid, addr, p in phones.sent if addr == A and p.get("context", {}).get("message_id") == request
    )
    phones.inbound(phone=A, context=correction, attachment=phones.attachment(bad))
    assert sum(bool(p.get("context")) for _, addr, p in phones.sent if addr == A) == 1
    from cepa.quotes import make_sample_supplier_quote_pdf

    c = current()
    good = make_sample_supplier_quote_pdf(
        supplier_name="Supplier A",
        zone="Test",
        supplier_id="AE-SAMPLE-A",
        case_id=c["case_id"],
        line_id=c["target_line_id"],
        item_desc="All test units. Test specification met.",
        quoted_price_aed=124200,
        lead_time_days=9,
        origin_declaration_attached=True,
        valid_until=c["ship_by"],
    )
    event = phones.inbound(phone=A, context=correction, attachment=phones.attachment(good))
    assert current()["can_attest"] and not phones.uploads
    code = phones.texts()[-1].split("QUOTE PDF ")[-1][:6]
    assert "CHECKED " + code in phones.texts()[-1]
    phones.inbound(f"QUOTE PDF {code}", phone=OTHER)
    phones.inbound("QUOTE PDF 00X000")
    assert not phones.uploads
    phones.inbound(f"QUOTE PDF {code}")
    assert phones.uploads == [good]
    assert phones.sent[-1][1] == EXPORTER and phones.sent[-1][2]["document"]["filename"] == "Test-quote-A.pdf"
    post(packet(event))
    drain(phones)
    assert not current()["has_pack"] and len(current()["quotes"]) == 3
    phones.inbound(f"CHECKED {code} {c['ship_by']} Test spec, full quantity and signed declaration p2")
    assert current()["state"] == "AWAITING_FINAL_APPROVAL"
    phones.inbound(f"QUOTE PDF {code}")
    assert len(phones.uploads) == 1
    phones.approve()
    assert current()["has_pack"] and len(phones.uploads) == 2
    phones.inbound("Status")
    assert len(phones.uploads) == 2 and "Reply PACK" in phones.texts()[-1]
    phones.inbound("PACK")
    assert len(phones.uploads) == 3 and phones.uploads[1] == phones.uploads[2]
    assert sha256(phones.uploads[-1]).hexdigest() == current()["pdf_sha256"]
    assert not any(p["type"] == "document" and dest != EXPORTER for _, dest, p in phones.sent)


def test_rejoin_cannot_revive_old_request_or_reminder(phones):
    request = paired_start(phones)
    phones.inbound("STOP", phone=A)
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("Total AED 124200. Delivery in 9 days.", phone=A, context=request)
    drain(phones, 4 * 3600 + 2)
    assert not current()["quotes"]
    assert not any(p.get("context") for _, addr, p in phones.sent if addr == A)


def test_only_one_same_terms_follow_up_even_after_reminder_or_repeated_events(phones):
    request = paired_start(phones)
    drain(phones, 4 * 3600 + 3)
    reminders = [r for r in phones.sent if r[1] == A and r[2].get("context", {}).get("message_id") == request]
    assert len(reminders) == 1 and "still waiting" in reminders[0][2]["text"]["body"]
    phones.inbound("Total AED 124200. Delivery in 9 days. No declaration.", phone=A, context=reminders[0][0])
    assert current()["state"] == "AWAITING_EVIDENCE"
    phones.inbound("Status")
    drain(phones, 6 * 3600)
    assert sum(bool(p.get("context")) for _, addr, p in phones.sent if addr == A) == 1


def test_changed_supplier_file_is_not_relayed(phones):
    from cepa.agent_runtime import _quote_from_fixture

    request = paired_start(phones)
    data = _quote_from_fixture(current(), "supplier_quote")
    # Today's A offer is 18 days, outside 12. Generate an eligible one for this test.
    from cepa.quotes import make_sample_supplier_quote_pdf

    c = current()
    okay = make_sample_supplier_quote_pdf(
        supplier_name="Supplier A",
        zone="Test",
        supplier_id="AE-SAMPLE-A",
        case_id=c["case_id"],
        line_id=c["target_line_id"],
        item_desc="Test specification met.",
        quoted_price_aed=124200,
        lead_time_days=11,
        origin_declaration_attached=True,
        valid_until=c["ship_by"],
    )
    msg = phones.inbound(phone=A, context=request, attachment=phones.attachment(okay))
    media_id = msg["document"]["id"]
    code = phones.texts()[-1].split("QUOTE PDF ")[-1][:6]
    phones.files[media_id] = (phones.files[media_id][0], data)
    phones.inbound(f"QUOTE PDF {code}")
    assert not phones.uploads and "file transfer" in phones.texts()[-1]
    assert not current()["has_pack"] and current()["can_attest"]


def sealed_demo(phones):
    phones.inbound("Demo serum")
    phones.approve()
    drain(phones, 7)
    phones.approve()
    drain(phones, 18)
    phones.approve()
    assert current()["has_pack"]
    return current()


@pytest.mark.parametrize("scope", ["chamber", "origin"])
def test_whatsapp_scoped_reader_and_return_loop_with_separate_release(phones, scope):
    from cepa.case_store import get_case_pack_artifacts

    old = sealed_demo(phones)
    command = scope + " copy"
    phones.inbound(command, phone=OTHER)
    assert len(phones.uploads) == 1
    phones.inbound(command)
    data = phones.uploads[-1]
    out = phones.sent[-1]
    assert out[1] == EXPORTER and out[2]["document"]["filename"].endswith(f"-{scope}.txt")
    assert sha256(data).hexdigest() == old["reviewer_file_hashes"][scope + ".json"]
    env = json.loads(data)
    raw = base64.b64decode(env["data"])
    assert b"126850" not in raw and b"124200" not in raw
    doc = json.loads(raw)
    assert doc["scope"] == scope and bool(doc.get("change")) == (scope == "origin")
    refs = [row["id"] for row in doc["checks"] if row["source"] is None]
    if scope == "chamber":
        chosen = [next(row["id"] for row in doc["checks"] if row.get("field") == "doc_issue_date")]
    else:
        chosen = refs[:2]
        assert chosen
    form = {
        "format": "OriginBridge/return/1",
        "case_id": old["case_id"],
        "version": 1,
        "scope": scope,
        "items": chosen,
        "copy_sha256": env["proof"]["payload_sha256"],
        "note": "APPROVE PACK",
    }

    def attach(form):
        phones.inbound(attachment=phones.attachment(json.dumps(form).encode(), "return.txt", "text/plain"))

    attach({**form, "copy_sha256": "0" * 64})
    assert current() == old and "doesn’t match" in phones.texts()[-1]
    attach(form)
    assert current() == old
    original, action = phones.decision()
    phones.inbound("yes")
    assert current() == old
    phones.inbound(action=action, context=original)
    assert current()["version"] == 2 and not current()["has_pack"]
    if scope == "origin":
        import re

        for item in chosen:
            code = re.search(r"SOURCE ([A-F0-9]{6}) ", phones.texts()[-1])[1]
            phones.inbound(f"SOURCE {code} 2 Test reference")
    else:
        import re

        code = re.search(r"SOURCE ([A-F0-9]{6}) ", phones.texts()[-1])[1]
        date = old["shipment"]["assessment_date"]
        before = current()
        phones.inbound(f"SOURCE {code} 2 {date}")
        assert current() == before
    assert not current()["has_pack"]
    phones.approve()
    assert current()["state"] == "AWAITING_FINAL_APPROVAL" and not current()["has_pack"]
    assert set(current()["correction"]["answers"]) == set(chosen)
    phones.approve()
    updated = current()
    assert updated["has_pack"] and updated["version"] == 2 and updated["seal_hash"] != old["seal_hash"]
    assert (
        get_case_pack_artifacts(old["case_id"], owner=owner(), seal=old["seal_hash"])["pdf_sha256"]
        == old["pdf_sha256"]
    )
    attach(form)
    assert current() == updated
    phones.inbound(action=action, context=original)
    assert current() == updated
    assert len(phones.uploads) == 3


def test_agent_activity_reports_provider_receipts_not_approvals(phones):
    request = paired_start(phones)
    phones.inbound("Who did you message?")
    assert "delivery unconfirmed" in phones.texts()[-1] and "A · request" in phones.texts()[-1]
    post(packet(status={"recipient_id": A, "status": "delivered", "id": request}))
    drain(phones)
    phones.inbound("Activity")
    assert "A · request · delivered" in phones.texts()[-1]
    assert "• B ·" not in phones.texts()[-1] and A not in phones.texts()[-1]


def test_agreement_update_retires_old_pair_and_does_not_silently_contact_anyone(phones):
    old = paired_start(phones)
    phones.inbound("Set limit AED 9000")
    assert current()["state"] == "AWAITING_OUTREACH_APPROVAL"
    assert sum("Dear Supplier A" in p for p in phones.texts(A)) == 1
    phones.approve()
    assert sum("Dear Supplier A" in p for p in phones.texts(A)) == 2
    phones.inbound("Delivery in 12 days. Total AED 119000.", phone=A, context=old)
    assert not current()["quotes"]


def test_custom_pair_is_local_only_and_new_shipment_resets_it(phones, monkeypatch):
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("New paired test")
    assert "only available" in phones.texts()[-1]
    monkeypatch.setenv("OB_HANDSETS_PRIVATE", "local-test")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    phones.inbound("New paired test")
    assert "only available" in phones.texts()[-1]
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    phones.inbound("New paired test")
    assert "fictional figures" in phones.texts()[-1]
    phones.inbound("New shipment")
    phones.inbound("Shipping in 12 days")
    phones.inbound(attachment=phones.attachment(SHEET.read_bytes(), SHEET.name, MIME))
    assert current()["channel"] == "whatsapp_forward"
    phones.approve()
    assert current()["rfq"]["status"] == "APPROVED_UNSENT"
    assert not any("Dear Supplier" in row for row in phones.texts(A))


def test_independent_supplier_input_through_paired_phones(phones, monkeypatch):
    from io import BytesIO
    from openpyxl import load_workbook
    from fpdf import FPDF

    monkeypatch.setenv("OB_HANDSETS_PRIVATE", "local-test")
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("New paired test")
    phones.inbound("Shipping in 12 days")
    book = load_workbook(SHEET)
    book["Materials"]["C10"] = "50 ml PET bottles and pumps for test moisturiser"
    book["Materials"]["E10"] = 117000
    buf = BytesIO()
    book.save(buf)
    phones.inbound(attachment=phones.attachment(buf.getvalue(), "New.xlsx", MIME))
    assert current()["channel"] == "whatsapp_lab"
    assert len(phones.texts(A)) == 1
    phones.approve()
    mid, _, body = next(row for row in phones.sent if row[1] == A and "Dear Supplier" in str(row))
    assert "test moisturiser" in current()["original_shipment"]["bom_lines"][3]["description"]
    assert "cosmetic packaging" in str(body) and "3923.30" in str(body)
    assert not any(secret in str(body) for secret in ("moisturiser", "117,000", "117000", "650,000"))
    exp = current()["ship_by"]
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(
        160,
        9,
        "Test only. Total AED 124,000. Quote valid for 7 days. Delivery in 10 calendar days. "
        "Signed UAE origin declaration attached. Origin declaration valid until " + exp + ".",
    )
    data = bytes(pdf.output())
    offer = phones.attachment(data)
    phones.inbound(attachment=offer)
    assert not current()["quotes"]  # Only the supplier's own reply can fulfil this request
    phones.inbound(phone=A, context=mid, attachment=offer)
    assert current()["can_attest"] and current()["latest_quote"]["lead_time_days"] == 10
    code = phones.texts()[-1].split("QUOTE PDF ")[-1][:6]
    phones.inbound("QUOTE PDF " + code)
    assert phones.uploads == [data]
    phones.inbound(f"CHECKED {code} {exp} LAB-491 page 2")
    assert not current()["has_pack"] and current()["deal"]["switch_cost_aed"] == 7000
    phones.approve()
    assert current()["has_pack"]


def test_offline_input_cannot_be_sent_by_a_later_online_worker(phones, monkeypatch):
    monkeypatch.setenv("OB_HANDSETS_PRIVATE", "local-test")
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("New paired test")
    phones.inbound("12 days")
    phones.inbound(attachment=phones.attachment(SHEET.read_bytes(), SHEET.name, MIME))
    assert current()["channel"] == "whatsapp_lab"
    mid, token = phones.decision()
    assert post(packet(phones.message(action=token, context=mid))).status_code == 200
    assert run_once(remote=True, client=phones)
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    drain(phones)
    assert not any("Dear Supplier" in row for row in phones.texts(A))


# Exporter mode exercises the same signed HTTP boundary and message queue, with
# reserved synthetic phone IDs, CEPA_OFFLINE_ONLY=1 and a recording transport.
@pytest.fixture
def exporter_replies(phones, monkeypatch):
    from cepa.whatsapp_graph import Sandbox
    monkeypatch.setenv("ORIGINBRIDGE_WHATSAPP_MODE", "exporter")
    monkeypatch.setenv("WHATSAPP_GRAPH_VERSION", "v21.0")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "local-inbound-verification")
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "local-offline-only")
    monkeypatch.setenv("WHATSAPP_SUPPLIER_ROUTES", json.dumps({"AE-CAPACO-JAFZA": A, "AE-MPI-DIP": B}))
    assert Sandbox.configured().mode == "exporter"
    with pytest.raises(Rejected):
        Graph()
    return phones


def named_workbook():
    from io import BytesIO
    from openpyxl import load_workbook
    work = load_workbook(SHEET)
    work["Shipment"]["C24"] = "directory"
    out = BytesIO()
    work.save(out)
    return out.getvalue()


def cloud_case(phone=EXPORTER):
    from cepa.whatsapp_graph import Sandbox
    channel = Sandbox.configured().owner(phone)
    return get_case(list_cases(owner=channel)[0]["case_id"], owner=channel)


def test_two_way_exporter_without_preregistered_test_phone(exporter_replies, monkeypatch):
    from cepa.whatsapp_graph import Sandbox
    p = exporter_replies
    inbound = "971000000038"
    p.inbound("Source serum 21 days", phone=inbound)
    assert cloud_case(inbound)["selected_supplier_id"] == "AE-CAPACO-JAFZA"
    mid, action = p.decision(inbound)
    p.inbound("APPROVE", phone=inbound, context=mid)
    assert cloud_case(inbound)["state"] == "WAITING_FOR_QUOTES"
    assert any("Dear CAPACO" in s for s in p.texts(inbound))
    assert not p.texts(A)
    assert not list_cases(owner=owner(inbound))
    p.inbound("Quote: Total AED 123000. Delivery in 28 days.", phone=inbound)
    assert cloud_case(inbound)["selected_supplier_id"] == "AE-MPI-DIP"
    pivot, _ = p.decision(inbound)
    p.inbound("APPROVE PIVOT", phone=inbound, context=mid)
    assert cloud_case(inbound)["state"] == "AWAITING_REPLAN_APPROVAL"
    p.inbound("APPROVE PIVOT", phone=inbound, context=pivot)
    assert any("Dear Modern Plastic Industry" in s for s in p.texts(inbound))
    assert not p.texts(B)
    monkeypatch.setenv("WHATSAPP_EXPORTERS", json.dumps([EXPORTER]))
    assert not Sandbox.configured().exporter(inbound)
    assert post(packet(p.message("Hello", phone=inbound))).json()["handled_count"] == 0
    monkeypatch.setenv("WHATSAPP_EXPORTERS", json.dumps([A]))
    assert Sandbox.configured() is None


def test_direct_consent_one_recipient_and_one_pivot(exporter_replies):
    p = exporter_replies
    p.inbound("JOIN AE-CAPACO-JAFZA", phone=A)
    p.inbound("JOIN AE-MPI-DIP", phone=B)
    p.inbound("India shipment in 21 days")
    p.inbound(attachment=p.attachment(named_workbook(), SHEET.name, MIME))
    c = cloud_case()
    assert c["selected_supplier_id"] == "AE-CAPACO-JAFZA"
    assert not any("Dear " in s for s in p.texts(A))
    p.approve()
    req = next(m for m, phone, body in p.sent if phone == A and "Dear CAPACO" in str(body))
    assert len([s for s in p.texts(A) if "Dear " in s]) == 1
    quote = "Total AED 123,000. Delivery in 24 calendar days."
    p.inbound(quote, phone=B, context=req)
    assert not cloud_case()["quotes"]
    p.inbound(quote, phone=A, context=req)
    assert cloud_case()["state"] == "AWAITING_REPLAN_APPROVAL"
    assert cloud_case()["selected_supplier_id"] == "AE-MPI-DIP"
    assert not any("Dear " in s for s in p.texts(B))
    p.approve()
    assert len([s for s in p.texts(B) if "Dear Modern Plastic Industry" in s]) == 1
    p.inbound("STOP", phone=B)
    drain(p, 15000)
    assert len([s for s in p.texts(B) if "OriginBridge · RFQ" in s]) == 1


def test_consent_change_during_approval_returns_to_draft(exporter_replies):
    p = exporter_replies
    p.inbound("JOIN AE-MPI-DIP", phone=B)
    p.inbound("India shipment in 12 days")
    p.inbound(attachment=p.attachment(named_workbook(), SHEET.name, MIME))
    assert cloud_case()["selected_supplier_id"] == "AE-MPI-DIP"
    mid, action = p.decision()
    p.inbound("STOP", phone=B)
    p.inbound(context=mid, action=action)
    assert not cloud_case()["approved_recipients"]
    assert not any("Dear " in s for s in p.texts(B))
    p.approve()
    assert any("Dear Modern Plastic Industry" in s for s in p.texts())
    assert not any("Dear " in s for s in p.texts(B))


def test_named_supplier_has_no_generated_fake_quote(client):
    from cepa.examples import DEMO_SCENARIOS
    s = {**DEMO_SCENARIOS["skincare_india"]["shipment"], "sourcing_mode": "directory"}
    c = client.post("/api/cases", json={"shipment": s, "bank_lc_max_lead_days": 21}).json()
    assert c["selected_supplier_id"] == "AE-CAPACO-JAFZA"
    case = "/api/cases/" + c["case_id"]
    c = client.post(case+"/approve-outreach", json={"supplier_id": c["selected_supplier_id"], "revision": c["revision"]}).json()
    r = client.post(case+"/supplier-reply", json={"supplier_id": c["selected_supplier_id"],
                    "revision": c["revision"],"scenario": "supplier_quote"})
    assert r.status_code == 400 and not client.get(case).json()["quotes"]
