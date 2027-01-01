"""Exact, capacity-constrained portfolios of whole product/material streams.

Each selected project can supply several matching products. Several projects
can change the same product. Reprice the *resulting* bill once per product and
tariff window. Keep the no-investment case in the comparison.
"""
from __future__ import annotations

from cepa.supply_lots import costs as lot_costs

from calendar import monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_CEILING
from itertools import product

from cepa.commerce_ledger import D, HUNDRED, LIMIT, LOCAL_RULES, ZERO, Costs, Ledger, Rates, Terms, cash, decimal
from cepa.commerce_screen import (ACTIVE, _lc, assessment, duty_context, effective_shift, evidence,
                                  hypothetical, price_anchor)
from cepa.economics import pricing_issue
from cepa.engine import evaluate_shipment
from cepa.investment_inputs import MAX_COMBINATIONS, Plan, bind, observed
from cepa.investment_market import market_check, reroute_inputs
from cepa.schedules import calendar_day, hs_digits, lookup_tariff, lookup_tariff_8digit
from cepa.treaties import TREATIES, lookup_psr


# Infeasible capital or capacity limits are real constraints. A missing
# rate, valuation assumption or product ruling means a route was unpriced.
_UNPRICED = frozenset({
    "schedule", "assessment", "value_link", "valuation", "surcharge_hold", "factory_scope", "market_match",
})


def month(day, n):
    year, m = divmod(day.month - 1 + n, 12)
    year, m = day.year + year, m + 1
    if year > 9999:
        raise ValueError("The timeline exceeds calendar range.")
    return date(year, m, min(day.day, monthrange(year, m)[1]))


def ratio(num, den):
    return cash(HUNDRED * num / den) if den else None


def supplier_key(name):
    return " ".join(name.casefold().split())


def concentration(purchases):
    """HHI for external procurement spend. Missing identities stay unresolved."""
    positive = {k: v for k, v in purchases.items() if v > 0}
    total = sum(positive.values(), ZERO)
    unidentified = positive.get("", ZERO)
    largest = max(positive, key=positive.get, default=None)
    return {
        "supplier_count": len(positive) - int("" in positive),
        "total_aed": total, "unknown_aed": unidentified,
        "largest": largest if not unidentified else None,
        "largest_pct": ratio(positive[largest], total) if largest and not unidentified else None,
        "hhi": cash(sum((v / total * 100) ** 2 for v in positive.values())) if total and not unidentified else None,
    }


def _windows(shipment, day, months):
    """Group contiguous identical pricing. No extrapolation past a held row."""
    windows = []
    partner = shipment.destination_corridor not in LOCAL_RULES
    lookup = lookup_tariff if partner else lookup_tariff_8digit
    for m in range(1, months + 1):
        at = month(day, m)
        line = lookup(shipment.destination_corridor, shipment.product_hs_code, at)
        note = line.import_note if line else {}
        issue = pricing_issue(line, shipment.assumed_surcharge_pct)
        # An old treaty base can illustrate a benchmark. New-market cash flows
        # require a dated pair or a forecast explicitly supplied by the reader.
        if partner and not issue:
            if note.get("ordinary_lower") or line.mfn_bcd_pct < line.preferential_pct:
                issue = "ordinary_lower"
            elif not (note.get("forecast") or note.get("general_verified") and note.get("preference_checked")):
                issue = "historical_only"
        pair = None if issue else (decimal(line.mfn_bcd_pct), decimal(line.preferential_pct))
        context = duty_context(shipment.destination_corridor[4:], note,
                               pair is not None, shipment.assumed_surcharge_pct)
        if partner and issue:
            context["import_duty"]["issue"] = issue
        if (windows and windows[-1]["pair"] == pair and windows[-1]["basis"] == context
                and windows[-1]["year"] == (line.year if line else None)):
            windows[-1]["through"] = m
        else:
            windows.append({"from": m, "through": m, "pair": pair, "year": line.year if line else None,
                            "basis": context})
    return windows


def _base(product, day, check):
    """Future production is a comparison to current, re-screened evidence."""
    raw, lot = product.shipment, product.lot
    target = raw.model_copy(update={
        "assessment_date": day.isoformat(), "expected_shipment_date": day.isoformat(),
        "expected_import_date": day.isoformat(),
        "annual_shipments": max(1, lot.shipments),
        "customs_value_aed": float(lot.customs_aed) if lot.customs_aed else None,
        "assumed_surcharge_pct": float(lot.surcharge_pct),
        "bom_lines": [b.model_copy(update={"swappable": False}) for b in raw.bom_lines],
    })
    if lot.destination != raw.destination_corridor:
        # A market reroute replaces, never adds to, this demand stream.
        # Reuse production evidence, never the prior destination's suffix.
        old = evaluate_shipment(target.model_copy(update={
            "customs_value_aed": raw.customs_value_aed, "assumed_surcharge_pct": raw.assumed_surcharge_pct,
        }))
        if old.status in ("BLOCKED_ORIGIN_CONTRADICTION", "HOLD_EVIDENCE"):
            # A destination change cannot erase a conflict in the source records.
            return target, old
        comparison = price_anchor(raw, raw.incoterm)
        if comparison is None:
            if not lot.market_fob_aed:
                raise ValueError("Provide the FOB price for the alternative market.")
            shift = lot.market_fob_aed - cash(raw.fob_value_aed)
        else:
            shift = lot.price_aed - comparison
        return hypothetical(reroute_inputs(target, check), {}, fob_change=shift, customs=lot.customs_aed,
                            reprice=False, corridor=lot.destination, hs=lot.hs,
                            import_country=lot.import_country, parts_heading=lot.parts_heading)
    return target, evaluate_shipment(target)


def _discount_factors(annual_pct, months):
    monthly = (1 + annual_pct / HUNDRED) ** (-D(1) / 12)
    factors = [ZERO]
    value = D(1)
    for _ in range(months):
        value *= monthly
        factors.append(factors[-1] + value)
    return factors


def _cashflow(cost, changes, months, discounts):
    """Upfront cash, month-end flows. Changes are annualised run rates.

    Keep the running balance in twelfths of an AED. Recurring decimal
    fractions would otherwise delay an exact whole-month break-even.
    """
    balance, run, pv = -cost * 12, ZERO, -cost
    previous = 0
    payback = 0 if cost == 0 else None
    rows = []
    for start in sorted({*changes, months + 1}):
        if start > months + 1:
            break
        through = start - 1
        if through > previous:
            flow = run * (through - previous)
            pv_cash = run * (discounts[through] - discounts[previous]) / 12
            if run > 0 and balance < 0 <= balance + flow:
                # Equivalent monthly throughput may be fractional. The first
                # whole month reaching zero is reported, never rounded down.
                payback = previous + int((-balance / run).to_integral_value(rounding=ROUND_CEILING))
            balance += flow
            if balance < 0:
                payback = None
            pv += pv_cash
            rows.append({"from": previous + 1, "through": through, "monthly_aed": cash(run / 12),
                         "cash_aed": cash(flow / 12), "discounted_aed": cash(pv_cash),
                         "closing_aed": cash(balance / 12)})
            previous = through
        run += changes.get(start, ZERO)
    return cash(pv), payback, rows


@dataclass
class Shock:
    volume: Decimal = D(1)
    capacity: Decimal = D(1)
    price: Decimal = D(1)
    no_uplift: bool = False
    no_preference: bool = False


class Portfolio:
    def __init__(self, passports, plan: Plan, day: date):
        self.plan, self.day = plan, day
        self.products, self.links = bind(passports, plan)
        self.projects = {project.id: project for project in plan.projects}
        self.checks = {key: market_check(p, day) for key, p in self.products.items()}
        self.base = {key: _base(p, day, self.checks[key]) for key, p in self.products.items()}
        self._surcharge_holds = {
            key for key, (_, verdict) in self.base.items() if evidence(verdict)["national"]["surcharge_hold"]
        }
        self.months = 12 * (plan.controls.horizon_years or 1)
        self.windows = {}
        schedules = {}
        for key, (s, _) in self.base.items():
            identity = (s.destination_corridor, s.product_hs_code, s.assumed_surcharge_pct)
            if identity not in schedules:
                schedules[identity] = [] if plan.controls.manufacturing_only else _windows(s, day, self.months)
            self.windows[key] = schedules[identity]
        self._cache = {}
        self._discounts = {}
        self._usage = {}
        self._options, self._gaps = self._choice_sets()
        # Exact count within normal plan sizes. For pathological input there
        # is no need to manufacture an unbounded integer for a refused search.
        self.count = 1
        for choices in self._options.values():
            self.count *= len(choices)
            if self.count > 10**15:
                self.count = None
                break

    def _choice_sets(self):
        linked = defaultdict(list)
        for key, (p, item, link) in self.links.items():
            if link.key and p.lot.shipments:
                linked[link.key].append(key)
        by_line = defaultdict(list)
        gaps = []
        for project in self.plan.projects:
            if not project.enabled:
                continue
            missing = project.missing(self.plan.controls)
            keys = linked[project.key]
            if not keys:
                missing.append("link")
            for key in keys:
                if not self.links[key][2].quantity:
                    missing.append("quantity")
            if missing:
                gaps.append({"project": project.id, "fields": sorted(set(missing))})
                continue
            for key in keys:
                by_line[key].append(project.id)
        return {k: [None, *sorted(v)] for k, v in sorted(by_line.items())}, gaps

    def inventory(self):
        """Describe all passport rows, including the ones held out of ranking."""
        cards, materials, shared, vendors = [], [], defaultdict(list), defaultdict(set)
        for key, p in self.products.items():
            s, v = self.base[key]
            current = p.shipment
            line_items = {}
            for item in current.bom_lines:
                line_items[item.line_id] = {"name": item.description[:160], "supplier": item.supplier_name[:100],
                                             "hs": item.hs_code, "origin": item.origin_country,
                                             "cost_aed": item.cost_aed, "swappable": item.swappable}
                for name, _ in lot_costs(p.passport, item):
                    if name.strip():
                        vendors[supplier_key(name)].add(key)
                if item.origin_country and item.origin_country != "AE":
                    signature = (hs_digits(item.hs_code)[:6], " ".join(item.description.casefold().split())[:160],
                                 item.packaging_role)
                    shared[signature].append({"product": key, "line": item.line_id})
            # Candidate codes are for exploration. An HS6 lead never enters a tariff pair.
            other = {"UAE-IN": "UAE-AU", "UAE-AU": "UAE-IN"}.get(p.lot.destination)
            alternative = None
            if other:
                _, rule = lookup_psr(other, hs_digits(s.product_hs_code)[:6])
                alternative = {"code": other, "rule": rule.rule_code, "url": rule.url,
                               "needs_classification": True}
            hints = []
            candidates = (p.passport.get("verdict") or {}).get("swap_plans", [])
            # A supplier lead evaluated for the old market cannot attest to
            # a preference under the trial market's rule.
            for choice in (candidates[:3] if p.lot.destination == current.destination_corridor else []):
                for swap in choice.get("swaps", []):
                    if swap.get("line_id") in line_items:
                        hints.append({
                            "line": swap["line_id"], "target": swap.get("target_origin"),
                            "premium_aed": swap.get("estimated_switch_cost_aed"),
                            "leads": [{"id": x.get("supplier_id"), "name": x.get("name")}
                                      for x in swap.get("recommended_suppliers", [])[:3]],
                        })
            cards.append({
                "id": key, "sku": p.passport.get("sku"), "name": p.passport.get("name") or s.product_name,
                "version": p.passport["version"], "effective_on": p.passport.get("effective_on"),
                "case_id": p.passport.get("case_id"), "market": current.destination_corridor,
                "hs": current.product_hs_code, "operation": s.manufacturing_operation, "incoterm": s.incoterm,
                "screen": assessment(v), "evidence": evidence(v), "materials": line_items,
                "other_market": alternative, "market_check": self.checks[key],
                "indicative_swaps": hints, "history": observed(p), "windows": self.windows[key],
                "cost_per_run_aed": sum((cash(item.cost_aed) for item in s.bom_lines), ZERO),
            })
        totals = defaultdict(lambda: {"quantity": ZERO, "amount": ZERO, "products": set(), "missing": 0})
        for binding, (p, item, link) in self.links.items():
            if link.key:
                summary = totals[link.key]
                summary["products"].add(p.key)
                summary["unit"] = link.unit
                if link.quantity is None and p.lot.shipments:
                    summary["missing"] += 1
                elif link.quantity:
                    summary["quantity"] += link.quantity * p.lot.shipments
                summary["amount"] += cash(item.cost_aed) * p.lot.shipments
            spec = ((p.passport.get("opportunity") or {}).get("components") or {}).get(item.line_id) or {}
            materials.append({"binding": binding, "product": p.key, "line": item.line_id,
                              "specification": {k: spec.get(k) for k in ("label", "key", "quantity", "unit")},
                              "description": item.description[:140], "hs": item.hs_code,
                              "country": item.origin_country, "cost_aed": item.cost_aed,
                              "supplier": item.supplier_name[:100]})
        return {
            "products": cards, "materials": materials,
            "destinations": list(TREATIES),
            "unmatched": sum(1 for _, _, link in self.links.values() if not link.key or not link.quantity),
            "components": [{"key": key, "unit": s["unit"], "products": sorted(s["products"]),
                            "units_year": s["quantity"] if not s["missing"] else None,
                            "annual_spend_aed": s["amount"], "missing": s["missing"]}
                           for key, s in sorted(totals.items())],
            "shared_imports": [{"hs6": k[0], "description": k[1], "matches": v}
                               for k, v in shared.items() if len({row["product"] for row in v}) > 1],
            "common_suppliers": [{"name": name, "products": sorted(items)}
                                 for name, items in vendors.items() if len(items) > 1],
            "excluded": self._gaps, "count": self.count,
        }

    def _change(self, key, assignment, shock):
        cache_key = (key, tuple(assignment), shock.price, shock.no_uplift, shock.no_preference)
        if cache_key not in self._cache:
            self._cache[cache_key] = self._evaluate_product(key, assignment, shock)
        return self._cache[cache_key]

    def _evaluate_product(self, key, assignment, shock):
        p = self.products[key]
        lot = p.lot
        s, original = self.base[key]
        manufacturing = self.plan.controls.manufacturing_only
        partner = lot.destination not in LOCAL_RULES
        changed, operations, purchase = {}, set(), defaultdict(Decimal)
        source_delta, local_shift, local_after = ZERO, ZERO, ZERO
        launch, renewals = 0, []
        if not manufacturing and s.incoterm not in ("FOB", "FCA", "FAS", "EXW", "CFR", "CIF", "CIP", "CPT", "DAP", "DPU", "DDP"):
            return "terms"
        if manufacturing and (lot.destination != p.shipment.destination_corridor or lot.buyer_floor_aed
                              or lot.capture_pct or lot.adjustments_aed):
            return "factory_scope"
        if not manufacturing and (not lot.customs_aed or not lot.price_aed):
            return "valuation"
        if (not manufacturing and price_anchor(s, s.incoterm) not in (None, lot.price_aed)
                or s.destination_corridor != lot.destination):
            return "valuation"
        if lot.destination != "UAE-IN" and lot.surcharge_pct:
            return "surcharge"
        if check := self.checks[key]:
            if not check["classification_token"]:
                return "assessment"
            if not check["ready"]:
                return "market_match"
        if not manufacturing and key in self._surcharge_holds:
            return "surcharge_hold"
        for binding, project_id in assignment:
            _, item, link = self.links[binding]
            route = self.projects[project_id]
            amount = cash(link.quantity * route.unit_cost_aed * shock.price)
            if not 0 < amount <= LIMIT:
                return "price"
            was = cash(item.cost_aed)
            source_delta += amount - was
            if route.country == "AE":
                local_after += amount
                local_shift += amount
            if item.origin_country == "AE":
                local_shift -= was
            for name, spend in lot_costs(p.passport, item):
                purchase[supplier_key(name)] -= cash(spend)
            if route.route != "in_house":
                purchase[supplier_key(route.producer())] += amount
            launch = max(launch, route.lead_months)
            if route.operation:
                operations.add(route.operation)
            changed[item.line_id] = item.model_copy(update={
                "origin_country": route.country, "origin_verified": True,
                "declaration_expiry_date": None, "sub_bom": [], "currency": "AED", "cost_foreign": None,
                "cost_aed": float(amount), "hs_code": route.material_hs or item.hs_code,
                "supplier_name": route.producer(), "source_reference": "Conditional portfolio alternative",
            })
        if launch >= self.months:
            return "timeline"
        if len(operations) > 1:
            return "process"
        redesign = next(iter(operations), None)
        # An identified operation defect can be tested by redesign. Unrelated
        # evidence holds and contradictions remain binding across the scenario.
        if original.status not in ACTIVE and not (redesign and original.status == "BLOCKED_INSUFFICIENT_OPERATION"):
            return "assessment"
        for item in s.bom_lines:
            if (item.line_id not in changed and item.origin_country in ("AE", TREATIES[lot.destination].partner_country)
                    and item.declaration_expiry_date):
                try:
                    if calendar_day(item.declaration_expiry_date) < month(self.day, self.months):
                        renewals.append(item.line_id)
                except ValueError:
                    return "renewals"
        if renewals and not self.plan.controls.renewals:
            return "renewals"
        revised, trial = hypothetical(s, changed, fob_change=ZERO, customs=lot.customs_aed,
                                      reprice=False, operation=redesign)
        if trial.status not in ACTIVE:
            return "assessment"
        previously = original.status == "QUALIFIES"
        qualifies = trial.status == "QUALIFIES"
        if previously and not qualifies:
            return "loss_of_origin"
        if not qualifies and self.plan.controls.require_origin:
            return "origin"
        credit = _lc(s)
        intervals, priced, obligations = [], {}, set()
        if lot.destination != p.shipment.destination_corridor:
            obligations.update(("buyer_terms", "new_proof"))
        if manufacturing:
            # No price, tax, duty or buyer-side projection enters this mode.
            # Preserve origin constraints on the current production scenario.
            intervals.append({
                "from": launch + 1, "through": self.months, "year": None,
                "basis": {"comparison_supported": False, "manufacturing_only": True},
                "before_pct": None, "after_pct": None, "duty_aed": None,
                "revenue_aed": ZERO, "exporter_aed": -source_delta - lot.recurring_aed,
                "importer_aed": None, "customs_aed": None,
                "rvc_pct": trial.best_rvc_pct if trial.rvc_checks else None,
                "method": trial.best_rvc_method,
                "required_pct": trial.best_rvc_required_pct if trial.rvc_checks else None,
            })
        else:
            active = [row for row in self.windows[key] if row["through"] > launch]
            if any(row["basis"]["surcharge_hold"] for row in active):
                return "surcharge_hold"
            if not active or any(row["pair"] is None for row in active):
                return "schedule"
            terms = Terms(incoterm=s.incoterm, price_aed=lot.price_aed, customs_aed=lot.customs_aed,
                          surcharge_pct=lot.surcharge_pct, manufacturing_aed=lot.recurring_aed,
                          value_link=lot.value_link, valuation_reference=lot.valuation_reference,
                          adjustments_aed=lot.adjustments_aed, tax_basis="excluded" if partner else None,
                          floor_aed=lot.buyer_floor_aed)
            if terms.valuation_issue(lot.destination):
                return "value_link"
        for interval in self.windows[key]:
            if interval["through"] <= launch:
                continue
            base, pref = interval["pair"]
            if shock.no_preference:
                pref = base
            old_rate = pref if previously else base
            new_rate = pref if qualifies else base
            pair = (old_rate, new_rate, interval["from"] if partner else None)
            if pair not in priced:
                ledger = Ledger(terms, Rates(lot.destination, old_rate, new_rate), Costs(source_delta))
                try:
                    face = ledger.compare(ZERO)
                except ValueError:
                    return "valuation"
                change = ZERO
                if qualifies and not previously:
                    # The buyer's concession is a stated share of the initial
                    # duty difference. Higher customs value feeds back into duty.
                    capture = ZERO if shock.no_uplift else lot.capture_pct
                    proportion = capture if s.incoterm != "DDP" else capture - HUNDRED
                    change = cash(face["same_value_relief_aed"] * proportion / HUNDRED)
                try:
                    entry = ledger.compare(change)
                    basis = s
                    if partner:
                        # Recheck the authority for the first active month of
                        # each distinct source/rate period, not the saved day.
                        first = month(self.day, max(launch + 1, interval["from"]))
                        basis = s.model_copy(update={"expected_import_date": first.isoformat()})
                        if evaluate_shipment(basis).status != original.status:
                            return "assessment"
                    if partner or change or entry["fob_change_aed"] or entry["customs_change_aed"]:
                        _, check = hypothetical(basis, changed, fob_change=entry["fob_change_aed"],
                                               customs=entry["after"]["customs_aed"],
                                               reprice=True, operation=redesign)
                    else:
                        check = trial
                except ValueError:
                    return "price"
                if check.status != trial.status:
                    return "origin_reprice"
                if not entry["buyer_floor_met"]:
                    return "buyer_floor"
                if credit is not None and entry["after"]["price_aed"] > credit:
                    obligations.add("credit")
                if change:
                    obligations.add("buyer_terms")
                if obligations and not self.plan.controls.permit_new_terms:
                    return "terms"
                priced[pair] = {"duty_aed": entry["gross_aed"], "revenue_aed": change,
                                "exporter_aed": entry["exporter_delta_aed"],
                                "importer_aed": entry["importer_delta_aed"],
                                "customs_aed": entry["after"]["customs_aed"],
                                "rvc_pct": check.best_rvc_pct if check.rvc_checks else None,
                                "method": check.best_rvc_method,
                                "required_pct": check.best_rvc_required_pct if check.rvc_checks else None}
            intervals.append({"from": max(interval["from"], launch + 1), "through": interval["through"],
                              "year": interval["year"], "basis": interval["basis"],
                              "before_pct": old_rate, "after_pct": new_rate,
                              **priced[pair]})
        return {
            "product": key, "launch": launch, "market": lot.destination, "hs": lot.hs,
            "rule": trial.psr_rule_code, "operation": revised.manufacturing_operation,
            "baseline_status": original.status, "status": trial.status, "ctc_passed": effective_shift(trial),
            "unlocked": qualifies and not previously and not shock.no_preference and not manufacturing,
            "renewals": renewals, "obligations": sorted(obligations), "lines": list(changed),
            "source_aed": source_delta, "uae_delta_aed": local_shift,
            "uae_aed": local_after, "purchases": dict(purchase), "intervals": intervals,
        }

    def _baseline_purchases(self, shock):
        if shock.volume not in self._usage:
            purchases = defaultdict(Decimal)
            for p in self.products.values():
                for b in p.shipment.bom_lines:
                    for name, spend in lot_costs(p.passport, b):
                        purchases[supplier_key(name)] += cash(spend) * p.lot.shipments * shock.volume
            self._usage[shock.volume] = dict(purchases)
        return self._usage[shock.volume]

    def _assess(self, assignments, ctrl, shock):
        # Fixed costs belong to the selected physical capability once, even
        # when demand from several products is assigned to it.
        choices = tuple(sorted({pid for _, pid in assignments}))
        routes = [self.projects[k] for k in choices]
        capital = sum((r.capex_aed for r in routes), ZERO)
        if capital > ctrl.budget_aed:
            return "budget"
        if any(r.risk > ctrl.max_risk for r in routes):
            return "risk"
        fixed = sum((r.fixed_aed for r in routes), ZERO)
        if ctrl.opex_limit_aed is not None and fixed > ctrl.opex_limit_aed:
            return "opex"
        use, variable, by_product = defaultdict(Decimal), defaultdict(Decimal), defaultdict(list)
        for binding, pid in assignments:
            p, _, link = self.links[binding]
            runs = p.lot.shipments * shock.volume
            use[pid] += link.quantity * runs
            variable[pid] += cash(link.quantity * self.projects[pid].unit_cost_aed * shock.price) * runs
            by_product[p.key].append((binding, pid))
        if any(use[r.id] > r.capacity * shock.capacity for r in routes):
            return "capacity"
        hours = (sum((use[r.id] * r.hours_per_unit for r in routes), ZERO)
                 if all(r.hours_per_unit is not None for r in routes) else None)
        if ctrl.hours is not None and (hours is None or hours > ctrl.hours):
            return "hours"
        full = max(r.lead_months for r in routes) + 1
        if full > self.months:
            return "timeline"
        factors = self._discounts[ctrl.rate_pct]
        # A delta map represents piecewise-constant month-end cash flows.
        adjustments = defaultdict(Decimal)
        fixed_pv, fixed_local = ZERO, ZERO
        for route in routes:
            adjustments[route.lead_months + 1] -= route.fixed_aed
            fixed_pv += route.fixed_aed * (factors[self.months] - factors[route.lead_months]) / 12
            if route.country == "AE":
                fixed_local += route.fixed_aed
        after = defaultdict(Decimal, self._baseline_purchases(shock))
        annual = defaultdict(Decimal)
        changed = []
        for key, replacements in by_product.items():
            impact = self._change(key, replacements, shock)
            if isinstance(impact, str):
                return impact
            quantity = self.products[key].lot.shipments * shock.volume
            for supplier, cost in impact["purchases"].items():
                after[supplier] += cost * quantity
            for segment in impact["intervals"]:
                run_rate = segment["exporter_aed"] * quantity
                adjustments[segment["from"]] += run_rate
                adjustments[segment["through"] + 1] -= run_rate
                if segment["from"] <= full <= segment["through"]:
                    for field in ("duty_aed", "revenue_aed", "exporter_aed", "importer_aed"):
                        if segment[field] is not None:
                            annual[field] += segment[field] * quantity
            for field in ("source_aed", "uae_delta_aed", "uae_aed"):
                annual[field] += impact[field] * quantity
            annual["shipments"] += quantity
            changed.append({k: v for k, v in impact.items() if k != "purchases"})
        concentration_after = concentration(after)
        if ctrl.max_supplier_pct is not None:
            total = concentration_after["total_aed"]
            if concentration_after["unknown_aed"] or (
                    total and max(after.values(), default=ZERO) * 100 > ctrl.max_supplier_pct * total):
                return "concentration"
        npv, payback, cash_flows = _cashflow(capital, adjustments, self.months, factors)
        if ctrl.max_payback_months is not None and (payback is None or payback > ctrl.max_payback_months):
            return "payback"
        benefit_pv = npv + capital + fixed_pv
        required_scale = (capital + fixed_pv) / benefit_pv if benefit_pv > ZERO else None
        annual_margin = annual["exporter_aed"] - fixed
        projects = [{
            "id": r.id, "name": r.name, "route": r.route, "key": r.key,
            "demand": use[r.id], "capacity": r.capacity * shock.capacity,
            "utilisation_pct": ratio(use[r.id], r.capacity * shock.capacity),
            "launch_month": r.lead_months + 1, "capex_aed": r.capex_aed,
            "fixed_aed": r.fixed_aed, "variable_aed": cash(variable[r.id]),
            "products": sorted({self.links[line][0].key for line, rid in assignments if rid == r.id}),
            "break_even_units": (cash(required_scale * use[r.id]) if required_scale is not None else None),
        } for r in routes]
        return {
            "projects": projects, "products": changed, "assignments": dict(assignments),
            "capital_aed": capital, "fixed_aed": fixed, "hours": hours, "npv_aed": npv,
            "manufacturing_only": ctrl.manufacturing_only,
            "annual_duty_aed": None if ctrl.manufacturing_only else cash(annual["duty_aed"]),
            "annual_revenue_aed": cash(annual["revenue_aed"]), "annual_exporter_aed": cash(annual_margin),
            "annual_buyer_aed": None if ctrl.manufacturing_only else cash(annual["importer_aed"]),
            "annual_combined_aed": None if ctrl.manufacturing_only else cash(annual_margin + annual["importer_aed"]),
            "annual_source_change_aed": cash(annual["source_aed"]),
            "annual_local_aed": cash(annual["uae_aed"] + fixed_local),
            "annual_local_change_aed": cash(annual["uae_delta_aed"] + fixed_local),
            "annual_variable_aed": sum((r["variable_aed"] for r in projects), ZERO),
            "annual_runs": annual["shipments"], "full_month": full,
            "full_date": month(self.day, full).isoformat(), "risk": max(r.risk for r in routes),
            "payback_months": payback, "cashflows": cash_flows,
            "break_even_pct": cash(required_scale * 100) if required_scale is not None else None,
            "break_even_shipments": (cash(annual["shipments"] * required_scale) if required_scale is not None else None),
            "concentration": concentration_after, "markets": sorted({p["market"] for p in changed}),
        }

    @staticmethod
    def _rank(result):
        return (-result["npv_aed"], result["capital_aed"], result["risk"],
                tuple(sorted(result["assignments"].items())))

    @staticmethod
    def _short(result):
        if not result:
            return None
        fields = ("npv_aed", "annual_exporter_aed", "annual_duty_aed", "annual_revenue_aed", "manufacturing_only",
                  "capital_aed", "payback_months", "full_month", "risk", "markets", "assignments")
        return {**{k: result[k] for k in fields}, "projects": [x["id"] for x in result["projects"]],
                "products": [x["product"] for x in result["products"]]}

    def optimise(self, ctrl=None, shock=None):
        ctrl = ctrl or self.plan.controls
        shock = shock or Shock()
        if ctrl.rate_pct not in self._discounts:
            self._discounts[ctrl.rate_pct] = _discount_factors(ctrl.rate_pct, self.months)
        failures = Counter()
        best, accepted, tested = [], 0, 0
        lines = list(self._options)
        for choices in product(*self._options.values()):
            selected = [(binding, pid) for binding, pid in zip(lines, choices) if pid is not None]
            tested += 1
            if not selected:
                continue  # This is the feasible no-investment benchmark (NPV 0).
            outcome = self._assess(selected, ctrl, shock)
            if isinstance(outcome, str):
                failures[outcome] += 1
                continue
            accepted += 1
            if outcome["npv_aed"] <= 0:
                failures["nonpositive"] += 1
            if len(best) < 5 or self._rank(outcome) < self._rank(best[-1]):
                best.append(outcome)
                best.sort(key=self._rank)
                best = best[:5]
        recommendation = best[0] if best and best[0]["npv_aed"] > 0 else None
        holds = sorted(_UNPRICED.intersection(failures))
        return {
            "evaluated": tested, "feasible_excluding_baseline": accepted,
            "pricing_holds": holds, "unpriced": bool(holds and not accepted),
            "status": "candidate" if recommendation else "keep_current",
            "recommended": recommendation, "failure_counts": dict(failures.most_common()),
            "alternatives": [self._short(row) for row in (best[1:] if recommendation else best)],
            "concentration_before": concentration(self._baseline_purchases(shock)),
        }

    def compare(self, *, sensitivities=True):
        ctrl = self.plan.controls
        missing = [key for key in ("budget_aed", "horizon_years", "rate_pct", "max_risk") if getattr(ctrl, key) is None]
        if missing or not self._options:
            return {"status": "needs_inputs", "missing": missing, "recommended": None}
        # Deliberate, explicit refusal. We never truncate a search and label
        # the remaining recommendation optimal.
        if self.count is None or self.count > MAX_COMBINATIONS:
            return {"status": "too_many", "limit": MAX_COMBINATIONS, "recommended": None}
        result = self.optimise()
        if not sensitivities:
            return result
        exercises = [
            ("budget", {"budget_aed": cash(ctrl.budget_aed * D("0.75"))}, Shock()),
            ("frequency", {}, Shock(volume=D("0.75"))),
            ("materials", {}, Shock(price=D("1.10"))),
            ("capacity", {}, Shock(capacity=D("0.75"))),
            ("discount", {"rate_pct": min(HUNDRED, ctrl.rate_pct + 3)}, Shock()),
            ("payback", {"max_payback_months": max(1, (ctrl.max_payback_months or self.months) - 12)}, Shock()),
            ("risk", {"max_risk": max(1, ctrl.max_risk - 1)}, Shock()),
            ("no_capture", {}, Shock(no_uplift=True)),
            ("no_preference", {}, Shock(no_preference=True)),
        ]
        tests = []
        for label, update, stress in exercises:
            if ctrl.manufacturing_only and label in {"no_capture", "no_preference"}:
                continue
            attempt = self.optimise(ctrl.model_copy(update=update), stress)
            winner = attempt["recommended"]
            tests.append({"key": label, "parameters": update, "best": self._short(winner),
                          "status": attempt["status"], "unpriced": attempt["unpriced"],
                          "npv_aed": winner["npv_aed"] if winner else None if attempt["unpriced"] else ZERO,
                          "main_constraint": next(iter(attempt["failure_counts"]), None)})
        result["sensitivities"] = tests
        return result
