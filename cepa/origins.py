"""Common country handling for typed amounts, spreadsheets and notes.

A city may help the reviewer read a document. It cannot substantiate a claim.
Code snapshot, 28 Dec 2026: https://unstats.un.org/unsd/methodology/m49/overview/
plus TW for the ISO alpha-2 code used in commercial documents.
"""
from __future__ import annotations

import re
import unicodedata

COUNTRY_CODES = frozenset(
    """
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ
BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM
DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS
GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN
KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ
MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM
PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV
SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI
VN VU WF WS YE YT ZA ZM ZW
""".split()
)

_NAMES = {
    "uae": "AE",
    "u.a.e": "AE",
    "u.a.e.": "AE",
    "united arab emirates": "AE",
    "الإمارات": "AE",
    "الامارات": "AE",
    "india": "IN",
    "الهند": "IN",
    "australia": "AU",
    "أستراليا": "AU",
    "استراليا": "AU",
    "china": "CN",
    "p.r.c": "CN",
    "p.r.c.": "CN",
    "prc": "CN",
    "الصين": "CN",
    "germany": "DE",
    "ألمانيا": "DE",
    "italy": "IT",
    "إيطاليا": "IT",
    "france": "FR",
    "فرنسا": "FR",
    "usa": "US",
    "u.s.a": "US",
    "united states": "US",
    "أمريكا": "US",
    "uk": "GB",
    "u.k": "GB",
    "united kingdom": "GB",
    "britain": "GB",
    "turkey": "TR",
    "turkiye": "TR",
    "türkiye": "TR",
    "تركيا": "TR",
    "indonesia": "ID",
    "إندونيسيا": "ID",
    "belgium": "BE",
    "switzerland": "CH",
    "spain": "ES",
    "netherlands": "NL",
    "south korea": "KR",
    "كوريا": "KR",
    "japan": "JP",
    "اليابان": "JP",
    "vietnam": "VN",
    "viet nam": "VN",
    "فيتنام": "VN",
    "taiwan": "TW",
    "malaysia": "MY",
    "ماليزيا": "MY",
    "chile": "CL",
    "تشيلي": "CL",
    "new zealand": "NZ",
    "نيوزيلندا": "NZ",
    "jordan": "JO",
    "الأردن": "JO",
    "الاردن": "JO",
    "serbia": "RS",
    "mauritius": "MU",
    "costa rica": "CR",
    "georgia": "GE",
    "cambodia": "KH",
    "azerbaijan": "AZ",
    "ukraine": "UA",
    "israel": "IL",
    "kazakhstan": "KZ",
    "armenia": "AM",
    "belarus": "BY",
    "kyrgyzstan": "KG",
    "russia": "RU",
    "dr congo": "CD",
    "drc": "CD",
    "kenya": "KE",
    "philippines": "PH",
    "nigeria": "NG",
    "gabon": "GA",
    "sierra leone": "SL",
    "central african republic": "CF",
    "thailand": "TH",
    "pakistan": "PK",
    "bangladesh": "BD",
    "saudi arabia": "SA",
    "singapore": "SG",
}
# An exact city in a dedicated origin field can be displayed as an unverified
# hint. Never infer manufacture from the supplier's address in a message.
_PLACES = {
    "dubai": "AE",
    "abu dhabi": "AE",
    "sharjah": "AE",
    "ajman": "AE",
    "ras al khaimah": "AE",
    "jafza": "AE",
    "jebel ali": "AE",
    "dip": "AE",
    "kezad": "AE",
    "kizad": "AE",
    "دبي": "AE",
    "أبوظبي": "AE",
    "جبل علي": "AE",
    "mumbai": "IN",
    "nhava sheva": "IN",
    "gujarat": "IN",
    "ahmedabad": "IN",
    "chennai": "IN",
    "delhi": "IN",
    "مومباي": "IN",
    "sydney": "AU",
    "melbourne": "AU",
    "brisbane": "AU",
    "shenzhen": "CN",
    "guangzhou": "CN",
    "ningbo": "CN",
    "shanghai": "CN",
    "yiwu": "CN",
    "istanbul": "TR",
    "jakarta": "ID",
    "seoul": "KR",
    "busan": "KR",
    "tokyo": "JP",
    "ho chi minh": "VN",
    "hanoi": "VN",
    "kuala lumpur": "MY",
    "port klang": "MY",
    "santiago": "CL",
    "valparaiso": "CL",
    "auckland": "NZ",
    "amman": "JO",
    "aqaba": "JO",
    "belgrade": "RS",
    "port louis": "MU",
    "san jose": "CR",
    "tbilisi": "GE",
    "phnom penh": "KH",
    "baku": "AZ",
    "kyiv": "UA",
    "odesa": "UA",
    "haifa": "IL",
    "tel aviv": "IL",
    "almaty": "KZ",
    "moscow": "RU",
    "kinshasa": "CD",
    "mombasa": "KE",
    "nairobi": "KE",
    "manila": "PH",
    "lagos": "NG",
}
_COUNTRY_IN_TEXT = re.compile(
    r"(?<!\w)(?:"
    + "|".join(
        re.escape(k)
        for k in sorted(_NAMES, key=len, reverse=True)
        if len(k) > 2 or not k.isascii()
    )
    + r")(?!\w)",
    re.I,
)
_AMBIGUITY = re.compile(
    r"\b(?:or|either|unknown|tbc|pending|unverified|not|neither|uncertain|غير|لا|ليس|أو)\b"
    r"|\b(?:office|warehouse|distributor|stockist|ships? from|shipped from|dispatch(?:ed)? from)\b",
    re.I,
)


def _norm(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("Use one country name or a two-letter origin code.")
    return " ".join(unicodedata.normalize("NFKC", value).split()).lower()


def normalize_country(raw: str | None, *, free_text=False, places=False) -> str | None:
    text = _norm(raw)
    if text in (
        "",
        "unknown",
        "n/a",
        "none",
        "tbd",
        "tbc",
        "unverified",
        "missing",
        "غير محدد",
        "غير معروف",
    ):
        return None
    if free_text:
        if _AMBIGUITY.search(text):
            return None
        found = {
            _NAMES[match[0]]
            for match in _COUNTRY_IN_TEXT.finditer(text)
            if match[0] in _NAMES
        }
        return next(iter(found)) if len(found) == 1 else None
    if text.upper() in COUNTRY_CODES:
        return text.upper()
    if text in _NAMES:
        return _NAMES[text]
    if places:
        return _PLACES.get(text)
    return None
