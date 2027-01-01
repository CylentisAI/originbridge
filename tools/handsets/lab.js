'use strict'
const $ = id => document.getElementById(id)
const el = (tag, text, cls) => {
  const n = document.createElement(tag)
  if (text != null) n.textContent = text
  if (cls) n.className = cls
  return n
}
const button = (text, handler, cls='') => {
  const b = el('button',text,cls)
  b.type = 'button'
  b.onclick = handler
  return b
}
const link = (title,url) => {
  const n = el('a', title)
  n.href = url
  n.download = ''
  return n
}
const labels = {
  AWAITING_OUTREACH_APPROVAL:'Review request', AWAITING_REPLAN_APPROVAL:'Change supplier',
  WAITING_FOR_QUOTES:'Awaiting reply', AWAITING_EVIDENCE:'Check evidence',
  AWAITING_DOCUMENTS:'Review sources', DOCUMENT_HOLD:'Check documents',
  AWAITING_FINAL_APPROVAL:'Review cost', PACK_GENERATED:'Pack ready', ESCALATED:'Review needed'
}
let s = {}, peer = 'A', busy = false, lastReply = '', viewing = ''
const latest = fn => [...(s.messages||[])].reverse().find(fn)
const fileUrl = m => '/preview/'+s.session+'/'+m.file
const bill = m => m.role==='You' && m.incoming && m.filename?.startsWith('Test-quote-')
const fileCheck = () => s.checkCode && latest(m=> m.role==='You' && m.incoming &&
  (m.text.includes('CHECKED '+s.checkCode+' ') || m.text.includes('تحققت '+s.checkCode+' ')))
function hint(message, error=false) {
  $('hint').className = error ? 'error' : ''
  $('hint').textContent = message
}
function choose(view) {
  const toRight = view === 'right'
  viewing = view
  $('shell').classList.toggle('peer',toRight)
  $('left').setAttribute('aria-pressed',String(!toRight))
  $('right').setAttribute('aria-pressed',String(toRight))
  scrollChats()
}
function scrollChats() {
  requestAnimationFrame(()=> {
    for(const n of [$('exporterLog'), $('supplierLog')]) n.scrollTop = n.scrollHeight
  })
}
function openDialog(title,...nodes) {
  $('popTitle').textContent=title
  $('content').replaceChildren(...nodes)
  $('popup').showModal()
}
$('close').onclick=()=>$('popup').close()
$('left').onclick=()=>choose('left')
$('right').onclick=()=>choose('right')
$('start').onclick=()=>{
  const form=el('form')
  const label=el('label','Days to shipment')
  const input=el('input')
  input.type='number'
  input.id='window'
  input.value=12
  input.min=1
  input.max=60
  input.required=true
  label.append(input)
  const custom=el('label',null,'checkbox'),box=el('input')
  box.type='checkbox'
  box.id='customTest'
  custom.append(box,el('span','Start with my own fictional costs. I’ll send a workbook or paste the figures into chat.'))
  form.append(label,custom,el('button','Start new test','dark'))
  form.onsubmit=ev=>{
    ev.preventDefault()
    $('popup').close()
    send({action:'start',window:Number(input.value),custom:box.checked})
  }
  openDialog('Another shipment', el('p','Each test starts a separate sample case. Try 9 days for a tighter deadline or 5 days to see when OriginBridge stops.'),form)
}
$('traffic').onclick=()=>{
  if(!s.session) return
  const [events, reports, reads, uploads]=s.counters
  const intro=el('p',events+' signed messages · '+reports+' simulated receipts · '+reads+' file reads · '+uploads+' uploads')
  const list = s.messages.map(m=>{
    const row=el('div',null,'line')
    const party=m.role==='You'?'Exporter':'Supplier '+m.role
    row.append(el('b',m.incoming?'OB → '+party:party+' → OB'),
      el('span', (m.filename||m.text).replace(/^OB · [A-F0-9]+\n/,'').slice(0,150)))
    return row
  })
  openDialog('Message activity', intro, el('p','The local webhook checks each signature. A test service stores the messages and generates the delivery receipts.'), ...list.reverse())
}
async function inspect(m) {
  const current=s.session
  const url=fileUrl(m)
  const result=await fetch(url+'?text=1')
  if (!result.ok || s.session!==current) return hint('The test file is no longer available.',true)
  const body=await result.json()
  const controls=[]
  const gate=fileCheck()
  const check=gate?.text?.match(/(?:CHECKED|تحققت) [A-F0-9]{6} (?:\d{4}-\d\d-\d\d|YYYY-MM-DD)/)?.[0]
  if (bill(m) && s.canCheck && gate && check && latest(bill)===m && s.messages.indexOf(gate)<s.messages.indexOf(m)) {
    const confirm=el('label',null,'checkbox'),box=el('input')
    box.type='checkbox'
    box.id='confirm'
    const own=m.custom||check.endsWith('YYYY-MM-DD')
    const ref=el('input'),date=el('input')
    if(own){
      const refLabel=el('label','Evidence reference and page'),dateLabel=el('label','Declaration expiry')
      ref.id='evidenceRef'
      ref.maxLength=130
      ref.placeholder='Reference in the test document'
      ref.autocomplete='off'
      date.id='validUntil'
      date.type='date'
      date.value=check.split(' ').at(-1)==='YYYY-MM-DD'?'':check.split(' ').at(-1)
      refLabel.append(ref)
      dateLabel.append(date)
      controls.push(dateLabel,refLabel)
    }
    confirm.append(box,el('span','I checked the sample declaration, full test quantity and agreed specification. This records a rehearsal only.'))
    const ack=button('Record test check',()=>{
      if(!box.checked) return
      $('popup').close()
      const body=own?'CHECKED '+s.checkCode+' '+date.value+' '+ref.value.trim():check+' Sample declaration p2, full test quantity and agreed specification'
      send({action:'exporter',body})
    },'dark')
    ack.id='attest'
    ack.disabled=true
    box.onchange=ref.oninput=date.oninput=()=>ack.disabled=!box.checked||(own&&(!date.value||ref.value.trim().length<3))
    controls.push(confirm,ack)
  }
  openDialog('Supplier PDF · test only', el('p','This is the text extracted from the received file. No supplier or issuer has been verified.'),
    link('Download '+m.filename,url), el('pre',body.text),el('small','SHA-256 · '+body.sha),...controls)
}
function bubble(m) {
  const box=el('div',null,'bubble'+(m.incoming?'':' out'))
  const text=m.text.replace(/^OB · [A-F0-9]+\n/,'').replace(/^OriginBridge · SIMULATED TEST · OB-[A-F0-9]+\n/,'')
  const p=el('p',text)
  p.dir='auto'
  if(m.rfq || text.startsWith('Draft · ')){
    const details=el('details')
    const summary = m.rfq? (m.follow?'Correction or reminder':'View bilingual request') : 'Read the draft request'
    if(m.rfq && !m.follow) box.append(el('span','OriginBridge · quotation request','via'),el('p',text.split('\n\n')[1]))
    details.append(el('summary',summary),p)
    details.open=!!m.follow
    box.append(details)
  } else {
    if(m.incoming && (m.button||m.file||text.includes('CHECKED '))) box.append(el('span','OriginBridge','via'))
    box.append(p)
  }
  if(m.button){
    if(s.control===m.id){
      const b=button(m.button,()=>send({action:'button',to:m.id}),'dark')
      b.id='decide'
      box.append(b)
    } else box.append(el('small','Earlier decision'))
  }
  if(m===fileCheck() && s.canCheck && (!latest(bill) || s.messages.indexOf(latest(bill))<s.messages.indexOf(m))){
    const cmd=text.match(/(?:QUOTE PDF|ملف العرض) [A-F0-9]{6}/)?.[0]
    if(cmd){
      const b=button('Get the supplier PDF',()=>send({action:'exporter',body:cmd}),'dark')
      b.id='getPDF'
      box.append(b)
    }
  }
  if(m.file && m.incoming){
    if(m.filename.endsWith('.txt')){
      const a=link('Save '+m.filename,fileUrl(m))
      a.download=m.filename
      a.className='copylink'
      const reader=el('a','Open reviewer ↗')
      reader.href='/reviewer'
      reader.target='_blank'
      reader.rel='noopener'
      box.append(a,el('br'),reader)
    } else if(m.filename.startsWith('OriginBridge-')) {
      const a=link('Download '+m.filename,fileUrl(m))
      if(m===latest(t=>t.file && t.filename.startsWith('OriginBridge-')))a.id='downloadPack'
      box.append(a)
    } else {
      const b=button('Open '+m.filename,()=>inspect(m))
      if(m===latest(bill)) b.id='inspect'
      box.append(b)
    }
  }
  if (s.ready && m===latest(t=>t.incoming&&t.filename?.startsWith('OriginBridge-'+s.reference)&&t.filename.endsWith('.pdf')&&t.role==='You')) {
    const bar=el('div',null,'filebar')
    for(const [scope, title] of [['chamber','Chamber copy'],['origin','Origin copy']]){
      const b=button(title,()=>send({action:'exporter',body:title}))
      b.id=scope
      bar.append(b)
    }
    bar.append(button('Return request',()=>$('upload').click()))
    box.append(bar)
  }
  return box
}
$('upload').onchange=async e=>{
  const file=e.target.files?.[0]
  e.target.value=''
  if(!file) return
  if(file.size>8500) return hint('Use a test request from this reviewer.',true)
  await send({action:'return',correction:await file.text()})
}
function setMode(pdf){
  $('asPDF').setAttribute('aria-pressed',String(pdf))
  $('asText').setAttribute('aria-pressed',String(!pdf))
  $('terms').hidden=pdf
  $('offer').hidden=!pdf
  scrollChats()
}
function pick(side) {
  const exporter=side==='exporter'
  const input=$(exporter?'workbook':'quoteFile')
  const choose=button(exporter?'Choose workbook':'Choose quote PDF',()=>input.click(),'dark')
  const note=exporter?'Use a fictional .xlsx workbook up to 4 MB. A revised workbook must describe the same shipment.':'Use a fictional, searchable quote PDF up to 2 MB and six pages. Include the full terms and evidence. This sends a reply from supplier '+peer+' in the local test.'
  const docs=el('div',null,'filebar')
  if(exporter) docs.append(link('Planning workbook','/OriginBridge-planning.xlsx'),link('Shipment workbook','/OriginBridge-shipment.xlsx'))
  openDialog(exporter?'Test shipment':'Test offer',el('p',note),docs,choose)
}
$('attach').onclick=()=>pick('exporter')
$('asFile').onclick=()=>pick('supplier')
for (const [id,action] of [['workbook','exporter'],['quoteFile','supplier']]) {
  $(id).onchange=async ev=>{
    const file=ev.target.files[0]
    ev.target.value=''
    $('popup').close()
    if(!file)return
    const supplier=action==='supplier'
    if(supplier?!/\.pdf$/i.test(file.name)||file.size>2097152:!/\.xlsx$/i.test(file.name)||file.size>4194304)
      return hint('Choose a PDF up to 2 MB on the supplier phone or an XLSX up to 4 MB on the exporter phone.',true)
    await send(supplier?{action,supplier:peer,to:s.replyTo}:{action},file)
  }
}
$('asPDF').onclick=()=>setMode(true)
$('asText').onclick=()=>setMode(false)
function proofText(){
  $('evidence').textContent=$('proof').value==='valid'?'Signed sample · 2 pages':$('proof').value==='missing'?'No declaration · 1 page':'Expired proof · 2 pages'
}
$('proof').onchange=proofText
function renderPeer() {
  $('letter').textContent=peer
  $('peerName').textContent='Supplier '+peer
  $('right').textContent='Supplier '+peer
  const choices=['A','B','C'].map(k=>{
    const b=button(k,()=>{peer=k;renderPeer()})
    b.setAttribute('aria-label','View supplier '+k)
    b.setAttribute('aria-pressed',String(k===peer))
    return b
  })
  $('tabs').replaceChildren(...choices)
  const inbox=s.messages.filter(m=>m.role===peer).slice(2)
  const active=s.peer===peer && s.replyTo
  $('respond').hidden=!active
  $('desc').textContent=active?'Reply as this supplier':'Opted in · test phone'
  if(!inbox.length){
    const zero=el('div',null,'empty')
    zero.innerHTML='<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M6 10h28v21H6z M6 11l14 11 14-11M6 30l10-11m18 11L24 19"/><circle cx="32" cy="9" r="5.5" fill="#dfeddd"/></svg>'
    zero.append(el('h2','No request yet'),el('p','Supplier '+peer+' has opted in to this test. Only the exporter can authorise the first message.'))
    $('supplierLog').replaceChildren(zero)
  } else $('supplierLog').replaceChildren(...inbox.map(bubble))
  if(active && active!==lastReply) {
    const correction=inbox.some(m=>m.file)
    if(!correction) [$('price').value,$('days').value]=s.defaults
    $('proof').value=peer==='B'&&!correction&&!s.custom?'expired':'valid'
    $('replyHeading').textContent=correction?'Correct the offer':'Reply as supplier '+peer
    $('custom').value=''
    lastReply=active
    setMode(true)
    proofText()
  }
  scrollChats()
}
function draw(action) {
  const windowText=s.window===1?'1 day':s.window+' days'
  $('route').textContent=s.reference?[s.route,windowText,s.reference].filter(Boolean).join(' · '):'New shipment'
  $('attach').hidden=!!(s.reference&&!s.custom)||s.ready||s.paused
  $('phase').textContent=s.paused?'Paused':(labels[s.state]||'New shipment')
  $('exporterLog').replaceChildren(...s.messages.filter(m=>m.role==='You').map(bubble))
  const note={
    AWAITING_OUTREACH_APPROVAL:'Read the draft, then decide whether to request a quote from '+peer+'.',
    AWAITING_REPLAN_APPROVAL:'The agent changed its plan. Review the next request in the exporter chat.',
    WAITING_FOR_QUOTES:'Change the price, delivery or evidence on the supplier phone and reply.',
    AWAITING_EVIDENCE:s.canCheck?'Inspect the declaration on the exporter phone before confirming anything.':'The agent put this offer on hold. Reply with corrected evidence on the supplier phone.',
    AWAITING_FINAL_APPROVAL:'Review the cost to the exporter before sealing the test record.',
    PACK_GENERATED:'The review PDF came back to the exporter. Nothing was filed.',
    ESCALATED:'The agent stopped. Type “Set deadline to 20 days” to reconsider.'
  }
  if(s.ready&&s.decision==='reopen') note[s.state]='Verify who sent the request before opening a new version.'
  if(s.state==='AWAITING_DOCUMENTS') {
    note[s.state]=s.correction?'Review each requested source before accepting the changes.':'Attach the updated workbook with the shipping fields on the exporter phone.'
    $('phase').textContent=s.paused?'Paused':s.correction?'Review sources':'Waiting for files'
  }
  if(!s.reference) note[s.state]='Send fictional costs by message or use the paperclip for a test workbook.'
  if(s.state==='AWAITING_EVIDENCE'&&!s.canCheck&&!s.replyTo) note[s.state]='Check the latest terms in chat. The earlier request is closed.'
  if(s.paused) note[s.state]='Type “Resume” on the exporter phone to continue.'
  hint(note[s.state]||'Test data only. Start a new test to reset these phones.')
  renderPeer()
  choose(s.replyTo&&action!=='exporter'?'right':'left')
}
async function send(step,file=null) {
  if(busy) return
  busy=true
  $('shell').setAttribute('aria-busy','true')
  const wasFocused=document.activeElement
  hint('Checking the message and any new evidence…')
  try{
    const json=JSON.stringify({session:s.session||'',revision:s.revision||0,...step})
    const headers=file?{'Content-Type':'application/octet-stream','X-Lab-Step':json}:{'Content-Type':'application/json'}
    const r=await fetch(file?'/media':'/step',{method:'POST',headers:{...headers,'X-Lab':'1'},body:file||json})
    if(!r.ok){
      const err=await r.json().catch(()=>({}))
      throw Error(typeof err.detail==='string'?err.detail:'The local test could not process that step.')
    }
    s=await r.json()
    if(step.action==='start') {
      lastReply=''
      $('msg').value=''
    }
    if(step.action==='exporter'&&!file) $('msg').value=''
    peer=s.peer||'A'
    draw(step.action)
    if(!document.contains(wasFocused)) $(viewing==='left'?'exporterLog':'supplierLog').focus({preventScroll:true})
  }catch(e){hint(e?.message||'Check that the local test is running.',true)}
  finally {busy=false;$('shell').setAttribute('aria-busy','false')}
}
$('compose').onsubmit=e=>{e.preventDefault();send({action:'exporter',body:$('msg').value})}
$('offer').onsubmit=e=>{
  e.preventDefault()
  send({action:'quote',to:s.replyTo,supplier:peer,price:Number($('price').value),days:Number($('days').value),proof:$('proof').value})
}
$('terms').onsubmit=e=>{
  e.preventDefault()
  send({action:'supplier',to:s.replyTo,supplier:peer,body:$('custom').value})
}
send({action:'start',window:12})
