"""Reproduce every west feed from the private capture folder without a network connection."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from cepa.discovery.contracts import SOURCE_LIMIT, dataset
from tools.discovery.west import feeds, parse

PACKAGE = Path(__file__).resolve().parents[2] / "cepa" / "data" / "discovery" / "west.json.gz"


def _read_capture(root: Path, index: dict[str, str], digest: str) -> bytes:
    file = (root / index[digest]).resolve(strict=True)
    if not file.is_relative_to(root) or not file.is_file() or file.stat().st_size > SOURCE_LIMIT:
        raise ValueError("Invalid capture path or size.")
    with file.open("rb") as handle:
        body = handle.read(SOURCE_LIMIT + 1)
    if len(body) > SOURCE_LIMIT or hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("Capture differs from its recorded SHA-256.")
    return body


def verify(root: Path, package: Path = PACKAGE):
    root = root.resolve(strict=True)
    index = json.loads((root / "index.json").read_text(encoding="utf-8-sig"))
    with gzip.open(package, "rt", encoding="utf-8") as f:
        snapshot = json.load(f)
    sources, rows = dataset(snapshot, prefix="west")
    specs = {item["id"]: item for item in feeds()}
    if specs.keys() != sources.keys():
        raise ValueError("Review the feed manifest before replay.")
    expected = defaultdict(list)
    for record in snapshot["records"]:
        expected[record["source"]].append(record)
    for key, source in sources.items():
        wanted = {k: v for k, v in specs[key].items() if k != "countries"}
        actual = source.model_dump(exclude_none=True, exclude={"checked", "sha256"})
        if actual != wanted:
            raise ValueError(f"Source attribution differs for {key}.")
        replay = parse(key, _read_capture(root, index, source.sha256))
        if replay != expected[key]:
            raise ValueError(f"Extraction differs for {key}.")
    return {"sources": len(sources), "records": len(rows),
            "country_records": dict(sorted(Counter(row.country for row in rows).items())),
            "package_sha256": hashlib.sha256(package.read_bytes()).hexdigest()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evidence", type=Path, help="Directory containing index.json and capture files")
    cli.add_argument("--package", type=Path, default=PACKAGE)
    options = cli.parse_args()
    print(json.dumps(verify(options.evidence, options.package), sort_keys=True, indent=2))
