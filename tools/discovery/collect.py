"""Autonomous public directory mirror. The collector never receives a shipment or a component.

Public catalogue and employer directories discover new organisations. Company
product pages corroborate specific articles. Company identity and organisation
name checks are independent. Only the selected sources advance their own dates.
Use python -m tools.discovery.collect --help for a one-time run or a worker.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Lock
import time
from urllib.parse import urlsplit
from uuid import uuid4

from cepa.discovery import index
from cepa.discovery.contracts import public_url
from cepa.discovery.manifest import DATA, REFRESH
from cepa.discovery.refresh import blank, open_bundle, validate_bundle
from cepa.discovery.screening import UN_URL, Screen
from tools.discovery import net, identities
from tools.discovery.providers import catalogues

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
DAY = 86400
LIMITS = {"un-entities": 10 * 1024 * 1024}


def isolated(sid: str, body: bytes, mode="parse"):
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL") if k in os.environ}
    env["OPENBLAS_NUM_THREADS"] = "1"
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", str(HERE / "reader.py"), sid, mode],
        input=body, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=50, check=True, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), cwd=HERE)
    return json.loads(proc.stdout)


def catalog():
    # The network layer takes URLs exclusively from the reviewed importer code.
    cards = {}
    for module in catalogues():
        for spec in module.feeds():
            sid = spec["id"]
            if sid not in REFRESH:
                continue
            if sid in cards or set(spec["countries"]) != set(REFRESH[sid]["countries"]):
                raise ValueError("Review changed public feed scope " + sid)
            cards[sid] = spec
    if cards.keys() != REFRESH.keys():
        raise ValueError("Review changed catalogue before refreshing.")
    return cards


def _save(path, body):
    temp = path.with_name("." + uuid4().hex + ".part")
    with temp.open("xb") as out:
        out.write(body)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


class Mirror:
    def __init__(self, folder, *, fetch=net.get, parse=isolated, clock=None):
        self.root = Path(folder).resolve()
        if self.root.is_relative_to(BASE) or self.root.parent == self.root:
            raise ValueError("Use a dedicated public cache outside the application tree.")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.raw = self.root / "observations"
        self.raw.mkdir(mode=0o700, exist_ok=True)
        self.day = clock or datetime.now(timezone.utc).date()
        self.on = self.day.isoformat()
        self.fetch, self.parse = fetch, parse
        self.schedule = {}
        self.lock = Lock()
        self.pace = {}
        self.cards = catalog()
        self.base = index._load(DATA, None, "")
        if self.base.problems:
            raise ValueError("Restore the packaged registry before updating.")
        self.original = [r for f in self.base.firms.values() for r in f.rows]
        self.counts = Counter(r.source for r in self.original)
        self.raw_manifest = blank(self.on)
        if (self.root / "current").exists():
            key = (self.root / "current").read_text(encoding="ascii").strip()
            self.raw_manifest = open_bundle(self.root, key)
            self._validate()
            self.raw_manifest["as_of"] = self.on
        path = self.root / "requests.json"
        if path.is_file():
            self.schedule = json.loads(path.read_bytes())

    def _validate(self):
        return validate_bundle(self.raw_manifest, self.base.sources, self.original, self.base.screen, date_check=self.day)

    def _download(self, url, limit=16 * 1024 * 1024):
        host = urlsplit(public_url(url)).hostname
        min_delay = 3.0 if host == "query.wikidata.org" else 1.75
        with self.lock:
            start = max(self.pace.get(host, 0), time.monotonic())
            self.pace[host] = start + min_delay
        time.sleep(max(0, start - time.monotonic()))
        options = ({"timeout": 57, "max_seconds": 65} if host == "query.wikidata.org" else
                   {"timeout": 32, "max_seconds": 55} if host in {"www.matrade.gov.my", "www.agriculture.gov.au"} else {})
        with self.lock:
            if self.schedule.get("publisher_wait", {}).get(host, 0) > time.time():
                raise net.FeedStatus(429)
        try:
            body = self.fetch(url, limit=limit, **options)
        except net.FeedStatus as exc:
            if exc.status == 429 or exc.retry_at > time.time():
                with self.lock:
                    wait = self.schedule.setdefault("publisher_wait", {})
                    until = max(exc.retry_at, int(time.time()) + (DAY if exc.status == 429 else 0))
                    wait[host] = max(wait.get(host, 0), until)
            raise
        dest = self.raw / sha256(body).hexdigest()
        if not dest.exists():
            _save(dest, body)
        return body

    def observe(self, key):
        if key == "un-entities":
            body = self._download(UN_URL, LIMITS[key])
            details = self.parse(key, body)
            check = Screen.load(details)
            if not self.base.screen.edition <= check.edition <= self.on:
                raise ValueError("Unexpected UN list version.")
            return details
        spec = self.cards[key]
        prior = self.base.sources[key]
        if spec["url"] != prior.url:
            raise ValueError("Changed publisher URL.")
        url = prior.url
        published = prior.published
        if spec.get("landing"):
            body = self._download(spec["landing"], limit=2_000_000)
            url, published = self.parse(key, body, "resolve")
            if (not public_url(url).startswith(REFRESH[key]["url_prefix"]) or published < (prior.published or "")
                    or published > self.on or not url.endswith(".xlsx")):
                raise ValueError("Unexpected workbook edition.")
        body = self._download(url)
        records = self.parse(key, body)
        src = prior.model_dump(exclude_none=True)
        src.update(url=url, sha256=sha256(body).hexdigest(), checked=self.on)
        if published:
            src["published"] = published
        batch = {"version": 1, "sources": [src], "records": records}
        validate_bundle({**blank(self.on), "updates": {key: batch}}, self.base.sources, self.original,
                        self.base.screen, date_check=self.day)
        return batch

    def due(self, *, force=False, only=(), limit=0):
        now = time.time()
        pools = {}
        for key in ("un-entities", *self.cards):
            if only and key not in only:
                continue
            host = urlsplit(UN_URL if key == "un-entities" else self.cards[key]["url"]).hostname
            stamp = self.schedule.get(key, {})
            # Successful checks are daily for directories and weekly for product profiles.
            interval = 7 * DAY if self.cards.get(key, {}).get("kind") == "company" else DAY
            delay = interval if stamp.get("ok") else max(DAY, stamp.get("delay", 0))
            if self.schedule.get("publisher_wait", {}).get(host, 0) > now:
                continue
            if not force and now - stamp.get("at", 0) < delay:
                continue
            pools.setdefault(host, deque()).append(key)
        order = []
        while any(pools.values()):
            for q in pools.values():
                if q:
                    order.append(q.popleft())
        return order[:limit] if limit else order

    def commit(self):
        _, _, _, info = self._validate()
        payload = gzip.compress(_json(self.raw_manifest), compresslevel=6, mtime=0)
        checksum = sha256(payload).hexdigest()
        _save(self.root / (checksum + ".json.gz"), payload)
        _save(self.root / "requests.json", _json(self.schedule))
        _save(self.root / "current", (checksum + "\n").encode("ascii"))
        return {"edition": checksum, **info}

    def _check_companies(self, budget):
        # Drop associations that were withdrawn from the product registers
        # before checking any more names. Never pass a case or request body.
        base = dict(self.raw_manifest)
        previous = base.pop("identity", None)
        sources, records, _, _ = validate_bundle(base, self.base.sources, self.original,
                                                  self.base.screen, date_check=self.day)
        verified, stats = identities.refresh(
            sources, records, previous=previous, schedule=self.schedule, checked=self.on,
            fetch=lambda url: self._download(url, limit=350000), limit=budget)
        if verified:
            self.raw_manifest["identity"] = verified
        else:
            self.raw_manifest.pop("identity", None)
        if stats["unavailable"]:
            self.raw_manifest["failures"]["identity"] = self.on
        elif stats["attempts"]:
            self.raw_manifest["failures"].pop("identity", None)
        return stats

    def once(self, *, force=False, only=(), limit=0, parallel=2, identity_budget=0):
        chosen = self.due(force=force, only=only, limit=limit)
        if not chosen and not identity_budget:
            return {"attempts": 0, "changed": 0}
        if not 0 <= identity_budget <= 60:
            raise ValueError("Use a daily public identity lookup budget from 0 to 60.")
        changed, added, removed = [], set(), set()
        failures = {}
        def read(key):
            try:
                return self.observe(key), None
            except Exception as exc:
                # Failure details may include signed redirect URLs. Expose only the class.
                return None, ("HTTP_" + str(exc.status)) if isinstance(exc, net.FeedStatus) else type(exc).__name__
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            for i, (key, (update, error)) in enumerate(zip(chosen, pool.map(read, chosen)), 1):
                self.schedule[key] = {"at": int(time.time()), "ok": not bool(error)}
                if error:
                    if error in {"HTTP_401", "HTTP_403", "HTTP_404", "HTTP_410", "HTTP_451"}:
                        self.schedule[key]["delay"] = 7 * DAY
                    failures[key] = error
                    self.raw_manifest["failures"][key] = self.on
                else:
                    self.raw_manifest["failures"].pop(key, None)
                    if key == "un-entities":
                        self.raw_manifest["screen"] = update
                    else:
                        old = self.raw_manifest["updates"].get(key)
                        if old is None:
                            prev = self.base.sources[key].sha256
                            before = {(r.country, r.name) for r in self.original if r.source == key}
                        else:
                            prev = old["sources"][0]["sha256"]
                            before = {(r["country"], r["name"]) for r in old["records"]}
                        after = {(r["country"], r["name"]) for r in update["records"]}
                        added.update(after - before)
                        removed.update(before - after)
                        if prev != update["sources"][0]["sha256"]:
                            changed.append(key)
                        self.raw_manifest["updates"][key] = update
                if i % 20 == 0:
                    print(f"Read {i} of {len(chosen)} public sources. Held {len(failures)}.", flush=True)
        checks = {}
        if identity_budget or self.raw_manifest.get("identity"):
            checks = self._check_companies(identity_budget)
        if not chosen and not checks.get("attempts"):
            return {"attempts": 0, "changed": 0}
        report = {**self.commit(), "organisation_checks": checks, "attempts": len(chosen), "changed": len(changed), "changed_sources": changed,
                  "new_listing_names": len(added), "retired_listing_names": len(removed), "errors": failures}
        _save(self.root / "report.json", _json(report))
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--public", action="store_true", help="Enable only the fixed HTTPS public sources.")
    parser.add_argument("--identity-budget", type=int, choices=range(61), default=24, metavar="0..60",
                        help="Daily number of public organisation checks, or zero to disable. Full runs only.")
    parser.add_argument("--serve", action="store_true", help="Keep checking due catalogues while this process runs.")
    parser.add_argument("--source", action="append", default=[], help="Restrict a test to a reviewed publisher ID.")
    parser.add_argument("--limit", type=int, default=0, choices=range(501), metavar="0..500")
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=2)
    args = parser.parse_args()
    if args.serve and (args.limit or args.source):
        parser.error("Worker mode uses all approved publishers.")
    if not args.public:
        parser.error("Use --public for an online public directory check. No case data is read.")
    if not set(args.source) <= (set(REFRESH) | {"un-entities"}):
        parser.error("Unknown publisher ID.")
    while True:
        mirror = Mirror(args.cache)
        if args.serve:
            request = mirror.root / "refresh.request"
            if request.is_file() and not request.is_symlink() and request.read_bytes() == b"refresh\n":
                request.unlink()
        result = mirror.once(only=args.source, limit=args.limit, parallel=args.workers,
                             identity_budget=0 if args.source or args.limit else args.identity_budget)
        print(json.dumps(result, sort_keys=True), flush=True)
        if not args.serve:
            break
        for _ in range(120):
            time.sleep(30)
            if (mirror.root / "refresh.request").is_file():
                break


if __name__ == "__main__":
    main()
