"""A read-only destination investigation within the current conversation."""
from __future__ import annotations

from datetime import date
import json
import re

from cepa import national, schedules, import_duty
from cepa.treaties import TREATIES, SIGNED_PENDING_CEPAS

MARKETS={**TREATIES,**SIGNED_PENDING_CEPAS}
ALIASES={
 "IN":"india|الهند","AU":"australia|استراليا|أستراليا","TR":"turkey|turkiye|türkiye|تركيا",
 "MY":"malaysia|ماليزيا","ID":"indonesia|اندونيسيا|إندونيسيا","KR":"south korea|korea|كوريا|كوريا الجنوبية",
 "VN":"vietnam|viet nam|فيتنام","CL":"chile|تشيلي","NZ":"new zealand|نيوزيلندا","JO":"jordan|الأردن|الاردن",
 "RS":"serbia|صربيا","MU":"mauritius|موريشيوس","CR":"costa rica|كوستاريكا","GE":"georgia|جورجيا",
 "KH":"cambodia|كمبوديا","AZ":"azerbaijan|أذربيجان|اذربيجان","UA":"ukraine|أوكرانيا|اوكرانيا",
 "IL":"israel|إسرائيل|اسرائيل","EAEU":"kazakhstan|eaeu|كازاخستان|الاتحاد الاقتصادي الأوراسي",
 "CD":"drc|dr congo|democratic republic of the congo|الكونغو الديمقراطية",
 "KE":"kenya|كينيا","PH":"philippines|الفلبين","NG":"nigeria|نيجيريا","GA":"gabon|الغابون",
 "SL":"sierra leone|سيراليون","CF":"central african republic|أفريقيا الوسطى",
}
QUERY=re.compile(r"\b(?:tariffs?|duty|duties|hs code|import rate|preference rate|tariff line|"
                 r"رسوم|الرسوم|تعرفة|تعريفة|التعرفة|التعريفة|الجمركية|الرسم الجمركي|الرمز الجمركي)\b")
OTHER=re.compile(r"\b(?:actuals?|actually paid|paid|payment|receipt|assessment|previous|buyer|supplier|quote|margin|"
                 r"stop|revoke|cancel|approve|send|submit|pause|pay|withdraw|sign|"
                 r"المورد|المدفوعة|دفعنا|الفعلية|المشتري|توقف|أرسل|الغ|ألغ|اعتمد|وافق|إيصال)\b")
# Do not concatenate a standalone year to an HS code, silently use today for
# "next April", or confuse an ambiguous two-digit date with a suffix. Only
# unambiguous ISO dates enter the national calendar. Dotted HS groups stay valid.
CALENDAR=re.compile(
    r"(?<![.\d-])(?:19|20|21)\d{2}(?![.\d-])|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|"
    r"\b(?:next|last|this|in)\s+(?:\d+\s+)?(?:years?|quarters?|months?|weeks?|days?)\b|"
    r"\b(?:tomorrow|yesterday|tonight|mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|"
    r"thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?! (?:i|we|you|my|our|it|the|this|that)\b)|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"غدا|غد|أمس|امس|المقبل|المقبلة|القادم|القادمة|الماضي|الماضية|"
    r"يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)\b")
IMPORT_DATE=re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
FAMILY=re.compile(r"(?<!\w)(?:hs\s*)?(\d{4}(?:[.\- ]?\d){2,8})(?![\d.])")


def _market(term):
    word=term.strip().upper().removeprefix("UAE-")
    if word=="KZ":
        word="EAEU"
    key="UAE-"+word
    return key if key in MARKETS else None


def _ask(en,ar):
    return "market_detail",(en,ar),{}


def _date(value):
    return schedules.calendar_day(value) if value else schedules.as_of_today()


def _resolve(corridor,code,on):
    detail=national.reading(corridor,code,on)
    state=detail["state"]
    prefix=detail["code"]
    partner=MARKETS[corridor].partner_name
    headline=f"{partner} · {corridor} · {on}"
    if prefix:
        headline+=f"\nHS {detail['display_code']}"
    en=[headline]
    ar=[headline]
    extra={"tariff":detail["link"]}
    refs=[]
    if detail["source_url"]:
        refs.append({"kind":"national","label":detail["source_title"],"url":detail["source_url"]})
    jordan=detail.get("jordan")
    if state in {"classification","unknown","locator","collision"} and not jordan:
        digits=detail["digits"]
        count=detail["candidate_count"]
        if count:
            en.append(f"{count} indexed national code(s) under {prefix[:6]}.")
            ar.append(f"رموز محلية مفهرسة ضمن {prefix[:6]} · {count}.")
            sample=" · ".join(detail["possible_codes"][:4])
            en.append(sample)
            ar.append(sample)
        if state!="classification":
            en.append(detail["next"][0])
            ar.append(detail["next"][1])
        if state!="collision" and not (state=="unknown" and len(prefix)>=digits):
            if detail["country"] in {"JO","NZ"}:
                name, name_ar = national.code_format(detail)
                en.append(f"Reply with the {name} confirmed by your importer.")
                ar.append(f"أرسل {name_ar} وفق تأكيد المستورد.")
            elif detail["country"]=="IL":
                en.append("Reply with all ten digits. Include the slash and check digit if shown by the importer.")
                ar.append("أرسل الأرقام العشرة كاملة وأضف الشرطة المائلة ورقم التحقق إن أظهرهما المستورد.")
            elif detail["country"]=="CR":
                en.append("Reply with the 10-digit treaty code or the exact 12-digit TICA item from the importer.")
                ar.append("أرسل رمز الاتفاقية من 10 أرقام أو بند TICA المكوّن من 12 رقماً من المستورد.")
            else:
                en.append(f"Reply with the full {digits}-digit destination code from the importer. I won’t guess the suffix.")
                ar.append(f"أرسل رمز الوجهة الكامل من المستورد المكون من {digits} خانات. لن أفترض اللاحقة.")
            extra["national_question"]={"corridor":corridor,"prefix":prefix[:6],"on":on.isoformat()}
    else:
        pct=detail["preference_pct"]
        if pct is not None:
            english,arabic=national.market_sources.duty_sentence(detail)
            en.append(english)
            ar.append(arabic)
            if detail["base_pct"] is not None and not detail.get("general_comparison_supported"):
                base=detail["base_pct"]
                en.append(f"Reference {base:g}% before other charges. No current saving assumed.")
                ar.append(f"المرجع {base:g}٪ قبل الرسوم الأخرى. لم أفترض أي وفر فعلي.")
        en.append(detail["next"][0])
        ar.append(detail["next"][1])
        if detail.get("check_digit_confirmed") is False:
            extra["national_question"]={"corridor":corridor,"on":on.isoformat(),"prefix":prefix[:6]}
        if detail.get("quota"):
            q=detail["quota"]
            if q["scheduled_kg"] is not None:
                amount=f"{q['scheduled_kg']:,}"
                count=len(q["pooled_codes"])
                en.append(f"Annex B lists {amount} kg for {q['period']}"
                          + (f" shared by {count} codes." if count>1 else ".")
                          + " Ask the importer for allocation and remaining balance.")
                ar.append(f"ينص الملحق ب على {amount} كغ للفترة {q['period']}"
                          + (f" مشتركة بين {count} رمزاً." if count>1 else ".")
                          + " اطلب من المستورد إثبات التخصيص والرصيد المتبقي.")
            refs.insert(0,{"kind":"quota","label":"Annex B · quota","url":detail["quota"]["url"]})
    if nz:=detail.get("nz"):
        item=nz["item"]
        assigned=nz["customs_code"]+item["letter"]
        if nz["issue"] in ("letter","code"):
            printed=nz["printed_code"]+nz["printed"]["letter"]
            en.append(f"Customs {assigned} · printed {printed}.")
            ar.append(f"الجمارك {assigned} · المطبوع {printed}.")
        elif nz["issue"]=="section":
            en.append("Section number conflict between Customs and the printed tariff.")
            ar.append("يختلف رقم القسم بين سجل الجمارك والتعرفة المطبوعة.")
        elif nz["issue"]=="supplied_letter":
            en.append("You supplied "+nz["supplied"]+". Customs lists "+assigned+".")
            ar.append("أرسلت الحرف "+nz["supplied"]+". تعرض الجمارك الرمز "+assigned+".")
            extra["national_question"]={"corridor":corridor,"prefix":prefix[:6],"on":on.isoformat()}
        elif not nz["issue"]:
            en.append(assigned+" · "+item["label"])
            ar.append(assigned+" · "+item["label"])
            rule=nz["psr"]
            if rule and rule["structured"]:
                en.append("HS "+rule["key"]+" · "+rule["rule"]+".")
                ar.append("HS "+rule["key"]+" · "+rule["rule"]+".")
                if rule.get("fob"):
                    percent=rule["exw"]
                    en.append(f"The ex-works RVC alternative is {percent}%. Origin still needs evidence.")
                    ar.append(f"بديل القيمة الإقليمية بسعر المصنع {percent}٪. يلزم إثبات المنشأ.")
            if item.get("levies"):
                codes=", ".join(sorted({r["type"] for r in item["levies"]}))
                en.append(f"Check separate levies ({codes}).")
                ar.append(f"راجع الرسوم المنفصلة ({codes}).")
        # Use an openable government PDF before the machine-readable archive.
        refs=[]
        for src in [*nz["sources"],*(nz["psr"] or {}).get("sources",())]:
            if src["page"] and all(s["url"]!=src["url"] for s in refs):
                refs.append({"kind":"national","label":src["title"],"url":src["url"]})
    if terms:=detail.get("vietnam"):
        status=terms["status"]
        if status in ("published","overpayment_review") and not detail["line_verified"]:
            en.append(f"Decree 143 lists {terms['term']}% for {terms['decree_year']}. "
                      "Matched to Annex 2A-b. Individual line review is outstanding.")
            ar.append(f"أورد المرسوم 143 نسبة {terms['term']}٪ لعام {terms['decree_year']}. "
                      "طابقت النسبة الملحق 2A-b وتبقى المراجعة الفردية للبند.")
        if status in ("published","overpayment_review"):
            rule=national.vietnam.psr_note(terms)
            en.append(rule[0])
            ar.append(rule[1])
            legal=terms["origin"]["candidates"][0]["sources"]
            src=next(s for s in legal if s["id"]=="U-VN")
            refs.append({"label":"CEPA · Annex 3A", "kind":"rule", "url":src["url"]})
        for eng,ara in detail.get("guidance",[]):
            en.append(eng)
            ar.append(ara)
        if detail["general_comparison_supported"]:
            rate=terms["general"]["term_pct"]
            delta=terms["general"]["difference_points"]
            en.append(f"General duty {rate}% · gap {delta:g} percentage points before other charges.")
            ar.append(f"الرسم العام {rate}٪ · الفرق {delta:g} نقطة مئوية قبل الرسوم الأخرى.")
        if terms["general"]["lower_general"] or detail["general_comparison_supported"]:
            refs.extend({"label":src["title"], "kind":"national", "url":src["url"]}
                        for src in (terms["general"]["selected"]["source"],terms["general"]["treatment"]))
        refs.insert(0,{"kind":"national","label":"Vietnam · Decree 143","url":terms["gazette"]["url"]})
    note=detail.get("import_duty")
    if note:
        for eng,ara in detail.get("guidance",[])[:3]:
            en.append(eng)
            ar.append(ara)
        if note.get("sources"):
            primary=import_duty.primary_source(note)
            refs=[primary]+[s for s in refs if s["url"]!=primary["url"]]
        if note.get("withdrawn"):
            extra["national_question"]={"corridor":corridor,"prefix":prefix[:6],"on":on.isoformat()}
    if jordan:
        en.append(jordan["note"][0])
        ar.append(jordan["note"][1])
        observed=next((x for x in jordan["candidates"] if x["code"]==prefix),None)
        if observed:
            en.append("Search description · "+observed["label_en"])
            ar.append("وصف البحث · "+observed["label_ar"])
        for entry in jordan["printed"]:
            if all(s["url"]!=entry["source_url"] for s in refs):
                refs.append({"label":"Annex 2A · "+str(entry["page"]),"kind":"national","url":entry["source_url"]})
        for src,name in zip(next(iter(jordan["sources"].values())),("Jordan Customs","Integrated tariff")):
            if all(s["url"]!=src["source_url"] for s in refs):
                refs.append({"label":name,"kind":"classification","url":src["source_url"]})
    if detail.get("portal_candidates") and state!="portal":
        en.append("Jordan Customs lists separate 11-digit identifiers. Confirm the exact current item and declaration format.")
        ar.append("تعرض الجمارك الأردنية معرّفات منفصلة من ١١ خانة. أكد البند الحالي وصيغة البيان.")
        refs.append({"label":"Jordan Customs","url":detail["portal_candidates"][0]["source_url"],"kind":"classification"})
    conflict=next((x for x in detail.get("portal_candidates",[]) if x["potential_conflict"]),None)
    if conflict:
        en.append("The undated customs display may differ from the agreement base. Obtain a dated duty calculation from the importer.")
        ar.append("قد يختلف الرسم المعروض بلا تاريخ عن أساس الاتفاقية. اطلب من المستورد احتساباً مؤرخاً للرسوم.")
        refs.append({"label":"Integrated tariff","url":conflict["integrated"]["source_url"],"kind":"classification"})
    if cr:=detail.get("costa_rica"):
        if not cr["filing"] and cr["candidates"] and state not in ("excluded","before_entry"):
            extra["national_question"]={"corridor":corridor,"prefix":prefix,"on":on.isoformat()}
            en.append("Reply with the matching 12-digit TICA code to check filing evidence.")
            ar.append("أرسل رمز TICA المطابق من 12 رقماً للتحقق من دليل التصريح.")
    if (jo_entry:=detail.get("jo_shipment")) and detail["origin_test_supported"]:
        en.append("One common heading rule supports a shipment origin test only. No automatic link to a treaty code, GAFTA or CEPA price.")
        ar.append("قاعدة واحدة للبند تتيح فحص منشأ الشحنة فقط. لا ربط تلقائياً برمز الاتفاقية أو رسم المنطقة العربية أو الشراكة.")
        for src in jo_entry["sources"][:2] + jo_entry["rule"]["sources"]:
            if all(s["url"]!=src["url"] for s in refs):
                refs.append({"label":src["title"],"kind":"national","url":src["url"]})
    for english,arabic in national.market_sources.answers(detail):
        if english not in en:
            en.append(english)
            ar.append(arabic)
    # The integrated-tariff display is not itself a treaty classification.
    # Keep its existing portal references separate from clearance instructions.
    if state!="portal" and detail["country"] in national.market_sources.READERS and detail["country"]!="NZ":
        if v:=detail.get("eaeu"):
            if v["issue"]=="election":
                en.append("Where will the goods be used? Reply “Kazakhstan only” or “onward movement”.")
                ar.append("أين ستستخدم البضاعة؟ أجب «كازاخستان فقط» أو «نقل لاحق».")
                extra["national_question"]={"corridor":corridor,"on":on.isoformat(),"code":prefix,
                    "prefix":prefix[:6],"purpose":"circulation","edition":detail["version"]}
            elif v["successors"]:
                extra["national_question"]={"corridor":corridor,"on":on.isoformat(),"prefix":prefix[:6]}
        extra_refs=national.market_sources.evidence(detail)
        if extra_refs and detail["country"] in {"TR","CD","AZ","EAEU","IL","UA","MU","KH"}:
            # Send the operative row or the source of the blocking charge,
            # ahead of the historical offer. Keep the offer in the evidence.
            refs = extra_refs[:1] + [r for r in refs if r["url"]!=extra_refs[0]["url"]]
        for item in extra_refs:
            if all(s["url"]!=item["url"] for s in refs):
                refs.append(item)
    if refs:
        en.append(refs[0]["url"])
        ar.append(refs[0]["url"])
        extra["sources"]=refs
    return "market_detail",("\n".join(en),"\n".join(ar)),extra


def _reply(conv,command):
    """Use only an immediately preceding question in this case, for ten minutes."""
    where=command.casefold().strip(" .!?؟")
    local=where in {"kazakhstan only","kz only","only in kazakhstan","كازاخستان فقط","فقط في كازاخستان"}
    onward=where in {"onward","onward movement","other member","نقل لاحق","نقل إلى دولة أخرى"}
    suffix_market="UAE-IL" if "/" in command else "UAE-NZ"
    candidate,letter=national.destination_key(suffix_market,command)
    if not (local or onward) and (not candidate or not 6<=len(candidate)<=12):
        return None
    row=conv.db.execute("""SELECT role,body,at FROM ob_turns WHERE owner=? AND case_id IS ?
                 ORDER BY seq DESC LIMIT 1""",(conv.owner,conv.key)).fetchone()
    if not row or row["role"]!="agent":
        return None
    import time
    last=json.loads(row["body"])
    q=last.get("national_question")
    if not q or row["at"]<time.time()-600:
        return None
    if local or onward:
        if q.get("purpose")!="circulation" or q["corridor"]!="UAE-EAEU":
            return None
        detail=national.reading(q["corridor"],q["code"],_date(q["on"]))
        item=detail.get("eaeu")
        if not item or item["issue"]!="election" or detail["version"]!=q["edition"]:
            return _ask("The tariff evidence changed. Repeat the lookup.","تغيّرت التعرفة. أعد البحث.")
        lead=f"KZ · {q['code']} · {q['on']}\n"
        if local:
            phrase=("Ask the importer to confirm conditional release, end use and restrictions under Article 3. Compare the Kazakhstan route separately with EPA duty.",
                    "اطلب من المستورد تأكيد الإفراج المشروط والاستخدام والقيود وفق المادة 3. قارن مسار كازاخستان برسم الاتفاقية بصورة مستقلة.")
        else:
            phrase=("Keep the conditional WTO rate out of the onward plan. Check union release, transit and origin proof. If already released conditionally, confirm any duty adjustment and clearance before moving the goods.",
                    "استبعد رسم منظمة التجارة المشروط من خطة النقل. راجع الإفراج والعبور والمنشأ. إن تم الإفراج المشروط فراجع تسوية الرسم والتصريح قبل النقل.")
        doc=item["wto"]["sources"][1]
        link="\n"+doc["url"]
        return "market_detail",(lead+phrase[0]+link,lead+phrase[1]+link),{"tariff":detail["link"],
            "sources":national.market_sources.evidence(detail)}
    if letter and q["corridor"]!=suffix_market:
        return None
    reply=candidate+(letter or "")
    if q["prefix"] and not reply.startswith(q["prefix"]):
        return _ask("That is another HS family. Send the market and full code together to change the search.",
                    "هذا رمز لفئة مختلفة. أرسل السوق والرمز الكامل معاً لتغيير البحث.")
    return _resolve(q["corridor"],reply,_date(q["on"]))


def _check_format():
    return _ask("Use an Israeli 10-digit code followed by a slash and one check digit only when printed.",
                "أرسل الرمز الإسرائيلي المكوّن من عشرة أرقام وأضف الشرطة المائلة ورقم تحقق واحداً فقط إن كان مطبوعاً.")


def query(text,case):
    """A lookup never selects a product code or applies terms to a live shipment."""
    text=text.strip().casefold().translate(national.DIGITS).rstrip(".?!؟ ")
    if not text or len(text)>260 or "\n" in text or OTHER.search(text):
        return None
    from cepa import import_surveillance, market_value
    if result := import_surveillance.message(text):
        return result
    if result:=market_value.message(text):
        return result
    if result:=national.origin_math.message(text):
        return result
    from cepa import levy_chat
    if reply:=levy_chat.query(text,case):
        return reply
    dates=IMPORT_DATE.findall(text)
    body=IMPORT_DATE.sub(" ",text)
    # A dotted ten-digit IL key can end in “.00/7”. Only shield a
    # complete check-digit key from the ambiguous calendar detector.
    calendar_body=re.sub(r"(?<![\w.-])\d{4}(?:[. -]?\d){6}\s*/\s*\d(?![\w/])", " ", body)
    if (QUERY.search(text) or re.match(r"^(?:market|corridor|سوق)\s+",text)) and (
            len(dates)>1 or CALENDAR.search(calendar_body) or re.search(r"(?:\d{1,2}[./-]){2}(?:19|20|21)\d{2}\b",body)):
        return _ask("Give the import date as YYYY-MM-DD and the HS code separately. Duty can change within a year.",
                    "أرسل تاريخ الاستيراد بصيغة YYYY-MM-DD والرمز الجمركي بشكل منفصل. قد تتغير التعرفة خلال العام.")
    command=re.fullmatch(r"(?:market|corridor|tariff|duty|سوق|تعرفة|الرسوم)\s+((?:uae-)?(?:[a-z]{2}|eaeu))"
                         r"\s+(?:hs\s*)?(\d[\d. -]*?(?:[a-z]|/\s*\d)?)(?:\s+(?:on\s+)?(\d{4}-\d{2}-\d{2}))?",text)
    shipment=(case or {}).get("shipment",{})
    if command:
        market=_market(command[1])
        requested=command[3]
        code,letter=national.destination_key(market,command[2])
        code+=letter or ""
        if "/" in command[2] and not letter:
            return _check_format()
        if not market or not 6<=len(code)<=12:
            return _ask("Send a market and its full code, for example “Market VN 33049920”.",
                        "أرسل السوق والرمز الكامل مثلاً «سوق VN 33049920».")
    else:
        if not QUERY.search(text) and not re.match(r"^(?:market|corridor|سوق)\s+(?:uae-)?(?:[a-z]{2}|eaeu)\s+\d",text):
            return None
        requested=dates[0] if dates else None
        destinations={"UAE-"+k for k,words in ALIASES.items() if re.search(r"(?<!\w)(?:ب|ل)?(?:"+words+r")(?!\w)",body)}
        # Avoid e.g. the preposition ‘in’ becoming India.
        for match in re.finditer(r"\b(?:uae-|market |سوق )([a-z]{2}|eaeu)\b",body):
            if target:=_market(match[1]):
                destinations.add(target)
        captures=list(FAMILY.finditer(body))
        codes=[national.normal_code(x[1]) for x in captures]
        if not destinations and not codes:
            return None
        if len(destinations)>1 or len(codes)>1 or re.search(r"\b(?:aed|usd|دولار|درهم)\b",body):
            return _ask("Check one destination and code at a time. Enter the customs value separately in Tariff explorer.",
                        "راجع سوقاً ورمزاً واحداً في كل مرة. أدخل القيمة الجمركية منفصلة في مستكشف التعرفة.")
        market=next(iter(destinations),shipment.get("destination_corridor"))
        if market not in MARKETS:
            return _ask("Name the importing country with the HS code. For example, “Tariff CL 84818090”.",
                        "اذكر بلد الاستيراد مع الرمز، مثل «تعرفة CL 84818090».")
        if "/" in body and (market!="UAE-IL" or not codes or body.count("/")!=1):
            return _check_format()
        if not codes:
            code,letter=national.destination_key(market,shipment.get("product_hs_code"))
            code+=letter or ""
            if market!=shipment.get("destination_corridor"):
                code=code[:6]
        else:
            code=codes[0]
            tail=body[captures[0].end():]
            if "/" in body:
                suffix=re.match(r"\s*/\s*(\d)(?![\w/]|[.\- ]\d|\s+\d)",tail)
                if len(code)!=10 or not suffix:
                    return _check_format()
                code+="/"+suffix[1]
            elif market=="UAE-IL" and re.match(r"(?:[a-z]|[.-]\w|\s+\d)",tail):
                return _check_format()
            if market=="UAE-NZ":
                # Do not discard a mismatched letter or extra suffix in natural
                # language. A spaced English word is not a statistical key.
                suffix=re.match(r"(?:[ .-]?)([a-z])(?!\w)",tail)
                if suffix and len(code)==10:
                    code+=suffix[1].upper()
                elif re.match(r"(?:[a-z]|[.-]\w|\s+\d)",tail):
                    return _ask("Send the ten digits and optional NZ check letter together.",
                                "أرسل الأرقام العشرة مع حرف التحقق النيوزيلندي الاختياري.")
    try:
        on=_date(requested)
    except ValueError:
        return _ask("Check the calendar date and use YYYY-MM-DD.","راجع التاريخ واستخدم الصيغة YYYY-MM-DD.")
    return _resolve(market,code,on)
