"""Exercise G. Generate inspectable fictional source documents, never ledger outputs."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from cepa import business_clock, studio, outcome_evidence as ev, outcomes as ledger, ops_store as st
from cepa.schedules import as_of_today
from cepa.evidence_reader import extract


def permitted(db,owner,case):
    if not case or not case.get("seal_hash") or not business_clock.demo(owner):
        return False
    return bool(case.get("selected_supplier_id","") and case["selected_supplier_id"].startswith("AE-SAMPLE-")
                and case["shipment"]["product_hs_code"]=="33049990" and case["target_line_id"]=="BOM-04"
                and db.execute("""SELECT 1 FROM ob_history WHERE owner=? AND case_id=?
                    AND topic='fixture' AND json_extract(event,'$.stage')='PACK_GENERATED'""",
                    (owner,case["case_id"])).fetchone())


def entries(case):
    before=case["original_shipment"]
    base=ev.money(before["fob_value_aed"])
    line=next(b for b in before["bom_lines"] if b["line_id"]==case["target_line_id"])
    spent=ev.money(line["cost_aed"])
    other=sum(ev.money(b["cost_aed"]) for b in before["bom_lines"] if b["line_id"]!=line["line_id"])
    old_production=spent+other+ev.money(before["direct_labor_aed"])+ev.money(before["direct_overhead_aed"])
    new_invoice=ev.money(case["latest_quote"]["quoted_price_aed"])+500
    new_cost=old_production-spent+new_invoice
    actual=base+25000
    freight=7200
    insurance=800
    value=actual+freight+insurance
    old_value=base+freight+insurance
    # Explicitly fictional broker statements give two distinct bases. No
    # legal rate enters the accounting engine. These are test inputs only.
    rate=Decimal("0.22")
    return {
        "certificate":{"certificate_issued":True},
        "export":{"dispatched":True},
        "import":{"claimed":True,"declared_aed":value},
        "assessment":{"assessed_value_aed":value,"assessed_aed":0,"granted":True},
        "payment":{"paid_aed":0},
        "broker":{"comparison_value_aed":value,"ordinary_aed":value*rate},
        "supplier":{"supplier_aed":new_invoice,"uae_spend_aed":new_invoice,
                    "lead_days":case["latest_quote"]["lead_time_days"]+1,"documents_complete":True},
        "invoice":{"price_aed":actual},
        "production":{"production_aed":new_cost},
        "freight":{"freight_aed":freight,"insurance_aed":insurance,"seller_transport_aed":0},
        "buyer":{"buyer_price_aed":actual,"buyer_other_aed":2500},
        "settlement":{"settled_aed":actual,"seller_other_aed":850,"seller_duty_aed":0},
        "baseline":{"alt_price_aed":base,"alt_seller_cost_aed":old_production+500,
                    "alt_buyer_cost_aed":freight+insurance+2500,"alt_value_aed":old_value,
                    "alt_duty_aed":old_value*rate,"alt_seller_duty_aed":0,
                    "alt_sourcing_aed":spent,"alt_uae_spend_aed":0},
    }


def evidence(case,kind,values,day):
    ref="LAB-"+case["case_id"][-8:]+"-"+kind.upper()
    ship=case["shipment"]
    parts=["ORIGINBRIDGE EXERCISE   /   FICTIONAL EVIDENCE ONLY",
           ev.KINDS[kind][0],"Reference: "+ref,"Issued: "+day.isoformat(),
           "Shipment: "+ship["shipment_id"],"Line: "+case["target_line_id"],
           "Exporter: "+case.get('exercise_exporter','Practice Cosmetics A')+" / Export lot 50 mL",
           "Importer: Practice Retail B / Supplier: "+case["selected_supplier_id"],
           "Destination HS: "+ship["product_hs_code"],"Currency: AED"]
    if kind in {"broker","baseline"}:
        parts.extend(["Exercise assumption for this statement only: ordinary duty 22% including surcharge.",
                      "Same lot, HS, date, market, exchange and exemptions. No alternate relief or quota.",
                      "Commercial alternative uses an original price. Same-entry relief uses the actual value."])
    if kind=="payment":
        parts.append("Final release on a zero-duty assessment. Recoverable taxes excluded." if not values["paid_aed"]
                     else "Final payment on a dutiable assessment. Recoverable taxes excluded.")
    if kind=="adjustment":
        parts.append("FINAL FICTIONAL CORRECTION. Includes updated assessment and proof of net payment.")
    for field,value in values.items():
        spec=ev.FACTS[field]
        stated=("Yes" if value else "No") if spec.field=="boolean" else (
            str(value)+" days" if spec.field=="days" else "AED "+str(ev.money(value)))
        parts.append(spec.en+": "+stated)
    parts+=["", "Scope checked by the fictional ledger operator",ev.ATTEST[kind][0],
            "DEMONSTRATION DATA ONLY / NO AUTHORITY, CUSTOMER OR SUPPLIER ISSUED THIS."]
    content="\n".join(parts).encode("utf8")
    filename=ref+".txt"
    pages=extract(content,filename)
    suggestions=ev.suggest(kind,pages)
    if set(suggestions)!=set(values):
        raise ValueError("The source reader did not recover each fixture value.")
    return content,filename,pages,{"reference":ref,"issued":day.isoformat(),
          "entries":{k:group[0] for k,group in suggestions.items()}}


def issue(db,owner,case,kind,values,day,*,adjusts=None):
    content,filename,pages,base=evidence(case,kind,values,day)
    item=ledger.ingest(db,owner,case,kind,content,filename,pages,origin="exercise",commit=False)
    if item.get("duplicate"):
        raise ValueError("These source records already exist. Open an unused signed sample.")
    data={"id":item["id"],"confirm":True,**base,"supersedes":adjusts or [],
          "note":"Exercise operator checked the simulated supporting records."}
    ledger.decide(db,owner,case,"confirm",data,day,commit=False)


def load(db,owner,case,*,adjust=False):
    room=studio.require(db,owner)
    if not permitted(db,owner,case):
        raise PermissionError("Use the signed practice sample for this exercise.")
    key=case["case_id"]
    prior=ledger._docs(db,owner,key)
    if any(d["origin"]!="exercise" for d in prior):
        raise ValueError("Start a fresh sample. Your own inputs stay separate.")
    if adjust:
        refs=[d["id"] for d in prior if d["kind"] in {"assessment","payment"} and d["status"] in {"confirmed","disputed"}]
        if len(refs)!=2:
            raise ValueError("Load the full practice entries first.")
        numbers=entries(case)
        day=as_of_today()
        issue(db,owner,case,"adjustment",{"assessed_aed":1650,"paid_aed":1650,"granted":True,
                "assessed_value_aed":numbers["import"]["declared_aed"]},day,adjusts=refs)
        return ledger.reconcile(db,owner,case,day)
    if prior:
        raise ValueError("Load an unused signed sample. Previous evidence stays intact.")
    ledger.snapshot(db,owner,case,as_of_today())
    delta=max(0,(date.fromisoformat(case["ship_by"])+timedelta(days=5)-as_of_today()).days)
    if room["shift"]+delta*86400>63072000:
        raise ValueError("The exercise horizon was reached. Reset the room.")
    if delta:
        db.execute("UPDATE ob_workspace SET shift=shift+?,next_watch=0 WHERE owner=?",(delta*86400,owner))
    from cepa import negotiation,objectives
    with business_clock.scope(owner):
        day=as_of_today()
        if delta:
            negotiation.advance(owner)
            st.record(db,owner,"clock",{"name":"Post-shipment exercise","duration_seconds":delta*86400})
        for kind,values in entries(case).items():
            issue(db,owner,case,kind,values,day)
        result=ledger.reconcile(db,owner,case,day)
        objectives.observe(db,owner,force=True)
        return result
