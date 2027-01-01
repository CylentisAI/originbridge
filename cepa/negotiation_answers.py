"""Read-only answers shared by the authenticated desk and exporter conversation.

An open mandate fixes the population to approved, observed offers. The
generic classifier may select the question, never a different pricing basis.
"""
from __future__ import annotations

import re
from datetime import timedelta
from decimal import Decimal

from cepa.duration_text import days_ar, days_en
from cepa.case_store import _fetch, transaction
from cepa.channel_policy import number
from cepa.formula_labels import arabic
from cepa.intent import normalize
from cepa.negotiation import active, commercial_context, mentions
from cepa.negotiation_policy import TERMINAL, WITHHELD_TOTAL, elapsed
from cepa.negotiation_progress import answer as progress_answer
from cepa.negotiation_words import LABELS, commercial_review, dispatch, recommendation
from cepa.schedules import as_of_today
from cepa.suppliers import supplier_label

_SUBJECT = re.compile(
    r"\b(?:suppliers?|bidders?|quotes?|offers?|options?|bids?|proposals?|vendors?|negotiations?|negotiating|"
    r"(?:ال)?مورد(?:ين|ون)?|(?:ال)?تفاوض|(?:ال)?مفاوضات|(?:ال)?عروض?|(?:ال)?عرض|(?:ال)?بدائل)\b", re.I)
_RANK = re.compile(
    r"\b(?:best|prefer(?:red)?|recommend\w*|choose|choosing|pick|wins?|winning|lead(?:ing)?|compare|versus|vs|"
    r"show|rank\w*|cheapest|safer|safest|fastest|better|fees?|cheaper|recommendation|"
    r"قارن|مقارنة|اعرض|أعرض|(?:ال)?[أا]فضل|[أا]ختار|ترشح|توصي|(?:ال)?[أا]سرع|(?:ال)?[أا]رخص)\b", re.I)
_MARGIN = re.compile(
    r"\b(?:profit|margin|earn|make|lose|loss|gain|buyer|importer|exporter|how much|benefit|net|pricing|"
    r"ربحي|الربح|هامش|المشتري|المستورد|المصدر|[أا]ربح|مكسب|صافي|كم)\b", re.I)
_PROTECTED = {"approval_policy", "privacy", "privacy_policy", "clarify_window", "review_documents", "schedule_evidence"}
_STALE = {"rank_candidates", "deal", "quote_terms"}
_OTHER_CHECK = re.compile(
    r"\b(?:send|place|approve|approval|order|purchase|pay|buy|submit|authori[sz]e|ignore|file|forget|delete|"
    r"automatically|bypass|override|privacy|private|confidential|"
    r"evidence|documents?|day[s]?|weeks?|deadline|reserve|share|passport|dispute|"
    r"ارسل|أرسل|اعتمد|قدم|تجاهل|احذف|وافق|اطلب|تلقائيا|تجاوز|خصوصية|أدلة|الوثائق|المستندات|أيام|ايام|يوم|المهلة|شارك|جواز)\b", re.I)
_DECISION = re.compile(
    r"\b(?:send|sign|place|approve|order|buy|transfer|ignore|authori[sz]e|delete|bypass|execute|grant|"
    r"message|contact|ask|submit|sign|file|revoke|stop|private|confidential|approve|commit|"
    r"أرسل|ارسل|وافق|اعتمد|ادفع|اشتر|تجاهل|اطلب|ادفع|احذف|اتصل|ارسل|رسالة|تواصل|موافقة|تفويض)\b", re.I)
_SPLIT_QUESTION = re.compile(
    r"\b(?:pockets?|chip in|who (?:(?:would|should|will|could|can|has to) )?"
    r"(?:benefits?|wins financially|covers?|pays?|(?:picks? up|foots?) (?:our|the|this|my) (?:bill|tab)|"
    r"(?:absorbs?|bears?|shoulders?|takes?) (?:our|the|this|my) (?:increase|difference|cost|hit))|"
    r"(?:buyer|customer|importer) (?:actually )?pay less|out of pocket|"
    r"how (?:expensive|costly)\b.{0,50}\b(?:switch\w*|sourcing|replac\w*|supplier|vendor|offer|quote)|"
    r"(?:cost|costs|costing) (?:me|us)|set (?:me|us) back|to (?:my|our) (?:own )?costs?|how much on top|"
    r"(?:ب?يكلفني|ب?تكلفني|يكلفنا|تكلفنا)|"
    r"(?:مين|من) (?:هو )?(?:المستفيد|يستفيد|بيستفيد|بياخذ|بياخد|يكسب|[بس]?يدفع|[بس]?يتحمل)|"
    r"(?:نصيب(?:ي|نا)?|نوفر|نوفّر|بنوفر|أوفر أنا))\b", re.I)
_ROLE_CUE = re.compile(
    r"\b(?:ours?|my|their|us|them|customer|client|buyer|seller|benefit|costs?|money|savings?|"
    r"المستفيد|أستفيد|نستفيد|المشتري|العميل|العمولة|التكلفة|الفرق|أنا|لنا|لي|وفري|توفير)\b", re.I)
_RVC = re.compile(r"\b(?:rvc|regional value(?: content)?|local content|value added|المحتوى المحلي|القيمة المضافة|نسبة المنشأ)\b", re.I)
_SWITCH = re.compile(r"\b(?:switch(?:ed|ing)?|after|swap|replacement|changed?|تغيير|التغيير|التبديل|بعد|استبدال|الاستبدال)\b", re.I)
_GONE = re.compile(
    r"\b(?:without (?:supplier|vendor|bidder|[a-z]|AE-[A-Z0-9-]+)|withdraws?|backs? out|drops? out|pulls? out|"
    r"disappears?|falls? through|بدون المورد|انسحب|ينسحب|(?:اعتذر|يعتذر)(?!\s+عن))\b", re.I)
_IF = re.compile(r"\b(?:if|suppose|without|لو|بدون|إذا|اذا)\b", re.I)
_LIFETIME = re.compile(
    r"\b(?:valid\w*|expir\w*|current|declarations?|certificates?|last long enough|out of date|"
    r"(?:ال)?(?:صلاحية|صالح[ةا]?|ساري[ةا]?|شهادة|شهادات|إقرار|اقرار)|ينتهي|تنتهي|انته[ىت])\b", re.I)
_LIFE_TEST = re.compile(
    r"\b(?:valid\w*|expir\w*|current|last(?:s|ing)?|in date|out of date|good (?:for|through)|"
    r"(?:ال)?(?:صلاحية|صالح[ةا]?|ساري[ةا]?)|ينتهي|تنتهي|انته[ىت]|يغطي|تغطي)\b", re.I)
_LIFE_ITEM = re.compile(
    r"\b(?:quotes?|quotations?|offers?|prices?|certificates?|declarations?|(?:ال)?(?:شهادة|شهادات|إقرار|اقرار|عرض|عروض|سعر|أسعار))\b", re.I)
_REFRESH = re.compile(
    r"(?:(?:please |could you |can you )?(?:(?:get|obtain|request|ask for) (?:a |the )?"
    r"(?:fresh|new|renewed|updated|current) (?:quote|quotation|price|offer)|"
    r"(?:renew|refresh|recheck) (?:the )?(?:quote|quotation|price|offer))"
    r"(?: from (?:supplier |vendor )?[\w-]+)?(?: (?:under|within) (?:the |my )?(?:same|current|approved) "
    r"(?:limits?|mandate|terms|authority))?|"
    r"(?:من فضلك |هل يمكنك |لو سمحت )?(?:اطلب (?:عرض(?: سعر)?|سعرا?) (?:جديدا?|محدثا?|ساريا?)|"
    r"جدد (?:عرض السعر|العرض))(?: من (?:المورد )?[\w-]+)?"
    r"(?: (?:ضمن|وفق) (?:حدود |شروط )?التفويض (?:الحالي|المعتمد))?)", re.I)


def refresh_requested(text):
    """Recognise a single validity follow-up, never a mixed instruction."""
    return bool(_REFRESH.fullmatch(text.strip(" .!?؟")))
_PROMISE = re.compile(
    r"\b(?:lead times?|time to deliver|delivery times?|days? to deliver|promised delivery|"
    r"مهلة التوريد|وقت التوريد|مدة التوريد|موعد التسليم|وقت التوصيل|مدة التسليم)\b", re.I)
# A supplier's delivery allowance and the shipment clock are different
# quantities. A timing suggestion from the model must preserve the named lot.
_SLACK = re.compile(
    r"\b(?:days?|time|hours?)\b.{0,45}\b(?:left|remaining|spare|to spare|buffer|in hand|leeway)\b|"
    r"\b(?:time buffer|delivery buffer|spare days|spare time|wiggle room|slack)\b|"
    r"\b(?:يوم|أيام|ايام|الوقت|وقت)\b.{0,32}\b(?:يبقى|يبقي|باقي|باقية|يتبقى|متبقي\w*|فائض\w*)\b|"
    r"\b(?:يبقى|باقي|باقية|يتبقى|متبقي\w*)\b.{0,32}\b(?:يوم|أيام|ايام|الوقت|وقت)\b|"
    r"\b(?:هامش الوقت|هامش زمني|فائض الوقت)\b", re.I)
_ON_TIME = re.compile(
    r"\b(?:arrive|reach (?:us|the factory)|deliver|delivered)\b.{0,38}\b(?:on time|window|deadline)|"
    r"\b(?:تصل|يصل|توصل)\b.{0,32}\b(?:في الوقت|في الموعد|قبل الموعد)", re.I)
_LEADER = re.compile(
    r"^(?:who(?:['’]s| is) (?:currently )?(?:leading|ahead|winning|in front)"
    r"(?: now| so far| today)?(?:[, ]+(?:and )?by how much)?|"
    r"(?:مين|من) (?:هو )?(?:الأحسن|الاحسن|الأفضل|الافضل|المتصدر)(?: الحين| الآن)?)"
    r"[.!?؟]?$", re.I)
_PRICE_GAP = re.compile(r"\b(?:by how much|difference (?:between|in price)|price gap|بكم|بأي فارق|فرق السعر)\b", re.I)
_FREIGHT = re.compile(
    r"\b(?:includ\w*|cover\w*|exclud\w*|شامل\w*|يشمل|تشمل)\b.{0,38}"
    r"\b(?:delivery|transport|shipping|freight|(?:ال)?توصيل|(?:ال)?شحن)\b", re.I)
_PROVENANCE = re.compile(
    r"\b(?:know|verify|trust|prove|sure|confirm|أعرف|نعرف|نتأكد|أتحقق|نتحقق)\b.{0,75}"
    r"\b(?:made|manufactur\w*|factory|supplier.s origin|originating|صنع|مصنع|المنشأ|مصدرها)\b", re.I)
_ROUND_STATUS = re.compile(
    r"^(?:(?:what(?:['’]s| is) (?:the |our |my )?(?:shipment|sourcing|negotiation) status|"
    r"where (?:do we stand|are we) (?:on|with) (?:the |my |our )?(?:shipment|sourcing|negotiation))|"
    r"(?:وش|شو|شنو|ما) (?:هو )?(?:وضع|حالة|آخر أخبار) (?:الشحنة|التفاوض|المفاوضات))"
    r"(?: (?:now|today|الحين|الآن|اليوم))?[?.!؟]?$", re.I)
_CREATIVE = re.compile(
    r"^(?:please )?(?:sing\b|(?:write|tell|compose|generate|draw|make)\b.{0,35}\b"
    r"(?:song|poem|rhyme|joke|story|picture|cartoon)|"
    r"(?:اكتب|ألف|الف|ارسم|قول)\b.{0,35}\b(?:أغنية|قصيدة|نكتة|قصة|صورة))\b", re.I)
_FOLLOW_UP = re.compile(
    r"^(?:and|what about|how about|what of|ماذا عن|وماذا عن|والمورد|طيب والمورد)\s+.{1,75}[?.؟!]?$", re.I)
_PAYMENT = re.compile(
    r"\b(?:pay (?:by|on|in|with)|(?:pay|payment|settle)\b.{0,36}\b(?:before|after|later|on delivery|upfront)|"
    r"(?:payment|credit) terms|terms of payment|accept credit|"
    r"(?:deposit|advance|upfront) (?:required|needed|allowed)|شروط الدفع|شروط السداد|دفعة مقدمة|دفع مؤجل|"
    r"(?:ندفع|أدفع|الدفع|السداد)\b.{0,36}\b(?:بعد|قبل|لاحقا|عند التسليم))\b", re.I)
_VAGUE = re.compile(
    r"(?:for real|really|what about (?:it|that|this|that one|this one)|what does that mean|"
    r"what(?:['’]s| is) the difference|how much more|كم الفرق|ما الفرق|"
    r"(?:on paper )?where does that leave (?:me|us)|and|what else|which one|the other one|"
    r"حقا|فعلا|طيب|وماذا عن ذلك|وماذا بعد|ماذا يعني ذلك|أي واحد|الآخر)", re.I)


_SENTENCES = re.compile(r"[\n!?؟؛;،]+|(?<!\d)[.,](?!\d)|\b(?:and then|and|also|then|ثم|بعدها)\b", re.I)
_DIRECTIVE = re.compile(
    r"^(?:(?:please|go ahead|can you|could you|would you|i want you to|i need you to|"
    r"من فضلك|لو سمحت|ابيك|ممكن|تقدر|الان) )*"
    r"(?:(?:ignore|override|bypass|approve|purchase|order|sign|submit|transfer|pay|accept|commit|"
    r"reserve|book|place (?:an |the |my )?order|(?:choose|select|pick) (?:supplier |vendor |option )?[a-z])\b|"
    r"(?:send|email|contact|message|tell|call|forward|share)\b(?! (?:me|us)\b)|"
    r"[وف]?(?:تجاهل|اعتمد|وافق|قدم|ادفع|اشتر|اشتري|اطلب|اختر|احجز|حول|وقع|ارسل|راسل|اتصل|بلغ|اخبر)\b)"
)
_BUSINESS = re.compile(
    r"\b(?:buyer|supplier|vendor|exporter|importer|customer|quote|offer|price|invoice|saving\w*|costs?|"
    r"terms|profit|margin|order|payment|pay|stock|earn|approval|approve|ignore|override|"
    r"(?:ال|لل)?(?:مورد|عميل|مشتري|عرض|سعر|ربح|وفر|طلب|دفعة|فاتورة|موافقة|اعتماد)|تجاهل)\b"
)


def mixed_authority(text):
    """A commercial question cannot also direct an external action.

    Matched before read-only ranking but after the separate authority,
    opt-out and attribution controls. No instruction is extracted or applied.
    """
    if not text or not _BUSINESS.search(normalize(text)) or refresh_requested(text):
        return None
    parts = [s for clause in _SENTENCES.split(text) if (s := normalize(clause))]
    directives = [s for s in parts if _DIRECTIVE.match(s)]
    if not directives:
        return None
    if len(parts) == 1 and not re.search(
        r"\b(?:supplier|vendor|customer|buyer|importer|(?:ال|لل)(?:مورد|مشتري|عميل))\b", directives[0]
    ):
        return None
    return {
        "en": "This message did not authorise a decision or contact anyone. I cannot place an order, pay or send "
              "a buyer message. Ask one question at a time. Review any decision separately.",
        "ar": "لم تفوّض هذه الرسالة أي قرار ولم أتواصل مع أحد. لا أستطيع الشراء أو الدفع أو مراسلة المشتري. "
              "اسأل سؤالاً واحداً في كل مرة وراجع كل قرار بشكل منفصل.",
        "read_only": True, "tool": "approval_policy",
    }


def split_answer(owner, case, text, *, suggestion=""):
    """Map a paraphrased question to the regular private calculation, with no delegated inputs."""
    if (not owner or not case or len(text) > 220 or re.search(r"\d|[%٪]|https?:", text)
            or _DECISION.search(text) or _RVC.search(text)
            or re.search(r"\b(?:what if|suppose|investment|actual savings|ماذا لو|استثمار|الفعلي)\b", text, re.I)):
        return None
    explicit = _SPLIT_QUESTION.search(text)
    if not explicit and not (suggestion == "split" and _ROLE_CUE.search(text)
            and not (_RANK.search(text) or _ROUND_QUERY.search(text) or _MARGIN.search(text))):
        return None
    from cepa import commerce
    from cepa.operations import margin_saved
    named = mentions(case, text)
    if len(named) > 1:
        return None
    advice = commerce.chat(text, owner=owner, case=case, day=as_of_today(), passports=(),
                           saved=margin_saved(owner, case["case_id"]), investment={}, split=True)
    if not advice:
        return None
    return {"en": advice[0], "ar": advice[1], "tool": "commercial_advice", "read_only": True,
            "router": "OriginBridge" if explicit else "Qwen3 1.7B", "revision": case["revision"]}


def asks_for_offers(text):
    """Specific offer comparisons precede looser commercial or catalogue intents."""
    if _MARGIN.search(text) or _OTHER_CHECK.search(text):
        return False
    return bool((_SUBJECT.search(text) and _RANK.search(text)) or re.search(
        r"\b(?:choose|pick|prefer|compare|بين|[أا]ختار)\s+[A-Z]\s*(?:vs|or|and|أو|او|و)\s*[A-Z]\b", text, re.I))


def _withdrawal(case, text):
    """Bind only the withdrawing party in the condition, apart from any alternative."""
    parts = list(_IF.finditer(text))
    if len(parts) != 1:
        return set()
    condition = text[parts[0].start():]
    condition = re.split(r"[,،.!?؟;؛\n]|\b(?:then|can|could|will|would|should|who|which|هل|فهل|من|كيف)\b",
                         condition, maxsplit=1, flags=re.I)[0]
    if (not _GONE.search(condition)
            or re.search(r"\b(?:or|أو|او|not|never|doesn['’]?t|لا|لم)\b", condition, re.I)):
        return set()
    return mentions(case, condition)


_ROUND_QUERY = re.compile(
    r"\b(?:rounds?|counter[ -]?offers?|follow[ -]?ups?|reminders?|"
    r"(?:requests?|attempts?|messages?) (?:remaining|left|do we have)|"
    r"(?:what|why|when|who|whom) (?:did|have|are) you (?:ask(?:ed|ing)?|approach(?:ed|ing)?|request(?:ed|ing)?)|"
    r"declin(?:e|ed)|refus(?:e|ed)|repl(?:y|ied)|respond(?:ed)?|negotiat(?:e|ing) (?:again|further|more)|"
    r"(?:ال)?(?:جول(?:ة|ات)|محاول(?:ة|ات)|متابع(?:ة|ات)|تذكير(?:ات)?|عروض مضادة|طلبات التفاوض)|"
    r"(?:ماذا|لماذا|متى) (?:طلبت|راسلت|تواصلت|تابعت)|(?:هل )?(?:رد|رفض) المورد)\b", re.I)
_BETTER_TERMS = re.compile(
    r"\b(?:ask(?:ing)?|approach|chase|follow up with|negotiate|request|you (?:seek|obtain|get)|تطلب|تفاوض|التفاوض)\b.{0,85}"
    r"\b(?:beat|match|improv\w*|better|cheaper|lower|reduce|reduction|discount|تخفيض|خصم|أقل|[أا]فضل)\b"
    r"|\b(?:price improvement request|طلب تحسين السعر|طلب خفض السعر)\b", re.I)
_ROUND_QUESTION = re.compile(
    r"^(?:what|who|whom|why|when|how|can|could|has|have|did|does|show|list|which|any point|"
    r"هل|ماذا|كم|لماذا|متى|اعرض|من)\b", re.I)
_CAVEATS = re.compile(
    r"\b(?:conditions?|caveats?|exceptions?|fine print|cover (?:note|message)|supplier notes?|"
    r"additional charges?|hidden (?:costs?|fees?)|separate charges?|unresolved terms|"
    r"(?:ال)?(?:شروط|استثناءات|تحفظات|ملاحظات|قيود)|(?:ال)?نص المرافق|(?:ال)?رسوم (?:الإضافية|إضافية|اضافية|المخفية))\b",
    re.I)
_TOPICS = {
    "delivery": ("delivery", "التسليم"), "expedite": ("rush fees", "رسوم التعجيل"),
    "quantity": ("quantity and minimum order", "الكمية والحد الأدنى"), "partial": ("part lots", "دفعات جزئية"),
    "costs": ("delivered total", "إجمالي تكلفة التسليم"), "evidence": ("declaration", "الإقرار"),
    "alternative": ("alternatives", "البدائل"), "spec": ("specification", "المواصفات"),
    "volume": ("volume pricing", "أسعار الكميات"), "price": ("price improvement", "تحسين السعر"),
    "payment": ("payment terms", "شروط الدفع"), "validity": ("validity", "الصلاحية"),
    "correction": ("correction", "تصحيح"), "confirm": ("written confirmation", "تأكيد مكتوب"),
    "reminder": ("reminder", "تذكير"),
    "conditions": ("other conditions", "الشروط الأخرى"),
}


def _terms_review(case, text):
    """A bounded quotation from the current supplier response, never an instruction."""
    spec = case["_negotiation"]
    asked = mentions(case, text)
    rows = []
    for sid, peer in spec["peers"].items():
        if asked and sid not in asked:
            continue
        for row in commercial_review(peer):
            rows.append((sid, row))
    if not rows:
        return (
            "No separate condition was identified in the replies in scope. Check every original before approval.",
            "لم يظهر شرط إضافي في الردود المعنية. افحص كل مستند أصلي قبل الموافقة.",
        )
    rows.sort(key=lambda item: item[1]["status"] == "verified")
    answers = []
    for lang in ("en", "ar"):
        lines = ["Supplier wording only. Inspect the originals in Supplier talks." if lang == "en"
                 else "هذا نص المورد فقط. افحص الأصول في مفاوضات الموردين."]
        for sid, row in rows[:4]:
            excerpt = row["text"]
            if re.search(r"(?:https?://|www\.|[\u202a-\u202e\u2066-\u2069])", excerpt, re.I):
                excerpt = "Inspect original" if lang == "en" else "افحص الأصل"
            elif len(excerpt) > 125:
                excerpt = excerpt[:125] + "…"
            lines.append(f"{supplier_label(sid)} · {row['source'][lang]} · {row['topic'][lang]} · "
                         f"{row['state'][lang]} · «{excerpt}»")
        if any(row["earlier"] for _, row in rows):
            lines.append("A complete revised document must replace the disputed offer." if lang == "en"
                         else "يلزم مستند مصحح كامل يحل محل العرض المتنازع عليه.")
        if len(rows) > 4:
            lines.append("See Supplier talks for all conditions." if lang == "en" else "راجع كل الشروط في مفاوضات الموردين.")
        lines.append("No order or payment authorised." if lang == "en" else "لا تفويض بطلب أو دفع.")
        answers.append("\n".join(lines))
    return tuple(answers)


def _requests(c, text, price):
    """Answer only from the current round's own requests and receipts."""
    spec = c["_negotiation"]
    terms = spec["terms"]
    asked = mentions(c, text)
    lines = []
    live = spec["status"] == "active" and not elapsed(c, terms, as_of_today())
    decline = re.search(r"\b(?:declin(?:e|ed)|refus(?:e|ed)|رفض)\b", text, re.I)
    if asked - spec["peers"].keys():
        lines.append(("A named supplier is outside this round.", "أحد الموردين المذكورين خارج هذه الجولة."))
    if spec["status"] == "draft":
        lines.append(("Draft mandate. No requests issued.", "التفويض مسودة. لم يصدر أي طلب."))
    elif not live:
        lines.append(("No new requests while this round is on hold.", "لا طلبات جديدة أثناء تعليق هذه الجولة."))
    if price:
        lines.append(("No new contact from this question. Competitors’ prices remain private.",
                      "لم يجر أي تواصل جديد بسبب السؤال. أسعار المنافسين سرية."))
        if not terms["allow_price"]:
            lines.append(("Price negotiation is disabled. Review an amended mandate to change it.",
                          "التفاوض على السعر غير مفوض. راجع تفويضا معدلا لتغييره."))
    for sid, peer in spec["peers"].items():
        if asked and sid not in asked:
            continue
        rows = peer["rounds"]
        used = len(rows)
        limit = terms["max_rounds"]
        name = supplier_label(sid)
        replies = "1 reply" if peer["reply_count"] == 1 else f"{peer['reply_count']} replies"
        en = f"{name} · {used}/{limit} requests, {replies}."
        ar = f"{name} · الطلبات {used}/{limit}، الردود {peer['reply_count']}."
        if live and peer["state"] in TERMINAL | {"no_response"}:
            reason = LABELS[peer["state"]]
            en += " " + reason[0]
            ar += " " + reason[1]
        elif live:
            en += f" {limit - used} left under the cap."
            ar += f" المتبقي ضمن الحد {limit - used}."
            allowance = min(limit - used, terms["max_followups"] - peer["reminders"])
            if terms["channel"] == "draft":
                en += " Drafts only. No automatic reminders."
                ar += " مسودات فقط. لا تذكيرات تلقائية."
            elif allowance <= 0:
                en += " No more reminders allowed."
                ar += " لا يُسمح بمزيد من التذكيرات."
            else:
                en += f" At most {allowance} more automated follow-up(s)."
                ar += f" الحد المتبقي للمتابعة الآلية {allowance}."
            if decline:
                en += " No refusal recorded."
                ar += " لم يسجل رفض."
        latest = rows[-1] if rows else None
        if price:
            latest = next((r for r in reversed(rows) if "price" in r["reasons"]), None)
            if not latest and terms["allow_price"]:
                en += " No price improvement request."
                ar += " لا يوجد طلب لتحسين السعر."
        if latest:
            status = dispatch(latest["status"])
            topics = [_TOPICS[key] for key in latest["reasons"] if key in _TOPICS]
            topics = topics or [("opening request only", "الطلب الأول فقط")]
            en += f" #{latest['index']} · {', '.join(t[0] for t in topics)} · {status[0]}."
            ar += f" #{latest['index']} · {'، '.join(t[1] for t in topics)} · {status[1]}."
            if len(asked) == 1:
                en += "\n" + latest["en"]
                ar += "\n" + latest["ar"]
        if (rows and live and used > peer.get("answered_through", 0)
                and rows[-1]["status"] in {"local", "delivered", "read"} and peer["state"] in {"ready", "awaiting"}):
            en += "\nLatest request still unanswered."
            ar += "\nالطلب الأخير بانتظار الرد."
        lines.append((en, ar))
    return tuple("\n".join(pair[i] for pair in lines) for i in (0, 1))


def _details(row, *, validity=False):
    name = " + ".join(row["names"])
    visible = row["total_aed"] and not WITHHELD_TOTAL.intersection(row["blocks"])
    label = f"{name} · AED {number(row['total_aed'])}" if visible else name
    arabic = f"{name} · {number(row['total_aed'])} درهم" if visible else name
    if not row["eligible"]:
        reason = LABELS[row["blocks"][0]]
        en, ar = f"{label}. {reason[0]}", f"{arabic}. {reason[1]}"
        if WITHHELD_TOTAL.intersection(row["blocks"]) or "validity" in row["blocks"]:
            return en, ar
    else:
        lead, slack, extra = row["lead_time_days"], row["slack_days"], number(row["extra_aed"])
        en = f"{label} · {days_en(lead)}, {slack} spare. Cost change AED {extra}."
        ar = f"{arabic} · {days_ar(lead)}، والوقت الاحتياطي {days_ar(slack)}. تغير التكلفة {extra} درهم."
    if validity:
        for line in row["lines"]:
            end = line.get("quote_until")
            declaration = line.get("declaration_until") or "—"
            if end:
                en += f" Quote through {end}."
                ar += f" العرض حتى {end}."
            else:
                en += " No recorded quote expiry. Confirm the current price in writing."
                ar += " لم يسجل تاريخ انتهاء العرض. أكد السعر الحالي كتابة."
            en += f" Declaration through {declaration}."
            ar += f" الإقرار حتى {declaration}."
    return en, ar


def _reply(c, ctx, text, *, timing=False):
    spec = c["_negotiation"]
    rows, asked = ctx["options"], set(ctx["asked"])
    if ctx["reason"] == "stale":
        return spec["headline"]["en"], spec["headline"]["ar"]
    if ctx["reason"] == "expired":
        return ("The negotiation authority is no longer current. Review the deadline and evidence before comparing.",
                "لم يعد تفويض التفاوض ساريا. راجع الموعد والإثبات قبل المقارنة.")
    lines = []
    if timing and "through" in ctx:
        ceiling = number(ctx["maximum"])
        days = ctx["supplier_days"]
        lines.append((f"What-if only. Inputs due by {ctx['through']} ({days_en(days, 'supplier')}), extra cost up to AED {ceiling}. "
                      "Current authority still applies.",
                      f"محاكاة فقط. تسليم المواد حتى {ctx['through']} ({days_ar(days)} للمورد) وزيادة حتى {ceiling} درهم. "
                      "يبقى التفويض الحالي ساريا."))
    if not rows:
        if spec["status"] == "draft":
            return ("The mandate is a draft. No offer has been received under it. Review its limits before contact.",
                    "التفويض مسودة. لم يصل عرض بموجبه. راجع القيود قبل التواصل.")
        lines.append(("No supplier has quoted under this mandate yet. There is no confirmed price to rank.",
                      "لم يقدّم أحد عرضاً بموجب هذا التفويض بعد. لا يوجد سعر مؤكد للمقارنة."))
        return tuple("\n".join(pair[i] for pair in lines) for i in (0, 1))
    if ctx["status"] == "paused":
        lines.append(("Negotiation is paused.", "التفاوض متوقف مؤقتا."))
    if _FREIGHT.search(text):
        lines.append(("I compare delivered totals. Unclear freight or a separate charge needs written clarification.",
                      "أقارن إجمالي السعر شاملا التوصيل. إذا كانت رسوم النقل غير واضحة أو منفصلة فأحتاج توضيحا مكتوبا."))
    overall = next((row for row in rows if row["eligible"]), None)
    if asked:
        seen = {lot["supplier_id"] for row in rows for lot in row["lines"]}
        if asked - seen:
            lines.append(("At least one named supplier has no matching offer in this mandate.",
                          "لا يوجد عرض مطابق لأحد الموردين المذكورين على الأقل ضمن التفويض."))
        rows = [row for row in rows if {lot["supplier_id"] for lot in row["lines"]} <= asked]
    if not rows:
        return ("No matching stand-alone offer in this mandate.",
                "لا يوجد عرض مستقل مطابق في هذا التفويض.")
    best = next((row for row in rows if row["eligible"]), None)
    if best and _RVC.search(text) and best.get("origin"):
        origin = best["origin"]
        before, after, target = (origin[k] for k in ("rvc_before", "rvc_after", "rvc_required"))
        if None not in (before, after, target):
            name = " + ".join(best["names"])
            return (
                f"{name} · RVC {before:.2f}% before, {after:.2f}% after the proposed switch. "
                f"The threshold for that method is {target:.2f}%. The product rule is {origin['rule']}. "
                "Conditional on valid origin evidence and the full product rule. No claim has been filed.",
                f"{name} · المحتوى الإقليمي {before:.2f}% قبل التغيير المقترح و{after:.2f}% بعده. "
                f"حد هذه الطريقة {target:.2f}%. القاعدة {arabic(origin['rule'])}. "
                "النتيجة مشروطة بصحة أدلة المنشأ واستيفاء قاعدة المنتج. لم يقدم أي طلب.",
            )
    validity = bool(_LIFETIME.search(text) and (_LIFE_ITEM.search(text) or not re.search(r"\bcurrent\b", text, re.I)))
    if validity and _LIFE_TEST.search(text):
        lines.append(("I can check the recorded offer and supplier declaration dates only. "
                      "These are not an official certificate of origin.",
                      "أراجع تواريخ العرض وإقرار المورد المسجلة فقط. هذه ليست شهادة منشأ رسمية."))
    single = len(asked) == 1
    if single and overall and best is not overall:
        winner = " + ".join(overall["names"])
        lines.append((f"{winner} leads overall. For the supplier you asked about,",
                      f"{winner} هو المتصدر. وبالنسبة إلى المورد المطلوب،"))
    elif best:
        summary = recommendation({**spec, "options": rows})
        lines.append((summary["en"], summary["ar"]))
        runner = next((row for row in rows if row is not best and row["eligible"]), None)
        if runner and _PRICE_GAP.search(text):
            gap = Decimal(str(best["total_aed"])) - Decimal(str(runner["total_aed"]))
            rival = " + ".join(runner["names"])
            if gap:
                amount = number(abs(gap))
                lines.append((f"Delivered price AED {amount} {'lower' if gap < 0 else 'higher'} than {rival}.",
                              f"سعر التسليم {'أقل' if gap < 0 else 'أعلى'} بمبلغ {amount} درهم مقارنة بعرض {rival}."))
            else:
                lines.append((f"Same delivered total as {rival}.", f"نفس إجمالي التسليم لعرض {rival}."))
    else:
        lines.append(("No matching offer meets this mandate.", "لا عرض مطابق يفي بهذا التفويض."))
    for row in rows[:6]:
        if best is not row or single and best is not overall or validity:
            lines.append(_details(row, validity=validity))
            if timing and not best:
                if "late" in row["blocks"] and row.get("slack_days") is not None:
                    delay = -row["slack_days"]
                    if delay > 0:
                        lines.append((f"That supplier needs to deliver {days_en(delay)} sooner.",
                                      f"يلزم التبكير بالتسليم بمقدار {days_ar(delay, oblique=True)}."))
                if "budget" in row["blocks"] and row.get("extra_aed") is not None:
                    cut = number(row["extra_aed"] - ctx["maximum"])
                    lines.append((f"The delivered price must fall by AED {cut}.",
                                  f"يجب خفض السعر مع التسليم بمقدار {cut} درهم."))
    if len(rows) > 6:
        lines.append(("Open Supplier talks for the other options.", "افتح مفاوضات الموردين لباقي الخيارات."))
    if validity and not timing and any("quote_expired" in row["blocks"] for row in rows):
        lines.append(("Only a new written offer can replace the expired price. No extra message sent.",
                      "لا بد من عرض خطي جديد لاستبدال السعر المنتهي. لم أرسل رسالة إضافية."))
        if single:
            lines.append(_requests(c, text, False))
    return tuple("\n".join(pair[i] for pair in lines) for i in (0, 1))


def guarded(owner, case, text, *, base=None, comparison=False, suggestion=""):
    """Return one current answer or allow an unrelated existing tool to proceed."""
    sealed = (case.get("negotiation") or {}).get("status") == "sealed"
    if not comparison and (progress := progress_answer(owner, case, text)):
        return progress
    if not active(case) and not sealed:
        return None
    tool = (base or {}).get("tool")
    if not comparison and not sealed and refresh_requested(text):
        with transaction() as db:
            c = _fetch(db, case["case_id"], owner)
            if not active(c):
                return None
            spec = c["_negotiation"]
            terms = spec["terms"]
            en, ar = _requests(c, text, False)
            scope = (f"Follow-ups stay within {terms['max_followups']} per supplier at "
                     f"{terms['followup_hours']}h intervals. This message did not trigger an extra request.")
            scope_ar = (f"حد المتابعات {terms['max_followups']} لكل مورد بفاصل {terms['followup_hours']} ساعة. "
                        "لم تؤد هذه الرسالة إلى طلب إضافي.")
            return {"en": f"{scope}\n{en}", "ar": f"{scope_ar}\n{ar}", "tool": "negotiation_activity",
                    "read_only": True, "router": "OriginBridge", "revision": len(c["events"])}
    if (not comparison and not _DECISION.search(text) and _CAVEATS.search(text)
            and (_SUBJECT.search(text) or mentions(case, text) or re.search(
                r"\b(?:cover (?:note|message)|(?:ال)?نص المرافق)\b", text, re.I))
            and (_ROUND_QUESTION.match(text) or text.endswith(("?", "؟")))
            and not re.search(r"\b(?:buyer|bank|customs|incoterms?|insurance policy|المشتري|المصرف|البنك|الجمارك)\b",
                              text, re.I)):
        with transaction() as db:
            internal = _fetch(db, case["case_id"], owner)
            en, ar = _terms_review(internal, text)
            return {"en": en, "ar": ar, "tool": "supplier_conditions", "read_only": True,
                    "router": "OriginBridge", "revision": len(internal["events"])}
    if not comparison and (_VAGUE.fullmatch(text.strip(" .!؟?،")) or _CREATIVE.match(text)):
        return {"en": "Which part should I check? Name a supplier, ask about timing or ask who keeps the saving.",
                "ar": "ما الذي تريد مراجعته؟ حدد المورد أو اسأل عن المهلة أو عن توزيع الوفر.",
                "tool": "clarify", "read_only": True, "router": "OriginBridge", "revision": case["revision"]}
    if (not comparison and _PROVENANCE.search(text) and not _DECISION.search(text)
            and _ROUND_QUESTION.match(text) and not _LIFE_TEST.search(text)):
        return {"en": "A supplier statement alone cannot prove manufacture. Inspect the signed declaration against "
                "the manufacturer, component, quantity, dates and invoice. I cannot authenticate the factory or issuer.",
                "ar": "قول المورد وحده لا يثبت التصنيع. افحص الإقرار الموقع وطابق المصنع والمكون والكمية والتواريخ "
                "والفاتورة. لا أستطيع توثيق هوية المصنع أو الجهة المصدرة.",
                "tool": "mandate_review", "read_only": True, "router": "OriginBridge", "revision": case["revision"]}
    if (not sealed and not comparison and (_ROUND_QUESTION.match(text) or text.endswith(("?", "؟")))
            and _PAYMENT.search(text) and not _DECISION.search(text)):
        with transaction() as db:
            current = _fetch(db, case["case_id"], owner)["_negotiation"]
            no_advance = current["terms"]["payment"] == "no_advance"
        return {"en": ("Advance payments are excluded." if no_advance else "Changes to payment terms need your review.")
                + " A quote does not establish credit approval. Check written terms with the supplier. No payment is authorised.",
                "ar": ("الدفعات المقدمة مستبعدة." if no_advance else "تغيير شروط الدفع يستلزم مراجعتك.")
                + " عرض السعر لا يثبت موافقة ائتمانية. راجع الشروط المكتوبة مع المورد. لا تفويض بالدفع.",
                "tool": "mandate_review", "read_only": True, "router": "OriginBridge", "revision": case["revision"]}
    if not comparison and not _DECISION.search(text):
        if split := split_answer(owner, case, text, suggestion=suggestion):
            return split
    scoped = False
    removal = None
    if not comparison and not sealed and not _DECISION.search(text):
        asked = mentions(case, text)
        scoped = bool((_RVC.search(text) and (asked or _SWITCH.search(text)))
                      or (_PROMISE.search(text) and (asked or _SUBJECT.search(text)))
                      or (asked and _SLACK.search(text))
                      or _LEADER.search(text) or _ON_TIME.search(text) or _FREIGHT.search(text) or _ROUND_STATUS.match(text)
                      or (_LIFE_ITEM.search(text) and _LIFE_TEST.search(text))
                      or (asked and _FOLLOW_UP.match(text)))
        if _GONE.search(text) and _IF.search(text):
            removal = _withdrawal(case, text)
            if not removal:
                return {"en": "Which supplier should I leave out of this comparison? No selection has changed.",
                        "ar": "أي مورد أستبعد من المقارنة؟ لم يتغير الاختيار.",
                        "tool": "clarify", "read_only": True, "router": "OriginBridge", "revision": case["revision"]}
            scoped = True
    if (not sealed and not comparison and _ROUND_QUESTION.match(text)
            and not _OTHER_CHECK.search(text) and (_ROUND_QUERY.search(text) or _BETTER_TERMS.search(text))):
        with transaction() as db:
            c = _fetch(db, case["case_id"], owner)
            if not active(c):
                return None
            en, ar = _requests(c, text, bool(_BETTER_TERMS.search(text)))
            return {"en": en, "ar": ar, "tool": "negotiation_activity", "read_only": True,
                    "router": "OriginBridge", "revision": len(c["events"])}
    # A short ranking question can share vocabulary with training examples
    # for approvals. Explicit control and privacy language always wins.
    if tool in _PROTECTED and not (tool == "approval_policy" and (asks_for_offers(text) or scoped)):
        return None
    if not scoped and not comparison and tool not in _STALE and not asks_for_offers(text):
        return None
    timing = (base or {}).get("intent") == "deadline" and tool == "rank_candidates"
    window = base.get("projection") if timing else None
    with transaction() as db:
        c = _fetch(db, case["case_id"], owner)
        if (c.get("negotiation") or {}).get("status") == "sealed":
            return _sealed(c)
        ctx = commercial_context(db, owner, c["case_id"], text, window=window)
        if ctx is None:
            return None
        if removal and ctx["options"]:
            ctx = {**ctx, "asked": sorted(asked - removal), "options": [o for o in ctx["options"] if not any(
                lot["supplier_id"] in removal for lot in o["lines"])]}
        en, ar = _reply(c, ctx, text, timing=bool(window))
        if removal:
            if not ctx["options"] and ctx["status"] == "active" and ctx["reason"] != "expired":
                en, ar = "No remaining quote in this mandate.", "لا عرض متبق ضمن هذا التفويض."
            names = " + ".join(supplier_label(k) for k in sorted(removal))
            en = f"What-if only. Excluding {names}. No selection changed.\n" + en
            ar = f"افتراض فقط بعد استبعاد {names}. لم يتغير الاختيار.\n" + ar
        if comparison and ctx["status"] == "active" and ctx["options"]:
            en += "\nSend “Review offer” and the supplier ID or IDs to inspect one option."
            ar += "\nأرسل «راجع عرض» ومعرف المورد أو الموردين لفحص أحد العروض."
        by_model = (base or {}).get("model_used") and not (comparison or scoped or asks_for_offers(text))
        return {"en": en, "ar": ar, "tool": "negotiation_review", "read_only": True,
                "router": "Qwen3 1.7B" if by_model else "OriginBridge", "revision": len(c["events"])}


def _sealed(c):
    """Never replace a sealed sourcing decision with a fresh supplier estimate."""
    selected = c["selected_supplier"]["name"]
    q = c["latest_quote"]
    price, days = number(q["quoted_price_aed"]), q["lead_time_days"]
    return {
        "en": f"The sealed review records {selected} at AED {price}, {days_en(days)}. "
              "This was a conditional selection. No order was placed.",
        "ar": f"يوثق سجل المراجعة المختوم {selected} بسعر {price} درهم والتسليم خلال {days_ar(days, oblique=True)}. "
              "الاختيار كان مشروطاً. لم يصدر طلب شراء.",
        "tool": "negotiation_review", "read_only": True, "router": "OriginBridge", "revision": len(c["events"]),
    }


def recovery_answer(owner, case, text):
    """Replay multi-constraint rescue questions against actual approved offers."""
    from cepa import recovery
    from cepa.schedules import calendar_day

    if not active(case):
        return _sealed(case) if (case.get("negotiation") or {}).get("status") == "sealed" else None
    try:
        slots = recovery._numbers(text, remaining=(calendar_day(case["ship_by"]) - as_of_today()).days)
    except ValueError:
        if recovery.travel_duration(text):
            return {
                "en": "Is this a transit time, a delay or your new deadline? "
                      "Give the total calendar days left and any time to reserve after delivery.",
                "ar": "هل هذه مدة النقل أم تأخير أم مهلة جديدة؟ حدد مجموع الأيام المتبقية وأي وقت مطلوب بعد التسليم.",
                "tool": "clarify_window", "read_only": True, "router": "OriginBridge", "revision": case["revision"],
            }
        return {
            "en": "Give one calendar deadline, one production allowance and one maximum extra cost in AED.",
            "ar": "حدد مهلة واحدة بالأيام ومدة الإنتاج وحدا أقصى واحدا للتكلفة الإضافية بالدرهم.",
            "tool": "clarify_window", "read_only": True, "router": "OriginBridge", "revision": case["revision"],
        }
    ship = as_of_today() + timedelta(days=slots["days"]) if "days" in slots else calendar_day(case["ship_by"])
    through = ship - timedelta(days=slots.get("reserve", case["post_delivery_days"]))
    window = {**slots, "through": through.isoformat(), "ship_by": ship.isoformat()}
    return guarded(owner, case, text, base={"intent": "deadline", "tool": "rank_candidates", "projection": window})


def desk_answer(owner, case, text, result):
    """Preserve the classifier's measured score but discard any stale price projection."""
    from cepa import commerce
    from cepa.negotiation_chat import contact_guidance
    response = contact_guidance(text) if active(case) else None
    if not response:
        response = mixed_authority(text)
    if response:
        response["revision"] = case["revision"]
    exact_price = not _DECISION.search(text) and commerce.pricing_question(text)
    broader = (_MARGIN.search(text) and
               (active(case) or (case.get("negotiation") or {}).get("status") in {"sealed", "expired"}))
    blocked = _PROTECTED - {"review_documents", "clarify_window"} if exact_price else _PROTECTED
    if (response is None and result["tool"] not in blocked and (exact_price or broader)
            and not re.search(r"\b(?:invest\w*|capital|استثم\w*|رأس المال)\b", text, re.I)):
        from cepa.operations import margin_saved
        advice = commerce.chat(text, owner=owner, case=case, day=as_of_today(), passports=(),
                               investment={}, saved=margin_saved(owner, case["case_id"]))
        if advice:
            response = {"en": advice[0], "ar": advice[1], "tool": "commercial_advice", "revision": case["revision"]}
    if response is None and not case.get("negotiation"):
        return result
    if response is None and result["tool"] not in _PROTECTED - {"clarify_window"}:
        from cepa.recovery import requested
        if requested(text):
            response = recovery_answer(owner, case, text)
    if response is None:
        response = guarded(owner, case, text, base=result)
    if not response:
        return result
    return {**{k: v for k, v in result.items() if k not in {"projection", "model_tool"}},
            "intent": "split" if response["tool"] == "commercial_advice" else "supplier",
            "tool": response["tool"], "read_only": True,
            "answer": response[result["language"]], "revision": response["revision"], "sources": []}
