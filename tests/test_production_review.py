"""Shared process controls affect authority, workflow and sourcing, never the raw tariff tables."""
from copy import deepcopy
from datetime import date
import json

import pytest

from cepa import collection, market_shipment, national, production_review
from cepa.channel_input import Incoming
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput

ON = "2027-01-11"
MARKETS = [("UA", "3304990000", None), ("UA", "2801100000", 2240),
           ("MU", "28011000", None), ("MU", "34060000", 16800), ("CD", "28011000", None),
           ("GE", "33049900000", 0), ("CL", "28011000", 6720)]


def factory(iso, code, on=ON, cost=42000, material="271019"):
    raw = market_shipment.example("UAE-" + iso).model_dump()
    raw.update(product_hs_code=code, product_name="Classified item", expected_import_date=on,
               assessment_date="2026-12-29", expected_shipment_date="2026-12-30")
    raw["bom_lines"][0].update(hs_code=material, description="Fictional input", cost_aed=cost)
    return ShipmentInput.model_validate(raw)


def reviewed(s, choice="OTHER"):
    assessment = evaluate_shipment(s)
    scope = assessment.evidence["national"]["process_check"]["scope_sha256"]
    record = production_review.answer("PROCESS " + choice + " 7 Private factory file 16", scope)
    return s.model_copy(update={"process_record":record})


@pytest.mark.parametrize("iso,code,difference", MARKETS)
def test_private_review_cannot_change_a_public_tariff_or_authorise_a_rule_alternative(iso, code, difference):
    s = factory(iso, code)
    before = deepcopy(national.reading(s.destination_corridor, code, date.fromisoformat(ON)))
    for candidate, status in [(s, "required"), (reviewed(s, "ONLY"), "separation_without_exception")]:
        v = evaluate_shipment(candidate)
        assert v.status == "HOLD_EVIDENCE"
        assert v.evidence["national"]["process_check"]["finding"] == status
        assert not v.economics["available"] and v.duty_at_stake_per_shipment_aed is None and not v.swap_plans
        assert "Rule 7" in v.plain_english_summary
    for choice in ("OTHER", "REACTION"):
        after = evaluate_shipment(reviewed(s, choice))
        assert after.status == "QUALIFIES"
        e = after.evidence
        assert e["material_test"]["process_check"]["page"] == 7
        assert e["material_test"]["process_check"]["reported"]
        assert e["material_test"]["process_check"]["record_sha256"]
        assert "scope_sha256" not in e["material_test"]["process_check"]
        assert "Private factory" not in json.dumps(e)
        assert not e["national"]["process_check"]["required"]
        assert after.duty_at_stake_per_shipment_aed == difference
        assert after.economics["available"] == (difference is not None)
    assert before == national.reading(s.destination_corridor, code, date.fromisoformat(ON))


@pytest.mark.parametrize("iso,code", [("MU", "28011000"), ("CL", "28011000"), ("UA", "2801100000"),
                                      ("CD", "28011000")])
def test_special_20_percent_limit_includes_same_heading_domestic_inputs(iso, code):
    # 20% of EXW 88000. An otherwise passing bill cannot escape the separate cap.
    for cost in (17600, 17600.01):
        s = factory(iso, code, cost=cost, material="280110")
        item = s.bom_lines[0].model_copy(update={"origin_country":"AE", "origin_verified":True})
        s = reviewed(s.model_copy(update={"bom_lines":[item]}))
        result = evaluate_shipment(s)
        assert result.status == ("QUALIFIES" if cost == 17600 else "HOLD_EVIDENCE")
        if cost > 17600:
            assert "Same-heading inputs exceed" in result.plain_english_summary
            assert not result.economics["available"]


@pytest.mark.parametrize("field,value", [("shipment_id","New shipment"), ("exporter_zone","Another factory"),
                                          ("product_name","New formula"), ("product_hs_code","3304990000"),
                                          ("manufacturing_operation","chemical_formulation_blending")])
def test_scope_change_retires_old_evidence_even_if_heading_shared(field, value):
    s = reviewed(factory("UA", "2801100000"))
    old = s.process_record
    assert evaluate_shipment(s.model_copy(update={"fob_value_aed": 100100})).status == "QUALIFIES"
    candidate = s.model_copy(update={field:value})
    v = evaluate_shipment(candidate)
    check = v.evidence["national"]["process_check"]
    assert check["finding"] == "stale" and "page" not in check
    assert old.scope_sha256 != check["scope_sha256"] and v.status == "HOLD_EVIDENCE"


@pytest.mark.parametrize("answer", ["PROCESS OTHER 7 FILE-09", "إنتاج آخر ٧ ملف تسعة", "إنتاج تفاعل ٧ ملف تسعة"])
def test_direct_workshop_evidence_in_both_languages_rejects_forwarded_audio_or_ambiguous(monkeypatch, answer):
    monkeypatch.setattr(collection, "as_of_today", lambda:date(2026, 12, 30))
    bill = factory("MU", "28011000")
    draft = {"days":10}
    first, questions = collection.collect(draft, bill)
    assert first is None and draft["pending"]["kind"] == "production_record"
    assert "PROCESS" in questions[0] and "إنتاج" in questions[1]
    for event in (Incoming("f", text=answer, forwarded=True), Incoming("v", text=answer, voice=True),
                  Incoming("q", text="PROCESS OTHER"), Incoming("p", text="PROCESS OTHER 0 not sure"),
                  Incoming("n", text="I don't know")):
        assert collection.collect(draft, bill, event)[0] is None
    returned, question = collection.collect(draft, bill, Incoming("d", text=answer))
    assert question is None and returned.process_record.page == 7
    assert evaluate_shipment(returned).status == "QUALIFIES"


def test_unavailable_mixed_scope_and_lost_sources_stay_on_hold():
    s = reviewed(factory("MU", "28011000"))
    v = evaluate_shipment(s)
    assert national.reading("UAE-MU", "28011000", date.fromisoformat(ON))["shipment_scope"] == "held"
    assert v.evidence["national"]["shipment_scope"] == "origin_only"
    changed = s.model_copy(update={"product_hs_code":"33049990"})
    assert evaluate_shipment(changed).status.startswith("HOLD_")
    check = production_review.check(s, v.evidence["national"], {"sources":[]})
    assert check["finding"] == "source_review" and check["required"]
