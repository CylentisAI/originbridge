"""Provenance survives product edits, simulations, sales proposals and reporting."""
from __future__ import annotations


def provisional(source):
    """A what-if may support forecasts but cannot become an actual by relabelling."""
    return (source.get("scenario_kind") in {"sample","what_if"}
            or source.get("sourcing_mode")=="exercise")


def simulated_case(case):
    # A proposed replacement may be marked what_if *within* a real case.
    # Trace the original lot and source of the evidence, never the proposal alone.
    original=case.get("original_shipment") or case["shipment"]
    quote=case.get("latest_quote") or {}
    return (provisional(original)
            or (case.get("selected_supplier_id") or "").startswith("AE-SAMPLE-")
            or quote.get("source") in {"sample","scenario","fixture"}
            or bool((quote.get("negotiated") or {}).get("simulated")))


def projected_product(passport):
    return (passport.get("demo") is True
            or (passport.get("opportunity") or {}).get("demo") is True
            or passport.get("basis") in {"sample","exercise","what_if"}
            or provisional(passport.get("shipment") or {}))
