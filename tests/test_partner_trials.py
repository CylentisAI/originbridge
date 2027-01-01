"""The import calculation and rule tests stay independent on all surfaces."""
from datetime import date
from fractions import Fraction

import pytest
from cepa import market_chat, national
from cepa.mcp_server import _execute_tool
from test_product_operations import room, talk  # noqa: F401

DAY = "2026-12-29"


def trial(iso, code, **kw):
    opts = dict(basis="EXW", price_aed="100000", vnm_aed="65000")
    return national.material_trial("UAE-" + iso, code, DAY, {**opts, **kw})


def test_kr_textile_routes_are_alternatives_with_milligram_precision():
    v = trial("KR", "6109101000", failed_shift_aed="12400", good_g="1000", failed_g="99.999")
    assert v["weight"]["within"] and v["weight"]["limit_g"] == "100.000"
    assert not v["tolerance"]["within"] and v["tolerance"]["excess_aed"] == 2400
    assert v["weight"]["alternative_to_value"]
    for mg in (1, 8, 98, 1403, 34892, 780007, 98999999999):
        for fail in (mg // 10, mg // 10 + 1):
            result = trial(
                "KR", "6109101000", good_g=f"{mg//1000}.{mg%1000:03d}", failed_g=f"{fail//1000}.{fail%1000:03d}"
            )
            assert result["weight"]["within"] == (Fraction(fail, mg) <= Fraction(1, 10))
            assert result["tolerance"] is None


@pytest.mark.parametrize(
    "kw",
    [
        {"good_g": 1},
        {"failed_g": "2"},
        {"good_g": "0", "failed_g": "1"},
        {"good_g": 1, "failed_g": False},
        {"good_g": "1000.0", "failed_g": "-1"},
        {"good_g": "10.32", "failed_g": "0.0001"},
        {"good_g": "1e5", "failed_g": 2},
        {"good_g": "100", "failed_g": 0, "failed_shift_aed": "12.00"},
        {"good_g": "10", "failed_g": 1, "failed_shift_aed": "0"},
        {"parts_heading": "same_heading"},
    ],
)
def test_invalid_or_inconsistent_weight_facts_fail_closed(kw):
    with pytest.raises(ValueError):
        trial("KR", "6109101000", **kw)


def test_ge_textile_has_distinct_weight_and_processing_conditions():
    with pytest.raises(ValueError):
        trial("GE", "52010000000", good_g=10, failed_g=2)  # Not a national item
    assert trial("GE", "54041100000", good_g=10, failed_g=2)["weight"]["within"]
    assert not trial("GE", "54041100000", good_g=10, failed_g="2.001")["weight"]["within"]
    with pytest.raises(ValueError):
        trial("GE", "61091000000", good_g=10, failed_g=2)
    with pytest.raises(ValueError):
        trial("KR", "3304991000", good_g=10, failed_g=2)


def test_korean_parts_need_explicit_relationship_and_exw_value():
    # The earlier example put AED 65,000 of materials into AED 60,000 EXW.
    # It must stop. Repeat the 15% boundary on reconcilable amounts.
    for parts in ("same_heading", "otherwise"):
        with pytest.raises(ValueError, match="Reconcile"):
            trial("KR", "8471300000", basis="FOB", failed_shift_aed="9000", exw_aed="60000",
                  parts_heading=parts)
    kw = {"basis": "FOB", "failed_shift_aed": "10500", "exw_aed": "70000"}
    with pytest.raises(ValueError):
        trial("KR", "8471300000", **kw)
    with pytest.raises(ValueError):
        trial("KR", "8471300000", parts_heading="same_heading", basis="FOB", failed_shift_aed=9000)
    for heading, digits in (("same_heading", 6), ("otherwise", 4)):
        x = trial("KR", "8471300000", parts_heading=heading, **kw)
        assert x["tolerance"]["within"] and x["tolerance"]["digits"] == digits
        assert x["content"]["excess_aed"] == 5000 and x["tolerance"]["basis"] == "EXW"
    assert not trial("KR", "8471300000")["tolerance"]


def test_one_rule_two_routes_and_mandatory_shift():
    x = trial("GE", "84818011000", failed_shift_aed=20000, vnm_aed=75000)
    assert not x["content"]["within"] and x["combined"]["both_within"]
    assert not trial("GE", "84818011000", failed_shift_aed="20000.01", vnm_aed=75000)["combined"]["both_within"]
    y = trial("CR", "8481801000", vnm_aed=74000, failed_shift_aed="10000.01")
    assert y["combined"]["content"]["within"] and not y["combined"]["both_within"]
    z = trial("CR", "1806900000", failed_shift_aed=10000)
    assert not z["content"] and z["tolerance"]["shift"] == "CTH"
    with pytest.raises(ValueError):
        trial("CR", "1806900000")
    assert trial("MY", "8481807100", failed_shift_aed=20000)["tolerance"]["within"]


def test_same_customs_arithmetic_in_browser_mcp_chat(room):  # noqa: F811 - pytest fixture
    code = "6109101000"
    x = national.explore("UAE-KR", code, DAY)
    fields = {
        "edition": x["national"]["version"],
        "basis": "EXW",
        "price_aed": "100000",
        "vnm_aed": "65000",
        "good_g": "1000",
        "failed_g": "99.999",
        "failed_shift_aed": "12400",
    }
    response = room.post("/api/markets/UAE-KR/materials", json={"on": DAY, "hs": code, **fields})
    assert response.status_code == 200
    result = _execute_tool(
        "inspect_schedule", {"corridor": "UAE-KR", "on": DAY, "hs_code": code, "materials": fields}
    )
    assert result["origin_test"] == response.json()
    assert "origin_test" not in result["national"]
    a = talk(
        room,
        "اختبار المنشأ KR ٦١٠٩١٠١٠٠٠ ٢٠٢٦-١٢-٢٩ EXW ١٠٠٠٠٠ VNM ٦٥٠٠٠ لم تتحول ١٢٤٠٠ وزن ١٠٠٠غ لم تتحول ٩٩٫٩٩٩غ",
    )["messages"][-1]
    assert a["read_only"] and "99.999 g" in a["en"] and "2,400.00" in a["ar"]
    assert "٦٥٠٠٠" not in a["tariff"] and "99.999" not in a["tariff"]
    b = market_chat.query(
        "Origin test KR 8471300000 2026-12-29 FOB 100000 VNM 65000 failed 9000 EXW 60000 parts same", None
    )
    assert "Reconcile" in b[1][0]
    b = market_chat.query(
        "Origin test KR 8471300000 2026-12-29 FOB 100000 VNM 65000 failed 10500 EXW 70000 parts same", None
    )
    assert "CTSH" in b[1][0] and "15%" in b[1][0]


@pytest.mark.parametrize(
    "iso,code",
    [
        ("GE", "01012100000"),
        ("MY", "0101210000"),
        ("KR", "0101211000"),
        ("CR", "0104201000"),
        ("GE", "39233010100"),
        ("KR", "8481802000"),
        ("KR", "8481802010"),
        ("KR", "1901901000"),
        ("KR", "2710124000"),
        ("CR", "330499000010"),
    ],
)
def test_controlled_cases_never_produce_a_claim(iso, code):
    x = national.explore("UAE-" + iso, code, DAY, value=100000)
    assert not x["national"].get("general_comparison_supported")
    assert "origin_terms" not in x
    assert not x["national"]["comparison"]


def test_exemptions_basis_and_history_cannot_leak_into_current_relief():
    m = national.reading("UAE-MY", "8481807100", date.fromisoformat(DAY), value=150000)
    assert m["comparison"]["difference_aed"] is None
    assert m["comparison"]["general"]["difference_aed"] == 12450
    x = national.reading("UAE-GE", "25061000000", date.fromisoformat(DAY), value=100000)
    assert x["georgia"]["treaty"]["base_pct"] == 12 and x["general_pct"] == 0
    assert x["comparison"]["difference_aed"] == x["comparison"]["general"]["difference_aed"] == 0
    later = national.reading("UAE-KR", "3304991000", date(2027, 1, 1), value=100000)
    assert later["preference_pct"] == 3.9 and not later["general_comparison_supported"]
    assert later["comparison"]["difference_aed"] is None
    assert "general" not in later["comparison"]


@pytest.mark.parametrize("basis,min_content,price_ceiling", [("EXW", 25, 75000), ("FOB", 30, 70000)])
def test_azerbaijan_does_not_turn_parts_question_into_a_free_choice(basis, min_content, price_ceiling):
    params = {"basis":basis, "vnm_aed":price_ceiling, **({"exw_aed":"100000"} if basis=="FOB" else {})}
    v = trial("AZ", "8481807390", **params, parts_heading="same_heading", failed_shift_aed=20000)
    assert not v["content"]["within"] and v["combined"]["both_within"]
    assert v["combined"]["required_pct"]==min_content
    assert v["tolerance"]["digits"]==6
    bad = trial("AZ", "8481807390", **params, parts_heading="same_heading", failed_shift_aed="20000.01")
    assert not bad["combined"]["both_within"]
    other = trial("AZ", "8481807390", **params, parts_heading="otherwise", failed_shift_aed=20000)
    assert other["tolerance"]["digits"]==4 and other["combined"] is None
    with pytest.raises(ValueError):
        trial("AZ","8481807390",**params,failed_shift_aed=0)


def test_same_heading_covers_different_materials_in_dr_congo_and_turkiye():
    tr = trial("TR","330499001000",failed_shift_aed=20000)
    assert tr["tolerance"]["within"] and not tr["ceiling"]["within"]
    assert "same_heading_exw_pct" not in tr["terms"] and tr["same_heading"] is None
    with pytest.raises(ValueError):
        trial("TR","330499001000",same_heading_aed=20000)
    cd = trial("CD","33061000",failed_shift_aed="15000.01",same_heading_aed=20000)
    assert cd["same_heading"]["within"] and not cd["tolerance"]["within"]
    assert not cd["eligibility_determined"]
    for k in ("same_heading_aed","vnm_aed"):
        with pytest.raises(ValueError,match="ex-works price"):
            trial("CD","33061000",**{k:"100000.01"})


def test_three_dated_readings_private_prices_and_public_conditions(room):  # noqa: F811
    v=national.explore("UAE-CD","73064000",DAY,value=100000)["national"]
    assert v["comparison"]["reference_kind"]=="treaty_base"
    assert v["comparison"]["difference_aed"]==1000
    current=v["comparison"]["general"]
    assert current["reference_kind"]=="dated" and current["difference_aed"]==11000
    assert v["eligibility_determined"] is False
    a=talk(room,"Market CD 09011100 "+DAY)["messages"][-1]
    assert "skips 0901" in a["en"] and "8-digit" not in a["en"] and "national_question" not in a
    b=talk(room,"Market TR 330499001000 "+DAY)["messages"][-1]
    assert all(x in b["en"] for x in ("main duty 0%", "İGV E73", "15.9%", "ticaret.gov.tr"))
    assert "15.9" in b["ar"]
    c=talk(room,"Market AZ 8481807390 "+DAY)["messages"][-1]
    assert "Ordinary 0%" in c["en"] and "5%" not in c["en"].split("CTH")[0]
    assert all(r["read_only"] for r in (a,b,c))
