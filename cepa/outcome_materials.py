"""Final spend on an unchanged bill, with no sourcing recommendation.

The whole production ledger can substantiate materials, or a complete set
of final invoices tied to the original BOM lines can corroborate them.
Neither route creates an order, a supplier score or a sales forecast.
"""
from collections import defaultdict
import re

from cepa import evidence_scope as binding, ops_store, outcome_evidence as evidence
from cepa.material_review import BASIS

LINE = (
    "Show one complete original item with a printed line ID, or attach the whole bill totals as a production ledger.",
    "اذكر رقم بند أصلي واحد كامل في الفاتورة، أو أرفق مجاميع كل البنود ضمن دفتر تكاليف التصنيع.",
)
CONFLICT = (
    "The material amounts or original bill references disagree. Reconcile the invoices and production ledger.",
    "تختلف مبالغ المواد أو مراجع قائمة المواد الأصلية. طابق الفواتير مع دفتر تكاليف التصنيع.",
)
CHANGED = (
    "The current bill differs from the one recorded at reconciliation. Review the signed edition before using these amounts.",
    "تختلف قائمة المواد الحالية عن القائمة المسجلة عند المطابقة. راجع النسخة الموقّعة قبل استخدام المبالغ.",
)
_LABEL = re.compile(
    r"(?m)^(?:(?:bom |material )?line(?: id)?|material id|رقم البند|البند|رمز المادة)\s*[:=#]\s*([^\n]+)$"
)
TOTALS = {"supplier_aed": "materials_aed", "uae_spend_aed": "uae_materials_aed"}


def basis(case):
    """Only a clean, unquoted assessment can use whole-bill reconciliation."""
    if case.get("review_basis") != BASIS:
        return None
    if any(case.get(k) for k in ("latest_quote","quotes","quote_count","target_line_id","selected_supplier_id")):
        raise ValueError("Review the previous sourcing decision before recording an unchanged bill.")
    lines = case["shipment"]["bom_lines"]
    return {"basis": BASIS, "bill": ops_store.digest(lines),
            "material_lines": [line["line_id"] for line in lines]}


def line_subject(case, pages, sku):
    where = None
    references = set()
    for page, text in enumerate(pages, 1):
        for number, row in enumerate(text.splitlines(), 1):
            if match := _LABEL.fullmatch(binding.normal(row)):
                references.add(binding.canonical_key(match[1]))
                where = (page, number)
    matches = [item for item in case["shipment"]["bom_lines"]
               if references == {binding.canonical_key(item["line_id"])}]
    if len(matches) != 1:
        return None, None, where or (1, 1)
    row = matches[0]
    party = binding.subject(shipment=case["shipment"], line=row["line_id"], supplier="",
                            case=case["case_id"], name=row.get("supplier_name"), sku=sku)
    return row, party, where


def summarize(docs, snapshot):
    """Aggregate each matching line once. An invoice subset cannot cover a bill."""
    supply = snapshot["supply"]
    expected = supply["material_lines"]
    totals = {}
    facts = defaultdict(dict)
    links = defaultdict(list)
    issues = []

    def hold():
        if not issues:
            issues.append(("materials", CONFLICT))

    if not expected or snapshot.get("quote_hash") or supply.get("supplier_ids"):
        hold()
    for doc in docs:
        if doc["status"] != "confirmed" or doc.get("source_conflict"):
            continue
        decision = doc["decision"]
        if doc["kind"] == "production":
            for key in TOTALS.values():
                if key in decision["facts"]:
                    value = evidence.money(decision["facts"][key]["amount"])
                    if totals.setdefault(key, value) != value:
                        hold()
        if doc["kind"] != "supplier":
            continue
        allocation = doc.get("allocation") or {}
        line = allocation.get("line")
        if (line not in expected or allocation.get("mode") != "current_line"
                or allocation.get("bill") != supply["bill"] or allocation.get("supplier_ids")
                or decision.get("allocation") != allocation or set(decision["facts"]) - TOTALS.keys()):
            hold()
            continue
        for key, slot in decision["facts"].items():
            value = evidence.money(slot["amount"])
            if facts[line].setdefault(key, value) != value:
                hold()
            links[key].append({"id": doc["id"], "page": slot["page"], "line": slot["line"],
                               "hash": doc["signature"], "line_id": line})
        if facts[line].keys() == TOTALS.keys() and facts[line]["uae_spend_aed"] > facts[line]["supplier_aed"]:
            hold()

    rolled = {}
    for key, total in TOTALS.items():
        parts = [row[key] for row in facts.values() if key in row]
        if total in totals and sum(parts) > totals[total]:
            hold()
        if len(parts) == len(expected) and parts:
            if total in totals and totals[total] != sum(parts):
                hold()
            rolled[total] = (sum(parts), links[key])
    # A partial set can contradict an aggregate even when each amount is
    # individually smaller. Its non-local portion must also fit the bill.
    if totals.keys() == set(TOTALS.values()):
        elsewhere = sum(row["supplier_aed"] - row["uae_spend_aed"]
                        for row in facts.values() if row.keys() == TOTALS.keys())
        if elsewhere > totals["materials_aed"] - totals["uae_materials_aed"]:
            hold()
    scope = {
        "mode": BASIS, "bill": supply["bill"], "lines": expected,
        "invoice_lines": [line for line in expected if line in facts],
        "missing_lines": [line for line in expected if any(
            key not in facts.get(line, {}) and total not in totals for key, total in TOTALS.items()
        )],
        "production_totals": list(totals),
    }
    return scope, rolled, issues
