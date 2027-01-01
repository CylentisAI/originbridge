"""Rebuild the two import supplements alongside the unmodified agreement snapshot.

Read only the reviewed official files. No network, credentials or production
database. Verification compares canonical (uncompressed) JSON to allow gzip
implementations to differ. Use --write explicitly to store the derived packs.
"""
from argparse import ArgumentParser
from pathlib import Path
import gzip
import hashlib
import json

import au_statutory
import in_ordinary
import in_history
import in_current
import india_annex
import india_notifications

HERE = Path(__file__).resolve().parent
REVIEW_SHA = "38ddc1620f243bbca5ae4d2a19082fd3e5385c7085534362fc98894b7976a60a"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def check(ok, label):
    if not ok:
        raise ValueError(f"Import supplement check failed for {label}")


def build_india(evidence, data, originals):
    review = (HERE / "foundation-replacements.json").read_bytes()
    check(digest(review) == REVIEW_SHA, "foundation review")
    overlay = json.loads(review)
    raw = gzip.decompress((data / "agreements.json.gz").read_bytes())
    check(digest(raw) == overlay["payload_sha256"], "baseline")
    frozen = json.loads(raw)
    for file, source in overlay["sources"].items():
        location = evidence if file == "in-notification2025.pdf" else originals
        check(digest((location / file).read_bytes()) == source["sha256"], file)
    annex = india_annex.register(originals / "annex2a.pdf", frozen["IN"], overlay)
    book = india_notifications.register(evidence, originals)
    ordinary = in_ordinary.register(evidence, HERE / "in-ordinary-pins.json", data, originals)
    check(
        digest(canonical(ordinary)) == "e4a464e3282241226de84217cbc7991f1a43c6eb4fbbc65c1558814499f35375",
        "ordinary rates",
    )
    # The already verified book is embedded in the India pack so a
    # downloaded edition can be checked offline even after a later revision.
    levies = in_current.verify_book(data / "imports" / "in-current.json")
    check(levies["through"] == "2026-12-29", "SWS edition")
    check(digest((data / "imports" / "in-current-pins.json").read_bytes().replace(b"\r\n", b"\n"))
          == in_current.PIN_SHA256, "SWS source receipts")
    book["social_welfare"] = levies
    book["ordinary"] = ordinary
    book["ordinary_history"] = in_history.create(evidence, ordinary, set(frozen["IN"]))
    direct = {
        r["codes"][0]: [int(s), r["page"], float(r["bcd"])]
        for s, r in book["tables"]["09/2026"]["I"].items()
        if len(r["codes"]) == 1 and r["description"].lower() == "all goods"
    }
    check(direct == frozen["IN_2026"], "published April 2026 controls")
    for hs, item in overlay["IN"].items():
        for year, row in item["table_i"].items():
            t = book["tables"]["09/2026" if year == "2026" else "21/2025"]["I"][str(row["serial"])]
            check(
                t == dict(codes=[hs], page=row["page"], bcd=row["rate"], description=row["description"]), hs
            )
    return {
        "version": "IN.2026-12-29.4",
        "payload_sha256": overlay["payload_sha256"],
        "review_sha256": REVIEW_SHA,
        "as_of": "2026-12-29",
        "annex": annex,
        "corrections": overlay["IN"],
        "audit": overlay["coverage"]["IN"],
        **book,
    }


def canonical(payload):
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode(
        "utf8"
    )


def main():
    if not __debug__:
        raise RuntimeError("Enable source validation. Do not run this builder with -O.")
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--evidence", type=Path, required=True)
    cli.add_argument("--data", type=Path, default=HERE.parent / "cepa" / "data")
    cli.add_argument("--originals", type=Path, required=True)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    path = args.data / "imports"
    if args.write:
        path.mkdir(exist_ok=True)
    pins = HERE / "au-statutory-pins.json"
    manifest = {"schema": 1, "direction": "AE exports", "as_of": "2026-12-29", "packs": {}}
    payloads = {
        "AU": au_statutory.register(args.evidence, pins, args.data, args.originals),
        "IN": build_india(args.evidence, args.data, args.originals),
    }
    for iso, payload in payloads.items():
        dest = path / (iso + ".json.gz")
        raw = canonical(payload)
        manifest["packs"][iso] = {
            "file": dest.name,
            "version": payload["version"],
            "sha256": digest(raw),
            "uncompressed_bytes": len(raw),
        }
        if args.write:
            dest.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
        check(gzip.decompress(dest.read_bytes()) == raw, dest)
    dest = path / "manifest.json"
    if args.write:
        dest.write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf8"))
    check(json.loads(dest.read_bytes()) == manifest, "manifest")
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
