import {$,h,t,rtl} from './ui.js'
import {nav,profile,progress,form,summary,stream,dialogContent,cmd,icon} from './channel-view.js'

const params=new URLSearchParams(location.search)
const overlay=$('#overlay'),scroller=$('#scroll'),composer=$('#compose')
let state=null, sending=false, timer, attached=null, recorder=null, guard=0, modal=null
let requestSeq=0, recordingTimer, lastSnapshot='', previous=null
function language(ar){
  document.documentElement.lang=ar?'ar':'en'
  document.documentElement.dir=ar?'rtl':'ltr'
  document.title=t('OriginBridge · WhatsApp agent','OriginBridge · وكيل واتساب')
}
language(params.get('lang')==='ar')
function notice(text='',again=false){
  const el=$('#notice')
  el.hidden=!text
  el.innerHTML=String(h`<span>${text}</span>${again&&cmd('reload',t('Retry','أعد المحاولة'),'text-btn','reload')}`)
}
async function api(url,body,method) {
  const upload=body instanceof FormData
  const res=await fetch('/api/cases/'+url,{
    method:method||(body?'POST':'GET'),credentials:'same-origin',cache:'no-store',
    body:body?(upload?body:JSON.stringify(body)):undefined,
    headers:body&&!upload?{'Content-Type':'application/json'}:{},signal:AbortSignal.timeout(65000)
  })
  const data=await res.json().catch(()=>null)
  if(!data||!res.ok){
    throw new Error(typeof data?.detail==='string'?data.detail:t('Couldn’t open this conversation.','تعذّر فتح هذه المحادثة.'))
  }
  return data
}
const stamp=()=>Array.from(crypto.getRandomValues(new Uint8Array(16))).map(b=>b.toString(16).padStart(2,'0')).join('')
function defaultComposer(){
  const saved=$('#note')?.value||''
  composer.innerHTML=String(form(state.capabilities.voice))
  $('#note').value=saved
  resize()
  if(attached) showFile(attached)
}
const atFoot=()=>scroller.scrollHeight-scroller.clientHeight-scroller.scrollTop<90
function paint(next,{move=false,reset=false}={}){
  const snap=JSON.stringify(next)
  if(!reset&&lastSnapshot===snap)return
  const fresh=state?.active!==next.active
  const end=move||fresh||atFoot()
  const before=state?.messages.at(-1)
  if(fresh&&state) {
    ++guard
    if(recorder?.state==='recording')recorder.stop()
    discard()
    if($('#note'))$('#note').value=''
    if(overlay.open)overlay.close()
  }
  state=next
  lastSnapshot=snap
  $('#toolbar').innerHTML=String(nav(state))
  $('#profile').innerHTML=String(profile(state))
  $('#progress').innerHTML=String(progress(state))
  $('#stream').innerHTML=String(stream(state))
  $('#summary').innerHTML=String(summary(state))
  if(reset||!$('#note'))defaultComposer()
  if(!state.active&&state.collecting)$('#note').placeholder=t('Add details or attach costs…','أضف البيانات أو ملف التكلفة…')
  else $('#note').placeholder=t('Message OriginBridge…','اكتب إلى OriginBridge…')
  if(end)scroller.scrollTop=scroller.scrollHeight
  const tail=next.messages.at(-1)
  if(tail&&tail.id!==before?.id)$('#live').textContent=rtl()?tail.ar:tail.en
  if(overlay.open&&modal&&['summary','activity','compare'].includes(modal[0]))open(...modal)
}
function schedule(){
  clearTimeout(timer)
  if(sending||!state||document.hidden)return
  const delay=state.pending?850:state.active?5000:15000
  timer=setTimeout(refresh,delay)
}
async function refresh(){
  if(sending||!state)return
  const seq=++requestSeq
  try{
    const next=await api('chat/state')
    if(requestSeq===seq)paint(next)
  }catch{if(requestSeq===seq)notice(t('Disconnected. Checking again…','انقطع الاتصال. تجري إعادة المحاولة…'))}
  finally{schedule()}
}
function busy(b){
  sending=b
  $('#frame').classList.toggle('busy',b)
  composer.setAttribute('aria-busy',String(b))
  for(const elem of document.querySelectorAll('[data-do="approve"],.send,[data-do="demo"]'))elem.disabled=b
  $('#note').readOnly=b
  if(!b)schedule()
}
function resize(){
  const note=$('#note')
  note.style.height='1px'
  note.style.height=Math.min(note.scrollHeight,110)+'px'
}
let objectURL=null
function showFile(file) {
  if(objectURL){URL.revokeObjectURL(objectURL);objectURL=null}
  const slot=$('#file-preview')
  if(!slot)return
  slot.hidden=!file
  slot.innerHTML=file?String(h`${icon('file',18)}<bdi>${file.name}</bdi>${cmd('detach',t('Remove','إزالة'),'text-btn','x')}`):''
  if(file&&file.type.startsWith('audio/')){
    objectURL=URL.createObjectURL(file)
    const player=document.createElement('audio')
    player.src=objectURL
    player.controls=true
    player.setAttribute('aria-label',t('Review voice note','استمع للتسجيل'))
    slot.querySelector('bdi').replaceWith(player)
  }
}
function discard(){
  attached=null
  if($('#upload'))$('#upload').value=''
  showFile(null)
}
function attach(file){
  if(!file)return
  const cap=(state.case&&['WAITING_FOR_QUOTES','AWAITING_EVIDENCE'].includes(state.case.state)&&file.name.toLowerCase().endsWith('.pdf'))?2:4
  if(!file.size||file.size>cap*1024*1024){
    notice(t('Choose a nonempty file up to '+cap+' MB.','اختر ملفاً حتى '+cap+' ميغابايت.'))
    discard()
    return
  }
  attached=file
  showFile(file)
  notice()
  $('#note').focus()
}
async function post({text='',action='',file=null,fromBox=false}){
  if(sending||recorder||(!text.trim()&&!action&&!file))return
  const holder=state.active||''
  const data={mid:stamp(),expected:holder,text:text.trim(),action,lang:t('en','ar')}
  let body=data
  if(file){
    body=new FormData()
    for(const k of ['mid','expected','lang','text'])body.set(k,data[k])
    body.set('file',file,file.name)
  }
  const seq=++requestSeq
  busy(true)
  clearTimeout(timer)
  let delay=setTimeout(()=>notice(file?t('Reading the attachment…','قراءة المرفق…'):t('Checking the case…','مراجعة الشحنة…')),300)
  try{
    const next=await api(file?'chat/attachment':'chat/message',body)
    if(seq!==requestSeq)return
    if(fromBox){$('#note').value='';resize();discard()}
    paint(next,{move:true})
    notice()
  }catch(e){
    notice(e.name==='TimeoutError'?t('Response delayed. Check the latest decision before trying again.','تأخر الرد. تحقق من الحالة قبل إعادة المحاولة.'):e.message)
  }finally{clearTimeout(delay);busy(false)}
}
async function changeScope(key,remove=false){
  ++requestSeq
  busy(true)
  try{
    if(remove)await api(key,undefined,'DELETE')
    paint(remove?await api('chat/state'):await api('chat/focus',{case_id:key}),{move:true})
    notice()
  }catch(e){notice(e.message)}
  finally{busy(false)}
}

function open(act,id){
  const info=dialogContent(act,state,id)
  if(!info)return
  const y=overlay.open&&act===modal?.[0]?overlay.scrollTop:0
  modal=[act,id]
  overlay.innerHTML=String(h`<header><h2 id="overlay-title">${info[0]}</h2>
     <button class="icon" type="button" aria-label="${t('Close','إغلاق')}" data-do="close">${icon('x',20)}</button></header>
     <div class="overlay-body">${info[1]}</div>`)
  overlay.setAttribute('aria-labelledby','overlay-title')
  if(!overlay.open){previous=document.activeElement;overlay.showModal()}
  overlay.scrollTop=y
}

async function microphone(){
  if(recorder){
    if(recorder.state==='recording')recorder.stop()
    return
  }
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){
    notice(t('Recording unavailable. Attach a voice note instead.','التسجيل غير متاح. يمكنك إرفاق ملف صوتي.'))
    return
  }
  let audio
  try{
    const epoch=++guard
    audio=await navigator.mediaDevices.getUserMedia({audio:true})
    if(epoch!==guard){audio.getTracks().forEach(x=>x.stop());return}
    const chunks=[]
    recorder=new MediaRecorder(audio)
    const mic=$('[data-do="mic"]')
    mic.innerHTML=String(icon('stop',18))
    mic.classList.add('recording')
    mic.setAttribute('aria-label',t('Stop recording','إيقاف التسجيل'))
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
    recorder.onstop=()=>{
      clearTimeout(recordingTimer)
      const fmt=recorder.mimeType
      recorder=null
      audio.getTracks().forEach(x=>x.stop())
      mic.innerHTML=String(icon('mic',20))
      mic.classList.remove('recording')
      mic.setAttribute('aria-label',t('Record a voice note','تسجيل رسالة صوتية'))
      const ext=fmt.includes('mp4')?'m4a':fmt.includes('ogg')?'ogg':'webm'
      if(epoch===guard)attach(new File(chunks,'Voice.'+ext,{type:fmt}))
    }
    recorder.start()
    recordingTimer=setTimeout(()=>{if(recorder?.state==='recording')recorder.stop()},44000)
    notice(t('Recording locally. Tap stop to review before sending.','التسجيل محلي. أوقفه قبل الإرسال.'))
  }catch{
    audio?.getTracks().forEach(x=>x.stop())
    recorder=null
    notice(t('Microphone unavailable. You can attach a voice note.','الميكروفون غير متاح. يمكنك إرفاق تسجيل.'))
  }
}

const starters={founder:'Original rescue',directory:'Source serum',sample:'Demo serum',short:'Demo serum 5 days',fast:'Demo serum 9 days',manual:'Demo serum manual',quiet:'Demo serum quiet'}
const startersAr={founder:'تجربة الإنقاذ الأصلية',directory:'توريد السيروم',sample:'تجربة السيروم',short:'تجربة السيروم 5 أيام',fast:'تجربة السيروم 9 أيام',manual:'تجربة السيروم يدوي',quiet:'تجربة السيروم بطيء'}
async function operate(act,id,target){
  if(act==='close')return overlay.close()
  if(sending||!state||recorder&&act!=='mic')return
  if(['demo','prompt','focus','resume','remove','pause','new'].includes(act)&&overlay.open)overlay.close()
  switch(act){
    case 'language':{
      language(!rtl())
      history.replaceState({},'',location.pathname+'?lang='+t('en','ar'))
      paint(state,{reset:true})
      return
    }
    case 'pause':return post({text:t('Pause','توقف')})
    case 'resume':return post({text:t('Resume','استئناف')})
    case 'prompt':return post({text:id})
    case 'prefill':{
      if(overlay.open)overlay.close()
      const note=$('#note')
      if(note.value.trim()){
        notice(t('Finish your draft before choosing another message.','أكمل مسودتك قبل اختيار رسالة أخرى.'))
      }else{
        note.value=id
        resize()
        notice()
      }
      note.focus()
      const sku=note.value.indexOf('SKU-01')
      if(sku!==-1)note.setSelectionRange(sku,sku+6)
      return
    }
    case 'demo':return post({text:id==='sample'?t('Sample · '+state.sample_prompt.en,'تجربة · '+state.sample_prompt.ar):(rtl()?startersAr:starters)[id]})
    case 'new':await post({text:t('New shipment','شحنة جديدة'),fromBox:true});$('#note').focus();return
    case 'focus':return changeScope(id)
    case 'remove':return changeScope(id,true)
    case 'fixture-pdf':return $('#inp-supplier-pdf')?.click()
    case 'fixture':
      if(attached||$('#note').value.trim())return notice(t('Send or clear your draft before loading a sample.','أرسل المسودة أو امسحها قبل استخدام عينة.'))
      return post({action:id})
    case 'approve':return post({action:id})
    case 'copy':{
      const draft=state.messages.find(m=>m.id===Number(id))?.forward
      if(draft){
        await navigator.clipboard.writeText(rtl()?draft.ar:draft.en)
        target.textContent=t('Copied','نُسخت')
      }
      return
    }
    case 'attach':return $('#upload').click()
    case 'detach':return discard()
    case 'mic':return microphone()
    default:open(act,id)
  }
}
async function init(){
  try{
    const focus=params.get('case')
    const next=focus?await api('chat/focus',{case_id:focus}):await api('chat/state')
    if(focus)history.replaceState({},'',location.pathname+'?lang='+t('en','ar'))
    paint(next,{move:!!next.active,reset:true})
    notice()
    schedule()
  }catch(e){
    if(params.get('case')){
      params.delete('case')
      history.replaceState({},'',location.pathname+'?lang='+t('en','ar'))
      await init()
      notice(t('That shipment is unavailable in this session.','هذه الشحنة غير متاحة في الجلسة.'))
    }else notice(e.message,true)
  }
}
document.addEventListener('click',e=>{
  const btn=e.target.closest('[data-do]')
  if(!btn)return
  const {do:act,value}=btn.dataset
  if(act==='reload'){init();return}
  operate(act,value,btn).catch(err=>notice(err.message))
})
composer.addEventListener('submit',e=>{
  e.preventDefault()
  post({text:$('#note').value,file:attached,fromBox:true})
})
composer.addEventListener('input',e=>{if(e.target.id==='note')resize()})
scroller.addEventListener('change',e=>{
  if(e.target.id!=='inp-supplier-pdf')return
  const file=e.target.files[0]
  e.target.value=''
  if(!sending&&!recorder&&state&&!overlay.open)attach(file)
})
composer.addEventListener('change',e=>{if(e.target.id==='upload')attach(e.target.files[0])})
composer.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.target.id==='note'){
    e.preventDefault()
    composer.requestSubmit()
  }
})
overlay.addEventListener('submit',e=>{
  if(e.target.id==='chat-cite'){
    e.preventDefault()
    const gate=state.gate
    if(!gate||gate.action!==e.target.dataset.gate||state.paused){
      overlay.close()
      return notice(t('The request changed. Ask for status.','تغيّر الطلب. اطلب الحالة أولاً.'))
    }
    const data=new FormData(e.target)
    const ref=data.get('reference').trim(), slot=data.get('slot')
    const cmd=gate.type==='materials_seal'?t('CHECKED ','تحققت ')+gate.code:t(gate.command,gate.command_ar)
    overlay.close()
    return post({text:cmd+' '+slot+' '+ref})
  }
  if(e.target.id!=='edit-timing')return
  e.preventDefault()
  const n=Number($('#amount').value)
  const reserve=$('#constraint').value==='reserve'
  overlay.close()
  // These are exact edit commands. Keep the numeral for the server to validate.
  const enUnit=n===1?'day':'days'
  const arUnit=({few:'أيام',many:'يوماً'})[new Intl.PluralRules('ar').select(n)]||'يوم'
  post({text:reserve?t(`Reserve ${n} ${enUnit}`,`احجز ${n} ${arUnit}`):t(`Set deadline to ${n} ${enUnit}`,`حدد المهلة ${n} ${arUnit}`)})
})
overlay.addEventListener('change',e=>{
  if(e.target.id!=='constraint')return
  const reserve=e.target.value==='reserve'
  $('#amount').min=reserve?'0':'1'
  $('#amount').value=reserve?state.case.post_delivery_days:Math.max(1,state.case.remaining+state.case.post_delivery_days)
})
overlay.addEventListener('click',e=>{
  const b=overlay.getBoundingClientRect()
  if(e.target===overlay&&(e.clientX<b.x||e.clientX>b.right||e.clientY<b.y||e.clientY>b.bottom))overlay.close()
})
overlay.addEventListener('close',()=>{
  // The close event is queued. Keep the user's new focus if they already
  // started typing or opened another dialog before this event was delivered.
  if(overlay.open)return
  modal=null
  if(document.activeElement===document.body&&previous?.isConnected)previous.focus({preventScroll:true})
  previous=null
})
window.addEventListener('pagehide',()=>{
  ++guard
  if(recorder?.state==='recording')recorder.stop()
  clearTimeout(timer)
})
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){clearTimeout(timer);if(recorder?.state==='recording')recorder.stop()}
  else refresh()
})
window.addEventListener('pageshow',e=>{if(e.persisted)refresh()})
document.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()})
document.addEventListener('drop',e=>{
  if(e.dataTransfer.files.length){e.preventDefault();if(!sending&&state&&!overlay.open)attach(e.dataTransfer.files[0])}
})
init()
