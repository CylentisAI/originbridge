"""Run python -m tools.build_market_directory [--write] from the repository root.

The directory is a fast projection of the checked readers for API and MCP
discovery. The release check rebuilds it from the actual evidence. With
--write, review any changed counts and pin the printed SHA in cepa/markets.py.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json

from cepa import markets, national
from cepa.treaties import SCREENED


def rebuild():
    rows = {key: national.profile(key) for key in sorted(SCREENED)}
    return (json.dumps(rows, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = rebuild()
    digest = sha256(raw).hexdigest()
    print(len(SCREENED), "markets", digest)
    if args.write:
        markets._DIRECTORY.write_bytes(raw)
    if digest != markets._DIRECTORY_SHA256 or markets._DIRECTORY.read_bytes() != raw:
        raise SystemExit("Review and rebuild the market directory. Update its check in cepa/markets.py.")


if __name__ == "__main__":
    main()
