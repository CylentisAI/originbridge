"""Costa Rica · separate 10-digit concessions from 12-digit filing evidence.

A historical workbook has no current pricing authority. Only explicit,
effective movements in the cited resolutions can supply a dated illustration.
This reader never makes a national code by padding or truncating a declaration.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache

from cepa import national_data as data

FIRST = date(2025, 4, 1)
THROUGH = date(2026, 12, 29)
PINS = {
    "cr-checked.json.gz": "ff20069cec5c69d4fbfa936d98d28760d4f326e84bffa4db9f99127ec2191747",
    "cr-sources.json": "904391b203f14d9c1aa07317c8891f770de56754b48f608fa94b8cf1514d0f63",
}
SOURCES = data.checked("cr-sources.json", PINS["cr-sources.json"])
CONTROLS = {k for k, _ in data.CHECKS["CR"]}


def _source(name, page=None):
    source = SOURCES[name]
    return dict(
        title=source["title"],
        url=source["url"] + (f"#page={page}" if page else ""),
        sha256=source["sha256"],
        page=page,
    )


def references():
    return deepcopy(list(SOURCES.values()))


@lru_cache(maxsize=1)
def _book():
    info = data.checked("cr-checked.json.gz", PINS["cr-checked.json.gz"])
    if (len(info["treaty"]), len(info["rules"]), len(info["changes"]), len(info["tica"])) != (
        7531,
        54,
        93,
        11335,
    ):
        raise ValueError("Costa Rican publications did not reconcile.")
    families = defaultdict(list)
    for k in sorted(info["tica"].keys() | info["changes"].keys() | info["technical"].keys()):
        families[k[:10]].append(k)
    info["families"] = dict(families)
    return info


def label(code):
    record = _book()["treaty"].get(code)
    return record and record["label"]


def _headings(code, info):
    # Navigation only. Don't collapse identical prefixes on different worksheet rows.
    return [
        {"key": code[:i], **v} for i in range(4, min(len(code), 12)) for v in info["headings"].get(code[:i], ())
    ]


def _scope(lookup, info):
    items = [info["rules"][i] for i in lookup["rules"]]
    partial = len(items) > 1 or any(i["partial"] for i in items)
    row = items[0] if len(items) == 1 else None
    rule = row["rule"] if row else "CTH"
    alt = row["alternative"] if row else "QVC 35%"
    cited = [_source("U-CR.pdf", v["page"]) for v in items]
    cited.extend(_source("CR-psr.pdf", v["es_page"]) for v in items)
    cited.extend([_source("U-CR.pdf", 23), _source("U-CR.pdf", 24), _source("U-CR.pdf", 25)])
    if items:
        cited.extend([_source("U-CR.pdf", 41), _source("U-CR.pdf", 42)])
    key = " / ".join(i["key"] for i in items) or "Art. 3.4.1"
    kind = "scope" if partial else row["kind"] if row else "general"
    wo = kind.startswith("WO")
    except_from = row["except_from"] if row else []
    ctc = rule.split()[0] if not (wo or partial or except_from) else None
    exw = 35 if alt == "QVC 35%" and not partial else None
    both = 25 if kind == "CTSH + QVC 25%" else None
    structured = not partial
    statement = rule + ((" or " + alt) if alt else "")
    if partial:
        # The remaining scope can carry a different test, including a second tariff row.
        statement = " / ".join(
            v["key"]
            + " · "
            + v["title"]
            + " · "
            + v["rule"]
            + ((" or " + v["alternative"]) if v["alternative"] else "")
            for v in items
        )
        summary = [
            "Partial product description. Establish the exact scope before choosing a test.",
            "الوصف يشمل جزءاً من البند. حدّد نطاق المنتج قبل اختيار الاختبار.",
        ]
    elif wo:
        summary = [
            rule + ". Trace the specified inputs to their source.",
            "يشترط الحصول الكامل على المواد المحددة في النص. تتبّع منشأها ووثائقها.",
        ]
    elif except_from:
        numbers = " / ".join(except_from)
        shift = rule.split(",")[0]
        summary = [
            f"{shift} requires originating materials for {numbers}." + (" Or 35% QVC at EXW." if exw else ""),
            f"يتطلب {shift} مواد منشؤها مؤهل في {numbers}."
            + (" أو محتوى مؤهل 35٪ من سعر المصنع." if exw else ""),
        ]
    elif both:
        summary = [
            "CTSH together with 25% QVC at EXW, or 35% QVC at EXW alone.",
            "تغيير البند الفرعي مع محتوى مؤهل 25٪ من سعر المصنع، أو محتوى 35٪ وحده.",
        ]
    else:
        meaning = {
            "CC": ("chapter", "الفصل"),
            "CTH": ("heading", "البند"),
            "CTSH": ("subheading", "البند الفرعي"),
        }[ctc]
        summary = [
            f"Change of {meaning[0]} ({ctc})"
            + (" or 35% QVC at EXW." if exw else ". No standalone value test."),
            f"تغيير {meaning[1]} ({ctc})"
            + (" أو محتوى مؤهل 35٪ من سعر المصنع." if exw else ". لا يكفي شرط القيمة وحده."),
        ]
    return dict(
        key=key,
        rule=statement,
        kind=kind,
        structured=structured,
        summary=summary,
        alternatives=deepcopy(items),
        sources=cited,
        ctc=ctc,
        exw=exw,
        tolerance=10 if ctc else None,
        combined_exw=both,
        except_from=list(except_from),
        trace_required=wo,
        valuation={
            "summary": [
                "Ex-works price net of refundable internal taxes. Use import customs value including freight and insurance or the earliest ascertainable local price excluding delivery costs.",
                "سعر المصنع بعد طرح الضرائب الداخلية القابلة للاسترداد. استخدم القيمة الجمركية شاملة الشحن والتأمين أو أول سعر محلي معلوم دون كلفة التوصيل.",
            ]
        },
        tolerance_note={
            "summary": [
                "Up to 10% of EXW for materials failing the shift. Keep them in non-originating value. Confirm all other criteria and processing.",
                "حتى 10٪ من سعر المصنع للمواد التي لم تستوفِ التغيير مع إبقائها ضمن القيمة غير المنشئة. أكد المعالجة وباقي الشروط.",
            ]
        }
        if ctc
        else None,
    )


def _technical(code, day, items):
    result = [
        {**row, "effective": day >= row["starts"], "source": _source(row["file"], row["page"])} for row in items
    ]
    if code == "950510000010":
        result.append(
            dict(
                file="1205-2026.pdf",
                page=2,
                starts="2026-07-27",
                ends="2026-12-31",
                effective="2026-07-27" <= day < "2027-01-01",
                source=_source("1205-2026.pdf", 2),
                note="Suspender NT 0369 / 0370 / 0387 · 27/07/2026 – 31/12/2026 · restablecer 01/01/2027",
            )
        )
    return result


def _filing(code, day, info):
    history = info["tica"].get(code, [])
    change = info["changes"].get(code)
    notes = _technical(code, day, info["technical"].get(code, []))
    if not (history or change or notes):
        return None
    state = "duplicate" if len(history) > 1 else "technical" if notes else "historical"
    active = None
    if change:
        active = change["starts"] <= day
        action = change["action"]
        if not active:
            state = "will_close" if action == "S" else "forthcoming"
        else:
            state = {"S": "withdrawn", None: "unmarked", "M": "amended", "I": "introduced"}[action]
            if any(v["starts"] == change["starts"] for v in notes) and action == "S":
                state = "conflict"
    label_text = change["label"] if change else notes[0]["label"] if notes else history[0]["label"]
    source = (
        _source(change["file"], change["page"])
        if change
        else notes[0]["source"]
        if notes
        else _source("sac-2022.xlsx")
    )
    return dict(
        code=code,
        state=state,
        label=label_text,
        action_effective=active,
        change=deepcopy(change),
        source=source,
        technical=notes,
        history=deepcopy(history),
        history_is_current=False,
    )


def _decision(when, item, psr, filing):
    if when < FIRST:
        return "before_entry"
    if filing:
        state = filing["state"]
        if state == "withdrawn":
            return "withdrawn"
        if state in ("forthcoming", "will_close"):
            return "period_review"
        if state in ("duplicate", "conflict"):
            return "source_warning"
        if state in ("historical", "technical", "unmarked") or not item:
            return "gazette"
        if when > THROUGH:
            return "period_review"
        if item["split"] and filing["code"] != "210690990070":
            return "split"
        if (
            filing["change"]["dai"] is None
            or filing["change"]["levy"] is None
            or filing["change"]["uae"] is None
        ):
            return "gazette"
    elif item["split"]:
        return "split"
    if item["category"] == "E":
        return "excluded"
    if psr["trace_required"] or psr["kind"] == "scope" or (psr["except_from"] and not psr["exw"]):
        return "conditions"
    return "comparison"


def _comparison(filing, day, status):
    if not filing or status != "comparison":
        return None
    rec = filing["change"]
    if rec["action"] not in ("I", "M") or not filing["action_effective"]:
        raise ValueError("Only an effective named Customs action can supply a rate.")
    # COMEX MFN explanation and 2025 guidance, NOT the 2022 workbook.
    normal = Decimal(rec["dai"]) + Decimal(rec["levy"])
    return dict(
        normal=float(normal),
        preference=float(rec["uae"]),
        on=day,
        edition=rec["starts"],
        through=THROUGH.isoformat(),
        normal_source=filing["source"],
        preference_source=filing["source"],
        basis="notice_dai_plus_6946",
        excludes_vat=True,
        current_portal_confirmed=False,
    )


def _suspension(filing, day):
    if not filing or filing["code"] != "950510000010" or day < "2026-06-24":
        return None
    if day < "2026-07-27":
        return "listed"
    return "suspended" if day < "2027-01-01" else "restored"


def detail(code, when):
    if not isinstance(code, str) or not code.isascii() or not code.isdigit() or len(code) not in (10, 12):
        return None
    day = when.isoformat()
    info = _book()
    item = info["treaty"].get(code[:10])
    filed = len(code) == 12
    filing = _filing(code, day, info) if filed else None
    if (not filed and not item) or (filed and not filing):
        return None
    psr = _scope(item, info) if item else None
    status = _decision(when, item, psr, filing)
    pair = _comparison(filing, day, status)
    sources = []
    if filing:
        sources.append(filing["source"])
        sources.extend(x["source"] for x in filing["technical"])
    if item:
        sources += [_source("CRb.pdf", item["page"]), _source("law.html"), _source("CRc.pdf", 13)]
    if filing and filing["change"]:
        sources.extend([_source("explanation.pdf", 21), _source("faq.html"), _source("dga.html")])
        if filing["change"]["business_days"] and filing["change"]["starts"] == "2026-09-24":
            sources.append(_source("holidays.pdf", 1))
    sources.append(_source("sac-2022.xlsx"))
    links = list({x["url"]: x for x in sources}.values())
    family = info["families"].get(code[:10], [])
    candidates = []
    for k in family:
        if k != code:
            candidate = _filing(k, day, info)
            candidates.append({f: candidate[f] for f in ("code", "state", "label")})
    if code.startswith("2106909900") and not filed:
        sources_extra = _source("335.pdf", 7)
        links.insert(0, sources_extra)
    return dict(
        code=code,
        on=day,
        label=filing["label"] if filed else item["label"],
        headings=_headings(code, info),
        treaty_code=code[:10] if item else None,
        treaty=deepcopy(item),
        filing=filing,
        candidates=candidates,
        status=status,
        date_in_scope=FIRST <= when <= THROUGH,
        technical_status=_suspension(filing, day),
        pair=pair,
        psr=psr,
        cross_checked=bool(item and (not filed or filing["change"])),
        individually_checked=code in CONTROLS,
        structured=bool(psr and psr["structured"]),
        trace_required=bool(psr and psr["trace_required"]),
        sources=links,
        declaration={"C13": "0017", "C14": "22", "C15": "784", "G5": ["0432", "0433"], "select": 1},
        formalities=[
            _source("335.pdf", 5),
            _source("U-CR.pdf", 31),
            _source("U-CR.pdf", 32),
            _source("U-CR.pdf", 33),
            _source("U-CR.pdf", 74),
        ],
    )


def check(terms):
    if not terms["cross_checked"]:
        return None
    psr = terms["psr"]
    row = terms["treaty"]
    status = terms["status"]
    stage_ok = not row["split"]
    note = (
        f"Annex 2B p. {row['page']} · Law 10618 table {row['table']}, row {row['law_row']} · {row['category']}."
    )
    if filed := terms["filing"]:
        note += f" {filed['source']['title']} p. {filed['source']['page']}."
        stage_ok = status == "comparison"
    return dict(
        code=terms["code"],
        edition=data.version("CR"),
        method="Law 10618, COMEX, TICA and English Annex 3A",
        label=terms["label"],
        rule_verified=psr["structured"],
        staging_verified=stage_ok,
        stage_note=note,
        rule_note=psr["key"] + " · " + psr["rule"],
    )


def filing_reading(terms):
    """A separately addressed TICA reference. No treatment inherited from a prefix."""
    filing = terms["filing"]
    source = filing["source"]
    rec = filing["change"]
    published = bool(rec and rec["action"] in ("I", "M") and filing["action_effective"])
    out = dict(
        source_title=source["title"],
        source_url=source["url"],
        source_sha256=source["sha256"],
        page=source["page"],
        label=terms["label"],
        exact=published,
        declaration_reference=True,
        line_sha256=data.digest(filing),
        control_checked=False,
        trace_required=terms["trace_required"],
    )
    if terms["psr"]:
        out["rule_url"] = terms["psr"]["sources"][0]["url"]
    if published and (control := check(terms)):
        out.update({k: control[k] for k in ("stage_note", "rule_note", "rule_verified", "staging_verified")})
        out.update(line_verified=True, check_sha256=data.digest(control))
    return out


def guidance(terms):
    state = terms["status"]
    filed = terms["filing"]
    if filed:
        if state == "period_review":
            if filed["state"] == "will_close":
                return [
                    "The notice schedules removal on "
                    + filed["change"]["starts"]
                    + ". Verify the earlier duty separately.",
                    "حدد القرار إلغاء الرمز في "
                    + filed["change"]["starts"]
                    + ". تحقق من الرسم السابق على حدة.",
                ]
            if filed["state"] == "forthcoming":
                return [
                    "This notice takes effect on " + filed["change"]["starts"] + ". Check the earlier tariff.",
                    "يسري القرار في " + filed["change"]["starts"] + ". راجع التعرفة السابقة.",
                ]
            return [
                "Outside the dated comparison window. Confirm this notice and later changes in TICA.",
                "التاريخ خارج فترة المقارنة. تحقّق من القرار والتعديلات اللاحقة في نظام TICA.",
            ]
        if state == "withdrawn":
            return [
                "The notice removes this filing item. Choose the replacement by product description with the importer.",
                "أُلغي بند التصريح. حدّد البديل مع المستورد وفق وصف السلعة.",
            ]
        if state == "source_warning":
            return [
                "The same code appears twice or in conflicting instructions. Confirm the precise item with Costa Rican Customs.",
                "تكرر الرمز أو تعارضت التعليمات. أكد البند مع جمارك كوستاريكا.",
            ]
        if state == "gazette":
            return [
                "Reference only. Confirm the exact current TICA item, duty components and technical notes.",
                "مرجع فقط. أكد البند الحالي في TICA ومكونات الرسم والملاحظات الفنية.",
            ]
        if state == "comparison":
            return [
                "Notice illustration with DAI plus Law 6946. VAT is separate. Verify the effective date and any later change in TICA.",
                "مثال وفق القرار يشمل DAI وقانون 6946. الضريبة المضافة منفصلة. أكد تاريخ السريان والتغييرات في TICA.",
            ]
    if state == "split":
        return [
            "Only plant-based meat is in A. Check 210690990070, ingredients and note 0050. Other goods here are excluded.",
            "اللحوم النباتية وحدها في الفئة A. تحقق من 210690990070 والمكونات والملاحظة 0050. بقية السلع مستثناة.",
        ]
    if state == "excluded":
        return [
            "Category E. Check the ordinary tariff and filing code with the importer.",
            "الفئة E مستثناة. تحقق من التعرفة العادية ورمز التصريح مع المستورد.",
        ]
    if state == "conditions":
        return list(terms["psr"]["summary"])
    return [
        "Treaty base only. Ask the importer for the 12-digit TICA code and current ordinary rate before quoting.",
        "أساس الاتفاقية فقط. اطلب رمز TICA من 12 رقماً والرسم العادي الحالي قبل عرض السعر.",
    ]


def coverage():
    return dict(
        treaty=7531,
        cross_checked=7531,
        control_lines=len(CONTROLS),
        printed_categories=7530,
        concealed_split=1,
        psr_entries=54,
        general=4443,
        partial_scope=96,
        historical_2022=11335,
        filing_items=11390,
        movements=93,
        note_changes=60,
        through=THROUGH.isoformat(),
        filing_digits=12,
    )
