"""Türkiye's published main import rates and origin terms for UAE goods.

The 2026 lists provide BAE and DÜ columns in the same publication. The
historical 2022 offer is evidence of the concession, never the current
counterfactual. İGV and other measures are separate and are never added
to, or inferred from, an ordinary or preferential main-duty percentage.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as db, national_rates as rates

ENTRY = date(2023, 9, 1)
FIRST = date(2026, 8, 27)
LAST = date(2026, 12, 29)  # end of evidence window, not expiry
PINS = {
    "tr-sources.json": "1dba515145651ef799d560ab91b4e5adf1ac609437e2ebfd23f62e7d90047846",
    "tr-checked.json.gz": "2069e70e8f12848daceaa8479bca9f1291793b73ef4ffeb424c0a02d594ef18f",
}
REGISTRY = db.checked("tr-sources.json", PINS["tr-sources.json"])
MANUAL = {code: x for (code, _), x in db.CHECKS["TR"].items()}


def pins():
    current = {k: v for k, v in db.MANIFEST["checks"].items() if k.startswith("tr-")}
    if current != PINS:
        raise RuntimeError("Türkiye evidence edition is not pinned")
    return dict(current)


def references():
    from cepa.import_surveillance import SOURCE
    return deepcopy([v for k, v in REGISTRY["sources"].items() if k != "main"] + [SOURCE])


def _source(key, page=None, title=None):
    ref = REGISTRY["sources"][key]
    url = ref["url"]
    if ref["pages"]:
        if type(page) is not int or not 1 <= page <= ref["pages"][-1]:
            raise ValueError("Out-of-range Turkish source page")
        url += "#page=" + str(page)
    return {"title": title or ref["title"], "url": url, "page": page, "sha256": ref["sha256"]}


def _percent(cell):
    if re.fullmatch(r"[0-9]{1,4}(?:[.,][0-9]{1,5})?%?", cell):
        return Decimal(cell.rstrip("%").replace(",", "."))
    return None


@lru_cache(maxsize=1)
def _book():
    release = pins()
    book = db.checked("tr-checked.json.gz", release["tr-checked.json.gz"])
    signature = dict(schema=1, direction="AE-TR", first=FIRST.isoformat(), last=LAST.isoformat(),
                     entry=ENTRY.isoformat())
    if (any(obj[k] != v for k, v in signature.items() for obj in (book, REGISTRY))
            or book["index_sha256"] != db.MANIFEST["markets"]["TR"]["sha256"]
            or book["source_sha256"] != release["tr-sources.json"]
            or db.REVIEWS["TR"]["entry"] != ENTRY.isoformat()
            or any(REGISTRY["sources"]["main"][k] != v for k, v in db.SOURCES["TR"]["sources"][0].items())
            or len(book["psr"]) != 359 or len(REGISTRY["pools"]) != 21 or len(book["scopes"]) != 2263
            or len(REGISTRY["july"]) != 104):
        raise RuntimeError("Inconsistent Turkish import registers")
    seen = set()
    for code, locator, base, mode, annual, flag in db._rows("TR"):
        item = book["items"].get(code)
        if not item or code in seen or mode or base:
            raise RuntimeError("Inconsistent Turkish main-duty row")
        part, name, row, ae, _, note, *_ = item["main"]
        parsed = _percent(ae)
        series = [] if parsed is None else [str(parsed)]
        if (series != annual or locator != f"{part} · {name} · {row}"
                or bool(flag) != bool(note or not series or part in {"III", "IV"})):
            raise RuntimeError("Inconsistent Turkish primary cells")
        seen.add(code)
    if (len(seen) != len(book["items"]) or len(seen) != 15749 or not MANUAL.keys() <= seen
            or sum("extra" in v for v in book["items"].values()) != 4618
            or sum("origin_quota" in v for v in book["items"].values()) != 160):
        raise RuntimeError("Inconsistent Turkish publication coverage")
    return book


def matches(prefix, on, limit=8):
    if not (FIRST <= on <= LAST and isinstance(prefix, str) and re.fullmatch("[0-9]{0,12}", prefix)):
        return [], 0
    keys = [k for k in _book()["items"] if k.startswith(prefix)]
    return keys[:max(0, limit)], len(keys)


def label(code):
    if not isinstance(code, str):
        return None
    if code in MANUAL:
        return MANUAL[code]["label"]
    if code in REGISTRY["july"]:
        return REGISTRY["july"][code][1]
    item = _book()["items"].get(code)
    if not item or "catalog" not in item:
        return None
    _, title, _, group = item["catalog"]
    leaf = title.lstrip(" -–")
    if group is not None and leaf.casefold().strip(":") in ("diğerleri", "diğer", "aksam ve parçalar"):
        return _book()["headings"][group][2].rstrip(":") + " · " + leaf
    return leaf


def _catalog(code, item):
    if code in REGISTRY["july"]:
        page, title = REGISTRY["july"][code]
        return {"label": title, "from": "2026-07-11", "page": page,
                "source": _source("new_codes", page, f"Decision 11507 · {code} · p. {page}")}, []
    if "catalog" not in item:
        return None, []
    i, leaf, unit, group = item["catalog"]
    where = "GTİP 2026 · " + code[:2]
    source = _source("catalog", title=f"{where} · {i}")
    chain = []
    if group is not None:
        k, row, name = _book()["headings"][group]
        chain.append({"key": k, "label": name, "row": row, "source": _source("catalog", title=f"{where} · {row}")})
    return {"label_tr": leaf, "unit": unit, "row": i, "source": source}, chain


# An unqualified narrow heading replaces its parent. A partial "ex" row
# demands a product description before choosing either it or the fallback.
@lru_cache(maxsize=1)
def _rules():
    chapters, headings, ranges = defaultdict(list), defaultdict(list), defaultdict(list)
    for i, row in enumerate(_book()["psr"]):
        selector = row[0].lower()
        if "chapter" in selector:
            chapters[f"{int(selector.split()[-1]):02d}"].append(i)
            continue
        groups = re.findall("[0-9]{4}", selector)
        if not groups:
            raise RuntimeError("Unknown Turkish origin scope")
        if " to " in selector or "–" in selector:
            for key in groups[:-2]:
                headings[key].append(i)
            for number in range(int(groups[-2]), int(groups[-1]) + 1):
                ranges[f"{number:04d}"].append(i)
        else:
            for key in groups:
                headings[key].append(i)
    return chapters, ranges, headings


def _candidates(hs4):
    chapter, ranges, headings = _rules()
    selected, partial = [], False
    for layer in (chapter.get(hs4[:2]), ranges.get(hs4), headings.get(hs4)):
        if not layer:
            continue
        key = _book()["psr"][layer[0]][0].lower()
        if "ex " in key and "chapter" not in key:
            selected = layer + selected
            partial = True
        else:
            selected = layer
            partial = False
    return selected, partial


def _norm(s):
    return re.sub(r"[^a-z0-9%]", "", s.lower())


_CHANGE = re.compile(r"manufacturefrom(?:nonoriginating)?materialsofany(chapter|heading|subheading)"
                     r"exceptthatoftheproduct")
_CAP = re.compile(r"manufactureinwhichthevalueofallthematerialsuseddoesnotexceed"
                  r"(25|30|40|45|50|55|60)%oftheexworkspriceoftheproduct")
_SAME = ("manufacturefrommaterialsofanyheadingexceptthatoftheproducthowevermaterialsofthesameheading"
         "astheproductmaybeusedprovidedthattheirtotalvaluedoesnotexceed20%oftheexworkspriceoftheproduct")
_SHIFT = {"chapter": "CC", "heading": "CTH", "subheading": "CTSH"}
_NAMES = {"CC": ("Chapter change", "تغيّر الفصل"), "CTH": ("Heading change", "تغيّر البند"),
          "CTSH": ("Subheading change", "تغيّر البند الفرعي")}
_SCOPE = ("Match the product description to its exact branch before testing materials.",
          "طابق وصف السلعة بفرع القاعدة المحدد قبل اختبار المواد.")
_TRACE = ("Trace the listed goods or inputs to where they were wholly obtained.",
          "تتبّع السلع أو المدخلات المحددة إلى مكان الحصول عليها بالكامل.")
_CONDITIONAL = ("Check the listed inputs and processes in the full origin rule.",
                "راجع المدخلات والعمليات المحددة في قاعدة المنشأ الكاملة.")
_LIMITED = ("Only the independent material ceiling can be tested. Read the other route separately.",
            "يمكن اختبار حد قيمة المواد المستقل فقط. راجع المسار الآخر بصورة منفصلة.")
ALTERNATIVE_NOTE = ("Only column 4 tested. Check Annex 7-2 column 3 separately if the ceiling fails.",
                    "يُختبر العمود 4 فقط. إذا لم يتحقق الحد، راجع العمود 3 من الملحق 7-2 بشكل مستقل.")
_VALUATION = (
    "Use the manufacturer’s ex-works price including inputs, less refundable internal taxes. "
    "Use import customs value of non-originating inputs or the first verifiable price paid in the UAE if unknown. "
    "Include unknown origin. A tolerance cannot raise a ceiling. Check actual processing and lots.",
    "استخدم سعر باب مصنع المنتج شاملاً المدخلات بعد خصم الضرائب الداخلية القابلة للرد. "
    "قيّم المواد غير المنشئة بقيمتها الجمركية عند الاستيراد أو أول سعر مدفوع في الإمارات يمكن إثباته إذا جهلت القيمة. "
    "ضم المواد مجهولة المنشأ. لا يزيد التسامح حد القيمة. تحقّق من التصنيع الفعلي والدفعات.",
)


@lru_cache(maxsize=1400)
def _route(hs4):
    """Independent alternatives only. Scope, provenance and process tests stay manual."""
    rows, partial = _candidates(hs4)
    rules = [_book()["psr"][i] for i in rows]
    trace = any("wholly obtained" in " ".join(row[2:4]).lower() for row in rules)
    kind = "wholly_obtained_materials" if trace else "product_scope"
    if not rules or len(rules) != 1 or partial or trace:
        return rows, kind, None, None, False, False
    _, _, three, four, _, _ = rules[0]
    if "50" <= hs4[:2] <= "63":
        return rows, "textile", None, None, False, False
    a, b = _norm(three), _norm(four)
    change = _CHANGE.fullmatch(a)
    single = _CAP.fullmatch(a)
    other = _CAP.fullmatch(b)
    shift, pct, together, same = None, None, False, False
    if change and (not b or other):
        shift = _SHIFT[change[1]]
    elif a == _SAME and other:
        shift, same = "CTH", True
    elif single and not b:
        pct = int(single[1])
    elif "and" in a and not b:
        left, right = a.split("and", 1)
        test = _CHANGE.fullmatch(left)
        cap = _CAP.fullmatch("manufacture" + right)
        if test and cap:
            shift, pct, together = _SHIFT[test[1]], int(cap[1]), True
    if other:
        pct = int(other[1])
        kind = "parallel" if shift else "ceiling_only"
    elif together:
        kind = "both"
    elif shift:
        kind = "shift"
    elif pct:
        kind = "ceiling"
    elif hs4[:2] == "18" or hs4 == "1704":
        kind = "sugar"
    else:
        kind = "conditions"
    return rows, kind, shift, pct, together, same


def _summary(kind, shift, pct, together, same):
    if not (shift or pct):
        if kind == "wholly_obtained_materials":
            return list(_TRACE)
        if kind == "product_scope":
            return list(_SCOPE)
        if kind == "sugar":
            return ["CTH and non-originating Chapter 17 inputs ≤30% EXW. Check any separate origin quota.",
                    "تغيّر البند مع مدخلات غير منشئة من الفصل 17 لا تتجاوز 30٪ من سعر المصنع. راجع أي حصة منشأ منفصلة."]
        if kind == "textile":
            return ["Check the specified textile inputs, production steps and applicable notes.",
                    "راجع مدخلات النسيج وخطوات الإنتاج والملاحظات المنطبقة."]
        return list(_CONDITIONAL)
    out = []
    for i in range(2):
        parts = []
        if shift:
            note = _NAMES[shift][i] + " (" + shift + ")"
            if same:
                note += (" · same-heading non-originating inputs ≤20% EXW", " · مواد غير منشئة من البند نفسه ≤20٪ من سعر المصنع")[i]
            else:
                note += (" · Article 7.6 tolerance ≤10% EXW", " · تسامح المادة 7.6 حتى 10٪ من سعر المصنع")[i]
            parts.append(note)
        if pct:
            parts.append((f"Non-originating inputs ≤{pct}% EXW", f"المدخلات غير المنشئة ≤{pct}٪ من سعر المصنع")[i])
        message = ((" and ", " و")[i] if together else (" or ", " أو ")[i]).join(parts)
        if kind == "ceiling_only":
            message += ". " + _LIMITED[i]
        out.append(message)
    return out


def _origin(code, allow):
    rows, kind, shift, pct, both, same = _route(code[:4])
    candidates, refs = [], {}
    for j in rows:
        key, description, a, b, first, last = _book()["psr"][j]
        candidates.append({"key": key, "description": description, "column3": a, "column4": b,
                           "row": j + 3, "page": first, "last": last})
        for page in range(first, last + 1):
            refs[page] = _source("treaty", page, f"Annex 7-2 · {key} · p. {page}")
    refs.update({p: _source("treaty", p, title) for p, title in [
        (137, "Annex 7-1 · Note 2 · columns 3 and 4"), (47, "Arts. 7.5–7.6 · non-originating materials"),
        (48, "Arts. 7.6–7.7 · limits and insufficient processing"), (44, "Art. 7.1 · ex-works price"),
        (138, "Annex 7-1 · Note 3 · ceilings"),
    ]})
    refs["local"] = _source("origin", title="Turkish origin regulation · Arts. 4, 8 and 9")
    if kind == "textile" or "50" <= code[:2] <= "63":
        refs["textile"] = _source("treaty", 139, "Annex 7-1 · textiles")
    if any(i + 3 in {101, 114, 137, 202, 206, 223} for i in rows):
        refs["notes"] = _source("treaty", 213, "Annex 7-2 · footnotes")
    summary = _summary(kind, shift, pct, both, same)
    raw = " | ".join(x for c in candidates for x in (c["column3"], c["column4"]) if x)
    if not allow:
        shift = pct = None
        both = same = False
    return {"key": candidates[0]["key"] if candidates else code[:4], "kind": kind,
            "rule": raw or summary[0], "rule_ar": summary[1], "summary": summary,
            "ctc": shift, "tolerance": (20 if same else 10) if shift else None,
            "same_heading_exw_pct": 20 if same else None,
            "same_heading_materials": "non_originating" if same else None,
            "combined": both, "cap": {"pct": pct, "materials": "non_originating"} if pct else None,
            "structured": bool(shift or pct), "partial": kind == "ceiling_only",
            "trace_required": kind == "wholly_obtained_materials",
            "assumptions": list(_VALUATION), "sources": list(refs.values()), "candidates": candidates,
            "page": candidates[0]["page"] if candidates else None}


def _index_add(index, stems, ref):
    for stem in stems:
        index[stem].append(ref)


@lru_cache(maxsize=1)
def _index():
    scopes, quota, safeguards, industrial = (defaultdict(list) for _ in range(4))
    for i, v in enumerate(_book()["scopes"]):
        _index_add(scopes, v[3], i)
    for name, pool in REGISTRY["pools"].items():
        for stem, exclude, row, charge in pool["scope"]:
            quota[stem].append((name, tuple(exclude), row, charge))
    for i, v in enumerate(REGISTRY["safeguards"]):
        _index_add(safeguards, v[2], i)
    for i, v in enumerate(REGISTRY["industrial"]):
        _index_add(industrial, v[4], i)
    return scopes, quota, safeguards, industrial


def _links(code):
    indices = _index()
    options = [[x for n in (4, 6, 8, 10, 12) for x in idx.get(code[:n], ())] for idx in indices]
    options[1] = [q for q in options[1] if not code.startswith(q[1])]
    if len(options[1]) > 1:
        raise RuntimeError("Conflicting Turkish tariff pools")
    return options


def _quota(code, links, item):
    tariff = origin = None
    if links:
        name, _, i, charge = links[0]
        pool = REGISTRY["pools"][name]
        tariff = {"group": name, "tonnes": pool["tonnes"], "method": pool["method"], "annual": True,
                  "period": "01.01–31.12", "shared": True, "allocation_verified": False,
                  "in_quota_main": "0%", "additional": charge or None, "row": i,
                  "scopes": [r[0] for r in pool["scope"]],
                  "sources": [_source("quota", title=f"Decision 7545 · row {i}"),
                              _source("quota_notice", title=f"Annex 1 · {name} · {pool['method']}")]}
    if q := item.get("origin_quota"):
        i, rule, amount, start, last = q
        if not tariff or amount != tariff["tonnes"]:
            raise RuntimeError("Conflicting origin and tariff quota terms for " + code)
        origin = {"rule": rule, "tonnes": amount, "annual": True, "shared": True, "row": i,
                  "allocation_verified": False, "alternative_only": True, "special_proof_required": True,
                  "sources": [_source("treaty", start, "Annex 7-2(a) · " + code),
                              _source("treaty", 214, "Annex 7-2(a) · proof wording and allocation")]}
        if last != start:
            origin["sources"].append(_source("treaty", last, "Annex 7-2(a) · continuation"))
    return tariff, origin


def _classify(code, item, when, links):
    scopes, pools, safeguards, industrial = links
    part, _, _, ae, other, note, *_ = item["main"]
    term = item["offer"][4] if "offer" in item else ""
    split = not term or "catalog" not in item
    _, kind, shift, cap, _, _ = _route(code[:4])
    issues, rates_only = [], []
    if when < ENTRY:
        return "before_entry", ["before_entry"]
    if not FIRST <= when <= LAST:
        return "period_review", ["period_review"]
    if split:
        (rates_only if code in MANUAL else issues).append("split")
    if code.startswith(("071080", "071220", "17049099")) and term.startswith(("TRQ", "OQ")):
        issues.append("quota_exclusion")
    if item.get("origin_quota"):
        issues.append("origin_quota")
    if pools or term.startswith(("TRQ", "OQ")):
        issues.append("tariff_quota")
    if safeguards:
        issues.append("safeguard")
    if "main_format" in item:
        issues.append("precision")
    if part in ("III", "IV"):
        issues.append("agriculture" if part == "III" else "financial")
    if note:
        issues.append("footnote")
    if _percent(ae) is None or _percent(other) is None:
        issues.append("cell_review")
    if kind == "wholly_obtained_materials":
        issues.append("trace")
    if industrial:
        rates_only.append("industrial")
    if "extra" in item:
        rates_only.append("additional")
    elif "offer" in item and item["offer"][3] not in ("", "0"):
        rates_only.append("earlier_igv")
    if scopes:
        rates_only.append("special_scope")
    if term == "E":
        rates_only.append("excluded")
    if issues:
        if issues[0] == "split":
            return "source_warning", issues + rates_only
        return "conditions", issues + rates_only
    if not (shift or cap):
        return "rule_review", ["rule_review", *rates_only]
    if rates_only:
        return "rate_only", rates_only
    return "comparison", []


def _main(item):
    part, name, i, ae, normal, note, *more = item["main"]
    ae_col, norm_col = {"I": ("K", "N"), "II": ("G", "K") if name == "5-24 FASILLAR" else ("E", "I"),
                        "III": ("J", "N"), "IV": ("J", "M")}[part]
    result = {"list": part, "sheet": name, "row": i, "raw": ae, "normal_raw": normal, "notes": note,
              "cell": f"{ae_col}{i}", "normal_cell": f"{norm_col}{i}",
              "source": _source("main", title=f"Decision 3350 · {part} · {name} · {ae_col}{i}, {norm_col}{i}"),
              "precision": deepcopy(item.get("main_format")), "component": None}
    if more:
        col, normal_col, unit = ("V", "W", "EUR/100 kg net") if part == "III" else ("U", "X", "%")
        result["component"] = {"ae": more[0], "normal": more[1], "unit": unit,
                               "cell": f"{col}{i}", "normal_cell": f"{normal_col}{i}",
                               "tables_required": any(t in ("T1", "T2") for t in more)}
    return result


def _extra(item):
    if "extra" not in item:
        return None
    annex, name, i, ae, normal, note = item["extra"]
    cell, other = {"1": ("E", "I"), "2": ("G", "K"), "3": ("J", "N")}[annex]
    return {"annex": annex, "sheet": name, "row": i, "ae": ae, "normal": normal, "notes": note,
            "cell": f"{cell}{i}", "normal_cell": f"{other}{i}", "separate": True,
            "precision": deepcopy(item.get("extra_format")), "confirmed_for_case": False,
            "source": _source("extra", title=f"Decision 3351 · {name} · {cell}{i}, {other}{i}")}


def _commitment(item):
    if "offer" not in item:
        return None
    i, main, financial, extra, term = item["offer"]
    return {"year": 2022, "row": i, "category": term, "historical": True,
            "main": main, "financial": financial or None, "additional": extra or None,
            "source": _source("eng", title=f"Annex 2-1A · Türkiye · row {i}"),
            "counterpart": _source("tur", title=f"Ek 2-1A · Türkiye · {i}")}


def _measures(code, links, on):
    scopes, _, safeguards, industrial = links
    reviews = []
    for j in scopes:
        part, name, i, _, serial, duty, marker, review = _book()["scopes"][j]
        reviews.append({"list": part, "sheet": name, "row": i, "serial": serial, "raw": duty,
                        "note": marker, "review_date": review or None,
                        "period_ended": part == "VII" and "(1)" in duty and on > "2026-04-30"})
    alternate = []
    for j in industrial:
        key, page, first, last, _ = REGISTRY["industrial"][j]
        alternate.append({"source": _source(key, page), "first": first, "through": last,
                          "additional_only": key == "industry_3", "allocation_verified": False})
    protective = []
    for j in safeguards:
        i, name, _, first, last = REGISTRY["safeguards"][j]
        safeguard = {"label": name, "register_row": i, "register_start": first, "register_end": last,
                     "source": _source("safeguard", title=f"Safeguards register · row {i}"), "stage": None,
                     "allocation_verified": False, "sources": []}
        if special := REGISTRY["specific"].get(code):
            safeguard["sources"] = [_source(special["source"], p) for p in (special["page"], special["annex"])]
            for start, end, rate in special["periods"]:
                if start <= on <= end:
                    safeguard["stage"] = {"start": start, "through": end, "raw": rate,
                                          "unit": special["unit"], "uae_listed_in_quota_annex": False}
                    break
        protective.append(safeguard)
    return reviews, alternate, protective


def _formalities():
    return [
        {"articles": "7.7, 7.17, 7.21", "sources": [_source("treaty", i) for i in (48, 53, 55)],
         "summary": ["Verify sufficient processing, direct consignment and any free-zone movements.",
                     "تحقّق من كفاية التصنيع والشحن المباشر وأي حركات في المناطق الحرة."]},
        {"articles": "7.22–7.25, 7.29–7.31", "sources": [_source("treaty", i) for i in (56, 57, 60, 61)],
         "summary": ["Check the TR–UAE proof or approved exporter declaration and its normal one-year validity from issue.",
                     "راجع إثبات المنشأ التركي الإماراتي أو إقرار المصدّر المعتمد ومدة الصلاحية المعتادة وهي سنة من الإصدار."]},
        {"articles": "7.34–7.35", "sources": [_source("treaty", 62), _source("treaty", 63)],
         "summary": ["Keep production and origin records for at least five years from proof issue, longer when required.",
                     "احتفظ بسجلات التصنيع والمنشأ خمس سنوات على الأقل من إصدار الإثبات أو مدة أطول إذا لزم الأمر."]},
    ]


def _sources(terms):
    refs = [terms["main"]["source"], terms["psr"]["sources"][0], _source("general")]
    if d := terms["additional"]:
        refs.extend([d["source"], _source("igv")])
    if c := terms["catalog"]:
        refs.append(c["source"])
    if offer := terms["commitment"]:
        refs.extend([offer["source"], offer["counterpart"]])
    for key in ("tariff_quota", "origin_quota"):
        if terms[key]:
            refs.extend(terms[key]["sources"])
    for alt in terms["industrial"]:
        refs.append(alt["source"])
    for measure in terms["safeguards"]:
        refs += [measure["source"], *measure["sources"]]
    refs.extend([_source("order", 2), _source("latest", 1), _source("changes"), _source("entry")])
    return refs


def detail(code, when):
    """Return a dated main-duty reading with independent legal and documentary holds."""
    if not isinstance(code, str) or not re.fullmatch("[0-9]{12}", code):
        return None
    item = _book()["items"].get(code)
    if item is None:
        return None
    on = when.isoformat()
    links = _links(code)
    status, flags = _classify(code, item, when, links)
    main, additional, offer = _main(item), _extra(item), _commitment(item)
    checked = status in {"comparison", "rate_only", "rule_review"}
    trial = status in {"comparison", "rate_only"} and "split" not in flags
    psr = _origin(code, trial)
    pref = float(_percent(main["raw"])) if checked else None
    catalog, headings = _catalog(code, item)
    tariff, origin = _quota(code, links[1], item)
    scopes, industrial, safeguards = _measures(code, links, on)
    pair = None
    if status == "comparison":
        pair = {"normal": float(_percent(main["normal_raw"])), "preference": pref, "on": on,
                "edition": FIRST.isoformat(), "through": LAST.isoformat(), "main_duty_only": True,
                "normal_source": main["source"], "preference_source": main["source"]}
    terms = {
        "code": code, "on": on, "label": label(code), "headings": headings, "catalog": catalog,
        "status": status, "issue": flags[0] if flags else None, "controls": flags,
        "category": offer["category"] if offer else "national", "edition": FIRST.isoformat(),
        "period": "2026" if checked else None, "edition_sha256": PINS["tr-checked.json.gz"],
        "date_in_scope": FIRST <= when <= LAST, "cross_checked": checked, "individually_checked": code in MANUAL,
        "general_pct": pair["normal"] if pair else None, "base_pct": None, "preference_pct": pref,
        "pair": pair, "commitment": offer, "main": main, "additional": additional, "psr": psr,
        "origin_trial": trial and psr["structured"], "structured": psr["structured"],
        "claim_verified": False, "trace_required": psr["trace_required"], "formalities": _formalities(),
        "tariff_quota": tariff, "origin_quota": origin, "scopes": scopes,
        "industrial": industrial, "safeguards": safeguards,
    }
    terms["sources"] = _sources(terms)
    return terms


def precision_rule(entry):
    """An independent product rule cannot confirm a disputed tax cell.

    Only the main-cell representation issue plus the separate İGV row is
    in scope. Require an exact signed heading match with no split, quota,
    product-specific exception, note, quantity or other charge qualifier.
    The dated statutory reading is left untouched, including its labels.
    """
    if (not entry or entry.get("status") != "conditions"
            or entry.get("controls") != ["precision", "additional"]
            or entry.get("issue") != "precision" or not entry.get("date_in_scope")
            or not entry.get("code") or not entry.get("additional") or entry.get("pair")
            or entry.get("trace_required") or entry.get("tariff_quota") or entry.get("origin_quota")
            or entry.get("safeguards") or entry.get("industrial") or entry.get("scopes")):
        return None
    try:
        on = date.fromisoformat(entry["on"])
    except (KeyError, ValueError, TypeError):
        return None
    if entry != detail(entry["code"], on):
        return None
    rule = _origin(entry["code"], True)
    if not rule["structured"] or len(rule["candidates"]) != 1:
        return None
    return rule


def forecast_basis(entry, previous):
    """Recheck the signed route independently of the domestic tax window.

    Return an outlook route and a conditional *basic* preference, never a
    2027 statutory rate. Only an exact dated reading of this same GTİP can
    supply a test. An İGV row can accompany a materials exercise, but cannot
    supply either side of a comparison. See Decision 3351, Articles 2 and 4.
    """
    code = entry.get("code")
    if (not code or previous.get("code") != code or previous.get("on") != LAST.isoformat()
            or entry.get("issue") != "period_review"
            or entry.get("origin_trial") or entry.get("pair")):
        return None
    disputed = precision_rule(previous)
    if not disputed and (previous.get("status") not in {"comparison", "rate_only"}
                         or not previous.get("origin_trial")):
        return None
    try:
        when = date.fromisoformat(entry["on"])
    except (KeyError, ValueError, TypeError):
        return None
    # Recompute both from the pinned register. This checks all source rows,
    # product descriptions, scope qualifiers and independent charge fields,
    # including a missing or replaced İGV cell. Never accept a client edit.
    if (when <= LAST or previous != detail(code, LAST) or entry != detail(code, when)
            or any(row.get(field) for row in (entry, previous)
                   for field in ("trace_required", "tariff_quota", "origin_quota", "safeguards"))):
        return None
    now, old = entry["psr"], disputed or previous["psr"]
    if (not old["structured"] or len(old["candidates"]) != 1
            or any(now[key] != old[key] for key in ("kind", "key", "candidates", "sources", "summary", "rule"))):
        return None
    if old["partial"]:
        # Annex 7-1 Note 2(6), p.137 allows the independent fourth column.
        # No approximation of the alternative processing/exception route.
        printed = _CAP.fullmatch(_norm(old["candidates"][0]["column4"]))
        if (not printed or old["kind"] != "ceiling_only" or old["ctc"] or old["combined"]
                or old["cap"] != {"pct": int(printed[1]), "materials": "non_originating"}):
            return None

    grant = entry["commitment"]
    if not grant:
        return None
    if disputed:
        return "tr_precision", None
    if grant["category"] == "E":
        return "tr_excluded", None
    if entry["additional"] or grant["additional"] not in (None, "0"):
        return "tr_igv", None
    pair = previous["pair"]
    if (not pair or previous["status"] != "comparison" or previous["controls"]
            or grant["financial"] or grant["additional"] or pair["preference"] != 0):
        return "origin", None
    if grant["category"] == "0":
        return "immediate", 0.0
    if grant["category"] == "7" and _percent(grant["main"]) == 0 and pair["normal"] == 0:
        # Article 2.3(1)–(3), p.11. The origin-independent comparison is
        # already free. Assuming it remains free yields no incremental gain.
        # This does not calculate or interpolate a category 7 stage.
        return "tr_zero", 0.0
    return "origin", None


def forecast_note(route, day):
    if route == "tr_precision":
        return (f"Origin illustration only, using the rule checked on {day}. The stored and displayed "
                "basic rates differ. Confirm the operative precision and separate additional duty (İGV). "
                "No saving calculated.",
                f"مثال للمنشأ فقط حسب قاعدة {day}. تختلف نسبة الرسم الأساسي المخزّنة عن المعروضة. "
                "تحقّق من دقة النسبة المعتمدة ومن الرسم الإضافي المستقل (İGV). لم يُحسب وفر.")
    if route == "tr_excluded":
        return (f"Origin illustration using the rule checked on {day}. Annex 2-1A category E excludes "
                "this concession. Verify the entry and any additional duty. No saving calculated.",
                f"مثال للمنشأ حسب قاعدة {day}. تستثني الفئة E في الملحق 2-1A هذا البند من التخفيض. "
                "تحقّق من البند وأي رسم إضافي. لم يُحسب وفر.")
    if route == "tr_igv":
        return (f"Origin illustration using the rule checked on {day}. Check the entry, basic duty and "
                "separate Turkish additional duty (İGV) before pricing. No saving calculated.",
                f"مثال للمنشأ حسب قاعدة {day}. تحقّق من البند والرسم الأساسي والرسم التركي الإضافي "
                "المستقل (İGV) قبل التسعير. لم يُحسب وفر.")
    if route == "tr_zero":
        return (f"Forecast only. Assumes the 0% ordinary duty checked on {day} continues. "
                "No additional saving. Confirm the item and both rates at entry.",
                f"توقع فقط بافتراض استمرار الرسم العادي البالغ 0٪ حسب مراجعة {day}. "
                "لا وفر إضافيًا. تحقّق من البند والنسبتين عند الاستيراد.")
    raise ValueError("Unknown Türkiye projection")


def lower_duty_source():
    return _source("treaty", 11, "Article 2.3 · reduction and lower applied duty")


def stage(terms):
    pref = terms["preference_pct"]
    return terms["status"], None, Decimal(str(pref)) if pref is not None else None, terms["period"]


def check(terms):
    if not terms["cross_checked"]:
        return None
    item, rule = terms["main"], terms["psr"]
    return {
        "label": terms["label"], "rule_verified": rule["structured"], "staging_verified": True,
        "method": "Türkiye · Decision 3350 and the 2026 import lists matched with CEPA Annexes 2-1A and 7-2",
        "edition": db.version("TR"), "code": terms["code"],
        "stage_note": f"2026 · List {item['list']} · {item['sheet']} · BAE {item['cell']} · DÜ {item['normal_cell']}. "
                      "Main duty only. Verify additional charges and exemptions.",
        "rule_note": f"Annex 7-2 · {rule['key']} · p. {rule['page']} · {rule['summary'][0]}",
    }


def illustration(terms, value):
    """Only compare a rebuilt, unencumbered domestic pair for that date."""
    if terms["status"] != "comparison" or not terms["pair"]:
        return None
    current = detail(terms["code"], date.fromisoformat(terms["on"]))
    if not current or current["pair"] != terms["pair"]:
        raise ValueError("Reopen the Turkish code and date before comparing duty.")
    pair = current["pair"]
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


_MESSAGES = {
    "before_entry": ("The agreement entered into force on 1 September 2023.",
                     "دخلت الاتفاقية حيز النفاذ في 1 سبتمبر 2023."),
    "period_review": ("This import comparison covers 27 August to 29 December 2026. Check the applicable edition.",
                      "تغطي المقارنة الفترة من 27 أغسطس إلى 29 ديسمبر 2026. تحقّق من الإصدار المنطبق."),
    "split": ("Confirm how the current GTİP corresponds to the 2022 schedule. Avoid transferring an old suffix.",
              "تأكد من مطابقة رمز GTİP الحالي لجدول 2022. تجنّب نقل لاحقة قديمة."),
    "origin_quota": ("Check the separate origin quota, its prescribed proof wording and the import allocation.",
                     "راجع حصة المنشأ المنفصلة وصيغة الإثبات المطلوبة وتخصيص حصة الاستيراد."),
    "tariff_quota": ("Confirm the annual tariff allocation and which rate applies outside it.",
                     "أكّد تخصيص الحصة الجمركية السنوية والرسم المنطبق خارجها."),
    "quota_exclusion": ("The quota wording expressly excludes this subheading. Confirm the ordinary treatment.",
                        "تستثني صياغة الحصة هذا البند الفرعي صراحة. تحقّق من المعاملة العادية."),
    "safeguard": ("Check the separate safeguard and its dates. No exemption or allocation is assumed.",
                  "راجع تدبير الوقاية المنفصل وتواريخه. لا يُفترض أي إعفاء أو تخصيص."),
    "precision": ("The stored percentage and displayed cell differ. Verify the operative precision with Customs.",
                  "تختلف النسبة المخزنة عن الخانة المعروضة. تأكد من دقة النسبة المطبقة مع الجمارك."),
    "agriculture": ("List III has an agricultural component in EUR per 100 kg net. Check the composition tables.",
                    "تتضمن القائمة الثالثة مكوّناً زراعياً باليورو لكل 100 كغ صافٍ. راجع جداول التركيب."),
    "financial": ("Check the separate List IV financial obligation, any footnotes and exemptions.",
                  "راجع الالتزام المالي المنفصل للقائمة الرابعة والحواشي والإعفاءات."),
    "footnote": ("Read the main-duty footnote against the product, origin and end use first.",
                 "طابق حاشية الرسم الأساسي مع المنتج والمنشأ والاستخدام النهائي أولاً."),
    "cell_review": ("Confirm the complete monetary unit, limit or footnote in the BAE and DÜ cells.",
                    "تحقق من الوحدة النقدية والحدود والحواشي في خانتي BAE وDÜ."),
    "trace": _TRACE,
    "industrial": ("Check the separate industrial quota, product specification, licence and end use.",
                   "راجع الحصة الصناعية المنفصلة ومواصفات المنتج والترخيص والاستخدام النهائي."),
    "additional": ("Main duty only. Verify the separate İGV row, its notes, limits and exemptions.",
                   "الرسم الأساسي فقط. تحقّق من بند الرسم الإضافي İGV وحواشيه وحدوده وإعفاءاته."),
    "earlier_igv": ("The 2022 offer references additional duty. Confirm the current İGV scope independently.",
                    "يشير جدول 2022 إلى رسم إضافي. تحقق من النطاق الحالي لرسم İGV بصورة منفصلة."),
    "special_scope": ("Check any narrower suspension or end-use entry before relying on the main rate.",
                      "راجع أي تعليق أضيق نطاقاً أو شرط استخدام نهائي قبل اعتماد الرسم الأساسي."),
    "excluded": ("Category E excludes this concession. No saving is established.",
                 "تستثني الفئة E هذا الامتياز. لم يثبت أي وفر."),
    "rule_review": _CONDITIONAL,
}


def guidance(terms):
    if not terms["issue"]:
        return ["Main duty only. Verify processing, proof, transit, exemptions, remedies and separate charges.",
                "الرسم الأساسي فقط. تحقق من التصنيع والإثبات والعبور والإعفاءات والتدابير والرسوم المنفصلة."]
    a, b = _MESSAGES[terms["issue"]]
    if not terms["date_in_scope"]:
        return [a, b]
    if terms["issue"] == "origin_quota":
        tariff = terms["tariff_quota"]
        amount, name = tariff["tonnes"], tariff["group"]
        a += f" {name} · {amount:,} tonnes/year shared across qualifying goods."
        b += f" {name} · {amount:,} طن سنوياً مشتركة بين السلع المؤهلة."
        if component := terms["main"]["component"]:
            a += f" Also check {component['ae']} · {component['unit']}."
            b += f" تحقّق كذلك من {component['ae']} · {component['unit']}."
    if terms["issue"] == "safeguard":
        for row in terms["safeguards"]:
            if x := row["stage"]:
                text = f" {x['raw']} {x['unit']} · {x['start']} – {x['through']}."
                a += text
                b += text
    if terms["issue"] == "additional":
        levy = terms["additional"]
        if _percent(levy["ae"]) is not None and not levy["precision"]:
            a += f" İGV {levy['cell']} shows {levy['ae']}% before case checks."
            b += f" تُظهر خانة İGV {levy['cell']} نسبة {levy['ae']}٪ قبل فحص الحالة."
    if terms["issue"] != "excluded" and "excluded" in terms["controls"]:
        a += " " + _MESSAGES["excluded"][0]
        b += " " + _MESSAGES["excluded"][1]
    return [a, b]


@lru_cache(maxsize=1)
def _coverage():
    book = _book()
    statuses, flags, routes = Counter(), Counter(), Counter()
    positive = trial = 0
    for code, item in book["items"].items():
        status, issues = _classify(code, item, LAST, _links(code))
        statuses.update([status])
        flags.update(issues)
        routes.update([_route(code[:4])[1]])
        trial += status in {"comparison", "rate_only"} and "split" not in issues
        if status == "comparison":
            positive += _percent(item["main"][3]) < _percent(item["main"][4])
    return {"distinct_codes": len(book["items"]), "psr_entries": len(book["psr"]),
            "origin_by_line": dict(routes), "manual": len(MANUAL), "origin_trials": trial,
            "treaty_lines": 15940, "matched_treaty_codes": len(book["items"]) - flags["split"],
            "additional": flags["additional"], "tariff_pools": len(REGISTRY["pools"]),
            "origin_quota_entries": flags["origin_quota"], "safeguard_families": len(REGISTRY["safeguards"]),
            "edition_sha256": PINS["tr-checked.json.gz"],
            "editions": [{"start": FIRST.isoformat(), "through": LAST.isoformat(),
                          "statuses": dict(statuses), "controls": dict(flags),
                          "pairs": statuses["comparison"], "positive": positive}]}


def coverage():
    return deepcopy(_coverage())
