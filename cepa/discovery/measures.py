"""Keep dimensions attached to their functions and harmonise compatible units."""
from __future__ import annotations

from decimal import Decimal, localcontext
import re

_UNITS = {
    "ml": ("ml", 1), "مل": ("ml", 1), "ملل": ("ml", 1), "مليلتر": ("ml", 1), "ملليلتر": ("ml", 1),
    "millilitre": ("ml", 1), "milliliter": ("ml", 1), "cc": ("ml", 1),
    "l": ("ml", 1000), "litre": ("ml", 1000), "liter": ("ml", 1000), "لتر": ("ml", 1000),
    "mm2": ("mm2", 1), "mm": ("mm", 1), "مم": ("mm", 1), "ملم": ("mm", 1), "millimeter": ("mm", 1), "millimetre": ("mm", 1), "cm": ("mm", 10), "سم": ("mm", 10),
    "m": ("mm", 1000), "متر": ("mm", 1000), "inch": ("mm", "25.4"), "inches": ("mm", "25.4"),
    "micron": ("um", 1), "µm": ("um", 1), "μm": ("um", 1), "um": ("um", 1),
    "v": ("v", 1), "volt": ("v", 1), "فولت": ("v", 1), "kv": ("v", 1000),
    "w": ("w", 1), "kw": ("w", 1000), "واط": ("w", 1), "الواط": ("w", 1),
    "a": ("amp", 1), "amp": ("amp", 1), "ma": ("amp", "0.001"), "g": ("g", 1), "gm": ("g", 1), "gram": ("g", 1), "gramme": ("g", 1), "mg": ("g", "0.001"),
    "kg": ("g", 1000), "جم": ("g", 1), "جرام": ("g", 1), "gsm": ("gsm", 1),
    "bar": ("bar", 1), "hz": ("hz", 1), "khz": ("hz", 1000),
    "nf": ("nf", 1), "pf": ("nf", "0.001"), "μf": ("nf", 1000), "uf": ("nf", 1000),
}
_NUMBER = r"(?:[0-9]{1,3} +)?[0-9]{1,3}\s*/\s*[0-9]{1,3}|[0-9]{1,9}(?:[.,٫][0-9]{1,8})?"
_VALUE = re.compile(r"(?<![\w./])(" + _NUMBER + r")\s*(" + "|".join(
    sorted(_UNITS, key=len, reverse=True)) + r")s?\b")
_RECT = re.compile(r"(?<![\w.])([0-9]{1,6}(?:\.[0-9]{1,5})?(?:\s*[x×]\s*[0-9]{1,6}(?:\.[0-9]{1,5})?){1,3})"
                   r"\s*(mm|cm|inch|inches|مم|ملم|سم)\b")
_LABELS = {
    "neck": "neck necksize عنق الرقبة رقبة", "length": "length long طول الطول",
    "width": "width wide عرض العرض", "thickness": "thickness thick سماكة سمك السمك",
    "height": "height high tall ارتفاع الارتفاع", "diameter": "diameter dia ø قطر القطر",
    "od": "od خارجي", "id": "id داخلي", "pitch": "pitch",
}
_DIM = {word: kind for kind, values in _LABELS.items() for word in values.split()}
_WORD = "(?:" + "|".join(sorted(_DIM, key=len, reverse=True)) + ")"
_BEFORE = re.compile(r"(?<!\w)(" + _WORD + r")\s*[:=]?\s*$")
_AFTER = re.compile(r"^\s*(" + _WORD + r")(?!\w)")
_NECK = re.compile(r"(?<![\w.])([0-9]{2,3})(?:\s*/\s*|-(?=4[0-9]{2}\b))(4[0-9]{2}|[0-9]{2})(?:\s*mm)?(?![\w.])")
_STACK = re.compile(r"(?<![\w.])(?:pco\s*[- ]?([0-9]{4})|(dn|pn|ip|m)\s*[- ]?([0-9]{1,4}))\b")
_PIECES = re.compile(r"\b([1-9])\s*-?\s*(?:pieces?|parts?|pcs?)\b")
_UNSAFE_FRACTION = re.compile(r"\d+\s*/\s*0+\s*(?:inches|inch|mm|cm)\b")
_DIM_NAMES = frozenset(_LABELS)


def _decimal(value):
    if "/" in value:
        before, after = value.split("/")
        bits = before.split()
        if int(after) == 0:
            raise ValueError("Check the measurement fraction.")
        return (Decimal(bits[0]) if len(bits) == 2 else Decimal(0)) + Decimal(bits[-1])/Decimal(after)
    return Decimal(value.replace(",", ".").replace("٫", "."))


def _num(value):
    return format(value.normalize(), "f")


def extract(text):
    """Return the unmeasured words and a tuple of (dimension, canonical token)."""
    items = []
    if _UNSAFE_FRACTION.search(text):
        raise ValueError("Check the measurement fraction.")
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*±\s*(\d+(?:\.\d+)?)\s*([a-z]+)", r" tolerance\1range\2\3 ", text)
    # A comma followed by three digits can mean a thousands separator or
    # a decimal mark. Neither interpretation warrants an exact match.
    text = re.sub(r"(?<!\d)([1-9]\d*),(\d{3})(?!\d)", r" ambiguous\1comma\2 ", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)\s*(mm|cm|ml|kg|g|bar|v|gsm|مم|مل)\b",
                  r" range\1to\2\3 ", text)
    text = re.sub(r"\b(?:outer|outside)\s+diameter\b", "od", text)
    text = re.sub(r"\b(?:inner|inside)\s+diameter\b", "id", text)
    text = re.sub(r'(?<=\d)["″](?=\s|$)', " inch ", text)
    text = re.sub(r"\b(?:aisi|ss)\s*(\d{3}l?)\b", r"steel \1", text)
    steel = bool(re.search(r"\b(?:steel|stainless|inox|aisi|ss|alloy|فولاذ|ستانلس)\b", text))

    def rect(m):
        factor = Decimal(_UNITS[m[2]][1])
        values = [_num(_decimal(t) * factor) for t in re.split(r"\s*[x×]\s*", m[1])]
        items.append(("dimensions", "x".join(values) + "mm"))
        return " "

    def neck(m):
        items.append(("thread", str(int(m[1])) + "/" + m[2]))
        return " "

    def code(m):
        if m[1]:
            items.append(("finish", "pco" + m[1]))
        else:
            items.append((m[2], m[2] + m[3]))
        return " "

    def pieces(m):
        items.append(("pieces", m[1] + "pc"))
        return " "

    # Pressure classes, nominal diameters and physical measurements use
    # separate bases. Never equate DN80 with a measured outside diameter.
    if re.search(r"\b(?:flanges?|valves?|manifolds?|pipes?|fittings?|فلنجات|فلنجة|صمام|مشعب)\b", text):
        def pressure(m):
            items.append(("class", "class:" + m[1]))
            return " "
        text = re.sub(r"\b(?:class|cl\.?|فئة)\s*[- ]?([1-9][0-9]{1,3})\b", pressure, text)
    if re.search(r"\b(?:manifolds?|مشعب(?:ات)?)\b", text):
        def valves(m):
            items.append(("valves", "valves:" + m[1]))
            return " " + m[2] + " "
        text = re.sub(r"\b([1-9][0-9]?)\s*[- ]?\s*(valves?|صمام|صمامات)\b", valves, text)

    text = _RECT.sub(rect, text)
    text = _NECK.sub(neck, text)
    text = _PIECES.sub(pieces, text)
    # Process dimensions before removing adjacent finish marks. This keeps
    # "28 mm PCO 1881 short neck ... length 141 mm" unambiguous.
    chunks = []
    done = 0
    for m in _VALUE.finditer(text):
        if m[2] == "l" and m[1] in {"304", "316", "317", "904"} and steel:
            continue
        unit, factor = _UNITS[m[2]]
        with localcontext() as ctx:
            ctx.prec = 20
            value = _decimal(m[1]) * Decimal(factor)
            token = _num(value) + unit
        start, end = m.span()
        role = None
        if unit == "mm":
            before, after = _BEFORE.search(text[done:start]), _AFTER.match(text[end:])
            if before and before[1] in ("long", "short", "high", "wide", "tall"):
                before = None
            if after and after[1] == "neck" and re.match(r"^\s*neck\s+[0-9]+\s*(?:mm|cm)\b", text[end:]):
                after = None
            if before:
                role = _DIM[before[1]]
                start = done + before.start()
            elif after:
                role = _DIM[after[1]]
                end += after.end()
            elif re.match(r"^\s*pco\s*-?\s*[0-9]{4}", text[end:]) or re.search(
                    r"pco\s*-?\s*[0-9]{4}\s*$", text[:start]):
                role = "neck"
        items.append((role or unit, role + ":" + token if role else token))
        chunks += [text[done:start], " "]
        done = end
    chunks.append(text[done:])
    return _STACK.sub(code, "".join(chunks)), tuple(items)


def display(word):
    """Show typed dimensions without internal field separators."""
    if ":" in word:
        dim, token = word.split(":", 1)
        if dim in _DIM_NAMES:
            return token + " " + dim
    return word


def discrepancies(requested, listed):
    differences = set()
    for unit, item in requested:
        values = {t for k, t in listed if k == unit}
        if values and item not in values:
            differences.update(values)
    return differences
