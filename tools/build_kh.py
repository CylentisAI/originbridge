"""Compile official Cambodia import sources from the saved evidence and validate all joins."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path
from collections import Counter
from kh_history import build as ordinary, encoded, OUTPUT_SHA256

ROOT = Path(__file__).resolve().parents[1] / "cepa/data/partners"
AS_OF = "2026-12-29"


def require(ok, note):
    if not ok:
        raise ValueError(note)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def clean(s):
    return " ".join((s or "").split())


def read(file):
    raw = file.read_bytes()
    obj = json.loads(file.with_suffix(file.suffix + ".json").read_bytes())
    require(sha(raw) == obj["sha256"] and (obj.get("retrieved") or obj.get("date")) == AS_OF, str(file))
    return obj, raw


def gdce(root):
    directory = root / "gdce"
    agencies = {}
    docs = {}
    items = {}
    evidence = {}

    def capture(key):
        meta, raw = read(directory / key)
        body = json.loads(raw)
        require(
            body["status"]
            and isinstance(body["data"], list)
            and meta["response"].startswith("https://api.customs.gov.kh/api/hscode/2022/"),
            key,
        )
        evidence[key] = meta["sha256"]
        return body["data"]

    chapters = {}
    for sec in capture("index"):
        for ch in capture("s" + str(sec["code"])):
            code = f"{int(ch['code']):02d}"
            require(code not in chapters and sec["id"] == ch["section_id"], code)
            chapters[code] = [clean(ch["desc_en"]), clean(ch["desc_kh"])]
    require(len(chapters) == 97 and "77" not in chapters, "chapter register")
    fields = ("head", "code", "desc_en", "unit", "cd", "st", "vat", "et", "ref")
    rows = 0
    for chapter in chapters:
        for head in capture("c" + chapter):
            code = head["head"]
            require(code.startswith(chapter) and code not in docs, code)
            table = capture("h" + code)
            display = (directory / ("h" + code + ".view")).read_bytes()
            shown = json.loads(display)
            require(len(table) == len(shown), code)
            docs[code] = dict(capture=evidence["h" + code], visible=sha(display))
            parents = []
            for n, (v, shown_row) in enumerate(zip(table, shown, strict=True), 1):
                rows += 1
                require(v["head"] == code, code)
                cells = [clean(v.get(k)) for k in fields]
                # The tariff view places fuel quantities with the tax field and does
                # not repeat the amount in its final column.
                if v.get("ref") in ("0.02", "0.04"):
                    cells[-1] = ""
                require(cells == [clean(value) for value in shown_row], (code, n))
                hs = (v.get("code") or "").replace(".", "")
                label = clean(v["desc_en"])
                depth = re.match(r"(?:[-–]\s*)*", label)[0].count("-")
                parents = [x for x in parents if x[0] < depth]
                if len(hs) != 8:
                    if label:
                        parents.append(
                            [depth, hs or (code if depth == 0 else ""), label, clean(v["desc_kh"])]
                        )
                    continue
                require(
                    hs.isascii() and hs.isnumeric() and hs not in items and label and v["valid_to"] is None,
                    hs,
                )
                if code != hs[:4]:
                    require((code, hs) in {("9015", "90160000"), ("9032", "90330000")}, (code, hs))
                    parents = []
                controls = []
                for a in v["tarrif_treatments"]:
                    org = a["institution"]
                    treatment = a["treatment"]
                    require(
                        a["status"] == org["status"] == treatment["status"] == 1 and a["tarrif"] == v["id"],
                        (code, n),
                    )
                    short = org["code"]
                    agencies[short] = clean(org["desc_en"])
                    require(treatment["id"] in (1, 2, 3, 4, 6, 8, 9), a)
                    controls.append([treatment["id"], short])
                items[hs] = dict(
                    row=n,
                    heading=code,
                    tariff_id=v["id"],
                    path=[x[1:] for x in parents] + [[hs, label, clean(v["desc_kh"])]],
                    unit=clean(v["unit"]),
                    cd=clean(v["cd"]),
                    st=clean(v["st"]),
                    vat=clean(v["vat"]),
                    et=clean(v["et"]),
                    ref=v["ref"],
                    requirements=controls,
                )
    require((len(docs), rows, len(items)) == (1228, 16742, 11427), "customs coverage")
    return dict(
        chapters=chapters,
        headings=docs,
        items=items,
        agencies=agencies,
        rows=rows,
        evidence=sha(encoded(evidence)),
    )


def build(bundle, out):
    src = bundle / "research"
    root = src / "cambodia"
    hist = ordinary(bundle)
    annex = gzip.decompress((ROOT / "KH.json.gz").read_bytes())
    cells = json.loads((root / "result.json").read_bytes())
    require(
        cells["raw_sha256"] == sha(annex)
        and cells["annual"] == 171210
        and cells["visual"] == {"base": 77, "rates": 633, "stage": 21},
        "readings",
    )
    source = dict(hist["sources"])
    for key, file, title in (
        ("gdce", root / "khgd", "GDCE · Customs Tariff of Cambodia · 2022 nomenclature"),
        ("text", src / "KH.pdf", "Cambodia · Chapter 3 and Annex 3A"),
        ("annex", src / "KH-min.pdf", "Ministry of Commerce · Cambodia schedule for the UAE"),
        ("invoice", root / "GD-48289.pdf", "GDCE · Commercial invoice descriptions · 6 October 2026"),
        ("fuel", root / "GD-6375.pdf", "GDCE · Fuel duties and additional charge"),
    ):
        receipt, _ = read(file)
        source[key] = dict(title=title, url=receipt["url"], sha256=receipt["sha256"], retrieved=AS_OF)
    require(source["annex"]["sha256"] == cells["source_sha256"], "annex")
    register = gdce(root)
    lines = register["items"]
    codes = {v[0] for v in json.loads(annex)}
    require(codes == hist["rows"].keys(), "missing treaty overlap")
    require(codes - lines.keys() == set(hist["controls"]["observation"]["absent_hs8"]), "unmatched items")
    require(
        len(lines.keys() - codes) == 16 and all(c.startswith("98") for c in lines.keys() - codes),
        "additional chapters",
    )
    for code in codes & lines.keys():
        require(lines[code]["cd"] == str(hist["rows"][code]["cd_pct"]), code)
    controls = Counter()
    for code, row in lines.items():
        if code not in codes:
            continue
        for item in {t[0] for t in row["requirements"]}:
            controls[item] += 1
    pub = dict(
        as_of=AS_OF,
        direction="AE-KH",
        edition=2022,
        schema=1,
        sources=source,
        cells=cells,
        history=hist["controls"],
        customs=dict(
            agencies=register["agencies"],
            chapters=register["chapters"],
            controls=controls,
            rows=register["rows"],
            evidence=register["evidence"],
            heads=len(register["headings"]),
            items=len(lines),
        ),
    )
    require(sha(encoded(hist)) == OUTPUT_SHA256, "history proof")
    docs = {
        "kh-ordinary.json.gz": encoded(hist),
        "kh-customs.json.gz": encoded(dict(as_of=AS_OF, items=lines, heads=register["headings"])),
        "kh-sources.json": encoded(pub),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, data in docs.items():
        (out / name).write_bytes(
            gzip.compress(data, compresslevel=9, mtime=0) if name.endswith(".gz") else data
        )
        print(name, len(data), sha(data), flush=True)
    print(controls)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evidence_root", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    build(args.evidence_root, args.output)
