"""Private Indonesia illustrations are independent of claims and the original 24 controls."""
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json

import pytest
from fastapi.testclient import TestClient

from cepa import indonesia_market, indonesia_periods, market_chat, market_sources, national, origin_math
from cepa import national_data as db
from cepa.mcp_server import _execute_tool
from cepa.web_app import app
from test_product_operations import act, room, state, talk, session  # noqa: F401

DAY = "2026-12-29"
WHERE = "UAE-ID"
ENDPOINT = "/api/markets/UAE-ID/"
TERMS = dict(basis="FOB", price_aed="100000", vnm_aed="60000.01")


def lookup(hs="18069010", day=DAY, value=100000):
    return national.explore(WHERE, hs, day, value=value)


def test_independent_corroboration_alongside_the_original_control_sample():
    p = national.profile(WHERE)
    assert (p["checked_lines"], p["staging_checks"], p["rule_checks"]) == (24, 23, 0)
    assert p["period_reading_sha256"] == indonesia_periods.READING
    assert p["supplements"] == db.partner_pins("ID")
    assert p["version"] == db.version("ID")
    assert p["indonesia_coverage"].items() >= indonesia_periods.coverage().items()
    assert p["indonesia_coverage"]["verified_product_rules"] == 0
    seen = Counter()
    # Check all admissible operands through the same join used by the explorer.
    when = date.fromisoformat(DAY)
    for k, loc, _, _, series, flag in db._rows("ID"):
        r = national.reading(WHERE, k, when, value=100000)
        assert r["comparison"] is None and r["base_pct"] is None
        assert not r["rule_verified"] and not r["eligibility_determined"]
        pe = r.get("indonesia_origin") or {}
        assert r["calculation_supported"] is bool(pe.get("supported") and pe.get("comparison"))
        if r["calculation_supported"]:
            assert r["exclusive_only"] and not pe["foreign_input_supported"]
            assert pe["criterion"] == "PE" and pe["product_rule"] is None
            assert r["shipment_ordinary_pct"] == r["indonesia"]["law"]["comparison"]["normal"]
            assert r["shipment_preference_pct"] == r["indonesia"]["law"]["comparison"]["preference"]
        assert not r["comparison_supported"] and origin_math.terms(r) is None
        view = {"national": r}
        indonesia_market.explore(view, 100000)
        if flag == "locator":
            assert r["state"] == "locator" and view.keys() == {"national"} and "indonesia" not in r
            seen["locator"] += 1
            continue
        t = r["indonesia"]
        w = t["periods"]
        assert w["page"] == loc and w["serial"] == str(r["serial"]) and w["column"] == 8
        assert w["confirmed"] and not w["unresolved"]
        assert t["initial_control"] == r["line_verified"] == (k in db.ID_STAGING["lines"])
        assert view["general_terms"]["status"] == "psr_unresolved"
        assert r["line_verified"] or not r["staging_verified"]
        co = t["law"]["comparison"]
        seen[co["status"]] += 1
        if not co["available"]:
            assert "general_illustration" not in view
            continue
        duty = view["general_illustration"]
        assert w["kind"] == "ordinary" and Decimal(w["observed"][:-1]) == Decimal(series[3])
        normal = Decimal(str(t["law"]["ordinary"]["pct"]))
        expected = max(Decimal(0), normal - Decimal(series[3])) * 1000
        assert Decimal(str(duty["difference_aed"])) == expected
        assert duty["effective_pct_for_case"] is None and not duty["origin_verified"]
        assert not duty["eligibility_determined"] and not duty["use_for_pricing"]
        assert duty["conditional"] and duty["basic_only"] and not duty["safeguards_included"]
    assert seen == {
        "conditional": 8168,
        "same_rate": 1719,
        "lower_ordinary": 3,
        "mfn_only": 999,
        "overlap": 380,
        "quota": 89,
        "specific": 30,
        "split": 26,
        "locator": 63,
    }


@pytest.mark.parametrize(
    "code,day",
    [
        ("180690", DAY),
        ("01052020", DAY),
        ("99999999", DAY),
        ("18069010", "2023-08-31"),
        ("18069010", "2026-12-30"),
        ("18069010", "2033-01-01"),
    ],
)
def test_unknown_or_outside_registration_dates_never_inherit_terms(code, day):
    r = lookup(code, day)
    assert not {"general_terms", "origin_terms", "general_illustration"} & r.keys()
    with pytest.raises(ValueError):
        national.material_trial(WHERE, code, day, TERMS)
    if code == "180690":
        assert all(
            v["label"] and v["serial"] and v["period_checked"] for v in r["results"] if v["flag"] != "locator"
        )
    if day == "2033-01-01":
        assert r["national"]["indonesia"]["periods"]["observed"] == "0.0%"


@pytest.mark.parametrize(
    "code,reason",
    [
        ("76101010", "mfn_only"),
        ("10063099", "specific"),
        ("39011012", "quota"),
        ("40169959", "overlap"),
        ("30041020", "split"),
    ],
)
def test_a_general_formula_cannot_release_a_held_duty(code, reason):
    r = lookup(code)
    assert r["national"]["indonesia"]["law"]["comparison"]["status"] == reason
    assert "general_illustration" not in r and "origin_terms" not in r
    result = national.material_trial(
        WHERE, code, DAY, dict(TERMS, all_shifted=True, edition=r["general_terms"]["control"])
    )
    assert result["duty"] is None and result["effective_pct_for_case"] is None
    assert result["shift"]["within"] and result["shift"]["tolerance"] is None
    assert (
        not result["use_for_pricing"]
        and not result["origin_verified"]
        and not result["eligibility_determined"]
    )


@pytest.mark.parametrize(
    "code,day,published,ordinary",
    [
        ("18069010", "2023-09-01", 17.1, 20),
        ("18069010", "2024-01-01", 14.3, 20),
        ("85176210", "2025-09-14", 7, 10),
        ("85176210", "2025-09-15", 7, 0),
        ("18069010", DAY, 8.6, 20),
        ("27079100", DAY, 1, 5),
        ("33049990", DAY, 6.4, 15),
    ],
)
def test_lower_rate_article_and_fils_rounding_before_subtracting(code, day, published, ordinary):
    for amount in (0.03, 11.05, 125999.91):
        view = lookup(code, day, amount)

        def cost(pct):
            return (Decimal(str(amount)) * Decimal(str(pct)) / 100).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        expected = cost(ordinary) - cost(min(published, ordinary))
        r = view["national"]
        assert r["indonesia"]["law"]["comparison"]["normal"] == ordinary
        assert r["indonesia"]["law"]["comparison"]["preference"] == published
        assert Decimal(str(view["general_illustration"]["difference_aed"])) == expected
        assert r == lookup(code, day, None)["national"]
        assert "general_illustration" not in lookup(code, day, None)


def test_dated_remedies_and_customs_gaps_have_visible_primary_provenance():
    result = lookup("63031200", "2026-05-22", 10000)
    assert result["general_illustration"]["difference_aed"] == 2000
    r = result["national"]
    evidence = market_sources.evidence(r)
    refs = {x["url"] for x in evidence}
    assert len(evidence) == len(refs)
    law = r["indonesia"]["law"]
    measure = law["ordinary"]["measures"][0]
    assert measure["raw"] == "9.841" and not measure["granted"]
    assert {v["url"] for v in law["sources"]} <= refs
    assert law["ordinary"]["source"]["url"] in refs
    assert not result["general_illustration"]["safeguards_included"]
    assert "incomplete" in lookup("02109300")["national"]["next"][0]
    assert lookup("02109300")["national"]["indonesia"]["law"]["classification"]["customs_match"] == "missing"
    split = lookup("38085919")["national"]
    assert {138, 139} <= {r["page"] for r in split["indonesia"]["periods"]["sources"]}
    trial = lookup("39013000")["national"]
    assert trial["quota"]["scheduled_kg"] == trial["indonesia"]["periods"]["quota"]["kg"] == 400_000_000


def test_no_line_identity_or_annual_witness_may_be_substituted(monkeypatch):
    original = indonesia_periods.detail
    for change in (
        {"observed": "0.0%"},
        {"page": 99},
        {"serial": "000"},
        {"confirmed": False},
        {"unresolved": 1},
    ):
        with monkeypatch.context() as patch:
            patch.setattr(indonesia_periods, "detail", lambda *args: {**original(*args), **change})
            with pytest.raises(RuntimeError):
                lookup()
    assert lookup()["general_illustration"]["difference_aed"] == 11400


def test_private_material_post_mcp_and_chat_agree_without_mutating_any_lot(room):  # noqa: F811
    key = act(room, "studio", "shipment")["case_id"]
    before = state(room, key=key)["case"]
    messages = room.get("/api/cases/chat/state").json()["messages"]
    code = "18069010"
    body = dict(hs=code, on=DAY)
    response = room.post(ENDPOINT + "compare", json={**body, "value": 137813.91})
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    view = response.json()
    assert "origin_terms" not in view and view["general_terms"]["basis"] == {"FOB": 40, "EXW": 35}
    inputs = dict(TERMS, edition=view["general_terms"]["control"], all_shifted=False)
    response = room.post(ENDPOINT + "materials", json={**body, **inputs})
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    params = dict(corridor=WHERE, hs_code=code, on=DAY, value=137813.91, materials=inputs)
    mcp = _execute_tool("inspect_schedule", params)
    assert mcp["general_test"] == response.json() and "origin_test" not in mcp
    assert response.json()["terms"] == view["general_terms"] and response.json()["scope"] == "general_only"
    assert mcp["general_test"]["content"]["excess_aed"] == 0.01
    assert not mcp["general_test"]["shift"]["within"] and not mcp["general_test"]["shipment_changed"]
    assert mcp["general_illustration"] == view["general_illustration"]
    assert mcp["national"] == mcp["evidence"]["national"] == view["national"]
    for private in ("137813.91", "60000.01", "price_aed", "customs_value_aed", "vnm_aed"):
        assert private not in json.dumps(mcp["national"])
    for change in (
        {"all_shifted": 1},
        {"all_shifted": "yes"},
        {"failed_shift_aed": "0"},
        {"edition": "x" * 64},
        {"vnm_aed": "100000.01"},
        {"price_aed": False},
        {"basis": "CIF"},
        {"vnm_aed": "0.001"},
    ):
        assert room.post(ENDPOINT + "materials", json={**body, **inputs, **change}).status_code in (400, 422)
        with pytest.raises(ValueError):
            _execute_tool("inspect_schedule", {**params, "materials": {**inputs, **change}})
    for change in ({"hs": "27079100"}, {"on": "2024-01-01"}, {"on": "2022-01-01"}):
        assert room.post(ENDPOINT + "materials", json={**body, **inputs, **change}).status_code in (400, 422)
    with pytest.raises(ValueError):
        _execute_tool("inspect_schedule", {**params, "on": None})
    assert room.get("/api/cases/chat/state").json()["messages"] == messages
    for text, en, ar in [
        ("Origin test ID 18069010 2026-12-29 FOB 100000 VNM 60000.01 CTH no", "Over by AED 0.01", "لا سماح"),
        (
            "اختبار المنشأ ID ١٨٠٦٩٠١٠ ٢٠٢٦-١٢-٢٩ سعر المصنع ١٠٠٬٠٠٠ مواد غير منشأة ٦٥٠٠٠٫٠١ تغير البند نعم",
            "34.9999%",
            "نعم",
        ),
        ("Market ID 27079100 2026-12-29", "Additional signed line", "قاعدة المنتج"),
        ("Market ID 18069010 2026-12-29", "Original control line", "قاعدة المنتج"),
        ("Market ID 85176210 2025-09-15", "lower duty", "الأدنى"),
        ("Market ID 63031200 2026-05-22", "IDR 9,841/kg", "9,841 روبية إندونيسية/كغ"),
        (
            "Value test ID 18069010 2026-12-29 customs AED 100000",
            "difference AED 11,400.00",
            "11,400.00 درهم",
        ),
        (
            "اختبار المنشأ ID ٣٣٠٤٩٩٩٠ ٢٠٢٦-١٢-٢٩ القيمة الجمركية درهم ١٢٠٬٠٠٠",
            "difference AED 10,320.00",
            "10,320.00 درهم",
        ),
        ("Value test ID 39013000 2026-12-29 customs AED 100000", "No AED comparison", "لا تتوفر مقارنة"),
        ("Value test ID 85176210 2025-09-15 customs AED 100000", "difference AED 0.00", "0.00 درهم"),
    ]:
        answer = talk(room, text)["messages"][-1]
        assert answer["read_only"] and en in answer["en"] and ar in answer["ar"], answer["en"]
        assert answer["sources"] and "60000" not in answer["tariff"] and "65000" not in answer["tariff"]
        if "difference AED" in answer["en"] or "General content" in answer["en"]:
            assert "exporter chat only" in answer["en"] and "محادثة المصدّر" in answer["ar"]
            assert "100000" not in answer["tariff"] and "120000" not in answer["tariff"]
    after = state(room, key=key)["case"]
    assert (before["revision"], before["shipment"]) == (after["revision"], after["shipment"])
    assert "10,320.00" in room.get("/api/cases/chat/state").text
    assert "10,320.00" not in json.dumps(after)
    other = TestClient(app)
    session(other, "demo")
    assert "10,320.00" not in other.get("/api/cases/chat/state").text


def test_general_test_never_assumes_an_allowance_or_a_shift():
    result = national.material_trial(WHERE, "27079100", DAY, TERMS)
    assert result["shift"] is None and not result["origin_verified"]
    for suffix in (" failed 0", " failed 5000", " same 10000", " CTH perhaps", " CTH no CTH yes"):
        reply = market_chat.query("Origin test ID 18069010 2026-12-29 FOB 100000 VNM 60000" + suffix, None)
        assert "Example" in reply[1][0] and "General content" not in reply[1][0]
    reply = market_chat.query("Origin test ID 180690 2026-12-29 FOB 100000 VNM 60000", None)
    assert "unavailable" in reply[1][0]
    with pytest.raises(ValueError):
        national.material_trial("UAE-NZ", "3304990019D", DAY, {**TERMS, "all_shifted": True})
