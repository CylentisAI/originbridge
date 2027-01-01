"""Private commercial what-ifs. The only outputs are a proposed input and its explanation.

All values are measured against the saved alternatives for the same shipment.
Only the ordinary transaction engine may evaluate an illustration. No action,
approval or quote is persisted here.
"""
from __future__ import annotations

import re

from cepa.commerce_ledger import Terms, read_model, responsibility
from cepa.commerce_questions import folded

COST_SCOPE = (
    "Which cost changed, and by how much for the whole shipment? "
    "Give the change in AED and say whether it is on top of the current offer or the original cost. "
    "For example, “Freight rose by AED 500. What’s my margin?”",
    "أي تكلفة تغيّرت وبكم للشحنة كاملة؟ اذكر الفرق بالدرهم وهل هو فوق العرض الحالي أم التكلفة الأصلية. "
    "مثلاً «زاد الشحن 500 درهم، كم ربحي؟»",
)
COST_MATERIAL = (
    "Choose the exact replacement line in Commercial returns first. I can’t apply that change to another material.",
    "حدّد بند الاستبدال المقصود أولًا في العائد التجاري. لا يمكنني تطبيق هذا الفرق على مادة أخرى.",
)
COST_RANGE = (
    "That change takes a cost outside its range. Check the full delivered total, any one-off amount and the cost basis.",
    "يخرج التغيير بالتكلفة عن النطاق المقبول. راجع إجمالي التوريد والتكاليف لمرة واحدة وأساس المقارنة.",
)
_COST_LABEL = {
    "freight": ("Freight", "الشحن"),
    "insurance": ("Insurance", "التأمين"),
    "certification_aed": ("Certification", "التصديق"),
    "manufacturing_aed": ("Manufacturing", "التصنيع"),
    "tooling_aed": ("One-off tooling", "القوالب لمرة واحدة"),
    "setup_aed": ("One-off setup", "التجهيز لمرة واحدة"),
}
_MATERIALS = [
    re.compile(x)
    for x in (
        r"\b(?:cartons?|boxes|box|paperboard)\b|كرتون|علب ورق",
        r"\b(?:bottles?|vials?)\b|زجاج(?:ة|ات)|قوارير",
        r"\b(?:labels?|stickers?)\b|ملصق",
        r"\b(?:pumps?)\b|مضخ",
        r"\b(?:closures?|caps?|lids?)\b|اغطية|غطاء",
        r"\b(?:oils?|fragrance|perfume|oud)\b|عطر|زيت|عود",
        r"\b(?:stabilizers?|emulsifiers?|polymers?)\b|مثبت|مستحلب|بوليمر",
        r"\b(?:peptides?)\b|ببتيد",
    )
]
_PACK = re.compile(r"\b(?:packaging|packing)\b|تغليف|العبو|تعبئة")


def consistent_line(text, proposal):
    """Only check for conflicts. Never change the user's selected material."""
    if not proposal or len(proposal["line_ids"]) != 1:
        return False
    question = folded(text)
    line = folded(proposal["descriptions"][0])
    if any(pattern.search(question) and not pattern.search(line) for pattern in _MATERIALS):
        return False
    if _PACK.search(question) and not (_PACK.search(line) or any(p.search(line) for p in _MATERIALS[:5])):
        return False
    return True


def cost_inputs(terms, question):
    """Update one seller charge or one route payment. The Incoterm decides who pays."""
    data = terms.model_dump()
    data.update(assumptions_confirmed=False)
    key = question.component
    dest = data["after"] if key in {"freight", "insurance"} else data
    old = dest[key]
    dest[key] += question.amount
    trial = read_model(Terms, data)
    who = responsibility(trial).get(key, "seller")
    en, ar = _COST_LABEL[key]
    en += f" changes from AED {old:,.2f} to AED {dest[key]:,.2f}."
    ar += f" من {old:,.2f} إلى {dest[key]:,.2f} درهم."
    if who == "seller":
        en += " You pay."
        ar += " تدفعها أنت."
    else:
        en += " The buyer pays."
        ar += " يتحملها المشتري."
    return trial, (en, ar)


def source_label(proposal, anchor, amount):
    """Name both the base cost and the resulting full price, including any setup."""
    key = proposal["line_ids"][0]
    cost = proposal["delivered_aed"]
    base = cost - amount
    label = (
        ("original cost", "التكلفة الأصلية")
        if anchor == "original"
        else ("proposed cost", "التكلفة المقترحة")
    )
    return (
        f"{key} · Against the {label[0]} of AED {base:,.2f}, delivered total AED {cost:,.2f}.",
        f"{key} · مقارنةً مع {label[1]} البالغة {base:,.2f} درهم، إجمالي التوريد {cost:,.2f} درهم.",
    )


def terms_answer(terms, requested):
    """Avoid a spurious margin comparison across two incompatible invoices."""
    labels = []
    ar = []
    for item in requested.split():
        seats = responsibility(terms.model_copy(update={"incoterm": item}))

        def payer(key):
            return ("you", "أنت") if seats[key] == "seller" else ("buyer", "المشتري")

        freight, duty = payer("freight"), payer("duty")
        labels.append(f"{item} · Freight — {freight[0]}. Duty — {duty[0]}.")
        ar.append(f"{item} · الشحن على {freight[1]}. الرسوم على {duty[1]}.")
    if terms.incoterm:
        labels.append(f"The saved term is {terms.incoterm}.")
        ar.append(f"الشرط المسجّل {terms.incoterm}.")
    labels.append(
        "To compare margins, enter the named place, price, route costs and customs basis "
        "for each term in Commercial returns. No change saved."
    )
    ar.append(
        "لمقارنة الهوامش، أدخل المكان والسعر وتكاليف النقل وأساس التقييم الجمركي لكل شرط "
        "في العائد التجاري. لم تُحفظ أي تغييرات."
    )
    return " ".join(labels), " ".join(ar)
