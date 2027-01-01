"""Parse anchored changes to a manufacturing scenario. No persisted plan or mandate writes."""
from __future__ import annotations

from decimal import Decimal
import re

from cepa.commerce_ledger import read_model
from cepa.commerce_questions import one_aed
from cepa.investment_inputs import Plan

_UNITS = (
    "Which products and how many whole shipments per year? I can test a change across all products, "
    "such as “What if annual demand halves?”, or compare individual volumes in Investments.",
    "ما المنتجات وكم شحنة كاملة في السنة؟ يمكنني اختبار تغيّر كل المنتجات مثل «ماذا لو انخفض الطلب إلى النصف؟» "
    "أو مقارنة كميات كل منتج في الاستثمار.",
)
_SCOPE = (
    "I can compare all products under a stated volume, material cost, capacity or discount-rate assumption. "
    "For a target, a change to a particular product or an uncertain amount, specify the figures in Investments.",
    "يمكنني مقارنة كل المنتجات بافتراض واضح عن الكميات أو تكلفة المواد أو الطاقة أو معدل الخصم. "
    "للهدف المطلوب أو تغيير منتج بعينه أو مبلغ غير واضح، حدّد الأرقام في الاستثمار.",
)
_RATE = re.compile(
    r"(?:\b(?:cost of capital|discount rate|hurdle rate|wacc)\b|تكلفة راس المال|معدل الخصم)"
    r"\s*(?:(?:doubles?|rises?|drops?|falls?|increases?|decreases?|changes?|goes up|goes down|"
    r"تزيد|ترتفع|ينخفض|يرتفع|تصبح) (?:to|الي)|of|is|at|=|:|عند|الي|هو|هي)?\s*"
    r"(?P<rate>[0-9]{1,3}(?:\.[0-9]{1,4})?)\s*(?:%|٪|per cent\b|percent\b|بالمئة|بالمائة)"
)
_FINANCING = re.compile(
    r"\b(?:(?:borrowing|lending|interest|loan|financing|debt) rates?|cost of (?:debt|borrowing)|apr)\b"
    r"|سعر الفائدة|معدل الفائدة|نسبة الفائدة|تكلفة (?:الدين|الاقتراض|التمويل)"
)
_DISCOUNT = (
    "State the annual discount rate for the whole investment. A borrowing rate alone does not establish it. "
    "For example, ask for a comparison at a discount rate of 12%.",
    "حدّد معدل الخصم السنوي للاستثمار كاملًا. لا يكفي معدل الاقتراض وحده لتحديده. "
    "مثلاً اطلب مقارنة عند معدل خصم ١٢٪.",
)
_CAPITAL_ONLY = (
    "Separate the upfront capital budget from annual fixed running costs. I can limit those independently. "
    "Use Investments to enter variable unit costs. I won’t treat a combined or monthly allowance as capital.",
    "حدّد ميزانية رأس المال الأولية وتكاليف التشغيل الثابتة السنوية بشكل منفصل. "
    "أدخل تكلفة الوحدة المتغيرة في الاستثمار. لن أعتبر مخصصًا شهريًا أو مبلغًا مشتركًا رأس مال.",
)
_OPERATING = re.compile(
    r"\b(?:operating|operational|operations?|opex|overheads?|recurring|running (?:costs?|expenses?|budget)|"
    r"expenses?|cash burn|cashflow|cash flow|working capital|monthly|weekly|per month|per week|"
    r"per annum|annual spend|annually|a (?:year|month)|each (?:year|month)|per year|combined budget|"
    r"including|inclusive of|outlay plus|all[- ]in|running the (?:factory|plant|line))\b"
    r"|(?:التشغيل|تشغيلية|المصاريف|المصروفات|راس المال العامل|السنوي|سنويا|شهري|كل شهر|للسنة|شامل|التكلفة الاجمالية)"
)
_OVERHEAD = re.compile(
    r"(?:\b(?:annual |yearly )?(?:fixed (?:operating |running )?(?:expenses?|costs?)|overheads?)\b"
    r"|(?:تكاليف التشغيل الثابتة|التكاليف الثابتة|المصاريف الثابتة)(?: السنوية)?)"
    r"(?: (?:must be|should be|has to be|(?:are |is )?capped|is|are|of|تحت سقف))?\s*"
    r"(?:(?P<strict>below|under|less than|<|اقل من)|at most|up to|no more than|<=|≤|limited to|at|"
    r"must not exceed|لا تتجاوز|بحد اقصي)\s*"
    r"(?P<amount>(?:aed ?|dhs? ?)?[0-9][0-9,.]*(?: ?(?:k|m|thousand|million|الف|مليون))?"
    r"(?: dirhams?| درهم)?)\b(?: (?:a year|per year|annually|سنويا))?"
)
# The direction must refer to a specific driver. A stated goal to grow
# demand is not a forecast that buyers will purchase those shipments.
_DRIVERS = {
    "volume": r"(?:annual |yearly )?(?:shipment (?:frequency|volumes?)|order volumes?|sales volumes?|"
    r"export volumes?|production volumes?|volumes?|orders?|shipments?|(?:customer )?demand)"
    r"|(?:حجم |عدد |وتيرة )?(?:الطلب|الطلبيات|الشحنات|المبيعات|الصادرات)(?: السنوي| السنوية)?",
    "capacity": r"(?:available |plant |manufacturing |production |factory )?capacity"
    r"|(?:سعة المصنع|الطاقة الانتاجية|طاقة الانتاج)",
    "materials": r"(?:(?:replacement|new|raw|alternative|proposed) )?(?:material|input|component)s? (?:unit )?(?:prices?|costs?)"
    r"|(?:تكلفة|اسعار|تكاليف) (?:المواد|المدخلات|المكونات)",
}
_TRANSFORM = (
    r"(?: (?:(?:gets?|is|are|was|were|have|has|has been|have been|will be|will) )?"
    r"(?:(?P<half>halve[sd]?|halving|cut in half|(?:shrinks?|falls?|drops?|declines?) (?:by|to) half)"
    r"|(?P<twice>double[sd]?|twice as high)|(?P<other>rise[sd]?|rose|up|increase[sd]?|"
    r"grow[ns]?|grew|higher|go(?:es)? up|drops?|dropped|falls?|fell|down|"
    r"decrease[sd]?|reduce[sd]?|lower|shrink[sd]?|cut|less|go(?:es)? down)"
    r" (?:by )?(?P<pct>[0-9]{1,3}(?:\.[0-9]{1,4})?)\s*(?:%|٪|percent\b|per cent\b)))"
)
_ARABIC = (
    r"(?:(?P<direction>انخفضت?|انخفض|نزلت?|تراجع[ت]?|تقلص[ت]?|قل[ت]?|هبط[ت]?|زادت?|زاد|ارتفع[ت]?|تضاعف[ت]?) "
    r"(?P<arabic>{driver})(?: (?:(?P<arhalf>الي النصف|للنصف|بمقدار النصف)|"
    r"(?:بنسبة |بمقدار )?(?P<arpct>[0-9]{{1,3}}(?:\.[0-9]{{1,4}})?)\s*(?:%|٪|بالمئة|بالمائة)))?)"
)
_CHANGE = {
    key: re.compile(
        r"\b(?:(?:"
        + words
        + r")"
        + _TRANSFORM
        + r"|"
        + _ARABIC.format(driver=words)
        + r"|"
        + r"(?P<prefix>half|twice) (?:the |my |our |current |normal |usual )?(?:"
        + words
        + r")\b)"
        + r"(?![\w%٪])"
    )
    for key, words in _DRIVERS.items()
}
_REMAINDER = re.compile(
    r"\b(?:demand|capacity|shipments?|volumes?|overheads?|discount rate|cost of capital|wacc|"
    r"selling prices?|prices?|costs?|cash flow|uplift|(?:in[- ]house|production|staff|labor|labour) (?:hours?|limits?)|"
    r"increase|increase[sd]|grow|higher|cheaper|triples?|doubles?|halves?|rejected?|forbid|only if|"
    r"doubled|halved|drops?|dropped|fall(?:s|ing)?|bottles?|cartons?|pet|capacity|thresholds?)\b"
    r"|الطلب|الشحنات|التكاليف|العبوات|الكرتون|معدل الخصم|الطاقة|الكمية|النصف|الحد الاقصي|بنسبة|تضاعف"
)
_SCOPE_CONFLICT = re.compile(
    r"\b(?:not|never|cannot|can't|exclude|except|unless|need to|want to|aim to|try to|"
    r"goal|target|or|individual|only for|just for|strictly|rather than|instead of|specific|just one|one of)\b"
    r"|(?:لا |لم |الا |احد المنتجات|فقط ل|هدف|بدلا من| او )"
)
_NO_UPLIFT = re.compile(
    r"\b(?:the |my |our )?(?:buyers?|customers?|clients?) (?:will |would |might )?"
    r"(?:rejects?|refuses?|won't accept|will not accept|declines?) (?:any |a |the |all )?"
    r"(?:(?:revised|new|higher|updated|increased|changed|selling) )?(?:prices?|terms?|price increases?|price changes?|repricing)\b"
    r"|(?:رفض|يرفض) (?:العميل|المشتري) (?:الاسعار الجديدة|تغيير السعر|رفع السعر|السعر الجديد)"
)


def _ratio(match):
    direction = match["direction"]
    if match["half"] or match["prefix"] == "half" or match["arhalf"]:
        if direction and direction.startswith(("زاد", "ارتفع", "تضاعف")):
            return None
        return Decimal("0.5")
    if match["twice"] or match["prefix"] == "twice" or direction and direction.startswith("تضاعف"):
        return Decimal(2) if not match["arpct"] else None
    if not (match["pct"] or match["arpct"]):
        return None
    delta = Decimal(match["pct"] or match["arpct"]) / 100
    up = (
        direction.startswith(("ارتفع", "زاد"))
        if direction
        else bool(re.search(r"\b(?:ris\w+|rose|up|increase\w*|grow\w*|grew|higher)\b", match["other"]))
    )
    return Decimal(1) + (delta if up else -delta)


def extract(text, controls):
    """Consume only complete, unit-bound clauses. Unread constraints force clarification."""
    if _FINANCING.search(text):
        return text, {}, _DISCOUNT
    factors = {}
    rates = list(_RATE.finditer(text))
    if rates:
        if len(rates) != 1 or Decimal(rates[0]["rate"]) > 100:
            return text, {}, _SCOPE
        controls["rate_pct"] = Decimal(rates[0]["rate"])
        text = _RATE.sub(" ", text)
    overhead = list(_OVERHEAD.finditer(text))
    if overhead:
        if len(overhead) > 1:
            return text, {}, _SCOPE
        try:
            amount = one_aed(overhead[0]["amount"])
        except (ArithmeticError, ValueError):
            return text, {}, _SCOPE
        if amount is None:
            return text, {}, _SCOPE
        if overhead[0]["strict"]:
            amount -= Decimal("0.01")
        if amount < 0:
            return text, {}, _SCOPE
        controls["opex_limit_aed"] = amount
        text = _OVERHEAD.sub(" ", text)
    if _NO_UPLIFT.search(text):
        controls["permit_new_terms"] = False
        text = _NO_UPLIFT.sub(" ", text)
    for key, pattern in _CHANGE.items():
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        if len(matches) > 1:
            return text, {}, _SCOPE
        value = _ratio(matches[0])
        if value is None or not 0 < value <= 10:
            return text, {}, _SCOPE
        factors[key] = value
        text = pattern.sub(" ", text)
    if _OPERATING.search(text):
        return text, {}, _CAPITAL_ONLY
    if _REMAINDER.search(text) and re.search(r"[%٪]|\b(?:percent|per cent)\b|بالمئة|بالمائة", text):
        return text, {}, _SCOPE
    return text, factors, None


def unresolved(text, factors, controls):
    """Check remaining clauses after typed monetary limits have been consumed."""
    if _REMAINDER.search(text) or (
        (factors or "rate_pct" in controls or "opex_limit_aed" in controls)
        and _SCOPE_CONFLICT.search(
            re.sub(r"\b(?:want|need|aim|try) to (?=invest|manufacture|make)", "", text)
        )
    ):
        return _SCOPE
    return None


def change_scale(plan, factors):
    """Revalidate the same units as the interactive editor. Never round away half a shipment."""
    if not factors:
        return plan
    values = plan.model_dump()
    for lot in values["lots"]:
        if "volume" in factors:
            count = lot["shipments"] * factors["volume"]
            if count != int(count) or not 0 <= count <= 100000:
                raise ValueError("volume")
            lot["shipments"] = int(count)
    for project in values["projects"]:
        if project["enabled"]:
            for key, field in (("materials", "unit_cost_aed"), ("capacity", "capacity")):
                if key in factors and project[field] is not None:
                    project[field] *= factors[key]
    return read_model(Plan, values)


def explain(plan, request):
    """Give the constraints used by the optimisation even when no option wins."""
    en, ar = [], []
    if request.get("local"):
        en.append("UAE options only.")
        ar.append("الخيارات الإماراتية فقط.")
    if "opex_limit_aed" in request["controls"]:
        cap = plan.controls.opex_limit_aed
        en.append(f"Annual fixed operating costs up to AED {cap:,.2f}.")
        ar.append(f"تكاليف التشغيل الثابتة السنوية حتى {cap:,.2f} درهم.")
    if "rate_pct" in request["controls"]:
        rate = format(plan.controls.rate_pct.normalize(), "f")
        en.append(f"Discount rate {rate}%.")
        ar.append(f"معدل الخصم {rate}٪.")
    factors = request.get("factors", {})
    if "volume" in factors:
        frequency = sum(row.shipments for row in plan.lots)
        rate = format((factors["volume"] * 100).normalize(), "f")
        en.append(f"All volumes at {rate}% of plan · {frequency:,} shipments/year.")
        ar.append(f"كل الكميات عند {rate}٪ من الخطة · {frequency:,} شحنة سنويًا.")
    for key, label, label_ar in (
        ("materials", "Replacement unit costs", "تكاليف وحدة البدائل"),
        ("capacity", "Available project capacities", "الطاقة المتاحة للمشاريع"),
    ):
        if key in factors:
            rate = format((factors[key] * 100).normalize(), "f")
            en.append(f"{label} at {rate}% of plan.")
            ar.append(f"{label_ar} عند {rate}٪ من الخطة.")
    return " ".join(en), " ".join(ar)
