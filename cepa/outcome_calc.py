"""Line-anchored transaction accounting, in AED. All arithmetic uses Decimal.

The broker comparison holds actual entry conditions constant. The commercial
comparison has its own price and customs basis. Both exclude recoverable tax.
No forecast, tariff model, approval or origin signature supplies an actual.
"""
from __future__ import annotations

from decimal import Decimal
from collections import defaultdict
from cepa.outcome_evidence import as_number, money, FACTS, MATERIAL_TOTALS, key_label
from cepa.outcome_scope import disagreement

STAGES = {
    "opportunity": ("Opportunity identified","فرصة مكتشفة"),
    "recommendation": ("Recommendation prepared","توصية معدّة"),
    "approved": ("Exporter approved","اعتماد المصدّر"),
    "engaged": ("Supplier engaged","فُتح التواصل مع المورد"),
    "evidence": ("Evidence obtained","الأدلة متوفرة"),
    "submission": ("Submission prepared","الملف معدّ للتقديم"),
    "issued": ("Certificate issued","صدرت الشهادة"),
    "dispatched": ("Shipment dispatched","أرسلت الشحنة"),
    "claimed": ("Preference claimed","طُلب التفضيل"),
    "customs": ("Customs outcome received","استلمنا القرار الجمركي"),
    "partial": ("Savings partially evidenced","وفر مثبت جزئياً"),
    "reconciled": ("Savings reconciled","تمت مطابقة الوفر"),
    "rejected": ("Preference rejected","رُفض التفضيل"),
    "disputed": ("Outcome disputed","النتيجة محل اعتراض"),
    "outstanding": ("Evidence outstanding","بانتظار الأدلة"),
    "settled": ("No preference benefit","لا وفر تفضيلي"),
    "unpriced": ("Assessment open","التقييم مفتوح"),
}

DUTY = ("dispatched","declared_aed","claimed","assessed_value_aed","assessed_aed",
        "granted","paid_aed","comparison_value_aed","ordinary_aed")
COST = ("production_aed","seller_other_aed","price_aed","settled_aed","freight_aed",
        "insurance_aed","seller_transport_aed","seller_duty_aed","paid_aed")
BUYER = ("buyer_price_aed","buyer_other_aed")
BASELINE = ("alt_price_aed","alt_seller_cost_aed","alt_buyer_cost_aed","alt_value_aed",
            "alt_duty_aed","alt_seller_duty_aed")
SOURCING = ("supplier_aed","uae_spend_aed","alt_sourcing_aed","alt_uae_spend_aed")
ALL = tuple(dict.fromkeys(DUTY+COST+BUYER+BASELINE+SOURCING))
LABELS = {
    "documented_duty_reduction_aed": ("Same-entry duty reduction", "خفض الرسم للقيد نفسه"),
    "commercial_duty_difference_aed": ("Duty difference vs commercial alternative","فرق الرسم عن البديل التجاري"),
    "actual_exporter_margin_aed": ("Actual exporter margin","هامش المصدّر الفعلي"),
    "alternative_margin_aed": ("Comparison margin","الهامش المقارن"),
    "exporter_delta_aed": ("Exporter margin change","تغيّر هامش المصدّر"),
    "importer_delta_aed": ("Importer cost reduction","انخفاض تكلفة المستورد"),
    "buyer_landed_aed": ("Importer’s actual landed cost","تكلفة الوصول الفعلية للمستورد"),
    "net_combined_aed": ("Combined gain vs alternative","صافي المكسب المشترك"),
    "additional_sourcing_aed": ("Change in sourcing cost","تغيّر تكلفة التوريد"),
    "additional_uae_procurement_aed": ("Change in UAE procurement","تغيّر المشتريات المحلية"),
    "duty_variance_aed": ("Same-entry reduction vs original forecast","فرق الوفر للقيد نفسه عن التوقع الأصلي"),
    "revision_variance_aed": ("Commercial duty difference vs revised projection","فرق الرسم التجاري عن التوقع المحدّث"),
    "net_variance_aed": ("Combined gain vs revised projection","الفرق في المكسب عن التوقع المحدث"),
}


def before(case):
    current="opportunity" if case["initial_verdict"]["economics"].get("available") else "unpriced"
    if case.get("active_plan") or case["verdict"].get("swap_plans"):
        current="recommendation"
    if case.get("approved_recipients"):
        current="approved"
    if case.get("quotes"):
        current="engaged"
    if (case.get("latest_quote") or {}).get("origin_declaration_attached"):
        current="evidence"
    return "submission" if case.get("has_pack") else current


CLAIM_CONFLICT = (
    "The import entry says no preference was claimed, but a refusal cites a claim on this entry. Check the claim and notice.",
    "يفيد قيد الاستيراد بعدم طلب التفضيل، بينما يشير الرفض إلى طلب لهذا القيد. راجع الطلب وإشعار الرفض.",
)


def claim_conflict(values):
    return values.get("claimed") is False and values.get("rejected") is True


def calculate(case, snapshot, docs):
    # Multiple records may corroborate the same amount. No last-write precedence.
    values,links,issues={},defaultdict(list),[]
    pending,disputed=[],[]
    used,dates={},[]
    def issue(code,en,ar):
        issues.append({"key":code,"text":[en,ar]})
    from cepa.outcome_status import issue as conflict_notice
    from cepa.outcome_lots import purchase_basis, summarize
    if case.get("review_basis") == "current_materials" and not snapshot.get("supply"):
        snapshot = {**snapshot, "supply":purchase_basis(case)}
    scope,rolled,errors=summarize(docs,snapshot)
    materials = bool(scope and scope["mode"] == "current_materials")
    purchases = MATERIAL_TOTALS if materials else SOURCING
    required = tuple(k for k in ALL if k not in SOURCING) + purchases
    if conflict := disagreement(docs):
        issues.append(conflict)
    for code,labels in errors:
        issue(code,*labels)
    for k,(value,locators) in rolled.items():
        values[k]=value
        links[k].extend(locators)
    for d in docs:
        if d["status"] in {"confirmed", "pending"} and (notice := conflict_notice(d)):
            issues.append(notice)
        if d["status"]=="pending":
            pending.append(d["id"])
        if d["status"]=="disputed":
            disputed.append(d["id"])
        if d["status"]!="confirmed":
            continue
        used[d["id"]]=d["digest"]
        dates.append(d["decision"]["issued"])
        if scope and d.get("kind")=="supplier" and (materials or d["id"] not in scope["combined"]):
            continue
        for key,r in d["decision"]["facts"].items():
            fact=r["amount"]
            if FACTS[key].field=="money":
                fact=money(fact)
            if key in values and values[key]!=fact:
                issue(key,"Conflicting entries for "+key_label(key)[0],"تضارب في "+key_label(key)[1])
            values[key]=fact
            links[key].append({"id":d["id"],"page":r["page"],"line":r["line"],"hash":d["signature"]})
    if disputed:
        issue("dispute","Review the open dispute and its source records.","راجع الاعتراض والمستندات المرتبطة به.")
    has=lambda ks:all(k in values for k in ks)
    def disagree(keys,code,en,ar):
        if len({values[k] for k in keys if k in values})>1:
            issue(code,en,ar)
    disagree(("declared_aed","assessed_value_aed","comparison_value_aed"),"valuation",
             "Align the declared, assessed and comparable customs values. Confirm amendments.",
             "طابق القيمة المصرّح بها والمقدرة وقيمة المقارنة بعد التعديلات.")
    disagree(("price_aed","buyer_price_aed","settled_aed"),"settlement",
             "Invoice, buyer amount and net settlement differ. Check credits, currency and scope.",
             "الفاتورة وتأكيد المشتري والتسوية مختلفة. راجع العملة والحسومات والنطاق.")
    disagree(("assessed_aed","paid_aed"),"payment",
             "The assessment and net payment differ. Check refunds, part payments and added duty.",
             "اختلف التقييم عن صافي المدفوع. تحقق من الاسترداد والدفعات الجزئية وأي رسم إضافي.")
    def exceeds(a,b):
        return has([a,b]) and values[a]>values[b]
    cost, local, old_cost, old_local = purchases
    if (exceeds(local,cost) or exceeds(old_local,old_cost) or exceeds(cost,"production_aed")
            or exceeds(old_cost,"alt_seller_cost_aed")):
        issue("scope","Check sourcing and production totals. A component exceeds its parent cost.",
              "راجع مجاميع التوريد والتصنيع. تكلفة أحد البنود تتجاوز الإجمالي.")
    if exceeds("seller_duty_aed","paid_aed") or exceeds("alt_seller_duty_aed","alt_duty_aed"):
        issue("duty_share","Seller duty exceeds total duty.","حصة البائع من الرسم أكبر من الإجمالي.")
    v=values
    if has(("seller_transport_aed","freight_aed","insurance_aed")) and v["seller_transport_aed"]>v["freight_aed"]+v["insurance_aed"]:
        issue("freight","The seller’s share exceeds freight and insurance.","تتجاوز حصة البائع تكاليف الشحن والتأمين.")
    if v.get("granted") and (v.get("rejected") or v.get("claimed") is False):
        issue("grant","Preference status conflicts with the claim or rejection notice.",
              "تتناقض الموافقة على التفضيل مع الطلب أو الرفض.")
    if claim_conflict(v):
        issue("claim",*CLAIM_CONFLICT)
    rejected=bool(v.get("rejected") or v.get("claimed") and v.get("granted") is False)
    if v.get("granted") is False and has(("ordinary_aed","paid_aed")) and v["ordinary_aed"]!=v["paid_aed"]:
        issue("difference","A duty difference without preference needs explanation. Check other relief.",
              "يجب تفسير اختلاف الرسم دون تفضيل. راجع الإعفاءات الأخرى.")
    if v.get("granted") and exceeds("paid_aed","ordinary_aed"):
        issue("negative","Paid duty exceeds the ordinary comparison. Check valuation, scope and corrections.",
              "الرسم المدفوع يتجاوز المقارنة العادية. راجع القيمة والنطاق والتصحيح.")
    m={k:None for k in LABELS}
    m.update({k:None for k in FACTS})
    hold=bool(issues or pending)
    # Show sourced facts on a partial result, without presenting contested amounts as totals.
    if not issues:
        m.update(v)
    duty=not hold and has(DUTY)
    purchase=not hold and has(purchases) and bool(v.get("dispatched")) and "settled_aed" in v
    done=not hold and has(required)
    rev=snapshot.get("revised") or {}
    original=snapshot.get("original") or {}
    def delta(name,measure,base,field):
        if m[measure] is not None and base.get(field) is not None:
            m[name]=m[measure]-money(base[field])
    if duty:
        m["documented_duty_reduction_aed"]=v["ordinary_aed"]-v["paid_aed"] if v["granted"] else Decimal(0)
        delta("duty_variance_aed","documented_duty_reduction_aed",original,"gross_aed")
    if purchase:
        m["additional_sourcing_aed"]=v[cost]-v[old_cost]
        m["additional_uae_procurement_aed"]=v[local]-v[old_local]
    if not hold and has(COST) and v.get("dispatched") and has(("assessed_aed",)):
        m["actual_exporter_margin_aed"]=v["settled_aed"]-v["production_aed"]-v["seller_other_aed"]-v["seller_transport_aed"]-v["seller_duty_aed"]
        if has(BUYER):
            m["buyer_landed_aed"]=(v["settled_aed"]+v["freight_aed"]+v["insurance_aed"]-v["seller_transport_aed"]
                                    +v["buyer_other_aed"]+v["paid_aed"]-v["seller_duty_aed"])
        if has(BASELINE):
            m["alternative_margin_aed"]=v["alt_price_aed"]-v["alt_seller_cost_aed"]-v["alt_seller_duty_aed"]
            m["exporter_delta_aed"]=m["actual_exporter_margin_aed"]-m["alternative_margin_aed"]
            m["commercial_duty_difference_aed"]=v["alt_duty_aed"]-v["paid_aed"]
            delta("revision_variance_aed","commercial_duty_difference_aed",rev,"gross_aed")
            if m["buyer_landed_aed"] is not None:
                m["importer_delta_aed"]=(v["alt_price_aed"]+v["alt_buyer_cost_aed"]+v["alt_duty_aed"]
                                          -v["alt_seller_duty_aed"]-m["buyer_landed_aed"])
                m["net_combined_aed"]=m["exporter_delta_aed"]+m["importer_delta_aed"]
                delta("net_variance_aed","net_combined_aed",rev,"combined_delta_aed")
    status=before(case)
    if status=="opportunity" and original.get("benchmark_only"):
        status="unpriced"
    if used:
        status="evidence"
    for match,new in ((v.get("certificate_issued"),"issued"),(v.get("dispatched"),"dispatched"),
                      (v.get("claimed"),"claimed"),("assessed_aed" in v,"customs"),
                      (duty and v.get("granted"),"partial"),(duty and not v.get("granted"),"settled"),
                      (done and v.get("granted"),"reconciled"),(rejected,"rejected"),
                      (pending and not issues,"outstanding"),(issues,"disputed")):
        if match:
            status=new
    missing=[k for k in required if k not in values]
    return {"status":status,"label":STAGES[status],"supplier_scope":None if materials else scope,
            **({"materials_scope":scope} if materials else {}),"metrics":{k:as_number(x) for k,x in m.items()},
            "issues":issues,"pending":pending,"disputed":disputed,"missing":missing,"links":dict(links),
            "evidence":used,"last_evidence_day":max(dates,default=None),"closed":done,
            "duty_supported":duty,"purchase_supported":purchase,"human_review":bool(hold or rejected),
            "projection":snapshot.get("digest"),"case_id":case["case_id"],
            "seal_hash":snapshot.get("seal_hash") if materials and "seal_hash" in snapshot else case.get("seal_hash")}
