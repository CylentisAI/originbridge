"""Limited reviewer hand-off and explicit, versioned exporter decisions inside chat."""
from __future__ import annotations

from cepa.case_store import get_case_pack_artifacts
from cepa.channel_policy import Plan, permission, valid_gate
from cepa.reviewer import CorrectionFile, EvidenceLocator, inspect_request
from cepa.documents import DocumentChange, DocumentEdit
from cepa.schedules import calendar_day

SCOPES = {
    "chamber copy": "chamber",
    "origin copy": "origin",
    "نسخة الغرفة": "chamber",
    "نسخة المنشأ": "origin",
}


def _label(value):
    return " ".join(str(value or "").split())[:115]


def preview(c, owner, exercise, raw):
    """A return file is untrusted. Only take labels, values and locations from our signed edition."""
    if not c["has_pack"] or len(raw) > 32000:
        raise ValueError
    form = CorrectionFile.model_validate_json(raw)
    copies = get_case_pack_artifacts(c["case_id"], owner=owner)["reviewer_copies"]
    matched = inspect_request(c, copies, form)
    gate = permission(c, exercise, "reopen")
    gate["request"] = form.model_dump()
    en, ar = [], []
    for item in matched["issues"]:
        diff = item["id"] in form.differences
        en.append("• " + item["title"][0] + (" · application differs" if diff else ""))
        ar.append("• " + item["title"][1] + (" · اختلاف مع الطلب" if diff else ""))
    scope = "الغرفة" if form.scope == "chamber" else "المنشأ"
    # Notes are untrusted and can contain instructions. Do not turn them into commands or quote them.
    note = " There is also an unverified note in the return file." if form.note else ""
    note_ar = " توجد ملاحظة غير متحقق منها في ملف الطلب." if form.note else ""
    return Plan(
        "review_return",
        f"This {form.scope} request matches v{form.version}. Check the sender separately.{note}\n"
        + "\n".join(en)
        + f"\n\nOpen v{form.version+1} for corrections? I’ll keep the sealed v{form.version}.",
        f"يطابق طلب {scope} الإصدار {form.version}. تحقق من هوية المرسل بشكل مستقل.{note_ar}\n"
        + "\n".join(ar)
        + f"\n\nهل أفتح الإصدار {form.version+1} للتصحيح؟ ستبقى النسخة السابقة محفوظة.",
        gate,
    )


def _field_value(field, value):
    if field == "doc_net_weight_kg":
        return float(value)
    if field == "doc_issue_date":
        return calendar_day(value).isoformat()
    if field == "doc_origin_country":
        return value.upper()
    return value.strip()


def changes(c, sources):
    """Apply values only to the exact fields named by the verified copy, after confirmation."""
    rows, external = {}, []
    for item in c["correction"]["issues"]:
        source = sources.get(item["id"])
        if not source:
            continue
        index, field = item["source"], item["field"]
        if index is None:
            external.append(source)
            continue
        doc = c["shipment"]["supporting_docs"][index]
        value = _field_value(field, source["reference"])
        page = source["page"]
        if value == doc.get(field) and page == doc.get("field_pages", {}).get(field, doc.get("source_page")):
            continue
        values = rows.setdefault(
            index,
            {
                "kind": doc["doc_type"],
                "doc_id": doc["doc_id"],
                "index": index,
                "evidence_status": doc["evidence_status"],
                "field_pages": {},
            },
        )
        values[field] = value
        values["field_pages"][field] = page
    if not rows:
        return None, external
    edit = DocumentEdit(
        revision=c["revision"], changes=[DocumentChange.model_validate(v) for v in rows.values()]
    )
    return edit, external


def answer_plan(c, exercise, prior=None, new=None):
    """Gather missing source locators one at a time. References alone cannot confirm or reseal."""
    correction = c["correction"]
    if correction.get("review_request") and "declaration" in correction.get("pending", []):
        return Plan(
            "respond_to_reviewer",
            "A replacement declaration is required. Open Review in Export operations to inspect each lot, "
            "resolve conflicts and recheck the assessment. A page reference alone cannot clear this request.",
            "يلزم إقرار بديل. افتح المراجعة في عمليات التصدير لفحص كل كمية وتسوية التعارضات وإعادة التقييم. "
            "لا يكفي رقم الصفحة وحده لإغلاق هذا الطلب.",
        )
    sources = {}
    if prior and prior.get("type") in {"source", "respond"} and valid_gate(c, exercise, prior):
        sources.update(prior["sources"])
    if new:
        entry = EvidenceLocator.model_validate(new)
        if not entry.reference.strip() or "\n" in entry.reference:
            raise ValueError
        sources[entry.item] = entry.model_dump()
        changes(c, sources)  # Validate the typed field before advancing the interview.
    en, ar = [], []
    for item in correction["issues"]:
        idx, title = item["id"], item["title"]
        if item["source"] is None:
            if idx not in sources:
                gate = permission(c, exercise, "source")
                gate.update(sources=sources, item=idx)
                return Plan(
                    "locate_evidence",
                    f"For “{title[0]}”, send the page number and a reference safe to share with this reviewer. "
                    f"Use SOURCE {gate['code']} followed by the page number and document reference. "
                    "Leave out prices and private notes.",
                    f"لبند «{title[1]}» أرسل رقم الصفحة ومرجعاً مناسباً للمشاركة دون أسعار أو ملاحظات خاصة. "
                    f"اكتب مرجع {gate['code']} ثم رقم الصفحة ومرجع المستند.",
                    gate,
                )
            row = sources[idx]
            ref, page, value = row["reference"], row["page"], ""
        else:
            doc = c["shipment"]["supporting_docs"][item["source"]]
            ref = doc["doc_id"]
            page = doc.get("field_pages", {}).get(item["field"], doc.get("source_page"))
            value = _label(doc.get(item["field"]))
            if idx in sources:
                page = sources[idx]["page"]
                value = _label(_field_value(item["field"], sources[idx]["reference"]))
            elif not page or not value or idx in correction.get("differences", []):
                gate = permission(c, exercise, "source")
                gate.update(sources=sources, item=idx)
                fmt = {"doc_issue_date": " (YYYY-MM-DD)", "doc_origin_country": " (ISO-2)"}.get(
                    item["field"], ""
                )
                return Plan(
                    "locate_evidence",
                    f"Check “{title[0]}”{fmt} on {_label(ref)}. The current entry is {value or 'missing'}. "
                    f"Type SOURCE {gate['code']} followed by the page number and exact field value from the original. "
                    "I’ll show your changes before applying them.",
                    f"راجع بند «{title[1]}»{fmt} في {_label(ref)}. القيمة الحالية {value or 'غير متوفرة'}. "
                    f"أرسل مرجع {gate['code']} ثم رقم الصفحة والقيمة كما وردت في الأصل. سأعرض التغييرات قبل تطبيقها.",
                    gate,
                )
        diff = idx in correction.get("differences", [])
        detail = (" · " + value if value else "") + " · " + _label(ref)
        en.append(f"• {title[0]}{detail} p.{page}" + (" · verify application difference" if diff else ""))
        ar.append(f"• {title[1]}{detail} ص {page}" + (" · تحقق من اختلاف الطلب" if diff else ""))
    gate = permission(c, exercise, "respond")
    gate["sources"] = sources
    return Plan(
        "confirm_sources",
        "Check these references against the originals.\n"
        + "\n".join(en)
        + "\n\nConfirm to apply and recheck, or type RESET SOURCES. Sealing requires a separate decision.",
        "طابق المراجع التالية مع الأصول.\n"
        + "\n".join(ar)
        + "\n\nأكّد للتطبيق والفحص أو أرسل «إعادة المراجع». يتطلب الختم موافقة منفصلة.",
        gate,
    )
