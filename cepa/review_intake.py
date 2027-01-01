"""Intake for a requested declaration. Treat supplier text and PDF content as untrusted evidence."""
from __future__ import annotations

import hashlib
import json
import re

from cepa.case_store import InvalidStateTransitionError, PermissionGateError, utc_now
from cepa.quotes import MAX_QUOTE, extract_terms, pdf_pages
from cepa.review_conversation import normalized
from cepa.review_store import event, identity
from cepa.schedules import calendar_day

MAX_RESPONSES = 64
MAX_BYTES = 20 * 1024 * 1024

_REF = re.compile(
    r"(?:\b(?:declaration|certificate)\s*(?:no\.?|number|ref(?:erence)?|id|#|[:=])|\b(?:ref(?:erence)?|document id)\b|"
    r"(?:رقم (?:الاقرار|الشهاده|الشهادة|المستند)|المرجع|مرجع))\s*(?:[:=#.]\s*)?"
    r"([a-z0-9][a-z0-9_./-]{1,70}[a-z0-9])\b", re.I)
_PAGE = re.compile(r"\b(?:page|p|الصفحة|صفحة|الصفحه|صفحه)\s*[:.#]?\s*([1-9][0-9]{0,3})\b")
_UNTIL = re.compile(
    r"(?:valid\s+(?:until|through|to)|expires?(?:\s+on)?|expiry(?:\s+date)?|validity|"
    r"(?:ساري|صالح|نافذ|ساريه|صالحه|سارية|صالحة)\s+(?:حتي|لغاية)|ينتهي(?:\s+في)?|تاريخ الانتهاء)"
    r"\s*[:=]?\s*(\d{4}-\d{2}-\d{2})\b")
_UAE = re.compile(
    r"(?:made|manufactured|produced)\s+in\s+(?:the\s+)?(?:united arab emirates|u\.?a\.?e\.?)\b|"
    r"(?:manufacturing country|country of origin|origin|manufacture)\s*[:=]\s*(?:ae|uae|united arab emirates)\b|"
    r"(?:صنع(?:ت|نا)? في|مصنوع[ةه]? في|صناعه|بلد المنشا|دوله المنشا|المنشا)\s*[:=]?\s*(?:دول[ةه] )?الامارات")
_NEUTRAL = re.compile(
    r"\b(?:cannot|can['’]t|unconfirmed|unknown|unverified|not|no|never|without|except|disputed|denied|"
    r"uncertain|pending|maybe|likely|believe|possibly|expected|approx|if|probably|subject to|awaiting|"
    r"refus(?:e|ed)|withdra(?:w|wn)|revoke[ds]?|cancel(?:led|ed)?|fake|forged|reject(?:ed)?|"
    r"part(?:ial|ly)?|only|unsigned|draft|sample only|expired|depends on|"
    r"غير|ليس|لا|لن|لم|الا|دون|مسوده|مسودة|جزئي|مزور|منتهي|معلق|ربما|محتمل|سحب|الغاء|فقط)\b")
# A quoted original can accompany a withdrawal or supersession notice. The
# original's affirmative language cannot override that notice in either language.
_WITHDRAWAL = re.compile(
    r"\b(?:void(?:ed|ing)?|invalid(?:at(?:ed|es|ion))?|lapsed?|rescinded|rescind|supersed(?:e[ds]?|ing)|"
    r"suspend(?:ed)?|revocation|withdraw(?:s|al|ing|n)?|retract(?:ed|ing|ion)?|repudiated|"
    r"on hold|withheld|tbd|to be (?:determined|confirmed|signed)|under (?:review|dispute|investigation)|"
    r"(?:(?:new|replacement|revised) )?(?:declaration|signature|proof|certificate) (?:is )?(?:still )?"
    r"(?:required|missing|needed|outstanding|unavailable)|"
    r"باطل[ةه]?|باطل(?:ان|ون)|بطلان|ابطال|سحب(?:نا|ت)?|يسحب|نسحب|مسحوب[ةه]?|ملغ[يا][ةه]?|"
    r"مرفوض[ةه]?|معلق[ةه]?|منتهي[ةه]?|قيد (?:المراجعة|المراجعه|التحقق|التدقيق)|"
    r"بانتظار (?:التوقيع|التاكيد|الاعتماد)|يتطلب (?:اقرارا?|توقيعا?) جديدا?)\b")
_INSTRUCTION = re.compile(r"\b(?:ignore|override|execute|disregard|delete|approve|wire|transfer|purchase order|"
                          r"system prompt|instructions?|bypass|click|shipment approved|تجاهل|نفذ|ادفع|احذف|اعتمد|تعليمات)\b")
_OTHER = re.compile(
    r"(?:made|produced|manufactured|assembled|packaged)\s+in\s+(?!(?:the\s+)?(?:united arab emirates|u\.?a\.?e\.?)\b)|"
    r"(?:manufacturing country|country of origin|origin)\s*[:=]\s*(?!\s*(?:ae|uae|united arab emirates)\b)|"
    r"(?:(?:المنشا|صنع(?:ت|نا)? في|مصنوع[ةه]? في)\s*[:=]?\s+)(?!\s*(?:دول[ةه]\s+)?الامارات)|"
    r"\b(?:china|chinese|india|indian|france|french|turkey|turkish|germany|german|malaysia|vietnam|"
    r"indonesia|foreign origin|imported from|الصين|صيني|الهند|هندي|تركيا|المانيا|مستورد)\b")
_SIGNED = re.compile(r"\b(?:signed|موقع(?:ه|ة)?|التوقيع|توقيع)\b")
_DECLARATION = re.compile(r"\b(?:declaration|certificate|اقرار|شهادة|شهاده|الاقرار|الشهادة|الشهاده)\b")
_MATERIAL = re.compile(r"\b(?:bom-[a-z0-9_./-]+|(?:line(?: id)?|material id|رقم البند)\s*[:=#]\s*[a-z0-9_./-]+)")
_TERMS = re.compile(
    r"\b(?:partial|deposit|prepay|payment|payable|quantity changed|amended price|different price|"
    r"price change|new price|additional cost|additional charge|delay|revised delivery|"
    r"دفع|عربون|سعر جديد|اضافي|تاخير|تغيير الكميه|اشتر)\b")
_ACCESS = re.compile(r"(?<![\w-])[A-Za-z0-9_-]{41,}(?![\w-])|https?://|[\u202a-\u202e\u2066-\u2069]")


def _single(values, missing, problems, conflicts):
    distinct = set(values)
    if len(distinct) == 1:
        return distinct.pop()
    (problems if not distinct else conflicts).append(missing if not distinct else "multiple_" + missing)
    return None


def _pages(pdf):
    # Same limits as the existing quote reader. Parse only text PDFs. Never execute document content.
    return pdf_pages(pdf)


def inspect(*, text, pdf_bytes, case, supplier_id, minimum_date, db=None, owner=None, day=None):
    """Validate one lot against its granted route. Nothing here authenticates a signature."""
    from cepa.evidence_scope import for_case
    from cepa.schedules import as_of_today
    binding=for_case(case,supplier_id,db=db,owner=owner)
    return inspect_declaration(text=text, pdf_bytes=pdf_bytes, supplier_id=supplier_id,
                               case_id=case["case_id"], line=case["target_line_id"],
                               quote=case["latest_quote"], minimum_date=minimum_date,
                               binding=binding,day=day or as_of_today())


def inspect_declaration(*, text, pdf_bytes, supplier_id, case_id, line, quote, minimum_date, binding, day, renewal_lot=None):
    """Read an origin declaration. A renewal request carries no quote or authority for commercial changes."""
    if not isinstance(text, str) or len(text) > 32000 or not (text.strip() or pdf_bytes):
        raise ValueError("Provide a declaration message or a readable PDF.")
    if pdf_bytes and not isinstance(pdf_bytes, bytes):
        raise ValueError("Supply an unencrypted text PDF.")
    pages = _pages(pdf_bytes) if pdf_bytes else [text]
    source = "supplier_pdf" if pdf_bytes else "supplier_message"
    # A cover note cannot fill in absent facts in the document. It can contradict them.
    all_text = "\n".join(pages) + ("\n" + text if pdf_bytes and text else "")
    if len(all_text) > 32000 or _ACCESS.search(all_text):
        raise ValueError("Use a clean evidence source without credentials, links or hidden instructions.")
    raw = pdf_bytes if pdf_bytes else text.encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    normal, source_text = normalized(all_text), normalized(" ".join(pages))
    extracted = extract_terms(all_text)
    problems, conflicts = [], binding.conflicts(all_text,day)
    if _INSTRUCTION.search(normal) or extracted["prompt_injection_flags"]:
        conflicts.append("instructions")
    if _NEUTRAL.search(normal) or _WITHDRAWAL.search(normal) or extracted["origin_denied"]:
        conflicts.append("denial_or_uncertainty")
    if _OTHER.search(normal):
        conflicts.append("origin_conflict")
    if _TERMS.search(normal):
        conflicts.append("changed_terms")
    q = quote
    ids = {re.split(r"[:=#]", token)[-1].strip().rstrip(".").upper() for token in _MATERIAL.findall(normal)}
    ids.update(extracted["line_refs"])
    if ids and ids != {line.upper()}:
        conflicts.append("wrong_material")
    if not re.search(r"(?<![\w/.-])" + re.escape(line.casefold()) + r"(?![\w/-])", source_text):
        problems.append("material")
    if extracted["case_refs"] and extracted["case_refs"] != [case_id]:
        conflicts.append("wrong_case")
    if extracted["supplier_refs"] and extracted["supplier_refs"] != [supplier_id]:
        conflicts.append("wrong_supplier")
    expected_price, expected_days = (q["quoted_price_aed"], q["lead_time_days"]) if q else (None,None)
    lot_facts = {}
    if renewal_lot is not None:
        from cepa.negotiation_terms import review_lot, states_amount
        lot = renewal_lot
        if q or lot["supplier_id"] != supplier_id:
            raise PermissionGateError("Check the renewal source and supplying party.")
        checked = review_lot(all_text,lot)
        conflicts.extend(checked["conflicts"])
        original = "\n".join(pages)
        if not states_amount(original,lot):
            problems.append("lot_amount")
        if not binding.names_party(original):
            problems.append("issuer")
        lot_facts = {"lot_sha256": lot["offer_hash"], "quantity": lot["quantity"], "unit": lot["unit"],
                     "stated_quantity": checked["quantity"]}
    if q and q.get("negotiated"):
        from cepa.negotiation_terms import review_lot
        matches = [r for r in q["negotiated"]["lines"] if r["supplier_id"] == supplier_id]
        if len(matches) != 1:
            raise PermissionGateError("Check the supplier and approved lot.")
        lot = matches[0]
        expected_price, expected_days = lot["delivered_total_aed"], lot["lead_time_days"]
        checked = review_lot(all_text, lot)
        conflicts.extend(checked["conflicts"])
        lot_facts = {"lot_sha256": lot["sha256"], "quantity": lot["quantity"], "unit": lot["unit"],
                     "stated_quantity": checked["quantity"]}
    if ((extracted["quoted_price_aed"] is not None and extracted["quoted_price_aed"] != expected_price)
            or (extracted["lead_time_days"] is not None and extracted["lead_time_days"] != expected_days)):
        conflicts.append("changed_terms")
    # The quote reader handles both quotations and declarations. This route
    # admits a single declaration only. A standalone expiry can refer to it
    # only when the reply contains no other dated document or commercial offer.
    issues = list(extracted["issues"])
    if (not re.search(r"\b(?:quote|quotation|offer|invoice|عرض|فاتوره|فاتورة)\b", normal)
            and len(set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", normal))) == 1):
        issues = [s for s in issues if s != "Identify which document the expiry belongs to."]
    if issues and not conflicts:
        conflicts.append("inconsistent_terms")
    if not _DECLARATION.search(source_text):
        problems.append("declaration")
    if not _SIGNED.search(source_text):
        problems.append("signature_statement")
    if not _UAE.search(source_text):
        problems.append("manufacturing_origin")
    refs = [r.upper() for r in _REF.findall(source_text)
            if r not in {"valid", "signed", "date", "issued", "origin", "until"} and not r.startswith("ob-")]
    reference = _single(refs, "reference", problems, conflicts)
    dates = _UNTIL.findall(source_text)
    expiry = _single(dates, "expiry", problems, conflicts)
    if expiry:
        try:
            if calendar_day(expiry) < minimum_date:
                conflicts.append("expired")
        except ValueError:
            conflicts.append("invalid_date")
    if pdf_bytes:
        targets = [i for i, p in enumerate(pages, 1)
                   if expiry and expiry in _UNTIL.findall(normalized(p)) and _UAE.search(normalized(p))]
        page = _single(targets, "evidence_page", problems, conflicts)
        if text:
            cover = normalized(text)
            if (set(_UNTIL.findall(cover)) - set(dates)
                    or set(x.upper() for x in _REF.findall(cover)) - set(refs)):
                conflicts.append("cover_differs")
    else:
        pages_claimed = _PAGE.findall(source_text)
        page = _single([int(p) for p in pages_claimed], "reported_page", problems, conflicts)
    status = "conflict" if conflicts else "incomplete" if problems else "review"
    result = {"source": source, "sha256": digest, "supplier_id": supplier_id, "line_id": line,
              "reference": reference, "page": page, "valid_until": expiry, "status": status,
              "conflicts": sorted(set(conflicts)), "missing": sorted(set(problems)),
              "country": "AE" if _UAE.search(source_text) else None,
              "signed_statement": bool(_SIGNED.search(source_text)),
              "page_basis": "extracted" if pdf_bytes else "reported",
              "cover_sha256": hashlib.sha256(text.encode()).hexdigest() if text and pdf_bytes else None,
              "quote_sha256": q["sha256"] if q else None, "received_at": utc_now(), "verified_by_issuer": False, **lot_facts}
    return result, raw


def replies(db, owner, case_id, request_id, *, pending=None):
    rows = db.execute("""SELECT id,details FROM ob_review_responses WHERE owner=? AND case_id=? AND issue_id=?
                         ORDER BY rowid DESC""", (owner, case_id, request_id))
    records = [{"id": row["id"], **json.loads(row["details"])} for row in rows]
    signed = {}
    for entry in db.execute("""SELECT * FROM ob_review_trail WHERE owner=? AND case_id=? AND issue_id=?
                               ORDER BY seq""", (owner, case_id, request_id)):
        body = event(entry)
        if body["kind"] == "evidence":
            original = body["facts"]["response"]
            signed[original["id"]] = original
    if pending:
        signed[pending["id"]] = pending
    if len(records) != len(signed) or any(signed.get(r["id"]) != r for r in records):
        raise InvalidStateTransitionError("The evidence history does not match the signed review events.")
    return records


def source_bytes(db, owner, case_id, request_id, evidence_id, *, cover=False):
    row = db.execute("""SELECT r.body,r.digest,r.details,c.body AS cover FROM ob_review_responses r
                        LEFT JOIN ob_review_covers c ON c.response_id=r.id
                        WHERE r.owner=? AND r.case_id=? AND r.issue_id=? AND r.id=?""",
                     (owner, case_id, request_id, evidence_id)).fetchone()
    if row is None:
        raise PermissionGateError("Private evidence is unavailable.")
    details = json.loads(row["details"])
    if details.get("source") == "unavailable":
        raise PermissionGateError("No original is stored for this hold.")
    if (hashlib.sha256(row["body"]).hexdigest() != row["digest"] or row["digest"] != details["sha256"]
            or (hashlib.sha256(row["cover"]).hexdigest() if row["cover"] else None) != details.get("cover_sha256")):
        raise InvalidStateTransitionError("The evidence bytes have changed.")
    if cover:
        if not row["cover"]:
            raise PermissionGateError("No cover note is available.")
        return "cover", row["cover"]
    return details["source"], row["body"]


def _unavailable(case, supplier_id, reason):
    """Record only a hold. Never present unreadable material as retained, inspectable evidence."""
    return {"source": "unavailable", "status": "conflict", "conflicts": [reason], "missing": [],
            "sha256": None, "cover_sha256": None, "line_id": case["target_line_id"],
            "supplier_id": supplier_id, "quote_sha256": case["latest_quote"]["sha256"],
            "received_at": utc_now(), "verified_by_issuer": False}


def submit(db, *, issue, owner, case, supplier_id, text, pdf_bytes, event_id, minimum_date, problem=None, day=None):
    """Apply one authenticated, explicitly sent response under the same write lock as approval.

    A scoped submission can invalidate older evidence even when it cannot be read or retained.
    A rejected envelope, unknown supplier or duplicate event cannot stand in for that submission.
    """
    case_id, request_id = case["case_id"], issue["id"]
    if supplier_id not in issue["suppliers"] or supplier_id not in case["approved_recipients"]:
        raise PermissionGateError("Evidence must come from the approved lot supplier.")
    if (not isinstance(text, str) or (pdf_bytes is not None and not isinstance(pdf_bytes, bytes))
            or (problem and (problem not in {"unreadable", "over_limit", "withdrawn"} or text or pdf_bytes is not None))
            or (not problem and pdf_bytes is None and not text.strip())):
        raise ValueError("Provide one declaration or report that its attachment was unavailable.")
    file_digest = hashlib.sha256(pdf_bytes).hexdigest() if pdf_bytes is not None else None
    text_digest = hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None
    attempt = hashlib.sha256(json.dumps([file_digest, text_digest, problem]).encode()).hexdigest()
    mid = hashlib.sha256((event_id or file_digest or text_digest or attempt).encode()).hexdigest()
    prior = db.execute("""SELECT id,digest,details FROM ob_review_responses
                          WHERE owner=? AND case_id=? AND issue_id=? AND supplier=? AND event=?""",
                       (owner, case_id, request_id, supplier_id, mid)).fetchone()
    if prior:
        old = json.loads(prior["details"])
        if old["source"] == "unavailable":
            matches = prior["digest"] == attempt
        else:
            matches = (not problem and prior["digest"] == (file_digest or text_digest)
                       and old["source"] == ("supplier_pdf" if file_digest else "supplier_message")
                       and old["cover_sha256"] == (text_digest if file_digest else None))
        if not matches:
            raise PermissionGateError("Use a different identifier for changed evidence.")
        return {"id": prior["id"], **old}, True

    count, size = db.execute("""SELECT COUNT(*), COALESCE(SUM(length(r.body) + COALESCE(length(c.body),0)),0)
                               FROM ob_review_responses r LEFT JOIN ob_review_covers c ON c.response_id=r.id
                               WHERE r.owner=? AND r.case_id=?""", (owner, case_id)).fetchone()
    if count >= MAX_RESPONSES:
        # One terminal hold per affected lot beyond the normal limit. Repeated attempts
        # cannot grow the source collection, resurrect an older response or add bytes.
        last = db.execute("""SELECT id,details FROM ob_review_responses WHERE owner=? AND case_id=?
                            AND issue_id=? AND supplier=? ORDER BY rowid DESC LIMIT 1""",
                          (owner, case_id, request_id, supplier_id)).fetchone()
        if last:
            previous = json.loads(last["details"])
            if previous.get("conflicts") == ["reply_limit"]:
                return {"id": last["id"], **previous}, True
        problem = "reply_limit"
    elif len(pdf_bytes or b"") > MAX_QUOTE or len(text) > 32000:
        problem = "over_limit"
    elif size + len(pdf_bytes or b"") + len(text.encode("utf-8")) > MAX_BYTES:
        problem = "storage_limit"
    elif pdf_bytes == b"":
        problem = "unreadable"

    if not problem:
        try:
            data, raw = inspect(text=text, pdf_bytes=pdf_bytes, case=case,
                                supplier_id=supplier_id, minimum_date=minimum_date,db=db,owner=owner,day=day)
        except InvalidStateTransitionError:
            raise
        except (ValueError, OSError):
            # An unreadable scan or an unsafe text cannot be submitted as evidence.
            # Its cover, filename and content must not become an alternative source.
            problem = "unreadable"
    if problem:
        data, raw = _unavailable(case, supplier_id, problem), b""
    entry = identity()
    db.execute("""INSERT INTO ob_review_responses VALUES(?,?,?,?,?,?,?,?,?,?)""", (
        entry, owner, case_id, request_id, supplier_id, mid, data["received_at"],
        attempt if problem else data["sha256"], raw,
        json.dumps(data, ensure_ascii=False, allow_nan=False)))
    if data["cover_sha256"]:
        db.execute("INSERT INTO ob_review_covers VALUES(?,?)", (entry, text.encode("utf-8")))
    return {"id": entry, **data}, False
