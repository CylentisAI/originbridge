"""Deterministic unit tests for 8-digit tariff staging, Exclusion Lists, TRQ, Roll-Up, CAROTAR & Knapsack."""
from __future__ import annotations

from cepa.agent import run_cepa_agent
from cepa.engine import evaluate_shipment
from tools.hard_benchmark_vs_63 import build_hard_suite


def _case(cid: str):
    return next(c["shipment"] for c in build_hard_suite() if c["case_id"] == cid)


def test_h01_knapsack_beats_greedy_and_excludes_neutral():
    v = evaluate_shipment(_case("H01_36LINE_FX_KNAPSACK"))
    assert v.status == "DOES_NOT_QUALIFY"
    assert v.indirect_neutral_excluded_aed == 60000.0
    assert len(v.swap_plans) >= 1
    top = v.swap_plans[0]
    chosen = sorted(s.line_id for s in top.swaps)
    # Optimal 2-line Knapsack (SW-02 + SW-03 = AED 3,100 switch cost) beats greedy SW-01 (AED 16,800) by AED 13,700!
    assert chosen == ["SW-02", "SW-03"]
    assert top.estimated_switch_cost_aed < 3500.0
    assert top.net_savings_per_shipment_aed > 215000.0


def test_h02_staged_2027_and_dual_rollup():
    v = evaluate_shipment(_case("H02_STAGED_2027_AND_ROLLUP"))
    assert v.status == "QUALIFIES"
    assert v.tariff_treatment == "STAGED_2027"
    assert v.effective_mfn_rate_pct == 22.0
    assert v.effective_cepa_rate_pct == 11.0  # Year-5 10% BCD + 10% SWS
    assert v.duty_at_stake_per_shipment_aed == 110000.0  # NOT 220,000!
    assert len(v.rollup_evaluations) == 2
    by_id = {r.line_id: r for r in v.rollup_evaluations}
    assert by_id["SUB-PCB"].rolled_up_originating is True
    assert by_id["SUB-COIL"].rolled_up_originating is False


def test_h03_and_h10_india_exclusion_list_blocks_zero_duty():
    v3 = evaluate_shipment(_case("H03_INDIA_EXCLUSION_CHOCOLATE"))
    assert v3.status == "EXCLUDED_FROM_CEPA"
    assert v3.duty_at_stake_per_shipment_aed == 0.0

    v10 = evaluate_shipment(_case("H10_INDIA_EXCLUSION_COSMETICS"))
    assert v10.status == "EXCLUDED_FROM_CEPA"
    assert v10.duty_at_stake_per_shipment_aed == 0.0


def test_h04_india_trq_gate():
    ship = _case("H04_INDIA_TRQ_AUTH_GATE")
    v_no = evaluate_shipment(ship)
    assert v_no.status == "HOLD_TRQ_AUTH_REQUIRED"
    assert v_no.duty_at_stake_per_shipment_aed == 0.0

    v_yes = evaluate_shipment(ship.model_copy(update={"has_trq_authorization": True}))
    assert v_yes.status == "QUALIFIES"
    assert v_yes.duty_at_stake_per_shipment_aed == 61875.0


def test_h05_carotar_cross_document_contradiction():
    res = run_cepa_agent(_case("H05_CAROTAR_CROSSDOC_TRAP"))
    v = res["verdict"]
    assert v["status"] == "BLOCKED_ORIGIN_CONTRADICTION"
    assert len(v["contradictions"]) == 1
    assert v["contradictions"][0]["line_id"] == "BOM-11"
    assert v["contradictions"][0]["conflicting_origin"] == "CN"
    assert len(v["swap_plans"]) >= 1
    assert len(res["rfq_drafts"]) >= 1


def test_h06_australia_schedule16_staged_2027():
    v = evaluate_shipment(_case("H06_AU_SCHED16_STAGED_2027"))
    assert v.status == "QUALIFIES"
    assert v.tariff_treatment == "STAGED_2027"
    assert v.effective_cepa_rate_pct == 1.67
    assert v.duty_at_stake_per_shipment_aed == 19980.0
    assert v.indirect_neutral_excluded_aed == 90000.0


def test_h07_neutral_elements_rescue():
    v = evaluate_shipment(_case("H07_NEUTRAL_ELEMENTS_RESCUE"))
    assert v.status == "QUALIFIES"
    assert v.indirect_neutral_excluded_aed == 85000.0
    assert v.best_rvc_pct == 43.3
    assert v.duty_at_stake_per_shipment_aed == 82500.0


def test_h08_dual_ctc_and_rvc_knapsack():
    v = evaluate_shipment(_case("H08_40LINE_DUAL_CTC_KNAPSACK"))
    assert v.status == "DOES_NOT_QUALIFY"
    assert v.ctc_passed is False
    assert "SW-CTC" in v.ctc_failed_lines
    chosen = sorted(s.line_id for s in v.swap_plans[0].swaps)
    assert chosen == ["SW-A", "SW-B", "SW-CTC"]


def test_h09_rollup_cliff_forces_swap():
    v = evaluate_shipment(_case("H09_ROLLUP_CLIFF_38PCT"))
    assert v.status == "DOES_NOT_QUALIFY"
    assert v.rollup_evaluations[0].rolled_up_originating is False
    assert v.swap_plans[0].swaps[0].line_id == "SUB-FRAME"
