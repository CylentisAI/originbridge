"""Keep buyer relief, exporter cost and negotiated value transfers separate."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from datetime import date

from cepa.models import ShipmentInput
from cepa import india_levy
from cepa.import_duty import basis
from cepa.schedules import (AUSTRALIA_CHAPTER, INDIA_CHAPTER, INDIA_SURCHARGE,
                            MANIFEST, TariffLine8, hs_digits)
from cepa.treaties import PsrRule


def money(value) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _partner_evidence(authority):
    """Carry the actual national code, two evidence layers and operative date into every case."""
    from cepa.partner_screen import source_links
    record = authority.national
    line = authority.line
    policy = authority.policy
    sources = source_links(record, authority.terms, policy) if policy else []
    result = dict(version=record["version"], retrieved=record.get("retrieved"), as_of=record["as_of"],
                  exact_tariff_line=bool(line and record['exact']), psr_supported=authority.psr.supported, sources=sources,
                  schedule=None, notification=None, payload_sha256=record.get("payload_sha256"),
                  national=record, legal_controls={k:v for k,v in policy.items()
                                                  if k not in ("sources","example","hold")})
    if record.get("member_hold"):
        result["legal_controls"] = {"country": record["importing_member"], "scope": "member_review"}
    if line:
        result["national"] = {**record, "import_duty": line.import_note,
                              "comparison_basis": record["shipment_comparison_basis"]}
        result["schedule"] = dict(
            serial=line.serial, page=line.page, code=record["display_code"], year=line.year,
            rates_pct=list(line.series), modality=line.modality, treatment=line.treatment,
            annex_base_pct=line.annex_base_pct, comparison_pct=line.mfn_bcd_pct if line.priced else None,
            preference_pct=line.preferential_pct, import_version=line.import_note["version"],
            line_sha256=record["line_sha256"], basis=record["shipment_comparison_basis"],
            shipment_scope=record["shipment_scope"], policy_sha256=record["shipment_policy"])
    return result


def schedule_evidence(shipment: ShipmentInput, line: TariffLine8 | None, psr: PsrRule, on: date, *, authority=None) -> dict:
    from cepa.treaties import PARTNER_SCREENS
    if shipment.destination_corridor in PARTNER_SCREENS:
        if authority is None:
            from cepa.partner_screen import screen
            authority = screen(shipment.destination_corridor, shipment.product_hs_code, on, shipment=shipment)
        return _partner_evidence(authority)
    hs = hs_digits(shipment.product_hs_code)
    corridor = shipment.destination_corridor
    partner = corridor[-2:]
    sources = []
    if psr.url:
        sources.append({"label": psr.citation, "url": psr.url, "kind": "rule"})
    if corridor in ("UAE-IN", "UAE-AU"):
        sources.append({"label": "Origin calculations · Chapter 3", "kind": "chapter",
                        "url": INDIA_CHAPTER + "#page=3" if partner == "IN" else AUSTRALIA_CHAPTER})
    result = {"version": MANIFEST["version"], "retrieved": MANIFEST["retrieved"], "as_of": on.isoformat(),
              "exact_tariff_line": bool(line), "psr_supported": psr.supported, "sources": sources,
              "schedule": None, "notification": None, "payload_sha256": MANIFEST["payload_sha256"]}
    from cepa.national import reading, market_sources
    # estimate() owns the monetary projection, including surcharge scenarios.
    national = reading(corridor, shipment.product_hs_code, on)
    result["national"] = national
    if national["source_url"] and not line:
        sources.append({"label": national["source_title"], "kind": "national", "url": national["source_url"]})
    seen={s["url"] for s in sources}
    for item in market_sources.evidence(national):
        if item["url"] not in seen:
            seen.add(item["url"])
            sources.append(item)
    if terms:=national.get("vietnam"):
        general=terms["general"]
        extra=[terms["gazette"], terms["treaty"], general["treatment"]]
        if general["selected"]:
            extra.extend([general["selected"]["source"],*general["extensions"]])
        for rule in terms["origin"]["candidates"]:
            extra.extend(r for r in rule["sources"] if r["id"] in ("U-VN","gaz49"))
        seen={s["url"] for s in sources}
        for item in extra:
            if item["url"] not in seen:
                seen.add(item["url"])
                sources.append({"label":item["title"],"url":item["url"],"kind":"national"})
    if not line:
        sources.extend(national.get("import_duty", {}).get("sources", []))
        return result
    sources.append({"label": line.source_citation, "url": line.source_url, "kind": "schedule"})
    result["schedule"] = {"serial": line.serial, "page": line.page, "code": hs,
                          "year": line.year, "rates_pct": list(line.series),
                          "modality": line.modality, "treatment": line.treatment,
                          "annex_base_pct": line.annex_base_pct, "comparison_pct": line.mfn_bcd_pct if line.priced else None,
                          "preference_pct": line.preferential_pct, "import_version":line.import_note["version"]}
    sources.extend(line.import_note["sources"])
    if corridor == "UAE-IN":
        notices = line.import_note.get("notices", [])
        if len(notices) == 1 and notices[0]["table"] == "I":
            notice = notices[0]
            serial = notice["serial"]
            result["notification"] = {
                "table": "I", "serial": int(serial) if serial.isdigit() else serial,
                "page": notice["page"], "rate_pct": float(notice["bcd"]),
                "source": notice["source"], "effective": notice["effective"],
                "matches_stage": line.import_note.get("matches_stage", False),
                "forecast": line.import_note["forecast"],
            }
        if shipment.assumed_surcharge_pct:
            sources.append({"label": "Check surcharge scope and exemptions · CBIC", "url": INDIA_SURCHARGE,
                            "kind": "surcharge"})
    else:
        from cepa.schedules import AUSTRALIA_IMPORT_SOURCES
        sources.append({"label": "Schedule years · Annex 2A Part A", "url": line.staging_url, "kind": "staging"})
        sources.extend({"label":title,"url":url,"kind":"implementation"} for title,url in AUSTRALIA_IMPORT_SOURCES)
    return result


def pricing_issue(line: TariffLine8 | None, surcharge=0) -> str | None:
    if line and line.import_note["issue"]:
        return line.import_note["issue"]
    if line and (issue:=india_levy.issue(line.import_note,surcharge)):
        return issue
    if not line or not line.priced:
        return "No unambiguous ad valorem schedule pair for this code and date."
    return None


def duty_payer(shipment: ShipmentInput) -> str | None:
    """Use the same unchanged-price allocation as the bilateral ledger."""
    from cepa.commerce_ledger import TERMS, Terms, responsibility
    term = shipment.incoterm.strip().upper()
    return responsibility(Terms(incoterm=term))["duty"] if term in TERMS else None


def estimate(shipment: ShipmentInput, line: TariffLine8 | None, issue: str | None = None) -> dict:
    issue = issue or pricing_issue(line,shipment.assumed_surcharge_pct)
    assessment = shipment.customs_value_aed
    if not issue and not assessment:
        issue = "Enter a customs-value assumption to model duty. The FOB price is not automatically the customs value."
    if not issue and shipment.destination_corridor != "UAE-IN" and shipment.assumed_surcharge_pct:
        issue = "Confirm destination-specific levies. The surcharge scenario is only implemented for India."
    model = {
        "available": False, "reason": issue, "basis_aed": assessment,
        "assumed_surcharge_pct": shipment.assumed_surcharge_pct,
        "comparison_label": line.import_note.get("comparison_label", "Review required") if line else None,
        "comparison_basis": basis(line.import_note) if line and line.priced and not issue else "review",
        "comparison_checked": bool(line and not issue and line.priced and basis(line.import_note)=="dated"),
        "comparison_warnings": list(line.import_note["warnings"]) if line else [],
        "basis_note": "Assumed customs value in AED. Check value, exchange rate, classification, later amendments, additional taxes and exemptions with a broker.",
        # Legacy consumers use buyer_gross_aed for the gross tariff comparison.
        # It is not a party allocation. Read duty_payer or the signed deal for that.
        "scope": "Conditional duty difference. Confirm the trade term. No relief, payment or filing has taken place.",
        "duty_payer": duty_payer(shipment), "gross_duty_difference_aed": None,
        "buyer_gross_aed": None, "annual_buyer_gross_aed": None,
        "comparison_pct": None, "preference_pct": None,
        "comparison_with_surcharge_pct": None, "preference_with_surcharge_pct": None,
        "comparison_aed": None, "preference_aed": None,
    }
    if line and (sws:=line.import_note.get("sws")):
        model["surcharge_class"]=sws["state"]
        model["surcharge_assessed_pct"]=None
        if shipment.assumed_surcharge_pct:
            model["comparison_warnings"].append(
                "The surcharge is an assumption on basic duty only. Confirm the eligible aggregate and exemptions."
            )
    if issue:
        return model
    multiplier = 1 + Decimal(str(shipment.assumed_surcharge_pct)) / 100
    base = Decimal(str(line.mfn_bcd_pct)) * multiplier
    pref = Decimal(str(line.preferential_pct)) * multiplier
    baseline = money(Decimal(str(assessment)) * base / 100)
    preferential = money(Decimal(str(assessment)) * pref / 100)
    # The published tariff spread can be negative. The conditional saving
    # is measured against the cheaper option and cannot be negative.
    spread = money(Decimal(str(baseline)) - Decimal(str(preferential)))
    delta = max(0.0, spread)
    if base < pref:
        model.update(published_spread_aed=spread, lower_duty_aed=baseline)
        if shipment.destination_corridor == "UAE-ID":
            model["lower_duty_rule"] = "PMK 87/2023 Art. 3(2)"
    model.update(available=True, gross_duty_difference_aed=delta, buyer_gross_aed=delta, annual_buyer_gross_aed=money(Decimal(str(delta)) * shipment.annual_shipments),
                 comparison_pct=line.mfn_bcd_pct, preference_pct=line.preferential_pct,
                 comparison_with_surcharge_pct=float(base), preference_with_surcharge_pct=float(pref),
                 comparison_aed=baseline, preference_aed=preferential)
    return model


def comparison_sources(info, *, rules=0, limit=8):
    """Retain the actual import instruments even if also used to explain origin."""
    from cepa.market_sources import evidence
    record = info.get("national") or {}
    rows = info.get("sources") or []
    ordered = list(rows[:rules])
    ordered.extend(x for x in rows if x["url"] == record.get("source_url"))
    ordered.extend(evidence(record))
    ordered.extend(x for x in rows if x["kind"] in (
        "schedule", "notification", "surcharge", "implementation", "national"))
    # Never invent a pointer. These are the cited sources from the stored assessment.
    cited = {x["url"]: x for x in rows}
    urls = dict.fromkeys(x["url"] for x in ordered if x["url"] in cited)
    return [cited[url] for url in urls][:limit] or rows[:limit]


def lower_duty_message(e):
    """Explain the published spread separately from a lower, available general rate."""
    ordinary, printed = e.get("comparison_aed"), e.get("preference_aed")
    if ordinary is None or printed is None:
        return None
    difference = money(Decimal(str(printed)) - Decimal(str(ordinary)))
    if difference <= 0 and not (difference == 0 and e.get("lower_duty_rule")):
        return None
    law = e.get("lower_duty_rule")
    rule = f"{law} · " if law else ""
    if difference == 0:
        return (f"{rule}The ordinary rate is lower. Both amounts round to AED {ordinary:,.2f}. No additional saving.",
                f"{rule}النسبة العادية أقل. بعد التقريب تبلغ الرسوم في الحالتين {ordinary:,.2f} درهم. لا وفر إضافياً.")
    return (
        f"{rule}Ordinary duty AED {ordinary:,.2f} is AED {difference:,.2f} below the published agreement "
        f"amount of AED {printed:,.2f}. The lower amount applies in this comparison. No additional saving.",
        f"{rule}الرسم العادي {ordinary:,.2f} درهم، أقل بمقدار {difference:,.2f} درهم من الرسم المنشور "
        f"في الاتفاقية البالغ {printed:,.2f} درهم. تعتمد المقارنة المبلغ الأدنى. لا وفر إضافياً.",
    )


def deal(shipment: ShipmentInput, gross: float, extra_cost: float, transfer: float = 0.0) -> dict:
    """Sensitivity only. Keep customs basis and export price fixed for this comparison."""
    baseline = None
    if shipment.ex_works_value_aed is not None:
        baseline = money(shipment.ex_works_value_aed - sum(b.cost_aed for b in shipment.bom_lines)
                         - shipment.direct_labor_aed - shipment.direct_overhead_aed)
    extra_cost = money(extra_cost)
    gross = money(gross)
    transfer = money(transfer)
    joint = money(gross - extra_cost)
    payer = duty_payer(shipment)
    buyer, retained, required = None, None, None
    if payer:
        seller_relief = gross if payer == "seller" else 0.0
        required = max(0.0, money(extra_cost - seller_relief))
        retained = money(seller_relief + transfer - extra_cost)
        buyer = money(gross - seller_relief - transfer)
    return {
        "duty_payer": payer, "gross_duty_difference_aed": gross,
        "buyer_gross_aed": gross, "switch_cost_aed": extra_cost,
        "combined_net_aed": joint, "combined_annual_aed": money(joint * shipment.annual_shipments),
        "annual_shipments_assumed": shipment.annual_shipments,
        "exporter_exw_headroom_before_aed": baseline,
        "exporter_exw_headroom_after_aed": money(baseline - extra_cost) if baseline is not None else None,
        "exporter_increment_aed": retained, "buyer_increment_aed": buyer,
        "assumed_transfer_aed": transfer, "transfer_to_preserve_exporter_aed": required,
        "share_to_preserve_exporter_pct": round(required * 100 / gross, 4) if gross and required is not None else None,
        "commercial_review": "CONFIRM_TERM" if not payer else "NO_JOINT_UPSIDE" if joint <= 0 else ("NEGOTIATE" if retained < 0 else "REVIEW_TERMS"),
        "note": "Sensitivity at fixed prices and valuation. EXW headroom subtracts listed materials, direct labour and overhead only. Reprice and recheck the customs basis and origin if terms change.",
    }
