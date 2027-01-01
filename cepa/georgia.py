"""Georgia's import treatment of UAE goods. All amounts remain conditional.

Agreement, national classification, Tax Code and proof of origin are separate
evidence. Identical digits alone cannot resolve a change of scope.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

PINS = {
    "ge-sources.json": "4459073dcb969d0dc106c96ec382a29b045eac9fd31b3d54a8940fbff6d61046",
    "ge-checked.json.gz": "a63184550fdfedab2eec495cc28ddf36f8448248b8728c032e5f1f20840d75cc",
}
REG = data.checked("ge-sources.json", PINS["ge-sources.json"])
FIRST = date.fromisoformat(REG["entry"])
LAST = date.fromisoformat(REG["observed"])
EXTENSION = date(2026, 1, 1)  # Law 1061 continues the raw tobacco provision
MANUAL = {k for k, _ in data.CHECKS["GE"]}
TARIFF = REG["selectors"]
EXEMPT = tuple(REG["relief"])
COUNTRY_CODE = re.compile("[0-9]{11}")
PCT = re.compile(r"(0|5|12)%")


def _source(key, page=None, title=None):
    source = REG["sources"][key]
    return {
        "url": source["url"] + (f"#page={page}" if page else ""),
        "page": page,
        "title": title or source["title"],
        "sha256": source["sha256"],
    }


def references():
    return deepcopy(list(REG["sources"].values()))


def _percent(raw):
    return int(raw[:-1]) if PCT.fullmatch(raw) else None


def _verified(rows):
    if (
        REG["schema"] != 1
        or REG["direction"] != "AE exports"
        or REG["partner"] != "GE"
        or REG["index_sha256"] != data.MANIFEST["markets"]["GE"]["sha256"]
        or REG["rows_sha256"] != PINS["ge-checked.json.gz"]
        or len(TARIFF) != 230
        or len(rows) != 10919
    ):
        raise RuntimeError("Georgia sources or direction changed")
    index = {r[0]: r for r in data._rows("GE")}
    book = {}
    native = set()
    for record in rows:
        k, eng, geo, goods, issues, page = record
        if (
            not COUNTRY_CODE.fullmatch(k)
            or k in book
            or bool(eng) != bool(geo)
            or bool(eng) != (k in index)
            or not (eng or goods)
            or (page and not 1 <= page <= 34)
        ):
            raise RuntimeError("Wrong Georgian document scope")
        if eng:
            p, i, base, category, _ = eng
            kp, ki = geo
            prior = index[k]
            if (
                not 246 <= p <= 738
                or not 296 <= kp <= 829
                or min(i, ki) < 1
                or prior[1] != kp
                or prior[3] != category
                or (prior[2] + "%" != base if prior[2] else _percent(base) is not None)
            ):
                raise RuntimeError("Georgian treaty columns changed")
        if goods:
            table, row, _, _, q = goods
            selectors = [k[:n] for n in (2, 4, 6, 8, 11) if k[:n] in TARIFF]
            if not 3 <= table <= 113 or not row or ([q] if q else []) != selectors:
                raise RuntimeError("Wrong Georgian national selector")
            native.add(k)
        if (not eng) != ("no_annex_link" in issues) or (not goods) != ("not_in_edition" in issues):
            raise RuntimeError("Lost Georgian cross-edition warning")
        book[k] = record
    if len(native) != 10242 or not index.keys() <= book.keys() or not MANUAL <= native:
        raise RuntimeError("Incomplete Georgian schedule")
    return book


@lru_cache(maxsize=1)
def _book():
    if data.partner_pins("GE") != PINS:
        raise RuntimeError("Georgian register is not pinned")
    return _verified(data.checked("ge-checked.json.gz", PINS["ge-checked.json.gz"]))


def matches(prefix, on, limit=8):
    """National candidates in the checked period. No automatic choice of suffix."""
    if not isinstance(prefix, str) or not re.fullmatch(r"[0-9]{0,11}", prefix) or not FIRST <= on <= LAST:
        return [], 0
    values = [k for k, r in _book().items() if r[3] and k.startswith(prefix)]
    return values[: max(0, limit)], len(values)


def label(code):
    row = _book().get(code) if isinstance(code, str) else None
    if row:
        return row[1][4] if row[1] else row[3][2]
    return None


# Columns 3 and 4 are alternatives. A plus sign means cumulative tests within
# one option. English 3-A-4 through 3-A-7 and Georgian 3-A-6 through 3-A-9.
# Every range is explicit, including gaps. Never repair the cereal range.
ROWS = (
    ("0101-0106", 39, 54, "wo_01"),
    ("0201-0210", 40, 54, "wo_01_02"),
    ("0301-0309", 40, 54, "wo_03"),
    ("0501-0511", 40, 54, "wo_05"),
    ("0601-0604", 40, 54, "wo_06"),
    ("0701-0714", 40, 55, "wo_07"),
    ("0801-0814", 40, 55, "wo_08"),
    ("0901", 40, 55, "ctsh"),
    ("0902", 40, 55, "ctsh"),
    ("ex 0904-0910", 40, 55, "spices"),
    ("1010-1008", 40, 55, "cereals"),
    ("1201-1207, 1209-1214", 40, 55, "wo_12"),
    ("1301", 41, 55, "wo"),
    ("1401-1404", 41, 55, "wo_14"),
    ("1507-1508", 41, 55, "oil"),
    ("1510-1515", 41, 56, "oil"),
    ("1701", 41, 56, "sugar"),
    ("2401", 41, 56, "wo"),
    ("2501-2530", 41, 56, "ctsh"),
    ("6101-6117", 41, 56, "knit"),
    ("6201-6217", 41, 56, "sew"),
    ("6301-6308", 41, 56, "sew"),
    ("ex 7106, 7108, 7110", 42, 56, "metals"),
    ("8101-8113", 42, 57, "ctsh"),
    ("8401-8487", 42, 57, "combined"),
    ("8501-8549", 42, 57, "combined"),
    ("8709", 42, 57, "combined"),
    ("8716", 42, 57, "combined"),
    ("9001-9033", 42, 57, "combined"),
)


@lru_cache(maxsize=1)
def _scopes():
    scopes = {}
    for entry in ROWS:
        if entry[-1] == "cereals":
            # Hold the product family explicitly described in the printed
            # row. This is a review marker, never an inferred code correction.
            scopes["10"] = entry
            continue
        for part in entry[0].removeprefix("ex ").split(", "):
            endpoints = part.split("-")
            for i in range(int(endpoints[0]), int(endpoints[-1]) + 1):
                key = f"{i:04d}"
                if key in scopes:
                    raise RuntimeError("Overlapping Georgian PSR entries")
                scopes[key] = entry
    return scopes


def _scope(code):
    h, ch = code[:4], code[:2]
    if ch == "10":
        return _scopes()[ch], "cereals_range"
    if "28" <= ch <= "38":
        return ("Annex 3A · note 9", 37, 51, "chemical"), None
    row = _scopes().get(h, ("Art. 3.4", 20, 27, "general"))
    issue = None
    if row[3] == "spices" and code[:6] != "091091":
        issue = "spice_mixture"
    elif row[3] == "metals" and code[:6] not in ("710691", "710812"):
        issue = "unwrought"
    elif code.startswith(("870990", "871680", "871690")):
        issue = "vehicle_scope"
    elif h == "1510":
        issue = "oil_scope"
    elif ch in ("98", "99"):
        issue = "national_use"
    return row, issue


CHEMICAL = (
    (
        "reaction",
        "Chemical reaction creating a new molecular structure. Dissolving or changing solvent or water of crystallisation alone is insufficient.",
        "تفاعل كيميائي يغيّر البنية الجزيئية. لا تكفي الإذابة أو تغيير المذيب أو ماء التبلور وحدها.",
    ),
    (
        "purification",
        "Remove at least 80% of impurities or reduce them enough for a listed use.",
        "إزالة 80% على الأقل من الشوائب أو خفضها بما يكفي لاستخدام محدد في الملحق.",
    ),
    (
        "blend",
        "Controlled blending to predetermined specifications must change essential physical or chemical characteristics for the intended use.",
        "يجب أن يغيّر المزج المضبوط وفق مواصفات مسبقة الخصائص الفيزيائية أو الكيميائية الأساسية للاستخدام المقصود.",
    ),
    (
        "particle_size",
        "Controlled particle modification with defined size, distribution or surface area and changed properties. Simple crushing or pressing is insufficient.",
        "تعديل مضبوط للجسيمات يحدد حجمها أو توزيعها أو مساحة سطحها ويغيّر خصائصها. لا يكفي السحق أو الضغط البسيط.",
    ),
    (
        "standard",
        "Produce an analytical, calibration or reference standard with manufacturer-certified purity or proportions.",
        "إنتاج مادة قياسية للتحليل أو المعايرة أو المرجعية بنقاوة أو نسب معتمدة من المصنّع.",
    ),
    (
        "isomer",
        "Separate isomers from a mixture in the territory of one or both Parties.",
        "فصل الأيزومرات من خليط في إقليم أحد الطرفين أو كليهما.",
    ),
)
PROCESSES = {
    "oil": ("refining crude oils", "تكرير الزيوت الخام"),
    "sugar": ("refining sugar", "تكرير السكر"),
    "knit": (
        "knit to shape and sew or otherwise assemble in one or both Parties",
        "حياكة بالشكل المطلوب وخياطة أو تجميع بطريقة أخرى في أحد الطرفين أو كليهما",
    ),
    "sew": (
        "cut and sew or otherwise assemble in one or both Parties",
        "قص وخياطة أو تجميع بطريقة أخرى في أحد الطرفين أو كليهما",
    ),
    "metals": (
        "Electrolytic, thermal or chemical separation of precious metals of 7106, 7108 or 7110.",
        "فصل كهربائي أو حراري أو كيميائي للمعادن الثمينة من البنود 7106 أو 7108 أو 7110.",
    ),
}


def _choice(*, ctc=None, exw=None, process=None, label=None, chapters=()):
    return dict(
        ctc=ctc,
        exw=exw,
        process=process,
        summary=list(label) if label else None,
        wholly_obtained_chapters=list(chapters),
    )


def _routes(kind):
    if kind == "cereals":
        return [], [
            "Cereals · printed range 1010–1008 needs clarification. The row calls for wholly obtained Chapter 10 inputs.",
            "حبوب · يحتاج النطاق المطبوع 1010–1008 إلى توضيح. ينص الصف على تحصيل مدخلات الفصل 10 بالكامل.",
        ]
    if kind == "wo":
        return [_choice(process="wholly_obtained")], [
            "The goods must be wholly obtained under Article 3.3.",
            "يشترط التحصيل الكامل للسلعة وفق المادة 3.3.",
        ]
    if kind.startswith("wo_"):
        chapters = kind.split("_")[1:]
        if chapters == ["01"]:
            words = [
                "All Chapter 01 animals must be wholly obtained.",
                "يجب تحصيل جميع حيوانات الفصل 01 بالكامل.",
            ]
        else:
            words = [
                "Wholly obtained inputs required for " + ", ".join(chapters) + " (HS chapters).",
                "يشترط التحصيل الكامل لمدخلات الفصول " + " و".join(chapters) + ".",
            ]
        return [_choice(process="trace_inputs", chapters=chapters)], words
    if kind == "metals":
        text = PROCESSES[kind]
        return [_choice(ctc="CTH"), _choice(process="metals", label=text)], [
            "Unwrought only · CTH or " + text[0],
            "للمعادن غير المشغولة فقط · CTH أو " + text[1],
        ]
    if kind in PROCESSES:
        shift = "CTSH" if kind in ("oil", "sugar") else "CC"
        text = PROCESSES[kind]
        return [_choice(ctc=shift, process=kind, label=text), _choice(exw=35)], [
            f"({shift} + {text[0]}) or QVC ≥35% EXW.",
            f"({shift} مع {text[1]}) أو QVC لا يقل عن 35% من سعر المصنع.",
        ]
    if kind == "combined":
        return [_choice(ctc="CTSH", exw=25), _choice(exw=35)], [
            "(CTSH + QVC ≥25% EXW) or QVC ≥35% EXW.",
            "(CTSH مع QVC لا يقل عن 25% من سعر المصنع) أو QVC لا يقل عن 35% من سعر المصنع.",
        ]
    if kind not in {"general", "chemical", "ctsh", "spices"}:
        raise RuntimeError("Unrecognised GE rule")
    shift = "CTH" if kind in {"general", "chemical"} else "CTSH"
    routes = [_choice(ctc=shift), _choice(exw=35)]
    words = [f"{shift} or QVC ≥35% EXW.", f"{shift} أو QVC لا يقل عن 35% من سعر المصنع."]
    if kind == "chemical":
        routes.extend(_choice(process=key, label=(en, ar)) for key, en, ar in CHEMICAL)
        words = [
            "CTH, QVC ≥35% EXW or a qualifying process. Check the separation prohibition.",
            "CTH أو QVC لا يقل عن 35% من سعر المصنع أو عملية مؤهلة. تحقّق من حظر الفصل.",
        ]
    if kind == "spices":
        words = ["Spice mixtures only · " + words[0], "لخلطات التوابل فقط · " + words[1]]
    return routes, words


def _origin(code):
    (key, page, georgian, kind), issue = _scope(code)
    alternatives, words = _routes(kind)
    if issue and kind != "cereals":
        words[0] += " Confirm product scope."
        words[1] += " أكّد نطاق السلعة."
    specific = kind not in {"general", "chemical"}
    # A shift accompanied by a processing requirement is not a stand-alone
    # arithmetic route. The independent QVC route can still be modelled.
    shift = next((r["ctc"] for r in alternatives if r["ctc"] and not r["process"]), None)
    qvc = next((r["exw"] for r in alternatives if r["exw"] and not r["ctc"]), None)
    combined = next(({"EXW": r["exw"]} for r in alternatives if r["ctc"] and r["exw"]), None)
    required = next(
        (r["wholly_obtained_chapters"] for r in alternatives if r["wholly_obtained_chapters"]), []
    )
    valuation = [
        "Use CIF on import for non-originating inputs under Annex 3A."
        if specific
        else "Use customs value on import for non-originating inputs under Article 3.4.",
        "استخدم قيمة CIF للمدخلات غير ذات المنشأ عند الاستيراد وفق الملحق 3A."
        if specific
        else "استخدم القيمة الجمركية للمدخلات غير ذات المنشأ عند الاستيراد وفق المادة 3.4.",
    ]
    valuation[
        0
    ] += " For local purchases use the earliest ascertainable price, excluding transport and related costs from supplier to producer. Use the manufacturer's ex-works price net of refundable internal taxes."
    valuation[
        1
    ] += " للمشتريات المحلية استخدم أول سعر يمكن إثباته بعد استبعاد النقل وتكاليفه من المورّد إلى المنتِج. استخدم سعر باب المصنع بعد خصم الضرائب الداخلية القابلة للرد."
    textile = "50" <= code[:2] <= "63"
    tolerance_note = [
        "The 20% EXW shift tolerance covers only non-originating inputs that fail the change. Keep them in QVC.",
        "تسري سماحية التغيير البالغة 20% من سعر المصنع فقط على المدخلات غير ذات المنشأ التي لم تحقق التغيير. تبقى قيمتها ضمن حساب QVC.",
    ]
    if textile:
        tolerance_note[0] += " Chapters 50–63 also allow a separate 20% weight test."
        tolerance_note[1] += " تتيح الفصول 50–63 أيضاً اختبار وزن مستقل بنسبة 20%."
    problems = []
    if kind == "chemical":
        problems.append(
            [
                "If a change results from separation of a man-made mixture, require a reaction of the isolated material in one or both Parties.",
                "إذا نتج التغيير عن فصل خليط مصنّع فيشترط تفاعل المادة المعزولة في أحد الطرفين أو كليهما.",
            ]
        )
    locs = [
        _source("en", page, key),
        _source(
            "en", 37 if specific else 20, "Annex 3A · valuation" if specific else "Art. 3.4 · valuation"
        ),
        _source("en", 21, "Art. 3.7 · shift tolerance"),
        _source("en", 22, "Art. 3.8 · insufficient operations"),
        _source("ka", georgian, "Georgian text · " + key),
        _source("signed", page + 824, "Signed text · " + key),
    ]
    if specific:
        locs.append(_source("en", 36, "Annex 3A · HS 2022 · scope"))
        if kind.startswith("wo"):
            locs.append(_source("en", 19, "Article 3.3 · wholly obtained"))
        if code.startswith("63"):
            locs.append(_source("en", 42, "Annex 3A · 6301–6308 continuation"))
    if kind == "chemical":
        locs.extend(
            [_source("en", 38, "Chemical operations 1–3"), _source("en", 39, "Chemical operations 3–7")]
        )
    locs = list({(v["sha256"], v["page"]): v for v in locs}.values())
    return dict(
        key=key,
        page=page,
        kind=kind,
        issue=issue,
        summary=words,
        rule=words[0],
        rule_ar=words[1],
        structured=issue is None,
        specific=specific,
        alternatives=alternatives,
        ctc=shift if not issue else None,
        exw=qvc if not issue else None,
        combined=combined if not issue else None,
        tolerance=20 if shift and not issue else None,
        wholly_obtained_chapters=required,
        trace_required=kind.startswith("wo"),
        weight_tolerance_pct=20 if textile else None,
        valuation=valuation,
        valuation_basis="CIF" if specific else "customs_value",
        tolerance_note=tolerance_note,
        exceptions=problems,
        sources=locs,
        shipment_verified=False,
    )


def _treaty(eng, ka):
    if not eng:
        return None
    p, i, base, c, caption = eng
    return dict(
        category=c,
        base_raw=base,
        base_pct=_percent(base),
        scheduled_pct=0 if c == "A" else None,
        english=dict(row=i, label=caption, source=_source("en", p, f"Annex 2A · row {i}")),
        georgian=dict(row=ka[1], source=_source("ka", ka[0], f"დანართი 2A · row {ka[1]}")),
        exclusion=c == "C",
        printed=True,
        evidence=_source("en", 246, "Annex 2A · A from entry, C excluded"),
    )


def _national(goods):
    if not goods:
        return None
    table, row, text, unit, _ = goods
    return dict(
        table=table,
        row=row,
        label_ka=text,
        unit=unit if unit != "—" else None,
        source=_source("goods", None, f"Order 21 · annex · table {table}, row {row}"),
    )


def _law(code, goods, when):
    """Ordinary imports for release. A tariff column is not the final bill."""
    if not goods or not FIRST <= when <= LAST:
        return None
    older = when < EXTENSION
    book = "initial" if older else "tax"
    article = 142 if older else 139
    exceptions = 154 if older else 151
    edition, through = (
        (FIRST.isoformat(), "2025-12-31") if older else (EXTENSION.isoformat(), LAST.isoformat())
    )
    q = goods[4]
    part = i = None
    rate = "0%"
    sources = []
    condition = None
    if q:
        part, i, rate, late, early, law = TARIFF[q]
        name = f"Tax Code · Art. 197({part}) · row {i}"
        sources.extend(
            [
                _source(book, early if older else late, name),
                _source("revision", law, f"Law 4022 · Art. 1(19) · {q}"),
            ]
        )
    elif code.startswith("8703"):
        rate = "0.05 GEL/cm³ + 5% of that amount per year of use"
        condition = "vehicles"
        sources.append(_source(book, 151 if older else 149, "Tax Code · Article 197(6) · motor cars"))
    else:
        # A statutory residual zero is numeric only with an independently
        # matching zero-base treaty cell. No inference on a newer split.
        sources.extend(
            [
                _source(book, article, "Tax Code · Art. 197 · statutory lists"),
                _source("revenue", 6, "Revenue Service · ad valorem and fixed duties"),
            ]
        )
    pct = _percent(rate)
    if not q and not condition:
        treaty = _book()[code][1]
        if not treaty or treaty[2] != "0%":
            condition = "unconfirmed_residual"
            rate = None
            pct = None
    listed = code.startswith(EXEMPT) and code != REG["dutiable_exception"]
    if listed:
        pct = 0
        sources.insert(0, _source(book, exceptions, "Tax Code · Art. 199(პ) · listed exemption"))
    elif code == REG["dutiable_exception"]:
        sources.append(_source(book, exceptions, "Tax Code · Art. 199(პ) · exception for 25262000000"))
    elif code == "68129990000":
        condition = "partial_materials"
        pct = None
        sources.append(_source(book, 149 if older else 146, "Tax Code · Art. 197(1) · note to row 151"))
    elif code.startswith("24"):
        condition = "tobacco_scope"
        pct = None
        sources.append(_source(book, 153 if older else 151, "Tax Code · Art. 199(ი) · raw tobacco"))
        if not older:
            sources.append(_source("tobacco", 2, "Law 1061 · extension to 1 January 2028"))
    elif code.startswith("8703"):
        sources.append(_source(book, exceptions, "Tax Code · Art. 199(ჟ) · electric vehicles"))
    elif part == 3:
        condition = "specific_rate"
    return dict(
        start=edition,
        through=through,
        selector=q or None,
        part=part,
        table_row=i,
        listed_charge=rate,
        general_pct=pct,
        exempt=listed,
        condition=condition,
        source=sources[0],
        sources=sources,
        volume_basis=("EUR/%vol/hl" if rate and "%vol" in rate else "EUR/l") if part == 3 else None,
    )


def _verdict(code, when, flags, treaty, statute, psr):
    if when < FIRST:
        return "before_entry", "before_entry"
    if when > LAST:
        return "period_review", "period_review"
    if flags:
        issue = flags[0]
        if issue == "no_annex_link":
            return "normal_only", issue
        if issue == "not_in_edition":
            return "withdrawn", issue
        if issue in ("vehicles", "partial_materials", "tobacco_scope", "national_use"):
            return "conditions", issue
        return "source_warning", issue
    if treaty["exclusion"]:
        return "excluded", "exclusion"
    if not psr["structured"]:
        return "rule_review", psr["issue"]
    if psr["trace_required"]:
        return "conditions", "trace_inputs"
    if statute["general_pct"] is None:
        return "conditions", statute["condition"]
    return "comparison", None


def _proof():
    return dict(
        submit=[
            "Present the proof and supporting documents with the import declaration. Confirm the issuing authority and accepted channel.",
            "قدّم إثبات المنشأ والمستندات المؤيدة مع بيان الاستيراد. أكد الجهة المصدرة والطريقة المقبولة.",
        ],
        language="en",
        validity_years=1,
        exceptional_issue_max_months_from_shipment=12,
        record_years_min=3,
        record_start={"producer": "issue", "exporter": "issue", "issuer": "issue", "importer": "import"},
        sources=[
            _source("en", 25, "Article 3.17 · transit"),
            _source("en", 26, "Free zones · third-party invoicing · proof"),
            _source("en", 27, "English proof · validity"),
            _source("en", 29, "Certificate timing"),
            _source("en", 30, "Retrospective issue and presentation"),
            _source("en", 34, "Records"),
            _source("en", 43, "Annex 3B · certificate"),
        ],
    )


def _references(treaty, statute, native, psr, wco_page, code):
    items = []
    if native:
        items.extend(
            [native["source"], _source("order", 1, "Finance Order 21 · effective 26 January 2024")]
        )
    if treaty:
        items.extend([treaty["english"]["source"], treaty["georgian"]["source"], treaty["evidence"]])
    if statute:
        items.extend(statute["sources"])
    if wco_page:
        items.append(_source("wco", wco_page, "WCO · HS scope check"))
    if code in ("39233010100", "39233010900"):
        items.extend(
            [
                _source("signed", 226, "Signed Annex 2A · parent"),
                _source("signed", 227, "Signed Annex 2A · conflicting child"),
            ]
        )
    items.extend(
        [
            _source("en", 9, "Art. 2.4 · tariff treatment"),
            _source("en", 10, "Art. 2.6 · HS transposition"),
            _source("entry"),
            _source("en", 243, "Art. 18.6 · English precedence"),
            *psr["sources"],
        ]
    )
    return list({x["url"]: x for x in items}.values())


def detail(code, when):
    if not isinstance(code, str) or not COUNTRY_CODE.fullmatch(code):
        return None
    row = _book().get(code)
    if not row:
        return None
    _, eng, ka, goods, flags, wco = row
    treaty = _treaty(eng, ka)
    native = _national(goods)
    statute = _law(code, goods, when)
    psr = _origin(code)
    status, issue = _verdict(code, when, flags, treaty, statute, psr)
    in_scope = FIRST <= when <= LAST
    cross = bool(treaty and native and not flags and in_scope)
    pair = None
    if status == "comparison":
        pair = dict(
            normal=statute["general_pct"],
            preference=0,
            on=when.isoformat(),
            edition=statute["start"],
            through=statute["through"],
            normal_source=deepcopy(statute["source"]),
            preference_source=deepcopy(treaty["english"]["source"]),
        )
    period = "A · from entry" if treaty and treaty["category"] == "A" and when >= FIRST else None
    warning = code[:6] == "180690" and wco == 4
    if warning:
        psr["exceptions"].append(
            [
                "Confirm current chocolate classification. HS 2022 moves goods with more than 20% edible insects by weight out of 1806.90.",
                "أكد تصنيف الشوكولاتة الحالي. يستبعد إصدار 2022 من البند 1806.90 السلع التي تتجاوز فيها الحشرات الصالحة للأكل 20% من الوزن.",
            ]
        )
    return dict(
        code=code,
        on=when.isoformat(),
        label=label(code),
        status=status,
        issue=issue,
        controls=list(flags),
        individually_checked=code in MANUAL,
        category=treaty["category"] if treaty else None,
        period=period,
        edition=statute["start"] if statute else None,
        edition_sha256=PINS["ge-checked.json.gz"],
        date_in_scope=in_scope,
        cross_checked=cross,
        base_pct=treaty["base_pct"] if treaty else None,
        general_pct=statute["general_pct"] if statute else None,
        preference_pct=0 if status in ("comparison", "rule_review") else None,
        structured=cross and psr["structured"],
        trace_required=issue == "trace_inputs",
        scope_confirmation=warning,
        hs_review_page=wco,
        treaty=treaty,
        national=native,
        statutory=statute,
        psr=psr,
        pair=pair,
        proof=_proof(),
        sources=_references(treaty, statute, native, psr, wco, code),
        declaration_selected=False,
    )


def stage(terms):
    pair = terms["pair"]
    if pair:
        return terms["status"], Decimal(pair["normal"]), Decimal(pair["preference"]), terms["period"]
    if terms["status"] == "rule_review":
        return "rule_review", None, Decimal("0"), terms["period"]
    return terms["status"], None, None, None


def check(terms):
    if not terms["cross_checked"]:
        return None
    row = terms["treaty"]
    psr = terms["psr"]
    return dict(
        label=terms["label"],
        rule_verified=psr["structured"],
        staging_verified=True,
        method="Both official Annex 2A texts, Finance Order 21 and Georgian Tax Code",
        edition=data.version("GE"),
        code=terms["code"],
        stage_note=(
            f"English p. {row['english']['source']['page']}, Georgian p. {row['georgian']['source']['page']}. "
            f"Annex 2A · {row['category']}. Tax Code Articles 197 and 199."
        ),
        rule_note=f"HS 2022 · {psr['key']} · {psr['rule']} · English p. {psr['page']}.",
    )


def illustration(terms, value):
    pair = terms["pair"]
    if terms["status"] != "comparison" or not pair:
        return None
    return rates.comparison(value, Decimal(pair["normal"]), Decimal(pair["preference"]))


ADVICE = {
    "before_entry": (
        "The agreement took effect on 27 June 2024. Check the earlier import regime.",
        "بدأ سريان الاتفاقية في 27 يونيو 2024. تحقق من نظام الاستيراد السابق.",
    ),
    "period_review": (
        "The duty evidence was checked through 29 December 2026. Confirm the law and classification for the later declaration.",
        "تغطي مراجعة أدلة الرسم حتى 29 ديسمبر 2026. أكّد القانون والتصنيف الساريين للبيان اللاحق.",
    ),
    "not_in_edition": (
        "The treaty code is absent from Order 21. Ask the importer for the current eleven digits and an official correlation.",
        "رمز الاتفاقية غير وارد في القرار 21. اطلب من المستورد الرمز الحالي من 11 خانة ودليل المطابقة الرسمي.",
    ),
    "no_annex_link": (
        "This national code has no exact Annex 2A entry. Obtain the applicable concession from Georgia’s Revenue Service.",
        "لا يقابل هذا الرمز الوطني بند مطابق في الملحق 2A. اطلب الامتياز المنطبق من دائرة الإيرادات الجورجية.",
    ),
    "bottle_capacity": (
        "The English parent sets a two-litre maximum but a child says above two litres. Obtain a ruling on capacity and preforms.",
        "يحدد البند الإنجليزي الأعلى سعة لترين كحد أقصى ويذكر فرع منه أكثر من لترين. اطلب حكماً بشأن السعة وأشكال العبوات الأولية.",
    ),
    "poultry_names": (
        "The Georgian treaty reverses the duck and goose names. Confirm species against the English text and Order 21.",
        "يعكس النص الجورجي للاتفاقية تسميتي البط والإوز. تأكد من النوع في النص الإنجليزي والقرار 21.",
    ),
    "partial_materials": (
        "Article 197 limits row 151 to specified paper, millboard, felt or compressed-fibre sealing material. Confirm the exact product.",
        "تحصر المادة 197 الصف 151 في أنواع محددة من الورق والورق المقوّى واللباد ومواد الإحكام من الألياف المضغوطة. أكّد المنتج.",
    ),
    "wood_base": (
        "The treaty shows zero while the tax table lists heading 4418 at 12%. Confirm the flooring and duty with Customs.",
        "تعرض الاتفاقية صفراً بينما يورد جدول الضريبة البند 4418 بنسبة 12%. أكد نوع الأرضية والرسم مع الجمارك.",
    ),
    "tobacco_scope": (
        "Confirm raw tobacco and cessation-product scope. Check the dated Article 199 relief and excise separately.",
        "تحقق من نطاق التبغ الخام ومنتجات الإقلاع عن التدخين ومن إعفاء المادة 199 في التاريخ المحدد والضريبة الانتقائية بصورة مستقلة.",
    ),
    "vehicles": (
        "Confirm vehicle class, engine size, years in use and any electric-vehicle exemption. No ad valorem conversion.",
        "تحقق من فئة المركبة وسعة المحرك وسنوات الاستخدام وإعفاء المركبات الكهربائية إن انطبق. لا نحول الرسم إلى نسبة من القيمة.",
    ),
    "national_use": (
        "Check the special national use and customs procedure before relying on this line.",
        "تحقق من الاستخدام الوطني الخاص والإجراء الجمركي قبل الاعتماد على البند.",
    ),
    "hs_change": (
        "HS 2022 changed this subheading. Confirm that the shipment remains within the original concession. The WCO table is a review aid.",
        "تغيّر البند الفرعي في إصدار 2022. أكّد بقاء الشحنة ضمن نطاق الامتياز الأصلي. جدول منظمة الجمارك العالمية أداة للمراجعة.",
    ),
    "changed_scope": (
        "The product or a parent description differs in Order 21. Confirm the scope against both sources before pricing.",
        "يختلف وصف المنتج أو بند أعلى في القرار 21. تحقق من النطاق في المصدرين قبل التسعير.",
    ),
    "changed_residual": (
        "The national subdivisions changed around an “other” line. Check which goods now remain in that residual category.",
        "تغيّرت التقسيمات الوطنية المحيطة ببند «أخرى». أكّد السلع المتبقية فيه حالياً.",
    ),
    "exclusion": (
        "Annex 2A marks this line C. Check ordinary duty and any separate exemption. No CEPA reduction.",
        "يرمز الملحق 2A لهذا البند بالحرف C. تحقّق من الرسم العام وأي إعفاء مستقل. لا تخفيض بموجب الاتفاقية.",
    ),
    "spice_mixture": (
        "The specific rule covers mixtures of spices. Confirm ingredients before choosing it or Article 3.4.",
        "تخصّ القاعدة المحددة خلطات التوابل. تحقّق من المكونات قبل اختيارها أو المادة 3.4.",
    ),
    "unwrought": (
        "The listed alternative applies only to unwrought metal. Confirm its form and any separation process.",
        "يخص البديل المدرج المعدن غير المشغول فقط. أكّد شكله وأي عملية فصل.",
    ),
    "oil_scope": (
        "The printed range starts at 1510, while the oil examples are narrower. Confirm the product and refining operation.",
        "يبدأ النطاق المنشور بالبند 1510 وأمثلة الزيوت أضيق نطاقاً. أكّد المنتج وعملية التكرير.",
    ),
    "vehicle_scope": (
        "A component or other vehicle may sit outside the description of the listed vehicle. Confirm the applicable origin rule.",
        "قد تقع القطعة أو المركبة الأخرى خارج وصف المركبة المدرجة. أكّد قاعدة المنشأ المنطبقة.",
    ),
    "trace_inputs": (
        "Obtain production and input records for the wholly obtained test. The tariff alone cannot substantiate a saving.",
        "اطلب سجلات الإنتاج والمدخلات للتحقّق من التحصيل الكامل. لا تثبت التعرفة وحدها وجود وفر.",
    ),
    "specific_rate": (
        "The ordinary duty is quantity-based. Confirm the litres and any alcohol strength before comparing.",
        "يعتمد الرسم العام على الكمية. أكّد عدد اللترات وتركيز الكحول إن لزم قبل المقارنة.",
    ),
    "different_rate": (
        "The statutory and printed rates differ. Obtain the applicable duty in writing.",
        "يختلف الرسم القانوني عن المطبوع. اطلب تأكيد الرسم المطبّق كتابياً.",
    ),
}


def guidance(terms):
    """Short actionable advice. None of these cases certifies origin."""
    issue = terms["issue"]
    if issue == "cereals_range":
        return list(terms["psr"]["summary"])
    if issue in ADVICE:
        return list(ADVICE[issue])
    if terms["scope_confirmation"]:
        return list(terms["psr"]["exceptions"][-1])
    stat = terms["statutory"]
    if stat and stat["exempt"]:
        return [
            "Article 199 already exempts this code from ordinary import duty. The printed treaty base cannot produce another saving.",
            "تعفي المادة 199 هذا الرمز أصلاً من رسم الاستيراد العام. لا ينتج عن أساس الاتفاقية المطبوع وفر إضافي.",
        ]
    if terms["pair"] and terms["pair"]["normal"] == 0:
        return [
            "The ordinary and conditional CEPA rates are both zero. Confirm other taxes, source evidence and any filing needs.",
            "الرسم العام ورسم الشراكة المشروط كلاهما صفر. أكّد الضرائب الأخرى وأدلة المنشأ ومتطلبات البيان.",
        ]
    return [
        "Confirm classification, any other ordinary exemption, origin and transport. Present proof with the declaration.",
        "أكّد التصنيف وأي إعفاء عام آخر والمنشأ والنقل. قدّم الإثبات مع البيان الجمركي.",
    ]


@lru_cache(maxsize=1)
def _counts():
    book = _book()
    statuses = Counter()
    rules = Counter()
    rates_seen = Counter()
    flags = Counter()
    relief = 0
    compared_exempt = 0
    for k, (_, en, ka, goods, warnings, _) in book.items():
        t = detail(k, LAST)
        statuses[t["status"]] += 1
        if goods:
            rules[t["psr"]["kind"]] += 1
            if t["statutory"]["exempt"]:
                relief += 1
                compared_exempt += bool(t["pair"])
        if en:
            rates_seen[en[3]] += 1
        flags.update(warnings)
    return dict(
        as_of=LAST.isoformat(),
        entry=FIRST.isoformat(),
        items=len(book),
        national=10242,
        treaty=10058,
        shared_codes=9381,
        agreement_exclusions=rates_seen["C"],
        immediate=rates_seen["A"],
        specific_bases=296,
        duty_selectors=len(TARIFF),
        original_controls=len(MANUAL),
        code_exemptions=relief,
        exempt_compared=compared_exempt,
        comparisons=statuses["comparison"],
        statuses=dict(statuses),
        rules=dict(rules),
        issues=dict(flags),
    )


def coverage():
    return deepcopy(_counts())
