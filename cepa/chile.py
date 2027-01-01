"""Chile inbound only. Annex 2A plus the numbered national Customs concordance."""
from __future__ import annotations
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data

START = date(2025, 11, 24)
FILENAME = "CL-master.pdf"
PHASES = ("2025-11-24", "2026-01-01", "2027-01-01")
# Customs identifies its 2023 edition as in force. Observations are bounded
# to the complete domestic publication, workbook and section rechecks. They
# do not establish that duty never changed between entry and those dates.
CUSTOMS_EDITION = "2023-01-01"
CUSTOMS_CHECKS = {
    "2026-12-29": "9d562c9fb230e88fba2d26cc756ef71b3f64d3ff7c1e0f94b9a46c0f01473f83",
    "2026-12-30": "2ce994757783eadc020c6c023e6589487d8da0c56123b1166172fa303809cc57",
}
RULES = {
    "general": ("Article 3.4 · CTH or regional value of at least 40% FOB or 35% ex works.",
                "المادة ٣٫٤ · تغيير البند أو قيمة إقليمية لا تقل عن ٤٠٪ فوب أو ٣٥٪ تسليم المصنع."),
    "chemical": ("CTH or 40% FOB or 35% ex works. Chapters 28–38 also have specific process rules and a separate 20% ex-works limit on same-heading materials.",
                 "تغيير البند أو ٤٠٪ فوب أو ٣٥٪ تسليم المصنع. للفصول ٢٨–٣٨ قواعد تصنيع خاصة وحد مستقل ٢٠٪ من سعر المصنع لمواد البند نفسه."),
    "combined": ("Either CTSH plus 30% FOB or 25% ex works, or 40% FOB or 35% ex works without that shift.",
                 "إما تغيير البند الفرعي مع ٣٠٪ فوب أو ٢٥٪ تسليم المصنع، وإما ٤٠٪ فوب أو ٣٥٪ تسليم المصنع دون هذا التحول."),
    "shift": ("CTSH or regional value of at least 40% FOB or 35% ex works.",
              "تغيير البند الفرعي أو قيمة إقليمية لا تقل عن ٤٠٪ فوب أو ٣٥٪ تسليم المصنع."),
    "coffee": ("CTSH, or roasting and mixing, or 40% FOB or 35% ex works. Confirm the actual processing.",
               "تغيير البند الفرعي أو التحميص والخلط أو ٤٠٪ فوب أو ٣٥٪ تسليم المصنع. تحقق من التصنيع الفعلي."),
    "refining": ("CTSH with the specified refining, or 40% FOB or 35% ex works. A shift alone is insufficient.",
                 "تغيير البند الفرعي مع التكرير المحدد أو ٤٠٪ فوب أو ٣٥٪ تسليم المصنع. التحول وحده لا يكفي."),
    "textiles": ("Change of chapter with the listed making-up operations, or 40% FOB or 35% ex works.",
                 "تغيير الفصل مع عمليات التجهيز المحددة أو ٤٠٪ فوب أو ٣٥٪ تسليم المصنع."),
    "metals": ("Confirm the unwrought scope. The annex lists CTH or electrolytic, thermal or chemical separation for the specified precious metals.",
               "تحقق من نطاق المعادن الخام. يذكر الملحق تغيير البند أو الفصل الكهربائي أو الحراري أو الكيميائي للمعادن المحددة."),
    "scope": ("Only the described products use the ex rule. Confirm scope before selecting either rule.",
              "تنطبق قاعدة الاستثناء على المنتجات الموصوفة فقط. أكد انطباق الوصف قبل اختيار القاعدة."),
}
LIMITS = {
    "wording": ("Check both descriptions with the importer. The treaty and Customs wordings differ.",
                "راجع الوصفين مع المستورد لاختلاف نص الاتفاقية عن وصف الجمارك."),
    "energy": ("Check the Energy Resources Understanding and actual product scope. No blanket Chapter 27 conclusion.",
               "راجع تفاهم موارد الطاقة ونطاق المنتج المحدد قبل الاستناد إلى الفصل ٢٧."),
    "sets": ("Check whether this is a GRI 3 set. Article 3.14 has its own 15% ex-works ceiling for non-originating products.",
             "تأكد من تصنيف المجموعة بموجب القاعدة العامة ٣. للمادة ٣٫١٤ حد مستقل ١٥٪ من سعر المصنع للمنتجات غير المنشأة."),
    "EX": ("Excluded from elimination. Verify ordinary treatment including any special duties.",
           "مستثنى من الإلغاء. تحقق من المعاملة العادية وأي رسوم خاصة."),
}
PROOF = (
    "Confirm the issuing authority and Annex 3B certificate. Complete proof in English, valid one year from issue. Check implementation before using digital exchange, an authorised declaration or self-certification.",
    "أكد جهة الإصدار وشهادة الملحق ٣ب. يُحرر الإثبات بالإنجليزية وصلاحيته سنة من الإصدار. تحقق من تفعيل التبادل الإلكتروني أو تصريح المصدر المعتمد أو التصديق الذاتي."
)
PROCESS = (
    "Check actual production against Arts. 3.7–3.8, sets, outward processing and transit. Keep supporting evidence for at least five years from issue for the producer or exporter, from import for the importer. Local rules may require longer.",
    "راجع التصنيع الفعلي وفق المادتين ٣٫٧ و٣٫٨ والمجموعات والتصنيع الخارجي والعبور. احفظ المستندات خمس سنوات على الأقل من الإصدار للمنتج أو المصدر ومن الاستيراد للمستورد، أو أكثر وفق القانون المحلي."
)
CHEMICAL = (
    "Review reaction, purification, controlled mixing, particle size, standard materials or isomer separation against Annex 3A. Simple blending is insufficient. Separation from a synthetic mixture alone does not establish the shift.",
    "راجع التفاعل أو التنقية أو الخلط المنضبط أو حجم الجسيمات أو المواد القياسية أو فصل المتماكبات وفق الملحق ٣أ. لا يكفي الخلط البسيط أو الفصل وحده من مزيج اصطناعي."
)


@lru_cache(maxsize=1)
def _sources():
    name = "cl-sources.json"
    register = data.checked(name, data.partner_pins("CL")[name])
    index = register["aduana.html"]
    if index["sha256"] != CUSTOMS_CHECKS.get(index["retrieved"]) or any(
        register[key]["retrieved"] != index["retrieved"]
        for key in ("arancel.xlsx", *(f"s-{i}.xlsx" for i in range(1, 22)))
    ):
        raise RuntimeError("Chilean Customs edition mismatch")
    return register


def references():
    return [{**x, "pages": [1, x["pages"]] if x.get("pages") else []} for x in _sources().values()]


def _source(file, page=None, name=None):
    x = _sources()[file]
    return dict(url=x["url"] + (f"#page={page}" if page else ""), page=page, sha256=x["sha256"],
                title=name or x["title"], file=file)


def _kind(k, selectors):
    kinds = [s["kind"] for s in selectors]
    return "scope" if "scope" in kinds else kinds[0] if kinds else "chemical" if "28" <= k[:2] <= "38" else "general"


def _issue(k, row, kind):
    if row["category"] == "EX":
        return "EX"
    if row["customs"]["label_issue"]:
        return "wording"
    if k.startswith("27"):
        return "energy"
    if re.search(r"\b(sets?|surtidos?|kits?)\b", row["customs"]["label"], re.I):
        return "sets"
    if kind in ("scope", "obtained", "metals"):
        return kind
    return None


@lru_cache(maxsize=1)
def _book():
    name = "cl-checked.json.gz"
    book = data.checked(name, data.partner_pins("CL")[name])
    rows = book["items"]
    table = defaultdict(list)
    for selector in book["rules"]:
        for heading in selector["headings"]:
            table[heading].append(selector)
    reasons, kinds = Counter(), Counter()
    if len(rows) != 8738 or len(book["rules"]) != 32 or START.isoformat() != data.REVIEWS["CL"]["entry"]:
        raise RuntimeError("Chile edition mismatch")
    for k, p, base, category, periods, flag in data._rows("CL"):
        row = rows[k]
        if (p, base, category, list(periods)) != (row["page"], row["base"], row["category"], row["periods"]):
            raise RuntimeError("Chile legal row mismatch")
        selected = table.get(k[:4], [])
        if len([s for s in selected if s["kind"] != "scope"]) > 1:
            raise RuntimeError("Overlapping Chilean rules")
        kind = row["kind"] = _kind(k, selected)
        issue = row["issue"] = _issue(k, row, kind)
        reasons[issue or "paired"] += 1
        kinds[kind] += 1
    coverage = dict(items=len(rows), stages=26091, selectors=len(book["rules"]), matched=len(rows),
                    cross_checked=reasons["paired"], conflicts=sum(r["customs"]["label_issue"] for r in rows.values()),
                    states=dict(reasons), rules=dict(kinds), entry=START.isoformat(),
                    ordinary_dates=list(CUSTOMS_CHECKS), ordinary_edition=CUSTOMS_EDITION)
    return rows, dict(table), coverage, book["earlier"]


def coverage():
    return deepcopy(_book()[2])


def label(code):
    row = _book()[0].get(code)
    return row["customs"]["label"].lstrip("- ") if row else None


def _psr(k, kind, selectors):
    if kind == "obtained":
        chapter = "01 + 02" if k.startswith("02") else k[:2]
        short = (f"Verify wholly obtained inputs from HS {chapter}. Trace animals and materials back to source.",
                 f"أثبت الحصول بالكامل على مدخلات النظام المنسق {chapter}. تتبع الحيوانات والمواد إلى مصدرها.")
    else:
        short = RULES[kind]
    refs = [_source("CL-PSR.pdf", p) for p in sorted({p for x in selectors
              for p in range(x["page"], x["through"] + 1)})]
    if kind == "chemical":
        refs.extend((_source("CL-PSR.pdf", 3, "Annex 3A · note 8"),
                     _source("CL-PSR.pdf", 6, "Annex 3A · rules 7–8")))
    refs.extend([_source(FILENAME, 880, "Article 3.4 · sufficient production"),
                 _source(FILENAME, 881, "Article 3.4 · valuation"),
                 _source("CL-PSR.pdf", 3, "Annex 3A · FOB / EXW"),
                 _source(FILENAME, 883, "Articles 3.7–3.8 · tolerance and minimal processing")])
    key = " · ".join(x["key"] for x in selectors) or ("3.4 + Annex 3A note 8" if kind == "chemical" else "3.4")
    return dict(kind=kind, key=key, summary=list(short), selectors=deepcopy(selectors), sources=refs,
                chemical=list(CHEMICAL) if kind == "chemical" else None,
                alternative="3.4" if kind == "scope" and len(selectors) == 1 else None)


def detail(code, when):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{8}", code):
        return None
    rows, table, _, earlier = _book()
    row = rows.get(code)
    if not row:
        if code not in earlier:
            return None
        return dict(code=code, archived=True, earlier_label=earlier[code][1], earlier_row=earlier[code][0],
                    sources=[_source("items22.xlsx")], cross_checked=False, psr=None, issue="archived",
                    ordinary_current=False, pair=None)
    issue = row["issue"]
    item = deepcopy(row["customs"])
    refs = [_source(FILENAME, row["page"], f"Annex 2A · p. {row['page']}, row {row['row']}"),
            _source("arancel.xlsx", name=f"Customs 2023 · row {item['row']}"),
            _source(f"s-{item['section']}.xlsx", name=f"Section {item['section']} · row {item['section_row']}"),
            _source(FILENAME, 22, "Annex 2A · 2023 base and timing"),
            _source(FILENAME, 23, "Annex 2A · margins and rounding"),
            _source(FILENAME, 9, "Article 2.4.4 · lower applied MFN"),
            _source("gazette.pdf"), _source("bcn-4771.pdf")]
    if item["earlier"] != "aligned":
        refs.append(_source("items22.xlsx"))
    if issue == "energy":
        refs.append(_source(FILENAME, 1191, "Energy Resources Understanding"))
    if issue == "sets":
        refs.append(_source(FILENAME, 888, "Article 3.14 · sets"))
    idx = min(2, when.year - START.year) if when >= START and row["periods"] else None
    on = when.isoformat()
    pair = None
    if issue is None and idx is not None and on in CUSTOMS_CHECKS:
        # The normal rate comes from the Customs sheet, never row["base"].
        notice = _source("aduana.html", name=f"Chile Customs · in-force edition, section 1 · {on}")
        notice.update(sha256=CUSTOMS_CHECKS[on], retrieved=on)
        refs.append(notice)
        for source in refs[1:3]:
            source["retrieved"] = on
        pair = dict(normal=float(item["duty"]), preference=float(row["periods"][idx]), on=on,
                    edition=CUSTOMS_EDITION, through=max(CUSTOMS_CHECKS),
                    normal_source=refs[1], preference_source=refs[0], section_source=refs[2], notice=notice)
    psr = _psr(code, row["kind"], table.get(code[:4], []))
    return dict(code=code, archived=False, label=label(code), agreement=row["label"], page=row["page"],
                row=row["row"], continuation=deepcopy(row["continuation"]), layout=row["layout"],
                customs=item, issue=issue, cross_checked=not issue,
                schedule=[dict(start=d, percentage=v) for d, v in zip(PHASES, row["periods"])],
                phase=idx, ordinary_current=bool(pair), pair=pair, sources=refs, psr=psr,
                proof=list(PROOF), production=list(PROCESS),
                formalities=[_source(FILENAME, 890, "Articles 3.17–18 · transit and free zones"),
                             _source(FILENAME, 892, "Articles 3.20–21 · origin proof"),
                             _source("pro-proof.pdf", 3, "Annex 3B · box 9"),
                             _source(FILENAME, 904, "Article 3.37 · record retention")])


def check(terms):
    if terms["archived"]:
        return None
    psr = terms["psr"]
    return dict(label=terms["label"], rule_verified=terms["cross_checked"], staging_verified=True,
                stage_note=("Annex 2A pp. 21–23. Dated Chile Customs tariff checked separately. Confirm relief and remedies."
                            if terms["pair"] else
                            "Annex 2A pp. 21–23. Treaty base at 1 Jan 2023. Lower applied MFN and relief require confirmation."),
                rule_note=f"HS 2022 · {psr['key']} · {psr['summary'][0]}",
                method="Dual tariff grid and domestic section check", edition=data.version("CL"),
                code=terms["code"])


def illustration(terms, value):
    from cepa.national_rates import comparison
    pair = terms["pair"]
    if not pair:
        return None
    return comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


def guidance(terms):
    if terms["archived"]:
        return ["This is an earlier 2022 item. Confirm the current eight digits with the importer.",
                "هذا بند أقدم من عام ٢٠٢٢. أكد الرمز الحالي من ثمانية أرقام مع المستورد."]
    if terms["issue"]:
        return list(LIMITS.get(terms["issue"], terms["psr"]["summary"]))
    if pair := terms["pair"]:
        return [
            f"Chile Customs lists its 2023 tariff as in force on {pair['on']}. Confirm any relief, remedies, production and origin proof.",
            f"تعرض جمارك تشيلي تعرفة 2023 بصفتها سارية في {pair['on']}. تحقق من الإعفاءات والتدابير والتصنيع وإثبات المنشأ.",
        ]
    return ["Compare the 2023 base only. Verify any lower MFN, trade remedies, production and proof on the import date.",
            "المقارنة مع أساس ٢٠٢٣ فقط. تحقق من أي رسم عام أقل وتدابير تجارية والتصنيع والإثبات في تاريخ الاستيراد."]
