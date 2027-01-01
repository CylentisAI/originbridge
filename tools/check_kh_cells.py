"""Re-read base, offer and 15 annual cells in the first Cambodian schedule.

The reader uses raster ink instead of either OCR engine's text. The original
run supplied only fixed column coordinates and angle. Templates are selected
from the transcribed classes, visible on separate contact sheets and checked
before use. Never apply them to another edition or derive a missing rate.
Requires Python 3.11, PyMuPDF, numpy, OpenCV, Pillow and the cell receipts.
"""
import json
import gzip
import hashlib
import fitz
from collections import Counter, defaultdict
from pathlib import Path

import os

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np  # noqa: E402
import cv2  # noqa: E402

cv2.setNumThreads(1)
if os.name == "nt":
    import ctypes

    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)


def pages(pdf, layout, n):
    p = pdf[n - 1]
    w = 2670
    pix = p.get_pixmap(matrix=fitz.Matrix(w / p.rect.width, w / p.rect.width), colorspace=fitz.csGRAY)
    g = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    a = layout["angle"]
    if a:
        g = cv2.warpAffine(
            g, cv2.getRotationMatrix2D((w / 2, g.shape[0] / 2), a, 1), g.shape[::-1], borderValue=255
        )
    xs = layout["xs"]
    return g, xs


def bands(g, xs):
    axes = []
    for x1, x2 in zip(xs[3:], xs[4:]):
        im = g[:, x1 + 6 : x2 - 6]
        mask = cv2.threshold(im, 165, 255, cv2.THRESH_BINARY_INV)[1]
        mask = cv2.subtract(mask, cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, 42), np.uint8)))
        k = (mask > 0).sum(1)
        valid = np.where((k >= 3) & (k <= 58))[0]
        hits = []
        for group in np.split(valid, np.where(np.diff(valid) > 4)[0] + 1):
            if not 8 <= len(group) <= 29 or group[-1] - group[0] > 32 or sum(k[group]) < 68:
                continue
            y = int(np.round((group[0] + group[-1]) / 2))
            if 306 < y < 1727:
                hits.append(y)
        axes.append(hits)
    import statistics

    support = Counter()
    for hits in axes[2:]:
        for v in hits:
            for k in range(v - 11, v + 12):
                support[k] += 1
    seq = []
    for k, q in support.most_common():
        if q < 6:
            break
        if all(abs(k - y) > 27 for y in seq):
            cs = [z for hits in axes[2:] for z in hits if abs(z - k) <= 12]
            seq.append(int(statistics.median(cs)))
    return sorted(seq), axes


def glyph(im):
    mask = cv2.threshold(im, 168, 255, cv2.THRESH_BINARY_INV)[1]
    mask = cv2.subtract(mask, cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, 39), np.uint8)))
    mask = cv2.subtract(mask, cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((29, 1), np.uint8)))
    kk = (mask > 0).sum(1)
    y = np.where(kk >= max(1, int(kk.max() * 0.16)))[0]
    if len(y) < 3:
        return np.zeros((16, 42), np.uint8)
    top, bot = y[0], y[-1] + 1
    if bot - top > 25:
        top = max(0, (im.shape[0] - 20) // 2)
        bot = top + 20
    src = mask[top:bot]
    kp = (src > 0).sum(0)
    x = np.where(kp >= 2)[0]
    if not len(x):
        return np.zeros((16, 42), np.uint8)
    img = src[:, x[0] : x[-1] + 1]
    h, w = img.shape
    scaled = max(3, min(42, round(13.0 * w / h)))
    img = cv2.resize(img, (scaled, 14), interpolation=cv2.INTER_AREA)
    target = np.zeros((16, 42), np.uint8)
    left = (42 - scaled) // 2
    target[1:15, left : left + scaled] = img
    return target


def extract(src, pdf, n, expected):
    layout = json.loads((src / "cells" / ("KH-min-%d.json" % n)).read_bytes())
    g, xs = pages(pdf, layout, n)
    ys, axes = bands(g, xs)
    if n == 65 and len(ys) == 24:
        ys.append(1605)  # Apple 08081000 serial 832, checked against the lower frame
    if len(ys) != expected:
        print("Check", n, len(ys), expected, ys, flush=True)
        return None
    mats = []
    for y in ys:
        entries = []
        for j in range(3, 20):
            center = min(axes[j - 3], key=lambda z: abs(z - y), default=y)
            if abs(center - y) > 14:
                center = y
            im = g[center - 16 : center + 17, xs[j] + 6 : xs[j + 1] - 6]
            entries.append(glyph(im))
        mats.append(entries)
    return np.array(ys), np.asarray(mats)


def collect(src, target, rows):
    book = src / "KH-min.pdf"
    if (
        hashlib.sha256(book.read_bytes()).hexdigest()
        != "2a52918b94147bbb6e5c0c7d2a627d87dd505b8985f46a908ad9ce3b9c084ca5"
    ):
        raise RuntimeError("Check source edition")
    counts = Counter(i[1] for i in rows)
    target.mkdir(exist_ok=True, parents=True)
    with fitz.open(book) as pdf:
        for n in range(18, 688):
            out = target / f"p{n}.npz"
            if out.exists():
                continue
            got = extract(src, pdf, n, counts[n])
            if got is not None:
                np.savez_compressed(out, y=got[0], images=got[1])
            if n % 25 == 0:
                fitz.TOOLS.store_shrink(100)
                print(n, flush=True)


def samples(src, rows):
    records = []
    indices = []
    for n in range(18, 688):
        with np.load(src / f"p{n}.npz") as f:
            indices.extend([[n, int(y)] for y in f["y"]])
            records.append(f["images"])
    assert len(indices) == len(rows) == 11414 and all(t[0] == k[1] for t, k in zip(indices, rows))
    return np.vstack(records), indices


def targets(rows):
    return np.array([[i[2], i[3] or "A0", *i[4]] for i in rows])


def norm(x):
    x = x.reshape(len(x), -1).astype(np.float32)
    return x / np.maximum(np.linalg.norm(x, axis=1)[:, None], 0.0001)


def centers(images, labels, index):
    top = {}
    for k in sorted(set(labels)):
        if "$" in k:
            continue
        m = np.flatnonzero(labels == k)
        if len(m) > 3600:
            m = np.random.default_rng(731).choice(m, 3600, replace=False)
        use = norm(images[m])
        middle = norm(np.median(use, axis=0)[None])[0]
        ids = m[np.argsort(-(use @ middle))]
        chosen = []
        visited = set()
        for ix in ids:
            n = index[ix][0]
            if n not in visited:
                visited.add(n)
                chosen.append(int(ix))
            if len(chosen) == 8:
                break
        top[k] = chosen
    return top


def sheet(images, labels, vals, output, scale=1.75):
    from PIL import Image, ImageDraw

    width = 90 + len(next(iter(vals.values()))) * 56
    sheet = Image.new("L", (width, len(vals) * 23 + 4), 255)
    pen = ImageDraw.Draw(sheet)
    for n, (k, ids) in enumerate(vals.items()):
        pen.text((5, n * 23 + 2), k, fill=0)
        for j, ix in enumerate(ids):
            sheet.paste(Image.fromarray(255 - images[ix]), (80 + j * 56, 4 + n * 23))
    sheet.resize((int(width * scale), int(sheet.height * scale))).save(output)


def features(imgs):
    g = imgs.astype(np.float32) / 255
    flat = cv2.resize(g.reshape(-1, 42), (34, len(g) * 16), interpolation=cv2.INTER_LINEAR).reshape(
        -1, 16, 34
    )
    # Preserve stroke shape for irregular widths. Remove small side ink before centering.
    canvas = np.zeros_like(g)
    for i, a in enumerate(g):
        left = np.where(a.sum(0) > 1.1)[0]
        if len(left) > 0:
            canvas[i] = cv2.resize(a[:, left[0] : left[-1] + 1], (42, 16))
    canvas = canvas.reshape(-1, 8, 2, 21, 2).mean((2, 4))
    return norm(np.hstack([norm(canvas), 0.65 * norm(flat), 0.33 * norm(g.sum(1))]))


def score(imgs, picks):
    entries = list(picks)
    basis = np.asarray([v for vals in picks.values() for v in vals])
    refs = features(imgs[basis])
    scores = []
    for start in range(0, len(imgs), 4096):
        end = min(start + 4096, len(imgs))
        z = features(imgs[start:end]) @ refs.T
        ii = np.where((basis >= start) & (basis < end))[0]
        z[basis[ii] - start, ii] = -1.0
        ranked = z.reshape(end - start, len(entries), 8)
        scores.append(np.sort(ranked, axis=2)[:, :, -3:].mean(2))
    values = np.vstack(scores)
    ok = values.argmax(1)
    margin = np.diff(np.sort(values, axis=1)[:, -2:], axis=1).ravel()
    return np.array(entries)[ok], values.max(1), margin


def review_list(root, rows):
    t = targets(rows)
    result = []
    for title, sec in [("base", slice(0, 1)), ("stage", slice(1, 2)), ("rates", slice(2, 17))]:
        u = np.load(root / f"{title}-predicted.npz")
        ref = t[:, sec].reshape(-1)
        mask = (u["result"] != ref) | (u["sim"] < 0.80)
        for k in np.flatnonzero(mask):
            i, j = divmod(int(k), sec.stop - sec.start)
            result.append([rows[i][1], i, j + sec.start, ref[k], u["result"][k]])
    return result


def visual_set(src, target, root, rows):
    from PIL import Image, ImageDraw

    tasks = review_list(root, rows)
    print("verify", len(tasks), Counter((k if k < 2 else 2, b) for n, i, k, b, v in tasks))
    lookup = {}
    k = 0
    for n in range(18, 688):
        for y in np.load(root / "proof" / f"p{n}.npz")["y"]:
            lookup[k] = int(y)
            k += 1
    items = {}
    spread = defaultdict(list)
    for n, i, k, b, v in tasks:
        spread[n].append([i, k, b])
    with fitz.open(src / "KH-min.pdf") as d:
        for n, cells in spread.items():
            layout = json.loads((src / "cells" / ("KH-min-%d.json" % n)).read_bytes())
            g, xs = pages(d, layout, n)
            for i, k, b in cells:
                y = lookup[i]
                x = xs[k + 3]
                end = xs[k + 4]
                space = 57 if "$" in b else 24
                items[(i, k)] = Image.fromarray(g[y - space : y + space, x + 2 : end - 2])
            if n % 20 == 0:
                fitz.TOOLS.store_shrink(100)
    tasks.sort(
        key=lambda v: (0 if "$" in v[3] else 1 if v[2] == 0 else 2 if v[2] == 1 else 3, v[3], v[1], v[2])
    )
    for count, group in enumerate([tasks[:14]] + [tasks[n : n + 220] for n in range(14, len(tasks), 220)]):
        side = 10 if count else 7
        cellh = 67 if count else 140
        out = Image.new("L", (105 * side, cellh * ((len(group) + side - 1) // side)), 251)
        p = ImageDraw.Draw(out)
        for j, (n, i, k, b, v) in enumerate(group):
            x, y = j % side * 105, j // side * cellh
            p.text((x + 1, y + 1), f"{i+1}.{k} {b}", fill=20)
            out.paste(items[(i, k)], (x + 3, y + 17))
        out.save(target / f"kh-verify-{count}.png")
    (root / "kh-verify.json").write_text(json.dumps(tasks, separators=(",", ":")))


def validate(src, root, table):
    rows = json.loads(gzip.decompress(table.read_bytes()))
    root.mkdir(exist_ok=True, parents=True)
    collect(src, root / "proof", rows)
    X, idx = samples(root / "proof", rows)
    fingerprint = hashlib.sha256(X.tobytes()).hexdigest()
    if fingerprint != "f7cf1fc00af18624f6a993aad782b075c9e39919c7bdc5d06cf585acdae87c40":
        raise RuntimeError("Changed crop set. Review all differences against the PDF.")
    t = targets(rows)
    for title, sec in [("base", slice(0, 1)), ("stage", slice(1, 2)), ("rates", slice(2, 17))]:
        imgs = X[:, sec].reshape(-1, 16, 42)
        labels = t[:, sec].reshape(-1)
        picks = centers(imgs, labels, [k for k in idx for _ in range(sec.stop - sec.start)])
        (root / f"{title}-examples.json").write_text(json.dumps(picks), encoding="utf8")
        sheet(imgs, labels, picks, root / f"{title}-examples.png", 1.5 if title == "rates" else 2)
        result, sim, margin = score(imgs, picks)
        np.savez_compressed(root / f"{title}-predicted.npz", result=result, sim=sim, margin=margin)
        print(title, len(labels), "differences before checking crops", np.sum(labels != result), flush=True)
    visual_set(src, root, root, rows)
    review = hashlib.sha256((root / "kh-verify.json").read_bytes()).hexdigest()
    if review != "b19c6dbcd1c408d20ba6b4c27c8fa148aa2afe2b6cfdf093a63ee6c99a6dc394":
        raise RuntimeError(
            "Recheck the exceptions. Review the original schedule before accepting different cells."
        )
    expected = [
        "c9e9b586bb47db02",
        "a699cc02f3cb6491",
        "f480d256478c51f3",
        "26be17c2b8d678d0",
        "068005b71c13d95f",
    ]
    pages = [hashlib.sha256((root / f"kh-verify-{i}.png").read_bytes()).hexdigest() for i in range(5)]
    if [p[:16] for p in pages] != expected:
        raise RuntimeError("Different original pixels or rendering. Review the contact sheets.")
    # Independently corroborate serial positions and shape. All figures still
    # come from the 15 actual cells, including three zero-base A10 lines.
    from decimal import Decimal as D

    for n, (code, page, base, offer, annual, flag) in enumerate(rows, 1):
        if not offer:
            if (code, page, n, flag) != ("82078000", 418, 7233, "stage_unclear"):
                raise RuntimeError("Unexpected category")
            offer = "A0"
        for i, value in enumerate(annual, 1):
            if offer == "EX":
                consistent = value == "EX"
            elif offer == "A0":
                consistent = value == "0.00"
            else:
                years = int(offer[1:])
                consistent = D(value) == (D(base) * max(0, years - i) / years).quantize(D(".01"))
            if not consistent:
                raise RuntimeError((code, i, value))
    proof = {
        "edition": "2026-12-29",
        "rows": len(rows),
        "annual": len(rows) * 15,
        "crops": len(rows) * 17,
        "visual": {"rates": 633, "base": 77, "stage": 21},
        "category_review": {"82078000": {"serial": 7233, "page": 418, "stage": "A0"}},
        "raster_sha256": fingerprint,
        "exceptions_sha256": review,
        "sheets": pages,
        "raw_sha256": hashlib.sha256(gzip.decompress(table.read_bytes())).hexdigest(),
        "source_sha256": hashlib.sha256((src / "KH-min.pdf").read_bytes()).hexdigest(),
    }
    (root / "result.json").write_text(
        json.dumps(proof, sort_keys=True, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    return proof


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sources", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    print(
        validate(
            args.sources, args.output, Path(__file__).resolve().parents[1] / "cepa/data/partners/KH.json.gz"
        )
    )
