"""Private release, independent signatures and targeted evidence return over real HTTP handlers."""
import base64
import hashlib
import json
import uuid

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient
import pytest
from fpdf import FPDF

from cepa.case_store import transaction
from cepa.web_app import app

OPS = "/api/cases/ops"
ROOM = "/api/review"
HEADER = "x-originbridge-review"


def _mid():
    return uuid.uuid4().hex


def _ok(response, status=200):
    if status == 200:
        assert response.status_code == 200, response.text[:180]
    else:
        assert response.status_code == status
    return response.json()


def _fixture(client):
    case = _ok(client.post("/api/cases", json={}))
    for scenario in ("supplier_quote", "expired_declaration", "supplier_quote"):
        url = f"/api/cases/{case['case_id']}/"
        if case["state"] != "AWAITING_EVIDENCE":
            case = _ok(client.post(url + "approve-outreach", json={
                "revision": case["revision"], "supplier_id": case["selected_supplier_id"]}))
        case = _ok(client.post(url + "supplier-reply", json={"revision": case["revision"], "scenario": scenario}))
    return _ok(client.post(url + "approve-pack", json={
        "revision": case["revision"], "acknowledge_cost": True, "approver_name": "Private Approver",
        "quote_sha256": case["latest_quote"]["sha256"], "transfer_aed": 8850.0}))


def _state(client, case):
    return _ok(client.get(OPS + "/state", params={"case_id": case["case_id"], "tab": "review"}))


def _request(client, case, action, payload):
    current = _state(client, case)
    return {"tab": "review", "action": action, "case_id": case["case_id"], "event_id": _mid(),
            "revision": current["case"]["revision"], "workspace_revision": current["session"]["revision"],
            "room": current["session"]["kind"], "payload": payload}


def _act(client, case, action, status=200, **payload):
    return _ok(client.post(OPS + "/action", json=_request(client, case, action, payload)), status)


def _grant(role="calculation", **options):
    return {"role": role, "name": "Trade adviser", "minutes": 30, "versions": [1], "challenge": True,
            "purpose": {"chamber": "invoice_check", "origin": "origin_check", "calculation": "professional_audit"}[role],
            "confirmed": True, "share_costs": role == "calculation", **options}


def _header(shared):
    return {HEADER: shared["url"].split("#")[1]}


def _read(client, header, action, status=200, version=1, **payload):
    return _ok(client.post(ROOM + "/" + action, json={"version": version, **payload}, headers=header), status)


def _challenge(case, **options):
    return {"item": "declaration", "decision": "request_evidence", "note": "Check the signed replacement",
            "event_id": _mid(), "copy_sha256": case["reviewer_hashes"]["origin"], **options}


def _proof(envelope, expected_key, digest=None):
    proof = envelope["proof"]
    data = base64.b64decode(envelope["data"])
    assert proof["public_key_hex"] == expected_key
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(expected_key)).verify(
        bytes.fromhex(proof["signature_hex"]), data)
    assert hashlib.sha256(data).hexdigest() == proof["payload_sha256"]
    if digest:
        assert digest == proof["payload_sha256"]
    return json.loads(data)


def _pdf(text):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.cell(0, 10, "Coversheet")
    pdf.add_page()
    pdf.multi_cell(170, 7, text)
    return bytes(pdf.output())


def _mcp(reader, header, name=None, **args):
    params = {"name": name, "arguments": args} if name else {}
    request = {"jsonrpc": "2.0", "id": _mid(), "method": "tools/call" if name else "tools/list", "params": params}
    return _ok(reader.post("/mcp", headers=header, json=request))


@pytest.fixture
def demo(client, monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    _ok(client.post(OPS + "/session", json={"action": "demo"}))
    return _fixture(client)


def test_supplier_dispute_multiple_replies_distinct_verified_versions_and_revocation(client, demo):
    c = demo
    key, supplier = c["case_id"], c["selected_supplier_id"]
    start = "/api/cases/" + key
    public = _ok(client.get("/api/health"))["public_key_hex"]
    pdf1 = client.get(start + "/pdf").content
    original = client.get(start + "/reviewer/origin?download=json").json()
    request = _request(client, c, "grant", _grant())
    issued = _ok(client.post(OPS + "/action", json=request))
    auth, grant = _header(issued), issued["grant"]
    assert _ok(client.post(OPS + "/action", json=request)) == {"replayed": True, "issued": True}
    with TestClient(app) as reader, TestClient(app) as phone:
        s = _ok(reader.get(ROOM, headers=auth))
        assert not reader.cookies and not s["requests"] and s["grant"] == grant
        assert grant["versions"] == [1]
        data = _read(reader, auth, "verify")
        assert data["reader"] == original
        assert _proof(data["reader"], public, c["reviewer_hashes"]["origin"])["version"] == 1
        assert _proof(data["supplement"], public)["shared"] == _read(reader, auth, "evidence")
        b = _challenge(c, note="REVIEW_NOTE · Please provide replacement support.")
        issue = _read(reader, auth, "determine", **b)["request"]
        assert _read(reader, auth, "determine", **b)["replayed"]
        _read(reader, auth, "determine", 403, **{**b, "note": "Changed"})
        _read(reader, auth, "determine", 409, **_challenge(c))
        unchanged = _state(client, c)["case"]
        assert unchanged["revision"] == c["revision"] and unchanged["version"] == 1
        assert unchanged["seal_hash"] == c["seal_hash"] and unchanged["has_pack"]
        controls = {"confirmed": True, "request_id": issue["id"]}
        _act(client, c, "open", 403, **controls, mode="handset", suppliers=["AE-SAMPLE-A"])
        opened = _act(client, c, "open", **controls, mode="handset", suppliers=[supplier])
        assert opened["state"] == "AWAITING_DOCUMENTS" and opened["version"] == 2
        fresh = _state(client, c)["case"]
        assert fresh["history"][0]["seal"] == c["seal_hash"]
        assert fresh["correction"]["review_request"] == issue["id"]
        assert fresh["correction"]["pending"] == ["declaration"]
        assert client.get(start + "/pdf?seal=" + c["seal_hash"]).content == pdf1
        assert _read(reader, auth, "verify")["reader"] == original
        _read(reader, auth, "verify", 403, version=2)
        _read(reader, auth, "determine", 409, **_challenge(c, item="production"))
        _ok(client.post(start + "/respond", json={
            "revision": fresh["revision"], "confirmed": True,
            "sources": [{"item": "declaration", "reference": "bypass", "page": 1}]}), 400)
        assert not _state(client, c)["case"]["has_pack"]
        device = {"authorization": "Bearer " + opened["handsets"][0]["url"].split("#")[1]}
        phone_url = "/api/supplier-handset/"
        current = _ok(phone.get(phone_url + "current", headers=device))
        assert current["purpose"] == "review" and len(current["messages"]) == 1
        assert current["messages"][0]["en"] == opened["prompt"]["en"] and "BOM-04" in current["messages"][0]["en"]
        for secret in ("REVIEW_NOTE", key, c["seal_hash"], "126850", "143000", auth[HEADER], grant["name"]):
            assert secret not in json.dumps(current)
        _ok(reader.get(ROOM, headers={HEADER: device["authorization"].split()[1]}), 403)
        _ok(phone.get(phone_url + "current", headers={"authorization": "Bearer " + auth[HEADER]}), 403)
        prompt = {"event_id": _mid(), "text": "Signed declaration ref D-5. BOM-04. Made in China. Expiry 2020-01-02. Page 2."}
        bad = _ok(phone.post(phone_url + "reply", headers=device, json=prompt))
        assert _ok(phone.post(phone_url + "reply", headers=device, json=prompt)) == bad
        assert "conflict" in bad["feedback"]["en"]
        badrow = _state(client, c)["data"]["requests"][0]["records"][0]
        assert "origin_conflict" in badrow["conflicts"] and "expired" in badrow["conflicts"]
        _act(client, c, "accept", 409, **controls, fit_checked=True, ids={supplier: badrow["id"]})
        proof = _pdf(f"Signed origin declaration ref D-204, line BOM-04, made in UAE, valid until {int(c['ship_by'][:4])+1}-10-12.")
        cover = "The requested declaration is enclosed."
        accepted = _ok(phone.post(phone_url + "media", headers=device, data={"event_id": _mid(), "text": cover},
                                  files={"file": ("replacement.pdf", proof, "application/pdf")}))
        assert "human review" in accepted["feedback"]["en"]
        latest = _state(client, c)["data"]["requests"][0]
        new = latest["records"][0]
        assert new["page_basis"] == "extracted" and new["page"] == 2
        assert latest["selection"] == {"ready": True, "conflicts": True, "latest": {supplier: new["id"]}}
        assert len(latest["records"]) == 2 and new["sha256"] == hashlib.sha256(proof).hexdigest()
        private = f"{start}/review-source/{issue['id']}/{new['id']}"
        assert client.get(private).content == proof
        assert client.get(private, params={"part": "cover"}).text == cover
        assert reader.get(private, params={"part": "cover"}, headers=auth).status_code == 404
        assert reader.get(private, headers=auth).status_code == 404
        assert phone.get(private, headers=device).status_code == 404
        _act(client, c, "accept", 400, **controls, fit_checked=True, ids={supplier: new["id"]})
        _act(client, c, "accept", 403, **controls, fit_checked=False, ids={supplier: new["id"]})
        _act(client, c, "accept", 409, **controls, fit_checked=True, ids={supplier: badrow["id"]})
        ready = _act(client, c, "accept", **controls, fit_checked=True, ids={supplier: new["id"]},
                     resolution="The exporter inspected the original for this lot. D-204 supersedes D-5.")
        assert ready["state"] == "AWAITING_FINAL_APPROVAL"
        assert phone.get(phone_url + "current", headers=device).status_code == 403
        active = _state(client, c)["case"]
        assert not active["has_pack"] and active["latest_quote"]["sha256"] == c["latest_quote"]["sha256"]
        assert active["latest_quote"]["quoted_price_aed"] == c["latest_quote"]["quoted_price_aed"]
        assert active["correction"]["answers"]["declaration"]["reference"] == "D-204"
        sign = dict(**controls, quote_sha256=active["latest_quote"]["sha256"],
                    approver_name="Private Approver", transfer_aed=8850.0)
        _act(client, c, "sign", 403, **sign, acknowledge_cost=False)
        sealed = _act(client, c, "sign", **sign, acknowledge_cost=True)
        assert sealed["signed"] and not sealed["shared"]
        v2 = _state(client, c)["case"]
        assert v2["version"] == 2 and v2["seal_hash"] != c["seal_hash"]
        from cepa.review_service import chat
        with transaction() as db:
            owner = db.execute("SELECT owner FROM ob_cases WHERE id=?", (key,)).fetchone()[0]
        words = chat("حالة المراجع", owner=owner, case=v2, day=None)
        assert "Version 2 was signed" in words[0] and "الملاحظة السابقة مفتوحة" in words[1]
        assert all(secret not in " ".join(words) for secret in (auth[HEADER], key, owner, "REVIEW_NOTE"))
        for version in (v2, c):
            state = _ok(client.get("/api/verify-seal/" + key, params={"seal": version["seal_hash"]}))
            assert state["valid"] and state["version"] == version["version"]
            assert state["historical"] == (version["version"] == 1)
        assert _ok(reader.get(ROOM, headers=auth))["grant"]["versions"] == [1]
        assert _ok(reader.get(ROOM, headers=auth))["requests"][0]["returned_version"] is None
        _read(reader, auth, "changes", 403, version=2, compare_to=1)
        _act(client, c, "extend", 403, confirmed=True, grant_id=grant["id"], version=2)
        _act(client, c, "extend", confirmed=True, grant_id=grant["id"], version=2, share_costs=True)
        assert _ok(reader.get(ROOM, headers=auth))["requests"][0]["returned_version"] == 2
        a = _read(reader, auth, "verify")
        b = _read(reader, auth, "verify", version=2)
        assert a["reader"] == original and b["reader"] != original
        assert _proof(a["reader"], public)["version"] == 1
        verified = _proof(b["reader"], public)
        assert verified["version"] == 2
        assert "Private Approver" not in json.dumps(verified) and "REVIEW_NOTE" not in json.dumps(verified)
        selected = verified["change"]["offers"][-1]
        assert selected["replacement"][0]["reference"] == "D-204" and not selected["citation"]
        assert selected["sha256"] == c["latest_quote"]["sha256"]
        changes = _read(reader, auth, "changes", version=2, compare_to=1)
        assert changes["linked"] and changes["shared_fields_only"]
        assert changes["earlier"]["rvc_pct"] == changes["revised"]["rvc_pct"] == 50
        assert changes["earlier"]["saving_aed"] == changes["revised"]["saving_aed"] == 143000
        assert changes["revised"]["reference"] == "D-204"
        assert {"reference", "declaration_expiry_date", "sha256"} <= {r["field"] for r in changes["changes"]}
        reply = _read(reader, auth, "explain", version=2, question="What changed from the original submission?")
        assert reply["comparison"] == changes
        assert _mcp(reader, auth, "review_submission_changes", version=2, compare_to=1)["result"]["structuredContent"] == changes
        audit = _act(client, c, "audit")["events"]
        previous = None
        kinds = []
        for entry in audit:
            row = _proof(entry, public)
            assert row["previous"] == previous
            previous = entry["proof"]["payload_sha256"]
            kinds.append(row["kind"])
        assert kinds == ["grant", "determination", "opened", "evidence", "evidence", "reviewed", "signed", "shared"]
        _read(reader, auth, "determine", 403, version=2, **_challenge(
            v2, item="production", decision="satisfied", responds_to=issue["id"]))
        closed = _read(reader, auth, "determine", version=2, **_challenge(
            v2, decision="satisfied", note="I inspected the new reference and have no further question.",
            responds_to=issue["id"]))["request"]
        assert closed["responds_to"] == issue["id"]
        findings = _ok(reader.get(ROOM, headers=auth))["requests"]
        assert findings[1]["answered_by"] == closed["id"] and findings[1]["reviewed_version"] == 2
        assert findings[1]["status"] == "resolved" and findings[1]["decision"] == "request_evidence"
        assert "No pending" in chat("review history", owner=owner, case=v2, day=None)[0]
        _read(reader, auth, "determine", 403, version=2, **_challenge(
            v2, decision="satisfied", responds_to=issue["id"]))
        assert _act(client, c, "revoke", confirmed=True, grant_id=grant["id"])["revoked"]
        _ok(reader.get(ROOM, headers=auth), 403)
        _read(reader, auth, "evidence", 403)
        assert "error" in _mcp(reader, auth)
        assert "error" in _mcp(reader, auth, "verify_submission_version", version=1)
        with transaction() as db:
            stored = "\n".join(db.iterdump())
            assert auth[HEADER] not in stored and device["authorization"].split()[1] not in stored
            assert "/review#" not in stored and "/supplier-handset#" not in stored



def test_grants_bound_to_copies_roles_owners_and_real_time(client, demo):
    c = demo
    for change, code in (({"confirmed": 1}, 400), ({"confirmed": False}, 403), ({"minutes": 2000}, 400),
                         ({"versions": [2]}, 409), ({"versions": [1, 1]}, 400), ({"unknown": True}, 400),
                         ({"share_costs": False}, 403), ({"purpose": "invoice_check"}, 400)):
        _act(client, c, "grant", code, **_grant(**change))
    with TestClient(app) as reader:
        _ok(client.get(ROOM), 403)
        _ok(client.get(ROOM, headers={HEADER: "x" * 43}), 403)
        _ok(reader.get(OPS + "/state?tab=review&case_id=" + c["case_id"]), 404)
        issued = _act(client, c, "grant", **_grant("chamber"))
        header = _header(issued)
        records = _read(reader, header, "evidence")
        assert set(records) == {"copy", "integrity", "role"}
        assert _act(client, c, "preview", version=1, role="chamber")["copy"] == records["copy"]
        assert "change" not in records["copy"]
        assert "materials" not in _read(reader, header, "draft")
        assert _read(reader, header, "explain", question="What happens if we reject the declaration?")["intent"] == "restricted"
        _read(reader, header, "calculation", 403)
        _read(reader, header, "counterfactual", 403, change={"kind": "reject_origin", "line_id": "BOM-04"})
        _read(reader, header, "evidence", 422, role="calculation")
        _read(reader, header, "evidence", 422, version=True)
        _read(reader, header, "evidence", 403, version=2)
        _read(reader, header, "determine", 403, **_challenge(c, item="production"))
        _read(reader, header, "determine", 403, **_challenge(c, copy_sha256=c["reviewer_hashes"]["chamber"]))
        _read(reader, header, "determine", 403, **_challenge(c, item="licence", copy_sha256=c["reviewer_hashes"]["chamber"],
                                                           line_id="BOM-04"))
        _read(reader, header, "determine", 400, **_challenge(c, item="licence", copy_sha256=c["reviewer_hashes"]["chamber"],
                                                           note=header[HEADER]))
        limited = _act(client, c, "grant", **_grant("origin", challenge=False))
        limited_header = _header(limited)
        partial = _read(reader, limited_header, "evidence")
        assert len(partial["materials"]) == 1 and partial["materials"][0]["is_focus"]
        assert not {"calculation", "documents"} & partial.keys()
        for secret in (c["seal_hash"], "126850", "118000", "8850.0", "Private Approver", "quoted_price_aed",
                       "transfer_aed", "/api/cases", "supplier_id", "cost_aed", "negotiation", header[HEADER]):
            assert secret not in json.dumps(partial)
        _read(reader, limited_header, "determine", 403, **_challenge(c))
        _read(reader, limited_header, "calculation", 403)
        question = _challenge(c, item="licence", copy_sha256=c["reviewer_hashes"]["chamber"])
        reply = _read(reader, header, "determine", **question)
        assert _ok(reader.get(ROOM, headers=limited_header))["requests"] == []
        assert _ok(reader.get(ROOM, headers=header))["requests"] == [reply["request"]]
        unauthorized = _request(client, c, "revoke", {"confirmed": True, "grant_id": issued["grant"]["id"]})
        _ok(reader.post(OPS + "/action", json=unauthorized), 409)
        with transaction(write=True) as db:
            db.execute("UPDATE ob_review_grants SET expires=unixepoch()-1 WHERE id=?", (issued["grant"]["id"],))
        _ok(reader.get(ROOM, headers=header), 403)
        _read(reader, header, "verify", 403)
        _act(client, c, "open", 409, confirmed=True, request_id=reply["request"]["id"], mode="manual")
        _ok(client.delete("/api/cases/" + c["case_id"]))
        _ok(reader.get(ROOM, headers=limited_header), 403)
        with transaction() as db:
            for table in ("grants", "issues", "trail", "responses", "covers", "access"):
                assert db.execute("SELECT count(*) FROM ob_review_" + table).fetchone()[0] == 0


def test_mcp_discovery_and_all_nonbinding_tools_share_authorization(client, demo):
    with TestClient(app) as reader:
        public = _mcp(reader, {})["result"]["tools"]
        assert len(public) == 11
        assert _mcp(reader, {HEADER: "x" * 43})["error"]["code"] == -32001
        scoped = _header(_act(client, demo, "grant", **_grant("origin")))
        auth = _header(_act(client, demo, "grant", **_grant()))
        assert _mcp(reader, {}, "retrieve_review_evidence", version=1)["error"]["code"] == -32001
        assert _mcp(reader, scoped, "inspect_review_calculation", version=1)["error"]["code"] == -32001
        partial = _mcp(reader, scoped)["result"]["tools"]
        full = _mcp(reader, auth)["result"]["tools"]
        assert len(partial) == 16 and len(full) == 18 and full[:11] == public
        methods = {t["name"] for t in full[len(public):]}
        assert methods == {"retrieve_review_evidence", "explain_submission", "inspect_review_calculation",
                           "test_review_counterfactual", "review_submission_changes", "verify_submission_version",
                           "prepare_review_draft"}
        assert not {"inspect_review_calculation", "test_review_counterfactual"} & {t["name"] for t in partial}
        for name in methods:
            if name == "review_submission_changes":
                assert "error" in _mcp(reader, auth, name, version=2, compare_to=1)
                continue
            args = {"version": 1}
            if name == "explain_submission":
                args.update(question="Why is this originating?", language="en", line_id="BOM-04")
            if name == "test_review_counterfactual":
                args.update(change={"kind": "reject_origin", "line_id": "BOM-04"})
            output = _mcp(reader, auth, name, **args)["result"]
            assert not output["isError"] and json.loads(output["content"][0]["text"]) == output["structuredContent"]
            result = output["structuredContent"]
            if name == "prepare_review_draft":
                assert result["draft"] and not result["signed"] and result["items"]
            if name == "explain_submission":
                assert result["intent"] == "origin" and result["read_only"]
            if name == "test_review_counterfactual":
                assert result["mode"] == "hypothetical" and result["after"]["math_passed"] is False
            if name == "verify_submission_version":
                assert result["integrity"]["valid"] and result["integrity"]["reader_files_checked"]
        assert "error" in _mcp(reader, auth, "determine", version=1)
        assert "error" in _mcp(reader, auth, "retrieve_review_evidence", version=1, role="calculation")
        assert "error" in _mcp(reader, auth, "retrieve_review_evidence", version=True)
        receipt = _state(client, demo)
        assert receipt["case"]["revision"] == demo["revision"] and not receipt["data"]["requests"]
        assert all(row["via"] == "mcp" for grant in receipt["data"]["grants"] for row in grant["activity"])


def test_chamber_return_requires_real_changes_and_followup_release(client):
    case = _fixture(client)
    grant = _act(client, case, "grant", **_grant("chamber"))
    header = _header(grant)
    challenge = _challenge(case, item="licence", copy_sha256=case["reviewer_hashes"]["chamber"],
                           note="Please cite the licence reference and page.")
    issue = _read(client, header, "determine", **challenge)["request"]
    earlier = _read(client, header, "determine", **_challenge(
        case, item="factory", copy_sha256=case["reviewer_hashes"]["chamber"]))["request"]
    request = dict(request_id=issue["id"], confirmed=True)
    _act(client, case, "open", 403, mode="handset", **request)
    _act(client, case, "open", mode="manual", **request)
    _act(client, case, "answer", 400, sources=[], **request)
    _act(client, case, "answer", 400, sources=[{"item": "registration", "reference": "REG-02", "page": 1}], **request)
    ready = _act(client, case, "answer", sources=[{"item": "licence", "reference": "LIC-02", "page": 1}], **request)
    assert ready["state"] == "AWAITING_FINAL_APPROVAL"
    _act(client, case, "sign", **request, quote_sha256=case["latest_quote"]["sha256"], transfer_aed=0,
         approver_name="Operator", acknowledge_cost=True)
    _read(client, header, "verify", 403, version=2)
    _act(client, case, "extend", confirmed=True, version=2, grant_id=grant["grant"]["id"])
    delta = _read(client, header, "changes", version=2, compare_to=1)
    assert any(d["field"] == "answer" and d["after"]["reference"] == "LIC-02" for d in delta["changes"])
    assert not {"material", "origin", "economics", "costs"} & {d["section"] for d in delta["changes"]}
    assert "saving_aed" not in delta["revised"] and "line_id" not in delta["earlier"]
    requests = _state(client, case)["data"]["requests"]
    assert next(r for r in requests if r["id"] == earlier["id"])["status"] == "follow_up"
    other = _header(_act(client, case, "grant", **_grant("chamber", versions=[1, 2])))
    _read(client, other, "determine", 403, version=2, **_challenge(
        case, item="factory", decision="satisfied", copy_sha256=delta["to"]["copy_sha256"], responds_to=earlier["id"]))


def test_owner_revokes_supplier_link_and_manual_evidence_cannot_override_conflicts(client, demo):
    case = demo
    supplier = case["latest_quote"]["supplier_id"]
    header = _header(_act(client, case, "grant", **_grant("origin")))
    cmd = _read(client, header, "determine", **_challenge(case))["request"]
    request = {"request_id": cmd["id"], "confirmed": True}
    issued = _act(client, case, "open", **request, mode="handset", suppliers=[supplier])
    first = {"authorization": "Bearer " + issued["handsets"][0]["url"].split("#")[1]}
    renewal = _act(client, case, "rotate", **request, mode="handset", suppliers=[supplier])
    second = {"authorization": "Bearer " + renewal["handsets"][0]["url"].split("#")[1]}
    _ok(client.get("/api/supplier-handset/current", headers=first), 403)
    _ok(client.get("/api/supplier-handset/current", headers=second))
    _act(client, case, "stop", **request)
    _ok(client.get("/api/supplier-handset/current", headers=second), 403)
    reply = {"supplier_id": supplier, "event_id": _mid(),
             "text": f"BOM-04. إقرار منشأ موقع. المرجع D-204. صنع في الإمارات. صالح حتى {int(case['ship_by'][:4])+1}-10-12. صفحة 2."}
    _act(client, case, "upload", 403, **request, **{**reply, "supplier_id": "AE-SAMPLE-A"})
    first = _act(client, case, "upload", **request, **reply)["record"]
    assert first["status"] == "review" and first["page_basis"] == "reported"
    assert _act(client, case, "upload", **request, **reply)["replayed"]
    _act(client, case, "upload", 403, **request, **{**reply, "text": reply["text"] + " NEW"})
    _act(client, case, "upload", **request, **{**reply, "event_id": _mid(), "text": "Origin not confirmed."})
    _act(client, case, "accept", 409, **request, ids={supplier: first["id"]}, fit_checked=True)
    current = _state(client, case)
    assert current["data"]["requests"][0]["status"] == "conflict"
    assert current["case"]["correction"]["pending"] == ["declaration"]
    assert not current["case"]["has_pack"]
    # Unsigned state edits cannot overrule the prior signed determination or the last response.
    with transaction(write=True) as db:
        db.execute("DELETE FROM ob_review_responses WHERE id=?", (first["id"],))
    _ok(client.get(OPS + "/state", params={"case_id": case["case_id"], "tab": "review"}), 409)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_review_issues SET content='{}' WHERE id=?", (cmd["id"],))
    _ok(client.get(ROOM, headers=header), 409)


def test_public_register_has_twenty_individually_sourced_routes(client):
    register = _ok(client.get("/api/review/authorities"))["corridors"]
    assert len(register) == len({r["corridor"] for r in register}) == 20
    assert all(r["direction"] == "UAE_EXPORT" and len(r["common"]) == 3 and r["references"] for r in register)
    for row in register:
        assert all(url.startswith("https://") and locator for locator, url in row["references"])
        for k in ("destination_customs", "destination_competent", "uae_authority", "proof", "limits"):
            assert len(row[k]) == 2 and all(row[k])
