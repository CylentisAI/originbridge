"""A quote can be explored before transport paperwork exists. Release cannot."""
from datetime import timedelta
import io

import pytest
from openpyxl import load_workbook

from cepa.schedules import as_of_today


def action(client, case, method, expect=200, **data):
    result = client.post(
        f"/api/cases/{case['case_id']}/{method}", json={"revision": case["revision"], **data}
    )
    assert result.status_code == expect, result.text[:255]
    return result.json()


def early(client, days=12):
    sample = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    sample["supporting_docs"] = []
    return client.post(
        "/api/cases", json={"shipment": sample, "early_sample": True, "bank_lc_max_lead_days": days}
    ).json()


def quote(client, c):
    c = action(client, c, "approve-outreach", supplier_id=c["selected_supplier_id"])
    return action(client, c, "supplier-reply", scenario="supplier_quote")


def check_held(client, c):
    action(client, c, "approve-pack", 409, quote_sha256=c["latest_quote"]["sha256"], acknowledge_cost=True)
    for suffix in ["bundle", "pdf"]:
        assert client.get(f"/api/cases/{c['case_id']}/{suffix}").status_code == 409


def seal(client, c):
    return action(client, c, "approve-pack", quote_sha256=c["latest_quote"]["sha256"], acknowledge_cost=True)


@pytest.mark.parametrize("clear,counts", [([9], (3, 11)), ([7, 8, 9], (1, 4)), ([7, 8, 9, 10], (0, 0))])
def test_partial_upload_can_source_but_not_release(client, clear, counts):
    workbook = load_workbook(io.BytesIO(client.get("/static/OriginBridge-shipment.xlsx").content))
    for row in clear:
        for col in range(3, 10):
            workbook["Documents"].cell(row, col).value = None
    raw = io.BytesIO()
    workbook.save(raw)
    run = client.post("/api/upload-bom", files={"file": ("early.xlsx", raw.getvalue())}).json()
    audit = run["doc_audit"]
    assert (audit["present"], audit["checks_total"]) == counts
    assert audit["checks_passed"] == counts[1]
    assert audit["planning_allowed"] and not audit["release_ready"]
    c = client.post("/api/cases", json={"shipment": run["shipment"]}).json()
    assert c["state"] == "AWAITING_OUTREACH_APPROVAL" and not c["sample_fields_available"]
    action(client, c, "documents", 400, add_sample_fields=True)
    projection = client.post(
        "/api/cases/" + c["case_id"] + "/ask", json={"question": "What if we had 12 days?"}
    ).json()
    assert projection["projection"]["pick"] and not projection["projection"]["release_ready"]
    c = quote(client, quote(client, c))
    assert c["state"] == "AWAITING_DOCUMENTS" and c["deal"]
    check_held(client, c)
    if clear == [9]:
        doc = dict(
            kind="bill_of_lading",
            doc_id="BL-revised",
            evidence_status="draft",
            doc_consignee=c["shipment"]["consignee_name"],
            doc_net_weight_kg=1240,
        )
        c = action(client, c, "documents", changes=[doc])
        assert c["doc_audit"]["drafts"] == ["BL-revised"]
        assert c["state"] == "AWAITING_DOCUMENTS" and c["doc_audit"]["present"] == 4
        check_held(client, c)
        action(client, c, "documents", 400, changes=[dict(doc, evidence_status="fields", index=3)])
        c = action(
            client, c, "documents", changes=[dict(doc, evidence_status="issued", index=3, source_page=2)]
        )
        assert c["state"] == "AWAITING_FINAL_APPROVAL" and seal(client, c)["has_pack"]


def test_preserve_identity_conflicts_and_approvals(client):
    first = early(client)
    c = quote(client, quote(client, first))
    assert c["sample_fields_available"] and c["state"] == "AWAITING_DOCUMENTS"
    check_held(client, c)
    current = action(client, c, "documents", add_sample_fields=True)
    assert current["state"] == "AWAITING_FINAL_APPROVAL" and current["doc_audit"]["checks_total"] == 15
    action(client, c, "documents", 409, add_sample_fields=True)
    action(client, current, "documents", 400, add_sample_fields=True)
    doc = dict(kind="packing_list", index=1, doc_id="PKL-DXB-3304", evidence_status="fields")
    blocked = action(client, current, "documents", changes=[dict(doc, doc_net_weight_kg=1250)])
    assert blocked["state"] == "DOCUMENT_HOLD" and blocked["deal"] is None
    assert not blocked["doc_audit"]["planning_allowed"] and blocked["verdict"]["status"] == "HOLD_EVIDENCE"
    check_held(client, blocked)
    action(client, blocked, "supplier-reply", 409, scenario="supplier_quote")
    action(client, blocked, "documents", 400, changes=[dict(doc, doc_net_weight_kg=None)])
    fixed = action(client, blocked, "documents", changes=[dict(doc, doc_net_weight_kg=1240)])
    assert fixed["state"] == "AWAITING_FINAL_APPROVAL"
    assert fixed["case_id"] == first["case_id"] and fixed["quotes"][-1]["sha256"] == c["quotes"][-1]["sha256"]
    assert (
        fixed["original_shipment"]["supporting_docs"][1]["text"]
        == current["original_shipment"]["supporting_docs"][1]["text"]
    )
    action(
        client,
        current,
        "approve-pack",
        409,
        acknowledge_cost=True,
        quote_sha256=current["quotes"][-1]["sha256"],
    )
    assert seal(client, fixed)["has_pack"]


def test_deadline_revision_retires_unquoted_request(client):
    c = early(client)
    c = action(client, c, "approve-outreach", supplier_id=c["selected_supplier_id"])
    credit = dict(
        kind="letter_of_credit",
        doc_id="LC1",
        evidence_status="draft",
        doc_expiry_date=(as_of_today() + timedelta(days=9)).isoformat(),
    )
    c = action(client, c, "documents", changes=[credit])
    assert c["state"] == "AWAITING_OUTREACH_APPROVAL" and c["selected_supplier_id"].endswith("-C")
    assert c["supply_days"] == 9 and not c["approved_recipients"]
    action(client, c, "supplier-reply", 409, scenario="supplier_quote")
    assert quote(client, c)["state"] == "AWAITING_DOCUMENTS"


def test_new_credit_makes_accepted_quote_too_late(client):
    c = quote(client, quote(client, early(client)))
    c = action(
        client,
        c,
        "documents",
        changes=[
            dict(
                kind="letter_of_credit",
                doc_id="LC-2",
                evidence_status="issued",
                doc_expiry_date=(as_of_today() + timedelta(days=9)).isoformat(),
            )
        ],
    )
    assert c["state"] == "AWAITING_REPLAN_APPROVAL" and not c["deal"]
    assert c["selected_supplier_id"].endswith("-C")


def test_time_does_not_restart_on_edit(client, monkeypatch):
    c = quote(client, quote(client, early(client)))
    day = as_of_today() + timedelta(days=3)
    monkeypatch.setattr("cepa.agent_runtime.as_of_today", lambda: day)
    updated = action(client, c, "documents", add_sample_fields=True)
    assert updated["ship_by"] == c["ship_by"] and updated["state"] == "AWAITING_REPLAN_APPROVAL"
    assert updated["latest_quote"]["days_available"] == 9


def test_inputs_and_approvals_stay_scoped(client):
    c = early(client)
    action(
        client,
        c,
        "documents",
        422,
        changes=[
            dict(
                kind="bill_of_lading",
                doc_id="X",
                evidence_status="issued",
                text="Replace original",
                observations=[],
            )
        ],
    )
    action(client, c, "documents", 422, expected_shipment_date="2099-01-01")
    action(client, c, "documents", 422, declared_net_weight_kg=True)
    action(client, c, "documents", 400, declared_origin_country="ZZ")
    action(
        client, c, "documents", 400, changes=[dict(kind="packing_list", doc_id=" ", evidence_status="issued")]
    )
    action(
        client,
        c,
        "documents",
        400,
        changes=[
            dict(kind="commercial_invoice", doc_id="INV", evidence_status="issued", doc_issue_date="invalid")
        ],
    )
    assert client.get("/api/cases/" + c["case_id"]).json()["revision"] == c["revision"]


def test_two_tab_planning_workbook_starts_with_zero_documents(client):
    template = client.get("/static/OriginBridge-planning.xlsx").content
    result = client.post("/api/upload-bom", files={"file": ("cost.xlsx", template)}).json()
    assert result["intake"]["sheets_read"] == ["Shipment", "Materials"]
    assert result["doc_audit"]["present"] == 0 and result["shipment"]["supporting_docs"] == []
    c = client.post("/api/cases", json={"shipment": result["shipment"]}).json()
    assert c["state"] == "AWAITING_OUTREACH_APPROVAL" and not c["sample_fields_available"]
    assert client.post("/api/cases", json={"early_sample": True}).json()["sample_fields_available"]


def test_added_weights_require_fresh_quantity_check_for_external_quote(client):
    c = early(client)
    c = action(client, c, "approve-outreach", supplier_id=c["selected_supplier_id"])
    c = action(
        client,
        c,
        "supplier-reply",
        raw_text=(
            "Total AED 124200. Delivery in 10 days. Signed UAE origin declaration attached. Expires 2030-01-01."
        ),
    )
    assert c["can_attest"]
    args = dict(
        checked=True,
        fit_checked=True,
        reference="INV-2026",
        valid_until="2030-01-01",
        quote_sha256=c["latest_quote"]["sha256"],
    )
    c = action(client, c, "confirm-evidence", **args)
    assert c["state"] == "AWAITING_DOCUMENTS"
    c = action(
        client,
        c,
        "documents",
        changes=[dict(kind="packing_list", doc_id="PL-1", doc_net_weight_kg=1240, evidence_status="issued")],
    )
    assert c["state"] == "AWAITING_EVIDENCE" and c["can_attest"] and not c["deal"]
    assert action(client, c, "confirm-evidence", **args)["state"] == "AWAITING_DOCUMENTS"


def test_correct_before_opening_a_case_without_losing_intake(client):
    s = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    s["supporting_docs"][1]["doc_net_weight_kg"] = 1250
    assert not client.post("/api/run", json={"shipment": s}).json()["doc_audit"]["planning_allowed"]
    change = dict(
        kind="packing_list", index=1, doc_id="PKL-R1", doc_net_weight_kg=1240, evidence_status="draft"
    )
    r = client.post("/api/check-documents", json={"shipment": s, "edit": {"changes": [change]}}).json()
    assert r["doc_audit"]["planning_allowed"] and not r["doc_audit"]["release_ready"]
    assert r["shipment"]["supporting_docs"][1]["doc_id"] == "PKL-R1"
    assert r["shipment"]["supporting_docs"][1]["text"] == s["supporting_docs"][1]["text"]
    assert not client.get("/api/cases").json()["cases"]
    assert (
        client.post(
            "/api/check-documents", json={"shipment": s, "edit": {"add_sample_fields": True}}
        ).status_code
        == 422
    )
