"""Build a dated Serbia customs comparison, from pinned official publications only.

python tools/build_serbia.py ../full-review-20261229/research --verify
Supply SOURCE/legal for pre-existing research and SOURCE/../partner-extension
for the additional authorities, or supply a flat SOURCE containing all inputs.
Uses PyMuPDF at build time. No network, credentials or account data.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"
# Short labels are editorial. Hashes refer to complete original publications.
INPUTS = {
    "RS.pdf": (
        "Annex I · Serbian concessions · Serbian",
        296,
        "c1b3776322087868ce0622ef976d3ceadf0f34cd459afcbaf6223e9d7be89294",
        "https://must.gov.rs/extfile/sr/14487/ANEKS%20I%20LISTA%20KONCESIJA%20ZA%20UVOZ%20U%20SRBIJU.pdf",
    ),
    "RS-schedule-en.pdf": (
        "Annex I · Serbian concessions · English",
        290,
        "061d442b2407026b4faea4de7ad1567ef74150efc64f2c346415ca2ee3e24ff2",
        "https://must.gov.rs/extfile/sr/14508/2.%20Annex%20I,%20Serbias%20Schedule%20CT2024%20in%20EN.pdf",
    ),
    "RS-original-en.pdf": (
        "Serbia–UAE CEPA · English",
        135,
        "8e56e914da07ffd6886e986554b45d4e419cf56f10df9974305a0267e4e8dff2",
        "https://must.gov.rs/extfile/sr/14472/%D0%9E%D1%81%D0%BD%D0%BE%D0%B2%D0%BD%D0%B8%20%D1%82%D0%B5%D0%BA%D1%81%D1%82%20%D0%A1%D0%BF%D0%BE%D1%80%D0%B0%D0%B7%D1%83%D0%BC%D0%B0%20%D0%BD%D0%B0%20%D0%B5%D0%BD%D0%B3%D0%BB%D0%B5%D1%81%D0%BA%D0%BE%D0%BC%20%D1%98%D0%B5%D0%B7%D0%B8%D0%BA%D1%83.pdf",
    ),
    "RS-original-sr.pdf": (
        "Serbia–UAE CEPA · Serbian",
        135,
        "793ed95434e872bc8ea85b6d0053ccb50b35b44f281ca750181fd95fdf39fc03",
        "https://must.gov.rs/extfile/sr/14466/%D0%9E%D1%81%D0%BD%D0%BE%D0%B2%D0%BD%D0%B8%20%D1%82%D0%B5%D0%BA%D1%81%D1%82%20%D0%A1%D0%BF%D0%BE%D1%80%D0%B0%D0%B7%D1%83%D0%BC%D0%B0%20%D0%BD%D0%B0%20%D1%81%D1%80%D0%BF%D1%81%D0%BA%D0%BE%D0%BC%20%D1%98%D0%B5%D0%B7%D0%B8%D0%BA%D1%83.pdf",
    ),
    "U-RS.pdf": (
        "Serbia–UAE CEPA · Arabic",
        127,
        "0c310113d1e540779c88a11ce6e58e46835d3443bc0e735e6358ce98c4795ead",
        "https://www.trade.gov.ae/documents/d/guest/uae_serbia_cepa__arabic",
    ),
    "RS-2024.pdf": (
        "SG 106/23 · 2024 starting customs tariff",
        1256,
        "2d018483bf595a880ac75f52d88d9fcd5cf11b0b750d38aedd8db87c82f90864",
        "https://www.carina.rs/upload/media/2024/6/28/60514/Uredba_CT2024-23.pdf",
    ),
    "RS-2025.pdf": (
        "SG 43/25 · tariff from 1 Jun 2025",
        1575,
        "1a29965c5184bc364e4e892864dfdf3caf621f9fa0613f793e32bd18cced40cf",
        "https://www.carina.rs/upload/media/2025/8/29/65170/Uredba_CT2025_sa_UAE_SG_RS_43_25.pdf",
    ),
    "RS-2025-73.pdf": (
        "SG 73/25 · tariff from 1 Sep 2025",
        1743,
        "9f4f2e3a9bef9c00614773a034aba22f84bbf3ed30c656362cf02e74f88f3454",
        "https://www.carina.rs/upload/media/2025/12/30/66770/Uredba_CT2025_sa_Egiptom_SG_RS_73_25_za_objavljivanje_-_ARHIVA.pdf",
    ),
    "RS-2026-Jan.pdf": (
        "SG 107/25 · 2026 initial tariff",
        1751,
        "7a7fa5dd663e6571871d191e7e36fbec9876b611b0caa14215b7df7f3fbbc648",
        "https://carina.rs/upload/media/2025/12/30/66771/Uredba_CT2026_SG_RS_107_2025.pdf",
    ),
    "RS-2026.pdf": (
        "SG 107/25 + 45/26 · consolidated tariff",
        1746,
        "3ff8421c253408790e392e6d482dae540c7bd517804641126513412e944230ed",
        "https://www.carina.rs/upload/media/2026/5/22/69101/Uredba_CT2026_precisceno.pdf",
    ),
    "RS-2026-en.pdf": (
        "SG 107/25 + 45/26 · English consolidation",
        1836,
        "68ad3257b230e60c1db36125de1f8d4a2e50a26936dfdbbd216253c38cf4e7ae",
        "https://carina.rs/upload/media/2026/7/17/70033/Regulation_on_harmonization_of_the_Customs_Tariff_nomenclature_for_the_2026_consolidated.pdf",
    ),
    "RS-2027.pdf": (
        "SG 122/26 · tariff from 1 Jan 2027",
        1747,
        "25300cc5fd61216ab717d32005d3834f70cdf8958a0dcf94098d75a2764d4cfc",
        "https://www.mfin.gov.rs//upload/media/ykPR95_6b20fb0caf63f.pdf",
    ),
    "RS-SG45": (
        "SG 45/26 · amending regulation 1831",
        None,
        "1cf6dbb64c9a8152dfa4af5e411717886c2a7de925806d64f6993657faf41e7b",
        "https://slgl.pravno-informacioni-sistem.rs/api/Prins/viewdoc?actId=1053659&doctype=slgl&uuid=6f725b25-006f-4e35-96fd-b1983fa87637",
    ),
    "RS-updates": (
        "Serbian Customs · effective date of SG 45/26",
        None,
        "e5ee685a7f5f44cc2e6ca2a994eac9883d2c2f4edd4018cca32992c03f97653c",
        "https://carina.rs/sr/privreda/carinski-postupci/aktuelna-obavestenja-2.html",
    ),
    "RS-2027-publication": (
        "Serbian Ministry of Finance · SG 122/26",
        None,
        "f1f3aebb8f22e0cc776702708fba593cf2024960501544c6aa963a8885472b2c",
        "https://www.mfin.gov.rs/propisi/uredba-o-usklaivanju-nomenklature-carinske-tarife-za-2027-godinu",
    ),
    "RS-quota-data": (
        "Serbian Customs · quota allocation",
        None,
        "44af8a97266558970c0470e95ea2740c237afa6fda394f285941a5130ecd20c5",
        "https://www.carina.rs/privreda/tarifski-poslovi/poreklo-robe/kvote-po-sporazumima-o-slobodnoj-trgovini.html",
    ),
    "RS-taric-public": (
        "Serbian Customs · import TARIC transition",
        None,
        "2e3946f1539e6d102dc4b2ef99a0f6d2c510d02bd95928bb6fa17a9f6504d2ab",
        "https://www.carina.rs/privreda/tarifski-poslovi/taris.html",
    ),
    "RS-customs.pdf": (
        "Serbian Customs · CEPA implementation",
        9,
        "d22a700ed2d8750479e561e8750ac08fcc065196b823746fed1c3ba816c8faf2",
        "https://www.carina.rs/upload/media/2025/5/26/63760/Obave%C5%A1tenje_o_primeni_Sporazuma_o_slobodnoj_trgovini_sa_UAE.pdf",
    ),
    "RS-carina-cepa.pdf": (
        "Serbian Customs · CEPA ratification",
        581,
        "29ac2dc82ff0b752ef22ac8ed610a4e57f29b71fb07493fa57ad3d27436e62ab",
        "https://www.carina.rs/upload/media/2025/5/26/63762/Sporazum_o_slobodnoj_trgovini_sa_UAE.pdf",
    ),
    "RS-parl.pdf": (
        "National Assembly of Serbia · CEPA ratification",
        713,
        "cb993b6cc2f35734a65dab07b688184289c09d7b7d9e17f4092c993109055c20",
        "https://www.parlament.gov.rs/upload/archive/files/cir/pdf/zakoni/14_saziv/3016-24.pdf",
    ),
}
DATES = {
    "RS-2025": ("2025-06-01", "2025-08-31", 8, 1562, 1574, 10459, 10470),
    "RS-2025-73": ("2025-09-01", "2025-12-31", 8, 1727, 1741, 10459, 10461),
    "RS-2026-Jan": ("2026-01-01", "2026-05-22", 8, 1736, 1749, 10475, 10477),
    "RS-2026": ("2026-05-23", "2026-12-31", 8, 1731, 1744, 10475, 10477),
    "RS-2027": ("2027-01-01", "2027-12-31", 8, 1733, 1745, 10495, 10497),
}
AUXILIARY = {
    "RS-2024": ("2024-01-01", None, 7, 1244, None, 10442, 0),
    "RS-2026-en": ("2026-05-23", "2026-12-31", 5, 1822, 1834, 10475, 10477),
}
QUOTAS = {"3902100090": (750, "tonnes", "3"), "8703801000": (300, "units", "5")}
SPLITS = {"2106909890": ("other", "plant_based"), "8462290000": ("numerically_controlled", "other")}
AMBIGUOUS_CHANGE = {"8462290000", "9603100000"}
ORDINARY = re.compile(r"\d{1,2}(?:[.,]\d+)?")
MIXED_SCRIPT = str.maketrans("АЕХех", "AEXex")
SCHEDULE_SIZE = 10444


def require(ok, why):
    if not ok:
        raise ValueError(why)


def verify_inputs(root, supplementary):
    paths, records = {}, {}
    for file, (title, pages, digest, url) in INPUTS.items():
        source = next((p / file for p in (root, root / "legal", supplementary) if (p / file).is_file()), None)
        require(source is not None, f"Missing published evidence {file}")
        with source.open("rb") as stream:
            h = sha256()
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                h.update(chunk)
        require(h.hexdigest() == digest, f"Publication changed for {file}")
        if pages:
            import pymupdf as fitz

            with fitz.open(source) as pdf:
                require(len(pdf) == pages, f"Page count changed for {file}")
        records[file] = {
            "file": file,
            "title": title,
            "url": url,
            "sha256": digest,
            "retrieved": "2026-12-29",
            "pages": [1, pages] if pages else None,
        }
        paths[file] = source
    return paths, records


def norm(s):
    return " ".join(s.split())


def encode(obj):
    return (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
            "utf8"
        )
        + b"\n"
    )


def emit(out, name, raw, verify):
    p = out / name
    if verify:
        data = p.read_bytes()
        require((gzip.decompress(data) if name.endswith(".gz") else data) == raw, f"Unreproducible {name}")
    else:
        if name.endswith(".gz"):
            b = io.BytesIO()
            with gzip.GzipFile(fileobj=b, mode="wb", filename="", mtime=0) as gz:
                gz.write(raw)
            payload = b.getvalue()
        else:
            payload = raw
        out.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)
    print(name, sha256(raw).hexdigest(), flush=True)


def as_pct(text):
    return text.replace(",", ".") if ORDINARY.fullmatch(text) else None


def positions(page, tolerance=1.75):
    """Align printed word centres, including decimal commas and detached glyphs."""
    y_last = None
    line = []
    for a, b, c, d, t, *_ in sorted(page.get_text("words"), key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        y = (b + d) / 2
        if y_last is None or y - y_last > tolerance:
            if line:
                yield round(y_last, 1), sorted(line)
            y_last = y
            line = []
        line.append((round((a + c) / 2, 2), t))
    if line:
        yield round(y_last, 1), sorted(line)


def col(line, start, end, sep=" "):
    return sep.join(v for x, v in line if start <= x < end)


def boxes(page, lang):
    """Recover cells from the vertical column bands and PDF table borders."""
    xs = (
        [51, 77, 111.6, 215.7, 262.8, 315.3, 363.3, 411.3, 459.3, 507.3, 555.3]
        if lang == "en"
        else [51, 80.6, 119.6, 233.4, 280.9, 318.8, 367.2, 415.5, 463.9, 512.2, 560.6]
    )
    segments = [it[1] for x in page.get_drawings() for it in x["items"] if it[0] == "re"]
    edges = sorted(set(round((s.y0 + s.y1) / 2, 1) for s in segments if s.width > 450 and s.height < 1.0))
    grid = defaultdict(lambda: [[] for _ in range(10)])
    for y, line in positions(page, 1.3):
        for x, t in line:
            r, c = bisect_right(edges, y), bisect_right(xs, x) - 1
            if 0 <= c < 10:
                grid[r][c].append(t)
    for _, cells in sorted(grid.items()):
        yield [" ".join(c) for c in cells]


def annex(path, lang, headings=None):
    import pymupdf as fitz

    output = []
    parent = None
    with fitz.open(path) as doc:
        for p, page in enumerate(doc, 1):
            for cells in boxes(page, lang):
                sn, raw, title, base, category, *years = cells
                cn = raw.replace(" ", "")
                if re.fullmatch(r"\d{10}", cn):
                    parent = cn
                if not sn.isdigit():
                    if headings is not None and cn.isdigit() and len(cn) in {4, 6, 8} and title:
                        require(cn not in headings, f"Duplicate article heading {cn}")
                        headings[cn] = [p, title.lstrip("–- ").rstrip(":")]
                    continue
                # Serial gaps and recycled numbers are printed. Never join on
                # serial alone. The ex rows inherit the explicitly printed CN.
                if not cn:
                    require(
                        title.translate(MIXED_SCRIPT).startswith("ex ") and parent in SPLITS,
                        f"Missing CN on {lang} page {p}, item {sn}",
                    )
                    cn = parent
                require(
                    re.fullmatch(r"\d{10}", cn) and all([base, title, category, *years]),
                    f"Incomplete {lang} row {p}, item {sn}",
                )
                cat = category.translate(MIXED_SCRIPT)
                if cat.startswith("TRQ "):
                    require(
                        cn in QUOTAS
                        and "7" in cat
                        and len(set(years)) == 1
                        and str(QUOTAS[cn][0]) in years[0]
                        and "0%" in years[0],
                        "Quota terms changed",
                    )
                    cat = "TRQ"
                    # Record the quantities and units once, independently
                    # cross-checked against all domestic quota tables below.
                    years = ["TRQ"] * 5
                elif cat.endswith(" " + str(p)):
                    # Five final-row categories contain the unruled page footer.
                    cat = cat.rsplit(" ", 1)[0]
                require(cat in {"E(0)", "E(3)", "E(5)", "EX", "TRQ"}, f"Unexpected category {cat}")
                output.append((cn, p, int(sn), title, base, cat, years))
    require(len(output) == SCHEDULE_SIZE, f"Serial count for {lang}")
    return output


def flatten(text):
    return (
        re.sub(r"\s+", "", text.translate(MIXED_SCRIPT).replace(",", "."))
        .replace("ком", "pcs")
        .replace("сeзонскацарина", "seasonalduty")
    )


def paired_annex(paths):
    by_code = defaultdict(list)
    headings = {}
    english = annex(paths["RS-schedule-en.pdf"], "en", headings)
    serbian = annex(paths["RS.pdf"], "sr")
    disagreements = defaultdict(set)
    for idx, (e, s) in enumerate(zip(english, serbian, strict=True), 1):
        code, pe, ne, title, base, category, years = e
        cs, ps, ns, _, bs, ks, ys = s
        # Actual serial gaps end at duplicated 7384 in English. In Serbian
        # 8879 occurs twice. Physical order and both CN cells govern this join.
        require(
            ne == idx + int(2686 <= idx <= 7383) and ns == idx - int(idx == 8880),
            f"Serial drift on physical item {idx}",
        )
        require(category == ks, f"Category conflict on {code}")
        for reason, a, b in [
            ("code", code, cs),
            ("base", base, bs),
            ("terms", "|".join(years), "|".join(ys)),
        ]:
            if flatten(a) != flatten(b):
                disagreements[reason].add(code)
        if category.startswith("E("):
            steps = int(category[2])
            require(set(years[max(steps - 1, 0) :]) == {"0"}, f"Nonzero final rate on {code}")
        by_code[code].append(
            [
                pe,
                ne,
                ps,
                ns,
                title.lstrip("–- "),
                base,
                category,
                years,
                cs if code != cs else None,
                bs if base != bs else None,
                ys if years != ys else None,
            ]
        )
    require(disagreements["code"] == {"1006306900"}, "Rice numbering conflict changed")
    require(
        disagreements["terms"] == {"0202301000", "0202305000", "0807190000", "0809302000"},
        "Annex annual disagreements changed",
    )
    require(
        len(disagreements["base"]) == 60 and "8485901090" in disagreements["base"],
        "Annex base disagreements changed",
    )
    require(
        len(by_code) == 10442 and {c for c, v in by_code.items() if len(v) != 1} == set(SPLITS),
        "Unexpected Annex collision",
    )
    require(
        Counter(a[6] for vv in by_code.values() for a in vv)
        == {"E(0)": 6926, "E(3)": 1335, "E(5)": 1722, "EX": 459, "TRQ": 2},
        "Annex category coverage",
    )
    require(len(headings) == 3277, "Annex intermediate headings changed")
    return by_code, headings


def statutory(path, k, params):
    """Read each distinct AE slot. A quantity, ex line or repeat is never a scalar."""
    import pymupdf as fitz

    _, _, start, last, quota, n_codes, n_slots = params
    primary = []
    cur = None
    count = 0
    with fitz.open(path) as doc:
        if quota:
            # The two published quotas each have independently printed
            # in-quota and out-of-quota rates in all six domestic editions.
            q = norm(doc[quota - 1].get_text(sort=True))
            require(
                re.search(
                    r"(?:ЕМИРАТА|EMIRATES).{0,280}?3902 10 00 90 750 (?:тона|tonnes) 0 3 "
                    r"8703 80 10 00 300 (?:комада|pcs) 0 5",
                    q,
                ),
                f"Quota table changed on {k}",
            )
        for i in range(start, last + 1):
            for y, row in positions(doc[i - 1]):
                region = col(row, 40, 170, "")
                m = re.match(r"^[\uf0ab\uf06f]*(\d{10})(?!\d)", region)
                if m:
                    cn = m[1]
                    # The percentage normally precedes the first partner entry.
                    first = next(
                        (
                            j
                            for j, (x, v) in enumerate(row)
                            if x > 350 and re.fullmatch(r"(?:С[СC]П:?|SAA|ССП:.*|SAA:.*)", v)
                        ),
                        None,
                    )
                    g = row[first - 1][1] if first and 340 <= row[first - 1][0] < 404 else ""
                    if not g:
                        g = next((v for x, v in row if 350 <= x < 394 and ORDINARY.fullmatch(v)), "")
                    mark = {"": "", "\uf0ab": "new", "\uf06f": "revised"}[region[: m.start(1)]]
                    cur = {"cn": cn, "page": i, "y": y, "general": g, "slots": [], "mark": mark}
                    primary.append(cur)
                # Centred cells on multi-line fertilizer descriptions.
                if (
                    cur
                    and not cur["general"]
                    and not cur["slots"]
                    and cur["page"] == i
                    and 0 < y - cur["y"] < 100
                ):
                    cand = [
                        v
                        for x, v in row
                        if 350 < x < 390
                        and ORDINARY.fullmatch(v)
                        and (
                            any(x + 17 < q < x + 37 and u == "EFTA:" for q, u in row)
                            or (
                                k in ("RS-2024", "RS-2025")
                                and cur["cn"].startswith("31")
                                and 360 < x < 366
                                and 22 < y - cur["y"] < 38
                            )
                        )
                    ]
                    if len(cand) == 1:
                        cur["general"] = cand[0]
                view = col(row, 345, 610)
                match = re.search(r"(?<!\w)[AА][EЕ]\s*[:：]\s*(.*)", view)
                if match:
                    count += 1
                    require(cur is not None and match[1], f"Detached AE cell on {k} p.{i}")
                    cur["slots"].append((i, match[1]))
    require(len(primary) == n_codes and count == n_slots, f"Incomplete {k}")
    rows = defaultdict(list)
    for v in primary:
        cn, gen, slots = v["cn"], v["general"], v["slots"]
        require(bool(slots) == bool(quota), f"Missing AE on {k} {cn}")
        if not gen:
            require(
                (k, cn) in (("RS-2024", "0303429000"), ("RS-2026-en", "8507908090")),
                f"Missing general duty {k} {cn}",
            )
        elif not as_pct(gen):
            require(
                cn == "9111900000" and re.fullmatch(r"5\(\d+\)", gen), f"Unclassified general duty {k} {cn}"
            )
        for _, t in slots:
            if as_pct(t) is None:
                require(
                    cn in QUOTAS
                    and re.fullmatch(r"(?:таб|tab)\. [45]", t)
                    or cn == "2402209000"
                    and "1000" in t,
                    f"Unclassified AE {k} {cn}",
                )
        if len(slots) > 1:
            require(len(slots) == 2 and (cn in SPLITS or k == "RS-2025"), f"New split {k} {cn}")
        rows[cn].append([v["page"], gen, slots, v["mark"]])
    require(
        {code for code, v in rows.items() if len(v) != 1} == ({"8507908090"} if k == "RS-2026-en" else set()),
        f"Unknown duplicate on {k}",
    )
    return rows


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.current = []

    def handle_data(self, text):
        if self.current is not None:
            self.current.append(text)

    def handle_endtag(self, tag):
        if tag == "p" and self.current is not None:
            self.items.append(norm("".join(self.current)))
            self.current = None


def validate_change(path, initial, consolidated):
    """Validate all explicit UAE replacements against the *text* of SG 45/26."""

    def ae(r):
        return [v[1] for v in r[0][2]]

    require(initial.keys() == consolidated.keys(), "Unexplained CN change within 2026")
    changes = {
        c: [ae(initial[c])[-1], ae(consolidated[c])[-1]]
        for c in initial
        if ae(initial[c]) != ae(consolidated[c])
    }
    parser = Paragraphs()
    parser.feed(path.read_text(encoding="utf8"))
    named = {}
    for paragraph in parser.items:
        pair = re.findall(r"[AА][EЕ] *: *(\d+(?:,\d+)?)", paragraph)
        if pair:
            raw = re.findall(r"\b\d{4} \d{2} \d{2} \d{2}\b", paragraph)
            require(len(pair) == 2 and raw, "Unrecognised SG 45/26 replacement")
            for sku in raw:
                code = sku.replace(" ", "")
                require(
                    code not in named and changes.get(code) == pair, f"SG 45/26 AE rates differ on {code}"
                )
                named[code] = pair
    require(
        len(named) == 553 and set(changes) - named.keys() == AMBIGUOUS_CHANGE,
        "Consolidated changes differ from SG 45/26 review",
    )
    return named


def check_parallel(local, parallel):
    """One published English code is repeated. Do not silently relabel it."""
    require(
        set(local) - parallel.keys() == {"8507908010"} and not parallel.keys() - local.keys(),
        "Parallel 2026 statutory CN set changed",
    )
    for c in parallel:
        if c == "8507908090":
            continue
        a = local[c][0]
        b = parallel[c][0]
        require(a[1] == b[1] or c == "9111900000", f"MFN conflict on {c}")

        def amounts(row):
            return [s[1].replace("таб.", "tab.") for s in row[2]]

        require(amounts(a) == amounts(b), f"AE conflict on {c}")


# Column 1 as printed, including the discontinuity at 1208. Each selector is
# cross-checked with the independently parsed PDF column below. A descriptor
# such as ex, unwrought, or an incomplete exception is not erased.
RULE_ROWS = {
    32: [
        ("0101-0106", "wo_01"),
        ("0201-0210", "wo_01_02"),
        ("0301-0309", "wo_03"),
        ("0401-0410", "wo_04"),
        ("ex 0403, ex 0406", "dairy"),
    ],
    33: [
        ("0501-0511", "wo_05"),
        ("0601-0604", "wo_06"),
        ("0701-0714", "wo_07"),
        ("0801-0814", "wo_08"),
        ("0901", "coffee"),
        ("0902", "ctsh"),
        ("ex 0904-0910", "spice"),
        ("1001-1008", "wo_10"),
        ("1201-1207, 1209-1214", "wo_12"),
        ("1401-1404", "wo_14"),
    ],
    34: [
        ("1507-1508", "oil"),
        ("1510-1515", "oil"),
        ("1701", "sugar"),
        ("2501-2530", "ctsh"),
        ("6101-6117", "knit"),
        ("6201-6217", "sew"),
        ("6301-6308", "sew"),
        ("7106, 7108, 7110", "unwrought"),
        ("8101-8113", "ctsh"),
    ],
    35: [
        ("8401-8487", "unfinished"),
        ("8501-8549", "ctsh25"),
        ("8709", "ctsh25"),
        ("8716", "ctsh25"),
        ("9001-9033", "ctsh25"),
        ("9401-9406", "ctsh25"),
    ],
}


def origin_table(paths):
    import pymupdf as fitz

    result = []
    with fitz.open(paths["RS-original-en.pdf"]) as doc:
        for page, items in RULE_ROWS.items():
            chunks = [v for a, _, b, _, v, *_ in doc[page - 1].get_text("words") if (a + b) / 2 < 115]
            expected = re.findall(r"\b\d{4}\b", " ".join(k for k, _ in items))
            require(
                re.findall(r"\b\d{4}\b", " ".join(chunks)) == expected,
                f"Unexpected PSR scope, English page {page}",
            )
            result.extend([key, page, kind] for key, kind in items)
        p35 = norm(doc[34].get_text(sort=True))
        require(re.search("except for 8501", p35), "Recheck the 8401–8487 exception")
    with fitz.open(paths["RS-customs.pdf"]) as doc:
        note = norm(doc[7].get_text(sort=True)).translate(MIXED_SCRIPT).replace("К", "K")
        require(
            re.findall(r"AE\d\d[A-Z]", note)
            == ["AE00A", "AE00B", "AE03P", "AE03S", "AE05P", "AE05V", "AE05S", "AE12K"],
            "Recheck declaration controls",
        )
    return result


def assemble(root, supplement):
    paths, records = verify_inputs(root, supplement)
    annex_items, headings = paired_annex(paths)
    registry = {
        "schema": 1,
        "partner": "RS",
        "direction": "AE exports",
        "entry": "2025-06-01",
        "as_of": "2026-12-29",
        "hs": 2022,
        "sources": records,
        "rules": origin_table(paths),
        "quota": QUOTAS,
        "splits": SPLITS,
        "unconfirmed_amendment": sorted(AMBIGUOUS_CHANGE),
        "editions": [
            {
                "file": k + ".pdf",
                "start": z[0],
                "through": z[1],
                "quota_page": z[4],
                "codes": z[5],
                "slots": z[6],
            }
            for k, z in DATES.items()
        ],
    }
    series = {k: statutory(paths[k + ".pdf"], k, params) for k, params in {**DATES, **AUXILIARY}.items()}
    require(annex_items.keys() == series["RS-2024"].keys(), "2024 and English coverage diverge")
    require(series["RS-2025"].keys() == series["RS-2025-73"].keys(), "New 2025 CN")
    check_parallel(series["RS-2026"], series["RS-2026-en"])
    changes = validate_change(paths["RS-SG45"], series["RS-2026-Jan"], series["RS-2026"])
    # In 2025 the publisher printed nine extra non-ex slots. Eight repeat
    # the same amount. One conflicts. Neither silently vanishes.
    dupes = {
        k: [x[1] for x in row[0][2]]
        for k, row in series["RS-2025"].items()
        if len(row[0][2]) > 1 and k not in SPLITS
    }
    require(
        len(dupes) == 9 and {k for k, v in dupes.items() if v[0] != v[1]} == {"2841800000"},
        "SG 43/25 extra AE slots changed",
    )
    values = sorted(set().union(*(series[k].keys() for k in series)))
    year_rows = {}
    for cn in values:

        def cell(k):
            if cn not in series[k]:
                return None
            return series[k][cn][0]

        # Use edition order in the source register. The page with the AE
        # amount can differ from the page with the general rate.
        year_rows[cn] = [cell(k) for k in DATES]
    general = {cn: rows[0][:2] for cn, rows in series["RS-2024"].items()}
    records = {
        "schema": 1,
        "direction": "AE-RS",
        "source_sha256": sha256(encode(registry)).hexdigest(),
        "amendment": changes,
        "annex": annex_items,
        "headings": headings,
        "year_rows": year_rows,
        "baseline": general,
        "parallel": series["RS-2026-en"],
    }
    return {"rs-sources.json": encode(registry), "rs-checked.json.gz": encode(records)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--supplement", type=Path)
    parser.add_argument("--out", type=Path, default=DATA)
    parser.add_argument("--verify", action="store_true", help="Compare canonical bytes with the built files")
    args = parser.parse_args(argv)
    outputs = assemble(args.source, args.supplement or args.source.parent / "partner-extension")
    for name, data in outputs.items():
        emit(args.out, name, data, args.verify)


if __name__ == "__main__":
    main()
