"""Read-only social welfare surcharge evidence at tariff and case boundaries."""
from collections import Counter
from copy import deepcopy
from datetime import date

import pytest

from cepa import economics, india_levy, import_duty, market_chat, national, schedules
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from test_independent_in_ordinary import scenario
from test_product_operations import act, room, state, talk

DAY="2026-12-29"


def read(code,day=DAY):
    return national.reading("UAE-IN",code,date.fromisoformat(day),value=650000)


def test_every_comparison_holds_nonzero_surcharge_on_waivers_and_conditions():
    seen=Counter()
    book=import_duty.pack("IN")["social_welfare"]
    for code in schedules.TABLES["IN"]:
        line=schedules.lookup_tariff_8digit("UAE-IN",code,date.fromisoformat(DAY))
        sws=line.import_note["sws"]
        assert sws["state"]==india_levy.resolve(book["periods"],code,DAY)["state"]
        assert sws["effective_pct_for_case"] is None
        assert sws["statutory_pct_of_eligible_aggregate"]==10
        if line.priced:
            assert not economics.pricing_issue(line,0)
            seen[sws["state"]]+=1
            assert bool(economics.pricing_issue(line,10))==(
                sws["state"]!="unmatched" or bool(line.import_note.get("sws_exempt_from")))
    assert seen=={"unmatched":9107,"conditional":116,"waived":121}
    assert "sws" not in national.reading("UAE-AU","33049900",date.fromisoformat(DAY))["import_duty"]


def test_no_later_edition_or_classification_inference():
    before=read("71123000","2026-05-12")["import_duty"]["sws"]
    after=read("71123000","2026-05-13")["import_duty"]["sws"]
    assert (before["state"],before["serial"])==("conditional","54A")
    assert (after["state"],after["serial"])==("waived","1")
    assert before["reviewed_through"]=="2026-05-12" and after["reviewed_from"]=="2026-05-13"
    assert "272488.pdf#page=6" in after["sources"][0]["url"]
    assert read("71123000")["state"]=="rule_review"
    assert read("25041010","2026-04-30")["import_duty"]["sws"]["state"]=="unmatched"
    assert read("25041010","2026-04-30")["import_duty"]["sws_exempt_from"]=="2024-07-24"
    assert read("25041010","2026-05-01")["import_duty"]["sws"]["state"]=="waived"
    assert read("08029990","2026-04-30")["state"]=="unknown"
    for code in ["95030091","08029990"]:
        d=read(code)
        assert d["state"]=="levy_reference" and not d["exact"] and d["comparison"] is None
        assert d["import_duty"]["sws"]["state"]=="waived"
    assert read("95030091","2026-02-01")["import_duty"]["sws"]["state"]=="review"
    assert read("71129901")["state"]=="unknown"
    assert any("272715.pdf#page=2" in r["url"] for r in read("08029990")["import_duty"]["sws"]["sources"])


@pytest.mark.parametrize("code",["15153090","57025031"])
@pytest.mark.parametrize("day",[DAY,"2027-01-01"])
def test_shipment_keeps_value_unavailable_without_distorting_its_assumptions(code,day):
    data=scenario("IN",code,10)
    data.update(assessment_date=day,expected_shipment_date=day)
    result=evaluate_shipment(ShipmentInput.model_validate(data))
    assert not result.economics["available"] and not result.swap_plans
    assert "surcharge" in result.economics["reason"]
    assert result.economics["assumed_surcharge_pct"]==10 and result.economics["buyer_gross_aed"] is None
    data.update(assumed_surcharge_pct=0)
    basic=evaluate_shipment(ShipmentInput.model_validate(data))
    assert basic.economics["available"] and basic.economics["surcharge_assessed_pct"] is None
    if day>DAY:
        sws=read(code,day)["import_duty"]["sws"]
        assert sws["state"]=="review" and sws["last_observation"]["state"] in {"conditional","waived"}


def test_register_immutable_and_all_qualifications_translated():
    book=import_duty.pack("IN")["social_welfare"]
    bad=deepcopy(book)
    bad["periods"][-1]["rows"]["7112"]["state"]="conditional"
    with pytest.raises(ValueError):
        india_levy.verify(bad)
    assert import_duty.coverage("IN")["social_welfare"]["periods"]==9
    for p in book["periods"]:
        for row in [*p["rows"].values(),*p["supplements"]]:
            if row.get("condition"):
                assert not india_levy.condition_ar(row["condition"]).startswith("راجع الشرط")
    d=read("71123000")
    d["import_duty"]["sws"]["sources"][0]["url"]="spoof"
    assert read("71123000")["import_duty"]["sws"]["sources"][0]["url"]!="spoof"


def test_chat_and_exporter_agree_without_changing_the_selected_case(room):
    act(room,"studio","shipment")
    initial=state(room)["case"]
    key=initial["case_id"]
    for text in ["Why the 10% surcharge?","why 10 percent?","Why 10%?","هل ينطبق رسم الرعاية الاجتماعية؟"]:
        answer=talk(room,text)["messages"][-1]
        assert answer["read_only"] and answer["tool"]=="market_detail"
        r=room.post("/api/cases/"+key+"/ask",json={"question":text})
        assert r.status_code==200
        result=r.json()
        assert result["tool"]=="schedule_evidence" and result["read_only"]
        for amount in ("143,000","130,000","13,000"):
            assert amount in result["answer"] and amount in answer["en"] and amount in answer["ar"]
    msg=talk(room,"SWS 71123000 2026-05-13")["messages"][-1]
    assert "7112" in msg["en"] and "143,000" not in msg["en"]
    later=state(room)["case"]
    assert initial["revision"]==later["revision"] and initial["shipment"]==later["shipment"]


def test_sws_never_treats_a_quote_or_an_unsupported_class_as_a_shipment():
    none=["Pay surcharge","Sign the surcharge form","Was SWS actually paid?",
          "Supplier surcharge","Surcharge on fuel","Set my SWS to zero","Submit SWS 95030091"]
    for text in none:
        assert market_chat.query(text,None) is None
    for text in ["SWS 23456789","SWS 330499","SWS 33049990 next year","SWS AU 33049900",
                 "SWS 33049990 2026-12-40","SWS 33049990 and 33049910"]:
        _,pair,extra=market_chat.query(text,None)
        assert not extra and "statutory" not in pair[0]
    _,pair,extra=market_chat.query("SWS on 39204300 2026-12-29",None)
    assert "PVC" in pair[0] and "PVC" in pair[1] and extra["sources"]
