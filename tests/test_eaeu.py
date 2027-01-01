"""Cross-reader, duty and chat assertions using only the pinned EAEU archive."""
from datetime import date
from collections import Counter
from fractions import Fraction
from decimal import Decimal
import pytest

from cepa import eaeu as ee, national as n, national_data as db, origin_math
from test_product_operations import room, talk  # noqa: F401

DAY = date(2026, 12, 29)
MARKET = "UAE-EAEU"


def report(k, on=DAY, value=100000):
    return n.reading(MARKET, k, on, value=value)


def test_registration_and_exact_union_direction():
    assert db.partner_pins("EAEU") == ee.PINS and len(ee.references()) == 133
    b = ee._book()
    assert b["direction"] == "AE-EAEU-KZ" and b["entry"] == "2026-10-06"
    assert len(b["items"]) == 13367 and len(b["headings"]) == 7764
    assert b["counts"] == {
        "archived": 72,
        "exclusion": 1943,
        "matched_stages": 5630,
        "quota": 146,
        "special": 6,
        "unlisted_default": 5330,
    }
    assert sum(len(v["signed"] or []) for v in b["items"].values()) == 13130
    assert len(ee.MANUAL) == 70
    assert sum(1 for v in b["items"].values() if v["cet"] and v["cet"]["changed"]) == 291
    for k, p, base, cat, cells, flag in db._rows("EAEU"):
        row = b["items"][k]
        (offer,) = row["signed"]
        assert offer["category"] == cat and offer["page"] == p and 165 <= p <= 455
        if cells:
            assert cells == [x.replace(",", ".") for x in offer["periods"]]
        if row["cet"] and cat in ("E-5", "E-7") and not flag:
            assert [x.replace(",", ".") for x in row["board"]["periods"]] == cells
    assert ee.coverage()["statuses"]["comparison"] == 6448


@pytest.mark.parametrize(
    "day,preference,current",
    [
        ("2026-10-05", None, None),
        ("2026-10-06", 8.3, None),
        ("2026-11-01", 8.3, 10),
        ("2026-12-29", 8.3, 10),
        ("2026-12-30", 8.3, None),
        ("2027-01-01", 6.7, None),
        ("2030-12-31", 1.7, None),
        ("2031-01-01", 0, None),
        ("2035-01-01", 0, None),
    ],
)
def test_paper_sacks_cutovers(day, preference, current):
    r = report("4819300001", date.fromisoformat(day))
    assert r["preference_pct"] == preference
    assert r.get("general_pct") == current and r["control_checked"]
    assert not r["eligibility_determined"]
    projection = day in ("2026-12-30", "2027-01-01")
    assert r["calculation_supported"] is (current is not None or projection)
    if projection:
        assert r["shipment_scope"] == "forecast" and not r["general_comparison_supported"]
        assert r["shipment_outlook"]["comparison_pct"] == 10
        assert r["shipment_outlook"]["preference_pct"] == preference
    if current:
        assert r["comparison"]["difference_aed"] == 1700
        assert r["comparison"]["general"]["difference_aed"] == 1700
        assert r["eaeu"]["implementation"]["source"]["page"] == 408
        assert r["eaeu"]["offers"][0]["source"]["page"] == 301
        assert r["eaeu"]["statutory"]["source"]["page"] == 22
    elif r["comparison"]:
        assert r["comparison"]["difference_aed"] is None


@pytest.mark.parametrize(
    "code,issue",
    [
        ("0101210000", "trace"),
        ("0307910000", "scope_change"),
        ("0403901100", "scope"),
        ("0306151000", "mixed"),
        ("8481806310", "document"),
        ("2510200000", "margin"),
        ("1207999600", "archived"),
        ("1207999601", "national"),
        ("1806909000", "excluded"),
        ("8112924100", "archived"),
        ("8112924101", "national"),
    ],
)
def test_hold_specific_warnings(code, issue):
    v = report(code)
    assert v["eaeu"]["issue"] == issue
    assert v["preference_pct"] is None and v["comparison"] is None
    assert origin_math.terms(v) is None
    assert not v["calculation_supported"] and not v["eligibility_determined"]


def test_zero_with_note_23_is_not_23_percent():
    v = report("8481806310")["eaeu"]
    assert v["conditions"][0]["number"] == 2
    assert v["statutory"]["general_pct"] == 5 and v["statutory"]["printed"] == "0"
    assert v["statutory"]["note"]["number"] == 804 and v["statutory"]["note"]["end"] == "2027-09-30"
    assert v["wto"]["alternative_pct"] == 0 and v["wto"]["note"] == 23
    assert v["wto"]["date_change"] == {"route": "cet", "when": "2027-10-01", "page": 305}
    assert not v["pair"]
    other = ee.detail("4408393002", DAY)
    assert other["statutory"]["note"]["number"] == 805
    assert other["statutory"]["general_pct"] == 10 and other["wto"]["alternative_pct"] == 5
    for code in ("1207999601", "8536508002", "7110110009", "7606122003", "7606129203"):
        item = ee.detail(code, DAY)
        assert item["wto"]["alternative_pct"] is None


def test_no_silent_suffix_and_cable_transposition():
    assert not report("481930")["exact"]
    assert not ee.detail("481930", DAY)
    old = report(ee.OLD, date(2026, 12, 26))
    assert old["possible_codes"] == [ee.OLD] and old["state"] == "rate_only"
    assert report(ee.NEW[0], date(2026, 12, 26))["state"] == "unknown"
    archived = report(ee.OLD, ee.CABLE)
    assert archived["state"] == "withdrawn"
    assert archived["possible_codes"] == archived["eaeu"]["successors"] == list(ee.NEW)
    for code in ee.NEW:
        v = report(code)
        assert v["exact"] and v["state"] == "normal_only" and not v["comparison"]
        assert v["eaeu"]["statutory"]["general_pct"] == 0


@pytest.mark.parametrize("prefix", ["710691", "710812", "711011"])
def test_scm_residual_and_refined_description(prefix):
    for suffix in ("0001", "0009"):
        v = report(prefix + suffix)
        assert v["eaeu"]["issue"] == "special" and not v["comparison"]
        assert v["eaeu"]["implementation"]["special"] and len(v["eaeu"]["offers"]) == (
            1 if suffix == "0001" else 2
        )
        assert "re-refine" in v["next"][0]


def test_quota_boundary_across_two_pages():
    rows = ee._book()["quotas"]
    assert sum(len(x["codes"]) for x in rows) == 146
    assert len(set(k for x in rows for k in x["codes"])) == 146
    assert rows[-1]["page"] == 29 and rows[-1]["end"] == 30
    assert rows[0]["annual"] == [1000, 1500, 2000]
    for k in (code for x in rows for code in x["codes"]):
        v = report(k)
        assert v["state"] == "quota" and v["comparison"] is None
        assert not v["eaeu"]["pool"]["allocation_verified"]
        assert not v["eaeu"]["pool"]["licence_verified"]
    p = report("7610100000")["eaeu"]["pool"]
    assert p["tonnes"] == [3850] and len(p["codes"]) == 19


def test_spice_requires_both_tests_exactly():
    def test(v, failed):
        return n.material_trial(
            MARKET,
            "0910910500",
            DAY.isoformat(),
            dict(basis="EXW", price_aed=100000, vnm_aed=v, failed_shift_aed=failed),
        )

    a = test(70000, 10000)
    assert a["terms"]["method"] == "QVC" and a["terms"]["shift"] == "CTSH"
    assert a["terms"]["tolerance"] == 10 and a["content"] is None
    assert a["combined"]["both_within"] and a["combined"]["required_pct"] == 30
    for vals in (("70000.01", 10000), (70000, "10000.01")):
        assert not test(*vals)["combined"]["both_within"]


def test_market_chat_asks_about_circulation_before_quoting(room):  # noqa: F811
    def ask(command):
        return talk(room, command)["messages"][-1]

    first = ask("Market KZ 3304990000 2026-12-29")
    assert all(x in first["en"] for x in ("6.5%", "5%", "Kazakhstan only", "onward movement"))
    assert first["national_question"]["purpose"] == "circulation" and first["read_only"]
    second = ask("Kazakhstan only")
    assert second["read_only"] and "conditional release" in second["en"]
    ask("سوق KZ 3304990000 2026-12-29")
    onward = ask("نقل لاحق")
    assert onward["read_only"] and "duty adjustment" in onward["en"]
    assert "الإفراج" in onward["ar"]
    c = ask("Market KZ 8544700000 2026-12-29")
    assert c["national_question"]["prefix"] == "854470"
    assert "8544700009" in ask("8544700009")["en"]


def test_every_destination_line_is_consistent_and_amounts_recompute_as_fractions():
    def cents(term):
        return (Fraction(term.replace(",", ".")) * 12345678 / 100 + Fraction(1, 2)) // 1

    book = ee._book()
    states, prices = Counter(), Counter()
    for k, row in book["items"].items():
        v = report(k, value=123456.78)
        item = v["eaeu"]
        state = v["state"]
        states[state] += 1
        assert state == item["status"]
        assert not v["eligibility_determined"]
        assert v["calculation_supported"] is (state == "comparison" and item["origin_trial"])
        if v["calculation_supported"]:
            assert v["shipment_scope"] == "full" and v["shipment_comparison_basis"] == "dated"
        if state == "comparison":
            assert v["general_comparison_supported"] and v["rule_verified"] and v["staging_verified"]
            normal = row["cet"]["rate"]
            note = book["notes"].get(str(row["cet"]["note"]))
            if note and note["scope"] == "temporary":
                normal = note["temporary_term"]
            expected = cents(normal) - cents(row["signed"][0]["periods"][0])
            assert Decimal(str(v["comparison"]["general"]["difference_aed"])) * 100 == expected >= 0
            assert not item["wto"] or not item["wto"]["date_in_scope"]
            prices["positive" if expected else "equal"] += 1
        elif state == "rate_only":
            assert v["preference_pct"] is not None and v["comparison"]["base_aed"] is None
            assert v["comparison"]["difference_aed"] is None and "general" not in v["comparison"]
        else:
            assert v["comparison"] is None and v["preference_pct"] is None and origin_math.terms(v) is None
        assert bool(origin_math.terms(v)) == item["origin_trial"]
    assert dict(states) == ee.coverage()["statuses"]
    assert dict(prices) == {"positive": 4991, "equal": 1457}
