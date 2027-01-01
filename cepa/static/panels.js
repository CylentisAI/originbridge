import {h,t,date,days,ic,pct,threshold,aed,vendor,originName,stateName,num,sourceLink,a,button,note,tag,kv,table,details,full,go} from './ui.js'
import {checklist,counts,currentFields,invoiceReview} from './shipping.js'
import {rfq,quoteLink,quoteName,talks} from './review.js'
import {inspectScreen,editPayload,uploadPayload} from './intake.js'
import {eventBody,eventActor,delivery} from './case-log.js'
import {support,formResult} from './tools.js'
import {ruleText} from './rule-text.js'
import {materialCheck,generalRule} from './material-check.js'
import {shipmentScope,importResult,nationalReading,importFacts,comparisonLabel,comparisonBasis} from './destinations.js'

export {editPayload,uploadPayload,formResult}

const references = items => h`<div class="links">${items.map(x=>sourceLink(x.url,x.label))}</div>`
const basis = (k,v) => h`<div class="line-head"><b>${k}</b>${v}</div>`
const raw = v=>details(t('Inspect data','راجع البيانات'),full(v))
function origin(v,base,ship) {
  const current = v.rvc_checks.find(x=>x.method===v.best_rvc_method)
  const other = base?.rvc_checks?.find(x=>x.method===v.best_rvc_method)
  return h`<h3>${v.treaty_name} · ${v.product_hs_code}</h3>
    <p><bdi>${ruleText(v.psr_rule_code)}</bdi></p>
    ${note(h`<strong>${originName(v.status)}</strong><p dir="auto">${v.headline}</p>`,v.status==='QUALIFIES'?'good':'warm')}
    ${importResult(v)}
    ${generalRule(v.evidence)}
    ${materialCheck(v.evidence)}
    ${v.evidence?.legal_controls?.proof&&h`<h4>${t('Proof to confirm','إثبات المنشأ المطلوب')}</h4>
      <p dir="auto">${v.evidence.legal_controls.proof}</p>
      ${details(t('Production and routing conditions','شروط الإنتاج والنقل'),h`<ul>${v.evidence.legal_controls.conditions.map(x=>h`<li dir="auto">${x}</li>`)}</ul>`)}`}
    ${current && h`${basis(t('Value added','القيمة المضافة'),tag(ruleText(current.method)))}
      <p dir="ltr">${current.explanation}</p>
      ${other && other.computed_pct !== current.computed_pct && h`<p dir="ltr">${t('Before','سابقاً')} · ${other.explanation}</p>`}
      ${kv([[t('Value required','النسبة المطلوبة'),pct(current.required_pct)],
        [t('Non-originating inputs','مدخلات غير مستوفية للمنشأ'),aed(v.non_originating_materials_aed)],
        [t('Unverified value included','قيمة غير مؤكدة مدرجة'),aed(v.unverified_materials_aed)],
        [t('Value gap','فجوة القيمة'),aed(v.rvc_shortfall_aed)]])}`}
    ${v.ctc_required && !['NONE','UNSUPPORTED','CHECK','PARTS','WO'].includes(v.ctc_required) && h`<h3>${t('Tariff shift','تغيير التصنيف الجمركي')} · ${v.ctc_required}</h3>
      <p>${v.ctc_required==='CTSH' && t('CTSH tests whether non-originating inputs change six-digit subheading, subject to the rule’s exceptions. ',
        'يفحص شرط CTSH تغير البند الفرعي من ست خانات للمدخلات غير المستوفية للمنشأ، مع مراعاة الاستثناءات. ')}
        ${(v.effective_ctc_passed??v.ctc_passed) ? t('This check passes.','تم اجتياز الفحص.') : t('Check this requirement before proceeding.','راجع هذا الشرط قبل المتابعة.')}</p>
      ${v.evidence?.weight_control?.hold&&note(t("Reconcile all component weights with the declared materials total. The weight calculation alone cannot clear the shipment.",
        "طابق أوزان المكونات مع الوزن الإجمالي للمواد. لا يكفي حساب الوزن وحده لاجتياز الشحنة."),"warm")}
      ${v.ctc_failed_lines.length>0 && full(v.ctc_failed_lines)}`}
    ${v.rvc_checks.length>0 && h`<h3>${t('Value methods','طرق حساب القيمة')}</h3>
      <p>${t('Compare each result to its own threshold. Ex-works and FOB use different price bases.','قارن كل نتيجة بحدها المطلوب. يختلف حساب سعر المصنع عن سعر التسليم على ظهر السفينة.')}</p>
      ${v.rvc_checks.map(x=>details(h`<bdi>${ruleText(x.method)} · ${threshold(x.computed_pct,x.required_pct)} / ${pct(x.required_pct)}</bdi>`,
        h`<p dir="ltr">${x.explanation}</p><small>${x.citation}</small>`))}`}
    ${v.unresolved?.length>0 && h`<h3>${t('Open questions','أسئلة مفتوحة')}</h3>${full(v.unresolved)}`}
    <h3>${t('Treaty references','مراجع الاتفاقية')}</h3>
    ${references(v.evidence.sources.filter(x=>['chapter','rule','implementation'].includes(x.kind)))}
    ${ship.destination_corridor==="UAE-IN" && ship.bom_lines.some(x=>x.packaging_role==="retail") && h`<p class="micro">${t('Retail packages follow the product for this tariff shift. Their origin still counts for the value test. Confirm processing and packaging with the issuing authority.',
      'تتبع عبوات البيع بالتجزئة المنتج في فحص تغيير البند، وتُحتسب في فحص القيمة. تحقق من العملية والتغليف مع الجهة المصدرة.')}</p>`}
    ${raw(v)}`
}

function tariff(v) {
  const e = v.economics
  const ev=v.evidence, line=ev.schedule
  return h`<h3>${v.treaty_name} · HS ${v.product_hs_code}</h3>
    <p>${t('Import date used','تاريخ الاستيراد المستخدم')} · ${date(ev.as_of)}</p>
    ${ev.entry_date_basis&&ev.entry_date_basis!=='import'&&h`<p class="micro">${t('The date is a planning assumption. Confirm customs entry in Edit shipment.','هذا تاريخ مفترض للتخطيط. أكّد تاريخ الدخول الجمركي في تعديل الشحنة.')}</p>`}
    ${ev.national?.shipment_scope&&tag(shipmentScope(ev.national))}
    ${e?.available&&tag(comparisonBasis(ev.national))}
    ${e?.available ? h`${kv([[t('Assumed customs value','القيمة الجمركية المفترضة'),aed(e.basis_aed)],
      [comparisonLabel(ev.national,e.comparison_label),pct(e.comparison_pct)],[t('Preferential rate','معدل التفضيل'),pct(e.preference_pct)],
      [t('Assumed surcharge on duty','رسم إضافي مفترض على الرسوم'),pct(e.assumed_surcharge_pct)],
      [t('Reference amount','المبلغ المرجعي'),aed(e.comparison_aed)],[t('Published agreement amount','الرسم المنشور في الاتفاقية'),aed(e.preference_aed)],
      [t('Potential duty reduction','التخفيض الجمركي المحتمل'),aed(e.buyer_gross_aed)]])}
      ${e.lower_duty_aed!=null&&note(t(`Ordinary duty is lower by ${aed(-e.published_spread_aed)}. ${e.lower_duty_rule||''}`,
        `الرسم العادي أقل بمقدار ${aed(-e.published_spread_aed)}. ${e.lower_duty_rule||''}`),'','info')}
      ${note(t('Confirm the actual alternative rate, value, date, levies and exemptions with a broker. No relief has been obtained.',
        'تحقق من القيمة والمعدل البديل والتاريخ والرسوم والإعفاءات مع وسيط. لم يتحقق وفر فعلي.'),'','info')}` :
      note(e?.reason || t('No supported duty comparison.','لا توجد مقارنة رسوم مدعومة.'),'warm','warn')}
    ${(!line||ev.legal_controls)&&nationalReading(ev.national)}
    ${line && !ev.legal_controls && h`<h3>${t('Agreement staging','مراحل الاتفاقية')}</h3>
      <p dir="ltr">${line.code} · ${line.modality} · ${line.page?'p. '+line.page+' · ':'row '}${line.serial}</p>
      <div class="picks">${line.rates_pct.map((r,i)=>tag(t('Year ','السنة ')+(i+1)+' · '+pct(r),i+1===line.year?'good':''))}</div>
      ${ev.notification && h`<p class="micro">${ev.notification.matches_stage ?
        t('The published stage matches Table I.','تتطابق المرحلة المنشورة مع الجدول الأول.') :
        t('Check the notification for this shipment date.','تحقق من الإخطار لتاريخ الشحنة.')}</p>`}`}
    ${line&&!ev.legal_controls&&importFacts(ev.national)}
    <h3>${t('Official sources','مصادر رسمية')}</h3>${references(ev.sources)}
    <p class="micro" dir="ltr">v${ev.version} · ${ev.retrieved}</p>${raw(ev)}`
}

function materials(s) {
  const ship=(s.c||s.run).shipment
  const rates=(s.c||s.run).verdict.evidence.illustrative_fx_to_aed||{}
  const target=s.c?.target_line_id || s.run.verdict.swap_plans[0]?.swaps[0]?.line_id
  return h`<h3 dir="auto">${ship.product_name}</h3>
    <p dir="auto">${ship.exporter_name} · ${ship.exporter_zone}</p>
    ${kv([['FOB',aed(ship.fob_value_aed)],['EXW',aed(ship.ex_works_value_aed)],
      [t('Direct labour','عمل مباشر'),aed(ship.direct_labor_aed)],[t('Direct overhead','مصروفات مباشرة'),aed(ship.direct_overhead_aed)]])}
    <h3>${t('Bill of materials','قائمة المواد')}</h3>
    ${ship.bom_lines.map(row=>details(h`<div class="line-head"><bdi>${row.line_id} · ${row.origin_country||'—'}</bdi>
       ${aed(row.cost_aed)}</div><span dir="auto">${row.description}</span> ${row.line_id===target && tag(t('Target','مستهدف'),'good')}`,
      h`${kv([['HS',row.hs_code],[t('Supplier','المورد'),row.supplier_name||'—'],
        ...(row.cost_foreign!=null && rates[row.currency] ? [
          [t('Original value','القيمة الأصلية'),row.currency+' '+num(row.cost_foreign,14)],
          [t('Illustrative rate · verify','سعر تقريبي · تحقّق منه'),'1 '+row.currency+' = AED '+rates[row.currency]]
        ] : []),
        [t('Can switch','يمكن استبداله'),row.swappable?t('Yes','نعم'):t('No','لا')],
        [t('Origin supported in input','المنشأ مؤكد في المدخلات'),row.origin_verified?t('Yes','نعم'):t('No','لا')],
        [t('Reference','مرجع'),row.source_reference],[t('Declaration expiry','انتهاء الإقرار'),date(row.declaration_expiry_date)]])}`,row.line_id===target))}
    <div class="actions">${button('edit',t('Edit a copy','عدّل نسخة'),'btn','edit')}
      ${button('json',t('Download JSON','حمّل JSON'),'inline','download')}</div>
    ${details(t('Complete shipment input','كامل بيانات الشحنة'),full(ship))}`
}

function issuance(audit) {
  const service = audit.certificate_service
  if (!service) return ''
  return h`<section class="fieldline">
    ${basis(t('India certificate application','طلب شهادة المنشأ للهند'),tag(t('Outside this check','خارج نطاق الفحص'),'warn'))}
    <p>${t('Confirm factory registration and approval with the UAE ministry. Check the commercial invoice and, for a trading company, the factory purchase certificate. Allow time for processing. Fees are separate.',
      'تحقق مع الوزارة من تسجيل المصنع واعتماده وراجع الفاتورة التجارية وشهادة الشراء من المصنع إذا كانت الجهة المصدرة شركة تجارية. خصص وقتاً للإجراءات والرسوم منفصلة.')}</p>
    <div class="links">${sourceLink(service.url,t('UAE ministry · application requirements','الوزارة · متطلبات الطلب'))}</div>
  </section>`
}

function documents(r) {
  const d=r.doc_audit
  return h`<h3>${t('Document check','فحص المستندات')}</h3>
    ${counts(d)}
    <p>${t('This shipment workflow checks four document types. Keep originals separately. These checks cannot establish authenticity or bank acceptance.',
      'يفحص هذا المسار أربعة أنواع من المستندات. احتفظ بالأصول منفصلة. لا يثبت الفحص صحة المستندات أو قبول البنك.')}</p>
    ${r.sample_fields_available&&button('complete-sample',t('Add sample documents','إضافة مستندات تجريبية'),'btn','docs')}
    ${invoiceReview(r)}
    ${checklist(r)}
    ${d.discrepancies.map(x=>h`<section class="fieldline">
      ${basis(x.category,tag(x.doc_ids.join(' · '),'warn'))}
      ${kv([[t('Expected','المتوقع'),x.expected],[t('Found','الفعلي'),x.found]])}
      <small dir="auto">${x.fix_action}</small></section>`)}

    ${d.missing_fields.length>0 && h`<h3>${t('Missing fields','حقول ناقصة')}</h3>${full(d.missing_fields)}`}
    ${issuance(d)}
    <h3>${t('Submitted fields','الحقول المقدمة')}</h3>
    ${d.documents.map((doc,i)=>details(h`<bdi>${doc.doc_id}</bdi> · ${doc.title}`,
      h`${kv(currentFields(r.shipment.supporting_docs[i]))}
        ${details(t('Original intake text','نص الإدخال الأصلي'),h`<p dir="auto">${r.shipment.supporting_docs[i].text}</p>`)}
        ${doc.observations?.length>0 && kv(doc.observations.map(o=>[o.line_id+' · '+o.property.replaceAll('_',' '),o.value]))}
        ${kv(d.comparisons.filter(x=>x.doc_id===doc.doc_id).map(x=>[x.field,x.passed ? t('Matches','متطابق') : t('Review','مراجعة')]))}`))}
    ${raw(d)}`
}

function candidates(s,data) {
  const c=s.c
  if(c?.negotiation&&(!c.selected_supplier||c.negotiation.selection_held))return talks(c)
  const p=c?.active_plan || s.run.verdict.swap_plans[0]
  const swap=p?.swaps?.[0]
  const rows=c?.candidate_suppliers || swap?.recommended_suppliers || []
  return h`<h3>${rows.some(r=>!r.supplier_id?.startsWith('AE-SAMPLE-'))?t('Directory leads','جهات الدليل'):t('Simulated options','خيارات تجريبية')}</h3>
    <p dir="auto">${swap?.line_id} · ${swap?.description}</p>
    ${c && note(t('Each request uses the lowest extra cost among untried candidates with positive combined benefit and an estimate inside the remaining time. Actual replies supersede estimates.',
      'يختار النظام من بين الخيارات غير المجربة أقل تكلفة إضافية مع صافي منفعة موجب ووقت ضمن المهلة. الردود تحل محل التقديرات.'))}
    ${rows.map(row=>{
      const q=c?.quotes?.filter(x=>x.supplier_id===row.supplier_id).at(-1)
      return h`<section class="fieldline">
      ${basis(vendor(row)+' · '+row.zone_or_city,
        tag(q?t('Reply received','تم الرد'):row.supplier_id===c?.selected_supplier_id?t('Selected','محدد'):t('Estimate','تقدير'),row.supplier_id===c?.selected_supplier_id?'good':''))}
      ${kv([[t('Estimated time','المهلة التقديرية'),days(row.estimated_lead_time_days)],
        [t('Estimated premium','الزيادة التقديرية'),row.estimated_extra_aed!=null ? aed(row.estimated_extra_aed) : pct(row.indicative_price_delta_pct)],
        ...(q?[[t('Reply','الرد'),h`${deliveryTerm(q)} · ${aed(q.quoted_price_aed)}`]]:[])])}
      ${q ? h`<p dir="auto">${q.outcome_note}</p>${quoteLink(q)}` : row.exclusions?.length>0 && h`<small>${row.exclusions.join(' · ')}</small>`}</section>`
    })}
    ${swap?.description && swap.recommended_suppliers.some(x=>x.categories.includes('cosmetic_packaging')) && h`
    <h3>${t('Separate packaging research','بحث منفصل عن التغليف')}</h3>
    <p>${t('Public product leads only. No relationship, capability, price, origin or response is implied. No simulated quote belongs to these firms.',
      'جهات للبحث من صفحات عامة. لا نفترض وجود علاقة أو تأهيل أو سعر أو منشأ أو رد. لا تمثل عروض المحاكاة هذه الشركات.')}</p>
    <div class="links">${data.research_leads.map(x=>sourceLink(x.url,x.name+' · '+x.focus))}</div>`}`
}

function deliveryTerm(q) {
  return q.issues?.length ? t('Unconfirmed','غير مؤكد') : days(q.lead_time_days)
}

function quotes(c) {
  if(c.negotiation&&(!c.selected_supplier||c.negotiation.selection_held))return talks(c)
  return h`${note(t('Only the generated examples include a simulated declaration page. Uploaded offers require your review. No independent issuer verification.',
     'تتضمن الأمثلة المولّدة فقط صفحة إقرار تجريبية. تتطلب العروض المرفوعة مراجعتك. لم نتحقق من الجهة المصدرة.'))}
    ${c.quotes.slice().reverse().map(q=>h`<section class="log-entry">
      ${basis(h`${quoteName(q)} · ${date(q.received_at,true)}`,tag(stateName(q.outcome)))}
      <p dir="auto">${q.outcome_note}</p>
      ${quoteLink(q)}
      ${kv([[t('Quoted price','السعر'),aed(q.quoted_price_aed)],[t('Delivery','التسليم'),deliveryTerm(q)],
        [t('Quote expires','صلاحية العرض'),date(q.quote_valid_until)],
        [t('Declaration expires','صلاحية الإقرار'),date(q.origin_declaration_valid_until)],
        [t('Quantity and specification','الكمية والمواصفات'),q.evidence_review?.fit_basis==='SIMULATED'
          ? t('Assumed in sample','افتراض في المثال') : q.evidence_review?.fit_basis==='USER_CONFIRMED'
          ? t('Confirmed by reviewer','أكّدها المراجع') : t('Unconfirmed','غير مؤكد')],
        [t('Review','المراجعة'),q.evidence_review?.reference||t('Unconfirmed','غير مؤكد')]])}
      ${q.evidence_spans?.length>0 && details(t('Extracted phrases','العبارات المستخرجة'),
        h`<ul>${q.evidence_spans.map(x=>h`<li dir="auto">${x.text}</li>`)}</ul>`,true)}
      ${raw(q)}
    </section>`)}`
}

function costs(c) {
  if(c.review_basis==='current_materials'){
    const deal=c.deal
    return h`<h3>${t('Existing materials','المواد الحالية')}</h3>
      ${kv([[t('Duty comparison','أساس مقارنة الرسوم'),comparisonBasis(c.verdict.evidence.national)],
        [t('Potential duty difference','فرق الرسم المحتمل'),deal?aed(deal.buyer_gross_aed):t('Unpriced','دون تسعير')],
        [t('Additional sourcing cost','تكلفة التوريد الإضافية'),aed(0)],
        [t('Agreed buyer contribution','مساهمة المشتري المتفق عليها'),t('No terms established','لم تتحدّد شروط')]])}
      ${note(t('The original inputs pass the modelled test. Actual relief requires the importer’s assessment.',
        'اجتازت المدخلات الأصلية الفحص التقديري. يتطلب الوفر الفعلي تقييم الاستيراد.'))}
      <a class="btn" href="/operations?tab=margin&lang=${t('en','ar')}&case=${c.case_id}">${t('Test buyer terms','اختبر شروط المشتري')}</a>`
  }
  if(!c.active_plan?.swaps?.length)return talks(c)
  const d=c.deal
  return h`<h3>${t('One shipment · conditional','شحنة واحدة · مشروط')}</h3>
    ${kv([[t('Original input','المكوّن الأصلي'),aed(c.active_plan.swaps[0].current_cost_aed)],
      [t('New quote','العرض الجديد'),aed(c.latest_quote.quoted_price_aed)],[t('Cost change','تغير التكلفة'),aed(d.switch_cost_aed)],
      [t('Duty comparison','أساس مقارنة الرسوم'),comparisonBasis(c.verdict?.evidence?.national)],
      [t('Potential duty difference','فرق الرسم المحتمل'),aed(d.buyer_gross_aed)],
      [t('Combined net before other costs','الصافي المشترك قبل المصاريف الأخرى'),aed(d.combined_net_aed)],
      [t('Contribution to cover extra cost','المساهمة لتغطية الزيادة'),aed(d.transfer_to_preserve_exporter_aed)],
      [t('Share of duty difference','نسبة من فرق الرسم'),pct(d.share_to_preserve_exporter_pct)],
      ...(c.has_pack ? [[t('Assumed contribution','المساهمة المفترضة'),aed(d.assumed_transfer_aed)],
        [t('Buyer change','التغير للمشتري'),aed(d.buyer_increment_aed)],[t('Exporter change','للمصدّر'),aed(d.exporter_increment_aed)]]:[])])}
    ${note(t('The contribution is illustrative. Changing the transaction price can change valuation, tariffs and origin. Recheck all three before agreeing terms.',
      'المساهمة للتوضيح فقط. يُعاد فحص القيمة والرسوم والمنشأ عند تغيير السعر.'))}
    <h3>${t('Factory-gate headroom','هامش سعر المصنع')}</h3>
    <p>${t('Ex-works less listed material costs, direct labour and direct overhead. Other costs and taxes are outside the estimate.',
      'سعر المصنع مطروحاً منه تكاليف المواد والعمل والمصروفات المباشرة المدرجة. لا يشمل مصاريف أخرى أو الضرائب.')}</p>
    ${kv([[t('Before','قبل'),aed(d.exporter_exw_headroom_before_aed)],[t('After, before any contribution','بعد التغيير وقبل أي مساهمة'),aed(d.exporter_exw_headroom_after_aed)]])}
    <h3>${t('After the materials arrive','بعد وصول المواد')}</h3>
    ${kv([[t('Inputs due','آخر موعد للتوريد'),date(c.deliver_by)],
      [t('Shipment by','آخر موعد للشحن'),date(c.ship_by||c.deliver_by)],
      [t('Time reserved','الوقت المحجوز'),days(c.post_delivery_days||0)],
      [t('Days still unallocated','الأيام غير المخصصة'),days(c.latest_quote.unallocated_days)]])}
    <p>${t('This compares delivery promises with the time you reserved. Confirm production capacity, inspections and dispatch with the factory. Set the allowance in Edit a copy.',
          'تُقارن مواعيد التسليم بالوقت المحجوز. تأكد من الطاقة الإنتاجية والفحوص والشحن مع المصنع. حدد المهلة عند تعديل نسخة.')}</p>
    ${issuance(c.doc_audit)}
    ${tariff(c.verdict)}`
}
function activity(s) {
  const c=s.c
  const trace=s.run.trace
  const events=c?.events || trace.map(x=>({seq:x.step, actor:x.stage, summary:x.action, to_state:x.outcome,payload:x}))
  return h`<p>${c?t('From initial screening to the latest decision. Only a delivery receipt confirms receipt by a handset.','من الفحص الأولي إلى آخر قرار مسجل. يؤكد إيصال التسليم وحده وصول الرسالة إلى الهاتف.'):
    t('Server analysis only. Human response, document intake and network time are excluded.','وقت التحليل على الخادم فقط، دون وقت الإدخال والاتصال والمراجعة البشرية.')}</p>
    ${!c && basis(t('Analysis time','زمن التحليل'),h`${s.run.telemetry.total_duration_ms} ms`)}
    ${delivery(c)}
    ${events.map(e=>h`<section class="log-entry">
      <div class="line-head"><b>${e.seq} · ${eventActor(e)}</b>${e.created_at && h`<time>${date(e.created_at,true)}</time>`}</div>
      <p>${eventBody(e)}</p><small dir="auto">${c?stateName(e.to_state):e.to_state}</small>
      ${details(t('Tool record','تفاصيل الإجراء'),full(c?e:e.payload))}
    </section>`)}
    ${c && details(t('Case notes and drafts','ملاحظات الحالة والمسودات'),h`${c.messages.map(m=>h`<div class="letter"><b>${m.sender_role}</b><p dir="auto">${t(m.body_en,m.body_ar)}</p></div>`)}`)}
    ${button('result',t('Download analysis JSON','تنزيل التحليل JSON'),'btn','download')}`
}

export function panel(key,s,value,data) {
  const c=s.c, r=c||s.run
  switch(key) {
    case 'origin': return [t('Origin calculation','حساب المنشأ'), origin(r.verdict,c?.initial_verdict,r.shipment)]
    case 'tariff': return [t('Tariff & sources','التعرفة والمصادر'),tariff(r.verdict)]
    case 'materials': return [t('Shipment details','تفاصيل الشحنة'),materials(s)]
    case 'docs': return [t('Document checks','فحص المستندات'),documents(r)]
    case 'activity': return [t('Decision log','سجل القرارات'),activity(s)]
    case 'candidates': return [t('Supplier comparison','مقارنة الموردين'),candidates(s,data)]
    case 'quotes': return [t('Quote evidence','أدلة العروض'),quotes(c)]
    case 'costs': return [t('Commercial review','المراجعة التجارية'), costs(c)]
    case 'rfq': if(!c?.rfq || !c.selected_supplier)return [t('Supplier talks','مفاوضات الموردين'),talks(c)]
      return [t('Quotation request','طلب عرض سعر'), h`
      ${basis(c.conversation?t('Request · check activity for receipts','طلب · راجع إيصالات النشاط'):t('Unsent draft','مسودة غير مرسلة'),tag(vendor(c.selected_supplier),'good'))}
      <div class="actions">${['en','ar'].map(l=>button('rfq',l==='en'?'English':'العربية','choice','',l,h`aria-pressed="${value===l?'true':'false'}" lang="${l}"`))}</div>
      ${rfq(c,value)}
      ${c.conversation?h`<a class="btn primary" href="/whatsapp?lang=${t('en','ar')}&case=${c.case_id}">${t('Return to WhatsApp','عودة إلى واتساب')}</a>`:c.state.includes('APPROVAL') && !c.state.includes('FINAL') && button('approve',go(t('Approve request to ','اعتمد الطلب إلى ')+vendor(c.selected_supplier)),'btn primary')}`]
    case 'edit': case 'import': case 'reply': return inspectScreen(key,s)
    default: return support(key,s,value,data)
  }
}
