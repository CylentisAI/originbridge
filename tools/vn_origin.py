"""Build a documentary UAE → Vietnam product-rule register from pinned official editions.

This offline build links each treaty HS8 to its EICN row and candidate PSRs.
It does not classify a product, value a BOM, confirm proof or award a tariff.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from . import vn_eicn as eicn, vn_treaty as treaty
else:
    import vn_eicn as eicn
    import vn_treaty as treaty

PINS_SHA = "356228bf11b8191c32af361663fa2f0cee308d5ab50be1eaa9b7f55344c33ba2"
ORIGIN_SHA = "0b997cc7fa63bee6cd95db0035379d622482b0cf87bf4502c397b0b459b7fa51"
CHAPTERS = tuple(f"{i:02}" for i in range(1, 98) if i != 77)
TABLES = {"fta3a": (2, 11), "gaz24": (19, 27), "gaz49": (19, 27)}
REFERENCES = ("U-VN", *TABLES)
SHIFTS = {"CC": 2, "CTH": 4, "CTSH": 6}
HEADERS = "Mã HS Mô tả hàng hóa Quy tắc cụ thể mặt hàng (1) (2) (3) (4) "
SPECIAL = {
    "04": "N/A ex0406 CTH QVC 35%",
    "08": "N/A ex0801 ex0802 CTSH 35%",
    "09": "CC QVC 35% ex0901 CTSH QVC 35% ex0902 CTSH QVC 35%",
    "25": "CTH QVC 35% ex2515 CTSH QVC 35%",
    "71": "CTH QVC 30% ex7102 ex7103 ex7104 CTSH QVC 30% CTH ex7107 ex7109 ex7111",
}

# Each flag describes a review trigger. It never represents a completed check.
CAVEATS = {
    "excluded": "Appendix 2A-b prints X. No concession commitment for this line.",
    "base_frozen": "Treaty base held. Check current MFN separately under Article 2.4(3).",
    "no_longer_valid": "CKD is listed in the nomenclature but no longer effective under Annex 2A C.3(k).",
    "materials_wo": "Check wholly obtained status for the specified chapter materials. No QVC alternative.",
    "aquatic_young": "Apply Annex 3A note 9 only to qualifying cultivation from non-originating fry or larvae.",
    "plant_material": "Review Annex 3A note 10 for eligible goods grown from imported live plant material.",
    "parts_relation": "Check whether a part or accessory shares its heading with the good. Do not assume it does.",
    "partial_heading": "Confirm the goods meet the ex description in column 2 before choosing a rule.",
    "bare_percent": "Column 4 prints only 35%. No named QVC criterion is inferred.",
    "divergent_scope": "Only the English treaty spells out other nuts for ex 0802. Confirm treatment in Vietnam.",
    "coffee_derivatives": "Husks, skins and substitutes need a separate scope decision under ex 0901.",
    "marble_only": "The heading includes stone other than marble. Check the material.",
    "worked_stone": "Check the nature and degree of working on each stone.",
    "metal_form": "Confirm unwrought, semi-manufactured or powder form and actual production steps.",
    "clad_form": "Verify semi-manufactured status and the form of the clad input.",
}

# Source locators refer to the one-based PDF pages of the specified edition.
# These gates apply across the index. A documentary rule does not resolve them.
CLAUSES = {
    "direction": {
        "pages": {"fta2": [1, 2, 3], "fta2a": [1, 4, 5], "VN-Main": [1, 2, 3]},
        "where": "Articles 2.4–2.6, Annex 2A A and C, Decree 143/2026/NĐ-CP Articles 3–6",
        "rule": "Use Vietnam Appendix 2A-b for UAE goods. Check declaration date, lower applicable MFN, "
                "the current domestic instrument, import path and proof separately. Confirm classification under "
                "Vietnam’s EICN including the interpretation and chapter notes. No HS revision conversion is assumed.",
    },
    "divergence": {
        "pages": {"U-VN": [256, 257], "fta18": [1, 2], "gaz49": [16, 17]},
        "where": "Treaty Article 18.6 and Circular 24 Articles 35–36 as consolidated",
        "rule": "English prevails if the authentic treaty texts diverge. A discrepancy affecting a domestic "
                "claim still requires competent-authority review. Check later implementing guidance before filing.",
    },
    "measures": {
        "pages": {"fta2b": [1], "fta5": [1, 2, 3, 4, 5, 6]},
        "where": "Annex 2B, Articles 5.2–5.4",
        "rule": "Check import restrictions, trade remedies and active safeguards. Transitional measures may "
                "interrupt the concession. A scheduled rate gives no clearance on those matters.",
    },
    "routes": {
        "pages": {"U-VN": [23, 24, 25], "gaz49": [4, 5, 6]},
        "where": "Treaty Articles 3.2–3.4 and Circular Articles 5–7",
        "rule": "Separate wholly obtained, production exclusively from originating materials, and sufficient "
                "working routes. Under the last route the applicable PSR overrides the general rule.",
    },
    "annex": {
        "pages": {"U-VN": [39, 40, 41], "fta3a": [1, 2], "gaz24": [17, 18], "gaz49": [18, 19]},
        "where": "Annex 3A and Circular Appendix I notes 1–10",
        "rule": "Columns 3 and 4 are alternatives when specified. Apply a shift to every non-originating input. "
                "An excepted input must originate. The ex prefix limits coverage to described products.",
    },
    "valuation": {
        "pages": {"U-VN": [25], "gaz49": [5, 6]},
        "where": "Article 3.4(3) and Circular Article 7(1)",
        "rule": "Use the last producer’s ex-works price including materials net of refundable internal tax. "
                "VNM uses import customs value including freight and insurance to port, or the first ascertainable "
                "export-country price if unavailable and unverifiable. Strip supplier-to-producer transport, "
                "insurance, packing and other delivery costs from domestic purchases of non-originating inputs.",
        "qvc": "100 * (EXW - VNM) / EXW",
        "comparison": "at_least",
    },
    "inputs": {
        "pages": {"U-VN": [26], "gaz49": [6]},
        "where": "Articles 3.5–3.6 and Circular Articles 8–9",
        "rule": "Avoid counting non-originating inputs again inside qualifying originating intermediates. "
                "Verify bilateral cumulation. Simple work alone preserves the original party’s origin.",
    },
    "tolerance": {
        "pages": {"U-VN": [26], "gaz49": [6, 7]},
        "where": "Article 3.7 and Circular Article 10",
        "rule": "For a failed tariff shift, add only non-originating materials that miss the shift. "
                "Their total must be at most 20% of EXW. Keep them in VNM for any QVC test. "
                "Do not extend this to wholly obtained or specific process requirements.",
        "limit_pct_exw": "20",
    },
    "production": {
        "pages": {"U-VN": [26, 27], "gaz49": [7]},
        "where": "Article 3.8 and Circular Article 11",
        "rule": "Check the complete production record. Listed insufficient operations alone or in combination "
                "cannot establish origin, even when numeric tests pass. Review simple mixing, assembly, "
                "bottling, labelling and repacking against the actual work and skills required.",
    },
    "components": {
        "pages": {"U-VN": [28, 29], "gaz49": [8, 9]},
        "where": "Articles 3.9–3.15 and Circular Articles 12–18",
        "rule": "Distinguish neutral elements, standard accessories, retail packaging, transport packaging, "
                "the classification unit, fungible materials and sets. Standard accessories classified and "
                "invoiced together in customary amounts and Rule 5 retail packaging receive distinct shift "
                "and QVC treatment. The 20% EXW test for sets is separate from shift tolerance.",
    },
    "territory": {
        "pages": {"U-VN": [30, 31], "gaz49": [9, 10, 14]},
        "where": "Articles 3.16–3.19 and Circular Articles 19–21, 31",
        "rule": "Check territorial continuity, including any reimport. For transit through non-parties, "
                "require customs control, permitted handling and transport evidence. Free-zone production "
                "also needs qualifying processing and proof. Check non-party invoicing declarations.",
    },
    "proof": {
        "pages": {"U-VN": [31, 32, 33, 34], "gaz49": [10, 11, 12, 13, 28, 29, 30, 31, 32, 33]},
        "where": "Articles 3.20–3.25, Circular Articles 22(1), 22(3), 23–26 and Appendices II–IV",
        "rule": "For UAE goods imported into Vietnam, verify an authorised certificate, an approved UAE exporter "
                "declaration, or the specified any-exporter declaration for originating consignments up to USD 500 "
                "subject to the anti-splitting condition. Verify English proof, the one-year presentation period, "
                "electronic authenticity if used, and any retrospective issue conditions.",
    },
    "verification": {
        "pages": {"U-VN": [34, 35, 36, 37], "gaz49": [13, 14, 15, 16]},
        "where": "Articles 3.26–3.33 and Circular Articles 27–34",
        "rule": "Check discrepancies, retrospective verification and any denial. Retain supporting documents "
                "for at least five years, starting from issue or import according to role, and longer if required.",
    },
    "amendment": {
        "pages": {"gaz24": [1], "gaz49": [1, 4, 16, 17], "gaz77": [1, 16]},
        "where": "Circular 24, Circular 26 Article 20, consolidations 49 and 77",
        "rule": "The amendment concerns Vietnam’s certificate issuers in Article 4(2). This is distinct from "
                "proof for UAE goods entering Vietnam. The Appendix I rules were cross-checked across editions.",
    },
}


def pins() -> dict:
    data = json.loads(eicn.PINS.read_bytes())
    treaty.require(sha256(treaty.encoded(data)).hexdigest() == PINS_SHA, "Annex 3A transcription")
    return data


def _chapter_blocks(pages: dict[int, str]) -> dict:
    """Separate the chapter rows, retaining page spans at every page turn.

    The various editions break the HS table in different places. The second
    chapter reference in a wholly-obtained criterion belongs to the same row.
    """
    numbers = list(pages)
    offsets = []
    body = ""
    for page in numbers:
        text = " ".join(pages[page].split())
        text = re.sub(r"^(?:CÔNG BÁO/Số \d+/Ngày [0-9-]+ \d+ |3A-\d+ )", "", text)
        offsets.append(len(body))
        body += text.split(HEADERS)[-1] + " "
    matches = list(re.finditer(r"(?<!thuộc )Chương ([0-9]+)\b", body))
    treaty.require(tuple(m[1].zfill(2) for m in matches) == CHAPTERS, "Appendix I chapter sequence")
    blocks = {}
    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        first = bisect_right(offsets, start) - 1
        last = bisect_right(offsets, end - 1)
        blocks[CHAPTERS[i]] = (body[start:end], numbers[first:last])
    return blocks


def _verify_blocks(blocks: dict, annex: dict) -> None:
    """Compare each Vietnamese edition with the reviewed English rows.

    The order in which a PDF paints columns varies. Validate the multiset of
    terms within each chapter block plus the operative phrases for exceptions.
    Never convert an unlabelled percentage into a QVC term.
    """
    phrases = {
        "04": ("Phô mai",),
        "08": ("Brazil", "hạt điều"),
        "09": ("Cà phê", "Chè."),
        "25": ("Marbles",),
        "71": ("điện phân", "nhiệt phân", "nung chảy", "tinh luyện",
               "Sản xuất từ kim loại quý chưa gia công", "Sản xuất từ kim loại được dát phủ kim loại quý"),
    }
    for chapter, (body, pages) in blocks.items():
        required = list(phrases.get(chapter, ()))
        if chapter in annex["wholly_obtained"]:
            required.extend(("Toàn bộ", "thuần túy"))
            expected = "N/A"
        elif chapter in annex["same_heading_parts"]:
            required.extend(("cùng một nhóm", "bộ phận hoặc phụ kiện", "CTSH thay vì CTH"))
            expected = "CTH CTSH CTH QVC 35%"
        else:
            expected = "CTSH QVC 35%" if chapter in annex["subheading_shift"] else "CTH QVC 35%"
        expected = SPECIAL.get(chapter, expected)
        actual = re.findall(r"\b(?:CTSH|CTH|QVC|CC|N/A|ex [0-9]+)|\d+%", body)
        # Some PDF readers split diacritics into a separate word. Compare
        # normalized Vietnamese phrases while keeping rule tokens literal.
        compact = eicn._flat(body)
        treaty.require(Counter(x.replace(" ", "") for x in actual) == Counter(expected.split())
                       and all(eicn._flat(term) in compact for term in required), (chapter, pages, "PSR terms"))


def verify_sources(evidence: Path, manifest: dict) -> dict:
    """Recheck the PDF editions and rebuild locators from the three native tables."""
    tables = {}
    for key, info in manifest["sources"].items():
        path = evidence / (key + ".pdf")
        if key in ("U-VN", "VN-Main", "VN-Cons") and not path.exists():
            path = evidence.parent / path.name
        treaty.require(path.stat().st_size == info["bytes"], (key, "size"))
        document = treaty.checked_pdf(path, info["sha256"], info["pages"])
        if key in TABLES:
            lo, hi = TABLES[key]
            tables[key] = _chapter_blocks({p: document.pages[p - 1].extract_text() for p in range(lo, hi + 1)})
            _verify_blocks(tables[key], manifest["annex"])
    treaty.require(set(tables) == set(TABLES), "all three native rule tables")
    return tables


def _chapter_pages(chapter: str, tables: dict, annex: dict) -> dict:
    first = next(p for lo, hi, p in annex["english_pages"] if lo <= int(chapter) <= hi)
    refs = {"U-VN": [first]}
    if chapter in annex["english_continued"]:
        refs["U-VN"].append(annex["english_continued"][chapter])
    for source in TABLES:
        pages = tables[source][chapter][1]
        # For these chapters only a special row continues on the next page.
        refs[source] = pages[:1] if chapter in ("04", "25", "71") else list(pages)
    return refs


def _shift_text(shift: str) -> str:
    return f"Every non-originating material must change tariff classification at {SHIFTS[shift]} digits."


def _chapter_rule(chapter: str, tables: dict, annex: dict) -> dict:
    wo = chapter in annex["wholly_obtained"]
    parts = chapter in annex["same_heading_parts"]
    rule = {
        "chapter": chapter,
        "scope": "chapter",
        "pages": _chapter_pages(chapter, tables, annex),
        "notes": [1, 2, 3, 4, 5, 6, 7, 8],
    }
    if chapter == "03":
        rule["notes"].append(9)
    if 6 <= int(chapter) <= 14:
        rule["notes"].append(10)
    if wo:
        subjects = "Live animals" if chapter == "01" else f"All materials of Chapter {chapter} used"
        rule.update(kind="materials_wo", primary=subjects + " must be wholly obtained.",
                    shift=None, qvc_pct=None, column4="N/A")
    else:
        shift = ("CC" if chapter in annex["chapter_shift"]
                 else "CTSH" if chapter in annex["subheading_shift"] else "CTH")
        minimum = "30" if chapter in annex["alternatives_30"] else "35"
        rule.update(kind="parts_check" if parts else "direct",
                    primary=_shift_text(shift), shift=shift, qvc_pct=minimum, column4="QVC " + minimum + "%")
        if parts:
            rule["same_heading_parts_shift"] = "CTSH"
            rule["primary"] = "CTH. Apply CTSH instead where goods and their parts or accessories share a heading."
    return rule


def _specific_rule(row: list) -> dict:
    name, headings, scope, description, shift, alt, locators = row
    pages = {src: p if isinstance(p, list) else [p] for src, p in zip(REFERENCES, locators, strict=True)}
    rule = {
        "chapter": headings[0][:2],
        "headings": headings,
        "scope": scope,
        "description": description,
        "kind": "description_check" if scope == "ex" else "process_check",
        "shift": shift,
        "qvc_pct": alt if alt in ("30", "35") else None,
        "column4": "35%" if alt == "unlabelled" else "QVC " + alt + "%" if alt else None,
        "pages": pages,
        "notes": [1, 2, 3, 4, 5, 6, 7, 8],
    }
    if name == "metal_unwrought":
        rule["except"] = headings
        rule["primary"] = (
            "CTH except from 7106, 7108 and 7110, or the specified separation, fusion, alloying "
            "or purification path. Confirm permitted materials and exact process against the original text."
        )
        rule["process_review"] = [
            "Electrolytic, thermal or chemical separation of the listed precious metals",
            "Fusion or alloying of the listed precious metals with each other or with base metals",
            "Purification",
        ]
    elif name == "metal_semi_powder":
        rule["primary"] = "Production from unwrought precious metal is required."
    elif name == "ex_clad_semi":
        rule["primary"] = "Production from unwrought metal clad with precious metal is required."
    else:
        rule["primary"] = _shift_text(shift)
    if alt == "unlabelled":
        rule["kind"] = "conflict"
    if 6 <= int(rule["chapter"]) <= 14:
        rule["notes"].append(10)
    return rule


def build_rules(tables: dict, annex: dict):
    rules = {}
    chapters = {}
    headings = defaultdict(list)
    for chapter in CHAPTERS:
        key = "ch" + chapter
        rules[key] = _chapter_rule(chapter, tables, annex)
        chapters[chapter] = key
    for row in annex["exceptions"]:
        key = row[0]
        treaty.require(key not in rules, (key, "duplicate PSR"))
        rules[key] = _specific_rule(row)
        for heading in row[1]:
            headings[heading].append(key)
    treaty.require(len(rules) == 106 and len(headings) == 15, "Annex 3A special rows")
    return rules, chapters, dict(headings)


def _index_entry(code: str, row: dict, label: dict, rules: dict, chapters: dict, headings: dict) -> dict:
    chapter, heading = code[:2], code[:4]
    default = chapters[chapter]
    candidates = headings.get(heading, [])
    flags = row["flags"].copy()
    if candidates:
        first = rules[candidates[0]]
        mode = first["kind"]
        if first["scope"] == "ex":
            # Only the portion described in column 2 is covered. The chapter
            # default is a fallback if the good falls outside that description.
            candidates = candidates + [default]
            flags.append("partial_heading")
        else:
            # The two forms of precious metal are not ex entries. Do not add
            # the chapter's 30% test as an alternative to these process rules.
            flags.append("metal_form")
        if heading in ("0801", "0802"):
            flags.append("bare_percent")
        if heading == "0802":
            flags.append("divergent_scope")
        if code.startswith("090190"):
            flags.append("coffee_derivatives")
        if heading == "2515":
            flags.append("marble_only")
        if heading in ("7102", "7103", "7104"):
            flags.append("worked_stone")
        if heading in ("7107", "7109", "7111"):
            flags.append("clad_form")
    else:
        candidates = [default]
        mode = rules[default]["kind"]
    if default in candidates and rules[default]["kind"] == "materials_wo":
        flags.append("materials_wo")
    if mode == "parts_check":
        flags.append("parts_relation")
    if chapter == "03":
        flags.append("aquatic_young")
    if 6 <= int(chapter) <= 14:
        flags.append("plant_material")
    treaty.require(all(key in CAVEATS for key in flags), (code, "caveat"))
    return {
        "mode": mode,
        "rule_ids": candidates,
        "flags": flags,
        "treaty_page": row["page"],
        "eicn": [label["source"], label["page"]],
    }


def _links_complete(items: dict, sources: dict) -> None:
    for key, item in items.items():
        for ref, pages in item["pages"].items():
            treaty.require(ref in sources and pages and pages == sorted(set(pages))
                           and all(1 <= p <= sources[ref]["pages"] for p in pages),
                           (key, ref, "page references"))


def build(evidence: Path) -> dict:
    manifest = pins()
    tables = verify_sources(evidence, manifest)
    tariff = treaty.read_treaty(evidence / "treaty.json")
    labels = eicn.read_eicn(evidence / "eicn.json")
    treaty.require(list(tariff) == list(labels), "HS8 crosswalk")
    rules, chapters, headings = build_rules(tables, manifest["annex"])
    _links_complete(rules, manifest["sources"])
    _links_complete(CLAUSES, manifest["sources"])
    index = {c: _index_entry(c, row, labels[c], rules, chapters, headings) for c, row in tariff.items()}
    treaty.require({r for item in index.values() for r in item["rule_ids"]} == set(rules), "unlinked PSRs")
    return {
        "version": 1,
        "as_of": manifest["as_of"],
        "direction": "AE-VN",
        "nomenclature": "Vietnam EICN 8 digits, HS 2022",
        "scope": "Product-rule candidates only. No classification, shipment approval or applied-rate verdict.",
        "inputs": {"treaty.json": treaty.TREATY_SHA, "eicn.json": eicn.EICN_SHA,
                   "vn-origin-pins.json (canonical JSON)": PINS_SHA},
        "sources": manifest["sources"],
        "clauses": CLAUSES,
        "caveats": CAVEATS,
        "shift_digits": SHIFTS,
        "calendar": {
            "treaty_year_starts": [d.isoformat() for d in treaty.STARTS],
            "treaty_base_mfn_as_of": "2023-07-15",
            "decree_143": {
                "effective": "2026-05-05",
                "first_declaration": "2026-02-03",
                "last_declaration": "2027-12-31",
                "transition": "Check Article 6(2) for prior declarations and overpayment treatment.",
            },
        },
        "rules": rules,
        "chapter_rules": chapters,
        "heading_rules": headings,
        "index": index,
        "coverage": {
            "codes": len(index),
            "chapters": len(chapters),
            "special_headings": len(headings),
            "rule_entries": len(rules),
            "modes": dict(Counter(x["mode"] for x in index.values())),
            "caveats": dict(Counter(f for x in index.values() for f in x["flags"])),
        },
    }


def read_origin(path: Path) -> dict:
    raw = path.read_bytes()
    treaty.require(sha256(raw).hexdigest() == ORIGIN_SHA, "origin input checksum")
    return json.loads(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True, help="Folder with official PDFs and both inputs")
    parser.add_argument("--output", type=Path, help="Optional origin.json destination")
    options = parser.parse_args()
    register = build(options.evidence)
    payload = treaty.encoded(register)
    treaty.require(sha256(payload).hexdigest() == ORIGIN_SHA, "origin output checksum")
    if options.output:
        treaty.require(options.output.suffix == ".json", "expected JSON output path")
        options.output.write_bytes(payload)
    print(json.dumps({"sha256": ORIGIN_SHA, **register["coverage"]}, sort_keys=True))


if __name__ == "__main__":
    main()
