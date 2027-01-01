"""Rebuild the Malaysia supplement offline from hash-pinned public PDFs.

Use PyMuPDF 1.27.2.3. The existing MY index remains authoritative for its
original CEPA cells. This builder independently reads every cell, checks
that index, and retains the full wording of otherwise nonnumeric terms.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

import pymupdf


DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
INDEX_PIN = "7bf7f92d7a8e4cbbc20e892ac570ef963085e31c1c98eddb854721fda80d4662"
SOURCES = {
    "cepa": (
        "research/MY.pdf",
        "Malaysia Customs · P.U. (A) 238/2025 · First and Second Schedules",
        "https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perjanjian/PUA238_2025_perintah_duti_kastam_barang_di_bawah_perjanjian_perkongsian_ekonomi_komprehensifmalaysia_emiriah_arab_bersatu.pdf",
        "e8d06dba93e7edde5d878f2130fe4971d139097ffac1901ac60ba1b0ef7c2df2", 1401,
    ),
    "treaty": (
        "research/U-MY.pdf",
        "UAE Ministry · MY–UAE CEPA · Article 2.4 and Annex 7A",
        "https://www.trade.gov.ae/documents/d/guest/uae_malaysia_cepa_eng",
        "661cfd5b3d8d98865d4ff37151f8ffdafa84bcbcd1749fe16c9879a6adfefda0", 358,
    ),
    "entry": (
        "research/commerce/MY-entry.pdf",
        "MITI · MY–UAE CEPA commencement",
        "https://www.miti.gov.my/miti/resources/Preferential%20Certificate%20of%20Origin/Announcement/Notice_MY_UAE_CEPA_2025.pdf",
        "3011c6451eb24ca00f09fc0be0d5b630a48b091b08169b6228840a188d8ea4e2", 1,
    ),
    "commence": (
        "research/commerce/MY-PUA321.pdf",
        "Malaysia · P.U. (A) 321/2025 · corrected commencement",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputp/3052128/P.U.%20%28A%29%20321_2025.pdf",
        "0697d99bde638296c0ae84294c541049b7d4967ccb84b98233c1356716dd08cf", 3,
    ),
    "links": (
        "research/commerce/MY-PUA430.pdf",
        "Malaysia · P.U. (A) 430/2025 · classification and valuation",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputp/3254036/PUA%20430_2025.pdf",
        "95380f3b6dba53a29d46f7a13c246017963e48380995dbff1c45e7dc6bba04e7", 5,
    ),
    "old": (
        "partner-my/publication/2022-114.pdf",
        "Malaysia · P.U. (A) 114/2022 · ordinary tariff and Appendix B",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputp/1729676/P.U.%20(A)%20114_2022%20(DUTI%20KASTAM).pdf",
        "6610b843ae049fd05414a31902429937b6f6269c89b2fd6a87fc58242d25afb0", 1406,
    ),
    "zero": (
        "partner-my/PUA216.pdf",
        "Malaysia · P.U. (A) 216/2022 · First Schedule changes",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputp/1735781/PUA216.pdf",
        "0763643259076a52e01594a924541b39ed581b5d7ebfb84f399e19ad3ad0608a", 5,
    ),
    "replace": (
        "partner-my/PUA136.pdf",
        "Malaysia · P.U. (A) 136/2023 · Chapters 24 and 38",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputp/1813188/PUA136.pdf",
        "0279b13a9cf178f09308ce1af8e34277f33e84d0dc765d0ea080cebbce2c0dff", 5,
    ),
    "new": (
        "partner-my/PUA384.pdf",
        "Malaysia Customs · P.U. (A) 384/2025 · ordinary tariff and Appendix B",
        "https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perintah/PUA_384.pdf",
        "e51c740cf95290cb71cd473596adc21ef159d1aa4f2a0282c73b4b3815beea99", 1466,
    ),
    "silver": (
        "partner-my/PUA350.pdf",
        "Malaysia · P.U. (A) 350/2026 · ordinary duty on 7115.90.10 00",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputp/3742995/PUA%20350_2026.pdf",
        "b3b7641554ac41eeee2f6e8a142915c31afe98b30794076a025385f703ad49e0", 3,
    ),
    "read": (
        "partner-my/act388-latest.pdf",
        "Malaysia · Act 388 · interpretation of cross-references, section 35",
        "https://lom.agc.gov.my/ilims/upload/portal/akta/outputaktap/16312_BI/Act%20388%20%28Muktamad%29.pdf",
        "e84fa9d767ebb9ca4e327a54e0a287a24577c446be4f940b6f70d75f9d45b9aa", 94,
    ),
}

# The interval is inclusive and concerns the ordinary tariff comparison
# only. It does not cap the eight CEPA schedule columns.
EDITIONS = [
    ("2025-10-01", "2025-10-31", "old"),
    ("2025-11-01", "2025-12-15", "transition"),
    ("2025-12-16", "2025-12-31", "new"),
    ("2026-01-01", "2026-10-31", "new"),
    ("2026-11-01", "2026-12-29", "amended"),
]
ORDINARY_ONLY = {"0102909000", "7217909000"} | {f"98000000{n}0" for n in range(1, 9)}
MIXED = {
    "0401109000", "0401402000", "0803901000", "0803903000", "0804300000", "0804501000",
    "0804502100", "0804502200", "0804503000", "0807200000", "4808902000", "8414804200",
}


def require(test, message):
    if not test:
        raise ValueError(message)


def sha(block):
    return sha256(block).hexdigest()


def render(data, pretty=False):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       indent=2 if pretty else None, separators=None if pretty else (",", ":")) + "\n").encode()


def digits(s):
    return re.sub(r"[^0-9]", "", s)


def compact(s):
    return re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", s)).lower()


def line(pdf, page):
    return " ".join(pdf[page - 1].get_text().split())


def files(stack, evidence):
    docs, sources = {}, {}
    for key, (rel, title, url, pin, count) in SOURCES.items():
        path = evidence / rel
        require(sha(path.read_bytes()) == pin, f"{rel} hash differs")
        pdf = docs[key] = stack.enter_context(pymupdf.open(path))
        require(len(pdf) == count, f"{rel} pagination differs")
        sources[key] = dict(file=path.name, title=title, url=url, sha256=pin,
                            pages=[1, count], retrieved="2026-12-29")
    return docs, sources


def verify(d):
    # Paragraphs 3(1) and (2) establish direction. The two CEPA amendments
    # govern different dates. The ordinary amendment changes column (5).
    markers = (
        ("cepa", 4, "originating from United Arab Emirates", "column (5) of the Second Schedule"),
        ("cepa", 5, "N.O.", "full rate"),
        ("cepa", 8, "35% of the Ex-Works value", "Annex A"),
        ("cepa", 9, "20% of the Ex-Works price", "freight, insurance, packing costs"),
        ("cepa", 23, "CTH or QVC (35%)", "1 January 2022"),
        ("entry", 1, "1 October 2025"),
        ("commence", 3, "1 September 2025", "1 October 2025"),
        ("links", 4, "16 December 2025", "384/2025"),
        ("links", 5, "507/1999", "Customs Duties Order 2025"),
        ("old", 7, "1 June 2022", "column (5)"),
        ("zero", 4, "1 July 2022", "column (5)"),
        ("replace", 4, "1 May 2023", "2404.19.20 00", "3824.99.99 10 and 3824.99.99 90"),
        ("replace", 5, "3824.99.99 00", "kg 0% 0%"),
        ("new", 4, "1 November 2025", "column (5)"),
        ("new", 5, "114/2022", "is revoked"),
        ("silver", 3, "1 November 2026", "7115.90.10 00", "column (5)", "10%", "0%"),
        ("treaty", 6, "most-favoured-nation applied rate", "Annex 2A"),
        ("treaty", 59, "ANNEX 7A"),
        ("read", 32, "35."),
    )
    for key, page, *parts in markers:
        text = line(d[key], page)
        for needle in parts:
            require(needle in text, f"{key} p.{page} lacks {needle}")


def bands(page, minimum):
    """Identify bounded cells from vertical rulings, not text baselines."""
    edges = defaultdict(set)
    for drawing in page.get_cdrawings():
        for shape in drawing["items"]:
            if shape[0] == "re":
                x, top, right, end = shape[1]
                if 0 < right - x < 2 and end - top > 3:
                    edges[round(top, 1), round(end, 1)].add(round((x + right) / 2, 1))
    for (top, bottom), rules in sorted(edges.items()):
        if len(rules) >= minimum:
            yield top, bottom, sorted(rules)


def centres(page):
    return [((x + r) / 2, (y + b) / 2, s) for x, y, r, b, s, *_ in page.get_text("words") if s.strip()]


def cells(words, top, bottom, edges):
    return [" ".join(s for x, y, s in words if top < y < bottom and left < x < right)
            for left, right in zip(edges, edges[1:])]


def ruled(doc, start, end, columns):
    for page in range(start, end + 1):
        sheet = doc[page - 1]
        words = centres(sheet)
        for top, bottom, edges in bands(sheet, columns + 1):
            if len(edges) == columns + 1:
                yield page, *cells(words, top, bottom, edges)


def annual(doc):
    # Missing vertical dividers can only be filled from this page's own
    # complete year header and only where all other boundaries still align.
    for p in range(101, 1399):
        page = doc[p - 1]
        words, header = centres(page), None
        for top, bottom, rules in bands(page, 6):
            if header is None and len(rules) != 13:
                continue
            edges = header or rules
            if (any(abs(a - b) > 1 for a, b in zip(rules[:5], edges[:5]))
                    or abs(rules[-1] - edges[-1]) > 1
                    or any(min(abs(x - z) for z in edges) > 1 for x in rules)):
                require(p == 748 and not any(cells(words, top, bottom, rules)), f"Misaligned row p.{p}")
                continue
            row = cells(words, top, bottom, edges)
            if all(str(2025 + i) in s for i, s in enumerate(row[4:])) and "subsequent" in row[-1]:
                header = edges
            elif header is not None:
                yield p, *row
        require(header is not None, f"Missing annual header p.{p}")


def quota(doc, start, end):
    rows = {}
    for page, _, key, _, unit, low, high, agency in ruled(doc, start, end, 7):
        code = digits(key)
        if len(code) == 10:
            require(code not in rows and unit and low and high and agency, f"Quota evidence {code}")
            rows[code] = [page, unit, low, high, agency]
    require(len(rows) == 27, "Appendix B quota count changed")
    return rows


def table(rows):
    """Preserve parent descriptions for 'other' branches and continuations."""
    items, stack = {}, {}
    previous = None
    for page, heading, sub, text, unit, *rates in rows:
        if heading.startswith(("(", "Kepala")) or not text:
            continue
        if sub == "38.27" and not heading:
            heading, sub = sub, ""
        # One merged band in the 2022 Gazette. Only HFC-32 carries a
        # quantity and rate. The following 8-digit label has children.
        tail = None
        if sub == "2903.42.00 00 2903.43.00":
            first, tail = text.split(") ", 1)
            require(page == 281 and first.endswith("(HFC-32") and "HFC-41" in tail, "Merged 2903 record")
            sub, text = "2903.42.00 00", "- - " + first.lstrip("- ") + ")"
        depth = 0
        if not heading:
            if not sub and not text.startswith("-"):
                if previous and page == previous[0] + 1 and not text.isupper() and not text.startswith("SUB-CHAPTER"):
                    previous[2] += " " + text
                    previous[3] = page
                previous = None
                continue
            depth = re.match(r"[- ]*", text).group().count("-")
            if sub == "3827.63.90 30" and not depth:
                depth = 4  # leading marks absent between 90 20 and 90 40
        code = digits(sub)
        node = [page, digits(heading) or code, text.lstrip("- ").strip(), None]
        stack = {n: r for n, r in stack.items() if n < depth}
        if len(code) == 10:
            require(code not in items and all(rates) and unit, f"Duplicate or incomplete {code} p.{page}")
            # A printed heading that cannot be a parent must not change
            # the product description. Retain the anomaly separately.
            parents = [r for r in stack.values() if code.startswith(r[1])]
            conflicts = [r for r in stack.values() if not code.startswith(r[1])]
            items[code] = [node, unit, rates, parents, conflicts]
        else:
            require(not any(rates), f"Rate without a ten-digit item p.{page}")
            stack[depth] = node
        previous = node
        if tail:
            previous = stack[2] = [page, "29034300", tail, None]
    return items


def treaty_rows(doc):
    for p in range(61, 149):
        page = doc[p - 1]
        words, horizontal = centres(page), set()
        for drawing in page.get_cdrawings():
            x, y, right, end = drawing["rect"]
            if drawing["items"][0][0] == "l" and right - x >= 621 and abs(end - y) < 1:
                horizontal.add(round(y, 1))
        levels = sorted(horizontal)
        require(len(levels) >= 5, f"Treaty p.{p} layout")
        for top, bottom in zip(levels, levels[1:]):
            yield p, *cells(words, top, bottom, (48, 132, 447.49, 714))


def groups(rows):
    collected = []
    for p, key, label, rule in rows:
        if key == "Tariff Reference":
            continue
        if not key and label.startswith("CHAPTER"):
            require(not rule, f"Unreviewed chapter rule p.{p}")
            continue
        if not key:
            previous = collected[-1]
            if p not in previous[0]:
                previous[0].append(p)
            previous[2] += " " + label
            previous[3] += " " + rule
            continue
        collected.append([[p], key, label, rule])
    return collected


def rules(docs):
    local = groups(ruled(docs["cepa"], 24, 97, 3))
    treaty = groups(treaty_rows(docs["treaty"]))
    require(len(local) == len(treaty) == 1840, "Origin rule count")
    out = []
    for (pages, key, label, rule), (refs, alt, desc, wording) in zip(local, treaty):
        # Both instruments use HS 2022. No fuzzy description or rule joins.
        require(key == alt and compact(rule) == compact(wording), f"Annex A / Annex 7A differ at {key}")
        if compact(label) != compact(desc):
            require(key == "0306.91" and refs == [63] and compact(label).startswith(compact(desc))
                    and compact(desc).endswith("j"), "Unreviewed treaty description")
        out.append([key, pages, refs, label.strip(), rule.strip()])
    repeats = {k: count for k, count in Counter(row[0] for row in out).items() if count > 1}
    require(repeats == {"0308.12": 2, "2922.19": 2, "8112.69": 2}, "Unexpected origin duplicates")
    require([r[0] for r in out if not r[-1]] == ["0306"], "Unexpected empty origin rule")
    return out


def check_index(book):
    raw = gzip.decompress((DATA / "MY.json.gz").read_bytes())
    require(sha(raw) == INDEX_PIN, "Original CEPA schedule has changed")
    rows = json.loads(raw)
    require(len(rows) == len(book) == 11432 and set(book) == {r[0] for r in rows}, "Schedule row count")
    for code, p, base, mode, values, flag in rows:
        item, _, rates, *_ = book[code]
        require(p == item[0] and not base and not mode and len(rates) == 8, f"CEPA index row {code}")
        if code in MIXED:
            require(flag == "terms" and not values and any(s == "NO" or "RM" in s for s in rates),
                    f"Terms hold {code}")
        else:
            require(not flag and values == [s.removesuffix("%") for s in rates], f"Annual cells {code}")
            require(all(re.fullmatch(r"\d+(?:\.\d+)?|N\.O\.", v) for v in values), f"Annual form {code}")


def amend(d, old, new):
    # The Gazette groups explicit replacements by original percentage.
    text = line(d["zero"], 4)
    substitutions = re.findall(r"subheadings (.+?), in column \(5\), by substituting for the "
                               r"words “(\d+%)” the words “(0%)”", text)
    changes = {}
    for names, prior, replacement in substitutions:
        for selector in re.findall(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2} [0-9]{2}", names):
            code = digits(selector)
            require(code not in changes and old[code][2][0] == prior, f"Substitution {code}")
            changes[code] = ["zero", 4, prior, replacement]
    require(len(changes) == 13, "2022 amendment count")
    require({k for k in old if k.startswith("38249999")} == {"3824999910", "3824999990"},
            "Chapter 38 superseded entries")
    retired = [[k, old.pop(k)[0][0]] for k in ("3824999910", "3824999990")]
    require(new["3824999900"][1:3] == ["kg", ["0%", "0%"]], "Chapter 38 replacement")
    old["3824999900"] = [[5, "3824999900", "Other", None], "kg", ["0%", "0%"], [], []]
    require(len(old) == len(new) == 11442 and set(old) == set(new), "Edition concordance")
    differences = []
    for code, (_, _, rates, *_) in old.items():
        if changes.get(code, [rates[0]])[-1].replace(" ", "") != new[code][2][0].replace(" ", ""):
            differences.append(code)
    require(differences == ["7207209900"] and old["7207209900"][2][0] == "15%"
            and new["7207209900"][2][0] == "5%", "Unreviewed import rate change")
    require(new["7115901000"][2][0] == "10%", "2026 amendment precondition")
    return changes, retired


def variance(code, item, other, edition):
    """All differences are preserved. Some are editorial, some block the pair."""
    policy = {}
    if compact(item[1]) != compact(other[1]):
        policy["unit"] = other[1]
    if compact(item[0][2]) != compact(other[0][2]):
        policy["description"] = other[0][2]
    if [(s[1], compact(s[2])) for s in item[3]] != [(s[1], compact(s[2])) for s in other[3]]:
        policy["headings"] = other[3]
    excluded = {"8409991300", "2932201000", "1515600000", "8407347100"}
    if edition == "new":
        excluded |= {"8703706500", "8806910000", "9303901000"}
    else:
        excluded |= {"7219330000", "7408113000", "8703604200", "8703609400"}
    if code in excluded or "unit" in policy:
        require(policy or item[4], f"No evidence for {code} hold")
        policy["hold"] = True
    return policy


def build(evidence):
    with ExitStack() as stack:
        docs, sources = files(stack, evidence)
        verify(docs)
        psr = rules(docs)
        ae = table(annual(docs["cepa"]))
        check_index(ae)
        old = table(ruled(docs["old"], 22, 1314, 6))
        new = table(ruled(docs["new"], 16, 1366, 6))
        changes, retired = amend(docs, old, new)
        require(set(ae) == set(new) - ORDINARY_ONLY, "Unmatched CEPA codes")
        first, current = quota(docs["old"], 1319, 1325), quota(docs["new"], 1371, 1376)
        require(first.keys() == current.keys()
                and all(first[k][1:] == current[k][1:] for k in first), "Appendix B editions")
        for book in (old, new):
            require({k for k, v in book.items() if "TRQ" in v[2][0]} == set(first), "TRQ scope")
        for k in first:
            require(ae[k][2] == ["N.O."] * 8, "No automatic quota concession")
    register = dict(schema=1, direction="AE-MY", entry="2025-10-01", editions=EDITIONS, sources=sources,
                    replacements=changes, retired=retired, quotas={k: [first[k][0], *v] for k, v in current.items()})
    serial = render(register, True)
    scopes, headings, items, flags = defaultdict(dict), [], {}, {}
    by_heading = {}
    for code, new_item in sorted(new.items()):
        old_item = old[code]
        line_item = ae.get(code, new_item)
        node, unit, rates, parents, conflicts = line_item
        if conflicts:
            flags[code] = conflicts
        ids = []
        if code.startswith("8501"):
            # The CEPA page starts at a subheading without a new 8501
            # heading. Never carry over an unrelated 8487 parent.
            require(conflicts and conflicts[0][1] == "8487", "Heading 8501 carry-over")
        for parent in parents:
            ident = tuple(parent)
            if ident not in by_heading:
                by_heading[ident] = len(headings)
                headings.append(parent)
            ids.append(by_heading[ident])
        if code in ae:
            for source, compare in (("old", old_item), ("new", new_item)):
                diff = variance(code, line_item, compare, source)
                if diff:
                    scopes[code][source] = diff
        items[code] = [
            node[0] if code in ae else None, node[2], node[3], unit, ids, rates if code in ae else [],
            [old_item[0][0], old_item[0][3], old_item[2][0]], [new_item[0][0], new_item[0][3], new_item[2][0]],
        ]
    require(all(k.startswith(("8501", "94019", "94039", "151560")) for k in flags), "Heading carry-over")
    body = dict(schema=1, direction="AE-MY", source_sha256=sha(serial), index_sha256=INDEX_PIN, items=items,
                headings=headings, scope=scopes, parent_conflicts=flags, psr=psr)
    return {"my-sources.json": serial, "my-checked.json.gz": render(body)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True, help="Folder containing research/ and partner-my/")
    parser.add_argument("--write", action="store_true", help="Write the two supplements after verification")
    params = parser.parse_args()
    result = build(params.evidence)
    for name, raw in result.items():
        target = DATA / name
        packed = name.endswith(".gz")
        if params.write:
            target.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0) if packed else raw)
        actual = target.read_bytes()
        require((gzip.decompress(actual) if packed else actual) == raw, f"Stale {name}")
        print(name, sha(raw), len(actual), "bytes")


if __name__ == "__main__":
    main()
