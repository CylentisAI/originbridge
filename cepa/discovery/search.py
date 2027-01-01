"""One component research policy for agent, private desk, WhatsApp and MCP."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache
import re

from cepa.discovery.contracts import EVIDENCE_AGE, EMIRATES, LOCATIONS, MARKETS, identity, normalize
from cepa.discovery.index import Book, Claim, _digest, _names, _publisher, current
from cepa.discovery.geography import ambiguous_place
from cepa.discovery.parts import ambiguous_exclusion, ambiguities, compatible, qualities, request_context, request_parts, split_parts
from cepa.discovery.screening import legal_key
from cepa.schedules import as_of_today
from cepa.suppliers import SUPPLIER_CATALOG

POLICY = "component-screen-3"
SOURCE_PRIORITY = {"lei": 4, "government": 5, "certifier": 4, "trade_body": 3, "company": 2, "directory": 1}
CHECKS = ("business_identity", "factory_site", "exact_specification", "capacity_moq", "quote_and_delivery",
          "product_compliance", "origin_documents", "sanctions_and_ownership", "permission_to_contact")
SAFETY = {"origin_confirmed": False, "supplier_approved": False, "contacted": False,
          "order_placed": False, "quote_received": False}


@dataclass(frozen=True)
class Need:
    component: str
    hs: str = ""
    corridor: str = ""
    location: str = ""
    line: str = ""
    manufacturer_only: bool = False
    excluded: tuple[str, ...] = ()
    exclude_names: tuple[str, ...] = ()
    extra_specs: str = ""
    focus: int | None = None

    def __post_init__(self):
        if (not isinstance(self.component, str) or not self.component.strip() or len(self.component) > 640
                or not isinstance(self.extra_specs, str) or len(self.extra_specs) > 150
                or re.search(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", self.component + self.extra_specs)):
            raise ValueError("Describe one component or bill line in up to 640 characters.")
        if self.focus is not None and (type(self.focus) is not int or not 0 <= self.focus <= 11):
            raise ValueError("Choose one component from the current line.")
        if self.location and self.location not in LOCATIONS and self.location not in MARKETS and self.location not in EMIRATES:
            raise ValueError("Choose a supplier location in the UAE or one of the 20 corridors.")
        if self.corridor and self.corridor not in MARKETS:
            raise ValueError("Unknown shipment corridor.")
        if type(self.manufacturer_only) is not bool:
            raise ValueError("Manufacturer filter must be a boolean.")
        if self.hs and not re.fullmatch(r"[0-9]{4}(?:[0-9]{2}){0,4}", self.hs):
            raise ValueError("Use a 4, 6, 8, 10 or 12 digit component HS code.")

    def fields(self):
        return {"component": self.component, "line": self.line, "component_hs": self.hs,
                "shipment_corridor": self.corridor, "location": self.location,
                "specification": self.extra_specs, "manufacturer_only": self.manufacturer_only, "focus": self.focus}


def hs_code(value):
    if not isinstance(value, str) or len(value) > 30 or not re.fullmatch(r"[0-9٠-٩۰-۹.\s]*", value):
        raise ValueError("Use the component HS digits only.")
    return re.sub(r"[.\s]", "", normalize(value))


def territory(code):
    if code in EMIRATES:
        return frozenset({"AE"})
    return frozenset((code,)) if code in LOCATIONS else frozenset(MARKETS[code] if code else LOCATIONS)


def _scope(country, corridor):
    if country == "AE":
        return "uae"
    if not corridor:
        return "overseas"
    return "shipment_partner" if country in MARKETS[corridor] else "other_market"


def _hs_evidence(hs, codes):
    if not hs or not codes:
        return "unknown"
    if hs in codes:
        return "same_code"
    if any(c.startswith(hs) or hs.startswith(c) for c in codes):
        return "related_code"
    if hs[:4] in {c[:4] for c in codes}:
        return "heading_only"
    return "different_heading"


def independent(sources):
    # A distributor's two pages or two replicas of a list count once.
    # Different company URLs are still self-reports. An industry list
    # can corroborate but cannot verify company statements independently.
    domains, hashes, publishers, accepted = set(), set(), set(), []
    for src in sorted(sources, key=lambda s: (-SOURCE_PRIORITY[s.kind], s.id)):
        host = _publisher(src.domain)
        publisher = identity(src.publisher) if src.publisher else host
        if src.kind == "company":
            publisher = "self"
        if (not {publisher, host}.isdisjoint(publishers | domains) or src.sha256 in hashes
                or src.kind == "directory"):
            continue
        accepted.append(src.id)
        publishers.add(publisher)
        domains.add(host)
        hashes.add(src.sha256)
    return accepted


def evidence(book, record, on):
    src = book.sources[record.source]
    # Keep the exact collection URL paired with the captured page hash. The
    # reviewed entity identifier is a separate human-readable record link.
    direct = {}
    if src.id == "east:wd-" + record.country and src.domain == "query.wikidata.org":
        item = re.fullmatch(r"(Q[1-9][0-9]{0,11}) · headquarters P159 · product P1056", record.locator)
        if item:
            direct["record_url"] = "https://www.wikidata.org/wiki/" + item[1]
    return {"source_id": src.id, "url": src.url, **direct, "title": src.title, "kind": src.kind,
            "publisher": src.publisher or src.domain, "locator": record.locator, "checked": src.checked,
            "published": record.published or src.published, "sha256": src.sha256, "role": record.role,
            "refresh_failed": src.id in book.refresh.get("failed_sources", []),
            "freshness": record.freshness(src, on), "status": record.status, "scope": record.scope,
            "valid_from": record.valid_from, "expires": min(filter(None, (src.expires, record.expires)), default=None),
            "registration": record.registration, "reference": record.reference, "standard": record.standard,
            "entity_status": record.entity_status, "lei_status": record.lei_status,
            "listed_as": record.name, "codes": record.hs[:12]}


def _specificity(matched):
    # When coverage ties, prefer the specific form or operating mechanism
    # over a generic object in the requested material. Missing specifications
    # remain visible regardless of the sort order.
    functional = {"airless", "lotion", "sprayer", "screwtop", "fliptop", "premachined",
                  "threaded", "solenoid", "butterfly", "instrument", "assembly", "subassembly"}
    return sum(w in functional or w.startswith(("thread:", "neck:", "finish:")) for w in matched)


def _choose(book, claim: Claim, want, on, code):
    row = claim.row
    src = book.sources[row.source]
    check = qualities(want, claim.part)
    status = row.freshness(src, on)
    hs = _hs_evidence(code, row.hs)
    issues = []
    if status != "current":
        issues.append(status)
    if row.scope != "product":
        issues.append("sector_only")
    if check["conflicts"]:
        issues.append("specification_conflict")
    if (len(want.tokens) > 1 and len(check["matched"]) == 1 and not check["conflicts"]
            and (src.kind == "directory" or len(claim.part.tokens) > 1)):
        issues.append("family_only")
    if (want.head in {"valve", "valve_body", "valve_casting", "pipe", "flange", "fitting"}
            and any(k == "dn" for k, _ in want.sizes) and not any(k == "dn" for k, _ in claim.part.sizes)
            and any(k in {"mm", "diameter"} for k, _ in claim.part.sizes)):
        issues.append("different_size_basis")
    if hs == "different_heading":
        issues.append("different_heading")
    rating = (not issues, status == "current", row.scope == "product", not check["conflicts"],
              -len(check["unconfirmed"]), len(check["matched"]), _specificity(check["matched"]), hs == "same_code",
              row.role == "manufacturer", SOURCE_PRIORITY[src.kind], src.checked, src.id, claim.label)
    return rating, claim, check, issues, hs


def _best_part(book, choices, want, idx):
    choices.sort(key=lambda option: option[0], reverse=True)
    _, hit, terms, issues, hs = choices[0]
    positive = [x for x in choices if not x[3]]
    corroborating = independent(book.sources[x[1].row.source] for x in positive)
    # Two mentions of the family do not prove the same technical specification.
    precise = independent(book.sources[x[1].row.source] for x in positive if not x[2]["unconfirmed"])
    proof = [hit.row]
    extras = []
    # Show independent support for the specific terms ahead of a generic family listing.
    for _, claim, _, _, _ in sorted(positive, key=lambda item: bool(item[2]["unconfirmed"])):
        if claim.row.source != hit.row.source and claim.row.source in corroborating:
            proof.append(claim.row)
            extras.append({"source_id": claim.row.source, "product": claim.label})
            break
    return {"part": idx, "key": want.head, "product": hit.label, "source_id": hit.row.source,
            "role": hit.row.role, "reference": hit.row.reference, "supplied_with": None, "status": "hold" if issues else "partial" if terms["unconfirmed"] else "stated",
            "reason": issues, "component_hs": hs, "additional_sources": extras,
            "corroborated_family": len(corroborating) >= 2, "corroborated_terms": len(precise) >= 2,
            **terms}, proof


def _identity(book, firm, on, relevant=()):
    status = []
    for row in firm.rows:
        src = book.sources[row.source]
        if row.status == "inactive" or row.entity_status == "INACTIVE":
            return "inactive", row
        if row.freshness(src, on) == "current":
            if src.kind == "government" and row.status == "active":
                status.append((4, "registry_active", row))
            elif src.kind == "lei" and row.entity_status == "ACTIVE" and row.lei_status == "ISSUED":
                status.append((3.5, "lei_active", row))
            elif src.kind == "government":
                status.append((3, "government_listing", row))
            elif src.kind in {"trade_body", "certifier"}:
                status.append((2, "external_listing", row))
            else:
                if row.scope == "identity":
                    status.append((1, "unconfirmed", row))
    # A separate company-status record can outrank a product page. On
    # equal authority prefer the actual product page, never an arbitrary
    # unrelated catalogue item by the same exporter.
    item = max(status, key=lambda x: (x[0], x[2] in relevant, bool(x[2].registration),
                                      book.sources[x[2].source].checked), default=(0, "unconfirmed", None))
    return item[1], item[2]


def _included(parent, claim, parts, existing):
    # A lid named in a bottle SKU is relevant to a combined request. It is
    # never a stand-alone lid listing, even when an exact code is available.
    found = []
    if any("separate" in p.tokens for p in parts):
        return found
    for item in claim.part.included:
        for i, want in enumerate(parts):
            if i in existing or not compatible(want, item):
                continue
            terms = qualities(want, item)
            if terms["conflicts"]:
                continue
            # An included accessory can satisfy only one slot.
            found.append({"part": i, "key": want.head, "product": claim.label, "source_id": claim.row.source,
                          "role": claim.row.role, "reference": claim.row.reference,
                          "supplied_with": parent, "status": "partial" if terms["unconfirmed"] else "stated",
                          "reason": [], "component_hs": "unknown", "additional_sources": [],
                          "corroborated_family": False, "corroborated_terms": False, **terms})
            existing.add(i)
            break
    return found


def _screen_firm(book, key, matches, parts, need, on, excluded_names):
    firm = book.firms[key]
    hits, observations = [], []
    for idx, options in sorted(matches.items()):
        match, proof = _best_part(book, options, parts[idx], idx)
        hits.append(match)
        observations.extend(proof)
    covered = {h["part"] for h in hits if not h["reason"]}
    for hit in tuple(hits):
        if hit["reason"]:
            continue
        idx = hit["part"]
        chosen = matches[idx][0][1]
        for extra in _included(idx, chosen, parts, covered):
            hits = [h for h in hits if h["part"] != extra["part"]]
            hits.append(extra)
    hits.sort(key=lambda hit: hit["part"])
    good = [h for h in hits if not h["reason"]]
    roles = {a["role"] for a in good or hits}
    product_records = set(observations)
    identity_check, basis = _identity(book, firm, on, product_records)
    if basis and (basis.scope == "identity" or basis.source not in {row.source for row in observations}):
        # A different SKU from the same publication does not support the
        # product being reviewed. Dedicated identity pages remain visible.
        observations.append(basis)
    reasons = list(firm.conflicts)
    lei = [row for row in firm.rows if row.lei_status]
    if lei:
        observations.append(lei[0])
        if len({row.reference for row in lei}) > 1:
            reasons.append("registration_conflict")
    risk = book.screen.check(firm.names, on)
    if key in need.excluded or not set(firm.directory_ids).isdisjoint(need.excluded) or any(
            legal_key(n) in excluded_names for n in firm.names):
        reasons.append("excluded")
    if identity_check == "inactive":
        reasons.append("inactive")
    if risk["result"] == "possible_match":
        reasons.append("name_match")
    if not good:
        reasons.extend(reason for h in hits for reason in h["reason"])
    if need.manufacturer_only and roles != {"manufacturer"}:
        reasons.append("maker_unconfirmed")
    if not reasons and not good:
        reasons.append("no_product_evidence")
    pending = [i for i in range(len(parts)) if not any(h["part"] == i for h in good)]
    stated = sum(not h["unconfirmed"] for h in good)
    corroborated = sum(h["corroborated_family"] for h in good)
    complete = len(good) == len(parts)
    band = ("hold" if reasons else "subset" if not complete else "partial" if stated != len(parts)
            else "corroborated" if all(h["corroborated_terms"] for h in good) else "stated")
    scope = _scope(firm.country, need.corridor)
    # Accuracy dominates locality. A UAE sales address proves no manufacturing origin.
    rank = (not reasons, complete, stated, len(good),
            sum(len(h["matched"]) for h in good), sum(_specificity(h["matched"]) for h in good), corroborated,
            int("manufacturer" in roles), int(identity_check == "registry_active"),
            max((SOURCE_PRIORITY[book.sources[h["source_id"]].kind] for h in good), default=0),
            int(scope == "uae"), int(scope == "shipment_partner"))
    flags = list(dict.fromkeys(reasons))
    supplemental = []
    if any(o.source in book.refresh.get("failed_sources", []) for o in observations):
        supplemental.append("recheck_source")
    if any(h["supplied_with"] is not None for h in good):
        supplemental.append("assembly_only")
    if risk["result"] != "no_exact_match":
        supplemental.append("check_list")
    if identity_check != "registry_active":
        supplemental.append("check_registration")
    if ("manufacturer" not in roles or len(roles) > 1):
        supplemental.append("identify_maker")
    if any(h["unconfirmed"] for h in good) or pending:
        supplemental.append("specification")
    row = {"id": firm.lead_id, "name": firm.name, "country": firm.country, "scope": scope,
           "city": next((r.city for r in observations if r.city), None), "roles": sorted(roles),
           "directory_ids": firm.directory_ids, "matches": hits, "missing_parts": pending,
           "identity": identity_check, "risk": risk, "band": band, "holds": flags,
           "follow_up": supplemental, "sources": [], "can_contact": False, "origin_confirmed": False}
    return rank, row, tuple((obs, obs in product_records) for obs in dict.fromkeys(observations))


def _exclusions(need, book):
    names = {k for name in need.exclude_names for k in _names(name) | {legal_key(name)} if k}
    blocked = set(need.excluded)
    for sid in need.excluded:
        if firm := book.firms.get(sid):
            blocked.update(firm.directory_ids)
    for firm in SUPPLIER_CATALOG:
        sid = firm.supplier_id
        if not names.isdisjoint(_names(firm.name)) or any(
                legal_key(n) in names for k in book.links[sid] for n in book.firms[k].names):
            blocked.add(sid)
        if sid in blocked:
            blocked.update(book.links[sid])
    return replace(need, excluded=tuple(sorted(blocked))), names


def _original(need, parts, allowed):
    found = []
    for firm in SUPPLIER_CATALOG:
        if firm.country not in allowed:
            continue
        if need.location in EMIRATES and EMIRATES[need.location][0] not in firm.zone_or_city:
            continue
        codes = [k for k in firm.hs_prefixes if need.hs.startswith(k)]
        items = [i for i, p in enumerate(parts) if any(p.head and p.head == s.head
                 for v in firm.specialties for s in split_public(v))]
        if items or codes:
            if need.focus is not None and need.focus not in items:
                continue
            found.append({"id": firm.supplier_id, "name": firm.name, "country": firm.country, "parts": items,
                          "heading": bool(codes), "status": "original_estimate", "excluded": firm.supplier_id in need.excluded})
    return found


@lru_cache(maxsize=128)
def split_public(s):
    return split_parts(s)


def _claims(book, parts, need, on, allowed):
    matches = defaultdict(lambda: defaultdict(list))
    for idx, want in enumerate(parts):
        for claim in book.keys.get(want.head, ()):
            if need.location in EMIRATES and claim.row.city not in EMIRATES[need.location]:
                continue
            if claim.row.country in allowed and compatible(want, claim.part):
                matches[claim.firm][idx].append(_choose(book, claim, want, on, need.hs))
    return matches


def _presentation(book, row, proof, on):
    row = dict(row)
    from cepa.discovery.review import term
    row["sources"] = [{**evidence(book, obs, on), "purpose": "product" if supporting else "identity"}
                      for obs, supporting in proof]
    row["matches"] = [
        {**hit, "display": {lang: {kind: [term(w, lang == "ar") for w in hit[kind]]
                                   for kind in ("unconfirmed", "conflicts")} for lang in ("en", "ar")}}
        for hit in row["matches"]]
    row["fingerprint"] = _digest([POLICY, row])
    return row


def _basket(parts, live):
    # A coverage suggestion only. Do not assume that split supply is allowed
    # for the shipment or that individual parts are interchangeable.
    covered, order = set(), []
    while len(covered) < len(parts):
        choices = []
        for pos, (_, row, _) in enumerate(live):
            fresh = [m for m in row["matches"] if not m["reason"] and m["part"] not in covered
                     and m["supplied_with"] not in covered]
            if not fresh:
                continue
            stated = [m for m in fresh if m["status"] == "stated"]
            choices.append(((len(stated), len(fresh), -pos), row["id"], fresh))
        if not choices:
            break
        _, key, hits = max(choices, key=lambda c: c[0])
        coverage = sorted(m["part"] for m in hits)
        covered.update(coverage)
        order.append({"id": key, "parts": coverage})
    return {"suggestions": order, "uncovered": sorted(set(range(len(parts))) - covered),
            "split_authorised": False}


def _part_rank(book, row, hit):
    """A second part should never improve a firm's rank for the first."""
    src = book.sources[hit["source_id"]]
    return (not row["holds"], not hit["reason"], not hit["unconfirmed"], len(hit["matched"]), _specificity(hit["matched"]),
            hit["corroborated_terms"], hit["corroborated_family"], hit["component_hs"] == "same_code",
            hit["role"] == "manufacturer", row["identity"] in {"registry_active", "lei_active"},
            SOURCE_PRIORITY[src.kind], row["scope"] == "uae", row["scope"] == "shipment_partner", src.checked)


def _ordering(book, ranked, focus):
    if focus is None:
        return ranked
    options = []
    for _, row, proof in ranked:
        match = next((hit for hit in row["matches"] if hit["part"] == focus), None)
        if not match or match["supplied_with"] is not None:
            continue
        if match["reason"] and not row["holds"]:
            # A different part with evidence cannot rescue a conflict for
            # this particular component. Keep the firm out of this view.
            continue
        options.append((_part_rank(book, row, match), row, proof))
    return sorted(options, key=lambda o: o[0], reverse=True)


def run(need: Need, *, book: Book | None = None, on: date | None = None, limit=8, offset=0, selected="",
        observe_matches=None):
    """Every result is provisional. Never extrapolate a local origin or price."""
    if type(limit) is not int or not 1 <= limit <= 20 or type(offset) is not int or not 0 <= offset <= 150000:
        raise ValueError("Choose a page size between 1 and 20 and a non-negative offset.")
    if selected and not re.fullmatch(r"OBR-[A-Z]{2}-[A-F0-9]{12}", selected):
        raise ValueError("Choose a lead from the current search.")
    book = book or current()
    on = on or as_of_today()
    allowed = territory(need.location)
    text = need.component
    if need.extra_specs:
        text += " " + need.extra_specs
    text, context = request_context(text, need.line)
    parts = request_parts(text)
    if any(part.shared for part in parts):
        context["confirm_shared_material"] = True
    if len(parts) > 12:
        raise ValueError("Review up to twelve distinct components per line.")
    if not parts:
        raise ValueError("Describe the actual component.")
    if need.focus is not None and need.focus >= len(parts):
        raise ValueError("That component is no longer on this line.")
    clarify = ambiguities(parts)
    if not clarify and ambiguous_place(text):
        clarify.append("clarify_market")
    if not clarify and ambiguous_exclusion(text, parts):
        clarify.append("clarify_exclusion")
    matches = {} if clarify else _claims(book, parts, need, on, allowed)
    need, excluded_names = _exclusions(need, book)
    ranked = [_screen_firm(book, k, v, parts, need, on, excluded_names) for k, v in sorted(matches.items())]
    ranked.sort(key=lambda x: x[0], reverse=True)
    all_live = [o for o in ranked if not o[1]["holds"]]
    ranked = _ordering(book, ranked, need.focus)
    live = [o for o in ranked if not o[1]["holds"]]
    held = [o for o in ranked if o[1]["holds"]]
    if observe_matches is not None:
        # Internal monitor only. Compare all eligible results before pagination.
        # A new capture date alone is not a change to a component or its seller.
        observe_matches([(row["id"], _digest([row["matches"], row["identity"], row["band"], row["roles"],
                                              row["risk"]["result"], row["follow_up"]])[:24])
                         for _, row, _ in live])
    geo = {loc: {**data, "leads": 0, "held": 0} for loc, data in book.at(on).items() if loc in allowed}
    if need.location in EMIRATES:
        geo["AE"].update(book.emirates(on)[need.location])
    searched = {k for k, v in geo.items() if v["current_product"]}
    for _, row, _ in ranked:
        geo[row["country"]]["held" if row["holds"] else "leads"] += 1
    per_part = [{**p.fields(), "leads": 0, "stated": 0, "best": None} for p in parts]
    best_ranks = [() for _ in parts]
    for _, row, _ in all_live:
        for hit in row["matches"]:
            if not hit["reason"] and hit["supplied_with"] is None:
                item = per_part[hit["part"]]
                item["leads"] += 1
                item["stated"] += int(not hit["unconfirmed"])
                rank = _part_rank(book, row, hit)
                if rank > best_ranks[hit["part"]]:
                    best_ranks[hit["part"]] = rank
                    item["best"] = row["id"]
    basket = _basket(parts, all_live)
    best = {r["id"] for r in basket["suggestions"]} | {p["best"] for p in per_part}
    hits = [_presentation(book, row, proof, on) for _, row, proof in live[offset:offset+limit]]
    reviews = [_presentation(book, row, proof, on) for _, row, proof in held[offset:offset+min(limit, 5)]]
    extras, exact = [], None
    shown = {r["id"] for r in hits + reviews}
    for _, row, proof in all_live:
        if row["id"] in best and row["id"] not in shown:
            extras.append(_presentation(book, row, proof, on))
    for _, row, proof in ranked:
        if selected and row["id"] == selected:
            exact = _presentation(book, row, proof, on)
    if selected and not exact:
        raise ValueError("This lead no longer matches the current component search.")
    heading = set()
    if need.hs and need.location not in EMIRATES:
        heading = {f for f in book.codes.get(need.hs[:4], ()) if book.firms[f].country in allowed} - matches.keys()
    return {"basis": POLICY, "edition": book.version, "checked": on.isoformat(), "request": need.fields(), "context": context,
            "search_id": _digest([book.version, on.isoformat(), POLICY, need.fields(), need.excluded,
                                  sorted(excluded_names)]),
            "parts": per_part, "clarify": clarify, "locations": geo, "scope_size": len(geo), "searched": len(searched),
            "current_product": sum(v["current_product"] for v in geo.values()),
            "corridors": len(set(LOCATIONS[k] for k in searched if k != "AE")),
            "original": [] if clarify else _original(need, parts, allowed), "leads": hits, "held": reviews, "selected": exact,
            "count": len(live), "hold_count": len(held), "heading_only_count": len(heading),
            "page": {"limit": limit, "offset": offset},
            "basket": basket, "additional_leads": extras,
            "counts_by_level": {level: sum(o[1]["band"] == level for o in live)
                                for level in ("stated", "corroborated", "partial", "subset")},
            "controls": SAFETY, "required_checks": CHECKS, "max_age_days": EVIDENCE_AGE,
            "screen": book.screen.details(), "source_errors": book.problems,
            "refresh": book.availability(allowed, need.location)}
