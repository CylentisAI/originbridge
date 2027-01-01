"""Immutable, effective-dated product records linked to multiple shipment decisions."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import Field

from cepa.duration_text import days_ar, days_en
from cepa import business_clock, lot_facts, product_renewal, supply_lots, ops_store as storage
from cepa.models import ShipmentInput, SourceInput, OperationType
from cepa.schedules import as_of_today, calendar_day

SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_products (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    id TEXT NOT NULL, sku TEXT NOT NULL, monitored INTEGER NOT NULL DEFAULT 1,
    last_check TEXT, PRIMARY KEY(owner,id), UNIQUE(owner,sku)
);
CREATE TABLE IF NOT EXISTS ob_versions (
    owner TEXT NOT NULL, product TEXT NOT NULL, version INTEGER NOT NULL, effective TEXT NOT NULL,
    recorded TEXT NOT NULL, previous TEXT NOT NULL, digest TEXT NOT NULL, data TEXT NOT NULL,
    PRIMARY KEY(owner,product,version),
    FOREIGN KEY(owner,product) REFERENCES ob_products(owner,id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_product_cases (
    owner TEXT NOT NULL, product TEXT NOT NULL, version INTEGER NOT NULL,
    case_id TEXT UNIQUE NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    PRIMARY KEY(owner,product,case_id),
    FOREIGN KEY(owner,product,version) REFERENCES ob_versions(owner,product,version) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_observations (
    owner TEXT NOT NULL, product TEXT NOT NULL, version INTEGER NOT NULL, seq INTEGER PRIMARY KEY,
    effect TEXT NOT NULL, recorded TEXT NOT NULL, source TEXT NOT NULL, digest TEXT NOT NULL, data TEXT NOT NULL,
    FOREIGN KEY(owner,product,version) REFERENCES ob_versions(owner,product,version) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_alerts (
    owner TEXT NOT NULL, product TEXT NOT NULL, fingerprint TEXT NOT NULL, id TEXT NOT NULL,
    priority INTEGER NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL, notice TEXT NOT NULL,
    next_run TEXT, sent TEXT, PRIMARY KEY(owner,product,fingerprint), UNIQUE(owner,id),
    FOREIGN KEY(owner,product) REFERENCES ob_products(owner,id) ON DELETE CASCADE
);
CREATE TRIGGER IF NOT EXISTS ob_linked_lot AFTER INSERT ON ob_product_cases BEGIN
    UPDATE ob_products SET last_check=NULL WHERE owner=NEW.owner AND id=NEW.product;
    UPDATE ob_workspace SET next_watch=0 WHERE owner=NEW.owner;
END;
CREATE TRIGGER IF NOT EXISTS ob_lot_revised AFTER UPDATE OF record ON ob_cases BEGIN
    UPDATE ob_products SET last_check=NULL WHERE owner=NEW.owner
        AND id=(SELECT product FROM ob_product_cases WHERE owner=NEW.owner AND case_id=NEW.id);
END;
""" + lot_facts.SCHEMA + product_renewal.SCHEMA


def current(db, owner, day):
    rows = db.execute("""SELECT p.*,v.version,v.effective,v.data,v.digest FROM ob_products p
                        JOIN ob_versions v ON v.owner=p.owner AND v.product=p.id WHERE p.owner=?
                        AND v.version=(SELECT MAX(x.version) FROM ob_versions x WHERE x.owner=p.owner
                            AND x.product=p.id AND x.effective<=?) ORDER BY p.sku""",(owner,day.isoformat()))
    return [project(db,row,day) for row in rows]


class Specification(SourceInput):
    key: str = Field(min_length=2,max_length=52,pattern=r"^[A-Z0-9_/-]+$")
    label: str = Field(min_length=3,max_length=160)
    unit: Literal["each","kg","m","litre","tonne"]
    quantity: float = Field(gt=0, le=1_000_000_000)


class NewProduct(SourceInput):
    sku: str = Field(min_length=2,max_length=60,pattern=r"^[A-Za-z0-9._/-]+$")
    variant: str = Field(default="",max_length=120)
    description: str = Field(default="",max_length=600)
    monitor: bool = True
    confirmed: bool
    components: dict[str,Specification] = Field(default_factory=dict,max_length=60)


class Revision(SourceInput):
    product: str
    version: int = Field(ge=1)
    effective: str
    reason: str = Field(min_length=4,max_length=320)
    confirmed: bool
    variant: str = Field(max_length=120)
    description: str = Field(max_length=600)
    components: dict[str,Specification] = Field(default_factory=dict,max_length=60)
    shipment: ShipmentInput


class NewShipment(SourceInput):
    product: str
    version: int = Field(ge=1)
    due: str
    shipment_id: str = Field(min_length=3,max_length=96,pattern=r"^[A-Za-z0-9./_-]+$")
    confirmed: bool
    market: str = Field(max_length=24)
    hs: str = Field(max_length=24)
    expected_import_date: str | None = None
    import_country: str | None = Field(default=None,pattern="^[A-Z]{2}$")
    parts_heading: Literal["same_heading","otherwise"] | None = None
    facts: lot_facts.Confirmation | None = None


_EAEU = {"KZ","AM","BY","KG","RU"}


def _new_origin_scope(old,market,member):
    return (market != old["destination_corridor"] or
            market == "UAE-EAEU" and member != old.get("import_country"))


def _reference(text):
    return " ".join(unicodedata.normalize("NFKC",text or "").split()).casefold()


def _validate_components(items, shipment):
    if not set(items).issubset({line.line_id for line in shipment.bom_lines}):
        raise ValueError("Match each component to a material in this version.")
    by_key={}
    for line,spec in items.items():
        if spec.key in by_key and by_key[spec.key]!=(spec.label,spec.unit):
            raise ValueError("One component key may only refer to one specification and unit.")
        by_key[spec.key]=(spec.label,spec.unit)
    return {k:s.model_dump() for k,s in items.items()}


def _row(db,owner,product,version=None):
    query="""SELECT p.*,v.version,v.recorded,v.effective,v.data,v.digest,v.previous FROM ob_products p
             JOIN ob_versions v ON v.owner=p.owner AND v.product=p.id WHERE p.owner=? AND p.id=?"""
    args=[owner,product]
    if version is not None:
        if type(version) is not int or version<1:
            raise ValueError("Select a product version.")
        query+=" AND v.version=?"
        args.append(version)
    row=db.execute(query+" ORDER BY v.version DESC LIMIT 1",args).fetchone()
    if not row:
        raise KeyError("Unknown product or version.")
    return row


def _record_digest(owner,product,version,effective,recorded,previous,content):
    return storage.digest([owner,product,version,effective,recorded,previous,content])


def _check_chain(db,owner,product):
    previous=""
    for i,r in enumerate(db.execute("SELECT * FROM ob_versions WHERE owner=? AND product=? ORDER BY version",
                                    (owner,product)),1):
        if (r["previous"]!=previous or r["version"]!=i or
                r["digest"]!=_record_digest(owner,product,i,r["effective"],r["recorded"],previous,json.loads(r["data"]))):
            raise ValueError("Product history failed its integrity check. Stop and restore a trusted copy.")
        previous=r["digest"]
    return previous


def changes(left,right,prefix=""):
    """Return the complete field history, comparing keyed collections by identity."""
    if left==right:
        return []
    if isinstance(left,list) and isinstance(right,list):
        for attr in ("line_id","doc_id","supplier_id"):
            if all(isinstance(x,dict) and attr in x for x in left+right):
                a,b=({x[attr]:x for x in group} for group in (left,right))
                if len(a)==len(left) and len(b)==len(right):
                    return changes(a,b,prefix)
    if isinstance(left,dict) and isinstance(right,dict):
        return [diff for key in sorted(left.keys()|right.keys())
                for diff in changes(left.get(key), right.get(key), f"{prefix}.{key}" if prefix else key)]
    return [{"field":prefix,"before":left,"after":right}]


def _compare_fields(snapshot):
    verdict=snapshot["verdict"]
    return {k:snapshot[k] for k in ("variant","description","shipment","opportunity")} | {
        "status":verdict["status"],"rulebook":verdict["rulebook_sha256"],
        "schedule":verdict["evidence"].get("national",{}).get("version"),
        "sourcing":snapshot.get("supply") or snapshot.get("supplier_id"), "reviewed_pack":snapshot.get("seal"),
        "review":snapshot.get("review"), "outcome":snapshot.get("outcome")}


def _compare(before,after):
    return changes(_compare_fields(before),_compare_fields(after))


def _summary(row,body):
    s,v=body["shipment"],body["verdict"]
    return {"version":row["version"],"recorded":row["recorded"],"effective":row["effective"],"digest":row["digest"],
            "status":v["status"],"rvc":v["best_rvc_pct"],"required":v["best_rvc_required_pct"],
            "method":v["best_rvc_method"],"reason":body["reason"],"case_id":body.get("case_id"),
            "market":s["destination_corridor"],"hs":s["product_hs_code"],"rule":v["psr_rule_code"],
            "schedule":v["evidence"].get("national",{}).get("version",v["evidence"].get("version")),
            "supplier_id":body.get("supplier_id"),
            "supplier_ids":(body.get("supply") or {}).get("supplier_ids") or ([body["supplier_id"]] if body.get("supplier_id") else []),
            "outcome":body.get("outcome"),"seal":body.get("seal")}


def _history(db,owner,product):
    _check_chain(db,owner,product)
    return [_summary(r,json.loads(r["data"])) for r in db.execute(
        "SELECT * FROM ob_versions WHERE owner=? AND product=? ORDER BY version DESC",(owner,product))]


def project(db,row,day):
    owner,product=row["owner"],row["id"]
    history=_history(db,owner,product)
    body=json.loads(row["data"])
    links=[dict(r) for r in db.execute("""SELECT pc.case_id,pc.version,c.stage,c.created,
        json_extract(c.record,'$.shipment.shipment_id') AS shipment_id,
        json_extract(c.record,'$.shipment.destination_corridor') AS market,
        json_extract(c.record,'$.shipment.product_hs_code') AS hs,
        json_extract(c.record,'$.seal_hash') AS seal,
        json_extract(c.record,'$.selected_supplier_id') AS routing_id,
        json_extract(c.record,'$.target_line_id') AS target_line_id,
        CASE WHEN json_extract(c.record,'$.seal_hash') IS NOT NULL
          THEN json_extract(c.record,'$.latest_quote') END AS quote
        FROM ob_product_cases pc
        JOIN ob_cases c ON pc.case_id=c.id AND c.owner=pc.owner WHERE pc.owner=? AND pc.product=? ORDER BY c.created DESC""",
        (owner,product))]
    # Project each linked lot from its current checked result. This includes
    # outcomes recorded before the passport was made and after a BOM revision.
    # A historical capsule never acts as a fallback for a disputed receipt.
    from cepa import outcomes as ledger
    outcomes={}
    citations=lot_facts.records(db,owner,product)
    # A reviewer question belongs to the shipment. Keep the product snapshot
    # frozen and show its current disposition alongside that shipment.
    reviewed = {row[0] for row in db.execute(
        """SELECT DISTINCT i.case_id FROM ob_review_issues i JOIN ob_product_cases p
              ON i.owner=p.owner AND i.case_id=p.case_id WHERE i.owner=? AND p.product=?""",
        (owner, product),
    )}
    for link in links:
        key=link["case_id"]
        link["review"] = _review(owner, key) if key in reviewed else []
        if key == body.get("case_id"):
            body["review"] = link["review"]
        quote=link.pop("quote")
        order=supply_lots.signed({"seal_hash":link["seal"],"selected_supplier_id":link.pop("routing_id"),
                                  "target_line_id":link.pop("target_line_id"),"latest_quote":json.loads(quote) if quote else {}})
        link["supplier_ids"]=order.get("supplier_ids",[])
        link["supplier_id"]=supply_lots.singleton(link["supplier_ids"])
        # Pre-split snapshots can be enriched only from the same signed edition.
        if link["seal"]:
            if not body.get("supply") and key==body.get("case_id") and body.get("seal")==link["seal"]:
                body.update(supply=order,supplier_id=link["supplier_id"])
            for h in history:
                if key==h["case_id"] and h["seal"]==link["seal"]:
                    h.update(supplier_ids=link["supplier_ids"],supplier_id=link["supplier_id"])
        if key in citations:
            link["facts"]=citations[key]
        result=ledger.latest(db,owner,key)
        if result:
            outcomes[key]={**ledger.capsule(result),"product_version":link["version"],
                           "shipment_id":link["shipment_id"],"market":link["market"],"hs":link["hs"],
                           "supplier_id":(result.get("supplier") or {}).get("supplier_id")}
    if body.get("outcome"):
        body["outcome"]=outcomes.get(body["outcome"]["case_id"])
    for h in history:
        if h["outcome"]:
            match=outcomes.get(h["outcome"]["case_id"])
            h["outcome_current"]=bool(match and match["book"]==h["outcome"]["book"] and match["status"]==h["outcome"]["status"])
            if not h["outcome_current"]:
                h["outcome"]={k:h["outcome"][k] for k in ("case_id","version","book")}
    risks=[json.loads(r[0]) for r in db.execute("""SELECT notice FROM ob_alerts WHERE owner=? AND product=?
                     AND status IN ('queued','sent') ORDER BY priority DESC,created DESC""",(owner,product))]
    latest=history[0]["version"]
    return {**body,"id":product,"sku":row["sku"],"version":row["version"],"latest":latest,
            "digest":row["digest"],"effective_on":row["effective"],"monitored":bool(row["monitored"]),
            "renewals":product_renewal.archives(db,owner,product),
            "risks":risks if row["monitored"] else [],"history":history,"cases":links,"outcomes":list(outcomes.values()),
            "suppliers":list(dict.fromkeys(sid for h in [*history,*links] for sid in h["supplier_ids"]))}


def _archive(db,owner,product,effective,body,*,base):
    from cepa.case_store import utc_now, InvalidStateTransitionError
    prev=_check_chain(db,owner,product)
    if prev:
        head=_row(db,owner,product)
        if head["version"]!=base:
            raise InvalidStateTransitionError("Version changed. Review the latest product first.")
        if effective.isoformat()<head["effective"]:
            raise ValueError("Effective dates cannot go backwards. Record a correction today.")
        if not _compare(json.loads(head["data"]),body):
            raise ValueError("No change to the product, evidence, assessment or outcome.")
    elif base:
        raise InvalidStateTransitionError("Start from the current saved product.")
    if base>=250:
        raise ValueError("Archive this product before adding more than 250 versions.")
    body["name"]=body["shipment"]["product_name"]
    size=len(storage.canonical(body).encode())
    if size>1_300_000:
        raise ValueError("Reduce this product snapshot to less than 1.3 MB.")
    version=base+1
    recorded=utc_now()
    digest=_record_digest(owner,product,version,effective.isoformat(),recorded,prev,body)
    db.execute("INSERT INTO ob_versions VALUES(?,?,?,?,?,?,?,?)",
               (owner,product,version,effective.isoformat(),recorded,prev,digest,storage.canonical(body)))
    db.execute("UPDATE ob_products SET last_check=NULL WHERE owner=? AND id=?",(owner,product))
    db.execute("UPDATE ob_workspace SET next_watch=0 WHERE owner=?",(owner,))
    storage.record(db,owner,"passport",{"name":body["name"],"version":version,"digest":digest,
                       "source_case":body.get("case_id"),"reason":body["reason"]},subject=product)
    return {"product":product,"version":version,"digest":digest}


def _snapshot(case,*,name=None,variant="",description="",components=None,reason,day,owner):
    from cepa import business_clock
    from cepa.engine import evaluate_shipment
    from cepa.models import ShipmentInput, OriginVerdict
    from cepa.controls import review_documents
    values=ShipmentInput.model_validate(case["shipment"])
    verdict=case.get("verdict") or evaluate_shipment(values).model_dump()
    is_demo=business_clock.demo(owner)
    exercise=values.scenario_kind=="sample" or values.sourcing_mode=="exercise"
    if is_demo and not exercise:
        raise ValueError("Only fictional material may be saved in the exercise room.")
    supply=supply_lots.signed(case)
    return {"variant":variant,"description":description,"shipment":values.model_dump(),"verdict":verdict,
            "case_id":case.get("case_id"),"case_revision":case.get("revision"),
            "supplier_id":supply_lots.singleton(supply.get("supplier_ids",[])), "supply":supply,
            "seal":case.get("seal_hash"), "reason":reason,"assessment_day":day.isoformat(),
            "doc_audit":case.get("doc_audit") or review_documents(values,OriginVerdict.model_validate(verdict).contradictions),
            "review":_review(owner,case.get("case_id")),
            "basis":"exercise" if is_demo else ("sample" if exercise else values.scenario_kind),
            "opportunity":{"demo":is_demo or exercise,"components":components or {}}}


def create(db,owner,case,settings,day):
    if not settings.confirmed or not case:
        raise ValueError("Confirm the shipment and its evidence before saving.")
    sku=settings.sku.strip().upper()
    shipment=ShipmentInput.model_validate(case["shipment"])
    if db.execute("SELECT 1 FROM ob_products WHERE owner=? AND sku=?",(owner,sku)).fetchone():
        raise ValueError("That SKU exists. Open its history to create another version.")
    if db.execute("SELECT 1 FROM ob_product_cases WHERE owner=? AND case_id=?",(owner,case["case_id"])).fetchone():
        raise ValueError("This shipment is already linked to a passport.")
    if db.execute("SELECT COUNT(*) FROM ob_products WHERE owner=?",(owner,)).fetchone()[0]>=75:
        raise ValueError("This workspace supports 75 active products.")
    key=storage.identity("SKU")
    db.execute("INSERT INTO ob_products(owner,id,sku,monitored) VALUES(?,?,?,?)",(owner,key,sku,settings.monitor))
    body=_snapshot(case,owner=owner,day=day,variant=settings.variant,description=settings.description,
                   reason="Shipment assessment",components=_validate_components(settings.components,shipment))
    from cepa import outcomes
    existing=outcomes.latest(db,owner,case["case_id"])
    if existing:
        body["outcome"]=outcomes.capsule(existing)
    info=_archive(db,owner,key,day,body,base=0)
    db.execute("INSERT INTO ob_product_cases VALUES(?,?,1,?)",(owner,key,case["case_id"]))
    return info


def _review(owner,key):
    if not key:
        return []
    from cepa.review_service import history
    return [{k:v for k,v in item.items() if k!="grant_id"} for item in history(owner=owner,case_id=key)]


def capture(db,owner,case,day,*,outcome=None,manual=False):
    """Archive a deliberate case revision. A different or superseded SKU cannot overwrite another."""
    link=db.execute("SELECT * FROM ob_product_cases WHERE owner=? AND case_id=?",(owner,case["case_id"])).fetchone()
    if not link:
        if manual:
            raise ValueError("Link the shipment to a passport first.")
        return None
    key=link["product"]
    head=_row(db,owner,key)
    before=json.loads(head["data"])
    attached=head["version"]==link["version"] and head["effective"]<=day.isoformat()
    same_source = before.get("case_id") == case["case_id"]
    if outcome and outcome["case_id"] != case["case_id"]:
        raise ValueError("An outcome must belong to this shipment.")
    if not (manual or outcome) and same_source and case.get("seal_hash") == before.get("seal") and before.get("seal"):
        # An observation on an unchanged signed edition is not a revision.
        # Archiving it would invalidate a pending supplier's authority before
        # the exporter actually opens a correction. Review remains live in
        # project(), while inspect() returns the original sealed snapshot.
        return None
    # A reused lot can have a different market, bill, terms or customer. Its
    # timing and evidence are private observations against the linked version.
    # An explicit capture is required to adopt the lot as the product baseline.
    if not attached or (not manual and (not same_source or head["version"]>=250)):
        if manual:
            raise ValueError("The product now has a newer version. Compare the linked assessment before editing.")
        if outcome:
            _observation(db,owner,key,link["version"],"outcome",day,case["case_id"],outcome)
        elif case.get("seal_hash"):
            edition={k:case.get(k) for k in ("revision","version","seal_hash","selected_supplier_id")}
            edition["supplier_ids"]=supply_lots.signed(case).get("supplier_ids",[])
            _observation(db,owner,key,link["version"],"shipment",day,case["case_id"],edition)
        db.execute("UPDATE ob_products SET last_check=NULL WHERE owner=? AND id=?",(owner,key))
        db.execute("UPDATE ob_workspace SET next_watch=0 WHERE owner=?",(owner,))
        return None
    if outcome:
        # Receipt review cannot silently refresh a product's tax basis, dates,
        # documents or bill. Only the outcome changes in this product edition.
        body={**before,"reason":"Documented outcome","outcome":outcome}
    else:
        parts=before["opportunity"]["components"]
        ids={b["line_id"] for b in case["shipment"]["bom_lines"]}
        body=_snapshot(case,owner=owner,day=day,
                      reason="Signed shipment edition" if case["seal_hash"] else "Updated shipment assessment",
                      description=before["description"],variant=before["variant"],
                      components={k:v for k,v in parts.items() if k in ids})
        # A prior product's outcome belongs to its own lot. Only carry the
        # current, verified book of the shipment being adopted.
        from cepa import outcomes
        existing=outcomes.latest(db,owner,case["case_id"])
        if existing:
            body["outcome"]=outcomes.capsule(existing)
    if not _compare(before,body):
        if manual:
            raise ValueError("The current assessment is already attached.")
        return None
    result=_archive(db,owner,key,day,body,base=head["version"])
    db.execute("UPDATE ob_product_cases SET version=? WHERE owner=? AND case_id=?",
               (result["version"],owner,case["case_id"]))
    return result


def _observation(db,owner,key,version,kind,day,source,data):
    ref=storage.digest([kind,day.isoformat(),source,data])
    if not db.execute("""SELECT 1 FROM ob_observations WHERE owner=? AND product=? AND
                         version=? AND digest=?""",(owner,key,version,ref)).fetchone():
        db.execute("""INSERT INTO ob_observations(owner,product,version,effect,recorded,source,digest,data)
                     VALUES(?,?,?,?,?,?,?,?)""",(owner,key,version,kind,day.isoformat(),source,ref,storage.canonical(data)))
        storage.record(db,owner,"product_observation",{"action":kind,"version":version,"digest":ref},subject=key)


def revise(db,owner,data,day,*,renewed_supply=None):
    item=_row(db,owner,data.product)
    previous=json.loads(item["data"])
    effective=calendar_day(data.effective)
    if effective<day or effective>day+timedelta(days=730):
        raise ValueError("Use today or a date in the next two years. Add past evidence as a dated correction.")
    from cepa.treaties import TREATIES,SIGNED_PENDING_CEPAS
    if data.shipment.destination_corridor not in {*TREATIES,*SIGNED_PENDING_CEPAS}:
        raise ValueError("Choose a supported agreement.")
    old=previous["shipment"]
    shipment=data.shipment.model_copy(update={"assessment_date":effective.isoformat()})
    if not data.confirmed or not data.reason.strip() or not shipment.bom_lines:
        raise ValueError("Confirm the updated materials, evidence and reason.")
    if (shipment.scenario_kind,shipment.sourcing_mode)!=(old["scenario_kind"],old["sourcing_mode"]):
        raise ValueError("A rehearsal or a hypothetical version cannot be relabelled as a documented transaction.")
    material={b["line_id"]:b for b in old["bom_lines"]}
    moved=_new_origin_scope(old,shipment.destination_corridor,shipment.import_country)
    if (moved or shipment.product_hs_code!=old["product_hs_code"]
            or shipment.parts_heading!=old.get("parts_heading")):
        # Reconfirm process evidence against this version's exact rule.
        # Historical editions retain their original assertion verbatim.
        shipment=shipment.model_copy(update={"process_record":None})
    earlier={_reference(b["source_reference"]) for b in material.values()}
    for b in shipment.bom_lines:
        prior=material.get(b.line_id)
        changed=moved or not prior or prior.get("sub_bom",[])!=[i.model_dump() for i in b.sub_bom] or any(prior[k]!=getattr(b,k) for k in
          ("supplier_name","origin_country","declaration_expiry_date","origin_verified","hs_code","description"))
        origin_claim=b.origin_verified or any(i.origin_verified for i in b.sub_bom)
        if changed and origin_claim and _reference(b.source_reference) in earlier | {"","bom upload"}:
            raise ValueError("Cite fresh evidence or mark the changed origin unverified for "+b.line_id+".")
        if b.declaration_expiry_date:
            calendar_day(b.declaration_expiry_date)
    body=_snapshot({"shipment":shipment.model_dump()},owner=owner,day=effective,
                   reason=data.reason.strip(),variant=data.variant,description=data.description,
                   components=_validate_components(data.components,shipment))
    # A reviewed group is constructed entirely from the current immutable
    # purchase and original evidence under the same write transaction.
    body["supply"]=renewed_supply or supply_lots.carried(previous,body)
    return _archive(db,owner,data.product,effective,body,base=data.version)


def _market_code(market,hs,on):
    from cepa.national import destination_key,document_key
    from cepa.treaties import TREATIES,SIGNED_PENDING_CEPAS
    digits,control=destination_key(market,hs)
    if market in SIGNED_PENDING_CEPAS and not control and 6<=len(digits)<=12:
        # A pending agreement has no certified length and always holds.
        return digits
    return document_key(market,hs,on) if market in TREATIES else ""


def start(db,owner,payload,day):
    from cepa.agent_runtime import create_rescue_case
    row=_row(db,owner,payload.product,payload.version)
    _check_chain(db,owner,payload.product)
    if not payload.confirmed or row["effective"]>day.isoformat():
        raise ValueError("Confirm an effective product version.")
    latest=db.execute("SELECT MAX(version) FROM ob_versions WHERE owner=? AND product=? AND effective<=?",
                      (owner,payload.product,day.isoformat())).fetchone()[0]
    if latest!=payload.version:
        raise ValueError("Use the current product. Historical versions are for comparison.")
    shipment=ShipmentInput.model_validate(json.loads(row["data"])["shipment"])
    due=calendar_day(payload.due)
    entry=calendar_day(payload.expected_import_date) if payload.expected_import_date else due
    if entry<due:
        raise ValueError("Customs entry cannot precede dispatch. Confirm both dates.")
    if payload.market=="UAE-EAEU" and payload.import_country not in _EAEU:
        raise ValueError("Confirm the EAEU member clearing this shipment. Use KZ, AM, BY, KG or RU.")
    code=_market_code(payload.market,payload.hs,entry)
    if not code:
        raise ValueError("Confirm the market, national product code and any printed check character.")
    days=(due-day).days
    if not 1<=days<=180 or days<=shipment.post_delivery_days:
        raise ValueError("Use a future shipment date within 180 days, allowing production time.")
    if shipment.shipment_id.casefold()==payload.shipment_id.casefold():
        raise ValueError("Each shipment needs its own reference.")
    if db.execute("""SELECT 1 FROM ob_cases WHERE owner=? AND json_extract(record,'$.shipment.shipment_id')=? COLLATE NOCASE""",
                  (owner,payload.shipment_id)).fetchone():
        raise ValueError("That shipment reference is already open.")
    # Never carry forward a particular invoice, shipment, approval, customs
    # value, LC, consignee or declaration about transit on a prior consignment.
    data=shipment.model_dump()
    data.update(shipment_id=payload.shipment_id,destination_corridor=payload.market,
                product_hs_code=code,assessment_date=day.isoformat(),expected_shipment_date=payload.due,
                expected_import_date=payload.expected_import_date,import_country=payload.import_country,
                parts_heading=payload.parts_heading,
                customs_value_aed=None,assumed_surcharge_pct=0,consignee_name="",supporting_docs=[],
                au_profit_aed=None,au_other_export_costs_aed=None,
                third_country_transit=False,transit_country="",transit_under_customs_control=True,
                transit_non_manipulation_cert=False,third_party_invoicing_declared=False,
                has_trq_authorization=False,declared_origin_country=None,declared_net_weight_kg=None,
                confirmed_final_manufacture_uae=None,process_record=None)
    moved=_new_origin_scope(shipment.model_dump(),payload.market,payload.import_country)
    for material in data["bom_lines"]:
        if moved:
            material["declaration_expiry_date"]=None
        if not material["declaration_expiry_date"] or calendar_day(material["declaration_expiry_date"])<entry:
            material["origin_verified"]=False
            for child in material["sub_bom"]:
                child["origin_verified"]=False
    if payload.facts:
        record,files=lot_facts.check(payload.facts,data,day,shipment.model_dump())
        data=lot_facts.apply(data,record)
    case=create_rescue_case(owner=owner,shipment=ShipmentInput.model_validate(data),
                            channel="passport",bank_lc_max_lead_days=days)
    db.execute("INSERT INTO ob_product_cases VALUES(?,?,?,?)",(owner,payload.product,payload.version,case["case_id"]))
    if payload.facts:
        lot_facts.retain(db,owner,case,row,record,files)
    return _open_lot(db,owner,row,case,day,has_facts=bool(payload.facts))


def _open_lot(db,owner,row,case,day,*,has_facts):
    from cepa import product_timing
    from cepa.channel import Conversation
    from cepa import channel_store as stream
    if not db.execute("SELECT 1 FROM ob_dialog WHERE owner=?",(owner,)).fetchone():
        stream.open_dialog(db,owner)
    conv=Conversation(db,owner)
    conv.select(case["case_id"])
    lot=case["shipment"]["shipment_id"]
    source=f"{row['sku']} · v{row['version']} · {lot}\n"
    overlap=product_timing.warning(db,row,day,case["shipment"].get("expected_shipment_date") or case.get("ship_by"),lot)
    source_en=overlap["en"]+"\n" if overlap else source
    source_ar=overlap["ar"]+"\n" if overlap else source
    if has_facts:
        conv.say(source_en+"I screened the new valuation and production records you confirmed. Issuer authenticity, shipment documents and approvals still need independent review.",
                 source_ar+"فحصت بيانات القيمة والتصنيع الجديدة التي أكّدتها. ما زال يلزم التحقق من الجهات المصدرة ووثائق الشحنة والموافقات.",
                 tool="passport",passport_id=row["id"])
    elif case["verdict"]["status"]=="HOLD_EVIDENCE":
        conv.say(source_en+"The estimate is on hold. Open this lot in Passports and confirm its customs value and final production from current records. No prior approval was reused.",
                 source_ar+"التقدير معلّق. افتح هذه الشحنة في الجوازات وأكّد من السجلات الحالية قيمتها الجمركية والإنتاج النهائي. لم أنقل أي موافقة سابقة.",
                 tool="passport",passport_id=row["id"],held_lot=case["case_id"])
    else:
        conv.say(source_en+"Review the market, national code and screening hold in the shipment desk before starting a corrected estimate. Valuation and production records alone cannot resolve this hold.",
                 source_ar+"راجع السوق والرمز الوطني وسبب التعليق في مكتب الشحنة قبل بدء تقدير مصحح. لا تكفي سجلات التقييم والتصنيع وحدها لمعالجة هذا التعليق.",
                 tool="passport",passport_id=row["id"])
    return {"case_id":case["case_id"],"revision":case["revision"],"overlap":overlap}


def _pending_lot(db,owner,case,day):
    """Only a pristine, still-current planning hold can accept a late first confirmation."""
    if (not case or case.get("channel")!="passport" or case["state"]!="ESCALATED"
            or case["verdict"]["status"]!="HOLD_EVIDENCE" or case.get("seal_hash")
            or case.get("negotiation") or case.get("_negotiation") or case.get("target_line_id")
            or case["shipment"]!=case["original_shipment"] or case["shipment"]["supporting_docs"]
            or case["shipment"]["customs_value_aed"] is not None
            or case["shipment"]["confirmed_final_manufacture_uae"] is not None
            or [e["event_type"] for e in case["events"]]!=["ORIGIN_SCREEN","HUMAN_REVIEW_REQUIRED"]
            or case.get("conversation",{}).get("paused") or calendar_day(case["deliver_by"])<=day):
        return None
    key=case["case_id"]
    link=db.execute("""SELECT p.product,p.version FROM ob_product_cases p
                       WHERE p.owner=? AND p.case_id=? AND
                       p.version=(SELECT max(version) FROM ob_versions v WHERE
                           v.owner=p.owner AND v.product=p.product AND v.effective<=?)""",
                    (owner,key,day.isoformat())).fetchone()
    if not link:
        return None
    for table in ("ob_lot_facts","ob_settings","ob_receipts","ob_integrations","ob_books",
                  "ob_contributions","ob_review_grants"):
        if db.execute(f"SELECT 1 FROM {table} WHERE owner=? AND case_id=? LIMIT 1",(owner,key)).fetchone():
            return None
    return {**dict(link),"case_id":key}


def _supplement(db,owner,case,req,day):
    from cepa import agent_runtime, case_store
    binding=req.model_dump(exclude={"facts"})
    if _pending_lot(db,owner,case,day)!=binding:
        raise ValueError("Choose the current, unedited passport estimate before its delivery deadline.")
    row=_row(db,owner,req.product,req.version)
    _check_chain(db,owner,req.product)
    baseline=json.loads(row["data"])["shipment"]
    current=case["original_shipment"]
    record,files=lot_facts.check(req.facts,current,day,baseline)
    data=lot_facts.apply(current,record)
    # A borrowed declaration may have lapsed since the first assessment.
    due=calendar_day(current["expected_shipment_date"])
    for item in data["bom_lines"]:
        if not item["declaration_expiry_date"] or calendar_day(item["declaration_expiry_date"])<due:
            item["origin_verified"]=False
    updated=ShipmentInput.model_validate(data)

    def save(c):
        if _pending_lot(db,owner,c,day)!=binding:
            raise ValueError("Refresh the shipment before confirming new evidence.")
        agent_runtime._event(c,"PASSPORT_FACTS_CONFIRMED","RECHECKING_DOCUMENTS",
                             "Exporter confirmed valuation and production records for this shipment.",
                             actor="Exporter",facts={"source_digest":storage.digest(record),
                                                      "previous":storage.digest(c["original_shipment"])})
        # This canonical recalculation keeps the original start, deadline,
        # document checks, evidence holds and supplier approval gates.
        agent_runtime._recheck_documents(c,updated,"ANALYSED")
        if c["verdict"]["rulebook_sha256"]==c["initial_verdict"]["rulebook_sha256"]:
            c["initial_verdict"]=c["verdict"]
    refreshed=case_store.mutate(req.case_id,owner,save)
    lot_facts.retain(db,owner,refreshed,row,record,files)
    return _open_lot(db,owner,row,refreshed,day,has_facts=True)


def inspect(db,owner,key,version,other=None):
    from cepa.engine import evaluate_shipment
    head=_check_chain(db,owner,key)
    row=_row(db,owner,key,version)
    frozen=json.loads(row["data"])
    old=frozen["verdict"]
    values=ShipmentInput.model_validate(frozen["shipment"])
    # Date-sensitive logic must run at the saved assessment date. A different
    # source checksum is a new replay, never a substitute for the original.
    again=evaluate_shipment(values.model_copy(update={"assessment_date":values.assessment_date or frozen["assessment_day"]})).model_dump()
    fields=("status","psr_rule_code","rulebook_sha256","bom_sha256","economics","best_rvc_pct","ctc_passed",
            "rule_logic","ctc_required","effective_ctc_passed","best_rvc_method","best_rvc_required_pct",
            "de_minimis_applied","rvc_checks","unresolved","evidence")
    replay=changes({k:old.get(k) for k in fields},{k:again.get(k) for k in fields})
    from_version=other if other is not None else (version-1 if version>1 else None)
    comparison=_compare(json.loads(_row(db,owner,key,from_version)["data"]),frozen) if from_version else []
    return {"snapshot":frozen,"summary":_summary(row,frozen),"previous":row["previous"],"chain":head,"consistent":True,
            "replay_matches":not replay,"replay_changes":replay,"compare_from":from_version,"changes":comparison}


def view(tab,*,owner,case,passports,day):
    from cepa.case_store import transaction
    from cepa.treaties import TREATIES,SIGNED_PENDING_CEPAS
    from typing import get_args
    from cepa import product_watch, product_timing
    with transaction() as db:
        return {"alerts":product_renewal.enrich(db,owner,day,product_watch.list_alerts(db,owner)),"prefs":product_watch.prefs(db,owner),
                "markets":[*TREATIES,*SIGNED_PENDING_CEPAS],"operations":list(get_args(OperationType)),
                "pending_lot":_pending_lot(db,owner,case,day),
                "timing":product_timing.for_case(db,owner,case["case_id"],day) if case else None,
                "retained":storage.retained(db,owner)}


def command(tab,action,payload,*,owner,case,passports,day):
    from cepa.case_store import transaction
    from cepa import product_watch
    with transaction(write=True) as db:
        if action=="create":
            result=create(db,owner,case,NewProduct.model_validate(payload),day)
        elif action=="revise":
            result=revise(db,owner,Revision.model_validate(payload),day)
        elif action=="capture" and case and payload.get("confirmed") is True:
            result=capture(db,owner,case,day,manual=True)
        elif action=="start":
            return start(db,owner,NewShipment.model_validate(payload),day)
        elif action=="supplement":
            return _supplement(db,owner,case,lot_facts.Supplement.model_validate(payload),day)
        elif action=="lot_source":
            return lot_facts.download(db,owner,lot_facts.Download.model_validate(payload))
        elif action=="inspect":
            return inspect(db,owner,payload.get("product"),payload.get("version"),payload.get("compare_to"))
        elif action.startswith("renew_"):
            result=product_renewal.command(db,owner,action,payload,day)
        elif action=="delete":
            key=payload.get("product")
            row=_row(db,owner,key)
            if not payload.get("confirm_sku") or row["sku"]!=payload.get("confirm_sku"):
                raise PermissionError("Confirm the exact SKU to delete retained versions.")
            from cepa.product_permissions import revoke_pending
            revoke_pending(db,owner,product=key)
            db.execute("DELETE FROM ob_products WHERE owner=? AND id=?",(owner,key))
            db.execute("DELETE FROM ob_history WHERE owner=? AND subject=?",(owner,key))
            db.execute("DELETE FROM ob_actions WHERE owner=? AND case_id IS NULL",(owner,))
            db.execute("DELETE FROM ob_settings WHERE owner=? AND name='invest'",(owner,))
            return {"removed":True}
        else:
            result=product_watch.command(db,owner,action,payload,day)
        product_watch.check(db,owner,day,force=True)
        return result


def check_chat_links(db,owner,case,messages):
    """An old conversation may survive a deleted product or a completed estimate."""
    links=[m for m in messages if m.get("tool") in {"passport","product_alert","alerts","renewal"} and m.get("passport_id")]
    if not links:
        return
    day=as_of_today()
    available={x[0] for x in db.execute("SELECT DISTINCT product FROM ob_versions WHERE owner=? AND effective<=?",
                                       (owner,day.isoformat()))}
    held=_pending_lot(db,owner,case,day) if any(m.get("held_lot") for m in links) else None
    for message in links:
        if message["passport_id"] not in available or (message.get("held_lot") and (
                not held or message["held_lot"]!=held["case_id"] or message["passport_id"]!=held["product"])):
            message.pop("passport_id",None)
            message.pop("held_lot",None)


def chat(conv,e,day):
    """Exact opt-ins for private memory. Embedded instructions and voice are read-only."""
    from cepa import product_watch
    from cepa.case_store import get_case
    from cepa import channel_store
    raw=e.body.strip().rstrip(".!؟?").strip()
    db,owner=conv.db,conv.owner
    if not re.search(r"\b(?:passport[s]?|sku|alerts?|expir(?:y|ing)|product history)\b|جواز|تنبيهات|الصلاحية",raw,re.I):
        return False
    new=re.fullmatch(r"(?:save (?:product )?passport|احفظ جواز(?: المنشأ)?) +([a-zA-Z0-9_./-]{2,60})",raw,re.I)
    use=re.fullmatch(r"(?:use passport|استخدم جواز) +([a-z0-9./_-]{2,60}) +([0-9٠-٩۰-۹]{1,3}) *(?:days?|أيام|ايام|يوم)(?: +([a-z]{2}))?",raw,re.I)
    if (new or use) and not e.user_command:
        conv.say("Please type the SKU command yourself. Voice notes and documents can only propose a change.",
                 "اكتب أمر المنتج بنفسك. الرسائل الصوتية والمستندات تقترح التغيير فقط.",tool="permission")
        return True
    if new:
        if not conv.c:
            conv.say("Open a shipment, then type SAVE PASSPORT and its SKU.","افتح شحنة ثم اكتب «احفظ جواز» ورمز المنتج.",tool="passport")
            return True
        storage.ensure(db,owner)
        try:
            result=create(db,owner,conv.c,NewProduct(sku=new[1],confirmed=True),day)
        except ValueError:
            conv.say("That shipment or SKU may already be saved. Review Passports before creating a new version.",
                     "قد تكون الشحنة أو الرمز محفوظاً. راجع الجوازات قبل إنشاء نسخة جديدة.",tool="passport")
            return True
        scope=("your retained workspace","مساحة العمل المحفوظة") if storage.retained(db,owner) else ("this 24-hour session","هذه الجلسة لمدة ٢٤ ساعة")
        conv.say(f"Saved {new[1].upper()} v1 in {scope[0]}. I’ll check for changes. Manage alerts and retention in Origin passports.",
                 f"حفظت {new[1].upper()} الإصدار 1 في {scope[1]}. سأتابع التغييرات. أدر التنبيهات والمدة في جوازات المنشأ.",
                 tool="passport",passport_id=result["product"])
        product_watch.check(db,owner,day,force=True)
        return True
    if use:
        key=use[1].upper()
        item=next((p for p in current(db,owner,day) if p["sku"]==key),None)
        if not item or not 1<=int(use[2])<=180:
            conv.say("Use a saved SKU and 1–180 calendar days.","استخدم رمزاً محفوظاً ومهلة من يوم إلى ١٨٠ يوماً.",tool="passport")
            return True
        ship=item["shipment"]
        if int(use[2])<=ship["post_delivery_days"]:
            minimum=ship["post_delivery_days"]+1
            conv.say(f"Allow at least {days_en(minimum)} to cover the saved production time and delivery.",
                     f"حدّد مهلة لا تقل عن {days_ar(minimum, oblique=True)} لتغطية زمن الإنتاج المحفوظ والتسليم.",
                     tool="passport",passport_id=item["id"])
            return True
        member=use[3].upper() if use[3] else None
        if ship["destination_corridor"]=="UAE-EAEU" and member not in _EAEU:
            conv.say(f"Which EAEU member will clear this shipment? Add KZ, AM, BY, KG or RU to USE PASSPORT {key} {int(use[2])} DAYS. Only Kazakhstan has a domestic duty screen.",
                     f"في أي دولة من الاتحاد الاقتصادي الأوراسي سيتم التخليص؟ أضف KZ أو AM أو BY أو KG أو RU بعد «استخدم جواز {key} {int(use[2])} يوم». فحص الرسم المحلي متاح لكازاخستان فقط.",
                     tool="passport",passport_id=item["id"])
            return True
        if member and ship["destination_corridor"]!="UAE-EAEU":
            conv.say("Member codes apply only to the EAEU. Open the passport to select a different destination.",
                     "رموز الدول الأعضاء تخص الاتحاد الاقتصادي الأوراسي فقط. افتح الجواز لاختيار وجهة أخرى.",
                     tool="passport",passport_id=item["id"])
            return True
        due=day+timedelta(days=int(use[2]))
        if not _market_code(ship["destination_corridor"],ship["product_hs_code"],due):
            conv.say("Open the product and supply a supported market and national code for this shipment.",
                     "افتح المنتج وأدخل سوقاً مدعومة ورمزاً وطنياً لهذه الشحنة.",
                     tool="passport",passport_id=item["id"])
            return True
        result=start(db,owner,NewShipment(product=item["id"],version=item["version"],confirmed=True,
                     shipment_id=storage.identity("LOT"),market=ship["destination_corridor"],hs=ship["product_hs_code"],
                     due=due.isoformat(),import_country=member),day)
        conv.key=result["case_id"]
        conv.c=get_case(conv.key,owner=owner)
        conv.ob=channel_store.run(db,owner,conv.key)
        return True
    if re.search(r"\b(?:alerts?|expir(?:y|ing))\b|تنبيهات|الصلاحية",raw,re.I) and (
            re.search(r"passport|alerts?|جواز|تنبيهات",raw,re.I) or not conv.c):
        active=[a for a in product_watch.list_alerts(db,owner) if a["status"] in {"queued","sent"} and a["monitored"]]
        conv.say("\n".join(a["en"] for a in active[:4]) or "No open product alerts. Save a passport to monitor its evidence.",
                 "\n".join(a["ar"] for a in active[:4]) or "لا توجد تنبيهات منتجات مفتوحة. احفظ جوازاً لمتابعة الأدلة.",tool="alerts")
        return True
    if not re.search(r"\bpassport[s]?\b|جواز|product history",raw,re.I):
        return False
    items=current(db,owner,day)
    match=next((p for p in items if re.search(r"(?<!\w)"+re.escape(p["sku"])+r"(?!\w)",raw,re.I)),None)
    if match:
        shipment=match["shipment"]
        summary=f"{match['sku']} · v{match['version']} · {shipment['destination_corridor']} · {shipment['product_hs_code']}"
        conv.say(summary+f"\n{match['verdict']['headline']}. {len(match['risks'])} open alerts. Open Passports to start with fresh valuation and production records. To create a held estimate, type USE PASSPORT {match['sku']} 30 DAYS.",
                 summary+f"\nتنبيهات مفتوحة {len(match['risks'])}. افتح الجوازات لإضافة مستندات القيمة والتصنيع الجديدة. لبدء تقدير معلّق اكتب «استخدم جواز {match['sku']} 30 يوم».",
                 tool="passport",passport_id=match["id"])
    else:
        listing="\n".join(f"{p['sku']} · v{p['version']} · {p['name'][:64]}" for p in items[:8])
        conv.say((listing+"\n" if listing else "")+"Use PASSPORT and the SKU to review. To save the open case, type SAVE PASSPORT followed by a new SKU.",
                 (listing+"\n" if listing else "")+"اكتب «جواز» ثم الرمز للمراجعة. لحفظ الشحنة اكتب «احفظ جواز» ثم رمزاً جديداً.",tool="passport")
    return True
