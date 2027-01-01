"""Renew only the expiring shares of a split purchase, with one atomic edition."""
from __future__ import annotations
from cepa import ops_store as st, supply_lots

_UNIT_AR = {
    "units": "وحدة",
    "sets": "طقم",
    "lots": "دفعة",
    "kg": "كغ",
    "metres": "متر",
    "rolls": "لفات",
    "cartons": "صناديق",
}


def purchase(body, case):
    supply = body.get("supply")
    if (
        not supply
        and case
        and body.get("case_id") == case.get("case_id")
        and body.get("seal") == case.get("seal_hash")
    ):
        supply = supply_lots.signed(case)
    return supply or {}


def required(supply, through):
    """Return new requests and the sources whose existing coverage is sufficient."""
    ids = supply["supplier_ids"]
    rows = supply.get("lots", [])
    if (
        not supply.get("allocated")
        or [r["supplier_id"] for r in rows] != ids
        or len(set(ids)) != len(ids)
        or not all(
            r.get("name") and r.get("quantity") and r.get("unit") and r.get("offer_hash") for r in rows
        )
    ):
        return [], []
    request, keep = [], []
    for r in rows:
        end = r.get("declaration_until")
        if end and end >= through.isoformat() and r.get("declaration_ref") and r.get("declaration_hash"):
            keep.append(r)
        else:
            request.append(r)
    return request, keep


def summary(lot):
    return {key: lot.get(key) for key in ("supplier_id", "name", "quantity", "unit", "declaration_until")}


def instructions(lot):
    num = lot["quantity"]
    unit = lot["unit"]
    return (
        f" State your company name and the exact quantity for your share in the signed original ({num} {unit}).",
        f" اذكر اسم شركتك والكمية الدقيقة لحصتك في الأصل الموقّع ({num} {_UNIT_AR.get(unit,unit)}).",
    )


def group(supply, parts, keep):
    return {
        "parts": parts,
        "supply": supply,
        "carried": [summary(r) for r in keep],
        "basis": st.digest([supply, [x["basis"] for x in parts]]),
    }


def composite(group, parts):
    ready = sum(x["state"] == "review" and x["available"] for x in parts)
    count = len(parts)
    complete = bool(count and ready == count)
    applied = bool(count and all(r["state"] == "applied" for r in parts))
    request = any(x["request"] for x in parts)
    held = any(x["state"] == "review_route" for x in parts)
    if not parts:
        state = "unallocated"
        why = [
            "Check the signed split order before requesting declarations. This product has no complete allocation.",
            "راجع الطلب المقسّم الموقّع قبل طلب الإقرارات. توزيع الكميات غير مكتمل في هذا المنتج.",
        ]
    elif held:
        from cepa.declaration_handoff import NOTICE

        state = "review_route"
        why = list(NOTICE)
    elif applied:
        state = "applied"
        why = parts[0]["explanation"]
    else:
        state = "review" if complete else "partial" if request else "prepared"
        line = f"{ready}/{count}"
        why = [
            f"Split order · {line} required declarations ready for your checks. Review each supplier’s own share before saving one product version.",
            f"طلب مقسّم · {line} من الإقرارات المطلوبة جاهزة للفحص. راجع حصة كل مورّد قبل حفظ إصدار واحد للمنتج.",
        ]
        if group["carried"]:
            why[0] += " Other shares retain their current declarations."
            why[1] += " تحتفظ الحصص الأخرى بإقراراتها السارية."
    return {
        "parts": parts,
        "carried": group["carried"],
        "basis": group["basis"],
        "state": state,
        "available": any(x["available"] for x in parts),
        "request": request,
        "ready": complete,
        "explanation": why,
    }


def renewed(supply, approvals):
    """Build the changed evidence on the same frozen quotes. Never reallocate a cost."""
    updates = {}
    seen = set()
    for approval in approvals:
        claim = approval["claim"]
        entry = approval["entry"]
        sid = claim["supplier_id"]
        digest = entry["file_hash"]
        if sid in updates or digest in seen or entry["supplier_id"] != sid:
            raise PermissionError("Check the separate original for every supplier.")
        seen.add(digest)
        updates[sid] = entry
    result = []
    for r in supply["lots"]:
        entry = updates.pop(r["supplier_id"], None)
        if entry:
            if (
                r["offer_hash"] != entry["lot_sha256"]
                or r["quantity"] != entry["stated_quantity"]
                or r["unit"] != entry["unit"]
            ):
                raise PermissionError("Check the original supplier, order and quantity for this declaration.")
            r = {
                **r,
                "declaration_until": entry["valid_until"],
                "declaration_ref": entry["reference"],
                "declaration_page": entry["page"],
                "declaration_hash": entry["file_hash"],
            }
        result.append(r)
    if updates or any(
        not all(row.get(k) for k in ("declaration_until", "declaration_ref", "declaration_hash"))
        for row in result
    ):
        raise PermissionError("Check the evidence for all participants.")
    expires = min(r["declaration_until"] for r in result)
    return {**supply, "lots": result}, expires
