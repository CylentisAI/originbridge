"""Second pass through all columns of India's Annex 2A. Keep full condition text."""
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal
import re

import fitz


def source_pdf(path):
    doc = fitz.open(path)
    for page in doc:
        if page.number == 0:
            continue
        assert abs(page.rect.width - 841.68) < 0.1
        lines = [r["rect"] for r in page.get_drawings()]
        vertical = sorted(set(round((q.x0 + q.x1) / 2, 1) for q in lines if q.width < 1.5 and q.height > 85))
        assert len(vertical) == 17, (page.number + 1, vertical)
        horizontal = [(q.x0, q.x1, (q.y0 + q.y1) / 2) for q in lines if q.height < 1.3 and q.width > 15]
        cells = [
            sorted({round(y, 2) for x0, x1, y in horizontal if x0 < (left + right) / 2 < x1})
            for left, right in zip(vertical, vertical[1:])
        ]
        for n, edges in enumerate(cells):
            if edges[-1] < cells[0][-1]:
                edges.append(cells[0][-1])
        by_pos = defaultdict(list)
        anchors = []
        for x0, y0, x1, y1, w, *_ in page.get_text("words"):
            x = (x0 + x1) / 2
            y = (y0 + y1) / 2
            n = bisect_right(vertical, x) - 1
            if not 0 <= n < 16:
                continue
            k = bisect_right(cells[n], y) - 1
            if k < 0 or k >= len(cells[n]) - 1:
                continue
            by_pos[n, k].append((round(y, 1), x, w))
            if n == 1 and re.fullmatch(r"\d{7,8}", w):
                anchors.append((y, w.zfill(8)))
        for y, code in sorted(anchors):
            raw = []
            ranges = []
            for n, edges in enumerate(cells):
                k = bisect_right(edges, y) - 1
                assert 0 <= k < len(edges) - 1, (page.number + 1, n, y)
                raw.append(" ".join(z[-1] for z in sorted(by_pos[n, k])))
                ranges.append(edges[k : k + 2])
            assert raw[1].zfill(8) == code and raw[0].isdigit(), (page.number + 1, code, raw[:2])
            yield {
                "code": code,
                "serial": int(raw[0]),
                "page": page.number + 1,
                "description": raw[2],
                "standard": raw[3],
                "effective": raw[4],
                "category": raw[5],
                "periods": raw[6:],
                "product_y": ranges[1],
                "category_y": ranges[5],
                "period_y": ranges[6],
            }


def number(x):
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", x):
        if not 0 <= Decimal(x) <= 1000:
            raise ValueError(x)
        return float(x)


def proposed(y):
    form = y["category"]
    base = number(y["effective"])
    series = [number(q) for q in y["periods"]]
    assert len(series) == 10
    if "TRQ" in form or any("TRQ" in v for v in y["periods"]):
        modality = "QUOTA"
    elif form == "EXC":
        assert y["periods"] == ["EXC"] * 10
        modality = "EXC"
    elif base is None or None in series:
        modality = "CHECK"
    else:
        modality = form.split()[0]
        assert modality in ("TR", "TEP", "TEI")
        if modality == "TEI":
            assert series == [0] * 10
    if modality in ("QUOTA", "EXC", "CHECK"):
        base = None
        series = []
    return [y["serial"], y["page"], modality, base, series]


def register(path, frozen, review):
    """Reconcile every code before accepting the reviewed replacements."""
    result = {}
    for raw in source_pdf(path):
        code = raw["code"]
        key = review["IN"].get(code)
        if key and (raw != key["raw"] or key["existing"] != frozen[code]):
            raise ValueError(f"Unexpected review input {code}")
        if (
            code in result
            or raw["serial"] != len(result) + 1
            or proposed(raw) != (key["proposed"] if key else frozen[code])
        ):
            raise ValueError(f"Unexpected India Annex 2A observation {code}")
        result[code] = {k: raw[k] for k in ("description", "standard", "effective", "category", "periods")}
    if len(result) != 11908 or result.keys() != frozen.keys() or len(review["IN"]) != 18:
        raise ValueError("Unexpected India Annex coverage")
    return result
