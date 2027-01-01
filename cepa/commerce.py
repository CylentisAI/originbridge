"""Private commercial workspace, deterministic chat answers and approval gate.

The gateway provides authenticated, owner-filtered snapshots. This module does
not read arbitrary cases or write to the network. The parent persists _save
and logs transitions in the same transaction as the idempotent command.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
import re

from cepa.duration_text import days_ar, days_en
from cepa.commerce_ledger import MODEL, PARTNER_FIELDS, QUOTE_CURRENCIES, TERMS, Terms, cash, digest, public, read_model
from cepa.commerce_questions import request as pricing_request
from cepa.commerce_screen import SOURCES, analyse, as_shipment, defaults, duty_condition
from cepa.investment_chat import investment_question
from cepa.quotes import normalize_text
from cepa.schedules import as_of_today


def _require(owner):
    if not isinstance(owner, str) or not owner.strip():
        raise PermissionError("Use the exporter’s private session.")


def _basis_key(case, offer=None):
    keys = ("case_id", "original_shipment", "shipment", "latest_quote", "deal", "max_extra_aed",
            "input_deadline", "ship_by", "deliver_by", "correction", "state", "seal_hash", "version", "revision")
    basis = {k: case.get(k) for k in keys}
    if case.get("review_basis"):
        basis.update(review_basis=case["review_basis"], materials_review=case.get("materials_review"))
    if offer:
        basis["offer"] = offer
    return digest(basis)


def _offer(owner, case, question=""):
    """The operator and chat must use the same fresh, owner-scoped option.

    Never copy supplier text or prices from chat. The negotiation tool resolves
    references and rechecks delivery, documentation and commercial limits.
    """
    if not case or not case.get("negotiation"):
        return None
    from cepa import negotiation
    if not negotiation.active(case):
        if case["negotiation"].get("status") == "expired" and not (case.get("deal") or case.get("latest_quote")):
            return {"eligible": False, "reason": "expired", "status": "expired"}
        return None
    if not owner:
        return {"eligible": False, "reason": "unavailable"}
    from cepa.case_store import transaction
    with transaction() as db:
        source = negotiation.commercial_context(db, owner, case["case_id"], question)
    if not source:
        return {"eligible": False, "reason": "stale"}
    row = source.get("option") or {}
    line = case.get("target_line_id")
    status = source["status"]
    valid = (status in {"active", "selected"} and row.get("eligible") and line
             and row.get("total_aed") and row.get("extra_aed") is not None)
    if valid:
        old = next((b for b in as_shipment(case).bom_lines if b.line_id == line), None)
        valid = (old and old.swappable
                 and cash(row["total_aed"]) - cash(old.cost_aed) == cash(row["extra_aed"]))
    reason = "paused" if status == "paused" else source["reason"]
    if not valid and reason in {"preferred", "requested", "selected"}:
        reason = "unavailable"
    return {"reason": reason, "selected": source["selected"], "eligible": bool(valid),
            "line_id": line, "names": row.get("names", []), "id": row.get("option_id"),
            "limits": source.get("limits") or {},
            "mandate": case["negotiation"].get("id"), "status": status,
            "total_aed": row.get("total_aed") if valid else None,
            "one_off_aed": row.get("one_off_aed") if valid else None,
            "lead_time_days": row.get("lead_time_days") if valid else None,
            "sources": [r.get("sha256") for r in row.get("lines", ())] if valid else []}


def _offer_terms(terms):
    # Supplier cost and embedded tooling come from one complete offer. All
    # other commercial assumptions, including outside costs, remain in force.
    return terms.model_copy(update={"source": "auto", "replacement_total": None,
                                   "supplier_once_aed": Decimal(0),
                                   "currency": "AED", "fx_to_aed": Decimal(1)})


def _model(case, terms, day, offer, *, fast=False, source_delta=None):
    proposed = None
    if offer and offer["eligible"]:
        proposed = (offer["line_id"], cash(offer["total_aed"]), cash(offer["one_off_aed"] or 0))
    return analyse(case, _offer_terms(terms) if offer else terms, day, proposed_quote=proposed,
                   require_offer=bool(offer), mandate_limits=(offer or {}).get("limits"), fast=fast,
                   source_delta=source_delta)


def _terms_key(case):
    # Approval tracks every case revision. Reusable commercial constraints
    # survive changes of workflow stage and quotes for the same source lot.
    return digest(case["case_id"], case.get("original_shipment") or case["shipment"])


def _quote_key(case):
    quote = case.get("latest_quote") or {}
    return digest(quote) if quote else None


def _older_override(case, saved):
    if not saved or _quote_key(case) == saved.get("quote_key"):
        return False
    old = saved.get("terms") or {}
    return old.get("source", "auto") != "auto" or old.get("replacement_total") is not None


def _terms(case, saved, day):
    if saved.get("model_id") == MODEL and saved.get("case_id") == case["case_id"]:
        t = read_model(Terms, saved["terms"])
        if _older_override(case, saved):
            return _offer_terms(t).model_copy(update={"assumptions_confirmed": False})
        return t
    return defaults(case, day)


def _amount(value):
    return f"{value:,.2f}"


def _percent(value):
    return f"{value.normalize():f}%" if isinstance(value, Decimal) else f"{value:g}%"


def _buyer_document(result, terms):
    """Positive allowlist. Never interpolate supplier, BOM, case or exporter text.

    A DDP buyer sees the all-in price and no confidential seller components.
    """
    row = result["selected"]
    if not row or not row["available"] or "historical_benchmark" in result["cautions"]:
        return None
    old, new = row["before"], row["after"]
    ddp = terms.incoterm == "DDP"
    saving = row["importer_delta_aed"]
    amount = _amount(abs(saving))
    old_price, price = _amount(old["price_aed"]), _amount(new["price_aed"])
    old_landed, new_landed = _amount(old["buyer_landed_aed"]), _amount(new["buyer_landed_aed"])
    corridor = result["corridor"]
    hs = result["hs"]
    valid = terms.valid_until or "—"
    term = f"{terms.incoterm} {terms.place or '—'} · Incoterms® 2020"
    pay_en = f"Payment within {days_en(terms.days_after)} of invoice" if terms.days_after else "Due on invoice"
    pay_ar = f"السداد خلال {days_ar(terms.days_after, oblique=True)} من تاريخ الفاتورة" if terms.days_after else "السداد عند الفوترة"
    english = [
        "OriginBridge   /   Commercial proposal",
        "SIMULATION · Fictional activity · No legal effect" if result["demo"] else "Nonbinding discussion draft",
        f"{result['day']}    /    HS {hs}    /    {corridor}",
        f"Comparable shipment · {term}",
        f"Proposed total AED {price} · Valid through {valid} · {pay_en}",
        "", "Landed cost comparison · AED",
        "Comparison basis → Proposed terms",
        f"Invoice    {old_price} → {price}",
    ]
    arabic = [
        "OriginBridge   /   عرض تجاري",
        "محاكاة · بيانات افتراضية بلا أثر قانوني" if result["demo"] else "مسودة غير ملزمة للنقاش",
        f"{result['day']}    /    HS {hs}    /    {corridor}",
        f"شحنة مماثلة · {term}",
        f"المبلغ المقترح {price} درهم · صالح حتى {valid} · {pay_ar}",
        "", "مقارنة التكلفة حتى التسليم بالدرهم",
        "أساس المقارنة ← الشروط المقترحة",
        f"الفاتورة    {old_price} ← {price}",
    ]

    def both(en, ar, name):
        a, b = _amount(old[name]), _amount(new[name])
        english.append(f"{en}    {a} → {b}")
        arabic.append(f"{ar}    {a} ← {b}")

    basis_en, basis_ar = duty_condition(result["evidence"]["national"])
    english.append(basis_en)
    arabic.append(basis_ar)
    if result.get("partner_valuation"):
        if checked := result["evidence"].get("as_of"):
            english.append(f"Import date used for this comparison · {checked}")
            arabic.append(f"تاريخ الاستيراد المستخدم للمقارنة · {checked}")
        english.append("The import value and tax treatment are commercial assumptions. Confirm them for this entry.")
        arabic.append("قيمة الاستيراد والمعاملة الضريبية افتراضات تجارية. تحقّق منهما لهذا القيد.")
        if not ddp:
            if terms.value_link == "net_export":
                english.append("Customs value follows the change in net export price plus separately supplied adjustments.")
                arabic.append("تتغير القيمة الجمركية بقدر تغيّر صافي سعر التصدير والتعديلات المقدّمة على حدة.")
            else:
                english.append("Supplied customs values are independent of the tested selling prices.")
                arabic.append("القيم الجمركية المُدخلة مستقلة عن أسعار البيع المختبرة.")
            if terms.tax_basis == "value_duty":
                both("Assumed import tax base including additions", "وعاء ضريبة الاستيراد المفترض مع الإضافات", "tax_base_aed")
    if ddp:
        english.append("The quoted price includes seller-paid import charges.")
        arabic.append("يشمل السعر رسوم الاستيراد التي يدفعها البائع.")
        if terms.import_tax_pct is None:
            english.append("Import tax remains unpriced. Confirm its treatment before agreeing the total.")
            arabic.append("لم تُسعّر ضريبة الاستيراد بعد. أكّد معاملتها قبل الاتفاق على الإجمالي.")
    else:
        both("Assumed customs value", "القيمة الجمركية المفترضة", "customs_aed")
        english.append(f"Comparison rate {_percent(old['basic_pct'])} → conditional preference {_percent(new['basic_pct'])}")
        arabic.append(f"رسم المقارنة {_percent(old['basic_pct'])} ← الرسم التفضيلي المشروط {_percent(new['basic_pct'])}")
        both("Basic duty", "الرسم الأساسي", "basic_aed")
        if terms.surcharge_pct:
            both(f"Assumed surcharge at {_percent(terms.surcharge_pct)} of basic duty",
                 f"رسم إضافي مفترض بنسبة {_percent(terms.surcharge_pct)} من الرسم الأساسي", "surcharge_aed")
        if terms.import_tax_pct is not None:
            both(f"Import tax at {_percent(terms.import_tax_pct)}",
                 f"ضريبة استيراد بنسبة {_percent(terms.import_tax_pct)}", "tax_aed")
            both("Less assumed recoverable credit", "يخصم الرصيد المفترض استرداده", "recoverable_aed")
        else:
            english.append("Import tax excluded. Confirm the applicable rate and credit eligibility.")
            arabic.append("ضريبة الاستيراد مستبعدة. يرجى التحقق من النسبة وأهلية الاسترداد.")
    both("Buyer logistics and clearance", "النقل والتخليص على المشتري", "buyer_route_aed")
    if new["buyer_extra_aed"]:
        both("Other buyer costs", "تكاليف المشتري الأخرى", "buyer_extra_aed")
    both("Buyer landed cost", "إجمالي تكلفة المشتري عند الوصول", "buyer_landed_aed")
    english += [
        f"Potential saving per shipment AED {amount}" if saving >= 0 else f"Additional cost per shipment AED {amount}",
        "", "Basis for discussion",
        f"On comparable quantities, the landed cost moves from AED {old_landed} to AED {new_landed}.",
        "We have allowed for the revised price and the change in import charges, subject to origin evidence.",
        "Please confirm the terms, current tariff, valuation, tax recovery and any financing or document changes.",
        "This proposal is subject to agreement, updated documents and destination customs review. No relief is guaranteed.",
        "", "Suggested message",
        f"Could we review a total of AED {price} per shipment on {term} terms? "
        f"The estimated landed cost is AED {new_landed}, subject to your customs check. {basis_en}",
    ]
    arabic += [
        f"الوفر المحتمل للشحنة {amount} درهم" if saving >= 0 else f"زيادة التكلفة للشحنة {amount} درهم",
        "", "أساس النقاش",
        f"عند ثبات الكمية تتغير تكلفة الوصول من {old_landed} إلى {new_landed} درهم.",
        "يشمل التقدير السعر المعدّل والتغير في رسوم الاستيراد بشرط إثبات المنشأ.",
        "يرجى تأكيد الشروط والتعرفة الحالية والتقييم واسترداد الضريبة وأي تعديل للتمويل أو المستندات.",
        "العرض مشروط بالاتفاق وتحديث المستندات ومراجعة جمارك الوجهة. لا نضمن الإعفاء.",
        "", "رسالة مقترحة",
        f"هل نناقش مبلغ {price} درهم للشحنة بشروط {term}؟ تقدير تكلفة الوصول {new_landed} درهم رهنًا بمراجعتكم الجمركية. {basis_ar}",
    ]
    return {"en": "\n".join(english), "ar": "\n".join(arabic)}


def _margin(case, saved, day, *, terms=None, fast=False, offer=None):
    if not case or not (case.get("original_shipment") or case.get("shipment")):
        return {"empty": True, "model_id": MODEL}
    active = terms or _terms(case, saved, day)
    basis_key = _basis_key(case, offer)
    token = digest(MODEL, basis_key, day.isoformat(), saved)
    stale = bool(saved and (saved.get("terms_key") != _terms_key(case) or saved.get("model_id") != MODEL))
    if stale and terms is None:
        # A previous delivered price or credit floor may belong to a different
        # material. Show the current case, keep old assumptions for review only.
        active = defaults(case, day)
    result = _model(case, active, day, offer, fast=fast)
    if offer:
        effective = _offer_terms(active)
        if effective != active:
            result["cautions"].append("override_ignored")
        active = effective
    if terms is None and _older_override(case, saved):
        result["cautions"].append("source_replaced")
    if stale:
        result["cautions"].append("changed")
        result["can_approve"] = False
        result.pop("sourcing_trial", None)
    if result.get("sourcing_trial"):
        result["sourcing_note"] = _sourcing_note(result, offer)
    if result["partner_valuation"] and "assessment" in result["issues"]:
        result["valuation_hold"] = _blocked(result)
    document = None if offer else _buyer_document(result, active)
    # A new blank control on other markets cannot alter an older approval.
    comparable = active.model_dump(exclude=None if result["partner_valuation"] else PARTNER_FIELDS)
    source_digest = digest(MODEL, basis_key, day.isoformat(), comparable, result["evidence"],
                           result["screen"], result["selected"], document)
    prior = saved.get("approval") or {}
    approved = (prior.get("status") == "approved" and prior.get("digest") == source_digest
                and bool(document) and result["can_approve"])
    state = ("approved" if approved else "stale" if prior.get("status") == "approved"
             else "revoked" if prior.get("status") == "revoked" else "draft")
    result.update(
        token=token, model_id=MODEL, saved=bool(saved) and not stale, terms=active.model_dump(),
        stale=stale, source_digest=source_digest, approval=state, buyer=document,
        approved=approved, approved_on=prior.get("day") if approved else None,
        previous_terms=saved.get("terms") if stale else None,
        currencies=sorted(QUOTE_CURRENCIES), incoterms=list(TERMS), references=SOURCES,
        offer=offer,
    )
    return result


def view(tab, *, owner, case, passports, day, saved):
    _require(owner)
    if tab == "margin":
        from cepa.invoice_actions import card
        result = _margin(case, saved or {}, day, offer=_offer(owner, case))
        if invoice := card(owner, case, result):
            result["invoice_basis"] = invoice
        return public(result)
    if tab == "invest":
        from cepa import investment
        return investment.view(passports=investment.with_purchases(passports, owner), day=day, saved=saved or {})
    raise ValueError("Unknown commercial workspace.")


def _guard(payload, required, token):
    if not isinstance(payload, dict) or set(payload) != set(required) | {"token"}:
        raise ValueError("Use the fields of the open calculation only.")
    if payload.get("token") != token:
        raise ValueError("The calculation has changed. Refresh before continuing.")


def command(tab, action, payload, *, owner, case, passports, day, saved):
    _require(owner)
    saved = saved or {}
    if tab == "invest":
        from cepa import investment
        return investment.command(action, payload, passports=investment.with_purchases(passports, owner),
                                  day=day, saved=saved)
    if tab != "margin" or not case:
        raise ValueError("Open a private shipment before reviewing its commercial terms.")
    offer = _offer(owner, case)
    key = _basis_key(case, offer)
    token = digest(MODEL, key, day.isoformat(), saved)
    from cepa import invoice_actions
    if action in invoice_actions.ACTIONS:
        active = _margin(case, saved, day, fast=True, offer=offer)
        return invoice_actions.command(owner, case, saved, day, action, payload, token, active)
    if action in ("preview", "save"):
        _guard(payload, ("terms",), token)
        terms = read_model(Terms, payload["terms"])
        if offer and terms != _offer_terms(terms):
            raise ValueError("Use the current supplier round for this shipment. Review pricing in Negotiations.")
        current = _margin(case, saved, day, terms=terms, offer=offer)
        if action == "preview":
            current.update(approved=False, approval="preview", can_approve=False, sensitive=True)
            if invoice := invoice_actions.card(owner, case, current, preview=True):
                current["invoice_basis"] = invoice
            return public(current)
        withdrawn = invoice_actions.price_update(owner, case, day, current)
        if withdrawn:
            key = _basis_key(case, _offer(owner, case))
        config = {"model_id": MODEL, "case_id": case["case_id"], "basis_key": key, "quote_key": _quote_key(case),
                  "terms_key": _terms_key(case), "terms": public(terms.model_dump()),
                  "sequence": saved.get("sequence", 0) + 1}
        return {"saved": True, "approval": "draft", "_save": config,
                **({"invoice_withdrawn": True} if withdrawn else {})}
    if action not in ("approve", "revoke", "download"):
        raise ValueError("Unknown commercial action.")
    _guard(payload, ("digest", "acknowledge") if action == "approve" else ("digest",), token)
    current = _margin(case, saved, day, offer=offer)
    if current.get("empty") or payload["digest"] != current["source_digest"]:
        raise ValueError("Recheck the current proposal and its evidence.")
    if action == "download":
        if not current["approved"]:
            raise PermissionError("The exporter must approve this exact proposal first.")
        return {"buyer": current["buyer"], "digest": current["source_digest"],
                "status": "approved_unsent", "sensitive": True}
    if action == "approve":
        if (payload["acknowledge"] is not True or not current["saved"] or not current["can_approve"]
                or not current["buyer"] or current["approved"]):
            raise PermissionError("Save the terms, resolve the holds and review the exact buyer draft.")
        state = "approved"
    else:
        if (saved.get("approval") or {}).get("status") != "approved":
            raise ValueError("There is no active approval to revoke.")
        state = "revoked"
    record = {"status": state, "day": day.isoformat(), "digest": current["source_digest"]}
    return {"approval": state, "sent": False, "_save": {**saved, "approval": record,
                                                        "sequence": saved.get("sequence", 0) + 1}}


def forecast(*, case, saved, day, owner=None):
    """Private, traceable hand-off for reconciliation. Never evidence of payment."""
    offer = _offer(owner, case)
    r = _margin(case, saved or {}, day, fast=True, offer=offer)
    if not r.get("available") or r["stale"] or "historical_benchmark" in r["cautions"]:
        return None
    row = r["selected"]
    factors = {key: row[key] for key in (
        "price_change_aed", "seller_cost_change_aed", "buyer_cost_change_aed", "net_tax_reduction_aed",
        "one_off_aed", "seller_extra_aed", "same_value_relief_aed")}
    factors["duty_destination"] = r["responsibility"]["duty"]
    if r["current_materials"]:
        factors["review_basis"] = "current_materials"
    basis = r["evidence"]["national"]
    if basis["country"] == "IN":
        factors["assumed_surcharge_pct"] = basis.get("assumed_surcharge_pct")
        factors["sws"] = basis["import_duty"].get("sws")
    if offer:
        factors.update(conditional_option=offer["id"], offer_sources=offer["sources"],
                       selected=offer["selected"])
    return public({
        "model_id": MODEL, "source_digest": r["source_digest"], "approved": r["approved"],
        "comparison_basis": r["evidence"]["comparison_basis"],
        "valid": row["viable"], "conditional": True, "standard_aed": row["before"]["duty_aed"],
        "preferential_aed": row["after"]["duty_aed"], "gross_aed": row["gross_aed"],
        "price_aed": row["price_aed"], "customs_aed": row["customs_aed"],
        "baseline_customs_aed": row["before"]["customs_aed"], "supplier_extra_aed": row["supplier_extra_aed"],
        "exporter_delta_aed": row["exporter_delta_aed"], "importer_delta_aed": row["importer_delta_aed"],
        "combined_delta_aed": row["combined_delta_aed"], "shipments": r["terms"]["shipments"],
        "terms": r["terms"], "factors": factors, "holds": row["issues"], "cautions": r["cautions"],
    })


def negotiation_margin(*, case, saved, switch_cost_aed, offer_aed, day=None, one_off_aed=0):
    """Only the private negotiation agent consumes this counterfactual."""
    if not case or not case.get("target_line_id"):
        return None
    day = day or as_of_today()
    if saved and saved.get("terms_key") != _terms_key(case):
        return None
    terms = _terms(case, saved or {}, day)
    try:
        amount, once = cash(offer_aed), cash(one_off_aed)
        original = next(line for line in as_shipment(case).bom_lines if line.line_id == case["target_line_id"])
        if amount - cash(original.cost_aed) != cash(switch_cost_aed):
            return None
        r = analyse(case, _offer_terms(terms), day, fast=True,
                    proposed_quote=(case["target_line_id"], amount, once))
    except (ValueError, StopIteration):
        return None
    if not r["available"] or "historical_benchmark" in r["cautions"]:
        return None
    row = r["selected"]
    return public({
        **{k: row[k] for k in ("gross_aed", "exporter_delta_aed", "importer_delta_aed",
                               "combined_delta_aed", "buyer_floor_met", "price_change_aed")},
        "eligible": row["viable"], "margin_met": row["margin_met"], "conditional": True,
        "assumptions": r["cautions"], "holds": row["issues"], "mode": terms.strategy,
        "customs_aed": row["customs_aed"], "incoterm": terms.incoterm,
    })


# Read-only routing. Never interpret a supplier's message, a command to send
# money, or a WhatsApp approval as authority to change the commercial record.
_DRAFT = {"buyer draft", "draft buyer message", "مسودة للمشتري", "buyer proposal", "عرض للمشتري",
          "draft a buyer proposal", "draft a buyer message", "buyer quotation", "مسودة عرض للمشتري"}


def pricing_question(text):
    """Expose the same read-only conversation boundary to the desk and messaging channel."""
    from cepa.invoice_actions import question
    return bool(text and len(text) <= 3000 and not investment_question(text)
                and (question(text) or pricing_request(text) is not None))


_CLARIFY = ("Give one amount in AED, such as AED 50,000. I won’t guess the currency or the limit.",
            "اذكر مبلغًا واحدًا بالدرهم مثل 50,000 درهم حتى لا أفترض العملة أو الحد.")
_NEEDED = ("Open a shipment first so I can use the actual terms and material lines.",
           "افتح شحنة أولًا لأستخدم شروطها وبنود موادها.")
_STALE = ("The shipment has changed. Review its commercial assumptions again before using these figures.",
          "تغيّرت الشحنة. راجع الافتراضات التجارية من جديد قبل استخدام الأرقام.")
_PURPOSE = ("Tell me whether that AED figure is the buyer’s minimum saving, a selling price or a change in price.",
            "حدّد ما إذا كان المبلغ بالدرهم حدًّا أدنى لوفر المشتري أو سعر البيع أو مقدار تغيير السعر.")
_SPLIT_SCOPE = (
    "Which share of the combined net benefit after costs should each party keep? "
    "Try “Split the benefit 40% to us and 60% to the buyer.” A gross duty percentage is a different calculation.",
    "ما حصة كل طرف من صافي المنفعة المشتركة بعد التكاليف؟ "
    "مثال «نقسم الوفر ٤٠٪ لنا و٦٠٪ للمشتري». نسبة الرسم الإجمالي تحتاج إلى حساب مستقل.",
)
_PRICE_SCOPE = (
    "Give one amount in AED for the invoice total or price change, and one in AED for the buyer’s minimum saving. "
    "Specify any supplier or freight cost separately.",
    "اذكر مبلغًا واحدًا بالدرهم لإجمالي الفاتورة أو مقدار تغيير السعر ومبلغًا واحدًا بالدرهم للحد الأدنى لوفر المشتري. "
    "اذكر أي تكلفة للمورّد أو الشحن بشكل منفصل.",
)
_HOLD = {
    "expired": ("The supplier mandate has expired. Review the dates before pricing the order.",
                "انتهت صلاحية تفويض المورد. راجع المواعيد قبل احتساب السعر."),
    "draft": ("Review the draft mandate before comparing supplier offers.",
              "راجع مسودة التفويض قبل مقارنة عروض الموردين."),
    "paused": ("The supplier round is paused. Review it before comparing margins.",
               "جولة التفاوض متوقفة مؤقتًا. راجعها قبل مقارنة الهوامش."),
    "stale": ("The mandate has changed. Review its current limits and offers.",
              "تغيّر التفويض. راجع القيود والعروض الحالية."),
    "ambiguous": ("Choose one supplier or one complete split offer for this comparison.",
                  "اختر مورّدًا واحدًا أو عرضًا مجزّأً يغطي الكمية كاملة لهذه المقارنة."),
    "blocked": ("The requested offer fails a current check. Review the blockers in Negotiations before pricing it.",
                "العرض المطلوب لا يجتاز الفحوص الحالية. راجع الموانع في المفاوضات قبل احتساب السعر."),
    "unavailable": ("I couldn’t match a complete eligible offer. Review the current suppliers in Negotiations.",
                    "لم أجد عرضًا مستوفيًا يغطي الكمية كاملة. راجع الموردين في المفاوضات."),
}
_PRIVATE_OFFER = ("Finish the supplier evidence review in Negotiations first. The buyer draft is private and unsent.",
                  "أكمل مراجعة أدلة المورد في المفاوضات أولًا. مسودة المشتري خاصة وغير مرسلة.")


def _blocked(r):
    codes = set(r.get("issues", [])) | set((r.get("selected") or {}).get("issues", []))
    national = r.get("evidence", {}).get("national", {})
    if "historical_benchmark" in r.get("cautions", ()):
        return ("Historical comparison only. Confirm the ordinary and preferential rates for the import date "
                "before negotiating or preparing a buyer proposal.",
                "مقارنة تاريخية فقط. تأكد من الرسم العادي والرسم التفضيلي في تاريخ الاستيراد "
                "قبل التفاوض أو إعداد عرض للمشتري.")
    if "assessment" in codes and national.get("shipment_scope") == "origin_only":
        if national.get("country") == "JO":
            return ("Only the origin test is supported here. Confirm the Jordanian item, ordinary and applicable "
                    "rates and any GAFTA alternative before pricing buyer or exporter savings.",
                    "المتاح هنا فحص المنشأ فقط. أكّد البند الأردني والرسم العادي والرسم المطبق وأي بديل ضمن "
                    "منطقة التجارة الحرة العربية الكبرى قبل تسعير وفر المشتري أو المصدّر.")
        return ("Only the origin test is available. Confirm both import rates for this item and entry date before pricing a saving.",
                "المتاح فحص المنشأ فقط. أكد رسمي الاستيراد لهذا البند وتاريخ القيد قبل احتساب أي وفر.")
    if "assessment" in codes and national.get("shipment_scope") == "held":
        if r.get("screen", {}).get("status") == "HOLD_CLASSIFICATION":
            return ("Confirm the exact destination tariff line before pricing the preference.",
                    "أكّد بند التعرفة الوطني الدقيق قبل احتساب المعاملة التفضيلية.")
        return ("No supported tariff comparison for this code and entry date. Open destination evidence and resolve the stated hold.",
                "لا تتوفر مقارنة موثقة لهذه التعرفة وتاريخ القيد. افتح أدلة الوجهة وراجع سبب التعليق.")
    if "surcharge_hold" in codes:
        return duty_condition(r["evidence"]["national"])
    if "lower_ordinary" in codes:
        return ("The ordinary duty is lower. Check the entry and compare ordinary treatment first.",
                "الرسم العادي أقل. تحقّق من القيد وقارن المعاملة العادية أولاً.")
    if codes.intersection({"value_link", "tax_basis", "unexpected_bridge"}):
        return ("In Buyer terms, record the import value and its source or assumption. Choose how price changes "
                "affect value and whether to include import tax for this destination.",
                "في شروط المشتري، سجّل قيمة الاستيراد ومصدرها أو افتراضك. حدّد أثر تغيير السعر على القيمة "
                "وما إذا كنت ستضمّن ضريبة الاستيراد في هذه الوجهة.")
    if "customs" in codes or "valuation" in codes:
        return ("Confirm a destination customs value and its basis. The FOB price alone is insufficient.",
                "أكّد القيمة الجمركية في بلد الوجهة وأساسها. سعر FOB وحده لا يكفي.")
    if "price" in codes or "term" in codes:
        return ("Enter the full invoice price and trade term in Commercial returns.",
                "أدخل سعر الفاتورة الكامل وشرط التسليم في العائد التجاري.")
    if "price_anchor" in codes:
        return ("Use the declared comparison price for this Incoterm. Enter any proposed change separately.",
                "استخدم سعر المقارنة المصرّح به لشرط التسليم وأدخل تعديل السعر المقترح منفصلًا.")
    if codes.intersection({"quote_invalid", "quote_expired"}):
        return ("Recheck the supplier offer and declaration. The current evidence cannot substantiate a saving.",
                "راجع عرض المورد والإقرار. الأدلة الحالية لا تكفي لإثبات الوفر.")
    if "recovery" in codes:
        return ("Confirm the recoverable percentage of import tax.", "أكّد نسبة ضريبة الاستيراد القابلة للاسترداد.")
    if "no_price" in codes or "invalid_bases" in codes:
        return ("I cannot find a positive price and customs basis at that limit. Review the proposed terms.",
                "لم أجد سعرًا وقيمة جمركية موجبين عند هذا الحد. راجع الشروط المقترحة.")
    if "rule_after" in codes:
        return ("The repriced shipment fails the origin or evidence check. I cannot substantiate that saving.",
                "لم تجتز الشحنة بعد تعديل السعر فحص المنشأ أو الأدلة. لا أستطيع إثبات ذلك الوفر.")
    if "volume" in codes:
        return ("The proposed frequency misses the volume discount threshold.",
                "عدد الشحنات المقترح أقل من الحد المطلوب لخصم الكمية.")
    status = r.get("screen", {}).get("status")
    if status == "HOLD_CLASSIFICATION":
        return ("Confirm the exact destination tariff line before pricing the preference.",
                "أكّد بند التعرفة الوطني الدقيق قبل احتساب المعاملة التفضيلية.")
    if status == "BLOCKED_ORIGIN_CONTRADICTION":
        return ("The origin evidence conflicts. Reconcile the source documents before relying on a saving.",
                "أدلة المنشأ متعارضة. طابق مستندات المصدر قبل الاعتماد على أي وفر.")
    return ("I can’t substantiate a saving yet. Check the origin evidence, tariff line and replacement in Commercial returns.",
            "لا أستطيع إثبات وفر بعد. تحقّق من أدلة المنشأ وبند التعرفة والبديل في العائد التجاري.")


def _sourcing_note(current, offer):
    """Private fixed-price sensitivity before a buyer valuation is selected."""
    trial = current["sourcing_trial"]
    row = trial.get("split")
    margin = row["exporter_delta_aed"] if row else -trial["cost_change_aed"]
    if trial.get("current_materials"):
        en = "Provisional · Current materials, no supplier change. First shipment. "
        ar = "تقدير مبدئي · المواد الحالية دون تغيير المورّد. الشحنة الأولى. "
    else:
        names = " + ".join(offer["names"]) if offer else ""
        who = names or ("Supplier estimate" if trial["indicative"] else "Supplier quotation")
        who_ar = names or ("تقدير للتوريد" if trial["indicative"] else "عرض المورد")
        old, new = _amount(trial["baseline_aed"]), _amount(trial["price_aed"])
        en = f"Provisional · {who} · First shipment. Sourcing AED {old} → {new}. "
        ar = f"تقدير مبدئي · {who_ar} · الشحنة الأولى. تكلفة التوريد من {old} إلى {new} درهم. "
    if row:
        price, customs = _amount(row["price_aed"]), _amount(row["customs_aed"])
        en += f"With the invoice fixed at AED {price} and import value at AED {customs}, "
        ar += f"بثبات الفاتورة عند {price} درهم والقيمة الجمركية عند {customs} درهم، "
    else:
        en += "Holding all other receipts and costs fixed, "
        ar += "بثبات جميع المقبوضات والتكاليف الأخرى، "
    if margin:
        amount = _amount(abs(margin))
        en += f"your margin {'falls' if margin < 0 else 'rises'} by AED {amount}."
        ar += f"{'ينخفض' if margin < 0 else 'يرتفع'} هامشك بمقدار {amount} درهم."
    else:
        en += "your margin is unchanged."
        ar += "لا يتغير هامشك."
    if row:
        buyer, net = _amount(abs(row["importer_delta_aed"])), _amount(abs(row["combined_delta_aed"]))
        en += (f" Buyer saving AED {buyer}." if row["importer_delta_aed"] >= 0 else
               f" Buyer cost rises by AED {buyer}.")
        ar += (f" وفر المشتري {buyer} درهم." if row["importer_delta_aed"] >= 0 else
               f" ترتفع تكلفة المشتري بمقدار {buyer} درهم.")
        en += (f" Combined benefit AED {net}." if row["combined_delta_aed"] >= 0 else
               f" Combined loss AED {net}.")
        ar += (f" المنفعة المشتركة {net} درهم." if row["combined_delta_aed"] >= 0 else
               f" الخسارة المشتركة {net} درهم.")
        en += " Subject to origin. Import tax excluded."
        ar += " مشروط بإثبات المنشأ. ضريبة الاستيراد مستبعدة."
        for pair in (_limits_advice(row), _credit(current, row, False), duty_condition(current["evidence"]["national"])):
            if not pair[0]:
                continue
            en += " " + pair[0].strip()
            ar += " " + pair[1].strip()
    else:
        en += " This isolates the supplier change before any duty or tax effects."
        ar += " يحتسب ذلك أثر تغيير المورد وحده قبل الرسوم والضرائب."
    if current["demo"]:
        en, ar = "Simulation · " + en, "محاكاة · " + ar
    return en.strip(), ar.strip()


def _commercial_hold(current, question, offer=None):
    """Name a rejected price without presenting a failed saving as available."""
    en, ar = _blocked(current)
    if current.get("sourcing_trial") and question and question.kind in {"split", "hold"}:
        note, note_ar = _sourcing_note(current, offer)
        return note + " " + en, note_ar + " " + ar
    row = current.get("selected") or {}
    if not question or "rule_after" not in row.get("issues", ()):
        return en, ar
    if question.kind not in {"protect", "price", "change", "recover", "percent", "credit_cap", "share"}:
        return en, ar
    change, price = row.get("price_change_aed"), row.get("price_aed")
    if change is None or price is None:
        return en, ar
    if change < 0:
        label = f"A discount of AED {_amount(-change)} would bring the price to AED {_amount(price)}."
        label_ar = f"خصم {_amount(-change)} درهم يخفض السعر إلى {_amount(price)} درهم."
    else:
        label = f"I tested a price of AED {_amount(price)}."
        label_ar = f"اختبرت سعرًا قدره {_amount(price)} درهم."
    return (f"{label} {en} Recheck the invoice and material values before repricing.",
            f"{label_ar} {ar} راجع الفاتورة وقيم المواد قبل تعديل السعر.")


def _credit(current, row, asked):
    """A documentary ceiling is an amount check, never a guarantee of payment."""
    cap = current["limits"]["credit_ceiling_aed"]
    if cap is None:
        if asked:
            return (" I have no recorded letter of credit amount. Confirm its limit and terms.",
                    " لا يوجد مبلغ مسجّل للاعتماد المستندي. أكّد حدّه وشروطه.")
        return "", ""
    ceiling = _amount(cap)
    if row["price_aed"] > cap:
        return (f" The credit stops at AED {ceiling}. Seek an amendment before repricing.",
                f" حدّ الاعتماد {ceiling} درهم. اطلب تعديله قبل تغيير السعر.")
    if asked:
        return (f" Within the recorded credit limit of AED {ceiling}. Verify expiry and terms.",
                f" ضمن حدّ الاعتماد المسجّل البالغ {ceiling} درهم. راجع الصلاحية والشروط.")
    return "", ""


def _limits_advice(row):
    """State a binding economic constraint even if the invoice also exceeds credit."""
    issues = set(row["issues"])
    if "floor" in issues:
        return (" This misses the buyer’s minimum saving.", " هذا أقل من الحد الأدنى لوفر المشتري.")
    if "budget" in issues:
        return (" This exceeds your supplier cost limit.", " هذا يتجاوز حدّ تكلفة المورد.")
    if {"mandate_joint", "mandate_margin"} & issues:
        return (" This falls below the supplier mandate’s required benefit. Do not commit.",
                " هذا دون المنفعة المطلوبة في تفويض التفاوض. لا تلتزم بالصفقة.")
    if "joint" in issues:
        return (" There is no combined gain. Do not commit.", " لا توجد منفعة مشتركة. لا تلتزم بالصفقة.")
    if "margin" in issues:
        return (" Below your margin floor. Review cost recovery first.",
                " هذا دون الحد الأدنى لهامشك. راجع استرداد التكلفة أولًا.")
    if "invoice_update" in issues and "credit" not in issues:
        return (" Update the invoice before committing.", " عدّل الفاتورة قبل الالتزام.")
    return "", ""


def _recovery_answer(current, question):
    row = current["selected"]
    details = current["limits"]
    price = _amount(row["price_aed"])
    en = f"Your break-even price for the first shipment is AED {price}."
    ar = f"سعر التعادل للشحنة الأولى {price} درهم."
    delta = row["price_change_aed"]
    if delta > 0:
        en += f" That requires an increase of AED {_amount(delta)}."
        ar += f" يتطلب ذلك زيادة {_amount(delta)} درهم."
    premium = details.get("maximum_supplier_premium_aed")
    if premium is not None and not question.credit:
        en += f" Maximum supplier premium within current limits AED {_amount(premium)}."
        ar += f" أقصى زيادة للمورد ضمن الحدود الحالية {_amount(premium)} درهم."
    en_credit, ar_credit = _credit(current, row, question.credit)
    en += en_credit
    ar += ar_credit
    secured = details.get("under_credit") or {}
    if ("credit" in row["issues"] and secured.get("available")
            and secured["price_aed"] == details["credit_ceiling_aed"] and secured["exporter_delta_aed"] < 0):
        loss = _amount(-secured["exporter_delta_aed"])
        en += f" At that limit your margin falls by AED {loss}."
        ar += f" عند هذا الحد ينخفض هامشك بمقدار {loss} درهم."
    return en, ar


def _ceiling_answer(current, question):
    row = current["selected"]
    change, price = row["price_change_aed"], _amount(row["price_aed"])
    credit_cap = question.kind == "credit_cap"
    if credit_cap:
        lead = f"Within the recorded credit and buyer limits, the price ceiling is AED {price}."
        lead_ar = f"ضمن حدّ الاعتماد المسجّل وشرط المشتري، سقف السعر {price} درهم."
    else:
        lead = f"The buyer’s ceiling is AED {price}."
        lead_ar = f"سقف السعر للمشتري هو {price} درهم."
    if change < 0:
        amount = _amount(-change)
        en = lead + f" No increase. This requires a discount of AED {amount}."
        ar = lead_ar + f" لا مجال للزيادة. يلزم خصم {amount} درهم."
    elif change == 0:
        en = lead + " No room for an increase."
        ar = lead_ar + " لا مجال للزيادة."
    else:
        en = lead + f" That allows an increase of AED {_amount(change)}."
        ar = lead_ar + f" يمكن زيادة السعر بمقدار {_amount(change)} درهم."
    buyer = _amount(row["importer_delta_aed"])
    en += f" Buyer saving AED {buyer}."
    ar += f" وفر المشتري {buyer} درهم."
    if credit_cap and current["limits"]["credit_ceiling_aed"] == row["price_aed"]:
        credit_en, credit_ar = " Verify expiry and terms.", " راجع الصلاحية والشروط."
    else:
        credit_en, credit_ar = _credit(current, row, question.credit)
    en += credit_en
    ar += credit_ar
    margin = row["exporter_delta_aed"]
    if margin:
        change = _amount(abs(margin))
        en += f" Your margin {'falls' if margin < 0 else 'rises'} by AED {change}."
        ar += f" {'ينخفض' if margin < 0 else 'يرتفع'} هامشك بمقدار {change} درهم."
    return en, ar


def _split_answer(current, question, terms):
    row = current["selected"]
    if question.annual:
        delta, buyer = row["annual_exporter_aed"], row["annual_importer_aed"]
        joint = row["annual_combined_aed"]
        en = f"Over {terms.shipments:,} shipments, your projected margin "
        ar = f"على مدى {terms.shipments:,} شحنة، "
        label_ar = "هامشك المتوقع"
    else:
        delta, buyer, joint = (row[key] for key in (
            "exporter_delta_aed", "importer_delta_aed", "combined_delta_aed"
        ))
        en, ar, label_ar = "Your first-shipment margin ", "", "هامشك في الشحنة الأولى"
    if delta:
        value = _amount(abs(delta))
        en += f"{'falls' if delta < 0 else 'rises'} by AED {value}."
        ar += f"{'ينخفض' if delta < 0 else 'يرتفع'} {label_ar} بمقدار {value} درهم."
    else:
        en += "is unchanged."
        ar += f"لا يتغير {label_ar}."
    if buyer < 0:
        en += f" Buyer cost rises by AED {_amount(-buyer)}."
        ar += f" ترتفع تكلفة المشتري بمقدار {_amount(-buyer)} درهم."
    else:
        en += f" Buyer saving AED {_amount(buyer)}."
        ar += f" وفر المشتري {_amount(buyer)} درهم."
    if joint < 0:
        en += f" Combined loss AED {_amount(-joint)}."
        ar += f" الخسارة المشتركة {_amount(-joint)} درهم."
    else:
        en += f" Combined benefit AED {_amount(joint)}."
        ar += f" المنفعة المشتركة {_amount(joint)} درهم."
    if question.kind in {"price", "change", "percent", "share"} or row["price_change_aed"]:
        en = f"The proposed selling price is AED {_amount(row['price_aed'])}. " + en
        ar = f"سعر البيع المقترح {_amount(row['price_aed'])} درهم. " + ar
    elif question.kind == "hold":
        en, ar = "At the unchanged price, " + en[0].lower() + en[1:], "مع ثبات السعر، " + ar
    if question.kind == "share":
        change = row["price_change_aed"]
        target = _percent(terms.share_pct)
        target_ar = target.replace("%", "٪")
        adjust = (f"an invoice {'increase' if change > 0 else 'decrease'} of AED {_amount(abs(change))}"
                  if change else "no invoice change")
        adjust_ar = (f"{'رفع' if change > 0 else 'خفض'} قيمة الفاتورة بمقدار {_amount(abs(change))} درهم"
                     if change else "إبقاء قيمة الفاتورة دون تغيير")
        en = f"Keeping {target} of the combined net benefit after costs would require {adjust}. " + en
        ar = f"يتطلّب احتفاظك بنسبة {target_ar} من صافي المنفعة المشتركة بعد التكاليف {adjust_ar}. " + ar
    if question.buyer_minimum is not None:
        threshold = _amount(question.buyer_minimum)
        gap = buyer - question.buyer_minimum
        if gap >= 0:
            en = f"The proposed price meets the requested buyer saving of AED {threshold}. " + en
            ar = f"يحقق السعر المقترح وفر المشتري المطلوب البالغ {threshold} درهم. " + ar
        else:
            en = f"The buyer falls AED {_amount(-gap)} short of the requested AED {threshold} saving. " + en
            ar = f"ينقص المشتري {_amount(-gap)} درهم عن الوفر المطلوب البالغ {threshold} درهم. " + ar
        if terms.floor_aed > question.buyer_minimum:
            en += f" Your saved minimum is higher at AED {_amount(terms.floor_aed)}."
            ar += f" الحد الأدنى المحفوظ أعلى، وهو {_amount(terms.floor_aed)} درهم."
    credit_en, credit_ar = _credit(current, row, question.credit)
    return en + credit_en, ar + credit_ar


def _cost_answer(text, case, terms, day, offer, question, *, context, token):
    from cepa import commerce_scenarios as scenarios

    # One rerun per stated comparison. Never turn an uncertain cost into
    # revenue or an approved quote. A second base is shown if it matters.
    base = _model(case, terms, day, offer, fast=True)
    if not base["available"] or "historical_benchmark" in base["cautions"]:
        return _blocked(base)
    # Freeze the active invoice first. A recover/share/ceiling strategy
    # must not offset the trial cost by silently changing the sale price.
    terms = terms.model_copy(update={"strategy": "negotiated", "assumptions_confirmed": False,
                                     "price_change_aed": base["selected"]["price_change_aed"]})
    amount = question.amount
    replies = []
    if question.component == "source":
        if not scenarios.consistent_line(text, base.get("proposal")):
            return scenarios.COST_MATERIAL
        anchors = [question.anchor or "offer"]
        if not question.anchor and base["proposal"]["extra_aed"]:
            anchors.insert(0, "original")
        for anchor in anchors:
            try:
                trial = _model(case, terms, day, offer, fast=True, source_delta=(anchor, amount))
            except ValueError:
                return scenarios.COST_RANGE
            labels = scenarios.source_label(trial["proposal"], anchor, amount)
            replies.append((labels, trial))
    else:
        try:
            terms, labels = scenarios.cost_inputs(terms, question)
            trial = _model(case, terms, day, offer, fast=True)
        except ValueError:
            return scenarios.COST_RANGE
        replies.append((labels, trial))
    who = " + ".join(offer["names"]) if offer else ""
    origin = ("Based on the proposed replacement", "بناءً على الاستبدال المقترح")
    if who:
        origin = (who, who)
    elif base["proposal"]["basis"] == "indicative":
        origin = ("Supplier estimate", "تقدير للتوريد")
    elif base["proposal"]["basis"] == "current":
        origin = ("Existing bill of materials", "قائمة المواد الحالية")
    elif base["proposal"]["basis"] == "override":
        origin = ("Entered replacement cost", "تكلفة الاستبدال المدخلة")
    price = _amount(base["selected"]["price_aed"])
    en = [f"What-if · {origin[0]} · {terms.incoterm} · Sale stays at AED {price}."]
    ar = [f"افتراض · {origin[1]} · {terms.incoterm} · سعر البيع ثابت عند {price} درهم."]
    if base["demo"]:
        en[0], ar[0] = "Simulation · " + en[0], "محاكاة · " + ar[0]
    for label, trial in replies:
        if trial["available"]:
            part = _split_answer(trial, question, terms)
            limit = _limits_advice(trial["selected"])
        else:
            part, limit = _commercial_hold(trial, question), ("", "")
        en.append(label[0] + " " + part[0] + limit[0])
        ar.append(label[1] + " " + part[1] + limit[1])
    if len(replies) > 1:
        if context is not None:
            context["commercial_context"] = {"topic": "cost", "amount": str(amount), "basis": token}
        en.append("Which cost is your starting point?")
        ar.append("أي التكلفتين تقصد أساسًا للمقارنة؟")
    if any(t["available"] for _, t in replies):
        basis = duty_condition(base["evidence"]["national"])
        en.append("Conditional on origin and valuation. " + basis[0])
        ar.append("مشروط بإثبات المنشأ والتقييم. " + basis[1])
        if "tax_omitted" in base["cautions"]:
            en[-1] += " Import tax excluded."
            ar[-1] += " ضريبة الاستيراد مستبعدة."
    en[-1] += " Nothing changed."
    ar[-1] += " لم يتغيّر شيء."
    return "\n".join(en), "\n".join(ar)


def chat(text, *, owner, case, passports, day, saved, investment, split=False,
         previous=None, scenario=None, context=None):
    _require(owner)
    raw = normalize_text(text).casefold().strip(" .?!؟")
    if not raw or len(raw) > 3000 or re.match(
            r"^(?:approve|revoke|accept|sign|send|pay|transfer|submit|اعتمد|أرسل|ارسل|ادفع|وافق)\b", raw):
        return None
    if scenario is None and investment_question(raw):
        from cepa.investment import answer, with_purchases
        return answer(raw, passports=with_purchases(passports, owner), saved=investment or {}, day=day,
                      context=context)
    from cepa import invoice_actions
    if scenario is None and invoice_actions.question(raw):
        pricing = _margin(case, saved, day, fast=True, offer=_offer(owner, case)) if saved and case else None
        return invoice_actions.explain(case, context, pricing)
    draft = scenario is None and raw in _DRAFT
    question = None if draft else (scenario or pricing_request(text, split=split))
    if not (draft or question):
        return None
    if not case or not (case.get("shipment") or case.get("original_shipment")):
        return _NEEDED
    if (question and question.kind == "cost_scope" and scenario is None
            and case.get("review_basis") == "current_materials"):
        from cepa.commerce_questions import current_split
        question = current_split(text) or question
    if question and question.kind == "cost_scope":
        from cepa.commerce_scenarios import COST_SCOPE
        return COST_SCOPE
    if question and question.kind == "clarify_amount":
        if question.component == "cost":
            return ("No revised margin calculated. State the change for the whole shipment as one amount in AED. "
                    "I won’t assume an exchange rate.",
                    "لم أحسب هامشًا معدّلًا. اذكر التغيّر للشحنة كاملة بمبلغ واحد بالدرهم. لن أفترض سعر صرف.")
        return _CLARIFY
    if question and question.kind == "clarify_role":
        if question.component == "allocation":
            return _SPLIT_SCOPE
        if question.component == "pair":
            return _PRICE_SCOPE
        return _PURPOSE
    if question and question.kind == "private":
        return ("Keep costs and margins private. Use Buyer draft to review a buyer-safe proposal. Nothing was sent.",
                "احتفظ بالتكاليف والهوامش لنفسك. استخدم «مسودة للمشتري» لمراجعة عرض مناسب له. لم يُرسل شيء.")
    from cepa import negotiation
    from cepa.commerce_questions import ambiguous_source, asks_for_replacement
    request_text = " + ".join((previous or {}).get("requested", ())) or text
    named = negotiation.mentions(case, request_text) if not draft else set()
    if not draft and case.get("review_basis") == "current_materials" and (
            named or asks_for_replacement(text) or question.kind == "cost" and question.component == "source"):
        return ("This assessment uses the current materials. It has no supplier offer or switch cost. "
                "For a replacement, screen a separate bill with its delivered price and origin evidence.",
                "يعتمد هذا الفحص على المواد الحالية دون عرض مورد أو تكلفة تبديل. "
                "لدراسة بديل، افحص قائمة مواد مستقلة بسعر التوريد شاملاً التوصيل وأدلة المنشأ.")
    if not draft and not previous and ambiguous_source(text, named):
        return _HOLD["ambiguous"]
    offer = _offer(owner, case, request_text)
    if offer:
        if draft:
            return _PRIVATE_OFFER if offer["reason"] != "expired" else _HOLD["expired"]
        if not offer["eligible"]:
            return _HOLD.get(offer["reason"], _HOLD["unavailable"])
    elif not draft:
        # A past supplier name never authorises applying a different bid,
        # an illustrative swap or an unrelated manual price to this question.
        if named:
            quote = case.get("latest_quote") or {}
            lines = (quote.get("negotiated") or {}).get("lines") or [quote]
            terms = _terms(case, saved or {}, day)
            if (not case.get("deal") or named != {x.get("supplier_id") for x in lines}
                    or terms.source not in {"auto", "quote"} or terms.replacement_total is not None):
                return _HOLD["unavailable"]
    if saved and (saved.get("terms_key") != _terms_key(case) or saved.get("model_id") != MODEL):
        return _STALE
    if draft:
        current = _margin(case, saved or {}, day, fast=True, offer=offer)
    else:
        token = digest(day.isoformat(), _basis_key(case, offer), saved or {})
        if previous and previous["basis"] != token:
            from cepa.dialogue import _CHANGED
            return _CHANGED
        terms = _terms(case, saved or {}, day)
        mode, number = question.kind, question.amount
        if mode == "cost":
            reply = _cost_answer(text, case, terms, day, offer, question, context=context, token=token)
            if context and "commercial_context" in context:
                context["commercial_context"]["requested"] = sorted(named)
            return reply
        if mode == "terms":
            from cepa.commerce_scenarios import terms_answer
            return terms_answer(terms, question.component)
        if mode in {"protect", "hold", "recover", "credit_cap"}:
            updates = {"strategy": "protect" if mode == "credit_cap" else mode}
            if mode in {"protect", "credit_cap"} and number is not None:
                if question.annual:
                    # Each identical shipment must deliver its share of the
                    # annual minimum, including the last fractional fil.
                    quantity = question.frequency or terms.shipments
                    number = (number / quantity).quantize(Decimal("0.01"), rounding=ROUND_CEILING)
                    updates["shipments"] = quantity
                updates["floor_aed"] = number
            terms = terms.model_copy(update=updates)
        elif mode == "share":
            terms = terms.model_copy(update={"strategy": "share", "share_pct": number})
        elif mode in {"price", "change", "percent"} and terms.price_aed:
            if mode == "percent":
                number = cash(number * terms.price_aed / 100)
            change = number - terms.price_aed if mode == "price" else number
            terms = terms.model_copy(update={"strategy": "negotiated", "price_change_aed": change})
        current = _model(case, terms, day, offer, fast=True)
        if mode == "credit_cap" and current["limits"].get("under_credit"):
            if current["limits"]["credit_ceiling_aed"] is None:
                return ("I have no recorded letter of credit amount. Confirm its limit, expiry and terms.",
                        "لا يوجد مبلغ مسجّل للاعتماد المستندي. أكّد حدّه وصلاحيته وشروطه.")
            capped = current["limits"]["under_credit"]
            current = {**current, "selected": capped, "available": capped["available"]}
    if "historical_benchmark" in current["cautions"]:
        return _blocked(current)
    if not current["available"]:
        return _commercial_hold(current, question, offer)
    if draft:
        if not current["approved"]:
            return ("The buyer draft is private and unsent. Review the exact bilingual text and approve it in Commercial returns.",
                    "مسودة المشتري خاصة وغير مرسلة. راجع النص باللغتين واعتمده في العائد التجاري.")
        label_en, label_ar = ("Simulation · ", "محاكاة · ") if current["demo"] else ("", "")
        return (label_en + "Approved · Unsent\n" + current["buyer"]["en"].split("Suggested message\n")[-1],
                label_ar + "مُعتمدة · غير مرسلة\n" + current["buyer"]["ar"].split("رسالة مقترحة\n")[-1])
    if question.kind in {"protect", "credit_cap"}:
        if context is not None and question.amount is not None:
            context["commercial_context"] = {
                "topic": "buyer", "kind": question.kind, "basis": token, "requested": sorted(named),
                "credit": question.credit, "annual": question.annual,
                "frequency": terms.shipments if question.annual else None,
            }
        en, ar = _ceiling_answer(current, question)
        if question.annual:
            annual = _amount(current["selected"]["annual_importer_aed"])
            en = (f"For {terms.shipments:,} equal shipments per year, the buyer saves AED {annual} annually. "
                  "Per shipment · " + en)
            ar = (f"على {terms.shipments:,} شحنة متماثلة في السنة، يوفر المشتري {annual} درهم سنويًا. "
                  "لكل شحنة · " + ar)
    elif question.kind == "recover":
        en, ar = _recovery_answer(current, question)
    else:
        if context is not None and (question.buyer_minimum is not None or question.kind == "share"):
            # Both a price and a saving were in play. The next question
            # may refer to the buyer, but cannot inherit either number.
            context["commercial_context"] = {"topic": "buyer_offer", "basis": token, "requested": sorted(named)}
        en, ar = _split_answer(current, question, terms)
    caution_en, caution_ar = _limits_advice(current["selected"])
    en += caution_en
    ar += caution_ar
    if offer:
        names = " + ".join(offer["names"])
        total = _amount(offer["total_aed"])
        qualifier = "Selected for review" if offer["selected"] else "Conditional offer"
        label = "مختار للمراجعة" if offer["selected"] else "عرض مشروط"
        en = f"{qualifier} · {names} · Delivered total AED {total}. " + en
        ar = f"{label} · {names} · إجمالي التوريد {total} درهم. " + ar
    elif current["proposal"]["basis"] == "indicative":
        en, ar = "Supplier estimate · " + en, "تقدير للتوريد · " + ar
    elif current["proposal"]["basis"] == "override":
        en, ar = "Entered cost · " + en, "تكلفة مدخلة · " + ar
    elif current.get("current_materials"):
        en = "Current materials, no supplier change. " + en
        ar = "المواد الحالية دون تغيير المورّد. " + ar
    basis_en, basis_ar = duty_condition(current["evidence"]["national"])
    en += " Conditional on origin and valuation. " + basis_en
    ar += " مشروط بإثبات المنشأ والتقييم. " + basis_ar
    if "tax_omitted" in current["cautions"]:
        en += " Import tax excluded."
        ar += " ضريبة الاستيراد مستبعدة."
    if current["demo"]:
        en, ar = "Simulation · " + en, "محاكاة · " + ar
    return en, ar
