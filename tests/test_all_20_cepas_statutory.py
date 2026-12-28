"""A destination name cannot activate a trade agreement or supply a product rule."""
import pytest
from conftest import fixture
from cepa.agent import run_cepa_agent
from cepa.treaties import RESEARCH_ONLY, TREATIES, lookup_psr


def test_destinations_and_screened_schedules_are_distinct():
    assert set(TREATIES) == {"UAE-IN", "UAE-AU"}
    assert len(RESEARCH_ONLY) == 24 and not set(RESEARCH_ONLY) & set(TREATIES)


@pytest.mark.parametrize("corridor", sorted(RESEARCH_ONLY))
def test_no_residual_qualification_or_pricing_even_for_plausible_product(corridor):
    x = fixture("C03").model_copy(update={"destination_corridor": corridor})
    out = run_cepa_agent(x)
    v = out["verdict"]
    assert v["status"] == "HOLD_SCOPE"
    assert v["coverage_tier"] == "RESEARCH_ONLY"
    assert v["rule_logic"] == "AND" and not v["ctc_passed"] and not v["rvc_checks"]
    assert v["duty_at_stake_per_shipment_aed"] is None and v["effective_cepa_rate_pct"] is None
    assert not v["swap_plans"] and not out["receipt_bundle"] and not out["rfq_drafts"]
    assert out["radar"]["classifications_evaluated"] == 0
    assert not any(row["qualifies_now"] for row in out["radar"]["corridors"])


def test_unknown_corridor():
    with pytest.raises(ValueError):
        lookup_psr("UAE-ZZ", "33049990")
