"""Class exemption evidence for the Indian social welfare surcharge.

The statutory basis can be broader than basic duty. The exporter can run
a separate, explicit add-on scenario on basic duty only. No code lookup
proves that surcharge was paid, that other duties are absent, or that a
class description is met. Keep the caller's rate unchanged for audit.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
import re

PIN_SHA256 = "544672bbc8558ce031fdf446f36f1c67f65d8fa2670097df2ae139f5375d796a"
OUTPUT_SHA256 = "e635e1955187fd1c07d2657374453df236ae8268fb08e7b43576bbc9084cc126"

def check(ok, context):
    if not ok:
        raise ValueError(f"Indian surcharge evidence requires review at {context!r}")


def resolve(series, code, day):
    """Return evidence from this single instrument. Never infer tax payable."""
    check(isinstance(code, str) and re.fullmatch("[0-9]{8}", code), "exact eight-digit code")
    if isinstance(day, date):
        day = day.isoformat()
    check(isinstance(day, str) and date.fromisoformat(day).isoformat() == day, "calendar date")
    matching = [p for p in series if p["start"] <= day <= p["through"]]
    if not matching:
        return {"state": "review", "condition": "Outside the reviewed period."}
    check(len(matching) == 1, ("overlapping dates", day))
    period, = matching
    for size in (8, 6, 4):
        prefix = code[:size]
        if prefix in period["rows"]:
            return {"prefix": prefix, **period["rows"][prefix]}
    other = [item for item in period["supplements"] if code[:2] in item["chapters"]]
    if other:
        return {"state": "conditional", "supplements": other, "condition": "Confirm chapter-specific scope."}
    return {"state": "unmatched", "condition": "No matching 11/2018 class. Review all applicable provisions."}


def encode(book):
    return (json.dumps(book, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf8")


def verify(book):
    check(sha256(encode(book)).hexdigest()==OUTPUT_SHA256,"Indian import pack · 11/2018 register")
    check(book["levy"]["effective_pct_for_case"] is None,"case status")


def summary(book):
    return {"from":book["start"],"through":book["through"],"edition_sha256":OUTPUT_SHA256,
            "periods":len(book["periods"]),"sources":len(book["sources"]),
            "prefixes":book["periods"][-1]["counts"]}


def _ref(book, name, page):
    source=book["sources"][name]
    check(page in source["pages"],(name,page))
    return {"label":f"SWS · {source['label']} · p. {page}", "kind":"surcharge",
            "url":source["url"]+f"#page={page}", "sha256":source["sha256"]}


def detail(book, code, day):
    """A match under 11/2018 is separate from any specific dated concession.

    A forward scenario uses the last observation as a warning only. It cannot
    make a previous exemption disappear and thereby inflate projected savings.
    """
    result=resolve(book["periods"],code,day)
    period=next((p for p in book["periods"] if p["start"]<=day<=p["through"]),None)
    result.update(statutory_pct_of_eligible_aggregate=book["levy"]["statutory_pct_of_eligible_aggregate"],
                  effective_pct_for_case=None,edition_sha256=OUTPUT_SHA256,
                  reviewed_from=period and period["start"],reviewed_through=period and period["through"])
    applicable=result
    if day>book["through"]:
        prior=resolve(book["periods"],code,book["through"])
        result["last_observation"]=dict(prior,as_of=book["through"])
        applicable=prior
    refs=[]
    for row in [applicable,*applicable.get("supplements",[])]:
        if "source" in row:
            refs.append((row["source"],row["page"]))
    if applicable.get("prefix")=="08029990":
        refs.append(("gazette-272715.pdf",2))
    if applicable.get("prefix") in {"3920","3921"} and applicable.get("serial")=="8A":
        refs.append(("aidc-06-2025.pdf",1))
    if code=="95030091" and day>="2025-02-02":
        refs.extend([("in-budgetTRU-2025.pdf",17),("in-budgetTRU-2026.pdf",23)])
    refs.extend([("sws-11-2018.pdf",1),("gazette-184302.pdf",40),("sws-03-2022-circular.pdf",1)])
    if result.get("condition"):
        result["condition_ar"]=condition_ar(result["condition"])
    if result.get("supplements"):
        result["supplements"]=[dict(item,condition_ar=condition_ar(item["condition"])) for item in result["supplements"]]
    result["sources"]=[_ref(book,n,p) for n,p in dict.fromkeys(refs)]
    return result


def annotate(note, book, code):
    """Append sources without changing the priority of the import notices."""
    sws=detail(book,code,note["date"])
    note["sws"]=sws
    prior={s["url"] for s in note["sources"]}
    note["sources"].extend(r for r in sws["sources"] if r["url"] not in prior)
    if not note.get("sws_exempt_from") and sws["state"]!="unmatched":
        note["warnings"].append(guidance(note)[0])
    return note


def issue(note, assumed):
    """An optional surcharge assumption may never override contrary evidence."""
    if not assumed:
        return None
    sws=note.get("sws",{})
    if note.get("sws_exempt_from") or sws.get("state")=="waived":
        return "Social welfare surcharge exemption recorded. Confirm the exact provision and use zero surcharge to compare."
    if sws.get("reviewed_from") and sws["state"] in {"conditional","review"}:
        return ("Social welfare surcharge needs a product and exemption check. "
                "Use zero surcharge to compare basic duty alone.")
    if sws.get("last_observation",{}).get("state") in {"waived","conditional","review"}:
        return ("Recheck the last recorded surcharge provision on the planned date. "
                "Use zero surcharge to compare basic duty alone.")
    return None


def guidance(note):
    if note.get("sws_exempt_from") and not note.get("forecast"):
        return [
            "The cited Indian treatment exempts the social welfare surcharge. Check scope and enter zero for this scenario.",
            "تعفي المعاملة الهندية المشار إليها رسم الرعاية الاجتماعية. تحقق من النطاق وأدخل صفراً في هذا السيناريو.",
        ]
    sws=note["sws"]
    if sws["state"]=="waived":
        return [
            f"11/2018 as amended lists a social welfare surcharge exemption under {sws['prefix']}. Check the goods and use zero surcharge to compare.",
            f"يشمل الإخطار المعدل 11/2018 إعفاءً من رسم الرعاية الاجتماعية تحت {sws['prefix']}. تحقق من السلع وأدخل صفراً للمقارنة.",
        ]
    if sws["state"]=="conditional":
        return [
            "The surcharge exemption depends on the goods or a separate concession. Confirm the conditions. Compare basic duty alone for now.",
            "الإعفاء من رسم الرعاية الاجتماعية مشروط بالسلع أو بامتياز آخر. أكد الشروط وقارن الرسم الأساسي وحده حالياً.",
        ]
    if sws["state"]=="review":
        if not sws["reviewed_from"]:
            return [
                "Date outside the surcharge review. Verify the effective exemptions and actual duty base before quoting.",
                "التاريخ خارج فترة مراجعة رسم الرعاية الاجتماعية. تحقق من الإعفاءات السارية وأساس الرسم قبل التسعير.",
            ]
        return [
            "The surcharge provision is unclear. Confirm the applicable wording before adding a surcharge.",
            "نص الإعفاء غير واضح. تحقق من الصياغة السارية قبل إضافة رسم الرعاية الاجتماعية.",
        ]
    return [
        "No matching class in the reviewed 11/2018 list. Confirm other exemptions and the eligible aggregate. No surcharge is established.",
        "لم نجد فئة مطابقة في قائمة 11/2018 المراجعة. تحقق من الإعفاءات الأخرى ومجموع الرسوم الخاضعة. لم يثبت استحقاق رسم إضافي.",
    ]


# Reviewed summaries. Keep the source wording and page available alongside.
_AR={
    "Outside the reviewed period.":"التاريخ خارج الفترة المراجعة.",
    "No matching 11/2018 class. Review all applicable provisions.":"لا توجد فئة مطابقة ضمن الإخطار 11/2018. راجع جميع الأحكام السارية.",
    "Confirm chapter-specific scope.":"تحقق من نطاق الإعفاء الخاص بالفصل.",
    "Check the separate 8/2020 exemption.":"تحقق من الإعفاء المستقل 8/2020.",
    "Check missing separator in the 09/2020 text.":"تحقق من الفاصل المفقود في نص 09/2020.",
    "Only PVC flex films under 11/2021 item 13AB.":"يقتصر على أغشية PVC المرنة بموجب 11/2021، البند 13AB.",
    "Check 45/2025 Table II items 69 to 72 and 24/2005.":"راجع 45/2025، الجدول الثاني البنود 69 إلى 72، والإخطار 24/2005.",
    "Check 45/2025 Table I item 67.":"راجع 45/2025، الجدول الأول البند 67.",
    "Check 45/2025 Table I item 344 and classification.":"راجع 45/2025، الجدول الأول البند 344 والتصنيف.",
    "Dairy spread, milk fat at least 75% but below 80% by weight.":"منتج ألبان للدهن بنسبة دهن حليب لا تقل عن 75٪ وتقل عن 80٪ وزناً.",
    "Check the areca nut description.":"تحقق من وصف جوز الأريكا.",
    "Check weave, pile and material.":"تحقق من نوع النسج والوبر والمادة.",
    "The 03/2022 insertion cites 580219, already replaced by 58/2021.":"تشير إضافة 03/2022 إلى 580219 الذي استُبدل في 58/2021.",
    "other than goods of man-made fibres":"باستثناء السلع المصنوعة من ألياف من صنع الإنسان.",
    "Check 51/96 and 24/2005.":"راجع 51/96 و24/2005.",
    "Only coins of precious metals.":"العملات المصنوعة من المعادن الثمينة فقط.",
    "other than Pecan nuts":"باستثناء جوز البقان.",
    "Confirm lentils (Mosur) under this item.":"تحقق من انطباق البند على العدس (Mosur).",
    "Check rhodium and 45/2025 Table I items 233 and 232(a).":"راجع الروديوم و45/2025، الجدول الأول البندين 233 و232(a).",
    "Check rhodium and 50/2017 items 415A and 415(a).":"راجع الروديوم و50/2017، البندين 415A و415(a).",
    "Check 50/2017 item 543A and classification.":"راجع 50/2017، البند 543A والتصنيف.",
    "Check parts for electronic toy manufacture against both TRU notes.":"قارن أجزاء تصنيع الألعاب الإلكترونية بمذكرتي وزارة المالية.",
    "Confirm a completely built commercial vehicle.":"تحقق من أن المركبة تجارية ومجمعة بالكامل.",
    "Check spent catalyst or ash and metal content.":"تحقق من الحفّاز المستهلك أو الرماد ومحتوى المعادن.",
    "Check the five specified cases under 50/2017.":"راجع الحالات الخمس المحددة في 50/2017.",
    "Check 11/2021 item 15D and the Chapter 98 provision.":"راجع 11/2021، البند 15D وحكم الفصل 98.",
    "Check the specified gold or silver terms in 45/2025 items 194 and 195.":"راجع شروط الذهب أو الفضة المحددة في 45/2025، البندين 194 و195.",
}


def condition_ar(condition):
    if condition in _AR:
        return _AR[condition]
    match=re.fullmatch(r"Check (45/2025|50/2017) items? ([0-9a-zA-Z (),]+)\.",condition)
    if match:
        return f"راجع الإخطار {match[1]}، البنود {match[2].replace(' and ',' و')}."
    return "راجع الشرط في المصدر الأصلي."
