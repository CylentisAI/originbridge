"""Join unchanged case evidence to proposed terms without amending the case."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from cepa import india_levy
from cepa.commerce_ledger import (CENT, D, HUNDRED, LIMIT, LOCAL_RULES, ZERO, Costs, Ledger, Rates, Terms,
                                  cash, decimal, digest, public, responsibility)
from cepa.engine import evaluate_shipment
from cepa.import_duty import basis as duty_basis
from cepa.models import BomLine, OriginVerdict, ShipmentInput
from cepa.schedules import calendar_day, hs_digits

ACTIVE = {"QUALIFIES", "DOES_NOT_QUALIFY"}
PRICES = ("hold", "recover", "share", "protect", "volume", "negotiated")
SOURCES = {
    "icc": "https://iccwbo.org/wp-content/uploads/sites/3/2025/04/2025.04_Using_Incoterms_to-Manage_Tariff_Risks.pdf#page=2",
    "icc_delivery": "https://academy.iccwbo.org/incoterms/article/place-of-delivery-risk-transfer-global-trade-contracts/",
    "valuation": "https://www.wto.org/english/docs_e/legal_e/20-val_02_e.htm",
    "transaction": "https://www.wto.org/english/docs_e/legal_e/20-val_01_e.htm#article8",
    "currencies": "https://sdk.myinvois.hasil.gov.my/codes/currencies/",
    "india": "https://upload.indiacode.nic.in/showfile?actid=AC_CEN_2_2_00042_196252_1534829466423&filename=a1962-52.pdf&type=actfile#page=25",
    "india_tax": "https://cbic-gst.gov.in/hindi/pdf/e-version-gst-fliers/imports-of-GST-onlineversion-07june2017.pdf#page=2",
    "australia": "https://www.abf.gov.au/importing-exporting-and-manufacturing/trade-and-goods-compliance/valuation-of-imported-goods",
    "australia_tax": "https://www.abf.gov.au/importing-exporting-and-manufacturing/importing/cost-of-importing-goods/gst-and-other-taxes",
}


def effective_shift(verdict: OriginVerdict) -> bool:
    """Older receipts predate the separate material-weight reconciliation."""
    checked = getattr(verdict, "effective_ctc_passed", None)
    return verdict.ctc_passed if checked is None else checked


def assessment(verdict: OriginVerdict) -> dict:
    return {
        "status": verdict.status, "headline": verdict.headline, "issues": verdict.unresolved[:8],
        "rule": verdict.psr_rule_code, "method": verdict.best_rvc_method,
        "rvc_pct": verdict.best_rvc_pct if verdict.rvc_checks else None,
        "required_pct": verdict.best_rvc_required_pct if verdict.rvc_checks else None,
        "shortfall_aed": verdict.rvc_shortfall_aed if verdict.rvc_checks else None,
        "ctc_passed": effective_shift(verdict), "ctc_failed_lines": verdict.ctc_failed_lines,
        "cited": verdict.treaty_citation, "date": verdict.screening_date,
        "rulebook": verdict.rulebook_sha256, "bom": verdict.bom_sha256,
    }


def duty_context(country, note, supported, assumed_surcharge_pct=None):
    """Compact source flags shared by the current comparison and future periods."""
    note = note or {}
    fields = ("forecast", "through", "version", "pack_sha256", "general_verified",
              "preference_checked", "comparison_label", "category", "issue", "alternative_pct", "sws_exempt_from")
    compact = {k: note[k] for k in fields if k in note}
    if note.get("category") == "partner":
        compact.update({k: note[k] for k in ("code", "ordinary_lower", "sources") if k in note})
    sws = note.get("sws")
    if sws:
        # No exemption list establishes the aggregate or a case rate. Keep the
        # last known class distinct from the status on the planned entry date.
        compact["sws"] = {k: sws[k] for k in (
            "state", "prefix", "reviewed_from", "reviewed_through", "edition_sha256"
        ) if k in sws}
        compact["sws"]["effective_pct_for_case"] = None
        if latest := sws.get("last_observation"):
            compact["sws"]["last_observation"] = {
                k: latest[k] for k in ("state", "prefix", "as_of") if k in latest
            }
    return {
        "country": country, "comparison_supported": bool(supported),
        "comparison_basis": duty_basis(note) if supported else "review",
        "import_duty": compact,
        "assumed_surcharge_pct": assumed_surcharge_pct if country == "IN" else None,
        "surcharge_hold": bool(country == "IN" and india_levy.issue(note, assumed_surcharge_pct)),
    }


def duty_condition(*contexts):
    """State the material limits of the rates without exposing private evidence."""
    if any(q.get("surcharge_hold") for q in contexts):
        return ("Check the Indian surcharge exemption. Set the surcharge to zero to compare basic duty alone.",
                "تحقّق من الإعفاء من رسم الرعاية الاجتماعية في الهند. أدخل صفراً للرسم الإضافي لمقارنة الرسم الأساسي وحده.")
    if not contexts or any(not q.get("comparison_supported") for q in contexts):
        return ("Review the ordinary and preferential duty rates before relying on any saving.",
                "راجع الرسم العادي والتفضيلي قبل الاعتماد على أي وفر.")
    notes = [q["import_duty"] for q in contexts]
    en, ar = [], []
    forecast = any(q.get("forecast") for q in notes)
    historical = any(
        q.get("comparison_label") in {"Historical effective rate in Annex 2A", "Historical treaty base"}
        or not (q.get("forecast") or q.get("general_verified") and q.get("preference_checked"))
        for q in notes
    )
    if forecast and historical:
        if all(q.get("forecast") for q in notes):
            en.append("Forecast using a historical duty rate. Verify rates and exemptions at entry.")
            ar.append("توقع يستند إلى رسم تاريخي. تحقّق من الرسوم والإعفاءات عند الاستيراد.")
        else:
            en.append("Historical comparison with later periods shown as forecasts. Recheck at entry.")
            ar.append("مقارنة تاريخية مع توقعات للفترات اللاحقة. أعد التحقق عند الاستيراد.")
    elif forecast:
        en.append("Future rates are forecasts based on the last evidence.")
        ar.append("الرسوم المستقبلية توقعات تستند إلى آخر الأدلة.")
    elif historical:
        en.append("Historical comparison. Verify current duty and exemptions.")
        ar.append("مقارنة تاريخية. تحقق من الرسم الحالي والإعفاءات.")
    else:
        en.append("Dated duty comparison. Recheck rates and exemptions at entry.")
        ar.append("مقارنة رسوم مؤرخة. أعد التحقق من الرسوم والإعفاءات عند الاستيراد.")
    if any(q.get("alternative_pct") is not None for q in notes):
        en.append("Check eligibility for separate Australian DCS treatment.")
        ar.append("تحقق من أهلية المعاملة الأسترالية المنفصلة ضمن نظام DCS.")
    rates = {decimal(q["assumed_surcharge_pct"]) for q in contexts if q.get("assumed_surcharge_pct")}
    if rates:
        if len(rates) == 1:
            rate = format(next(iter(rates)).normalize(), "f")
            en.append(f"Assumed surcharge of {rate}% on basic duty only.")
            ar.append(f"رسم إضافي مفترض بنسبة {rate}٪ على الرسم الأساسي فقط.")
        else:
            en.append("Surcharges are assumptions on basic duty only.")
            ar.append("الرسوم الإضافية مفترضة على الرسم الأساسي فقط.")
    return " ".join(en), " ".join(ar)


def evidence(verdict: OriginVerdict) -> dict:
    engine = verdict.evidence
    national = engine.get("national") or {}
    return {
        "as_of": engine.get("as_of"), "version": engine.get("version"),
        "national": {
            **duty_context(national.get("country"), national.get("import_duty"),
                           (national.get("comparison_supported") if verdict.corridor in LOCAL_RULES else
                            national.get("calculation_supported")), verdict.economics.get("assumed_surcharge_pct")),
            **{key: national[key] for key in (
                "source_url", "version", "indexed", "exact", "line_verified", "guidance", "comparison_basis",
                "staging_verified", "rule_verified", "calculation_supported") if key in national},
            **({key: national[key] for key in ("shipment_scope", "shipment_reason", "display_code")
                if key in national} if verdict.corridor not in LOCAL_RULES else {}),
        },
        "source": verdict.tariff_source_note, "sources": engine.get("sources", []),
        "schedule": engine.get("schedule"), "notification": engine.get("notification"),
        "import_screen": engine.get("import_screen"), "import_duty": national.get("import_duty"),
        "comparison_basis": verdict.economics.get("comparison_basis", "review"),
        "comparison_label": verdict.economics.get("comparison_label"),
        "scope": verdict.coverage_tier, "pricing_issue": verdict.economics.get("reason"),
    }


def as_shipment(case) -> ShipmentInput:
    return ShipmentInput.model_validate(case.get("original_shipment") or case.get("shipment"))


def defaults(case, day: date) -> Terms:
    shipment = as_shipment(case)
    term = shipment.incoterm.upper().strip()
    from cepa.commerce_ledger import TERMS
    price = price_anchor(shipment, term)
    submitted = shipment.customs_value_aed
    return Terms(incoterm=term if term in TERMS else None,
                 price_aed=price, customs_aed=cash(submitted) if submitted else None,
                 surcharge_pct=decimal(shipment.assumed_surcharge_pct).quantize(D("0.0001")),
                 shipments=shipment.annual_shipments,
                 valid_until=(day + timedelta(days=7)).isoformat())


def _basis(shipment: ShipmentInput, day: date, terms: Terms):
    return shipment.model_copy(update={
        "assessment_date": day.isoformat(),
        "customs_value_aed": float(terms.customs_aed) if terms.customs_aed else None,
        "assumed_surcharge_pct": float(terms.surcharge_pct),
        "annual_shipments": terms.shipments,
    })


def _swap(line: BomLine, country: str, price: D, label: str) -> BomLine:
    return line.model_copy(update={
        "cost_aed": float(price), "currency": "AED", "cost_foreign": None, "origin_country": country,
        "origin_verified": True, "declaration_expiry_date": None, "sub_bom": [], "supplier_name": label,
        "source_reference": "Proposed substitution. Still needs a current declaration and specification check.",
    })


@dataclass
class Proposal:
    key: str
    lines: dict[str, BomLine]
    old: D
    amount: D
    once: D
    basis: str

    def summary(self):
        return {"key": self.key, "line_ids": list(self.lines), "old_aed": self.old,
                "delivered_aed": self.amount, "one_off_aed": self.once,
                "extra_aed": self.amount - self.old, "basis": self.basis,
                "descriptions": [line.description[:160] for line in self.lines.values()],
                "countries": [line.origin_country for line in self.lines.values()]}

    def priced(self, amount: D, once: D, basis: str):
        if not self.lines:
            raise ValueError("Choose a specific replacement before entering a supplier amount.")
        if not (0 <= once < amount <= LIMIT):
            raise ValueError("Enter one complete delivered total with positive recurring cost.")
        # Multiple lines retain the quote's proportions. No currency conversion
        # is applied again to a delivered amount already translated to AED.
        lines = {}
        remaining = amount - once
        for i, (key, line) in enumerate(self.lines.items()):
            value = (remaining if i == len(self.lines) - 1 else
                     cash((amount - once) * cash(line.cost_aed) / (self.amount - self.once)))
            if value < CENT:
                raise ValueError("The replacement must cover a positive amount on every affected line.")
            lines[key] = line.model_copy(update={"cost_aed": float(value), "currency": "AED", "cost_foreign": None})
            remaining -= value
        return Proposal(self.key, lines, self.old, amount, once, basis)


def _sources(case, shipment: ShipmentInput, verdict: OriginVerdict):
    # The exporter confirmed a particular bill. If its validity changes,
    # require another assessment. It is never permission to model a swap.
    if case.get("review_basis") == "current_materials":
        return {"current": Proposal("current", {}, ZERO, ZERO, ZERO, "current")} if (
            verdict.status == "QUALIFIES" and case.get("original_shipment") == case.get("shipment")
            and not any(case.get(key) for key in ("target_line_id", "latest_quote", "quotes", "negotiation"))
        ) else {}
    old = {line.line_id: line for line in shipment.bom_lines}
    sources = {}
    quote = case.get("latest_quote") or {}
    if case.get("deal") and case.get("shipment"):
        actual = ShipmentInput.model_validate(case["shipment"])
        revised = {line.line_id: line for line in actual.bom_lines
                   if line.line_id in old and line != old[line.line_id]}
        if revised and all(old[k].swappable for k in revised):
            before = sum(cash(old[k].cost_aed) for k in revised)
            amount = sum(cash(line.cost_aed) for line in revised.values())
            once = cash((quote.get("negotiated") or {}).get("one_off_aed", ZERO))
            if 0 <= once < amount:
                source = Proposal("quote", revised, before, amount, ZERO, "quote")
                sources[source.key] = source.priced(amount, once, "quote") if once else source
    for plan in verdict.swap_plans:
        changes = {}
        for swap in plan.swaps:
            item = old.get(swap.line_id)
            if item is None or not item.swappable:
                changes = {}
                break
            delivered = cash(item.cost_aed) + cash(swap.estimated_switch_cost_aed)
            changes[item.line_id] = _swap(item, swap.target_origin, delivered, "Indicative source")
        if changes:
            sources[plan.plan_id] = Proposal(plan.plan_id, changes,
                sum(cash(old[k].cost_aed) for k in changes),
                sum(cash(line.cost_aed) for line in changes.values()), ZERO, "indicative")
    if verdict.status == "QUALIFIES":
        sources["current"] = Proposal("current", {}, ZERO, ZERO, ZERO, "current")
    return sources


def _lc(shipment):
    values = [cash(doc.doc_value_aed) for doc in shipment.supporting_docs
              if doc.doc_type == "letter_of_credit" and doc.doc_value_aed is not None]
    return min(values, default=None)


def hypothetical(shipment: ShipmentInput, changed: dict[str, BomLine], *,
                 fob_change: Decimal, customs: Decimal, reprice: bool, new_term: str | None = None,
                 operation: str | None = None, corridor: str | None = None, hs: str | None = None,
                 import_country: str | None = None, parts_heading: str | None = None):
    """Re-evaluate a proposed production run. Never amend the lodged evidence.

    Actual documents are checked on the unchanged shipment before entry. Only
    the price/term fields being replaced in this sensitivity are removed from
    a private copy of the comparison. The UI separately enforces the real LC.
    """
    fob = cash(shipment.fob_value_aed) + fob_change
    exw = cash(shipment.ex_works_value_aed) + fob_change if shipment.ex_works_value_aed is not None else None
    if not (0 < fob <= LIMIT and (exw is None or 0 < exw <= fob)):
        raise ValueError("Reconcile the repriced FOB and ex-works bases.")
    term_change = bool(new_term and new_term != shipment.incoterm)
    market_change = bool((corridor and corridor != shipment.destination_corridor)
                         or (hs and hs != shipment.product_hs_code))
    process_change = bool(operation and operation != shipment.manufacturing_operation)
    docs = []
    for doc in shipment.supporting_docs:
        ignore = {}
        if (reprice or fob_change or market_change) and doc.doc_type in ("commercial_invoice", "letter_of_credit"):
            ignore["doc_value_aed"] = None
        if term_change or market_change:
            ignore["doc_incoterm"] = None
        if market_change:
            ignore["doc_hs_code"] = None
        if ignore:
            # A page number for a removed source field cannot be retained as
            # authority for a hypothetical price, delivery term or HS code.
            pages = {field: page for field, page in doc.field_pages.items() if field not in ignore}
            docs.append(doc.model_copy(update={**ignore, "field_pages": pages, "evidence_status": "draft"}))
        else:
            docs.append(doc)
    lines = [changed.get(b.line_id, b).model_copy(update={"swappable": False}) for b in shipment.bom_lines]
    # A prior Australian profit amount cannot be carried through new terms.
    revised = shipment.model_copy(update={
        "scenario_kind": "what_if", "bom_lines": lines, "supporting_docs": docs,
        "customs_value_aed": float(customs) if customs is not None else None, "fob_value_aed": float(fob),
        "ex_works_value_aed": float(exw) if exw is not None else None,
        "au_profit_aed": None if changed or reprice or fob_change or market_change else shipment.au_profit_aed,
        "au_other_export_costs_aed": None if market_change else shipment.au_other_export_costs_aed,
        "import_country": import_country if market_change else shipment.import_country,
        "parts_heading": parts_heading if market_change else shipment.parts_heading,
        "process_record": None if market_change or process_change else shipment.process_record,
        "incoterm": new_term or shipment.incoterm,
        "manufacturing_operation": operation or shipment.manufacturing_operation,
        "destination_corridor": corridor or shipment.destination_corridor,
        "product_hs_code": hs or shipment.product_hs_code,
    })
    return revised, evaluate_shipment(revised)


def price_anchor(shipment, term):
    """An edited comparison cannot replace the declared price for that origin basis."""
    amount = (shipment.fob_value_aed if term == "FOB" else
              shipment.ex_works_value_aed if term == "EXW" else None)
    return cash(amount) if amount is not None else None


def _issues(terms: Terms, day: date, case, shipment, verdict, proposal):
    issues = []
    if not terms.incoterm:
        issues.append("term")
    if not terms.price_aed:
        issues.append("price")
    elif price_anchor(shipment, terms.incoterm) not in (None, terms.price_aed):
        issues.append("price_anchor")
    if not terms.customs_aed:
        issues.append("customs")
    if terms.basis == "unsupported":
        issues.append("valuation")
    if issue := terms.valuation_issue(shipment.destination_corridor):
        issues.append(issue)
    if terms.import_tax_pct and terms.recoverable_pct is None:
        issues.append("recovery")
    if shipment.destination_corridor != "UAE-IN" and terms.surcharge_pct:
        issues.append("surcharge")
    elif india_levy.issue((verdict.evidence.get("national") or {}).get("import_duty") or {}, terms.surcharge_pct):
        issues.append("surcharge_hold")
    if verdict.status not in ACTIVE or not verdict.economics.get("available"):
        issues.append("assessment")
    if shipment.destination_corridor not in LOCAL_RULES:
        national = verdict.evidence.get("national") or {}
        if not (national.get("calculation_supported") and verdict.evidence.get("exact_tariff_line")):
            issues.append("assessment")
        if ((national.get("import_duty") or {}).get("ordinary_lower") or
                verdict.economics.get("available") and
                verdict.economics["comparison_pct"] < verdict.economics["preference_pct"]):
            issues.append("lower_ordinary")
    if proposal is None:
        issues.append("no_source")
    if proposal and proposal.key == "quote":
        quote = case.get("latest_quote") or {}
        if (quote.get("issues") or quote.get("hold_reasons") or quote.get("origin_denied")
                or quote.get("withdrawn") or quote.get("rejected")):
            issues.append("quote_invalid")
        for name in ("quote_valid_until", "origin_declaration_valid_until"):
            through = day if name == "quote_valid_until" else max(day, calendar_day(shipment.expected_shipment_date or day.isoformat()))
            if quote.get(name) and calendar_day(quote[name]) < through:
                issues.append("quote_expired")
    return list(dict.fromkeys(issues))


def _safe_case_price(case, shipment, mandate=None):
    constraints = mandate or {}
    extra = (case.get("max_extra_aed"), constraints.get("max_extra_aed"))
    result = {"credit_ceiling_aed": _lc(shipment),
              "max_extra_aed": min((cash(a) for a in extra if a is not None), default=None)}
    for key in ("min_combined_aed", "min_exporter_delta_aed"):
        if constraints.get(key) is not None:
            result[key] = cash(constraints[key])
    return result


def benchmark_only(corridor, evidence, economics):
    """Historical partner rates can explain a schedule, never price an offer."""
    national = evidence.get("national") or {}
    return bool(corridor not in LOCAL_RULES and (
        national.get("shipment_scope") == "benchmark"
        or national.get("comparison_basis") == "historical"
        or economics.get("comparison_basis") == "historical"
    ))


def _cautions(terms, case, shipment, day, proposal, verdict):
    result = ["conditional", "annual_run_rate"]
    if terms.basis == "assumed":
        result.append("basis_assumed")
    if shipment.destination_corridor not in LOCAL_RULES:
        result.append("valuation_scenario")
    if (benchmark_only(shipment.destination_corridor, verdict.evidence, verdict.economics)
            or case.get("review_basis") == "current_materials"
            and verdict.economics.get("comparison_basis") == "historical"):
        result.append("historical_benchmark")
    if terms.import_tax_pct is None:
        result.append("tax_omitted")
    if proposal and proposal.basis in ("indicative", "override"):
        result.append("origin_assumed")
    if not terms.assumptions_confirmed:
        result.append("unconfirmed")
    if not terms.place:
        result.append("place")
    if not terms.valid_until or calendar_day(terms.valid_until) < day:
        result.append("expired")
    if terms.incoterm in ("CIF", "CIP") and (not terms.after.insurance or not terms.before.insurance):
        result.append("insurance")
    if terms.incoterm == "DDP":
        result.append("ddp")
    if terms.incoterm != shipment.incoterm.upper().strip():
        result.append("term_change")
    if not (verdict.evidence.get("national") or {}).get("calculation_supported"):
        result.append("schedule_only")
    if shipment.au_profit_aed is not None:
        result.append("au_profit")
    if (case.get("correction") or {}).get("pending") or (case.get("conversation") or {}).get("paused"):
        result.append("paused")
    if proposal and proposal.key == "quote":
        expiry = (case.get("latest_quote") or {}).get("quote_valid_until")
        if expiry and terms.valid_until and expiry < terms.valid_until:
            result.append("quote_window")
    if terms.currency != "AED":
        result.append("fx")
    if shipment.destination_corridor == "UAE-AU" and hs_digits(shipment.product_hs_code)[:4] in (
            "2204", "2205", "2206", "8703"):
        result.append("special_levy")
    return result


def _flags(row, terms, limits, shipment):
    flags = []
    if not row["buyer_floor_met"]:
        flags.append("floor")
    if not row["margin_met"]:
        flags.append("margin")
    if row["combined_delta_aed"] <= ZERO:
        flags.append("joint")
    elif row["combined_delta_aed"] < limits.get("min_combined_aed", ZERO):
        flags.append("mandate_joint")
    if "min_exporter_delta_aed" in limits and row["exporter_delta_aed"] < limits["min_exporter_delta_aed"]:
        flags.append("mandate_margin")
    if limits["credit_ceiling_aed"] is not None and row["after"]["price_aed"] > limits["credit_ceiling_aed"]:
        flags.append("credit")
    if limits["max_extra_aed"] is not None and row["supplier_extra_aed"] > limits["max_extra_aed"]:
        flags.append("budget")
    if any(doc.doc_type == "commercial_invoice" and (
            row["price_change_aed"] or terms.incoterm != shipment.incoterm
            or doc.doc_incoterm and doc.doc_incoterm.strip().upper() != terms.incoterm
            or doc.doc_value_aed is not None and decimal(doc.doc_value_aed) != row["after"]["price_aed"]
    ) for doc in shipment.supporting_docs):
        flags.append("invoice_update")
    return flags


def _screen_row(ledger, delta, shipment, proposal, limits, *, preferred=True):
    if delta is None:
        return {"available": False, "issues": ["no_price"]}
    try:
        row = ledger.compare(delta, preferred=preferred)
        row["seller_extra_aed"] = ledger.seller_extra
        revised, verdict = hypothetical(
            shipment, proposal.lines, fob_change=row["fob_change_aed"], customs=row["after"]["customs_aed"],
            reprice=bool(delta), new_term=ledger.t.incoterm)
    except ValueError:
        return {"available": False, "issues": ["invalid_bases"]}
    screen = assessment(verdict)
    if preferred and (verdict.status != "QUALIFIES" or not verdict.economics["available"]):
        return {"available": False, "issues": ["rule_after"], "origin": screen,
                "price_change_aed": delta, "price_aed": row["after"]["price_aed"]}
    if preferred and cash(verdict.cepa_duty_aed) != row["after"]["duty_aed"]:
        return {"available": False, "issues": ["rates_changed"], "origin": screen}
    issues = _flags(row, ledger.t, limits, shipment)
    return {**row, "available": True, "issues": issues, "origin": screen,
            "fob_aed": revised.fob_value_aed, "exw_aed": revised.ex_works_value_aed,
            "price_aed": row["after"]["price_aed"], "customs_aed": row["after"]["customs_aed"],
            "viable": not set(issues).difference({"invoice_update"}), "preferred": preferred}


def _summary(row):
    keep = ("available", "issues", "viable", "preferred", "price_aed", "customs_aed",
            "price_change_aed", "gross_aed", "exporter_delta_aed", "importer_delta_aed",
            "combined_delta_aed", "annual_exporter_aed", "annual_combined_aed", "origin")
    return {k: v for k, v in row.items() if k in keep}


def _maximum_premium(ledger, ceiling, terms, proposal, shipment, limits):
    """Largest delivered supplier increase at the best buyer-compatible price."""
    if not proposal.lines or ceiling is None:
        return None
    try:
        row = ledger.compare(ceiling)
        floor = max(terms.minimum_margin_aed, limits.get("min_exporter_delta_aed", terms.minimum_margin_aed))
        premium = min(row["exporter_delta_aed"] - floor,
                      row["combined_delta_aed"] - max(CENT, limits.get("min_combined_aed", ZERO)))
        premium += ledger.costs.supplier_aed
        if limits["max_extra_aed"] is not None:
            premium = min(premium, limits["max_extra_aed"])
        if premium < ZERO:
            return None
        check = proposal.priced(proposal.old + premium, proposal.once, "override")
        revised = Ledger(terms, ledger.rates, Costs(premium, check.once))
        result = _screen_row(revised, ceiling, shipment, check, limits)
        if result.get("available") and not set(result["issues"]).difference({"invoice_update", "credit"}):
            return premium
    except ValueError:
        pass
    return None


def _price_variants(terms, ledger, limits, shipment, source):
    ceilings = ledger.price_limits()
    buyer = ceilings["buyer_ceiling_change_aed"]
    limited = buyer
    if limited is not None and limits["credit_ceiling_aed"] is not None:
        limited = min(limited, limits["credit_ceiling_aed"] - terms.price_aed)
    changes = {
        "hold": ZERO, "recover": ceilings["break_even_change_aed"],
        "share": ceilings["share_change_aed"], "protect": buyer,
        "volume": (-cash(terms.price_aed * terms.discount_pct / HUNDRED)
                   if terms.shipments >= terms.discount_from else ZERO),
        "negotiated": terms.price_change_aed,
    }
    rows = {}
    for name, delta in changes.items():
        rows[name] = _screen_row(ledger, delta, shipment, source, limits)
    if terms.shipments < terms.discount_from:
        rows["volume"] = {"available": False, "issues": ["volume"]}
    if rows["share"].get("available") and rows["share"]["combined_delta_aed"] <= ZERO:
        rows["share"] = {"available": False, "issues": ["joint"]}
    # A cent boundary is an economic ceiling. Re-screen every stated price
    # before showing a rate, and disclose a tighter credit ceiling separately.
    secured = _screen_row(ledger, limited, shipment, source, limits)
    ceilings.update({
        "buyer_ceiling_price_aed": rows["protect"].get("price_aed") if rows["protect"]["available"] else None,
        "break_even_price_aed": rows["recover"].get("price_aed") if rows["recover"]["available"] else None,
        "under_credit": _summary(secured),
        "maximum_supplier_premium_aed": _maximum_premium(ledger, limited, terms, source, shipment, limits),
        "without_credit_premium_aed": _maximum_premium(ledger, buyer, terms, source, shipment, limits),
    })
    return rows, ceilings


def _stress(ledger, selected, shipment, source, limits):
    if not selected.get("available"):
        return {}
    t = ledger.t
    delta = selected["price_change_aed"]
    scenarios = {"standard": _summary(_screen_row(ledger, delta, shipment, source, limits, preferred=False))}
    variants = {}
    if source.lines:
        cost = cash((source.amount - source.once) * D("1.10")) + source.once
        if cost <= LIMIT:
            variants["fx" if t.currency != "AED" else "source"] = (
                t, source.priced(cost, source.once, "override"))
    if t.after.freight:
        variants["freight"] = (t.model_copy(update={"after": t.after.model_copy(update={
            "freight": cash(t.after.freight * D("1.20"))})}), source)
    if t.shipments > 1:
        variants["volume"] = (t.model_copy(update={"shipments": max(1, t.shipments * 3 // 4)}), source)
    if t.seller_apr_pct and t.days_after <= 335:
        variants["late"] = (t.model_copy(update={"days_after": t.days_after + 30}), source)
    for name, (terms, test) in variants.items():
        scenario = Ledger(terms, ledger.rates, Costs(test.amount - test.old, test.once))
        change = (ZERO if terms.strategy == "volume" and terms.shipments < terms.discount_from else delta)
        scenarios[name] = _summary(_screen_row(scenario, change, shipment, test, limits))
    return scenarios


def _sourcing_trial(shipment, verdict, proposal, terms, limits, issues, cautions):
    """Isolate a quote or the existing bill during buyer term setup.

    This is a separate read-only comparison at the unchanged sales price. It
    cannot become a selected strategy, an approved communication, an input
    to the negotiator's authority, or a revised outcome forecast.
    """
    current = bool(proposal and proposal.basis == "current" and not proposal.lines)
    if (shipment.destination_corridor in LOCAL_RULES or not proposal
            or not current and (not proposal.lines or proposal.basis not in {"quote", "offer", "indicative"})
            or {"historical_benchmark", "paused", "expired", "quote_window"}.intersection(cautions)
            or set(issues) - {"value_link", "tax_basis", "recovery", "price"}):
        return None
    extra = proposal.amount - proposal.old
    result = {"cost_change_aed": extra, "price_aed": proposal.amount, "baseline_aed": proposal.old,
              "indicative": proposal.basis == "indicative", "first_shipment": True, "conditional": True}
    if (terms.incoterm not in {"FOB", "EXW"} or terms.incoterm != shipment.incoterm
            or not terms.price_aed or not terms.customs_aed or terms.adjustments_aed
            or terms.tax_basis == "value_duty" or terms.import_tax_pct is not None
            or terms.tax_extra_before_aed or terms.tax_extra_after_aed
            or terms.before != terms.after or terms.days_before != terms.days_after
            or terms.price_change_aed or terms.strategy != "hold"
            or verdict.status != ("QUALIFIES" if current else "DOES_NOT_QUALIFY")):
        return None if current else result
    # No changed valuation inputs, no price uplift and no implicit national
    # tax model. Test only the customs amount already supplied by the owner.
    trial = terms.model_copy(update={
        "value_link": "independent", "valuation_reference": "Unchanged entered value, sensitivity only",
        "tax_basis": "excluded", "assumptions_confirmed": False,
    })
    ledger = Ledger(trial, Rates.from_verdict(verdict), Costs(extra, proposal.once))
    priced = _screen_row(ledger, ZERO, shipment, proposal, limits)
    if priced["available"]:
        if current:
            result = {"current_materials": True, "cost_change_aed": ZERO,
                      "first_shipment": True, "conditional": True}
        result["split"] = {key: priced[key] for key in (
            "price_aed", "customs_aed", "exporter_delta_aed", "importer_delta_aed",
            "combined_delta_aed", "gross_aed", "issues",
        )}
    return result if not current or "split" in result else None


def analyse(case, terms: Terms, day: date, *, fast=False, proposed_quote=None,
            require_offer=False, mandate_limits=None, source_delta=None) -> dict:
    shipment = _basis(as_shipment(case), day, terms)
    v = evaluate_shipment(shipment)
    fixed_bill = case.get("review_basis") == "current_materials"
    if fixed_bill and (require_offer or proposed_quote or source_delta is not None
                       or terms.source not in {"auto", "current"} or terms.replacement_total is not None):
        raise ValueError("This assessment covers the current bill only. Review a separate sourcing change first.")
    # A live mandate replaces the catalogue scenarios. An expired, incomplete
    # or unmatched offer must never fall through to indicative sourcing.
    choices = {} if require_offer else _sources(case, shipment, v)
    proposal = (next(iter(choices.values()), None) if terms.source == "auto" else choices.get(terms.source))
    if proposed_quote is not None:
        line_id, amount, once = proposed_quote
        line = next((b for b in shipment.bom_lines if b.line_id == line_id and b.swappable), None)
        if not line or not 0 <= once < amount <= LIMIT:
            raise ValueError("This total cannot be tied to the requested material.")
        change = _swap(line, "AE", amount - once, "Proposed source")
        proposal = Proposal("proposed", {line_id: change}, cash(line.cost_aed), amount, once,
                            "offer" if require_offer else "override")
    elif proposal and terms.replacement_total is not None:
        if len(proposal.lines) != 1:
            raise ValueError("A new delivered price needs one specific replacement line.")
        proposal = proposal.priced(cash(terms.replacement_total * terms.fx_to_aed),
                                   terms.supplier_once_aed, "override")
    if source_delta is not None:
        # Re-price the actual product line before qualification and ledger
        # calculation. This is a read-only scenario, never a supplier reply.
        if not fast or not proposal or len(proposal.lines) != 1:
            raise ValueError("Choose one proposed material before testing a change in delivered price.")
        anchor, amount = source_delta
        if anchor not in {"original", "offer"}:
            raise ValueError("Specify whether the amount is on top of the quote or the original cost.")
        value = proposal.amount if anchor == "offer" else proposal.old
        proposal = proposal.priced(cash(value + amount), proposal.once, "hypothesis")
    from cepa.provenance import simulated_case
    sample = simulated_case(case)
    limits = _safe_case_price(case, shipment, mandate_limits)
    current = bool(fixed_bill or proposal and proposal.basis == "current")
    if current:
        limits["max_extra_aed"] = None
    issues = _issues(terms, day, case, shipment, v, proposal)
    cautions = _cautions(terms, case, shipment, day, proposal, v)
    if require_offer:
        issues = ["offer_unavailable" if key == "no_source" else key for key in issues]
        cautions.append("offer_pending")
        if proposal:
            cautions.append("origin_assumed")
    result = {
        "demo": sample, "case_id": case["case_id"], "day": day.isoformat(),
        "current_materials": current,
        "product": shipment.product_name[:160],
        "hs": (hs_digits(shipment.product_hs_code) if shipment.destination_corridor in LOCAL_RULES else
               (v.evidence.get("national") or {}).get("display_code") or shipment.product_hs_code),
        "partner_valuation": shipment.destination_corridor not in LOCAL_RULES,
        "corridor": shipment.destination_corridor, "fob_aed": shipment.fob_value_aed,
        "exw_aed": shipment.ex_works_value_aed, "incoterm": shipment.incoterm,
        "screen": assessment(v), "evidence": evidence(v), "responsibility": responsibility(terms),
        "choices": [p.summary() for p in choices.values()], "proposal": proposal.summary() if proposal else None,
        "limits": limits, "issues": issues, "cautions": cautions, "available": False, "selected": None,
        "strategies": {}, "sensitivity": {}, "can_approve": False,
    }
    if issues:
        if trial := _sourcing_trial(shipment, v, proposal, terms, limits, issues, cautions):
            result["sourcing_trial"] = trial
        return result
    ledger = Ledger(terms, Rates.from_verdict(v), Costs(proposal.amount - proposal.old, proposal.once))
    if fast and terms.strategy in ("hold", "negotiated"):
        delta = ZERO if terms.strategy == "hold" else terms.price_change_aed
        selected = _screen_row(ledger, delta, shipment, proposal, limits)
        strategies = {terms.strategy: selected}
    else:
        strategies, detailed = _price_variants(terms, ledger, limits, shipment, proposal)
        limits.update(detailed)
        selected = strategies[terms.strategy]
    result.update(selected=selected, strategies={key: _summary(row) for key, row in strategies.items()},
                  available=selected["available"])
    if not fast:
        result["sensitivity"] = _stress(ledger, selected, shipment, proposal, limits)
    # Human permission is limited to the exact local, nonbinding negotiation
    # draft. Neither government approval nor release of a shipment is implied.
    holds = {"place", "unconfirmed", "expired", "insurance", "paused", "quote_window", "special_levy",
             "historical_benchmark"}
    result["can_approve"] = bool(source_delta is None and not require_offer and selected.get("viable") and not holds.intersection(cautions))
    return result
