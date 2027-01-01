"""Exercise consent, attachment and approval ordering against disposable signed review editions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import base64
import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from cepa import review_intake as intake
from cepa.case_store import InvalidStateTransitionError, transaction
from cepa.web_app import app
from test_whatsapp_transport import phones  # noqa: F401  pytest fixture
from test_review_service import (
    OPS, ROOM, _act, _challenge, _fixture, _grant, _header, _mid, _ok, _pdf, _read, _request, _state,
)

PHONE = "/api/supplier-handset/"
CHAT = "/api/cases/chat/"
REASON = "Inspected the corrected supplier declaration and checked the new lot reference."


class Exercise:
    def __init__(self, client, guest, phone):
        self.owner, self.guest, self.phone = client, guest, phone
        _ok(client.post(OPS + "/session", json={"action": "demo"}))
        self.case = c = _fixture(client)
        self.sid, self.key = c["selected_supplier_id"], c["case_id"]
        self.base = "/api/cases/" + self.key
        self.quote = c["latest_quote"]["sha256"]
        self.issued = _act(client, c, "grant", **_grant())
        self.auth = _header(self.issued)
        finding = _read(guest, self.auth, "determine", **_challenge(c))["request"]
        self.scope = {"request_id": finding["id"], "confirmed": True}
        result = self.act("open", mode="handset", suppliers=[self.sid])
        self.device = {"authorization": "Bearer " + result["handsets"][0]["url"].split("#")[1]}
        self.date = str(int(c["ship_by"][:4]) + 1) + "-12-31"
        self.text = f"Signed declaration ref DX-204. BOM-04. Made in UAE. Valid until {self.date}. Page 2."

    def view(self):
        return _state(self.owner, self.case)

    def request(self):
        return self.view()["data"]["requests"][0]

    def ids(self):
        return self.request()["selection"]["latest"]

    def payload(self, action, **fields):
        return _request(self.owner, self.case, action, {**self.scope, **fields})

    def act(self, action, expected=200, **fields):
        return _act(self.owner, self.case, action, expected, **{**self.scope, **fields})

    def send(self, text=None, expected=200, event=None):
        return _ok(self.phone.post(PHONE + "reply", headers=self.device,
                                   json={"text": text or self.text, "event_id": event or _mid()}), expected)

    def file(self, data, *, note="", event=None, expected=200):
        return _ok(self.phone.post(PHONE + "media", headers=self.device,
                                  data={"text": note, "event_id": event or _mid()},
                                  files={"file": ("source.pdf", data, "application/pdf")}), expected)

    def manual(self, text="", expected=200, **kwargs):
        return self.act("upload", expected, text=text, supplier_id=self.sid, event_id=_mid(), **kwargs)

    def accept(self, expected=200, resolution="", ids=None):
        return self.act("accept", expected, fit_checked=True, ids=ids or self.ids(), resolution=resolution)

    def reopen(self, expected=200, **options):
        return self.act("revisit", expected, **{"ids": self.ids(), "quote_sha256": self.quote, **options})

    def direct(self, revision):
        return self.owner.post(self.base + "/approve-pack", json={**self.terms(), "revision": revision})

    def terms(self):
        return {"quote_sha256": self.quote, "acknowledge_cost": True, "approver_name": "Private operator",
                "transfer_aed": 0}

    def chat(self, text="", action=""):
        return self.owner.post(CHAT + "message", json={"mid": _mid(), "expected": self.key,
                                                        "action": action, "text": text})

    def focus(self):
        return _ok(self.owner.post(CHAT + "focus", json={"case_id": self.key}))

    def held(self, reason):
        current = self.request()
        marker = current["records"][0]
        assert marker["source"] == "unavailable" and marker["status"] == "conflict"
        assert marker["sha256"] is None and marker["cover_sha256"] is None
        assert reason in marker["conflicts"]
        assert current["status"] == "conflict"
        assert current["selection"]["latest"] == {self.sid: marker["id"]}
        assert not current["selection"]["ready"]
        assert self.view()["case"]["state"] == "AWAITING_DOCUMENTS"
        route = self.base + f"/review-source/{current['id']}/{marker['id']}"
        for suffix in ("", "?part=cover"):
            _ok(self.owner.get(route + suffix), 403)
        return current


@pytest.fixture
def fx(client, monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    with TestClient(app) as guest, TestClient(app) as phone:
        yield Exercise(client, guest, phone)


def _scan():
    blank = FPDF()
    blank.add_page()
    blank.line(10, 10, 50, 10)
    return bytes(blank.output())


def test_scanned_withdrawal_blocks_old_ids_without_saving_private_bytes_and_requires_fresh_evidence(fx):
    fx.send()
    old = fx.ids()
    stale = fx.payload("accept", ids=old, fit_checked=True)
    marker, note = _mid(), "Private-cover-1. Withdrawal of previous declaration. Hold pending confirmation."
    body = _scan()
    response = fx.file(body, note=note, event=marker)
    assert "on hold" in response["feedback"]["en"]
    assert fx.file(body, note=note, event=marker) == response
    current = fx.held("unreadable")
    assert len(current["records"]) == 2
    with transaction() as db:
        row = db.execute("SELECT * FROM ob_review_responses WHERE id=?", (current["records"][0]["id"],)).fetchone()
        assert row["body"] == b"" and note not in row["details"]
        assert db.execute("SELECT COUNT(*) FROM ob_review_covers").fetchone()[0] == 0
    history = _act(fx.owner, fx.case, "audit")["events"]
    decoded = [base64.b64decode(rec["data"]) for rec in history]
    assert all(note.encode() not in data and body not in data for data in decoded)
    assert note not in json.dumps(fx.view()) and note not in json.dumps(_ok(fx.guest.get(ROOM, headers=fx.auth)))
    _ok(fx.owner.post(OPS + "/action", json=stale), 409)
    fx.accept(409, ids=old, resolution=REASON)
    fx.accept(409, resolution=REASON)
    assert "on hold" in fx.send()["feedback"]["en"]
    assert fx.request()["selection"]["superseded"] == [fx.sid]
    fx.accept(409, resolution=REASON)
    fx.send(fx.text.replace("204", "205"))
    fx.accept(400)
    fx.accept(resolution=REASON)
    seal = fx.act("sign", **fx.terms())
    assert seal["signed"] and seal["version"] == 2 and not seal["shared"]
    assert fx.view()["case"]["history"][0]["seal"] == fx.case["seal_hash"]
    _read(fx.guest, fx.auth, "evidence", 403, version=2)


@pytest.mark.parametrize("method,reason", [
    ("manual_empty", "unreadable"), ("manual_link", "unreadable"), ("manual_bad_encoding", "unreadable"),
    ("manual_oversize", "over_limit"), ("manual_marker", "over_limit"),
    ("phone_empty", "unreadable"), ("phone_oversize", "over_limit"), ("phone_marker", "over_limit"),
    ("phone_scan", "unreadable"), ("stop", "withdrawn"), ("storage", "storage_limit"),
    ("reply_cap", "reply_limit"),
])
def test_private_receipt_boundaries_never_restore_earlier_terms(fx, method, reason, monkeypatch):
    mid = _mid()
    fx.send(event=mid)
    old = fx.ids()
    if method == "manual_empty":
        fx.manual(fx.text, pdf="")
    elif method == "manual_link":
        fx.manual("Prior claim withdrawn. See https://example.invalid/new")
    elif method == "manual_bad_encoding":
        fx.manual("Prior claim withdrawn.", pdf="not base64")
    elif method == "manual_oversize":
        fx.manual(pdf=base64.b64encode(b"X" * 1_200_001).decode())
    elif method == "manual_marker":
        fx.manual(problem=reason)
    elif method == "phone_empty":
        fx.file(b"", note=fx.text)
    elif method == "phone_oversize":
        fx.file(b"X" * (intake.MAX_QUOTE + 1), note=fx.text)
    elif method == "phone_marker":
        _ok(fx.phone.post(PHONE + "review-issue", headers=fx.device,
                          json={"reason": reason, "event_id": _mid()}))
    elif method == "phone_scan":
        fx.file(_scan(), note=fx.text)
    elif method == "stop":
        assert fx.send("STOP", event=mid)["closed"]
        _ok(fx.phone.get(PHONE + "current", headers=fx.device), 403)
    elif method == "storage":
        monkeypatch.setattr(intake, "MAX_BYTES", len(fx.text.encode()) + 8)
        fx.send("Revoke earlier claim.")
    elif method == "reply_cap":
        monkeypatch.setattr(intake, "MAX_RESPONSES", 1)
        for _ in range(3):
            assert "limit" in fx.send("Earlier claim no longer valid.")["feedback"]["en"]
    assert len(fx.held(reason)["records"]) == 2
    fx.accept(409, ids=old, resolution=REASON)
    assert not fx.view()["case"]["has_pack"]


def test_unrelated_or_unconfirmed_submissions_leave_the_authorised_lot_alone(fx):
    fx.send()
    previous = fx.request()
    fx.act("upload", 403, confirmed=False, supplier_id=fx.sid, problem="unreadable", event_id=_mid())
    fx.act("upload", 403, supplier_id="AE-SAMPLE-C", problem="over_limit", event_id=_mid())
    fx.act("upload", 400, supplier_id=fx.sid, problem="over_limit", text="new", event_id=_mid())
    fx.act("upload", 400, supplier_id=fx.sid, problem="withdrawn", event_id=_mid())
    fx.act("stop")
    fx.file(_scan(), expected=403)
    assert fx.request()["records"] == previous["records"] and fx.request()["selection"]["ready"]
    assert fx.accept()["state"] == "AWAITING_FINAL_APPROVAL"


def test_reopen_after_check_retains_private_history_withdraws_authority_and_demands_new_proof(fx):
    source = _pdf(fx.text)
    fx.file(source, note="Please see the enclosed file.")
    ids = fx.ids()
    fx.accept()
    ready = fx.view()["case"]
    assert ready["state"] == "AWAITING_FINAL_APPROVAL"
    assert ready["correction"]["resolved_evidence"]["sha256"] == hashlib.sha256(source).hexdigest()
    fx.send("Revised declaration pending.", expected=403)
    fx.manual(fx.text, 409)
    fx.reopen(403, confirmed=False)
    fx.reopen(409, ids={fx.sid: _mid()})
    fx.reopen(409, quote_sha256="0" * 64)
    assert fx.view()["case"]["revision"] == ready["revision"]
    assert fx.reopen()["state"] == "AWAITING_DOCUMENTS"
    current = fx.view()["case"]
    assert current["deal"] is None and current["correction"]["pending"] == ["declaration"]
    assert not current["correction"].get("resolved_evidence") and not current["correction"]["answers"]
    assert current["latest_quote"]["evidence_review"] == fx.case["latest_quote"]["evidence_review"]
    assert current["latest_quote"]["sha256"] == fx.quote
    assert current["revision"] > ready["revision"] and current["history"] == ready["history"]
    assert not fx.request()["selection"]["ready"] and fx.request()["mode"] == "manual"
    fx.act("sign", 409, **fx.terms())
    _ok(fx.direct(ready["revision"]), 409)
    _ok(fx.direct(current["revision"]), 409)
    fx.accept(409, resolution=REASON, ids=ids)
    # A changed cover alone cannot resurrect the exact PDF.
    fx.manual("Replacement cover.", pdf=base64.b64encode(source).decode())
    fx.accept(409, resolution=REASON)
    fresh = fx.manual(fx.text.replace("204", "215"))["record"]
    fx.accept(400)
    fx.accept(resolution=REASON)
    revised = fx.view()["case"]
    _ok(fx.direct(ready["revision"]), 409)
    signed = _ok(fx.direct(revised["revision"]))
    assert signed["state"] == "PACK_GENERATED"
    assert signed["correction"]["resolved_evidence"]["sha256"] == fresh["sha256"]
    assert len(fx.request()["records"]) == 3 and fx.request()["status"] == "returned"
    fx.reopen(409)
    fx.manual(fx.text, 409)
    assert fx.view()["case"]["seal_hash"] == signed["seal_hash"]
    for seal in (fx.case["seal_hash"], signed["seal_hash"]):
        result = _ok(fx.guest.get("/api/verify-seal/" + fx.key, params={"seal": seal}))
        assert result["valid"] and result["historical"] == (seal == fx.case["seal_hash"])


@pytest.mark.parametrize("path", ["review", "desk", "chat", "later_invoice"])
def test_every_final_signature_rechecks_underlying_private_evidence(fx, path, monkeypatch):
    fx.send()
    fx.accept()
    if path == "later_invoice":
        fx.act("sign", **fx.terms())
        current = fx.view()["case"]
        grant = _act(fx.owner, fx.case, "grant", **_grant("chamber", versions=[2]))
        issue = _read(fx.guest, _header(grant), "determine", version=2,
                      **_challenge(current, item="licence", copy_sha256=current["reviewer_hashes"]["chamber"]))
        fx.scope["request_id"] = issue["request"]["id"]
        fx.act("open", mode="manual")
        fx.act("answer", sources=[{"item": "licence", "reference": "Registration-25", "page": 2}])
    before = fx.view()["case"]
    assert not before["has_pack"]
    if path == "chat":
        gate = fx.focus()["gate"]
        assert gate["type"] == "seal"
    original = intake.source_bytes
    attempts = []

    def unavailable(*args, **kwargs):
        attempts.append(1)
        raise InvalidStateTransitionError("A source could not be verified.")

    monkeypatch.setattr(intake, "source_bytes", unavailable)
    if path == "chat":
        reply = fx.chat(action=gate["action"])
        assert reply.status_code in {200, 409}
    elif path in {"desk", "later_invoice"}:
        _ok(fx.direct(before["revision"]), 409)
    else:
        fx.act("sign", 409, **fx.terms())
    assert attempts, "Release did not check its declaration"
    after = fx.view()["case"]
    assert after["state"] == "AWAITING_FINAL_APPROVAL" and not after["has_pack"]
    assert after["version"] == before["version"] and after["history"] == before["history"]
    monkeypatch.setattr(intake, "source_bytes", original)
    fresh = _ok(fx.direct(after["revision"]))
    assert fresh["has_pack"] and fresh["version"] == (3 if path == "later_invoice" else 2)


def test_chat_status_and_stale_buttons_require_the_private_check_before_releasing(fx):
    assert not fx.focus().get("gate")
    for text in ("Status", "RESET SOURCES", "إعادة المراجع"):
        answer = _ok(fx.chat(text))
        last = answer["messages"][-1]
        assert "replacement declaration" in last["en"] and "إقرار بديل" in last["ar"]
        assert "SOURCE " not in last["en"] and not answer.get("gate")
    fx.send()
    fx.accept()
    gate = _ok(fx.chat("Status"))["gate"]
    assert gate["type"] == "seal"
    fx.reopen()
    attempt = fx.chat(action=gate["action"])
    assert attempt.status_code in {200, 409}
    assert not fx.view()["case"]["has_pack"]
    fx.manual(fx.text.replace("204", "216"))
    fx.accept(resolution=REASON)
    updated = _ok(fx.chat("Status"))["gate"]
    assert updated["type"] == "seal" and updated["action"] != gate["action"]
    fx.chat(action=gate["action"])
    assert not fx.view()["case"]["has_pack"]
    latest = _ok(fx.chat("Status"))["gate"]
    record = _ok(fx.chat(action=latest["action"]))["case"]
    assert record["has_pack"] and record["version"] == 2


@pytest.mark.parametrize("first", ["supplier", "exporter"])
def test_validation_and_acceptance_have_a_single_commit_order(fx, monkeypatch, first):
    """Pause the parser while holding its write lock and submit the competing action."""
    fx.send()
    approval = fx.payload("accept", ids=fx.ids(), fit_checked=True)
    started, release, second_started = Event(), Event(), Event()
    orig = intake.inspect

    def blocking(**kwargs):
        started.set()
        assert release.wait(8)
        return orig(**kwargs)

    monkeypatch.setattr(intake, "inspect", blocking)

    def submit(who, signal=False):
        if signal:
            second_started.set()
        if who == "supplier":
            return fx.phone.post(PHONE + "media", headers=fx.device,
                                 data={"event_id": _mid(), "text": "Previous support withdrawn"},
                                 files={"file": ("new.pdf", _scan(), "application/pdf")}).status_code
        return fx.owner.post(OPS + "/action", json=approval).status_code

    with ThreadPoolExecutor(max_workers=2) as worker:
        job = worker.submit(submit, first)
        try:
            assert started.wait(5)
            second = worker.submit(submit, "supplier" if first == "exporter" else "exporter", True)
            assert second_started.wait(3)
        finally:
            release.set()
        assert job.result(timeout=10) == 200
        assert second.result(timeout=10) == (403 if first == "exporter" else 409)
    if first == "supplier":
        fx.held("unreadable")
    else:
        assert fx.view()["case"]["state"] == "AWAITING_FINAL_APPROVAL"
        assert len(fx.request()["records"]) == 1
        fx.reopen()
        assert not fx.request()["selection"]["ready"]


def test_late_provider_receipt_preserves_signed_chat_correction_and_both_reviewer_snapshots(phones):
    from cepa import review_service
    from cepa.case_store import get_case_pack_artifacts
    from cepa.quotes import make_sample_supplier_quote_pdf
    from cepa.schedules import as_of_today
    from test_whatsapp_transport import A, current, drain, owner, packet, paired_start, post

    provider_mid = paired_start(phones)
    c = current()
    proof = make_sample_supplier_quote_pdf(
        supplier_name="Supplier A", zone="Test", supplier_id="AE-SAMPLE-A", case_id=c["case_id"],
        line_id=c["target_line_id"], item_desc="All test units. Test specification met.", quoted_price_aed=124200,
        lead_time_days=9, origin_declaration_attached=True, valid_until=c["ship_by"])
    phones.inbound(phone=A, context=provider_mid, attachment=phones.attachment(proof))
    code = phones.texts()[-1].split("QUOTE PDF ")[-1][:6]
    assert "CHECKED " + code in phones.texts()[-1]
    phones.inbound(f"CHECKED {code} {c['ship_by']} Reviewed lot and signed declaration on page 2")
    phones.approve()
    v1 = current()
    assert v1["has_pack"]

    def command(action, **data):
        return review_service.command("review", action, data, owner=owner(), case=current(), day=as_of_today(),
                                      passports=[])

    invitation = command("grant", **_grant())
    token = invitation["url"].split("#")[1]
    challenge = review_service.guest(token, "determine", {"version": 1, **_challenge(v1)})["request"]
    scope = {"request_id": challenge["id"], "confirmed": True}
    command("open", **scope, mode="manual", suppliers=["AE-SAMPLE-A"])
    phones.inbound("Status")
    assert "replacement declaration" in phones.texts()[-1]
    response = command("upload", **scope, event_id=_mid(), supplier_id="AE-SAMPLE-A",
                       text=f"Signed declaration ref DX-831. BOM-04. Made in UAE. Valid until {c['ship_by']}. Page 2.")
    command("accept", **scope, ids={"AE-SAMPLE-A": response["record"]["id"]}, fit_checked=True)
    phones.inbound("Status")
    phones.approve()
    v2 = current()
    assert v2["version"] == 2 and v2["has_pack"]
    command("extend", grant_id=invitation["grant"]["id"], version=2, share_costs=True, confirmed=True)

    def snapshots():
        result = []
        for version in (v1, v2):
            original = get_case_pack_artifacts(c["case_id"], owner=owner(), seal=version["seal_hash"])
            verify = review_service.guest(token, "verify", {"version": version["version"]})
            details = review_service.guest(token, "evidence", {"version": version["version"]})
            result.append((original["dossier_text"], original["pdf_sha256"], original["receipt_bundle"],
                           verify["reader"], verify["integrity"], details))
        return result

    before = snapshots()
    post(packet(status={"recipient_id": A, "status": "read", "id": provider_mid}))
    drain(phones)
    after = current()
    assert "read" in after["conversation"]["receipts"][0]["en"]
    assert after["events"] == v2["events"] and after["seal_hash"] == v2["seal_hash"]
    assert snapshots() == before



@pytest.mark.parametrize("notice", [
    "This declaration is void.", "The certificate has been invalidated.", "The signature is under review.",
    "Status of this certificate is on hold.", "Declaration superseded.", "It has lapsed.",
    "Signature TBD.", "New declaration required.", "We retract this previous submission.",
    "The manufacturing statement has been rescinded.", "An updated certificate is still required.",
    "نسحب الإقرار السابق", "التوقيع قيد المراجعة", "هذا المستند باطل", "الإقرار مرفوض",
    "الشهادة ملغاة", "الإقرار مسحوب", "بانتظار التوقيع", "شهادة منتهية",
])
def test_affirmative_quote_with_adverse_notice_stays_on_hold_in_text_and_pdf_cover(notice):
    from datetime import date
    case = {"case_id": "OB-" + "1" * 24, "target_line_id": "BOM-04",
            "latest_quote": {"sha256": "2" * 64, "quoted_price_aed": 8000, "lead_time_days": 8}}
    statement = "Signed declaration ref DX-302. BOM-04. Made in UAE. Valid until 2029-01-01. Page 2."
    for attachment in (None, _pdf(statement)):
        record, _ = intake.inspect(text=notice if attachment else statement + " " + notice,
                                   pdf_bytes=attachment, supplier_id="AE-SAMPLE-A", case=case,
                                   minimum_date=date(2028, 1, 1))
        assert record["status"] == "conflict" and "denial_or_uncertainty" in record["conflicts"]


def test_scoped_consent_replay_cannot_replace_markers_or_resume_revoked_review(fx):
    event_id = _mid()
    first = fx.act("upload", supplier_id=fx.sid, event_id=event_id, problem="unreadable")
    duplicate = fx.act("upload", supplier_id=fx.sid, event_id=event_id, problem="unreadable")
    assert duplicate["replayed"] and duplicate["record"] == first["record"]
    fx.act("upload", 403, supplier_id=fx.sid, event_id=event_id, text=fx.text)
    assert len(fx.held("unreadable")["records"]) == 1
    _act(fx.owner, fx.case, "revoke", grant_id=fx.issued["grant"]["id"], confirmed=True)
    _read(fx.guest, fx.auth, "evidence", 403)
    # The owner's already-open workflow is independent of guest readership.
    fx.manual(fx.text)
    fx.accept(resolution=REASON)
    fx.reopen()
    fx.manual(fx.text.replace("204", "207"))
    fx.accept(resolution=REASON)
    assert fx.act("sign", **fx.terms())["signed"]
    _read(fx.guest, fx.auth, "evidence", 403, version=2)
    _act(fx.owner, fx.case, "extend", 403, grant_id=fx.issued["grant"]["id"],
         version=2, share_costs=True, confirmed=True)
