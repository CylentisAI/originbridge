"""Jordan Annex 2A and Customs controls. No code concordance is inferred."""
from collections import Counter
from datetime import date

from fastapi.testclient import TestClient
import pytest

from cepa import market_chat, national, national_data as db
from cepa.web_app import app

DAY=date(2026,12,29)


def held(key):
    row=national.reading("UAE-JO",key,DAY,value=100000)
    assert row["preference_pct"] is None and row["base_pct"] is None
    assert row["comparison"] is None and not row["calculation_supported"]
    assert not any(row[k] for k in ("eligibility_determined","comparison_supported","rule_verified","staging_verified"))
    if "jordan" in row:
        assert row["jordan"]["apply_rate"] is False and row["jordan"]["selected_code"] is None
    return row


def test_physical_totals_checked_against_the_separate_edition_and_all_rows_held():
    index=db._rows("JO")
    seen=Counter(r[1] for r in index)
    seen[102]+=1
    assert sum(seen.values())==6997 and len(index)==6996
    assert [seen[p] for p in range(15,156)]==db.JO_VISUAL["row_counts"]
    assert [(k,v) for k,v in Counter(r[0] for r in index).items() if v>1]==[("0303570000",2)]
    assert len([1 for r in index if r[5]=="jo_litre"])==36
    assert {r[0]:r[2] for r in index if r[5]=="jo_percent"}=={"4819200000":"25%","3705001000":"5%"}
    for code,page,mfn,_,gafta,flag in index:
        row=held(code)
        assert mfn and gafta[0]
        if flag=="jo_litre":
            assert row["state"]=="conditions"
            assert mfn.endswith(" JD/Liter") and gafta[0].endswith(" JD/Liter")
            assert row["jordan"]["printed"][0]["printed_base"]==mfn
    assert held("2208905000")["jordan"]["reason"]=="guide"


@pytest.mark.parametrize("code,pages",[
    ("0303570000",[18,19]),("2102209000",[35]),("8441590000",[137]),("721310000",[102])])
def test_literal_order_anomalies_link_to_source_without_repair(code,pages):
    row=held(code)
    assert row["state"]==("source_warning" if len(code)==9 else "collision")
    assert [r["page"] for r in row["jordan"]["printed"]]==pages
    assert all(r["code"]==code and r["source_url"].endswith("#page="+str(r["page"]))
               for r in row["jordan"]["printed"])
    _,(en,ar),extra=market_chat.query("Market JO "+code,None)
    assert code in en and code in ar and not extra.get("national_question")
    assert "Reply with" not in en and "Conditional main duty" not in en
    assert all(any(s["url"].endswith("#page="+str(page)) for s in extra["sources"]) for page in pages)


def test_portal_results_are_never_treated_as_exact_treaty_matches():
    info=national.profile("UAE-JO")
    assert info["short_entries"]==1 and info["customs_leads"]==93
    assert info["checked_lines"]==15 and info["unique"]==6995
    assert not held("721310000")["exact"] and held("7213100000")["state"]=="unknown"
    assert held("0304570000")["state"]=="unknown"
    assert held("8541590000")["state"]=="unknown"
    for code,item in db.JO_CANDIDATES["items"].items():
        row=held(code)
        assert row["state"]=="portal" and not row["exact"]
        assert len(code)==11 and item["label_ar"] and item["label_en"]
        group=row["jordan"]
        assert group["matched_portal"] is True
        a,b=group["sources"][code[:6]]
        assert a["sha256"]!=b["sha256"] and a["source_url"]!=b["source_url"]
        assert item["effective_on"] is None and item["apply_rate"] is False
    assert len(db.JO_CANDIDATES["items"])==62
    assert len(held("2203000000")["jordan"]["candidates"])==3
    assert held("22089050000")["jordan"]["reason"]=="guide"
    assert held("22089050000")["jordan"]["printed"]==[]


def test_signed_page_and_customs_are_separate_sources_even_in_chat():
    d=held("0303570000")["jordan"]
    assert [r["code"] for r in d["candidates"]]==["03035700000","03045700000"]
    assert "Rays" in d["printed"][1]["label"][0]
    d["printed"][1]["label"][0]="mutated"
    assert "Rays" in held("0303570000")["jordan"]["printed"][1]["label"][0]
    _,(en,ar),extra=market_chat.query("سوق JO ٠٣٠٤٥٧٠٠٠٠٠",None)
    assert "Rays and skates" in en and "الشفنين" in ar
    assert len(extra["sources"])==4
    with TestClient(app) as client:
        for key in national.profile("UAE-JO")["supplements"]:
            reply=client.get("/api/v1/rulepacks/destinations/"+key)
            assert reply.status_code==200 and reply.content==(db.DATA/key).read_bytes()
