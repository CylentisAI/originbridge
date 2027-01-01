"""Vietnam's time-limited decree and separate 11-year CEPA schedule.

An exact HS8 match is needed to see either. A published commitment, a
dated decree term, an individually reviewed line and an actual benefit
are distinct. Never substitute a treaty cell for an expired decree.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache

from cepa import national_data as db

FIRST = date(2026, 2, 3)
SIGNED = date(2026, 5, 5)
LAST = date(2027, 12, 31)
YEARS = tuple(range(2026, 2037))
PATHS = {item["file"]: item for item in db.SOURCES["VN"]["sources"]}


def _source(name, page):
    item = PATHS[name]
    if not item["pages"][0] <= page <= item["pages"][1]:
        raise RuntimeError("Invalid Vietnam evidence page")
    return {"page": page, "url": item["url"].split("#")[0] + f"#page={page}",
            "title": item["title"], "sha256": item["sha256"]}


@lru_cache(maxsize=1)
def _index():
    name = "vn-stage.json.gz"
    data = db.checked(name, db.vietnam_pins()[name])
    records = data["lines"]
    if (data["edition"] != "VN-143-2026"
            or FIRST.isoformat() != db.REVIEWS["VN"]["entry"]
            or data["decree_sha256"] != PATHS["VN-GZ143-1.pdf"]["sha256"]
            or data["table_sha256"] != PATHS["vn-origin/fta2ab.pdf"]["sha256"]
            or data["notes_sha256"] != PATHS["vn-origin/fta2a.pdf"]["sha256"]
            or tuple(records) != db._codes("VN")):
        raise RuntimeError("Vietnam schedule, dates or source edition mismatch")
    for code, loc, _, _, pair, _ in db._rows("VN"):
        page, _, _, stage, years, path, observed = records[code]
        binding = ["*", "*"] if stage in ("CKD", "X") else years[:2]
        if (len(years) != len(YEARS) or pair != binding or page != loc + 4
                or path[-1][:2] != [page, code]
                or any(not code.startswith(v[1]) for v in path)
                or any(y not in YEARS[:2] for y in (observed or []))):
            raise RuntimeError("Vietnam classification, terms or page mismatch")
    return records


def _terms(code, when):
    page, appendix, base, stage, annual, path, scan = _index()[code]
    status = ("before_entry" if when < FIRST else "beyond_decree" if when > LAST else
              "no_preference" if stage in ("X", "CKD") else
              "overpayment_review" if when < SIGNED else "published")
    has_term = status in {"published", "overpayment_review"}
    years = dict(zip(map(str, YEARS), annual))
    active = str(when.year) if FIRST <= when <= LAST else None
    return {
        "status": status, "term": years[active] if has_term else "*" if active else None,
        "decree_year": active, "decree_start": FIRST.isoformat(), "decree_end": LAST.isoformat(),
        "signed": SIGNED.isoformat(), "commencement_review": FIRST <= when < SIGNED and has_term,
        "gazette": _source("VN-GZ143-1.pdf", page), "conditions": _source("VN-GZ143-1.pdf", 3),
        "category": stage, "base": base, "base_as_of": "2023-07-15",
        "commitments": years, "treaty": _source("vn-origin/fta2ab.pdf", appendix),
        "staging": _source("vn-origin/fta2a.pdf", 4),
        "path": [{"page": p, "code": c, "title": title.lstrip("- ")} for p, c, title in path],
        "scan_years": None if scan is None else list(scan),
        "edition_sha256": db.vietnam_pins()["vn-stage.json.gz"],
        "individually_checked": (code, page - 4) in db.CHECKS["VN"],
        "agrees_with_treaty": True, "ordinary_pct": None, "ordinary_as_of": None,
    }

@lru_cache(maxsize=1)
def _resources():
    pins = db.vietnam_pins()
    read = lambda name: db.checked(name, pins[name])
    refs = read("vn-sources.json")
    english = read("vn-eicn.json.gz")
    general = read("vn-ordinary.json.gz")
    if (general["source_sha256"] != pins["vn-sources.json"] or general["from"] != FIRST.isoformat()
            or general["through"] != "2026-12-29" or english.keys() != _index().keys()
            or general["lines"].keys() != _index().keys()):
        raise RuntimeError("Vietnam code or duty edition mismatch")
    manual = {}
    for sheet in read("vn-checks.json")["sheets"]:
        for code, pct in sheet["printed"].items():
            if (code in manual or general["lines"].get(code)
                    != [["2023-07-15", sheet["id"], sheet["page"], str(pct)]]):
                raise RuntimeError("Vietnam reviewed general tariff mismatch")
            manual[code] = pct
    if set(manual) != {r[0] for r in db.CHECKS["VN"]}:
        raise RuntimeError("Vietnam general tariff review scope mismatch")
    general["checked"] = manual
    return refs, english, general


def _ref(name, page):
    item = _resources()[0][name]
    if type(page) is not int or not item["pages"][0] <= page <= item["pages"][1]:
        raise RuntimeError("Invalid Vietnam tariff locator")
    return {"title": item["title"], "page": page, "url": item["url"] + f"#page={page}",
            "sha256": item["sha256"]}


def _english(code):
    item = _resources()[1][code]
    def part(v):
        return {"code": v.get("code", code), "title": v["title"],
                "through_page": v["through_page"], "ref": _ref(v["source"], v["page"])}
    return {"unit": item["unit"], "path": [part(y) for y in [*item["parents"], item]]}


def label(code):
    return _resources()[1][code]["title"]


def _ordinary(code, when, term, individually_checked):
    # This is the general tariff table in Appendix II section I. Never select
    # an alternate end-use or quota regime merely from an exact HS8 match.
    book = _resources()[2]
    on = when.isoformat()
    within = book["from"] <= on <= book["through"]
    stages = book["lines"][code]
    history = [{"effective": effective, "source": _ref(name, page), "term": value, "id": name}
               for effective, name, page, value in stages]
    active = next((r for r in reversed(history) if r["effective"] <= on), None) if within else None
    reviews = [_ref(*ref) for ref in book["chapter98"].get(code, [])]
    extensions = []
    issues = []
    outside = book["outside"].get(code)
    quota = None
    if outside:
        issues.append("quota")
        quota = {"source": _ref("26-2023-14", outside[0]), "conditions": _ref("26-2023-01", 22),
                 "outside_pct": int(outside[1]), "remaining": None}
    if not stages[0][3].isdigit():
        issues.append("vehicle")
    if code.startswith(("2404", "85434000")):
        issues.append("permission")
        reviews.append(_ref("144-2024", 2))
    if code.startswith(("8702", "8703", "8704", "8705")):
        issues.append("used")
        reviews.append(_ref("26-2023-14", 90))
    if code in book["chapter98"]:
        issues.append("chapter98")
    temporary = bool(active and active["id"] in ("72-2026","25-2026"))
    if temporary:
        for start, name in (("2026-05-01","25-2026"), ("2026-07-01","34-2026"), ("2026-10-01","43-2026")):
            if on >= start:
                extensions.append(_ref(name, 1))
        if active["id"] == "25-2026":
            issues.append("feedstock")
    general = int(active["term"]) if active and active["term"].isdigit() else None
    difference = (Decimal(general) - Decimal(term) if general is not None and term not in (None, "*")
                  else None)
    manual = code in book["checked"]
    paired = difference is not None and not issues and when >= SIGNED and individually_checked and manual
    return {"series": history, "selected": active, "through": book["through"],
            "term_pct": general, "temporary": temporary, "extensions": extensions,
            "outside": quota, "special": reviews, "review": issues,
            "scope": "Appendix II · I · 1–97", "treatment": _ref("fta2", 2),
            "lower_general": difference < 0 if difference is not None else None,
            "difference_points": float(difference) if paired else None, "line_checked": manual,
            "new_decree": _ref("448-2026", 1) if on >= "2026-12-18" else None,
            "applied": False}


def detail(code, when):
    record = _terms(code, when)
    ordinary = _ordinary(code, when, record["term"], record["individually_checked"])
    record.update(english=_english(code), general=ordinary, origin=origin(code))
    if ordinary["term_pct"] is not None and not ordinary["review"]:
        record.update(ordinary_pct=ordinary["term_pct"], ordinary_as_of=when.isoformat())
    return record


def guidance(v):
    gen = v["general"]
    if v["commencement_review"]:
        yield ("Before signature on 5 May. Check Article 6 for overpayment review.",
               "قبل التوقيع في 5 مايو. راجع المادة 6 بشأن المبالغ الزائدة.")
    if v["status"] == "beyond_decree":
        yield ("Decree 143 ends in 2027. Later treaty commitments alone cannot establish the import rate.",
               "ينتهي المرسوم 143 في 2027. الالتزامات اللاحقة وحدها لا تثبت رسم الاستيراد.")
    if v["status"] == "no_preference":
        yield ("The asterisk rules out CEPA treatment. It never means zero duty.",
               "تحجب النجمة معاملة الاتفاقية ولا تعني رسماً صفرياً.")
    if gen["lower_general"]:
        rate = gen["term_pct"]
        yield (f"The general table lists {rate}%, below the CEPA column. Check the lower MFN rule in Article 2.4(3) before quoting.",
               f"تبلغ النسبة في الجدول العام {rate}٪ وهي أقل من نسبة الاتفاقية. راجع قاعدة الرسم الأقل في المادة 2.4(3) قبل التسعير.")
    issues = gen["review"]
    if "quota" in issues:
        yield ("Quota item. Verify annual allocation and out-of-quota treatment under Article 10.",
               "بند خاضع للحصة. تحقق من التخصيص السنوي والرسم خارج الحصة وفق المادة 10.")
    if "permission" in issues:
        yield ("A duty entry does not grant import permission. Check current restrictions first.",
               "إدراج رسم لا يمنح إذن الاستيراد. تحقق أولاً من القيود الحالية.")
    if "vehicle" in issues or "chapter98" in issues:
        yield ("Check Chapter 98 and the exact description or use. A special provision may apply.",
               "راجع الفصل 98 والوصف الدقيق أو الاستخدام. قد ينطبق حكم خاص.")
    if "used" in issues:
        yield ("Check the vehicle's age and use. Used vehicles may carry mixed or specific charges.",
               "تحقق من عمر المركبة واستعمالها. قد تخضع المستعملة لرسوم مختلطة أو محددة.")
    if "feedstock" in issues:
        yield ("Confirm petroleum production use before relying on Resolution 25.",
               "أكد الاستخدام في إنتاج الوقود قبل الاعتماد على القرار 25.")
    if gen["temporary"]:
        yield ("Temporary petroleum schedule through 31 December 2026. Check later notices.",
               "جدول الوقود مؤقت حتى 31 ديسمبر 2026. راجع الإخطارات اللاحقة.")
    if gen["new_decree"] and gen["selected"] is None:
        yield ("The general rate needs a new check. Review Decree 448/2026, effective 1 February 2027.",
               "تحتاج النسبة العامة إلى مراجعة. راجع المرسوم 448 لسنة 2026 النافذ في 1 فبراير 2027.")


@lru_cache(maxsize=1)
def _origin():
    refs, labels, _ = _resources()
    pins = db.vietnam_pins()
    data = db.checked("vn-origin.json.gz", pins["vn-origin.json.gz"])
    calendar = data["calendar"]["decree_143"]
    if (data["direction"] != "AE-VN" or data["version"] != 1
            or data["inputs"]["eicn.json"] != pins["vn-eicn.json.gz"]
            or (calendar["first_declaration"], calendar["effective"], calendar["last_declaration"])
            != (FIRST.isoformat(), SIGNED.isoformat(), LAST.isoformat())
            or data["index"].keys() != labels.keys()
            or any(refs[k]["sha256"] != data["sources"][k]["sha256"] for k in refs.keys() & data["sources"].keys())):
        raise RuntimeError("Vietnam rule edition or direction mismatch")
    for code, x in data["index"].items():
        if (x["treaty_page"] != _index()[code][1] or not x["rule_ids"]
                or x["eicn"] != [labels[code]["source"], labels[code]["page"]]
                or not all(k in data["rules"] for k in x["rule_ids"])):
            raise RuntimeError("Vietnam PSR crosswalk mismatch")
    return data


def _linked(item):
    pages = item["pages"]
    refs = []
    for key, pp in pages.items():
        src = _origin()["sources"][key]
        if any(not 1 <= p <= src["pages"] for p in pp):
            raise RuntimeError("Invalid Vietnam origin page")
        refs.append({"title":src["title"], "url":src["url"]+"#page="+str(pp[0]),
                     "pages": list(pp), "sha256":src["sha256"], "id":key})
    return {**deepcopy({k:v for k,v in item.items() if k!="pages"}), "sources":refs}


def origin(code):
    data = _origin()
    idx = data["index"][code]
    return {"mode":idx["mode"], "scope":data["scope"], "flags":list(idx["flags"]),
            "caveats":[data["caveats"][f] for f in idx["flags"]],
            "candidates":[{"id":r, **_linked(data["rules"][r])} for r in idx["rule_ids"]],
            "edition_sha256":db.vietnam_pins()["vn-origin.json.gz"]}


def clauses():
    return {k:_linked(item) for k,item in _origin()["clauses"].items()}


def references():
    known = {item["sha256"] for item in PATHS.values()}
    for src in _resources()[0].values():
        yield src
        known.add(src["sha256"])
    for key, item in _origin()["sources"].items():
        if item["sha256"] not in known:
            yield {"file": key+".pdf", "title": item["title"], "url": item["url"],
                   "retrieved": _origin()["as_of"], "sha256": item["sha256"],
                   "pages": [1, item["pages"]]}


def psr_note(v):
    mode = v["origin"]["mode"]
    rule = v["origin"]["candidates"][0]
    if mode in ("direct", "parts_check"):
        qvc = rule["qvc_pct"]
        condition = (" Check the parts exception." if mode == "parts_check" else "")
        qualifier = (" راجع استثناء الأجزاء." if mode == "parts_check" else "")
        return (f"Origin rule to check · {rule['shift']} or QVC ≥ {qvc}% of ex-works price.{condition}",
                f"قاعدة للمراجعة · {rule['shift']} أو محتوى مؤهل لا يقل عن {qvc}٪ من سعر باب المصنع.{qualifier}")
    return {
        "conflict":("The product rule has conflicting or incomplete wording. Do not assume a 35% QVC test.",
                    "صياغة قاعدة المنتج متضاربة أو ناقصة. لا تفترض شرط محتوى مؤهل بنسبة 35٪."),
        "description_check":("A special product description may change the rule. Confirm the exact goods first.",
                             "قد يغير وصف خاص قاعدة المنتج. أكد نوع البضاعة بدقة أولاً."),
        "process_check":("Confirm the metal form, inputs and processing before selecting a rule.",
                         "أكد شكل المعدن والمدخلات وعمليات التصنيع قبل اختيار القاعدة."),
        "materials_wo":("Check which materials must be wholly obtained. A value test alone will not suffice.",
                        "حدد المواد التي يجب الحصول عليها بالكامل. لا يكفي اختبار القيمة وحده."),
    }[mode]
