"""Private loopback instrument. Real app webhook and queues, memory-only Graph stand-in.

Run separately with python -m tools.handsets.server. Never import in the service.
No Graph token is read, no network client is enabled, all parties and receipts are artificial.
"""
from __future__ import annotations

import base64
from datetime import timedelta
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field
import uvicorn

from cepa import channel_store as store
from cepa import paired, local_ports
from cepa.case_store import get_case, owner_digest, transaction
from cepa.channel_policy import remaining, valid_gate
from cepa.channel_worker import run_once
from cepa.quotes import make_sample_supplier_quote_pdf, pdf_text
from cepa.sample_terms import OFFERS
from cepa.receipt import PUBLIC_KEY_HEX
from cepa.reviewer import render_copy
from cepa.schedules import as_of_today
from cepa.web_app import app as actual
from cepa.whatsapp_graph import MAX_FILE, MIMES

HERE = Path(__file__).resolve().parent
STATIC = HERE.parents[1] / "cepa" / "static"
PORT = local_ports.handset_port()
HOST = f"127.0.0.1:{PORT}"
SECRET = secrets.token_hex(32)
BUSINESS = "109999001"
LOCK = threading.Lock()
SESSIONS = {}
TTL = 3600
ASSETS = {
    "/": HERE / "index.html",
    "/lab.js": HERE / "lab.js",
    "/lab.css": HERE / "lab.css",
    "/logo.svg": STATIC / "logo.svg",
    "/OriginBridge-planning.xlsx": STATIC / "OriginBridge-planning.xlsx",
    "/OriginBridge-shipment.xlsx": STATIC / "OriginBridge-shipment.xlsx",
    "/wall.svg": STATIC / "trade-pattern.svg",
    "/dm.woff2": STATIC / "fonts/dm-sans-latin-wght-normal.woff2",
    "/ar.woff2": STATIC / "fonts/noto-sans-arabic-arabic-wght-normal.woff2",
}
lab = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["start", "exporter", "button", "quote", "supplier", "return"]
    window: int = Field(default=12, ge=1, le=60)
    custom: bool = False
    supplier: Literal["A", "B", "C", ""] = ""
    days: int = Field(default=10, ge=1, le=365)
    price: int = Field(default=126850, ge=1, le=9999999)
    proof: Literal["valid", "expired", "missing"] = "valid"
    to: str = Field(default="", max_length=100)
    body: str = Field(default="", max_length=1500)
    correction: str = Field(default="", max_length=8500)
    session: str = Field(default="", max_length=50)
    revision: int = Field(default=0, ge=0)


class Exchange:
    def __init__(self):
        self.session = secrets.token_hex(16)
        self.created = time.time()
        self.people = {
            key: "1000" + str(int(self.session[:10], 16)).zfill(13)[-10:] + str(n)
            for n, key in enumerate(("You", "A", "B", "C"))
        }
        self.roles = {address: role for role, address in self.people.items()}
        self.thread, self.messages, self.files, self.receipts = [], {}, {}, []
        self.starts, self.reads, self.uploads, self.reports = 0, 0, 0, 0
        self.user_quotes = set()
        self.file_bytes = 0

    def activate(self):
        # Only inside this standalone process. The application's live mode is never enabled.
        os.environ["WHATSAPP_TEST_CONTACTS"] = json.dumps(
            {
                "exporters": [self.people["You"]],
                "suppliers": {"AE-SAMPLE-" + k: self.people[k] for k in "ABC"},
            }
        )

    def state(self):
        owner = owner_digest("whatsapp:" + self.people["You"])
        with transaction() as db:
            row = db.execute("SELECT active FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
            return get_case(row["active"], owner=owner) if row and row["active"] else {}

    def controls(self, c):
        """Project the active case. Superseded controls stay in history, never in the composer."""
        if not c:
            return False, {}, "", ""
        owner = owner_digest("whatsapp:" + self.people["You"])
        with transaction() as db:
            run = store.run(db, owner, c["case_id"])
            if not run or run["paused"]:
                return True, {}, "", ""
            gate = json.loads(run["gate"])
            if not valid_gate(c, run["exercise"], gate):
                gate = {}
            button_id = ""
            if gate:
                for mid in reversed(self.messages):
                    role, message = self.messages[mid]
                    if role == "You" and message["type"] == "interactive":
                        reply = message["interactive"]["action"]["buttons"][0]["reply"]
                        if reply["id"] == gate["action"]:
                            button_id = mid
                            break
            reply_to = ""
            if (
                run["exercise"] == "paired"
                and not c.get("can_attest")
                and c["state"] in ("WAITING_FOR_QUOTES", "AWAITING_EVIDENCE")
            ):
                for row in db.execute(
                    """SELECT * FROM ob_tasks WHERE owner=? AND case_id=? AND kind='paired_send'
                       AND state='done' AND result IN ('accepted','sent','delivered','read')
                       ORDER BY id DESC""",
                    (owner, c["case_id"]),
                ):
                    if row["external"] in self.messages and paired.current_request(
                        db, c, row, json.loads(row["data"])
                    ):
                        reply_to = row["external"]
                        break
            return False, gate, button_id, reply_to

    def webhook(self, *, msg=None, status=None):
        val = {"metadata": {"phone_number_id": BUSINESS}, "messaging_product": "whatsapp"}
        if msg:
            val["messages"] = [msg]
        if status:
            val["statuses"] = [status]
        doc = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": val}]}],
        }
        raw = json.dumps(doc).encode()
        sig = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
        # No lifespan here. Dispatch to the same HTTP endpoint but drain workers ourselves.
        response = TestClient(actual).post(
            "/api/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sig}
        )
        if response.status_code != 200 or (msg and response.json().get("handled_count") != 1):
            raise HTTPException(409, "The signed test event did not pass the webhook.")
        if msg:
            self.starts += 1
        else:
            self.reports += 1

    def save(self, data, media_type="application/pdf"):
        self.file_bytes += len(data)
        mid = str(8000 + len(self.files))
        self.files[mid] = (
            {
                "id": mid,
                "mime_type": media_type,
                "file_size": len(data),
                "sha256": base64.b64encode(hashlib.sha256(data).digest()).decode(),
            },
            data,
        )
        return mid

    # These are the only three stand-ins. The agent sees the normal Graph contract.
    def upload(self, data):
        self.uploads += 1
        return self.save(data)

    def upload_reviewer(self, data):
        self.uploads += 1
        return self.save(data, "text/plain")

    def retrieve(self, media_id):
        self.reads += 1
        return self.files[media_id]

    def send(self, address, payload):
        mid = "wamid.test.out." + secrets.token_hex(8)
        role = self.roles[address]
        self.messages[mid] = (role, payload)
        rec = {"id": mid, "role": role, "incoming": True, "kind": payload["type"]}
        if payload["type"] == "interactive":
            control = payload["interactive"]
            rec.update(text=control["body"]["text"], button=control["action"]["buttons"][0]["reply"]["title"])
        if payload["type"] == "text":
            body = payload["text"]["body"]
            rec.update(
                text=body,
                rfq=body.startswith("OriginBridge · SIMULATED TEST"),
                follow=bool(payload.get("context")),
            )
        if payload["type"] == "document":
            item = payload["document"]
            rec.update(text=item["caption"], file=item["id"], filename=item["filename"])
            rec["custom"] = self.files[item["id"]][0]["sha256"] in self.user_quotes
        self.thread.append(rec)
        self.receipts.append(
            {"id": mid, "recipient_id": address, "status": "delivered", "timestamp": str(int(time.time()))}
        )
        return mid

    def send_from(self, role, text="", *, to="", button=None, file="", name=""):
        msg = {
            "id": "wamid.test.in." + secrets.token_hex(8),
            "from": self.people[role],
            "timestamp": str(int(time.time())),
        }
        if to:
            if to not in self.messages or self.messages[to][0] != role:
                raise HTTPException(409, "Select a request in this test conversation.")
            msg["context"] = {"id": to}
        if button:
            msg.update(type="interactive", interactive={"type": "button_reply", "button_reply": button})
        elif file:
            proof = self.files[file][0]
            msg.update(
                type="document",
                document={"filename": name, **{k: proof[k] for k in ("id", "sha256", "mime_type")}},
            )
        elif text:
            msg.update(type="text", text={"body": text})
        else:
            raise HTTPException(422, "Write a test message.")
        self.webhook(msg=msg)
        self.thread.append(
            {
                "id": msg["id"],
                "role": role,
                "text": text,
                "incoming": False,
                "file": file,
                "filename": name,
                "reply": bool(to),
            }
        )
        for _ in range(90):
            if self.receipts:
                self.webhook(status=self.receipts.pop(0))
            elif run_once(remote=True, client=self) or run_once():
                continue
            else:
                return
        raise HTTPException(409, "The local worker did not reach a decision or wait.")

    def reply(self, req, medium):
        c = self.state()
        supplier = req.supplier
        if (
            not c
            or not supplier
            or c["selected_supplier_id"] != "AE-SAMPLE-" + supplier
            or c["state"] not in ("AWAITING_EVIDENCE", "WAITING_FOR_QUOTES")
            or not req.to
            or req.to != self.controls(c)[3]
        ):
            raise HTTPException(409, "There is no open request for that test supplier.")
        if medium:
            mid = self.save(medium)
            self.user_quotes.add(self.files[mid][0]["sha256"])
            name = f"Uploaded-offer-{supplier}.pdf"
            return self.send_from(supplier, name, to=req.to, file=mid, name=name)
        if req.action == "supplier":
            return self.send_from(supplier, req.body, to=req.to)
        expiry = as_of_today() + timedelta(days=-1 if req.proof == "expired" else 220)
        data = make_sample_supplier_quote_pdf(
            supplier_name=c["selected_supplier"]["name"],
            supplier_id=c["selected_supplier_id"],
            zone=c["selected_supplier"]["zone_or_city"],
            case_id=c["case_id"],
            line_id=c["target_line_id"],
            item_desc=c["rfq"]["component_description"],
            quoted_price_aed=req.price,
            lead_time_days=req.days,
            origin_declaration_attached=req.proof != "missing",
            valid_until=expiry.isoformat(),
            extra_note="Full test quantity and agreed test specification confirmed.",
        )
        self.send_from(
            supplier,
            f"AED {req.price:,} · {req.days} days · {req.proof} declaration",
            to=req.to,
            file=self.save(data),
            name=f"Offer-{supplier}.pdf",
        )

    def execute(self, req, medium=None):
        if req.action == "start":
            for side in "ABC":
                self.send_from(side, "JOIN TEST " + side)
            if req.custom:
                self.send_from("You", "New paired test")
                self.send_from("You", f"Shipping in {req.window} days")
            else:
                self.send_from("You", f"Demo serum paired {req.window} days")
        elif req.action == "button":
            role, p = self.messages.get(req.to, ("", {}))
            if role != "You" or p.get("type") != "interactive":
                raise HTTPException(409, "This is not an exporter decision.")
            button = p["interactive"]["action"]["buttons"][0]["reply"]
            self.send_from(role, button["title"], to=req.to, button=button)
        elif req.action == "return":
            if not self.state().get("has_pack") or not req.correction:
                raise HTTPException(409, "Return a test request to a sealed case.")
            try:
                form = json.loads(req.correction)
                if not isinstance(form, dict) or form.get("format") != "OriginBridge/return/1":
                    raise ValueError
            except ValueError:
                raise HTTPException(422, "Choose a request saved by the reviewer.") from None
            self.send_from(
                "You",
                "Reviewer request",
                file=self.save(req.correction.encode(), "text/plain"),
                name="reviewer-request.txt",
            )
        elif req.action == "exporter":
            if medium:
                mime = next(m for m, endings in MIMES.items() if ".xlsx" in endings)
                self.send_from(
                    "You", "Test workbook.xlsx", file=self.save(medium, mime), name="Test-workbook.xlsx"
                )
            else:
                self.send_from("You", req.body)
        else:
            self.reply(req, medium)
        c = self.state()
        active = (c.get("selected_supplier_id") or "")[-1:]
        paused, gate, button_id, reply_to = self.controls(c)
        custom = c.get("channel") == "whatsapp_lab"
        route = c.get("original_shipment", {}).get("destination_corridor", "")
        defaults = OFFERS.get(active)
        if custom and active and c.get("active_plan"):
            supplier = c["selected_supplier"]
            price = c["active_plan"]["swaps"][0]["current_cost_aed"] + supplier["estimated_extra_aed"]
            defaults = [max(1, round(price)), supplier["estimated_lead_time_days"]]
        return {
            "session": self.session,
            "revision": len(self.thread),
            "messages": self.thread,
            "peer": active,
            "replyTo": reply_to,
            "control": button_id,
            "decision": gate.get("type"),
            "checkCode": gate["code"] if gate.get("type") == "check" else "",
            "paused": paused,
            "window": remaining(c) if c else None,
            "defaults": defaults,
            "route": "Dubai → Mumbai" if c.get("channel") == "whatsapp_sample" else route,
            "custom": custom,
            "correction": bool((c.get("correction") or {}).get("pending")),
            "state": c.get("state", ""),
            "reference": c.get("case_id", "")[-8:],
            "counters": [self.starts, self.reports, self.reads, self.uploads],
            "canCheck": gate.get("type") == "check",
            "ready": bool(c.get("has_pack")) and not paused,
        }


@lab.middleware("http")
async def local_only(request: Request, call_next):
    if request.headers.get("host") != HOST or request.client.host != "127.0.0.1":
        return Response(status_code=403)
    media = request.url.path == "/media"
    if request.method == "POST" and (
        request.headers.get("origin") != "http://" + HOST
        or request.headers.get("content-type")
        != ("application/octet-stream" if media else "application/json")
        or request.headers.get("x-lab") != "1"
        or not request.headers.get("content-length", "").isdigit()
        or int(request.headers["content-length"]) > (MAX_FILE if media else 16000)
    ):
        return Response(status_code=403)
    response = await call_next(request)
    if request.url.path == "/reviewer":
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        return response
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
            "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        }
    )
    return response


@lab.post("/step")
def step(req: Step):
    return dispatch(req)


@lab.post("/media")
async def media(request: Request):
    """One named side per file. Never accept browser-supplied paths, file URLs or MIME headers."""
    from starlette.concurrency import run_in_threadpool

    try:
        req = Step.model_validate_json(request.headers["x-lab-step"])
    except (ValueError, KeyError):
        raise HTTPException(422, "Start a new test and choose a file.") from None
    data = await request.body()
    if not (
        (req.action == "supplier" and data.startswith(b"%PDF-") and len(data) <= MAX_FILE // 2)
        or (req.action == "exporter" and data.startswith(b"PK\x03\x04") and len(data) <= MAX_FILE)
    ):
        raise HTTPException(
            422, "Use a searchable supplier PDF up to 2 MB or an exporter workbook up to 4 MB."
        )
    return await run_in_threadpool(dispatch, req, data)


def dispatch(req, medium=None):
    with LOCK:
        if not os.getenv("OB_HANDSETS_PRIVATE") or os.getenv("CEPA_OFFLINE_ONLY") != "1":
            raise HTTPException(403)
        for key in list(SESSIONS):
            if time.time() - SESSIONS[key].created > TTL:
                del SESSIONS[key]
        if req.action == "start":
            if len(SESSIONS) > 64:
                raise HTTPException(429, "Restart the local handset lab to clear the test sessions.")
            session = Exchange()
            SESSIONS[session.session] = session
        else:
            session = SESSIONS.get(req.session)
            if not session or req.revision != len(session.thread) or req.revision >= 180:
                raise HTTPException(409, "This test has ended or changed. Start another case.")
        if medium and (
            session.file_bytes + len(medium) > 24 * 1024 * 1024
            or sum(s.file_bytes for s in SESSIONS.values()) + len(medium) > 128 * 1024 * 1024
        ):
            raise HTTPException(413, "This local test has reached the file limit. Start a new test later.")
        session.activate()
        os.environ["ORIGINBRIDGE_DB_PATH"] = str(
            Path(os.environ["OB_HANDSETS_PRIVATE"]) / (session.session + ".sqlite")
        )
        return session.execute(req, medium)


@lab.get("/preview/{key}/{number}")
def preview(key: str, number: str, text: bool = False):
    with LOCK:
        session = SESSIONS.get(key)
        if not session or time.time() - session.created > TTL or number not in session.files:
            raise HTTPException(404)
        meta, pdf = session.files[number]
        outgoing = next((t for t in session.thread if t.get("file") == number and t.get("incoming")), {})
        if not outgoing:
            raise HTTPException(404)
        if meta["mime_type"] == "text/plain":
            name = outgoing.get("filename", f"OriginBridge-test-{number}.txt")
            return Response(
                pdf,
                media_type="text/plain",
                headers={"Content-Disposition": f'attachment; filename="{name}"'},
            )
        if text:
            return {"text": pdf_text(pdf), "sha": hashlib.sha256(pdf).hexdigest()}
        name = outgoing.get("filename", f"OriginBridge-test-{number}.pdf")
        return Response(
            pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )


@lab.get("/reviewer")
def read_copy():
    html, policy = render_copy(None, trusted_key=PUBLIC_KEY_HEX)
    return Response(
        html, media_type="text/html", headers={"Content-Security-Policy": policy + "; frame-ancestors 'none'"}
    )


@lab.get("/{name:path}")
def static_file(name: str):
    path = ASSETS.get("/" + name)
    if path:
        if name == "":
            # Remain on loopback even when the exporter uses a separate local build.
            try:
                port = local_ports.exporter_port()
                if port == PORT:
                    raise ValueError
            except ValueError:
                raise HTTPException(503, "Check the local exporter port.") from None
            html = path.read_text(encoding="utf-8").replace(
                "http://127.0.0.1:8981/", f"http://127.0.0.1:{port}/"
            )
            return Response(html, media_type="text/html")
        return FileResponse(path)
    raise HTTPException(404)


if __name__ == "__main__":
    for var in (
        "WHATSAPP_ACCESS_TOKEN",
        "WHATSAPP_GRAPH_VERSION",
        "ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE",
        "OPENAI_API_KEY",
        "ORIGINBRIDGE_PUBLIC_URL",
        "WHATSAPP_VERIFY_TOKEN",
        "WHATSAPP_TEST_CONTACTS",
        "ORIGINBRIDGE_MODEL_FILE",
        "ORIGINBRIDGE_LLAMA_MODULE",
        "ORIGINBRIDGE_VOICE_PYTHON",
    ):
        os.environ.pop(var, None)
    with tempfile.TemporaryDirectory(prefix="originbridge-handsets-") as directory:
        os.environ.update(
            CEPA_OFFLINE_ONLY="1",
            ORIGINBRIDGE_WHATSAPP_MODE="sandbox",
            WHATSAPP_PHONE_NUMBER_ID=BUSINESS,
            WHATSAPP_APP_SECRET=SECRET,
            OB_HANDSETS_PRIVATE=directory,
        )
        uvicorn.run(lab, host="127.0.0.1", port=PORT, access_log=False, proxy_headers=False)
