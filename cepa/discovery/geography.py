"""Keep supplier locations, buyer destinations and origin conditions separate."""
from __future__ import annotations

import re

from cepa.discovery.contracts import EMIRATES, LOCATIONS, MARKETS, normalize


_COUNTRIES = {
    "AE": "uae|the uae|united arab emirates|the united arab emirates|emirates|الامارات|الامارات العربية المتحدة",
    "AM": "armenia|ارمينيا", "BY": "belarus|بيلاروسيا", "RU": "russia|روسيا",
    "KZ": "kazakhstan|كازاخستان", "KG": "kyrgyzstan|قيرغيزستان|قرغيزستان",
    "UAE-EAEU": "eaeu|the eaeu|eurasian economic union|الاتحاد الاقتصادي الاوراسي",
}

def place(text):
    from cepa.market_chat import ALIASES
    value = normalize(text.strip())
    for code, labels in EMIRATES.items():
        if value.upper() == code or value.replace(" ", "") in {normalize(label).replace(" ", "") for label in labels}:
            return code
    if value.upper() in LOCATIONS:
        return value.upper()
    if value.upper() in MARKETS:
        return value.upper()
    for c, pattern in {**{k: v for k, v in ALIASES.items() if k in LOCATIONS}, **_COUNTRIES}.items():
        if re.fullmatch(normalize(pattern), value):
            return c
    return None


_BUYER = re.compile(
    r"(?:^|[\s,،]+)(?:(?:for|to) (?:a |the |our |my )?(?:buyers?|customers?|importers?|clients?|shipment|shipping|export)"
    r"(?: (?:in|to|from|based in))?|(?:لمشتر[ي]?|للعميل|للمشتري|للمستورد|للشحن|لشحنة|للتصدير)(?: (?:في|الي|من))?)\s+(.+)$")
_MIXED = re.compile(r"\b(?:(?:not|outside|except|excluding|exclude|avoid|anywhere but|other than|"
                    r"ما عدا|عدا|خارج|باستثناء|من غير|ليسوا|ليس|ليست|بدون|غير|لا اريد)"
                    r"(?:\s+(?:supplier[s]?|vendors?|factories|manufacturers?|companies|based|موردين|شركات|مصانع|الموردين))*"
                    r"(?:\s+(?:in|from|within|of|في|من))?)\s+(.+)$")


def ambiguous_place(text):
    text = normalize(text)
    negated = _MIXED.search(text)
    if negated:
        rest = negated[1].strip(" ,،.")
        if (place(rest) or re.search(r"\b(?:not|except|excluding|avoid|ليسوا|ليست|ليس|غير)\s+(?:in|within|from|في|من)\b", text)
                or re.search(r"\b(?:outside|anywhere except|خارج)\b", text)):
            return True
    if _BUYER.search(text):
        return True
    # Multiple location clauses are not one country. Material specifiers
    # such as "caps in HDPE from Jordan" remain component attributes.
    places = re.split(r"\s+(?:in|from|within|في|من)\s+", " " + text)
    return len(places) > 2 and any(place(t.strip(" ,،.")) for t in places[1:-1])


def source_terms(text):
    """Strip an explicitly named buyer only when a supplier area is independently identifiable."""
    buyer = _BUYER.search(text)
    if buyer and place(buyer[1]):
        first = text[:buyer.start()].strip(" ,،")
        area = re.search(r"(?:^|\s)(?:in|from|within|في|من)\s+(.+?)(?:\s+(?:for|of|ل)\s*.+)?$", first)
        if area and place(area[1]):
            return first
    return text
