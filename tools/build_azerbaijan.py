"""Reconcile Azerbaijan's inbound CEPA annex, Cabinet Decision 500 and amendments.

Offline only. Pass the evidence directory containing research/ and partner-az/.
No product classification, suffix interpolation or post-observation projection.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
import gzip
import json
import re
import fitz
from lxml import etree

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
INDEX = "161762b251b3dc65215dce5af1d3f50daf514e9b0716cf386925b8dabd51dff6"
ENTRY = "2026-04-15"
OBSERVED = "2026-12-29"
PAPERS = {
    "annex": (
        "research/AZ.pdf",
        "d601355bcda0401071422771453db9fbbc6c84ea3522dd6bc67fc53dbec93458",
        "https://economy.gov.az/storage/pdf/TarifCedvelleri.pdf",
        "Ministry of Economy · Annex 2A, Section C and schedule 2A-b",
        1269,
    ),
    "cepa": (
        "research/U-AZ.pdf",
        "d2f40785ef4fff8a4d5e1bc5c56f5d317a7645e8effd185f4f1cc215789c9366",
        "https://www.trade.gov.ae/documents/d/guest/uae_azerbaijan_cepa",
        "UAE Ministry of Foreign Trade · UAE–Azerbaijan CEPA, signed English text",
        222,
    ),
    "entry": (
        "research/commerce/AZ-trade.html",
        "0fe034ccfb216db1f7b2d86817f62fb21841fa33f811174f82d37c959ec8c9d4",
        "https://www.trade.gov.ae/de/web/guest/uae-azerbaijan-cepa",
        "UAE Ministry of Foreign Trade · entry into force, 15 April 2026",
        0,
    ),
    "approval": (
        "research/commerce/AZ-law.html",
        "aefad3a7835ce31e1c7aad4c12ed34ada2cdf5ba21a9e396b875b9439176e282",
        "https://president.az/az/articles/view/70472",
        "Azerbaijan · approval law, 17 October 2025",
        0,
    ),
    "start": (
        "research/commerce/AZ-start.html",
        "c9c065687fa7198885a58fc823122284c7db34ad3c3789c3e4836b7885f3316e",
        "https://economy.gov.az/az/post/3414/birlesmis-ereb-emirlikleri-ile-imzalanmis-herterefli-iqtisadi-terefdasliq-sazisi-quvveye-minib",
        "Ministry of Economy · implementation announcement, 26 May 2026",
        0,
    ),
    "directory": (
        "research/commerce/AZ-ministry.html",
        "457bd0344122e2a6a02cfd4fbbe08e5b79b70cedfc54a25eecfda0f2d0fcf6c9",
        "https://economy.gov.az/en/page/iqtisadi-sazisler/herterefli-ticaret-sazisleri",
        "Ministry of Economy · register of CEPA documents",
        0,
    ),
    "tariff": (
        "partner-az/public/tariff.html",
        "1a8cece48efd07a334adad0a3f4441b0bd9d5bb5b64d384a1281406459436462",
        "https://frameworks.e-qanun.az/37/f_37035.html",
        "Cabinet Decision 500 · XİF MN and import and export duties, consolidated through Decision 413",
        0,
    ),
    "basic": (
        "partner-az/public/basic.html",
        "e979dc7c2481a691a88501a9b1d062cb447380bf590b551574260a241a342fcc",
        "https://frameworks.e-qanun.az/26/f_26154.html",
        "Law 687-IVQ · customs tariff, Arts. 3–6 and 19–20",
        0,
    ),
    "law9": (
        "partner-az/public/law9.html",
        "9a0858272a2ba0d6845d32c7314021e778d1299dcee7216b7ad15b402d3ae6e4",
        "https://frameworks.e-qanun.az/61/f_61180.html",
        "Cabinet Decision 9 of 2026",
        0,
    ),
    "law39": (
        "partner-az/public/law39.html",
        "5859a234b622575796b84da4bec397eae93f93d3bb7dedf4c27c1ea6f3e408e2",
        "https://frameworks.e-qanun.az/61/f_61333.html",
        "Cabinet Decision 39 of 2026",
        0,
    ),
    "law119": (
        "partner-az/public/law119.html",
        "a464168db067fbc380608ca371f104f52dfc332e69c27f78bb5733cba4b40a0f",
        "https://frameworks.e-qanun.az/61/f_61727.html",
        "Cabinet Decision 119 of 2026",
        0,
    ),
    "law127": (
        "partner-az/public/law127.html",
        "6d4208687c94a1743303d1c619e601520675dbbe6fa6dbda5e286adc9e42bbce",
        "https://frameworks.e-qanun.az/61/f_61762.html",
        "Cabinet Decision 127 of 2026",
        0,
    ),
    "law141": (
        "partner-az/public/law141.html",
        "b7517bb89caf76391f9371345a1a3e96778f90ca376c0b228e768d9eec52614d",
        "https://frameworks.e-qanun.az/61/f_61830.html",
        "Cabinet Decision 141 of 2026",
        0,
    ),
    "law216": (
        "partner-az/public/law216.html",
        "ad2879ad5423f2a2b4adf2ef2409fb9d993cc6bb36862fcb83b7e839e97609f3",
        "https://frameworks.e-qanun.az/62/f_62230.html",
        "Cabinet Decision 216 of 2026",
        0,
    ),
    "law221": (
        "partner-az/public/law221.html",
        "02290445584919cf0ee0cf42972f570e92998dbacb4403d7170d07bb0fb19b6e",
        "https://frameworks.e-qanun.az/62/f_62235.html",
        "Cabinet Decision 221 of 2026",
        0,
    ),
    "law282": (
        "partner-az/public/law282.html",
        "f8ece9017684cfd9da1eb74b17cefbe426607eca237a330828861120f07648fe",
        "https://frameworks.e-qanun.az/62/f_62561.html",
        "Cabinet Decision 282 of 2026",
        0,
    ),
    "law311": (
        "partner-az/public/law311.html",
        "d1bcddaba4afa0064f04a8f5eef74d5aea1c921a6398fe7131f6e04e40423d4d",
        "https://frameworks.e-qanun.az/62/f_62646.html",
        "Cabinet Decision 311 of 2026",
        0,
    ),
    "law381": (
        "partner-az/public/law381.html",
        "a7cf396e2f340feace636a3ccfd6b0d48bf99970e269b997431e407ac6109544",
        "https://frameworks.e-qanun.az/62/f_62896.html",
        "Cabinet Decision 381 of 2026",
        0,
    ),
    "law411": (
        "partner-az/public/law411.html",
        "e0410dd26a672e0b75074a4f21fc7971260361e58c0c8eba1e7653f5492e0e8b",
        "https://frameworks.e-qanun.az/63/f_63066.html",
        "Cabinet Decision 411 of 2026",
        0,
    ),
    "law413": (
        "partner-az/public/law413.html",
        "47329ea06c0b6f7d89de087765324a8e9da10ebd48094e486fdf6901f65dca18",
        "https://frameworks.e-qanun.az/63/f_63067.html",
        "Cabinet Decision 413 of 2026",
        0,
    ),
}


def ensure(ok, why):
    if not ok:
        raise ValueError(why)


def digest(buf):
    return sha256(buf).hexdigest()


def packed(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def reviewed(root):
    """Validate the stored public bytes before parsing, even for linked notices."""
    papers = {}
    for key, (name, pin, url, title, pages) in PAPERS.items():
        with (root / name).open("rb") as stream:
            h = sha256()
            while block := stream.read(1 << 20):
                h.update(block)
        ensure(h.hexdigest() == pin, "Source changed: " + key)
        papers[key] = dict(url=url, title=title, sha256=pin)
        if pages:
            with fitz.open(root / name) as book:
                ensure(len(book) == pages, "Document extent changed: " + key)
            papers[key]["pages"] = [1, pages]
    ensure(b"15 April 2026" in (root / PAPERS["entry"][0]).read_bytes(), "Entry date missing")
    return papers


def tariff_cells(book):
    """Read the four columns from the PDF's horizontal grid, avoiding wrapped-cell leakage."""
    import bisect

    for n in range(429, 1270):
        page = book[n - 1]
        edges = sorted(
            {
                round(y, 1)
                for item in page.get_cdrawings()
                for x, y, u, v in (item["rect"],)
                if 43 <= x < 60 and 110 <= u - x and y > 100 and v - y < 2
            }
        )
        cells = [[[], [], [], []] for _ in edges]
        for x, y, u, v, s, *_ in page.get_text("words"):
            level = (y + v) / 2
            if level < 104 or level > 574 or x < 43:
                continue
            pos = bisect.bisect_right(edges, level) - 1
            if pos < 0:
                raise ValueError((n, edges[:3], s[:15], level))
            col = bisect.bisect_right((179.5, 471, 673.5), (x + u) / 2)
            cells[pos][col].append(s)
        for i, line in enumerate(cells, 1):
            if any(line):
                if n == 462 and not line[0] and line[3][:1] == ["olmaqla,"]:
                    line = [[], sum(line[1:], []), [], []]  # merged descriptive subheading
                yield [n, i, *(" ".join(col) for col in line)]


def words(el):
    return " ".join("".join(el.itertext()).split()).replace("\x96", "–").replace("\x97", "—")


def legal_tables(html):
    rows = []
    texts = []
    notes = defaultdict(list)
    table = 0
    row = 0
    note = None
    tab_depth = 0
    for event, el in etree.iterparse(
        str(html),
        html=True,
        encoding="windows-1251",
        events=("start", "end"),
        tag=("p", "td", "tr", "table", "div", "a", "s"),
        no_network=True,
    ):
        tag = el.tag
        if event == "start":
            if tag == "div" and (m := re.fullmatch(r"edn(\d+)", el.get("id", ""))):
                note = int(m[1])
            elif tag == "table":
                tab_depth += 1
                if note is None:
                    table += 1
                row = 0
            elif tag == "tr" and note is None:
                row += 1
            continue
        if tag == "div" and re.fullmatch(r"edn(\d+)", el.get("id", "")):
            note = None
        elif tag == "table":
            tab_depth -= 1
            el.clear()
        elif tag == "p" and (not tab_depth or note):
            t = element(el)
            if t[0] or t[1] or t[2]:
                if note:
                    notes[note].append(t)
                else:
                    texts.append((table, *t))
            el.clear()
        elif tag == "tr" and note is None:
            cells = [element(c) for c in el.iterchildren("td")]
            rows.append([table, row, tab_depth, cells])
            el.clear()
    return rows, texts, notes


def element(n):
    refs = []
    deleted = []
    for node in n.xpath(".//s|.//a"):
        href = node.get("href", "")
        if node.tag == "a":
            if not (m := re.fullmatch(r"#_edn(ref)?(\d+)", href)):
                continue
            if not m[1]:
                refs.append(int(m[2]))
        else:
            deleted.append(words(node))
        node.clear(keep_tail=True)
    return words(n), refs, deleted


def stripped(code):
    return "".join(code.split("*", 1)[0].split())


def dash_name(v):
    prefix = re.match(r"(?:[–—]\s*|-(?!\s*\d+º)\s+)*", v)[0]
    level = sum(1 for ch in prefix if ch in "-–—")
    return level, v[len(prefix) :].strip()


def normal(v):
    return "".join(v.casefold().split()).replace("–", "-").replace("‐", "-")


def branch(records):
    """Resolve a tariff item to its coded and uncoded parent descriptions.

    A residual item also depends on its preceding siblings. Do not borrow
    either a nominal rate or a descriptive qualifier from the adjacent item.
    """
    levels = []
    result = {}
    for raw, name, source in records:
        code = stripped(raw)
        if code and (not code.isdigit() or len(code) not in (4, 6, 8, 9, 10)):
            continue
        if not name or not code and not name.startswith(("–", "-", "—")):
            continue
        level, desc = dash_name(name)
        if len(code) == 4 or not level:
            levels = []
        levels = levels[: level + 1]
        while len(levels) <= level:
            levels.append([])
        node = (code, desc, source)
        levels[level].append(node)
        if len(code) == 10:
            ensure(code not in result, "Repeated tariff item " + code)
            parents = [x[-1] for x in levels if x]
            bad = (
                any(not x for x in levels)
                or any(parent[0] and not code.startswith(parent[0]) for parent in parents)
                or any(len(c) == 10 or not code.startswith(c) for c, _, _ in parents[:-1])
            )
            siblings = [
                [(a, b) for a, b, _ in x[:-1]] if x and normal(x[-1][1]).startswith("digər") else []
                for x in levels
            ]
            result[code] = (parents, siblings, bad)
    return result


def scope_issues(first, second):
    aa, ab, ac = first
    ba, bb, bc = second
    flags = []
    if ac or bc:
        flags.append("structure")
    if normal(aa[-1][1]) != normal(ba[-1][1]):
        flags.append("truncated" if normal(ba[-1][1]).startswith(normal(aa[-1][1])) else "description")
    if [(k, normal(d)) for k, d, _ in aa[:-1]] != [(k, normal(d)) for k, d, _ in ba[:-1]]:
        flags.append("parent_scope")
    if [[(k, normal(d)) for k, d in x] for x in ab] != [[(k, normal(d)) for k, d in x] for x in bb]:
        flags.append("residual")
    return flags


def check_index(grid):
    raw = gzip.decompress((DATA / "AZ.json.gz").read_bytes())
    ensure(digest(raw) == INDEX, "Unexpected AZ index")
    index = json.loads(raw)
    cells = [r for r in grid if r[5]]
    ensure(len(cells) == len(index) == 10573, "Schedule extent")
    columns = defaultdict(lambda: [[], [], []])
    for rec, old in zip(cells, index, strict=True):
        p, i, r, _, base, cat = rec
        k, n, prior, c, series, warning = old
        ensure(
            (stripped(r), p, cat) == (k, n, c) and cat in ("EX", "E(0)") and not series,
            "Wrong treaty code or category: " + k,
        )
        num = bool(re.fullmatch("0|5|15", base))
        ensure(
            base and ((prior == base and not warning) if num else (not prior and warning == "terms")),
            "Wrong basic amount: " + k,
        )
        columns[p][0].append(k)
        columns[p][1].append(base)
        columns[p][2].append(cat)
    # Reproduce the separate PDFium reader's code, base and category columns.
    out = [(p, c, "".join("".join(b).split()), "".join(s)) for p, (c, b, s) in columns.items()]
    signature = digest(packed(out))
    ensure(
        signature == "93bc55154c7e353a37602f05d999a690c9b41fbe455cc3a49e535b9796679821",
        "Independent tariff reading differs",
    )
    return signature


def decisions(root):
    """Bibliography 75–86 in the consolidated register. Use the amending
    acts separately for day boundaries, future notices and replaced codes.
    """
    changed = {}
    for n, count in (
        (9, 104),
        (39, 139),
        (119, 18),
        (127, 4),
        (141, 4),
        (216, 15),
        (221, 0),
        (282, 201),
        (311, 1),
        (381, 10),
        (411, 8),
        (413, 18),
    ):
        tab, ps, _ = legal_tables(root / PAPERS["law" + str(n)][0])
        txt = " ".join(r[1] for r in ps)
        ensure(re.search(r"№\s*" + str(n) + r"\b", txt) and "500 nömrəli" in txt, "Wrong amendment")
        keys = sorted({stripped(v) for v in re.findall(r"(?<!\d)\d{4}\s?\d{2}\s?\d{3}\s?\d(?!\d)", txt)})
        ensure(len(keys) == count, "Amendment coverage changed: " + str(n))
        if n == 127:
            ensure("2026-cı il mayın 1-dən" in txt and len(tab) == 12, "Oil transition")
            changed["127_children"] = {
                stripped(r[3][0][0]): [x[0] for x in r[3]] for r in tab if len(stripped(r[3][0][0])) == 10
            }
        if n == 381:
            ensure(
                "90 (doxsan)" in txt and "30 (otuz)" in txt and "1.3-cü" in txt, "Two dates in Decision 381"
            )
        if n == 411:
            ensure("30 (otuz)" in txt, "Decision 411 commencement")
        if n == 221:
            ensure("QRUP 99" in txt and not tab, "No priced chapter 99 line")
        changed[str(n)] = keys
    ensure(changed["119"] == changed["413"], "Fuel scope changed")
    return changed


def law(root, changes):
    table, paras, notes = legal_tables(root / PAPERS["tariff"][0])
    ensure(
        len(notes) == 1194 and len(table) == 17219 and all(d == 1 for t, i, d, r in table),
        "Consolidated law structure",
    )
    ensure(any(v == "QRUP 99" for t, v, *_ in paras), "Chapter 99 notice")
    for seq, n in enumerate((9, 39, 119, 127, 141, 216, 221, 282, 311, 381, 411, 413), 75):
        ensure(
            any(
                t == 95 and v.startswith(str(seq) + ". ") and f"2026-cı il tarixli {n} nömrəli" in v
                for t, v, *_ in paras
            ),
            "Decision bibliography",
        )
    headers = {
        t
        for t, i, d, row in table
        if len(row) >= 4
        and row[3][0].startswith("Tarif dərəcəsi")
        and row[2][0].replace(" ", "") == "Əlavəölçüvahidi"
    }
    exports = {t for t, v, *_ in paras if "ixrac gömrük rüsumlarının dərəcələrini göstərir" in v}
    ensure(len(headers) == 83 and len(exports) == 10, "Table legends")
    cells = []
    check = []
    future = {}
    for t, i, d, r in table:
        if t not in headers or len(r) < 4:
            continue
        x, v, u, a = tuple(c[0] for c in r[:4])
        refs = sorted({n for col in r for n in col[1]})
        code = stripped(x)
        if re.fullmatch(r"\d{10}", code):
            ensure(
                all(n in notes for n in refs) and not any(c[0] for c in r[4:]),
                "Extra column or lost amendment",
            )
            check.append([code, t, i, v, u, a])
            if "*" in x:
                if code in changes["381"] and "fevralın 11-dən" in x:
                    future[code] = ["381", "2027-02-11"]
                elif code in changes["411"] and "yanvarın 14-dən" in x:
                    future[code] = ["411", "2027-01-14"]
                else:
                    raise ValueError("Unverified future notice")
            if "*" in a:
                ensure(t in exports and re.fullmatch(r"(?:0|5|15) \([^()]*\*\)", a), "Export annotation")
            if code in changes["127_children"]:
                ensure([x, v, u, a] == changes["127_children"][code], "Oil split")
        cells.append([t, i, x, v, u, a, refs])
    signature = digest(packed(check))
    ensure(
        signature == "9937a2045114b5a7dd85f86957b4b4ee508a0fc3acff6250c6bd8c59572c8967",
        "Independent law reading differs",
    )
    ensure(len(future) == 16 and sum("*" in x[5] for x in check) == 272, "Dated annotations")
    return cells, notes, future, signature


def prior_oils(goods, notes, changes):
    """Recover the four old lines only from the expressly marked former
    text. The new split is evidence of a change, never an automatic mapping.
    """
    rolled = []
    links = {}
    for row in goods:
        t, i, x, v, u, a, refs = row
        if stripped(x) in changes["127_children"]:
            continue
        if t == 18 and (note := next((n for n in refs if n in (172, 173, 175, 177)), None)):
            earlier = notes[note]
            ensure(
                "1 may 2026" in earlier[0][0] and "Əvvəlki redaksiyada" in earlier[-5][0], "Former redaction"
            )
            original = [r[2][0] for r in earlier[-4:]]
            k = stripped(original[0])
            ensure(k in changes["127"] and k[:-1] == stripped(x) and original[3] == "15", "Oil predecessor")
            row = [t, i, *original, [note]]
            links[k] = note
        rolled.append(row)
    ensure(len(links) == 4 and len(changes["127_children"]) == 8, "Split scope")
    return [row for row in rolled if row[0] == 18], links


def extract(cells, domestic):
    nodes = branch((x[2], x[3], x) for x in cells)
    out = {}
    for k, (parents, _, bad) in nodes.items():
        p, i, _, text, *values = parents[-1][2]
        outline = [] if bad else [[a, b] for a, b, _ in parents[:-1]]
        if domestic:
            unit, raw, refs = values
            out[k] = [p, i, text, unit, raw, refs, outline]
        else:
            base, category = values
            out[k] = [p, i, text, base, category, outline]
    return nodes, out


def build(root):
    sources = reviewed(root)
    changes = decisions(root)
    national, notes, future, law_hash = law(root, changes)
    _, texts, _ = legal_tables(root / PAPERS["basic"][0])
    ensure(
        all(
            any(s.startswith(k) for _, s, *_ in texts)
            for k in ("3.5.", "4.1.1.", "4.1.2.", "19.4.", "20.0.31.")
        ),
        "Customs Tariff Law",
    )
    old, links = prior_oils(national, notes, changes)
    with fitz.open(root / PAPERS["annex"][0]) as book:
        grid = list(tariff_cells(book))
        sheet_hash = check_index(grid)
    with fitz.open(root / PAPERS["cepa"][0]) as book:
        words = [
            " ".join(book[p - 1].get_text().split())
            for p in (9, 10, 18, 19, 20, 21, *range(35, 40), 221, 222)
        ]
        ensure(
            "Annex 2A-b" in words[0] and "20% of the ex-works" in words[4] and "CTSH + QVC 30%" in words[10],
            "Rules moved",
        )
        rules_hash = digest(packed(words))
    a, annex = extract(grid, False)
    b, current = extract(national, True)
    c, replaced = extract(old, True)
    intersection = set(annex) & set(current)
    ensure((len(a), len(b), len(intersection)) == (10573, 10727, 10458), "Unexpected reconciliation")
    rows = []
    for k in sorted(set(annex) | set(current)):
        if k in intersection:
            flags = scope_issues(a[k], b[k])
        elif k in current:
            flags = ["no_annex_link"]
        else:
            flags = ["not_in_edition"]
        if k in ("2523100001", "2523100009"):
            flags.append("annex_star")
        if k in ("8703800002", "4804119000", "5705008009"):
            flags.append("base_conflict")
        rows.append([k, annex.get(k), current.get(k), flags])
    earlier = {k: [replaced[k], scope_issues(a[k], c[k])] for k in links}
    ensure(all(len(k) == 10 for k in earlier), "Oil rules")
    changes["127_children"] = sorted(changes["127_children"])
    pin = digest(packed(rows))
    ensure(
        pin == "df91df7af5ece690a2a76250e71da4f3e42fe1c58286ca910c7dae5293188f15",
        "Unexpected reconciled hash " + pin,
    )
    registry = dict(
        schema=1,
        partner="AZ",
        direction="AE exports",
        entry=ENTRY,
        observed=OBSERVED,
        index_sha256=INDEX,
        rows_sha256=pin,
        independent_schedule_sha256=sheet_hash,
        independent_domestic_sha256=law_hash,
        rule_pages_sha256=rules_hash,
        sources=sources,
        columns=dict(
            item=["code", "treaty", "national", "controls"],
            treaty=["page", "grid_row", "description", "base", "category", "parents"],
            national=["table", "row", "description", "unit", "rate", "notes", "parents"],
        ),
        superseded=earlier,
        changes=changes,
        future=future,
    )
    return registry, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--write", action="store_true", help="Write only the two supplements after reconciliation"
    )
    args = parser.parse_args()
    register, rows = build(args.root.resolve())
    for name, value in (("az-sources.json", register), ("az-checked.json.gz", rows)):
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
