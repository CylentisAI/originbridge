"""Ask for consequential missing facts one at a time without guessing a declaration.

An uploaded note never answers these questions by itself. A typed answer can
provide an attributed fact for this planning screen, never supplier authority.
"""
from __future__ import annotations

from datetime import timedelta
import re

from cepa.agent import resolve_missing_origin
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.schedules import as_of_today, calendar_day
from cepa.sourcing import dated_shipment

PROCESSES = {
    "formulation": "chemical_formulation_blending",
    "تركيب": "chemical_formulation_blending",
    "machining": "machining_assembly_testing",
    "تشغيل": "machining_assembly_testing",
    "fabrication": "extrusion_fabrication",
    "تصنيع": "extrusion_fabrication",
    "roasting": "roasting_conching_processing",
    "تحميص": "roasting_conching_processing",
    "repacking": "simple_repackaging_labeling",
    "تعبئة": "simple_repackaging_labeling",
    "dilution": "simple_dilution_mixing",
    "تخفيف": "simple_dilution_mixing",
}
HOLD = (
    "Send “Screen as is” to stop with the gaps recorded.",
    "أرسل «افحص كما هي» لإيقاف التحليل مع توثيق النواقص.",
)


def budget(draft, days=None):
    """Answering a follow-up tomorrow must not silently buy another day."""
    today = as_of_today()
    if days is not None:
        draft["by"] = (today + timedelta(days=days)).isoformat()
    if draft.get("by"):
        draft["days"] = (calendar_day(draft["by"]) - today).days
        if draft["days"] <= 0:
            draft.pop("days")
            draft.pop("by")


def _answer(order, pending, phrase):
    kind = pending["kind"]
    if kind == "classification":
        from cepa.national import destination_key, document_key
        raw = re.sub(r"^(?:(?:product|national)\s+)?(?:hs(?: code)?|رمز المنتج|الرمز الوطني)\s*[:：]?\s*",
                     "", phrase.strip(), flags=re.I)
        corridor = order.destination_corridor
        digits, control = destination_key(corridor, raw)
        if (not digits.startswith(pending["prefix"]) or len(digits) <= 6 or
                not document_key(corridor, raw, calendar_day(pending["on"]))):
            return None
        return order.model_copy(update={"product_hs_code": digits + (control or "")})
    if kind == "member":
        countries = {"kazakhstan":"KZ", "كازاخستان":"KZ", "armenia":"AM", "أرمينيا":"AM",
                     "belarus":"BY", "بيلاروسيا":"BY", "kyrgyzstan":"KG", "قيرغيزستان":"KG",
                     "russia":"RU", "روسيا":"RU"}
        member = countries.get(phrase.casefold(), phrase.upper())
        if member in countries.values():
            return order.model_copy(update={"import_country":member})
    if kind == "production_record":
        from cepa.production_review import answer
        if record := answer(phrase, pending["scope"]):
            return order.model_copy(update={"process_record": record})
        return None
    if kind == "parts":
        if phrase.casefold() in {"parts same heading", "same heading", "القطع من نفس البند", "نفس البند"}:
            return order.model_copy(update={"parts_heading":"same_heading"})
        if phrase.casefold() in {"parts different heading", "different heading", "القطع من بند آخر", "بند آخر"}:
            return order.model_copy(update={"parts_heading":"otherwise"})
    if kind == "exw":
        match = re.fullmatch(
            r"(?:exw|ex[- ]works|سعر المصنع)\s+(?:AED\s+)?(\d{1,3}(?:,\d{3})+|\d{1,13})(\.\d{1,2})?(?: درهم)?",
            phrase, re.I)
        if match and re.search(r"\b(?:AED|درهم)\b", phrase, re.I):
            value = float(match[1].replace(",", "") + (match[2] or ""))
            if 0 < value <= order.fob_value_aed:
                return order.model_copy(update={"ex_works_value_aed":value})
    if kind == "process":
        match = re.fullmatch(r"(?:UAE process|تصنيع الإمارات)\s*[:：]?\s*(\w+)", phrase, re.I)
        op = match and PROCESSES.get(match[1].casefold())
        if op:
            return order.model_copy(
                update={"manufacturing_operation": op, "confirmed_final_manufacture_uae": True}
            )
    if kind == "origin":
        answer = re.fullmatch(
            r"(?:Origin|منشأ)\s+(\S+)\s+([A-Za-z]{2})\s+(\d{4}-\d\d-\d\d)\s+(.{3,120})", phrase, re.I
        )
        if answer and answer[1].upper() == pending["line"].upper():
            line, country, expiry, ref = pending["line"], answer[2].upper(), answer[3], answer[4]
            row = next(b for b in order.bom_lines if b.line_id == line)
            if row.origin_country and row.origin_country != country:
                raise ValueError("The declaration conflicts with the stated origin.")
            if calendar_day(expiry) < calendar_day(pending["through"]):
                raise ValueError("The declaration expires before shipment.")
            new = resolve_missing_origin(order, line_id=line, origin_country=country, origin_verified=True)
            match = next(b for b in new.bom_lines if b.line_id == line)
            match.source_reference = f"Exporter checked declaration · {ref}"
            match.declaration_expiry_date = expiry
            return new
    if kind == "value":
        match = re.fullmatch(
            r"(?:Customs value AED|قيمة الجمارك)\s+(\d{1,3}(?:,\d{3})+|\d{1,13})(\.\d{1,2})?(?: درهم)?",
            phrase,
            re.I,
        )
        if match:
            amount = float(match[1].replace(",", "") + (match[2] or ""))
            if 0 < amount <= 1e13:
                return order.model_copy(update={"customs_value_aed": amount})
    if kind == "replace":
        match = re.fullmatch(r"(?:Can switch|يمكن استبدال)\s+(\S+)", phrase, re.I)
        if match and match[1].upper() in pending["lines"]:
            return order.model_copy(
                update={
                    "bom_lines": [
                        b.model_copy(update={"swappable": True})
                        if b.line_id.upper() == match[1].upper()
                        else b
                        for b in order.bom_lines
                    ]
                }
            )
    return None


def collect(draft, order, event=None):
    """A precise shortfall goes back to the exporter. Other holds remain holds."""
    previous = draft.get("pending")

    def need(kind, en, ar, **info):
        question = (en + "\n\n" + HOLD[0], ar + "\n\n" + HOLD[1])
        draft["pending"] = {"kind": kind, "question": question, **info}
        draft["order"] = order.model_dump()
        return None, question

    if previous:
        fallback = (None, tuple(previous["question"]))
        if not event or not event.user_command:
            return fallback
        if event.body.casefold() in {"screen as is", "افحص كما هي"}:
            return order, None
        try:
            revised = _answer(order, previous, event.body)
        except ValueError:
            return None, (
                "That origin or expiry conflicts with this shipment. Check the source before continuing.\n"
                + fallback[1][0],
                "يتعارض المنشأ أو تاريخ الانتهاء مع الشحنة. تحقق من الدليل أولاً.\n" + fallback[1][1],
            )
        if not revised:
            return fallback
        order = ShipmentInput.model_validate(revised.model_dump())
    assessed, window = dated_shipment(order, as_of_today(), draft["days"])
    v = evaluate_shipment(assessed)
    record = v.evidence["national"]
    detail = v.evidence.get("material_test", {})
    if order.destination_corridor == "UAE-EAEU" and not order.import_country:
        return need(
            "member", "Which EAEU country will clear this shipment? Reply KZ, AM, BY, KG or RU. Only Kazakhstan has a domestic duty screen.",
            "في أي دولة سيتم التخليص الجمركي؟ أرسل KZ أو AM أو BY أو KG أو RU. فحص الرسم المحلي متاح لكازاخستان فقط.")
    if (v.status == "HOLD_CLASSIFICATION" and record["state"] == "classification" and
            record.get("digits") and 6 <= len(record["code"]) < record["digits"]):
        prefix = record["code"][:6]
        from cepa.national import code_format
        name, name_ar = code_format(record)
        return need("classification",
            f"HS {prefix} identifies a family. What is the complete {name} confirmed by the importer for {record['country']}? I kept your costs. I won’t add a suffix.",
            f"الرمز {prefix} يحدد الفئة. أرسل {name_ar} وفق تأكيد المستورد في {record['country']}. احتفظت بالتكاليف ولن أضيف أرقاماً من عندي.",
            prefix=prefix, on=record["as_of"])
    if (
        v.status == "HOLD_EVIDENCE"
        and order.confirmed_final_manufacture_uae is not False
        and (order.confirmed_final_manufacture_uae is None or order.manufacturing_operation == "unconfirmed")
    ):
        return need(
            "process",
            "Where did final production take place? If you can confirm it was in the UAE, type “UAE process” followed by formulation, machining, fabrication, roasting, repacking or dilution. Don’t choose a process that doesn’t fit.",
            "أين تم الإنتاج النهائي؟ إذا كان في الإمارات فاكتب «تصنيع الإمارات» ثم تركيب أو تشغيل أو تصنيع أو تحميص أو تعبئة أو تخفيف حسب الواقع فقط.",
        )
    if v.status == "HOLD_EVIDENCE" and detail:
        if (check := record.get("process_check")) and check["question"]:
            from cepa.production_review import PROMPT
            return need("production_record",
                        *(check["note"][i] + " " + check["place"][i] + "\n" + PROMPT[i] for i in (0, 1)),
                        scope=check["scope_sha256"])
        pending = set(detail["review"])
        if not order.ex_works_value_aed and any("ex-works price" in p for p in pending):
            return need("exw",
                "What is the ex-works price in AED? Reply “EXW AED” and the amount. I won’t substitute FOB.",
                "ما سعر باب المصنع بالدرهم؟ اكتب «سعر المصنع» ثم المبلغ و«درهم». لن أستخدم سعر التصدير بديلاً.")
        if not order.parts_heading and any("four-digit heading" in p for p in pending):
            return need("parts",
                "Does the product share a four-digit heading with its parts? Confirm “Same heading” or “Different heading” after checking the rule.",
                "هل تشترك السلعة وقطعها في بند من أربع خانات؟ بعد مراجعة القاعدة أكّد «نفس البند» أو «بند آخر».")
    if v.status == "HOLD_MISSING_ORIGIN_FACTS" and v.blocking_questions:
        missing = v.blocking_questions[0]
        line = missing.line_id
        return need(
            "origin",
            f"{missing.question_en}\nOnly after checking the declaration, reply “Origin {line}” followed by the two-letter country code, expiry (YYYY-MM-DD) and document reference. I’ll record your check. I cannot verify the issuer.",
            f"{missing.question_ar}\nبعد فحص الإقرار فقط اكتب «منشأ {line}» ثم رمز الدولة من حرفين وتاريخ الانتهاء (YYYY-MM-DD) والمرجع. سأوثق فحصك دون التحقق من جهة الإصدار.",
            line=line,
            through=max(window.ship_by, assessed.import_day()).isoformat(),
        )
    if (v.status in ("DOES_NOT_QUALIFY", "QUALIFIES") and order.customs_value_aed is None
            and record["calculation_supported"]):
        return need(
            "value",
            "What customs value should I model? Type “Customs value AED” and an amount. The export price alone doesn’t establish it.",
            "ما القيمة الجمركية المفترضة للحساب؟ اكتب «قيمة الجمارك» ثم المبلغ بالدرهم. لا يكفي سعر التصدير وحده.",
        )
    if (
        v.status == "DOES_NOT_QUALIFY"
        and v.economics["available"]
        and not any(b.swappable for b in order.bom_lines)
    ):
        choices = [
            b for b in order.bom_lines if not b.is_indirect_material and b.packaging_role != "transport"
        ]
        if choices:
            rows = "\n".join(f"{b.line_id} · {b.description[:46]}" for b in choices[:8])
            return need(
                "replace",
                f"Which input has the buyer cleared for substitution? Type “Can switch” and one line ID. This does not approve a supplier.\n{rows}",
                f"أي مكوّن وافق المشتري على استبداله؟ اكتب «يمكن استبدال» ثم معرّف السطر. هذا ليس اعتماداً للمورد.\n{rows}",
                lines=[b.line_id.upper() for b in choices],
            )
    return order, None
