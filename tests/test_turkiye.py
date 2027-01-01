"""Independent public controls for Turkish UAE import and origin readings."""
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json

import pytest

from cepa import national_data as data, turkiye as tr


def read(code, day="2026-12-29"):
    return tr.detail(code, date.fromisoformat(day))


def test_document_register_hashes_counts_and_manual_rows():
    assert tr.pins() == {k: v for k, v in data.MANIFEST["checks"].items() if k.startswith("tr-")}
    complete = tr.references()
    assert len(complete) == len({d["sha256"] for d in complete}) == 27
    *docs, measure = complete
    assert measure["retrieved"] == "2026-12-30" and measure["published"] == "2026-04-09"
    assert measure["sha256"] == "25248d23bf17eb6526df6eb6de0220637f5ea62294167d833f13d565562e75ec"
    assert measure["url"] == "https://www.resmigazete.gov.tr/eskiler/2026/04/20260409-15.htm"
    assert len(docs) == len({d["sha256"] for d in docs}) == 26
    assert all(d["url"].startswith("https://") and d["retrieved"] == "2026-12-29" for d in docs)
    coverage = tr.coverage()
    assert coverage["manual"] == len(data.CHECKS["TR"]) == 45
    assert (coverage["distinct_codes"], coverage["treaty_lines"], coverage["matched_treaty_codes"]) == (
        15749, 15940, 14696)
    assert (coverage["psr_entries"], coverage["origin_quota_entries"], coverage["tariff_pools"]) == (359, 160, 21)
    assert sum(coverage["origin_by_line"].values()) == 15749
    for (code, locator), witness in data.CHECKS["TR"].items():
        t = read(code)
        main = t["main"]
        assert f"{main['list']} · {main['sheet']} · {main['row']}" == locator
        assert [main["raw"]] == witness["periods"]
        assert t["label"] == witness["label"] and t["individually_checked"]
        assert bool(t["preference_pct"] is not None) == witness["staging_verified"]
        assert not t["claim_verified"]
    coverage["editions"].clear()
    docs[0].clear()
    assert tr.coverage()["editions"] and tr.references()[0]


def test_whole_register_legal_holds_and_independent_pennies():
    totals, flags = Counter(), Counter()
    positive = trials = 0
    for code, _, _, _, series, flag in data._rows("TR"):
        t = read(code)
        assert t and t["code"] == code and t["date_in_scope"] and not t["claim_verified"]
        assert t["psr"]["candidates"] and t["catalog"] and tr.label(code)
        assert all(tr.guidance(t)) and all(t["psr"]["summary"])
        assert t["base_pct"] is None
        totals[t["status"]] += 1
        flags.update(t["controls"])
        if t["origin_trial"]:
            trials += 1
            assert t["status"] in {"rate_only", "comparison"} and "split" not in t["controls"]
            assert t["psr"]["cap"] or t["psr"]["ctc"]
        else:
            assert t["psr"]["cap"] is t["psr"]["ctc"] is t["psr"]["tolerance"] is None
        if t["status"] != "comparison":
            assert t["pair"] is None and tr.illustration(t, "102354.55") is None
            continue
        assert t["cross_checked"] and t["structured"] and t["origin_trial"] and not flag
        assert t["controls"] == [] and t["main"]["list"] in {"I", "II"}
        assert not t["additional"] and not t["main"]["component"] and not t["main"]["precision"]
        assert not any(t[name] for name in ("scopes", "industrial", "safeguards", "tariff_quota", "origin_quota"))
        amount = Decimal("102354.55")
        normal, preferential = Decimal(t["main"]["normal_raw"]), Decimal(series[0])
        assert preferential <= normal
        values = [(amount * pct / 100).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
                  for pct in (normal, preferential)]
        result = tr.illustration(t, amount)
        assert result["base_aed"] == float(values[0])
        assert result["preference_aed"] == float(values[1])
        assert result["difference_aed"] == float(values[0] - values[1])
        assert result["illustrative"] and not result["includes_other_charges"]
        positive += preferential < normal
    summary = tr.coverage()["editions"][0]
    assert totals == summary["statuses"] == {
        "comparison": 3766, "rate_only": 3542, "conditions": 4328, "source_warning": 1046, "rule_review": 3067}
    assert flags == summary["controls"]
    assert positive == summary["positive"] == 2157
    assert trials == tr.coverage()["origin_trials"] == 7301
    assert (flags["additional"], flags["precision"], flags["safeguard"]) == (4618, 695, 44)


@pytest.mark.parametrize("day, status", [
    ("2023-08-31", "before_entry"), ("2023-09-01", "period_review"),
    ("2026-08-26", "period_review"), ("2026-08-27", "comparison"),
    ("2026-12-29", "comparison"), ("2026-12-30", "period_review"),
    ("2027-01-01", "period_review"),
])
def test_no_unverified_projection_or_backdating(day, status):
    t = read("848180400000", day)
    assert t["status"] == status
    if status == "comparison":
        assert tr.stage(t) == ("comparison", None, Decimal("0"), "2026")
        assert (t["main"]["cell"], t["main"]["normal_cell"]) == ("E1262", "I1262")
        assert t["pair"]["normal"] == 2.2
        assert tr.illustration(t, 100000)["difference_aed"] == 2200
    else:
        assert t["pair"] is t["preference_pct"] is tr.check(t) is None
        assert not t["origin_trial"] and not t["date_in_scope"]


def test_exact_and_candidate_navigation_never_forged_or_reused():
    for k in ("848180", "٨٤٨١٨٠٤٠٠٠٠٠", "848180810000", "000000000000", None, 848180400000):
        assert tr.detail(k, tr.LAST) is None
    assert tr.matches("330499", tr.LAST) == (["330499001000", "330499009000"], 2)
    assert tr.matches("848180", tr.LAST, 1) == (["848180110000"], 27)
    assert tr.matches("848180", date(2027, 1, 1)) == ([], 0)
    assert tr.matches("٠٤", tr.LAST) == ([], 0)
    t = read("848180400000")
    t["pair"]["normal"] = 99
    with pytest.raises(ValueError):
        tr.illustration(t, 100000)
    t = read("848180400000")
    t["code"] = "330499001000"
    with pytest.raises(ValueError):
        tr.illustration(t, 100000)
    assert tr.illustration(read("848180400000"), 100000)["base_aed"] == 2200


@pytest.mark.parametrize("code, column, rate, extra, row, page", [
    ("330499001000", "E54", 0, "15.9", 73, 156),
    ("330499009000", "E55", 0, "15.9", 74, 156),
    ("392330900000", "E274", 4.1, "15.9", 274, 160),
    ("761010000011", "E59", 6, "10", 3007, 192),
    ("848180190009", "E1258", 1.1, "10", 3889, 201),
])
def test_actual_main_and_additional_columns_not_combined(code, column, rate, extra, row, page):
    t = read(code)
    assert t["status"] == "rate_only" and t["origin_trial"]
    assert t["main"]["cell"] == column and t["preference_pct"] == rate and t["general_pct"] is None
    assert t["additional"]["ae"] == extra and t["additional"]["row"] == row
    assert t["additional"]["separate"] and t["additional"]["confirmed_for_case"] is False
    assert t["additional"]["source"]["sha256"] != t["main"]["source"]["sha256"]
    assert t["psr"]["page"] == page and t["psr"]["sources"][0]["url"].endswith(f"#page={page}")
    assert t["pair"] is None and tr.illustration(t, 100000) is None
    assert "İGV" in tr.guidance(t)[1]
    assert json.loads(json.dumps(t)) == t


def test_alternative_and_mandatory_values_and_trace():
    r = read("330499001000")["psr"]
    assert r["ctc"] == "CTH" and r["tolerance"] == r["same_heading_exw_pct"] == 20
    assert r["same_heading_materials"] == "non_originating"
    assert r["cap"] == {"pct": 50, "materials": "non_originating"} and not r["combined"]
    assert " or " in r["summary"][0] and "أو" in r["summary"][1]
    assert len(r["assumptions"]) == 2 and any("Arts. 4" in x["title"] for x in r["sources"])
    t = read("761010000011")
    assert t["psr"]["combined"] and t["psr"]["cap"]["pct"] == 50
    assert t["psr"]["tolerance"] == 10 and t["psr"]["ctc"] == "CTH"
    assert t["commitment"]["category"] == "E" and "excluded" in t["controls"]
    assert " and " in t["psr"]["summary"][0] and t["pair"] is None
    assert read("392330100011")["psr"]["kind"] == "ceiling"
    assert read("848180400000")["psr"]["ctc"] == "CTSH"
    # Heading 8425 excludes inputs of 8431 on the shift route. The independent
    # column 4 ceiling can be tested, never a simplified heading change.
    cap = read("842531000011")["psr"]
    assert cap["partial"] and cap["ctc"] is None and cap["cap"]["pct"] == 50
    assert "84.31" in cap["rule"]
    animals = read("010121000000")
    assert animals["trace_required"] and animals["status"] == "conditions" and not animals["origin_trial"]
    special = read("391733000000")
    assert len(special["psr"]["candidates"]) > 1 and not special["origin_trial"]
    assert not read("570310000000")["origin_trial"]


def test_chocolate_shared_origin_and_tariff_quotas_and_unit_hold():
    a, b = read("180690110000"), read("180690390000")
    for t in (a, b):
        assert t["status"] == "conditions" and t["issue"] == "origin_quota"
        assert t["tariff_quota"]["group"] == "BAET016" and t["tariff_quota"]["method"] == "BSGTY"
        assert t["tariff_quota"]["tonnes"] == t["origin_quota"]["tonnes"] == 500
        assert t["origin_quota"]["special_proof_required"] and t["origin_quota"]["alternative_only"]
        assert t["tariff_quota"]["shared"] and t["origin_quota"]["shared"]
        assert not t["tariff_quota"]["allocation_verified"] and not t["origin_quota"]["allocation_verified"]
        assert t["main"]["component"]["tables_required"]
        assert t["psr"]["page"] == 147 and "Chapter 17" in t["psr"]["summary"][0]
        assert t["main"]["raw"] == "8.3" and t["preference_pct"] is None and not t["origin_trial"]
        assert not tr.illustration(t, 500000)
    assert a["main"]["cell"] == "J59"
    assert a["main"]["component"]["cell"] == "V59" and a["main"]["component"]["ae"] == "T1"
    assert a["main"]["component"]["unit"] == "EUR/100 kg net"
    assert b["additional"]["ae"] == "20"
    assert a["tariff_quota"] == b["tariff_quota"]
    assert "T1" in tr.guidance(a)[0]
    a["tariff_quota"]["scopes"].clear()
    assert read("180690110000")["tariff_quota"]["scopes"] == ["1806"]


def test_exclusions_special_charges_and_ordinary_quotas():
    for code in ("071080510000", "170490991011"):
        t = read(code)
        assert t["tariff_quota"] is t["origin_quota"] is None
        assert t["issue"] == "quota_exclusion" and t["status"] == "conditions"
    oil = read("151710100000")
    assert oil["tariff_quota"]["tonnes"] == 40000 and oil["tariff_quota"]["method"] == "TTY"
    assert oil["tariff_quota"]["additional"] == "25,82 EUR/100kg/net"
    assert oil["origin_quota"]["special_proof_required"] and oil["pair"] is None
    other = read("390110900011")
    assert "50.000" in other["commitment"]["category"] and other["tariff_quota"] is None
    assert "tariff_quota" in other["controls"] and other["pair"] is None
    quota = read("590310909000")
    assert quota["industrial"][0]["additional_only"] and quota["industrial"][0]["source"]["page"] == 2
    assert "industrial" in quota["controls"] and not quota["pair"]
    x = read("848180590019")
    assert any(r["list"] == "V" for r in x["scopes"])
    assert x["issue"] == "split" and x["preference_pct"] == 0 and not x["origin_trial"]


def test_scanned_july_subdivisions_and_format_conflicts_preserved():
    assert len(tr.REGISTRY["july"]) == 104
    for key, (page, _) in tr.REGISTRY["july"].items():
        assert read(key)["catalog"]["source"]["url"].endswith("#page=" + str(page))
    current = read("853650800015")
    assert "excluding" in current["label"] and "motion" in current["label"]
    new = read("853650800010")
    assert new["catalog"]["page"] == 12 and new["status"] == "source_warning"
    assert new["commitment"] is None and new["pair"] is None
    assert read("848180810019")["catalog"]["page"] == 11
    assert not read("848180810019")["origin_trial"]
    t = read("840211000000")
    assert t["issue"] == "precision" and t["preference_pct"] is None
    assert t["main"]["precision"] == {"raw": "1.7181818181818178", "displayed": "1.7", "format": "0.0"}
    assert read("570310000000")["additional"]["precision"]["displayed"] == "12.7"
    assert sum("extra_format" in x for x in tr._book()["items"].values()) == 15


@pytest.mark.parametrize("code, day, expected, unit", [
    ("390761000000", "2026-12-29", "120", "USD/t"),
    ("390761000000", "2026-12-31", "115", "USD/t"),
    ("390761000000", "2027-12-31", "110", "USD/t"),
    ("390769000000", "2026-12-13", "0.048", "USD/kg"),
    ("390769000000", "2027-12-13", "0.046", "USD/kg"),
    ("390769000000", "2028-12-13", "0.044", "USD/kg"),
])
def test_independent_safeguard_stages_never_extend_duty_window(code, day, expected, unit):
    t = read(code, day)
    m = t["safeguards"][0]
    assert m["stage"]["unit"] == unit and m["stage"]["raw"] == expected
    assert m["stage"]["uae_listed_in_quota_annex"] is False
    assert not m["allocation_verified"] and m["stage"]["start"] <= day <= m["stage"]["through"]
    assert t["pair"] is None and t["preference_pct"] is None and not t["origin_trial"]
    assert t["status"] == ("conditions" if day <= "2026-12-29" else "period_review")
    assert read("390769000000", "2026-12-12")["safeguards"][0]["stage"] is None
    assert read("390769000000", "2029-12-13")["safeguards"][0]["stage"] is None


def test_national_origin_material_combinations_are_consistent_with_legal_reading():
    from cepa import national, origin_math

    def report(code):
        return national.reading("UAE-TR", code, tr.LAST, value=100000)

    def trial(r, vnm, failed):
        return origin_math.evaluate(r, {"basis": "EXW", "price_aed": 100, "vnm_aed": vnm,
                                        "failed_shift_aed": failed})

    c = report("330499001000")
    assert c["state"] == "rate_only" and c["comparison"]["difference_aed"] is None
    assert c["preference_pct"] == 0 and c["next"] == tr.guidance(c["turkiye"])
    n = trial(c, "50.01", "20.00")
    assert not n["ceiling"]["within"] and n["tolerance"]["within"]
    assert n["cap_test"] is None and n["same_heading"] is None and not n["eligibility_determined"]
    assert not trial(c, "50.01", "20.01")["tolerance"]["within"]
    with pytest.raises(ValueError):
        origin_math.evaluate(c, {"basis": "EXW", "price_aed": 100, "vnm_aed": 45, "same_heading_aed": 20})
    a = report("761010000011")
    assert trial(a, "50.00", "10.00")["cap_test"]["both_within"]
    assert trial(a, "49.99", "10.01")["cap_test"]["both_within"] is False
    assert trial(a, "50.01", "9.99")["cap_test"]["both_within"] is False
    assert a["comparison"]["difference_aed"] is None
    for k in ("180690110000", "840211000000", "390761000000", "170490991011"):
        held = report(k)
        assert held["state"] == "conditions" and held["comparison"] is None
        with pytest.raises(ValueError):
            trial(held, 45, 10)
    r = report("848180400000")
    assert r["comparison"]["difference_aed"] is None
    assert r["comparison"]["general"]["difference_aed"] == 2200
    assert r["general_comparison_supported"]
    assert report("848180")["candidate_count"] == 27
