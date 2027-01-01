"""Recover the Cambodian offer from printed cells.

Two OCR engines, two crops per page. Where confidence is insufficient,
use separately stored readings from the same cell. No stage interpolation
or other country's schedule can provide a missing field. Re-run the visual
review if the page geometry or accepted readings change.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .confirmed import agree, amount, cells, compare, monotone, panels


def printed(row, pos):
    if pos >= len(row):
        return ""
    if pos == 2:
        return agree(row[pos], category=True)
    return amount(row[pos], "KH") or ""


def align(src, source, annual, reviewed):
    if (
        source["sha256"] != annual["source_sha256"]
        or source["pages"] != annual["pages"]
        or annual["lines"] != 11414
    ):
        raise ValueError("Review the Cambodian tariff against this edition")
    stem = Path(source["file"]).stem
    lo, hi = source["pages"]
    patches = {int(k): v for k, v in annual["patches"].items()}
    merged = {int(k): v for k, v in annual["merged"].items()}
    independent = {r["serial"]: r for r in reviewed}
    used = Counter()
    out = []
    trace = []

    def add(page, code, values, flag):
        number = len(out) + 1
        base, stage, *series = values
        if (
            len(code) != 8
            or not code.isascii()
            or not code.isdigit()
            or len(series) != 15
            or out
            and (code <= out[-1][0] or page < out[-1][1])
        ):
            raise ValueError(f"Unexpected Cambodian row {number}")
        if stage not in {"A0", "A5", "A10", "A15", "EX"} and flag != "stage_unclear":
            raise ValueError(f"Unresolved category at {number}")
        if flag == "unit":
            if stage != "EX" or base not in {"15 / 0.02$/l", "0 / 0.04$/l"}:
                raise ValueError(f"Recheck both printed charges at {number}")
        elif base not in {"0", "7", "15", "35"}:
            raise ValueError(f"Recheck base at {number}")
        if stage == "EX":
            if set(series) != {"EX"}:
                raise ValueError(f"Conflicting exclusion at {number}")
        elif (
            any(not t or t == "EX" for t in series)
            or not monotone(series, base)
            or series[-1] != "0.00"
            or (stage == "A0" and set(series) != {"0.00"})
        ):
            raise ValueError(f"Recheck annual columns at {number}")
        item = [code, page, base, stage, series, flag]
        check = independent.pop(number, None)
        if check:
            if (check["code"], check["locator"]) != (code, page):
                raise ValueError(f"Recheck printed serial {number}")
            compare(item, check)
            item[-1] = "checked_scan"
        out.append(item)

    for p in range(lo, hi + 1):
        for i, (pos, pan) in enumerate(panels(src, stem, p, False, located=True)):
            if p == 25 and i == 0:  # header
                continue
            while len(out) + 1 in merged:
                page, code, *values = merged.pop(len(out) + 1)
                add(page, code, values, "scan")
            k = len(out) + 1
            reading = cells("KH", pan)
            raw = reading[0] if reading else ""
            fields = [printed(pan, c) for c in range(1, 18)]
            trace.append([p, i, pos, [raw, *fields]])
            manual, edits, note = patches.pop(k, ("", {}, ""))
            if bool(raw) == bool(manual):
                raise ValueError(f"Unresolved or changed printed code at {k}")
            if manual:
                used["visual-hs"] += 1
            for col, (value, method) in edits.items():
                index = int(col) - 1
                if not 0 <= index < 17 or fields[index] or method not in {"v", "g"}:
                    raise ValueError(f"Unmatched Cambodian review {k}/{col}")
                fields[index] = value
                used["visual" if method == "v" else "glyph"] += 1
            used["dual"] += 17 - len(edits)
            add(p, raw or manual, fields, note or "scan")
    digest = sha256(json.dumps(trace, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    if (
        patches
        or merged
        or independent
        or len(out) != annual["lines"]
        or any(annual["reviewed_cells"][k] != v for k, v in used.items())
        or digest != annual["readings_sha256"]
    ):
        raise ValueError("Cambodian grid or readings changed. Review before rebuilding.")
    return out
