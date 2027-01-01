"""Record handling must be identical for both languages, including origin tests without a minimum RVC."""
import re

import pytest
from pydantic import ValidationError

from cepa import desk, formula_labels, market_shipment
from cepa.channel_policy import _documents, _invoice_step
from cepa.models import SupportingDoc
from cepa.treaties import SCREENED


@pytest.mark.parametrize("market", sorted(SCREENED))
def test_labelled_exercises_keep_exact_numbers(market):
    exercise = market_shipment.preview(market)
    summary = exercise["summary"]
    names = exercise["example_ar"]
    assert "Build-Down" not in summary["ar"] and " or " not in summary["ar"]
    for name in names.values():
        assert re.search("[ء-ي]", name) and name in summary["ar"]
    n = exercise["result"]
    assert n["psr_rule_code"] in summary["en"]
    assert n["psr_rule_code"] == market_shipment.evaluate_shipment(market_shipment.example(market)).psr_rule_code
    assert re.findall(r"\d+(?:\.\d+)?%", summary["en"]) == re.findall(r"\d+(?:\.\d+)?%", summary["ar"])
    if not n["evidence"].get("material_test"):
        return
    en = formula_labels.materials_answer(n)
    ar = formula_labels.materials_answer(n, ar=True)
    assert "Build-Down" not in ar and " or " not in ar
    assert "Met " in en and "تحقّق " in ar
    assert re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", ar) == re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", en)
    assert "× 100 = " in en if n["rvc_checks"] else "× 100" not in en


@pytest.mark.parametrize("iso", ["TR", "JO", "UA", "ID"])
def test_no_minimum_fraction_is_not_a_zero_or_generic_review(iso):
    bill = market_shipment.example("UAE-" + iso)
    for language in ("en", "ar"):
        answer = desk.answer("Do we meet the rules of origin?", shipment=bill, language=language)
        assert answer["tool"] == "evaluate_shipment"
        text = answer["answer"]
        assert ("تحقّق " if language == "ar" else "Met ") in text
        if iso == "ID":
            assert "PE" in text and "%" not in text
        else:
            assert "42,000.00" in text
            assert {"TR": "44,000.00", "JO": "57,200.00", "UA": "52,800.00"}[iso] in text


@pytest.mark.parametrize("label", ["A new formula or unregistered quote", "quote: EXW 50%", "CTH or CC unrelated"])
def test_unknown_labels_are_left_intact(label):
    assert formula_labels.arabic(label) == label


@pytest.mark.parametrize("status", ["needed", "stale", "blocked", "confirmed"])
def test_only_an_executable_invoice_review_has_a_chat_action(status):
    case = dict(state="AWAITING_DOCUMENTS", sample_fields_available=False,
                doc_audit=dict(invoice_basis={"status": status}, absent_documents=[]))
    plan = _documents(case, "manual")
    if status in ("needed", "stale"):
        assert plan.extra == {"invoice_review": True} and "FOB" in plan.en and "فوب" in plan.ar
    else:
        assert not plan.extra.get("invoice_review")
    assert not _invoice_step(dict(case, state="PACK_GENERATED"))


def test_separate_value_and_incoterm_locators_require_the_actual_field():
    doc = {"doc_type": "commercial_invoice", "doc_id": "INV", "text": "invoice",
           "source_page": 1, "doc_value_aed": 114000, "doc_incoterm": "DDP",
           "field_pages": {"doc_value_aed": 3, "doc_incoterm": 4}}
    parsed = SupportingDoc.model_validate(doc)
    assert parsed.field_pages == doc["field_pages"] and parsed.source_page == 1
    for invalid in ({"doc_value_aed": None}, {"doc_incoterm": None}, {"field_pages": {"doc_value_aed": 0}}):
        with pytest.raises(ValidationError):
            SupportingDoc.model_validate(dict(doc, **invalid))
