"""Bind a review to one selected allocation in the verified edition.

The assignment comes from the signed quote. There is no live supplier lookup,
no attempt to split a display string, and no disclosure of the mandate, parties,
quantities, communication or other offers. Lot numbers are positions in this
edition. Only a calculation grant can expose a selected material's cost.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from cepa.schedules import calendar_day
from cepa.supply_lots import allocation, balanced


def selected_offer(edition):
    choices = [x for x in edition["copy"].get("change", {}).get("offers", []) if x["status"] == "selected"]
    if len(choices) != 1:
        raise ValueError("Select a single signed offer.")
    choice = choices[0]
    matches = [
        q
        for q in edition["private"]["case"]["quotes"]
        if q["index"] + 1 == choice["number"] and q["sha256"] == choice["sha256"]
    ]
    if len(matches) != 1:
        raise ValueError("The selected offer cannot be located in this edition.")
    return choice, matches[0]


def _same_evidence(record, public):
    # Replacements have a private supplier binding and a separate explicit
    # release list. Link by the exact declaration, never by row order or date.
    keys = ("sha256", "reference", "page", "source", "valid_until", "received_at", "page_basis")
    return all(record.get(k) == public.get(k) for k in keys)


def _rows(edition, quote, choice, line):
    key = line["line_id"]
    checked = quote.get("lot_checks") or {}
    review = quote.get("evidence_review") or {}
    originals = quote["negotiated"]["lines"]
    records = review.get("replacement") or []
    public = choice.get("replacement") or []
    sid = quote.get("supplier_id")
    order = allocation({"target_line_id": key, "selected_supplier_id": sid, "latest_quote": quote})
    ids = order["supplier_ids"]
    if (
        not order["allocated"]
        or len(ids) < 2
        or ids != quote.get("supplier_ids")
        or ids[0] != sid
        or not balanced(order["lots"], line["cost_aed"])
        or review.get("line_id") != key
        or review.get("quote_sha256") != choice["sha256"]
        or set(checked) != set(ids)
        or len(public) != len(records)
        or records
        and (len(records) != len(ids) or {x["supplier_id"] for x in records} != set(ids))
    ):
        return []
    rows = []
    position = quote["index"]
    for i, part in enumerate(order["lots"]):
        actor = part["supplier_id"]
        inspected = checked[actor]
        original = originals[i]
        if (
            inspected.get("quote_sha256") != choice["sha256"]
            or inspected.get("sha256") != part["offer_hash"]
            or inspected.get("quantity") != part["quantity"]
            or inspected.get("expires") != original.get("declaration_until")
            or not inspected.get("reference")
            or not part["declaration_until"]
        ):
            return []
        until = calendar_day(part["declaration_until"]).isoformat()
        row = {
            "number": i + 1,
            "valid_to": until,
            "source": "selected_lot",
            "verified_by_issuer": False,
            "location": f"case.quotes[{position}].negotiated.lines[{i}].declaration_until",
            "page": None,
            "reference": None,
        }
        if records:
            j = next(j for j, record in enumerate(records) if record["supplier_id"] == actor)
            record = records[j]
            matches = [r for r in public if _same_evidence(record, r)]
            if (
                len(matches) != 1
                or record.get("quote_sha256") != choice["sha256"]
                or record.get("lot_sha256") != part["offer_hash"]
                or record.get("line_id") != key
                or record.get("quantity") != part["quantity"]
                or record.get("unit") != part["unit"]
                or record["valid_until"] != until
            ):
                return []
            released = matches[0]
            row.update(
                {
                    k: released.get(k)
                    for k in ("page", "page_basis", "reference", "received_at", "source", "sha256")
                }
            )
            row["location"] = f"case.quotes[{position}].evidence_review.replacement[{j}]"
        if edition["role"] == "calculation":
            row["cost_aed"] = part["amount_aed"]
        rows.append(row)
    earliest = min(r["valid_to"] for r in rows)
    if (
        earliest != choice.get("valid_to")
        or earliest != line.get("declaration_expiry_date")
        or earliest != quote.get("origin_declaration_valid_until")
    ):
        return []
    return rows


def lot_projection(edition):
    """None means a single offer. An empty list means a split without defensible attribution."""
    if edition["role"] not in {"origin", "calculation"}:
        return None
    choice, quote = selected_offer(edition)
    if choice.get("source") != "negotiated":
        return None
    try:
        lots = (quote.get("negotiated") or {}).get("lines") or []
        if len(lots) == 1 and quote.get("supplier_ids") == [lots[0]["supplier_id"]]:
            return None
        key = edition["copy"]["change"]["line"]
        lines = [row for row in edition["private"]["shipment"]["bom_lines"] if row["line_id"] == key]
        if len(lines) != 1:
            return []
        return _rows(edition, quote, choice, lines[0])
    except (KeyError, IndexError, TypeError, ValueError, InvalidOperation, StopIteration):
        # A historical edition may have the aggregate but lack the later
        # lot attestations. Never guess at shares from quantities or names.
        return []


def exercise_position(edition, letter):
    """A/B/C are built-in fictional actors only. They are never assigned by index."""
    if (
        edition["role"] not in {"origin", "calculation"}
        or "change" not in edition["copy"]
        or edition["private"]["shipment"].get("sourcing_mode") != "exercise"
    ):
        return None
    _, quote = selected_offer(edition)
    negotiated = quote.get("negotiated") or {}
    if negotiated and negotiated.get("simulated") is not True:
        return None
    ids = quote.get("supplier_ids") or [quote.get("supplier_id")]
    if not all(re.fullmatch(r"AE-SAMPLE-[A-Z]", x or "") for x in ids):
        return None
    requested = "AE-SAMPLE-" + letter.upper()
    return ids.index(requested) + 1 if ids.count(requested) == 1 else None


def isolate(edition, fields, line, number):
    """Expand only a detached calculation input. No change to the signed BOM or its evidence."""
    if edition["role"] != "calculation" or line["line_id"] != edition["copy"].get("change", {}).get("line"):
        raise ValueError("Use one lot of the released material.")
    lots = lot_projection(edition)
    if not lots or not 1 <= number <= len(lots):
        raise ValueError("An exact, checked lot allocation is required.")
    key = line["line_id"]
    if (
        line["currency"] != "AED"
        or line.get("cost_foreign") is not None
        or line.get("sub_bom")
        or line.get("weight_kg") is not None
        or line["is_indirect_material"]
        or not line["origin_verified"]
        or line["packaging_role"] == "transport"
        or any(key in doc["referenced_line_ids"] for doc in fields["supporting_docs"])
    ):
        # Cost and quantity alone do not allocate mass, subcomponents or a
        # linked document across newly separated hypothetical BOM lines.
        raise ValueError("The released evidence cannot be apportioned across these lots.")
    original = fields["bom_lines"]
    slot = original.index(line)
    split = []
    for entry in lots:
        label = f"{key}/lot-{entry['number']}"
        split.append(
            {
                **line,
                "line_id": label,
                "supplier_name": "",
                "cost_aed": entry["cost_aed"],
                "declaration_expiry_date": entry["valid_to"],
                "source_reference": entry["location"],
            }
        )
    original[slot : slot + 1] = split
    chosen = lots[number - 1]
    rest = sum(Decimal(str(item["cost_aed"])) for item in lots if item["number"] != number)
    context = {**chosen, "count": len(lots), "line_cost_aed": line["cost_aed"], "unchanged_aed": float(rest)}
    return split[number - 1], context
