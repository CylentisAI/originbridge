from conftest import fixture
from cepa.agent import apply_swap_plan, run_cepa_agent
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.lifecycle import compute_origin_drift_guard, triage_hs_candidates
from cepa.models import ShipmentInput


def test_cross_market_reclassification():
    data = run_cepa_agent(fixture("C01"))
    rows = {r["corridor"]: r for r in data["radar"]["corridors"]}
    assert len(rows) == 20 and len(data["radar"]["signed_pending"]) == 6
    assert [r["corridor"] for r in rows.values() if r["coverage_tier"] == "SCHEDULE_SCREEN"] == ["UAE-IN"]
    assert all(row["shipment_screen"] for row in rows.values())
    for key, row in rows.items():
        if key != "UAE-IN":
            assert row["confirmed_code"] is None and row["effective_cepa_rate_pct"] is None
            assert row["duty_at_stake_aed"] is None and row["qualifies_now"] is None
            assert row["status"] == "RECLASSIFY_FOR_MARKET" and row["shipment_scope"] is None
    assert all(row["planning"]["corridor"] == key for key, row in rows.items())
    assert rows["UAE-IN"]["status"] == "DOES_NOT_QUALIFY"
    assert rows["UAE-AU"]["status"] == "RECLASSIFY_FOR_MARKET"
    assert rows["UAE-AU"]["candidate_lines"] == ["33049900"]
    assert rows["UAE-AU"]["duty_at_stake_aed"] is None
    assert rows["UAE-IN"]["duty_at_stake_aed"] == 143000


def test_document_reviews():
    x = ShipmentInput(**DEMO_SCENARIOS["skincare_india"]["shipment"])
    good = run_cepa_agent(x)["doc_audit"]
    assert good["overall_status"] == "FIELDS_CONSISTENT"
    assert good["docs_checked"] == 4 and good["checks_total"] == good["checks_passed"] == 15
    x.supporting_docs[1].doc_hs_code = "3304.99.10"
    assert evaluate_shipment(x).status == "HOLD_EVIDENCE"
    x = ShipmentInput(**DEMO_SCENARIOS["carotar_audit"]["shipment"])
    bad = run_cepa_agent(x)["doc_audit"]
    assert bad["overall_status"] == "HOLD_DISCREPANCIES_FOUND"
    assert {v["code"] for v in bad["discrepancies"]} == {"HS_CODE_MISMATCH", "INCOTERM_CONFLICT", "WEIGHT_MISMATCH",
                                                           "CONSIGNEE_SPELLING_MISMATCH", "CAROTAR_ORIGIN_CONFLICT"}
    assert "estimated_bank_fee_usd" not in bad


def test_fx_and_expiry_are_distinct():
    x = ShipmentInput(**DEMO_SCENARIOS["skincare_india"]["shipment"])
    res = run_cepa_agent(x)
    assert res["drift_guard"]["expiring_declarations"]
    sim = apply_swap_plan(x, res["verdict"]["swap_plans"][0]["plan_id"])
    v = evaluate_shipment(sim)
    stress = compute_origin_drift_guard(sim, v, fx_shock_pct=10)
    assert stress["shocked_still_qualifies"] and stress["floating_fx_exposure_aed"] == 310000
    assert stress["break_even_foreign_cost_rise_pct"] is None  # build-up is available
    assert "BOM-04" not in stress["exposed_lines"]
    # Without the direct cost evidence, only build-down can clear the threshold.
    sim.direct_labor_aed = sim.direct_overhead_aed = 0
    v = evaluate_shipment(sim)
    shock = compute_origin_drift_guard(sim, v, fx_shock_pct=35)
    assert 29 < shock["break_even_foreign_cost_rise_pct"] < 31
    assert not shock["shocked_still_qualifies"]
    sim.bom_lines[2].declaration_expiry_date = "2020-01-01"
    assert evaluate_shipment(sim).status == "HOLD_EVIDENCE"


def test_triage_actual_codes_no_guesses_and_vault(client):
    lookup = triage_hs_candidates("Lip make-up, serum or tinted gloss")
    assert lookup["requires_customs_broker_confirmation"]
    assert {"3304.10.00", "3304.99.90"} <= {r["hs8"] for r in lookup["candidates"]}
    assert not triage_hs_candidates("Unrecognised widget")["candidates"]
    assert not triage_hs_candidates("99999999")["candidates"]
    assert triage_hs_candidates("Aluminium window frame")["candidates"][0]["hs8"] == "7610.10.00"
    v = client.post("/api/audit-vault", json={"shipment": fixture("C03").model_dump(),
                                             "supplier_declaration_ref": "Reference only"}).json()
    assert len(v["vault_sha256"]) == 64 and not v["signed_openorigin_receipt"]
    assert v["supplier_declaration_reference_only"] == "Reference only"
    assert "statutory_retention_until" not in v
