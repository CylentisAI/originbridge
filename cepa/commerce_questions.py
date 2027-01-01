"""Parse private commercial questions into a single, read-only transaction request.

Only explicit monetary amounts are accepted. A price, change in price, and
amount the buyer must retain are separate inputs. This module cannot resolve
or invent a supplier, evaluate a tariff, change an invoice or give consent.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

from cepa.commerce_ledger import LIMIT, cash, decimal
from cepa.quotes import normalize_text


def folded(text):
    # Leave the raw question intact for the authorised supplier resolver.
    clean = normalize_text(text).casefold().translate(str.maketrans(
        "أإآٱى’۰۱۲۳۴۵۶۷۸۹", "ااااي'0123456789"
    ))
    return re.sub(r"[\u0640\u064b-\u065f\u0670]", "", clean).strip(" .?!؟")


_CURRENCY = re.compile(
    r"(?<![^\W\d_])(?:a[. ]?e[. ]?d|dhs?|(?:uae )?dirhams?|درهما?|دراهم|د\. ?ا)"
    r"(?:\.(?![0-9]))?(?![^\W\d_])"
)
_OTHER = re.compile(
    r"\b(?:usd|eur|gbp|aud|inr|cny|cad|sar|qar|egp|mad|kwd|omr|bhd|jpy|us dollars?|"
    r"dollars?|euros?|pounds?|rupees?|riyals?|per ?cent|percent(?:age)?)\b"
    r"|[$£€₹¥%٪]|دولار|ريال|روبي|يورو|بالمئ|بالمائ|درهم مغربي"
)
_SCALE = {"k": 1000, "thousand": 1000, "الف": 1000, "الاف": 1000,
          "m": 10**6, "mn": 10**6, "million": 10**6, "مليون": 10**6, "ملايين": 10**6}
_WORDS = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split()
)}
_WORDS.update({word: n * 10 for n, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
)})
for _n, _options in enumerate((
    "صفر", "احد واحد واحدة احدي", "اثنين اثنان اثنتين اثنتان", "ثلاث ثلاثة", "اربع اربعة",
    "خمس خمسة", "ست ستة", "سبع سبعة", "ثمان ثمانية ثماني", "تسع تسعة", "عشر عشرة",
)):
    _WORDS.update(dict.fromkeys(_options.split(), _n))
for _n, _stem in enumerate(("عشر", "ثلاث", "اربع", "خمس", "ست", "سبع", "ثمان", "تسع"), 2):
    _WORDS.update({_stem + suffix: _n * 10 for suffix in ("ين", "ون")})
_WORDS.update({"مئة": 100, "مائة": 100, "مئتين": 200, "مائتين": 200, "مئتان": 200, "مائتان": 200})
for _n, _stem in enumerate(("ثلاث", "اربع", "خمس", "ست", "سبع", "ثمان", "تسع"), 3):
    _WORDS.update({_stem + suffix: _n * 100 for suffix in ("مئة", "مائة")})
_NUMERAL = re.compile(r"\b(?:و?(?:" + "|".join(_WORDS) + r")|hundred)\b")
_SCALE_WORD = re.compile(r"\b(?:million|thousand|مليون|ملايين|الف|الاف)\b")
_FIGURE = re.compile(
    r"(?<![\w.,])(?P<units>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?P<fraction>\.[0-9]{1,2})?"
    r"(?:\s*(?P<scale>" + "|".join(_SCALE) + r"))?(?!\w|[.,][0-9])"
)


def _literal(words):
    """Read one bounded 0–999 spoken coefficient. Reject malformed groups."""
    n = 0
    if len(words) >= 2 and words[1] == "hundred" and 1 <= _WORDS.get(words[0], 0) <= 9:
        n, words = 100 * _WORDS[words[0]], words[2:]
    elif _WORDS.get(words[0], 0) >= 100:
        n, words = _WORDS[words[0]], words[1:]
    if not words and n:
        return str(n)
    values = [_WORDS.get(w) for w in words]
    if len(values) == 1 and values[0] is not None and values[0] < 100:
        return str(n + values[0])
    if len(values) == 2 and None not in values:
        a, b = values
        if (words[0].isascii() and 20 <= a <= 90 and 1 <= b <= 9
                or not words[0].isascii() and 1 <= a <= 9 and 20 <= b <= 90):
            return str(n + a + b)
    raise ValueError("Ambiguous spoken amount.")


def _spoken(text):
    # Bind spelled-out numerals to a scale or adjacent currency. Never
    # convert arbitrary words such as "one" elsewhere in the question.
    groups = []
    for match in _NUMERAL.finditer(text):
        word = match[0]
        if word not in _WORDS and word.startswith("و"):
            word = word[1:]
        if groups and text[groups[-1][1]:match.start()] in (" ", " and ", "-", " و "):
            groups[-1][1] = match.end()
            groups[-1][2].append(word)
        else:
            groups.append([match.start(), match.end(), [word]])
    for start, end, words in reversed(groups):
        if text[:start].rstrip().endswith("¤") or text[end:].lstrip().startswith("¤") or (
                _SCALE_WORD.match(text[end:].lstrip())):
            text = text[:start] + _literal(words) + text[end:]
    return text


def _bind(text):
    """Return (value, semantic frame) with exactly one AED slot, or reject."""
    if "¤" in text or "@" in text or _OTHER.search(text):
        raise ValueError("One unambiguous AED amount required.")
    marked = _CURRENCY.sub(" ¤ ", text)
    marked = _spoken(" ".join(marked.split()))
    hits = list(_FIGURE.finditer(marked))
    if not hits:
        if re.search(r"\d|¤", marked) or _SCALE_WORD.search(marked):
            raise ValueError("Unclear amount.")
        return None, text
    if len(hits) != 1 or marked.count("¤") != 1:
        raise ValueError("One explicit AED amount required.")
    m = hits[0]
    left, right = marked[:m.start()].rstrip(), marked[m.end():].lstrip()
    if left.endswith("¤"):
        left = left[:-1].rstrip()
    elif right.startswith("¤"):
        right = right[1:].lstrip()
    else:
        raise ValueError("Currency and amount must be together.")
    frame = f"{left} @ {right}".strip()
    if (re.search(r"\d|[-−–+]\s*@|\b(?:minus|negative|between)\b|سالب|بين\s*@", frame)
            or _SCALE_WORD.search(frame)
            or re.search(r"\b(?:and|or|to|plus|و|او)\s*$", left) and _NUMERAL.search(left)
            or _NUMERAL.search(right) and re.match(r"(?:and|or|to|plus|و|او)\b|و[\u0620-\u064a]", right)):
        raise ValueError("Ambiguous or negative quantity.")
    amount = cash(decimal(m["units"].replace(",", "") + (m["fraction"] or "")) * _SCALE.get(m["scale"], 1))
    if amount > LIMIT:
        raise ValueError("Amount out of range.")
    return amount, frame


def aed_frame(text):
    """One explicit AED amount and the words that establish its role."""
    return _bind(folded(text))


def one_aed(text):
    return aed_frame(text)[0]


@dataclass(frozen=True)
class Question:
    kind: str
    amount: Decimal | None = None
    credit: bool = False
    annual: bool = False
    component: str | None = None
    anchor: str | None = None
    frequency: int | None = None
    buyer_minimum: Decimal | None = None


# Leave operational instructions, deadlines, documents, evidence and comparisons
# with their dedicated handlers. A bidder in a margin question is still resolved
# by the same current negotiation, including its most recent withdrawal.
_OTHER_TASK = re.compile(
    r"^(?:(?:please|kindly) )?(?:approve|revoke|accept|sign|send|pay|transfer|submit|place|confirm|"
    r"contact|ask|call|message|order|negotiate|اعتمد|ارسل|ادفع|وافق|اتصل|اطلب|تواصل|اشتر|فاوض)\b"
    r"|\b(?:expire[sd]?|expiration|expiry|validity|deadline|days?|weeks?|months?|withdraw\w*|"
    r"chase|contact|reach out|follow up|opt out|rank\w*|cheapest|fastest|best offer|"
    r"compare (?:the )?(?:suppliers?|offers?|quotes?)|versus|vs|which (?:supplier|bid|offer|quote)s?|"
    r"than (?:supplier )?[a-z]\b(?! (?:do|would|will|can)\b)|[a-z] (?:or|vs) [a-z]\b|evidence|documents?|permit|"
    r"invoices? (?:match|discrepancy|error)|missing|late|supplier (?:ranking|status)|replies?|"
    r"eligibility|qualif(?:y|ies)|rvc|hs code|investment|invest|payback|capital budget|"
    r"actual (?:outcome|results?|savings?)|reconcil\w*|تكليف|تواصل|تاريخ|ينتهي|مهلة|موعد|"
    r"ايام|يوم|اسبوع|انسحب|اعتذر|مستندات|وثائق|قارن|استثمار|التصنيع المحلي|وفر فعلي)\b"
)
_RECIPIENT = r"\b(?:customer|buyer|importer|client)s?\b"
_OUTWARD = re.compile(
    # Distinguish an instruction to reveal terms to a counterparty from a
    # private question about them ("show me" / "give my buyer a saving").
    r"\b(?:forward|send|write|message|share|copy|draft|email|text|pass on)\b.{0,70}" + _RECIPIENT
    + r"|\b(?:show|tell|give) (?:the |our |my |a )?" + _RECIPIENT
    + r"(?! (?:at least|a (?:saving|discount|better price)|more|less|extra|another|"
      r"\d|aed|dhs?|[\w-]+ (?:dirhams?|thousand))\b)"
    + r"|\b(?:show|tell|give) (?!me |us ).{0,58}\bto (?:the |our |my )?" + _RECIPIENT
    + r"|" + _RECIPIENT + r".{0,48}\b(?:copy|message|draft|email|text)\b"
    + r"|\b[وف]?س?(?:[اتني]?رسل|ارسال|اعرض|اطلع|اكتب|تكتب|خبر|شارك|قل ل|[اتني]?بلغ|اعط).{0,60}(?:مشتري|عميل|مستورد|زبون)"
)
_ALSO_ACT = re.compile(
    r"(?:\b(?:also|then|and|please|kindly|go ahead and)\s+|[,;]\s*)"
    r"(?:please )?(?:approve|authori[sz]e|sign|issue|submit|send|transfer|email|publish)\b"
    r"|(?:و|ثم |بعدها |[،؛]\s*)(?:اعتمد|وافق|وقع|اصدر|ارسل|انشر|حول)\b"
)
_BUYER = re.compile(r"\b(?:(?:buyer|customer|client|importer)s?|landed)\b|مشتري|مستورد|عميل|زبون|تكلفة الوصول")
_SAVING = re.compile(
    r"\b(?:sav(?:e[sd]?|ings?)|gains?|better off|ahead|minimum|floor|retain|keep[s]?|leave|leaving|"
    r"preserve|protect|at least|benefit)\b|يوفر|وف[رّ]|توفير|يستفيد|علي الاقل|احتفظ|حد ادني"
)
_SELL = re.compile(r"\b(?:sell(?:ing)?|sale|invoice|charge|(?:i|we) quote|my price|our price|repric(?:e[ds]?|ing))\b"
                   r"|سعر(?:ي|نا| البيع)|فاتور|ابيع")
_PRICE = re.compile(r"\b(?:price|charge|invoice|quote|sell|repric(?:e[ds]?|ing))\b|سعر|فاتور|ابيع")
_RISE = re.compile(
    r"\b(?:rais(?:ed?|ing)|increas(?:ed?|ing)|higher|lift|uplift|add(?:ed|ing)?|price (?:goes )?up|another|"
    r"put .{0,20} up|bump|extra|hike|mark up|put up|charge more|more can (?:i|we) charge)\b"
    r"|ارفع|نرفع|رفعت|رفعنا|رفع السعر|رفع سعر|زيادة|ازيد|ازود|نزود|زدت|زودت|عليت|نزيد|اضيف|نضيف"
)
_FALL = re.compile(
    r"\b(?:reduced?|reduction|discount(?:ed|ing)?|cut|decreased?|lower(?:ed)?|off (?:the |my |our )?(?:selling )?(?:price|invoice)|"
    r"knock off|drop|cheaper|less)\b|خصم|اخفض|اخفضت|خفضت|انقص|نقصت|نزلت|انزل|تخفيض"
)
_ROOM = re.compile(
    r"\b(?:how (?:much|high|far)|room|headroom|price ceiling|maximum|most|highest|could i charge|"
    r"at most|what (?:can|could|should) (?:i|we) charge|up to)\b|كم|مجال|اقصي|اعلي|حد الزيادة"
)
_RETAIN = re.compile(
    r"\b(?:profit(?:s|ability)?|margins?|earn|earnings|mak(?:e|ing) (?:any )?money|money do (?:i|we)|"
    r"(?:do|will|would|can) (?:i|we) (?:actually |really |still )?(?:make|earn|gain|keep|take home|get out)|"
    r"(?:i|we) (?:lose|losing) money|worth to (?:me|us)|(?:costly|expensive) (?:is it )?for (?:me|us)|"
    r"benefit split|price split|share of (?:the )?saving|cost of switching|negotiated price|"
    r"(?:my|our) (?:own )?(?:gain|cut|take|share|upside|pocket)|take home|out of pocket|"
    r"(?:what|how much) (?:do|would|will|can) (?:i|we) (?:actually |really )?get "
    r"(?:if|from|with|for|by|out of)|in it for (?:me|us))\b"
    r"|اربح|نربح|اكسب|نكسب|هامش|ربحي|ربحنا|ربح المصد|صافي الربح|تقاسم الوف|توزيع الوف|"
    r"تكلفة تبديل|يطلع (?:لي|لنا)|يبقي (?:لي|لنا)|يبقيلي|يدخل جيب|جيبي|نصيبي|نصيبنا"
)
_ALLOCATION = re.compile(
    r"\b(?:who(?:'s| is)? (?:actually |really )?(?:benefits?|gets?|keeps?|pocket\w*|saves?|gains?|"
    r"captures?|takes?)|(?:buyer|customer|importer) (?:get|pocket|keep)|"
    r"who pays (?:for )?(?:the )?(?:premium|extra|switch)|(?:i|we) pay (?:for )?(?:the )?(?:premium|fix)|"
    r"where (?:does|will|would) (?:the )?(?:money|savings?|benefit) (?:go|end up))\b"
    r"|(?:من|مين) (?:هو )?(?:ال)?(?:مستفيد|يستفيد|يربح|ياخذ|يكسب)|جيب المستورد|جيب المشتري"
)
_RECOVER = re.compile(
    r"\b(?:break[ -]?even|cost recovery|supplier premium|cover (?:my|our|the) (?:costs?|premium|extra|switch)|"
    r"(?:recover|recoup|make back|offset) (?:my |the |our )?(?:additional |extra )?(?:costs?|premium|outlay))\b"
    r"|التعادل|استرداد التكلفة|استرجع (?:التكلفة|تكلفتي)|اغطي (?:التكلفة|تكلفتي|الزيادة)"
)
_CREDIT = re.compile(
    r"\b(?:letter of credit|documentary credit|l/?c|(?:buyer|customer|importer)'?s? credit|"
    r"(?:the|this|current|existing) credit|credit (?:ceiling|limit|amendment|cover))\b|الاعتماد(?: المستندي)?"
)
_CREDIT_ROOM = re.compile(
    r"\b(?:headroom|room|most|maximum|highest|farthest|how (?:much|far|high)|without (?:an? )?amend\w*|"
    r"within (?:the|my|this|our)|biggest|limit on)\b|كم|حد الزيادة|مجال|اقصي|اعلي|دون تعديل"
)
_FIXED = re.compile(
    r"\b(?:unchanged|same|current|existing|original) (?:selling |invoice )?(?:price|amount)\b"
    r"|\b(?:invoice|price) (?:flat|fixed|unchanged)\b"
    r"|\b(?:without|don't|do not|no) (?:any )?(?:chang(?:e|ing)|rais(?:e|ing)|increas(?:e|ing)|"
    r"reprice|repricing|move|price (?:change|increase))\b"
    r"|\b(?:invoice|price) (?:doesn't|does not|won't|will not) (?:change|move|increase)\b"
    r"|(?:ما غيرت|ما رفعت|لم اغير|لم ارفع|دون تغيير|بنفس السعر|السعر الحالي)"
)
_ANNUAL = re.compile(r"\b(?:annual(?:ly)?|yearly|per year|each year|a year|over the year)\b|سنويا|سنوي|في السنة")
_RISKY = re.compile(
    r"\b(?:per (?:unit|item|bottle|piece)|each (?:item|bottle|piece)|unit price|"
    r"supplier(?:'s)? (?:price|cost|quote)|exchange rate|plus (?:vat|tax)|commission|"
    r"paid upfront|rebat\w*|partial payment|price per|per carton|plus (?:insurance|freight|charges|delivery)|"
    r"excluding (?:tax|freight|delivery|charges)|or by|by or to|or (?:more|less|higher|lower))\b"
    r"|سعر المورد|للوحدة|للقطعة|عمولة"
)
_BARE = re.compile(r"\b(?:can (?:i|we) do|buyer said|what about|how about|العميل قال|ينفع|ممكن)\b")
_AT_PRICE = re.compile(
    r"\b(?:price|charge|invoice|quote|sell(?: it)?|sell at|price of|reprice|bill|make it)"
    r"(?: (?:of|at|to|for|total of|would be|is|(?:the |my |our )?(?:buyer|customer|importer|client)))? @"
    r"|\b(?:to|at) @|(?:بسعر|السعر الي|السعر علي|فاتورتي الي|سعري الي|ابيع ب|بسعر بيع|فاتورة ب) ?@"
)
_MOVEMENT = re.compile(
    r"\b(?:by|increase|raise|uplift|discount|cut|reduction|add|adding|another|extra|up|down|"
    r"higher|lower|more|less|bump|off|decrease|deduct|knock off)(?: (?:of|an extra))? @"
    r"|@ (?:more|less|extra|off|higher|lower|on (?:to )?(?:my |the )?(?:invoice|price))\b"
    r"|(?:بمقدار|بقيمة|بمبلغ|ب|خصم|زيادة) ?@|@ (?:زيادة|خصم)"
)
_PRICE_DIFFERENCE = re.compile(
    r"\b(?:charge|bill|invoice)(?: (?:the |my |our )?(?:client|customer|buyer|importer))?"
    r" @ (?:more|less|higher|lower|extra)\b"
)
_SAVED = re.compile(
    r"\b(?:saves?|savings?|keep|keeps|retain|retains|protect|preserve|minimum|at least|"
    r"floor|better off|ahead)(?: (?:of|by|at least|a minimum of|about))? @"
    r"|@ (?:better off|ahead|of (?:the )?(?:savings?|benefit)|in savings?|savings?|to save)\b"
    r"|(?:يوفر|يوفرون|وفر|توفير|الاقل|ادني|لا يقل عن|ترك) ?@|@ (?:من (?:الوفر|التوفير)|وفر|علي الاقل|توفير)"
)
_BOTH = re.compile(r"\b(?:supplier|vendor|bidder|seller|offer|bid|quote)\b|مورد|عرض")
_COUNTEROFFER = re.compile(
    r"\b(?:supplier|vendor|bidder|manufacturer)\b.{0,24}\b(?:raises?|increases?|charges?|asks?|quotes?)\b"
    r"|\b(?:i|we) (?:pay|paid|spend|absorb|cover)\b.{0,26}@"
    r"|\b(?:i|we) (?:need to |want to |must |can |could |would |should )?(?:save|keep|retain|earn|make)\b.{0,12}@"
    r"|@ (?:to|for) (?:the |my |our )?(?:supplier|vendor)\b"
    r"|(?:المورد.{0,18}(?:طلب|رفع|يطالب)|ادفع|ندفع|اربح|اكسب|احتفظ لنفسي).{0,16}@"
)
_NO_DIRECTION = re.compile(
    r"\b(?:rais(?:ed?|ing)|increas(?:ed?|ing)|lift|bump|discount(?:ed)?|cut|reduced?|lower(?:ed)?|drop)"
    r" (?:the |my |our |this )?(?:selling )?(?:price|invoice|charge|bill) @"
)



# The amount's subject and polarity must be settled before deciding whether
# a movement belongs on the revenue side of the ledger. A word like “extra”
# says nothing about who pays. Treat a change in commercial terms separately.
_INCOTERM = re.compile(r"\b(?:exw|fca|cpt|cip|dap|dpu|ddp|fas|fob|cfr|cif)\b", re.I)
_NEGATED = re.compile(
    r"\b(?:(?:do|does|did|would|should|could|will|can|is|are|have|has) not|"
    r"(?:do|does|did|would|should|could|wo|ca|is|are|have|has)n't|cannot|"
    r"never|refus\w*|reject\w*|declin(?:e|ed|es|ing)|unwilling|without|no|not)\b"
    r"|\b(?:لا |لن |لم |رفض|يرفض|ما (?:ابي|ابغي|بدي|اريد|راح|اقدر)|بدون|دون )"
)
_NO_MOVE = re.compile(
    r"\b(?:rais\w*|increas\w*|chang\w*|reduc\w*|ris[ei]\w*|lift\w*|cut\w*|"
    r"discount\w*|decreas\w*|reprice|repricing|higher|lower|pay(?:ing)? more)\b"
    r"|رفع|ارفع|نرفع|الزيادة|زيادة|ازيد|تغيير|اخفض|تخفيض|خصم|ادفع"
)
# Split only on clause boundaries. A negated instruction in a different
# sentence must not accidentally certify a change in this one.
_BOUNDARY = re.compile(r"[!?؟;؛\n]|\.(?!\d)|\b(?:but|instead of|however|rather than|ولكن|لكن|بدلا من)\b")
_COST_COMPONENTS = {
    "freight": re.compile(r"\b(?:freight|shipping|carriage|haulage|ocean freight)\b|تكلفة النقل|الشحن|اجور النقل"),
    "insurance": re.compile(r"\binsurance\b|تامين الشحن|التامين"),
    "certification_aed": re.compile(r"\b(?:certification|certificates?|documentation|documentary fees?)\b|"
                                    r"التصديق|اصدار الشهادة|تكلفة الشهادة|رسوم الشهادة|الشهادات"),
    "setup_aed": re.compile(r"\b(?:set[ -]?up|installation)\b|تكلفة الاعداد|رسوم الاعداد|التركيب"),
    "tooling_aed": re.compile(r"\b(?:tooling|moulds?|molds?)\b|القوالب|قوالب"),
    "manufacturing_aed": re.compile(r"\b(?:manufacturing|production|assembly|labou?r|processing) (?:costs?|expense|fees?)\b"
                                    r"|تكلفة (?:التصنيع|الانتاج|العمالة)"),
}
_SOURCE_MONEY = re.compile(
    r"\b(?:suppliers?|vendors?|bidder|packaging|cartons?|bottles?|raw materials?|components?|inputs?)\b"
    r"|المورد|موردي|التوريد|العبو|التغليف|الكرتون|المادة الخام|الزجاجات|القوارير"
)
_COST_EFFECT = re.compile(
    r"\b(?:costs? (?:me|us)|how much|what (?:if|would|will)|(?:we|i) (?:pay|owe|have to pay|must pay)|"
    r"impact|affect|effect|deal|profitable|commercially viable|economics)\b"
    r"|كم|يكلف|سندفع|ادفع|ندفع|علينا دفع|تؤثر|يؤثر|ربحي|ارباح|الصفقة"
)
_UNBOUND_COST = re.compile(
    r"\b(?:costs? (?:me|us|another|an extra|more|less|went|rose)|expenses?|fees?|"
    r"overheads?|duty (?:went|goes|rose|rises|increase)|logistics|surcharge|taxes?|customs clearance|"
    r"i pay|we pay|we spend|i spend|premium|payment terms?|charged me|commission|it costs?)\b"
    r"|نفقات|مصاريف|تكلفتي|التكاليف|رسوم اضافية|ادفع|دفعت|ضريبة|يكلفني"
)
_COST_UP = re.compile(
    r"\b(?:rais\w*|ris(?:e[sd]?|ing|en)|rose|increas\w*|higher|up|more|extra|another|"
    r"additional|added|add|dearer|went up|surcharge)\b|زاد|تزيد|ارتفع|اغلي|زيادة|اضافي|رفع"
)
_COST_DOWN = re.compile(
    r"\b(?:less|lower\w*|reduc\w*|cut|down|decreas\w*|cheaper|fell|falls?|falling|drop\w*|discount\w*)\b"
    r"|انخفض|نقص|قل سعر|تراجع|ارخص|خصم"
)
_AMOUNT_TOTAL = re.compile(r"\b(?:to|at|total of|now|is now|is|for a total of) @|(?:الي|اصبح|صار) ?@")
_UNIT_COST = re.compile(r"\b(?:per|each|unit price|a piece|a bottle|by volume)\b|(?:لكل|للوحدة|للقطعة|للعبوة)")
_BUYER_PAYS = re.compile(r"(?:\b(?:buyer|customer|client|importer)\b.{0,20}\bpay\w*\b|"
                         r"\b(?:sell|invoice|bill|charge)\b.{0,16}\b(?:buyer|customer|client|importer)\b"
                         r"|يدفع (?:ال)?(?:عميل|مشتري|مستورد))")
_SELLING_CHANGE = re.compile(r"\b(?:my|our|selling|export|sale|invoice|customer|buyer) price\w*\b|"
                             r"\b(?:we|i) (?:raise|increase|reduce|charge|sell)|سعر البيع|سعري|فاتورتي")


def _rejected_change(raw):
    text = re.sub(r"\b(?:no|not) (?:more|less) than\b|\bno later than\b|لا يقل عن|لا يتجاوز", "", raw)
    for part in _BOUNDARY.split(text):
        # Negation must bind to a price or payment proposal. A separate
        # "without amending the LC" is a financing constraint.
        part = re.sub(r"\bwithout (?:changing|amending|exceeding|breaching|increasing|updating)"
                      r" (?:my |the |our |existing )*(?:lc|l/c|credit|letter of credit)\b", "", part)
        negative = _NEGATED.search(part)
        if not negative:
            continue
        if (_NO_MOVE.search(part) or _BUYER_PAYS.search(part) or _SELLING_CHANGE.search(part)
                or _PRICE.search(part) and _BUYER.search(part)
                or re.search(r"\b(?:won't|declined|refused|refuses|rejects|rejected|not) (?:to )?"
                             r"(?:pay|accept|offer|cover|agree|agreeing|allow)\b|لن يدفع|رفض دفع", part)):
            return True
    return False


_COST_ITEM = r"(?:suppliers?|vendors?|bids?|offers?|quotes?|estimates?|cost|price|source|(?:raw )?materials?|packaging|bottles?|cartons?|inputs?|components?)"
_ORIGINAL_PRICE = re.compile(
    r"\b(?:original|baseline|old|previous) " + _COST_ITEM + r"\b"
    r"|الاصلي|السابق|القديمة|القديم"
)
_OFFER_PRICE = re.compile(
    # "New packaging costs X extra" can be relative to either the old
    # bill or the offer. A changed price or a named offer resolves the base.
    r"\b(?:proposed|replacement|quoted|latest|selected) " + _COST_ITEM + r"\b"
    r"|\b(?:current|new) (?:supplier|bid|offer|quote|estimate|cost|price)\b"
    r"|\b(?:price|cost) of (?:the |our )?new " + _COST_ITEM + r"\b"
    r"|\bon top of\b|العرض الحالي|السعر المقترح|المورد الجديد|فوق العرض"
    r"|(?:سعر|تكلفة) (?:العبو(?:ة|ات)|الزجاجات|القوارير|الكرتون|التغليف|المواد) (?:الجديد|المقترح|البديل)"
)
_SALE_PERCENT = re.compile(
    r"(?<![\w.,+\-])(?P<rate>\d{1,2}(?:\.\d{1,4})?)\s*(?:%|٪|percent\b|per cent\b|بالمئة|بالمائة)"
)
_FREQUENCY = re.compile(
    r"(?:\b(?:over|in|on|for|across|with|between)\s+|(?:خلال|في|علي|لعدد) )"
    r"(\d{1,6}|[a-z\u0621-\u064a]+) (?:identical |equal )?(?:orders?|shipments?|loads?|شحنة|شحنات|طلبات)\b"
)
_COUNT = re.compile(r"\b(?:orders?|shipments?|loads?|شحنة|شحنات|طلبات)\b")


def _annual_floor(raw, credit):
    """An annual floor can be allocated to equal lots. Keep the rounding conservative."""
    if not _BUYER.search(raw) or not _SAVING.search(raw):
        return None
    if _NEGATED.search(raw) or _RISKY.search(raw) or _UNBOUND_COST.search(raw) or _SOURCE_MONEY.search(raw):
        return None
    if re.search(r"\beach\b(?! year)|\bper (?!year)|للشحنة|لكل شحنة|(?:after|before) (?:tax|freight)", raw):
        return None
    quantity = _FREQUENCY.search(raw)
    count = None
    if quantity:
        label = quantity[1]
        count = int(label) if label.isdecimal() else _WORDS.get(label)
        if not count or not 1 <= count <= 100000:
            return None
        raw = raw[:quantity.start()] + " " + raw[quantity.end():]
    if _COUNT.search(raw):
        return None
    try:
        amount, frame = _bind(raw)
    except (ArithmeticError, ValueError):
        return None
    if amount is None or not _SAVED.search(frame) or _COUNTEROFFER.search(frame):
        return None
    return Question("credit_cap" if credit and _CREDIT_ROOM.search(raw) else "protect",
                    amount, credit=credit, annual=True, frequency=count)


def _sale_percentage(raw, buyer, selling, credit):
    """Percent discounts on a sale are different from shares of the saving."""
    match = _SALE_PERCENT.search(raw)
    if not match:
        return None
    frame = raw[:match.start()] + " @ " + raw[match.end():]
    frame = " ".join(frame.split())
    if (not (buyer or selling) or _SOURCE_MONEY.search(frame) or _SAVING.search(frame)
            or _RISKY.search(frame) or _NEGATED.search(frame) or _UNBOUND_COST.search(frame)
            or any(rx.search(frame) for rx in _COST_COMPONENTS.values())
            or _OTHER.search(frame) or _CURRENCY.search(frame) or _SCALE_WORD.search(frame)
            or _NUMERAL.search(frame) or re.search(r"\d|[-−–+]\s*@|\bor\b|او |@.*(?:tax|margin) rate", frame)):
        return None
    if not re.search(r"(?:@ (?:price |buyer |sales? )?discount\b|"
                     r"\bdiscount (?:of |by )?@|(?:sell(?:ing)? price|invoice|(?:my|our|the) price)(?: up| down)? by @|"
                     r"(?:خصم(?: (?:بنسبة|قدره))?|(?:سعر البيع|سعري|السعر) بنسبة) @)", frame):
        return None
    up, down = bool(_RISE.search(frame)), bool(_FALL.search(frame))
    if up == down:
        return None
    value = decimal(match["rate"])
    return Question("percent", -value if down else value, credit=credit)


def _cost_question(frame, amount, annual):
    """Bind a *single* cost change. Anything undirected stays a question."""
    focus = next((s.strip() for s in _BOUNDARY.split(frame) if "@" in s), frame)
    kinds = [key for key, rx in _COST_COMPONENTS.items() if rx.search(focus)]
    source = bool(_SOURCE_MONEY.search(focus))
    if not (kinds or source or _UNBOUND_COST.search(focus)):
        return None
    if _BUYER_PAYS.search(focus) and not (kinds or source):
        return None
    if (source and not kinds and _SAVED.search(focus) and _BUYER.search(focus)
            and re.search(r"\b(?:take|choose|accept|use|with|pick|using|choose|go with) (?:supplier |bidder |vendor )?"
                          r"[a-z]\b|(?:اخترت|اخترنا|مع) (?:المورد|مورد)", focus)
            and not (_RISKY.search(frame) or _COUNTEROFFER.search(frame))):
        return None
    if (_SELLING_CHANGE.search(focus) or _BUYER_PAYS.search(focus) or _SAVED.search(focus)
            or _RISKY.search(frame) and not (source and re.search(r"supplier(?:'s)? (?:price|cost)|سعر المورد", frame))):
        return Question("clarify_role")
    # Never silently bind an unspecified counteroffer, unit price or allowance
    # to a complete order. A stated change to supplier cost can be illustrated.
    if source and not kinds and (
        (re.search(r"\b(?:offers?|bids?)\b", focus) and not _OFFER_PRICE.search(focus))
        or re.search(r"@ (?:to|for) (?:the |my |our )?(?:supplier|vendor)\b", focus)
    ):
        return Question("clarify_role")
    if (len(kinds) > 1 or annual or _UNIT_COST.search(focus) or _AMOUNT_TOTAL.search(focus)
            or re.search(r"\b(?:net|including|excluding|inclusive|either|or|plus)\b|شامل|بالاضافة", focus)
            or _NEGATED.search(focus)):
        return Question("cost_scope")
    up, down = bool(_COST_UP.search(focus)), bool(_COST_DOWN.search(focus))
    if up == down or not (kinds or source):
        return Question("cost_scope")
    if source and not kinds and re.search(r"\b(?:charges?|quoted|pay)\s+@(?:\s|$)", focus) and not re.search(
            r"@ (?:more|less|higher|lower|extra)\b", focus):
        return Question("cost_scope")
    key = kinds[0] if kinds else "source"
    anchor = None
    if key == "source":
        original, offer = bool(_ORIGINAL_PRICE.search(focus)), bool(_OFFER_PRICE.search(focus))
        if original and offer:
            return Question("cost_scope")
        if original:
            anchor = "original"
        elif offer or re.search(
                r"\b(?:raised?|increas\w*|rais\w*|rises?|fell|falls?|falling|went|drop\w*|decreas\w*|cut|reduc\w*)\b"
                r"|زاد|انخفض|ارتفع|رفع|نقص|تراجع", focus):
            anchor = "offer"
    return Question("cost", -amount if down else amount, component=key, anchor=anchor)


_BENEFIT = re.compile(
    r"\b(?:benefits?|upside|gains?|savings?|surplus)\b|(?:ال)?(?:وفر|توفير|منفع[ةه]|مكاسب|منافع)"
)
_DIVIDE = re.compile(
    r"\b(?:split|divide|allocate|distribute|apportion|each get|equal shares?)\b"
    r"|تقاس|نتقاسم|اقتسام|نقتسم|قسم|تقسيم|نوزع|توزيع|مناصفة|بالتساوي|(?:نص|نصف) ب(?:ال)?نصف?"
)
_EQUAL = re.compile(
    r"\b(?:equally|evenly|in half|down the middle|half each|half and half|equal (?:shares?|split)|"
    r"fifty[- ]fifty|half apiece)\b|مناصفة|بالتساوي|نص بنص|نص بالنص|نصف بنصف|نصف بالنصف|النصف لكل"
)
_RATIO = re.compile(r"(?<![\w.,+\-])([0-9]{1,3})\s*[:/–-]\s*([0-9]{1,3})(?!\w|[.,][0-9])")
_PERCENT = r"(?P<percent>[0-9]{1,3}(?:\.[0-9]{1,4})?)\s*(?:%|٪|percent|per cent|بالمئة|بالمائة)"
_PERCENT_TO = re.compile(
    r"(?<![\w.,+\-])و?" + _PERCENT +
    r"\s*(?:(?:to|for) (?:the |our |my )?)?"
    r"(?P<party>buyer|client|customer|importer|me|us|exporter|seller|لي|لنا|للمصدر|للبائع|للمشتري|للعميل|للمستورد|للزبون)\b"
)
_PARTY_KEEPS = re.compile(
    r"\b(?P<party>i|we|buyer|client|customer|importer|exporter|seller) "
    r"(?:(?:would|can|should|could) )?(?:keeps?|gets?|takes?|retains?|receives?) (?:the other |the remaining )?"
    + _PERCENT
)
_PERCENT_GRANT = re.compile(
    r"\b(?:i|we) (?:give|leave|allocate) (?:my |the |our )?(?:buyer|client|customer|importer) "
    r"(?P<buyer>[0-9]{1,3}(?:\.[0-9]{1,4})?\s*(?:%|percent|per cent)) "
    r"(?:of )?(?:the |our )?(?:combined |net )?(?:savings?|benefits?|gains?) "
    r"(?:and|while) (?:(?:i|we) )?(?:keep|retain|take) (?:the other |the remaining )?"
    r"(?P<seller>[0-9]{1,3}(?:\.[0-9]{1,4})?\s*(?:%|percent|per cent))(?![\w%])"
)
_ARABIC_GRANT = re.compile(
    r"\b(?:اعطيت|اعطينا|اعطي|نعطي|اترك|نترك) (?:لل|ال)?(?:مشتري|عميل|مستورد|زبون) "
    r"(?P<buyer>[0-9]{1,3}(?:\.[0-9]{1,4})?\s*(?:%|٪|بالمئة|بالمائة)) "
    r"(?:من )?(?:ال)?(?:وفر|توفير|منفعة|مكاسب) و(?:اخذت|اخذنا|اخذ|ناخذ|احتفظت|احتفظ|نحتفظ) ب? ?"
    r"(?P<seller>[0-9]{1,3}(?:\.[0-9]{1,4})?\s*(?:%|٪|بالمئة|بالمائة))(?![\w%])"
)
_SHARE_VALUE = re.compile(
    r"\bshare (?=(?:(?:the|our|additional|combined|net|gross|duty) )*(?:savings?|benefits?|gains?|"
    r"(?:aed|dhs?)\s*[0-9][0-9.,]*|[0-9][0-9.,]*\s*(?:aed|dhs?|dirhams?))\b)"
)
_GROSS = re.compile(r"\b(?:gross|duty|tariff|customs|levy|tax|vat)\b|رسم|رسوم|تعرفة|جمارك|جمرك|ضريب")
_OTHER_SHARE = re.compile(
    r"\b(?:bank|agent|broker|carrier|partner|third party|investor|staff|employees?|buyers|importers|"
    r"customers|clients|dividend|shipment volumes?|year|quarter|monthly|anniversary)\b"
    r"|البنك|المصرف|الوكيل|الوسيط|الناقل|الطرف الثالث|الشريك|المستثمر|الموظفين|المشترين|العملاء|ربع سنوي|شهر|سنة|عام"
)
_UNRESOLVED = re.compile(
    r"\b(?:instead|or|either|unless|except|rather than|approximately|roughly|about|between prices|"
    r"no more than|at most|less than|more than|up to|per (?:order|sale|shipment))\b"
    r"|\b(?:او|الا اذا|بدلا|تقريبا|حوالي|اكثر من|اقل من|بحد اقصي|لكل شحنة)\b"
)


def _allocation(raw, credit):
    """Return an exporter percentage only for an identified split of the net benefit."""
    ratio = _RATIO.search(raw)
    equal = _EQUAL.search(raw)
    divide = _DIVIDE.search(raw)
    labels = len(re.findall(r"%|٪|percent|per cent|بالمئة|بالمائة", raw)) == 2
    if not (divide or equal or ratio or labels) or not (
            _BENEFIT.search(raw) or divide and ratio and _BUYER.search(raw)):
        return None
    if not (equal or ratio or re.search(r"\d|%|٪", raw)):
        return None
    unclear = Question("clarify_role", component="allocation")
    if (not _BUYER.search(raw) or not _BENEFIT.search(raw) or _GROSS.search(raw) or _OTHER_SHARE.search(raw)
            or _NEGATED.search(raw) or _FIXED.search(raw)
            or _RISKY.search(raw) or _UNRESOLVED.search(raw) or _UNBOUND_COST.search(raw)
            or _CURRENCY.search(raw) or _SOURCE_MONEY.search(raw) or _ANNUAL.search(raw)
            or any(rx.search(raw) for rx in _COST_COMPONENTS.values())):
        return unclear
    if ratio:
        remainder = raw[:ratio.start()] + " " + raw[ratio.end():]
        # Unlabelled unequal shares have no reliable ordering.
        if not (0 < int(ratio[1]) == int(ratio[2])) or equal:
            return unclear
        share = Decimal(50)
    elif equal:
        remainder = _EQUAL.sub(" ", raw, count=1)
        share = Decimal(50)
    else:
        shares = {}
        remainder = raw
        for pattern in (_PARTY_KEEPS, _PERCENT_TO):
            for item in pattern.finditer(remainder):
                party = "buyer" if _BUYER.search(item["party"]) else "exporter"
                if party in shares:
                    return unclear
                shares[party] = decimal(item["percent"])
            remainder = pattern.sub(" ", remainder)
        if len(shares) != 2 or sum(shares.values()) != 100:
            return unclear
        share = shares["exporter"]
    if (re.search(r"\d|%|٪|\b(?:half|third|percent|ratio of)\b|نصف|ثلث", remainder)
            or _OTHER.search(remainder) or _NUMERAL.search(remainder) or _SCALE_WORD.search(remainder)):
        return unclear
    return Question("share", share, credit=credit)


# Separate explicit amounts at semantic breaks, never in an amount's digits.
_LINK = re.compile(
    r"[،؛;؟!?]|[,.](?!\d)|\b(?:and|but|while|whilst|yet|if|with|provided|so that|will|can|would|could|"
    r"اذا|لو|هل|مع|بشرط|حتي|بحيث|لكي)\b|\b(?=leaving\b)|(?<!\w)و(?=[\u0620-\u064a])"
)
_BUYER_FLOOR = re.compile(
    r"\b(?:sav(?:e|ing)|leav(?:e|ing)) (?:them|him|her|(?:my |the |our )?(?:customer|buyer|client|importer))"
    r" (?:at least |a minimum of )?@|"
    r"(?:وفر|توفير|يوفر|اوفر|نوفر|يبقي|اخلي|اترك) (?:لهم|له|للمشتري|للعميل|للمستورد|للزبون) (?:علي الاقل )?@|"
    r"(?:يوفر|يحتفظ|يستفيد) (?:ال)?(?:مشتري|عميل|مستورد|زبون) (?:ب|علي الاقل )? ?@"
)
_THEM = re.compile(r"\b(?:them|they|their|her|him|he|she)\b|(?:لهم|لها|له)\b")
_SAVING_OBJECT = re.compile(
    r"\b(?:sav(?:e[sd]?|ings?)|better off|ahead|retain[s]?|keep[s]?|leave|leaving|benefit)\b"
    r"|وفر|توفير|يستفيد|يحتفظ|يبقي|اخلي|اترك"
)
_OWNER_TARGET = re.compile(
    r"\b(?:my|our|exporter'?s?|seller'?s?) (?:own )?(?:savings?|benefit|floor|minimum)|"
    r"\b(?:i|we) (?:still )?(?:keep|save|retain|earn|receive)\s+@|(?:لي|لنا|للمصدر)\s*@"
)


def _price_and_floor(raw, credit):
    """One selling price proposal and one distinct, minimum buyer saving.

    Each amount has its own currency, subject and direction. The price clause
    uses the same single-value parser, including the distinction between a
    total invoice and an increment. A second number never becomes a price by
    position. An alternative, cost, bare number or conflicting reading holds.
    """
    if not (_PRICE.search(raw) or _SELL.search(raw) or _BUYER_PAYS.search(raw)):
        return None
    percent = list(_SALE_PERCENT.finditer(raw))
    currencies = list(_CURRENCY.finditer(raw))
    if not currencies or len(currencies) + len(percent) != 2:
        return None
    unclear = Question("clarify_role", component="pair")
    raw = re.sub(r"\b(?:not|no) less than\b", "at least", raw)
    raw = re.sub(r"(?:ما )?لا يقل عن", "علي الاقل", raw)
    if (_NEGATED.search(raw) or _FIXED.search(raw) or _ANNUAL.search(raw) or _OTHER.search(_SALE_PERCENT.sub("", raw))
            or _UNRESOLVED.search(raw) or _SOURCE_MONEY.search(raw) or _UNBOUND_COST.search(raw)
            or _RISKY.search(raw) or _OWNER_TARGET.search(raw)
            or any(rx.search(raw) for rx in _COST_COMPONENTS.values())):
        return unclear
    markers = sorted([*_CURRENCY.finditer(raw), *_SALE_PERCENT.finditer(raw)], key=lambda m: m.start())
    separators = list(_LINK.finditer(raw, markers[0].end(), markers[1].start()))
    if len(separators) > 12:
        return unclear
    answers = set()
    for link in separators:
        left, right = raw[:link.start()].strip(), raw[link.end():].strip()
        for price, saving in ((left, right), (right, left)):
            if not (_BUYER.search(saving) or _BUYER.search(price) and _THEM.search(saving)
                    or _BUYER_PAYS.search(price) and re.match(r"(?:still )?(?:saves|keeps|retains)\b", saving)):
                continue
            try:
                floor, frame = _bind(saving)
            except (ValueError, ArithmeticError):
                continue
            if (floor is None or not _SAVING_OBJECT.search(frame)
                    or not (_SAVED.search(frame) or _BUYER_FLOOR.search(frame))
                    or _OWNER_TARGET.search(frame) or _BUYER_PAYS.search(frame)
                    or _COUNTEROFFER.search(frame)):
                continue
            if not (_PRICE.search(price) or _SELL.search(price) or _BUYER_PAYS.search(price)):
                continue
            sale = request(price)
            if sale and sale.kind in {"price", "change", "percent"}:
                answers.add(Question(sale.kind, sale.amount, credit=credit, buyer_minimum=floor))
    return answers.pop() if len(answers) == 1 else unclear


def request(text, *, split=False):
    """Classify an exporter question without inferring a missing financial instruction."""
    raw = folded(text)
    if raw and len(raw)<=3000 and _INCOTERM.search(raw) and (
            _RETAIN.search(raw) or _SAVING.search(raw) or re.search(r"\b(?:terms|compare|switch|incoterms?)\b|قارن", raw)
    ) and not re.match(r"^(?:send|accept|approve|pay|submit|ارسل|اعتمد|ادفع)\b",raw):
        if _OUTWARD.search(raw):
            return Question("private")
        return Question("terms", component=" ".join(dict.fromkeys(x.upper() for x in _INCOTERM.findall(raw))))
    if not raw or len(raw) > 3000 or _OTHER_TASK.search(raw):
        return None
    # A complete allocation of the savings names amounts for both parties,
    # not an instruction to disclose the calculation. Preserve the rest of
    # the question, including any separate request to send or approve.
    for pattern in (_PERCENT_GRANT, _ARABIC_GRANT):
        raw = pattern.sub(r"buyer keeps \g<buyer> of the savings and i keep \g<seller>", raw)
    if _EQUAL.search(raw) or _RATIO.search(raw):
        raw, share_word = _SHARE_VALUE.subn("divide ", raw)
        if share_word and _CURRENCY.search(raw) and _BUYER.search(raw) and not _OUTWARD.search(raw):
            return Question("clarify_role", component="allocation")
    if _OUTWARD.search(raw):
        return Question("private")
    buyer, saving = bool(_BUYER.search(raw)), bool(_SAVING.search(raw))
    owner = bool(_RETAIN.search(raw)) or (
        bool(re.search(r"\b(?:do|would|can|will) (?:i|we) save\b|كم (?:اوفر|نوفر)", raw))
        and any(rx.search(raw) for rx in _COST_COMPONENTS.values())
    )
    sharing = bool(_ALLOCATION.search(raw)) and bool(
        buyer or saving or owner or _BOTH.search(raw) or re.search(r"duty|upside|price|ربح|سعر|رسوم|الفلوس", raw)
    )
    credit, recover = bool(_CREDIT.search(raw)), bool(_RECOVER.search(raw))
    if _ALSO_ACT.search(raw) and (buyer or saving or credit or owner):
        return Question("private")
    if allocation := _allocation(raw, credit):
        return allocation
    selling, price = bool(_SELL.search(raw)), bool(_PRICE.search(raw))
    rise, fall = bool(_RISE.search(raw)), bool(_FALL.search(raw))
    room, fixed = bool(_ROOM.search(raw)), bool(_FIXED.search(raw))
    number = bool(re.search(r"\d", raw) or _CURRENCY.search(raw) or _SCALE_WORD.search(raw)
                  or (_BARE.search(raw) or buyer) and _NUMERAL.search(raw))
    # A cost question still belongs here when the currency or amount is
    # unsupported. Falling through to a saved deal would ignore the charge.
    cost = bool((number or _OTHER.search(raw) or _NUMERAL.search(raw)) and _COST_EFFECT.search(raw)
                and (any(rx.search(raw) for rx in _COST_COMPONENTS.values())
                     or _SOURCE_MONEY.search(raw) and _UNBOUND_COST.search(raw)))
    repricing = ((rise or fall or room) and (buyer or selling or price or credit)
                 or number and _BUYER_PAYS.search(raw))
    credit_check = credit and (repricing or recover or owner or fixed or re.search(r"amend|cover|premium|تعديل", raw))
    pivot = buyer and (saving or re.search(r"cost|landed|better|تكلفة", raw)
                       or number and re.search(r"\b(?:split|needs?|wants?|said|asks?)\b|اخلي|طلب", raw))
    if _BOTH.search(raw) and not (owner or sharing or split or pivot or credit_check or recover or selling or cost):
        return None
    if not (owner or sharing or split or pivot or credit_check or recover or repricing or cost
            or (number and selling) or (number and _BARE.search(raw))):
        return None
    annual = bool(_ANNUAL.search(raw))
    if _rejected_change(raw):
        if _SOURCE_MONEY.search(raw) or any(rx.search(raw) for rx in _COST_COMPONENTS.values()):
            return Question("cost_scope")
        if (_PRICE.search(raw) or _SELL.search(raw) or _BUYER_PAYS.search(raw)
                or _BUYER.search(raw) and re.search(r"\bpay(?:ing)?\b|يدفع", raw)) and (
                owner or fixed or sharing or pivot) and not re.search(
                r"\b(?:instead|rather|but|unless|only|except)\b|لكن|بدلا|الا اذا", raw):
            try:
                _bind(raw)  # Do not bind a rejected figure when several are present.
            except (ValueError,ArithmeticError):
                return Question("clarify_role")
            return Question("hold",annual=annual)
        return Question("clarify_role")
    if number and buyer and (query := _price_and_floor(raw, credit)):
        return query
    if annual and number and (query := _annual_floor(raw, credit)):
        return query
    if not annual and (query := _sale_percentage(raw, buyer, selling, credit)):
        return query
    try:
        amount, frame = _bind(raw)
    except (ValueError, ArithmeticError):
        return Question("clarify_amount", component="cost" if cost else None)
    if amount is None:
        if number or (_NUMERAL.search(raw) and (buyer or price)):
            return Question("clarify_amount")
        if credit_check and not recover and not fixed and _CREDIT_ROOM.search(raw) and (price or rise or room):
            return Question("credit_cap", credit=True)
        if recover or credit_check:
            return Question("recover", credit=credit)
        if fixed and (price or owner or sharing or pivot):
            return Question("hold", annual=annual)
        if fall and repricing:
            return Question("clarify_role")
        if repricing and (selling or price or (rise and not re.search(r"\bpay (?:an )?extra\b", raw))):
            return Question("protect")
        return Question("split", annual=annual)
    if debit := _cost_question(frame, amount, annual):
        return debit
    if annual or _RISKY.search(raw) or fixed or _COUNTEROFFER.search(frame) or _NO_DIRECTION.search(frame):
        return Question("clarify_role")
    floor = buyer and (bool(_SAVED.search(frame)) or (
        saving and not re.search(r"\b(?:by|to|at|add|another|extra|up|down) @", frame)
        and re.search(r"\b(?:leav(?:e|ing)|minimum|preserv\w*|floor|at least)\b|وفر|اخلي|علي الاقل", frame)
    ))
    absolute = bool(_AT_PRICE.search(frame)) and (price or selling) and not _PRICE_DIFFERENCE.search(frame)
    change = bool(_MOVEMENT.search(frame)) and (selling or price or buyer or credit or sharing or owner)
    # Arabic often puts the new amount directly after a conjugated verb
    # and its object. An explicit preposition "to" still names a total.
    if (not absolute and not floor and (rise or fall)
            and re.search(r"(?:رفع[تن]?|ارفع|نرفع|ازيد|زدت|زودت|ازود|نزيد|خفضت|اخفض|نزلت|اضيف)"
                          r"(?: (?:ال)?(?:سعر|فاتورة|فاتورتي)(?: البيع)?)? ?@", frame)):
        change = True
    if floor and _SAVED.search(frame) and not absolute:
        # "better off by ..." and "a saving of ..." bind the buyer's floor.
        change = False
    if sum(map(bool, (floor, absolute, change))) != 1:
        return Question("clarify_role")
    if floor:
        choice = "credit_cap" if credit and _CREDIT_ROOM.search(raw) else "protect"
        return Question(choice, amount, credit)
    if absolute:
        return Question("price", amount, credit)
    if rise and fall:
        before, after = frame.split("@")
        if _RISE.search(before) and not _FALL.search(before) and _BUYER.search(after) and _SAVING.search(after):
            fall = False
        else:
            return Question("clarify_role")
    if not (rise or fall or re.search(r"@ (?:more|higher|extra)\b", frame)):
        return Question("clarify_role")
    return Question("change", -amount if fall else amount, credit)


_ALTERNATIVE = re.compile(
    r"\b(?:except(?:ing)?|excluding|instead of|rather than|versus|vs|from .{1,60} to|in place of|other than|"
    r"without (?:using |choosing |accepting )?(?:the |our |my )?(?:supplier|bid|offer|quote|[a-z]\b)|"
    r"(?:more|less|most|least) expensive|priciest|dearer|other supplier|another supplier|second (?:best|supplier)|"
    r"switch(?:ed|ing)? (?:away )?from|replace|drop|reject(?:ing|ed)?|skip|avoid)\b"
    r"|بدلا من|دون (?:اختيار|المورد)|غير المورد|الاغلي|الاخر|استبعد|رفضت|من .{1,50} الي"
)
_NEGATIVE_CHOICE = re.compile(
    r"(?:\b(?:do not|don't|doesn't|won't|will not|wouldn't|not|never) (?:want to |like to |plan to )?"
    r"(?:go with|choose|pick|select|change to|switch to|use|accept|take|proceed with|order from|buy from|"
    r"using|choosing|taking|going with|with|supplier|vendor|[a-z]\b))"
    r"|(?:لم |لا |لن |ما )(?:اختر|اختار|ناخذ|استخدم|اخذ|اتعامل|امشي|نختار)"
)


_UNCHANGED_SOURCE = re.compile(
    r"\b(?:(?:same|current|existing|unchanged) (?:suppliers?|materials?|sourcing)|"
    r"(?:without|no) (?:a |any )?(?:switch(?:ing)?|chang(?:e|ing)|replacement) (?:the |my )?(?:suppliers?|materials?)|"
    r"(?:keep|retain)(?:ing)? (?:my|the|our) supplier|no (?:supplier|material) (?:change|switch))\b"
    r"|(?:نفس|الحالي|دون تغيير|بدون تغيير|من غير تغيير) (?:ال)?(?:المورد|المواد|مورد|مواد)"
    r"|(?:المورد|المواد) الحالي"
)
_REPLACEMENT = re.compile(
    r"\b(?:suppliers?|vendors?|supplier premium|sourcing (?:cost|change|switch)|"
    r"(?:alternative|another|other|replacement|new) (?:material|source|offer|bid|quote)|"
    r"(?:chang(?:e|ing)|switch(?:ed|ing)?|replac(?:e|ing)|substitut(?:e|ing)) (?:our |the |my )?(?:material|source|packaging))\b"
    r"|مورد|تغيير (?:التوريد|المواد)|(?:تبديل|استبدال|بديل) (?:المصدر|المواد)"
)


def asks_for_replacement(text):
    """A change in supplier needs a separate comparison, even on a qualifying bill."""
    return bool(_REPLACEMENT.search(_UNCHANGED_SOURCE.sub(" ", folded(text))))


def current_split(text):
    """Distinguish retaining the current supplier from a cost increase.

    Keep only an otherwise unambiguous allocation question. A request with
    amounts, changed terms or a second supplier retains its existing guards.
    """
    remaining, count = _UNCHANGED_SOURCE.subn(" ", folded(text))
    if count == 1 and not _REPLACEMENT.search(remaining):
        parsed = request(remaining)
        if parsed and parsed.kind == "split":
            return parsed


def ambiguous_source(text, named):
    """Names inside a negative, comparative or directional clause are not affirmative selections."""
    raw = folded(text)
    if not named and not _BOTH.search(raw):
        return False
    if _NEGATIVE_CHOICE.search(raw):
        return True
    if _ALTERNATIVE.search(raw):
        # A buyer refusing a higher sale price says nothing about the bid.
        if not named and not re.search(r"\b(?:suppliers?|bidders?|vendors?|quotes?|offers?|bids?)\b|مورد|عرض", raw):
            return False
        return True
    return len(named) > 1 and not re.search(
        r"\b(?:split|combination|joint|combine|both|together|shared|jointly)\b|المشترك|مجتمعين|تقسيم|المجزا", raw
    )
