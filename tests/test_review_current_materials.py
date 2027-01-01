"""A reviewer can challenge and compare a qualified bill without inventing a supplier."""
from datetime import datetime, timezone
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from cepa import agent_runtime as rt, business_clock
from cepa.web_app import app
from test_negotiation import CASES, Exporter
from test_partner_east_flow import workbook
from test_review_service import (_act, _challenge, _grant, _header, _mcp, _ok, _proof,
                                 _read, _state)


class Anchor(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 30, 8, tzinfo=timezone.utc).astimezone(tz)


@pytest.fixture
def exporter(tmp_path, monkeypatch):
    monkeypatch.setattr(business_clock, "datetime", Anchor)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    path = workbook(tmp_path)
    book = load_workbook(path)
    for cell, value in {"C30": "2027-01-08", "C31": "2027-01-11", "C32": "KR"}.items():
        book["Shipment"][cell] = value
    for cell, value in {"F10": "AE", "G10": "Yes", "H10": "No", "J10": 83,
                        "K10": "Private trade file 9710"}.items():
        book["Materials"][cell] = value
    book.save(path)
    book.close()
    actor = Exporter(create=False)
    try:
        actor.chat(file=path)
        initial = actor.read()
        assert initial["state"] == "SCREEN_COMPLETE" and initial["materials_request"]["ready"]
        _ok(actor.web.post(CASES + "/" + actor.key + "/approve-materials", json={
            "revision": initial["revision"], **attestation(initial)}))
        assert actor.read()["review_basis"] == "current_materials"
        yield actor
    finally:
        actor.web.close()


def attestation(case, **overrides):
    req = case["materials_request"]
    return {"approver_name": "Private reviewer 614", "bom_sha256": req["bom_sha256"],
            "evidence_sha256": req["evidence_sha256"], "reference": "Private combined file 115",
            "page": 5, "checked": True, **overrides}


def review_roles(exporter, guest):
    c = exporter.read()
    public = _ok(exporter.web.get("/api/health"))["public_key_hex"]
    sessions = {}
    for role in ("chamber", "origin", "calculation"):
        ticket = _act(exporter.web, c, "grant", **_grant(role))
        header = _header(ticket)
        sessions[role] = (header, ticket["grant"]["id"])
        share = _read(guest, header, "evidence")
        packet = _read(guest, header, "verify")
        assert _proof(packet["reader"], public) == share["copy"]
        assert _mcp(guest, header, "retrieve_review_evidence", version=1)["result"]["structuredContent"] == share
        preview = _act(exporter.web, c, "preview", role=role, version=1)
        preview.pop("_workspace_revision", None)
        assert preview == share
        for private in ("Private combined file 115", "Private trade file 9710", "Private reviewer 614"):
            assert private not in json.dumps(share)
        if role == "chamber":
            assert "supplement" not in packet and "materials" not in share and "materials" not in share["copy"]
            assert not any(r["id"] == "materials" for r in share["copy"]["checks"])
            continue
        assert _proof(packet["supplement"], public)["shared"] == share
        release = share["copy"]
        assert release["basis"] == "USER_ATTESTED" and "change" not in release
        assert [r["line"] for r in release["materials"]] == [r["line_id"] for r in c["shipment"]["bom_lines"]]
        for m in share["materials"]:
            assert not m["is_focus"] and m["evidence"]["source"] == "current_materials"
            assert not m["evidence"]["reference"] and not m["evidence"]["page"]
            assert not m["evidence"]["verified_by_issuer"] and not m["evidence"].get("lots")
            if role == "origin":
                assert not {"cost_aed", "currency", "cost_foreign", "hs_code"} & m.keys()
                assert "calculation" not in share
        assert "offers" not in _read(guest, header, "explain", question="Show all documents")
        assert _read(guest, header, "explain", question="Which declaration?")["intent"] == "clarify"
        proof = _read(guest, header, "explain", question="What declaration supports this input?", line_id="BOM-04")
        assert proof["intent"] == "declaration" and "No separate supplier" in proof["answer"]
        assert "offers" not in proof and "المصدّر" in proof["ar"]
        for prompt, intent in (("ما الإقرار الداعم لهذا المدخل؟", "declaration"),
                               ("اشرح منشأ هذا المدخل.", "origin"),
                               ("هل انتهت صلاحية إقرار هذا المدخل؟", "expiry"),
                               ("Which evidence covers lot 1?", "clarify")):
            reply = _read(guest, header, "explain", question=prompt, line_id="BOM-04")
            assert reply["intent"] == intent, (prompt, reply["intent"])
    return sessions


def test_exact_roles_trial_private_gate_two_seals_and_revoke(exporter):
    owner, c = exporter.web, exporter.read()
    with TestClient(app) as guest:
        sessions = review_roles(exporter, guest)
        auth = sessions["origin"][0]
        calc = sessions["calculation"][0]
        field = {"item": "materials", "line_id": "BOM-04", "note": "Check production and bill reference"}
        trial = {"kind": "reject_origin", "line_id": field["line_id"]}
        _read(guest, auth, "counterfactual", 403, change=trial)
        _read(guest, calc, "counterfactual", 400, change={**trial, "lot_number": 1})
        test = _read(guest, calc, "counterfactual", change=trial)
        assert test["before"]["verdict"] == "QUALIFIES" and test["after"]["verdict"] != "QUALIFIES"
        assert exporter.read()["seal_hash"] == c["seal_hash"]
        for bad in ({"item": "declaration"}, {"line_id": "BOM-99"}):
            _read(guest, auth, "determine", 403, **_challenge(c, **{**field, **bad}))
        _read(guest, sessions["chamber"][0], "determine", 403,
              **_challenge(c, copy_sha256=c["reviewer_hashes"]["chamber"], **field))
        issue = _read(guest, auth, "determine", **_challenge(c, **field))["request"]
        req = {"confirmed": True, "request_id": issue["id"]}
        _act(owner, c, "open", 403, **req, mode="handset", suppliers=[])
        _act(owner, c, "open", 403, **req, mode="manual", suppliers=["AE-SAMPLE-A"])
        assert exporter.read()["revision"] == c["revision"]
        opened = _act(owner, c, "open", **req, mode="manual", suppliers=[])
        assert not opened["handsets"] and opened["prompt"] is None
        _act(owner, c, "rotate", 409, **req, mode="handset", suppliers=[])
        _act(owner, c, "answer", 400, **req, sources=[])
        ref = {"item": "materials", "reference": "Shareable bill 62", "page": 3}
        _act(owner, c, "answer", 400, **req, sources=[{**ref, "page": True}])
        _act(owner, c, "answer", **req, sources=[ref])
        ready = exporter.read()
        assert ready["state"] == "SCREEN_COMPLETE"
        assert _state(owner, c)["data"]["requests"][0]["status"] == "ready"
        sign = attestation(ready, reference=ref["reference"], page=ref["page"])
        for invalid, status in (({"page": 2}, 403), ({"page": True}, 400), ({"page": 1.5}, 400),
                                ({"reference": "Different record"}, 403), ({"checked": False}, 403),
                                ({"bom_sha256": "e"*64}, 403), ({"evidence_sha256": "e"*64}, 403),
                                ({"quote_sha256": "d"*64}, 400)):
            _act(owner, c, "sign", status, **req, **{**sign, **invalid})
        assert exporter.read()["revision"] == ready["revision"]
        sealed = _act(owner, c, "sign", **req, **sign)
        assert sealed["signed"] and not sealed["shared"]
        changed = exporter.read()
        assert changed["version"] == 2 and changed["review_basis"] == "current_materials"
        assert not changed.get("latest_quote") and not changed.get("selected_supplier")
        assert not changed.get("target_line_id") and not changed.get("approved_recipients")
        assert c["seal_hash"] != changed["seal_hash"]
        for case in (changed, c):
            assert rt.get_public_seal_verification(exporter.key, case["seal_hash"])["valid"]
        for role, (header, grant_id) in sessions.items():
            _read(guest, header, "changes", 403, version=2, compare_to=1)
            _act(owner, c, "extend", confirmed=True, grant_id=grant_id, version=2, share_costs=role=="calculation")
            diff = _read(guest, header, "changes", version=2, compare_to=1)
            assert diff["linked"] and diff["shared_fields_only"]
            assert "Private combined file 115" not in json.dumps(diff)
            assert (ref["reference"] in json.dumps(diff)) == (role != "chamber")
            if role != "chamber":
                assert diff["revised"]["reference_scope"] == "bill" and diff["revised"]["page"] == 3
                assert not diff["revised"].get("line_id") and not diff.get("lots")
        closed = _read(guest, auth, "determine", version=2, **_challenge(
            changed, **field, decision="satisfied", responds_to=issue["id"]))["request"]
        assert closed["responds_to"] == issue["id"]
        for header, grant_id in sessions.values():
            _act(owner, c, "revoke", confirmed=True, grant_id=grant_id)
            _read(guest, header, "evidence", 403, version=1)
            _read(guest, header, "verify", 403, version=2)


@pytest.mark.parametrize(("role", "item"), [("origin", "production"), ("chamber", "licence")])
def test_another_check_separate_private_approval_and_stale_attempts(exporter, role, item):
    c = exporter.read()
    ticket = _act(exporter.web, c, "grant", **_grant(role))
    auth = _header(ticket)
    with TestClient(app) as guest:
        issue = _read(guest, auth, "determine", **_challenge(
            c, item=item, note="Please check the original record.", copy_sha256=c["reviewer_hashes"][role]))["request"]
        req = {"confirmed": True, "request_id": issue["id"]}
        _act(exporter.web, c, "open", **req, mode="manual")
        _act(exporter.web, c, "answer", **req,
             sources=[{"item": item, "reference": "External source 914", "page": 3}])
        ready = exporter.read()
        command = attestation(ready, reference="Private current source 646")
        path = CASES + "/" + exporter.key + "/approve-materials"
        _ok(exporter.web.post(path, json={"revision": c["revision"], **command}), 409)
        assert exporter.read()["state"] == "SCREEN_COMPLETE"
        _ok(exporter.web.post(path, json={"revision": ready["revision"], **command}))
        _act(exporter.web, c, "sign", 409, **req, **command)
        _read(guest, auth, "verify", 403, version=2)
        _act(exporter.web, c, "extend", confirmed=True, grant_id=ticket["grant"]["id"], version=2)
        diff = _read(guest, auth, "changes", version=2, compare_to=1)
        assert "External source 914" in json.dumps(diff)
        assert "Private current source 646" not in json.dumps(diff)
        if role == "origin":
            assert not diff["revised"]["reference"]
            assert not any(m["evidence"]["reference"] for m in _read(guest, auth, "evidence", version=2)["materials"])
