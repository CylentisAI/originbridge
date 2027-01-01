"""Offline controls for approved public documents and derived JSON.

Used by country readers at build time. The service never needs network
access, PDF libraries or the raw research folder to serve the index.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "partners"


def require(condition, detail):
    if not condition:
        raise ValueError(str(detail)[:550])


def sha(content):
    return hashlib.sha256(content).hexdigest()


def clean(x):
    return "" if x is None else " ".join(str(x).split())


def compact(x):
    return "".join(clean(x).split())


def chars(x):
    return "".join(c for c in unicodedata.normalize("NFKD", x.casefold()) if c.isalnum())


def receipts(folder, registry, allowed):
    import fitz

    records = {}
    for name, (expected, title) in registry.items():
        path = (folder / name).resolve()
        require(folder.resolve() in path.parents and path.is_file(), name)
        receipt = json.loads(path.with_suffix(path.suffix + ".json").read_bytes())
        require(sha(path.read_bytes()) == expected == receipt["sha256"], name)
        url = receipt["url"]
        parts = urlsplit(url)
        require(parts.scheme == "https" and parts.hostname in allowed and not parts.username, url)
        date = receipt.get("retrieved") or receipt.get("date")
        require(re.fullmatch(r"\d{4}-\d\d-\d\d", date or ""), (name, date))
        rec = dict(
            file=path.name,
            title=title,
            url=url,
            sha256=expected,
            retrieved=date,
            size=path.stat().st_size,
            pages=[],
        )
        if name.endswith(".pdf"):
            with fitz.open(path) as pdf:
                rec["pages"] = [1, len(pdf)]
        require(path.name not in records, name)
        records[path.name] = rec
    return records


def publish(name, data, write):
    raw = (json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    path = DATA / name
    if write:
        path.write_bytes(gzip.compress(raw, mtime=0) if name.endswith(".gz") else raw)
    else:
        existing = path.read_bytes()
        require((gzip.decompress(existing) if name.endswith(".gz") else existing) == raw, name)
    print(name, sha(raw), flush=True)
