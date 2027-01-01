"""Single-thread, offline raster reader for the signed PMK 87 annex.

Coordinates in visuals.json are one-based (page, physical row, crop slot).
Slots 1 and 2 carry serial and tariff code. Slots 3..13 are columns 5..15.
No previous schedule, text layer, OCR model, or tariff pattern is an input.
"""
from __future__ import annotations

from collections import Counter
import os
import re

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_THREAD_LIMIT"):
    os.environ[key] = "1"

import cv2  # noqa: E402
import fitz  # noqa: E402
import numpy as np  # noqa: E402

cv2.setNumThreads(1)


def require(condition, detail):
    if not condition:
        raise ValueError(f"PMK 87 image check failed: {detail}")


def binary(pdf, page):
    images = [x for x in pdf[page - 1].get_images() if x[2] >= 1900]
    require(len(images) == 1, ("page raster", page))
    pix = fitz.Pixmap(pdf, images[0][0])
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    gray = arr[..., 0] if pix.n == 1 else cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    if page in (7, 498):
        require(gray.shape == (1275, 1950), ("reduced page", page))
        gray = cv2.resize(gray, (3900, 2550))
    require(gray.shape == (2550, 3900), ("page scale", page))
    return (gray < 153).astype(np.uint8)


def bands(hits, gap):
    seq = np.nonzero(hits)[0]
    return [(int(v[0]), int(v[-1] + 1)) for v in np.split(seq, np.where(np.diff(seq) > gap)[0] + 1) if v.size]


# Approximate x coordinates. Each crop remeasures its own borders locally.
X = [282, 394, 584, 1237, 1888, 2039, 2190, 2346, 2502, 2657, 2812, 2968, 3124, 3279, 3435, 3590]
SLOTS = (0, 1, *range(4, 15))


def local(g, j):
    a, b = X[j : j + 2]
    left = a + 16
    right = b - 17
    c = g[:, left:right]
    width = c.shape[1]
    bar = cv2.morphologyEx(c, cv2.MORPH_OPEN, np.ones((1, 41), np.uint8))
    rails = bands(bar.sum(1) > 0.55 * width, 3)
    return rails


def px(g, x, y):
    x0 = x - 47
    mark = g[y - 29 : y + 40, x0 : x + 48]
    support = mark.sum(axis=0)
    peak = support.max()
    candidates = np.where(support >= max(peak - 3, peak * 0.85))[0]
    return x0 + round(float(np.median(candidates))), int(peak)


def head(g, rails):
    cells = []
    for k, j in enumerate(range(4, 15), 2):
        t, s = rails[k][:2]
        row = []
        for a, b in [t, s]:
            x0, _ = px(g, X[j], int(a))
            x1, _ = px(g, X[j + 1], int(a))
            row.append(g[b + 2 : a + 27, x0 + 14 : x1 - 14])
        cells.append(row)
    return cells


def _registered(g, rails, page):
    """Retain ordered identifiers and every populated annual cell, including zeroes."""
    for i in range(2, rails.shape[1] - 1):
        boxes = []
        crops = []
        ink = []
        for slot, j in enumerate(SLOTS):
            (a, b), (c, _) = rails[slot, i : i + 2]
            left, s0 = px(g, X[j], int((a + b) // 2))
            right, s1 = px(g, X[j + 1], int((a + b) // 2))
            top = b + 1
            bottom = min(c - 1, top + 30)
            left += 3 if j == 1 else 7
            right -= 4 if j == 1 else 7
            roi = g[top:bottom, left:right]
            h, w = roi.shape
            require(
                18 <= h <= 30 and 90 <= w <= 192 and int(g[bottom : c - 2, left:right].sum()) <= 90,
                ("unexpected cell geometry or additional text", page, i - 1, j + 1),
            )
            cell = np.zeros((30, 192), np.uint8)
            cell[:h, :w] = roi
            boxes.append((int(top), int(bottom), left, right, min(s0, s1)))
            crops.append(cell)
            ink.append(int(roi.sum()))
        # Exclude headings and the empty end rule on page 489. A column with
        # missing or unexpectedly occupied cells interrupts the entire replay.
        if ink[0] <= 30:
            require(max(ink[2:]) <= 100, ("unregistered tariff", page, i - 1))
            continue
        require(min(ink[1:]) > 100 and min(b[-1] for b in boxes) > 46, ("incomplete row", page, i - 1))
        yield (page, i - 1), (np.asarray(boxes, np.int16), np.packbits(crops, axis=-1))


def _measure(pdf, anchors):
    rows = {}
    headers = []
    for n in range(7, 490):
        g = binary(pdf, n)
        strips = [local(g, j)[int(j >= 4) :] for j in SLOTS]
        require(len(set(map(len, strips))) == 1, ("unequal row counts", n))
        rails = np.array(strips)
        require(np.ptp(rails[:, :, 0], axis=0).max() <= 40, ("row alignment", n))
        cells = head(g, rails)
        headers.append([[headmark(im) for im in item] for item in cells])
        rows.update(_registered(g, rails, n))
        if n % 100 == 0:
            print(f"Registered through page {n}", flush=True)
    require(len(rows) == 11_468, ("row coverage", len(rows)))
    # Independently match both printed year and printed column number.
    full = np.asarray(headers)
    refs = full[np.array(anchors) - 7].reshape(-1, 2, 382)
    for n, cells in enumerate(full, 7):
        for j, v in enumerate(cells):
            dist = ((refs - v) ** 2).sum(2).reshape(-1, 11, 2).min(0)
            require(np.all(dist.argmin(0) == j) and dist[j].max() <= 28000, ("year or column", n, j + 5))
    return rows


def slices(im):
    offsets = np.flatnonzero(np.diff(np.pad(im.max(0), (1, 1))))
    return [(int(s), int(e)) for s, e in offsets.reshape(-1, 2)]


def crop(im):
    y, x = np.nonzero(im)
    if len(y) == 0:
        return im[:0, :0]
    return im[y.min() : y.max() + 1, x.min() : x.max() + 1]


def clean(im):
    k, labels, stats, ctr = cv2.connectedComponentsWithStats(im)
    keep = stats[:, 4] >= 5
    keep[0] = False
    return keep[labels].astype(np.uint8)


def pieces(c):
    out = []
    for a, b in slices(c):
        w = b - a
        if w >= 20:
            k = round(w / 14.5)
            left = a
            for j in range(1, k):
                center = round(j * w / k) + a
                cut = int(np.argmin(c[:, center - 2 : center + 3].sum(0))) + center - 2
                out.append(crop(c[:, left:cut]))
                left = cut
            a = left
        out.append(crop(c[:, a:b]))
    return out


def feature(g):
    h, w = g.shape
    q = cv2.resize(g.astype(np.float32), (9, 12), interpolation=cv2.INTER_AREA)
    return np.concatenate((np.rint(q.ravel() * 32), np.array([w * 15, h * 14], np.float32)))


def distances(feat, anchor, k):
    d, j = cv2.batchDistance(np.array(feat, np.float32), anchor, cv2.CV_32F, normType=cv2.NORM_L2SQR, K=k)
    return np.rint(d).astype(int), j


def rcrop(cell):
    c = crop(clean(cell))
    h, w = c.shape
    if w > 72 or h > 21:
        labs, ids, stats, _ = cv2.connectedComponentsWithStats(c)
        keep = stats[:, 4] >= 7
        keep[0] = False
        c = crop(keep[ids].astype(np.uint8))
        for a, b in slices(1 - c.max(0, keepdims=True)):
            if b - a >= 15:
                c = crop(c[:, b:] if a < c.shape[1] - b else c[:, :a])
                break
    return c


def splitrate(c):
    h, w = c.shape
    groups = slices(c)
    if not (44 <= w <= 74 and 13 <= h <= 22):
        return "?", []
    if w >= 59 and len(groups) >= 2 and groups[-1][0] - groups[-2][1] >= 7:
        return "Q", [crop(c[:, groups[-1][0] :])]
    for a, b in groups:
        if w - 45 <= a <= w - 37 and 1 <= b - a <= 6 and not c[:10, a:b].any():
            left = pieces(c[:, :a])
            cut = w - 21
            if len(left) not in (1, 2):
                return "?", []
            dec = crop(c[:, b:cut])
            if 6 <= dec.shape[1] <= 17 and all(
                6 <= u.shape[1] <= 16 and 12 <= u.shape[0] <= 18 for u in left
            ):
                return "%", left + [dec]
    if 46 <= w <= 52 and h <= 18:
        return "M", []
    if 61 <= w <= 67 and h <= 18:
        return "S", []
    return "?", []


def proto_word(t):
    return t + ".0" if t.isdecimal() else t


def headmark(im):
    c = crop(clean(im))
    h, w = c.shape
    d = cv2.resize(c.astype(np.float32), (38, 10), interpolation=cv2.INTER_AREA)
    return np.concatenate((np.rint(d.ravel() * 32), np.array([w * 8, h * 4], np.float32)))


def mark(im):
    t = crop(im)
    h, w = t.shape
    q = cv2.resize(t.astype(np.float32), (26, 9), interpolation=cv2.INTER_AREA)
    return np.concatenate((np.rint(q.ravel() * 32), np.array([w * 4, h * 4], np.float32)))


def percent(c):
    p = crop(c[:, -21:])
    h, w = p.shape
    if h < 1:
        return np.zeros(100, np.float32)
    q = cv2.resize(p.astype(np.float32), (11, 8), interpolation=cv2.INTER_AREA)
    return np.concatenate((np.rint(q.ravel() * 32), np.array([w * 8, h * 8], np.float32)))


def _matrix(samples):
    return np.stack([feature(x) for x, _ in samples]), np.array([v for _, v in samples])


def _samples(rows, labels):
    """Two glyph sets plus the full unsegmented token and percent mark."""
    ids = []
    digits = []
    words = []
    names = []
    suffix = []
    for site, reading in labels["identity_anchors"].items():
        images = np.unpackbits(rows[tuple(map(int, site.split(".")))][1][:2], axis=-1)
        for image, value in zip(images, reading.split()):
            glyphs = pieces(clean(image))
            require(len(glyphs) == len(value), ("anchor glyphs", site))
            ids.extend(zip(glyphs, value))
    for site, reading in labels["rate_anchors"].items():
        n, r, j = map(int, site.split("."))
        im = np.unpackbits(rows[n, r][1][j - 1], axis=-1)
        words.append(mark(clean(im)))
        names.append(reading)
        c = rcrop(im)
        tag, gs = splitrate(c)
        if (
            tag == "%"
            and reading[0].isdecimal()
            and 50 <= c.shape[1] <= 70
            and 15 <= c.shape[0] <= 21
            and 42 <= c[:, -21:].sum() <= 150
        ):
            suffix.append(percent(c))
        value = proto_word(reading).replace(".", "").removeprefix("Q")
        if tag in ("%", "Q") and len(value) == len(gs) and value.isdecimal():
            digits.extend(zip(gs, value))
    return (
        _matrix(ids),
        _matrix(digits),
        _matrix([v for v in ids if v[1].isdecimal()]),
        np.stack(words),
        np.array(names),
        np.stack(suffix),
    )


def _batch(samples, reference, neighbours):
    if not samples:
        return None
    X, y = reference
    dist, pick = distances(samples, X, neighbours)
    labels = y[pick]
    rival = np.where(labels != labels[:, 0, None], dist, 500000).min(1)
    return labels[:, 0], dist[:, 0], rival - dist[:, 0]


def _identity(page, images, reference, labels):
    chars = []
    locations = []
    for row in images:
        for cell in row[:2]:
            blocks = pieces(clean(cell))
            locations.append((len(chars), len(chars) + len(blocks)))
            chars.extend(map(feature, blocks))
    text, distance, gap = _batch(chars, reference, 12)
    pairs = []
    for k, site in enumerate(page):
        reading = labels["identity_labels"].get(".".join(map(str, site)))
        if reading:
            serial, code = reading.split()
        else:
            result = []
            for lo, hi in locations[2 * k : 2 * k + 2]:
                require(
                    hi > lo and distance[lo:hi].max() <= 18500 and gap[lo:hi].min() >= 1700,
                    ("identifier", site),
                )
                result.append("".join(text[lo:hi]))
            serial, code = result
        require(
            re.fullmatch(r"[1-9][0-9]{0,4}[a-c]?", serial)
            and re.fullmatch(r"(?:ex)?[0-9]{4}\.[0-9]{2}\.[0-9]{2}", code)
            and code.startswith("ex") == bool(not serial.isdecimal()),
            ("serial or tariff item", site, serial, code),
        )
        pairs.append((serial, code.removeprefix("ex").replace(".", ""), "visual" if reading else "glyph"))
    return pairs


def _words(features, x, words):
    # Quantised amplitudes keep the squared distances exactly representable.
    a = np.asarray(features, np.float32)
    d = (np.einsum("ij,ij->i", a, a)[:, None] + np.einsum("ij,ij->i", x, x) - 2 * a.dot(x.T)).astype(int)
    selected = words[d.argmin(1)]
    rival = np.where(selected[:, None] == words[None, :], 999999, d)
    return selected, rival.min(1) - d.min(1)


def _parse(tag, text):
    string = "".join(text)
    return (string[:-1] + "." + string[-1]).removesuffix(".0") if tag == "%" else tag + string


def _rates(page, images, samples, labels):
    _, rates, serials, x, words, percentages = samples
    chars = []
    keys = []
    tokens = []
    percents = []
    for row in images:
        for cell in row[2:]:
            tokens.append(mark(clean(cell)))
            c = rcrop(cell)
            percents.append(percent(c))
            tag, glyphs = splitrate(c)
            keys.append((tag, len(chars), len(chars) + len(glyphs)))
            chars.extend(map(feature, glyphs))
    # Different training regions, same physical cell. A missing glyph,
    # disagreement or weak result must have a direct visual attestation.
    digit = _batch(chars, rates, 8)
    independent = _batch(chars, serials, 8)
    word, lead = _words(tokens, x, words)
    suffix, _ = distances(percents, percentages, 1)
    result = []
    for i, (tag, start, stop) in enumerate(keys):
        n, r = page[i // 11]
        label = labels["rate_labels"].get(f"{n}.{r}.{3+i%11}")
        if label is not None:
            result.append((label, "V"))
            continue
        predicted = tag
        if stop > start:
            text, distance, gap = digit
            predicted = _parse(tag, text[start:stop])
            second = _parse(tag, independent[0][start:stop])
            require(
                predicted == second and distance[start:stop].max() <= 6000 and gap[start:stop].min() >= 3500,
                ("unresolved digit", n, r, 5 + i % 11),
            )
        require(tag != "?" and (tag != "%" or suffix[i, 0] <= 3000), ("unit", n, r, 5 + i % 11))
        require(
            predicted == word[i] or (tag == "%" and lead[i] <= 3000), ("unresolved mark", n, r, 5 + i % 11)
        )
        # Every D was also inspected in a contact sheet. Its exact token
        # remains bound to its original signed coordinate in the capture hash.
        result.append((str(predicted), "W" if predicted == word[i] else "D"))
    return result


def _annex_a(rows, labels):
    samples = _samples(rows, labels)
    results = []
    last = ("0", "")
    checks = {
        s + letter: labels["visual_sequences"][t]
        for s, keys in labels["split_checks"].items()
        for letter, t in zip("abc", keys)
    }
    pages = {}
    for site in rows:
        pages.setdefault(site[0], []).append(site)
    for n, page in pages.items():
        images = np.unpackbits(np.stack([rows[site][1] for site in page]), axis=-1)
        ids = _identity(page, images, samples[0], labels)
        annual = _rates(page, images, samples, labels)
        for i, ((_, r), (serial, code, identity)) in enumerate(zip(page, ids)):
            values, methods = zip(*annual[i * 11 : (i + 1) * 11])
            if serial.isdecimal():
                require(int(serial) == int(last[0]) + 1 and code > last[1], ("registration", n, r))
                last = serial, code
            else:
                require(
                    (serial[:-1], code) == last and checks.pop(serial) == list(values),
                    ("lettered entry", n, r),
                )
            results.append([n, r, serial, code, list(values), "".join(methods), identity])
        if n % 100 == 0:
            print(f"Decoded through page {n}", flush=True)
    require(not checks and last[0] == "11414", "missing serials or split entries")
    count = Counter("".join(r[5] for r in results))
    require(count == {"W": 118338, "D": 7149, "V": 661}, ("review coverage", count))
    return results


def read_signed_annex(path, labels, review=None):
    from .quota import read_quotas

    with fitz.open(path) as pdf:
        require(len(pdf) == 498, "unexpected page count")
        rows = _measure(pdf, labels["header_pages"])
        entries = _annex_a(rows, labels)
        quota = read_quotas(pdf, labels)
        if review is not None:
            from .review import export

            export(review, pdf, entries, rows, quota, labels)
    return {
        "entries": entries,
        "quota": quota,
        "pool3": labels["schedule_3_2"],
        "headrefs": labels["header_pages"],
    }
