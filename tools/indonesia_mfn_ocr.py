"""Re-read the signed PMK 26/2022 Annex III from original pixels, offline.

Use python tools/indonesia_mfn_ocr.py EVIDENCE_ROOT [--write] [--page 338].
This optional slow verification tool has no application dependencies at runtime.
Each record consists of three independently cropped cells, serial, tariff code
and charge. Each contains pixel bounds, PDF text, RapidOCR text and score.
The charge also has a separate Tesseract reading and confidence. It is a raw
audit trail only. build_indonesia_law reconciles it against approved controls.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path

import cv2
import fitz
import numpy as np
from PIL import Image
from rapidocr_onnxruntime.ch_ppocr_rec import TextRecognizer
from rapidocr_onnxruntime.main import DEFAULT_CFG_PATH, read_yaml, update_model_path
import tesserocr as tc

from authority_source import require

SOURCE = "ae0caa3d9f49fbdd3378af0ff4cbf84350cfe29f28ef767d07e2a063bf5e1fd6"
RAPID = "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b"
ENGLISH = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"


def verify(path, signature):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == signature, path.name)


def readers(language_folder):
    config = update_model_path(read_yaml(DEFAULT_CFG_PATH))["Rec"]
    config.update(intra_op_num_threads=1, inter_op_num_threads=1, rec_batch_num=6)
    verify(Path(config["model_path"]), RAPID)
    verify(language_folder / "eng.traineddata", ENGLISH)
    reader = tc.PyTessBaseAPI(path=str(language_folder), lang="eng", psm=tc.PSM.SINGLE_LINE)
    reader.SetVariable("tessedit_char_whitelist", "0123456789,.%")
    reader.SetVariable("classify_enable_learning", "0")
    return TextRecognizer(config), reader


def image_page(pdf, number):
    page = pdf[number - 1]
    images = page.get_images()
    require(len(images) == 1 and images[0][5] == "DeviceGray", number)
    pix = fitz.Pixmap(pdf, images[0][0])
    require(pix.n == 1, number)
    return page, np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)


def bands(values, gap=1):
    indices = np.nonzero(values)[0]
    if not len(indices):
        return []
    groups = np.split(indices, np.nonzero(np.diff(indices) > gap)[0] + 1)
    return [(int(g[0]), int(g[-1]) + 1) for g in groups]


def lanes(gray, number):
    """Locate both columns independently using their scan borders and row ink."""
    scale = gray.shape[1] / 1700
    first = 900 if number == 230 else 420
    samples = []
    for y in range(first, 2250, 215):
        ink = (gray[round(y * scale) : round((y + 140) * scale)] < 127).sum(axis=0)
        xs = [round((a + b) / 2) for a, b in bands(ink >= 116 * scale, gap=4)]
        # Some shorter tables stop before the last one or two strips.
        if len(xs) < 6 and len(samples) > 4:
            continue
        require(len(xs) in (6, 7) and xs[-1] - xs[-2] > 165 * scale, (number, y, xs))
        samples.append([xs[0], xs[1], xs[2], xs[-2], xs[-1]])
    grid = np.array(samples)

    def segment(left, right):
        x1 = grid[:, left].max() + round(6 * scale)
        x2 = grid[:, right].min() - round(6 * scale)
        ink = (gray[:, x1:x2] < 127).sum(axis=1)
        header = 910 if number == 230 else 314
        lo, hi = round((header - 20) * scale), round((header + 20) * scale)
        rules = [(a, b) for a, b in bands(ink > 0.4 * (x2 - x1)) if a >= lo]
        heads = [b for _, b in rules if lo <= b <= hi]
        tails = [a for a, _ in rules if a > 1700 * scale]
        require(heads and tails, (number, x1, x2, rules))
        top, bottom = heads[-1] + 1, tails[-1] - 1
        rows = [(top + a, top + b) for a, b in bands(ink[top:bottom] > 1, gap=3) if b - a > 6 * scale]
        return int(x1), int(x2), rows

    return segment(0, 1), segment(3, 4), grid


def cells(pdf, number):
    page, gray = image_page(pdf, number)
    (rect,) = page.get_image_rects(page.get_images()[0])
    height, width = gray.shape
    scale = width / 1700
    words = sorted(
        ((x - rect.x0) * width / rect.width, (y + yy - 2 * rect.y0) * height / (2 * rect.height), t)
        for x, y, _, yy, t, *_ in page.get_text("words")
    )

    def cell(left, right, top, bottom):
        embedded = "".join(
            word
            for x, y, word in words
            if left - round(3 * scale) < x < right and abs(y - (top + bottom) / 2) < 10 * scale
        )
        top -= round(4 * scale)
        bottom += round(4 * scale)
        patch = gray[top:bottom, left:right]
        xs = np.nonzero(np.sum(patch < 127, axis=0) > 1)[0]
        require(len(xs), (number, left, top))
        patch = patch[:, max(0, xs.min() - round(4 * scale)) : xs.max() + round(5 * scale)]
        return [left, top, right, bottom, embedded], patch

    serial, charge, grid = lanes(gray, number)
    require(len(serial[2]) == len(charge[2]), number)
    ys = np.arange(len(grid)) * 215 * scale + ((900 if number == 230 else 420) + 70) * scale
    for (top, bottom), (a, b) in zip(serial[2], charge[2]):
        require(abs((a + b - top - bottom) / 2) < 15 * scale, (number, top, a))
        start, end = (round(np.interp((top + bottom) / 2, ys, grid[:, j])) for j in [1, 2])
        yield cell(serial[0], serial[1], top, bottom)
        yield cell(start + round(2 * scale), end - round(2 * scale), top, bottom)
        yield cell(charge[0], charge[1], a, b)


def recognize(pdf, engines, number):
    rec, engine = engines
    values = list(cells(pdf, number))
    results = rec([cv2.cvtColor(m, cv2.COLOR_GRAY2BGR) for _, m in values])[0]
    require(len(results) == len(values), number)
    rows = []
    for i, ((meta, picture), (text, score)) in enumerate(zip(values, results)):
        if i % 3 == 0:
            rows.append([])
        record = meta + [text, round(score, 4)]
        if i % 3 == 2:
            large = cv2.resize(picture, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
            engine.SetImage(Image.fromarray(large))
            record += [engine.GetUTF8Text().strip(), engine.MeanTextConf()]
        rows[-1].append(record)
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evidence_root", type=Path)
    cli.add_argument("--page", type=int)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    if args.page is not None and not 230 <= args.page <= 664:
        cli.error("Choose a page from 230 through 664.")
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_THREAD_LIMIT"):
        os.environ[name] = "1"
    if os.name == "nt":
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    cv2.setNumThreads(1)
    archive = args.evidence_root / "research"
    original = archive / "commerce" / "id-jo" / "id-26-pmk-010-2022.pdf"
    verify(original, SOURCE)
    evidence = args.evidence_root / "partner-id3" / "mfn-scan"
    if args.write:
        evidence.mkdir(parents=True, exist_ok=True)
    engines = readers(archive)
    count = 0
    try:
        with fitz.open(original) as pdf:
            for n in [args.page] if args.page else range(230, 665):
                rows = recognize(pdf, engines, n)
                path = evidence / f"{n}.json"
                if args.write:
                    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
                    path.with_suffix(".tmp").write_bytes(encoded)
                    path.with_suffix(".tmp").replace(path)
                else:
                    require(rows == json.loads(path.read_bytes()), f"Inspect optical changes on page {n}")
                count += len(rows)
                if n % 20 == 0:
                    print("Read through page", n, flush=True)
    finally:
        engines[1].End()
    if args.page is None:
        require(count == 11423, count)
    print("Verified scan rows including the Chapter 98 continuation:", count)


if __name__ == "__main__":
    main()
