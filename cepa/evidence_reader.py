"""Small isolated document reader. Output remains an untrusted observation.

Only configured local readers receive bytes, via stdin. No file names, subject
names, message history, environment credentials or URLs reach the child process.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import unicodedata

MAX_BYTES = 4 * 1024 * 1024
MAX_CHARS = 96_000
LIMIT = threading.BoundedSemaphore(2)
PHOTOS = {".png", ".jpg", ".jpeg", ".webp"}
TEXT = {".txt", ".csv", ".tsv", ".md", ".json"}
WORKER = Path(__file__).resolve().parents[1] / "tools" / "evidence_worker.py"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
UNSAFE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def photo_enabled():
    home = Path(os.getenv("ORIGINBRIDGE_TESSDATA", ""))
    return bool(os.getenv("ORIGINBRIDGE_TESSDATA") and
                Path(os.getenv("ORIGINBRIDGE_OCR_PYTHON", "")).is_file() and
                all((home / (tag+".traineddata")).is_file() for tag in ("eng","ara")))


def safe_name(name):
    name = UNSAFE.sub("", unicodedata.normalize("NFKC", name)).replace("\\","/").split("/")[-1]
    if not 1 <= len(name) <= 180 or name.startswith("."):
        raise ValueError("Supply a readable file name and extension.")
    return name


def _worker(raw, mode, *, ocr=False):
    if ocr and not photo_enabled():
        raise ValueError("Local photo reading is unavailable. Use a searchable PDF or text.")
    py = os.environ["ORIGINBRIDGE_OCR_PYTHON"] if ocr else sys.executable
    keep = {"SYSTEMROOT","WINDIR","TEMP","TMP","PATH","PROGRAMDATA","LD_LIBRARY_PATH"}
    env = {k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    if ocr:
        env.update(OB_DATA=os.environ["ORIGINBRIDGE_TESSDATA"], OB_MODULE=os.getenv("ORIGINBRIDGE_OCR_MODULE",""))
    if not LIMIT.acquire(timeout=.5):
        raise ValueError("The secure reader is busy. Try again shortly.")
    try:
        result = subprocess.run([py, "-I", "-B", str(WORKER), mode], input=raw,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                                timeout=36 if ocr else 14, creationflags=HIDDEN, check=True)
        pages = json.loads(result.stdout)
        if not isinstance(pages,list) or not 1<=len(pages)<=12 or any(not isinstance(p,str) for p in pages):
            raise ValueError
        return pages
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError("Could not safely read the document. Use a clear, unencrypted copy.") from exc
    finally:
        LIMIT.release()


def extract(raw: bytes, filename: str) -> list[str]:
    if not isinstance(raw,bytes) or not 1 <= len(raw) <= MAX_BYTES:
        raise ValueError("Use one nonempty file up to 4 MB.")
    suffix = Path(safe_name(filename)).suffix.casefold()
    if suffix in TEXT:
        try:
            pages = [raw.decode("utf-8-sig")]
        except UnicodeError as exc:
            raise ValueError("Use UTF-8 text.") from exc
    elif suffix in PHOTOS:
        pages = _worker(raw,suffix[1:],ocr=True)
    elif suffix == ".pdf" and raw.startswith(b"%PDF-"):
        pages = _worker(raw,"pdf")
        if any(len(p.strip())<5 for p in pages) and photo_enabled() and len(pages)<=4:
            scanned = _worker(raw,"scanned",ocr=True)
            if len(pages)!=len(scanned):
                raise ValueError("Page count mismatch. Use a fresh copy.")
            pages = [p if len(p.strip())>=5 else image for p,image in zip(pages,scanned)]
    else:
        raise ValueError("Use a PDF, UTF-8 text or an enabled photograph.")
    if sum(map(len,pages))>MAX_CHARS or any("\x00" in p for p in pages):
        raise ValueError("Reduce the document length or remove binary content.")
    clean = [UNSAFE.sub("",p).strip() for p in pages]
    if any(len(p)<4 or len(re.findall(r"\w",p))<3 for p in clean):
        raise ValueError("A page is unreadable. Provide a clear photo or searchable PDF.")
    return clean
