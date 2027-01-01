"""A destination name cannot activate a trade agreement or supply a product rule."""
import pytest
from conftest import fixture
from cepa.agent import run_cepa_agent
from cepa.market_shipment import example
from cepa.treaties import FOUNDING_SCREENS, PARTNER_SCREENS, RESEARCH_ONLY, SCREENED, SIGNED_PENDING_CEPAS, TREATIES, lookup_psr


def test_destinations_and_screened_schedules_are_distinct():
    assert len(TREATIES) == 20 and len(SIGNED_PENDING_CEPAS) == 6
    assert set(FOUNDING_SCREENS) == {"UAE-IN", "UAE-AU"}
    assert len(PARTNER_SCREENS) == 18 and set(SCREENED) == set(TREATIES)
    assert not set(FOUNDING_SCREENS) & set(PARTNER_SCREENS)
    assert len(RESEARCH_ONLY) == 6 and not set(RESEARCH_ONLY) & set(SCREENED)
    assert set(RESEARCH_ONLY) == set(SIGNED_PENDING_CEPAS)
    assert len(set(PARTNER_SCREENS) | set(RESEARCH_ONLY)) == 24


@pytest.mark.parametrize("corridor", sorted(RESEARCH_ONLY))
def test_no_residual_qualification_or_pricing_even_for_plausible_product(corridor):
    x = fixture("C03").model_copy(update={"destination_corridor": corridor})
    out = run_cepa_agent(x)
    v = out["verdict"]
    pending = corridor in SIGNED_PENDING_CEPAS
    assert v["status"] == ("HOLD_TREATY_NOT_IN_FORCE" if pending else "HOLD_SCOPE")
    assert v["coverage_tier"] == ("PENDING_REVIEW" if pending else "PLANNING_MODEL")
    assert out["planning_verdict"]["corridor"] == corridor
    assert out["planning_verdict"]["scenario_kind"] == "planning"
    if pending:
        assert out["planning_verdict"]["status"] == "HOLD_TREATY_NOT_IN_FORCE"
    else:
        assert len(out["radar"]["corridors"]) == 20
    assert v["rule_logic"] == "AND" and not v["ctc_passed"] and not v["rvc_checks"]
    assert v["duty_at_stake_per_shipment_aed"] is None and v["effective_cepa_rate_pct"] is None
    assert not v["swap_plans"] and not out["receipt_bundle"] and not out["rfq_drafts"]
    assert out["radar"]["classifications_evaluated"] == 0
    assert not any(row["qualifies_now"] for row in out["radar"]["corridors"])


def test_unknown_corridor():
    with pytest.raises(ValueError):
        lookup_psr("UAE-ZZ", "33049990")


@pytest.mark.parametrize("corridor", sorted(SCREENED))
def test_no_residual_qualification_or_pricing_with_only_a_family(corridor):
    """The safety contract applies even to a family with only one candidate."""
    x = fixture("C03").model_copy(update={"destination_corridor": corridor, "product_hs_code":"330499"})
    out = run_cepa_agent(x)
    v = out["verdict"]
    assert v["status"] in {"HOLD_SCOPE", "HOLD_CLASSIFICATION"}
    assert not v["evidence"]["national"]["exact"]
    assert not v["evidence"]["national"]["calculation_supported"]
    # IN and AU can identify the six-digit origin rule even though
    # pricing and the shipment verdict require a national item.
    assert v["evidence"]["psr_supported"] is (corridor in FOUNDING_SCREENS)
    assert not v["swap_plans"] and not out["receipt_bundle"] and not out["rfq_drafts"]
    assert v["duty_at_stake_per_shipment_aed"] is None and v["effective_cepa_rate_pct"] is None
    assert out["planning_verdict"]["corridor"] == corridor
    assert out["planning_verdict"]["scenario_kind"] == "planning"
    assert len(out["radar"]["corridors"]) == 20
    assert out["radar"]["classifications_evaluated"] == 0
    assert not any(row["qualifies_now"] for row in out["radar"]["corridors"])


@pytest.mark.parametrize("corridor", sorted(SCREENED))
def test_one_exact_decision_not_twenty_shipment_claims(corridor):
    ship = example(corridor)
    out = run_cepa_agent(ship)
    verdict = out["verdict"]
    assert verdict["status"] == "QUALIFIES"
    assert verdict["scenario_kind"] == "sample"
    assert verdict["evidence"]["national"]["exact"]
    assert verdict["evidence"]["national"]["shipment_screen"]
    assert out["radar"]["classifications_evaluated"] == 1
    assert len(out["radar"]["corridors"]) == 20
    assert sum(bool(row["qualifies_now"]) for row in out["radar"]["corridors"]) == 1
    assert out["planning_verdict"]["scenario_kind"] == "planning"
    assert not out["rfq_drafts"] and not out["receipt_bundle"]
    assert out["planning_verdict"]["corridor"] == verdict["corridor"] == corridor
    assert not any(row["qualifies_now"] is False for row in out["radar"]["corridors"])
    assert not verdict["customs_filing_codes"]


@pytest.mark.parametrize("corridor", sorted(SCREENED))
def test_exw_must_include_the_materials_even_for_a_clean_shift(corridor):
    ship = example(corridor)
    out = run_cepa_agent(ship.model_copy(update={"ex_works_value_aed": 41999.99}))
    v = out["verdict"]
    assert v["status"] == "HOLD_EVIDENCE"
    assert v["duty_at_stake_per_shipment_aed"] is None
    assert "42,000.00" in v["plain_english_summary"] and "Ex-Works" in v["plain_english_summary"]
    assert not v["swap_plans"] and not out["rfq_drafts"]


@pytest.mark.parametrize("corridor", sorted(PARTNER_SCREENS))
def test_ownership_of_inputs_never_suffices_for_exclusive_production(corridor):
    from cepa.engine import evaluate_shipment
    from cepa.partner_screen import policies

    ship = example(corridor)
    component = ship.bom_lines[0].model_copy(update={"origin_country":"AE", "origin_verified":True})
    def read(row):
        return evaluate_shipment(ship.model_copy(update={"bom_lines": [row]}))

    v = read(component)
    assert v.status == "QUALIFIES"
    marked = v.evidence["material_test"]["exclusive_met"]
    assert marked == bool(policies()[corridor[4:]].get("exclusive"))
    for changes in [{"origin_verified":False}, {"origin_country":"CA"}, {"declaration_expiry_date":"2023-06-01"}]:
        result = read(component.model_copy(update=changes))
        assert not result.evidence["material_test"]["exclusive_met"]
        if changes.get("origin_country") != "CA":
            assert result.status in {"HOLD_EVIDENCE","HOLD_MISSING_ORIGIN_FACTS"}
