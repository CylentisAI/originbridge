"""Independent Malaysian import evidence and arithmetic checks.

Public 10-digit controls only. No account, deal, FX source or shipment.
"""
from collections import Counter
from datetime import date
from decimal import Decimal
import json
import re

import pytest

from cepa import malaysia as my, national_data as data


def read(key, day="2026-12-29"):
    return my.detail(key, date.fromisoformat(day))


def test_public_sources_dated_counts_and_independent_manual_controls():
    sources = my.references()
    assert len(sources) == 10 and all(s["url"].startswith("https://") for s in sources)
    assert len({s["sha256"] for s in sources}) == 10
    assert my.pins() == {k: v for k, v in data.MANIFEST["checks"].items() if k.startswith("my-")}
    counts = my.coverage()
    assert (counts["distinct_codes"], counts["annex_rows"], counts["ordinary_only"]) == (11442, 11432, 10)
    assert counts["psr_entries"] == 1840
    assert sum(counts["origin_by_line"].values()) == 11432
    assert counts["origin_by_line"]["general"] == 6031
    assert counts["manual"] == len(data.CHECKS["MY"]) == 52
    assert [(e["pairs"], e["positive"]) for e in counts["editions"]] == [
        (11101, 3857), (0, 0), (11099, 3857), (11099, 3857), (11099, 3856)]
    for item in counts["editions"]:
        assert sum(item["statuses"].values()) == 11442
    assert [e["lower_ordinary"] for e in counts["editions"]] == [0, 0, 0, 0, 1]
    for (code, loc), witness in data.CHECKS["MY"].items():
        term = read(code)
        assert term["individually_checked"] and term["cross_checked"]
        assert my.check(term)["rule_verified"] == witness["rule_verified"]
        assert term["commitment"]["source"]["page"] == loc
        assert [v.rstrip("%") for v in term["commitment"]["years"]] == witness["periods"]
        assert term["label"] == witness["label"]
    counts["editions"].clear()
    sources.clear()
    assert len(my.coverage()["editions"]) == 5 and my.references()


def test_exact_item_or_explicit_candidate_navigation_no_padding():
    assert my.detail("848180", my.LAST) is None
    assert my.detail("٨٤٨١٨٠٧١٠٠", my.LAST) is None
    assert my.detail(8481807100, my.LAST) is None
    assert my.detail("8481807111", my.LAST) is None
    short, size = my.matches("848180", my.LAST, 2)
    assert size == 36 and short == ["8481801100", "8481801200"]
    assert my.matches("848180", date(2026, 12, 30)) == ([], 0)
    assert my.matches("8481.80", my.LAST) == ([], 0)
    assert my.matches("0102909", my.FIRST) == (["0102909000"], 1)
    for code in ("0102909000", "7217909000", "9800000010", "9800000080"):
        term = read(code)
        assert term["issue"] == "no_annex_link" and term["pair"] is None and term["commitment"] is None
        assert term["statutory"]["general"]["source"]["page"] and not term["structured"]
        assert my.check(term) is None
    assert "Ball valves" in [r["label"].strip(":") for r in read("8481807100")["headings"]]
    assert all(h["key"] != "8487" for h in read("8501102100")["headings"])
    # A page break must keep the species list and the correct source page.
    split = read("0106121000")["commitment"]
    assert split["continuation"]["page"] == 107 and "porpoises" in split["label"]


@pytest.mark.parametrize(("day", "status", "published", "normal", "effective"), [
    ("2025-09-01", "before_entry", None, None, None),
    ("2025-09-30", "before_entry", None, None, None),
    ("2025-10-01", "comparison", "20.8", 25, 20.8),
    ("2025-10-31", "comparison", "20.8", 25, 20.8),
    ("2025-11-01", "source_warning", "20.8", None, None),
    ("2025-12-15", "source_warning", "20.8", None, None),
    ("2025-12-16", "comparison", "20.8", 25, 20.8),
    ("2025-12-31", "comparison", "20.8", 25, 20.8),
    ("2026-01-01", "comparison", "16.7", 25, 16.7),
    ("2026-12-29", "comparison", "16.7", 25, 16.7),
    ("2026-12-30", "period_review", "16.7", None, None),
    ("2027-01-01", "period_review", "12.5", None, None),
    ("2036-01-01", "period_review", "0", None, None),
])
def test_calendar_columns_do_not_backdate_or_extend_the_ordinary_order(day, status, published, normal, effective):
    term = read("8481807100", day)
    assert term["status"] == status and term["commitment"]["printed_term"] == published
    assert term["general_pct"] == normal and term["preference_pct"] == effective
    assert bool(term["pair"]) == (normal is not None)
    assert term["base_pct"] is None and my.stage(term)[1] is None
    if status == "source_warning":
        assert term["issue"] == "transition"
        assert any("Act 388" in s["title"] for s in term["sources"])
    if status != "comparison":
        assert my.illustration(term, 100000) is None and not term["date_in_scope"]
    assert all(my.guidance(term))


def test_different_import_column_and_subheading_are_never_reused():
    term = read("8481807100")
    assert my.stage(term) == ("comparison", None, Decimal("16.7"), "2026")
    pair = term["pair"]
    assert pair["normal_source"]["page"] == 1045 and pair["preference_source"]["page"] == 1081
    assert (pair["normal"], pair["preference"]) == (25, 16.7)
    assert my.illustration(term, None) is None
    assert "value_aed" not in json.dumps(term)
    example = my.illustration(term, "100003.25")
    assert (example["base_aed"], example["preference_aed"], example["difference_aed"]) == (25000.81, 16700.54, 8300.27)
    assert example["illustrative"] and not example["includes_other_charges"]
    assert my.illustration(read("8481807200"), 100000)["difference_aed"] == 0
    assert my.illustration(read("3304992000"), 100000)["base_aed"] == 0
    assert my.illustration(read("7610101000"), 100000)["preference_aed"] == 25000
    assert my.illustration(read("7610101000"), 100000)["difference_aed"] == 0
    with pytest.raises(ValueError):
        my.illustration(term, "0.001")
    pair["preference"] = 0
    with pytest.raises(ValueError, match="Reopen"):
        my.illustration(term, 100000)


def test_lower_applied_rate_must_not_create_a_negative_preference_or_implied_gain():
    before = read("7115901000", "2026-10-31")
    after = read("7115901000", "2026-11-01")
    assert before["statutory"]["general"]["source"]["page"] == 788
    assert before["pair"]["normal"] == 10 and before["pair"]["preference"] == 6.7
    assert my.illustration(before, 100000)["relief_aed"] == 3300
    assert after["statutory"]["amendment"]["source"]["page"] == 3
    assert "350/2026" in after["pair"]["normal_source"]["title"]
    assert after["commitment"]["printed_term"] == "6.7"
    assert after["pair"]["lower_applied_mfn"] and after["pair"]["normal"] == after["pair"]["preference"] == 0
    assert my.illustration(after, 100000)["difference_aed"] == 0
    assert all("2.4(3)" in x for x in my.guidance(after))


def test_earlier_edition_amendments_and_succession():
    for code, start in (("8414591000", "7%"), ("8536509500", "6%"), ("9010501000", "5%")):
        old = read(code, "2025-10-31")
        assert old["statutory"]["original"]["raw"] == start
        assert old["statutory"]["general"]["raw"] == "0%"
        assert "216/2022" in old["statutory"]["general"]["source"]["title"]
        assert not read(code)["statutory"]["amendment"]
    for retired in ("3824999910", "3824999990"):
        assert read(retired, "2025-10-31") is None
    replaced = read("3824999900", "2025-10-31")
    assert "136/2023" in replaced["statutory"]["general"]["source"]["title"]
    assert replaced["status"] == "excluded" and replaced["pair"] is None
    assert read("7207209900", "2025-10-31")["pair"]["normal"] == 15
    assert read("7207209900", "2025-12-16")["pair"]["normal"] == 5
    assert read("2903420000", "2025-10-31")["statutory"]["general"]["source"]["page"] == 281


def test_all_quota_rows_are_excluded_and_have_no_allocation_or_claim():
    quotas = my.REGISTRY["quotas"]
    assert len(quotas) == 27
    for code, values in quotas.items():
        for day, expected in (("2025-10-01", values[0]), ("2026-12-29", values[1])):
            term = read(code, day)
            quota = term["quota"]
            assert quota["source"]["page"] == expected
            assert quota["agency"] in {"Department of Veterinary Services", "Federal Agriculture Marketing Authority"}
            assert quota["available"] is quota["allocated"] is quota["quantity"] is None
            assert term["status"] == "excluded" and "quota_allocation" in term["controls"]
            assert term["commitment"]["printed_term"] == "N.O."
            assert "Appendix B" in my.guidance(term)[0]
            assert not term["claim_verified"] and my.illustration(term, 100000) is None
    pig = read("0103910000")["quota"]
    assert (pig["within_pct"], pig["outside_pct"], pig["unit"]) == (15, 20, "u")


@pytest.mark.parametrize(("key", "code", "printed"), [
    ("0401109000", "unclear_no", "NO"), ("0401402000", "unclear_no", "NO"),
    ("0803901000", "non_percentage", "3.3% and RM0.87"), ("0804300000", "non_percentage", "RM0.40"),
    ("4808902000", "non_percentage", "16.7% or RM0.10 w.i.t.h"),
    ("8414804200", "non_percentage", "30% or RM60.00 each w.i.t.h"),
    ("7204500000", "non_percentage", "0"),
])
def test_conditions_are_visible_but_never_approximated(key, code, printed):
    term = read(key)
    assert term["commitment"]["printed_term"] == printed and term["issue"] == code
    assert term["status"] == "conditions" and my.stage(term)[2] is None
    assert my.illustration(term, 100000) is None


def test_scope_and_unit_conflicts_are_edition_specific():
    item = read("8409991300")
    assert "15mm" in item["commitment"]["label"] and "155mm" in item["statutory"]["label"]
    assert item["commitment"]["scheduled_pct"] == 20 and item["statutory"]["general"]["pct"] == 30
    assert item["issue"] == "scope_conflict" and my.illustration(item, 100000) is None
    assert read("8703706500", "2025-10-01")["status"] == "comparison"
    assert read("8703706500")["issue"] == "scope_conflict"
    assert read("7408113000", "2025-10-01")["issue"] == "scope_conflict"
    assert read("7408113000")["status"] == "comparison"
    assert read("8807100000")["issue"] == "unit_conflict"
    assert read("8807100000", "2025-10-01")["issue"] is None
    assert read("8407347100")["issue"] == "unit_conflict"
    assert read("1515600000")["issue"] == "scope_conflict"


@pytest.mark.parametrize(("code", "shift", "threshold", "page"), [
    ("8481807100", "CTH", 35, 23),  # only via headnote 11
    ("3304992000", "CTSH", 35, 57),
    ("0201100000", "CC", None, 24),
    ("1210200000", "CTSH", None, 33),
    ("7209150000", "CTH", None, 74),
    ("0408110000", None, 35, 27),  # QVC or wholly obtained
    ("3303000000", None, 35, 57),  # exclusion on the CTH route
    ("1501100000", "CC", 35, 35),  # additional refining alternative
    ("4104111000", "CTH", None, 63),
    ("5007102000", "CTH", None, 64),
    ("8523211000", "CTH", 35, 89),
    ("2707100000", "CTH", 35, 38),
    ("2710121100", "CTH", 35, 39),
    ("0101210000", None, None, 24),
    ("0501000000", None, None, 28),
])
def test_only_complete_independent_routes_are_numeric(code, shift, threshold, page):
    term = read(code)
    rule = term["psr"]
    assert rule["structured"] and not rule["eligibility_determined"]
    assert rule["page"] == page and rule["ctc"] == shift and rule["exw"] == threshold
    assert not rule["qvc_and_ctc"]
    assert rule["tolerance"] == (20 if shift else None)
    assert rule["qvc_basis"] == ("EXW" if threshold else None)
    assert rule["tolerance_basis"] == ("EXW" if shift else None)
    assert rule["sources"][0]["page"] == page and len(rule["sources"]) >= 5
    assert {8, 9, 22, 23}.issubset({s["page"] for s in rule["sources"]})
    assert re.search("[\u0600-\u06ff]", rule["summary"][1]) and rule["rule_ar"] == rule["summary"][1]
    assert "EXW" in rule["valuation"]["basis"] and "retail" in rule["assumptions"][0].lower()
    if threshold:
        assert rule["valuation"]["formula"] == "100 × (EXW − VNM) / EXW"
    if shift:
        assert rule["tolerance_note"]["article"] == "7" and "20%" in rule["tolerance_note"]["summary"][0]
    if code == "3303000000":
        assert "3302.90" in rule["rule_ar"] and rule["partial"] and rule["ctc"] is None
    assert all(s["url"].endswith("#page=" + str(s["page"])) for s in term["sources"])


@pytest.mark.parametrize(("code", "issue"), [
    ("0308120000", "ambiguous_key"), ("0308220000", "ambiguous_key"),
    ("2901100000", "ambiguous_key"), ("2922191000", "ambiguous_key"),
    ("8112691000", "ambiguous_key"), ("8112699000", "ambiguous_key"), ("6907219100", "ceramic_scope"),
    ("4002801000", "rubber"), ("5704100000", "excluded_inputs"),
    ("7102100000", "precious_scope"), ("7106910000", "precious_scope"),
])
def test_special_and_damaged_rules_cannot_fall_through_to_article_4(code, issue):
    term = read(code)
    assert term["psr"]["issue"] == issue and issue in term["controls"]
    assert not term["structured"] and not term["psr"]["structured"]
    assert term["psr"]["ctc"] is term["psr"]["exw"] is term["psr"]["tolerance"] is None
    assert not term["pair"] and my.illustration(term, 100000) is None
    assert len(term["psr"]["published"]) >= 1
    assert all(my.guidance(term))
    if code == "0308220000":
        assert [p["reference"] for p in term["psr"]["published"]] == ["0308.12", "0308.12"]


def test_no_mixing_of_internal_data_or_mutable_cached_sources():
    term = read("3304999000")
    formalities = term["formalities"]
    assert len(formalities) == 6
    assert all(all(c["summary"]) and c["sources"] for c in formalities)
    assert "outward" in formalities[2]["summary"][0]
    term["psr"]["published"][0]["pages"].clear()
    term["statutory"]["general"]["source"]["sha256"] = "changed"
    term["commitment"]["years"][1] = "999"
    term["formalities"][0]["sources"].clear()
    fresh = read("3304999000")
    assert fresh["psr"]["published"][0]["pages"]
    assert fresh["statutory"]["general"]["source"]["sha256"] != "changed"
    assert fresh["commitment"]["years"][1] == "0" and fresh["formalities"][0]["sources"]


def test_all_second_schedule_cells_and_current_cross_read_profile():
    # Reconcile the independently retained physical cells with the original
    # MY release, including the twelve lines which intentionally lack series.
    data_rows = my._book()["items"]
    flags = Counter()
    for code, page, _, _, annual, flag in data._rows("MY"):
        row = data_rows[code]
        assert row[0] == page and len(row[5]) == 8
        flags[flag] += 1
        if not flag:
            assert [s.removesuffix("%") for s in row[5]] == annual
        else:
            assert flag == "terms" and not annual
            assert any("RM" in s or s == "NO" for s in row[5])
    assert flags == {"": 11420, "terms": 12}
    assert len(my._book()["psr"]) == 1840
    assert {len(r[5]) for r in data_rows.values()} == {0, 8}
    assert all(r[1] and r[2] for r in my._book()["psr"])
