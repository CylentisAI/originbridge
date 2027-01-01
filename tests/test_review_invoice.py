"""Confirm only the updated owner bill. A reviewer never receives the private worksheet."""
import json

import pytest
from fastapi.testclient import TestClient

from cepa import agent_runtime, channel_policy
from cepa.review_remediation import declaration_before_invoice
from cepa.web_app import app
from test_invoice_basis import margin, prepared, reconcile, sign
from test_negotiation import CASES, Exporter
from test_review_service import (_act, _challenge, _grant, _header, _mcp, _mid, _ok, _proof, _read, _state)


def restricted(data):
    text = json.dumps(data)
    for marker in ("Private charge", "Private invoice", "Private file 4412", "_invoice_basis", "worksheet"):
        assert marker not in text


def grant(x, record, role):
    shared = _act(x.web, record, "grant", **_grant(role))
    return _header(shared), shared["grant"]["id"]


def verify_pair(x, visitor, v1, grants):
    v2 = x.read()
    assert v2["version"] == 2 and v1["seal_hash"] != v2["seal_hash"]
    for edition in (v1, v2):
        assert agent_runtime.get_public_seal_verification(x.key, edition["seal_hash"])["valid"]
    earlier = v1["doc_audit"]["invoice_basis"]
    later = v2["doc_audit"]["invoice_basis"]
    assert earlier["status"] == later["status"] == "confirmed" and earlier != later
    for role, (auth, grant_id) in grants.items():
        _read(visitor, auth, "changes", 403, version=2, compare_to=1)
        _act(x.web, v1, "extend", confirmed=True, grant_id=grant_id, version=2, share_costs=role == "calculation")
        diff = _read(visitor, auth, "changes", version=2, compare_to=1)
        restricted(diff)
        basis = [change for change in diff["changes"] if change["field"] == "invoice_basis"]
        assert bool(basis) == (role == "calculation")
        if basis:
            assert len(basis) == 1 and basis[0]["before"] == earlier and basis[0]["after"] == later
        else:
            for receipt in (earlier, later):
                assert receipt["receipt_sha256"] not in json.dumps(diff)


def test_only_calculation_grant_can_read_a_ddp_reconciliation_across_approved_editions(monkeypatch):
    x = prepared(monkeypatch)
    try:
        reconcile(x)
        c = sign(x)
        with TestClient(app) as reader:
            key = _ok(reader.get("/api/health"))["public_key_hex"]
            grants = {role: grant(x, c, role) for role in ("calculation", "origin", "chamber")}
            stamp = c["doc_audit"]["invoice_basis"]
            for role, (auth, _) in grants.items():
                record = _read(reader, auth, "evidence")
                restricted(record)
                proof = _read(reader, auth, "verify")
                assert _proof(proof["reader"], key) == record["copy"]
                if role != "chamber":
                    assert _proof(proof["supplement"], key)["shared"] == record
                assert _mcp(reader, auth, "retrieve_review_evidence", version=1)["result"]["structuredContent"] == record
                for question in ("How was this DDP invoice reconciled to FOB?", "هل طابق المصدّر الفاتورة مع قيمة فوب؟"):
                    reply = _read(reader, auth, "explain", question=question)
                    restricted(reply)
                    assert reply["intent"] == ("calculation" if role == "calculation" else "restricted")
                if role != "calculation":
                    assert stamp["receipt_sha256"] not in json.dumps(record)
                    continue
                calc = record["calculation"]
                assert calc["documents"]["invoice_basis"] == stamp
                assert calc["economics"]["conditional_seller_saving_aed"] == 14000
                assert calc["economics"]["conditional_buyer_saving_aed"] is None
                trial = _read(reader, auth, "counterfactual",
                              change={"kind": "material_value", "line_id": "INPUT-01", "value_aed": 43000})
                assert "invoice_basis_unconfirmed" in trial["assumptions"]
                assert not trial["after"]["documents"]["release_ready"]
                assert "invoice_basis" not in trial["after"]["documents"]
                restricted(trial)
            origin = grants["origin"][0]
            issue = _read(reader, origin, "determine", **_challenge(c, item="materials", line_id="INPUT-01"))["request"]
            req = dict(request_id=issue["id"], confirmed=True)
            _act(x.web, c, "open", **req, mode="manual", suppliers=[])
            changed = x.read()
            assert changed["doc_audit"]["invoice_basis"] == {"status": "stale"}
            assert not declaration_before_invoice(changed)
            assert channel_policy._documents(changed, "forward").tool == "check_documents"
            answer = {"item": "materials", "page": 7, "reference": "Shared materials check"}
            _act(x.web, c, "answer", 409, **req, sources=[answer])
            assert x.read()["revision"] == changed["revision"]
            reconcile(x)
            assert _act(x.web, c, "answer", **req, sources=[answer])["state"] == "SCREEN_COMPLETE"
            fields = x.read()["materials_request"]
            result = _act(x.web, c, "sign", **req, approver_name="Fictional operator", checked=True,
                          reference=answer["reference"], page=7, bom_sha256=fields["bom_sha256"],
                          evidence_sha256=fields["evidence_sha256"])
            assert result["signed"] and not result["shared"]
            verify_pair(x, reader, c, grants)
    finally:
        x.web.close()


def supplier_invoice(x):
    """Run the original three fictional responses, at the same FOB and a higher invoice."""
    source = x.read()["original_shipment"]
    source["incoterm"] = "DDP"
    for row in source["supporting_docs"]:
        if row.get("doc_incoterm"):
            row["doc_incoterm"] = "DDP"
        if row["doc_type"] == "commercial_invoice":
            row.update(doc_value_aed=source["fob_value_aed"] + 14000, source_page=3)
            row["text"] = f"Commercial invoice {row['doc_id']} · DDP Mumbai · AED 664,000 · HS 3304.99.90."
        if row["doc_type"] == "letter_of_credit":
            row["doc_value_aed"] = source["fob_value_aed"] + 40000
            row["text"] = f"Irrevocable documentary credit {row['doc_id']} · Ceiling AED 690,000 · DDP Mumbai."
    c = _ok(x.web.post(CASES, json={"shipment": source}))
    x.key = c["case_id"]
    base = CASES + "/" + x.key + "/"
    for scenario in ("supplier_quote", "expired_declaration", "supplier_quote"):
        if c["state"] != "AWAITING_EVIDENCE":
            c = _ok(x.web.post(base + "approve-outreach", json={
                "revision": c["revision"], "supplier_id": c["selected_supplier_id"]}))
        c = _ok(x.web.post(base + "supplier-reply", json={"revision": c["revision"], "scenario": scenario}))
    assert c["state"] == "AWAITING_DOCUMENTS" and margin(x)["invoice_basis"]["can_review"]
    reconcile(x)
    c = x.read()
    return _ok(x.web.post(base + "approve-pack", json={
        "revision": c["revision"], "acknowledge_cost": True, "approver_name": "Fictional approver",
        "quote_sha256": c["latest_quote"]["sha256"], "transfer_aed": 0}))


@pytest.mark.parametrize("early_confirmation,reopen", [(False, False), (True, False), (False, True)])
def test_checked_declaration_precedes_one_fresh_invoice_without_bypassing_other_holds(
        monkeypatch, early_confirmation, reopen):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter()
    try:
        c = supplier_invoice(x)
        with TestClient(app) as reader:
            grants = {"calculation": grant(x, c, "calculation")}
            auth = grants["calculation"][0]
            seller = c["latest_quote"]["supplier_id"]
            issue = _read(reader, auth, "determine", **_challenge(c))["request"]
            req = dict(request_id=issue["id"], confirmed=True)
            _act(x.web, c, "open", **req, mode="manual", suppliers=[seller])
            opened = x.read()
            assert declaration_before_invoice(opened)
            assert channel_policy._documents(opened, "forward").tool == "review_status"
            assert _state(x.web, c)["data"]["requests"][0]["declaration_first"]
            for blocker in ({"missing_fields": ["A missing declaration page"]}, {"drafts": ["draft invoice"]},
                            {"absent_documents": ["packing_list"]}, {"discrepancies": [{"code": "HS_CODE_MISMATCH"}]},
                            {"planning_allowed": False}, {"invoice_basis": {"status": "blocked"}}):
                assert not declaration_before_invoice({**opened, "doc_audit": {**opened["doc_audit"], **blocker}})
            # A guessed source has no reviewed-replacement event or receipt.
            response = x.web.post(CASES + "/" + x.key + "/respond", json={
                "revision": opened["revision"], "confirmed": True,
                "sources": [{"item": "declaration", "reference": "D-204", "page": 2}]})
            assert response.status_code == 409 and x.read()["revision"] == opened["revision"]
            year = int(c["ship_by"][:4]) + 1
            text = f"BOM-04. Signed origin declaration ref D-204. Made in UAE. Valid until {year}-10-12. Page 2."
            row = _act(x.web, c, "upload", **req, supplier_id=seller, event_id=_mid(), text=text)["record"]
            assert row["status"] == "review"
            if early_confirmation:
                reconcile(x)
                assert not declaration_before_invoice(x.read())
            _act(x.web, c, "accept", **req, ids={seller: row["id"]}, fit_checked=True)
            held = x.read()
            assert held["state"] == "AWAITING_DOCUMENTS"
            assert held["doc_audit"]["invoice_basis"] == {"status": "stale"}
            assert not held["doc_audit"]["release_ready"] and not held["correction"]["pending"]
            assert not declaration_before_invoice(held)
            assert channel_policy._documents(held, "forward").tool == "check_documents"
            payload = dict(**req, acknowledge_cost=True, approver_name="Fictional approver", transfer_aed=0,
                           quote_sha256=c["latest_quote"]["sha256"])
            _act(x.web, c, "sign", 409, **payload)
            # Even before the new invoice is confirmed, a corrected declaration
            # must retire the old approval without forcing an inaccurate receipt.
            assert _state(x.web, c)["data"]["requests"][0]["withdraw_before_invoice"]
            if reopen:
                prior = dict(**req, ids={seller: row["id"]})
                _act(x.web, c, "revisit", 409, **prior, quote_sha256="0" * 64)
                _act(x.web, c, "revisit", **prior, quote_sha256=payload["quote_sha256"])
                changed = x.read()
                assert declaration_before_invoice(changed)
                assert not changed["correction"]["answers"] and not changed["correction"].get("resolved_evidence")
                assert not changed["doc_audit"]["release_ready"]
                _act(x.web, c, "accept", 409, **prior, fit_checked=True)
                _act(x.web, c, "sign", 409, **payload)
                fresh = _act(x.web, c, "upload", **req, supplier_id=seller, event_id=_mid(),
                             text=text.replace("D-204", "D-205"))["record"]
                _act(x.web, c, "accept", **req, ids={seller: fresh["id"]}, fit_checked=True,
                     resolution="Supplier withdrew the old form and signed a fresh one.")
                _act(x.web, c, "sign", 409, **payload)
            reconcile(x)
            current = x.read()
            assert current["state"] == "AWAITING_FINAL_APPROVAL"
            assert current["correction"]["answers"]["declaration"]["reference"] == ("D-205" if reopen else "D-204")
            assert _state(x.web, c)["data"]["requests"][0]["status"] == "ready"
            result = _act(x.web, c, "sign", **payload)
            assert result["signed"] and not result["shared"]
            verify_pair(x, reader, c, grants)
    finally:
        x.web.close()
