"""Cross-document evidence control used at intake, analysis and final review."""
from decimal import Decimal

from cepa.models import ShipmentInput
from cepa.schedules import as_of_today, calendar_day

INDIA_CERTIFICATE_SERVICE = (
    "https://www.moet.gov.ae/en/w/%D8%B4%D9%87%D8%A7%D8%AF%D8%A9-%D9%85%D9%86%D8%B4%D8%A3-%D9%84%D9%84%D9%87%D9%86%D8%AF"
)


DOCS = {
    "commercial_invoice": "Commercial invoice",
    "packing_list": "Packing list",
    "bill_of_lading": "Bill of lading",
    "letter_of_credit": "Letter of credit",
}


REQUIRED = {
    "commercial_invoice": ("doc_hs_code", "doc_value_aed", "doc_consignee", "doc_incoterm"),
    "packing_list": ("doc_hs_code", "doc_net_weight_kg", "doc_consignee"),
    "bill_of_lading": ("doc_net_weight_kg", "doc_consignee"),
    "letter_of_credit": ("doc_value_aed", "doc_consignee", "doc_expiry_date"),
}
OWNERS = {
    "commercial_invoice": "Exporter", "packing_list": "Warehouse",
    "bill_of_lading": "Carrier", "letter_of_credit": "Trade finance",
}


INVOICE_STEP = " · reconcile the declared trade term to FOB"


def invoice_only_pending(audit: dict) -> bool:
    """A sequencing hint for corrections. Release still requires every check."""
    missing = audit.get("missing_fields") or ()
    return (
        audit.get("overall_status") == "INCOMPLETE"
        and audit.get("planning_allowed") is True and audit.get("release_ready") is False
        and (audit.get("invoice_basis") or {}).get("status") in {"needed", "stale"}
        and audit.get("present") == audit.get("required") == len(DOCS)
        and all(audit.get(k) == [] for k in ("absent_documents", "drafts", "discrepancies"))
        and bool(missing) and all(isinstance(k, str) and k.endswith(INVOICE_STEP) for k in missing)
    )


def _missing(doc):
    return [name for name in REQUIRED.get(doc.doc_type, ())
            if not getattr(doc, name) or not str(getattr(doc, name)).strip()]


def _checklist(docs, findings):
    conflicts = {key for item in findings for key in item["doc_ids"]}
    rows = []
    for kind, title in DOCS.items():
        sources = [doc for doc in docs if doc.doc_type == kind]
        draft = any(doc.evidence_status == "draft" for doc in sources)
        absent = sorted({name for doc in sources for name in _missing(doc)})
        status = ("missing" if not sources else "conflict" if any(doc.doc_id in conflicts for doc in sources)
                  else "draft" if draft else "incomplete" if absent else
                  "issued" if all(doc.evidence_status == "issued" for doc in sources) else "fields")
        rows.append({"kind": kind, "title": title, "owner": OWNERS[kind], "status": status,
                     "required": list(REQUIRED[kind]), "missing": absent,
                     "ids": [doc.doc_id for doc in sources]})
    return rows


def _parse(raw):
    if raw:
        try:
            return calendar_day(raw)
        except ValueError:
            return None
    return None


def _norm(text):
    return " ".join(text.casefold().split())


def review_documents(shipment: ShipmentInput, contradictions, *, case=None) -> dict:
    """Compare declared fields only. No extraction of missing documents or bank certification."""
    docs = shipment.supporting_docs
    invoice = None
    if docs and shipment.incoterm.strip().upper() != "FOB":
        from cepa import invoice_basis
        invoice = invoice_basis.review(shipment, case)
    today = _parse(shipment.assessment_date) or as_of_today()
    needed = max(today, _parse(shipment.expected_shipment_date) or today)
    from cepa.national import destination_key, document_key
    corridor = shipment.destination_corridor
    ship_hs, ship_control = destination_key(corridor, shipment.product_hs_code)
    # Suggest a refinement only when every supplied classification agrees. Adopting
    # it requires a new calculation with the actual, exporter-selected code.
    codes = {d.doc_id: document_key(corridor, d.doc_hs_code, shipment.import_day())
             for d in docs if d.doc_hs_code}
    refinements = {code for code in codes.values() if len(code) > 6 and code.startswith(ship_hs)}
    proposal = None
    if len(ship_hs) == 6 and len(refinements) == 1 and set(codes.values()) <= refinements | {ship_hs}:
        candidate = next(iter(refinements))
        proposal = {"hs": candidate, "doc_ids": [doc for doc, code in codes.items() if code == candidate]}
    findings, comparisons, missing_fields = [], [], []
    seen = set()
    observations = {}
    line_ids = {line.line_id for line in shipment.bom_lines}

    def check(doc_id, code, passed, category, expected, found, fix="Reconcile the source documents with the exporter."):
        comparisons.append({"doc_id": doc_id, "field": category, "passed": bool(passed)})
        if not passed:
            findings.append({"code": code, "severity": "REVIEW", "category": category, "doc_ids": [doc_id],
                             "expected": str(expected), "found": str(found), "fix_action": fix})

    baseline_weight = shipment.declared_net_weight_kg
    baseline_consignee = shipment.consignee_name
    for doc in docs:
        key, kind = doc.doc_id, doc.doc_type
        if not key.strip() or _norm(key) in seen:
            check(key, "DUPLICATE_ID", False, "Document ID", "Unique reference", key)
        seen.add(_norm(key))
        if kind == "material_test_report" and not doc.observations:
            check(key, "MISSING_TEST_FIELDS", False, "Material report", "A linked test result", "Missing")
        for item in doc.observations:
            label = f"{item.line_id} · {item.property.replace('_', ' ')}"
            if item.line_id not in line_ids:
                check(key, "UNKNOWN_MATERIAL", False, label, "Existing input ID", item.line_id)
                continue
            observations.setdefault((item.line_id, label), []).append((key, item.value))
        for name in _missing(doc):
            missing_fields.append(f"{key} · {name.removeprefix('doc_').replace('_', ' ')}")
        if kind == "commercial_invoice":
            if doc.doc_issuer_name and not shipment.third_party_invoicing_declared:
                check(key, "INVOICE_EXPORTER", _norm(doc.doc_issuer_name) == _norm(shipment.exporter_name),
                      "Exporter trade name", shipment.exporter_name, doc.doc_issuer_name)
            if doc.doc_origin_country and shipment.declared_origin_country:
                check(key, "INVOICE_ORIGIN", doc.doc_origin_country == shipment.declared_origin_country,
                      "Declared origin", shipment.declared_origin_country, doc.doc_origin_country)
        if doc.doc_hs_code:
            checked = codes.get(key)
            given, control = destination_key(corridor, checked)
            matches = (len(given) == 6 and ship_hs.startswith(given)) or (
                given == ship_hs and (not control or not ship_control or control == ship_control))
            check(key, "HS_CODE_MISMATCH", bool(checked and matches),
                  "HS classification", ship_hs + (ship_control or ""), doc.doc_hs_code)
        if doc.doc_value_aed is not None and kind in {"commercial_invoice", "letter_of_credit"}:
            supplied = Decimal(str(doc.doc_value_aed))
            expected = Decimal(str(shipment.fob_value_aed))
            if shipment.incoterm.strip().upper() != "FOB":
                if invoice and invoice["status"] == "confirmed":
                    # The private worksheet checks the exact invoice-to-FOB
                    # calculation and the bank ceiling against that invoice.
                    label = "Credit ceiling" if kind == "letter_of_credit" else "Invoice to FOB"
                    comparisons.append({"doc_id": key, "field": label, "passed": True})
                else:
                    missing_fields.append(key + INVOICE_STEP)
            else:
                lc = kind == "letter_of_credit"
                check(key, "LC_CEILING" if lc else "INVOICE_AMOUNT", supplied >= expected if lc else supplied == expected,
                      "Credit ceiling" if lc else "Invoice value", expected, supplied)
        if doc.doc_net_weight_kg is not None:
            if baseline_weight is None:
                baseline_weight = doc.doc_net_weight_kg
                missing_fields.append("Shipment · declared weight")
            check(key, "WEIGHT_MISMATCH", abs(baseline_weight - doc.doc_net_weight_kg) <= 0.001,
                  "Net weight (kg)", baseline_weight, doc.doc_net_weight_kg)
        if doc.doc_incoterm:
            check(key, "INCOTERM_CONFLICT", _norm(shipment.incoterm) == _norm(doc.doc_incoterm),
                  "Trade term", shipment.incoterm, doc.doc_incoterm)
        if doc.doc_consignee:
            if not baseline_consignee:
                baseline_consignee = doc.doc_consignee
                missing_fields.append("Shipment · consignee")
            check(key, "CONSIGNEE_SPELLING_MISMATCH", _norm(baseline_consignee) == _norm(doc.doc_consignee),
                  "Consignee", baseline_consignee, doc.doc_consignee)
        if doc.doc_expiry_date:
            expires = _parse(doc.doc_expiry_date)
            proof = kind in {"origin_declaration_self_cert", "certificate_of_origin", "supplier_declaration"}
            through = max(needed, shipment.import_day()) if proof else needed
            check(key, "VALIDITY_WINDOW", expires and expires >= through,
                  "Valid through entry" if through > needed else "Valid through shipment", through, doc.doc_expiry_date)
        if doc.doc_issue_date:
            issue = _parse(doc.doc_issue_date)
            check(key, "ISSUE_DATE", issue and issue <= today, "Issue date", f"On or before {today}", doc.doc_issue_date)
            if doc.doc_expiry_date:
                end = _parse(doc.doc_expiry_date)
                check(key, "INVERTED_DATES", issue and end and issue <= end, "Validity window", "Issue before expiry", doc.doc_expiry_date)
        if kind == "origin_declaration_self_cert":
            check(key, "CHECK_SELF_CERTIFICATION", False, "Self-certification",
                  "Issuer, agreement and eligibility sign-off", "Independent confirmation required")
        if kind == "certificate_of_origin":
            shipped = _parse(doc.shipped_on_board_date) or next(
                (_parse(d.shipped_on_board_date) for d in docs if d.doc_type == "bill_of_lading" and d.shipped_on_board_date), None)
            issue = _parse(doc.doc_issue_date)
            if issue and shipped and issue > shipped:
                check(key, "RETROACTIVE_COO", doc.retroactive_endorsement, "Post-shipment issuance",
                      "Review date and retrospective endorsement", issue)
            if not issue:
                missing_fields.append(f"{key} · issue date")
        if kind == "commercial_invoice" and doc.doc_issuer_country and doc.doc_issuer_country.upper() != "AE":
            check(key, "THIRD_PARTY_INVOICE", shipment.third_party_invoicing_declared, "Third-party invoice",
                  "Check declaration and invoicing rules", doc.doc_issuer_country)
    for (_, label), rows in observations.items():
        # No cross-lot inference. Only compare fields explicitly bound to this line.
        ids = list(dict.fromkeys(key for key, _ in rows))
        reference, first = rows[0]
        if len({_norm(name) for name in ids}) != len(rows) or len(rows) < 2:
            check(reference, "UNPAIRED_OBSERVATION", False, label,
                  "One observation per document, at least two distinct documents",
                  ", ".join(ids), "Link independent, comparable fields to the same input.")
            findings[-1]["doc_ids"] = ids
            continue
        for key, observed in rows[1:]:
            matches = _norm(first) == _norm(observed)
            check(key, "MATERIAL_MISMATCH", matches, label, f"{reference} · {first}",
                  f"{key} · {observed}",
                  "Check the lot and production records with the reviewer. Do not assume these materials are equivalent.")
            comparisons[-1]["compared_with"] = reference
            if not matches:
                findings[-1]["doc_ids"] = [reference, key]
    for conflict in contradictions:
        check(conflict.doc_id, "CAROTAR_ORIGIN_CONFLICT", False, f"Possible origin conflict · {conflict.line_id}",
              conflict.claimed_origin, conflict.evidence_excerpt, conflict.action_taken)
    if shipment.third_country_transit:
        check("TRANSIT", "TRANSIT_PROOF_MISSING", shipment.transit_under_customs_control and shipment.transit_non_manipulation_cert,
              "Transit", "Confirm control and non-alteration", shipment.transit_country or "Not specified")
    checklist = _checklist(docs, findings)
    absent = [row["title"] for row in checklist if not row["ids"]]
    drafts = [d.doc_id for d in docs if d.evidence_status == "draft"]
    present = len(DOCS) - len(absent)
    status = ("HOLD_DISCREPANCIES_FOUND" if findings else "NO_DOCS_ATTACHED" if not docs
              else "INCOMPLETE" if absent or missing_fields or drafts else "FIELDS_CONSISTENT")
    if invoice and findings:
        invoice = {"status": "blocked"}
    passed = sum(c["passed"] for c in comparisons)
    count = (f"{passed}/{len(comparisons)} supplied-field checks agree." if comparisons
             else "No document fields compared yet.")
    return {
        **({"invoice_basis": invoice} if invoice else {}),
        "certificate_service": ({
            "url": INDIA_CERTIFICATE_SERVICE,
            "status": "NOT_ASSESSED", "retrieved": "2026-12-28",
            "review": ("Confirm the factory's approval and registration, commercial invoice and, for a trading "
                       "company, the applicable factory purchase certificate. Allow for production and review. "
                       "Certificate fees and processing time are outside the cost estimate.")
        } if shipment.destination_corridor == "UAE-IN" else None),
        "hs_proposal": proposal,
        "planning_allowed": not findings, "release_ready": status == "FIELDS_CONSISTENT",
        "checklist": checklist, "drafts": drafts, "present": present, "required": len(DOCS),
        "overall_status": status, "docs_checked": len(docs), "checks_passed": passed,
        "checks_total": len(comparisons), "discrepancies": findings, "comparisons": comparisons,
        "absent_documents": absent, "missing_fields": missing_fields,
        "documents": [{"doc_id": d.doc_id, "doc_type": d.doc_type, "title": DOCS.get(d.doc_type, d.doc_type),
                       "observations": [item.model_dump() for item in d.observations],
                       "evidence_status": d.evidence_status, "source_page": d.source_page,
                       "expiry": d.doc_expiry_date, "hs_code": d.doc_hs_code, "value_aed": d.doc_value_aed}
                      for d in docs],
        "summary": f"{present}/{len(DOCS)} document types present. {len(drafts)} drafts. "
                   f"{count} {len(findings)} discrepancies. "
                   "The four-document checklist is for this LC workflow. Document authenticity and bank acceptance require review.",
    }
