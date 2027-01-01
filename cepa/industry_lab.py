"""Fictional, disjoint exporter cohorts generated from inputs, not a prepared report."""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import time

from cepa import (studio, industry_privacy as ip, intelligence, ops_store as st,
                  outcome_calc, outcome_evidence as ev, outcome_lab)
from cepa.controls import review_documents
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.models import ShipmentInput

PRODUCTS={
    "PET-50ML":("skincare_india","BOM-04",18),
    "CARTON-50ML":("skincare_india","BOM-05",12),
    "AL-6063-T6":("aluminum_india","BOM-01",12),
    "VLV-SS-25":("valves_australia","BOM-01",3),  # below the research threshold
}


def _record(i,component,source,verdict,line,day,salt):
    """Run the same ledger and bilingual field checks against synthetic source documents."""
    ship=source.model_dump()
    key="LAB-"+st.digest([i,component,salt])[:16].upper()
    lot={"case_id":key,"shipment":ship,"original_shipment":ship,"initial_verdict":verdict,
         "verdict":verdict,"target_line_id":line,"selected_supplier_id":ip.DEMO_LEADS[component][i%2][0],
         "exercise_exporter":source.exporter_name,
         "latest_quote":{"lead_time_days":7+i%4,"quoted_price_aed":121000+i*475},"has_pack":True}
    raw=outcome_lab.entries(lot)
    if i>=6:
        raw["import"]["claimed"]=False
        raw["assessment"].update(granted=False,assessed_aed=raw["broker"]["ordinary_aed"])
        raw["payment"]["paid_aed"]=raw["broker"]["ordinary_aed"]
    docs=[]
    for kind,values in raw.items():
        content,filename,pages,base=outcome_lab.evidence(lot,kind,values,day)
        doc={"id":"EV-"+st.digest([key,kind])[:16].upper(),"signature":sha256(content).hexdigest(),"exercise":True,
             "kind":kind,"pages":pages,"suggestions":ev.suggest(kind,pages)}
        req=ev.Decision.model_validate({**base,"id":doc["id"],"confirm":True})
        decision=ev.verify(req,doc,ship,day)
        docs.append({**doc,"decision":decision,"status":"confirmed","digest":st.digest(decision)})
    book=outcome_calc.calculate(lot,{},docs)
    if not book["closed"]:
        raise ValueError("The demonstration receipts no longer reconcile.")
    return book


@lru_cache(maxsize=4)
def population(day,cohort):
    """Generate 45 unrelated fictional organisations. Recompute each shipment and its controls."""
    rows=[]
    for spec,(scenario,line,count) in PRODUCTS.items():
        for i in range(count):
            base=deepcopy(DEMO_SCENARIOS[scenario]["shipment"])
            name=f"Fictional · Dubai practice business {cohort}-{len(rows)+1:02d}"
            old_name,old_buyer=base["exporter_name"],base.get("consignee_name","")
            base.update(exporter_name=name,sourcing_mode="exercise",scenario_kind="sample",
                        annual_shipments=6+i%4 if i<count//2 else 12+i%4,
                        assessment_date=day.isoformat(),consignee_name="Fictional · Practice buyer")
            for j,b in enumerate(base["bom_lines"]):
                b.update(supplier_name=f"Fictional · Source {j+1}",source_reference=f"Practice record {i+1}-{j+1}")
                # Six contracts require the nominated bottle even when the bill
                # misses origin. Spread these across claim outcomes and areas.
                if spec=="PET-50ML" and i in (0,3,4,7,8,11) and b["line_id"]==line:
                    b["swappable"]=False
            # The same PET specification serves two markets with different
            # origin tests. Never attach the Indian invoices to Australia.
            au = spec=="PET-50ML" and i>=12
            if au:
                base.update(destination_corridor="UAE-AU",product_hs_code="33049900",
                            assumed_surcharge_pct=0)
            if au or i<(3 if spec=="PET-50ML" else count//2):
                base["supporting_docs"]=[]
            for doc in base["supporting_docs"]:
                doc["text"]=doc.get("text","").replace(old_name,name)
                if old_buyer:
                    doc["text"]=doc["text"].replace(old_buyer,base["consignee_name"])
                if doc.get("doc_consignee"):
                    doc["doc_consignee"]=base["consignee_name"]
            ship=ShipmentInput.model_validate(base)
            screen=evaluate_shipment(ship)
            audit=review_documents(ship,screen.contradictions)
            verdict=screen.model_dump()
            units=(9800+525*(i%8)+200*cohort) if spec!="AL-6063-T6" else (9600+720*i)
            book=None
            if spec=="PET-50ML" and i<12:
                book=_record(i,spec,ship,verdict,line,day,cohort)
            row=intelligence.capsule(ship.model_dump(),verdict,audit,line,units,book=book)
            row.update(confirmed=i<count//2,area="south" if i%2==0 else "central",local_gap=i>=count//2)
            rows.append((spec,name,row))
    return rows


def open_group(db,owner,day):
    room=studio.require(db,owner)
    ns=ip.namespace(owner,True)
    existing=db.execute("SELECT count(*) FROM ob_contributions WHERE namespace=? AND seed",(ns,)).fetchone()[0]
    entry=intelligence.own(db,owner)
    if existing and (not entry or entry["panel"]):
        raise ValueError("Use the protected groups already prepared for this exercise.")
    cohort=2 if existing else 1
    now=int(time.time())
    if existing and db.execute("""SELECT COUNT(*) FROM ob_contributions
                WHERE namespace=? AND component=? AND seed""",(ns,entry["component"])).fetchone()[0]>=2*PRODUCTS[entry["component"]][2]:
        raise ValueError("This practice group was already prepared.")
    active=0
    for i,(spec,name,fields) in enumerate(population(day,cohort)):
        if existing and spec!=entry["component"]:
            continue
        company=ip.credential("lab"+str(cohort)+"/"+spec+"/"+str(i))
        db.execute("""INSERT INTO ob_contributions(id,namespace,entity,owner,scope,component,
          fields,checksum,referrals,exercise,seed,expires,created) VALUES(?,?,?,?,?,?,?,?,0,1,1,?,?)""",
          (st.identity("ST"),ns,company,owner,ip.PURPOSE,spec,st.canonical(fields),st.digest(fields),
           room["expires"],now))
        active+=1
    groups=ip.assemble(db,ns)
    st.record(db,owner,"industry_exercise",{"name":"Protected fictional groups prepared","inputs":active,
              "evidence":st.digest(groups),"purpose":ip.PURPOSE},subject="research")
    return {"prepared":len(groups),"inputs":active}
