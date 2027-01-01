"""Independent controls for the exact UAE → Vietnam code, dates and authority."""
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import gzip
import json

import pytest
from fastapi.testclient import TestClient

from cepa import market_chat, national, national_data as db, vietnam
from cepa.engine import evaluate_shipment
from cepa.mcp_server import _execute_tool
from cepa.review_evidence import _rule
from cepa.web_app import app
from conftest import fixture


def vn(code, day="2026-12-29", value=100000):
    return national.reading("UAE-VN",code,date.fromisoformat(day),value=value)


def test_every_decree_cell_has_two_independent_sources():
    def unpack(key):
        return json.loads(gzip.decompress((db.DATA/(key+".json.gz")).read_bytes()))
    appendix = unpack("vn-stage")
    rows = unpack("VN")
    general = unpack("vn-ordinary")
    labels = unpack("vn-eicn")
    rules = unpack("vn-origin")
    assert (len(rows),len(set(r[0] for r in rows)))==(11414,11414)
    assert set(r[0] for r in rows)==appendix["lines"].keys()==general["lines"].keys()==labels.keys()==rules["index"].keys()
    categories,modes = Counter(),Counter()
    observed,extra,prefer_mfn=0,0,0
    for code,where,_,_,periods,flag in rows:
        pdf,annex,base,stage,series,path,reads=appendix["lines"][code]
        assert pdf==where+4 and path[-1][:2]==[pdf,code]
        assert 1<=annex<=673 and len(series)==11
        assert labels[code]["title"] and all(code.startswith(p["code"]) for p in labels[code]["parents"])
        assert flag=="checked_scan" if (code,where) in db.CHECKS["VN"] else flag=="gazette"
        assert len(periods)==2
        entries=general["lines"][code]
        assert [e[0]for e in entries]==sorted(set(e[0]for e in entries))
        if base=="CKD":
            assert "Chương 98" in entries[0][-1]
        else:
            assert Decimal(base)==Decimal(entries[0][-1])
        if stage in ("CKD","X"):
            assert periods==["*","*"] and series==[stage]*11
        else:
            assert [Decimal(x) for x in periods]==[Decimal(x)for x in series[:2]]
            prefer_mfn += Decimal(entries[-1][-1])<Decimal(periods[0])
        extra += reads is None
        observed += len(reads or [])
        categories[stage]+=1
        modes[rules["index"][code]["mode"]]+=1
    assert (extra,observed,prefer_mfn)==(134,21925,64)
    assert categories=={"A":3564,"B3":554,"B5":617,"B5*":5,"B5**":17,"B5***":33,
                        "B7":3894,"B10":1381,"MFN":1021,"CKD":264,"X":64}
    assert modes=={"direct":6702,"parts_check":3646,"materials_wo":967,"process_check":20,
                   "description_check":53,"conflict":26}
    assert len(general["outside"])==31 and len(general["chapter98"])==523
    assert all(appendix["lines"][code][3]=="X" for code in general["outside"])


@pytest.mark.parametrize("day,rate,status,ordinary,compare",[
    ("2026-02-02",None,"before_entry",None,False),
    ("2026-02-03",7.5,"overpayment_review",10,False),
    ("2026-05-04",7.5,"overpayment_review",10,False),
    ("2026-05-05",7.5,"published",10,True),
    ("2026-12-29",7.5,"published",10,True),
    ("2026-12-30",7.5,"published",None,False),
    ("2027-01-01",5,"published",None,False),
    ("2027-12-31",5,"published",None,False),
    ("2028-01-01",None,"beyond_decree",None,False),
    ("2036-01-01",None,"beyond_decree",None,False),
    ("2037-01-01",None,"beyond_decree",None,False),
])
def test_dates_do_not_extend_application(day,rate,status,ordinary,compare):
    r=vn("3304.99.20",day)
    v=r["vietnam"]
    assert r["preference_pct"]==rate
    assert v["status"]==status and v["ordinary_pct"]==ordinary
    assert v["commencement_review"]==(status=="overpayment_review")
    assert not r["eligibility_determined"]
    assert r["calculation_supported"] is (status == "published")
    if status == "published":
        assert r["shipment_scope"] == ("full" if compare else "forecast")
        assert r["shipment_ordinary_pct"] == 10 and r["shipment_preference_pct"] == rate
    assert r["general_comparison_supported"]==compare
    assert ("general" in (r["comparison"] or {}))==compare
    assert v["commitments"]["2028"]=="2.5" and v["commitments"]["2036"]=="0"
    assert v["treaty"]["page"]==177 and v["gazette"]["page"]==156
    assert v["english"]["path"][-1]["title"]=="Anti-acne preparations"
    assert "trứng cá" in v["path"][-1]["title"]


@pytest.mark.parametrize("code,first,last,mode",[
    ("27101211","17.4","7","B5*"),("27101221","9","7","B5**"),("27101231","7","7","B5***"),
    ("02031100","25","25","MFN"),
])
def test_special_annual_columns(code,first,last,mode):
    v=vn(code)["vietnam"]
    assert v["category"]==mode and v["term"]==first
    assert v["commitments"]["2030"]==last
    if mode!="MFN":
        assert v["commitments"]["2031"]=="0"


@pytest.mark.parametrize("code,day,rate,extended",[
    ("27101221","2026-03-08",10,0),("27101221","2026-03-09",0,0),
    ("27101221","2026-04-30",0,0),("27101221","2026-05-01",0,1),
    ("27101221","2026-06-30",0,1),("27101221","2026-07-01",0,2),
    ("27101221","2026-09-30",0,2),("27101221","2026-10-01",0,3),
    ("27101221","2027-01-01",None,0),("27101989","2026-04-30",5,0),
    ("27101989","2026-05-01",0,1),("27101920","2026-12-29",0,3),
])
def test_petroleum_amendments_never_turn_a_gazette_term_into_origin_proof(code,day,rate,extended):
    r=vn(code,day)
    g=r["vietnam"]["general"]
    assert g["term_pct"]==rate and len(g["extensions"])==extended
    if rate==0:
        assert g["lower_general"] and g["temporary"]
        if code!="27101221":
            assert "feedstock" in g["review"] and r["vietnam"]["ordinary_pct"] is None
    assert not r["comparison"] and r["preference_pct"] is None


@pytest.mark.parametrize("code,mode",[
    ("01012100","materials_wo"),("33049920","direct"),("08021290","conflict"),
    ("71081210","process_check"),("84818083","parts_check"),("09011120","description_check"),
])
def test_origin_candidates_have_document_locators(code,mode):
    x=vn(code)["vietnam"]["origin"]
    assert x["mode"]==mode
    for item in x["candidates"]:
        assert all(s["url"].endswith("#page="+str(s["pages"][0])) for s in item["sources"])
        assert {s["id"] for s in item["sources"]}=={"U-VN","fta3a","gaz24","gaz49"}
    if mode=="conflict":
        assert all(x["qvc_pct"] is None for x in x["candidates"])
        assert "divergent_scope" in x["flags"] and "bare_percent" in x["flags"]


def test_quota_chapter_98_permissions_and_repeats():
    r=vn("04072100")
    v=r["vietnam"]
    assert r["state"]=="excluded" and not r["comparison"]
    assert v["general"]["outside"]["outside_pct"]==80 and v["general"]["outside"]["remaining"] is None
    assert v["ordinary_pct"] is None and v["term"]=="*"
    assert vn("87021010")["vietnam"]["general"]["review"][:2]==["vehicle","used"]
    assert "permission" in vn("85434000")["vietnam"]["general"]["review"]
    assert [s["term"] for s in vn("23040090")["vietnam"]["general"]["series"]]==["2","1","0"]
    assert [s["term"] for s in vn("72091810")["vietnam"]["general"]["series"]]==["0","0","7"]
    assert vn("33049990")["vietnam"]["general"]["special"][0]["page"]==14
    assert vn("09011110")["state"]=="unknown" and vn("09011110")["possible_codes"]==["09011120","09011130","09011190"]
    assert "vietnam" not in vn("330499") and "vietnam" not in vn("33049900")


def test_independent_checked_tariff_arithmetic_and_holds():
    paired = 0
    for (code,loc), control in db.CHECKS["VN"].items():
        x=vn(code,value="12345.67")
        v=x["vietnam"]
        assert v["individually_checked"] and v["general"]["line_checked"]
        assert x["comparison"]["difference_aed"] is None  # No base in implementing table
        if code in ("33049990","84818083","84818093"):
            assert "chapter98" in v["general"]["review"] and "general" not in x["comparison"]
            continue
        paired+=1
        price=x["comparison"]["general"]
        def duty(rate):
            return float((Decimal("12345.67")*Decimal(rate)/100).quantize(Decimal(".01"),rounding=ROUND_HALF_UP))
        assert price["preference_aed"]==duty(control["periods"][0])
        assert price["base_aed"]==duty(v["base"])
        assert price["difference_aed"]==round(price["base_aed"]-price["preference_aed"],2)
    assert paired==21


def test_edition_integrity_and_response_isolation():
    r=vn("33049920")
    v=r["vietnam"]
    v["origin"]["candidates"][0]["primary"]="bad"
    v["commitments"]["2026"]="100"
    v["general"]["series"][0]["term"]="1"
    assert r!=vn("33049920")
    assert vn("33049920")["vietnam"]["origin"]["candidates"][0]["primary"]!="bad"
    assert vn("33049920")["vietnam"]["general"]["series"][0]["term"]=="10"
    client=TestClient(app)
    for name,expected in db.vietnam_pins().items():
        res=client.get("/api/v1/rulepacks/destinations/"+name)
        assert res.status_code==200
        if name.endswith(".gz"):
            assert res.headers["content-type"]=="application/gzip"
            raw=gzip.decompress(res.content)
        else:
            raw=res.content
        assert sha256(raw).hexdigest()==expected
        with pytest.raises(RuntimeError):
            db.checked(name,"0"*64)


def test_whatsapp_mcp_reviewer_and_explorer_are_consistent():
    client=TestClient(app)
    query={"on":"2026-12-29","value":100000}
    mcp=_execute_tool("inspect_schedule",dict(query,corridor="UAE-VN",hs_code="33049920"))
    result=client.get("/api/markets/UAE-VN",params=dict(query,hs="33049920")).json()
    assert result["national"]==mcp["evidence"]["national"]
    assert result["national"]["comparison"]["general"]["difference_aed"]==2500
    assert result["support"]["clauses"]["valuation"]["qvc"]=="100 * (EXW - VNM) / EXW"
    for msg,en,ar in [
        ("Market VN 27101221","below the CEPA","أقل من نسبة"),
        ("Market VN 33049920","2.5 percentage","2.5 نقطة"),
        ("سوق VN 08021290","Do not assume","لا تفترض"),
        ("Market VN 33049920 2028-01-01","ends in 2027","ينتهي المرسوم"),
        ("Market VN 04072100","asterisk","النجمة")]:
        when="" if "2028" in msg else " 2026-12-29"
        _,reply,extra=market_chat.query(msg+when,None)
        assert en in reply[0] and ar in reply[1] and "congbaocdn" in extra["sources"][0]["url"]
    ship=fixture("C03").model_copy(update={"destination_corridor":"UAE-VN","product_hs_code":"33049920",
        "expected_shipment_date":"2026-12-29","assessment_date":"2026-12-29","customs_value_aed":100000})
    verdict=evaluate_shipment(ship)
    assert verdict.status=="HOLD_EVIDENCE" and "ex-works price" in verdict.plain_english_summary
    assert not verdict.economics["available"] and verdict.duty_at_stake_per_shipment_aed is None
    assert verdict.evidence["national"]["comparison"]["general"]["difference_aed"]==2500
    public=_rule(verdict.model_dump(mode="json"))
    assert "comparison" not in public["evidence"]["national"]
    assert "value_aed" not in json.dumps(public)
