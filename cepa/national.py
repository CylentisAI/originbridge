"""A common evidence contract for WhatsApp, cases, planning, MCP and research.

A national-code match, a checked rule text, a tariff comparison and a passing
shipment are four separate findings. Only the existing supported shipment
screens can initiate a rescue or approve a draft. Nothing here files a claim.
"""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache
from decimal import Decimal
from copy import deepcopy
from urllib.parse import urlencode

from cepa import market_sources
from cepa import national_data as catalog, national_rates as rates, schedules as core, import_duty, vietnam, new_zealand, origin_math

DIGITS=str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹","01234567890123456789")
HINTS={
 "pending":("Watchlist only. Check entry and implementing law before pricing.",
            "سوق قيد المتابعة. تحقق من النفاذ والتنفيذ قبل التسعير."),
 "source_warning":("This printed item has an unusual length. No replacement code or duty was assumed.",
                    "طول هذا البند المطبوع غير معتاد. لم نفترض رمزاً بديلاً أو رسماً."),
 "portal":("Jordan Customs displays this item under an 11-digit identifier. Confirm its concordance with the ten-digit agreement schedule and the required declaration format.",
           "تعرض الجمارك الأردنية هذا البند بمعرّف من ١١ خانة. تأكد من مطابقته لجدول الاتفاقية ذي العشر خانات ومن صيغة البيان المطلوبة."),
 "classification":("Confirm the full destination code. A six-digit family or a single search result cannot supply a suffix.",
                   "أكد الرمز الوطني الكامل. لا تكفي ست خانات أو نتيجة بحث واحدة لإضافة اللاحقة."),
 "withdrawn":("The notified classification changed. Check the listed replacements with the importer. No substitute was selected.",
              "تغيّر التصنيف في الإخطار. تحقق من البنود البديلة مع المستورد. لم نختر أي بديل."),
 "levy_reference":("A surcharge notice mentions this item. Confirm classification, ordinary duty and the applicable agreement provision separately.",
                    "يذكر إخطار رسم الرعاية هذا البند. تحقق من التصنيف والرسم العادي ومن نص الاتفاقية الساري بشكل مستقل."),
 "gazette":("This item appears in the Indian notice. Confirm the agreement counterpart, rule and applicable conditions before pricing.",
             "ورد البند في الإخطار الهندي. تحقق من الرمز المقابل في الاتفاقية وقاعدة المنشأ والشروط قبل التسعير."),
 "unknown":("No exact line in this edition. Check the code, edition and national splits with the importer.",
            "لا يوجد بند مطابق في هذا الإصدار. راجع الرمز والإصدار والتقسيم المحلي مع المستورد."),
 "locator":("Text-layer page lead only. Read the code and cells on the original page.",
            "مؤشر للصفحة من طبقة النص فقط. راجع الرمز والخلايا في الصفحة الأصلية."),
 "unchecked":("Indexed for research. Check the original line, conditions, staging and product rule before pricing.",
              "مفهرس للبحث. راجع البند والشروط والمراحل وقاعدة المنشأ قبل التسعير."),
 "collision":("Duplicate or out-of-order code. Compare the original entries before selecting a rate.",
              "رمز مكرر أو خارج الترتيب. قارن المدخلات الأصلية قبل اختيار الرسم."),
 "normal_only":("Only normal treatment is indexed here. Confirm whether a UAE provision applies.",
                "التعرفة العادية فقط متوفرة. تحقق من معاملة السلع الإماراتية."),
 "quota":("Allocation must be confirmed separately. No quota amount or duty benefit is assumed.",
          "تحقق من تخصيص الحصة على حدة. لا نفترض توافرها أو وجود وفر."),
 "quota_end":("The published table removes this quota from 2033. Confirm the in-force treatment, classification and origin rule before relying on it.",
              "يلغي الجدول المنشور هذه الحصة من عام ٢٠٣٣. تحقق من المعاملة السارية والتصنيف وقاعدة المنشأ."),
 "split":("This heading has several treatments. Confirm the exact description and use on the source page before choosing a sub-entry.",
          "لهذا البند عدة معاملات. أكد الوصف الدقيق والاستخدام في صفحة المصدر قبل اختيار البند الفرعي."),
 "excluded":("No preferential reduction under this provision. Check the current ordinary treatment.",
             "لا تخفيض تفضيلي وفق هذا البند. راجع المعاملة العادية الحالية."),
 "conditions":("A special condition, national split or unit charge needs specialist review.",
               "شرط خاص أو تقسيم محلي أو رسم على الوحدة يتطلب مراجعة مختص."),
 "period_review":("The selected date needs a current source or a confirmed tariff period.",
                  "يحتاج التاريخ المختار إلى مصدر حديث أو تأكيد فترة التعرفة."),
 "stage_review":("Confirm how the published columns apply on the import date before calculating.",
                 "تحقق من تطبيق الأعمدة المنشورة في تاريخ الاستيراد قبل الحساب."),
 "rule_review":("Staging checked. Confirm the applicable origin rule before modelling a benefit.",
                "تم فحص المرحلة. أكد قاعدة المنشأ المطبقة قبل احتساب المنفعة."),
 "before_entry":("The date precedes entry into force. No preferential treatment assumed.",
                 "التاريخ يسبق بدء النفاذ. لم نفترض معاملة تفضيلية."),
 "rate_only":("A conditional main-duty rate is available. A comparable ordinary rate is still needed to estimate relief.",
              "يتوفر رسم أساسي مشروط. نحتاج إلى الرسم العادي المقارن لتقدير الوفر."),
 "comparison":("Agreement comparison for qualifying goods. Check current ordinary duty, levies, classification and origin separately.",
               "مقارنة وفق الاتفاق للسلع المستوفية. راجع الرسم العادي والرسوم الأخرى والتصنيف والمنشأ."),
 "screen":("A conditional origin screen is available. Confirm shipment facts and current customs treatment.",
           "فحص منشأ مشروط متاح. أكد بيانات الشحنة والمعاملة الجمركية الحالية."),
}
COMMENCEMENT = {
    "IN": "https://www.pib.gov.in/Pressreleaseshare.aspx?PRID=1821785&lang=2&reg=48",
    "AU": "https://www.dfat.gov.au/trade/agreements/in-force/australia-uae-comprehensive-economic-partnership-agreement-cepa",
}
CORE_INFO={
    "IN":("India · eight-digit agreement offer and 2025–26 import notices",
          "The first year began on 1 May 2022. Later years start on 1 April. In years four and five we check the exact code and rate against Table I including amendments. Later stages are planning scenarios.",
          "The Annex effective rate is historical. Check ordinary duty, amendments, code changes, levies, exclusions and quota allocations. No rate outside the ten displayed stages.",
          core.INDIA_CHAPTER,core.INDIA_RULES),
    "AU":("Australia · Annex 2A Part B, eight digits. Annex 3A product rules.",
          "Year one began on 1 October 2025. Subsequent cuts apply on 1 January under Annex 2A Part A.",
          "The ordinary comparator uses dated Schedule 3 and ABF observations through 29 December 2026. Future stages are scenarios. Australian customs value or ex-works price governs the domestic import test. Check differences from FOB, lower general duty, specific charges, eligible operations, proof, transport and any retail set under s 153ZSE(6).",
          core.AUSTRALIA_STAGING,core.AUSTRALIA_RULES),
}


def normal_code(raw):
    if not isinstance(raw,str) or len(raw)>40:
        return ""
    return core.hs_digits(raw.translate(DIGITS))


def destination_key(corridor, raw):
    # Only a destination's printed check character is separable. Return
    # the slash with an Israeli digit, including /0, for lossless replay.
    if corridor=="UAE-IL" and isinstance(raw,str) and len(raw)<=40:
        if m:=re.fullmatch(r"(.+?)\s*/\s*([0-9])", raw.strip().translate(DIGITS)):
            code=normal_code(m[1])
            if len(code)==10:
                return code,"/"+m[2]
    if corridor=="UAE-NZ" and isinstance(raw,str) and len(raw)<=40:
        if m:=re.fullmatch(r"(.+?)[ .-]?([A-Za-z])",raw.strip()):
            code=normal_code(m[1])
            if len(code)==10:
                return code,m[2].upper()
    return normal_code(raw),None


def code_format(record):
    """Importer-facing identifiers, separate from the register key width."""
    iso = record["country"]
    width = record["digits"]
    return {
        "JO": ("10-digit agreement item or 11-digit customs declaration item",
               "بند الاتفاقية من 10 أرقام أو بند البيان الجمركي من 11 رقماً"),
        "CR": ("10-digit treaty code or the exact 12-digit TICA item",
               "رمز الاتفاقية من 10 أرقام أو رمز TICA الدقيق من 12 رقماً"),
        "IL": ("10-digit code including the slash and check digit if printed",
               "الرمز من 10 أرقام مع الشرطة المائلة ورقم التحقق إن كان مطبوعاً"),
        "NZ": ("10-digit code including its check letter if printed",
               "الرمز من 10 أرقام مع حرف التحقق إن كان مطبوعاً"),
    }.get(iso, (f"{width}-digit code", f"الرمز من {width} خانات"))


def document_key(corridor, raw, on):
    """Return a confirmed-format code or HS6, retaining any printed control.

    A shared international family can corroborate the family only. It cannot
    supply an importing country's missing tariff digits.
    """
    code, control = destination_key(corridor, raw)
    if len(code) == 6 and not control:
        return code
    if not code:
        return ""
    size = profile(corridor)["digits"]
    if corridor == "UAE-CR" and len(code)==12:
        # TICA declaration entries are distinct identifiers.
        if not reading(corridor, raw, on)["exact"]:
            return ""
    elif corridor == "UAE-JO" and len(code)==11:
        # Retain observed declaration numbers verbatim. A shared heading
        # does not make either full number interchangeable on documents.
        from cepa.jordan_shipment import lookup
        evidence = lookup(code, on)
        return code if evidence and evidence["format"] == "declaration" and not control else ""
    elif len(code) != size:
        return ""
    if control:
        found = reading(corridor, raw, on)
        if not found["exact"] or found.get("check_digit_confirmed") is False:
            return ""
    return code + (control or "")


def _url(corridor,hs,on):
    return "/markets?"+urlencode({"market":corridor,"hs":hs,"date":on.isoformat()})


def profile(corridor):
    return deepcopy(_profile(corridor,catalog.version(catalog.territory(corridor))))


@lru_cache(maxsize=32)
def _profile(corridor,edition):
    from cepa.treaties import SIGNED_PENDING_CEPAS
    iso=catalog.territory(corridor)
    row={"country":iso,"corridor":corridor,"direction":"AE exports","classification_required":True,
         "planning_model":True,"pending":corridor in SIGNED_PENDING_CEPAS,
         "source_located":iso in catalog.AGREEMENTS,"acquired":iso in catalog.AGREEMENTS,
         "version":edition,"indexed":0,"page_leads":0,"rows":0,"unique":0,
         "checked_lines":0,"staging_checks":0,"rule_checks":0,"shipment_screen":iso in catalog.FOUNDATION,
         "partial":True,"entry":None,"source_url":None,"retrieved":None,"digits":None}
    if row["pending"] or corridor=="UAE-UNSET":
        return row
    if iso not in catalog.AGREEMENTS:
        raise ValueError("Choose a registered market.")
    source=catalog.locate(iso)
    row.update(source)
    if iso in catalog.FOUNDATION:
        n=len(core.TABLES[iso])
        row.update(kind="screen",digits=8,indexed=n,rows=n,unique=n,
            entry=core.ENTRY[corridor].isoformat(),retrieved=core.MANIFEST["retrieved"],
            nomenclature=CORE_INFO[iso][0],payload_sha256=core.MANIFEST["payload_sha256"],
            import_pack=import_duty.MANIFEST["packs"][iso].copy(),import_as_of=import_duty.AS_OF,
            cross_checks=import_duty.india_checks() if iso=="IN" else None,
            import_coverage=import_duty.coverage(iso),product_rules=5612 if iso=="AU" else None)
        return row
    from cepa.partner_screen import policies
    row["shipment_screen"] = iso in policies()
    m=catalog.MANIFEST["markets"][iso]
    spec=catalog.SOURCES[iso]
    review=catalog.REVIEWS[iso]
    count=m["review"].get("locator",0)
    row.update(kind=spec["kind"],digits=spec["digits"],indexed=m["rows"]-count,rows=m["rows"],
        unique=m["unique"],page_leads=count,duplicates=m["multiple"],complete_series=m["with_series"],
        checked_lines=len(review["checks"]),staging_checks=sum(r["staging_verified"] for r in review["checks"]),
        rule_checks=sum(r["rule_verified"] for r in review["checks"]),entry=review["entry"],
        retrieved=spec["sources"][0]["retrieved"],nomenclature=review["nomenclature"],payload_sha256=m["sha256"])
    if supplemental:=catalog.partner_pins(iso):
        row["supplements"]=supplemental
    if iso=="JO":
        row.update(customs_leads=sum(map(len,catalog.JORDAN.values()))+len(catalog.JO_CANDIDATES["items"]),
                   short_entries=sum(len(r[2])<spec["digits"] for r in catalog.JO_VISUAL["rows"]))
    if controls:=catalog.shipment_pins(iso):
        row["shipment_controls"]=controls
    if iso=="JO":
        from cepa.jordan_shipment import codes
        row["declaration_items"]=len(codes())
    market_sources.describe(iso,row)
    if iso=="VN":
        from cepa.vietnam_shipment import coverage
        row["shipment_checks"]=deepcopy(coverage())
        row.update(decree_terms=m["cells"],
                   treaty_terms=m["rows"]*len(vietnam.YEARS))
    return row


def references(corridor):
    return deepcopy(_references(corridor))


def _references(corridor):
    iso=catalog.territory(corridor)
    if iso in catalog.FOUNDATION:
        _,staging,limitations,chapter,rule=CORE_INFO[iso]
        sources=[dict(file=k,**r,title=k,retrieved=core.MANIFEST["retrieved"])
                 for k,r in core.MANIFEST["sources"].items()
                 if (k.endswith(".xlsx") or k=="au3a.docx")== (iso=="AU")]
        sources.extend(import_duty.register_sources(iso))
        return {"staging":staging,"limitations":limitations,"note":core.MANIFEST["notice"],
                "sources":sources,"entry_source":COMMENCEMENT[iso],"periods":[],
                "references":[{"url":chapter,"title":"Agreement provisions","where":corridor},
                              {"url":rule,"title":"Product-specific rules","where":"Annex 3B" if iso=="IN" else "Annex 3A"},
                              *([{"url":link,"title":title,"where":"Australian imports"}
                                 for title,link in core.AUSTRALIA_IMPORT_SOURCES] if iso=="AU" else [])],
                "examples":[{"code":c,"label":label} for c,label in (
                     (("33049990","Skin care"),("71081200","Earlier gold item"),("71081210","Gold quota"),("39041010","PVC"),("76020010","Exclusion"))
                     if iso=="IN" else (("33049900","Skin care"),("76101000","Aluminium doors and windows"),("32050000","Colour lakes"),("72081000","Steel")))]}
    if iso not in catalog.SOURCES:
        return {"sources":[],"references":[],"periods":[],"examples":[]}
    spec=catalog.SOURCES[iso]
    review=catalog.REVIEWS[iso]
    return {**{k:spec[k] for k in ("note","periods")},
            "sources":[*spec["sources"], *market_sources.sources(iso)],
            **({"sources":[*spec["sources"], *vietnam.references()],"clauses":vietnam.clauses()} if iso=="VN" else {}),
            **{k:review[k] for k in ("entry_source","staging","limitations","references")},
            "verification_notes":review.get("verification_notes",[]),
            "examples":[{k:x[k] for k in ("code","label","staging_verified","rule_verified")} for x in review["checks"]]}


def _founding(iso,code,when):
    from cepa.economics import pricing_issue
    from cepa.treaties import lookup_psr
    corridor="UAE-"+iso
    line=core.lookup_tariff_8digit(corridor,code,when)
    _,psr=lookup_psr(corridor,code)
    if line is None:
        return "unknown",None,None,None,{}
    note=line.import_note
    agreement_match=note["preference_checked"]
    state={"EXCLUDED":"excluded","TRQ_REQUIRED":"quota","REVIEW":"conditions",
           "OUTSIDE_SCHEDULE":"before_entry" if line.year==0 else "period_review"}.get(line.treatment)
    if note["category"]=="withdrawn":
        state="withdrawn"
    elif note["category"]=="scope":
        state="conditions"
    elif not state:
        state="conditions" if pricing_issue(line) else ("screen" if psr.supported else "rule_review")
    pair=state=="screen"
    base=Decimal(str(line.mfn_bcd_pct)) if pair else None
    pref=Decimal(str(line.preferential_pct)) if state in ("screen","rule_review") else None
    return state,base,pref,line.year,{"rule":psr.rule_code,"rule_note":psr.citation,"rule_url":psr.url,
        "rule_verified":psr.supported,"staging_verified":pair or state in {"rule_review","excluded","quota"},
        "line_verified":agreement_match,"serial":line.serial,"cross_checked":agreement_match,
        "annex_base_pct":line.annex_base_pct,"import_duty":note,
        "stage_note":line.staging_label,"source_title":line.source_citation}


def _jordan_items(items):
    # Compare display strings in their respective units only to flag
    # potential conflicts. Never use the portal field in pricing.
    rows=[]
    for item in items:
        ref=item["integrated"]
        candidate=ref["treaty_candidate"]
        raw,total=catalog.search("JO",candidate,0,2)
        if total!=1 or (candidate,raw[0][1]) not in catalog.CHECKS["JO"]:
            raise RuntimeError("Missing corresponding Jordan schedule observation")
        base=raw[0][2]
        conflict=Decimal(ref["display_duty"])!=100*Decimal(base)
        rows.append({**deepcopy(item),"base_printed":base,"potential_conflict":conflict,
                     "agreement_url":catalog.locate("JO",raw[0][1])["source_url"]})
    return rows


def reading(corridor,hs_code,on,*,value=None):
    info=profile(corridor)
    iso=info["country"]
    hs,letter=destination_key(corridor,hs_code)
    result={**info,"as_of":on.isoformat(),"code":hs,"display_code":hs+(letter or ""),
            "link":_url(corridor,hs+(letter or ""),on),
            "exact":False,"line_verified":False,"rule_verified":False,"staging_verified":False,
            "calculation_supported":False,"comparison_supported":False,"comparison":None,
            "preference_pct":None,"base_pct":None,"period":None,"category":None,
            "candidate_count":0,"possible_codes":[],"eligibility_determined":False}
    def finish(state):
        result.update(state=state,next=list(HINTS[state]))
        if result.get("jordan") and (result["jordan"]["short"] or
                state in {"classification","unknown"} and result["jordan"]["reason"] in {"030357","210220","844159"}):
            result["next"]=["Confirm the declaration item directly with the importer and Jordan Customs.",
                            "أكد بند البيان مباشرة مع المستورد والجمارك الأردنية."]
        market_sources.guide(result)
        if observation:=result.get("jo_shipment"):
            result["next"]=observation["summary"]
        if result.get("import_duty"):
            result["comparison_basis"]=import_duty.basis(result["import_duty"]) if result["comparison_supported"] else "review"
            result["guidance"]=import_duty.guidance(result)

        if iso=="VN" and state=="rate_only" and (terms:=result.get("vietnam")):
            result["next"]=list(("Confirm special treatment and origin before relying on the published rate.",
                                 "أكد المعاملة الخاصة والمنشأ قبل الاعتماد على النسبة المنشورة.")
                                 if terms["general"]["review"] else
                                ("Conditional CEPA rate. Check the dated general duty, eligibility and any other charges.",
                                 "نسبة الاتفاقية مشروطة. تحقق من الرسم العام بتاريخ الاستيراد والأهلية وأي رسوم أخرى."))
        if iso=="VN" and result.get("vietnam"):
            from cepa import vietnam_shipment
            vietnam_shipment.attach(result)
        from cepa.partner_screen import classify
        classify(result)
        return result
    if not info["source_located"]:
        return finish("pending" if info["pending"] else "classification")
    if iso=="IL" and letter:
        printed = market_sources.israel.check_digit(hs)
        result["check_digit_confirmed"] = printed is not None and letter == "/"+printed
        if not result["check_digit_confirmed"]:
            finish("source_warning")
            result["next"]=["The supplied check digit cannot be confirmed. Recheck all ten digits and the slash digit with the importer.",
                            "تعذّر تأكيد رقم التحقق. راجع الأرقام العشرة ورقم التحقق بعد الشرطة المائلة مع المستورد."]
            result["shipment_reason"] = result["next"][0]
            return result
    if len(hs)>=6:
        family=hs[:6]
        choices,total=catalog.matches(corridor,family,8)
        active,count=market_sources.candidates(iso,family,on)
        if count:
            result["register_candidates"]=choices
            choices,total=active,count
        result.update(candidate_count=total,possible_codes=choices)
    market_sources.attach(result,hs,on)
    if decision:=market_sources.filing(result,value):
        return finish(decision)
    if iso=="IN" and len(hs)>=2:
        result["notified_codes"]=import_duty.gazette_matches(hs[:6],on)
    if iso=="JO":
        from cepa.jordan import lookup
        related=lookup(hs)
        if related:
            result["jordan"]=related
            if related["short"] and hs==related["printed"][0]["code"]:
                result.update(catalog.locate("JO",related["printed"][0]["page"]))
                return finish("source_warning")
            if related["matched_portal"] and len(hs)!=11:
                src=related["sources"][hs[:6]][0]
                result.update(source_url=src["source_url"],source_title="Jordan Customs · tariff search",
                              source_sha256=src["sha256"])
                return finish("portal")
        if hs in catalog.JORDAN:
            result["portal_candidates"]=_jordan_items(catalog.JORDAN[hs])
        elif len(hs)==11:
            from cepa import jordan_shipment
            if (observation:=jordan_shipment.lookup(hs,on)) and observation["format"]=="declaration":
                entry=observation["declaration"]
                ref=entry["sources"][0]
                result.update(jo_shipment=observation, label=entry["label_en"], source_url=ref["url"],
                              source_title=ref["title"], source_sha256=ref["sha256"],
                              line_sha256=catalog.digest(entry))
                current=[x for group in catalog.JORDAN.values() for x in group if x["code"]==hs]
                if current:
                    result["portal_candidates"]=_jordan_items(current)
                return finish("portal")
            current=[x for group in catalog.JORDAN.values() for x in group if x["code"]==hs]
            if current:
                result.update(portal_candidates=_jordan_items(current),source_url=current[0]["source_url"],
                    source_title="Jordan Customs · tariff search",source_sha256=current[0]["sha256"])
                return finish("portal")
    if len(hs)!=info["digits"]:
        return finish("classification")
    rows,total=catalog.search(iso,hs,0,2)
    if iso=="NZ" and (nz:=new_zealand.detail(hs,on,letter)):
        result["nz"]=nz
        if not total:
            # Printed-only conflict. Do not substitute the CusMod item.
            link=nz["sources"][0]
            result.update(source_url=link["url"],source_title=link["title"],source_sha256=link["sha256"])
            return finish("source_warning")
    if not total:
        if warning:=market_sources.missing(result):
            return finish(warning)
        if iso=="IN":
            note=import_duty.india(hs,on,None,None)
            if note.get("notices") or note.get("withdrawn") or note.get("ordinary"):
                src=import_duty.primary_source(note)
                result.update(import_duty=note,source_url=src["url"],source_sha256=src["sha256"],source_title=src["label"])
                return finish("withdrawn" if note.get("withdrawn") else "gazette")
            if note["sws"].get("prefix")==hs:
                # A named eight-digit levy reference is useful evidence even
                # when it supplies no BCD, no concordance and no CEPA term.
                src=note["sws"]["sources"][0]
                result.update(import_duty=note,source_url=src["url"],source_sha256=src["sha256"],source_title=src["label"])
                return finish("levy_reference")
        return finish("unknown")
    if total>1:
        result["collisions"]=total
        if result.get("jordan"):
            result.update(catalog.locate("JO",rows[0][1]))
        return finish("collision")
    row=rows[0]
    code,locator,raw,mode,periods,flag=row
    result.update(catalog.locate(iso,locator))
    result.update(exact=flag!="locator",category=mode,review=flag,line_sha256=catalog.digest(row))
    if iso in catalog.FOUNDATION:
        state,base,pref,period,proof=_founding(iso,hs,on)
        result.update(proof)
    else:
        check=catalog.CHECKS[iso].get((hs,locator))
        if iso=="NZ":
            nz=result["nz"]
            result.update(label=nz["item"]["label"],control_checked=bool(check))
            if nz["issue"]:
                result["exact"]=False
                return finish("source_warning")
            check=check or new_zealand.check(nz)
            if nz["psr"]:
                result.update(rule_verified=nz["structured"],rule_url=nz["psr"]["sources"][0]["url"])
        check=market_sources.supplement(result,check)
        state,base,pref,period=market_sources.reconcile(result,rates.stage(iso,row,check,on))
        if iso=="NZ" and state!="before_entry":
            if nz["status"]=="special":
                state,base,pref,period="conditions",None,None,None
            elif nz["status"]=="outside":
                state,base,pref,period="period_review",None,None,None
        if check:
            result.update({k:check[k] for k in ("rule_verified","staging_verified","rule_note","stage_note","label")})
            result.update(line_verified=True,check_sha256=catalog.digest(check))
        if iso=="VN":
            from cepa import vietnam_parts
            terms=vietnam.detail(hs,on)
            result["vietnam"]=terms
            result.setdefault("label",vietnam.label(hs))
            result["guidance"]=list(vietnam.guidance(terms))
            if terms["origin"]["mode"]=="parts_check":
                result["guidance"].extend(vietnam_parts.guidance(hs,on,terms))
        if iso=="KH":
            printed=result["cambodia"]["treaty"]
            result.update(serial=printed["serial"],raw_category=mode,category=printed["category"],
                          original_state=rates.stage(iso,row,catalog.CHECKS[iso].get((hs,locator)),on)[0])
        if iso=="ID":
            if check:
                result.update(serial=check["serial"],crosscheck=catalog.indonesia_crosscheck(hs))
            if hs in catalog.QUOTAS:
                result["quota"]=catalog.indonesia_quota(hs,on)
                result["serial"]=result["quota"]["serial"]
                if result["quota"]["quota_removed"]:
                    state="quota_end"
        if hs in rates.NOTES.get(iso,{}):
            result["caution"]=rates.NOTES[iso][hs]
    if pref is not None:
        result.update(period=period,preference_pct=float(pref))
    if base is not None:
        result.update(base_pct=float(base))
    if state in ("comparison","screen","rate_only"):
        result.update(comparison_supported=base is not None,calculation_supported=state=="screen",
                      comparison=rates.comparison(value,base,pref))
    market_sources.comparison(result,state,value)
    if iso=="VN":
        # The two-year CEPA decree supplies a main rate only. Keep any
        # independent general-tariff comparison separate in the same private
        # comparison container so a reviewer never receives unapproved values.
        general=result["vietnam"]["general"]
        pair=bool(state=="rate_only" and general["difference_points"] is not None
                  and result["staging_verified"] and result["rule_verified"])
        result["general_comparison_supported"]=pair
        if pair and result["comparison"]:
            result["comparison"]["general"]=rates.comparison(value,Decimal(general["term_pct"]),pref)
    return finish(state)


def explore(corridor,hs_code,on=None,*,value=None,offset=0,limit=24):
    from cepa.treaties import TREATIES,SIGNED_PENDING_CEPAS
    if corridor not in TREATIES and corridor not in SIGNED_PENDING_CEPAS:
        raise ValueError("Choose a registered destination.")
    when=core.calendar_day(on) if on else core.as_of_today()
    hs,letter=destination_key(corridor,hs_code)
    if hs_code and (not hs or not 2<=len(hs)<=12):
        raise ValueError("Search with a 2–12 digit HS prefix or a full national code.")
    if type(offset)!=int or type(limit)!=int or not 0<=offset<=25000 or not 1<=limit<=50:
        raise ValueError("Select a valid page.")
    if value is not None:
        rates.comparison(value,None,Decimal(0))
    detail=reading(corridor,hs_code,when,value=value)
    market_sources.trial(detail,value)
    if detail.get("nz"):
        # Keep monetary projections out of reusable case evidence.
        detail["nz"]["illustration"]=new_zealand.illustration(detail["nz"],value)
    iso=detail["country"]
    rows,total=[],0
    if iso in catalog.AGREEMENTS and detail.get("check_digit_confirmed") is not False:
        rows,total=catalog.search(iso,hs,offset,limit)
    items=[]
    for code,loc,base,cat,series,flag in rows:
        record=catalog.CHECKS.get(iso,{}).get((code,loc))
        item={**catalog.locate(iso,loc),"code":code,"category":cat,"printed_base":base,
              "periods":list(series),"flag":flag,"label":record and record["label"],
              "checked":bool(record),"line_sha256":catalog.digest([code,loc,base,cat,series,flag])}
        if iso in catalog.FOUNDATION:
            item["serial"]=core.active_row(iso,code)[0]
            item["label"]=import_duty.pack(iso)["annex" if iso=="IN" else "lines"][code]["description"]
        if iso=="NZ":
            key_info=new_zealand.item(code)
            key_info["label"]=item["label"] or key_info["label"]
            item.update(key_info)
        if iso=="VN":
            item["label"]=item["label"] or vietnam.label(code)
        if iso=="JO" or iso in market_sources.EXTENDED:
            item["label"]=item["label"] or market_sources.label(iso,code,loc)
        if iso=="KH":
            item.update(serial=catalog.cambodia_serial(code),raw_category=cat,
                        category=market_sources.cambodia.REG["cells"]["category_review"].get(code,{}).get("stage",cat),
                        control_checked=bool(record),checked=True)
        if iso=="ID" and flag!="locator":
            item.update(market_sources.indonesia_market.item(code,when,item["label"]))
        items.append(item)
    result={"national":detail,"results":items,"support":references(corridor),
            "offset":offset,"total":total,"more":offset+limit<total}
    if menu:=origin_math.terms(detail):
        result["origin_terms"]=menu
    if iso=="ID":
        market_sources.indonesia_market.explore(result,value)
    if iso=="KH" and (kh:=detail.get("cambodia")) and (scenarios:=market_sources.cambodia.scenarios(kh,value)):
        result["stage_scenarios"]=scenarios
    return result


def evaluate_materials(r,inputs):
    """Keep general illustrations outside the catalogue of supported product rules."""
    if r["country"]=="ID":
        return market_sources.indonesia_market.evaluate(r,inputs)
    return origin_math.evaluate(r,inputs)


def material_trial(corridor,hs_code,on,inputs):
    """An explicit private what-if. Never saves these values on the case."""
    when=core.calendar_day(on)
    if not when:
        raise ValueError("Choose the import date.")
    r=reading(corridor,hs_code,when)
    return evaluate_materials(r,inputs)
