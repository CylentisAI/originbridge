/* These calls use the same MCP endpoint as an external client. No access
   tokens, supplier conversations or durable exporter state are used here. */
import {h,$,t,rtl,pct,ic} from './ui.js'

const lang=new URLSearchParams(location.search).get('lang')==='ar'?'ar':'en'
document.documentElement.lang=lang
document.documentElement.dir=rtl()?'rtl':'ltr'
const ui=$('#protocol')
const pretty=x=>JSON.stringify(x,null,2)
const raw=x=>h`<pre dir="ltr" tabindex="0">${pretty(x)}</pre>`
const action=(id,label,primary=true)=>h`<button data-do="${id}" class="${primary?'primary':''}">${label}</button>`
const scope=()=>t('A draft signature records the exact model inputs and decision. It grants no filing authority, origin certificate or customs approval.',
 'يوثّق توقيع المسودة مدخلات النموذج والقرار بدقة. ولا يمنح صلاحية تقديم طلب أو شهادة منشأ أو موافقة جمركية.')
const explain=()=>t('Open the request log to see exactly what went through the MCP endpoint. All figures below are for a sample shipment.',
 'افتح سجل الطلبات لمشاهدة ما عالجته الواجهة. جميع القيم أدناه لشحنة تجريبية.')
const samples={
  find_uae_suppliers:{corridor:'UAE-IN',category:'cosmetic_packaging',hs_code:'392330',limit:5},
  inspect_schedule:{corridor:'UAE-CL',hs_code:'84818090',on:'2026-12-29',value:650000},
  triage_hs_code:{corridor:'UAE-IN',product_description:'skin serum'},
  stress_test_origin_drift:{scenario_id:'skincare_india',fx_shock_pct:10}
}
const SIGN='sign_openorigin_dossier',VERIFY='verify_openorigin_receipt'
const method='tools/call'
let id=0,journal=[],running=false
let catalog,files,hello,announce,trial={}
async function request(path,body=null){
  const res=await fetch(path,{credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(40000),
    ...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})})
  if(!res.ok)throw new Error(t('Request could not be completed. Check the local service.','تعذّر إتمام الطلب. تحقق من الخدمة المحلية.'))
  return res.status===202?null:await res.json()
}
async function rpc(methodName,params={}){
  const sent={jsonrpc:'2.0',method:methodName,params}
  if(!methodName.startsWith('notifications/'))sent.id=++id
  const message=await request('/mcp',sent)
  journal=[{sent,message},...journal].slice(0,14)
  if($('#api-trace'))renderLog()
  if(!sent.id)return null
  if(!message||message.id!==sent.id||message.jsonrpc!=='2.0')throw new Error(t('Unexpected tool response.','استجابة غير متوقعة من الأداة.'))
  if(message.error)throw new Error(message.error.message)
  if(message.result?.isError)throw new Error(t('The tool returned an error.','تعذّر تنفيذ الأداة.'))
  return message.result
}
const call=async(name,args)=>(await rpc(method,{name,arguments:args})).structuredContent
function renderLog(){
 const panel=$('#api-trace')
 panel.innerHTML=String(h`<span class="eyebrow" dir="ltr">POST /mcp · JSON-RPC</span>
   <h2>${t('Request log','سجل الطلبات')}</h2>
   <p class="muted">${t('Last 14 exchanges in this tab, newest first. Reload to clear.','آخر ١٤ عملية في علامة التبويب هذه، الأحدث أولاً. أعد التحميل للمسح.')}</p>
   ${journal.map(({sent,message},i)=>h`<details data-log="${i}">
     <summary><bdi dir="ltr">${sent.id??'•'} · ${sent.method} ${sent.params?.name||sent.params?.uri||''}</bdi></summary>
     <div></div></details>`)}`)
 for(const node of panel.querySelectorAll('details'))node.ontoggle=()=>{
   if(!node.open)return
   const item=journal[Number(node.dataset.log)]
   $('div',node).innerHTML=String(h`<strong>${t('Request','الطلب')}</strong>${raw(item.sent)}
     <strong>${t('Response','الاستجابة')}</strong>${item.message?raw(item.message):'202 Accepted'}`)
 }
}
function asProof(item){
 return {dossier_text:item.dossier_text,public_key_hex:item.public_key_hex,
    receipt:item.receipt,expected_bom_sha256:item.receipt.bom_sha256}
}
function tools(){
 const read=catalog.tools.filter(x=>x.name!==SIGN)
 return h`<section class="card" id="tools"><span class="eyebrow">${t('Read-only tools','أدوات للقراءة فقط')}</span>
     <h2>${t('Try a request','جرّب طلباً')}</h2>
     <p class="muted"><bdi>${hello.serverInfo.name}</bdi> · ${hello.protocolVersion}</p>
     <p>${t(catalog.tools.length+' tools including draft signing · '+files.resources.length+' resources',
      catalog.tools.length+' أداة تشمل توقيع المسودة · '+files.resources.length+' موارد')}</p>
     <label>${t('Method or resource','الطريقة أو المورد')}
       <select dir="ltr" id="rpc-method">
        <optgroup label="tools/call">${read.map(x=>h`<option value="${x.name}" ${x.name==='find_uae_suppliers'&&h`selected`}>${x.name}</option>`)}</optgroup>
        <optgroup label="resources/read">${files.resources.map(x=>h`<option value="${x.uri}">${x.uri}</option>`)}</optgroup>
       </select>
     </label>
     <p dir="auto" class="muted" id="details"></p>
     <label id="arg-label">${t('Arguments · sample data only','المعاملات · بيانات تجريبية فقط')}
       <textarea id="args" dir="ltr" spellcheck="false" autocomplete="off" maxlength="480000"></textarea>
     </label>
     <div class="actions">${action('run',t('Run request','تنفيذ الطلب'))}
      ${action('restore',t('Restore example','استعادة المثال'),false)}</div>
     <p id="tool-status" role="status"></p>
     <pre dir="ltr" id="reply" tabindex="0"></pre>
     <details><summary>${t('Connection settings','إعدادات الاتصال')}</summary>
      ${raw({mcpServers:{'originbridge-uae-cepa':{url:location.origin+'/mcp',transport:'streamable-http'}}})}
      <p>${t('A reviewer needs a separate, scope-limited grant. Keep that token in the client’s private headers. Never paste tokens into this page.',
      'يحتاج المراجع إلى صلاحية منفصلة محدودة النطاق. احفظ الرمز في ترويسات العميل الخاصة. ولا تلصق رموز الدخول هنا.')}</p>
     </details>
     <details><summary>${t('Input schema','بنية المدخلات')}</summary><div id="schema"></div></details>
     <a href="/docs">${t('Open the API reference','افتح مرجع الواجهة')} ${ic('arrow',16)}</a></section>`
}
function updateExample(){
 const name=$('#rpc-method').value,def=catalog.tools.find(x=>x.name===name)
 $('#details').textContent=def?.description||files.resources.find(x=>x.uri===name)?.name||''
 $('#arg-label').hidden=!def
 const needProof=name===VERIFY
 $('#args').value=def?pretty(needProof?(trial.signed?asProof(trial.signed):{dossier_text:'',receipt:{},public_key_hex:''}):
   samples[name]||{scenario_id:'skincare_india'}):''
 $('#schema').innerHTML=String(raw(def?.inputSchema||{uri:name}))
 $('#reply').textContent=''
 $('#tool-status').textContent=needProof&&!trial.signed?t('First sign the sample or provide a complete receipt bundle.','وقّع العينة أولاً أو قدّم حزمة الإيصال الكاملة.'):''
}
async function runMethod(){
 const name=$('#rpc-method').value
 $('#reply').textContent=$('#tool-status').textContent=''
 let answer
 if(catalog.tools.some(x=>x.name===name&&x.name!==SIGN)){
   let data
   try{data=JSON.parse($('#args').value)}
   catch{throw new Error(t('Check the argument JSON.','تحقق من صيغة JSON للمعاملات.'))}
   answer=await call(name,data)
 }else if(files.resources.some(x=>x.uri===name)){
   const record=(await rpc('resources/read',{uri:name})).contents[0]
   answer=JSON.parse(record.text)
 }else throw new Error(t('Choose a read-only tool.','اختر أداة للقراءة فقط.'))
 $('#tool-status').textContent=t('Response received. Inspect the values below.','وصل الرد. راجع القيم أدناه.')
 $('#reply').textContent=pretty(answer)
}
function steps(){
 const {before,after,signed,verified,changed,reason}=trial
 const step=(title,body,controls)=>h`<li><div><h3>${title}</h3><p>${body}</p>
        ${controls&&h`<div class="actions">${controls}</div>`}</div></li>`
 const measure=v=>h`<strong>${pct(v.best_rvc_pct)}</strong> · <bdi>${v.status}</bdi>`
 const ready=after?.status==='QUALIFIES'&&announce.local_drafts
 const area=$('#draft-demo')
 area.innerHTML=String(h`<span class="eyebrow">${t('Local example · Dubai to Mumbai','مثال محلي · دبي إلى مومباي')}</span>
   <h2>${t('Can the same receipt survive a change?','هل يظل الإيصال صالحاً بعد التعديل؟')}</h2>
   <p class="muted">${scope()}</p>
   <ol id="timeline">
    ${step(t('Check the original materials','فحص المواد الأصلية'),
       before?measure(before):t('Check the serum against the Indian import schedule. No case is created.','افحص السيروم وفق جدول الاستيراد الهندي دون إنشاء معاملة.'),
       !before&&action('before',t('Run origin check','فحص المنشأ')))}
    ${before&&step(t('Recalculate the first substitution','إعادة احتساب البديل الأول'),
       after?measure(after):before.swap_plans?.length?h`<bdi>${before.swap_plans[0].summary||before.swap_plans[0].plan_id}</bdi>`:
          t('No supported change was found.','لم يُعثر على بديل مدعوم.'),
       !after&&before.swap_plans?.length>0&&action('after',t('Model the switch','محاكاة الاستبدال')))}
    ${after&&step(t('Sign the revised draft','توقيع المسودة المعدلة'),signed?
        t('Signed with the separate OpenOrigin planning key.','وُقّعت بمفتاح تخطيط مستقل.'):reason||(!announce.local_drafts?
        t('Draft signing requires an authorised client on this installation.','يلزم عميل مفوّض للتوقيع على هذا الخادم.'):
        ready?t('Record the exact bill of materials and the model decision under the local exercise label.','سجّل قائمة المواد الدقيقة وقرار النموذج تحت اسم المحاكاة المحلية.'):
        t('The revised model does not pass. Signing is on hold.','لم ينجح النموذج المعدل. التوقيع معلّق.')),
       !signed&&ready&&action('sign',t('Sign sample draft','توقيع مسودة العينة')))}
    ${signed&&step(t('Verify the signed bytes','التحقق من البيانات الموقّعة'),
       t('Test a copy with one extra character. The original stays unchanged.','اختبر نسخة بحرف إضافي واحد. تبقى النسخة الأصلية دون تغيير.'),
       [action('verify',t('Check original','فحص الأصل')),action('alter',t('Test changed copy','فحص نسخة معدّلة'),false)])}
   </ol>
   ${signed&&h`<div id="proof"><span class="eyebrow">${t('Signed dossier · SHA-256','الملف الموقّع · SHA-256')}</span>
     <code>${signed.receipt.dossier_sha256}</code>
     <details><summary>${t('Receipt and public key','الإيصال والمفتاح العام')}</summary>
      ${raw({receipt:signed.receipt,public_key_hex:signed.public_key_hex})}</details>
     ${action('download',t('Download proof','تنزيل إثبات السلامة'),false)}</div>`}
   ${verified&&h`<div role="status" id="attest" data-valid="${String(verified.valid)}" class="${verified.valid&&verified.matches_running_key?'':'held'}">
     <h3>${verified.valid&&verified.matches_running_key?t('Signature matches the running key','يتطابق التوقيع مع المفتاح الحالي'):
       verified.valid?t('Different signing key','مفتاح توقيع مختلف'):
       t('Integrity check failed','فشل فحص السلامة')}</h3>
     ${changed?t('Changed copy','النسخة المعدّلة'):t('Original','الأصل')}
     ${verified.reasons.map(x=>h`<p dir="auto">${x}</p>`)}
     <p>${t('Verify the public key fingerprint separately. No PDF was checked.','تحقّق من بصمة المفتاح العام بشكل مستقل. لم يتم فحص ملف PDF.')}</p>
     </div>`}
    ${before&&h`<div class="actions">${action('clear',t('Start again','البدء من جديد'),false)}</div>`}`)
}

async function runDemo(key){
 if(key==='clear'){trial={};updateExample();steps();return}
 if(key==='before'){
   const original=(await request('/api/scenarios')).scenarios.find(x=>x.id==='skincare_india')
   if(!original)throw new Error(t('Sample unavailable.','العينة غير متاحة.'))
   const before=await call('check_cepa_origin',{basis:'schedule',shipment:original.shipment})
   trial={before:before.schedule_verdict,original:original.shipment}
 }else if(key==='after'){
   const plan=trial.before.swap_plans[0].plan_id
   const revised=await request('/api/apply-swap',{shipment:trial.original,plan_id:plan})
   const check=await call('check_cepa_origin',{basis:'schedule',shipment:revised.shipment})
   trial={before:trial.before,after:check.schedule_verdict,revised:revised.shipment}
 }else if(key==='sign'){
   if(!announce.local_drafts)return
   const x=await call(SIGN,{basis:'schedule',reviewer_name:'Offline exercise',
           expected_bom_sha256:trial.after.bom_sha256,shipment:trial.revised})
   if(!x.signed)trial.reason=x.reason
   else{trial.signed=x;if($('#rpc-method').value===VERIFY)updateExample()}
 }else if(key==='verify'||key==='alter'){
   const item=asProof(trial.signed)
   if(key==='alter')item.dossier_text+='X'
   trial.verified=undefined
   trial.changed=key==='alter'
   steps()
   trial.verified=await call(VERIFY,item)
 }else if(key==='download'){
   const a=document.createElement('a')
   a.download='OpenOrigin-planning-draft.json'
   a.href=URL.createObjectURL(new Blob([pretty(asProof(trial.signed))],{type:'application/json'}))
   a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),60000)
   return
 }
 steps()
 const focus=$('#attest')||$('#timeline li:last-child')||$('#draft-demo')
 focus.setAttribute('tabindex','-1')
 focus.focus({preventScroll:true})
 focus.scrollIntoView({block:'nearest'})
}
function busy(active){
 running=active
 for(const button of ui.querySelectorAll('button,input,textarea,select'))button.disabled=active
 ui.setAttribute('aria-busy',String(active))
}
function warn(message){
 const alert=$('#protocol-error')
 alert.textContent=message
 alert.scrollIntoView({block:'nearest'})
}
async function init(){
 $('#bar').innerHTML=String(h`<a class="brand" href="/?lang=${lang}" dir="ltr"><img src="/static/logo.svg" width="32" height="32" alt="">OriginBridge</a>
   <a href="/operations?tab=studio&lang=${lang}">${t('Live exercise','التجربة التفاعلية')}</a>
   <a href="/workspace">${t('Planning workspace','مساحة التخطيط')}</a>
   <a href="?lang=${t('ar','en')}" lang="${t('ar','en')}">${t('العربية','English')}</a>`)
 try{
   hello=await rpc('initialize',{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'OriginBridge Workbench',version:'1.0'}})
   await rpc('notifications/initialized')
   ;[announce,catalog,files]=await Promise.all([request('/api/mcp'),rpc('tools/list'),rpc('resources/list')])
   ui.innerHTML=String(h`<span class="eyebrow">OpenOrigin · MCP</span>
     <h1>${t('Tools and signatures','الأدوات والتوقيعات')}</h1>
     <p>${explain()}</p>
     <div role="alert" id="protocol-error"></div>
     <div class="cols"><div id="draft-demo" class="card"></div>${tools()}</div>
     <section id="api-trace" class="card"></section>`)
   steps()
   updateExample()
   renderLog()
   $('#rpc-method').onchange=updateExample
   ui.onclick=async e=>{
      const k=e.target.closest('[data-do]')?.dataset.do
      if(!k||running)return
      busy(true)
      $('#protocol-error').textContent=''
      try{
        if(k==='run')await runMethod()
        else if(k==='restore')updateExample()
        else await runDemo(k)
      }catch(err){
        warn(err.message||t('Retry the request.','أعد المحاولة.'))
      }finally{busy(false)}
   }
 }catch{
   ui.innerHTML=String(h`<h1>OpenOrigin</h1><p role="alert">${t('The tool service did not answer.','لم تستجب خدمة الأدوات.')}</p>
      <a href="?lang=${lang}">${t('Try again','أعد المحاولة')}</a>`)
 }finally{busy(false)}
}
await init()
