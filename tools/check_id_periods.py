"""Offline replay of PMK 87/2023, Annex A and the numeric terms in Annex B.

The image reader must finish with the pinned independent transcript before
any previous tariff table is opened. See docs/indonesia-periods.md.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from decimal import Decimal
import gzip
import json
from pathlib import Path

if __package__:
    from .authority_source import DATA, publish, require, sha
else:
    from authority_source import DATA, publish, require, sha

FILE = "id-periods.json.gz"
SOURCE = "c12e0bdec9a059f38896fd88ecd8489a4f112a1f3b63d45d69bd33e64bb80c04"
READING = "ca34a9fd6f43c7a0c505f5178bf418121e4b377c858dc1ea08200ef1f8fee460"
LABELS = "944cfd0358583610102018616835db06dcec5c8a90f68ecf63912f6c27026f95"
URL = "https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf"
MIRROR = "https://api.insw.go.id/assets/upload/intr/1693816885461.pdf"
BINDINGS = {
    "ID.json.gz": "bee9635f055354fe500e387a1461ab05252a9604c693590a7d2b574b784172d7",
    "id-customs-v1.json": "cc5729b80cec5882709b62339686ca3b12fee67a586b56991ce775496c0a5863",
    "id-allocations.json": "869e78b4aeadd02620021d6821229e8d5557ce0f221927f9b83b2d9594cc4694",
    "id-staging.json": "ff91ae1ffd16bf5e20ab9017dcdf71397e783289f402c32a414ded15f52891de",
}


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def verify_pdf(path, url):
    receipt = json.loads(path.with_suffix(".pdf.json").read_bytes())
    day = receipt.get("date") or receipt.get("accessed", "")[:10]
    require(
        receipt["url"] == receipt["resolved"] == url
        and receipt["status"] == 200
        and day == "2026-12-29"
        and receipt["size"] == path.stat().st_size == 28_799_803
        and receipt["sha256"] == SOURCE == sha(path.read_bytes()),
        ("PMK 87 source or retrieval record changed", path),
    )


def labels():
    raw = Path(__file__).with_name("id_periods").joinpath("visuals.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == LABELS, "Changed PMK 87 visual labels")
    notes = json.loads(raw)
    # A direct inspection supersedes any first-pass training label at the
    # same site, including for training itself. Preserve both marks on disk.
    for field in ("identity", "rate"):
        anchors = notes[field + "_anchors"]
        reviewed = notes[field + "_labels"]
        for site in anchors.keys() & reviewed.keys():
            anchors[site] = reviewed[site]
    return notes


def _signed_evidence(folder, mirror, review=None):
    signed = folder / "ID.pdf"
    verify_pdf(signed, URL)
    verify_pdf(mirror, MIRROR)
    if __package__:
        from .id_periods.vision import read_signed_annex
    else:
        from id_periods.vision import read_signed_annex
    capture = read_signed_annex(signed, labels(), review)
    capture["source"] = SOURCE
    require(digest(capture) == READING, ("PMK 87 blind reading changed", digest(capture)))
    print("Signed image reading", READING, flush=True)
    return capture


def _prior(name):
    raw = (DATA / name).read_bytes()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
    require(sha(raw) == BINDINGS[name], ("Changed PMK 87 baseline", name))
    return json.loads(raw)


def _token(x):
    if x in ("M", "MFN"):
        return "MFN"
    if x in ("M50", "50% MFN"):
        return "50% MFN"
    return Decimal(str(x))


def _compare_values(captured, baseline, ref):
    require(len(captured) == len(baseline) == 11, ("Missing period", ref))
    for col, (token, prior) in enumerate(zip(captured, baseline), 5):
        require(_token(token) == _token(prior), ("PMK 87 period differs", ref, col, token, prior))


def check_quotas(capture, ledger):
    """Track the 2023 printed amount independently of the headline amount."""
    pools = {}
    members = defaultdict(list)
    checked = set()
    for page, group, row, serial, code, values, *kg in capture["quota"]:
        prior = ledger["lines"][code]
        keys = page, row, code, serial
        require(
            code not in checked
            and int(serial) == prior["serial"]
            and page == prior["page"]
            and group == prior["group"]
            and prior["out"] == ("MFN" if group == 2 else "50% MFN"),
            ("Quota identity or out-of-quota term differs", keys),
        )
        _compare_values(values, prior["in"], keys)
        checked.add(code)
        pool = kg[-1] if kg[-1].startswith("pool") else code
        members[pool].append(code)
        if len(kg) >= 2:
            annual, partial = map(int, kg[:2])
            pools[pool] = [partial] + [annual] * 9 + [annual if group == 2 else None]
    first_year, annuals = capture["pool3"]
    pools["pool3"] = [first_year, *annuals[1:]]
    require(checked == ledger["lines"].keys() and len(pools) == len(ledger["pools"]) == 56, "Quota coverage")
    for key, codes in members.items():
        group = {ledger["lines"][k]["pool"] for k in codes}
        require(len(group) == 1, ("Quota split", key))
        source = ledger["pools"][group.pop()]
        require(
            sorted(source["codes"]) == sorted(codes) and source["kg"] == pools[key],
            ("Quota kg, period or membership differs", key),
        )


def compare(capture, schedule, customs, ledger, staging):
    """Match printed serial, national code and page before comparing any values."""
    current = {v[0]: v for v in schedule}
    require(len(current) == len(schedule) == 11_477, "Duplicate or missing schedule line")
    branches = {a["serial"]: (k, a) for k, h in customs["splits"].items() for a in h["alternatives"]}
    require(len(branches) == 54, "Split coverage")
    for page, row, serial, code, marks, _, _ in capture["entries"]:
        ref = (page, row, serial, code)
        if not serial.isdecimal():
            parent, alt = branches.pop(serial)
            require(parent == code and alt["page"] == page, ("Split changed", ref))
            _compare_values(marks, alt["rates"], ref)
            continue
        _, prior_page, _, group, series, kind = current.pop(code)
        require(page == prior_page and kind != "locator", ("Different printed page or identity", ref))
        if marks[0] == "S":
            split = customs["splits"][code]
            require(
                kind == "split"
                and group == "SPLIT"
                and not series
                and marks == ["S"] * 11
                and (split["page"], split["serial"]) == (page, int(serial)),
                ("SPLIT differs", ref),
            )
        elif marks[0].startswith("Q"):
            tag = marks[0]
            require(
                kind == "quota"
                and group == "SPECIAL-" + tag[1]
                and not series
                and int(serial) == ledger["lines"][code]["serial"]
                and ledger["lines"][code]["group"] == int(tag[1])
                and marks == [tag] * 10 + ([tag] if tag == "Q2" else ["0"]),
                ("TRQ differs", ref),
            )
        else:
            require(kind in {"scan", "transcribed", "checked_scan"}, ("Unknown basis", ref))
            _compare_values(marks, series, ref)
            if check := staging["lines"].get(code):
                require((check["serial"], check["locator"]) == (int(serial), page), ("Staging moved", ref))
                _compare_values(marks, check["periods"], ref)
    require(
        not branches and len(current) == 63 and all(r[5] == "locator" and not r[4] for r in current.values()),
        "Unexpected unpaired entry",
    )
    check_quotas(capture, ledger)


def pack(capture):
    """Dictionary-code identical vectors only after capture. Every cell was read."""
    require(digest(capture) == READING, "Reading has not been independently reproduced")
    profiles = {}

    def encode(rows, index):
        packed = []
        for item in rows:
            row = list(item)
            row[index] = profiles.setdefault(tuple(item[index]), len(profiles))
            packed.append(row)
        return packed

    lines = encode(capture["entries"], 4)
    quota = encode(capture["quota"], 5)
    return {
        "schema": 1,
        "direction": "AE to ID",
        "start": "2023-09-01",
        "source": SOURCE,
        "url": URL,
        "mirror": MIRROR,
        "reading_sha256": READING,
        "labels_sha256": LABELS,
        "bindings": BINDINGS,
        "headrefs": capture["headrefs"],
        "profiles": list(map(list, profiles)),
        "entries": lines,
        "quota": quota,
        "pool3": capture["pool3"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path, help="Folder holding ID.pdf and ID.pdf.json")
    parser.add_argument("--mirror", type=Path, help="Matching INSW PDF with its .pdf.json receipt")
    parser.add_argument(
        "--review", type=Path, help="Optional directory for contact sheets and per-cell records"
    )
    parser.add_argument("--write", action="store_true", help="Publish only the verified supplement locally")
    args = parser.parse_args()
    mirror = args.mirror or args.evidence.parent / "partner-id2" / "insw-87.pdf"
    capture = _signed_evidence(args.evidence, mirror, args.review)
    compare(capture, *map(_prior, BINDINGS))
    publish(FILE, pack(capture), args.write)


if __name__ == "__main__":
    main()
