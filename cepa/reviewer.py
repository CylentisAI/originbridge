"""Minimum disclosure, route-specific reading copies for a human reviewer.

Build from an explicit field list. The signed private dossier also commits to the
hash of each copy. No raw notes, quote text, costing or session link is embedded.
"""
from __future__ import annotations

import base64
import hashlib
from functools import lru_cache
import io
import json
from pathlib import Path
from typing import Literal

from pydantic import Field
from pypdf import PdfReader

from cepa.controls import INDIA_CERTIFICATE_SERVICE
from cepa.models import SourceInput
from cepa.receipt import sign_manifest
from cepa.schedules import calendar_day

STATIC = Path(__file__).parent / "static"
SOURCES = {
    "chamber": [
        (
            "Dubai Chambers · Certificate of Origin",
            "غرف دبي · شهادة المنشأ",
            "https://www.dubaichambers.com/en/issuing-a-certificate-of-origin",
        ),
        (
            "Dubai Chambers Resolution 7/2024 · Arts. 2–4",
            "قرار غرف دبي 7 لسنة 2024 · المواد 2–4",
            "https://dlp.dubai.gov.ae/Legislation%20Reference/2024/DC%20Board%20of%20Directors%20Resolution%20No."
            "%20%287%29%20of%202024%20Approving%20%20Issuing%20Certificates%20of%20Origin.html",
        ),
    ],
    "india": [
        ("UAE · Certificate of Origin for India", "الإمارات · شهادة منشأ للهند", INDIA_CERTIFICATE_SERVICE),
        (
            "UAE–India CEPA · Chapter 3",
            "اتفاقية الإمارات والهند · الفصل الثالث",
            "https://www.moet.gov.ae/documents/20121/1347101/Final%20Agreement_UAE%20India%20CEPA.pdf#page=37",
        ),
        (
            "UAE · Certificate service",
            "الإمارات · خدمة إصدار الشهادة",
            "https://www.trade.gov.ae/web/guest/w/issue-a-certificate-of-origin-1",
        ),
    ],
}
DocKind = Literal["chamber", "origin"]


class CorrectionFile(SourceInput):
    format: Literal["OriginBridge/return/1"]
    case_id: str = Field(pattern="^OB-[A-F0-9]{24}$")
    version: int = Field(ge=1, le=10)
    scope: DocKind
    copy_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    items: list[str] = Field(min_length=1, max_length=64)
    note: str = Field(max_length=500, default="")
    differences: list[str] = Field(default_factory=list, max_length=5)


class CorrectionImport(SourceInput):
    revision: int = Field(ge=1)
    request: CorrectionFile
    confirmed: bool


class EvidenceLocator(SourceInput):
    item: str = Field(min_length=1, max_length=100)
    reference: str = Field(min_length=2, max_length=100)
    page: int = Field(strict=True, ge=1, le=9999)


class ReturnResponse(SourceInput):
    revision: int = Field(ge=1)
    confirmed: bool
    sources: list[EvidenceLocator] = Field(default_factory=list, max_length=64)


def _declaration(c, q):
    """Only quote a known, generated declaration sentence, never the price page."""
    if q["source"] != "sample_pdf" or not q.get("origin_declaration_valid_until"):
        return None
    binary = base64.b64decode(c["_sample_pdfs"][str(q["index"])])
    if hashlib.sha256(binary).hexdigest() != q["sha256"]:
        raise ValueError("The declaration source changed. Review a fresh quote.")
    sentence = f"Origin declaration valid until {q['origin_declaration_valid_until']}."
    for page, obj in enumerate(PdfReader(io.BytesIO(binary)).pages, 1):
        text = obj.extract_text()
        if "Sample declaration of origin" in text and sentence in text and c["case_id"] in text:
            return {"page": page, "excerpt": sentence}
    return None


def offer_history(c):
    q = c["latest_quote"]
    rows = []
    for row in c["quotes"]:
        if row["supplier_id"] != q["supplier_id"]:
            continue
        selected = q["index"] == row["index"]
        replacement = (row.get("evidence_review") or {}).get("replacement")
        cited = None if replacement else _declaration(c, row)
        expiry = row.get("origin_declaration_valid_until")
        status = (
            "selected"
            if selected
            else "expired"
            if expiry and calendar_day(expiry) < calendar_day(c["ship_by"])
            else "missing"
            if not row["origin_declaration_attached"]
            else "superseded"
        )
        rows.append(
            {
                "number": row["index"] + 1,
                "source": row["source"],
                "sha256": row["sha256"],
                "status": status,
                "valid_to": expiry,
                "citation": cited,
                # Price evidence stays tied to the quote. A later declaration
                # has its own hash and cannot be cited as a line on that PDF.
                **({"replacement": [
                    {k: evidence[k] for k in ("reference", "page", "page_basis", "valid_until", "sha256",
                                              "received_at", "source")}
                    for evidence in replacement
                ]} if replacement else {}),
                "same_terms": not selected
                and row["lead_time_days"] == q["lead_time_days"]
                and row["quoted_price_aed"] == q["quoted_price_aed"],
            }
        )
    return rows


def _document_fields(c, scope):
    """The case's comparison rows are the sole source for a 'match' label."""
    s = c["shipment"]
    sources, rows = [], []

    def item(
        key,
        en,
        ar,
        help_en,
        help_ar,
        *,
        source=None,
        field=None,
        expected=None,
        comparison=None,
        status="needed",
        value=None,
    ):
        page = None
        if source is not None:
            doc = s["supporting_docs"][source]
            page = doc.get("field_pages", {}).get(field, doc.get("source_page"))
            value = doc.get(field)
            status = "reported" if value and str(value).strip() else "needed"
            if (
                status == "reported"
                and comparison
                and any(
                    check["doc_id"] == doc["doc_id"] and check["field"] == comparison and check["passed"]
                    for check in c["doc_audit"]["comparisons"]
                )
            ):
                status = "match"
            key = f"d{source}.{key}"
        rows.append(
            {
                "id": key,
                "title": [en, ar],
                "hint": [help_en, help_ar],
                "source": source,
                "field": field,
                "page": page,
                "expected": expected,
                "value": value,
                "status": status,
            }
        )

    for i, doc in enumerate(s["supporting_docs"]):
        kind = doc["doc_type"]
        if kind not in ("commercial_invoice", "bill_of_lading", "packing_list"):
            continue
        if scope == "chamber" and kind == "packing_list":
            continue
        sources.append(
            {
                "id": i,
                "kind": kind,
                "reference": doc["doc_id"],
                "page": doc.get("source_page"),
                "basis": doc.get("evidence_status", "fields"),
            }
        )
        if kind == "commercial_invoice":
            item(
                "issuer",
                "Exporter trade name",
                "الاسم التجاري للمصدّر",
                "Compare the invoice with the exporter’s registered name. Check any third-party invoicing.",
                "قارن اسم المصدّر بالاسم المسجل وتحقق من فواتير الطرف الثالث.",
                source=i,
                field="doc_issuer_name",
                comparison="Exporter trade name",
                expected=s["exporter_name"],
            )
            item(
                "date",
                "Invoice issue date",
                "تاريخ إصدار الفاتورة",
                "Check the issue date against the actual application date. Application date unavailable here.",
                "قارن التاريخ بتاريخ تقديم الطلب الفعلي، وهو غير متوفر هنا.",
                source=i,
                field="doc_issue_date",
            )
            item(
                "origin",
                "Country of origin",
                "بلد المنشأ",
                "Check the country printed on the invoice. The exporter’s location alone cannot establish origin.",
                "راجع بلد المنشأ على الفاتورة. لا يكفي عنوان المصدّر لتحديد المنشأ.",
                source=i,
                field="doc_origin_country",
                comparison="Declared origin",
                expected=s.get("declared_origin_country"),
            )
            item(
                "buyer",
                "Invoice consignee",
                "المرسل إليه في الفاتورة",
                "Compare spelling with the shipment and the application.",
                "قارن الاسم بالشحنة والطلب.",
                source=i,
                field="doc_consignee",
                comparison="Consignee",
                expected=s["consignee_name"],
            )
            item(
                "hs",
                "Product classification",
                "تصنيف المنتج",
                "Compare the supplied HS digits with the shipment. Confirm the classification separately.",
                "قارن أرقام التصنيف المرفقة مع الشحنة وتحقق من التصنيف بشكل مستقل.",
                source=i,
                field="doc_hs_code",
                comparison="HS classification",
                expected=s["product_hs_code"],
            )
        elif kind == "bill_of_lading":
            item(
                "transport",
                "Transport consignee",
                "المرسل إليه في بوليصة الشحن",
                "Check the carrier’s bill and route where applicable.",
                "راجع البوليصة ومسار النقل عند الاقتضاء.",
                source=i,
                field="doc_consignee",
                expected=s["consignee_name"],
                comparison="Consignee",
            )
        else:
            item(
                "weight",
                "Packing list · net kg",
                "قائمة التعبئة · الوزن بالكيلوغرام",
                "Check weight against the shipment record.",
                "قارن الوزن بسجل الشحنة.",
                source=i,
                field="doc_net_weight_kg",
                expected=s["declared_net_weight_kg"],
                comparison="Net weight (kg)",
            )
    if scope == "chamber":
        item(
            "application",
            "Application and invoice copy",
            "الطلب ونسخة الفاتورة",
            "Check the actual consignor, consignee, issue date and goods against the submitted application.",
            "طابق المرسل والمرسل إليه وتاريخ الإصدار والبضائع مع الطلب المقدم.",
        )
        item(
            "membership",
            "Active membership",
            "عضوية سارية",
            "Confirm the exporter’s current Dubai Chambers membership.",
            "تحقق من سريان عضوية المصدّر في غرف دبي.",
        )
        item(
            "licence",
            "Licensed activities",
            "الأنشطة المرخّصة",
            "Check that the exporter’s licence covers these goods.",
            "تأكد من أن الرخصة تغطي هذه البضائع.",
        )
        item(
            "factory",
            "UAE production evidence",
            "إثبات الإنتاج في الإمارات",
            "For a UAE origin claim check the industrial licence or factory invoice as applicable.",
            "عند ادعاء منشأ إماراتي راجع الرخصة الصناعية أو فاتورة المصنع حسب الحالة.",
            status="conditional",
        )
        if s["third_country_transit"]:
            item(
                "transit",
                "Transit records",
                "مستندات العبور",
                "Identify the route. Check whether Dubai Customs transit records apply.",
                "حدد المسار وتحقق من الحاجة إلى مستندات العبور من جمارك دبي.",
                status="conditional",
            )
    else:
        if s["destination_corridor"] == "UAE-IN":
            item(
                "registration",
                "Factory approval and registration",
                "اعتماد المصنع وتسجيله",
                "Confirm factory qualification and registration with the competent UAE authority.",
                "تحقق من تأهيل المصنع وتسجيله لدى الجهة المختصة في الإمارات.",
            )
            item(
                "purchase",
                "Factory purchase evidence",
                "مستند الشراء من المصنع",
                "For a trading company, check the applicable purchase evidence from the qualified factory.",
                "للشركة التجارية تحقق من مستند الشراء من المصنع المؤهل.",
                status="conditional",
            )
        item(
            "production",
            "Production and costing records",
            "سجلات الإنتاج والتكلفة",
            "Request process, quantity and cost evidence through an authorised channel. Costs are withheld here.",
            "اطلب أدلة التصنيع والكمية والتكلفة عبر قناة مخولة. لا تظهر التكاليف هنا.",
        )
        if c.get("review_basis") == "current_materials":
            item(
                "materials",
                "Evidence for the current inputs",
                "أدلة المواد الحالية",
                "The exporter reports checking the originals. Verify each claimed origin, quantity and date.",
                "أفاد المصدّر بمراجعة الأصول. تحقق من منشأ كل مادة وكميتها وتاريخها.",
                status="reported",
            )
        else:
            item(
                "declaration",
                "Supplier declaration",
                "إقرار المورد",
                "Inspect the signed original and confirm the input, quantity, issuer and validity.",
                "افحص الأصل الموقع وتحقق من المدخل والكمية والجهة المصدرة والصلاحية.",
                value=c["latest_quote"]["origin_declaration_valid_until"],
                status="reported",
            )
        if s["third_country_transit"]:
            item(
                "transit",
                "Transport and non-alteration",
                "النقل وعدم التغيير",
                "Check the transit evidence and customs controls.",
                "راجع أدلة العبور والرقابة الجمركية.",
            )
    return sources, rows


def project(c, scope):
    """Produce exactly one audience's copy. A return must point to this exact edition."""
    s, v = c["shipment"], c["verdict"]
    sources, rows = _document_fields(c, scope)
    route = "chamber" if scope == "chamber" else "india" if s["destination_corridor"] == "UAE-IN" else ""
    result = {
        "format": "OriginBridge/reviewer/1",
        "scope": scope,
        "case_id": c["case_id"],
        "version": c["version"],
        "created": c["events"][-1]["created_at"],
        "product": s["product_name"],
        "exporter": s["exporter_name"],
        "hs": s["product_hs_code"],
        "corridor": s["destination_corridor"],
        "ship_by": c["ship_by"],
        "documents": sources,
        "checks": rows,
        "links": SOURCES.get(route, []),
    }
    if scope == "origin" and c.get("review_basis") == "current_materials":
        result["basis"] = c["materials_review"]["mode"]
        result["materials"] = [
            {"line": b["line_id"], "input": b["description"], "country": b["origin_country"],
             "verified": b["origin_verified"], "expiry": b.get("declaration_expiry_date")}
            for b in s["bom_lines"]
        ]
    elif scope == "origin":
        prior = c["initial_verdict"]
        target = c["target_line_id"]
        old = next(b for b in c["original_shipment"]["bom_lines"] if b["line_id"] == target)
        new = next(b for b in s["bom_lines"] if b["line_id"] == target)
        result["change"] = {
            "line": target,
            "input": new["description"],
            "before": old["origin_country"],
            "after": new["origin_country"],
            "method": v["best_rvc_method"],
            "rule": v["psr_rule_code"],
            "old_method": prior["best_rvc_method"],
            "old_percent": prior["best_rvc_pct"],
            "new_percent": v["best_rvc_pct"],
            "threshold": v["best_rvc_required_pct"],
            "offers": offer_history(c),
            "basis": ("USER_ATTESTED" if c["latest_quote"]["evidence_review"].get("replacement")
                      else c["latest_quote"]["evidence_review"]["mode"]),
        }
    request = c.get("correction")
    if request and request["scope"] == scope:
        result["previous"] = {"version": request["version"], "copy_sha256": request["copy_sha256"]}
        for row in rows:
            if row["id"] in request["answers"]:
                row["answer"] = request["answers"][row["id"]]
    return result


def signed_copies(c):
    copies = {}
    for scope in ("chamber", "origin"):
        payload = project(c, scope)
        proof = sign_manifest(payload)
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
        copies[scope] = {"data": base64.b64encode(raw).decode("ascii"), "proof": proof}
    return copies


def seal_copies(case):
    """Freeze the downloadable readers too, so later UI releases cannot change an old copy."""
    copies = case["_copies"] = signed_copies(case)
    files = case["_reviewer_files"] = {}
    case["reviewer_hashes"] = {}
    for scope, envelope in copies.items():
        case["reviewer_hashes"][scope] = envelope["proof"]["payload_sha256"]
        files[f"{scope}.html"] = render_copy(envelope)[0]
        files[f"{scope}.json"] = json.dumps(envelope, separators=(",", ":"))
    case["reviewer_file_hashes"] = {
        name: hashlib.sha256(data.encode("utf-8")).hexdigest() for name, data in files.items()
    }


def inspect_request(c, copies, form: CorrectionFile):
    copy = copies.get(form.scope)
    if (
        form.case_id != c["case_id"]
        or form.version != c.get("version")
        or not copy
        or copy["proof"]["payload_sha256"] != form.copy_sha256
    ):
        raise ValueError("The request belongs to a different case, route or version. Use the latest copy.")
    if c["version"] >= 10:
        raise ValueError("Version limit reached. Start a new assessment.")
    snapshot = json.loads(base64.b64decode(copy["data"]))
    by_id = {row["id"]: row for row in snapshot["checks"]}
    if len(set(form.items)) != len(form.items) or not set(form.items) <= by_id.keys():
        raise ValueError("Choose distinct fields in the signed copy.")
    flags = set(form.differences)
    invoices = {d["id"] for d in snapshot["documents"] if d["kind"] == "commercial_invoice"}
    if (
        len(flags) != len(form.differences)
        or not flags <= set(form.items)
        or (flags and form.scope != "chamber")
        or any(by_id[k]["source"] not in invoices or not by_id[k]["value"] for k in flags)
    ):
        raise ValueError("Application differences must refer to selected, populated invoice fields.")
    # Copy labels and prior values only from the sealed edition, never from the return file.
    issues = []
    for key in form.items:
        row = by_id[key]
        source = row["source"]
        doc = next((d for d in snapshot["documents"] if d["id"] == source), {})
        issues.append(
            {k: row[k] for k in ("id", "title", "hint", "field", "source", "value")}
            | {"original_ref": doc.get("reference"), "original_page": row["page"]}
        )
    return {
        **form.model_dump(exclude={"items"}),
        "issues": issues,
        "pending": list(form.items),
        "answers": {},
    }


def import_request(c, req: CorrectionImport):
    if not req.confirmed:
        raise ValueError("Review the request before reopening.")
    c["correction"] = inspect_request(c, c.get("_copies", {}), req.request)
    c["history"].append(
        {"version": c["version"], "seal": c["seal_hash"], "at": c["events"][-1]["created_at"]}
    )
    c["version"] += 1
    for key in (
        "_copies",
        "_reviewer_files",
        "reviewer_file_hashes",
        "_dossier",
        "_receipt",
        "_pdf",
        "pdf_sha256",
        "reviewer",
        "reviewer_hashes",
    ):
        c.pop(key, None)
    c["seal_hash"] = None


def record_answers(c, reply: ReturnResponse):
    request = c.get("correction")
    if not reply.confirmed or not request or not request["pending"]:
        raise ValueError("Confirm each requested source before returning the copy.")
    docs = c["shipment"]["supporting_docs"]
    external = {r.item: r for r in reply.sources}
    needed = {row["id"] for row in request["issues"] if row["source"] is None}
    if len(external) != len(reply.sources) or set(external) != needed:
        raise ValueError("Provide a source reference and page for each requested supporting record.")
    if request.get("review_request") and "declaration" in needed:
        reviewed = request.get("resolved_evidence")
        proposed = external["declaration"]
        current = c.get("latest_quote") or {}
        attestation = current.get("evidence_review") or {}
        if (not reviewed or reviewed.get("request_id") != request["review_request"]
                or reviewed.get("quote_sha256") != current.get("sha256")
                or reviewed.get("line_id") != c["target_line_id"]
                or reviewed.get("sha256") != attestation.get("evidence_sha256")
                or not attestation.get("replacement")
                or (proposed.reference.strip(), proposed.page) != (reviewed.get("reference"), reviewed.get("page"))):
            raise ValueError("Inspect and reconcile the requested declaration in the review workspace first.")
    answers = {}
    for row in request["issues"]:
        if row["source"] is not None:
            doc = docs[row["source"]]
            ref = doc["doc_id"]
            page = doc.get("field_pages", {}).get(row["field"], doc.get("source_page"))
            value = doc.get(row["field"])
            if not page or not str(value or "").strip():
                raise ValueError("Supply the requested fields and page on " + ref + " before responding.")
        else:
            evidence = external[row["id"]]
            ref, page = evidence.reference.strip(), evidence.page
            if len(ref) < 2 or "\n" in ref or "\r" in ref:
                raise ValueError("Use a short document reference suitable for the recipient.")
        answers[row["id"]] = {
            "reference": ref,
            "page": page,
            "before": row["value"],
            "previous_ref": row["original_ref"],
            "previous_page": row["original_page"],
        }
    request.update(pending=[], answers=answers)


@lru_cache(maxsize=1)
def _fonts():
    styles = []
    path = STATIC / "fonts"
    for family, font, subset in (("DM", "dm-sans", "latin"), ("Noto", "noto-sans-arabic", "arabic")):
        binary = (path / f"{font}-{subset}-wght-normal.woff2").read_bytes()
        licence = (path / f"{font}-OFL.txt").read_text(encoding="utf-8")
        styles.append(
            f"/* {licence} */\n@font-face{{font-family:{family};font-weight:100 900;"
            f"src:url(data:font/woff2;base64,{base64.b64encode(binary).decode()}) format('woff2')}}"
        )
    return "\n".join(styles)


def render_copy(envelope, *, trusted_key=""):
    """Inline only the two trusted assets. Case fields are signed JSON, never markup."""
    style = _fonts() + (STATIC / "reviewer.css").read_text(encoding="utf-8")
    script = (STATIC / "reviewer.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    csp = (
        f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; "
        "connect-src 'none'; font-src data:; img-src data:; object-src 'none'; form-action 'none'; base-uri 'none'"
    )
    data = json.dumps(envelope, ensure_ascii=True).replace("<", "\\u003c")
    icon = base64.b64encode((STATIC / "logo.svg").read_bytes()).decode()
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}"><meta name="referrer" content="no-referrer">
<link rel="icon" href="data:image/svg+xml;base64,{icon}"><title>Evidence review · OriginBridge</title><style>{style}</style></head>
<body data-key="{trusted_key}"><div id="review"></div>
<noscript>Open this review in a browser with JavaScript enabled to check the signed copy.</noscript>
<script id="evidence" type="application/json">{data}</script><script>{script}</script></body></html>"""
    return html, csp + "; frame-ancestors 'none'"
