"""Join partner-country publications to the original national code register.

Provenance stays with the legal reader. The host owns pricing authority, the
original control sample and collision handling. None of these joins asserts
that the exporter has supplied acceptable origin evidence.
"""
from __future__ import annotations

from decimal import Decimal

from cepa import azerbaijan, dr_congo, eaeu, israel, mauritius, turkiye, ukraine
from cepa import costa_rica, georgia, korea, malaysia, national_rates as rates
from cepa import cambodia, chile, indonesia_customs, indonesia_market, jordan_gazette, serbia, new_zealand

READERS = {
    "KH": ("cambodia", cambodia),
    "MU": ("mauritius", mauritius),
    "IL": ("israel", israel),
    "UA": ("ukraine", ukraine),
    "AZ": ("azerbaijan", azerbaijan),
    "CD": ("dr_congo", dr_congo),
    "EAEU": ("eaeu", eaeu),
    "TR": ("turkiye", turkiye),
    "CL": ("chile", chile),
    "CR": ("costa_rica", costa_rica),
    "GE": ("georgia", georgia),
    "KR": ("korea", korea),
    "MY": ("malaysia", malaysia),
    "ID": ("indonesia", indonesia_customs),
    "JO": ("jo_gazette", jordan_gazette),
    "NZ": ("nz", new_zealand),
    "RS": ("serbia", serbia),
}


# These readers supply both the agreement and a separately dated ordinary
# publication. A comparison against a treaty base can never substitute for one.
STATUTORY = {"KH", "MU", "IL", "UA", "EAEU", "AZ", "CD", "TR", "MY", "GE", "KR"}
PAIRED = STATUTORY | {"RS"}
EXTENDED = PAIRED | {"CL", "CR"}


def candidates(iso, family, on):
    if iso in PAIRED:
        return READERS[iso][1].matches(family,on)
    return [],0


def filing(result, value):
    """Return the filing decision, if the user supplied a Costa Rican declaration."""
    if result["country"]!="CR" or len(result["code"])!=12:
        return None
    terms = result.get("costa_rica")
    if not terms:
        return "unknown"
    result.update(costa_rica.filing_reading(terms))
    if pair:=terms["pair"]:
        normal = Decimal(str(pair["normal"]))
        pref = Decimal(str(pair["preference"]))
        result.update(period=pair["edition"], preference_pct=float(pref), general_pct=float(normal),
                      general_comparison_supported=True, comparison_basis="notice",
                      comparison=rates.comparison(value,None,pref))
        if result["comparison"]:
            result["comparison"]["general"]=rates.comparison(value,normal,pref)
    return terms["status"]


def comparison(result,state,value):
    """Restrict AED amounts to the private comparison container."""
    iso = result["country"]
    if iso not in PAIRED and iso!="CL":
        return
    key, module = READERS[iso]
    terms = result.get(key)
    if not terms:
        return
    pair = terms.get("pair")
    permitted = state=="comparison" and pair is not None and not result.get("trace_required")
    result["general_comparison_supported"] = permitted
    if not permitted:
        return
    result["general_pct"] = pair["normal"]
    if result.get("comparison") is not None:
        result["comparison"]["general"] = module.illustration(terms,value)
        result["comparison"]["reference_kind"] = (
            "dated" if iso in {"KH", "MU", "IL", "UA", "GE", "AZ", "EAEU"} else "unavailable" if result["base_pct"] is None else "treaty_base"
        )
        result["comparison"]["general"]["reference_kind"] = "dated"
    if iso in {"KH", "MU", "IL", "UA", "GE", "AZ", "EAEU"}:
        # An exemption can replace the printed baseline.
        result["comparison_basis"] = "dated"


def describe(iso, profile):
    if iso in READERS:
        key, module = READERS[iso]
        profile[key + "_coverage"] = module.coverage()
        if iso == "ID":
            indonesia_market.describe(profile)


def sources(iso):
    return READERS[iso][1].references() if iso in READERS else []


def attach(result, code, when):
    iso = result["country"]
    if iso not in READERS or iso == "NZ":
        return
    field, module = READERS[iso]
    if terms := module.detail(code, when):
        result[field] = terms
        if terms.get("label"):
            result["label"] = terms["label"]
        if iso == "ID":
            indonesia_market.attach(terms, when)
            result["serial"] = terms["serial"]


def guide(result):
    iso = result["country"]
    if iso not in READERS:
        return
    field, module = READERS[iso]
    terms = result.get(field)
    state = result["state"]
    if not terms or state in {"before_entry", "collision", "classification", "locator"}:
        return
    if iso in STATUTORY and result.get("trace_required"):
        rule = terms["psr"]
        messages = [rule["summary"][0].rstrip(". ") + ". Trace the inputs and lots before comparing duty.",
                    rule["summary"][1].rstrip(". ") + ". تتبّع المواد والدفعات قبل مقارنة الرسوم."]
        # Lot evidence cannot clear a separate licence, sensitive list or
        # other hold. Keep the country-specific instruction in each channel.
        if terms.get("issue") not in {None,"trace","wo","origin","wholly_obtained"}:
            messages = [f"{advice} {trace}" for advice,trace in zip(module.guidance(terms),messages)]
        result["next"] = messages
        return
    if iso == "RS":
        if result.get("trace_required"):
            rule = terms["psr"]
            result["next"] = [rule["rule"] + ". Verify the entire chain before a comparison.",
                              rule["rule_ar"] + ". تحقق من كامل السلسلة قبل المقارنة."]
            return
        if not terms["date_in_scope"] and result["preference_pct"] is not None:
            result["next"] = ["Treaty projection only. No dated statutory comparison beyond this tariff edition.",
                              "توقع وفق الاتفاقية فقط. لا تتوفر مقارنة مؤرخة بعد هذا الإصدار."]
            return
    if iso == "JO" and state == "source_warning":
        return
    if iso == "ID":
        result["next"] = indonesia_market.guidance(terms)
        return
    result["next"] = list(module.guidance(terms))


def label(iso, code, page):
    if iso == "JO":
        return jordan_gazette.label(code, page)
    if iso in EXTENDED:
        return READERS[iso][1].label(code)
    return None


def missing(result):
    """Surface a new or archived code even if absent from the first index."""
    if result["country"] in STATUTORY and (terms := result.get(READERS[result["country"]][0])):
        state = terms["status"]
        if terms.get("statutory") or terms.get("national") or terms.get("main"):
            result.update(exact=True, category=terms.get("category"))
    elif terms := result.get("serbia"):
        state = terms["status"]
        if terms["statutory"]:
            result.update(exact=True, category=terms["category"])
    elif (terms := result.get("chile")) and terms["archived"]:
        state = "withdrawn"
    else:
        return None
    if terms.get("sources"):
        s = terms["sources"][0]
        result.update(source_title=s["title"], source_sha256=s["sha256"], source_url=s["url"], page=s["page"])
    # A domestic-only item may help find a classification, never price from it.
    return "source_warning" if state in {"comparison", "rule_review"} else state


def supplement(result, control):
    iso = result["country"]
    if iso in EXTENDED:
        field, module = READERS[iso]
        result["control_checked"] = bool(control)
        if result.get(field) and (not control or iso in {"KH", "MU", "IL", "UA", "AZ", "TR", "CD"}):
            # The audit flag still records the initial sample. Current law
            # can resolve an uncertain first year or split an old heading.
            active = module.check(result[field])
            if active and control:
                result["initial_review"] = {k: control[k] for k in
                    ("rule_verified", "staging_verified", "rule_note", "stage_note")}
            return active or control
    return control


def reconcile(result, normal):
    """Preserve separate control flags and restrict projections to verified scope."""
    iso = result["country"]
    if iso not in EXTENDED:
        return normal
    field, module = READERS[iso]
    terms = result.get(field)
    if not terms:
        return normal
    if terms["psr"] and terms["psr"]["sources"]:
        result["rule_url"] = terms["psr"]["sources"][0]["url"]
    if iso == "CR":
        if normal[0] != "before_entry" and terms["status"] != "comparison":
            result["trace_required"] = terms["trace_required"]
            return terms["status"], None, None, None
    if iso in STATUTORY:
        statutory = module.stage(terms)
        if normal[0] in ("before_entry", "collision", "quota", "locator") or result["code"] in rates.NOTES.get(iso, {}):
            return normal
        rule = terms["psr"] or {}
        needs_trace = (terms.get("trace_required") or rule.get("trace_required") or
                       rule.get("kind") in ("wo","wholly_obtained","wholly_obtained_materials"))
        if needs_trace and statutory[0] in ("comparison","rate_only","conditions"):
            result["trace_required"] = True
            # A statutory rate remains readable, never an assumed saving on
            # live animals or inputs that must be wholly obtained.
            return "conditions",None,None,None
        if statutory[0]=="rate_only":
            # The future concession is known. A prior ordinary tariff is not.
            return "rate_only",None,statutory[2],statutory[3]
        return statutory
    if iso == "CL":
        if normal[0] not in ("before_entry", "excluded") and terms["issue"]:
            normal = ("conditions", None, None, None)
    if iso == "RS" and terms["date_in_scope"]:
        normal = module.stage(terms)
        if normal[0] == "comparison" and terms["psr"]["wholly_obtained_chapters"]:
            # Keep the statutory columns visible. A live-animal or chapter
            # traceability condition needs lot evidence, not a savings claim.
            result["trace_required"] = True
            normal = ("conditions", None, None, None)
    return normal


def trial(result, value):
    reader = READERS.get(result["country"])
    if reader and result["country"] in PAIRED and result["state"] == "comparison":
        if terms := result.get(reader[0]):
            terms["illustration"] = reader[1].illustration(terms, value)


def evidence(result):
    """Give exporter, reviewer, MCP and chat the same source pointers."""
    reader = READERS.get(result.get("country"))
    if not reader or not (terms := result.get(reader[0])):
        return []
    out = []
    seen = set()
    rule = terms.get("psr") or terms.get("rule") or {}
    forms = [x for item in terms.get("formalities", ()) for x in item.get("sources", (item,))]
    proof = terms.get("proof") if isinstance(terms.get("proof"),dict) else {}
    lead = []
    if result.get("country")=="ID":
        lead = indonesia_market.sources(terms)
    if result.get("country")=="KH" and terms.get("invoice"):
        forms.append(terms["invoice"])
    if terms.get("issue") == "additional" and terms.get("additional"):
        lead = [terms["additional"]["source"]]
    if result.get("country")=="IL":
        law=terms["statutory"] or {}
        if pool:=law.get("annual_pool"):
            lead.append(pool["source"])
        if law.get("amendment"):
            lead.append(law["amendment"]["source"])
        if result.get("general_comparison_supported"):
            lead.append(terms["pair"]["preference_source"])
    if review := result.get("surveillance"):
        lead.append(review["source"])
    for x in [*lead, *terms["sources"], *rule.get("sources", ()), *forms, *proof.get("sources", ())]:
        if x["url"] not in seen:
            seen.add(x["url"])
            out.append({"kind": "national", "label": x["title"], "url": x["url"]})
    return out


SPLIT_DESCRIPTIONS = {
    "other": ("Other goods", "سلع أخرى"),
    "plant_based": ("Plant-based food", "أغذية نباتية"),
    "numerically_controlled": ("Numerically controlled", "بتحكم رقمي"),
}


def duty_sentence(result):
    """Quote the operative pair once and keep the date beside it."""
    if result.get("general_comparison_supported") and result["country"] in STATUTORY:
        field=READERS[result["country"]][0]
        pair=result[field]["pair"]
        return (f"Ordinary {pair['normal']:g}% and conditional {pair['preference']:g}% · {pair['edition']}.",
                f"الرسم العادي {pair['normal']:g}٪ والمشروط {pair['preference']:g}٪ · {pair['edition']}.")
    pct=result["preference_pct"]
    return (f"Conditional main duty {pct:g}%.", f"الرسم الأساسي المشروط {pct:g}٪.")


def answers(result):
    """Small discriminating facts that change an exporter's next question."""
    state = result["state"]
    if result.get("shipment_notice"):
        yield tuple(result["shipment_notice"])
    if result.get("exclusive_only"):
        yield ("The independent PE route requires every relevant input to be originating. Verify each declaration.",
               "يتطلب مسار PE المستقل أن تكون كل المدخلات ذات الصلة منشئة. تحقّق من كل إقرار.")
    if kh := result.get("cambodia"):
        yield from cambodia.answers(kh)
    if state in {"before_entry", "classification", "locator", "period_review"}:
        return
    if result["country"] in STATUTORY:
        field = READERS[result["country"]][0]
        if terms := result.get(field):
            rule = terms.get("psr") or {}
            if result["country"]=="IL":
                statutory=terms["statutory"] or {}
                if national:=terms.get("national"):
                    if result["display_code"]==result["code"]:
                        key=national["full_code"]
                        yield (f"Customs Book · {key}. Confirm the check digit with the importer.",
                               f"سجل الجمارك · {key}. راجع رقم التحقق مع المستورد.")
                if state=="quota" and (pool:=statutory.get("annual_pool")):
                    unit={"tonnes":"طن","eggs":"بيضة"}[pool["unit"]]
                    yield (f"Schedule 19 · annual pool {pool['amount']:,} {pool['unit']}. Allocation unconfirmed.",
                           f"الجدول 19 · الحصة السنوية المشتركة {pool['amount']:,} {unit}. لم يتأكد التخصيص.")
            if state in ("comparison","rate_only") and rule.get("summary"):
                yield rule["summary"]
    if v := result.get("eaeu"):
        if q:=v["pool"]:
            amounts=" / ".join(f"{x:,}" for x in q["tonnes"])
            count=len(q["codes"])
            yield (f"Annex 2A · {amounts} tonnes per year across {count} codes. Licensed amount only at 0%, otherwise MFN.",
                   f"الملحق 2A · {amounts} طن سنوياً عبر {count} رمزاً. الكمية المرخصة فقط بنسبة 0٪ وخارج الحصة MFN.")
        if v["issue"] in {"document","election","dated","margin"} and (item:=v["statutory"]):
            if (normal:=item["general_pct"]) is not None and not result.get("general_comparison_supported"):
                yield (f"Union tariff {normal:g}% before other charges.", f"التعرفة المشتركة {normal:g}٪ قبل الرسوم الأخرى.")
            if (note:=item.get("note")) and note["applied"]:
                yield (f"Temporary term through {note['end']} · note {note['number']}C.",
                       f"حكم مؤقت حتى {note['end']} · الملاحظة {note['number']}C.")
            if (w:=v["wto"]) and (pct:=w["alternative_pct"]) is not None:
                yield (f"Kazakhstan WTO list {pct:g}% under separate conditions.",
                       f"قائمة كازاخستان لمنظمة التجارة العالمية {pct:g}٪ بشروط مستقلة.")
    if cr := result.get("costa_rica"):
        if state=="comparison" and cr["psr"]:
            yield cr["psr"]["summary"]
        if cr["pair"]:
            p = cr["pair"]
            yield (f"Ordinary in that notice {p['normal']:g}% · effective {p['edition']}.",
                   f"الرسم العادي في القرار {p['normal']:g}٪ · اعتباراً من {p['edition']}.")
        if cr["technical_status"]=="suspended":
            yield ("NT 0369, 0370 and 0387 suspended through 31 December 2026.",
                   "تعليق الملاحظات 0369 و0370 و0387 حتى 31 ديسمبر 2026.")
        if cr["technical_status"]=="restored":
            yield ("NT 0369, 0370 and 0387 restored from 1 January 2027.",
                   "إعادة تطبيق الملاحظات 0369 و0370 و0387 من 1 يناير 2027.")
        if cr["filing"] and cr["filing"]["state"] in ("withdrawn","will_close","conflict"):
            replacements = [x["code"] for x in cr["candidates"] if x["state"] in ("introduced","forthcoming")]
            if replacements:
                choices = " · ".join(replacements[:6])
                yield ("Check descriptions for "+choices+".", "تحقق من وصف "+choices+".")
    if (cl := result.get("chile")) and not cl["archived"]:
        item = cl["customs"]
        if result.get("general_comparison_supported") and (pair := cl.get("pair")):
            yield (f"Chile Customs · ordinary {pair['normal']:g}% and conditional {pair['preference']:g}% on {result['as_of']}.",
                   f"جمارك تشيلي · العادي {pair['normal']:g}٪ والمشروط {pair['preference']:g}٪ في {result['as_of']}.")
        if item["label_issue"]:
            yield ("Check the treaty and Customs descriptions side by side in the explorer.",
                   "قارن وصف الاتفاقية ووصف الجمارك في مستكشف التعرفة.")
        if cl["cross_checked"]:
            yield cl["psr"]["summary"]
    if rs := result.get("serbia"):
        if state == "split":
            for variant in rs["variants"]:
                if (v := variant.get("ae")) and v["pct"] is not None:
                    label = SPLIT_DESCRIPTIONS[variant["scope"]]
                    yield f"{label[0]} · AE {v['pct']:g}%.", f"{label[1]} · AE {v['pct']:g}٪."
        if state == "comparison" and (pair := rs.get("pair")):
            yield (f"Serbian tariff from {pair['edition']} · general {pair['normal']:g}% and AE {pair['preference']:g}%.",
                   f"التعرفة الصربية من {pair['edition']} · عام {pair['normal']:g}٪ وAE {pair['preference']:g}٪.")
            yield rs["psr"]["rule"], rs["psr"]["rule_ar"]
    if terms := result.get("indonesia"):
        yield from indonesia_market.answers(terms)
        if state == "split":
            for row in terms["splits"]:
                item = row["description"]
                yield (f"{row['serial']} · {item[0]} · {row['rate_pct']:g}% printed.",
                       f"{row['serial']} · {item[1]} · {row['rate_pct']:g}٪ مطبوع.")
        for point in terms["checks"]:
            if point["id"] in ("plastics_certificate", "anti_dumping") and point["summary"] != result["next"]:
                yield point["summary"]
    if jo := result.get("jo_gazette"):
        if jo["claim"]["timing"] != "observed" or state in {"collision", "source_warning", "portal"} or not jo["lines"]:
            return
        if rule := jo["rule"]:
            yield rule["summary"]
        yield jo["claim"]["summary"]
