"""Isolated training rooms. Seed inputs are fiction. Every decision goes through the real tools."""
from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
import json
import os
import time

from pydantic import Field

from cepa import business_clock, ops_store as st, passports
from cepa.case_store import PermissionGateError, get_case, transaction
from cepa.examples import DEMO_SCENARIOS
from cepa.models import ShipmentInput, SourceInput
from cepa.schedules import as_of_today


class Advance(SourceInput):
    hours: int = Field(ge=0,le=24*366,default=0)
    minutes: int = Field(ge=0,le=59,default=0)
    confirm: bool


def require(db,owner):
    space=st.workspace(db,owner)
    if (not business_clock.demo(owner) or not business_clock.local_enabled()
            or not space or space["kind"]!="demo" or os.getenv("CEPA_OFFLINE_ONLY","1")!="1"):
        raise PermissionGateError("Use an isolated local exercise for this tool.")
    return space


def _select(db,owner,case):
    from cepa import channel_store
    from cepa.channel import Conversation
    channel_store.open_dialog(db,owner)
    conv=Conversation(db,owner)
    conv.select(case["case_id"])
    return {"case_id":case["case_id"]}


def _shipment(key,day):
    s=deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    # No changes to the original scenario. Keep quantity, bill and transport
    # documents consistent on each distinct demonstration SKU.
    s["shipment_id"]="LAB-"+key
    s["exporter_name"]="Fictional · Sidr Field Laboratory"
    s["consignee_name"]="Fictional · Monsoon Product Studio"
    s["product_name"]={"SF50":"Sidr face serum · 50 mL", "DF50":"Dune face serum · 50 mL",
                       "GF50":"Ghaf face serum · 50 mL"}[key]
    for i,entry in enumerate(s["bom_lines"]):
        entry["supplier_name"]="Sample inputs "+str(i+1)+" · "+entry["origin_country"]
        entry["source_reference"]=key+"-DEMO-"+entry["line_id"]
    s["bom_lines"][4]["swappable"]=True
    for doc in s["supporting_docs"]:
        old=doc["doc_id"]
        doc["doc_id"]=key+"-"+old
        doc["text"]=doc["text"].replace(old,doc["doc_id"]).replace("Veda Botanics Retail Pvt Ltd (Mumbai)",s["consignee_name"])
        if doc["doc_consignee"]:
            doc["doc_consignee"]=s["consignee_name"]
    qty=12000
    if key=="DF50":
        qty=18000
        # A distinct run size and production budget, without a borrowed invoice.
        s.update(supporting_docs=[],declared_net_weight_kg=1860.,direct_labor_aed=93000.,
                 direct_overhead_aed=66000.,fob_value_aed=975000.,customs_value_aed=975000.,
                 ex_works_value_aed=930000.,annual_shipments=8)
        for b in s["bom_lines"]:
            b["cost_aed"]=round(b["cost_aed"]*1.5,2)
    if key=="GF50":
        b=s["bom_lines"][3]
        b.update(supplier_name="Supplier A",currency="AED",origin_country="AE",cost_aed=124000.,
                 source_reference="LAB-GF50 · illustrative declaration A04",
                 origin_verified=True,declaration_expiry_date=(day+timedelta(days=18)).isoformat())
    return ShipmentInput.model_validate(s),qty


def _components(quantity):
    return {"BOM-04":{"key":"PET-50ML","label":"50 mL airless PET bottle with pump","quantity":quantity,"unit":"each"},
            "BOM-05":{"key":"CARTON-50ML","label":"Retail carton for 50 mL pump","quantity":quantity,"unit":"each"}}


def portfolio(db,owner,day,keys=("SF50","DF50")):
    from cepa.agent_runtime import create_rescue_case
    require(db,owner)
    results=[]
    for sku in keys:
        row=db.execute("SELECT id FROM ob_products WHERE owner=? AND sku=?",(owner,sku)).fetchone()
        if row:
            existing=json.loads(passports._row(db,owner,row[0])["data"])
            results.append({"product":row[0],"case_id":existing.get("case_id"),"reused":True})
            continue
        ship,qty=_shipment(sku,day)
        case=create_rescue_case(owner=owner,shipment=ship,channel="exercise",bank_lc_max_lead_days=16 if sku=="GF50" else 12)
        settings=passports.NewProduct(sku=sku,variant="50 mL",description="Fictional production case · simulated only",
                                      components=_components(qty),confirmed=True)
        results.append({**passports.create(db,owner,case,settings,day),"case_id":case["case_id"]})
    return results


def _fixture(db,owner,day,*,signed,base_url=""):
    from cepa import agent_runtime as rt
    require(db,owner)
    c=rt.create_rescue_case(owner=owner,channel="exercise")
    key=c["case_id"]
    if signed:
        # A reviewer/outcomes starting state, clearly marked as a prepared fixture.
        # The judge-controlled scenario always starts without supplier replies.
        for i in range(3):
            if c["state"] not in {"AWAITING_OUTREACH_APPROVAL","AWAITING_REPLAN_APPROVAL","AWAITING_EVIDENCE"}:
                break
            if c["state"]!="AWAITING_EVIDENCE":
                c=rt.approve_supplier_outreach(key,owner=owner,approver_name="Exercise operator",
                    supplier_id=c["selected_supplier_id"],revision=c["revision"])
            c=rt.ingest_supplier_reply(key,owner=owner,scenario="supplier_quote",revision=c["revision"])
        if c["state"]!="AWAITING_FINAL_APPROVAL":
            raise ValueError("The sample no longer supports a signed edition. Inspect the current inputs.")
        c=rt.approve_final_pack(key,owner=owner,revision=c["revision"],acknowledge_cost=True,
                   quote_sha256=c["latest_quote"]["sha256"],approver_name="Exercise operator",public_base_url=base_url)
        settings=passports.NewProduct(sku="SER-"+key[-8:],variant="50 mL",components=_components(12000),confirmed=True)
        passports.create(db,owner,c,settings,day)
    st.record(db,owner,"fixture",{"name":"Prepared signed sample" if signed else "Unnegotiated sample",
              "sample":True,"stage":c["state"],"evidence":c.get("seal_hash")},case_id=key)
    return _select(db,owner,c)


def view(tab,*,owner,case,passports,day):
    from cepa.channel_ai import capabilities
    from cepa.evidence_reader import photo_enabled
    with transaction() as db:
        active=business_clock.demo(owner)
        clocks=st.workspace(db,owner)
        return {"active":active, "offset":clocks["shift"] if active else 0,
                "tools":{**capabilities(),"photos":photo_enabled()},"history":st.history(db,owner,limit=18) if active else []}


def command(tab,action,payload,*,owner,case,passports,day,base_url=""):
    from cepa import negotiation,objectives,product_watch
    with transaction(write=True) as db:
        room=require(db,owner)
        if action=="advance":
            req=Advance.model_validate(payload)
            shift=req.hours*3600+req.minutes*60
            if not req.confirm or not 0<shift or room["shift"]+shift>63072000:
                raise ValueError("Choose a positive advance within the two-year exercise horizon.")
            db.execute("UPDATE ob_workspace SET shift=shift+?,next_watch=0 WHERE owner=?",(shift,owner))
            with business_clock.scope(owner):
                counts=negotiation.advance(owner)
                changed=objectives.observe(db,owner,force=True)
                st.record(db,owner,"clock",{"name":"Business time advanced","duration_seconds":shift,
                          "local_jobs":counts,"observed":changed})
                return {"now":business_clock.now().isoformat(timespec="seconds"),"work":counts,"observed":changed}
        if payload.get("confirm") is not True:
            raise PermissionGateError("Confirm the use of fictional input records.")
        if action=="blank":
            from cepa import channel_store
            from cepa.channel import Conversation
            from cepa.channel_input import Incoming
            import secrets
            channel_store.open_dialog(db,owner)
            conv=Conversation(db,owner)
            conv.step(Incoming(secrets.token_hex(12),text="Demo negotiation"))
            return {"collecting":True}
        if action in {"shipment","signed"}:
            return _fixture(db,owner,day,signed=action=="signed",base_url=base_url)
        if action in {"renewal","portfolio"}:
            records=portfolio(db,owner,day,keys=("GF50",) if action=="renewal" else ("SF50","DF50"))
            key=records[0].get("case_id")
            if key and db.execute("SELECT 1 FROM ob_cases WHERE id=? AND owner=?",(key,owner)).fetchone():
                _select(db,owner,get_case(key,owner=owner))
            else:
                key=None
            enabled=product_watch.check(db,owner,day,force=True)
            return {"case_id":key,"created":records,"watch":enabled}
        raise ValueError("Unknown exercise.")
