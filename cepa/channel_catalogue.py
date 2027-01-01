"""Bilingual read-only directory, tariff and market tools for the shipment conversation."""
from __future__ import annotations

import re

from cepa.duration_text import days_ar, days_en
from cepa import national
from cepa.models import ShipmentInput
from cepa.planning.lifecycle import run_multi_cepa_radar
from cepa.suppliers import SUPPLIER_CATALOG
from cepa.treaties import TREATIES, SIGNED_PENDING_CEPAS
from cepa.schedules import as_of_today, hs_digits


def supplier_list(phrase: str):
    term = phrase.casefold().replace("_", " ").strip()
    code = hs_digits(term)
    from cepa.discovery.chat import place
    country = place(term) if term else None
    matches = []
    for s in SUPPLIER_CATALOG:
        words = " ".join([s.name, s.country, s.supplier_id, s.zone_or_city, *s.categories, *s.specialties])
        if country:
            if s.country == country:
                matches.append(s)
            continue
        if (not term or term in words.casefold().replace("_", " ")
                or (len(code) >= 4 and any(code.startswith(prefix) for prefix in s.hs_prefixes))):
            matches.append(s)
    if not matches:
        return ("No original-directory match. For wider research, try “Find suppliers for copper wire”.",
                "لا توجد نتائج في الدليل الأصلي. جرّب «ابحث عن موردين لأسلاك النحاس».")
    en = [f"{len(matches)} supplier leads · estimates only. Confirm capability, terms and proof with each one."]
    ar = [f"{len(matches)} مرشحاً من الدليل · تقديرات فقط. تحقق من القدرة والشروط وإثبات المنشأ."]
    for s in matches:
        title = f"{s.name} · {s.country}"
        if len(matches) == 1:
            detail = f"\n{s.zone_or_city}\n{s.moq_tier}\n{s.website}"
        else:
            detail = ""
        en.append(f"{title} · {days_en(s.estimated_lead_time_days)} · {s.indicative_price_delta_pct:+g}%{detail}")
        ar.append(f"{title} · {days_ar(s.estimated_lead_time_days)} · {s.indicative_price_delta_pct:+g}٪{detail}")
    en.append("For public product evidence across all corridors, try “Find suppliers for lotion pumps”.")
    ar.append("للبحث عن أدلة المنتج في جميع الممرات، جرّب «ابحث عن موردين لمضخات لوشن».")
    return "\n".join(en), "\n".join(ar)


# A bare market request is a national classification enquiry. Keep the
# original, deliberately fixed-assumption comparison behind an explicit name.
_PLANNING = {"market radar", "planning radar", "planning markets", "رادار التخطيط", "رادار الأسواق", "رادار الاسواق"}
_LIST = {"markets", "corridors", "compare markets", "الأسواق", "الاسواق", "قارن الأسواق", "قارن الاسواق"}
_DETAIL = re.compile(r"(?:(planning|تخطيط) )?(?:market|corridor|سوق) ((?:uae-)?[^\W\d]+(?: [^\W\d]+){0,4})")


def _family(s):
    # Parse check characters in the source market, never the target market.
    code, _ = national.destination_key(s.destination_corridor, s.product_hs_code)
    return code[:6] if 6 <= len(code) <= 12 else ""


def _planning_method(s, row):
    """Name the frozen worksheet's value calculation without another shipment assessment."""
    from cepa.planning import engine

    if row.get("best_rvc_pct") is None or row.get("required_rvc_pct") is None:
        return None
    treaty, rule = engine.lookup_psr(row["corridor"], s.product_hs_code)
    flags = engine.detect_origin_contradictions(s, treaty.allowed_origin_countries)
    check = engine._evaluate_bom_math(s, treaty, rule, s.bom_lines, {flag.line_id for flag in flags})["best_rvc"]
    # The original radar omits method names. Display one only if both the
    # measurement and target match its actual row.
    if check.computed_pct == row["best_rvc_pct"] and check.required_pct == row.get("required_rvc_pct"):
        return check.method
    return None


def _planning(c, only=None):
    """Replay the founder worksheet without promoting any output to a shipment finding."""
    from cepa.formula_labels import arabic

    s = ShipmentInput.model_validate(c["shipment"])
    rows = run_multi_cepa_radar(s)["corridors"]
    title = f"{len(rows)} markets · " if only is None else ""
    title_ar = f"{len(rows)} سوقاً · " if only is None else ""
    en = [title + "Original planning model only. Assumes the same code, bill and origin claims across markets. "
          "No national classification, duty or eligibility confirmed."]
    ar = [title_ar + "نموذج التخطيط الأصلي فقط. يفترض نفس الرمز والتكاليف وادعاءات المنشأ في كل الأسواق. "
          "لا يؤكد التصنيف المحلي أو الرسم أو الأهلية."]
    for row in rows:
        if only and row["corridor"] != only:
            continue
        name = f"{row['corridor'][4:]} {row['partner_name']}"
        pct = row.get("best_rvc_pct")
        value = f" · {pct:g}%" if pct is not None else ""
        if row["qualifies_now"]:
            label = "model pass", "اجتاز النموذج"
        elif row["swaps_needed"]:
            label = "try a swap", "جرّب بديلاً"
        else:
            label = "held", "قيد المراجعة"
        en.append(f"{name}{value} · {label[0]}")
        ar.append(f"{name}{value} · {label[1]}")
        if only:
            if method := _planning_method(s, row):
                en.append(f"{method} · target {row['required_rvc_pct']:g}%")
                ar.append(f"{arabic(method)} · النسبة المطلوبة {row['required_rvc_pct']:g}%")
            if rule := row.get("rule_summary"):
                en.append(rule)
                ar.append("قاعدة النموذج · " + arabic(rule))
            if lead := row.get("top_swap_supplier"):
                en.append("Illustrative supplier lead · " + lead)
                ar.append("مورد محتمل للتخطيط · " + lead)
    if not only:
        en.append("Try “Planning market VN” for its assumptions or “Market VN” for the national check.")
        ar.append("اكتب «تخطيط سوق VN» للاطلاع على الافتراضات أو «سوق VN» للفحص المحلي.")
    return "\n".join(en), "\n".join(ar)


def market_list(c, *, planning=False):
    if not c:
        names = " · ".join(f"{k[4:]} {v.partner_name}" for k, v in TREATIES.items())
        pending = " · ".join(k[4:] for k in SIGNED_PENDING_CEPAS)
        return (f"20 corridor models\n{names}\n\n6 held for review\n{pending}\n\nSend a cost sheet to compare your materials.",
                f"20 نموذجاً للأسواق\n{names}\n\n6 قيد المراجعة\n{pending}\n\nأرسل ملف التكاليف لمقارنة المواد.")
    if planning:
        return _planning(c)

    # The compact directory avoids loading twenty national books
    # while the conversation holds its database transaction.
    from cepa.markets import directory_profile

    s = ShipmentInput.model_validate(c["shipment"])
    family = _family(s)
    en = [f"{len(TREATIES)} markets · HS family {family or 'unconfirmed'} · destination code required for each market"]
    ar = [f"{len(TREATIES)} سوقاً · فئة HS {family or 'غير مؤكدة'} · يلزم رمز محلي لكل سوق"]
    for key, t in TREATIES.items():
        label = f"{key[4:]} {t.partner_name}"
        width, width_ar = national.code_format(directory_profile(key))
        selected = key == s.destination_corridor
        en.append(f"{label} · {width}" + (" · current" if selected else ""))
        ar.append(f"{label} · {width_ar}" + (" · الوجهة الحالية" if selected else ""))
    en.append("Try “Market VN” or “Shipment example VN”. “Planning radar” compares the original 20 models separately.")
    ar.append("جرّب «سوق VN» أو «مثال شحنة VN». يقارن «رادار التخطيط» نماذج التخطيط العشرين على حدة.")
    return "\n".join(en), "\n".join(ar)


def _classify(corridor, s):
    """Navigate one official family as of today, without assuming a new entry date."""
    from cepa.market_shipment import destination_prompt

    day = as_of_today()
    family = _family(s)
    r = national.reading(corridor, family, day)
    width, width_ar = national.code_format(r)
    count = r["candidate_count"]
    key = f"HS {family} · {day.isoformat()}"
    en = [f"Classification lookup · {key} · {count} candidate items.",
          f"Confirm the {width} with your importer. Reply with it to check today's schedule."]
    ar = [f"بحث التصنيف · {key} · عدد البنود المحتملة {count}.",
          f"أكد مع المستورد {width_ar}. أرسله لمراجعة تعرفة اليوم."]
    prompt = destination_prompt(corridor)
    en.append(prompt[0])
    ar.append(prompt[1])
    extra = {"tariff": r["link"], "national_question": {
        "corridor": corridor, "prefix": family, "on": day.isoformat()}}
    if r.get("source_url"):
        extra["sources"] = [{"kind": "national", "label": r["source_title"], "url": r["source_url"]}]
    return ("\n".join(en), "\n".join(ar)), extra


def _detail(code, member, c, planning=False):
    from cepa import market_shipment

    if code in SIGNED_PENDING_CEPAS:
        return (f"{code} is on the watchlist. Check entry into force with the authority before assessing a preference.",
                f"{code} قيد المراجعة. تحقق من بدء النفاذ مع الجهة المختصة أولاً."), {}
    if code not in TREATIES:
        return ("Use “Markets” to see the country codes.", "أرسل «الأسواق» لعرض الرموز."), {}
    t = TREATIES[code]
    reference = f"{t.partner_name} · {code}\n{t.chapter_citation}\n{t.official_coo_form}"
    if not c:
        return (reference + "\nPlanning register. Send costs to test a shipment.",
                reference + "\nللتخطيط. أرسل ملف التكلفة لتقييم شحنة."), {}
    shipment = ShipmentInput.model_validate(c["shipment"])
    if planning:
        words, extra = _planning(c, code), {}
    elif not _family(shipment):
        words = ("Confirm at least six HS digits first. No national classification or duty assumed.",
                 "أكد أول ست خانات من الرمز الجمركي على الأقل. لم نفترض التصنيف المحلي أو الرسم.")
        extra = {}
    elif not market_shipment.changes_market(code, c["shipment"], member):
        # Reuse the complete trial, including the case date, conditional
        # comparisons, missing RVC, process holds and source references.
        trial = market_shipment.preview(code, shipment=shipment, member=member)
        words, extra = market_shipment.chat_result(trial)
    else:
        words, extra = _classify(code, shipment)
    return (f"Planning register · {reference}\n\n{words[0]}",
            f"سجل التخطيط · {reference}\n\n{words[1]}"), extra


def market_detail(code, c):
    from cepa.market_shipment import destination
    return _detail(*destination(code), c)[0]


def route(conv, e, command):
    from cepa import market_chat, market_shipment
    from cepa.discovery import chat as research
    if answer := research.route(conv, e):
        return answer
    if command or (e.voice and not (e.problem or e.forwarded)):
        if result := market_shipment.chat(command or e.body, conv.c):
            return result
    if command:
        if result := market_chat._reply(conv, command):
            return result
        return lookup(command, conv.c)
    if e.voice and not (e.problem or e.forwarded):
        return lookup(e.body, conv.c, markets_only=True)
    return None


def lookup(command, c, *, markets_only=False):
    """An explicit request cannot change the active workflow or authorise a recipient."""
    from cepa import market_chat, market_shipment
    if detail := market_chat.query(command, c):
        return detail
    key = command.strip().casefold().rstrip(" .?!؟")
    if key in _LIST | _PLANNING:
        return "market_radar", market_list(c, planning=key in _PLANNING)
    if match := _DETAIL.fullmatch(key):
        code, member = market_shipment.destination(match[2])
        if not code and not re.fullmatch(r"(?:uae-)?[a-z]{2}", match[2]):
            return None
        words, extra = _detail(code, member, c, planning=bool(match[1]))
        return "market_detail", words, extra
    if markets_only:
        return None
    match = re.fullmatch(r"(?:suppliers|supplier directory|directory|الموردون|الموردين|دليل الموردين)(?: ([\w .-]{1,65}))?", command)
    if match:
        return "supplier_directory", supplier_list(match.group(1) or "")
    return None
