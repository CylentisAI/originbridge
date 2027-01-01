"""Independent controls on both publications. None of these rows authorises a duty."""
from collections import Counter
from datetime import date
import re

import pytest

from cepa import jordan_gazette as jo, national_data as db
from tools import build_jo_gazette as compiler


CHECK = date(2026, 12, 29)

# UAE PDF page, Jordan PDF page, physical row below header, printed MFN, current observations.
CONTROL = {
    "0901210000": (26, 141, 15, "0.05", 2),
    "1806900000": (33, 148, 14, "0.15", 2),
    "3304100000": (57, 176, 2, "0.05", 2),
    "3304200000": (57, 176, 3, "0.05", 2),
    "3304300000": (57, 176, 4, "0.05", 4),
    "3304910000": (57, 176, 5, "0.05", 5),
    "3304990000": (57, 176, 6, "0.05", 5),
    "3923303000": (66, 186, 5, "0", 1),
    "3923309000": (66, 186, 6, "0.05", 1),
    "7610100000": (110, 236, 13, "0.05", 1),
    "8481801000": (128, 256, 38, "0", 1),
    "8481802000": (128, 256, 39, "0", 1),
    "8481804000": (128, 256, 40, "0", 1),
    "8481807000": (128, 256, 41, "0", 1),
    "8481809000": (128, 256, 42, "0.05", 2),
}
NO_NUMBER = {"84818010000", "84818020000", "84818070000"}


def bilingual(pair):
    assert len(pair) == 2 and all(isinstance(x, str) and x.strip() for x in pair)
    assert re.search("[A-Za-z]", pair[0]) and re.search("[أ-ي]", pair[1])


def held(code, day=CHECK):
    t = jo.detail(code, day)
    assert t and t["apply_rate"] is False and t["selected_code"] is None and t["crosswalk"] is False
    assert all(d["apply_rate"] is False and d["effective_on"] is None for d in t["displays"])
    assert t["rule"] is None or t["rule"]["eligibility_determined"] is False
    return t


def test_complete_physical_sequence_and_titles():
    coverage = jo.coverage()
    assert coverage["items"] == 6997 and coverage["description_continuations"] == 8
    assert coverage["ten_digit_items"] == 6996 and coverage["unique_ten_digit_items"] == 6995
    assert coverage["rules"] == dict(product=2296, partial=61, chemical=1248, general=3387, held=5)
    assert coverage["agreement_views"] == 31 and coverage["missing_indicators"] == 3
    uae = Counter()
    gazette = set()
    mixed_units = Counter()
    for code, page, base, _, series, _ in db._rows("JO"):
        t = held(code)
        (line,) = [x for x in t["lines"] if x["uae_page"] == page]
        assert (line["mfn"], line["gafta"]) == (base, series[0])
        assert line["page"] == line["printed_page"] + 2
        assert line["source"]["page"] == line["page"]
        assert line["source"]["url"].endswith(f'#page={line["page"]}')
        assert jo.label(code, page) == line["label_ar"]
        assert re.search("[أ-ي]", line["label_ar"]) and len(line["label_ar"]) <= 158
        assert line["label_ar"].count("(") == line["label_ar"].count(")")
        assert "،،" not in line["label_ar"]
        assert jo.label(code, 0) is None
        uae[page] += 1
        gazette.add((line["page"], line["row"]))
        mixed_units["continued"] += int(line["continued"])
        mixed_units["litre"] += int(base.endswith(" JD/Liter") and line["gafta"].endswith(" JD/Liter"))
        mixed_units["percent"] += int(base.endswith("%"))
        if rule := t["rule"]:
            for field in ("summary", "safeguards"):
                bilingual(rule[field])
            for a in rule["alternatives"]:
                bilingual(a["label"])
    uae[102] += 1
    assert [uae[n] for n in range(15, 156)] == db.JO_VISUAL["row_counts"]
    assert len(gazette) == 6996 and {p for p, _ in gazette} == set(range(127, 288))
    assert mixed_units == dict(continued=8, litre=36, percent=2)


def test_public_receipts_are_page_addressable_and_detached():
    refs = jo.references()
    assert all(isinstance(x["pages"], list) and isinstance(x["pages"][1], int) for x in refs)
    assert any(
        x["pages"] == [1, 807]
        and x["sha256"] == "2a01ea7d63e982393482fc1f954580bbdb24a6f47df3c83f3d67a2c034f84a71"
        for x in refs
    )
    refs[0]["pages"].clear()
    assert all(x["pages"] for x in jo.references())
    t = held("0901210000")
    for x in [*t["sources"], *t["rule"]["sources"]]:
        assert set(x) == {"url", "title", "page", "sha256"}
        assert x["url"].startswith("https://")
        assert re.fullmatch(r"[a-f0-9]{64}", x["sha256"])
        if x["page"]:
            assert x["url"].endswith(f'#page={x["page"]}')
    t["lines"][0]["source"]["title"] = "changed"
    t["rule"]["alternatives"][0]["label"][0] = "changed"
    t["displays"][0]["arab"] = "changed"
    assert "changed" not in str(held("0901210000"))


@pytest.mark.parametrize("code", CONTROL)
def test_all_checked_rows_retain_scope_codes_and_value_basis(code):
    page, pdf, row, base, n = CONTROL[code]
    t = held(code)
    (line,) = t["lines"]
    assert (line["uae_page"], line["page"], line["row"], line["mfn"], line["gafta"]) == (
        page,
        pdf,
        row,
        base,
        "0",
    )
    assert len(t["displays"]) == n
    assert {d["code"] for d in t["displays"]} == {r["code"] for r in db.JORDAN[code]}
    product = code.startswith(("0901", "8481"))
    rule = t["rule"]
    shift, cap, *rest = rule["alternatives"]
    assert shift["ctc"] == ("CTSH" if product else "CTH")
    assert shift["materials"] == "non_originating"
    assert cap["percent"] == 65 and cap["basis"] == "EXW"
    assert cap["materials"] == ("all" if product else "non_originating")
    assert rule["shift_tolerance_percent"] == 15
    if code.startswith(("3304", "3923")):
        assert {a["process"] for a in rest} == {"reaction", "purification", "particle_size"}
        assert "blending" in rule["summary"][0] and "المزج" in rule["summary"][1]
    else:
        assert not rest
    for observation in t["displays"]:
        current = held(observation["code"])
        assert current["lines"] == [] and current["rule"] is None and current["displays"] == [observation]
        assert (
            observation["arab"]
            == observation["emirati"]
            == (None if observation["code"] in NO_NUMBER else "0%")
        )
        assert observation["source"]["sha256"] == observation["sha256"]
        assert observation["checked"].startswith("2026-12-29")
        bilingual(jo.guidance(current))
        if observation["code"] in NO_NUMBER:
            assert "percent sign" in jo.guidance(current)[0]


def test_duplicate_order_and_short_item_are_preserved_and_never_normalised():
    fish = held("0303570000")
    assert fish["rule"] is None
    assert [(x["uae_page"], x["page"]) for x in fish["lines"]] == [(18, 131), (19, 132)]
    assert "سيف" in jo.label("0303570000", 18) and "الشفنين" in jo.label("0303570000", 19)
    for code in ["2102209000", "8441590000", "721310000"]:
        assert held(code)["rule"] is None
    (line,) = held("721310000")["lines"]
    assert (line["page"], line["row"], line["mfn"], line["gafta"]) == (226, 32, "25%", "0")
    assert line["code"] == "721310000"
    for invalid in ("72131000000", "09012100000", "090121", "0901210", "09012100000 ", "", "٠٩٠١٢١٠٠٠٠"):
        assert jo.detail(invalid, CHECK) is None


def test_caption_preserves_the_source_gaps_and_arabic_ligatures():
    assert jo.label("1806900000", 33) == "غيرها"
    assert held("1806900000")["lines"][0]["context_only"]
    assert "لا يزيد" in held("0902100000")["lines"][0]["label_ar"]
    assert "للاستخدامات" in jo.label("8481802000", 128)
    assert "لاستخداماتها الخاصة" in jo.label("8481807000", 128)
    assert held("0302130000")["lines"][0]["label_ar"].startswith("سالمون المحيط")
    assert "هواء تدار" in held("8414200000")["lines"][0]["label_ar"]
    assert "كرافت، مجعد أو" in held("4808400000")["lines"][0]["label_ar"]
    long = held("0304510000")["lines"][0]
    assert long["excerpt"] and long["label_ar"].endswith("…")


def rule_for(prefix):
    code = next(x for x in jo._index() if x.startswith(prefix))
    return held(code)["rule"]


@pytest.mark.parametrize(
    "h",
    [
        "0403",
        "0405",
        "0406",
        "0910",
        "1208",
        "7102",
        "7103",
        "7104",
        "7106",
        "7108",
        "7110",
        "7107",
        "7109",
        "7111",
    ],
)
def test_partial_rules_cannot_become_whole_heading_tests(h):
    rule = rule_for(h)
    assert rule["partial"] and rule["kind"] == "partial" and rule["scope"] == h
    (value,) = [a for a in rule["alternatives"] if a["kind"] == "value"]
    assert value["percent"] == (70 if h.startswith("71") else 65) and value["materials"] == "all"


def test_chapter_exceptions_and_process_scopes():
    for chapter in (
        "01",
        "02",
        "03",
        "0401",
        "05",
        "06",
        "07",
        "08",
        "0904",
        "10",
        "1201",
        "14",
        "1510",
        "2401",
    ):
        rule = rule_for(chapter)
        assert [a["kind"] for a in rule["alternatives"]] == ["wholly_obtained"]
        assert rule["shift_tolerance_percent"] is None
    for prefix, shift, cap in (
        ("0902", "CTSH", 65),
        ("1507", "CTSH", None),
        ("1508", "CTSH", None),
        ("1509", "CC", None),
        ("1515", "CTSH", 65),
        ("1701", "CTSH", 65),
        ("61", "CC", 65),
        ("62", "CC", 65),
        ("81", "CTSH", 65),
        ("84", "CTSH", 65),
        ("85", "CTSH", 65),
        ("8709", "CTSH", 65),
        ("8716", "CTSH", 65),
        ("94", "CTSH", 65),
    ):
        a, *b = rule_for(prefix)["alternatives"]
        assert a["ctc"] == shift and [r["percent"] for r in b] == ([cap] if cap else [])
    for h in ("30", "31", "3302", "3506", "3507", "3707", "350220"):
        assert "blending" in [a.get("process") for a in rule_for(h)["alternatives"]]
    for h in ("28", "32", "3304", "34", "3501", "36", "38", "39"):
        options = {a.get("process") for a in rule_for(h)["alternatives"]}
        assert "blending" not in options and "reaction" in options
        assert ("isomer_separation" in options) == (h in ["28", "32", "3501"])
        assert ("reference_material" in options) == (h in ["28", "32", "3501", "38"])
        assert ("purification" in options) == (h != "36")
        assert ("particle_size" in options) == (h in ["3304", "39"])


@pytest.mark.parametrize(
    ("when", "timing"),
    [
        ("2025-05-14", "before_entry"),
        ("2025-05-15", "implementation_gap"),
        ("2025-07-12", "implementation_gap"),
        ("2025-07-13", "observed"),
        ("2026-12-29", "observed"),
        ("2026-12-30", "future_review"),
    ],
)
def test_filing_is_not_backdated_or_priced(when, timing):
    t = held("0901210000", date.fromisoformat(when))
    a = t["claim"]
    assert a["timing"] == timing and a["portal_start"] == "2025-07-13" and a["entry"] == "2025-05-15"
    assert a["field"] == 36 and a["code_ar"] == "الإمارات2" and a["circular_ar"] == "الإمارات 2"
    assert a["record_years_min"] == 3 and a["record_start"] == dict(
        producer="issue", exporter="issue", importer="import", issuer="issue"
    )
    for value in (a["summary"], a["proof"], a["zones"], jo.guidance(t)):
        bilingual(value)
    if timing in ("before_entry", "implementation_gap"):
        assert "field 36" not in a["summary"][0]
        assert jo.guidance(t) == tuple(a["summary"])
    if timing == "observed":
        assert "forfeits" in a["summary"][0] and "GAFTA" in jo.guidance(t)[0]


@pytest.mark.parametrize(
    "column,wrong", [(0, "0101120000"), (2, 11), (3, 141), (4, 15), (5, "0"), (6, "1"), (7, "wrong label")]
)
def test_changed_cells_and_directions_are_rejected(column, wrong):
    raw = db.checked(jo.FILES[1], db.MANIFEST["checks"][jo.FILES[1]])
    raw[0][column] = wrong
    with pytest.raises(RuntimeError):
        jo._validate(raw)


def test_compiler_pins_scope_and_rejects_conversions():
    baseline = compiler.references()
    assert len(baseline) == 6997 and compiler.digest(compiler.packed(baseline)) == compiler.UAE_CELLS
    assert compiler.reconcile(baseline, baseline) == []
    altered = list(baseline)
    i = next(j for j, r in enumerate(altered) if r[2] == "721310000")
    p, r, key, _, g = altered[i]
    altered[i] = (p, r, key + "0", "0.25", g)
    assert compiler.reconcile(baseline, altered) == [(i + 1, baseline[i], altered[i])]
    with pytest.raises(ValueError):
        compiler.reconcile(baseline, altered[:-1])
