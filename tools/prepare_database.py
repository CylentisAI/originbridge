"""Build a checked SQLite candidate from a stopped installation.

Use an approved, access-controlled directory outside the release tree.
The source is opened read-only. The output path must be new. No case,
contact, signature, file content, or access token is printed. No Web
application or worker is started. This command never switches a service.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]
BASE = {"ob_cases", "ob_editions", "ob_inbox"}


def integrity(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Database integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database has orphan records")


def tables(db):
    return {
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }


def quoted(table):
    return '"' + table.replace('"', '""') + '"'


def fingerprint(db, table):
    # sqlite3.backup preserves row order. The comparison also catches a change
    # in the actual content of a case or signed edition without printing it.
    digest = sha256()
    count = 0
    for row in db.execute("SELECT * FROM " + quoted(table)):
        digest.update(repr(row).encode("utf-8") + b"\n")
        count += 1
    return count, digest.digest()


def check_schema(db, ref):
    for table in tables(ref):
        columns = "PRAGMA table_info(" + quoted(table) + ")"
        if db.execute(columns).fetchall() != ref.execute(columns).fetchall():
            raise ValueError("Unexpected columns in " + table)
    for kind in ("index", "trigger"):
        sql = "SELECT name FROM sqlite_schema WHERE type=? AND sql IS NOT NULL"
        if not set(ref.execute(sql, (kind,))).issubset(set(db.execute(sql, (kind,)))):
            raise ValueError("Missing a required " + kind)


def candidate(original: Path, destination: Path):
    original = original.resolve(strict=True)
    target = destination.parent.resolve(strict=True) / destination.name
    if not original.is_file() or target == original:
        raise ValueError("Choose a source database file and a different, new destination")
    if target.is_relative_to(PACKAGE):
        raise ValueError("The candidate must live outside the release directory")
    if target.is_symlink() or any(
        Path(str(target) + end).exists() for end in ("", "-wal", "-shm", "-journal")
    ):
        raise FileExistsError("Choose a new database and sidecar path")
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["CEPA_OFFLINE_ONLY"] = "1"
    os.environ["ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE"] = "0"
    sys.path.insert(0, str(PACKAGE))
    from cepa.case_store import init_runtime_db

    with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True, timeout=10)) as source:
        source.execute("PRAGMA query_only=ON")
        source.execute("BEGIN")
        integrity(source)
        existing = tables(source)
        if not BASE <= existing:
            raise ValueError("No matching OriginBridge case, edition and inbox tables")
        before = {k: fingerprint(source, k) for k in existing}
        # An exclusive create protects both the source and previous rehearsals.
        os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
        source.rollback()

    previous = os.environ.get("ORIGINBRIDGE_DB_PATH")
    try:
        with tempfile.TemporaryDirectory(prefix="originbridge-schema-") as empty:
            sample = Path(empty) / "reference.sqlite"
            os.environ["ORIGINBRIDGE_DB_PATH"] = str(sample)
            init_runtime_db()
            os.environ["ORIGINBRIDGE_DB_PATH"] = str(target)
            init_runtime_db()
            init_runtime_db()
            with closing(sqlite3.connect(target)) as db, closing(sqlite3.connect(sample)) as ref:
                integrity(db)
                check_schema(db, ref)
                current = tables(db)
                if not existing <= current or any(fingerprint(db, k) != v for k, v in before.items()):
                    raise ValueError("Stored records changed during preparation")
                if db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] != 0:
                    raise ValueError("Close other users of the candidate and repeat with a new file")
    finally:
        if previous is None:
            os.environ.pop("ORIGINBRIDGE_DB_PATH", None)
        else:
            os.environ["ORIGINBRIDGE_DB_PATH"] = previous
    with target.open("rb") as f:
        import hashlib

        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return dict(
        verified=True,
        original_tables=len(existing),
        tables=len(current),
        added=sorted(current - existing),
        original_records=sum(value[0] for value in before.values()),
        existing_content_preserved=True,
        schema_repeated=True,
        sha256=sha,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("new_file", type=Path)
    args = parser.parse_args()
    if os.name == "posix":
        os.umask(0o077)
    print(json.dumps(candidate(args.source, args.new_file), indent=2))
