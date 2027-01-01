"""Validate and pin a locally reviewed edition. No network or private inputs."""
import argparse
from hashlib import sha256
from pathlib import Path
from pprint import pformat
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from cepa.discovery.index import ROOT, _load  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, help="Include coverage of a complete public recheck of this exact edition.")
    args = parser.parse_args()
    manifest = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.glob("*.json*"))}
    book = _load(manifest, None, "")
    print(book.register)
    if book.problems or any(not row["product"] for row in book.coverage.values()) or not book.screen.count:
        raise SystemExit("Resolve incomplete supplier coverage before pinning.")
    from tools.discovery.providers import catalogues
    refresh = {}
    for module in catalogues():
        for feed in module.feeds():
            key = feed["id"]
            if key not in book.sources:
                # Only snapshot-backed feeds can replace public observations.
                continue
            if key in refresh or book.sources[key].url != feed["url"]:
                raise ValueError("Unknown feed URL or duplicate ID " + key)
            refresh[key] = {"countries": sorted(set(feed["countries"]))}
            if "url_prefix" in feed:
                refresh[key]["url_prefix"] = feed["url_prefix"]
    from cepa.discovery import manifest as prior
    same = manifest == prior.DATA and refresh == prior.REFRESH
    receipt = getattr(prior, "LAST_CHECK", {}) if same else {}
    if args.receipt:
        from cepa.discovery.refresh import open_bundle, validate_bundle
        if not same:
            raise SystemExit("Pin the new edition first, then recheck its public feeds.")
        head = (args.receipt / "current").read_text(encoding="ascii").strip()
        raw = open_bundle(args.receipt, head)
        rows = [r for f in book.firms.values() for r in f.rows]
        *_, observed = validate_bundle(raw, book.sources, rows, book.screen)
        if set(refresh) - set(raw["updates"]) - set(raw["failures"]):
            raise SystemExit("Missing receipts for some reviewed feeds.")
        # Never advance a product observation date from a receipt alone.
        receipt = {"as_of": observed["as_of"], "failed_sources": observed["failed_sources"],
                   "failed": observed["failed"], "mirror": "packaged", "receipt": head,
                   "checked_feeds": len(set(refresh) - set(observed["failed_sources"]))}
    (APP / "cepa/discovery/manifest.py").write_text(
        '"""SHA-256 of each reviewed, packaged supplier dataset."""\nDATA = '
        + pformat(manifest, sort_dicts=True, width=115) + "\nREFRESH = "
        + pformat(refresh, sort_dicts=True, width=115, compact=True) + "\nLAST_CHECK = "
        + pformat(receipt, sort_dicts=True, width=115, compact=True) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
