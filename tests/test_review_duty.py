"""Duty allocation in calculation releases. These detached model trials never sign a DDP invoice."""
from copy import deepcopy
import json

from cepa.controls import review_documents
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.review_conversation import explain, trial_summary
from cepa.review_evidence import calculate, evidence
from cepa.schedules import as_of_today
from test_review_calculations import _read, sealed  # noqa: F401


def model_trial(verified, term):
    """Evaluate new private inputs directly, outside the document reconciliation and signing gates."""
    trial = deepcopy(verified)
    record = trial["private"]
    for doc in record["shipment"]["supporting_docs"]:
        if doc.get("doc_incoterm"):
            doc["doc_incoterm"] = term
    shipment = ShipmentInput.model_validate({**record["shipment"], "incoterm": term})
    result = evaluate_shipment(shipment)
    record.update(shipment=shipment.model_dump(), decision=result.model_dump())
    record["case"]["doc_audit"] = review_documents(shipment, result.contradictions)
    return trial


def test_unchanged_prices_do_not_assign_the_sellers_or_unknown_difference_to_the_buyer(sealed):
    original = _read(sealed)
    today = as_of_today()
    for term, who, en, ar in (
            ("FOB", "buyer", "buyer", "المشتري"),
            ("DDP", "seller", "seller", "البائع"),
            ("Unconfirmed private commercial note", None, "unconfirmed", "لم تُحسم")):
        trial = model_trial(original, term)
        release = evidence(trial)["calculation"]
        comparison = release["economics"]
        assert comparison["incoterm"] == (term if who else None)
        assert comparison["duty_payer"] == who
        assert comparison["gross_duty_difference_aed"] == comparison["conditional_duty_difference_aed"] == 143000, (
            term, release["verdict"], comparison["gross_duty_difference_aed"], release["unresolved"])
        if term != "FOB":
            assert not release["documents"]["release_ready"]
        assert comparison["conditional_buyer_saving_aed"] == (143000 if who == "buyer" else None)
        assert comparison["conditional_seller_saving_aed"] == (143000 if who == "seller" else None)
        answer = explain(trial, question="Who pays the duty?", day=today)
        assert answer["intent"] == "calculation"
        assert en in answer["answer"] and "143,000.00" in answer["answer"]
        assert ar in explain(trial, question="من يدفع الرسوم؟", day=today)["answer"]
        assert "Private commercial" not in answer["answer"]
        changed = calculate(trial, {"kind": "customs_value", "value_aed": 700000})
        assert changed["change_in_conditional_relief_aed"] == 11000
        assert changed["after"]["economics"]["conditional_duty_difference_aed"] == 154000
        assert en in trial_summary(changed)[0] and ar in trial_summary(changed)[1]
        rejected = calculate(trial, {"kind": "reject_origin", "line_id": "BOM-04"})
        assert rejected["previous_conditional_exposure_aed"] == 143000
        assert rejected["after"]["economics"]["conditional_duty_difference_aed"] is None
        assert en in trial_summary(rejected)[0] and ar in trial_summary(rejected)[1]
    for narrow in ("origin", "chamber"):
        assert explain(_read(sealed, narrow), question="Who pays import duty?", day=today)["intent"] == "restricted"


def test_archive_keeps_legacy_gross_separate_from_missing_payer(sealed):
    edition = _read(sealed)
    raw = edition["private"]["decision"]["economics"]
    raw.pop("duty_payer")
    raw.pop("gross_duty_difference_aed")
    raw["comparison_basis"] = "historical"
    release = evidence(edition)["calculation"]["economics"]
    assert release["conditional_duty_difference_aed"] == raw["buyer_gross_aed"]
    assert release["duty_payer"] is None
    assert release["conditional_buyer_saving_aed"] is None and release["conditional_seller_saving_aed"] is None
    answer = explain(edition, question="Who pays import duty?", day=as_of_today())
    assert "Historical comparison" in answer["answer"] and "unconfirmed" in answer["answer"]
    assert "duty_payer" not in raw and "gross_duty_difference_aed" not in raw


def test_non_fob_receipt_scope_and_no_hypothetical_or_archive_inheritance(sealed):
    """Detached projection test. Only an actual exporter action can authorise the source record."""
    original = _read(sealed)
    check = "Has the exporter reconciled this invoice to FOB?"
    now = as_of_today()
    assert explain(original, question=check, day=now)["intent"] == "unavailable"
    changed = model_trial(original, "DDP")
    audit = changed["private"]["case"]["doc_audit"]
    approved = {"status": "confirmed", "receipt_sha256": "ab" * 32}
    audit["invoice_basis"] = {**approved, "adjustments": "Private 5422", "external_reference": "Private 456"}
    assert "invoice_basis" not in evidence(changed)["calculation"]["documents"]
    audit["release_ready"] = True
    current = evidence(changed)
    assert current["calculation"]["documents"]["invoice_basis"] == approved
    assert "Private 5422" not in json.dumps(current) and "Private 456" not in json.dumps(current)
    for query in (check, "هل طابق المصدّر الفاتورة مع قيمة فوب؟"):
        answer = explain(changed, question=query, day=now)
        assert answer["intent"] == "calculation" and answer["read_only"]
        assert answer["calculation"]["documents"]["invoice_basis"] == approved
        assert "adjustments remain private" in answer["en"] and "التعديلات خاصة" in answer["ar"]
    trial = calculate(changed, {"kind": "customs_value", "value_aed": 700000})
    assert trial["before"]["documents"]["invoice_basis"] == approved
    assert "invoice_basis" not in trial["after"]["documents"]
    assert "invoice_basis_unconfirmed" in trial["assumptions"]
    assert not trial["after"]["documents"]["release_ready"]
    assert "approved edition only" in trial_summary(trial)[0]
    for scope in ("origin", "chamber"):
        narrow = model_trial(_read(sealed, scope), "DDP")
        narrow["private"]["case"]["doc_audit"].update(release_ready=True, invoice_basis=approved)
        assert approved["receipt_sha256"] not in json.dumps(evidence(narrow))
        assert explain(narrow, question=check, day=now)["intent"] == "restricted"
    for malformed in (None, {}, [], {**approved, "status": "pending"}, {**approved, "receipt_sha256": "bad"}):
        audit["invoice_basis"] = malformed
        assert "invoice_basis" not in evidence(changed)["calculation"]["documents"]
    original["private"]["case"]["doc_audit"]["invoice_basis"] = approved
    assert "invoice_basis" not in evidence(original)["calculation"]["documents"]
