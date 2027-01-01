"""Case-bound review grants, immutable decision events and isolated evidence bytes.

Security uses wall time. Session expiry/deletion cascades through the case.
Every entry point runs in the existing workspace transaction. This module
never starts a second connection or uses executescript in a write transaction.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import time

from cepa import ops_store
from cepa.case_store import InvalidStateTransitionError, PermissionGateError, get_case, utc_now
from cepa.review_evidence import check_projection, compact, signed_projection, verified_edition

DENIED = "Review access is unavailable. Request a current grant."
SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_review_grants (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    digest TEXT UNIQUE NOT NULL, name TEXT NOT NULL, purpose TEXT NOT NULL, role TEXT NOT NULL,
    challenge INTEGER NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL, revoked INTEGER,
    editions TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_review_case ON ob_review_grants(owner,case_id);
CREATE TABLE IF NOT EXISTS ob_review_issues (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    grant_id TEXT NOT NULL REFERENCES ob_review_grants(id) ON DELETE CASCADE,
    event TEXT NOT NULL, fingerprint TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL,
    content TEXT NOT NULL, UNIQUE(grant_id,event)
);
CREATE INDEX IF NOT EXISTS ob_review_case_issues ON ob_review_issues(owner,case_id);
CREATE TABLE IF NOT EXISTS ob_review_trail (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    grant_id TEXT NOT NULL REFERENCES ob_review_grants(id) ON DELETE CASCADE,
    issue_id TEXT REFERENCES ob_review_issues(id) ON DELETE CASCADE,
    digest TEXT NOT NULL, proof TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_review_case_trail ON ob_review_trail(owner,case_id,seq);
CREATE INDEX IF NOT EXISTS ob_review_issue_trail ON ob_review_trail(issue_id,seq);
CREATE TABLE IF NOT EXISTS ob_review_access (
    grant_id TEXT NOT NULL REFERENCES ob_review_grants(id) ON DELETE CASCADE,
    version INTEGER NOT NULL, method TEXT NOT NULL, via TEXT NOT NULL,
    seen TEXT NOT NULL, uses INTEGER NOT NULL, PRIMARY KEY(grant_id,version,method,via)
);
CREATE TABLE IF NOT EXISTS ob_review_responses (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    issue_id TEXT NOT NULL REFERENCES ob_review_issues(id) ON DELETE CASCADE,
    supplier TEXT NOT NULL, event TEXT NOT NULL, received TEXT NOT NULL,
    digest TEXT NOT NULL, body BLOB NOT NULL, details TEXT NOT NULL,
    UNIQUE(issue_id,supplier,event)
);
CREATE INDEX IF NOT EXISTS ob_review_inputs ON ob_review_responses(owner,case_id,issue_id);
CREATE TABLE IF NOT EXISTS ob_review_covers (
    response_id TEXT PRIMARY KEY REFERENCES ob_review_responses(id) ON DELETE CASCADE,
    body BLOB NOT NULL
);
"""


def init(db):
    for statement in SCHEMA.split(";"):
        if statement.strip():
            db.execute(statement)


def identity():
    return secrets.token_hex(10).upper()


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _encoded(data):
    return compact(data).decode("ascii")


def _decode(row):
    if not row:
        raise PermissionGateError(DENIED)
    result = dict(row)
    result.pop("digest")
    result.update(editions=json.loads(row["editions"]), challenge=bool(row["challenge"]))
    return result


def resolve(db, token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise PermissionGateError(DENIED)
    grant = _decode(db.execute(
        """SELECT g.* FROM ob_review_grants g JOIN ob_cases c ON c.id=g.case_id AND c.owner=g.owner
           WHERE g.digest=? AND g.revoked IS NULL AND g.expires>unixepoch()""",
        (_digest("review:" + token),)).fetchone())
    try:
        get_case(grant["case_id"], owner=grant["owner"])
    except KeyError:
        raise PermissionGateError(DENIED) from None
    return grant


def by_owner(db, *, owner, case_id, grant_id):
    return _decode(db.execute(
        "SELECT * FROM ob_review_grants WHERE id=? AND owner=? AND case_id=?",
        (grant_id, owner, case_id)).fetchone())


def active(grant):
    return not grant["revoked"] and grant["expires"] > time.time()


def summary(grant):
    return {**{k: grant[k] for k in ("id", "case_id", "name", "purpose", "role", "challenge",
                                    "created", "expires", "revoked")},
            "active": active(grant), "versions": sorted(int(n) for n in grant["editions"])}


def grants(db, owner, case_id):
    results = []
    for row in db.execute(
            "SELECT * FROM ob_review_grants WHERE owner=? AND case_id=? ORDER BY rowid DESC", (owner, case_id)):
        uses = [dict(r) for r in db.execute(
            "SELECT version,method,via,seen,uses FROM ob_review_access WHERE grant_id=? ORDER BY seen DESC", (row["id"],))]
        results.append({**summary(_decode(row)), "activity": uses})
    return results


def record_access(db, grant, method, version, via):
    db.execute("""INSERT INTO ob_review_access VALUES(?,?,?,?,?,1)
                  ON CONFLICT(grant_id,version,method,via) DO UPDATE SET seen=excluded.seen,uses=uses+1""",
               (grant["id"], version, method, via, utc_now()))


def audit(db, grant, topic, *, issue=None, **facts):
    """Sign each state transition and chain it to the previous case event."""
    owner, case_id = grant["owner"], grant["case_id"]
    last = db.execute(
        "SELECT digest FROM ob_review_trail WHERE owner=? AND case_id=? ORDER BY seq DESC LIMIT 1",
        (owner, case_id)).fetchone()
    body = {"schema": "OriginBridge/review-event/1", "case_id": case_id, "at": utc_now(),
            "grant_id": grant["id"], "issue_id": issue, "kind": topic,
            "previous": last["digest"] if last else None, "facts": facts}
    envelope = signed_projection(body)
    digest = envelope["proof"]["payload_sha256"]
    db.execute("""INSERT INTO ob_review_trail(owner,case_id,grant_id,issue_id,digest,proof)
                  VALUES(?,?,?,?,?,?)""", (owner, case_id, grant["id"], issue, digest, _encoded(envelope)))
    if ops_store.workspace(db, owner):
        ops_store.record(db, owner, "review",
                         {"action": topic, "review_event": digest, "issue_id": issue}, case_id=case_id)
    return digest


def event(row):
    """Verify a recorded event before trusting any derived status or content."""
    try:
        envelope = json.loads(row["proof"])
        body = check_projection(envelope, expected_key=envelope["proof"]["public_key_hex"],
                                expected_hash=row["digest"])
        if (body["case_id"] != row["case_id"] or body["grant_id"] != row["grant_id"]
                or body["issue_id"] != row["issue_id"]):
            raise ValueError("Review event mismatch.")
        return body
    except Exception as exc:
        raise InvalidStateTransitionError("The review history could not be verified.") from exc


def trail(db, owner, case_id, *, full=False):
    previous = None
    rows = []
    for row in db.execute("SELECT * FROM ob_review_trail WHERE owner=? AND case_id=? ORDER BY seq", (owner, case_id)):
        body = event(row)
        if body["previous"] != previous:
            raise InvalidStateTransitionError("The review history could not be verified.")
        previous = row["digest"]
        rows.append(json.loads(row["proof"]) if full else {"kind": body["kind"], "at": body["at"], "issue_id": body["issue_id"],
                                           "grant_id": body["grant_id"], "digest": row["digest"]})
    return rows


def available(case):
    editions = {r["version"]: r["seal"] for r in case.get("history", [])}
    if case.get("has_pack") and case.get("seal_hash"):
        editions[case["version"]] = case["seal_hash"]
    return editions


def _checked(owner, case, role, version):
    seal = available(case).get(version)
    if not seal:
        raise InvalidStateTransitionError("Choose a signed edition first.")
    source = verified_edition(owner=owner, case_id=case["case_id"], version=version, seal=seal, role=role)
    return {"seal": seal, "copy_sha256": source["integrity"]["copy_sha256"],
            "key_sha256": source["integrity"]["key_sha256"]}


def edition(grant, version):
    target = grant["editions"].get(str(version))
    if not target or type(version) is not int:
        raise PermissionGateError(DENIED)
    source = verified_edition(owner=grant["owner"], case_id=grant["case_id"], version=version,
                              seal=target["seal"], role=grant["role"])
    if any(source["integrity"][key] != target[key] for key in ("copy_sha256", "key_sha256")):
        raise InvalidStateTransitionError("This copy no longer matches the authorised edition.")
    return source


def issue_grant(db, *, owner, case, role, name, purpose, challenge, minutes, versions):
    ident = identity()
    case_id = case["case_id"]
    if db.execute("SELECT COUNT(*) FROM ob_review_grants WHERE owner=? AND case_id=?",
                  (owner, case_id)).fetchone()[0] >= 80:
        raise ValueError("Review grant limit reached for this case.")
    editions = {str(v): _checked(owner, case, role, v) for v in sorted(versions)}
    now = int(time.time())
    end = now + minutes * 60
    session = ops_store.workspace(db, owner)
    if session:
        end = min(session["expires"], end)
    token = secrets.token_urlsafe(32)
    db.execute("""INSERT INTO ob_review_grants VALUES(?,?,?,?,?,?,?,?,?,?,NULL,?)""",
               (ident, owner, case_id, _digest("review:" + token), name, purpose,
                role, int(challenge), now, end, _encoded(editions)))
    grant = by_owner(db, owner=owner, case_id=case_id, grant_id=ident)
    audit(db, grant, "grant", role=role, challenge=challenge, expires=end, editions=editions,
          audience=_digest(name), purpose=purpose)
    return {"grant": summary(grant), "url": "/review#" + token, "sensitive": True}


def extend(db, *, grant, case, version):
    if not active(grant) or grant["case_id"] != case["case_id"]:
        raise PermissionGateError(DENIED)
    if str(version) in grant["editions"]:
        raise InvalidStateTransitionError("This edition is already shared.")
    grant["editions"][str(version)] = target = _checked(grant["owner"], case, grant["role"], version)
    db.execute("UPDATE ob_review_grants SET editions=? WHERE id=? AND owner=? AND case_id=?",
               (_encoded(grant["editions"]), grant["id"], grant["owner"], case["case_id"]))
    audit(db, grant, "shared", version=version, target=target)
    return {"grant": summary(grant)}


def revoke(db, grant):
    if not grant["revoked"]:
        db.execute("UPDATE ob_review_grants SET revoked=unixepoch() WHERE id=? AND owner=? AND case_id=?",
                   (grant["id"], grant["owner"], grant["case_id"]))
        audit(db, grant, "revoked")
    return {"revoked": True, "grant_id": grant["id"]}


def _read_issue(db, row):
    state = db.execute("""SELECT * FROM ob_review_trail WHERE issue_id=? AND grant_id=? AND owner=? AND case_id=?
                           ORDER BY seq DESC LIMIT 1""",
                       (row["id"], row["grant_id"], row["owner"], row["case_id"])).fetchone()
    if state is None:
        raise InvalidStateTransitionError("The review event is missing.")
    facts = event(state)["facts"]
    digest = facts.get("content_sha256")
    if digest is None and facts.get("determination"):
        digest = _digest(_encoded(facts["determination"]))
    if not digest or digest != _digest(row["content"]):
        raise InvalidStateTransitionError("The review finding does not match its signed history.")
    return json.loads(row["content"])


def issues(db, *, owner, case_id, grant_id=None):
    rows = db.execute("""SELECT * FROM ob_review_issues WHERE owner=? AND case_id=?
                         AND (? IS NULL OR grant_id=?) ORDER BY rowid DESC""",
                      (owner, case_id, grant_id, grant_id))
    return [_read_issue(db, row) for row in rows]


def issue(db, owner, case_id, request_id):
    row = db.execute("SELECT * FROM ob_review_issues WHERE id=? AND owner=? AND case_id=?",
                     (request_id, owner, case_id)).fetchone()
    if not row:
        raise PermissionGateError("Review request unavailable.")
    return _read_issue(db, row)


def prior(db, grant, data):
    row = db.execute("SELECT * FROM ob_review_issues WHERE grant_id=? AND event=?",
                     (grant["id"], _digest(data["event_id"]))).fetchone()
    if row:
        if row["fingerprint"] != _digest(_encoded(data)):
            raise PermissionGateError("Use a new event identifier for a different determination.")
        return _read_issue(db, row)
    return None


def add_issue(db, grant, item, data):
    if db.execute("SELECT COUNT(*) FROM ob_review_issues WHERE grant_id=?", (grant["id"],)).fetchone()[0] >= 40:
        raise ValueError("Determination limit reached for this invitation.")
    db.execute("INSERT INTO ob_review_issues VALUES(?,?,?,?,?,?,?,?,?)", (
        item["id"], grant["owner"], grant["case_id"], grant["id"], _digest(data["event_id"]),
        _digest(_encoded(data)), item["version"], item["status"], _encoded(item)))
    audit(db, grant, "determination", issue=item["id"], determination=item)


def save_issue(db, grant, item, topic, **fields):
    item["updated"] = utc_now()
    changed = db.execute("""UPDATE ob_review_issues SET content=?,status=?
                            WHERE owner=? AND case_id=? AND id=? AND grant_id=?""", (
        _encoded(item), item["status"], grant["owner"], grant["case_id"], item["id"], grant["id"]))
    if changed.rowcount != 1:
        raise PermissionGateError(DENIED)
    return audit(db, grant, topic, issue=item["id"], status=item["status"],
                 content_sha256=_digest(_encoded(item)), **fields)
