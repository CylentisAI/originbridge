"""Public component and plant discovery. Parsers have no network access.

Run with python -m tools.discovery.east --cache PRIVATE_DIRECTORY --out FILE
for an offline replay. --refresh fetches all the public sources first.
"""
from __future__ import annotations

import argparse
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from cepa.discovery.contracts import LOCATIONS, SOURCE_LIMIT, dataset, Record, public_url

from . import east_markets as catalogue
from . import east_registers as register
from .east_profiles import PROFILES
from .east_registers import child_feed


def _feed(key, countries, url, title, kind, publisher, **kwargs):
    return dict(id="east:" + key, countries=sorted(countries), url=url, title=title,
                kind=kind, publisher=publisher, **kwargs)


def feeds():
    for code, products in register.PLANT.items():
        url = ("https://vpic.nhtsa.dot.gov/api/vehicles/GetEquipmentPlantCodes?"
               f"year=2026&equipmentType={code}&reportType=all&format=json")
        yield _feed(f"dot-{code}", set(register._PLACES.values()) & set(LOCATIONS), url,
                    f"vPIC equipment plants · {products[0]} · all years", "government",
                    "US National Highway Traffic Safety Administration")
    yield _feed("defra", LOCATIONS,
                register.DEFRA_BASE + register.DEFRA_FILE + "23+December+2026.xlsx",
                "GB register · non-EU food processing establishments", "government",
                "UK Department for Environment, Food and Rural Affairs",
                landing="https://www.data.gov.uk/dataset/595901f1-b613-475e-a32b-c02c0085675d/"
                        "establishments-approved-to-export-gb",
                url_prefix=register.DEFRA_BASE, published="2026-12-23")
    yield _feed("hm", register._HM_MARKETS.values(),
                register.HM_BASE + "HM-Group-Supplier-List-Nov-2026.xlsx",
                "H&M Group supplier list · manufacturing units", "directory", "H&M Group",
                landing="https://hmgroup.com/sustainability/supply-chain/",
                url_prefix=register.HM_BASE, published="2026-11-01")
    yield _feed("daff", ["AU"], "https://www.agriculture.gov.au/sites/default/files/documents/"
                "dairy-export-registered-processing-establishments.pdf",
                "Dairy export processing establishments · registered operations", "government",
                "Australian Department of Agriculture, Fisheries and Forestry")
    yield _feed("alenz", ["NZ"], "https://alenz.nz/about-us/",
                "Aluminium extrusion · member companies", "trade_body", "ALENZ")
    yield _feed("kr-semiconductors", ["KR"], "https://silicon-peninsula.com/suppliers",
                "Korean semiconductor suppliers by product", "directory", "Silicon Peninsula")
    yield _feed("my-brands", ["MY"], "https://www.matrade.gov.my/en/source-from-malaysia/directories/"
                "malaysian-brands", "Malaysian Brands · selected product profiles", "government",
                "Malaysia External Trade Development Corporation", profile=True)
    yield _feed("electech", ["ID", "KH"], "https://www.gset.co.th/Article/Detail/175378",
                "GS Electech · overseas plant operations", "company", "GS Electech")
    yield _feed("kh-kohkong", ["KH"], catalogue.KOH_KONG, "Koh Kong SEZ · export tenants",
                "directory", "Koh Kong Special Economic Zone")
    # These are the customer pages with named operating export products.
    # Later pages list services, construction projects or stopped activities.
    for number in range(1, 5):
        url = catalogue.PHNOM_PENH + ("" if number == 1 else f"?limit=20&page={number}")
        yield _feed(f"kh-ppsez-{number}", ["KH"], url, f"Phnom Penh SEZ · export tenants · page {number}",
                    "directory", "Royal Group Phnom Penh SEZ")
    for category, name in catalogue.MPMA.items():
        yield _feed(f"mpma-{category}", ["MY"], "https://www.mpmadirectory.org.my/"
                    f"members-by-product-category?filter_64={category}&limit=200",
                    f"Member product groups · {name}", "trade_body",
                    "Malaysian Plastics Manufacturers Association")
    for cc in catalogue.WIKIDATA:
        yield _feed("wd-" + cc, [cc], catalogue.wikidata_url(cc),
                    f"Wikidata · country and headquarters {cc} · product statements",
                    "directory", "Wikidata contributors")
    for profile in PROFILES.values():
        yield profile.feed()


_LOOKUP = {item["id"]: item for item in feeds()}


def parse(source_id: str, body: bytes) -> list[dict]:
    spec = _LOOKUP.get(source_id)
    if not spec or not isinstance(body, bytes) or not 0 < len(body) <= SOURCE_LIMIT:
        raise ValueError("Invalid public feed or body size.")
    try:
        if source_id in PROFILES:
            result = PROFILES[source_id].read(body)
        elif source_id.startswith("east:dot-"):
            result = register.plants(source_id, body, int(source_id.split("-")[-1]))
        elif source_id.startswith("east:mpma-"):
            result = catalogue.malaysia(source_id, body, int(source_id.split("-")[-1]))
        elif source_id.startswith("east:kh-ppsez-"):
            result = catalogue.cambodia(source_id, body, int(source_id.split("-")[-1]))
        elif source_id == "east:kh-kohkong":
            result = catalogue.cambodia(source_id, body, 0)
        elif source_id.startswith("east:wd-"):
            result = catalogue.wikidata(source_id, body, spec["countries"][0])
        else:
            parser = {"east:defra": register.defra, "east:hm": register.factories,
                      "east:daff": register.dairy, "east:alenz": catalogue.aluminium_nz,
                      "east:kr-semiconductors": catalogue.chips,
                      "east:my-brands": catalogue.brands, "east:electech": catalogue.electech}[source_id]
            result = parser(source_id, body)
        rows = list(result)
        if not 0 < len(rows) <= 45000 or any(row["country"] not in spec["countries"] for row in rows):
            raise ValueError("No valid business records or wrong location.")
        for row in rows:
            Record.model_validate(row)
        return rows
    except Exception as exc:
        raise ValueError(f"Unable to verify {source_id}.") from exc


def _read_blob(cache, digest):
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid cache reference.")
    path = cache / digest
    if path.is_symlink() or path.stat().st_size > SOURCE_LIMIT:
        raise ValueError("Unsafe cached file.")
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Mismatched cached public response.")
    return data


def _save_blob(cache, data):
    digest = sha256(data).hexdigest()
    path = cache / digest
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(data)
    _read_blob(cache, digest)
    return digest


def collect(cache: Path, *, refresh: bool = False):
    """Build a full validated dataset from private content-addressed inputs."""
    cache.mkdir(exist_ok=True, parents=True)
    ledger = cache / "receipts.json"
    old = {} if refresh else json.loads(ledger.read_text("utf-8"))
    sources, records, index, receipts = [], [], {}, {}
    if refresh:
        from .net import get

        deadlines = {}

        def fetch(url, limit=SOURCE_LIMIT):
            host = urlsplit(url).hostname
            delay = deadlines.get(host, 0) - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            sparql = host == "query.wikidata.org"
            deadlines[host] = time.monotonic() + (3 if sparql else 1.75)
            return get(url, limit=limit, timeout=57 if sparql else 30, max_seconds=65)

    for spec in feeds():
        key = spec["id"]
        info = {k: spec[k] for k in ("id", "url", "title", "publisher", "kind", "published") if k in spec}
        receipt = {} if refresh else old[key]
        if "landing" in spec:
            if refresh:
                receipt["landing"] = _save_blob(cache, fetch(spec["landing"], limit=2_000_000))
            info["url"], info["published"] = child_feed(key, _read_blob(cache, receipt["landing"]))
            if not public_url(info["url"]).startswith(spec["url_prefix"]):
                raise ValueError("Off-site public resource.")
            index[receipt["landing"]] = receipt["landing"]
        if refresh:
            data = fetch(info["url"])
            receipt.update(url=info["url"], checked=date.today().isoformat(), sha256=_save_blob(cache, data))
        if receipt["url"] != info["url"]:
            raise ValueError("Public URL does not match the receipt.")
        digest = receipt["sha256"]
        rows = parse(key, _read_blob(cache, digest))
        index[digest] = digest
        sources.append(dict(info, checked=receipt["checked"], sha256=digest))
        records.extend(rows)
        receipts[key] = receipt
    payload = dict(version=1, sources=sources, records=records)
    dataset(payload, prefix="east")
    if refresh:
        for target, value in [(cache / "index.json", index), (ledger, receipts)]:
            _replace(target, json.dumps(value, sort_keys=True, indent=2).encode())
    return payload


def _replace(target: Path, body: bytes):
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        stream.write(body)
    Path(stream.name).replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--refresh", action="store_true", help="GET only the registered public sources")
    args = parser.parse_args()
    payload = collect(args.cache, refresh=args.refresh)
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    if args.out.name.endswith(".json.gz"):
        data = gzip.compress(data, mtime=0)
    elif not args.out.name.endswith(".json"):
        raise ValueError("Expected .json or .json.gz destination.")
    _replace(args.out, data)
    print(len(payload["sources"]), "sources,", len(payload["records"]), "rows,", sha256(data).hexdigest())


if __name__ == "__main__":
    main()
