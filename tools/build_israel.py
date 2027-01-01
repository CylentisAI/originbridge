"""Build the Israel evidence supplement from pinned official files, offline.

Pass the evidence directory containing research/ and partner-il/public/.
Regeneration compares logical bytes. The original jurisdiction index is immutable.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

import fitz
from bs4 import BeautifulSoup

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
INDEX = "b68b5c0a2fffd194dced708fd7115b284029df1661c4757fb0c64521e9fb8c8e"
ENTRY = "2023-04-01"
SNAPSHOT = "2026-12-29"
MANUAL = frozenset(
    [
        "0104209000",
        "1806901000",
        "1806902000",
        "1806909100",
        "1806909900",
        "3304993000",
        "3304999000",
        "3923301000",
        "3923309000",
        "4819100000",
        "4819200000",
        "7610100000",
        "8481801000",
        "8481802000",
        "8481803000",
        "8481805000",
        "8481807000",
        "8481809100",
        "8481809900",
    ]
)
PAPERS = {
    "annex": [
        "research/U-IL.pdf",
        "UAE Ministry of Foreign Trade · CEPA · Israel schedule, goods and origin",
        "https://www.trade.gov.ae/documents/d/guest/israel_uae_cepa_eng",
        "c33cc176140d99ea702a5a7eaf7a894097513429c2e307abd3b9260ce82aebca",
        891,
    ],
    "rules": [
        "research/legal/IL-en.pdf",
        "Israel Ministry of Economy · CEPA · chapters 2–3 and Annex 3A",
        "https://www.gov.il/BlobFolder/policy/isr-uae-fta/he/sahar-hutz_agreements_uae-israel-agreement-en.pdf",
        "8b8265996d8a14da66ee2d1e8ebd57593761d885e965f9dab149f86811d52eeb",
        256,
    ],
    "procedure": [
        "research/legal/IL-import.pdf",
        "Israel Tax Authority · CEPA customs procedure · August 2023",
        "https://www.gov.il/BlobFolder/policy/customs-procedures-10082023/he/customs_customs-procedures-100823-2.pdf",
        "9307a04370baba02c83d67b5788d221e85021213a21fbd04045edd42f73e46d7",
        24,
    ],
    "gazette": [
        "research/legal/IL-order.pdf",
        "Official Gazette 2059 · Customs Tariff Order, Schedule 19",
        "https://www.gov.il/BlobFolder/legalinfo/custom-makach-2059/he/customs_mekach-2059.pdf",
        "2ae75b2150309d67541a5190b9a6796eafa522c8788024fe43710157997075a2",
        32,
    ],
    "frame": [
        "research/legal/IL-current",
        "Israel Customs · consolidated tariff framework, §§14 and 23ו",
        "https://shaarolami-query.customs.mof.gov.il/CustomspilotWeb/he/CustomsBook/Import/OrderFrame",
        "e6e4e4bb516171f72e9f813a45b92b3a926bbdeee847f851fe01fb6817fa9c2e",
        0,
    ],
    "entry": [
        "research/legal/IL-embassy",
        "Embassy of Israel in the UAE · CEPA commencement",
        "https://embassies.gov.il/united-arab-emirates/en/the-embassy/departments/economic-department",
        "fcaedfa776d3e266d19ebcfafb5e482714c7c8f1087d13aafbacfc67a0b66dfa",
        0,
    ],
    "amend2143": [
        "partner-il/public/order2143.pdf",
        "Official Gazette 2143 · §§6–8 · juice and food preparations",
        "https://www.gov.il/BlobFolder/legalinfo/custom-makach-2143/he/customs_mekach_mekach-2143.pdf",
        "f8eab12c156748fb1c440e201bf279558c1cd3dac579d26e92bd90fd666c6d6c",
        8,
    ],
    "amend2158": [
        "partner-il/public/order2158.pdf",
        "Official Gazette 2158 · §§10, 12 · bovine classifications",
        "https://www.gov.il/BlobFolder/legalinfo/custom-makach-2158/he/customs_mekach_mekach-2158.pdf",
        "0adfb583b085efc47ad9b32aaa25089c65df9f57021038d5ee25302fc486fe0f",
        4,
    ],
    "he": [
        "partner-il/public/he-rows.json",
        "Israel Tax Authority · current Hebrew import tariff and purchase tax",
        "https://data.gov.il/api/3/action/datastore_search?resource_id=5536eaa1-2e51-406b-aff6-b9ca02801b7c&limit=15000&sort=_id%20asc",
        "9a7734c8dd3a40d83fe6d044d3750fb5bbb008060c848ee45f73e1f0138f0fcf",
        0,
    ],
    "en": [
        "partner-il/public/en-rows.json",
        "Israel Tax Authority · parallel English import tariff and purchase tax",
        "https://data.gov.il/api/3/action/datastore_search?resource_id=c96d99fe-fd3a-4e86-a767-4119dd8b723e&limit=15000&sort=_id%20asc",
        "ab2ebeaf78a960417bb534bad96af25d8f8e46b7c64e0bc9e3862b3f7b8ca9b8",
        0,
    ],
    "archive": [
        "partner-il/public/taxbook.pdf",
        "Israel Customs · historical printed book · 11 July 2024",
        "https://shaarolami-query.customs.mof.gov.il/CustomspilotWeb/he/CustomsBook/Home/DownloadFileWithName?fileName=AllCustomsBookDataPDF.pdf",
        "ff3ed6034083d181dd55d180bf59767598c21615d06f63c29688c24ffbfc825c",
        5540,
    ],
}


def ensure(ok, why):
    if not ok:
        raise ValueError(why)


def packed(v):
    return (json.dumps(v, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def digest(b):
    return sha256(b).hexdigest()


def paper(root, key):
    return root / PAPERS[key][0]


def reviewed(root):
    sources = {}
    for key, (name, title, url, pin, pages) in PAPERS.items():
        path = root / name
        ensure(digest(path.read_bytes()) == pin, f"Unexpected bytes for {name}")
        sources[key] = dict(title=title, url=url, sha256=pin, retrieved=SNAPSHOT)
        if pages:
            with fitz.open(path) as book:
                ensure(len(book) == pages, name)
            sources[key]["pages"] = [1, pages]
    soup = BeautifulSoup(paper(root, "frame").read_bytes(), "html.parser")
    law = " ".join(" ".join(soup.stripped_strings).split()).split("23ו)", 1)[1].split("23ז)", 1)[0]
    ensure(
        all(
            x in law
            for x in (
                "האמירויות הערביות",
                "14",
                "התשע עשרה",
                "2023 33.33 20 2024 66.67 40 2025 100 60 2026 100 80 2027",
                "100 100",
            )
        ),
        "Frame §§14 and 23ו",
    )
    return sources


def schedule(book):
    """Use vertical segments to separate a wrapped description from its neighbours."""
    from bisect import bisect_right

    prior = None
    for p in range(28, 409):
        pg = book[p - 1]
        edges = sorted(
            (y, v)
            for item in pg.get_cdrawings()
            for x, y, u, v in (item["rect"],)
            if 70 < x < 73 and u - x < 1.4 and v - y > 5
        )
        starts = [y for y, v in edges]
        rows = [[[] for _ in range(9)] for y in starts]
        for x, y, u, v, text, *_ in pg.get_text("words"):
            mid = (y + v) / 2
            i = bisect_right(starts, mid) - 1
            if i < 0 or mid > edges[-1][1] + 0.4:
                continue
            j = bisect_right((135, 183, 426, 484, 566, 628, 668, 721), (x + u) / 2)
            line = rows[i]
            if j == 3 and (line[1] == ["0"] or (i == 1 and not line[1] and prior and prior[3] == "0")):
                j = 2  # parent caption spans the measurement column
            line[j].append(text)
        if rows[0][0] != ["HS", "Code"]:
            raise ValueError((p, rows[0][0]))
        for i, r in enumerate(rows[1:], 1):
            row = [p, i, *(" ".join(col) for col in r)]
            if not row[3]:
                if not prior or i != 1 or prior[-1] != p - 1 or row[2]:
                    raise ValueError("Unpositioned page continuation")
                for col in range(4, 11):
                    prior[col] = " ".join(filter(None, (prior[col], row[col])))
                prior[-1] = p
                continue
            if prior:
                yield prior
            prior = [*row, p]
    if prior:
        yield prior


def psr_grid(book, offset=0):
    for p in range(684, 695):
        pg = book[p - 1 - offset]
        spans = sorted(
            (y, v)
            for item in pg.get_cdrawings()
            for x, y, u, v in (item["rect"],)
            if round(x, 1) == 72 and u - x <= 1 and v - y > 9
        )
        tokens = pg.get_text("words")
        for i, (y, v) in enumerate(spans[2:], 1):
            words = [(x, s) for x, top, _, bot, s, *_ in tokens if y < (top + bot) / 2 < v]
            cols = [
                " ".join(s for x, s in words if left <= x < right)
                for left, right in ((72, 151), (151, 362), (362, 467), (467, 540))
            ]
            yield [p, i, *cols]


def extract_psr(first, second):
    a = list(psr_grid(first))
    ensure(a == list(psr_grid(second, 634)) and len(a) == 125, "PSR witnesses differ")
    result = []
    for p, i, k, caption, c3, c4 in a:
        if k:
            result.append([p, i, p, k, caption, c3, c4])
        else:
            ensure(
                i == 1 and result[-1][2] == p - 1 and p in (687, 688, 689, 690) and not (caption or c4),
                "PSR continuation",
            )
            result[-1][2] = p
            result[-1][5] += " " + c3
    ensure(len(result) == 121 and sum(x[3].startswith("Chapter ") for x in result) == 96, "PSR row count")
    ensure(sum("20% of the Ex works price" in x[5] for x in result) == 13, "Same heading alternatives")
    return result


def category(raw):
    s = re.sub(r"\s", "", raw.upper())
    if "TRQ" in s:
        return "TRQ"
    if s == "MFN-50%EXMEDJOOL":
        return "MFN-50% ex MEDJOOL"
    ensure(
        s in {"0", "X", "3", "5"} or re.fullmatch(r"MFN-(?:10|15|20|25|35|40|50|60)%", s),
        "Staging category " + s,
    )
    return s


def previous_base(raw):
    if raw == "Duty Free":
        return raw
    m = re.fullmatch(r"(\d+(?:\.\d+)?)%", raw)
    if m:
        return m.group(1)
    return raw if raw == "0.12" else ""


def check_grid(rows):
    raw = gzip.decompress((DATA / "IL.json.gz").read_bytes())
    ensure(digest(raw) == INDEX, "Unexpected source index")
    old = json.loads(raw)
    leaves = [r for r in rows if r[3] == "1"]
    ensure((len(rows), len(old), len(leaves)) == (12872, 8938, 8938), "Signed cells")
    for row, index in zip(leaves, old, strict=True):
        p, i, c, _, caption, unit, base, mfn, q, within, staging, last = row
        mode = category(staging)
        ensure(
            re.fullmatch("[0-9]{10}", c) and caption and index[:3] == [c, p, previous_base(base)],
            f"Identity or base discrepancy at {p}/{c}",
        )
        ensure(
            index[3].upper() in ("", mode)
            and 28 <= p <= last <= 408
            and q in ("", "Yes", "No")
            and bool(within) == (q == "Yes"),
            f"Quota or staging issue at {p}/{c}",
        )
        ensure(not mfn or mfn == base, "WTO rate")
    ensure(Counter(r[3] for r in old)[""] == 158, "Index category gaps")
    return {r[0]: r for r in old}


def list_name(page, y):
    if page < 6 or (page == 6 and y < 315):
        return "A"
    if page < 15 or (page == 15 and y < 205):
        return "B"
    if page < 19:
        return "C"
    return "D"


def gazette(doc):
    """Count list memberships separately from occurrences and quota quantities.

    A shared cell may cross a page. Only the printed first reference carries
    the number. The other lines point to that cell and receive no allocation.
    """
    found = {}
    current = border = None
    for p in range(4, 29):
        words = doc[p - 1].get_text("words")
        edges = [
            y
            for el in doc[p - 1].get_cdrawings()
            for x, y, u, v in (el["rect"],)
            if x < 125 < u and v - y < 1.2
        ]
        loc = sorted(
            (y, x, w.replace(".", "")) for x, y, u, v, w, *_ in words if re.fullmatch(r"\d\d\.\d\d\.\d{6}", w)
        )
        for i, (y, x, k) in enumerate(loc, 1):
            letter = list_name(p, y)
            discount = pool = None
            if letter == "B":
                numbers = [
                    (a, int(n.replace(",", "")))
                    for a, b, _, _, n, *_ in words
                    if abs(b - y) < 0.9 and a < x and re.fullmatch(r"[0-9,]+", n)
                ]
                ensure(len(numbers) <= 1, "List B shared cell")
                cell = (p, max(q for q in edges if q < y + 6))
                if numbers and numbers[0][0] > 300:
                    discount = numbers[0][1]
                if numbers and numbers[0][0] < 280:
                    current = [k, p, numbers[0][1]]
                elif cell != border and k not in {"0406902000", "2002909000"}:
                    current = None
                border = cell
                pool = current
                ensure(pool or discount, ("Quota continuation", k, p, y))
            if k in found:
                item = found[k]
                ensure(
                    k in {"0207530000", "0207601000"}
                    and item[0] == "B"
                    and item[2] == discount == 10
                    and not pool,
                    "Unexpected duplicate",
                )
                item[1].append([p, i])
            else:
                found[k] = [letter, [[p, i]], discount, pool]
    ensure(
        Counter(a[0] for a in found.values()) == dict(A=333, B=292, C=514, D=1345)
        and sum(len(a[1]) for a in found.values()) == 2486,
        "Gazette counts",
    )
    ensure(
        sum(bool(a[3]) for a in found.values()) == 78
        and len({a[3][0] for a in found.values() if a[3]}) == 33,
        ("Quota rows", sum(bool(a[3]) for a in found.values())),
    )
    return found


def amendments(root, order):
    """Read only the numbered clauses changing Schedule 19, in Hebrew reading order."""
    out = []
    for no, effective, slices in [
        ("2143", "2025-01-01", [(7, 300, 620, 21), (8, 40, 415, 23)]),
        ("2158", "2025-05-08", [(3, 267, 343, 4)]),
    ]:
        with fitz.open(paper(root, "amend" + no)) as book:
            for p, lo, hi, count in slices:
                lines = defaultdict(list)
                for x, y, u, v, w, *_ in book[p - 1].get_text("words"):
                    if lo <= y <= hi and (hit := re.search(r"\d\d\.\d\d\.\d{6}", w)):
                        lines[round(y)].append((x, hit[0].replace(".", "")))
                ensure(len(lines) == count, ("Amendment length", no, p, len(lines)))
                for y, row in sorted(lines.items()):
                    keys = [k for x, k in sorted(row, reverse=True)]
                    new = keys.pop() if keys[-1] not in order else None
                    letter = order[keys[0]][0]
                    ensure(keys and len({(order[k][0], order[k][2]) for k in keys}) == 1, "List substitution")
                    out.append([no, p, effective, letter, keys, new])
    return out


def historical_zip(doc):
    """Digits and list references from the older printed book.

    Never import a monetary rate from this edition. A heading without a six-digit
    suffix, or a code found only in the annex, cannot supply a check digit.
    """
    digits = defaultdict(list)
    title = None
    for n in range(34, 3079):
        page = doc[n - 1]
        dated = "11/07/2024" in page.get_text()
        for x, y, u, v, w, *_ in page.get_text("words"):
            if not (708 < x and 30 < y < 545 and 759.0 < u < 759.2):
                continue
            if re.fullmatch(r"\d\d\.\d\d", w):
                title = [w.replace(".", ""), n]
            elif re.fullmatch(r"\d{6}/\d", w):
                ensure(title and title[1] <= n and dated, "Archive heading or date")
                digits[title[0] + w[:6]].append([n, w[-1], title[1]])
    ensure(len(digits) == 7994 and sum(len(v) for v in digits.values()) == 8714, "Archive digit evidence")
    ensure(all(len({r[1] for r in visits}) == 1 for visits in digits.values()), "Old check digits diverge")
    slots = defaultdict(list)
    for n in range(4801, 4888):
        letter = "A" if n < 4804 else "B" if n < 4821 else "C" if n < 4826 else "D" if n < 4837 else "E"
        for x, y, u, v, w, *_ in doc[n - 1].get_text("words"):
            m = re.fullmatch(r"\*?([0-9]{2}\.[0-9]{2}(?:\.[0-9]{6})?)\*?", w.strip())
            if m:
                slots[m[1].replace(".", "")].append([letter, n, "*" in w])
    ensure(len(slots) == 8282, "Archived tariff lists moved")
    return digits, slots


def archive_comparison(code, order, digits, slots, live):
    digit = digits.get(code, [])
    if live and digit:
        ensure(digit[0][1] == live[1], "Published check digits differ")
    name = code if code in slots else code[:4]
    hits = slots.get(name, [])
    letter = order[0] if order else "E"
    if len(hits) == 1 and hits[0][0] == letter:
        entry = [name, *hits[0]]
    else:
        entry = None
    return [digit, entry]


def domestic(root):
    parts = []
    for lang in ("en", "he"):
        doc = json.loads(paper(root, lang).read_bytes())
        result = doc["result"]
        ensure(
            doc["success"] and result["total"] == len(result["records"]) == 13172,
            "Incomplete Tax Authority file",
        )
        parts.append(result["records"])
    coherent = (
        "CustomsBookTypeID",
        "CustomsItem_2_Digits",
        "CustomsItem_4_Digits",
        "CustomsItem_6_Digits",
        "CustomsItemFullClassification",
        "MeasurementUnitID",
        "CustomsItemEndDate",
        "CustomsTariffEndDate",
        "PurchaseTaxTariffEndDate",
        "PercentageCapAdditionTariff",
        "MaslulMeasurementUnit",
        "CustomsItemCategoryID",
    )
    live = {}
    sequence = []
    mismatched = []
    for i, (a, b) in enumerate(zip(*parts, strict=True), 1):
        ensure(
            a["_id"] == b["_id"] == i and all(str(a[key]) == str(b[key]) for key in coherent),
            f"Pairing discrepancy on row {i}",
        )
        if str(b["CustomsItemCategoryID"]) != "1" or a["HierarchicLocation"] in ("Section", "Chapter"):
            continue
        number = a["CustomsItemFullClassification"]
        k = number[:10]
        sequence.append((k, "/" in number, a["GoodsDescription"], i, b["GoodsDescription"]))
        if "/" not in number:
            continue
        ensure(
            a["CustomsBookTypeID"] == 1 and re.fullmatch("[0-9]{10}/[0-9]", number) and k not in live,
            "National code",
        )
        ensure(
            all(k[:j] == a[f"CustomsItem_{j}_Digits"] for j in (2, 4, 6))
            and all(not b[f] or b[f] >= SNAPSHOT for f in ("CustomsItemEndDate", "CustomsTariffEndDate")),
            "Expired or inconsistent classification",
        )
        duty, hebrew = a["CustomsTariff"], b["CustomsTariff"]
        ensure(
            hebrew and (hebrew == "פטור") == (duty in ("", "Tax Free")),
            "An absent English cell requires explicit Hebrew exemption",
        )
        if re.findall(r"[0-9]+(?:\.[0-9]+)?", hebrew) != re.findall(r"[0-9]+(?:\.[0-9]+)?", duty):
            mismatched.append(k)
        match = re.fullmatch(r"שיעור ([0-9]+(?:\.[0-9]+)?%)", hebrew)
        if match and match[1] != duty:
            mismatched.append(k)
        live[k] = [
            i,
            number[-1],
            a["GoodsDescription"],
            b["GoodsDescription"],
            a["MeasurementUnitDescription"],
            b["MeasurementUnitDescription"],
            duty,
            hebrew,
            b["CustomsTariffEndDate"],
            b["CustomsItemEndDate"],
            a["PurchaseTaxTariff"],
            b["PurchaseTaxTariff"],
            b["PurchaseTaxTariffEndDate"],
            b["PercentageCapAdditionTariff"],
        ]
    ensure(
        len(live) == 8771
        and sum(not x[6] for x in live.values()) == 7194
        and sum(x[7] == "פטור" for x in live.values()) == 8167,
        "National count",
    )
    ensure(
        mismatched == ["0106329000", "0106391900", "0603120000", "0910110000"],
        "English/Hebrew divergences changed",
    )
    return live, sequence, set(mismatched)


def normalized(text):
    """Ignore layout, case, and list punctuation while preserving figures and tests."""
    s = unicodedata.normalize("NFKC", text).casefold()
    s = s.translate(
        str.maketrans(
            {
                "–": "-",
                "‑": "-",
                "−": "-",
                "‐": "-",
                "‒": "-",
                "―": "-",
                "—": "-",
                "’": "'",
                "‘": "'",
                "”": "'",
                "“": "'",
                '"': "'",
            }
        )
    )
    s = re.sub(r"\s+", "", s)
    s = s.strip("()-.,:;")
    s = re.sub(r"(?<!\d)[.,;()':]|[.,;()':](?!\d)", "", s)
    s = re.sub(r"(?<=[a-z])-(?=[a-z])", "", s)
    return "other" if s == "others" else s


def paths(sequence):
    """Compare the hierarchy as printed. Keep broader captions for residual national labels."""
    contexts = {}
    shapes = defaultdict(list)
    chain = []
    for code, leaf, caption, loc, extra in sequence:
        key = code.ljust(10, "0")
        heading = key[:4]
        stem = key.rstrip("0") if len(key.rstrip("0")) > 4 else heading
        while chain and (not key.startswith(chain[-1][0]) or chain[-1][0] == stem):
            chain.pop()
        shapes[heading].append((key, leaf, normalized(caption)))
        if leaf:
            contexts[key] = [[*item[1:]] for item in chain]
        else:
            chain.append((stem, code, caption, loc, extra))
    return contexts, shapes


def scope(code, annex, native, a, b):
    first, last = a[code[:4]], b[code[:4]]
    flags = []
    if not native[2] or normalized(annex[3]) != normalized(native[2]):
        flags.append("caption")
    if [x[:2] for x in first] != [y[:2] for y in last]:
        flags.append("branch")
    elif [(c.ljust(10, "0"), normalized(x)) for c, x, *_ in annex[-1]] != [
        (c, normalized(x)) for c, x, *_ in native[-1]
    ]:
        flags.append("parent")
    elif first != last and re.match(
        r"^(?:other|remaining|elsewhere|parts|thefollowing)", normalized(annex[3])
    ):
        flags.append("residual")
    if code in MANUAL:
        ensure("branch" not in flags and "caption" not in flags, "Control terms shifted")
        return []
    return flags


def data_rows(grid, old, order, changes, live, sequence, differences, historical):
    labels, headings = paths((r[2], r[3] == "1", r[4], r[0], r[-1]) for r in grid if len(r[2]) > 2)
    captions, names = paths(sequence)
    annex = {r[2]: [r[0], r[1], r[11], *r[4:11], category(r[10]), labels[r[2]]] for r in grid if r[3] == "1"}
    for k, row in live.items():
        row.append(captions[k])
    shared = annex.keys() & live.keys()
    ensure(len(shared) == 8596 and MANUAL <= shared, "Overlap changed")
    ensure(order.keys() - annex.keys() == {"2106909520"}, "Extra Schedule 19 codes")
    ensure(
        {k for k, v in annex.items() if k not in order and v[10] != "0"} == {"2106909591", "0804109000"},
        "Unmatched signed terms",
    )
    amended = {}
    for i, (_, _, _, _, prior, new) in enumerate(changes):
        ensure(
            all(k not in live for k in prior) and (not new or new in live and new not in annex),
            "Unexpected successor",
        )
        for k in prior + ([new] if new else []):
            ensure(k not in amended, "Repeated changes")
            amended[k] = i
    rows = []
    for k in sorted(annex.keys() | live.keys() | order.keys()):
        treaty = annex.get(k)
        national = live.get(k)
        change = amended.get(k)
        statute = order.get(k)
        if treaty:
            mode = treaty[10]
            source = statute and statute[0]
            target = {"0": None, "3": "C", "5": "D", "X": "A"}.get(mode, "B")
            if k in {"1509201000", "1509301000", "1509401000"}:
                ensure(source == "B" and mode == "X" and statute[3], "Olive columns")
            elif k not in {"2106909591", "0804109000"}:
                ensure(source == target, "Order disagreement " + k)
                if mode.startswith("MFN-"):
                    ensure(int(re.search(r"\d+", mode)[0]) == statute[2], "Order percentage")
                if mode == "TRQ":
                    ensure(statute[3], "Quota missing")
        if national and treaty:
            flags = scope(k, treaty, national, headings, names)
        elif not treaty:
            flags = ["no_annex_link"]
        else:
            flags = ["not_in_edition"]
        if k in {"2106909591", "2106909520"}:
            flags.insert(0, "food_code")
        if k in {"0804101000", "0804109000"}:
            flags.insert(0, "dates")
        if k == "8481804000":
            flags.insert(0, "truncated")
        if k == "2707500000":
            flags.insert(0, "unreadable_glyph")
        if k in differences:
            flags.insert(0, "column_disagreement")
        if treaty and treaty[5] == "0.12":
            flags.insert(0, "unlabelled_base")
        if treaty and not treaty[7]:
            flags.insert(0, "wto_blank")
        if statute and statute[3] and treaty and treaty[10] != "TRQ":
            flags.insert(0, "other_pool")
        if treaty and treaty[10] == "TRQ":
            flags.insert(0, "quota")
        if treaty and treaty[7] == "Yes":
            flags.insert(0, "wto_quota")
        if old.get(k) and old[k][-1] == "quota":
            ensure("quota" in flags or "wto_quota" in flags, "Dropped quota")
        if change is not None and not statute:
            prev = changes[change][4][0]
            statute = order[prev]
        book = archive_comparison(k, statute, *historical, national)
        rows.append([k, treaty, national, statute, change, flags, book])
    return rows


def build(root):
    sources = reviewed(root)
    with fitz.open(paper(root, "annex")) as book, fitz.open(paper(root, "rules")) as other:
        grid = list(schedule(book))
        old = check_grid(grid)
        rules = extract_psr(book, other)
    with fitz.open(paper(root, "gazette")) as book:
        order = gazette(book)
    changes = amendments(root, order)
    ensure(
        (len(changes), sum(len(a[4]) for a in changes), sum(bool(a[5]) for a in changes)) == (48, 55, 24),
        "Amendment reconciliation",
    )
    with fitz.open(paper(root, "archive")) as book:
        history = historical_zip(book)
    live, sequence, issues = domestic(root)
    rows = data_rows(grid, old, order, changes, live, sequence, issues, history)
    ensure(len(rows) == 9114 and sum(not r[5] for r in rows) == 4414, "Scope reconciliation")
    pin = digest(packed(rows))
    ensure(
        pin == "e4b70550a062149d4fda2c5d6aababd1ddd6ff5a4418537118cd2fb1a1462ccf",
        "Unexpected reconciled hash " + pin,
    )
    register = dict(
        schema=1,
        partner="IL",
        direction="AE exports",
        entry=ENTRY,
        observed=SNAPSHOT,
        archive="2024-07-11",
        index_sha256=INDEX,
        rows_sha256=pin,
        signed_grid_sha256=digest(packed(grid)),
        order_sha256=digest(packed(order)),
        controls=sorted(MANUAL),
        rules=rules,
        changes=changes,
        sources=sources,
        columns=dict(
            row=["code", "treaty", "national", "schedule19", "amendment_index", "holds", "historical"],
            treaty=[
                "page",
                "row",
                "through",
                "description",
                "unit",
                "base",
                "wto_mfn",
                "wto_quota",
                "within_quota",
                "signed_term",
                "category",
                "parents",
            ],
            national=[
                "row",
                "check_digit",
                "description_en",
                "description_he",
                "unit_en",
                "unit_he",
                "duty_en",
                "duty_he",
                "duty_end",
                "item_end",
                "purchase_en",
                "purchase_he",
                "purchase_end",
                "addition",
                "parents",
            ],
            schedule19=["list", "locations", "reduction", "quota_group"],
            quota_group=["first_code", "page", "annual_quantity"],
            changes=["gazette", "page", "effective", "list", "old", "replacement"],
            rules=["page", "row", "through", "scope", "description", "column3", "column4"],
            historical=["digits", "list_reference"],
            digit=["page", "check_digit", "heading_page"],
            list_reference=["scope", "list", "page", "star"],
            treaty_parent=["code", "description", "page", "through"],
            national_parent=["code", "description_en", "row", "description_he"],
        ),
    )
    return register, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--write", action="store_true", help="Write only the two supplements after reconciliation"
    )
    args = parser.parse_args()
    register, rows = build(args.root.resolve())
    for name, value in (("il-sources.json", register), ("il-checked.json.gz", rows)):
        blob = packed(value)
        path = DATA / name
        if args.write:
            path.write_bytes(gzip.compress(blob, mtime=0) if name.endswith(".gz") else blob)
        else:
            prior = path.read_bytes()
            ensure(
                (gzip.decompress(prior) if name.endswith(".gz") else prior) == blob,
                "Regeneration changed " + name,
            )
        print(name, digest(blob))


if __name__ == "__main__":
    main()
