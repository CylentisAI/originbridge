"""Bounded procurement policy. Inputs and trade calculations are independent of chat."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from itertools import combinations
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from cepa.controls import review_documents
from cepa.economics import deal, money
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.negotiation_terms import product_details
from cepa.ops_store import digest
from cepa.schedules import calendar_day
from cepa.suppliers import DIRECTORY_BY_ID, is_sample

TERMINAL = frozenset({"refused", "withdrawn", "unsafe", "identity", "optout", "delivery_failed",
                      "delivery_unknown", "intake_limit"})
WITHHELD_TOTAL = frozenset({"unsafe", "identity", "withdrawn", "refused", "optout", "price",
                            "document_conflict", "pending_evidence", "intake_limit"})


class Mandate(BaseModel):
    """Only exporter-reviewed fields. Fixed prohibitions have no writable field."""
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    approved: list[str] = Field(min_length=1, max_length=6)
    excluded: list[str] = Field(default_factory=list, max_length=32)
    max_extra_aed: float = Field(ge=0, le=10**11)
    min_combined_aed: float = Field(default=0, ge=0, le=10**11)
    min_exporter_delta_aed: float | None = Field(default=None, ge=-10**11, le=10**11)
    deliver_by: str
    expires_on: str
    minimum_slack_days: int = Field(default=0, ge=0, le=179)
    quality: str = Field(min_length=3, max_length=150)
    quantity: int = Field(default=1, ge=1, le=100_000_000)
    unit: Literal["lots", "units", "sets", "kg", "metres", "rolls", "cartons"] = "lots"
    max_moq: int = Field(default=1, ge=1, le=100_000_000)
    allow_partial: bool = False
    allow_split: bool = False
    allow_price: bool = True
    allow_alternatives: bool = False
    allow_consolidation: bool = False
    allow_expedite: bool = False
    max_expedite_aed: float = Field(default=0, ge=0, le=10**11)
    max_tooling_aed: float = Field(default=0, ge=0, le=10**11)
    max_rounds: int = Field(default=4, ge=1, le=8)
    followup_hours: int = Field(default=4, ge=1, le=168)
    max_followups: int = Field(default=1, ge=0, le=3)
    channel: Literal["local", "draft", "paired"] = "draft"
    objective: Literal["preference", "investigation"] = "preference"
    evidence: Literal["signed_declaration", "document_required"] = "signed_declaration"
    payment: Literal["no_advance", "review_changes"] = "no_advance"
    approval: Literal["exporter_only"] = "exporter_only"
    strategy: Literal["balanced", "lowest_cost", "fastest"] = "balanced"

    @model_validator(mode="after")
    def validate_limits(self):
        for name, value in self.model_dump().items():
            if name.endswith("_aed") and value is not None and money(value) != value:
                raise ValueError("Use amounts to the nearest AED 0.01.")
        if set(self.approved) & set(self.excluded) or len(set(self.approved)) != len(self.approved):
            raise ValueError("Check approved suppliers and exclusions.")
        if self.allow_split and (not self.allow_partial or self.quantity < 2):
            raise ValueError("Split sourcing requires permission for partial lots and at least two units.")
        if self.max_moq > self.quantity or self.max_followups >= self.max_rounds:
            raise ValueError("MOQ cannot exceed quantity. Follow-ups must fit within the total rounds.")
        if self.max_expedite_aed and not self.allow_expedite:
            raise ValueError("Authorise expedited delivery before entering a fee limit.")
        if not re.fullmatch(r"[\w /.,()'’\-×+]{3,150}", self.quality, re.UNICODE) or re.search(
                r"\b(?:aed|usd|dhs|درهم|price|budget|limit|cost|pay|contact|email|phone|approve|order|"
                r"سعر|تكلفة|ميزانية|حد|ادفع|اعتمد|شراء|هاتف)\b|https?|www\.|\d{7,}", self.quality, re.I):
            raise ValueError("Use only a short, shareable product specification without business or contact details.")
        if calendar_day(self.expires_on) > calendar_day(self.deliver_by):
            raise ValueError("Mandate expiry cannot be later than the required delivery date.")
        return self


def candidates(c):
    """Only real catalogue matches or explicitly fictional exercise counterparts."""
    plans = c.get("initial_verdict", {}).get("swap_plans", [])
    if not plans or len(plans[0]["swaps"]) != 1:
        return {}
    swap = plans[0]["swaps"][0]
    if swap["target_origin"] != "AE" or c.get("target_line_id") not in (None, swap["line_id"]):
        return {}
    exercise = c["original_shipment"].get("sourcing_mode") == "exercise"
    return {
        s["supplier_id"]: s for s in swap["recommended_suppliers"]
        if s["country"] == "AE" and (is_sample(s["supplier_id"]) if exercise else s["supplier_id"] in DIRECTORY_BY_ID)
    }


def component(c):
    plans = c["initial_verdict"]["swap_plans"]
    if not plans or len(plans[0]["swaps"]) != 1:
        raise ValueError("A single identified sourcing change is required.")
    line_id = plans[0]["swaps"][0]["line_id"]
    return next(row for row in c["original_shipment"]["bom_lines"] if row["line_id"] == line_id)


def public_line(c):
    """Never send private SKU text or arbitrary invoice content as a line reference."""
    code = component(c)["line_id"]
    return code if re.fullmatch(r"(?:BOM[-_]?|LINE[-_]?)?\d{1,5}", code, re.I) else ""


def target_day(m):
    return calendar_day(m["deliver_by"]) - timedelta(days=m["minimum_slack_days"])


def defaults(c, *, day, local, paired=()):
    sellers = candidates(c)
    if not sellers:
        return {}
    item = component(c)
    approved = {name for supplier in DIRECTORY_BY_ID.values() for name in supplier.categories}
    category = item["category"].replace("_", " ") if item["category"] in approved else "Component"
    hs = re.sub(r"[^0-9]", "", item["hs_code"])[:6]
    spec = f"{category} HS {hs} {product_details(item['description'])}".strip()
    declined = sorted(set(sellers) & set(c.get("excluded_suppliers", [])))
    selected = [k for k in sellers if k not in declined]
    mode = "draft"
    if local and all(is_sample(sid) for sid in sellers):
        mode = "local"
    elif set(selected) & set(paired):
        selected = [sid for sid in selected if sid in paired]
        mode = "paired"
    expiry = min(calendar_day(c["deliver_by"]), day + timedelta(days=2))
    constraints = Mandate.model_construct(approved=selected, excluded=declined, max_extra_aed=c.get("max_extra_aed"),
                                         deliver_by=c["deliver_by"], expires_on=expiry.isoformat(),
                                         quality=spec, channel=mode)
    return constraints.model_dump()


def ready(c, mandate, *, day, local, paired):
    """Validate actual case facts at preview, activation and each dispatch."""
    m = Mandate.model_validate(mandate)
    sellers = candidates(c)
    if c.get("has_pack") or c.get("seal_hash") or c.get("correction") or not c["doc_audit"]["planning_allowed"]:
        raise ValueError("Resolve document holds and existing reviews first.")
    if (not sellers or not set(m.approved + m.excluded) <= set(sellers)
            or set(m.approved) & set(c.get("excluded_suppliers", []))):
        raise ValueError("Choose eligible matches and respect all prior exclusions.")
    if m.channel == "local" and (not local or not all(is_sample(s) for s in m.approved)):
        raise PermissionError("Local supplier handsets require an isolated exercise and fictional parties.")
    if m.channel == "paired" and (local or not set(m.approved) <= set(paired)):
        raise PermissionError("Each recipient needs a current, approved route and opt-in.")
    if m.channel == "draft" and local and not all(is_sample(s) for s in m.approved):
        raise PermissionError("Use fictional suppliers for this demonstration.")
    if c.get("max_extra_aed") is not None and m.max_extra_aed > c["max_extra_aed"]:
        raise ValueError("This mandate exceeds the existing case cost limit.")
    if calendar_day(m.deliver_by) > calendar_day(c["deliver_by"]):
        raise ValueError("Respect the earlier shipment, production and credit constraints.")
    if (calendar_day(m.deliver_by) - day).days <= m.minimum_slack_days or calendar_day(m.expires_on) < day:
        raise ValueError("No time remains for this mandate.")
    if m.objective == "preference" and (not c["initial_verdict"]["economics"]["available"]
                                        or c["initial_verdict"]["status"] != "DOES_NOT_QUALIFY"):
        raise ValueError("No supported preference comparison is available for this case.")
    return m.model_dump()


def baseline(c):
    """Authority binds to the original order and to the outside limits."""
    return digest([c["case_id"], c["version"], c["original_shipment"], c["ship_by"], c["deliver_by"],
                   c["initial_verdict"]["rulebook_sha256"], c["initial_verdict"].get("psr_rule_code"),
                   c.get("max_extra_aed"), c.get("excluded_suppliers", [])])


def days_left(c, m, day):
    return (min(calendar_day(m["deliver_by"]), calendar_day(c["deliver_by"])) - day).days


def elapsed(c, m, day):
    return calendar_day(m["expires_on"]) < day or days_left(c, m, day) <= m["minimum_slack_days"]


def delivery_confirmed(peer, index=-1):
    """An API acknowledgement alone cannot establish delivery."""
    rounds = peer.get("rounds") or []
    return bool(rounds and rounds[index]["status"] in {"local", "delivered", "read"})


def sourcing_line(shipment, item, *, label, cost, expiry, reference):
    """One homogeneous, fully supplied component. Split lots share the same HS and AE test."""
    from cepa.models import BomLine
    changed = BomLine.model_validate({
        **item.model_dump(), "currency": "AED", "cost_foreign": None, "cost_aed": cost,
        "sub_bom": [], "origin_country": "AE", "origin_verified": True, "supplier_name": label,
        "declaration_expiry_date": expiry, "source_reference": reference,
    })
    return shipment.model_copy(update={
        "bom_lines": [changed if row.line_id == item.line_id else row for row in shipment.bom_lines],
        "scenario_kind": "what_if",
    })


def _sum(rows, key):
    return money(sum((Decimal(str(row.get(key, 0))) for row in rows), Decimal(0)))


def _offer(c, m, day, offer, risk):
    q = offer
    blocks = list(q["issues"])
    qty = q["quantity"]
    expected = m["quantity"]
    if qty is None:
        if expected == 1 and m["unit"] == "lots" and "partial_unknown" not in blocks:
            qty = 1  # One whole lot is the explicit RFQ basis. Human fit check still required.
        else:
            blocks.append("quantity")
    if qty and (qty > expected or qty < expected and not m["allow_partial"]):
        blocks.append("quantity")
    if q["moq"] is not None and (q["moq"] > m["max_moq"] or qty and q["moq"] > qty):
        blocks.append("moq")
    if q["moq"] is None and m["max_moq"] < expected:
        blocks.append("moq_unknown")
    if not q["total_aed"]:
        blocks.append("price")
    left = days_left(c, m, day)
    days = q["days"]
    if q.get("delivery_on"):
        try:
            days = (calendar_day(q["delivery_on"]) - day).days
        except ValueError:
            days = -1
    if days is None:
        blocks.append("timing")
    elif not 1 <= days <= left - m["minimum_slack_days"]:
        blocks.append("late")
    if q["quote_until"] and calendar_day(q["quote_until"]) < day:
        blocks.append("quote_expired")
    if q["denied"] or not q["declared"] or not q["signed_claim"] or not q["declaration_until"]:
        blocks.append("declaration")
    if q["declaration_until"] and calendar_day(q["declaration_until"]) < max(day, calendar_day(c["ship_by"])):
        blocks.append("expired")
    if not q["uae_claim"]:
        blocks.append("uae")
    # An attached PDF is visible even if the declaration is absent or disputed.
    document = q["source"] == "pdf" or bool(q.get("pdf_link") and q.get("links"))
    declaration_document = document and bool(q.get("declaration_pdf"))
    if m["evidence"] == "document_required" and not declaration_document:
        blocks.append("document")
    if q["charges"].get("expedite", 0) > (m["max_expedite_aed"] if m["allow_expedite"] else 0):
        blocks.append("expedite")
    if q["charges"].get("tooling", 0) > m["max_tooling_aed"]:
        blocks.append("tooling")
    if elapsed(c, m, day):
        blocks.append("expired_mandate")
    if q["supplier_id"] not in m["approved"] or q["supplier_id"] in c.get("excluded_suppliers", []):
        blocks.append("excluded")
    return {
        "supplier_id": q["supplier_id"], "quantity": qty, "unit": m["unit"],
        "delivered_total_aed": q["total_aed"], "lead_time_days": days, "delivery_on": q.get("delivery_on"),
        "declaration_until": q["declaration_until"], "quote_until": q["quote_until"], "moq": q["moq"],
        "source": q["source"], "ocr": bool(q.get("ocr")), "sha256": q["sha256"], "cover_sha256": q.get("cover_sha256"),
        "links": q.get("links", []), "document": document, "declaration_document": declaration_document,
        "received_on": q["received_on"], "charges": q["charges"],
        "one_off_aed": q["charges"].get("tooling", 0), "expedite_aed": q["charges"].get("expedite", 0),
        "blocks": list(dict.fromkeys(blocks)), "history": risk,
    }


def _scenario(c, spec, lines, day, saved):
    """Recalculate each possible combination with the same origin and evidence engines.

    Origin is explicitly hypothetical throughout. No case BOM changes here.
    """
    m = spec["terms"]
    available = days_left(c, m, day)
    sellers = candidates(c)
    names = [sellers[row["supplier_id"]]["name"] for row in lines]
    qty = sum(row["quantity"] or 0 for row in lines)
    complete = all(row["quantity"] for row in lines) and qty == m["quantity"]
    blocks = list(dict.fromkeys(flag for row in lines for flag in row["blocks"]))
    if not complete:
        blocks.append("shortfall" if qty < m["quantity"] else "quantity")
    if not m["allow_split"] and len(lines) > 1:
        blocks.append("split")
    if m["objective"] != "preference":
        blocks.append("investigation")
    total = _sum(lines, "delivered_total_aed") if all(lot["delivered_total_aed"] for lot in lines) else None
    expedite = _sum(lines, "expedite_aed")
    tooling = _sum(lines, "one_off_aed")
    if expedite > m["max_expedite_aed"]:
        blocks.append("expedite")
    if tooling > m["max_tooling_aed"]:
        blocks.append("tooling")
    lead = max((lot["lead_time_days"] or 0) for lot in lines) if all(lot["lead_time_days"] for lot in lines) else None
    slack = available - lead if lead is not None else None
    joint = margin = extra = test = None
    if (complete and total is not None and "origin_conflict" not in blocks
            and not WITHHELD_TOTAL.intersection(blocks)):
        order = ShipmentInput.model_validate(c["original_shipment"]).model_copy(update={"assessment_date": day.isoformat()})
        item = next(b for b in order.bom_lines if b.line_id == component(c)["line_id"])
        extra = money(Decimal(str(total)) - Decimal(str(item.cost_aed)))
        if extra > m["max_extra_aed"] or c.get("max_extra_aed") is not None and extra > c["max_extra_aed"]:
            blocks.append("budget")
        expires = [row["declaration_until"] for row in lines if row["declaration_until"]]
        revised = sourcing_line(order, item, label=" + ".join(names), cost=total,
                                expiry=min(expires) if len(expires) == len(lines) else None,
                                reference="Conditional assessment only. Inspect each declaration.")
        verdict = evaluate_shipment(revised)
        audit = review_documents(revised, verdict.contradictions)
        shift = getattr(verdict, "effective_ctc_passed", None)
        test = {
            "status": verdict.status, "rule": verdict.psr_rule_code,
            "comparison_basis": verdict.economics.get("comparison_basis") or "review",
            "rvc_before": c["initial_verdict"]["best_rvc_pct"], "rvc_after": verdict.best_rvc_pct,
            "rvc_required": verdict.best_rvc_required_pct, "ctc": verdict.ctc_passed if shift is None else shift,
            "rulebook_sha256": verdict.rulebook_sha256, "bom_sha256": verdict.bom_sha256,
            "documents_ready": audit["release_ready"], "planning_allowed": audit["planning_allowed"],
            "missing_documents": audit["absent_documents"], "conditional": True,
            "exact_tariff_line": verdict.evidence.get("exact_tariff_line"), "psr_supported": verdict.evidence.get("psr_supported"),
        }
        if (verdict.status != "QUALIFIES" or not audit["planning_allowed"]
                or verdict.rulebook_sha256 != c["initial_verdict"]["rulebook_sha256"]):
            blocks.append("screen")
        if not verdict.economics["available"] or not test["exact_tariff_line"] or not test["psr_supported"]:
            blocks.append("tariff")
        else:
            joint = deal(order, verdict.duty_at_stake_per_shipment_aed, extra)
            # The baseline sensitivity is always visible. Saved transaction
            # terms, when supplied, must independently pass their own checks.
            if saved:
                from cepa.commerce import negotiation_margin
                try:
                    margin = negotiation_margin(case=c, saved=saved, switch_cost_aed=extra,
                                                offer_aed=total, day=day, one_off_aed=tooling)
                except (ValueError, ArithmeticError, KeyError):
                    margin = None
                if not margin or not margin.get("eligible") or not margin.get("buyer_floor_met"):
                    blocks.append("terms")
            combined = margin.get("combined_delta_aed") if margin else joint["combined_net_aed"]
            exporter = margin.get("exporter_delta_aed") if margin else joint["exporter_increment_aed"]
            if (joint["combined_net_aed"] <= 0 or combined is None or combined <= 0
                    or combined < m["min_combined_aed"]):
                blocks.append("benefit")
            if m["min_exporter_delta_aed"] is not None and (exporter is None or exporter < m["min_exporter_delta_aed"]):
                blocks.append("exporter_floor")
    if not test and complete and not blocks:
        blocks.append("screen")
    # Distinguish a claimed attachment from inspectable source bytes, and
    # documented reliability from an unobserved supplier. No invented odds.
    warnings = []
    if any(not row["declaration_document"] for row in lines):
        warnings.append("claim_only")
    if any(row["ocr"] for row in lines):
        warnings.append("ocr")
    if slack is not None and slack <= 1:
        warnings.append("thin_window")
    if len(lines) > 1:
        warnings.append("coordination")
    if any(row["history"].get("late") for row in lines):
        warnings.append("past_delay")
    if any(row["history"].get("document_gaps") for row in lines):
        warnings.append("past_gap")
    if any(not row["quote_until"] for row in lines):
        warnings.append("no_validity")
    if any(row["moq"] is None for row in lines):
        warnings.append("check_moq")
    if test and not test["documents_ready"]:
        warnings.append("shipping_docs")
    key = digest([spec["id"], [row["sha256"] for row in lines], [row["supplier_id"] for row in lines],
                  [row["cover_sha256"] for row in lines], [row["links"] for row in lines]])[:18].upper()
    return {
        "option_id": key, "names": names, "quantity": qty, "unit": m["unit"], "lines": lines,
        "total_aed": total, "extra_aed": extra, "one_off_aed": tooling, "expedite_aed": expedite,
        "lead_time_days": lead, "slack_days": slack, "available_days": available, "origin": test,
        "deal": joint, "margin": margin, "risks": warnings, "blocks": list(dict.fromkeys(blocks)),
        "eligible": not blocks, "conditional": True,
    }


def _rank(option, strategy):
    if not option["eligible"]:
        return (1, len(option["blocks"]), option["option_id"])
    cost = option["total_aed"]
    delivery = option["lead_time_days"]
    risks = option["risks"]
    continuity = sum(x in risks for x in ("past_delay", "past_gap", "thin_window", "coordination"))
    source = int("claim_only" in risks)
    # Explicit lexicographic order. No opaque score or invented value of time.
    order = {
        "balanced": (source, continuity, cost, delivery),
        "lowest_cost": (cost, source, continuity, delivery),
        "fastest": (delivery, source, continuity, cost),
    }[strategy]
    return 0, *order, option["option_id"]


def assess(c, spec, *, day, saved=None, records=None):
    """Enumerate all exact-lot subsets. Never pro-rate a quoted price or invent the missing supply."""
    m = spec["terms"]
    lines = []
    for sid, peer in spec["peers"].items():
        if not peer.get("latest"):
            continue
        lot = _offer(c, m, day, peer["latest"], (records or {}).get(sid, {}))
        if peer.get("intake_hold"):
            lot["blocks"].insert(0, "intake_limit")
        if peer.get("stopped"):
            lot["blocks"].insert(0, "optout")
        lines.append(lot)
    options = [_scenario(c, spec, [lot], day, saved) for lot in lines]
    if m["allow_split"] and m["allow_partial"]:
        partial = [lot for lot in lines if lot["quantity"] and 0 < lot["quantity"] < m["quantity"]]
        for n in range(2, len(partial)+1):
            for rows in combinations(partial, n):
                if sum(r["quantity"] for r in rows) == m["quantity"]:
                    options.append(_scenario(c, spec, list(rows), day, saved))
    return sorted(options, key=lambda o: _rank(o, m["strategy"]))
