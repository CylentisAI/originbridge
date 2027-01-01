"""Temporary, private holds while scoped supplier media is being retrieved.

A transport receipt is not quotation evidence. Keep the original approved
terms untouched and re-read the same bounded queue in each write transaction.
"""
from __future__ import annotations

from cepa.case_store import PermissionGateError, transaction
from cepa.suppliers import supplier_label


BLOCK = "pending_evidence"


def participants(db, owner, case, spec):
    if (not owner or not spec or spec["terms"]["channel"] != "paired"
            or spec["status"] not in {"active", "selected", "paused", "sealed"}):
        return []
    from cepa.negotiation_link import pending_evidence
    return [sid for sid, peer in spec["peers"].items()
            if not peer.get("stopped") and pending_evidence(
                db, owner=owner, case_id=case["case_id"], mandate_id=spec["id"], supplier_id=sid)]


def current(owner, case, spec):
    if spec["terms"]["channel"] != "paired":
        return []
    with transaction() as db:
        return participants(db, owner, case, spec)


def touches(row, suppliers):
    return any(lot["supplier_id"] in suppliers for lot in row.get("lines", ()))


def notice(suppliers):
    names = " + ".join(supplier_label(sid) for sid in suppliers)
    return {
        "en": f"On hold · {names}. Waiting for a new supplier file. Earlier terms are for reference only.",
        "ar": f"معلّق · {names}. ننتظر ملفاً جديداً من المورد. الشروط السابقة للرجوع إليها فقط.",
    }


def check_selection(owner, case, spec):
    if spec["terms"]["channel"] == "paired":
        record = (case.get("latest_quote") or {}).get("negotiated") or {}
        if touches(record, suppliers := current(owner, case, spec)):
            raise PermissionGateError(notice(suppliers)["en"])


def hold_options(options, suppliers):
    """Keep every affected lot visible as history, including in split offers."""
    if not suppliers:
        return options
    open_rows, held = [], []
    for row in options:
        if not touches(row, suppliers):
            open_rows.append(row)
            continue
        lines = [{**line, "blocks": [BLOCK, *line["blocks"]]}
                 if line["supplier_id"] in suppliers else line for line in row["lines"]]
        held.append({**row, "eligible": False, "blocks": [BLOCK, *row["blocks"]], "lines": lines,
                     "deal": None, "margin": None, "origin": None})
    return open_rows + held


def display(case, spec, suppliers):
    """A current projection, never a replacement for the selected quote or seal."""
    preferred = next((o["option_id"] for o in spec["options"] if o["eligible"] and not touches(o, suppliers)), None)
    selected = (case.get("latest_quote") or {}).get("negotiated") or {}
    return {"pending_suppliers": suppliers, "selection_held": touches(selected, suppliers),
            "preferred": preferred, "headline": notice(suppliers)}


def project(db, owner, case, public):
    """Read inside case_store.view's transaction and leave signed snapshots immutable."""
    spec = case.get("_negotiation")
    if not db or not spec or (spec["status"] == "sealed" and not case.get("correction")):
        return
    if suppliers := participants(db, owner, case, spec):
        fields = display(case, spec, suppliers)
        public["negotiation"] = {**public["negotiation"], **fields}
        if fields["selection_held"]:
            public["can_attest"] = False
