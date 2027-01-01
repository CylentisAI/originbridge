"""Translate a dated, product-specific national reading into a shipment screen.

An origin test may exist without a usable price comparison. A pair of duty
rates cannot supply a missing product rule. Identifiers are never padded,
truncated or copied across markets. Only the shared engine decides on a bill.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from importlib import import_module

from cepa import national_data, origin_math, schedules
from cepa.treaties import TreatySpec, PsrRule
from cepa.material_locators import material_locators

SCREEN_EDITION = "partner-shipment-2"


@dataclass(frozen=True)
class Screen:
    treaty: TreatySpec
    psr: PsrRule
    line: schedules.TariffLine8 | None
    national: dict
    terms: dict | None
    policy: dict


@lru_cache(maxsize=1)
def policies():
    found = {}
    for area in ("east", "west", "atlantic"):
        module = "cepa.partner_" + area
        group = import_module(module).POLICIES
        if found.keys() & group.keys():
            raise ValueError("A destination cannot have two shipment policies.")
        found.update(group)
    if set(found) != set(national_data.SOURCES):
        raise ValueError("Every additional corridor needs a reviewed shipment policy.")
    for iso, item in found.items():
        if (item["country"] != ("KZ" if iso == "EAEU" else iso)
                or type(item["bilateral"]) is not bool or type(item["retail_shift_exempt"]) is not bool
                or item["retail_value"] not in {"count", "ignore", "review"}
                or item["transport"] not in {"count", "ignore", "review"}
                or item["indirect"] not in {"count", "ignore", "originating", "review"}
                or not item["sources"] or not all(x["label"] and x["url"].startswith(("https://", "http://"))
                                                 for x in item["sources"])):
            raise ValueError(f"Incomplete destination controls for {iso}")
        found[iso] = {**item, "material_locators": material_locators(iso, item)}
    return found


@lru_cache(maxsize=20)
def policy_digest(iso):
    # Training examples and display text never justify a live decision.
    from cepa.partner_projection import CONTROL, END, edition as projection_edition
    from cepa import alternative_routes, production_review
    edition = (SCREEN_EDITION, production_review.VERSION) if iso in production_review.SOURCES else SCREEN_EDITION
    if iso in alternative_routes.ROUTES:
        # The permission check uses the corridor rulebook before reading an
        # actual shipment. Pin the route registry here as well as the selected
        # alternative on each material trace.
        edition = (edition, alternative_routes.version(iso))
    return national_data.digest([edition, CONTROL, END, projection_edition(iso),
                                 national_data.shipment_pins(iso), {k: v for k, v in policies()[iso].items()
                                                  if k not in ("example", "hold")}])


def _rate(raw):
    if raw is None or isinstance(raw, bool):
        return None
    try:
        number = Decimal(str(raw))
    except InvalidOperation:
        return None
    return float(number) if number.is_finite() and number >= 0 else None


def _pair(r):
    """Prefer the partner's dated domestic data over a printed treaty base."""
    iso = r["country"]
    if iso in {"TR", "CD", "EAEU"} and r["state"] == "conditions":
        return None, None, "review"
    if plan := r.get("shipment_outlook"):
        if plan["comparison_pct"] is not None:
            return plan["comparison_pct"], plan["preference_pct"], "forecast"
        return None, None, "review"
    if iso == "VN":
        evidence = r.get("vietnam_shipment") or {}
        pair = evidence.get("pair")
        if (evidence.get("supported") and evidence.get("status") == "dated" and pair
                and r["state"] in {"unchecked", "rate_only"} and evidence["code"] == r["code"]
                and evidence["on"] == r["as_of"]):
            return _rate(pair["normal"]), _rate(pair["preference"]), "dated"
        return None, _rate(r["preference_pct"]), "review"
    if iso == "ID" and (report := r.get("indonesia_origin")) and report["supported"]:
        if pair := report["comparison"]:
            return _rate(pair["normal"]), _rate(pair["published"]), pair["basis"]
    pref = _rate(r["preference_pct"])
    if pref is None:
        return None, None, "review"
    ordinary = None
    if r.get("general_comparison_supported"):
        ordinary = _rate(r.get("general_pct"))
    elif iso == "NZ" and r["state"] == "comparison" and (nz := r.get("nz")):
        if nz["status"] == "snapshot" and nz["pair"]:
            ordinary = _rate(nz["pair"]["normal"])
    if ordinary is not None:
        return ordinary, pref, "dated"
    if iso in ("CL", "CR") and r["state"] == "comparison" and r.get("comparison_supported"):
        historic = _rate(r.get("base_pct"))
        if historic is not None:
            return historic, pref, "historical"
    return None, pref, "review"


def _declaration(r):
    # The observed eleven-digit declaration can identify a consensus
    # heading rule. It never identifies a treaty line or either duty.
    return (r["country"] == "JO" and r["state"] == "portal" and
            r.get("jo_shipment", {}).get("format") == "declaration" and
            r["jo_shipment"]["code"] == r["code"] and bool(r.get("line_sha256")))


def _terms(r):
    if r["country"] == "EAEU" and r["state"] == "conditions":
        from cepa.kazakhstan_origin import shipment_terms
        return shipment_terms(r)
    if r["country"] == "TR" and r["state"] == "conditions":
        return origin_math.turkish_materials(r)
    if r["country"] == "CD" and r["state"] == "conditions":
        from cepa.dr_congo import lower_ordinary_rule
        rule = lower_ordinary_rule(r)
        return origin_math._published_menu("CD", rule, r["version"]) if rule else None
    if _declaration(r):
        if outlook := r.get("shipment_outlook"):
            return outlook["origin_terms"]
        evidence = r["jo_shipment"]
        if evidence["origin_only"]:
            return origin_math.jordan_heading(evidence["rule"], r["version"])
        return None
    if (not r["exact"] or r.get("trace_required") or r["state"] in {
        "before_entry", "collision", "classification", "locator", "source_warning", "excluded",
        "withdrawn", "unknown", "quota", "quota_end", "conditions", "split", "pending", "portal"
    } or r.get("check_digit_confirmed") is False or not r.get("line_sha256")):
        return None
    if (outlook := r.get("shipment_outlook")) and outlook["origin_terms"]:
        return outlook["origin_terms"]
    if proof := r.get("indonesia_origin"):
        if not proof["supported"]:
            return None
        return dict(method="PE", exclusive_only=True, basis={}, key=proof["rule"], shift=None,
                    digits=None, tolerance=None, sources=proof["sources"], control=proof["origin_sha256"])
    if r["country"] == "VN" and r.get("vietnam", {}).get("origin", {}).get("mode") == "description_check":
        from cepa.vietnam_shipment import common_terms
        return common_terms(r)
    if r["country"] == "MU":
        from cepa.mauritius_origin import shipment_terms
        return shipment_terms(r)
    return origin_math.terms(r)


def classify(r):
    """Attach an independent coverage decision without changing the underlying rate result."""
    iso = r["country"]
    if iso not in national_data.SOURCES:
        active = bool(r["calculation_supported"])
        r["shipment_scope"] = ("full" if r.get("comparison_basis") == "dated" else
                               "forecast" if r.get("comparison_basis") == "forecast" else
                               "benchmark") if active else "held"
        r["shipment_reason"] = "" if active else r["next"][0]
        r["origin_test_supported"] = active
        return
    if iso == "ID" and r["exact"] and not r.get("collisions") and r.get("line_sha256"):
        from cepa.indonesia_origin import lookup
        r["indonesia_origin"] = lookup(r["code"], date.fromisoformat(r["as_of"]))
    terms = _terms(r)
    from cepa.production_review import applicable
    ordinary, preferred, comparison = _pair(r)
    if comparison == "review":
        from cepa.partner_projection import forward, qualification
        if outlook := forward(r, terms):
            r["shipment_outlook"] = outlook
            r["shipment_notice"] = list(qualification(outlook))
            terms = _terms(r)
            ordinary, preferred, comparison = _pair(r)
    if iso == "EAEU" and terms and r["state"] == "conditions" and not r.get("shipment_outlook"):
        from cepa.kazakhstan_origin import notice
        r["shipment_notice"] = list(notice(r["eaeu"]["issue"]))
    if iso == "CD" and terms and r["state"] == "conditions":
        from cepa.dr_congo import LOWER_ORDINARY_NOTICE
        r["shipment_notice"] = list(LOWER_ORDINARY_NOTICE)
    if iso == "TR" and terms:
        from cepa import turkiye
        if r["state"] == "conditions":
            r["shipment_notice"] = list(turkiye.forecast_note("tr_precision", r["as_of"]))
        if terms.get("manual_route"):
            previous = r.get("shipment_notice") or ("", "")
            r["shipment_notice"] = [(prefix + " " + note).strip()
                                    for prefix, note in zip(previous, turkiye.ALTERNATIVE_NOTE, strict=True)]
    if iso == "TR" and r.get("turkiye") and r.get("exact") and not r.get("collisions"):
        from cepa.import_surveillance import control
        if review := control(r["code"], date.fromisoformat(r["as_of"])):
            r["surveillance"] = review
            previous = r.get("shipment_notice") or (r["next"] if not terms else ("", ""))
            r["shipment_notice"] = [(prefix + " " + note).strip()
                                    for prefix, note in zip(previous, review["notice"], strict=True)]
    if applicable(r):
        extra = not terms and bool(_additional_production_route(r))
        if terms or extra:
            r.update(separation_review=True, additional_process_route=extra)
    supported = bool(terms and ordinary is not None and preferred is not None)
    scope = {"dated":"full", "forecast":"forecast", "historical":"benchmark"}[comparison] if supported else (
        "origin_only" if terms else "held")
    reason = r["next"][0]
    if scope == "full":
        reason = "Use the declared materials and customs value to test origin and conditional basic duty."
    elif scope == "benchmark":
        reason = "Historical ordinary rate only. Confirm the entry-date rate before relying on the difference."
    elif scope == "origin_only":
        reason = "The origin rule can be tested. Confirm the ordinary and preferential duty for the actual entry."
        if iso == "MU" and r["state"] == "normal_only":
            reason = r["next"][0]
        if iso == "JO":
            reason = "Check the Jordanian declaration item, applicable duty and GAFTA alternative before pricing."
    exclusive_only = bool(terms and terms.get("exclusive_only"))
    if exclusive_only:
        reason = ("The PE route requires verified originating materials and substantive production. "
                  "Other inputs require the applicable product-specific rule.") + (
                  "" if supported else " Confirm both rates at entry.")
    if r.get("shipment_notice"):
        reason = r["shipment_notice"][0] + (" " + reason if exclusive_only or iso == "JO" else "")
    r.update(shipment_scope=scope, exclusive_only=exclusive_only, shipment_reason=reason, origin_test_supported=bool(terms),
             calculation_supported=supported, shipment_comparison_basis=comparison if supported else "review",
             shipment_ordinary_pct=ordinary if supported else None,
             shipment_preference_pct=preferred if supported else None,
             shipment_policy=policy_digest(iso))
    if review := r.get("surveillance"):
        # Keep a document screen separate from tariff arithmetic. Only a
        # matching assessment needs rechecking when the instrument changes.
        r["shipment_policy"] = national_data.digest([r["shipment_policy"], review["edition"]])
    if terms and terms.get("manual_policy"):
        # Only the affected rule carries this extra restriction. Existing
        # permissions must not be reused after a material review change.
        r["shipment_policy"] = national_data.digest([r["shipment_policy"], terms["manual_policy"]])
    if supported:
        # Keep the original reader’s evidence category, including a TICA notice.
        r.setdefault("comparison_basis", comparison)


def _rule_text(terms):
    if terms.get("exclusive_only"):
        return "PE · production exclusively from originating materials"
    shift = terms.get("shift")
    options = terms.get("shift_options")
    if options:
        shift = "CTSH for same-heading parts or CTH for other parts"
    names = {"EXW": "EXW", "FOB": "FOB"}
    def content(values):
        return " / ".join(f"{v:g}% {names[k]}" for k, v in values.items() if v)
    def ceiling(cap):
        which = "all materials" if cap["materials"] == "all" else "non-originating materials"
        return f'{which} ≤ {cap["pct"]:g}% EXW'
    routes = []
    if primary := content(terms["basis"]):
        routes.append(terms["method"] + " " + primary)
    if shift and not any(terms.get(x) for x in ("combined", "cap_and_shift", "combined_cap")):
        routes.append(shift)
    if both := terms.get("combined"):
        routes.append(f'{shift} + {terms["method"]} {content(both)}')
    if cap := terms.get("cap"):
        routes.append((f"{shift} + " if terms.get("cap_and_shift") else "") + ceiling(cap))
    if other := terms.get("combined_cap"):
        routes.append(f"{shift} + {ceiling(other)}")
    if terms.get("same_heading_exw_pct"):
        return " or ".join(routes) + f" · check the separate {terms['same_heading_exw_pct']:g}% EXW same-heading limit"
    return " or ".join(routes)


def _rule(r, terms):
    if not terms:
        return PsrRule(r["code"], "Resolve the national item and product rule",
                       r.get("rule_note") or "Product rule needs review", "AND", "CHECK", 0, 0,
                       r.get("source_title", ""), r.get("rule_url") or r.get("source_url") or "", False)
    src = terms["sources"][0]
    title = src.get("title") or src.get("label") or terms["key"]
    bases = terms["basis"]
    return PsrRule(r["code"], r.get("label") or str(terms["key"]), _rule_text(terms),
                   "AND" if terms.get("cap_and_shift") else "OR",
                   "PARTS" if terms.get("shift_options") else terms.get("shift") or "NONE",
                   bases.get("FOB") or 0, bases.get("EXW") or 0,
                   f"{title} · {terms['key']}", src["url"], True)


def source_links(r, menu, policy):
    from cepa.market_sources import evidence
    links = []
    def include(kind, value):
        url = value.get("url")
        if url and not any(s["url"] == url for s in links):
            links.append({"kind": kind, "label": value.get("label") or value.get("title") or "Source", "url": url})
    for src in (menu or {}).get("sources", ()):
        include("rule", src)
    for src in policy["sources"]:
        include("chapter", src)
    if r.get("source_url"):
        include("schedule", {"label": r["source_title"], "url":r["source_url"]})
    for src in (r.get("shipment_outlook") or {}).get("sources", ()):
        include(src["kind"], src)
    for src in evidence(r):
        include(src["kind"], src)
    if jo := r.get("jo_shipment"):
        for src in jo["sources"]:
            include("national", src)
    if vn := r.get("vietnam"):
        for src in r.get("vietnam_shipment", {}).get("sources", []):
            include("implementation", src)
        general = vn["general"]
        for src in [vn["gazette"], vn["treaty"], general["treatment"]]:
            include("implementation", src)
        if chosen := general["selected"]:
            for src in [chosen["source"], *general["extensions"]]:
                include("implementation", src)
    return links


def _line(r, sources):
    if (not r["exact"] and not _declaration(r)) or r.get("collisions") or not r.get("line_sha256"):
        return None
    ordinary, pref, basis = _pair(r)
    active = r["calculation_supported"]
    if not active:
        ordinary = None
    status = r["state"]
    treatment = "REVIEW"
    if active:
        treatment = ("UNCHANGED" if ordinary == pref else
                     "ORDINARY_LOWER" if ordinary < pref else "REDUCED")
    kind = {"excluded": "EXCLUDED", "quota": "TRQ_REQUIRED", "before_entry":"OUTSIDE_SCHEDULE"}.get(
        status, treatment)
    period = r.get("period")
    label = f"{r['display_code']} · {r['as_of']}"
    if period is not None:
        label += f" · {period}"
    if pref is not None:
        label += f" · {pref:g}%"
    reason = None if active else r["shipment_reason"]
    note = dict(country=r["country"], code=r["display_code"], version=r["version"], as_of=r["as_of"],
                general_verified=active and basis == "dated", preference_checked=active and basis == "dated",
                comparison_pct=ordinary, preference_pct=pref, category="partner", issue=reason,
                sources=sources, forecast=basis == "forecast",
                through=(r.get("shipment_outlook") or {}).get("date"),
                warnings=[r["shipment_reason"]] if basis != "dated" else [],
                ordinary_lower=active and ordinary < pref,
                comparison_label="Forecast using last evidence" if basis=="forecast" else
                "Dated ordinary duty" if basis=="dated" else
                "Historical treaty base" if basis=="historical" else "No commercial comparison")
    return schedules.TariffLine8(r["corridor"], r["display_code"], ordinary, pref, kind, label,
        r["source_title"], r["source_url"], r["source_url"], str(r.get("category") or status),
        period, r.get("serial") or r.get("locator"), r.get("page"), (), r.get("base_pct"), note)


def _additional_production_route(r):
    """A production record can clear this condition only on an already checked line."""
    if r["country"] == "MU" and r["state"] in {"normal_only", "comparison", "rate_only"}:
        from cepa.mauritius_origin import shipment_terms
        return shipment_terms(r, check_process=True)


def _production_scope(shipment, r, menu):
    """Keep public tariff coverage independent from a private reporting decision."""
    from cepa import production_review
    if not r.get("separation_review"):
        return r, menu
    candidate = menu or _additional_production_route(r)
    if not candidate:
        return r, menu
    evidence = production_review.check(shipment, r, candidate)
    r = dict(r, process_check=evidence)
    menu = dict(candidate, manual_route="Check any process-specific alternative against the signed origin annex.")
    if evidence["required"]:
        r.update(shipment_reason=evidence["note"][0], shipment_scope="held", calculation_supported=False,
                 origin_test_supported=False,
                 shipment_ordinary_pct=None, shipment_preference_pct=None, shipment_comparison_basis="review")
    elif not r["origin_test_supported"]:
        # A process confirmation does not establish a price. Reuse only an
        # independently dated pair. Equality cases remain origin-only.
        normal, pref, basis = _pair(r)
        priced = normal is not None and pref is not None and basis == "dated"
        r.update(origin_test_supported=True, shipment_scope="full" if priced else "origin_only",
                 calculation_supported=priced, shipment_comparison_basis=basis if priced else "review",
                 shipment_ordinary_pct=normal if priced else None, shipment_preference_pct=pref if priced else None,
                 shipment_reason=evidence["note"][0])
    return r, menu


def screen(corridor: str, hs: str, on: date, *, value=None, shipment=None) -> Screen:
    from cepa import national, treaties
    r = national.reading(corridor, hs, on, value=value)
    iso = r["country"]
    if iso not in national_data.SOURCES:
        treaty, psr = treaties.lookup_psr(corridor, hs)
        return Screen(treaty, psr, schedules.lookup_tariff_8digit(corridor, hs, on), r, None, {})
    menu = _terms(r)
    if shipment is not None:
        r, menu = _production_scope(shipment, r, menu)
        if iso == "EAEU" and shipment.import_country != "KZ":
            from cepa.member_scope import withhold
            r, menu = withhold(r, shipment.import_country), None
    policy = policies()[iso]
    treaty = replace(treaties.ALL_CORRIDORS[corridor], partner_country=policy["country"],
        partner_name="Kazakhstan (EAEU)" if iso == "EAEU" else treaties.ALL_CORRIDORS[corridor].partner_name,
        in_force_date=r.get("entry") or "", chapter_citation=policy["origin"], cumulation_article=policy["cumulation"],
        insufficient_ops_article=policy["insufficient"], official_coo_form=policy["proof"],
        coverage_tier="SCHEDULE_SCREEN" if r["calculation_supported"] else
                      "ORIGIN_SCREEN" if menu else "NATIONAL_REVIEW")
    line = _line(r, source_links(r, menu, policy))
    return Screen(treaty, _rule(r, menu), line, r, menu, deepcopy(policy))
