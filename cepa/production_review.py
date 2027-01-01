"""Production evidence for the separation restriction in specific origin annexes.

Classifying a product and meeting a numerical input limit do not answer whether
the change itself was caused by separation. Never infer a production fact from
a commodity name. The exporter records a reviewed fact for an exact production
scope. The engine still tests the normal rule and all other requirements.
"""
from __future__ import annotations

import re

from cepa.national_data import digest
from cepa.models import ProcessRecord

# These are the exact signed editions already pinned in the country readers.
SOURCES = {
    "CL": ("f4968617edea19d5092d1e7c8983b1495d1fc7a1471d079e6278601c56c83b36", (6,)),
    "CD": ("a560513911a15b10db58aaa47e4bf2cb5e0aa1a2debf7507f1a179dd8c7f9fb3", (298, 299,)),
    "GE": ("a53d41b5e9656ceaef530d1a21c00184760fec5206bc26756a02c71df5ac14b3", (39,)),
    "MU": ("4382da3258bf437ee44393eb21207a7e7b1d1e7b5f50c5d5276ecabb7bf6b217", (64,)),
    "UA": ("2e61c667b7748ffccdb6b373961b31eac0ed3c4961ec93b209a571fcc8636747", (1262,)),
}
VERSION = "separation-2026-12-30.1"

PROMPT = (
    "Did separating material from a man-made mixture cause the tariff classification to change? "
    "Check the factory record. Reply PROCESS OTHER if that wasn’t the cause, PROCESS REACTION if the "
    "exception is documented, or PROCESS ONLY if there was no qualifying reaction. "
    "Add the page and reference, for example PROCESS OTHER 3 FACTORY-12.",
    "هل تغيّر التصنيف الجمركي بسبب فصل مادة من خليط اصطناعي؟ راجع سجل المصنع. "
    "أرسل «إنتاج آخر» إن لم يكن الفصل هو السبب، أو «إنتاج تفاعل» إن وُثّق الاستثناء، "
    "أو «إنتاج فصل» عند عدم وجود تفاعل مؤهّل. أضف الصفحة والمرجع، مثل «إنتاج آخر ٣ سجل المصنع».",
)
NOTICES = {
    "required": (
        "Check the production record for the separation restriction in Rule 7 before relying on the calculation.",
        "راجع سجل الإنتاج للتحقق من شرط الفصل في القاعدة 7 قبل الاعتماد على الحساب.",
    ),
    "stale": (
        "The production evidence belongs to a different bill or product. Check the new manufacturing record.",
        "يرتبط دليل الإنتاج بقائمة مواد أو منتج مختلف. راجع سجل التصنيع الجديد.",
    ),
    "source_review": (
        "The signed production rule or edition needs review. No automatic origin conclusion.",
        "يلزم فحص قاعدة الإنتاج الموقّعة أو إصدارها. لا توجد نتيجة منشأ آلية.",
    ),
    "separation_without_exception": (
        "The reported separation is barred by Rule 7. A change of heading or a higher local share cannot clear it.",
        "تمنع القاعدة 7 الاعتماد على الفصل المبيّن. لا يكفي تغيير البند أو رفع نسبة القيمة المحلية.",
    ),
    "exception_documented": (
        "The exporter reports evidence of the qualifying reaction for Rule 7. Check the evidence and location. "
        "Only the separate numerical or materials route is tested.",
        "أفاد المصدّر بوجود دليل على التفاعل المؤهل للقاعدة 7. تحقق من الدليل ومكان التفاعل. "
        "يقتصر الفحص على مسار القيمة أو المواد المستقل.",
    ),
    "not_caused_by_separation": (
        "The exporter reports that separation did not cause a classification change. Keep the production record.",
        "أفاد المصدّر بأن الفصل لم يتسبب في تغيّر التصنيف. احتفظ بسجل الإنتاج.",
    ),
}
ACCEPTED = {"not_caused_by_separation", "exception_documented"}
FINDINGS = {
    "other": "not_caused_by_separation",
    "reaction": "exception_documented",
    "only": "separation_without_exception",
    "آخر": "not_caused_by_separation",
    "اخر": "not_caused_by_separation",
    "تفاعل": "exception_documented",
    "فصل": "separation_without_exception",
}


def answer(phrase: str, scope: str):
    """Only a direct, unambiguous response to the current production question."""
    match = re.fullmatch(
        r"(?:(?:process)\s+(other|reaction|only)|(?:إنتاج|انتاج)\s+(آخر|اخر|تفاعل|فصل))"
        r"\s+(\d{1,4})\s+([^\r\n]{2,120})", phrase.strip(), flags=re.I)
    if not match or not 1 <= int(match[3]) <= 9999:
        return None
    choice = (match[1] or match[2]).casefold()
    return ProcessRecord(scope_sha256=scope, finding=FINDINGS[choice], page=int(match[3]), reference=match[4])


def applicable(r):
    return (r["country"] in SOURCES and r.get("exact") and r.get("line_sha256")
            and not r.get("trace_required") and not r.get("collisions") and not r.get("quota")
            and "28" <= r["code"][:2] <= "38")


def scope_key(shipment, r):
    """No reuse across bills, classifications, processes, input specifications or treaty editions.

    A price negotiation alone does not change the workshop's manufacturing method.
    """
    def identity(row):
        return (row.line_id, row.hs_code, row.description, row.packaging_role, row.is_indirect_material,
                [(i.hs_code, i.description) for i in row.sub_bom])
    return digest([VERSION, r["country"], r["code"], r["line_sha256"], SOURCES[r["country"]],
                   shipment.shipment_id, shipment.exporter_name, shipment.exporter_zone,
                   shipment.product_name, shipment.manufacturing_operation,
                   [identity(row) for row in shipment.bom_lines]])


def check(shipment, r, terms):
    """Return public status and source provenance. Do not copy the private reference."""
    edition, pages = SOURCES[r["country"]]
    links = [item for item in terms["sources"] if item.get("sha256") == edition and item.get("page") in pages]
    scope = scope_key(shipment, r)
    record = shipment.process_record
    if {item["page"] for item in links} != set(pages):
        finding = "source_review"
    elif not record:
        finding = "required"
    elif record.scope_sha256 != scope:
        finding = "stale"
    else:
        finding = record.finding
    local = r["country"] == "MU"
    note = ("The exception requires evidence from the producing Party." if local else
            "The exception requires evidence of a qualifying reaction in one or both Parties.",
            "يتطلب الاستثناء إثباتاً في الطرف المنتِج." if local else
            "يتطلب الاستثناء إثبات التفاعل المؤهل في أحد الطرفين أو كليهما.")
    result = dict(rule="Annex 3A · Rule 7", scope_sha256=scope, finding=finding, reported=finding in FINDINGS.values(),
                  required=finding not in ACCEPTED, question=finding in ("required", "stale"),
                  note=NOTICES[finding], place=note, sources=links)
    if record and result["reported"]:
        result.update(page=record.page, record_sha256=digest(record.model_dump()))
    return result
