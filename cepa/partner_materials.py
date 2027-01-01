"""Apply an exact destination product rule to a shipment's material lines.

The same arithmetic drives the private calculator, agent, reviewer, sourcing
search and passport monitoring. Only independent legal alternatives may pass.
Missing measurements never become zeros or a different price basis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_FLOOR

from cepa import origin_math, schedules
from cepa.economics import money
from cepa.models import BomLine, RuleCheckDetail, ShipmentInput

ZERO = Decimal(0)


def _amount(x):
    return Decimal(str(x))


def _decimal(x):
    return format(_amount(x), "f")


def _choice(menu, shipment):
    options = menu.get("shift_options")
    if not options or not shipment.parts_heading:
        return menu
    return origin_math._shift_menu(menu, shipment.parts_heading, None)


@dataclass
class Totals:
    originating: Decimal = ZERO
    bilateral: Decimal = ZERO
    non_originating: Decimal = ZERO
    excluded: Decimal = ZERO
    same_heading: Decimal = ZERO
    unknown: list[BomLine] = field(default_factory=list)
    failed: list[BomLine] = field(default_factory=list)
    bad_codes: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    assignments: list[dict] = field(default_factory=list)

    @property
    def materials(self):
        return self.originating + self.non_originating

    @property
    def failed_value(self):
        return sum((_amount(row.cost_aed) for row in self.failed), ZERO)


def _treatment(row, policy):
    if row.is_indirect_material:
        return policy["indirect"]
    if row.packaging_role == "transport":
        return policy["transport"]
    if row.packaging_role == "retail":
        return policy["retail_value"]
    return "count"


def _evidence_issue(row, valid_through):
    if not row.declaration_expiry_date:
        return None
    try:
        if schedules.calendar_day(row.declaration_expiry_date) >= valid_through:
            return None
        return "expired"
    except ValueError:
        return "unreadable"


def _compile(lines, contradicted, authority, menu, valid_through):
    totals = Totals()
    policy = authority.policy
    product = authority.national["code"]
    digits = menu.get("digits")
    allowed = authority.treaty.allowed_origin_countries
    for row in lines:
        cost = _amount(row.cost_aed)
        treatment = _treatment(row, policy)
        if row.is_indirect_material and row.packaging_role != "none":
            totals.issues.append(f"{row.line_id} cannot be both packaging and an indirect input.")
        if treatment == "review":
            totals.issues.append(f"Check the treatment of {row.line_id} under the cited materials provisions.")
        if treatment == "ignore":
            totals.ignored.append(row.line_id)
            totals.excluded += cost
            totals.assignments.append(dict(line=row.line_id, treatment="ignored", shift="disregarded"))
            continue
        if cost <= 0 or cost != cost.quantize(origin_math.CENT):
            totals.issues.append(f"{row.line_id} needs a positive AED amount to two decimal places.")
        direct = not row.is_indirect_material and row.packaging_role != "transport"
        hs = schedules.hs_digits(row.hs_code)
        exempt = row.packaging_role == "retail" and policy["retail_shift_exempt"]
        if exempt and policy.get("retail_shift_annex_only"):
            from cepa.market_sources import READERS
            field = READERS[authority.national["country"]][0]
            rule = authority.national.get(field, {}).get("psr") or {}
            exempt = rule.get("specific") is True
        if (direct or treatment == "count") and not schedules.known_component(hs):
            totals.bad_codes.append(row.line_id)
        same = bool(product and hs and product[:4] == hs[:4])
        if same and direct and not exempt:
            totals.same_heading += cost
        cc = row.origin_country or ""
        note = _evidence_issue(row, valid_through)
        reason = None
        if row.line_id in contradicted:
            reason = "conflict"
        elif row.sub_bom:
            reason = "intermediate_review"
        elif treatment == "originating":
            reason = "indirect"
        elif not cc:
            reason = "unverified"
        elif cc not in allowed:
            reason = "third_country"
        elif note:
            reason = note
        elif not row.origin_verified:
            reason = "unverified"
        else:
            reason = "domestic" if cc == "AE" else "cumulation"
        orig = reason in ("domestic", "cumulation", "indirect")
        if orig:
            totals.originating += cost
            if reason == "cumulation":
                totals.bilateral += cost
        else:
            totals.non_originating += cost
            if reason == "unverified":
                totals.unknown.append(row)
        shift = "unavailable"
        if orig or exempt:
            shift = "disregarded"
        elif digits:
            if not hs or hs[:digits] == product[:digits]:
                shift = "fails"
                totals.failed.append(row)
            else:
                shift = "changes"
        totals.assignments.append(dict(line=row.line_id, treatment=reason, shift=shift))
    return totals


def _measurements(shipment, menu, totals, basis, price):
    terms = dict(basis=basis, price_aed=_decimal(price), vnm_aed=_decimal(totals.non_originating),
                 edition=menu["control"])
    if menu.get("parts_heading"):
        terms["parts_heading"] = menu["parts_heading"]
    if (menu.get("cap") or {}).get("materials") == "all":
        terms["all_materials_aed"] = _decimal(totals.materials)
    exw = shipment.ex_works_value_aed
    requires_exw = menu.get("tolerance_basis") == "EXW"
    if menu.get("shift") and (not requires_exw or exw):
        if basis == "FOB" and requires_exw:
            terms["exw_aed"] = _decimal(exw)
        terms["failed_shift_aed"] = _decimal(totals.failed_value)
        if (menu.get("weight_tolerance_pct") and shipment.declared_net_weight_kg
                and totals.failed and all(row.weight_kg for row in totals.failed)):
            terms["good_g"] = _decimal(_amount(shipment.declared_net_weight_kg) * 1000)
            terms["failed_g"] = _decimal(sum(_amount(row.weight_kg) * 1000 for row in totals.failed))
    if menu.get("same_heading_exw_pct") and exw and (basis == "EXW" or "exw_aed" in terms):
        terms["same_heading_aed"] = _decimal(totals.same_heading)
    return terms


def _value_check(result, threshold, margin, citation, coupled=False, shift_pass=False):
    price = _amount(result["price_aed"])
    vnm = _amount(result["vnm_aed"])
    required = _amount(threshold)
    displayed = ((price - vnm) * 100 / price).quantize(Decimal("0.0001"), rounding=ROUND_FLOOR)
    name = "Ex-Works" if result["basis"] == "EXW" else "FOB"
    constraint = f" + {result['terms']['shift']}" if coupled else ""
    method = f"{name} {result['terms']['method']} Build-Down{constraint}"
    note = f"({price:,.2f} − {vnm:,.2f}) ÷ {price:,.2f} × 100. "
    if coupled:
        note += f"The lower threshold also requires {result['terms']['shift']} on this route."
    else:
        note += "This is a separate content route."
    return RuleCheckDetail(method=method, passed=bool(margin["within"] and (not coupled or shift_pass)),
                           computed_pct=float(displayed), required_pct=float(required),
                           margin_pct=float(displayed-required), value_gap_aed=margin["excess_aed"],
                           citation=citation, explanation=note)


def _routes(result, psr, totals):
    """Distinguish alternatives, paired conditions and headnote ceilings."""
    test = result["terms"]
    checks = []
    passed = []
    tolerance = result["tolerance"]
    weight = result["weight"]
    same = result["same_heading"]
    relief = result["relief"]
    cap = result["ceiling"]
    shift = bool(tolerance and tolerance["within"])
    via = "value"
    if not shift and weight and weight["within"]:
        shift, via = True, "weight"
    if same and not same["within"]:
        shift = False
    if relief and relief["state"] not in ("unused", "available"):
        shift = False
    if test.get("same_heading_exw_pct") and not same:
        shift = False
    if val := result["content"]:
        checks.append(_value_check(result, val["required_pct"], val, psr.citation))
        if val["within"]:
            passed.append("content")
    if combined := result["combined"]:
        checks.append(_value_check(result, combined["required_pct"], combined["content"], psr.citation, True, shift))
        if checks[-1].passed:
            passed.append("shift_and_content")
    if cap and cap["within"]:
        if test.get("cap_and_shift"):
            if shift:
                passed.append("shift_and_ceiling")
        else:
            passed.append("materials_ceiling")
    if parallel := result["parallel"]:
        if shift and parallel["both_within"] is True:
            passed.append("shift_and_alternate_ceiling")
    if shift and not (combined or parallel or test.get("cap_and_shift")):
        passed.append("shift")
    limit = used = divisor = None
    if tolerance:
        limit, divisor = tolerance["percentage"], tolerance["basis"]
        used = float(100 * totals.failed_value / _amount(tolerance["price_aed"]))
    if via == "weight":
        limit, divisor = weight["percentage"], "weight"
        used = float(100 * _amount(weight["failed_g"]) / _amount(weight["good_g"]))
    trace = {key: value for key, value in result.items()
             if key in {"basis","price_aed","exw_aed","content","tolerance","weight","combined","cap_test",
                        "ceiling","parallel","relief","same_heading"} and value is not None}
    trace.update(shift_met=shift if tolerance else None, shift_basis=divisor, routes_met=passed)
    return checks, trace, (shift, used, limit or 0, divisor)


def _exclusive_inputs(lines, policy, totals):
    """A separate production route. A zero VNM number alone never proves it."""
    if not policy.get("exclusive") or totals.issues or totals.bad_codes:
        return False
    relevant = 0
    for row, entry in zip(lines, totals.assignments, strict=True):
        if row.packaging_role == "transport":
            continue
        if row.packaging_role == "retail" and policy.get("retail_exclusive_exempt"):
            continue
        if row.is_indirect_material and entry["treatment"] in {"ignored", "indirect"}:
            continue
        if entry["treatment"] not in {"domestic", "cumulation"}:
            return False
        if row.packaging_role == "none" and not row.is_indirect_material:
            relevant += 1
    return relevant > 0


def calculate(shipment: ShipmentInput, lines, contradicted, authority):
    """Return the common engine result plus a reproducible source-bound trace."""
    menu = _choice(authority.terms or {}, shipment)
    valid_on = max(shipment.import_day(), schedules.calendar_day(shipment.assessment_date)
                   if shipment.assessment_date else schedules.as_of_today())
    totals = _compile(lines, contradicted, authority, menu, valid_on)
    validation = None
    if menu and authority.national.get("separation_review"):
        # Also guard detached recalculations (drift, supplier and reviewer trials).
        from cepa.production_review import check
        validation = check(shipment, authority.national, menu)
        if validation["required"]:
            totals.issues.append(validation["note"][0])
    exw, fob = shipment.ex_works_value_aed, shipment.fob_value_aed
    # Excluding an input from origin arithmetic does not lower its invoice
    # price. Check production inputs once at their top-level acquisition
    # values. Transport packaging is outside the factory-gate reconciliation.
    production = sum((_amount(row.cost_aed) for row in lines if row.packaging_role != "transport"), ZERO)
    floor = max(production, totals.materials)
    short = exw is not None and floor > _amount(exw)
    if authority.national["country"] == "RS" and exw is not None and not short:
        manufacturing = _amount(shipment.direct_labor_aed) + _amount(shipment.direct_overhead_aed)
        if production + manufacturing > _amount(exw):
            totals.issues.append("Reconcile the Serbian ex-works price with materials, labour and overhead. "
                                 "Remove duplicated costs and include other production costs under Article 3.4.")
    observations, checks, passing, shifts = [], [], [], []
    missing = []
    exclusive = bool(menu and not contradicted and not short
                     and shipment.confirmed_final_manufacture_uae is True
                     and shipment.manufacturing_operation == "substantial_manufacturing"
                     and _exclusive_inputs(lines, authority.policy, totals))
    if exclusive:
        passing.append("PE:exclusive")
    if menu.get("shift_options") and not shipment.parts_heading:
        missing.append("Confirm whether parts and finished goods share the same four-digit heading.")
    ceiling = menu.get("same_heading_exw_pct")
    if ceiling and not exw:
        totals.issues.append("Supply the ex-works price for the same-heading limit.")
    elif ceiling and totals.same_heading * 100 > _amount(exw) * _amount(ceiling):
        # This proviso concerns the value of all materials sharing the
        # finished heading. A separate content pass cannot displace it.
        totals.issues.append(f"Same-heading inputs exceed {ceiling:g}% of ex-works value. "
                             "Review the materials limit and any process exception before relying on origin.")
    if menu.get("shift") and menu.get("tolerance_basis") == "EXW" and not exw:
        missing.append("Supply the ex-works price to evaluate the tariff-shift tolerance.")
    for basis in menu.get("basis", {}):
        price = fob if basis == "FOB" else exw
        if price is None:
            missing.append("Supply the ex-works price to evaluate this product rule.")
            continue
        if (not menu["basis"].get(basis) and not menu.get("cap") and
                (not menu.get("shift") or (menu.get("tolerance_basis") == "EXW" and not exw))):
            continue
        args = _measurements(shipment, menu, totals, basis, price)
        try:
            result = origin_math._evaluate(authority.national, args, authority.terms)
        except ValueError as error:
            totals.issues.append(str(error))
            continue
        additional, trace, shift = _routes(result, authority.psr, totals)
        checks.extend(additional)
        observations.append(trace)
        shifts.append(shift)
        passing.extend(f"{basis}:{route}" for route in trace["routes_met"])
        if (trace.get("relief") or {}).get("state") == "review":
            missing.append("Confirm which material ceiling applies before relying on this tolerance.")
    if not passing and menu.get("manual_route"):
        missing.append(menu["manual_route"])
    if not passing and missing:
        totals.issues.extend(missing)
    if menu.get("exclusive_only") and not exclusive and not totals.unknown:
        totals.issues.append("This origin route requires documented originating inputs throughout. "
                             "Check the product-specific rule for any non-originating materials.")
    if menu and not observations and not totals.issues and not exclusive and not menu.get("exclusive_only"):
        totals.issues.append("Confirm the price basis and product-specific rule.")
    if menu.get("weight_tolerance_pct") and totals.failed and not passing and not any(t.get("weight") for t in observations):
        totals.issues.append("Supply the net weight of the finished good and each non-shifting input to test the weight route.")
    shift, used, limit, divisor = max(shifts, key=lambda x: (x[0], x[1] is not None), default=(False, None, 0, None))
    structural = not (totals.bad_codes or totals.issues or short or contradicted or totals.unknown)
    best = max(checks, key=lambda c: (c.passed, c.margin_pct >= 0 and " + " not in c.method,
                                      " + " not in c.method if not c.passed else True, c.margin_pct),
               default=RuleCheckDetail(method="No content test", passed=False, computed_pct=0,
                                       required_pct=0, margin_pct=0, citation=authority.psr.citation,
                                       explanation="Only the stated transformation or materials limit applies."))
    gap = max(0, -best.margin_pct)
    evidence = dict(assignments=totals.assignments, measurements=observations, routes_met=passing,
                    exclusive=authority.policy.get("exclusive") if menu else None,
                    exclusive_met=exclusive and structural,
                    omitted_routes=list(dict.fromkeys(missing)), shift=menu.get("shift"),
                    parts=menu.get("parts_heading"), shift_basis=divisor,
                    rule_key=menu.get("key"), edition=menu.get("control"),
                    policy_sha256=authority.national.get("shipment_policy"),
                    method=menu.get("method"), materials_aed=money(totals.materials),
                    valuation_floor_aed=money(floor),
                    failed_shift_aed=money(totals.failed_value) if menu.get("shift") else None,
                    review=list(dict.fromkeys(totals.issues)))
    if menu.get("manual_route_ar") and menu["manual_route"] in missing and not passing:
        evidence["manual_review"] = [menu["manual_route"], menu["manual_route_ar"]]
    if validation:
        # The calculation grant can identify the declaration and its page.
        # It never receives the filename or a transferable approval token.
        evidence["process_check"] = {k: v for k, v in validation.items() if k != "scope_sha256"}
    return dict(
        orig_aed=money(totals.originating), bilateral_aed=money(totals.bilateral),
        nom_aed=money(totals.non_originating),
        unverified_aed=money(sum((_amount(r.cost_aed) for r in totals.unknown), ZERO)),
        indirect_excluded_aed=money(totals.excluded), rollup_evals=[], unverified_lines=totals.unknown,
        ctc_failed_lines=totals.failed, ctc_passed=bool(shift and not totals.bad_codes),
        de_minimis_applied=bool(shift and totals.failed and structural), de_minimis_used=used,
        de_minimis_limit=limit, weight_control=None, weight_model=None, import_view=None,
        unidentified=totals.bad_codes, nom_exceeds_fob=floor > _amount(fob),
        rvc_checks=checks, best_rvc=best, rvc_any_passed=any(c.passed for c in checks),
        valuation_gap=float(floor) if short else None,
        psr_passed=bool(authority.psr.supported and passing and structural),
        shortfall_pct=gap, shortfall_aed=best.value_gap_aed or 0,
        partner=evidence,
    )
