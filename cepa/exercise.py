"""A public, disputed document discrepancy, reconstructed with fictional parties and amounts."""
from cepa.models import ShipmentInput, SupportingDoc, BomLine

NOTICE = {
    "url": "https://gujaratcustoms.gov.in/juridictional_commissionerate/public/storage/pdfs/nAFt5nq4MoqJ8wZZrqUG1oX6u9a9ul4mn9FKFKZw.pdf#page=171",
    "issuer": "Mundra Customs",
    "reference": "Show cause notice 42/2025-26, 26 December 2025, paragraph 46",
    "status": "Allegation in a notice, not a ruling. No party is identified in this exercise.",
    "assessment_date": "2025-01-31",
    "scope": ("Only the contrast between declared nylon and reported polyester is drawn from the notice. "
              "We manually mapped comparable fields to one input for this demonstration. "
              "The fictional assessment is dated 31 January 2025, before the 2 February mixed duty. "
              "All other shipment details are synthetic. No lab evidence is authenticated."),
}


def material_exercise(control: bool = False) -> dict:
    # Both samples have identical costs, claimed production and tariff assumptions.
    # The control represents a fictional alternate test report, never a correction to the real document.
    observed = "nylon" if control else "polyester"
    common = {"line_id": "YARN-01", "property": "material_family"}
    shipment = ShipmentInput(
        shipment_id="FABRIC-EXERCISE", exporter_name="Sample textile mill", scenario_kind="sample",
        product_name="Synthetic knit · training file", product_hs_code="60063100",
        assessment_date=NOTICE["assessment_date"],
        destination_corridor="UAE-IN", fob_value_aed=100000, ex_works_value_aed=95000,
        manufacturing_operation="substantial_manufacturing", confirmed_final_manufacture_uae=True,
        bom_lines=[BomLine(line_id="YARN-01", description="Primary yarn", hs_code="55091100",
                           origin_country="CN", cost_aed=45000, origin_verified=True, swappable=False)],
        supporting_docs=[
            SupportingDoc(doc_id="INPUT", doc_type="supplier_declaration",
                          text="Sample input record. The primary fibre is nylon.",
                          observations=[{**common, "value": "nylon"}]),
            SupportingDoc(doc_id="LAB", doc_type="material_test_report",
                          text=f"Training report. The primary fibre examined was {observed}.",
                          observations=[{**common, "value": observed}]),
        ])
    return {"shipment": shipment.model_dump(), "source": NOTICE, "control": control}


def desk_exercise() -> dict:
    """Supply the public facts only. Participant responses never go to the API."""
    from cepa import __version__
    from cepa.examples import DEMO_SCENARIOS
    from cepa.sample_terms import BANK_DAYS, OFFERS, ORIGINAL_INPUT, QUOTE_DAYS
    from cepa.schedules import MANIFEST

    sample = DEMO_SCENARIOS["skincare_india"]["shipment"]
    original = next(b["cost_aed"] for b in sample["bom_lines"] if b["line_id"] == "BOM-04")
    if original != ORIGINAL_INPUT:
        raise ValueError("The sample has changed. Reconcile the exercise and quotes first.")
    return {
        "protocol": "desk-1", "runtime": __version__, "rules": MANIFEST["version"],
        "shipment": sample["shipment_id"], "original": original, "bank_days": BANK_DAYS,
        "offers": [{"supplier": sid, "aed": OFFERS[sid][0], "days": OFFERS[sid][1],
                    "quote_days": QUOTE_DAYS} for sid in ("A", "B")],
    }
