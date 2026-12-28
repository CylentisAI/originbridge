"""Boundary tests for production, documents and evidence. Not legal opinions."""
import pytest
from pydantic import ValidationError
from conftest import fixture
from cepa.engine import evaluate_shipment
from cepa.lifecycle import audit_export_doc_pack
from cepa.models import BomLine, ShipmentInput, SupportingDoc
from cepa.treaties import INSUFFICIENT_OPERATIONS, lookup_psr


def small(hs="33049990", corridor="UAE-IN", **updates):
    data = dict(exporter_name="Example", destination_corridor=corridor, product_name="Test", product_hs_code=hs,
                fob_value_aed=500000, customs_value_aed=510000, confirmed_final_manufacture_uae=True,
                assessment_date="2026-12-28", manufacturing_operation="substantial_manufacturing",
                bom_lines=[dict(line_id="B1", description="Part", hs_code="290532", origin_country="FR", cost_aed=100000)])
    return ShipmentInput(**{**data, **updates})


@pytest.mark.parametrize("control,certificate,expected", [
    (False, False, "BLOCKED_DIRECT_CONSIGNMENT"), (False, True, "BLOCKED_DIRECT_CONSIGNMENT"),
    (True, False, "BLOCKED_DIRECT_CONSIGNMENT"), (True, True, "QUALIFIES"),
])
def test_direct_consignment(control, certificate, expected):
    v = evaluate_shipment(small(third_country_transit=True, transit_country="SG", transit_under_customs_control=control,
                                transit_non_manipulation_cert=certificate))
    assert v.status == expected
    assert (v.duty_at_stake_per_shipment_aed is None) == (not (control and certificate))


def test_packaging_and_neutral_inputs():
    x = small(bom_lines=[
        dict(line_id="B1", description="Bottle", hs_code="330499", packaging_role="retail", origin_country="CN", cost_aed=150000),
        dict(line_id="B2", description="Pallet", hs_code="330499", packaging_role="transport", origin_country="CN", cost_aed=180000)])
    v = evaluate_shipment(x)
    assert v.status == "QUALIFIES" and v.ctc_passed
    assert v.non_originating_materials_aed == 150000 and v.indirect_neutral_excluded_aed == 180000
    assert v.best_rvc_pct == 70


def test_au_indirect_material_and_build_up_inputs():
    x = small("84818090", "UAE-AU", direct_labor_aed=95000, direct_overhead_aed=75000, bom_lines=[
        dict(line_id="B1", description="Body", hs_code="848190", origin_country="DE", cost_aed=230000),
        dict(line_id="B2", description="Tool", hs_code="820790", is_indirect_material=True, origin_country="CN", cost_aed=60000)])
    assert not any("Build-Up" in check.method for check in evaluate_shipment(x).rvc_checks)
    au = evaluate_shipment(x.model_copy(update={"au_profit_aed": 0, "au_other_export_costs_aed": 0}))
    india = evaluate_shipment(x.model_copy(update={"destination_corridor": "UAE-IN"}))
    assert next(r for r in au.rvc_checks if r.method == "FOB Build-Up").computed_pct == 46
    assert next(r for r in india.rvc_checks if r.method == "FOB Build-Up").computed_pct == 34


@pytest.mark.parametrize("weight,allowed", [(5, True), (6.999, True), (7, False), (7.001, False), (None, False)])
def test_textile_de_minimis_strict_less_than_seven_by_material_weight(weight, allowed):
    v = evaluate_shipment(small("52081110", material_weight_kg=100, declared_net_weight_kg=600, bom_lines=[
        dict(line_id="B1", description="Fabric", hs_code="520811", origin_country="CN", cost_aed=120000, weight_kg=weight)]))
    assert v.ctc_passed is allowed and v.de_minimis_applied is allowed
    if allowed:
        assert v.de_minimis_limit_pct == 7 and v.de_minimis_pct_used == weight


@pytest.mark.parametrize("value,qualifies", [(50000, True), (50000.01, False)])
def test_tariff_shift_ten_percent_boundary(value, qualifies):
    v = evaluate_shipment(small(bom_lines=[
        dict(line_id="B1", description="Input", hs_code="330499", origin_country="DE", cost_aed=value)]))
    assert v.ctc_passed == qualifies
    assert (v.status == "QUALIFIES") == qualifies


def test_rollup_penalizes_only_failing_ctc_inputs_and_needs_further_evidence():
    x = small("85044090", bom_lines=[
        dict(line_id="A", description="Board", hs_code="853400", origin_country="AE", origin_verified=True, cost_aed=100000,
             sub_bom=[dict(sub_line_id="A1", description="PCB", origin_country="DE", cost_aed=5000, hs_code="853400"),
                      dict(sub_line_id="A2", description="Copper", origin_country="CN", cost_aed=45000, hs_code="740811")])])
    v = evaluate_shipment(x)
    assert v.rollup_evaluations[0].rolled_up_originating
    assert v.status == "HOLD_EVIDENCE" and v.duty_at_stake_per_shipment_aed is None


@pytest.mark.parametrize("operation", sorted(INSUFFICIENT_OPERATIONS))
def test_insufficient_operations(operation):
    v = evaluate_shipment(small(manufacturing_operation=operation))
    assert v.status == "BLOCKED_INSUFFICIENT_OPERATION" and not v.swap_plans


@pytest.mark.parametrize("code", ["71131910", "71131920", "71131930", "71081200", "74081190"])
def test_quota_or_description_conditions_are_not_automatically_approved(code):
    result = evaluate_shipment(small(code, has_trq_authorization=True))
    assert result.status == "HOLD_TRQ_AUTH_REQUIRED" and result.cepa_preferential_rate_pct is None
    assert not lookup_psr("UAE-IN", code)[1].supported


def test_third_party_and_retrospective_endorsement_review():
    x = small(supporting_docs=[
        SupportingDoc(doc_id="I", doc_type="commercial_invoice", text="SG", doc_issuer_country="SG"),
        SupportingDoc(doc_id="B", doc_type="bill_of_lading", text="BL", shipped_on_board_date="2026-10-10"),
        SupportingDoc(doc_id="C", doc_type="certificate_of_origin", text="Certificate", doc_issue_date="2026-10-21")])
    result = evaluate_shipment(x)
    assert result.status == "HOLD_EVIDENCE"
    audit = audit_export_doc_pack(x, result)
    assert {d["code"] for d in audit["discrepancies"]} == {"THIRD_PARTY_INVOICE", "RETROACTIVE_COO"}
    x.third_party_invoicing_declared = True
    x.supporting_docs[2].retroactive_endorsement = True
    audit = audit_export_doc_pack(x, evaluate_shipment(x))
    assert audit["overall_status"] == "INCOMPLETE" and not audit["discrepancies"]


def test_document_conflict_even_at_high_value():
    x = small(bom_lines=[BomLine(line_id="B2", description="Flask", hs_code="392330", origin_country="AE",
                                  origin_verified=True, cost_aed=50000)],
              supporting_docs=[SupportingDoc(doc_id="P", doc_type="packing_list", text="B2 Made in Thailand")])
    v = evaluate_shipment(x)
    assert v.best_rvc_pct == 90 and v.status == "BLOCKED_ORIGIN_CONTRADICTION"
    assert v.contradictions[0].conflicting_origin == "TH" and not v.swap_plans


def test_values_must_be_finite_and_consistent():
    with pytest.raises(ValidationError):
        small(ex_works_value_aed=600000)
    with pytest.raises(ValidationError):
        small(fob_value_aed=float("nan"))
    with pytest.raises(ValidationError):
        small(bom_lines=fixture("C01").bom_lines * 2)
