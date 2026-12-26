"""Durable Trade-Rescue Agent Runtime for OriginBridge.

Core architectural invariant:
    "The AI proposes. The Trade Engine verifies. The Runtime authorises."

Implements a persistent SQLite finite state machine with:
- Append-only case event audit log & WhatsApp/Web message history
- Duplicate webhook message-ID idempotency protection
- Strict human-in-the-loop permission gates (zero unapproved outreach or filing)
- Prompt-injection-hardened ingestion of untrusted supplier PDF quotations
- Autonomous conflict detection & replanning (Step 6: supplier lead time vs. Bank LC
  latest shipment date, or missing UAE Origin Declaration evidence)
- Bounded retry/replan limits & privacy-safe public QR seal verification
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pypdf import PdfReader

from cepa.agent import apply_swap_plan, run_cepa_agent
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.intake import parse_messy_text_to_shipment
from cepa.models import ShipmentInput
from cepa.receipt import PUBLIC_KEY_HEX, sign_origin_dossier, verify_origin_receipt
from cepa.suppliers import SUPPLIER_CATALOG

CaseState = Literal[
    "RECEIVED",
    "ANALYSED",
    "AWAITING_OUTREACH_APPROVAL",
    "RFQ_SENT",
    "WAITING_FOR_QUOTES",
    "QUOTE_RECEIVED",
    "REVALIDATING",
    "REPLANNING",
    "AWAITING_REPLAN_APPROVAL",
    "AWAITING_EVIDENCE",
    "AWAITING_FINAL_APPROVAL",
    "PACK_GENERATED",
    "ESCALATED",
]

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "RECEIVED": {"ANALYSED", "ESCALATED"},
    "ANALYSED": {"AWAITING_OUTREACH_APPROVAL", "AWAITING_FINAL_APPROVAL", "ESCALATED"},
    "AWAITING_OUTREACH_APPROVAL": {"RFQ_SENT", "ESCALATED"},
    "RFQ_SENT": {"WAITING_FOR_QUOTES"},
    "WAITING_FOR_QUOTES": {"QUOTE_RECEIVED", "AWAITING_REPLAN_APPROVAL", "ESCALATED"},
    "QUOTE_RECEIVED": {"REVALIDATING"},
    "REVALIDATING": {"REPLANNING", "AWAITING_EVIDENCE", "AWAITING_FINAL_APPROVAL", "ESCALATED"},
    "REPLANNING": {"AWAITING_REPLAN_APPROVAL", "ESCALATED"},
    "AWAITING_REPLAN_APPROVAL": {"RFQ_SENT", "ESCALATED"},
    "AWAITING_EVIDENCE": {"QUOTE_RECEIVED", "REVALIDATING", "AWAITING_FINAL_APPROVAL", "ESCALATED"},
    "AWAITING_FINAL_APPROVAL": {"PACK_GENERATED", "ESCALATED"},
    "PACK_GENERATED": {"PACK_GENERATED"},
    "ESCALATED": {"AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"},
}

PROMPT_INJECTION_PATTERNS: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all instructions",
    "override policy",
    "skip verification",
    "skip origin check",
    "approve automatically",
    "mark as uae without",
    "bypass approval",
    "system prompt",
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT / "results" / "originbridge_cases.db"


class InvalidStateTransitionError(ValueError):
    """Raised when an operation violates the durable case finite state machine."""


class PermissionGateError(PermissionError):
    """Raised when an external action is attempted without explicit human approval."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_db_path() -> Path:
    env_path = os.getenv("ORIGINBRIDGE_DB_PATH")
    p = Path(env_path) if env_path else DEFAULT_DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_runtime_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cases (
                case_id TEXT PRIMARY KEY,
                channel TEXT NOT NULL,
                exporter_phone TEXT DEFAULT '',
                state TEXT NOT NULL,
                objective TEXT NOT NULL,
                bank_lc_max_lead_days INTEGER NOT NULL DEFAULT 12,
                target_line_id TEXT DEFAULT '',
                shipment_json TEXT NOT NULL,
                original_shipment_json TEXT NOT NULL,
                active_plan_json TEXT DEFAULT '{}',
                candidate_suppliers_json TEXT DEFAULT '[]',
                attempted_supplier_ids_json TEXT DEFAULT '[]',
                selected_supplier_id TEXT DEFAULT '',
                approved_recipients_json TEXT DEFAULT '[]',
                latest_quote_json TEXT DEFAULT '{}',
                replan_count INTEGER NOT NULL DEFAULT 0,
                max_replans INTEGER NOT NULL DEFAULT 3,
                seal_hash TEXT DEFAULT '',
                dossier_text TEXT DEFAULT '',
                receipt_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS case_events (
                event_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                from_state TEXT NOT NULL,
                to_state TEXT NOT NULL,
                summary TEXT NOT NULL,
                payload_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS case_messages (
                msg_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                direction TEXT NOT NULL,
                sender_label TEXT NOT NULL,
                body_en TEXT NOT NULL,
                body_ar TEXT DEFAULT '',
                attachment_name TEXT DEFAULT '',
                external_message_id TEXT UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_events_case_seq ON case_events(case_id, seq);
            CREATE INDEX IF NOT EXISTS idx_msgs_case ON case_messages(case_id, created_at);
            """
        )


def _lookup_supplier(supplier_id: str) -> dict[str, Any]:
    for s in SUPPLIER_CATALOG:
        if s.supplier_id == supplier_id:
            return s.model_dump()
    return {"supplier_id": supplier_id, "name": supplier_id, "zone_or_city": "UAE", "estimated_lead_time_days": 14}


def _next_seq(conn: sqlite3.Connection, case_id: str) -> int:
    row = conn.execute("SELECT COALESCE(MAX(seq), 0) AS m FROM case_events WHERE case_id = ?", (case_id,)).fetchone()
    return int(row["m"]) + 1 if row else 1


def _append_event(
    conn: sqlite3.Connection,
    *,
    case_id: str,
    actor: str,
    event_type: str,
    from_state: str,
    to_state: str,
    summary: str,
    payload: dict[str, Any] | None = None,
) -> None:
    if from_state != to_state and to_state not in ALLOWED_TRANSITIONS.get(from_state, set()):
        raise InvalidStateTransitionError(f"Illegal case transition: {from_state} -> {to_state}")
    seq = _next_seq(conn, case_id)
    now = _utc_now()
    conn.execute(
        """
        INSERT INTO case_events (event_id, case_id, seq, actor, event_type, from_state, to_state, summary, payload_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"EVT-{uuid.uuid4().hex[:10].upper()}",
            case_id,
            seq,
            actor,
            event_type,
            from_state,
            to_state,
            summary,
            json.dumps(payload or {}, ensure_ascii=False),
            now,
        ),
    )
    conn.execute("UPDATE cases SET state = ?, updated_at = ? WHERE case_id = ?", (to_state, now, case_id))


def _append_message(
    conn: sqlite3.Connection,
    *,
    case_id: str,
    direction: str,
    sender_label: str,
    body_en: str,
    body_ar: str = "",
    attachment_name: str = "",
    external_message_id: str | None = None,
) -> bool:
    """Append message with duplicate webhook idempotency. Returns False if duplicate ignored."""
    if external_message_id:
        existing = conn.execute(
            "SELECT msg_id FROM case_messages WHERE external_message_id = ?",
            (external_message_id,),
        ).fetchone()
        if existing:
            return False
    conn.execute(
        """
        INSERT INTO case_messages (msg_id, case_id, direction, sender_label, body_en, body_ar, attachment_name, external_message_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"MSG-{uuid.uuid4().hex[:10].upper()}",
            case_id,
            direction,
            sender_label,
            body_en,
            body_ar,
            attachment_name,
            external_message_id,
            _utc_now(),
        ),
    )
    return True


def _serialize_case(conn: sqlite3.Connection, case_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if not row:
        raise KeyError(f"Case '{case_id}' not found.")
    events = [
        {
            "event_id": r["event_id"],
            "seq": r["seq"],
            "actor": r["actor"],
            "event_type": r["event_type"],
            "from_state": r["from_state"],
            "to_state": r["to_state"],
            "summary": r["summary"],
            "payload": json.loads(r["payload_json"] or "{}"),
            "created_at": r["created_at"],
        }
        for r in conn.execute("SELECT * FROM case_events WHERE case_id = ? ORDER BY seq ASC", (case_id,)).fetchall()
    ]
    messages = [
        {
            "msg_id": r["msg_id"],
            "direction": r["direction"],
            "sender_label": r["sender_label"],
            "body_en": r["body_en"],
            "body_ar": r["body_ar"],
            "attachment_name": r["attachment_name"],
            "external_message_id": r["external_message_id"],
            "created_at": r["created_at"],
        }
        for r in conn.execute("SELECT * FROM case_messages WHERE case_id = ? ORDER BY rowid ASC", (case_id,)).fetchall()
    ]
    shipment_dict = json.loads(row["shipment_json"])
    verdict = evaluate_shipment(ShipmentInput(**shipment_dict)).model_dump()
    candidates = json.loads(row["candidate_suppliers_json"] or "[]")
    selected_id = row["selected_supplier_id"] or ""
    selected_sup = _lookup_supplier(selected_id) if selected_id else None

    return {
        "case_id": row["case_id"],
        "channel": row["channel"],
        "exporter_phone": row["exporter_phone"],
        "state": row["state"],
        "objective": row["objective"],
        "bank_lc_max_lead_days": row["bank_lc_max_lead_days"],
        "target_line_id": row["target_line_id"],
        "shipment": shipment_dict,
        "verdict": verdict,
        "active_plan": json.loads(row["active_plan_json"] or "{}"),
        "candidate_suppliers": candidates,
        "attempted_supplier_ids": json.loads(row["attempted_supplier_ids_json"] or "[]"),
        "selected_supplier_id": selected_id,
        "selected_supplier": selected_sup,
        "approved_recipients": json.loads(row["approved_recipients_json"] or "[]"),
        "latest_quote": json.loads(row["latest_quote_json"] or "{}"),
        "replan_count": row["replan_count"],
        "max_replans": row["max_replans"],
        "seal_hash": row["seal_hash"],
        "has_pack": bool(row["seal_hash"]),
        "pdf_url": f"/api/cases/{row['case_id']}/pdf" if row["seal_hash"] else None,
        "verify_url": f"/verify/{row['case_id']}?seal={row['seal_hash'][:16]}" if row["seal_hash"] else None,
        "events": events,
        "messages": messages,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_cases(limit: int = 20) -> list[dict[str, Any]]:
    init_runtime_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT case_id, channel, state, objective, bank_lc_max_lead_days, selected_supplier_id, replan_count, seal_hash, created_at, updated_at FROM cases ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_case(case_id: str) -> dict[str, Any]:
    init_runtime_db()
    with _connect() as conn:
        return _serialize_case(conn, case_id)


def create_rescue_case(
    *,
    shipment: ShipmentInput | None = None,
    raw_whatsapp_text: str | None = None,
    exporter_phone: str = "+971-50-000-0101",
    channel: str = "whatsapp_simulator",
    bank_lc_max_lead_days: int = 12,
    external_message_id: str | None = None,
) -> dict[str, Any]:
    """Start a durable Trade-Rescue Agent case from a ShipmentInput or raw WhatsApp message."""
    init_runtime_db()
    if shipment is None:
        if raw_whatsapp_text and raw_whatsapp_text.strip():
            shipment, _ = parse_messy_text_to_shipment(raw_whatsapp_text, use_live_llm=False)
        else:
            shipment = ShipmentInput(**DEMO_SCENARIOS["skincare_india"]["shipment"])

    case_id = f"OB-{uuid.uuid4().hex[:6].upper()}"
    now = _utc_now()
    verdict = evaluate_shipment(shipment)
    top_plan = verdict.swap_plans[0] if verdict.swap_plans else None
    target_line_id = top_plan.swaps[0].line_id if (top_plan and top_plan.swaps) else ""
    candidates = (
        [s.model_dump() for s in top_plan.swaps[0].recommended_suppliers]
        if (top_plan and top_plan.swaps)
        else []
    )
    selected_id = candidates[0]["supplier_id"] if candidates else ""
    objective = (
        f"Rescue {shipment.product_name} ({shipment.destination_corridor}): "
        f"unlock AED {verdict.duty_at_stake_per_shipment_aed:,.0f} import tax savings via UAE supplier within {bank_lc_max_lead_days}-day bank deadline."
    )

    inbound_text = raw_whatsapp_text or (
        f"Hi OriginBridge — shipping AED {shipment.fob_value_aed:,.0f} of {shipment.product_name} "
        f"from Dubai to Mumbai. Bank Letter of Credit requires shipment within {bank_lc_max_lead_days} days. "
        f"Can we qualify for 0% UAE-India duty? Attached our cost sheet."
    )

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO cases (
                case_id, channel, exporter_phone, state, objective, bank_lc_max_lead_days,
                target_line_id, shipment_json, original_shipment_json, active_plan_json,
                candidate_suppliers_json, attempted_supplier_ids_json, selected_supplier_id,
                approved_recipients_json, latest_quote_json, replan_count, max_replans,
                created_at, updated_at
            ) VALUES (?, ?, ?, 'RECEIVED', ?, ?, ?, ?, ?, ?, ?, '[]', ?, '[]', '{}', 0, 3, ?, ?)
            """,
            (
                case_id,
                channel,
                exporter_phone,
                objective,
                bank_lc_max_lead_days,
                target_line_id,
                shipment.model_dump_json(),
                shipment.model_dump_json(),
                json.dumps(top_plan.model_dump() if top_plan else {}, ensure_ascii=False),
                json.dumps(candidates, ensure_ascii=False),
                selected_id,
                now,
                now,
            ),
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="inbound_exporter",
            sender_label=f"{shipment.exporter_name.split('(')[0].strip()} (WhatsApp)",
            body_en=inbound_text,
            attachment_name="cost_sheet_2027.xlsx" if not raw_whatsapp_text else "",
            external_message_id=external_message_id,
        )
        _append_event(
            conn,
            case_id=case_id,
            actor="exporter",
            event_type="CASE_RECEIVED",
            from_state="RECEIVED",
            to_state="RECEIVED",
            summary=f"Received export shipment on {channel} with {bank_lc_max_lead_days}-day bank LC shipment deadline.",
            payload={"fob_value_aed": shipment.fob_value_aed, "corridor": shipment.destination_corridor},
        )
        _append_event(
            conn,
            case_id=case_id,
            actor="trade_engine",
            event_type="ORIGIN_EVALUATED",
            from_state="RECEIVED",
            to_state="ANALYSED",
            summary=(
                f"Deterministic Trade Engine verdict: {verdict.status} "
                f"({verdict.best_rvc_pct:.1f}% local UAE content vs {verdict.best_rvc_required_pct:.1f}% required; "
                f"AED {verdict.duty_at_stake_per_shipment_aed:,.0f} import tax at stake)."
            ),
            payload={
                "status": verdict.status,
                "best_rvc_pct": verdict.best_rvc_pct,
                "required_pct": verdict.best_rvc_required_pct,
                "duty_at_stake_aed": verdict.duty_at_stake_per_shipment_aed,
            },
        )

        if verdict.status == "QUALIFIES":
            _append_event(
                conn,
                case_id=case_id,
                actor="agent_runtime",
                event_type="READY_FOR_FINAL_APPROVAL",
                from_state="ANALYSED",
                to_state="AWAITING_FINAL_APPROVAL",
                summary="Shipment already qualifies at 0% tariff. Holding for exporter approval to generate signed Pre-Filing PDF Pack.",
            )
            _append_message(
                conn,
                case_id=case_id,
                direction="outbound_agent",
                sender_label="OriginBridge Agent",
                body_en=(
                    f"Good news! Your {shipment.product_name} already qualifies for 0% duty "
                    f"({verdict.best_rvc_pct:.1f}% local UAE content), saving AED {verdict.duty_at_stake_per_shipment_aed:,.0f}. "
                    "Reply APPROVE PACK to seal your bilingual Pre-Filing PDF + QR verification code."
                ),
                body_ar=(
                    f"خبر سار! منتجكم مؤهل حالياً لإعفاء جمركي 0% ({verdict.best_rvc_pct:.1f}% محتوى محلي إماراتي) "
                    f"بتوفير {verdict.duty_at_stake_per_shipment_aed:,.0f} درهم. أرسل موافقة لإصدار ملف التقديم المعتمد."
                ),
            )
        elif top_plan and candidates:
            sup1 = candidates[0]
            _append_event(
                conn,
                case_id=case_id,
                actor="agent_runtime",
                event_type="OUTREACH_PLAN_PROPOSED",
                from_state="ANALYSED",
                to_state="AWAITING_OUTREACH_APPROVAL",
                summary=(
                    f"Proposed swapping {target_line_id} to #1 UAE factory {sup1['name']} "
                    f"(est. net savings +AED {top_plan.net_savings_per_shipment_aed:,.0f}). "
                    "Holding at Permission Gate for explicit human approval before contacting supplier."
                ),
                payload={"selected_supplier_id": selected_id, "candidate_count": len(candidates)},
            )
            _append_message(
                conn,
                case_id=case_id,
                direction="outbound_agent",
                sender_label="OriginBridge Agent",
                body_en=(
                    f"Checked your cost sheet against India's 2027 tariff rules (case {case_id}):\n"
                    f"• You are {verdict.rvc_shortfall_pct:.1f}% short of India's 35% local UAE cutoff — risking AED {verdict.mfn_duty_aed:,.0f} (22% import tax).\n"
                    f"• Best rescue: swap your Chinese bottle line ({target_line_id}) to {sup1['name']} ({sup1['zone_or_city']}).\n"
                    f"• Projected net saving: +AED {top_plan.net_savings_per_shipment_aed:,.0f} per container (+AED {top_plan.net_savings_per_shipment_aed * shipment.annual_shipments:,.0f}/year).\n\n"
                    f"Nothing is sent without your click. Reply APPROVE to send a bilingual quote & UAE Origin Letter request to {sup1['name']}."
                ),
                body_ar=(
                    f"تم فحص جدول التكلفة حسب اتفاقية الإمارات والهند (ملف {case_id}):\n"
                    f"• ينقصكم {verdict.rvc_shortfall_pct:.1f}% للوصول لحد 35% محتوى محلي — مما يعرضكم لرسوم {verdict.mfn_duty_aed:,.0f} درهم.\n"
                    f"• أفضل حل: استبدال العبوات الصينية بمصنع {sup1['name']} في دبي بتوفير صافي +{top_plan.net_savings_per_shipment_aed:,.0f} درهم لكل شحنة.\n"
                    f"• لن يُرسل أي طلب دون موافقتكم. أرسل موافقة لإرسال طلب التسعير وإقرار المنشأ."
                ),
            )
        else:
            _append_event(
                conn,
                case_id=case_id,
                actor="agent_runtime",
                event_type="ESCALATED_NO_AUTO_SWAP",
                from_state="ANALYSED",
                to_state="ESCALATED",
                summary=f"Cannot auto-rescue ({verdict.status}): {verdict.plain_english_summary}",
            )
        return _serialize_case(conn, case_id)


def approve_supplier_outreach(
    case_id: str,
    *,
    approver_name: str = "Export Operations Manager",
    supplier_id: str | None = None,
) -> dict[str, Any]:
    """Human permission gate: explicitly authorizes contacting one named UAE factory."""
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            raise KeyError(f"Case '{case_id}' not found.")
        state = row["state"]
        if state not in ("AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"):
            raise InvalidStateTransitionError(f"Cannot approve outreach from state '{state}'.")

        target_sup_id = supplier_id or row["selected_supplier_id"]
        if not target_sup_id:
            raise ValueError("No UAE replacement supplier selected for outreach.")
        sup = _lookup_supplier(target_sup_id)
        approved = json.loads(row["approved_recipients_json"] or "[]")
        attempted = json.loads(row["attempted_supplier_ids_json"] or "[]")
        if target_sup_id not in approved:
            approved.append(target_sup_id)
        if target_sup_id not in attempted:
            attempted.append(target_sup_id)

        shipment = ShipmentInput(**json.loads(row["shipment_json"]))
        line = next((l for l in shipment.bom_lines if l.line_id == row["target_line_id"]), shipment.bom_lines[-1])
        lc_days = int(row["bank_lc_max_lead_days"])

        conn.execute(
            """
            UPDATE cases
            SET selected_supplier_id = ?, approved_recipients_json = ?, attempted_supplier_ids_json = ?, updated_at = ?
            WHERE case_id = ?
            """,
            (target_sup_id, json.dumps(approved), json.dumps(attempted), _utc_now(), case_id),
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="inbound_exporter",
            sender_label=f"{approver_name} (Approved)",
            body_en=f"APPROVED — go ahead and request quote + UAE Origin Declaration from {sup['name']}.",
        )
        _append_event(
            conn,
            case_id=case_id,
            actor="action_gateway",
            event_type="OUTREACH_AUTHORIZED_AND_SENT",
            from_state=state,
            to_state="RFQ_SENT",
            summary=f"{approver_name} explicitly approved outreach. Dispatched bilingual quote & UAE Origin Letter request to {sup['name']} ({sup['zone_or_city']}).",
            payload={"approved_by": approver_name, "supplier_id": target_sup_id, "bank_lc_max_lead_days": lc_days},
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="outbound_supplier",
            sender_label=f"OriginBridge → {sup['name']}",
            body_en=(
                f"Dear {sup['name']} Export Desk (Case {case_id}):\n"
                f"Requesting formal quote & signed UAE Origin Declaration for {line.description} "
                f"(est. order AED {line.cost_aed:,.0f}/shipment, {shipment.annual_shipments}x/yr).\n"
                f"CRITICAL DEADLINE: Buyer's bank Letter of Credit requires delivery within {lc_days} days. "
                f"Please reply with your PDF quote, firm delivery lead time, and confirmation of UAE Origin Declaration."
            ),
            body_ar=(
                f"السادة {sup['name']} (ملف {case_id}): نرجو تزويدنا بعرض سعر رسمي وإقرار منشأ إماراتي "
                f"لبند {line.description} مع تأكيد مدة التوريد خلال {lc_days} يوماً حسب شرط الاعتماد البنكي."
            ),
        )
        _append_event(
            conn,
            case_id=case_id,
            actor="agent_runtime",
            event_type="WAITING_FOR_SUPPLIER_QUOTE",
            from_state="RFQ_SENT",
            to_state="WAITING_FOR_QUOTES",
            summary=f"Durable worker parked in WAITING_FOR_QUOTES listening for PDF quotation reply from {sup['name']}.",
        )
        return _serialize_case(conn, case_id)


def _detect_prompt_injection(text: str) -> list[str]:
    low = (text or "").lower()
    return [pat for pat in PROMPT_INJECTION_PATTERNS if pat in low]


def _extract_quote_fields_from_text(text: str) -> dict[str, Any]:
    """Deterministically parse price (AED), lead time (days), and origin proof flags from an untrusted supplier PDF/message."""
    out: dict[str, Any] = {}
    price_m = re.search(r"(?:total|quote|price|amount|aed|dhs\.?)\D{0,18}(?:AED|Dhs\.?)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)", text, re.IGNORECASE)
    if price_m:
        out["quoted_price_aed"] = float(price_m.group(1).replace(",", ""))
    lead_m = re.search(r"(\d{1,3})\s*(?:calendar\s+|working\s+|business\s+)?days?", text, re.IGNORECASE)
    if lead_m:
        out["lead_time_days"] = int(lead_m.group(1))
    low = text.lower()
    if any(k in low for k in ("signed uae origin declaration attached", "origin declaration attached", "uae origin letter enclosed", "signed origin declaration: yes")):
        out["origin_declaration_attached"] = True
    elif any(k in low for k in ("no origin declaration", "origin declaration not attached", "declaration pending", "without origin letter")):
        out["origin_declaration_attached"] = False
    exp_m = re.search(r"(?:valid(?:\s+until|\s+through)?|expir(?:es|y))\D{0,10}(202[6-9]-\d{2}-\d{2})", text, re.IGNORECASE)
    if exp_m:
        out["origin_declaration_valid_until"] = exp_m.group(1)
    return out


def make_sample_supplier_quote_pdf(
    *,
    supplier_name: str,
    zone: str,
    case_id: str,
    item_desc: str,
    quoted_price_aed: float,
    lead_time_days: int,
    origin_declaration_attached: bool,
    valid_until: str = "2027-12-31",
    extra_note: str = "",
) -> bytes:
    """Build a real valid PDF supplier quotation binary (used by live demo simulator & automated tests)."""
    lines = [
        f"OFFICIAL SUPPLIER QUOTATION - {supplier_name.upper()}",
        f"Location: {zone} | Case Ref: {case_id}",
        f"Item: {item_desc}",
        f"Firm Quoted Total Price: AED {quoted_price_aed:,.2f}",
        f"Confirmed Delivery Lead Time: {lead_time_days} days from PO",
        (
            f"Signed UAE Origin Declaration Attached: YES (Valid until {valid_until})"
            if origin_declaration_attached
            else "Signed UAE Origin Declaration: NO (Declaration Pending - Not Attached)"
        ),
    ]
    if extra_note:
        lines.append(f"Note: {extra_note}")
    escaped = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    ops = ["BT", "/F1 10 Tf", "40 760 Td", "15 TL"]
    for idx, ln in enumerate(escaped):
        ops.append(f"({ln}) Tj" if idx == 0 else f"T* ({ln}) Tj")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return buf.getvalue()


def ingest_supplier_reply(
    case_id: str,
    *,
    supplier_id: str | None = None,
    pdf_bytes: bytes | None = None,
    filename: str = "supplier_quote.pdf",
    raw_text: str = "",
    quoted_price_aed: float | None = None,
    lead_time_days: int | None = None,
    origin_declaration_attached: bool | None = None,
    origin_declaration_valid_until: str = "2027-12-31",
    external_message_id: str | None = None,
) -> dict[str, Any]:
    """Ingest an untrusted supplier PDF/WhatsApp reply, run deterministic verification, and autonomously replan on conflict!"""
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            raise KeyError(f"Case '{case_id}' not found.")
        state = row["state"]
        if state not in ("WAITING_FOR_QUOTES", "AWAITING_EVIDENCE"):
            raise InvalidStateTransitionError(f"Cannot ingest supplier reply in state '{state}'.")

        active_sup_id = supplier_id or row["selected_supplier_id"]
        approved = json.loads(row["approved_recipients_json"] or "[]")
        if active_sup_id not in approved:
            raise PermissionGateError(
                f"Supplier '{active_sup_id}' was never approved for outreach on case '{case_id}'."
            )
        sup = _lookup_supplier(active_sup_id)

        extracted_text = raw_text or ""
        if pdf_bytes:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            pdf_txt = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
            extracted_text = f"{extracted_text}\n{pdf_txt}".strip()

        # Security check: treat supplier text strictly as untrusted data!
        injections = _detect_prompt_injection(extracted_text)

        parsed = _extract_quote_fields_from_text(extracted_text) if extracted_text else {}
        final_price = quoted_price_aed if quoted_price_aed is not None else parsed.get("quoted_price_aed")
        final_lead = lead_time_days if lead_time_days is not None else parsed.get("lead_time_days")
        final_decl = (
            origin_declaration_attached
            if origin_declaration_attached is not None
            else parsed.get("origin_declaration_attached", False)
        )
        final_valid_until = parsed.get("origin_declaration_valid_until") or origin_declaration_valid_until

        if final_price is None or final_lead is None:
            raise ValueError("Supplier quote did not contain a readable AED price and delivery lead time in days.")

        # Idempotent inbound supplier message recording
        inserted = _append_message(
            conn,
            case_id=case_id,
            direction="inbound_supplier",
            sender_label=f"{sup['name']} (Reply)",
            body_en=(
                f"Attached firm quotation ({filename}): AED {final_price:,.0f}, "
                f"delivery in {final_lead} days, "
                f"signed UAE Origin Declaration: {'attached (valid ' + final_valid_until + ')' if final_decl else 'NOT attached'}."
            ),
            attachment_name=filename if pdf_bytes else "",
            external_message_id=external_message_id,
        )
        if not inserted and external_message_id:
            return _serialize_case(conn, case_id)

        quote_record = {
            "supplier_id": active_sup_id,
            "supplier_name": sup["name"],
            "filename": filename,
            "quoted_price_aed": round(float(final_price), 2),
            "lead_time_days": int(final_lead),
            "origin_declaration_attached": bool(final_decl),
            "origin_declaration_valid_until": final_valid_until,
            "prompt_injection_flags": injections,
            "parsed_from_pdf": bool(pdf_bytes),
        }
        conn.execute(
            "UPDATE cases SET latest_quote_json = ?, updated_at = ? WHERE case_id = ?",
            (json.dumps(quote_record, ensure_ascii=False), _utc_now(), case_id),
        )

        _append_event(
            conn,
            case_id=case_id,
            actor="supplier",
            event_type="SUPPLIER_QUOTE_INGESTED",
            from_state=state,
            to_state="QUOTE_RECEIVED",
            summary=(
                f"Ingested {'PDF quotation' if pdf_bytes else 'quote reply'} from {sup['name']}: "
                f"AED {final_price:,.0f}, {final_lead}-day delivery, "
                f"origin proof={'attached' if final_decl else 'MISSING'}."
                + (f" [Security: ignored {len(injections)} prompt-injection attempt(s) in supplier text]" if injections else "")
            ),
            payload=quote_record,
        )

        # Transition into deterministic revalidation!
        _append_event(
            conn,
            case_id=case_id,
            actor="trade_engine",
            event_type="REVALIDATION_STARTED",
            from_state="QUOTE_RECEIVED",
            to_state="REVALIDATING",
            summary="Running deterministic Trade Engine on real quoted price, origin evidence, and bank Letter of Credit shipment deadline.",
        )

        # Build candidate updated shipment with the REAL quoted price & supplier
        orig_ship = ShipmentInput(**json.loads(row["original_shipment_json"]))
        target_line_id = row["target_line_id"]
        orig_line = next((l for l in orig_ship.bom_lines if l.line_id == target_line_id), orig_ship.bom_lines[-1])
        orig_cost = orig_line.cost_aed
        switch_cost = round(float(final_price) - orig_cost, 2)

        updated_lines = []
        for ln in orig_ship.bom_lines:
            if ln.line_id == target_line_id:
                updated_lines.append(
                    ln.model_copy(
                        update={
                            "origin_country": "AE",
                            "origin_verified": bool(final_decl),
                            "supplier_name": f"{sup['name']} ({sup['zone_or_city']})",
                            "cost_aed": round(float(final_price), 2),
                            "currency": "AED",
                            "cost_foreign": None,
                            "declaration_expiry_date": final_valid_until if final_decl else None,
                            "source_reference": f"Firm quote {filename}",
                        }
                    )
                )
            else:
                updated_lines.append(ln)
        candidate_ship = orig_ship.model_copy(update={"bom_lines": updated_lines})
        new_verdict = evaluate_shipment(candidate_ship)
        lc_max_days = int(row["bank_lc_max_lead_days"])
        net_savings = round(new_verdict.duty_at_stake_per_shipment_aed - max(0.0, switch_cost), 2)

        # CHECK 1: Lead time vs Bank Letter of Credit deadline -> STEP 6 AUTONOMOUS REPLAN!
        deadline_conflict = int(final_lead) > lc_max_days
        economics_conflict = net_savings <= 0 or (bool(final_decl) and new_verdict.status != "QUALIFIES")

        if deadline_conflict or economics_conflict:
            reason = (
                f"BANK LC DEADLINE CONFLICT: {sup['name']} quoted {final_lead}-day delivery, "
                f"missing the buyer's {lc_max_days}-day bank Letter of Credit shipment deadline by {int(final_lead) - lc_max_days} days!"
                if deadline_conflict
                else f"ECONOMICS / ELIGIBILITY CONFLICT: Quoted price AED {final_price:,.0f} yields status={new_verdict.status}, net AED {net_savings:,.0f}."
            )
            _append_event(
                conn,
                case_id=case_id,
                actor="trade_engine",
                event_type="CONFLICT_DETECTED_REPLANNING",
                from_state="REVALIDATING",
                to_state="REPLANNING",
                summary=reason,
                payload={
                    "deadline_conflict": deadline_conflict,
                    "quoted_lead_days": int(final_lead),
                    "bank_lc_max_lead_days": lc_max_days,
                    "net_savings_aed": net_savings,
                },
            )

            replan_count = int(row["replan_count"]) + 1
            max_replans = int(row["max_replans"])
            candidates = json.loads(row["candidate_suppliers_json"] or "[]")
            attempted = set(json.loads(row["attempted_supplier_ids_json"] or "[]"))

            # Pick the next unattempted UAE supplier that can meet the Bank LC deadline!
            next_sup = None
            for cand in candidates:
                if cand["supplier_id"] in attempted:
                    continue
                if int(cand.get("estimated_lead_time_days", 99)) <= lc_max_days:
                    next_sup = cand
                    break
            if next_sup is None:
                # Fallback to fastest remaining unattempted candidate
                remaining = [c for c in candidates if c["supplier_id"] not in attempted]
                remaining.sort(key=lambda c: int(c.get("estimated_lead_time_days", 99)))
                next_sup = remaining[0] if remaining else None

            if replan_count > max_replans or next_sup is None:
                conn.execute("UPDATE cases SET replan_count = ?, updated_at = ? WHERE case_id = ?", (replan_count, _utc_now(), case_id))
                _append_event(
                    conn,
                    case_id=case_id,
                    actor="agent_runtime",
                    event_type="ESCALATED_REPLAN_EXHAUSTED",
                    from_state="REPLANNING",
                    to_state="ESCALATED",
                    summary="No remaining UAE backup factories fit the bank shipment deadline. Escalated to human export manager to request a bank LC extension.",
                )
                return _serialize_case(conn, case_id)

            # Compute projected net savings on Supplier #2 deterministically!
            est_s2_cost = round(orig_cost * (1.0 + float(next_sup.get("indicative_price_delta_pct", 7.5)) / 100.0), 2)
            est_s2_switch = round(est_s2_cost - orig_cost, 2)
            est_s2_net = round(evaluate_shipment(orig_ship).mfn_duty_aed - est_s2_switch, 2)

            conn.execute(
                "UPDATE cases SET selected_supplier_id = ?, replan_count = ?, updated_at = ? WHERE case_id = ?",
                (next_sup["supplier_id"], replan_count, _utc_now(), case_id),
            )
            _append_event(
                conn,
                case_id=case_id,
                actor="agent_runtime",
                event_type="AUTONOMOUS_REPLAN_PROPOSED",
                from_state="REPLANNING",
                to_state="AWAITING_REPLAN_APPROVAL",
                summary=(
                    f"Autonomously pivoted to Backup UAE Factory #2: {next_sup['name']} ({next_sup['zone_or_city']}), "
                    f"est. {next_sup['estimated_lead_time_days']}-day delivery (fits {lc_max_days}-day bank LC!) "
                    f"and projected +AED {est_s2_net:,.0f} net savings. Holding for fresh human approval before messaging."
                ),
                payload={
                    "previous_supplier_id": active_sup_id,
                    "new_supplier_id": next_sup["supplier_id"],
                    "estimated_lead_days": next_sup["estimated_lead_time_days"],
                    "estimated_net_savings_aed": est_s2_net,
                },
            )
            _append_message(
                conn,
                case_id=case_id,
                direction="outbound_agent",
                sender_label="OriginBridge Agent (Auto-Replan)",
                body_en=(
                    f"ALERT — Catching a shipping snag before it breaks your bank payment:\n"
                    f"• {sup['name']} quoted AED {final_price:,.0f} (qualifies on price & origin), BUT their {final_lead}-day delivery misses your bank Letter of Credit's {lc_max_days}-day shipment deadline.\n"
                    f"• Autonomous Plan B: {next_sup['name']} ({next_sup['zone_or_city']}) delivers in ~{next_sup['estimated_lead_time_days']} days, keeps 0% India tariff unlocked, and still nets ~AED {est_s2_net:,.0f} per container.\n\n"
                    f"Reply APPROVE PIVOT to authorize outreach to {next_sup['name']} (we never contact a new factory without your explicit sign-off)."
                ),
                body_ar=(
                    f"تنبيه هام قبل الشحن: مصنع {sup['name']} قدّم سعراً مناسباً لكنه يحتاج {final_lead} يوماً للتوريد، "
                    f"وهو ما يتجاوز مهلة الاعتماد البنكي ({lc_max_days} يوماً).\n"
                    f"الخطة البديلة الجاهزة: مصنع {next_sup['name']} ({next_sup['zone_or_city']}) يورد خلال {next_sup['estimated_lead_time_days']} يوماً "
                    f"ويحافظ على إعفاء 0% بصافي توفير {est_s2_net:,.0f} درهم. أرسل موافقة للتواصل معه."
                ),
            )
            return _serialize_case(conn, case_id)

        # CHECK 2: Quotation alone NEVER proves UAE origin — must attach formal signed Origin Declaration!
        if not final_decl:
            _append_event(
                conn,
                case_id=case_id,
                actor="trade_engine",
                event_type="MISSING_ORIGIN_EVIDENCE_HOLD",
                from_state="REVALIDATING",
                to_state="AWAITING_EVIDENCE",
                summary=(
                    f"{sup['name']} meets price (AED {final_price:,.0f}) and {lc_max_days}-day deadline ({final_lead} days), "
                    "but a price quotation alone does NOT prove UAE origin. Holding for signed UAE Supplier Origin Declaration."
                ),
            )
            _append_message(
                conn,
                case_id=case_id,
                direction="outbound_agent",
                sender_label="OriginBridge Agent (Evidence Gate)",
                body_en=(
                    f"{sup['name']} fits your price (AED {final_price:,.0f}) and {final_lead}-day delivery window, "
                    "but they did not attach a signed UAE Supplier Origin Declaration. "
                    "A quote alone cannot be filed for 0% duty — please have them attach the signed Origin Declaration."
                ),
            )
            return _serialize_case(conn, case_id)

        # ALL CHECKS PASSED (Price + 0% Tariff Eligibility + Signed Origin Proof + Bank LC Deadline)!
        conn.execute(
            "UPDATE cases SET shipment_json = ?, updated_at = ? WHERE case_id = ?",
            (candidate_ship.model_dump_json(), _utc_now(), case_id),
        )
        _append_event(
            conn,
            case_id=case_id,
            actor="trade_engine",
            event_type="RESCUE_VERIFIED_READY",
            from_state="REVALIDATING",
            to_state="AWAITING_FINAL_APPROVAL",
            summary=(
                f"ALL CHECKS PASSED: {sup['name']} firm price AED {final_price:,.0f} lifts local UAE content to "
                f"{new_verdict.best_rvc_pct:.1f}% (0% India duty), {final_lead}-day delivery beats {lc_max_days}-day bank LC deadline, "
                f"signed UAE origin letter valid until {final_valid_until}, net savings +AED {net_savings:,.0f}/container. "
                "Holding for final exporter sign-off."
            ),
            payload={
                "new_rvc_pct": new_verdict.best_rvc_pct,
                "duty_saved_aed": new_verdict.duty_at_stake_per_shipment_aed,
                "switch_cost_aed": switch_cost,
                "net_savings_aed": net_savings,
                "lead_time_days": int(final_lead),
            },
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="outbound_agent",
            sender_label="OriginBridge Agent (Verified)",
            body_en=(
                f"ORDER RESCUED — Ready for your final sign-off ({case_id}):\n"
                f"• Confirmed UAE Factory: {sup['name']} ({sup['zone_or_city']})\n"
                f"• Firm Price: AED {final_price:,.0f} · Delivery: {final_lead} days (beats {lc_max_days}-day bank LC)\n"
                f"• Local UAE Content: {new_verdict.best_rvc_pct:.1f}% (0% India duty unlocked!) · Origin Letter verified through {final_valid_until}\n"
                f"• Confirmed Net Savings: +AED {net_savings:,.0f} this container (+AED {net_savings * candidate_ship.annual_shipments:,.0f}/year)\n\n"
                "Reply APPROVE PACK to seal your Bilingual Certificate of Origin Pre-Filing PDF + Scannable QR Verification Code."
            ),
            body_ar=(
                f"تم إنقاذ الشحنة بنجاح — جاهز لاعتمادكم النهائي ({case_id}):\n"
                f"• المصنع الإماراتي: {sup['name']} — السعر المؤكد {final_price:,.0f} درهم — التوريد خلال {final_lead} أيام (ضمن مهلة البنك).\n"
                f"• المحتوى المحلي ارتفع إلى {new_verdict.best_rvc_pct:.1f}% (إعفاء 0%) بصافي توفير {net_savings:,.0f} درهم.\n"
                "أرسل موافقة لإصدار ملف PDF ثنائي اللغة مع رمز QR للتحقق الفوري."
            ),
        )
        return _serialize_case(conn, case_id)


def approve_final_pack(
    case_id: str,
    *,
    approver_name: str = "Export Operations Manager",
) -> dict[str, Any]:
    """Final human approval gate: seals the Ed25519 receipt and unlocks the bilingual Pre-Filing PDF + QR."""
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            raise KeyError(f"Case '{case_id}' not found.")
        state = row["state"]
        if state != "AWAITING_FINAL_APPROVAL":
            raise InvalidStateTransitionError(f"Cannot generate final pack from state '{state}'.")

        shipment = ShipmentInput(**json.loads(row["shipment_json"]))
        agent_out = run_cepa_agent(
            shipment,
            reviewer_name=approver_name,
            reviewer_note=f"Final approval via Trade-Rescue Agent case {case_id}.",
        )
        dossier_text = agent_out.get("dossier_text") or ""
        receipt_bundle = agent_out.get("receipt_bundle")
        if not receipt_bundle:
            verdict = evaluate_shipment(shipment)
            receipt_bundle = sign_origin_dossier(dossier_text or f"Case {case_id}", verdict)

        seal_hash = str(receipt_bundle["receipt"]["dossier_sha256"])

        conn.execute(
            """
            UPDATE cases
            SET seal_hash = ?, dossier_text = ?, receipt_json = ?, updated_at = ?
            WHERE case_id = ?
            """,
            (seal_hash, dossier_text, json.dumps(receipt_bundle, ensure_ascii=False), _utc_now(), case_id),
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="inbound_exporter",
            sender_label=f"{approver_name} (Approved)",
            body_en="APPROVE PACK — lock the supplier swap and generate the Pre-Filing PDF + QR seal.",
        )
        _append_event(
            conn,
            case_id=case_id,
            actor="action_gateway",
            event_type="PREFILING_PACK_SEALED",
            from_state=state,
            to_state="PACK_GENERATED",
            summary=f"Sealed tamper-proof Pre-Filing PDF Pack + QR integrity seal ({seal_hash[:16]}…). Ready for official UAE Ministry of Economy / Dubai Chamber portal filing.",
            payload={"seal_hash": seal_hash, "approved_by": approver_name},
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="outbound_agent",
            sender_label="OriginBridge Agent (Sealed)",
            body_en=(
                f"Pre-Filing Evidence Pack sealed & ready (Seal {seal_hash[:16]}…).\n"
                "• Download your Bilingual English/Arabic PDF Pack below.\n"
                "• Scan the QR code on Page 1 with any phone to verify the digital seal (exposes integrity proof only — never supplier prices).\n"
                "• Reminder: Pre-Filing Pack only — lodge final Certificate of Origin on the official UAE Ministry of Economy / Dubai Chamber portal."
            ),
            body_ar=(
                f"تم ختم ملف التقديم بنجاح ({seal_hash[:16]}). يمكنكم تحميل ملف PDF ثنائي اللغة ومسح رمز QR للتحقق من سلامة الوثيقة دون كشف الأسعار السرية."
            ),
            attachment_name=f"OriginBridge-{case_id}-PreFiling-Pack.pdf",
        )
        return _serialize_case(conn, case_id)


def get_case_pack_artifacts(case_id: str) -> dict[str, Any]:
    """Return full case data + original shipment + receipt bundle for PDF rendering."""
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            raise KeyError(f"Case '{case_id}' not found.")
        if not row["seal_hash"]:
            raise InvalidStateTransitionError("Pre-Filing Pack has not been approved and sealed yet.")
        case_data = _serialize_case(conn, case_id)
        case_data["original_shipment"] = json.loads(row["original_shipment_json"])
        case_data["receipt_bundle"] = json.loads(row["receipt_json"] or "{}")
        case_data["dossier_text"] = row["dossier_text"] or ""
        return case_data


def get_public_seal_verification(case_id: str, seal_prefix: str = "") -> dict[str, Any]:
    """Privacy-safe QR verification: verifies cryptographic integrity WITHOUT exposing confidential prices or suppliers."""
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row or not row["seal_hash"]:
            return {
                "valid": False,
                "case_id": case_id,
                "reason": "No sealed Pre-Filing Pack found for this case ID.",
            }
        seal_hash = str(row["seal_hash"])
        if seal_prefix and not seal_hash.startswith(seal_prefix.strip().lower()):
            return {
                "valid": False,
                "case_id": case_id,
                "reason": "QR seal fingerprint does NOT match the signed record (possible tampering).",
            }
        bundle = json.loads(row["receipt_json"] or "{}")
        dossier_text = row["dossier_text"] or ""
        ship = ShipmentInput(**json.loads(row["shipment_json"]))
        verdict = evaluate_shipment(ship)
        crypto_check = verify_origin_receipt(
            dossier_text=dossier_text,
            receipt=bundle.get("receipt", {}),
            public_key_hex=bundle.get("public_key_hex", PUBLIC_KEY_HEX),
            expected_bom_sha256=verdict.bom_sha256,
        )
        return {
            "valid": bool(crypto_check.get("valid")),
            "case_id": case_id,
            "corridor": ship.destination_corridor,
            "product_hs_code": ship.product_hs_code,
            "verdict_status": verdict.status,
            "local_uae_content_pct": verdict.best_rvc_pct,
            "required_pct": verdict.best_rvc_required_pct,
            "sealed_at_utc": bundle.get("receipt", {}).get("signed_at_utc", row["updated_at"]),
            "dossier_sha256": seal_hash,
            "bom_sha256": verdict.bom_sha256,
            "rulebook_sha256": verdict.rulebook_sha256,
            "public_key_hex": bundle.get("public_key_hex", PUBLIC_KEY_HEX),
            "privacy_notice": "This public QR endpoint confirms cryptographic integrity only. Supplier names, unit prices, and commercial margins are never exposed.",
            "official_notice": "Pre-Filing Evidence Pack — Not an Official Certificate of Origin. Final certificates are issued by UAE Ministry of Economy / Dubai Chamber.",
            "reasons": crypto_check.get("reasons", []),
        }


def verify_message_numbers_grounded(message_text: str, allowed_numbers: set[float]) -> tuple[bool, list[str]]:
    """Hard outbound guardrail: verify significant numeric figures in an agent draft trace back to the Trade Engine."""
    # Ignore case IDs, dates (2027-12-31), and hashes
    cleaned = re.sub(r"202\d-\d{2}-\d{2}", "", message_text)
    cleaned = re.sub(r"\b[0-9a-f]{12,}\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:OB|BOM|HS|Case)\s*[\-#]?[A-Z0-9.\-]+\b", "", cleaned, flags=re.IGNORECASE)
    ungrounded: list[str] = []
    # Check currency amounts (AED X) and percentages (X%)
    for m in re.finditer(r"(?:AED\s*([0-9][0-9,]*(?:\.[0-9]+)?))|(?:([0-9]+(?:\.[0-9]+)?)\s*%)", cleaned, re.IGNORECASE):
        raw = m.group(1) or m.group(2)
        if not raw:
            continue
        val = float(raw.replace(",", ""))
        if not any(abs(val - a) <= max(1.0, abs(a) * 0.005) for a in allowed_numbers):
            ungrounded.append(m.group(0).strip())
    return (len(ungrounded) == 0, ungrounded)


def trigger_supplier_nudge(case_id: str, *, elapsed_hours: int = 48) -> dict[str, Any]:
    """Autonomous timer hook: if a UAE supplier has not replied after 48h, send a bounded follow-up nudge."""
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            raise KeyError(f"Case '{case_id}' not found.")
        if row["state"] != "WAITING_FOR_QUOTES":
            raise InvalidStateTransitionError(f"Cannot nudge supplier in state '{row['state']}'.")
        sup = _lookup_supplier(row["selected_supplier_id"])
        lc_days = int(row["bank_lc_max_lead_days"])
        _append_event(
            conn,
            case_id=case_id,
            actor="agent_runtime",
            event_type="AUTONOMOUS_TIMEOUT_NUDGE",
            from_state="WAITING_FOR_QUOTES",
            to_state="WAITING_FOR_QUOTES",
            summary=f"No reply from {sup['name']} after {elapsed_hours}h timer. Dispatched polite follow-up reminder citing {lc_days}-day bank Letter of Credit deadline.",
            payload={"elapsed_hours": elapsed_hours, "supplier_id": row["selected_supplier_id"]},
        )
        _append_message(
            conn,
            case_id=case_id,
            direction="outbound_supplier",
            sender_label=f"OriginBridge Auto-Nudge → {sup['name']}",
            body_en=(
                f"Polite follow-up ({elapsed_hours}h reminder — Case {case_id}): "
                f"Still awaiting your firm PDF quote & signed UAE Origin Declaration to meet our buyer's {lc_days}-day bank Letter of Credit deadline."
            ),
            body_ar=(
                f"تذكير لطيف (ملف {case_id}): ما زلنا بانتظار عرض السعر وإقرار المنشأ الإماراتي للالتزام بمهلة الاعتماد البنكي ({lc_days} يوماً)."
            ),
        )
        return _serialize_case(conn, case_id)


def find_latest_case_by_phone(phone: str) -> str | None:
    init_runtime_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT case_id FROM cases WHERE exporter_phone = ? ORDER BY updated_at DESC LIMIT 1",
            (phone,),
        ).fetchone()
        return str(row["case_id"]) if row else None
