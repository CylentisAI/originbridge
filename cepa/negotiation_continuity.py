"""Expiry, reissue and reviews of private sourcing authority.

These are owner-only actions. Renewal creates a new draft, never reactivates
old requests, restores a handset or carries a choice across mandates.
"""
from __future__ import annotations

from datetime import timedelta
import re

from cepa import channel_store, negotiation_policy as policy, negotiation_store as ledger
from cepa import negotiation_words as words
from cepa.case_store import _fetch
from cepa.commerce_questions import folded
from cepa.schedules import as_of_today, calendar_day

_CLOSED = {"expired", "revoked"}
_SINGLE = {"review single request", "review a single request", "راجع طلبا منفردا", "راجع طلب مورد واحد"}
_RENEW = re.compile(
    r"(?:(?:please )?renew (?:the |my |our |this )?(?:current |expired )?mandate"
    r"(?: for (?:another |the next )?(?P<en>one|two|three|\d{1,2}) (?:more )?days?)?"
    r"(?:,? (?:keep(?:ing)?|with|on|under) the same (?:terms|limits|suppliers?)(?: and (?:supplier|limit)s?)?)?|"
    r"(?:من فضلك )?(?:جدد|تجديد) (?:هذا )?التفويض"
    r"(?: (?:لمدة )?(?:ليومين|يومين|ليوم واحد|يوم واحد|ل?(?P<ar>\d{1,2}) (?:ايام|يوما?))"
    r"(?: اضافيين| اضافية| اضافي)?)?"
    r"(?:،? (?:بنفس|وفق نفس) (?:الشروط|الحدود)(?: والمورد(?:ين)?)?)?)"
)
_AUTHORITY = re.compile(
    r"\b(?:mandate|authority|authori[sz]ation|permissions?|(?:budget |spending |spend |approved |new )?limits?|"
    r"التفويض|تفويضي|الصلاحيات|الحدود|السقف)\b|"
    r"^(?:who(?:m)? (?:may|can|are|did) you|(?:من|ومن) (?:يحق|يسمح))\b.*"
    r"(?:contact|speak|message|talk|reach|approach|تواصل|مراسلة)"
)
_READ = re.compile(
    r"^(?:please )?(?:review|show|check|which|what|when|who|whom|is|are|has|have|did|can we|do you|"
    r"negotiation status|mandate status|اعرض|راجع|تحقق|من|ما|متي|هل|كم|حالة التفويض|حالة التفاوض|التفويض)\b"
)
_OUTSIDE = re.compile(
    r"\b(?:if|suppose|change|amend|alter|extend|stop|end|withdraw|revoke|cancel|pause|set|approve|reduc\w*|"
    r"compare|quotes?|prices?|profits?|investment|buyer|margin|dut(?:y|ies)|"
    r"لو|اذا|عدل|غير|مدد|اوقف|الغ|وافق|عروض|عرض|السعر|الربح|الرسوم|المشتري)\b"
)
_RESTATE = (
    "To propose new terms, type “Amend mandate. Only contact [supplier ID]. Extra AED [amount].” "
    "Review and approve before any contact.",
    "لاقتراح شروط جديدة اكتب «عدل التفويض. تفاوض فقط مع [معرف المورد]. ميزانية إضافية [المبلغ] درهم». "
    "يلزم التحقق والموافقة قبل أي تواصل.",
)


def intent(event, status):
    if (status not in _CLOSED | {"draft", "paused", "active", "selected", "stale"}
            or event.action or event.problem or event.forwarded or event.file
            or not (event.voice or event.user_command)):
        return None
    text = folded(event.body)
    if text in _SINGLE:
        return "single"
    if _RENEW.fullmatch(text):
        return "renew"
    if (text in {"review mandate", "show mandate", "اعرض التفويض", "التفويض",
                 "negotiation status", "حالة التفاوض"} and status in _CLOSED | {"stale"}):
        return "review"
    if (_READ.search(text) and _AUTHORITY.search(text) and not _OUTSIDE.search(text)
            and text not in {"show mandate", "review mandate", "اعرض التفويض", "التفويض"}):
        return "review"
    return None


def single_status(case, *, paused=False):
    """The latest affirmative decision can supersede a closed mandate.

    Only an actual single-request approval counts. A review, expired button
    or an approval predating the closed round must not take precedence.
    """
    from cepa.channel_policy import WORDS
    from cepa.suppliers import supplier_label
    if (case.get("negotiation") or {}).get("status") not in _CLOSED:
        return None
    for event in reversed(case["events"]):
        if event["event_type"] == "NEGOTIATION_CLOSED":
            return None
        if event["event_type"] == "RECIPIENT_APPROVED":
            name = supplier_label(event["payload"]["supplier_id"])
            stage = (("Shipment paused", "الشحنة متوقفة") if paused else
                     WORDS.get(case["state"], ("Review shipment", "راجع الشحنة")))
            en = f"The mandate closed. You later approved a separate request for {name}. {stage[0]}."
            ar = f"انتهى التفويض. وافقت لاحقاً على طلب منفصل للمورد {name}. {stage[1]}."
            if case["state"] == "WAITING_FOR_QUOTES" and (case.get("rfq") or {}).get("status") == "APPROVED_UNSENT":
                en += " Approved for forwarding only. No delivery confirmed."
                ar += " الموافقة على التحويل فقط. لم يتأكد التسليم."
            return en, ar
    return None


def _copyable(conv, case, spec):
    from cepa.negotiation import START, _inputs
    m = spec["terms"]
    ended = next((entry for entry in reversed(spec["events"]) if entry["kind"] == "expired"), {})
    if (spec["status"] != "expired" or not spec.get("activated_at") or case["state"] not in START
            or ended.get("previous_status") != "active"
            or case.get("recheck_rules") or spec["baseline"] != policy.baseline(case)
            or policy.days_left(case, m, as_of_today()) <= m["minimum_slack_days"]):
        return False
    if any(peer.get("stopped") or peer["state"] in policy.TERMINAL
           or ledger.stopped(conv.db, case["case_id"], spec["id"], sid)
           for sid, peer in spec["peers"].items()):
        return False
    env = _inputs(conv.db, conv.owner, case)
    return all(env["paired"].get(sid) == key for sid, key in spec["route_keys"].items())


def closed(conv, case, spec):
    """Describe the next decision without falling back to an old single RFQ."""
    m = spec["terms"]
    date = m["expires_on"]
    left = policy.days_left(case, m, as_of_today()) - m["minimum_slack_days"]
    en, ar = {
        "expired": ("Mandate expired.", "انتهى التفويض."),
        "revoked": ("Mandate revoked.", "أُلغي التفويض."),
        "stale": ("Previous authority is on hold.", "التفويض السابق معلق."),
    }[spec["status"]]
    en += f" No supplier contact authorised. Previous expiry {date} Dubai time. Delivery by {m['deliver_by']}."
    ar += f" لا إذن بالتواصل مع الموردين. تاريخ الانتهاء السابق {date} بتوقيت دبي. التسليم بحلول {m['deliver_by']}."
    if left <= 0:
        return (en + " No lead time remains after the reserve. Review the delivery date and buffer first.",
                ar + " لم تتبق مهلة بعد الاحتياطي. راجع تاريخ التسليم والمدة الاحتياطية أولاً.")
    if _copyable(conv, case, spec):
        en += " Type “Renew mandate” for a fresh draft with the same suppliers and limits."
        ar += " اكتب «جدد التفويض» لمسودة جديدة بنفس الموردين والحدود."
    en += " " + _RESTATE[0]
    ar += " " + _RESTATE[1]
    if spec["status"] in _CLOSED:
        en += " For a separate one-off request, type “Review single request”."
        ar += " لطلب منفصل لمرة واحدة اكتب «راجع طلباً منفرداً»."
    return en, ar


def _renew(conv, case, spec, text):
    from cepa.negotiation_chat import _invoke
    match = _RENEW.fullmatch(text)
    count = match["en"] or match["ar"]
    if not count and "يوم واحد" in text:
        count = "one"
    days = int({"one": "1", "two": "2", "three": "3"}.get(count, count or "2"))
    until = as_of_today() + timedelta(days=days)
    delivery = calendar_day(spec["terms"]["deliver_by"])
    if days and (until <= delivery or not count):
        try:
            terms = {**spec["terms"], "expires_on": min(until, delivery).isoformat()}
            _invoke(conv, "propose", {"terms": terms})
            return
        except (ValueError, PermissionError):
            pass
    conv.say("I could not renew those terms. Check delivery, time left and recipient permissions. " + _RESTATE[0],
             "تعذر تجديد الشروط. راجع التسليم والوقت المتبقي وأذونات المستلمين. " + _RESTATE[1],
             tool="mandate_review", read_only=True)


def review(conv, event, request):
    from cepa.negotiation import START
    case = _fetch(conv.db, conv.key, conv.owner)
    spec = case["_negotiation"]
    status = spec["status"]
    written = (event.user_command and not event.voice and not conv.ob["paused"]
               and not re.search(r"[?؟]", event.body))
    channel_store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
    if request == "single":
        if written and status in _CLOSED and case["state"] in START and not case.get("recheck_rules"):
            conv.drive(repeat=True, single_request=True)
        else:
            conv.say("A single request needs a closed mandate, an open shipment and a separate written review.",
                     "يتطلب الطلب المنفرد تفويضاً منتهياً وشحنة مفتوحة ومراجعة خطية منفصلة.",
                     tool="mandate_review", read_only=True)
        return
    if status in _CLOSED | {"stale"}:
        if current := single_status(case, paused=conv.ob["paused"]):
            conv.say(*current, tool="mandate_review", read_only=True)
            return
        if written and request == "renew" and _copyable(conv, case, spec):
            _renew(conv, case, spec, folded(event.body))
            return
        conv.say(*closed(conv, case, spec), tool="mandate_review", read_only=True)
        return
    state = {
        "draft": ("Draft only. No contact until you approve.", "مسودة فقط. لا تواصل قبل الموافقة."),
        "active": ("Current mandate.", "التفويض الحالي."),
        "paused": ("Paused. No contact until reapproved.", "متوقف. لا تواصل قبل تجديد الموافقة."),
        "selected": ("Selection under review. Contact on hold.", "الاختيار قيد المراجعة. التواصل معلق."),
    }[status]
    if policy.elapsed(case, spec["terms"], as_of_today()):
        state = ("Time has run out. No new contact authorised.", "انتهت المهلة. لا إذن بتواصل جديد.")
    current = words.summary(spec)
    conv.say(f"{state[0]}\n{current['en']}", f"{state[1]}\n{current['ar']}", tool="mandate_review", read_only=True)
