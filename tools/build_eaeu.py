"""Reconstruct Kazakhstan's import reading from the signed UAE offer and EEC publications.

Run with python tools/build_eaeu.py <public-source-folder> [--write].
Only signed Annex 2C is in scope for goods exported from Dubai. Preserve all
signed and implementing rows, even where the 2026 declaration codes differ.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from bisect import bisect_right
import gzip
import json
from pathlib import Path
import re
from urllib.parse import urljoin, unquote

import fitz
import lxml.html

from authority_source import DATA, clean, compact, require, receipts, publish

EEC = "https://eec.eaeunion.org"
ALLOWED = {"eec.eaeunion.org", "docs.eaeunion.org", "regulation.eaeunion.org", "www.gov.kz"}
REGISTRY = Path(__file__).with_name("eaeu-sources.json")
TREATY = "EAEU.pdf"
LIST = "EAEU-113.pdf"
KZ = "KZ-59-nov.pdf"
CET_NOTES = "EAEU-CET-2026-notes.pdf"
CODES = "EAEU-code-notes.pdf"


def body(path):
    return clean(
        lxml.html.parse(str(path), parser=lxml.html.HTMLParser(encoding="utf-8", huge_tree=True))
        .getroot()
        .text_content()
    )


def chapters(root, records):
    index = lxml.html.parse(
        str(root / "eec/index.html"), parser=lxml.html.HTMLParser(encoding="utf8", huge_tree=True)
    )
    by_url = {unquote(rec["url"]): rec["file"] for rec in records.values()}
    result = {}
    found = set()
    for a in index.findall(".//a[@href]"):
        ref = unquote(urljoin(EEC, a.attrib["href"]))
        if ref in by_url:
            found.add(by_url[ref])
        m = re.fullmatch(r"ru[.](\d{2})_.*\.pdf", ref.split("/")[-1])
        if m:
            require(ref in by_url and result.get(m[1], by_url[ref]) == by_url[ref], ref)
            result[m[1]] = by_url[ref]
    require(len(result) == 96 and "77" not in result, "CET edition")
    require({CET_NOTES, CODES, "opi.pdf"} <= found, "CET notes or legend missing")
    return result


def official(folder):
    registry = json.loads(REGISTRY.read_bytes())
    records = receipts(folder, registry, ALLOWED)
    require(len(records) == 133, "Unexpected official source count")
    paths = {Path(f).name: folder / f for f in registry}
    require("On October 6, 2026" in body(paths["KZ-mti"]), "Entry date")
    for key, date in [
        ("EAEU-113-docket", "06.10.2026"),
        ("EAEU-110-home", "01.11.2026"),
        ("131.html", "01.11.2026"),
        ("150.html", "27.12.2026"),
    ]:
        require("Дата вступления в силу " + date in body(paths[key]), key)
    return paths, records, chapters(folder, records)


def pdf_words(doc, p):
    return clean(doc[p - 1].get_text())


def text_lines(doc):
    for p in range(1, len(doc) + 1):
        yield p, [row[:5] for row in t_grid(doc, p)]


def t_grid(doc, p):
    rows = []
    for block in doc[p - 1].get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            ss = line["spans"]
            x, y = ss[0]["origin"]
            t = clean("".join(s["text"] for s in ss))
            xmin, _, xmax, _ = line["bbox"]
            if t:
                rows.append(
                    (
                        round(xmin, 1),
                        round(y, 1),
                        t,
                        round(xmax, 1),
                        round(ss[0]["size"], 1),
                        [
                            (
                                round(s["size"], 1),
                                round(y - s["origin"][1], 1),
                                s["text"],
                                round(s["origin"][0], 1),
                            )
                            for s in ss
                            if s["text"].strip()
                        ],
                    )
                )
    return rows


def read_chapters(paths, refs):
    for k, name in sorted(refs.items()):
        with fitz.open(paths[name]) as d:
            for p in range(1, len(d) + 1):
                yield k, p, t_grid(d, p)


def cet_read(grids):
    sections, entries = [], {}
    current = None
    for chapter, p, grid in grids:
        cuts = [y for x, y, t, *_ in grid if "США)" in t and x > 390]
        if not cuts:
            continue
        cells = [a for a in grid if a[1] > cuts[-1]]
        for x, y, t, r, z, ss in sorted(cells, key=lambda a: (a[1] - (3 if a[0] <= 120 else 0), a[0])):
            more = []
            if x < 394:
                chunks = []
                for size, off, content, xo in ss:
                    if size < 11 and re.fullmatch(r"\d+\)", content.strip()):
                        more.append(int(content.strip()[:-1]))
                    else:
                        chunks.append(content)
                if more:
                    t = clean("".join(chunks))
            if x <= 120:
                if t.startswith("["):
                    current = None
                    continue
                m = re.fullmatch(r"(\+ )?(\d{4}(?: \d{2}(?: \d{2,3}(?: \d)?)?)?)(.*)", t)
                if not m:
                    raise ValueError((chapter, p, t))
                k = m[2].replace(" ", "")
                current = dict(
                    code=k,
                    page=p,
                    y=y,
                    scope_change=bool(m[1]),
                    text=[],
                    unit=[],
                    rate=[],
                    notes=[],
                    codes=more,
                    anchor=None,
                )
                require(k not in entries and k.startswith(chapter), k)
                entries[k] = current
                sections.append(current)
                if m[3].strip():
                    current["text"].append(m[3].strip())
            elif re.match(r"^[XIV]+[.]", t):
                current = None
            elif not current:
                if x >= 394 or not t.isupper():
                    raise ValueError((chapter, p, t))
            elif x < 394:
                if t.startswith("– ") and current["text"]:
                    current = dict(
                        code="",
                        page=p,
                        y=y,
                        scope_change=False,
                        text=[],
                        unit=[],
                        rate=[],
                        notes=[],
                        codes=[],
                        anchor=None,
                    )
                    sections.append(current)
                if t:
                    current["text"].append(t)
                current["codes"] += more
            elif x < 435:
                current["unit"].append(t)
            else:
                if current["anchor"] is None:
                    current["anchor"] = (p, y)
                rates = []
                for size, off, content, xo in ss:
                    s = content.strip()
                    if size < 12 and re.search(r"(?:[CС]|\))", s, re.I):
                        current["notes"].append(s)
                    elif size < 12:
                        rates.append(s.replace("2", "²").replace("3", "³"))
                    else:
                        rates.append(content)
                current["rate"].append(clean("".join(rates)))
    return sections, entries


def trees(sections):
    stack = []
    issues = defaultdict(list)
    for i, v in enumerate(sections):
        k = v["code"]
        text = " ".join(v["text"])
        prefix = re.match("(?:– )*", text)[0]
        level = len(prefix) // 2
        v["label"] = text[len(prefix) :]
        v["level"] = level
        if not v["label"]:
            issues["empty"].append((i, k))
        if len(stack) < level:
            issues["gap"].append((i, k, level, len(stack), text[:24]))
        if level and (len(stack) < level or not stack[level - 1]["label"].endswith(":")):
            issues["parent"].append((i, k, stack[level - 1]["label"][-30:] if len(stack) >= level else None))
        stack = stack[:level]
        if any(len(a["code"]) == 10 for a in stack):
            issues["leaf"].append((i, k))
        if k and any(not k.startswith(a["code"]) for a in stack):
            issues["prefix"].append((i, k, [a["code"] for a in stack]))
        v["path"] = [a["idx"] for a in stack]
        v["idx"] = i
        stack.append(v)
    return issues


def tariff(paths, refs):
    # Read numbered and unnumbered headings. An unnumbered group can carry
    # a control on every descendant. Roman section titles are separate.
    rows, entries = cet_read(read_chapters(paths, refs))
    diagnostics = trees(rows)
    require(not diagnostics, list(diagnostics))
    require(len(rows) == 21059 and len(entries) == 17920, "Nomenclature scope")
    items = {}
    groups = {}
    for v in rows:
        k = v["code"]
        leaf = len(k) == 10
        require(bool(v["rate"]) == bool(v["unit"]) == leaf, k)
        item = dict(page=v["page"], parents=v["path"], label=v["label"], markers=v["codes"])
        if not leaf:
            require(not v["scope_change"] and not v["notes"], k)
            groups[v["idx"]] = dict(code=k, **item)
            continue
        require(v["anchor"][0] == v["page"] and abs(v["anchor"][1] - v["y"]) <= 1, k)
        require(len(v["notes"]) <= 1, k)
        if v["notes"]:
            require(re.fullmatch(r"\d+[CС]\)", v["notes"][0]), k)
        note = int(v["notes"][0][:-2]) if v["notes"] else None
        items[k] = dict(
            **item,
            unit=clean(" ".join(v["unit"])),
            rate=clean(" ".join(v["rate"])),
            note=note,
            changed=v["scope_change"],
        )
    require(len(items) == 13295 and len(groups) == 7764, "CET coverage")
    require({i for a in items.values() for i in a["parents"]} == groups.keys(), "Unused classification")
    require(sum(x["changed"] for x in items.values()) == 291, "Plus sign, classification scope")
    require(sum(x["note"] is not None for x in items.values()) == 1246, "Rate notes")
    require(sum(len(x["markers"]) for x in (*items.values(), *groups.values())) == 812, "Code note markers")
    return items, groups


def date_text(raw):
    return datetime.strptime(raw, "%d.%m.%Y").date().isoformat()


def tariff_notes(paths, items):
    used = {row["note"] for row in items.values()} - {None}
    notes = {}
    pages = {}
    with fitz.open(paths[CET_NOTES]) as doc:
        texts = []
        for p in range(1, len(doc) + 1):
            text = pdf_words(doc, p)
            texts.append(text)
            for num in re.findall(r"(\d+)[СC]\)", text):
                require(int(num) not in pages, num)
                pages[int(num)] = p
        nt = " ".join(texts)
    for m in re.finditer(r"(\d+)[СC]\)(.*?)(?=\d+[СC]\)|$)", nt):
        key, s = int(m[1]), m[2].strip().rstrip("_").strip()
        if key not in used:
            continue
        info = dict(page=pages[key])
        if s.endswith("ввозимых в Российскую Федерацию."):
            info["scope"] = "RU"
        else:
            if d := re.search(r"по (\d{2}[.]\d{2}[.]\d{4}) включительно\.$", s):
                end = date_text(d[1])
            else:
                require(
                    key in (58, 59) and ("по 30 апреля 2025" if key == 58 else "по 31 декабря 2023") in s, key
                )
                end = "2025-04-30" if key == 58 else "2023-12-31"
            info.update(end=end, scope="past" if end < "2026-11-01" else "temporary")
            if info["scope"] == "temporary":
                r = re.search(r"в размере (\d+)(?: \(ноль\))? %", s)
                require(r, (key, s))
                pct = r[1]
                if unit := re.search(r"но не менее ([\d,]+) евро за 1 кг", s):
                    pct += f"%, min EUR {unit[1].replace(',','.')} / kg"
                info["temporary_term"] = pct
                if start := re.search(r"применяется с (\d{2}\.\d{2}\.\d{4})", s):
                    info["start"] = date_text(start[1])
                else:
                    ref = re.search(
                        r"Решения (Совета|Коллегии) Евразийской экономической комиссии от (.+?) (20\d\d) г\. № (\d+)",
                        s,
                    )
                    require(ref, key)
                    who = "council" if ref[1] == "Совета" else "board"
                    info["decision"] = [who, int(ref[4]), int(ref[3])]
                    if ref[3] == "2026":
                        name = "EAEU-110-home" if ref[4] == "110" else f"{who}-{ref[4]}.html"
                        page = body(paths[name])
                        posted = re.search(r"Дата вступления в силу (\d{2}\.\d{2}\.\d{4})", page)
                        require(posted and "№ " + ref[4] in page, name)
                        info.update(start=date_text(posted[1]), record=name)
        notes[key] = info
    require(used == notes.keys() and len(notes) == 100, len(notes))
    for i, v in notes.items():
        require(v.get("start", "") <= "2026-11-01", v)
    with fitz.open(paths[CODES]) as doc:
        code_notes = {}
        for p in range(1, len(doc) + 1):
            for num in re.findall(r"(?<!\S)(\d+)\)", pdf_words(doc, p)):
                code_notes[int(num)] = p
    require(set(code_notes) == set(range(1, 15)), code_notes)
    return notes, code_notes


def colcontent(doc, p, a, b=None, minimum=0, maximum=1000):
    for block in doc[p - 1].get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            x, y = spans[0]["origin"]
            if a <= x <= (b or 999) and minimum <= y < maximum:
                yield (
                    round(x, 1),
                    round(y, 1),
                    [
                        (round(r["size"], 1), round(y - r["origin"][1], 1), r["text"], r["flags"])
                        for r in spans
                        if r["text"].strip()
                    ],
                )


def kzrows(doc, klist):
    result = {}
    bad = []
    last = None
    for p, slines in klist:
        if p > 304:
            continue
        start = 732 if p == 1 else 195
        end = 321 if p == 304 else 999
        keys = []
        for x, y, t, r, z in slines:
            if not start <= y < end or x > 178:
                continue
            m = re.fullmatch(r"(\d{4} \d{2} \d{3} \d)(.*)", t)
            if not m:
                bad.append((p, t))
                continue
            k = m[1].replace(" ", "")
            require(k not in result, k)
            keys.append((y, k))
            result[k] = [p, y, [m[2].strip()], [], []]
        for x, y, t, r, z in slines:
            if not start <= y < end or not 178 < x < 418:
                continue
            identifier = next((k for v, k in reversed(keys) if y >= v - 4), last if p > 1 else None)
            result[identifier][2].append(t)
        for x, y, parts in colcontent(doc, p, 418, None, start, end):
            identifier = next((k for v, k in reversed(keys) if y >= v - 4), last if p > 1 else None)
            if parts:
                for size, off, content, flag in parts:
                    if size < 12 or off > 4:
                        result[identifier][4].append(clean(content))

                    else:
                        result[identifier][3].append(content)
        if keys:
            last = keys[-1][1]
    for v in result.values():
        v[2] = clean(" ".join(v[2]))
        v[3] = clean(" ".join(v[3]))
    require(not bad, bad)
    return result


def kazakhstan(paths):
    # A raised 23 printed after 0 is a dated proviso. It does not turn
    # zero into twenty-three. Preserve both numbers for the audit.
    with fitz.open(paths[KZ]) as doc:
        rows = kzrows(doc, text_lines(doc))
        pages = {p: pdf_words(doc, p) for p in (304, 305)}
    result = {}
    notes = {}
    months = [
        "января",
        "февраля",
        "марта",
        "апреля",
        "мая",
        "июня",
        "июля",
        "августа",
        "сентября",
        "октября",
        "ноября",
        "декабря",
    ]
    for p, t in pages.items():
        for m in re.finditer(
            r"\b(\d{1,2}) Ставка ввозной таможенной пошлины (.+?)\b(\d+) ([а-я]+) (20\d\d) г\.(?: включительно, а также с 1 марта 2023 г\.)?",
            t,
        ):
            num = int(m[1])
            day = f"{m[5]}-{months.index(m[4])+1:02d}-{int(m[3]):02d}"
            uses_cet = "Единого таможенного тарифа" in m[2]
            if num == 16:
                require("а также с 1 марта 2023 г." in t, m[0])
                day = "2023-03-01"
            notes[num] = dict(page=p, when=day, route="cet" if uses_cet else "wto")
    require(len(rows) == 3876 and len(notes) == 20, notes)
    for k, (p, y, label, term, refs) in rows.items():
        require(label and term and len(refs) <= 1, (k, term, refs))
        mark = int(refs[0]) if refs else None
        require(mark is None or mark in notes, (k, mark))
        result[k] = dict(page=p, label=label, rate=term, note=mark)
    require(sum(v["note"] is not None for v in result.values()) == 371, "KZ raised digits")
    require(notes[23]["when"] == "2027-10-01" and notes[23]["route"] == "cet", notes[23])
    return result, notes


def parse_c(page_rows):
    cols = (354, 411, 468, 524, 581, 638, 695, 751, 816)
    out = {}
    orphan = []
    for p, lines in page_rows:
        if not 4 <= p <= 812:
            continue
        cut = 405 if p == 4 else 179
        cells = sorted([(x, y, t, r, z) for x, y, t, r, z in lines if y >= cut], key=lambda v: (v[1], v[0]))
        for x, y, t, r, z in cells:
            if x < 124:
                m = re.fullmatch(r"(из )?(\d{4} \d{2} \d{3} \d)(\*+)?(.*)", t)
                if not m:
                    orphan.append((p, x, y, t[:34]))
                    continue
                k = m[2].replace(" ", "")
                require(k not in out, k)
                out[k] = [
                    p,
                    y,
                    [m[4].strip()] if m[4] else [],
                    [[] for i in range(8)],
                    m[1] or "",
                    m[3] or "",
                ]
            elif x < 354:
                out[k][2].append(t)
            else:
                j = bisect_right(cols, x) - 1
                if j not in range(8) or r > cols[j + 1] + 3:
                    orphan.append((p, x, y, t[:44]))
                out[k][3][j].append(t)
    for k, vs in out.items():
        vs[3] = [" ".join(x) for x in vs[3]]
        vs[2] = " ".join(vs[2])
    return out, orphan


def comparable(value):
    # Validate not just digits. EUR/kg, a per-item amount, a minimum
    # and an additive term are not interchangeable.
    text = compact(value).replace("³", "3").replace("²", "2")
    for ru, en in [
        ("нонеменее", "butnotlessthan"),
        ("плюс", "plus"),
        ("евроза", "europer"),
        ("см3объемадвигателя", "cm3ofacylindercapacity"),
        ("м2", "m2"),
        ("кг", "kg"),
        ("шт", "pcs"),
        ("пару", "pair"),
        ("л", "l"),
    ]:
        text = text.replace(ru, en)
    return text.replace(",", ".")


# The last page is an image. The five observed rows have been independently
# checked against the 8-cell English vectors and the nomenclature. Keep their
# provenance separate from the dual parser result.
SCANNED = {
    "9620000005": ("из алюминия, кроме литых", "7,5 6 4,5 3 1,5 0 0 0"),
    "9620000006": ("из пластмасс", "5,4 4,3 3,3 2,2 1,1 0 0 0"),
    "9620000007": ("из дерева; из алюминия, литые", "7,5 6 4,5 3 1,5 0 0 0"),
    "9620000008": ("из углеродных волокон или прочих углеродистых материалов", "10 8 6 4 2 0 0 0"),
    "9620000009": ("прочие", "6,3 5 3,8 2,5 1,3 0 0 0"),
}


def decision(paths):
    with fitz.open(paths[LIST]) as doc:
        require(len(doc) == 813 and not pdf_words(doc, 813), "Verify last sheet visually")
        rows, bad = parse_c(text_lines(doc))
    require(len(rows) == 7917 and not bad, bad)
    for k, (label, series) in SCANNED.items():
        require(k not in rows, k)
        rows[k] = [813, None, label, series.split(), "", ""]
    out = {}
    for k, (p, y, label, cells, ex, stars) in rows.items():
        require(label and len(cells) == 8 and all(cells), k)
        if any("ЕТТ" in v for v in cells):
            require(set(cells) in ({"ставка ЕТТ"}, {"ставка ЕТТ**"}), k)
        out[k] = dict(page=p, label=label, periods=cells, part=bool(ex), special=bool(stars))
    require(sum(x["special"] for x in out.values()) == 6, "Special document")
    return out


def annex_rows(en):
    out = []
    for p in range(165, 456):
        tables = en[p - 1].find_tables().tables
        if not tables:
            raise ValueError(p)
        tab = max(tables, key=lambda t: t.row_count * t.col_count)
        cells = tab.extract()
        for index, row in enumerate(cells):
            if index < 2:
                continue
            out.append([p, index + 1, [clean(x) for x in row]])
    return out


def trq(en):
    pools = []
    items = {}
    for p in range(18, 31):
        grid = next(t for t in en[p - 1].find_tables().tables if t.col_count == 4).extract()
        for index, row in enumerate(grid):
            if p == 18 and index == 0:
                continue
            code, description, amount, out = map(clean, row)
            if amount:
                values = [int(x.replace(" ", "")) for x in re.findall(r"(\d[\d ]+) tons", amount)]
                if not values or not amount.endswith("0%") or out != "MFN":
                    raise ValueError((p, code, amount, out))
                pools.append(dict(page=p, end=p, annual=values, codes=[]))
            if code:
                if code in items:
                    raise ValueError((code, index, p))
                items[code] = (len(pools) - 1, p, index + 1)
                pools[-1]["codes"].append(code)
            pools[-1]["end"] = p
    return dict(pools=pools, items=items)


def signed(doc):
    offer = defaultdict(list)
    for p, index, row in annex_rows(doc):
        key, caption, cat, base, *cells = row
        code = key.removeprefix("ex ")
        require(
            re.fullmatch(r"\d{10}", code) and caption and base and len(cells) == 8 and all(cells), (p, index)
        )
        offer[code].append(
            dict(
                page=p,
                row=index,
                label=caption,
                category=compact(cat),
                base=base,
                periods=cells,
                part=key.startswith("ex "),
            )
        )
    split = {k for k, vs in offer.items() if len(vs) > 1}
    require(split == {"7106910009", "7108120009", "7110110009"} and len(offer) == 13127, "Annex 2C")
    for k in split:
        require(len(offer[k]) == 2 and all(x["part"] for x in offer[k]), k)
        require({tuple(x["periods"]) for x in offer[k]} == {("0 (SCM)",) * 8, ("0",) * 8}, k)
    original = json.loads(gzip.decompress((DATA / "EAEU.json.gz").read_bytes()))
    require(len(original) == 13124, "Original code count")
    for k, page, base, category, cells, flag in original:
        (item,) = offer[k]
        require((item["page"], item["category"], item["part"]) == (page, category, False), k)
        if base:
            require(comparable(item["base"]) == base, k)
        if cells:
            require(list(map(comparable, item["periods"])) == cells, k)
        if not cells or not base:
            require(flag in ("terms", "quota"), k)
    return dict(offer)


def reconcile(offer, acts, tariff, kz, quotas):
    counts = Counter()
    require(set(kz) <= tariff.keys(), "KZ code missing from CET")
    require(set(acts) - tariff.keys() == {"8112924100"}, "Check 8 October split")
    require(offer.keys() - tariff.keys() and len(offer.keys() - tariff.keys()) == 72, "Edition concordance")
    for k, v in offer.items():
        line = v[0]
        doc = acts.get(k)
        cat = line["category"]
        if k not in tariff:
            counts["archived"] += 1
            continue
        if cat == "E-0":
            if doc:
                require(doc["special"] and set(line["periods"]) == {"0 (SCM)"}, k)
                counts["special"] += 1
            else:
                require(set(line["periods"]) == {"0"}, k)
                counts["unlisted_default"] += 1
        elif cat in {"E-5", "E-7"}:
            require(
                doc and list(map(comparable, doc["periods"])) == list(map(comparable, line["periods"])), k
            )
            counts["matched_stages"] += 1
        elif cat == "EX":
            require(doc and set(doc["periods"]) == {"ставка ЕТТ"} and set(line["periods"]) == {"EX"}, k)
            counts["exclusion"] += 1
        elif cat == "TRQ":
            require(doc and set(doc["periods"]) == {"ставка ЕТТ**"} and set(line["periods"]) == {"TRQ"}, k)
            counts["quota"] += 1
        else:
            raise ValueError((k, cat))
    quota_set = {k for k, x in acts.items() if x["periods"][0] == "ставка ЕТТ**"}
    require(
        quota_set == quotas["items"].keys() and len(quota_set) == 146 and len(quotas["pools"]) == 13,
        "TRQ mismatch",
    )
    require(
        quotas["pools"][-1]["annual"] == [3850] and len(quotas["pools"][-1]["codes"]) == 19, "Aluminium quota"
    )
    require(sum(counts.values()) == 13127, "Accepted code count")
    return dict(counts)


def normalized_title(text):
    return (
        "".join(x for x in text.lower().replace("º", "°") if x.isalnum())
        .replace("²", "2")
        .replace("³", "3")
        .replace("ё", "е")
    )


def descriptions(rows, items):
    issues = []
    for k, row in rows.items():
        if k not in items:
            continue
        v = items[k]
        text = row["label"]
        for note in v["markers"]:
            require(str(note) + ")" in text, k)
            text = text.replace(str(note) + ")", "", 1)
        if normalized_title(text) != normalized_title(v["label"]):
            issues.append(k)
    return issues


def scopes(raw):
    result = []
    for pair in raw.replace("ex ", "").replace(".", "").split(","):
        endpoints = list(map(compact, pair.split("-")))
        if len(endpoints) == 1:
            (key,) = endpoints
            require(len(key) in (4, 6), raw)
            result.append(key)
        else:
            start, end = endpoints
            require(len(start) == 4 and len(end) in (4, 6), raw)
            result.extend(str(n).zfill(4) for n in range(int(start), int(end[:4]) + 1))
    return result


def product_rules(doc):
    rules = []
    for p in (480, 481, 482):
        (table,) = [t for t in doc[p - 1].find_tables().tables if t.col_count == 4]
        for i, row in enumerate(table.extract()[2:], 3):
            raw, label, first, second = map(clean, row)
            if not raw:
                require(p == 482 and i == 3 and second == "otherwise worked to final shape", row)
                rules[-1]["second"] += " " + second
                rules[-1]["through"] = p
                continue
            review = raw in {"1516.202", "15172"}
            key = raw[:-1] if review else raw
            first = first.replace("С", "C")
            require(
                first in {"CC", "CTH", "CTSH", "QVC 40%", "CTSH + QVC 30%"}
                or first.startswith("CC, except from"),
                key,
            )
            require(second in ("N/A", "QVC 40%") or second.startswith("SO:"), second)
            rules.append(
                dict(
                    page=p,
                    row=i,
                    key=key,
                    scopes=scopes(key),
                    label=label,
                    review=review,
                    first=first,
                    second=second,
                    part="ex " in key,
                )
            )
    require(len(rules) == 32 and sum(r["review"] for r in rules) == 2, len(rules))
    require("ARTICLE 3.5" in pdf_words(doc, 458) and "40 percent" in pdf_words(doc, 458), "General rule")
    require(
        "101 percent" in pdf_words(doc, 460) and "1 The Parties" in pdf_words(doc, 460),
        "10 percent, raised 1",
    )
    return rules


def match_rules(rules, k):
    six = [i for i, r in enumerate(rules) if k[:6] in r["scopes"]]
    heads = [i for i, r in enumerate(rules) if k[:4] in r["scopes"]]
    # Heading-wide dairy exception depends on the exact product.
    if k.startswith("040390"):
        return heads + six
    # The exceptions in the milling group are enumerated in the next row.
    return six or heads


def dataset(paths, records, chapters):
    with fitz.open(paths[TREATY]) as doc:
        require(len(doc) == 574 and "EAEU SCHEDULES" in pdf_words(doc, 165), "Wrong direction")
        rules = product_rules(doc)
        q = trq(doc)
        offer = signed(doc)
    acts = decision(paths)
    tariff_rows, groups = tariff(paths, chapters)
    notes, code_notes = tariff_notes(paths, tariff_rows)
    wto, dates = kazakhstan(paths)
    counts = reconcile(offer, acts, tariff_rows, wto, q)
    require(
        counts
        == dict(
            unlisted_default=5330, matched_stages=5630, exclusion=1943, quota=146, archived=72, special=6
        ),
        counts,
    )
    wood = descriptions(wto, tariff_rows)
    require(len(wood) == 20 and all(k.startswith("44") for k in wood), "Check dimension wording")
    require(
        set(descriptions(acts, tariff_rows)) == {"7106910009", "7108120009", "7110110009"},
        "Implementing descriptions",
    )
    universe = sorted(offer.keys() | tariff_rows.keys())
    # The header is changed in December. Keep the old code and the two
    # successors. No automatic substitution or award of the old offer.
    require(
        all(k in tariff_rows and tariff_rows[k]["rate"] == "0" for k in ("8544700001", "8544700009"))
        and "8544700000" not in tariff_rows
        and "8544700000" in offer,
        "Decision 150",
    )
    items = {}
    for k in universe:
        items[k] = dict(
            signed=offer.get(k),
            cet=tariff_rows.get(k),
            board=acts.get(k),
            wto=wto.get(k),
            psr=match_rules(rules, k),
            quota=q["items"].get(k),
            wood_wording=k in wood,
        )
    require(
        len(items) == 13367 and {i for v in items.values() for i in v["psr"]} == set(range(len(rules))),
        "Missing scope",
    )
    return dict(
        direction="AE-EAEU-KZ",
        on="2026-12-29",
        entry="2026-10-06",
        chapters=chapters,
        counts=counts,
        headings=groups,
        notes=notes,
        classification_notes=code_notes,
        dates=dates,
        rules=rules,
        quotas=q["pools"],
        items=items,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--write", action="store_true", help="Replace local derived data after all checks pass."
    )
    args = parser.parse_args()
    paths, records, chapters = official(args.folder)
    book = dataset(paths, records, chapters)
    print(book["counts"])
    publish("eaeu-sources.json", records, args.write)
    publish("eaeu-checked.json.gz", book, args.write)


if __name__ == "__main__":
    main()
