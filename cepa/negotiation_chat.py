"""Exporter conversation adapter. Free speech proposes. Only exact gates authorise."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
import json
import re
import time

from cepa.duration_text import days_ar, days_en
from cepa import channel_store as store
from cepa.case_store import _fetch, get_case, PermissionGateError
from cepa.channel_input import DIGITS
from cepa.channel_policy import Plan, permission, valid_gate
from cepa.commerce_questions import folded
from cepa.import_duty import basis_text
from cepa.negotiation_constraints import (
    advisory, contact_limit, instruction_text, pending_revision as pending_revision, revision_turn as revision_turn,
)
from cepa.negotiation_terms import _COUNT, _DAY, _NUM, _UNITS, decimal_value, units_for
from cepa.schedules import as_of_today, calendar_day
from cepa.suppliers import is_sample, short_id

_INTENT = re.compile(r"\b(?:negotiat(?:e|ion|ing)|mandate|sourcing authority|additional expenditure|extra (?:spend|budget)|"
                     r"spend (?:up to |another |an additional |an extra )|تفاوض|التفاوض|تفويض|ميزانية إضافية|إنفاق|انفاق)\b", re.I)
_START = re.compile(r"^(?:please )?(?:start |draft |set |propose |let.s )?(?:a )?(?:negotiat(?:e|ion|ing)|mandate|commercial mandate|"
                    r"ابدأ التفاوض|تفاوض|تفويض|التفاوض)\b", re.I)
_AMEND = re.compile(
    r"^(?:please |من فضلك |لو سمحت )?(?:(?:amend|update|revise|change) (?:the |my |our |this )?mandate"
    r"|عدّ?ل التفويض|تعديل التفويض|حدّ?ث التفويض)\b", re.I)
_MONEY = rf"(?:(?:AED|DHS|درهم)\s*)?({_NUM})(?:\s*(k)\b)?(?:\s*(?:AED|DHS|درهم(?:ا)?)\b)?" \
             rf"(?!\w|[.,]\d|\s*[%٪]|\s*(?:{_DAY}|{_UNITS}|rounds?|weeks?|months?|hours?|messages?|جولات|ساعات|أسابيع|أشهر)\b)"
_BUDGET = rf"(?:\b(?:spend|allow|budget|limit|cap|maximum|another|additional|extra|sourcing premium|ميزانية|سقف|حد|إنفاق|انفاق|بحد أقصى|أصرف)" \
          rf"(?:\s+(?:up to|at most|no more than|at|to|of|is|an|another|additional|extra|cost|spend|budget|limit|cap|إضافي(?:ة)?|بحد أقصى)){{0,5}})\s*[:=]?\s*{_MONEY}"
_LIMITS = {
    "max_expedite_aed": r"(?:expedite|rush|express|تعجيل)(?: fee| shipping)?(?: up to| limit| cap| بحد أقصى)?",
    "max_tooling_aed": r"(?:tooling|setup|القوالب)(?: fee| limit| cap| up to| بحد أقصى)?",
    "min_combined_aed": r"(?:minimum (?:joint |combined )?(?:benefit|gain|saving)|min benefit|أدنى منفعة)",
    "min_exporter_delta_aed": r"(?:minimum (?:exporter |my )?(?:margin|profit)|ربح أدنى)",
}
_SPECIFIC = [rf"\b{rx}\s*[:=]?\s*{_MONEY}" for rx in _LIMITS.values()]
_EXTRA = (rf"{_MONEY}\s*(?:extra|additional|more|إضافي(?:ة)?|اضافي(?:ة)?|زيادة)\b"
          rf"(?!\s*(?:{_DAY}|{_UNITS}|weeks?|months?|hours?|rounds?|messages?)\b)")
_SHORT = rf"^(?:negotiat(?:e|ion)|mandate|تفاوض|تفويض)\s+{_MONEY}"
_NONE = r"\b(?:no extra (?:spend|cost)|no increase|without extra cost|دون تكلفة إضافية|بدون زيادة)\b"
_DENY = r"(?:no|without|never|avoid|do not|don['’]?t|must not|cannot|لا|بدون|دون|منع)"
_DECLARED = (rf"(?<![\w.,])(?:AED|DHS|درهم)\s*{_NUM}(?:\s*k\b)?"
             rf"|(?<![\w.,]){_NUM}(?:\s*k\b)?\s*(?:AED|DHS|درهم(?:ا)?)\b")
_VALUE = re.compile(
    rf"(?P<before>{_DECLARED})\s+(?:export\s+)?(?:shipment|consignment|شحنة)\b"
    rf"|\b(?:(?:shipment|consignment|(?:ال)?شحنة)\b[^\d.!?؟\n]{{0,80}}?"
    rf"\b(?:worth|valued at|value|بقيمة|قيمتها|بمبلغ)|(?:value of (?:the )?(?:shipment|consignment)|قيمة الشحنة))"
    rf"\s*(?:is\b|of\b|هي\b|[:=])?\s*(?P<after>{_DECLARED})",
    re.I,
)
_STOP_TERMS = {"pause mandate", "pause negotiation", "hold negotiation", "أوقف التفاوض", "إيقاف التفاوض", "اوقف التفويض"}
_REVOKE = {"revoke mandate", "cancel mandate", "cancel negotiation", "revoke negotiation", "withdraw mandate",
           "إلغاء التفويض", "ألغ التفويض", "إلغاء التفاوض", "الغاء التفويض"}
_ATTRIBUTION = re.compile(
    r"(?:forward|quote from|offer from|عرض من|رد من)\s+(?:(?:supplier|المورد)\s+)?"
    r"([A-Z0-9\-]+)\s*[:،-]?\s*(.*)", re.I | re.S)
_CONTACT = (
    r"(?:contact(?:ing)?|messag(?:e|ing)|call(?:ing)?|talk(?:ing)?|speak(?:ing)?|email(?:ing)?|approach(?:ing)?|"
    r"reach(?:ing)? out|ask(?:ing)?|request(?:ing)?|send(?:ing)?|writ(?:e|ing)|negotiat(?:e|ing)|communicat(?:e|ing)|"
    r"chase|chasing|follow(?:ing)?[- ]?up|remind(?:ing)?|ping(?:ing)?|nudg(?:e|ing)|"
    r"bother(?:ing)?|(?:work|deal)(?:ing)? with|"
    r"(?:ال|ت)?تواصل|اتصال|تتصل|(?:تراسل|تخاطب|ترسل|تفاوض|تكلم|تتابع|تطلب)(?:ه|هم|ها)?|"
    r"تتكلم|تتعامل|تحدث|مراسلة|تواصل)"
)
_DIRECT_CONTACT = (
    r"(?:contact|approach|ask|message|call|email|chase|remind|ping|"
    r"(?:work|negotiate|talk|speak|deal|communicate|follow[- ]?up) (?:with|to)|"
    r"(?:reach out|write) to)"
)
_EXCLUSIVE = (
    r"(?:(?:only|just|solely|exclusively)\s+(?:(?:want|need|allow)(?: you)? to )?"
    rf"(?:{_DIRECT_CONTACT}|authori[sz]e|approve|permit|"
    r"(?:send|issue|direct)(?: (?:enquir(?:y|ies)|inquir(?:y|ies)|rfqs?|messages?|requests?))? to)|"
    rf"(?:{_DIRECT_CONTACT}|work|negotiate|talk|speak|deal|communicate|follow[- ]?up)\s+"
    r"(?:only|just|solely|exclusively)(?:\s+(?:to|with))?|"
    r"(?:تواصل|تعامل|تفاوض|تكلم|تحدث|تابع)\s+(?:فقط|بس|حصرا)\s+مع|"
    r"(?:راسل|اتصل|خاطب|كلم)\s+(?:فقط|بس|حصرا)|"
    r"(?:فقط|بس|حصرا)\s+(?:ا?تعامل|تواصل|تفاوض|تكلم|تحدث|تابع)\s+مع)"
)
_ONLY_SUFFIX = re.compile(
    rf"\b(?:{_DIRECT_CONTACT}|"
    r"(?:issue|send|direct)(?: (?:enquir(?:y|ies)|inquir(?:y|ies)|rfqs?|messages?|requests?))? to|"
    r"تفاوض مع|تواصل مع|تعامل مع|تحدث مع|تكلم مع|تابع مع|راسل|خاطب|كلم|"
    r"(?:ارسل|أرسل)(?: (?:ال)?(?:استفسارات|طلبات|رسائل))? (?:إلى|الى))\s+"
    r"(?P<names>[^.!?\n؟،;:]{1,110}?)\s+(?:only|alone|exclusively|فقط|بس|وحده|حصرا|"
    r"(?:and )?(?:nobody|no[- ]?one|nothing) else|(?:و)?لا (?:احد|أحد) (?:غيره|سواه))\b", re.I)
_RESTRICTION = re.compile(
    rf"\b{_EXCLUSIVE}\s+"
    r"|\b(?:restrict|limit|narrow|change)\s+(?:the\s+)?(?:recipients?|suppliers?|bidders?|vendors?)\s+to\b"
    r"|"
    rf"\b(?:{_DENY}|no more|no longer|not to|can['’]?t|stop|cease|suspend|halt|cancel|pause|hold off|"
    rf"forbid|stop all|stop any|quit|توقف عن|كف عن|أوقف|اوقف|وقف|امنع|ممنوع|ولا|"
    rf"ما (?:[أا]بيك|[أا]بغاك|[أا]بغى|[أا]ريدك|ودي))\b"
    rf"(?:\s+\w+){{0,4}}\s+{_CONTACT}\b"
    r"|\b(?:withdraw|revoke|rescind|remove|cancel|limit|change|restrict|suspend|halt|stop|freeze|pause|"
    r"سحب|أسحب|اسحب|ألغي|الغي|(?:أ|ا)?وقف(?:ت|نا)?|تجميد|ألغ|الغ|إلغاء|الغاء)\b(?:\s+\w+){0,4}\s+"
    r"(?:permission|consent|authori[sz]ation|authority|approval|mandate|negotiations?|outreach|contacts?|"
    r"messages?|communication|discussions?|talks|round|requests?|follow[- ]?ups?|reminders?|"
    r"تواصلك|موافقتي|تفويضي|إذني|(?:ال)?(?:إذن|موافقة|تفويض|تواصل|رسائل|اتصال|مراسلات|تفاوض|مفاوضات|طلبات|جولة))\b"
    r"|\b(?:leave (?:them|him|her|(?:supplier |bidder |vendor )?[\w-]+) alone|"
    r"no more from (?:supplier |bidder |vendor )?[\w-]+|"
    r"(?:can['’]?t|cannot|can no longer|won['’]?t) use (?:supplier |vendor |bidder |AE-[a-z0-9-]+|[a-z]\b)|"
    r"(?:hold|stop|freeze|pause|suspend) (?:it|everything|all activity)|(?:أ|ا)?وقف كل شي[ء]?)\b"
    r"|\b(?:no|stop|cease|halt|cancel|pause|suspend|without)\s+(?:(?:any|further|more|outgoing|supplier|new|"
    r"all|additional|other)\s+){0,3}(?:contact|requests?|messages?|communication|outreach|"
    r"follow[- ]?ups?|reminders?|calls?|negotiations?)\b"
    r"|\b(?:permission|consent|authority|authorization|approval|contact|messages|outreach)\s+"
    r"(?:(?:is|are|now|hereby|has been)\s+){0,3}(?:withdrawn|revoked|forbidden|cancelled|prohibited|suspended)\b"
    r"|\b(?:exclude|drop|block|skip|remove|avoid|استبعد|احذف|احظر)\s+(?:the\s+)?"
    r"(?:suppliers?|vendor|bidder|AE-[a-z0-9-]+|[a-z]|(?:ال)?مورد(?:ين)?)\b"
    r"|\b(?:(?:work|negotiate|deal|speak|talk)\s+only\s+with|only\s+(?:contact|work with|message|approach)|"
    r"تعامل فقط مع|تفاوض فقط مع|لا مزيد من (?:التواصل|الرسائل|العروض))\b", re.I)
_HYPOTHETICAL = re.compile(
    r"^(?:what (?:if|happens? if|would happen if)|suppose|assuming|should i|how (?:can|do|would) i|"
    r"can i(?! (?:ask|tell|get) you)|"
    r"ماذا لو|ماذا يحدث [إا]ذا|(?:وش|شو|إيش|ايش) (?:ب?يصير|ب?يحصل) لو|"
    r"كيف (?:[أا]ستطيع|يمكنني|[أا]وقف)|هل يمكنني)\b", re.I)


def _contact_clauses(text):
    normal = re.sub(r"[\u064b-\u065f\u0640]", "", text).casefold().strip(" \n.!؟?")
    return [part for part in re.split(r"[.!?؟\n;؛]+\s*", normal)
            if _RESTRICTION.search(part) or _ONLY_SUFFIX.search(part) or contact_limit(part)]


def contact_guidance(text):
    """Describe a withdrawal without acting on a question about one."""
    clauses = _contact_clauses(text)
    if not clauses or not all(_HYPOTHETICAL.match(part) or advisory(part) for part in clauses):
        return None
    return {
        "en": "No permissions changed. To end this round, send “Revoke mandate” in the exporter chat. "
              "Removing a recipient stops the whole round until you approve a new list. Delivered messages cannot be recalled.",
        "ar": "لم تتغير الصلاحيات. لإنهاء الجولة أرسل «إلغاء التفويض» في محادثة المصدّر. "
              "استبعاد مستلم يوقف الجولة كاملة حتى تعتمد قائمة جديدة. لا يمكن سحب الرسائل التي وصلت.",
        "tool": "mandate_review", "read_only": True,
    }


def contact_restriction(e, status):
    """A direct restrictive message may remove authority, never grant it.

    A new scope cannot be inferred safely from a denial, even if it mentions
    alternatives. A forwarded reply or a file is evidence, not a command.
    """
    if (e.action or e.problem or e.forwarded or not (e.user_command or e.voice)
            or status not in {"draft", "active", "paused", "selected"}):
        return False
    text = re.sub(r"[\u064b-\u065f\u0640]", "", e.body).casefold().strip(" \n.!؟?")
    if _ATTRIBUTION.fullmatch(text) or re.match(r"^(?:quote|offer|supplier reply|عرض|رد المورد)\s*[:\-،]", text):
        return False
    # Explicit amendments are reconciled as a single instruction under
    # revision_turn, including their recipient restrictions. The old round
    # must be retired even if only part of the amendment is understood.
    if e.user_command and not e.file and _AMEND.match(e.body):
        return False
    # Keep dedicated written pause and revoke commands, including withdrawal
    # of an existing selection. A draft has no active contact to pause.
    if e.user_command and (text in _REVOKE or text in _STOP_TERMS and status != "draft"):
        return False
    # A question about the consequences of stopping is read-only. Check
    # each sentence so a second direct instruction still takes effect.
    restriction = any(not (_HYPOTHETICAL.match(part) or advisory(part)) for part in _contact_clauses(text))
    return bool(restriction or text in _STOP_TERMS or text in _REVOKE or
                re.fullmatch(r"(?:please )?(?:stop|pause|hold|توقف|إيقاف)(?: (?:now|please|الآن))?", text)
                and (e.voice or text not in {"stop", "pause", "hold", "توقف", "إيقاف"}))


def restrict(conv):
    spec = _fetch(conv.db, conv.key, conv.owner)["_negotiation"]
    _invoke(conv, "restrict", _scope(spec))
    if conv.ob["paused"]:
        conv.say(**conv.c["negotiation"]["headline"], tool="mandate_restricted")


_SPENDING = (
    r"(?:(?:the|my|our|this|new|revised|allowed|permitted|approved|maximum|additional|extra|"
    r"incremental|sourcing|supplier|procurement|purchase|spend|spending|cost|price|money) ){0,7}"
    r"(?:cap|limit|budget|ceiling|allowance|maximum|premium|extra spend|extra spending|additional cost)"
)
_AR_SPENDING = (
    r"(?:(?:ال)?ميزانية(?: التوريد| المشتريات)?|ميزانيتي|ميزانيتنا|(?:ال)?سقف|(?:ال)?حد(?: الاقصي)?)"
    r"(?: (?:للانفاق|للتوريد|للتكلفة|التكلفة|للزيادة|الزيادة|الانفاق|التوريد|الشراء|المبلغ|المسموح|المسموحة|الاضافي|الاضافية)){0,5}"
)
_CHANGE_LIMIT = re.compile(
    r"^(?:please )?(?:now )?(?:"
    r"(?:no more than|not above|at most)(?=\s+(?:aed|dhs|\d))|"
    r"you (?:may|can) (?:now )?spend(?: up to| at most| only)?|"
    r"(?:we|i) (?:can |may |will )?(?:now )?(?:only |just )?(?:spend|afford|pay another)"
    r"(?: (?:another|up to|an extra|an additional|no more than|at most|only|just))?|"
    r"(?:we|i) (?:now )?(?:only|just) have(?=\s+(?:AED|DHS|درهم|\d[\d,.]*\s*(?:AED|DHS|درهم|extra\b)))|"
    r"(?:the )?(?:maximum|most) (?:i|we) can (?:spend|afford) is|"
    r"(?:don['’]?t|do not|never|cannot|can['’]?t|we can['’]?t|i can['’]t) spend more than|"
    rf"{_SPENDING} (?:(?:is|was|has|now|dropped|fallen|been|reduced|cut|down|lowered|to|at|be|must|capped|only) ?){{1,6}}|"
    rf"(?:lower|reduce|drop|change|set|cut|update|raise|increase|tighten|revise|bring down|trim|decrease) "
    rf"{_SPENDING}(?: (?:down |up )?(?:to|at))?|"
    r"(?:cap|limit) (?:the )?(?:increase|premium|(?:extra|additional) (?:spend|costs?)) (?:at|to)|"
    r"(?:(?:new|extra|additional|sourcing|spending) )+(?:cap|budget|limit|ceiling)|"
    rf"(?:ن?خفض|قلل|حدد|عدل|غير|نزل|ارفع|اجعل|خلي) {_AR_SPENDING}(?: الي| عند| بحد اقصي)?|"
    rf"{_AR_SPENDING} (?:الان|صار|صارت|اصبحت|اصبح|هو|هي|الجديد|الجديدة)(?: عند| فقط| الي)?|"
    r"(?:استطيع|نستطيع|اقدر) (?:انفاق|ادفع)(?: فقط)?|"
    r"(?:ال)?ميزانية اضافية|الحد الاقصي (?:للانفاق|للتكلفة الاضافية))"
    r"(?![a-zء-ي])\s*", re.I)
_CANCEL_LIMIT = re.compile(
    r"^(?:(?:i|we) (?:can no longer|cannot|can['’]?t|won['’]?t) (?:spend|afford|pay)|"
    r"(?:cancel|withdraw|revoke) (?:my |the )?(?:approved )?(?:budget|spending limit)|"
    r"لم (?:اعد|نعد) (?:استطيع|نستطيع) (?:الانفاق|انفاق|دفع))\b", re.I)

# A less specific revision may invalidate a wider mandate, but cannot set
# an amount. In particular, "cut by" is not the same as "cut to".
_UNRESOLVED_COST = re.compile(
    rf"^(?:{_SPENDING}|{_AR_SPENDING})\b.{{0,72}}(?:\d|"
    r"\b(?:new|revised|less|more|lowered|changed|smaller|reduced|tighter|تغير|تغيرت|مخفض|اقل|جديد)\b)|"
    r"^(?:i|we) (?:no longer have|have (?:cut|lost|lowered|reduced|changed)|now have)"
    r".{0,50}\b(?:budget|money|costs?|spend|allowance|cap|limit|extra|aed)\b|"
    r"^(?:cap|limit|restrict|reduce|lower|trim|cut|make|set) (?:this|it|that|(?:the |our |my )?new maximum)"
    r".{0,40}(?:\d|\b(?:less|lower|further)\b)|"
    r"^(?:reduce|lower|drop|cut|tighten|trim|change|revise|decrease|restrict|shrink|"
    r"we (?:have|need) to (?:cut|restrict|reduce)|خفض|قلل|عدل|غير|نزل|قيد)"
    r"(?: [\w'-]+){0,8} (?:budget|cap|allowance|ceiling|spend(?:ing)?|extra|premium|limit|"
    r"(?:ال)?(?:انفاق|ميزانية|حد|سقف|زيادة|تكلفة|مبلغ))\b|"
    r"^(?:(?:we|i) (?:have|can pay|can go|can stretch to) (?:only|just|at most)|"
    r"(?:we|i) (?:need|have) to spend less|(?:no|never) (?:spend|go) (?:over|above)|"
    r"(?:do not|don't|never) (?:go|pay) (?:over|above|more than)|"
    r"(?:do not|don't|never) (?:spend|pay) (?:a |another |one )?(?:dirham|aed|penny|fils)|"
    r"لا (?:تصرف|تنفق|تدفع|تتجاوز|تزد)|ما (?:تدفع|تصرف)|ممنوع (?:تصرف|تدفع|تنفق)|"
    r"ما (?:عندي|عندنا) (?:ال)?ميزانية)\b"
)
_OTHER_BUDGET = re.compile(
    r"\b(?:invest\w*|capital|capex|equipment|factory|facility|machinery|استثمار\w*|المصنع|معدات|راس المال)\b"
)
# Comparison instructions are a separate class from replacement amounts.
# "Below" is strict. Relative reductions, ceilings tied to an unknown total
# and a missing currency cannot safely become an inclusive AED mandate.
_SPEND_TOPIC = (
    r"(?:spend(?:ing)?|costs?|outlay|fees?|charges?|expense[s]?|premiums?|extra|surcharge[s]?|"
    r"budget|allowance|limit|cap|maximum|ceiling|pay(?:ment)?|increase|"
    r"(?:ال)?(?:حد|سقف|تكلفة|تكاليف|ميزانية|انفاق|مصاريف|زيادة|اضافة|مبلغ|مدفوعات|مصروفات))"
)
_COMPARISON = (
    r"(?:under|below|less than|lower than|within|beneath|short of|up to|at most|no higher than|"
    r"no more than|go above|go over|exceed|exceeds|reach|over|above|maximum of|"
    r"اقل من|دون|تحت|ضمن|بحد اقصي|لا [يت](?:زيد|زد|تجاوز|جاوز|تعدي)|يتعدي|تتعدي)"
)
_SPEND_BOUND = re.compile(
    rf"^(?:(?:keep|hold|maintain|bring|stay|remain|ensure|make sure|limit|restrict|"
    rf"احصر|ابق|ابقي|اجعل|خلي|حافظ|التزم)\b.{{0,56}}\b{_SPEND_TOPIC}\b|"
    rf"(?:\w+ ){{0,4}}{_SPEND_TOPIC}\b.{{0,58}}\b{_COMPARISON}\b|"
    rf"(?:keep|hold|stay|remain|limit|restrict|do not|don['’]?t|never|اجعل|خل|خلي|ابق|ابقي)\b"
    rf".{{0,35}}\b{_COMPARISON}\b.{{0,40}}(?:\b(?:{_SPEND_TOPIC}|aed|dirhams?|درهم)\b|\d)|"
    rf"{_COMPARISON}\b.{{0,40}}\b(?:{_SPEND_TOPIC}|aed|dirhams?|درهم)\b|"
    rf"(?:(?:an )?(?:extra|additional) )?(?:(?:aed|dhs) )?(?:\d[\d,.]*\s*k?|الف|الفين)\s*"
    rf"(?:(?:aed|dhs|dirhams?|درهم) )?.{{0,45}}\b(?:cap|limit|max(?:imum)?|ceiling|"
    rf"(?:ال)?(?:حد|سقف)|زيادة فقط)\b)"
)


def cost_revision(e, status):
    """An unambiguous new cap can create a draft. Uncertain limits suspend existing authority."""
    if (status not in {"draft", "active", "paused", "selected"} or e.forwarded or e.problem or e.file
            or e.action or not (e.user_command or e.voice)):
        return False, None
    text = _normalise(e.body).casefold().strip()
    if _AMEND.match(text):
        # Written amendments are reconciled against the whole mandate in
        # propose(). Speech can only withdraw existing permission.
        return (True, None) if e.voice and not text.endswith(("?", "؟")) else (False, None)
    if _ATTRIBUTION.fullmatch(text) or re.match(r"^(?:forwarded|fwd|quote|offer|عرض|رد المورد)\s*[:\-،]", folded(text)):
        return False, None
    # Keep question marks attached to their own clause. A trailing question
    # must never turn a separate restriction into a hypothetical.
    parts = [p.strip(" .!؛;") for p in re.split(r"(?<=[!؟?;؛\n])\s*|(?<=\.)\s+", text) if p.strip()]
    changes = []
    for part in parts:
        if advisory(part):
            continue
        question = part.endswith(("?", "؟"))
        part = instruction_text(part)
        if _OTHER_BUDGET.search(part) and not re.search(
                r"\b(?:mandate|suppliers?|sourcing|procurement|التفويض|الموردين|التوريد|المشتريات)\b", part):
            continue
        if change := _CHANGE_LIMIT.match(part):
            if question:
                return True, None
            changes.append(part[change.end():].strip(" :"))
        elif _CANCEL_LIMIT.match(part) or _UNRESOLVED_COST.match(part) or _SPEND_BOUND.match(part):
            return True, None
    if not changes:
        return False, None
    tail = changes[0]
    if (e.voice or status == "selected" or len(parts) > 1
            or not re.fullmatch(rf"(?:{_DECLARED})(?:\s+(?:extra|more|now|maximum|only|فقط|اضافية|زيادة))?", tail, re.I)):
        return True, None
    try:
        return True, _amount(_MONEY, tail)
    except (ValueError, ArithmeticError):
        return True, None


def revise_cost(conv, cap):
    spec = _fetch(conv.db, conv.key, conv.owner)["_negotiation"]
    if cap is not None:
        if cap == spec["terms"]["max_extra_aed"]:
            conv.say("That is already your additional cost cap. No change.",
                     "هذا هو السقف الحالي للتكلفة الإضافية. لم يتغير.", tool="mandate_review")
            return
        try:
            _invoke(conv, "amend", {**_scope(spec), "terms": {**spec["terms"], "max_extra_aed": cap},
                                    "replace": True})
            return
        except (ValueError, PermissionError):
            pass
    restrict(conv)
    conv.say("I suspended this round because the spending instruction changed. Type “Amend mandate” with "
             "the permitted supplier IDs and one maximum extra amount in AED. Review and approve before contact.",
             "علقت الجولة بعد تغيير تعليمات الإنفاق. اكتب «عدل التفويض» مع معرفات الموردين المسموح بهم "
             "وحد أقصى واحد للتكلفة الإضافية بالدرهم. راجع ووافق قبل التواصل.", tool="mandate_restricted")


_STATUS = {"negotiation status", "review mandate", "show mandate", "show offers", "offers", "best offer",
           "compare offers", "which offer", "which quote", "who is winning", "عروض", "العروض", "أفضل عرض",
           "قارن العروض", "التفويض", "حالة التفاوض", "اعرض التفويض", "اعرض العروض"}
_PROMPT = (
    "How much extra can I spend? For example, “Negotiate with A and B, extra AED 15000, 4 rounds”. I’ll show you the limits before any request.",
    "كم المبلغ الإضافي المسموح؟ مثال «تفاوض مع A وB، ميزانية إضافية 15000 درهم، 4 جولات». سأعرض القيود قبل أي طلب.",
)


def _one(pattern, text):
    hits = set(re.findall(pattern, text, re.I))
    if len(hits) > 1:
        raise ValueError("Conflicting terms need clarification.")
    return next(iter(hits), None)


def _amount(pattern, text):
    match = _one(pattern, text)
    if not match:
        return None
    return float(decimal_value(match[0]) * (1000 if match[1] else 1))


_SMALL = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_TENS = {word: n * 10 for n, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_WORDS = re.compile(r"\b((?:(?:" + "|".join([*_SMALL, *_TENS, "hundred"]) +
                    r")[- ]+(?:and )?){1,5})thousand\b", re.I)


def _thousands(match):
    """Bounded English ASR amounts. Do not guess a missing digit or a trailing fraction."""
    words = match[1].lower().replace("-", " ").replace(" and ", " ").split()
    amount = 0
    if len(words) > 1 and words[1] == "hundred" and 1 <= _SMALL.get(words[0], 0) <= 9:
        amount = 100 * _SMALL[words.pop(0)]
        words.pop(0)
    if words and words[0] in _TENS:
        amount += _TENS[words.pop(0)]
        if words and _SMALL.get(words[0], 100) >= 10:
            return match[0]
    if len(words) == 1 and words[0] in _SMALL:
        amount += _SMALL[words.pop()]
    return f"{amount},000" if amount and not words else match[0]


def _normalise(text):
    """Support common speech-to-text spelling of the currency and large numbers."""
    raw = text.translate(DIGITS)
    raw = re.sub(r"\ba[. ]+e[. ]+d\b\.?|\b(?:UAE dirhams?|dirhams?)\b", "AED", raw, flags=re.I)
    raw = _WORDS.sub(_thousands, raw)
    raw = re.sub(r"\b(\d{1,3})\s+(\d{3})(?=\s*(?:AED|dirhams?|درهم|shipment))", r"\1,\2", raw, flags=re.I)
    raw = re.sub(r"(?<![\d.,])(\d{1,3})\s+(?:thousand|ألف|الف)\b", r"\1,000", raw, flags=re.I)
    return raw


def _allowance(general):
    """Demand a single, explicit incremental AED amount. Never choose a range endpoint."""
    general = re.sub(r"\b\d{4}-\d\d-\d\d\b", " ", general)
    if re.search(r"[$€£₹]|\b(?:USD|EUR|GBP|INR|SAR|dollars?|rupees?|دولار|روبية)\b", general, re.I):
        raise ValueError("Confirm the additional amount in AED.")
    if re.search(rf"(?<![\w.,])(?:{_MONEY})\s*(?:[-–—/]|or|through|to|إلى|أو|او)\s*"
                 rf"(?:(?:AED|DHS|درهم)\s*)?{_NUM}(?!\d|\s*(?:{_DAY}|{_UNITS})\b)", general, re.I):
        raise ValueError("Use one unambiguous expenditure limit.")
    if re.search(rf"\b{_NUM}\s+(?:thousand|hundred|million|مليون|ألف|الف)\b"
                 r"|\b\d{1,3},000\s+(?:and\s+)?(?:" + "|".join([*_SMALL, *_TENS]) + r")\b", general, re.I):
        raise ValueError("Write the full amount in digits.")
    amounts = {_amount(pattern, general) for pattern in (_BUDGET, _SHORT, _EXTRA)}
    amounts.discard(None)
    if re.search(_NONE, general, re.I):
        amounts.add(0)
    if len(amounts) > 1:
        raise ValueError("Check competing spending limits.")
    return next(iter(amounts), None)


def shipment_facts(text, draft):
    """Separate negotiation limits from BOM money before the generic material parser.

    A declared shipment amount is a consistency check. Only an actual FOB
    field can populate the export basis. Retain the original message privately.
    """
    raw = _normalise(text)
    for pattern in _SPECIFIC + [_BUDGET, _EXTRA]:
        raw = re.sub(pattern, " ", raw, flags=re.I)

    def value(match):
        cash = match["before"] or match["after"]
        declared = _amount(_MONEY, cash)
        if draft.get("declared_value") not in (None, declared):
            draft["conflict"] = "declared_value"
        draft["declared_value"] = declared
        return match[0].replace(cash, "")

    return _VALUE.sub(value, raw)


def _participants(fragment, sellers, *, sample_alias=True):
    # The isolated exercise labels A, B and C also appear as المورد أ, ب
    # and ج. Expand only an explicit sample label on this actual shortlist.
    # No Arabic initial is an alias for a real supplier or an approval.
    def sample(match):
        identity = "AE-SAMPLE-" + dict(zip("أابجد", "AABCD"))[match[1]]
        return identity if identity in sellers and is_sample(identity) else match[0]

    if sample_alias:
        fragment = re.sub(r"(?<!\w)(?:ال)?مورد\s+([أابجد])\b", sample, fragment)
    compact = re.sub(r"\b(?:suppliers?|only|الموردين|المورد|فقط)\b", "", fragment, flags=re.I)
    aliases = {}
    for sid in sellers:
        aliases[sid.casefold()] = sid
        aliases[short_id(sid).casefold()] = sid
        aliases[sellers[sid]["name"].casefold()] = sid
    parts = re.split(r"\s*(?:\band\b|\+|&|،|,|\sو\s*)\s*", compact)
    result = []
    for part in parts:
        if not part.strip():
            continue
        sid = aliases.get(part.strip().casefold())
        if not sid:
            raise ValueError("Use the listed supplier IDs.")
        if sid not in result:
            result.append(sid)
    return result


def _recipients(raw, sellers, m):
    """Resolve every named exclusion before deciding which suppliers may be approached."""
    stop = (r"(?=[;.\n،,]?\s*(?:and\s+)?(?:extra|spend|budget|limit|cap|up to|at most|exclude|skip|except|"
            r"no|never|do not|don['’]?t|allow|for|with|minimum|delivery|negotiate|I can|we can|I will|"
            r"from now on|immediately|ميزانية|سقف|استبعد|حد|تفاوض)\b|[;.\n،,]\s*\d|[;.\n]|$)")
    excludes = (rf"\b(?:exclude|skip|except|drop|avoid|block|استبعد|باستثناء|احذف|احظر|{_DENY}\s+"
                r"(?:ask|approach|contact|message|call|calls? to|negotiate with|reach out to|"
                r"send (?:messages?|enquiries|inquiries|requests?) to|تراسل|تتواصل مع|تواصل مع|تفاوض مع))\s+")
    named = r"(?=(?:suppliers?|vendors?|AE-[\w-]+|[a-z]|(?:ال)?مورد(?:ين)?)\b)"
    includes = (rf"\b(?:{_EXCLUSIVE}|negotiate with|ask suppliers?|approved suppliers?|تفاوض مع|الموردون|"
                rf"(?:contact|message|approach|call|talk to|تواصل مع|راسل)(?=\s+{named}))\s+")
    groups = []
    blocked = list(m["excluded"])
    for match in re.finditer(excludes + r"(.{1,140}?)" + stop, raw, re.I):
        part = match[1].strip()
        if re.fullmatch(r"(?:any(?:one| suppliers?)?|suppliers?|them|أحدا|أي مورد)", part, re.I):
            m["channel"] = "draft"
        elif not re.match(r"(?:for|about|عن)\b", part, re.I):
            # Only a listed ID or name may identify an exclusion. A sample
            # nickname cannot imply permission to approach everyone else.
            blocked.extend(_participants(part, sellers, sample_alias=False))
    clean = re.sub(excludes + r"(.{1,140}?)" + stop, " ", raw, flags=re.I)
    clean = _ONLY_SUFFIX.sub(lambda match: "only contact " + match["names"], clean)
    for match in re.finditer(includes + r"(.{1,140}?)" + stop, clean, re.I):
        group = _participants(match[1], sellers)
        if not group:
            raise ValueError("Confirm the supplier IDs.")
        groups.append(group)
    remainder = re.sub(includes + r"(.{1,140}?)" + stop, " ", clean, flags=re.I)
    if re.search(includes, remainder, re.I):
        raise ValueError("Confirm the supplier IDs.")
    if re.search(r"\b(?:suppliers?|vendors?|(?:ال)?مورد(?:ين)?)\s+[\w-]+\s+(?:only|alone|فقط|حصرا)\b",
                 remainder, re.I):
        raise ValueError("Name the permitted supplier IDs explicitly.")
    # Unknown recipients or contact restrictions cannot silently leave a
    # live outreach draft addressed to the full directory. A prohibition on
    # follow-ups is separate and still allows an explicitly approved enquiry.
    remainder = re.sub(r"\b(?:no (?:follow[- ]?ups?|reminders?)|بدون متابعة|دون تذكير)\b", "", remainder, flags=re.I)
    # Asking the exporter before a purchase is always required. This does
    # not turn an enquiry-only mandate into a ban on asking a supplier.
    remainder = re.sub(
        r"\b(?:without asking (?:me|us)(?: first)?|لا تطلب شي(?:ء|ئا|ئاً)? قبل (?:ما )?[أا]وافق)"
        r"(?=\s*(?:$|[.!،,;؛\n]))", "", remainder, flags=re.I)
    if any(contact_limit(part) or _RESTRICTION.search(part)
           for part in re.split(r"[.!?؟\n;؛]+", remainder)):
        m["channel"] = "draft"
    # Multiple instructions narrow the recipient set. Never infer a union of
    # an earlier broad list and a later "only" clause.
    names = ([sid for sid in groups[0] if all(sid in group for group in groups[1:])]
             if groups else m["approved"])
    m["excluded"] = list(dict.fromkeys(blocked))
    m["approved"] = [sid for sid in dict.fromkeys(names) if sid not in m["excluded"]]
    if not m["approved"]:
        raise ValueError("No eligible recipients after exclusions.")
    return remainder


def _permission(raw, pattern):
    """A negative list governs all its items until a new instruction starts."""
    found = False
    for match in re.finditer(rf"\b(?:{pattern})\b", raw, re.I):
        found = True
        clause = re.split(r"[.;\n]|\b(?:but|however|instead|لكن|بل)\b", raw[:match.start()], flags=re.I)[-1]
        denies = list(re.finditer(rf"\b{_DENY}\b(?!\s+more\s+than)", clause, re.I))
        if denies:
            tail = clause[denies[-1].end():]
            if not re.search(r"(?:[,،]|\b(?:and|then)\b)\s*(?:allow|ask for|consider|enable|check|اسمح|يمكن)\b", tail, re.I):
                return False
    return True if found else None


def note(text, c, defaults, *, amendment=False):
    """Recover supported facts without treating the shipment value as an allowance."""
    from cepa.negotiation_policy import candidates
    raw = _normalise(text)
    m = dict(defaults)
    if not m:
        raise ValueError("No eligible component.")
    general = raw
    for pattern in _SPECIFIC:
        general = re.sub(pattern, " ", general, flags=re.I)
    extra = _allowance(general)
    if extra is not None:
        m["max_extra_aed"] = extra
    for name, rx in _LIMITS.items():
        value = _amount(rf"\b{rx}\s*[:=]?\s*{_MONEY}", raw)
        if value is not None:
            m[name] = value
    if m["max_expedite_aed"]:
        m["allow_expedite"] = True
    numeric = {
        "max_rounds": r"\b(\d{1,3})\s*(?:rounds?|messages?|جولات|جولة|رسائل)\b",
        "max_followups": r"\b(\d{1,2})\s*(?:follow[- ]?ups?|reminders?|متابعة|متابعات|تذكيرات)\b",
        "followup_hours": r"\b(?:after|every|in|بعد|كل)\s*(\d{1,3})\s*(?:hours?|hrs?|h|ساعات|ساعة)\b",
        "minimum_slack_days": rf"(?:reserve|buffer|contingency|احتياطي)\s*(\d{{1,3}})\s*{_DAY}\b",
        "max_moq": rf"\b(?:moq|maximum moq|حد الطلب)\s*(?:up to|<=|≤|:|=)?\s*({_COUNT})\b",
    }
    for name, pattern in numeric.items():
        hit = _one(pattern, raw)
        if hit is not None:
            m[name] = int(decimal_value(hit))
    quantity = _one(rf"(?<![\d.,])({_COUNT})\s*({_UNITS})\b", re.sub(numeric["max_moq"], "", raw, flags=re.I))
    if quantity:
        m["quantity"], m["unit"] = int(decimal_value(quantity[0])), units_for(quantity[1])
        if not re.search(numeric["max_moq"], raw, re.I):
            m["max_moq"] = m["quantity"]
    if re.search(r"\b(?:no follow[- ]?ups?|no reminders?|بدون متابعة|دون تذكير)\b", raw, re.I) or m["max_rounds"] == 1:
        m["max_followups"] = 0
    permissions = {
            "allow_partial": r"partial(?:s| (?:lots?|supply|deliver(?:y|ies)|orders?|fulfilment))?|جزئي|جزئية",
            "allow_split": r"split (?:sourcing|delivery|orders?)|splits?|تقسيم|تجزئة",
            "allow_consolidation": r"future (?:volumes?|orders?)|consolidation|تجميع الطلبات",
            "allow_alternatives": r"alternatives?|equivalents?|بدائل",
            "allow_expedite": r"expedite[d]? (?:delivery|shipping)|express shipping|rush(?: fees?)?|شحن سريع",
            "allow_price": r"price (?:negotiation|cuts?|changes?)|negotiate (?:on )?price|discounts?|تفاوض السعر",
    }
    for field, pattern in permissions.items():
        allowed = _permission(raw, pattern)
        if allowed is not None:
            m[field] = allowed
            if not allowed and field == "allow_expedite":
                m["max_expedite_aed"] = 0
    if _permission(raw, r"tooling|setup fees?|القوالب") is False:
        m["max_tooling_aed"] = 0
    if m["allow_split"]:
        if _permission(raw, r"partial(?:s| (?:lots?|supply|deliver(?:y|ies)|orders?))?|جزئي|جزئية") is False:
            raise ValueError("Check split permissions.")
        m["allow_partial"] = True
    if re.search(r"\b(?:pdf required|require (?:a )?pdf|actual document|المستند الأصلي)\b", raw, re.I):
        m["evidence"] = "document_required"
    if re.search(rf"\b(?:drafts? only|no contact|no messages|مسودات فقط|{_DENY} (?:contact|send|message|تراسل))\b"
                 r"(?=\s*(?:[.;،,]|$|any\b|anyone\b|messages?\b|requests?\b|suppliers?\b))", raw, re.I):
        m["channel"] = "draft"
    if re.search(r"\b(?:research only|investigate only|بحث فقط)\b", raw, re.I):
        m["objective"] = "investigation"
    if re.search(r"\b(?:fastest|quickest|speed first|الأسرع)\b", raw, re.I):
        m["strategy"] = "fastest"
    elif re.search(r"\b(?:lowest cost|cheapest|الأرخص)\b", raw, re.I):
        m["strategy"] = "lowest_cost"
    expiry = _one(r"(?:expires?|until|ينتهي|ينتهى)\s*(?:on )?(\d{4}-\d\d-\d\d)", raw)
    if expiry:
        m["expires_on"] = calendar_day(expiry).isoformat()
    delivery = _one(r"(?:delivery|deliver|التسليم)\s*(?:by |on |في |بحلول )?(\d{4}-\d\d-\d\d)", raw)
    if delivery:
        m["deliver_by"] = calendar_day(delivery).isoformat()
        m["expires_on"] = min(m["deliver_by"], m["expires_on"])
    days = _one(rf"(?:deliver(?:y)?|التسليم)\s*(?:within |in |خلال )?(\d{{1,3}})\s*{_DAY}\b", raw)
    if days:
        m["deliver_by"] = (as_of_today() + timedelta(days=int(days))).isoformat()
        m["expires_on"] = min(m["deliver_by"], m["expires_on"])
    remainder = _recipients(raw, candidates(c), m)
    if amendment:
        _validate_amendment(remainder, numeric, permissions)
    return m


def _validate_amendment(remainder, numeric, permissions):
    """An amendment must account for the entire proposed change.

    Named supplier lists have already been checked by _recipients. Reuse
    the mandate vocabulary for every other term. Unparsed qualifications
    invalidate the old grant and cannot become a partially understood draft.
    """
    remaining = _AMEND.sub("", remainder)
    terms = [
        *_SPECIFIC, _BUDGET, _SHORT, _EXTRA, _NONE, *numeric.values(),
        rf"(?<![\d.,]){_COUNT}\s*{_UNITS}\b",
        r"(?:expires?|until|ينتهي|ينتهى)\s*(?:on )?\d{4}-\d\d-\d\d",
        r"(?:delivery|deliver|التسليم)\s*(?:by |on |في |بحلول )?\d{4}-\d\d-\d\d",
        rf"(?:deliver(?:y)?|التسليم)\s*(?:within |in |خلال )?\d{{1,3}}\s*{_DAY}\b",
        r"(?:require (?:a )?pdf|pdf required|actual document|المستند الأصلي)",
        r"(?:drafts? only|no contact|no messages|مسودات فقط|research only|investigate only|بحث فقط)",
        r"(?:fastest|quickest|speed first|الأسرع|lowest cost|cheapest|الأرخص)",
        *(rf"(?:(?:{_DENY}|allow|permit|اسمح)\s+)?(?:{rule})\b" for rule in permissions.values()),
        rf"{_DENY}\s+(?:tooling|setup fees?|القوالب)",
    ]
    for pattern in terms:
        remaining = re.sub(pattern, " ", remaining, flags=re.I)
    if re.sub(r"\b(?:and|then|و|ثم)\b|[\s.:=,!;،؛]", "", remaining, flags=re.I):
        raise ValueError("Restate the limits. An amendment cannot omit unrecognised terms.")


def requested(text):
    text = _normalise(text)
    return bool(_INTENT.search(text) or _START.search(text) or re.search(_BUDGET, text, re.I)
                or re.search(_EXTRA, text, re.I)
                or _contact_clauses(text) and not contact_guidance(text))


def _invoke(conv, action, payload):
    from cepa.negotiation import command
    command("negotiate", action, payload, owner=conv.owner, case=conv.c, passports=(), day=as_of_today())
    conv.c = get_case(conv.key, owner=conv.owner)
    conv.ob = store.run(conv.db, conv.owner, conv.key)


def _scope(spec):
    return {"mandate_id": spec["id"], "terms_hash": spec["terms_hash"]}


def propose(conv, text, *, amend=False):
    from cepa.negotiation import _inputs, policy
    c = conv.c
    existing = _fetch(conv.db, conv.key, conv.owner).get("_negotiation")
    live = existing and existing["status"] in {"paused", "active", "selected", "draft", "stale"}
    replacement = bool(live and amend and existing["status"] != "stale"
                       and _AMEND.sub("", text).strip(" .!،,:\n"))
    if replacement and existing["status"] == "selected":
        restrict(conv)
        return
    if live and (not amend and existing["status"] != "draft" or existing["status"] == "selected"):
        conv.say("Review the current mandate first. To replace it, type “Amend mandate” and the new limits.",
                 "راجع التفويض الحالي أولا. لاستبداله اكتب «عدل التفويض» والحدود الجديدة.", tool="mandate_review")
        return
    try:
        closed = bool(existing and existing["status"] in {"expired", "revoked"})
        defaults = existing["terms"] if live or closed and amend else policy.defaults(c, **_inputs(conv.db, conv.owner, c))
        if closed or live and existing["status"] == "stale":
            # Expired or withdrawn permissions do not supply a fresh
            # shortlist. A past expiry can never become a reusable default.
            end = min(calendar_day(defaults["deliver_by"]), as_of_today() + timedelta(days=2))
            defaults = {**defaults, "approved": [], "max_extra_aed": None, "expires_on": end.isoformat()}
        parsed = note(text, c, defaults, amendment=amend)
        if parsed["max_extra_aed"] is None:
            conv.say(*_PROMPT, tool="mandate_intake")
            return
        if live and parsed == defaults:
            if replacement:
                # A stated amendment whose content was not understood must
                # not leave an older, possibly wider approval available.
                restrict(conv)
                return
            conv.drive(repeat=True)
            return
        if live:
            _invoke(conv, "amend", {**_scope(existing), "terms": parsed, "replace": True})
        else:
            _invoke(conv, "propose", {"terms": parsed})
    except (PermissionError, ValueError, KeyError):
        if replacement:
            restrict(conv)
            conv.say("I couldn’t reconcile the new limits. Supplier contact is on hold. "
                     "Restate the permitted supplier IDs and one amount in AED in a new mandate.",
                     "تعذر التوفيق بين القيود الجديدة. أوقفت التواصل مع الموردين. "
                     "أعد تحديد معرفات الموردين المسموح بهم ومبلغ واحد بالدرهم في تفويض جديد.",
                     tool="mandate_restricted")
            return
        conv.say("I couldn’t reconcile those limits. No permission changed. Type “Amend mandate. Only contact "
                 "[supplier ID]. Extra AED [amount].” Check the remaining delivery time and quantity first.",
                 "تعذر التوفيق بين القيود. لم يتغير الإذن. اكتب «عدل التفويض. تفاوض فقط مع "
                 "[معرّف المورد]. ميزانية إضافية [المبلغ] درهم». تحقق أولاً من المهلة المتبقية والكمية.",
                 tool="mandate_intake")


def authorise(conv, gate):
    spec = _fetch(conv.db, conv.key, conv.owner)["_negotiation"]
    payload = {**_scope(spec), "confirmed": True}
    if gate["type"] == "mandate":
        _invoke(conv, "activate" if spec["status"] == "draft" else "resume", payload)
    else:
        if not spec.get("choice_token") or spec["choice_token"] != gate.get("choice_token"):
            raise PermissionGateError("Review the latest offer.")
        _invoke(conv, "choose", {**payload, "choice_token": gate["choice_token"], "option_id": gate.get("option_id")})


def drive(conv, c, *, repeat=False):
    """Expose one current action, never a quote acceptance or purchase."""
    from cepa.negotiation import START, assessment, policy
    from cepa.negotiation_continuity import closed, single_status
    status = (c.get("negotiation") or {}).get("status")
    if status in {"expired", "revoked"} and c["state"] in START and not c.get("recheck_rules"):
        if single_status(c):
            return False
        changed = conv.ob["observed"] != c["revision"]
        if not changed:
            old = json.loads(conv.ob["gate"])
            if old.get("type") in {"request", "pivot"} and valid_gate(c, conv.ob["exercise"], old):
                return False  # owner explicitly opened a separate single request
            if not repeat:
                return True
        else:
            conv._timers([])
        case = _fetch(conv.db, conv.key, conv.owner)
        en, ar = closed(conv, case, case["_negotiation"])
        conv._record_plan(Plan("negotiation", en, ar, {}))
        return True
    if (c.get("negotiation") or {}).get("selection_held"):
        if repeat or conv.ob["observed"] != c["revision"]:
            msg = c["negotiation"]["headline"]
            conv._record_plan(Plan("negotiation", msg["en"], msg["ar"], {}))
        return True
    if (c.get("negotiation") or {}).get("status") not in {"draft", "active", "paused", "stale"}:
        return False
    changed = conv.ob["observed"] != c["revision"]
    if not changed and not repeat:
        return True
    case = _fetch(conv.db, conv.key, conv.owner)
    spec = case["_negotiation"]
    if changed:
        conv._timers([])
    msg = c["negotiation"].get("headline") or spec["headline"]
    gate = {}
    if not policy.elapsed(c, spec["terms"], as_of_today()):
        if spec["status"] in {"draft", "paused"}:
            gate = permission(c, conv.ob["exercise"], "mandate")
            if spec["status"] == "paused":
                from cepa.negotiation_words import summary
                terms = summary(spec)
                msg = {k: msg[k] + "\n" + terms[k] for k in ("en", "ar")}
        elif spec["status"] == "active" and spec["options"]:
            current = assessment(conv.owner, case, spec)
            if current["recheck"]:
                msg = {
                    "en": current["headline"]["en"] + "\nFacts changed. Send “Reassess offers” before choosing.",
                    "ar": current["headline"]["ar"] + "\nتغيرت المعطيات. أرسل «أعد تقييم العروض» قبل الاختيار.",
                }
            else:
                if current.get("pending_suppliers"):
                    msg = {k: current["headline"][k] + "\n" + current["summary"][k] for k in ("en", "ar")}
                if current["preferred"]:
                    gate = permission(c, conv.ob["exercise"], "choice")
                    gate["option_id"] = current["preferred"]
                    gate["choice_token"] = current["choice_token"]
    if gate:
        old = json.loads(conv.ob["gate"])
        if (old and not changed and valid_gate(c, conv.ob["exercise"], old) and old["type"] == gate["type"]
                and old.get("option_id") == gate.get("option_id") and old.get("choice_token") == gate.get("choice_token")):
            gate = old
    if spec["status"] == "active" and spec["terms"]["channel"] == "local" and not c["negotiation"]["responses"]:
        msg = {"en": msg["en"] + "\nOpen Supplier talks for the independent supplier phones.",
               "ar": msg["ar"] + "\nافتح مفاوضات الموردين لهواتف الموردين المستقلة."}
    if gate.get("type") == "choice":
        msg = {"en": msg["en"] + "\nSelect this option for evidence review only?",
               "ar": msg["ar"] + "\nهل تختار هذا العرض لمراجعة الإثبات فقط؟"}
    conv._record_plan(Plan("negotiation", msg["en"], msg["ar"], gate))
    return True


def _comparison(conv, spec, requested=None):
    """Present the actual offers and allow a separate decision for any eligible option."""
    from cepa.negotiation import assessment, policy
    from cepa.negotiation_words import LABELS
    from cepa.channel_policy import number

    if spec["status"] not in {"active", "selected"} or not spec["options"]:
        conv.drive(repeat=True)
        return
    case = _fetch(conv.db, conv.key, conv.owner)
    day = as_of_today()
    current = assessment(conv.owner, case, spec)
    rows = current["options"]
    clauses = []
    for row in rows:
        keys = " + ".join(short_id(line["supplier_id"]) for line in row["lines"])
        if requested and {line["supplier_id"] for line in row["lines"]} != set(requested):
            continue
        amount = ("AED " + number(row["total_aed"])) if row["total_aed"] is not None else "—"
        days = row["lead_time_days"] or "—"
        if row["eligible"]:
            proof = LABELS["claim_only"] if "claim_only" in row["risks"] else ("PDF available.", "يتوفر ملف PDF.")
            spare = row["slack_days"]
            en = f"{days_en(spare)} spare."
            ar = f"الوقت الاحتياطي {days_ar(spare)}."
            issue = (f"{en} {proof[0]}", f"{ar} {proof[1]}")
        else:
            issue = LABELS[row["blocks"][0]]
        lead = days_en(days)
        lead_ar = days_ar(days)
        segment = (f"{keys} · {amount} · {lead}. {issue[0]}",
                   f"{keys} · {amount} · {lead_ar}. {issue[1]}")
        if requested and row["eligible"] and spec["status"] == "active":
            if current["recheck"] or policy.elapsed(case, spec["terms"], day):
                conv.say("Facts changed. Send “Reassess offers” before choosing.",
                         "تغيرت المعطيات. أرسل «أعد تقييم العروض» قبل الاختيار.", tool="mandate_review")
                return
            gate = permission(conv.c, conv.ob["exercise"], "choice")
            gate.update(option_id=row["option_id"], choice_token=spec["choice_token"])
            net = number((row["margin"] or {}).get("combined_delta_aed", row["deal"]["combined_net_aed"]))
            qualification, qualification_ar = basis_text((row.get("origin") or {}).get("comparison_basis"))
            delta = number(row["extra_aed"])
            conv._record_plan(Plan("negotiation",
                f"{segment[0]} Cost change AED {delta}. Conditional combined benefit AED {net}. {qualification}. "
                "Select this option for evidence review only? No order.",
                f"{segment[1]} تغير التكلفة {delta} درهم. المنفعة المشتركة المشروطة {net} درهم. {qualification_ar}. "
                "هل تعتمده لمراجعة الإثبات فقط؟ لا شراء.", gate))
            return
        clauses.append(segment)
    if not clauses:
        conv.say("No matching offer. Send “Compare offers” to see the current options.",
                 "لا يوجد عرض مطابق. أرسل «قارن العروض» للاطلاع على الخيارات.", tool="mandate_review")
        return
    if len(clauses) > 6:
        clauses = clauses[:6] + [("More options in Supplier talks.", "بقية الخيارات في مفاوضات الموردين.")]
    if not requested and spec["status"] == "active":
        clauses.append(("Send “Review offer” and the supplier ID or IDs to inspect one option.",
                        "أرسل «راجع عرض» ومعرف المورد أو الموردين لفحص أحد العروض."))
    conv.say(*("\n".join(x[i] for x in clauses) for i in (0,1)), tool="mandate_review", read_only=True)



def _pending_text(conv):
    """Bind an exporter attribution only to the immediately preceding unassigned offer.

    No new copy or bearer link is stored. A new case revision, intervening
    answer, five minutes of real time or a switch to another shipment closes it.
    """
    history = store.history(conv.db, conv.owner, conv.key)
    if len(history) < 3:
        return None
    source, prompt, command = history[-3:]
    focus = conv.db.execute("SELECT draft_at FROM ob_dialog WHERE owner=?", (conv.owner,)).fetchone()
    if (source["role"] != "exporter" or command["role"] != "exporter" or prompt["role"] != "agent"
            or not prompt.get("awaiting_attribution") or prompt.get("revision") != conv.c["revision"]
            or not focus or int(focus["draft_at"] * 1000) > source["at"]
            or source.get("file") or source.get("voice") or time.time() * 1000 - source["at"] > 300_000):
        return None
    return source["en"]


def turn(conv, e):
    """Called after voice, button, pause, opt-out and language controls."""
    from cepa.negotiation import active, receive_offer
    c, raw = conv.c, e.body
    if not c or e.action or e.problem:
        return False
    text = raw.casefold().rstrip(".!؟?")
    live = active(c)
    spec = _fetch(conv.db, conv.key, conv.owner).get("_negotiation") if c.get("negotiation") else None
    if live and (e.user_command or e.voice) and not (e.file or e.forwarded) and (answer := contact_guidance(raw)):
        conv.say(**answer)
        return True
    if live and e.user_command and text in _STOP_TERMS | _REVOKE:
        if text in _STOP_TERMS and spec["status"] == "selected":
            conv.say("Supplier requests are already on hold. Send “Withdraw selection” to reopen comparison.",
                     "طلبات الموردين معلقة بالفعل. أرسل «اسحب الاختيار» لإعادة المقارنة.", tool="mandate_review")
            return True
        if text in _STOP_TERMS and spec["status"] in {"paused", "draft"}:
            conv.say("No active supplier requests.", "لا توجد طلبات موردين نشطة.", tool="mandate_review")
            return True
        _invoke(conv, "revoke" if text in _REVOKE else "pause", _scope(spec))
        if text in _REVOKE:
            conv.say("Mandate revoked. Earlier approvals and links have been retired.",
                     "ألغي التفويض والموافقات والروابط السابقة.", tool="mandate_revoked")
        return True
    if live and (text in _STATUS or text in {"resume mandate", "resume negotiation", "استئناف التفاوض",
                                              "status of negotiations", "how are negotiations going"}):
        if text in {"show offers", "offers", "compare offers", "قارن العروض", "اعرض العروض", "العروض", "عروض"}:
            from cepa.negotiation_answers import guarded
            conv.say(**guarded(conv.owner, c, raw, comparison=True))
        elif text in {"review mandate", "show mandate", "اعرض التفويض", "التفويض"} and spec["status"] != "draft":
            from cepa.negotiation_words import summary
            msg = summary(spec)
            conv.say(**msg, tool="mandate_review", read_only=True)
        elif spec["status"] == "selected":
            conv.say(**spec["headline"], tool="mandate_review", read_only=True)
            conv.drive(repeat=True)
        else:
            conv.drive(repeat=True)
        return True
    if ((e.user_command or e.voice) and not (e.file or e.forwarded)
            and not (_START.match(raw) or _AMEND.match(raw) or _ATTRIBUTION.fullmatch(raw))):
        from cepa.negotiation_answers import guarded, mixed_authority, refresh_requested
        if live and refresh_requested(raw) and (activity := guarded(conv.owner, c, raw)):
            conv.say(**activity)
            return True
        if boundary := mixed_authority(raw):
            conv.say(**boundary)
            return True
    if live and e.user_command and (review := re.fullmatch(r"(?:review (?:offer|quote)|راجع عرض)\s+(.{1,140})", text, re.I)):
        from cepa.negotiation_policy import candidates
        _comparison(conv, spec, _participants(review[1], candidates(c)))
        return True
    if live and e.user_command and text in {"reassess offers", "withdraw selection", "أعد تقييم العروض", "اسحب الاختيار"}:
        withdraw = text in {"withdraw selection", "اسحب الاختيار"}
        if spec["status"] == "selected" and not withdraw:
            conv.say("Send “Withdraw selection” to cancel the current inspection and reopen comparison.",
                     "أرسل «اسحب الاختيار» لإلغاء الفحص الحالي وإعادة المقارنة.", tool="mandate_review")
            return True
        _invoke(conv, "reassess", {**_scope(spec), "confirmed": withdraw})
        return True
    if live and spec["status"] in {"active", "selected"} and not e.voice:
        from cepa.channel_input import PHOTOS, possible_quote
        forward = None if e.forwarded else _ATTRIBUTION.fullmatch(raw)
        if forward:
            sid = next((k for k in spec["peers"] if forward[1].upper() in {k, short_id(k)}), None)
            if not sid or spec["terms"]["channel"] != "draft":
                conv.say("Only an approved draft recipient can be attributed here. A linked supplier must reply directly.",
                         "يمكن هنا إسناد الرد لمستلم مسودة معتمد فقط. على المورد المرتبط الرد مباشرة.", tool="check_sender")
                return True
            if not forward[2] and not e.file:
                pending = _pending_text(conv)
                if not pending:
                    conv.say("No recent unassigned quote. Send “Quote from” with the approved supplier ID and the full reply.",
                             "لا يوجد عرض حديث دون مستلم. أرسل «عرض من» ثم معرف المورد المعتمد والرد كاملا.",
                             tool="check_sender")
                    return True
                attributed = replace(e, text=pending, forwarded=True).validate()
            else:
                attributed = replace(e, text=forward[2]).validate()
            from cepa.channel_input import opted_out
            conv.c = receive_offer(owner=conv.owner, case_id=conv.key, supplier_id=sid, mandate_id=spec["id"],
                                   channel="draft", event=attributed, stop=bool(opted_out(attributed.body)))
            return True
        if ((e.file and e.suffix in PHOTOS | {".pdf", ".txt", ".text"})
                or e.forwarded or (possible_quote(raw) and not _START.match(raw))):
            if spec["terms"]["channel"] == "draft":
                if e.file:
                    conv.say("Resend the original offer with “Quote from” and the approved supplier ID as your caption.",
                             "أعد إرسال العرض الأصلي مع تعليق «عرض من» ثم معرف المورد المعتمد.", tool="check_sender")
                else:
                    conv.say("Who supplied this quote? Reply now with “Quote from” and the approved supplier ID. "
                             "I’ll use just the preceding text. This expires in five minutes.",
                             "من أرسل العرض؟ اكتب الآن «عرض من» ثم معرف المورد المعتمد. "
                             "سأستخدم الرسالة السابقة وحدها. تنتهي المهلة بعد خمس دقائق.",
                             tool="check_sender", awaiting_attribution=True)
            else:
                conv.say("A linked supplier must reply from their own phone. I haven’t assigned this message to any supplier.",
                         "يجب أن يرد المورد المرتبط من هاتفه. لم أنسب هذه الرسالة لأي مورد.", tool="check_sender")
            return True
    if live and spec["status"] != "stale" and e.user_command and text in {"drafts", "supplier drafts", "show requests", "مسودات الموردين"}:
        for sid, peer in spec["peers"].items():
            message = peer["rounds"][-1] if peer["rounds"] else spec["opening"]
            conv.say(f"{sid}\n{message['en']}", f"{sid}\n{message['ar']}", tool="mandate_request", read_only=True)
        return True
    question = (live and not e.file and not e.forwarded and not _START.match(raw)
                and not re.match(r"^(?:amend|update|عدل|تعديل)\b", raw, re.I))
    if question:
        # Let the owner-scoped commercial calculator keep the original
        # question, including named offers and constraints. No suggested
        # action is executed by this read-only route.
        from cepa.commerce import pricing_question
        if pricing_question(raw):
            return False
    if question and not re.search(r"\b(?:what if|suppose|instead|ماذا لو|إذا|اذا)\b", raw, re.I):
        from cepa.negotiation_answers import guarded
        result = guarded(conv.owner, c, raw)
        if result:
            conv.say(**result)
            return True
    if not e.user_command or "?" in raw or "؟" in raw:
        return False
    amend = _AMEND.match(raw)
    if (amend or _START.match(raw)
            or re.search(r"\b(?:I can spend|I can afford|allow another|أستطيع إنفاق|ميزانية إضافية)\b", raw, re.I)):
        propose(conv, raw, amend=bool(amend))
        return True
    return False
