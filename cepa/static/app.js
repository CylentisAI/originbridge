import {$, h, t, rtl, button, ic, note} from './ui.js'
import {layout, sidebar, askView} from './desk.js'
import {splitView} from './review.js'
import {documentForm, documentPayload} from './shipping.js'
import {disclosure,downloads,loadReturn,previewReturn} from './handoff.js'
import {panel, formResult, editPayload, uploadPayload} from './panels.js'

const drawer = $('#drawer')
const root = $('#app')
const s = {all: [], health:null, run:null, c:null, index:0, previous:null, days:12, ask:null}
const texts = {bad:t('The service did not respond. Try again.','لم تستجب الخدمة. حاول مرة أخرى.')}
let pendingReturn=null
let busy = false
let panelKey = ''
let lastTrigger = null

function announce(message) {
  $('#announce').textContent = String(message)
}
async function request(path, body, method) {
  const form = body instanceof FormData
  const res = await fetch('/api/'+path, {
    method:method || (body ? 'POST':'GET'),
    body:body ? (form ? body : JSON.stringify(body)):undefined,
    credentials:'same-origin', headers:body && !form ? {'Content-Type':'application/json'}:{},
    signal:AbortSignal.timeout(form ? 45000 : 25000)
  })
  const json = await res.json().catch(()=>null)
  if (!res.ok || !json) {
    let info = json?.detail
    if (Array.isArray(info)) info=info.slice(0,3).map(i=>i.loc.slice(1).join('.')+' · '+i.msg).join(' / ')
    const problem = new Error(info || (res.status+' · '+texts.bad))
    problem.status = res.status
    throw problem
  }
  return json
}

function clearAlert() {
  $('#notification').hidden = true
  $('#drawer-error')?.remove()
}
function error(message) {
  const el = drawer.open ? document.createElement('div') : $('#notification')
  if (drawer.open) {
    el.id = 'drawer-error'
    el.setAttribute('role','alert')
    $('.sheet-body',drawer).prepend(el)
    $('.sheet-body',drawer).scrollTop = 0
  }
  el.hidden = false
  el.innerHTML = String(h`${ic('warn',18)}<span dir="auto">${message}</span>
    ${button('dismiss',h`<span class="sr">${t('Dismiss','إغلاق')}</span>`,'square','x')}`)
}
function closePanel() {
  if (drawer.open) drawer.close()
  document.body.classList.remove('modal-open')
  drawer.replaceChildren()
  panelKey = ''
  pendingReturn=null
}
function showPanel(key,title,body,wide=false) {
  if (!drawer.open) lastTrigger = document.activeElement
  panelKey = key
  drawer.className = key==='menu'?'menu-sheet':wide?'wide':''
  drawer.innerHTML = String(h`<div class="sheet-header"><h2 id="panelTitle" tabindex="-1">${title}</h2>
      ${button('close',h`<span class="sr">${t('Close','إغلاق')}</span>`,'square','x')}</div>
      <div class="sheet-body">${body}</div>`)
  if (!drawer.open) drawer.showModal()
  document.body.classList.add('modal-open')
  $('#panelTitle').focus({preventScroll:true})
  $('.sheet-body',drawer).scrollTop = 0
}

async function openPanel(key, value) {
  if (key==='menu') return showPanel('menu',t('Shipment desk','مكتب الشحن'),sidebar(s))
  let data
  if (key==='history') data=await request('cases')
  if (key==='tests') data=await Promise.all([request('benchmark'), request('treaties')])
  if (key==='api') data=await Promise.all([request('mcp'),request('v1/rulepacks')])
  if (key==='candidates') data=await request('suppliers')
  if (key==='other') {
    data = s.c ? await request('run',{shipment:s.c.shipment}) : s.run
  }
  const [title,body,wide]=panel(key,s,value,data)
  showPanel(key,title,body,wide)
}

// A same-origin, opt-in user trial can observe only coarse steps in the fixed sample.
// Never send files, answers, text, financial values, case IDs or user identifiers.
function trialStep() {
  if(window.parent===window || !new URLSearchParams(location.search).has('deskTrial')) return
  const inSample = s.index===0 && s.run.shipment.scenario_kind==='sample'
  const step = inSample ? (s.c?.desk_step || 'opened') : 'outside_sample'
  window.parent.postMessage({kind:'originbridge:desk-step',step},location.origin)
}

function paint({top=true, focus=true}={}) {
  closePanel()
  clearAlert()
  root.innerHTML = String(layout(s))
  trialStep()
  const decision = $('#decision')
  if (top) window.scrollTo({top:0,behavior:'instant'})
  if (focus && decision) {
    decision.focus({preventScroll:true})
    if (window.innerWidth < 690 && s.c) $('.primary-col').scrollIntoView({block:'start',behavior:'instant'})
    announce(decision.textContent)
  }
  document.title = (s.c?.has_pack ? t('Review record','سجل المراجعة') : t('Shipment desk','مكتب الشحن'))+' · OriginBridge'
}
function setRun(run, index=-1, remember=false, days=12) {
  const previous = remember ? {run:s.run, index:s.index, days:s.days}:null
  Object.assign(s,{run, index, c:null, previous, days, ask:null})
  paint()
}
function updateCase(c, run=s.run, index=s.index) {
  Object.assign(s,{c,run,index,ask:null,previous:null,days:c.requested_days})
  paint()
}
async function exercise(control = false) {
  const data=await request('exercises/materials?control='+control)
  const run=await request('run',{shipment:data.shipment})
  setRun({...run,exercise:{source:data.source,control:data.control}})
}

async function plan() {
  const shipment={...s.all[0].shipment,supporting_docs:[]}
  setRun({...await request('run',{shipment}),early:true},0,false,s.days)
}
async function pick(index) {
  const shipment = s.all[index].shipment
  setRun(await request('run',{shipment}),index)
}
function caseURL(action='') { return 'cases/'+s.c.case_id+(action?'/'+action:'') }
async function openCase(id) {
  const c=await request('cases/'+id)
  const base = {sourcing_mode:"exercise", ...c.original_shipment, expected_shipment_date:c.input_deadline, assessment_date:null}
  const index = base.scenario_kind==='sample' ? s.all.findIndex(x=>x.shipment.shipment_id===base.shipment_id):-1
  updateCase(c, await request('run',{shipment:base}), index)
}
async function advance(action, args = {}) {
  const form = args instanceof FormData
  if (form) args.set('revision',s.c.revision)
  const next=await request(caseURL(action),form?args:{revision:s.c.revision,...args})
  updateCase(next)
}

async function ask(text) {
  if (text.trim().length < 2) throw new Error(t('Enter a question.','أدخل سؤالاً.'))
  const arQ = /[ء-ي]/.test(text)
  const body={question:text.trim(),language:arQ||rtl()?'ar':'en'}
  const answer=s.c ? await request(caseURL('ask'),body) :
    await request('ask',{...body, shipment:s.run.shipment,days:s.days})
  s.ask={text,...answer}
  $('#ask-area').innerHTML=String(askView(s))
  const el=$('.reply')
  el.tabIndex=-1
  el.focus({preventScroll:true})
  if (el.getBoundingClientRect().top<0 || el.getBoundingClientRect().bottom>window.innerHeight) {
    $('#ask-area').scrollIntoView({block:'start',behavior:'instant'})
  }
  announce(s.ask.answer)
}
function downloadJSON(key,obj) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}))
  const el = document.createElement('a')
  el.href=url; el.download='OriginBridge-'+key+'.json'
  document.body.append(el); el.click(); el.remove()
  setTimeout(()=>URL.revokeObjectURL(url),5000)
}

async function act(key,value) {
  switch (key) {
    case 'dismiss': clearAlert(); break
    case 'close': closePanel(); lastTrigger?.focus({preventScroll:true}); break
    case 'menu': case 'import': case 'history': case 'edit': case 'rfq': case 'remove':
      return openPanel(key,value)
    case 'panel': return openPanel(value)
    case 'language': {
      const transfer = $('#transfer')?.value
      const scenario = $('#quote select')?.value
      const question = $('#ask input')?.value
      const ar = !rtl()
      document.documentElement.lang=ar?'ar':'en'
      document.documentElement.dir=ar?'rtl':'ltr'
      const url=new URL(location.href)
      if (ar) url.searchParams.set('lang','ar'); else url.searchParams.delete('lang')
      history.replaceState(null,'',url)
      paint({top:false,focus:false})
      if (transfer!=null) { $('#transfer').value=transfer; updateSplit() }
      if (scenario) $('#quote select').value=scenario
      $('#ask input').value=question||''
      $('.language').focus({preventScroll:true})
      break
    }
    case 'reload': location.reload(); break
    case 'exercise': return exercise(value==='control')
    case 'sample': return pick(Number(value))
    case 'plan': return plan()
    case 'document': return showPanel(key,...documentForm(s.c||s.run,value))
    case 'release-copy': return showPanel(key,...disclosure(s.c,value))
    case 'return': return showPanel(key,...loadReturn(s.c))
    case 'complete-sample': return advance('documents',{add_sample_fields:true})
    case 'restart':
      if (s.c) setRun(s.run,s.index,false,s.c.requested_days)
      else if (s.index>=0) return pick(s.index)
      break
    case 'undo': if (s.previous) setRun(s.previous.run,s.previous.index,false,s.previous.days); break
    case 'resume': return openCase(value)
    case 'confirm-delete':
      await request('cases/'+value,undefined,'DELETE')
      if (s.c?.case_id===value) setRun(s.run,s.index)
      else await openPanel('history')
      break
    case 'recheck-rules': return advance('recheck-rules')
    case 'approve': return advance('approve-outreach',{supplier_id:s.c.selected_supplier_id})
    case 'nudge': return advance('nudge')
    case 'reserve':
      await openPanel('edit')
      $('#edit [name=post_delivery_days]').focus()
      $('#edit [name=post_delivery_days]').select()
      return
    case 'window': $('#start input').value=value; updateWindow(); break
    case 'cover': $('#transfer').value=s.c.deal.transfer_to_preserve_exporter_aed; updateSplit(); break
    case 'suggest': return ask(value)
    case 'clear-answer': s.ask=null; $('#ask-area').innerHTML=String(askView(s)); $('#ask input').focus(); break
    case 'swap': return setRun(await request('apply-swap',{shipment:s.run.shipment,plan_id:value}),s.index,true,s.days)
    case 'json': return downloadJSON('shipment',(s.c || s.run).shipment)
    case 'result': return downloadJSON('assessment',s.c || s.run)
    case 'vault': return downloadJSON('analysis',await request('audit-vault',{shipment:(s.c || s.run).shipment}))
    case 'template': {
      const sample=await request('sample-note')
      $('#note-text').value=sample[value]
      $('#note-text').focus()
      break
    }
    default: throw new Error('Unknown action.')
  }
}

async function submit(form,submitter) {
  const body = new FormData(form)
  const data = Object.fromEntries(body.entries())
  const active = s.c || s.run
  switch(form.id) {
    case 'start':
      return updateCase(await request('cases',{shipment:s.run.shipment, bank_lc_max_lead_days:Number(data.days),early_sample:!!s.run.early}))
    case 'document-edit':
      if (s.c) return advance('documents',documentPayload(form))
      return setRun(await request('check-documents',{shipment:s.run.shipment,edit:documentPayload(form)}),-1,true,s.days)
    case 'disclosure': return showPanel('downloads',...downloads(s.c,form.dataset.scope))
    case 'return-file': {
      if(data.file.size>32768) throw new Error(t('Use the small reviewer request JSON file.','استخدم ملف طلب المراجعة الصغير.'))
      let parsed
      try {parsed=JSON.parse(await data.file.text())} catch {throw new Error(t('Choose a valid request JSON file.','اختر ملف طلب JSON صالحاً.'))}
      const preview=await request(caseURL('corrections/preview'),parsed)
      pendingReturn=parsed
      return showPanel('preview-request',...previewReturn(preview))
    }
    case 'accept-return': return advance('corrections',{confirmed:true,request:pendingReturn})
    case 'respond': {
      const sources=Array.from(form.querySelectorAll('.locator'),el=>({
        item:el.dataset.item,reference:el.querySelector('[name=reference]').value,page:Number(el.querySelector('[name=page]').value)
      }))
      return advance('respond',{confirmed:true,sources})
    }
    case 'quote':
      return advance('supplier-reply',{supplier_id:s.c.selected_supplier_id,scenario:data.scenario})
    case 'external-quote':
      if (data.file.size && data.raw_text.trim()) throw new Error(t('Choose a file or text, one at a time.','اختر ملفاً أو نصاً فقط.'))
      if (data.file.size) {
        if (data.file.size>2*1024*1024) throw new Error(t('Choose a PDF under 2 MB.','اختر ملفاً أقل من 2 ميغابايت.'))
        body.set('supplier_id',s.c.selected_supplier_id)
        body.delete('raw_text')
        return advance('upload-quote-pdf',body)
      }
      if (!data.raw_text.trim()) throw new Error(t('Provide a PDF or supplier response.','أرفق ملفاً أو أدخل رد المورد.'))
      return advance('supplier-reply',{supplier_id:s.c.selected_supplier_id,raw_text:data.raw_text})
    case 'attest':
      return advance('confirm-evidence',{quote_sha256:s.c.latest_quote.sha256, reference:data.reference,valid_until:data.valid_until,checked:!!data.confirmed,fit_checked:!!data.fit})
    case 'seal-materials': {
      const req=s.c.materials_request
      return advance('approve-materials',{bom_sha256:req.bom_sha256,evidence_sha256:req.evidence_sha256,
        checked:!!data.checked,reference:data.reference.trim(),page:Number(data.page)})
    }
    case 'seal':
      return advance('approve-pack',{quote_sha256:s.c.latest_quote.sha256,acknowledge_cost:!!data.acknowledge,transfer_aed:Number(data.transfer)})
    case 'ask': return ask(data.question)
    case 'resolve': return setRun(await request('resolve-origin',{shipment:s.run.shipment, line_id:data.line_id,
      origin_country:data.origin_country.trim().toUpperCase(), origin_verified:true}),s.index,true,s.days)
    case 'edit':
    case 'json-edit':
      return setRun(await request('run',{shipment:editPayload(form,s)}),-1,!s.c,s.days)
    case 'upload':
      return setRun(await request('upload-bom',uploadPayload(body)))
    case 'note':
      return setRun(await request('parse-note',{raw_text:data.raw_text}))
    case 'stress': case 'triage': case 'lookup': {
      let response
      if (form.id==='stress') response=await request('drift-test',{shipment:active.shipment,fx_shock_pct:Number(data.fx)})
      if (form.id==='triage') response=await request('triage-hs',data)
      if (form.id==='lookup') response=await request('v1/schedule/'+encodeURIComponent(data.corridor)+'/'+encodeURIComponent(data.code))
      const dest=$('#'+form.id+'-result')
      dest.innerHTML=String(formResult(form.id,response))
      dest.focus({preventScroll:true})
      dest.scrollIntoView({block:'nearest'})
      break
    }
    default: throw new Error('Unknown input.')
  }
}
function updateWindow() {
  const el=$('#start input')
  if (el.validity.valid) s.days=Number(el.value)
  for (const btn of document.querySelectorAll('[data-act="window"]')) btn.setAttribute('aria-pressed',String(el.value===btn.dataset.val))
}
function updateSplit() {
  const el=$('#transfer')
  $('#terms').innerHTML = el.validity.valid ? String(splitView(s.c.deal,Number(el.value))) : t('Check amount','تحقق من المبلغ')
  $('#seal [name=acknowledge]').checked=false
}
async function guard(trigger,fn) {
  if (busy) return
  busy=true
  clearAlert()
  const control = trigger?.closest('button') || trigger
  control?.setAttribute('aria-busy','true')
  document.body.classList.add('loading')
  try {
    await fn()
  } catch (e) {
    if (s.c && [404,409].includes(e.status)) {
      try { await openCase(s.c.case_id) } catch { /* leave this view available for recovery */ }
    }
    error(e.name==='TimeoutError' || e.name==='TypeError' ? t('Connection interrupted. Check Case history before repeating an approval.','انقطع الاتصال. راجع سجل الملفات قبل تكرار الموافقة.') : e.message)
    if (!e.status && !(e.name==='TimeoutError')) console.error(e)
  } finally {
    document.body.classList.remove('loading')
    control?.removeAttribute('aria-busy')
    busy=false
  }
}

document.addEventListener('click',e=>{
  const el=e.target.closest('[data-act]')
  if (!el) return
  e.preventDefault()
  guard(el,()=>act(el.dataset.act,el.dataset.val))
})
document.addEventListener('submit',e=>{
  e.preventDefault()
  guard(e.submitter,()=>submit(e.target,e.submitter))
})
document.addEventListener('input',e=>{
  if(e.target.matches('#edit [name="corridor"], #lookup [name="corridor"]')){
    const form=e.target.form
    const controls=form.elements
    const product=controls.namedItem('product_hs_code')||controls.namedItem('code')
    const entered=product.value.trim().replace(/[٠-٩۰-۹]/g,x=>String(x.charCodeAt(0)%16))
    const family=/^[0-9]+(?:[ .-][0-9]+)*(?:[A-Za-z]|\/[0-9])?$/.test(entered)?entered.replace(/\D/g,'').slice(0,6):''
    product.value=family.length===6?family:''
    if(form.id==='edit'){
      for(const key of ['expected_import_date','import_country','parts_heading','customs_value_aed'])controls.namedItem(key).value=''
      controls.namedItem('assumed_surcharge_pct').value='0'
      form.querySelector('[data-member]').hidden=e.target.value!=='UAE-EAEU'
      form.querySelector('[data-destination-warning]').hidden=false
      for(const box of form.querySelectorAll('[name$="-verified"], [name$="-switch"]'))box.checked=false
      for(const date of form.querySelectorAll('[name$="-expiry"]'))date.value=''
    }
  }
  if(e.target.matches('#edit [name="product_hs_code"]'))e.target.form.elements.namedItem('parts_heading').value=''
  if(e.target.matches('#edit [name="corridor"],#edit [name="product_hs_code"],#edit [name="product_name"],#edit [name="manufacturing_operation"],#edit [name$="-hs"]')){
    // A previous record does not describe a new manufacturing scope.
    const section=e.target.form.querySelector('[data-production]')
    if(section){
      section.hidden=true
      for(const el of section.querySelectorAll('input,select'))el.disabled=true
    }
  }
  if (e.target.matches('#edit [name$="-origin"], #edit [name$="-hs"]')) {
    const line=e.target.closest('.fieldline')
    line.querySelector('[name$="-verified"]').checked=false
    line.querySelector('[name$="-switch"]').checked=false
    line.querySelector('[name$="-expiry"]').value=''
  }
  if (e.target.id==='transfer') updateSplit()
  if (e.target.matches('#start input')) updateWindow()
  if (e.target.id==='test-filter') {
    const term=e.target.value.trim().toLowerCase()
    let count=0
    for (const row of document.querySelectorAll('.test-row')) {
      row.hidden=!row.textContent.toLowerCase().includes(term)
      if (!row.hidden) count++
    }
    $('#match-count').textContent=count
  }
})
drawer.addEventListener('cancel',e=>{ e.preventDefault(); if (!busy) closePanel() })
drawer.addEventListener('click',e=>{
  if (e.target!==drawer || busy) return
  const r=drawer.getBoundingClientRect()
  if (e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom) closePanel()
})

async function init() {
  const params=new URLSearchParams(location.search)
  if (params.get('lang')==='ar') {
    document.documentElement.lang='ar'
    document.documentElement.dir='rtl'
  }
  try {
    const [catalog,health] = await Promise.all([request('scenarios'),request('health')])
    s.health=health
    s.all=catalog.scenarios
    const current=params.get('case')
    if (/^OB-[A-F0-9]{24}$/.test(current||'')) return await openCase(current)
    if (params.get('view')==='notice') return await exercise(params.get('control')==='1')
    const early=params.get('view')==='plan'
    s.index=early?0:Math.max(0,s.all.findIndex(x=>x.id===params.get('sample')))
    const days=Number(params.get('days'))
    if(Number.isInteger(days)&&days>=1&&days<=180) s.days=days
    const shipment={...s.all[s.index].shipment}
    const reserve=Number(params.get('reserve'))
    if(Number.isInteger(reserve)&&reserve>0&&reserve<=180) shipment.post_delivery_days=reserve
    if(early) shipment.supporting_docs=[]
    s.run={...await request('run',{shipment}),early}
    paint({focus:false})
    if (params.get('view')==='tests') await openPanel('tests')
  } catch(e) {
    root.innerHTML=String(h`<div class="boot"><strong>OriginBridge</strong>${note(t('Could not open the shipment.','تعذر فتح الشحنة.'),'warm','warn')}${button('reload',t('Try again','حاول مجدداً'),'btn','reload')}</div>`)
    console.error(e)
  }
}
init()
