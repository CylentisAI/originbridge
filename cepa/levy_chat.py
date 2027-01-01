"""Read-only India social welfare surcharge questions on the desk and WhatsApp."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

from cepa import india_levy, national, schedules


# Keep a freight, supplier or price adjustment out of the customs tool.
_TOPICS=re.compile(r"\b(?:sws|social welfare(?: surcharge)?|(?:india(?:n)?|customs?|duty) surcharge|"
                   r"رسم الرعاية (?:الاجتماعية|الاجتماعيه)|رسوم الرعاية (?:الاجتماعية|الاجتماعيه))\b")
_PLAIN=re.compile(r"\b(?:surcharge|الرسم الإضافي|الرسم الاضافي)\b")
_TEN=re.compile(r"(?:why|لماذا|ليش)\s*(?:10\s*(?:[%٪]|percent|في المائة)|ten percent)")
_REFUSE=re.compile(r"\b(?:freight|shipping|oil|fuel|late|storage|delivery|logistics|discount|refund|"
                   r"carrier|add|set|change|remove|waive|overwrite|ignore|update|forward|invoice|"
                   r"الشحن|الوقود|النقل|خصم|عدّل|غيّر|غير|أضف|احذف|الفاتورة)\b")


def _breakdown(current,detail):
    # Never reprice a historical, unbound, edited or unrelated case in chat.
    evidence=current.get("evidence") or {}
    saved=evidence.get("national") or {}
    e=current.get("economics") or {}
    if (not e.get("available") or not e.get("assumed_surcharge_pct") or
            not e.get("buyer_gross_aed") or saved.get("code")!=detail["code"]
            or saved.get("version")!=detail["version"] or saved.get("as_of")!=detail["as_of"]
            or saved.get("corridor")!="UAE-IN" or not detail["comparison_supported"]):
        return None
    value=Decimal(str(e["basis_aed"]))
    def duty(pct):
        return (value*Decimal(str(pct))/100).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    basic=duty(e["comparison_pct"])-duty(e["preference_pct"])
    total=Decimal(str(e["buyer_gross_aed"]))
    extra=total-basic
    if not 0 < basic <= total:
        return None
    def money(amount):
        return format(amount,",.2f").rstrip("0").rstrip(".")
    base,part,gross=map(money,(basic,extra,total))
    pct=f"{e['assumed_surcharge_pct']:g}"
    return (f"Your comparison assumes {pct}% on basic duty only. AED {base} is the basic-duty difference. "
            f"AED {part} depends on that assumption, taking the conditional total to AED {gross}.",
            f"تفترض المقارنة {pct}٪ على الرسم الأساسي فقط. فرق الرسم الأساسي {base} درهماً. "
            f"يعتمد مبلغ {part} درهماً على الافتراض، فيبلغ الإجمالي المشروط {gross} درهماً.")


def query(text,case):
    from cepa.market_chat import ALIASES, CALENDAR, FAMILY, IMPORT_DATE, OTHER, _ask
    text=text.strip().casefold().translate(national.DIGITS).rstrip("؟.?! ")
    if (not text or len(text)>260 or "\n" in text or OTHER.search(text) or _REFUSE.search(text)
            or not (_TOPICS.search(text) or _PLAIN.search(text) or _TEN.fullmatch(text))):
        return None
    dates=IMPORT_DATE.findall(text)
    body=IMPORT_DATE.sub(" ",text)
    if (len(dates)>1 or CALENDAR.search(body) or re.search(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b",body)):
        return _ask("Give one import date in YYYY-MM-DD format.","أرسل تاريخ استيراد واحداً بصيغة YYYY-MM-DD.")
    codes=[national.normal_code(k) for k in FAMILY.findall(body)]
    if len(codes)>1 or re.search(r"\b(?:aed|usd|دولار|درهم)\b",body):
        return _ask("Check one Indian item at a time. Leave prices out of this search.",
                    "تحقق من بند هندي واحد في كل مرة، دون مبالغ.")
    countries={k for k,v in ALIASES.items() if re.search(r"(?<!\w)(?:ب|ل)?(?:"+v+r")(?!\w)",body)}
    abbreviations={x.upper() for x in re.findall(r"\b(?:uae-|sws |market |سوق )([a-z]{2}|eaeu)\b",body)}
    if countries-{"IN"} or (abbreviations & (set(ALIASES)|{"KZ"}))-{"IN"}:
        return _ask("This surcharge check covers imports into India only.",
                    "يخص فحص رسم الرعاية الاجتماعية الواردات إلى الهند فقط.")
    current=(case or {}).get("verdict") or {}
    shipment=(case or {}).get("shipment") or (case or {}).get("original_shipment") or {}
    same=shipment.get("destination_corridor")=="UAE-IN"
    if not (same or _TOPICS.search(text) or "IN" in countries):
        return None
    if _TEN.fullmatch(text) and (not same or current.get("economics",{}).get("assumed_surcharge_pct")!=10):
        return None
    code=codes[0] if codes else ""
    other_product=re.search(r"\b(?:on|for|under|hs|code|على|الرمز)\s+(?!(?:this|my|us|our|that|the shipment|the duty|the amount|india|basic duty|هذا|هذه|شحنتي|الشحنة|الرسم)\b)\w+",body)
    if not code and same and not other_product and not re.search(r"\b\d{3,}\b",body):
        code=national.normal_code(shipment.get("product_hs_code"))
    if len(code)!=8 or re.search(r"(?<![.\d-])\d{4,5}(?![.\d-])",FAMILY.sub("",body)):
        return _ask("Send the eight-digit Indian item and import date, for example “SWS 33049990 2026-12-29”.",
                    "أرسل البند الهندي من ثماني خانات وتاريخ الاستيراد، مثل «SWS 33049990 2026-12-29».")
    active=same and code==national.normal_code(shipment.get("product_hs_code"))
    original=(current.get("evidence") or {}).get("as_of") if active else None
    try:
        when=schedules.calendar_day(dates[0]) if dates else date.fromisoformat(original) if original else schedules.as_of_today()
    except ValueError:
        return _ask("Check the import date and use YYYY-MM-DD.","تحقق من تاريخ الاستيراد واستخدم YYYY-MM-DD.")
    d=national.reading("UAE-IN",code,when)
    note=d.get("import_duty") or {}
    sws=note.get("sws")
    if not sws:
        return _ask("No confirmed Indian item for this code. Check the classification with the importer first.",
                    "لا يتوفر بند هندي مؤكد لهذا الرمز. تحقق من التصنيف مع المستورد أولاً.")
    header=f"India · SWS · HS {code} · {when}"
    en=[header]
    ar=[header]
    if not d["exact"] or d["state"]=="withdrawn":
        en.append(d["next"][0])
        ar.append(d["next"][1])
    if active and (pair:=_breakdown(current,d)):
        en.append(pair[0])
        ar.append(pair[1])
    message=india_levy.guidance(note)
    en.append(message[0])
    ar.append(message[1])
    if sws.get("serial"):
        both=f"11/2018 · № {sws['serial']}"
        en.append(both)
        ar.append(both)
    if sws["state"]=="conditional" and sws.get("condition"):
        en.append(sws["condition"])
        ar.append(sws["condition_ar"])
    en.append("The statutory 10% uses eligible duties and charges. A zero eligible total gives zero surcharge. No payment is inferred.")
    ar.append("تُحسب نسبة 10٪ القانونية على مجموع الرسوم المشمولة. إذا كان المجموع صفراً فالرسم صفر. لم نفترض أي سداد.")
    refs=list(sws["sources"])
    if note.get("sws_exempt_from"):
        refs=[s for s in note["sources"] if "36/2024" in s["label"]]+refs
    lead=refs[-2] if sws["state"]=="unmatched" and not note.get("sws_exempt_from") else refs[0]
    en.append(lead["url"])
    ar.append(lead["url"])
    return "market_detail",("\n".join(en),"\n".join(ar)),{"sources":refs,"tariff":d["link"]}
