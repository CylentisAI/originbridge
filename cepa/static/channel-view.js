import {h,ic,t,rtl,num,days,date,sourceLink,messageText} from './ui.js'
import {basisTitle} from './destinations.js'
import {eventBody,eventActor,delivery} from './case-log.js'

const paths={
  wa:'M3.5 20.5 5 16.1a9 9 0 1 1 3.1 3L3.5 20.5Zm5.1-13q.8-.7 1.3.2l1 2q.1.5-.7 1.4c-.3.4 1.9 2.8 2.7 2.8l1.2-1q.4-.2 2.4.9.8.4.1 1.6-.8 1.2-2.8.9c-2.7-.4-6.3-4.2-6.1-6.7q.1-1.4.9-2.1Z',
  clip:'m20 11-8.7 8.7a5.5 5.5 0 0 1-7.8-7.8l9-9a4 4 0 0 1 5.7 5.7l-9 9a2.4 2.4 0 1 1-3.4-3.4l8-8',
  mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8',
  send:'M3 3 22 12 3 21l2.2-9Zm2.2 9H21',
  stop:'M5 5h14v14H5z', pause:'M8 6v12M16 6v12', play:'M6 4 20 12 6 20Z',
  side:'M3 4h18v16H3Zm11 0v16M6 8h4M6 12h4',
  back:'M9 5 2 12l7 7M3 12h18', dots:'M5 12h.1M12 12h.1M19 12h.1',
  route:'M3 6h10a3 3 0 0 1 0 6H9a3 3 0 1 0 0 6h11M17 15l3 3-3 3',
  expand:'M14 4h6v6M4 14v6h6M20 4 4 20',switch:'m8 6 6 6-6 6'
}
export const icon=(k,n=19)=>paths[k]?h`<svg aria-hidden="true" class="i i-${k}" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="${k==='dots'?3:1.8}"><path d="${paths[k]}"/></svg>`:ic(k,n)
const name=(v)=>rtl()?v.ar:v.en
export const cmd=(action,label,cls='',glyph='',value='',id='')=>h`<button type="button" ${id&&h`id="${id}"`} ${action==='history'?h`aria-label="${t('Shipments','الشحنات')}"`:action==='new'?h`aria-label="${t('New shipment','شحنة جديدة')}"`:''} class="${cls}" data-do="${action}" data-value="${value}">${glyph&&icon(glyph,17)}${label}</button>`
const only=(act,k,label,cls='')=>h`<button type="button" data-do="${act}" title="${label}" aria-label="${label}" class="icon ${cls}">${icon(k,21)}</button>`
const short=s=>s?.slice(-8)||''
export const url=(s,p='/desk')=>p+'?lang='+t('en','ar')+(s.active?'&case='+s.active:'')
const operations=(s,tab)=>'/operations?tab='+tab+'&lang='+t('en','ar')+(s.active?'&case='+s.active:'')
function tariffLink(path) {
  if(typeof path!=='string'||!/^\/markets\?/.test(path))return ''
  const target=new URL(path,location.origin)
  target.searchParams.set('lang',t('en','ar'))
  return h`<a class="text-btn" href="${target.pathname+target.search+target.hash}">${t('Open tariff evidence','عرض أدلة التعرفة')} ${icon('arrow',15)}</a>`
}
const exercise=s=>s.workspace==='demo'
const inTalks=c=>['draft','active','paused','selected','stale'].includes(c?.negotiation?.status)
const retention=s=>s.expires?t('This '+(exercise(s)?'exercise':'private journal')+' expires '+date(s.expires*1000)+'.',
    (exercise(s)?'تنتهي هذه التجربة في ':'ينتهي هذا السجل الخاص في ')+date(s.expires*1000)+'.')
    :t('This private session lasts up to 24 hours.','تستمر الجلسة الخاصة حتى 24 ساعة.')
const money=x=>h`<bdi dir="ltr">AED ${num(x)}</bdi>`
const supplier=(id,c)=>id?.includes('-SAMPLE-')?t('Supplier '+id.slice(-1),'المورد '+id.slice(-1)):c?.supplier_names?.[id]||id
const time=x=>new Date(x).toLocaleTimeString(t('en-GB','ar-AE'),{hour:'2-digit',minute:'2-digit'})
const title=(v)=>Array.isArray(v)?t(v[0],v[1]):v

export const nav=s=>h`<div class="logo"><img src="/static/logo.svg" alt="" width="34" height="34"><b dir="ltr">OriginBridge</b></div>
  <nav aria-label="${t('Workspace','مساحة العمل')}">
    ${cmd('history',h`<span>${t('Shipments','الشحنات')}</span>`,'menu-item','history')}
    <a class="menu-item hub" aria-label="${t('Export operations','عمليات التصدير')}" href="${url(s,'/operations')}">${icon('list',18)}<span>${t('Operations','العمليات')}</span></a>
    <a class="menu-item" aria-label="${t('Trade workspace','مساحة التجارة')}" href="/workspace">${icon('route',18)}<span>${t('Trade workspace','مساحة التجارة')}</span></a>
    <a class="menu-item" aria-label="${t('Shipment desk','مكتب الشحنة')}" href="${url(s)}">${icon('side',18)}<span>${t('Shipment desk','مكتب الشحنة')}</span></a>
    <span class="sep"></span>
    ${cmd('language',t('العربية','English'),'lang','world')}
    ${cmd('new',h`<span>${t('New shipment','شحنة جديدة')}</span>`,'primary create','plus')}
  </nav>`

export const profile=s=>h`<div class="avatar">${icon('wa',28)}</div>
  <div class="identity"><h1 id="agent-name">${t('WhatsApp agent','وكيل واتساب')}</h1>
    <span>${s.paused&&h`${t('Paused','متوقف')} <i>·</i>`}
      ${exercise(s)?h`<strong>${t('Offline exercise','تجربة محلية')}</strong> <i>·</i>
        <a class="text-btn" href="${operations(s,'studio')}">${t('Back to studio','عودة للتجربة')} ${icon('arrow',13)}</a>`:
        s.phone_linked?h`<a class="text-btn" href="${operations(s,'negotiate')}#phone-link">${t('Phone linked','هاتف مرتبط')}</a>
          <i>·</i>${s.external_enabled?t('WhatsApp enabled','واتساب مفعّل'):t('Sending disabled','الإرسال معطل')}`:
        h`${t('Browser demo','تجربة المتصفح')}<i>·</i>${t('No external messages','لا رسائل خارجية')}`}</span></div>
  ${s.active&&cmd(s.paused?'resume':'pause',s.paused?t('Resume','استئناف'):t('Pause','إيقاف'),'quiet pause',s.paused?'play':'pause')}
  ${only('summary','side',t('Shipment details','تفاصيل الشحنة'),'narrow')}
  ${only('menu','dots',t('More options','خيارات إضافية'))}`

export const form=voice=>h`<div id="file-preview" hidden></div>
  <div class="compose-row">
    <input hidden id="upload" type="file" accept=".pdf,.xlsx,.csv,.tsv,.txt,.docx,.json,.png,.jpg,.jpeg${voice?',.webm,.ogg,.m4a,.mp3,.wav,.opus,.aac,.amr':''}">
    ${only('attach','clip',t('Attach a document','إرفاق مستند'))}
    <div class="field">
      <textarea rows="1" dir="auto" maxlength="5000" id="note" autocomplete="off" aria-label="${t('Message OriginBridge','رسالة إلى OriginBridge')}" placeholder="${t('Message OriginBridge…','اكتب إلى OriginBridge…')}"></textarea>
      ${voice&&only('mic','mic',t('Record a voice note','تسجيل رسالة صوتية'))}
    </div>
    <button type="submit" class="send" aria-label="${t('Send','إرسال')}" title="${t('Send','إرسال')}">${icon('send',22)}</button>
  </div>`

function welcome(s){
  return h`<div class="row"><article class="bubble intro">
    <h2>${t('Where are you shipping?','إلى أين ستُصدّر شحنتك؟')}</h2>
    <p>${t('Tell me where the shipment is going, when it must leave and how much extra you can spend. Then attach the cost sheet.','أخبرني بوجهة الشحنة وموعد خروجها والميزانية الإضافية. ثم أرفق جدول التكاليف.')}</p>
    <p>${t('I’ll check the origin rule, compare suppliers and flag anything that could hold up your shipment.','سأراجع قاعدة المنشأ وأقارن الموردين وأنبّهك لما قد يؤخر شحنتك.')}</p>
    ${!exercise(s)&&!s.external_enabled&&h`<p>${t('Use the sample or a redacted copy. This demo processes files on the server.','استخدم المثال أو نسخة منقحة تخلو من البيانات الخاصة. تُعالَج الملفات على الخادم في هذه التجربة.')}</p>`}
    ${exercise(s)&&h`<p>${t('Use fictional figures. You can give the supplier phone to another person after you approve the requests.','استخدم بيانات وهمية. يمكنك إعطاء هاتف المورد لشخص آخر بعد اعتماد طلبات العروض.')}</p>
      <div class="replies">${cmd('prompt',t('Start a negotiation exercise','ابدأ تجربة تفاوض'),'reply','chat',t('Demo negotiation','تجربة التفاوض'))}
        <a class="reply" href="/static/OriginBridge-shipment.xlsx" download>${icon('download',16)}${t('Sample costs','تكاليف تجريبية')}</a></div>`}
    ${s.external_enabled&&h`<p>${t('This chat is connected to your WhatsApp. Only approved suppliers who have opted in can receive a request.','ترتبط هذه المحادثة بهاتفك على واتساب. يقتصر إرسال الطلبات على الموردين المعتمدين المشتركين.')}</p>`}
  </article></div>
  <div class="row"><article class="bubble example">
    <div class="sample-kicker">${icon('bottle',18)}${t('Try a sample conversation','جرّب محادثة تجريبية')}</div>
    <p>${t('“'+s.sample_prompt.en+'”','«'+s.sample_prompt.ar+'»')}</p>
    <div class="replies">
      ${cmd('demo',t('Start this shipment','ابدأ هذه الشحنة'),'reply','play','sample')}
      ${cmd('demo',t('Try named suppliers','جرّب دليل الموردين'),'reply','list','directory')}
      ${cmd('examples',t('Other scenarios','سيناريوهات أخرى'),'reply','branch')}
    </div>
  </article></div>`
}

const decisionNames={
  negotiation:()=>t('Supplier talks','مفاوضات الموردين'),
  negotiation_review:()=>t('Offer comparison','مقارنة العروض'),
  negotiation_activity:()=>t('Negotiation history','سجل التفاوض'),
  mandate_review:()=>t('Mandate review','مراجعة التفويض'),
  rank_candidates:()=>t('Supplier decision','اختيار المورد'),
  recovery_options:()=>t('Options checked','الخيارات التي فُحصت'),
  check_declaration:()=>t('Evidence check','فحص الإثبات'),
  screen_only:()=>t('Existing materials','المواد الحالية'),
  indonesia_check:()=>t('Product rule needed','يلزم تأكيد قاعدة المنتج'),
  review_materials:()=>t('Confirm the evidence','تأكيد الإثبات'),
  review_costs:()=>t('Your approval','موافقتك'),
  prepare_pack:()=>t('Review pack','ملف المراجعة'),
  escalate:()=>t('Human review','مراجعة بشرية'),
  request_correction:()=>t('Correction requested','طُلب تصحيح'),
  receive_documents:()=>t('Shipping records','مستندات الشحن'),
  approval_guard:()=>t('No change','لم يتغير القرار'),
  evidence_hold:()=>t('Offer on hold','العرض معلّق'),
  draft_buyer:()=>t('Buyer message','رسالة المشتري')
}

function quoteCard(q){
  if(!q)return ''
  const simulated=q.source==='sample_pdf'
  return h`<button type="button" data-do="quote" data-value="${q.index}" class="doc-card">
    <span class="file-symbol">${icon('file',22)}</span>
    <span><b>${t('Offer','عرض')} ${q.index+1} · ${supplier(q.supplier_id)}</b>
    <small>${simulated?t('Sample PDF','PDF تجريبي'):q.source==='uploaded_pdf'?t('Uploaded PDF','ملف PDF مرفوع'):t('Provided terms','الشروط الواردة')} · ${t('See evidence','الإثبات')}</small></span>
    ${icon('switch',17)}</button>`
}
const stages=[
  ['Analysed','التحليل',['ANALYSED']],
  ['Outreach','طلب العرض',['AWAITING_OUTREACH_APPROVAL','RFQ_STAGED']],
  ['Supplier offer','عرض المورد',['WAITING_FOR_QUOTES','AWAITING_EVIDENCE','QUOTE_RECEIVED','REVALIDATING']],
  ['Alternative','البديل',['AWAITING_REPLAN_APPROVAL','REPLANNING']],
  ['Final check','الاعتماد',['AWAITING_FINAL_APPROVAL','AWAITING_DOCUMENTS']],
  ['QR sealed','ختم الملف',['PACK_GENERATED']]
]

function stageList(c){
  if(c.review_basis==='current_materials'&&c.state==='PACK_GENERATED')
    return h`<span class="milestones"><span class="visited">${t('Existing materials','المواد الحالية')}</span>
      <span class="visited">${t('Evidence checked','رُوجعت الأدلة')}</span>
      <span class="visited">${t('QR sealed','ختم الملف')}</span></span>`
  if(c.state==='SCREEN_COMPLETE') return h`<span class="milestones"><span class="visited">${t('Analysed','التحليل')}</span>
    <span class="now" aria-current="step">${t('Origin screen passed','اجتاز فحص المنشأ')}</span>
    <span>${t('Check evidence and terms','راجع الأدلة والشروط')}</span></span>`
  const seen=new Set(c.events.map(e=>e.to_state))
  return h`<span class="milestones">${stages.map(([en,ar,steps],idx)=>{
    const now=steps.includes(c.state),visited=steps.some(step=>seen.has(step))
    return h`<span ${now&&h`aria-current="step"`} class="${now?'now':visited?'visited':''}">
      <span>${idx+1}. ${t(en,ar)}</span>
      ${!visited&&c.has_pack&&h`<small>${t('Skipped','لم تُطلب')}</small>`}
    </span>`
  })}</span>`
}

export function progress(s){
  const c=s.case
  if(!c?.original_rescue||c.negotiation)return ''
  return h`<button type="button" data-do="activity" class="rescue-track">
    <span class="rescue-line">${icon('list',16)}<b>${s.paused?t('Paused','متوقف'):title(c.status)}</b>
      ${c.has_pack?h`<span>${t('Version','الإصدار')} ${c.version}</span>`:h`<span>${days(c.remaining)} ${t('left','متبقية')}</span>`}
      <span>${t('Replans','إعادة التخطيط')} <bdi>${c.replan_count}/${c.max_replans}</bdi></span>${icon('switch',14)}</span>
    ${stageList(c)}
  </button>`
}

function logRow(e){
  return h`<li><b><bdi>#${e.seq}</bdi> · <bdi>${eventActor(e)}</bdi> · <time datetime="${e.created_at}">${time(e.created_at)}</time></b>
    ${eventBody(e)}
    <code dir="ltr">${e.event_type} · ${e.from_state} → ${e.to_state}</code>
    </li>`
}

function packCard(c,m){
  if(!c)return ''
  const base='/api/cases/'+c.case_id
  const suffix='?seal='+encodeURIComponent(m.pack)
  return h`<div class="doc-grid">
    <a class="doc-card" href="${base+'/pdf'+suffix}" download>
    <span class="file-symbol green">${icon('file',22)}</span><span><b>OriginBridge · v${m.version}.pdf</b>
    <small>${t('Bilingual review pack','ملف مراجعة ثنائي اللغة')}</small></span>${icon('download',18)}</a>
    <div class="replies">
      <a class="reply" href="${'/verify/'+c.case_id+suffix}" target="_blank" rel="noopener">${icon('certificate',17)}${t('Check QR seal','تحقق من الختم')}</a>
      <a class="reply" href="${base+'/reviewer/chamber'+suffix}" target="_blank" rel="noopener">${icon('book',17)}${t('Chamber view','نسخة الغرفة')}</a>
      <a class="reply" href="${base+'/bundle'+suffix}" download>${icon('download',17)}${t('Full ZIP','الملف الكامل')}</a>
    </div></div>`
}
function bubble(m,s) {
  const mine=m.role==='exporter'
  const gate=m.gate?.action && !['check','source','materials_check'].includes(m.gate.type)
  const active=gate&&s.gate?.action===m.gate.action&&!s.paused&&s.messages.findLast(x=>x.gate?.action===m.gate.action)?.id===m.id
  const label=decisionNames[m.tool]?.()
  const quote=m.quote!=null
  const phrase=m.voice||(mine&&!m.decision)?m.en:name(m)
  return h`<div class="row ${mine?'mine':''}" data-turn="${m.id}">
    <article class="bubble ${gate?'decision':''} ${m.role==='evidence'?'incoming':''}">
      ${label&&h`<strong class="kicker">${icon(m.tool==='request_correction'?'warn':m.pack?'certificate':gate?'lock':'info',15)}${label}</strong>`}
      ${m.voice&&h`<span class="kicker">${icon('mic',15)}${t('Voice transcript','تفريغ المقطع الصوتي')}</span>`}
      ${m.file&&h`<div class="attached">${icon('file',17)}<bdi>${m.file}</bdi></div>`}
      ${phrase&&h`<p dir="${rtl()&&!mine&&!m.voice&&/[\u0600-\u06ff]/.test(phrase)?'rtl':'auto'}">${messageText(phrase)}</p>`}
      ${quote&&quoteCard(s.case?.quotes[m.quote])}
      ${m.pack&&packCard(s.case,m)}
      ${m.forward&&h`<div class="forward"><p dir="auto">${messageText(name(m.forward))}</p>${cmd('copy',t('Copy draft','نسخ المسودة'),'text-btn','docs',m.id)}</div>`}
      ${(m.sources?.length>0||(!mine&&m.tariff))&&h`<div class="evidence-links">
        ${m.sources?.length>0&&cmd('sources',t('See sources','عرض المصادر'),'text-btn','book',m.id)}
        ${!mine&&tariffLink(m.tariff)}</div>`}
      <footer>${m.router&&h`<small>${m.router} · ${t('Read only','للقراءة')}</small>`}
        ${m.rfq&&cmd('draft',t('Read request','قراءة الطلب'),'text-btn','file',m.id)}
        <time datetime="${new Date(m.at).toISOString()}">${time(m.at)}</time>
        ${mine&&icon('check',14)}</footer>
      ${active?h`<div class="gate-row">${cmd('approve',rtl()?m.gate.title_ar:m.gate.title,'primary','check',m.gate.action,
          s.mode!=='founder'?'':['request','pivot'].includes(m.gate.type)?'btn-case-approve-outreach':m.gate.type==='seal'?'btn-case-approve-pack':'')}
          <code dir="auto" title="${t('Or type this code','أو اكتب هذا الرمز')}">${rtl()?m.gate.command_ar:m.gate.command}</code></div>`:
         gate&&h`<div class="old">${icon('lock',14)}${t('Closed decision','قرار مغلق')} · ${m.gate.code}</div>`}
      ${m.invoice_review===true&&s.case&&h`<a class="text-btn" href="${operations(s,'margin')+'#invoice-basis'}">${t('Reconcile invoice to FOB','طابق الفاتورة مع قيمة فوب')} ${icon('arrow',15)}</a>`}
      ${m.tool==='check_documents'&&h`<a class="text-btn" href="${url(s)}">${t('Open shipment desk','افتح مكتب الشحنة')} ${icon('arrow',15)}</a>`}
      ${m.tool==='passport'&&m.passport_id&&h`<a class="text-btn" href="${operations(s,'products')+'&product='+encodeURIComponent(m.passport_id)+(m.held_lot?'&held='+encodeURIComponent(m.held_lot):'')+'#new-shipment'}">${m.held_lot?t('Confirm shipment facts','تأكيد بيانات الشحنة'):t('Start with fresh facts','ابدأ ببيانات الشحنة الجديدة')} ${icon('arrow',15)}</a>`}
      ${['review_handoff','review_status','review'].includes(m.tool)&&s.case&&h`<a class="text-btn" href="${operations(s,'review')}">${t('Check review requests','فحص طلبات المراجعة')} ${icon('arrow',15)}</a>`}
      ${['outcome_summary','outcome_alert','collect_actuals'].includes(m.tool)&&s.case&&h`<a class="text-btn" href="${operations(s,'outcomes')}">${t('Check outcome evidence','راجع أدلة النتائج')} ${icon('arrow',15)}</a>`}
      ${['alerts','product_alert','renewal'].includes(m.tool)&&m.passport_id&&h`<a class="text-btn" href="${operations(s,'products')+'&product='+encodeURIComponent(m.passport_id)+((m.alert_id||m.source)?'&alert='+encodeURIComponent(m.alert_id||m.source)+'#alert':'#passport')}">${m.tool==='renewal'?t('Review renewal request','راجع طلب التجديد'):t('Inspect passport','فحص الجواز')} ${icon('arrow',15)}</a>`}
      ${m.tool==='commercial_advice'&&m.investment_review===true&&h`<a class="text-btn" href="${operations(s,'invest')}">${t('Make or source','التصنيع أو الشراء')} ${icon('arrow',15)}</a>`}
      ${m.tool==='start_negotiation'&&exercise(s)&&h`<a class="text-btn" href="/static/OriginBridge-shipment.xlsx" download>${icon('download',15)}${t('Sample cost sheet','جدول التكلفة التجريبي')}</a>`}
      ${m.tool==='check_declaration'&&s.case?.negotiation?.status==='selected'&&h`<a class="text-btn" href="${operations(s,'negotiate')}">${t('Inspect supplier sources','افحص مستندات المورد')} ${icon('arrow',15)}</a>`}
    </article></div>`
}

function sampleReplies(s){
 if(!s.sample_choices?.length||s.paused||s.pending)return ''
 return h`<div class="row"><section class="bubble example" data-original>
   <strong class="sample-kicker">${icon('file',16)}${t('Original rescue · choose the reply','الإنقاذ الأصلي · اختر الرد')}</strong>
   <p>${t('Simulated documents only. Sending your own PDF stops the sample replies.',
      'وثائق تجريبية فقط. تتوقف الردود التجريبية عند إرسال ملفك الخاص.')}</p>
   <div class="replies">
     ${s.sample_choices.map(r=>cmd('fixture',name(r),'reply',r.button==='btn-sim-nudge'?'clock':'file',r.action,r.button))}
     ${cmd('fixture-pdf',t('Use your own PDF','استخدم ملفك'),'reply','clip')}
     <input id="inp-supplier-pdf" type="file" accept=".pdf,application/pdf" hidden>
   </div>
 </section></div>`
}

function researchChange(s){
  const update=s.case?.research_change
  if(!update||s.paused||s.messages.some(m=>m.research?.change===update.id&&m.research?.line===update.line))return ''
  return h`<div class="supplier-change" role="status">
    <span>${icon('search',16)} ${t('Supplier update','تحديث المورّدين')} · <bdi>${update.checked}</bdi></span>
    <div>${name(update)}</div>
    ${update.candidate&&cmd('prompt',t('Show in chat','اعرض في المحادثة'),'text-btn','search',t('Supplier updates','تحديثات الموردين'))}
    <a class="text-btn" href="${url(s,'/suppliers')}#supplier-update">${t('Review current evidence','راجع الأدلة الحالية')} ${icon('arrow',15)}</a>
  </div>`
}

export function stream(s) {
  const c=s.case
  return h`<div id="turns">
    <div class="date-line"><span>${c?h`<bdi>${short(s.active)}</bdi> · ${c.sample?t('Sample shipment','شحنة تجريبية'):t('Your inputs','بياناتك')}`:t('Today','اليوم')}</span></div>
    ${s.messages.length?s.messages.map(m=>bubble(m,s)):welcome(s)}
    ${researchChange(s)}
    ${sampleReplies(s)}
    ${s.pending&&!s.paused&&h`<div class="row waiting"><span><i></i><i></i><i></i></span>${t('Agent active','الوكيل يعمل')}</div>`}
    ${follow(s)}
  </div>`
}
function follow(s){
  const c=s.case
  if(!c||s.paused||s.pending)return ''
  const status=cmd('prompt',t('Current decision','القرار الحالي'),'chip','reload',t('Status','حالة'))
  const g=s.gate
  const ask=(en,ar)=>cmd('prompt',t(en,ar),'chip','',t(en,ar))
  let options=[]
  if(c.recheck_rules)return h`<div class="hints">${ask('Recheck rules','راجع القواعد')}${status}</div>`
  if(c.has_pack)return h`<div class="hints">${cmd('review',t('Reviewer copies','نسخ المراجعين'),'chip','book')}${cmd('new',t('New shipment','شحنة جديدة'),'chip','plus')}</div>`
  const turn=s.messages.at(-1)
  if(turn?.tool==='supplier_research'&&turn.research?.ids?.length&&!turn.reply_check){
    const q=turn.research
    options=[ask('Vet 1','افحص ١'),ask('Draft 1','مسودة ١')]
    if(q.more)options.push(ask('More suppliers','المزيد من الموردين'))
    if(q.part!=null)options.push(ask('All parts','كل المكونات'))
    if(g)options.push(status)
    return h`<div class="hints">${options}</div>`
  }
  if(inTalks(c))options=[
    h`<a href="${operations(s,'negotiate')}" class="chip">${icon('wa',16)}${c.negotiation.local&&c.negotiation.status==='active'
      ?t('Open supplier phones','افتح هواتف الموردين'):t('Supplier talks','مفاوضات الموردين')}</a>`,
    c.negotiation.recheck?ask('Reassess offers','أعد تقييم العروض'):ask('Review mandate','اعرض التفويض'),
    c.negotiation.channel==='draft'?ask('Supplier drafts','مسودات الموردين'):ask('Compare offers','قارن العروض')]
  else if(c.state==='SCREEN_COMPLETE')options=[
    h`<a class="chip" href="${url(s)}">${t('Shipment desk','مكتب الشحنة')}</a>`,
    h`<a class="chip" href="${operations(s,'margin')}">${t('Buyer terms','شروط المشتري')}</a>`,
    h`<a class="chip" href="${operations(s,'markets')}">${t('Check tariff','راجع التعرفة')}</a>`]
  else if(c.state==='ESCALATED')options=[ask('What needs to change?','ما الذي يجب تغييره؟'),cmd('edit',t('Change deadline','عدّل الموعد'),'chip','clock')]
  else if(c.state==='WAITING_FOR_QUOTES'||c.state==='AWAITING_EVIDENCE')options=[!s.sample_choices?.length&&cmd('attach',t('Attach quote','أرفق العرض'),'chip','clip'),ask('What evidence is missing?','ما الإثبات الناقص؟')]
  else if(c.state==='AWAITING_DOCUMENTS')options=[cmd('attach',t('Attach workbook','إرفاق الجدول'),'chip','clip'),ask('Which documents are missing?','ما المستندات الناقصة؟')]
  else if(c.state==='AWAITING_FINAL_APPROVAL')options=[ask('Who pays for the switch?','من يدفع التكلفة؟'),cmd('prompt',t('Draft buyer message','مسودة للمشتري'),'chip','edit',t('Buyer draft','مسودة للمشتري'))]
  else options=[ask('Why this supplier?','لماذا هذا المورد؟'),ask('What if we had 9 days?','ماذا لو كان لدينا 9 أيام؟')]
  if(c.research&&!inTalks(c))options.push(ask('Find suppliers','ابحث عن موردين'))
  if(!(g&&s.messages.at(-1)?.gate?.action===g.action)&&(c.state.startsWith('AWAITING_')||c.state==='SCREEN_COMPLETE'))options.unshift(status)
  if(['check','source','materials_check','materials_seal'].includes(g?.type)){
    const label=g.type==='materials_seal'?t('Edit reference','عدّل المرجع'):
      g.type==='check'?t('Review declaration','راجع الإقرار'):t('Add reference','أضف المرجع')
    options.unshift(cmd('cite',label,'chip','edit',g.action))
  }
  return h`<div class="hints">${options}</div>`
}

const kv=(label,value)=>h`<div class="kv"><span>${label}</span><strong>${value}</strong></div>`
function route(c,s){
  const sample=!c||c.sample
  const dest=sample?t('Mumbai','مومباي'):c.corridor==='UAE-IN'?t('India','الهند'):c.corridor==='UAE-AU'?t('Australia','أستراليا'):c.corridor.replace('UAE-','')
  return h`<div class="voyage">
    <div class="tag">${icon('ship',15)}${sample?t('Sample shipment','شحنة تجريبية'):t('Shipment','الشحنة')}</div>
    <h2 id="summary-heading">${sample?t('Dubai','دبي'):t('UAE','الإمارات')} ${icon('arrow',24)} <bdi>${dest}</bdi></h2>
    <p>${sample?t('Botanical serum · 50 ml','سيروم نباتي · 50 مل'):c.product}</p>
  </div>`
}
function stats(c){
  const labels=t('Time left','الوقت المتبقي')
  if(!c)return h`<div class="stats">${kv(t('Shipping deadline','موعد الشحن'),days(12))}
    ${kv(t('Export value','قيمة التصدير'),money(650000))}
    ${kv(t('Item to review','المكوّن للمراجعة'),t('Packaging','العبوات'))}</div>`
  return h`<div class="stats">
    ${kv(labels,days(c.remaining))}
    ${kv(t('Inputs due','موعد وصول المواد'),date(c.deliver_by))}
    ${c.post_delivery_days>0&&kv(t('Production reserve','مهلة التصنيع'),days(c.post_delivery_days))}
    ${inTalks(c)||c.negotiation?.status==='sealed'?h`
      ${c.negotiation.suppliers?.length>0&&kv(c.negotiation.selection_held?t('On hold','معلّق'):t('For review','للمراجعة'),c.negotiation.suppliers.join(' + '))}
      ${kv(t('Extra cost limit','سقف التكلفة'),money(c.negotiation.max_extra_aed))}
      ${kv(t('Supplier replies','ردود الموردين'),c.negotiation.responses)}
    `:h`
      ${c.selected_supplier_id&&kv(c.deal?t('Reviewed supplier','المورد المراجَع'):t('Current option','الخيار الحالي'),supplier(c.selected_supplier_id,c))}
      ${c.max_extra_aed!=null&&kv(t('Extra cost limit','سقف التكلفة'),money(c.max_extra_aed))}
      ${kv(t('Offers read','العروض المقروءة'),c.quotes.length)}
    `}
  </div>`
}
const meter=c=>h`<div class="meter">
  <div>${t('Origin screen','فحص المنشأ')}<span>${t('Required','المطلوب')} ${num(c.target)}%</span></div>
  <div class="track"><div style="width:${Math.min(100,Math.max(0,c.current))}%"></div><i style="inset-inline-start:${Math.min(100,Math.max(0,c.target))}%"></i></div>
  <div><strong>${num(c.current)}%</strong><span>${t('Current content','المحتوى الحالي')}</span></div>
</div>`
function summaryAction(key,head,desc,glyph){
  return cmd(key,h`<span><b>${head}</b><small>${desc}</small></span>${icon('switch',16)}`,'side-action',glyph)
}
function scenarioActions(){
  return h`<div class="summary-section">
    <h3>${t('Start with your own costs','ابدأ بتكاليفك')}</h3>
    <p>${t('Use a redacted document or paste your figures into the conversation.','أرسل ملفاً منقحاً أو الصق الأرقام في المحادثة.')}</p>
    <a class="file-link" href="/static/OriginBridge-planning.xlsx" download>${icon('download',17)}${t('Get the example workbook','تنزيل نموذج التكلفة')}</a>
  </div>
  <div class="summary-section discover-links">
    <h3>${t('Explore trade options','استكشف خيارات التجارة')}</h3>
    <a class="file-link" href="/markets">${icon('world',17)}${t('20 corridors · 6 on watch','20 مساراً · 6 قيد المراجعة')}</a>
    <a class="file-link" href="/markets#suppliers">${icon('list',17)}${t('Find suppliers by component','ابحث عن مورّدين حسب المكوّن')}</a>
  </div>`
}
function slate(s,c){
  return h`<div class="summary-section state-section">
    <h3><i class="dot ${s.paused?'stopped':''}"></i>${s.paused?t('Paused','متوقف'):title(c.status)}</h3>
    ${c.negotiation?.pending_suppliers?.length&&h`<p dir="auto">${messageText(name(c.negotiation.headline))}</p>`}
    ${c.recheck_rules?h`<p>${t('Earlier terms are on hold. Recheck this shipment before any new request.','الشروط السابقة معلّقة. راجع الشحنة قبل أي طلب جديد.')}</p>`:c.negotiation?.selection_held?'':c.deal?h`<div class="financial">${kv(t('Conditional duty difference','فرق الرسم المشروط'),money(c.deal.buyer_gross_aed))}
      ${kv(t('Your cost change','تغيّر تكلفتك'),money(c.deal.switch_cost_aed))}
      ${kv(t('Combined benefit','المنفعة المشتركة'),money(c.deal.combined_net_aed))}</div>
      <small data-duty-basis>${basisTitle(c.comparison_basis)}</small>`:
       c.target!=null&&c.current!=null?meter(c):h`<p>${t('Check evidence at the shipment desk.','راجع الأدلة في مكتب الشحنة.')}</p>`}
  </div>
  <div class="actions-list">
  ${c.has_pack&&summaryAction('review',t('Reviewer copies','نسخ المراجعين'),t('Chamber and origin views','الغرفة والمنشأ'),'book')}
  ${summaryAction('activity',t('Agent activity','نشاط الوكيل'),t('See decisions and evidence','القرارات والأدلة'),'list')}
  ${!c.recheck_rules&&(c.negotiation||c.state==='AWAITING_OUTREACH_APPROVAL')&&h`<a class="side-action" href="${operations(s,'negotiate')}">${icon('wa',17)}<span><b>${t('Supplier talks','مفاوضات الموردين')}</b>
    <small>${t('Review limits, offers and sources','راجع الحدود والعروض والمستندات')}</small></span>${icon('switch',16)}</a>`}
  ${c.research&&h`<a class="side-action" href="/suppliers?lang=${rtl()?'ar':'en'}&case=${encodeURIComponent(s.active)}">${icon('search',17)}<span>
     <b>${t('Supplier research','فحص المورّدين')}</b><small>${t('Review matches and evidence','راجع النتائج والأدلة')}</small></span>${icon('switch',16)}</a>`}
  ${c.candidates.length>0&&summaryAction('compare',t('Compare suppliers','مقارنة الموردين'),t('Estimates and offers','التقديرات والعروض'),'branch')}
  ${!c.recheck_rules&&!c.has_pack&&summaryAction('edit',t('Change timing','تعديل المهلة'),t('Deadline and production days','الموعد وأيام الإنتاج'),'clock')}
  </div>`
}
export function summary(s){
  const c=s.case
  return h`${!c&&s.collecting?h`<div class="voyage"><div class="tag">${icon('ship',16)}${t('Your shipment','شحنتك')}</div>
      <h2 id="summary-heading">${t('Gathering details','جمع التفاصيل')}</h2><p>${t('Waiting for your inputs','بانتظار بياناتك')}</p></div>`:
    h`${route(c,s)}${stats(c)}`}
    ${c?slate(s,c):scenarioActions()}
    <div class="info-line">${icon('lock',16)}<span>${retention(s)} ${cmd('about',t('How it works','كيف يعمل'),'text-btn')}</span></div>`
}
const option=(en,ar,value,desc,arabic)=>cmd('demo',h`<span><b>${t(en,ar)}</b><small>${t(desc,arabic)}</small></span>${icon('switch',16)}`,'choice','',value)
const downloads=(c)=>h`<p>${t('Separate review views. Nothing has been submitted.','نسخ مراجعة منفصلة. لم يتم تقديم أي طلب.')}</p>
  <div class="export-list">
   ${[...c.reviewer_scopes,'pdf','bundle'].map(k=>h`<a href="/api/cases/${c.case_id}/${['pdf','bundle'].includes(k)?k:'reviewer/'+k}?seal=${c.seal_hash}" target="_blank" rel="noopener">
    ${icon(k==='bundle'?'download':'file',19)}${({chamber:t('Chamber reviewer','مراجع الغرفة'),origin:t('Origin reviewer','مراجع المنشأ'),pdf:t('Review PDF','ملف المراجعة PDF'),bundle:t('Complete ZIP','ملف ZIP الكامل')})[k]}${icon('external',16)}</a>`)}
  </div>
  <p>${t('Attach a reviewer request in this chat to review the requested changes.','أرفق طلب المراجعة في المحادثة لمراجعة التغييرات المطلوبة.')}</p>
  <a class="text-btn" href="${url({active:c.case_id})}">${t('Handle a reviewer return at the desk','معالجة ملاحظات المراجع في المكتب')} ${icon('arrow',16)}</a>`
const navCmd=(action,title,glyph)=>cmd(action,title,'option',glyph)
const example=(label,glyph,body)=>cmd('prefill',label,'option',glyph,body)
const handsetLink=s=>s.capabilities.test_handsets&&location.hostname==='127.0.0.1'
  &&Number.isInteger(s.capabilities.handset_port)&&s.capabilities.handset_port>=1024&&s.capabilities.handset_port<=65535
  &&h`<a class="option" href="http://127.0.0.1:${s.capabilities.handset_port}/" target="_blank" rel="noopener">${icon('wa',18)}${t('Two-way test · play the supplier','اختبار ثنائي · جرّب دور المورد')} ${icon('external',15)}</a>`
export function dialogContent(act,s,id){
  const c=s.case, m=s.messages.find(v=>v.id===Number(id))
  switch(act){
    case 'menu':return [t('Conversation','المحادثة'),h`<div class="menu-grid">
        ${navCmd('examples',t('Try a scenario','جرّب سيناريو'),'play')}
        ${handsetLink(s)}
        ${exercise(s)&&h`<a class="option" href="${operations(s,'studio')}">${icon('play',17)}${t('Back to live exercise','عودة للتجربة التفاعلية')}</a>`}
        ${c&&navCmd(s.paused?'resume':'pause',s.paused?t('Resume agent','استئناف الوكيل'):t('Pause agent','إيقاف الوكيل'),s.paused?'play':'pause')}
        ${c&&navCmd('activity',t('Agent activity','نشاط الوكيل'),'list')}
        ${navCmd('about',t('How it works','كيف يعمل'),'info')}
        <a class="option" href="${operations(s,'negotiate')}">${icon('chat',17)}${t('Supplier talks','مفاوضات الموردين')}</a>
        <a class="option" href="${operations(s,'margin')}">${icon('calc',17)}${t('Buyer terms','شروط المشتري')}</a>
        <a class="option" href="${url(s)}">${ic('docs')}${t('Open the shipment desk','افتح مكتب الشحن')}</a>
        <a class="option" href="${url(s,'/operations')}">${icon('list',17)}${t('Export operations','عمليات التصدير')}</a>
        <a class="option" href="/workspace">${icon('route',17)}${t('Trade workspace','مساحة التجارة')}</a>
        <a class="option" href="/markets">${icon('world',17)}${t('Markets','الأسواق')}</a>
        <a class="option" href="/markets#suppliers">${icon('list',17)}${t('Supplier directory','دليل الموردين')}</a>
        ${cmd('prompt',t('Compare 20 markets','قارن 20 سوقاً'),'option','world',t('Markets','الأسواق'))}
        <a class="option" href="/reviewer" target="_blank" rel="noopener">${ic('book')}${t('Open a reviewer file','فتح ملف مراجع')}</a>
        ${c&&navCmd('delete',t('Delete shipment','حذف الشحنة'),'trash')}
      </div>
      <h3>${t('Try a message','جرّب رسالة')}</h3>
      <p>${t('Choose a draft and edit it before sending. For a payment, attach the receipt and keep the caption.',
        'اختر مسودة وعدّلها قبل الإرسال. للدفعات أرفق الإيصال واحتفظ بعنوان الرسالة.')}</p>
      <div class="menu-grid">
        ${example(t('Save a passport','احفظ جوازاً'),'book',t('Save passport SKU-01','احفظ جواز SKU-01'))}
        ${example(t('Reuse a passport','استخدم جوازاً'),'reload',t('Use passport SKU-01 12 days','استخدم جواز SKU-01 12 يوم'))}
        ${example(t('How much did we actually save?','كم وفرنا فعلياً؟'),'calc',t('How much did we actually save?','كم وفرنا فعلياً؟'))}
        ${example(t('Outcome payment','إيصال الرسم'),'clip',t('Outcome payment','النتيجة إيصال الرسم'))}
        ${example(t('Shared demand','الطلب المشترك'),'world',t('Shared demand','الطلب المشترك'))}
        ${example(t('Compare sourcing costs','قارن تكلفة التوريد'),'branch',t('What is my maximum supplier premium?','كم يمكنني أن أدفع للمورد؟'))}
      </div>`]
    case 'examples':return [t('Try a shipment','جرّب شحنة'),h`<p>${t('Each scenario starts a separate simulation. The agent checks real files against the selected constraints.','كل سيناريو يبدأ محاكاة مستقلة. يفحص الوكيل الملفات حسب المهلة المحددة.')}</p>
      ${handsetLink(s)}
      ${option('Named supplier leads','دليل الموردين','directory','Compare original estimates and forward a real quote yourself.','قارن التقديرات وأرسل عرض السعر بنفسك.')}
      ${!s.phone_linked&&option('Original rescue · 12 days','الإنقاذ الأصلي · 12 يوماً','founder','Choose the replies, request a declaration or simulate a 48-hour reminder.','اختر الردود أو اطلب إقراراً أو جرّب تذكيراً بعد 48 ساعة.')}
      ${option('Dubai to Mumbai · 12 days','دبي إلى مومباي · 12 يوماً','sample','Start before the shipping documents arrive.','ابدأ قبل وصول المستندات.')}
      ${option('Tight deadline · 9 days','موعد قريب · 9 أيام','fast','Which supplier can still make it?','من يستطيع التسليم في الوقت المتبقي؟')}
      ${option('No options · 5 days','لا بدائل · 5 أيام','short','Test when to stop and ask the buyer.','متى نتوقف ونتواصل مع المشتري؟')}
      ${option('Slow reply · 12 days','تأخر الرد · 12 يوماً','quiet','Watch a simulated follow-up on an accelerated clock.','شاهد متابعة تجريبية بوقت مسرّع.')}
      ${option('Forward a quote yourself','أرسل العرض بنفسك','manual','Use your own redacted PDF or text. No automatic supplier replies.','استخدم ملف PDF منقحاً أو نصاً بلا ردود تلقائية.')}
      `]
    case 'summary':return [t('Shipment details','تفاصيل الشحنة'),summary(s)]
    case 'history':return [t('Your shipments','شحناتك'),h`<p>${retention(s)}</p>
       ${s.cases.map(item=>cmd('focus',h`<span><bdi>OB · ${short(item.case_id)}</bdi>
       <small>${date(item.updated_at,true)} · ${item.case_id===s.active?t('Current','الحالية'):t('Open','افتح')}</small></span>${icon('switch',17)}`,'choice','',item.case_id))}
       ${!s.cases.length&&h`<p>${t('No shipments yet.','لا توجد شحنات بعد.')}</p>`}
       ${cmd('new',t('New shipment','شحنة جديدة'),'primary','plus')}`]
    case 'about':return [t('How it works','كيف يعمل'),h`<div class="prose">
      <p>${s.external_enabled?t('Your private journal and linked WhatsApp share one conversation. Send UNLINK from the phone to disconnect, or STOP to opt out.',
        'يشترك السجل الخاص وهاتف واتساب المرتبط في محادثة واحدة. أرسل UNLINK من الهاتف لفصل الربط أو STOP لإلغاء الاشتراك.'):
        t('No external messages leave this conversation. Use fictional suppliers in the exercise.','لا تخرج رسائل خارجية من هذه المحادثة. استخدم الموردين الوهميين في التجربة.')}</p>
      <p>${t('Sample suppliers generate test PDFs. The agent reads each offer, rechecks costs and dates and can ask for a correction. A new recipient and the final review always need your approval.','ينشئ الموردون التجريبيون عروض PDF. يقرأ الوكيل كل عرض ويتحقق من التكلفة والمدة وقد يطلب تصحيحاً. يلزم اعتمادك لكل مورد جديد وللملف النهائي.')}</p>
      <p>${t('Use redacted files up to 4 MB. For a new shipment send a costing workbook, CSV or text PDF. For a quote, send a PDF up to 2 MB after approving the request.','استخدم ملفات منقحة حتى 4 ميغابايت. أرسل ملف التكلفة أو CSV أو PDF نصياً للشحنة، وعرض PDF حتى 2 ميغابايت بعد اعتماد الطلب.')}</p>
      <p>${s.capabilities.model?t('Qwen3 runs locally to interpret unfamiliar questions. Only the case engine can calculate or change a decision.','يعمل Qwen3 محلياً لفهم الأسئلة. محرك الشحنة وحده ينفذ الحسابات والقرارات.'):t('Questions use a local bilingual classifier.','تُحلل الأسئلة محلياً بالعربية والإنجليزية.')}</p>
      ${s.capabilities.voice&&h`<p>${t('Voice notes up to 45 seconds are transcribed locally. Use text or buttons for approvals.','يُفرّغ الصوت محلياً حتى 45 ثانية. استخدم الكتابة أو الأزرار للاعتماد.')}</p>`}
      <p>${t('For planning only. A broker must confirm the classification and evidence.','للتخطيط فقط. يجب تأكيد التصنيف والأدلة مع وسيط جمركي.')}</p></div>`]
    case 'activity':return [t('Agent activity','نشاط الوكيل'),h`<p>${t('These entries come from the shipment record.','هذه البيانات من سجل الشحنة.')}</p>
      ${c.original_rescue&&!c.negotiation&&stageList(c)}
      ${delivery(c)}
      <ol class="trace">${c.events.map(logRow)}</ol>
      ${c.quotes.map(quoteCard)}`]
    case 'compare':return [t('Supplier comparison','مقارنة الموردين'),h`<p>${t('The agent compares extra cost within your remaining days.','يقارن الوكيل الزيادة في التكلفة ضمن المهلة المتاحة.')}
      ${c.sourcing_mode==='exercise'?t('These suppliers are fictional.','الموردون في التجربة افتراضيون.'):t('Directory entries are leads. Confirm their terms independently.','الأسماء في الدليل جهات محتملة. تحقق من شروطها مباشرة.')}</p>
      ${c.candidates.map(row=>{
        const q=c.quotes.findLast(x=>x.supplier_id===row.supplier_id)
        const actual=row.basis==='quote'
        const unclear=q?.issues.length>0
        return h`<section class="vendor ${row.supplier_id===c.selected_supplier_id?'chosen':''}">
          <h3>${supplier(row.supplier_id,c)} ${row.supplier_id===c.selected_supplier_id&&ic('check')}</h3>
          ${kv(actual?t('Quoted cost change','تغيّر التكلفة في العرض'):t('Estimated extra','الزيادة المقدرة'),unclear||row.estimated_extra_aed==null?'—':money(row.estimated_extra_aed))}
          ${kv(actual?t('Quoted delivery','مدة التسليم في العرض'):t('Estimated delivery','موعد التسليم المقدر'),unclear||!row.lead_days?'—':days(row.lead_days))}
          ${!row.eligible&&h`<p>${t(row.exclusions.join(' · '),'خارج القيود الحالية أو يتطلب مراجعة الأدلة')}</p>`}
          ${q&&quoteCard(q)}
        </section>`
      })}`]
    case 'draft':return [t('Request for quotation','طلب عرض سعر'),h`<p class="letter" dir="auto">${name(m.rfq)}</p>
       <p class="muted">${t('This is the draft associated with that decision.','هذه المسودة المرتبطة بذلك القرار.')}</p>`]
    case 'review':return [t('Review copies','نسخ المراجعين'),downloads(c)]
    case 'quote':{
      const q=c.quotes[Number(id)]
      return [supplier(q.supplier_id),h`<p class="muted">${q.filename}</p>
        ${kv(t('Total','الإجمالي'),q.quoted_price_aed?money(q.quoted_price_aed):'—')}
        ${kv(t('Delivery','التسليم'),days(q.lead_time_days))}
        ${kv(t('Offer valid through','صلاحية العرض'),q.quote_valid_until||'—')}
        ${kv(t('Declaration expiry','انتهاء الإقرار'),q.origin_declaration_valid_until||'—')}
        <p dir="auto">${q.outcome_note}</p>
        <h3>${t('Source text','نص المصدر')}</h3>
        <div class="snippets">${q.evidence_spans.map(i=>h`<p dir="auto">${i.text}</p>`)}</div>
        <code class="hash" dir="ltr">SHA-256 · ${q.sha256}</code>
        ${q.source==='sample_pdf'&&h`<a class="primary" href="/api/cases/${c.case_id}/input/${q.index}" target="_blank" rel="noopener">${icon('download',17)}${t('Sample quote PDF','عرض PDF تجريبي')}</a>`}`]
    }
    case 'cite':{
      const g=s.gate
      if(!g||g.action!==id||!['source','check','materials_check','materials_seal'].includes(g.type))return
      const supplier=g.type==='check', response=g.type==='source'
      const check=supplier?
        t('I checked the signed declaration, full quantity and approved specification.','تحققت من الإقرار الموقّع والكمية الكاملة والمواصفات المعتمدة.'):
        response?t('I verified this source for the requested correction.','تحققت من هذا المصدر للتصحيح المطلوب.'):
        t('I checked the original bill, production records and material declarations.','راجعت أصل قائمة المواد وسجلات التصنيع وإقرارات المواد.')
      const label=supplier?t('Supplier declaration','إقرار المورد'):response?t('Requested evidence','الإثبات المطلوب'):t('Materials evidence','أدلة المواد')
      return [label,h`<p>${t('This sends a reference in the current chat. You will review it before sealing.',
        'سيرسل المرجع في هذه المحادثة. ستراجعه قبل الختم.')}</p>
        <form id="chat-cite" data-gate="${g.action}" autocomplete="off">
          <label for="cite-ref">${t('Document reference','مرجع المستند')}</label>
          <input type="text" dir="auto" id="cite-ref" name="reference" minlength="${supplier?3:2}" maxlength="${supplier?140:response?100:120}" value="${g.materials?.reference||''}" required>
          ${supplier?h`<label for="cite-slot">${t('Declaration valid until','الإقرار ساري حتى')}</label>
            <input id="cite-slot" name="slot" type="date" dir="ltr" required>`:
            h`<label for="cite-slot">${t('Page','الصفحة')}</label>
            <input id="cite-slot" name="slot" inputmode="numeric" dir="ltr" pattern="[0-9٠-٩۰-۹]{1,4}" maxlength="4" value="${g.materials?.page||''}" required>`}
          <label class="cite-check"><input type="checkbox" required>${check}</label>
          <button class="primary" type="submit">${t('Send reference','إرسال المرجع')}</button>
        </form>`]
    }
    case 'sources':return [t('Source references','المراجع'),h`<div class="prose">${(m?.sources||c.sources).map(x=>h`<p>${sourceLink(x.url,x.label||x.title||x.kind)}</p>`)}</div>`]
    case 'edit':return [t('Change timing','تعديل المهلة'),h`<p>${t('I’ll recheck the active offer. An earlier credit expiry or shipping date still applies.','سأراجع العرض الحالي. يبقى أقرب تاريخ للشحن أو انتهاء الاعتماد سارياً.')}</p>
      <form id="edit-timing"><label for="constraint">${t('Change','تعديل')}</label>
       <select id="constraint"><option value="days">${t('Deadline from today','المهلة من اليوم')}</option>
       <option value="reserve">${t('Production after delivery','الإنتاج بعد التسليم')}</option></select>
       <label for="amount">${t('Calendar days','الأيام التقويمية')}</label>
       <input id="amount" required inputmode="numeric" type="number" min="1" max="180" step="1" value="${Math.max(1,c.remaining+c.post_delivery_days)}">
       <button class="primary" type="submit">${t('Recheck shipment','مراجعة الشحنة')}</button></form>`]
    case 'delete':return [t('Delete this shipment?','حذف هذه الشحنة؟'),h`<p>${t('This removes the conversation, documents, decisions and private review copies for','سيحذف هذا المحادثة والمستندات والقرارات ونسخ المراجعة للشحنة')} ${short(s.active)}.</p>
     <div class="buttons">${cmd('close',t('Cancel','إلغاء'),'quiet')}${cmd('remove',t('Delete shipment','حذف الشحنة'),'danger','trash',s.active)}</div>`]
    default:return null
  }
}
