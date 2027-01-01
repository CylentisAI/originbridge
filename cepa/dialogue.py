"""Short-lived read-only context for a single, uninterrupted numerical question.

Facts always come from the current owner's records. A prior response can bind
a unit or comparison, never a commercial action, supplier identity or document.
"""
from __future__ import annotations

import json
import re
import time
from decimal import Decimal

from cepa.commerce_questions import Question, aed_frame, folded, one_aed

_CHANGED = (
    "The underlying record changed or this question has expired. Ask again with the full limits.",
    "تغيّر السجل أو انتهت مهلة السؤال. أعد طرحه مع القيود كاملة.",
)
_LIMIT = 600
_INTRO = re.compile(
    r"^(?:and\b|then\b|at\b|what (?:about|if)\b|how about\b|instead\b|suppose\b|"
    r"now (?:try|assume|what if)\b|ولو|واذا|وماذا|ومع|ماذا لو|وكم|اذا |طيب |طب |وعند|عند )"
)
# The parser must recognise the entire elliptical request. Reject any new
# supplier authority, evidence claim, payment or outward instruction.
_EXTERNAL = re.compile(
    r"\b(?:send|approve|pay|revoke|order|accept|submit|dispatch|signature|sign|release|contact|place|"
    r"quote|supplier|customer message|declaration|evidence|actual|actuals|customs|reconcile|"
    r"amend|mandate|delivery|supplier budget|authori[zs]\w*|switch|delete|stop|pause|book|forward)\b"
    r"|ارسل|ادفع|اعتمد|وافق|المورد|الموافقة|التفويض|تواصل|الجمرك|الجمارك|الفعلي|اوقف|توقف"
)
_RESET = re.compile(
    r"(?:(?:what if |can |could |and )?(?:(?:i|we) (?:ask you to )?|you )?)?"
    r"(?:(?:forget about|drop|ignore|cancel) (?:all )?(?:those |these |the |our |my )?(?:changes|limits|edits) and )?"
    r"(?:use|return to|go back to|show|restore|try|test|compare|apply) (?:the |our |my )?"
    r"(?:saved|original) (?:assumptions|settings|plan|inputs|scenario)(?: instead| again)?"
    r"|(?:ماذا لو |لو |ولو )?(?:استخدم|نستخدم|رجعنا الي|عدنا الي) (?:الاعدادات|الخطة|الافتراضات) المحفوظة"
)
_MISSING = (
    "Which calculation do you mean? State the shipment and buyer saving or the investment budget in AED.",
    "أي حساب تقصد؟ حدّد الشحنة ووفر المشتري أو ميزانية الاستثمار بالدرهم.",
)
_CAPITAL = re.compile(
    r"\b(?:budget|spend|payback|invest|capital|capacity|volume|orders|shipments|demand|discount rate|"
    r"materials?|operating|fixed costs|overheads?|selling price\w*|risk|price increases?|buyer terms?)\b"
    r"|ميزانية|المبلغ|راس المال|استرداد|استثمار|الطاقة|الطلب|الشحنات|التكاليف|معدل الخصم|اسعار البيع|مخاطر"
)
_SOLE_VALUE = re.compile(
    r"(?:(?:and|then|what about|what if|how about|instead|now try|ولو|واذا|عند|وعند|ماذا لو|طيب) )?"
    r"(?:(?:at|with|only|if|صار المبلغ|كانت الميزانية|كان المبلغ|بمبلغ) )?"
    r"(?:(?:aed|dhs?|dirhams?) ?)?\d[\d,.]*(?: ?(?:k|m|mn|thousand|million|الف|مليون|ملايين))?"
    r"(?: ?(?:aed|dhs?|dirhams?|درهم))?(?: instead| only| فقط| بدلا من ذلك)?"
)
_LEAVE = re.compile(
    r"(?:(?:and |then )?(?:what )?(?:if )?(?:i |we )?"
    r"(?:leave|let|give|keep|protect|save) (?:the |our )?(?:buyer|them|customer|importer|client)"
    r"(?: (?:with|at least|to save|save|keep))? |"
    r"(?:and |what )?(?:if )?(?:the )?(?:buyer|they|customer|importer|client) (?:keeps?|saves?) |"
    r"(?:و?لو |و?اذا |ماذا لو )?(?:كان |صار )?(?:توفير|وفر|مدخرات) (?:المشتري|العميل|المستورد) )"
    r"(?P<amount>.+?)(?: better off| in savings)?(?: instead| فقط| بدلا من ذلك)?"
)
_ANCHOR = {
    "original": re.compile(
        r"(?:the |against the |use (?:the )?)?(?:old|original|baseline)(?: price| cost| one)?|"
        r"(?:التكلفة|السعر) (?:الاصلية|الاصلي|القديم|القديمة)"
    ),
    "offer": re.compile(
        r"(?:the |against the |use (?:the )?|on top of the )?(?:proposed|new|current|quoted)"
        r"(?: cost| price| estimate| offer| quote| one)?|"
        r"(?:التكلفة|السعر|العرض) (?:المقترحة|المقترح|الحالي|الحالية|الجديد|الجديدة)"
    ),
}


# The only outward-looking verb allowed here occurs inside a fully matched
# question about a ceiling. "Send it" or an additional instruction cannot
# match. The amount, currency and saving role must all appear in this turn.
_CEILING = (
    r"(?:(?:what(?:'s| is| would be) the (?:highest|largest|maximum|biggest) "
    r"(?:invoice(?: amount)?|selling price|price)(?: (?:that )?(?:i|we) (?:can|could) "
    r"(?:send|issue|charge|quote|ask for|set))?|how (?:high|far) (?:can|could) (?:i|we) "
    r"(?:go|raise (?:the |our |my )?(?:price|invoice)|push (?:the |our |my )?(?:price|invoice)))|"
    r"(?:ما |شو |كم )?(?:اعلي|اقصي|اكبر) (?:مبلغ (?:للفاتورة|فاتورة)|سعر(?: للبيع| البيع)?|فاتورة)"
    r"(?: (?:يمكن(?:ني|نا)?|اقدر|نقدر) (?:ان )?(?:ارسلها|نرسلها|ارسالها|اطلبه|نطلبه|طلبه))?|"
    r"(?:ب?كم|لحد كم) (?:يمكن(?:ني|نا)? |اقدر |نقدر )?(?:ان )?(?:ارفع|نرفع|ازيد|نزيد|رفع) "
    r"(?:السعر|سعري|سعر البيع|الفاتورة|قيمة الفاتورة))"
)
_THEIR_SAVING = (
    r"(?:(?:if|when|provided|so) they (?:need to |must |have to |still |want to )?(?:still )?"
    r"(?:save|keep|retain) (?:at least )?@(?: in savings)?|"
    r"(?:while (?:i |we )?|if (?:i|we) )?(?:leav(?:e|ing)|sav(?:e|ing)) them (?:at least )?@(?: better off)?|"
    r"(?:اذا|لو|بشرط ان|بحيث) (?:كان |كانوا )?(?:لازم |يجب (?:ان |عليهم ان )?|يحتاجون ان )?"
    r"(?:(?:يوفر(?:ون|وا)?|يحتفظون) |(?:تركت|تركنا|اترك|نترك|اوفر|نوفر|يبقي|اخلي) (?:له|لهم|لها) )"
    r"(?:علي الاقل )?@(?: من الوفر| علي الاقل)?)"
)
_FOLLOW_PRICE = re.compile(
    rf"(?:and |then |و)?(?:{_CEILING}(?: ?[،,])? {_THEIR_SAVING}|{_THEIR_SAVING}(?: ?[،,])? {_CEILING})"
)


def _buyer_ceiling(text):
    try:
        amount, frame = aed_frame(text)
    except (ValueError, ArithmeticError):
        return None
    return Question("protect", amount) if amount is not None and _FOLLOW_PRICE.fullmatch(frame) else None


def previous(conv, *, recorded=False):
    """Only the last uninterrupted exchange, even after switching cases."""
    rows = conv.db.execute(
        """SELECT case_id,role,body,at FROM ob_turns WHERE owner=? ORDER BY seq DESC LIMIT 2""",
        (conv.owner,),
    ).fetchall()
    if recorded and rows and rows[0]["role"] == "exporter":
        rows = rows[1:]
    if not rows or rows[0]["case_id"] != conv.key or rows[0]["role"] != "agent":
        return None
    row = rows[0]
    body = json.loads(row["body"])
    stale = not 0 <= time.time() - row["at"] <= _LIMIT
    if conv.c:
        stale |= body.get("revision") != conv.c["revision"]
    return body, stale


def _in_aed(value):
    # Bare numbers are accepted only for an uninterrupted same-unit comparison.
    # No heuristics such as "70" meaning "70 thousand" are permitted.
    if re.fullmatch(r"[\d,.]+(?: ?(?:k|m|mn|thousand|million|الف|مليون|ملايين))?", value):
        value = "aed " + value
    try:
        return one_aed(value)
    except (ValueError, ArithmeticError):
        return None


def _bound_question(text, focus):
    if focus["topic"] in {"buyer", "buyer_offer"} and not focus.get("annual"):
        if ceiling := _buyer_ceiling(text):
            return {"previous": focus, "question": ceiling}
    if focus["topic"] == "invest":
        if _RESET.fullmatch(text):
            return {"reset": True}
        if _EXTERNAL.search(text):
            return None
        if _INTRO.search(text) and _CAPITAL.search(text):
            return {"previous": focus}
        if _SOLE_VALUE.fullmatch(text) and (_INTRO.search(text) or "instead" in text):
            # Only a previous, explicit capital question can supply this role.
            if "budget_aed" not in focus["request"]["controls"]:
                return None
            candidate = re.sub(
                r"^(?:(?:and|then|what about|what if|how about|instead|now try|"
                r"ولو|واذا|عند|وعند|ماذا لو|طيب) )?(?:(?:at|with|only|if) )?",
                "",
                text,
            )
            value = _in_aed(re.sub(r" (?:instead|only|فقط|بدلا من ذلك)$", "", candidate))
            if value is not None:
                return {"previous": focus, "amount": value}
    if focus["topic"] == "cost":
        for anchor, pattern in _ANCHOR.items():
            if pattern.fullmatch(text):
                return {
                    "previous": focus,
                    "question": Question("cost", Decimal(focus["amount"]), component="source", anchor=anchor),
                }
    if focus["topic"] == "buyer":
        if _EXTERNAL.search(text):
            return None
        match = _LEAVE.fullmatch(text)
        if match or _SOLE_VALUE.fullmatch(text) and _INTRO.search(text):
            fragment = (
                match["amount"]
                if match
                else re.sub(
                    r"^(?:and|then|at|how about|what about|what if|ولو|واذا|وماذا|عند|وعند|ماذا لو) (?:at )?",
                    "",
                    text,
                )
            )
            amount = _in_aed(fragment)
            if amount is not None:
                return {
                    "previous": focus,
                    "question": Question(
                        focus["kind"],
                        amount,
                        credit=focus["credit"],
                        annual=focus.get("annual", False),
                        frequency=focus.get("frequency"),
                    ),
                }
    return None


def continue_price(conv, event):
    if not event.user_command or event.action or not event.body or len(event.body) > 440:
        return False
    if conv.ob and conv.ob["paused"]:
        return False
    from cepa import channel_store as store

    text = folded(event.body)
    body, stale = previous(conv) or ({}, True)
    focus = (
        body.get("commercial_context")
        if body.get("tool") == "commercial_advice" and body.get("read_only")
        else None
    )
    changes = _bound_question(text, focus) if focus else None
    if not changes:
        # An unbound amount is never a number of days or a new supplier cap.
        # Keep independent HS-code continuations and explicit new questions intact.
        orphan = (
            _buyer_ceiling(text) is not None
            or ("them " in text and _LEAVE.fullmatch(text) and not _EXTERNAL.search(text))
            or _SOLE_VALUE.fullmatch(text)
            and _INTRO.search(text)
            and re.search(r"aed|dirhams?|dhs|درهم", text)
        )
        if not orphan and re.match(r"^(?:and if|and what if|ولو|واذا) ", text) and not _EXTERNAL.search(text):
            # After an interruption the older question can only trigger a
            # clarification. Never restore amounts from a different turn.
            ambiguous_budget = re.search(
                r"\b(?:can spend|could spend|budget|can afford)\b|ميزاني|المبلغ|انفق", text
            )
            if ambiguous_budget and re.search(r"aed|dirhams?|dhs|درهم", text):
                rows = conv.db.execute(
                    """SELECT role,body FROM ob_turns WHERE owner=? AND case_id IS ?
                       ORDER BY seq DESC LIMIT 20""",
                    (conv.owner, conv.key),
                )
                orphan = any(
                    row["role"] == "agent"
                    and json.loads(row["body"]).get("commercial_context", {}).get("topic") == "invest"
                    for row in rows
                )
        if not orphan:
            return False
        store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
        conv.say(*_MISSING, tool="commercial_advice", read_only=True)
        return True
    from cepa import commerce, investment, operations, ops_store as storage
    from cepa.schedules import as_of_today

    day = as_of_today()
    attachment = {}
    if stale:
        answer = _CHANGED
    else:
        products = operations._products(conv.db, conv.owner, day)
        plan = storage.saved(conv.db, conv.owner, "invest")
        if focus["topic"] == "invest":
            if "amount" in changes:
                text = "invest aed " + format(changes["amount"], "f")
            answer = investment.answer(
                "compare my saved plan" if changes.get("reset") else text,
                passports=investment.with_purchases(products, conv.owner),
                saved=plan or {},
                day=day,
                previous=None if changes.get("reset") else focus,
                context=attachment,
            )
        else:
            answer = commerce.chat(
                text,
                owner=conv.owner,
                case=conv.c,
                passports=products,
                day=day,
                saved=storage.saved(conv.db, conv.owner, "margin", conv.key),
                investment=plan,
                previous=focus,
                scenario=changes["question"],
                context=attachment,
            )
    if not answer:
        return False
    store.record(conv.db, conv.owner, conv.key, "exporter", event.display())
    conv.say(*answer, tool="commercial_advice", read_only=True, **attachment)
    return True
