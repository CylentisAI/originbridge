"""Resolve only the material references actually present in a released copy.

A selector is context for "this input". It is never evidence for an unknown
noun, a conflicting identifier, or a second material in the same question.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re
import unicodedata

from cepa.origins import normalize_country
from cepa.quotes import normalize_text
from cepa.review_lots import exercise_position


def normalized(text: str) -> str:
    plain = normalize_text(unicodedata.normalize("NFKC", text)).casefold()
    plain = re.sub("[\u064b-\u065f\u0670\u0640]", "", plain)
    return plain.translate(str.maketrans("إأآى۰۱۲۳۴۵۶۷۸۹‘’‐‑–", "اااي0123456789''---"))


@dataclass(frozen=True)
class Reference:
    row: dict | None
    remainder: str
    explicit: bool = False
    problem: str = ""
    unidentified: bool = False
    lot: dict | None = None
    list_lots: bool = False


# Names translate vocabulary, not positions or country claims. Every name still
# has to locate one actual description in the authorised material list.
_TERMS = """
carton cartons box boxes كرتون كرتونة كراتين صندوق صناديق
bottle bottles قارورة قوارير زجاجة زجاجات عبوة عبوات
jar jars مرطبان مرطبانات
pump pumps مضخة مضخات
closure closures lid lids غطاء اغطية سدادة سدادات
label labels ملصق ملصقات
paper ورق اوراق
printed مطبوع مطبوعة
retail تجزئة
plastic plastics بلاستيك بلاستيكي بلاستيكية
oil oils زيت زيوت
fragrance fragrances perfume perfumes عطر عطور عطري عطرية
oud عود
neroli نيرولي
emulsifier emulsifiers مستحلب مستحلبات
stabilizer stabilizers stabiliser stabilisers مثبت مثبتات
polymer polymers بوليمر بوليمرات
peptide peptides ببتيد ببتيدات بيبتيد
botanical نباتي نباتية
aluminium aluminum المنيوم الومنيوم المونيوم
steel steels فولاذ صلب فولاذي
iron حديد
copper نحاس
sheet sheets صفيحة صفائح
frame frames اطار اطارات
glass زجاج
rubber مطاط
leather جلد جلود
fabric fabrics قماش اقمشة نسيج
cotton قطن
wood timber خشب
sugar سكر
flour طحين دقيق
milk حليب
cocoa cacao كاكاو
chocolate شوكولاتة شوكولاته
"""
_LEXICON = {normalized(term): group.split()[0] for group in _TERMS.splitlines() for term in group.split()}
_WORDS = re.compile(r"[^\W\d_]+", re.UNICODE)
# Grammatical, commercial and procedural words can also occur in untrusted
# descriptions ("origin eligible", "checked", "sample"). They never name a row.
_CONTEXT = frozenset(
    """
a about accepted active actual actually add aed affect affidavit against already am amount an and
applicable application applied applies approved are article as assessed assume assuming at authority
available base basis be been being bom but by calculate calculated calculation can cancelled case
certificate certificates certification certified challenge challenged change changed changes changing
charged cheaper check chemical cited claim classification classified classify clear code commodity complex
component components confirm consider considered cost costlier costs could count counted counting country
covered covers current currently cushion customs data date decision declaration declarations decrease
decreased denied details did different dirham dirhams disallow disallowed discount dispute disputed
disregard do document documentation documents does down drop dropped drops earlier effect eligibility
eligible emirates emirati estimate euro evidence ex exact except exclude excluded excluding expensive
expire expired expires expiry explain exw failed fall field find finished fob focus for formula from give
had happen happens has have her higher his how hs i identify if ignore impact import imported in include
increase increased indicate ingredient ingredients input inputs inspect instead invalid invalidate invoice
is issued issuer it item items its lack last left less line lines list listed local location longer lose
losing loss lost lot lower made manufacture manufactured manufacturer manufacturing material materials
matter may me method missing more move much must my name need new no non nonoriginating not noted now of
off old on one only option or origin original originally originate originated originates originating other
our outside page paid parties party pass passes per percent percentage period permitted please point
preference present previous price prior product proof proprietary prove provide qualification qualifies
qualify question raw reason recalculate recalculation recheck recompute recorded reference referenced
refuse refused reject rejected rejecting rejection rejects rely remaining remove removed removing replace
replaced replacement result review reviewed revised revoked rise rises rule s same sample say screen see
selected share shift ship shipment should show signed so sold source stand status still submitted
substitute subtract supplied supplier supported supporting supports suppose tariff tax tell test text than that the
their them there these they this through to today treatment uae under until unverified upon us use using
valid validity valuation value vendor verified verify was we were what when where whether which who whose
why will withdrawn without work works would yes yet you
after before day days departure dispatch dispatching due effective expected force lasts later long
planned proposed remain remains run runs scheduled shipping shipped out up leave leaves
agreement allow allowed allows annex authorise authorize cepa chapter cite citing clause govern ground
legal lets law permit permitting permits provision regulation section toward towards trade treaty treat treating treated
اثبات اثر احتسبت احتسبتم احسب اختبر ادعاء ادعاءات ادعاؤه ادعائها اذا ارفض ارني اريد استبعد استبعدنا استيراد
اشرح اعرض الداعم
اسناد اصدق اصلي اظهر اعتبار اعتبرتم اعتبرتوا اعتبرنا اعتمد اعتمدتم اعد اعدت اعطيني افحص اقرار الان الدليل
اللي الي امارات اماراتي اماراتية ان انتهاء انتهاؤه انتهت انقضي انه انها او اي بالخارج بدون بعد بلاد بلد بند
بين تؤيد تاريخ تاهيل تبقي تجاهلنا تزال تستخدم تشرح تصريح تصنفون تصنيع تصنيف تصنيفه تظل تعامل تعتبر تعتبرون
تعطيني تقدر تقولي تكلفة تلك تنتهي توثيق جديد حاليا حتى حتي حذفنا حساب حسبتوا خام درهم دليل دولة ذات ذلك ذو
راجع رخصة رفض رفضت رفضنا رفضتم استبعدت استبعدنا استبعدتم استبعاد اغلي ارخص بنسبة زالت سار ساري سارية سطر سعر سلعة سليم سند شحنة شهادة شو صادق صالح صالحا صالحة صانع صدق
صف صفحة صلاحية صلاحيتها صلاحيتهم صناعة صنع صنف صنفت صنفتم علي عن عند عنصر غير فاتورة فعلا فقط في قبل قرار
قولي قيمة كل كلفة كم كيف لا لم لماذا لنا لو لي ليش مؤهل مؤهلة ما مادة ماذا مازال مازالت مبلغ متي محلي محليا
محلية مدخل مدخلات مذكور مذكورة مستورد مستوردة مسجل مسجلة مصنف مصنفة مصنوع مصنوعة مع معاملة مكون مكونات ممكن
من منتج منتهي منتهية منشؤه منشؤها منشا منشاها منين مواد موجود موجودة مورد موردنا مين نرفض نعم هذا هذه هل هو
هي و وثقتم وثيقة وصف وقت وين يؤيد يثبت يدعم يدعمها يدعمون يعتبر يعد يعرف ينتهي
زال يزال سيظل ظل سيبقي يبقي بقي ساريا سريان مفعول يسري تسري نافذ نافذا نافذة
يغطي تغطي يستمر تستمر موعد يوم شحن ارسال مغادرة بضاعة مقرر مقررة متوقع متوقعة نشحن نشحنها
اين بعده بعدها قبله قبلها طلبية يكفي تكفي
اتفاق اتفاقية اساس سند قانون قانوني قانونية بموجب وفق وفقا نص قاعدة تجيز يجيز تسمح يسمح
احتساب اعتبارها كمدخل كمدخلات كبند كمواد كمادة تسند يجيزها معاهدة ملحق فصل يتيح تتيح
ينص تنص اعتماد تبيح يبيح سندكم
""".split()
)
_ARABIC = re.compile(r"[\u0621-\u064a]")
_PLURAL = re.compile(r"(?<=\w)s$")
_PACKS = frozenset({"carton", "bottle", "closure", "pump", "jar", "label", "packaging", "تغليف", "تعبئة"})

# "Cover" can itself name a component. Treat it as a timing verb only with
# a date or shipment object, leaving actual cover descriptions resolvable.
DATE_COVERAGE = re.compile(
    r"\b(?:cover(?:s|ed|ing)?|last(?:s)?|run(?:s)? out|good)\s+"
    r"(?:(?:to|through|until|on|by|before|after|for|at|up to|the|my|our|this|expected|planned|scheduled|proposed)\s+)*"
    r"(?:ship(?:ping|ment)?|date|day|dispatch|departure|today|when we ship)\b|"
    r"\b(?:يغطي|تغطي)\s+(?:(?:يوم|وقت|تاريخ|موعد)\s+)?(?:ال)?(?:شحن|ارسال|مغادرة)\b"
)


def _root(token):
    if token in _LEXICON:
        return _LEXICON[token]
    if _ARABIC.search(token):
        for prefix in ("وال", "بال", "لل", "ال", "و", "ب", "ل"):
            if token.startswith(prefix) and len(token) >= len(prefix) + 2:
                part = token[len(prefix) :]
                if part in _LEXICON or part in _CONTEXT or prefix in ("وال", "بال", "لل", "ال"):
                    token = part
                    break
    if token in _LEXICON:
        return _LEXICON[token]
    if len(token) > 4 and not token.endswith(("ss", "is", "us")):
        return _PLURAL.sub("", token)
    return token


def _features(text):
    for word in _WORDS.findall(DATE_COVERAGE.sub(" ", text)):
        term = _root(word)
        if word not in _CONTEXT and term not in _CONTEXT and len(term) >= 3 and not normalize_country(word):
            yield term


_NOUN = r"(?:line(?: item)?|input|ingredient|item|component|material|(?:ال|لل|بال)?(?:ماد[ةه]|مدخل|مكون|بند|سطر|عنصر|صف|صنف))"
_POSITION = """
first اول اولي
second ثاني ثانية
third ثالث ثالثة
fourth رابع رابعة
fifth خامس خامسة
sixth سادس سادسة
seventh سابع سابعة
eighth ثامن ثامنة
ninth تاسع تاسعة
tenth عاشر عاشرة
eleventh
twelfth
thirteenth
fourteenth
fifteenth
sixteenth
seventeenth
eighteenth
nineteenth
twentieth
"""
_ORDINALS = {word: n for n, group in enumerate(_POSITION.strip().splitlines(), 1) for word in group.split()}
_ORDINALS.update(dict.fromkeys(["last", "final", "اخير", "اخيرة", "اخر"], -1))
_NUMBERS = {
    word: i
    for i, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
        1,
    )
}
_POSTFIX = "(?:" + "|".join(_NUMBERS) + ")"
_RANK = r"(?:\d+(?:st|nd|rd|th)|(?:ال)?(?:" + "|".join(_ORDINALS) + "))"
_NUMERIC = re.compile(
    rf"(?<![\w-])(?:{_NOUN}\s*(?:(?:number|no\.?|رقم|#)\s*)?(?P<tail>{_RANK}|{_POSTFIX}|\d+)"
    rf"|(?P<head>{_RANK})\s+{_NOUN})(?![\w/-]|[.,]\d)"
)
_EXTRA_POSITION = re.compile(
    r"^\s*(?:,|/|،|&|and\b|or\b|و|او)\s*(?:the\s+)?(?:#?\d{1,3}(?![.,]\d)|" + _RANK + "|" + _POSTFIX + r")\b"
)
_NUMBERED_GROUP = re.compile(
    r"\b(?:lines|components|materials|items|inputs|ingredients|"
    r"الاسطر|البنود|المدخلات|المواد|المكونات)\s+#?(?:\d+|" + _RANK + "|" + _POSTFIX + r")\b"
)
_GROUP_LINK = re.compile(r"(?:\band\b|\bor\b|&|\bplus\b|\bو(?=ال|\s)|\باو\b)\s*(?:(?:the|a|an)\s+)?")
_BOM = re.compile(r"(?<![\w/-])bom[\s_/#-]*([0-9]+)(?![\w/-]|\.\d)")
_UNBOUND_BOM = re.compile(r"(?<![\w/-])bom[-_/][\w/-]+|\bbom\s*\d")
_MANY = re.compile(
    r"\b(?:both|either|all|several|two|these|other|remaining)\s+(?:the\s+)?"
    r"(?:inputs?|materials?|components?|items?|lines?|claims?|declarations?|origins?)\b|"
    r"\b(?:كلا|كلتا|جميع|كل)\s+(?:المواد|المكونات|المدخلات|الاقرارات|البنود)\b"
)
_FROM_COUNTRY = re.compile(
    r"\b(?:uae|emirati|imported|local|foreign|originating)\s+"
    + _NOUN
    + r"\b|"
    + _NOUN
    + r"\s+(?:ال)?(?:اماراتي|مستورد|محلي|اجنبي)ة?\b"
)
_SELECTED_CLAIM = re.compile(
    r"\b(?:هذا|هذه|ذلك|تلك)\b|"
    r"\b(?:this|that|it) (?:is |was |be )?(?:counted|treated|classified|considered) as\b"
)
_GENERIC_PACKAGING = {"packaging", "تغليف", "تعبئة"}


def _another_reference(text, mention, names):
    """Do not drop a list continuation or an unrecognised label beside an ID."""
    left, right = text[: mention.start()].rstrip(), text[mention.end() :].lstrip()
    if _EXTRA_POSITION.search(right):
        return True
    labels = []
    if left.endswith((",", "،")):
        labels.append(re.split(r"[,،;؛?؟]", left[:-1])[-1])
    if right.startswith((",", "،")):
        labels.append(re.split(r"[,،;؛?؟]", right[1:], maxsplit=1)[0])
    return any(word not in names for label in labels for word in _features(label))


def resolve(text: str, data: dict, requested: str | None) -> Reference:
    rows = data.get("materials", [])
    local = next((r for r in rows if r["line_id"] == requested), None) if requested else None
    if requested and local is None:
        return Reference(None, text, problem="scope")
    if not rows:
        return Reference(None, text)
    options = set(range(len(rows)))
    by_name = [set(_features(normalized(row["description"]))) for row in rows]
    names = set().union(*by_name)
    anchored = False
    remainder = text
    # Consume exact IDs first, including nonstandard IDs from user spreadsheets.
    for row in sorted(rows, key=lambda r: -len(r["line_id"])):
        identifier = normalized(row["line_id"])
        if not identifier or identifier.isdecimal() or len(identifier) < 2:
            continue
        rx = r"(?<![\w/-])" + re.escape(identifier) + r"(?![\w/-]|\.\w)"
        match = re.search(rx, remainder)
        if match:
            if _another_reference(remainder, match, names):
                return Reference(None, text, problem="selection")
            options &= {i for i, r in enumerate(rows) if normalized(r["line_id"]) == identifier}
            remainder = re.sub(rx, " ", remainder)
            anchored = True
    # A space or a missing leading zero can name a BOM ID, never a position.
    for mention in _BOM.finditer(remainder):
        if _another_reference(remainder, mention, names):
            return Reference(None, text, problem="selection")
        matches = {
            i
            for i, r in enumerate(rows)
            if (m := _BOM.fullmatch(normalized(r["line_id"]))) and int(m[1]) == int(mention[1])
        }
        options &= matches
        anchored = True
    remainder = _BOM.sub(" ", remainder)
    if _UNBOUND_BOM.search(remainder) or _MANY.search(remainder) or _NUMBERED_GROUP.search(remainder):
        return Reference(None, text, problem="selection")
    positions = list(_NUMERIC.finditer(remainder))
    if positions:
        if data.get("role") != "calculation":
            # A restricted copy contains only the permitted input, not the
            # full numbered list. Its first row may be anywhere in that list.
            return Reference(None, text, problem="scope")
        for mention in positions:
            if _another_reference(remainder, mention, names):
                return Reference(None, text, problem="selection")
            term = (mention["tail"] or mention["head"]).removeprefix("ال")
            number = re.match(r"\d+", term)
            position = int(number[0]) if number else (_ORDINALS.get(term) or _NUMBERS[term])
            at = len(rows) - 1 if position == -1 else position - 1
            if term.isdecimal() and any(r["line_id"] == term and i != at for i, r in enumerate(rows)):
                return Reference(None, text, problem="selection")
            options &= {at}
        remainder = _NUMERIC.sub(" ", remainder)
        anchored = True

    words = set(_features(remainder))
    for word in words:
        terms = _PACKS if word in _GENERIC_PACKAGING else {word}
        if word == "plastic":
            terms = {"plastic", "pet", "pvc", "hdpe"}
        candidates = {i for i, terms_in_line in enumerate(by_name) if terms & terms_in_line}
        if candidates or word in _LEXICON or word in _GENERIC_PACKAGING:
            options &= candidates
            anchored = True
    if anchored:
        # A named input and an unknown second subject are not a licence
        # to run just one change. Check both orders of the conjunction.
        for link in _GROUP_LINK.finditer(remainder):
            before = remainder[: link.start()].rsplit(None, 1)
            after = remainder[link.end() :].split(None, 1)
            for term in before[-1:] + after[:1]:
                word = next(_features(term), None)
                if word and word not in names:
                    return Reference(None, remainder, problem="selection")
        if len(options) == 1:
            return Reference(rows[next(iter(options))], remainder, True)
        return Reference(None, remainder, problem="selection")
    if _FROM_COUNTRY.search(remainder) and not _SELECTED_CLAIM.search(remainder):
        return Reference(None, remainder, problem="selection")
    return Reference(
        local or next((r for r in rows if r["is_focus"]), None), remainder, unidentified=bool(words)
    )


# A lot ordinal belongs to the approved allocation in the current edition.
# It is independent of a material's BOM position or the RFQ candidate order.
_PART = r"(?:lot|batch|(?:ال|لل|بال)?(?:دفع[ةه]|حص[ةه]|تشغيل[ةه]))"
_PARTY = r"(?:supplier|vendor|(?:ال|لل|بال)?مورد)"
_PARTS = re.compile(r"\b(?:lots?|batches|suppliers?|vendors?|(?:ال|لل|بال)?(?:دفعات|حصص|مورد(?:ين|ون)?|تشغيلات))\b")
_ORDINAL = r"(?:first|second|third|fourth|fifth|(?:ال)?(?:اول[ي]?|ثاني[ةه]?|ثالث[ةه]?|رابع[ةه]?|خامس[ةه]?))"
_POSITIONAL = re.compile(
    rf"(?<![\w/-])(?:(?:{_PART}|{_PARTY})\s*(?:(?:number|no\.?|رقم)\s*)?[#:]?\s*"
    rf"(?P<after>\d{{1,4}}|one|two|three|four|five|{_ORDINAL})|"
    rf"(?P<before>{_ORDINAL}|\d{{1,4}}(?:st|nd|rd|th))\s+(?:{_PART}|{_PARTY}))"
    r"(?:'s)?(?![\w/-]|\.\d)"
)
_LETTER = re.compile(rf"(?<![\w/-]){_PARTY}\s+([a-z]|[ابجده])(?:'s)?(?![\w/-])")
_SECOND_PART = re.compile(
    r"(?:\b(?:and|or|except|but|not|nor|versus|vs|with|او|و|الا|وليس|غير)\s+|[/&+،]\s*|,(?!\d{3}\b)\s*|(?<!\w)و)"
    rf"(?:[a-zابجده]|\d+|{_ORDINAL}|{_PARTY}|{_PART})(?![\w/-])"
)
_GROUP = re.compile(
    r"\b(?:(?:both|all)(?: the)? (?:lots?|batches|(?:supplier )?declarations?|suppliers?'?)|"
    r"(?:the )?(?:whole|entire) (?:material(?: line)?|input|line)|"
    r"(?:كلا|كلتا) (?:الدفعتين|الموردين|الاقرارين)|(?:كل|جميع) (?:الدفعات|الموردين|الاقرارات)|"
    r"(?:البند|المادة) (?:بكامله|بكاملها|كاملا|كاملة))\b"
)
_ASK_LOTS = re.compile(
    r"\b(?:which|list|show|how many|breakdown|split|break down|identify|اعرض|اذكر|كم|ما هي|تفصيل|تقسيم|ارني)\b"
)
_PARTIAL = re.compile(
    r"\b(?:one of|either|one|only one|single|part of|one declaration|partial|احد|احدي|واحد|واحدة|جزء|حصة)\b"
)
_SHORT_LABEL = re.compile(
    r"(?<![\w/-])(?:[a-hj-z]|[ابجده])(?=(?:'s)?(?:\s+(?:only|alone|just|and|or|but|فقط|وحده|وحدها|او)\b|"
    r"\s*[?؟!.،,;]|\s*$))"
)


def _ordinal(token):
    if m := re.match(r"\d+", token):
        return int(m[0])
    term = token.removeprefix("ال").removesuffix("ه")
    return _ORDINALS.get(term) or _NUMBERS.get(term)


def _declaration_labels(text, rows):
    """Only exact released references, never hidden supplier IDs or arbitrary prose."""
    matches = []
    for row in rows or []:
        reference = normalized(row.get("reference") or "")
        if (re.fullmatch(r"[\w./-]{4,40}", reference) and re.search(r"\d", reference)
                and re.search(r"[a-z\u0621-\u064a]", reference)):
            for match in re.finditer(r"(?<![\w/-])" + re.escape(reference) + r"(?![\w/-])", text):
                matches.append((match, row["number"]))
    return matches


def resolve_question(text, data, requested, edition, trial):
    """Resolve one scoped participant before resolving the line and the proposed change."""
    focal = next((r for r in data.get("materials", []) if r["is_focus"]), None)
    if not focal:
        if ("materials" in data.get("copy", {}) and (_POSITIONAL.search(text) or _LETTER.search(text))):
            return Reference(None, text, problem="lot")
        return resolve(text, data, requested)
    rows = focal["evidence"].get("lots")
    matches = list(_POSITIONAL.finditer(text))
    actors = list(_LETTER.finditer(text))
    labels = _declaration_labels(text, rows)
    scoped = len(matches) + len(actors) + len(labels)
    if not scoped:
        if rows is not None and _SHORT_LABEL.search(text):
            return Reference(focal, text, problem="lot")
        group = _GROUP.search(text) if rows is not None and trial else None
        if group:
            # Keep an explicit whole-line test distinct from the loss of one
            # unknown declaration. Never infer which unstated lot is affected.
            both = re.search(r"\bboth\b|كلتا|كلا", group[0])
            if (both and len(rows) != 2) or _PARTIAL.search(text):
                return Reference(focal, text, problem="lot")
            claim = "declaration" if re.search(r"declaration|اقرار", group[0]) else "material"
            rest = text[:group.start()] + claim + text[group.end():]
            target = resolve(rest, data, requested)
            if not target.problem and target.row and target.row["is_focus"]:
                return replace(target, explicit=True)
            return Reference(focal, text, problem="lot")
        target = resolve(text, data, requested)
        if rows is None or target.problem or not target.row or not target.row["is_focus"]:
            return target
        subject = _PARTS.search(text) or re.search(rf"\b{_PART}\b", text)
        evidence = re.search(r"declaration|proof|affidavit|certificate|اقرار|شهاد|تصريح", text)
        if trial and (subject or evidence or _PARTIAL.search(text)):
            return replace(target, problem="lot")
        if subject and _ASK_LOTS.search(text) and not trial:
            return replace(target, list_lots=True)
        return target

    ambiguous = Reference(focal, text, problem="lot")
    if scoped != 1 or _SECOND_PART.search(text) or _GROUP.search(text):
        return ambiguous
    if labels:
        marker, number = labels[0]
    elif actors:
        marker = actors[0]
        letter = marker[1].translate(str.maketrans("ابجده", "abcde"))
        number = exercise_position(edition, letter)
    else:
        marker = matches[0]
        number = _ordinal(marker["before"] or marker["after"])
    if not number:
        return ambiguous
    rest = (text[:marker.start()] + " " + text[marker.end():]).strip()
    rest = re.sub(r"\b(?:whole|entire)\s+(?=shipment|claim|order|product)", " ", rest)
    if _PARTS.search(rest) or re.search(rf"\b{_PART}\b", rest) or _PARTIAL.search(rest) or _SHORT_LABEL.search(rest):
        return ambiguous
    target = resolve(rest, data, requested)
    if target.problem == "scope":
        return target
    if (target.problem or not target.row or not target.row["is_focus"]
            or requested and requested != focal["line_id"]):
        return ambiguous
    if rows is None:
        return replace(target, explicit=True) if actors and number == 1 else ambiguous
    if number > len(rows) or rows[number-1]["number"] != number:
        return ambiguous
    return replace(target, explicit=True, lot=rows[number-1])
