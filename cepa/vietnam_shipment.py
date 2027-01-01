"""UAE exports into Viet Nam. Additional independently registered price evidence.

The treaty base, annual CEPA column and ordinary domestic import series are
different facts. An HS8 registration supplies a comparison only for the
ordinary regime and an identified materials test. No preferential entitlement
or special end-use is inferred here. Keep the legacy review flags unchanged.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache

from cepa import national_data as db, vietnam as vn


FILE = "vn-shipment.json.gz"
SHA256 = "bc1e4387d9a631e3cc8328010f99ebbeb6830b98416f4e50c0bf9482bdbc0e00"
_WITNESSES = {"U-VN", "fta3a", "gaz24", "gaz49"}
_COMMON = {
    "0901": "ex0901", "0902": "ex0902", "2515": "ex2515",
    "7102": "ex7102_7104", "7103": "ex7102_7104", "7104": "ex7102_7104",
}


@lru_cache(maxsize=1)
def _book():
    book = db.checked(FILE, SHA256)
    if (book["schema"] != 1 or book["direction"] != "AE-VN"
            or book["edition"] != db.MANIFEST["markets"]["VN"]["sha256"]
            or book["parents"] != db.vietnam_pins()
            or tuple(book["rows"]) != tuple(vn._index())
            or book["counts"]["hs8"] != len(book["rows"])
            or book["from"] != vn.SIGNED.isoformat() or book["end"] != vn.LAST.isoformat()
            or book["through"] != vn._resources()[2]["through"]
            or book["change"] != "2027-02-01"):
        raise RuntimeError("Vietnam shipment editions, direction or dates disagree")
    return book


def coverage():
    return deepcopy(_book()["counts"])


def _match(r):
    if (r.get("country") != "VN" or r.get("corridor") != "UAE-VN" or not r.get("exact")
            or not r.get("line_sha256") or r.get("collisions") or r.get("trace_required")
            or not isinstance(r.get("code"), str) or r["code"] not in _book()["rows"]):
        return None
    try:
        on = date.fromisoformat(r["as_of"])
    except (TypeError, KeyError, ValueError):
        return None
    code = r["code"]
    rows, n = db.search("VN", code, 0, 1)
    if (on.isoformat() != r["as_of"] or n != 1 or r["line_sha256"] != db.digest(rows[0])
            or r.get("vietnam") != vn.detail(code, on)):
        return None
    return on


def _common(code, origin):
    # Explicitly closed set. A general CC or CTH necessarily changes the
    # six-digit subheading too. Conversely, CTSH alone never proves the broader
    # rule. The independently printed percentage must match both alternatives.
    special = _COMMON.get(code[:4])
    if not special or origin["mode"] != "description_check":
        return False
    rules = origin["candidates"]
    if [r["id"] for r in rules] != [special, "ch"+code[:2]]:
        return False
    narrow, broad = rules
    return (narrow["scope"] == "ex" and narrow["shift"] == "CTSH"
            and broad["scope"] == "chapter" and broad["kind"] == "direct"
            and broad["shift"] in ("CC", "CTH") and narrow["qvc_pct"] == broad["qvc_pct"]
            and broad["qvc_pct"] in ("30", "35") and all(
                item["chapter"] == code[:2] and item["column4"] == "QVC "+item["qvc_pct"]+"%"
                and {s["id"] for s in item["sources"]} == _WITNESSES for item in rules))


def common_terms(r):
    """Only sufficient routes shared by both printed rules for a partial heading."""
    on = _match(r)
    if not on or not vn.SIGNED <= on <= vn.LAST or r["vietnam"]["status"] != "published":
        return None
    origin = r["vietnam"]["origin"]
    if not _common(r["code"], origin):
        return None
    special, broad = origin["candidates"]
    shift = broad["shift"]
    clauses = vn.clauses()
    manual = ("Confirm the exact Annex 3A product description. The ex entry may allow a "
              "six-digit tariff shift.")
    if "plant_material" in origin["flags"]:
        manual += " Check note 10 for qualifying crops."
    return {
        "method": "QVC", "basis": {"EXW": int(broad["qvc_pct"])}, "key": special["id"]+" / "+broad["id"],
        "shift": shift, "digits": 2 if shift == "CC" else 4, "tolerance": 20, "tolerance_basis": "EXW",
        "sources": [special["sources"][0], broad["sources"][0],
                    *(clauses[name]["sources"][0] for name in ("annex", "valuation", "tolerance"))],
        "control": r["version"],
        "manual_route": manual,
    }


def _reason(code, on, v, ordinary):
    book = _book()
    if on < book["from"]:
        return "before_signature"
    if on > book["end"]:
        return "beyond_decree"
    if v["status"] != "published" or v["term"] in (None, "*"):
        return "no_preference"
    if ordinary["review"]:
        return ordinary["review"][0]
    if code[:4] in book["chapter98_headings"]:
        return "chapter98_heading"
    if on >= book["change"] and code in book["chapter98_448"]:
        return "chapter98_448"
    if ordinary["temporary"]:
        return "temporary"
    origin = v["origin"]
    if origin["mode"] not in ("direct", "parts_check") and not _common(code, origin):
        return "product_rule"
    if ordinary["term_pct"] is None:
        return "ordinary"
    if Decimal(v["term"]) > ordinary["term_pct"]:
        # Article 2.4(3) may give the lower general rate. Do not calculate
        # a negative saving or assume a changed rate persists at entry.
        return "lower_general"
    return None


def _refs(code, on, v, general):
    yield v["gazette"]
    yield v["treaty"]
    yield v["conditions"]
    yield general["treatment"]
    for row in general["series"]:
        if row["effective"] <= on:
            yield row["source"]
    yield from general["special"]
    yield from general["extensions"]
    if quota := general["outside"]:
        yield quota["source"]
    if lead := _book()["chapter98_headings"].get(code[:4]):
        yield vn._ref(*lead)
    if on >= _book()["change"]:
        for page in sorted(set(_book()["chapter98_448"].get(code, []))):
            yield vn._ref("448-2026", page)


def guidance(record, origin):
    if record["reason"] == "chapter98_heading":
        yield ("Ask the importer to check alloy composition and hot rolling under heading 98.11. "
               "Its special treatment spans headings 7224–7229.",
               "اطلب من المستورد التحقق من تركيب السبيكة والدرفلة على الساخن بموجب البند 98.11. "
               "تشمل المعاملة الخاصة البنود من 7224 إلى 7229.")
    if record["reason"] == "chapter98_448":
        yield ("Confirm component use with the importer under Decree 448, Appendix II, from 1 February 2027. "
               "No special rate is assumed.",
               "تحقق مع المستورد من استخدام المكوّن وفق الملحق الثاني للمرسوم 448 من 1 فبراير 2027. "
               "لا نفترض تطبيق رسم خاص.")
    if record["reason"] == "temporary":
        yield ("Verify the temporary petroleum regime and any extensions before pricing.",
               "تحقق من أحكام الوقود المؤقتة وأي تمديد قبل التسعير.")
    if record["reason"] == "lower_general":
        yield ("The last ordinary rate is below the published CEPA column. Confirm Article 2.4(3) at entry.",
               "آخر رسم عادي أدنى من النسبة المنشورة في الاتفاقية. راجع المادة 2.4(3) عند الاستيراد.")
    if _common(record["code"], origin):
        yield ("The shipment screen tests only conditions sufficient for both possible descriptions. "
               "A broker must confirm the narrower ex entry before using a six-digit shift alone.",
               "يفحص تقييم الشحنة فقط الشروط الكافية لكلا الوصفين المحتملين. "
               "يجب أن يؤكد المخلّص انطباق الوصف الجزئي قبل الاكتفاء بتغيّر الرمز عند ست خانات.")
    if "plant_material" in origin["flags"]:
        yield ("For crops grown from imported seeds or other plant material, check growing records under Annex 3A note 10.",
               "للمحاصيل المزروعة من بذور أو مواد نباتية مستوردة، راجع سجلات الزراعة وفق الملاحظة 10 بالملحق 3أ.")
    if record["supported"]:
        yield ("The shipment comparison uses the standard tariff. Before quoting, ask the importer to check "
               "end use and industry relief against the declaration, including Chapter 98 headings 9819, 9820 and 9822.",
               "تستند مقارنة الشحنة إلى التعرفة العادية. قبل التسعير، اطلب من المستورد مطابقة الاستخدام النهائي "
               "وإعفاءات القطاع مع بيان الاستيراد، بما يشمل البنود 9819 و9820 و9822 في الفصل 98.")


def attach(r):
    """Attach independent evidence without promoting an indexed HS8 to a manual review."""
    r.pop("vietnam_shipment", None)
    on = _match(r)
    if not on:
        return
    code, day, v = r["code"], r["as_of"], r["vietnam"]
    book = _book()
    gp, tp, stage, pair, series, mode, ids = book["rows"][code]
    observed = v["general"]
    origin = v["origin"]
    if (gp != v["gazette"]["page"] or tp != v["treaty"]["page"] or stage != v["category"]
            or mode != origin["mode"] or ids != [item["id"] for item in origin["candidates"]]
            or series != [[x["effective"], x["id"], x["source"]["page"], x["term"].replace(" ", "")]
                          for x in observed["series"]]
            or vn.FIRST <= on <= vn.LAST and pair[on.year-vn.FIRST.year] != v["term"]):
        raise RuntimeError("Vietnam shipment line, date or product rule mismatch")
    forward = day > book["through"]
    general = (vn._ordinary(code, date.fromisoformat(book["through"]), v["term"], False)
               if forward else observed)
    reason = _reason(code, day, v, general)
    supported = reason is None
    preference = float(v["term"]) if supported else None
    rating = {"normal": general["term_pct"], "preference": preference} if supported and not forward else None
    record = {
        "status": "review" if reason else "forward" if forward else "dated",
        "supported": supported, "code": code, "on": day, "reason": reason,
        "preference_pct": preference, "pair": rating, "ordinary_through": book["through"],
        "sources": list(_refs(code, day, v, general)), "edition_sha256": SHA256,
        "individually_checked": v["individually_checked"],
    }
    r["vietnam_shipment"] = record
    # Both the in-process evidence copy and its JSON view carry list pairs.
    notes = [list(x) for x in r.get("guidance", [])]
    for note in guidance(record, origin):
        if list(note) not in notes:
            notes.append(list(note))
    r["guidance"] = notes
