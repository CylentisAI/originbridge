"""Azerbaijan · import into Azerbaijan from the UAE, HS 2022.

Only identical, complete national lines and compatible product scope may
enter a conditional comparison. The agreement's 2024 base is historical.
A numerical shift or value test never verifies the manufacturing process.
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
    "az-sources.json": "a686f318e7677382cfd4a650526bcc1687a554ca9221aac962bd04f54ebff65e",
    "az-checked.json.gz": "df91df7af5ece690a2a76250e71da4f3e42fe1c58286ca910c7dae5293188f15",
}
REG = data.checked("az-sources.json", PINS["az-sources.json"])
FIRST = date.fromisoformat(REG["entry"])
LAST = date.fromisoformat(REG["observed"])
OILS = date(2026, 5, 1)
FABRIC = date(2026, 12, 13)
CHANGED = REG["changes"]
EARLY = REG["superseded"]
NEW = set(CHANGED["127_children"])
MANUAL = {k for k, _ in data.CHECKS["AZ"]}
COUNTRY_CODE = re.compile("[0-9]{10}")
PCT = re.compile("0|5|15")


def _source(key, page=None, title=None):
    src = REG["sources"][key]
    return dict(
        title=title or src["title"],
        sha256=src["sha256"],
        page=page,
        url=src["url"] + (f"#page={page}" if page else ""),
    )


def references():
    return deepcopy(list(REG["sources"].values()))


def _verified(rows):
    if (
        REG["direction"] != "AE exports"
        or REG["schema"] != 1
        or REG["partner"] != "AZ"
        or REG["index_sha256"] != data.MANIFEST["markets"]["AZ"]["sha256"]
        or REG["rows_sha256"] != PINS["az-checked.json.gz"]
        or len(rows) != 10842
        or set(CHANGED["127"]) != set(EARLY)
        or len(NEW) != 8
        or len(REG["future"]) != 16
    ):
        raise RuntimeError("Unexpected Azerbaijan source or direction")
    index = {r[0]: r for r in data._rows("AZ")}
    book = {}
    native = set()
    for row in rows:
        k, a, b, flags = row
        if (
            not COUNTRY_CODE.fullmatch(k)
            or k in book
            or not (a or b)
            or bool(a) != (k in index)
            or (not a) != ("no_annex_link" in flags)
            or (not b) != ("not_in_edition" in flags)
        ):
            raise RuntimeError("Unexpected Azerbaijan classification")
        if a:
            page, i, _, raw, cat, _ = a
            old = index[k]
            if (
                not 429 <= page <= 1269
                or i < 1
                or page != old[1]
                or cat != old[3]
                or cat not in ("E(0)", "EX")
                or (raw if PCT.fullmatch(raw) else "") != old[2]
            ):
                raise RuntimeError("Azerbaijan schedule cells changed")
        if b:
            table, i, _, _, raw, notes, _ = b
            if (
                not 4 <= table <= 95
                or i < 1
                or (not raw) != (k == "2812110000")
                or any(not 1 <= n <= 1194 for n in notes)
                or ("*" in raw and table not in (37, 39, 66, 69, 71, 73, 75, 76, 78, 79))
            ):
                raise RuntimeError("Azerbaijan national column changed")
            native.add(k)
        book[k] = row
    if (
        len(native) != 10727
        or len(native & index.keys()) != 10458
        or not index.keys() <= book.keys()
        or not MANUAL | NEW <= native
        or set(EARLY) & native
        or len(EARLY) != 4
        or not REG["future"].keys() <= native
    ):
        raise RuntimeError("Incomplete Azerbaijan register")
    return book


@lru_cache(maxsize=1)
def _book():
    if data.partner_pins("AZ") != PINS:
        raise RuntimeError("Unsealed Azerbaijan register")
    return _verified(data.checked("az-checked.json.gz", PINS["az-checked.json.gz"]))


def _current(k, record, on):
    if on < OILS:
        if k in EARLY:
            return EARLY[k]
        if k in NEW:
            return None, ["before_split"]
    return record[2:]


def matches(prefix, on, limit=8):
    if not isinstance(prefix, str) or not re.fullmatch(r"[0-9]{0,10}", prefix) or not FIRST <= on <= LAST:
        return [], 0
    hits = [k for k, v in _book().items() if k.startswith(prefix) and _current(k, v, on)[0]]
    return hits[: max(limit, 0)], len(hits)


def _caption(row):
    # A label such as "other" needs its actual indented parents. Preserve
    # minus signs on temperatures and do not guess absent parents.
    text = re.sub(r"^(?:[–—]\s*|-(?!\s*\d+º)\s+)*", "", row[2])
    trail = []
    for _, v in row[-1]:
        name = v.rstrip(":").strip()
        if name.casefold() not in {"digər", "digərləri"}:
            trail.append(name)

    def cut(s, n):
        return s[:n].rsplit(" ", 1)[0] + "…" if len(s) > n else s

    return " › ".join([*(cut(s, 72) for s in trail[-2:]), cut(text, 127)])


def label(code):
    row = _book().get(code) if isinstance(code, str) else None
    return _caption(row[2] or row[1]) if row else None


# Every printed selector in Annex 3A pp. 37–39. Unlisted HS headings
# take Article 3.4. The omitted 1208 and 6309–6310 are deliberate.
ROWS = (
    ("0101-0106", 37, "wo_animals"),
    ("0201-0210", 37, "wo_materials"),
    ("0301-0309", 37, "wo_materials"),
    ("0401-0410", 37, "wo_materials"),
    ("0501-0511", 37, "wo_materials"),
    ("0601-0604", 37, "wo_materials"),
    ("0701-0714", 37, "wo_materials"),
    ("0801-0814", 37, "wo_materials"),
    ("090230", 37, "tea"),
    ("091091", 37, "mixture"),
    ("1001-1008", 37, "wo_materials"),
    ("1201-1207", 37, "wo_materials"),
    ("1209-1214", 37, "wo_materials"),
    ("1301", 37, "wo_materials"),
    ("1401-1404", 38, "wo_materials"),
    ("151190", 38, "palm"),
    ("151219", 38, "oil"),
    ("151529", 38, "oil"),
    ("170199", 38, "sugar"),
    ("2401", 38, "wo_materials"),
    ("6101-6117", 38, "textile"),
    ("6201-6217", 38, "textile"),
    ("6301-6308", 38, "textile"),
    ("7102,7103,7104", 38, "stone"),
    ("7106,7108,7110", 38, "metal"),
    ("7107,7109,7111", 39, "clad"),
    ("8101-8113", 39, "alloy"),
    ("8401-8487", 39, "parts"),
    ("8501-8549", 39, "parts"),
    ("9401-9406", 39, "parts"),
)


def _selectors():
    out = {}
    for row in ROWS:
        for span in row[0].split(","):
            first, _, last = span.partition("-")
            for n in range(int(first), int(last or first) + 1):
                hs = str(n).zfill(len(first))
                if hs in out:
                    raise RuntimeError("Overlapping Annex 3A selectors")
                out[hs] = row
    return out


SPECIAL = _selectors()


def _choice(ctc=None, *, fob=None, operation=None, chapters=None, except_from=None, condition=None):
    return dict(
        ctc=ctc,
        fob=fob,
        exw=fob - 5 if fob else None,
        process=operation,
        condition=condition,
        except_from=list(except_from or ()),
        wholly_obtained_chapters=list(chapters or ()),
    )


QVC = "QVC ≥40% FOB or ≥35% EXW"
QVC_AR = "قيمة مؤهلة QVC لا تقل عن 40% من FOB أو 35% من EXW"


def _rule(code, kind):
    """Routes within a row are alternatives. Criteria within one route are cumulative."""
    value = _choice(fob=40)
    if kind.startswith("wo"):
        chapters = ["01", "02"] if code.startswith("02") else [code[:2]]
        names = " / ".join(chapters)
        if kind == "wo_animals":
            caption = [
                "All animals in chapter 01 must be wholly obtained",
                "يجب أن تكون جميع حيوانات الفصل 01 متحصلاً عليها بالكامل",
            ]
        else:
            caption = [
                f"Every input from chapter {names} must be wholly obtained",
                f"يجب الحصول بالكامل على جميع مدخلات الفصل {names}",
            ]
        return [_choice(chapters=chapters)], caption, None
    if kind == "tea":
        return (
            [_choice(fob=35, operation="blending")],
            [
                "Black or partly fermented tea in immediate packs ≤3 kg. Blending AND QVC ≥35% FOB or ≥30% EXW. Simple mixing is insufficient",
                "شاي أسود أو مخمّر جزئياً في عبوات مباشرة لا تتجاوز 3 كغ. يلزم المزج مع قيمة مؤهلة لا تقل عن 35% من FOB أو 30% من EXW. لا يكفي الخلط البسيط",
            ],
            None,
        )
    if kind == "palm":
        return (
            [_choice("CTH"), _choice(operation="refining"), value],
            [
                f"CTH, refining or {QVC}",
                f"تغيير البند CTH أو التكرير أو {QVC_AR}",
            ],
            None,
        )
    if kind in ("oil", "sugar"):
        term = "crude oil" if kind == "oil" else "raw sugar"
        ar = "الزيت الخام" if kind == "oil" else "السكر الخام"
        return (
            [_choice(operation="refining_" + term.replace(" ", "_")), value],
            [
                f"Manufacture by refining {term}, or {QVC}",
                f"التصنيع بتكرير {ar} أو {QVC_AR}",
            ],
            None,
        )
    if kind == "parts":
        return (
            [_choice("CTH", condition="otherwise"), _choice("CTSH", fob=30, condition="same_heading"), value],
            [
                f"CTH. If parts or accessories share the finished good’s heading, use CTSH together with QVC ≥30% FOB or ≥25% EXW. Independent route · {QVC}",
                f"تغيير البند CTH. إذا اتحد بند القطع أو اللوازم مع بند المنتج النهائي فيلزم تغيير البند الفرعي CTSH مع قيمة مؤهلة لا تقل عن 30% من FOB أو 25% من EXW. البديل المستقل هو {QVC_AR}",
            ],
            None,
        )
    if kind == "stone":
        # Only 7103.91/.99 explicitly say "otherwise worked" in the
        # national branch. Other lines can include unworked or mixed goods.
        exact = code[:6] in ("710391", "710399")
        return (
            [_choice("CTSH", condition="worked"), dict(value, condition="worked")],
            [
                f"Worked stones only. CTSH or {QVC}. Confirm degree of working",
                f"الأحجار المشغولة فقط. تغيير البند الفرعي CTSH أو {QVC_AR}. أكد درجة التشغيل",
            ],
            None if exact else "worked_scope",
        )
    if kind == "clad":
        return (
            [_choice(operation="manufacture_from_unwrought_clad", condition="semi_manufactured")],
            [
                "For semi-manufactured clad metal, manufacture from unwrought clad metal. Confirm form first",
                "للمعدن المكسو نصف المصنّع يلزم التصنيع من معدن مكسو غير مشغول. أكد الشكل أولاً",
            ],
            "clad_scope",
        )
    if kind == "metal":
        headings = ["7106", "7108", "7110"]
        raw = [_choice("CTH", except_from=headings, condition="unwrought")]
        raw.extend(
            _choice(operation=v, condition="unwrought")
            for v in ("separation", "fusion_or_alloying", "purification")
        )
        semi = _choice(
            operation="manufacture_from_unwrought_precious_metals", condition="semi_manufactured_or_powder"
        )
        unworked = code[:6] in ("710691", "710812")
        worked = code[:6] in ("710610", "710692", "710811", "710813")
        choices = raw if unworked else [semi] if worked else [*raw, semi]
        caption = [
            "Unwrought metal requires CTH excluding inputs from 7106, 7108 and 7110, or specified separation, fusion, alloying or purification. Semi-manufactures and powder must be made from unwrought precious metal",
            "للمعدن غير المشغول يلزم تغيير البند مع استثناء المدخلات من 7106 و7108 و7110، أو الفصل أو الصهر أو السبك أو التنقية وفق النص. يُشترط صنع نصف المصنّع والمسحوق من معدن ثمين غير مشغول",
        ]
        return choices, caption, "precious_process"
    shift = {"general": "CTH", "textile": "CC", "mixture": "CTSH", "alloy": "CTSH"}[kind]
    phrase, arabic = {
        "CC": ("chapter", "الفصل"),
        "CTH": ("heading", "البند"),
        "CTSH": ("subheading", "البند الفرعي"),
    }[shift]
    return (
        [_choice(shift), value],
        [
            f"Change of {phrase} ({shift}) for non-originating materials, or {QVC}",
            f"تغيير {arabic} ({shift}) للمدخلات غير ذات المنشأ أو {QVC_AR}",
        ],
        None,
    )


def _origin(code):
    selector, p, kind = SPECIAL.get(code[:6], SPECIAL.get(code[:4], ("Article 3.4", 18, "general")))
    key = "ex " + selector if kind in ("stone", "clad") else selector
    routes, summary, issue = _rule(code, kind)
    # No standalone test from an accompanying process, a product-specific
    # exception or a not-yet-confirmed relationship between parts and goods.
    single = [r for r in routes if not (r["process"] or r["condition"] or r["except_from"] or issue)]
    shift = next((r["ctc"] for r in single if r["ctc"]), None)
    qvc = next((r for r in single if r["exw"]), {})
    parts = kind == "parts"
    if kind == "stone" and not issue:
        shift = "CTSH"
        qvc = routes[1]
    traced = kind.startswith("wo") or kind == "tea"
    refs = [
        _source(
            "cepa", p, f"Annex 3A · {key}" if kind != "general" else "Article 3.4 · general heading rule"
        ),
        _source("cepa", 19, "Article 3.4 · priority of product rules and QVC"),
        _source("cepa", 35, "Annex 3A · HS 2022, alternatives and scope"),
        _source("cepa", 36, "Annex 3A · EXW and FOB thresholds"),
        _source("cepa", 20, "Articles 3.6–3.8 · accumulation, tolerance and processing"),
        _source("cepa", 21, "Article 3.8 · insufficient working, including simple assembly or mixing"),
        _source("cepa", 22, "Articles 3.10–3.11 · accessories and retail packaging"),
        _source("cepa", 23, "Articles 3.12–3.14 · shipment packing, fungible materials and territory"),
        _source("cepa", 24, "Article 3.14(4)–(8) · conditions on outward processing"),
        _source("cepa", 25, "Articles 3.14(9)–3.16 · outward processing arrangements and transit"),
    ]
    if kind.startswith("wo"):
        refs.append(_source("cepa", 18, "Article 3.3 · wholly obtained goods"))
    if kind == "metal":
        refs.append(_source("cepa", 39, "Annex 3A · precious metal processes continued"))
    return dict(
        key=key,
        page=p,
        kind=kind,
        issue=issue,
        specific=kind != "general",
        structured=issue is None,
        alternatives=routes,
        summary=summary,
        rule=summary[0],
        rule_ar=summary[1],
        trace_required=traced,
        ctc=shift,
        exw=qvc.get("exw"),
        fob=qvc.get("fob"),
        shift_options={"same_heading": "CTSH", "otherwise": "CTH"} if parts else None,
        combined_if_same_heading={"EXW": 25, "FOB": 30} if parts else None,
        shift_option_tolerance=20 if parts else None,
        combined=None,
        tolerance=20 if shift else None,
        tolerance_basis="EXW" if shift or parts else None,
        wholly_obtained_chapters=routes[0]["wholly_obtained_chapters"],
        valuation_basis="import_customs_value",
        valuation=[
            "Use FOB including transport to final departure or the manufacturer’s EXW price net of refundable internal taxes. Value non-originating inputs at import including freight and insurance. If unknown use the earliest ascertainable local price. Exclude delivery and packing from the supplier to the producer for local purchases.",
            "استخدم FOB شاملاً النقل إلى نقطة المغادرة النهائية أو سعر المصنع EXW بعد خصم الضرائب الداخلية القابلة للرد. قيّم المدخلات غير ذات المنشأ عند الاستيراد مع الشحن والتأمين، وعند التعذر استخدم أول سعر محلي يمكن إثباته. استبعد نقل المشتريات المحلية وتغليفها من المورد إلى المنتج.",
        ],
        tolerance_note=[
            "Only a classification change can use the 20% EXW tolerance. Include the full value of failing inputs in any QVC test.",
            "تقتصر سماحية 20% من سعر المصنع على تغيير التصنيف. أدرج القيمة الكاملة للمدخلات التي لم تحقق التغيير في أي اختبار QVC.",
        ]
        if shift or parts
        else None,
        assumptions=[
            "This screen assumes production in the exporting Party. Simple packaging, mixing or assembly alone cannot confer origin. Verify any accumulation with the other Party.",
            "يفترض الفحص الإنتاج في الطرف المصدّر. لا تكفي التعبئة أو الخلط أو التجميع البسيط لاكتساب المنشأ. تحقق من أي تراكم مع الطرف الآخر.",
        ],
        exceptions=[
            [
                "Count retail packaging and standard accessories by origin in QVC. Before omitting them from a tariff change, verify joint classification and the Article 3.10 accessory limits on invoicing, quantity and value. Ignore transport packing.",
                "تدخل عبوات البيع بالتجزئة واللوازم المعتادة في QVC حسب المنشأ. قبل استبعادها من تغيير التصنيف، تحقق من تصنيفها مع السلعة ومن شروط المادة 3.10 الخاصة بفوترة اللوازم وكميتها وقيمتها. تُستبعد تعبئة النقل.",
            ],
            [
                "Outward processing requires separate Article 3.14 review. Outside value added is capped at 15% EXW, the exporting Party must meet any QVC requirement, and Article 3.7 tolerance does not cover the materials in Article 3.14(4)(a).",
                "تستلزم المعالجة الخارجية مراجعة مستقلة للمادة 3.14. الحد الأقصى للقيمة المضافة خارجياً 15% من EXW، ويلزم تحقيق شرط QVC داخل الطرف المصدّر، ولا تشمل سماحية المادة 3.7 المواد المذكورة في المادة 3.14(4)(أ).",
            ],
        ],
        outward_processing=dict(
            article="3.14",
            maximum_added_value_exw_pct=15,
            tolerance_on_exported_materials=False,
            separate_review=True,
        ),
        sources=refs,
        shipment_verified=False,
    )


def _treaty(a):
    if not a:
        return None
    page, i, text, raw, cat, parents = a
    return dict(
        category=cat,
        base_raw=raw,
        base_pct=int(raw) if PCT.fullmatch(raw) else None,
        reference_date="2024-01-01",
        scheduled_pct=0 if cat == "E(0)" else None,
        row=i,
        label_az=text,
        parents=deepcopy(parents),
        exclusion=cat == "EX",
        printed=True,
        source=_source("annex", page, f"Annex 2A-b · Azerbaijan 2024 · grid row {i}"),
        evidence=_source("annex", 3, "Annex 2A · Section C · E(0) and EX"),
    )


def _national(code, b):
    if not b:
        return None
    t, i, text, unit, raw, notes, parents = b
    where = f"Decision 500 · {code} · table {t}, row {i}"
    if code in EARLY:
        where = f"Decision 500 · {code} · former wording in endnote {notes[0]}"
    return dict(
        table=t,
        row=i,
        label_az=text,
        unit=None if unit in ("", "–", "-") else unit,
        raw=raw or None,
        notes=list(notes),
        parents=deepcopy(parents),
        source=_source("tariff", title=where),
    )


def _treatment(raw, when):
    """Interpret only signed-off ad valorem forms. Never take the first
    number of a compound, specific, minimum or quantitative concession.
    """
    if PCT.fullmatch(raw):
        return int(raw), "ad_valorem", None
    if m := re.fullmatch(r"(0|5|15) \([^()]*\*\)", raw):
        # The notes after the ten affected tables explicitly mark exports.
        return int(m[1]), "export_annotation", None
    if m := re.fullmatch(
        r"(0|5|15) \(Pakistan İslam Respublikasından həmin ölkə mənşəli malların idxalı üçün 31\.12\.2027-ci il tarixinədək 0%\)",
        raw,
    ):
        return int(m[1]), "other_origin", None
    if "min ton" in raw:
        return None, "quota", None
    if m := re.fullmatch(r"(0|5|15|1 kq 1 ABŞ dolları|1 əd\. 10 ABŞ dolları) \((.+)\)", raw):
        base, clause = m.groups()
        term = None
        if z := re.fullmatch(
            r"(\d{2}\.\d{2}\.\d{4})-(?:cı|ci|cu|cü) il tarix(?:in)?ədək (?:– )?(0|5|15)%", clause
        ):
            term, pct = z.groups()
        elif z := re.fullmatch(
            r"(0|5|15)% ?-(\d{2}\.\d{2}\.\d{4})-(?:cı|ci|cu|cü) il tarix(?:in)?ədək", clause
        ):
            pct, term = z.groups()
        if term:
            d, m, y = map(int, term.split("."))
            until = date(y, m, d)
            if when <= until:
                return int(pct), "temporary", until.isoformat()
            if PCT.fullmatch(base):
                return int(base), "expired_annotation", until.isoformat()
    if "ABŞ" in raw:
        return None, ("minimum" if "lakin" in raw else "specific"), None
    return None, "unreadable", None


def _decisions(code):
    linked = []
    for n, keys in CHANGED.items():
        if n != "127_children" and code in keys:
            linked.append(n)
    if code in NEW:
        linked.append("127")
    return sorted(linked, key=int)


def _law(code, native, when):
    if not native or not FIRST <= when <= LAST:
        return None
    start, end = FIRST.isoformat(), LAST.isoformat()
    current = native["raw"] or ""
    term = current
    source = deepcopy(native["source"])
    if code in EARLY:
        end = "2026-04-30"
    if code in NEW:
        start = OILS.isoformat()
    if code in CHANGED["381"] and code.startswith("590310"):
        if when < FABRIC:
            term = {"5903101000": "5", "5903109000": "0"}[code]
            end = "2026-12-12"
        else:
            start = FABRIC.isoformat()
        source = _source("law381", title="Decision 381 · §1.3 and §2 · coated fabric")
    pct, kind, limit = _treatment(term, when)
    # National terms carrying quantity, units or minima stay unpriced.
    # Older configurations are never inferred from replacement prose.
    if (
        code in CHANGED["282"]
        and when < date(2026, 12, 8)
        or code in CHANGED["216"]
        and when < date(2026, 7, 18)
        or code in CHANGED["119"]
        and when < OILS
        or code[:6] in {"240412", "240419"}
    ):
        pct, kind = None, "edition_review"
    if code in CHANGED["282"] and kind != "edition_review":
        start = "2026-12-08"
    if code in CHANGED["216"] and kind != "edition_review":
        start = "2026-07-18"
    if code in CHANGED["119"] and kind != "edition_review":
        start = OILS.isoformat()
    future = REG["future"].get(code)
    return dict(
        start=start,
        through=end,
        general_pct=pct,
        kind=kind,
        condition=kind if pct is None else None,
        raw=term or None,
        printed=current or None,
        annotation_end=limit,
        source=source,
        export_annotation=kind == "export_annotation",
        changes=_decisions(code),
        future=dict(decision=future[0], effective=future[1]) if future else None,
        exemptions_checked=False,
        remedies_checked=False,
        final_assessment=False,
    )


def _verdict(code, when, controls, treaty, statute, psr):
    if when < FIRST:
        return "before_entry", "before_entry"
    if when > LAST:
        return "period_review", "period_review"
    if "before_split" in controls:
        return "classification", "before_split"
    if "not_in_edition" in controls:
        return "withdrawn", "not_in_edition"
    if "no_annex_link" in controls:
        return "normal_only", "no_annex_link"
    if treaty["exclusion"]:
        return "excluded", "exclusion"
    if controls:
        return "source_warning", controls[0]
    if psr["trace_required"]:
        return "conditions", ("blending" if code[:6] == "090230" else "trace_inputs")
    if psr["issue"]:
        return "rule_review", psr["issue"]
    if statute["general_pct"] is None:
        problem = statute["condition"]
        if problem == "quota":
            return "quota", "quota"
        if problem in ("specific", "minimum"):
            return "rate_only", problem
        return "conditions", problem
    return "comparison", None


def _proof():
    return dict(
        language="English",
        validity_years=1,
        retention_years_minimum=3,
        competent_authority=True,
        automatic_exchange_assumed=False,
        summary=[
            "Use a competent authority’s English proof valid one year from issue. Check paper requirements or the agreed electronic exchange. Keep evidence for at least three years from issue for producers and exporters, and from import for importers. Longer domestic periods can apply.",
            "استخدم إثباتاً باللغة الإنجليزية صادراً من سلطة مختصة وصالحاً سنة من الإصدار. تحقق من متطلبات الورق أو التبادل الإلكتروني المتفق عليه. يحتفظ المنتج والمصدّر بالأدلة ثلاث سنوات على الأقل من الإصدار، والمستورد من الاستيراد. قد يفرض القانون المحلي مدة أطول.",
        ],
        sources=[
            _source("cepa", 26, "Arts. 3.17–3.19 · invoice and proof"),
            _source("cepa", 27, "Art. 3.20 · electronic exchange"),
            _source("cepa", 32, "Art. 3.29 · records"),
            _source("cepa", 40, "Annex 3B · certificate fields"),
        ],
    )


def _references(code, treaty, native, psr, proof):
    result = []
    if treaty:
        result.extend(
            [
                treaty["source"],
                treaty["evidence"],
                _source("annex", 1, "General notes · 2024 reference"),
                _source("annex", 2, "Section C · XİF MN 2024 and HS 2022"),
            ]
        )
    if native:
        result.append(native["source"])
    for n in _decisions(code):
        result.append(_source("law" + n))
    result.extend(
        [
            _source(
                "basic", title="Customs Tariff Law · Arts. 3–6, 19–20 · duty type, preferences and exemptions"
            ),
            _source("entry"),
            _source("cepa", 9, "Arts. 2.4–2.6 · lower applied MFN and classification"),
            _source("cepa", 10, "Arts. 2.6–2.9 · tariff splits, restrictions and valuation"),
            *psr["sources"],
            _source("cepa", 16, "Article 3.1 · origin definitions"),
            *proof["sources"],
            _source("cepa", 30, "Art. 3.28 · verification"),
            _source("cepa", 51, "Art. 5.3 · safeguard conditions"),
            _source("cepa", 221, "Art. 18.5 · entry into force"),
            _source("cepa", 222, "Signature clause · English prevails on divergence"),
        ]
    )
    return result


def detail(code, when):
    if not isinstance(code, str) or not COUNTRY_CODE.fullmatch(code):
        return None
    row = _book().get(code)
    if not row:
        return None
    b, flags = _current(code, row, when)
    treaty = _treaty(row[1])
    native = _national(code, b)
    statute = _law(code, native, when)
    psr = _origin(code)
    # The signed English tea PSR supplies the missing end of this caption.
    # Scope and evidence of production are still required before any claim.
    tea = code == "0902300000" and flags == ["truncated"]
    blockers = [] if tea else flags
    status, issue = _verdict(code, when, blockers, treaty, statute, psr)
    in_scope = FIRST <= when <= LAST
    cross = bool(in_scope and treaty and native and not blockers)
    pair = None
    if status == "comparison":
        pair = dict(
            normal=statute["general_pct"],
            preference=0,
            on=when.isoformat(),
            edition=statute["start"],
            through=statute["through"],
            normal_source=deepcopy(statute["source"]),
            preference_source=deepcopy(treaty["source"]),
        )
    period = "E(0) · from entry" if treaty and treaty["category"] == "E(0)" and when >= FIRST else None
    proof = _proof()
    split = next((k for k in EARLY if code == k or code in NEW and k[:-1] == code[:-1]), None)
    return dict(
        code=code,
        on=when.isoformat(),
        label=_caption(b or row[2] or row[1]),
        status=status,
        issue=issue,
        controls=list(flags),
        individually_checked=code in MANUAL,
        category=treaty["category"] if treaty else None,
        period=period,
        edition=statute["start"] if statute else None,
        edition_sha256=PINS["az-checked.json.gz"],
        date_in_scope=in_scope,
        cross_checked=cross,
        base_pct=treaty["base_pct"] if treaty else None,
        general_pct=statute["general_pct"] if statute else None,
        preference_pct=0 if status in ("comparison", "rate_only", "rule_review") else None,
        structured=cross and psr["structured"],
        origin_trial=status in ("comparison", "rate_only")
        and cross
        and psr["structured"]
        and not psr["trace_required"],
        trace_required=issue in ("trace_inputs", "blending"),
        scope_confirmation=tea,
        split=dict(
            previous=split,
            effective=OILS.isoformat(),
            successors=sorted(k for k in NEW if k[:-1] == split[:-1]),
            authority=_source("law127"),
            automatic_link=False,
        )
        if split
        else None,
        treaty=treaty,
        national=native,
        statutory=statute,
        psr=psr,
        pair=pair,
        proof=proof,
        sources=_references(code, treaty, native, psr, proof),
        declaration_selected=False,
    )


def stage(terms):
    pair = terms["pair"]
    if pair:
        return terms["status"], Decimal(pair["normal"]), Decimal(pair["preference"]), terms["period"]
    if terms["status"] in ("rate_only", "rule_review"):
        return terms["status"], None, Decimal("0"), terms["period"]
    return terms["status"], None, None, None


def check(terms):
    if not terms["cross_checked"]:
        return None
    t = terms["treaty"]
    rule = terms["psr"]
    native = terms["national"]
    return dict(
        label=terms["label"],
        rule_verified=rule["structured"],
        staging_verified=True,
        method="Annex 2A-b, Azerbaijan Cabinet Decision 500 and signed English origin rules",
        edition=data.version("AZ"),
        code=terms["code"],
        stage_note=f"Annex 2A-b p. {t['source']['page']} · {t['category']}. {native['source']['title']}.",
        rule_note=f"HS 2022 · {rule['key']} · p. {rule['page']}. {rule['rule']}.",
    )


def illustration(terms, value):
    pair = terms["pair"]
    if terms["status"] != "comparison" or not pair:
        return None
    return rates.comparison(value, Decimal(pair["normal"]), Decimal(pair["preference"]))


ADVICE = {
    "before_entry": (
        "The agreement entered into force on 15 April 2026. Check the earlier duty separately.",
        "دخلت الاتفاقية حيز النفاذ في 15 أبريل 2026. تحقق من الرسم السابق بصورة مستقلة.",
    ),
    "period_review": (
        "The last national tariff check was 29 December 2026. Verify later amendments before quoting.",
        "آخر مراجعة للتعرفة الوطنية في 29 ديسمبر 2026. راجع التعديلات اللاحقة قبل التسعير.",
    ),
    "before_split": (
        "This oil code starts on 1 May 2026. Check the earlier item and packing in Decision 127.",
        "يبدأ هذا الرمز للزيوت في 1 مايو 2026. تحقق من البند السابق والتعبئة في القرار 127.",
    ),
    "not_in_edition": (
        "This annex code is absent in the checked national edition. Verify its successor and concession with the importer.",
        "لا يظهر رمز الملحق في الإصدار الوطني المراجع. أكد الرمز اللاحق ومعاملته مع المستورد.",
    ),
    "no_annex_link": (
        "National line only. Confirm the schedule counterpart and the treatment of the split under Article 2.6.",
        "بند وطني فقط. أكّد البند المقابل في الملحق ومعاملة التقسيم وفق المادة 2.6.",
    ),
    "exclusion": (
        "EX excludes the line from tariff commitments. Confirm the applicable ordinary duty separately.",
        "يستثني الرمز EX هذا البند من الالتزامات الجمركية. تحقق من الرسم العادي المنطبق بصورة مستقلة.",
    ),
    "truncated": (
        "The tariff annex cuts this description short. Obtain the full product scope and confirm the national suffix.",
        "وصف البند مبتور في ملحق التعرفة. احصل على النطاق الكامل للسلعة وأكّد اللاحقة الوطنية.",
    ),
    "residual": (
        "A preceding sibling differs or is incomplete. Resolve that description before applying the residual line.",
        "يختلف وصف بند سابق من المستوى نفسه أو ينقصه نص. أكمل التحقق قبل استخدام بند «غيرها».",
    ),
    "parent_scope": (
        "The parent descriptions differ. Confirm heading notes and the national scope before applying this suffix.",
        "تختلف أوصاف البنود الرئيسية. أكد الملاحظات والنطاق الوطني قبل اعتماد هذه اللاحقة.",
    ),
    "description": (
        "The same digits carry different descriptions. Confirm the goods and version with customs.",
        "تختلف الأوصاف للرمز نفسه. أكد السلعة والإصدار مع الجمارك.",
    ),
    "structure": (
        "The indentation or parent codes do not align. Ask the importer to verify the complete legal hierarchy.",
        "يوجد تعارض في مستويات البنود أو رموزها الرئيسية. اطلب من المستورد التحقق من التسلسل القانوني الكامل.",
    ),
    "base_conflict": (
        "The reference figure differs from the national text. Resolve the change and its effective date.",
        "يختلف الرقم المرجعي عن النص الوطني. تحقق من التغيير وتاريخ نفاذه.",
    ),
    "annex_star": (
        "Verify the starred clinker line and the temporary treatment through 2030, including colour and unit.",
        "راجع إشارة النجمة لبند الكلنكر والمعاملة المؤقتة حتى 2030 مع اللون ووحدة القياس.",
    ),
    "blending": (
        "Document qualifying blending and the QVC threshold together. Keep batch, process and valuation records.",
        "أثبت تحقق المزج المؤهل وحد القيمة المؤهلة معاً. احتفظ بسجلات الدفعات والعملية والتقييم.",
    ),
    "trace_inputs": (
        "Trace the required materials and lots to wholly obtained evidence before comparing duty.",
        "تتبّع المواد والدفعات المطلوبة إلى إثبات الحصول الكامل قبل مقارنة الرسوم.",
    ),
    "specific": (
        "The ordinary charge uses a unit. Verify quantity, measurement and currency before comparing.",
        "الرسم العادي مرتبط بوحدة. أكّد الكمية والقياس والعملة قبل المقارنة.",
    ),
    "minimum": (
        "Check the percentage and the per-unit floor with actual quantity and currency. No ordinary percentage alone applies.",
        "تحقق من النسبة والحد الأدنى للوحدة بالكمية والعملة الفعليتين. لا تنطبق النسبة المئوية وحدها.",
    ),
    "quota": (
        "A fuel quantity limit needs allocation evidence. Confirm the applicable tranche separately.",
        "يلزم إثبات تخصيص حصة الوقود. تحقق من الشريحة المنطبقة على حدة.",
    ),
    "edition_review": (
        "Check the applicable edition, import restrictions and date with the importer before relying on the printed term.",
        "راجع الإصدار المنطبق وقيود الاستيراد والتاريخ مع المستورد قبل اعتماد النص المطبوع.",
    ),
    "unreadable": (
        "A rate cell is empty or unresolved. Confirm the statutory charge with customs.",
        "خانة الرسم فارغة أو تحتاج تحقّقاً. أكد الرسم القانوني مع الجمارك.",
    ),
}


def guidance(terms):
    issue = terms["issue"]
    statute = terms["statutory"] or {}
    kind = statute.get("kind")
    msg = list(ADVICE.get(issue) or terms["psr"]["summary"])
    if not issue:
        msg = [
            "Conditional E(0). Confirm classification and sufficient production, then check proof, exemptions, safeguards and other charges.",
            "الإعفاء E(0) مشروط. أكّد التصنيف وكفاية الإنتاج ثم تحقق من الإثبات والإعفاءات وتدابير الوقاية والرسوم الأخرى.",
        ]
    if issue in ("trace_inputs", "blending"):
        msg = [summary + ". " + line for summary, line in zip(terms["psr"]["summary"], msg)]
    if issue == "exclusion" and terms["controls"]:
        msg = [line + " " + scope for line, scope in zip(msg, ADVICE[terms["controls"][0]])]
    if terms["date_in_scope"] and issue in (None, "exclusion"):
        note = {
            "export_annotation": [
                "Starred amounts in the national row apply to exports.",
                "المبالغ ذات النجمة في البند الوطني تخص الصادرات.",
            ],
            "other_origin": [
                "The rice waiver is specific to Pakistani origin.",
                "إعفاء الأرز يخص المنشأ الباكستاني.",
            ],
            "temporary": [
                f"Temporary national term to {statute.get('annotation_end')}. Recheck before shipment.",
                f"المعاملة الوطنية مؤقتة حتى {statute.get('annotation_end')}. راجعها قبل الشحن.",
            ],
        }.get(kind)
        if note:
            msg = [line + " " + extra for line, extra in zip(msg, note)]
    if (future := REG["future"].get(terms["code"])) and terms["on"] >= FIRST.isoformat():
        msg[0] += f" Check Decision {future[0]} effective {future[1]} for this line."
        msg[1] += f" راجع القرار {future[0]} النافذ في {future[1]} لهذا البند."
    return msg


@lru_cache(maxsize=1)
def _counts():
    states = Counter()
    rules = Counter()
    flags = Counter()
    ordinary = Counter()
    zero = 0
    for k, (_, a, b, issues) in _book().items():
        terms = detail(k, LAST)
        flags.update(issues)
        states[terms["status"]] += 1
        if b:
            rules[terms["psr"]["kind"]] += 1
            ordinary[terms["statutory"]["kind"]] += 1
        if terms["pair"] and terms["pair"]["normal"] == 0:
            zero += 1
    return dict(
        as_of=LAST.isoformat(),
        entry=FIRST.isoformat(),
        items=len(_book()),
        national=sum(ordinary.values()),
        treaty=10573,
        shared_codes=10458,
        agreement_exclusions=1081,
        immediate=9492,
        specific_bases=776,
        original_controls=len(MANUAL),
        comparisons=states["comparison"],
        zero_difference=zero,
        statuses=dict(states),
        rules=dict(rules),
        issues=dict(flags),
        ordinary=dict(ordinary),
        future_notices=len(REG["future"]),
    )


def coverage():
    return deepcopy(_counts())
