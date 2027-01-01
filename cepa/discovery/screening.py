"""A bounded legal-entity name comparison. Never an authorisation or sanctions clearance."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import re
import xml.etree.ElementTree as ET

from cepa.discovery.contracts import day, identity, normalize

UN_URL = "https://scsanctions.un.org/resources/xml/en/name/consolidated.xml"
UN_INFORMATION = "https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list"
UAE_CHECK = "https://www.uaeiec.gov.ae/en-us/un-page?p=2"
MAX_LIST_AGE = 7
_SUFFIX = re.compile(
    r"(?:\s+(?:l l c|ltd|limited|plc|pvt|inc|company|co|corporation|corp|llc|fzc|fzco|"
    r"fze|pte|private|pty|gmbh|as|ag|bv|s a|sdn bhd|ذ م م|ش ذ م م))+$"
)


def legal_key(value: str):
    full = identity(value)
    shorter = _SUFFIX.sub("", full).strip()
    return shorter if len(shorter.replace(" ", "")) >= 6 else full


def un_snapshot(body: bytes):
    """Extract organisations and aliases only. Do not copy the individuals list."""
    if (not 1 < len(body) <= 12 * 1024 * 1024 or b"<!" in body.replace(b"\x00", b"").upper().replace(b"<!--", b"")):
        raise ValueError("Unexpected UN list input.")
    doc = ET.fromstring(body)
    edition = doc.get("dateGenerated", "")[:10]
    day(edition)
    if doc.tag != "CONSOLIDATED_LIST":
        raise ValueError("Unexpected UN list format.")
    refs = {}
    for entry in doc.findall("ENTITIES/ENTITY"):
        code = entry.findtext("REFERENCE_NUMBER", "").strip()
        names = [entry.findtext("FIRST_NAME", ""), entry.findtext("NAME_ORIGINAL_SCRIPT", ""),
                 *(row.findtext("ALIAS_NAME", "") for row in entry.findall("ENTITY_ALIAS"))]
        if not code or code in refs or not names[0].strip():
            raise ValueError("Missing or duplicate UN entity reference.")
        refs[code] = sorted(set(n.strip() for n in names if len(identity(n)) > 1 and len(n) <= 480))
    if not 100 <= len(refs) <= 10000:
        raise ValueError("Incomplete UN entity list.")
    return {"url": UN_URL, "sha256": sha256(body).hexdigest(), "edition": edition, "entities": refs}


@dataclass(frozen=True)
class Screen:
    edition: str
    source_hash: str
    by_name: dict
    count: int

    @classmethod
    def load(cls, raw):
        if raw.get("url") != UN_URL or not re.fullmatch("[a-f0-9]{64}", raw.get("sha256", "")):
            raise ValueError("Missing source for organisation list.")
        day(raw["edition"])
        if not 100 <= len(raw["entities"]) <= 10000:
            raise ValueError("Incomplete organisation list.")
        keys = {}
        for ref, labels in raw["entities"].items():
            if not re.fullmatch(r"[a-zA-Z0-9.-]{3,22}", ref) or not labels:
                raise ValueError("Unknown list reference.")
            for name in labels:
                for k in _forms(name):
                    keys.setdefault(k, set()).add(ref)
        return cls(raw["edition"], raw["sha256"], keys, len(raw["entities"]))

    def check(self, possible_names, on: date):
        refs = sorted({code for n in possible_names for k in _forms(n) for code in self.by_name.get(k, ())})
        recent = bool(self.edition) and 0 <= (on - day(self.edition)).days <= MAX_LIST_AGE
        state = "possible_match" if refs else "unavailable" if not self.edition else (
            "no_exact_match" if recent else "stale")
        return {"result": state, "references": refs}

    def details(self):
        return {"edition": self.edition or None, "source_sha256": self.source_hash or None,
                "entity_count": self.count, "url": UN_INFORMATION, "uae_check_url": UAE_CHECK,
                "max_age_days": MAX_LIST_AGE, "scope": "un_entity_names_and_aliases_only",
                "clearance": False}


def _forms(name):
    for form in (identity(name), legal_key(name)):
        key = normalize(form).replace(" ", "")
        if len(key) > 1:
            yield key


UNAVAILABLE = Screen("", "", {}, 0)
