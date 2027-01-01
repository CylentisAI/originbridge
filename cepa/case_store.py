"""Short-lived private workspaces for the public simulator.

A fresh schema leaves older case tables untouched. Transactions serialize competing
approvals. No client supplies an owner, a case ID, or a state during creation.
"""
from __future__ import annotations

from contextlib import contextmanager, closing
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time

from cepa import ops_store, passports, outcome_evidence, industry_privacy
from cepa.negotiation_store import SCHEMA as NEGOTIATION_SCHEMA
from cepa.discovery import casework as supplier_research
from cepa.channel_store import CHANNEL_SCHEMA, expire_channel, run as channel_run

from cepa.quotes import can_attest
from cepa.sample_terms import desk_progress


class InvalidStateTransitionError(ValueError):
    pass


class PermissionGateError(PermissionError):
    pass


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _path():
    default = Path(__file__).resolve().parents[1] / "results" / "originbridge_cases.db"
    path = Path(os.environ.get("ORIGINBRIDGE_DB_PATH") or default)
    path.parent.mkdir(exist_ok=True, parents=True)
    return path


def init_runtime_db():
    # WhatsApp, renewal and direct supplier revocation share these grants
    # even when an owner has never opened the reviewer workspace.
    from cepa.review_store import SCHEMA as REVIEW_SCHEMA
    with closing(sqlite3.connect(_path(), timeout=10)) as conn:
        conn.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS ob_cases (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, created TEXT NOT NULL,
                updated TEXT NOT NULL, stage TEXT NOT NULL, record TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ob_by_owner ON ob_cases(owner, updated);
            CREATE TABLE IF NOT EXISTS ob_editions (
                case_id TEXT NOT NULL, seal TEXT NOT NULL, record TEXT NOT NULL,
                PRIMARY KEY(case_id,seal),
                FOREIGN KEY(case_id) REFERENCES ob_cases(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS ob_inbox (
                owner TEXT NOT NULL, message TEXT NOT NULL, case_id TEXT NOT NULL,
                PRIMARY KEY(owner,message),
                FOREIGN KEY(case_id) REFERENCES ob_cases(id) ON DELETE CASCADE
            );
        """ + CHANNEL_SCHEMA + ops_store.SCHEMA + passports.SCHEMA + outcome_evidence.SCHEMA + industry_privacy.SCHEMA + NEGOTIATION_SCHEMA + REVIEW_SCHEMA + supplier_research.SCHEMA + ops_store.FOLLOW_THROUGH)
        supplier_research.ensure_view_options(conn)


def owner_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _expiry():
    return (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")


_active = ContextVar("ob_write", default=None)


@contextmanager
def transaction(*, write=False):
    """A message, case mutations and the resulting work commit or roll back together.

    Nested tools use savepoints so declining a single tool cannot persist partial
    state. Never hold this context across a network call, inference or an await.
    """
    existing = _active.get()
    if existing is not None:
        if not write:
            yield existing
            return
        existing.execute("SAVEPOINT ob_tool")
        try:
            yield existing
        except BaseException:
            existing.execute("ROLLBACK TO ob_tool")
            raise
        finally:
            existing.execute("RELEASE ob_tool")
        return
    init_runtime_db()
    with closing(sqlite3.connect(_path(), timeout=10)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            if write:
                conn.execute("BEGIN IMMEDIATE")
                industry_privacy.expire(conn)
                ops_store.expire(conn)
                conn.execute("DELETE FROM ob_cases WHERE NOT " + ops_store.ACTIVE, (_expiry(),))
                expire_channel(conn, time.time())
                token = _active.set(conn)
                try:
                    yield conn
                finally:
                    _active.reset(token)
            else:
                conn.execute("BEGIN")
                yield conn


_transaction = transaction


def _fetch(conn, key, owner):
    row = conn.execute("SELECT record FROM ob_cases WHERE id=? AND owner=? AND " + ops_store.ACTIVE,
                       (key, owner, _expiry())).fetchone()
    if row is None:
        raise KeyError("Unknown or expired private case.")
    case = json.loads(row["record"])
    # Earlier workspaces only supported exercise suppliers. Missing mode
    # on those open orders must never broaden to real directory sourcing.
    # Leave every signed snapshot and its evidence byte-for-byte intact.
    if not case.get("seal_hash"):
        for field in ("original_shipment", "shipment"):
            if isinstance(case.get(field), dict):
                case[field].setdefault("sourcing_mode", "exercise")
    return case


def _persist(conn, case, owner, message_id):
    case["updated_at"] = utc_now()
    payload = json.dumps(case, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    if len(payload.encode()) > 2_500_000 or len(case["events"]) > 150:
        raise ValueError("Case review limit reached. Start a clean assessment.")
    conn.execute("""INSERT INTO ob_cases VALUES (?,?,?,?,?,?)
                 ON CONFLICT(id) DO UPDATE SET updated=excluded.updated, stage=excluded.stage,
                 record=excluded.record WHERE owner=excluded.owner""",
                 (case["case_id"], owner, case["created_at"], case["updated_at"], case["state"], payload))
    supplier_research.reconsider(conn, owner, case)
    if case.get("seal_hash") and case["state"] == "PACK_GENERATED":
        # Append once in the same transaction as the approval. A return can only
        # change the working case. Its predecessor stays available until deletion.
        conn.execute("INSERT INTO ob_editions VALUES (?,?,?)", (case["case_id"], case["seal_hash"], payload))
    if message_id:
        conn.execute("INSERT INTO ob_inbox VALUES (?,?,?)", (owner, message_id, case["case_id"]))


def withdraw_mandate(case_id, owner, *, revision, action, mandate_id, terms_hash):
    """Permit an exact withdrawal even while ordinary edits are frozen.

    No callback, replacement terms, dispatch or resume can enter this path.
    The owner, case revision and mandate must match under the same write lock.
    """
    from cepa import negotiation

    if not owner or not case_id or action not in {"restrict", "revoke"}:
        raise PermissionGateError("An exact withdrawal is required.")
    with _transaction(write=True) as conn:
        case = _fetch(conn, case_id, owner)
        if revision != len(case["events"]):
            raise InvalidStateTransitionError("Review the latest mandate before withdrawing it.")
        spec = negotiation._guard(case, {"mandate_id": mandate_id, "terms_hash": terms_hash})
        if spec["status"] not in negotiation.STAGES or case.get("seal_hash"):
            raise InvalidStateTransitionError("This mandate is closed.")
        if action == "restrict":
            negotiation._restrict(conn, owner, case, spec)
        else:
            negotiation._end(conn, owner, case, spec, "revoked")
        _persist(conn, case, owner, None)
        return view(case, conn=conn, owner=owner)


def mutate(case_id, owner, fn, *, message_id=None):
    if not owner:
        raise PermissionGateError("Start a private session first.")
    with _transaction(write=True) as conn:
        if message_id:
            row = conn.execute("SELECT case_id FROM ob_inbox WHERE owner=? AND message=?",
                               (owner, message_id)).fetchone()
            if row:
                if case_id and case_id != row["case_id"]:
                    raise PermissionGateError("Message already processed for a different case.")
                return view(_fetch(conn, row["case_id"], owner))
        if case_id:
            case = _fetch(conn, case_id, owner)
            active = channel_run(conn, owner, case_id)
            if active and active["paused"]:
                raise InvalidStateTransitionError("This case is paused. Resume it in WhatsApp before editing.")
        else:
            if conn.execute("SELECT COUNT(*) FROM ob_cases WHERE owner=?", (owner,)).fetchone()[0] >= 60:
                raise ValueError("Session case limit reached. Clear a private case before starting another.")
            case = {"case_id": "OB-" + secrets.token_hex(12).upper(), "created_at": utc_now(),
                    "state": "RECEIVED", "messages": [], "events": []}
        fn(case)
        _persist(conn, case, owner, message_id)
        return view(case, conn=conn, owner=owner)


def view(case, *, conn=None, owner=None):
    public = {k: v for k, v in case.items() if not k.startswith("_")}
    key, seal = case["case_id"], case.get("seal_hash")
    channel = channel_run(conn, owner, key) if conn else None
    if channel:
        from cepa.case_activity import receipts
        public["conversation"] = {
            "mode": channel["exercise"],
            "paused": bool(channel["paused"]),
            "receipts": receipts(conn, owner, key),
        }
    from cepa.assessment_change import pending
    if pending(case):
        public["recheck_rules"] = True
    public["can_attest"] = not public.get("recheck_rules") and can_attest(case)
    public["desk_step"] = desk_progress(case)
    public["has_pack"] = bool(seal)
    kinds = {doc["doc_type"] for doc in case.get("original_shipment", {}).get("supporting_docs", [])}
    public["sample_fields_available"] = bool(not seal and any(
        row["doc_type"] not in kinds for row in case.get("_sample_documents", [])))
    public["pdf_url"] = f"/api/cases/{key}/pdf" if seal else None
    public["verify_url"] = f"/verify/{key}?seal={seal}" if seal else None
    public["reviewer_scopes"] = list(case.get("_copies", {}))
    public["revision"] = len(case["events"])
    if conn and owner and (report := supplier_research.project(conn, owner, case)):
        public["supplier_research"] = report
    if conn and owner and case.get("_negotiation"):
        from cepa.negotiation_pending import project
        project(conn, owner, case, public)
    return public


def get_case(case_id, *, owner="local"):
    with _transaction() as conn:
        return view(_fetch(conn, case_id, owner), conn=conn, owner=owner)


def list_cases(limit=20, *, owner="local"):
    with _transaction() as conn:
        rows = conn.execute(f"""SELECT id AS case_id, stage AS state, updated AS updated_at
                             FROM ob_cases WHERE owner=? AND {ops_store.ACTIVE} ORDER BY updated DESC, rowid DESC LIMIT ?""",
                            (owner, _expiry(), min(60, max(1, limit))))
        return [dict(row) for row in rows]


def clear_case(case_id, *, owner="local"):
    with _transaction(write=True) as conn:
        _fetch(conn, case_id, owner)
        conn.execute("DELETE FROM ob_cases WHERE id=? AND owner=?", (case_id, owner))
    return {"removed": True}


def _edition(conn, case_id, seal):
    row = conn.execute("SELECT record FROM ob_editions WHERE case_id=? AND seal=?", (case_id, seal)).fetchone()
    if not row:
        raise KeyError("Unknown edition.")
    return json.loads(row["record"])


def get_case_pack_artifacts(case_id, *, owner="local", seal=None):
    with _transaction() as conn:
        case = _fetch(conn, case_id, owner)
        if seal and seal != case.get("seal_hash"):
            case = _edition(conn, case_id, seal)
    if case["state"] != "PACK_GENERATED" or "_receipt" not in case:
        raise InvalidStateTransitionError("The final review record requires human approval.")
    return {**view(case), "dossier_text": case["_dossier"], "receipt_bundle": case["_receipt"],
            "pdf_b64": case["_pdf"], "reviewer_copies": case.get("_copies", {}),
            "reviewer_files": case.get("_reviewer_files", {}),
            "sample_pdfs": case.get("_sample_pdfs", {})}


def get_quote_pdf(case_id, index, *, owner="local"):
    with _transaction() as conn:
        case = _fetch(conn, case_id, owner)
    if str(index) not in case.get("_sample_pdfs", {}):
        raise KeyError("Only locally generated sample inputs are downloadable.")
    return case["_sample_pdfs"][str(index)]


def lookup_seal(case_id, seal):
    if not seal or len(seal) != 64 or not seal.isascii():
        return None
    with _transaction() as conn:
        row = conn.execute("SELECT record FROM ob_cases WHERE id=? AND " + ops_store.ACTIVE, (case_id, _expiry())).fetchone()
        if not row:
            return None
        case = json.loads(row["record"])
        if case.get("seal_hash") and secrets.compare_digest(case["seal_hash"], seal):
            return case
        try:
            return {**_edition(conn, case_id, seal), "_historical": True}
        except KeyError:
            return None


def find_latest_case_by_phone(phone: str) -> str | None:
    cases = list_cases(limit=1, owner=owner_digest("whatsapp:" + phone))
    return cases[0]["case_id"] if cases else None
