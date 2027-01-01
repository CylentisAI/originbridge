"""Dated readings of the two founding schedules and checked partner lines.

No treatment is inferred from an unchecked row. This is tariff arithmetic
for a hypothetical qualifying import. It never decides origin or a filing.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
import re

from cepa import national_data as data

D=Decimal
ZERO=D(0)
TENTH=D("0.1")
CENT=D("0.01")
EXCLUDED={
    "KR":{"X"},"CL":{"EX"},"RS":{"EX"},"CD":{"C"},"CR":{"E"},"AZ":{"EX"},
    "GE":{"C"},"KH":{"EX"},"EAEU":{"EX"},"IL":{"X"},"MU":{"Exclusion","exclusion"},
    "UA":{"Виключення"},
}
IMMEDIATE={"AZ":"E(0)","CD":"A0","CR":"A","GE":"A","IL":"0","KH":"A0",
           "KR":"A","MU":"Immediate","NZ":"UAE-1","UA":"E(0)"}
LINEAR={"KR":{"B":5,"C":10},"CR":{"B3":3,"B5":5,"B10":10},"IL":{"3":3,"5":5}}
# Classification exceptions independently identified while checking national sources.
# A match in a historical table must not undo a known hold.
NOTES={
    "KR":{"8481802000":"The 2026 Korean portal splits this old code. Confirm the new HSK suffix."},
    "GE":{c:"The capacity wording conflicts in the English schedule. Obtain a ruling on the two-litre threshold."
          for c in ("39233010100","39233010900")},
    "MU":{"39233000":"The national tariff now splits this line. Reclassify the bottle.",
          "33049990":"A later subdivision separates baby lotions. Reconfirm this residual code.",
          "76101000":"Quota of 315,000 kg at 5%. Confirm remaining allocation and the general over-quota duty."},
    "IL":{"8481804000":"The description is clipped on page 332. Confirm the exception against the full text and current tariff."},
}


def decimal(value):
    s=str(value)
    if s=="Duty Free":
        return ZERO
    if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,6})?",s):
        return None
    return D(s)


def money(val):
    return float(val.quantize(CENT,rounding=ROUND_HALF_UP))


def comparison(value,base,rate):
    if rate is None or value is None:
        return None
    amount=D(str(value))
    if not amount.is_finite() or amount<=0 or amount>D("10000000000000") or amount.as_tuple().exponent < -2:
        raise ValueError("Use a positive assumed customs value in AED, with at most two decimal places.")
    preference=money(amount*rate/100)
    comparator=money(amount*base/100) if base is not None else None
    return {"value_aed":float(amount),"preference_aed":preference,"base_aed":comparator,
            "difference_aed":money(D(str(comparator))-D(str(preference))) if comparator is not None else None,
            "relief_aed":money(max(ZERO,D(str(comparator))-D(str(preference)))) if comparator is not None else None,
            "illustrative":True,"includes_other_charges":False}


def _read(iso,row,when,entry,base):
    """Use exact printed columns where available. Return no value outside dated support."""
    code,loc,_,mode,series,flag=row
    n=when.year-entry.year
    if iso=="NZ" and when.isoformat()!=data.SOURCES["NZ"]["sources"][1]["retrieved"]:
        return None,None
    if mode and mode==IMMEDIATE.get(iso):
        return ZERO,"entry"
    if mode in LINEAR.get(iso,{}):
        count=LINEAR[iso][mode]
        if base is None:
            return None,None
        pct=base*D(max(0,count-n-1))/count
        # Specific duties never enter this path. Interim ad valorem
        # calculations use the agreed downward tenth-of-a-point rule.
        return pct.quantize(TENTH,rounding=ROUND_FLOOR),"Y"+str(min(count,n+1))
    if iso=="IL" and mode=="MFN-25%" and base is not None:
        return base*D("0.75"),"MFN-25%"
    if not series:
        return None,None
    col=None
    if iso=="UA":
        # The remaining stages are printed, but calendar vs anniversary
        # rollover still needs confirmation. No projection beyond 2026.
        if mode in {"E(3)","E(5)"} and n==0:
            col=0
    elif iso=="MU" and mode=="Gradual":
        col=min(4,n-int((when.month,when.day)<(entry.month,entry.day)))
    elif iso=="VN" and when.year<=2027:
        col=n
    elif iso=="TR" and date(2026,8,27)<=when<=date(2026,12,31):
        col=0
    elif iso in {"MY","ID","EAEU","CL","RS"}:
        col=min(n,len(series)-1)
    if col is None or not 0<=col<len(series):
        return None,None
    return decimal(series[col]),data.SOURCES[iso]["periods"][col]


def stage(iso,row,check,when,*,unique=True):
    """Regime-specific meaning. For instance category C differs between Korea and Georgia."""
    code,loc,raw,mode,series,flag=row
    entry=date.fromisoformat(data.REVIEWS[iso]["entry"])
    base=decimal(raw)
    if iso=="JO":
        base=None  # Mixed units and GAFTA continuity. No conversion to a CEPA rate.
    if when<entry:
        return "before_entry",None,None,None
    if not unique or flag=="source_order":
        return "collision",None,None,None
    if flag=="quota" or mode=="TRQ" or (iso=="MU" and code=="76101000"):
        return "quota",None,None,None
    if code in NOTES.get(iso,{}):
        return "conditions",None,None,None
    if iso=="NZ" and mode.startswith("NML"):
        return "normal_only",None,None,None
    if flag=="split":
        return "split",None,None,None
    if flag=="locator":
        return "locator",None,None,None
    if flag in {"unit","jo_litre","jo_percent"}:
        return "conditions",None,None,None
    if flag=="stage_unclear":
        return "stage_review",None,None,None
    if iso=="VN":
        if when.year>2027:
            return "period_review",None,None,None
        if series[when.year-entry.year]=="*":
            return "excluded",None,None,None
    if not check:
        return "unchecked",None,None,None
    if (mode in EXCLUDED.get(iso,set()) or (iso=="MY" and series and set(series)=={"N.O."})
            or (iso=="ID" and series and set(series)=={"MFN"})):
        return "excluded",None,None,None
    if flag not in ("","checked_scan"):
        return "conditions",None,None,None
    if not check["staging_verified"]:
        return "stage_review",None,None,None
    pref,period=_read(iso,row,when,entry,base)
    if pref is None:
        return "period_review",None,None,None
    if not check["rule_verified"]:
        return "rule_review",None,pref,period
    if base is not None and pref>base:
        return "conditions",None,None,None
    return ("rate_only" if base is None else "comparison"),base,pref,period
