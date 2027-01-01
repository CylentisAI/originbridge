"""Constrained forward shipment scenarios, separate from the customs reader.

The initial controls are dated observations. A published concession may
extend beyond the observation date of the ordinary duty. Never represent
a carried assumption as a legal rate, re-use a suffix, assume quota access,
choose a disputed staging boundary or replace a changed product rule.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from cepa import market_sources, national_data

# Last cross-market control date in the release register, not an expiry
# provision. These scenarios end with the next business year. Individual
# published calendars may be shorter or longer and take precedence.
CONTROL = "2026-12-29"
END = "2027-12-31"
VERSION = "2026-12-30.2"
# A corridor correction must not silently change another market's policy pin.
_REVISIONS = {"JO": 1, "EAEU": 2, "TR": 1, "CD": 1}


def edition(iso):
    return f"{VERSION}.{iso}.{_REVISIONS[iso]}" if iso in _REVISIONS else VERSION


def _number(raw):
    try:
        if isinstance(raw, bool) or raw is None:
            return None
        d = Decimal(str(raw))
    except InvalidOperation:
        return None
    return float(d) if d.is_finite() and 0 <= d <= 100 else None


def _acceptable(r):
    return ((r["exact"] or r.get("jo_shipment", {}).get("format") == "declaration") and r.get("line_sha256") and r.get("check_digit_confirmed") is not False
            and not any(r.get(f) for f in ("collisions", "quota", "trace_required", "caution")))


def _same_product(iso, now, prior, name):
    """An unchanged tariff line alone is insufficient for the origin route."""
    if now.get("trace_required") or prior.get("trace_required"):
        return False
    if iso == "ID":
        return bool(now["phase"] == prior["phase"] == "ordinary" and now["serial"] == prior["serial"])
    if iso == "VN":
        return now["origin"] == prior["origin"]
    a, b = now.get(name), prior.get(name)
    if not a or not b:
        return False
    if a == b:
        return True
    if iso == "UA" and a.get("partial"):
        # An incomplete process menu is distinct from an ambiguous product
        # scope. Recover only the identical documented numerical route which
        # was actually implemented in the dated reader.
        from cepa import ukraine
        code = now.get("code")
        return bool(code and code == prior.get("code") and b.get("structured")
                    and a.get("kind") in {"chemicals", "refining", "ceiling_only"}
                    and a == ukraine._rule(code, False) and b == ukraine._rule(code, True)
                    and not a.get("trace_required") and a.get("sources") == b.get("sources"))
    if iso == "UA":
        # The regional reader intentionally suppresses computed fields
        # beyond its domestic edition. Check the same printed rule and
        # the exact same primary evidence independently.
        return (not a.get("partial") and not a.get("trace_required") and b.get("structured")
                and a.get("sources") and all(a.get(k) == b.get(k) for k in
                ("key", "page", "kind", "sources", "summary", "rule", "partial")))
    return False


def _joint_column(iso, r, record):
    if iso == "UA":
        outlook = record.get("outlook")
        if not outlook:
            return []
        return [_number(outlook[key]["raw"]) for key in ("calendar", "anniversary")]
    when = date.fromisoformat(r["as_of"])
    entry = date.fromisoformat(r["entry"])
    n = when.year-entry.year
    anniversary = n - int((when.month, when.day) < (entry.month, entry.day))
    annual = (record.get("treaty") or {}).get("annual_pct", ())
    if not 0 <= anniversary <= n < len(annual):
        return []
    return [_number(annual[k]) for k in (n, anniversary)]


def _malaysia_column(r, entry, prior):
    """Match the whole concession series against the last dated Customs order.

    The national reader still withholds a general rate beyond its last
    observation. Its individual spot checks do not define the scope of the
    separately cross-read eight-column Second Schedule.
    """
    from cepa import malaysia
    old = prior.get("malaysia") or {}
    now = entry.get("commitment") or {}
    last = old.get("commitment") or {}
    cal = list(malaysia.PERIODS)
    year = r["as_of"][:4]
    if (not old.get("cross_checked") or not prior["staging_verified"] or not prior["rule_verified"]
            or entry.get("issue") != "period_review" or entry.get("quota") or not entry.get("structured")
            or not (entry.get("code") == r["code"] == old.get("code"))
            or not (entry.get("edition_sha256") == old.get("edition_sha256") == malaysia.PINS["my-checked.json.gz"])
            or not (entry.get("period") == now.get("period") == year) or year not in cal
            or now.get("periods") != cal or len(now.get("years") or ()) != len(cal)
            or not now.get("source") or not now["source"].get("sha256")
            or any(now.get(k) != last.get(k) for k in
                   ("years", "periods", "label", "unit", "source", "continuation"))):
        return None
    raw = now["years"][cal.index(year)]
    result = _number(malaysia._percent(raw))
    if raw == now.get("printed_term") and result == _number(now.get("scheduled_pct")):
        return result
    return None


def _indonesia_column(r, entry, prior):
    """Bind the Ministry registration year, corroborated cell and PE authority."""
    proof = r.get("indonesia_origin") or {}
    earlier = prior.get("indonesia_origin") or {}
    obs = entry.get("periods") or {}
    original = (prior.get("indonesia") or {}).get("periods") or {}
    law = entry.get("law") or {}
    comparison = law.get("comparison") or {}
    year = r["as_of"][:4]
    index = int(year) - 2023
    printed = str(proof.get("published") or "")
    if (not proof.get("supported") or not earlier.get("supported")
            or proof.get("origin_sha256") != earlier.get("origin_sha256")
            or proof.get("on") != r["as_of"] or proof.get("control") != law.get("control")
            or comparison.get("status") != "outside_edition" or comparison.get("available")
            or not (proof.get("period") == entry.get("period") == year)
            or not (r["code"] == proof.get("code") == entry.get("code") == obs.get("code"))
            or proof.get("serial") != entry.get("serial") or str(entry.get("serial")) != obs.get("serial")
            or not obs.get("confirmed") or obs.get("unresolved") or obs.get("splits") or obs.get("quota")
            or obs.get("index") != index or obs.get("column") != 5 + index
            or any(obs.get(k) != original.get(k) for k in
                   ("page", "row", "series", "dispositions", "serial", "code", "reading_sha256"))
            or len(obs.get("series") or ()) != 11 or not 0 <= index < 11
            or not printed.endswith("%") or not (printed == obs["series"][index] == obs.get("observed"))):
        return None
    result = _number(printed[:-1])
    return result if result == _number(comparison.get("preference")) else None


def _price(iso, r, entry, prior):
    """The preferential input needs its own forward evidence."""
    if iso == "JO":
        # No pair follows from the printed GAFTA cell or a portal observation.
        return "origin", None, None
    fixed = "published"
    pct = _number(r.get("preference_pct"))
    if iso == "VN":
        live = r.get("vietnam_shipment") or {}
        fixed = prior.get("vietnam_shipment") or {}
        if (live.get("supported") and live["status"] == "forward"
                and fixed.get("supported") and fixed["status"] == "dated" and fixed["pair"]
                and live["code"] == fixed["code"] == r["code"] and live["on"] == r["as_of"]
                and live["edition_sha256"] == fixed["edition_sha256"] and live["ordinary_through"] == CONTROL):
            return "annual", _number(live["preference_pct"]), None
        return "origin", None, None
    if iso == "NZ":
        if entry["status"] == "published" and entry["pair"] and entry["date_in_scope"]:
            return "printed_pair", _number(entry["pair"]["preference"]), None
    if iso == "MY" and entry["issue"] == "period_review":
        if (r["code"] == "8703507300" and r["as_of"][:4] == "2027"
                and (entry.get("commitment") or {}).get("printed_term") == "303"):
            # P.U. (A) 238, p.1246. The glyphs and text layer agree. Do
            # not silently substitute either adjacent year for this entry.
            return "printed_anomaly", None, None
        if (value := _malaysia_column(r, entry, prior)) is not None:
            return "annual", value, None
    if iso in ("AZ", "GE") and entry["issue"] == "period_review":
        item = entry["treaty"] or {}
        if (item.get("category") == {"AZ":"E(0)", "GE":"A"}[iso]
                and item.get("scheduled_pct") == 0 and prior["shipment_preference_pct"] == 0):
            return "immediate", 0.0, None
    if iso == "CR" and len(r["code"]) == 12:
        filing = entry["filing"] or {}
        if (filing.get("state") == "introduced" and filing.get("action_effective")
                and entry.get("treaty") and entry["treaty"].get("category") == "A"
                and prior["shipment_preference_pct"] == 0):
            return "immediate", 0.0, None
    if iso == "ID" and r.get("indonesia_origin", {}).get("supported"):
        if (value := _indonesia_column(r, entry, prior)) is not None:
            return "annual", value, None
    if iso in ("UA", "CD") and r["state"] == "period_review":
        candidates = _joint_column(iso, r, entry)
        if len(candidates) == 2 and None not in candidates:
            if candidates[0] == candidates[1]:
                return "coincident", candidates[0], None
            return "two_dates", None, dict(calendar=candidates[0], anniversary=candidates[1])
    if iso == "IL" and str(r.get("category")).startswith("MFN-"):
        # A discount on MFN is not the printed nominal percentage. No
        # price when the entry-date denominator cannot be established.
        return "mfn_linked", None, None
    if (r["state"] == "rate_only" and r["staging_verified"] and r["rule_verified"] and pct is not None
            and iso in {"EAEU", "IL", "KH", "KR", "MU", "UA", "CD"}):
        return fixed, pct, None
    return "origin", None, None


def _kazakh_ordinary(previous, entry, ordinary, on):
    """A CET rate in force on the control date can have an earlier end than END."""
    old = previous.get("statutory") or {}
    current = entry.get("statutory") or {}
    if (ordinary is None or previous.get("wto") or entry.get("wto")
            or old.get("temporary") or current.get("temporary")):
        return None, None
    note = old.get("note") or {}
    other = current.get("note") or {}
    if note.get("scope") != "temporary" and other.get("scope") != "temporary":
        return ordinary, None
    # Current readings outside the reviewed window have applied=False.
    # All the actual terms, date bounds and authority must remain identical.
    if (not note.get("applied") or {**other, "applied": True} != note
            or old.get("source") != current.get("source")
            or _number(note.get("temporary_term")) != ordinary):
        return None, None
    try:
        end = date.fromisoformat(note.get("end", "")).isoformat()
        start = date.fromisoformat(note.get("start", CONTROL)).isoformat()
    except (ValueError, TypeError):
        return None, None
    if not start <= CONTROL <= end:
        return None, None
    # An expired note establishes no successor rate. Do not silently fall
    # back to the printed CET column or price an unconfirmed margin.
    window = dict(number=note["number"], through=end, expired=on > end)
    return (None if window["expired"] else ordinary), window


def forward(r, menu):
    """Return only evidence and explicit assumptions. Never calculate duty here."""
    iso = r["country"]
    kz_mixed = (iso == "EAEU" and r["state"] == "conditions" and (r.get("eaeu") or {}).get("issue") == "mixed")
    if not CONTROL < r["as_of"] <= END or not _acceptable(r):
        return None
    if not kz_mixed and r["state"] not in {"rate_only", "period_review", "stage_review", "rule_review", "portal", "unchecked"}:
        return None
    if iso not in {"AZ","CD","CR","EAEU","GE","ID","IL","JO","KH","KR","MU","MY","NZ","TR","UA","VN"}:
        return None
    if r["state"] == "unchecked" and iso not in {"VN", "ID", "JO"}:
        return None
    if iso == "VN" and not (r.get("vietnam_shipment") or {}).get("supported"):
        return None
    if iso == "ID" and not menu:
        return None
    from cepa import national, partner_screen
    prior = national.reading(r["corridor"], r["display_code"], date.fromisoformat(CONTROL))
    if (not _acceptable(prior) or prior["shipment_scope"] not in ("full", "origin_only")
            or prior["display_code"] != r["display_code"] or prior["version"] != r["version"]):
        return None
    field = "vietnam" if iso == "VN" else market_sources.READERS[iso][0]
    if iso == "JO" and r.get("jo_shipment"):
        field = "jo_shipment"
    entry = r.get(field)
    previous = prior.get(field)
    if not entry or not previous:
        return None
    if iso == "CR" and len(r["code"]) == 12:
        if (entry.get("treaty") != previous.get("treaty") or entry.get("declaration") != previous.get("declaration")
                or not entry.get("filing") or entry["filing"]["state"] != "introduced"):
            return None
    elif r["line_sha256"] != prior["line_sha256"]:
        return None
    if iso == "JO":
        from cepa.jordan_shipment import supports_projection
        if menu or not supports_projection(r, prior, entry, previous):
            return None
    if kz_mixed:
        from cepa.kazakhstan_origin import same_mixed_rule
        if menu or not same_mixed_rule(r, prior):
            return None
    elif iso == "EAEU" and prior["state"] == "conditions":
        # A prior margin question does not justify a new comparator. The
        # regular reader independently supplies a future period's origin rule.
        return None
    turkish = None
    if iso == "TR":
        from cepa import turkiye
        if (menu or r["state"] != "period_review" or entry.get("on") != r["as_of"]
                or entry.get("code") != r["code"] or previous.get("code") != prior["code"]):
            return None
        turkish = turkiye.forecast_basis(entry, previous)
        if not turkish:
            return None
    elif not _same_product(iso, entry, previous, "rule" if iso == "JO" else "psr"):
        return None
    if not menu and not kz_mixed:
        if iso not in ("AZ","CD","CR","GE","JO","MY","TR","UA"):
            return None
        if iso in ("TR", "AZ", "GE", "MY") and entry.get("issue") != "period_review":
            return None
        if iso == "CD" and entry.get("issue") != "rollover":
            return None
        if iso == "UA" and entry.get("issue") not in ("timing", "period_review"):
            return None
        if iso == "CR" and entry.get("status") != "period_review":
            return None
    # A temporary exemption, measure, split, different line or unsupported
    # origin rule must never be promoted by the scenario projection.
    if (previous.get("safeguards") or previous.get("quota") or entry.get("safeguards") or entry.get("quota")
            or not turkish and (previous.get("additional") or entry.get("additional"))):
        return None
    checked = partner_screen._terms(prior)
    if not checked:
        return None
    if kz_mixed:
        route, pref, options = "origin", None, None
    elif turkish:
        route, pref = turkish
        options = None
        if pref is not None and (entry.get("additional") or previous.get("additional")
                                 or prior.get("shipment_preference_pct") != pref
                                 or prior.get("shipment_ordinary_pct") != previous["pair"]["normal"]):
            return None
    else:
        route, pref, options = _price(iso, r, entry, prior)
    ordinary = _number(prior.get("shipment_ordinary_pct"))
    if route == "printed_pair":
        ordinary = _number(entry["pair"]["normal"])
    if iso == "VN" and (previous["general"]["temporary"] or previous["general"]["review"]):
        ordinary = None
    bounds = {}
    if iso == "CD" and previous.get("issue") == "lower_ordinary":
        from cepa import dr_congo
        # An unambiguous change date would still leave ordinary duty unverified.
        if (menu or r["state"] != "period_review" or entry.get("controls") != ["rollover"]
                or entry != dr_congo.detail(r["code"], date.fromisoformat(r["as_of"]))
                or not dr_congo.lower_ordinary_rule(prior)):
            return None
        ordinary = pref = None
        bounds["lower_ordinary_check"] = True
    if kz_mixed:
        ordinary = None
        bounds["kz_mixed"] = True
    elif iso == "EAEU":
        ordinary, window = _kazakh_ordinary(previous, entry, ordinary, r["as_of"])
        if window:
            bounds["cet_window"] = window
    if ordinary is None or pref is None:
        ordinary = pref = None
    sources = partner_screen.source_links(prior, checked, partner_screen.policies()[iso])
    if route == "tr_zero":
        ref = turkiye.lower_duty_source()
        sources.append({"kind": "chapter", "label": ref["title"], "url": ref["url"]})
    return dict(edition=edition(iso), date=CONTROL, source_line=prior["line_sha256"], source_link=prior["link"],
                origin_assumed=not bool(menu), origin_terms=checked if not menu else None, sources=sources,
                origin_hash=national_data.digest(checked), route=route, alternatives=options,
                comparison_pct=ordinary, preference_pct=pref,
                statutory=False, recheck_required=True, **bounds)


def qualification(terms):
    """Short, bilingual explanation for the case, commercial panel and chat."""
    day = terms["date"]
    if terms.get("kz_mixed"):
        from cepa.kazakhstan_origin import notice
        return notice("mixed", day)
    route = terms["route"]
    if route.startswith("tr_"):
        from cepa.turkiye import forecast_note
        return forecast_note(route, day)
    timing = None
    if a := terms["alternatives"]:
        p = f"{a['calendar']:g}% / {a['anniversary']:g}%"
        timing = (f"Tariff year unresolved ({p}, calendar / anniversary). No price. Verify the change date.",
                  f"سنة التعرفة غير محسومة ({p} حسب السنة الميلادية أو الذكرى السنوية). لا تقدير حتى تأكيد تاريخ التغيير.")
        if not terms.get("lower_ordinary_check"):
            return timing
    if terms.get("lower_ordinary_check"):
        from cepa.dr_congo import LOWER_ORDINARY_NOTICE
        if not timing:
            return LOWER_ORDINARY_NOTICE
        return tuple(f"{first} {last}" for first, last in zip(timing, LOWER_ORDINARY_NOTICE, strict=True))
    if route == "printed_pair":
        return ("A projection using the printed edition. Check the current entry and any amendments.",
                "تقدير من النسخة المنشورة. راجع بند الاستيراد الحالي وأي تعديلات.")
    if route == "printed_anomaly":
        return ("Order 238/2025, page 1246 prints 303 for 2027 and 30 in the adjacent years. "
                "No price. Ask Malaysian Customs to confirm the applicable rate.",
                "تظهر في الأمر 238/2025، صفحة 1246، القيمة 303 لعام 2027 مقابل 30 في العامين المجاورين. "
                "لا تقدير حتى تؤكد الجمارك الماليزية النسبة.")
    if route == "mfn_linked":
        return ("This discount depends on the ordinary duty at entry. Verify that rate first.",
                "يتوقف الخصم على الرسم العادي عند الاستيراد. تحقق من النسبة أولاً.")
    if window := terms.get("cet_window"):
        note, until = window["number"], window["through"]
        if window["expired"]:
            return (f"Origin illustration based on {day}. The temporary rate in CET note {note}C runs through {until}. "
                    "Confirm the replacement rate and eligibility before pricing.",
                    f"مثال للمنشأ وفق مراجعة {day}. يسري الرسم المؤقت في الملاحظة {note}C من التعرفة الموحدة حتى {until} ضمناً. "
                    "تحقّق من الرسم اللاحق والأهلية قبل التسعير.")
        if terms["comparison_pct"] is not None:
            rates = f"{terms['comparison_pct']:g}% / {terms['preference_pct']:g}%"
            return (f"Forecast based on {day}. Temporary CET rate / conditional preference {rates}. "
                    f"Note {note}C applies through {until}. Recheck the classification and rates at entry.",
                    f"توقع وفق مراجعة {day}. الرسم الموحد المؤقت / الرسم التفضيلي المشروط {rates}. "
                    f"تسري الملاحظة {note}C حتى {until} ضمناً. راجع التصنيف والنسب عند الاستيراد.")
    if terms["comparison_pct"] is not None:
        rates = f"{terms['comparison_pct']:g}% / {terms['preference_pct']:g}%"
        return (f"Forecast only. Assumes ordinary duty unchanged since {day} and the stated preference applies. "
                f"Ordinary / conditional {rates}. Confirm both rates, the item and the rule at entry.",
                f"توقع فقط. يفترض ثبات الرسم العادي منذ {day} وسريان التفضيل المذكور. العادي / المشروط {rates}. "
                "تحقّق من النسبتين والبند والقاعدة عند الاستيراد.")
    return (f"Origin illustration using the rule checked on {day}. Confirm the current rule and rates before pricing.",
            f"مثال للمنشأ وفق القاعدة المراجعة في {day}. تحقّق من القاعدة والنسب الحالية قبل التسعير.")
