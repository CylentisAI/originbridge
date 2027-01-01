"""Read-only product questions in the exporter's existing conversation.

A follow-up resolves to an owner-scoped alert or a specific shipment/version.
Neither a remembered turn nor a supplier's statement grants permission.
"""
from __future__ import annotations

import re

from cepa.duration_text import days_ar, days_en
from cepa import channel_store, product_watch, product_timing
from cepa.commerce_questions import folded
from cepa.dialogue import previous
from cepa.schedules import as_of_today

_VERSION = re.compile(
    r"\b(?:which|what|whose|current|check|tell me|show|different|saved|scheduled|upcoming|effective|old|changed|new|later)\b"
    r".{0,80}\b(?:edition|version|revision)s?\b|\b(?:edition|version|revision)s?.{0,65}\b(?:passport|product|shipment|sku|lot|in use|effective)\b"
    r"|(?:اي|ما|شو|متي|رقم|ماهو|موعد).{0,42}(?:نسخة|اصدار|سريان)|(?:الاصدار|النسخة).{0,25}(?:الشحنة|المنتج|الجواز|الحالي)"
)
_LOT = re.compile(
    r"\b(?:shipment|consignment|product|sku|passport|lot|goods|dispatch)\b|الشحنة|المنتج|الجواز"
)
_EXPIRY = re.compile(
    r"\b(?:expir(?:e|y|ing|ed|ation|es)|lapse[sd]?|run[s]? out|valid (?:through|to|until|for)|"
    r"how (?:many days|long) (?:left|before|until|remain\w*|do we have))\b|"
    r"متي (?:ينتهي|تنتهي|ينقضي|تخلص)|(?:اي |اول )(?:اقرار|شهادة).{0,60}(?:ينتهي|تنتهي)|"
    r"الانتهاء|الصلاحية|مدة السريان|كم (?:يوم|باقي)"
)
_RENEW = re.compile(
    r"\b(?:renew\w*|extend the (?:declaration|certificate)|(?:updated|replacement|fresh|new) "
    r"(?:(?:origin|supplier|signed) )?declaration|renewal draft)\b|"
    r"(?:تجديد|نجدد|جدد|تجدد|اجدد|تحديث الاقرار|اقرارا? (?:منشا )?(?:جديد|محدث))"
)
_CHANGE = re.compile(
    r"\b(?:what(?:'s| has)? (?:just )?changed|what does (?:that|this|the alert) mean|"
    r"why (?:the |this |that )?(?:alert|warning|change)|what triggered|which (?:sku|lot|product|shipment)"
    r" (?:is|was|has)|(?:product|sku|shipment)s? at risk|how much (?:is )?at risk|"
    r"what (?:should|can|do) (?:i|we) do|what do (?:i|we) need|what now|"
    r"what is (?:my |the )?exposure|how do (?:i|we) fix (?:this|that)|can you explain (?:this|that))\b|"
    r"(?:لماذا|اي منتج|ما الذي تغير|اي شحنة|وش تغير|شو تغير|ماذا تغير|ما المخاطر|ما سبب|ما العمل|ما المطلوب|ماذا افعل|شو اعمل|كم (?:القيمة|المبلغ))"
)
_ALERT = re.compile(
    r"\b(?:alerts?|notification[s]?|warning[s]?|expiries)\b|(?:تنبيه|اشعارات|التنبيهات|التحذير)"
)
_ALTERNATIVES = re.compile(
    r"\b(?:replacements?|replace\w*|alternatives?|back[- ]?ups?|anyone else|who else|other (?:vendors?|supplier[s]?))\b|"
    r"(?:البديل|البدائل|مورد بديل|موردين بديلين|بدلاء|بديل|بدائل|يحل محله|مورد اخر|غيره|نستبدل)"
)
_PRICE = re.compile(r"\b(?:cost|fx|rate|price|exchange|repricing|increase)\b|تكلفة|سعر|سعر الصرف")
_REVIEW = re.compile(
    r"\b(?:reviewer|rejected|corrected|remediation|returned|rejection|review request|signed pack|"
    r"seal|submission|dossier|appeal|challenge|signed copy|pack version|version of the pack)\b|"
    r"رفض|المراجع|المعترض|الاعتراض|الحزمة|التوقيع|التصحيح"
)
_UNRELATED = re.compile(
    r"\b(?:assuming|suppose|margin|invest\w*|buyer|customer|profit|forecast|actuals?|"
    r"negotiat\w*|quotes?|quotations?|offers?|counteroffer|rfq|incoterm|receipt|payment|order|mandate|dispute|"
    r"declaration attached|letter of credit|reconciliation|lc)\b|"
    r"(?:المشتري|التفاوض|العميل|الهامش|الدفع|عرض السعر|سعر المورد|الاعتماد المستندي|الصافي)"
)
_WHAT_IF = re.compile(r"\b(?:if|اذا|لو)\b")
_FIRST = re.compile(r"\b(?:first|earliest|soonest|next|اولا|اول|اقرب)\b")
_DECLARATION = re.compile(r"\b(?:declarations?|(?:ال)?اقرار(?:ات)?)\b")
_WRITES = re.compile(
    r"(?:^|\b)(?:approve|agree|accept|release|submit|purchase|sign|change my|send|contact|"
    r"اعتمد|وافق|ارسل|اكد|ادفع|تواصل)\b"
)


def _answer(conv, event, en, ar, *, item=None, product=None, tool="alerts"):
    channel_store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
    links = {}
    if item:
        links.update(alert_id=item["id"], passport_id=item["product"])
    elif product:
        links["passport_id"] = product
    conv.say(en, ar, tool=tool, read_only=True, **links)
    return True


def _renewal(item):
    due = item["due"]
    tag = f"{item['sku']} · {item['line_id']} · {due}"
    name = product_watch._citation(item.get("recipient"))
    authority = (
        "The saved request is private. Inspect the recipient and source in Passports before any handoff. "
        "No supplier was contacted by this message.",
        "الطلب المحفوظ خاص. راجع المستلم والمصدر في الجوازات قبل إرساله. لم أتواصل مع أي مورّد بهذه الرسالة.",
    )
    info=item.get("renewal")
    if info and "parts" in info:
        lines=[]
        for i in (0,1):
            details="\n".join(f"{part['recipient']} · {part['lot']['quantity']} {part['lot']['unit']} · {part['explanation'][i]}" for part in info["parts"])
            lines.append(f"{tag}\n{info['explanation'][i]}\n{details}")
        return tuple(lines)
    if info and (info["request"] or info["state"]=="review_route"):
        label=info["explanation"]
        return (f"{tag}\n{name}\n{label[0]} No new action taken.",
                f"{tag}\n{name}\n{label[1]} لم أنفذ إجراءً جديدًا.")
    return (
        f"{tag}\nRenewal draft · {name}\n{item['draft']}\n{authority[0]}",
        f"{tag}\nمسودة التجديد · {name}\n{item['draft_ar']}\n{authority[1]}",
    )


def _other(item):
    leads = item.get("alternatives", [])
    ref = f"{item['sku']} · {item['line_id']} · {item['due']}"
    if not leads:
        return (
            f"{ref}\nI found no compatible alternative lead in the directory. Verify renewal with this supplier.",
            f"{ref}\nلم أجد مورّدًا بديلًا مطابقًا في الدليل. راجع التجديد مع المورّد.",
        )
    en = ", ".join(f"{v['name']} ({days_en(v['days'])})" for v in leads)
    ar = "، ".join(f"{v['name']} ({days_ar(v['days'])})" for v in leads)
    return (
        f"{ref}\nOther leads · {en}. Estimated lead times. Check specification, origin and availability. No outreach authorised.",
        f"{ref}\nبدائل محتملة · {ar}. المهل تقديرية. تحقق من المواصفات والمنشأ والتوافر. لا يوجد تفويض تواصل.",
    )


def _summary(conv, e, items):
    if not items:
        return _answer(
            conv,
            e,
            "No open alerts in this scope. Check monitoring and quiet hours in Passports.",
            "لا توجد تنبيهات مفتوحة في هذا النطاق. راجع المتابعة وساعات الهدوء في الجوازات.",
        )
    if len(items) == 1:
        return _answer(conv, e, *product_watch.describe(items[0]), item=items[0])
    lines = [(item["en"], item["ar"]) for item in items[:4]]
    en = "\n".join(line[0] for line in lines)
    ar = "\n".join(line[1] for line in lines)
    return _answer(
        conv,
        e,
        en + f"\n{len(items)} items. Specify the SKU or material to inspect one.",
        ar + f"\nعدد التنبيهات {len(items)}. حدّد رمز المنتج أو رقم المادة لفحص أحدها.",
    )


def _contains(question, code):
    return bool(code and re.search(r"(?<![\w./-])" + re.escape(folded(code)) + r"(?![\w./-])", question))


def _referenced_skus(db, owner, q):
    """Do not resolve an explicit unknown or inactive SKU to the active lot."""
    owned = {folded(r[0]) for r in db.execute("SELECT sku FROM ob_products WHERE owner=?", (owner,))}
    named = {sku for sku in owned if _contains(q, sku)}
    for token in re.findall(r"(?<![\w./-])([a-z0-9][a-z0-9_./-]{1,59})(?![\w./-])", q):
        code = token.rstrip(".")
        if re.fullmatch(r"(?:bom-?|v)\d+|\d+(?:h|d|days?)", code):
            continue
        if re.search("[a-z]", code) and re.search("[0-9]", code):
            named.add(code)
    for code in re.findall(r"\b(?:sku|للمنتج|رمز المنتج)\s*[#:]?\s+([a-z0-9][a-z0-9_./-]{1,59})\b", q):
        if code not in {"is", "has", "was", "will", "should", "do", "are", "can", "at", "or", "and", "for", "in"}:
            named.add(code)
    return named


def lookup(conv, e):
    if e.action or e.forwarded or e.problem or not (e.user_command or e.voice) or (e.file and not e.voice):
        return False
    q = folded(e.body)
    if not q or _REVIEW.search(q):
        return False
    version = bool(_VERSION.search(q) and _LOT.search(q))
    renewal = bool(_RENEW.search(q))
    expiry = bool(_EXPIRY.search(q))
    if expiry and re.search(r"\bprices?\b", q) and not _DECLARATION.search(q):
        return False
    alerts = bool(_ALERT.search(q))
    other = bool(_ALTERNATIVES.search(re.sub(r"replacement declaration", "", q)))
    changed = bool(_CHANGE.search(q))
    if not (version or renewal or expiry or alerts or other or changed):
        return False
    if (_UNRELATED.search(q) or (_WRITES.search(q) and not renewal)
            or (_WHAT_IF.search(q) and not (other and renewal))):
        return False
    db, owner, key = conv.db, conv.owner, conv.key
    named = _referenced_skus(db, owner, q)
    if version and key:
        timing = product_timing.for_case(db, owner, key, as_of_today())
        if timing and (not named or named == {folded(timing["sku"])}):
            return _answer(conv, e, *product_timing.explain(timing), tool="alerts", product=timing["product"])
    prior, stale = previous(conv) or ({}, True)
    rebound = not stale and prior.get("tool") in {"alerts", "product_alert", "renewal"}
    source = (prior.get("alert_id") or prior.get("source")) if rebound else None
    active = [
        a
        for a in product_watch.list_alerts(db, owner)
        if (a["status"] in {"queued", "sent"} or (renewal or expiry or other) and a["status"]=="read") and a["monitored"]
    ]
    by_sku = {a["sku"] for a in active if folded(a["sku"]) in named}
    if any(s in q for s in ("passport", "جواز")) and not (alerts or expiry or renewal):
        return False
    direct = bool(alerts or named or renewal or expiry)
    if not direct and not source:
        return False
    if q in {
        "alerts",
        "my alerts",
        "all alerts",
        "product alerts",
        "show alerts",
        "show my alerts",
        "تنبيهات",
        "التنبيهات",
        "تنبيهاتي",
        "كل التنبيهات",
    }:
        return _summary(conv, e, active)
    if named and {folded(code) for code in by_sku} != named:
        return _summary(conv, e, []) if renewal or expiry or alerts or other else False
    if by_sku:
        items = [a for a in active if a["sku"] in by_sku]
    else:
        items = [a for a in active if a["case_id"] == key or (source and a["id"] == source)]
    if renewal or other:
        items = [a for a in items if a["kind"] == "declaration" and a.get("draft")]
    elif expiry:
        kinds = {"declaration"} if _DECLARATION.search(q) else {"declaration", "document"}
        items = [a for a in items if a["kind"] in kinds]
    elif _PRICE.search(q):
        items = [a for a in items if a["kind"] == "changes"]
    if re.search(r"\bbom[- ]?\d", q):
        items = [
            a
            for a in items
            if _contains(q, a.get("line_id"))
            or any(_contains(q, v.get("line_id")) for v in a.get("observations", []))
        ]
    if expiry and _FIRST.search(q) and items:
        earliest = min(a["due"] for a in items)
        items = [a for a in items if a["due"] == earliest]
    elif len(items) > 1 and source and not by_sku:
        specific = [a for a in items if a["id"] == source]
        if specific:
            items = specific
    if not items and not alerts and not named:
        return False
    if len(items) != 1:
        return _summary(conv, e, items)
    item = items[0]
    if item.get("draft"):
        from cepa.product_renewal import enrich
        enrich(db,owner,as_of_today(),[item])
    if other:
        return _answer(conv, e, *_other(item), item=item)
    if renewal:
        return _answer(conv, e, *_renewal(item), tool="renewal", item=item)
    return _answer(conv, e, *product_watch.describe(item), item=item)
