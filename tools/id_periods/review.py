"""Optional local witness export for a PMK 87 replay. Source crops stay offline."""
from __future__ import annotations

import csv
from hashlib import sha256
from itertools import groupby

from .vision import binary, cv2, np, require
from .quota import qlines


def _sheet(folder, prefix, images, width, columns):
    # Preserve the unfiltered glyphs. The caption is a coordinate, never
    # a suggested answer. A reviewer can transcribe independently.
    per_page = columns * 18
    for start in range(0, len(images), per_page):
        portion = images[start : start + per_page]
        canvas = np.full((64 * ((len(portion) + columns - 1) // columns), width * columns), 244, np.uint8)
        for j, (location, im) in enumerate(portion):
            x = j % columns * width + 4
            y = j // columns * 64
            cv2.putText(canvas, location, (x, y + 19), cv2.FONT_HERSHEY_SIMPLEX, 0.42, 40, 1)
            h, w = im.shape
            canvas[y + 25 : y + 25 + h, x : x + w] = 255 - 255 * im
        ok, png = cv2.imencode(".png", canvas)
        require(ok, "PNG witness")
        with (folder / f"{prefix}-{1+start//per_page:03d}.png").open("xb") as stream:
            stream.write(png.tobytes())


def _write(writer, table, page, row, serial, code, col, period, value, proof, box, ink):
    y0, y1, x0, x1 = box
    require(ink.shape == (y1 - y0, x1 - x0), "witness crop")
    writer.writerow(
        (
            table,
            page,
            row,
            serial,
            code,
            col,
            period,
            value,
            proof,
            x0,
            y0,
            x1,
            y1,
            sha256(ink.tobytes()).hexdigest(),
        )
    )


def _period(i):
    return str(2023 + i) if i < 10 else "2033+"


def _annex_a(writer, entries, rows, labels, folder):
    ids = []
    marks = []
    for n, r, s, code, annual, proof, basis in entries:
        boxes, packed = rows[n, r]
        cells = np.unpackbits(packed, axis=-1)
        if basis == "visual" or f"{n}.{r}" in labels["identity_anchors"]:
            ids.append((f"A p{n} row {r}", np.hstack([cells[0, :, :103], cells[1]])))
        for j, cell in enumerate(cells):
            top, bot, left, right = boxes[j, :4]
            roi = cell[: bot - top, : right - left]
            if j < 2:
                _write(writer, "A", n, r, s, code, j + 1, "", s if j == 0 else code, basis, boxes[j, :4], roi)
                continue
            i = j - 2
            method = proof[i] if s.isdecimal() else "subentry"
            if method != "W" or f"{n}.{r}.{j+1}" in labels["rate_anchors"]:
                marks.append((f"A p{n} row {r} col {j+3}", roi.copy()))
            _write(writer, "A", n, r, s, code, j + 3, _period(i), annual[i], method, boxes[j, :4], roi)
    _sheet(folder, "identities", ids, 308, 4)
    _sheet(folder, "annual", marks, 184, 7)


def _annex_b(writer, pdf, quota, folder):
    for (n, g), group in groupby(quota, lambda v: (v[0], v[1])):
        raw = binary(pdf, n)
        for item, (images, boxes) in zip(group, qlines(n, g, raw), strict=True):
            _, _, r, s, code, values, *_ = item
            for j, roi in enumerate(images):
                if j < 2:
                    col, period, value = j + 1, "", s if j == 0 else code
                elif j < 13:
                    col, period, value = j + 3, _period(j - 2), values[j - 2]
                    if j == 12 and g != 2:
                        value += " without quota"
                else:
                    col, period, value = 16 if g == 3 else 17, "outside", "M" if g == 2 else "M50"
                _write(writer, f"B{g}", n, r, s, code, col, period, value, "visual", boxes[j], roi)
    # Full panels preserve merged volume cells, page continuations and the
    # separate years of table 3.2. Never assign a merged quantity per item.
    for n in range(490, 499):
        ok, png = cv2.imencode(".png", 255 - 255 * binary(pdf, n))
        require(ok, "PNG quota page")
        with (folder / f"quota-{n}.png").open("xb") as stream:
            stream.write(png.tobytes())


def export(folder, pdf, entries, rows, quota, labels):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "cells.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            (
                "annex",
                "pdf_page",
                "table_row",
                "serial",
                "hs8",
                "column",
                "period",
                "value",
                "reading",
                "x0",
                "y0",
                "x1",
                "y1",
                "ink_sha256",
            )
        )
        _annex_a(writer, entries, rows, labels, folder)
        _annex_b(writer, pdf, quota, folder)
