"""Untrusted public facts. A directory listing is not evidence of origin or consent."""
from __future__ import annotations

from datetime import date, timedelta
import ipaddress
import re
from typing import Literal
from urllib.parse import parse_qsl, unquote, urlsplit
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from cepa.planning.treaties import TREATIES

EAEU = ("AM", "BY", "KZ", "KG", "RU")
MARKETS = {k: EAEU if k == "UAE-EAEU" else (k[4:],) for k in TREATIES}
LOCATIONS = {"AE": "AE", **{c: k for k, group in MARKETS.items() for c in group}}
EMIRATES = {
    "AE-AZ": ("Abu Dhabi", "أبوظبي"), "AE-AJ": ("Ajman", "عجمان"), "AE-DU": ("Dubai", "دبي"),
    "AE-FU": ("Fujairah", "الفجيرة"), "AE-RK": ("Ras Al Khaimah", "رأس الخيمة"),
    "AE-SH": ("Sharjah", "الشارقة"), "AE-UQ": ("Umm Al Quwain", "أم القيوين")}
EVIDENCE_AGE = 180
SOURCE_LIMIT = 16 * 1024 * 1024
_SENSITIVE = re.compile(
    r"(?i)^(?:key|api[_-]?key|access[_-]?token|auth|auth_token|signature|sig|sid|session(?:id)?|"
    r"pass(?:word)?|jwt|bearer|token|email|phone|mobile|x-amz-.+|client_secret|code_verifier)$"
)
_PERSONAL = re.compile(r"(?i)[\w.+-]+@[\w.-]+\.\w+|(?:\+|00)\d{1,3}(?:[\s()-]*\d){7,13}\b")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u061c\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
_INSTRUCTION = re.compile(
    r"(?i)\b(?:ignore (?:all |any |your )*(?:prior|previous|instructions)|"
    r"(?:system|developer|assistant) (?:prompt|message)|send (?:payment|money|funds)|"
    r"override (?:the )?(?:instructions?|rules?)|approve (?:outreach|order)|javascript:|data:text/html)"
    r"|تجاهل (?:التعليمات|كل التعليمات)|أرسل الأموال"
)


def label(value: str, size: int = 220) -> str:
    if (not isinstance(value, str) or not value.strip() or len(value) > size
            or _CONTROL.search(value) or _INSTRUCTION.search(value) or _PERSONAL.search(value)
            or re.search(r"(?i)(?:<[/!?a-z]|(?:https?|ftp)://|www\.)", value)):
        raise ValueError("Invalid public evidence label.")
    return " ".join(value.split())


def public_url(value: str) -> str:
    if (not isinstance(value, str) or len(value) > 1600 or _CONTROL.search(unquote(value))
            or re.search(r'''[\s<>"\\]''', value) or _PERSONAL.search(unquote(value))):
        raise ValueError("Expected a public HTTPS link.")
    parts = urlsplit(value)
    host = parts.hostname or ""
    if (parts.scheme != "https" or parts.username is not None or parts.password is not None
            or parts.port not in (None, 443) or not re.fullmatch(
                r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
            or host.rsplit(".", 1)[1] in {"onion", "internal", "test", "local", "localhost", "invalid", "arpa", "lan"}
            or any(_SENSITIVE.fullmatch(k) for q in [parts.query, parts.fragment]
                   for k, _ in parse_qsl(q, keep_blank_values=True, max_num_fields=48))):
        raise ValueError("Unsafe public link.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return value
    raise ValueError("Use a public hostname.")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text).translate(
        str.maketrans("أإآٱى٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "ااااي01234567890123456789"))
    return "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)


def identity(s: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", normalize(s)))


def day(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")
    return parsed


def publication(v: str) -> date:
    return day(v + "-01-01" if len(v) == 4 else v)


class Fact(BaseModel):
    published: str | None = None

    @field_validator("published")
    @classmethod
    def validate_edition(cls, v):
        if v is not None:
            publication(v)
        return v

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("*", mode="before")
    @classmethod
    def check_types(cls, v):
        if not isinstance(v, (str, list, tuple)) and v is not None:
            raise ValueError("Public fact expected.")
        return v

    @field_validator("expires", "checked", "valid_from", check_fields=False)
    @classmethod
    def calendar(cls, v):
        if v is not None:
            day(v)
        return v


class Source(Fact):
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}:[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
    url: str
    title: str = Field(max_length=200)
    kind: Literal["government", "trade_body", "company", "directory", "certifier", "lei"]
    checked: str
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    expires: str | None = None
    publisher: str | None = None

    @field_validator("url")
    @classmethod
    def link(cls, v):
        return public_url(v)

    @field_validator("title", "publisher")
    @classmethod
    def clean(cls, v):
        return label(v) if v is not None else v

    @property
    def domain(self):
        return (urlsplit(self.url).hostname or "").removeprefix("www.")


class Record(Fact):
    source: str
    country: str
    name: str
    role: Literal["manufacturer", "exporter", "distributor", "unknown"]
    products: tuple[str, ...] = Field(max_length=128)
    locator: str
    website: str | None = None
    city: str | None = None
    registration: str | None = None
    hs: tuple[str, ...] = Field(default=(), max_length=128)
    aliases: tuple[str, ...] = Field(default=(), max_length=128)
    native: tuple[str, ...] = Field(default=(), max_length=128)
    scope: Literal["product", "sector", "identity"]
    status: Literal["listed", "active", "inactive", "unknown"]
    expires: str | None = None
    valid_from: str | None = None
    reference: str | None = None
    standard: str | None = None
    entity_status: Literal["ACTIVE", "INACTIVE", "NULL", "UNKNOWN"] | None = None
    lei_status: str | None = Field(default=None, pattern=r"^[A-Z_]{3,32}$")

    @field_validator("website")
    @classmethod
    def link(cls, v):
        return public_url(v) if v is not None else v

    @field_validator("locator")
    @classmethod
    def where(cls, v):
        return label(v, 250)

    @field_validator("country")
    @classmethod
    def territory(cls, v):
        if v not in LOCATIONS:
            raise ValueError("Unknown supplier location.")
        return v

    @field_validator("name", "city", "registration", "reference", "standard")
    @classmethod
    def clean(cls, v):
        return label(v) if v is not None else v

    @field_validator("products", "aliases", "native")
    @classmethod
    def names(cls, v):
        return tuple(dict.fromkeys(label(item) for item in v))

    @field_validator("hs")
    @classmethod
    def codes(cls, v):
        if any(not re.fullmatch(r"[0-9]{4}(?:[0-9]{2}){0,4}", c) for c in v):
            raise ValueError("Invalid public HS code.")
        return tuple(dict.fromkeys(v))

    @model_validator(mode="after")
    def check(self):
        if not identity(self.name) or (self.scope == "product" and not (self.products or self.native)):
            raise ValueError("Missing public supplier or product.")
        if self.valid_from and self.expires and self.valid_from > self.expires:
            raise ValueError("Invalid certificate dates.")
        return self

    def freshness(self, source: Source, on: date) -> str:
        if self.status == "inactive":
            return "inactive"
        dates = [day(source.checked), *(publication(v) for v in [self.published, source.published] if v)]
        if max(dates) > on or (self.valid_from and day(self.valid_from) > on):
            return "future"
        if any(exp and day(exp) < on for exp in (source.expires, self.expires)):
            return "expired"
        if (on - min(dates)) > timedelta(days=EVIDENCE_AGE):
            return "stale"
        return "current"


def dataset(raw: dict, *, prefix: str | None = None):
    """Validate each atomic import before replacing any current supplier records."""
    if (not isinstance(raw, dict) or set(raw) != {"version", "sources", "records"}
            or type(raw["version"]) is not int or raw["version"] != 1
            or not isinstance(raw["sources"], list) or not isinstance(raw["records"], list)
            or not 0 < len(raw["sources"]) <= 15000 or not 0 < len(raw["records"]) <= 150000):
        raise ValueError("Invalid supplier evidence file.")
    sources = {}
    for d in raw["sources"]:
        src = Source.model_validate(d)
        if src.id in sources or (prefix and not src.id.startswith(prefix + ":")):
            raise ValueError("Invalid supplier publisher identifier.")
        sources[src.id] = src
    rows = []
    for d in raw["records"]:
        row = Record.model_validate(d)
        if row.source not in sources:
            raise ValueError("Unknown public supplier source.")
        if (row.lei_status or row.entity_status or sources[row.source].kind == "lei") and (
                sources[row.source].kind != "lei" or row.scope != "identity" or not row.lei_status
                or not row.entity_status or not re.fullmatch("[0-9A-Z]{18}[0-9]{2}", row.reference or "")
                or sources[row.source].url != "https://api.gleif.org/api/v1/lei-records/" + row.reference):
            raise ValueError("Require a matching GLEIF record.")
        if row.status in {"active", "inactive"} and sources[row.source].kind != "government":
            raise ValueError("Only an explicit government status may determine registry activity.")
        rows.append(row)
    return sources, rows
