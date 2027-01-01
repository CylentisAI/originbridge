"""Bind the 15 scanned Indonesian Customs BTKI books to the dated law edition.

python tools/build_indonesia_chapters.py EVIDENCE_ROOT [--replay] [--write]
The brief check verifies receipts and cross-references against archived readings.
The slower --replay repeats the recognition from the government PDF images.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

import fitz

from authority_source import publish, require, sha
from build_indonesia_law import CATALOGUE, EDITION, LAST, REGISTER, ROUTE, baseline

NAME = "id-law-chapters.json"
SCHEDULE = "661f9bed723c43e226132fca002f4a4b53432718024713bead0b126533d96a5a"
PILOT = "46e3cae1f96675f908dc65f58278805195c00d8dedfc05994c591535f4f72926"
RETRIES = "4e98b0f68efd843c44a1220df9dedaef40b33f4a13f357cd1f89bc99cfd315c9"
GAP = "02109300"

# Reviewed English labels, indentation and positions. The printed grid gives
# page leads only for these codes. Do not promote similarity to an exact read.
CONTEXT = """
03011193 03025600 03049990 03052010 03052090 03053910 03056400 03057990
03061110 03061190 03061419 03061491 03061492 03061493 03061499 03061600
03061722 03063520 03063631 03069129 03078710 03083050 05029000 05051090
05059090 05061000 05069000 05071000 05119130 05119190 07082090 07099300
07099990 07129020 07141099 07143090 08039090 08051010 08051020 08052900
08059000 08061000 08062000 08107000 08109050 08109060 08133000 09081100
09081200 09082100 09109910 15030090 15099091 15132912 15132996 15132997
15162011 15162014 15162025 15162096 15162098 15179010 15179020 15179030
15179050 15179063 15179064 15179065 15179080 15179090 15180036 15180039
""".split()

PAGE_COUNTS = [
    [33, 20],
    [42, 37, 3],
    [48, 49, 48, 47, 32, 34, 48, 38, 41, 10],
    [37, 31],
    [25],
    [27],
    [42, 44, 36, 4],
    [46, 45, 9],
    [39, 26],
    [41],
    [38],
    [43, 39],
    [21],
    [13],
    [37, 44, 52, 47, 7],
]


def digits(s):
    return re.sub("[^0-9]", "", s)


def sources(folder):
    catalogue = baseline(REGISTER, CATALOGUE)
    paths = {}
    for i, counts in enumerate(PAGE_COUNTS, 1):
        entry = catalogue[f"chapter{i:02}"]
        path = folder / f"chapter-{i:02}.pdf"
        receipt = json.loads(path.with_suffix(".pdf.json").read_bytes())
        require(
            entry["file"] == path.name and entry["sha256"] == receipt["sha256"] == sha(path.read_bytes()), i
        )
        require(
            entry["url"] == receipt["url"]
            and receipt["status"] == 200
            and receipt["accessed"][:10] == LAST
            and entry["size"] == path.stat().st_size,
            i,
        )
        with fitz.open(path) as pdf:
            require(entry["pages"] == [1, len(pdf)] and len(pdf) == len(counts), i)
            require(all(len(page.get_images()) == 1 for page in pdf), i)
        paths[i] = path
    return paths


def load(folder):
    a = (folder / "first-chapters-ocr.json").read_bytes()
    b = (folder / "chapter-multipass.json").read_bytes()
    require(sha(a) == PILOT and sha(b) == RETRIES, "Unrecognised optical record")
    return json.loads(a), json.loads(b)


def validate(initial, alternates):
    law = baseline(EDITION, SCHEDULE)
    all_codes = [r[0] for r in law["rows"] if r[0] < "16"]
    require(len(all_codes) == 1324 and all_codes[131:134] == ["02109290", GAP, "02109910"], "Chapter 2")
    require(len(initial) == 1323 and len(alternates) == 1410, "Scanned code totals")
    require(initial[131][:3] == [2, 2, 53] and initial[132][:3] == [2, 3, 2], "Scan gap pages")
    readings = defaultdict(dict)
    for ch, p, line, key, left, _, right, _ in alternates:
        at = (ch, p, line)
        require(key in {"raw", "sh", "high"} and key not in readings[at], (at, key))
        readings[at][key] = (digits(left), digits(right))
    visits = Counter()
    found = {}
    prior = (0, 0, 0)
    for code, row in zip((c for c in all_codes if c != GAP), initial):
        ch, p, line, x, y, xx, yy, left, _, right, _ = row
        at = (ch, p, line)
        require(at > prior and ch == int(code[:2]) and 0 <= x < xx and 0 <= y < yy, code)
        prior = at
        visits[ch, p] += 1
        left, right = digits(left), digits(right)
        variants = readings.pop(at, {})
        require(len(variants) == (0 if left == right and len(left) == 8 else 3), at)
        a = code == left or any(v[0] == code for v in variants.values())
        b = code == right or any(v[1] == code for v in variants.values())
        found[code] = [p, line, "dual" if a and b else "single" if a or b else "context"]
    require(
        not readings and list(k for k, v in found.items() if v[-1] == "context") == CONTEXT,
        "Revisit low-resolution descriptions and positions",
    )
    require(
        Counter(v[-1] for v in found.values()) == {"dual": 1049, "single": 202, "context": 72},
        "Code corroboration",
    )
    require(
        visits == {(ch, p): count for ch, v in enumerate(PAGE_COUNTS, 1) for p, count in enumerate(v, 1)},
        "Page totals",
    )
    return found


def build(root, repeat=False):
    folder = root / "partner-id3"
    paths = sources(folder)
    audit = load(folder)
    if repeat:
        require(replay(root, paths) == audit, "Unexpected change in a chapter scan")
    return dict(
        schema=1,
        checked=LAST,
        direction=ROUTE,
        ordinary_sha256=SCHEDULE,
        registry_sha256=CATALOGUE,
        optical_sha256=[PILOT, RETRIES],
        rows=validate(*audit),
        missing={GAP: [2, 3]},
    )


def replay(root, paths):
    import os
    import ctypes

    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_THREAD_LIMIT"):
        os.environ[name] = "1"
    if os.name == "nt":
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    import cv2
    import numpy as np
    from PIL import Image
    from indonesia_mfn_ocr import readers

    cv2.setNumThreads(1)

    def grid(gray):
        def spans(values):
            seq = np.nonzero(values)[0]
            return [
                (int(s[0]), int(s[-1]) + 1)
                for s in np.split(seq, np.where(np.diff(seq) > 1)[0] + 1)
                if s.size
            ]

        _, w = gray.shape
        bands = spans((gray < 215).sum(axis=1) > w * 0.8)
        require(len(bands) >= 2, "Header and grid")
        ink = (gray[bands[0][1] : bands[-1][1], :] < 209).mean(0)
        first = spans((ink > 0.85) & (np.arange(w) < w * 0.012))
        second = spans((ink > 0.85) & (np.arange(w) > w * 0.055) & (np.arange(w) < w * 0.085))
        require(first and second, "Tariff column bounds")
        a, c = first[0][1], second[-1][0]
        for num, (up, down) in enumerate(zip(bands, bands[1:]), 1):
            b, d = up[1], down[0]
            strength = (gray[b:d, a:c] < 165).sum(axis=0)
            xs = np.where((strength >= 1) & (np.arange(c - a) >= 2) & (np.arange(c - a) < c - a - 2))[0]
            # Header, four- and six-digit rows end substantially earlier.
            if len(xs) and round(xs[-1] / (c - a), 2) >= 0.64:
                yield num, a, b, c, d

    def first(gray, a, b, c, d):
        scale = (c - a) / 51.0
        crop = gray[b:d, a + 1 : a + round((c - a) * 0.83)]
        if crop.shape[0] > round(scale * 9):
            ys = np.where((crop < 190).sum(axis=1) > max(3, round(scale * 2)))[0]
            step = round(scale * 8)
            mid = round((ys[-1] + ys[0]) / 2)
            start = max(0, min(crop.shape[0] - step, mid - step // 2))
            crop = crop[start : start + step]
        scale = 48 / crop.shape[0]
        return cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    def variants(gray, a, b, c, d):
        crop = gray[b:d, a : a + round((c - a) * 0.80)]
        if crop.shape[0] > 9:
            ys = np.where((crop < 181).sum(axis=1) > 5)[0]
            start = max(0, min(crop.shape[0] - 8, int((ys[0] + ys[-1]) / 2 - 3.5)))
            crop = crop[start : start + 8]
        large = cv2.resize(crop, None, fx=7, fy=7, interpolation=cv2.INTER_LANCZOS4)
        image = cv2.copyMakeBorder(large, 2, 2, 8, 8, cv2.BORDER_CONSTANT, value=255)
        sharpen = cv2.addWeighted(image, 2.0, cv2.GaussianBlur(image, (0, 0), sigmaX=3.4), -1.0, 0)
        _, contrast = cv2.threshold(image, 179, 255, cv2.THRESH_BINARY)
        return [("raw", image), ("sh", sharpen), ("high", contrast)]

    def scan(retry=None):
        rapid, tess = readers(root / "research")
        result = []
        try:
            for ch, path in paths.items():
                with fitz.open(path) as pdf:
                    for page, sheet in enumerate(pdf, 1):
                        image = fitz.Pixmap(pdf, sheet.get_images()[0][0])
                        matrix = np.frombuffer(image.samples, dtype=np.uint8).reshape(
                            image.height, image.width, image.n
                        )
                        gray = matrix[:, :, 0] if image.n == 1 else cv2.cvtColor(matrix, cv2.COLOR_RGB2GRAY)
                        batch = []
                        for n, *bounds in grid(gray):
                            if retry is None:
                                batch.append(([n, *bounds], first(gray, *bounds)))
                            elif (ch, page, n) in retry:
                                batch.extend(([n, name], pic) for name, pic in variants(gray, *bounds))
                        if not batch:
                            continue
                        values = rapid([cv2.cvtColor(m, cv2.COLOR_GRAY2BGR) for _, m in batch])[0]
                        require(len(values) == len(batch), (ch, page))
                        for (meta, picture), (text, quality) in zip(batch, values):
                            if retry is None:
                                picture = cv2.copyMakeBorder(
                                    picture, 4, 4, 5, 5, cv2.BORDER_CONSTANT, value=255
                                )
                            tess.SetImage(Image.fromarray(picture))
                            result.append(
                                [
                                    ch,
                                    page,
                                    *meta,
                                    text,
                                    round(quality, 4),
                                    tess.GetUTF8Text().strip(),
                                    tess.MeanTextConf(),
                                ]
                            )
        finally:
            tess.End()
        return result

    # Select retries solely on disagreement between readings, before using
    # the signed list or any other ordered table for validation.
    pilot = scan()
    todo = {tuple(r[:3]) for r in pilot if digits(r[7]) != digits(r[9]) or len(digits(r[7])) != 8}
    return pilot, scan(todo)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--write", action="store_true", help="Save verified page locators.")
    cli.add_argument("--replay", action="store_true", help="Re-run both optical passes on all 39 sheets.")
    args = cli.parse_args()
    publish(NAME, build(args.root, args.replay), args.write)


if __name__ == "__main__":
    main()
