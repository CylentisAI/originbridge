"""Screen published organisation names against GLEIF. No case or user fields permitted."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import time

from cepa.discovery import lei
from cepa.discovery.contracts import dataset, identity
from cepa.suppliers import SUPPLIER_CATALOG
from tools.discovery.net import get


def originals():
    for s in SUPPLIER_CATALOG:
        for n in re.split(r"\s+/\s+|\s+\(", s.name):
            if n and "formerly" not in n and not n.endswith(")"):
                yield s.country, n


def names(book):
    yield from originals()
    for country in book.coverage:
        makers = [f for f in book.firms.values() if f.country == country and any(
            r.scope == "product" and r.role == "manufacturer" for r in f.rows)]
        for f in sorted(makers, key=lambda firm: (not firm.directory_ids,
                        not any(book.sources[r.source].kind == "company" for r in firm.rows),
                        -len(firm.rows), firm.key)):
            yield country, f.name


def tiers(book):
    """Fair coverage across countries. Prioritise multi-source and manufacturer claims."""
    existing = set()
    for country, name in originals():
        existing.add((country, identity(name)))
        yield country, name
    # Exact historical matches come first when their status is due.
    for f in book.firms.values():
        for r in f.rows:
            k = r.country, identity(r.name)
            if r.lei_status and k not in existing:
                existing.add(k)
                yield r.country, r.name
    grouped = {c: [] for c in book.coverage}
    for country, name in names(book):
        if (country, identity(name)) not in existing:
            grouped[country].append(name)
            existing.add((country, identity(name)))
    for i in range(max((len(v) for v in grouped.values()), default=0)):
        for country, options in grouped.items():
            if i < len(options):
                yield country, options[i]


def resolve(country, name, read):
    found = read(lei.lookup(name, country))
    key = lei.match(found, name, country)
    if not key:
        return None
    return key, read(lei.ROOT + "/" + key)


def scan(public_names, *, on, root, maximum=65, replay=False):
    """Reproducible development import. Save only public organisation lookups."""
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    indexfile, registry = root / "index.json", root / "receipt.json"
    index = json.loads(indexfile.read_bytes()) if indexfile.exists() else {}
    results = json.loads(registry.read_bytes()) if registry.exists() else {}
    total, attempts, matched = 0, 0, {}
    def fetch(url):
        nonlocal attempts
        token = sha256(url.encode()).hexdigest()
        if token in results and results[token]["day"] == on:
            h = results[token]["sha256"]
            b = (root / index[h]).read_bytes()
            if sha256(b).hexdigest() != h:
                raise ValueError("Public identity evidence changed.")
            return b
        if replay:
            raise FileNotFoundError
        if attempts >= maximum:
            raise StopIteration
        attempts += 1
        time.sleep(1.2)
        b = get(url, limit=350000, timeout=9)
        h = sha256(b).hexdigest()
        name = h + ".json"
        (root / name).write_bytes(b)
        index[h] = name
        results[token] = {"day": on, "sha256": h}
        indexfile.write_text(json.dumps(index, sort_keys=True, indent=1), encoding="utf-8")
        registry.write_text(json.dumps(results, sort_keys=True, indent=1), encoding="utf-8")
        return b
    failed = 0
    for country, name in public_names:
        try:
            item = resolve(country, name, fetch)
            total += 1
            if item:
                key, body = item
                matched[key] = lei.parse(body, name, country, key, on)
        except StopIteration:
            break
        except (KeyError, OSError, ValueError, TypeError):
            failed += 1
    out = {"version": 1, "sources": [x[0] for x in matched.values()], "records": [x[1] for x in matched.values()]}
    if matched:
        dataset(out)
    return out, {"published_names": total, "new_calls": attempts, "skipped": failed, "exact": len(matched)}


def cohort(sources, records):
    """Only names actually published in the original or public registers."""
    from cepa.discovery.index import Book
    book = Book(sources=sources, records=records)
    supported = {(r.country, identity(n)) for r in records if not r.lei_status for n in (r.name, *r.aliases)}
    supported.update((c, identity(name)) for c, name in originals())
    return tuple((c, n) for c, n in tiers(book) if (c, identity(n)) in supported)


def refresh(sources, records, *, previous, schedule, checked, fetch, limit):
    """One bounded, country-balanced rotation of corporate identity checks.

    A missing or ambiguous lookup does not delete a prior observation or
    make it current. Only an exact status record can update its own date.
    """
    from datetime import date
    from cepa.discovery.contracts import day
    today = date.fromisoformat(checked)
    roster = cohort(sources, records)
    valid = {(c, identity(n)) for c, n in roster}
    existing = {(r.country, identity(r.name)): (r.reference, sources[r.source].checked)
                for r in records if r.lei_status}
    by_id = {}
    if previous:
        prior_sources, prior_rows = dataset(previous, prefix="lei")
        for row in prior_rows:
            k = row.country, identity(row.name)
            if k in valid:
                existing[k] = row.reference, prior_sources[row.source].checked
                by_id[row.reference] = (prior_sources[row.source].model_dump(exclude_none=True),
                                        row.model_dump(exclude_none=True))
    stamp = schedule.setdefault("organisation_lookups", {})
    done = sum(it["date"] == checked for it in stamp.values())
    due = []
    for country, name in roster:
        key = country, identity(name)
        tag = sha256(("\n".join(key)).encode()).hexdigest()
        last = stamp.get(tag, {})
        ref, observed = existing.get(key, (None, None))
        if last and (today - day(last["date"])).days < (10 if last["ok"] else 2):
            continue
        if ref and (today - day(observed)).days < 7:
            continue
        due.append(((0 if ref else 1, last.get("date", "")), country, name, ref, tag))
    attempted, hits, missed = 0, 0, 0
    for _, country, name, ref, tag in sorted(due, key=lambda item: item[0])[:max(0, limit - done)]:
        attempted += 1
        success = False
        try:
            if ref:
                observed = (ref, fetch(lei.ROOT + "/" + ref))
            else:
                observed = resolve(country, name, fetch)
            if observed:
                code, raw = observed
                src, row = lei.parse(raw, name, country, code, checked)
                dataset({"version": 1, "sources": [src], "records": [row]}, prefix="lei")
                by_id[code] = src, row
                hits += 1
            success = True
        except (ValueError, KeyError, TypeError, OSError, UnicodeError, AttributeError, IndexError, OverflowError):
            missed += 1
        stamp[tag] = {"date": checked, "ok": success}
        if missed >= 4:
            break
    result = None
    if by_id:
        result = {"version": 1, "sources": [by_id[k][0] for k in sorted(by_id)],
                  "records": [by_id[k][1] for k in sorted(by_id)]}
    return result, {"attempts": attempted, "exact": hits, "unavailable": missed}
