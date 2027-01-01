"""UAE → Kazakhstan. Keep EAEU duty and the conditional WTO route distinct.

The original English EPA commitments are preserved for planning. Use the
implementing EEC list for the concession and only the published tariff
edition for a basic-duty comparison. Never infer an importer's election.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

ENTRY = date(2026, 10, 6)
KZ_START = date(2026, 11, 1)
CABLE = date(2026, 12, 27)
LAST = date(2026, 12, 29)
OLD = "8544700000"
NEW = ("8544700001", "8544700009")
TREATY = "EAEU.pdf"
BOARD = "EAEU-113.pdf"
WTO = "KZ-59-nov.pdf"
PINS = {
    "eaeu-checked.json.gz": "68ece0c832a514d8dc168559d5b3d29a1d99f7aaa87058d081e47173690e510d",
    "eaeu-sources.json": "9cfe715b6c61060cbb910944aa445e4b31695355a0720ce17a4b1de5084fc967",
}
REGISTER = data.checked("eaeu-sources.json", PINS["eaeu-sources.json"])
MANUAL = {k: v for (k, p), v in data.CHECKS["EAEU"].items()}
CODE = re.compile(r"[0-9]{10}")


def references():
    return deepcopy(list(REGISTER.values()))


def _link(file, page=None, title=None):
    row = REGISTER[file]
    if page and not (row["pages"] and 1 <= page <= row["pages"][-1]):
        raise RuntimeError("Invalid EAEU source locator")
    return dict(
        title=title or row["title"],
        page=page,
        sha256=row["sha256"],
        url=row["url"] + (f"#page={page}" if page else ""),
    )


@lru_cache(maxsize=1)
def _book():
    if (
        data.partner_pins("EAEU") != PINS
        or REGISTER[TREATY]["sha256"] != data.SOURCES["EAEU"]["sources"][0]["sha256"]
        or data.MANIFEST["markets"]["EAEU"]["sha256"]
        != "94ba5e6c9ff84c8d638b68da1ffe589eb5155e679e6cf692343c6c4e3cad6406"
    ):
        raise RuntimeError("Wrong Kazakhstan evidence release")
    b = data.checked("eaeu-checked.json.gz", PINS["eaeu-checked.json.gz"])
    items = b["items"]
    if (
        b["direction"] != "AE-EAEU-KZ"
        or b["entry"] != ENTRY.isoformat()
        or b["on"] != LAST.isoformat()
        or len(items) != 13367
        or len(b["chapters"]) != 96
        or len(b["rules"]) != 32
        or len(b["quotas"]) != 13
        or sum(bool(v["cet"]) for v in items.values()) != 13295
        or sum(bool(v["wto"]) for v in items.values()) != 3876
        or not MANUAL.keys() <= items.keys()
        or sum(bool(v["board"]) for v in items.values()) != 7922
    ):
        raise RuntimeError("Wrong EAEU edition or direction")
    return b


@lru_cache(maxsize=2)
def _keys(current):
    return tuple(
        sorted(
            k
            for k, v in _book()["items"].items()
            if (v["cet"] or k == OLD) and (k != OLD if current else k not in NEW)
        )
    )


def matches(prefix, on, limit=8):
    if not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,10}", prefix) or not KZ_START <= on <= LAST:
        return [], 0
    arr = _keys(on >= CABLE)
    first = bisect_left(arr, prefix)
    last = bisect_left(arr, prefix + ":")
    return list(arr[first : min(last, first + max(0, limit))]), last - first


def _short(s, n=142):
    raw = s.replace("\u200b", "").lstrip("–- ")
    return raw[:n].rstrip() + "…" if len(raw) > n else raw


def label(code):
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return None
    if code in MANUAL:
        return MANUAL[code]["label"]
    if not (row := _book()["items"].get(code)):
        return None
    if row["signed"]:
        return " / ".join(_short(x["label"]) for x in row["signed"])
    return _short(row["cet"]["label"])


def _pct(term):
    if not isinstance(term, str) or not re.fullmatch(r"\d+(?:[.,]\d+)?", term):
        return None
    return float(term.replace(",", "."))


def _period(on):
    if on < ENTRY:
        return None
    return min(on.year - 2026, 7)


def _signed(rows):
    return [dict(v, source=_link(TREATY, v["page"], f"Annex 2C · row {v['row']}")) for v in (rows or [])]


def _board(row, index):
    if not row:
        return dict(
            default=True,
            source=_link(BOARD, 2, "Decision 113 · paragraph 2 · unlisted goods"),
            selected=None if index is None else "0",
            periods=[],
        )
    return dict(
        row,
        default=False,
        source=_link(BOARD, row["page"]),
        selected=None if index is None else row["periods"][index],
    )


EVIDENCE = {
    1: (
        "Factory test certificate for the specified technical conditions",
        "شهادة اختبار المصنع للمواصفات الفنية المحددة",
    ),
    2: (
        "Equipment passport recording the required working conditions",
        "جواز المعدات المتضمن ظروف التشغيل المطلوبة",
    ),
    3: ("Transport authority confirmation of intended use", "تأكيد جهة النقل للاستخدام المقصود"),
    4: ("Health authority confirmation of intended use", "تأكيد جهة الصحة للاستخدام المقصود"),
    5: (
        "Check the industry authority certification of intended use",
        "تحقق من إقرار جهة الصناعة بالاستخدام المقصود",
    ),
    6: ("Veterinary or plant protection authorisation", "موافقة الجهة البيطرية أو جهة وقاية النباتات"),
    7: ("Document the emissions class in the vehicle approval", "توثيق فئة الانبعاثات في اعتماد المركبة"),
    8: ("Energy authority confirmation and specified field", "تأكيد جهة الطاقة والحقل المحدد"),
    9: (
        "Check the named energy project and authority confirmation",
        "تحقق من مشروع الطاقة المحدد وموافقة الجهة",
    ),
    10: (
        "Check the Russian project condition before using this item",
        "تحقق من شرط المشروع الروسي قبل استخدام هذا البند",
    ),
    11: ("Factory test report for the technical parameters", "تقرير اختبار المصنع للمواصفات الفنية"),
    12: (
        "High-quality beef classification and competent authority evidence",
        "تصنيف لحوم البقر عالية الجودة وإثبات الجهة المختصة",
    ),
    13: ("Check the required EAEU permit", "تحقق من التصريح المطلوب وفق قواعد الاتحاد"),
    14: ("Defence authority confirmation of intended use", "تأكيد جهة الدفاع للاستخدام المقصود"),
}


def _cet(code, raw, on):
    if not raw or (code in NEW and on < CABLE):
        return None, [], []
    b = _book()
    path = [b["headings"][str(i)] for i in raw["parents"]]
    codes = list(dict.fromkeys(m for v in [*path, raw] for m in v["markers"]))
    conditions = [
        dict(
            number=i,
            summary=EVIDENCE[i],
            source=_link(
                "EAEU-code-notes.pdf", b["classification_notes"][str(i)], f"Classification note {i}"
            ),
        )
        for i in codes
    ]
    key = b["chapters"][code[:2]]
    trail = [dict(key=v["code"] or "–", label=v["label"], source=_link(key, v["page"])) for v in path]
    note = None
    rate = raw["rate"]
    if mark := raw["note"]:
        info = b["notes"][str(mark)]
        note = dict(
            info,
            number=mark,
            applied=False,
            source=_link("EAEU-CET-2026-notes.pdf", info["page"], f"Common Customs Tariff · {mark}C"),
        )
        if info.get("record"):
            note["record_source"] = _link(info["record"])
        if info["scope"] == "temporary" and KZ_START <= on <= LAST:
            rate = info["temporary_term"]
            note["applied"] = True
    active = KZ_START <= on <= LAST
    return (
        dict(
            label=raw["label"],
            unit=raw["unit"],
            changed=raw["changed"],
            printed=raw["rate"],
            effective=rate if active else None,
            general_pct=_pct(rate) if active else None,
            source=_link(key, raw["page"]),
            note=note,
            active=active,
        ),
        trail,
        conditions,
    )


def _wto(code, row, on):
    if not row:
        return None
    delta = _book()["dates"].get(str(row["note"]))
    selected = KZ_START <= on <= LAST
    if delta:
        # The date in a proviso may mark a return to the common tariff.
        selected = selected and ((delta["route"] == "wto") == (on.isoformat() >= delta["when"]))
    refs = [
        _link(WTO, row["page"]),
        _link("KZ-circulation.pdf", None, "Article 3 · conditional release and circulation"),
        _link("KZ-wto-note"),
        _link(BOARD, 813, "Decision 113 · Kazakhstan proviso"),
    ]
    if delta:
        refs.append(_link(WTO, delta["page"], f"Decision 59 · footnote {row['note']}"))
    return dict(
        code=code,
        printed=row["rate"],
        date_change=delta,
        note=row["note"],
        date_in_scope=selected,
        alternative_pct=_pct(row["rate"]) if selected else None,
        conditions_verified=False,
        circulation_checked=False,
        label=row["label"],
        sources=refs,
    )


def _pool(q):
    if not q:
        return None
    pos, page, index = q
    batch = _book()["quotas"][pos]
    refs = [
        _link(TREATY, page, f"Annex 2A · quota list · row {index}"),
        _link(TREATY, batch["page"], "Annex 2A · annual pool and bound rates"),
        _link(BOARD, 813, "Decision 113 · ** · import licence"),
        _link("EAEU-96.pdf", 3, "Decision 96 · declaration codes"),
        _link("EAEU-96.pdf", 4, "Decision 96 · declaration codes continued"),
        _link("EAEU-122.pdf", 2, "Decision 122 · licence classifier 35"),
        _link("EAEU-draft3713"),
        _link("EAEU-draft3713.pdf", 1),
    ]
    return dict(
        pool=batch["codes"][0],
        tonnes=batch["annual"],
        codes=batch["codes"],
        in_quota_pct=0,
        over_quota="MFN",
        allocation_verified=False,
        balance=None,
        licence_verified=False,
        sources=refs,
    )


def _rules(code, ids):
    selected = [_book()["rules"][i] for i in ids]
    refs = [
        _link(TREATY, 458, "Art. 3.5 · sufficient working"),
        _link(TREATY, 459, "Arts. 3.5–3.8 · valuation and tolerance"),
        _link(TREATY, 460, "Arts. 3.8–3.9 · tolerance and minimal operations"),
    ]
    for v in selected:
        refs.append(_link(TREATY, v["page"], f"Annex 3A · {v['key']}"))
        if v.get("through"):
            refs.append(_link(TREATY, v["through"], "Annex 3A · continuation"))
    if selected:
        refs.extend(
            [
                _link(TREATY, 478, "Annex 3A · scope"),
                _link(TREATY, 479, "Annex 3A · alternatives and exceptions"),
            ]
        )
    exceptions = []
    if any(x["review"] for x in selected):
        exceptions.append(
            (
                "Check for any formal amendment after the two-year review point.",
                "تحقق من التعديلات الرسمية بعد موعد المراجعة في نهاية السنتين.",
            )
        )
    first = selected[0]["first"] if selected else "CTH"
    alt = selected[0]["second"] if selected else "QVC 40%"
    kind = "specific" if selected else "general"
    exw = 40 if first == "QVC 40%" or alt == "QVC 40%" else None
    shift = first if first in ("CTH", "CTSH", "CC") else None
    both = first == "CTSH + QVC 30%"
    trace = code.startswith("01") or first.startswith("CC, except")
    if both:
        shift = "CTSH"
        summary = (
            "CTSH and QVC ≥30% EXW. Both tests are required.",
            "تغيير البند الفرعي CTSH وقيمة مؤهلة 30٪ على الأقل من سعر المصنع. يلزم الشرطان.",
        )
    elif len(selected) > 1 and code.startswith("04"):
        kind = "scope"
        summary = (
            "Labneh uses CTH or QVC ≥40% EXW. Other dairy products here require CC. Confirm the description.",
            "اللبنة تتطلب CTH أو قيمة مؤهلة 40٪ من سعر المصنع. المنتجات الأخرى هنا تتطلب CC. أكّد الوصف.",
        )
    elif len(selected) > 1:
        kind = "scope"
        summary = (
            "Confirm powder, refined bars or another unwrought form. Different origin and re-refining conditions apply.",
            "حدّد إن كان المنتج مسحوقاً أو سبائك مكررة أو شكلاً خاماً آخر. تختلف شروط المنشأ وإعادة التنقية.",
        )
    elif alt.startswith("SO:"):
        kind = "scope"
        summary = (
            "For worked stones, verify CC or the prescribed cutting, grinding or final shaping of unworked stones.",
            "للأحجار المشغولة تحقق من CC أو القطع أو الجلخ أو التشكيل النهائي المحدد للأحجار الخام.",
        )
    elif trace and code.startswith("01"):
        summary = (
            "Establish the animal’s origin and processing history before using the general rule",
            "وثّق منشأ الحيوان وتاريخ تجهيزه قبل تطبيق القاعدة العامة",
        )
    elif trace:
        exclude = ", ".join(re.findall(r"\d+", first))
        summary = (
            f"CC with no non-originating materials from chapter(s) {exclude}"
            + (" or QVC ≥40% EXW" if exw else ""),
            f"CC دون مدخلات غير منشأة من الفصول {exclude}"
            + (" أو قيمة مؤهلة 40٪ من سعر المصنع" if exw else ""),
        )
    else:
        summary = (
            (shift or "") + (" or " if shift and exw else "") + ("QVC ≥40% EXW" if exw else ""),
            (shift or "")
            + (" أو " if shift and exw else "")
            + ("قيمة مؤهلة 40٪ على الأقل من سعر المصنع" if exw else ""),
        )
    return dict(
        key=" / ".join(dict.fromkeys(x["key"] for x in selected)) or "Art. 3.5",
        kind=kind,
        ctc=shift,
        exw=exw,
        combined={"EXW": 30} if both else None,
        tolerance=10 if shift else None,
        structured=not trace and kind != "scope",
        trace_required=trace,
        summary=summary,
        exceptions=exceptions,
        sources=refs,
        candidates=selected,
        valuation=(
            "Use the producer’s ex-works price net of refundable internal taxes. Check imported input customs values and the separate local acquisition rule.",
            "استخدم سعر المصنع بعد استبعاد الضرائب الداخلية القابلة للاسترداد. راجع القيم الجمركية وقواعد الشراء المحلي.",
        ),
        tolerance_note=(
            "Article 3.8 permits 10% EXW for a failed classification change. Keep those inputs in every value test.",
            "تسمح المادة 3.8 بنسبة 10٪ من سعر المصنع للمدخلات غير المتحولة. أبقِ تلك المدخلات في اختبار القيمة.",
        ),
    )


def _decision(code, on, a, cet, board, wto, rules, docs):
    if on < ENTRY:
        return "before_entry", "early"
    if code == OLD:
        return ("rate_only", "historic") if on < CABLE else ("withdrawn", "cable")
    if code in NEW:
        return ("normal_only", "cable") if on >= CABLE else ("unknown", "new")
    if not cet:
        return "withdrawn", "archived"
    if not a:
        return "normal_only", "national"
    if len(a) > 1 or board.get("special"):
        return "conditions", "special"
    if a[0]["category"] == "EX":
        return "excluded", "excluded"
    if a[0]["category"] == "TRQ":
        return "quota", "pool"
    if cet["changed"]:
        return "source_warning", "scope_change"
    if docs:
        return "conditions", "document"
    if rules["kind"] == "scope":
        return "conditions", "scope"
    if rules["trace_required"]:
        return "conditions", "trace"
    if _pct(board["selected"]) is None:
        return "conditions", "mixed"
    if not cet["active"]:
        return "rate_only", "projection"
    normal = cet["general_pct"]
    base = _pct(a[0]["base"])
    if normal is None or base is None:
        return "rate_only", "units"
    if normal < base and _pct(board["selected"]) > 0:
        return "conditions", "margin"
    if wto and wto["date_in_scope"]:
        return "rate_only", "election"
    return "comparison", "dated"


def _evidence(code, v):
    s = v["statutory"]
    board = v["implementation"]
    rows = v["offers"]
    kz = v["wto"]
    refs = []
    if code in {OLD, *NEW}:
        refs.extend(
            [
                _link("150.pdf", 4, "Decision 150 · replacement codes"),
                _link("150.pdf", 3, "Decision 150 · removed code"),
                _link("150.pdf", 5, "Decision 150 · tariff"),
                _link("150.html"),
            ]
        )
    if code.startswith("811292410"):
        refs.extend(
            [_link("board-112.html"), _link(_book()["chapters"]["81"], 6, "CET · October subdivision")]
        )
    if v["pool"]:
        refs.extend(v["pool"]["sources"])
    if v["issue"] == "special":
        refs.extend(
            [
                _link(BOARD, 2, "Decision 113 · paragraph 3"),
                _link(BOARD, 3, "Decision 113 · continued"),
                _link(TREATY, 16, "Annex 2A · subsection B.1 · re-refining"),
            ]
        )
    if kz:
        refs.extend(kz["sources"])
    if s:
        refs.append(s["source"])
        refs.extend(d["source"] for d in v["conditions"])
        if s["changed"]:
            refs.append(_link("opi.pdf", 2, "EAEU · symbols · +"))
        if d := s["note"]:
            refs.append(d["source"])
            if d.get("record_source"):
                refs.append(d["record_source"])
            if d["number"] >= 800:
                refs.extend([_link("EAEU-110.pdf", 5), _link("EAEU-110-home")])
                if d["number"] >= 805 or code == "8428208009":
                    refs.append(_link("131.pdf", 3))
    if v["issue"] in {"dated", "mixed", "projection"}:
        refs.insert(0, board["source"])
    else:
        refs.append(board["source"])
    refs.extend(r["source"] for r in rows)
    refs.extend(
        (
            _link(BOARD, 2, "Decision 113 · CET amount and default treatment"),
            _link("EAEU-113-docket"),
            _link("KZ-mti"),
            _link(TREATY, 15, "Annex 2A · EAEU staging"),
            _link(TREATY, 6, "Art. 2.5 · relative preference"),
        )
    )
    return list({r["url"]: r for r in refs}.values())


def _proof():
    return dict(
        summary=(
            "Check production, minimal operations, transit, zones and Form EAE. Confirm the 12-month window. Approved exporter use needs operative notifications.",
            "تحقق من التصنيع والعمليات غير الكافية والعبور والمناطق ونموذج EAE ومدة 12 شهراً. يلزم التأكد من نفاذ إخطارات المصدّر المعتمد.",
        ),
        sources=[
            _link(TREATY, p, x)
            for p, x in (
                (460, "Art. 3.9"),
                (463, "Arts. 3.16–3.17"),
                (464, "Arts. 3.18–3.20"),
                (465, "Art. 3.22"),
                (466, "Certificate validity"),
                (467, "Art. 3.24"),
                (468, "Art. 3.24 · notices"),
                (483, "Form EAE"),
            )
        ],
    )


def detail(code, when):
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return None
    row = _book()["items"].get(code)
    if not row:
        return None
    idx = _period(when)
    period = ("2033+" if idx == 7 else str(when.year)) if idx is not None else None
    a = _signed(row["signed"])
    cet, trail, docs = _cet(code, row["cet"], when)
    board = _board(row["board"], idx)
    if not row["board"] and (not a or (not cet and not (code == OLD and when < CABLE))):
        # The unlisted-goods default cannot fill a missing transposition.
        board["selected"] = None
    wto = _wto(code, row["wto"], when)
    pool = _pool(row["quota"])
    rule = _rules(code, row["psr"])
    state, why = _decision(code, when, a, cet, board, wto, rule, docs)
    selected = state in ("comparison", "rate_only")
    pct = _pct(board["selected"]) if selected else None
    if selected and (pct is None or _pct(a[0]["periods"][idx]) != pct):
        raise RuntimeError("Conflicting statutory and treaty term")
    active = bool(cet and cet["active"])
    pair = None
    if state == "comparison":
        pair = dict(
            normal=cet["general_pct"],
            preference=pct,
            on=when.isoformat(),
            edition=KZ_START.isoformat(),
            through=LAST.isoformat(),
            normal_source=(
                cet["note"]["source"] if cet["note"] and cet["note"]["applied"] else cet["source"]
            ),
            preference_source=board["source"],
        )
    category = a[0]["category"] if a else None
    # A disappeared treaty code or an unlisted national successor is
    # navigable but cannot establish a preferential rate or origin trial.
    check = bool(a and cet and not cet["changed"] and not board.get("special"))
    out = dict(
        code=code,
        label=label(code),
        on=when.isoformat(),
        category=category,
        status=state,
        issue=why,
        date_in_scope=active,
        edition=KZ_START.isoformat() if active else None,
        edition_sha256=PINS["eaeu-checked.json.gz"],
        cross_checked=check,
        individually_checked=code in MANUAL,
        base_pct=_pct(a[0]["base"]) if a else None,
        preference_pct=pct,
        general_pct=pair["normal"] if pair else None,
        period=period if selected else None,
        period_index=idx,
        statutory=cet,
        implementation=board,
        wto=wto,
        conditions=docs,
        wood_wording=row["wood_wording"],
        headings=trail,
        offers=a,
        pool=pool,
        psr=rule,
        pair=pair,
        proof=_proof(),
        structured=rule["structured"],
        trace_required=rule["trace_required"],
        origin_trial=check and selected and rule["structured"],
        claim_verified=False,
        successors=list(NEW) if code == OLD and when >= CABLE else [],
    )
    out["sources"] = _evidence(code, out)
    return deepcopy(out)


def check(terms):
    if not terms["cross_checked"]:
        return None
    a = terms["offers"][0]
    r = terms["psr"]
    board = terms["implementation"]
    return dict(
        code=terms["code"],
        label=terms["label"],
        method="EAEU · Annex 2C + EEC Decision 113 + CET and Kazakhstan Decision 59",
        edition=data.version("EAEU"),
        rule_verified=r["structured"],
        staging_verified=terms["category"] != "TRQ",
        stage_note=f"Annex 2C p. {a['page']} · {a['category']}. Decision 113 p. {board['source']['page']}. Check CET, WTO and import conditions separately.",
        rule_note="HS 2022 · " + r["key"] + " · " + r["summary"][0],
    )


def stage(terms):
    if p := terms["pair"]:
        return terms["status"], Decimal(str(p["normal"])), Decimal(str(p["preference"])), terms["period"]
    pref = terms["preference_pct"]
    return terms["status"], None, Decimal(str(pref)) if pref is not None else None, terms["period"]


def illustration(terms, value):
    if terms["status"] != "comparison" or value is None:
        return None
    v = detail(terms["code"], date.fromisoformat(terms["on"]))
    if v["pair"] is None or v["pair"] != terms["pair"]:
        return None
    _, base, pref, _ = stage(v)
    return rates.comparison(value, base, pref)


ADVICE = {
    "early": (
        "The EPA entered into force on 6 October 2026. Check earlier treatment separately.",
        "دخلت الاتفاقية حيز النفاذ في 6 أكتوبر 2026. تحقق من المعاملة السابقة بشكل مستقل.",
    ),
    "projection": (
        "Published EPA period only. A current ordinary tariff and later measures still require confirmation.",
        "الفترة المنشورة في الاتفاقية فقط. تحقق من الرسم العادي والتدابير اللاحقة.",
    ),
    "historic": (
        "Earlier fibre optic cable item. Decision 150 replaced it on 27 December 2026.",
        "بند سابق لكابلات الألياف البصرية. استبدله القرار 150 بتاريخ 27 ديسمبر 2026.",
    ),
    "cable": (
        "Decision 150 split fibre optic cable on 27 December 2026. Is it embedded in a metal lightning shield wire or a phase conductor (8544700001), or another type (8544700009)? Confirm the declaration code.",
        "قسّم القرار 150 كابلات الألياف البصرية في 27 ديسمبر 2026. هل هي مدمجة في سلك حماية معدني من الصواعق أو موصل طوري (8544700001) أم من نوع آخر (8544700009)؟ أكد رمز البيان.",
    ),
    "new": (
        "This code starts 27 December 2026. Check the previous 8544700000 item for that date.",
        "يبدأ هذا البند في 27 ديسمبر 2026. تحقق من البند السابق 8544700000 في تاريخ الاستيراد.",
    ),
    "archived": (
        "This signed code is absent from the current customs list. Verify its successor and the transposition before pricing.",
        "هذا الرمز وارد في الاتفاقية لكنه غائب عن التعرفة الحالية. تحقق من الرمز البديل ونقل الالتزام قبل التسعير.",
    ),
    "national": (
        "Current declaration item only. Confirm the Annex 2C counterpart and the effect of any split. Never transfer the old rate automatically.",
        "بند بيان محلي فقط. تأكد من نظيره في الملحق 2C وأثر التقسيم. لا تنقل النسبة القديمة تلقائياً.",
    ),
    "special": (
        "Confirm the exact metal and form. Duty-free treatment for refined bars needs a special document confirming the importer’s obligation to re-refine.",
        "أكد المعدن والشكل بدقة. إعفاء السبائك المكررة يتطلب مستنداً خاصاً يؤكد التزام المستورد بإعادة تنقيتها.",
    ),
    "excluded": (
        "EX excludes this line. Check the ordinary tariff and the separately restricted Kazakhstan route.",
        "يستثني الرمز EX هذا البند. راجع التعرفة العادية ومسار كازاخستان المقيّد بشكل مستقل.",
    ),
    "pool": (
        "Check the import licence, quota period, allocation to Kazakhstan and unused balance. No in-quota entitlement is assumed.",
        "تحقق من رخصة الاستيراد وفترة الحصة وتخصيص كازاخستان والرصيد المتبقي. لم نفترض استحقاق الحصة.",
    ),
    "scope_change": (
        "The + marker warns that these digits previously covered a different product scope. Verify the description and concordance.",
        "تشير علامة + إلى أن الأرقام غطت سابقاً نطاقاً مختلفاً من السلع. تحقّق من الوصف والمطابقة.",
    ),
    "document": (
        "Check the additional classification document before pricing.",
        "تحقق من وثيقة التصنيف الإضافية قبل التسعير.",
    ),
    "mixed": (
        "The duty has a specific, minimum or additional component. Check units, quantity and customs conversion rates.",
        "يتضمن الرسم مبلغاً نوعياً أو حداً أدنى أو مكوّناً إضافياً. راجع الوحدة والكمية وسعر الصرف الجمركي.",
    ),
    "units": (
        "The published main concession can be read. A mixed or unit-based comparator needs quantity and currency checks.",
        "يمكن قراءة النسبة التفضيلية الأساسية. يلزم التحقق من الكمية والعملة لمقارنة الرسم المركّب أو النوعي.",
    ),
    "margin": (
        "The CET is below the historical base. Confirm the relative preference under Art. 2.5(3) and the lower CET amount under Decision 113.",
        "الرسم المشترك أقل من الأساس التاريخي. تأكد من هامش التفضيل النسبي وفق المادة 2.5(3) وقيمة الرسم الأقل وفق القرار 113.",
    ),
    "election": (
        "Check Kazakhstan’s conditional WTO route and onward movement before comparing. Do not combine the routes.",
        "راجع مسار كازاخستان المشروط ضمن منظمة التجارة العالمية وإعادة نقل البضاعة قبل المقارنة. لا تجمع المسارين.",
    ),
    "dated": (
        "Basic duty only. Confirm the applicable code, origin, proof, route and other measures with the importer.",
        "الرسم الأساسي فقط. تحقق مع المستورد من الرمز والمنشأ والإثبات والمسار وبقية التدابير.",
    ),
}


def guidance(v):
    why = v["issue"]
    if why in {"trace", "scope"}:
        return v["psr"]["summary"]
    a, b = ADVICE[why]
    if why == "document":
        doc = v["conditions"][0]
        a += f" Note {doc['number']} · {doc['summary'][0]}."
        b += f" الملاحظة {doc['number']} · {doc['summary'][1]}."
    if v["wood_wording"] and why == "election":
        a += " Confirm both thickness and width in the two texts."
        b += " أكد السماكة والعرض في النصين."
    return a, b


@lru_cache(maxsize=1)
def _coverage():
    b = _book()
    c = Counter()
    trial = 0
    for k, row in b["items"].items():
        cet, _, docs = _cet(k, row["cet"], LAST)
        psr = _rules(k, row["psr"])
        state, why = _decision(
            k, LAST, row["signed"], cet, _board(row["board"], 0), _wto(k, row["wto"], LAST), psr, docs
        )
        c[state] += 1
        trial += bool(state in ("comparison", "rate_only") and psr["structured"])
    return dict(
        as_of=LAST.isoformat(),
        entry=ENTRY.isoformat(),
        chapters=96,
        statutory_paths=13295,
        annex_rows=13130,
        annex_codes=13127,
        shared_codes=13055,
        decision_entries=7922,
        wto=3876,
        markers=812,
        rate_notes=1246,
        reused=291,
        manual=len(MANUAL),
        psr_entries=32,
        annual_pools=13,
        split_lines=3,
        trial_codes=trial,
        statuses=dict(c),
        sources=len(REGISTER),
        counts=b["counts"],
        edition_sha256=PINS["eaeu-checked.json.gz"],
    )


def coverage():
    return deepcopy(_coverage())
