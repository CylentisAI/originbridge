"""Exporter-only reconciliation of an AED invoice to the declared export value.

A record is established by an owner action on a specific case. A raw shipment,
a suggested margin or a document caption cannot supply an attestation.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Annotated
import re

from pydantic import Field, field_validator

from cepa.commerce_ledger import Amount, Inputs, ZERO, cash, decimal, digest, public, read_model
from cepa.material_review import text_field
from cepa.schedules import as_of_today, calendar_day


# A positive entry has one direction. Each item is only the part on the
# applicable side of the named export point. No generic balancing entry.
LABELS = {
    "origin_transport": ("Transport to export point", "النقل إلى نقطة التصدير"),
    "origin_clearance": ("Export clearance", "التخليص للتصدير"),
    "loading": ("Handling and loading for export", "المناولة والتحميل للتصدير"),
    "freight": ("Freight after export loading", "أجرة الشحن بعد التحميل للتصدير"),
    "insurance": ("Insurance after export loading", "التأمين بعد التحميل للتصدير"),
    "delivery": ("Onward delivery and handling", "النقل والمناولة في الوجهة"),
    "unloading": ("Unloading at destination", "التفريغ في الوجهة"),
    "import_clearance": ("Import clearance fees", "رسوم التخليص عند الاستيراد"),
    "duty": ("Import duty in invoice", "رسم الاستيراد الوارد في الفاتورة"),
    "tax": ("Import tax in invoice", "ضريبة الاستيراد الواردة في الفاتورة"),
}
ADD = {"EXW", "FCA", "FAS"}
# Mandatory components must have amounts and evidence even if documented nil.
REQUIRED = {
    "EXW": ("origin_transport", "origin_clearance", "loading"),
    "FCA": ("loading",), "FAS": ("loading",),
    "CFR": ("freight",), "CPT": ("freight",),
    "CIF": ("freight", "insurance"), "CIP": ("freight", "insurance"),
    "DAP": ("freight",), "DPU": ("freight", "unloading"),
    "DDP": ("freight", "import_clearance", "duty", "tax"),
}
OPTIONAL = {
    "FCA": ("origin_transport",),
    "CFR": ("delivery", "unloading"), "CPT": ("delivery", "unloading"),
    "CIF": ("delivery", "unloading"), "CIP": ("delivery", "unloading"),
    "DAP": ("insurance", "delivery", "unloading"),
    "DPU": ("insurance", "delivery"), "DDP": ("insurance", "delivery", "unloading"),
}
MISSING = {
    "term": ("Check the declared sale term.", "راجع شرط البيع المصرّح به."),
    "invoice": ("Use one complete, non-draft commercial invoice.", "استخدم فاتورة تجارية واحدة مكتملة وليست مسودة."),
    "credit": ("Use one complete, non-draft letter of credit.", "استخدم اعتمادًا مستنديًا واحدًا مكتملًا وليس مسودة."),
    "ceiling": ("The credit is below the invoice. Reconcile the bank documents first.",
                "قيمة الاعتماد أقل من الفاتورة. طابق مستندات البنك أولاً."),
    "precision": ("Use positive AED amounts to the fils for the invoice, credit and FOB.",
                  "أدخل مبالغ موجبة بالدرهم حتى الفلس للفاتورة والاعتماد وقيمة فوب."),
    "exw": ("The EXW invoice differs from the declared ex-works price.",
            "تختلف قيمة فاتورة EXW عن سعر المصنع المصرّح به."),
    "conflict": ("The invoice or credit mentions an inconsistent amount, term or source. Check the original and correct the record.",
                 "يتضمن نص الفاتورة أو الاعتماد مبلغًا أو شرطًا أو مصدرًا متعارضًا. راجع المستند الأصلي وصحح السجل."),
}
Page = Annotated[int, Field(ge=1, le=9999)]


def _reference(value):
    text = text_field(value, 120)
    if (not re.search(r"[^\W_]", text) or re.fullmatch(
            r"n/?a|none|unknown|pending|tbd|draft|missing|yes|no|غير متوفر|مسودة|لا يوجد|لاحقا", text, re.I)):
        raise ValueError("Identify the specific evidence record. حدّد مرجع المستند الفعلي.")
    return text


class Entry(Inputs):
    kind: str
    amount_aed: Amount
    reference: str
    page: Page

    _locator = field_validator("reference")(_reference)


class Worksheet(Inputs):
    export_point: str
    reference: str
    page: Page
    entries: list[Entry] = Field(min_length=1, max_length=9)

    _fields = field_validator("export_point", "reference")(_reference)


def _terms(shipment):
    return shipment.incoterm.strip().upper()


_INVALID = re.compile(
    r"\b(?:pro[- ]?forma|draft invoice|preliminary invoice|do not use|not (?:genuine|valid|final)|"
    r"(?:invoice|credit|l/?c)\b[^\n.;·]{0,48}?\b(?:draft|void|withdrawn|revoked|invalid|cancelled|canceled|"
    r"superseded|incorrect|disputed|forged|no longer valid)|"
    r"(?:void|withdrawn|revoked|invalid|cancelled|canceled|superseded|disputed|forged) (?:the |this )?"
    r"(?:invoice|credit|l/?c)|مسود[ةه]|فاتور[ةه] (?:اولي[ةه]|مبدئي[ةه])|لا تعتمد|غير (?:صحيح|ساري|صالح)[ةه]?)\b"
)
_SALE_TERM = re.compile(
    r"(?:\b(?:incoterms?(?: 2020)?|(?:delivery|sale|trade) terms?|terms of (?:sale|delivery)|"
    r"شرط (?:البيع|التسليم))\s*(?::|=|is)?\s*|(?:^|[·;|؛\n]) *)"
    r"(exw|fca|fas|fob|cpt|cip|cfr|cif|dap|dpu|ddp)\b(?! (?:equivalent|basis|value|comparison)\b)"
)
_FIGURE = (
    r"\s*(?::|=|is)?\s*(?:aed|د\.?\s?ا\.?|درهم)?\s*"
    r"([0-9]+(?:[,٬][0-9]+)*(?:\.[0-9]+)?)(?![0-9])"
)
_AMOUNT = {
    "commercial_invoice": re.compile(
        r"\b(?:invoice (?:total|amount|value)|total (?:invoice|due|payable)|"
        r"(?:اجمالي|قيم[ةه]|مبلغ) الفاتور[ةه])\b" + _FIGURE
    ),
    "letter_of_credit": re.compile(
        r"\b(?:ceiling|(?:l/?c|credit) (?:limit|amount|value)|(?:سقف|قيم[ةه]|مبلغ) الاعتماد)\b" + _FIGURE
    ),
}


def _contradicts(doc, term):
    """Explicit negative evidence only. No document or amount is inferred."""
    from cepa.evidence_scope import declaration_conflicts, normal
    raw = normal(doc.text)
    if len(raw) > 96_000 or _INVALID.search(raw):
        return True
    if declaration_conflicts(raw) & {"wrong_lot", "denial_or_uncertainty"}:
        return True
    if any(found.upper() != term for found in _SALE_TERM.findall(raw)):
        return True
    for amount in _AMOUNT[doc.doc_type].findall(raw):
        if not re.fullmatch(r"(?:[0-9]{1,3}(?:[,٬][0-9]{3})+|[0-9]+)(?:\.[0-9]+)?", amount):
            return True
        canonical = amount.replace(",", "").replace("٬", "")
        if len(canonical) > 30 or decimal(canonical) != decimal(doc.doc_value_aed):
            return True
    return False


def source(shipment):
    """Check the evidence fields that precede the arithmetic.

    Document identity, dates, classification and all additional discrepancies
    remain independent controls. Never elevate a typed field to an issued file.
    """
    term = _terms(shipment)
    invoices = [d for d in shipment.supporting_docs if d.doc_type == "commercial_invoice"]
    credits = [d for d in shipment.supporting_docs if d.doc_type == "letter_of_credit"]
    if term == "FOB" or not (invoices or credits):
        return None

    def blocked(reason):
        return {"term": term, "error": reason, "help": list(MISSING[reason])}

    if term not in REQUIRED:
        return blocked("term")
    from cepa.controls import _missing
    for docs, reason in ((invoices, "invoice"), (credits, "credit")):
        if len(docs) != 1:
            return blocked(reason)
        doc = docs[0]
        if (not doc.doc_id.strip() or _missing(doc) or doc.evidence_status == "draft"
                or doc.doc_incoterm and doc.doc_incoterm.strip().upper() != term):
            return blocked(reason)
        if _contradicts(doc, term):
            return blocked("conflict")
    invoice, credit = invoices[0], credits[0]
    amounts = [decimal(v) for v in (invoice.doc_value_aed, credit.doc_value_aed, shipment.fob_value_aed)]
    if any(x <= ZERO or x != cash(x) for x in amounts):
        return blocked("precision")
    value, limit, fob = amounts
    if value > limit:
        return blocked("ceiling")
    if term == "EXW" and shipment.ex_works_value_aed is not None and decimal(shipment.ex_works_value_aed) != value:
        return blocked("exw")
    return public({
        "term": term, "invoice_id": invoice.doc_id, "invoice_aed": value,
        "invoice_page": invoice.field_pages.get("doc_value_aed", invoice.source_page),
        "term_page": invoice.field_pages.get("doc_incoterm", invoice.source_page),
        "credit_page": credit.field_pages.get("doc_value_aed", credit.source_page),
        "credit_id": credit.doc_id, "credit_aed": limit, "fob_aed": fob,
        "add": term in ADD,
        "entries": [{"kind": k, "label": list(LABELS[k]), "required": k in REQUIRED[term]}
                    for k in (*REQUIRED[term], *OPTIONAL.get(term, ()))],
    })


def calculate(data, sheet):
    """Validate exact positive-direction components and show any remaining gap."""
    if not data or data.get("error"):
        raise ValueError("Check the invoice and credit before reconciling. راجع الفاتورة والاعتماد أولًا.")
    term = data["term"]
    items = {v.kind: v for v in sheet.entries}
    allowed = {entry["kind"] for entry in data["entries"]}
    if (len(items) != len(sheet.entries) or not items.keys() <= allowed
            or not set(REQUIRED[term]) <= items.keys()):
        raise ValueError("Use each applicable charge once. Record and support any zero amount. "
                         "استخدم كل تكلفة منطبقة مرة واحدة ووثّق أي مبلغ صفري.")
    if data["invoice_page"] and data["invoice_page"] != sheet.page:
        raise ValueError("Use the recorded invoice page. استخدم صفحة الفاتورة المسجّلة.")
    amount = sum((v.amount_aed for v in sheet.entries), ZERO)
    reconciled = decimal(data["invoice_aed"]) + (amount if data["add"] else -amount)
    gap = decimal(data["fob_aed"]) - reconciled
    return public({"adjustments_aed": amount, "computed_aed": reconciled, "difference_aed": gap,
                   "has_zero": any(x.amount_aed == ZERO for x in items.values()), "balanced": gap == ZERO})


def identity(shipment, case):
    quote = case.get("latest_quote") or {}
    # Ignore moving discussion state and current-day assessment. Keep the
    # exact dated bill, quoted price, national classification and originals.
    anchors = {k: quote.get(k) for k in (
        "sha256", "supplier_id", "supplier_ids", "index", "quoted_price_aed", "lead_time_days",
        "origin_declaration_attached", "origin_denied", "origin_declaration_valid_until",
        "quote_valid_until", "source", "issues", "prompt_injection_flags", "line_refs", "case_refs",
        "supplier_refs", "received_at", "negotiated", "evidence_review",
    )}
    return digest("invoice-to-fob/1", case["case_id"], case["version"], case.get("target_line_id"),
                  case.get("selected_supplier_id"), shipment.model_dump(exclude={"assessment_date"}), anchors)


def review(shipment, case=None):
    """Only status and receipt fingerprint may accompany the signed control."""
    data = source(shipment)
    if data is None:
        return None
    if data.get("error"):
        return {"status": "blocked"}
    stored = (case or {}).get("_invoice_basis")
    if not stored:
        return {"status": "needed"}
    try:
        event = case["events"][stored["event_seq"] - 1]
        receipt = digest({k: v for k, v in stored.items() if k != "receipt_sha256"})
        complete = (
            stored.get("receipt_sha256") == receipt and event["event_type"] == "INVOICE_CONFIRMED"
            and event["seq"] == stored["event_seq"] and event["payload"]["receipt_sha256"] == receipt
            and stored.get("checked") is True and calendar_day(stored["checked_on"]) <= as_of_today()
            and stored.get("identity") == identity(shipment, case)
            and not any(row["event_type"] in {
                "DOCUMENTS_UPDATED", "CONSTRAINT_CHANGED", "QUOTE_RECEIVED", "CORRECTION_IMPORTED",
                "RULES_RECHECKED", "INVOICE_WITHDRAWN", "INVOICE_CONFIRMED",
            } for row in case["events"][stored["event_seq"]:])
        )
        if complete:
            sheet = read_model(Worksheet, deepcopy(stored["worksheet"]))
            if calculate(data, sheet)["balanced"]:
                return {"status": "confirmed", "receipt_sha256": receipt}
    except (KeyError, TypeError, ValueError, IndexError, ArithmeticError):
        pass
    return {"status": "stale"}
