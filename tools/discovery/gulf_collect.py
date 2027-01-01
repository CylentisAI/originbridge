"""Build and verify a local UAE snapshot. No application, shipment or identity inputs.

Use --fetch for a new, explicit public collection. Without --fetch, replay the
exact archived bytes and original check dates. The default never uses the network.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from cepa.discovery.contracts import SOURCE_LIMIT, dataset
from tools.discovery.gulf import feeds, parse
from tools.discovery.gulf_publications import editions, parse_edition
from tools.discovery.net import get


def _json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def _feeds():
    for desc in feeds():
        yield {k: v for k, v in desc.items() if k != "countries"}, parse
    for desc in editions():
        yield desc, parse_edition


def collect(cache: Path, *, fetch=False, reader=get):
    """An incomplete pass cannot publish a new manifest or refresh any check dates."""
    cache = cache.resolve()
    repo = Path(__file__).resolve().parents[2]
    if cache.is_relative_to(repo):
        raise ValueError("Store the private evidence archive outside the application.")
    manifest = cache / "pages.json"
    if fetch:
        pages = {}
    else:
        pages = json.loads(manifest.read_text("utf8"))
    bundle = {"version": 1, "sources": [], "records": []}
    index = {}
    for source, parser in _feeds():
        key = source["id"]
        if fetch:
            data = reader(source["url"])
            digest = sha256(data).hexdigest()
            checked = datetime.now(timezone.utc).date().isoformat()
            pages[key] = {"url": source["url"], "sha256": digest, "checked": checked}
        else:
            entry = pages[key]
            digest, checked = entry["sha256"], entry["checked"]
            if (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
                    or entry["url"] != source["url"]):
                raise ValueError(f"Invalid UAE archive manifest for {key}.")
        relative = f"http/{digest}.bin"
        path = cache / relative
        if not path.resolve().is_relative_to(cache):
            raise ValueError("Invalid archive location.")
        if not fetch:
            with path.open("rb") as f:
                data = f.read(SOURCE_LIMIT + 1)
        if not (0 < len(data) <= SOURCE_LIMIT) or sha256(data).hexdigest() != digest:
            raise ValueError(f"Missing or mismatched UAE evidence for {key}.")
        rows = list(parser(key, data))
        if not rows or any(r["source"] != key or r["country"] != "AE" for r in rows):
            raise ValueError(f"Empty or invalid UAE evidence for {key}.")
        if fetch:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if path.stat().st_size != len(data) or path.read_bytes() != data:
                    raise ValueError("Existing UAE evidence archive failed integrity check.")
            else:
                with path.open("xb") as f:
                    f.write(data)
        index[digest] = relative
        bundle["sources"].append({**source, "sha256": digest, "checked": checked})
        bundle["records"].extend(rows)
    dataset(bundle, prefix="gulf")
    if fetch:
        _json(cache / "index.json", index)
        _json(manifest, pages)
    elif index != json.loads((cache / "index.json").read_text("utf8")):
        raise ValueError("UAE archive index mismatch.")
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="Evidence archive outside the app")
    parser.add_argument("--out", type=Path, required=True, help="Destination JSON")
    parser.add_argument("--fetch", action="store_true", help="Refresh all public sources before exporting")
    args = parser.parse_args()
    bundle = collect(args.cache, fetch=args.fetch)
    _json(args.out, bundle)
    print(f"Verified UAE evidence from {len(bundle['sources'])} sources, {len(bundle['records'])} rows.")


if __name__ == "__main__":
    main()
