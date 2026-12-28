"""Retain the original large bills of materials without using the engine as its own answer key."""
import pytest
from conftest import fixture
from cepa.engine import evaluate_shipment
from cepa.agent import run_cepa_agent, apply_swap_plan


# The original optimiser fixtures left permission implicit. Keep their raw
# inputs untouched. Test them locked first, then allow ALL originally
# competing lines so every price and expected optimum stays unchanged.
CANDIDATES = {
    "H01": {f"SW-{i:02d}" for i in range(1, 11)},
    "H08": {"SW-CTC", "SW-A", "SW-B", "SW-C", "SW-D"},
    "C10": {"B2", "B3"},
}


@pytest.mark.parametrize("case_id", CANDIDATES)
def test_unknown_authority_prevents_switches_on_legacy_bills(case_id):
    original = fixture(case_id)
    assert not any(line.swappable for line in original.bom_lines)
    v = evaluate_shipment(original)
    assert v.status == "DOES_NOT_QUALIFY" and not v.swap_plans
    assert "No replacement is authorised" in v.plain_english_summary


def with_permission(case_id):
    ship = fixture(case_id)
    selected = CANDIDATES[case_id]
    assert selected == {line.line_id for line in ship.bom_lines if "swappable" not in line.model_fields_set}
    return ship.model_copy(update={"bom_lines": [
        row.model_copy(update={"swappable": True}) if row.line_id in selected else row
        for row in ship.bom_lines
    ]})


def test_h01_36_line_knapsack_beats_greedy():
    ship = with_permission("H01")
    assert len(ship.bom_lines) == 36
    v = evaluate_shipment(ship)
    assert v.status == "DOES_NOT_QUALIFY" and v.indirect_neutral_excluded_aed == 60000
    plan = v.swap_plans[0]
    assert sorted(a.line_id for a in plan.swaps) == ["SW-02", "SW-03"]
    assert plan.estimated_switch_cost_aed == 3100
    assert plan.net_savings_per_shipment_aed == 216900
    assert evaluate_shipment(apply_swap_plan(ship, plan.plan_id)).status == "QUALIFIES"


def test_h02_contingent_rollup_does_not_assert_an_unverified_assembly():
    v = evaluate_shipment(fixture("H02"))
    assert v.status == "HOLD_EVIDENCE" and v.duty_at_stake_per_shipment_aed is None
    assert v.tariff_treatment == "REDUCED"
    assert v.evidence["schedule"]["preference_pct"] == 10
    assert {row.line_id: row.rolled_up_originating for row in v.rollup_evaluations} == {"SUB-PCB": True, "SUB-COIL": False}


@pytest.mark.parametrize("cid,source_row,amount", [("H03", 1354, 165000), ("H10", 3939, 110000)])
def test_india_actual_non_excluded_rows(cid, source_row, amount):
    v = evaluate_shipment(fixture(cid))
    assert v.status == "QUALIFIES"
    assert v.evidence["schedule"]["serial"] == source_row
    assert v.evidence["notification"]["matches_stage"] is True
    assert v.duty_at_stake_per_shipment_aed == amount


@pytest.mark.parametrize("checkbox", [True, False])
def test_h04_quota_is_never_resolved_by_a_boolean(checkbox):
    v = evaluate_shipment(fixture("H04").model_copy(update={"has_trq_authorization": checkbox}))
    assert v.status == "HOLD_TRQ_AUTH_REQUIRED" and v.duty_at_stake_per_shipment_aed is None
    assert not v.swap_plans


def test_h05_evidence_dispute_blocks_a_replacement():
    out = run_cepa_agent(fixture("H05"))
    v = out["verdict"]
    assert v["status"] == "BLOCKED_ORIGIN_CONTRADICTION"
    assert len(v["contradictions"]) == 1 and v["contradictions"][0]["line_id"] == "BOM-11"
    assert v["contradictions"][0]["conflicting_origin"] == "CN"
    assert not v["swap_plans"] and not out["rfq_drafts"]


def test_h06_au_row_8849_immediate():
    v = evaluate_shipment(fixture("H06"))
    assert v.status == "QUALIFIES" and v.tariff_treatment == "IMMEDIATE"
    assert v.effective_cepa_rate_pct == 0 and v.duty_at_stake_per_shipment_aed == 30000
    assert v.indirect_neutral_excluded_aed == 90000


def test_h07_neutral_elements():
    v = evaluate_shipment(fixture("H07"))
    assert v.status == "QUALIFIES" and v.indirect_neutral_excluded_aed == 85000
    assert v.best_rvc_pct == 43.3 and v.duty_at_stake_per_shipment_aed == 82500


def test_h08_dual_ctc_and_value_40_lines():
    ship = with_permission("H08")
    assert len(ship.bom_lines) == 40
    v = evaluate_shipment(ship)
    assert v.status == "DOES_NOT_QUALIFY" and not v.ctc_passed and "SW-CTC" in v.ctc_failed_lines
    assert v.effective_mfn_rate_pct == 11
    assert sorted(s.line_id for s in v.swap_plans[0].swaps) == ["SW-A", "SW-B", "SW-CTC"]
    assert v.swap_plans[0].estimated_switch_cost_aed == 13550


def test_h09_failed_assembly_cannot_clear_evidence_gate():
    v = evaluate_shipment(fixture("H09"))
    assert v.status == "HOLD_EVIDENCE" and v.rollup_evaluations[0].rolled_up_originating is False
    assert not v.swap_plans


@pytest.mark.parametrize("cid,status", [
    ("C01", "DOES_NOT_QUALIFY"), ("C02", "QUALIFIES"), ("C03", "QUALIFIES"),
    ("C04", "DOES_NOT_QUALIFY"), ("C05", "BLOCKED_INSUFFICIENT_OPERATION"),
    ("C06", "HOLD_MISSING_ORIGIN_FACTS"), ("C07", "QUALIFIES"), ("C08", "QUALIFIES"),
    ("C09", "QUALIFIES"), ("C10", "DOES_NOT_QUALIFY"), ("C11", "DOES_NOT_QUALIFY"),
    ("C12", "HOLD_MISSING_ORIGIN_FACTS"),
])
def test_original_scenarios_with_explicit_tariff_lines(cid, status):
    v = evaluate_shipment(fixture(cid))
    assert v.status == status
    if cid == "C08":
        assert v.de_minimis_applied and v.de_minimis_limit_pct == 15
    if cid == "C10":
        v = evaluate_shipment(with_permission(cid))
        assert {b.line_id for b in v.swap_plans[0].swaps} == {"B2", "B3"}
