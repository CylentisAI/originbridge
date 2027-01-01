"""Clarifying a material, citing a rule and explaining two rates stay read-only."""
from copy import deepcopy
from datetime import date, timedelta
import json

from fastapi.testclient import TestClient
import pytest

from cepa import market_shipment
from cepa.review_conversation import explain
from cepa.review_entities import normalized, resolve
from cepa.review_evidence import evidence
from cepa.schedules import as_of_today
from cepa.web_app import app
from test_commerce_current import shipment, sign, start
from test_invoice_basis import reconcile, worksheet
from test_review_calculations import _read as edition, sealed  # noqa: F401
from test_review_lots import release, split  # noqa: F401
from test_review_service import _act, _grant, _header, _mcp, _read


def question(source, prompt, selector=None, day=None):
    result = explain(source, question=prompt, day=day or as_of_today(), line_id=selector)
    assert result["read_only"] and result["integrity_only"] and not result["issuer_authenticated"]
    assert result["answer"] == result[result["language"]]
    assert result["copy_sha256"] == source["integrity"]["copy_sha256"]
    return result


def test_declaration_dates_are_distinct_from_current_validity_and_issuer_verification(sealed):
    src = edition(sealed)
    before = deepcopy(src)
    ship = sealed["ship_by"]
    record = next(m for m in evidence(src)["materials"] if m["line_id"] == "BOM-04")
    until = record["evidence"]["valid_to"]
    for prompt in (
        "Does this declaration still cover shipment day?",
        "Will the supplier’s declaration remain valid on the date of dispatch?",
        "Does the declaration run out before shipment?",
        "Will it have expired by the day we ship?",
        "Does this certificate cover the planned shipment date?",
        "Will this still be valid when we ship?",
        "Can I use this declaration until shipment?",
        "How long is the supplier certificate valid for?",
        "Will the declaration still be in force on shipment day?",
        "هل ما زال إقرار المورد صالحاً؟",
        "هل يكفي تصريح المورد لتاريخ الشحن؟",
        "هل سيظل إقرار المورد سارياً حتى تاريخ الشحن؟",
        "هل يغطي إقرار المورّد موعد الشحن؟",
        "هل تغطي صلاحية إقرار المورّد موعد الشحن؟",
        "متى ينتهي إقرار المورد؟",
        "هل تنتهي صلاحية الإقرار قبل شحن البضاعة؟",
        "هل لا يزال ساري المفعول عند الشحن؟",
        "إلى متى يسري إقرار المنشأ؟",
        "هل الشهادة ما زالت صالحة يوم الشحن؟",
    ):
        for selected in (None, "BOM-04"):
            r = question(src, prompt, selected)
            assert r["intent"] == "expiry" and r["line_id"] == "BOM-04", prompt
            assert r["covers_shipment"] and r["timing"] == "through_shipment"
            assert until in r["answer"] and ship in r["answer"] and r["review_day"] in r["answer"]
    last = date.fromisoformat(until)
    assert question(src, "Show the current supplier declaration.")["intent"] == "declaration"
    assert question(src, "Is this declaration current?", day=last)["timing"] == "through_shipment"
    later = question(src, "Does the declaration cover shipment day?", day=last + timedelta(days=1))
    assert later["timing"] == "expired" and later["covers_shipment"]
    after = (last + timedelta(days=1)).isoformat()
    alternate = after.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    r = question(src, f"هل الإقرار صالح بتاريخ {alternate}؟")
    assert r["date_check"] == {"day": after, "expired": True} and r["covers_shipment"]
    assert after in r["answer"] and ship in r["answer"] and until in r["answer"]
    on = question(src, f"Is this declaration valid on {until}?")
    assert on["date_check"] == {"day": until, "expired": False}
    for when in ("2027-02-30", "02/03/2027", f"{until} or {after}"):
        assert question(src, f"Is this declaration valid on {when}?")["intent"] == "clarify"
    assert question(src, "هل الإقرار صالح الآن؟", "BOM-01")["intent"] == "unavailable"
    assert src == before


def test_questions_for_the_law_return_the_material_provision_with_its_own_location(sealed):
    for role in ("origin", "calculation"):
        src = edition(sealed, role)
        for prompt in (
            "Which trade rule permits treating these bottles as originating?",
            "What legal authority lets you count the bottle as a UAE input?",
            "What provision of the agreement applies to this input?",
            "Under which rule did you classify this component as originating?",
            "Which article allows this input to count toward UAE origin?",
            "Which clause of the UAE-India CEPA allows this input to count as originating?",
            "Under what article of CEPA was this counted as a UAE-originating material?",
            "ما المادة في الاتفاقية التي تسمح بذلك؟",
            "أي بند يسمح باعتبار هذه العبوات إماراتية المنشأ؟",
            "ما الأساس القانوني لاحتساب هذه العبوات كمدخلات منشؤها الإمارات؟",
            "بموجب أي مادة احتسبتم العبوة كمدخل ذي منشأ؟",
            "بموجب أي قاعدة تعاملون العبوات على أنها محلية؟",
        ):
            r = question(src, prompt, "BOM-04")
            assert r["intent"] == "rule" and r["line_id"] == "BOM-04", prompt
            assert "BOM-04" in r["answer"] and "finished product" in r["en"] and "المنتج النهائي" in r["ar"]
            assert r["rule"]["treaty_citation"] in r["answer"] and "Annex 3B" in r["answer"]
            packaging = next(p for p in r["provisions"] if "3.8" in p["reference"])
            assert packaging["url"].endswith("#page=32") and packaging[r["language"]] in r["answer"]
            assert "cost_aed" not in json.dumps(r)
        assert question(src, "Why is the pump packaging counted as UAE-made?")["intent"] == "origin"
        assert question(src, "Which ministry issues proof under this agreement?")["intent"] == "authorities"
    another = question(edition(sealed), "What rule applies to the fragrance oil?", "BOM-04")
    assert another["line_id"] == "BOM-03" and not any("3.8" in p["reference"] for p in another["provisions"])
    assert "declaration check" not in another["en"]
    assert question(edition(sealed, "chamber"), "Which trade rule permits treating this as originating?")["intent"] == "restricted"


def test_unknown_names_multiple_inputs_and_covers_are_never_silently_rebound(sealed):
    source = edition(sealed)
    for q in (
        "Does the declaration for saffron cover shipment day?",
        "What trade rule allows titanium pistons to count as originating?",
        "هل يغطي إقرار الأجهزة يوم الشحن؟",
        "ما قاعدة المنشأ للمكابس؟",
        "Does the declaration for the pumps and gaskets cover shipping?",
        "Will this declaration cover my delivery date?",
        "Does the declaration for the cover still apply on dispatch?",
        "Which rule applies to the bottles and oil?",
    ):
        result = question(source, q, "BOM-04")
        assert result["intent"] == "clarify" and "material" not in result, q
    data = {"role": "calculation", "materials": [
        {"line_id": "A1", "description": "Fabric cover", "is_focus": False},
        {"line_id": "A2", "description": "Copper sheet", "is_focus": True},
    ]}
    x = resolve(normalized("Does the declaration for the cover also cover shipment day?"), data, "A2")
    assert x.explicit and x.row["line_id"] == "A1"
    assert question(source, "Does the declaration cover shipment day?", "BOM-99")["intent"] == "restricted"


def test_equal_amounts_do_not_invent_a_lower_rate_or_transfer_the_indonesian_rule(sealed):
    # A detached legacy comparison. Only the two published charges and amount
    # survive. Never infer a lower rate from a zero incremental saving alone.
    src = edition(sealed)
    e = src["private"]["decision"]["economics"]
    e.update(comparison_aed=0, preference_aed=0, gross_duty_difference_aed=0, buyer_gross_aed=0,
             comparison_pct=0, preference_pct=0, comparison_basis="historical")
    reply = question(src, "Who pays import duty?")
    assert "Historical comparison" in reply["en"] and "AED 0.00" in reply["en"]
    assert "PMK" not in reply["en"] and "lower" not in reply["en"] and "أقل" not in reply["ar"]


def test_lots_require_a_specific_supplier_or_an_explicit_whole_line(split):
    src = release(split)
    for prompt in ("Will the supplier declaration cover shipment day?", "هل ما زال إقرار المورد صالحاً؟"):
        result = question(src, prompt, "BOM-04")
        assert result["intent"] == "clarify" and len(result["lots"]) == 2
    a = question(src, "Does lot 1’s declaration still cover shipment day?")
    b = question(src, "هل يغطي إقرار الدفعة الثانية موعد الشحن؟")
    assert a["lot"]["number"] == 1 and b["lot"]["number"] == 2
    assert a["intent"] == b["intent"] == "expiry" and a["lot"]["valid_to"] < b["lot"]["valid_to"]


def _bill(iso, code, term):
    record = shipment(iso)
    dated = market_shipment.preview("UAE-" + iso, hs=code, on="2027-01-11")["input"]
    for key in ("product_name", "product_hs_code", "bom_lines", "expected_shipment_date", "expected_import_date"):
        record[key] = dated[key]
    record["incoterm"] = term
    for row in record["supporting_docs"]:
        if row.get("doc_hs_code"):
            row["doc_hs_code"] = code
        if row.get("doc_incoterm"):
            row["doc_incoterm"] = term
        if row["doc_type"] == "commercial_invoice" and term == "DDP":
            row.update(doc_value_aed=114000, source_page=3)
    return record


@pytest.mark.parametrize("iso,code,term", [("ID", "85176210", "FOB"), ("ID", "85176210", "DDP"),
                                           ("MY", "7115901000", "FOB")])
def test_lower_ordinary_duty_reaches_only_calculation_releases_and_mcp(monkeypatch, iso, code, term):
    x = start(monkeypatch, source=_bill(iso, code, term))
    try:
        if term == "DDP":
            reconcile(x, sheet=worksheet(freight=12000, import_clearance=500, duty=0, tax=1500))
        approved = sign(x)
        with TestClient(app) as visitor:
            headers = {r: _header(_act(x.web, approved, "grant", **_grant(r)))
                       for r in ("calculation", "chamber", "origin")}
            for role in ("chamber", "origin"):
                for q in ("Who pays the lower duty?", "لماذا الرسم العادي أقل من رسم الاتفاقية؟"):
                    restricted = _read(visitor, headers[role], "explain", question=q)
                    assert restricted["intent"] == "restricted" and "calculation" not in restricted
            auth = headers["calculation"]
            before = _read(visitor, auth, "evidence")
            expected = before["calculation"]["economics"]
            printed = expected["preference_aed"]
            assert printed > 0 and expected["comparison_aed"] == expected["conditional_duty_difference_aed"] == 0
            assert expected["published_spread_aed"] == -printed
            assert expected["conditional_seller_saving_aed"] == (0 if term == "DDP" else None)
            assert expected["conditional_buyer_saving_aed"] == (0 if term == "FOB" else None)
            for q in (
                "Who pays the duty?", "Compare ordinary and agreement duty.",
                "If the ordinary rate is lower, which rate applies?",
                "Why is there zero saving?", "What does the buyer save in import duty?",
                "من يتحمل الرسوم إذا كان الرسم العادي أقل؟", "هل يستفيد البائع من الرسوم؟",
                "أي رسم يدفع المشتري؟", "هل رسوم الاتفاقية أقل من الرسوم العادية؟",
            ):
                r = _read(visitor, auth, "explain", question=q)
                assert r["intent"] == "calculation" and r["calculation"]["economics"] == expected, q
                assert ("seller" if term == "DDP" else "buyer") in r["en"]
                assert ("البائع" if term == "DDP" else "المشتري") in r["ar"]
                assert ("PMK 87/2023 Art. 3(2)" in r["answer"]) == (iso == "ID")
                assert f"{printed:,.2f}" in r["answer"] and "No additional saving" in r["en"]
                assert "Conditional duty difference" not in r["en"] and "Private charge" not in json.dumps(r)
                if expected["comparison_basis"] == "forecast":
                    assert "Forward estimate" in r["en"] and "تقدير مستقبلي" in r["ar"]
            tool = _mcp(visitor, auth, "explain_submission", version=1, question=q)
            assert tool["result"]["structuredContent"] == r
            assert _read(visitor, auth, "evidence") == before
    finally:
        x.web.close()
