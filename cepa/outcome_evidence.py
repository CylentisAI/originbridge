"""Evidence for incurred costs and customs outcomes.

Readers propose exact anchors only. A scoped owner must identify the original
document, check scope and confirm each value. Document text cannot issue actions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from cepa.evidence_reader import UNSAFE

SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_projections (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    seq INTEGER PRIMARY KEY, created TEXT NOT NULL,
    fingerprint TEXT NOT NULL, data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_projection_index ON ob_projections(owner,case_id,seq);
CREATE TABLE IF NOT EXISTS ob_receipts (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    id TEXT PRIMARY KEY, created TEXT NOT NULL, origin TEXT NOT NULL,
    kind TEXT NOT NULL, name TEXT NOT NULL, signature TEXT NOT NULL,
    raw BLOB NOT NULL, pages TEXT NOT NULL, exercise INTEGER NOT NULL, actor TEXT,
    UNIQUE(owner,case_id,signature)
);
CREATE INDEX IF NOT EXISTS ob_receipt_index ON ob_receipts(owner,case_id,created);
CREATE INDEX IF NOT EXISTS ob_matching_file ON ob_receipts(owner,signature);
CREATE TABLE IF NOT EXISTS ob_receipt_proof (
    id TEXT PRIMARY KEY REFERENCES ob_receipts(id) ON DELETE CASCADE,
    binding TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_receipt_decisions (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    id TEXT NOT NULL REFERENCES ob_receipts(id) ON DELETE CASCADE,
    seq INTEGER PRIMARY KEY, created TEXT NOT NULL, status TEXT NOT NULL,
    decision TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_decision_index ON ob_receipt_decisions(owner,id,seq);
CREATE TABLE IF NOT EXISTS ob_books (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    version INTEGER NOT NULL, created TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(owner,case_id,version)
);
CREATE TABLE IF NOT EXISTS ob_integrations (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    id TEXT PRIMARY KEY, token_digest TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
    expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0,
    received TEXT REFERENCES ob_receipts(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_followup (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    name TEXT NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(owner,case_id,name)
);
"""

KINDS = {
    "certificate": ("Issued certificate", "الشهادة الصادرة"),
    "export": ("Export / dispatch declaration", "بيان التصدير أو الشحن"),
    "import": ("Import declaration", "بيان الاستيراد"),
    "assessment": ("Customs assessment", "تقييم الجمارك"),
    "payment": ("Duty payment or zero-duty release", "إيصال الرسم أو إفراج برسم صفري"),
    "broker": ("Comparable duty without preference", "الرسم المقارن دون تفضيل"),
    "supplier": ("Final supplier invoice & delivery", "فاتورة المورد النهائية والتسليم"),
    "invoice": ("Final export invoice", "فاتورة التصدير النهائية"),
    "production": ("Actual production ledger", "دفتر تكاليف التصنيع"),
    "freight": ("Freight & insurance statement", "بيان الشحن والتأمين"),
    "buyer": ("Buyer confirmation", "تأكيد المشتري"),
    "settlement": ("Final commercial settlement", "التسوية التجارية النهائية"),
    "baseline": ("Comparable commercial alternative", "البديل التجاري المقارن"),
    "rejection": ("Rejection notice", "إشعار الرفض"),
    "adjustment": ("Corrected assessment & net payment", "التقييم المصحح وصافي المدفوع"),
}
ATTEST = {
    "certificate": ("I checked the issuing body, scope and issued status.", "تحققت من الجهة المصدرة والنطاق وحالة الإصدار."),
    "export": ("The declaration and dispatch record cover this lot.", "يغطي البيان وسجل الشحن هذه الدفعة."),
    "import": ("The import entry, date, HS, valuation and quantity match this lot.", "طابقت قيد الاستيراد وتاريخه والرمز والقيمة والكمية مع الدفعة."),
    "assessment": ("This is the operative decision on this entry, including linked surcharges.", "هذا هو القرار الساري على القيد ويشمل الرسوم الإضافية المرتبطة."),
    "payment": ("This is final net duty paid or an explicit zero-duty release. I excluded recoverable taxes.", "هذا صافي الرسم المسدد نهائياً أو إفراج صريح برسم صفري، واستبعدت الضرائب القابلة للاسترداد."),
    "broker": ("A customs or broker comparison covers this entry with identical HS, date, quantity, value, exemptions, quotas and duty scope. Only the preference differs.", "تغطي مقارنة الجمارك أو المخلّص القيد نفسه بنفس الرمز والتاريخ والكمية والقيمة والإعفاءات والحصص ونطاق الرسم. الاختلاف الوحيد هو التفضيل."),
    "supplier": ("The supplier and line match the selected offer. Amounts cover this lot alone. I checked local purchases against receipts.", "طابقت المورّد والبند مع العرض المختار، والمبالغ لهذه الدفعة فقط. راجعت الشراء المحلي مقابل الإيصالات."),
    "invoice": ("This final invoice covers the shipped quantity after credit notes.", "تغطي الفاتورة النهائية الكمية المشحونة بعد الإشعارات الدائنة."),
    "production": ("Production cost includes all materials, labour and overhead for the lot, including supplier invoices, excluding logistics and duty.", "تشمل التكلفة كل المواد والعمل والتكاليف غير المباشرة وفواتير الموردين للدفعة وتستبعد النقل والرسوم."),
    "freight": ("These are all logistics costs. Seller share includes only the portion actually borne by the exporter.", "هذه جميع تكاليف النقل. حصة البائع هي فقط ما تحمله المصدّر فعلياً."),
    "buyer": ("Buyer costs exclude the invoice, freight, insurance and duty. I included other irrecoverable charges exactly once.", "تستبعد تكاليف المشتري الفاتورة والشحن والتأمين والرسم وتشمل الرسوم الأخرى غير المستردة مرة واحدة."),
    "settlement": ("The price is settled and net of credits. Seller extras exclude production, logistics and duty. All material costs and taxes are covered once.", "سُوّي السعر بعد الحسومات. تستبعد إضافات البائع التصنيع والنقل والرسم. احتسبت جميع التكاليف والضرائب مرة واحدة."),
    "baseline": ("This evidenced alternative is for comparable goods, quantity, date, terms and exchange basis. Non-duty costs include logistics. The alternative duty has its own customs basis.", "البديل موثق لبضائع وكمية وتاريخ وشروط وأساس صرف قابلة للمقارنة. تشمل التكاليف غير الجمركية النقل وللرسم المقارن أساس جمركي مستقل."),
    "rejection": ("This refusal relates to the claim on this entry.", "يتعلّق هذا الرفض بطلب التفضيل لهذا القيد."),
    "adjustment": ("This superseding notice and proof cover the updated net amounts after refunds or additional payments.", "يغطي إشعار التصحيح والإثبات صافي المبالغ المحدّثة بعد الاسترداد أو الدفع الإضافي.")
}


@dataclass(frozen=True)
class Fact:
    kind: tuple[str, ...]
    en: str
    ar: str
    field: str = "money"
    aliases: tuple[str, ...] = ()


FACTS = {
    "certificate_issued": Fact(("certificate",), "Certificate issued", "صدرت الشهادة", "boolean"),
    "dispatched": Fact(("export",), "Shipment dispatched", "أُرسلت الشحنة", "boolean", ("dispatch confirmed", "تم الشحن")),
    "claimed": Fact(("import",), "Preference claimed", "طلب التفضيل", "boolean"),
    "declared_aed": Fact(("import",), "Declared customs value", "القيمة الجمركية المصرح بها", aliases=("customs value", "القيمة الجمركية")),
    "assessed_value_aed": Fact(("assessment","adjustment"), "Assessed customs value", "القيمة الجمركية المقدرة", aliases=("customs value",)),
    "assessed_aed": Fact(("assessment","adjustment"), "Duty assessed", "الرسم المقدر", aliases=("assessed duty","customs duty assessed","الرسم المستحق")),
    "granted": Fact(("assessment","adjustment"), "Preference granted", "مُنح التفضيل", "boolean", ("preference accepted","منح التفضيل")),
    "paid_aed": Fact(("payment","adjustment"), "Net duty paid", "صافي الرسم المدفوع", aliases=("duty paid","customs duty paid","الرسم المدفوع")),
    "comparison_value_aed": Fact(("broker",), "Identical entry value", "قيمة القيد المطابق", aliases=("customs value","قيمة المقارنة")),
    "ordinary_aed": Fact(("broker",), "Duty without preference", "الرسم دون تفضيل", aliases=("comparable ordinary duty","non-preferential duty")),
    "supplier_aed": Fact(("supplier",), "Final line cost", "تكلفة البند النهائية", aliases=("supplier invoice total","supplier total")),
    "uae_spend_aed": Fact(("supplier",), "UAE purchases for this line", "الشراء المحلي لهذا البند"),
    "lead_days": Fact(("supplier",), "Delivery lead days", "أيام التوريد", "days", ("delivery days","lead time")),
    "documents_complete": Fact(("supplier",), "Supplier documents complete", "مستندات المورد مكتملة", "boolean"),
    "price_aed": Fact(("invoice",), "Net invoice amount", "صافي الفاتورة", aliases=("invoice total","إجمالي الفاتورة")),
    "production_aed": Fact(("production",), "Total production cost", "إجمالي تكلفة الإنتاج", aliases=("manufacturing cost",)),
    "freight_aed": Fact(("freight",), "Actual freight", "الشحن الفعلي", aliases=("freight",)),
    "insurance_aed": Fact(("freight",), "Actual insurance", "التأمين الفعلي", aliases=("insurance",)),
    "seller_transport_aed": Fact(("freight",), "Seller transport share", "حصة البائع من النقل"),
    "buyer_other_aed": Fact(("buyer",), "Other buyer costs", "تكاليف المشتري الأخرى"),
    "buyer_price_aed": Fact(("buyer",), "Buyer confirmed price", "السعر المؤكد من المشتري"),
    "settled_aed": Fact(("settlement",), "Price settled", "السعر المسدد", aliases=("net settled price",)),
    "seller_other_aed": Fact(("settlement",), "Other seller costs", "تكاليف البائع الأخرى"),
    "seller_duty_aed": Fact(("settlement",), "Seller duty share", "حصة البائع من الرسم"),
    "alt_price_aed": Fact(("baseline",), "Alternative selling price", "سعر البيع البديل"),
    "alt_seller_cost_aed": Fact(("baseline",), "Alternative seller costs ex duty", "تكاليف البائع البديلة دون رسم"),
    "alt_buyer_cost_aed": Fact(("baseline",), "Alternative buyer extras ex duty", "تكاليف المشتري الإضافية البديلة دون رسم"),
    "alt_duty_aed": Fact(("baseline",), "Alternative payable duty", "الرسم في البديل التجاري"),
    "alt_value_aed": Fact(("baseline",), "Alternative customs value", "القيمة الجمركية للبديل"),
    "alt_seller_duty_aed": Fact(("baseline",), "Alternative seller duty share", "حصة البائع البديلة من الرسم"),
    "alt_sourcing_aed": Fact(("baseline",), "Alternative line cost", "تكلفة البند البديلة"),
    "alt_uae_spend_aed": Fact(("baseline",), "Alternative UAE purchases for this line", "الشراء المحلي البديل لهذا البند"),
    "materials_aed": Fact(("production",), "Total material purchases", "إجمالي مشتريات المواد",
                          aliases=("total materials cost","total material cost","تكلفة جميع المواد")),
    "uae_materials_aed": Fact(("production",), "UAE material purchases", "مشتريات المواد المحلية",
                              aliases=("total UAE material purchases","إجمالي مشتريات المواد المحلية")),
    "alt_materials_aed": Fact(("baseline",), "Alternative material purchases", "مشتريات المواد البديلة",
                              aliases=("alternative total material cost",)),
    "alt_uae_materials_aed": Fact(("baseline",), "Alternative UAE material purchases", "مشتريات المواد المحلية البديلة"),
    "rejected": Fact(("rejection",), "Preference rejected", "رُفض التفضيل", "boolean", ("claim refused","رفض التفضيل")),
}

YES = ("yes","true","نعم","مؤكد")
NO = ("no","false","لا")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫","01234567890123456789,.")
NUMBER = r"(?<![\w.,+\-])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,4})?(?![\w%.,])"
PLAIN = re.compile(r"(?:0|[1-9]\d{0,11})(?:\.\d{1,4})?")
CENTS = Decimal("0.01")
FULL_VALUE = Decimal("999999999999.99")


def clean(text):
    return " ".join(text.strip().casefold().translate(DIGITS).split())


def money(v):
    return Decimal(str(v)).quantize(CENTS,rounding=ROUND_HALF_UP)


def as_number(v):
    return float(money(v)) if isinstance(v,Decimal) else v


def key_label(k):
    f = FACTS[k]
    return (f.en,f.ar)


def role(k):
    if k not in KINDS:
        raise ValueError("Select an evidence type first.")
    return k


MATERIAL_TOTALS = ("materials_aed","uae_materials_aed","alt_materials_aed","alt_uae_materials_aed")
LINE_ONLY = ("alt_sourcing_aed","alt_uae_spend_aed","lead_days","documents_complete")
_CURRENT_NOTES = {
    "supplier": ("This final invoice covers the full recorded material line for this shipment. I checked the issuer and local purchases.",
                 "تغطي هذه الفاتورة النهائية كامل بند المواد المسجّل لهذه الشحنة. تحققت من الجهة المصدرة والمشتريات المحلية."),
    "production": ("I checked the entire shipment’s production cost including materials, labour and overhead. Any material totals cover the full bill and are already included. Logistics and duty are separate.",
                   "راجعت تكلفة إنتاج الشحنة كاملة بما فيها المواد والعمالة والمصاريف العامة. تشمل مجاميع المواد كامل القائمة وتدخل أصلاً في التكلفة. النقل والرسوم منفصلان."),
    "baseline": ("I checked a comparable shipment, quantity, date, terms and exchange basis. Any material and UAE purchase amounts cover the entire alternative bill. Non-duty costs include logistics. Alternative duty has its own customs basis.",
                 "راجعت شحنة وكمية وتاريخاً وشروطاً وأساس صرف قابلة للمقارنة. تغطي مبالغ المواد والمشتريات المحلية كامل القائمة البديلة. تشمل التكاليف دون الرسوم النقل. للرسم البديل أساس جمركي مستقل."),
}


def statement(kind, current):
    return _CURRENT_NOTES.get(kind, ATTEST[kind]) if current else ATTEST[kind]


def fields(kind, *, current=False):
    omit = LINE_ONLY if current else MATERIAL_TOTALS
    return [k for k,spec in FACTS.items() if kind in spec.kind and k not in omit]


def catalog(*, current=False):
    return {k:{"name":v,"statement":statement(k,current),"fields":{
        key:{"label":key_label(key),"type":FACTS[key].field} for key in fields(k,current=current)
    }} for k,v in KINDS.items()}


# A reference and a page number do not prove the role of a total. Resolve
# labels globally before applying the document role. The longest recognised
# label wins so that, for example, alternative seller duty cannot be read as
# the seller's actual duty. Shared labels still require the document scope.
def _labels():
    out={}
    for k,f in FACTS.items():
        for name in (f.en, f.ar, k, *f.aliases):
            out.setdefault(clean(name),set()).add(k)
    return out


NAMES=_labels()
LABEL=re.compile(r"^("+"|".join(re.escape(s) for s in sorted(NAMES,key=len,reverse=True))+
                 r")(?:\s*[:=|]\s*|\s+)(.+)$")
MONEY_NUM=r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,4})?"
UNIT=r"(?:[a-z]{3}|درهم(?: إماراتي)?|د\.إ)"
MONEY_LINE=re.compile(r"("+UNIT+r")\s*("+MONEY_NUM+r")|("+MONEY_NUM+r")\s*("+UNIT+r")")
DAYS_LINE=re.compile(r"([0-9]{1,4})(?:\s*(?:days?|يوم|أيام|يوماً))?")


def _statement(line):
    m=LABEL.fullmatch(clean(line))
    if not m:
        return frozenset(),""
    return NAMES[m[1]], m[2].strip()


def _unit(m):
    unit = m[1] or m[4]
    return "AED" if unit in {"د.إ", "درهم", "درهم إماراتي"} else unit.upper()


def _literal(field,body,currency):
    dtype=FACTS[field].field
    if dtype=="boolean":
        return "yes" if body in YES else "no" if body in NO else None
    if dtype=="days":
        m=DAYS_LINE.fullmatch(body)
        return m[1] if m else None
    m=MONEY_LINE.fullmatch(body)
    if not m:
        return None
    if _unit(m)!=currency.upper():
        return None
    return (m[2] or m[3]).replace(",","")


def _candidate(line,field):
    keys,body=_statement(line)
    if field in keys:
        return _literal(field,body,"AED")
    return None


def readings(kind,pages,*,currency=None,current=False):
    """Offer the printed unit only if all applicable totals agree.

    A rate is never proposed. The reviewer still has to confirm the
    currency, choose the records and supply a dated conversion rate.
    """
    totals=[]
    units=set()
    allowed=set(fields(kind,current=current))
    for page,body in enumerate(pages,1):
        for line,excerpt in enumerate(body.splitlines(),1):
            if not excerpt.strip() or len(excerpt)>280:
                continue
            keys,detail=_statement(excerpt)
            options=allowed.intersection(keys)
            if len(options)!=1:
                continue
            key=options.pop()
            if FACTS[key].field=="money" and (match:=MONEY_LINE.fullmatch(detail)):
                units.add(_unit(match))
            totals.append((key,detail,page,line))
    printed=next(iter(units)) if len(units)==1 else None
    chosen=currency or printed
    found={}
    for key,detail,page,line in totals:
        if not chosen and FACTS[key].field=="money":
            continue
        value=_literal(key,detail,chosen or "AED")
        if value is not None:
            found.setdefault(key,[]).append({"page":page,"line":line,"value":value})
    return printed,found


def suggest(kind,pages):
    return readings(kind,pages,currency="AED")[1]


class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,str_strip_whitespace=True,allow_inf_nan=False)


class Selection(Strict):
    page: int = Field(ge=1,le=12)
    line: int = Field(ge=1,le=96000)
    value: str = Field(min_length=1,max_length=22)


class Decision(Strict):
    id: str = Field(pattern="^EV-[A-F0-9]{16}$")
    confirm: Literal[True]
    reference: str = Field(min_length=2,max_length=120)
    issued: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    entries: dict[str,Selection] = Field(min_length=1,max_length=24)
    currency: str = Field(default="AED",pattern="^[A-Z]{3}$")
    rate: str = Field(default="1",pattern=r"^(?:0|[1-9]\d{0,5})(?:\.\d{1,9})?$")
    rate_source: str = Field(default="",max_length=140)
    association: str = Field(default="",max_length=180)
    supersedes: list[str] = Field(default_factory=list,max_length=6)
    note: str = Field(default="",max_length=320)

    @field_validator("rate", mode="before")
    @classmethod
    def exchange_digits(cls, value):
        return value.translate(DIGITS) if isinstance(value, str) else value


class Reason(Strict):
    id: str = Field(pattern="^EV-[A-F0-9]{16}$")
    confirm: Literal[True]
    note: str = Field(min_length=5,max_length=320)


def validate_text(*parts):
    if any(UNSAFE.search(s) or "\n" in s or "\r" in s for s in parts):
        raise ValueError("Remove non-printing characters from the source details.")


def _read(field,answer,line,currency,fx):
    raw=clean(answer)
    keys,body=_statement(line)
    if field not in keys:
        raise ValueError("Choose the line labelled for this field. An assessment cannot stand in for a payment.")
    category=FACTS[field].field
    literal=_literal(field,body,currency)
    if literal is None:
        raise ValueError("Use one labelled final amount and currency or a single explicit yes/no. Ask for a clear statement if the line has several possible meanings.")
    if category=="boolean":
        if raw not in YES+NO or (literal=="yes")!=(raw in YES):
            raise ValueError("The selected line must explicitly support the yes or no value.")
        return raw in YES
    if not PLAIN.fullmatch(raw) or Decimal(raw)>FULL_VALUE:
        raise ValueError("Enter an exact non-negative amount without grouping separators.")
    if len(literal)>22 or Decimal(literal)!=Decimal(raw):
        raise ValueError("The statement does not give that exact amount for this field.")
    if category=="days":
        if not raw.isdigit() or not 0<=int(raw)<=3650:
            raise ValueError("Use the actual number of days in a ten-year range.")
        return int(raw)
    total=Decimal(raw)*fx
    if total>FULL_VALUE:
        raise ValueError("Converted amount exceeds this ledger’s limit.")
    return as_number(total)


def _identity_in(needle,text):
    # Prevent REF-12 matching REF-123 or REF-12-B.
    return bool(re.search(r"(?<![\w/-])"+re.escape(needle.casefold())+r"(?![\w/-])",text.casefold()))


def status_conflict(kind, pages, facts=None):
    """Check the narrative as well as the human's selected line.

    A negative decision on preference can be valid evidence. Read the
    explicit value for pending documents so a real denial can be filed.
    """
    from cepa.outcome_status import screen
    if kind in {"assessment", "adjustment", "import"}:
        field = "claimed" if kind == "import" else "granted"
        if field not in (facts or {}):
            flags = {_candidate(line, field) for page in pages for line in page.splitlines()} - {None}
            if flags == {"no"}:
                facts = {**(facts or {}), field: {"amount": False}}
    return screen(kind, pages, facts)


def source_conflict(kind, pages, facts=None, *, exercise=False):
    """The simulation gate depends on the source context, never selected fields."""
    from cepa.outcome_status import simulation_marker
    return status_conflict(kind, pages, facts) or (None if exercise else simulation_marker(pages))


def _review_source(req,doc,shipment):
    text="\n".join(doc["pages"])
    if not _identity_in(req.reference,text):
        raise ValueError("Locate the exact document reference in the uploaded evidence.")
    ship=shipment["shipment_id"]
    if not _identity_in(ship,text) and len(req.association)<10:
        raise ValueError("Explain the link between this reference and the shipment.")
    observed={}
    for line in text.splitlines():
        if not line.strip():
            continue
        normalized=clean(line)
        ref=re.fullmatch(r"(?:reference|ref|المرجع)\s*[:=]\s*(.+)",normalized)
        if ref and ref[1]!=clean(req.reference):
            raise ValueError("Check the document reference against the labelled original.")
        issued=re.fullmatch(r"(?:issued(?: on)?|date of issue|تاريخ الإصدار|تاريخ الاصدار)\s*[:=]\s*(\d{4}-\d{2}-\d{2})",normalized)
        if issued and issued[1]!=req.issued:
            raise ValueError("The recorded issue date conflicts with the date printed on the source.")
        lot=re.fullmatch(r"(?:shipment(?: id)?|رقم الشحنة|الشحنة)\s*[:=]\s*(.+)",normalized)
        if lot and not _identity_in(clean(ship),lot[1]):
            raise ValueError("This source names a different shipment. Resolve the reference first.")
        keys,body=_statement(line)
        # A section title can begin with an alias ("Freight & insurance").
        # Only value-bearing lines and explicit field assignments count here.
        if not re.search(r"[0-9:=|]|\b(?:yes|no|true|false|نعم|لا|مؤكد)\b",normalized):
            continue
        for key in req.entries.keys() & keys:
            value=_literal(key,body,req.currency)
            if value is None:
                raise ValueError("The same field has an ambiguous amount, currency or decision. Request a clear statement.")
            comparable=value if FACTS[key].field=="boolean" else Decimal(value)
            if observed.setdefault(key,comparable)!=comparable:
                raise ValueError("Multiple source values conflict. Provide a corrected statement.")
    return observed


def verify(req,doc,shipment,day):
    from cepa.outcome_scope import scan, conversion_issue
    validate_text(req.note,req.rate_source,req.association,req.reference)
    if date.fromisoformat(req.issued)>day:
        raise ValueError("A future-dated record cannot evidence an actual result.")
    kind=doc["kind"]
    _, conflict = scan(kind, doc["pages"], shipment, case_id=doc.get("case_id"), currency=req.currency, as_of=day)
    if flag := doc.get("source_conflict") or conflict:
        raise ValueError(f"Page {flag['page']}, line {flag['line']}. {flag['text'][0]}")
    fx=Decimal(req.rate)
    if fx<=0 or (req.currency=="AED" and fx!=1) or (req.currency!="AED" and
            ("rate" not in req.model_fields_set or conversion_issue(req.currency, req.rate_source, req.issued, day))):
        raise ValueError("For foreign currency supply a positive rate and a dated source for AED conversion. "
                         "Use source name and YYYY-MM-DD, no later than review.")
    current=doc.get("current_materials",False)
    if set(req.entries)-set(fields(kind,current=current)):
        raise ValueError("Use evidence that supports this particular field.")
    _review_source(req,doc,shipment)
    anchors={}
    used=set()
    for k,v in req.entries.items():
        try:
            excerpt=doc["pages"][v.page-1].splitlines()[v.line-1]
        except IndexError as exc:
            raise ValueError("The evidence locator does not exist.") from exc
        if not excerpt.strip() or len(excerpt)>600:
            raise ValueError("Use a short, readable source line.")
        address=(v.page,v.line)
        if address in used:
            raise ValueError("Use one distinct source line per field.")
        used.add(address)
        value=_read(k,v.value,excerpt,req.currency,fx)
        if k in {"declared_aed","comparison_value_aed","assessed_value_aed","alt_value_aed"} and value<=0:
            raise ValueError("Valuation must be greater than zero.")
        if k in {"rejected","certificate_issued","dispatched"} and not value:
            raise ValueError("That record does not establish this milestone.")
        anchors[k]={**v.model_dump(),"amount":value,"text":excerpt}
    flag = source_conflict(kind, doc["pages"], anchors, exercise=doc.get("exercise", False))
    if flag:
        raise ValueError(f"Page {flag['page']}, line {flag['line']}. {flag['text'][0]}")
    return {**req.model_dump(exclude={"confirm","entries"}),"facts":anchors,
            "scope":statement(kind,current),"document_hash":doc["signature"],
            **({"allocation":doc["allocation"]} if kind=="supplier" and "allocation" in doc else {})}
