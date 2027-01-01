"""Offline independent commercial and legal guards for the Mauritius register."""
from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal
from hashlib import sha256
import gzip
import json

import pytest

from cepa import mauritius as mu, national, national_data, origin_math
from tools import build_mauritius as build
from tools import verify_mauritius as verify

CURRENT = date(2026, 12, 29)


def read(code, when=CURRENT, amount=10_000):
    if isinstance(when, str):
        when = date.fromisoformat(when)
    return national.reading("UAE-MU", code, when, value=amount)


def test_publications_match_frozen_controls_and_signed_release():
    assert mu.PINS == {"mu-checked.json.gz": verify.BOOK_SHA, "mu-sources.json": verify.REGISTRY_SHA}
    for name, digest in mu.PINS.items():
        assert national_data.MANIFEST["checks"][name] == digest
        raw = (build.DATA / name).read_bytes()
        assert sha256(gzip.decompress(raw) if name.endswith(".gz") else raw).hexdigest() == digest
    papers = mu.references()
    assert len(papers) == len(build.PAPERS) == 32
    for r in papers:
        assert r["url"].startswith(
            (
                "https://www.mauritiustrade.mu/",
                "https://mra.mu/",
                "https://www.mra.mu/",
                "https://environment.govmu.org/",
                "https://publicnotice.govmu.org/",
            )
        )
        assert [r["title"], r["pages"][1], r["url"], r["sha256"]] == build.PAPERS[r["file"]]
    assert len(mu.MANUAL) == 14
    for code in mu.MANUAL:
        result = read(code)
        assert result["control_checked"] and result["initial_review"]["rule_verified"]
        assert result["mauritius"]["individually_checked"]
    assert not read("09023000")["control_checked"]
    assert read("09023000")["review"] == "terms"


def test_complete_treaty_and_retained_raw_index():
    raw = gzip.decompress((build.DATA / "MU.json.gz").read_bytes())
    assert sha256(raw).hexdigest() == build.BASE_SHA
    old = json.loads(raw)
    entries = mu._book()["annex"]
    assert len(old) == len(entries) == 6874
    routes = Counter()
    for code, page, base, mode, values, flag in old:
        n, title, unit, tax, category, annual, kind = entries[code]
        assert title and n == page and len(annual) == 5
        routes[kind] += 1
        if flag:
            assert flag == "terms" and kind in {"quota", "reduced"}
            assert not (base or mode or values)
        else:
            assert (base, mode, values) == (tax, category, annual)
        if kind == "reduced":
            assert set(annual) == {str(float(tax) / 2).removesuffix(".0")}
        if kind == "gradual":
            assert [int(s) for s in annual] == [int(tax) * i // 5 for i in (4, 3, 2, 1, 0)]
        if kind == "quota":
            assert len(set(annual)) == 1 and "Kg at " in annual[0] and category.endswith(annual[0])
    assert routes == {
        "immediate": 6371,
        "sensitive": 158,
        "exclusion": 128,
        "gradual": 63,
        "reduced": 88,
        "quota": 66,
    }
    assert mu.coverage()["modes"] == routes
    assert len({r["selector"] for r in mu.REGISTRY["rules"].values()}) == 118


@pytest.mark.parametrize(
    "day,rows,pairs,changes",
    [("2025-04-01", 340, 209, 12), ("2026-04-01", 106, 52, 11), ("2026-10-01", 6978, 198, 78)],
)
def test_each_domestic_column_against_host_and_illustration(day, rows, pairs, changes):
    docs = mu._book()
    edition = docs["editions"][day]
    stats = Counter()
    assert len(edition) == rows and len(docs["drift"][day]) == changes
    for code, entry in edition.items():
        r = read(code, day)
        t = r["mauritius"]
        s = t["statutory"]
        assert t["status"] == r["state"] and t["date_in_scope"] and r["exact"]
        assert not t["eligibility_determined"] and not r["eligibility_determined"]
        assert s["active_window"] and s["start"] == day and s["informational"]
        assert s["general"]["raw"] == entry[3] and s["uae"]["raw"] == entry[4]
        assert t["sources"][0]["url"].endswith("#page=" + str(entry[0]))
        assert t["sources"][0]["sha256"] == build.PAPERS[mu.REGISTRY["releases"][day]][3]
        stats[r["state"]] += 1
        if not t["pair"]:
            assert r["comparison"] is None and mu.illustration(t, 10_000) is None
            assert not r.get("general_comparison_supported") and not r["calculation_supported"]
            if t["origin_trial"]:
                assert (t["status"], t["issue"]) == ("normal_only", "equal") and day == "2026-10-01"
                assert entry[3] == entry[4] == "0" and origin_math.terms(r)
                assert r["shipment_scope"] == "origin_only"
            else:
                assert not origin_math.terms(r)
            continue
        pair = t["pair"]
        assert r["state"] == "comparison" and t["structured"] and r["rule_verified"] and r["staging_verified"]
        assert code in docs["annex"] and not s["label_change"] and t["origin_trial"]
        assert pair["normal"] == r["general_pct"] == r["base_pct"] == float(entry[3])
        assert pair["preference"] == r["preference_pct"] == float(entry[4]) == t["treaty"]["scheduled_pct"]
        assert pair["normal"] > pair["preference"] and origin_math.terms(r)
        assert all(pair[k]["page"] == entry[0] for k in ("normal_source", "preference_source"))
        expected = (Decimal(entry[3]) - Decimal(entry[4])) * 100
        comp = r["comparison"]
        assert comp["difference_aed"] == comp["general"]["difference_aed"] == expected
        assert comp["reference_kind"] == comp["general"]["reference_kind"] == "dated"
        assert not comp["includes_other_charges"] and comp["illustrative"]
        assert not any(k.endswith("_aed") for k in t)
    assert stats["comparison"] == pairs
    evidence = next(e for e in mu.coverage()["editions"] if e["start"] == day)
    assert stats == evidence["statuses"] and evidence["pairs"] == pairs


def test_unmatched_earlier_codes_need_reclassification_not_assumed_withdrawals():
    docs = mu._book()
    rows = list(mu._present().values())
    equal = sum(r[3] == r[4] for r in rows)
    quotas = sum("Kg" in r[4] for r in rows)
    lower = sum(float(r[3]) > float(r[4]) for r in rows if "Kg" not in r[4])
    assert (equal, quotas, lower) == (6641, 66, 271)
    assert equal + quotas + lower == len(rows)
    gap = docs["annex"].keys() - mu._present().keys()
    assert len(gap) == 58
    counts = Counter()
    for c in gap:
        r = read(c)
        counts[r["state"]] += 1
        assert not r["comparison"] and not r["mauritius"]["pair"]
    assert counts == {"conditions": 1, "withdrawn": 13, "source_warning": 44}
    assert set(mu.matches("392330", CURRENT)[0]) == {"39233010", "39233090"}
    assert read("39233000")["state"] == "conditions"
    assert read("33049990")["state"] == "conditions"
    assert read("33049920")["mauritius"]["statutory"]["source"]["page"] == 252
    assert read("33049920")["mauritius"]["treaty"] is None
    assert not read("33049920")["line_verified"]
    assert mu.matches("330499", CURRENT) == (["33049910", "33049920", "33049990"], 3)
    assert mu.matches("330499", CURRENT, 1) == (["33049910"], 3)
    assert mu.matches("330499", CURRENT, -5) == ([], 3)
    assert read("330499")["state"] == "classification"
    assert read("99999999")["state"] == "unknown"
    assert mu.detail("99999999", CURRENT) is None
    assert mu.detail("٣٣٠٤٩٩٩٠", CURRENT) is None


@pytest.mark.parametrize(
    "day,pref,status",
    [
        ("2025-03-31", None, "before_entry"),
        ("2025-04-01", 12, "comparison"),
        ("2025-06-05", 12, "comparison"),
        ("2025-06-06", 12, "rate_only"),
        ("2026-03-31", 12, "rate_only"),
        ("2026-04-01", 9, "comparison"),
        ("2026-06-12", 9, "comparison"),
        ("2026-06-13", 9, "rate_only"),
        ("2026-09-30", 9, "rate_only"),
        ("2026-10-01", 9, "comparison"),
        ("2026-12-31", 9, "comparison"),
        ("2027-01-01", 9, "rate_only"),
        ("2027-03-31", 9, "rate_only"),
        ("2027-04-01", 6, "rate_only"),
        ("2028-04-01", 3, "rate_only"),
        ("2029-04-01", 0, "rate_only"),
        ("2030-04-01", 0, "rate_only"),
    ],
)
def test_dated_anniversary_math_never_extends_an_ordinary_rate(day, pref, status):
    r = read("40151900", day)
    assert r["state"] == status and r["preference_pct"] == pref
    if status == "comparison":
        assert r["comparison"]["difference_aed"] == (15 - pref) * 100
    else:
        assert not r["mauritius"]["pair"] and r["base_pct"] is None
        if pref is not None:
            assert r["comparison"]["preference_aed"] == pref * 100
            assert r["comparison"]["difference_aed"] is None


def test_different_dated_rate_and_2023_base_not_double_counted():
    r = read("87021091", mu.FIRST, 1_000)
    t = r["mauritius"]
    assert t["treaty"]["base_pct"] == 10 and t["treaty"]["base_on"] == "2023-08-01"
    assert r["base_pct"] == r["general_pct"] == 5 and r["preference_pct"] == 0
    assert r["comparison"]["difference_aed"] == 50
    assert r["comparison"]["general"]["difference_aed"] == 50
    assert not read("87021091")["comparison"]
    assert read("87021091")["mauritius"]["statutory"]["general"]["pct"] == 0
    assert read("42022900")["preference_pct"] == 18
    assert read("09023000", "2030-04-01")["state"] == "period_review"


@pytest.mark.parametrize(
    "code,pct,kg",
    [("76101000", 5, 315_000), ("73066190", 5, 1_680_000), ("39241025", 5, 2_100), ("09096200", 5, 500)],
)
def test_quota_is_a_limit_not_an_allocation(code, pct, kg):
    r = read(code)
    assert r["state"] == "quota" and r["comparison"] is None and r["preference_pct"] is None
    t = r["mauritius"]
    q = t["quota"][0]
    assert q["kg"] == kg and q["pct"] == pct and not q["allocation_known"]
    assert q["verified_column"] and q["over_pct"] == t["statutory"]["general"]["pct"]
    assert "validation time" in r["next"][0] and "الحصة" in r["next"][1]
    if code == "73066190":
        assert {559, 560} <= {s["page"] for s in q["sources"]}
    if code == "39241025":
        assert "clearance" in r["next"][0] and any(s["page"] == 304 for s in t["sources"])


def test_all_quota_cells_and_split_digits():
    d = mu._book()
    codes = [c for c, r in d["annex"].items() if r[-1] == "quota"]
    assert Counter(read(c)["mauritius"]["quota"][0]["pct"] for c in codes) == {5: 62, 7.5: 4}
    for code in codes:
        for day in (mu.FIRST, CURRENT):
            t = mu.detail(code, day)
            assert t["status"] == "quota" and t["quota"][0]["verified_column"]
            assert t["statutory"]["uae"]["pct"] is None and not t["pair"]
    q = read("76101000", mu.ANNIVERSARY)["mauritius"]
    assert q["statutory"]["uae"]["raw"] == "315,00 0 Kg at 5% duty"
    assert q["quota"][0]["kg"] == 315_000
    assert read("76101000", "2026-07-07")["mauritius"]["quota"][0]["over_pct"] is None
    assert "five printed years" in read("76101000", "2030-04-01")["next"][0]


@pytest.mark.parametrize(
    "code,status,issue",
    [
        ("18069091", "normal_only", "equal"),
        ("18069099", "normal_only", "equal"),
        ("33061000", "excluded", "excluded"),
        ("48171000", "excluded", "excluded"),
        ("32089090", "excluded", "excluded"),
        ("39232922", "conditions", "sensitive"),
        ("22060063", "source_warning", "wording"),
        ("22060073", "source_warning", "wording"),
        ("22060083", "source_warning", "wording"),
        ("22019010", "source_warning", "wording"),
        ("87042392", "source_warning", "clipped"),
        ("84818000", "normal_only", "equal"),
        ("68109990", "conditions", "residual"),
        ("67021090", "conditions", "residual"),
        ("94012090", "withdrawn", "withdrawn"),
        ("94012000", "source_warning", "new_code"),
        ("98011000", "normal_only", "administrative"),
        ("84183000", "withdrawn", "withdrawn"),
    ],
)
def test_specific_screening_stops_survive_in_host(code, status, issue):
    r = read(code)
    assert r["state"] == status and r["mauritius"]["issue"] == issue
    assert not r["mauritius"]["pair"] and not r["comparison"] and not r["calculation_supported"]
    if issue == "equal":
        assert origin_math.terms(r) and r["shipment_scope"] == "origin_only"
    else:
        assert origin_math.terms(r) is None
    assert r["next"][0] and any("\u0621" <= c <= "\u064a" for c in r["next"][1])


def test_specific_history_and_current_compliance_markers():
    assert "15 cents per gram" in read("18069091")["mauritius"]["statutory"]["excise"]
    assert read("18069099")["mauritius"]["statutory"]["excise"] == "0"
    assert "MSB" in read("84818000")["next"][0]
    assert "sugar" in read("18069091")["next"][0]
    assert read("22060063")["mauritius"]["treaty"]["scheduled_pct"] == 7.5
    assert read("22060063")["mauritius"]["statutory"]["uae"]["pct"] == 9
    assert read("22019010")["mauritius"]["treaty"]["base_pct"] == 15
    assert "Sterile water" in read("22019010")["mauritius"]["statutory"]["label"]
    assert "300 cm3" in read("36061000")["mauritius"]["statutory"]["label"]
    assert read("87042392")["mauritius"]["treaty"]["print_clipped"]
    assert read("87042392")["mauritius"]["statutory"]["label"].endswith("down condition")
    assert read("94012090", mu.FIRST)["state"] == "comparison"
    assert mu.matches("940120", date(2026, 6, 13)) == (["94012000"], 1)
    assert {item["code"] for item in read("94012090")["mauritius"]["variants"]} == {"94012000", "94018030"}
    assert {item["code"] for item in read("21069090")["mauritius"]["variants"]} == {"21069091", "21069099"}
    assert read("68109990", "2026-06-19")["state"] == "rate_only"
    assert read("68109990", "2026-06-20")["state"] == "conditions"


@pytest.mark.parametrize(
    "code", ["39172911", "39173911", "39241011", "39241013", "39249091", "39249094", "42029291", "39232991"]
)
def test_prohibited_or_restricted_products_do_not_offer_savings(code):
    r = read(code)
    t = r["mauritius"]
    assert r["state"] == "conditions" and t["issue"] in {"bags", "single_use"}
    assert t["statutory"]["uae"]["pct"] < t["statutory"]["general"]["pct"]
    assert any("environment.govmu.org" in s["url"] for s in t["sources"])
    assert r["comparison"] is None
    if t["issue"] == "single_use":
        assert any("publicnotice.govmu.org" in s["url"] for s in t["sources"])


def test_compostable_bags_keep_evidence_and_no_unrelated_india_quota():
    r = read("39232921")
    t = r["mauritius"]
    assert r["state"] == "comparison" and r["general_pct"] == 30 and r["preference_pct"] == 0
    assert r["comparison"]["difference_aed"] == 3_000 and not t["quota"]
    assert "registration" in r["next"][0] and t["controls"] == ["bag_proof"]
    assert t["statutory"]["printed"].endswith("*") and t["statutory"]["source"]["page"] == 298
    assert any("compostable" in x["label"] for x in t["headings"])
    assert t["proof"]["ordinary_validity_years"] == 1 and t["proof"]["export_record_years_minimum"] == 5
    assert t["proof"]["import_record_years_minimum"] == 5


def test_bottles_and_changed_units_are_not_duty_differences():
    split = read("39233000")
    assert split["state"] == "conditions" and not split["comparison"]
    for c, unit, excise in [("39233010", "U", "Rs 2 per unit"), ("39233090", "kg", None)]:
        r = read(c)
        s = r["mauritius"]["statutory"]
        assert s["unit"] == unit and s["excise"] == excise
        assert r["state"] == "conditions" and s["general"]["pct"] == s["uae"]["pct"] == 0
        assert not r["comparison"] and r["mauritius"]["treaty"] is None


@pytest.mark.parametrize(
    "code,key,kind,shift,exw,combined",
    [
        ("02011000", "02", "wholly_obtained_materials", None, None, None),
        ("03052000", "0305", "shift", "CTH", None, None),
        ("04039010", "04", "wholly_obtained_materials", None, None, None),
        ("04039090", "040390", "labneh", None, None, None),
        ("09011100", "0901", "either", "CTSH", 35, None),
        ("09023000", "0902", "combined", "CTSH", None, 25),
        ("09052000", "0905", "either", "CTSH", 25, None),
        ("16010000", "16", "either", "CTH", 25, None),
        ("17011200", "1701", "either", "CTSH", 35, None),
        ("34060000", "34", "chemical", "CTH", 35, None),
        ("71039100", "7103", "worked", "CTSH", 30, None),
        ("71023900", "7102", "stones", None, 30, None),
        ("71070000", "7107", "clad", None, None, None),
        ("71081100", "7108", "metal", "CTH", None, None),
        ("71110000", "7111", "clad", None, None, None),
        ("84818000", "84", "parts", None, 35, None),
        ("85391000", "85", "parts", None, 35, None),
        ("87091110", "8709", "combined", "CTSH", 35, 25),
        ("87161010", "8716", "combined", "CTSH", 35, 25),
        ("90011000", "90", "parts", None, 35, None),
        ("91131000", "9113", "either", "CTSH", 30, None),
        ("94013100", "94", "combined", "CTSH", None, 35),
        ("96031000", "9603", "combined", "CTSH", None, 25),
    ],
)
def test_annex_specificity_and_independent_columns(code, key, kind, shift, exw, combined):
    r = mu.detail(code, CURRENT)["psr"]
    assert (r["key"], r["kind"], r["ctc"], r["exw"]) == (key, kind, shift, exw)
    assert r["combined"] == ({"EXW": combined} if combined else None)
    assert r["fob"] is None and r["tolerance"] == (15 if shift else None)
    assert {24, 25, 46, 47, r["page"]} <= {x["page"] for x in r["sources"]}
    if kind == "chemical":
        assert {62, 63, 64} <= {x["page"] for x in r["sources"]}


def trial(code, vnm, failed=None, when=CURRENT, **extra):
    args = {"basis": "EXW", "price_aed": 100, "vnm_aed": vnm, **extra}
    if failed is not None:
        args["failed_shift_aed"] = failed
    result = origin_math.evaluate(read(code, when), args)
    assert (
        not result["eligibility_determined"] and result["assumptions_only"] and not result["shipment_changed"]
    )
    return result


def test_shift_and_value_are_independent_unless_the_signed_rule_combines_them():
    assert trial("40151900", 65, 15.01)["content"]["within"]
    assert not trial("40151900", 65, 15.01)["tolerance"]["within"]
    assert trial("40151900", 65.01, 15)["tolerance"]["within"]
    for c, limit in (("94013100", 65), ("09023000", 75)):
        assert trial(c, limit, 15)["combined"]["both_within"]
        assert trial(c, limit, 15)["content"] is None
        assert not trial(c, limit + 0.01, 15)["combined"]["both_within"]
        assert not trial(c, limit, 15.01)["combined"]["both_within"]
        with pytest.raises(ValueError):
            trial(c, limit)
    for c in ("87091110", "87161010"):
        result = trial(c, 75, 15, "2026-07-01")
        assert result["combined"]["both_within"] and not result["content"]["within"]


def test_same_heading_chemicals_limit_shared_amount_once_and_do_not_stack():
    a = trial("34060000", 90, 10, same_heading_aed=20)
    assert a["same_heading"]["within"] and not a["content"]["within"]
    assert a["same_heading"]["limit_aed"] == 20
    b = trial("34060000", 80, 15.01, same_heading_aed=20)
    assert not b["tolerance"]["within"] and b["same_heading"]["within"]
    assert not trial("34060000", 70, 12, same_heading_aed=20.01)["same_heading"]["within"]
    # 90.01 + 20 - 10 = 100.01, over the ex-works amount by one cent.
    with pytest.raises(ValueError, match="combined material"):
        trial("34060000", 90.01, 10, same_heading_aed=20)
    with pytest.raises(ValueError):
        trial("34060000", 70, 15, same_heading_aed=14.99)
    with pytest.raises(ValueError):
        trial("34060000", 100.01)
    with pytest.raises(ValueError):
        trial("34060000", 70, same_heading_aed=100.01)
    with pytest.raises(ValueError):
        trial("40151900", 60, 10, same_heading_aed=10)
    with pytest.raises(ValueError):
        trial("34060000", 70, 1, basis="FOB")


def test_same_heading_parts_need_explicit_confirmation_and_additional_qvc():
    assert trial("85391000", 65)["content"]["within"]
    with pytest.raises(ValueError):
        trial("85391000", 74, 15)
    same = trial("85391000", 75, 15, parts_heading="same_heading")
    assert same["terms"]["shift"] == "CTSH" and same["combined"]["both_within"]
    diff = trial("85391000", 85, 11, parts_heading="otherwise")
    assert diff["terms"]["shift"] == "CTH" and diff["tolerance"]["within"] and not diff["combined"]
    with pytest.raises(ValueError):
        trial("85391000", 75, 15, parts_heading="uncertain")
    assert not trial("85391000", 75.01, 15, parts_heading="same_heading")["combined"]["both_within"]


def test_partial_subheadings_do_not_inherit_an_easy_shift():
    with pytest.raises(ValueError):
        trial("71023900", 80, 10, "2027-01-01")
    assert trial("71023900", 70, when="2027-01-01")["content"]["within"]
    assert not trial("71023900", 70.01, when="2027-01-01")["content"]["within"]
    with pytest.raises(ValueError):
        trial("04039090", 65, 10, "2027-01-01")
    with pytest.raises(ValueError):
        trial("71070000", 65, 10, "2027-01-01")


def test_defensive_registry_copies_and_source_mutation_detection():
    a = mu.detail("34060000", CURRENT)
    a["psr"]["conditions"][0]["description"] = "edited"
    a["treaty"]["annual_cells"][1] = "edited"
    b = mu.detail("34060000", CURRENT)
    assert "edited" not in json.dumps(b)
    c = mu.coverage()
    c["editions"][0]["statuses"]["comparison"] = 0
    assert mu.coverage()["editions"][0]["statuses"]["comparison"] > 0
    with pytest.raises(ValueError):
        build.classify("30", "Gradual", ["24", "18", "12", "6", "1"])
    with pytest.raises(ValueError):
        build.classify("15", "Immediate: 500 Kg at 5% duty", ["500 Kg at 5% duty"] * 4 + ["0"])
    with pytest.raises(ValueError):
        build.rule_form("CTSH + QVC 99%", "N/A")
    # The India cell and the AfCFTA column are deliberately different.
    assert verify.rate_cells(
        [(275, 77, "15"), (507, 77, "150"), (693, 77, "30"), (726, 77, "0")], (275, 726), True
    ) == ("15", "0")
