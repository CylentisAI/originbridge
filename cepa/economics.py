"""Keep buyer relief, exporter cost and negotiated value transfers separate."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from datetime import date

from cepa.models import ShipmentInput
from cepa.schedules import (AUSTRALIA_CHAPTER, INDIA_CHAPTER, INDIA_NOTIFICATION, INDIA_SURCHARGE,
                            MANIFEST, TABLES, TariffLine8, hs_digits)
from cepa.treaties import PsrRule


def money(value) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def schedule_evidence(shipment: ShipmentInput, line: TariffLine8 | None, psr: PsrRule, on: date) -> dict:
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
    if not line:
        return result
    sources.append({"label": line.source_citation, "url": line.source_url, "kind": "schedule"})
    result["schedule"] = {"serial": line.serial, "page": line.page, "code": hs,
                          "year": line.year, "rates_pct": list(line.series),
                          "modality": line.modality, "treatment": line.treatment,
                          "comparison_pct": line.mfn_bcd_pct, "preference_pct": line.preferential_pct}
    if corridor == "UAE-IN":
        notification = TABLES["IN_2026"].get(hs)
        if notification is not None:
            serial, page, rate = notification
            result["notification"] = {
                "table": "I", "serial": serial, "page": page, "rate_pct": rate,
                "matches_stage": line.year == 5 and rate == line.preferential_pct,
            }
            sources.append({"label": f"09/2026-Customs · Table I · p. {page} · line {serial} · {rate:g}%",
                            "url": f"{INDIA_NOTIFICATION}#page={page}", "kind": "notification"})
        if shipment.assumed_surcharge_pct:
            sources.append({"label": "Check surcharge scope and exemptions · CBIC", "url": INDIA_SURCHARGE,
                            "kind": "surcharge"})
    else:
        sources.append({"label": "Schedule years · Annex 2A Part A", "url": line.staging_url, "kind": "staging"})
    return result


def pricing_issue(line: TariffLine8 | None) -> str | None:
    if not line or not line.priced:
        return "No unambiguous ad valorem schedule pair for this code and date."
    if line.corridor == "UAE-IN" and line.year == 5:
        match = TABLES["IN_2026"].get(line.hs8)
        if not match or match[2] != line.preferential_pct:
            return "No matching unqualified Table I line in the 2026 notification. Check the current code, quota or additional levy."
    return None


def estimate(shipment: ShipmentInput, line: TariffLine8 | None, issue: str | None = None) -> dict:
    issue = issue or pricing_issue(line)
    assessment = shipment.customs_value_aed
    if not issue and not assessment:
        issue = "Enter a customs-value assumption to model duty. The FOB price is not automatically the customs value."
    if not issue and shipment.destination_corridor != "UAE-IN" and shipment.assumed_surcharge_pct:
        issue = "Confirm destination-specific levies. The surcharge scenario is only implemented for India."
    model = {
        "available": False, "reason": issue, "basis_aed": assessment,
        "assumed_surcharge_pct": shipment.assumed_surcharge_pct,
        "comparison_label": "Effective rate in Annex 2A" if shipment.destination_corridor == "UAE-IN" else "Agreement base rate",
        "basis_note": "Assumed customs value in AED. Check value, exchange rate, classification, later amendments, additional taxes and exemptions with a broker.",
        "scope": "Conditional difference to the importer. No duty relief, payment or filing has taken place.",
        "buyer_gross_aed": None, "annual_buyer_gross_aed": None,
        "comparison_pct": None, "preference_pct": None,
        "comparison_with_surcharge_pct": None, "preference_with_surcharge_pct": None,
        "comparison_aed": None, "preference_aed": None,
    }
    if issue:
        return model
    multiplier = 1 + Decimal(str(shipment.assumed_surcharge_pct)) / 100
    base = Decimal(str(line.mfn_bcd_pct)) * multiplier
    pref = Decimal(str(line.preferential_pct)) * multiplier
    baseline = money(Decimal(str(assessment)) * base / 100)
    preferential = money(Decimal(str(assessment)) * pref / 100)
    delta = money(max(0, baseline - preferential))
    model.update(available=True, buyer_gross_aed=delta, annual_buyer_gross_aed=money(delta * shipment.annual_shipments),
                 comparison_pct=line.mfn_bcd_pct, preference_pct=line.preferential_pct,
                 comparison_with_surcharge_pct=float(base), preference_with_surcharge_pct=float(pref),
                 comparison_aed=baseline, preference_aed=preferential)
    return model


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
    retained = money(transfer - extra_cost)
    return {
        "buyer_gross_aed": gross, "switch_cost_aed": extra_cost,
        "combined_net_aed": joint, "combined_annual_aed": money(joint * shipment.annual_shipments),
        "annual_shipments_assumed": shipment.annual_shipments,
        "exporter_exw_headroom_before_aed": baseline,
        "exporter_exw_headroom_after_aed": money(baseline - extra_cost) if baseline is not None else None,
        "exporter_increment_aed": retained, "buyer_increment_aed": money(gross - transfer),
        "assumed_transfer_aed": transfer, "transfer_to_preserve_exporter_aed": max(0.0, extra_cost),
        "share_to_preserve_exporter_pct": round(max(0, extra_cost) * 100 / gross, 4) if gross else None,
        "commercial_review": "NO_JOINT_UPSIDE" if joint <= 0 else ("NEGOTIATE" if retained < 0 else "REVIEW_TERMS"),
        "note": "Sensitivity at fixed prices and valuation. EXW headroom subtracts listed materials, direct labour and overhead only. Reprice and recheck the customs basis and origin if terms change.",
    }
