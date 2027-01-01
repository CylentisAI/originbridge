"""Cross-check the 18 additional national indexes without relying on the planning assumptions."""
from datetime import date
from decimal import Decimal
import gzip
import json
import hashlib

from fastapi.testclient import TestClient
import pytest

from cepa import national as tariffs, national_data as db, market_chat
from cepa.engine import evaluate_shipment
from cepa.lifecycle import run_multi_cepa_radar, compute_origin_drift_guard
from cepa.mcp_server import _execute_tool
from cepa.schedules import as_of_today
from cepa.treaties import TREATIES, SIGNED_PENDING_CEPAS
from cepa.web_app import app
from conftest import fixture
from test_product_operations import room, act, talk, state

ON=date(2026,12,29)


def report(market,code,when=ON,amount=100000):
    return tariffs.reading("UAE-"+market,code,when,value=amount)


def test_register_direction_and_scope():
    assert set(TREATIES)==set(db.country_codes())
    assert db.MANIFEST["direction"]=="AE exports"
    assert sum(len(p) for p in db.CHECKS.values())>=616
    for k,t in TREATIES.items():
        info=tariffs.profile(k)
        assert info["source_located"] and info["indexed"]>6000 and info["entry"]
        assert info["digits"] in (8,10,11,12)
        assert info["country"]==(t.partner_country if k!="UAE-EAEU" else "EAEU")
        assert info["source_url"].startswith("https://") and info["retrieved"]
        assert len(info["version"])==64
    for k in SIGNED_PENDING_CEPAS:
        info=tariffs.reading(k,"33049900",ON)
        assert info["pending"] and not info["source_located"]
        assert not info["comparison"] and not info["exact"]


@pytest.mark.parametrize("iso",sorted(db.SOURCES))
def test_locators_and_typed_independent_checks(iso):
    info=tariffs.profile("UAE-"+iso)
    src=db.SOURCES[iso]
    archive=gzip.decompress((db.DATA/f"{iso}.json.gz").read_bytes())
    assert hashlib.sha256(archive).hexdigest()==info["payload_sha256"]
    entries=json.loads(archive)
    assert info["rows"]==len(entries)
    assert info["indexed"]==sum(r[5]!="locator" for r in entries)
    assert sum(1 for r in entries if r[5]=="locator")==info["page_leads"]
    assert info["unique"]==len({r[0] for r in entries})
    assert all(len(r[0])==info["digits"] and r[0].isdigit() for r in entries)
    proof={(r[0],r[1]):r for r in entries}
    for where in {r[1] for r in entries}:
        hit=db.locate(iso,where)
        assert hit["source_url"].startswith(("https://","http://"))
        assert any(hit["source_sha256"]==s["sha256"] for s in src["sources"])
    active = 0
    for pair,check in db.CHECKS[iso].items():
        row=proof[pair]
        assert row[2:5]==[check["base"],check["category"],check["periods"]]
        d=report(iso,row[0])
        assert d["line_verified"] and d["exact"]
        historical=d.get("initial_review",d)
        assert historical["rule_verified"]==check["rule_verified"]
        assert historical["staging_verified"]==check["staging_verified"]
        if iso=="TR" and row[0] in {
            "848180590011","848180590019","848180810011","848180810012",
            "848180810019","848180850011","848180850019",
        }:
            assert d["state"]=="rate_only" and not d["rule_verified"] and d["staging_verified"]
            assert "split" in d["turkiye"]["controls"] and not d["turkiye"]["origin_trial"]
        elif iso=="MU" and row[0]=="33049990":
            # October 2026 adds 33049920 for baby lotions. The previous
            # check is retained, but a residual heading cannot resolve this.
            assert historical["staging_verified"] and historical["rule_verified"]
            assert d["state"]=="conditions" and not d["staging_verified"] and d["rule_verified"]
            assert d["mauritius"]["issue"]=="baby" and "33049920" in d["next"][0]
            assert not d["comparison"] and not d["mauritius"]["pair"]
        elif iso=="CD" and row[3] in {"A5","B10"}:
            assert d["dr_congo"]["stage_known"] and d["staging_verified"]
            assert d["rule_verified"]==check["rule_verified"]
            assert "31 December 2026" in d["stage_note"]
        else:
            assert d["rule_verified"]==check["rule_verified"]
            assert d["staging_verified"]==check["staging_verified"]
        assert not d["eligibility_determined"]
        if d["calculation_supported"]:
            assert d["exact"] and d["origin_test_supported"] and d["shipment_policy"]
            assert d["shipment_scope"] in ("full","benchmark")
            assert d["shipment_ordinary_pct"] is not None and d["shipment_preference_pct"] is not None
            assert d["shipment_preference_pct"] == d["preference_pct"]
            if iso == "ID":
                assert d["exclusive_only"] and d["indonesia_origin"]["criterion"] == "PE"
            else:
                assert d["rule_verified"] and d["staging_verified"]
            active += 1
        else:
            assert d["shipment_ordinary_pct"] is None and d["shipment_preference_pct"] is None
        if d["comparison"]:
            if iso=="TR" and "split" in d["turkiye"]["controls"]:
                assert d["comparison"]["difference_aed"] is None and not d["comparison_supported"]
            else:
                assert d["rule_verified"] and d["staging_verified"]
            assert d["comparison"]["preference_aed"]==float(Decimal(str(d["preference_pct"]))*1000)
        else:
            assert not d["comparison_supported"]
    # Counts cover this old hand-checked control sample alone. Independent
    # joins and the full-market sweep have their own denominators.
    assert active == {"AZ":35,"CD":1,"CL":16,"CR":34,"EAEU":12,"GE":40,"ID":16,"IL":18,
                      "JO":0,"KH":16,"KR":26,"MU":3,"MY":50,"NZ":41,"RS":10,"TR":1,
                      "UA":31,"VN":21}[iso]
    unreviewed=next(r[0] for r in entries if (r[0],r[1]) not in db.CHECKS[iso])
    assert report(iso,unreviewed)["preference_pct"] is None
    with pytest.raises(RuntimeError):
        db._parse(iso,archive+b" ")


@pytest.mark.parametrize("market,code,day,expected",[
    ("CL","84818090","2025-11-23",None),("CL","84818090","2025-11-24",4),
    ("CL","84818090","2026-01-01",2),("CL","84818090","2027-01-01",0),
    ("KR","3304991000","2026-04-30",None),("KR","3304991000","2026-05-01",5.2),
    ("KR","3304991000","2027-01-01",3.9),("KR","3304991000","2030-01-01",0),
    ("MY","8481807100","2026-05-03",16.7),("MY","8481807200","2026-05-03",0),
    ("IL","4819200000","2026-01-01",2.4),("IL","4819200000","2027-01-01",0),
    ("VN","33049920","2026-02-02",None),("VN","33049920","2026-02-03",7.5),
    ("VN","33049920","2027-12-31",5),("VN","33049920","2028-01-01",None),
    ("AU","33049900","2026-12-29",0),("IN","33049990","2026-12-29",0),
    ("TR","330499001000","2026-12-29",0),("TR","330499001000","2027-01-01",None),
    ("NZ","3304990002","2026-12-29",0),("NZ","3304990002","2026-12-30",None),
    ("MU","40151900","2026-03-31",12),("MU","40151900","2026-04-01",9),
    ("GE","33049900000","2024-06-27",0),("AZ","3304990000","2026-04-15",0),
    ("EAEU","4819300001","2026-10-06",8.3),("EAEU","4819300001","2027-01-01",6.7),
    ("CR","3304100000","2026-01-01",9),("RS","3304990000","2026-01-01",9),
    ("UA","3304990000","2026-07-01",4.3),("UA","3304990000","2027-07-01",None),
    ("KH","33049920","2024-01-31",0),("CD","33049900","2026-11-01",None),
    ("JO","3304990000","2026-12-29",None),
])
def test_dated_national_cells(market,code,day,expected):
    r=report(market,code,date.fromisoformat(day))
    assert r["preference_pct"]==expected
    if expected is None:
        assert r["comparison"] is None
    if market in ("TR","MY","VN") and expected is not None:
        assert r["comparison"]["difference_aed"] is None


def test_source_navigation_quota_duplicate_and_suffix_guards():
    assert db.locate("VN",201)["page"]==1 and db.locate("VN",401)["page"]==1
    assert db.locate("VN",200)["source_sha256"]!=db.locate("VN",201)["source_sha256"]
    assert report("JO","0303570000")["state"]=="collision"
    assert report("RS","3915907000")["state"]=="collision"
    assert report("MU","76101000")["state"]=="quota"
    assert report("GE","39233010100")["state"]=="conditions"
    assert report("MY","0103910000")["state"]=="excluded"
    assert report("IL","0104209000")["state"]=="excluded"
    assert report("TR","180690110000")["state"]=="conditions"
    assert report("MY","848180")["candidate_count"]==36
    assert report("MY","848180")["state"]=="classification"
    assert report("AU","330499")["candidate_count"]==1
    for market,code in (("AU","330499"),("IN","3304999"),("GE","3304990000"),
                        ("CL","8481809000"),("TR","33049900"),("MY","84818071")):
        x=report(market,code)
        assert not x["exact"] and not x["comparison"] and x["preference_pct"] is None
    assert len(db.QUOTAS)==89
    for code in db.QUOTAS:
        x=report("ID",code)
        assert x["state"]=="quota" and x["quota"]["page"]>=490 and not x["comparison"]
    n=next(r for r in db._rows("NZ") if r[3]=="NML-1")
    assert report("NZ",n[0])["state"]=="normal_only"
    assert report("NZ",n[0])["preference_pct"] is None


def test_compact_read_does_not_upgrade_planning_or_transplant_suffixes():
    example=fixture("C03").model_copy(update={"destination_corridor":"UAE-KR","product_hs_code":"3304991000",
             "expected_shipment_date":"2026-12-29","assessment_date":"2026-12-29","customs_value_aed":650000})
    v=evaluate_shipment(example)
    n=v.evidence["national"]
    assert n["line_verified"] and n["staging_verified"] and n["rule_verified"]
    assert n["comparison"]["difference_aed"]==8450
    assert v.status=="QUALIFIES" and not v.economics["available"] and not v.swap_plans
    assert "FOB:content" in v.evidence["material_test"]["routes_met"]
    assert "levies" in v.economics["reason"] and example.assumed_surcharge_pct > 0
    assert evaluate_shipment(example.model_copy(update={"assumed_surcharge_pct":0})).duty_at_stake_per_shipment_aed == 8450
    assert v.duty_at_stake_per_shipment_aed is None
    assert not n["eligibility_determined"]
    radar=run_multi_cepa_radar(example,v)
    rows={r["corridor"]:r for r in radar["corridors"]}
    assert not rows["UAE-AU"]["qualifies_now"]
    assert rows["UAE-AU"]["candidate_lines"]==["33049900"]
    assert rows["UAE-VN"]["total_candidate_lines"]>=3


def test_mcp_and_http_share_rates_and_checked_source_hashes():
    client=TestClient(app)
    mcp=_execute_tool("inspect_schedule",{"corridor":"UAE-CL","hs_code":"8481.80.90","value":100000,"on":"2026-12-29"})
    query={"on":ON.isoformat(),"value":"100000"}
    web=client.get("/api/v1/schedule/UAE-CL/84818090",params=query).json()
    market=client.get("/api/markets/UAE-CL",params={**query,"hs":"84818090"}).json()
    assert web["national"]==mcp["evidence"]["national"]==market["national"]
    assert web["national"]["comparison"]["difference_aed"]==4000
    assert web["national"]["line_sha256"]==market["results"][0]["line_sha256"]
    assert web["national"]["page"]<=458
    directory=client.get("/api/markets").json()
    assert len(directory["treaties"])==20 and len(directory["signed_pending"])==6
    for params in ({"hs":"3304A990"},{"hs":"33049990suffix"},{"hs":"#C%<>"},{"value":-10},{"limit":51},{"on":"2027-02-29"}):
        assert client.get("/api/markets/UAE-CL",params=params).status_code in (400,422)
    assert client.get("/api/markets/UAE-ZZ").status_code in (400,404,422)
    assert client.get("/api/v1/rulepacks/destinations/arbitrary.json").status_code==404
    assert client.get("/api/v1/rulepacks/destinations/CL.json.gz").status_code==200


def test_whatsapp_two_turn_lookup_is_read_only_and_follows_the_import_market(room):
    key=act(room,"studio","shipment")["case_id"]
    was=state(room,key=key)["case"]
    first=talk(room,"What is the duty on 848180 in Malaysia on 2026-12-29?")["messages"][-1]
    assert first["tool"]=="market_detail" and first["read_only"]
    assert "36" in first["en"] and "10-digit" in first["en"]
    second=talk(room,"٨٤٨١٨٠٧١٠٠")["messages"][-1]
    assert second["read_only"] and "16.7" in second["ar"]
    assert second["sources"][0]["url"].startswith("https://www.customs.gov.my/")
    assert "UAE-MY" in second["tariff"]
    after=state(room,key=key)["case"]
    assert (was["revision"],was["shipment"])==(after["revision"],after["shipment"])
    answer=talk(room,"ما الرسوم على ٣٣٠٤٩٩٢٠ في فيتنام 2027-05-12؟")["messages"][-1]
    assert "5٪" in answer["ar"] and "UAE-VN" in answer["ar"]
    for other in ["Approve supplier duty","How much duty did I actually pay?","Cancel all tariff messages"]:
        assert not market_chat.query(other,was)


def test_all_territories_read_only_chat_without_a_shipment(room):
    for phrase in ("Market CL 84818090 2027-01-01","سوق VN 33049920 2026-12-29","Market EAEU 3304990000"):
        answer=talk(room,phrase)["messages"][-1]
        assert answer["tool"]=="market_detail" and answer["read_only"]
        assert answer.get("sources") and answer.get("tariff")
    assert state(room)["case"] is None


def test_portal_disagreements_never_multiply_an_undated_rate():
    all_items=[]
    for key in db.JORDAN:
        info=report("JO",key)
        assert info["exact"] and not info["comparison_supported"] and info["comparison"] is None
        assert info["base_pct"] is None and info["preference_pct"] is None
        for item in info["portal_candidates"]:
            all_items.append(item)
            result=report("JO",item["code"])
            assert result["state"]=="portal" and result["portal_candidates"]==[item]
            assert not result["exact"] and result["comparison"] is None
            ref=item["integrated"]
            assert ref["treaty_candidate"]==key and ref["effective_on"] is None and not ref["apply_rate"]
            assert ref["sha256"]!=item["sha256"] and "#page=" in item["agreement_url"]
    assert len(all_items)==31
    assert {r["code"] for r in all_items if r["potential_conflict"]}=={
        "09012100100","09012100900","76101000000","84818090100","84818090900"}
    msg=market_chat.query("Market JO 09012100100",None)
    refs = msg[2]["sources"]
    assert "undated" in msg[1][0] and len(refs) == 7
    assert "asytrade.customs.gov.jo" in refs[0]["url"] and "09012100100" in refs[0]["label"]
    assert refs[1]["label"] == "Integrated tariff" and "services.customs.gov.jo" in refs[1]["url"]
    assert any("Annex 7A" in x["label"] and "#page=" in x["url"] for x in refs[2:])


def test_indonesia_classification_reconciliation_and_split_guards():
    all_id=db._rows("ID")
    assert len([r for r in all_id if r[5]!="locator"])==11414
    assert len({r[0] for r in all_id if r[5]!="locator"})==11414
    assert len(db.ID_VISUAL["split"])==26
    annual=[r for r in all_id if r[5] not in ("quota","locator","split")]
    assert len(annual)==11299 and all(len(r[4])==11 and None not in r[4] for r in annual)
    assert all(not r[4] for r in all_id if r[5] in ("split","quota","locator"))
    assert db.MANIFEST["markets"]["ID"]["cells"]==124289
    cells={k:v for k,_,_,_,v,_ in annual}
    # Merged leading description bands on pp.85 and 392 must not supply zero rates.
    assert cells["27079100"][:5]==["4.0","3.0","2.0","1.0","0.0"]
    assert cells["85219011"]==cells["76149019"]==["9.0","8.0","7.0","6.0","5.0","4.0","3.0","2.0","1.0","0.0","0.0"]
    for code in db.ID_VISUAL["split"]:
        match=report("ID",code)
        assert match["state"]=="split" and match["exact"]
        assert not match["period"] and not match["preference_pct"] and not match["comparison"]
    by_code={r[0]:r for r in all_id}
    assert by_code["85234991"][1:5]==[395,"","",["0.0"]*11]
    assert by_code["87021042"][4]==["4.5","4.0","3.5","3.0","2.5","2.0","1.5","1.0","0.5","0.0","0.0"]
    assert by_code["87021072"][4]==["MFN"]*11
    assert "83234991" not in by_code or by_code["83234991"][5]=="locator"
    for code,item in db.ID_STAGING["lines"].items():
        match=report("ID",code)
        side=match["crosscheck"]
        assert match["page"]==item["locator"] and match["serial"]==side["serial"]==item["serial"]
        if code=="76101010":
            assert item["periods"]==["MFN"]*11
            assert match["state"]=="excluded" and match["preference_pct"] is None
        else:
            assert match["state"]=="rule_review" and match["preference_pct"]==float(item["periods"][3])
        assert not side["current_ordinary_verified"] and not side["historical_ordinary"]["use_for_pricing"]
        assert match["base_pct"] is None and match["comparison"] is None
        assert match["line_verified"] and not match["rule_verified"]
        assert all("#page=" in side[k]["url"] for k in ("historical_ordinary","treaty","classification"))
    assert report("ID","84818093")["crosscheck"]["treaty"]["staging_match"] is None
    assert report("ID","84818099")["crosscheck"]["treaty"]["staging_match"]
    assert report("ID","84818094")["crosscheck"]["special"]


def test_indonesia_no_guessing_availability_or_confusing_mfn_fraction_with_a_rate():
    assert len(db.ID_TERMS["pools"])==56
    for code in db.QUOTAS:
        row=report("ID",code)
        item=row["quota"]
        assert code in item["pooled_codes"]
        assert item["available_kg"] is None and item["allocated_kg"] is None
        assert not row["comparison"] and not row["calculation_supported"] and not item["use_for_pricing"]
        assert row["preference_pct"] is None
    polymer=report("ID","39012000")["quota"]
    assert (polymer["in_quota"],polymer["out_quota"],polymer["scheduled_kg"])==(3,"50% MFN",95048674)
    assert report("ID","39012000",date(2023,8,31))["quota"]["scheduled_kg"] is None
    assert report("ID","39012000",date(2023,9,1))["quota"]["scheduled_kg"]==31682891
    assert report("ID","39079960")["quota"]["pooled_codes"]==["39079950","39079960","39079990"]
    assert report("ID","39011012",date(2023,12,1))["quota"]["scheduled_kg"]==33333333
    assert report("ID","39011012")["quota"]["scheduled_kg"]==400000000
    assert len(report("ID","39011012")["quota"]["pooled_codes"])==14
    assert report("ID","39029090",date(2027,1,1))["quota"]["scheduled_kg"]==521500000
    assert len(report("ID","39039099")["quota"]["pooled_codes"])==15
    old=report("ID","39031110",date(2033,1,1))
    assert old["state"]=="quota_end" and old["quota"]["quota_removed"] and old["preference_pct"] is None
    pigment=report("ID","32071000",date(2033,1,1))["quota"]
    assert pigment["in_quota"]=="50% MFN" and pigment["out_quota"]=="MFN"
    assert pigment["scheduled_kg"]==1909520 and not pigment["quota_removed"]
    reply=market_chat.query("Market ID 39011012 2026-12-29",None)
    assert "shared by 14 codes" in reply[1][0] and "400,000,000" in reply[1][1]
    assert reply[2]["sources"][0]["kind"]=="quota"


@pytest.mark.parametrize("text",[
    "Market CL 84818090 2027","Duty CL 8481.80.90 2027","Market TR 33049900 2026",
    "Will the duty for Chile 84818090 be different next April?",
    "Import duty in Indonesia 3901.10.12 01/01/2027",
    "سوق CL ٨٤٨١٨٠٩٠ ٢٠٢٧","ما الرسوم على ٣٣٠٤٩٩٢٠ في فيتنام الشهر القادم؟",
    "Tariff VN 33049920 2027-01-01 or 2026-01-01","Duty Chile 84818090 Jan 2027",
])
def test_market_chat_never_uses_today_or_attaches_a_date_to_the_suffix(text):
    reply=market_chat.query(text,None)
    assert reply and "YYYY-MM-DD" in reply[1][0] and not reply[2]


def test_may_is_also_a_modal_and_dotted_national_codes_stay_intact():
    message=market_chat.query("May I see the tariff in Chile for 8481.80.90 on 2026-12-29?",None)
    assert message and "Conditional main duty 2%" in message[1][0]
    assert "0%" in market_chat.query("Duty CL HS8481 80 90 2027-01-01",None)[1][0]
