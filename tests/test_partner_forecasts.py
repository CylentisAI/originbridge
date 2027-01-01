"""Forward evidence is separate from a contemporaneous, independently checked duty pair."""
from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest

from cepa import channel_policy, desk, market_shipment, mcp_server, national, partner_projection as projection
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput

CONTROL = date(2026, 12, 29)
ENTRY = date(2027, 1, 11)


def read(iso, code, day=ENTRY):
    return national.reading("UAE-"+iso, code, day, value=112000)


def preview(iso, code=None, **updates):
    return market_shipment.preview("UAE-"+iso, hs=code, on=ENTRY.isoformat(), **updates)


@pytest.mark.parametrize("iso,code,rates", [
    ("ID","01012100",(0,0)), ("ID","33049990",(15,4.3)),
    ("MY","0201100000",(0,0)), ("MY","8481807100",(25,12.5)),
    ("MY","7115901000",(0,5)), ("VN","72103011",(10,10)), ("VN","09011190",(15,12.3)),
])
def test_published_year_is_not_verified_duty_on_the_new_entry(iso, code, rates):
    n = read(iso, code)
    assert n["shipment_scope"] == "forecast" and n["origin_test_supported"]
    forward = n["shipment_outlook"]
    assert forward["route"] == "annual" and not forward["statutory"] and forward["recheck_required"]
    assert forward["date"] == CONTROL.isoformat() and forward["source_line"] == n["line_sha256"]
    assert (forward["comparison_pct"],forward["preference_pct"]) == rates
    assert n["shipment_comparison_basis"] == "forecast" and not n.get("general_comparison_supported")
    assert n["shipment_notice"][0].startswith("Forecast") and "توقع" in n["shipment_notice"][1]
    assert all(s["url"].startswith(("https://","http://")) for s in forward["sources"])
    if iso == "ID":
        assert n["exclusive_only"] and not n["indonesia_origin"]["comparison"]
        assert not n["rule_verified"] and not n["indonesia_origin"]["foreign_input_supported"]
    if iso == "MY":
        assert n["malaysia"]["pair"] is None
    if code in ("01012100","0201100000","72103011"):
        assert rates[0] == rates[1]
    if code in ("01012100","0201100000"):
        assert not n["staging_verified"]  # spot checks and independent scenario are different layers
    assert not read(iso, code, date(2028,1,1)).get("shipment_outlook")
    assert not read(iso, code, CONTROL).get("shipment_outlook")


@pytest.mark.parametrize("code,descriptions", [
    ("72103011", ("VN","UNCHANGED",0)), ("7115901000", ("MY","ORDINARY_LOWER",0)),
    ("8481807100", ("MY","REDUCED",14000)), ("33049990", ("ID","REDUCED",11984)),
])
def test_equality_and_lower_general_rate_never_claim_an_uplift(code,descriptions):
    iso,treatment,amount = descriptions
    v = preview(iso,code)["result"]
    assert v["status"] == "QUALIFIES" and v["tariff_treatment"] == treatment
    econ = v["economics"]
    assert not econ["comparison_checked"] and econ["comparison_basis"] == "forecast"
    assert econ["available"] and v["duty_at_stake_per_shipment_aed"] == amount
    ordinary = Decimal(str(econ["comparison_pct"]))
    conditional = Decimal(str(econ["preference_pct"]))
    assert max(0, (ordinary-conditional) * 1120) == amount


@pytest.mark.parametrize("iso,code,reason,alternatives", [
    ("CD","48191000","two_dates", [4,4.5]), ("UA","8418102010","two_dates",[1.7,3.3]),
    ("IL","2008199100/0","mfn_linked",None), ("MY","8703507300","printed_anomaly",None),
])
def test_undetermined_year_and_rate_hold_all_price_paths(iso, code, reason, alternatives):
    x = preview(iso,code)
    v = x["result"]
    n = v["evidence"]["national"]
    assert v["status"] == "QUALIFIES" and n["shipment_scope"] == "origin_only"
    plan = n["shipment_outlook"]
    assert plan["route"] == reason
    if alternatives:
        assert plan["alternatives"] == dict(zip(("calendar","anniversary"), alternatives, strict=True))
    else:
        assert not plan["alternatives"]
    assert not v["economics"]["available"] and v["duty_at_stake_per_shipment_aed"] is None
    assert not v["swap_plans"]
    assert all(n[k] is None for k in ("shipment_ordinary_pct","shipment_preference_pct"))
    for lang,notice in zip(("en","ar"), n["shipment_notice"], strict=True):
        assert notice in x["summary"][lang]
        if iso == "MY":
            assert "303" in notice and "1246" in notice and "2027" in notice
            assert n["malaysia"]["commitment"]["years"][1:4] == ["30","303","30"]


def test_separate_date_controls_and_product_pins():
    n = read("MY","8481807100")
    past = read("MY","8481807100",CONTROL)
    entry = n["malaysia"]
    assert projection._malaysia_column(n, entry, past) == 12.5
    for name,change in (("period","2026"), ("printed_term","11.0"), ("source",{}), ("unit","g"),
                        ("scheduled_pct",0), ("years",["12.5"]*8)):
        bad = deepcopy(entry)
        bad["commitment"][name] = change
        assert projection._malaysia_column(n,bad,past) is None
    assert projection._malaysia_column(n,entry,{**past, "staging_verified":False}) is None
    for key,value in (("collisions",["HS"]), ("trace_required",True), ("exact",False), ("quota",True),
                      ("line_sha256","e"*64), ("display_code","8481807200"), ("version","other")):
        assert projection.forward({**n,key:value},None) is None
    d = read("ID","33049990")
    old = read("ID","33049990",CONTROL)
    item = d["indonesia"]
    assert projection._indonesia_column(d,item,old) == 4.3
    for key,value in (("serial","1"),("column",10),("index",3),("confirmed",False),("code","33049991"),
                      ("reading_sha256","b"*64), ("observed","6.4%"),("unresolved",1),("series",[])):
        bad = deepcopy(item)
        bad["periods"][key] = value
        assert projection._indonesia_column(d,bad,old) is None
    assert projection._indonesia_column(d,item,{**old,"indonesia_origin":{}}) is None


def test_indonesian_non_originating_advice_reaches_only_unpriced_owner_checks():
    x = preview("ID", sample_material="imported")
    v = x["result"]
    note = v["evidence"]["indonesia_advisory"]
    assert note["private"] and not note["eligibility_determined"] and not note["use_for_pricing"]
    assert v["status"] == "HOLD_EVIDENCE" and not v["economics"]["available"]
    assert v["duty_at_stake_per_shipment_aed"] is None and not v["swap_plans"]
    assert not x["case_changed"] and not x["origin_is_certified"]
    assert not v["evidence"]["national"].get("indonesia_advisory")
    assert "indonesia_advisory" not in preview("ID")["result"]["evidence"]
    for language, text in (("en","How was origin calculated?"),("ar","ما هي قاعدة المنشأ؟")):
        response = desk.answer(text, shipment=ShipmentInput.model_validate(x["input"]), language=language)
        assert response["read_only"] and "PKBSI" in response["answer"]
    chat = channel_policy.decide(dict(state="ESCALATED",verdict=v,attempted_supplier_ids=[]), "forward")
    assert chat.tool == "indonesia_check" and not chat.gate
    assert "PKBSI" in chat.en and "PKBSI" in chat.ar
    mcp = mcp_server._execute_tool("check_cepa_origin", {"shipment":x["input"]})
    assert mcp["screen_status"] == "HOLD_EVIDENCE"
    assert mcp["verdict"]["evidence"]["indonesia_advisory"] == note
    blocked = mcp_server._execute_tool("sign_openorigin_dossier",
        {"shipment": x["input"],"reviewer_name":"Simulation"},allow_draft=True)
    assert not blocked["signed"] and not blocked.get("receipt")
    assert not evaluate_shipment(ShipmentInput.model_validate(x["input"])).economics["available"]
