"""Annex B. Retain direct visual transcriptions and check the annual grid.

The quota columns contain merged cells and a separate annual table on
pp.496–497. The 2023 amounts are read directly from the printed cells.
"""
from __future__ import annotations

from .vision import bands, binary, clean, crop, cv2, distances, feature, np, require, slices

# Coarse table limits from the signed scans, keyed by (page, SPECIAL group).

areas = {
    (490, 1): (810, 2230),
    (491, 1): (250, 2240),
    (492, 1): (260, 1500),
    (493, 2): (490, 2230),
    (494, 2): (245, 2260),
    (495, 2): (248, 1160),
    (495, 3): (1600, 2250),
    (496, 3): (270, 1355),
    (497, 4): (1170, 2280),
    (498, 4): (250, 1125),
}


def qborders(g, lo, hi):
    mask = cv2.morphologyEx(g[lo:hi], cv2.MORPH_OPEN, np.ones((43, 1), np.uint8))
    return [(a + b) // 2 for a, b in bands(mask.sum(0) > 0.6 * (hi - lo), 5)]


def qmarkers(g, lo, hi):
    bit = cv2.morphologyEx(g[:, 310:423], cv2.MORPH_OPEN, np.ones((1, 45), np.uint8))
    return [(a, b) for a, b in bands(bit.sum(1) > 75, 4) if a >= lo and b <= hi]


def tabcol(g, x, x2, levels):
    strip = g[:, x + 14 : x2 - 15]
    ink = cv2.morphologyEx(strip, cv2.MORPH_OPEN, np.ones((1, 43), np.uint8))
    bands_here = bands(ink.sum(1) > 0.6 * strip.shape[1], 4)
    return [next(((a, b) for a, b in bands_here if abs(a - u) < 17), None) for u, _ in levels]


def qlines(n, k, g):
    lo, hi = areas[n, k]
    rows = qmarkers(g, lo, hi)[2:]
    b = qborders(g, rows[0][0], rows[0][0] + 240)
    nums = [0, 1, *range(4, 15), len(b) - 2]
    rois = {j: tabcol(g, b[j], b[j + 1], rows) for j in nums}
    require(len(b) == (17 if k == 3 else 18) and all(all(z) for z in rois.values()), ("Annex B grid", n, k))
    for i in range(len(rows) - 1):
        m = []
        locations = []
        for j in nums:
            a = rois[j][i][1] + 1
            z = rois[j][i + 1][0] - 1
            left = b[j] + 10
            right = b[j + 1] - 10
            locations.append([a, z, left, right])
            m.append(g[a:z, left:right])
        yield m, locations


def _ink(c):
    d = clean(c[:80])
    g, lab, stats, ctr = cv2.connectedComponentsWithStats(d)
    keep = stats[:, 4] > 11
    keep[0] = False
    return crop(keep[lab].astype(np.uint8))


# Section B is set in a different size. First-page prototypes come directly
# from the inspected occurrences at (table row, printed year column).
_DIGITS = {
    (1, 6): "9",
    (1, 7): "6",
    (1, 8): "3",
    (1, 9): "0",
    (2, 5): "4",
    (2, 7): "2",
    (2, 8): "1",
    (3, 5): "8",
}


def _leading(im):
    start, end = slices(im)[0]
    return feature(im[:, start:end])


def _value(im, anchors):
    """Check a visually read token, including the MFN and no-quota layouts."""
    h, w = im.shape
    if 55 <= h <= 57:
        if 88 <= w <= 91:
            return "M50"  # 50% MFN, two lines
        if 160 <= w <= 163:
            return "ZERO"  # printed 0% plus 'tanpa kuota'
    if 21 <= h <= 26:
        if 62 <= w <= 64:
            return "M"
        if 135 <= w <= 136 or 162 <= w <= 164:
            return "M50"  # single line (with or without decimal)
        if w == 86:
            return "12"
        if 66 <= w <= 74:
            distances_, order = distances([_leading(im)], np.stack(list(anchors.values())), 2)
            require(
                distances_[0, 0] < 37000 and distances_[0, 1] - distances_[0, 0] >= 700, "weak quota glyph"
            )
            return list(anchors)[order[0, 0]]
    raise ValueError("Changed Annex B term shape")


def read_quotas(pdf, labels):
    by_table = {}
    for text in labels["quota_table"]:
        values = text.split()
        if len(values) == 2:
            key = tuple(map(int, values))
            by_table[key] = []
        else:
            serial, code, pattern, *fields = values
            by_table[key].append((serial, code, labels["visual_sequences"][pattern], fields))
    require(by_table.keys() == areas.keys(), "Annex B coverage")
    result = []
    anchors = {}
    for page, group in areas:
        table = list(qlines(page, group, binary(pdf, page)))
        seen = by_table[page, group]
        require(len(table) == len(seen), ("Annex B row count", page, group))
        if page == 490:
            anchors = {
                token: _leading(_ink(table[i - 1][0][column - 3])) for (i, column), token in _DIGITS.items()
            }
        for row, ((raw, _), (serial, code, annual, fields)) in enumerate(zip(table, seen), 1):
            require(raw[0].sum() > 100 and raw[1].sum() > 100, ("missing quota identifiers", page, row))
            inside = [_value(_ink(cell), anchors) for cell in raw[2:-1]]
            outside = _value(_ink(raw[-1]), anchors)
            expected = annual if group == 2 else [*annual[:10], "ZERO"]
            require(
                inside == expected and outside == ("M" if group == 2 else "M50"),
                ("quota period or unit", page, group, row, inside, outside),
            )
            result.append([page, group, row, serial, code, annual, *fields])
    require(len(result) == 89, "quota lines")
    return result
