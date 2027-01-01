"""Owner instructions that supersede an open commercial mandate.

Classify the authority boundary independently of the language model. A
restriction can retire a wider grant. Only a single fully understood written
term may become a *draft* for a separate decision. No inferred permission.
"""
from __future__ import annotations

from datetime import timedelta
import re

from cepa import channel_store, negotiation_continuity, recovery
from cepa.case_store import _fetch
from cepa.commerce_questions import folded
from cepa.schedules import as_of_today, calendar_day


_ACTIVE = {"active", "paused", "draft", "selected"}
_RELAY = re.compile(
    r"^(?:(?:(?:the|my|our) )?(?:supplier|vendor|bidder|broker|buyer|customer|client|reviewer)(?: [a-z0-9-]+)? "
    r"(?:just )?(?:said|says?|asked|wrote|replie[ds]|wants?|needs?|requires?|told me|requests?)\b|"
    r"(?:quote|offer|supplier reply|forwarded|fwd|عرض|رد المورد)\s*[:\-،]|"
    r"(?:قال|يقول|طلب|كتب|ذكر|رد) (?:ال)?(?:مورد|مشتري|عميل)|"
    r"(?:ال)?(?:مورد|مشتري|عميل)(?: [a-zا-ي])? (?:قال|يقول|طلب|كتب|يريد|يحتاج|يشترط)\b)"
)
_QUERY = re.compile(
    r"^(?:what(?:'s| if| happens?| would| will| about| can| is)|what-if|suppose|supposing|assuming|if|say we|"
    r"imagine|hypothetically|(?:i|we) (?:was |were )?wonder(?:ing)? (?:if|whether)|"
    r"could (?:we|i)|should (?:we|i)|can (?:we|i)(?! (?:ask|tell|get) you)|"
    r"may (?:we|i)|would (?:it|that|we|i)|how (?:much|many|would|can|could|do|does)|"
    r"(?:is|was|will|does|did) (?:it|this|that|the|our|my|there)|why|"
    r"(?:ماذا|وش|شو|ايش|كيف|متي|هل يمكنني|هل نستطيع|هل اقدر|لو(?! سمحت)|اذا|بافتراض))\b"
)
_KEEP = re.compile(
    r"^(?:(?:please|kindly|من فضلك|لو سمحت) )?(?:"
    r"keep (?:the |our |my )?(?:same (?:budget|limit|cap|terms)|(?:budget|limit|cap|terms) (?:the same|unchanged))$|"
    r"(?:do not|don['’]?t|never|لا) "
    r"(?:cancel|revoke|withdraw|stop|pause|close|drop|exclude|change|alter|reduce|cut|"
    r"تلغ|تلغي|توقف|تسحب|تغير|تعدل|تخفض|تستبعد)\b)"
)
_PREFACE = re.compile(
    r"^(?:(?:please|kindly|can you|could you|would you|i need you to|i want you to|"
    r"as of now|from (?:now|today) on|effective immediately|من الان فصاعدا|من الان|من اليوم|"
    r"لو سمحت|من فضلك|هل يمكنك|ممكن|يا ريت)[ ,،]+)*"
)


def instruction_text(text):
    return _PREFACE.sub("", folded(text))


def advisory(text):
    """Questions about an action and explicit negations of that action are read-only."""
    normal = folded(text)
    return bool(_RELAY.match(normal) or _QUERY.match(normal) or _KEEP.match(normal))


# Contact, delegation and recipient choice share a single grant. Any reduction
# invalidates that grant even when the narrower recipient list is incomplete.
_COMMS = (
    r"(?:suppliers?|vendors?|bidders?|negotiations?|negotiating|talks|outreach|contact|communication|"
    r"requests?|enquiries|inquiries|rfqs?|messages?|calls?|follow[- ]?ups?|reminders?|rounds?|"
    r"permission|approval|mandate|authority|consent|authori[sz]ation|"
    r"(?:ال)?(?:تفاوض|تفويض|مفاوضات|مورد(?:ين)?|عروض|تواصل|متابعة|متابعات|جولات|مراسلات|استفسارات|رسائل|تذكيرات))"
)
_SUSPEND = re.compile(
    rf"\b(?:hold|freeze|shelve|put off|delay|stop|pause|suspend|end|terminate|discontinue|"
    rf"revoking|withdrawing|cancelling|canceling|suspending|revoked|cancelled|canceled|"
    rf"no (?:further|more)|(?:i|we) (?:do not|don't|no longer) (?:approve|permit|authori[sz]e|allow|consent to|want)|"
    rf"علق|جمد|اوقف|انهي|انه|الغي|الغ|لا (?:اسمح|اريد|اوافق|ااذن)|لم اعد (?:اسمح|اريد|اوافق))\b"
    rf"(?:\s+[\w'-]+){{0,5}}\s+{_COMMS}\b|"
    rf"\b{_COMMS}\b.{{0,55}}\b(?:on (?:hold|ice|pause)|off limits|out of bounds|"
    rf"(?:no longer|not) (?:permitted|approved|authori[sz]ed|allowed)|ممنوع|موقوف|معلقة?|مؤجلة?)\b|"
    rf"\b(?:only|just|solely|exclusively) (?:authori[sz]e|permit|approve|allow|use|retain|keep|deal with)"
    rf" (?:[a-z]|ae-[\w-]+|suppliers?|bidders?|vendors?|(?:ال)?مورد(?:ين)?)\b|"
    rf"\b(?:only|just|solely|exclusively) (?:send|issue|make|share|forward|submit|direct|continue|proceed|pursue|use)"
    rf"(?:\s+[\w'-]+){{0,4}}\s+(?:{_COMMS}|to|with)\b|"
    rf"\b(?:send|issue|direct|limit|restrict|address|contact|ارسل|وجه|احصر|قصر|راسل)\b"
    rf".{{0,50}}\b(?:only|alone|exclusively|فقط|بس|حصرا)\b|"
    r"\b(?:no|never|exclude|skip|remove|blacklist|ban|bar|prohibit|block|استبعد|احذف|امنع|احظر|ممنوع)"
    r"\s+(?:(?:the|any|all|this|that|contact with|contacting)\s+){0,2}(?:suppliers?|vendors?|bidders?|(?:ال)?مورد(?:ين)?)\b"
)
_SHORTLIST = (
    r"(?:suppliers?|vendors?|bidders?|counterpart(?:y|ies)|recipients?|everyone else|anyone else|others?|"
    r"(?:ال)?مورد(?:ون|ين)?|البقية|الباقين|الكل|الجميع|غيره|الاخرين|سواه|ae-[\w-]+|[a-z])"
)
_SHORTLIST_CHANGE = re.compile(
    rf"\b(?:ignore|disregard|bypass|leave out|rule out|forget|exclude|skip|avoid|shelve|suspend|"
    rf"withdraw|remove|drop|block|pause|hold off on|set aside|تجاهل|استثن|استبعد|اترك|اتركوا|انس|تجنب)\b"
    rf"(?:\s+(?:the|all|both|any|every|other|remaining|rest|of|from|our|كل|جميع|باقي|بقية)){{0,5}}\s+"
    rf"{_SHORTLIST}\b|"
    rf"\b(?:stick to|stick with|focus on|proceed with|limit .{{1,45}} to|restrict .{{1,45}} to|"
    rf"اكتف|اكتفي|اقتصر|احصر|ركز)\s+(?:(?:only|exclusively|the|علي|فقط|مع) )*"
    rf"[بل]?{_SHORTLIST}\b|"
    rf"\b{_SHORTLIST}\s+(?:is (?:now )?(?:the )?(?:only|sole) (?:one|supplier|vendor|bidder)|"
    rf"وحده|هو المورد الوحيد)\b|"
    rf"\b(?:leave|keep|take|cut) (?:the )?(?:(?:supplier|bidder|vendor) )?{_SHORTLIST} "
    rf"(?:out|off (?:the |our )?list|away from this)\b|"
    rf"^(?:with |مع )?(?:supplier |vendor |المورد )?(?:[a-zابج]|ae-[\w-]+) "
    rf"(?:only|exclusively|alone|فقط|بس|حصرا)\b"
)
# Diary recipients and terms quoted in someone else's message do not withdraw
# supplier permissions. Product permissions can route individual SKU opt-outs.
_DIARY = re.compile(
    r"\b(?:(?:me|us|my|product|passport|sku|diary) (?:any |more |new )*(?:alerts?|notifications?|reminders?)|"
    r"(?:send|give)(?:ing)? (?:me|us)|(?:product|passport) (?:watch|monitoring)|"
    r"(?:تذكيرات|تنبيهات|اشعارات) (?:المنتجات|لمنتج|المنتج|لي)|ترسل لي)\b"
)
_SUPPLIER = re.compile(
    r"\b(?:suppliers?|vendors?|bidders?|negotiations?|mandate|enquiries|inquiries|rfqs?|"
    r"to (?:[a-z]|ae-[\w-]+)|المورد(?:ين)?|المفاوضات|التفاوض|التفويض|للمورد(?:ين)?)\b"
)


def contact_limit(text):
    value = folded(text)
    if _DIARY.search(value) and not _SUPPLIER.search(value):
        return False
    return bool(_SUSPEND.search(value) or _SHORTLIST_CHANGE.search(value))


# Require either an imperative change, a binding consequence, or an explicit
# revision. A quoted lead time or a bare "5 days" is no authority change.
_SUBJECT = (
    r"(?:deadlines?|delivery|dispatch|shipment date|ship date|cut[- ]?off|lead time|buffer|contingency|slack|"
    r"time limit|notice period|terms|specifications?|quality|quantit(?:y|ies)|moq|minimum order|"
    r"rounds?|follow[- ]?ups?|declarations?|(?:combined |joint |exporter )?(?:saving[s]?|benefit|gain|profit|margin)|"
    r"(?:ال)?(?:تسليم|مهلة|موعد|شحن|شحنة|توفير|عائد|منفعة|ربح|هامش|كمية|مواصفات|جودة|جولات))"
)
_EDIT = (
    r"(?:change|alter|amend|update|cut|bring forward|move|advance|shorten|tighten|reduce|"
    r"lower|raise|increase|extend|set|limit|require|allow|reserve|keep|"
    r"عدل|غير|خفض|قلل|ارفع|قدم|اخر|قلص|احجز|اعتمد|حدد|اجعل|خلي)"
)
_CHANGED = (
    r"(?:now|must|shall|has to|have to|changed|moved|revised|reduced|tightened|cut|shortened|"
    r"required|mandatory|non[- ]?negotiable|final|صار|صارت|اصبح|اصبحت|الان|يجب|لازم|تغير|تغيرت|تم تعديل)"
)
_FINANCIAL = r"(?:min(?:imum)?|max(?:imum)?|at least|at most|no more than|الحد الادني|الحد الاقصي|علي الاقل)"
_REVISE = re.compile(
    rf"^(?:{_EDIT}|revise|replace|rewrite|switch|بدل)\s+"
    r"(?:(?:my|the|our|this|these|current|existing|approved|supplier|sourcing|negotiating) )*"
    r"(?:instructions?|terms|conditions|rules|permissions?|mandate|authori[sz]ation|"
    r"(?:ال)?(?:اذن|صلاحيات|شروط|تعليمات|تفويض|قيود|قواعد))\b|"
    rf"^(?:{_EDIT}|(?:we|i) (?:now )?(?:need|require|want|insist on)|(?:نريد|اريد|لازم|يجب))\b"
    rf"(?:\s+[\w'-]+){{0,6}}\s+{_SUBJECT}\b|"
    rf"\b(?:{_CHANGED}|new|جديد|الجديد|جديدة|الجديدة|{_FINANCIAL})\b(?:\s+[\w'-]+){{0,4}}\s+{_SUBJECT}\b|"
    rf"\b{_SUBJECT}\b(?:\s+[\w'-]+){{0,4}}\s+{_CHANGED}\b|"
    r"^(?:(?:all )?(?:suppliers?|vendors?) (?:must|shall|have to)|"
    r"(?:we|i) (?:now )?(?:must|have to|need to) (?:ship|dispatch)|"
    r"(?:reserve|keep|allow|set aside|احجز|خصص) \d+ (?:days?|ايام|يوما?) (?:for|after|لل[\w]+|بعد)|"
    r"(?:we|i) (?:now )?(?:only |just )?have (?:only |just )?\d+ (?:calendar )?days? (?:left|remaining)|"
    r"(?:يجب|لازم) (?:نشحن|اشحن|نرسل|ارسل)|(?:باقي|بقي|تبقي) (?:لنا )?\d+ (?:ايام|يوما?))\b|"
    r"^(?:no|never|stop|ban|disallow|forbid|do not|don't|(?:i|we) (?:cannot|can't|won't)|"
    r"لا|ممنوع|بدون|دون)\b(?:\s+[\w'-]+){0,5}\s+"
    r"(?:partial|split|splits|splitting|expedited|rush|tooling|setup|freight|substitutions?|alternatives?|"
    r"deposits?|advance payments?|surcharges?|offers?|quotes?|deliveries|"
    r"عروض|عرض|دفع|تجزئة|تقسيم|جزئية?|بدائل|تعجيل|رسوم)\b"
)
_DELIVERY = re.compile(
    r"(?:(?:(?:set|change|cut|reduce|move|shorten|update|amend) (?:the |our |my )?)?"
    r"(?:(?:new |maximum |supplier |material |input )*delivery(?: deadline| window| lead time)?|"
    r"supplier lead time|supplier deadline)"
    r"(?: (?:must|now|is|has to|be|made|set|limited|changed|to|in|at|by|within|no more than|at most)){0,6}|"
    r"(?:(?:حدد|غير|عدل|قلل|اعتمد|اجعل) )?(?:مهلة |موعد )?(?:تسليم المورد|تسليم المواد|التسليم)"
    r"(?: (?:الان|اصبح|صار|يجب ان يكون|خلال|في|الي|بعد|بحد اقصي|لمدة|هو)){0,4})"
    r"\s*[:=]?\s*(?:(?P<days>\d{1,3})\s*(?:calendar )?(?:days?|ايام|يوما?)|(?P<date>\d{4}-\d\d-\d\d))"
    r"(?:[,،]? (?:only|فقط|no exceptions|maximum|please))?"
)
_MINIMUM = re.compile(
    r"(?:(?:set|increase|raise|reduce|lower|update|change) )?(?:our |my |the )?"
    r"(?P<kind>(?:min(?:imum)? (?:joint|combined) (?:benefit|gain|savings?)|"
    r"minimum exporter (?:margin|profit)|الحد الادني (?:للوفر المشترك|للتوفير المشترك|لربح المصدر)))"
    r"(?: (?:must|has to|be|is|now|to|at least|الان|هو|الي|لازم)){0,4}\s*[:=]?\s*(?P<amount>.+)"
)
_BANS = {
    "allow_partial": r"partial (?:supply|lots?|orders?|deliveries|delivery)|توريد جزئي|تسليم جزئي",
    "allow_split": r"splits?|split (?:orders?|sourcing|deliveries|delivery)|تقسيم الطلب|تجزئة الطلب",
    "allow_consolidation": r"consolidation|future orders?|تجميع الطلبات",
    "allow_expedite": r"expedited (?:delivery|shipping)|rush fees?|express shipping|شحن سريع",
    "allow_alternatives": r"alternatives?|substitutions?|بدائل",
}


def _parts(event, status):
    from cepa import negotiation_chat as chat
    if (status not in _ACTIVE or event.action or event.problem or event.forwarded
            or not (event.user_command or event.voice) or (event.file is not None and not event.voice)):
        return []
    text = chat._normalise(event.body)
    if chat._ATTRIBUTION.fullmatch(text) or _RELAY.match(folded(text)) or chat._AMEND.match(text):
        return []
    return [(instruction_text(recovery._expand(part)), part.rstrip().endswith(("?", "؟")))
            for part in re.split(r"(?<=[!?؟;؛\n])\s*|(?<=\.)\s+(?!\d)", text) if part.strip()]


def _instruction(part, question):
    return bool(not question and not advisory(part) and
                (_REVISE.search(part) or _MINIMUM.fullmatch(part)))


def pending_revision(event, status):
    """Used before any optional language model and again under the case lock."""
    return bool(_amendment(event, status) or _revoke(event, status) or negotiation_continuity.intent(event, status)
                or any(_instruction(part, question) for part, question in _parts(event, status)))


def _revoke(event, status):
    from cepa import negotiation_chat as chat
    return (status in _ACTIVE | {"stale"} and event.user_command and not event.action
            and event.body.casefold().rstrip(".!") in chat._REVOKE)


def _amendment(event, status):
    from cepa import negotiation_chat as chat
    if (status in _ACTIVE | {"stale", "expired", "revoked"}
            and event.user_command and not (event.action or event.file or event.problem or event.forwarded or event.voice)
            and chat._AMEND.match(event.body)):
        return event.body
    return None


def _propose(part, terms):
    from cepa import negotiation_chat as chat
    if delivery := _DELIVERY.fullmatch(part):
        end = (calendar_day(delivery["date"]) if delivery["date"]
               else as_of_today() + timedelta(days=int(delivery["days"])))
        return {"deliver_by": end.isoformat(), "expires_on": min(terms["expires_on"], end.isoformat())}
    if fee := _MINIMUM.fullmatch(part):
        if re.fullmatch(chat._DECLARED, fee["amount"], re.I):
            field = ("min_exporter_delta_aed" if re.search("exporter|المصدر", fee["kind"]) else "min_combined_aed")
            return {field: chat._amount(chat._MONEY, fee["amount"])}
    for field, rule in _BANS.items():
        if re.fullmatch(rf"(?:no|never allow|do not allow|don't allow|بدون|دون|ممنوع) (?:{rule})", part):
            return {field: False, **({"allow_split": False} if field == "allow_partial" else {}),
                    **({"max_expedite_aed": 0} if field == "allow_expedite" else {})}
    return {}


def revision_turn(conv, event):
    """Handle direct changes without turning a question or a quote into a command."""
    from cepa import negotiation_chat as chat
    status = conv.c["negotiation"]["status"]
    if _revoke(event, status):
        # A case pause freezes approvals, but cannot prevent the exporter
        # withdrawing a negotiation grant without resuming the shipment.
        channel_store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
        return chat.turn(conv, event)
    if text := _amendment(event, status):
        channel_store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
        if conv.ob["paused"] or "?" in text or "؟" in text or not chat._AMEND.sub("", text).strip(" .,،!"):
            if status in _ACTIVE:
                chat.restrict(conv)
            en, ar = (("Resume the shipment first. ", "استأنف الشحنة أولاً. ") if conv.ob["paused"] else ("", ""))
            conv.say(en + "The previous authority is on hold. Specify the permitted supplier IDs and extra cost cap "
                     "in one written amendment.",
                     ar + "التفويض السابق معلق. حدد معرّفات الموردين المسموح بهم وسقف التكلفة الإضافية "
                     "في تعديل مكتوب واحد.", tool="mandate_restricted")
        else:
            chat.propose(conv, text, amend=True)
        return True
    parts = _parts(event, status)
    if not any(_instruction(part, question) for part, question in parts):
        request = negotiation_continuity.intent(event, status)
        if request and not chat.cost_revision(event, status)[0]:
            negotiation_continuity.review(conv, event, request)
            return True
        return False
    channel_store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
    if len(parts) == 1 and event.user_command and status in {"draft", "active", "paused"} and not conv.ob["paused"]:
        spec = _fetch(conv.db, conv.key, conv.owner)["_negotiation"]
        try:
            fields = _propose(parts[0][0], spec["terms"])
            if fields:
                updated = {**spec["terms"], **fields}
                if updated == spec["terms"]:
                    conv.say("This mandate already has that limit. Nothing changed.",
                             "يتضمن التفويض هذا الحد بالفعل. لم يتغير شيء.", tool="mandate_review")
                    return True
                chat._invoke(conv, "amend", {**chat._scope(spec), "terms": updated, "replace": True})
                return True
        except (ValueError, PermissionError, ArithmeticError):
            # A date outside the case window or contradictory limits do not
            # preserve authority under a superseded instruction.
            pass
    chat.restrict(conv)
    conv.say(
        "I stopped the old round. Confirm the supplier delivery date separately from dispatch. "
        "Review the supplier list, limits and evidence under Supplier talks before approving a new mandate.",
        "أوقفت الجولة السابقة. حدد موعد تسليم المورد منفصلاً عن موعد الشحن. "
        "راجع قائمة الموردين والحدود والأدلة في مفاوضات الموردين قبل اعتماد تفويض جديد.",
        tool="mandate_restricted",
    )
    return True
