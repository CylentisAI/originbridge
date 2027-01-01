"""Research-specific language, kept distinct from shipment and supplier authority."""

from __future__ import annotations

import re
import unicodedata


# Only a complete, direct written command naming the programme can end consent.
# A question, quoted statement, secondary instruction or change to a single
# referral is read-only. Do not strip question marks or negation.
_STUDY = (
    r"(?:(?:the )?(?:industry research|manufacturing research|research(?: sharing)?|"
    r"(?:dubai )?chambers (?:study|research)|study|shared demand))"
)
_SUBJECT = r"(?:(?:my|our|the) )?"
_END_EN = re.compile(
    r"(?:(?:please|kindly),? )?(?:(?:i|we) (?:want|would like) to )?(?:"
    rf"(?:withdraw|revoke|cancel) {_SUBJECT}(?:{_STUDY} consent|consent (?:for|to) {_STUDY}|"
    rf"consent to share {_SUBJECT}data for {_STUDY}|"
    rf"participation in {_STUDY})|"
    rf"(?:withdraw|remove) (?:me|us|(?:my|our) (?:business|company|contribution)) from {_STUDY}|"
    rf"stop sharing {_SUBJECT}(?:data|information) (?:with (?:dubai )?chambers|for {_STUDY})|"
    r"stop research sharing)"
    r"(?: now)?(?:,? please)?[.!]?"
)
_END_AR = re.compile(
    r"(?:(?:من فضلك|لو سمحت|رجاء|ارجوك)[،,]? )?(?:"
    r"(?:اسحب|الغ) (?:موافقة الدراسة|(?:موافقتي|موافقتنا) (?:على )?"
    r"(?:الدراسة|البحث|المشاركة في الدراسة|مشاركة (?:البيانات|بياناتي|بياناتنا) (?:للبحث|مع غرف دبي)))|"
    r"(?:اوقف|انه) مشاركة (?:بياناتي|بياناتنا|البيانات) (?:مع غرف دبي|للبحث|في الدراسة)|"
    r"(?:الغ|انه) (?:مشاركتي|مشاركتنا) في الدراسة)"
    r"(?: الان)?(?:[،,]? (?:من فضلك|لو سمحت|رجاء))?[.!۔]?"
)
_TOPIC = re.compile(
    r"\b(?:shared demand|industry consent|chambers data|study consent|research sharing|"
    r"withdraw research|موافقة الدراسة|الطلب المشترك|الطلب الصناعي|مشاركة البحث|مشاركة البيانات)\b"
)
_PROGRAMME = re.compile(r"\b(?:research|study|chambers|الدراسة|البحث|للبحث|غرف دبي)\b")
_PRIVACY = re.compile(
    r"\b(?:withdraw(?:al)?|revoke|sharing|share[ds]?|consent|permission|privacy|data|"
    r"see|access|contacts?|introductions?|"
    r"اسحب|سحب|الغ|اوقف|مشارك(?:ة|تي|تنا)|بيانات(?:ي|نا)|البيانات|موافقتي|موافقتنا|"
    r"الخصوصية|موافقة|يرى|يطلع)\b"
)
# If another instruction independently restricts shipment actions, leave that
# restriction with its own guard. Never let a mention of research defeat it.
_OTHER_AUTHORITY = re.compile(
    r"\b(?:stop|cancel|pause|hold|revoke|withdraw|exclude|block|remove|avoid|"
    r"do not|don['’]?t|never|اوقف|توقف|لا|الغ|اسحب)\b"
    r"(?:\s+(?!research\b|study\b|الدراسة\b)\w+){0,4}\s+"
    r"(?:suppliers?|vendors?|bidders?|approach(?:ing)?|contact(?:ing)?|"
    r"messag(?:e|ing)|call(?:ing)?|send(?:ing)?|requests?|follow[- ]?ups?|"
    r"mandate|negotiations?|outreach|product alerts?|"
    r"ترسل|تتصل|تتواصل|تراسل|المورد(?:ين)?|التواصل|المراسلات|تفويضي|التفويض|التفاوض|تنبيهات المنتجات)\b"
)
_FOLD = str.maketrans("أإآٱ", "اااا")


def intent(text: str) -> str | None:
    clean = unicodedata.normalize("NFC", text).casefold().translate(_FOLD)
    clean = re.sub(r"[\u064b-\u065f\u0640]", "", clean)
    clean = " ".join(clean.split())
    if _END_EN.fullmatch(clean) or _END_AR.fullmatch(clean):
        return "withdraw"
    if _OTHER_AUTHORITY.search(clean):
        return None
    if (
        _TOPIC.search(clean)
        or ("manufacturing demand" in clean and not re.search(r"\b(?:invest\w*|aed|profit|margin|budget)\b", clean))
        or (_PROGRAMME.search(clean) and _PRIVACY.search(clean))
    ):
        return "status"
    return None


def summary(component, *, protected, referrals, pending, released):
    """Describe actual visibility without repeating a recipient, mailbox or lot."""
    en = (
        "Researchers can see grouped ranges only."
        if protected
        else "Your contribution is awaiting a protected group. Researchers cannot see it yet."
    )
    ar = (
        "يرى الباحثون نطاقات مجمّعة فقط."
        if protected
        else "مساهمتك بانتظار تكوين مجموعة محمية. لا يمكن للباحثين الاطلاع عليها بعد."
    )
    if released:
        label = "introduction" if released == 1 else "introductions"
        en += f" Coordinators can see your approved work mailbox for {released} active {label}."
        ar += f" يظهر بريد العمل الذي وافقت على مشاركته للمنسقين. عدد طلبات التعارف التي تتيح ذلك الآن {released}."
    elif referrals:
        en += " You allow invitations. No coordinator has access to your mailbox."
        ar += " سمحت بطلبات التعارف. لا يظهر بريد العمل لأي منسق حالياً."
    else:
        en += " Invitations are off. Your mailbox is private."
        ar += " طلبات التعارف معطلة. بريدك غير مشارك."
    if referrals:
        label = "request awaits" if pending == 1 else "requests await"
        en += f" {pending} {label} your decision." if pending else " No requests are pending."
        ar += f" عدد الطلبات التي تنتظر قرارك {pending}."
    return (
        f"{component} · {en} No permissions changed. Review introductions in Shared demand. "
        "Type “Withdraw research consent” to remove the entire contribution.",
        f"{component} · {ar} لم تتغير الأذونات. راجع طلبات التعارف في «الطلب المشترك». "
        "اكتب «اسحب موافقة الدراسة» لحذف المساهمة بالكامل.",
    )
