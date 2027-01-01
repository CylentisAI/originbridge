"""Private same-product reroutes. National suffixes and proof never follow an HS6."""
from __future__ import annotations

import re

from cepa.commerce_ledger import digest
from cepa.investment_inputs import portfolio_key
from cepa.treaties import TREATIES


def _party_inputs(shipment, partner):
    for item in shipment.bom_lines:
        for part in (item, *item.sub_bom):
            if part.origin_verified and part.origin_country in {"AE", partner}:
                yield {
                    "line": item.line_id, "sub": getattr(part, "sub_line_id", None),
                    "description": part.description[:160], "country": part.origin_country,
                }


def review_scope(text, plan, context):
    """A country in a question cannot silently change the stored demand mix."""
    from cepa.market_chat import ALIASES

    named = {"UAE-" + iso for iso, names in ALIASES.items()
             if re.search(r"(?<!\w)(?:[بلوف]|لل)?(?:" + names + r")(?!\w)", text, re.I)
             or re.search(r"(?<!\w)(?:uae-|market |destination |سوق |الوجهة )" + iso + r"(?!\w)", text, re.I)}
    active = {lot.destination for lot in plan.lots if lot.shipments}
    if not named or len(named) == 1 and named == active:
        return None
    if context is not None:
        context["investment_review"] = True
    markets = ", ".join(sorted(named))
    return (
        f"Review {markets} in Make or source. To compare a different destination, set the national line, "
        "planned volume, price and customs value for each product. Exclude other volumes with zero shipments. "
        "Nothing has changed.",
        f"راجع {markets} في «التصنيع أو الشراء». لمقارنة وجهة مختلفة حدّد البند الوطني والكمية المخططة والسعر "
        "والقيمة الجمركية لكل منتج. أدخل صفرًا لعدد شحنات المنتجات المستبعدة. لم يتغيّر شيء.",
    )


def market_check(product, day):
    """Return a preview to verify, never classification from a shared HS prefix.

    The receipts record a what-if assumption by this passport owner. They are
    not legal evidence, proof of origin, or procurement permissions.
    """
    from cepa.national import explore

    lot, shipment = product.lot, product.shipment
    if lot.destination == shipment.destination_corridor:
        return None
    read = explore(lot.destination, lot.hs, day.isoformat(), limit=2)
    record = read["national"]
    label = record.get("label")
    if not label and read["total"] == 1:
        label = read["results"][0].get("label")
    link = record.get("source_url")
    country = TREATIES[lot.destination].partner_country
    materials = list(_party_inputs(shipment, country))
    card = {
        "market": lot.destination, "code": record.get("display_code") or lot.hs,
        "product": shipment.product_name, "original": shipment.product_hs_code,
        "description": label, "url": link, "title": record.get("source_title"),
        "materials": materials, "as_of": day.isoformat(),
    }
    usable = (record.get("exact") and link and record.get("check_digit_confirmed") is not False
              and not record.get("collisions"))
    snapshot = digest("market-preview-v1", portfolio_key([product.passport]), card, lot.import_country,
                      lot.parts_heading, record.get("source_sha256"), record.get("line_sha256"),
                      record.get("version"))
    item = digest("classification", snapshot) if usable else None
    origins = digest("origins", snapshot) if usable and materials else None
    item_ok = bool(item and lot.market_classification == item)
    origins_ok = not materials or bool(origins and lot.market_origins == origins)
    return {
        **card, "classification_token": item, "origins_token": origins,
        "classification_checked": item_ok, "origins_checked": origins_ok,
        "ready": item_ok and origins_ok,
    }


def reroute_inputs(shipment, check):
    """Retain production costs and identities, never another market's documents.

    Verified UAE / new-party inputs may be used only as explicitly renewed
    assumptions for this scenario. A previously unverified origin stays so.
    """
    partner = TREATIES[check["market"]].partner_country

    def material(part):
        proposed = part.origin_country in {"AE", partner}
        verified = part.origin_verified and (not proposed or check["ready"])
        values = {"origin_verified": verified}
        if hasattr(part, "sub_bom"):
            values.update(
                source_reference="Conditional input. Obtain new destination evidence.",
                declaration_expiry_date=None, sub_bom=[material(row) for row in part.sub_bom],
            )
        return part.model_copy(update=values)

    return shipment.model_copy(update={
        "supporting_docs": [], "bom_lines": [material(line) for line in shipment.bom_lines],
        "process_record": None, "parts_heading": None, "import_country": None,
        "has_trq_authorization": False, "consignee_name": "", "declared_origin_country": None,
        "declared_net_weight_kg": None, "third_country_transit": False, "transit_country": "",
        "transit_under_customs_control": False, "transit_non_manipulation_cert": False,
        "third_party_invoicing_declared": False,
    })
