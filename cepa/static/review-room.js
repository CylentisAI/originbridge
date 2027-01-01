// A review is capability-bound and has no exporter session. Credentials live
// only in this page's memory. Save neither questions nor replies to storage.
import {h, $, t, date, ic} from './ui.js'
import {access, calcPanel, complete, decision, fields, documents, offers, kind,
  material, provisions, rulePanel,
  tag, role, vlabel, local, fixed, recordTime, format, save,
  comparison, synopsis, trialPanel, institutions, links} from './review-parts.js'

const root=$('#active')
let credential=/^#[A-Za-z0-9_-]{43}$/.test(location.hash)?location.hash.slice(1):''
let state=null,data=null,page='ask',focus=null,earlier=null,proof=null
let latest=null,trial=null,diff=null,records=[],entry='',pin='',busy=false,closed=false,requestId=null
let pollTimer,until,serial=0
const translate=lang=>{
  document.documentElement.lang=lang
  document.documentElement.dir=lang==='ar'?'rtl':'ltr'
  document.title=t('Private review','مراجعة خاصة')+' · OriginBridge'
  $('#language').lang=t('ar','en')
  $('#language').textContent=t('العربية','English')
  $('#leave').textContent=t('End review','إنهاء المراجعة')
  $('.skip').textContent=t('Skip to content','انتقل إلى المحتوى')
  $('#nav').setAttribute('aria-label',t('Review tools','أدوات المراجعة'))
}
translate(new URLSearchParams(location.search).get('lang')==='ar'?'ar':'en')
history.replaceState(null,'',location.pathname)
const content=(el,value)=>{el.innerHTML=String(value||'')}
const version=()=>data?.copy.version
const prior=()=>state.grant.versions.filter(n=>n<version())
const current=()=>data?.materials?.find(r=>r.line_id===focus)||data?.materials?.find(r=>r.is_focus)
const title=t=>h`<h2>${t}</h2>`
const error=(text='')=>{
  $('#error').textContent=text
  $('#error').hidden=!text
  if(text)$('#error').scrollIntoView({block:'nearest'})
}
function hide(){
  for(const key of ['#role','#intro','#updates','#nav','#active','#footer'])content($(key),'')
  $('#leave').hidden=$('#updates').hidden=$('#nav').hidden=true
  error()
}
function end(reason='closed'){
  closed=true;credential='';data=null;state=null;focus=null;proof=null;entry='';pin=''
  records=[];latest=null;trial=null;diff=null;serial++
  clearTimeout(until); clearTimeout(pollTimer)
  hide()
  content($('#intro'),h`<div class="empty">
    <div class="stamp">${ic('lock',24)}</div>
    <h1>${reason==='closed'?t('Review ended','انتهت المراجعة'):t('Private review','مراجعة خاصة')}</h1>
    <p>${reason==='closed'?t('This tab has cleared its copy. Reopen the original invitation to review again.',
                               'حُذفت النسخة من علامة التبويب. افتح الدعوة الأصلية للمراجعة مجدداً.'):
       reason==='offline'?t('Could not confirm access. Reopen your invitation when the service is available.',
                            'تعذّر تأكيد الوصول. أعد فتح الدعوة عندما تتوفر الخدمة.'):
       t('Use a current private invitation from the exporter. Access may have expired or been withdrawn.',
         'استخدم دعوة خاصة سارية من المصدّر. قد تكون صلاحية الوصول انتهت أو أُلغيت.')}</p>
    <p>${t('Already have a signed file?','هل لديك ملف موقّع؟')} <a href="/reviewer" target="_blank" rel="noopener noreferrer">${t('Open the file reader','افتح قارئ الملفات')}</a></p>
  </div>`)
  $('#language').onclick=()=>{translate(t('ar','en'));end(reason)}
}

async function api(method='',payload=null){
  if(!credential||closed)throw new Error('closed')
  const res=await fetch('/api/review'+(method?'/'+method:''),{
    method:payload?'POST':'GET',body:payload?JSON.stringify(payload):undefined,
    cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',
    headers:{'X-OriginBridge-Review':credential,...(payload?{'Content-Type':'application/json'}:{})},
    signal:AbortSignal.timeout(45000)
  })
  if(closed)throw new Error('closed')
  const output=await res.json().catch(()=>null)
  if(res.status===403&&(!method||output?.detail?.startsWith('Review access is unavailable'))){
    end('revoked');throw new Error('closed')
  }
  if(!res.ok||!output){
    if(res.status===409&&method!=='determine'){end('revoked');throw new Error('closed')}
    const issue=new Error(typeof output?.detail==='string'?output.detail:
      t('Check this edition and the supplied fields.','تحقق من النسخة والحقول المقدّمة.'))
    issue.status=res.status
    throw issue
  }
  return output
}

function editionControls(){
  // A foreground refresh can overlap the automatic access check. A visible
  // "Inspect" button must never swallow the click while a check is running.
  for(const button of document.querySelectorAll('[data-latest],#reload,#edition'))
    button.disabled=busy
}

async function act(fn){
  if(busy||closed)return
  busy=true
  editionControls()
  const run=++serial
  $('#content').setAttribute('aria-busy','true')
  error()
  try{await fn()}catch(e){
    if(!closed&&serial===run)error(e.status?e.message:t('Could not complete this check. Try again.','تعذّر إتمام الفحص. حاول مجدداً.'))
  }finally{
    busy=false
    editionControls()
    $('#content').setAttribute('aria-busy','false')
  }
}

function setGrant(s){
  state=s
  clearTimeout(until)
  const ms=s.grant.expires*1000-Date.now()
  if(ms>0&&ms<86410000)until=setTimeout(()=>checkAccess(true),ms+60)
}
function announce(){
  if(!state||!data)return
  const n=Math.max(...state.grant.versions)
  $('#updates').hidden=n<=version()
  if(n>version()){
    content($('#updates'),h`<span>${t('Another signed edition is shared.','تتوفر نسخة موقّعة أخرى.')}</span>
      <button type="button" data-latest>${t('Inspect','افحص')} ${vlabel(n)}</button>`)
    $('[data-latest]').onclick=()=>act(()=>load(n,'compare'))
  }
  editionControls()
}
async function checkAccess(force=false){
  clearTimeout(pollTimer)
  if(closed||!credential)return
  if(!document.hidden&&(!busy||force)){
    try{
      const next=await api()
      if(closed)return
      const change=next.grant.versions.join(',')!==state?.grant.versions.join(',')
      setGrant(next)
      if(change&&data){hero();announce()}
      document.body.classList.remove('locked')
    }catch{if(!closed)end('offline')}
  }
  if(!closed)pollTimer=setTimeout(checkAccess,10000)
}

async function load(n,selected='ask'){
  const result=await api('evidence',{version:n})
  if(closed)return
  data=result
  focus=result.materials?.find(r=>r.is_focus)?.line_id||result.materials?.[0]?.line_id||null
  earlier=prior()[0]||null
  trial=null;records=[];entry='';latest=null;proof=null;diff=null;requestId=null
  page=selected
  render()
  if(page==='compare'&&earlier)await compareVersions()
  window.scrollTo(0,0)
}

function hero(){
  const c=data.copy,g=state.grant
  $('#leave').hidden=false
  content($('#role'),h`${ic('lock',15)} ${role(g.role)}`)
  content($('#intro'),h`<div class="intro-head">
    <div class="identity"><div class="eyebrow">${t('Private submission','ملف خاص')} · ${fixed(c.corridor)} · ${fixed('HS '+c.hs)}</div>
      <h1><bdi>${c.product}</bdi></h1>
      <p class="rv-muted"><bdi>${c.exporter}</bdi> · ${t('Shipment','الشحن')} ${date(c.ship_by)}
        · ${t('Issued','صدر')} ${date(data.integrity.issued_at,true)}</p>
    </div>
    <div class="edition">
      <label>${t('Signed copy','النسخة الموقّعة')}
        <select id="edition">${[...g.versions].reverse().map(n=>h`<option value="${n}" ${n===c.version&&h`selected`}>${t('Version','النسخة')} ${n}</option>`)}</select>
      </label>
      <button type="button" id="verify" title="${t('Inspect signatures','فحص التواقيع')}">${ic('shield',17)} ${t('Verify','تحقّق')}</button>
    </div></div>
    <div class="meta">
      <span>${ic('user',15)} <bdi>${g.name}</bdi> · ${g.challenge?t('Can record findings','يمكن تسجيل الملاحظات'):t('Read only','للقراءة فقط')}</span>
      <span>${ic('clock',15)} ${t('Access until','الوصول حتى')} ${recordTime(g.expires)}</span>
      <span>${ic('shield',15)} ${t('Server checked the signed files','تحقّق الخادم من الملفات الموقّعة')}</span>
    </div>`)
  $('#edition').onchange=e=>{
    const requested=Number(e.target.value)
    e.target.value=String(version())
    act(()=>load(requested))
  }
  $('#verify').onclick=()=>goPage('verify')
}

const items=()=>[
  ['ask','chat',t('Ask','اسأل')],
  ['sources','docs',t('Evidence','الإثبات')],
  ...(data.calculation?[['trial','calc',t('Recalculate','إعادة الحساب')]]:[]),
  ...(state.grant.versions.length>1?[['compare','history',t('Compare','مقارنة')]]:[]),
  ['verify','shield',t('Signatures','التواقيع')],
  ['finding','edit',t('Findings','الملاحظات')],
]
function tabs(){
  $('#nav').hidden=false
  content($('#nav'),items().map(([id,icon,label])=>h`<button type="button" data-page="${id}" ${page===id&&h`aria-current="page"`}>
    ${ic(icon,17)} ${label}${id==='finding'&&state.requests.length>0&&h`<span>${state.requests.length}</span>`}</button>`).join(''))
}
function goPage(id){
  if(busy||!data||!items().some(r=>r[0]===id))return
  act(async()=>{
    page=id
    render()
    root.focus({preventScroll:true})
    $('#nav').scrollIntoView({block:'nearest'})
    if(page==='compare'&&earlier&&!diff)await compareVersions()
  })
}
function section() {
  const g=state.grant
  content($('#footer'),h`<div>
    <strong>${role(g.role)} · ${fixed(g.case_id)}</strong>
    <p>${access(g.role,!!data?.copy.materials)} ${t('Only the named editions are available. A private link cannot establish a reviewer’s identity or authority.',
      'تتوفر النسخ المحددة فقط. لا يثبت الرابط الخاص هوية المراجع أو صفته.')}</p>
    <p>${t('Local review only. No certificate, filing, supplier authentication or customs decision. Opening the original link again is required after a full reload.',
      'مراجعة محلية فقط. لا شهادة أو إيداع أو توثيق مورد أو قرار جمركي. بعد إعادة تحميل الصفحة يلزم فتح الرابط الأصلي مجدداً.')}</p>
    </div><button id="reload" type="button">${ic('reload',17)}${t('Check for updates','تحقق من التحديثات')}</button>`)
  $('#reload').onclick=()=>act(async()=>{
    const s=await api()
    setGrant(s)
    if(Math.max(...s.grant.versions)>version()) {hero();announce()}
    else render()
  })
}
const inputSelector=(name='line',wholeBill=false)=>data.materials?.length?h`<label>${t('Material under review','المادة قيد المراجعة')}
  <select name="${name}">${wholeBill&&h`<option value="">${t('Whole bill of materials','قائمة المواد كاملة')}</option>`}
    ${data.materials.map(r=>h`<option value="${r.line_id}" ${focus===r.line_id&&h`selected`}>
    ${r.line_id} · ${r.description}</option>`)}</select></label>`:''
const versionSelector=()=>prior().length?h`<label>${t('Compare with','قارن مع')}
  <select name="earlier">${prior().map(n=>h`<option value="${n}" ${n===earlier&&h`selected`}>${t('Version','النسخة')} ${n}</option>`)}</select></label>`:''



function suggestions(){
  const out=[]
  if(current()){
    const bill=!!data.copy.materials
    out.push(current().treatment==='originating'?['origin',t('Why originating?','لماذا اعتُبر ذا منشأ؟'),
      t('Why did you classify this component as originating?','لماذا صنّفت هذا المكوّن على أنه ذو منشأ؟')]:
      ['origin',t('Origin treatment','معاملة المنشأ'),
        t('Explain the origin of this input.','اشرح منشأ هذا المدخل.')])
    out.push(bill?['declaration',t('Origin evidence','إثبات المنشأ'),
      t('What declaration supports this input?','ما الإقرار الداعم لهذا المدخل؟')]:
      ['declaration',t('Show declaration','اعرض الإقرار'),
      t('Show me the supplier declaration supporting that decision.','أرني إقرار المورد الذي يدعم هذا القرار.')])
    if(current().evidence?.lots?.length)out.push(['lots',t('Check each lot','راجع كل دفعة'),
      t('Show the lots for this material.','اعرض الدفعات لهذه المادة.')])
    out.push(['rule',t('Which provision?','ما المادة القانونية؟'),
      t('Which provision of the agreement permits this treatment?','أي مادة من الاتفاقية تسمح بهذه المعاملة؟')])
    if(data.calculation)out.push(['rejection',t('Reject the claim?','ماذا لو رفضناه؟'),
      t("What happens if we reject this material's origin claim?",'ماذا لو رفضنا ادعاء منشأ هذه المادة؟')])
    out.push(['expiry',t('Expiry','الصلاحية'),bill?t('Has the declaration for this input expired?','هل انتهت صلاحية إقرار هذا المدخل؟'):
      t("Has this supplier's declaration expired?",'هل انتهت صلاحية إقرار المورد؟')])
  }else out.push(['invoice',t('Invoice fields','حقول الفاتورة'),t('Which invoice fields are missing?','ما حقول الفاتورة الناقصة؟')])
  if(data.calculation)out.push(['invoice',t('Use invoice value','استخدم قيمة الفاتورة'),
    t("Recalculate using the invoice rather than the manufacturer's estimate.",'أعد الحساب باستخدام الفاتورة بدلاً من تقدير المصنّع.')])
  out.push(['documents',t('All documents','كل المستندات'),t('Show me every document contributing to this calculation.','أرني كل مستند يساهم في هذا الحساب.')])
  if(earlier)out.push(['changes',t('What changed?','ماذا تغيّر؟'),t('What changed between the original submission and this corrected version?','ما الذي تغير بين الطلب الأصلي والنسخة المصححة؟')])
  out.push(['institutions',t('Who issues proof?','من يصدر الإثبات؟'),t('Which ministry issues this proof?','من يصدر إثبات المنشأ؟')])
  return out
}

function chips(){
  return h`<div class="questions">${suggestions().map(([key,name,q])=>h`
    <button type="button" data-ask="${key}" title="${q}">${name}</button>`)}</div>`
}

function conversation(){
  if(!records.length)return h`<div class="start">
    <span class="stamp">${ic('chat',22)}</span>
    <div><h3>${t('What would you like to check?','ماذا تريد أن تفحص؟')}</h3>
    <p>${t('Ask about a field, source or calculation. Questions leave the signed copy unchanged.',
            'اسأل عن حقل أو مصدر أو حساب. لا تؤثر الأسئلة على النسخة الموقّعة.')}</p></div>
  </div>`
  return h`<div class="thread">${records.map(({text,result},i)=>h`<div class="turn">
    <div class="question" dir="auto">${text}</div>
    <div class="response">
      <div class="rv-muted">${vlabel(result.version)} · ${date(result.review_day)} ${result.line_id&&h` · ${fixed(result.line_id)}`}</div>
      <p dir="auto">${t(result.en,result.ar)}</p>
      ${result.intent!=='clarify'&&result.intent!=='restricted'&&result.intent!=='read_only'&&
        h`<button type="button" class="text-link" data-cite="${i}">${ic('book',15)} ${t('Inspect basis','افحص الأساس')}</button>`}
    </div>
  </div>`)}</div>`
}

function answerSource(){
  if(latest==null){
    return h`<div class="rv-row">${title(t('Signed evidence','الإثبات الموقّع'))}${vlabel(version())}</div>
      ${data.calculation&&synopsis(data.calculation)}
      ${current()?material(current(),state.day):fields(data.copy.checks.slice(0,4),data.copy.documents)}
      ${data.rule&&complete(t('Applicable rule','القاعدة المنطبقة'),rulePanel(data.rule))}`
  }
  const r=records[latest].result
  return h`<div class="rv-row">${title(t('Basis of answer','أساس الإجابة'))}
      <button class="text-link" type="button" data-reset-source>${t('Signed view','العرض الموقّع')}</button></div>
    <p class="rv-muted">${vlabel(r.version)} · ${date(r.issued_at,true)}</p>
    ${r.trial&&trialPanel(r.trial)}
    ${r.comparison&&comparison(r.comparison)}
    ${r.institutions&&institutions(r.institutions)}
    ${r.material&&material(r.material,r.review_day,r.lot?.number)}
    ${r.provisions&&provisions(r.provisions)}
    ${r.rule&&complete(t('Product rule and tariff','قاعدة المنتج والتعرفة'),rulePanel(r.rule),r.intent==='rule')}
    ${r.calculation&&complete(t('Signed calculation','الحساب الموقّع'),calcPanel(r.calculation),r.intent==='calculation')}
    ${r.offers&&complete(t('Declaration history','سجل الإقرارات'),offers(r.offers),r.intent==='declaration')}
    ${r.documents&&documents(r.documents)}
    ${r.checks&&complete(t('Field checks','فحوص الحقول'),fields(r.checks,r.documents),r.intent==='fields')}
    ${r.materials&&r.materials.map(row=>complete(row.line_id,material(row,r.review_day)))}
    ${complete(t('Source fingerprint','بصمة المصدر'),h`<code dir="ltr">${r.copy_sha256}</code>`)}
  `
}

function askPanel(){
  content(root,h`<div class="cols ask">
    <section class="panel ask-card">
      <div class="rv-row">${title(t('Ask about this copy','اسأل عن هذه النسخة'))}${tag(t('Read only','للقراءة فقط'),'quiet')}</div>
      <form class="rv-form" id="ask">
        <div class="question-selectors">${inputSelector()}${versionSelector()}</div>
        <div id="thread" role="log" aria-live="polite">${conversation()}</div>
        ${chips()}
        <div class="message">
          <textarea name="question" rows="2" dir="auto" maxlength="600" required autocomplete="off"
            aria-label="${t('Review question','سؤال المراجعة')}"
            placeholder="${t('Ask in English or Arabic…','اسأل بالعربية أو الإنجليزية…')}">${entry}</textarea>
          <button class="primary" type="submit" aria-label="${t('Ask','اسأل')}">${ic('ask',21)}</button>
        </div>
      </form>
      <p class="rv-muted">${t('Answers use the shared fields and local rules. The last 12 turns stay in this tab until you change edition or leave.',
       'تستخدم الإجابات الحقول المشتركة والقواعد المحلية. تبقى آخر ١٢ محادثة في هذه الصفحة حتى تغيير النسخة أو الخروج.')}</p>
    </section>
    <section class="panel" tabindex="-1" id="basis">${answerSource()}</section>
  </div>`)
  const form=$('#ask'),body=form.elements.question
  if(form.elements.line)form.elements.line.onchange=e=>{
    focus=e.target.value;latest=null;content($('#basis'),answerSource())
    const group=$('.questions')
    if(group)group.outerHTML=String(chips())
  }
  if(form.elements.earlier)form.elements.earlier.onchange=e=>{earlier=Number(e.target.value);diff=null}
  body.oninput=()=>{entry=body.value}
  body.onkeydown=e=>{
    if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();form.requestSubmit()}
  }
  form.onsubmit=e=>{e.preventDefault();ask(body.value)}
  $('#thread').scrollTop=$('#thread').scrollHeight
}

function ask(text){
  const body=text.trim()
  if(!body)return
  act(async()=>{
    const response=await api('explain',{version:version(),question:body,language:'auto',
      ...(focus?{line_id:focus}:{}),...(earlier?{compare_to:earlier}:{})})
    if(closed)return
    records.push({text:body,result:response})
    if(records.length>12)records.shift()
    entry=''
    if(response.line_id&&data.materials?.some(x=>x.line_id===response.line_id))focus=response.line_id
    latest=['clarify','read_only','restricted','unavailable'].includes(response.intent)?null:records.length-1
    if(response.trial)trial=response.trial
    if(response.comparison)diff=response.comparison
    askPanel()
    $('#thread').scrollTop=$('#thread').scrollHeight
    if(matchMedia('(min-width: 900px)').matches)$('#ask').elements.question.focus({preventScroll:true})
    else $('.response:last-child',$('.turn:last-child')).scrollIntoView({block:'nearest'})
  })
}

function sourcesPanel(){
  content(root,h`<div class="cols">
    <section class="panel">
      <div class="rv-row">${title(t('Evidence register','سجل الإثبات'))}${vlabel(version())}</div>
      <p class="rv-muted">${t('A reported page or field is a pointer. Confirm the originals separately.',
        'رقم الصفحة أو الحقل المبلّغ عنه دليل للوصول إلى الأصل. تحقّق من الأصول بصورة منفصلة.')}</p>
      ${data.materials&&data.materials.map(r=>complete(h`${fixed(r.line_id)} · ${r.description}`,material(r,state.day),r.line_id===focus))}
      ${data.copy.change&&complete(t('Declaration history','سجل الإقرارات'),offers(data.copy.change.offers))}
      ${complete(t('Documents','المستندات'),documents(data.documents||data.copy.documents),!current())}
      ${complete(t('Checklist','قائمة الفحص'),fields(data.copy.checks,data.copy.documents),!current())}
    </section>
    <section class="panel">
      ${data.calculation&&h`${title(t('Calculation','الحساب'))}${calcPanel(data.calculation)}`}
      ${data.rule&&h`${title(t('Agreement','الاتفاقية'))}${rulePanel(data.rule)}`}
      ${complete(t('Reference links','روابط المراجع'),links(data.copy.links.map(r=>[local(r),r[2]])),!current())}
      <div class="download">
        <h3>${t('Working memo','مذكرة عمل')}</h3>
        <p>${t('Download the authorised fields as an unsigned draft. Keep local copies private.',
          'نزّل الحقول المصرّح بها كمسودة غير موقّعة. احتفظ بالنسخ المحلية بصورة آمنة.')}</p>
        <button type="button" data-draft>${ic('download',16)} ${t('Draft JSON','مسودة JSON')}</button>
      </div>
    </section></div>`)
}



const variations=()=>[
  ['reject_origin', t('Reject a material origin claim','رفض ادعاء منشأ مادة'), 'line'],
  ['exclude_declaration',data.copy.materials?t('Exclude an input declaration','استبعاد إقرار مدخل'):
    t('Exclude a supplier declaration','استبعاد إقرار مورد'),'line'],
  ['non_origin_country',t('Test a non-party country of origin','اختبار منشأ من دولة غير طرف'),'line','country'],
  ['declaration_expiry',t('Change a declaration expiry','تغيير تاريخ انتهاء الإقرار'),'line','expires'],
  ['material_hs',t('Reclassify a material','إعادة تصنيف مادة'),'line','hs'],
  ['material_value',t('Change a material value','تغيير قيمة مادة'),'line','value'],
  ['invoice_value',t('Use a supplied FOB invoice','استخدام فاتورة فوب مقدّمة'),'invoice'],
  ['product_hs',t('Reclassify the product','إعادة تصنيف المنتج'),'hs'],
  ['fob_value',t('Change FOB','تغيير فوب'),'value'],
  ['ex_works_value',t('Change ex-works value','تغيير سعر المصنع'),'value'],
  ['customs_value',t('Change customs value','تغيير القيمة الجمركية'),'value'],
]
function trialFields(choice){
  const spec=variations().find(r=>r[0]===choice)
  const form=$('#trial'),m=trial?.change?.kind===choice&&(!spec.includes('line')||trial.change.line_id===focus)?trial.change:null
  const setter=()=>{
    const line=current()
    const part=line.evidence?.lots?.find(row=>row.number===Number(form.elements.lot?.value))
    const expiry=part?.valid_to??line.declaration_expiry_date
    const old={material_value:part?.cost_aed??line.cost_aed,material_hs:line.hs_code,product_hs:data.copy.hs,non_origin_country:line.origin_country,
      ex_works_value:data.calculation.costs.ex_works_value_aed,fob_value:data.calculation.costs.fob_value_aed,
      customs_value:data.calculation.costs.customs_value_aed,declaration_expiry:expiry,
      invoice_value:data.calculation.costs.fob_value_aed}[choice]
    const claim=['reject_origin','exclude_declaration','declaration_expiry','non_origin_country'].includes(choice)
    const invalid=claim&&line.treatment!=='originating'
    const invoices=data.documents.filter(d=>d.doc_type==='commercial_invoice')
    content($('#trial-old'),h`
      ${old!=null&&h`<p>${t('Signed input','المدخل الموقّع')} · <strong>${spec.includes('value')||choice==='invoice_value'?formatMoney(old):format(old)}</strong></p>`}
      ${part&&h`<p>${t('Lot','الدفعة')} ${part.number} · ${formatMoney(part.cost_aed)}
        ${part.reference&&h` · <bdi>${part.reference}</bdi>`}</p>`}
      ${claim&&h`<p>${kind(line.treatment)} · ${date(expiry)}</p>`}
      ${invalid&&h`<p class="rv-alert">${t('Choose a material with an originating claim.','اختر مادة ذات ادعاء منشأ.')}</p>`}
      ${choice==='invoice_value'&&h`<p class="rv-muted">${t('Only a non-draft FOB invoice can replace the FOB estimate. The customs basis stays separate.',
        'يمكن استبدال تقدير فوب بفاتورة فوب غير مسوّدة فقط. تظل القيمة الجمركية منفصلة.')}</p>`}`)
    form.querySelector('[type=submit]').disabled=invalid||form.elements.lot?.value===''||(choice==='invoice_value'&&!invoices.length)
  }
  const choosePart=(previous)=>{
    const lots=spec.includes('line')&&current()?.evidence?.lots
    content($('#trial-allocation'),lots&&h`${lots.length?h`<label>${t('Scope of this test','نطاق الاختبار')}
        <select name="lot" required>
          <option value="" disabled ${!previous&&h`selected`}>${t('Choose a lot or the whole line','اختر دفعة أو البند كاملاً')}</option>
          <option value="all" ${previous&&!previous.lot_number&&h`selected`}>${t('Whole material line','البند كاملاً')} · ${formatMoney(current().cost_aed)}</option>
          ${lots.map(lot=>h`<option value="${lot.number}" ${previous?.lot_number===lot.number&&h`selected`}>
            ${t('Lot','الدفعة')} ${lot.number} · ${formatMoney(lot.cost_aed)} · ${lot.valid_to}</option>`)}</select></label>`:
        h`<p class="rv-alert">${t('Only the whole line can be tested. Its lot allocation is unverified.',
          'يمكن اختبار البند كاملاً فقط. لم يُتحقق من توزيع الدفعات.')}</p>`}`)
    if(form.elements.lot)form.elements.lot.onchange=()=>{clearAlternative();setter()}
  }
  const clearAlternative=()=>{
    for(const name of ['value','expires','country','hs']){
      const field=form.elements.namedItem(name)
      if(field)field.value=''
    }
  }
  const invoices=data.documents.filter(d=>d.doc_type==='commercial_invoice')
  content($('#trial-params'),h`
    ${spec.includes('line')&&inputSelector()}
    <div id="trial-allocation"></div>
    ${spec.includes('country')&&h`<label>${t('Assumed manufacturing country · two-letter code','بلد التصنيع المفترض · رمز من حرفين')}
      <input type="text" name="country" required minlength="2" maxlength="2" pattern="[A-Za-z]{2}" dir="ltr"
        autocapitalize="characters" value="${m?.country||''}"></label>
      <small>${t('Test a direct input from outside the agreement. The original declaration cannot verify a new country.',
        'اختبر مدخلاً مباشراً من خارج الاتفاقية. لا يثبت الإقرار الأصلي منشأً جديداً.')}</small>`}
    ${spec.includes('invoice')&&h`<label>${t('Source invoice','الفاتورة المصدر')}<select name="invoice" required>
      ${invoices.map(d=>h`<option value="${d.doc_id}">${d.doc_id} · ${d.fields.find(x=>x.field==='doc_incoterm')?.value||'—'} ·
        ${formatMoney(d.fields.find(x=>x.field==='doc_value_aed')?.value)}</option>`)}</select></label>`}
    <div id="trial-old"></div>
    ${spec.includes('hs')&&h`<label>${t('Alternative HS code','رمز تعرفة بديل')}
      <input type="text" name="hs" dir="ltr" maxlength="16" required value="${m?.hs||''}" placeholder="${choice==='material_hs'?'3304.99':'33049990'}"></label>`}
    ${spec.includes('value')&&h`<label>${t('Alternative amount (AED)','المبلغ البديل بالدرهم')}
      <input type="number" name="value" dir="ltr" step=".01" min=".01" max="10000000000000" required value="${m?.value_aed||''}"></label>`}
    ${spec.includes('expires')&&h`<label>${t('Valid through','ساري حتى')}
      <input type="date" name="expires" required value="${m?.expires||''}"></label>`}
  `)
  choosePart(m)
  if(form.elements.line)form.elements.line.onchange=e=>{focus=e.target.value;clearAlternative();choosePart(null);setter()}
  setter()
}
function formatMoney(n){return Number.isFinite(n)?'AED '+n.toLocaleString('en-US',{maximumFractionDigits:2}):'—'}
function testPanel(){
  const choice=trial?.change.kind||'reject_origin'
  content(root,h`<div class="cols">
    <section class="panel">
      <div class="rv-row">${title(t('Test one assumption','اختبر افتراضاً واحداً'))}${vlabel(version())}</div>
      <p class="rv-muted">${t('Each test starts with the signed copy. It cannot change the submission, issue a finding or place an order.',
        'يبدأ كل اختبار من النسخة الموقّعة. لا يغيّر الملف ولا يسجّل ملاحظة ولا يصدر طلب شراء.')}</p>
      <form id="trial" class="rv-form">
        <label>${t('Assumption','الافتراض')}<select name="kind">
          ${variations().map(([key,name])=>h`<option value="${key}" ${key===choice&&h`selected`}>${name}</option>`)}
        </select></label>
        <div class="rv-form" id="trial-params"></div>
        <div class="actions"><button type="submit" class="primary">${ic('calc',17)} ${t('Recalculate','إعادة الحساب')}</button></div>
      </form>
      ${complete(t('Signed calculation','الحساب الموقّع'),calcPanel(data.calculation))}
    </section>
    <section class="panel" id="trial-result" tabindex="-1" aria-live="polite"></section>
  </div>`)
  const form=$('#trial')
  const show=()=>{
    content($('#trial-result'),trial?h`
      ${title(t('Last test','آخر اختبار'))}
      <p>${variations().find(x=>x[0]===trial.change.kind)[1]}</p>
      ${trialPanel(trial)}
      ${state.grant.challenge&&h`<div class="actions"><button type="button" data-page="finding">${t('Review a finding','مراجعة ملاحظة')}</button></div>`}`:
      h`${title(t('Signed baseline','الأساس الموقّع'))}${synopsis(data.calculation)}
        <p>${t('Run a test to compare value content, the origin rule, supporting documents and the conditional duty difference.',
          'نفّذ اختباراً لمقارنة نسبة القيمة وقاعدة المنشأ والمستندات وفرق الرسوم المشروط.')}</p>`)
  }
  trialFields(choice)
  form.elements.kind.onchange=e=>trialFields(e.target.value)
  form.onsubmit=e=>{
    e.preventDefault()
    const params=new FormData(form),change={kind:params.get('kind')}
    for(const [field,key] of [['line','line_id'],['invoice','doc_id'],['hs','hs'],['expires','expires']]){
      if(params.has(field))change[key]=params.get(field)
    }
    if(params.has('value'))change.value_aed=Number(params.get('value'))
    if(params.has('lot')&&params.get('lot')!=='all')change.lot_number=Number(params.get('lot'))
    if(params.has('country'))change.country=params.get('country').toUpperCase()
    act(async()=>{
      const result=await api('counterfactual',{version:version(),change})
      if(closed)return
      trial=result;show()
      $('#trial-result').focus({preventScroll:true})
      $('#trial-result').scrollIntoView({block:'nearest'})
    })
  }
  show()
}

function comparePanel(){
  content(root,h`<section class="panel">
    <div class="rv-row">${title(t('Signed changes','التغييرات الموقّعة'))}${vlabel(version())}</div>
    ${prior().length?h`<form id="compare" class="actions">${versionSelector()}
      <button type="submit" class="primary">${t('Compare copies','مقارنة النسختين')}</button>
      <button type="button" data-page="verify">${ic('shield',16)} ${t('Verify both','تحقّق من النسختين')}</button></form>`:
      h`<p>${t('Select the later edition first.','اختر النسخة الأحدث أولاً.')}</p>
      <button type="button" data-later>${t('Open latest shared copy','فتح أحدث نسخة مشتركة')}</button>`}
    <div aria-live="polite" id="comparison">${diff&&comparison(diff)}</div>
    </section>`)
  const form=$('#compare')
  if(form)form.onsubmit=e=>{e.preventDefault();earlier=Number(form.elements.earlier.value);act(compareVersions)}
}
async function compareVersions(){
  const result=await api('changes',{version:version(),compare_to:earlier})
  if(closed)return
  diff=result
  content($('#comparison'),comparison(diff))
}



function bytes(hex){
  if(!/^(?:[0-9a-f]{2})+$/i.test(hex))throw Error('encoding')
  return Uint8Array.from(hex.match(/../g),pair=>parseInt(pair,16))
}
async function sha(buffer){
  const digest=await crypto.subtle.digest('SHA-256',buffer)
  return Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')
}
function stable(value){
  if(!value||typeof value!=='object')return JSON.stringify(value)
  if(Array.isArray(value))return '['+value.map(stable).join(',')+']'
  return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+stable(value[k])).join(',')+'}'
}
async function localCheck(envelope,expected){
  const p=envelope.proof
  const raw=Uint8Array.from(atob(envelope.data),x=>x.charCodeAt(0))
  const pub=bytes(p.public_key_hex)
  const hash=await sha(raw),fingerprint=await sha(pub)
  if(p.algorithm!=='Ed25519'||hash!==p.payload_sha256||hash!==expected||pub.length!==32)throw Error('hash')
  const algorithm={name:'Ed25519'}
  const key=await crypto.subtle.importKey('raw',pub,algorithm,false,['verify'])
  if(!await crypto.subtle.verify(algorithm,key,bytes(p.signature_hex),raw))throw Error('signature')
  return {fingerprint,hash,content:JSON.parse(new TextDecoder().decode(raw))}
}
async function checkPacket(packet,n){
  const integrity=packet.integrity
  let checked='unsupported',extra=null
  const trusted=pin?pin===integrity.key_sha256:null
  if(globalThis.crypto?.subtle){
    try{
      const r=await localCheck(packet.reader,integrity.copy_sha256)
      if(r.fingerprint!==integrity.key_sha256||r.content.version!==n||r.content.case_id!==state.grant.case_id||
         r.content.scope!==(state.grant.role==='chamber'?'chamber':'origin')||
         (n===version()&&stable(r.content)!==stable(data.copy)))throw Error('source')
      if(packet.supplement){
        const x=await localCheck(packet.supplement,packet.supplement.proof.payload_sha256)
        if(x.content.source_copy_sha256!==r.hash||x.content.source_key_sha256!==r.fingerprint||
           x.content.edition!==n||x.content.scope!==state.grant.role||stable(x.content.shared.copy)!==stable(r.content)||
           (n===version()&&stable(x.content.shared)!==stable(data)))throw Error('supplement')
        extra=x.fingerprint
      }else if(state.grant.role!=='chamber')throw Error('missing')
      checked='ok'
    }catch(ex){if(ex.name!=='NotSupportedError')checked='failed'}
  }
  return {n,checked,packet,extra,trusted}
}

function proofCard(check){
  const {n,packet,checked,extra,trusted}=check
  const i=packet.integrity
  const passed=checked==='ok'
  return h`<section class="panel proof">
    <div class="rv-row"><h3>${vlabel(n)} · ${date(i.issued_at,true)}</h3>
      ${tag(passed?t('Verified in browser','تحقّق المتصفح'):checked==='failed'?t('Check failed','فشل التحقق'):t('Browser check unavailable','فحص المتصفح غير متاح'),passed?'':'stop')}</div>
    <p>${t('The server checked the signed decision record, PDF and scoped reader files.',
      'فحص الخادم سجل القرار الموقّع وملف PDF وملفات العرض المحددة.')}</p>
    <p>${passed?t('This browser separately verified the portable copy with its included Ed25519 public key.',
        'تحقق المتصفح بصورة مستقلة من النسخة المحمولة باستخدام مفتاح Ed25519 العام المرفق.'):
      checked==='failed'?t('Do not rely on this copy. Compare the source and trusted key.',
         'لا تعتمد على هذه النسخة. افحص المصدر والمفتاح الموثوق.'):
      t('Use an Ed25519-capable browser or an independent offline verifier.',
        'استخدم متصفحاً يدعم Ed25519 أو أداة تحقق مستقلة دون اتصال.')}</p>
    <small>${t('Copy hash','بصمة النسخة')} · SHA-256</small>
    <code dir="ltr">${i.copy_sha256}</code>
    <small>${t('Original signing key','مفتاح التوقيع الأصلي')} · SHA-256</small>
    <code dir="ltr">${i.key_sha256}</code>
    <p>${i.key_mode==='ephemeral_demo'?t('Temporary demonstration key','مفتاح محاكاة مؤقت'):
        i.key_mode==='local_demo'?t('Local demonstration key','مفتاح محاكاة محلي'):i.key_mode}
      · ${i.matches_running_key?t('Matches this service','مطابق لهذه الخدمة'):t('Different service key','مفتاح خدمة مختلف')}</p>
    ${trusted===false&&h`<p class="rv-alert">${t('Trusted fingerprint mismatch. Do not rely on this copy.',
        'البصمة الموثوقة غير مطابقة. لا تعتمد على هذه النسخة.')}</p>`}
    ${trusted===true&&passed&&tag(t('Matches supplied fingerprint','مطابق للبصمة المدخلة'))}
    ${extra&&complete(t('Supplemental disclosure','الإفصاح الإضافي'),h`<p>${t('The additional fields are derived from the signed record. A separate signature at retrieval binds them to this copy.',
      'الحقول الإضافية مستمدة من السجل الموقّع. يربطها توقيع مستقل وقت الاسترجاع بهذه النسخة.')}</p><code dir="ltr">${extra}</code>`)}
    <div class="actions">
      <button type="button" data-copy="${n}">${ic('download',17)} ${t('Signed copy','النسخة الموقّعة')}</button>
      ${packet.supplement&&h`<button type="button" data-extra="${n}">${t('Supplement proof','إثبات الإفصاح')}</button>`}
    </div></section>`
}

function verifyPanel(){
  content(root,h`<section class="panel">
    ${title(t('Verify the shared editions','تحقّق من النسخ المشتركة'))}
    <p>${t('Check each original signature in this browser. Compare the key fingerprint through a trusted independent channel. The signature covers integrity only.',
        'افحص كل توقيع أصلي في المتصفح. قارن بصمة المفتاح عبر قناة مستقلة موثوقة. يثبت التوقيع سلامة المحتوى فقط.')}</p>
    <form class="verify-form" id="verify-form">
      <label>${t('Trusted key fingerprint (optional)','بصمة مفتاح موثوق (اختيارية)')}
        <input name="fingerprint" autocomplete="off" dir="ltr" value="${pin}" pattern="[a-fA-F0-9]{64}" maxlength="64"
          placeholder="SHA-256 · 64 hex"></label>
      <button type="submit" class="primary">${ic('shield',17)} ${t('Verify all','تحقق من الكل')} · ${state.grant.versions.length}</button>
    </form>
    <p class="rv-muted">${t('A downloaded copy remains accessible after revocation. Protect your files.',
      'تظل الملفات المنزّلة متاحة بعد إلغاء الوصول. احرص على حمايتها.')}
      <a href="/reviewer" target="_blank" rel="noopener noreferrer">${t('Open the separate file reader','افتح قارئ الملفات المستقل')}</a></p>
    </section>
    <div id="results" class="cols" aria-live="polite">${proof?.map(proofCard)}</div>`)
  $('#verify-form').onsubmit=e=>{
    e.preventDefault();pin=e.target.elements.fingerprint.value.toLowerCase()
    act(async()=>{
      const rows=[]
      content($('#results'),t('Checking each signed copy…','جارٍ فحص كل نسخة موقّعة…'))
      try{
        for(const n of state.grant.versions){
          const packet=await api('verify',{version:n})
          if(closed)return
          rows.push(await checkPacket(packet,n))
        }
        if(closed)return
        proof=rows
        content($('#results'),h`${rows.map(proofCard)}`)
        $('#results').scrollIntoView({block:'nearest'})
      }catch(ex){if(!closed)content($('#results'),'');throw ex}
    })
  }
}



function findingPanel(){
  const copy=data.copy
  const suggested=copy.checks.find(row=>row.id===(copy.materials?'materials':current()?.is_focus?'declaration':'production'))||copy.checks[0]
  const latestEdition=version()===Math.max(...state.grant.versions)
  content(root,h`<div class="cols"><section class="panel">
      ${title(t('Record a finding','سجّل ملاحظة'))}
      ${state.grant.challenge?h`
      <p>${t('A finding goes to the exporter for review. It does not reopen or edit their shipment. Only the exporter may authorise a correction.',
        'تصل الملاحظة إلى المصدّر للمراجعة. لا تفتح الشحنة أو تعدّلها. المصدّر وحده يُجيز التصحيح.')}</p>
      <form id="finding" class="rv-form">
        <label>${t('Signed check','الحقل الموقّع')} · ${vlabel(version())}
          <select name="item">${copy.checks.map(r=>h`<option value="${r.id}" ${r.id===suggested.id&&h`selected`}>
              ${local(r.title)}</option>`)}</select></label>
        <div id="observed"></div>
        <label>${t('Decision','القرار')}<select name="decision">
          ${latestEdition&&h`<option value="request_evidence">${t('Request evidence','طلب إثبات')}</option>
          <option value="dispute">${t('Dispute this check','الاعتراض على هذا الحقل')}</option>`}
          <option value="satisfied">${t('No further question','لا استفسار إضافي')}</option>
        </select></label>
        <div id="responds" hidden></div>
        <label>${t('What did you find?','ماذا وجدت؟')}
          <textarea dir="auto" name="note" required minlength="3" maxlength="500" rows="4"
            placeholder="${t('Describe the discrepancy or evidence needed. No credentials or links.',
               'صف التعارض أو الدليل المطلوب. لا تدرج أسرار الوصول أو الروابط.')}"></textarea>
        </label>
        <label class="rv-check"><input type="checkbox" name="confirmed" required>
          ${t('Record this finding against the selected signed copy. It is a private review only.',
             'تسجيل الملاحظة على النسخة الموقّعة المحددة. هذه مراجعة خاصة فقط.')}</label>
        <div class="actions"><button type="submit" class="primary">${t('Record finding','تسجيل الملاحظة')}</button></div>
      </form>`:h`<p>${t('This invitation permits inspection only. Ask the exporter for a new invitation with permission to record findings.',
        'هذه الدعوة تتيح الفحص فقط. اطلب من المصدّر دعوة جديدة تسمح بتسجيل الملاحظات.')}</p>`}
    </section>
    <section class="panel" id="findings">
      <div class="rv-row">${title(t('Your findings','ملاحظاتك'))} ${tag(String(state.requests.length),'quiet')}</div>
      <p class="rv-muted">${t('Only findings under this invitation are shown. Revisions appear once the exporter shares them.',
        'تظهر ملاحظات هذه الدعوة فقط. تظهر التعديلات عندما يشاركها المصدّر.')}</p>
      <div class="rv-timeline">${state.requests.map(r=>h`<div>
        <div class="rv-row"><strong>${decision(r.decision)}</strong>${tag(vlabel(r.version))}</div>
        ${r.reviewed_version&&h`<p>${t('No further question after review of','لا استفسار إضافي بعد مراجعة')} ${vlabel(r.reviewed_version)}</p>`}
        ${r.responds_to&&h`<p>${t('Addresses finding','متابعة الملاحظة')} ${fixed(r.responds_to.slice(0,8))}</p>`}
        <p>${local(copy.checks.find(row=>row.id===r.item)?.title)||r.item} ${r.line_id&&fixed(r.line_id)}</p>
        <p dir="auto">${r.note}</p>
        <div class="rv-muted">${date(r.created,true)} · ${fixed(r.id.slice(0,8))}</div>
        ${r.returned_version&&h`<button type="button" data-returned="${r.returned_version}" data-prev="${r.version}">
          ${t('Compare with','قارن مع')} ${vlabel(r.returned_version)}</button>`}
      </div>`)}</div>
    </section></div>`)
  const form=$('#finding')
  if(!form)return
  const followUp=()=>{
    const values=new FormData(form),item=values.get('item')
    const line=item==='declaration'?copy.change?.line:values.get('target')||null
    const options=state.requests.filter(r=>r.version<version()&&r.item===item&&r.line_id===line&&
      r.decision!=='satisfied'&&!r.answered_by)
    const area=$('#responds')
    area.hidden=!(latestEdition&&values.get('decision')==='satisfied'&&options.length)
    content(area,area.hidden?'':h`<label>${t('Close a previous finding?','إغلاق ملاحظة سابقة؟')}
      <select name="responds_to"><option value="">${t('Leave earlier findings unchanged','اترك الملاحظات السابقة دون تغيير')}</option>
        ${options.map(r=>h`<option value="${r.id}">v${r.version} · ${r.id.slice(0,8)} · ${r.note.slice(0,55)}</option>`)}
      </select></label>`)
  }
  const observed=()=>{
    const field=copy.checks.find(r=>r.id===form.elements.namedItem('item').value)
    const line=field.id==='declaration'?copy.change?.line:null
    content($('#observed'),h`<div class="rv-citation">
      <strong>${line&&fixed(line)} ${field.value!=null?format(field.value):kind(field.status)}</strong>
      <p>${local(field.hint)}</p>
      ${['production','materials'].includes(field.id)&&inputSelector('target',!!copy.materials)}
      ${field.id==='materials'&&h`<p>${t('Ask the exporter for a bill reference and page. Your note goes only to the exporter. No supplier is contacted.',
        'اطلب من المصدّر مرجع قائمة المواد ورقم الصفحة. تصل ملاحظتك إلى المصدّر فقط. لن يُتواصل مع أي مورّد.')}</p>`}
      ${line&&data.materials?.find(r=>r.line_id===line)?.evidence?.lots&&h`<p class="rv-alert">
        ${t('A finding concerns the whole material line. Specify the lot number and source in your note. A previous calculation does not limit the scope of the finding.',
           'تتعلّق الملاحظة بالبند كاملاً. اذكر رقم الدفعة والمصدر في ملاحظتك. لا يحدّ الاختبار السابق من نطاق الملاحظة.')}</p>`}
      ${line&&h`<small>${t('Only this supplier input is selected. The exporter will see your note. Suppliers receive a separate evidence question.',
        'اختير مدخل المورد هذا فقط. يطّلع المصدّر على ملاحظتك. يتلقى الموردون سؤال إثبات منفصلاً.')}</small>`}
    </div>`)
    if(form.elements.target)form.elements.namedItem('target').onchange=followUp
    followUp()
  }
  observed()
  form.elements.namedItem('item').onchange=observed
  form.elements.decision.onchange=followUp
  form.oninput=e=>{if(e.target.name!=='confirmed')form.elements.confirmed.checked=false;requestId=null}
  form.onsubmit=e=>{
    e.preventDefault()
    const values=new FormData(form)
    const item=values.get('item')
    const line=item==='declaration'?copy.change?.line:values.get('target')||null
    requestId ||= crypto.randomUUID()
    const payload={version:version(),copy_sha256:data.integrity.copy_sha256,event_id:requestId,
      decision:values.get('decision'),item,note:values.get('note'),...(line?{line_id:line}:{}),
      ...(values.get('responds_to')?{responds_to:values.get('responds_to')}:{})}
    act(async()=>{
      const response=await api('determine',payload)
      if(closed)return
      requestId=null
      state.requests=[response.request,...state.requests.filter(r=>r.id!==response.request.id)
        .map(r=>r.id===response.request.responds_to?{...r,reviewed_version:version(),answered_by:response.request.id}:r)]
      render()
      $('#findings').scrollIntoView({block:'nearest'})
    })
  }
}

function render(){
  if(closed||!state||!data)return
  hero();announce();tabs();section()
  const panels={ask:askPanel,sources:sourcesPanel,trial:testPanel,compare:comparePanel,verify:verifyPanel,finding:findingPanel}
  panels[page]()
}
$('#language').onclick=()=>{
  if(busy)return
  translate(t('ar','en'))
  render()
}
$('#leave').onclick=()=>end()
$('#nav').onclick=e=>{
  const target=e.target.closest('[data-page]')
  if(target)goPage(target.dataset.page)
}
root.onclick=e=>{
  const button=e.target.closest('button')
  if(!button||busy||closed||!data)return
  const a=button.dataset
  if(a.page)goPage(a.page)
  if(a.ask)ask(suggestions().find(([id])=>id===a.ask)[2])
  if(a.cite!=null||a.resetSource!=null){
    latest=a.cite==null?null:Number(a.cite)
    content($('#basis'),answerSource())
    $('#basis').focus({preventScroll:true})
    $('#basis').scrollIntoView({block:'nearest'})
  }
  if(a.later!=null)act(()=>load(Math.max(...state.grant.versions),'compare'))
  if(a.returned)act(async()=>{
    if(Number(a.returned)!==version())await load(Number(a.returned))
    earlier=Number(a.prev)
    page='compare';diff=null;render()
    await compareVersions()
  })
  if(a.draft!=null)act(async()=>{
    const document=await api('draft',{version:version()})
    if(!closed)save('review-draft-v'+version()+'.json',document)
  })
  if(a.copy||a.extra){
    const n=Number(a.copy||a.extra)
    const row=proof.find(x=>x.n===n)
    if(row)save((a.copy?'review-copy-v':'review-supplement-v')+n+'.json',a.copy?row.packet.reader:row.packet.supplement)
  }
}
document.addEventListener('visibilitychange',()=>{
  if(closed)return
  if(document.hidden)document.body.classList.add('locked')
  else checkAccess(true)
})
window.addEventListener('pagehide',()=>end())
window.addEventListener('hashchange',()=>{
  if(/^#[A-Za-z0-9_-]{43}$/.test(location.hash))location.reload()
})
$('.skip').onclick=e=>{e.preventDefault();$('#content').focus()}
async function boot(){
  if(!credential){end('missing');return}
  try{
    setGrant(await api())
    if(closed)return
    await load(Math.max(...state.grant.versions))
    if(!closed)pollTimer=setTimeout(checkAccess,10000)
  }catch{if(!closed)end('offline')}
}
boot()
