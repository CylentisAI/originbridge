"""Strict data models for UAE CEPA origin adjudication, Roll-Up, Knapsack sourcing, and verification."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel as PydanticModel, ConfigDict, Field, model_validator

from cepa.schedules import FX_TO_AED, calendar_day, convert_to_aed
from cepa.origins import COUNTRY_CODES, normalize_country


class BaseModel(PydanticModel):
    model_config = ConfigDict(allow_inf_nan=False, str_max_length=32000)


OriginStatus = Literal["ORIGINATING", "NON_ORIGINATING", "UNVERIFIED"]
OperationType = Literal[
    "unconfirmed",
    "substantial_manufacturing",
    "chemical_formulation_blending",
    "machining_assembly_testing",
    "extrusion_fabrication",
    "roasting_conching_processing",
    "simple_repackaging_labeling",
    "simple_dilution_mixing",
    "simple_sorting_washing",
    "simple_preservation_freezing_drying",
    "simple_assembly_disassembly",
    "simple_cutting_slicing_peeling",
    "simple_painting_polishing_ironing",
    "simple_slaughter_of_animals",
    "simple_combining_sets",
]


class SourceInput(BaseModel):
    """Only checked facts enter a calculation. JSON 'false' or 1 is not a checked box."""
    model_config = ConfigDict(strict=True, extra="forbid")


def _normalize_material(item: BomLine | SubBomLine):
    item.origin_country = normalize_country(item.origin_country)
    if not item.origin_country:
        item.origin_verified = False
    item.currency = item.currency.strip().upper()
    if item.currency not in FX_TO_AED:
        raise ValueError("Provide a supported currency or a confirmed AED amount.")
    if item.cost_foreign is not None:
        converted = convert_to_aed(item.cost_foreign, item.currency)
        if item.cost_aed not in (0, converted):
            raise ValueError("The entered AED amount disagrees with the original material value and rate.")
        item.cost_aed = converted
    return item


class SubBomLine(SourceInput):
    """Tier-2 input inside a UAE/partner intermediate sub-assembly (evaluates Chapter 3 Roll-Up/Absorption)."""
    sub_line_id: str
    description: str
    hs_code: str
    origin_country: str | None = None
    origin_verified: bool = False
    cost_aed: float = Field(default=0.0, ge=0.0, le=1e15)
    currency: str = "AED"
    cost_foreign: float | None = Field(default=None, ge=0.0, le=1e15)
    category: str = "general_industrial"
    swappable: bool = False

    @model_validator(mode="after")
    def _normalize_fx(self) -> "SubBomLine":
        return _normalize_material(self)


class MaterialObservation(SourceInput):
    """A reviewer has explicitly linked comparable properties to one input.

    Deliberately no inference from chemistry, the tariff number or document text.
    """

    line_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9._/-]+$")
    property: Literal["material_family", "grade", "specification", "lot"]
    value: str = Field(min_length=1, max_length=120, pattern=r"\S")


PageField = Literal["doc_issuer_name", "doc_issue_date", "doc_origin_country", "doc_consignee",
                    "doc_hs_code", "doc_net_weight_kg", "doc_value_aed", "doc_incoterm", "doc_expiry_date"]


class SupportingDoc(SourceInput):
    """Auxiliary export document (Invoice, Packing List, B/L, LC, CoO, Supplier Decl) for CAROTAR & UCP 600 audit."""
    doc_id: str
    doc_type: Literal[
        "packing_list",
        "commercial_invoice",
        "bill_of_lading",
        "letter_of_credit",
        "certificate_of_origin",
        "origin_declaration_self_cert",
        "supplier_declaration",
        "whatsapp_note",
        "supplier_email",
        "material_test_report",
    ]
    text: str
    referenced_line_ids: list[str] = Field(default_factory=list)
    observations: list[MaterialObservation] = Field(default_factory=list, max_length=40)
    doc_hs_code: str | None = None
    doc_value_aed: float | None = Field(default=None, ge=0, le=1e13)
    doc_net_weight_kg: float | None = Field(default=None, ge=0, le=1e12)
    doc_incoterm: str | None = None
    doc_consignee: str | None = None
    doc_expiry_date: str | None = None
    doc_issue_date: str | None = None
    shipped_on_board_date: str | None = None
    retroactive_endorsement: bool = False
    doc_issuer_name: str | None = None
    doc_issuer_country: str | None = None
    # A typed row is never represented as an original. An explicit draft blocks sealing.
    evidence_status: Literal["fields", "draft", "issued"] = "fields"
    doc_origin_country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    source_page: int | None = Field(default=None, ge=1, le=9999)
    field_pages: dict[PageField, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _page_numbers(self):
        if any(not 1 <= p <= 9999 or getattr(self, k) in (None, "") for k, p in self.field_pages.items()):
            raise ValueError("Cite a page between 1 and 9999 only for a supplied field.")
        return self


class BomLine(SourceInput):
    line_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9._/-]+$")
    description: str
    hs_code: str = Field(..., description="6-digit or 8-digit HS code")
    category: str = Field(
        default="general_industrial",
        description="Component family used for local supplier matching, e.g. 'cosmetic_packaging'",
    )
    origin_country: str | None = Field(
        default=None,
        description="ISO-2 country code (e.g. 'AE', 'IN', 'AU', 'CN', 'DE') or None if unverified",
    )
    supplier_name: str = ""
    cost_aed: float = Field(default=0.0, ge=0.0, le=1e15)
    currency: str = "AED"
    cost_foreign: float | None = Field(
        default=None,
        ge=0.0, le=1e15,
        description="Optional original invoice cost in foreign currency (auto-converted to AED via deterministic FX)",
    )
    origin_verified: bool = Field(
        default=False,
        description="Whether a Supplier Origin Declaration / CoO exists for originating claims",
    )
    is_indirect_material: bool = Field(
        default=False,
        description="True for Chapter 3 Indirect/Neutral Materials (tools, dies, energy, test jigs, catalysts).",
    )
    packaging_role: Literal["none", "retail", "transport"] = Field(
        default="none",
        description="Art. 3.8 / 3.10-3.12 packaging classification: 'retail' ignored for CTC (counted in RVC); 'transport' ignored completely.",
    )
    weight_kg: float | None = Field(
        default=None,
        ge=0.0, le=1e12,
        description="Optional component net weight in kg (enables Ch. 50-63 textile weight-based De Minimis).",
    )
    sub_bom: list[SubBomLine] = Field(
        default_factory=list, max_length=60,
        description="Optional Tier-2 sub-components of an intermediate material to evaluate Roll-Up / Absorption.",
    )
    custom_switch_premium_pct: float | None = Field(
        default=None, ge=0, le=1000,
        description="Optional line-specific verified supplier switch premium % for exact Knapsack optimization.",
    )
    source_reference: str = Field(
        default="BOM upload",
        description="Exact invoice / spreadsheet cell reference for provenance",
    )
    swappable: bool = Field(
        default=False,
        description="Explicit permission to explore a replacement. A quote still needs specification and quantity review.",
    )
    declaration_expiry_date: str | None = Field(
        default=None,
        description="Optional YYYY-MM-DD expiry date of Supplier Origin Declaration (for Drift & Expiry Guard)",
    )

    @model_validator(mode="after")
    def _normalize_fx(self) -> "BomLine":
        return _normalize_material(self)


class ProcessRecord(SourceInput):
    """Owner-reported production evidence for a specific product, classification and market."""

    scope_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    finding: Literal["not_caused_by_separation", "exception_documented", "separation_without_exception"]
    reference: str = Field(min_length=2, max_length=120)
    page: int = Field(ge=1, le=9999)

    @model_validator(mode="after")
    def _locatable(self):
        import unicodedata
        if (len(self.reference.strip()) < 2 or not any(x.isalnum() for x in self.reference)
                or any(unicodedata.category(c).startswith("C") for c in self.reference)):
            raise ValueError("Give a single readable record reference.")
        return self


class ShipmentInput(SourceInput):
    shipment_id: str = "SHIP-DXB-001"
    exporter_name: str
    exporter_zone: str = Field(
        default="JAFZA (Jebel Ali Free Zone)",
        description="UAE Mainland or Free Zone location",
    )
    destination_corridor: str = Field(
        default="UAE-IN",
        description="Active or signed UAE CEPA corridor code (e.g. UAE-IN, UAE-AU, UAE-KR, UAE-JO, UAE-MY)",
    )
    product_name: str
    product_hs_code: str = Field(..., description="HS family or full destination code (6 to 12 digits), e.g. '3304.99.90'")
    fob_value_aed: float = Field(..., ge=0.01, le=1e13)
    ex_works_value_aed: float | None = Field(
        default=None,
        ge=0.01, le=1e13,
        description="Optional Ex-Works price in AED (enables Ex-Works / Build-Up verification)",
    )
    direct_labor_aed: float = Field(default=0.0, ge=0.0)
    direct_overhead_aed: float = Field(default=0.0, ge=0.0)
    manufacturing_operation: OperationType = "unconfirmed"
    # Scenario data only. Transaction costs, VAT/GST, freight, HS classification,
    # FX and statutory relief need independent confirmation before any reliance.
    customs_value_aed: float | None = Field(default=None, ge=0.01, le=1e13)
    assumed_surcharge_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    au_profit_aed: float | None = Field(default=None, ge=0.0)
    au_other_export_costs_aed: float | None = Field(default=None, ge=0.0)
    material_weight_kg: float | None = Field(default=None, ge=1e-6, le=1e12)
    assessment_date: str | None = None
    expected_shipment_date: str | None = None
    # Omit absent additions so a confirmed existing shipment keeps its signed
    # snapshot. An actual change is included in the evidence and BOM digest.
    expected_import_date: str | None = Field(default=None, exclude_if=lambda v: v is None,
        description="Expected customs entry date at destination. If absent, use dispatch as a planning assumption.")
    process_record: ProcessRecord | None = Field(default=None, exclude_if=lambda v: v is None,
        description="Exporter check of the separation rule, tied to the production scope shown on the origin screen.")
    import_country: str | None = Field(default=None, exclude_if=lambda v: v is None, pattern="^[A-Z]{2}$",
        description="Destination member state. The EAEU statutory screen currently covers Kazakhstan only.")
    parts_heading: Literal["same_heading", "otherwise"] | None = Field(default=None, exclude_if=lambda v: v is None,
        description="Confirmed relationship of parts to finished goods, for rules that explicitly distinguish it.")
    post_delivery_days: int = Field(
        default=0, ge=0, le=180, strict=True,
        description="Calendar days to reserve between arrival of the inputs and shipment, for production and checks.",
    )
    sourcing_mode: Literal["directory", "exercise"] = "directory"
    scenario_kind: Literal["sample", "submitted", "what_if"] = "submitted"
    confirmed_final_manufacture_uae: bool | None = None
    annual_shipments: int = Field(default=1, ge=1, le=100000)
    has_trq_authorization: bool = Field(
        default=False,
        description="True only if importer holds an active DGFT TRQ Authorization for TRQ-gated HS lines",
    )
    incoterm: str = Field(default="FOB", description="Declared trade term, e.g. FOB, CIF, EXW")
    consignee_name: str = Field(default="", description="Declared buyer/consignee on export docs & LC")
    declared_origin_country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    declared_net_weight_kg: float | None = Field(default=None, ge=1e-6, le=1e12)
    third_country_transit: bool = Field(
        default=False,
        description="True if cargo transits/transships through a non-party third country (Art. 3.12 Direct Consignment).",
    )
    transit_country: str = Field(default="", description="Non-party transit country name or ISO code if transshipped")
    transit_under_customs_control: bool = Field(
        default=False,
        description="Must remain True (no customs clearance/alteration in transit country) to preserve CEPA origin.",
    )
    transit_non_manipulation_cert: bool = Field(
        default=False,
        description="True if Through Bill of Lading or Non-Manipulation Certificate covers third-country transit.",
    )
    third_party_invoicing_declared: bool = Field(
        default=False,
        description="True if Box 13 Third-Party Invoicing is declared on the CoO per Art. 3.15 / Art. 3.17.",
    )
    bom_lines: list[BomLine] = Field(default_factory=list, max_length=250)
    supporting_docs: list[SupportingDoc] = Field(default_factory=list, max_length=80)

    def import_day(self):
        from cepa.schedules import as_of_today
        day = self.expected_import_date or self.expected_shipment_date or self.assessment_date
        return calendar_day(day) if day else as_of_today()

    @model_validator(mode="after")
    def _validate_incoterms_hierarchy(self) -> "ShipmentInput":
        for country in (self.declared_origin_country, *(d.doc_origin_country for d in self.supporting_docs)):
            if country is not None and country not in COUNTRY_CODES:
                raise ValueError("Use a two-letter country code for the declared origin.")
        for value in (self.assessment_date, self.expected_shipment_date, self.expected_import_date):
            if value is not None:
                calendar_day(value)
        if self.import_country is not None and self.import_country not in COUNTRY_CODES:
            raise ValueError("Use a two-letter destination country code.")
        if sum(len(doc.observations) for doc in self.supporting_docs) > 200:
            raise ValueError("Too many observations. Compare up to 200 document fields at once.")
        ids = [b.line_id.casefold() for b in self.bom_lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each bill-of-materials line needs a unique ID.")
        if sum(len(b.sub_bom) for b in self.bom_lines) > 500:
            raise ValueError("Too many second-tier components.")
        for value in [self.fob_value_aed, self.direct_labor_aed, self.direct_overhead_aed,
                      self.au_profit_aed or 0, self.au_other_export_costs_aed or 0,
                      *(b.cost_aed for b in self.bom_lines), *(t.cost_aed for b in self.bom_lines for t in b.sub_bom)]:
            if value > 1e13:
                raise ValueError("Amount outside the supported range.")
        if self.ex_works_value_aed is not None and self.ex_works_value_aed > self.fob_value_aed:
            raise ValueError(
                f"Ex-Works value (AED {self.ex_works_value_aed:,.2f}) cannot exceed FOB value "
                f"(AED {self.fob_value_aed:,.2f}); FOB equals Ex-Works plus UAE inland haulage and port loading."
            )
        return self


class RuleCheckDetail(BaseModel):
    method: str
    passed: bool
    computed_pct: float | None = None
    required_pct: float | None = None
    margin_pct: float | None = None
    value_gap_aed: float | None = None
    citation: str
    explanation: str


class RollUpEvaluation(BaseModel):
    line_id: str
    description: str
    sub_assembly_value_aed: float
    sub_rvc_pct: float
    sub_required_pct: float
    rolled_up_originating: bool
    nom_absorbed_aed: float
    nom_passed_through_aed: float
    explanation: str


class ContradictionFlag(BaseModel):
    line_id: str
    claimed_origin: str
    conflicting_origin: str
    doc_id: str
    doc_type: str
    evidence_excerpt: str
    action_taken: str


class MissingFactQuestion(BaseModel):
    question_id: str
    line_id: str | None = None
    field: str
    question_en: str
    question_ar: str
    why_it_changes_decision: str
    impact_if_originating_pct: float | None = None


class SupplierMatch(BaseModel):
    supplier_id: str
    name: str
    country: str
    zone_or_city: str
    make_in_uae: bool
    categories: list[str]
    hs_prefixes: list[str]
    specialties: list[str]
    website: str
    source_note: str
    indicative_price_delta_pct: float = Field(
        ...,
        description="Estimated % change vs non-CEPA import cost (clearly labeled indicative until RFQ)",
    )
    estimated_lead_time_days: int
    moq_tier: str


class SwapAction(BaseModel):
    line_id: str
    description: str
    current_origin: str
    current_cost_aed: float
    target_origin: str
    recommended_suppliers: list[SupplierMatch]
    estimated_switch_cost_aed: float
    rvc_lift_pct: float | None
    rvc_lift_method: str


class CounterfactualSwapPlan(BaseModel):
    plan_id: str
    rank: int
    swaps: list[SwapAction]
    new_best_rvc_pct: float
    new_best_rvc_method: str
    required_rvc_pct: float
    passes_all_rules: bool
    passes_ctc_after_swap: bool
    duty_saved_per_shipment_aed: float
    estimated_switch_cost_aed: float
    net_savings_per_shipment_aed: float
    annualized_net_savings_aed: float
    economics: dict[str, Any] = Field(default_factory=dict)
    supports_make_in_uae: bool
    summary: str


class OriginVerdict(BaseModel):
    shipment_id: str
    corridor: str
    treaty_name: str
    treaty_citation: str
    coverage_tier: str = "SCHEDULE_SCREEN"
    scope: str = "Planning screen only. A qualified reviewer must confirm classification, origin, documents and rates."
    evidence: dict[str, Any] = Field(default_factory=dict)
    economics: dict[str, Any] = Field(default_factory=dict)
    screening_date: str = ""
    scenario_kind: str = "submitted"
    unresolved: list[str] = Field(default_factory=list)
    in_force_date: str = ""
    product_hs_code: str
    product_category_label: str
    status: Literal[
        "QUALIFIES",
        "HOLD_SCOPE",
        "HOLD_CLASSIFICATION",
        "HOLD_EVIDENCE",
        "DOES_NOT_QUALIFY",
        "BLOCKED_INSUFFICIENT_OPERATION",
        "HOLD_MISSING_ORIGIN_FACTS",
        "EXCLUDED_FROM_CEPA",
        "HOLD_TRQ_AUTH_REQUIRED",
        "BLOCKED_ORIGIN_CONTRADICTION",
        "HOLD_TREATY_NOT_IN_FORCE",
        "BLOCKED_DIRECT_CONSIGNMENT",
    ]
    headline: str
    plain_english_summary: str
    free_zone_eligible: bool | None
    free_zone_citation: str
    # Tariff math (8-digit aware!)
    tariff_treatment: str = "STANDARD_PREF"
    tariff_staging_label: str = ""
    mfn_duty_rate_pct: float | None = None
    surcharge_rate_pct: float | None = None
    effective_mfn_rate_pct: float | None = None
    cepa_preferential_rate_pct: float | None = None
    effective_cepa_rate_pct: float | None = None
    mfn_duty_aed: float | None = None
    cepa_duty_aed: float | None = None
    duty_at_stake_per_shipment_aed: float | None = None
    duty_at_stake_annual_aed: float | None = None
    tariff_source_note: str
    # Exact rule evaluations
    rule_logic: Literal["AND", "OR"]
    psr_rule_code: str
    ctc_required: str
    ctc_passed: bool = Field(description="Declared-input tariff shift arithmetic. See the effective check and evidence holds.")
    effective_ctc_passed: bool | None = Field(default=None, description="Shift after material-weight reconciliation. Older editions may omit it.")
    ctc_failed_lines: list[str]
    de_minimis_applied: bool
    de_minimis_pct_used: float | None
    de_minimis_limit_pct: float
    rvc_checks: list[RuleCheckDetail]
    best_rvc_method: str
    best_rvc_pct: float
    best_rvc_required_pct: float
    rvc_shortfall_pct: float
    rvc_shortfall_aed: float
    # Breakdown (including Neutral Elements & Roll-Up & Contradictions)
    originating_materials_aed: float
    bilateral_cumulation_aed: float
    non_originating_materials_aed: float
    unverified_materials_aed: float
    indirect_neutral_excluded_aed: float = 0.0
    rollup_evaluations: list[RollUpEvaluation] = Field(default_factory=list)
    contradictions: list[ContradictionFlag] = Field(default_factory=list)
    insufficient_operation_triggered: bool
    # Actionable outputs
    blocking_questions: list[MissingFactQuestion]
    swap_plans: list[CounterfactualSwapPlan]
    customs_filing_codes: dict[str, str]
    bom_sha256: str
    rulebook_sha256: str


class RfqDraft(BaseModel):
    draft_id: str
    status: Literal["HELD_FOR_HUMAN_APPROVAL", "APPROVED_UNSENT", "APPROVED_TEST_ONLY", "APPROVED_FOR_REQUEST"] = "HELD_FOR_HUMAN_APPROVAL"
    supplier_name: str
    supplier_country: str
    supplier_zone: str
    line_id: str
    component_description: str
    target_annual_volume_aed: float
    subject_en: str
    body_en: str
    subject_ar: str
    body_ar: str
    origin_declaration_clause: str
    bound_bom_sha256: str


class TraceStep(BaseModel):
    step: int
    stage: str
    actor: Literal["LLM_INTAKE", "DETERMINISTIC_ENGINE", "SUPPLIER_TOOL", "HUMAN_GATE", "CRYPTO_RECEIPT"]
    action: str
    outcome: str
    duration_ms: float
    estimated_cost_usd: float = 0.0
    details: dict[str, Any] = Field(default_factory=dict)
