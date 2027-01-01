"""Cambodia's import terms for goods from the Emirates. HS 2022.

The scanned CEPA, a dated ordinary tariff and live customs observations have
different scopes. A legacy base or an export permit never replaces import law.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
from bisect import bisect_left
import re

from cepa import national_data as data, national_rates as rates, cambodia_origin as origin

PINS = {
    "kh-annual.json": "133a7553a972d2d3c046fa3e99387db9962236cc00195d07bd2fb7e05c154a2d",
    "kh-customs.json.gz": "72b3e9f3b3892cf1160a9057a4bbb6f6679653601158f80c9a30a9af435529e5",
    "kh-ordinary.json.gz": "92d7046c38875303eec6c95c0056de91a7c9fee0350463e4a38b6be1d9fb1119",
    "kh-sources.json": "256f0ff8ddf5febf391d2cd2388db07ad26b60e9c267cf8c2369b6b26d4fc862",
}
REG = data.checked("kh-sources.json", PINS["kh-sources.json"])
ENTRY = date(2024, 1, 31)
START = date(2025, 1, 1)
OBSERVED = date.fromisoformat(REG["as_of"])
# Illustration window for the last published edition in this data package.
# This is a research boundary. It is not an expiry date in a Cambodian law.
LIMIT = date(2026, 12, 31)
CONTROLS = {code: r for (code, _), r in data.CHECKS["KH"].items()}


def _source(key, page=None, title=None):
    s = REG["sources"][key]
    return dict(
        url=s["url"] + (f"#page={page}" if page else ""),
        page=page,
        sha256=s["sha256"],
        title=title or s["title"],
    )


def references():
    return [
        deepcopy(r) for k, r in REG["sources"].items() if k not in ("annex", "publication", "sd52_province")
    ]


@lru_cache(maxsize=1)
def _book():
    if (
        data.partner_pins("KH") != PINS
        or REG["direction"] != "AE-KH"
        or REG["edition"] != 2022
        or REG["cells"]["raw_sha256"] != data.MANIFEST["markets"]["KH"]["sha256"]
    ):
        raise RuntimeError("Check Cambodia evidence edition.")
    laws = data.checked("kh-ordinary.json.gz", PINS["kh-ordinary.json.gz"])
    gd = data.checked("kh-customs.json.gz", PINS["kh-customs.json.gz"])
    chapter = laws["rows"]
    items = gd["items"]
    codes = data._codes("KH")
    if (
        len(chapter) != 11414
        or set(codes) != chapter.keys()
        or len(items) != 11427
        or laws["controls"] != REG["history"]
        or gd["as_of"] != REG["as_of"]
        or laws["as_of"] != REG["as_of"]
        or set(chapter) - set(items) != {"66032000", "66039010", "66039020"}
        or any(code not in chapter and not code.startswith("98") for code in items)
    ):
        raise RuntimeError("Check Cambodian tariff overlap before relying on this edition.")
    return chapter, items, gd["heads"]


def matches(prefix, on, limit=8):
    if not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,8}", prefix):
        return [], 0
    codes = data._codes("KH")
    first = bisect_left(codes, prefix)
    end = bisect_left(codes, prefix + "A")
    return list(codes[first : min(end, first + max(0, limit))]), end - first


def _summary(path):
    parts = []
    for _, v, _ in reversed(path):
        words = re.sub(r"^(?:[-–]\s*)+", "", v).strip(" :.")
        if words:
            parts.insert(0, words)
            if not re.fullmatch(r"(?:other|others|other than|other parts|other articles|parts)", words, re.I):
                break
    return " · ".join(parts)[:260]


def label(code):
    if not isinstance(code, str) or len(code) != 8:
        return None
    laws, items, _ = _book()
    if item := items.get(code):
        return _summary(item["path"])
    return laws.get(code, {}).get("fallback_en")


def _lookup(code, when):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{8}", code):
        return None
    chapter, items, heads = _book()
    if code not in items and code not in chapter:
        return None
    if code in items:
        item = deepcopy(items[code])
        item["evidence"] = dict(heads[item["heading"]])
        item["source"] = _source("gdce", title=f"GDCE · {item['heading']} · {code}")
        item["chapter"] = REG["customs"]["chapters"][code[:2]][:]
        item["observed"] = REG["as_of"]
        item["import"] = [
            {"id": k, "agency": a, "name": REG["customs"]["agencies"][a]}
            for k, a in item["requirements"]
            if k in (1, 3, 4, 6)
        ]
    else:
        item = None
    body = chapter.get(code)
    if body is None:
        return dict(
            national=item,
            code=code,
            status="conditions",
            issue="domestic",
            label=label(code),
            structured=False,
            psr=None,
            sources=[item["source"]],
            date_in_scope=False,
            pair=None,
            declaration_selected=False,
        )
    raw = deepcopy(body["base"])
    mfn = _source("mfn", raw["pdf_page"])
    mfn["row"] = raw["row"]
    changes = []
    for entry in body["changes"]:
        link = _source(entry["source"], entry["pdf_page"])
        changes.append(
            {**entry, "locator": link, "effective_for_date": entry["effective"] <= when.isoformat()}
        )
    ordinary = raw["pct"]
    active = mfn
    start = raw["as_at"]
    for change in sorted(changes, key=lambda t: t["effective"]):
        if change["effective_for_date"] and start < change["effective"]:
            if ordinary != change["old_pct"]:
                raise RuntimeError("Non-contiguous Cambodian duty change.")
            ordinary = change["new_pct"]
            start = change["effective"]
            active = change["locator"]
    in_window = START <= when <= LIMIT
    if not in_window:
        ordinary = active = start = None
    return dict(
        national=item,
        code=code,
        label=label(code),
        date_in_scope=in_window,
        statutory=dict(
            start=start,
            through=LIMIT.isoformat(),
            base=raw,
            changes=changes,
            source=active,
            baseline=mfn,
            general_pct=ordinary,
            extra=raw["extra"],
            observed=REG["as_of"],
            current_crosscheck=body["gdce_match"],
            latest_pct=body["cd_pct"],
        ),
        general_pct=ordinary,
        on=when.isoformat(),
    )


def _printed(code, when):
    serial = data.cambodia_serial(code)
    hs, page, base, stage, terms, flag = data._rows("KH")[serial - 1]
    correction = REG["cells"]["category_review"].get(code)
    if correction:
        if (serial, page, flag, stage) != (correction["serial"], correction["page"], "stage_unclear", ""):
            raise RuntimeError("Recheck the printed offer for this item.")
        stage = correction["stage"]
    if hs != code or stage not in {"A0", "A5", "A10", "A15", "EX"} or len(terms) != 15:
        raise RuntimeError("Recheck the Cambodian commitment.")
    offer = None
    key = None
    years = []
    # Keep both possible readings visible. The agreement prints Year 1..15
    # without a confirmed rollover rule. Never promote a hypothesis to law.
    if when >= ENTRY and stage != "EX":
        if len(set(terms)) == 1:
            offer = float(terms[0])
            key = "entry" if stage == "A0" else "Y1–15"
        else:
            offset = when.year - ENTRY.year
            for name, k in (
                ("calendar", offset),
                ("anniversary", offset - int((when.month, when.day) < (1, 31))),
            ):
                years.append(
                    dict(method=name, year=k + 1, pct=float(terms[k]) if 0 <= k < len(terms) else None)
                )
            if offset == 0:
                offer = float(terms[0])
                key = "Y1"
    return dict(
        code=code,
        serial=serial,
        page=page,
        source=_source("annex", page, "Cambodia · Annex 2A"),
        base=base,
        category=stage,
        published=list(terms),
        rate=offer,
        period=key,
        unit=flag == "unit",
        stage_known=stage == "EX" or offer is not None,
        category_resolved=bool(correction),
        candidates=years,
    )


HOLD = {
    "domestic": (
        "Chapter 98 appears only in the national tariff. Check the special entry route with Customs. No CEPA rate follows from NIL.",
        "يظهر الفصل 98 في التعرفة المحلية فقط. راجع المسار الخاص لدى الجمارك. لا يدل الرمز NIL على نسبة الاتفاقية.",
    ),
    "fuel": (
        "Excluded fuel. Check the separate charge per litre and any temporary relief with Customs before costing.",
        "وقود مستثنى. تحقّق من الرسم المنفصل لكل لتر وأي إعفاء مؤقت لدى الجمارك قبل التسعير.",
    ),
    "ban": (
        "Customs lists an import prohibition. Stop and check the precise restriction and any exceptions with the importer.",
        "تُظهر الجمارك حظراً على الاستيراد. توقّف وتحقّق مع المستورد من نطاق الحظر والاستثناءات.",
    ),
    "permit": (
        "Check import licensing or written permission from the listed authority before quoting.",
        "تحقّق من رخصة الاستيراد أو موافقة الجهة المحددة قبل التسعير.",
    ),
    "phytosanitary": (
        "Confirm the phytosanitary certificate from the exporting country with the importer.",
        "أكّد مع المستورد توفر شهادة الصحة النباتية من بلد التصدير.",
    ),
    "missing": (
        "The official schedule identifies the code but Customs did not display this item. Reconfirm classification and import conditions.",
        "الرمز وارد في الجدول الرسمي ولم يظهر في بوابة الجمارك. أكّد التصنيف وشروط الاستيراد.",
    ),
    "cutover": (
        "Check the annual cutover before pricing. Calendar and anniversary readings below are scenarios only.",
        "تحقّق من موعد الانتقال السنوي قبل التسعير. قراءتا بداية السنة وذكرى النفاذ تقديريتان فقط.",
    ),
    "excluded": (
        "Cambodia excludes this item from its CEPA reductions. Check ordinary duty and controls.",
        "تستثني كمبوديا هذا البند من تخفيضات الاتفاقية. تحقّق من الرسم العادي والضوابط.",
    ),
    "dated": (
        "The printed rate is available. Obtain the ordinary duty and controls for the import date before comparing.",
        "تتوفر النسبة المطبوعة. اطلب الرسم العادي والضوابط بتاريخ الاستيراد قبل المقارنة.",
    ),
    "clean": (
        "Check production, proof, transit and current controls with the importer. This comparison covers basic customs duty only.",
        "تحقّق مع المستورد من التصنيع والإثبات والعبور والضوابط الحالية. تقتصر المقارنة على الرسم الجمركي الأساسي.",
    ),
    "unchanged": (
        "The ordinary rate is already as low. No additional basic-duty saving follows from preference.",
        "الرسم العادي منخفض بالقدر نفسه. لا ينشأ توفير إضافي في الرسم الأساسي.",
    ),
    "lower": (
        "Article 2.4(3) gives the lower applied ordinary rate priority. No additional basic-duty saving.",
        "تُقدّم المادة 2.4(3) النسبة العادية المطبقة الأقل. لا يوجد توفير إضافي في الرسم الأساسي.",
    ),
    "before": ("The agreement was not yet in force.", "لم تكن الاتفاقية قد دخلت حيز النفاذ."),
}


def _status(v, t, rule, when):
    checks = {r["id"] for r in (v["national"] or {}).get("import", [])}
    if when < ENTRY:
        return "before_entry", "before"
    if checks & {3, 4}:
        return "conditions", "ban"
    if t["unit"]:
        return "conditions", "fuel"
    if t["category"] == "EX":
        return "excluded", "excluded"
    if v["national"] is None:
        return "conditions", "missing"
    if 1 in checks:
        return "conditions", "permit"
    if 6 in checks:
        return "conditions", "phytosanitary"
    if rule["scope_required"]:
        return "conditions", "scope"
    if rule["trace_required"]:
        return "conditions", "trace"
    if not t["stage_known"]:
        return "period_review", "cutover"
    if not v["date_in_scope"]:
        return "rate_only", "dated"
    return "comparison", (
        "lower" if v["general_pct"] < t["rate"] else "unchanged" if v["general_pct"] == t["rate"] else "clean"
    )


def detail(code, when):
    v = _lookup(code, when)
    if v is None or v.get("issue") == "domestic":
        return v
    t = _printed(code, when)
    rule = origin.origin(code, _source)
    state, issue = _status(v, t, rule, when)
    law = v["statutory"]
    permit = (v["national"] or {}).get("source")
    source = law["source"] or law["baseline"]
    cites = [
        *([permit] if issue in {"ban", "phytosanitary", "permit"} and permit else []),
        source,
        t["source"],
        _source("text", 9, "Article 2.4 · comparison with the applied MFN rate"),
        law["baseline"],
        _source("mfn_notes", 2, "Applied MFN column · general notes, paragraph 2"),
    ]
    if permit:
        cites.append(permit)
    if t["unit"]:
        cites.extend([_source("fuel", 1), _source("manual", 76, "GDCE · additional tax and special tax")])
    if code[:2] == "27":
        cites.append(_source("annex", 17, "Chapter 27 · conditional review note"))
    pair = None
    if state == "comparison":
        pair = dict(
            normal=v["general_pct"],
            preference=min(v["general_pct"], t["rate"]),
            edition=law["start"],
            lower_applied_mfn=v["general_pct"] < t["rate"],
            preference_source=t["source"],
            normal_source=source,
        )
        if not rule["structured"] or not t["stage_known"]:
            raise RuntimeError("Unverified comparison")
    v.update(
        status=state,
        issue=issue,
        treaty=t,
        psr=rule,
        proof=origin.proof(_source),
        sources=cites,
        pair=pair,
        individually_checked=code in CONTROLS,
        period=t["period"],
        category=t["category"],
        stage_known=t["stage_known"],
        cross_checked=bool(v["national"]),
        origin_trial=state in ("comparison", "rate_only") and rule["structured"],
        controls=[r["id"] for r in (v["national"] or {}).get("import", [])],
        structured=rule["structured"],
        trace_required=rule["trace_required"],
        declaration_selected=False,
        invoice=None,
        preference_pct=pair["preference"] if pair else t["rate"] if state == "rate_only" else None,
    )
    if when >= date(2026, 11, 1):
        v["invoice"] = _source("invoice", 1, "GDCE · commercial descriptions, effective 1 November 2026")
    return v


def stage(terms):
    pair = terms.get("pair")
    if pair:
        return "comparison", Decimal(str(pair["normal"])), Decimal(str(pair["preference"])), terms["period"]
    if terms["status"] == "rate_only":
        return "rate_only", None, Decimal(str(terms["preference_pct"])), terms["period"]
    return terms["status"], None, None, None


def check(v):
    if not v.get("treaty"):
        return None
    row = v["treaty"]
    rule = v["psr"]
    msg = (
        "The annual changeover needs confirmation."
        if not row["stage_known"]
        else "Printed treatment checked."
    )
    return dict(
        label=v["label"],
        rule_verified=rule["structured"],
        staging_verified=row["stage_known"],
        method="Signed tariff grid, independent raster inspection and Cambodian import register",
        edition=data.version("KH"),
        code=v["code"],
        stage_note=f"Annex 2A · p. {row['page']} · {row['serial']} · {row['category']}. {msg}",
        rule_note=f"HS 2022 · {rule['key']} · {rule['rule']} · p. {rule['page']}.",
    )


def guidance(terms):
    if terms["issue"] in {"scope", "trace"}:
        return terms["psr"]["summary"]
    return HOLD[terms["issue"]]


def illustration(terms, value):
    _, base, rate, _ = stage(terms)
    return rates.comparison(value, base, rate) if base is not None and rate is not None else None


def scenarios(terms, value):
    """Only explicit, private what-ifs. Never shared on an evidence or pricing path."""
    if not value or terms.get("issue") != "cutover" or terms.get("general_pct") is None:
        return []
    normal = Decimal(str(terms["general_pct"]))
    result = []
    for h in terms["treaty"]["candidates"]:
        if h["pct"] is None:
            continue
        offered = Decimal(str(h["pct"]))
        pref = min(normal, offered)
        result.append(
            {
                **h,
                "normal_pct": float(normal),
                "lower_applied_mfn": pref < offered,
                "effective_if_confirmed_pct": float(pref),
                "trial": rates.comparison(value, normal, pref),
                "origin_verified": False,
                "use_for_pricing": False,
            }
        )
    return result


def answers(v):
    if v.get("controls") and v["issue"] not in ("before", "domestic"):
        rows = v["national"]["import"]
        listed = ", ".join(sorted({r["agency"] for r in rows}))
        check = next((k for k in ("ban", "permit", "phytosanitary") if k in v["issue"]), None)
        if not check:
            check = (
                "ban" if set(v["controls"]) & {3, 4} else "permit" if 1 in v["controls"] else "phytosanitary"
            )
        if check == v["issue"]:
            yield ("Authority · " + listed, "الجهة المعنية · " + listed)
        else:
            en, ar = HOLD[check]
            yield (listed + " · " + en, listed + " · " + ar)
    if v["issue"] == "cutover":
        columns = sorted({(x["year"], x["pct"]) for x in v["treaty"]["candidates"] if x["pct"] is not None})
        if columns:
            vals = " / ".join(f"Y{year} · {pct:g}%" for year, pct in columns)
            yield (
                "Printed schedule " + vals + ". Obtain the operative period.",
                "الجدول المطبوع " + vals + ". أكّد الفترة المعمول بها.",
            )
    if v["issue"] == "domestic":
        return
    if v["treaty"]["category"] == "EX" and v["issue"] not in {"excluded", "fuel", "before"}:
        yield HOLD["excluded"]


def coverage():
    controls = REG["customs"]["controls"]
    return dict(
        ordinary_lines=11414,
        national=REG["customs"]["items"],
        ordinary_overlap=11411,
        hs8_sources_missing=3,
        domestic_only=16,
        controls=len(CONTROLS),
        annual_cells=REG["cells"]["annual"],
        checked_raster=REG["cells"]["crops"],
        category_review=1,
        psr_entries=len(origin.EXCEPTIONS),
        heading_matches=len(origin.headings()),
        line_deltas=REG["history"]["decree_lines"],
        decree_codes=REG["history"]["decree_codes"],
        amended_after_snapshot=REG["history"]["amended_after_snapshot"],
        mixed_terms=14,
        licenses=controls["1"],
        health=controls["6"],
        prohibited=controls["3"] + controls["4"],
        observed=REG["as_of"],
        start=START.isoformat(),
        cutoff=LIMIT.isoformat(),
        origin_calculation="subtractive",
    )
