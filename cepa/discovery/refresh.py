"""Read a whole evidence edition atomically, without putting a network client in the case path."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import os
from pathlib import Path
import re
from urllib.parse import unquote

from cepa.discovery.contracts import dataset, day, identity
from cepa.discovery.index import _digest, _overlay, read_json
from cepa.discovery.screening import Screen
from cepa.suppliers import SUPPLIER_CATALOG

FORMAT = 2


def basis():
    from cepa.discovery.manifest import DATA, REFRESH
    return _digest([FORMAT, DATA, REFRESH])


def instruct():
    """A single content-free wake-up for an opt-in public directory mirror.

    No component, language, filters, organisation, owner or case are shared.
    Coalesce demand. The independent collector enforces per-feed cooldowns.
    """
    if os.environ.get("ORIGINBRIDGE_SUPPLIER_WAKE") != "1":
        return
    folder, _ = _overlay()
    if not folder:
        return
    try:
        with (folder / "refresh.request").open("xb") as f:
            f.write(b"refresh\n")
    except OSError:
        return


def _safe_url(original, update, rule):
    if rule.get("url_prefix"):
        prefix = rule["url_prefix"]
        suffix = update.url.removeprefix(prefix)
        if (not update.url.startswith(prefix) or not prefix.endswith("/") or not update.published
                or not re.fullmatch(r"[\w +.-]{1,240}\.xlsx", unquote(suffix))
                or update.published < (original.published or "")):
            raise ValueError("Unreviewed public workbook location.")
    elif update.url != original.url or original.published != update.published:
        raise ValueError("Unreviewed public supplier source.")


def validate_bundle(raw, sources, rows, screen, *, date_check=None, rules=None):
    if rules is None:
        from cepa.discovery.manifest import REFRESH
        rules = REFRESH
    if (not isinstance(raw, dict) or raw.get("version") != FORMAT or raw.get("basis") != basis()
            or set(raw) - {"updates", "failures", "identity", "as_of", "screen", "version", "basis"} or
            not isinstance(raw.get("updates"), dict) or not isinstance(raw.get("failures"), dict)
            or not set(raw["failures"]).issubset(set(rules) | {"un-entities", "identity"})
            or not set(raw["updates"]).issubset(set(rules))):
        raise ValueError("Unrecognized public refresh.")
    now = date_check or datetime.now(timezone.utc).date()
    if day(raw["as_of"]) > now or any(day(d) > day(raw["as_of"]) for d in raw["failures"].values()):
        raise ValueError("Future public source observation.")
    latest = dict(sources)
    changes = {}
    counts = Counter(r.source for r in rows)
    for key, data in raw["updates"].items():
        srcs, batch = dataset(data)
        if key not in sources or set(srcs) != {key}:
            raise ValueError("Unknown publisher.")
        old, new = sources[key], srcs[key]
        rule = rules[key]
        _safe_url(old, new, rule)
        fields = ("kind", "title", "publisher", "expires")
        if (not old.checked <= new.checked <= raw["as_of"]
                or any(getattr(old, x) != getattr(new, x) for x in fields)
                or any(r.country not in rule["countries"] or r.lei_status for r in batch)):
            raise ValueError("Invalid updated source.")
        if len(batch) > max(80, 4 * counts[key]) or (counts[key] > 10 and len(batch) * 2 < counts[key]):
            raise ValueError("Review a large directory size change before using it.")
        latest[key] = new
        changes[key] = batch
    merged = [r for r in rows if r.source not in changes]
    merged.extend(r for key in sorted(changes) for r in changes[key])
    if raw.get("identity"):
        verified, identities = dataset(raw["identity"], prefix="lei")
        supported = {(r.country, identity(n)) for r in merged if not r.lei_status
                     for n in (r.name, *r.aliases)}
        supported.update((s.country, identity(n)) for s in SUPPLIER_CATALOG
                         for n in re.split(r"\s+/\s+|\s+\(", s.name) if n and "formerly" not in n and not n.endswith(")"))
        if (len(identities) > 2000 or len(identities) != len(verified) or any(
                not r.lei_status or r.source != "lei:" + r.reference or (r.country, identity(r.name)) not in supported
                                          for r in identities)
                or any(src.kind != "lei" or src.checked > raw["as_of"] or (
                    src.id in latest and latest[src.id].checked > src.checked) for src in verified.values())):
            raise ValueError("Unbound public identity enrichment.")
        latest.update(verified)
        merged = [r for r in merged if r.source not in verified] + identities
    if raw.get("screen"):
        new = Screen.load(raw["screen"])
        if not screen.edition <= new.edition <= raw["as_of"]:
            raise ValueError("Unexpected UN list date.")
        screen = new
    from cepa.discovery.manifest import LAST_CHECK
    # A partial rotation cannot silently clear prior failed publisher checks.
    outstanding = set(LAST_CHECK.get("failed_sources", ())) - set(changes)
    if raw.get("screen"):
        outstanding.discard("un-entities")
    if raw.get("identity"):
        outstanding.discard("identity")
    outstanding.update(raw["failures"])
    info = {"as_of": raw["as_of"], "updated": len(changes), "failed": len(outstanding),
            "failed_sources": sorted(outstanding), "identity_checks": len(raw.get("identity", {}).get("records", [])),
            "screen_checked": bool(raw.get("screen")), "mirror": "public_directory"}
    return latest, merged, screen, info


def open_bundle(folder: Path, head: str):
    if not re.fullmatch(r"[0-9a-f]{64}", head):
        raise ValueError("Missing public edition.")
    return read_json(folder / (head + ".json.gz"), head)


def apply_cache(folder, head, sources, rows, screen):
    return validate_bundle(open_bundle(folder, head), sources, rows, screen)


def blank(on):
    return {"as_of": on, "version": FORMAT, "basis": basis(), "updates": {}, "failures": {}}
