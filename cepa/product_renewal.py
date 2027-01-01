"""A declaration renewal is a one-purpose evidence review.

A supplier can supply a statement or withdraw it. A passport edition is a
separate, explicit exporter decision. No quote, outreach mandate, supplier
role or permission for the linked shipment is created by this module.
"""
from __future__ import annotations

import base64
from datetime import timedelta
from hashlib import sha256
import json
from typing import Literal

from pydantic import Field

from cepa.models import SourceInput
from cepa import renewal_lots as lots

SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_renewals (
    owner TEXT NOT NULL, product TEXT NOT NULL, version INTEGER NOT NULL, id TEXT NOT NULL,
    case_id TEXT, scope TEXT NOT NULL,
    claim TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, route TEXT NOT NULL,
    applied INTEGER, accepted TEXT, PRIMARY KEY(owner,id), UNIQUE(owner,scope),
    FOREIGN KEY(owner,product,version) REFERENCES ob_versions(owner,product,version) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_renewal_replies (
    seq INTEGER PRIMARY KEY, owner TEXT NOT NULL, request_id TEXT NOT NULL, id TEXT NOT NULL,
    details TEXT NOT NULL, original BLOB NOT NULL, cover TEXT NOT NULL, prior TEXT NOT NULL,
    digest TEXT NOT NULL, UNIQUE(owner,id),
    FOREIGN KEY(owner,request_id) REFERENCES ob_renewals(owner,id) ON DELETE CASCADE
);
-- An accepted original belongs to the saved product. Removing just the
-- linked shipment retires uncommitted requests and their temporary replies.
CREATE TRIGGER IF NOT EXISTS ob_renewal_case_removed AFTER DELETE ON ob_cases BEGIN
    DELETE FROM ob_renewals WHERE owner=OLD.owner AND case_id=OLD.id AND state<>'applied';
END;
-- A grant cannot be transferred to a distinct product edition, including
-- scheduled revisions, signed shipment imports and outcome snapshots.
CREATE TRIGGER IF NOT EXISTS ob_renewal_new_version AFTER INSERT ON ob_versions BEGIN
    UPDATE ob_neg_grants SET retired=1
        WHERE owner=NEW.owner AND purpose='review' AND retired=0 AND scope_id IN (
            SELECT id FROM ob_renewals WHERE owner=NEW.owner AND product=NEW.product AND version<NEW.version
        );
END;
CREATE TRIGGER IF NOT EXISTS ob_renewal_deleted AFTER DELETE ON ob_renewals BEGIN
    DELETE FROM ob_neg_grants WHERE owner=OLD.owner AND scope_id=OLD.id AND purpose='review';
END;
"""


class Decision(SourceInput):
    alert: str = Field(min_length=4, max_length=80)
    basis: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: Literal[True]


class Request(Decision):
    supplier: str = Field(min_length=1, max_length=200)
    route: Literal["handset", "manual"]
    through: str = Field(min_length=10, max_length=10)


class File(Decision):
    text: str = Field(default="", max_length=5000)
    pdf: str = Field(default="", max_length=1500000)


class Acceptance(Decision):
    receipt: str = Field(min_length=4, max_length=80)
    reference: str = Field(min_length=2, max_length=96)
    expiry: str = Field(min_length=10, max_length=10)
    resolution: str = Field(default="", max_length=420)
    issuer_checked: Literal[True]
    lot_checked: Literal[True]


class GroupApproval(Decision):
    parts: list[Acceptance] = Field(min_length=1, max_length=20)


class Evidence(SourceInput):
    id: str = Field(min_length=4, max_length=80)
    product: str = Field(min_length=4, max_length=80)


def _hash(raw):
    return sha256(raw).hexdigest()


def _context(db, owner, alert, day):
    """Bind the proposal to a single, effective declaration, issuer and lot."""
    from cepa import passports
    from cepa.schedules import calendar_day

    if alert["kind"] != "declaration" or not alert.get("draft") or not alert.get("recipient"):
        return None
    p = passports._row(db, owner, alert["product"], alert["version"])
    if p["digest"] != alert["basis_digest"]:
        raise ValueError("The declaration no longer matches the recorded passport.")
    key = alert.get("case_id")
    case = None
    if key:
        linked = db.execute(
            """SELECT c.record,c.stage,r.paused,l.version FROM ob_cases c
          JOIN ob_product_cases l ON c.owner=l.owner AND c.id=l.case_id
          LEFT JOIN ob_runs r ON c.owner=r.owner AND c.id=r.case_id
          WHERE c.owner=? AND l.product=? AND c.id=?""",
            (owner, p["id"], key),
        ).fetchone()
        if not linked or linked["version"] != p["version"]:
            return None
        case = json.loads(linked["record"])
    body = json.loads(p["data"])
    s = body["shipment"]
    source = next((b for b in s["bom_lines"] if b["line_id"] == alert["line_id"]), None)
    if (
        not source
        or source["origin_country"] != "AE"
        or source["supplier_name"] != alert["recipient"]
        or source["declaration_expiry_date"] != alert["due"]
        or not source["declaration_expiry_date"]
    ):
        return None
    from cepa.declaration_handoff import contested

    # A diverging lot can also produce an alert on the detached catalogue
    # template. Retain its original signed material's dispute without
    # conferring the case's routing permission on that separate template.
    subject_case = case
    if not key and body.get("case_id"):
        original = db.execute(
            "SELECT record FROM ob_cases WHERE owner=? AND id=?", (owner, body["case_id"])
        ).fetchone()
        if original:
            subject_case = json.loads(original["record"])
    review_hold = contested(db, owner, subject_case, source["line_id"])
    if case and not review_hold:
        actual = next((b for b in case["shipment"]["bom_lines"] if b["line_id"] == source["line_id"]), None)
        if not actual or any(
            actual[k] != source[k]
            for k in (
                "supplier_name",
                "description",
                "hs_code",
                "source_reference",
                "origin_country",
                "declaration_expiry_date",
            )
        ):
            return None
    try:
        until = calendar_day(alert["due"])
    except ValueError:
        # The watch may be asking the exporter to clarify an illegible date.
        return None
    ship = case["shipment"] if case else s
    delivery = ship.get("expected_shipment_date") or (case or {}).get("ship_by")
    through = max([until + timedelta(days=1)] + ([calendar_day(delivery)] if delivery else []))
    source_data = dict(
        alert=alert,
        p=p,
        source=source,
        key=key,
        ship=ship,
        through=through,
        day=day,
        case=case,
        review_hold=review_hold,
        paused=bool(case and linked["paused"]),
        exercise=body["basis"] == "exercise" and s.get("sourcing_mode") == "exercise",
    )
    supply = lots.purchase(body, subject_case)
    if supply.get("line") == source["line_id"] and len(supply.get("supplier_ids", [])) > 1:
        needed, keep = lots.required(supply, max(through, day))
        parts = [_party(db, owner, **source_data, lot=lot) for lot in needed]
        return lots.group(supply, parts, keep)
    return _party(db, owner, **source_data)


def _party(
    db, owner, *, alert, p, source, key, ship, through, day, case, review_hold, paused, exercise, lot=None
):
    from cepa import business_clock, negotiation_store as ledger, ops_store as st, passports
    from cepa.suppliers import SIMULATED_SUPPLIERS

    provider = lot["name"] if lot else source["supplier_name"]
    simulated = {q.name: q.supplier_id for q in SIMULATED_SUPPLIERS if q.country == "AE"}
    sid = simulated.get(provider)
    local = bool(
        sid
        and case
        and business_clock.demo(owner)
        and exercise
        and case["original_shipment"].get("sourcing_mode") == "exercise"
        and (not lot or sid == lot["supplier_id"])
    )
    if lot:
        sid = lot["supplier_id"]
    elif not local:
        # A name, website or embedded string is never a routing address.
        sid = "PRIVATE-" + st.digest([owner, provider])[:16]
    claim = {
        "product": p["id"],
        "version": p["version"],
        "basis": p["digest"],
        "case": key,
        "line": source["line_id"],
        "supplier_id": sid,
        "supplier": provider,
        "expiry": alert["due"],
        "ref": source["source_reference"],
        "through": through.isoformat(),
        "draft": alert["draft"],
        "draft_ar": alert["draft_ar"],
        "sku": p["sku"],
    }
    if lot:
        claim.update(lot=lots.summary(lot), offer=lot["offer_hash"], ref=lot.get("declaration_ref"))
        en, ar = lots.instructions(lot)
        claim["draft"] += en
        claim["draft_ar"] += ar
    from cepa.evidence_scope import subject

    binding = subject(shipment=ship, line=claim["line"], supplier=sid, case=key, name=provider, sku=p["sku"])
    basis = st.digest(claim)
    # An expired alert and its earlier warning concern the SAME request.
    prior = db.execute("SELECT * FROM ob_renewals WHERE owner=? AND scope=?", (owner, basis)).fetchone()
    head = passports._row(db, owner, p["id"])
    if prior:
        _check_request(prior)
    stopped = bool(prior and key and ledger.stopped(db, key, prior["id"], sid))
    current = bool(
        p["monitored"]
        and head["version"] == p["version"]
        and head["effective"] <= day.isoformat()
        and alert["status"] in ("queued", "sent", "read")
        and not paused
        and not stopped
        and not (prior and prior["state"] in {"applied", "withdrawn", "review_route"})
    )
    if current:
        from cepa.product_watch import prefs

        current = bool(prefs(db, owner)["enabled"])
    return {
        "alert": alert,
        "claim": claim,
        "basis": basis,
        "row": p,
        "request": prior,
        "local": local,
        "available": current and not review_hold,
        # Before the exporter opens the correction, continue recording
        # replies against already-issued permissions, including withdrawals.
        "receive": current and (not review_hold or bool(case and case.get("seal_hash"))),
        "stopped": stopped,
        "review_hold": review_hold,
        "through": max(through, day),
        "binding": binding,
        "lot": lot,
        "day": day,
    }


def _check_request(request):
    from cepa import ops_store as st

    claim = json.loads(request["claim"])
    if (
        st.digest(claim) != request["scope"]
        or st.digest([request["owner"], request["id"], claim]) != request["digest"]
        or request["case_id"] != claim["case"]
        or request["product"] != claim["product"]
        or request["version"] != claim["version"]
    ):
        raise ValueError("The stored renewal no longer matches the original request.")
    return claim


def _resolve(db, owner, alert_id, day):
    from cepa import passports

    r = db.execute("SELECT * FROM ob_alerts WHERE owner=? AND id=?", (owner, alert_id)).fetchone()
    if not r:
        raise KeyError("Renewal alert unavailable.")
    passports._check_chain(db, owner, r["product"])
    alert = {**json.loads(r["notice"]), "id": r["id"], "product": r["product"], "status": r["status"]}
    result = _context(db, owner, alert, day)
    if not result:
        raise ValueError("The alert no longer identifies this supplier and active material.")
    return result


def _checked(db, owner, request):
    """An unreadable or changed later reply cannot revive an earlier positive document."""
    from cepa import ops_store as st

    if not request:
        return []
    _check_request(request)
    prior = request["digest"]
    records = []
    for row in db.execute(
        "SELECT * FROM ob_renewal_replies WHERE owner=? AND request_id=? ORDER BY seq", (owner, request["id"])
    ):
        info = json.loads(row["details"])
        if (
            prior != row["prior"]
            or st.digest([request["id"], row["id"], prior, info]) != row["digest"]
            or _hash(row["original"]) != info["file_hash"]
            or _hash(row["cover"].encode()) != info["cover_hash"]
        ):
            raise ValueError("Check the archived renewal evidence before relying on this record.")
        records.append({**info, "id": row["id"], "digest": row["digest"]})
        prior = row["digest"]
    last = db.execute(
        """SELECT event FROM ob_history WHERE owner=? AND topic='renewal_evidence'
             AND subject=? AND json_extract(event,'$.request')=? ORDER BY seq DESC LIMIT 1""",
        (owner, request["product"], request["id"]),
    ).fetchone()
    if (json.loads(last[0])["evidence"] if last else request["digest"]) != prior:
        raise ValueError("The recorded renewal response differs from the evidence journal.")
    return list(reversed(records))


def _snapshot(db, owner, context):
    request = context["request"]
    claim = context["claim"]
    results = _checked(db, owner, request)
    latest = results[0] if results else None
    status = "prepared" if not request else request["state"]
    if context["stopped"]:
        status = "withdrawn"
    if context["review_hold"] and status not in {"withdrawn", "applied"}:
        status = "review_route"
    if status == "waiting" and latest:
        status = latest["status"]
        if status == "review" and latest["valid_until"] < context["through"].isoformat():
            status = "expired"
    return {
        "basis": context["basis"],
        "state": status,
        "available": context["available"],
        "prompt": _prompt(context),
        "recipient": claim["supplier"],
        "lot": claim.get("lot"),
        "handset": context["local"],
        "through": context["through"].isoformat(),
        "route": request["route"] if request else None,
        "request": request["id"] if request else None,
        "records": results,
        "version": request["applied"] if request else None,
        "needs_resolution": any(r["status"] != "review" for r in results[1:]),
        "open_phone": bool(
            request
            and context["local"]
            and db.execute(
                """SELECT 1 FROM ob_neg_grants WHERE owner=? AND scope_id=? AND case_id=?
               AND retired=0 AND expires>unixepoch()""",
                (owner, request["id"], request["case_id"]),
            ).fetchone()
        ),
    }


def explanation(info):
    """Use the same decision and attribution for the diary, the alert and the passport."""
    state = info["state"]
    last = info["records"][0] if info["records"] else {}
    if state == "review_route":
        from cepa.declaration_handoff import NOTICE

        return list(NOTICE)
    if state == "withdrawn":
        return ["The supplier opted out. This request is closed.", "انسحب المورّد وأُغلق هذا الطلب."]
    if state == "applied":
        return [
            f"Renewed in product v{info['version']}. The old shipment still needs its own evidence check.",
            f"تم التجديد في الإصدار {info['version']}. ما زالت الشحنة السابقة تحتاج إلى فحص أدلتها.",
        ]
    if not info["available"] or state == "paused":
        return [
            "This request is inactive. Check monitoring and the current version.",
            "الطلب غير نشط. راجع إعدادات المتابعة والإصدار الحالي.",
        ]
    if state == "review":
        ref = f"{last['reference']} · {last['valid_until']}"
        return [
            f"Received {ref}. Check the original, issuer, lot and site before approving a new product version.",
            f"وصل المستند {ref}. افحص الأصل والجهة المصدرة والدفعة والموقع قبل اعتماد إصدار جديد للمنتج.",
        ]
    if state == "conflict":
        from cepa.evidence_scope import explanation

        if fields := explanation(last["conflicts"]):
            return list(fields)
        return [
            "The latest reply conflicts with the request. Obtain a corrected original.",
            "يتعارض آخر رد مع الطلب. اطلب مستندًا أصليًا مصححًا.",
        ]
    if state == "incomplete":
        if "lot_amount" in last["missing"] or "issuer" in last["missing"]:
            return [
                "The original must name this supplier and state the exact quantity and unit for their share.",
                "يجب أن يذكر الأصل هذا المورّد والكمية الدقيقة ووحدة حصته.",
            ]
        if any(x in last["missing"] for x in ("storage_limit", "reply_limit")):
            return [
                "Evidence limit reached. This request is on hold. Check the sources before a separate revision.",
                "تم بلوغ حد الأدلة وتوقّف الطلب. افحص المستندات قبل إعداد إصدار مستقل.",
            ]
        return [
            "The latest reply is incomplete. Ask for a single complete declaration.",
            "الرد الأخير ناقص. اطلب إقرارًا واحدًا كاملًا.",
        ]
    if state == "expired":
        return [
            "The replacement no longer covers the required date.",
            "انتهت صلاحية الإقرار البديل قبل التاريخ المطلوب.",
        ]
    if state == "waiting":
        if info["route"] == "manual":
            return [
                "Manual handoff approved. Add the supplier’s original in Passports. No message was sent by OriginBridge.",
                "تم اعتماد التسليم اليدوي. أضف مستند المورّد في الجوازات. لم يرسل النظام رسالة.",
            ]
        if info["open_phone"]:
            return [
                "Waiting on the local supplier handset. No external message was sent.",
                "بانتظار رد المورّد على الهاتف المحلي. لم تُرسل رسالة خارجية.",
            ]
        return [
            "The local link has expired. Recheck the request before opening a replacement.",
            "انتهت صلاحية الرابط المحلي. راجع الطلب قبل فتح رابط جديد.",
        ]
    return [
        "I prepared a private renewal draft. Review the recipient and source in Passports before any handoff.",
        "أعددت مسودة تجديد خاصة. راجع المستلم والمصدر في الجوازات قبل الإرسال.",
    ]


def enrich(db, owner, day, alerts):
    for item in alerts:
        if item["kind"] != "declaration":
            continue
        context = _context(db, owner, item, day)
        if not context:
            continue
        if "parts" in context:
            parts = []
            for part in context["parts"]:
                snap = _snapshot(db, owner, part)
                snap["explanation"] = explanation(snap)
                parts.append(snap)
            info = item["renewal"] = lots.composite(context, parts)
        elif context["available"] or context["request"] or context["review_hold"]:
            info = item["renewal"] = _snapshot(db, owner, context)
            info["explanation"] = explanation(info)
        else:
            continue
        if info["request"] or "parts" in context or context.get("review_hold"):
            item["action"], item["action_ar"] = info["explanation"]
    return alerts


def _prompt(context):
    q = context["claim"]
    end = context["through"].isoformat()
    return {
        "workflow": "renewal",
        "en": q["draft"] + f" Include a document reference, page, manufacturing country and valid-until date "
        f"(YYYY-MM-DD), covering at least {end}. Reply with one signed statement in text or a searchable PDF.",
        "ar": q["draft_ar"] + f" أدرج مرجع المستند والصفحة وبلد التصنيع وتاريخ الانتهاء بصيغة YYYY-MM-DD "
        f"على أن يغطي {end} على الأقل. أرسل إقرارًا موقّعًا كنص أو ملف PDF قابل للبحث.",
    }


def _open(db, owner, context, req):
    from cepa import negotiation_store as ledger, ops_store as st

    claim = context["claim"]
    if req.through != context["through"].isoformat():
        raise PermissionError("The coverage date changed. Read the proposed request again.")
    if req.supplier != claim["supplier"] or (req.route == "handset" and not context["local"]):
        raise PermissionError(
            "Review the exact recipient and channel. Only fictional handsets can be linked locally."
        )
    prior = context["request"]
    key = claim["case"]
    if prior:
        rid = prior["id"]
        ledger.retire(db, owner=owner, case_id=key, scope_id=rid)
        db.execute(
            "UPDATE ob_renewals SET state='waiting',route=? WHERE owner=? AND id=?", (req.route, owner, rid)
        )
    else:
        rid = st.identity("RN")
        db.execute(
            """INSERT INTO ob_renewals(owner,product,version,id,case_id,scope,claim,digest,state,route)
                      VALUES(?,?,?,?,?,?,?,?,'waiting',?)""",
            (
                owner,
                claim["product"],
                claim["version"],
                rid,
                key,
                context["basis"],
                st.canonical(claim),
                st.digest([owner, rid, claim]),
                req.route,
            ),
        )
    prompt = _prompt(context)
    st.record(
        db,
        owner,
        "renewal_approved",
        {
            "name": claim["sku"],
            "request": rid,
            "tool": req.route,
            "evidence": context["basis"],
            "line": claim["line"],
            "prompt": st.digest(prompt),
        },
        subject=claim["product"],
    )
    output = {"request": rid, "prompt": prompt, "route": req.route}
    if req.route == "handset":
        from cepa.review_conversation import clean_text

        clean_text(prompt["en"])
        clean_text(prompt["ar"])
        output["handset"] = ledger.grant(
            db,
            owner=owner,
            case_id=key,
            sid=claim["supplier_id"],
            purpose="review",
            scope_id=rid,
            prompt=prompt,
        )
        output["sensitive"] = True
    return output


def _phone_context(db, grant, day):
    """Map an approved supplier review grant back to its exact active alert."""
    from cepa import ops_store as st, passports

    request = db.execute(
        "SELECT * FROM ob_renewals WHERE owner=? AND id=? AND case_id=?",
        (grant["owner"], grant["scope_id"], grant["case_id"]),
    ).fetchone()
    if not request or request["state"] != "waiting" or request["route"] != "handset":
        raise PermissionError("This renewal request is no longer open.")
    claim = _check_request(request)
    if claim["supplier_id"] != grant["supplier"] or grant["purpose"] != "review":
        raise PermissionError("The grant does not cover this supplier.")
    approved = db.execute(
        """SELECT event FROM ob_history WHERE owner=? AND subject=? AND topic='renewal_approved'
         AND json_extract(event,'$.request')=? ORDER BY seq DESC LIMIT 1""",
        (request["owner"], request["product"], request["id"]),
    ).fetchone()
    if not approved or json.loads(approved["event"])["prompt"] != st.digest(json.loads(grant["prompt"])):
        raise PermissionError("The evidence request differs from the approved draft.")
    passports._check_chain(db, request["owner"], request["product"])
    rows = db.execute(
        """SELECT * FROM ob_alerts WHERE owner=? AND product=? AND status IN ('queued','sent','read')
              ORDER BY created DESC""",
        (grant["owner"], claim["product"]),
    ).fetchall()
    for row in rows:
        item = {
            **json.loads(row["notice"]),
            "id": row["id"],
            "product": row["product"],
            "status": row["status"],
        }
        if item.get("line_id") != claim["line"] or item.get("case_id") != claim["case"]:
            continue
        context = _context(db, request["owner"], item, day)
        if not context:
            continue
        for part in context.get("parts", [context]):
            if part["local"] and part["basis"] == request["scope"]:
                return part
    raise PermissionError("This renewal alert has changed or closed.")


def paused(db, grant, day):
    return not _phone_context(db, grant, day)["receive"]


def _retire(db, owner, req, *, state):
    from cepa import negotiation_store as ledger, ops_store as st

    _check_request(req)
    ledger.retire(db, owner=owner, case_id=req["case_id"], scope_id=req["id"])
    db.execute("UPDATE ob_renewals SET state=? WHERE owner=? AND id=?", (state, owner, req["id"]))
    st.record(
        db,
        owner,
        "renewal_closed",
        {"request": req["id"], "status": state, "tool": "renewal"},
        subject=req["product"],
    )


def pause(db, owner, *, product=None, alert=None):
    """Stopping a watch must not leave a reusable private link behind."""
    if alert:
        entry = db.execute(
            "SELECT product,notice FROM ob_alerts WHERE owner=? AND id=?", (owner, alert)
        ).fetchone()
        if not entry or json.loads(entry["notice"])["kind"] != "declaration":
            return
        product = entry["product"]
    rows = db.execute(
        """SELECT * FROM ob_renewals WHERE owner=? AND state='waiting'
                       AND (? IS NULL OR product=?)""",
        (owner, product, product),
    ).fetchall()
    for item in rows:
        if alert:
            facts = json.loads(entry["notice"])
            saved = _check_request(item)
            if (facts["line_id"], facts["version"], facts["case_id"]) != (
                saved["line"],
                saved["version"],
                saved["case"],
            ):
                continue
        _retire(db, owner, item, state="paused")


def _feedback(info):
    from cepa.evidence_scope import explanation

    if detail := explanation(info["conflicts"]):
        return {"en": detail[0], "ar": detail[1]}
    if {"issuer", "lot_amount", "quantity_unit", "quantity", "quantity_conflict"}.intersection(
        info["missing"] + info["conflicts"]
    ):
        return {
            "en": "Send one new signed original naming your company and the exact quantity and unit for your share.",
            "ar": "أرسل مستندًا أصليًا جديدًا موقّعًا يذكر اسم شركتك والكمية الدقيقة ووحدة حصتك.",
        }
    if "reply_limit" in info["missing"] or "storage_limit" in info["missing"]:
        return {
            "en": "This request has reached its evidence limit. Please ask the exporter to review the file.",
            "ar": "تم بلوغ الحد المسموح للأدلة. يُرجى طلب مراجعة الملف من المصدّر.",
        }
    if info["status"] == "conflict":
        return {
            "en": "The evidence conflicts with the request. Clarify the product, origin, validity and unchanged terms in one new declaration.",
            "ar": "يوجد تعارض مع الطلب. وضّح المنتج والمنشأ والصلاحية وبقاء الشروط في إقرار جديد واحد.",
        }
    if info["status"] != "review":
        return {
            "en": "I still need a signed declaration with the material ID, manufacturing country, reference, page and valid-until date.",
            "ar": "ما زلت بحاجة إلى إقرار موقّع يشمل رقم المادة وبلد التصنيع والمرجع والصفحة وتاريخ انتهاء الصلاحية.",
        }
    return {
        "en": "Received for the exporter’s checks. No order or approval has been issued.",
        "ar": "استلمت المستند لفحصه من المصدّر. لم يصدر طلب شراء أو اعتماد.",
    }


def _notify(db, owner, context, info):
    from cepa import channel_store

    key = context["claim"]["case"]
    if not key or not channel_store.run(db, owner, key):
        return
    record = db.execute(
        "SELECT json_array_length(record,'$.events') FROM ob_cases WHERE owner=? AND id=?", (owner, key)
    ).fetchone()
    if not record:
        return
    from cepa.product_watch import prefs

    if not prefs(db, owner)["chat"]:
        return
    alert = context["alert"]
    q = context["claim"]
    label = f"{q['sku']} · {q['line']} · {q['supplier']}"
    if info["status"] == "review":
        en = f"Reference {info['reference']} · expires {info['valid_until']}. Check the original, issuer, lot and production site."
        ar = f"المرجع {info['reference']} · ينتهي في {info['valid_until']}. راجع الأصل والجهة المصدرة والدفعة وموقع التصنيع."
    elif info["status"] == "conflict":
        answer = _feedback(info)
        en, ar = answer["en"], answer["ar"]
    else:
        en = "The declaration is incomplete. Ask for all required information in one original."
        ar = "الإقرار ناقص. اطلب جميع البيانات المطلوبة في مستند أصلي واحد."
    intro = "Exercise · " if alert.get("simulated") else ""
    intro_ar = "محاكاة · " if alert.get("simulated") else ""
    # Diary message only. This grant has no provider messaging rights.
    channel_store.record(
        db,
        owner,
        key,
        "agent",
        {
            "tool": "renewal",
            "alert_id": alert["id"],
            "passport_id": q["product"],
            "shipment": key[-8:],
            "revision": record[0],
            "en": f"{intro}{label}\n{en} The passport is unchanged.",
            "ar": f"{intro_ar}{label}\n{ar} لم يتغير الجواز.",
        },
        deliver=False,
    )


def _store(db, owner, context, *, text, pdf, issue, via):
    from cepa import ops_store as st, review_intake as intake
    from cepa.case_store import utc_now
    from cepa.quotes import MAX_QUOTE

    request = context["request"]
    if not request or request["state"] != "waiting" or request["route"] != via or not context["receive"]:
        raise PermissionError(
            "Open this precise request for the selected channel before submitting evidence."
        )
    claim = context["claim"]
    earlier = _checked(db, owner, request)
    if len(earlier) >= 48:
        if earlier[0]["missing"] == ["reply_limit"]:
            return {
                "receipt": earlier[0]["id"],
                "duplicate": True,
                "supplier_feedback": _feedback(earlier[0]),
            }
        issue = "reply_limit"
    elif pdf and len(pdf) > MAX_QUOTE:
        issue = "over_limit"
    elif sum(r["size"] for r in earlier) + len(pdf or b"") + len(text.encode()) > intake.MAX_BYTES:
        issue = "storage_limit"
    raw = b""
    cover = ""
    if not issue:
        try:
            info, raw = intake.inspect_declaration(
                text=text,
                pdf_bytes=pdf,
                supplier_id=claim["supplier_id"],
                case_id=claim["case"],
                line=claim["line"],
                quote=None,
                minimum_date=context["through"],
                binding=context["binding"],
                day=context["day"],
                renewal_lot=context["lot"],
            )
            cover = text if pdf else ""
            if (
                info.get("reference")
                and info["reference"].casefold() in (claim["ref"] or "").casefold().split()
            ):
                info["status"] = "conflict"
                info["conflicts"].append("old_reference")
        except (ValueError, TypeError, OSError, IndexError):
            issue = "unreadable"
    if issue:
        # A replacement attempt puts older positive evidence on hold even
        # when unsafe bytes cannot be retained. Retain the attempt hash.
        info = {
            "source": "unavailable",
            "sha256": _hash(pdf or text.encode()),
            "reference": None,
            "page": None,
            "valid_until": None,
            "received_at": utc_now(),
            "status": "incomplete",
            "missing": [issue],
            "conflicts": [],
            "verified_by_issuer": False,
            "line_id": claim["line"],
            "supplier_id": claim["supplier_id"],
        }
    info.update(
        via=via, file_hash=_hash(raw), cover_hash=_hash(cover.encode()), size=len(raw) + len(cover.encode())
    )
    if (
        earlier
        and earlier[0]["sha256"] == info["sha256"]
        and earlier[0]["cover_hash"] == info["cover_hash"]
        and earlier[0]["status"] == info["status"]
        and earlier[0]["missing"] == info["missing"]
    ):
        return {"receipt": earlier[0]["id"], "duplicate": True, "supplier_feedback": _feedback(earlier[0])}
    if any(info["sha256"] == r["sha256"] for r in earlier) and info["status"] == "review":
        info["status"] = "conflict"
        info["conflicts"].append("superseded")
    prior = earlier[0]["digest"] if earlier else request["digest"]
    rid = st.identity("RC")
    seal = st.digest([request["id"], rid, prior, info])
    db.execute(
        """INSERT INTO ob_renewal_replies(owner,request_id,id,details,original,cover,prior,digest)
                  VALUES(?,?,?,?,?,?,?,?)""",
        (owner, request["id"], rid, st.canonical(info), raw, cover, prior, seal),
    )
    st.record(
        db,
        owner,
        "renewal_evidence",
        {
            "request": request["id"],
            "name": claim["sku"],
            "tool": "renewal",
            "evidence": seal,
            "status": info["status"],
        },
        subject=request["product"],
    )
    _notify(db, owner, context, info)
    return {"receipt": rid, "status": info["status"], "supplier_feedback": _feedback(info)}


def supplier_response(db, grant, day, *, text, pdf_bytes=None, problem=None):
    """An already validated, isolated supplier grant. Never called with an address."""
    owner = grant["owner"]
    if problem == "withdrawn":
        req = db.execute(
            "SELECT * FROM ob_renewals WHERE owner=? AND id=? AND case_id=?",
            (owner, grant["scope_id"], grant["case_id"]),
        ).fetchone()
        if req and req["state"] == "waiting":
            _retire(db, owner, req, state="withdrawn")
        return {"closed": True}
    return _store(
        db, owner, _phone_context(db, grant, day), text=text, pdf=pdf_bytes, issue=problem, via="handset"
    )


def _approval(db, owner, context, req, day):
    if not context["available"] or not req.confirmed or not req.issuer_checked or not req.lot_checked:
        raise PermissionError("Check each active source and your authority to renew it.")
    claim = context["claim"]
    request = context["request"]
    if not request or request["state"] != "waiting":
        raise PermissionError("Review an open renewal before changing a product.")
    info = _snapshot(db, owner, context)
    if info["state"] != "review" or not info["records"]:
        raise PermissionError("Resolve the latest evidence hold before renewing this line.")
    entry = info["records"][0]
    # Re-parse retained bytes under current constraints. This also protects
    # proposals received under an older release or before a lot link changed.
    from cepa.review_intake import inspect_declaration

    _, source = evidence(db, owner, Evidence(product=claim["product"], id=entry["id"]))
    pdf = entry["source"] == "supplier_pdf"
    checked, _ = inspect_declaration(
        text=source["cover"] if pdf else source["original"].decode("utf-8"),
        pdf_bytes=source["original"] if pdf else None,
        supplier_id=claim["supplier_id"],
        case_id=claim["case"],
        line=claim["line"],
        quote=None,
        minimum_date=context["through"],
        binding=context["binding"],
        renewal_lot=context["lot"],
        day=day,
    )
    if checked["status"] != "review" or any(
        entry.get(k) != v for k, v in checked.items() if k != "received_at"
    ):
        raise PermissionError("Reconcile the original with the active shipment, supplier and material.")
    if (
        req.receipt != entry["id"]
        or req.reference.strip() != entry["reference"]
        or req.expiry != entry["valid_until"]
    ):
        raise PermissionError("Confirm the reference and expiry from the latest original.")
    explanation = " ".join(req.resolution.split())
    if info["needs_resolution"] and len(explanation) < 18:
        raise PermissionError(
            "Explain how the earlier conflicts were settled before accepting this replacement."
        )
    from cepa.review_conversation import clean_text

    if explanation:
        clean_text(explanation)
    return {"claim": claim, "request": request, "entry": entry, "resolution": explanation}


def _accept(db, owner, context, req, day):
    from cepa import passports, ops_store as st

    supply = None
    if "parts" in context:
        items = context["parts"]
        if (
            not items
            or not isinstance(req, GroupApproval)
            or len(req.parts) != len(items)
            or any(
                step.alert != req.alert or step.basis != part["basis"] for step, part in zip(req.parts, items)
            )
        ):
            raise PermissionError("Review every required share for this material.")
        approvals = [_approval(db, owner, part, step, day) for part, step in zip(items, req.parts)]
        supply, expires = lots.renewed(context["supply"], approvals)
        context = items[0]
    else:
        if not isinstance(req, Acceptance) or context["lot"]:
            raise PermissionError("Check the required purchase allocations.")
        approvals = [_approval(db, owner, context, req, day)]
    claim = context["claim"]
    body = json.loads(context["row"]["data"])
    shipment = body["shipment"]
    material = next(b for b in shipment["bom_lines"] if b["line_id"] == claim["line"])
    if supply:
        shown = " · ".join(r["declaration_ref"] for r in supply["lots"])
        refs = " · ".join(
            f"{r['supplier_id']} {r['quantity']} {r['unit']} {r['declaration_ref']} p{r['declaration_page'] or '?'}"
            for r in supply["lots"]
        )
        material["source_reference"] = f"Split declarations · {refs} · SHA256 {st.digest(supply)}"
        material["declaration_expiry_date"] = expires
    else:
        request = approvals[0]["request"]
        entry = approvals[0]["entry"]
        shown = entry["reference"]
        material["source_reference"] = (
            f"Renewal {request['id']} · {entry['reference']} · p{entry['page']} · "
            f"SHA256 {entry['file_hash']}"
        )
        material["declaration_expiry_date"] = entry["valid_until"]
    material["origin_verified"] = True
    # The original shipment and any signed pack remain attached to the
    # original version. The new evidence belongs to a fresh product edition.
    review = passports.Revision(
        product=claim["product"],
        version=claim["version"],
        shipment=shipment,
        effective=day.isoformat(),
        confirmed=True,
        variant=body["variant"],
        description=body["description"],
        reason=f"Declaration renewal · {claim['line']} · {shown}"[:320],
        components=body["opportunity"]["components"],
    )
    version = passports.revise(db, owner, review, day, renewed_supply=supply)
    for approval in approvals:
        _archive_decision(db, owner, version, **approval)
    return {**version, "linked_shipment_changed": False}


def _archive_decision(db, owner, version, *, request, claim, entry, resolution):
    from cepa import ops_store as st

    accepted = {
        "receipt": entry["id"],
        "evidence": entry["digest"],
        "issuer_and_lot_checked": True,
        "resolution": resolution,
        "version": version["version"],
        "basis": claim["basis"],
    }
    db.execute(
        "UPDATE ob_renewals SET applied=?,accepted=? WHERE owner=? AND id=?",
        (version["version"], st.canonical(accepted), owner, request["id"]),
    )
    _retire(db, owner, request, state="applied")
    st.record(
        db,
        owner,
        "renewal_applied",
        {
            "name": claim["sku"],
            "request": request["id"],
            "version": version["version"],
            "tool": "renewal",
            "evidence": st.digest(accepted),
        },
        subject=claim["product"],
    )


def archives(db, owner, product):
    from cepa import ops_store as st

    entries = []
    for request in db.execute(
        """SELECT * FROM ob_renewals WHERE owner=? AND product=? AND state='applied'
                                ORDER BY applied DESC""",
        (owner, product),
    ):
        claim = _check_request(request)
        decision = json.loads(request["accepted"])
        verified = db.execute(
            """SELECT event FROM ob_history WHERE owner=? AND subject=? AND topic='renewal_applied'
                         AND json_extract(event,'$.request')=?""",
            (owner, product, request["id"]),
        ).fetchone()
        if (
            not verified
            or st.digest(decision) != json.loads(verified["event"])["evidence"]
            or (
                decision["basis"] != claim["basis"]
                or decision["version"] != request["applied"]
                or request["applied"] != claim["version"] + 1
            )
        ):
            raise ValueError("Check the approved edition against its private journal.")
        responses = _checked(db, owner, request)
        if not responses or responses[0]["digest"] != decision["evidence"]:
            raise ValueError("Renewal evidence is inconsistent.")
        entries.append(
            {
                **decision,
                "id": request["id"],
                "line": claim["line"],
                "supplier": claim["supplier"],
                "lot": claim.get("lot"),
                "from": claim["version"],
                "records": responses,
            }
        )
    return entries


def evidence(db, owner, req):
    row = db.execute(
        """SELECT a.* FROM ob_renewals a JOIN ob_renewal_replies r
        ON r.owner=a.owner AND r.request_id=a.id WHERE a.owner=? AND a.product=? AND r.id=?""",
        (owner, req.product, req.id),
    ).fetchone()
    if not row:
        raise KeyError("Renewal evidence unavailable.")
    records = _checked(db, owner, row)
    record = next(i for i in records if i["id"] == req.id)
    original = db.execute(
        """SELECT original,cover FROM ob_renewal_replies WHERE owner=? AND id=?""", (owner, req.id)
    ).fetchone()
    if not original["original"]:
        raise ValueError("There is no readable file for this response.")
    # Use the owner-only read endpoint for large attachments. Never cache raw
    # bytes inside idempotency receipts or expose files to supplier handsets.
    return record, original


def command(db, owner, action, payload, day):
    kinds = {
        "renew_open": Request,
        "renew_file": File,
        "renew_pause": Decision,
        "renew_accept": Acceptance,
        "renew_group": GroupApproval,
    }
    if action not in kinds:
        raise ValueError("Unknown renewal decision.")
    fields = ["confirmed"] + (["issuer_checked", "lot_checked"] if action == "renew_accept" else [])
    if any(payload.get(k) is not True for k in fields):
        raise PermissionError("Check the request and explicitly confirm this decision.")
    if (
        action == "renew_group"
        and isinstance(payload.get("parts"), list)
        and any(
            not isinstance(part, dict)
            or any(part.get(k) is not True for k in ("confirmed", "issuer_checked", "lot_checked"))
            for part in payload["parts"]
        )
    ):
        raise PermissionError("Confirm every supplier, issuer and share before saving.")
    req = kinds[action].model_validate(payload)
    context = _resolve(db, owner, req.alert, day)
    if action == "renew_group":
        if "parts" not in context or req.basis != context["basis"]:
            raise PermissionError("Recheck the current split order.")
        return _accept(db, owner, context, req, day)
    if "parts" in context:
        part = next((r for r in context["parts"] if req.basis == r["basis"]), None)
        if not part or action == "renew_accept":
            raise PermissionError("Review each supplier separately before renewing the material.")
        context = part
    if req.basis != context["basis"]:
        raise PermissionError("Check the current request before proceeding.")
    if action == "renew_pause":
        if context["request"] and context["request"]["state"] == "waiting":
            _retire(db, owner, context["request"], state="paused")
        return {"paused": True}
    if not context["available"]:
        raise PermissionError("Check the current active passport, monitoring and supplier permissions.")
    if action == "renew_open":
        return _open(db, owner, context, req)
    if action == "renew_accept":
        return _accept(db, owner, context, req, day)
    if not req.text.strip() and not req.pdf:
        raise ValueError("Enter the exact supplier message or a readable PDF.")
    try:
        raw = base64.b64decode(req.pdf, validate=True) if req.pdf else None
    except ValueError:
        raw = b""
    return _store(
        db,
        owner,
        context,
        text=req.text,
        pdf=raw,
        issue="unreadable" if req.pdf and not raw else None,
        via="manual",
    )
