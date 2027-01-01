"""Attribution of invoice evidence to exactly the selected purchase.

A combined receipt can corroborate a shipment. Only individually evidenced
purchases may influence vendor-specific pricing or delay history.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import re
import json

from cepa import evidence_scope as binding, outcome_materials, supply_lots
from cepa.outcome_evidence import FACTS, as_number, key_label, money
from cepa.negotiation_terms import _quantity, _text, _COUNT, _UNITS, units_for, states_amount

INCOMPLETE = (
    "Match the full order. Use one invoice per supplier showing supplier ID and the agreed quantity, or one consolidated statement covering every named supplier.",
    "طابق الطلب بالكامل. أرفق لكل مورّد فاتورة برمزه والكمية المتفق عليها، أو كشفاً موحّداً يغطّي جميع المورّدين بأسمائهم.",
)
CHANGED = (
    "The supplier allocation no longer matches the recorded offer. Check this shipment and the exact order behind the invoice.",
    "لم يعد توزيع المورّدين يطابق العرض المسجّل. راجع الشحنة والطلب المرتبط بالفاتورة.",
)
OVERLAP = (
    "Combined and separate supplier invoices overlap. Withdraw or supersede the duplicate basis before using these totals.",
    "تتداخل فواتير الموردين المنفصلة مع الفاتورة المجمّعة. اسحب أو استبدل المستندات المكررة قبل استخدام المجاميع.",
)
SPLIT = (
    "Combined cost and delivery cover the whole line. They do not change any individual supplier’s record.",
    "تخص التكلفة والتسليم المجمّعان البند بأكمله. لا يتغيّر سجل أيّ مورّد منفرد.",
)
_PARTIAL = re.compile(
    r"\b(?:partial(?:ly)?|excludes?|excluding|not including|not (?:covered|included|for)|remaining (?:lot|balance|goods)|"
    r"short (?:shipment|delivery)|part of (?:a|the|this) (?:order|lot|supply)|different (?:production )?(?:batch|order|shipment)|"
    r"باستثناء|يستثني|لا (?:يشمل|تشمل|تغطي|يغطي)|جزئي[ةه]?|دفعة اخري|شحنة اخري)\b"
)
_COMBINED = re.compile(
    r"\b(?:consolidated|combined|aggregate|all suppliers|both suppliers|all (?:lots|allocations)|"
    r"اجمالي الموردين|موحد[ةه]?|مجمع[ةه]?|كلا الموردين|جميع الموردين|جميع الدفعات)\b"
)
_DESTINATION = re.compile(
    r"(?<!\w)(?:destination|finished (?:goods|product)|export product) hs(?: code)?\s*[:=]\s*([0-9.]+)"
)
_SINGLE_AR = re.compile(r"(?<!\w)(?:ال)?مورد\s+([ء-ي])(?!\w)")
_COMBINED_LIMIT = re.compile(
    r"\b(?:only (?:covers?|for|includes?)|(?:units?|pieces?|lots?|kg|وحدات|قطعه|قطعة) (?:only|فقط))\b"
)


def _unquoted(case):
    # An untouched record starts with {}. Withdrawing a negotiation also
    # clears that field, but the withdrawn offers remain in the case history.
    return case.get("latest_quote") in (None, {}) and not case.get("quotes") and not case.get("quote_count")


def purchase_basis(case):
    """A suggested contact is not an order. An exporter can still substantiate
    the actual cost of a BOM line without ever taking a quote through us."""
    materials = outcome_materials.basis(case)
    if _unquoted(case):
        return dict(
            line=case.get("target_line_id"), quote_hash=None, supplier_ids=[], lots=[], allocated=False,
            **(materials or {})
        )
    return supply_lots.allocation(case)


def context(db, owner, key):
    row = db.execute(
        """SELECT json_extract(record,'$.shipment') ship,
               json_extract(record,'$.review_basis') basis,
               json_extract(record,'$.latest_quote') quote,
               json_array_length(record,'$.quotes') quote_count,
               json_extract(record,'$.selected_supplier_id') supplier,
               json_extract(record,'$.target_line_id') line,
               json_extract(record,'$.selected_supplier.name') name
               FROM ob_cases WHERE owner=? AND id=?""",
        (owner, key),
    ).fetchone()
    if not row:
        raise ValueError("Unknown supplier invoice scope.")
    case = {
        "case_id": key,
        "shipment": json.loads(row["ship"]),
        "review_basis": row["basis"],
        "target_line_id": row["line"],
        "quote_count": row["quote_count"],
        "latest_quote": json.loads(row["quote"]) if row["quote"] else None,
        "selected_supplier_id": row["supplier"],
        "selected_supplier": {"supplier_id": row["supplier"], "name": row["name"]},
    }
    order = purchase_basis(case)
    parties = [binding.for_case(case, sid, db=db, owner=owner) for sid in order["supplier_ids"]]
    if _unquoted(case):
        # Bind an unquoted receipt to the shipment and the material that was
        # actually recorded, never to the next supplier in the outreach queue.
        row = next((r for r in case["shipment"]["bom_lines"] if r["line_id"] == order["line"]), {})
        party = binding.for_case(case, "", db=db, owner=owner)
        name = binding.canonical_key(row.get("supplier_name"))
        parties = [replace(party, names=(name,) if name else ())]
    return case, order, parties


def _mentions(subjects, text):
    seen = set()
    for subject in subjects:
        if any(
            re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", text) for name in subject.names if name
        ):
            seen.add(subject.supplier)
    return seen


def _flag(key, reason, p=1, i=1):
    return {"key": "source_" + key, "page": p, "line": i, "text": reason}


_FINANCIAL_LABELS = tuple(
    re.compile(r"(?m)^\s*" + re.escape(binding.normal(label)) + r"\s*[:=|]")
    for key in ("supplier_aed", "uae_spend_aed", "lead_days", "documents_complete")
    for label in key_label(key)
)
_QUANTITY = re.compile(rf"(?<![\w.,/-])({_COUNT})\s*({_UNITS})\b", re.I)
_COUNTS = re.compile(
    rf"(?<!\w)(?:quantity|qty|total quantity|الكمية|اجمالي الكمية)\s*[:=]\s*({_COUNT})(?!\d|[.,]\d)", re.I
)


def _covers_all(subjects, order, text):
    """Never use a subset of an item as the declared line total."""
    text = _text(text).casefold()
    lots = {r["supplier_id"]: r for r in order["lots"]}
    whole = sum(r["quantity"] for r in lots.values())
    unit = order["lots"][0]["unit"]
    if re.search(rf"\d+[.]\d+\s*{_UNITS}\b", text):
        return False
    found = {m.start(1): m for m in _QUANTITY.finditer(text)}
    for m in _COUNTS.finditer(text):
        found.setdefault(m.start(1), m)
    assigned = set()
    total = False
    end = 0
    for start, m in sorted(found.items()):
        qty = int(m[1].replace(",", ""))
        if m.lastindex == 2 and units_for(m[2]) != unit:
            return False
        prefix = text[max(end, start - 140) : start]
        end = m.end()
        named = _mentions(subjects, binding.normal(prefix))
        if m.lastindex != 2:
            return False
        if qty == whole:
            # A receipt must not assign a whole-order quantity to one party.
            # Only an unassigned total or an explicit joint statement is admissible.
            if named and named != lots.keys():
                return False
            if not named and not re.search(
                r"\b(?:consolidated|combined|all|total|aggregate|اجمالي|مجموع|جميع|موحد[هة]?|مجمع[هة]?)\b",
                binding.normal(prefix),
            ):
                return False
            total = True
            continue
        if len(named) != 1:
            return False
        sid = named.pop()
        if sid in assigned or qty != lots[sid]["quantity"]:
            return False
        assigned.add(sid)
    return (total and not assigned) or assigned == lots.keys()


def screen(ctx, pages, on):
    case, order, subjects = ctx
    ids = order["supplier_ids"]
    base = {"order_hash": order["quote_hash"], "line": order["line"], "participants": ids}
    line_only = _unquoted(case) and not ids and not order["quote_hash"]
    if not subjects or (not line_only and (not ids or not order["allocated"])):
        return base, _flag("allocation", CHANGED)
    material = None
    if order.get("basis") == outcome_materials.BASIS:
        material, subject, where = outcome_materials.line_subject(case, pages, subjects[0].sku)
        if not material:
            return base, _flag("material", outcome_materials.LINE, *where)
        subjects = [subject]
        base.update(line=material["line_id"], bill=order["bill"])
    union = replace(subjects[0], names=tuple({n for s in subjects for n in s.names}))
    finished = re.sub(r"\D", "", str(case["shipment"].get("product_hs_code") or ""))

    def inspect(text):
        text = binding.normal(text)
        # A cost label may contain the word "line". Strip only the literal
        # labels from the controlled field catalogue. Keep every value,
        # adjacent identifier, free-text note and second assignment.
        for label in _FINANCIAL_LABELS:
            text = label.sub("", text)
        conflicts = []

        def finished_code(m):
            stated = m[1].replace(".", "")
            if not finished or not (stated.startswith(finished) or finished.startswith(stated)):
                conflicts.append("wrong_classification")
            return " "

        text = _DESTINATION.sub(finished_code, text)
        if any("المورد " + m[1] not in union.names for m in _SINGLE_AR.finditer(text)):
            conflicts.append("wrong_supplier")
        problems = set(conflicts + union.conflicts(text, on))
        # The existing bill can contain non-UAE inputs. This confirms an
        # invoice amount only, never a UAE origin declaration or a supplier.
        if material and material.get("origin_country") != "AE":
            problems.discard("origin_conflict")
        return sorted(problems)

    text = "\n".join(pages)
    lines = [
        (p, i, line)
        for p, page in enumerate(pages, 1)
        for i, line in enumerate(page.splitlines(), 1)
        if line.strip()
    ]
    problems = inspect(text)
    if problems:
        # Locate the contradiction, including labels with a wrapped value.
        for p, i, line in lines[:2000]:
            if set(inspect(line)) & set(problems):
                return base, _flag("identity", binding.explanation(problems), p, i)
        return base, _flag("identity", binding.explanation(problems))
    normalized = binding.normal(text)
    seen = _mentions(subjects, normalized)

    def missing():
        key, message = ("material", outcome_materials.LINE) if material else ("lot", INCOMPLETE)
        for p, i, line in lines:
            if _PARTIAL.search(binding.normal(line)) or _COMBINED_LIMIT.search(binding.normal(line)):
                return base, _flag(key, message, p, i)
        return base, _flag(key, message)

    if _PARTIAL.search(normalized):
        return missing()
    if line_only:
        if _COMBINED_LIMIT.search(normalized) or _COMBINED.search(normalized):
            return missing()
        return {**base, "mode": "current_line" if material else "line_only", "supplier_ids": []}, None
    if len(ids) > 1:
        if (
            seen == set(ids)
            and _COMBINED.search(normalized)
            and not _COMBINED_LIMIT.search(normalized)
            and _covers_all(subjects, order, text)
        ):
            return {**base, "mode": "combined", "supplier_ids": ids}, None
        if len(seen) != 1 or _COMBINED.search(normalized):
            return missing()
    sid = next(iter(seen)) if seen else ids[0]
    lot = next(r for r in order["lots"] if r["supplier_id"] == sid)
    if lot["quantity"] is not None:
        flags = []
        count, minimum = _quantity(_text(text), lot, flags)
        if (
            flags
            or minimum is not None
            or (count is not None and count != lot["quantity"])
            or (len(ids) > 1 and not states_amount(text, lot))
        ):
            return missing()
    return {**base, "mode": "individual", "supplier_ids": [sid], "named": bool(seen)}, None


def summarize(docs, snapshot):
    """Check order coverage before folding separate supplier facts into line totals.

    Cost and local spend add. Whole-line lead time is the latest delivery.
    Completeness is 'yes' only if every supplier's documents are complete.
    A repeated identical number for one supplier corroborates it, never adds.
    """
    supply = snapshot.get("supply") or {}
    if supply.get("basis") == outcome_materials.BASIS:
        return outcome_materials.summarize(docs, snapshot)
    expected = supply.get("supplier_ids") or []
    individual = defaultdict(dict)
    combined = []
    collected = defaultdict(lambda: defaultdict(list))
    problems = []
    for d in docs:
        if d.get("status") != "confirmed" or d.get("kind") != "supplier":
            continue
        a = d.get("allocation")
        if not a or d.get("source_conflict"):
            continue
        decision = d["decision"]
        ids = a.get("participants", [])
        if (
            a.get("order_hash") != snapshot.get("quote_hash")
            or a.get("line") != snapshot.get("line")
            or (expected and ids != expected)
            or (decision.get("allocation") and decision["allocation"] != a)
            or (not decision.get("allocation") and len(ids) > 1)
        ):
            problems.append(("order", CHANGED))
            continue
        if len(ids) <= 1:
            continue
        if a.get("mode") == "combined":
            combined.append(d["id"])
            continue
        if (
            a.get("mode") != "individual"
            or len(a.get("supplier_ids", [])) != 1
            or not a.get("named")
            or a["supplier_ids"][0] not in expected
        ):
            problems.append(("lot", INCOMPLETE))
            continue
        sid = a["supplier_ids"][0]
        facts = individual[sid]
        for field, slot in decision["facts"].items():
            val = money(slot["amount"]) if FACTS[field].field == "money" else slot["amount"]
            if field in facts and facts[field] != val:
                labels = key_label(field)
                problems.append(
                    (
                        "supplier_" + field,
                        (
                            "Conflicting supplier entries for " + labels[0],
                            "تضارب في بيانات المورد بشأن " + labels[1],
                        ),
                    )
                )
            facts[field] = val
            collected[sid][field].append(
                {
                    "id": d["id"],
                    "page": slot["page"],
                    "line": slot["line"],
                    "hash": d["signature"],
                    "supplier_id": sid,
                }
            )
    if combined and individual:
        problems.append(("supplier_overlap", OVERLAP))
    scope = None
    rolled = {}
    details = []
    if len(expected) > 1:
        missing = []
        for sid in expected:
            facts = individual.get(sid, {})
            if not combined and not {"supplier_aed", "uae_spend_aed"} <= facts.keys():
                missing.append(sid)
            if (
                facts
                and {"supplier_aed", "uae_spend_aed"} <= facts.keys()
                and facts["uae_spend_aed"] > facts["supplier_aed"]
            ):
                problems.append(
                    (
                        "supplier_scope",
                        (
                            "One supplier's UAE spend exceeds its own invoice amount.",
                            "يتجاوز الإنفاق المحلي لأحد المورّدين قيمة فاتورته.",
                        ),
                    )
                )
            if facts:
                details.append(
                    {
                        "supplier_id": sid,
                        "facts": {k: as_number(v) for k, v in facts.items()},
                        "links": dict(collected[sid]),
                    }
                )
        scope = {
            "mode": "combined" if combined else "individual",
            "supplier_ids": expected,
            "missing": missing,
            "combined": combined,
            "observations": details,
            "note": SPLIT if combined else (INCOMPLETE if missing else None),
        }
        if individual and not combined:
            for k, reduce in (
                ("supplier_aed", sum),
                ("uae_spend_aed", sum),
                ("lead_days", max),
                ("documents_complete", all),
            ):
                if all(k in individual.get(sid, {}) for sid in expected):
                    rolled[k] = (
                        reduce(individual[sid][k] for sid in expected),
                        [link for sid in expected for link in collected[sid][k]],
                    )
    return scope, rolled, problems


def records(book):
    # Read older single-supplier ledgers without editing their evidence chain.
    if book.get("supplier_records"):
        return book["supplier_records"]
    return [book["supplier"]] if book.get("supplier") else []


def observations(case, snapshot, book):
    """Create performance records only from directly attributable evidence."""
    if not book["purchase_supported"] or not snapshot.get("quote_hash"):
        return []
    current = supply_lots.allocation(case)
    if not current["allocated"] or snapshot["quote_hash"] != current["quote_hash"]:
        return []
    order = snapshot.get("supply") or current
    if order["supplier_ids"] != current["supplier_ids"] or not order["allocated"]:
        return []
    split = book.get("supplier_scope")
    if split:
        if split["missing"] or split["mode"] != "individual":
            return []
        details = split["observations"]
    else:
        sid = snapshot.get("selection")
        if not sid or order["supplier_ids"] != [sid]:
            return []
        details = [{"supplier_id": sid, "facts": book["metrics"], "links": book["links"]}]
    results = []
    for detail in details:
        m = detail["facts"]
        if any(
            m.get(k) is None for k in ("lead_days", "documents_complete", "supplier_aed", "uae_spend_aed")
        ):
            continue
        sid = detail["supplier_id"]
        offered = next(r for r in order["lots"] if r["supplier_id"] == sid)
        estimate, days = offered["amount_aed"], offered["lead_days"]
        results.append(
            {
                "case_id": case["case_id"],
                "supplier_id": sid,
                "lead_days": m["lead_days"],
                "quoted_days": days,
                "invoiced_aed": m["supplier_aed"],
                "quoted_aed": estimate,
                "documents_complete": m["documents_complete"],
                "late": m["lead_days"] > days if days is not None else None,
                "difference_aed": as_number(money(m["supplier_aed"]) - money(estimate))
                if estimate is not None
                else None,
                "basis": "documented",
                "demo": book["demo"],
                "projection": snapshot["digest"],
                "quote_hash": snapshot["quote_hash"],
                "offer_hash": offered["offer_hash"],
                "evidence": detail["links"]["supplier_aed"],
                "support": {
                    k: detail["links"][k]
                    for k in ("supplier_aed", "lead_days", "documents_complete", "uae_spend_aed")
                },
            }
        )
    return results
