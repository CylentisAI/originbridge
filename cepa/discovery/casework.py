"""A private, line-bound research notebook. Never edits a signed shipment or changes authority."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
import json
import re

from cepa.discovery.contracts import LOCATIONS, MARKETS
from cepa.discovery.index import current
from cepa.discovery.search import Need, hs_code, run, POLICY
from cepa.ops_store import canonical, digest
from cepa.schedules import as_of_today, calendar_day

SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_supplier_research (
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE, owner TEXT NOT NULL,
    edition TEXT NOT NULL, checked TEXT NOT NULL, fingerprint TEXT NOT NULL, answer TEXT NOT NULL,
    PRIMARY KEY(case_id,owner)
);
CREATE INDEX IF NOT EXISTS ob_research_due ON ob_supplier_research(owner,checked,edition);
CREATE TABLE IF NOT EXISTS ob_supplier_choices (
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE, owner TEXT NOT NULL,
    line TEXT NOT NULL, lead TEXT NOT NULL, reviewed TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision in ('shortlist','exclude')),
    evidence TEXT NOT NULL, view_options TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY(case_id,owner,line,lead)
);
"""


def ensure_view_options(conn):
    # An earlier local notebook holds the evidence digest only. Existing
    # decisions without a filter retain their original whole-line scope.
    if "view_options" in {row[1] for row in conn.execute("PRAGMA table_info(ob_supplier_choices)")}:
        return
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if "view_options" not in {row[1] for row in conn.execute("PRAGMA table_info(ob_supplier_choices)")}:
            conn.execute("ALTER TABLE ob_supplier_choices ADD COLUMN view_options TEXT NOT NULL DEFAULT '{}'")


def choices(conn, owner, key):
    if not key:
        return {}
    results = {}
    for choice in conn.execute("SELECT line,lead,decision,reviewed,evidence,view_options FROM ob_supplier_choices "
                               "WHERE owner=? AND case_id=? ORDER BY lead", (owner, key)):
        results.setdefault(choice["line"], {})[choice["lead"]] = {
            "decision": choice["decision"], "reviewed": choice["reviewed"], "evidence": choice["evidence"],
            "view": json.loads(choice["view_options"])}
    return results


def _blocked(c):
    spec = c.get("_negotiation") or c.get("negotiation") or {}
    ids = set(c.get("excluded_suppliers", [])) | set(c.get("attempted_supplier_ids", []))
    ids.update((spec.get("terms") or {}).get("excluded") or [])
    for sid, peer in (spec.get("peers") or {}).items():
        if peer.get("stopped") or peer.get("state") in {
            "withdrawn", "refused", "identity", "unsafe", "optout", "delivery_failed", "delivery_unknown"
        }:
            ids.add(sid)
    return ids


def _activity(c, on):
    first = c.get("initial_verdict", {})
    if c.get("seal_hash") or c.get("has_pack") or c.get("state") in ("PACK_GENERATED", "CLOSED", "CANCELLED"):
        return "closed"
    if c.get("state") in {"QUOTE_RECEIVED", "AWAITING_FINAL_APPROVAL", "REVALIDATING"}:
        return "review"
    if c.get("state") == "ESCALATED" or c.get("_window_exhausted"):
        return "exhausted"
    if _blocked(c) or c.get("replan_count", 0):
        return "replan"
    if first.get("status") == "QUALIFIES":
        return "renewal"
    return "replacement"


def _working_lines(case):
    rows = (case.get("original_shipment") or case.get("shipment") or {}).get("bom_lines", [])
    return [r for r in rows if r.get("swappable") is True and not r.get("is_indirect_material")
            and r.get("packaging_role") != "transport"]


def permitted_lines(case):
    active = case.get("target_line_id")
    verdict = case.get("verdict") or {}
    questions = verdict.get("contradictions", []) or verdict.get("blocking_questions", []) or []
    blocked = {q.get("line_id") for q in questions if isinstance(q, dict)}
    return sorted(_working_lines(case), key=lambda r: (r["line_id"] not in blocked, r["line_id"] != active))


def _due(row, on):
    when = row.get("declaration_expiry_date")
    if not when:
        return False
    try:
        return calendar_day(when) <= on + timedelta(days=60)
    except (ValueError, OverflowError):
        return False


def _line_need(case, row, decisions):
    shipment = case.get("original_shipment") or case.get("shipment") or {}
    corridor = shipment.get("destination_corridor")
    names = (row["supplier_name"],) if row.get("supplier_name") else ()
    excluded = _blocked(case) | {
        sid for sid, action in decisions.get(row["line_id"], {}).items() if action["decision"] == "exclude"}
    hs = hs_code(row.get("hs_code", ""))
    return Need(row["description"], hs, corridor if corridor in MARKETS else "", line=row["line_id"],
                excluded=tuple(sorted(excluded)), exclude_names=names)


def for_line(case, line, decisions, *, location="", manufacturer_only=False):
    row = next((r for r in permitted_lines(case) if r["line_id"].casefold() == line.casefold()), None)
    if not row:
        raise ValueError("Choose a replaceable bill line. Locked, indirect and transport items stay untouched.")
    return replace(_line_need(case, row, decisions), location=location, manufacturer_only=manufacturer_only)


def _paused(conn, owner, key):
    item = conn.execute("SELECT paused FROM ob_runs WHERE owner=? AND case_id=?", (owner, key)).fetchone()
    return bool(item and item[0])


def _brief(item, need, *, book, on):
    try:
        observations = []
        result = run(need, book=book, on=on, limit=3, observe_matches=observations.extend)
    except ValueError:
        return {"line": item["line_id"], "state": "clarify", "count": 0, "holds": 0,
                "part_count": 0, "uncovered": 0, "stated": 0, "top": []}
    counts = result["counts_by_level"]
    return {"line": item["line_id"], "state": "unavailable" if not result["searched"] else "clarify" if result["clarify"] else (
                "found" if result["count"] else "no_match"),
            "_matches": observations, "count": result["count"], "holds": result["hold_count"],
            "part_count": len(result["parts"]),
            "uncovered": len(result["basket"]["uncovered"]), "stated": counts["stated"] + counts["corroborated"],
            "top": [{"id": firm["id"], "band": firm["band"], "country": firm["country"],
                     "parts": [m["part"] for m in firm["matches"] if not m["reason"]]}
                    for firm in result["leads"]]}


_SAFE_LINE = re.compile(r"(?i)(?:BOM|LINE)?[-_.]?[0-9]{1,6}")


def _difference(old, report):
    """Compare like for like. Case edits, re-planning and user exclusions reset this baseline."""
    if not old or old.get("_basis") != report["_basis"]:
        return None
    prior = {r["line"]: r for r in old["lines"]}
    changes = []
    for row in report["lines"]:
        last = prior.get(row["line"])
        if not last:
            continue
        # A replacement beyond the first page can leave the count and top
        # three unchanged. A notebook from before tracking has no full list.
        changed = any(row[k] != last[k] for k in ("state", "count", "stated", "top", "uncovered"))
        previous = dict(last.get("_matches", ()))
        current_matches = dict(row.get("_matches", ()))
        if "_matches" in last and "_matches" in row:
            changed = changed or previous != current_matches
        if changed:
            added = [key for key in current_matches if key not in previous] if "_matches" in last else []
            revised = [key for key, item in current_matches.items() if key in previous and item != previous[key]]
            missing = sum(key not in current_matches for key in previous) if "_matches" in row else 0
            changes.append((last, row, added, revised, missing))
    if not changes:
        return old.get("change")
    last, now, added, revised, missing = changes[0]
    line = now["line"] if _SAFE_LINE.fullmatch(now["line"]) else ""
    label = f"{line} · " if line else ""
    first, second = last["count"], now["count"]
    then, current_count = last["stated"], now["stated"]
    if first != second:
        en = f"Lead count changed from {first} to {second}."
        ar = f"تغيّر عدد المرشحين من {first} إلى {second}."
    elif then != current_count:
        en = f"Listings with every requested detail changed from {then} to {current_count}."
        ar = f"تغيّر عدد القوائم التي تذكر كل التفاصيل المطلوبة من {then} إلى {current_count}."
    else:
        en, ar = "The supplier results changed.", "تغيّرت نتائج المورّدين."
    if first != second and then != current_count:
        en += f" Listings with every detail changed from {then} to {current_count}."
        ar += f" تغيّر عدد القوائم المكتملة من {then} إلى {current_count}."
    if added and missing:
        en += f" New in the results · {len(added)}. No longer matched · {missing}."
        ar += f" نتائج جديدة · {len(added)}. لم تعد مطابقة · {missing}."
    if len(changes) > 1:
        en += f" The change affects {len(changes)} shipment lines."
        ar += f" عدد البنود المتأثرة في الشحنة {len(changes)}."
    return {"line": line, "checked": report["checked"], "en": label + en, "ar": label + ar,
            "_highlight": (added or revised or [None])[0] if line else None, "added": len(added),
            "revised": len(revised), "removed": missing,
            "id": digest([report["edition"], report["checked"], changes])[:20]}


def _store(conn, owner, key, on, edition="", fingerprint="", report=None):
    # An empty edition is a private date checkpoint only. It distinguishes a
    # case with nothing due today from a pre-upgrade case never examined.
    conn.execute("""INSERT INTO ob_supplier_research(case_id, owner, edition, checked, fingerprint, answer)
        VALUES (?,?,?,?,?,?) ON CONFLICT(case_id,owner) DO UPDATE SET
        edition=excluded.edition,checked=excluded.checked,fingerprint=excluded.fingerprint,answer=excluded.answer""",
                 (key, owner, edition, on.isoformat(), fingerprint, canonical(report or {})))


def reconsider(conn, owner, case, *, on=None, book=None):
    """Fires inside a case transaction. Pure local matching and no HTTP inside the lock."""
    key = case["case_id"]
    on = on or as_of_today()
    activity = _activity(case, on)
    if _paused(conn, owner, key):
        return
    lines = [r for r in permitted_lines(case) if activity not in {"closed", "review"}
             and (activity != "renewal" or _due(r, on))]
    before = conn.execute("SELECT fingerprint,answer FROM ob_supplier_research WHERE owner=? AND case_id=?",
                          (owner, key)).fetchone()
    if not lines:
        if case.get("state") in {"CANCELLED", "PACK_GENERATED", "CLOSED"}:
            if before:
                conn.execute("DELETE FROM ob_supplier_research WHERE owner=? AND case_id=?", (owner, key))
        else:
            _store(conn, owner, key, on)
        return
    decisions = choices(conn, owner, key)
    book = book or current()
    lot = case.get("original_shipment") or case.get("shipment") or {}
    limits = (case.get("deliver_by"), case.get("max_extra_aed"),
              (case.get("_negotiation") or {}).get("terms_hash"))
    subject = digest([POLICY, activity, lines, lot.get("destination_corridor"), limits,
                      sorted(_blocked(case)), decisions])
    fp = digest([subject, book.version, on.isoformat()])
    if before and fp == before[0]:
        return
    from cepa.discovery.refresh import instruct
    instruct()
    results = []
    for item in lines:
        try:
            need = _line_need(case, item, decisions)
        except (TypeError, ValueError):
            results.append({"line": item["line_id"], "state": "clarify", "count": 0, "holds": 0,
                            "part_count": 0, "uncovered": 0, "stated": 0, "top": []})
            continue
        results.append(_brief(item, need, book=book, on=on))
    available = [k for k, v in book.at(on).items() if v["current_product"]]
    report = {"_basis": subject, "reason": activity, "checked": on.isoformat(), "edition": book.version,
              "searched": len(available), "markets": len({LOCATIONS[k] for k in available if k != "AE"}),
              "scope_size": len(book.coverage), "market_scope": len(MARKETS), "lines": results,
              "exercise": lot.get("sourcing_mode") == "exercise", "contacted": False,
              "partial_sources": bool(book.problems or len(available) < len(book.coverage) or book.refresh.get("failed"))}
    if change := _difference(json.loads(before[1]) if before else None, report):
        report["change"] = change
    _store(conn, owner, key, on, book.version, fp, report)


def project(conn, owner, case):
    """Projection for this exporter only. No raw BOM, commercial terms, public text or routes."""
    if not owner or not case or case.get("seal_hash"):
        return {}
    key = case["case_id"]
    row = conn.execute("SELECT answer FROM ob_supplier_research WHERE owner=? AND case_id=? AND edition<>''",
                       (owner, key)).fetchone()
    if not row or _paused(conn, owner, key):
        return {}
    result = json.loads(row[0])
    result.pop("_basis", None)
    book = current()
    if result["edition"] != book.version or result["checked"] != as_of_today().isoformat():
        return {"status": "recheck", "lines": [], "contacted": False}
    # Only reference a current public firm on its actual line. Strip the
    # private comparison set and resolve its present rank after any reorder.
    change = result.get("change") or {}
    highlight = change.pop("_highlight", None)
    for row in result["lines"]:
        matches = dict(row.pop("_matches", ()))
        if change.get("line") != row["line"] or highlight not in matches or highlight not in book.firms:
            continue
        firm = book.firms[highlight]
        name = firm.name[:85] + " · " + firm.country
        change["candidate"] = {"id": highlight, "name": name, "offset": list(matches).index(highlight)}
        change["en"] += (" New match to check · " if change["added"] else " Evidence changed · ") + name + "."
        change["ar"] += (" مرشّح جديد للمراجعة · " if change["added"] else " تغيّرت الأدلة · ") + name + "."
    return result


def transient_due(conn, limit):
    """Find active notebooks whose owner has never had to open the desk.

    A standalone WhatsApp or API case has no operations session. Recheck
    only its supplier evidence. Never open a room, opt in to other services,
    extend retention or consume a pending case event to do so.
    """
    from cepa.case_store import _expiry
    if limit <= 0 or not conn.execute("SELECT 1 FROM ob_cases LIMIT 1").fetchone():
        return []
    return conn.execute("""SELECT DISTINCT c.owner FROM ob_cases c
        LEFT JOIN ob_supplier_research s ON c.id=s.case_id AND c.owner=s.owner
        LEFT JOIN ob_runs r ON r.case_id=c.id AND r.owner=c.owner
        LEFT JOIN ob_workspace w ON w.owner=c.owner AND w.expires>unixepoch()
        WHERE w.owner IS NULL AND c.created>=? AND c.stage NOT IN ('PACK_GENERATED','CANCELLED','CLOSED')
        AND COALESCE(r.paused,0)=0 AND (s.case_id IS NULL OR s.checked!=? OR (s.edition<>'' AND s.edition!=?))
        ORDER BY c.owner LIMIT ?""", (_expiry(), as_of_today().isoformat(), current().version, limit)).fetchall()


def watch(conn, owner, day):
    """Refresh after an edition/date change, including pre-upgrade cases with no notebook."""
    from cepa.case_store import _fetch
    book = current()
    keys = conn.execute("""SELECT a.id FROM ob_cases a LEFT JOIN ob_supplier_research s
        ON s.case_id=a.id AND s.owner=a.owner
        WHERE a.owner=? AND a.stage NOT IN ('PACK_GENERATED','CANCELLED','CLOSED')
        AND (s.case_id IS NULL OR s.checked!=? OR (s.edition<>'' AND s.edition!=?)) ORDER BY a.updated DESC""",
        (owner, day.isoformat(), book.version)).fetchall()
    for row in keys:
        try:
            case = _fetch(conn, row["id"], owner)
        except KeyError:
            continue
        reconsider(conn, owner, case, book=book, on=day)


def notice(report, *, ar=False):
    if not report or not report.get("lines"):
        return ""
    first = report["lines"][0]
    name = first["line"]
    if not _SAFE_LINE.fullmatch(name):
        name = ""
    if first["state"] == "unavailable":
        return "تعذر فحص سجلات الموردين حالياً." if ar else "Public supplier records are unavailable."
    if first["state"] == "clarify":
        return "أحتاج إلى وصف أدق للمكوّن." if ar else "I need a clearer component description for sourcing."
    note = ((" بعض المصادر غير متاحة." if ar else " Some sources are unavailable.")
            if report.get("partial_sources") else "")
    total, listed = first["count"], first["stated"]
    if ar:
        fit = (f"يذكر {listed} من أصل {total} جميع التفاصيل المطلوبة." if listed else
               f"لدي {total} مرشحاً، ولا يذكر أي منهم جميع التفاصيل." if total else "لم أجد دليلاً كافياً على مطابقة المكوّن.")
        return (f"بحثت في {report['searched']} دولة عن {name or 'المكوّن'}. {fit} لم أرسل أي استفسار جديد.{note} "
                f"اكتب «ابحث عن موردين{(' ' + name) if name else ''}».")
    fit = (f"{listed} of {total} leads {'lists' if listed == 1 else 'list'} all requested details." if listed else
           f"{total} {'lead' if total == 1 else 'leads'}, none listing every detail." if total else
           "No supported match in these sources.")
    return (f"I checked {report['searched']} countries for {name or 'the component'}. {fit} "
            f"No new outreach.{note} Reply “Find suppliers{(' for ' + name) if name else ''}”.")
