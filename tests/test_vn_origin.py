"""Offline regressions for the UAE → Vietnam evidence tools.

The PDFs are kept outside the repository. Run both CLIs against the official
sources for the full-document checks described in docs/vn-origin.md.
"""
from __future__ import annotations

from datetime import date
from decimal import localcontext

import pytest

from tools import vn_eicn as eicn
from tools import vn_origin as origin
from tools import vn_treaty as treaty


@pytest.mark.parametrize("page,code,base,category,cells", [
    (1, "0101.21.00", "0", "A", "0 0 0 0 0 0 0 0 0 0 0"),
    (1, "0101.29.00", "5", "B7", "4,4 3,8 3,1 2,5 1,9 1,3 0,6 0 0 0 0"),
    (4, "0203.11.00", "25", treaty.FROZEN, "25 25 25 25 25 25 25 25 25 25 25"),
    (37, "0407.21.00", "40", "X", "X X X X X X X X X X X"),
    (87, "1806.90.10", "13", "B10", "11,8 10,6 9,5 8,3 7,1 5,9 4,7 3,5 2,4 1,2 0"),
    (121, "2710.12.11", "20", "B5*", "17,4 14,8 12,2 9,6 7 0 0 0 0 0 0"),
    (121, "2710.12.21", "10", "B5**", "9 8 7 7 7 0 0 0 0 0 0"),
    (122, "2710.12.31", "7", "B5***", "7 7 7 7 7 0 0 0 0 0 0"),
    (176, "3304.10.00", "20", "B5", "16,7 13,3 10 6,7 3,3 0 0 0 0 0 0"),
    (217, "3923.30.90", "15", "B3", "11,3 7,5 3,8 0 0 0 0 0 0 0 0"),
    (498, "8481.80.84", "5", "A", "0 0 0 0 0 0 0 0 0 0 0"),
    (673, "9706.90.00", "0", "A", "0 0 0 0 0 0 0 0 0 0 0"),
])
def test_printed_annual_terms_and_rounding(page, code, base, category, cells):
    annual = cells.split()
    row = treaty.treaty_row(page, code, base, category, annual)
    assert row["raw"] == {"code": code, "base": base, "category": category, "periods": annual}
    assert row["periods"] == [v.replace(",", ".") for v in annual]
    assert row["category"] == ("MFN" if category == treaty.FROZEN else category)
    assert row["flags"] == {"X": ["excluded"], treaty.FROZEN: ["base_frozen"]}.get(category, [])


def test_ckd_does_not_become_a_zero():
    terms = ["CKD"] * 11
    row = treaty.treaty_row(561, "8702.10.10", "CKD", "CKD", terms)
    assert row["periods"] == terms and row["base"] == "CKD"
    assert row["flags"] == ["no_longer_valid"]


def test_treaty_math_ignores_callers_decimal_context():
    with localcontext() as context:
        context.prec = 2
        row = treaty.treaty_row(217, "3923.30.90", "15", "B3", ["11,3", "7,5", "3,8"] + ["0"] * 8)
        assert row["periods"][:3] == ["11.3", "7.5", "3.8"]


def test_calendar_and_source_population():
    assert treaty.STARTS == (date(2026, 2, 3),) + tuple(date(year, 1, 1) for year in range(2027, 2037))
    assert sum(treaty.COUNTS.values()) == 11414
    assert sum(n for k, n in treaty.COUNTS.items() if k not in ("CKD", "X")) == 11086


@pytest.mark.parametrize("invalid", [
    ["0"] * 10, ["0"] * 12, ["0"] * 4 + [""] + ["0"] * 6,
    ["1"] + ["0"] * 10, ["X"] + ["0"] * 10, ["?"] + ["0"] * 10,
    [None] * 11, ["0.0"] * 11, ["-0"] * 11, ["0e3"] * 11, ["٠"] * 11,
])
def test_never_fill_or_guess_unknown_years(invalid):
    with pytest.raises(ValueError):
        treaty.treaty_row(1, "0101.21.00", "0", "A", invalid)


@pytest.mark.parametrize("bad_base,category", [
    ("", "A"), ("X", "X"), ("0", "CKD"), ("5", "B5****"), ("0", "MFN"), ("CKD", "A"),
])
def test_malformed_terms_require_rereview(bad_base, category):
    with pytest.raises(ValueError):
        treaty.treaty_row(1, "0101.21.00", bad_base, category, ["0"] * 11)


def _tokens(y, code, base, category, annual):
    line = [(59, y, code), (116, y, "description"), (307, y + .36, base)]
    if category == treaty.FROZEN:
        line += [(339, y + 5.1, "Giữ nguyên"), (335, y - 4.6, "thuế suất cơ sở")]
    else:
        line += [(355, y + .24, category)]
    return line + [(x, y + .36, value) for x, value in zip(treaty.CENTRES[2:], annual, strict=True)]


def test_coordinates_parse_wrapped_categories_and_nonsequential_streams():
    tokens = _tokens(321, "0203.11.00", "25", treaty.FROZEN, ["25"] * 11)
    tokens += _tokens(296, "0203.12.00", "5", "A", ["0"] * 11)
    tokens[0] = (59, 401, "0203.11.00")  # Long description starts above the amounts.
    rows = dict(treaty.page_rows(4, reversed(tokens)))
    assert list(rows) == ["02031100", "02031200"]
    assert rows["02031100"]["flags"] == ["base_frozen"]
    assert rows["02031200"]["periods"] == ["0"] * 11


@pytest.mark.parametrize("mistake", ["missing", "duplicate", "adjacent", "horizontal", "vertical"])
def test_misalignment_never_invents_valid_zero(mistake):
    line = _tokens(321, "0101.21.00", "0", "A", ["0"] * 11)
    line += _tokens(300, "0101.29.00", "0", "A", ["0"] * 11)
    x, y, value = line[-1]
    if mistake == "missing":
        line.pop()
    elif mistake == "duplicate":
        line.append(line[-1])
    elif mistake == "adjacent":
        line[0] = (59, 300.5, "0101.21.00")
    elif mistake == "horizontal":
        line[-1] = x - 22, y, value
    else:
        line[-1] = x, y + 12, value
    with pytest.raises(ValueError):
        list(treaty.page_rows(2, line))


def test_source_byte_change_stops_before_parsing(tmp_path):
    (tmp_path / "fta2a.pdf").write_bytes(b"revised instrument")
    with pytest.raises(ValueError, match="fta2a.pdf"):
        treaty.extract_treaty(tmp_path)
    path = tmp_path / "treaty.json"
    path.write_bytes(b'{"01012100":{}}')
    with pytest.raises(ValueError, match="checksum"):
        treaty.read_treaty(path)


def test_source_inventory_and_exact_authorities():
    pins = origin.pins()
    assert pins["as_of"] == "2026-12-29"
    authorities = eicn.sources()
    assert len(authorities) == 36 and authorities == pins["sources"]
    assert authorities["fta2ab"]["url"] == treaty.TABLE
    assert authorities["fta2ab"]["sha256"] == treaty.TABLE_SHA
    assert authorities["fta2a"]["url"] == treaty.NOTES
    assert authorities["fta2a"]["sha256"] == treaty.NOTES_SHA
    assert authorities["U-VN"]["pages"] == 257
    assert authorities["gaz49"]["pages"] == 33
    assert sum(authorities[k]["hs8"] for k in eicn.VOLUMES) == 11414
    assert sum(authorities[k]["pages"] for k in eicn.VOLUMES) == 1768
    origin._links_complete(origin.CLAUSES, authorities)


def test_eicn_preserves_nested_other_and_source_pages():
    records = [
        ["3304", 0, "Skin preparations", "", "example", 5, 6],
        ["", 1, "Other:", "", "example", 6, 6],
        ["330499", 2, "Other:", "", "example", 6, 6],
        ["33049990", 3, "Other", "kg/unit", "example", 6, 6],
        ["3305", 0, "Hair preparations", "", "example", 6, 6],
        ["33051000", 1, "Shampoos", "kg/unit", "example", 7, 7],
    ]
    labels = eicn._ancestry(records)
    entry = labels["33049990"]
    assert entry["title"] == "Other"
    assert [p["code"] for p in entry["parents"]] == ["3304", "", "330499"]
    assert [p["title"] for p in entry["parents"]] == ["Skin preparations", "Other", "Other"]
    assert entry["parents"][0]["through_page"] == 6
    assert [p["code"] for p in labels["33051000"]["parents"]] == ["3305"]
    assert eicn._display_title("Semi- precious:") == "Semi-precious"
    assert eicn._display_title("Hand- or machine-made") == "Hand- or machine-made"


def test_eicn_requires_independent_text_and_bilingual_code_match():
    cells = ["0101.21.00", "- - VN", "kg/con", "0101.21.00", "- - Pure-bred", "kg/unit"]
    text = eicn._flat("0101.21.00 - - Pure-bred kg/unit")
    assert eicn._checked_cells("eicn-01", 4, cells, text) == ("01012100", 2, "Pure-bred", "kg/unit")
    for field, altered in [(3, "0101.29.00"), (1, "- VN"), (4, "- - Different"), (5, "liter")]:
        modified = cells.copy()
        modified[field] = altered
        with pytest.raises(ValueError):
            eicn._checked_cells("eicn-01", 4, modified, text)


def test_merged_unit_repair_requires_exact_codes_page_and_unit():
    cells = ["7013.10.00", "- VN", "", "kg/chiếc/bộ7013.10.00", "- Glass", "kg/unit/set"]
    printed = eicn._flat("7013.10.00 - Glass kg/unit/set")
    assert eicn._checked_cells("eicn-10", 66, cells, printed)[0] == "70131000"
    with pytest.raises(ValueError):
        eicn._checked_cells("eicn-10", 68, cells, printed)
    cells[3] = "kg/chiếc/bộ7013.11.00"
    with pytest.raises(ValueError):
        eicn._checked_cells("eicn-10", 66, cells, printed)


@pytest.mark.parametrize("code,depth", [("33049990", 2), ("33051000", 1)])
def test_eicn_rejects_missing_or_unrelated_parent(code, depth):
    with pytest.raises(ValueError):
        eicn._ancestry([["3304", 0, "Example", "", "sample", 1, 1],
                        [code, depth, "Example", "kg", "sample", 1, 1]])


def test_modified_built_inputs_are_refused(tmp_path):
    for name, reader in [("eicn", eicn.read_eicn), ("origin", origin.read_origin)]:
        path = tmp_path / (name + ".json")
        path.write_bytes(b'{"index":{"84818083":{"mode":"direct"}}}')
        with pytest.raises(ValueError, match="checksum"):
            reader(path)


@pytest.fixture(scope="module")
def psrs():
    # Only page positions are synthetic here. Production verifies three native
    # tables and the manually checked English references in the complete build.
    fake_pages = {key: {ch: ("", [first]) for ch in origin.CHAPTERS}
                  for key, (first, last) in origin.TABLES.items()}
    return origin.build_rules(fake_pages, origin.pins()["annex"])


def _case(psrs, code, flags=()):
    return origin._index_entry(code, {"page": 1, "flags": list(flags)},
                               {"source": "eicn-01", "page": 4}, *psrs)


def test_annex_coverage_and_note_semantics(psrs):
    rules, chapters, headings = psrs
    assert len(rules) == 106 and len(chapters) == 96 and len(headings) == 15
    assert not (set(chapters) & {"00", "77", "98", "99"})
    assert origin.SHIFTS == {"CC": 2, "CTH": 4, "CTSH": 6}
    assert origin.CLAUSES["tolerance"]["limit_pct_exw"] == "20"
    assert origin.CLAUSES["valuation"]["comparison"] == "at_least"
    assert [n for n in chapters if rules[chapters[n]]["shift"] == "CC"] == ["09"]
    assert [n for n in chapters if rules[chapters[n]]["shift"] == "CTSH"] == [
        "15", "16", "17", "18", "20", "21", "23", "81"]
    assert [n for n in chapters if rules[chapters[n]]["qvc_pct"] == "30"] == ["71"]
    assert [n for n in chapters if rules[chapters[n]]["kind"] == "parts_check"] == [
        "84", "85", "87", "90", "94"]
    assert [n for n in chapters if rules[chapters[n]]["kind"] == "materials_wo"] == [
        "01", "02", "03", "04", "05", "06", "07", "08", "10", "12"]


@pytest.mark.parametrize("code,shift,page", [
    ("18069010", "CTSH", 42), ("33049990", "CTH", 44), ("39233020", "CTH", 44),
    ("76101090", "CTH", 47), ("84818083", "CTH", 48),
])
def test_baseline_product_rules(psrs, code, shift, page):
    item = _case(psrs, code)
    assert len(item["rule_ids"]) == 1
    rule = psrs[0][item["rule_ids"][0]]
    assert rule["shift"] == shift and rule["qvc_pct"] == "35"
    assert rule["pages"]["U-VN"] == [page]
    if code.startswith("84"):
        assert item["mode"] == "parts_check" and rule["same_heading_parts_shift"] == "CTSH"
    else:
        assert item["mode"] == "direct" and "same_heading_parts_shift" not in rule


def test_chapter_materials_and_growth_notes(psrs):
    aquatic = _case(psrs, "03011110")
    assert aquatic["flags"] == ["materials_wo", "aquatic_young"]
    primary = psrs[0][aquatic["rule_ids"][0]]
    assert primary["qvc_pct"] is None and primary["column4"] == "N/A"
    assert 9 in primary["notes"]
    cheese = _case(psrs, "04061010")
    assert cheese["rule_ids"] == ["ex0406", "ch04"] and cheese["mode"] == "description_check"
    assert psrs[0]["ex0406"]["qvc_pct"] == "35" and psrs[0]["ch04"]["qvc_pct"] is None
    coffee = _case(psrs, "09019020")
    assert coffee["rule_ids"] == ["ex0901", "ch09"]
    assert {"partial_heading", "coffee_derivatives", "plant_material"} <= set(coffee["flags"])
    assert psrs[0]["ch09"]["shift"] == "CC" and psrs[0]["ex0901"]["shift"] == "CTSH"


@pytest.mark.parametrize("code", ["08011100", "08021100"])
def test_unlabelled_fraction_stays_unresolved(psrs, code):
    line = _case(psrs, code)
    assert line["mode"] == "conflict" and "bare_percent" in line["flags"]
    assert ("divergent_scope" in line["flags"]) == code.startswith("0802")
    partial = psrs[0][line["rule_ids"][0]]
    assert partial["column4"] == "35%" and partial["qvc_pct"] is None
    assert partial["shift"] == "CTSH" and line["rule_ids"][1] == "ch08"


@pytest.mark.parametrize("code", ["71061000", "71081210", "71081300", "71101110"])
def test_metals_never_inherit_chapter_qvc(psrs, code):
    line = _case(psrs, code)
    assert line["mode"] == "process_check"
    assert line["rule_ids"] == ["metal_unwrought", "metal_semi_powder"]
    assert all(psrs[0][key]["qvc_pct"] is None for key in line["rule_ids"])
    assert psrs[0]["metal_unwrought"]["except"] == ["7106", "7108", "7110"]


def test_tariff_exclusions_remain_separate_from_product_rules(psrs):
    ckd = _case(psrs, "87021010", ["no_longer_valid"])
    assert ckd["mode"] == "parts_check"
    assert set(ckd["flags"]) == {"no_longer_valid", "parts_relation"}
    assert _case(psrs, "04072100", ["excluded"])["flags"] == ["excluded", "materials_wo"]
    assert _case(psrs, "02031100", ["base_frozen"])["flags"] == ["base_frozen", "materials_wo"]


def test_annex_validation_detects_lost_shift_and_bad_sequence():
    annex = origin.pins()["annex"]
    origin._verify_blocks({"18": ("CTSH QVC 35%", [21])}, annex)
    with pytest.raises(ValueError, match="PSR terms"):
        origin._verify_blocks({"18": ("CTH QVC 35%", [21])}, annex)
    with pytest.raises(ValueError, match="chapter sequence"):
        origin._chapter_blocks({21: "Chương 18 CTSH QVC 35% Chương 18 CTH QVC 35%"})


def test_pdf_diacritic_spacing_does_not_change_rule_terms():
    annex = origin.pins()["annex"]
    origin._verify_blocks({"01": ("Toàn b ộ động vật sống thuần túy N/A", [19])}, annex)
    with pytest.raises(ValueError):
        origin._verify_blocks({"01": ("Toàn b ộ động vật sống thuần túy QVC 35%", [19])}, annex)


def test_exception_scope_and_fraction_are_both_checked():
    annex = origin.pins()["annex"]
    fragment = "Toàn bộ thuần túy N/A ex 0801 ex 0802 Brazil hạt điều CTSH 35%"
    origin._verify_blocks({"08": (fragment, [20])}, annex)
    with pytest.raises(ValueError):
        origin._verify_blocks({"08": (fragment.replace("35%", "QVC 35%"), [20])}, annex)
    with pytest.raises(ValueError):
        origin._verify_blocks({"08": (fragment.replace("ex 0802", ""), [20])}, annex)


def test_chapter_specific_conditions_and_operative_pages(psrs):
    rules, chapters, headings = psrs
    assert rules["ch87"]["pages"]["U-VN"] == [48, 49]
    assert rules["ch59"]["pages"]["U-VN"] == [45, 46]
    assert rules["ch71"]["qvc_pct"] == "30"
    assert rules["ex7102_7104"]["shift"] == "CTSH"
    assert rules["ex7102_7104"]["qvc_pct"] == "30"
    assert rules["ex_clad_semi"]["qvc_pct"] is None
    assert _case(psrs, "71041020")["rule_ids"] == ["ex7102_7104", "ch71"]
    assert _case(psrs, "71070000")["rule_ids"] == ["ex_clad_semi", "ch71"]
    assert _case(psrs, "25151220")["flags"] == ["partial_heading", "marble_only"]
    assert headings["2515"] == ["ex2515"] and chapters["25"] == "ch25"
    assert rules["ex2515"]["pages"] == {"U-VN": [43], "fta3a": [4], "gaz24": [21], "gaz49": [21]}
