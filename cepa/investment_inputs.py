"""Typed, editable planning assumptions attached to exact passport versions."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, model_validator

from cepa.commerce_ledger import (Amount, Change, D, Inputs, LOCAL_RULES, Percent, ValueLink,
                                  ZERO, cash, decimal, digest)
from cepa.models import OperationType, ShipmentInput
from cepa.origins import COUNTRY_CODES
from cepa.schedules import calendar_day, hs_digits
from cepa.treaties import TREATIES

MODEL = "OriginBridge/portfolio-1.0"
MAX_COMBINATIONS = 4096
MAX_PROJECTS = 32
ROUTES = ("existing_local", "new_local", "in_house", "contract", "shared", "redesign",
          "substitution", "international")
Route = Literal["existing_local", "new_local", "in_house", "contract", "shared", "redesign",
                "substitution", "international"]
Positive = Annotated[D, Field(gt=0, le=10**10, decimal_places=6), BeforeValidator(decimal)]
Hours = Annotated[D, Field(ge=0, le=10**10, decimal_places=6), BeforeValidator(decimal)]
ComponentKey = Annotated[str, Field(pattern=r"^[A-Z0-9_/-][A-Z0-9._/-]{0,51}$")]
Id = Annotated[str, Field(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9_-]+$")]
Unit = Literal["each", "kg", "m", "litre", "tonne", "m2", "set", "lot"]
Risk = Annotated[int, Field(ge=1, le=5)]
Attestation = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Controls(Inputs):
    budget_aed: Amount | None = None
    horizon_years: int | None = Field(default=None, ge=1, le=10)
    rate_pct: Percent | None = None
    max_risk: Risk | None = None
    max_payback_months: int | None = Field(default=None, ge=1, le=120)
    max_supplier_pct: Percent | None = None
    hours: Hours | None = None
    opex_limit_aed: Amount | None = None
    require_origin: bool = True
    renewals: bool = False
    permit_new_terms: bool = False
    manufacturing_only: bool = False


class Lot(Inputs):
    product: Id
    shipments: int = Field(ge=0, le=100000)
    capture_pct: Percent = ZERO
    buyer_floor_aed: Amount = ZERO
    price_aed: Amount | None = None
    customs_aed: Amount | None = None
    surcharge_pct: Percent = ZERO
    destination: str = Field(min_length=1, max_length=20)
    hs: str = Field(max_length=40)
    value_link: ValueLink | None = None
    valuation_reference: str = Field(default="", max_length=140)
    adjustments_aed: Change = ZERO
    # For a new market, these assumptions belong only to that destination.
    import_country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    parts_heading: Literal["same_heading", "otherwise"] | None = None
    market_fob_aed: Amount | None = None
    # Bound to the exact destination row and private passport in investment_market.
    market_classification: Attestation | None = None
    market_origins: Attestation | None = None
    historic_spend_aed: Amount | None = None
    spend_reference: str = Field(default="", max_length=140)
    recurring_aed: Amount = ZERO

    @model_validator(mode="after")
    def check_spend(self):
        if self.historic_spend_aed is not None and not self.spend_reference:
            raise ValueError("Identify the period and purchase record for historical expenditure.")
        return self


class Link(Inputs):
    line: Id
    key: ComponentKey | None = None
    quantity: Positive | None = None
    unit: Unit = "each"


class Project(Inputs):
    id: Id
    enabled: bool = False
    name: str = Field(min_length=1, max_length=72)
    route: Route
    key: ComponentKey
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    origin: Literal["unknown", "assumption", "documented"] = "unknown"
    reference: str = Field(default="", max_length=140)
    supplier: str = Field(default="", max_length=100)
    capex_aed: Amount | None = None
    fixed_aed: Amount | None = None
    unit_cost_aed: Positive | None = None
    capacity: Positive | None = None
    hours_per_unit: Hours | None = None
    lead_months: int | None = Field(default=None, ge=0, le=120)
    risk: Risk | None = None
    material_hs: str = Field(default="", max_length=16)
    operation: OperationType | None = None

    @model_validator(mode="after")
    def check(self):
        if self.country and self.country not in COUNTRY_CODES:
            raise ValueError("Use an ISO-2 manufacturing country.")
        if self.country and self.route in ("existing_local", "new_local", "in_house", "shared") and self.country != "AE":
            raise ValueError("A local manufacturing option must identify UAE production.")
        if self.route == "international" and self.country == "AE":
            raise ValueError("Choose a foreign source or a local route.")
        if self.origin == "documented" and not self.reference:
            raise ValueError("Identify the declaration for a documented origin assumption.")
        if self.material_hs and len(hs_digits(self.material_hs)) not in (6, 8):
            raise ValueError("Enter the revised material classification using six or eight digits.")
        if self.operation and self.route != "redesign":
            raise ValueError("Use product redesign to test a different final process.")
        return self

    def missing(self, control: Controls):
        fields = ["country", "capex_aed", "fixed_aed", "unit_cost_aed", "capacity", "lead_months", "risk"]
        if control.hours is not None:
            fields.append("hours_per_unit")
        gaps = [name for name in fields if getattr(self, name) is None]
        if self.origin == "unknown":
            gaps.append("origin")
        if self.route != "in_house" and not self.supplier:
            gaps.append("supplier")
        return gaps

    def producer(self):
        return "in_house" if self.route == "in_house" else self.supplier.strip()


class Plan(Inputs):
    controls: Controls = Field(default_factory=Controls)
    lots: list[Lot] = Field(max_length=250)
    links: list[Link] = Field(max_length=5000)
    projects: list[Project] = Field(default_factory=list, max_length=MAX_PROJECTS)

    @model_validator(mode="after")
    def unique(self):
        if (len({x.line for x in self.links}) != len(self.links)
                or len({x.product for x in self.lots}) != len(self.lots)
                or len({x.id for x in self.projects}) != len(self.projects)):
            raise ValueError("Use one row per passport, material and project ID.")
        return self


@dataclass
class Product:
    key: str
    passport: dict
    shipment: ShipmentInput
    lot: Lot
    demo: bool


def line_key(product: str, line: str) -> str:
    return "line_" + digest(product, line)[:24]


def portfolio_key(passports):
    return digest([(p.get("id"), p.get("version"), p.get("digest"), p.get("shipment"),
                    p.get("opportunity"), p.get("supply")) for p in sorted(passports, key=lambda p: p["id"])])


def _simulation(passport):
    from cepa.provenance import projected_product
    return projected_product(passport)


def _fixture(keys):
    """Deliberately synthetic choices, only for explicitly seeded demo passports.

    Figures are editable examples, never vendor facts or evidence of UAE capacity.
    """
    trial = [
        ("PET-50ML", "cell", "Dubai bottle cell", "in_house", "", 1380000, 170000, "5.45", 420000, 6, 3, "0.007"),
        ("PET-50ML", "contract", "Contract moulding", "contract", "Demo · Moulding studio",
         85000, 35000, "9.35", 260000, 2, 2, "0"),
        ("PET-50ML", "pool", "Shared PET line", "shared", "Demo · PET cooperative",
         540000, 80000, "7.10", 350000, 4, 3, "0.003"),
        ("PET-50ML", "local", "New bottle supplier", "new_local", "Demo · Local packaging",
         45000, 6000, "9.95", 480000, 1, 2, "0"),
        ("CARTON-50ML", "carton", "Carton cutting press", "in_house", "",
         240000, 20000, "1.15", 480000, 3, 3, "0.002"),
        ("CARTON-50ML", "print", "Local carton contract", "existing_local", "Demo · Carton studio",
         5000, 3000, "1.95", 250000, 1, 1, "0"),
    ]
    rows = []
    for key, short, name, route, supplier, capex, fixed, variable, capacity, lead, risk, hours in trial:
        if key in keys:
            rows.append(Project(
                id="demo_" + short, key=key, enabled=True, name=name, country="AE", route=route,
                supplier=supplier, origin="assumption", capex_aed=capex, fixed_aed=fixed, unit_cost_aed=variable,
                capacity=capacity, lead_months=lead, risk=risk, hours_per_unit=hours,
                reference="Synthetic workshop assumption · No supplier quotation",
            ))
    return rows


def _scoped(passports, day):
    # No implicit merge between a hypothetical workshop and genuine records.
    seen, output = set(), []
    for p in passports:
        if p.get("effective_on") and calendar_day(p["effective_on"]) > day:
            continue
        if p["id"] in seen:
            raise ValueError("Only the current version of each passport may enter the portfolio.")
        seen.add(p["id"])
        if p.get("shipment"):
            output.append(p)
    return output


def prepare(passports, day, saved):
    passports = _scoped(passports, day)
    if not passports:
        return [], None, "", False, False
    # All sample rows are visible only in an all-sample plan. A mixed session
    # never folds fictional purchases or capabilities into genuine decisions.
    all_demo = all(_simulation(p) for p in passports)
    if not all_demo:
        passports = [p for p in passports if not _simulation(p)]
    seeded = all_demo and all((p.get("opportunity") or {}).get("demo") is True for p in passports)
    identity = portfolio_key(passports)
    stale = bool(saved and (saved.get("basis_key") != identity or saved.get("model_id") != MODEL))
    if saved and not stale:
        from cepa.commerce_ledger import read_model
        return passports, read_model(Plan, saved["plan"]), identity, stale, all_demo

    lots, links, signatures = [], [], defaultdict(set)
    for p in passports:
        s = ShipmentInput.model_validate(p["shipment"])
        components = (p.get("opportunity") or {}).get("components") or {}
        price = s.fob_value_aed if s.incoterm == "FOB" else s.ex_works_value_aed if s.incoterm == "EXW" else None
        lots.append(Lot(
            product=p["id"], shipments=s.annual_shipments, destination=s.destination_corridor,
            hs=s.product_hs_code, price_aed=cash(price) if price else None,
            import_country=s.import_country, parts_heading=s.parts_heading,
            customs_aed=cash(s.customs_value_aed) if s.customs_value_aed else None,
            surcharge_pct=decimal(s.assumed_surcharge_pct).quantize(D("0.0001")),
            capture_pct=30 if seeded else 0,
        ))
        for item in s.bom_lines:
            if not item.swappable or item.is_indirect_material or item.packaging_role == "transport":
                continue
            info = components.get(item.line_id) or {}
            key = str(info.get("key") or "").upper()
            if not re.fullmatch(r"[A-Z0-9_/-][A-Z0-9._/-]{0,51}", key):
                key = None
            unit = info.get("unit") or "each"
            if unit not in ("each", "kg", "m", "litre", "tonne", "m2", "set", "lot"):
                unit, key = "each", None
            quantity = info.get("quantity") if key else None
            if quantity is not None:
                amount = decimal(quantity)
                # Higher-precision passport values must be reconciled, never
                # silently rounded into a financial capacity commitment.
                if not ZERO < amount <= 10**10 or amount != amount.quantize(D("0.000001")):
                    quantity = None
            if key:
                label = " ".join(str(info.get("label", "")).casefold().split())
                signatures[key].add((unit, hs_digits(item.hs_code)[:6], item.packaging_role, label))
            links.append(Link(line=line_key(p["id"], item.line_id), key=key, quantity=quantity, unit=unit))
    # A leading code or the same informal supplier description is insufficient
    # for pooling. Leave ambiguous specifications unlinked for explicit review.
    for link in links:
        if link.key and len(signatures[link.key]) != 1:
            link.key = None
    if len(links) > 5000:
        raise ValueError("A plan allows up to 5,000 swappable lines. Narrow the active manufacturing scope.")
    projects = _fixture({x.key for x in links}) if seeded and not stale else []
    ctrl = (Controls(budget_aed=4000000, horizon_years=5, rate_pct=10, max_risk=3,
                     max_payback_months=48, renewals=True, permit_new_terms=True)
            if projects else Controls())
    return passports, Plan(lots=lots, links=links, controls=ctrl, projects=projects), identity, stale, all_demo


def bind(passports, plan: Plan):
    """Check all associations against the server's current passport versions."""
    from cepa.national import destination_key
    lots = {x.product: x for x in plan.lots}
    if set(lots) != {p["id"] for p in passports}:
        raise ValueError("Product versions changed. Refresh the investment comparison.")
    links = {x.line: x for x in plan.links}
    specs = {}
    products, matches = {}, {}
    for p in passports:
        key = p["id"]
        s = ShipmentInput.model_validate(p["shipment"])
        lot = lots[key]
        if lot.destination not in TREATIES:
            raise ValueError("Choose an assessed import market.")
        code = destination_key(lot.destination, lot.hs)
        if lot.destination != s.destination_corridor:
            if lot.destination in LOCAL_RULES and len(code[0]) != 8:
                raise ValueError("A new market needs an exact eight-digit classification for India or Australia.")
            if not 7 <= len(code[0]) <= 12:
                raise ValueError("Enter the complete classification in the new destination's tariff.")
            source = destination_key(s.destination_corridor, s.product_hs_code)[0]
            if len(source) < 6 or code[0][:6] != source[:6]:
                raise ValueError("A new market must cover the same HS6 product. Review changed classifications "
                                 "in a separate passport before comparing demand.")
            if not lot.customs_aed or not lot.price_aed:
                raise ValueError("Provide a separate price and customs value for the new destination.")
            if s.incoterm not in {"FOB", "EXW"} and not lot.market_fob_aed:
                raise ValueError("Enter the independently calculated FOB value for this new destination.")
            if lot.destination == "UAE-EAEU" and lot.import_country != "KZ":
                raise ValueError("Confirm Kazakhstan as the importing member before testing this route.")
            if lot.import_country and lot.import_country != TREATIES[lot.destination].partner_country:
                raise ValueError("Confirm the country of import for the new destination.")
        elif code != destination_key(s.destination_corridor, s.product_hs_code):
            raise ValueError("Change the passport classification before testing that same market again.")
        elif (lot.market_fob_aed is not None or lot.market_origins or lot.market_classification
              or lot.import_country not in (None, s.import_country)
              or lot.parts_heading not in (None, s.parts_heading)):
            raise ValueError("Update the passport first to change existing market facts.")
        product = Product(key, p, s, lot, _simulation(p))
        products[key] = product
        for item in s.bom_lines:
            if not item.swappable or item.is_indirect_material or item.packaging_role == "transport":
                continue
            binding = line_key(key, item.line_id)
            if binding not in links:
                raise ValueError("A material link is missing. Refresh the current passports.")
            link = links[binding]
            if link.key:
                spec = (link.unit, hs_digits(item.hs_code)[:6], item.packaging_role)
                if specs.setdefault(link.key, spec) != spec:
                    raise ValueError("Do not pool incompatible units, HS subheadings or packaging functions.")
            matches[binding] = (product, item, link)
    if set(matches) != set(links):
        raise ValueError("Only explicitly swappable materials on the current passports may be modelled.")
    return products, matches


def observed(product: Product):
    """Latest owner-scoped documented outcomes only. Never reinterpret a forecast as spend."""
    seen = {}
    for result in product.passport.get("outcomes") or []:
        if not result.get("case_id") or result.get("demo") is not product.demo:
            continue
        # Passport snapshots list the newest edition first.
        seen.setdefault(result["case_id"], result)
    reconciled = [r for r in seen.values() if r.get("status") == "reconciled"]
    bills = [r["materials"] for r in seen.values() if r.get("closed") and r.get("book")
             and (r.get("materials") or {}).get("materials_aed") is not None]
    values = [cash(r["metrics"]["additional_uae_procurement_aed"]) for r in reconciled
              if (r.get("metrics") or {}).get("additional_uae_procurement_aed") is not None]
    return {"reconciled": len(reconciled), "uae_observations": len(values),
            "material_bills": len(bills),
            "material_spend_aed": sum((cash(b["materials_aed"]) for b in bills), ZERO) if bills else None,
            "documented_uae_change_aed": sum(values, ZERO) if values else None,
            "historic_spend_aed": product.lot.historic_spend_aed,
            "spend_reference": product.lot.spend_reference,
            **(product.passport.get("_purchases") or {"invoice_count": 0, "invoiced_aed": None})}
