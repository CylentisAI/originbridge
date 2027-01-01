"""Align the Indonesian concession against the separate Ministry classification.

The serial cross-check only identifies possible lines in PMK 87/2023. No
rates are read from PMK 50/2026. Both editions remain separately pinned.
"""
from bisect import bisect_right
from collections import defaultdict
import json
import math
from decimal import Decimal
import re

import pymupdf as fitz

from .confirmed import ASIA, RATE, amount, cells, compare, panels, monotone


def identities(pdf, index):
    """Use the printed code column, and the adjacent identifier when present."""
    left, right = (110, 185) if index else (80, 135)
    with fitz.open(pdf) as doc:
        for page in range(1 if index else 7, 422 if index else 490):
            words = doc[page-1].get_text("words")
            for x, y, _, _, text, *_ in words:
                if not left < x < right or not ASIA.fullmatch(text):
                    continue
                numbers = [v for a,b,c,_,v,*_ in words if 32 < a < x-6 and c < x and
                           abs(b-y) < 3.2 and re.fullmatch("[0-9]{1,5}", v)]
                yield text.replace(".", ""), page, int(numbers[0]) if len(numbers) == 1 else None


def reference(pdf):
    result = {}
    for code, _, serial in identities(pdf, True):
        if code[:2] < "98":
            if serial != len(result)+1 or code in result:
                raise ValueError(f"Classification order at {code}/{serial} has changed")
            result[code] = serial
    if len(result) != 11414 or sorted(result) != list(result):
        raise ValueError("Review the new classification before rebuilding")
    return result


def observations(pair):
    return {v for entry in pair if entry for v in entry[::2] if v}


def corroborate(panel, serials, original):
    # Requiring an independent print occurrence avoids the case where the
    # same damaged digit fooled both engines. An uncorroborated reading is
    # accepted only with dual confidence and a known national code. Complete
    # ordering, coverage and visual gap checks are required below.
    codes = {v.replace(".", "").replace(",", "") for v in observations(panel[1])}
    codes.intersection_update(serials)
    identifiers = observations(panel[0])
    found = {k for k in codes if str(serials[k]) in identifiers} or codes & original
    if len(found) == 1:
        return found.pop()
    if not found and len(codes) == 1:
        fresh = cells("ID", panel)
        if fresh and fresh[0] in codes:
            return fresh[0]
    if found:
        raise ValueError(f"Competing code readings {found}")
    return None


def rate(pair):
    agreed = amount(pair, "ID")
    if not agreed:
        return None
    # A separate high-confidence incompatible rate makes the cell unknown.
    for cell in pair:
        if not cell:
            continue
        for raw, conf, minimum in ((cell[0],cell[1],50),(cell[2],cell[3],.88)):
            if conf < minimum:
                continue
            if raw == "MFN" and agreed != "MFN":
                return None
            number = raw[:-1].replace(",", ".") if raw.endswith("%") else ""
            if RATE.fullmatch(number) and (agreed == "MFN" or Decimal(number) != Decimal(agreed)):
                return None
    return agreed


TERM=re.compile(r"(?:MFN|(?:0|[1-9][0-9]{0,2})\.[0-9]%)")


def printed_amounts(page, grid, locations):
    """Re-read the embedded Ministry OCR at the centre of each ruled period cell.

    Undo the page deskew geometrically. Only a single complete amount in the
    expected cell may corroborate another reading. Never use column adjacency.
    """
    out = defaultdict(list)
    if not locations:
        return {}
    h = page.rect.height
    w = page.rect.width
    scale = grid["width"]/w
    a = math.radians(grid["angle"])
    cs, sn = math.cos(a), math.sin(a)
    xs = grid["xs"]
    if len(xs) != 16:
        return {}
    tops = [r[0] for r in locations]
    for x0, y0, x1, y1, value, *_ in page.get_text("words"):
        x, y = (x0+x1-w)*0.5, (y0+y1-h)*0.5
        u, v = (w/2+cs*x+sn*y)*scale, (h/2+cs*y-sn*x)*scale
        i = bisect_right(tops, v)-1
        j = bisect_right(xs, u)-1
        if i < 0 or not 4 <= j < 15:
            continue
        lo, hi = locations[i]
        if (lo+4 < v < hi-4 and xs[j]+12 < u < xs[j+1]-12):
            out[(locations[i], j-4)].append(value.replace(",","."))
    return {key: vals[0] for key, vals in out.items()
            if len(vals)==1 and TERM.fullmatch(vals[0])}

def read_period(pair, printed):
    """Use a second, independent Ministry text occurrence only at the same position."""
    anchor = rate(pair)
    if anchor:
        if printed and printed.rstrip("%") != anchor:
            return None
        return anchor
    if not printed:
        return None
    observed = set()
    for cell in pair:
        if cell:
            for value, conf, threshold in ((cell[0],cell[1],50), (cell[2],cell[3],.88)):
                v = value.replace(",",".")
                if conf >= threshold and TERM.fullmatch(v):
                    observed.add(v)
    return printed.rstrip("%") if observed == {printed} else None


def ruled_pages(src, pdf):
    with fitz.open(pdf) as document:
        for p in range(7,490):
            readings=list(panels(src,"ID",p,False,located=True))
            grid=json.loads((src/"cells"/f"ID-{p}.json").read_bytes())
            # Use the second sweep's merged double rules for text geometry.
            grid["xs"]=json.loads((src/"recrops"/f"ID-{p}.json").read_bytes())["xs"]
            word=printed_amounts(document[p-1],grid,[pos for pos,_ in readings])
            yield p,readings,word


def aligned_rows(src, annex, classification, manual, checks, annual, quotas):
    ref = reference(classification)
    raw_page = defaultdict(set)
    for code, page, _ in identities(annex, False):
        raw_page[page].add(code)
    split, prior, result = set(manual["split"]), 0, {}
    detected = set()
    pending = dict(annual["cells"])
    for p, readings, word in ruled_pages(src,annex):
        for pos, panel in readings:
            code = corroborate(panel, ref, raw_page[p])
            if not code:
                continue
            if ref[code] < prior or (ref[code] == prior and code not in split):
                raise ValueError(f"Code {code} on p. {p} duplicates or precedes prior item")
            prior = ref[code]
            if any("spli" in s.lower() for cell in panel[2:] for s in observations(cell)):
                detected.add(code)
            if code in split:
                result.setdefault(code, [code, p, "", "SPLIT", [], "split"])
                continue
            if code in quotas["lines"]:
                # Annex A only points to the special treatment. The percentages,
                # relative MFN formulas and shared limits are in Annex B.
                result[code]=[code, p, "", "SPECIAL-"+str(quotas["lines"][code]["group"]), [], "quota"]
                continue
            periods = [read_period(pair,word.get((pos,i))) for i,pair in enumerate(panel[2:])]
            if code in pending:
                page, fixes=pending.pop(code)
                if (p!=page or not fixes or len({j for j,v in fixes})!=len(fixes)
                        or any(not 0<=j<11 or (v!="MFN" and not RATE.fullmatch(v)) for j,v in fixes)):
                    raise ValueError(f"Unexpected visual cell locator for {code}")
                for j,value in fixes:
                    # Two OCR engines read 3 instead of the printed 5 at
                    # serial 7073, p.303. Retain the original crops in QA.
                    if periods[j] not in (None,value) and (code,j,periods[j],value)!=("76149019",4,"3.0","5.0"):
                        raise ValueError(f"Conflicting cell on p. {p} {code} {j} {periods[j]} vs {value}")
                    periods[j]=value
            if len(periods) != 11:
                raise ValueError(f"Eleven original columns required on p. {p}")
            flag = "scan"
            if not monotone(periods):
                flag, periods = "terms", []
            elif not any(periods):
                flag, periods = "page", []
            elif None in periods:
                flag = "partial"
            result[code] = [code, p, "", "", periods, flag]
    if pending:
        raise ValueError(f"Unapplied visual readings {list(pending)[:4]}")
    if detected != split:
        raise ValueError(f"Review split treatments for {detected ^ split}")
    for code, item in manual["transcribed"].items():
        p, periods = item["locator"], item["periods"]
        if (ref[code] != item["serial"] or code in split or len(periods) != 11 or
                not monotone(periods) or not all(v=="MFN" or RATE.fullmatch(v) for v in periods)):
            raise ValueError(f"Invalid manual transcription of {code}")
        if code in result:
            if result[code][1] != p:
                raise ValueError(f"Check original page for {code}")
            compare(result[code], {**item, "base":"", "category":""})
        result[code] = [code, p, "", "", periods, "transcribed"]
    if set(result) != ref.keys():
        raise ValueError(f"Classification coverage mismatch {set(result) ^ ref.keys()}")
    for item in checks:
        code, p = item["code"], item["locator"]
        if ref[code] != item["serial"] or result[code][1] != p or code in split:
            raise ValueError(f"Review identifier or page mismatch for {code}")
        compare(result[code], item)
        result[code] = [code, p, item["base"], item["category"], item["periods"], "checked_scan"]
    for code,row in result.items():
        if row[5] not in ("split","quota") and (len(row[4])!=11 or None in row[4]):
            raise ValueError(f"Unresolved {code}, review source {row}")
    pages = [result[k][1] for k in ref]
    if pages != sorted(pages):
        raise ValueError("Printed page numbers are out of sequence")
    return [result[code] for code in ref]
