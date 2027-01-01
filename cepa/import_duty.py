"""Dated import evidence above the original, separately downloadable schedules.

Only public facts go into the note. A notice can amend a serial, specify a
quota shared by several serials, or withdraw an old classification. A number
in one book is insufficient to establish a current comparison in the other.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from copy import deepcopy
from functools import wraps
from functools import lru_cache
from hashlib import sha256
import gzip
import json
from pathlib import Path

from cepa import india_levy

DATA = Path(__file__).with_name("data") / "imports"
MANIFEST = json.loads((DATA / "manifest.json").read_bytes())
if MANIFEST["direction"] != "AE exports" or MANIFEST["schema"] != 1:
    raise RuntimeError("Wrong import supplements")
AS_OF = MANIFEST["as_of"]


def _read(iso, content):
    pin = MANIFEST["packs"][iso]
    if len(content) != pin["uncompressed_bytes"] or sha256(content).hexdigest() != pin["sha256"]:
        raise RuntimeError("Import evidence checksum mismatch for " + iso)
    obj = json.loads(content)
    if obj["version"] != pin["version"]:
        raise RuntimeError("Unexpected import table edition")
    if iso=="IN":
        india_levy.verify(obj["social_welfare"])
    return obj


@lru_cache(maxsize=2)
def pack(iso):
    return _read(iso, gzip.decompress((DATA / MANIFEST["packs"][iso]["file"]).read_bytes()))


def corrected(code, frozen):
    entry = pack("IN")["corrections"].get(code)
    if entry is None:
        return frozen
    if entry["existing"] != frozen:
        raise RuntimeError("Unexpected India Annex 2A row")
    return entry["proposed"]


def _reference(src, label, page=None, kind="implementation"):
    result = {"label": label, "kind": kind, "url": src["url"], "sha256": src["sha256"]}
    if page:
        result["url"] += f"#page={page}"
    if src.get("html"):
        # Hash refers to the source compilation, not the reading link.
        result.update(download=result["url"], url=src["html"])
    return result


def _note(iso, day):
    pin = MANIFEST["packs"][iso]
    return {
        "date": day,
        "through": AS_OF,
        "version": pin["version"],
        "pack_sha256": pin["sha256"],
        "forecast": day > AS_OF,
        "general_verified": False,
        "preference_checked": False,
        "issue": None,
        "sources": [],
        "warnings": [],
        "comparison_pct": None,
    }


def _hold(note, reason):
    note["issue"] = reason
    return note


def _owned(function):
    """A returned record may be edited by a consumer. It never owns a cached government row."""

    @wraps(function)
    def owned(*args, **kwargs):
        return deepcopy(function(*args, **kwargs))

    return owned


@_owned
def australia(code, when, row, pref):
    data = pack("AU")
    day = when.isoformat()
    item = data["lines"][code]
    if item["annex"] != row:
        raise RuntimeError("Unexpected Australia Annex row")
    note = _note("AU", day)
    category = item["category"]
    prior = day < "2026-07-01"
    volume = item["volume"]
    note.update(
        category=category,
        description=item["description"],
        chapter=item["chapter"],
        volume=volume,
        row=item["initial_row" if prior else "row"],
        printed=item["initial_rate_text" if prior else "rate_text"],
        schedule16=item["schedule16"],
        annex_base_text=item.get("base_text"),
    )
    if day < data["dates"]["from"]:
        return _hold(note, "Before the Australian agreement took effect.")
    dates = data["dates"]
    sources = data["sources"]
    ref = note["sources"]
    comp = "au-cta25-" if prior else "au-cta-"
    edition = dates["original_schedule3" if prior else "latest_schedule3"]
    ref.append(
        _reference(
            sources[f"{comp}{volume}.docx"],
            f"Customs Tariff Act 1995 · Sch 3 · ch {item['chapter']} · {code} · {edition}",
        )
    )
    item16 = item["schedule16"]
    if item16:
        ref.append(
            _reference(
                sources["au-schedule16.html"],
                f"ABF · Schedule 16 · item {item16['item']} · {dates['working_schedule16']}",
            )
        )
    else:
        ref.append(_reference(sources[f"{comp}1.docx"], "Customs Tariff Act 1995 · s 16(1)(v), (4D)"))
    if item.get("removal") and day >= item["removal"]["effective"]:
        rem = item["removal"]
        note["free_from"] = rem["effective"]
        label = f"General duty removed · {rem['effective']}"
        if rem.get("serial"):
            label += f" · item {rem['serial']}"
        ref.append(_reference(sources[rem.get("act") or rem["source"]], label, rem.get("page")))
        if rem.get("working_tariff"):
            ref.append(_reference(sources[rem["working_tariff"]], "ABF · Chapter 37"))
    if category == "conflict":
        conflict = item["conflict"]
        ref.append(_reference(sources[conflict["source"]], "ABF · Chapter 90"))
        note["conflict"] = conflict
        return _hold(
            note,
            "Australian compilations show 5%. The ABF working tariff and period file show Free. Reconcile these sources before pricing.",
        )
    if category != "simple":
        other = item["other_charges"]
        source = other.get("indexation_source")
        if source:
            ref.append(_reference(sources[source], "ABF · indexed charges"))
        # Snapshot amounts can change with indexation. Never project them into a
        # different period or combine separate duty components automatically.
        if other.get("primary_period_start", AS_OF) <= day <= AS_OF:
            note["special_periods"] = other
        return _hold(
            note,
            {
                "excise": "Excise-equivalent or indexed duty applies. Confirm the unit, quantity, date and all rate components.",
                "mixed": "Mixed duty. Check the percentage and quantity alternatives on the source line.",
                "specific": "Specific duty. Confirm the charging unit, quantity and exchange rate.",
            }[category],
        )
    lookup = min(day, AS_OF)
    segment = next((s for s in item["history"] if s["start"] <= lookup <= s["end"]), None)
    if not segment:
        return _hold(note, "No statutory observation for that import date.")
    snapshot = sources[next(k for k in sources if k.startswith("TFRPSNAP"))]
    ref.append(_reference(snapshot, "ABF · Tariff Rate Period snapshot · " + dates["tariff_period_snapshot"]))
    note.update(
        observed=segment,
        comparison_pct=segment["general_pct"],
        general_verified=not note["forecast"],
        preference_checked=not note["forecast"],
        comparison_label="Australian general rate"
        if not note["forecast"]
        else "Last evidenced Australian general rate",
    )
    if note["forecast"]:
        note["warnings"].append(
            "Planning scenario using the last general rate and the published agreement stage. Recheck both at entry."
        )
    elif pref != segment["uae_pct"]:
        return _hold(note, "The agreement and the Australian rate for this period diverge.")
    if segment["dcs_pct"] is not None:
        note["alternative_pct"] = segment["dcs_pct"]
        ref.append(_reference(sources["au-ctr2004.pdf"], "Customs Tariff Regulations 2004 · Sch 1 Pt 4"))
        note["warnings"].append(
            "A separate DCS rate may apply. Verify its own origin test and actual importer treatment before attributing any gain to CEPA."
        )
    return note


def _notification(sources, name, page, table, serial):
    return _reference(
        sources[name], f"{name}-Customs · {table} · line {serial} · p. {page}", page, "notification"
    )


@lru_cache(maxsize=5)
def _india_book(edition):
    """Keep a reverse map of removed codes for guided reclassification."""
    data = pack("IN")
    sources = data["sources"]
    annual = "21/2025" if edition.endswith("2025") else "09/2026"
    tables = {k: v.copy() for k, v in data["tables"][annual].items()}
    changes = {}
    removed = {}
    for name, edits in sorted(data["changes"].items(), key=lambda kv: sources[kv[0]]["start"]):
        if not sources[annual]["start"] < sources[name]["start"] <= sources[edition]["start"]:
            continue
        for edit in edits:
            table, serial = edit["table"], edit["serial"]
            existing = tables[table].get(serial)
            amendment = _notification(sources, name, edit["page"], table, serial)
            if existing:
                entry = {
                    **existing,
                    **{k: v for k, v in edit.items() if k not in ("table", "serial", "page")},
                }
                for code in set(existing["codes"]) - set(entry["codes"]):
                    removed[code] = {
                        "codes": entry["codes"],
                        "effective": sources[name]["start"],
                        "original": _notification(sources, annual, existing["page"], table, serial),
                        "amendment": amendment,
                    }
            else:
                entry = {**edit, "inserted": name}
            tables[table][serial] = entry
            changes[table, serial] = (name, amendment)
    index = defaultdict(list)
    for table, rows in tables.items():
        for serial, entry in rows.items():
            source = entry.get("inserted", annual)
            change = changes.get((table, serial)) if source == annual else None
            for code in entry["codes"]:
                index[code].append((source, table, serial, entry, change))
    # If the new annual book still omits a previously removed code, preserve
    # the earlier Gazette's directions. Do not silently remap the item.
    if annual == "09/2026":
        _, _, previous = _india_book("25/2025")
        removed = {**previous, **removed}
    return tuple(sorted(index)), dict(index), {k: v for k, v in removed.items() if k not in index}


def _edition(day):
    sources = pack("IN")["sources"]
    dates = [(src["start"], k) for k, src in sources.items() if src["start"] <= min(day, AS_OF)]
    return max(dates)[1] if dates else None


def gazette_matches(prefix, when, limit=12):
    book = _edition(when.isoformat())
    if not book or not 2 <= len(prefix) <= 8:
        return None
    codes = _india_book(book)[0]
    lo, hi = bisect_left(codes, prefix), bisect_left(codes, prefix + ":")
    return {
        "edition": book,
        "through": AS_OF,
        "forecast": when.isoformat() > AS_OF,
        "codes": list(codes[lo : min(lo + limit, hi)]),
        "count": hi - lo,
    }


@_owned
def india_notice(code, day):
    name = _edition(day)
    if not name:
        return {}
    _, index, removed = _india_book(name)
    data = pack("IN")
    sources = data["sources"]
    rows = index.get(code, ())
    notices = []
    for source, table, serial, row, amendment in rows:
        info = {
            **row,
            "table": table,
            "serial": serial,
            "source": source,
            "effective": sources[source]["start"],
            "ref": _notification(sources, source, row["page"], table, serial),
        }
        if amendment:
            info.update(amendment=amendment[1], effective=sources[amendment[0]]["start"])
        if table == "III":
            info["pool_codes"] = sorted(
                c
                for c, entries in index.items()
                for _, t, _, r, _ in entries
                if t == "III" and r["pool"] == row["pool"]
            )
        notices.append(info)
    return {"notices": notices, "withdrawn": removed.get(code), "edition": name}


def _india_classification(note, code, day):
    found = india_notice(code, day)
    if not found:
        return
    note.update(found)
    withdrawn = found["withdrawn"]
    if withdrawn:
        note["sources"].extend([withdrawn["original"], withdrawn["amendment"]])
    for row in found["notices"]:
        note["sources"].append(row["ref"])
        if row.get("amendment"):
            note["sources"].append(row["amendment"])


def _ordinary_india(note, data, code, day):
    """Attach evidence even when a fresh classification has no historical 8-digit counterpart."""
    ordinary = data["ordinary"]
    history = data["ordinary_history"]
    sources = ordinary["sources"] | history["sources"]

    def cited(item):
        return _reference(sources[item["source"]], item["locator"], item["page"])

    active = next(
        (v for v in history["lines"].get(code, []) if v["start"] <= day and (not v["end"] or day < v["end"])),
        None,
    )
    record = active or ordinary["lines"].get(code)
    waiver = history["waivers"].get(code)
    if waiver and waiver["start"] <= day:
        note["sws_exempt_from"] = waiver["start"]
        note["sources"].extend(cited(waiver[k]) for k in ("original", "source"))
    elif active and active.get("waiver") and active["category"] != "conditional":
        note["sws_exempt_from"] = active["start"]
    if note.get("sws_exempt_from"):
        note["warnings"].append(
            "A social welfare surcharge exemption is recorded for this item. Check applicability before adding a levy."
        )
    if not record:
        return
    start = record["start"] or record["reference_date"]
    if day < start:
        return
    detail = {
        k: record[k]
        for k in ("category", "start", "standard_text", "locator", "reason", "page", "confirmation")
    }
    detail["reference_date"] = start
    detail["through_exclusive"] = record.get("end")
    note["ordinary"] = detail
    ref = note["sources"]
    ref.append(_reference(sources[record["source"]], record["locator"], record["page"]))
    check = record.get("confirmation")
    if check:
        title = (
            check.get("locator")
            or f"Ministry of Finance · Annex III · table {check['table']} · {check['serial']}"
        )
        ref.append(_reference(sources[check["source"]], title, check["page"]))
        if "declaration" in check:
            ref.append(
                _reference(
                    sources[check["declaration"]],
                    "Finance Bill 2025 · immediate effect",
                    check["declaration_page"],
                )
            )
    ref.extend(cited(item) for item in record.get("other_refs", ()))
    if record["category"] == "confirmed_applied":
        note.update(
            comparison_pct=record["general_pct"],
            general_verified=not note["forecast"],
            comparison_label="Indian basic customs duty"
            if not note["forecast"]
            else "Last evidenced Indian basic customs duty",
        )
        note["warnings"].append("Confirm current classification, any special exemptions and other charges.")
    elif record["category"] == "obsolete":
        note["withdrawn"] = {
            "codes": record.get("successors", ["76109021", "76109029"]),
            "effective": start,
            "amendment": cited(record),
        }
    elif record["category"] != "statutory_reference":
        note["comparison_pct"] = None


@_owned
def india(code, when, row, pref):
    note = _india(code, when, row, pref)
    return india_levy.annotate(note, pack("IN")["social_welfare"], code)


def _india(code, when, row, pref):
    day = when.isoformat()
    data = pack("IN")
    note = _note("IN", day)
    _india_classification(note, code, day)
    if row is None:
        _ordinary_india(note, data, code, day)
        note["category"] = "gazette_only"
        return _hold(note, "Confirm the current classification and its agreement counterpart before pricing.")
    item = data["annex"][code]
    note.update(
        category="annex",
        description=item["description"],
        annex=item,
        comparison_pct=row[3],
        comparison_label="Historical effective rate in Annex 2A",
    )
    _ordinary_india(note, data, code, day)
    if code in data["corrections"]:
        fix = data["corrections"][code]
        note.update(correction={"original": fix["existing"], "basis": fix["basis"]})
    if day < "2022-05-01":
        return _hold(note, "Before the India agreement took effect.")
    if note.get("withdrawn"):
        note["category"] = "withdrawn"
        return _hold(
            note,
            "This tariff item changed. Check the replacement classification and product description before pricing.",
        )
    notices = note.get("notices", [])
    simple = (
        len(notices) == 1 and notices[0]["table"] == "I" and notices[0]["description"].lower() == "all goods"
    )
    if simple:
        note["matches_stage"] = day <= "2027-03-31" and pref is not None and float(notices[0]["bcd"]) == pref
        note["preference_checked"] = not note["forecast"] and note["matches_stage"]
    if any(n["table"] == "III" for n in notices) or row[2] == "QUOTA":
        note["category"] = "quota"
        return _hold(
            note,
            "Verify importer allocation, remaining quota, applicable rates and conditions. No quota assumed.",
        )
    if row[2] == "EXC" and notices:
        note["category"] = "scope"
        return _hold(
            note,
            "The agreement exclusion and notification coverage need a description and classification check.",
        )
    if row[2] == "EXC":
        return _hold(note, "Excluded under this Annex line.")
    ordinary = note.get("ordinary")
    if ordinary and ordinary["category"] in ("conditional", "specific", "mixed"):
        note["category"] = ordinary["category"]
        return _hold(note, ordinary["reason"])
    if notices and not simple:
        levy = any(n["table"] == "II" for n in notices)
        note["category"] = "levy" if levy else "split"
        return _hold(
            note,
            "Review the additional levy and the exact Table II description."
            if levy
            else "Table I distinguishes the description or end use. Review it before calculating.",
        )
    if pref is None:
        return _hold(note, "No unambiguous percentage pair in the applicable agreement stage.")
    if note.get("edition") and not simple:
        note["category"] = "unmatched"
        return _hold(
            note,
            "No matching unqualified Table I line in the indexed notifications. Confirm the operative code and terms.",
        )
    if simple and day <= "2027-03-31" and float(notices[0]["bcd"]) != pref:
        return _hold(note, "Notification and agreement differ. Confirm the current rate and classification.")
    if note.get("comparison_pct") is not None and note["comparison_pct"] < pref:
        note["ordinary_lower"] = True
        note["warnings"].append(
            "Ordinary duty is below the scheduled CEPA rate. Do not pursue a higher rate."
        )
    if note["forecast"]:
        note["warnings"].append(
            "Future scenario. Confirm the operative notification and ordinary rate on entry."
        )
    elif not simple:
        note["warnings"].append(
            "Agreement stage only. The selected date precedes the indexed Indian notifications."
        )
    if (
        not note["general_verified"]
        and note.get("comparison_label") == "Historical effective rate in Annex 2A"
    ):
        note["warnings"].append(
            "Historical agreement comparator. Confirm ordinary BCD, levies and exemptions with the importer."
        )
    return note


@lru_cache(maxsize=1)
def india_checks():
    from cepa.schedules import TABLES

    count = 0
    for hs, rows in _india_book(_edition(AS_OF))[1].items():
        if len(rows) != 1 or rows[0][1] != "I" or rows[0][3]["description"].lower() != "all goods":
            continue
        item = corrected(hs, TABLES["IN"].get(hs))
        if item and item[4] and item[4][4] == float(rows[0][3]["bcd"]):
            count += 1
    return count


@_owned
def coverage(iso):
    if iso == "AU":
        return pack(iso)["coverage"]
    data = pack("IN")
    return {
        "classes": len(_india_book(_edition(AS_OF))[0]),
        "corrections": len(data["corrections"]),
        "ordinary": data["ordinary"]["coverage"],
        "ordinary_history": data["ordinary_history"]["coverage"],
        "social_welfare": india_levy.summary(data["social_welfare"]),
        "tables": {name: {k: len(v) for k, v in block.items()} for name, block in data["tables"].items()},
        "amendments": {k: len(v) for k, v in data["changes"].items()},
    }


@_owned
def register_sources(iso):
    data = pack(iso)
    if iso == "IN":
        return [
            {**src, "title": f"{name}-Customs · {src['start']}", "retrieved": AS_OF}
            for name, src in sorted(data["sources"].items(), key=lambda kv: kv[1]["start"])
            if name != "09/2026"
        ] + [
            {**v, "title": name, "file": name, "retrieved": AS_OF}
            for name, v in (data["ordinary"]["sources"] | data["ordinary_history"]["sources"]).items()
            if name not in ("annex2a.pdf", "india2026.pdf")
        ] + [
            {**v, "title": "SWS · "+v["label"], "file": name, "retrieved": AS_OF}
            for name,v in data["social_welfare"]["sources"].items()
            if name not in data["ordinary"]["sources"] and name not in data["ordinary_history"]["sources"]
        ]
    return [
        {**src, "title": name, "file": name, "retrieved": AS_OF}
        for name, src in data["sources"].items()
        if not name.endswith(".xlsx")
    ]


def guidance(result):
    """Same public qualifications in the desk, WhatsApp and market explorer."""
    note = result["import_duty"]
    category = note["category"]
    bits = []
    if note.get("ordinary_lower"):
        bits.append(
            [
                "Ordinary duty is lower. A negative difference is an extra cost. There is no CEPA saving at these rates.",
                "الرسم العادي أقل. الفرق السالب تكلفة إضافية ولا يوجد وفر تفضيلي بهذه النسب.",
            ]
        )
    if note.get("withdrawn"):
        item = note["withdrawn"]
        group = " · ".join(item["codes"])
        if group:
            bits.append(
                [
                    f"The amended entry lists {group} from {item['effective']}. Confirm the exact replacement with your importer.",
                    f"يورد التعديل الرموز {group} ابتداءً من {item['effective']}. أكد الرمز البديل بدقة مع المستورد.",
                ]
            )
        else:
            bits.append(
                [
                    f"The original serial was omitted from {item['effective']}. Obtain the current item from the importer.",
                    f"حُذف البند الأصلي اعتباراً من {item['effective']}. اطلب البند الحالي من المستورد.",
                ]
            )
    if note.get("free_from"):
        bits.append(
            [
                f"General duty has been Free since {note['free_from']}. The old agreement base cannot support a new saving.",
                f"الرسم العام معفى منذ {note['free_from']}. لا يمكن اعتبار النسبة القديمة في الاتفاقية وفراً جديداً.",
            ]
        )
    if note.get("sws_exempt_from") or note.get("sws",{}).get("state") in {"waived","conditional","review"}:
        bits.append(india_levy.guidance(note))
    if note.get("alternative_pct") is not None:
        pct = note["alternative_pct"]
        bits.append(
            [
                f"Another route (DCS) lists {pct:g}%. Confirm separate eligibility and the importer’s actual alternative before counting a saving.",
                f"يورد نظام DCS المنفصل نسبة {pct:g}٪. تحقق من الأهلية المستقلة والمعاملة البديلة للمستورد قبل احتساب الوفر.",
            ]
        )
    notices = note.get("notices", [])
    if notices:
        if len(notices) == 1 and notices[0]["table"] == "III":
            row = notices[0]
            qty = row["quantity"].split(" for ")[0].split(" of ")[0]
            count = len(row["pool_codes"])
            bits.append(
                [
                    f"Table III lists {qty} across {count} item(s). In quota from {row['effective']}, BCD {row['bcd']}% and AIDC {row['aidc']}%. Ask for dated allocation and the unused balance.",
                    f"يورد الجدول الثالث {qty} ضمن {count} بند. داخل الحصة من {row['effective']} يبلغ الرسم الأساسي {row['bcd']}٪ والرسم الإضافي {row['aidc']}٪. اطلب إثبات التخصيص المؤرخ والرصيد المتبقي.",
                ]
            )
        elif any(x["table"] == "II" for x in notices):
            bits.append(
                [
                    "Table II lists basic duty and a separate levy. Check the description, unit, configuration and conditions.",
                    "يسرد الجدول الثاني الرسم الأساسي ورسماً إضافياً. راجع الوصف والوحدة والتجهيز والشروط.",
                ]
            )
        elif len(notices) > 1 or notices[0]["description"].lower() != "all goods":
            bits.append(
                [
                    "This code has a product description or end-use restriction. Check the exact line with the importer.",
                    "لهذا الرمز قيد مرتبط بوصف المنتج أو بالاستخدام النهائي. راجع البند مع المستورد.",
                ]
            )
    ordinary = note.get("ordinary")
    if ordinary:
        charge = ordinary["standard_text"]
        if category == "conditional" and result["code"] != "39076110":
            bits.append(
                [
                    "The exemption is limited by description or use. Confirm the exact goods with the importer before comparing.",
                    "يرتبط الإعفاء بوصف أو استخدام محدد. أكد تفاصيل البضاعة مع المستورد قبل المقارنة.",
                ]
            )
        elif category == "conditional":
            bits.append(
                [
                    "If polyester chips qualify for the 5% ordinary exemption, the old 7.5% reference would overstate the benefit. Confirm the exact material.",
                    "إذا انطبق الإعفاء العادي بنسبة 5٪ على رقائق البوليستر فإن مرجع 7.5٪ يبالغ في الوفر. أكد نوع المادة.",
                ]
            )
        elif category == "mixed" and "115" in (charge or ""):
            bits.append(
                [
                    "Ordinary duty uses the higher of 20% or INR 115 per kg. Ask for weight and the customs exchange basis.",
                    "يُطبق الأعلى من 20٪ أو 115 روبية هندية للكيلوغرام. اطلب الوزن وسعر الصرف المعتمد جمركياً.",
                ]
            )
        elif (
            ordinary["category"] == "confirmed_applied"
            and note.get("comparison_pct") != result.get("annex_base_pct")
            and result.get("annex_base_pct") is not None
        ):
            bits.append(
                [
                    f"The Indian basic duty reference changed from the Annex figure. The source from {ordinary['start']} lists {charge}.",
                    f"يختلف مرجع الرسم الأساسي الهندي عن قيمة الملحق. يورد المصدر في {ordinary['start']} المعدل {charge}.",
                ]
            )
        if result["code"] == "48239090" and ordinary["category"] == "confirmed_applied":
            bits.append(["Kites have a separate item, 48239040.", "للطائرات الورقية بند منفصل هو 48239040."])
        if result["code"] == "33049990":
            bits.append(
                [
                    "Check the residual classification. Face creams and moisturising lotions have separate items.",
                    "تأكد من تصنيف البند المتبقي. لكريمات الوجه ومستحضرات الترطيب بنود مستقلة.",
                ]
            )
    if category == "scope":
        bits.append(
            [
                "An agreement exclusion overlaps a notice. Reconcile the descriptions before relying on either.",
                "يتداخل استثناء في الاتفاقية مع الإخطار. تحقق من الوصفين قبل الاعتماد على أي منهما.",
            ]
        )
    if category == "conflict":
        bits.append(
            [
                "The Act compilations show 5%. The ABF tariff and rate file show Free. Confirm the operative duty with Customs.",
                "تعرض نسخ القانون نسبة 5٪ بينما يعرض ملف التعرفة الأسترالية إعفاءً. أكد الرسم النافذ مع الجمارك.",
            ]
        )
    if category in ("excise", "mixed", "specific"):
        bits.append(
            [
                "Check quantity, charging unit, date and all rate components. A percentage alone is insufficient.",
                "راجع الكمية ووحدة الرسم والتاريخ وكل مكونات التعرفة. لا تكفي النسبة المئوية وحدها.",
            ]
        )
    if category == "unmatched":
        bits.append(
            [
                "No unqualified matching Table I item. Confirm the operative code, date and terms.",
                "لا يوجد تطابق غير مشروط في الجدول الأول. أكد البند النافذ والتاريخ والشروط.",
            ]
        )
    if note["forecast"]:
        bits.append(
            [
                f"Planning only. Sources checked through {AS_OF}. Confirm the import rules and rates on entry.",
                f"للتخطيط فقط. تمت مراجعة المصادر حتى {AS_OF}. أكد القواعد والمعدلات عند الاستيراد.",
            ]
        )
    if (
        result["country"] == "IN"
        and result["comparison_supported"]
        and note["comparison_label"] == "Historical effective rate in Annex 2A"
    ):
        bits.append(
            [
                "The reference is historical. Confirm the ordinary basic duty, levies and exemptions before quoting.",
                "النسبة المرجعية تاريخية. تأكد من الرسم الأساسي العادي والرسوم الإضافية والإعفاءات قبل التسعير.",
            ]
        )
    return bits


def basis(note):
    """Stable key for a conditional comparison. Preserve it in dated snapshots."""
    if not note or note.get("issue") or note.get("comparison_pct") is None:
        return "review"
    if note.get("forecast"):
        return "forecast"
    if note.get("general_verified") and note.get("preference_checked"):
        return "dated"
    return "historical"


def basis_text(code):
    """Use a short, bilingual qualifier in handoffs, including older cases."""
    return {
        "historical": ("Historical comparison", "مقارنة تاريخية"),
        "dated": ("Dated duty comparison", "مقارنة رسوم مؤرخة"),
        "forecast": ("Forecast using last evidence", "توقع وفق آخر الأدلة"),
    }.get(code, ("Review required", "تجب المراجعة"))


def primary_source(note):
    """Lead with the operative classification, amendment or quota notice."""
    if note.get("withdrawn"):
        return note["withdrawn"]["amendment"]
    for row in note.get("notices", ()):
        if row.get("amendment"):
            return row["amendment"]
    if note.get("notices"):
        return note["notices"][0]["ref"]
    if note.get("ordinary"):
        title = note["ordinary"]["locator"]
        for item in note["sources"]:
            if item["label"] == title:
                return item
    return note["sources"][0]
