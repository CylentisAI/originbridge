"""Bilateral cash flows on comparable consignments, in AED.

A transaction value is a separate input. A sales price changes that value
through one explicit, inspectable bridge. No duty rate is inferred here.
See docs/commerce.md for the sources and deliberately unsupported treatments.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator

from cepa.schedules import FX_TO_AED, calendar_day

D = Decimal
ZERO, CENT, HUNDRED, LIMIT = D(0), D("0.01"), D(100), D("10000000000000")


def decimal(value) -> Decimal:
    """Only finite, bounded-format decimal quantities. No JSON truthiness."""
    if isinstance(value, D) and value.is_finite():
        return value
    if (type(value) not in (int, float, str) or len(str(value)) > 30
            or isinstance(value, str) and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value)):
        raise ValueError("Use a decimal number without separators.")
    result = D(str(value))
    if not result.is_finite():
        raise ValueError("Use a finite decimal number.")
    return result


def cash(value) -> Decimal:
    return decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def public(data):
    """Use JSON numbers at the boundary only. Keep private calculations decimal."""
    if isinstance(data, Decimal):
        return float(data)
    if isinstance(data, dict):
        return {k: public(v) for k, v in data.items()}
    if isinstance(data, (tuple, list)):
        return [public(v) for v in data]
    return data


def digest(*data) -> str:
    encoded = json.dumps(public(data), separators=(",", ":"), sort_keys=True,
                         ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def read_model(kind, data):
    try:
        return kind.model_validate(data)
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_url=False)[0]
        location = ".".join(str(k) for k in issue["loc"] if re.fullmatch(r"[a-z0-9_]{1,40}", str(k)))
        why = issue["msg"].removeprefix("Value error, ")
        raise ValueError(f"Check {location or 'the calculation inputs'}. {why}") from None


Amount = Annotated[D, Field(ge=0, le=LIMIT, decimal_places=2), BeforeValidator(decimal)]
Change = Annotated[D, Field(ge=-LIMIT, le=LIMIT, decimal_places=2), BeforeValidator(decimal)]
Percent = Annotated[D, Field(ge=0, le=100, decimal_places=4), BeforeValidator(decimal)]
Rate = Annotated[D, Field(gt=0, le=100000, decimal_places=9), BeforeValidator(decimal)]
Place = Annotated[str, Field(max_length=90, pattern=r"^[\p{L}\p{M}\p{N} .,()،/'\-–]*$")]
Term = Literal["EXW", "FCA", "FAS", "FOB", "CPT", "CIP", "CFR", "CIF", "DAP", "DPU", "DDP"]
TERMS = ("EXW", "FCA", "FAS", "FOB", "CPT", "CIP", "CFR", "CIF", "DAP", "DPU", "DDP")
MODEL = "OriginBridge/commercial-1.0"
# These are quote identifiers, never rates. The remaining partner currencies
# are available even when no illustrative intake rate exists for them.
QUOTE_CURRENCIES = frozenset(FX_TO_AED) | {
    "AZN", "CDF", "CRC", "GEL", "ILS", "KHR", "MUR", "RSD", "UAH"
}
LOCAL_RULES = frozenset({"UAE-IN", "UAE-AU"})
ValueLink = Literal["net_export", "independent"]
TaxBase = Literal["excluded", "value_duty"]
PARTNER_FIELDS = {"value_link", "tax_basis", "tax_extra_before_aed", "tax_extra_after_aed"}


class Inputs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False,
                              str_strip_whitespace=True, str_max_length=200)


class Charges(Inputs):
    freight: Amount = ZERO
    insurance: Amount = ZERO
    export_clearance: Amount = ZERO
    import_clearance: Amount = ZERO
    delivery: Amount = ZERO
    unloading: Amount = ZERO


class Terms(Inputs):
    # One contract profile applies on both sides of the comparison.
    incoterm: Term | None = None
    place: Place = ""
    insurance_by: Literal["default", "seller", "buyer"] = "default"
    unloading_by_carrier: bool = False
    before: Charges = Field(default_factory=Charges)
    after: Charges = Field(default_factory=Charges)
    price_aed: Amount | None = None
    customs_aed: Amount | None = None
    basis: Literal["assumed", "reviewed", "unsupported"] = "assumed"
    valuation_reference: str = Field(default="", max_length=140)
    adjustments_aed: Change = ZERO
    # Explicit scenario assumptions outside the two established profiles.
    # No foreign valuation method, tax rule or freight inclusion is inferred.
    value_link: ValueLink | None = None
    tax_basis: TaxBase | None = None
    tax_extra_before_aed: Amount = ZERO
    tax_extra_after_aed: Amount = ZERO
    surcharge_pct: Percent = ZERO
    import_tax_pct: Percent | None = None
    recoverable_pct: Percent | None = None
    # The chosen quote is a delivered total for one entire comparable lot.
    source: str = Field(default="auto", min_length=1, max_length=340)
    replacement_total: Amount | None = None
    currency: str = "AED"
    fx_to_aed: Rate = D(1)
    supplier_once_aed: Amount = ZERO
    manufacturing_aed: Amount = ZERO
    certification_aed: Amount = ZERO
    seller_risk_aed: Amount = ZERO
    buyer_extra_aed: Amount = ZERO
    tooling_aed: Amount = ZERO
    setup_aed: Amount = ZERO
    seller_apr_pct: Percent = ZERO
    days_before: int = Field(default=0, ge=0, le=365)
    days_after: int = Field(default=0, ge=0, le=365)
    shipments: int = Field(default=1, ge=1, le=100000)
    floor_aed: Amount = ZERO
    minimum_margin_aed: Change = ZERO
    share_pct: Percent = D(50)
    discount_pct: Percent = ZERO
    discount_from: int = Field(default=1, ge=1, le=100000)
    price_change_aed: Change = ZERO
    strategy: Literal["hold", "recover", "share", "protect", "volume", "negotiated"] = "hold"
    valid_until: str | None = None
    assumptions_confirmed: bool = False

    @model_validator(mode="after")
    def consistency(self):
        if self.basis == "reviewed" and not self.valuation_reference:
            raise ValueError("Identify the valuation document or review reference.")
        if self.valid_until is not None:
            calendar_day(self.valid_until)
        if self.incoterm in ("CIF", "CIP") and self.insurance_by == "buyer":
            raise ValueError("CIF and CIP require seller-arranged cover.")
        if self.unloading_by_carrier and self.incoterm not in ("CPT", "CIP", "CFR", "CIF", "DAP", "DDP"):
            raise ValueError("Use included unloading only under a seller carriage contract.")
        if self.currency not in QUOTE_CURRENCIES or (self.currency == "AED" and self.fx_to_aed != 1):
            raise ValueError("Identify a supported quote currency. Use 1 for AED.")
        if self.currency != "AED" and "fx_to_aed" not in self.model_fields_set:
            raise ValueError("Supply the explicit AED rate for this quote currency.")
        if self.replacement_total is None and (self.currency != "AED" or self.supplier_once_aed):
            raise ValueError("Enter the total supplier quote before entering conversion or one-off costs.")
        if self.replacement_total is not None and not (
                self.supplier_once_aed < cash(self.replacement_total * self.fx_to_aed) <= LIMIT):
            raise ValueError("The delivered quote must leave a positive recurring price after one-off costs.")
        if self.recoverable_pct is not None and self.import_tax_pct is None:
            raise ValueError("Enter the import tax rate before the recoverable share.")
        if self.discount_pct >= 100:
            raise ValueError("A volume discount must leave a positive price.")
        if self.days_after * self.seller_apr_pct >= 36500:
            raise ValueError("Receivables financing cannot consume the entire invoice.")
        return self

    def valuation_issue(self, corridor):
        if corridor in LOCAL_RULES:
            if any(getattr(self, field) for field in PARTNER_FIELDS):
                return "unexpected_bridge"
            return None
        if self.value_link is None or not self.valuation_reference:
            return "value_link"
        if self.value_link == "independent" and self.customs_aed is not None and not (
                ZERO < self.customs_aed + self.adjustments_aed <= LIMIT):
            return "invalid_bases"
        if self.tax_basis == "excluded":
            if (self.import_tax_pct is not None or self.recoverable_pct is not None
                    or self.tax_extra_before_aed or self.tax_extra_after_aed):
                return "tax_basis"
        elif self.tax_basis != "value_duty" or self.import_tax_pct is None:
            return "tax_basis"
        return None


def responsibility(terms: Terms) -> dict:
    term = terms.incoterm
    if not term:
        return {}
    destination = term in ("DAP", "DPU", "DDP")
    seller_insures = (term in ("CIF", "CIP") or terms.insurance_by == "seller"
                      or destination and terms.insurance_by == "default")
    payer = lambda seller: "seller" if seller else "buyer"
    return {
        "export_clearance": payer(term != "EXW"),
        "freight": payer(destination or term in ("CIF", "CIP", "CFR", "CPT")),
        "insurance": payer(seller_insures),
        "import_clearance": payer(term == "DDP"),
        "delivery": payer(destination),
        "unloading": payer(term == "DPU" or terms.unloading_by_carrier),
        "duty": payer(term == "DDP"),
        "import_tax": payer(term == "DDP"),
        "risk_point": ("destination_unloaded" if term == "DPU" else "destination_ready" if destination
                       else "on_board" if term in ("FOB", "CIF", "CFR") else "alongside" if term == "FAS"
                       else "at_disposal" if term == "EXW" else "carrier"),
        "marine_only": term in ("FAS", "FOB", "CFR", "CIF"),
        "cover_required": term in ("CIF", "CIP"),
    }


@dataclass(frozen=True)
class Rates:
    """Unmodified base rates from the shared schedule assessment."""
    corridor: str
    comparison_pct: Decimal
    preference_pct: Decimal

    def __post_init__(self):
        if self.corridor not in LOCAL_RULES:
            from cepa.treaties import TREATIES
            if self.corridor not in TREATIES:
                raise ValueError("No assessed agreement for this destination.")
        if min(self.comparison_pct, self.preference_pct) < 0:
            raise ValueError("Review the ad valorem rates.")

    @classmethod
    def from_verdict(cls, verdict):
        econ = verdict.economics
        if not econ["available"] or not verdict.evidence.get("exact_tariff_line"):
            raise ValueError("Resolve the assessment evidence before modelling import charges.")
        return cls(verdict.corridor, decimal(econ["comparison_pct"]), decimal(econ["preference_pct"]))


def import_charges(value: D, rate_pct: D, surcharge_pct: D,
                   tax_pct: D | None, recovery_pct: D | None, transport_for_tax: D = ZERO) -> dict:
    """Reconcile the rounded total to economics.estimate, then split its components."""
    base = cash(value * rate_pct / HUNDRED)
    duty = cash(value * rate_pct * (1 + surcharge_pct / HUNDRED) / HUNDRED)
    taxable = value + duty + transport_for_tax
    tax = cash(taxable * tax_pct / HUNDRED) if tax_pct is not None else None
    credit = cash(tax * (recovery_pct or ZERO) / HUNDRED) if tax is not None else None
    return {"basic_aed": base, "surcharge_aed": duty - base, "duty_aed": duty,
            "tax_base_aed": taxable, "tax_aed": tax, "recoverable_aed": credit,
            "net_tax_aed": tax - credit if tax is not None else None}


@dataclass(frozen=True)
class Costs:
    """Supplier delta includes any one-off supplier charge on the first shipment."""
    supplier_aed: Decimal = ZERO
    supplier_once_aed: Decimal = ZERO


class Ledger:
    """Fixed anchors and a revaluation function shared by all price strategies."""

    def __init__(self, terms: Terms, rates: Rates, costs: Costs):
        if not terms.price_aed or not terms.customs_aed or not terms.incoterm:
            raise ValueError("Enter a price, Incoterm and independent customs value.")
        if terms.basis == "unsupported":
            raise ValueError("A specialist must resolve this valuation method.")
        if terms.import_tax_pct and terms.recoverable_pct is None:
            raise ValueError("Specify how much of the import tax may be recovered.")
        if rates.corridor != "UAE-IN" and terms.surcharge_pct:
            raise ValueError("This surcharge assumption applies only to India.")
        if issue := terms.valuation_issue(rates.corridor):
            raise ValueError(f"Check the destination's valuation assumptions ({issue}).")
        self.t, self.rates, self.costs = terms, rates, costs
        self.payers = responsibility(terms)
        self.ddp = terms.incoterm == "DDP"
        self.au = rates.corridor == "UAE-AU"
        self.partner = rates.corridor not in LOCAL_RULES
        self.independent = terms.value_link == "independent"
        self.c0 = self._route(terms.before, terms.tax_extra_before_aed)
        self.c1 = self._route(terms.after, terms.tax_extra_after_aed)
        self.original = self._side(terms.price_aed, terms.customs_aed, rates.comparison_pct, self.c0,
                                   terms.days_before, ZERO, ZERO)
        self.one_off = terms.tooling_aed + terms.setup_aed + costs.supplier_once_aed
        self.seller_extra = (terms.manufacturing_aed + terms.certification_aed + terms.seller_risk_aed
                             + costs.supplier_aed + terms.tooling_aed + terms.setup_aed)
        self.route_change = self.c1["fob_bridge"] - self.c0["fob_bridge"]
        self.import_transport = self.c1["ti"] - self.c0["ti"] if rates.corridor == "UAE-IN" else ZERO
        self.adjust = self.route_change + terms.adjustments_aed + self.import_transport
        # DDP assumes import duty and import tax are identified separately in
        # the all-in price. Invert the ad valorem gross-up before rounding.
        self.import_factor = 1 + (terms.import_tax_pct or ZERO) / HUNDRED
        self.gross_anchor = self._gross(terms.customs_aed, rates.comparison_pct, self.c0)

    def _route(self, charges: Charges, tax_extra: D) -> dict:
        amounts = charges.model_dump()
        seller = sum((v for k, v in amounts.items() if self.payers[k] == "seller"), ZERO)
        buyer = sum(amounts.values(), ZERO) - seller
        # Hold other domestic movement constant. EXW export clearance is external
        # to the invoice. Seller carriage after the export point is stripped.
        fob_bridge = charges.export_clearance - seller
        transport = charges.freight + charges.insurance
        return {"seller": seller, "buyer": buyer, "fob_bridge": fob_bridge,
                "ti": transport, "extra_tax_base": transport if self.au else tax_extra}

    def _gross(self, cv: D, rate: D, route: dict) -> D:
        if not self.ddp:
            return cv
        duty = cv * rate / HUNDRED * (1 + self.t.surcharge_pct / HUNDRED)
        return ((cv + duty) * self.import_factor
                + route["extra_tax_base"] * (self.import_factor - 1))

    def _side(self, price: D, cv: D, rate: D, route: dict, days: int,
              seller_extra: D, buyer_extra: D) -> dict:
        tax = import_charges(cv, rate, self.t.surcharge_pct, self.t.import_tax_pct,
                             self.t.recoverable_pct, route["extra_tax_base"])
        if self.partner and self.t.tax_basis == "excluded":
            tax["tax_base_aed"] = None
        import_net = tax["duty_aed"] + (tax["net_tax_aed"] or ZERO)
        finance = cash(price * self.t.seller_apr_pct * days / 36500)
        seller_cost = route["seller"] + seller_extra + finance + (import_net if self.ddp else ZERO)
        buyer_cost = route["buyer"] + buyer_extra + (ZERO if self.ddp else import_net)
        return {**tax, "price_aed": price, "customs_aed": cv, "basic_pct": rate,
                "seller_route_aed": route["seller"], "buyer_route_aed": route["buyer"],
                "finance_aed": finance, "seller_extra_aed": seller_extra, "buyer_extra_aed": buyer_extra,
                "seller_cost_aed": seller_cost, "buyer_cost_aed": buyer_cost,
                "buyer_landed_aed": price + buyer_cost,
                "buyer_cash_aed": price + buyer_cost + (ZERO if self.ddp else (tax["recoverable_aed"] or ZERO))}

    def customs(self, delta: D, *, preferred: bool = True) -> D:
        if self.independent:
            return self.t.customs_aed + self.t.adjustments_aed
        rate = self.rates.preference_pct if preferred else self.rates.comparison_pct
        gross = self.gross_anchor + delta + self.adjust
        if not self.ddp:
            return cash(gross)
        transport_tax = self.c1["extra_tax_base"] * (self.import_factor - 1)
        divisor = (1 + rate * (1 + self.t.surcharge_pct / HUNDRED) / HUNDRED) * self.import_factor
        return cash((gross - transport_tax) / divisor)

    def compare(self, delta: D, *, preferred: bool = True) -> dict:
        delta = cash(delta)
        t = self.t
        price = t.price_aed + delta
        cv = self.customs(delta, preferred=preferred)
        if not (0 < cv <= LIMIT and 0 < price <= LIMIT):
            raise ValueError("The revised price and customs basis must remain positive and within range.")
        rate = self.rates.preference_pct if preferred else self.rates.comparison_pct
        base = self.original
        new = self._side(price, cv, rate, self.c1, t.days_after, self.seller_extra, t.buyer_extra_aed)
        seller_spend = new["seller_cost_aed"] - base["seller_cost_aed"]
        buyer_spend = new["buyer_cost_aed"] - base["buyer_cost_aed"]
        exporter = delta - seller_spend
        importer = -delta - buyer_spend
        joint = exporter + importer
        gross = base["duty_aed"] - new["duty_aed"]
        tax_delta = ((base["net_tax_aed"] - new["net_tax_aed"])
                     if base["net_tax_aed"] is not None else None)
        same_cv = import_charges(cv, self.rates.comparison_pct, t.surcharge_pct, None, None)
        joint_check = (gross + (tax_delta or ZERO) - self.seller_extra - t.buyer_extra_aed
                       + base["finance_aed"] - new["finance_aed"]
                       + self.c0["buyer"] + self.c0["seller"] - self.c1["buyer"] - self.c1["seller"])
        if joint != joint_check:
            raise ArithmeticError("The bilateral and supply-chain ledgers do not reconcile.")
        export_change = cv - t.customs_aed - t.adjustments_aed - self.import_transport
        if self.independent:
            # An externally supplied assessed value does not determine the
            # producer's receipts. Isolate export value from gross DDP cash.
            export_change = delta + self.route_change
            if self.ddp:
                export_change += gross + (base["tax_aed"] or ZERO) - (new["tax_aed"] or ZERO)
        return {
            "before": base, "after": new, "price_change_aed": delta,
            "fob_change_aed": export_change,
            "customs_change_aed": cv - t.customs_aed,
            "supplier_extra_aed": self.costs.supplier_aed, "one_off_aed": self.one_off,
            "seller_cost_change_aed": seller_spend, "buyer_cost_change_aed": buyer_spend,
            "gross_aed": gross, "same_value_relief_aed": same_cv["duty_aed"] - new["duty_aed"],
            "net_tax_reduction_aed": tax_delta, "exporter_delta_aed": exporter,
            "importer_delta_aed": importer, "combined_delta_aed": joint,
            "buyer_floor_met": importer >= t.floor_aed, "margin_met": exporter >= t.minimum_margin_aed,
            "annual_exporter_aed": (exporter + self.one_off) * t.shipments - self.one_off,
            "annual_importer_aed": importer * t.shipments,
            "annual_combined_aed": (joint + self.one_off) * t.shipments - self.one_off,
            "annual_duty_aed": gross * t.shipments,
        }

    def _bounds(self) -> tuple[int, int]:
        """Range in fils allowed by the positive price and valuation domains."""
        from decimal import ROUND_CEILING, ROUND_FLOOR

        def change(value):
            return self._gross(value, self.rates.preference_pct, self.c1) - self.gross_anchor - self.adjust

        low = max(CENT - self.t.price_aed, change(CENT))
        high = min(LIMIT - self.t.price_aed, change(LIMIT))
        if self.independent:
            low, high = CENT - self.t.price_aed, LIMIT - self.t.price_aed
        return (int((low * 100).to_integral_value(rounding=ROUND_CEILING)),
                int((high * 100).to_integral_value(rounding=ROUND_FLOOR)))

    def price_limits(self) -> dict:
        """Solve on *invoice cents*, including the changed duty, tax and finance.

        The buyer's landed outlay never decreases when invoice price increases.
        The seller's side under DDP can have one-cent local reversals when duty,
        tax and finance round together. Bound and inspect the rounding interval.
        """
        low, high = self._bounds()
        t = self.t
        samples = {}

        def at(cents):
            if cents not in samples:
                samples[cents] = self.compare(D(cents) / 100)
            return samples[cents]

        def first_yes(predicate):
            left, right = low, high
            while left < right:
                mid = (left + right) // 2
                if predicate(at(mid)):
                    right = mid
                else:
                    left = mid + 1
            return left if low <= high and predicate(at(left)) else high + 1

        def reach(share: D):
            def meets(row):
                return row["exporter_delta_aed"] >= share * row["combined_delta_aed"]
            if not self.ddp or self.independent:
                first = first_yes(meets)
                return None if first > high else D(first) / 100
            # For a DDP quote the buyer's costs outside the invoice are fixed.
            # Before rounding the seller retains (1 + recoverable GST rate)
            # per AED of underlying customs value, less financing on the invoice.
            taxed = self.import_factor
            duty = self.rates.preference_pct * (1 + t.surcharge_pct / HUNDRED) / HUNDRED
            credit = (taxed - 1) * (t.recoverable_pct or ZERO) / HUNDRED
            slope = ((1 + credit) / ((1 + duty) * taxed)
                     - t.seller_apr_pct * t.days_after / 36500)
            slope = (1 - share) * slope + share
            if slope <= ZERO or high < low:
                return None
            # Conservative pairwise bound in fils: a cent of CV drift times
            # effective rates, one cent per rounded levy, credit and interest.
            radius = 2 + int((8 + 2 * duty) / slope)
            if radius > 1000:
                return None
            crossing = first_yes(meets)
            for i in range(max(low, crossing - radius), min(high, crossing) + 1):
                if meets(at(i)):
                    return D(i) / 100
            return None

        last = first_yes(lambda row: not row["buyer_floor_met"]) - 1
        ceiling = D(last) / 100 if last >= low else None
        return {
            "break_even_change_aed": reach(ZERO),
            "share_change_aed": reach(t.share_pct / HUNDRED),
            "buyer_ceiling_change_aed": ceiling,
        }
