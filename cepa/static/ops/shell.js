import {h, $, t, rtl, date} from '../ui.js'
import {icon} from '../channel-view.js'
import {accountDialog} from './session.js'

const params=()=>new URLSearchParams(location.search)
let generation=0, state, busy=false, timer, request, pending, changed=false, rendering=false
const sections={
  today:['My shipments','شحناتي','list'],
  negotiate:['Supplier talks','مفاوضات الموردين','chat'],
  margin:['Buyer terms','شروط المشتري','calc'],
  review:['Review & repair','المراجعة والتصحيح','shield'],
  outcomes:['Actual results','النتائج الفعلية','certificate'],
  products:['Origin passports','جوازات المنشأ','book'],
  invest:['Make or source','التصنيع أو الشراء','box'],
  intelligence:['Shared demand','الطلب المشترك','world'],
  markets:['Tariff explorer','التعرفة والأسواق','search'],
  suppliers:['Supplier directory','دليل الموردين','user'],
  studio:['Live exercise','التجربة التفاعلية','play']
}
const text=x=>t(x[0],x[1])
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
function language(lang){
  document.documentElement.lang=lang==='ar'?'ar':'en'
  document.documentElement.dir=rtl()?'rtl':'ltr'
  $('.skip').textContent=t('Skip to content','انتقل إلى المحتوى')
}
language(params().get('lang'))
const lang=()=>document.documentElement.lang
function href(tab,key=state?.case?.case_id){
  const s=new URLSearchParams({lang:lang()})
  if(key)s.set('case',key)
  if(tab==='markets'||tab==='suppliers'){
    if(tab===state?.tab && key===state?.case?.case_id){
      for(const field of ['market','hs','date','offset','product','supplier']){
        if(params().has(field))s.set(field,params().get(field))
      }
    }
    return '/markets?'+s+(tab==='suppliers'?'#suppliers':'')
  }
  if(Object.hasOwn(sections,tab)){
    s.set('tab',tab)
    return '/operations?'+s
  }
  const page={desk:'/desk',whatsapp:'/whatsapp',workspace:'/workspace',reader:'/reviewer'}[tab]
  if(!page)throw new Error('Unknown workspace')
  return page+'?'+s+(tab==='suppliers'?'#suppliers':'')
}
function notice(msg,error=false){
  const el=$('#notice')
  const close=el.querySelector('button')
  close.setAttribute('aria-label',t('Dismiss notification','إغلاق التنبيه'))
  close.onclick=()=>notice('')
  el.dataset.error=String(error);el.hidden=!msg
  el.querySelector('span').textContent=msg
  clearTimeout(timer)
  if(msg)timer=setTimeout(()=>{
    if(!el.contains(document.activeElement))el.hidden=true
  },error?11500:5500)
}
window.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!e.defaultPrevented&&!$('#notice').hidden&&!$('dialog[open]'))notice('')
})
function showError(error){
  if(error?.name==='AbortError')return
  notice(error?.message||t('Please try again.','حاول مجدداً.'),true)
}
window.addEventListener('unhandledrejection',e=>showError(e.reason))
async function api(path,body,signal){
  const isForm=body instanceof FormData
  const response=await fetch('/api/cases/ops/'+path,{
    headers:body&&!isForm?{'Content-Type':'application/json'}:{},
    method:body?'POST':'GET',body:isForm?body:body?JSON.stringify(body):undefined,credentials:'same-origin',
    cache:'no-store',signal:signal||AbortSignal.timeout(105000)
  })
  const result=await response.json().catch(()=>null)
  if(!response.ok||!result){
    if(response.status===409)markChanged()
    if(response.status===404&&path.startsWith('state?')&&params().has('case')){
      throw new Error(t('This case is unavailable here. Open your active workspace.','الشحنة غير متاحة هنا. افتح مساحة العمل الحالية.'))
    }
    const err=new Error(typeof result?.detail==='string'?result.detail:
      t('Check the fields and try again.','راجع الحقول وحاول من جديد.'))
    err.status=response.status
    throw err
  }
  return result
}
function markChanged(){
  if(changed)return
  changed=true
  const el=$('#changed')
  el.innerHTML=String(h`<span>${t('An update arrived. Refresh before making a decision.','يوجد تحديث. أعد التحميل قبل اتخاذ قرار.')}</span>
    <button type="button">${t('Review update','عرض التحديث')}</button>`)
  el.hidden=false
  el.querySelector('button').onclick=()=>load()
}
async function act(action,payload={},section=state){
  if(busy)throw new Error(t('Wait for the previous decision.','انتظر اكتمال القرار السابق.'))
  if(section!==state||changed)throw new Error(t('Refresh to check the latest evidence.','حدّث الصفحة للاطلاع على أحدث الأدلة.'))
  busy=true
  const before=section.case
  const body={action,payload,tab:section.tab,room:section.session.kind,case_id:before?.case_id||null,
              revision:before?.revision??null,workspace_revision:section.session.revision}
  const stamp=JSON.stringify(body)
  if(!pending||pending.stamp!==stamp)pending={stamp,id:crypto.randomUUID()}
  const el=$('#section')
  el.setAttribute('aria-busy','true')
  try{
    const result=await api('action',{...body,event_id:pending.id})
    pending=null
    if(result.replayed)markChanged()
    if(Number.isInteger(result._workspace_revision))section.session.revision=result._workspace_revision
    return result
  }catch(e){
    if(e.status)pending=null
    showError(e)
    throw e
  }finally{
    busy=false
    el.setAttribute('aria-busy','false')
  }
}
function go(tab, key=state?.case?.case_id){
  if(busy)return
  const link=href(tab,key)
  if(!Object.hasOwn(sections,tab)){location.assign(link);return}
  history.pushState({},'',link)
  window.scrollTo(0,0)
  return load(true)
}
function frame(){
  const {session:s,tab,case:c,cases}=state
  const demo=s.kind==='demo'
  const today=new Date(s.clock).toLocaleString(t('en-GB','ar-AE'),{timeZone:'Asia/Dubai',month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit'})
  const status=demo?t('Exercise · '+today+' Dubai','محاكاة · '+today+' دبي'):
    s.kind==='private'?t('Private journal','سجل خاص'):t('24-hour session','جلسة لمدة ٢٤ ساعة')
  $('#bar').innerHTML=String(h`<a class="brand" dir="ltr" href="${href('whatsapp')}"><img src="/static/logo.svg" width="33" height="33" alt="">OriginBridge</a>
    <span class="status ${demo?'demo':''}">${status}</span><div class="bar-tools">
    <a class="agent" href="${href('whatsapp')}" aria-label="${t('WhatsApp agent','وكيل واتساب')}">${icon('wa',21)}<span>${t('WhatsApp','واتساب')}</span></a>
    <button id="account" aria-label="${t('Session and privacy','الجلسة والخصوصية')}">${icon('lock',18)}<span>${t('Session','الجلسة')}</span></button>
    <button id="locale" lang="${t('ar','en')}">${t('العربية','English')}</button></div>`)
  $('#locale').onclick=()=>{
    notice('')
    language(t('ar','en'))
    history.replaceState({},'',href(tab))
    load()
  }
  $('#account').onclick=()=>accountDialog({state,go,api,href,refresh:load})
  const navEntry=(id,d=sections[id])=>h`<a href="${href(id)}" ${id===tab&&h`aria-current="page"`}
        ${sections[id]&&h`data-tab="${id}"`}>${icon(d[2],18)}${text(d)}</a>`
  $('#navigation').innerHTML=String(h`<nav aria-label="${t('Export operations','عمليات التصدير')}">
    <span class="eyebrow">${t('Shipment','الشحنة')}</span>
    ${navEntry('today')}${navEntry('desk',['Shipment desk','مكتب الشحنة','docs'])}${navEntry('negotiate')}
    ${navEntry('margin')}${navEntry('review')}${navEntry('outcomes')}
    <span class="eyebrow">${t('Portfolio','المنتجات')}</span>
    ${navEntry('products')}${navEntry('invest')}${navEntry('intelligence')}
    <span class="eyebrow">${t('Explore','استكشف')}</span>
    ${navEntry('workspace',['Trade workspace','مساحة التجارة','route'])}
    ${navEntry('markets')}
    ${navEntry('suppliers')}
    ${s.can_demo&&navEntry('studio')}</nav>`)
  const bar=$('#navigation nav')
  const active=bar.querySelector('[aria-current]')
  if(active&&bar.scrollWidth>bar.clientWidth){
    const centre=()=>{const box=bar.getBoundingClientRect(),a=active.getBoundingClientRect()
      bar.scrollLeft+=a.x-box.x+(a.width-box.width)/2}
    centre()
    document.fonts.ready.then(()=>{if(bar.isConnected)centre()})
  }
  for(const a of bar.querySelectorAll('[data-tab]'))a.onclick=e=>{
    if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return
    e.preventDefault();go(a.dataset.tab)
  }
  document.title=text(sections[tab])+' · OriginBridge'
  $('#workspace').innerHTML=String(h`<div><span class="eyebrow">${t('Export operations','عمليات التصدير')}</span>
      <h1>${text(sections[tab])}</h1></div>
    <div class="case-picker">
    ${cases.length>0&&h`<select id="choose" aria-label="${t('Active shipment','الشحنة الحالية')}">
      ${cases.map(k=>h`<option value="${k.case_id}" ${k.case_id===c?.case_id&&h`selected`}>${k.case_id.slice(-8)} · ${k.case_id===c?.case_id?c.shipment.destination_corridor+' · '+c.shipment.product_hs_code:date(k.updated_at,true)}</option>`)}
    </select>`}
    <button id="refresh" title="${t('Refresh','تحديث')}" aria-label="${t('Refresh','تحديث')}">${icon('reload',18)}</button></div>`)
  $('#refresh').onclick=()=>load()
  if($('#choose'))$('#choose').onchange=e=>go(tab,e.target.value)
}
async function load(focus=false){
  if(busy)return
  const run=++generation, query=params(), key=query.get('case')
  const tab=/^\/suppliers\/?$/.test(location.pathname)?'suppliers':
    /^\/markets\/?$/.test(location.pathname)?(location.hash==='#suppliers'?'suppliers':'markets'):
    query.get('tab')||'today'
  if(!Object.hasOwn(sections,tab))return go('today')
  const parent=$('#section')
  rendering=true
  request?.abort()
  request=new AbortController()
  parent.setAttribute('aria-busy','true')
  try{
    const options=new URLSearchParams({tab})
    if(key)options.set('case_id',key)
    const fresh=await api('state?'+options,undefined,request.signal)
    if(generation!==run)return
    state=fresh
    if(!key&&fresh.case)history.replaceState({},'',href(tab))
    changed=false;$('#changed').hidden=true
    frame()
    if(tab!=='today'&&!document.querySelector('#skin-'+tab)){
      const link=document.createElement('link')
      link.rel='stylesheet';link.id='skin-'+tab;link.href='/static/ops/'+tab+'.css'
      document.head.append(link)
    }
    const module=await import('./'+tab+'.js')
    if(generation!==run)return
    const el=document.createElement('div')
    el.dataset.section=tab
    parent.replaceChildren(el)
    const ctx={...fresh,el,lang:lang(),esc,t,go,href,refresh:load,notice,api,signal:request.signal,
      act:(name,args)=>act(name,args,fresh)}
    await module.render(ctx)
    if(focus&&run===generation)parent.focus({preventScroll:true})
  }catch(e){
    if(run!==generation)return
    parent.innerHTML=String(h`<section class="card" role="alert">
      <h2>${t('Workspace unavailable','تعذّر فتح مساحة العمل')}</h2><p>${e.message}</p>
      <div class="actions"><button id="again">${t('Try again','أعد المحاولة')}</button>
      <a href="${href('today',null)}">${t('My shipments','شحناتي')}</a>
      <a href="${href('whatsapp',null)}">${t('WhatsApp agent','وكيل واتساب')}</a></div></section>`)
    $('#again').onclick=()=>load()
  }finally{
    if(generation===run){parent.setAttribute('aria-busy','false');rendering=false}
  }
}
async function monitor(){
  if(!document.hidden&&state&&!busy&&!rendering&&!changed&&!$('#manage').open){
    const seen=state
    try{
      const current=await api('pulse'+(seen.case?'?case_id='+encodeURIComponent(seen.case.case_id):''))
      if(seen===state&&!busy&&!rendering&&(current.kind!==seen.session.kind||current.revision!==seen.session.revision||
             current.case_revision!==(seen.case?.revision??null))){
        if((['today','studio'].includes(seen.tab)||seen.tab==='negotiate'&&$('#section [data-neg-live]'))&&
          (!$('#section :is(input,textarea,select,button,a):focus')||$('#section [data-ng-reveal] :is(a,button):focus'))&&
          !$('#section details[open],#section dialog[open],#section [data-neg-dirty],#section [data-dirty]'))await load()
        else markChanged()
      }
    }catch(e){if([403,404,409].includes(e.status))markChanged()}
  }
  setTimeout(monitor,5200)
}
window.addEventListener('popstate',()=>{language(params().get('lang'));load(true)})
load()
setTimeout(monitor,5200)
