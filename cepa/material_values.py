"""Read one explicit monetary value. Extend units before conversion or rounding."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
import unicodedata

from cepa.schedules import FX_TO_AED, convert_to_aed


CURRENCY_SYMBOL_MAP: dict[str, str] = {
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "¥": "CNY",
    "cny": "CNY",
    "rmb": "CNY",
    "₹": "INR",
    "inr": "INR",
    "rs": "INR",
    "rs.": "INR",
    "aed": "AED",
    "dhs": "AED",
    "dh": "AED",
    "درهم": "AED",
    "aud": "AUD",
    "a$": "AUD",
    "jpy": "JPY",
    "chf": "CHF",
    "krw": "KRW",
    "try": "TRY",
    "idr": "IDR",
    "myr": "MYR",
    "vnd": "VND",
    "clp": "CLP",
    "nzd": "NZD",
    "jod": "JOD",
    "sgd": "SGD",
    "sar": "SAR",
    "kzt": "KZT",
}
_MARKS = "|".join(
    re.escape(k) for k in sorted(CURRENCY_SYMBOL_MAP, key=len, reverse=True)
)
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+"
_VALUE = re.compile(rf"(?P<num>{_NUMBER})\s*(?P<scale>[km])?(?!\w|[.,]\d)", re.I)
_MARK = re.compile(rf"(?<![a-zA-Z])(?:{_MARKS})(?![a-zA-Z])", re.I)
_CELL = re.compile(
    rf"(?P<before>{_MARKS})?\s*(?P<num>{_NUMBER})\s*(?P<scale>[km])?\s*(?P<after>{_MARKS})?",
    re.I,
)
_QUANTITY = re.compile(
    rf"(?P<num>{_NUMBER})(?:\s*(?:pcs?\.?|pieces?|units?|kg|g|litres?|liters?|l|كغ|قطعة))?",
    re.I,
)
_SUFFIX = re.compile(rf"(?<![\w.,\-−])(?P<num>{_NUMBER})\s*(?P<scale>[km])?\s*$", re.I)
_NEXT = re.compile(
    r"^\s*(?:[–—\-/+−±]|to\s+\d|or\s+\d|per\b|each\b|approx|plus\b|excl(?:uding)?\b)",
    re.I,
)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫", "01234567890123456789,.")


def _normal(raw):
    return unicodedata.normalize("NFKC", str(raw)).translate(_DIGITS).strip()


def _currency(code):
    if code is None or not str(code).strip():
        return None
    name = _normal(code).lower()
    currency = CURRENCY_SYMBOL_MAP.get(name, name.upper())
    if currency not in FX_TO_AED:
        raise ValueError("Unsupported currency. Supply one confirmed AED value.")
    return currency


def _combine(*codes):
    found = {_currency(x) for x in codes if x}
    if len(found) > 1:
        raise ValueError("Conflicting currencies. Use one currency per material line.")
    return next(iter(found)) if found else None


def header_currency(text: str):
    # Do not silently interpret an unsupported three-letter price label as AED.
    for code in re.findall(r"(?<![a-zA-Z])[A-Za-z]{3}(?![a-zA-Z])", text):
        if code.lower() not in (
            "ext",
            "per",
            "net",
            "vat",
            "tax",
            "bom",
            "inc",
            "exw",
            "fob",
            "pcs",
        ):
            _currency(code)
    return _combine(*(m[0] for m in _MARK.finditer(text)))


def _decimal(raw, scale=None):
    try:
        amount = Decimal(str(raw).replace(",", ""))
    except (ValueError, InvalidOperation) as exc:
        raise ValueError("Use a single non-negative number.") from exc
    if (
        not amount.is_finite()
        or not 0 <= amount <= 10**15
        or amount.as_tuple().exponent < -14
    ):
        raise ValueError("Amount or precision exceeds the supported range.")
    return amount * {"k": 1000, "m": 1000000}.get((scale or "").lower(), 1)


def _terms(raw, currency=None):
    if isinstance(raw, (int, float, Decimal)) and not isinstance(raw, bool):
        return _decimal(raw), _currency(currency) or "AED"
    match = _CELL.fullmatch(_normal(raw))
    if not match:
        raise ValueError(
            "Use one complete, non-negative material amount and a supported currency."
        )
    code = _combine(currency, match["before"], match["after"]) or "AED"
    return _decimal(match["num"], match["scale"]), code


def _converted(amount, code):
    return convert_to_aed(amount, code), code, float(amount) if code != "AED" else None


def money_cell(raw, default_currency=None):
    if raw is None or not str(raw).strip():
        return 0.0, _currency(default_currency) or "AED", None
    return _converted(*_terms(raw, default_currency))


def material_price(
    *, total, unit, quantity, row_currency, total_currency, unit_currency, row
):
    try:
        quoted_total = (
            _terms(total, _combine(row_currency, total_currency))
            if total is not None
            else None
        )
        extended = None
        if unit is not None:
            amount, code = _terms(unit, _combine(row_currency, unit_currency))
            if quoted_total and quoted_total[1] != code:
                raise ValueError("The unit and total prices use different currencies.")
            if quantity is None:
                if not quoted_total:
                    raise ValueError("Quantity missing.")
            else:
                if isinstance(quantity, (int, float, Decimal)) and not isinstance(
                    quantity, bool
                ):
                    count = _decimal(quantity)
                else:
                    value = _QUANTITY.fullmatch(_normal(quantity))
                    if not value:
                        raise ValueError("Supply one positive quantity.")
                    count = _decimal(value["num"])
                if count <= 0:
                    raise ValueError("Quantity must be positive.")
                extended = (amount * count, code)
        if quoted_total and extended:
            if (
                quoted_total[1] != extended[1]
                or _converted(*quoted_total)[0] != _converted(*extended)[0]
            ):
                raise ValueError(
                    "The row total disagrees with quantity multiplied by unit price."
                )
        chosen = quoted_total or extended
        if chosen:
            return _converted(*chosen)
        return 0.0, _combine(row_currency, total_currency) or "AED", None
    except ValueError as exc:
        raise ValueError(f"Material row {row}. {exc}") from exc


def inline_money(line):
    """Prefer the amount following a currency. Never bind a preceding HS code as its value."""
    text = _normal(line)
    amounts = []
    for token in _MARK.finditer(text):
        right = text[token.end() :].lstrip()
        left = text[: token.start()].rstrip()
        next_value = _VALUE.match(right)
        sign = left
        if next_value:
            matched = next_value
            rest = right[matched.end() :]
        else:
            if re.match(r"[-−+~(]\s*\d", right):
                raise ValueError("Confirm the sign and amount of each material.")
            matched = _SUFFIX.search(left)
            if not matched or re.search(
                r"\bhs\s*(?:code)?\s*[:=]?\s*$", left[: matched.start()], re.I
            ):
                continue
            rest = right
            sign = left[: matched.start()].rstrip()
        if (
            _NEXT.match(rest)
            or re.match(r"^\s*\d", rest)
            or re.search(
                r"(?:[-−~(]|\b(?:approx|about|between|excluding|from)\s*)$", sign, re.I
            )
            or re.search(r"[.,]\d", rest[:2])
        ):
            raise ValueError("Confirm a single total amount for each material.")
        amounts.append(
            (_decimal(matched["num"], matched["scale"]), _currency(token[0]))
        )
    if len(amounts) > 1:
        raise ValueError(
            "More than one amount on a line. Separate the materials and confirm each total."
        )
    return _converted(*amounts[0]) if amounts else None
