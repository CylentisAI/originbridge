"""Pin both independent printed tariff readings, the legal chain and the exporter boundary."""
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
import json

import pytest

from cepa import cambodia as kh, market_chat, national, national_data as data
from cepa.mcp_server import _execute_tool
from test_product_operations import act, room, state, session  # noqa: F401

DAY = date(2026, 12, 29)
WHEN = DAY.isoformat()
WHERE = "UAE-KH"
ENDPOINT = "/api/markets/UAE-KH/"
INPUT = dict(basis="FOB", price_aed="100000", vnm_aed="70000", failed_shift_aed="11000")


def view(code, on=WHEN, amount=100000):
    return national.explore(WHERE, code, on, value=amount)


def test_rebuild_the_two_import_tables_and_each_pair_without_using_the_product_ui():
    assert data.partner_pins("KH") == kh.PINS
    meta = national.profile(WHERE)
    assert meta["cambodia_coverage"] == kh.coverage()
    counts = kh.coverage()
    assert counts["controls"] == meta["checked_lines"] == 26
    assert counts["heading_matches"] == 167 and counts["psr_entries"] == 25
    assert counts["annual_cells"] == 171210 and counts["checked_raster"] == 194038
    register, current, heads = kh._book()
    assert len(heads) == 1228
    assert len(current) == 11427 and len(register) == 11414
    assert set(register) - set(current) == {"66032000", "66039010", "66039020"}
    assert len(set(current) - set(register)) == 16
    assert all(
        c[:2] == "98" and kh.detail(c, DAY)["issue"] == "domestic" for c in set(current) - set(register)
    )
    issues, rates, deltas = Counter(), Counter(), Counter()
    for code, page, base, category, annual, flag in data._rows("KH"):
        t = kh.detail(code, DAY)
        r = t["statutory"]
        assert t["treaty"]["page"] == page and t["treaty"]["published"] == annual
        assert t["treaty"]["category"] == (category or "A0")
        assert t["psr"]["sources"][0]["page"] in {20, 39, 40, 41, 42}
        check = r["base"]["pct"]
        assert r["base"]["as_at"] == "2025-01-01"
        for change in sorted(r["changes"], key=lambda x: x["effective"]):
            deltas[change["sub_decree"]] += 1
            assert change["locator"]["url"].endswith(f"#page={change['pdf_page']}")
            if change["effective"] > "2025-01-01":
                assert check == change["old_pct"]
                check = change["new_pct"]
        assert t["general_pct"] == check
        if code in current:
            assert r["current_crosscheck"] and check == r["latest_pct"]
        rates[check] += 1
        issues[t["issue"]] += 1
        if t["pair"] is None:
            assert kh.illustration(t, 100000) is None
            continue
        assert code in current and not t["controls"] and flag != "unit"
        assert len(set(annual)) == 1 and category != "EX"
        assert not t["psr"]["trace_required"] and not t["psr"]["scope_required"]
        expected = (Decimal(str(check)) - min(Decimal(str(check)), Decimal(annual[0]))) * 1000
        assert kh.illustration(t, 100000)["difference_aed"] == expected
    assert deltas == {"122": 784, "229": 40, "255": 63, "265": 189, "52": 292}
    assert rates == {0: 1949, 7: 4937, 15: 3996, 35: 532}
    assert issues == dict(
        clean=5095,
        unchanged=1192,
        permit=1843,
        phytosanitary=96,
        ban=85,
        cutover=1811,
        scope=48,
        missing=3,
        trace=284,
        excluded=943,
        fuel=14,
    )


@pytest.mark.parametrize(
    "when,expected",
    [
        ("2024-01-30", None),
        ("2024-12-31", None),
        ("2025-01-01", 35),
        ("2025-12-31", 35),
        ("2026-01-01", 15),
        ("2026-03-31", 15),
        ("2026-04-01", 0),
        ("2026-12-31", 0),
        ("2027-01-01", None),
    ],
)
def test_no_backdating_or_treating_observation_as_a_continuing_legal_term(when, expected):
    ref = view("85165000", when)["national"]
    t = ref["cambodia"]
    assert t["general_pct"] == expected
    assert t["national"]["observed"] == "2026-12-29"
    assert t["statutory"]["latest_pct"] == 0
    assert not ref["eligibility_determined"]
    if expected is None:
        assert not ref["general_comparison_supported"] and not ref["comparison_supported"]
        if date.fromisoformat(when) < kh.ENTRY:
            assert ref["comparison"] is None and ref["state"] == "before_entry"
        else:
            assert ref["state"] == "rate_only"
            assert ref["comparison"]["base_aed"] is None
            assert ref["comparison"]["preference_aed"] == 0
            assert ref["comparison"]["difference_aed"] is None
    else:
        assert ref["comparison"]["difference_aed"] == expected * 1000
        assert ref["comparison"]["general"]["difference_aed"] == expected * 1000


def test_each_post_snapshot_amendment_has_an_inclusive_start_and_a_distinct_previous_day():
    changed = Counter()
    for code, item in kh._book()[0].items():
        for edit in item["changes"]:
            when = date.fromisoformat(edit["effective"])
            if when > kh.START:
                changed[code] += 1
                assert kh.detail(code, when)["general_pct"] == edit["new_pct"]
                assert kh.detail(code, when - timedelta(days=1))["general_pct"] == edit["old_pct"]
    assert len(changed) == 347 and sum(changed.values()) == 355 and list(changed.values()).count(2) == 8


@pytest.mark.parametrize(
    "code,issue",
    [
        ("66039010", "missing"),
        ("27101211", "fuel"),
        ("98010000", "domestic"),
        ("24041100", "ban"),
        ("01012100", "permit"),
        ("07011000", "phytosanitary"),
        ("04061010", "scope"),
        ("09041110", "scope"),
        ("04011010", "trace"),
        ("72159091", "cutover"),
        ("18063100", "excluded"),
    ],
)
def test_holds_cannot_be_promoted_even_with_a_submitted_value_or_material_check(code, issue):
    r = view(code)
    n = r["national"]
    assert n["cambodia"]["issue"] == issue
    assert n["comparison"] is None and n["base_pct"] is None and n["preference_pct"] is None
    assert not n["calculation_supported"] and "origin_terms" not in r
    if issue != "cutover":
        assert "stage_scenarios" not in r
    with pytest.raises(ValueError):
        national.material_trial(WHERE, code, WHEN, INPUT)


def test_real_unsettled_year_switch_cannot_escape_the_private_scenarios():
    body = dict(corridor=WHERE, hs_code="72159091", on="2026-01-30", value=100000)
    m = _execute_tool("inspect_schedule", body)
    assert m["national"] == m["evidence"]["national"]
    assert m["national"]["comparison"] is None
    assert "stage_scenarios" not in m["national"]
    assert "difference_aed" not in json.dumps(m["national"])
    assert "stage_scenarios" not in view("72159091", "2026-01-30", None)
    a, b = m["stage_scenarios"]
    assert [a["year"], b["year"]] == [3, 2]
    assert [a["trial"]["difference_aed"], b["trial"]["difference_aed"]] == [1400, 930]
    assert all(not r["use_for_pricing"] and not r["origin_verified"] for r in (a, b))
    same = view("72159091", "2026-01-31")
    assert [s["year"] for s in same["stage_scenarios"]] == [3, 3]
    assert same["national"]["comparison"] is None


@pytest.mark.parametrize(
    "code,route,shift",
    [
        ("33049920", "general", "CTH"),
        ("09011190", "COFFEE", None),
        ("09021010", "CC", "CC"),
        ("15121100", "OIL", "CTSH"),
        ("08111000", "QVC", None),
    ],
)
def test_article_34_limits_and_separate_tolerance_on_the_chosen_basis(code, route, shift):
    r = view(code)
    assert r["national"]["cambodia"]["psr"]["route"] == route
    for basis, limit, subset in [("EXW", 65000, 15000), ("FOB", 60000, 10000)]:
        for delta in (Decimal("0"), Decimal(".01")):
            terms = dict(basis=basis, price_aed=100000, vnm_aed=str(limit + delta))
            if shift:
                terms["failed_shift_aed"] = str(subset + delta)
            result = national.material_trial(WHERE, code, WHEN, terms)
            assert result["content"]["within"] is (not delta)
            if shift:
                assert result["tolerance"]["shift"] == shift
                assert result["tolerance"]["basis"] == basis
                assert result["tolerance"]["within"] is (not delta)
            else:
                assert not result["tolerance"]


def test_bilingual_handsets_keep_licences_controls_and_assignment_distinct():
    for code, snippet in [
        ("01012100", "import licensing"),
        ("24041100", "import prohibition"),
        ("07011000", "phytosanitary certificate"),
    ]:
        tag, (en, ar), extra = market_chat.query(f"Tariff KH {code} {WHEN}", None)
        assert tag == "market_detail" and en.count(snippet) == 1
        assert "Authority" in en and "الجهة المعنية" in ar
        assert "conditional 0%" not in en and extra["sources"]
    assert "national_question" in market_chat.query(f"Tariff KH 330499 {WHEN}", None)[2]
    for basis, percentage in [("FOB", 10), ("EXW", 15)]:
        _, (en, ar), extra = market_chat.query(
            f"Origin test KH 33049920 {WHEN} {basis} 100000 VNM 70000 failed 11000", None
        )
        assert f"{percentage}%" in en and str(percentage) in ar and "11000" not in extra["tariff"]


def test_private_web_mcp_origin_and_date_all_agree_and_leave_the_shipment_alone(room):  # noqa: F811
    key = act(room, "studio", "shipment")["case_id"]
    before = state(room, key=key)["case"]
    body = dict(hs="33049920", on=WHEN)
    web = room.post(ENDPOINT + "compare", json={**body, "value": 100000})
    assert web.status_code == 200 and "no-store" in web.headers["cache-control"]
    menu = web.json()
    assert menu["national"]["comparison"]["general"]["difference_aed"] == 35000
    inputs = dict(INPUT, edition=menu["origin_terms"]["control"])
    post = room.post(ENDPOINT + "materials", json={**body, **inputs})
    assert post.status_code == 200 and "no-store" in post.headers["cache-control"]
    args = dict(corridor=WHERE, hs_code=body["hs"], on=WHEN, value=100000, materials=inputs)
    m = _execute_tool("inspect_schedule", args)
    assert m["origin_test"] == post.json() and not post.json()["shipment_changed"]
    assert m["national"] == m["evidence"]["national"] == menu["national"]
    assert "failed_shift_aed" not in json.dumps(m["national"])
    for change in (
        {"failed_shift_aed": "71000"},
        {"price_aed": True},
        {"vnm_aed": "1.111"},
        {"edition": "x" * 64},
        {"basis": "CIF"},
    ):
        assert room.post(ENDPOINT + "materials", json={**body, **inputs, **change}).status_code in (400, 422)
        with pytest.raises(ValueError):
            _execute_tool("inspect_schedule", {**args, "materials": {**inputs, **change}})
    assert state(room, key=key)["case"] == before
