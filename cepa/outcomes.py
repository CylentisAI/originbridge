"""Forecasts, customs evidence and the exporter's reconciled transaction history."""
from __future__ import annotations

import json

from cepa import ops_store as storage, outcome_proof as proof, outcome_lots, supply_lots
from cepa.case_store import transaction


def supplier_record(owner, supplier_id):
    """The current observation for each case. A disputed or corrected record supersedes the old one."""
    with transaction() as db:
        rows = db.execute("""SELECT h.row,h.version,h.case_id FROM ob_supply_history h JOIN ob_workspace w ON w.owner=h.owner
                   WHERE w.expires>unixepoch() AND h.owner=? AND h.supplier_id=? AND
                   h.version=(SELECT MAX(x.version) FROM ob_supply_history x WHERE
                        x.owner=h.owner AND x.supplier_id=h.supplier_id AND x.case_id=h.case_id)
                   ORDER BY h.observed DESC""", (owner, supplier_id))
        records=[]
        for row in rows:
            current=latest(db,owner,row["case_id"])
            if not current or current["version"]!=row["version"] or not current["purchase_supported"]:
                continue
            for obs in outcome_lots.records(current):
                if obs["supplier_id"]==supplier_id and obs["basis"]=="documented" and storage.canonical(obs)==row["row"]:
                    records.append(obs)
        return records


from datetime import date, timedelta, datetime
import hashlib
import re
import secrets
import time

from pydantic import Field

from cepa import business_clock, outcome_evidence as ev, outcome_calc as calc, outcome_chat
from cepa.case_store import get_case, InvalidStateTransitionError, PermissionGateError, owner_digest
from cepa.evidence_reader import safe_name
from cepa.schedules import as_of_today


def _now():
    return business_clock.now().isoformat(timespec="seconds")


def simulated(owner,case):
    from cepa.provenance import simulated_case
    return business_clock.demo(owner) or simulated_case(case)


def original(case):
    from cepa.commerce_screen import benchmark_only
    v=case["initial_verdict"]
    e=v["economics"]
    benchmark=benchmark_only(case["original_shipment"].get("destination_corridor"),v["evidence"],e)
    if case.get("review_basis") == "current_materials" and e.get("comparison_basis") == "historical":
        benchmark=True
    rates={} if benchmark or not e.get("available") else e
    return {"gross_aed":rates.get("buyer_gross_aed"),"standard_aed":rates.get("comparison_aed"),
            "preferential_aed":rates.get("lower_duty_aed", rates.get("preference_aed")),"customs_aed":e.get("basis_aed"),
            **({"published_aed":rates["preference_aed"],"lower_duty_rule":rates.get("lower_duty_rule")}
               if "lower_duty_aed" in rates else {}),
            **({"benchmark_only":True} if benchmark else {}),
            "comparison_basis":e.get("comparison_basis","review"),
            "comparison_date":v["evidence"].get("as_of"),
            "schedule_edition":v["evidence"].get("national",{}).get("version"),
            "conditional":True,"eligible_screen":v.get("status"),"label":e.get("comparison_label"),
            "source_digest":storage.digest([case["original_shipment"],v]),
            "evidence":v["evidence"].get("payload_sha256"),"reason":e.get("reason")}


def projections(db,owner,key,limit=80):
    data=[]
    for row in db.execute("SELECT * FROM ob_projections WHERE owner=? AND case_id=? ORDER BY seq DESC LIMIT ?",
                          (owner,key,limit)):
        saved=json.loads(row["data"])
        if row["fingerprint"]!=storage.digest(saved):
            raise ValueError("Forecast history integrity check failed.")
        data.append({**saved,"created":row["created"],"digest":row["fingerprint"]})
    return data


def snapshot(db,owner,case,day):
    """Freeze estimates before the first receipt. Later repricing cannot improve a past forecast."""
    key=case["case_id"]
    prev=projections(db,owner,key,1)
    if prev and db.execute("SELECT 1 FROM ob_receipts WHERE owner=? AND case_id=? LIMIT 1",(owner,key)).fetchone():
        return prev[0]
    from cepa import commerce
    terms=storage.saved(db,owner,"margin",key)
    try:
        latest=commerce.forecast(case=case,saved=terms,day=day,owner=owner)
    except (ValueError,ArithmeticError):
        latest=None
    first=prev[0]["original"] if prev else original(case)
    if latest is not None:
        latest={k:v for k,v in latest.items() if k not in {"terms","cautions"}}
    line=(case.get("latest_quote") or {})
    supply=outcome_lots.purchase_basis(case)
    body={"original":first,"revised":latest,"revision":case["revision"],"case_id":key,
          "selection":supply_lots.singleton(supply["supplier_ids"]),"line":case.get("target_line_id"),
          "supply":supply,
          "quote_hash":line.get("sha256"),"seal_hash":case.get("seal_hash"),
          "quoted_days":line.get("lead_time_days"),"quoted_aed":line.get("quoted_price_aed"),
          "forecast_terms":storage.digest(terms),"demo":simulated(owner,case)}
    if supply.get("basis") == "current_materials":
        review = case.get("materials_review") or {}
        body.update(review_basis=supply["basis"], materials_review={
            k: review[k] for k in ("version","bom_sha256","evidence_sha256","checked_on") if k in review
        })
    digest=storage.digest(body)
    if prev and prev[0]["digest"]==digest:
        return prev[0]
    stamp=_now()
    db.execute("INSERT INTO ob_projections(owner,case_id,created,fingerprint,data) VALUES(?,?,?,?,?)",
               (owner,key,stamp,digest,storage.canonical(body)))
    storage.record(db,owner,"projection",{"name":"Saved conditional forecast","evidence":digest,
                   "revision":case["revision"],"terms_approved":latest and latest.get("approved")},case_id=key)
    return {**body,"created":stamp,"digest":digest}


_docs = proof.documents


def document(db,owner,key,doc_id,*,with_pages=True):
    candidates=_docs(db,owner,key,pages=with_pages,only=doc_id)
    if not candidates:
        raise KeyError(doc_id)
    return candidates[0]


def latest(db,owner,key,*,docs=None):
    try:
        current,_=proof.chain(db,owner,key)
        if not current:
            if db.execute("SELECT 1 FROM ob_receipts WHERE owner=? AND case_id=? LIMIT 1",(owner,key)).fetchone():
                return proof.held(db,owner,key)
            return None
        saved=projections(db,owner,key,1)
        records=_docs(db,owner,key) if docs is None else docs
        proof.active(current,records,saved[0] if saved else None)
        return proof.reviewed(db,owner,key,current,records,saved[0])
    except (ValueError,KeyError,TypeError,IndexError):
        return proof.held(db,owner,key)


def capsule(current):
    summary={k:current[k] for k in ("case_id","status","closed","demo","label","projection","version")}
    summary.update(book=current["digest"],metrics={k:current["metrics"].get(k) for k in calc.LABELS})
    if current.get("materials_scope") and current["closed"] and current.get("purchase_supported"):
        # Whole-bill costs are a distinct observed spend. Do not turn them
        # into a supplier quote, line purchase or second margin deduction.
        summary["materials"]={k:current["metrics"][k] for k in ("materials_aed","uae_materials_aed")}
    return summary


def _suppliers(db,owner,case,projection,current,version):
    observations=outcome_lots.observations(case,projection,current)
    key=case["case_id"]
    active={r["supplier_id"]:r for r in observations}
    prior=db.execute("""SELECT h.supplier_id,h.row FROM ob_supply_history h
                WHERE h.owner=? AND h.case_id=? AND h.version=(SELECT max(x.version)
                FROM ob_supply_history x WHERE x.owner=h.owner AND x.case_id=h.case_id
                AND x.supplier_id=h.supplier_id)""",(owner,key))
    # Tombstone every superseded participant while retaining its original evidence.
    for row in prior:
        if json.loads(row["row"]):
            active.setdefault(row["supplier_id"],{})
    for sid,record in active.items():
        db.execute("INSERT INTO ob_supply_history VALUES(?,?,?,?,?,?)",
                   (owner,sid,key,version,_now(),storage.canonical(record)))
    return observations


def reconcile(db,owner,case,day,*,publish_product=True):
    from cepa import passports
    key=case["case_id"]
    frozen=snapshot(db,owner,case,day)
    docs=_docs(db,owner,key)
    prior,_=proof.chain(db,owner,key)
    current=calc.calculate(case,frozen,docs)
    current["demo"]=bool(frozen["demo"] or simulated(owner,case) or any(d["exercise"] for d in docs))
    current["previous"]=prior["digest"] if prior else None
    current["touch"]=bool(current["human_review"] or prior and prior["touch"])
    current["duration_hours"]=max(0,round((business_clock.now()-datetime.fromisoformat(frozen["created"])).total_seconds()/3600,2))
    version=prior["version"]+1 if prior else 1
    observed=_suppliers(db,owner,case,frozen,current,version)
    current["supplier_records"]=observed
    current["supplier"]=observed[0] if len(observed)==1 and not current["supplier_scope"] else None
    key_hash=storage.digest(current)
    db.execute("INSERT INTO ob_books VALUES(?,?,?,?,?,?)",(owner,key,version,_now(),key_hash,storage.canonical(current)))
    storage.record(db,owner,"reconciliation",{"name":current["label"][0],"reason":current["label"],
                    "version":version,"evidence":key_hash,"forecast":frozen["digest"]},case_id=key)
    result={**current,"version":version,"digest":key_hash}
    result=proof.reviewed(db,owner,key,result,docs,frozen)
    if publish_product:
        passports.capture(db,owner,case,day,outcome=capsule(result))
    return result


def ingest(db,owner,case,kind,raw,filename,pages,*,origin,actor=None,commit=True):
    ev.role(kind)
    key=case["case_id"]
    if not pages or not 0<len(raw)<=4*1024*1024 or len(pages)>12 or sum(map(len,pages))>96000:
        raise ValueError("Use a readable file of up to 12 pages and 4 MB.")
    if case.get("conversation",{}).get("paused"):
        raise PermissionGateError("Resume this shipment before adding evidence.")
    name=safe_name(filename)
    signature=hashlib.sha256(raw).hexdigest()
    old=db.execute("SELECT id,kind FROM ob_receipts WHERE owner=? AND case_id=? AND signature=?",
                   (owner,key,signature)).fetchone()
    if old:
        if old["kind"]!=kind:
            raise ValueError("This evidence is already filed under a different role. Use its original record.")
        return {"id":old["id"],"duplicate":True}
    total=db.execute("SELECT count(*),coalesce(sum(length(raw)),0) FROM ob_receipts WHERE owner=? AND case_id=?",
                     (owner,key)).fetchone()
    if total[0]>=80 or total[1]+len(raw)>40*1024*1024:
        raise ValueError("This shipment has reached its document limit.")
    day=as_of_today()
    storage.ensure(db,owner)
    recorded=projections(db,owner,key,1)
    if not recorded or recorded[0]["revision"]!=case["revision"]:
        snapshot(db,owner,case,day)
    doc_id=storage.identity("EV")
    fictional=simulated(owner,case) or origin=="exercise"
    db.execute("""INSERT INTO ob_receipts(owner,case_id,id,created,origin,kind,name,signature,raw,pages,exercise,actor)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
               (owner,key,doc_id,_now(),origin,kind,name,signature,raw,storage.canonical(pages),int(fictional),actor))
    binding=proof.bind(db,owner,key,doc_id)
    storage.record(db,owner,"evidence_received",{"binding":binding,"action":kind,"origin":origin,"evidence":signature,
                     "doc":doc_id,"name":"Awaiting source check"},case_id=key)
    if commit:
        prior,_=proof.chain(db,owner,key)
        reconcile(db,owner,case,day,publish_product=bool(prior and prior["evidence"]))
    return {"id":doc_id,"status":"pending","signature":signature}


def _decision(db,owner,doc,status,decision):
    digest=storage.digest([doc["id"],status,decision])
    db.execute("""INSERT INTO ob_receipt_decisions(owner,id,created,status,decision,digest)
                  VALUES(?,?,?,?,?,?)""",(owner,doc["id"],_now(),status,storage.canonical(decision),digest))
    storage.record(db,owner,"evidence_decision",{"doc":doc["id"],"action":status,
                   "evidence":digest,"kind":doc["kind"]},case_id=doc["case_id"])


def decide(db,owner,case,action,data,day,*,commit=True):
    key=case["case_id"]
    choice=ev.Decision.model_validate(data) if action=="confirm" else ev.Reason.model_validate(data)
    ev.validate_text(choice.note)
    doc=document(db,owner,key,choice.id)
    state=doc["status"]
    if state in {"superseded","withdrawn"}:
        raise InvalidStateTransitionError("The source was withdrawn or superseded. Upload a new record.")
    if action=="confirm":
        if state=="confirmed":
            raise InvalidStateTransitionError("This receipt is confirmed. Dispute or supersede it first.")
        if state=="disputed" and len(choice.note)<8:
            raise ValueError("Explain how the dispute was resolved.")
        decision=ev.verify(choice,doc,case["shipment"],day)
        proof.unused(db,owner,key,doc["signature"],decision,doc.get("source_scope", {}))
        if choice.supersedes:
            if len(choice.note)<8 or len(set(choice.supersedes))!=len(choice.supersedes):
                raise ValueError("Identify the corrected records and explain the correction.")
            legal=[doc["kind"]]
            if doc["kind"]=="adjustment":
                legal+=["payment","assessment","rejection"]
                if not set(ev.fields("adjustment")).issubset(choice.entries):
                    raise ValueError("Provide the complete revised assessment and final payment.")
            for ref in choice.supersedes:
                old=document(db,owner,key,ref)
                if (old["kind"] not in legal or old["id"]==doc["id"] or old["status"] not in {"confirmed","disputed"}
                        or old["decision"].get("issued","")>choice.issued):
                    raise ValueError("Select an earlier record covering the same measure.")
                if (doc["kind"]=="supplier" and old["decision"].get("allocation") and
                        old["decision"]["allocation"].get("supplier_ids")!=doc["allocation"]["supplier_ids"]):
                    raise ValueError("A supplier invoice can only replace the same allocation. Withdraw a combined statement before switching to separate invoices.")
                if (doc["kind"]=="supplier" and doc.get("current_materials") and
                        old["decision"].get("allocation") != doc["allocation"]):
                    raise ValueError("A material invoice can only replace the same original bill line.")
                if doc["kind"]!="adjustment" and not set(old["decision"].get("facts",{})).issubset(choice.entries):
                    raise ValueError("The corrected statement must cover the fields it replaces.")
                _decision(db,owner,old,"superseded",{**old["decision"],"replacement":choice.id,"correction":choice.note})
        _decision(db,owner,doc,"confirmed",decision)
    elif action in {"withdraw","dispute"}:
        if action=="dispute" and state!="confirmed":
            raise InvalidStateTransitionError("Disputes apply to a confirmed record.")
        _decision(db,owner,doc,"disputed" if action=="dispute" else "withdrawn",
                  {**doc["decision"],"note":choice.note,"document_hash":doc["signature"]})
    else:
        raise ValueError("Unknown receipt decision.")
    if commit:
        return reconcile(db,owner,case,day)


def _sum(rows,key,*,outcome=False):
    vals=[r["metrics"][key] if outcome else r.get(key) for r in rows]
    valid=[ev.money(x) for x in vals if x is not None]
    return ev.as_number(sum(valid)) if valid else None


def impact(db,owner):
    """Separate samples from exporter-attested transactions. Never zero-fill missing outcomes."""
    groups={True:[],False:[]}
    for item in db.execute("SELECT id,stage FROM ob_cases WHERE owner=? ORDER BY created DESC",(owner,)):
        key=item["id"]
        ref=projections(db,owner,key,1)
        if not ref:
            continue
        projection=ref[0]
        book=latest(db,owner,key)
        actual=book or {}
        metrics=actual.get("metrics",{})
        rows=groups[bool(projection["demo"] or actual.get("demo"))]
        current={"id":key,"projected_aed":projection["original"]["gross_aed"],
                 "comparison_basis":projection["original"].get("comparison_basis","review"),
                 "comparison_date":projection["original"].get("comparison_date"),
                 "stage":item["stage"],"status":actual.get("status"),"label":actual.get("label"),
                 "pursued":bool(projection["seal_hash"] or projection["quote_hash"] or actual.get("evidence")
                     or item["stage"]=="WAITING_FOR_QUOTES"),"closed":bool(actual.get("closed")),
                 "human_review":bool(actual.get("touch") or item["stage"] in {"ESCALATED","DOCUMENT_HOLD"}),
                 "duration_hours":actual.get("duration_hours") if actual.get("closed") else None,
                 "book":actual.get("digest"),"projection":projection["digest"],
                 "metrics":{k:metrics.get(k) for k in calc.LABELS},
                 "converted":bool(actual.get("closed") and (metrics.get("documented_duty_reduction_aed") or 0)>0)}
        rows.append(current)
    summary=[]
    for demo,rows in groups.items():
        if not rows:
            continue
        closed=[r for r in rows if r["closed"]]
        def avg(vals):
            return round(sum(vals)/len(vals),2) if vals else None
        summary.append({"demo":demo,"rows":rows,"count":len(rows),
            "forecasted":sum(x["projected_aed"] is not None for x in rows),
            "pursued":sum(x["pursued"] for x in rows),"converted":sum(x["converted"] for x in rows),
            "closed":len(closed),"outstanding":len(rows)-len(closed),
            "human_review":sum(x["human_review"] for x in rows),"projected_aed":_sum(rows,"projected_aed"),
            "mean_hours":avg([x["duration_hours"] for x in closed]),
            "mean_absolute_error_aed":avg([abs(x["metrics"]["duty_variance_aed"]) for x in closed
                                          if x["metrics"]["duty_variance_aed"] is not None]),
            "confirmed_totals":{key:_sum(closed,key,outcome=True) for key in calc.LABELS}})
    return summary


def _book_index(db,owner,key):
    return [{"version":r["version"],"created":r["created"],"digest":r["digest"],
             "label":json.loads(r["body"])["label"]} for r in db.execute(
             "SELECT * FROM ob_books WHERE owner=? AND case_id=? ORDER BY version DESC",(owner,key))]


def view(tab,*,owner,case,passports,day):
    from cepa import outcome_lab
    with transaction() as db:
        current=bool(case and case.get("review_basis") == "current_materials")
        shared={"catalog":ev.catalog(current=current),"metrics":calc.LABELS,"stages":calc.STAGES,"impact":impact(db,owner),
                "current_materials":current}
        if not case:
            return shared
        key=case["case_id"]
        book=latest(db,owner,key)
        held=bool(book and book.get("integrity")=="held")
        docs=[] if held else _docs(db,owner,key)
        history=projections(db,owner,key)
        ref=history[0] if history else {"original":original(case),"supply":outcome_lots.purchase_basis(case)}
        if not book:
            book=calc.calculate(case,ref,docs)
        demo=bool(book.get("demo") or simulated(owner,case))
        allowed=outcome_lab.permitted(db,owner,case)
        rows=db.execute("""SELECT id,kind,expires,revoked,received FROM ob_integrations WHERE owner=?
                           AND case_id=? ORDER BY rowid DESC LIMIT 15""",(owner,key))
        grants=[{**dict(x),"live":x["expires"]>time.time() and not x["revoked"] and not x["received"]} for x in rows]
        return {**shared,"forecast":ref,"forecasts":history,"demo":demo,"receipts":docs,"book":book,
                "measure_sources":outcome_chat.provenance(book, ref),
                "versions":[] if held else _book_index(db,owner,key),"links":grants,
                "can_sample":allowed and not docs and not held,
                "clock_days":max(0,(date.fromisoformat(case["ship_by"])+timedelta(days=5)-day).days) if allowed else 0,
                "can_correct":allowed and len(docs)==13 and all(x["origin"]=="exercise" for x in docs),
                "passport":next((p["sku"] for p in passports if any(k["case_id"]==key for k in p["cases"])),None)}


class Grant(ev.Strict):
    kind:str
    hours:int=Field(ge=1,le=24)
    confirm:bool


def command(tab,action,payload,*,owner,case,passports,day):
    if not case:
        raise ValueError("Choose a shipment for this outcome.")
    key=case["case_id"]
    with transaction(write=True) as db:
        if action=="revoke" and payload.get("confirm") is True:
            result=db.execute("UPDATE ob_integrations SET revoked=1 WHERE owner=? AND case_id=? AND id=?",
                              (owner,key,payload.get("id")))
            if not result.rowcount:
                raise KeyError("Unknown grant.")
            return {"revoked":True}
        if case.get("conversation",{}).get("paused") and action not in {"withdraw","dispute"}:
            raise PermissionGateError("Resume the shipment to act on new evidence.")
        if action=="grant":
            req=Grant.model_validate(payload)
            if not req.confirm:
                raise PermissionGateError("Confirm the scope and lifetime of the import.")
            ev.role(req.kind)
            if db.execute("""SELECT COUNT(*) FROM ob_integrations WHERE owner=? AND case_id=? AND expires>unixepoch()
                             AND received IS NULL AND revoked=0""",(owner,key)).fetchone()[0]>=8:
                raise ValueError("Revoke an outstanding grant first.")
            token=secrets.token_urlsafe(32)
            grant=storage.identity("IG")
            expiry=min(int(time.time())+req.hours*3600,storage.workspace(db,owner)["expires"])
            db.execute("INSERT INTO ob_integrations(owner,case_id,id,token_digest,kind,expires) VALUES(?,?,?,?,?,?)",
                       (owner,key,grant,owner_digest("filing:"+token),req.kind,expiry))
            storage.record(db,owner,"evidence_permission",{"id":grant,"kind":req.kind,"expires":expiry},case_id=key)
            return {"id":grant,"token":token,"expires":expiry,"sensitive":True}
        if action in {"confirm","dispute","withdraw"}:
            book=decide(db,owner,case,action,payload,day)
        elif action in {"exercise","correction"} and payload.get("confirm") is True:
            from cepa import outcome_lab
            book=outcome_lab.load(db,owner,case,adjust=action=="correction")
        else:
            raise ValueError("Choose a supported evidence action.")
        return {k:book[k] for k in ["status","label","version","digest"]}


def _kind(text):
    label=ev.clean(text).strip(" .،?:-")
    options={
        "payment":("duty receipt","customs receipt","payment receipt","duty payment","إيصال الرسم","إيصال الدفع","إيصال الجمارك"),
        "assessment":("customs decision","duty assessment","التقييم الجمركي","قرار الجمارك"),
        "rejection":("rejection","claim refused","رفض التفضيل","رفض الطلب"),
        "invoice":("commercial invoice","final invoice","الفاتورة النهائية"),
        "supplier":("supplier invoice","فاتورة المورد"),
        "production":("materials","production ledger","cost ledger","material purchases","دفتر الإنتاج","مشتريات المواد","تكلفة الإنتاج"),
        "baseline":("alternative","alternative bill","البديل التجاري","القائمة البديلة"),
        "freight":("freight invoice","transport invoice","تكاليف الشحن"),
        "import":("import declaration","البيان الجمركي"),
        "export":("export declaration","إقرار التصدير"),
        "broker":("broker statement","بيان المخلص"),
        "adjustment":("corrected assessment","تصحيح جمركي"),
    }
    return next((k for k in ev.KINDS if label in {k,*(ev.clean(x) for x in ev.KINDS[k]),*options.get(k,())}),None)


def _requested(text):
    """Separate the parties and the two duty comparators, including negative outcomes."""
    question=ev.clean(text)
    has=lambda token:bool(re.search(token,question))
    if field := outcome_chat.milestones(question):
        return field
    if outcome_chat._ORDINARY.search(question):
        return "ordinary_aed"
    if has(r"commercial alternative|البديل التجاري") and has(r"duty|duties|الرسوم|الرسم"):
        return "commercial_duty_difference_aed"
    if has(r"lead time|delivery days|delivery time|يوم.{0,12}التوريد|مدة التوريد"):
        return "lead_days"
    if has(r"(?:invoice|price).{0,12}settled|settled price|السعر المسدد"):
        return "settled_aed"
    if has(r"(?:material|materials) (?:costs?|purchases?|spend)|(?:تكلفة|تكاليف|مشتريات) المواد"):
        local = has(r"uae|local|domestic|محلي|الامارات")
        if has(r"more|extra|add|change|اضاف|فرق|تغير"):
            return "additional_uae_procurement_aed" if local else "additional_sourcing_aed"
        return "uae_materials_aed" if local else "materials_aed"
    if has(r"(?:production|manufacturing) costs?|تكاليف (?:الانتاج|التصنيع)"):
        return "production_aed"
    if has(r"reduction in duty|duty (?:reduction|savings?)|saved.{0,10}duty|خفض الرسم"):
        return "documented_duty_reduction_aed"
    if has(r"\b(?:assessed|assessment)\b|المقدرة|الرسم المقدر|المقيّم"):
        return "assessed_value_aed" if has(r"value|قيمة") else "assessed_aed"
    if has(r"\b(?:paid|pay|payment)\b|المدفوع|دفعنا|سددنا"):
        if has(r"duty|duties|customs|جمرك|جمارك|الرسوم|الرسم|المسددة"):
            return "paid_aed"
        if has(r"supplier|مورد"):
            return "supplier_aed"
    if has(r"declared|customs value|القيمة الجمركية|المصرح"):
        return "declared_aed"
    if has(r"ordinary|without preference|بدون التفضيل"):
        return "ordinary_aed"
    if has(r"\b(?:landed|delivered) cost\b|تكلفة الوصول"):
        return "buyer_landed_aed"
    if has(r"\b(?:combined|joint|together|both)\b|المشترك|معا"):
        return "net_combined_aed"
    if has(r"\b(?:buyer|importer|customer|client)\b|مشتري|مستورد|العميل"):
        return "importer_delta_aed"
    if outcome_chat._EARNINGS.search(question) or has(r"\b(?:margin|exporter|seller|profit)\b|هامش|مصدّر|المصدر|الربح"):
        if has(r"improv|change|difference|gain|extra|more|increas|lost|declin|تحسن|تغير|فرق|زيادة"):
            return "exporter_delta_aed"
        return "actual_exporter_margin_aed"
    if has(r"local|uae|المحلية|الامارات|الإمارات"):
        return "additional_uae_procurement_aed" if has(r"more|add|change|إضاف|اضاف|فرق") else "uae_spend_aed"
    if has(r"sourc|supplier|توري|المورد"):
        return "additional_sourcing_aed" if has(r"more|extra|add|change|إضاف|اضاف|فرق") else "supplier_aed"
    if has(r"freight|insurance|الشحن الفعلي|التأمين|التامين"):
        return "insurance_aed" if has(r"insurance|التأمين|التامين") else "freight_aed"
    if has(r"commercial alternative|البديل التجاري"):
        return "commercial_duty_difference_aed"
    return None


def chat(conv,e,day):
    """Accept a caption as routing only. Source verification always requires a separate decision."""
    text=e.body.strip()
    if e.file and not e.voice:
        caption=re.fullmatch(r"(?:outcome|actuals?|post[- ]shipment|نتيجة الشحنة|النتيجة|تسوية)\s*[:\-]?\s*(.*)",text,re.I)
        label = caption[1] if caption else text
        kind = _kind(label) or outcome_chat.caption(label)
        if kind == "unclear" and (caption or conv.c and conv.c.get("has_pack")):
            outcome_chat.clarify(conv)
            return True
        if not caption and (not conv.c or not kind or not conv.c.get("has_pack")):
            return False
        if not conv.c or not kind or not e.pages:
            conv.say("Open the shipment and add a readable file with “Outcome payment” or “Outcome assessment”.",
                     "افتح الشحنة وأرفق ملفاً مقروءاً بعنوان «النتيجة إيصال الرسم» أو «النتيجة التقييم الجمركي».",
                     tool="collect_actuals")
            return True
        if conv.mode=="cloud" and not conv.deliver:
            return False
        info=ingest(conv.db,conv.owner,conv.c,kind,e.file,e.filename,e.pages,origin="whatsapp")
        ref=info["id"][-6:]
        status=ev.KINDS[kind]
        repeat=bool(info.get("duplicate"))
        from cepa.outcome_status import issue
        item = document(conv.db, conv.owner, conv.key, info["id"], with_pages=False)
        conflict = issue(item) if item["status"] in {"pending", "confirmed", "disputed"} else None
        if conflict:
            label = "Already filed. " if repeat else "Held for review. "
            label_ar = "مسجل مسبقًا. " if repeat else "معلّق للمراجعة. "
            conv.say(label + conflict["text"][0] + " No amount credited. Check the original in Actual results.",
                     label_ar + conflict["text"][1] + " لم يُحتسب مبلغ. راجع الأصل في النتائج الفعلية.",
                     tool="collect_actuals", source=info["id"])
            return True
        conv.say((f"{ref} · Already filed. No second entry." if repeat else
                 f"{ref} · {status[0]} held for checking. Open Actual results and confirm its source lines. No amount was credited."),
                 (f"{ref} · مسجل مسبقاً، لا تكرار." if repeat else
                 f"{ref} · {status[1]} بانتظار المراجعة. افتح النتائج الفعلية وأكد الأسطر. لم أحتسب أي وفر."),
                 tool="collect_actuals",source=info["id"])
        return True
    selected = outcome_chat.select(conv, text, _requested)
    if selected is None:
        return False
    if not conv.c:
        conv.say("Open the shipment to compare forecasts with customs evidence.",
                 "افتح الشحنة لمقارنة التوقعات بالأدلة الجمركية.", tool="outcome_summary")
        return True
    relative = outcome_chat.relative(text)
    if relative and conv.db.execute(
        "SELECT 1 FROM ob_books WHERE owner=? AND case_id<>? LIMIT 1", (conv.owner, conv.key)
    ).fetchone():
        conv.say("You have several shipment records. Open the one you mean and ask about this shipment.",
                 "لديك عدة سجلات شحن. افتح الملف المقصود واسأل عن هذه الشحنة.",
                 tool="outcome_summary", read_only=True)
        return True
    book = latest(conv.db, conv.owner, conv.key)
    mark = bool(simulated(conv.owner, conv.c) or book and book["demo"])
    history = projections(conv.db, conv.owner, conv.key, 1)
    en, ar = outcome_chat.answer(book, selected, simulation=mark, forecast=history[0] if history else None)
    if relative and book:
        ref = conv.c["shipment"]["shipment_id"]
        en, ar = f"Open shipment {ref} · {en}", f"الشحنة المفتوحة {ref} · {ar}"
    conv.say(en, ar, tool="outcome_summary", read_only=True, measures=selected)
    return True


def remind(db,owner,day):
    """One request per reached milestone, never a daily nag or an assumption that the cargo left."""
    from cepa import channel_store,product_watch,paired,product_permissions
    from cepa.schedules import DUBAI
    prefs=product_watch.prefs(db,owner)
    when=business_clock.now(owner).astimezone(DUBAI).replace(microsecond=0)
    if (not prefs["chat"] or not prefs["enabled"] or prefs["min_priority"]>2
            or product_watch.is_quiet(when,prefs)):
        return 0
    chat=db.execute("SELECT mode FROM ob_dialog WHERE owner=?",(owner,)).fetchone()
    if not chat:
        return 0
    remote=bool(paired.sender(db,owner))
    if chat["mode"]=="cloud" and not remote:
        return 0
    count=0
    for row in db.execute("""SELECT id FROM ob_cases WHERE owner=? AND stage='PACK_GENERATED'
                          ORDER BY updated DESC""",(owner,)).fetchall():
        key=row["id"]
        case=get_case(key,owner=owner)
        if case.get("conversation",{}).get("paused") or not product_permissions.linked_enabled(db,owner,key):
            continue
        book=latest(db,owner,key)
        if book and (book["closed"] or book["issues"] or book["pending"]):
            continue
        delta=(day-date.fromisoformat(case["ship_by"])).days
        if delta<0:
            continue
        if book and book["metrics"]["assessed_aed"] is not None:
            name="settlement"
            en="Please add the final net duty receipt, comparable broker statement and commercial settlement if available."
            ar="أرفق إيصال الرسم الصافي وبيان المخلّص المقارن والتسوية التجارية النهائية إن توفرت."
        elif delta>=5:
            name="customs"
            en="If the shipment cleared, attach the declaration and decision with “Outcome import” and “Outcome assessment”. Include any rejection."
            ar="إذا تم التخليص فأرفق البيان والقرار بعنوان «النتيجة بيان الاستيراد» و«النتيجة التقييم الجمركي»، بما في ذلك أي رفض."
        else:
            name="departure"
            en="Dispatch was planned for today or earlier. If it left, attach the export declaration with “Outcome export” and the final invoice with “Outcome invoice”."
            ar="كان الشحن مقرراً اليوم أو قبل ذلك. إذا أُرسلت الشحنة فأرفق «النتيجة إقرار التصدير» و«النتيجة الفاتورة النهائية»."
        if not db.execute("INSERT OR IGNORE INTO ob_followup VALUES (?,?,?,?)",(owner,key,name,_now())).rowcount:
            continue
        channel_store.record(db,owner,key,"agent",{"en":en,"ar":ar,"shipment":key[-8:],
                             "tool":"outcome_alert","source":case["seal_hash"][:12],"revision":case["revision"]},deliver=remote)
        storage.record(db,owner,"evidence_request",{"name":name,"reason":[en,ar],"tool":"outcome_alert",
                       "evidence":case["seal_hash"]},case_id=key)
        count+=1
        if count>=3:
            break
    return count
