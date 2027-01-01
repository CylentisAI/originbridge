"""Read-only projection and counterfactuals of independently checked signed editions.

Private input is always recovered from the signed dossier. Never serialise the
private record, raw text, approvals, prior purchase quotes or negotiation state
to a reviewer. Every projected field below is an explicit disclosure decision.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Literal

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import Field, model_validator

from cepa.case_store import (
    InvalidStateTransitionError, PermissionGateError, get_case_pack_artifacts,
)
from cepa.controls import review_documents
from cepa.economics import money
from cepa.engine import _evaluate_bom_math, bom_snapshot_hash, evaluate_shipment
from cepa.models import ShipmentInput, SourceInput
from cepa.origins import COUNTRY_CODES
from cepa.receipt import sign_manifest, verify_origin_receipt
from cepa.review_lots import isolate, lot_projection, selected_offer
from cepa.review_sources import material_notes
from cepa.schedules import calendar_day, hs_digits
from cepa.treaties import ALL_CORRIDORS, lookup_psr


class Change(SourceInput):
    """One unambiguous variation. No changes to the signed assessment or approvals."""
    kind: Literal["reject_origin", "exclude_declaration", "non_origin_country", "material_hs", "product_hs", "material_value",
                  "invoice_value", "customs_value", "fob_value", "ex_works_value", "declaration_expiry"]
    line_id: str | None = Field(default=None, min_length=1, max_length=80)
    lot_number: int | None = Field(default=None, ge=1, strict=True,
                                  description="Anonymous position in this signed line's checked allocation.")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$",
                                 description="Hypothetical non-party country code for a previously originating input.")
    hs: str | None = Field(default=None, pattern=r"^[0-9]{4}(?:\.?[0-9]){2,8}(?:[a-zA-Z]|/[0-9])?$")
    value_aed: float | None = Field(default=None, ge=0.01, le=1e13)
    doc_id: str | None = Field(default=None, min_length=1, max_length=250)
    expires: str | None = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def check(self):
        required = {
            "reject_origin": {"line_id"}, "exclude_declaration": {"line_id"},
            "non_origin_country": {"line_id", "country"},
            "material_hs": {"line_id", "hs"}, "product_hs": {"hs"},
            "material_value": {"line_id", "value_aed"}, "invoice_value": {"doc_id"},
            "customs_value": {"value_aed"}, "fob_value": {"value_aed"},
            "ex_works_value": {"value_aed"}, "declaration_expiry": {"line_id", "expires"},
        }[self.kind]
        if "lot_number" in self.model_fields_set:
            if "line_id" not in required:
                raise ValueError("A lot can only identify a material variation.")
            required = required | {"lot_number"}
        if self.model_fields_set - {"kind"} != required or any(getattr(self, k) is None for k in required):
            raise ValueError("Choose exactly the fields for this variation.")
        if self.kind == "material_hs" and len(hs_digits(self.hs)) not in {6, 8}:
            raise ValueError("Use the supported six or eight material digits.")
        if self.country is not None and self.country not in COUNTRY_CODES:
            raise ValueError("Choose a recognised country code.")
        if self.value_aed is not None and money(self.value_aed) != self.value_aed:
            raise ValueError("Use AED to two decimal places.")
        if self.expires:
            calendar_day(self.expires)
        return self


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compact(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def signed_projection(data):
    return {"data": base64.b64encode(compact(data)).decode(), "proof": sign_manifest(data)}


def check_projection(envelope, *, expected_key, expected_hash):
    proof = envelope["proof"]
    raw = base64.b64decode(envelope["data"], validate=True)
    if (proof["algorithm"] != "Ed25519" or proof["public_key_hex"] != expected_key or
            proof["payload_sha256"] != expected_hash or _hash(raw) != expected_hash):
        raise ValueError("Reader copy or signer mismatch.")
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(expected_key)).verify(
        bytes.fromhex(proof["signature_hex"]), raw)
    payload = json.loads(raw)
    if compact(payload) != raw:
        raise ValueError("Unrecognised reader payload.")
    return payload


def verified_edition(*, owner, case_id, version, seal, role):
    """Fail closed before showing even a summary, including on altered archival sidecars."""
    if not owner or not seal or role not in {"chamber", "origin", "calculation"}:
        raise PermissionGateError("A signed version and exact audience must be authorised.")
    pack = get_case_pack_artifacts(case_id, owner=owner, seal=seal)
    try:
        bundle = pack["receipt_bundle"]
        receipt, key = bundle["receipt"], bundle["public_key_hex"]
        source = json.loads(pack["dossier_text"])
        c = source["case"]
        shipment = source["shipment"]
        verdict = source["decision"]
        result = verify_origin_receipt(
            dossier_text=pack["dossier_text"], receipt=receipt, public_key_hex=key,
            expected_bom_sha256=verdict["bom_sha256"], pdf_bytes=base64.b64decode(pack["pdf_b64"], validate=True))
        if (not result["valid"] or result["dossier_sha256"] != seal
                or c["case_id"] != case_id or c["version"] != version
                or source["schema"] != "OriginBridge/decision-record/1"
                or receipt["status"] != "approved_simulation_record"
                or receipt["rulebook_sha256"] != verdict["rulebook_sha256"]
                or receipt["verdict_status"] != verdict["status"]
                or receipt["corridor"] != shipment["destination_corridor"]):
            raise ValueError("Signed edition mismatch.")
        audience = "chamber" if role == "chamber" else "origin"
        envelope = pack["reviewer_copies"][audience]
        payload = check_projection(envelope, expected_key=key, expected_hash=c["reviewer_hashes"][audience])
        if (payload["case_id"] != case_id or payload["scope"] != audience or payload["version"] != version
                or payload["format"] != "OriginBridge/reviewer/1"):
            raise ValueError("Wrong copy.")
        artifacts = pack["reviewer_files"]
        if set(c["reviewer_file_hashes"]) != set(artifacts) or not all(
                _hash(artifacts[name].encode()) == digest for name, digest in c["reviewer_file_hashes"].items()):
            raise ValueError("Changed reviewer files.")
        if json.loads(artifacts[audience + ".json"]) != envelope:
            raise ValueError("Changed reviewer envelope.")
        if c.get("history") and c["history"][-1]["version"] != version - 1:
            raise ValueError("Unexpected predecessor.")
        integrity = {
            "valid": True, "edition": version, "profile": receipt["profile"],
            "key_mode": receipt["key_mode"], "key_sha256": receipt["key_sha256"],
            "matches_running_key": result["matches_running_key"],
            "issued_at": receipt["issued_at_utc"], "pdf_checked": True,
            "reader_files_checked": True, "copy_sha256": envelope["proof"]["payload_sha256"],
            "meaning": "Integrity under the recorded key. Verify the fingerprint independently. No proof of issuer, origin, filing or relief.",
        }
        return {"role": role, "copy": payload, "integrity": integrity, "envelope": envelope,
                "private": source, "seal": seal}
    except Exception as exc:
        # Do not expose paths, personal information or document excerpts in a verification error.
        raise InvalidStateTransitionError("Signed edition integrity check failed. Use the archived original.") from exc


def _pick(source, fields):
    return {k: source[k] for k in fields.split() if k in source}


def _rule(verdict):
    # No financial inputs are returned by this projection.
    row = _pick(verdict, "treaty_name treaty_citation psr_rule_code rule_logic ctc_required ctc_passed "
                         "de_minimis_applied tariff_treatment tariff_staging_label screening_date rulebook_sha256")
    row["evidence"] = _pick(verdict["evidence"], "version retrieved as_of exact_tariff_line psr_supported "
                                              "sources schedule notification payload_sha256 national legal_controls entry_date_basis")
    if verdict.get("effective_ctc_passed") is not None:
        row["ctc_passed"] = verdict["effective_ctc_passed"]
    if "national" in row["evidence"]:
        # The private explorer may include a customs-value scenario.
        row["evidence"]["national"] = {k:v for k,v in row["evidence"]["national"].items() if k!="comparison"}
    return row


def _support(source):
    """Release document IDs and assessed fields, never free text or LC terms."""
    documents = []
    for doc in source["shipment"]["supporting_docs"]:
        item = _pick(doc, "doc_id doc_type evidence_status source_page")
        available = ("doc_hs_code doc_net_weight_kg doc_origin_country doc_issue_date doc_expiry_date "
                     "doc_incoterm doc_issuer_country")
        if doc["doc_type"] == "commercial_invoice":
            available += " doc_value_aed"
        item["fields"] = [
            {"field": key, "value": value, "page": doc.get("field_pages", {}).get(key, doc.get("source_page"))}
            for key, value in _pick(doc, available).items() if value is not None
        ]
        item["linked_materials"] = list(doc.get("referenced_line_ids", []))
        item["checked"] = [_pick(check, "field passed") for check in source["case"]["doc_audit"]["comparisons"]
                           if check["doc_id"] == doc["doc_id"]]
        item["location"] = "shipment.supporting_docs." + doc["doc_id"]
        documents.append(item)
    return documents


def _supporting_claim(edition):
    """Use the selected quote's signed hash, never whatever happens to be newest."""
    copy = edition["copy"]
    try:
        choice, quote = selected_offer(edition)
    except ValueError as exc:
        raise InvalidStateTransitionError("The selected quote reference cannot be verified.") from exc
    attestation = quote.get("evidence_review") or {}
    locator = choice.get("citation") or {}
    row = {
        "line_id": copy["change"]["line"], "source": choice["source"], "received_at": quote["received_at"],
        "sha256": choice["sha256"], "number": choice["number"], "valid_to": choice.get("valid_to"),
        "page": locator.get("page"), "excerpt": locator.get("excerpt"),
        "basis": copy["change"]["basis"], "verified_by_issuer": False,
        "location": f"case.quotes[{choice['number'] - 1}].origin_declaration_valid_until",
    }
    if edition["role"] == "calculation":
        row["reference"] = attestation.get("reference")
        row["page"] = row["page"] or attestation.get("page")
        row["prior_quote_sha256"] = quote.get("price_basis_sha256")
        row["receipt_sha256"] = attestation.get("evidence_sha256")
    if choice.get("replacement"):
        records = choice["replacement"]
        earliest = min(records, key=lambda r: r["valid_until"])
        row.update(earliest, prior_quote_sha256=choice["sha256"], replacement=records,
                   location=f"case.quotes[{choice['number'] - 1}].evidence_review.replacement")
    lots = lot_projection(edition)
    if lots is not None:
        # The earliest date governs the combined line. Its reference, page
        # and hash belong to just one piece of evidence, not the whole line.
        row.update(lots=lots, reference=None, page=None, excerpt=None, source=choice["source"],
                   sha256=choice["sha256"], received_at=quote["received_at"])
        row.pop("page_basis", None)
    return row


def _bill_attestation(edition):
    """Bind the current-materials copy to the signed bill, without releasing the private locator."""
    private, copy = edition["private"], edition["copy"]
    record = private["case"]
    review = record.get("materials_review") or {}
    rows = [{"line": m["line_id"], "input": m["description"], "country": m["origin_country"],
             "verified": m["origin_verified"], "expiry": m.get("declaration_expiry_date")}
            for m in private["shipment"]["bom_lines"]]
    checks = [r for r in copy["checks"] if r["id"] == "materials"]
    if (record.get("target_line_id") is not None or record.get("quotes") or "change" in copy or not rows
            or copy.get("basis") != "USER_ATTESTED" or review.get("mode") != copy["basis"]
            or review.get("version") != copy["version"] or review.get("bom_sha256") != private["decision"]["bom_sha256"]
            or copy.get("materials") != rows or len(checks) != 1):
        raise InvalidStateTransitionError("The attested materials do not match this signed edition.")
    answer = checks[0].get("answer") or {}
    if answer and (answer.get("reference"), answer.get("page")) != (review.get("reference"), review.get("page")):
        raise InvalidStateTransitionError("The returned materials locator does not match the checked bill.")
    return {"source": "current_materials", "basis": copy["basis"], "checked_on": review["checked_on"],
            "reference_scope": "bill", "reference": answer.get("reference"), "page": answer.get("page"),
            "page_basis": "reported" if answer else None, "received_at": None, "verified_by_issuer": False}


def _materials(edition):
    source, role = edition["private"], edition["role"]
    shipment = source["shipment"]
    evidence = source["decision"]["evidence"]
    policy = evidence.get("legal_controls")
    recorded = (evidence.get("material_test") or {}).get("assignments", [])
    treatments = {a["line"]: a["treatment"] for a in recorded}
    allowed = ALL_CORRIDORS[shipment["destination_corridor"]].allowed_origin_countries
    direct = source["case"].get("review_basis") == "current_materials"
    linked = _bill_attestation(edition) if direct else _supporting_claim(edition)
    result = []
    for i, row in enumerate(shipment["bom_lines"]):
        focal = not direct and row["line_id"] == linked["line_id"]
        if not direct and not focal and role != "calculation":
            continue
        item = _pick(row, "line_id description origin_country origin_verified declaration_expiry_date packaging_role")
        item["provisions"] = material_notes(shipment["destination_corridor"], row, policy=policy,
                                             sources=evidence.get("sources", []))
        item["is_focus"] = focal
        item["treatment"] = (
            "transport" if row.get("packaging_role") == "transport" else
            "indirect" if row.get("is_indirect_material") else
            "unknown" if not row.get("origin_country") else
            "non_originating" if row["origin_country"] not in allowed else
            "originating" if row["origin_verified"] else "unknown")
        if prior := treatments.get(row["line_id"]):
            item["legal_treatment"] = prior
            item["treatment"] = {
                "domestic":"originating", "cumulation":"originating", "indirect":"indirect",
                "third_country":"non_originating", "ignored":"disregarded",
            }.get(prior, "unknown")
        item["evidence"] = linked if focal else {
            "location": f"shipment.bom_lines[{i}].source_reference",
            "reference": row.get("source_reference"), "source": "submitted_field",
            "page": None, "received_at": None, "verified_by_issuer": False,
            "valid_to": row.get("declaration_expiry_date"),
        }
        if direct:
            # An answer to the bill check is never an authenticated per-line declaration.
            item["evidence"] = dict(linked, line_id=row["line_id"],
                                    location=f"shipment.bom_lines[{i}].origin_verified",
                                    valid_to=row.get("declaration_expiry_date"))
        if role == "calculation":
            item.update(_pick(row, "hs_code packaging_role cost_aed currency cost_foreign"))
        result.append(item)
    return result


def _assessment(s, v, audit, *, hypothetical=False):
    """Keep an unpriceable rate absent and distinguish eligibility from duty spread."""
    from cepa.commerce_ledger import TERMS
    rule = _rule(v)
    supported = bool(v["evidence"].get("psr_supported"))
    priced = bool(v["economics"].get("available"))
    available = bool(priced and v["status"] == "QUALIFIES")
    comparison = _pick(v["economics"], "available comparison_aed preference_aed comparison_pct preference_pct "
                                     "comparison_with_surcharge_pct preference_with_surcharge_pct "
                                     "buyer_gross_aed assumed_surcharge_pct basis_aed comparison_basis reason "
                                     "lower_duty_rule lower_duty_aed published_spread_aed")
    # Older records carried a gross duty comparison called buyer_gross_aed.
    # Never assign that amount to a party without a recorded allocation.
    gross = v["economics"].get("gross_duty_difference_aed", comparison.get("buyer_gross_aed"))
    recorded = v["economics"].get("duty_payer")
    payer = recorded if recorded in ("buyer", "seller") else None
    term = (s.get("incoterm") or "").strip().upper()
    invoice_basis = audit.get("invoice_basis")
    # Only the signed, checked non-FOB document record can make this statement.
    # The owner-only bridge, its references and the underlying amounts stay private.
    receipt = invoice_basis.get("receipt_sha256") if isinstance(invoice_basis, dict) else None
    reconciled = (not hypothetical and term in TERMS and term != "FOB"
                  and audit.get("release_ready") is True
                  and isinstance(receipt, str) and bool(re.fullmatch(r"[a-f0-9]{64}", receipt))
                  and invoice_basis.get("status") == "confirmed")
    spread = gross if available else None
    comparison.update(duty_payer=payer, incoterm=term if term in TERMS else None,
                      gross_duty_difference_aed=gross if priced else None,
                      conditional_duty_difference_aed=spread,
                      conditional_buyer_saving_aed=spread if payer == "buyer" else None,
                      conditional_seller_saving_aed=spread if payer == "seller" else None)
    comparison["model_only"] = True
    checks = v["rvc_checks"] if supported else []
    return {
        "mode": "hypothetical" if hypothetical else "signed",
        "verdict": v["status"], "hs": v["product_hs_code"], "headline": v["headline"],
        "dates": _pick(s, "assessment_date expected_shipment_date expected_import_date"), "rule": rule,
        "material_test": v["evidence"].get("material_test") if supported else None,
        "coverage": v["coverage_tier"], "bom_sha256": v["bom_sha256"],
        "rvc": _pick(v, "best_rvc_pct best_rvc_method best_rvc_required_pct rvc_shortfall_pct rvc_shortfall_aed")
               if checks else None,
        "methods": [_pick(r, "method computed_pct required_pct passed citation explanation") for r in checks],
        "import_screen": v["evidence"].get("import_screen") if supported else None,
        "shift": {**_pick(v, "ctc_required ctc_failed_lines de_minimis_applied de_minimis_limit_pct de_minimis_pct_used"),
                  "ctc_passed":rule["ctc_passed"], "weight_control":v["evidence"].get("weight_control")} if supported and v["ctc_required"] != "NONE" else None,
        "manufacture": _pick(s, "manufacturing_operation confirmed_final_manufacture_uae"),
        "insufficient_operation": v["insufficient_operation_triggered"],
        "costs": {**_pick(s, "fob_value_aed ex_works_value_aed customs_value_aed direct_labor_aed direct_overhead_aed"),
                  **_pick(v, "originating_materials_aed non_originating_materials_aed "
                             "bilateral_cumulation_aed unverified_materials_aed indirect_neutral_excluded_aed")},
        "economics": comparison,
        "documents": {**_pick(audit, "overall_status release_ready docs_checked checks_passed checks_total "
                                      "absent_documents missing_fields drafts"),
                      **({"invoice_basis": {"status": "confirmed", "receipt_sha256": receipt}} if reconciled else {}),
                      "mismatches": [_pick(row, "code category doc_ids") for row in audit["discrepancies"]]},
        "unresolved": v["unresolved"][:32],
        "origin_screen_passed": v["status"] == "QUALIFIES",
        "originals_authenticated": False,
        "filing_allowed": False,
    }


def duty_context(calculation):
    """Explain an expiry or a hold from the released edition, without a fresh lookup.

    Only the calculation grant carries a signed assessment. The printed
    schedules, date checks and source links must belong to that same reading.
    A rate observation never supplies an importer election or a duty amount.
    """
    if not calculation or calculation.get("mode") != "signed":
        return None
    row = calculation["rule"]["evidence"].get("national") or {}
    dates = calculation["dates"]
    day = dates.get("expected_import_date") or dates.get("expected_shipment_date")
    code = calculation["hs"]
    held = (row.get("shipment_scope") == "origin_only" and calculation["economics"].get("available") is False)
    window = (row.get("shipment_outlook") or {}).get("cet_window") or {}
    temporary = (row.get("country") == "EAEU" and row.get("shipment_scope") == "forecast"
                 and calculation["economics"].get("available") is True and window.get("expired") is False)
    notice = row.get("surveillance") or {}
    document_check = (row.get("corridor") == "UAE-TR" and row.get("country") == "TR"
                      and notice.get("code") == code and notice.get("as_of") == day)
    if (not day or not code or row.get("as_of") != day or row.get("display_code") != code
            or not (held or temporary or document_check)):
        return None
    messages, provisions = [], []

    def note(source, en, ar):
        if not source or not source.get("title") or not source.get("url", "").startswith("https://"):
            return
        label = source["title"]
        if source.get("page"):
            label += f" · PDF {source['page']}"
        provisions.append(dict(reference=label, url=source["url"], en=en, ar=ar))

    def guidance(key):
        words = row.get(key)
        if isinstance(words, (list, tuple)) and len(words) == 2 and all(isinstance(s, str) and s for s in words):
            messages.append(words)

    if document_check:
        guidance("shipment_notice")
        if any(notice.get("exceptions") or ()):
            messages.append(notice["exceptions"])
        note(notice.get("source"), "Check the surveillance document independently of the origin test.",
             "تحقق من وثيقة المراقبة بشكل مستقل عن فحص المنشأ.")
    elif row.get("country") == "JO" and row.get("corridor") == "UAE-JO":
        jo = row.get("jo_shipment") or row.get("jo_gazette") or {}
        if jo.get("apply_rate") is not False or jo.get("crosswalk") is not False:
            return None
        ref = next((s for s in jo.get("sources", ()) if s.get("page") == 10 and "2.3" in s.get("title", "")), None)
        if not ref:
            return None
        guidance("next")
        if jo.get("format") == "declaration":
            messages.append(("This declaration code does not select a ten-digit treaty line.",
                             "لا يحدّد رمز البيان هذا بنداً من عشرة أرقام في الاتفاقية."))
        else:
            messages.append(("The printed line does not establish the eleven-digit declaration code.",
                             "لا يثبت البند المطبوع رمز البيان الجمركي المكوّن من أحد عشر رقماً."))
        messages.append(("Check GAFTA separately. If it already gives zero duty, CEPA adds no customs duty saving.",
                         "تحقّق من معاملة المنطقة العربية الكبرى (GAFTA) على حدة. إذا كان الرسم صفراً فلا توفر الشراكة رسوماً جمركية إضافية."))
        note(ref, "Check the covered goods and exclusions in Articles 2.3–2.4.",
             "راجع السلع المشمولة والاستثناءات في المادتين 2.3 و2.4.")
        claim = next((s for s in jo.get("sources", ()) if s.get("page") == 50 and "7.25" in s.get("title", "")), None)
        note(claim, "Check the claim at clearance with the importer.",
             "تحقّق مع المستورد من طلب المعاملة عند التخليص.")
    elif row.get("country") == "EAEU" and row.get("corridor") == "UAE-EAEU":
        ee = row.get("eaeu") or {}
        if ee.get("code") != code or ee.get("on") != day:
            return None
        common, wto = ee.get("statutory") or {}, ee.get("wto") or {}
        term = common.get("note") or {}
        if window:
            if (term.get("scope") != "temporary" or term.get("end") != window.get("through")
                    or term.get("number") != window.get("number") or window.get("expired") != held
                    or not term.get("end") or (day > term["end"]) != held):
                return None
            guidance("shipment_notice")
            note(term.get("source"), "The temporary tariff note has a final inclusive day.",
                 "تحدّد ملاحظة التعرفة آخر يوم لسريان الرسم المؤقت وتشمله.")
        elif wto and ee.get("issue") in {"election", "projection"}:
            guidance("next")
            if (ee["issue"] == "election" and common.get("active") and wto.get("date_in_scope")
                    and ee.get("date_in_scope") and wto.get("code") == code):
                ordinary, alternative = common.get("general_pct"), wto.get("alternative_pct")
                if ordinary is not None and alternative is not None:
                    messages.append((f"The EAEU common tariff is {ordinary:g}% and the separate Kazakhstan WTO list shows {alternative:g}%.",
                                     f"التعرفة المشتركة للاتحاد الأوراسي {ordinary:g}٪ وقائمة كازاخستان لمنظمة التجارة العالمية {alternative:g}٪ بشروط منفصلة."))
                    note(term.get("source") if term.get("applied") else common.get("source"),
                         "Common tariff before other charges.", "التعرفة المشتركة قبل الرسوم الأخرى.")
                else:
                    messages.append(("Check any minimum, units and currency before comparing the rates.",
                                     "تحقّق من الحد الأدنى والوحدات والعملة قبل مقارنة الرسوم."))
            else:
                messages.append(("Recheck the EAEU tariff and Kazakhstan WTO list for the import date.",
                                 "أعد التحقّق من التعرفة الأوراسية وقائمة كازاخستان لمنظمة التجارة العالمية في تاريخ الاستيراد."))
            messages.append(("Confirm conditional release and onward movement under Article 3. No route was selected.",
                             "تحقّق من الإفراج المشروط والنقل اللاحق وفق المادة 3. لم يُحدَّد مسار."))
            sources = wto.get("sources") or []
            note(sources[0] if sources else None, "Check the separate Kazakhstan entry and any footnote.",
                 "راجع بند كازاخستان المنفصل وأي حاشية مرتبطة به.")
            protocol = next((s for s in sources if "Article 3 " in s.get("title", "")), None)
            note(protocol, "Article 3(3–5) distinguishes conditional release from payment under the common tariff.",
                 "تميّز المادة 3 في الفقرات 3–5 بين الإفراج المشروط ودفع الرسم وفق التعرفة المشتركة.")
        elif ee.get("issue") in {"mixed", "margin", "units"}:
            guidance("shipment_notice" if row.get("shipment_notice") else "next")
            note((ee.get("implementation") or {}).get("source"),
                 "Check the implementing schedule for the date of entry.",
                 "راجع جدول التنفيذ في تاريخ الاستيراد.")
            if ee["issue"] == "margin":
                refs = ee.get("sources") or []
                clause = next((s for s in refs if s.get("page") == 6 and "2.5" in s.get("title", "")), None)
                note(clause, "Article 2.5(3) addresses the relative preference after an ordinary rate reduction.",
                     "تتناول المادة 2.5(3) هامش التفضيل النسبي بعد خفض الرسم العادي.")
            else:
                note(common.get("source"), "Check the ordinary tariff and the required measurement unit.",
                     "راجع التعرفة العادية ووحدة القياس المطلوبة.")
        else:
            guidance("next")
    else:
        guidance("shipment_notice" if row.get("shipment_notice") else "next")
    if not messages:
        return None
    lead = f"HS {code} · {day} · "
    return lead + " ".join(x[0] for x in messages), lead + " ".join(x[1] for x in messages), provisions


def evidence(edition):
    """Only released fields reach the browser, chat citations, downloads and MCP."""
    source = edition["private"]
    role = edition["role"]
    fields = {"role": role, "copy": edition["copy"], "integrity": edition["integrity"]}
    if role != "chamber":
        fields.update(rule=_rule(source["decision"]), materials=_materials(edition))
    if role == "calculation":
        fields.update(documents=_support(source),
                      calculation=_assessment(source["shipment"], source["decision"], source["case"]["doc_audit"]))
    return fields


def calculate(edition, change):
    if edition["role"] != "calculation":
        raise PermissionGateError("A calculation grant is required for a counterfactual.")
    spec = Change.model_validate(change)
    signed = edition["private"]
    base = ShipmentInput.model_validate(signed["shipment"])
    prior = signed["decision"]
    if bom_snapshot_hash(base) != prior["bom_sha256"]:
        raise InvalidStateTransitionError("The running model cannot replay this archived input without migration.")
    fields = base.model_dump()
    line = None
    if spec.line_id is not None:
        line = next((x for x in fields["bom_lines"] if x["line_id"] == spec.line_id), None)
        if line is None:
            raise ValueError("Choose a material from this edition.")
    kind = spec.kind
    assumptions = []
    effects = []
    delta = None
    lot = None
    if spec.lot_number is not None:
        if not prior["evidence"].get("psr_supported"):
            raise ValueError("A supported product rule is required for a lot trial.")
        line, lot = isolate(edition, fields, line, spec.lot_number)
        assumptions.append("other_lots_unchanged")
    if kind == "non_origin_country":
        treaty, psr = lookup_psr(base.destination_corridor, base.product_hs_code, base.import_day())
        parties = treaty.allowed_origin_countries
        if not psr.supported or not prior["evidence"].get("psr_supported"):
            raise ValueError("A supported product rule is required for this trial.")
        if spec.country in parties:
            raise ValueError("A country assumption cannot create or confirm a party origin claim.")
        if (line["origin_country"] not in parties or not line["origin_verified"]
                or line["is_indirect_material"] or line["packaging_role"] == "transport" or line.get("sub_bom")):
            raise ValueError("Choose one direct input with a recorded party origin claim.")
        # The evaluator counts this input as non-originating and retests any
        # required tariff shift. The signed evidence cannot travel with it.
        field, old, new = "origin_country", line["origin_country"], spec.country
        line.update(origin_country=new, origin_verified=False, declaration_expiry_date=None, source_reference="")
        effects.append("previous_declaration_inapplicable")
        assumptions.append("non_party_unverified")
    elif kind in {"reject_origin", "exclude_declaration", "declaration_expiry"}:
        treaty, _ = lookup_psr(base.destination_corridor, base.product_hs_code, base.import_day())
        if line["origin_country"] not in treaty.allowed_origin_countries or not line["origin_verified"]:
            raise ValueError("Choose an input with an originating claim.")
        if line["is_indirect_material"] or line["packaging_role"] == "transport":
            raise ValueError("This material does not use that declaration in the value test.")
        field = "origin_verified"
        old = line[field]
        if kind == "declaration_expiry":
            field, old = "declaration_expiry_date", line["declaration_expiry_date"]
            line[field] = spec.expires
            threshold = max(calendar_day(base.assessment_date), calendar_day(base.expected_shipment_date))
            if calendar_day(spec.expires) < threshold:
                effects.append("expired_by_assessment_or_shipment")
        elif kind == "exclude_declaration":
            effects.append("declaration_excluded")
            line["declaration_expiry_date"] = None
        else:
            effects.append("origin_disputed")
        if effects:
            # Unknown origin is held and counted against the screen by the engine.
            # No artificial country or implied new certificate is ever supplied.
            line["origin_verified"] = False
            assumptions.append("counted_as_unverified")
        new = line[field]
    elif kind == "material_hs":
        field, old, new = "hs_code", line["hs_code"], spec.hs
        line[field] = new
        assumptions.append("origin_unchanged")
    elif kind == "material_value":
        field, old, new = "cost_aed", line["cost_aed"], spec.value_aed
        delta = money(new - old)
        line.update(cost_aed=new, currency="AED", cost_foreign=None)
        assumptions.append("price_and_valuation_unchanged")
    elif kind == "invoice_value":
        invoices = [d for d in base.supporting_docs if d.doc_type == "commercial_invoice" and d.doc_id == spec.doc_id]
        if len(invoices) != 1 or not invoices[0].doc_value_aed:
            raise ValueError("Select a single commercial invoice with an AED value.")
        invoice = invoices[0]
        if ((invoice.doc_incoterm or "").upper() != "FOB" or base.incoterm.upper() != "FOB"
                or invoice.evidence_status == "draft"):
            raise ValueError("Only a supplied non-draft FOB invoice can stand in for this FOB estimate.")
        field, old, new = "fob_value_aed", base.fob_value_aed, invoice.doc_value_aed
        fields[field] = new
        assumptions.append("invoice_fob_only")
    else:
        field = {"product_hs": "product_hs_code", "customs_value": "customs_value_aed",
                 "fob_value": "fob_value_aed", "ex_works_value": "ex_works_value_aed"}[kind]
        if kind == "product_hs":
            from cepa.national import destination_key
            if not destination_key(base.destination_corridor, spec.hs)[0]:
                raise ValueError("Use the destination's printed classification and check character.")
            fields.pop("parts_heading", None)
        old, new = fields[field], spec.hs or spec.value_aed
        fields[field] = new
        if kind == "customs_value":
            assumptions.append("fob_unchanged")
    if kind != "customs_value":
        assumptions.append("customs_value_unchanged")
    if new == old:
        assumptions.append("same_input")
    revised = ShipmentInput.model_validate(fields)
    v = evaluate_shipment(revised)
    actual = v.model_dump()
    audit = review_documents(revised, v.contradictions)
    t, psr = lookup_psr(revised.destination_corridor, revised.product_hs_code, revised.import_day())
    math = _evaluate_bom_math(revised, t, psr, revised.bom_lines, {c.line_id for c in v.contradictions})
    before = _assessment(signed["shipment"], prior, signed["case"]["doc_audit"])
    after = _assessment(revised.model_dump(), actual, audit, hypothetical=True)
    if before["documents"].get("invoice_basis"):
        # A signed reconciliation applies only to that approved edition.
        # Never imply a new approval for the scenario, even at unchanged duty.
        assumptions.append("invoice_basis_unconfirmed")
        after["documents"]["release_ready"] = False
    if kind == "non_origin_country" or (lot and effects):
        # Keep actual document-field checks, while explicitly withholding
        # evidentiary support for a changed claim or withdrawn declaration.
        after["documents"]["release_ready"] = False
        after["documents"]["origin_review_required"] = True
    after["math_passed"] = math["psr_passed"] if psr.supported else None
    if kind != "product_hs" and v.rulebook_sha256 != prior["rulebook_sha256"]:
        assumptions.append("rulebook_changed")
    if prior["evidence"].get("payload_sha256") != v.evidence.get("payload_sha256"):
        assumptions.append("schedule_changed")
    old_relief = before["economics"]["conditional_duty_difference_aed"]
    new_relief = after["economics"]["conditional_duty_difference_aed"]
    return {
        "mode": "hypothetical", "version": edition["copy"]["version"],
        "copy_sha256": edition["integrity"]["copy_sha256"], "change": spec.model_dump(exclude_none=True),
        "field": field, "old": old, "new": new, "assumptions": assumptions,
        "before": before, "after": after, "declaration_findings": effects,
        "origin_evidence_held": bool(effects or v.contradictions),
        "previous_conditional_exposure_aed": old_relief if old_relief is not None and new_relief is None else None,
        "change_in_conditional_relief_aed": (money(new_relief - old_relief)
                                            if old_relief is not None and new_relief is not None else None),
        "material_cost_delta_aed": delta,
        **({"lot": lot} if lot else {}),
    }


def compare(earlier, later):
    """Diff released fields by stable field/line ID. Never diff private dictionary paths."""
    if (earlier["copy"]["case_id"] != later["copy"]["case_id"] or earlier["role"] != later["role"]
            or earlier["copy"]["version"] >= later["copy"]["version"]):
        raise ValueError("Select an earlier shared edition of this case.")
    predecessors = later["private"]["case"].get("history", [])
    if not any(r["version"] == earlier["copy"]["version"] and r["seal"] == earlier["seal"] for r in predecessors):
        raise InvalidStateTransitionError("The signed edition does not identify this predecessor.")
    left, right = evidence(earlier), evidence(later)
    changes = []
    comparable_lots = []

    def add(section, field, before, after, reference=None):
        if before != after:
            changes.append({"section": section, "reference": reference, "field": field,
                            "before": before, "after": after})

    def by_key(section, old_rows, new_rows, key, fields):
        old, new = ({item[key]: item for item in rows} for rows in (old_rows, new_rows))
        for ref in sorted(set(old) | set(new)):
            for field in fields.split():
                add(section, field, old.get(ref, {}).get(field), new.get(ref, {}).get(field), ref)

    for k in ("hs", "product", "ship_by", "corridor", "exporter"):
        add("shipment", k, left["copy"].get(k), right["copy"].get(k))
    by_key("document", left["copy"]["documents"], right["copy"]["documents"], "id", "reference page basis kind")
    by_key("check", left["copy"]["checks"], right["copy"]["checks"], "id", "page status value expected answer")
    if "materials" in left:
        old, new = left["materials"], right["materials"]
        by_key("material", old, new, "line_id", "description treatment legal_treatment origin_country hs_code "
               "origin_verified declaration_expiry_date cost_aed packaging_role")
        before = next((r for r in old if r["is_focus"]), None)
        after = next((r for r in new if r["is_focus"]), None)
        if before and after and before["line_id"] == after["line_id"]:
            first, last = before["evidence"], after["evidence"]
            # Ordinals are local to one signed choice. Separate negotiated
            # orders can both have a lot 1 without it being the same input.
            if first.get("lots") and last.get("lots") and first["sha256"] == last["sha256"]:
                by_key("lot", first["lots"], last["lots"], "number",
                       "valid_to reference page source sha256 received_at cost_aed")
                comparable_lots = [{"number": a["number"], "earlier": a, "revised": b}
                                   for a, b in zip(first["lots"], last["lots"], strict=True)]
        by_key("source", [dict(r["evidence"], line_id=r["line_id"]) for r in old],
               [dict(r["evidence"], line_id=r["line_id"]) for r in new], "line_id",
               "sha256 reference page source excerpt basis received_at receipt_sha256 checked_on")
        add("origin", "basis", left["copy"].get("basis"), right["copy"].get("basis"))
        for k in ("new_percent", "method", "threshold"):
            add("origin", k, left["copy"].get("change", {}).get(k), right["copy"].get("change", {}).get(k))
        for k in ("rulebook_sha256", "psr_rule_code", "treaty_citation", "ctc_passed", "tariff_treatment"):
            add("rule", k, left["rule"][k], right["rule"][k])
        for k in ("version", "payload_sha256", "as_of"):
            add("schedule", k, left["rule"]["evidence"].get(k), right["rule"]["evidence"].get(k))
    if "calculation" in left:
        x, y = left["calculation"], right["calculation"]
        for k in ("verdict", "bom_sha256", "insufficient_operation"):
            add("calculation", k, x[k], y[k])
        for section in ("costs", "economics", "manufacture"):
            for k in sorted(set(x[section]) | set(y[section])):
                add(section, k, x[section].get(k), y[section].get(k))
        add("document", "invoice_basis", x["documents"].get("invoice_basis"), y["documents"].get("invoice_basis"))
        by_key("support", left["documents"], right["documents"], "doc_id",
               "doc_type source_page fields evidence_status linked_materials")
    def highlights(row):
        data = {"signed_on": row["integrity"]["issued_at"]}
        if "materials" in row and "materials" in row["copy"]:
            claim = row["materials"][0]["evidence"]
            data.update(material_count=len(row["materials"]), basis=row["copy"]["basis"],
                        source=claim["source"], reference=claim["reference"], page=claim["page"],
                        page_basis=claim["page_basis"], reference_scope="bill", checked_on=claim["checked_on"])
        elif "materials" in row:
            focal = next(r for r in row["materials"] if r["is_focus"])
            source = focal["evidence"]
            data.update(line_id=focal["line_id"], expiry=source["valid_to"], source=source["source"],
                        reference=source.get("reference"), page=source.get("page"),
                        page_basis=source.get("page_basis"),
                        rvc_pct=row["copy"]["change"]["new_percent"])
        if "calculation" in row:
            assessment = row["calculation"]
            data.update(verdict=assessment["verdict"],
                        saving_aed=assessment["economics"]["conditional_duty_difference_aed"],
                        duty_payer=assessment["economics"]["duty_payer"],
                        comparison_basis=assessment["economics"].get("comparison_basis"))
        return data

    return {"mode": "signed_comparison", "from": left["integrity"], "to": right["integrity"],
            "earlier": highlights(left), "revised": highlights(right),
            "changes": changes, "shared_fields_only": True, "linked": True,
            **({"lots": comparable_lots} if comparable_lots else {})}


def verify_release(edition):
    """Independent verifier packet, with the original portable copy and any supplemental disclosure separate."""
    result = {"integrity": edition["integrity"], "reader": edition["envelope"]}
    if edition["role"] in {"origin", "calculation"}:
        # A supplemental disclosure is signed at time of access. Do not imply the
        # private approver signed this derived presentation byte for byte.
        result["supplement"] = signed_projection({
            "format": "OriginBridge/derived-review/1", "scope": edition["role"],
            "source_copy_sha256": edition["integrity"]["copy_sha256"],
            "source_key_sha256": edition["integrity"]["key_sha256"],
            "edition": edition["copy"]["version"], "shared": evidence(edition),
        })
    return result


def review_draft(edition):
    data = evidence(edition)
    copy = data["copy"]
    fields = [{"item": row["id"], "title": row["title"], "status": row["status"], "value": row["value"],
               "page": row.get("page"), "answer": row.get("answer")} for row in copy["checks"]]
    return {"format": "OriginBridge/review-memo/1", "draft": True, "signed": False,
            "case_id": copy["case_id"], "version": copy["version"], "role": edition["role"],
            "source_copy_sha256": edition["integrity"]["copy_sha256"],
            "source_issued_at": edition["integrity"]["issued_at"],
            "shipment": _pick(copy, "product hs corridor ship_by"), "items": fields,
            "open_items": [r["item"] for r in fields if not r["answer"] and r["status"] != "match"],
            **{k: data[k] for k in ("materials", "rule", "calculation", "documents") if k in data},
            "notice": "Unsigned working memo. Original documents and issuing authority verification remain outstanding."}
