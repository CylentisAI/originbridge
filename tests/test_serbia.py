"""Independent acceptance checks for the dated Serbian evidence supplement."""
from collections import Counter
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from urllib.parse import urlsplit

import pytest

from cepa import national_data as db, serbia as rs
from tools import build_serbia as builder

DATES = ("2025-06-01", "2025-09-01", "2026-01-01", "2026-05-23", "2027-01-01")
CODES = (10459, 10459, 10475, 10475, 10495)
PAIRS = (8457, 8463, 8036, 8327, 8138)
DAY = "2026-12-29"


def read(c, d=DAY):
    return rs.detail(c, date.fromisoformat(d))


def decimal(s):
    return Decimal(s.replace(",", "."))


def test_source_register_and_uncompressed_pins():
    assert set(rs.PINS) == {"rs-sources.json", "rs-checked.json.gz"}
    for file, digest in rs.PINS.items():
        blob = (db.DATA / file).read_bytes()
        if file.endswith(".gz"):
            blob = gzip.decompress(blob)
        assert sha256(blob).hexdigest() == digest == db.MANIFEST["checks"][file]
        assert builder.encode(json.loads(blob)) == blob
    refs = rs.references()
    assert len(refs) == len(builder.INPUTS) == 20
    for record in refs:
        title, pages, sha, url = builder.INPUTS[record["file"]]
        assert (record["title"], record["url"], record["sha256"]) == (title, url, sha)
        assert record["pages"] == ([1, pages] if pages else None)
        address = urlsplit(url)
        assert address.scheme == "https" and " " not in url
        assert address.hostname.endswith((".gov.rs", "carina.rs", "pravno-informacioni-sistem.rs", ".gov.ae"))
        assert not address.fragment and not address.password
    refs[0]["title"] = "not the published title"
    assert refs != rs.references()


def test_index_union_concessions_and_dated_counts():
    counts = rs.coverage()
    assert counts["annex_rows"] == 10444
    assert counts["annex_codes"] == 10442
    assert counts["distinct_codes"] == 10578
    assert counts["heading_labels"] == 3277
    assert counts["manual"] == len(db.CHECKS["RS"]) == 35
    assert counts["psr_entries"] == 30
    assert counts["quotas"] == counts["splits"] == 2
    assert counts["amendment_checked"] == 553
    assert counts["unconfirmed_changes"] == 2
    assert [x["start"] for x in counts["editions"]] == list(DATES)
    assert [x["codes"] for x in counts["editions"]] == list(CODES)
    assert [x["pairs"] for x in counts["editions"]] == list(PAIRS)
    assert counts["editions"][3]["statuses"] == {
        "comparison": 8327,
        "conditions": 473,
        "excluded": 448,
        "quota": 2,
        "rule_review": 1117,
        "source_warning": 106,
        "split": 2,
    }
    assert counts["editions"][2]["statuses"]["stage_review"] == 548
    assert set(db._codes("RS")) - rs._book()["annex"].keys() == set()
    assert rs._book()["annex"].keys() - set(db._codes("RS")) == {"1006306900"}
    counts["editions"][0]["statuses"].clear()
    assert counts != rs.coverage()


@pytest.mark.parametrize("idx", range(5))
def test_every_active_cn_and_every_pair_has_a_matching_publication(idx):
    # Exercise the exported resolver over every active ten-digit item, not only
    # the sample checks. Recompute disjoint sets and the leaf percentages.
    on = date.fromisoformat(DATES[idx])
    all_codes, total = rs.matches("", on, 20000)
    assert len(all_codes) == len(set(all_codes)) == total == CODES[idx]
    counter = Counter()
    for c in all_codes:
        item = rs.detail(c, on)
        counter[item["status"]] += 1
        assert item["edition"] == DATES[idx] and item["date_in_scope"]
        assert item["code"] == c and item["statutory"]["ae"]
        assert not item["psr"]["shipment_verified"]
        assert not item["declaration_selected"]
        assert item["pair"] is not None if item["status"] == "comparison" else item["pair"] is None
        if item["status"] != "comparison":
            assert rs.illustration(item, 123.45) is None
            assert rs.stage(item)[1] is None
            assert item["general_pct"] is None
            if item["status"] != "rule_review":
                assert rs.stage(item)[2] is None
            continue
        raw = item["treaty"]
        entry = item["statutory"]
        pair = item["pair"]
        assert not item["controls"] and not item["variants"]
        assert not entry["prior_scope_flags"]
        assert item["cross_checked"] and item["structured"]
        assert raw["category"] in ("E(0)", "E(3)", "E(5)")
        assert raw["english"]["code"] == raw["serbian"]["code"] == c
        assert (
            decimal(raw["base_raw"])
            == decimal(raw["serbian"]["base_raw"])
            == decimal(item["baseline"]["raw"])
        )
        assert len(entry["ae"]) == 1
        annual = on.year - 2025
        scheduled = decimal(raw["years"][annual])
        assert decimal(raw["serbian"]["years"][annual]) == scheduled
        assert decimal(entry["ae"][0]["raw"]) == scheduled == Decimal(str(pair["preference"]))
        assert decimal(entry["general"]["raw"]) == Decimal(str(pair["normal"])) >= scheduled
        assert rs.stage(item) == ("comparison", decimal(raw["base_raw"]), scheduled, f"Year {annual+1}")
        assert pair["on"] == DATES[idx]
        for role, component in (("normal", entry["general"]), ("preference", entry["ae"][0])):
            link = component["source"]
            assert link == pair[role + "_source"]
            assert link["sha256"] == builder.INPUTS[entry["file"]][2]
            assert link["url"].endswith("#page=" + str(link["page"]))
            assert component["start"] == pair["edition"] == DATES[idx]
            assert component["through"] == pair["through"] == rs.EDITION[idx]["through"]
    assert counter == rs.coverage()["editions"][idx]["statuses"]
    assert counter["comparison"] == PAIRS[idx]


@pytest.mark.parametrize(
    "when,status",
    [
        ("2025-05-31", "before_entry"),
        ("2025-06-01", "comparison"),
        ("2027-12-31", "comparison"),
        ("2028-01-01", "period_review"),
    ],
)
def test_no_post_horizon_extrapolation(when, status):
    v = read("3304990000", when)
    assert v["status"] == status
    if status != "comparison":
        assert v["edition"] is v["pair"] is v["statutory"] is None
        assert v["treaty"]["years"] == ["12", "9", "6", "3", "0"]
        assert rs.stage(v)[1:] == (None, None, None)
        assert rs.matches("330499", date.fromisoformat(when)) == ([], 0)


@pytest.mark.parametrize(
    "code,base,ae,annex,statute",
    [
        ("1806101500", "20", "6.7", 49, 314),
        ("3304990000", "15", "9", 105, 641),
        ("7610100000", "15", "9", 205, 1244),
    ],
)
def test_control_sample_distinguishes_current_customs_pair_from_treaty(code, base, ae, annex, statute):
    v = read(code)
    assert rs.stage(v) == ("comparison", Decimal(base), Decimal(ae), "Year 2")
    assert v["individually_checked"] and rs.check(v)["staging_verified"]
    assert v["treaty"]["english"]["source"]["page"] == annex
    assert v["pair"]["normal_source"]["page"] == statute
    assert read(code, "2025-12-31")["edition"] == "2025-09-01"
    assert read(code, "2026-01-01")["period"] == "Year 2"
    assert read(code, "2027-01-01")["period"] == "Year 3"
    money = rs.illustration(v, 10000)
    assert money["illustrative"] and not money["includes_other_charges"]
    assert Decimal(str(money["difference_aed"])) == 100 * (Decimal(base) - Decimal(ae))
    assert "value_aed" not in json.dumps(v)
    assert rs.illustration(v, None) is None
    with pytest.raises(ValueError):
        rs.illustration(v, "0.001")


def test_all_original_35_items_preserve_their_verification_boundaries():
    for (c, p), check in db.CHECKS["RS"].items():
        v = read(c)
        assert v["individually_checked"]
        assert v["treaty"]["serbian"]["source"]["page"] == p
        assert v["treaty"]["years"] == check["periods"]
        assert v["structured"] == check["rule_verified"]
        if c.startswith("848180"):
            assert v["status"] in {"rule_review", "excluded"}
            assert not v["pair"] and v["psr"]["issue"] == "unfinished_exception"
        if c.startswith("180690"):
            assert v["status"] == "excluded"
    assert len(rs.matches("848180", date.fromisoformat(DAY), 2)[0]) == 2
    assert rs.matches("848180", date.fromisoformat(DAY), 2)[1] == 17
    for code in ("848180", "00" * 5, "٠١٠١٢١٠٠٠٠", "3304990000\n", None, 123):
        assert read(code) is None


def test_all_explicit_gazette_ae_replacements_match_both_editions():
    doc = rs._book()
    changes = set()
    for code, years in doc["year_rows"].items():
        if not years[2]:
            continue
        assert years[3]
        old, new = ([a[1] for a in years[i][2]] for i in (2, 3))
        if old == new:
            continue
        changes.add(code)
        amendment = read(code)["amendment"]
        assert amendment["explicit"] == (code in doc["amendment"])
        assert Decimal(str(amendment["before_pct"])) == decimal(old[-1])
        assert Decimal(str(amendment["after_pct"])) == decimal(new[-1])
        if amendment["explicit"]:
            assert doc["amendment"][code] == [old[-1], new[-1]]
        else:
            assert read(code)["issue"] == "unnamed_change"
    assert len(changes) == 555
    assert changes - doc["amendment"].keys() == {"8462290000", "9603100000"}


def test_actual_entry_date_governs_and_no_backdating_to_january():
    c = "8481801100"
    old, new = read(c, "2026-05-22"), read(c, "2026-05-23")
    assert old["ae_text"] == ["8"] and old["status"] == "stage_review"
    assert old["treaty"]["printed_term"] == "6" and old["preference_pct"] is None
    assert new["ae_text"] == ["6"] and new["status"] == "rule_review"
    assert new["psr"]["key"] == "8401-8487" and not new["structured"]
    assert [t["page"] for t in new["psr"]["sources"]] == [35, 17, 31, 39, 34, 17, 41, 135]
    assert new["amendment"]["explicit"] and not new["pair"]
    assert read(c, "2027-01-01")["ae_text"] == ["4"]
    assert read("9603100000")["issue"] == "unnamed_change"
    assert read("9603100000", "2027-01-01")["pair"]["preference"] == 4


def test_2025_second_publication_can_create_or_resolve_disagreement():
    old, new = "2025-08-31", "2025-09-01"
    assert read("0711907000", old)["issue"] == "rate_disagreement"
    assert read("0711907000", new)["pair"]["preference"] == 0
    assert read("0303149000", old)["pair"]["preference"] == 0
    assert read("0303149000", new)["issue"] == "rate_disagreement"
    repeated = read("0602201000", old)
    assert repeated["ae_text"] == ["6,7", "6,7"] and not repeated["pair"]
    duplicate = read("2841800000", old)
    assert duplicate["issue"] == "conflicting_ae" and duplicate["ae_text"] == ["0", "3,3"]
    assert read("2841800000", new)["pair"]["preference"] == 3.3


def test_quota_is_never_assumed_available():
    for i, stamp in enumerate(DATES):
        for c, count, unit, outside in (("3902100090", 750, "tonnes", 3), ("8703801000", 300, "units", 5)):
            v = read(c, stamp)
            assert v["status"] == "quota" and not v["pair"]
            assert v["notice_codes"] == ["AE12K"]
            q = v["quota"]
            assert q["quantity"] == count and q["unit"] == unit
            assert q["available"] is None and q["allocated"] is None
            assert q["within_pct"] == 0 and q["outside_pct"] == outside
            assert q["source"]["page"] == (1574, 1741, 1749, 1744, 1745)[i]
            assert q["review_after_years"] == 7


def test_both_ex_splits_preserve_scope_not_positional_order():
    food = read("2106909890")
    assert food["status"] == "split" and not food["pair"]
    assert [(x["scope"], x["category"], x["ae"]["pct"]) for x in food["variants"]] == [
        ("other", "EX", 20),
        ("plant_based", "E(0)", 0),
    ]
    machinery = read("8462290000")
    assert machinery["status"] == "split" and machinery["issue"] == "unnamed_change"
    assert [(x["scope"], x["category"], x["ae"]["pct"]) for x in machinery["variants"]] == [
        ("numerically_controlled", "E(0)", 0),
        ("other", "E(3)", 3.3),
    ]
    assert read("8462290000", "2027-01-01")["status"] == "split"


@pytest.mark.parametrize(
    "code,issue",
    [
        ("1006304900", "rice_collision"),
        ("1006306900", "rice_collision"),
        ("8507908010", "parallel_duplicate"),
        ("8507908090", "parallel_duplicate"),
        ("8485901090", "base_conflict"),
        ("0303429000", "baseline_gap"),
        ("0807190000", "special_conflict"),
        ("0102291000", "compound"),
        ("3102101200", "no_annex_link"),
        ("3102101000", "not_in_edition"),
        ("0106190000", "changed_scope"),
        ("9111900000", "supplementary_unit"),
    ],
)
def test_incomplete_or_conditional_evidence_never_yields_a_pair(code, issue):
    item = read(code)
    assert item["issue"] == issue
    assert item["pair"] is None and rs.illustration(item, 10000) is None
    assert rs.check(item) is None
    en, ar = rs.guidance(item)
    assert en and ar and en != ar


def test_particular_printed_anomalies_are_recoverable():
    rice = read("1006306900")["treaty"]
    assert rice["english"]["code"] == "1006306900" and rice["serbian"]["code"] == "1006304900"
    assert len(read("8507908090")["statutory"]["english_check"]) == 2
    assert read("3915907000")["pair"]["preference"] == 4.8
    assert read("3915907000")["treaty"]["serbian"]["serial"] == 4277
    assert read("3304990000")["treaty"]["english"]["serial"] == 3855
    assert read("3304990000")["treaty"]["serbian"]["serial"] == 3854
    compound = read("0202301000", "2027-01-01")
    assert compound["status"] == "excluded" and "special_conflict" in compound["controls"]
    assert compound["statutory"]["general"]["source"]["page"] == 24
    assert compound["statutory"]["ae"][0]["source"]["page"] == 25
    tobacco = read("2402209000")
    assert tobacco["statutory"]["ae"][0]["pct"] is None
    assert "1000" in tobacco["ae_text"][0] and tobacco["status"] == "excluded"


@pytest.mark.parametrize(
    "prefix,kind,page",
    [
        ("0101", "wo_01", 32),
        ("0201", "wo_01_02", 32),
        ("0301", "wo_03", 32),
        ("0403", "dairy", 32),
        ("0406", "dairy", 32),
        ("0405", "wo_04", 32),
        ("0501", "wo_05", 33),
        ("0603", "wo_06", 33),
        ("0702", "wo_07", 33),
        ("0802", "wo_08", 33),
        ("0901", "coffee", 33),
        ("0902", "ctsh", 33),
        ("0903", "general", 17),
        ("0904", "spice", 33),
        ("1001", "wo_10", 33),
        ("1207", "wo_12", 33),
        ("1208", "general", 17),
        ("1209", "wo_12", 33),
        ("1401", "wo_14", 33),
        ("1507", "oil", 34),
        ("1509", "general", 17),
        ("1510", "oil", 34),
        ("1701", "sugar", 34),
        ("2501", "ctsh", 34),
        ("6101", "knit", 34),
        ("6201", "sew", 34),
        ("6308", "sew", 34),
        ("6309", "general", 17),
        ("7106", "unwrought", 34),
        ("7107", "general", 17),
        ("7108", "unwrought", 34),
        ("7110", "unwrought", 34),
        ("8101", "ctsh", 34),
        ("8401", "unfinished", 35),
        ("8501", "ctsh25", 35),
        ("8709", "ctsh25", 35),
        ("8716", "ctsh25", 35),
        ("9001", "ctsh25", 35),
        ("9406", "ctsh25", 35),
    ],
)
def test_heading_selectors_gaps_and_limited_descriptions(prefix, kind, page):
    code = rs.matches(prefix, date.fromisoformat(DAY), 1)[0][0]
    p = read(code)["psr"]
    assert (p["page"], p["kind"]) == (page, kind)
    assert p["structured"] == (p["issue"] is None)
    assert p["specific"] == (kind != "general")
    assert p["rule"] and p["rule_ar"]
    if kind in ("dairy", "spice", "unwrought", "unfinished"):
        assert p["issue"] and not p["structured"]
    if kind.startswith("wo_"):
        assert p["wholly_obtained_chapters"] == kind.split("_")[1:]
        assert p["qvc_basis"] is p["ctc_tolerance_exw_pct"] is None
    if kind in ("ctsh25", "unfinished"):
        assert p["routes"] == ["CTSH + QVC 25%", "QVC 35%"]
        assert p["qvc_basis"] == "EXW"
    if kind == "general":
        assert p["routes"] == ["CTH", "QVC 35%"]


def test_partial_vehicle_label_and_combined_origin_conditions():
    assert read("8709900000")["issue"] == "vehicle_scope"
    assert read("0901110000")["psr"]["routes"] == ["CTSH", "roasting and blending", "QVC 35%"]
    assert read("8501101000")["psr"]["ctc_tolerance_exw_pct"] == 20
    assert read("3304990000")["psr"]["qvc_basis"] == "EXW"
    assert read("0406401000")["psr"]["overlap"]


def test_no_mutation_of_cached_sources_or_exporter_values():
    x = read("3304990000")
    x["statutory"]["general"]["source"]["url"] = "bad"
    x["treaty"]["years"][1] = "wrong"
    x["psr"]["routes"].clear()
    y = read("3304990000")
    assert y["treaty"]["years"][1] == "9"
    assert y["statutory"]["general"]["source"]["url"].startswith("https://")
    assert y["psr"]["routes"] == ["CTH", "QVC 35%"]
    assert y["label"] == rs.label(y["code"])


def test_amendment_parser_does_not_promote_unrelated_countries(tmp_path):
    p = tmp_path / "unrelated.html"
    p.write_text("<p>9603 10 00 00 CN: 6 CN: 4</p>", encoding="utf-8")

    def fake(rate):
        return {"9603100000": [[1, "10", [[1, rate]], ""]]}

    with pytest.raises(ValueError, match="Consolidated changes"):
        builder.validate_change(p, fake("8"), fake("6"))
    p.write_text("<p>9603 10 00 00 АЕ: 6 АЕ: 4</p>", encoding="utf-8")
    with pytest.raises(ValueError, match="AE rates differ"):
        builder.validate_change(p, fake("8"), fake("6"))
