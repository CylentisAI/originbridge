"""Approval, provenance and withdrawal controls where no sourcing change is needed."""
import base64
from hashlib import sha256
from io import BytesIO
import json
from uuid import uuid4
from zipfile import ZipFile

import pytest
from test_negotiation import Exporter, WORKBOOK, CASES
from cepa import agent_runtime as rt, workbook_input, channel
from cepa.channel_input import Incoming
from cepa.reviewer import CorrectionImport, ReturnResponse


@pytest.fixture
def order(monkeypatch):
    # Simulate an exporter editing cost in a real asset after parsing, not
    # substituting a verdict. This is the exact 35% boundary.
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    read = workbook_input._read

    def at_boundary(data):
        fields, materials, docs = read(data)
        entry = list(materials[10])
        entry[3] = 93000
        materials[10] = tuple(entry)
        return fields, materials, docs
    monkeypatch.setattr(workbook_input, "_read", at_boundary)
    x = Exporter(create=False)
    x.chat("I need to dispatch in 12 days")
    return x


def fields(c, **kwargs):
    r = c["materials_request"]
    return {"bom_sha256":r["bom_sha256"], "evidence_sha256":r["evidence_sha256"],
            "revision":c["revision"], "reference":"Origin folder DXB", "page":4, "checked":True, **kwargs}


def approve(x, **opts):
    return x.web.post(f"{CASES}/{x.key}/approve-materials", json=opts)


def test_early_bill_accepts_matching_workbook_later_and_signs_no_offer(order):
    x = order
    result = x.chat(file=WORKBOOK.with_name("OriginBridge-planning.xlsx"))
    assert result["case"]["state"] == "SCREEN_COMPLETE" and not result["gate"]
    before = x.read()
    assert not before["doc_audit"]["release_ready"] and not before["materials_request"]["ready"]
    assert approve(x, **fields(before)).status_code in (403, 409)
    key = x.key
    view = x.chat(file=WORKBOOK)
    ready = x.read()
    assert x.key == key and ready["doc_audit"]["release_ready"] and view["gate"]["type"] == "materials_check"
    assert approve(x, **fields(before, revision=ready["revision"])).status_code in (403, 409)
    approved = approve(x, **fields(ready))
    assert approved.is_success, approved.text[:290]
    verify(x, approved.json())


def verify(x, c):
    assert c["state"] == "PACK_GENERATED" and not c["quotes"] and not c["active_plan"]
    assert not c["selected_supplier_id"] and not c["approved_recipients"] and not c["latest_quote"]
    assert c["shipment"] == c["original_shipment"]
    assert c["deal"]["switch_cost_aed"] == c["deal"]["assumed_transfer_aed"] == 0
    assert c["deal"]["exporter_increment_aed"] == 0
    receipt = rt.get_public_seal_verification(x.key, c["seal_hash"])
    assert receipt["valid"]
    data = x.web.get(f"{CASES}/{x.key}/bundle",params={"seal":c["seal_hash"]})
    with ZipFile(BytesIO(data.content)) as z:
        review = json.loads(z.read("dossier.json"))["case"]
        assert review["materials_review"]["bom_sha256"] == c["verdict"]["bom_sha256"]
        assert review["review_basis"] == "current_materials" and review["target_line_id"] is None
        assert sha256(z.read("review.pdf")).hexdigest() == receipt["pdf_sha256"]
        for scope in ("chamber","origin"):
            b = base64.b64decode(json.loads(z.read(f"reviewer/{scope}.json"))["data"])
            assert sha256(b).hexdigest() == c["reviewer_hashes"][scope]
            payload = json.loads(b)
            assert "change" not in payload and ("materials" in payload) == (scope == "origin")
            assert "cost_aed" not in str(payload) and "supplier_id" not in str(payload)
            if c["version"] == 1:
                assert c["materials_review"]["reference"] not in str(payload)
            elif scope == "origin":
                assert payload["previous"]["version"] == c["version"] - 1
                answer = next(r["answer"] for r in payload["checks"] if r["id"] == "materials")
                assert answer["reference"] == c["materials_review"]["reference"]


def test_whatsapp_two_decisions_no_forwarded_or_voice_authority(order):
    x = order
    v = x.chat(file=WORKBOOK)
    gate = v["gate"]
    assert gate["type"] == "materials_check"
    action = f"تحققت {gate['code']} ٤ ملف الأدلة"
    assert not x.chat(approve=True)["case"]["has_pack"]
    assert x.chat(f"CHECKED {gate['code']} 4 missing files")["gate"]["type"] == "materials_check"
    for flag in [{"voice":True},{"forwarded":True}]:
        channel.receive(x.owner, Incoming(uuid4().hex, text=action, **flag))
        assert x.chat("Status")["gate"]["type"] == "materials_check"
    v = x.chat(action)
    confirmation = v["gate"]
    assert confirmation["type"] == "materials_seal" and not v["case"]["has_pack"]
    for flag in [{"voice":True},{"forwarded":True}]:
        channel.receive(x.owner, Incoming(uuid4().hex, text=confirmation["command_ar"], **flag))
        assert not x.read()["has_pack"]
    assert x.chat("Status")["gate"]["action"] == confirmation["action"]
    approved = x.chat(confirmation["command_ar"])
    assert approved["case"]["has_pack"]
    c = x.read()
    verify(x,c)
    assert c["materials_review"]["page"] == 4
    x.chat(confirmation["command"])
    assert x.read()["seal_hash"] == c["seal_hash"]
    assert sum(ev["event_type"] == "RECORD_APPROVED" for ev in x.read()["events"]) == 1


def test_wrong_party_stale_record_and_misleading_approvals_stop(order):
    x = order
    gate = x.chat(file=WORKBOOK)["gate"]
    first = x.read()
    bad = Exporter(create=False)
    bad.chat("I need to dispatch in 12 days")
    bad.chat(file=WORKBOOK)
    assert bad.web.post(f"{CASES}/{x.key}/approve-materials",json=fields(first)).status_code == 404
    assert approve(bad, **fields(first)).status_code in (403,409)
    command = f"CHECKED {gate['code']} 4 Origin folder DXB"
    assert bad.chat(command)["gate"]["type"] == "materials_check"
    for opts in [{"checked":False},{"bom_sha256":"0"*64},{"page":0},{"reference":"  "},
                 {"revision":None},{"reference":"Reviewed\nnot verified"},{"quote_sha256":"0"*64}]:
        r = approve(x, **fields(first, **opts))
        assert r.status_code in (400,403,409,422), (opts, r.status_code)
    step = x.chat(command)["gate"]
    after = rt.revise_window(x.key, owner=x.owner, revision=first["revision"], reserve=1)
    assert after["materials_request"]["evidence_sha256"] != first["materials_request"]["evidence_sha256"]
    assert not x.chat(step["command"])["case"]["has_pack"]
    assert approve(x, **fields(first)).status_code == 409
    assert approve(x, **fields(first, revision=after["revision"])).status_code in (403,409)
    assert not x.read()["has_pack"]


def test_correction_requires_fresh_matching_source_and_original_is_still_valid(order):
    x = order
    x.chat(file=WORKBOOK)
    first = approve(x, **fields(x.read())).json()
    verify(x, first)
    correction = CorrectionImport(revision=first["revision"], confirmed=True, request={
        "format":"OriginBridge/return/1", "case_id":x.key, "version":1, "scope":"origin",
        "copy_sha256":first["reviewer_hashes"]["origin"], "items":["materials"]})
    opened = rt.return_for_correction(x.key, correction, owner=x.owner)
    assert opened["state"] == "AWAITING_DOCUMENTS" and not opened.get("materials_review")
    assert opened["version"] == 2 and not opened["has_pack"]
    answer = ReturnResponse(revision=opened["revision"], confirmed=True, sources=[
        {"item":"materials","reference":"Revised declarations","page":10}])
    c = rt.respond_to_correction(x.key, answer, owner=x.owner)
    assert c["state"] == "SCREEN_COMPLETE" and c["materials_request"]["ready"]
    assert approve(x, **fields(c)).status_code in (403,409)
    second = approve(x, **fields(c, reference="Revised declarations", page=10)).json()
    assert second["seal_hash"] != first["seal_hash"]
    verify(x, second)
    old = rt.get_public_seal_verification(x.key, first["seal_hash"])
    assert old["valid"] and old["version"] == 1 and old["historical"]


def test_whatsapp_reference_edit_replaces_decision_without_sealing(order):
    x = order
    gate = x.chat(file=WORKBOOK)["gate"]
    first = x.chat(f"CHECKED {gate['code']} 12 WrongpageRef")["gate"]
    assert first["type"] == "materials_seal"
    change = f"تحققت {first['code']} ١٣ مرجع المصنع"
    for refusal in [f"CHECKED {first['code']} 0 New reference",
                    f"CHECKED {first['code']} 9 wrong file",
                    f"CHECKED {gate['code']} 9 Other reference"]:
        assert x.chat(refusal)["gate"]["action"] == first["action"]
    channel.receive(x.owner, Incoming(uuid4().hex, text=change, forwarded=True))
    assert x.chat("Status")["gate"]["action"] == first["action"]
    second = x.chat(change)["gate"]
    assert second["type"] == "materials_seal" and first["action"] != second["action"]
    assert second["materials"] == {"reference":"مرجع المصنع", "page":13}
    assert not x.read()["has_pack"]
    for old in [Incoming(uuid4().hex, text=first["command"]), Incoming(uuid4().hex, action=first["action"])]:
        channel.receive(x.owner, old)
        assert not x.read()["has_pack"]
        assert x.chat("Status")["gate"]["action"] == second["action"]
    assert x.chat(second["command"])["case"]["has_pack"]
    saved = x.read()["materials_review"]
    assert saved["reference"] == "مرجع المصنع" and saved["page"] == 13
