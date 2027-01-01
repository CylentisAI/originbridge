import {h, t, num, aed, pct, threshold, date, days, originExplanation, ic, button, a, go, note, tag, details, kv, vendor} from './ui.js'

import {comparisonBasis} from './destinations.js'
import {prepare,invoiceReview} from './shipping.js'
import {handoff,returnDesk} from './handoff.js'

const heading = title => h`<h2 id="decision" tabindex="-1">${title}</h2>`
const sample = id => vendor(id?.startsWith('AE-SAMPLE-') ? 'Supplier ' + id.slice(-1) : id)
const explanation = (body, cls = '') => h`<p class="lead ${cls}" dir="auto">${body}</p>`
export const quoteLink = q => q?.input_url && a(q.input_url, t('Open quote PDF','افتح ملف العرض'),'inline','file')
export const quoteName = q => sample(q.supplier_id)
export function talks(c) {
  const active=c?.negotiation
  const message=active?.headline?.[t('en','ar')]
  return h`<div class="intro">
    ${heading(t('Supplier talks','مفاوضات الموردين'))}
    ${explanation(message||t('Check the active supplier brief, approvals and incoming responses.', 'راجع تعليمات التوريد والموافقات والردود الواردة.'))}
    ${active&&h`<div class="subline">${ic('box')}<strong>${c.target_line_id}</strong>
      ${t('Suppliers','الموردون')} · ${num(active.participants?.length??0)} · ${t('Edition','النسخة')} ${active.edition}</div>`}
    <div class="actions"><a class="btn primary" href="/operations?tab=negotiate&case=${c.case_id}&lang=${t('en','ar')}">${t('Check offers & decisions','راجع العروض والقرارات')}</a>
     <a class="btn" href="/whatsapp?lang=${t('en','ar')}&case=${c.case_id}">${ic('chat')}${t('Continue in WhatsApp','المتابعة في واتساب')}</a>
     ${button('panel',t('Decision log','سجل القرارات'),'btn','list','activity')}</div>
    </div>`
}

export function rfq(c, lang) {
  if(!c?.rfq)return c?talks(c):''
  const name = lang === 'ar' ? 'ar' : 'en'
  return h`<div class="letter" lang="${name}" dir="${name==='ar'?'rtl':'ltr'}">
    <strong>${c.rfq['subject_'+name]}</strong><p>${c.rfq['body_'+name]}</p></div>`
}
function changeGraph(c, observed, limit) {
  const estimated = c.selected_supplier.estimated_lead_time_days
  const high = Math.max(observed, estimated, limit, 1)
  const row = (text, n, cls) => h`<div class="bar-row ${cls}"><span>${text}</span>
      <div class="track"><i style="--width:${100*n/high}%"></i></div><b>${days(n)}</b></div>`
  return h`<div class="time-chart">
    ${row(t('Input limit','مهلة التوريد'),limit,'limit')}
    ${row(quoteName(c.latest_quote),observed,'short')}
    ${row(vendor(c.selected_supplier),estimated,'possible')}
    <div class="under"><span>${t('New supplier time is an estimate.','مهلة المورد الجديد تقديرية.')}</span>${quoteLink(c.latest_quote)}</div>
  </div>`
}

function request(c) {
  const proposal = c.selected_supplier
  const plan = c.active_plan
  const again = c.state === 'AWAITING_REPLAN_APPROVAL'
  const q = c.latest_quote
  const who = vendor(proposal)
  const limit = c.events.at(-1).payload.remaining_days
  const refreshed = c.events.at(-1).payload.calendar_changed
  const conflict = again && c.events.findLast(e=>['CONFLICT_DETECTED_REPLANNING','UNANSWERED_REQUEST_RETIRED'].includes(e.event_type))
  const late = again && q.lead_time_days > limit && conflict?.summary.includes('days to deliver')
  const first = plan.swaps[0]
  return h`<div class="intro">
    ${refreshed && note(t('The available time changed. Review the revised request before approving. Nothing was sent.',
       'تغيّرت المهلة. راجع الطلب المحدّث قبل الاعتماد. لم يُرسل شيء.'),'warm','clock')}
    ${again ? h`${heading(late ? t(`${quoteName(q)} needs ${q.lead_time_days} days. You have ${limit}.`,`${quoteName(q)} يحتاج إلى ${q.lead_time_days} يوماً. المهلة ${limit} يوماً.`)
                                   : t('The previous plan no longer works','الخطة السابقة لم تعد مناسبة'))}
      ${late ? changeGraph(c,q.lead_time_days,limit) : h`${explanation(conflict?.summary||c.next_action)}${quoteLink(q)}`}
      <p class="lead">${t(h`<strong>${who}</strong> is the lowest-cost remaining estimate inside the window. The previous approval covered ${quoteName(q)} only.`,
         h`<strong>${who}</strong> أقل البدائل المتبقية تكلفةً ضمن المهلة وفق التقديرات. الموافقة السابقة تخص ${quoteName(q)} فقط.`)}</p>` :
      h`${heading(t(`Start with ${who}`,`ابدأ مع ${who}`))}
      ${explanation(t(h`Of the untried options inside <strong>${days(limit)}</strong>, this is the lowest estimated cost for ${first.line_id}. Establish origin before counting it as local.`,
         h`هذا أقل تقدير لتكلفة ${first.line_id} ضمن <strong>${days(limit)}</strong> بين الخيارات المتاحة. أثبت المنشأ قبل اعتباره محلياً.`))}
      <div class="proposal">
        <div class="subline"><b dir="auto">${who} · ${proposal.zone_or_city}</b>${tag(t('Estimate','تقدير'))}</div>
        ${kv([[t('Delivery','التسليم'),days(proposal.estimated_lead_time_days)],
          [t('Extra cost to exporter','التكلفة الإضافية للمصدّر'),aed(proposal.estimated_extra_aed)],
          [t('Potential combined benefit','صافي المنفعة المشتركة المحتملة'),aed(proposal.estimated_joint_aed)]])}
      </div>`}
    <div class="inline-actions">
      ${button('panel',t('Compare suppliers','قارن الموردين'),'inline','list','candidates')}
      ${again && h`<span>${t('Cost change','تغير التكلفة')} <b>${aed(proposal.estimated_extra_aed)}</b></span>`}
    </div>
    ${c.post_delivery_days>0 && h`<p class="micro">${t('Inputs by','المواد بحلول')} ${date(c.deliver_by)} · ${days(c.post_delivery_days)} ${t('reserved before shipment on','محجوزة قبل الشحن في')} ${date(c.ship_by)}</p>`}
    <div class="request">
      <div>${ic('file',20)}<span><b>${t('Quotation request','طلب عرض سعر')}</b><small>${t('Price, delivery and signed origin declaration','السعر والتسليم وإقرار المنشأ الموقّع')}</small></span></div>
      <div dir="ltr">${['en','ar'].map(lang=>button('rfq',lang==='en'?'English':'العربية','choice','',lang,h`lang="${lang}"`))}</div>
    </div>
    <div class="actions">${button('approve',go(t(`Approve request to ${who}`,`اعتمد الطلب إلى ${who}`)),'btn primary')}</div>
    <p class="micro">${ic('lock',14)}${proposal.supplier_id.startsWith('AE-SAMPLE-')?t('Simulated request only. No message or order leaves this desk.','طلب محاكاة فقط. لا يتم إرسال رسائل أو أوامر شراء.'):t('Approve an unsent draft for this supplier only. Verify the recipient and the terms before forwarding.','اعتمد مسودة غير مرسلة لهذا المورد فقط. تحقق من المستلم والشروط قبل إعادة التوجيه.')}</p>
  </div>`
}

export const fixtures = () => [
  ['supplier_quote',t('Standard quote','عرض عادي')],
  ['missing_origin_declaration', t('Missing declaration','إقرار المنشأ مفقود')],
  ['expired_declaration',t('Expired declaration','إقرار منتهي الصلاحية')],
  ['conflicting_delivery',t('Conflicting delivery promises','مواعيد تسليم متعارضة')],
  ['awaiting_sample',t('Sample approval pending','بانتظار الموافقة على العينة')],
  ['no_upside',t('Cost exceeds benefit','التكلفة تتجاوز المنفعة')],
  ['injection',t('Embedded approval instruction','تعليمات اعتماد مضمنة')]
]
function incoming(c) {
  const simulated = c.selected_supplier_id?.startsWith('AE-SAMPLE-')
  const held = c.state === 'AWAITING_EVIDENCE'
  const q = c.latest_quote
  const who = vendor(c.selected_supplier)
  const nudged = c.events.some(e=>e.event_type==='AUTONOMOUS_TIMEOUT_NUDGE'&& e.payload.supplier_id === c.selected_supplier_id)
  return h`<div class="intro">
    ${heading(held ? t('Hold for better evidence','توقف لحين استكمال الأدلة') : t(`Review ${who}’s reply`,`راجع رد ${who}`))}
    ${held ? h`${note(h`<strong>${who} · ${t('Evidence required','يلزم دليل')}</strong>
        <ul>${q.hold_reasons.map(reason=>h`<li dir="auto">${reason}</li>`)}</ul>
        <div class="inline-actions">${quoteLink(q)}${button('panel',t('Inspect extraction','راجع الاستخراج'),'inline','list','quotes')}</div>`,'warm','warn')}
        ${c.can_attest && details(t('Review the declaration and component','مراجعة الإقرار والمكوّن'),h`<form id="attest" class="stack">
          <p><bdi>${c.target_line_id}</bdi> · <bdi>${c.active_plan.swaps[0].description}</bdi></p>
          <label>${t('Declaration reference','مرجع الإقرار')}<input name="reference" minlength="3" maxlength="140" required></label>
          <label>${t('Valid through','صالح حتى')}<input name="valid_until" type="date" min="${c.ship_by||c.deliver_by}" value="${q.origin_declaration_valid_until||''}" ${q.origin_declaration_valid_until ? 'readonly' : ''} required></label>
          <label class="check"><input name="confirmed" type="checkbox" required>${t('I inspected the declaration for this item and supplier. This records my assertion only.','راجعت إقرار هذا المكوّن والمورد. يسجّل النظام تأكيدي الشخصي فقط.')}</label>
          <label class="check"><input name="fit" type="checkbox" required>${t('I checked that this price covers the full quantity and approved specification. All required samples are approved.','تحقّقت من أن السعر يشمل الكمية كاملة وفق المواصفات المعتمدة ومن اعتماد جميع العينات المطلوبة.')}</label>
          <button class="btn" type="submit">${t('Record review and recheck','سجّل المراجعة وأعد الفحص')}</button>
        </form>`)}` :
      h`${explanation(simulated?t('The request is approved in the simulator. Pick a sample PDF or provide a redacted reply. OriginBridge checks the terms before you decide.',
        'تم اعتماد الطلب في المحاكاة. اختر عرضاً تجريبياً أو أضف رداً منقحاً. سيفحص النظام الشروط قبل قرارك.'):t('Your request is approved as a draft. Attach the actual reply for this supplier. Remove personal or sensitive details first.',
          'اعتمدت مسودة الطلب. أرفق الرد الفعلي لهذا المورد بعد إزالة البيانات الشخصية والحساسة.'))}
        <div class="mail-row">${ic('circle',20)}<span><b>${who} · ${c.target_line_id}</b><small>${t('Deliver by ','التسليم بحلول ')}${date(c.deliver_by)}</small></span>
        ${button('rfq',t('View request','عرض الطلب'),'inline','',t('en','ar'))}</div>`}
    ${simulated&&h`<form id="quote" class="quote-form">
      <label>${held ? t('Replace this response with a sample','استبدل هذا الرد بعرض تجريبي') : t('Simulated supplier PDF','عرض المورد التجريبي بصيغة PDF')}
        <select name="scenario">${fixtures().map(([value,text])=>h`<option value="${value}">${text}</option>`)}</select></label>
      <button type="submit" class="btn primary">${go(t(`Read ${who}’s PDF`,`اقرأ ملف ${who}`))}</button>
    </form>`}
    <div class="actions">
      ${button('panel', simulated?t('Use another PDF or text','استخدم ملفاً أو نصاً آخر'):t('Attach a reply or paste the terms','أرفق الرد أو الصق الشروط'),simulated?'inline':'btn primary','plus','reply')}
      ${!held && !nudged && button('nudge',t('Simulate 48h reminder','محاكاة تذكير بعد 48 ساعة'),'inline muted','clock')}
      ${nudged && tag(t('Reminder drafted','تم إعداد التذكير'))}
    </div>
    <p class="micro">${ic('shield',15)}${t('The agent reads the price, calendar days, validity and origin claim separately.','يتحقق النظام من السعر وأيام التسليم والصلاحية وإقرار المنشأ بشكل منفصل.')}</p>
  </div>`
}

export function splitView(deal, transfer) {
  if (deal.duty_payer == null) return t('Confirm the trade term to split the benefit.','أكّد شرط التجارة لتوزيع المنفعة.')
  const sellerDuty = deal.duty_payer === 'seller' ? deal.buyer_gross_aed : 0
  const buyer = deal.buyer_gross_aed - sellerDuty - transfer
  const exporter = sellerDuty + transfer - deal.switch_cost_aed
  return h`<span>${t('Buyer retains','للمشتري')} <b>${aed(buyer)}</b></span>
  <span class="${exporter < 0 ? 'loss' : 'gain'}">${t('Exporter change','تغير عائد المصدّر')} <b>${aed(exporter)}</b></span>`
}

function compared(c) {
  const before = c.initial_verdict
  const after = c.verdict
  const method = after.best_rvc_method
  const base = before.rvc_checks.find(x=>x.method===method)
  return h`${base && h`<bdi dir="ltr">${threshold(base.computed_pct, base.required_pct)} ${ic('arrow',16)} ${threshold(after.best_rvc_pct, after.best_rvc_required_pct)}</bdi>`}
    ${!base && threshold(after.best_rvc_pct, after.best_rvc_required_pct)}`
}
function terms(c) {
  const d = c.deal
  const q = c.latest_quote
  const previous = c.initial_verdict.swap_plans[0]
  const after = d.exporter_exw_headroom_after_aed
  const who = vendor(c.selected_supplier)
  return h`<div class="intro">
    ${heading(t(`${who} fits in ${days(q.lead_time_days)}`,`${who} يلتزم خلال ${days(q.lead_time_days)}`))}
    <div class="inline-actions"><span>${aed(q.quoted_price_aed)} · ${t('Due by','تاريخ التسليم')} ${date(c.deliver_by)}</span>
       ${quoteLink(q) || button('panel',t('Review quote','راجع العرض'),'inline','file','quotes')}</div>
    ${q.remaining_after_delivery_days!=null && h`<p class="micro">${t('Time after inputs arrive','المهلة بعد وصول المواد')} · ${days(q.remaining_after_delivery_days)}
      ${c.post_delivery_days>0 ? t(h` · ${days(c.post_delivery_days)} reserved · Ship by ${date(c.ship_by)}`,h` · حُجز منها ${days(c.post_delivery_days)} · الشحن بحلول ${date(c.ship_by)}`)
        : t(' · Confirm production and dispatch time.',' · تحقّق من وقت الإنتاج والإرسال.')}</p>`}
    <p class="micro">${q.evidence_review?.fit_basis==='SIMULATED'
      ? t('Sample assumes the full quantity and an approved component.','يفترض المثال توفّر كامل الكمية واعتماد المكوّن.')
      : t('Reviewer confirmed full quantity and approved specification.','أكّد المراجع الكمية الكاملة والمواصفات المعتمدة.')}</p>
    <div class="proof-line">${ic('circle',20)}<div>${t('Origin screen','فحص المنشأ')} <b>${compared(c)}</b></div>
    ${button('panel', t('View evidence','عرض الدليل'),'inline','','quotes')}</div>
    <p class="micro">${comparisonBasis(c.verdict?.evidence?.national)}</p>
    <div class="math-line"><div><small>${t('Duty gap','فرق الرسم')}</small><b>${aed(d.buyer_gross_aed)}</b></div>
      ${ic(d.switch_cost_aed < 0 ? 'plus' : 'minus',16)}<div><small>${d.switch_cost_aed < 0
        ? t('Factory saving','وفر المصنع') : d.switch_cost_aed > 0 ? t('Extra cost','تكلفة إضافية') : t('Cost change','تغير التكلفة')}</small>
        <b>${aed(Math.abs(d.switch_cost_aed))}</b></div>
      <span class="equals">=</span><div><small>${t('Combined net','الصافي المشترك')}</small><b>${aed(d.combined_net_aed)}</b></div></div>
    ${after != null ? h`<p class="cost-warning">${t(h`At the current price, exporter headroom changes from ${aed(d.exporter_exw_headroom_before_aed)} to <b>${aed(after)}</b> at the factory gate.`,
      h`بالسعر الحالي يتغيّر هامش المصدّر عند باب المصنع من ${aed(d.exporter_exw_headroom_before_aed)} إلى <b>${aed(after)}</b>.`)}</p>` : ''}
    <form id="seal">
      <div class="split">
        <div class="inline-actions">
          <label for="transfer">${t('Buyer contribution · AED','مساهمة المشتري بالدرهم')}</label>
          ${d.duty_payer==='buyer'&&button('cover', d.switch_cost_aed>0 ? t('Cover the extra cost','تعويض الزيادة') : t('Reset contribution','تصفير المساهمة'),'inline','','',h`aria-controls="transfer"`)}
        </div>
        <div class="split-input">
          <input type="number" id="transfer" name="transfer" value="0" min="0" max="${d.duty_payer==='buyer'?d.buyer_gross_aed:0}" step="0.01" dir="ltr" ${d.duty_payer==='buyer'?h`required`:h`readonly`}>
          <div id="terms" aria-live="polite">${splitView(d,0)}</div>
        </div>
        <small>${t('Illustration only. Recheck price, customs value and origin if terms change.','مثال فقط. أعد التحقق من السعر والقيمة الجمركية والمنشأ عند تغيير الشروط.')}</small>
      </div>
      ${c.correction?.review_request&&c.correction?.resolved_evidence&&h`<a class="inline" href="/operations?tab=review&case=${c.case_id}&lang=${t('en','ar')}">
        ${t('Evidence changed? Reopen before signing','هل تغيّر الإثبات؟ أعد فتح الطلب قبل التوقيع')}</a>`}
      <label class="check"><input type="checkbox" name="acknowledge" required>
        ${t('I have reviewed the evidence and exporter cost. Relief is conditional.','راجعت الأدلة وتكلفة المصدّر. الوفر مشروط.')}</label>
      <div class="actions"><button class="btn primary" type="submit">${ic('shield')}${t('Seal review record','اختم سجل المراجعة')}</button>
        ${button('panel', t('Review assumptions','راجع الافتراضات'),'inline','','costs')}</div>
    </form>
    ${previous && d.combined_net_aed!==previous.net_savings_per_shipment_aed && h`<p class="micro">${t('Initial estimate','التقدير الأولي')} ${aed(previous.net_savings_per_shipment_aed)} · ${t('Repriced using the latest quote.','أعيد الحساب بناء على آخر عرض.')}</p>`}
  </div>`
}

function materialApproval(c){
  const req=c.materials_request
  if(!req?.ready&&['needed','stale'].includes(c.doc_audit.invoice_basis?.status))return note(
    t('Explain the costs between the invoice total and FOB before sealing. Check any other outstanding documents.',
      'وضّح التكاليف التي تفصل إجمالي الفاتورة عن قيمة فوب قبل الختم. راجع أي مستندات أخرى ناقصة.'))
  if(!req?.ready)return note(c.doc_audit.release_ready?
    t('Recheck the dispatch date and any open evidence request before signing.','راجع تاريخ الشحن وأي طلب إثبات قائم قبل الختم.'):
    t('Add the outstanding documents to prepare a signed review.','أضف المستندات الناقصة لإعداد مراجعة مختومة.'))
  const prior=c.correction?.answers?.materials
  return h`<details class="existing-approval">
    <summary>${ic('shield',18)} ${t('Review and seal this bill','راجع قائمة المواد واختمها')}</summary>
    <form id="seal-materials" class="evidence-form">
      <p>${t('Check the manufacturing evidence and original declarations. Identify the file you reviewed. This reference stays in the private record.',
             'راجع أدلة التصنيع وأصول الإقرارات. حدد الملف الذي راجعته. يبقى المرجع في السجل الخاص.')}</p>
      <div class="form-pair">
        <label>${t('Reference','المرجع')}<input name="reference" dir="auto" value="${prior?.reference||''}" minlength="2" maxlength="120" required></label>
        <label>${t('Page','الصفحة')}<input name="page" type="number" value="${prior?.page||''}" min="1" max="9999" step="1" dir="ltr" required></label>
      </div>
      <label class="check"><input name="checked" type="checkbox" required>${t(
        'I inspected the originals for this bill and the production evidence. I approve this version for private review only.',
        'راجعت أصول مستندات هذه القائمة وأدلة الإنتاج. أعتمد هذا الإصدار للمراجعة الخاصة فقط.')}</label>
      <button class="btn primary" type="submit">${t('Seal review copy','ختم نسخة المراجعة')}</button>
      <small>${t('No order, official certification or filing.','دون أمر شراء أو تصديق رسمي أو تقديم طلب.')}</small>
    </form>
  </details>`
}

function released(c) {
  const current = c.review_basis==='current_materials'
  const d = c.deal
  return h`<div class="intro sealed">
    ${heading(t('Review record sealed','تم ختم سجل المراجعة'))}
    ${explanation(current?
      t('The bill is unchanged. The signature covers this version and your review of the evidence. Check validity and acceptance with the importer.',
        'قائمة المواد لم تتغير. يغطي التوقيع هذا الإصدار ومراجعتك للأدلة. تحقق من صلاحيتها وقبولها مع المستورد.'):
      t('The bilingual record includes the offers, approvals and financial assumptions. A broker still needs to confirm eligibility.',
        'يتضمن السجل باللغتين العروض والموافقات والحسابات التقديرية. ما زال على المختص تأكيد الأهلية.'))}
    ${handoff(c)}
    ${current?h`<div class="receipt">
      <div class="subline">${ic('certificate',26)}<b>${t('Existing materials','المواد الحالية')} · v${c.version}</b>
        ${tag(t('Simulation','محاكاة'),'good')}</div>
      ${kv([[t('Product HS','رمز المنتج'),c.shipment.product_hs_code],[t('Evidence','الإثبات'),c.materials_review.reference],
        [t('Page','الصفحة'),String(c.materials_review.page)],[t('Conditional duty difference','فرق الرسم المشروط'),
        d?aed(d.buyer_gross_aed):t('Withheld pending duty review','محجوب لحين مراجعة الرسم')]])}
      ${d&&h`<p class="micro">${comparisonBasis(c.verdict.evidence.national)}</p>`}
    </div>`:h`<div class="receipt">
      <div class="subline">${ic('certificate',26)}<b>${vendor(c.selected_supplier)} · ${days(c.latest_quote.lead_time_days)}</b>
        ${tag(t('Simulation','محاكاة'),'good')}</div>
      ${kv([[t('Value added','القيمة المضافة'),compared(c)],[t('Initial combined estimate','التقدير المشترك الأولي'),aed(c.active_plan.net_savings_per_shipment_aed)],
        [t('Revised combined benefit','الصافي المشترك المعدّل'),aed(d.combined_net_aed)],
        [t('Assumed buyer contribution','مساهمة المشتري المفترضة'),aed(d.assumed_transfer_aed)]])}
    </div>`}
    <div class="actions">
      ${a(c.pdf_url+'?inline=true&seal='+c.seal_hash,t('Open bilingual PDF','افتح السجل باللغتين'),'btn primary','file')}
      ${a(c.verify_url, t('Check seal','تحقق من الختم'),'btn','shield')}
      ${a('/api/cases/'+c.case_id+'/bundle?seal='+c.seal_hash,t('Private evidence ZIP','حزمة الأدلة الخاصة'),'inline','download',true)}
    </div>
    <div class="inline-actions">${a(c.pdf_url+'?seal='+c.seal_hash,t('Download PDF','تحميل الملف'),'inline','download',true)}
      ${button('panel', t('Inspect economics','راجع الحسابات'),'inline','calc','costs')}</div>
    ${note(t('Download the ZIP now for offline verification. Access and the seal depend on your workspace retention, deletion and the service being available. No order or customs filing was sent.',
      'حمّل الأرشيف للتحقق دون اتصال. تعتمد صلاحية الوصول والختم على مدة حفظ مساحة العمل والحذف وتوفّر الخدمة. لم يُرسل أي طلب أو إقرار جمركي.'),'','info')}
  </div>`
}

export function caseView(s) {
  const c = s.c
  if(c.negotiation&&(!c.selected_supplier||c.negotiation.selection_held))return talks(c)
  const paused=c.conversation?.paused
  if(c.recheck_rules&&!paused)return h`<div class="intro">
    ${heading(t('The rules changed','تغيّرت القواعد'))}
    ${explanation(t('Recheck the original shipment against the latest evidence. The deadline and cost limit stay in place. Earlier offers remain in the log and contact needs fresh approval.',
      'أعد فحص الشحنة الأصلية وفق أحدث الأدلة. يبقى الموعد وسقف التكلفة دون تغيير. تظل العروض السابقة في السجل ويتطلب التواصل موافقة جديدة.'))}
    <div class="actions">${button('recheck-rules',t('Recheck rules','راجع القواعد'),'btn primary','reload')}
      ${button('panel',t('Decision log','سجل القرارات'),'btn','list','activity')}</div>
  </div>`
  const connected=c.conversation&&['AWAITING_OUTREACH_APPROVAL','AWAITING_REPLAN_APPROVAL','WAITING_FOR_QUOTES','AWAITING_EVIDENCE'].includes(c.state)
  if(paused||connected){
    const label=paused?t('Shipment paused','توقفت الشحنة'):c.state==='WAITING_FOR_QUOTES'?t('Waiting for the supplier','بانتظار المورد'):
      c.state==='AWAITING_EVIDENCE'?t('Check the offer','مراجعة العرض'):t('Review the supplier request','راجع طلب المورد')
    return h`<div class="intro">
      ${heading(label)}
      ${explanation(paused?t('Resume this case in the conversation before making changes.','استأنف الشحنة في المحادثة قبل التعديل.'):
            t('The WhatsApp agent is working on this shipment. Return to the conversation to check new offers, answer questions and approve this version.','يتابع وكيل واتساب الشحنة. عُد إلى المحادثة لمراجعة العروض والإجابة واعتماد هذه النسخة.'))}
      ${c.selected_supplier&&h`<div class="subline">${ic('box')}<strong>${vendor(c.selected_supplier)}</strong> · ${c.target_line_id}</div>`}
      <div class="actions"><a class="btn primary" href="/whatsapp?lang=${t('en','ar')}&case=${c.case_id}">${ic('chat')}${t('Continue in WhatsApp','المتابعة في واتساب')}</a>
        ${button('panel',t('Decision log','سجل القرارات'),'btn','list','activity')}</div>
    </div>`
  }
  switch(c.state) {
    case 'AWAITING_OUTREACH_APPROVAL':
    case 'AWAITING_REPLAN_APPROVAL': return request(c)
    case 'AWAITING_EVIDENCE':
    case 'WAITING_FOR_QUOTES': return incoming(c)
    case 'DOCUMENT_HOLD': return prepare(c)
    case 'AWAITING_DOCUMENTS': return c.correction?.pending.length && c.doc_audit.release_ready ? returnDesk(c) : prepare(c)
    case 'AWAITING_FINAL_APPROVAL': return terms(c)
    case 'SCREEN_COMPLETE': {
      const v=c.verdict
      const priced=v.economics.available&&v.economics.comparison_basis!=='historical'
      return h`<div class="intro">
        ${heading(t('No supplier change needed','لا حاجة لتغيير المورد'))}
        ${explanation(originExplanation(v,c.shipment))}
        ${v.economics.available&&kv([[comparisonBasis(v.evidence.national),
          aed(v.duty_at_stake_per_shipment_aed)]])}
        ${note(t('This is a preliminary origin check. Verify the evidence before relying on it.',
             'هذا فحص منشأ مبدئي. راجع الأدلة قبل الاعتماد عليه.'))}
        <div class="actions">
        <a class="btn primary" href="/operations?tab=${priced?'margin':'markets'}&lang=${t('en','ar')}&case=${c.case_id}">${priced?t('Test buyer terms','اختبر شروط المشتري'):t('Check duty and valuation','تحقق من الرسم والتقييم')}</a>
        ${button('panel',t('Inspect evidence','تحقق من الأدلة'),'btn','book','origin')}
        ${button('panel',t('Review documents','مراجعة المستندات'),'btn','docs','docs')}</div>
        ${invoiceReview(c)}
        ${materialApproval(c)}
      </div>`
    }
    case 'PACK_GENERATED': return released(c)
    default: return h`<div class="intro">
      ${heading(t('Stop for human review','توقف للمراجعة البشرية'))}
      ${explanation(c.verdict.evidence?.national?.process_check?.required?t(...c.verdict.evidence.national.process_check.note):c.next_action)}
      ${c.verdict.evidence?.national?.process_check?.question&&button('edit',t('Check production record','راجع سجل الإنتاج'),'btn','edit')}
      ${c.candidate_suppliers.length>0 && h`<div class="issues">${c.candidate_suppliers.map(row=>h`<div>
        ${ic('clock',16)}<span>${vendor(row)} · ${days(row.estimated_lead_time_days)}</span><bdi>${row.exclusions.join(' · ')}</bdi></div>`)}</div>`}
      ${note(t('No record released. Start a new case if the buyer changes the deadline or evidence.','لم يصدر سجل. افتح ملفاً جديداً إذا غيّر المشتري المهلة أو الدليل.'),'warm','warn')}
      <div class="actions">${button('restart',t('Review the window','راجع المهلة'),'btn primary','reload')}
      ${button('panel',t('See decisions','راجع القرارات'),'btn','list','activity')}</div>
    </div>`
  }
}
