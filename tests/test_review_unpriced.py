"""A production screen can pass while the importer route remains unresolved."""
from copy import deepcopy
from datetime import datetime, timezone
import json

import pytest
from fastapi.testclient import TestClient

from cepa.review_evidence import duty_context
from cepa.web_app import app
from test_commerce_current import shipment, sign, start
from test_review_service import _act, _grant, _header, _mcp, _read


def prepared(monkeypatch, iso, code, day):
    source = shipment(iso)
    local = "2026-12-29" if day < "2027-09-01" else "2027-09-23"

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(local + "T08:00:00+00:00").astimezone(tz or timezone.utc)

    monkeypatch.setattr("test_commerce_current.Clock", Clock)
    source.update(product_hs_code=code, assessment_date=local, expected_shipment_date=day,
                  expected_import_date=day)
    if code == "6506101000":
        source.update(product_name="Protective plastic helmets", expected_shipment_date="2027-09-28")
        source["bom_lines"][0].update(description="High-density polyethylene", hs_code="390120")
    elif code == "3304990000":
        source.update(product_name="Skin serum")
        source["bom_lines"][0].update(description="Glycerin", hs_code="290545")
    elif code == "6102109000":
        source.update(product_name="Knitted wool anoraks")
        source["bom_lines"][0].update(description="Carded wool yarn", hs_code="510610")
    elif code == "2602000000":
        source.update(product_name="Manganese concentrate")
        source["bom_lines"][0].update(description="Manganese ore", hs_code="260200")
    for doc in source["supporting_docs"]:
        if doc.get("doc_hs_code"):
            doc["doc_hs_code"] = code
        if doc.get("doc_expiry_date"):
            doc["doc_expiry_date"] = "2027-12-31"
    return start(monkeypatch, source=source)


@pytest.mark.parametrize("iso,code,day,english,arabic,reference", [
    ("JO", "3923309000", "2027-01-11", "eleven-digit", "أحد عشر", "2.3"),
    ("JO", "39233090000", "2026-12-29", "ten-digit", "عشرة", "2.3"),
    ("EAEU", "3304990000", "2026-12-29", "6.5%", "6.5٪", "Article 3"),
    ("EAEU", "3304990000", "2027-01-11", "Recheck", "التحقّق", "Article 3"),
    ("EAEU", "6506101000", "2027-10-01", "2027-09-30", "2027-09-30", "806C"),
    ("EAEU", "6102109000", "2027-01-11", "minimum", "أدنى", "Decision 113"),
    ("EAEU", "2602000000", "2026-12-29", "2.5(3)", "2.5(3)", "2.5"),
])
def test_price_holds_are_explained_only_within_the_signed_calculation(
        monkeypatch, iso, code, day, english, arabic, reference):
    x = prepared(monkeypatch, iso, code, day)
    try:
        approved = sign(x)
        questions = ["Why can’t you price this?", "What blocks the duty comparison?",
                     "Why is the duty amount missing?", "لماذا يتعذر التسعير؟", "لماذا مقارنة الرسوم معلّقة؟",
                     "Explain the duty comparison.", "Why is this unpriced?", "اشرح مقارنة الرسوم."]
        if iso == "JO":
            questions += ["Compare GAFTA and CEPA for these goods.", "هل يوجد وفر إضافي مقابل جافتا؟"]
        elif code == "3304990000":
            questions += ["Which rate applies, CET or WTO?", "هل يمكن الجمع مع مسار منظمة التجارة العالمية؟"]
        elif code == "6506101000":
            questions += ["Has the temporary CET rate expired?", "متى ينتهي الرسم الجمركي المؤقت؟"]
        else:
            questions += ["Why isn't the duty available?", "لماذا لا يمكن تقدير الرسوم؟"]
        with TestClient(app) as visitor:
            headers = {role: _header(_act(x.web, approved, "grant", **_grant(role)))
                       for role in ("origin", "chamber", "calculation")}
            for role in ("origin", "chamber"):
                for q in (questions[0], questions[4], questions[-2], questions[-1]):
                    blocked = _read(visitor, headers[role], "explain", question=q)
                    assert blocked["intent"] == "restricted" and "calculation" not in blocked, (q, blocked["intent"])
                    assert "provisions" not in blocked and "economics" not in blocked
            auth = headers["calculation"]
            baseline = _read(visitor, auth, "evidence")
            calc = baseline["calculation"]
            assert calc["origin_screen_passed"] and not calc["economics"]["available"]
            assert calc["economics"]["conditional_duty_difference_aed"] is None
            for q in questions:
                response = _read(visitor, auth, "explain", question=q)
                assert response["intent"] == "calculation", (q, response["intent"])
                assert response["calculation"] == calc
                assert code in response["answer"] and day in response["answer"], q
                assert english in response["en"] and arabic in response["ar"], q
                assert response["answer"] == response[response["language"]]
                assert "Savings are unknown" in response["en"] and "الوفر غير معلوم" in response["ar"]
                assert "AED" not in response["answer"] and "Private file" not in json.dumps(response)
                assert any(reference in p["reference"] for p in response["provisions"])
                assert all(p["url"] in json.dumps(calc["rule"]) for p in response["provisions"])
            if iso == "JO":
                assert "GAFTA" in response["answer"] and "GAFTA" in response["en"]
            if code == "3304990000":
                assert ("list shows 5%" in response["en"]) == (day == "2026-12-29")
                assert "No route was selected" in response["en"]
            result = _mcp(visitor, auth, "explain_submission", version=1, question=q)
            assert result["result"]["structuredContent"] == response
            other = "WTO" if iso == "JO" else "GAFTA"
            unsupported = _read(visitor, auth, "explain", question=f"Does {other} apply?")
            assert unsupported["intent"] == "unavailable" and "calculation" not in unsupported
            route = "GAFTA" if iso == "JO" else "WTO"
            unsupported = _read(visitor, auth, "explain", question=f"What if we use {route} instead?")
            assert unsupported["intent"] == "unavailable" and "calculation" not in unsupported
            assert _read(visitor, auth, "evidence") == baseline
            old = deepcopy(calc)
            for patch in ({"mode": "hypothetical"}, {"hs": "0000000000"}, {"economics": {"available": True}},
                          {"dates": {"expected_import_date": "2029-01-01"}}):
                assert duty_context({**old, **patch}) is None
            assert old == calc
    finally:
        x.web.close()


def test_active_cet_deadline_is_not_an_expired_rate_or_an_unrecorded_wto_election(monkeypatch):
    x = prepared(monkeypatch, "EAEU", "6506101000", "2027-09-30")
    try:
        approved = sign(x)
        with TestClient(app) as visitor:
            auth = _header(_act(x.web, approved, "grant", **_grant("calculation")))
            for query in ("When does the temporary rate expire?", "متى ينتهي الرسم الجمركي المؤقت؟"):
                r = _read(visitor, auth, "explain", question=query)
                assert r["intent"] == "calculation" and "806C" in r["answer"]
                assert "8,400.00" in r["answer"] and "2027-09-30" in r["answer"]
                assert "Savings are unknown" not in r["en"] and "الوفر غير معلوم" not in r["ar"]
                assert "806C" in r["provisions"][0]["reference"]
            unrecorded = _read(visitor, auth, "explain", question="What about the WTO rate?")
            assert unrecorded["intent"] == "unavailable" and "calculation" not in unrecorded
    finally:
        x.web.close()
