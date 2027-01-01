"""Only an exact public name in the same country can supply a GLEIF observation."""
from __future__ import annotations

from hashlib import sha256
import json
import re
from urllib.parse import urlencode

from cepa.discovery.contracts import LOCATIONS, identity, label, day

ROOT = "https://api.gleif.org/api/v1/lei-records"


def lookup(name, country):
    if country not in LOCATIONS:
        raise ValueError("Unknown country.")
    return ROOT + "?" + urlencode({"filter[entity.legalName]": label(name),
                                    "filter[entity.legalAddress.country]": country, "page[size]": "8"})


def _exact(data, country, name):
    if not isinstance(data, dict):
        return False
    entity = data.get("attributes", {}).get("entity", {})
    return (data.get("type") == "lei-records" and re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", data.get("id", ""))
            and entity.get("legalAddress", {}).get("country") == country
            and identity(entity.get("legalName", {}).get("name", "")) == identity(name)
            and entity.get("category") not in {"SOLE_PROPRIETOR", "FUND", "BRANCH", "GENERAL_PARTNERSHIP"})


def match(body, name, country):
    info = json.loads(body)
    results = info.get("data")
    if (not isinstance(results, list) or not results or len(results) >= 8
            or info.get("meta", {}).get("pagination", {}).get("total", len(results)) != len(results)):
        return None
    exact = [r["id"] for r in results if _exact(r, country, name)]
    return exact[0] if len(exact) == 1 else None


def parse(body, name, country, code, checked):
    entry = json.loads(body)["data"]
    if not _exact(entry, country, name) or entry["id"] != code:
        raise ValueError("The LEI no longer matches the public name and country.")
    attrs = entry["attributes"]
    e, reg = attrs["entity"], attrs["registration"]
    title = "Global LEI Index · " + code
    source = {"id": "lei:" + code, "kind": "lei", "url": ROOT + "/" + code, "publisher": "GLEIF",
              "title": title, "checked": checked, "sha256": sha256(body).hexdigest()}
    row = {"source": source["id"], "country": country, "name": label(e["legalName"]["name"]),
           "role": "unknown", "status": "listed", "scope": "identity", "locator": "LEI " + code,
           "reference": code, "products": [], "entity_status": e["status"], "lei_status": reg["status"]}
    if reg.get("nextRenewalDate"):
        row["expires"] = day(reg["nextRenewalDate"][:10]).isoformat()
    if e.get("registeredAs") and e.get("registeredAt", {}).get("id"):
        row["registration"] = label(e["registeredAt"]["id"] + " / " + e["registeredAs"])
    return source, row
