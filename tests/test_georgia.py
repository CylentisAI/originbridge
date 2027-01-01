"""Application-level independent checks on the Georgian tariff and origin register."""
from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from urllib.parse import urlsplit

import pytest

from cepa import georgia as ge, national_data as db
from tools import build_georgia as builder

DAY = "2026-12-29"


def read(code, on=DAY):
    return ge.detail(code, date.fromisoformat(on))


def test_published_sources_and_pins_agree():
    assert db.partner_pins("GE") == ge.PINS
    for name, want in ge.PINS.items():
        blob = (db.DATA / name).read_bytes()
        if name.endswith(".gz"):
            blob = gzip.decompress(blob)
        assert sha256(blob).hexdigest() == want
        assert builder.packed(json.loads(blob)) == blob
    assert ge.REG["index_sha256"] == db.MANIFEST["markets"]["GE"]["sha256"]
    refs = ge.references()
    assert len(refs) == len(builder.PAPERS) == 13
    for _, sha, url, pages, title in builder.PAPERS.values():
        item = next(v for v in refs if v["sha256"] == sha)
        assert (url, title) == (item["url"], item["title"])
        assert item.get("pages") == ([1, pages] if pages else None)
        addr = urlsplit(url)
        assert addr.scheme == "https" and " " not in url
        assert addr.hostname.endswith((".gov.ge", ".gov.ae", ".economy.ge", ".rs.ge", ".wcoomd.org"))
    refs.clear()
    assert ge.references()


def test_national_and_agreement_vocabulary_and_control_counts():
    coverage = ge.coverage()
    assert coverage["items"] == 10919
    assert coverage["national"] == 10242
    assert coverage["treaty"] == 10058
    assert coverage["original_controls"] == len(db.CHECKS["GE"]) == 45
    assert coverage["agreement_exclusions"] == 480 and coverage["immediate"] == 9578
    assert coverage["code_exemptions"] == 28 and coverage["exempt_compared"] == 24
    assert coverage["statuses"] == {
        "comparison": 6205,
        "conditions": 954,
        "excluded": 315,
        "normal_only": 861,
        "rule_review": 105,
        "source_warning": 1802,
        "withdrawn": 677,
    }
    assert sum(coverage["rules"].values()) == 10242
    assert coverage["issues"]["hs_change"] == 431
    coverage["statuses"].clear()
    assert ge.coverage()["statuses"]
    assert ge.matches("٣٣٠٤", ge.LAST) == ([], 0)
    assert ge.matches("3304", date(2027, 1, 1)) == ([], 0)
    assert ge.matches("33049900000", ge.LAST) == (["33049900000"], 1)
    assert ge.matches("3304", ge.FIRST, -1)[0] == []


@pytest.mark.parametrize("on", ["2024-06-27", "2025-12-31", "2026-01-01", DAY])
def test_every_national_code_and_numerical_pair(on):
    codes, count = ge.matches("", date.fromisoformat(on), 20000)
    assert count == len(codes) == len(set(codes)) == 10242
    treaty = set(db._codes("GE"))
    assert len(treaty.intersection(codes)) == 9381
    checks = Counter()
    comparable = Counter()
    relief = Counter()
    selectors = Counter()
    for code in codes:
        item = read(code, on)
        assert item["date_in_scope"] and not item["declaration_selected"]
        assert item["national"]["label_ka"]
        assert item["label"] == ge.label(code)
        assert not item["psr"]["shipment_verified"]
        row = item["statutory"]
        annex = item["treaty"]
        rule = item["psr"]
        assert row["start"] <= on <= row["through"]
        assert (annex is not None) == (code in treaty)
        if code not in treaty:
            assert item["status"] == "normal_only" and not item["cross_checked"]
        if key := row["selector"]:
            assert code.startswith(key)
            section, i, term, p249, p223, act = ge.TARIFF[key]
            assert (row["part"], row["table_row"], row["listed_charge"]) == (section, i, term)
            selectors[key] += 1
            assert any(
                v["page"] == (p249 if on >= "2026-01-01" else p223)
                and v["title"].startswith("Tax Code · Art. 197(")
                for v in row["sources"]
            )
            assert any(s["page"] == act and s["title"].startswith("Law 4022") for s in row["sources"])
        if row["exempt"]:
            assert row["general_pct"] == 0
            assert row["source"]["page"] == (151 if on >= "2026-01-01" else 154)
            relief["all"] += 1
        checks[item["status"]] += 1
        outcome, pct, ae, _ = ge.stage(item)
        assert outcome == item["status"]
        pair = item["pair"]
        if outcome != "comparison":
            assert pair is None and pct is None and ge.illustration(item, 12345) is None
            continue
        assert item["cross_checked"] and not item["controls"] and not rule["issue"]
        assert item["structured"] and rule["structured"] and not rule["trace_required"]
        assert annex["category"] == "A" and annex["base_raw"] in ("0%", "12%", "5%")
        expected = 0 if not key or row["exempt"] else {1: 12, 2: 5}[row["part"]]
        assert pair["normal"] == pct == expected and pair["preference"] == ae == 0
        assert pair["on"] == on and pair["edition"] <= on <= pair["through"]
        assert pair["normal_source"] == row["source"]
        assert pair["preference_source"] == annex["english"]["source"]
        assert ge.illustration(item, 100000)["difference_aed"] == expected * 1000
        comparable[expected] += 1
        relief["eligible"] += row["exempt"]
    assert comparable == {12: 508, 5: 154, 0: 5543}
    assert checks["conditions"] == 954 and checks["normal_only"] == 861
    assert relief == {"all": 28, "eligible": 24}
    assert set(selectors) == ge.TARIFF.keys() and len(selectors) == 230


def test_treaty_cells_include_the_specific_lines_and_english_locators():
    records = Counter()
    for code, p, base, stage, periods, hint in db._rows("GE"):
        terms = read(code)
        annex = terms["treaty"]
        assert annex["category"] == stage
        assert annex["georgian"]["source"]["page"] == p
        assert 246 <= annex["english"]["source"]["page"] <= 738
        assert annex["english"]["row"] > 0 and annex["georgian"]["row"] > 0
        assert annex["scheduled_pct"] == (0 if stage == "A" else None)
        if hint == "terms":
            assert not base and annex["base_pct"] is None
            assert terms["pair"] is None
            records["specific"] += 1
        else:
            assert annex["base_raw"] == base + "%" and annex["base_pct"] == int(base)
        if terms["national"] is None:
            assert terms["statutory"] is None and not terms["pair"]
            assert terms["status"] == "withdrawn"
            records["old"] += 1
        if stage == "C":
            assert not terms["pair"] and not terms["preference_pct"]
        if terms["individually_checked"]:
            records[terms["status"]] += 1
    assert records == {"specific": 296, "old": 677, "comparison": 40, "excluded": 5}


@pytest.mark.parametrize(
    "on,state",
    [
        ("2024-06-26", "before_entry"),
        ("2024-06-27", "comparison"),
        ("2026-12-29", "comparison"),
        ("2026-12-30", "period_review"),
        ("2033-02-01", "period_review"),
    ],
)
def test_evidence_dates_and_separate_treaty_commitment(on, state):
    item = read("09021000000", on)
    assert item["status"] == state
    assert item["treaty"]["base_pct"] == 12 and item["treaty"]["scheduled_pct"] == 0
    if state == "comparison":
        assert ge.stage(item)[1:3] == (Decimal(12), Decimal(0))
    else:
        assert not item["pair"] and not item["statutory"] and not item["cross_checked"]
        assert not ge.check(item) and not ge.illustration(item, 100000)
        assert ge.stage(item) == (state, None, None, None)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        123,
        True,
        "",
        "330499",
        "3304990000",
        "330499000000",
        " 33049900000",
        "33049900000\n",
        "33٠49900000",
        "00000000000",
        "99999999999",
    ],
)
def test_no_coercion_or_suffix_choice(bad):
    assert ge.detail(bad, ge.LAST) is None and ge.label(bad) is None


@pytest.mark.parametrize(
    "code,reason",
    [
        ("39233010100", "bottle_capacity"),
        ("39233010900", "bottle_capacity"),
        ("01051300000", "poultry_names"),
        ("01051400000", "poultry_names"),
        ("44187400000", "wood_base"),
        ("68129990000", "partial_materials"),
        ("04029159000", "changed_residual"),
        ("87031011000", "vehicles"),
        ("22042111000", "specific_rate"),
        ("10011100000", "cereals_range"),
        ("09041100000", "spice_mixture"),
        ("71061000000", "unwrought"),
        ("87168000000", "vehicle_scope"),
        ("02011000000", "trace_inputs"),
        ("02071210000", "exclusion"),
        ("24011035000", "tobacco_scope"),
        ("02084090000", "not_in_edition"),
        ("02084080000", "no_annex_link"),
    ],
)
def test_specific_limits_and_bilingual_advice(code, reason):
    item = read(code)
    assert item["issue"] == reason and item["pair"] is None
    words = ge.guidance(item)
    assert words[0] and any("ا" <= c <= "ي" for c in words[1])
    assert not ge.illustration(item, 100000)


def test_ordinary_exemption_removes_incremental_saving_and_exceptions_are_distinct():
    e = read("25061000000")
    assert ge.stage(e)[1] == 0 and e["base_pct"] == 12 and e["pair"]["normal"] == 0
    assert ge.illustration(e, 100000)["relief_aed"] == 0
    assert "199" in ge.guidance(e)[0]
    assert read("25261000000")["statutory"]["exempt"]
    assert read("25262000000")["pair"]["normal"] == 12
    assert not read("25262000000")["statutory"]["exempt"]
    assert read("68129990000")["general_pct"] is None
    assert read("87031011000")["general_pct"] is None
    assert read("22041011000")["statutory"]["listed_charge"] == "1,5 euro/lit"
    assert read("22042111000")["statutory"]["volume_basis"] == "EUR/l"
    assert not read("22042111000")["general_pct"]


def test_chocolate_and_cosmetics_have_different_review_paths():
    choc = read("18069090000")
    assert choc["scope_confirmation"] and choc["hs_review_page"] == 4
    assert "20%" in ge.guidance(choc)[0] and "insects" in ge.guidance(choc)[0]
    serum = read("33049900000")
    assert not serum["scope_confirmation"] and serum["pair"]["normal"] == 0
    rule = serum["psr"]
    assert rule["ctc"] == "CTH" and rule["exw"] == 35 and rule["tolerance"] == 20
    assert {x["process"] for x in rule["alternatives"] if x["process"]} == {
        "reaction",
        "purification",
        "blend",
        "particle_size",
        "standard",
        "isomer",
    }
    assert "man-made" in rule["exceptions"][0][0]
    bottles = read("39233090100")
    assert bottles["pair"]["normal"] == 12 and bottles["psr"]["kind"] == "general"
    assert not any(x["process"] == "blend" for x in bottles["psr"]["alternatives"])


def test_valuation_and_tolerance_references_and_combined_test():
    m = read("84818011000")["psr"]
    assert m["key"] == "8401-8487" and m["ctc"] == "CTSH"
    assert m["combined"] == {"EXW": 25} and m["exw"] == 35 and m["tolerance"] == 20
    assert m["alternatives"][0]["exw"] == 25 and not m["alternatives"][1]["ctc"]
    assert m["valuation_basis"] == "CIF" and not m["weight_tolerance_pct"]
    assert {42, 37, 21, 22, 57, 866} <= {s["page"] for s in m["sources"]}
    tea = read("09021000000")["psr"]
    assert tea["ctc"] == "CTSH" and not tea["combined"]
    assert not read("10011100000")["psr"]["structured"]
    assert not read("10011100000")["psr"]["alternatives"]
    assert read("33049900000")["psr"]["valuation_basis"] == "customs_value"
    assert read("09109105000")["psr"]["ctc"] == "CTSH"
    assert read("02071210000")["psr"]["wholly_obtained_chapters"] == ["01", "02"]


@pytest.mark.parametrize(
    "code,process,shift",
    [("15071010000", "oil", "CTSH"), ("61012010000", "knit", "CC"), ("62031100000", "sew", "CC")],
)
def test_process_plus_shift_does_not_grant_a_shift_only_route(code, process, shift):
    rule = read(code)["psr"]
    assert rule["ctc"] is None and rule["exw"] == 35
    assert rule["tolerance"] is None
    assert rule["alternatives"][0]["ctc"] == shift and rule["alternatives"][0]["process"] == process
    assert rule["alternatives"][1]["exw"] == 35
    if shift == "CC":
        assert rule["weight_tolerance_pct"] == 20


def test_detached_result_and_replay_guards():
    t = read("33049900000")
    t["psr"]["sources"].clear()
    t["psr"]["alternatives"].pop()
    t["controls"].append("discard")
    t["pair"]["normal_source"].clear()
    assert read("33049900000") != t
    r = list(ge._book().values())
    bad = deepcopy(r[0])
    bad[1][3] = "C"
    with pytest.raises(RuntimeError):
        ge._verified([bad, *r[1:]])
    bad = deepcopy(r[0])
    bad[3][4] = "0105"
    with pytest.raises(RuntimeError):
        ge._verified([bad, *r[1:]])
    with pytest.raises(RuntimeError):
        ge._verified(r[1:])
    assert read("33049900000")["pair"]["normal"] == 0


@pytest.mark.parametrize(
    ("code", "status", "saving"),
    [
        ("09021000000", "comparison", 12000),
        ("39233090100", "comparison", 12000),
        ("33049900000", "comparison", 0),
        ("18069090000", "comparison", 5000),
        ("25061000000", "comparison", 0),
        ("25262000000", "comparison", 12000),
        ("02084080000", "normal_only", None),
        ("02084090000", "withdrawn", None),
        ("68129990000", "conditions", None),
        ("39233010100", "conditions", None),
        ("02071210000", "excluded", None),
        ("01012100000", "conditions", None),
        ("330499", "classification", None),
    ],
)
def test_public_comparison_uses_the_verified_ordinary_treatment(code, status, saving):
    from cepa import national

    result = national.reading("UAE-GE", code, ge.LAST, value=100000)
    assert result["state"] == status
    if saving is None:
        assert not result.get("general_comparison_supported")
        assert not result.get("comparison")
    else:
        assert result["comparison_basis"] == "dated"
        assert result["general_comparison_supported"]
        assert result["comparison"]["relief_aed"] == saving
        assert result["georgia"]["pair"]["normal"] == result["base_pct"]
    if code == "25061000000":
        assert result["georgia"]["treaty"]["base_pct"] == 12
        assert "199" in result["next"][0]
    if code == "18069090000":
        assert "20%" in result["next"][0] and "20%" in result["next"][1]
