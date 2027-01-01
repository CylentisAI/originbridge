// The exporter and a single scoped supplier share the trade engine, never a view or credentials.
import { $, h, t, rtl, aed, days, date, num, pct, ic, messageText } from '../ui.js'
import {basisTitle} from '../destinations.js'
import {ruleText} from '../rule-text.js'

const numbers = globalThis.OriginBridgeNumbers
function readNumber(field) {
  const value = numbers.number(field)
  if (!field.required && numbers.text(field)==='') return null
  if (!Number.isFinite(value) || !field.validity.valid)
    throw new Error(field.validationMessage || t('Check the numeric fields.', 'راجع الحقول الرقمية.'))
  return value
}

const lang = (o) => o?.[rtl() ? 'ar' : 'en'] || ''
const choices = () => ({
  channel: {
    local: t('Local supplier phones', 'هواتف موردين محلية'),
    draft: t('Drafts only', 'مسودات فقط'),
    paired: t('Opted-in WhatsApp routes', 'جهات واتساب الموافقة')
  },
  unit: {lots:t('Lots','دفعات'),units:t('Units','وحدات'),sets:t('Sets','مجموعات'),
    kg:t('kg','كغ'),metres:t('Metres','أمتار'),rolls:t('Rolls','لفائف'),cartons:t('Cartons','صناديق')},
  objective: {
    preference:t('Restore preference eligibility','استعادة أهلية المعاملة التفضيلية'),
    investigation:t('Investigate only, no selection','للبحث فقط، دون اختيار')
  },
  strategy: {
    balanced:t('Evidence, reliability, then price','الإثبات والموثوقية ثم السعر'),
    lowest_cost:t('Lowest delivered cost','أقل تكلفة تسليم'),
    fastest:t('Earliest delivery','أسرع تسليم')
  },
  evidence: {
    signed_declaration:t('Signed declaration claimed, inspect before use','تأكيد إقرار موقع، يُفحص قبل الاستخدام'),
    document_required:t('Require a PDF before selection','ملف PDF مطلوب قبل الاختيار')
  },
  payment: {
    no_advance:t('No advance payment','لا دفعة مقدمة'),
    review_changes:t('Refer changes to me','اعرض أي تغيير عليّ')
  }
})
const permissions = () => ({
  allow_price:t('Request a sharper price','اطلب سعراً أفضل'),
  allow_expedite:t('Ask for expedited delivery','اطلب تسليماً معجلاً'),
  allow_alternatives:t('Ask about equivalent specifications','اسأل عن المواصفات المكافئة'),
  allow_consolidation:t('Explore consolidated delivery','استكشف تجميع الشحنات'),
  allow_partial:t('Consider partial quantities','ادرس الكميات الجزئية'),
  allow_split:t('Combine exact partial lots','اجمع دفعات جزئية مطابقة')
})
const stage = key => ({
  draft:t('Awaiting your permission','بانتظار إذنك'),active:t('Negotiating','المفاوضات جارية'),
  selected:t('Selected for inspection','اختير للفحص'),paused:t('Paused','متوقف مؤقتاً'),
  sealed:t('Sealed for review','مختوم للمراجعة'),revoked:t('Revoked','ملغى'),
  expired:t('Expired','منتهي'),superseded:t('Replaced','مستبدل'),stale:t('Review required','يلزم المراجعة')
}[key] || key)
const meaning = (d,k) => d.labels?.[k]?.[rtl() ? 1 : 0] || ({
  review:t('Exporter review needed','تتطلب مراجعة المصدّر'),
  proposed:t('Awaiting permission','بانتظار الإذن'),received:t('Received','تم الاستلام')
}[k] || k)
const localTime = iso => new Date(iso).toLocaleString(t('en-GB','ar-AE'),{
  day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'UTC',timeZoneName:'short'
})
const pair = (label,value) => h`<div><dt>${label}</dt><dd>${value}</dd></div>`
const yesNo = b => b ? t('Yes','نعم') : t('No','لا')
const select = (name,label,value,options=choices()[name]) => h`<label>${label}
  <select name="${name}">${Object.entries(options).map(([key,text]) =>
    h`<option value="${key}" ${key===value && h`selected`}>${text}</option>`)}</select></label>`
const check = (name,label,on=false,disabled=false) => h`<label class="ng-check">
  <input type="checkbox" name="${name}" ${on && h`checked`} ${disabled && h`disabled`}>${label}</label>`
const numeric = (m,name,label,min=0,max=100000000000,step=1,required=true) => h`<label>${label}
  <input type="number" dir="ltr" name="${name}" inputmode="${step===1?'numeric':'decimal'}"
   value="${m[name]}" min="${min}" max="${max}" step="${step}" ${required && h`required`}></label>`
const button = (key,label,cls='',value='') => h`<button type="button" class="${cls}" data-neg="${key}" data-value="${value}">${label}</button>`
const fold = (label,body) => h`<details class="ng-fold"><summary>${label}</summary>${body}</details>`
const quantity = row => {
  if(!row.quantity)return '—'
  const single={lots:'دفعة',units:'وحدة',sets:'طقم',kg:'كغ',metres:'متر',rolls:'لفة',cartons:'صندوق'}
  const label=row.quantity===1?t(row.unit.replace(/s$/,''),single[row.unit]):choices().unit[row.unit]
  return h`<bdi>${num(row.quantity)} ${label}</bdi>`
}
const supplier = (d,id) => d.suppliers.find(s => s.supplier_id===id)?.name || id
const closed = m => !m || ['revoked','expired','sealed','superseded'].includes(m.status)
const fileLink = (ctx,sha,caption=false) => {
  const item=ctx.data?.mandate?.evidence?.find(row=>row.digest===sha)
  if(item?.source==='unavailable')
    return h`<span>${t('File unavailable. Ask for a fresh copy.','الملف غير متاح. اطلب نسخة جديدة.')}</span>`
  const speech=item?.source==='voice'
  if (speech && item.observed?.issues?.includes('unreadable'))
    return h`<span>${t('No usable transcript. Audio discarded.','تعذر التفريغ. حُذف التسجيل الصوتي.')}</span>`
  const label=caption?t('Cover note','النص المرافق'):speech?t('Voice transcript','نص التسجيل'):t('Original','الأصل')
  return h`<a download href="/api/cases/${ctx.case.case_id}/negotiation/evidence/${sha}">
    ${ic('file',15)} <bdi>${sha.slice(0,10)}</bdi> · ${label}</a>`
}
const sources = row => [...new Set([row.sha256, row.cover_sha256, ...row.links].filter(Boolean))]

function mandateForm(ctx, base) {
  const {data:d,case:c} = ctx
  const editing = !closed(base)
  const m = base?.status==='stale' ? {...base.terms,approved:[]} : editing ? base.terms : d.defaults
  const channels = Object.fromEntries(Object.entries(choices().channel).filter(([k]) =>
    k==='draft' || k==='local' && d.local && d.suppliers.every(s=>s.simulated) ||
    k==='paired' && !d.local && d.suppliers.some(s=>s.paired)))
  const input = d.component
  const money = (field,label,max=1e11) => numeric(m,field,label,0,max,.01)
  const deadline = (field,label) => h`<label>${label}<input type="date" name="${field}" dir="ltr"
    min="${d.today}" max="${c.deliver_by}" value="${m[field]}" required></label>`
  return h`<form class="ng-form" id="ng-terms" autocomplete="off">
    <section class="card">
      <span class="eyebrow">${input.line_id} · ${t('Sourcing request','طلب توريد')}</span>
      <h2 dir="auto">${input.description}</h2>
      <dl class="ng-stats">
        ${pair(t('Current input cost','تكلفة المكوّن الحالية'),aed(input.cost_aed))}
        ${pair(t('Required at factory','مطلوب في المصنع'),date(c.deliver_by))}
        ${pair(t('Dispatch deadline','موعد الإرسال'),date(c.ship_by))}
        ${pair(t('Initial regional value','المحتوى الإقليمي الأولي'),pct(c.initial_verdict.best_rvc_pct))}
      </dl>
      <div class="ng-grid ng-basic">
        ${money('max_extra_aed',t('Maximum extra cost · AED','أقصى تكلفة إضافية · درهم'),c.max_extra_aed ?? 1e11)}
        ${deadline('deliver_by',t('Deliver by','التسليم بحلول'))}
        ${deadline('expires_on',t('Authority through · Dubai time','التفويض حتى · بتوقيت دبي'))}
      </div>
      <p class="ng-private">${ic('lock',15)} ${t('Only you see your limits, supplier comparisons and buyer terms.','حدودك ومقارنات الموردين وشروط المشتري متاحة لك وحدك.')}</p>
    </section>
    <section class="card">
      <div class="ng-row"><h2>${t('Who may I ask?', 'من يمكنني سؤاله؟')}</h2>
        ${select('channel',t('Contact method','وسيلة التواصل'),m.channel,channels)}</div>
      <p class="muted" data-ng-route></p>
      <div class="ng-sellers">${d.suppliers.map(s=>{
        const id=s.supplier_id
        const mode=s.declined || m.excluded.includes(id)?'exclude':m.approved.includes(id)?'ask':'hold'
        return h`<div>
          <strong dir="auto">${s.name}</strong>
          <small><bdi>${s.zone_or_city}</bdi> · ${days(s.estimated_lead_time_days)} ${t('estimate','تقديري')}</small>
          <select name="supplier" aria-label="${s.name}" data-id="${id}" data-paired="${Boolean(s.paired)}" ${s.declined && h`disabled`}>
            <option value="ask" ${mode==='ask' && h`selected`}>${t('Ask for a quote','اطلب عرض سعر')}</option>
            <option value="hold" ${mode==='hold' && h`selected`}>${t('Leave out','لا تتواصل')}</option>
            <option value="exclude" ${mode==='exclude' && h`selected`}>${t('Exclude by instruction','استبعاد بتعليمات')}</option>
          </select></div>`
      })}</div>
      <label class="ng-spec">${t('Specification I may share','المواصفات المسموح بمشاركتها')}
        <input name="quality" dir="auto" minlength="3" maxlength="150" value="${m.quality}" required></label>
      <div class="ng-grid">
        ${numeric(m,'quantity',t('Quantity','الكمية'),1,1e8)}
        ${select('unit',t('Unit','الوحدة'),m.unit)}
        ${numeric(m,'max_moq',t('Highest acceptable MOQ','الحد المقبول لأدنى كمية طلب'),1,1e8)}
      </div>
      <div class="ng-grid ng-toggles">${Object.entries(permissions()).map(([k,v])=>check(k,v,m[k]))}</div>
      <p class="muted">${t('Changes to fit, payment or origin always need inspection. A split must cover the exact quantity.','أي تغيير في المطابقة أو الدفع أو المنشأ يتطلب الفحص. يجب أن يغطي التقسيم الكمية بالضبط.')}</p>
    </section>
    <section class="card">
      <h2>${t('How should I compare offers?', 'كيف أقارن العروض؟')}</h2>
      <div class="ng-grid">
        ${select('strategy',t('Priority','الأولوية'),m.strategy)}
        ${select('evidence',t('Evidence before selection','الإثبات قبل الاختيار'),m.evidence)}
        ${numeric(m,'minimum_slack_days',t('Spare days at factory','أيام احتياطية في المصنع'),0,179)}
      </div>
      ${fold(t('Cost limits, payment and follow-ups','حدود التكلفة والدفع والمتابعة'),h`
        <div class="ng-grid">
          ${money('min_combined_aed',t('Minimum joint benefit · AED','أدنى منفعة مشتركة · درهم'))}
          ${numeric(m,'min_exporter_delta_aed',t('Exporter gain floor · AED, optional','أدنى مكسب للمصدّر · درهم، اختياري'),-1e11,1e11,.01,false)}
          ${money('max_tooling_aed',t('Tooling limit · AED','حد القوالب · درهم'))}
          ${money('max_expedite_aed',t('Rush fee limit · AED','حد التعجيل · درهم'))}
          ${select('objective',t('Objective','الهدف'),m.objective)}
          ${select('payment',t('Payment','الدفع'),m.payment)}
          ${numeric(m,'max_rounds',t('Requests per supplier, including reminders','الطلبات لكل مورد مع التذكيرات'),1,8)}
          ${numeric(m,'max_followups',t('Reminders per supplier','التذكيرات لكل مورد'),0,3)}
          ${numeric(m,'followup_hours',t('Hours before reminder','ساعات قبل التذكير'),1,168)}
        </div>`)}
      <p class="muted">${t('I can compare offers and seek clarification within your limits. Only you can select an offer. No orders, payments or filings.','يمكنني مقارنة العروض وطلب التوضيح ضمن حدودك. لك وحدك اختيار العرض. لا طلبات شراء أو دفع أو تقديم.')}</p>
      ${editing && h`<p class="warning">${t('Saving a revision cancels any pending requests under this mandate and closes its supplier links. A new approval is required.','حفظ التعديل يلغي الطلبات المعلقة ويغلق روابط الموردين. يلزم إذن جديد.')}</p>`}
      <div class="actions">
        <button type="submit" class="primary">${editing?t('Replace with draft','استبدل بمسودة'):t('Review mandate','راجع التفويض')} ${ic('arrow',18)}</button>
        ${editing && button('cancel',t('Keep current terms','أبقِ الشروط الحالية'))}
      </div>
    </section>
  </form>`
}

function mandateSummary(ctx,m) {
  const {data:d}=ctx
  const terms=m.terms, names=ids=>ids.map(id=>supplier(d,id)).join(' · ')||'—'
  const permission=Object.entries(permissions()).map(([k,v])=>pair(v,yesNo(terms[k])))
  return h`<dl class="ng-facts">
    ${pair(t('Recipients','المستلمون'),names(terms.approved))}
    ${pair(t('Excluded','المستبعدون'),names(terms.excluded))}
    ${pair(t('Contact method','وسيلة التواصل'),choices().channel[terms.channel])}
    ${pair(t('Expiry · Dubai time','الانتهاء · بتوقيت دبي'),date(terms.expires_on))}
    ${pair(t('Factory deadline','موعد المصنع'),date(terms.deliver_by))}
    ${pair(t('Minimum buffer','أقل احتياط'),days(terms.minimum_slack_days))}
    ${pair(t('Specification','المواصفات'),terms.quality)}
    ${pair(t('Quantity','الكمية'),quantity(terms))}
    ${pair(t('Highest acceptable MOQ','أعلى حد مقبول لأدنى طلب'),num(terms.max_moq))}
    ${pair(t('Maximum extra cost','أقصى تكلفة إضافية'),aed(terms.max_extra_aed))}
    ${pair(t('Rush fee limit','حد رسوم التعجيل'),aed(terms.max_expedite_aed))}
    ${pair(t('Tooling limit','حد القوالب'),aed(terms.max_tooling_aed))}
    ${pair(t('Minimum joint benefit','أقل منفعة مشتركة'),aed(terms.min_combined_aed))}
    ${pair(t('Exporter gain floor','أدنى مكسب للمصدّر'),aed(terms.min_exporter_delta_aed))}
    ${pair(t('Objective','الهدف'),choices().objective[terms.objective])}
    ${pair(t('Priority','الأولوية'),choices().strategy[terms.strategy])}
    ${pair(t('Evidence','الإثبات'),choices().evidence[terms.evidence])}
    ${pair(t('Payment','الدفع'),choices().payment[terms.payment])}
    ${permission}
    ${pair(t('Requests per supplier','طلبات لكل مورد'),terms.max_rounds)}
    ${pair(t('Reminders included','منها تذكيرات'),terms.max_followups)}
    ${pair(t('Reminder interval','فترة التذكير'),t(terms.followup_hours+' h',terms.followup_hours+' ساعة'))}
  </dl>
  <small class="ng-hash"><bdi>${m.id} · SHA-256 ${m.terms_hash}</bdi></small>`
}

function mandateHeader(ctx,m) {
  const {case:c}=ctx
  const editable=!closed(m) && m.status!=='selected'
  const needsPermission=['draft','paused'].includes(m.status)
  const canAsk=needsPermission && !m.expired && !c.conversation?.paused
  const resume=m.status==='paused'
  const status=m.expired && !closed(m)?'expired':m.status
  const statusText=m.selection_held?t('Selection on hold','الاختيار معلّق'):
    status==='selected' && c.latest_quote?.evidence_review?t('Inspection recorded','سجّل الفحص'):stage(status)
  const action=resume?t('Resume negotiation','استأنف المفاوضات'):{
    local:t('Authorise local requests','فوّض الطلبات المحلية'),
    draft:t('Authorise unsent drafts','فوّض إعداد المسودات'),
    paired:t('Authorise WhatsApp requests','فوّض طلبات واتساب')
  }[m.terms.channel]
  return h`<section class="card ng-banner">
    <div class="ng-row">
      <div>
        <span class="eyebrow">${statusText} · ${t('Mandate','تفويض')} ${m.edition}</span>
        <h2>${needsPermission?t('Check what I can do','راجع صلاحياتي'):m.terms.quality}</h2>
      </div>
      <div class="actions">
        ${editable && button('edit',t('Edit limits','عدّل الحدود'))}
        ${m.status==='active' && !m.expired && button('pause',t('Pause','إيقاف مؤقت'))}
        ${!closed(m) && button('revoke',t('Revoke','إلغاء التفويض'),'ng-danger')}
      </div>
    </div>
    ${c.conversation?.paused && h`<p class="warning">${t('This shipment is paused.','هذه الشحنة متوقفة مؤقتاً.')}
      <a href="${ctx.href('whatsapp')}">${t('Resume in chat','استأنف في المحادثة')}</a></p>`}
    ${m.expired && !closed(m) && h`<p class="warning">${t('Time has run out. Review the delivery window and authority.','انتهى الوقت. راجع موعد التسليم والتفويض.')}</p>`}
    ${needsPermission?h`<div class="ng-question">
        <h3>${resume?t('Original request','الطلب الأصلي'):t('What each supplier will see','ما سيظهر لكل مورد')}</h3>
        <p dir="auto">${lang(m.opening)}</p>
      </div>
      <h3>${t('Private limits','الحدود الخاصة')}</h3>${mandateSummary(ctx,m)}
      <p class="ng-private">${ic('shield',17)} ${t('I can request and compare quotes only. You decide whether to proceed. No order, payment or filing.','يقتصر دوري على طلب ومقارنة عروض السعر. القرار لك. لا شراء أو دفع أو تقديم.')}</p>
      ${canAsk && h`<div class="actions">${button(resume?'resume':'activate',action,'primary')}</div>`}`:
      h`<dl class="ng-stats">
        ${pair(t('Extra cost limit','حد التكلفة الإضافية'),aed(m.terms.max_extra_aed))}
        ${pair(t('Factory deadline','موعد المصنع'),date(m.terms.deliver_by))}
        ${pair(t('Authority through','التفويض حتى'),date(m.terms.expires_on))}
        ${pair(t('Contact method','وسيلة التواصل'),choices().channel[m.terms.channel])}
      </dl>
      <p class="ng-copy" dir="auto">${messageText(lang(m.headline))}</p>
      ${fold(t('Recipients and full limits','المستلمون وكل الحدود'),mandateSummary(ctx,m))}`}
  </section>`
}

function receiptStatus(status) {
  return ({
    local:t('Local','محلي'),draft:t('Unsent','غير مرسل'),queued:t('Queued','في الانتظار'),
    retired:t('Cancelled','أُلغي'),sent:t('Sent','أُرسل'),held:t('Held by provider','معلّق لدى المزود'),
    accepted:t('API accepted','قُبل عبر الواجهة'),delivered:t('Delivered','تم التسليم'),
    read:t('Read','مقروء'),unknown:t('Unconfirmed','غير مؤكد'),failed:t('Failed','تعذر الإرسال')
  })[status] || status
}
function commercialReview(ctx,rows) {
  if(!rows?.length)return ''
  return h`<section class="ng-conditions">
    <h4>${t('Supplier conditions','شروط المورد')}</h4>
    <small>${t('These checks compare the wording only. Inspect the originals.',
      'الفحص يقارن النص فقط. راجع المستندات الأصلية.')}</small>
    <ul>${rows.map(row=>h`<li data-condition="${row.status}">
      <b>${lang(row.topic)} · ${lang(row.state)}</b>
      <small>${lang(row.source)}</small>
      <p dir="auto">${messageText(row.text)}</p>
      ${fileLink(ctx,row.sha256,row.cover)}
    </li>`)}</ul>
    ${rows.some(row=>row.earlier) && h`<small>${t('An earlier condition remains open. Request a complete revised PDF.',
      'لا يزال شرط سابق معلقا. اطلب ملف PDF مصححا كاملا.')}</small>`}
  </section>`
}

function mailbox(ctx,m) {
  const {data:d}=ctx
  const isLocal=m.terms.channel==='local'
  const canUse=['selected','active'].includes(m.status) && !m.expired && !ctx.case.conversation?.paused
  return h`<section class="card">
    <div class="ng-row">
      <h2>${t('Supplier conversations','محادثات الموردين')}</h2>
      <div class="actions">
        ${isLocal && canUse && button('close_handsets',t('Close phone links','أغلق روابط الهواتف'))}
        ${button('refresh',t('Refresh replies','حدّث الردود'))}
      </div>
    </div>
    ${isLocal && canUse && h`<p class="muted">${t('Issue a private link for each participant. Each phone sees one fictional conversation. Links expire in four hours.','أنشئ رابطاً خاصاً لكل مشارك. يعرض كل هاتف محادثة افتراضية واحدة. تنتهي الروابط بعد أربع ساعات.')}</p>`}
    <div class="ng-mailboxes">${Object.entries(m.peers).map(([sid,p])=>{
      const last=p.rounds.at(-1)
      const events=m.events.filter(e=>e.sid===sid && ['request','reply','courtesy'].includes(e.kind))
      return h`<article class="ng-peer" data-peer="${sid}">
        <div class="ng-row">
          <h3 dir="auto">${supplier(d,sid)}</h3>
          <small><bdi>${p.rounds.length} / ${m.terms.max_rounds}</bdi></small>
        </div>
        <div class="ng-state">${meaning(d,m.pending_suppliers?.includes(sid)?'pending_evidence':p.state)}</div>
        <dl class="ng-facts">
          ${pair(t('Requests','الطلبات'),p.rounds.length)}
          ${pair(t('Offer replies','ردود العرض'),p.reply_count)}
          ${p.next_at && canUse && !m.pending_suppliers?.includes(sid) && pair(t('Next check','الفحص التالي'),localTime(p.next_at))}
        </dl>
        ${last && last.purpose!=='initial' && h`<p dir="auto" class="ng-question">${messageText(lang(last))}</p>`}
        ${commercialReview(ctx,m.commercial_review?.[sid])}
        ${isLocal && canUse && !p.stopped && !p.intake_hold && h`<div data-ng-reveal>
          ${button('handset',t('Create phone link','أنشئ رابط الهاتف'),'primary',sid)}</div>`}
        ${fold(t('Read conversation','اعرض المحادثة'),h`<ol class="ng-thread">${events.map(e=>{
          if(e.kind==='courtesy')return h`<li>
            <small>${supplier(d,sid)} · ${localTime(e.at)} · ${t('Courtesy message. No change to terms.','رسالة مجاملة لا تغيّر الشروط.')}</small>
            <p dir="auto" class="ng-copy">${messageText(e.text)}</p>
          </li>`
          const outgoing=e.kind==='request', msg=outgoing?p.rounds[e.round-1]:d.mandate.evidence.find(
            v=>v.supplier===sid && v.digest===e.sha256 && v.observed.cover_sha256===e.cover)?.observed
          return h`<li>
            <small>${outgoing?t('Agent','الوكيل'):supplier(d,sid)} · ${localTime(e.at)}
              ${outgoing && receiptStatus(msg.status)}
              ${!outgoing && msg?.ocr && t('Machine-read text','قراءة آلية')}</small>
            ${!outgoing && msg?.cover_excerpt && h`<b>${t('Cover note','النص المرافق')}</b>
              <p dir="auto" class="ng-copy">${messageText(msg.cover_excerpt)}</p>
              <b>${t('Attachment','المرفق')}</b>`}
            <p dir="auto" class="ng-copy">${messageText(outgoing?lang(msg):msg?.excerpt)}</p>
            ${!outgoing && fileLink(ctx,e.sha256)}
            ${!outgoing && e.cover && fileLink(ctx,e.cover,true)}
          </li>`
        })}</ol>`)}
        ${m.terms.channel==='draft' && canUse && !p.stopped && !p.intake_hold && fold(t('Record a reply','سجل الرد'),h`
          <form data-ng-forward="${sid}">
            <label>${t('Exact supplier response','نص رد المورد')}<textarea name="text" maxlength="5000" required dir="auto"></textarea></label>
            <button type="submit">${t('Record response','سجل الرد')}</button>
          </form>`)}
      </article>`
    })}</div>
  </section>`
}

function breakdown(ctx,row) {
  const test=row.origin, deal=row.deal, margin=row.margin
  return h`<dl class="ng-facts">
    ${pair(t('Quantity','الكمية'),quantity(row))}
    ${pair(t('Price including delivery','السعر مع التسليم'),aed(row.total_aed))}
    ${pair(t('Rush included','منها رسوم التعجيل'),aed(row.expedite_aed))}
    ${pair(t('Tooling included','منها القوالب'),aed(row.one_off_aed))}
    ${pair(t('Factory time remaining','الوقت المتبقي للمصنع'),days(row.available_days))}
    ${pair(t('Lead time','مدة التوريد'),days(row.lead_time_days))}
    ${test && [
      pair(t('Rule','القاعدة'),ruleText(test.rule)),pair(t('Initial RVC','المحتوى الأولي'),pct(test.rvc_before)),
      pair(t('Conditional RVC','المحتوى المشروط'),pct(test.rvc_after)),pair(t('Required RVC','المحتوى المطلوب'),pct(test.rvc_required)),
      pair(t('Change in tariff classification','تغير التصنيف الجمركي'),test.ctc==null?'—':yesNo(test.ctc)),
      pair(t('Shipment documents ready','مستندات الشحن جاهزة'),yesNo(test.documents_ready))]}
  </dl>
  ${deal && h`<h4>${margin?t('At saved buyer terms','حسب شروط المشتري المحفوظة'):t('At unchanged buyer price','بسعر بيع ثابت')}</h4>
    <dl class="ng-facts">
      ${pair(t('Gross duty difference','إجمالي فرق الرسوم'),aed(margin?.gross_aed ?? deal.buyer_gross_aed))}
      ${pair(t('Buyer change','التغير للمشتري'),aed(margin?.importer_delta_aed ?? deal.buyer_increment_aed))}
      ${pair(t('Exporter change','التغير للمصدّر'),aed(margin?.exporter_delta_aed ?? deal.exporter_increment_aed))}
      ${pair(t('Combined change','التغير المجمع'),aed(margin?.combined_delta_aed ?? deal.combined_net_aed))}
    </dl>
    ${(margin?.exporter_delta_aed ?? deal.exporter_increment_aed)<0 && h`
      <p class="warning">${t('The exporter would absorb a loss at these terms.','سيتحمل المصدّر خسارة بهذه الشروط.')}
      <a href="${ctx.href('margin')}">${t('Review buyer terms','راجع شروط المشتري')}</a></p>`}`}
  <h4>${t('Sources','المصادر')}</h4>
  ${row.lines.map(l=>h`<div class="ng-source">
    <strong>${supplier(ctx.data,l.supplier_id)}</strong> · ${quantity(l)} · ${aed(l.delivered_total_aed)}
    <dl class="ng-facts">
      ${pair(t('Reported MOQ','أدنى طلب مذكور'),num(l.moq))}
      ${pair(t('Declaration inside a searchable PDF','إقرار في ملف PDF نصي'),yesNo(l.declaration_document))}
      ${l.ocr && pair(t('Text recognition','قراءة النص'),t('Check against original','راجع الأصل'))}
      ${pair(t('Quote through','العرض حتى'),date(l.quote_until))}
      ${pair(t('Declaration through','الإقرار حتى'),date(l.declaration_until))}
      ${pair(t('Earlier outcomes','نتائج سابقة'),l.history.observed ?? '—')}
      ${l.history.observed && [pair(t('Previous delays','تأخيرات سابقة'),l.history.late),
        pair(t('Document gaps','نواقص بالمستندات'),l.history.document_gaps)]}
    </dl>
    ${sources(l).map(x=>h`<p>${fileLink(ctx,x,x===l.cover_sha256)}</p>`)}
  </div>`)}
  <small>${t('For comparison only. Eligibility depends on verified production and origin evidence. Confirm valuation, rates and levies with your broker.','للمقارنة فقط. تعتمد الأهلية على إثبات موثوق للإنتاج والمنشأ. راجع التقييم والنسب والرسوم مع مخلصك الجمركي.')}</small>`
}

function options(ctx,m) {
  if(!m.options.length)return ''
  const active=m.status==='active' && !m.expired && !ctx.case.conversation?.paused
  return h`<section class="card">
    <div class="ng-row"><h2>${t('Compare offers','مقارنة العروض')}</h2>
      ${active && button('reassess',t('Recalculate','أعد الحساب'),m.recheck?'primary':'')}</div>
    ${m.recheck && h`<p class="warning">${t('A date or assumption changed. Recalculate before selecting.','تغيّر تاريخ أو افتراض. أعد الحساب قبل الاختيار.')}</p>`}
    <p class="muted">${t('Ranked by','الترتيب حسب')} ${choices().strategy[m.terms.strategy]}. ${t('All figures are conditional.','جميع الأرقام مشروطة.')}</p>
    ${m.options.map((row,index)=>{
      const selected=row.option_id===m.selected, top=active && row.option_id===m.preferred
      const designation = row.blocks.includes('pending_evidence')?t('Earlier offer on hold','العرض السابق معلّق'):
        selected?t('Selected','المختار'):top?t('Recommended for review','موصى به للمراجعة'):
        row.eligible?t('Within mandate','ضمن التفويض'):t('Blocked','موقوف')
      return h`<article class="ng-offer" data-eligible="${String(row.eligible)}" data-option="${row.option_id}">
        <div class="ng-row">
          <div><span class="eyebrow">${designation}</span>
            <h3 dir="auto">${row.names.join(' + ')}</h3></div>
          <strong class="ng-total">${aed(row.total_aed)}</strong>
        </div>
        <dl class="ng-stats">
          ${pair(t('Cost change','تغير التكلفة'),aed(row.extra_aed))}
          ${pair(t('Delivery','التسليم'),days(row.lead_time_days))}
          ${pair(t('Days spare','الأيام الاحتياطية'),num(row.slack_days))}
          ${pair(t('Combined change','التغير المجمع'),aed(row.margin?.combined_delta_aed ?? row.deal?.combined_net_aed))}
        </dl>
        ${row.deal && h`<small data-duty-basis>${basisTitle(row.origin?.comparison_basis)}</small>`}
        ${row.blocks.length>0 && h`<p class="ng-block">${row.blocks.map(k=>meaning(ctx.data,k)).join(' ')}</p>`}
        ${row.risks.length>0 && h`<p class="muted">${row.risks.map(k=>meaning(ctx.data,k)).join(' ')}</p>`}
        ${fold(t('See calculations and sources','اعرض الحسابات والمصادر'),breakdown(ctx,row))}
        ${active && !m.recheck && row.eligible && h`<div class="actions">
          ${button('choose',t('Select for inspection','اختر للفحص'),top?'primary':'',index)}
        </div>`}
      </article>`
    })}</section>`
}

function inspectSelection(ctx,m) {
  const c=ctx.case, q=c.latest_quote
  if(!['selected','sealed'].includes(m.status))return ''
  const inspect=m.status==='selected' && !m.selection_held && c.state==='AWAITING_EVIDENCE' && c.can_attest && !m.expired
  const selected=m.options.find(row=>row.option_id===m.selected)
  if(!selected)return ''
  return h`<section class="card" data-ng-inspection>
    <span class="eyebrow">${m.selection_held?t('Selection on hold','الاختيار معلّق'):t('Selected offer','العرض المختار')} · ${aed(selected.total_aed)}</span>
    <h2 dir="auto">${selected.names.join(' + ')}</h2>
    ${inspect?h`<p>${t('Inspect each original against the approved specification, complete quantity and shipment date. Your check is recorded as an exporter assertion.','افحص كل أصل مقابل المواصفات المعتمدة والكمية الكاملة وتاريخ الشحن. يسجل الفحص كتأكيد من المصدّر.')}</p>
      <form id="ng-inspection">
        ${selected.lines.map((row,i)=>h`<fieldset class="ng-lot">
          <legend>${selected.names[i]} · ${quantity(row)}</legend>
          <p>${t('Declaration through','الإقرار حتى')} ${date(row.declaration_until)} · ${aed(row.delivered_total_aed)}</p>
          <div class="ng-links">${sources(row).map(x=>fileLink(ctx,x,x===row.cover_sha256))}</div>
          <label>${t('Signed declaration reference and page','مرجع الإقرار الموقع ورقم الصفحة')}
            <input name="ref-${i}" dir="auto" autocomplete="off" minlength="3" maxlength="140" required></label>
          <label class="ng-check"><input type="checkbox" name="lot-${i}" required>
            ${t('I inspected the signature, UAE origin, date and stated quantity.','فحصت التوقيع والمنشأ الإماراتي والتاريخ والكمية المذكورة.')}</label>
        </fieldset>`)}
        <label class="ng-check"><input type="checkbox" name="fit" required>
          ${t('The complete quantity matches the approved specification.','الكمية الكاملة مطابقة للمواصفات المعتمدة.')}
          <bdi>${m.terms.quality}</bdi></label>
        <div class="actions"><button class="primary">${t('Record inspection','سجّل الفحص')}</button></div>
      </form>`:h`
        <p>${m.selection_held?lang(m.headline):q?.evidence_review?t('Inspection recorded. Further checks and any seal remain separate decisions.','سُجل الفحص. تبقى الفحوص والختم قرارات مستقلة.'):
          t('Review this case and resolve outstanding holds.','راجع هذه الحالة وعالج أسباب الإيقاف.')}</p>
        <div class="actions">
          <a class="primary" href="${ctx.href('desk')}">${t('Open case desk','افتح مكتب الشحنة')}</a>
          <a href="${ctx.href('whatsapp')}">${t('Continue in chat','تابع في المحادثة')}</a>
          ${c.has_pack && h`<a href="${ctx.href('review')}">${t('Share for review','المشاركة للمراجعة')}</a>`}
        </div>`}
    ${m.status==='selected' && !m.expired && h`<div class="actions">${button('withdraw',t('Withdraw selection','اسحب الاختيار'),'ng-danger')}</div>`}
  </section>`
}

function audit(ctx,m) {
  const record=events=>h`<ol class="ng-log">${[...events].reverse().map(e=>h`<li>
    <div><strong>${e.seq}. <bdi>${e.kind.replaceAll('_',' ')}</bdi> ${e.sid && supplier(ctx.data,e.sid)}</strong>
      <small>${localTime(e.at)}</small></div>
    ${e.reasons?.length>0 && h`<p>${e.reasons.map(k=>meaning(ctx.data,k)).join(' ')}</p>`}
    <code dir="ltr">${e.hash}</code>
    ${fold(t('Event data','بيانات الحدث'),h`<pre dir="ltr">${JSON.stringify(e,null,2)}</pre>`)}
  </li>`)}</ol>`
  return h`<section class="card">
    ${fold(t('Decision history','سجل القرارات')+' · '+m.events.length,record(m.events))}
    ${m.history.map(v=>fold(t('Earlier mandate','تفويض سابق')+' · '+v.edition,h`
      ${mandateSummary(ctx,v)} ${record(v.events)}`))}
  </section>`
}

function readTerms(ctx,form) {
  const obj={...ctx.data.defaults}, values=new FormData(form)
  const approved=[],excluded=[]
  for(const f of form.elements) {
    if(f.name==='supplier') {
      if(f.value==='ask')approved.push(f.dataset.id)
      if(f.value==='exclude')excluded.push(f.dataset.id)
    } else if(f.name && Object.hasOwn(obj,f.name)) {
      obj[f.name]=f.type==='checkbox'?f.checked:numbers.is(f)?readNumber(f):values.get(f.name)
    }
  }
  if(!approved.length)throw new Error(t('Choose at least one recipient.','اختر مستلماً واحداً على الأقل.'))
  if(obj.allow_split && (!obj.allow_partial || obj.quantity<2))
    throw new Error(t('To split a lot, allow partial quantities and request at least two units.','للتقسيم اسمح بالكميات الجزئية واطلب وحدتين على الأقل.'))
  if(obj.max_moq>obj.quantity)throw new Error(t('MOQ exceeds the requested quantity.','الحد الأدنى يتجاوز الكمية المطلوبة.'))
  if(obj.max_followups>=obj.max_rounds)throw new Error(t('Allow room for the first request within the total.','اترك مجالاً للطلب الأول ضمن الإجمالي.'))
  if(obj.expires_on>obj.deliver_by)throw new Error(t('Authority cannot outlast delivery.','لا يجوز أن يمتد التفويض بعد موعد التسليم.'))
  return {...obj,approved,excluded}
}

function setupTerms(ctx,form) {
  const f=form.elements
  const route=()=>{
    const paired=f.channel.value==='paired'
    $('[data-ng-route]',form).textContent={
      local:t('Fictional phones only. These are planning estimates. No supplier has quoted yet.','هواتف افتراضية فقط. هذه تقديرات للتخطيط. لم يقدم أي مورد عرضاً بعد.'),
      draft:t('I prepare messages for you. No automatic contact. You can record a reply from each recipient.','أجهز لك الرسائل دون تواصل تلقائي. يمكنك تسجيل رد كل مستلم.'),
      paired:t('Eligible, opted-in WhatsApp recipients only. Stale routes and closed service windows are blocked.','مستلمو واتساب الموافقون المؤهلون فقط. يُحظر الإرسال عند تغير المسار أو إغلاق نافذة الخدمة.')
    }[f.channel.value]
    for(const s of form.querySelectorAll('[data-paired]')){
      const unavailable=paired && s.dataset.paired!=='true'
      s.options[0].disabled=unavailable
      if(unavailable && s.value==='ask')s.value='hold'
    }
  }
  route()
  const sameQuantity=()=>numbers.number(f.quantity)===numbers.number(f.max_moq)
  let autoMOQ=sameQuantity()
  form.addEventListener('input',e=>{
    if(e.target===f.quantity && autoMOQ){
      const value=numbers.text(f.quantity)
      if(value!==null)numbers.set(f.max_moq,value)
    }
    if(e.target===f.max_moq)autoMOQ=sameQuantity()
    if(e.target===f.allow_split && f.allow_split.checked)f.allow_partial.checked=true
    if(e.target===f.allow_partial && !f.allow_partial.checked)f.allow_split.checked=false
    if(e.target===f.max_rounds && f.max_rounds.validity.valid && numbers.number(f.max_rounds)<=numbers.number(f.max_followups))
      numbers.set(f.max_followups,Math.max(0,numbers.number(f.max_rounds)-1))
    if(e.target===f.allow_expedite && !f.allow_expedite.checked)numbers.set(f.max_expedite_aed,0)
    if(e.target===f.max_expedite_aed && numbers.number(f.max_expedite_aed)>0)f.allow_expedite.checked=true
    if(e.target===f.deliver_by && f.deliver_by.value && f.expires_on.value>f.deliver_by.value)
      f.expires_on.value=f.deliver_by.value
    if(e.target===f.channel)route()
  })
}

function readEvidence(ctx,form) {
  const quote=ctx.case.latest_quote
  const values=new FormData(form), references={}
  for (const [i,row] of quote.negotiated.lines.entries()) {
    const reference=(values.get('ref-'+i)||'').trim()
    if(reference.length<3)throw new Error(t('Enter an exact reference for each lot.','أدخل مرجعاً دقيقاً لكل دفعة.'))
    references[row.supplier_id]={
      checked:values.has('lot-'+i),sha256:row.sha256,quantity:row.quantity,
      expires:row.declaration_until,reference
    }
  }
  const ref=Object.values(references).map(r=>r.reference).join(' · ')
  return {quote_sha256:quote.sha256,reference:ref.slice(0,140),fit_checked:values.has('fit'),
          valid_until:quote.origin_declaration_valid_until,confirmed:true,references}
}

function confirmDialog(el,title,description,cta) {
  return new Promise(resolve=>{
    const dialog=document.createElement('dialog')
    dialog.className='ng-confirm'
    dialog.setAttribute('aria-labelledby','ng-confirm-title')
    dialog.innerHTML=h`<h2 id="ng-confirm-title">${title}</h2>
      <div>${description}</div><div class="actions">
       <button type="button" data-abort autofocus>${t('Cancel','إلغاء')}</button>
       <button type="button" data-confirm class="primary">${cta}</button>
      </div>`
    el.appendChild(dialog)
    $('[data-abort]',dialog).onclick=()=>dialog.close('cancel')
    $('[data-confirm]',dialog).onclick=()=>dialog.close('yes')
    dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue==='yes')}
    dialog.showModal()
  })
}

function showPhone(ctx,target,answer,focus='a') {
  if (!/^\/supplier-handset#[a-zA-Z0-9_-]{43}$/.test(answer.url||'')) {
    throw new Error(t('This link cannot be recovered. Issue a new one.','تعذر استرجاع الرابط. أنشئ رابطاً جديداً.'))
  }
  target.innerHTML=h`<div class="ng-links">
    <a class="primary" href="${answer.url}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">
      ${ic('external',16)} ${t('Open phone','افتح الهاتف')}</a>
    <button type="button" data-copy>${t('Copy link','انسخ الرابط')}</button>
    </div>
    <small>${t('Private exercise link. Expires at','رابط تجربة خاص. ينتهي في')} ${localTime(answer.expires_at*1000)}</small>`
  $('[data-copy]',target).onclick=async()=>{
    const url=new URL(answer.url,location.origin).href
    try{
      await navigator.clipboard.writeText(url)
      ctx.notice(t('Private phone link copied.','نُسخ رابط الهاتف الخاص.'))
    } catch{
      const input=document.createElement('input')
      input.type='text';input.readOnly=true;input.dir='ltr';input.value=url
      input.setAttribute('aria-label',t('Private phone link','رابط هاتف خاص'))
      target.appendChild(input)
      input.focus();input.select()
      input.onblur=()=>input.remove()
    }
  }
  if(focus)$(focus,target).focus({preventScroll:true})
}

// Keep already issued links visible during same-case polling. They are never
// serialised, recovered from the server, or retained across navigation.
let phoneLinks
function currentLinks(ctx) {
  const m=ctx.data.mandate
  const enabled=m?.link_ids && !ctx.case?.conversation?.paused && ctx.session?.kind==='demo'
  const key=enabled && [ctx.case.case_id,m.id,m.terms_hash].join('/')
  const prior=key && phoneLinks?.key===key?phoneLinks:null
  const current={key,items:new Map(),focus:null}
  if(prior){
    for(const [sid,receipt] of prior.items){
      if(m.link_ids.includes(receipt.link_id) && !m.peers[sid]?.stopped && !m.peers[sid]?.intake_hold)current.items.set(sid,receipt)
    }
    current.focus=prior.focus
  }
  phoneLinks=current
  if(key){
    ctx.signal?.addEventListener('abort',()=>{
      const node=document.activeElement
      current.focus=node?.closest('[data-ng-reveal]')?{
        sid:node.closest('[data-peer]').dataset.peer,selector:node.matches('button')?'button':'a'}:null
    },{once:true})
    const observer=new MutationObserver(()=>{
      if(!ctx.el.isConnected){
        observer.disconnect()
        current.items.clear()
        if(phoneLinks===current)phoneLinks=null
      }
    })
    observer.observe(ctx.el.parentElement,{childList:true})
  }
  return current
}
window.addEventListener('pagehide',()=>{phoneLinks?.items.clear();phoneLinks=null})

export function render(ctx) {
  const {el,data:d,case:c}=ctx, m=d.mandate
  const links=currentLinks(ctx)
  const scope=m?{mandate_id:m.id,terms_hash:m.terms_hash}:{}
  let editing=false,busy=false
  const draw=()=>{
    const canStart=d.eligible && closed(m) && !c?.conversation?.paused
    const empty=h`<section class="card"><h2>${t('Start with a sourcing decision','ابدأ بقرار توريد')}</h2>
      <p>${!c?t('Open a shipment with a UAE sourcing option.','افتح شحنة فيها خيار توريد إماراتي.'):
        c.conversation?.paused?t('Resume the shipment to edit its mandate.','استأنف الشحنة لتعديل التفويض.'):
        t('Resolve document holds first. Negotiation needs one eligible input and an open request before single-supplier approval.','عالج إيقاف المستندات أولاً. يتطلب التفاوض مكوّناً مؤهلاً وطلباً مفتوحاً قبل اعتماد مورد منفرد.')}</p>
      <div class="actions">
        <a class="primary" href="${ctx.href(c?'desk':'whatsapp')}">${c?t('Open case desk','افتح مكتب الشحنة'):t('Open WhatsApp','افتح واتساب')}</a>
        <a href="${ctx.href('today')}">${t('My shipments','شحناتي')}</a>
      </div></section>`
    el.innerHTML=h`<div class="ng-root" ${!editing && m && ['active','selected','paused'].includes(m.status) && h`data-neg-live`}>
      ${ctx.session?.kind==='private' && h`<div id="phone-link" hidden></div>`}
      <p class="warning" role="alert" data-ng-error hidden></p>
      ${!editing && m && [mandateHeader(ctx,m),inspectSelection(ctx,m),
        !['draft','stale'].includes(m.status) && [mailbox(ctx,m),options(ctx,m)],audit(ctx,m)]}
      ${(canStart || editing) && mandateForm(ctx,m)}
      ${!canStart && !m && empty}
    </div>`
    el.toggleAttribute('data-neg-dirty',editing)
    const form=$('#ng-terms',el)
    if(form)setupTerms(ctx,form)
    if($('#phone-link',el))phoneLink(ctx)
    for(const panel of el.querySelectorAll('[data-ng-reveal]')){
      const sid=panel.closest('[data-peer]').dataset.peer
      const receipt=links.items.get(sid)
      if(receipt)showPhone(ctx,panel,receipt,sid===links.focus?.sid?links.focus.selector:null)
    }
    links.focus=null
  }
  const fail=error=>{
    if(ctx.signal?.aborted)return
    const err=$('[data-ng-error]',el)
    if(!err)return
    err.textContent=error.message || t('Unable to apply the decision. Refresh to check the latest state.','تعذّر تطبيق القرار. حدّث الصفحة لعرض آخر حالة.')
    err.hidden=false
    err.scrollIntoView({block:'nearest'})
  }
  const lock=async run=>{
    if(busy)return
    busy=true
    const current=$('[data-ng-error]',el)
    if(current)current.hidden=true
    try{await run()}catch(err){fail(err)}finally{busy=false}
  }
  const apply=async (key,detail={})=>{
    await ctx.act(key,{...scope,...detail})
    if(!ctx.signal?.aborted){
      await ctx.refresh()
      const next=$('[data-section="negotiate"]')
      if(next && ['choose','attest','activate','resume','propose','amend','reassess','revoke'].includes(key)){
        const section=['choose','attest'].includes(key)?$('[data-ng-inspection]',next):
          key==='reassess'?$('.ng-offer',next):$('.ng-banner',next)
        if(section){
          section.tabIndex=-1
          section.focus({preventScroll:true})
          section.scrollIntoView({block:'start'})
        }
      }
    }
  }
  draw()
  el.addEventListener('input',()=>el.setAttribute('data-neg-dirty',''))
  el.addEventListener('invalid',e=>{
    for(let p=e.target.parentElement;p && p!==el;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true
  },true)
  el.addEventListener('submit',e=>{
    e.preventDefault()
    const form=e.target
    lock(async()=>{
      if(form.id==='ng-terms'){
        const terms=readTerms(ctx,form)
        await apply(editing?'amend':'propose',{terms,replace:editing})
      } else if(form.id==='ng-inspection'){
        await apply('attest',readEvidence(ctx,form))
      } else if(form.dataset.ngForward){
        await apply('forward',{supplier_id:form.dataset.ngForward,text:form.elements.text.value})
      }
    })
  })
  el.addEventListener('click',e=>{
    const target=e.target.closest('[data-neg]')
    if(!target || !el.contains(target))return
    const {neg:key,value}=target.dataset
    lock(async()=>{
      if(key==='edit' || key==='cancel'){
        editing=key==='edit'
        draw()
        if(editing)$('[name=max_extra_aed]',el).focus()
        return
      }
      if(key==='refresh'){
        if(el.hasAttribute('data-neg-dirty') && !(await confirmDialog(el,t('Discard unsaved edits?','تجاهل التعديلات غير المحفوظة؟'),
          t('The latest replies will replace your unsubmitted changes.','ستحل آخر الردود محل التغييرات غير المرسلة.'),t('Refresh','حدّث'))))return
        await ctx.refresh()
        return
      }
      if(key==='handset'){
        const receipt=await ctx.act(key,{...scope,supplier_id:value})
        if(!ctx.signal?.aborted){
          showPhone(ctx,target.closest('[data-ng-reveal]'),receipt)
          if(receipt.link_id && links.key)links.items.set(value,receipt)
        }
        return
      }
      if(key==='choose'){
        const row=m.options[Number(value)]
        const explanation=h`<p>${row.names.join(' + ')} · ${aed(row.total_aed)} · ${days(row.lead_time_days)}</p>
          <p>${t('I will pause requests and hold this offer for your document inspection. No purchase or payment.','سأوقف الطلبات وأحتفظ بالعرض لفحص المستندات. لا شراء أو دفع.')}</p>
          <p class="muted">${t('Cost change','تغيير التكلفة')} ${aed(row.extra_aed)} · ${t('Days spare','أيام احتياطية')} ${num(row.slack_days)}</p>`
        if(await confirmDialog(el,t('Select for inspection?', 'اختر للفحص؟'),explanation,t('Select offer','اختر العرض')))
          await apply('choose',{option_id:row.option_id,choice_token:m.choice_token,confirmed:true})
        return
      }
      if(['withdraw','revoke','close_handsets'].includes(key)){
        const body={
          withdraw:t('I will cancel the current selection and all checks tied to it. Comparison will reopen.','سألغي الاختيار والفحوص المرتبطة به وتعود المقارنة.'),
          revoke:t('I will stop requests, retire phone links and cancel the selection. Previously delivered requests cannot be recalled.','سأوقف الطلبات وأغلق روابط الهواتف وألغي الاختيار. لا يمكن استرداد الطلبات المرسلة.'),
          close_handsets:t('All local phone links for this mandate will stop working. You can issue new links.','ستتوقف كل روابط الهواتف لهذا التفويض. يمكنك إنشاء روابط جديدة.')
        }[key]
        if(!await confirmDialog(el,target.textContent,body,t('Confirm','تأكيد')))return
      }
      await apply(key==='withdraw'?'reassess':key,{confirmed:true})
    })
  })
}

// Private journals only. Browser and phone must each approve this exact link.
export async function phoneLink(ctx) {
  const box=$('#phone-link',ctx.el)
  if(!box || ctx.session?.kind!=='private')return
  let busy=false,deadline
  const update=async(body=null,expand=false)=>{
    if(busy || ctx.signal.aborted || !box.isConnected)return
    busy=true
    try{
      const link=await ctx.api('whatsapp-link',body,ctx.signal)
      if(!box.isConnected || ctx.signal.aborted)return
      const linked=link.state==='linked',claimed=link.state==='claimed',pending=link.state==='pending'
      const isOpen=expand || location.hash==='#phone-link'
      const note=linked?t('Linked exporter phone','هاتف المصدّر المرتبط'):
        t('Connect your WhatsApp account','اربط حسابك على واتساب')
      const disclosure=t(
        'Anyone controlling the linked phone can see this private journal, act on its cases and approve decisions. Your existing phone cases stay separate. Never use a supplier phone or a shared phone.',
        'من يملك الهاتف المرتبط يستطيع الاطلاع على هذا السجل الخاص والتصرف في الشحنات واعتماد القرارات. تبقى حالات الهاتف السابقة منفصلة. لا تستخدم هاتف مورد أو هاتفاً مشتركاً.')
      const setup=h`<p>${disclosure}</p>
        <label>${t('Access duration','مدة الوصول')}
          <select name="link_days">
            <option value="1">${days(1)}</option><option value="7">${days(7)}</option><option value="30">${days(30)}</option>
          </select></label>
        ${link.templates.includes(ctx.lang) && check('phone_alerts',
          t('Allow one approved generic alert when the 24-hour chat window closes.','اسمح بتنبيه عام معتمد عند إغلاق نافذة المحادثة البالغة ٢٤ ساعة.'))}
        <div class="actions"><button type="button" data-link="begin">${t('Issue a five-minute request','أنشئ طلباً لخمس دقائق')}</button></div>`
      const prompt=h`<p>${t('Use your own phone to send this exact message to your verified OriginBridge WhatsApp account. Keep the code private.','أرسل من هاتفك الخاص هذه الرسالة بالضبط إلى حساب OriginBridge الموثق لديك على واتساب. احتفظ بالرمز سراً.')}</p>
        ${link.command?h`<code dir="ltr" class="ng-pair-code">${link.command}</code>`:
          h`<p>${t('For security the original code cannot be displayed again.','لأسباب أمنية لا يمكن عرض الرمز الأصلي مجدداً.')}</p>`}
        <p>${t('After sending, check the phone and approve here.','بعد الإرسال تحقق من الهاتف ووافق هنا.')}</p>`
      const known=h`<p>${link.hidden_number?t('Match the code shown on your phone','طابق الرمز الظاهر على هاتفك'):
          t('Exporter phone ending in','هاتف المصدّر المنتهي بـ')}
        <bdi dir="ltr"><strong>${link.hidden_number?'':'•••• '}${link.ending}</strong></bdi> · ${days(link.days)}</p>
        <p>${disclosure}</p>
        <p>${link.direct_operator?
          t('Direct supplier requests require your approval and each supplier’s opt-in.','تتطلب طلبات الموردين المباشرة موافقتك واشتراك كل مورد.'):
          t('Supplier requests remain drafts. Direct messaging requires a registered business operator.','تبقى طلبات الموردين مسودات. تتطلب الرسائل المباشرة مشغّلاً مسجلاً لدى المنشأة.')}</p>
        <p>${t('Approved status alerts','تنبيهات الحالة المعتمدة')} · ${yesNo(link.alerts)}</p>
        <p>${t('Revoke here or send UNLINK from the phone. STOP also opts out of messaging.','ألغ الربط هنا أو أرسل UNLINK من الهاتف. أرسل STOP لإيقاف الرسائل أيضاً.')}</p>`
      box.hidden=false
      box.innerHTML=h`<details class="card" ${isOpen && h`open`}>
        <summary>${ic('lock',17)} ${note}</summary>
        ${link.id?h`${pending?prompt:known}
          <p class="muted">${linked?t('Access expires','ينتهي الوصول'):t('Request expires','ينتهي الطلب')} · ${localTime(link.expires*1000)}</p>
          ${!link.available && h`<p class="warning">${t('This provider route is unavailable.','مسار المزود هذا غير متاح.')}</p>`}
          <div class="actions">
            ${pending && h`<button type="button" data-link="refresh">${t('Check phone','تحقق من الهاتف')}</button>`}
            ${claimed && link.available && h`<button type="button" class="primary" data-link="confirm">${t('Approve this phone','اعتمد هذا الهاتف')}</button>`}
            <button type="button" class="ng-danger" data-link="unlink">${linked?t('Revoke access','ألغ الوصول'):t('Cancel request','ألغ الطلب')}</button>
          </div>`:link.configured?setup:
            h`<p>${t('A verified phone link requires the configured WhatsApp Business exporter integration. The web agent remains available.','يتطلب ربط الهاتف تهيئة تكامل واتساب للأعمال للمصدّر. يبقى وكيل الويب متاحاً.')}</p>`}
      </details>`
      clearTimeout(deadline)
      if(link.id)deadline=setTimeout(()=>update(null,true),Math.max(1000,Math.min(2147483000,link.expires*1000-Date.now()+1000)))
      if(location.hash==='#phone-link')box.scrollIntoView({block:'start'})
      box.onclick=async e=>{
        const key=e.target.closest('[data-link]')?.dataset.link
        if(!key || busy)return
        if(key==='refresh'){await update(null,true);return}
        const input={action:key,confirm:true}
        if(key==='begin'){
          input.days=Number($('[name=link_days]',box).value)
          input.alerts=Boolean($('[name=phone_alerts]',box)?.checked)
        }else input.link_id=link.id
        if(key==='confirm'){
          input.claim_id=link.claim
          if(!await confirmDialog(ctx.el,t('Grant access to this phone?','امنح الوصول لهذا الهاتف؟'),
            known,t('Approve access','اعتمد الوصول')))return
        }
        await update(input,true)
      }
      if(['confirm','unlink'].includes(body?.action))await ctx.refresh()
    }catch(error){
      if(!ctx.signal.aborted)ctx.notice(error.message,true)
    }finally{busy=false}
  }
  ctx.signal.addEventListener('abort',()=>clearTimeout(deadline),{once:true})
  await update()
}

// Guest path has no exporter API dependency. Tokens are read once from a URL
// fragment. Only this tab can reuse one on reload, and requests omit cookies.
const guestRoot = $('#supplier-handset')
if(guestRoot)startPhone(guestRoot)

function offerCreator(s) {
  return h`<details class="ng-maker"><summary>${ic('file',16)} ${t('Write a quote PDF','أنشئ عرض سعر PDF')}</summary>
    <form id="phone-offer">
      <p class="muted">${t('Fictional quote for this request. Preparing a PDF does not send it.','عرض افتراضي لهذا الطلب. لا يُرسل الملف عند إعداده.')}</p>
      <div class="ng-grid">
        ${numeric({},'amount',t('Delivered total · AED','إجمالي التسليم · درهم'),.01,99999999999,.01)}
        ${numeric({},'days',t('Calendar days','الأيام التقويمية'),1,365)}
        ${numeric(s,'quantity',t('Quantity','الكمية')+' · '+choices().unit[s.unit],1,1e8)}
      </div>
      ${check('amended',t('Replace the earlier offer','استبدل العرض السابق'))}
      ${check('signed',t('Include a fictional signed UAE origin declaration','أرفق إقرار منشأ إماراتياً موقعاً للمحاكاة'))}
      <label hidden data-expiry>${t('Declaration valid through','الإقرار صالح حتى')}
        <input type="date" name="expiry" dir="ltr"></label>
      <label>${t('Optional supplier note','ملاحظة اختيارية من المورد')}
        <small>${t('Arabic and mixed-language notes travel with the PDF as separate cover text.','تُرسل الملاحظة العربية أو المختلطة كنص مستقل مرافق لملف PDF.')}</small>
        <input name="note" dir="auto" maxlength="240"></label>
      <div class="actions">
        <button type="submit">${t('Prepare PDF','أعدّ الملف')}</button>
        <button type="button" data-cancel-pdf>${t('Cancel','إلغاء')}</button>
      </div>
    </form></details>`
}

function phoneShell(s) {
  const quoting=s.purpose==='offer'
  const recording=quoting && s.voice && navigator.mediaDevices?.getUserMedia && window.MediaRecorder
  const accepted=['.pdf',...(quoting?['.txt','.csv','.tsv']:[]),
                  ...(quoting && s.photo?['.jpg','.jpeg','.png']:[]),
                  ...(quoting && s.voice?['.ogg','.opus','.wav','.webm','.mp4','.m4a','.mp3','.aac','.amr']:[])]
  return h`<div class="ng-phone">
    <header>
      <img src="/static/logo.svg" width="38" height="38" alt="">
      <div><span class="ng-caption">${t('Local supplier phone','هاتف مورد محلي')}</span>
        <h1>${s.label}</h1></div>
      <button type="button" id="phone-language" lang="${t('ar','en')}">${t('العربية','English')}</button>
    </header>
    <div class="ng-notice">${t('Simulation · fictional information only · no orders','محاكاة · بيانات وهمية فقط · لا طلبات شراء')}</div>
    <section class="ng-messages" role="log" aria-label="${t('Messages','الرسائل')}" tabindex="0"></section>
    <div class="ng-compose">
      <div class="ng-paused warning" hidden>${t('This request is paused.','هذا الطلب متوقف مؤقتاً.')}</div>
      <div role="status" id="phone-notice" hidden></div>
      ${quoting && offerCreator(s)}
      <form id="phone-reply" autocomplete="off">
        <div id="phone-file" hidden></div>
        <div class="ng-text">
          <textarea rows="2" name="text" dir="auto" maxlength="5000"
            aria-label="${t('Supplier response','رد المورد')}" placeholder="${t('Reply in your own words…','اكتب ردّك…')}"></textarea>
          <button type="submit" class="primary">${t('Send','أرسل')}</button>
        </div>
        <div class="ng-tools">
          <input name="file" type="file" accept="${accepted.join(',')}" hidden>
          <button type="button" data-attach>${ic('plus',16)} ${t('Attach','أرفق')}</button>
          ${recording && h`<button type="button" data-record>${t('Record voice','سجّل صوتاً')}</button>`}
          ${quoting && check('transcript',t('Voice transcript','تفريغ صوتي'))}
          <button type="button" data-stop class="ng-danger">${t('Opt out','إلغاء الاشتراك')}</button>
        </div>
      </form>
      <small>${t('PDF · 2 MB, 6 pages','ملف PDF · ٢ ميغابايت، ٦ صفحات')}
        ${quoting && s.photo && t(' · Photo up to 4 MB',' · صورة حتى ٤ ميغابايت')}
        ${quoting && s.voice && t(' · Audio up to 4 MB',' · صوت حتى ٤ ميغابايت')}
        ${quoting && t(' · Text up to 64 KB',' · نص حتى ٦٤ كيلوبايت')}</small>
    </div>
  </div>`
}

function startPhone(root) {
  const storeKey='ob-supplier.tab.v1'
  const fragment=location.hash.slice(1)
  let token=fragment
  let ar=new URLSearchParams(location.search).get('lang')==='ar'
  try{
    if(!fragment)token=sessionStorage.getItem(storeKey)
    if(fragment)sessionStorage.setItem(storeKey,fragment)
  }catch{}
  const language=()=>{
    document.documentElement.lang=ar?'ar':'en'
    document.documentElement.dir=ar?'rtl':'ltr'
    history.replaceState({},'',location.pathname+(ar?'?lang=ar':''))
  }
  language()
  let data,previous,open=true,timer,pending,upload,preview,stream,recorder,recordTimer
  const echoes=new Map()
  let version=0,busy=false,localRetry,mediaVersion=0,linkedNote=''
  const loaded=()=>Boolean($('#phone-reply',root))
  const notify=(text='',error=false)=>{
    const n=$('#phone-notice',root)
    if(n){n.hidden=!text;n.textContent=text;n.classList.toggle('danger',error)}
  }
  function stopAudio(){
    if(recorder?.state==='recording')recorder.stop()
    stream?.getTracks().forEach(track=>track.stop())
    clearTimeout(recordTimer)
  }
  function resetMedia(){
    if(preview)URL.revokeObjectURL(preview)
    preview=upload=undefined
    linkedNote=''
    mediaVersion++
  }
  function closePhone(text){
    open=false
    clearTimeout(timer)
    stopAudio()
    resetMedia()
    token=''
    echoes.clear()
    try{sessionStorage.removeItem(storeKey)}catch{}
    root.removeAttribute('aria-busy')
    root.innerHTML=h`<section class="card ng-ended"><h1>${t('Supplier phone closed','أُغلق هاتف المورد')}</h1>
      <p>${text}</p></section>`
  }
  const expired=()=>t('Use a current private phone link from the exporter.','استخدم رابط هاتف خاصاً سارياً من المصدّر.')
  if(!/^[a-zA-Z0-9_-]{43}$/.test(token||'')){closePhone(expired());return}
  async function api(path,body,asFile=false) {
    const multi=body instanceof FormData
    const response=await fetch('/api/supplier-handset/'+path,{
      // The fragment has already been removed. Firefox maps "no-referrer"
      // POSTs to a null Origin, which the shared write boundary must reject.
      method:body?'POST':'GET',mode:'same-origin',cache:'no-store',credentials:'omit',referrerPolicy:'same-origin',
      headers:{Authorization:'Bearer '+token,...(body&&!multi?{'Content-Type':'application/json'}:{})},
      body:body && !multi ? JSON.stringify(body) : body
    })
    if(!response.ok){
      if([403,404,410].includes(response.status))closePhone(expired())
      const error=new Error(response.status===409?t('Request changed or paused. Check the latest message.','تغيّر الطلب أو توقف. راجع آخر رسالة.'):
        response.status===413?t('Use a file under 4 MB.','استخدم ملفاً أصغر من 4 ميغابايت.'):
        t('Check your details. Try a short message or a readable file.','راجع التفاصيل. أرسل رسالة قصيرة أو ملفاً مقروءاً.'))
      error.status=response.status
      throw error
    }
    return asFile?response.blob():response.json()
  }
  const drawLog=()=>{
    const log=$('.ng-messages',root)
    const rows=data.messages.flatMap(msg=>echoes.has(msg.turn)?[echoes.get(msg.turn),msg]:[msg])
    const signature=JSON.stringify(rows)
    if(!log || signature===previous)return
    const nearEnd=!previous || log.scrollHeight-log.clientHeight-log.scrollTop<100
    log.innerHTML=h`${rows.map(msg=>h`<article class="${msg.sender==='agent'?'ng-in':'ng-out'}">
      <span>${msg.sender==='agent'?t('OriginBridge agent','وكيل OriginBridge'):t('You','أنت')}</span>
      <p dir="auto">${messageText(lang(msg))}</p>
      <small>${msg.source && msg.source.toUpperCase()} ${msg.at && localTime(msg.at)}</small>
    </article>`)}`
    previous=signature
    if(nearEnd)log.scrollTop=log.scrollHeight
  }
  const enabled=()=>{
    if(!loaded())return
    $('.ng-paused',root).hidden=!data.paused
    $('.ng-paused',root).textContent=data.intake_held?
      t('Reply limit reached. Earlier terms are on hold.','بلغنا حد الردود وعُلّقت الشروط السابقة.'):
      t('This request is paused.','هذا الطلب متوقف مؤقتاً.')
    for(const ctrl of root.querySelectorAll('form :is(input,textarea,button)')){
      ctrl.disabled=busy || (data.paused && !ctrl.hasAttribute('data-stop')) ||
        (recorder?.state==='recording' && !ctrl.hasAttribute('data-record'))
    }
    const transcript=$('[name=transcript]',root)
    if(upload && transcript)transcript.disabled=true
    $('#phone-language',root).disabled=busy || recorder?.state==='recording'
  }
  async function refresh() {
    if(!open)return
    clearTimeout(timer)
    const seq=++version
    try{
      const latest=await api('current')
      if(seq!==version || !open)return
      data=latest
      if(!loaded())drawPhone()
      drawLog()
      enabled()
      if(localRetry)notify()
      localRetry=false
    }catch{
      if(!open)return
      localRetry=true
      const err=t('Connection lost. Retrying locally…','انقطع الاتصال. إعادة المحاولة محلياً…')
      if(!loaded())root.textContent=err
      else notify(err,true)
    }finally{
      if(open && seq===version)timer=setTimeout(refresh,document.hidden?14000:3200)
    }
  }

  function reviewIssue(file) {
    if(data?.purpose!=='review' || !file || !/\.pdf$/i.test(file.name))return ''
    return file.size>2097152?'over_limit':!file.size?'unreadable':''
  }
  function attachment(file,cover='') {
    resetMedia()
    const form=$('#phone-reply',root), host=$('#phone-file',root)
    const issue=reviewIssue(file)
    upload=file
    linkedNote=file?cover:''
    host.hidden=!file
    form.elements.file.value=''
    form.elements.text.readOnly=Boolean(issue)
    if(issue)form.elements.text.setAttribute('aria-describedby','phone-file')
    else form.elements.text.removeAttribute('aria-describedby')
    if(file){
      if(form.elements.transcript)form.elements.transcript.checked=false
      const quote=!issue && file.type==='application/pdf', audio=!issue && file.type.startsWith('audio/')
      if(quote || audio)preview=URL.createObjectURL(file)
      host.innerHTML=h`<span dir="auto">${file.name}</span>
        ${quote && h`<a href="${preview}" download="${file.name}">${t('Download','تنزيل')}</a>`}
        ${audio && h`<audio controls src="${preview}"></audio>`}
        <button type="button">${t('Remove','إزالة')}</button>
        ${issue && h`<div class="warning" data-phone-issue role="status">
          <strong>${issue==='over_limit'?t('PDF exceeds 2 MB.','الملف أكبر من ٢ ميغابايت.'):t('Empty PDF.','الملف فارغ.')}</strong>
          ${t('Send will report an unreadable change and put the earlier declaration on hold. The file and note stay here. Remove to cancel.',
            'سيُبلّغ الإرسال عن تغيير غير مقروء ويعلّق الإقرار السابق. سيبقى الملف والنص هنا. اضغط إزالة للإلغاء.')}
        </div>`}
        ${linkedNote && h`<div data-phone-cover>
          <strong>${t('Cover note sent alongside this PDF','النص المرافق لهذا الملف')}</strong>
          <p dir="auto">${messageText(linkedNote)}</p>
          <small>${t('Separate from the PDF. Prepare it again to edit the note.','النص منفصل عن الملف. أعد إعداد الملف لتعديل الملاحظة.')}</small>
        </div>`}`
      $('button',host).onclick=()=>attachment()
    }else host.replaceChildren()
    enabled()
  }
  const lock=async callback=>{
    if(busy || !open)return
    busy=true;enabled();notify()
    try{await callback()}catch(ex){
      if(open)notify(ex.status?ex.message:t('Could not confirm. Retry here to avoid a duplicate.','لم نتمكن من التأكيد. أعد المحاولة هنا لمنع التكرار.'),true)
    }finally{busy=false;enabled()}
  }
  async function send(stop=false) {
    const form=$('#phone-reply',root)
    const file=!stop && upload
    const issue=reviewIssue(file), written=form.elements.text.value
    const text=stop?'STOP':issue?'':data.purpose==='review'?written:[file && linkedNote,written.trim()].filter(Boolean).join('\n')
    if(text.length>5000){
      notify(t('Reduce the cover note and reply to 5,000 characters combined.','اختصر الملاحظة والرد إلى ٥٬٠٠٠ حرف إجمالاً.'),true)
      return
    }
    const transcript=Boolean(!stop && !file && form.elements.transcript?.checked)
    if(!file && !text.trim()){form.elements.text.focus();return}
    const stamp=JSON.stringify([text,transcript,mediaVersion,issue])
    if(pending?.stamp!==stamp)pending={stamp,id:crypto.randomUUID()}
    const event_id=pending.id
    notify(t('Sending on this device…','جارٍ الإرسال محلياً…'))
    let result
    if(issue)result=await api('review-issue',{event_id,reason:issue})
    else if(file){
      const body=new FormData()
      body.append('event_id',event_id)
      body.append('text',text)
      body.append('file',file,file.name)
      result=await api('media',body)
    }else result=await api('reply',{event_id,text,transcript})
    pending=null
    if(result.link_retired){
      closePhone(lang(result.feedback)||t('Response received. This link has reached its limit.','استلمنا الرد وانتهى حدّ استخدام الرابط.'))
      return
    }
    if(result.closed){closePhone(t('Your opt-out is recorded.','سُجل إلغاء الاشتراك.'));return}
    if(!open)return
    if(result.turn&&data.purpose==='review'){
      // Keep a sender's words in this page only. Discard on close or reload.
      const echo=(base)=>[file&&!issue&&base,text].filter(Boolean).join('\n')
      echoes.set(result.turn,{sender:'supplier',source:file&&!issue?'pdf':'text',
        en:issue?'Reported an unreadable or oversized file.':echo('PDF attached'),
        ar:issue?'أبلغت عن ملف غير مقروء أو كبير جدًا.':echo('ملف PDF مرفق')})
    }
    form.reset()
    if(issue)form.elements.text.value=written
    attachment()
    notify(result.turn?t('Reply recorded.','سُجّل الرد.'):lang(result.feedback)||t('Response received.','تم استلام الرد.'))
    await refresh()
    const log=$('.ng-messages',root)
    if(log)log.scrollTop=log.scrollHeight
  }

  async function prepareQuote(form) {
    const entries=form.elements
    const req={
      amount:readNumber(entries.amount),days:readNumber(entries.days),quantity:readNumber(entries.quantity),
      signed:entries.signed.checked,expiry:entries.signed.checked?entries.expiry.value:null,
      amended:entries.amended.checked,note:entries.note.value
    }
    // The portable exercise PDF uses a Latin typeface. Keep any other script
    // intact as a visible, separately hashed attachment caption.
    const cover=/[^\u0020-\u00ff]/.test(req.note)?req.note.trim():''
    if(cover)req.note=''
    const blob=await api('compose',req,true)
    if(!open)return
    attachment(new File([blob],'OriginBridge-simulation-quote.pdf',{type:'application/pdf'}),cover)
    form.closest('details').open=false
    notify(cover?t('Review the PDF and its separate cover note before sending.','راجع الملف والنص المرافق المنفصل قبل الإرسال.'):
      t('PDF attached. Check it before sending.','أُرفق الملف. افحصه قبل الإرسال.'))
  }
  async function microphone(button) {
    if(recorder?.state==='recording'){stopAudio();return}
    busy=true;enabled()
    try{
      stream=await navigator.mediaDevices.getUserMedia({audio:true})
      if(!open){stopAudio();return}
      const type=['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus'].find(s=>MediaRecorder.isTypeSupported(s))
      recorder=type?new MediaRecorder(stream,{mimeType:type}):new MediaRecorder(stream)
      const chunks=[]
      recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
      recorder.onstop=()=>{
        if(!open)return
        const subtype=recorder.mimeType.split(';')[0]
        const ext=({ 'audio/webm':'webm','audio/ogg':'ogg','audio/mp4':'m4a' })[subtype] || 'webm'
        if(chunks.length)attachment(new File(chunks,'voice.'+ext,{type:subtype}))
        button.textContent=t('Record voice','سجّل صوتاً')
        notify(t('Check the recording. Voice terms need written confirmation.','راجع التسجيل. يلزم تأكيد الشروط كتابةً.'))
        enabled()
      }
      recorder.start()
      button.textContent=t('Finish recording','أنه التسجيل')
      notify(t('Recording for up to 45 seconds…','جارٍ التسجيل لمدة أقصاها 45 ثانية…'))
      recordTimer=setTimeout(stopAudio,45000)
    }catch{stopAudio();notify(t('Microphone unavailable. You can type a transcript.','الميكروفون غير متاح. يمكنك كتابة النص المفرغ.'),true)}
    finally{busy=false;enabled()}
  }

  function drawPhone() {
    const saved={}
    for(const ctrl of root.querySelectorAll('form [name]:not([type=file])')){
      saved[ctrl.name]=ctrl.type==='checkbox'?ctrl.checked:numbers.is(ctrl)?numbers.text(ctrl)??ctrl.value:ctrl.value
    }
    const expanded=$('.ng-maker',root)?.open
    document.title=data.label+' · OriginBridge'
    root.innerHTML=phoneShell(data)
    root.removeAttribute('aria-busy')
    for(const ctrl of root.querySelectorAll('form [name]')){
      if(!Object.hasOwn(saved,ctrl.name))continue
      if(numbers.is(ctrl))numbers.set(ctrl,saved[ctrl.name])
      else ctrl[ctrl.type==='checkbox'?'checked':'value']=saved[ctrl.name]
    }
    previous=null
    drawLog()
    const form=$('#phone-reply',root)
    const offer=$('#phone-offer',root)
    if(offer){
      offer.closest('details').open=Boolean(expanded)
      const signed=offer.elements.signed
      const toggle=()=>{
        $('[data-expiry]',offer).hidden=!signed.checked
        offer.elements.expiry.required=signed.checked
      }
      toggle()
      signed.onchange=toggle
      offer.onsubmit=e=>{e.preventDefault();lock(()=>prepareQuote(offer))}
      $('[data-cancel-pdf]',offer).onclick=()=>{offer.closest('details').open=false}
    }
    if(upload)attachment(upload,linkedNote)
    $('#phone-language',root).onclick=()=>{ar=!ar;language();drawPhone()}
    $('[data-attach]',form).onclick=()=>form.elements.file.click()
    form.elements.file.onchange=e=>{
      const file=e.target.files[0]
      if(!file)return
      if(reviewIssue(file)){
        attachment(file)
        return
      }
      if(/\.pdf$/i.test(file.name) && file.size>2097152){
        notify(t('Use a PDF of up to 2 MB and six pages.','استخدم ملف PDF حتى ٢ ميغابايت وست صفحات.'),true)
        return
      }
      if(/\.(txt|csv|tsv)$/i.test(file.name) && file.size>64000){
        notify(t('Use a text file of up to 64 KB.','استخدم ملفاً نصياً حتى ٦٤ كيلوبايت.'),true)
        return
      }
      if(file.size>4194304 || !file.size){
        notify(t('Choose a non-empty file up to 4 MB.','اختر ملفاً غير فارغ حتى 4 ميغابايت.'),true)
        return
      }
      attachment(file)
    }
    if($('[data-record]',form))$('[data-record]',form).onclick=e=>microphone(e.currentTarget)
    $('[data-stop]',form).onclick=async()=>{
      if(await confirmDialog(root,t('Stop all messages for this request?','هل توقف جميع رسائل هذا الطلب؟'),
         t('This phone link will close.','سيُغلق رابط الهاتف.'),t('Opt out','إلغاء الاشتراك')))lock(()=>send(true))
    }
    form.onsubmit=e=>{e.preventDefault();lock(()=>send())}
    enabled()
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden && open)refresh()})
  window.addEventListener('pagehide',()=>{
    clearTimeout(timer)
    stopAudio()
    resetMedia()
  })
  window.addEventListener('pageshow',e=>{if(e.persisted && open){root.replaceChildren();refresh()}})
  refresh()
}
