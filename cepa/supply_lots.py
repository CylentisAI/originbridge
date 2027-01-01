"""Project a chosen offer once for the passport, portfolio and outcome book.

The classic case keeps its lead supplier for routing. That ID has never
identified all the lots in a split order. Membership, prices and quantities
come from the negotiated record, never from splitting a display name.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from cepa.ops_store import digest
from cepa.suppliers import DIRECTORY_BY_ID, SIMULATED_SUPPLIERS

_NAMES = {s.supplier_id: s.name for s in (*DIRECTORY_BY_ID.values(), *SIMULATED_SUPPLIERS)}


def _money(number):
    value = Decimal(str(number))
    if not value.is_finite() or value < 0 or value.quantize(Decimal(".01")) != value:
        raise ValueError("Invalid supplier allocation.")
    return value


def balanced(lots, amount):
    try:
        names = {r["supplier_id"] for r in lots}
        return (
            len(lots) == len(names) > 0
            and all(names)
            and all(r.get("name") and r.get("offer_hash") and _money(r["amount_aed"]) > 0 for r in lots)
            and sum(_money(r["amount_aed"]) for r in lots) == _money(amount)
        )
    except (KeyError, TypeError, InvalidOperation, ValueError):
        return False


def allocation(case):
    """Small owner-only view. It contains neither messages nor contact data."""
    quote = case.get("latest_quote") or {}
    primary = case.get("selected_supplier_id")
    record = quote.get("negotiated") or {}
    source = record.get("lines") or []
    chosen = [x.get("supplier_id") for x in source]
    declared = quote.get("supplier_ids") or []
    ids = list(dict.fromkeys(v for v in (*chosen, *declared, quote.get("supplier_id"), primary) if v))
    same = bool(primary and primary in ids and (not declared or declared == ids))
    review = quote.get("evidence_review") or {}
    checks = quote.get("lot_checks") or {}
    replacements = {r["supplier_id"]: r for r in review.get("replacement", [])}
    rows = []
    for row in source or ([{"supplier_id": primary}] if primary and not record else []):
        sid = row.get("supplier_id")
        if not sid:
            continue
        individual = checks.get(sid, {})
        renewal = replacements.get(sid, {})
        name = _NAMES.get(sid) or (
            (case.get("selected_supplier") or {}).get("name") if len(ids) == 1 else None
        )
        rows.append(
            {
                "supplier_id": sid,
                "name": name,
                "quantity": row.get("quantity"),
                "unit": row.get("unit"),
                "amount_aed": row.get("delivered_total_aed", quote.get("quoted_price_aed")),
                "lead_days": row.get("lead_time_days", quote.get("lead_time_days")),
                "offer_hash": row.get("sha256", quote.get("sha256")),
                "declaration_until": renewal.get("valid_until")
                or row.get("declaration_until", quote.get("origin_declaration_valid_until")),
                "declaration_ref": renewal.get("reference")
                or individual.get("reference")
                or (review.get("reference") if len(ids) == 1 else None),
                "declaration_page": renewal.get("page") or (review.get("page") if len(ids) == 1 else None),
                "declaration_hash": renewal.get("sha256")
                or individual.get("sha256")
                or (review.get("evidence_sha256") if len(ids) == 1 else None),
            }
        )
    if record:
        same = bool(
            same
            and chosen == ids
            and digest(record) == quote.get("sha256")
            and all(x.get("unit") == record.get("unit") for x in rows)
            and all(
                isinstance(x.get("quantity"), int)
                and not isinstance(x["quantity"], bool)
                and x["quantity"] > 0
                for x in rows
            )
            and sum(x["quantity"] for x in rows) == record.get("quantity")
        )
    valid = bool(
        same and ids == [r["supplier_id"] for r in rows] and balanced(rows, quote.get("quoted_price_aed"))
    )
    return {
        "line": case.get("target_line_id"),
        "quote_hash": quote.get("sha256"),
        "supplier_ids": ids,
        "lots": rows,
        "allocated": valid,
    }


def singleton(ids):
    return ids[0] if len(ids) == 1 else None


def signed(case):
    return allocation(case) if case.get("seal_hash") else {}


def carried(before, after):
    """Keep an unchanged purchase basis across unrelated product revisions.

    If a combined line changes cost we no longer know the split. Retain its
    membership, but withhold the concentration calculation. Changed suppliers,
    components or classifications never inherit prior shares.
    """
    source = before.get("supply") or {}
    if len(source.get("supplier_ids", [])) < 2:
        return {}

    def line(body):
        return next((r for r in body["shipment"]["bom_lines"] if r["line_id"] == source["line"]), None)

    old, new = line(before), line(after)
    if not old or not new or old.get("supplier_name") != new.get("supplier_name"):
        return {}
    if any(
        old.get(k) != new.get(k)
        for k in ("description", "hs_code", "origin_country", "cost_aed", "currency", "cost_foreign")
    ):
        return {
            "line": source["line"],
            "supplier_ids": source["supplier_ids"],
            "lots": [],
            "allocated": False,
        }
    if any(
        old.get(k) != new.get(k) for k in ("declaration_expiry_date", "source_reference", "origin_verified")
    ):
        # The material cost is still valid. A manual source update is not
        # evidence that every original supplier has signed a new declaration.
        return {
            **source,
            "lots": [
                {
                    **r,
                    "declaration_ref": None,
                    "declaration_hash": None,
                    "declaration_until": None,
                    "declaration_page": None,
                }
                for r in source["lots"]
            ],
        }
    return source


def costs(passport, item):
    """Exact external spend for one BOM input. Empty key means unknown."""
    order = passport.get("supply") or {}
    if order.get("line") != item.line_id or len(order.get("supplier_ids", [])) < 2:
        return [(item.supplier_name, item.cost_aed)]
    rows = order.get("lots") or []
    if (
        not order.get("allocated")
        or not balanced(rows, item.cost_aed)
        or order["supplier_ids"] != [r["supplier_id"] for r in rows]
    ):
        return [("", item.cost_aed)]
    return [(r["name"], r["amount_aed"]) for r in rows]
