"""Restore the Jordanian import schedule without repairing its printed anomalies.

Read the physical grid separately from the two OCR passes. Reconcile every
agreement code, page and pair of cells from earlier extractions. Source order
is checked before the shared index sorts. Never convert a printed percent,
per-litre amount or GAFTA fraction into a new ad valorem CEPA rate.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from .confirmed import INVERSION, cells, panels, scan_rows


def _rows(src, pdf, page):
    from .scan import cv2, deskew, groups, np
    name = f"U-JO-{page}.json"
    first = json.loads((src/"cells"/name).read_bytes())
    xs = first["xs"]
    if len(xs) != 5:
        xs = json.loads((src/"recrops"/name).read_bytes())["xs"]
    if len(xs) != 5:
        raise ValueError(f"Missing Jordan columns on p. {page}")
    grey, _ = deskew(pdf[page-1], first["width"])
    black = cv2.threshold(grey, 205, 255, cv2.THRESH_BINARY_INV)[1]
    left, right = xs[0], xs[-1]
    w = right - left
    rules = cv2.morphologyEx(black[:,left:right], cv2.MORPH_OPEN, np.ones((1,int(w*.029)),np.uint8))
    ys = groups(np.where((rules > 0).sum(axis=1) > .27*w)[0], gap=8)
    candidates = list(panels(src, "U-JO", page, False, located=True))
    physical = []
    for j, (top, bottom) in enumerate(zip(ys, ys[1:])):
        if bottom - top < 10:
            continue
        # Header fragments over the first line on the first three pages.
        if (page,j) in {(15,0),(16,0),(16,1),(17,0),(17,1)}:
            continue
        if page == 47 and j == 34:
            # A second ruling through the lower part of 2906.12.0000.
            if not physical or physical[-1][1] != top or bottom - top != 13:
                raise ValueError("Check the interruption on Jordan p. 47")
            physical[-1] = physical[-1][0], bottom
            continue
        physical.append((top,bottom))
    for i, (top,bottom) in enumerate(physical,1):
        records = [cells("JO", v) for (a,b),v in candidates if top <= (a+b)/2 < bottom and v]
        records = [r for r in records if r]
        if len(records)>1:
            raise ValueError(f"Multiple code readings p. {page}, row {i}")
        yield i, records[0] if records else None


def align(src: Path, record: dict, visual: dict, checks: list):
    import pymupdf as fitz
    if visual["sha256"] != record["sha256"] or record["pages"] != visual["pages"] or record["pages"] != [15,155]:
        raise ValueError("Jordan table edition changed")
    previous = list(scan_rows(src,"JO",[record],checks))
    existing = {(x[1],x[0]):x for x in previous}
    transcribed = {(page,n):(code,base,gafta) for page,n,code,base,gafta in visual["rows"]}
    if len(existing) != len(previous) or len(transcribed) != len(visual["rows"]):
        raise ValueError("Duplicate Jordan review locator")
    rows, short = [], []
    with fitz.open(src / record["file"]) as doc:
        for page in range(15,156):
            physical = list(_rows(src,doc,page))
            if len(physical) != visual["row_counts"][page-15]:
                raise ValueError(f"Jordan physical row count changed on page {page}")
            for pos, scanned in physical:
                manual = transcribed.pop((page,pos),None)
                if manual:
                    code,base,gafta = manual
                    if scanned and (scanned[0]!=code or (scanned[1] and scanned[1]!=base)
                                    or (scanned[3] and scanned[3]!=[gafta])):
                        raise ValueError(f"Jordan OCR and page image conflict {manual} p. {page}")
                    if len(code) != 10:
                        short.append([page,pos,*manual])
                        continue
                    flag = ("source_order" if code in INVERSION else "jo_litre" if base.endswith(" JD/Liter")
                            else "jo_percent" if base.endswith("%") else "visual")
                    row = [code,page,base,"",[gafta],flag]
                elif scanned:
                    code = scanned[0]
                    row = existing[page,code]
                else:
                    raise ValueError(f"No printed code p. {page} row {pos}")
                prior = existing.pop((page,code),None)
                if prior and ((prior[2] and prior[2]!=row[2]) or (prior[4] and prior[4]!=row[4])):
                    raise ValueError("New evidence conflicts with prior checked line "+code)
                if not row[2] or len(row[4])!=1 or not row[4][0]:
                    raise ValueError("Unresolved Jordan rate "+code)
                rows.append(row)
    if (short != [[102,1,"721310000","25%","0"]] or transcribed or existing
            or len(rows) != 6996 or len(set(r[0] for r in rows)) != 6995
            or Counter(r[5] for r in rows)["jo_litre"] != 36):
        raise ValueError("Check Jordan code length, sources and count")
    jumps = [(a[0],b[0]) for a,b in zip(rows,rows[1:]) if a[0] >= b[0]]
    if jumps != [("0304560000","0303570000"), ("2102209000","2101300000"), ("8541510000","8441590000")]:
        raise ValueError("Jordan source order differs")
    return rows
