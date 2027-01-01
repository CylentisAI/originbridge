"""Jordan-bound UAE goods. Separate the declaration, origin and duty questions.

A national heading can support a production test even when the ten-digit
historical tariff subdivision is unresolved. The converse is unsafe: never
turn a classification lead, GAFTA column or simulator result into a rate pair.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import date
from functools import lru_cache
import re

from cepa import jordan_gazette as jo
from cepa import national_data as db


FILE = "jo-shipment.json"
SHA256 = "3826972321d67fff2b5e557a070f9753624326a3adf27ae919833f1a17e33ee6"
_RECORD = db.checked(FILE, SHA256)
if (_RECORD["partner"] != "JO" or _RECORD["direction"] != "AE exports" or _RECORD["schema"] != 1
        or _RECORD["effective_on"] is not None or _RECORD["apply_rate"] is not False
        or _RECORD["crosswalk"] is not False or _RECORD["observed"] != "2026-12-30"
        or len(_RECORD["items"]) != 185 or len(_RECORD["sources"]) != 49):
    raise RuntimeError("Check the Jordan public observation release.")


# Both the apparent and actual neighbouring items must stay on review. The
# published anomalies include a displaced heading and a duplicate fish code.
_UNCERTAIN = {"030357", "030457", "210120", "210220", "721310", "844159", "854159"}


def _source(layer, doc, row, code):
    return {
        "title": f"Jordan Customs · {layer} · {code} · search {doc['query']} · row {row}",
        "url": doc["source_url"],
        "sha256": doc["sha256"],
        "observed_at": doc.get("observed_at") or doc["checked"],
        "page": None,
    }


def _item(code, info, duty, sources):
    return dict(
        code=code, label_ar=info["label_ar"], label_en=info.get("label_en"), unit=info["unit"],
        display_duty=duty, observed_at=max(x["observed_at"] for x in sources), sources=sources,
        apply_rate=False, effective_on=None, agreement_display=jo._display(code) if code in jo.REG["displays"] else None,
    )


@lru_cache(maxsize=1)
def _register():
    out = {}
    for entries in db.JORDAN.values():
        for entry in entries:
            code = entry["code"]
            view = entry["integrated"]
            sources = [
                _source("ASYCUDA", entry, entry["row"], code),
                _source("Integrated Tariff", view, view["row"], code),
            ]
            out[code] = _item(code, entry, view["display_duty"], sources)
    for code, entry in db.JO_CANDIDATES["items"].items():
        docs = db.JO_CANDIDATES["sources"][code[:6]]
        a, b = entry["rows"]
        sources = [
            _source("ASYCUDA", docs[0], a, code),
            _source("Integrated Tariff", docs[1], b, code),
        ]
        out[code] = _item(code, entry, entry["display_duty"], sources)
    if len(out) != 93 or any(not re.fullmatch(r"[0-9]{11}", c) for c in out):
        raise RuntimeError("Review the national Jordan declaration register")
    for code, (label, gloss, unit, duty, first, row, second, slot) in _RECORD["items"].items():
        if (not re.fullmatch(r"[0-9]{11}", code) or bool(gloss) == (code in out)
                or code in out and [out[code][k] for k in ("label_ar", "unit", "display_duty")] != [label, unit, duty]):
            raise RuntimeError("Jordan public registers disagree on an item, description, unit or duty field")
        sources = []
        for idx, n in ((first, row), (second, slot)):
            ref = _RECORD["sources"][idx]
            sources.append({**ref, "page": None, "title": f"{ref['title']} · row {n} · {code}"})
        if code in out:
            # Retain earlier receipts as distinct observations, never effective periods.
            gloss = out[code]["label_en"]
            sources.extend(out[code]["sources"])
        out[code] = _item(code, dict(label_ar=label, label_en=gloss, unit=unit), duty, sources)
    if len(out) != 245:
        raise RuntimeError("Jordan declaration coverage changed")
    return out


def codes():
    """Verified exact ASYCUDA and Integrated Tariff codes, including held items."""
    return tuple(sorted(_register()))


@lru_cache(maxsize=1)
def _families():
    printed, national = defaultdict(list), defaultdict(list)
    for code in jo._index():
        printed[code[:4]].append(code)
        printed[code[:6]].append(code)
    for code in codes():
        national[code[:6]].append(code)
    return dict(printed), dict(national)


def _heading(code, members):
    """Use only the common heading test. No suffix or tariff conversion."""
    if not members or code[:6] in _UNCERTAIN or code.startswith("22"):
        return None
    rule = jo._rule(code)
    if not rule or rule["partial"]:
        return None
    for key in members:
        rows = jo._index()[key]
        if (len(key) != 10 or len(rows) != 1 or key[:6] in _UNCERTAIN
                or "JD/" in rows[0][5] or jo._rule(key) != rule):
            return None
    return rule


def _summary(day, claim, rule, code):
    if claim["timing"] != "observed":
        return list(claim["summary"])
    if rule is None or rule["partial"]:
        return [
            "Confirm the precise goods, tariff subdivision and product rule with Jordan Customs before screening origin or pricing.",
            "أكد السلعة بالتحديد وبند التعريفة وقاعدة المنتج لدى الجمارك الأردنية قبل فحص المنشأ أو التسعير.",
        ]
    if len(code) == 11:
        return [
            "The two Customs registers identify this declaration item. The heading has one origin test. Confirm classification, exclusions and the dated assessment before pricing.",
            "يتطابق بند البيان في سجلّي الجمارك وتوجد قاعدة منشأ واحدة للبند. أكّد التصنيف والاستثناءات والتقييم المؤرّخ قبل التسعير.",
        ]
    return [
        "The agreement item supports origin review. Confirm the eleven-digit declaration, exclusions and applicable duties. A zero GAFTA duty leaves no extra customs duty for CEPA to remove.",
        "يتيح بند الاتفاقية فحص المنشأ. أكّد رمز البيان من 11 رقماً والاستثناءات والرسوم السارية. إذا كان رسم المنطقة العربية الكبرى صفراً فلا يبقى رسم جمركي إضافي لتزيله الشراكة.",
    ]


def _day(on):
    if type(on) is date:
        return on.isoformat()
    if isinstance(on, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", on):
        return date.fromisoformat(on).isoformat()
    raise ValueError("Enter the Jordanian declaration date as YYYY-MM-DD.")


def lookup(code: str, on: date | str):
    """Return the exact observed evidence, or None for an unknown identifier.

    Related codes share HS6 only. This is not a legal correlation table. All
    dates are declaration dates. Observations have no implied effective date.
    """
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{9,11}", code):
        return None
    day = _day(on)
    declaration = _register().get(code)
    published = jo.detail(code, day)
    if not declaration and not published:
        return None
    printed, national = _families()
    lines = published["lines"] if published else []
    claim = published["claim"] if published else jo._claim(day)
    related = (printed if declaration else national).get(code[:6], [])
    sources = [
        jo._gazette(10, "Articles 2.3–2.4 · GAFTA, exclusions and nomenclature"),
        jo._source(jo.REG["documents"]["jc-declaration"], 8, "Jordan ASYCUDA · fields 33, 34 and 36"),
        jo._source(jo.REG["documents"]["jc-declaration"], 28, "Jordan ASYCUDA · origin and preference"),
        jo._source(jo.REG["documents"]["zci-28-attached"], 2, "Jordan Customs Circular 28/2025"),
        jo._source(jo.AGREEMENTS),
        jo._gazette(45, "Article 7.14 · free zones"),
        jo._source(jo.REG["documents"]["regional-guide"], 82),
        jo._gazette(50, "Article 7.25 · claim on import"),
    ]
    if declaration:
        members = printed.get(code[:4], [])
        rule = _heading(code, members) if related else None
        sources[:0] = declaration["sources"]
        if declaration["agreement_display"]:
            sources.append(declaration["agreement_display"]["source"])
        sources.extend(jo._gazette(p, f"Annex 2A · heading {code[:4]}") for p in sorted(
            {row[3] for key in members for row in jo._index()[key]}
        ))
    else:
        rule = published["rule"] if len(lines) == 1 and "JD/" not in lines[0]["mfn"] else None
        sources[:0] = [row["source"] for row in lines]
    if rule:
        sources.extend(rule["sources"])
    illustrations = []
    example = _RECORD["illustration"]
    if code == example["code"]:
        illustrations.append(example)
        sources.append({**example["check"], "page": None})
        sources.extend({**trial["source"], "page": None} for trial in example["estimates"])
    origin_only = bool(rule and not rule["partial"] and claim["timing"] == "observed"
                       and any(a["kind"] == "shift" for a in rule["alternatives"]))
    holds = ["confirm_classification", "confirm_exclusions", "ordinary_duty_on_declaration",
             "independent_gafta_eligibility", "other_charges"]
    if claim["timing"] != "observed":
        holds.append(claim["timing"])
    if not rule or rule["partial"]:
        holds.append("product_scope")
    elif not origin_only and claim["timing"] == "observed":
        holds.append("manual_product_test")
    claim["classification_field"] = 33
    claim["origin_field"] = 34
    result = dict(
        code=code, date=day, format="declaration" if declaration else "agreement",
        agreement=lines, declaration=declaration, related=related, claim=claim, rule=rule,
        pair=None, origin_only=origin_only, holds=holds, sources=sources,
        summary=_summary(day, claim, rule, code), illustrations=illustrations,
        crosswalk=False, apply_rate=False, selected_code=None,
    )
    return deepcopy(result)


def supports_projection(record, prior, current, previous):
    """Carry only a pinned origin rule for the same item, never a duty or a suffix.

    The general catalogue's 'unchecked' concerns the row-level tariff review.
    The independently cross-read Gazette has separate origin evidence. Test
    it against the earlier date and the original source, even for a spot check.
    The caller also verifies the policy version, exact line hash, forecast
    horizon, controls and unchanged product rule.
    """
    code = record["code"]
    if (record.get("direction") != "AE exports" or record.get("corridor") != "UAE-JO"
            or prior["shipment_scope"] != "origin_only" or prior["as_of"] != jo.REG["observed"]
            or record["as_of"] <= prior["as_of"] or prior["code"] != code
            or record["display_code"] != code or record["state"] != prior["state"]
            or record.get("source_sha256") != prior.get("source_sha256")
            or record.get("source_url") != prior.get("source_url")
            or (previous.get("claim") or {}).get("timing") != "observed"
            or (current.get("claim") or {}).get("timing") != "future_review"
            or not current.get("rule") or current["rule"].get("partial") is not False
            or current.get("apply_rate") is not False or current.get("crosswalk") is not False
            or current.get("selected_code") is not None or current.get("pair") is not None
            or record.get("preference_pct") is not None or record.get("general_comparison_supported")):
        return False
    if record["state"] == "portal":
        # A declaration remains independent of the ten-digit agreement table.
        return (len(code) == 11 and record["exact"] is False and current.get("format") == "declaration"
                and previous.get("origin_only") is True
                and current.get("declaration") == previous.get("declaration")
                and current == lookup(code, record["as_of"]))
    lines = current.get("lines") or ()
    if (record["state"] not in {"unchecked", "stage_review"} or not record["exact"]
            or len(code) != 10 or len(lines) != 1 or lines != previous.get("lines")
            or record.get("review") != prior.get("review")):
        return False
    line = lines[0]
    return (line["code"] == code and line["uae_page"] == record.get("page")
            and record["source_sha256"] == jo.UAE["sha256"]
            and line["source"]["sha256"] == jo.GAZETTE["sha256"]
            and not any("JD/" in line[field] or "%" in line[field] for field in ("mfn", "gafta"))
            and current == jo.detail(code, record["as_of"]))
