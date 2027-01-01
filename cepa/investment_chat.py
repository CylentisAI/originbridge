"""Read-only portfolio questions. A monetary limit is distinct from risk,
elapsed months, unit quantities, annual cashflows and customer price changes.
"""
from __future__ import annotations

from decimal import Decimal
import re

from cepa.commerce_ledger import LIMIT, ZERO
from cepa.commerce_questions import aed_frame, folded


_INVEST = re.compile(
    r"\b(?:invest(?:ments?|ing)?|portfolio|pay[ -]?back|npv|capex|capital (?:budget|limit|ceiling)|"
    r"make or (?:source|buy)|local manufacturing|manufactur(?:e|ing) locally|"
    r"manufacturing budget|budget (?:for|to) manufactur(?:ing|e))\b"
    r"|استثم|نستثم|نصنع محلي|تصنيع (?:ال)?محلي|فترة الاسترداد|محفظة|صافي القيمة الحالية|"
    r"(?:حد|ميزانية|سقف) راس المال|التصنيع او الشراء"
)
_WHAT_TO_MAKE = re.compile(
    r"\b(?:what|which(?: of (?:our|the))?)(?: (?:parts?|components?|products?|items?|inputs?))? "
    r"(?:can|should|could|would) (?:i|we) (?:best |profitably )?(?:make|manufacture|produce)\b"
    r"|\b[وف]?(?:شو|وش|ايش|ماذا|ما الذي|ما هي|ما هو|اي|ما)\s+"
    r"(?:(?:ال)?(?:منتج(?:ات)?|قطع(?:ة)?|اجزاء|مكون(?:ات)?|مواد|سلع)(?: التي| الذي)? )?"
    r"(?:(?:يمكن(?:نا|ني)?|ممكن|ينبغي|يجب|نقدر|اقدر|بقدر|نستطيع|استطيع|الافضل)(?: ان)? )?"
    r"(?:(?:ن|ا)(?:صنع|نتج)|تصنيع|انتاج)(?:ه|ها)?\b"
)
_FACTORY = re.compile(
    r"\b(?:manufactur(?:e|ing)|production (?:lines?|capacity)|machinery|new factory|new equipment)\b"
    r"|نصنع|اصنع|تصنيع|ننتج|انتاجه|خط الانتاج|معدات المصنع|الات جديدة"
)
_FUNDS = re.compile(
    r"\b(?:budget|capital|spend|funds?|afford|financing)\b|ميزاني|راس مال|راس المال|انفاق|تمويل"
)


def investment_question(text):
    """Recognise portfolio choices separately from shipment costs and origin facts."""
    raw = folded(text)
    if _INVEST.search(raw) or _FACTORY.search(raw) and _FUNDS.search(raw):
        return True
    decision = _WHAT_TO_MAKE.search(raw)
    if not decision:
        return False
    # "What can I make if I switch suppliers?" is an earnings question.
    return not (decision[0].endswith(" make") and not _FUNDS.search(raw)
                and re.search(r"\b(?:buyer|supplier|bid|offer|quote|profit|margin|money|saving|sale|switch)\b", raw))

_RISK = ("Give the maximum risk score from 1 (lowest) to 5 (highest). I won’t assume what counts as low risk.",
         "حدّد أقصى درجة مخاطرة من 1 (الأدنى) إلى 5 (الأعلى). لن أفترض المقصود بالمخاطر المنخفضة.")
_TIME = ("Give the maximum payback in whole months, from 1 to 120. I’ll compare options with that limit.",
         "حدّد أقصى فترة استرداد بالأشهر الكاملة بين 1 و120 لأقارن الخيارات ضمن الحد.")
_CAPITAL = ("Confirm the available capital in AED. Enter AED 0 if no upfront spending is allowed.",
            "أكّد رأس المال المتاح بالدرهم. اذكر 0 درهم إن كان الإنفاق الأولي غير مسموح.")
_UNCLEAR = ("I need to confirm your limits first. Set the costs, quantities and operating constraints in Investments, "
            "then ask me to compare that plan.",
            "أحتاج إلى تأكيد القيود أولًا. حدّد التكاليف والكميات وقيود التشغيل في الاستثمار ثم اطلب مقارنة الخطة.")

_BOUND = (r"(?P<strict>under|less than|fewer than|below|in less than|strictly below|<|أقل من|اقل من|دون|قبل)"
          r"|within|in at most|no more than|not more than|at most|up to|no higher than|no longer than|"
          r"must not exceed|cannot exceed|maximum(?: of)?|<=|≤|خلال|بحد أقصى|بحد اقصى|لا يتجاوز|لا تتجاوز")
_PAYBACK = re.compile(
    r"(?:\b(?:pay[ -]?back(?: period)?|(?:recover|recoup|return) (?:the |my |our )?(?:investment|capital)|break[ -]?even)"
    r"|(?:فترة )?(?:استرداد|الاسترداد|استرجاع|استعادة)(?: (?:الاستثمار|رأس المال|راس المال))?)"
    r"(?:\s+(?:must be|has to be|should be|in|is|تكون|يكون))?\s*(?:"+_BOUND+r")\s*"
    r"(?:(?P<n>[0-9]{1,3}|one|a|an|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|واحد|ستة)\s*)?"
    r"(?P<unit>months?|years?|سنة|سنوات|عام|أعوام|عامين|سنتين|شهرا?|شهور|أشهر|اشهر)\b"
)
_RISK_CAP = re.compile(
    r"(?:\b(?:risk(?: (?:limit|score|rating))?|risk level)|(?:درجة )?(?:المخاطر|مخاطر|المخاطرة))"
    r"(?:\s+(?:must be|of|is|تكون))?\s*(?:"+_BOUND+r")\s*(?P<n>[1-5])(?:\s*/\s*5)?(?![0-9./])"
)
_FIXED = re.compile(
    r"\b(?:without|avoid(?:ing)?|do not|don't|cannot|can't) (?:rais(?:e|ing)|increas(?:e|ing)|chang(?:e|ing)) "
    r"(?:my |our |the )?(?:selling )?prices?(?: (?:or|and) (?:chang(?:e|ing)|renegotiat(?:e|ing)) "
    r"(?:the |our |my )?(?:customer|buyer|client) (?:terms|agreements?))?\b|"
    r"\b(?:no|without|avoid(?:ing)?|do not|don't|cannot|can't)\s+(?:new |any |a )?"
    r"(?:(?:chang(?:e|ing)|rais(?:e|ing)|increas(?:e|ing)|renegotiat(?:e|ing)|alter(?:ing)?)\s+"
    r"(?:any |the |our |my )?)?(?:buyer|customer|client|sale|selling|invoice)(?:s?['’]s?)?\s+"
    r"(?:price|term|agreements?)(?:s)?(?: changes?| increases?| uplift)?\b"
    r"|\b(?:fixed|unchanged|existing|current)\s+(?:buyer|customer|selling|invoice)\s+(?:prices?|terms?)\b"
    r"|\b(?:no|without) (?:price increases?|price changes?|repricing|buyer concessions?)\b"
    r"|(?:بدون|دون|من دون|بلا)(?: أي)? (?:تغيير|رفع|تعديل|زيادة) (?:الأسعار|الاسعار|السعر|سعر|أسعار|اسعار|شروط)"
    r"(?: (?:البيع|المشتري|العميل))?|(?:بدون|دون|بلا) شروط (?:جديدة|جديده)(?: للمشتري)?"
)
_NO_BUDGET = re.compile(
    r"\b(?:zero|no|without a|without any) (?:upfront |available |capital |investment )?(?:budget|capital|capex)\b"
    r"|(?:لا توجد|ليس لدي|ليست لدينا|ليس لدينا|بدون|بلا|دون) (?:ميزانية|رأس مال|راس مال)"
)
_LOCAL = re.compile(r"\b(?:local(?:ly)?|uae[- ]made|(?:made )?in (?:the )?(?:uae|dubai))\b"
                    r"|محلي|(?:في |ب)(?:دبي|الامارات)\b")
_FACTORY_ONLY = re.compile(
    r"\b(?:only (?:the )?(?:production|manufacturing|factory) costs?|"
    r"(?:production|manufacturing|factory) costs? (?:alone|only)|"
    r"(?:exclude|excluding|without) (?:any |all |the )?(?:customs |import )?dut(?:y|ies) "
    r"(?:and |or )(?:invoice changes|repricing|price changes))\b"
    r"|(?:تكاليف|تكلفة) (?:الانتاج|الإنتاج|التصنيع|المصنع) (?:فقط|وحدها)"
)
# Consume a negation only when it defines the upper bound on the same
# monetary amount. A refusal to invest, a lower bound or a target is not a cap.
_CAP = re.compile(
    r"(?:\b(?:(?:can(?:not| not|'t)|won't|will not|must not|should not|unable to) "
    r"(?:invest|spend|commit|allocate|afford(?: to (?:spend|invest))?) "
    r"(?:any )?(?:more than|over|above|in excess of)|"
    r"(?:cannot|can't|must not|can not|may not|should not) (?:exceed|go (?:over|above)|be (?:more than|above))|"
    r"(?:no|not) (?:more|higher|greater) than|at most|up to|"
    r"(?:can )?(?:spend|invest|have|budget (?:is|of)) only)\b|<=|≤|"
    r"\b(?:لا (?:يمكن(?:نا|ني)?|نقدر|اقدر|نستطيع|استطيع)(?: ان)? "
    r"(?:استثمار|نستثمر|استثمر|انفاق|ننفق|انفق|صرف|نصرف|اصرف) (?:اكثر من|ما يزيد عن|فوق)|"
    r"(?:بما |ما )?لا (?:[يت]تجاوز|يزيد عن|تزيد عن)|بحد اقصي|بحد اعلي|(?:الحد الاقصي|السقف) (?:للميزانية|للاستثمار))\b)"
    r"\s*(?=@)"
)
_STRICT_CAP = re.compile(r"(?:\b(?:under|below|less than|ب?اقل من|دون)|<)\s*(?=@)")
# Bind a capital limit only after operating expenses and other typed
# constraints have been removed. An AED target for the result of investing
# does not supply the amount available to buy equipment.
_NON_CAPITAL = re.compile(
    r"\b(?:earn(?:ing)?|sav(?:e|ing)|generate|gain|bring in|deliver|gross|net|make|receive|"
    r"need to (?:make|save)|worth|recover|pay back|pay|charge|costing)"
    r" (?:me |us |the buyer |my customer )?(?:up to |at most |under |over |around )?@"
    r"|\b(?:savings?|returns?|revenues?|profits?|gains?|annual sales|payments?|salary|duties|duty|"
    r"rent|working capital|cash flows?|net present value|npv|breakeven|income|invoice|loan|sales target|"
    r"customer|buyer|supplier|unit)\b(?: (?:of|is|above|around|at|least|for|under|below|up to|must|will|be|"
    r"could|should|needs?|wants?|requires?|paid|offers?|pays?|amounts?|totals?|total|target|worth|now|annual)){0,5} ?@"
    r"|@ (?:of |in |a |per |on |for |worth of )*(?:sales|revenue|returns?|profit|income|"
    r"gains?|savings?|cash flow|duties|duty|rent|net|gross|annually|annual|month|year|per unit|loan|interest)\b"
    r"|(?:توفير|وفر|ضريبة|رسوم|ايراد|عائد|مبيعات|دخل|ربح|عوائد|للعميل|للمشتري|الايجار|رواتب|"
    r"صافي القيمة الحالية|قرض|قيمة الفاتورة|تكلفة الوحدة|اكسب|نكسب|اجني|نجني|احقق|نحقق)"
    r"(?: (?:بقيمة|بمبلغ|قدرها?|قيمته|قيمتها|مبلغ|صافي|سنوي|مقداره|العميل|المشتري|للمشتري|للعميل|يبلغ|يصل الي)){0,4} ?@"
    r"|@ (?:من |في |ك)?(?:ال)?(?:وفر|توفير|ارباح|عائد|دخل|مبيعات|ايراد|رسوم|سنويا|شهريا|لكل وحدة)"
)
_UNKNOWN = re.compile(
    r"\b(?:except|only|must|minimum|at least|more than|above|over|without|excluding|cannot|can't|"
    r"do not|don't|never|no|provided|unless|subject to|prioriti[zs]e|require|exclude|avoid|assuming|"
    r"annual (?:profit|revenue|spend|cost)|return on|margin|operating costs?|opex|profit target|"
    r"approve|issue|send|transfer|email|publish|authori[sz]e|not|won't|unable to|fixed|fewer|reduce|"
    r"discount rate|price|limited staff|capacity|in[- ]house|outsourc\w*)\b"
    r"|(?:فقط|يجب|على الأقل|على الاقل|أكثر من|اكثر من|بشرط|عدا|استثناء|دون|بدون|استبعد|أتجنب|تجنب|"
    r"لا اريد|لا (?:يمكن|نستطيع|استطيع|اقدر|نقدر|يقل|تقل|ارغب|نرغب)|لن (?:استثمر|نستثمر)|"
    r"اعتمد|ارسل|انشر|المصاريف|ربح|هامش|طاقة انتاجية|سعر البيع)"
)
_WORDS = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5,
          "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "واحد": 1, "ستة": 6}


def _months(m):
    units = m["unit"]
    n = m["n"]
    if n is None:
        if units in {"عامين", "سنتين"}:
            return 24
        return 12 if units in {"سنة", "عام"} else 1 if units == "شهر" else 0
    if units in {"عامين", "سنتين"}:
        return 0
    count = int(n) if n.isdigit() else _WORDS[n]
    return count * (12 if units in {"year", "years", "سنة", "سنوات", "عام", "أعوام"} else 1)


def constraints(question):
    """Return typed constraints or a clarification. No changes to the saved plan."""
    from cepa.commerce import _CLARIFY
    from cepa.investment_scenarios import extract, unresolved

    remaining = folded(question)
    controls = {}
    if _FACTORY_ONLY.search(remaining):
        controls.update(manufacturing_only=True, permit_new_terms=False)
        remaining = _FACTORY_ONLY.sub(" ", remaining)
    for pattern, key, maximum, help_text in (
        (_RISK_CAP, "max_risk", 5, _RISK), (_PAYBACK, "max_payback_months", 120, _TIME)
    ):
        found = list(pattern.finditer(remaining))
        if len(found) > 1:
            return None, help_text
        if found:
            match = found[0]
            upper = (int(match["n"]) if key == "max_risk" else _months(match)) - bool(match["strict"])
            if not 1 <= upper <= maximum:
                return None, help_text
            controls[key] = upper
            remaining = remaining[:match.start()] + " " + remaining[match.end():]
    if re.search(r"\brisks?\b|مخاطر|مخاطرة|خطورة", remaining):
        return None, _RISK
    if re.search(r"\b(?:pay[ -]?back|recover my|break[ -]?even)\b|استرداد|استعادة رأس المال", remaining):
        if re.search(r"[0-9] (?:months?|years?|شهر|سنوات)|fast|quick|short|within|خلال|سريع|أقل", remaining):
            return None, _TIME
    if _FIXED.search(remaining):
        controls["permit_new_terms"] = False
        remaining = _FIXED.sub(" ", remaining)
    remaining, factors, clarification = extract(remaining, controls)
    if clarification:
        return None, clarification
    if _NO_BUDGET.search(remaining):
        if "zero" not in remaining or re.search(r"[0-9]|limit|cap\b|ceiling|maximum", remaining):
            return None, _CAPITAL
        controls["budget_aed"] = ZERO
        remaining = _NO_BUDGET.sub(" ", remaining)
    # A lone monetary figure must be capital. Operating expenses, profit
    # targets, dates and withheld terms cannot be silently treated as capital.
    try:
        amount, remaining = aed_frame(remaining)
    except (ValueError, ArithmeticError):
        return None, _CLARIFY
    if amount is not None:
        if amount > LIMIT or "budget_aed" in controls or _NON_CAPITAL.search(remaining):
            return None, _CAPITAL
        if _CAP.search(remaining):
            remaining = _CAP.sub(" ", remaining)
        elif _STRICT_CAP.search(remaining):
            if amount <= 0:
                return None, _CAPITAL
            amount -= Decimal("0.01")
            remaining = _STRICT_CAP.sub(" ", remaining)
        controls["budget_aed"] = amount
    if clarification := unresolved(remaining, factors, controls):
        return None, clarification
    if _UNKNOWN.search(remaining):
        return None, _UNCLEAR
    request = {"controls": controls, "local": bool(_LOCAL.search(folded(question)))}
    if factors:
        request["factors"] = factors
    return request, None


def apply(plan, request, passports):
    """Constrain a temporary plan without mutating the selected project set."""
    changes = request["controls"]
    projects, lots = plan.projects, plan.lots
    if request["local"]:
        projects = [p if p.country == "AE" else p.model_copy(update={"enabled": False}) for p in projects]
    if changes.get("manufacturing_only", plan.controls.manufacturing_only):
        lots = [lot.model_copy(update={"capture_pct": ZERO, "adjustments_aed": ZERO}) for lot in lots]
    elif changes.get("permit_new_terms") is False:
        # With DDP the exporter pays import duty. Full capture keeps the
        # invoice unchanged. At other terms the equivalent capture is zero.
        ddp = {p["id"] for p in passports if p["shipment"].get("incoterm") == "DDP"}
        lots = [lot.model_copy(update={"capture_pct": Decimal(100) if lot.product in ddp else ZERO})
                for lot in lots]
    from cepa.commerce_ledger import read_model
    from cepa.investment_inputs import Controls
    from cepa.investment_scenarios import change_scale
    controls = read_model(Controls, {**plan.controls.model_dump(), **changes})
    trial = plan.model_copy(update={"controls": controls, "projects": projects, "lots": lots})
    return change_scale(trial, request.get("factors"))
