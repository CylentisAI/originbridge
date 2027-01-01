"""Private, non-transactional origin arithmetic using published product rules.

The exporter supplies values measured under the cited provisions. These are
neither the customs value used for duty nor an instruction to change a lot.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR
import re

from cepa import alternative_routes, vietnam

CENT = Decimal("0.01")
LEVEL = {"CC": 2, "CTH": 4, "CTSH": 6}



def _published(r, *, check_process=False):
    """Read admissible routes from the country reader, never from a label."""
    from cepa import market_sources
    iso = r["country"]
    if iso not in market_sources.STATUTORY | {"CR"}:
        return None
    v = r.get(market_sources.READERS[iso][0])
    if (not v or r.get("trace_required") or not r["rule_verified"]
            or not r["staging_verified"] or not v.get("structured")):
        return None
    separately_checked = False
    if iso == "MU" and r["state"] == "normal_only":
        from cepa.mauritius_origin import equal_supported
        if (r["as_of"] != v.get("on") or r["code"] != v.get("code")
                or not r["line_verified"] or not equal_supported(v, check_process=check_process)):
            return None
        separately_checked = check_process and v["psr"]["kind"] == "chemical"
    elif r["state"] not in {"comparison", "rate_only"}:
        return None
    if not separately_checked and not v.get("origin_trial", v["cross_checked"]):
        return None
    return _published_menu(iso, v["psr"], r["version"])


def turkish_materials(r):
    """Read a separately confirmed Annex 7-2 rule without any tariff authority."""
    from cepa import turkiye
    record = r.get("turkiye")
    if (not record or r["country"] != "TR" or not r["exact"] or r["state"] != "conditions"
            or r.get("trace_required") or r.get("quota") or r.get("collisions") or r.get("caution")
            or r.get("check_digit_confirmed") is False or not r.get("line_sha256")
            or r["code"] != record.get("code") or r["as_of"] != record.get("on")
            or r.get("preference_pct") is not None or r.get("general_pct") is not None):
        return None
    rule = turkiye.precision_rule(record)
    return _published_menu("TR", rule, r["version"]) if rule else None


def _published_menu(iso, rule, control):
    """Project an admitted rule into the common calculation contract."""
    shift = rule.get("ctc")
    cap = rule.get("cap")
    options = rule.get("shift_options") or {}
    basis = {"EXW":rule.get("exw")}
    if rule.get("fob"):
        basis["FOB"] = rule["fob"]
    extra = {"route_summary": rule["summary"]}
    alternative_routes.apply(iso, rule, extra)
    if iso == "TR" and rule.get("partial"):
        if rule.get("kind") != "ceiling_only" or not cap or shift:
            return None
        extra["manual_route"] = (
            "The independent ceiling did not pass. Check the alternative in Annex 7-2 column 3 "
            "against the product and inputs before ruling out origin."
        )
    tolerance = rule.get("tolerance") if shift else None
    if shift and (by_basis:=rule.get("tolerance_by_basis")):
        if set(by_basis)!=set(basis) or not all(v>0 for v in by_basis.values()):
            raise ValueError("Check the tolerance for each price basis.")
        extra["tolerance_by_basis"]=dict(by_basis)
    if options:
        # These annexes assign the shift according to the relationship
        # between the good and its parts. Never pick it from the code alone.
        if iso not in {"KR","AZ","MU"} or options!={"same_heading":"CTSH","otherwise":"CTH"}:
            return None
        extra["shift_options"] = dict(options)
        tolerance = rule.get("shift_option_tolerance") or (15 if iso=="KR" else None)
        if not tolerance:
            return None
        if rule.get("combined_if_same_heading"):
            extra["combined_if_same_heading"] = dict(rule["combined_if_same_heading"])
    if tolerance:
        extra["tolerance_basis"] = rule.get("tolerance_basis") or "EXW"
    weight_pct = rule.get("weight_tolerance") or rule.get("weight_tolerance_pct")
    if weight_pct and shift:
        extra["weight_tolerance_pct"] = weight_pct
    if rule.get("same_heading_exw_pct") and rule.get("same_heading_materials")!="non_originating":
        # Türkiye's 20% limit is already the test on non-shifting VNM.
        # In other agreements the check can cover *all* same-heading inputs.
        extra["same_heading_exw_pct"] = rule["same_heading_exw_pct"]
    if cap:
        extra["cap"] = dict(cap)
        if rule.get("combined") is True:
            if not shift:
                return None
            extra["cap_and_shift"] = True
    elif rule.get("combined_exw"):
        extra["combined"] = {"EXW":rule["combined_exw"]}
    elif isinstance(rule.get("combined"),dict) and rule["combined"]:
        extra["combined"] = dict(rule["combined"])
    if together := rule.get("combined_cap"):
        # Distinct alternatives, never a ceiling which can be raised by tolerance.
        if not shift or not cap or rule.get("combined") or together.get("materials") != "non_originating":
            return None
        extra["combined_cap"] = dict(together)
    if rule.get("tolerance_requires_cap"):
        if not shift or not cap or cap["materials"] != "non_originating" or set(basis) != {"EXW"}:
            return None
        extra["tolerance_cap_pct"] = min(cap["pct"], (rule.get("combined_cap") or cap)["pct"])
    if shift and (shift not in LEVEL or not (tolerance or extra.get("tolerance_by_basis"))):
        return None
    if not (shift or cap or any(basis.values())):
        return None
    return {"method":"QVC" if any(basis.values()) or extra.get("combined") else "EXW", "basis":basis, "key":rule["key"],
            "shift":shift, "digits":LEVEL.get(shift), "tolerance":tolerance,
            "sources":rule["sources"], "control":control, **extra}


def _shift_menu(menu, choice, failed):
    if choice is not None:
        options = menu.get("shift_options") or {}
        if not isinstance(choice,str) or choice not in options:
            raise ValueError("Choose a published parts relationship for this rule.")
        shift = options[choice]
        selected = {**menu, "parts_heading":choice, "shift":shift, "digits":LEVEL[shift]}
        if choice=="same_heading" and menu.get("combined_if_same_heading"):
            selected["combined"] = dict(menu["combined_if_same_heading"])
        return selected
    if failed is not None and menu.get("shift_options"):
        raise ValueError("Confirm whether the good and its parts share an HS heading before testing the change.")
    return menu


def _weight_limit(menu, inputs):
    """Whole product and failing inputs, in grams. Never convert an AED value to mass."""
    good = inputs.get("good_g")
    failed = inputs.get("failed_g")
    if good is None and failed is None:
        return None
    pct = menu.get("weight_tolerance_pct")
    if not pct:
        raise ValueError("Weight tolerance is unavailable for this product rule.")
    if not all(type(x) in (str,int,float) and re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,3})?",str(x))
               for x in (good,failed)):
        raise ValueError("Use grams for both weights, with up to three decimal places.")
    total, subset = Decimal(str(good)), Decimal(str(failed))
    if not total:
        raise ValueError("Finished goods must have positive weight.")
    limit = (total * Decimal(pct)/100).quantize(Decimal(".001"),rounding=ROUND_FLOOR)
    return {"good_g":format(total,"f"), "failed_g":format(subset,"f"), "limit_g":format(limit,"f"),
            "percentage":pct, "within":subset*100<=total*Decimal(pct), "shift":menu["shift"],
            "alternative_to_value":True}


def jordan_heading(rule, control):
    """Evaluate a verified common rule without borrowing a tariff suffix."""
    if not rule or rule["partial"]:
        return None
    extra = {}
    choices = rule["alternatives"]
    shift = next((v["ctc"] for v in choices if v["kind"] == "shift"), None)
    if shift not in LEVEL:
        return None
    cap = next((v for v in choices if v["kind"] == "value"), None)
    if cap:
        extra["cap"] = {"pct": cap["percent"], "materials": cap["materials"]}
    key = rule["scope"] or "7.3"
    method, basis = "EXW", {"EXW": None}
    tolerance, sources = rule["shift_tolerance_percent"], rule["sources"]
    extra["article"] = "7.3"
    return {"method": method, "basis": basis, "key": key, "shift": shift, "digits": LEVEL[shift],
            "tolerance": tolerance, "sources": sources, "control": control, **extra}


def terms(r):
    """Build the menu only from a selected, exact, unambiguous legal reading."""
    if not r["exact"] or r["state"] == "before_entry":
        return None
    if derived:=_published(r):
        return derived
    extra = {}
    if nz := r.get("nz"):
        rule = nz["psr"]
        if not nz["structured"] or nz["issue"] or not nz["date_in_scope"]:
            return None
        basis = {"EXW": rule["exw"], "FOB": rule["fob"]}
        tolerance = rule["tolerance"]
        shift = rule["ctc"]
        sources = [rule["sources"][0], *(x for x in nz["sources"] if x["page"] in (244, 245, 266)
                                        and x["title"].startswith(("Art.", "Annex")))]
        method = "RVC"
        key = rule["key"]
    elif vn := r.get("vietnam"):
        origin = vn["origin"]
        if origin["mode"] == "parts_check":
            from cepa import vietnam_parts
            return vietnam_parts.menu(r)
        if (vn["status"] != "published" or origin["mode"] != "direct" or len(origin["candidates"]) != 1):
            return None
        rule = origin["candidates"][0]
        shift, tolerance = rule["shift"], 20
        basis = {"EXW": int(rule["qvc_pct"])}
        clauses = vietnam.clauses()
        sources = [rule["sources"][0], clauses["valuation"]["sources"][0], clauses["tolerance"]["sources"][0]]
        if "plant_material" in origin["flags"]:
            extra["manual_route"] = ("Check growing records under Annex 3A note 10. Qualifying crops grown "
                                     "in a Party from imported plant material may originate independently.")
            sources.append(clauses["annex"]["sources"][0])
        method = "QVC"
        key = rule["id"]
    elif cl := r.get("chile"):
        if not cl["cross_checked"] or r["state"] != "comparison":
            return None
        rule = cl["psr"]
        key = rule["key"]
        method, basis = "RVC", {"EXW": 35, "FOB": 40}
        kind = rule["kind"]
        if kind in ("textiles", "refining"):
            # A shift with processing cannot be reduced to a currency test.
            shift = None
        else:
            shift = "CTH" if kind in ("general", "chemical") else "CTSH"
        alternative_routes.apply("CL", rule, extra)
        if kind == "combined":
            extra["combined"] = {"FOB": 30, "EXW": 25}
        if kind == "chemical":
            extra["same_heading_exw_pct"] = 20
        tolerance, sources = 15 if shift else None, rule["sources"]
        if shift:
            extra["tolerance_basis"] = "EXW"
    elif rs := r.get("serbia"):
        if r["state"] != "comparison" or not rs["cross_checked"] or not rs["structured"] or not rs["pair"]:
            return None
        rule = rs["psr"]
        alternative_routes.apply("RS", rule, extra)
        if rule["qvc_basis"] != "EXW" or "QVC 35%" not in rule["routes"]:
            return None
        key = rule["key"]
        method, basis = "QVC", {"EXW": 35}
        shift = next((v for v in rule["routes"] if v in LEVEL), None)
        if "CTSH + QVC 25%" in rule["routes"]:
            shift = "CTSH"
            extra["combined"] = {"EXW": 25}
        tolerance = rule["ctc_tolerance_exw_pct"] if shift else None
        loc = rule["sources"][0]
        src = dict(loc, page=18, title="Article 3.7 · shift tolerance",
                   url=loc["url"].split("#page=")[0] + "#page=18")
        sources = [*rule["sources"], src]
    elif jo := r.get("jo_gazette"):
        rule = jo["rule"]
        if (not rule or rule["partial"] or len(jo["lines"]) != 1 or
                jo["claim"]["timing"] != "observed" or r["state"] in {"collision", "portal", "source_warning"}):
            return None
        return jordan_heading(rule, r["version"])
    else:
        return None
    if shift not in LEVEL and not any(basis.values()):
        return None
    return {"method": method, "basis": basis, "key": key, "shift": shift, "digits": LEVEL.get(shift),
            "tolerance": tolerance, "sources": sources, "control": r["version"], **extra}


def _money(raw, *, positive=False):
    # Booleans and exponents must never be interpreted as argument values.
    if type(raw) not in (str, int, float) or not re.fullmatch(r"[0-9]{1,14}(?:[.][0-9]{1,2})?", str(raw)):
        raise ValueError("Enter amounts in AED with at most two decimal places.")
    amount = Decimal(str(raw))
    if amount > 10**13:
        raise ValueError("An individual AED amount may not exceed 10 trillion.")
    if positive and not amount:
        raise ValueError("Price must be positive.")
    return amount


def _margin(price, value, allowed_pct):
    # Round the maximum permissible material value *down* to a spendable
    # cent. A printed 35.00 must never conceal a failing value like 34.99999.
    ceiling = (price * Decimal(allowed_pct) / 100).quantize(CENT, rounding=ROUND_FLOOR)
    headroom = ceiling - value
    return {"limit_aed": float(ceiling), "input_aed": float(value),
            "within": value * 100 <= price * Decimal(allowed_pct),
            "room_aed": float(max(0, headroom)), "excess_aed": float(max(0, -headroom))}


def evaluate(reading, inputs):
    return _evaluate(reading, inputs, terms(reading))


def _evaluate(reading, inputs, menu):
    """Use only rules resolved by the national reader or bound shipment engine."""
    if menu is None:
        raise ValueError("This classification, date or product rule needs review before a value test.")
    if (not isinstance(inputs, dict) or not {"basis", "price_aed", "vnm_aed"} <= inputs.keys()
            or set(inputs) - {"basis", "price_aed", "vnm_aed", "failed_shift_aed", "edition",
                              "exw_aed", "all_materials_aed", "same_heading_aed",
                              "good_g", "failed_g", "parts_heading"}):
        raise ValueError("Provide a price basis, its AED amount and non-originating material value.")
    if "edition" in inputs and inputs["edition"] != menu["control"]:
        raise ValueError("The evidence edition changed. Check the classification and amounts again.")
    basis = inputs["basis"]
    if not isinstance(basis, str) or basis not in menu["basis"]:
        raise ValueError("Select a price basis available under this specific rule.")
    price = _money(inputs["price_aed"], positive=True)
    vnm = _money(inputs["vnm_aed"])
    failed = inputs.get("failed_shift_aed")
    menu = _shift_menu(menu, inputs.get("parts_heading"), failed)
    weight = _weight_limit(menu,inputs)
    needed = menu["basis"][basis]
    content = tolerance = combined = ceiling = same_heading = None
    exw = inputs.get("exw_aed")
    if exw is not None:
        if basis != "FOB" or menu.get("tolerance_basis") != "EXW":
            raise ValueError("A second ex-works value does not apply here.")
        exw = _money(exw, positive=True)
    elif basis == "EXW":
        exw = price
    # Each supported EXW route includes the value of the materials used.
    # Do not admit a shift-only pass on a contradictory valuation.
    if exw is not None and vnm > exw:
        raise ValueError("Reconcile the non-originating inputs with the ex-works price including all materials.")
    if needed is not None:
        content = _margin(price, vnm, 100 - needed)
        # Round only the displayed number down. Evaluate using exact decimals.
        actual = ((price - vnm) * 100 / price).quantize(Decimal("0.0001"), rounding=ROUND_FLOOR)
        content.update(required_pct=needed, displayed_pct=format(actual, "f"))
    if failed is not None:
        failed = _money(failed)
        percentage=menu.get("tolerance_by_basis",{}).get(basis,menu["tolerance"])
        if not menu["shift"] or not percentage:
            raise ValueError("This rule has no supported tariff-shift test.")
        if failed > vnm:
            raise ValueError("The non-shifting subset exceeds total non-originating material value.")
        divisor = exw if menu.get("tolerance_basis") == "EXW" else price
        if divisor is None:
            raise ValueError("Enter the separate ex-works price for this tariff-shift test.")
        tolerance = _margin(divisor, failed, percentage)
        tolerance.update(percentage=percentage, shift=menu["shift"], digits=menu["digits"],
                         basis=menu.get("tolerance_basis", basis), price_aed=float(divisor))
    if menu.get("combined"):
        low = menu["combined"][basis]
        both = _margin(price, vnm, 100 - low)
        combined = {"required_pct": low, "content": both, "shift_checked": tolerance is not None,
                    "both_within": (both["within"] and tolerance["within"]) if tolerance is not None else None}
    same = inputs.get("same_heading_aed")
    if same is not None:
        if not menu.get("same_heading_exw_pct") or not exw:
            raise ValueError("Same-heading materials need an applicable product rule and ex-works price.")
        same = _money(same)
        if same > exw:
            raise ValueError("Reconcile same-heading materials with the ex-works price including all materials.")
        if failed is not None and same < failed:
            raise ValueError("All same-heading materials cannot be below the non-originating subset.")
        # With CTH the intersection of the two sets is *exactly* the
        # declared non-shifting subset. Avoid counting it twice.
        if failed is not None and menu["shift"]=="CTH" and vnm + same - failed > exw:
            raise ValueError("Reconcile the combined material values after deducting their shared subset.")
        same_heading = _margin(exw, same, menu["same_heading_exw_pct"])
        same_heading.update(percentage=menu["same_heading_exw_pct"], basis="EXW")
    total = inputs.get("all_materials_aed")
    cap = menu.get("cap")
    if total is not None:
        if not cap or cap["materials"] != "all":
            raise ValueError("This rule does not use a ceiling on all materials.")
        total = _money(total)
        if total < vnm:
            raise ValueError("All materials cannot total less than non-originating materials.")
        if exw is not None and total > exw:
            raise ValueError("Reconcile all materials with the ex-works price including all materials.")
    if cap and (cap["materials"] == "non_originating" or total is not None):
        ceiling = _margin(price, total if cap["materials"] == "all" else vnm, cap["pct"])
        ceiling.update(percentage=cap["pct"], materials=cap["materials"], basis=basis)

    # Article 3.7(2) in the Ukrainian text disallows relief above any
    # applicable maximum. A fully satisfied shift needs no relief. Where
    # the two maxima differ, do not silently pick the larger one.
    parallel = relief = None
    if alternate := menu.get("combined_cap"):
        bound = _margin(price, vnm, alternate["pct"])
        bound.update(percentage=alternate["pct"], materials=alternate["materials"], basis=basis)
        parallel = {"ceiling": bound, "both_within": None, "state": "missing"}
    if tolerance is not None and (maximum := menu.get("tolerance_cap_pct")):
        eligible = _margin(price, vnm, maximum)
        if not failed:
            state = "unused"
        elif not tolerance["within"]:
            state = "above_tolerance"
        elif eligible["within"]:
            state = "available"
        elif parallel and parallel["ceiling"]["within"]:
            state = "review"
        else:
            state = "above_cap"
        relief = {"state": state, "maximum_pct": maximum, "total": eligible,
                  "within": None if state in {"review", "unused"} else state == "available"}
    if parallel and tolerance is not None:
        if not parallel["ceiling"]["within"] or not tolerance["within"]:
            parallel.update(both_within=False, state="outside")
        elif relief and relief["state"] == "review":
            parallel.update(both_within=None, state="review")
        elif relief and relief["within"] is False:
            parallel.update(both_within=False, state="outside")
        else:
            parallel.update(both_within=True, state="within")
    cap_test = None
    if menu.get("cap_and_shift"):
        cap_test = {"both_within":ceiling["within"] and tolerance["within"]
                    if ceiling is not None and tolerance is not None else None}
    # The limits on weight and value are alternatives. There is no combined allowance.
    if weight is not None and tolerance is not None and (Decimal(weight["failed_g"])==0)!=(failed==0):
        raise ValueError("Confirm the failing subset. One measure is zero and the other is positive.")
    if content is None and tolerance is None and ceiling is None and weight is None and same_heading is None:
        if cap and cap["materials"] == "all":
            raise ValueError("Enter the value of all materials or the value failing the tariff shift.")
        raise ValueError("Enter the value of non-originating inputs that fail the required tariff shift.")
    return {"corridor": reading["corridor"], "code": reading["code"], "on": reading["as_of"],
            "basis": basis, "price_aed": float(price), "vnm_aed": float(vnm),
            "exw_aed": float(exw) if exw else None, "combined": combined, "same_heading": same_heading,
            "parallel": parallel, "relief": relief,
            "ceiling": ceiling, "weight": weight, "cap_test":cap_test, "content": content, "tolerance": tolerance, "terms": menu,
            "eligibility_determined": False, "assumptions_only": True, "shipment_changed": False}


# All values are labelled. A cost, FOB amount, customs value and non-originating
# value must never be inferred from each other's position in unrelated chat.
AMOUNT = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.][0-9]{1,2})?"
WEIGHT = r"[0-9]{1,14}(?:[.][0-9]{1,3})?"
TRIAL = re.compile(
    r"(?:origin test|test origin|value test|اختبار المنشأ|اختبار المنشا|حساب المنشأ)"
    r"\s+(?:uae-)?(?P<iso>[a-z]{2})\s+(?:hs\s*)?(?P<hs>[0-9][0-9. -]*?(?:[a-z]|/\s*[0-9])?)"
    r"\s+(?:on\s+)?(?P<on>[0-9]{4}-[0-9]{2}-[0-9]{2})"
    r"\s+(?P<basis>exw|ex[- ]?works|سعر المصنع|fob)\s+(?:(?:aed|درهم)\s*)?(?P<price>"+AMOUNT+r")"
    r"\s+(?:vnm|non[- ]originating(?: materials)?|مواد غير منشأة)\s+(?:(?:aed|درهم)\s*)?(?P<vnm>"+AMOUNT+r")"
    r"(?:\s+(?:failed shift|failed|لم تتحول)\s+(?:(?:aed|درهم)\s*)?(?P<failed>"+AMOUNT+r"))?"
    r"(?:\s+(?:exw|سعر المصنع)\s+(?:(?:aed|درهم)\s*)?(?P<exw>"+AMOUNT+r"))?"
    r"(?:\s+(?:same heading|same|نفس البند)\s+(?:(?:aed|درهم)\s*)?(?P<same>"+AMOUNT+r"))?"
    r"(?:\s+(?:all materials|total|كل المواد)\s+(?:(?:aed|درهم)\s*)?(?P<total>"+AMOUNT+r"))?"
    r"(?:\s+(?:parts|قطع)\s+(?P<parts>same|different|نفس|مختلف))?"
    r"(?:\s+(?:weight|وزن)\s+(?P<grams>"+WEIGHT+r")\s*(?:g|غ)\s+(?:failed|لم تتحول)\s+(?P<miss>"+WEIGHT+r")\s*(?:g|غ))?")


def message(body):
    """Bounded, read-only exporter operation. Keep private numbers out of the link."""
    from cepa import national, schedules
    if not re.match(r"^(?:origin test|test origin|value test|اختبار المنشأ|اختبار المنشا|حساب المنشأ)\b", body):
        return None
    if re.match(r"^(?:origin test|test origin|value test|اختبار المنشأ|اختبار المنشا|حساب المنشأ)\s+(?:uae-)?id\b", body):
        from cepa import indonesia_market
        return indonesia_market.message(body, TRIAL)
    use = ("Send one market, code, import date and labelled amounts in AED. Example only\n"
           "Origin test NZ 3304990019D 2026-12-29 EXW 100000 VNM 65000 failed 15000",
           "أرسل السوق والرمز وتاريخ الاستيراد والمبالغ بالدرهم مع تسمياتها. مثال فقط\n"
           "اختبار المنشأ NZ 3304990019D 2026-12-29 EXW 100000 VNM 65000 failed 15000")
    m = TRIAL.fullmatch(body.replace("٬", ",").replace("٫", "."))
    if not m:
        return "market_detail", use, {}
    def number(k):
        return m[k].replace(",", "") if m[k] else None
    try:
        corridor = "UAE-" + m["iso"].upper()
        r = national.reading(corridor, m["hs"], schedules.calendar_day(m["on"]))
    except ValueError:
        return "market_detail", use, {}
    basis = "FOB" if m["basis"] == "fob" else "EXW"
    meta = {"tariff": r["link"]}
    if not terms(r):
        return "market_detail", (
            "No value test here. Confirm the full code, date and applicable rule.\n" + r["next"][0],
            "لا يتوفر حساب هنا. تأكد من الرمز والتاريخ والقاعدة المطبقة.\n" + r["next"][1]), meta
    try:
        t = evaluate(r, {"basis": basis, "price_aed": number("price"), "vnm_aed": number("vnm"),
                         "failed_shift_aed": number("failed"), "exw_aed": number("exw"),
                         "same_heading_aed": number("same"), "all_materials_aed": number("total"),
                         "parts_heading": ("same_heading" if m["parts"] in ("same","نفس") else "otherwise")
                                          if m["parts"] else None,
                         "good_g": number("grams"), "failed_g": number("miss")})
    except ValueError as err:
        return "market_detail", (str(err),
            "تحقق من أساس السعر والمبالغ. قيمة المواد التي لم تتحول جزء من قيمة المواد غير المنشأة. "
            "أدخلها فقط إذا كانت القاعدة تسمح باختبار التحول."), meta
    menu = t["terms"]
    title = f"{r['corridor']} · {r['display_code']} · {t['on']} · {basis}"
    en, ar = [title], [title]
    def result(x):
        if x["within"]:
            return f"room AED {x['room_aed']:,.2f}", f"هامش {x['room_aed']:,.2f} درهم"
        return f"over by AED {x['excess_aed']:,.2f}", f"تجاوز بقيمة {x['excess_aed']:,.2f} درهم"
    if x := t["content"]:
        headroom, headroom_ar = result(x)
        en.append(f"{menu['method']} {x['displayed_pct']}% · minimum {x['required_pct']}% · {headroom}.")
        ar.append(f"{menu['method']} {x['displayed_pct']}٪ · الحد الأدنى {x['required_pct']}٪ · {headroom_ar}.")
    if x := t["tolerance"]:
        headroom, headroom_ar = result(x)
        en.append(f"{x['shift']} tolerance {x['percentage']}% {x['basis']} · {headroom}. The subset stays in VNM.")
        ar.append(f"هامش {x['shift']} {x['percentage']}٪ {x['basis']} · {headroom_ar}. تبقى قيمة المدخلات ضمن قيمة غير المنشأ.")
    elif menu["shift"] and not t["weight"]:
        en.append(f"Add “failed” with the value of inputs missing {menu['shift']} to test tolerance.")
        ar.append(f"أضف «لم تتحول» وقيمة المدخلات التي لم تستوفِ {menu['shift']} لاختبار السماح.")
    if detail := t["relief"]:
        pct = detail["maximum_pct"]
        state = {
            "unused": ("Shift met on the figures. No tolerance used.", "تحقق التحول حسب الأرقام دون استخدام السماح."),
            "above_tolerance": ("Non-shifting inputs exceed the tolerance.", "تتجاوز المواد التي لم تتحول حد السماح."),
            "available": (f"VNM also within the {pct}% EXW limit for tolerance.", f"المواد غير المنشأة ضمن حد السماح البالغ {pct}٪ من سعر المصنع."),
            "review": (f"Hold tolerance. VNM exceeds the lower {pct}% limit. Review Art. 3.7(2).",
                       f"توقف عن تطبيق السماح. تجاوزت قيمة غير المنشأ الحد الأدنى {pct}٪. راجع المادة 3.7(2)."),
            "above_cap": (f"Tolerance blocked. VNM exceeds the applicable {pct}% EXW limit.",
                          f"السماح غير متاح. تجاوزت قيمة غير المنشأ حد {pct}٪ من سعر المصنع."),
        }[detail["state"]]
        en.append(state[0])
        ar.append(state[1])
    if p := t["parallel"]:
        headroom, headroom_ar = result(p["ceiling"])
        pct = p["ceiling"]["percentage"]
        status = {"within": ("both figures within limits", "الرقمان ضمن الحدود"),
                  "outside": ("outside limits", "خارج الحدود"),
                  "missing": ("shift missing", "لم يُحسب التحول"),
                  "review": ("hold for review", "بانتظار المراجعة")}[p["state"]]
        en.append(f"Alternative · {menu['shift']} AND VNM ≤{pct}% EXW · {headroom} on materials · {status[0]}.")
        ar.append(f"بديل · {menu['shift']} مع حد {pct}٪ من سعر المصنع للمواد غير المنشأة · {headroom_ar} · {status[1]}.")
    if x := t["combined"]:
        headroom, headroom_ar = result(x["content"])
        status = {True: ("both figures within limits", "الرقمان ضمن الحدود"),
                  False: ("outside the combined limits", "خارج الحدود المشتركة"),
                  None: ("shift missing", "لم يُحسب التحول")}[x["both_within"]]
        en.append(f"{'Alternative' if t['content'] else 'Product rule'} requires {menu['shift']} AND {menu['method']} {x['required_pct']}% · {headroom} on content · {status[0]}.")
        ar.append(f"{'يتطلب البديل' if t['content'] else 'تتطلب القاعدة'} {menu['shift']} مع {menu['method']} {x['required_pct']}٪ · {headroom_ar} للقيمة · {status[1]}.")
    if x := t["same_heading"]:
        headroom, headroom_ar = result(x)
        en.append(f"All same-heading materials · 20% EXW · {headroom}. Do not add tolerances.")
        ar.append(f"جميع مواد البند نفسه · ٢٠٪ من سعر المصنع · {headroom_ar}. لا تجمع النسب.")
    elif menu.get("same_heading_exw_pct"):
        en.append("Add “same” with all same-heading materials to check the separate 20% EXW limit.")
        ar.append("أضف «نفس البند» وقيمة جميع مواده لفحص الحد المستقل ٢٠٪ من سعر المصنع.")
    if x := t["ceiling"]:
        headroom, headroom_ar = result(x)
        target = ("All materials", "جميع المواد") if x["materials"] == "all" else ("VNM", "المواد غير المنشأة")
        if t["parallel"]:
            target = ("Independent VNM limit", "الحد المستقل للمواد غير المنشأة")
        en.append(f"{target[0]} · maximum {x['percentage']}% EXW · {headroom}. No shift tolerance added.")
        ar.append(f"{target[1]} · بحد أقصى {x['percentage']}٪ من سعر المصنع · {headroom_ar}. لم يُضف سماح للتحول.")
    elif (menu.get("cap") or {}).get("materials") == "all":
        en.append("Add “total” with all materials including originating inputs to check the value ceiling.")
        ar.append("أضف «كل المواد» مع إجمالي قيمة المواد بما فيها ذات المنشأ لفحص حد القيمة.")
    if x := t["weight"]:
        status = ("within", "ضمن") if x["within"] else ("outside", "خارج")
        en.append(f"{x['shift']} weight · {x['failed_g']} g · {status[0]} the {x['limit_g']} g limit. Do not add the value allowance.")
        ar.append(f"{x['shift']} بالوزن · {x['failed_g']} غ · {status[1]} حد {x['limit_g']} غ. لا تضف سماح القيمة.")
    if x := t["cap_test"]:
        status = {True: ("both within limits", "كلاهما ضمن الحدود"),
                  False: ("outside limits", "خارج الحدود"), None: ("missing a test", "اختبار ناقص")}[x["both_within"]]
        en.append("Both the materials cap and tariff shift are required · "+status[0]+".")
        ar.append("يشترط حد المواد وتغيّر البند معاً · "+status[1]+".")
    if menu.get("manual_route_ar"):
        en.append(menu["manual_route"])
        ar.append(menu["manual_route_ar"])
    en.append("Illustration only. Check valuation, production, transit and evidence. No shipment changed.")
    ar.append("حساب توضيحي. تحقق من التقييم والتصنيع والعبور والإثبات. لم تتغير الشحنة.")
    meta["sources"] = [{"kind": "national", "label": x["title"], "url": x["url"]} for x in menu["sources"]]
    return "market_detail", ("\n".join(en), "\n".join(ar)), meta
