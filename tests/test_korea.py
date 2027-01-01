"""Independent Korean publication, duty, legal-boundary and PSR checks."""
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_FLOOR
import gzip
from hashlib import sha256
import json
import re
from urllib.parse import urlsplit

import pytest

from cepa import korea as kr, national_data as data
from tools import build_korea as build

D = "2026-12-29"
DATES = ["2026-05-01", "2026-05-29", "2026-07-01", "2026-08-01", "2026-08-16"]
PAIRS = [9418, 9418, 9402, 9402, 9407]


def read(code, on=D):
    return kr.detail(code, date.fromisoformat(on))


def test_release_pins_sheets_licenses_and_official_hosts():
    assert set(kr.PINS) == {"kr-sources.json", "kr-checked.json.gz"}
    for name, digest in kr.PINS.items():
        blob = (data.DATA / name).read_bytes()
        if name.endswith(".gz"):
            blob = gzip.decompress(blob)
        assert sha256(blob).hexdigest() == digest == data.MANIFEST["checks"][name]
    refs = kr.references()
    assert len(refs) == len(build.INPUTS) == 26
    for src in refs:
        title, length, digest, url = build.INPUTS[src["file"]]
        assert (src["title"], src["sha256"], src["url"]) == (title, digest, url)
        assert src["pages"] == ([1, length] if length else None)
        address = urlsplit(url)
        assert address.scheme == "https" and address.hostname.endswith((".go.kr", ".wto.org"))
        assert not address.fragment and not address.password
        if src["file"] in {"KR-HSK.xlsx", "KR-ordinary.xlsx"}:
            assert src["credit"] == "Korea Customs Service"
            assert src["license"] == "https://www.kogl.or.kr/info/licenseType1.do"
    refs[0]["title"] = "other"
    assert refs != kr.references()


def test_index_extents_and_dated_buckets():
    summary = kr.coverage()
    assert summary["annex_rows"] == 11465
    assert summary["annex_codes"] == 11293
    assert summary["treaty_paths"] == 11392
    assert summary["treaty_only"] == 26 and summary["statutory_only"] == 59
    assert summary["distinct_codes"] == 11326
    assert summary["statutory_paths"] == 11407
    assert summary["splits"] == 71 and summary["quotas"] == 9
    assert summary["manual"] == len(data.CHECKS["KR"]) == 29
    assert summary["matched_ten_year_schedules"] == 11133
    assert summary["article_3_4_default"] and summary["psr_entries"] == 72
    assert [v["start"] for v in summary["editions"]] == DATES
    assert [v["pairs"] for v in summary["editions"]] == PAIRS
    assert summary["editions"][-1]["statuses"] == {
        "comparison": 9407,
        "conditions": 437,
        "excluded": 848,
        "quota": 501,
        "rule_review": 4,
        "source_warning": 59,
        "split": 70,
    }
    assert set(data._codes("KR")) == kr._book()["annex"].keys()
    summary["editions"][0]["statuses"].clear()
    assert summary != kr.coverage()


@pytest.mark.parametrize("index", range(5))
def test_all_active_codes_and_all_quoted_pairs_are_supported(index):
    day = date.fromisoformat(DATES[index])
    keys, n = kr.matches("", day, 20000)
    assert n == len(set(keys)) == len(keys) == 11326
    counts = Counter()
    for code in keys:
        terms = kr.detail(code, day)
        counts[terms["status"]] += 1
        assert terms["classification"]["en"] and terms["classification"]["ko"]
        assert terms["on"] == day.isoformat()
        assert not terms["declaration_selected"] and not terms["psr"]["shipment_verified"]
        assert terms["psr"]["summary"] == [terms["psr"]["rule"], terms["psr"]["rule_ar"]]
        assert len(kr.guidance(terms)) == 2
        if terms["status"] != "comparison":
            assert terms["pair"] is None and kr.illustration(terms, 10000) is None
            continue
        p = terms["pair"]
        assert terms["cross_checked"] and terms["structured"] and terms["date_in_scope"]
        assert not terms["quota"] and not terms["controls"] and not terms["variants"]
        assert p["edition"] <= day.isoformat() <= p["through"] <= "2026-12-31"
        raw = terms["statutory"]["ordinary"]
        common = [v for v in raw if v["tag"] in {"A", "C"}]
        assert common and any(v["tag"] == "A" for v in common)
        assert {v["tag"] for v in raw} <= {"A", "C", "D", "G1", "G2", "F"}
        assert all(v["use"] is None and v["unit_amount"] is None and v["base_price"] is None for v in raw)
        assert min(w["pct"] for w in raw) == min(w["pct"] for w in common) == p["normal"]
        assert p["normal"] == terms["general_pct"] >= terms["preference_pct"] == p["preference"]
        assert terms["treaty"]["scheduled_pct"] == p["preference"] == terms["statutory"]["ae"][0]["pct"]
        assert p["normal_source"] == terms["statutory"]["general"]["source"]
        assert p["preference_source"] == terms["statutory"]["ae"][0]["source"]
        assert p["normal_source"]["sheet"] == "2.12" and p["preference_source"]["sheet"] == "협정관세율"
        assert p["normal_source"]["column"] == p["preference_source"]["column"] == "C"
        assert p["normal_source"] in terms["sources"] and p["preference_source"] in terms["sources"]
    assert counts["comparison"] == PAIRS[index]
    assert counts == kr.coverage()["editions"][index]["statuses"]


def test_original_controls_are_preserved_and_both_universes_stay_distinct():
    seen = Counter()
    for (code, page), control in data.CHECKS["KR"].items():
        terms = read(code)
        seen[terms["status"]] += 1
        item = terms["treaty"]
        assert terms["individually_checked"]
        assert item["base_raw"] == control["base"] and item["category"] == control["category"]
        assert item["english"]["source"]["page"] == page
        assert terms["label"] == control["label"] == kr.label(code)
    assert seen == {"comparison": 26, "excluded": 3}


def test_annual_rational_arithmetic_against_every_single_direct_statutory_code():
    doc = kr._book()
    count = 0
    for code, items in doc["annex"].items():
        legal = doc["legal"].get(code)
        if not legal or len(items) != 1 or len(legal) != 1:
            continue
        base, tag = items[0][-2:]
        if not re.fullmatch(r"\d+(?:\.\d+)?", base):
            continue
        count += 1
        for n, value in enumerate(legal[0][2], 1):
            b = Decimal(base)
            if tag == "X":
                expected = b
            elif tag == "A":
                expected = 0
            else:
                assert tag in {"B", "C", "TR (50% Reduction, 5 years)"}
                points = 2 if tag == "B" else 1
                floor = 5 if tag.startswith("TR") else 0
                expected = (b * max(floor, 10 - points * n)).to_integral_value(rounding=ROUND_FLOOR) / 10
            assert Decimal(value) == expected, (code, n, value)
    assert count == 11133
    assert build.reconcile(doc["annex"], doc["legal"]) == count


@pytest.mark.parametrize(
    "code,base,normal,pref,normal_row,law_row,tag",
    [
        ("3304991000", 6.5, 6.5, 5.2, 14462, 5839, "C"),
        ("1806903010", 5.4, 5.4, 4.3, 1715, 2620, "A"),
        ("3923300000", 6.5, 6.5, 0, 15100, 6800, "C"),
        ("7610100000", 8, 8, 0, 7808, 11663, "A"),
        ("4819200000", 0, 0, 0, 15835, 8120, "C"),
        ("8481801010", 8, 8, 0, 9208, 13736, "A"),
        ("1214101000", 1, 1, 0.8, 1382, 2090, "A"),
    ],
)
def test_priority_locators_and_arithmetic(code, base, normal, pref, normal_row, law_row, tag):
    t = read(code)
    pair = t["pair"]
    assert t["base_pct"] == base
    assert (pair["normal"], pair["preference"], pair["normal_tag"]) == (normal, pref, tag)
    assert pair["normal_source"]["row"] == normal_row and pair["preference_source"]["row"] == law_row
    assert pair["equal"] == (normal == pref)
    assert kr.stage(t) == ("comparison", Decimal(str(base)), Decimal(str(pref)), "Year 1")
    assert kr.check(t)["edition"] == data.version("KR")
    money = kr.illustration(t, 100000)
    assert money["relief_aed"] == round((normal - pref) * 1000, 2)
    assert money["base_aed"] == normal * 1000 and money["preference_aed"] == pref * 1000
    assert money["value_aed"] == 100000 and "value_aed" not in json.dumps(t)
    assert json.loads(json.dumps(t, allow_nan=False)) == t


@pytest.mark.parametrize("v", [0, -1, "NaN", "-Infinity", "1.234", 10000000000001])
def test_invalid_customs_values(v):
    with pytest.raises(ValueError):
        kr.illustration(read("3304991000"), v)


def test_zero_gain_and_lower_ordinary_override_are_never_marketed_as_relief():
    flat = read("4819200000")
    assert "equal" in kr.guidance(flat)[0]
    assert kr.illustration(flat, 25000)["relief_aed"] == 0
    tr = read("2710124000")
    assert tr["issue"] == "lower_ordinary" and tr["category"] == "TR"
    assert tr["general_pct"] == 0 and tr["preference_pct"] is None
    assert tr["treaty"]["scheduled_pct"] == 0.4
    assert tr["statutory"]["ae"][0]["years"] == ["0.4", "0.4", "0.3", "0.3"] + ["0.2"] * 6
    assert kr.illustration(tr, 25000) is None and "priority" in kr.guidance(tr)[0]


def test_tr_final_half_rate_is_not_an_interim_rounding_assumption():
    assert read("2710124000", "2029-12-31")["preference_pct"] == 0.3
    for day in ("2030-01-01", "2035-01-01", "2040-07-31"):
        t = read("2710124000", day)
        assert t["status"] == "stage_review" and t["issue"] == "tr_endpoint"
        assert t["treaty"]["scheduled_pct"] == 0.25
        assert t["statutory"]["ae"][0]["pct"] == 0.2
        assert t["preference_pct"] is None and not t["pair"]
        assert not t["cross_checked"] and "0.25%" in kr.guidance(t)[0]


def test_treaty_only_statute_only_and_non_tariff_household_goods():
    on = date.fromisoformat(D)
    old = read("8481802000")
    current = read("8481802010")
    assert old["treaty"]["english"]["source"]["page"] == 192 and old["statutory"] is None
    assert old["issue"] == "no_statutory_link"
    assert (
        current["classification"]["en"] == "Water tap" and current["classification"]["start"] == "2025-01-01"
    )
    assert current["issue"] == "no_treaty_link" and current["treaty"] is None
    assert current["statutory"]["ae"][0]["pct"] == 0 and current["preference_pct"] is None
    assert kr.matches("84818020", on) == (["8481802010", "8481802090"], 2)
    assert kr.matches("84818020", on, 1) == (["8481802010"], 2)
    for t in (current, old):
        assert t["status"] == "source_warning" and not t["cross_checked"] and not t["pair"]
        assert kr.check(t) is None and kr.illustration(t, 1000) is None
    assert read("2424000000") is None


@pytest.mark.parametrize(
    "code",
    [
        None,
        3304991000,
        False,
        "330499",
        "33049910000",
        "33 0499 1000",
        "３３０４９９１０００",
        "٣٣٠٤٩٩١٠٠٠",
        "3304991000\n",
        "0000000000",
        "A101211000",
    ],
)
def test_only_exact_canonical_codes_resolve(code):
    assert read(code) is None


def test_two_publications_of_a_split_do_not_form_an_automatic_crosswalk():
    t = read("0101300000")
    assert t["status"] == "split" and t["treaty"] is None
    assert [v["category"] for v in t["commitments"]] == [None, "B", "C"]
    assert [v["base_year"] for v in t["commitments"]] == [None, 2021, 2021]
    assert [w["source"]["row"] for w in t["statutory"]["ae"]] == [15, 16]
    assert t["ae_text"] == ["6.4", "7.2"]
    for code in ["0101300000", "0403209000", "0301999099", "2309902099"]:
        line = read(code)
        assert line["variants"] and line["status"] == "split"
        assert all((v["treaty"] is None) != (v["ae"] is None) for v in line["variants"])
        assert not line["pair"] and not line["cross_checked"] and not line["preference_pct"]
        assert kr.illustration(line, 10000) is None
    assert len(read("0301999099")["commitments"]) == 6
    assert len(read("0301999099")["statutory"]["ae"]) == 3
    yogurt = read("0403209000")
    assert [r["category"] for r in yogurt["commitments"]] == [None, "C", "X"]
    assert yogurt["ae_text"] == ["36", "36"]
    assert read("0403209000", "2027-01-01")["ae_text"] == ["32", "36"]
    assert read("2309902099")["ae_text"] == ["0", "45.5"]


@pytest.mark.parametrize(
    "code,status,issue",
    [
        ("0303592000", "conditions", "special_measure"),
        ("0709517000", "conditions", "ordinary_condition"),
        ("0301999092", "conditions", "changed_scope"),
        ("0706101000", "conditions", "compound"),
        ("7108200000", "rule_review", "precious_scope"),
        ("1806902290", "excluded", "frozen_base"),
        ("0409000000", "excluded", "frozen_base"),
        ("8518309000", "conditions", "lower_ordinary"),
    ],
)
def test_non_simple_rates_have_no_pair(code, status, issue):
    t = read(code)
    assert (t["status"], t["issue"]) == (status, issue)
    assert t["pair"] is None and kr.illustration(t, 10000) is None


def test_article_71_revisions_and_temporary_dates():
    june = read("1901901000", "2026-06-30")
    july = read("1901901000", "2026-07-01")
    assert june["pair"]["through"] == "2026-06-30"
    assert july["status"] == "quota" and not july["pair"]
    assert [(v["annex"], v["source"]["page"]) for v in july["quota"]] == [(5, 4)]
    assert not any(v["tag"].startswith("P") for v in july["statutory"]["ordinary"])
    assert read("0803900000", "2026-06-30")["quota"][0]["annex"] == 7
    for day in ("2026-07-01", "2026-08-15"):
        q = read("0803900000", day)
        assert not q["pair"] and q["quota"][0]["annex"] == 11
    assert read("0803900000", "2026-08-16")["pair"]["edition"] == "2026-08-16"
    assert read("0203299000", "2026-05-28")["quota"] == []
    assert read("0203299000", "2026-05-29")["quota"][0]["annex"] == 10
    assert read("0203299000")["status"] == "excluded"
    # Every one of the 210 original workbook codes is covered at HS6.
    doc = kr._book()
    p = {c for c, rows in doc["kcs"].items() if any(r[1].startswith("P") for r in rows)}
    all_hs = {hs for q in kr.REGISTRY["quotas"] for hs in q["codes"]}
    assert len(p) == 210 and {c[:6] for c in p} <= all_hs
    assert len(all_hs - {c[:6] for c in p}) == 12


@pytest.mark.parametrize(
    "day,year,rate,column",
    [
        ("2026-05-01", "Year 1", 5.2, "C"),
        ("2026-12-31", "Year 1", 5.2, "C"),
        ("2027-01-01", "Year 2", 3.9, "D"),
        ("2029-12-31", "Year 4", 1.3, "F"),
        ("2030-01-01", "Year 5", 0, "G"),
        ("2034-12-31", "Year 9", 0, "K"),
        ("2035-01-01", "Year 10+", 0, "L"),
        ("2040-01-01", "Year 10+", 0, "L"),
    ],
)
def test_calendar_boundary_and_unavailable_later_ordinary_rates(day, year, rate, column):
    t = read("3304991000", day)
    assert (t["period"], t["preference_pct"]) == (year, rate)
    assert t["statutory"]["ae"][0]["source"]["column"] == column
    if day > "2026-12-31":
        assert t["status"] == "rate_only" and not t["date_in_scope"] and not t["pair"]
        assert t["general_pct"] is None and not t["statutory"]["ordinary"]
        assert kr.illustration(t, 10000) is None
        assert "2026" in kr.guidance(t)[0]
    else:
        assert t["status"] == "comparison"


def test_cepa_entry_and_ten_cut_final_year():
    before = read("0204100000", "2026-04-30")
    assert before["status"] == "before_entry"
    assert before["statutory"] is None and before["preference_pct"] is None
    assert before["treaty"]["scheduled_pct"] is None and not before["pair"]
    assert kr.matches("02", date(2026, 4, 30)) == ([], 0)
    assert read("0204100000", "2026-05-01")["preference_pct"] == 20.2
    assert read("0204100000", "2034-12-31")["preference_pct"] == 2.2
    assert read("0204100000", "2035-01-01")["preference_pct"] == 0
    assert read("0204100000", "2035-01-01")["statutory"]["through"] is None


@pytest.mark.parametrize(
    "code,key,shift,exw,fob",
    [
        ("0901210000", "0901", "CTSH", None, None),
        ("0902300000", "09", None, None, None),
        ("1509200000", "15", "CTH", None, None),
        ("1510100000", "1510", "CTSH", None, None),
        ("1602100000", "Art. 3.4(1)", "CTH", 35, 40),
        ("1701121000", "1701", "CC", 35, 40),
        ("1701990000", "170199", "CTSH", None, None),
        ("2501001010", "2501", None, None, None),
        ("2512000000", "25", "CTSH", 35, 40),
        ("2710192030", "2710", "CTH", 35, 40),
        ("2801100000", "28", "CTSH", 35, 40),
        ("2901101000", "Art. 3.4(1)", "CTH", 35, 40),
        ("3201100000", "32", "CTSH", 25, 30),
        ("3304991000", "33", "CTSH", 35, 40),
        ("3801200000", "38", "CTSH", 35, 40),
        ("3825100000", "3825", None, None, None),
        ("7101100000", "710110", None, None, None),
        ("7108121000", "7108", "CTSH", None, None),
        ("7110190000", "7110", "CTSH", 35, 40),
        ("2106901010", "210690", None, 35, 40),
        ("2202991000", "220299", None, 35, 40),
        ("1901101010", "190110", None, None, None),
    ],
)
def test_specific_and_default_origin_routes(code, key, shift, exw, fob):
    rule = read(code)["psr"]
    assert (rule["key"], rule["ctc"], rule["exw"], rule["fob"]) == (key, shift, exw, fob)
    assert rule["structured"] and not rule["shipment_verified"]
    assert rule["sources"][0]["page"] == rule["page"]
    if exw is not None:
        assert exw == fob - 5
        assert {550, 551, 552} <= {w["page"] for w in rule["sources"] if "full_agreement_Eng" in w["url"]}


@pytest.mark.parametrize("code", ["8401100000", "8501101000", "8701100000", "9001100000", "9401100000"])
def test_parts_need_an_extra_fact_before_selecting_a_shift(code):
    rule = read(code)["psr"]
    assert rule["kind"] == "parts"
    assert rule["ctc"] is None and rule["tolerance"] is None
    assert rule["shift_options"] == {"same_heading": "CTSH", "otherwise": "CTH"}
    assert rule["exw"] == 35 and rule["fob"] == 40
    if code.startswith("94"):
        assert 578 in {row["page"] for row in rule["sources"]}


def test_exceptions_are_not_reduced_to_generic_shifts_or_value_only_tests():
    for code in ["1101001000", "1103110000", "1104120000"]:
        r = read(code)["psr"]
        assert r["shift"] == "CC" and not r["ctc"] and not r["tolerance"]
        assert r["conditions"]["exclude_from_shift"] == ["1006"]
    assert read("1302110000")["psr"]["conditions"]["exclude_from_shift"] == ["121120"]
    r = read("1901109090")["psr"]
    assert r["conditions"] == {"exclude_from_shift": ["04"], "exclude_from_qvc": ["04"]}
    assert r["thresholds"] == {"FOB": 40, "EXW": 35} and not r["exw"] and not r["ctc"]
    assert read("2008995010")["psr"]["conditions"]["exclude_from_shift"] == ["121221", "121229"]
    assert read("2008991000")["psr"]["ctc"] == "CC"
    assert read("2106901010")["psr"]["conditions"]["limited_to"] == "ginseng"
    assert read("2710192030")["psr"]["conditions"]["process_alternatives"] == [
        "chemical_reaction",
        "atmospheric_distillation",
        "vacuum_distillation",
    ]
    assert not read("7110110000")["psr"]["structured"]
    assert read("7108121000")["psr"]["conditions"]["form"] == "unwrought"


@pytest.mark.parametrize(
    "code,tolerance,weight",
    [
        ("5004000000", 10, 10),
        ("6101200000", 10, 10),
        ("6301100000", 10, 10),
        ("6401100000", 15, None),
        ("3304991000", 15, None),
    ],
)
def test_textile_and_general_tolerances_are_on_ex_works(code, tolerance, weight):
    rule = read(code)["psr"]
    assert rule["tolerance"] == tolerance and rule["tolerance_basis"] == "EXW"
    assert rule["weight_tolerance"] == weight


def test_scope_changes_and_disagreements_fail_closed_without_mutating_shared_data():
    t = read("3304991000")
    t["statutory"]["rows"][0]["years"][0] = "0"
    t["psr"]["sources"].clear()
    assert t != read("3304991000")
    original = kr._book()
    patched = {**original, "legal": {**original["legal"], "3304991000": [[5839, "test", ["0"] * 10]]}}
    assert kr._verdict("3304991000", date.fromisoformat(D), patched)[:2] == (
        "stage_review",
        ["rate_disagreement"],
    )
    with pytest.raises(ValueError, match="3304991000"):
        build.reconcile(original["annex"], patched["legal"])
    assert read("3304991000")["preference_pct"] == 5.2


def test_excel_noise_is_narrow_and_non_numeric_terms_are_not_discarded():
    assert build.canonical("0.6000000000000001") == "0.6"
    assert build.canonical("32.799999999999997") == "32.8"
    assert build.canonical("32.5% or 810 won/kg") == "32.5% or 810 won/kg"
    with pytest.raises(ValueError):
        build.canonical("0.645")
    assert (
        build.schedule_rates("0.5", "TR (50% Reduction, 5 years)")
        == ["0.4", "0.4", "0.3", "0.3"] + ["0.2"] * 6
    )
