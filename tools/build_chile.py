"""Rebuild Chile's inward schedule, Customs concordance and origin rule index.

python tools/build_chile.py --research PATH [--write]
python tools/build_chile.py --research PATH --customs-only --recheck PATH_TO_30_DEC
The folder has CL-master.pdf + CL-PSR.pdf and cl/ for the remaining
downloads, all with same-name .json receipts. Offline. An approved edition
pins the source bytes and the release manifest pins the logical output.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from email.utils import parsedate_to_datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import openpyxl

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
HASHES = {
    "CL-master.pdf": "f15a5f54c291f98c32794069cd985248097fc6d7bd03d13c063b97b33194ffe7",
    "CL-PSR.pdf": "f4968617edea19d5092d1e7c8983b1495d1fc7a1471d079e6278601c56c83b36",
    "pro-ch3.pdf": "e53a08c18e1e885202cabb897118a13060a5f2636bfd53d8e29780aeb3e52b1f",
    "pro-proof.pdf": "ad6e9c4b8043358442b586c9652beb061faa9282719c855c37156ab1f275a966",
    "gazette.pdf": "2d7481701f1824c4b4a054224c9a5c72b8254dc83605256a50f0940f15099731",
    "bcn-4771.pdf": "9f3a7a47c738894cda59f6f8c246cff6b9354317fe1736cde72d765719b924fe",
    "aduana.html": "9d562c9fb230e88fba2d26cc756ef71b3f64d3ff7c1e0f94b9a46c0f01473f83",
    "arancel.xlsx": "17daf6000af21a0a3537b9b594dd2831a29846ee7761b36ea68ef6ad52a24849",
    "items22.xlsx": "e96981ea6a738e40935dd68b709b18e1e14c7bcf595f4802f4b9f286cae003b5",
    "s-1.xlsx": "d8802c4c7f66ec946f5e2a27dd873b714318f66b553be55c2abe6feea5ded62f",
    "s-2.xlsx": "bb71b574846da0009f1ec40605df5a0b368034345f7f2996a33a961ea3cc09ee",
    "s-3.xlsx": "5e17fe557af11a0944aeeac70dcbc05025c83d365fd2374c6c751db8a72fd03f",
    "s-4.xlsx": "57fb3ce8e14be40a258426980858389351fef0366578d758f1529e46fefe2738",
    "s-5.xlsx": "511e401f905cf12ae43fe38dba1122cb4970add465350b4e61eed5e08be1f120",
    "s-6.xlsx": "d1f5c5d87051b8e34912c55c434b61bec7af8b382068b73030b3e89a61728f21",
    "s-7.xlsx": "f04861ec2576a37dcff501e7ddcce7ab1a79f541ed9b3560fa4e764697248d75",
    "s-8.xlsx": "3fc4ce6c772391e50042e91a9c19745d4e6c2882cfe04917aa8ee5e6eb073e28",
    "s-9.xlsx": "82e9cfeb24298ba8d1f5d3d7047e5494e76c92abc076963f84e296dedffd9891",
    "s-10.xlsx": "f5660f5504c69843b49e6cc0a7ff2b6586033ad52f76305a38ba7d33dcd765e2",
    "s-11.xlsx": "d3c466d2be104b2062a154c86d4f05b442474ec46ad93eaa0ab9e564cd8e63fe",
    "s-12.xlsx": "60a6dfda7a8b0fe84590e03b2c4c761a2eeff7d2241b04d389d709da95790a8e",
    "s-13.xlsx": "199c27873b4e2c343291510e5e088e2c8bc364af78cc54cddc3b39cf925b503b",
    "s-14.xlsx": "81fabf6d7f8fa345257ce213c316f87d2a61910f7549f23477637d3cae79db95",
    "s-15.xlsx": "6198f828cc560c8dac8551afcb5de9453eecf432ce41dd832ec72ba3eb6d3a9f",
    "s-16.xlsx": "021c79178814cbcbeb7d56357a6fd5912ddac76f02695e85d2ccbe865a205495",
    "s-17.xlsx": "83117470baadfe923856bc6e36c868efe726d839544b0e430312c30242a5e3e4",
    "s-18.xlsx": "8d6c472d9183ab3e00894d57755e46c9e9861b3a73944bbb7524355bf297e0fa",
    "s-19.xlsx": "08f1c8cae4d2a2452e0c49374ace33d992262b3202d7f1a9e93d2b2648ecd982",
    "s-20.xlsx": "29f7a2052432846cdeb1aa625cd12ce1821351226adbb08b88cfc59ec6f6bbe4",
    "s-21.xlsx": "bd644950ac4bd5cb9bfbb270b2f2effeb6522a9fd516646117004dcafd031e09"
}
TITLES = {
    "CL-master.pdf": "SUBREI · CEPA, Chile Annex 2A and Chapter 3",
    "CL-PSR.pdf": "ProChile · Annex 3A, product-specific rules",
    "pro-ch3.pdf": "ProChile · Chapter 3, origin",
    "pro-proof.pdf": "ProChile · Annex 3B, certificate and field instructions",
    "gazette.pdf": "Diario Oficial · Decree 142 (entry into force)",
    "bcn-4771.pdf": "Chile Customs · Resolution 4771 (published extract)",
    "aduana.html": "Chile Customs · tariff publications",
    "arancel.xlsx": "Chile Customs · national workbook 2023",
    "items22.xlsx": "Chile Customs · earlier item list 2022, concordance only",
    **{f"s-{i}.xlsx": f"Chile Customs · separate section {i}" for i in range(1, 22)}
}


def require(condition, detail):
    if not condition:
        raise ValueError(str(detail)[:400])


def digest(v):
    return hashlib.sha256(v).hexdigest()


def clean(v):
    return "" if v is None else " ".join(str(v).split())


def comparable(v):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", v.casefold()))


def receipts(folder, *, customs_only=False):
    paths, sources = {}, {}
    for file, expected in HASHES.items():
        if customs_only and file != "aduana.html" and not file.endswith(".xlsx"):
            continue
        path = (folder if file.startswith("CL-") else folder / "cl") / file
        receipt = json.loads(path.with_suffix(path.suffix + ".json").read_bytes())
        require(digest(path.read_bytes()) == expected == receipt["sha256"], file)
        url = receipt["url"]
        require(re.fullmatch(r"https://(?:www\.(?:subrei\.gob|prochile\.gob|aduana|diariooficial\.interior\.gob)|nuevo\.leychile)\.cl/.*", url), url)
        paths[file] = path
        sources[file] = dict(file=file, title=TITLES[file], url=url, sha256=expected,
            retrieved=receipt.get("retrieved") or receipt["date"], size=path.stat().st_size)
        if file.endswith(".pdf"):
            import fitz
            with fitz.open(path) as pdf:
                sources[file]["pages"] = len(pdf)
    verify_edition(paths, sources)
    return paths, sources


def verify_edition(paths, sources):
    """Distinguish Customs' in-force tariff from its archived 2022 list."""
    publication = paths["aduana.html"].read_text(encoding="utf8")
    require("<h1 class=\"titular\">Arancel Aduanero Vigente</h1>" in publication, "publication heading")
    start = "Vigente a partir del 1° de enero de 2023"
    end = "Vigente entre el 1° de enero y el 31 de diciembre de 2022"
    require(publication.count(start) == publication.count(end) == 1, "edition boundaries")
    current, previous = publication.split(start)[1].split(end)
    for file in ("arancel.xlsx", *(f"s-{n}.xlsx" for n in range(1, 22)), "items22.xlsx"):
        source = sources[file]
        href = source["url"].removeprefix("https://www.aduana.cl")
        require(href.startswith("/aduana/site/docs/"), file)
        require((href in current, href in previous) == (file != "items22.xlsx", file == "items22.xlsx"), file)
        require(source["retrieved"] == sources["aduana.html"]["retrieved"] == "2026-12-29", file)


def recheck_edition(folder, paths, sources):
    """Verify every re-observed public file, including server dates and the in-force locator."""
    original = paths["aduana.html"].read_text(encoding="utf8")
    active = original.split("Vigente a partir")[1].split("Vigente entre")[0]
    for file in ("aduana.html", "arancel.xlsx", *(f"s-{n}.xlsx" for n in range(1, 22))):
        path = folder / file
        receipt = json.loads(path.with_suffix(path.suffix + ".json").read_bytes())
        data = path.read_bytes()
        require(receipt["url"] == sources[file]["url"], file)
        require(parsedate_to_datetime(receipt["observed"]).date().isoformat() ==
                receipt["retrieved"] == "2026-12-30", file)
        expected = ("2ce994757783eadc020c6c023e6589487d8da0c56123b1166172fa303809cc57"
                    if file == "aduana.html" else sources[file]["sha256"])
        require(digest(data) == receipt["sha256"] == expected, file)
        if file == "aduana.html":
            current = path.read_text(encoding="utf8")
            require("Arancel Aduanero Vigente" in current and
                    current.split("Vigente a partir")[1].split("Vigente entre")[0] == active, file)
    print("Rechecked current Customs section and 22 identical workbook hashes on 2026-12-30.")


def text(doc, page):
    return clean(doc[page - 1].get_text())


def lines(how, path):
    import fitz
    import pdfplumber
    pages = list(range(24, 459))
    first = how == "fitz"
    rows = defaultdict(list)
    last = None
    with (fitz.open(path) if first else pdfplumber.open(path, pages=pages)) as doc:
        for p in pages:
            page = doc[p - 1] if first else doc.pages[p - 24]
            tables = page.find_tables().tables if first else page.find_tables()
            require(tables and (not first or len(tables) == 1), (p, how))
            rows_on_page = tables[0].extract()
            if len(tables) > 1:
                # pdfplumber sees 782 inner single-column text boxes.
                # Ignore one only after matching its entire content.
                outer = ["".join(clean(v).split()) for row in rows_on_page for v in row]
                for table in tables[1:]:
                    part = table.extract()
                    require(all(len(row) == 1 for row in part), p)
                    inner = "".join("".join(clean(r[0]).split()) for r in part)
                    require(any(inner in v for v in outer), (p, inner))
            for pos, raw in enumerate(rows_on_page, start=1):
                cells = [clean(x) for x in raw if clean(x)]
                if not cells or pos == 1 and cells[0] == "Código SA" or cells == ["años siguientes"]:
                    continue
                if re.fullmatch(r"\d{4}\.\d{4}", cells[0]):
                    last = cells[0].replace(".", "")
                    require(last not in rows, (last, p))
                else:
                    require(last and p >= 455 and len(cells) <= 2, (p, pos, cells))
                rows[last].append((p, pos, cells))
            if not first:
                page.close()
    return rows


def reduce_cells(code, segments, target):
    p, pos, cells = segments[0]
    tail = " ".join(x[2][0] for x in segments[1:])
    kind = "direct"
    if len(cells) in (13, 14):
        require(cells[0] == cells[1] and cells[-10::2] == cells[-9::2], (code, cells))
        desc = cells[2:-10]
        label = clean(desc[-1] + " " + tail)
        require(len(desc) == 1 or label == desc[0], (code, desc))
        cells, kind = [cells[0], label] + cells[-10::2], "twin"
    else:
        cells = list(cells)
        cells[1] = clean(cells[1] + " " + tail)
    if len(cells) == 8:
        if cells[1] == cells[2]:
            require(code in {"12119080", "96180000"}, code)
            cells.pop(2)
            kind = "description"
        else:
            require(cells[-2:] == ["0%", "0%"], (code, cells))
            cells.pop()
            kind = "final"
    require(len(cells) in (4, 7), (code, cells))
    cat = cells[3]
    line = [code, p, cells[2].rstrip("%").replace("-", ""), cat,
            [c.rstrip("%") for c in cells[4:]], "terms" if cat == "EX" else ""]
    require(line == target, (line, target))
    if cat == "EX":
        require(not line[2] and not line[4], code)
    else:
        # Recompute all 26,091 printed cells from the stated margins.
        discounts = {"E(0)": ("100",) * 3, "E(3)": ("33.3", "66.7", "100")}[cat]
        for rate, margin in zip(line[4], discounts, strict=True):
            due = Decimal(line[2]) * (100 - Decimal(margin)) / 100
            require(due.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) == Decimal(rate), code)
    return dict(label=cells[1], page=p, row=pos, layout=kind, category=cat,
                base=line[2], periods=line[4], continuation=[s[:2] for s in segments[1:]])


def read_sheet(path, earlier=False):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    entries, headers = {}, {}
    try:
        for n, row in enumerate(wb.worksheets[0].values, 1):
            if not earlier and re.fullmatch(r"\d{2}\.\d{2}", clean(row[0])):
                headers[clean(row[0]).replace(".", "")] = [n, clean(row[2])]
            vals = row if earlier else row[1:]
            if not re.fullmatch(r"\d{4}\.\d{4}", clean(vals[0])):
                continue
            k = clean(vals[0]).replace(".", "")
            if not "01" <= k[:2] <= "97":
                continue
            require(k not in entries, (path, n, k))
            entries[k] = [n, *(clean(x) for x in vals[1:5])]
    finally:
        wb.close()
    return entries, headers


def workbook(paths, data):
    full, headers = read_sheet(paths["arancel.xlsx"])
    sections = {}
    for i in range(1, 22):
        part, _ = read_sheet(paths[f"s-{i}.xlsx"])
        require(not (sections.keys() & part.keys()), i)
        sections.update({k: [i, *row] for k, row in part.items()})
    old, _ = read_sheet(paths["items22.xlsx"], True)
    require(full.keys() == data.keys() == sections.keys(), (len(full), len(sections)))
    require(len(old) == 8731 and len(old.keys() - full.keys()) == 19 and len(full.keys() - old.keys()) == 26, "2022")
    require([k for k, row in full.items() if k in old and old[k][3] != row[3]] == ["88061000"], "earlier duties")
    for k, row in full.items():
        n, label, unit, general, stat = row
        sec, pos, other, *extra = sections[k]
        require(comparable(label) == comparable(other) and row[2:] == extra, (k, row, sections[k]))
        require(general in {"6", "0"} and data[k]["base"] in ("", general), (k, general))
        h = headers.get(k[:4])
        require(h and h[0] < n or k.endswith("0000"), (k, h))
        data[k]["customs"] = dict(row=n, section=sec, section_row=pos, duty=general,
            unit=unit, statistical=stat, label=label, heading=h,
            earlier="absent" if k not in old else "different" if old[k][3] != general else "aligned",
            label_issue=comparable(label) != comparable(data[k]["label"]))
    return {k: old[k] for k in old if k not in full or old[k][3] != full[k][3]}


def scope(selector):
    form = selector.removeprefix("Ex ").replace("–", "-")
    groups = re.findall(r"(\d{4})(?: - (\d{4}))?", form)
    require(groups and not re.sub(r"(?:\d{4}| |y|,|-)", "", form), form)
    return [f"{j:04d}" for a, b in groups for j in range(int(a), int(b or a) + 1)]


def verify_origin(paths):
    import fitz
    import pdfplumber
    with fitz.open(paths["CL-master.pdf"]) as cl, fitz.open(paths["CL-PSR.pdf"]) as psr, \
         fitz.open(paths["pro-ch3.pdf"]) as ch, pdfplumber.open(paths["CL-PSR.pdf"]) as independent:
        require(len(cl) == 1193 and len(psr) == 8 and len(ch) == 31, "editions")
        require("LISTA DE COMPROMISOS ARANCELARIOS DE CHILE" in text(cl, 21)
                and "ANEXO 2B LISTA DE COMPROMISOS ARANCELARIOS DE LOS EAU" in text(cl, 459),
                "direction")
        for part, start in ((psr, 863), (ch, 876)):
            require(all(text(part, n + 1) == text(cl, start + n) for n in range(len(part))), start)
        controls = {9: "si, y mientras que, esta sea menor", 22: "1 de enero de 2023",
                    23: "E(3) 33,3% 66,7% 100%", 865: "cinco puntos porcentuales",
                    868: "20% del Valor Ex-Works", 881: "en la lista del Anexo 3A",
                    883: "15% del valor ExWorks", 888: "15 % del precio franco fábrica",
                    892: "validez de un año", 904: "no menor a cinco años",
                    1190: "el texto en inglés prevalecerá", 1191: "Sector de Recursos Energéticos"}
        for p, phrase in controls.items():
            require(phrase in text(cl, p), (p, phrase))
        rules = []
        for p in range(6, 9):
            rows = psr[p-1].find_tables().tables[0].extract()
            paired = independent.pages[p-1].find_tables()[0].extract()
            def slim(table):
                return [[re.sub(r"\s", "", clean(x)) for x in row] for row in table]
            require(slim(rows) == slim(paired), p)
            for n, row in enumerate(rows, 1):
                key, label, left, right = map(clean, row)
                if p == 6 and n <= 3 or not any(row):
                    continue
                if not key:
                    prev = rules[-1]
                    require((p, prev["key"]) in [(7, "Ex 0710 - 0712"), (8, "1510 - 1515")], row)
                    prev["label"] = clean(prev["label"] + " " + label)
                    prev["left"] = clean(prev["left"] + " " + left)
                    prev["through"] = p
                    continue
                if right == "N/A" and left.startswith("Todos los"):
                    kind = "obtained"
                elif right.startswith("Separación"):
                    kind = "metals"
                elif right == "VCR 40%":
                    kind = "scope" if key.startswith("Ex") else (
                        "combined" if left == "CSP + VCR 30%" else
                        "refining" if left.startswith("CSP (") else
                        "textiles" if left.startswith("CC +") else
                        "coffee" if left.startswith("CSP u OE") else
                        "shift" if left == "CSP" else "")
                else:
                    kind = ""
                require(kind, row)
                rules.append(dict(key=key, page=p, row=n, kind=kind, through=p,
                                  label=label, left=left, right=right, headings=scope(key)))
        require(len(rules) == 32 and all(r["label"] and r["left"] and r["right"] for r in rules), len(rules))
    with fitz.open(paths["gazette.pdf"]) as decree, fitz.open(paths["pro-proof.pdf"]) as proof, \
         fitz.open(paths["bcn-4771.pdf"]) as notice:
        require("entrará en vigor el 24 de noviembre de 2025" in text(decree, 1), "start")
        require("4771 EXENTA" in text(notice, 1) and "Emiratos Árabes Unidos" in text(notice, 1), "notice")
        require(all(k in text(proof, 3) for k in ("WO", "CTC", "RVC", "SO", "COMBO", "PE")), "field 9")
    return rules


def publish(name, data, write):
    raw = (json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    p = DATA / name
    if write:
        p.write_bytes(gzip.compress(raw, mtime=0) if name.endswith(".gz") else raw)
    else:
        content = p.read_bytes()
        require((gzip.decompress(content) if name.endswith(".gz") else content) == raw, name)
    print(name, digest(raw), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--research", required=True, type=Path)
    parser.add_argument("--recheck", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--customs-only", action="store_true")
    args = parser.parse_args()
    paths, sources = receipts(args.research, customs_only=args.customs_only)
    if args.recheck:
        recheck_edition(args.recheck, paths, sources)
    if args.customs_only:
        registered = json.loads((DATA / "cl-sources.json").read_bytes())
        require(all(row == registered[file] for file, row in sources.items()), "Customs register")
        pack = json.loads(gzip.decompress((DATA / "cl-checked.json.gz").read_bytes()))
        rows = pack["items"]
        expected = {k: row.pop("customs") for k, row in rows.items()}
        old = workbook(paths, rows)
        require(old == pack["earlier"] and len(rows) == 8738, "historical reconciliation")
        require(all(row["customs"] == expected[k] for k, row in rows.items()), "Customs workbook")
        print("Checked 8,738 tariff lines against 21 sections, effective 2023 edition observed on 2026-12-29.")
        return
    rules = verify_origin(paths)
    print("Checked 8 annex and 31 origin pages, 32 selectors", flush=True)
    original = json.loads(gzip.decompress((DATA / "CL.json.gz").read_bytes()))
    codes = {row[0]: row for row in original}
    data = lines("fitz", paths["CL-master.pdf"])
    print("Checking each of 435 tables against the other reader", flush=True)
    require(data == lines("plumber", paths["CL-master.pdf"]), "table mismatch")
    require(len(data) == len(original) == 8738 and data.keys() == codes.keys(), "missing")
    rows = {k: reduce_cells(k, v, codes[k]) for k, v in data.items()}
    old = workbook(paths, rows)
    require(Counter(x["layout"] for x in rows.values()) ==
            dict(direct=8297, final=429, twin=10, description=2), "layout")
    require(sum(len(x["continuation"]) for x in rows.values()) == 13, "continuations")
    require(sum(x["customs"]["label_issue"] for x in rows.values()) == 37, "scope")
    require(Counter(x["category"] for x in rows.values()) ==
            {"E(0)": 8651, "E(3)": 46, "EX": 41}, "stage")
    print("8,738 unique Chilean items, 26,091 rates, two Customs copies and 37 description holds")
    publish("cl-sources.json", sources, args.write)
    publish("cl-checked.json.gz", dict(rules=rules, items=rows, earlier=old), args.write)


if __name__ == "__main__":
    main()
