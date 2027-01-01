"""End-to-end destination-law joins, separate from the historic manual controls."""
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import json

import pytest

from cepa import chile, market_chat, market_sources, national, national_data as db, origin_math, serbia
from cepa.mcp_server import _execute_tool
from test_product_operations import act, room, state, talk  # noqa: F401

ON = date(2026, 12, 29)
DAY = ON.isoformat()


def report(iso, code, on=DAY, value=100000):
    return national.reading("UAE-" + iso, code, date.fromisoformat(on), value=value)


def inputs(iso, code, **changes):
    args = dict(basis="EXW", price_aed="100000", vnm_aed="65000", failed_shift_aed="15000")
    return national.material_trial("UAE-" + iso, code, DAY, {**args, **changes})


def test_chilean_concordance_is_complete_and_independent_of_the_original_checks():
    rows, headings, coverage, old = chile._book()
    assert coverage["items"] == len(rows) == 8738
    assert coverage["stages"] == 26091
    assert coverage["cross_checked"] == 7059 and coverage["conflicts"] == 37
    assert len(old) == 20 and old["88061000"][3] == "6"
    assert len(db.CHECKS["CL"]) == 17
    assert len(headings["0406"]) == 2
    assert "1208" not in headings and "1209" in headings
    assert "refinamiento" in headings["1515"][0]["left"]
    assert headings["1515"][0]["through"] == 8
    assert "1509" not in headings
    counts = Counter()
    for k, loc, base, category, periods, flag in db._rows("CL"):
        row = rows[k]
        assert row["page"] == loc and 24 <= loc <= 458
        assert row["row"] > 1 and row["label"]
        assert row["base"] == base and row["category"] == category
        assert row["periods"] == list(periods)
        customs = row["customs"]
        assert 1 <= customs["section"] <= 21 and customs["row"] > 300
        counts[category] += 1
        if category == "EX":
            assert not periods and not base and flag == "terms"
            continue
        assert base == customs["duty"]
        margins = ("33.3", "66.7", "100") if category == "E(3)" else ("100",) * 3
        for cell, reduction in zip(periods, margins, strict=True):
            expected = Decimal(base) * (1 - Decimal(reduction) / 100)
            assert Decimal(cell) == expected.quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
    assert counts == {"E(0)": 8651, "E(3)": 46, "EX": 41}
    assert Counter(x["layout"] for x in rows.values()) == {
        "description": 2, "twin": 10, "direct": 8297, "final": 429,
    }
    assert {k for k, x in rows.items() if x["layout"] == "description"} == {"12119080", "96180000"}
    assert sum(len(r["continuation"]) for r in rows.values()) == 13
    assert rows["96110000"]["label"].endswith("componedor, de mano.")
    assert rows["97040000"]["continuation"]


@pytest.mark.parametrize("code,reason", [
    ("23024000", "wording"), ("28332700", "wording"), ("01012100", "obtained"), ("04061010", "scope"),
    ("27011100", "energy"), ("33049960", "sets"), ("71061000", "metals"), ("10019100", "EX"),
    ("88062100", "archived"),
])
def test_chile_ambiguous_and_special_rows_never_acquire_prices(code, reason):
    r = report("CL", code)
    assert r["chile"]["issue"] == reason
    assert not r["comparison"] and r["preference_pct"] is None
    assert origin_math.terms(r) is None
    if reason == "EX":
        assert r["state"] == "excluded"
    elif reason == "archived":
        assert not r["exact"] and r["state"] == "withdrawn"
    else:
        assert r["state"] == "conditions"
    assert all(r["next"])


@pytest.mark.parametrize("day,expect", [("2025-11-23", None), ("2025-11-24", 4), ("2025-12-31", 4),
                                       ("2026-01-01", 2), ("2026-12-29", 2), ("2026-12-30", 2),
                                       ("2026-12-31", 2), ("2027-01-01", 0)])
def test_chile_staged_tea_uses_only_published_base(day, expect):
    r = report("CL", "09021000", day)
    assert not r["control_checked"] and r["line_verified"] and r["staging_verified"] and r["rule_verified"]
    dated = day in ("2026-12-29", "2026-12-30")
    assert r["preference_pct"] == expect and r["chile"]["ordinary_current"] is dated
    assert r["rule_url"].endswith("#page=7")
    assert r["calculation_supported"] is (expect is not None) and not r["eligibility_determined"]
    assert r["general_comparison_supported"] is dated
    assert r["shipment_scope"] == ("held" if expect is None else "full" if dated else "benchmark")
    if expect is not None:
        assert r["comparison_basis"] == ("dated" if dated else "historical")
    if expect is None:
        assert not origin_math.terms(r)
        assert not r["comparison"]
    else:
        assert r["comparison"]["difference_aed"] == 1000 * (6 - expect)
        assert "2023" in r["next"][0]


def test_serbian_active_and_archived_codes_remain_distinct_from_legacy():
    assert db.partner_pins("RS") == serbia.PINS
    before = report("RS", "3304990000", "2025-05-31")
    assert before["state"] == "before_entry" and not before["comparison"]
    older = report("RS", "3304990000", "2028-01-01")
    assert older["preference_pct"] == 3 and not older["serbia"]["pair"]
    assert not origin_math.terms(older)
    active = report("RS", "3102101200")
    assert active["state"] == "source_warning" and active["exact"] and not active["comparison"]
    assert active["serbia"]["issue"] == "no_annex_link"
    assert active["page"] == 618 and active["source_url"].endswith("#page=618")
    assert "3102101200" in report("RS", "310210")["possible_codes"]
    for code in ("3915907000", "2106909890", "1006306900", "0101210000", "3902100090"):
        r = report("RS", code)
        assert not r["comparison_supported"] and not origin_math.terms(r)
        assert "illustration" not in national.explore("UAE-RS", code, DAY, value=100000)["national"]["serbia"]
    data = report("RS", "3304990000")
    assert "illustration" not in data["serbia"]
    assert data["comparison"]["difference_aed"] == 6000
    assert national.explore("UAE-RS", "3304990000", DAY, value=100000)["national"]["serbia"]["illustration"]["difference_aed"] == 6000


@pytest.mark.parametrize("iso,code,rate", [("CL","84818090",15), ("RS","8501101000",20)])
def test_both_requirements_and_standalone_have_distinct_answers(iso, code, rate):
    limit = rate * 1000
    for failed in (limit-1, limit, limit+.01):
        for vnm in (65000, 65000.01, 70000, 75000, 75000.01):
            r = inputs(iso, code, vnm_aed=vnm, failed_shift_aed=failed)
            assert (r["content"]["within"], r["combined"]["both_within"]) == (
                Fraction(str(vnm)) <= 65000, Fraction(str(vnm)) <= 75000 and Fraction(str(failed)) <= limit)
            assert r["tolerance"]["basis"] == "EXW"
            assert not r["eligibility_determined"]
    lone = inputs(iso, code, vnm_aed=71000, failed_shift_aed=None)
    assert not lone["content"]["within"] and lone["combined"]["both_within"] is None
    assert not lone["combined"]["shift_checked"]


def test_chile_exworks_only_shift_and_same_heading_ceiling():
    with pytest.raises(ValueError, match="ex-works"):
        inputs("CL", "84818090", basis="FOB")
    dual = inputs("CL", "84818090", basis="FOB", exw_aed=80000, failed_shift_aed=12000.01)
    assert dual["content"]["excess_aed"] == 5000 and dual["combined"]["content"]["room_aed"] == 5000
    assert dual["tolerance"]["excess_aed"] == .01 and not dual["combined"]["both_within"]
    comb = inputs("CL","33049990", same_heading_aed=20000.01)
    assert comb["tolerance"]["within"] and comb["content"]["within"]
    assert comb["same_heading"]["excess_aed"] == .01
    for k, changes in (("33049990",dict(same_heading_aed=14000)), ("84818090",dict(same_heading_aed=20000)),
                       ("33049990",dict(exw_aed=80000)), ("61012000",{}), ("15071000",{})):
        with pytest.raises(ValueError):
            inputs("CL",k,**changes)
    for k in ("61012000","15071000"):
        assert inputs("CL", k, failed_shift_aed=None)["content"]["within"]


def test_jordan_requires_total_for_product_caps_and_never_acts_on_portal_display():
    general = inputs("JO", "3304990000")
    assert general["ceiling"]["within"] and general["ceiling"]["materials"] == "non_originating"
    assert general["content"] is None
    product = inputs("JO", "8501101000", all_materials_aed=65000.01)
    assert product["ceiling"]["excess_aed"] == .01 and product["tolerance"]["within"]
    assert product["ceiling"]["materials"] == "all"
    assert not inputs("JO","8501101000")["ceiling"]
    with pytest.raises(ValueError):
        inputs("JO","8501101000",all_materials_aed=50000)
    with pytest.raises(ValueError):
        inputs("JO","3304990000",all_materials_aed=70000)
    for code in ("0303570000", "721310000", "09012100100", "2102209000"):
        r = report("JO", code)
        assert not r["comparison"] and not origin_math.terms(r) and not r["jo_gazette"]["apply_rate"]
    assert not origin_math.terms(report("JO", "3304990000", "2025-07-01"))


@pytest.mark.parametrize("iso,code", [("JO","3304990000"), ("ID","30041020"), ("CL","84818090"),
                                       ("RS","3304990000"), ("ID","39011012")])
def test_all_source_bytes_pinned_and_snapshots_immutable(iso, code):
    r = report(iso, code)
    sources = market_sources.evidence(r)
    assert len(sources) == len({s["url"] for s in sources})
    for entry in sources:
        assert entry["url"].startswith("https://") and entry["label"] and entry["kind"] == "national"
    assert set(r["supplements"]) == set(db.partner_pins(iso))
    assert all(k.startswith(iso.lower()+"-") for k in r["supplements"])
    field, _ = market_sources.READERS[iso]
    expected = json.dumps(r, sort_keys=True)
    r[field]["sources"][0]["url"] = "invalid"
    assert json.dumps(report(iso,code), sort_keys=True) == expected
    assert not r["eligibility_determined"]
    assert r["calculation_supported"] is (iso in ("CL","RS"))
    if iso in ("CL","RS"):
        assert r["shipment_scope"] == "full" and r["shipment_policy"] and r["rule_verified"]


@pytest.mark.parametrize("iso,code,data,field", [
    ("CL","84818090", {"basis":"FOB","exw_aed":"85000","failed_shift_aed":"12000"}, "combined"),
    ("RS","8501101000", {"failed_shift_aed":"20000"}, "combined"),
    ("CL","33049990", {"same_heading_aed":"20000"}, "same_heading"),
    ("JO","8501101000", {"all_materials_aed":"72000"}, "ceiling")])
def test_mcp_and_private_post_agree_without_case_mutation(room, iso, code, data, field):  # noqa: F811
    where = "UAE-" + iso
    menu = national.explore(where,code,DAY)["origin_terms"]
    params = {"basis":"EXW","price_aed":"100000","vnm_aed":"68000","edition":menu["control"], **data}
    path = "/api/markets/" + where + "/materials"
    response = room.post(path, json={"hs":code,"on":DAY, **params})
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    mcp = _execute_tool("inspect_schedule", {"corridor":where, "hs_code":code, "on":DAY, "materials":params})
    assert mcp["origin_test"] == response.json()
    assert response.json()[field] and not response.json()["shipment_changed"]
    assert "vnm_aed" not in json.dumps(mcp["national"])


def test_agent_names_the_condition_in_both_languages(room):  # noqa: F811
    key = act(room, "studio", "shipment")["case_id"]
    was = state(room, key=key)["case"]
    for text, en, ar in [
        ("Origin test CL 84818090 2026-12-29 FOB 100000 VNM 68000 failed 12000 exw 85000", "both figures", "الرقمان"),
        ("اختبار المنشأ JO ٨٥٠١١٠١٠٠٠ ٢٠٢٦-١٢-٢٩ سعر المصنع ١٠٠٠٠٠ مواد غير منشأة ٦٥٠٠٠ كل المواد ٦٥٠٠٠٫٠١","AED 0.01","جميع المواد"),
        ("Market ID 30041020 2026-12-29","Ointment","مرهم"),
        ("Market JO 3304990000 2026-12-29","field 36","الخانة"),
        ("Market RS 2106909890 2026-12-29","Plant-based","نباتية"),
    ]:
        answer = talk(room,text)["messages"][-1]
        assert answer["read_only"] and en in answer["en"] and ar in answer["ar"], answer["ar"]
        assert "68000" not in answer["tariff"] and answer["sources"]
    now = state(room,key=key)["case"]
    assert (was["revision"],was["shipment"]) == (now["revision"],now["shipment"])
    assert "unknown" not in market_chat.query("Market CL 33049990",None)[1][0].lower()
