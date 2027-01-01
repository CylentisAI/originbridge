"""WhatsApp Cloud transport. Offline by default, sandbox or inbound exporter conversations."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError

from cepa.channel_input import Incoming
from cepa.suppliers import DIRECTORY_BY_ID
from cepa.case_store import owner_digest

MAX_FILE = 4 * 1024 * 1024
PHONE = re.compile(r"[1-9][0-9]{5,14}")
# The per-business-scoped user ID, never a display name or parent/group ID.
BSUID = re.compile(r"[A-Z]{2}\.[A-Za-z0-9]{1,128}")
MIMES = {
    "application/pdf": (".pdf",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (".xlsx",),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (".docx",),
    "text/plain": (".txt", ".text", ".csv", ".tsv"),
    "text/csv": (".csv",),
    "application/json": (".json",),
    "text/tab-separated-values": (".tsv",),
    "application/vnd.ms-excel": (".csv",),
    "audio/ogg": (".ogg", ".oga", ".opus"),
    "audio/aac": (".aac",),
    "audio/amr": (".amr",),
    "audio/mpeg": (".mp3",),
    "audio/mp4": (".m4a", ".mp4"),
    "audio/wav": (".wav",),
    "audio/webm": (".webm",),
}


class Rejected(Exception):
    """Known invalid input or refused send. No sensitive response body."""


class TemporaryRefusal(Rejected):
    """Only for read failures and positively rejected throttled requests."""

    def __init__(self, *, code=0, seconds=0):
        self.code = code
        self.seconds = max(0, int(seconds))
        super().__init__("Provider temporarily refused the request.")


class UnknownDelivery(Exception):
    """Do not automatically retry a message that may already have been sent."""


class Receipt(str):
    """Keep compatibility with callers expecting a message ID, preserving its admission state."""

    def __new__(cls, mid, status):
        if status not in {"accepted", "held_for_quality_assessment", "paused"}:
            raise UnknownDelivery
        result = super().__new__(cls, mid)
        result.status = {"held_for_quality_assessment": "held", "paused": "provider_paused"}.get(status, status)
        return result


def address_shape(value, mode):
    return isinstance(value, str) and bool(PHONE.fullmatch(value) or mode == "exporter" and BSUID.fullmatch(value))


@dataclass(frozen=True)
class Sandbox:
    business: str
    exporters: frozenset
    suppliers: dict
    mode: str = "sandbox"

    def exporter(self, phone):
        return (address_shape(phone, self.mode)
                and phone not in self.suppliers.values()
                and (phone in self.exporters or self.mode == "exporter" and not self.exporters))

    def accepts(self, phone):
        return self.exporter(phone) or phone in self.suppliers.values()

    @property
    def account(self):
        return self.mode + ":" + self.business

    def role(self, phone):
        return next((sid for sid, addr in self.suppliers.items() if addr == phone), "exporter")

    def subject(self, phone):
        return owner_digest(f"wa-person:{self.account}:{phone}")

    def identities(self, message, *, status=False):
        """Strict, direct identifiers only. A profile name, group or parent ID is not a recipient."""
        phone = message.get("recipient_id" if status else "from")
        uid = message.get("recipient_user_id" if status else "from_user_id")
        if (message.get("group_id") or message.get("recipient_participant_id")
                or phone is not None and (not isinstance(phone, str) or not PHONE.fullmatch(phone))
                or uid is not None and (not isinstance(uid, str) or not BSUID.fullmatch(uid))):
            return ()
        return tuple(a for a in (phone, uid) if a)

    def address(self, message, *, status=False):
        """Only an explicitly configured supplier address may resolve to its route.

        Some webhook variants omit the phone number. When both identifiers
        are present, prefer an explicitly registered endpoint. Never merge
        two registered endpoints or infer a prior user's identity.
        """
        # If no endpoint was registered explicitly, prefer the business-
        # scoped ID. A subsequent message may omit the user's phone number.
        addresses = [a for a in reversed(self.identities(message, status=status)) if self.accepts(a)]
        known = [a for a in addresses if a in self.exporters or a in self.suppliers.values()]
        return None if len(known) > 1 else next(iter(known or addresses), None)

    def owner(self, phone):
        # Keep sandbox histories, live businesses and opt-in supplier roles distinct.
        if self.mode == "sandbox":
            return owner_digest("whatsapp:" + phone)
        return owner_digest(f"whatsapp:{self.business}:{self.role(phone)}:{phone}")

    @classmethod
    def configured(cls):
        mode = os.getenv("ORIGINBRIDGE_WHATSAPP_MODE")
        if mode not in {"sandbox", "exporter"}:
            return None
        try:
            biz = os.environ["WHATSAPP_PHONE_NUMBER_ID"]
            if mode == "exporter":
                # Optional sender allowlist. Otherwise reply to valid Meta-authenticated
                # inbound senders only. No partner number comes from public lead data.
                people = json.loads(os.getenv("WHATSAPP_EXPORTERS", "[]"))
                routes = json.loads(os.getenv("WHATSAPP_SUPPLIER_ROUTES", "{}"))
                if not all(os.getenv(k, "").strip() for k in ("WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN",
                                                            "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_GRAPH_VERSION")):
                    return None
                if not re.fullmatch(r"v[0-9]{1,2}\.0", os.environ["WHATSAPP_GRAPH_VERSION"]):
                    return None
                allowed = {sid for sid, item in DIRECTORY_BY_ID.items() if item.country == "AE"}
            else:
                spec = json.loads(os.getenv("WHATSAPP_TEST_CONTACTS", "{}"))
                people, routes = spec["exporters"], spec.get("suppliers", {})
                allowed = {"AE-SAMPLE-A", "AE-SAMPLE-B", "AE-SAMPLE-C"}
            if (
                not isinstance(people, list)
                or (mode == "sandbox" and not people)
                or not isinstance(routes, dict)
                or not re.fullmatch(r"[0-9]{5,21}", biz)
                or not set(routes) <= allowed
            ):
                return None
            phones = people + list(routes.values())
            if (
                not all(address_shape(p, mode) for p in phones)
                or len(set(phones)) != len(phones)
                or (mode == "sandbox" and len(phones) > 20)
            ):
                return None
            return cls(biz, frozenset(people), routes, mode)
        except (KeyError, ValueError, AttributeError, TypeError):
            return None


def route_digest(sid):
    """Never carry a recipient approval across a change of number or business."""
    spec = Sandbox.configured()
    if not spec or sid not in spec.suppliers:
        return None
    return hashlib.sha256(f"{spec.account}:{sid}:{spec.suppliers[sid]}".encode()).hexdigest()


def template_config(language):
    """Status-only templates. No identifiers, dynamic fields, marketing or buttons."""
    if language not in {"en", "ar"}:
        return None
    try:
        spec = json.loads(os.getenv("WHATSAPP_STATUS_TEMPLATES", "{}"))[language]
        if (set(spec) == {"id", "language", "name", "body_sha256"}
                and re.fullmatch(r"[0-9]{5,32}", spec["id"])
                and re.fullmatch(language + r"(?:_[A-Z]{2})?", spec["language"])
                and re.fullmatch(r"[a-z0-9_]{2,128}", spec["name"])
                and re.fullmatch(r"[a-f0-9]{64}", spec["body_sha256"])):
            return spec
    except (TypeError, KeyError, ValueError):
        pass
    return None


def status_template(language):
    spec = template_config(language)
    if not spec:
        raise Rejected
    return {"type": "template", "template": {"name": spec["name"], "language": {"code": spec["language"]}}}


def support_contact():
    """A single publishable support destination, never an unvalidated template."""
    raw = os.getenv("WHATSAPP_SUPPORT_CONTACT", "")
    if not raw.isascii() or not raw.isprintable():
        return ""
    value = raw.strip()
    if not value or len(value) > 254 or any(
        value == os.getenv(name, "").strip()
        for name in ("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN")
    ):
        return ""
    if re.fullmatch(r"\+?[1-9][0-9]{5,14}", value):
        return value
    local, _, host = value.rpartition("@")
    labels = host.split(".")
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}", local)
            or ".." in local or local.endswith(".") or len(labels) < 2
            or not re.fullmatch(r"[A-Za-z]{2,63}", labels[-1])
            or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                       for part in labels[:-1])):
        return ""
    return value


def graph_ready(spec=None):
    """Local configuration readiness only. Reachability requires a separate check."""
    active = Sandbox.configured()
    return bool(active and (spec is None or active == spec)
                and os.getenv("CEPA_OFFLINE_ONLY", "1") == "0"
                and os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
                and re.fullmatch(r"v[0-9]{1,2}\.0", os.getenv("WHATSAPP_GRAPH_VERSION", ""))
                and support_contact())


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Graph:
    """No inbound-supplied resource URLs or credentials, no redirect with a bearer."""

    def __init__(self):
        spec = Sandbox.configured()
        self.token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
        self.version = os.getenv("WHATSAPP_GRAPH_VERSION", "")
        self.support = support_contact()
        if not spec or not self.support or not graph_ready(spec):
            raise Rejected
        self.business = spec.business
        self.spec = spec
        self.base = f"https://graph.facebook.com/{self.version}/"
        self.http = build_opener(_NoRedirect)

    def _request(self, url, body=None, mime=None, *, binary=False, sending=False):
        # The account or permissions can change during a media or template
        # read. Never carry a prior bearer to a different endpoint or reuse
        # an existing client after external I/O has been disabled.
        target = urlsplit(url)
        if (not graph_ready(self.spec) or self.support != support_contact()
                or self.token != os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
                or self.version != os.getenv("WHATSAPP_GRAPH_VERSION")
                or target.scheme != "https" or target.fragment or "\\" in url
                or (binary and (body is not None or target.netloc not in {"lookaside.fbsbx.com", "lookaside.facebook.com"}
                                or not target.path.startswith("/whatsapp_business/")))
                or (not binary and (target.netloc != "graph.facebook.com" or not url.startswith(self.base)))):
            raise Rejected
        headers = {"Authorization": "Bearer " + self.token}
        if mime:
            headers["Content-Type"] = mime
        request = Request(url, data=body, headers=headers)
        try:
            with self.http.open(request, timeout=12) as reply:
                cap = MAX_FILE if binary else 128 * 1024
                data = reply.read(cap + 1)
                if len(data) > cap:
                    raise ValueError
                if binary:
                    return data
                result = json.loads(data)
                if not isinstance(result, dict):
                    raise ValueError
                return result
        except HTTPError as exc:
            response_code = exc.code
            provider_code = retry = 0
            try:
                reply = json.loads(exc.read(32768))
                if isinstance(reply, dict) and not reply.get("messages"):
                    code = (reply.get("error") or {}).get("code", 0)
                    if isinstance(code, int) and not isinstance(code, bool):
                        provider_code = code
                delay = (exc.headers or {}).get("Retry-After", "")
                if re.fullmatch(r"[0-9]{1,10}", delay):
                    retry = int(delay)
            except (ValueError, OSError, TypeError, AttributeError):
                pass
            finally:
                exc.close()
            if sending and (response_code >= 500 or response_code == 408):
                raise UnknownDelivery from None
            if (response_code in {400, 429} and provider_code in {130429, 131056, 80008}
                    or body is None and response_code in {408, 429, 500, 502, 503, 504}):
                raise TemporaryRefusal(code=provider_code, seconds=retry) from None
            raise Rejected from None
        except (URLError, OSError):
            if sending:
                raise UnknownDelivery from None
            if body is None:
                raise TemporaryRefusal from None
            raise Rejected from None
        except (TypeError, ValueError):
            if sending:
                raise UnknownDelivery from None
            raise Rejected from None

    def retrieve(self, media_id):
        if not re.fullmatch("[0-9]{1,32}", media_id):
            raise Rejected
        meta = self._request(self.base + media_id + "?phone_number_id=" + self.business)
        if str(meta.get("id")) != media_id or not 0 < int(meta.get("file_size", 0)) <= MAX_FILE:
            raise Rejected
        url = meta.get("url", "")
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.netloc not in {"lookaside.fbsbx.com", "lookaside.facebook.com"}
            or not parsed.path.startswith("/whatsapp_business/")
            or parsed.fragment
            or "\\" in url
        ):
            raise Rejected
        return meta, self._request(url, binary=True)

    def upload(self, data):
        if not data.startswith(b"%PDF-"):
            raise Rejected
        return self._upload(data, "application/pdf", "review.pdf")

    def upload_reviewer(self, data):
        return self._upload(data, "text/plain", "reviewer.txt")

    def _upload(self, data, media_type, filename):
        if not data or len(data) > MAX_FILE:
            raise Rejected
        boundary = "ob" + secrets.token_hex(18)
        parts = []
        for field, text in (("messaging_product", "whatsapp"), ("type", media_type)):
            parts.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{text}\r\n'.encode()
            )
        parts += [
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\nContent-Type: {media_type}\r\n\r\n'.encode(),
            data,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        result = self._request(
            self.base + self.business + "/media", b"".join(parts), "multipart/form-data; boundary=" + boundary
        )
        media_id = result.get("id", "")
        if not re.fullmatch("[0-9]{1,32}", media_id):
            raise Rejected
        return media_id

    def verify_template(self, payload):
        """Verify exact Meta state and operator-reviewed content immediately before use."""
        try:
            locale = payload["template"]["language"]["code"].split("_", 1)[0]
            config = template_config(locale)
            if not config or payload != status_template(locale):
                raise Rejected
            current = self._request(self.base + config["id"] + "?fields=id,status,category,name,language,components")
            body, = current["components"]
            content = body["text"]
            if (current["status"] != "APPROVED" or current["category"] != "UTILITY"
                    or any(config[field] != current[field] for field in ("id", "name", "language"))
                    or body["type"] != "BODY" or not isinstance(content, str) or not content.strip()
                    or "{{" in content or "}}" in content
                    or hashlib.sha256(content.encode("utf-8")).hexdigest() != config["body_sha256"]):
                raise Rejected
            return locale
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Rejected from None

    def send(self, address, payload, *, expected_owner=None, expected_epoch=None, task_id=None):
        if (not self.spec.accepts(address) or not isinstance(payload, dict)
                or set(payload) & {"to", "recipient", "recipient_type", "messaging_product"}
                or payload.get("type") not in {"template", "text", "interactive", "document"}
                or Sandbox.configured() != self.spec):
            raise Rejected
        template = payload.get("type") == "template"
        if template and (self.spec.mode != "exporter" or not self.spec.exporter(address)):
            raise Rejected
        locale = self.verify_template(payload) if template else None
        if self.spec.mode == "exporter":
            from cepa import paired
            from cepa.case_store import transaction
            from cepa.channel_store import TTL
            with transaction() as db:
                owner = paired.owner_for(db, self.spec, address)
                dialog = paired.sender(db, owner, spec=self.spec)
                task = db.execute("SELECT * FROM ob_tasks WHERE id=? AND state='busy'", (task_id,)).fetchone() if task_id else None
                if (not dialog or dialog["address"] != address
                        or expected_owner and expected_owner != owner
                        or expected_epoch and expected_epoch != dialog["epoch"]
                        or task_id and not task
                        or not template and dialog["last_in"] <= time.time()-TTL+30
                        or template and not paired.alert_allowed(db, self.spec, owner, locale, task_id=task_id)):
                    raise Rejected
                from cepa.product_permissions import task_allowed
                if not task_allowed(db, owner, task):
                    raise Rejected
                data = json.loads(task["data"]) if task else {}
                if not self.spec.exporter(address):
                    # No caller can turn the live Graph client into a relay.
                    # Supplier sends require the exact busy operator task or
                    # the supplier's own opt-in acknowledgment.
                    sid = self.spec.role(address)
                    if (not task or owner != expected_owner or expected_epoch != dialog["epoch"]
                            or json.loads(dialog["draft"]).get("joined") != sid):
                        raise Rejected
                    if task["kind"] == "paired_send":
                        if (data.get("sid") != sid or data.get("route") != route_digest(sid)
                                or not data.get("operator_grant")
                                or data["operator_grant"] != paired.operator_grant(db, task["owner"], spec=self.spec, live=True)):
                            raise Rejected
                        paired.validate_dispatch(db, task, data, payload)
                    elif (task["kind"] != "outbound" or task["owner"] != owner or task["case_id"]
                          or data.get("part") != "message" or payload["type"] != "text"):
                        raise Rejected
                elif task and (task["owner"] != owner or task["kind"] != "outbound"):
                    raise Rejected
                elif data.get("part") == "inspection" and (
                        not data.get("operator_grant")
                        or data["operator_grant"] != paired.operator_grant(db, owner, spec=self.spec, live=True)):
                    raise Rejected
        destination = {"recipient": address, "recipient_type": "individual"} if BSUID.fullmatch(address) else {"to": address}
        body = {"messaging_product": "whatsapp", **destination, **payload}
        result = self._request(
            self.base + self.business + "/messages",
            json.dumps(body).encode(),
            "application/json",
            sending=True,
        )
        try:
            row, = result["messages"]
            message = row["id"]
            if not isinstance(message, str) or not 1 <= len(message) <= 256:
                raise ValueError
            return Receipt(message, row.get("message_status", "accepted"))
        except (KeyError, IndexError, TypeError, ValueError):
            raise UnknownDelivery from None


def digest_matches(data, value):
    digest = hashlib.sha256(data).digest()
    return bool(
        isinstance(value, str)
        and value.isascii()
        and (
            hmac.compare_digest(value.lower(), digest.hex())
            or hmac.compare_digest(value, base64.b64encode(digest).decode())
        )
    )


def mime(value):
    return value.lower().split(";")[0].strip() if isinstance(value, str) else ""


def parse_message(msg, client):
    mid, kind = msg["id"], msg.get("type", "text")
    context = (msg.get("context") or {}).get("id", "")
    forwarded = bool((msg.get("context") or {}).get("forwarded") or (msg.get("context") or {}).get("frequently_forwarded"))
    if kind == "text":
        return Incoming(mid, text=msg["text"]["body"], context=context, forwarded=forwarded).validate()
    if kind == "interactive" and msg["interactive"].get("type") == "button_reply":
        return Incoming(mid, action=msg["interactive"]["button_reply"]["id"], context=context,
                        forwarded=forwarded).validate()
    if kind not in {"document", "audio", "image"}:
        return Incoming(mid, problem="unsupported")
    item = msg[kind]
    fmt = mime(item.get("mime_type"))
    if (fmt not in MIMES or (kind == "audio") != fmt.startswith("audio/")
            or kind == "image" and not fmt.startswith("image/")):
        raise Rejected
    name = item.get("filename") or ("voice" if kind == "audio" else "document") + MIMES[fmt][0]
    if Path(name).suffix.lower() not in MIMES[fmt]:
        raise Rejected
    meta, data = client.retrieve(item["id"])
    if (
        not data
        or len(data) > MAX_FILE
        or str(meta["id"]) != item["id"]
        or mime(meta["mime_type"]) != fmt
        or int(meta["file_size"]) != len(data)
        or not digest_matches(data, item.get("sha256"))
        or not digest_matches(data, meta.get("sha256"))
    ):
        raise Rejected
    return Incoming(mid, text=item.get("caption", ""), context=context, filename=name, file=data,
                    forwarded=forwarded).validate()


def text_message(text):
    if not text.strip() or len(text) > 4096:
        raise Rejected
    return {"type": "text", "text": {"preview_url": False, "body": text}}


def to_message(body, lang):
    ar = lang == "ar"
    text = body[lang]
    if body.get("shipment"):
        text = f"OB · {body['shipment']}\n{text}"
    if body.get("tool") == "read_quote" and body.get("simulated"):
        text = ("محاكاة · " if ar else "Simulation · ") + text
    gate = body.get("gate")
    if not gate or gate["type"] in {"check", "source", "materials_check"}:
        return text_message(text)
    title = gate["title_ar"] if ar else gate["title"]
    code = gate["command_ar"] if ar else gate["command"]
    text += ("\n\nأو أرسل " if ar else "\n\nOr reply ") + code
    if len(text) > 1024 or len(title) > 20:
        return text_message(text)
    return {
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": text},
            "action": {"buttons": [{"type": "reply", "reply": {"id": gate["action"], "title": title}}]},
        },
    }
