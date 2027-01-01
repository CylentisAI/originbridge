"""Build an immutable public index. Original OriginBridge estimates stay in their own register."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
from threading import Lock
from urllib.parse import urlsplit

from cepa.discovery.contracts import EMIRATES, LOCATIONS, MARKETS, Record, Source, dataset, identity
from cepa.discovery.parts import products
from cepa.discovery.screening import Screen, UNAVAILABLE, legal_key
from cepa.suppliers import SUPPLIER_CATALOG

ROOT = Path(__file__).resolve().parents[1] / "data" / "discovery"
FILE_LIMIT = 64 * 1024 * 1024
_LOCK = Lock()
_CURRENT = None
_EDITION = None
_FORMAT_VERSION = "product-research-1"


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _names(name):
    # Includes name variants from the original directory. Never assume a
    # different firm is the same one on the basis of a shared web host.
    names = re.split(r"\s+/\s+|\s+\(", name)
    return {legal_key(x.strip(" )")) for x in [name, *names] if len(x) >= 4}


_ORIGINAL = tuple((s.country, _names(s.name), s.supplier_id) for s in SUPPLIER_CATALOG)


def _directory_refs(country, keys):
    return tuple(sid for c, names, sid in _ORIGINAL if c == country and not names.isdisjoint(keys))


def _publisher(raw):
    labels = raw.split(".")
    if len(labels) > 2 and len(labels[-1]) == 2 and len(labels[-2]) <= 3:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


@dataclass(frozen=True)
class Firm:
    key: str
    country: str
    name: str
    rows: tuple[Record, ...]
    names: tuple[str, ...]
    directory_ids: tuple[str, ...]
    conflicts: tuple[str, ...]

    @property
    def lead_id(self):
        return "OBR-" + self.country + "-" + self.key[:12].upper()


def _firm(country, main_key, rows, sources, ambiguous):
    # Conflicting official IDs within a register and unrelated websites
    # keep the entire cluster on hold. Do not manufacture corroboration.
    ids = defaultdict(set)
    websites = set()
    names = set()
    for record in rows:
        names.update([record.name, *record.aliases])
        if record.registration:
            ids[sources[record.source].domain].add(identity(record.registration))
        if record.website:
            websites.add(_publisher(urlsplit(record.website).hostname))
    flags = []
    if any(len(values) > 1 for values in ids.values()):
        flags.append("registration_conflict")
    if len(websites) > 1:
        flags.append("website_conflict")
    if ambiguous:
        flags.append("ambiguous_alias")
    keys = {legal_key(n) for n in names}
    preferred = min(rows, key=lambda row: (
        sources[row.source].kind != "government", not row.registration,
        sources[row.source].kind != "company", -len(row.name), row.name))
    return Firm(_digest([country, main_key]), country, preferred.name, tuple(rows), tuple(sorted(names)),
                _directory_refs(country, keys), tuple(flags))


def _group(records, sources):
    groups = defaultdict(list)
    for r in records:
        groups[(r.country, legal_key(r.name))].append(r)
    aliases = defaultdict(set)
    for k, rows in groups.items():
        for row in rows:
            for a in row.aliases:
                alt = (k[0], legal_key(a))
                if alt != k and len(alt[1].replace(" ", "")) >= 5:
                    aliases[alt].add(k)
    # Only direct, unambiguous links. A chain, cycle or alias shared by
    # unrelated registrants cannot vouch for either organisation.
    skip, hold = set(), set()
    for target, parents in aliases.items():
        parent = min(parents)
        if len(parents) != 1 or parent in aliases:
            hold.update([target, *parents])
        elif target in groups:
            groups[parent].extend(groups[target])
            skip.add(target)
    for k, rows in groups.items():
        if k not in skip:
            yield _firm(*k, rows, sources, k in hold)


@dataclass(frozen=True)
class Claim:
    firm: str
    row: Record
    label: str
    part: object


class Book:
    def __init__(self, *, sources, records, screen=UNAVAILABLE, version=None, problems=(), refresh=None):
        self.sources = dict(sources)
        self.screen = screen
        self.problems = tuple(problems)
        self.refresh = refresh or {}
        self.version = version or _digest([_FORMAT_VERSION, [s.model_dump() for s in sources.values()],
                                           [r.model_dump() for r in records], screen.source_hash])
        self.firms = {f.lead_id: f for f in _group(records, sources)}
        self.keys = defaultdict(list)
        self.codes = defaultdict(set)
        activity = defaultdict(lambda: defaultdict(set))
        for key, firm in self.firms.items():
            coverage = activity[firm.country]
            coverage["firms"].add(key)
            for row in firm.rows:
                coverage["sources"].add(row.source)
                if row.scope == "product":
                    coverage["product"].add(key)
                if row.scope == "identity":
                    continue
                for code in row.hs:
                    self.codes[code[:4]].add(key)
                for phrase in (*row.products, *row.native):
                    for part in products(phrase):
                        claim = Claim(key, row, phrase, part)
                        self.keys[part.head].append(claim)
                        if part.head == "valve_body" and "casting" in part.tokens:
                            self.keys["valve_casting"].append(claim)
        self._by_day = None
        self.links = {sid: set() for sid in (firm.supplier_id for firm in SUPPLIER_CATALOG)}
        for key, firm in self.firms.items():
            for sid in firm.directory_ids:
                self.links[sid].add(key)
        self.coverage = {c: {k: len(activity[c][k]) for k in ("firms", "product", "sources")} for c in LOCATIONS}

    def availability(self, allowed, location):
        """Count unavailable publishers only within the requested geography."""
        failures = self.refresh.get("failed_sources", ())
        if not failures or len(allowed) == len(LOCATIONS):
            return self.refresh
        scope = EMIRATES.get(location)
        relevant = {r.source for firm in self.firms.values() if firm.country in allowed
                    for r in firm.rows if r.source in failures and (not scope or r.city in scope)}
        relevant.update(set(failures) & {"un-entities", "identity"})
        return {**self.refresh, "failed": len(relevant), "failed_sources": sorted(relevant)}

    def at(self, on):
        # Date rollover matters even when a publisher has no new revision.
        cached = self._by_day
        if cached and cached[0] == on:
            return cached[1]
        summary = {k: {**counts, "current_product": 0, "current_maker": 0} for k, counts in self.coverage.items()}
        for firm in self.firms.values():
            roles = {r.role for r in firm.rows if r.scope == "product" and r.freshness(self.sources[r.source], on) == "current"}
            if roles:
                summary[firm.country]["current_product"] += 1
                summary[firm.country]["current_maker"] += int("manufacturer" in roles)
        self._by_day = on, summary
        return summary

    def emirates(self, on):
        data = {}
        for code, (en, ar) in EMIRATES.items():
            rows = [(key, r) for key, f in self.firms.items() if f.country == "AE"
                    for r in f.rows if r.city in (en, ar)]
            active = [(key, r) for key, r in rows if r.scope == "product"
                      and r.freshness(self.sources[r.source], on) == "current"]
            data[code] = {"en": en, "ar": ar, "firms": len({k for k, _ in rows}),
                          "sources": len({r.source for _, r in rows}),
                          "product": len({k for k, r in rows if r.scope == "product"}),
                          "current_product": len({k for k, _ in active}),
                          "current_maker": len({k for k, r in active if r.role == "manufacturer"})}
        return data

    @property
    def register(self):
        from cepa.schedules import as_of_today
        on = as_of_today()
        geo = self.at(on)
        return {"edition": self.version, "locations": geo, "emirates": self.emirates(on), "corridors": MARKETS,
                "checked": on.isoformat(), "current_product": sum(s["current_product"] for s in geo.values()),
                "current_maker": sum(s["current_maker"] for s in geo.values()),
                "location_count": len(LOCATIONS), "corridor_count": len(MARKETS),
                "firms": len(self.firms), "sources": len(self.sources), "original": len(SUPPLIER_CATALOG),
                "countries_with_product_evidence": sum(bool(s["current_product"]) for s in geo.values()),
                "source_errors": list(self.problems), "refresh": self.refresh,
                "screen": self.screen.details()}


def read_json(path, digest, *, limit=FILE_LIMIT):
    if (path.is_symlink() or not path.is_file() or path.stat().st_size > limit
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("Bad supplier data file.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Supplier evidence checksum mismatch.")
    if path.suffix == ".gz":
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Supplier data exceeds limit.")
    return json.loads(raw.decode("utf-8-sig"))


def _overlay():
    value = os.environ.get("ORIGINBRIDGE_SUPPLIER_CACHE", "")
    if not value:
        return None, ""
    path = Path(value)
    if not path.is_absolute() or path.is_symlink():
        return None, "unreadable"
    try:
        with (path / "current").open("r", encoding="ascii") as f:
            head = f.read(70).strip()
        if re.fullmatch(r"[a-f0-9]{64}", head):
            return path, head
    except FileNotFoundError:
        return path, ""
    except (OSError, UnicodeError):
        pass
    return None, "unreadable"


def _load(manifest, folder, head):
    sources, rows = {}, []
    problems = []
    screen = UNAVAILABLE
    refresh = {}
    hashes = []
    for name, digest in sorted(manifest.items()):
        try:
            if not re.fullmatch(r"[a-z0-9_-]+\.json(?:\.gz)?", name):
                raise ValueError("Invalid source name.")
            raw = read_json(ROOT / name, digest)
            if name == "un-entities.json":
                screen = Screen.load(raw)
            else:
                subset, records = dataset(raw)
                if sources.keys() & subset.keys():
                    raise ValueError("Duplicate publication ID.")
                sources.update(subset)
                rows.extend(records)
            hashes.append(digest)
        except (ValueError, OSError, EOFError, KeyError, TypeError, AttributeError):
            problems.append(name)
    from cepa.discovery.manifest import DATA, LAST_CHECK
    if manifest == DATA and LAST_CHECK:
        refresh = dict(LAST_CHECK)
        hashes.append(_digest(refresh))
    if head:
        try:
            if not folder:
                raise ValueError("Missing cache.")
            from cepa.discovery.refresh import apply_cache
            sources, rows, screen, refresh = apply_cache(folder, head, sources, rows, screen)
            hashes.append(head)
        except (ValueError, OSError, EOFError, KeyError, TypeError, AttributeError):
            problems.append("public_refresh")
    if not rows:
        problems.append("no_public_evidence")
    return Book(sources=sources, records=rows, screen=screen, refresh=refresh,
                problems=problems, version=_digest([_FORMAT_VERSION, hashes, problems]))


def current():
    global _EDITION, _CURRENT
    folder, head = _overlay()
    edition = (folder, head)
    if _CURRENT is not None and _EDITION == edition:
        return _CURRENT
    with _LOCK:
        if _CURRENT is None or _EDITION != edition:
            from cepa.discovery.manifest import DATA
            _CURRENT = _load(DATA, folder, head)
            _EDITION = edition
        return _CURRENT
