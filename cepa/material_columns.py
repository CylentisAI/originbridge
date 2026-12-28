"""Assign each column to one role before reading amounts and declarations."""
from __future__ import annotations

import re

from cepa.material_values import CURRENCY_SYMBOL_MAP


def _role(raw):
    if not isinstance(raw, str) or len(raw) > 160:
        return None
    title = " ".join(re.sub(r"[_\-/]+", " ", raw.casefold()).split())
    if not title:
        return None

    def has(expression):
        return re.search(rf"(?<!\w)(?:{expression})(?!\w)", title)

    # Origin proof, supplier country and origin itself are separate facts.
    if has(
        r"dispatch|warehouse|destination|shipping|arrival|consignee|address|exporter|شحن|الوجهة"
    ):
        return None
    if has(r"proof|verified|declaration|confirmed|certificate|شهادة|إقرار|اثبات|إثبات"):
        return (
            "proof" if not has(r"reference|expiry|expires|date|number|issuer") else None
        )
    if has(r"supplier|vendor|maker|factory|manufacturer|المورد|المصنع"):
        return None if has(r"country|city|id|code|بلد") else "supplier"
    if has(r"currency|curr|ccy|العملة"):
        return "currency"
    if has(r"origin|country|made in|coo|المنشأ|الدولة"):
        return "origin"
    if has(r"hs|hsn|tariff|harmoni[sz]ed|commodity code|الرمز الجمركي") or title in (
        "code",
        "الرمز",
    ):
        return "hs"
    if (
        has(
            r"unit (?:cost|price|rate|value)|price (?:per )?unit|cost per unit|سعر الوحدة|السعر"
        )
        or title == "rate"
    ):
        return "unit"
    if has(r"qty|quantity|pieces|pcs|الكمية|العدد") or title == "units":
        return "qty"
    if (
        has(
            r"cost|price|value|amount|total|extended|ext|التكلفة|القيمة|المبلغ|الإجمالي"
        )
        or title in CURRENCY_SYMBOL_MAP
    ):
        return "total"
    if has(
        r"(?:item|part|line|material|product) (?:no|number|code|id)|sku|رقم"
    ) or title in ("line", "sr", "sl", "no.", "id"):
        return "line"
    if has(
        r"description|desc|item|material|component|part|product|ingredient|particulars|name|الوصف|الصنف|المادة|البند|المنتج"
    ):
        return "description"
    return None


def find_columns(rows):
    """Use the same grammar to recognise the header row and bind its columns."""
    candidates = []
    for number, row in enumerate(rows[:20]):
        roles = [_role(h) for h in row]
        unique = set(roles) - {None}
        if unique & {"description", "hs", "line"} and unique & {"total", "unit"}:
            score = len(unique) + int("description" in unique) + int("hs" in unique)
            candidates.append((score, number, roles))
    if not candidates:
        return None
    _, index, roles = max(candidates, key=lambda x: x[0])
    columns = {}
    for position, role in enumerate(roles):
        if role is None:
            continue
        if role in columns:
            raise ValueError(
                f"Multiple {role} columns at row {index+1}. Use a single unambiguous material table."
            )
        columns[role] = position
    return index, columns
