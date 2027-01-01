"""Translate chat, voice transcripts and supported files into evidence, never authority."""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
import re

from cepa.duration_text import days_ar, days_en
from cepa.suppliers import DIRECTORY_BY_ID
import unicodedata

from cepa.collection import budget, collect
from cepa.desk import _days
from cepa.intent import normalize
from cepa.intake import (
    _offline_parse_messy_text,
    _parse_spreadsheet_with_meta,
    detect_corridor,
    parse_uploaded_file,
)
from cepa.models import ShipmentInput
from cepa.schedules import as_of_today

SHEET = {".xlsx", ".csv", ".tsv", ".pdf", ".txt", ".docx", ".json"}
AUDIO = {".ogg", ".oga", ".opus", ".m4a", ".mp3", ".wav", ".webm", ".mp4", ".aac", ".amr"}
PHOTOS = {".jpg", ".jpeg", ".png"}
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫", "01234567890123456789,.")
CLEAN = re.compile(r"[\x00-\x08\x0b-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
DAY = r"(?:calendar\s+)?(?:days?|أيام|ايام|يوم(?:اً|ا|ًا)?)"
_FORWARDED = re.compile(
    r"^\s*(?:(?:[-— ]*)?(?:fwd|forwarded(?: (?:message|many times))?|(?:ال)?رسالة معاد توجيهها|"
    r"(?:تمت? )?إعادة (?:ال)?توجيه|معاد توجيهها?)\s*(?:[:：\-]|\n)|"
    r"(?:the )?(?:supplier|vendor)\s+[\w-]+\s+(?:just )?(?:wrote|said|replied|told me)\s*[:：]|"
    r"(?:قال|كتب|رد) المورد\s+[\w-]+\s*[:：])", re.I)


_REPLY_HEADER = re.compile(
    r"^(?:check\s+(?:the\s+)?(?:supplier(?:['’]s)?\s+)?reply|(?:ا?فحص)\s+(?:ال)?رد(?:\s+المورد)?)(?![^\W\d_])")
_POLITE = re.compile(r"^(?:please|can you|could you|من فضلك|هل يمكنك)(?:[\W_]+|$)")


def research_header(text):
    """Recognise a pre-check independently of whether its reference is valid.

    The words after the header may be a supplier's instructions to somebody
    else. Consume the entire envelope before classifying exporter decisions.
    Skip only leading formatting, list numbers and explicit courtesy phrases.
    """
    from cepa.discovery.contracts import normalize as normal
    header = _FORWARDED.sub("", CLEAN.sub("", text), count=1)
    value = re.sub(r"^[\W\d_]+", "", normal(header))
    for _ in range(2):
        value = _POLITE.sub("", value, count=1)
    match = _REPLY_HEADER.match(value)
    if not match:
        return None
    action = "check reply" if value.startswith("check") else "افحص الرد"
    return action + " " + " ".join(value[match.end():].split())


def research_reply(text):
    """Only apply to exporter messages. A supplier's own STOP takes priority."""
    return research_header(text) is not None


def conversation_language(text):
    """Use the question's language, without resetting it for codes or a supplier ID."""
    tokens = [word.casefold() for word in re.findall(r"[a-zA-Z]+|[ء-ي]+", text)
              if len(word) > 1 and word.casefold() not in {"aed", "hs", "pdf", "uae", "rvc", "fob", "moq", "cepa"}]
    if not tokens:
        return ""
    if tokens[0] in {"what", "when", "where", "why", "which", "how", "who", "is", "can", "will", "could"}:
        return "en"
    if tokens[0] in {"ما", "متى", "أين", "لماذا", "أي", "كيف", "هل", "كم", "من", "مين", "ماذا", "شو", "وش", "وين"}:
        return "ar"
    if len(tokens) < 2:
        return ""
    arabic = sum(not word.isascii() for word in tokens)
    return "ar" if arabic * 2 > len(tokens) else "en" if arabic * 2 < len(tokens) else ""


@dataclass(frozen=True)
class Incoming:
    mid: str
    text: str = ""
    action: str = ""
    filename: str = ""
    file: bytes | None = None
    context: str = ""
    voice: bool = False
    # Filled by the server, never from a channel's input JSON.
    suggestion: str = ""
    problem: str = ""
    language: str = ""
    pages: tuple[str, ...] = ()
    forwarded: bool = False

    @property
    def body(self):
        return self.text.strip().translate(DIGITS)

    @property
    def user_command(self):
        return not (self.voice or self.file is not None or self.problem or self.forwarded)

    @property
    def suffix(self):
        return Path(self.filename).suffix.lower()

    def validate(self):
        if (
            not all(isinstance(value, str) for value in (self.mid, self.text, self.filename, self.action, self.context))
            or self.file is not None and not isinstance(self.file, bytes)
            or not isinstance(self.pages, tuple)
            or len(self.pages) > 60 or any(not isinstance(page, str) for page in self.pages)
            or sum(len(page) for page in self.pages) > 500_000
            or not 1 <= len(self.mid) <= 256
            or len(self.text) > 5000
            or len(self.action) > 200
            or len(self.filename) > 180
            or len(self.context) > 256
            or (self.file is not None and not 1 <= len(self.file) <= 4 * 1024 * 1024)
            or not (self.body or self.action or self.file or self.problem)
            or (self.action and (self.text or self.file is not None or self.voice or self.forwarded))
        ):
            raise ValueError("Send a message, a button response or one file up to 4 MB.")
        forwarded = self.forwarded or bool(_FORWARDED.match(self.text))
        return replace(self, forwarded=forwarded,
                       filename=CLEAN.sub("", self.filename.replace("\\", "/").split("/")[-1]))

    def display(self):
        ref = (
            {"file": self.filename, "bytes": len(self.file), "digest": sha256(self.file).hexdigest()}
            if self.file
            else {}
        )
        return {"en": self.text, "ar": self.text, **ref, "voice": self.voice,
                **({"forwarded": True} if self.forwarded else {})}

    def offer_inputs(self):
        """Only prepared evidence. No attachment, caption or transcript is a decision."""
        if self.problem:
            raise ValueError("Unreadable supplier evidence.")
        if self.file:
            meta = {"filename": self.filename, "cover_text": self.body}
            if self.suffix == ".pdf":
                return {**meta, "pdf_bytes": self.file}
            if self.suffix in PHOTOS | {".txt", ".text"} and self.pages:
                return {**meta, "raw_text": "\n".join(self.pages), "file_original": self.file}
            raise ValueError("Use a readable quotation file.")
        return {"raw_text": self.text, "voice": self.voice}



def opted_out(text):
    """Recognise explicit opt-outs even alongside a price or explanation.

    A quoted example (for example, "reply STOP to opt out") is not a
    direction. A refusal to supply goods alone is not a contact withdrawal.
    """
    if _FORWARDED.match(text):
        return False
    value = re.sub(r"[\u064b-\u065f\u0640]", "", text.strip().casefold())
    value = re.sub(r"\s+", " ", value).strip(" .,!?،؟؛")
    if re.fullmatch(r"(?:please )?(?:stop(?: all)?|unsubscribe|opt[- ]?out|leave|remove me|"
                    r"توقف|إلغاء(?: الاشتراك)?|الغاء(?: الاشتراك)?)(?: please)?", value):
        return True
    request = (
        r"(?:stop (?:all |sending (?:me |us )?)?(?:messag(?:ing|es)|contact(?:ing)?|calls?|emailing|"
        r"calling|texting|sending|following up)(?: (?:with )?(?:me|us)|(?=$|[.!;?,،؟؛]))|"
        r"(?:never|do not|don['’]?t|dont) (?:ever )?(?:contact|message|text|call|email|ping|bother|reach out to|"
        r"send (?:anything |messages? )?to|send) (?:me|us|this (?:phone|number|account))|"
        r"leave (?:me|us) alone|stop (?:bothering|pinging|chasing) (?:me|us)|"
        r"(?:no|stop) (?:further|more|any further) (?:communication|requests?|messages?|calls?|contact)"
        r"(?=$|[.!;?,،؟؛]| (?:to|with|for) (?:me|us))|"
        r"(?:remove|take) (?:me|us|my number|our number) (?:from|off)|"
        r"unsubscribe (?:me|us)|(?:i|we) (?:withdraw|revoke) (?:my |our )?consent(?=$|[.!;?,،؟؛]| to (?:contact|message) (?:me|us))|"
        r"(?:أوقف|اوقف|إلغاء|الغاء|توقف عن) (?:الرسائل|التواصل|مراسلتي|الاشتراك|الاتصال)(?! (?:مع|إلى|الى)\b)|"
        r"(?:و?لا|ما (?:أبيك|ابيك|أبغاك|ابغاك)) (?:تراسل(?:ني|نا)|تكلم(?:ني|نا)|"
        r"تتواصل مع(?:ي|نا)|تتصل (?:بي|بنا)|ترسل (?:لي|لنا))|(?:احذف|شيل) (?:رقمي|رقمنا))"
    )
    return bool(re.search(
        r"(?:^|[.!?،؟:؛;,]\s*|\b(?:and|but|so|can you|could you|would you|please|رجاء|خلاص|من فضلك)\s+)"
        r"(?:please |kindly |رجاء |من فضلك )?" + request + r"\b", value))


def change_request(text):
    # Exact edits only. What-ifs, quoted instructions, negations and questions stay read-only.
    term = text.casefold().strip().rstrip(".!")
    edit = re.fullmatch(
        rf"(?:please )?(?:(?:set|change|move|update) (?:the |my )?(?:shipping |buyer )?"
        rf"deadline (?:to |in )?|(?:حدد|عدل|غيّر|غير) (?:المهلة|الموعد) (?:إلى |الى |لـ ?)?)"
        rf"([1-9]\d{{0,2}})\s*{DAY}",
        term,
    )
    if edit:
        return {"days": int(edit[1])}
    reserve = re.fullmatch(
        rf"(?:please )?(?:reserve|allow|احجز|خصص) (\d{{1,3}})\s*{DAY}"
        rf"(?: for (?:production|packing|checks)| after delivery| للتصنيع| بعد التسليم)?",
        term,
    )
    return {"reserve": int(reserve[1])} if reserve else None


def read_days(text):
    """Extract a single calendar window, never a duration from an offer or validity."""
    from cepa.recovery import relative_time, travel_duration
    if relative_time(text) or travel_duration(text):
        return None
    if re.search(
        r"\b(?:business|working|hours?|weekdays?|weeks?|valid|expires?|delivery|تحويل|عمل|ساعات|صالح|التسليم)\b"
        r"|\d\s*[-–,./]\s*\d+\s*" + DAY + r"|(?<!\w)-\d+\s*" + DAY,
        text,
        re.I,
    ):
        return None
    matches = _days(normalize(text))
    if len(matches) == 1 and 1 <= matches[0] <= 180:
        return matches[0]
    return None


SAMPLE_PROMPT = {
    "en": "We’re sending serum from Dubai to Mumbai in 12 days. Can we qualify if we change the packaging supplier?",
    "ar": "سنرسل شحنة سيروم من دبي إلى مومباي خلال 12 يوماً. هل نستوفي شروط المنشأ إذا غيّرنا مورد العبوات؟",
}


def demo(text):
    """One recogniser for explicit exercise choices on both the desk and phone.

    The local planner should not delay a known selection, even on a cold CPU.
    """
    command = text.casefold().strip(".!")
    if command in {"original rescue", "تجربة الإنقاذ الأصلية", "تجربة الانقاذ الاصلية"}:
        from cepa.sample_terms import BANK_DAYS
        return "founder", BANK_DAYS
    named = re.fullmatch(r"(?:source serum|named suppliers|توريد السيروم)(?: (\d{1,3})(?:[ -]*" + DAY + ")?)?", command)
    if named:
        return "directory", int(named[1] or 21)
    if text in {"Sample · " + SAMPLE_PROMPT["en"], "تجربة · " + SAMPLE_PROMPT["ar"]}:
        return "practice", 12
    m = re.fullmatch(
        r"(?:start |try |run |ابدأ )?(?:a )?(?:demo|sample|تجربة|جرب|جرّب)"
        r"(?: (?:the )?(?:serum|shipment|الشحنة|المصل|السيروم))?"
        r"(?: (manual|quiet|clean|paired|يدوي|بطيء|مباشر|مقترن))?"
        rf"(?:[ ,،·\-]+(?:in |خلال )?([0-9]{{1,3}})[ -]*{DAY})?[.!]?",
        text,
        re.I,
    )
    if not m:
        return None
    variant = (m[1] or "practice").lower()
    return {"يدوي": "manual", "بطيء": "quiet", "مباشر": "clean", "مقترن": "paired"}.get(
        variant, variant
    ), int(m[2] or "12")


def possible_quote(text):
    if re.search(
        r"[?؟]|^(?:what|why|how|when|if|can|should|will|could|would|هل|لو|ماذا|كم|لماذا)\b", text, re.I
    ):
        return False
    return bool(
        re.search(r"^(?:quote|offer|supplier reply|عرض|رد المورد)\s*[:\-،]\s*", text, re.I)
        or (
            re.search(r"(?:\bAED\b|درهم|\bDHS\b)", text, re.I)
            and re.search(r"\b(?:delivery|deliver|lead time|التسليم|تسليم|التوريد)\b", text, re.I)
        )
    )


def _save_sheet(draft, event, hints):
    data, name = event.file, event.filename
    if event.suffix in PHOTOS and event.pages:
        data, name = "\n".join(event.pages).encode(), "photo-transcription.txt"
    elif event.suffix not in SHEET:
        raise ValueError("Unsupported cost sheet format.")
    # Always run the real router first, including its archive size/macro checks.
    try:
        ship, _ = parse_uploaded_file(
            data,
            name,
            corridor=hints["destination_corridor"],
            product_hs_code=hints["product_hs_code"],
            fob_value_aed=hints.get("fob_value_aed"),
            use_live_llm=False,
        )
    except ValueError as exc:
        # A plain bill can arrive before the exporter provides the invoice amount.
        from pydantic import ValidationError

        if (
            event.suffix not in {".csv", ".tsv", ".xlsx"}
            or not isinstance(exc, ValidationError)
            or any(e["loc"] != ("fob_value_aed",) for e in exc.errors())
        ):
            raise
        rows, _ = _parse_spreadsheet_with_meta(data, name)
        if not rows:
            raise
        draft["rows"] = [b.model_dump() for b in rows]
    else:
        draft["sheet"] = ship.model_dump()
    draft["source"] = {"name": event.filename, "digest": sha256(event.file).hexdigest(),
                       "ocr": event.suffix in PHOTOS}


def intake(draft, event):
    """Accumulate independent facts across messages. Blanks cannot invent a sample."""
    text = unicodedata.normalize("NFKC", event.body)
    if event.forwarded:
        text = ""
    budget(draft)
    if draft.get("pending"):
        if not draft.get("days"):
            days = read_days(text)
            if not days:
                return None, (
                    "The original deadline has passed. Give me a new number of days.",
                    "انتهت المهلة السابقة. حدّد عدد الأيام الجديد.",
                )
            budget(draft, days)
            return collect(draft, ShipmentInput.model_validate(draft["order"]))
        return collect(draft, ShipmentInput.model_validate(draft["order"]), event)
    if (draft.get("mandate_note") or draft.get("negotiating")) and not event.file and not event.forwarded:
        from cepa.negotiation_chat import shipment_facts
        text = shipment_facts(text, draft)
    prior = draft.get("note", "")
    if len(text) + len(prior) > 9000:
        raise ValueError("Start a fresh assessment for longer notes.")
    if event.file and (draft.get("sheet") or draft.get("rows")):
        raise ValueError("Start another assessment for a different sheet.")
    days = read_days(text)
    correction = change_request(text) if event.user_command else None
    if correction and "days" in correction and 1 <= correction["days"] <= 180:
        budget(draft, correction["days"])
        draft.pop("confirm_days", None)
    elif days and draft.get("days") and days != draft["days"]:
        # A second unlabelled window could be a delivery promise or revised
        # date. Keep the sheet while the owner confirms the intended change.
        draft["confirm_days"] = True
    elif days:
        budget(draft, days)
    elif not draft.get("days") and re.fullmatch(r"[1-9]\d{0,2}", text) and int(text) <= 180:
        budget(draft, int(text))
    note = (prior + "\n" + text).strip()
    draft["note"] = note
    fields = _offline_parse_messy_text(note)
    from cepa.intake import CORRIDOR_DEST_KEYWORDS
    standalone = text.casefold().strip(" .!?؟")
    if event.user_command and any(standalone in names for _, names in CORRIDOR_DEST_KEYWORDS):
        answer = detect_corridor("Shipment to " + standalone)
        if (draft.get("corridor") and draft["corridor"] != answer or
                fields.get("destination_corridor") not in (None, "UAE-UNSET", answer)):
            draft["conflict"] = "destination_corridor"
        elif answer != "UAE-UNSET":
            draft["corridor"] = answer
    if draft.get("corridor"):
        fields["destination_corridor"] = draft["corridor"]
    if event.file:
        _save_sheet(draft, event, fields)
    if draft.get("sheet"):
        sheet = draft["sheet"]
        for k in ("destination_corridor", "product_hs_code", "fob_value_aed",
                  "ex_works_value_aed", "expected_import_date", "import_country"):
            if k not in fields:
                continue
            if sheet.get(k) and sheet[k] != "UAE-UNSET":
                if (
                    fields.get(k)
                    and fields[k] != "UAE-UNSET"
                    and str(fields[k]).replace(".", "") != str(sheet[k]).replace(".", "")
                ):
                    draft["conflict"] = k
            else:
                sheet[k] = fields.get(k)
        fields = sheet
    elif draft.get("rows"):
        fields["bom_lines"] = draft["rows"]
    if (draft.get("declared_value") is not None and fields.get("fob_value_aed") is not None
            and draft["declared_value"] != fields["fob_value_aed"]):
        draft["conflict"] = "declared_value"
    if draft.get("conflict"):
        return None, (
            "The sheet and note disagree. Start a new shipment with consistent destination, HS and FOB.",
            "تختلف بيانات الملف والرسالة. ابدأ شحنة جديدة بعد توحيد الوجهة والرمز وقيمة التصدير.",
        )
    if draft.get("confirm_days"):
        return None, (
            "I have conflicting deadlines. Confirm the calendar days remaining with “Set deadline to 12 days”, replacing 12 with your number. I kept the sheet if provided.",
            "لدي مهل متعارضة. أكد الأيام المتبقية بكتابة «حدد المهلة إلى 12 يوم» واستبدل 12 بعدد الأيام. احتفظت بالملف إن أرسلته.",
        )
    if not draft.get("days"):
        if fields.get("expected_shipment_date"):
            from cepa.schedules import calendar_day

            delta = (calendar_day(fields["expected_shipment_date"]) - as_of_today()).days
            if 1 <= delta <= 180:
                budget(draft, delta)
        if not draft.get("days"):
            return None, (
                "How many calendar days until shipment? I’ll allow for any earlier credit expiry.",
                "كم يوماً تقويمياً متبقياً حتى الشحن؟ سأراعي تاريخ انتهاء الاعتماد إن كان أقرب.",
            )
    if not fields.get("bom_lines"):
        return None, (
            f"I have {days_en(draft['days'], 'calendar')}. Send the cost sheet here, or paste the product HS, destination, FOB in AED and item costs with their origins. You can start before shipping documents arrive.",
            f"لديك {days_ar(draft['days'], calendar=True)}. أرسل ملف التكلفة أو اكتب رمز المنتج والوجهة وقيمة التصدير بالدرهم وتكاليف المكونات ومناشئها. يمكن البدء قبل وصول مستندات الشحن.",
        )
    if fields.get("destination_corridor") == "UAE-UNSET":
        return None, ("Which country is buying the shipment?", "إلى أي دولة ستُصدّر الشحنة؟")
    if not fields.get("product_hs_code"):
        return None, (
            "What is the finished product’s HS code? Reply with “Product HS” and the code.",
            "ما رمز التعرفة للمنتج النهائي؟ أرسل «رمز المنتج» متبوعاً بالرمز.",
        )
    if not fields.get("fob_value_aed"):
        return None, (
            "What is the shipment’s FOB value? Include AED and the amount.",
            "ما قيمة التصدير؟ أرسل القيمة بالدرهم.",
        )
    return collect(draft, ShipmentInput.model_validate(fields))


def sourcing_request(text):
    term = text.casefold().strip().rstrip("!")
    if term in {"reset sourcing", "clear sourcing limits", "إلغاء قيود التوريد", "الغاء قيود التوريد"}:
        return {"reset": True}
    skip = re.fullmatch(r"(?:skip|decline|exclude|استبعد|تجاوز) (?:(?:supplier|المورد) )?([a-z])", term)
    if skip:
        return {"skip": "AE-SAMPLE-" + skip[1].upper()}
    lead = re.fullmatch(r"(?:skip|decline|exclude|استبعد|تجاوز) (.+)", term)
    if lead:
        matches = [sid for sid, item in DIRECTORY_BY_ID.items()
                   if lead[1] in {sid.lower(), item.name.casefold(), sid.split("-")[1].casefold()}]
        if len(matches) == 1:
            return {"skip": matches[0]}
    limit = re.fullmatch(
        r"(?:set (?:the )?(?:extra )?(?:cost )?(?:limit|budget|cap)(?: to)?|"
        r"cap (?:additional|extra) cost at|حدد (?:سقف|حد) التكلفة)"
        r" (?:aed )?([0-9]{1,12}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)(?: aed| درهم)?",
        term,
    )
    if limit and ("aed" in term or "درهم" in term):
        return {"limit": float(limit[1].replace(",", ""))}
    return None


def sheet_changes(c, event):
    """Only add or correct document fields from the same workbook's shipment.

    A replacement bill, amount, batch or corridor needs its own assessment. An
    attachment cannot supply any permission, evidence attestation or reviewer.
    """
    from cepa.documents import DocumentChange, DocumentEdit

    incoming, _ = parse_uploaded_file(event.file, event.filename, use_live_llm=False)
    before = c["original_shipment"]
    # An owner's existing production check is carried by the case alone.
    # A new workbook may supply documents but cannot add or replace that check.
    exclude = {"assessment_date", "supporting_docs", "expected_shipment_date",
               "post_delivery_days", "process_record"}
    core = incoming.model_dump(exclude=exclude)
    if (
        core != {k: v for k, v in before.items() if k not in exclude}
        or incoming.expected_shipment_date != c["input_deadline"]
    ):
        raise ValueError("Different shipment.")
    changes = []
    fields = set(DocumentChange.model_fields) - {"kind", "index"}
    for d in incoming.supporting_docs:
        matches = [
            (i, row) for i, row in enumerate(before["supporting_docs"]) if row["doc_type"] == d.doc_type
        ]
        if len(matches) > 1:
            raise ValueError("Ambiguous document.")
        index, old = matches[0] if matches else (None, {})
        props = d.model_dump(include=fields, exclude_none=True)
        if not props.get("field_pages"):
            props.pop("field_pages", None)
        if not all(old.get(k) == v for k, v in props.items()):
            if old and d.doc_id != old.get("doc_id"):
                raise ValueError("Replacement document ID needs desk review.")
            changes.append(DocumentChange(kind=d.doc_type, index=index, **props))
    if not changes:
        raise ValueError("No new fields.")
    return DocumentEdit(revision=c["revision"], changes=changes)
