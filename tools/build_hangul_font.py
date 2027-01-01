"""Rebuild the bundled Open Font License Hangul fallback from a pinned public font.

Supply NotoSansKR[wght].ttf and OFL.txt from
https://github.com/google/fonts/tree/main/ofl/notosanskr
Both inputs are checked locally. There is no network access at build or render time.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

SOURCE = "194018e6b2b293a7964f037b25c0249ce1418bc9ab3c971060a03aa57861e252"
LICENSE = "1c05c68c34f9708415aada51f17e1b0092d2cea709bf4a94cd38114f9e73d7d9"
OUT = Path(__file__).resolve().parents[1] / "cepa" / "fonts" / "hangul"


def build(source, license_path):
    for path, digest in [(source, SOURCE), (license_path, LICENSE)]:
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Check font source and licence before rebuilding.")
    font = TTFont(source, recalcTimestamp=False)
    options = subset.Options()
    options.hinting = False
    options.name_IDs = [0, 1, 2, 4, 5, 6, 13, 14]
    sub = subset.Subsetter(options=options)
    sub.populate(unicodes=[*range(0x1100, 0x1200), *range(0x3130, 0x3190),
                           *range(0xA960, 0xA980), *range(0xAC00, 0xD7B0),
                           *range(0xD7B0, 0xD800), 32])
    sub.subset(font)
    instantiateVariableFont(font, {"wght": 400}, inplace=True)
    names = font["name"]
    for key, value in [(1, "Hangul Evidence"), (2, "Regular"), (4, "Hangul Evidence Regular"),
                       (6, "HangulEvidence-Regular")]:
        names.removeNames(nameID=key)
        names.setName(value, key, 3, 1, 0x409)
    if not set(range(0xAC00, 0xD7A4)).issubset(font.getBestCmap()):
        raise ValueError("Incomplete Hangul syllable coverage.")
    OUT.mkdir(exist_ok=True, parents=True)
    target = OUT / "HangulEvidence-Regular.ttf"
    font.save(target)
    notice = "\n".join(line.rstrip() for line in license_path.read_text(encoding="utf-8").splitlines())
    (OUT / "OFL.txt").write_text(notice.rstrip()+"\n", encoding="utf-8", newline="\n")
    print(target.name, target.stat().st_size, sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", type=Path)
    parser.add_argument("license", type=Path)
    args = parser.parse_args()
    build(args.font, args.license)
