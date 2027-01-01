"""Re-run the unmodified founder suite in a clean, separate directory.

Use a Python environment with the archived requirements and pytest installed.
The executable original benchmark scripts are preserved but not invoked here.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

REF = "b63f6c49c8d312a3218828d99dd8f457fdcef932"
EXPECTED = "328b2c67b448a2f3eeaec64488fbe2f85f1c14c02ec1a46e328343d423b430e9"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", type=Path, help="Original-b63f6c4.zip from the preservation package")
    path = ap.parse_args().archive
    raw = path.read_bytes() if path else subprocess.check_output(
        ["git", "archive", "--format=zip", REF], cwd=Path(__file__).resolve().parents[1])
    if sha256(raw).hexdigest() != EXPECTED:
        raise ValueError("Archive differs from the preserved founder baseline. Use the frozen copy.")
    with TemporaryDirectory(prefix="originbridge-founder-") as work, ZipFile(BytesIO(raw)) as archive:
        archive.extractall(work)
        env = {k:v for k,v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "WINDIR", "TMP", "TEMP", "PATHEXT", "LANG", "COMSPEC"}}
        env.update(PYTHONPATH=work, PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
                   CEPA_OFFLINE_ONLY="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                   ORIGINBRIDGE_DB_PATH=str(Path(work) / "tests.db"), HOME=work, USERPROFILE=work)
        return subprocess.call([sys.executable, "-m", "pytest", "-q", "--tb=short", "tests"], cwd=work, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
