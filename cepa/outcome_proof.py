"""Check the records a number depends on, including the parsed source.

These are local, content-addressed audit checks, not authentication of the
issuer. Trust in an exporter attestation never extends to a different document,
a different shipment or a different line on a changed extraction.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from cepa import ops_store as storage, outcome_evidence as ev, outcome_calc as calc, outcome_scope


class LineageError(ValueError):
    """The stored statements no longer establish a result."""


def binding(row):
    return storage.digest(["originbridge-receipt/v1", *(row[k] for k in
        ("owner","case_id","id","created","origin","kind","name","signature","pages","exercise","actor"))])


def bind(db,owner,key,doc_id):
    row = db.execute("""SELECT owner,case_id,id,created,origin,kind,name,signature,pages,exercise,actor
                     FROM ob_receipts WHERE owner=? AND case_id=? AND id=?""",(owner,key,doc_id)).fetchone()
    seal = binding(row)
    db.execute("INSERT INTO ob_receipt_proof(id,binding) VALUES(?,?)",(doc_id,seal))
    return seal


def _check_source(row):
    if not isinstance(row["raw"],bytes) or hashlib.sha256(row["raw"]).hexdigest()!=row["signature"]:
        raise LineageError("Source file integrity check failed.")
    pages=json.loads(row["pages"])
    if row["binding"] is None:
        # Only relevant to early local workspaces from before the extraction
        # fingerprint existed. Never backfill a proof from an untrusted cache.
        from cepa.evidence_reader import extract
        if pages!=extract(row["raw"],row["name"]):
            raise LineageError("The stored text does not match a fresh reading of the source.")
    elif binding(row)!=row["binding"]:
        raise LineageError("The receipt details or the text read from the file have changed.")
    return pages


def check_decision(doc_id,signature,status,decision,digest):
    if (not digest or status not in {"confirmed","disputed","withdrawn","superseded"} or
            digest!=storage.digest([doc_id,status,decision]) or decision.get("document_hash")!=signature):
        raise LineageError("Evidence decision integrity check failed.")


def documents(db,owner,key,*,pages=False,only=None):
    from cepa import business_clock
    from cepa.schedules import DUBAI
    today = business_clock.now(owner).astimezone(DUBAI).date()
    sql="""SELECT d.*,p.binding,x.status,x.decision,x.digest,x.created reviewed
         FROM ob_receipts d LEFT JOIN ob_receipt_proof p ON p.id=d.id
         LEFT JOIN ob_receipt_decisions x ON x.id=d.id AND x.owner=d.owner
         AND x.seq=(SELECT max(seq) FROM ob_receipt_decisions WHERE id=d.id AND owner=d.owner)
         WHERE d.owner=? AND d.case_id=? """
    if only:
        sql+=" AND d.id=?"
    items=[]
    purchase=None
    shipment=None
    passport=None
    for row in db.execute(sql+" ORDER BY d.rowid DESC",(owner,key,only) if only else (owner,key)):
        source=_check_source(row)
        item={k:row[k] for k in row.keys() if k not in {"owner","raw","pages","binding"}}
        item["size"]=len(row["raw"])
        item["decision"]=json.loads(row["decision"]) if row["decision"] else {}
        if row["status"] is not None:
            check_decision(item["id"],item["signature"],item["status"],item["decision"],item["digest"])
        else:
            item["status"]="pending"
        # Re-read on access, including books confirmed with older readers.
        # The original decision and exact selected lines remain in history.
        if flag := ev.source_conflict(item["kind"], source, item["decision"].get("facts"), exercise=item["exercise"]):
            item["source_conflict"] = flag
        if shipment is None:
            linked = db.execute("""SELECT json_extract(c.record,'$.shipment'), p.sku, x.product, x.version,
                               json_extract(c.record,'$.review_basis') basis
                        FROM ob_cases c
                        LEFT JOIN ob_product_cases x ON x.owner=c.owner AND x.case_id=c.id
                        LEFT JOIN ob_products p ON p.owner=x.owner AND p.id=x.product
                        WHERE c.owner=? AND c.id=?""", (owner, key)).fetchone()
            if not linked or not linked[0]:
                raise LineageError("Cannot identify the assessed shipment.")
            shipment = json.loads(linked[0])
            current_materials = linked["basis"] == "current_materials"
            if linked["product"]:
                passport = dict(id=linked["product"], sku=linked["sku"], version=linked["version"])
        # A later opening must not make a future record contemporaneous
        # at its original approval. Keep older editions intact under hold.
        if current_materials:
            item["current_materials"] = True
        reviewed = datetime.fromisoformat(item["reviewed"]).astimezone(DUBAI).date() if item["reviewed"] else today
        anchors, conflict = outcome_scope.scan(
            item["kind"], source, shipment, case_id=key, currency=item["decision"].get("currency"),
            passport=passport, as_of=reviewed
        )
        if anchors:
            item["source_scope"] = anchors
        if conflict:
            item.setdefault("source_conflict", conflict)
        result = item["decision"]
        if issue := outcome_scope.conversion_issue(result.get("currency"), result.get("rate_source"),
                                                   result.get("issued"), reviewed):
            item.setdefault("source_conflict", issue)
        if item["kind"]=="supplier":
            from cepa import outcome_lots
            if purchase is None:
                purchase=outcome_lots.context(db,owner,key)
            allocation,problem=outcome_lots.screen(purchase,source,datetime.fromisoformat(item["created"]).astimezone(DUBAI).date())
            item["allocation"]=allocation
            if problem:
                item.setdefault("source_conflict",problem)
        if pages:
            item["pages"]=source
            item["printed_currency"], item["suggestions"] = ev.readings(
                item["kind"], source, currency=item["decision"].get("currency"), current=current_materials)
        items.append(item)
    return items


def _anchors(decision):
    """Identity precedes conversion and rounding. Locator alone is export-specific."""
    for key, entry in decision["facts"].items():
        if ev.FACTS[key].field == "money":
            amount = Decimal(ev.clean(entry["value"]))
            identity = (ev.clean(decision["reference"]), key, decision["currency"], amount)
            yield identity, (entry["page"], entry["line"])


def _statement_index(db, owner, receipt, identity, locator, cache):
    """Distinguish repeated equal-valued lines in a complete, re-exported statement."""
    if receipt not in cache:
        row = db.execute("""SELECT d.*,p.binding FROM ob_receipts d
            LEFT JOIN ob_receipt_proof p ON p.id=d.id WHERE d.owner=? AND d.id=?""",
            (owner, receipt)).fetchone()
        if not row:
            raise LineageError("Cannot locate the source statement.")
        pages = _check_source(row)
        cache[receipt] = (ev.clean("\n".join(pages)), pages)
    text, pages = cache[receipt]
    _, field, currency, amount = identity
    occurrence = 0
    for p, body in enumerate(pages, 1):
        for line, raw in enumerate(body.splitlines(), 1):
            fields, value = ev._statement(raw)
            literal = ev._literal(field, value, currency) if field in fields else None
            if literal is not None and Decimal(literal) == amount:
                occurrence += 1
                if (p, line) == locator:
                    return text, occurrence
    raise LineageError("The monetary entry no longer matches its original statement.")


def _overlap(db, owner, key, claims):
    """One allocation per owner, monetary occurrence and active source.

    Use exact file locations even if a reviewer entered different metadata.
    A re-export is also the same statement for matching references and dates.
    Where the recorded dates differ, require the same normalized source text.
    A named bank transfer or receipt denotes a single event across exports
    even if the statement number, date, amount, currency or role changes.
    Only the owner's cash evidence participates in that check. A printed
    shipment or entry also reserves the relevant consignment across cases.
    The decision and full source remain private to the same owner.
    """
    coordinates, matches, cache = set(), defaultdict(list), {}
    events, consignments = set(), set()
    for signature, decision, scope in claims:
        identity = outcome_scope.consignment(scope)
        if identity[0] or identity[1]:
            consignments.add(identity)
        events.update(outcome_scope.allocated_events(scope, decision))
        for identity, address in _anchors(decision):
            coordinates.add((signature, address))
            matches[identity].append((decision["id"], address, decision["issued"]))
    if not coordinates and not consignments:
        return None
    signatures = {value for value, _ in coordinates}
    references = {identity[0] for identity in matches}
    # Keep unrelated ledgers independent. Read the decision and source bytes
    # only for matching candidates. Reuse the current transaction throughout.
    for candidate in db.execute("""SELECT d.id,d.signature,d.kind,x.seq,
            CASE WHEN ? AND d.kind IN ('payment','adjustment','settlement') THEN d.pages END AS cash_text,
            CASE WHEN ?
                  AND json_extract(c.record,'$.shipment.destination_corridor')
                    = json_extract(here.record,'$.shipment.destination_corridor')
                  AND (json_extract(c.record,'$.shipment.destination_corridor')<>'UAE-EAEU'
                       OR json_extract(c.record,'$.shipment.import_country')
                       IS json_extract(here.record,'$.shipment.import_country')) THEN d.pages END AS same_market,
            json_extract(c.record,'$.shipment.destination_corridor') AS market,
            json_extract(c.record,'$.shipment.product_hs_code') AS hs,
            json_extract(here.record,'$.shipment.product_hs_code') AS target,
            CASE WHEN json_valid(x.decision) THEN json_extract(x.decision,'$.reference') END AS reference
            FROM ob_receipts d JOIN ob_receipt_decisions x ON x.owner=d.owner AND x.id=d.id
            JOIN ob_cases c ON c.owner=d.owner AND c.id=d.case_id
            JOIN ob_cases here ON here.owner=d.owner AND here.id=?
            WHERE d.owner=? AND d.case_id<>? AND x.status IN ('confirmed','disputed') AND x.seq=(
            SELECT max(seq) FROM ob_receipt_decisions WHERE owner=d.owner AND id=d.id)""", (
                bool(events), bool(consignments), key, owner, key)):
        related = candidate["same_market"]
        consignment_match = (related and outcome_scope.same_line(
            candidate["market"], candidate["hs"], candidate["target"]
        ) and outcome_scope.same_consignment(consignments, candidate["kind"], json.loads(related)))
        reference = candidate["reference"]
        signature = candidate["signature"]
        cash_text = candidate["cash_text"]
        event_match = cash_text and events.intersection(outcome_scope.payment_events(json.loads(cash_text)))
        if (not consignment_match and not event_match and signature not in signatures
                and (not isinstance(reference, str) or ev.clean(reference) not in references)):
            continue
        row = db.execute("""SELECT id,status,decision,digest FROM ob_receipt_decisions
            WHERE owner=? AND id=? AND seq=?""", (owner, candidate["id"], candidate["seq"])).fetchone()
        prior = json.loads(row["decision"])
        check_decision(row["id"], signature, row["status"], prior, row["digest"])
        if consignment_match:
            return _CONSIGNMENT
        if event_match and {"paid_aed", "settled_aed"} & prior["facts"].keys():
            return _ALLOCATION
        for identity, address in _anchors(prior):
            if (signature, address) in coordinates:
                return _ALLOCATION
            if identity not in matches:
                continue
            text, occurrence = _statement_index(db, owner, row["id"], identity, address, cache)
            for receipt, proposed, issued in matches[identity]:
                candidate, index = _statement_index(db, owner, receipt, identity, proposed, cache)
                if index == occurrence and (issued == prior["issued"] or candidate == text):
                    return _ALLOCATION
    return None


_CONSIGNMENT = (
    "This shipment or customs entry is already recorded for the same destination and product line "
    "in another shipment case. Correct the original case or withdraw the incorrect link first.",
    "سُجّلت هذه الشحنة أو هذا البيان الجمركي للوجهة والبند نفسيهما في ملف شحنة آخر. "
    "صحح الملف الأصلي أو اسحب الربط الخاطئ أولاً.",
)


_ALLOCATION = (
    "A monetary line is already allocated to another shipment. Use distinct lines or correct the earlier allocation.",
    "خُصص بند مالي لشحنة أخرى. استخدم بنودًا منفصلة أو صحح التخصيص السابق.",
)


def unused(db, owner, key, signature, decision, scope):
    """A disputed allocation remains reserved until corrected or withdrawn."""
    if reason := _overlap(db, owner, key, [(signature, decision, scope)]):
        raise LineageError(reason[0])


def reviewed(db, owner, key, book, docs, forecast=None):
    """Withhold current values for duplicate allocations or contradictory claims.

    Leave the signed editions and source cards intact so the owner can
    investigate and withdraw the incorrect link. No source is auto-selected.
    """
    claims = ((doc["signature"], doc["decision"], doc.get("source_scope", {}))
              for doc in docs if doc["status"] == "confirmed")
    issues=[]
    if reason := _overlap(db, owner, key, claims):
        issues.append({"key":"allocation","text":reason})
    from cepa.outcome_status import issue
    from cepa.outcome_lots import summarize
    if forecast is not None:
        if forecast.get("review_basis") == "current_materials":
            from cepa.outcome_materials import CHANGED as BILL_CHANGED
            from cepa.outcome_lots import purchase_basis
            # A production ledger can cover the whole bill even if no
            # individual invoices were filed. Recheck its identity here too.
            row = db.execute("SELECT record FROM ob_cases WHERE owner=? AND id=?", (owner, key)).fetchone()
            if (not row or purchase_basis(json.loads(row[0])) != forecast.get("supply")
                    or book.get("seal_hash") != forecast.get("seal_hash")):
                issues.append({"key":"materials", "text":BILL_CHANGED})
        scope,_,conflicts=summarize(docs,forecast)
        for code,reason in conflicts:
            if not any(x["key"]==code for x in book["issues"]):
                issues.append({"key":code,"text":reason})
        recorded = book.get("materials_scope") or book.get("supplier_scope")
        if (scope or recorded) and storage.digest(scope)!=storage.digest(recorded):
            from cepa.outcome_lots import CHANGED
            issues.append({"key":"order","text":CHANGED})
    for doc in docs:
        if doc["status"] in {"confirmed", "pending"} and (notice := issue(doc)):
            if not any(entry["key"] == notice["key"] for entry in book["issues"]):
                issues.append(notice)
    # Older books could close after a confirmed refusal of an explicitly
    # unclaimed preference. Apply the same rule when reading that edition.
    if calc.claim_conflict(book["metrics"]):
        issues.append({"key":"claim","text":calc.CLAIM_CONFLICT})
    if conflict := outcome_scope.disagreement(docs):
        if not any(entry["key"] == conflict["key"] for entry in book["issues"]):
            issues.append(conflict)
    if not issues:
        return book
    return {
        **book, "integrity": issues[0]["key"], "status": "disputed", "label": calc.STAGES["disputed"],
        "metrics": dict.fromkeys([*calc.LABELS, *ev.FACTS]), "closed": False,
        "issues": [*issues, *book["issues"]],
        "supplier": None, "supplier_records": [], "supplier_scope": None, "materials_scope": None,
        "purchase_supported": False, "duty_supported": False,
        "human_review": True, "touch": True,
    }


def chain(db,owner,key,version=None):
    """Read an edition, requiring a continuous history and a matching journal head."""
    selected=None
    previous=None
    for number,row in enumerate(db.execute("""SELECT * FROM ob_books WHERE owner=? AND case_id=?
                              ORDER BY version""",(owner,key)),1):
        body=json.loads(row["body"])
        if (row["version"]!=number or body["case_id"]!=key or body["previous"]!=previous
                or storage.digest(body)!=row["digest"]):
            raise LineageError("Outcome history is inconsistent. Review the original sources.")
        previous=row["digest"]
        if version in (None,number):
            selected={**body,"version":number,"digest":previous,"created":row["created"]}
    event=db.execute("""SELECT event FROM ob_history WHERE owner=? AND subject=? AND case_id=?
            AND topic='reconciliation' ORDER BY seq DESC LIMIT 1""",(owner,key,key)).fetchone()
    if (json.loads(event[0])["evidence"] if event else None)!=previous:
        raise LineageError("The recorded result does not match the reconciliation history.")
    return selected,previous


def active(book,docs,forecast):
    if not forecast or book["projection"]!=forecast["digest"] or forecast["case_id"]!=book["case_id"]:
        raise LineageError("Unmatched forecast.")
    if (book["evidence"]!={d["id"]:d["digest"] for d in docs if d["status"]=="confirmed"} or
            any(book[status]!=[d["id"] for d in docs if d["status"]==status] for status in ("pending","disputed"))):
        raise LineageError("The cited sources no longer match the active decisions.")


def held(db,owner,key):
    """Do not expose stale amounts on a compact surface when a check failed."""
    head=db.execute("""SELECT version,created,digest FROM ob_books WHERE owner=? AND case_id=?
                      ORDER BY version DESC LIMIT 1""",(owner,key)).fetchone()
    exercise=db.execute("""SELECT 1 FROM ob_receipts WHERE owner=? AND case_id=? AND exercise LIMIT 1""",
                        (owner,key)).fetchone()
    label=("Source verification failed","تعذّر التحقق من المصدر")
    notice=("Restore the original records from a trusted copy and check the evidence before using this result.",
            "استعد السجلات الأصلية من نسخة موثوقة وراجع الأدلة قبل استخدام النتيجة.")
    return {"case_id":key,"status":"disputed","label":label,"demo":bool(exercise),
            "metrics":dict.fromkeys([*calc.LABELS,*ev.FACTS]),"integrity":"held",
            "issues":[{"key":"integrity","text":notice}],"disputed":["integrity"],
            "links":{},"evidence":{},"pending":[],"missing":[],"closed":False,"supplier":None,
            "duty_supported":False,"purchase_supported":False,"human_review":True,"touch":True,
            "projection":None,"duration_hours":None,"seal_hash":None,"last_evidence_day":None,
            **(dict(head) if head else {"version":0,"created":None,"digest":None})}
