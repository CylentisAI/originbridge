"""One permission boundary for the guest desk, exporter, local supplier route and MCP tools."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, ValidationError

from cepa import business_clock, review_remediation as remedy, review_store as store
from cepa.case_store import InvalidStateTransitionError, PermissionGateError, get_case, transaction, utc_now
from cepa.models import SourceInput
from cepa.review_conversation import clean_text, explain, normalized
from cepa.review_evidence import calculate, compare, evidence, review_draft, verified_edition, verify_release
from cepa.review_sources import directory
from cepa.schedules import as_of_today

Role = Literal["chamber", "origin", "calculation"]


class Preview(SourceInput):
    role: Role
    version: int = Field(ge=1, le=10)


class Invite(SourceInput):
    role: Role
    name: str = Field(min_length=2, max_length=80)
    purpose: Literal["invoice_check", "origin_check", "professional_audit"]
    challenge: bool
    minutes: int = Field(ge=5, le=1440)
    versions: list[int] = Field(min_length=1, max_length=10)
    confirmed: bool
    share_costs: bool = False


class GrantAction(SourceInput):
    grant_id: str = Field(pattern=r"^[A-F0-9]{20}$")
    confirmed: bool


class Release(GrantAction):
    version: int = Field(ge=1, le=10)
    share_costs: bool = False


_ACTIONS = {"preview": Preview, "grant": Invite, "extend": Release, "revoke": GrantAction}
_PURPOSE = {"chamber": "invoice_check", "origin": "origin_check", "calculation": "professional_audit"}


def _same(case, owner):
    if not case:
        raise ValueError("Select a shipment with a signed edition.")
    current = get_case(case["case_id"], owner=owner)
    if current["revision"] != case["revision"]:
        raise InvalidStateTransitionError("Refresh this shipment. Its evidence has changed.")
    return current


def _check_costs(request, role):
    if (role == "calculation") != request.share_costs:
        raise PermissionGateError("Confirm disclosure of cost and duty inputs only for a calculation review.")


def view(tab, *, owner, case, passports, day):
    result = {"corridors": directory(), "demo": business_clock.demo(owner), "day": day.isoformat(),
              "editions": [], "grants": [], "requests": [], "history": []}
    if not case:
        return result
    with transaction(write=True) as db:
        store.init(db)
        current = _same(case, owner)
        key = current["case_id"]
        result.update(
            editions=[{"version": version, "seal": seal,
                       "verify_url": f"/verify/{key}?seal={seal}",
                       "current": current["has_pack"] and version == current["version"]}
                      for version, seal in sorted(store.available(current).items(), reverse=True)],
            grants=store.grants(db, owner, key),
            requests=[remedy.details(db, owner, current, day, item)
                      for item in store.issues(db, owner=owner, case_id=key)],
            history=store.trail(db, owner, key))
    return result


def history(*, owner, case_id):
    """Limited progress for an owner-bound passport, excluding notes, prices and evidence bodies."""
    with transaction(write=True) as db:
        store.init(db)
        case = get_case(case_id, owner=owner)
        return [remedy.projection(row, case) for row in store.issues(db, owner=owner, case_id=case_id)]


def command(tab, action, payload, *, owner, case, passports, day):
    with transaction(write=True) as db:
        store.init(db)
        current = _same(case, owner)
        key = current["case_id"]
        try:
            if action in remedy.ACTIONS:
                return remedy.apply(db, owner, current, day, action, payload)
            if action == "audit" and not payload:
                return {"events": store.trail(db, owner, key, full=True)}
            if action not in _ACTIONS:
                raise ValueError("Choose an available review action.")
            req = _ACTIONS[action].model_validate(payload)
        except ValidationError:
            raise ValueError("Check the role, edition and review fields.") from None
        if action == "preview":
            seal = store.available(current).get(req.version)
            if not seal:
                raise InvalidStateTransitionError("Select a signed edition.")
            return evidence(verified_edition(owner=owner, case_id=key, version=req.version,
                                             seal=seal, role=req.role))
        if not req.confirmed:
            raise PermissionGateError("Confirm the exact disclosure or withdrawal.")
        if action == "grant":
            _check_costs(req, req.role)
            if _PURPOSE[req.role] != req.purpose or len(set(req.versions)) != len(req.versions):
                raise ValueError("Check the review purpose and edition selection.")
            name = clean_text(req.name)
            if len(name) < 2:
                raise ValueError("Name the intended reviewer.")
            return store.issue_grant(db, owner=owner, case=current, name=name, role=req.role, purpose=req.purpose,
                                     challenge=req.challenge, minutes=req.minutes, versions=req.versions)
        grant = store.by_owner(db, owner=owner, case_id=key, grant_id=req.grant_id)
        if action == "extend":
            _check_costs(req, grant["role"])
            return store.extend(db, grant=grant, case=current, version=req.version)
        return store.revoke(db, grant)


def grant_scope(token):
    with transaction(write=True) as db:
        store.init(db)
        return store.resolve(db, token)["role"]


def _summary(db, grant, day):
    owner, key = grant["owner"], grant["case_id"]
    current = get_case(key, owner=owner)
    items = store.issues(db, owner=owner, case_id=key, grant_id=grant["id"])
    return {"grant": store.summary(grant), "day": day.isoformat(),
            "requests": [remedy.projection(item, current, guest=grant)
                         for item in items if str(item["version"]) in grant["editions"]]}


def _impact(edition, check, line):
    """Owner-only triage. A reviewer never gets an implicit upgrade to calculation access."""
    expanded = {**edition, "role": "calculation"}
    source = next((d for d in edition["copy"]["documents"] if d["id"] == check["source"]), {})
    details = {"source": source.get("reference"), "page": check.get("page"), "field": check.get("field"),
               "resolution": check["hint"], "calculation": None}
    if edition["copy"]["scope"] == "chamber":
        return details
    fields = evidence(expanded)
    if line:
        entry = next((r for r in fields["materials"] if r["line_id"] == line), None)
        if entry:
            locator = entry["evidence"]
            details.update(source=locator.get("reference"), page=locator.get("page"), field=locator["location"],
                           sha256=locator.get("sha256"), valid_to=locator.get("valid_to"), basis=locator.get("basis"))
            if entry["treatment"] == "originating":
                try:
                    result = calculate(expanded, {"kind": "reject_origin", "line_id": line})
                except (InvalidStateTransitionError, ValueError):
                    details["recalculation_unavailable"] = True
                else:
                    before, after = result["before"], result["after"]
                    details["calculation"] = {
                        "mode": result["mode"], "change": result["change"],
                        "before": before.get("rvc"), "after": after.get("rvc"),
                        "verdict": after["verdict"], "math_passed": after["math_passed"],
                        "shift": after["shift"], "remaining": after["unresolved"],
                        "rule": before["rule"]["psr_rule_code"], "citation": before["rule"]["treaty_citation"],
                        "previous_conditional_exposure_aed": result["previous_conditional_exposure_aed"],
                        "duty_payer": before["economics"]["duty_payer"],
                        "comparison_basis": before["economics"].get("comparison_basis"),
                        "conditional_duty_difference_aed": after["economics"]["conditional_duty_difference_aed"],
                        "conditional_seller_saving_aed": after["economics"]["conditional_seller_saving_aed"],
                        "conditional_buyer_saving_aed": after["economics"]["conditional_buyer_saving_aed"],
                    }
    return details


def _determine(db, grant, edition, data):
    if not grant["challenge"]:
        raise PermissionGateError("This grant only permits inspection.")
    case = get_case(grant["case_id"], owner=grant["owner"])
    prior = store.prior(db, grant, data)
    if prior:
        return {"request": remedy.projection(prior, case, guest=grant), "replayed": True}
    copy = edition["copy"]
    checks = {row["id"]: row for row in copy["checks"]}
    item, line = data["item"], data.get("line_id")
    if data["copy_sha256"] != edition["integrity"]["copy_sha256"] or item not in checks:
        raise PermissionGateError("Select a check in this signed copy.")
    if item == "declaration":
        target = copy.get("change", {}).get("line")
        if not target or line not in {None, target}:
            raise PermissionGateError("Use the supplier declaration for the shared input.")
        line = target
    elif line is not None:
        if item not in {"production", "materials"} or line not in {
                r["line_id"] for r in evidence(edition).get("materials", [])}:
            raise PermissionGateError("That check cannot reference this input.")
    decision = data["decision"]
    previous = None
    if data.get("responds_to"):
        previous = store.issue(db, grant["owner"], grant["case_id"], data["responds_to"])
        if (decision != "satisfied" or previous["grant_id"] != grant["id"] or previous.get("answered_by")
                or previous["decision"] == "satisfied" or previous["item"] != item or previous["line_id"] != line
                or str(previous["version"]) not in grant["editions"] or previous["version"] >= data["version"]
                or case["version"] != data["version"] or not case["has_pack"]):
            raise PermissionGateError("Choose your own matching earlier finding and the current signed edition.")
        compare(store.edition(grant, previous["version"]), edition)
    if decision != "satisfied":
        if (not case["has_pack"] or case["version"] != data["version"] or case["seal_hash"] != edition["seal"]
                or case["version"] >= 10):
            raise InvalidStateTransitionError("A correction requires a current signed copy with a successor available.")
        for existing in store.issues(db, owner=grant["owner"], case_id=grant["case_id"], grant_id=grant["id"]):
            if (existing["version"] == data["version"] and existing["item"] == item
                    and existing["line_id"] == line and existing["status"] == "requested"):
                raise InvalidStateTransitionError("This check already has a pending determination.")
    note = clean_text(data["note"])
    if len(note) < 3:
        raise ValueError("Describe the finding and request in plain text.")
    created = utc_now()
    issue = {"id": store.identity(), "version": data["version"], "copy_sha256": data["copy_sha256"],
             "grant_id": grant["id"], "item": item, "line_id": line, "decision": decision,
             "note": note, "role": grant["role"], "created": created, "updated": created,
             "status": "satisfied" if decision == "satisfied" else "requested",
             "check": {k: checks[item].get(k) for k in ("title", "source", "field", "page")}}
    if decision != "satisfied":
        issue["impact"] = _impact(edition, checks[item], line)
    if previous:
        issue["responds_to"] = previous["id"]
    store.add_issue(db, grant, issue, data)
    if previous:
        previous.update(status="resolved", reviewed_version=data["version"], answered_by=issue["id"])
        store.save_issue(db, grant, previous, "resolved", answered_by=issue["id"], reviewed_version=data["version"])
    ref = issue["id"][:8]
    if decision != "satisfied":
        remedy.notify(db, grant["owner"], case,
                      f"Review request {ref} on version {data['version']}. Open Review to inspect the exact check "
                      "and approve any correction. Nothing has been sent.",
                      f"طلب المراجعة {ref} للنسخة {data['version']}. افتح المراجعة لفحص الحقل والموافقة "
                      "على أي تصحيح. لم يُرسل شيء.")
    return {"request": remedy.projection(issue, case, guest=grant), "replayed": False}


def _earlier(grant, data):
    version = data["version"]
    number = data.get("compare_to")
    if number is None:
        numbers = [n for n in map(int, grant["editions"]) if n < version]
        if not numbers:
            return None
        number = min(numbers)
    if number >= version:
        raise ValueError("Choose an earlier shared edition.")
    return store.edition(grant, number)


def guest(token, method, data, *, via="web"):
    """No API accepts owner, route, seal, scope, shipment or calculation from a guest."""
    with transaction(write=True) as db:
        store.init(db)
        grant = store.resolve(db, token)
        with business_clock.scope(grant["owner"]):
            day = as_of_today()
            if method == "summary":
                result = _summary(db, grant, day)
            else:
                from cepa.review_api import _MODELS
                if method not in _MODELS or via not in {"web", "mcp"} or (method == "determine" and via != "web"):
                    raise PermissionGateError(store.DENIED)
                data = _MODELS[method].model_validate(data).model_dump(exclude_none=True)
                if grant["role"] != "calculation" and method in {"counterfactual", "calculation"}:
                    raise PermissionGateError("A calculation grant is required.")
                edition = store.edition(grant, data["version"])
                if method == "evidence":
                    result = evidence(edition)
                elif method == "verify":
                    result = verify_release(edition)
                elif method == "calculation":
                    result = evidence(edition)["calculation"]
                elif method == "draft":
                    result = review_draft(edition)
                elif method == "changes":
                    result = compare(_earlier(grant, data), edition)
                elif method == "counterfactual":
                    result = calculate(edition, data["change"])
                elif method == "explain":
                    result = explain(edition, question=data["question"], day=day, language=data["language"],
                                     line_id=data.get("line_id"), earlier=_earlier(grant, data))
                else:
                    result = _determine(db, grant, edition, data)
            store.record_access(db, grant, method, data.get("version", 0), via)
            return result


def supplier_response(*, owner, case_id, supplier_id, text, pdf_bytes=None, day=None, event_id=None,
                      request_id=None, problem=None):
    """Called only by the independently authenticated supplier handset route."""
    with transaction(write=True) as db:
        store.init(db)
        with business_clock.scope(owner):
            try:
                case = get_case(case_id, owner=owner)
                item = store.issue(db, owner, case_id, request_id)
            except (PermissionGateError, KeyError):
                return None
            if ((case.get("conversation", {}).get("paused") and problem != "withdrawn")
                    or item.get("mode") != "handset"
                    or supplier_id not in item.get("suppliers", []) or not remedy._still_bound(case, item)):
                return None
            if problem == "withdrawn":
                # A supplier must be able to stop even if the device reuses an earlier message ID.
                event_id = "withdraw:" + (event_id or supplier_id)
            result = remedy.receive(db, owner, case, item, supplier_id=supplier_id, text=text,
                                    pdf_bytes=pdf_bytes, day=as_of_today(), event_id=event_id, via="handset",
                                    problem=problem)
            return {"supplier_feedback": result["supplier_feedback"]}


_CORRECTION = re.compile(
    r"\b(?:disputed|rejected|refused|returned|corrected|challenged|missing) (?:supplier['’]s? |origin |supplier )?"
    r"(?:declaration|evidence|certificate|material|proof|statement|document|origin)\b|"
    r"\b(?:declaration|certificate|evidence|material|statement|document|origin)\b.{0,34}"
    r"\b(?:was rejected|was disputed|was returned|they rejected|under review|was challenged)\b|"
    r"\b(?:ask|request|contact|have|tell|send|chase)\b.{0,45}\b(?:vendor|supplier|manufacturer)\b.{0,65}"
    r"\b(?:correct|replace|rectify|fix|resubmit|repair|address|resolve|corrected)\b|"
    r"(?:اقرار|وثيق|شهادة|مستند|بيان|دليل).{0,42}(?:رفض|مرفوض|اعترا|متنازع|معترض)|"
    r"(?:المورد|المصنع).{0,46}(?:تصحيح|يصحح|تعديل|يصلح|اعادة تقديم|معالجة)"
)
_REISSUE = re.compile(
    r"\b(?:re[- ]?issue|re[- ]?sign|re[- ]?submit|new|fresh|replacement|corrected|updated|revised|amended|next)"
    r" (?:a |the |our |my |this )?(?:signed |submission )?(?:pack|submission|dossier|edition|version|file)\b|"
    r"\b(?:can|may|ready|possible|able|when).{0,20}(?:release|issue|sign|submit).{0,18}(?:pack|dossier|submission|new edition)\b|"
    r"(?:اصدار|اصدر|اعيد|اوقع|توقيع|تقديم|اجهز).{0,42}(?:الحزمة|الملف|نسخة|النسخة)|"
    r"(?:الحزمة|الملف|النسخة).{0,24}(?:الجديدة?|مصححة?|معدلة?|جاهز)"
)


def follow_up(conv, event):
    """Route an owner question about a returned record before generic quote advice."""
    if not conv.c or event.problem or event.forwarded or event.action or not (event.user_command or event.voice):
        return False
    if event.file is not None and not event.voice:
        return False
    q = normalized(event.body)
    if not (_CORRECTION.search(q) or _REISSUE.search(q)):
        return False
    answer = chat(event.body,owner=conv.owner,case=conv.c,day=as_of_today(),active_only=True)
    if not answer:
        return False
    from cepa import channel_store
    channel_store.record(conv.db,conv.owner,conv.key,"exporter",event.display())
    conv.say(*answer,tool="review_handoff",read_only=True)
    return True


def chat(text, *, owner, case, day, active_only=False, **kwargs):
    """Exporter-only status and directions. A message alone never approves release or sharing."""
    text = normalized(text)
    if not active_only and not re.search(r"\b(?:review request|reviewer|review history|review status|correction request|"
                     r"review invitation|challenge|returned evidence|review response|review grant)\b|"
                     r"(?:طلب المراجع|طلب تصحيح|حاله المراجع|المراجع|الاعتراض|اعتراض|الرد علي المراجع)", text):
        return None
    if not case:
        return ("Open the shipment to check its review requests.", "افتح الشحنة لفحص طلبات المراجعة.")
    items = history(owner=owner, case_id=case["case_id"])
    if active_only and not items:
        return None
    current = [row for row in items if row["status"] not in {"resolved", "returned", "satisfied"}]
    if current:
        # Never imply that a different finding authorises the requested line.
        line_ids = {s.upper() for s in re.findall(r"\bbom-[0-9]{1,4}\b",text)}
        refs = {item["id"] for item in items if item["id"][:8].casefold() in text}
        matches = [item for item in current if (not line_ids or item.get("line_id") in line_ids)
                   and (not refs or item["id"] in refs)]
        if len(matches)!=1:
            choices = ", ".join(f"{i['id'][:8]} · {i['line_id'] or i['item']}" for i in current[:4])
            return (f"Open findings · {choices}. Specify one matching line and review reference. Nothing was sent or signed.",
                    f"ملاحظات مفتوحة · {choices}. حدّد بنداً واحداً ومرجع المراجعة المطابق. لم أرسل أو أوقّع شيئًا.")
        row=matches[0]
    if not current:
        signed = next((r for r in items if r["status"] == "returned"), None)
        if signed:
            number = signed["returned_version"]
            return (f"Version {number} was signed. Check what you shared in Review. The earlier finding remains "
                    "open until the reviewer records a response against it.",
                    f"وُقّعت النسخة {number}. تحقّق مما شاركته في المراجعة. تظل الملاحظة السابقة مفتوحة "
                    "حتى يسجّل المراجع رداً عليها.")
        return ("No pending review request. In Review you can inspect the history and share a specific signed edition.",
                "لا يوجد طلب مراجعة معلّق. في المراجعة يمكنك فحص السجل ومشاركة نسخة موقّعة محددة.")
    ref = row["id"][:8]
    target = row["line_id"] or row["item"]
    state = row["status"]
    with transaction() as db:
        grant=store.by_owner(db,owner=owner,case_id=case["case_id"],grant_id=row["grant_id"])
        authorized=store.active(grant)
    if not authorized:
        action=("The reviewer access has expired or been revoked. Check the finding and renew access before sharing. I have not sent or signed anything.",
                "انتهت صلاحية وصول المراجع أو ألغيت. افحص الملاحظة وجدّد الوصول قبل المشاركة. لم أرسل أو أوقّع شيئًا.")
    elif state == "follow_up":
        action = ("An earlier finding is unresolved. Ask for a review of the latest signed edition.",
                  "ما زالت ملاحظة سابقة معلّقة. اطلب مراجعة أحدث نسخة موقّعة.")
    elif state == "requested" and row["item"]=="declaration":
        action = ("The corrected pack is not ready. Open the declaration finding, check the recipients and "
                  "confirm reopening for evidence only. I haven’t contacted a supplier. The signed edition is intact.",
                  "الملف المصحّح غير جاهز. افتح ملاحظة الإقرار، راجع المستلمين وأكّد إعادة الفتح لطلب الإثبات فقط. "
                  "لم أتواصل مع مورّد. تبقى النسخة الموقّعة محفوظة.")
    elif state == "requested":
        action = ("The correction is still open. Inspect the finding before reopening. No supplier was contacted.",
                  "التصحيح لا يزال مفتوحًا. افحص الملاحظة قبل إعادة الفتح. لم يُتصل بأي مورد.")
    elif state == "ready" and row["item"] == "declaration":
        action = ("Check the cost. If a declaration changed, reopen its evidence before signing. Sharing is separate.",
                  "راجع التكلفة. إذا تغيّر إقرار فأعد فتح طلب الإثبات قبل التوقيع. المشاركة خطوة منفصلة.")
    elif state == "ready":
        action = ("Recheck the cost and evidence before signing. Sharing is separate.",
                  "راجع التكلفة والإثبات قبل التوقيع. المشاركة خطوة منفصلة.")
    elif state in {"conflict", "incomplete", "hold"}:
        action = ("Resolve the outstanding checks before signing.", "عالج الملاحظات المعلّقة قبل التوقيع.")
    else:
        action = ("Inspect each original and its expiry before accepting a response.",
                  "افحص كل أصل وتاريخ انتهاء صلاحيته قبل قبول الرد.")
    return (f"{len(current)} open. Review {ref} · v{row['version']} · {target}. {action[0]} Open Review for controls.",
            f"الطلبات المفتوحة {len(current)}. المراجعة {ref} · النسخة {row['version']} · {target}. "
            f"{action[1]} افتح المراجعة للإجراءات.")
