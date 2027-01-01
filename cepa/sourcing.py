"""Common supplier policy for new cases, re-planning and read-only what-ifs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from cepa.duration_text import days_en
from cepa.economics import money
from cepa.models import ShipmentInput
from cepa.quotes import quote_date_issues, review_matches
from cepa.schedules import calendar_day
from cepa.suppliers import DIRECTORY_BY_ID, is_sample


@dataclass(frozen=True)
class SupplyWindow:
    today: date
    ship_by: date
    post_delivery_days: int

    @property
    def deliver_by(self):
        # Past dates hold the case. Even a year-one input must remain readable.
        return date.fromordinal(max(1, self.ship_by.toordinal()-self.post_delivery_days))

    @property
    def supply_days(self):
        return max(0, (self.deliver_by-self.today).days)

    def fields(self):
        return {"ship_by": self.ship_by.isoformat(), "deliver_by": self.deliver_by.isoformat(),
                "supply_days": self.supply_days, "post_delivery_days": self.post_delivery_days}


def dated_shipment(shipment: ShipmentInput, today: date, requested_days: int):
    if isinstance(requested_days, bool) or not isinstance(requested_days, int) or not 1 <= requested_days <= 180:
        raise ValueError("Use a lead-time budget of 1 to 180 days.")
    dates = [today + timedelta(days=requested_days)]
    if shipment.expected_shipment_date:
        dates.append(calendar_day(shipment.expected_shipment_date))
    for doc in shipment.supporting_docs:
        if doc.doc_type == "letter_of_credit" and doc.doc_expiry_date:
            try:
                dates.append(calendar_day(doc.doc_expiry_date))
            except ValueError:
                pass  # Invalid credit dates are held by the document checks.
    deadline = min(dates)
    window = SupplyWindow(today, deadline, shipment.post_delivery_days)
    return shipment.model_copy(update={"assessment_date": today.isoformat(),
                                       "expected_shipment_date": deadline.isoformat()}), window


def rank_candidates(swap, gross, available, *, attempted=(), quotes=(), on=None, through=None,
                    excluded=(), limit=None):
    """Real case planning skips attempted recipients. Explorations can reuse observed quotes.

    A known but unusable quote must not fall back to a favourable catalogue estimate.
    """
    recent = {q["supplier_id"]: q for q in quotes}
    rows = []
    for s in swap.recommended_suppliers:
        quoted = recent.get(s.supplier_id)
        extra = (swap.estimated_switch_cost_aed if s == swap.recommended_suppliers[0]
                 else money(swap.current_cost_aed * s.indicative_price_delta_pct / 100))
        days = s.estimated_lead_time_days
        why = []
        if s.supplier_id in attempted:
            why.append("Already considered")
        if s.supplier_id in excluded:
            why.append("Declined by exporter")
        if s.country != "AE":
            why.append("Partner origin needs a separate evidence review")
        elif s.supplier_id not in DIRECTORY_BY_ID and not is_sample(s.supplier_id):
            why.append("Cost assumption only. Identify a supplier first.")
        if quoted:
            days = quoted["lead_time_days"]
            price = quoted["quoted_price_aed"]
            extra = money(price - swap.current_cost_aed) if price is not None else None
            if (not review_matches(quoted, swap.line_id)
                    or not quoted.get("origin_declaration_valid_until")
                    or quote_date_issues(quoted, through, on)):
                why.append("Review quote evidence")
        if not days or not 1 <= days <= available:
            why.append(f"Outside {days_en(available)}" if days else "Missing lead time")
        joint = money(gross - extra) if extra is not None else None
        if limit is not None and extra is not None and extra > limit:
            why.append("Above exporter cost limit")
        if joint is None or joint <= 0:
            why.append("No combined benefit" if joint is not None else "Missing price")
        rows.append({**s.model_dump(), "estimated_extra_aed": extra, "estimated_joint_aed": joint,
                     "eligible": not why, "exclusions": why, "basis": "quote" if quoted else "estimate",
                     "lead_days": days})
    return sorted(rows, key=lambda x: (not x["eligible"], -(x["estimated_joint_aed"] or 0),
                                       x["lead_days"] or 0, x["supplier_id"]))
