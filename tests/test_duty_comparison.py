"""A reduction, the two printed duties and who pays are separate decisions."""
from decimal import Decimal

import pytest

from cepa import channel_policy, desk, economics, market_shipment, outcomes, review_evidence
from cepa.models import ShipmentInput
from cepa.treaties import SCREENED


@pytest.mark.parametrize("hs,amount", [("85176210", 6720), ("85176249", 6720), ("85176269", 2240)])
@pytest.mark.parametrize("on", ["2026-12-29", "2026-12-30", "2027-01-11"])
def test_id_reduced_ordinary_not_the_higher_published_preference(hs, amount, on):
    inspection = market_shipment.preview("UAE-ID", hs=hs, on=on)
    s = inspection["input"]
    v = inspection["result"]
    e = v["economics"]
    assert v["status"] == "QUALIFIES"
    if on == "2027-01-11" and hs == "85176269":
        assert v["tariff_treatment"] == "UNCHANGED"
        assert e["preference_aed"] == e["comparison_aed"] == e["buyer_gross_aed"] == 0
        assert economics.lower_duty_message(e) is None and not e.get("lower_duty_rule")
        assert "No duty reduction" in channel_policy.duty_message(e, "0")[0]
        return
    assert v["tariff_treatment"] == "ORDINARY_LOWER"
    if on.startswith("2027"):
        amount = 5600
    assert Decimal(str(e["preference_pct"])) * 1120 == amount
    assert e["comparison_aed"] == e["lower_duty_aed"] == 0
    assert e["published_spread_aed"] == -amount and e["preference_aed"] == amount
    assert e["buyer_gross_aed"] == v["duty_at_stake_per_shipment_aed"] == 0
    assert not v["swap_plans"] and "PMK 87/2023" in e["lower_duty_rule"]
    assert "Skin care" not in s["product_name"] and "Glycerol" not in inspection["summary"]["en"]
    for lang in ("en", "ar"):
        summary = inspection["summary"][lang]
        reply = desk.answer("How much import duty is at stake?", shipment=ShipmentInput.model_validate(s), language=lang)
        for message in (summary, reply["answer"]):
            assert f"{amount:,.2f}" in message
            assert e["lower_duty_rule"] in message and " = AED 0" not in message
        assert reply["sources"][0]["url"] == v["evidence"]["national"]["source_url"]
    assert "lower" in channel_policy.duty_message(e, "0")[0]
    shipment = ShipmentInput.model_validate(s)
    audit = desk.review_documents(shipment, market_shipment.evaluate_shipment(shipment).contradictions)
    view = review_evidence._assessment(s, v, audit)["economics"]
    assert view["published_spread_aed"] == -amount
    assert view["conditional_duty_difference_aed"] == view["conditional_buyer_saving_aed"] == 0
    frozen = outcomes.original({"initial_verdict": v, "original_shipment": s})
    assert frozen["preferential_aed"] == frozen["standard_aed"] == frozen["gross_aed"] == 0
    assert frozen["published_aed"] == amount


def test_foreign_provision_cannot_be_borrowed_for_a_different_market():
    inspection = market_shipment.preview("UAE-MY", hs="7115901000", on="2027-01-11")
    e = inspection["result"]["economics"]
    assert e["comparison_basis"] == "forecast" and e["lower_duty_aed"] == 0
    assert e["published_spread_aed"] == -5600
    assert "PMK" not in inspection["summary"]["en"] and not e.get("lower_duty_rule")


@pytest.mark.parametrize("term, who, ar", [
    ("DDP", "exporter", "المصدّر"), ("FOB", "Buyer", "المشتري"),
    ("UNCONFIRMED", "Confirm who pays", "أكّد من يدفع")
])
def test_the_same_rounded_duty_equation_has_different_responsibility(term, who, ar):
    s = market_shipment.example("UAE-MY").model_copy(update={"incoterm": term, "customs_value_aed": 110222.37})
    e = market_shipment.evaluate_shipment(s).economics
    for lang, phrase in (("en", who), ("ar", ar)):
        reply = desk.answer("How much import duty is at stake?", shipment=s, language=lang)
        assert reply["sources"] and phrase in reply["answer"]
        expected = [desk._amt(e[key]) for key in ("comparison_aed", "preference_aed", "buyer_gross_aed")]
        assert f"{expected[0]} − {expected[1]} = {expected[2]}" in reply["answer"]
        assert "importer relief" not in reply["answer"]


@pytest.mark.parametrize("corridor", sorted(SCREENED))
def test_comparison_pointers_are_part_of_the_case_evidence(corridor):
    info = market_shipment.evaluate_shipment(market_shipment.example(corridor)).evidence
    for rules in (0, 2):
        selected = economics.comparison_sources(info, rules=rules)
        ids = [row["url"] for row in selected]
        assert len(ids) == len(set(ids)) and ids and all(row in info["sources"] for row in selected)
        key = info["national"].get("source_url")
        if key and key in {row["url"] for row in info["sources"]}:
            assert key in ids
