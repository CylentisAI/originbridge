import {h,t,rtl,num,date} from './ui.js'
const $=q=>document.querySelector(q)
const fragment=location.hash.slice(1)
let credential=null
if(fragment){
  history.replaceState({},'',location.pathname+location.search)
  if(/^[A-Za-z0-9_-]{43}$/.test(fragment))credential=fragment
}
const locale=lang=>{
 document.documentElement.lang=lang==='ar'?'ar':'en'
 document.documentElement.dir=rtl()?'rtl':'ltr'
}
locale(new URLSearchParams(location.search).get('lang'))
const loc=a=>a?.[rtl()?1:0]||'—'
const label=c=>rtl()?c.ar:c.label
const band=(b,amount=false)=>b?h`<bdi dir="ltr">${amount?'AED ':''}${num(b[0])} – ${num(b[1])}</bdi>`:t('Withheld','محجوب')
const words=()=>({research:t('Manufacturing research','أبحاث التصنيع'),introductions:t('Supplier introductions','التعارف مع المورّدين')})
let data,openGroup,viewRevision=0,timeout
async function api(endpoint,payload){
 const auth=credential
 if(!auth)return null
 const r=await fetch('/api/industry/'+endpoint,{method:payload?'POST':'GET',credentials:'omit',
    cache:'no-store',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(13000),
    headers:{'Authorization':'Bearer '+auth,...payload?{'Content-Type':'application/json'}:{}},
    body:payload?JSON.stringify(payload):undefined})
 if(!r.ok){
   if([401,403].includes(r.status))return null
   throw Error(t('This report could not be checked. Try again.','تعذّر التحقق من التقرير. أعد المحاولة.'))
 }
 return r.json()
}
const table=(title,heads,body)=>h`<section><h3>${title}</h3><div class="scrolltable" role="region" tabindex="0" aria-label="${title}"><table>
 <thead><tr>${heads.map(x=>h`<th>${x}</th>`)}</tr></thead>
 <tbody>${body.map(row=>h`<tr>${row.map(x=>h`<td>${x}</td>`)}</tr>`)}</tbody></table></div></section>`
const dl=rows=>h`<dl class="i-stats">${rows.map(r=>h`<div><dt>${r[0]}</dt><dd>${r[1]}${r[2]&&h`<small>${r[2]}</small>`}</dd></div>`)}</dl>`
function leads(group){
 const coordinator=data.role==='introductions'
 return h`<article class="card"><span class="eyebrow">${t('Candidate supply','خيارات التوريد')}</span>
  <h3>${loc(group.catalogue.plant)}</h3>
  <p>${loc(group.catalogue.first_check)}</p>
  <p class="muted">${data.exercise?t('All organisations below are fictional. No contact is made.','جميع المنشآت أدناه خيالية. لا يُجرى أي تواصل.'):
  t('Directory matches only. No endorsement, quotation or available capacity is implied.','مطابقات من الدليل فقط. لا اعتماد أو عرض سعر أو تأكيد لقدرة إنتاجية.')}</p>
  ${!group.leads.length&&h`<p>${t('No compatible directory leads. Consider supplier discovery.','لا يوجد خيار مطابق في الدليل. ادرس البحث عن موردين.')}</p>`}
  ${group.leads.map(l=>{
    const call=coordinator&&group.requests.find(r=>r.lead===l.id)
    return h`<div class="i-lead"><strong dir="auto">${l.name}</strong>
      ${coordinator&&h`<div class="actions">
       <button type="button" data-discovery="${l.id}" data-action="${call?'close':'ask'}">
       ${call?t('Close request','إغلاق الطلب'):t('Invite opt-in participants','دعوة الراغبين')}</button></div>
       ${call&&h`<p><small>${t('Private invitation open until','الدعوة الخاصة مفتوحة حتى')} ${date(call.expires*1000,true)}</small></p>
         ${!call.contacts.length&&h`<p>${t('No contact shared.','لم تتم مشاركة بيانات تواصل.')}</p>`}
         ${call.contacts.map(c=>h`<div class="i-contact"><strong>${c.contact}</strong>
            <bdi dir="ltr">${c.mailbox}</bdi><small>${t('For this introduction only.','لهذا التعارف فقط.')}</small></div>`)}`}`}</div>`
  })}
 </article>`
}
function agreementUse(b){
 const use=b.utilisation
 const agreements=Object.entries(use?.agreements||{})
 return h`<section data-agreement-use>
   <h3>${t('Where did preference go unused?','أين لم يُستفد من المعاملة التفضيلية؟')}</h3>
   ${agreements.length?table(
     t('One completed shipment per participating firm','شحنة مكتملة واحدة لكل منشأة مشاركة'),
     [t('Agreement','الاتفاقية'),t('Known outcomes','النتائج الموثقة'),
      t('No claim or rejected','لم تُطلب المعاملة أو رُفض الطلب'),t('Granted','مُنحت المعاملة')],
     agreements.map(([key,row])=>[h`<bdi dir="ltr">${key}</bdi>`,band(row.known),
       band(row.non_claim_or_rejection),band(row.granted)])):
     h`<p>${t('No agreement has enough publishable evidence for this comparison.',
       'لا تتوفر أدلة كافية قابلة للنشر للمقارنة على مستوى الاتفاقية.')}</p>`}
   ${use&&h`<p>${t('Firms without a shared outcome across this group','منشآت لم تشارك نتيجة في هذه المجموعة')} · ${band(use.without_shared_outcome)}</p>`}
   <p class="muted">${t('Only separately shared, reconciled shipments count toward known outcomes. A recorded non-claim or rejection warrants follow-up. Missing, open or unshared records tell us nothing about whether a claim was made. Ranges cannot establish an exact utilisation rate or a lost saving.',
     'تقتصر النتائج الموثقة على الشحنات المطابقة التي أُذن بمشاركتها على حدة. يستدعي عدم المطالبة الموثّق أو رفض الطلب متابعة. لا يمكن استنتاج تقديم طلب من سجل ناقص أو مفتوح أو غير مشارك. لا تحدد النطاقات نسبة انتفاع دقيقة أو وفراً ضائعاً.')}</p>
 </section>`
}
function analysis(g){
 const b=g.bands
 const unit=g.catalogue.unit==='each'?t('units','قطعة'):g.catalogue.unit
 const rows=(items,dictionary)=>Object.entries(items).map(([k,v])=>[loc(dictionary[k]),band(v)])
 const firms=t('Businesses','المنشآت')
 const marketCounts=Object.values(b.markets).some(Boolean)
 const hidden=t('Withheld or insufficient evidence','محجوب أو دليل غير كافٍ')
 const next=[]
 if(b.signals.blocked)next.push(t('Investigate local transformation and originating input evidence before treating a substitute as qualifying.',
   'افحص التحويل المحلي وأدلة منشأ المدخلات قبل اعتماد أي بديل.'))
 if(b.signals.documents||b.signals.origin_unknown)next.push(t('Target exporter training on supplier declarations, manufacturing records and matching invoice fields.',
   'ركّز التدريب على إقرارات الموردين وسجلات التصنيع وتطابق حقول الفواتير.'))
 if(b.signals.unrealised)next.push(t('Check non-claims and rejections with importers and brokers. These records alone do not establish why preference went unused.',
   'راجع عدم المطالبة والرفض مع المستوردين والمخلّصين. لا تحدد هذه السجلات وحدها سبب عدم الانتفاع بالتفضيل.'))
 if(b.signals.local_gap&&b.confirmed_units)next.push(t('Test a local production line against tooling cost and minimum run size. Confirmed plans are not purchase commitments.',
   'اختبر خط إنتاج محلياً مقابل تكلفة القوالب والحد الأدنى للتشغيل. الخطط المؤكدة لا تعني التزاماً بالشراء.'))
 return h`<section class="i-lead-data">
   ${dl([[t('Participating firms','المنشآت المشاركة'),band(b.participants),t('Independent businesses','منشآت مستقلة')],
    [t('Modelled annual demand','الطلب السنوي النموذجي'),band(b.modelled_units),unit],
    [t('Confirmed buying plans','خطط شراء مؤكدة'),band(b.confirmed_units),h`${unit} · ${band(b.confirmed_entities)} ${firms}`]])}
   <p class="muted">${t('Confirmed plans are a subset of modelled demand. Specifications still need technical checking.','الخطط المؤكدة جزء من الطلب النموذجي. ما زالت المواصفات تحتاج مراجعة فنية.')}</p>
 </section><div class="i-research">
 <div class="stack">
   <article class="card">
    ${Object.keys(b.signals).length?table(t('Recurring constraints','العقبات المتكررة'),[t('Screen or observation','نتيجة أو ملاحظة'),firms],rows(b.signals,data.signals)):hidden}
    ${next.length>0&&h`<h3>${t('Questions to investigate','مسائل تستحق البحث')}</h3><ul>${next.map(n=>h`<li>${n}</li>`)}</ul>`}
   </article>
   <article class="card">
     <span class="eyebrow">${t('Conditional estimates','تقديرات مشروطة')}</span>
     ${Object.keys(b.markets).length?table(t('Where is the opportunity?','أين الفرصة؟'),
       [t('Market','السوق'),...(marketCounts?[firms]:[]),t('Estimated duty relief','التقدير المحتمل لخفض الرسم')],
       Object.entries(b.markets).map(([k,v])=>[k,...(marketCounts?[band(v)]:[]),band(b.potential[k],true)])):hidden}
     <p class="muted">${t('One screened shipment per business. Estimates can include historical duties, forecasts and assumed surcharges. Confirm origin, value and applicable duties. Keep these figures separate from realised outcomes.',
       'شحنة واحدة خضعت للفحص لكل منشأة. قد تشمل التقديرات رسوماً تاريخية وتوقعات وزيادات مفترضة. يلزم تأكيد المنشأ والقيمة والرسوم السارية. افصل التقديرات عن النتائج المحققة.')}</p>
     ${Object.keys(b.areas).length>0&&table(t('Manufacturing areas','مناطق التصنيع'),[t('Area','المنطقة'),firms],rows(b.areas,data.areas))}
     ${Object.keys(b.frequency).length>0&&table(t('Purchasing cadence','تكرار الشراء'),[t('Planned runs','دفعات مخططة'),firms],rows(b.frequency,data.frequency))}
   </article>
 </div><div class="stack">
   <article class="card">
    <span class="eyebrow">${data.exercise?t('Synthetic outcomes','نتائج تجريبية'):t('Documented outcomes','نتائج موثقة')}</span>
    <h3>${t('Completed transactions','المعاملات المكتملة')}</h3>
    ${dl([[t('Firms with a reconciled shipment','منشآت لديها شحنة مطابقة'),band(b.documented_entities)],
       [t('Change in purchases from the UAE','تغير الشراء من الإمارات'),band(b.sourcing_change,true)],
       [t('Same-entry duty reduction','خفض الرسم للقيد نفسه'),band(b.duty_reduction,true)]])}
    <p class="muted">${t('Only fully reconciled lots with separate permission. Amounts withheld where missing, concentrated or based on a small group.',
      'للدفعات المطابقة بالكامل وبإذن منفصل. تُحجب القيم المفقودة والمتركزة والمجموعات الصغيرة.')}</p>
   </article>
   <article class="card">${agreementUse(b)}</article>
   ${leads(g)}
 </div>
 </div>`
}
function render(){
 const parent=$('#brief'),bar=$('#role-nav')
 const study=data?.role==='research'
 document.title=(data?words()[data.role]:t('Restricted access','دخول مقيّد'))+' · OriginBridge'
 bar.setAttribute('aria-label',t('Access and language','الدخول واللغة'))
 bar.innerHTML=String(h`${data&&h`<button id="refresh">${t('Check for updates','تحقق من التحديثات')}</button>
   <button id="end">${t('End access','إنهاء الدخول')}</button>`}
   <button id="lang" lang="${t('ar','en')}">${t('العربية','English')}</button>`)
 $('#lang').onclick=()=>{
   locale(t('ar','en'));history.replaceState({},'','?lang='+document.documentElement.lang);render()
 }
 if(!data){
    parent.innerHTML=String(h`<section class="card i-gate"><span class="eyebrow">${t('Institutional access','دخول المؤسسات')}</span>
      <h1>${t('Open a restricted view','افتح عرضاً مقيّداً')}</h1>
      <p>${t('Use the time-limited key issued for your role. Exporter and reviewer sessions cannot open this view.','استخدم المفتاح المحدد بوقت لدورك. لا تتيح جلسات المصدّر أو المراجع هذا العرض.')}</p>
      <form><label>${t('Access key','مفتاح الدخول')}<input required minlength="43" maxlength="43" type="password" autocomplete="off"></label>
       <div class="actions"><button type="submit" class="primary">${t('Open view','افتح العرض')}</button></div></form></section>`)
    parent.querySelector('form').onsubmit=e=>{
      e.preventDefault();credential=e.target.querySelector('input').value.trim();load()
    }
    return
 }
 $('#refresh').onclick=()=>load()
 $('#end').onclick=async()=>{
   // Clear this view immediately. An earlier response must never restore it.
   const ending=api('end',{})
   ++viewRevision
   credential=null;data=null;openGroup=null;render()
   try{await ending}
   catch{
     if(!credential)notice(t('This view is closed. Ask the issuer to check that the role was revoked.',
        'أُغلق العرض هنا. اطلب من الجهة المانحة التحقق من إلغاء الدور.'))
   }
 }
 const groups=data.groups
 const selected=groups.find(p=>p.id===openGroup)||groups[0]
 const c=selected?.catalogue
 openGroup=selected?.id
 const purpose=study?t('Explore compatible demand, trade barriers and documented sourcing across participating businesses.',
      'استكشف الطلب المتوافق وعوائق التجارة والتوريد الموثق لدى المشاركين.'):
      t('Propose a candidate to businesses that opted in. Contacts appear only after individual approval. No messages go to suppliers.',
      'اقترح مورّداً على المنشآت الراغبة. لا تظهر بيانات التواصل إلا بعد موافقة منفصلة. لا تُرسل رسائل للموردين.')
 parent.innerHTML=String(h`<div class="i-heading">
   <span class="eyebrow">${t('Dubai Chambers · proposed research service','غرف دبي · خدمة بحثية مقترحة')}</span>
   <h1>${words()[data.role]}</h1><p>${purpose}</p>
   ${data.exercise&&h`<p class="warning">${t('Isolated exercise. Fictional businesses, transactions and sources. These figures describe this exercise only.',
    'تجربة منفصلة بمنشآت ومعاملات ومصادر خيالية. الأرقام تصف هذه المحاكاة فقط.')}</p>`}
 </div>
 ${selected?h`<div class="i-pick">
   <div><span class="eyebrow">${loc(c.sector)} · HS ${c.hs}</span>
   <h2>${label(c)}</h2></div>
   <label>${t('Protected group','المجموعة المحمية')}
    <select id="group">${groups.map(x=>h`<option value="${x.id}" ${x.id===openGroup&&h`selected`}>${label(x.catalogue)} · ${x.id.slice(-4)}</option>`)}</select></label></div>
   ${study?analysis(selected):leads(selected)}`:h`<p class="card">${t('No protected groups are available. Identifying details and small groups are withheld.',
      'لا توجد مجموعات محمية متاحة. تُحجب تفاصيل الهوية والمجموعات الصغيرة.')}</p>`}
 <section class="i-method"><h2>${t('How to read this view','كيفية قراءة العرض')}</h2>
   <p>${t('One compatible component per independent business. At least '+data.threshold+' businesses per group. Any smaller subgroup or complement is withheld. Groups are fixed and disjoint. The view offers no custom filters, individual records or negotiated prices.',
      'مكوّن مطابق واحد لكل منشأة مستقلة. تضم المجموعة '+data.threshold+' منشآت على الأقل. تُحجب أي فئة أصغر أو فئة متبقية أصغر. المجموعات ثابتة ومنفصلة دون تصفية مخصصة أو سجلات فردية أو أسعار تفاوضية.')}</p>
   <p>${t('Each range represents only consenting participants. Do not extrapolate to Dubai as a whole. Investment requires independent technical and commercial assessment.',
      'يمثل كل نطاق المشاركين الموافقين فقط. لا تعمّم على دبي. يتطلب الاستثمار تقييماً فنياً وتجارياً مستقلاً.')}</p>
   ${selected&&h`<p>${t('Group valid through','المجموعة صالحة حتى')} ${date(selected.expires*1000,true)} ${study&&h` · ${selected.receipt.slice(0,12)}`}</p>`}
   <small>${t('Access expires','ينتهي الدخول')} ${date(data.expires*1000,true)}</small>
 </section>`)
 if($('#group'))$('#group').onchange=e=>{openGroup=e.target.value;render();$('#group').focus({preventScroll:true})}
 for(const b of parent.querySelectorAll('[data-discovery]'))b.onclick=async()=>{
   const intent=b.dataset.action,auth=credential
   if(!confirm(intent==='ask'?t('Offer this introduction in the private workspaces of willing participants?','هل تريد عرض هذا التعارف في مساحات المشاركين الراغبين؟'):
     t('Close this request and remove associated contacts?','إغلاق هذا الطلب وإزالة جهات التواصل المرتبطة؟')))return
   b.disabled=true
   try{
     const outcome=await api('discovery',{panel:selected.id,lead:b.dataset.discovery,intent,confirm:true})
     if(auth!==credential)return
     await load()
     if(auth===credential&&outcome?.accepted===false)notice(t('This introduction is unavailable. No invitation was created for your role.',
        'هذا التعارف غير متاح. لم تنشأ دعوة ضمن صلاحياتك.'))
   }catch(err){if(auth===credential)notice(err.message)}
   finally{b.disabled=false}
 }
}
function notice(text){
 const n=$('#notice');n.textContent=text;n.hidden=false;clearTimeout(timeout)
 timeout=setTimeout(()=>n.hidden=true,7000)
}
async function load(){
 const revision=++viewRevision,auth=credential
 try{
    const next=await api('brief')
    if(revision!==viewRevision||auth!==credential)return
    if(auth&&!next){
      credential=null
      notice(t('The key is expired, revoked or unavailable.','المفتاح منتهٍ أو ملغى أو غير متاح.'))
    }
    if(!next||JSON.stringify(data)!==JSON.stringify(next)){
      data=next;render()
    }
 }catch(err){
   if(revision!==viewRevision||auth!==credential)return
   credential=null;data=null;render();notice(t('Unable to verify the latest access. Enter the key again to retry.','تعذر التحقق من الدخول. أدخل المفتاح مرة أخرى للمحاولة.'))
 }
}
window.addEventListener('pageshow',e=>{if(e.persisted)load()})
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&data)load()})
setInterval(()=>{if(data&&(!document.hidden||data.expires*1000<=Date.now()))load()},15000)
load()
