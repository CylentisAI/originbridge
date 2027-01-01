"""Independent preservation checks for the founder workspace and both later releases.

Only the current HTTP and static interfaces are exercised. No network, Git access,
archive extraction, optional credentials or historic provider model is required.
"""

import json
from hashlib import sha256

import pytest


def _read(response):
    assert response.status_code == 200, (response.url.path, response.status_code)
    return response.json()


@pytest.mark.parametrize(
    "code,expected",
    [
        ("0406.90.00", "EXCLUDED_FROM_CEPA"),
        ("2403.19.00", "EXCLUDED_FROM_CEPA"),
        ("7404.00.99", "EXCLUDED_FROM_CEPA"),
        ("8703.23.91", "EXCLUDED_FROM_CEPA"),
        ("4011.10.10", "EXCLUDED_FROM_CEPA"),
        ("7408.11.90", "HOLD_TRQ_AUTH_REQUIRED"),
        ("7108.12.00", "HOLD_TRQ_AUTH_REQUIRED"),
    ],
)
def test_product_level_planning_gate_precedes_missing_bom(client, code, expected):
    # Five founder test_gap_08 broad exclusions plus copper and bullion.
    # An official schedule can require a different classification or test.
    request = {
        "shipment": {
            "destination_corridor": "UAE-IN",
            "product_name": "Product check",
            "product_hs_code": code,
            "fob_value_aed": 650000,
            "bom_lines": [],
            "has_trq_authorization": False,
            "exporter_name": "Example exporter",
        }
    }
    result = _read(client.post("/api/planning/run", json=request))
    plan = result["verdict"]
    assert plan["scenario_kind"] == "planning" and plan["status"] == expected
    assert plan["duty_at_stake_per_shipment_aed"] == 0 and not plan["swap_plans"]
    assert result["schedule_verdict"]["status"] not in ("QUALIFIES", "QUALIFIES_CONDITIONAL")
    assert result["receipt_bundle"] is None
    if expected == "HOLD_TRQ_AUTH_REQUIRED":
        # Merely toggling a quota flag cannot create origin evidence.
        request["shipment"]["has_trq_authorization"] = True
        changed = _read(client.post("/api/planning/run", json=request))
        assert changed["verdict"]["status"] == "HOLD_EVIDENCE"
        assert not changed["rfq_drafts"] and changed["receipt_bundle"] is None


def test_no_materials_cannot_establish_planning_eligibility(client):
    data = {
        "destination_corridor": "UAE-IN",
        "product_hs_code": "33049990",
        "product_name": "Serum",
        "exporter_name": "Example exporter",
        "fob_value_aed": 650000,
        "bom_lines": [],
    }
    result = _read(client.post("/api/planning/run", json={"shipment": data}))
    assert result["verdict"]["status"] == result["schedule_verdict"]["status"] == "HOLD_EVIDENCE"
    assert not result["rfq_drafts"] and result["receipt_bundle"] is None


def _draft(client, shipment):
    envelope = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "sign_openorigin_dossier",
            "arguments": {"shipment": shipment, "basis": "planning", "reviewer_name": "Planning reviewer"},
        },
    }
    result = _read(client.post("/mcp", json=envelope))["result"]
    assert not result["isError"]
    return result["structuredContent"]


def test_filing_discrepancy_and_explicit_vault_signature_are_bound_to_the_same_inputs(client):
    # Founder test_ruling_05 used a receipt from a different, document-free
    # input. Keep the code discrepancy example and require exact provenance.
    garment = {
        "exporter_name": "Sample apparel company",
        "destination_corridor": "UAE-IN",
        "product_name": "Woven cotton trousers",
        "product_hs_code": "6203.42.00",
        "fob_value_aed": 400000,
        "incoterm": "FOB",
        "consignee_name": "Sample consignee",
        "manufacturing_operation": "substantial_manufacturing",
        "confirmed_final_manufacture_uae": True,
        "bom_lines": [
            {
                "line_id": "TEX-01",
                "description": "Woven fabric and trim",
                "hs_code": "5208.11",
                "origin_country": "AE",
                "origin_verified": True,
                "cost_aed": 250000,
            }
        ],
    }
    mixed = {
        **garment,
        "supporting_docs": [
            {
                "doc_id": "E-1",
                "doc_type": "commercial_invoice",
                "text": "Invoice classification 6110.20",
                "doc_hs_code": "6110.20.00",
                "doc_incoterm": "FOB",
                "doc_consignee": "Sample consignee",
                "doc_value_aed": 400000,
            }
        ],
    }
    review = _read(client.post("/api/planning/run", json={"shipment": mixed}))
    assert "HS_CODE_MISMATCH" in {d["code"] for d in review["doc_audit"]["discrepancies"]}
    assert review["receipt_bundle"] is None and not _draft(client, mixed)["signed"]
    clean = _draft(client, garment)
    assert clean["signed"] and clean["receipt"]["status"] == "planning_draft"
    proof = {k: clean[k] for k in ("public_key_hex", "receipt", "dossier_text")}
    pack = {"shipment": garment, "supplier_declaration_ref": "TRAINING-01", "proof": proof}
    archive = _read(client.post("/api/planning/audit-vault", json=pack))
    assert archive["signed_openorigin_receipt"] and len(archive["vault_sha256"]) == 64
    assert "CAROTAR" in archive["retention_basis"]
    wrong = client.post("/api/planning/audit-vault", json={**pack, "shipment": mixed})
    assert wrong.status_code in (400, 403, 409, 422)


# Canonical digests are from the read-only b63f6c4 founder archive. The
# expected data is independent of the active model and restoration fixture.
def _digest(value):
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(content.encode()).hexdigest()


def test_complete_founder_suppliers_schedules_product_rules_and_fx(client):
    expected = {
        "fx_to_aed": (21, "fa6e21e2ee141d58096726063b8508be4647ac33b7051f2b2e2e085f373492c0"),
        "corridors": (20, "cc7626d0798011c1342cabeca363628bd60942dfc3c6ffc82c3429ff89962a9a"),
        "signed_pending_ratification": (
            6,
            "382b60ce614e6a60777fc8df0df82de2154780f5d8da549951a5bc006b153e17",
        ),
        "tariff_8digit_schedules": (32, "0e06d8f2bbf01bc68b9f1f1c338a8900d95de0a9607a68111f873d22709bb1cd"),
    }
    plan = _read(client.get("/api/planning/rulepacks"))
    assert sum(len(v["psrs"]) for v in plan["corridors"].values()) == 169
    for field, (size, identifier) in expected.items():
        assert len(plan[field]) == size and _digest(plan[field]) == identifier, field
    leads = _read(client.get("/api/suppliers"))
    assert len(leads["suppliers"]) == 20
    assert _digest(leads["suppliers"]) == "a8b9d137e499e77d41f226533ba1e3cf75929604da7367b314b0942d89a2030c"
    assert not {r["supplier_id"] for r in leads["suppliers"]}.intersection(
        r["supplier_id"] for r in leads["exercises"]
    )


def test_original_shipment_fields_survive_the_new_evidence_model(client):
    items = _read(client.get("/api/planning/scenarios"))["scenarios"]
    assert [item["id"] for item in items] == [
        "skincare_india",
        "valves_australia",
        "chocolate_trap",
        "aluminum_india",
        "carotar_audit",
    ]
    # Restrict only the projection used for the comparison. Current models
    # add important evidence, transport and valuation fields to both records.
    shipment_keys = (
        "shipment_id exporter_name exporter_zone destination_corridor product_name product_hs_code "
        "fob_value_aed ex_works_value_aed direct_labor_aed direct_overhead_aed manufacturing_operation "
        "annual_shipments has_trq_authorization incoterm consignee_name declared_net_weight_kg "
        "third_country_transit transit_country transit_under_customs_control transit_non_manipulation_cert "
        "third_party_invoicing_declared bom_lines supporting_docs"
    ).split()
    doc_keys = (
        "doc_id doc_type text referenced_line_ids doc_hs_code doc_value_aed doc_net_weight_kg doc_incoterm "
        "doc_consignee doc_expiry_date doc_issue_date shipped_on_board_date retroactive_endorsement "
        "doc_issuer_name doc_issuer_country"
    ).split()
    for sample in items:
        core = {key: sample["shipment"][key] for key in shipment_keys}
        core["supporting_docs"] = [{key: doc[key] for key in doc_keys} for doc in core["supporting_docs"]]
        sample["shipment"] = core
    assert _digest(items) == "698fbc45c57c8bd48a646243008d473fa2a7c309cc0894c159dc9f17ac55b222"


@pytest.mark.parametrize(
    "family,rows,identifier",
    [
        ("benchmark", 10, "b77a21b5d468f31e6b25e84ddc11222d767c3b119b9083552894fde3c034ad77"),
        ("rulings", 6, "5bc227fa91ea69c241330832201ce31136794ad56eb7be72e6d6d353694df39a"),
    ],
)
def test_historical_evidence_is_complete_and_separate_from_current_validation(
    client, family, rows, identifier
):
    snapshot = _read(client.get("/api/planning/" + family))
    assert snapshot["available"] and snapshot["archive"] == "b63f6c4"
    assert "histor" in snapshot["scope"].lower() and len(snapshot["cases"]) == rows
    historical = {k: item for k, item in snapshot.items() if k not in ("available", "archive", "scope")}
    assert _digest(historical) == identifier
    current = _read(client.get("/api/benchmark" if family == "benchmark" else "/api/v1/rulings-validation"))
    assert current.get("archive") != "b63f6c4" and current["scope"] != snapshot["scope"]
    assert current["passed"] and current["negative_control_rejected"]


def test_each_sample_retains_two_distinct_assessments_and_the_full_radar(client):
    expected = {
        "skincare_india": ("DOES_NOT_QUALIFY", 19),
        "valves_australia": ("HOLD_MISSING_ORIGIN_FACTS", 0),
        "chocolate_trap": ("BLOCKED_INSUFFICIENT_OPERATION", 0),
        "aluminum_india": ("DOES_NOT_QUALIFY", 19),
        "carotar_audit": ("BLOCKED_ORIGIN_CONTRADICTION", 0),
    }
    listing = _read(client.get("/api/planning/rulepacks"))
    observed = {}
    for sample in _read(client.get("/api/planning/scenarios"))["scenarios"]:
        result = _read(client.post("/api/planning/run", json={"shipment": sample["shipment"]}))
        radar = result["radar"]
        assert result["verdict"]["scenario_kind"] == "planning"
        assert result["schedule_verdict"]["headline"] and result["current_review"]
        assert {r["corridor"] for r in radar["corridors"]} == set(listing["corridors"])
        assert {r["corridor"] for r in radar["signed_pending"]} == set(listing["signed_pending_ratification"])
        current = [r for r in radar["corridors"] if r["is_current"]]
        assert len(current) == 1 and current[0]["corridor"] == sample["shipment"]["destination_corridor"]
        assert current[0]["status"] == result["verdict"]["status"]
        observed[sample["id"]] = (
            current[0]["status"],
            sum(bool(r["qualifies_now"]) for r in radar["corridors"]),
        )
        assert radar["qualifies_today_count"] == observed[sample["id"]][1]
        assert not result["receipt_bundle"] and not result["dossier_text"]
    assert observed == expected
