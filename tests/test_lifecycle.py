"""Tests for full CEPA export lifecycle: Multi-CEPA Radar, UCP 600 Doc Audit, Drift Guard, HS Triage & 5-Yr Vault."""
from __future__ import annotations

from fastapi.testclient import TestClient

from cepa.examples import DEMO_SCENARIOS
from cepa.web_app import app

client = TestClient(app)


def test_multi_cepa_radar_on_skincare():
    ship = DEMO_SCENARIOS["skincare_india"]["shipment"]
    r = client.post("/api/run", json={"shipment": ship})
    assert r.status_code == 200
    data = r.json()
    radar = data["radar"]
    assert radar["total_corridors_scanned"] == 20
    assert len(radar["signed_pending"]) == 6
    # Skincare fails UAE-IN (AND logic) but qualifies TODAY in 19 of 20 active UAE CEPAs (including AU, MY, VN, CL, KR, EAEU)!
    au = next(c for c in radar["corridors"] if c["corridor"] == "UAE-AU")
    my = next(c for c in radar["corridors"] if c["corridor"] == "UAE-MY")
    kr = next(c for c in radar["corridors"] if c["corridor"] == "UAE-KR")
    assert au["qualifies_now"] is True
    assert my["qualifies_now"] is True
    assert kr["qualifies_now"] is True
    assert kr["coverage_tier"] == "CHAPTER3_ACTIVE"
    assert radar["qualifies_today_count"] == 19


def test_signed_not_yet_in_force_ratification_guardrail():
    ship = dict(DEMO_SCENARIOS["skincare_india"]["shipment"])
    ship["destination_corridor"] = "UAE-PH"  # Philippines signed Jan 2026, genuinely pending ratification
    r = client.post("/api/run", json={"shipment": ship})
    assert r.status_code == 200
    v = r.json()["verdict"]
    assert v["status"] == "HOLD_TREATY_NOT_IN_FORCE"
    assert v["duty_at_stake_per_shipment_aed"] == 0.0
    assert v["coverage_tier"] == "SIGNED_PENDING_RATIFICATION"


def test_export_doc_and_lc_discrepancy_audit():
    # Skincare has clean 4-doc pack -> CLEAR_FOR_PORT
    clean_ship = DEMO_SCENARIOS["skincare_india"]["shipment"]
    r_clean = client.post("/api/run", json={"shipment": clean_ship}).json()
    assert r_clean["doc_audit"]["overall_status"] == "CLEAR_FOR_PORT"
    assert len(r_clean["doc_audit"]["discrepancies"]) == 0

    # Night Serum (Audit) has HS mismatch, CIF vs FOB, 35kg weight mismatch, consignee mismatch & Ningbo carton conflict!
    bad_ship = DEMO_SCENARIOS["carotar_audit"]["shipment"]
    r_bad = client.post("/api/run", json={"shipment": bad_ship}).json()
    audit = r_bad["doc_audit"]
    assert audit["overall_status"] == "HOLD_DISCREPANCIES_FOUND"
    codes = {d["code"] for d in audit["discrepancies"]}
    assert "HS_CODE_MISMATCH" in codes
    assert "INCOTERM_CONFLICT" in codes
    assert "WEIGHT_MISMATCH" in codes
    assert "CONSIGNEE_SPELLING_MISMATCH" in codes
    assert "CAROTAR_ORIGIN_CONFLICT" in codes
    assert audit["estimated_bank_fee_usd"] >= 1000.0


def test_origin_drift_guard_and_expiry_alert():
    ship = DEMO_SCENARIOS["skincare_india"]["shipment"]
    r1 = client.post("/api/run", json={"shipment": ship}).json()
    # BOM-05 has declaration expiring 2027-01-18 (< 45 days from Dec 2026!)
    assert len(r1["drift_guard"]["expiring_declarations"]) >= 1

    # After swap, shipment qualifies at 50.2% vs 35% cutoff -> huge buffer, but huge 40% FX shock breaks it!
    plan_id = r1["verdict"]["swap_plans"][0]["plan_id"]
    swapped = client.post("/api/apply-swap", json={"shipment": ship, "plan_id": plan_id}).json()
    assert swapped["verdict"]["status"] == "QUALIFIES"
    assert swapped["drift_guard"]["break_even_foreign_cost_rise_pct"] > 20.0

    shock_safe = client.post("/api/drift-test", json={"shipment": swapped["shipment"], "fx_shock_pct": 10.0}).json()
    assert shock_safe["shocked_still_qualifies"] is True
    be = shock_safe["break_even_foreign_cost_rise_pct"]
    assert 20.0 < be < 95.0
    shock_fail = client.post("/api/drift-test", json={"shipment": swapped["shipment"], "fx_shock_pct": min(100.0, round(be + 5.0, 1))}).json()
    assert shock_fail["shocked_still_qualifies"] is False


def test_hs_triage_and_5yr_audit_vault():
    t = client.post("/api/triage-hs", json={"product_description": "tinted lip balm and skincare serum", "corridor": "UAE-IN"}).json()
    assert t["requires_customs_broker_confirmation"] is True
    hs_codes = [c["hs8"] for c in t["candidates"]]
    assert "3304.99.90" in hs_codes
    assert "3304.10.00" in hs_codes

    # Build 5-year CAROTAR audit vault on swapped qualifying skincare shipment
    ship = DEMO_SCENARIOS["skincare_india"]["shipment"]
    r1 = client.post("/api/run", json={"shipment": ship}).json()
    swapped = client.post(
        "/api/apply-swap", json={"shipment": ship, "plan_id": r1["verdict"]["swap_plans"][0]["plan_id"]}
    ).json()
    vault = client.post(
        "/api/audit-vault",
        json={
            "shipment": swapped["shipment"],
            "reviewer_name": "Export Compliance Lead",
            "supplier_declaration_ref": "CAPACO-JAFZA-DECL-2027-01.pdf",
        },
    ).json()
    assert vault["schema"] == "OpenOrigin-AuditVault/0.1"
    assert len(vault["vault_sha256"]) == 64
    assert vault["signed_openorigin_receipt"] is not None
    assert "CAPACO-JAFZA-DECL-2027-01.pdf" in vault["supplier_declaration_attached"]["reference"]


def test_new_lifecycle_mcp_tools():
    tools = client.post("/mcp", json={"jsonrpc": "2.0", "id": 10, "method": "tools/list"}).json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"scan_all_cepa_corridors", "audit_export_doc_pack", "stress_test_origin_drift", "triage_hs_code"} <= names

    r_radar = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "scan_all_cepa_corridors", "arguments": {"scenario_id": "skincare_india"}}},
    ).json()
    assert r_radar["result"]["structuredContent"]["qualifies_today_count"] >= 1

    r_doc = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "audit_export_doc_pack", "arguments": {"scenario_id": "carotar_audit"}}},
    ).json()
    assert r_doc["result"]["structuredContent"]["overall_status"] == "HOLD_DISCREPANCIES_FOUND"

    r_hs = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "triage_hs_code", "arguments": {"product_description": "aluminium curtain wall frames", "corridor": "UAE-IN"}}},
    ).json()
    assert r_hs["result"]["structuredContent"]["candidates"][0]["hs8"] == "7610.10.00"
