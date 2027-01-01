"""Independent invariants for the Israeli tariff, origin and market interface."""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal

import pytest

from cepa import israel as il, national, national_data as data, origin_math


def read(k, on=il.LAST):
    return il.detail(k, on)


def public(k, on=il.LAST):
    return national.reading("UAE-IL", k, on, value=100000)


def test_authority_and_accounting():
    assert data.partner_pins("IL") == il.PINS
    refs = il.references()
    assert len(refs) == len({r["sha256"] for r in refs}) == 11
    assert all(s["url"].startswith("https://") and s.get("pages", [1])[0] == 1 for s in refs)
    a = il.coverage()
    assert (a["national"], a["treaty"], a["items"], a["shared_codes"]) == (8771, 8938, 9114, 8596)
    assert (a["original_controls"], a["origin_rows"], a["amendments"]) == (19, 121, 48)
    assert sum(a["statuses"].values()) == a["items"]
    assert sum(a["rules"].values()) == a["treaty"]
    assert a["ordinary"] == dict(free=8167, percentage=357, specific_or_mixed=243, language_hold=4)
    assert a["comparisons"] == 3798 and a["zero_difference"] == 3720
    assert a["statuses"]["quota"] == 215 and a["issues"]["wto_quota"] == 169
    assert a["issues"]["quota"] == 71 and a["issues"]["other_pool"] == 7
    assert len(il.SELECTORS) == 127 and len({r[3] for r in il.SELECTORS.values()}) == 121


def test_every_line_agrees_with_the_public_tool_and_no_unbacked_pair():
    selectors = set()
    positives = archived = reviewed = blank = 0
    for k, (_, a, b, o, i, f, h) in il._book().items():
        t = read(k)
        public_row = public(k)
        assert public_row["state"] == t["status"]
        assert bool(public_row.get("general_comparison_supported")) == bool(t["pair"])
        assert bool(origin_math.terms(public_row)) == t["origin_trial"]
        assert t["on"] == "2026-12-29" and t["date_in_scope"]
        assert not t["declaration_selected"] and all(il.guidance(t))
        if a:
            selectors.add(t["psr"]["selector"])
        if b:
            national_row = t["national"]
            assert national_row["full_code"] == k + "/" + il.check_digit(k)
            if not national_row["raw_en"]:
                blank += 1
                assert national_row["raw"] == "פטור" and national_row["published_pct"] == 0
        elif t["check_digit"] is not None:
            archived += 1
            assert t["archive"]["check_digit"] == t["check_digit"]
            assert not t["archive"]["current_rate_evidence"] and not t["pair"]
        if resolved := t["scope_review"]:
            reviewed += 1
            assert resolved["reviewed"] == f and resolved["reason"][1]
            assert t["scope_confirmation"] and t["archive"]["list_reference"][0] == k
            assert len(h[0]) == 1 and h[0][0][1] == b[1]
            assert set(f) <= {"caption", "parent", "residual", "branch"}
            assert not t["controls"]
        elif f:
            assert t["controls"] == f and not t["pair"]
        if pair := t["pair"]:
            assert t["status"] == "comparison" and t["structured"] and t["cross_checked"]
            assert t["psr"] and not t["psr"]["trace_required"] and not t["psr"]["issue"]
            assert pair["on"] == pair["through"] == pair["edition"] == t["on"]
            assert pair["normal_source"] == t["national"]["source"]
            assert pair["preference_source"] == t["statutory"]["source"]
            assert 0 <= pair["preference"] <= min(pair["normal"], t["treaty"]["nominal_pct"])
            assert not t["statutory"]["annual_pool"]
            assert a[7] == "No" and a[10] not in ("X", "TRQ")
            # Apply the domestic discount to the explicit observed ordinary duty.
            pct = Decimal(0) if b[7] == "פטור" else Decimal(b[7].split()[1][:-1])
            factor = Decimal(0)
            if o and o[0] == "B":
                factor = Decimal(100 - o[2]) / 100
            elif o and o[0] == "D":
                factor = Decimal("0.2")
            assert Decimal(str(pair["normal"])) == pct
            assert Decimal(str(pair["preference"])) == pct * factor
            calc = public_row["comparison"]
            assert calc["illustrative"] and not calc["includes_other_charges"]
            assert Decimal(str(calc["difference_aed"])) == 1000 * pct * (1 - factor)
            positives += int(pair["normal"] > pair["preference"])
        else:
            assert not il.illustration(t, 100000)
            assert not public_row.get("comparison")
    assert selectors == set(il.SELECTORS)
    assert (positives, archived, reviewed, blank) == (78, 144, 54, 7194)


@pytest.mark.parametrize(
    "k",
    ["", "481920", "48192000000", "4819.20", "4819200000/7", "٤٨١٩٢٠٠٠٠٠", "9999999999", 123, {}, [], None],
)
def test_reader_only_accepts_an_exact_already_normalised_national_code(k):
    assert read(k) is None and il.check_digit(k) is None


def test_prefix_search_is_national_and_dated():
    assert il.matches("841510", il.LAST) == (["8415103000", "8415104000", "8415109000"], 3)
    assert il.matches("841510", il.LAST, 1) == (["8415103000"], 3)
    assert il.matches("841510", il.LAST, -1) == ([], 3)
    assert il.matches("", il.LAST, 0) == ([], 8771)
    assert il.matches("4%", il.LAST) == ([], 0)
    assert il.matches("841510", il.LAST + timedelta(days=1)) == ([], 0)


@pytest.mark.parametrize(
    "k,digit",
    [("4819200000", "7"), ("8481806000", "0"), ("2008199100", "0"), ("8415101000", "0"), ("0102291000", "2")],
)
def test_reported_digit_including_zero_and_historical(k, digit):
    assert il.check_digit(k) == digit
    ok = public(k + "/" + digit)
    assert ok["check_digit_confirmed"] and ok["state"] == read(k)["status"]
    wrong = public(k + "/" + str((int(digit) + 1) % 10))
    assert not wrong["check_digit_confirmed"] and wrong["state"] == "source_warning"
    assert not wrong.get("comparison") and origin_math.terms(wrong) is None


def test_no_generated_digit_or_automatic_replacement():
    assert il.check_digit("2106909591") is None
    assert not public("2106909591/8")["check_digit_confirmed"]
    assert public("4819.20.00.00/7")["check_digit_confirmed"]
    assert public("48192000007")["state"] == "classification"
    assert public("4819200000/77")["state"] == "classification"


@pytest.mark.parametrize(
    "day,rate,period",
    [
        ("2023-04-01", 9.6, "Y1"),
        ("2023-12-31", 9.6, "Y1"),
        ("2024-01-01", 7.2, "Y2"),
        ("2024-12-31", 7.2, "Y2"),
        ("2025-01-01", 4.8, "Y3"),
        ("2025-12-31", 4.8, "Y3"),
        ("2026-01-01", 2.4, "Y4"),
        ("2026-12-28", 2.4, "Y4"),
        ("2026-12-30", 2.4, "Y4"),
        ("2026-12-31", 2.4, "Y4"),
        ("2027-01-01", 0, "Y5"),
        ("2027-12-31", 0, "Y5"),
        ("2029-02-01", 0, "Y5"),
    ],
)
def test_signed_stage_has_no_ordinary_comparator_away_from_the_snapshot(day, rate, period):
    when = date.fromisoformat(day)
    v = read("4819200000", when)
    assert v["treaty"]["base_pct"] == 12 and v["treaty"]["base_on"] == "2022-01-01"
    assert il.stage(v) == ("rate_only", None, Decimal(str(rate)), period)
    assert not v["date_in_scope"] and not v["pair"] and v["general_pct"] is None
    assert v["statutory"]["candidate_pct"] is None and v["national"]["published_pct"] == 0
    assert not il.illustration(v, 100000)
    q = public("4819200000/7", when)
    assert q["preference_pct"] == rate and q["base_pct"] is None
    assert q["comparison"]["preference_aed"] == pytest.approx(1000 * rate)
    assert all(q["comparison"][field] is None for field in ("base_aed", "difference_aed", "relief_aed"))
    assert not q.get("general_comparison_supported")
    assert "Signed schedule" in il.guidance(v)[0]


@pytest.mark.parametrize(
    "k", ["4819200000", "8703101000", "8415101000", "2106909500", "0104209000", "0402212000"]
)
def test_header_date_and_domestic_publication_do_not_backdate_the_agreement(k):
    for day in (date(2022, 4, 1), date(2023, 3, 1), il.FIRST - timedelta(days=1)):
        v = read(k, day)
        assert il.stage(v) == ("before_entry", None, None, None)
        assert v["preference_pct"] is None and not v["origin_trial"]


@pytest.mark.parametrize(
    "k,normal,prefer,signed",
    [
        ("4819200000", 0, 0, 2.4),
        ("4819100000", 0, 0, 9),
        ("3501909000", 10, 2, 2),
        ("2008199100", 21, 18.9, 27),
        ("8701913100", 7, 1.4, 1.4),
        ("2309902000", 4, 3.2, 3.2),
    ],
)
def test_lower_ordinary_and_current_domestic_percentage_reduction(k, normal, prefer, signed):
    v = read(k)
    assert v["general_pct"] == normal and v["preference_pct"] == prefer
    assert v["treaty"]["nominal_pct"] == signed
    assert il.illustration(v, 100000)["difference_aed"] == pytest.approx(1000 * (normal - prefer))
    assert public(k)["comparison_basis"] == "dated"
    if not normal:
        assert "already zero" in il.guidance(v)[0] and "صفر" in il.guidance(v)[1]


def test_three_year_reduction_rounds_down_and_recovers_a_missing_index_category():
    k = "8481806000"
    assert read(k)["treaty"]["page"] == 333
    assert read(k)["statutory"]["list"] == "C" and not read(k)["individually_checked"]
    assert [read(k, date(y, 4, 1))["preference_pct"] for y in (2023, 2024, 2025)] == [7, 3.5, 0]
    # The confirmed line immediately below it has an intact exception at 8060.
    assert "8060" in read("8481807000")["treaty"]["description"]
    assert all(read(k)["cross_checked"] for k in il.MANUAL)


def test_interim_tenth_is_rounded_down_without_repricing_the_ordinary_rate():
    assert [read("2715000000", date(y, 4, 1))["preference_pct"] for y in (2023, 2024, 2025)] == [5.3, 2.6, 0]


@pytest.mark.parametrize(
    "k,issue",
    [
        ("0104209000", "exclusion"),
        ("8481804000", "truncated"),
        ("0804101000", "dates"),
        ("0804109000", "dates"),
        ("2106909591", "food_code"),
        ("2106909520", "food_code"),
        ("2106909500", "no_annex_link"),
        ("0402219000", "other_pool"),
        ("0403902000", "wto_quota"),
        ("1509201000", "wto_quota"),
        ("2005201000", "specific"),
        ("8415101000", "not_in_edition"),
        ("8415103000", "branch"),
        ("3924101100", "unlabelled_base"),
        ("2707500000", "unreadable_glyph"),
        ("8518290000", "wto_blank"),
        ("8701210000", "caption"),
        ("0901900000", "exception_scope"),
        ("3505200000", "exception_scope"),
        ("6101200000", "assembly"),
        ("0106329000", "column_disagreement"),
        ("0106391900", "column_disagreement"),
        ("0603120000", "column_disagreement"),
        ("0910110000", "column_disagreement"),
    ],
)
def test_real_holds_have_no_automatic_trial_or_relief(k, issue):
    for day in (il.LAST, date(2027, 1, 1)):
        t = read(k, day)
        assert t["issue"] == issue
        assert not t["pair"] and not t["origin_trial"] and t["preference_pct"] is None
        assert not il.illustration(t, 100000)
        v = public(k, day)
        assert not v.get("comparison") and origin_math.terms(v) is None


@pytest.mark.parametrize(
    "k,amount,discount",
    [
        ("0402212000", 750, 50),
        ("0402219000", 750, 50),
        ("0402910000", 750, 50),
        ("0403902000", 150, 50),
        ("0406902000", 50, None),
        ("2002909000", 40, None),
        ("0407210000", 5000000, None),
        ("1509301000", 500, None),
    ],
)
def test_group_pools_include_columns_crossing_discount_rows_and_pages(k, amount, discount):
    t = read(k)
    assert t["status"] == "quota" and not t["pair"]
    law = t["statutory"]
    assert law["listed_reduction"] == discount
    p = law["annual_pool"]
    assert p["amount"] == amount and p["allocation"] is None
    assert p["unit"] == ("eggs" if k == "0407210000" else "tonnes")
    assert p["page"] == p["source"]["page"]
    assert not law["candidate_pct"]


@pytest.mark.parametrize(
    "k,old,number,day",
    [
        ("2009111900", ["2009111990"], "2143", "2025-01-01"),
        ("2106909500", ["2106909599"], "2143", "2025-01-01"),
        ("0102290000", ["0102299000"], "2158", "2025-05-08"),
        ("0102390000", ["0102392000", "0102399000"], "2158", "2025-05-08"),
    ],
)
def test_a_domestic_replacement_does_not_merge_the_original_signed_subdivisions(k, old, number, day):
    v = read(k)
    change = v["statutory"]["amendment"]
    assert change["effective"] == day and change["gazette"] == number
    assert change["prior"] == old and change["replacement"] == k and not change["automatic_link"]
    assert not v["treaty"] and not v["pair"] and v["status"] == "source_warning"
    assert all(not read(ancestor)["pair"] for ancestor in old)
    if k == "2106909500":
        assert v["statutory"]["candidate_pct"] == 0.8 and v["preference_pct"] is None


def test_activation_date_and_deadline_are_not_evidence_of_a_new_duty_schedule():
    v = read("4819200000")
    assert v["national"]["duty_end"] == "2028-05-31"
    assert read(v["code"], date(2028, 5, 1))["general_pct"] is None
    assert v["proof"]["certificate_validity_months"] == 6
    assert v["proof"]["retention_years_minimum"] == 5
    assert v["proof"]["approved_exporter_required_for_declaration"]
    assert not v["proof"]["electronic_exchange_assumed"]
    assert v["national"]["purchase_tax"] == "פטור"
    assert not il.illustration(v, 200000)["includes_other_charges"]


@pytest.mark.parametrize(
    "k,selector,shift,qvc,combined,tolerance",
    [
        ("1101002000", "11", "CC", None, None, 15),
        ("1208100000", "1208", "CTH", 40, None, 15),
        ("1511100000", "1511", "CTSH", None, None, 15),
        ("1701120000", "1701", "CTSH", None, None, 15),
        ("2402101000", "2402", "CTH", 40, None, 15),
        ("3105200000", "3105", "CTH", 50, None, 20),
        ("3501909000", "35", "CTH", 40, None, 20),
        ("3505102900", "3505", "CTH", 50, None, 20),
        ("4819200000", "48", "CTH", 40, None, 15),
        ("6309000000", "6309", "CTH", 40, None, 15),
        ("7102100000", "7102", "CTSH", None, 6, 15),
        ("7106100000", "7106", "CTSH", None, 3, 15),
        ("7108120000", "710812", "CTSH", None, 1, 15),
        ("7110110000", "711011", "CTSH", None, 3, 15),
        ("7110190000", "711019", "CTSH", None, 3, 15),
        ("7113111000", "711311", "CTH", None, None, 15),
        ("8401100000", "84", "CTSH", 50, 35, 15),
        ("8504100000", "8504", "CTSH", 50, 40, 15),
        ("8709110000", "8709", "CTSH", 50, 40, 15),
    ],
)
def test_shift_and_content_are_distinct_columns(k, selector, shift, qvc, combined, tolerance):
    rule = read(k)["psr"]
    assert rule["selector"] == selector and rule["ctc"] == shift
    assert rule["exw"] == qvc and rule["combined"] == ({"EXW": combined} if combined else None)
    assert rule["tolerance"] == tolerance and rule["tolerance_basis"] == "EXW"
    assert rule["sources"][1]["page"] == rule["sources"][0]["page"] - 634
    assert all(rule["summary"]) and rule["structured"]
    menu = origin_math.terms(public(k))
    assert menu["shift"] == shift and menu["tolerance"] == tolerance
    assert menu["basis"] == {"EXW": qvc}
    assert menu.get("combined") == rule["combined"]


@pytest.mark.parametrize(
    "k,pct,alternative",
    [
        ("7102100000", 6, False),
        ("7106100000", 3, False),
        ("7108120000", 1, False),
        ("7110110000", 3, False),
        ("8401100000", 35, True),
        ("8504100000", 40, True),
        ("8709110000", 40, True),
    ],
)
def test_both_parts_of_the_joint_condition_and_optional_separate_route(k, pct, alternative):
    case = public(k)
    terms = dict(basis="EXW", price_aed=100000, vnm_aed=(100 - pct) * 1000, failed_shift_aed=15000)
    full = origin_math.evaluate(case, terms)
    assert full["combined"]["both_within"] and full["combined"]["required_pct"] == pct
    assert not full["eligibility_determined"] and not full["shipment_changed"]
    assert bool(full["content"]) == alternative
    if alternative:
        assert full["content"]["required_pct"] == 50 and not full["content"]["within"]
    for key in ("vnm_aed", "failed_shift_aed"):
        over = origin_math.evaluate(case, {**terms, key: terms[key] + 0.01})
        assert not over["combined"]["both_within"]
    with pytest.raises(ValueError):
        origin_math.evaluate(case, dict(terms, basis="FOB"))


def test_same_heading_twenty_cannot_be_stacked_and_qvc_remains_independent():
    v = public("3501909000")
    r = v["israel"]["psr"]
    assert r["same_heading_materials"] == "non_originating" and r["same_heading_exw_pct"] == 20
    args = dict(basis="EXW", price_aed=100000, vnm_aed=60000, failed_shift_aed=20000)
    edge = origin_math.evaluate(v, args)
    assert edge["tolerance"]["within"] and edge["content"]["within"]
    over = origin_math.evaluate(v, dict(args, failed_shift_aed=20000.01))
    assert not over["tolerance"]["within"] and over["content"]["within"]
    assert not origin_math.evaluate(v, dict(args, vnm_aed=60000.01))["content"]["within"]


def test_processing_and_weight_are_not_mistaken_for_a_shift_only_test():
    case = public("6309000000")
    args = dict(
        basis="EXW", price_aed=100000, vnm_aed=75000, failed_shift_aed=16000, good_g=1000, failed_g=150
    )
    out = origin_math.evaluate(case, args)
    assert out["weight"]["alternative_to_value"] and out["weight"]["within"]
    assert not out["tolerance"]["within"]
    assert not origin_math.evaluate(case, dict(args, failed_g=150.001))["weight"]["within"]
    assert origin_math.terms(public("6101200000")) is None
    textiles = public("6301100000")
    assert textiles["israel"]["psr"]["alternatives"][0]["process"] == "cut_sewn_or_assembled"
    assert origin_math.terms(textiles)["basis"] == {"EXW": 40}
    assert origin_math.terms(textiles)["shift"] is None


def test_immutable_result_boundaries():
    old = read("3501909000")
    altered = read("3501909000")
    altered["psr"]["sources"][0]["page"] = 1
    altered["psr"]["alternatives"][0]["ctc"] = "CC"
    altered["national"]["parents"].clear()
    altered["treaty"]["parents"].clear()
    altered["controls"].append("wrong")
    altered["statutory"]["locations"].clear()
    assert read("3501909000") == old


@pytest.mark.parametrize("slot,bad", [(0, "123"), (0, "3501909000"), (1, None)])
def test_reader_fails_closed_on_missing_or_substituted_rows(slot, bad):
    rows = list(il._book().values())
    rows[0] = deepcopy(rows[0])
    rows[0][slot] = bad
    with pytest.raises(RuntimeError):
        il._verified(rows)
