"""The same editable file that ships to users must survive the public intake path."""
from pathlib import Path

import pytest

from cepa.workbook_input import _read
from cepa import workbook_input

XLSX = Path(__file__).parents[1]/"cepa"/"static"/"OriginBridge-shipment.xlsx"


def upload(client):
    return client.post("/api/upload-bom", files={"file": ("changed-name.xlsx", XLSX.read_bytes())})


def amend(monkeypatch, tab, address, val):
    # Change a value in the in-memory reader result, keeping the shipped XLSX untouched.
    tables = _read(XLSX.read_bytes())
    column = ord(address[0])-ord("B")
    row = int(address[1:])
    cells = list(tables[tab][row])
    cells[column] = val
    tables[tab][row] = tuple(cells)
    monkeypatch.setattr(workbook_input, "_read", lambda _: tables)


def test_downloaded_template_uses_the_same_case_controls(client):
    response = client.get("/static/OriginBridge-shipment.xlsx")
    assert response.content == XLSX.read_bytes()
    result = upload(client).json()
    assert result["intake"]["detected_format"] == "originbridge_workbook"
    assert result["doc_audit"]["overall_status"] == "FIELDS_CONSISTENT"
    assert result["shipment"]["scenario_kind"] == "submitted"
    assert result["verdict"]["rvc_shortfall_aed"] == 25000
    assert result["verdict"]["swap_plans"][0]["swaps"][0]["line_id"] == "BOM-04"
    case = client.post("/api/cases", json={"shipment":result["shipment"], "bank_lc_max_lead_days":9}).json()
    assert case["state"] == "AWAITING_OUTREACH_APPROVAL" and case["selected_supplier_id"] == "AE-SAMPLE-C"


@pytest.mark.parametrize("cost,expected,short", [(93000,"QUALIFIES",0),(93000.01,"DOES_NOT_QUALIFY",.01),
                                                  (93001,"DOES_NOT_QUALIFY",1)])
def test_near_miss_cannot_round_to_a_pass(client,monkeypatch,cost,expected,short):
    amend(monkeypatch,1,"E10",cost)
    verdict = upload(client).json()["verdict"]
    assert verdict["status"] == expected
    assert verdict["rvc_shortfall_aed"] == short
    if short:
        assert verdict["rvc_shortfall_pct"]>0 and "below 35%" in verdict["plain_english_summary"]
    else:
        assert verdict["best_rvc_pct"]==35


@pytest.mark.parametrize("tab,addr,value",[(1,"E10",None),(1,"E10",0),(1,"B10","BOM-03"),(1,"I10",""),
                                            (2,"I10",2.5),(1,"H10","TBC"),(0,"C18",10),(0,"B13","Comment")])
def test_workbook_refuses_invalid_inputs(client,monkeypatch,tab,addr,value):
    amend(monkeypatch,tab,addr,value)
    res=upload(client)
    assert res.status_code==400 and res.json()["detail"]


@pytest.mark.parametrize("tab,addr,value,status",[(1,"F10",None,"HOLD_MISSING_ORIGIN_FACTS"),
                                                  (1,"K9",None,"HOLD_MISSING_ORIGIN_FACTS"),
                                                  (1,"J9",-1,"HOLD_EVIDENCE"), (2,"F8",1241,"HOLD_EVIDENCE"),
                                                  (0,"C14","No","HOLD_EVIDENCE")])
def test_workbook_holds_discrepancies(client,monkeypatch,tab,addr,value,status):
    amend(monkeypatch,tab,addr,value)
    result=upload(client).json()
    assert result["verdict"]["status"]==status
    assert result["verdict"]["duty_at_stake_per_shipment_aed"] is None
    if addr=="F8":
        assert result["doc_audit"]["discrepancies"][0]["code"]=="WEIGHT_MISMATCH"


@pytest.mark.parametrize("language",["en","ar"])
def test_export_notes_preserve_unknowns_and_match_amounts(client,language):
    note=client.get("/api/sample-note").json()[language]
    data=client.post("/api/parse-note",json={"raw_text":note}).json()
    x=data["shipment"]
    assert x["product_hs_code"]=="33049990" and x["destination_corridor"]=="UAE-IN"
    assert x["fob_value_aed"]==650000 and x["ex_works_value_aed"]==620000
    assert [r["cost_aed"] for r in x["bom_lines"]]==[175000,135000,54000,118000,26000]
    assert [r["origin_country"] for r in x["bom_lines"]]==["FR","DE","AE",None,"AE"]
    assert not any(r["origin_verified"] for r in x["bom_lines"])
    assert data["verdict"]["status"]=="HOLD_EVIDENCE"
    assert not data["verdict"]["economics"]["available"]
