"""Fictional supplier responses, shared by the PDF generator and the operator exercise."""
QUOTE_DAYS = 7
ORIGINAL_INPUT = 118000
OFFERS = {"A": (124200., 18), "B": (126850., 10), "C": (128620., 8)}

BANK_DAYS = 12


def desk_progress(case: dict) -> str:
    """Summarize the fixed trial without sending the case or participant details."""
    if not case.get("_desk_sample") or case["bank_lc_max_lead_days"] != BANK_DAYS:
        return "outside_sample"
    if case["state"] == "AWAITING_EVIDENCE":
        return "hold"
    if case["state"] == "ESCALATED":
        return "escalated"
    replies = case["quotes"]
    if not replies:
        return "started"
    if len(replies) > 2:
        return "outside_sample"
    for supplier, quote in zip(("A", "B"), replies):
        if (quote.get("sample_scenario") != "supplier_quote" or quote["source"] != "sample_pdf"
                or quote["supplier_id"] != f"AE-SAMPLE-{supplier}" or quote["issues"]
                or (quote["quoted_price_aed"], quote["lead_time_days"]) != OFFERS[supplier]):
            return "outside_sample"
    if len(replies) == 1 and case["state"] == "AWAITING_REPLAN_APPROVAL":
        return "replanned"
    if len(replies) == 2:
        if case["state"] == "AWAITING_FINAL_APPROVAL":
            return "review"
        if case["state"] == "PACK_GENERATED":
            return "sealed"
    return "pending"
