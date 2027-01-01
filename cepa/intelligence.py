"""Owner-facing consent, exact manufacturing compatibility and optional introductions."""
from __future__ import annotations

import json
import re
import secrets
import time

from pydantic import BaseModel,ConfigDict,Field
from cepa import business_clock, industry_chat, industry_privacy as ip, ops_store as st, outcomes
from cepa.material_review import BASIS as BILL
from cepa.case_store import get_case, InvalidStateTransitionError, PermissionGateError, transaction


class Choice(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    source:str=Field(pattern=r"^[A-Fa-f0-9]{64}$")
    area:str=Field(min_length=3,max_length=30)
    confirmed:bool
    procurement:bool
    local_gap:bool
    invitations:bool
    consent:bool
    days:int=Field(ge=1,le=90)
    purpose:str
    receipt:str=Field(default="",max_length=64)


def _identity(db,owner):
    work=st.workspace(db,owner)
    if work and work["kind"]=="demo" and business_clock.demo(owner):
        return ip.namespace(owner,True),ip.credential("practice/"+owner)
    if not work or work["kind"]!="private" or not ip.allowed():
        return None,None
    enrolled=db.execute("SELECT entity FROM ob_enrolments WHERE owner=? AND expires>unixepoch()",(owner,)).fetchone()
    if enrolled:
        return ip.PUBLIC,enrolled[0]
    return None,None


def own(db,owner):
    return db.execute("""SELECT c.*,p.panel FROM ob_contributions c
        LEFT JOIN ob_panel_members p ON p.contribution=c.id WHERE c.owner=? AND NOT seed AND c.expires>unixepoch()""",
        (owner,)).fetchone()


def _compatible(material,spec,shipment,rule):
    codes=lambda code:re.sub(r"\D","",code or "")
    return (spec["label"].casefold().strip()==rule["label"].casefold() and spec["unit"]==rule["unit"]
            and codes(material["hs_code"])[:6]==rule["hs"] and material.get("category")==rule["category"]
            and codes(shipment["product_hs_code"]).startswith(rule["product"]))


def capsule(shipment,verdict,doc_audit,line_id,units,*,book=None):
    """Positive field allowlist. Calculated only from this version or its linked original lot."""
    material=next(l for l in shipment["bom_lines"] if l["line_id"]==line_id)
    foreign=bool(material.get("origin_country") and material["origin_country"]!="AE")
    blocked=foreign and any(s["line_id"]==line_id for plan in verdict["swap_plans"]
                            if plan["passes_all_rules"] for s in plan["swaps"])
    estimate=verdict["economics"].get("buyer_gross_aed")
    n=shipment.get("annual_shipments")
    if not n or n<=0 or not units or units<=0:
        raise ValueError("Confirm the annual runs and compatible component quantity first.")
    amount=round(n*units)
    if not 0<amount<=1_000_000_000:
        raise ValueError("Review annual volume before sharing.")
    metrics=(book or {}).get("metrics",{})
    # Only a settled, consistent customs record can enter the denominator.
    # Missing fields and truthy strings are not evidence of adverse outcomes.
    claimed,granted=metrics.get("claimed"),metrics.get("granted")
    documented=bool(book and book.get("closed") is True
                    and type(claimed) is bool and type(granted) is bool
                    and (not granted or claimed)
                    and metrics.get("additional_uae_procurement_aed") is not None
                    and metrics.get("documented_duty_reduction_aed") is not None)
    return {
        "corridor":shipment["destination_corridor"],
        "annual":amount,"frequency":"monthly" if n>=12 else "regular" if n>=4 else "seasonal",
        "blocked":blocked,"shortfall":verdict["status"]=="DOES_NOT_QUALIFY",
        "documents":not doc_audit["release_ready"],
        "origin_unknown":not material.get("origin_country") or not material["origin_verified"],
        "estimate":round(estimate) if estimate is not None and estimate>=0 else None,
        "documented":documented,
        "unrealised":documented and granted is False,
        "uae_change":round(metrics["additional_uae_procurement_aed"]) if documented else None,
        "relief":round(metrics["documented_duty_reduction_aed"]) if documented else None,
    }


def _demand_identity(product):
    """Private comparison only. A receipt, review note or description is not a change to demand."""
    ship={k:v for k,v in product["shipment"].items() if k!="assessment_date"}
    verdict=product["verdict"]
    return st.digest([ship,product["opportunity"],product["variant"],product["basis"],
                      product.get("seal"),product.get("supplier_id"),product["doc_audit"]["release_ready"],
                      verdict["status"],verdict["rulebook_sha256"],verdict["economics"].get("buyer_gross_aed"),
                      verdict["evidence"].get("national",{}).get("version")])


def _unchanged_since(db,owner,p):
    """Earliest consecutive edition with these material inputs. A reversion cannot revive old consent."""
    since=p["version"]
    stamp=_demand_identity(p)
    versions=db.execute("""SELECT version,data FROM ob_versions WHERE owner=? AND product=? AND version<?
                           ORDER BY version DESC""",(owner,p["id"],since))
    for row in versions:
        if row["version"]!=since-1 or _demand_identity(json.loads(row["data"]))!=stamp:
            break
        since=row["version"]
    return since


def _outcome_line(case):
    """A whole-bill amount identifies one component only when there is exactly one direct input."""
    if not case or case.get("review_basis")!=BILL:
        return (case or {}).get("target_line_id")
    lines=case["shipment"]["bom_lines"]
    if (len(lines)!=1 or lines[0].get("sub_bom") or lines[0].get("is_indirect_material")
            or lines[0].get("packaging_role")=="transport"):
        return None
    return lines[0]["line_id"]


def _matches_bill(case,book,frozen):
    """Recheck one original bill against its own signed review and frozen settlement."""
    from cepa.outcome_lots import purchase_basis
    approval=case.get("materials_review") or {}
    scope=book.get("materials_scope") or {}
    if (not case.get("seal_hash") or case["shipment"]!=case["original_shipment"]
            or not _outcome_line(case) or case.get("selected_supplier")
            or approval.get("mode")!="USER_ATTESTED" or approval.get("version")!=case["version"]
            or approval.get("bom_sha256")!=case["verdict"]["bom_sha256"]
            or not approval.get("evidence_sha256") or not approval.get("checked_on")
            or frozen.get("review_basis")!=BILL or frozen.get("line") or frozen.get("selection")
            or frozen.get("quote_hash") or not book.get("duty_supported") or not book.get("purchase_supported")
            or book.get("supplier_scope") or book.get("supplier_records") or book.get("supplier")
            or scope.get("mode")!=BILL or scope.get("missing_lines")!=[]):
        return False
    try:
        supply=purchase_basis(case)
    except ValueError:
        return False
    fields=("version","bom_sha256","evidence_sha256","checked_on")
    return (frozen.get("materials_review")=={k:approval[k] for k in fields}
            and frozen.get("supply")==supply and supply.get("basis")==BILL
            and scope.get("bill")==supply.get("bill") and scope.get("lines")==supply.get("material_lines"))


def _book(db,owner,case,demo):
    if not _outcome_line(case):
        return None
    key=case["case_id"]
    book=outcomes.latest(db,owner,key)
    if (not book or not book.get("closed") or book["case_id"]!=key or book["demo"]!=demo
            or book["seal_hash"]!=case.get("seal_hash")):
        return None
    saved=outcomes.projections(db,owner,key,1)
    if (not saved or saved[0]["digest"]!=book["projection"] or saved[0]["case_id"]!=key
            or saved[0]["line"]!=case.get("target_line_id") or saved[0]["seal_hash"]!=book["seal_hash"]):
        return None
    if case.get("review_basis")==BILL and not _matches_bill(case,book,saved[0]):
        return None
    return book


def _items(p,case,demo,book,*,linked=False):
    """Only compatible components, always from one lot's own assessment and receipts."""
    ship=p["shipment"]
    if demo!=bool(p["opportunity"].get("demo")) or not ship.get("annual_shipments"):
        return
    if not demo:
        if case is not None:
            from cepa.provenance import simulated_case
            if simulated_case(case):
                return
        elif (ship.get("scenario_kind")!="submitted" or p.get("basis")!="submitted"
              or ship.get("sourcing_mode")=="exercise"):
            # A detached what-if remains a planning case after an editorial change.
            return
    original=case["original_shipment"] if case else None
    outcome_line=_outcome_line(case)
    whole=bool(case and case.get("review_basis")==BILL)
    materials={b["line_id"]:b for b in original["bom_lines"]} if original else {}
    for material in ship["bom_lines"]:
        k=material["line_id"]
        spec=p["opportunity"]["components"].get(k)
        rule=ip.CAPABILITIES.get(spec["key"]) if spec else None
        if not rule or not _compatible(material,spec,ship,rule):
            continue
        prior=materials.get(k)
        attached=prior and _compatible(prior,spec,original,rule)
        if linked and (not attached or outcome_line!=k):
            continue
        if not demo and not attached and ship.get("scenario_kind")!="submitted":
            continue
        source=original if attached else ship
        verdict=case["initial_verdict"] if attached else p["verdict"]
        documents=case["doc_audit"] if attached else p["doc_audit"]
        actual=book if attached and outcome_line==k else None
        try:
            baseline=capsule(source,verdict,documents,k,spec["quantity"])
            recorded=capsule(source,verdict,documents,k,spec["quantity"],book=actual) if actual else None
        except ValueError:
            continue
        if recorded and not recorded["documented"]:
            recorded=actual=None
        yield {"product":p["id"],"version":p["version"],"component":spec["key"],
               "lot":case["case_id"] if attached else None,"line":k,"preview":baseline,
               **({"outcome_scope":"single_input_bill" if outcome_line==k else "bill_excluded"}
                  if whole and attached else {}),
               "reference":original["shipment_id"] if attached else None,
               "comparison_basis":verdict["economics"].get("comparison_basis","review"),
               "assumed_surcharge_pct":source.get("assumed_surcharge_pct"),
               "with_outcome":recorded,"basis":actual["digest"] if actual else None}


def options(db,owner,passports):
    result=[]
    demo=business_clock.demo(owner)
    for p in passports:
        if demo!=bool(p["opportunity"].get("demo")):
            continue
        since=_unchanged_since(db,owner,p)
        lots=[row for row in p["cases"] if since<=row["version"]<=p["version"]]
        source=next((row for row in lots if row["case_id"]==p["case_id"]),None)
        # Keep one product planning option per compatible component. Additional
        # choices require a checked, closed lot. They are alternatives, never a sum.
        for link in [source,*(row for row in lots if row!=source)]:
            linked=link!=source
            case=get_case(link["case_id"],owner=owner) if link else None
            book=_book(db,owner,case,demo)
            if linked and not book:
                continue
            for item in _items(p,case,demo,book,linked=linked):
                if linked and not item["with_outcome"]:
                    continue
                data={**item,"sku":p["sku"],"linked":linked,"lot_version":link["version"] if link else None}
                result.append({**data,"source":st.digest([p["digest"],data])})
    return result


def current_source(db,row,fields):
    """Verify the approved projection against immutable editions and the currently bound lot.

    Reconstruct only the consented field set. A receipts correction must not
    withdraw a plan that did not opt in to procurement evidence.
    """
    from cepa import passports
    from cepa.schedules import DUBAI
    owner,key=row["owner"],row["product"]
    demo=bool(row["exercise"])
    if not key or not row["version"] or demo!=business_clock.demo(owner):
        return False
    passports._check_chain(db,owner,key)
    day=business_clock.now(owner).astimezone(DUBAI).date().isoformat()
    active=db.execute("""SELECT version,data FROM ob_versions WHERE owner=? AND product=? AND effective<=?
                         ORDER BY version DESC LIMIT 1""",(owner,key,day)).fetchone()
    if not active or row["version"]>active["version"]:
        return False
    p={**json.loads(active["data"]),"id":key,"version":active["version"]}
    since=_unchanged_since(db,owner,p)
    if row["version"]<since:
        return False
    case=None
    if row["case_id"]:
        lot=db.execute("""SELECT pc.version,c.record FROM ob_product_cases pc JOIN ob_cases c
                          ON c.id=pc.case_id AND c.owner=pc.owner
                          WHERE pc.owner=? AND pc.product=? AND pc.case_id=?""",
                       (owner,key,row["case_id"])).fetchone()
        if not lot or not since<=lot["version"]<=p["version"]:
            return False
        case=json.loads(lot["record"])
        if case["case_id"]!=row["case_id"]:
            return False
    book=_book(db,owner,case,demo) if row["basis"] else None
    if row["basis"] and (not book or book["digest"]!=row["basis"]):
        return False
    for item in _items(p,case,demo,book):
        if (item["component"]!=row["component"] or item["lot"]!=row["case_id"]
                or item["basis"]!=row["basis"]):
            continue
        saved=item["with_outcome"] if row["basis"] else item["preview"]
        if saved and fields=={**saved,**{k:fields[k] for k in ("area","local_gap","confirmed")}}:
            return True
    return False


def _preview(owner,passports,db,choice):
    item=next((x for x in options(db,owner,passports) if x["source"]==choice.source),None)
    if not item or choice.area not in ip.AREAS or choice.purpose!=ip.PURPOSE:
        raise ValueError("Refresh the component and check the approved study purpose.")
    fields=item["with_outcome"] if choice.procurement else item["preview"]
    if not fields:
        raise ValueError("An exact reconciled transaction is needed to share realised sourcing.")
    fields={**fields,"confirmed":choice.confirmed,"area":choice.area,"local_gap":choice.local_gap}
    receipt=st.digest([choice.model_dump(exclude={"receipt","consent"}),fields,ip.PURPOSE])
    return item,fields,receipt


def _send(db,owner,passports,payload):
    req=Choice.model_validate(payload)
    item,fields,receipt=_preview(owner,passports,db,req)
    scope,company=_identity(db,owner)
    if not req.consent or not scope or not secrets.compare_digest(req.receipt.encode(),receipt.encode()):
        raise PermissionGateError("Confirm this exact, current field list in an enrolled workspace.")
    if own(db,owner):
        raise PermissionGateError("Only one active contribution per business. Withdraw before changing scope.")
    if db.execute("SELECT 1 FROM ob_cooldown WHERE receipt=? AND expires>unixepoch()",
                  (ip._lock(scope,company),)).fetchone():
        raise PermissionGateError("This organisation has already contributed to a protected release. New overlapping groups are blocked.")
    key=st.identity("ST")
    now=int(time.time())
    expiry=min(st.workspace(db,owner)["expires"],now+req.days*st.DAY)
    basis=item["basis"] if req.procurement else None
    db.execute("""INSERT INTO ob_contributions(id,namespace,entity,owner,case_id,product,version,scope,component,
             fields,checksum,basis,referrals,exercise,seed,expires,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)""",
             (key,scope,company,owner,item["lot"],item["product"],item["version"],ip.PURPOSE,item["component"],
              st.canonical(fields),st.digest(fields),basis,int(req.invitations),int(scope!=ip.PUBLIC),expiry,now))
    st.record(db,owner,"consent",{"action":"aggregate research","evidence":receipt,"expires":expiry,
          "purpose":ip.PURPOSE,"introductions":req.invitations,"realised":req.procurement},subject="research")
    ip.audit(db,scope,"exporter","eligible contribution approved",receipt)
    return {"id":key,"receipt":receipt,"expires":expiry}


def _requests(db,entry,*,protected=None):
    if not entry or not entry["referrals"] or not entry["panel"]:
        return []
    if not (ip.available_panel(db,entry["panel"]) if protected is None else protected):
        return []
    sources={x["id"]:x for x in ip.leads(entry["component"],bool(entry["exercise"]))}
    rows=db.execute("""SELECT d.*,i.approved,i.contact,i.mailbox FROM ob_discovery d
             JOIN ob_institution a ON a.id=d.subject AND a.expires>unixepoch() AND a.capacity='introductions'
             LEFT JOIN ob_introductions i ON i.discovery=d.id AND i.contribution=? AND i.expires>unixepoch()
             WHERE d.panel=? AND d.expires>unixepoch()""",(entry["id"],entry["panel"]))
    return [{**{k:r[k] for k in ("id","lead","expires","created","approved","contact","mailbox")},
             "supplier":sources[r["lead"]]} for r in rows if r["lead"] in sources]


def _answer(db,owner,payload):
    entry=own(db,owner)
    invitations=_requests(db,entry)
    match=next((v for v in invitations if v["id"]==payload.get("id")),None)
    if not match or payload.get("confirm") is not True:
        raise PermissionGateError("Choose one active supplier discovery request.")
    decision=payload.get("decision")
    if decision not in ("approve","decline","retract"):
        raise ValueError("Approve or decline the introduction.")
    contact,mailbox=None,None
    if decision=="approve":
        if entry["exercise"]:
            contact="Fictional · Sidr procurement"
            mailbox="procurement@sidr.example"
        else:
            contact=payload.get("contact")
            mailbox=payload.get("mailbox")
            if (not isinstance(contact,str) or not re.fullmatch(r"[\w .&-]{3,65}",contact)
                or not isinstance(mailbox,str) or len(mailbox)>120
                or not re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[a-zA-Z]{2,24}",mailbox)):
                raise ValueError("Use a business alias and a work mailbox.")
    db.execute("""INSERT INTO ob_introductions(discovery,contribution,approved,contact,mailbox,expires)
              VALUES(?,?,?,?,?,?) ON CONFLICT(discovery,contribution) DO UPDATE SET approved=excluded.approved,
              contact=excluded.contact,mailbox=excluded.mailbox,expires=excluded.expires""",
              (match["id"],entry["id"],int(decision=="approve"),contact,mailbox,match["expires"]))
    st.record(db,owner,"introduction",{"action":decision,"id":match["id"],"lead":match["lead"]},subject="research")
    ip.audit(db,entry["namespace"],"exporter","contact "+decision,match["id"])
    return {"saved":True,"sent":False}


def _disclosure(db,entry):
    """A contact release is active only while the approved panel and requesting role are valid."""
    if not entry:
        return None,[]
    trusted=ip.source_valid(db,entry)
    valid=bool(trusted and entry["panel"] and ip.available_panel(db,entry["panel"]))
    closed=bool(not entry["panel"] and db.execute(
        "SELECT 1 FROM ob_cooldown WHERE receipt=? AND expires>unixepoch()",
        (ip._lock(entry["namespace"],entry["entity"]),)).fetchone())
    invites=_requests(db,entry,protected=valid)
    return {
        "protected":valid,
        "held":not trusted or bool(entry["panel"] and not valid),
        "closed":closed,
        "pending":sum(q["approved"] is None for q in invites),
        "released":sum(bool(q["approved"] and q["mailbox"]) for q in invites),
    },invites


def view(tab,*,owner,case,passports,day):
    with transaction() as db:
        ns,entity=_identity(db,owner)
        demo=business_clock.demo(owner)
        w=st.workspace(db,owner)
        current=own(db,owner)
        visibility,invitations=_disclosure(db,current)
        row=None
        if current:
            row={k:current[k] for k in ["id","product","version","component","basis","expires","created","referrals","checksum"]}
            trusted=not visibility["held"]
            row.update(fields=json.loads(current["fields"]) if trusted else {},**visibility)
            if current["case_id"] and trusted:
                reference,basis=db.execute("""SELECT json_extract(record,'$.original_shipment.shipment_id'),
                    json_extract(record,'$.review_basis') FROM ob_cases WHERE owner=? AND id=?""",
                    (owner,current["case_id"])).fetchone()
                row["reference"]=reference
                if current["basis"] and basis==BILL:
                    row["outcome_scope"]="single_input_bill"
            if row["protected"]:
                report=db.execute("SELECT report,checksum FROM ob_panels WHERE id=? AND expires>unixepoch()",
                                  (current["panel"],)).fetchone()
                if report and st.digest(json.loads(report[0]))==report[1]:
                    group=json.loads(report[0])
                    row["group"]={k:group[k] for k in ["component","participants","modelled_units"]}
        roles=[dict(r) for r in db.execute("""SELECT id,capacity,expires FROM ob_institution
              WHERE exercise_owner=? AND expires>unixepoch() ORDER BY expires DESC""",(owner,))] if demo else []
        history=[{k:r[k] for k in ("seq","at","topic","digest")} for r in db.execute(
               "SELECT * FROM ob_history WHERE owner=? AND subject='research' ORDER BY seq DESC LIMIT 20",(owner,))]
        cooldown=bool(entity and db.execute("SELECT 1 FROM ob_cooldown WHERE receipt=? AND expires>unixepoch()",
                                  (ip._lock(ns,entity),)).fetchone())
        preview=options(db,owner,passports)
        return {"demo":demo,"private":w["kind"]=="private","enrolled":bool(ns),"available":demo or ip.allowed(),
                "term":ip.PURPOSE,"threshold":ip.K,"current":row,"invitations":invitations,"roles":roles,
                "capabilities":ip.CAPABILITIES,"areas":ip.AREAS,"history":history,"cooldown":cooldown,
                "options":preview,"frequencies":ip.FREQUENCIES,"signals":ip.CHALLENGES,
                "has_group":bool(ns and demo and db.execute("SELECT 1 FROM ob_panels WHERE namespace=?",(ns,)).fetchone())}


def remove(db,owner):
    entry=own(db,owner)
    if not entry:
        raise ValueError("There is no current consent to withdraw.")
    db.execute("DELETE FROM ob_contributions WHERE id=? AND owner=?",(entry["id"],owner))
    st.record(db,owner,"consent_withdrawn",{"action":"study participation ended"},subject="research")
    ip.audit(db,entry["namespace"],"exporter","contribution removed","")
    return {"deleted":True}


def command(tab,action,payload,*,owner,case,passports,day):
    with transaction(write=True) as db:
        if action=="preview":
            req=Choice.model_validate(payload)
            item,values,receipt=_preview(owner,passports,db,req)
            return {"fields":values,"component":item["component"],"receipt":receipt,
                    **({"outcome_scope":item["outcome_scope"]} if "outcome_scope" in item else {})}
        if action=="consent":
            return _send(db,owner,passports,payload)
        if action=="answer":
            return _answer(db,owner,payload)
        if payload.get("confirm") is not True:
            raise PermissionGateError("Confirm this exact action.")
        if action=="withdraw":
            return remove(db,owner)
        if action=="admit":
            value=payload.get("key")
            if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",value):
                raise PermissionGateError("Use an assigned admission.")
            ip.admit(db,owner,value)
            return {"joined":True}
        from cepa import studio, industry_lab
        studio.require(db,owner)
        if action=="create":
            return industry_lab.open_group(db,owner,day)
        if action=="role":
            return ip.authority(db,payload.get("role"),demo_owner=owner)
        if action=="close":
            revoked=db.execute("DELETE FROM ob_institution WHERE exercise_owner=? AND id=?",
                               (owner,payload.get("id"))).rowcount
            if not revoked:
                raise KeyError("Unknown role.")
            ip.audit(db,ip.namespace(owner,True),"operator","role closed",payload["id"])
            return {"revoked":True}
        raise ValueError("Unknown research action.")


def privacy_turn(conv, e):
    """Handle dedicated research permissions before the unrelated shipment gates."""
    return chat(conv, e, record=True)


def chat(conv,e,*,record=False):
    if e.action or e.problem or e.forwarded or e.file is not None:
        return False
    intent = industry_chat.intent(e.body)
    if not intent:
        return False
    if record:
        from cepa import channel_store
        channel_store.record(conv.db, conv.owner, conv.key, "exporter", e.display())
    row = own(conv.db,conv.owner)
    if not row:
        words = (
            "You have no active contribution to this study. Use Shared demand to review the fields and purpose first.",
            "ليست لديك مساهمة نشطة في الدراسة. راجع الحقول والغرض أولاً في «الطلب المشترك».",
        )
    elif intent=="withdraw" and e.user_command:
        remove(conv.db,conv.owner)
        conv.say(
            "I withdrew your contribution and removed access to its introductions. A coordinator may have kept "
            "previously shared details. Your shipment and supplier permissions are unchanged.",
            "سحبت مساهمتك وألغيت الوصول إلى بيانات التعارف المرتبطة بها. ربما احتفظ منسّق ببيانات شاركتها سابقاً. "
            "لم تتغير شحنتك ولا أذونات المورّدين.",
            tool="privacy",
        )
        return True
    else:
        status,_ = _disclosure(conv.db,row)
        if status["closed"] or status["held"]:
            words = (
                ("The research group has closed." if status["closed"] else "Research sharing is on hold.")
                + " Neither researchers nor coordinators can access this contribution now. "
                "Type “Withdraw research consent” to remove it.",
                ("أُغلقت مجموعة البحث." if status["closed"] else "مشاركة البحث معلّقة.")
                + " لا يمكن للباحثين أو المنسقين الوصول إلى هذه المساهمة حالياً. اكتب «اسحب موافقة الدراسة» لحذفها.",
            )
        else:
            words = industry_chat.summary(row["component"], protected=status["protected"],
                                           referrals=row["referrals"], pending=status["pending"],
                                           released=status["released"])
    conv.say(*words,tool="privacy",read_only=True)
    return True
