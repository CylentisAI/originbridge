"""Independent duty, timing, import-control and PSR boundaries for UAE goods entering DR Congo."""
from collections import Counter
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from urllib.parse import urlsplit

import pytest

from cepa import dr_congo as dr, national_data as data
from tools import build_dr_congo as build

ON = "2026-12-29"


def read(code, on=ON):
    return dr.detail(code, date.fromisoformat(on))


def test_pins_sha_locations_and_sources():
    assert {k: v for k, v in data.MANIFEST["checks"].items() if k.startswith("cd-")} == dr.PINS
    for file, digest in dr.PINS.items():
        blob = (data.DATA / file).read_bytes()
        if file.endswith(".gz"):
            blob = gzip.decompress(blob)
        assert sha256(blob).hexdigest() == digest
        assert json.loads(blob)["annex_sha256"] == build.BASE_SHA
    refs = {i["file"]: i for i in dr.references()}
    assert set(refs) == set(build.INPUTS)
    for k, (title, pages, digest, url) in build.INPUTS.items():
        ref = refs[k]
        assert (ref["title"], ref["sha256"], ref["url"]) == (title, digest, url)
        assert ref["pages"] == ([1, pages] if pages else None)
        assert urlsplit(url).scheme == "https"
        assert urlsplit(url).hostname.endswith((".gouv.cd", ".trade.gov.ae", ".wto.org"))
    assert refs["CD.pdf"]["sha256"] == data.SOURCES["CD"]["sources"][0]["sha256"]


def test_all_rows_all_cells_all_visible_holds():
    raw = data._rows("CD")
    doc = dr._book()
    assert len(raw) == len(doc["annex"]) == 6450
    cats = Counter()
    flags = Counter()
    pairs = 0
    targets = 0
    for code, page, base, cat, annual, flag in raw:
        n, label, clipped, group, interval, b1, b2, rates = doc["annex"][code]
        assert not flag and label and isinstance(clipped, bool)
        assert [n, b2, group + ("" if group == "C" else interval), rates] == [page, base, cat, annual]
        assert len(annual) == 10
        if code in {"71181000", "71189000"}:
            assert b1 == "-" and b2 == "0.00"
        else:
            assert Decimal(b1) == Decimal(base)
        horizon = {"B10": 10, "A5": 5}.get(cat, 0)
        for year, rate in enumerate(annual, 1):
            if cat == "C":
                expected = Decimal(base)
            elif year >= horizon:
                expected = 0
            else:
                expected = Decimal(base) * (horizon - year) / horizon
            assert Decimal(rate) == expected
        term = read(code)
        assert term["cross_checked"] and term["treaty"]["source"]["page"] == page
        assert term["individually_checked"] == ((code, page) in data.CHECKS["CD"])
        assert term["proof"]["language"] == "English"
        assert term["psr"] and term["psr"]["sources"] and all(term["psr"]["summary"])
        assert all(dr.guidance(term))
        cats[cat] += 1
        flags[term["status"]] += 1
        targets += int(term["origin_trial"])
        if pair := term["pair"]:
            pairs += 1
            assert pair["normal"] >= pair["preference"] == float(annual[0])
            assert pair["through"] == "2026-12-31"
            assert pair["normal_source"]["page"] in {35, 36, 37}
            assert not term["controls"] and not term["trace_required"]
        else:
            assert dr.illustration(term, 100_000) is None and term["general_pct"] is None
    assert cats == {"A0": 3790, "A5": 1970, "B10": 587, "C": 103}
    assert flags == {
        "conditions": 1053,
        "comparison": 47,
        "rate_only": 5219,
        "rule_review": 28,
        "excluded": 103,
    }
    counts = dr.coverage()
    assert counts["printed_clips"] == 3857
    assert counts["manual"] == 36 and counts["distinct_codes"] == 6466
    assert counts["editions"][0]["statuses"] == flags
    assert counts["editions"][0]["pairs"] == pairs == 47
    assert counts["trial_codes"] == targets == 5266
    assert counts["trace_required"] == 632
    assert counts["ordinary_overlap"] == 100
    assert counts["statutory_only"] == 16 and counts["statutory_selectors"] == 67


@pytest.mark.parametrize(
    "code,base,normal,rate,delta,selector,page,pref_page",
    [
        ("48191000", 5, 5, 4.5, 500, "48191000", 35, 70),
        ("33061000", 10, 10, 9, 1000, "33061000", 36, 54),
        ("73064000", 10, 20, 9, 11000, "7306", 37, 96),
        ("72082600", 10, 5, 0, 5000, "72082600", 35, 93),
        ("19021100", 10, 10, 8, 2000, "19021100", 35, 32),
        ("76071900", 5, 5, 0, 5000, "76071900", 35, 100),
        ("73261100", 10, 20, 9, 11000, "73261100", 37, 98),
    ],
)
def test_carried_forward_import_annex_and_actual_ordinary_comparison(
    code, base, normal, rate, delta, selector, page, pref_page
):
    term = read(code)
    pair = term["pair"]
    assert pair["normal_start"] == "2026-08-07" and pair["edition"] == "2026-10-30"
    assert pair["normal_tag"] == selector
    assert pair["normal"] == normal and pair["preference"] == rate and term["base_pct"] == base
    assert pair["normal_source"]["url"].endswith(f"/lf_2025_recettes.pdf#page={page}")
    assert pair["preference_source"]["url"].endswith(f"/uae-drc_cepa_eng#page={pref_page}")
    assert {s["page"] for s in term["sources"] if "lfr_2026_recettes" in s["url"]} == {6, 7, 17}
    assert all(s["page"] not in {69, 70, 71} for s in term["sources"] if "lf_2026_recettes" in s["url"])
    assert term["statutory"]["ae"] == []
    cash = dr.illustration(term, 100_000)
    assert cash["base_aed"] == normal * 1000
    assert cash["preference_aed"] == rate * 1000
    assert cash["relief_aed"] == delta and cash["illustrative"] and not cash["includes_other_charges"]


@pytest.mark.parametrize("code", ["12081000", "18050000", "72091700", "73170010"])
def test_actual_ordinary_lower_than_scheduled(code):
    t = read(code)
    assert t["issue"] == "lower_ordinary"
    assert t["statutory"]["general"]["pct"] < t["treaty"]["scheduled_pct"]
    assert t["pair"] is None
    assert dr.stage(t) == ("conditions", None, None, None)
    assert not t["origin_trial"]
    assert "2.18(5)" in dr.guidance(t)[0]


@pytest.mark.parametrize(
    "day,state,rate",
    [
        ("2026-10-29", "before_entry", None),
        ("2026-10-30", "comparison", 4.5),
        ("2026-12-31", "comparison", 4.5),
        ("2027-01-01", "period_review", None),
        ("2027-10-29", "period_review", None),
        ("2027-10-30", "period_review", None),
        ("2036-10-30", "period_review", None),
    ],
)
def test_no_assumed_anniversary_or_january_change(day, state, rate):
    t = read("48191000", day)
    assert t["status"] == state and t["preference_pct"] == rate
    assert dr.check(t)["staging_verified"] == (rate is not None)
    assert t["treaty"]["annual_pct"] == [4.5, 4, 3.5, 3, 2.5, 2, 1.5, 1, 0.5, 0]
    assert t["treaty"]["duration_cell"] == "10"
    assert t["treaty"]["year_10_continues"]
    if rate is None:
        assert not t["pair"] and not t["origin_trial"]


def test_immediate_concession_and_special_cases_after_fiscal_window():
    t = read("72082600", "2027-01-01")
    assert dr.stage(t) == ("rate_only", None, Decimal(0), "Immediate")
    assert not t["statutory"]["active_window"]
    assert t["general_pct"] is None and not t["pair"] and t["origin_trial"]
    assert read("07101000", "2028-01-01")["status"] == "excluded"
    assert read("48031000", "2027-01-01")["status"] == "period_review"
    assert read("48031000")["status"] == "normal_only"


def test_source_selectors_and_carve_outs():
    statute = dr._book()["national"]
    assert all(statute[k] == "7210" for k in ("72101200", "72106110", "72109090"))
    assert statute["72109010"] == "72109010"
    assert read("72109010")["statutory"]["general"]["pct"] == 5
    assert read("72109010")["status"] == "excluded"
    for code in ("73061100", "73061900", "73062100", "73062900"):
        assert code not in statute and read(code)["statutory"] is None
    for code in ("73063000", "73064000", "73066100", "73069000"):
        s = read(code)["statutory"]["general"]
        assert s["selector"] == "7306" and s["except_inclusive"] == ["73061100", "73062900"]
    assert read("02011000")["statutory"]["general"]["scope"] == "heading"
    assert read("02011000")["trace_required"]
    assert not read("02011000")["pair"]
    rebuilt, expanded = build.domestic(dr._book()["annex"])
    assert rebuilt == dr.REGISTRY["selectors"] and expanded == statute


def test_missing_coffee_row_national_splits_unknowns_and_selection():
    t = read("09011100")
    assert t["status"] == "unknown" and t["issue"] == "psr_only"
    assert t["psr"]["key"] == "0901" and t["psr"]["operations"] == "coffee"
    assert not t["treaty"] and not t["statutory"] and not t["origin_trial"]
    assert dr.check(t) is None and dr.label("09011100") is None
    assert dr.matches("0901", dr.FIRST) == ([], 0)
    assert dr.matches("090520", dr.FIRST) == (["09052000", "09052010", "09052090"], 3)
    assert dr.matches("090520", dr.FIRST, limit=1) == (["09052000"], 3)
    assert dr.matches("392330", dr.FIRST) == (["39233010", "39233090"], 2)
    assert dr.matches("392330", date(2027, 1, 1)) == ([], 0)
    assert not read("09052010")["statutory"] and not read("09052000")["treaty"]
    for malformed in (None, True, 12345678, "7306", "123456789", "１２３４５６７８", "09011100 ", "99999999"):
        assert read(malformed) is None


@pytest.mark.parametrize(
    "code,key,shift,qvc",
    [
        ("09021000", "0902", "CTSH", 35),
        ("04061000", "ex 0406", "CTH", 35),
        ("09041100", "ex 0904-0910", None, 35),
        ("09109100", "ex 0904-0910", "CTSH", 35),
        ("12081000", "3.4", "CTH", 35),
        ("15071000", "1507-1508", "CTSH", 35),
        ("15092000", "3.4", "CTH", 35),
        ("15151100", "1510-1515", "CTSH", 35),
        ("17011200", "1701", "CTSH", 35),
        ("18069000", "3.4", "CTH", 35),
        ("25020000", "2501-2530", "CTSH", 35),
        ("33049900", "3.4", "CTH", 35),
        ("39011000", "3.4", "CTH", 35),
        ("63080000", "6301-6308", "CC", 35),
        ("63090010", "3.4", "CTH", 35),
        ("71011000", "71", "CTH", 30),
        ("71021000", "ex 7102", None, 30),
        ("71039100", "ex 7103", "CTSH", 30),
        ("71041000", "ex 7104", None, 30),
        ("71069110", "7106", "CTH", None),
        ("71081211", "7108", "CTH", None),
        ("71082000", "7108", None, None),
        ("71101110", "7110", None, None),
        ("81011000", "8101-8113", "CTSH", 35),
        ("84818000", "8401-8487", "CTSH", 35),
        ("85030000", "8501-8549", "CTSH", 35),
        ("87091100", "8709", "CTSH", 35),
        ("87161000", "8716", "CTSH", 35),
        ("90011000", "9001-9033", "CTSH", 35),
    ],
)
def test_exact_specific_default_and_narrower_ex_rules(code, key, shift, qvc):
    p = read(code)["psr"]
    assert (p["key"], p["ctc"], p["exw"]) == (key, shift, qvc)
    assert p["tolerance"] == (15 if shift else None)
    assert p["combined"] == ({"EXW": 25} if p["kind"] == "joint" else None)
    assert p["fob"] is None and not p["cap"]
    if p["structured"]:
        assert {278, 279, 280, 295, 296, 297} <= {a["page"] for a in p["sources"]}
    if code == "85030000":
        assert read(code)["treaty"]["duration_cell"] == "0"
        assert read(code)["treaty"]["raw_bases"] == ["5", "5.00%"]


@pytest.mark.parametrize(
    "code,issue",
    [
        ("02021000", "trace"),
        ("01042010", "trace"),
        ("04021000", "trace"),
        ("12091000", "trace"),
        ("27090000", "energy"),
        ("29011000", "energy"),
        ("73061100", "energy"),
        ("39233010", "plastic"),
        ("39233090", "plastic"),
        ("33049900", "cosmetic"),
        ("38248400", "hazardous"),
        ("31021000", "permit"),
        ("34029020", "regional"),
        ("22021000", "regional"),
        ("49070010", "currency"),
        ("71181000", "dash"),
        ("71189000", "dash"),
        ("39191000", "use_restriction"),
        ("25182000", "description_conflict"),
        ("72091500", "description_conflict"),
        ("40111099", "description_conflict"),
        ("71082000", "metal_form"),
        ("71101110", "metal_form"),
    ],
)
def test_different_reasons_to_require_review_before_pricing(code, issue):
    t = read(code)
    assert t["issue"] == issue
    assert not t["pair"] and not t["origin_trial"]
    assert dr.illustration(t, 50000) is None
    assert t["status"] == ("rule_review" if issue == "metal_form" else "conditions")
    assert not t["declaration_selected"]
    assert {508, 284, 285, 286, 287, 292} <= {s["page"] for s in t["sources"]}
    assert all(dr.guidance(t))


def test_independent_frozen_base_and_comparison_tracks_reach_host():
    from cepa import national

    current = national.reading("UAE-CD", "73064000", dr.FIRST, value=100000)
    assert current["state"] == "comparison"
    assert current["general_pct"] == 20 and current["base_pct"] == 10
    assert current["comparison"]["general"]["relief_aed"] == 11000
    assert current["comparison"]["relief_aed"] == 1000
    original = national.reading("UAE-CD", "48191000", dr.FIRST)
    control = data.CHECKS["CD"]["48191000", 70]
    assert original["control_checked"] and not control["staging_verified"]
    assert original["staging_verified"]
    assert national.reading("UAE-CD", "48191000", date(2027, 1, 1))["state"] == "period_review"
    assert "Coffee" in national.reading("UAE-CD", "09011100", dr.FIRST)["next"][0]


def trial(code, vnm, failed=None, **options):
    from cepa import national

    terms = {"basis": "EXW", "price_aed": 100, "vnm_aed": vnm, **options}
    if failed is not None:
        terms["failed_shift_aed"] = failed
    return national.material_trial("UAE-CD", code, ON, terms)


def test_combined_route_requires_two_independent_conditions():
    v = trial("84818000", 75, 15)
    assert not v["content"]["within"] and v["combined"]["both_within"]
    assert not trial("84818000", "75.01", 15)["combined"]["both_within"]
    assert not trial("84818000", 75, "15.01")["combined"]["both_within"]
    assert trial("84818000", 75)["combined"]["both_within"] is None
    assert trial("84818000", 65, 20)["content"]["within"]
    assert not v["eligibility_determined"] and not v["shipment_changed"]


def test_same_heading_is_an_alternative_with_no_stacking():
    v = trial("33061000", 70, 16, same_heading_aed=20)
    assert not v["content"]["within"] and not v["tolerance"]["within"] and v["same_heading"]["within"]
    assert not trial("33061000", 70, 16, same_heading_aed="20.01")["same_heading"]["within"]
    assert read("39011000")["psr"]["same_heading_exw_pct"] is None
    with pytest.raises(ValueError):
        trial("33061000", 70, 16, same_heading_aed=15)
    with pytest.raises(ValueError):
        trial("39011000", 70, 16, same_heading_aed=20)


def test_shift_and_value_only_exceptions_do_not_gain_extra_routes():
    assert trial("71021000", 70)["content"]["within"]
    assert not trial("71021000", "70.01")["content"]["within"]
    with pytest.raises(ValueError):
        trial("71021000", 70, 0)
    assert trial("71081211", 70, 15)["content"] is None
    with pytest.raises(ValueError):
        trial("71081211", 70)
    for code in ("71082000", "01042010", "18050000", "39233010", "09011100", "48031000", "07101000"):
        with pytest.raises(ValueError):
            trial(code, 5)
    with pytest.raises(ValueError):
        trial("48191000", 5, basis="FOB")


def test_immutable_raw_sources_and_no_cache_mutation():
    t = read("72101100")
    t["statutory"]["general"]["except_inclusive"].clear()
    t["treaty"]["annual_pct"][0] = 99
    t["psr"]["keys"].clear()
    t["proof"]["sources"].clear()
    c = dr.coverage()
    c["editions"].clear()
    fresh = read("72101100")
    assert fresh["statutory"]["general"]["except_inclusive"] == ["72109010", "72109010"]
    assert fresh["treaty"]["annual_pct"][0] == 0
    assert fresh["psr"]["keys"] and fresh["proof"]["sources"] and dr.coverage()["editions"]


def test_independent_tariff_verifier_rejects_an_exception_leak():
    from tools import verify_dr_congo as second

    doc = dr._book()
    assert second.verify_selectors(dr.REGISTRY, doc)["overlap"] == 100
    wrong = {**doc, "national": {**doc["national"], "73061900": "7306"}}
    with pytest.raises(ValueError, match="exception"):
        second.verify_selectors(dr.REGISTRY, wrong)
