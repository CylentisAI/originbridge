"""Reconcile independent recognisers, by ruled cell and document edition.

All numbers are strings as in the printed source, with a full stop as decimal
separator. Empty positions in a partial time series are None. No interpolation.
Checkable manual transcriptions can supply cells, never a predicted HS suffix.
"""
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import re

ASIA = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
JORDAN = re.compile(r"[0-9]{10}")
RATE = re.compile(r"(?:0|[1-9][0-9]{0,2})(?:[.][0-9]{1,3})?")
INVERSION = {"0303570000", "2102209000", "8441590000"}


def panels(src, stem, n, first_pass, *, located=False):
    name = f"{stem}-{n}.json"
    original = json.loads((src / "cells" / name).read_text(encoding="utf8"))
    if (original["key"],original["npage"]) != (stem,n):
        raise ValueError(name)
    previous = {(r[1],r[2]): r[3:] for r in original.get("rows", [])}
    second = {}
    if not first_pass:
        again = json.loads((src / "recrops" / name).read_text(encoding="utf8"))
        if (again["key"],again["npage"],again["width"],again["full"]) != (stem,n,original["width"],True):
            raise ValueError(name)
        for r in again.get("rows", []):
            if (r[1],r[2]) not in previous and any(min(r[2],y2)>max(r[1],y1)+3 for y1,y2 in previous):
                # Table rules moved between crops. Do not mix row covers.
                continue
            second[(r[1],r[2])] = r[3:]
    for pos in sorted(previous.keys() | second.keys()):
        before, after = previous.get(pos,[]), second.get(pos,[])
        readings = [(before[i] if i<len(before) else None,after[i] if i<len(after) else None)
               for i in range(max(len(before),len(after)))]
        yield (pos, readings) if located else readings


def agree(panel, category=False):
    readings = set()
    for cell in panel:
        if not cell:
            continue
        a, ac, b, bc = cell
        if not (a and b) or ac<50 or bc<0.88:
            continue
        a,b = a.replace(",","."),b.replace(",",".")
        if category:
            # The printed category alphabet contains A0 and A10, not AO.
            a,b = ({"AO":"A0","A1O":"A10"}.get(v,v) for v in (a,b))
        if a == b:
            readings.add(a)
    return next(iter(readings)) if len(readings)==1 else ""


def amount(panel,iso):
    value = agree(panel)
    if iso=="ID":
        if value=="MFN":
            return value
        if not value.endswith("%"):
            return None
        value = value[:-1]
    if iso=="KH" and value=="EX":
        return value
    if iso=="VN" and value=="*":
        return value
    return value if RATE.fullmatch(value) else None


def monotone(vals, ceiling=None):
    if any(x in {"MFN","*","EX"} for x in vals):
        # Mixed stages need the actual terms, including late openings.
        return len({x for x in vals if x})==1
    nums=[Decimal(x) for x in vals if x is not None]
    return (not nums or not ceiling or nums[0]<=Decimal(ceiling)) and all(a>=b for a,b in zip(nums,nums[1:]))


def cells(iso, panel):
    if iso=="ID":
        number = agree(panel[1])
    else:
        number = agree(panel[0])
    if not (JORDAN if iso=="JO" else ASIA).fullmatch(number) or number.startswith("00"):
        return
    code = number.replace(".","")
    mode,base,flag = "","","scan"
    if iso=="KH":
        base = amount(panel[1],iso) or ""
        raw = agree(panel[2],category=True)
        mode = raw if raw in {"A0","A5","A10","A15","EX"} else ""
        values = [amount(v,iso) for v in panel[3:]]
        values += [None]*(15-len(values))
        if base=="EX":
            base = ""
        if mode=="EX" and any(v not in (None,"EX") for v in values):
            values=[]
            mode=""
        if mode=="A0" and any(v is not None and v not in {"0","0.0","0.00"} for v in values):
            values=[]
            mode=""
    elif iso=="ID":
        values = [amount(v,iso) for v in panel[2:]]
        if len(values)!=11:
            raise ValueError("Incomplete PMK capture. Use all_years=True.")
    elif iso=="VN":
        values = [amount(v,iso) for v in panel[1:]]
    else:
        if code in INVERSION:
            return code,"","",[],"source_order"
        base=amount(panel[1],iso) or ""
        values=[amount(panel[2],iso)]
        if not base:
            values=[]
    if not monotone(values,base):
        flag="terms"
        if iso in ("KH","JO"):
            base=""
        values=[]
    if not any(values):
        values=[]
        if flag=="scan":
            flag="page"
    elif any(v is None for v in values):
        flag="partial"
    return code,base,mode,values,flag


def compare(item,record):
    """Abort rather than resolve a conflicting amount through precedence."""
    def equivalent(a,b):
        if a in (None,"") or b in (None,""):
            return True
        if RATE.fullmatch(a) and RATE.fullmatch(b):
            return Decimal(a)==Decimal(b)
        return a==b
    code,loc,base,mode,series,_ = item
    if (not equivalent(base,record["base"]) or not equivalent(mode,record["category"])
            or any(not equivalent(x,y) for x,y in zip(series,record['periods']))):
        raise ValueError(f"Independent readings conflict on {code} at {loc}. {item!r}")


def scan_rows(src, iso, records, reviewed, first_pass=False):
    found={}
    for part,record in enumerate(records):
        stem=Path(record["file"]).stem
        lo,hi=record["pages"]
        for p in range(lo,hi+1):
            for panel in panels(src,stem,p,first_pass):
                r=cells(iso,panel)
                if not r:
                    continue
                code,base,mode,values,flag=r
                loc=p+part*200
                key=loc,code
                if key in found:
                    found[key]=[code,loc,"","",[],"duplicate"]
                else:
                    found[key]=[code,loc,base,mode,values,flag]
    for record in reviewed:
        key=record["locator"],record["code"]
        if key in found:
            compare(found[key],record)
        found[key]=[record["code"],record["locator"],record["base"],record["category"],
                    record["periods"],"checked_scan"]
    rows=[found[key] for key in sorted(found)]
    counts=Counter(row[0] for row in rows)
    for i,row in enumerate(rows):
        if row[-1]=="source_order":
            continue
        if counts[row[0]]!=1:
            row[2:]=["","",[],"duplicate"]
        if i>0 and row[0]<rows[i-1][0] and rows[i-1][-1]!="source_order":
            raise ValueError(f"Out-of-order scan {iso} at {rows[i-1][:2]} {row[:2]}")
    yield from rows
