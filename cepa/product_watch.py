"""Owner-approved monitoring and immutable observations. Never simulate an external price feed."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import json
import re
from typing import Literal

from pydantic import Field

from cepa.duration_text import days_ar, days_en
from cepa import business_clock, channel_store, ops_store as st, passports
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput, SourceInput
from cepa.provenance import projected_product, simulated_case
from cepa.schedules import DUBAI, calendar_day, FX_TO_AED
from cepa.suppliers import find_qualifying_suppliers


class Preferences(SourceInput):
    enabled: bool = True
    chat: bool = True
    quiet_start: int = Field(default=21,ge=0,le=23)
    quiet_end: int = Field(default=8,ge=0,le=23)
    days_notice: int = Field(default=14,ge=1,le=90)
    shipment_days: int = Field(default=7,ge=1,le=60)
    min_priority: int = Field(default=1,ge=1,le=3)
    threshold_points: float = Field(default=2,ge=0,le=12)
    min_change_pct: float = Field(default=2,ge=0,le=100)


class Price(SourceInput):
    product: str
    version: int = Field(ge=1)
    kind: Literal["fx","cost","supplier"]
    line_id: str = Field(min_length=1,max_length=80)
    amount: float | None = Field(default=None,gt=0,le=1_000_000_000_000)
    supplier: str = Field(default="",max_length=160)
    source: str = Field(min_length=3,max_length=170)
    confirmed: bool


def prefs(db,owner):
    room=st.workspace(db,owner)
    return Preferences.model_validate(json.loads(room["preferences"]) if room else {}).model_dump()


def list_alerts(db,owner):
    alerts=[]
    for r in db.execute("""SELECT a.*,p.sku,p.monitored FROM ob_alerts a JOIN ob_products p ON p.id=a.product
                       AND p.owner=a.owner WHERE a.owner=? ORDER BY (a.status IN ('queued','sent')) DESC,
                       a.priority DESC,a.created DESC LIMIT 200""",(owner,)):
        alerts.append({**{k:r[k] for k in ("id","product","sku","priority","status","created","next_run","sent")},
                       "monitored":bool(r["monitored"]),**json.loads(r["notice"])})
    return alerts


def _money(amount):
    return float(Decimal(str(amount)).quantize(Decimal(".01"),rounding=ROUND_HALF_UP))


def _active(db,owner,product,day):
    r=db.execute("""SELECT MAX(version) FROM ob_versions WHERE owner=? AND product=? AND effective<=?""",
                 (owner,product,day.isoformat())).fetchone()
    return passports._row(db,owner,product,r[0]) if r and r[0] is not None else None


def observe_price(db,owner,req,day):
    if not req.confirmed or not req.source.strip():
        raise ValueError("Confirm where this change came from.")
    r=_active(db,owner,req.product,day)
    if not r or r["version"]!=req.version:
        raise ValueError("Review the current product version.")
    shipment=ShipmentInput.model_validate(json.loads(r["data"])["shipment"])
    row=next((x for x in shipment.bom_lines if x.line_id==req.line_id),None)
    if not row:
        raise ValueError("This material is not part of the selected product version.")
    if req.kind=="fx":
        if not req.amount or row.currency=="AED" or req.amount>100_000:
            raise ValueError("Use a positive AED exchange rate for a foreign input.")
    elif req.kind=="supplier":
        if not req.supplier.strip() or req.supplier.strip()==row.supplier_name:
            raise ValueError("Name the changed supplier. Its evidence must be checked again.")
    elif not req.amount:
        raise ValueError("Enter a confirmed material total in AED.")
    passports._observation(db,owner,req.product,req.version,req.kind,day,req.source,req.model_dump())
    return {"observed":True}


def _price_test(db,r,ship,day):
    """Latest observation per input and basis. A newer AED total supersedes an earlier FX observation."""
    rows=db.execute("""SELECT * FROM ob_observations WHERE owner=? AND product=? AND version=?
                       AND effect IN ('fx','cost','supplier') ORDER BY seq ASC""",
                       (r["owner"],r["id"],r["version"])).fetchall()
    prices,contacts={},{}
    for item in rows:
        obs=json.loads(item["data"])
        (contacts if item["effect"]=="supplier" else prices)[obs["line_id"]]=obs
    facts=[]
    cost_change=0
    lines=[]
    for line in ship.bom_lines:
        changes={}
        observation=prices.get(line.line_id)
        if observation:
            value=observation["amount"]
            if observation["kind"]=="fx":
                baseline=FX_TO_AED[line.currency]
                raw=line.cost_foreign or (Decimal(str(line.cost_aed))/Decimal(str(baseline)))
                value=_money(Decimal(str(raw))*Decimal(str(value)))
            diff=_money(value-line.cost_aed)
            if diff:
                changes.update(cost_aed=value,cost_foreign=None)
                cost_change+=diff
                facts.append({**observation,"prior_aed":line.cost_aed,"new_aed":value,
                              "currency":line.currency,"change_pct":round(100*diff/line.cost_aed,3) if line.cost_aed else None,
                              "assumed_rate":FX_TO_AED.get(line.currency) if observation["kind"]=="fx" and not line.cost_foreign else None})
        if line.line_id in contacts:
            changes.update(supplier_name=contacts[line.line_id]["supplier"],origin_country=None,origin_verified=False,
                           declaration_expiry_date=None,source_reference=contacts[line.line_id]["source"],
                           sub_bom=[child.model_copy(update={"origin_verified":False}) for child in line.sub_bom])
            facts.append({**contacts[line.line_id],"previous":line.supplier_name})
        lines.append(line.model_copy(update=changes))
    return ship.model_copy(update={"bom_lines":lines}),facts,_money(cost_change)


def _alternatives(shipment,line,cost_ceiling=None,*,excluded=()):
    peers=find_qualifying_suppliers(category=line.category,hs_code=line.hs_code,allowed_countries={"AE"},
                                    exercise=shipment.sourcing_mode=="exercise",limit=8)
    return [{"id":s.supplier_id,"name":s.name,"days":s.estimated_lead_time_days,
             "moq":s.moq_tier,"source":s.website,"basis":"estimate"}
            for s in peers if s.name!=line.supplier_name and s.supplier_id not in excluded][:3]


def _review_version(r,body,db,day,config,*,shipment_active=True,price_sensitive=True):
    basis=body["verdict"]
    source=body["shipment"]
    name,sku=body["name"],r["sku"]
    shipment=ShipmentInput.model_validate(source)
    expected=shipment.expected_shipment_date or body.get("ship_by")
    on=calendar_day(expected) if expected else None
    entry=calendar_day(shipment.expected_import_date) if shipment.expected_import_date else None
    # Dispatch controls shipment reminders. The statutory lookup and expiry
    # review run through the entry date. Never price today's monitoring against
    # a completed import or erase a conflicting future schedule from a hold.
    if entry and entry<day and (not on or on<day):
        entry=None
    through=max(day,on or day,entry or day)
    current=shipment.model_copy(update={"assessment_date":day.isoformat(),
                 "expected_import_date":entry.isoformat() if entry else None,
                 "expected_shipment_date":on.isoformat() if on and on>=day else None})
    rerun=evaluate_shipment(current).model_dump()
    budget=basis["economics"].get("buyer_gross_aed")
    saved_basis=basis["economics"].get("comparison_basis")
    rechecked=rerun["economics"].get("buyer_gross_aed")
    current_basis=rerun["economics"].get("comparison_basis")
    threshold=basis.get("best_rvc_required_pct",0)
    gap=basis["best_rvc_pct"]-threshold
    common={"sku":sku,"name":name,"version":r["version"],"case_id":body["case_id"],
            "shipment":shipment.shipment_id,"market":shipment.destination_corridor,
            "basis_digest":r["digest"],"screened":basis["status"],"current":rerun["status"],
            "exposure_basis":saved_basis,"current_aed":rechecked,"current_basis":current_basis,
            "exposure_aed":budget,"rule":basis["psr_rule_code"],"rvc":basis["best_rvc_pct"],"threshold":threshold,
            "currency":"AED","simulated":projected_product(body)}
    pending=[]
    def add(kind,priority,identity,en,ar,evidence,action,action_ar,**kwargs):
        mark=st.digest([r["id"],body["case_id"] or r["version"],kind,identity])
        data=dict(common,kind=kind,en=f"{sku} · {en}",ar=f"{sku} · {ar}",evidence=evidence,
                  action=action,action_ar=action_ar,**kwargs)
        pending.append((mark,priority,data))

    def expiry(kind,key,label,until,source,line=None):
        if not until:
            return
        try:
            days=(calendar_day(until)-day).days
        except ValueError:
            days=None
        if days is not None and days>config["days_notice"] and until>=through.isoformat():
            return
        expired=days is None or days<0
        word="date needs checking" if days is None else ("expired" if expired else "expires")
        arabic="تاريخ غير واضح" if days is None else ("انتهت الصلاحية" if expired else "تنتهي الصلاحية")
        request=(f"Please renew the signed origin declaration for {label} ({key}). Confirm the producing site, "
                 "covered goods, effective dates and production lot. This is a request for evidence only.")
        request_ar=f"يرجى تجديد إقرار المنشأ الموقّع لـ {label} ({key}) وتأكيد موقع التصنيع والسلع وفترة السريان والدفعة. الطلب للإثبات فقط."
        order=body.get("supply") or {}
        shares=order["supplier_ids"] if order.get("line")==key else []
        peers=_alternatives(shipment,line,excluded=shares) if line else []
        en=f"{label} · {word} {until}."
        left_ar=""
        if days is not None and days>=0:
            en+=f" {days_en(days)} left."
            left_ar=" تنتهي اليوم." if days == 0 else f" بقي {days_ar(days)}."
        add(kind,3 if expired or days<=3 or until<through.isoformat() else 2,
            [key,source,until,expired],en,
            f"{label} · {arabic} {until}."+left_ar,
            [source,until], "Review the renewal draft. Check any replacement’s specification and lead time." if line else
            "Request a current copy and check its issue date before release.",
            "راجع مسودة التجديد وطابق المواصفات والمهلة لأي بديل." if line else "اطلب نسخة سارية وتحقق من تاريخ الإصدار قبل الاعتماد.",
            due=until,line_id=key,draft=request if line else "",draft_ar=request_ar if line else "",
            alternatives=peers,recipient=line.supplier_name if line else "",participants=len(shares))

    for line in shipment.bom_lines:
        expiry("declaration",line.line_id,line.description[:105],line.declaration_expiry_date,line.source_reference,line)
    for doc in shipment.supporting_docs:
        expiry("document",doc.doc_id,doc.doc_type.replace("_"," "),doc.doc_expiry_date,doc.doc_id)
    if shipment_active and body["case_id"] and on and 0<=(on-day).days<=config["shipment_days"]:
        add("shipment",2,[shipment.shipment_id,str(on)],f"Shipment due {on}. Review open evidence.",
            f"موعد الشحن {on}. راجع الأدلة المطلوبة.",[shipment.shipment_id,str(on)],
            "Confirm production, remaining lead time and documents.","أكد الإنتاج والوقت المتبقي والمستندات.",due=str(on))
    if shipment_active and body["case_id"] and on and on>=day:
        from cepa.product_timing import warning
        overlap=warning(db,r,day,on,shipment.shipment_id)
        if overlap and any(item["fields"] for item in overlap["changes"]):
            revisions=overlap["changes"]
            checking=any(not entry["scheduled"] for entry in revisions)
            add("version",3 if checking else 2,
                [r["digest"],[(entry["digest"],entry["scheduled"]) for entry in revisions],on.isoformat()],
                overlap["en"],overlap["ar"],[r["digest"],*(v["digest"] for v in revisions)],
                "Confirm which inputs were used. If the product changed, open a new assessment with current records.",
                "أكد المدخلات المستخدمة. إن تغير المنتج فافتح تقييماً جديداً بسجلات حالية.",
                due=on.isoformat(),timing=overlap)
    if basis["status"]=="QUALIFIES" and threshold and 0<=gap<=config["threshold_points"]:
        add("threshold",2,[round(gap,4),basis["rulebook_sha256"]],
            f"Only {gap:.2f} percentage points above the {threshold:g}% requirement.",
            f"الهامش فوق شرط {threshold:g}٪ يبلغ {gap:.2f} نقطة مئوية فقط.",
            [basis["psr_rule_code"],basis["best_rvc_method"],basis["bom_sha256"]],
            "Confirm cost updates before ordering.","ثبّت تكلفة المواد قبل الطلب.")
    before=basis["evidence"]
    after=rerun["evidence"]
    old_schedule=before.get("national",{}).get("version",before.get("payload_sha256"))
    new_schedule=after.get("national",{}).get("version",after.get("payload_sha256"))
    terms=("rulebook_sha256","psr_rule_code","tariff_treatment","cepa_preferential_rate_pct",
           "mfn_duty_rate_pct","surcharge_rate_pct","best_rvc_required_pct","ctc_required")
    changed_basis=saved_basis and current_basis and saved_basis!=current_basis and "review" not in (saved_basis,current_basis)
    if old_schedule!=new_schedule or changed_basis or any(basis.get(k)!=rerun.get(k) for k in terms):
        add("agreement",3,[new_schedule,current_basis,*[rerun.get(k) for k in terms]],
            "A rule, source, comparison basis or rate changed. The older assessment is preserved.",
            "تغيّرت قاعدة أو نسخة المصدر أو أساس المقارنة أو الرسم. التقييم السابق محفوظ.",
            [basis["rulebook_sha256"],rerun["rulebook_sha256"],old_schedule,new_schedule],
            "Compare the new source with the saved edition and verify with the broker.",
            "قارن المصدر الجديد بالإصدار المحفوظ وراجعه مع المخلّص.",
            revised_aed=rechecked,revised_basis=current_basis)
    if rerun["status"]=="QUALIFIES" and basis["status"]!="QUALIFIES":
        add("opportunity",2,[r["digest"],rerun["rulebook_sha256"]],
            "The current rule screen now passes on the saved inputs.","اجتاز المنتج الفحص الحالي بالبيانات المحفوظة.",
            [rerun["psr_rule_code"],rerun["rulebook_sha256"]],"Review current facts and documents before reliance.",
            "أكّد البيانات والوثائق الحالية قبل الاعتماد.",revised_aed=rechecked,revised_basis=current_basis)
    if not price_sensitive:
        return pending
    amended,facts,delta=_price_test(db,r,current,day)
    if facts:
        trial=evaluate_shipment(amended)
        material=any(abs(f.get("change_pct") or 0)>=config["min_change_pct"] or f["kind"]=="supplier" for f in facts)
        if material or trial.status!=rerun["status"]:
            value_en=f"Recheck gives {trial.best_rvc_pct:.2f}% value content." if trial.rvc_checks else "No value-content test available."
            value_ar=f"أصبحت نسبة القيمة {trial.best_rvc_pct:.2f}٪." if trial.rvc_checks else "لا يتوفر اختبار نسبة القيمة."
            add("changes",3 if trial.status!=rerun["status"] else 2,[r["version"],st.digest(facts)],
                f"Changed inputs move cost by AED {delta:+,.2f}. {value_en}",
                f"تغيّر مجموع التكلفة بمقدار {delta:+,.2f} درهم. {value_ar}",
                [f["source"] for f in facts],"Check observed prices and supplier evidence. Approve a new version to adopt changes.",
                "راجع الأسعار المرصودة وأدلة المورّد. اعتمد نسخة جديدة لتطبيق التغييرات.",
                trial=trial.status,revised_aed=trial.economics.get("buyer_gross_aed"),
                revised_basis=trial.economics.get("comparison_basis"),delta_aed=delta,
                observations=facts,proposed=amended.model_dump())
    return pending


def is_quiet(localtime,config):
    start,end=config["quiet_start"],config["quiet_end"]
    hour=localtime.hour
    return (start<=hour<end) if start<=end else hour>=start or hour<end


def _citation(value):
    """Short quoted label only. Keep control characters out of the channel."""
    safe = re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", str(value or ""))
    compact = " ".join(safe.split())
    return compact if len(compact) <= 74 else compact[:71] + "…"


def disposition(status):
    if status == "QUALIFIES":
        return "passes the screen", "يجتاز الفحص"
    if status == "HOLD_EVIDENCE":
        return "held for evidence", "معلّق لحين تقديم الأدلة"
    if str(status).startswith("HOLD"):
        return "on hold", "معلّق"
    if status in {"DOES_NOT_QUALIFY","NOT_QUALIFIED","FAILS_ORIGIN","FAILS"}:
        return "fails the screen", "لا يجتاز الفحص"
    return "requires review", "يتطلب المراجعة"


def _exposure(amount,basis):
    if amount is None:
        return "unpriced","غير محدد"
    labels={"historical":("historical","تاريخي"),"dated":("dated","مؤرخ"),"forecast":("forecast","متوقع")}
    en,ar=labels.get(basis,("review required","تجب المراجعة"))
    return f"AED {amount:,.2f} ({en})",f"{amount:,.2f} درهم ({ar})"


def describe(data):
    """A single bilingual account of a proposed trial and the saved lot."""
    saved=_exposure(data.get("exposure_aed"),data.get("exposure_basis"))
    amount_en=f"Saved conditional duty difference {saved[0]}."
    amount_ar=f"فرق الرسوم المشروط في السجل {saved[1]}."
    for key,en,ar in (("current","Recheck","إعادة الفحص"),("revised","Trial","التجربة")):
        if key+"_aed" not in data or key=="revised" and not data.get("trial"):
            continue
        result=_exposure(data.get(key+"_aed"),data.get(key+"_basis"))
        if result!=saved:
            amount_en+=f" {en} {result[0]}."
            amount_ar+=f" {ar} {result[1]}."
        saved=result
    prefix="Simulation · " if data.get("simulated") else ""
    prefix_ar="محاكاة · " if data.get("simulated") else ""
    lot=_citation(data.get("shipment"))
    label=f"{lot} · v{data['version']}"
    if data.get("line_id"):
        label+=f" · {_citation(data['line_id'])}"
    a,b="",""
    if data.get("trial"):
        original=disposition(data["screened"])
        result=disposition(data["trial"])
        a=f" Saved v{data['version']} {original[0]}. Trial {result[0]}. No change applied."
        b=f" الإصدار المحفوظ {data['version']} {original[1]}. التقدير التجريبي {result[1]}. لم يتغير السجل."
    if data.get("draft"):
        n=len(data.get("alternatives",[]))
        if data.get("participants",0)>1:
            if not data.get("renewal"):
                a+=" Check each supplier’s own declaration in Passports."
                b+=" راجع إقرار كل مورّد في الجوازات."
        elif not data.get("renewal",{}).get("request"):
            a+=" I prepared an unsent renewal request."
            b+=" أعددت مسودة تجديد لم تُرسل."
        a+=f" Alternative leads · {n}."
        b+=f" عدد البدائل المحتملة {n}."
    references=[_citation(s) for s in data["evidence"] if s]
    if data["kind"] in {"agreement","version","threshold"}:
        references=[v[:12] for v in references]
    src=" · ".join(references[:2]) or data["basis_digest"][:12]
    if data["kind"]=="changes" and data.get("observations"):
        src=" · ".join(f"{_citation(o['line_id'])} «{_citation(o['source'])}»" for o in data["observations"][:2])
    return (f"{prefix}{data['en']}{a} {amount_en} {data['action']}\n{label} · Source {src}.",
            f"{prefix_ar}{data['ar']}{b} {amount_ar} {data['action_ar']}\n{label} · المصدر {src}.")


def _notify(db,owner,alert,now):
    data=json.loads(alert["notice"])
    row=db.execute("SELECT * FROM ob_dialog WHERE owner=?",(owner,)).fetchone()
    if not row:
        # Creating a local room is safe only for an explicit locally retained
        # workspace. Never invent a transport address or cloud consent.
        if not st.retained(db,owner):
            return False
        row=channel_store.open_dialog(db,owner)
    key=data.get("case_id")
    if key:
        if not db.execute("SELECT 1 FROM ob_cases WHERE id=? AND owner=?",(key,owner)).fetchone():
            key=None
        else:
            run=channel_store.run(db,owner,key)
            if run and run["paused"]:
                return False
    # The remote worker owns actual message window and template enforcement.
    # An unsolicited alert never creates a template opt-in.
    from cepa import paired
    route=paired.sender(db,owner)
    remote=bool(route)
    if row["mode"]=="cloud" and not remote:
        return False
    if data.get("draft"):
        from cepa.product_renewal import enrich
        data.update(id=alert["id"],product=alert["product"],status=alert["status"])
        enrich(db,owner,now.astimezone(DUBAI).date(),[data])
    en,ar=describe(data)
    revision=None
    if key:
        revision=db.execute("SELECT json_array_length(record,'$.events') FROM ob_cases WHERE owner=? AND id=?",
                            (owner,key)).fetchone()[0]
    channel_store.record(db,owner,key,"agent",{"en":en,"ar":ar,"tool":"product_alert",
                         "shipment":key[-8:] if key else "","source":alert["id"],"passport_id":alert["product"],
                         "fingerprint":alert["fingerprint"],"alert_recorded":now.isoformat(),
                         "revision":revision},deliver=remote)
    db.execute("UPDATE ob_alerts SET status='sent',sent=? WHERE owner=? AND id=?",
               (now.isoformat(),owner,alert["id"]))
    st.record(db,owner,"notice",{"name":data["sku"],"tool":"product_alert","status":"queued" if remote else "local",
              "evidence":alert["fingerprint"]},subject=alert["product"])
    return True


def _subjects(db,owner,latest,day,config):
    """Review the catalogue and each open lot in its own version and scope.

    A lot can diverge from the product on quantity, due date, supplier, HS or
    destination. An observation about one BOM cannot reprice another.
    """
    from cepa import outcomes
    primary=json.loads(latest["data"])
    linked=db.execute("""SELECT l.version,c.id,c.record FROM ob_product_cases l
        JOIN ob_cases c ON c.id=l.case_id AND c.owner=l.owner
        WHERE l.owner=? AND l.product=? ORDER BY c.created,c.id""",(owner,latest["id"])).fetchall()
    template=primary
    for link in linked:
        case=json.loads(link["record"])
        record=outcomes.latest(db,owner,case["case_id"])
        done=record and (record["closed"] or record["metrics"].get("dispatched") is True)
        same=(link["id"]==primary["case_id"] and link["version"]==latest["version"])
        if same and (done or case["shipment"]==primary["shipment"]):
            # The saved edition continues to monitor supply risks after dispatch.
            viewed={**primary,"ship_by":case.get("ship_by")}
            yield from _review_version(latest,viewed,db,day,config,shipment_active=not done)
            template=None
            continue
        if done:
            continue
        if same:
            # The lot has moved on. Keep catalogue pricing separate until
            # the exporter explicitly captures the new product version.
            template={**primary,"case_id":None}
        r=passports._row(db,owner,latest["id"],link["version"])
        original=json.loads(r["data"])
        from cepa import supply_lots
        lotscope={**original,"case_id":case["case_id"],"ship_by":case.get("ship_by"),"supply":supply_lots.signed(case),
                  "shipment":case["shipment"],"verdict":case["verdict"],"demo":simulated_case(case)}
        yield from _review_version(r,lotscope,db,day,config,price_sensitive=False)
    if template is not None:
        yield from _review_version(latest,template,db,day,config,shipment_active=False)


def check(db,owner,day,*,force=False):
    conf=prefs(db,owner)
    if not conf["enabled"]:
        return {"prepared":0,"notified":0}
    now=business_clock.now(owner).astimezone(DUBAI).replace(microsecond=0)
    prepared=notified=0
    for p in db.execute("SELECT * FROM ob_products WHERE owner=? AND monitored=1",(owner,)).fetchall():
        pid=p["id"]
        latest=_active(db,owner,pid,day)
        if not latest:
            continue
        if not force and p["last_check"]==day.isoformat():
            continue
        passports._check_chain(db,owner,pid)
        conditions=_subjects(db,owner,latest,day,conf)
        live=set()
        for digest,priority,data in conditions:
            live.add(digest)
            old=db.execute("SELECT * FROM ob_alerts WHERE owner=? AND product=? AND fingerprint=?",
                           (owner,pid,digest)).fetchone()
            if not old:
                key=st.identity("AL")
                db.execute("""INSERT INTO ob_alerts(owner,product,fingerprint,id,priority,status,created,notice)
                              VALUES(?,?,?,?,?,'queued',?,?)""",(owner,pid,digest,key,priority,now.isoformat(),st.canonical(data)))
                st.record(db,owner,"alert",{"name":p["sku"],"tool":data["kind"],"reason":[data["en"],data["ar"]],
                                        "evidence":digest,"alert":key},subject=pid)
                prepared+=1
            elif old["status"]!="suppressed":
                state="queued" if old["status"]=="resolved" else old["status"]
                db.execute("UPDATE ob_alerts SET priority=?,notice=?,status=? WHERE owner=? AND id=?",
                           (priority,st.canonical(data),state,owner,old["id"]))
        for prior in db.execute("SELECT * FROM ob_alerts WHERE owner=? AND product=? AND status NOT IN ('resolved','suppressed')",
                                (owner,pid)).fetchall():
            if prior["fingerprint"] not in live:
                db.execute("UPDATE ob_alerts SET status='resolved' WHERE owner=? AND id=?",(owner,prior["id"]))
                st.bump(db,owner)
        db.execute("UPDATE ob_products SET last_check=? WHERE owner=? AND id=?",(day.isoformat(),owner,pid))
    db.execute("""UPDATE ob_alerts SET status='queued',next_run=NULL WHERE owner=?
                  AND status='snoozed' AND next_run<=?""",(owner,now.isoformat()))
    if conf["chat"] and not is_quiet(now,conf):
        ready=db.execute("""SELECT a.* FROM ob_alerts a JOIN ob_products p ON a.owner=p.owner AND p.id=a.product
                WHERE a.owner=? AND p.monitored=1 AND a.status='queued' AND a.priority>=?
                ORDER BY a.priority DESC,a.created ASC LIMIT 5""",(owner,conf["min_priority"])).fetchall()
        for row in ready:
            notified+=int(_notify(db,owner,row,now))
    return {"prepared":prepared,"notified":notified}


def command(db,owner,action,payload,day):
    from cepa.product_permissions import revoke_pending
    from cepa import product_renewal
    if action=="preferences":
        options=Preferences.model_validate(payload).model_dump()
        if not options["enabled"]:
            product_renewal.pause(db,owner)
        if not options["enabled"] or not options["chat"]:
            revoke_pending(db,owner)
        db.execute("UPDATE ob_workspace SET preferences=?,next_watch=0 WHERE owner=?",(st.canonical(options),owner))
        db.execute("UPDATE ob_products SET last_check=NULL WHERE owner=?",(owner,))
        return {"preferences":options}
    if action=="observe":
        return observe_price(db,owner,Price.model_validate(payload),day)
    if action=="monitor":
        key=payload.get("product")
        if type(payload.get("enabled")) is not bool or not passports._row(db,owner,key):
            raise ValueError("Choose a valid product and monitoring status.")
        if not payload["enabled"]:
            revoke_pending(db,owner,product=key)
            product_renewal.pause(db,owner,product=key)
        db.execute("UPDATE ob_products SET monitored=?,last_check=NULL WHERE owner=? AND id=?",
                   (payload["enabled"],owner,key))
        return {"monitored":payload["enabled"]}
    if action in {"acknowledge","snooze","suppress","reopen"}:
        key=payload.get("id")
        row=db.execute("SELECT * FROM ob_alerts WHERE owner=? AND id=?",(owner,key)).fetchone()
        if not row or row["status"]=="resolved":
            raise KeyError("This alert has already been resolved.")
        due=None
        state={"acknowledge":"read","snooze":"snoozed","suppress":"suppressed","reopen":"queued"}[action]
        if action=="snooze":
            hours=payload.get("hours",24)
            if type(hours) is not int or not 1<=hours<=720:
                raise ValueError("Snooze between one hour and 30 days.")
            due=(business_clock.now(owner).astimezone(DUBAI)+timedelta(hours=hours)).isoformat(timespec="seconds")
        revoke_pending(db,owner,alert=key)
        if action in {"snooze","suppress"}:
            product_renewal.pause(db,owner,alert=key)
        db.execute("UPDATE ob_alerts SET status=?,next_run=? WHERE owner=? AND id=?",(state,due,owner,key))
        return {"status":state,"until":due}
    if action=="check":
        return check(db,owner,day,force=True)
    raise ValueError("Unknown passport operation.")
