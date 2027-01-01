"""Missing paper and internally contradictory paper both stop the transaction."""
import pytest

from cepa import quotes


@pytest.mark.parametrize("absent", [
    "Signed origin declaration\nnot attached.", "Origin\ndeclaration missing.",
    "إقرار منشأ غير\nمرفق.", "Origin certificate: not included.",
    "شهادة المنشأ غير مرفقة.", "Origin declaration is missing.",
    "No origin declaration.", "No declaration of origin.", "لا يوجد إقرار منشأ.",
    "لا توجد شهادة المنشأ.", "بدون إقرار المنشأ.", "بلا شهادة منشأ.",
    "No origin declaration attached.", "No signed UAE origin certificate provided.",
])
def test_explicit_absence_without_competing_claim_blocks_review_and_requests_paper(absent):
    q = quotes.extract_terms("Total AED 1000. Delivery in 5 days. " + absent)
    assert q["origin_denied"] and not q["origin_declaration_attached"]
    assert not q["issues"]
    assert "declaration_missing" in {x["field"] for x in q["evidence_spans"]}
    for added in ("Signed UAE origin declaration attached.", "إقرار منشأ مرفق.",
                  "The document is a forgery.", "This is a demonstration only."):
        for raw in (added + "\n" + absent, absent + "\n" + added):
            contradicts = quotes.extract_terms(raw)
            assert contradicts["origin_denied"] and not contradicts["origin_declaration_attached"]
            assert contradicts["issues"], raw


def test_only_quotation_context_relaxes_attachment_missing_and_never_an_extra_warning():
    from datetime import date
    from cepa.evidence_scope import subject

    scope = subject(shipment={}, line="BOM-04", supplier="AE-SAMPLE-A", case="OB-430482834079")
    when = date(2026, 12, 30)
    text = "Delivery in 6 days. No origin declaration attached."
    denial = "denial_or_uncertainty"
    assert denial in scope.conflicts(text, when)
    assert not scope.conflicts(text, when, quotation=True)
    for cover in (
        "Signed UAE origin declaration attached.", "شهادة المنشأ مرفق.", "شهادة المنشأ مرفقة.", "This is forged.", "هذه مزورة.",
        "The document is a forgery.", "The signature was copied.",
        "Training document. No manufacturer has issued this quote. " * 2,
    ):
        for both in (text + "\n" + cover, cover + "\n" + text):
            assert denial in scope.conflicts(both, when, quotation=True), both
