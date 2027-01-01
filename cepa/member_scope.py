"""Private shipment scope for the shared customs-union corridor."""
from cepa import national_data

# Only classification and reference identifiers are carried forward. The
# domestic rates, working calculations, comparison notes and value projections
# belong to another member, even if the union tariff code looks identical.
_IDENTITY = frozenset({
    "as_of", "code", "country", "corridor", "direction", "display_code", "digits",
    "entry", "exact", "indexed", "label", "locator", "page", "payload_sha256",
    "retrieved", "source_title", "source_url", "version", "candidate_count",
    "planning_model", "source_located", "acquired", "rows", "unique", "page_leads",
})


def withhold(reading, member):
    if reading["country"] != "EAEU" or member == "KZ":
        raise ValueError("A member mismatch is required.")
    detail = {k: reading[k] for k in _IDENTITY if k in reading}
    if member:
        why = [
            f"Import member {member}. Kazakhstan (KZ) is the only member with domestic duty evidence here. "
            f"Check {member} customs rules and entry terms before quoting.",
            f"دولة الاستيراد {member}. تتوفر أدلة الرسوم المحلية لكازاخستان (KZ) فقط. "
            f"تحقق من قواعد الجمارك وشروط الاستيراد الخاصة بدولة {member} قبل تقديم العرض.",
        ]
    else:
        why = [
            "Confirm the importing member. The domestic rate comparison covers Kazakhstan (KZ) only.",
            "حدّد دولة الاستيراد. مقارنة الرسوم المحلية تخص كازاخستان (KZ) فقط.",
        ]
    prior = reading["state"]
    state = prior if prior in {"classification", "unknown", "collision", "before_entry"} else "member_review"
    if state in {"classification", "unknown", "collision"}:
        why = [
            why[0] + " Confirm the full ten-digit tariff item as well.",
            why[1] + " أكّد أيضاً البند الجمركي الكامل المكوّن من عشر خانات.",
        ]
    elif state == "before_entry":
        why = [
            "This entry predates the agreement. " + why[0],
            "يسبق تاريخ الاستيراد سريان الاتفاقية. " + why[1],
        ]
    detail.update(
        state=state, member_hold=True, importing_member=member, next=why,
        shipment_scope="held", shipment_reason=why[0], shipment_comparison_basis="review",
        comparison_supported=False, calculation_supported=False, origin_test_supported=False,
        line_verified=False, rule_verified=False, staging_verified=False, shipment_screen=True,
        eligibility_determined=False, shipment_ordinary_pct=None, shipment_preference_pct=None,
        shipment_policy=national_data.digest(["member-hold.1", reading.get("shipment_policy"), member]),
    )
    return detail
