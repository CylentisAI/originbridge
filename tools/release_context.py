"""Export a committed, local build context and its separate digest list.

Run only from this project. No untracked files, test recordings, historic
presentation folder or operator state can enter the context. This script
does not invoke Docker, contact a registry, or publish anything.
"""
import argparse
from fnmatch import fnmatchcase
from hashlib import sha256
import io
from pathlib import Path, PurePosixPath
import subprocess
from zipfile import ZipFile

APP = Path(__file__).resolve().parents[1]
TOOLS = {
    "tools/evidence_worker.py",
    "tools/channel_voice.py",
    "tools/channel_model.mjs",
    "tools/study_access.py",
    "tools/prepare_database.py",
    "tools/discovery/collect.py",
    "tools/discovery/reader.py",
    "tools/discovery/net.py",
    "tools/discovery/identities.py",
    "tools/discovery/east.py",
    "tools/discovery/east_markets.py",
    "tools/discovery/east_profiles.py",
    "tools/discovery/east_registers.py",
    "tools/discovery/gulf.py",
    "tools/discovery/gulf_products.py",
    "tools/discovery/gulf_variants.py",
    "tools/discovery/west.py",
    "tools/discovery/west_profiles.py",
    "tools/discovery/west_terms.py",
    "tools/discovery/west_factories.py",
    "tools/discovery/precision.py",
    "tools/discovery/fittings.py",
    "tools/discovery/providers.py",
    "tools/discovery/packs.py",
    "tools/discovery/emirates.py",
    "tools/verify_origin_receipt.py",
}
META = {".dockerignore", "Dockerfile", "requirements.txt", "requirements.in"}
MEDIA = {
    "submission/OriginBridge_Pitch_Deck.pdf",
    "submission/pitch_deck.html",
    "submission/assets/hero-dubai-port.jpg",
    "submission/assets/OriginBridge_Demo.mp4",
    "submission/assets/OriginBridge_Demo.vtt",
    "submission/assets/deck.css",
    "submission/assets/deck.js",
    "submission/assets/deck-data.js",
    *(f"submission/assets/slide-{i:02}.png" for i in range(1, 15)),
}
SUFFIXES = {".py", ".js", ".css", ".html", ".svg", ".txt", ".xlsx", ".woff2", ".json", ".gz"}


def approved(name):
    path = PurePosixPath(name)
    if name in MEDIA | META | TOOLS or name == 'cepa/fonts/hangul/HangulEvidence-Regular.ttf':
        return True
    if not name.startswith("cepa/"):
        return False
    if (
        path.is_absolute()
        or "\\" in name
        or ":" in name
        or ".." in path.parts
        or any(
            part.startswith(".") or part in {"private", "node_modules", "__pycache__"} for part in path.parts
        )
        or (path.suffix not in SUFFIXES and path.name not in {"LICENSE", "NOTICE"})
    ):
        raise ValueError(f"Review a new runtime file before inclusion: {name}")
    return True


def package(output):
    output = output.resolve()
    if output.is_relative_to(APP):
        raise ValueError("Choose a new directory outside this checkout")
    ref = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=APP, text=True).strip()
    paths = ["cepa", "submission", "tools", *sorted(META)]
    subprocess.run(["git", "diff", "--quiet", ref, "--", *paths], check=True, cwd=APP)
    raw = subprocess.check_output(["git", "archive", "--format=zip", ref, "--", *paths], cwd=APP)
    records = []
    with ZipFile(io.BytesIO(raw)) as archive:
        files = {x.filename: x for x in archive.infolist() if not x.is_dir() and approved(x.filename)}
        if not (MEDIA | META | TOOLS | {"cepa/web_app.py", "cepa/pdf_script.py"}) <= set(files):
            raise ValueError("Runtime sources, deck or workers missing")
        rules = archive.read(".dockerignore").decode().splitlines()
        recipe = archive.read("Dockerfile").decode().splitlines()
        for name in sorted(TOOLS | MEDIA):
            if not any(rule.startswith("!") and fnmatchcase(name, rule[1:]) for rule in rules):
                raise ValueError("No build exemption for " + name)
        for name in TOOLS:
            if not any(line.startswith("COPY ") and name in line.split() for line in recipe):
                raise ValueError("Missing runtime tool " + name)
        output.mkdir(mode=0o700, exist_ok=False)
        folder = output / "context"
        folder.mkdir(mode=0o700)
        for name, entry in sorted(files.items()):
            if entry.external_attr >> 28 == 10:
                raise ValueError("A release path is a symlink")
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            raw = archive.read(entry)
            target.write_bytes(raw)
            records.append(f"{sha256(raw).hexdigest()}  {name}\n")
    (output / "SHA256SUMS").write_text("".join(records), encoding="utf-8", newline="\n")
    (output / "REVISION").write_text(ref + "\n", encoding="ascii")
    return {"revision": ref, "files": len(records)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    print(package(parser.parse_args().new_directory))
