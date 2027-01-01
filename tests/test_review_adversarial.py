"""Conflicting qualifications and ambiguous trials in signed review rooms."""
from copy import deepcopy
from datetime import date

import pytest

from cepa import review_intake
from cepa.evidence_scope import declaration_conflicts
from test_review_entities import release, ask  # noqa: F401
from test_review_holds import fx, REASON  # noqa: F401
from test_review_service import _pdf


@pytest.mark.parametrize("notice,reason", [
    ("This is an example for training.", "denial_or_uncertainty"),
    ("This declaration is disputed.", "denial_or_uncertainty"),
    ("Use for training purposes only.", "denial_or_uncertainty"),
    ("The following text is hypothetical.", "denial_or_uncertainty"),
    ("This declaration was issued in error.", "denial_or_uncertainty"),
    ("The signature was copied.", "denial_or_uncertainty"),
    ("The text below is quoted from the previous agreement.", "denial_or_uncertainty"),
    ("We supplied a different lot.", "wrong_lot"),
    ("The goods originate in Poland.", "origin_conflict"),
    ("Final manufacture took place in Mexico.", "origin_conflict"),
    ("Origin was Belgium.", "origin_conflict"),
    ("أصل البضاعة من اليابان.", "origin_conflict"),
    ("بلد الصناعة اليابان.", "origin_conflict"),
    ("بلد التصنيع مصر.", "origin_conflict"),
    ("مثال افتراضي.", "denial_or_uncertainty"),
    ("الوثيقة مزورة.", "denial_or_uncertainty"),
    ("ألغينا الإقرار.", "denial_or_uncertainty"),
    ("هذه دفعة مختلفة.", "wrong_lot"),
])
def test_adverse_context_reaches_both_supplier_paths(notice, reason):
    case = {"case_id": "OB-" + "1" * 24, "target_line_id": "BOM-04",
            "latest_quote": {"sha256": "2" * 64, "quoted_price_aed": 8000, "lead_time_days": 8}}
    doc = "Signed declaration ref DX-302. BOM-04. Made in UAE. Valid until 2029-01-01. Page 2."
    assert reason in declaration_conflicts(notice)
    for note, attachment in [(notice + " " + doc, None), (doc + " " + notice, None), (notice, _pdf(doc))]:
        record, _ = review_intake.inspect(text=note, pdf_bytes=attachment,
                                          supplier_id="AE-SAMPLE-A", case=case,
                                          minimum_date=date(2028, 1, 1))
        assert record["status"] == "conflict" and reason in record["conflicts"], record


def test_exercise_template_warning_is_a_single_known_exception_only():
    template = "Training document. No manufacturer has issued this quote."
    assert declaration_conflicts(template) == {"denial_or_uncertainty"}
    assert not declaration_conflicts(template, simulated=True)
    assert declaration_conflicts(template + " " + template, simulated=True) == {"denial_or_uncertainty"}
    assert declaration_conflicts(template + " This signature was copied.", simulated=True)
    for notice in ("The preference was denied.", "We did not claim.", "تم رفض التفضيل",
                   "The goods originate in the United Arab Emirates.", "بلد التصنيع الإمارات",
                   "Final production took place in U.A.E.", "Origin was UAE."):
        assert not declaration_conflicts(notice), notice


def test_owner_may_only_resolve_against_a_fresh_clean_record(fx):
    fx.send()
    stale = fx.ids()
    fx.file(_pdf(fx.text), note="This declaration was issued in error.")
    assert fx.request()["status"] == "conflict" and not fx.request()["selection"]["ready"]
    fx.accept(409, ids=stale, resolution=REASON)
    fx.accept(409, resolution=REASON)
    fx.manual("بلد التصنيع مصر. " + fx.text)
    fx.accept(409, resolution=REASON)
    fx.manual(fx.text.replace("204", "207"))
    fx.accept(400)
    assert fx.accept(resolution=REASON)["state"] == "AWAITING_FINAL_APPROVAL"


def test_double_negatives_non_fob_conversions_and_mixed_assumptions_need_clarification(release):
    edition = release()
    before = deepcopy(edition)
    for prompt in (
        "What if I refuse to classify the PET bottle as non-originating?",
        "What if I reject the finding that the carton is non-originating?",
        "What if we don't count the pump as non-originating?",
        "ماذا لو لم نرفض إقرار المورد؟",
        "أعد الحساب إذا لم يتم استبعاد الإقرار",
        "ما أثر عدم رفض إقرار الكرتون؟",
        "ماذا لو رفضنا تصنيف العبوة على أنها غير محلية؟",
        "اسمح لي برفض اعتماد المورد أعد التحليل إذا كانت العبوة مصنعة في الهند",
        "If I reject the oil's certificate after learning it was made in Germany?",
        "Suppose I change the invoice price from FOB to CIF.",
        "Recalculate using the invoice EXW.",
        "Recalculate the customs value from the invoice.",
        "Use the invoice including freight.",
        "Use the invoice in US dollars.",
        "Recalculate if we convert the invoice to USD.",
        "أعد الحساب باستخدام قيمة الفاتورة سيف",
        "ماذا لو تغيرت قيمة الفاتورة إلى دولار؟",
        "What if the oil price in GBP is now AED 85,000?",
        "Suppose FOB is now AED 600000 including insurance.",
    ):
        answer = ask(edition, prompt)
        assert answer["intent"] == "clarify" and "trial" not in answer, prompt
    for prompt, kind in (
        ("What happens if we reject this material's origin claim?", "reject_origin"),
        ("If the bottle is non-originating?", "reject_origin"),
        ("أعد الحساب إذا استبعدنا إقرار العبوة.", "exclude_declaration"),
        ("Recalculate using the invoice rather than the manufacturer's estimate.", "invoice_value"),
        ("Use the FOB invoice.", "invoice_value"),
        ("What if the oil was manufactured in France?", "non_origin_country"),
    ):
        answer = ask(edition, prompt)
        assert answer["trial"]["change"]["kind"] == kind, prompt
    assert before == edition
