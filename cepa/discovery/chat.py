"""Supplier research in the exporter's existing WhatsApp thread, including follow-ups."""
from __future__ import annotations

from dataclasses import replace
import json
import re

from cepa.discovery import casework
from cepa.discovery.contracts import EMIRATES, normalize
from cepa.discovery.geography import place, ambiguous_place, source_terms
from cepa.discovery.search import Need, hs_code, run
from cepa.discovery.review import brief, inspect_reply, issue_labels
from cepa.schedules import as_of_today

_LEAD = r"OBR-[A-Z]{2}-[0-9A-F]{12}"
_DETAIL = re.compile(
    r"(?P<action>vet|review|check|sources? for|evidence for|why|draft(?: (?:a )?(?:request|rfq)(?: for)?)?|"
    r"check reply|افحص|تحقق من|راجع|مصادر|لماذا|مسودة|اكتب مسودة|افحص الرد)"
    r"(?: (?:supplier|lead|المورد|مورد))? (?P<id>" + _LEAD + r"|[1-4])(?:[.?!؟])?(?:\s*[\n:]\s*(?P<reply>.+))?",
    re.I | re.S)
_START = re.compile(
    r"(?:(?:please |can you |could you |help me |i (?:want|need) (?:to )?|where can i )*"
    r"(?:(?:look for|find|discover|source|search(?: for)?|vet|screen|research|show|check|compare)"
    r"(?: and (?:vet|check|screen))?(?: me)? )?"
    r"(?:a |an |some )?(?P<pre>(?:local|uae|emirati|alternative|other|new|more|possible) )?"
    r"(?P<role>suppliers?|manufacturers?|vendors?|factories|factory|makers?|sources?)"
    r"(?: (?:of|for|(?:that|who) (?P<verb>make|manufacture|produce|supply|sell)s?))?"
    r"|(?:who (?P<who>can (?:make|manufacture|produce|supply|sell)|supplies|makes|manufactures|produces|sells)|"
    r"where (?:can|could) (?:i|we) (?:buy|source)|"
    r"find alternatives for|source me|supplier research|supplier discovery)"
    r"|(?:(?:من فضلك |هل يمكنك )?(?:ابحث|اعثر|دور|اعرض|اوجد|افحص|اريد|احتاج)(?: لي)?(?: عن)? )?"
    r"(?P<arabic>موردين|موردون|الموردين|الموردون|مصانع|المصانع|مصنعون|مصنعين|المصنعين|المصنعون|مورد|مصنع|من يصنع|من ينتج|من يمكنه تصنيع|من يورد|بدائل التوريد)"
    r"(?: (?:محليين|بديلين|جدد|بدائل))?(?: (?:من اجل|لقطعة|للمكون))?)"
    r"(?:\s+|$)(?P<terms>.*)", re.I)
_RESUME = re.compile(r"(?:more suppliers|next suppliers|more leads|المزيد من الموردين|موردين اخرين)")
_PART = re.compile(r"(?:show |check |find suppliers for |ابحث عن موردي )?(?:component|part|المكون|الجزء)\s*([1-9]|1[012])")
_TUNE = re.compile(r"all parts|whole line|all countries|manufacturers only|all suppliers here|"
                   r"كل المكونات|كل الدول|المصانع فقط|كل الموردين هنا|(?:only in|just in|فقط في|داخل)\s+(.+)")
_NOTE = re.compile(r"(shortlist lead|save lead|hide lead|احفظ المرشح|اخف المرشح)\s+([1-4])")
_HS = re.compile(r"(?:^|\s)(?:hs(?: code)?|رمز(?: التعرفة)?)\s*[:#]?\s*([0-9.]{4,17})\s*$", re.I)
_CONTROL = re.compile(
    r"\b(?:send|text|call|contact|buy now|pay|place (?:my |an )?order|approve|commit|ship to|reject|sign|"
    r"ignore|withdraw|cancel|revoke|stop|pause|order now|accept|اطلب|ارسل|اتصل|ادفع|اشتر|تواصل|اوقف|اعتمد)\b")
_BAND = {
    "stated": ("lists the requested details", "تفاصيل الطلب مذكورة"),
    "corroborated": ("details in multiple sources", "التفاصيل مذكورة في عدة مصادر"),
    "partial": ("confirm the spec", "تحقق من المواصفات"),
    "subset": ("part of the line", "جزء من البند"),
    "hold": ("on hold", "معلّق"),
}
_LINE = re.compile(r"(?:bom|line)[\s._/-]*[0-9]{1,6}")
_HELP = ("Tell me the actual component or bill line. Try “Find suppliers for 24/410 lotion pumps in India” "
         "or “Find suppliers for BOM-04”. This is research only.",
         "اذكر المكوّن أو البند المطلوب. جرّب «ابحث عن موردين لمضخات لوشن 24/410 في الهند» "
         "أو «ابحث عن موردين BOM-04». البحث فقط دون تواصل.")
_CLARIFY = {
    "clarify_measurement": ("Confirm one value for each dimension. Use 1500 ml or 1.5 ml to avoid ambiguity.",
                            "حدّد قيمة واحدة لكل قياس. اكتب 1500 مل أو 1.5 مل لتفادي الالتباس."),
    "incompatible_assembly": ("Those parts specify different connection sizes. Which finish must they share?",
                              "مقاسات الوصلات مختلفة. ما المقاس المطلوب لتوافق القطع؟"),
    "clarify_market": ("Which supplier location should I include? Name one country or emirate separately from the buyer and any exclusions.",
                       "ما موقع المورّد المطلوب؟ حدّد دولة أو إمارة واحدة بعيداً عن موقع المشتري والاستثناءات."),
    "clarify_exclusion": ("Please separate the required specification from exclusions. For example, “50 ml bottle (no PET)”.",
                          "افصل المواصفات المطلوبة عن الاستثناءات. مثال «عبوة ٥٠ مل (بدون PET)»."),
    "origin_required": ("A listing cannot establish manufacturing origin. Search by component and supplier location, then request origin evidence.",
                        "الإدراج لا يثبت منشأ التصنيع. ابحث حسب المكوّن وموقع المورد ثم اطلب دليل المنشأ."),
}
_IDENTITY = {
    "registry_active": ("Active in a government register", "تسجيل نشط في سجل حكومي"),
    "lei_active": ("Active LEI record", "سجل معرّف الكيان القانوني نشط"),
    "government_listing": ("Government listing. Verify current registration", "إدراج حكومي. تحقق من التسجيل الحالي"),
    "external_listing": ("Industry or certification listing. Verify registration", "إدراج صناعي أو شهادة. تحقق من التسجيل"),
    "inactive": ("Reported inactive", "مسجل كغير نشط"),
    "unconfirmed": ("Registration unconfirmed", "التسجيل غير مؤكد"),
}
_SCREEN = {
    "no_exact_match": ("No exact UN entity name or alias match", "لا تطابق دقيق للاسم أو بدائله في قائمة كيانات الأمم المتحدة"),
    "possible_match": ("Possible UN name match. Stop for manual review", "تشابه محتمل في قائمة الأمم المتحدة. يلزم التحقق اليدوي"),
    "stale": ("UN list out of date. Recheck", "قائمة الأمم المتحدة قديمة. أعد الفحص"),
    "unavailable": ("UN name check unavailable", "تعذّر فحص قائمة الأمم المتحدة"),
}
_STALE = ("Search for the component again to check the latest evidence. No outreach was authorised.",
          "أعد البحث عن المكوّن للتحقق من أحدث الأدلة. لم يتم اعتماد أي تواصل.")


def _location(terms):
    from cepa.discovery.parts import requires_origin
    if requires_origin(terms):
        return terms, ""
    terms = source_terms(terms)
    if ambiguous_place(terms):
        return terms, None
    post = re.fullmatch(r"(.+)\s+(?:in|from|within|في|من)\s+(.+)", terms)
    if post:
        if re.search(r"\b(?:made|manufactured|صنع|مصنوع)$", post[1]):
            return terms, ""
        found = place(post[2])
        if not found:
            from cepa.discovery.parts import _word, _clean, _ALIASES
            words = _clean(post[2]).split()
            if not words:
                return terms, None
            modifier = words[0]
            if _word(modifier) in _ALIASES or re.match(r"[0-9]", modifier):
                return terms, ""
        return post[1], found
    pre = re.fullmatch(r"(?:in|from|within|في|من)\s+(.+?)(?:\s+(?:for|of|لـ?)\s*(.*))?", terms)
    if pre:
        return pre[2] or "", place(pre[1])
    return terms, ""


def _focus(conv):
    prev = conv.db.execute(
        "SELECT body FROM ob_turns WHERE owner=? AND case_id IS ? AND role='agent' ORDER BY seq DESC LIMIT 1",
        (conv.owner, conv.key))
    for row in prev:
        entry = json.loads(row[0])
        if entry.get("tool") == "supplier_research":
            # Never leap across a rejected search, a different line or a
            # different task to resolve a positional reference.
            return entry.get("research") or {"invalid": True}
    return {}


def _notebook(conv, line):
    if not line:
        return None
    from cepa.ops_store import digest
    return digest(casework.choices(conv.db, conv.owner, conv.key).get(line, {}))


def _context(r, offset, conv):
    q = r["request"]
    return {"revision": (conv.c or {}).get("revision"), "case_id": conv.key,
            "notebook": _notebook(conv, q["line"]),
            "line": q["line"], "location": q["location"], "maker": q["manufacturer_only"],
            "component": q["component"] if not q["line"] else "", "hs": q["component_hs"],
            "search": r["search_id"], "offset": offset, "part": q["focus"],
            "more": offset + 4 < r["count"], "change": ((conv.c or {}).get("supplier_research") or {}).get("change", {}).get("id"),
            "ids": [x["id"] for x in r["leads"][:4]]}


def _roles(rows, ar):
    names = {"manufacturer": ("listed manufacturer", "مدرج كمصنّع"),
             "distributor": ("distributor", "موزّع"),
             "exporter": ("exporter", "مصدّر"),
             "unknown": ("role unconfirmed", "الصفة غير مؤكدة")}
    roles = list(dict.fromkeys(rows))
    if len(roles) > 1 and "unknown" in roles:
        roles.remove("unknown")
        return " / ".join(names[role][ar] for role in roles) + (
            " لبعض المكوّنات فقط" if ar else " for some parts only")
    return " / ".join(names[role][ar] for role in roles)


def _answer(r, *, ar=False):
    if r["clarify"]:
        return _CLARIFY[r["clarify"][0]][ar]
    count, held = r["count"], r["hold_count"]
    stated = r["counts_by_level"]["stated"] + r["counts_by_level"]["corroborated"]
    focus = r["request"]["focus"]
    if focus is not None:
        stated = r["parts"][focus]["stated"]
    countries = r["searched"]
    location = r["request"]["location"]
    place_label = (EMIRATES[location][ar] if location in EMIRATES else location) or (f"{countries} دولة" if ar else f"{countries} countries")
    if "no_public_evidence" in r["source_errors"]:
        return ("تعذرت قراءة المصادر العامة. ما زال الدليل الأصلي متاحاً." if ar else
                "I couldn’t read the public evidence. The original directory is still available.")
    if r["request"]["manufacturer_only"]:
        place_label += " · المصنّعون المدرجون فقط" if ar else " · Listed manufacturers only"
    lines = [(f"{place_label} · {count} مورد محتمل، {stated} يذكرون كل التفاصيل و{held} قيد التحقق."
              if ar else f"{place_label} · {count} {'lead' if count == 1 else 'leads'}. "
              f"{stated} {'lists' if stated == 1 else 'list'} all the requested details. {held} on hold.")]
    context = r.get("context", {})
    if context.get("incumbent_local"):
        lines.append("الموزع الحالي محلي. اكتب «فقط في الإمارات» لحصر البحث." if ar else
                     "The current distributor is local. Reply “Only in UAE” to limit the search.")
    if context.get("confirm_shared_material"):
        lines.append("تحقّق مما إذا كانت كل أجزاء التجميعة من الفولاذ المقاوم للصدأ." if ar else
                     "Please confirm whether the stainless requirement applies across the assembly.")
    if qty := context.get("units"):
        lines.append(f"الكمية المطلوبة {qty:,} وحدة. يلزم التحقق من الطاقة." if ar else
                     f"Requested quantity {qty:,} units. Capacity unconfirmed.")
    if qty := context.get("number_to_confirm"):
        lines.append(f"هل تقصد {qty:,} وحدة؟ أكّد الكمية والوحدة قبل اعتماد المواصفات." if ar else
                     f"Does {qty:,} mean units? Confirm the quantity and unit before relying on this match.")
    if len(r["parts"]) > 1:
        from cepa.discovery.review import term
        if focus is not None:
            lines.append(("المكوّن " if ar else "Part ") + str(focus + 1) + " · " +
                         term(r["parts"][focus]["key"], ar) + (" · «كل المكونات» للعودة" if ar else " · “All parts” to reset"))
        else:
            breakdown = " · ".join(f"{i+1} {term(item['key'], ar)} ({item['leads']})"
                                  for i, item in enumerate(r["parts"][:6]))
            lines.append(("أرسل «الجزء 1» لتضييق البحث. " if ar else "Reply “Part 1” to narrow the search. ") + breakdown[:300])
    if not count:
        lines.append("لم أجد دليلاً كافياً. لا يعني ذلك عدم توفر المنتج. تحقق من اسم القطعة أو رمزها."
                     if ar else "I found no supported match in these sources. Availability is unknown. Check the part name or grade.")
    for i, row in enumerate(r["leads"][:4], 1):
        summaries = [m for m in row["matches"] if not m["reason"] and focus in (None, m["part"])]
        summary = ", ".join(dict.fromkeys(m["product"][:110] for m in summaries))[:190]
        state = summaries[0]["status"] if focus is not None else row["band"]
        role = _roles((m["role"] for m in summaries), ar)
        lines.append(f"\n{i}. {row['name'][:85]} · {row['country']} · {role} · {_BAND[state][ar]}\n{summary}")
        if "assembly_only" in row["follow_up"]:
            lines.append("معروض كوحدة مجمّعة فقط." if ar else "Includes parts listed only as an assembly.")
    if count and r["leads"]:
        lines.append("\nاكتب «افحص 1» للأدلة أو «مسودة 1» للأسئلة." if ar else
                     "\nReply “Vet 1” for evidence or “Draft 1” for the questions I’d ask.")
        if r["request"]["line"]:
            lines.append("«احفظ المرشح 1» للمراجعة أو «أخف المرشح 1» من بحث البند." if ar else
                         "“Save lead 1” for review or “Hide lead 1” from this line’s research.")
        if r["page"]["offset"] + 4 < count:
            lines.append("أرسل «المزيد من الموردين» للصفحة التالية." if ar else "Reply “More suppliers” for the next four.")
    if r["searched"] < r["scope_size"] or r["source_errors"] or r["refresh"].get("failed"):
        lines.append("بعض المصادر غير متاحة." if ar else "Some sources could not be refreshed.")
    lines.append("لا إثبات للمنشأ أو القدرة. لم أتواصل مع أحد." if ar else
                 "Origin and capacity still need proof. I haven’t contacted anyone in this search.")
    return "\n".join(lines)


def _details(lead, report, ar):
    lines = [f"{lead['name']} · {lead['country']} · {lead['id']}"]
    focus = report["request"]["focus"]
    relevant = [m for m in lead["matches"] if focus in (None, m["part"])]
    lines.append(_roles((m["role"] for m in relevant if not m["reason"]), ar))
    seen = set()
    for match in relevant[:5]:
        pending = ", ".join(match["display"]["ar" if ar else "en"]["unconfirmed"])
        state = _BAND["hold" if match["reason"] else ("partial" if pending else "stated")][ar]
        from cepa.discovery.review import term
        product = match["product"]
        reference = match["reference"]
        if (product, reference) not in seen:
            lines.append(f"• {product[:110]}" + (f" · {reference[:60]}" if reference else ""))
            seen.add((product, reference))
        lines.append(f"  {term(match['key'], ar)} · {state}" + (f" ({pending[:100]})" if pending else ""))
    if "assembly_only" in lead["follow_up"] and focus is None:
        lines.append("بعض القطع مذكورة ضمن وحدة مجمّعة فقط." if ar else
                     "Some parts are only listed in an assembled product. Confirm the exact SKU.")
    if focus is None and lead["missing_parts"]:
        from cepa.discovery.review import term
        parts = [term(report["parts"][i]["key"], ar) for i in lead["missing_parts"]]
        lines.append(("الأجزاء الناقصة — " if ar else "Missing parts — ") + ", ".join(parts)[:180])
    picked = {h["source_id"] for h in relevant}
    for source in sorted(lead["sources"], key=lambda s: s["source_id"] not in picked)[:3]:
        url = source.get("record_url") or source["url"]
        if len(url) > 240:
            url = source["publisher"] + " · " + source["locator"][:100]
        prefix = ("هوية الشركة فقط · " if ar else "Company identity only · ") if source["purpose"] == "identity" else ""
        lines.append(f"{prefix}{source['title'][:90]} · {source['checked']}\n{url}")
    if "recheck_source" in lead["follow_up"]:
        lines.append("تعذر آخر تحديث. تحقق من تاريخ السجل." if ar else
                     "A source failed its latest check. Review the dated evidence.")
    if "identify_maker" in lead["follow_up"]:
        maker = "حدّد المصنع الفعلي" if ar else "Identify the actual manufacturer"
    else:
        maker = "مدرج كمصنّع. تحقق من المصنع" if ar else "Listed as a manufacturer. Verify the factory"
    lines.append(_IDENTITY[lead["identity"]][ar] + " · " + maker + ".")
    lines.append(_SCREEN[lead["risk"]["result"]][ar] + (f" · {report['screen']['edition']}" if report["screen"]["edition"] else ""))
    lines.append("يلزم فحص المالكين والقوائم المحلية والتحقق من الطاقة والمنشأ والسعر والتسليم. لم أتواصل معها."
                 if ar else "Review owners and local lists. Check capacity, origin evidence, price and delivery. No contact made.")
    return "\n".join(lines)


def _follow(conv, need, past, detail):
    idx = detail["id"].upper()
    offset = past["offset"]
    if idx.isdecimal():
        if int(idx) > len(past["ids"]):
            return _STALE
        idx = past["ids"][int(idx)-1]
    if idx not in past["ids"]:
        return _STALE
    r = run(need, selected=idx, offset=offset, limit=4)
    if past["search"] != r["search_id"]:
        return _STALE
    lead = r["selected"]
    a = detail["action"].casefold()
    if a.startswith(("draft", "مسودة", "اكتب مسودة")):
        from cepa.case_store import _fetch
        preview = brief(r, lead, _fetch(conv.db, conv.key, conv.owner) if need.line else None)
        if not preview or detail["reply"]:
            return _STALE
        return (f"Unsent draft · {lead['name']}\nReview technical details and quantities before sharing.\n\n" + preview["en"],
                f"مسودة لم ترسل · {lead['name']}\nراجع المواصفات والكميات قبل المشاركة.\n\n" + preview["ar"])
    if a in ("check reply", "افحص الرد"):
        if not need.line or not conv.c:
            return ("Choose a shipment and search a replaceable bill line before checking a reply.",
                    "اختر شحنة وابحث عن بند قابل للاستبدال قبل فحص الرد.")
        if not detail["reply"]:
            return ("Paste the supplier’s terms after “Check reply 1:” for a private pre-check.",
                    "ألصق شروط المورد بعد «افحص الرد 1:» للمراجعة الأولية.")
        from cepa.case_store import _fetch
        info = inspect_reply(case=_fetch(conv.db, conv.key, conv.owner), need=need, lead=lead,
                             text=detail["reply"], day=as_of_today())
        signals = ", ".join(issue_labels(info["flags"], False)) or "manual review"
        signals_ar = "، ".join(issue_labels(info["flags"], True)) or "مراجعة يدوية"
        if info["no_follow_up"]:
            return (f"Pre-check · {lead['name']}\n{signals}. Do not follow up on this request. "
                    "No offer recorded. Nothing was sent.",
                    f"مراجعة أولية · {lead['name']}\n{signals_ar}. لا تتابع هذا الطلب. "
                    "لم يتم تسجيل عرض أو إرسال رسالة.")
        return (f"Pre-check · {lead['name']}\n{signals}. Confirm exact specification, volume, dispatch, cost and origin. "
                "No offer recorded. Nothing was sent.",
                f"مراجعة أولية · {lead['name']}\n{signals_ar}. تحقق من المواصفات والكمية والتسليم والتكلفة والمنشأ. "
                "لم يتم تسجيل عرض أو إرسال رسالة.")
    if detail["reply"]:
        return _STALE
    en, ar = _details(lead, r, False), _details(lead, r, True)
    if need.line:
        number = past["ids"].index(idx) + 1
        en += f"\nTo review their terms privately, type “Check reply {number}:” and paste the reply."
        ar += f"\nلمراجعة الشروط على انفراد، اكتب «افحص الرد {number}:» ثم ألصق الرد."
    return en, ar


_AFTER_ITEM = re.compile(
    r"(?:(?:please |can you |could you |help me )*(?:find(?: me)?|show(?: me)?|look for|i (?:want|need)) "
    r"(?:a |an |some )?)?(?P<item>.+?) (?P<role>manufacturers?|makers?|factories|factory|suppliers?|vendors?)"
    r"(?P<region> (?:in|from|within) .+)?$")
_DIRECT_ITEM = re.compile(r"(?:please )?(?P<verb>source|find me|i need|i want|احتاج|اريد) (?:a |an )?(?P<item>.+)")
_REFERENCE = re.compile(r"source [0-9a-f]{6}(?:\s|$)")


def _request(text):
    """Resolve item-first requests without taking over a document reference,
    a named scenario, a negotiation turn or ordinary shipment intake.
    """
    if len(text) > 720 or _CONTROL.search(text) or _REFERENCE.match(text):
        return text
    if item := _AFTER_ITEM.fullmatch(text):
        # Require a noun phrase before the role. "Switch suppliers"
        # can be a part enquiry, but a sentence about switching suppliers
        # belongs to the commercial/negotiation agent.
        if re.search(r"\b(?:i|we|they|you|he|she|if|should|could|would|can|why|how|what|who|"
                     r"when|which|will|did|does|do|have|has|had|am|is|are|was|were|switching|"
                     r"changing|choosing|comparing|replace|change|choose|prefer|instead)\b", item["item"]):
            return text
        if item["item"] == "switch" and text.startswith("switch "):
            return text
        if re.match(r"(?:a |an |the |my |our )?(?:next|active|original|current|new|preferred|approved|other|more|local|uae|this|that|all|these|the)$",
                    item["item"]):
            return text
        from cepa.discovery.parts import split_parts
        if any(p.primary for p in split_parts(item["item"])):
            role = "manufacturers" if item["role"].startswith(("maker", "manufactur", "factor")) else "suppliers"
            return f"find {role} for " + item["item"] + (item["region"] or "")
    if not text.startswith("source ") and _START.fullmatch(text):
        return text
    if direct := _DIRECT_ITEM.fullmatch(text):
        from cepa.channel_input import demo
        from cepa.discovery.parts import split_parts
        raw = direct["item"]
        if demo(text) or re.match(r"(?:me |suppliers?|manufacturers?|vendors?|(?:ال)?مورد|مصنع)", raw):
            return text
        terms, area = _location(raw)
        if (direct["verb"] == "source" or area) and (any(p.primary for p in split_parts(terms))
                                                     or _LINE.fullmatch(terms)):
            if not re.search(r"\b(?:days?|deadline|delivery|shipment|documents?|offer|quote|budget|aed|usd|"
                             r"مهلة|الشحنة|الشحن|عرض|ايام|درهم)\b", text):
                return "find suppliers for " + raw
    return text


def _resolve(conv, text):
    # A line ID always resolves against this owner's latest working copy.
    # A typed, standalone component search cannot modify or select a line.
    if text in {"supplier update", "supplier updates", "any new suppliers", "what changed with suppliers",
                "تحديث الموردين", "تحديثات الموردين", "هل هناك موردون جدد", "هل يوجد موردين جدد"}:
        report = (conv.c or {}).get("supplier_research") or {}
        if report.get("status") == "recheck":
            return ("The supplier evidence is being rechecked. Search again for current results.",
                    "جارٍ تحديث أدلة المورّدين. أعد البحث للاطلاع على النتائج الحالية.")
        if not report.get("lines"):
            return ("There is no active supplier search on this shipment. Ask for a component to start one.",
                    "لا يوجد بحث نشط عن مورّدين لهذه الشحنة. حدّد مكوّناً للبحث عنه.")
        change = report.get("change")
        header = ((change["checked"] + " · " + change["en"], change["checked"] + " · " + change["ar"])
                  if change else ("Latest supplier check · " + report["checked"],
                                  "آخر فحص للمورّدين · " + report["checked"]))
        if change and (candidate := change.get("candidate")):
            from cepa.case_store import _fetch
            case = _fetch(conv.db, conv.key, conv.owner)
            if casework._paused(conv.db, conv.owner, conv.key) or case.get("seal_hash"):
                return _STALE
            need = casework.for_line(case, change["line"], casework.choices(conv.db, conv.owner, conv.key))
            # Show the ordinary ranked page starting at the changed supplier.
            # Vet, draft, save and exclude use the same current selection rules.
            offset = candidate["offset"]
            page = run(need, offset=offset, limit=4)
            if (page["edition"] != report["edition"] or page["checked"] != report["checked"]
                    or not page["leads"] or page["leads"][0]["id"] != candidate["id"]):
                return _STALE
            start = ("The updated match is first below.", "المرشّح المحدّث هو الأول أدناه.")
            words = tuple(f"{header[i]}\n{start[i]}\n\n{_answer(page, ar=bool(i))}" for i in (0, 1))
            return words, _context(page, offset, conv)
        return tuple(f"{header[i]}\n{casework.notice(report, ar=bool(i))}" for i in (0, 1))
    offset = 0
    detail = _DETAIL.fullmatch(text)
    more = _RESUME.fullmatch(text)
    narrow, tune = _PART.fullmatch(text), _TUNE.fullmatch(text)
    focus = None
    if more or detail or narrow or tune:
        past = _focus(conv)
        if not past:
            if narrow or tune:
                return None
            if detail and detail["action"].lower() in ("review", "why", "check", "راجع", "لماذا"):
                return None
            return _STALE
        if (past.get("invalid") or past.get("case_id") != conv.key
                or past.get("revision") != (conv.c or {}).get("revision")
                or past.get("notebook") != _notebook(conv, past.get("line"))):
            return _STALE
        if more:
            offset = past["offset"] + 4
        terms, line, location = past["component"], past["line"], past["location"]
        hs, maker, focus = past["hs"], past["maker"], past.get("part")
        if narrow:
            focus = int(narrow[1]) - 1
        if tune:
            if tune[1]:
                location = place(tune[1])
                if not location:
                    return _HELP
            elif text in {"all parts", "whole line", "كل المكونات"}:
                focus = None
            elif text in {"all countries", "كل الدول"}:
                location = ""
            else:
                maker = text in {"manufacturers only", "المصانع فقط"}
    else:
        if conv.c and re.search(r"\b(?:supplier|vendor|المورد|مورد)\b", text):
            from cepa.negotiation import mentions
            if mentions(conv.c, text):
                return None
        text = _request(text)
        parsed = _START.fullmatch(text)
        if not parsed:
            return None
        if re.match(r"^(?:source|sources|supplier|مورد)\s", text) and not re.match(
                r"^(?:supplier (?:discovery|research|for|of)|مورد ل|source (?:me |suppliers? ))", text):
            return None
        if _CONTROL.search(text) or len(text) > 720 or text in {"supplier", "supplier directory", "supplier reply"}:
            return None
        if re.match(r"^(?:suppliers|الموردون|الموردين)(?:\s+[\w .-]+)?$", text) and (
                not parsed["terms"] or place(parsed["terms"]) or re.fullmatch(r"[0-9.]+", parsed["terms"])):
            return None
        terms = parsed["terms"].strip()
        line, hs = "", ""
        if code := _HS.search(terms):
            hs, terms = hs_code(code[1]), terms[:code.start()].strip()
        terms, location = _location(terms)
        if code := _HS.search(terms):
            if hs:
                return _HELP
            hs, terms = hs_code(code[1]), terms[:code.start()].strip()
        if re.search(r"\b(?:hs|رمز التعرفة)\b", terms):
            return _HELP
        if location is None:
            if ambiguous_place(terms):
                return _CLARIFY["clarify_market"]
            return ("Choose a UAE or corridor source country, for example “in India”.",
                    "اختر الإمارات أو دولة من دول الممرات، مثل «في الهند».")
        if parsed["pre"] in {"uae ", "local ", "emirati "} or "محليين" in text:
            if location and location != "AE" and location not in EMIRATES:
                return _HELP
            location = location or "AE"
        maker = (parsed["role"] in {"manufacturers", "manufacturer", "makers", "maker", "factories", "factory"}
                 or (parsed["who"] or "").removeprefix("can ").rstrip("s") in {"make", "produce", "manufacture"}
                 or parsed["verb"] in {"make", "produce", "manufacture"}
                 or parsed["arabic"] in {"مصانع", "المصانع", "مصنعون", "مصنعين", "المصنعين", "المصنعون", "مصنع", "من يصنع", "من ينتج", "من يمكنه تصنيع"})
        if parsed["arabic"] and terms.startswith("ل") and len(terms.split(" ")[0]) > 3:
            terms = terms[1:]
            if terms.startswith("ل"):
                terms = "ا" + terms
        if terms in {"this", "for this", "this part", "the current component", "this component", "this line", "the component", "the current line",
                     "this shipment", "this item", "هذا المكون", "هذا البند", "هذه الشحنة", "البند", "هذا", "هذه القطعة", "المكون الحالي"}:
            terms = ""
    if conv.c and (line or not terms or _LINE.fullmatch(terms) or any(
            row["line_id"].casefold() == terms.casefold() for row in conv.c["original_shipment"]["bom_lines"])):
        from cepa.case_store import _fetch
        case = _fetch(conv.db, conv.key, conv.owner)
        if casework._paused(conv.db, conv.owner, conv.key) or case.get("seal_hash"):
            return ("The shipment is paused or sealed. I can research a separate component.",
                    "الشحنة متوقفة أو مختومة. يمكنني البحث عن مكوّن مستقل.")
        rows = casework.permitted_lines(case)
        if terms and not line:
            token = re.sub("[ ./_-]", "", terms.casefold())
            exact = [r["line_id"] for r in rows if re.sub("[ ./_-]", "", r["line_id"].casefold()) == token]
            if len(exact) != 1:
                return ("That line is missing or locked. Choose a replaceable component on the current bill.",
                        "البند غير موجود أو غير قابل للاستبدال. اختر مكوّناً مسموحاً باستبداله.")
            line = exact[0]
        if not line:
            if not rows:
                return _HELP
            if len(rows) != 1 and not case.get("target_line_id"):
                ids = ", ".join(r["line_id"] for r in rows[:8] if _LINE.fullmatch(r["line_id"].casefold()))
                return ("Which replaceable line should I check? " + ids, "أي بند قابل للاستبدال تريد فحصه؟ " + ids)
            line = case.get("target_line_id") or rows[0]["line_id"]
        need = casework.for_line(case, line, casework.choices(conv.db, conv.owner, conv.key),
                                 location=location, manufacturer_only=maker)
        if hs and hs != need.hs:
            return ("That HS code differs from the bill. Check the component before continuing.",
                    "الرمز يختلف عن البند. تحقق من المكوّن أولاً.")
    elif not terms or _LINE.fullmatch(terms):
        return _HELP
    else:
        need = Need(terms, hs, location=location, manufacturer_only=maker)
    if focus is not None:
        need = replace(need, focus=focus)
    if detail:
        words = _follow(conv, need, past, detail)
        return _STALE if words == _STALE else (words, past)
    from cepa.discovery.refresh import instruct
    instruct()
    report = run(need, limit=4, offset=offset)
    if more and (past["search"] != report["search_id"] or not report["leads"]):
        return _STALE
    return (_answer(report), _answer(report, ar=True)), _context(report, offset, conv)


def reply_turn(conv, e):
    """Contain pasted supplier words, including malformed or stale references."""
    from cepa import channel_store
    from cepa.channel_input import research_reply, research_header
    if not research_reply(e.text):
        return False
    # Keep a receipt, not the supplier's private terms, in the chat history.
    channel_store.record(conv.db, conv.owner, conv.key, "exporter", {
        "en": "Private supplier reply check", "ar": "فحص خاص لرد المورد",
        "voice": e.voice, "forwarded": e.forwarded,
    })
    words = ("Type “Check reply 1:” followed by the supplier’s terms. No offer or decision changed.",
             "اكتب «افحص الرد 1:» ثم شروط المورّد. لم يتغيّر أي عرض أو قرار.")
    context = {}
    if e.user_command and not e.action:
        prefix = re.split(r"[:：\r\n]", e.text.strip(), maxsplit=1)
        text = (research_header(prefix[0]) or "").strip()
        if len(prefix) == 2 and prefix[1].strip():
            text += ":" + prefix[1]
        match = _DETAIL.fullmatch(text)
        if match and match["action"] in {"check reply", "افحص الرد"}:
            try:
                answer = _resolve(conv, text)
            except ValueError:
                answer = _STALE
            if answer:
                if isinstance(answer[0], tuple):
                    words, context = answer[0], {"research": answer[1], "reply_check": True}
                else:
                    words = answer
    conv.say(*words, tool="supplier_research", read_only=True, **context)
    return True


def route(conv, e):
    if e.forwarded or e.problem or e.action or e.file is not None or not (e.user_command or e.voice):
        return None
    text = normalize(e.body.strip(" .!؟?")).strip()
    if not text or len(text) > 5000:
        return None
    if "\n" in text:
        return None
    try:
        answer = _resolve(conv, text)
    except ValueError:
        answer = _STALE
    if answer:
        if isinstance(answer[0], tuple):
            return "supplier_research", answer[0], {"research": answer[1]}
        return "supplier_research", answer, {}
    return None


def note_turn(conv, e):
    """Only a typed instruction from the exporter can edit their research notes.

    No contact entitlement changes. Use exactly the case, search edition,
    exclusions and ordering from the immediately preceding answer.
    """
    from cepa import channel_store, ops_store
    from cepa.case_store import _fetch
    from cepa.discovery.api import Pick, decide

    cmd = _NOTE.fullmatch(normalize(e.body.strip(" .!?؟")))
    if not cmd or e.action or e.problem or e.file is not None or not e.user_command:
        return False
    channel_store.record(conv.db, conv.owner, conv.key, "exporter", e.display())
    previous = _focus(conv)
    if (not previous.get("line") or not conv.c or not conv.key or previous.get("case_id") != conv.key
            or previous.get("revision") != conv.c.get("revision") or int(cmd[2]) > len(previous["ids"])
            or previous.get("notebook") != _notebook(conv, previous.get("line"))):
        conv.say("Search a replaceable bill line first. I haven’t changed your list.",
                 "ابحث أولاً عن بند قابل للاستبدال. لم أغيّر القائمة.", tool="supplier_research", read_only=True)
        return True
    case = _fetch(conv.db, conv.key, conv.owner)
    if (case.get("correction") or case.get("seal_hash") or casework._paused(conv.db, conv.owner, conv.key)):
        conv.say("This shipment is read-only for research. I haven’t changed the list.",
                 "البحث للقراءة فقط في هذه الشحنة. لم أغيّر القائمة.", tool="supplier_research", read_only=True)
        return True
    key = previous["ids"][int(cmd[2])-1]
    def need():
        n = casework.for_line(case, previous["line"], casework.choices(conv.db, conv.owner, conv.key),
                              location=previous["location"], manufacturer_only=previous["maker"])
        return replace(n, focus=previous.get("part"))
    action = "exclude" if cmd[1] in {"hide lead", "اخف المرشح"} else "shortlist"
    try:
        report = run(need(), selected=key, offset=previous["offset"], limit=4)
        item = report["selected"]
        if (report["search_id"] != previous["search"] or item["holds"] or
                [f["id"] for f in report["leads"]] != previous["ids"]):
            raise ValueError("Recheck the current supplier ordering.")
        choice = Pick(line=previous["line"], lead=key, edition=report["edition"], evidence=item["fingerprint"],
                      location=previous["location"], manufacturer_only=previous["maker"], focus=previous.get("part"),
                      search_id=previous["search"])
        ops_store.ensure(conv.db, conv.owner)
        decide(conv.db, owner=conv.owner, case=case, action=action, choice=choice, day=as_of_today())
    except (ValueError, PermissionError):
        conv.say(*_STALE, tool="supplier_research", read_only=True)
        return True
    # Invalidate any already-open desk form in the same transaction.
    ops_store.record(conv.db, conv.owner, "action", {
        "tool": "suppliers", "action": action, "revision": conv.c["revision"],
        "fingerprint": ops_store.digest([action, choice.model_dump(), e.mid]),
    }, case_id=conv.key)
    label = item["name"][:90]
    if action == "exclude":
        report = run(need(), limit=4)
        intro = (f"I hid {label} from this line’s research. The contact rules are unchanged.",
                 f"أخفيت {label} من بحث هذا البند فقط. لم تتغير صلاحيات التواصل.")
        context = _context(report, 0, conv)
        reply = [intro[ar] + "\n\n" + _answer(report, ar=ar) for ar in (False, True)]
    else:
        context = _context(report, previous["offset"], conv)
        reply = (f"I saved {label} for review on {previous['line']}. No contact or approval. Review your list in Supplier directory.",
                 f"حفظت {label} لمراجعة البند {previous['line']}. لا تواصل ولا موافقة. راجع القائمة في دليل المورّدين.")
    conv.say(*reply, tool="supplier_research", research=context, read_only=False,
             research_note={"lead": key, "action": action, "line": previous["line"]})
    return True
