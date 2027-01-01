"""Second image reading of PMK 87/2023. Confirmation concerns transcription alone.

The UAE-origin rule, line selection, customs registration, effective rate and
quota allocation must be established separately. No rates are applied here.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from functools import lru_cache

from cepa import national_data as db

FILE = "id-periods.json.gz"
ENTRY = date(2023, 9, 1)
READING = "ca34a9fd6f43c7a0c505f5178bf418121e4b377c858dc1ea08200ef1f8fee460"


def pins():
    return {FILE: db.MANIFEST["checks"][FILE]}


def _require(condition):
    if not condition:
        raise RuntimeError("Mismatched Indonesian period evidence")


def _number(v):
    if v in ("MFN", "M"):
        return "MFN"
    if v in ("M50", "50% MFN"):
        return "50% MFN"
    return Decimal(str(v))


def _matches(a, b):
    return len(a) == len(b) == 11 and all(_number(x) == _number(y) for x, y in zip(a, b))


def _unpack(data):
    def decode(records, index):
        for item in records:
            position = item[index]
            _require(
                isinstance(position, int)
                and not isinstance(position, bool)
                and 0 <= position < len(data["profiles"])
            )
            yield [*item[:index], data["profiles"][position], *item[index + 1 :]]

    capture = {k: data[k] for k in ("headrefs", "source", "pool3")}
    capture["entries"] = list(decode(data["entries"], 4))
    capture["quota"] = list(decode(data["quota"], 5))
    _require(db.digest(capture) == data["reading_sha256"] == READING)
    return capture


def _quotas(capture):
    records, totals = {}, {}
    shared = defaultdict(list)
    first, annuals = capture["pool3"]
    totals["pool3"] = (annuals[0], [first, *annuals[1:]])
    for item in capture["quota"]:
        page, group, _, serial, code, marks, *kg = item
        pool = kg[-1] if kg[-1].startswith("pool") else code
        if len(kg) >= 2:
            annual, partial = map(int, kg[:2])
            totals[pool] = (annual, [partial] + [annual] * 9 + [annual if group == 2 else None])
        shared[pool].append(code)
        record = db.ID_TERMS["lines"][code]
        _require(
            (page, group, int(serial)) == (record["page"], record["group"], record["serial"])
            and _matches(marks, record["in"])
            and record["out"] == ("MFN" if group == 2 else "50% MFN")
        )
        records[code] = item
    _require(records.keys() == db.ID_TERMS["lines"].keys() and len(totals) == len(shared) == 56)
    for pool, codes in shared.items():
        per_line = {db.ID_TERMS["lines"][code]["pool"] for code in codes}
        _require(len(per_line) == 1)
        pool_id = per_line.pop()
        prior = db.ID_TERMS["pools"][pool_id]
        nominal, amounts = totals[pool]
        # The last three years and the 2033 release in table 3.2 continue on p.497.
        volume_pages = {496, 497} if pool == "pool3" else set()
        pages = sorted({records[k][0] for k in codes} | volume_pages)
        _require(
            sorted(codes) == sorted(prior["codes"])
            and prior["kg"] == amounts
            and sorted(prior["pages"]) == pages
        )
        for code in codes:
            records[code] = (records[code], pool_id, codes, nominal, amounts, pages)
    return records


@lru_cache(maxsize=1)
def _edition():
    data = db.checked(FILE, pins()[FILE])
    source = db.ID_STAGING["sources"]["pmk87"]
    required = {
        k: db.MANIFEST["checks"][k] for k in ("id-customs-v1.json", "id-allocations.json", "id-staging.json")
    }
    required["ID.json.gz"] = db.MANIFEST["markets"]["ID"]["sha256"]
    _require(
        data["schema"] == 1
        and data["direction"] == "AE to ID"
        and data["bindings"] == required
        and data["source"] == source["sha256"] == db.ID_TERMS["source_sha256"]
        and data["url"] == source["url"]
        and data["start"] == db.ID_TERMS["entry"] == ENTRY.isoformat()
    )
    capture = _unpack(data)
    prior = {item[0]: item for item in db._rows("ID")}
    alts = db.checked("id-customs-v1.json", required["id-customs-v1.json"])["splits"]
    children = {a["serial"]: (k, a) for k, v in alts.items() for a in v["alternatives"]}
    lines, branches, quotas = {}, defaultdict(list), _quotas(capture)
    methods = Counter()
    numeric = mfn = 0
    for item in capture["entries"]:
        page, _, serial, code, marks, checks, _ = item
        _require(len(marks) == len(checks) == 11 and set(checks) <= {"W", "D", "V"})
        if not serial.isdecimal():
            parent, term = children.pop(serial)
            _require(parent == code and term["page"] == page and _matches(marks, term["rates"]))
            branches[code].append(item)
            continue
        _, prior_page, _, label, rates, kind = prior.pop(code)
        _require(page == prior_page and int(serial) == len(lines) + 1)
        if marks[0] == "S":
            _require(
                kind == "split"
                and label == "SPLIT"
                and not rates
                and alts[code]["serial"] == int(serial)
                and alts[code]["page"] == page
            )
        elif marks[0].startswith("Q"):
            rec = quotas[code][0]
            tag = marks[0]
            _require(
                kind == "quota"
                and label == "SPECIAL-" + tag[1]
                and not rates
                and rec[1] == int(tag[1])
                and rec[3] == serial
                and marks == [tag] * 10 + ([tag] if tag == "Q2" else ["0"])
            )
        else:
            _require(kind in ("scan", "transcribed", "checked_scan") and _matches(marks, rates))
            methods.update(checks)
            if marks[0] == "M":
                mfn += len(marks)
            else:
                numeric += len(marks)
        lines[code] = item
    _require(
        len(lines) == 11_414
        and not children
        and len(prior) == 63
        and all(item[5] == "locator" and not item[4] for item in prior.values())
    )
    ordinary = len(lines) - len(branches) - len(quotas)
    confirmed = methods["W"] + methods["D"] + methods["V"]
    _require(confirmed == numeric + mfn == ordinary * 11)
    stats = {
        "period_lines": len(lines),
        "period_ordinary_lines": ordinary,
        "period_cells": numeric + mfn,
        "period_confirmed": confirmed,
        "period_unresolved": ordinary * 11 - confirmed,
        "period_numeric_cells": numeric,
        "period_mfn_cells": mfn,
        "period_visual_matches": methods["V"] + methods["D"],
        "period_optical_matches": methods["W"],
        "period_split_markers": len(branches) * 11,
        "period_split_cells": sum(len(items) * 11 for items in branches.values()),
        "period_quota_main_cells": len(quotas) * 11,
        "period_quota_in_cells": len(quotas) * 11,
        "period_quota_out_terms": len(quotas),
        "period_quota_pools": len({v[1] for v in quotas.values()}),
        "period_excluded_locators": len(prior),
    }
    return lines, branches, quotas, stats


def coverage():
    """period_cells covers ordinary lines only. Other controls are separate."""
    return dict(_edition()[3])


def _display(token):
    if token in ("M", "M50", "S"):
        return {"M": "MFN", "M50": "50% MFN", "S": "SPLIT"}[token]
    if token.startswith("Q"):
        return "TRQ " + token[1]
    return (token if "." in token else token + ".0") + "%"


def _line(item, index, kind):
    page, row, serial, code, marks, checks, identifier = item
    series = [_display(t) for t in marks]
    methods = ["visual_match" if kind == "subentry" or x != "W" else "optical_match" for x in checks]
    return {
        "code": code,
        "serial": serial,
        "kind": kind,
        "page": page,
        "row": row,
        "identity_basis": identifier,
        "index": index,
        "column": 5 + index if index is not None else None,
        "status": "corroborated" if index is not None else "before_entry",
        "observed": series[index] if index is not None else None,
        "confirmed": index is not None,
        "series": series,
        "dispositions": methods,
        "reviewed": len(methods),
        "unresolved": 0,
    }


def _quota(item, index):
    (page, group, row, serial, _, marks, *_), pool, codes, nominal, kg, pages = item
    rates = [_display(t) for t in marks]
    no_quota = index == 10 and group != 2
    active = index is not None and not no_quota
    out = "MFN" if group == 2 else "50% MFN"
    return {
        "group": group,
        "page": page,
        "row": row,
        "serial": serial,
        "pool": pool,
        "pool_codes": list(codes),
        "pool_pages": list(pages),
        "shared": len(codes) > 1,
        "in_series": rates,
        "out": out,
        "no_quota": no_quota,
        "in_quota": rates[index] if active else None,
        "out_quota": out if active else None,
        "kg": kg[index] if active else None,
        "kg_series": list(kg),
        "full_annual_kg_2023": nominal,
        "confirmed": index is not None,
        "reviewed": len(marks),
        "unresolved": 0,
        "dispositions": ["visual_match"] * len(marks),
        "allocation_confirmed": False,
    }


def _cite(page):
    primary = db.ID_STAGING["sources"]["pmk87"]
    return {
        "title": "Indonesia · PMK 87/2023",
        "url": primary["url"] + f"#page={page}",
        "sha256": primary["sha256"],
        "page": page,
    }


def detail(code: str, when: date):
    """Check a printed eight-digit entry. No fuzzy matches or candidate-only lines."""
    if type(when) is not date:
        raise ValueError("A customs registration date is required.")
    if not isinstance(code, str) or len(code) != 8 or not code.isascii() or not code.isdigit():
        return None
    lines, children, quotas, _ = _edition()
    if code not in lines:
        return None
    index = None if when < ENTRY else min(10, when.year - 2023)
    kind = "quota" if code in quotas else "split" if code in children else "ordinary"
    result = _line(lines[code], index, kind)
    parts = [_line(alt, index, "subentry") for alt in children.get(code, ())]
    quota = _quota(quotas[code], index) if code in quotas else None
    pages = [result["page"], *(v["page"] for v in parts)]
    if quota:
        pages += [quota["page"], *quota["pool_pages"]]
    return {
        **result,
        "splits": parts,
        "quota": quota,
        "reading_sha256": READING,
        "scope": "transcription_only",
        "origin_confirmed": False,
        "sources": [_cite(p) for p in dict.fromkeys([*pages, 3, 4, 5])],
    }


def guidance(record):
    if not record:
        return (
            "No matching printed entry. Keep the rate on hold.",
            "لم نعثر على بند مطبوع مطابق. أبقِ الرسم قيد المراجعة.",
        )
    if record["index"] is None:
        return (
            "PMK 87 took effect on 1 September 2023. Check the customs registration date.",
            "سَرَى القرار PMK 87 في 1 سبتمبر 2023. تحقّق من تاريخ تسجيل البيان الجمركي.",
        )
    en = "A separate reading matched all 11 printed periods. Origin and applicable duty still need evidence."
    ar = "طابقت قراءة مستقلة الفترات الإحدى عشرة المطبوعة. لا يزال المنشأ والرسم المطبّق بحاجة إلى إثبات."
    if record["splits"]:
        en += " Confirm which subentry describes the goods."
        ar += " تحقّق من البند الفرعي الذي يصف السلعة."
    elif record["quota"] and not record["quota"]["no_quota"]:
        en += " The printed quota does not establish availability or an allocation."
        ar += " الحصة المطبوعة لا تثبت توافرها أو تخصيصها."
    return en, ar
