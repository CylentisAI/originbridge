"""Keep treaty evidence distinct from the Jordanian declaration identifier.

Cross-links invite source review only. The shorter steel item, two repeated
fish items, and out-of-order items must never silently gain a replacement.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache

from cepa import national_data as db


FAMILIES = {
    "030357": ("030357","030457"),
    "210220": ("210220","210120"),
    "844159": ("844159","854159"),
}
NOTES={
    "030357":(
        "The agreement prints 0303570000 for swordfish on p. 18 and rays and skates on p. 19. Customs lists them separately. Confirm species, preparation and the declaration item.",
        "طُبع الرمز 0303570000 لأبي سيف في ص 18 وللشفنين والسفن في ص 19. تفصل الجمارك بينهما. أكد النوع والتحضير وبند البيان."),
    "210220":(
        "Page 35 places 2102209000 among tea entries. Customs lists yeast under 210220 and tea or maté under 210120. Confirm product, end use and classification.",
        "يرد 2102209000 بين بنود الشاي في ص 35. تعرض الجمارك الخمائر ضمن 210220 والشاي والمتة ضمن 210120. أكد المنتج والاستخدام والتصنيف."),
    "844159":(
        "Page 137 places 8441590000 between 8541510000 and 8541600000. Check the product and code with Jordan Customs. No substitution was made.",
        "يرد 8441590000 في ص 137 بين 8541510000 و8541600000. راجع المنتج والرمز مع الجمارك الأردنية. لم نستبدل البند."),
    "721310":(
        "The steel item on p. 102 is printed as 721310000. Keep all nine digits. Obtain the current code and dated treatment from Jordan Customs.",
        "طُبع بند الصلب في ص 102 بالرمز 721310000 من تسع خانات. أبقيناه كما هو. اطلب الرمز الحالي والمعاملة المؤرخة من الجمارك الأردنية."),
    "litre":(
        "The schedule includes JD per litre. The portal shows undated zeros for beverage entries. Confirm volume, strength, current treatment and other charges. No duty-free assumption.",
        "يتضمن الجدول رسوماً بالدينار لكل لتر، وتعرض البوابة أصفاراً للمشروبات دون تاريخ نفاذ. أكد الحجم ونسبة الكحول والمعاملة الحالية والرسوم الأخرى. لم نفترض أي إعفاء."),
    "percent":(
        "This MFN cell includes an explicit percent sign. The portal display has no effective date. Confirm the subdivision, current rate and applicable preference.",
        "تتضمن خانة الدولة الأولى بالرعاية علامة النسبة المئوية صراحة. لا تعرض البوابة تاريخ النفاذ. أكد البند الفرعي والرسم الحالي والمعاملة التفضيلية."),
    "guide":(
        "These search results are undated. Confirm the current declaration format and treatment with Jordan Customs before using any amount.",
        "نتائج البحث بلا تاريخ نفاذ. أكد صيغة البيان الحالية والمعاملة مع الجمارك الأردنية قبل استخدام أي مبلغ."),
}


@lru_cache(maxsize=1)
def _printed():
    rows={}
    for page,code,en,ar in db.JO_VISUAL["warnings"]:
        rows[code,page]=[en,ar]
    results={}
    # Check these references against the *printed* page. The exceptional
    # nine-digit line is kept outside the normal ten-digit search index.
    for page,_,code,mfn,gafta in db.JO_VISUAL["rows"]:
        if len(code)!=10:
            if len(code)!=9 or (code,page) not in rows:
                raise RuntimeError("Check short Jordanian treaty item")
            group=code[:6]
            results.setdefault(group,[]).append({"code":code,"printed_base":mfn,"printed_gafta":gafta,
                **db.locate("JO",page),"label":rows.pop((code,page))})
    for code,page,mfn,_,periods,flag in db._rows("JO"):
        if flag not in {"source_order","jo_litre","jo_percent"}:
            continue
        results.setdefault(code[:6],[]).append({"code":code,"printed_base":mfn,"printed_gafta":periods[0],
            **db.locate("JO",page),"label":rows.pop((code,page),None)})
    if rows:
        raise RuntimeError("Jordanian treaty anomaly missing from schedule")
    return results


def lookup(code):
    hs=code[:6]
    if len(hs)<6:
        return None
    portal=db.JO_CANDIDATES
    group=next((main for main,others in FAMILIES.items() if hs in others),hs)
    if hs not in portal["sources"] and group not in FAMILIES:
        return None
    families=FAMILIES.get(group,(hs,))
    entries=_printed()[group]
    if len(code)==10 and group==hs and any(r["code"]==code for r in entries):
        entries=[r for r in entries if r["code"]==code]
    leads=[]
    for key,line in portal["items"].items():
        if key[:6] in families:
            leads.append({"code":key,**line})
    if group.startswith("22"):
        if code in {"2208905000","22089050000"}:
            category="guide"
            entries=[]
        else:
            category="litre"
    elif group in NOTES:
        category=group
    elif len(code)==6 or any(e["code"]==code for e in entries) or code in {"37050010000","48192000100","48192000900"}:
        category="percent"
    else:
        category="guide"
        entries=[]
    source_pairs={k:portal["sources"][k] for k in families if k in portal["sources"]}
    return deepcopy({"reason":category,"note":list(NOTES[category]),"printed":entries,"candidates":leads,
                    "matched_portal":code in portal["items"],"sources":source_pairs,
                    "short":any(len(item["code"])==9 for item in entries),
                    "apply_rate":False,"selected_code":None})
