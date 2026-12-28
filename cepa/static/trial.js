// Participant choices remain in this page's memory. Only a manual file export leaves the page.
import {h,$,t,rtl,aed,days} from './ui.js'
const root=$('#trial')
const ar=new URLSearchParams(location.search).get('lang')==='ar'
root.setAttribute('aria-label',ar?'تجربة المراجع':'Operator exercise')
document.documentElement.lang=ar?'ar':'en'
document.documentElement.dir=ar?'rtl':'ltr'
document.title=t('OriginBridge · Desk exercise','OriginBridge · تجربة مراجعة')
const answers={
  format:'OriginBridge voluntary desk exercise v1', language:ar?'ar':'en',
  limits:'Self-report, fixed fictional case, no identity verification. Durations include reading and interruptions. Different tasks. No inference of time saved or purchase commitment.',
  steps:[], used_hint:false, visibility_changes:0
}
let stage='start',started,exercise
const elapsed=()=>Math.round((performance.now()-started)/100)/10
const header=(extra='')=>h`<header><div class="mark" dir="ltr"><svg width="34" height="34" aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">
  <rect width="40" height="40" rx="11" fill="#075e4f"/>
  <g fill="none" stroke="#fff" stroke-width="3.35">
    <path d="M7.8 29V21a12.2 12.2 0 0 1 24.4 0v8"/>
    <path d="M14 29V21a6 6 0 0 1 12 0v8" stroke="#a9f0d4"/>
  </g>
  <path fill="#fff" d="M5.5 27H34.5V30.5H5.5z"/>
</svg>
OriginBridge</div>${extra}</header>`
const roleNames=[['forwarder','Freight forwarder','وكيل شحن'],['broker','Customs broker','مخلّص جمركي'],['exporter','Manufacturer or exporter','مصنّع أو مصدّر'],['buyer','Importer or buyer','مستورد أو مشترٍ'],['observer','Judge, student or other reviewer','محكّم أو طالب أو مراجع آخر']]
const offerNames=[['a','A','A'],['b','B','B'],['both','Both','كلاهما'],['neither','Neither','لا أحد'],['unclear','I need more evidence','أحتاج إلى مزيد من الأدلة']]
function select(key,en,arabic,items){
 return h`<label for="${key}">${t(en,arabic)}</label><select required name="${key}" id="${key}">
    <option value="">${t('Select an answer','اختر إجابة')}</option>
    ${items.map(([v,e,a])=>h`<option value="${v}">${t(e,a)}</option>`)}
  </select>`
}
function visibleChoice(name,options,value){
 const item=options.find(([k])=>k===value)
 return h`<div class="fact"><span class="caption">${name}</span><b>${item?t(item[1],item[2]):'—'}</b></div>`
}
function render(name,html){
 stage=name
 root.classList.toggle('work',name==='work')
 root.innerHTML=String(html)
 window.scrollTo({top:0,behavior:'instant'})
 $('h1').setAttribute('tabindex','-1')
 $('h1').focus({preventScroll:true})
 started=performance.now()
}
function start(){
 render('start',h`${header(h`<a lang="${ar?'en':'ar'}" href="/trial/${ar?'':'?lang=ar'}">${t('العربية','English')}</a>`)}
 <div class="start">
   <section class="lead">
    <div class="kicker">${t('DUBAI TO MUMBAI    /    DESK EXERCISE','دبي إلى مومباي    /    تجربة مراجعة')}</div>
    <h1>${t('Would you change the bottle?','هل تغيّر العبوة؟')}</h1>
    <p>${t('Read two supplier offers. Record your own decision, then try the shipment in OriginBridge. You can disagree or stop at any time.',
     'اقرأ عرضين وسجّل قرارك أولاً، ثم جرّب الشحنة في أوريجن بريدج. يمكنك الاختلاف أو التوقف في أي وقت.')}</p>
    <p>${t('Use the fictional sample only. No supplier will be contacted.','استخدم المثال الافتراضي فقط. لن نتواصل مع أي مورّد.')}</p>
   </section>
   <form id="intro">
     <h2>${t('Before you start','قبل البدء')}</h2>
     ${select('role','Which role best describes you?','ما دورك؟',roleNames)}
     ${select('seen','Have you seen this case before?','هل رأيت هذه الحالة من قبل؟',[['no','No','لا'],['yes','Yes','نعم'],['unsure','Not sure','غير متأكد']])}
     <p class="caption">${t('Your answers, time and progress stay on this page. You can download a report to share yourself. Close the tab to discard your answers.',
       'تبقى إجاباتك والمدة والتقدّم في هذه الصفحة. يمكنك تنزيل تقرير لمشاركته بنفسك. أغلق الصفحة للتخلّص من إجاباتك.')}</p>
     <button type="submit">${t('Start the review','ابدأ المراجعة')}</button>
   </form>
 </div>
 <p class="note">${t('The app processes the sample on its server. Simulated cases are scoped to your browser session for up to 24 hours. No login. No personal details needed.',
   'يعالج الخادم العينة فقط. تبقى ملفات المحاكاة مرتبطة بجلسة متصفحك لمدة تصل إلى 24 ساعة. لا يلزم تسجيل الدخول أو تقديم بيانات شخصية.')}</p>`)
}
function choiceFields(second){
 return h`${select(second?'after':'before',second?'After using the desk, which offer can meet the deadline?':'Which offer can meet the deadline?',
  second?'بعد التجربة، أي عرض يفي بالمهلة؟':'أي عرض يفي بالمهلة؟',offerNames)}
 ${select('cost','Who bears the extra cost if the selling price stays fixed and nobody contributes?',
   'من يتحمّل التكلفة الإضافية إذا بقي سعر البيع ثابتاً دون مساهمة من أحد؟',
   [['exporter','The factory','المصنع'],['importer','The importer','المستورد'],['forwarder','The forwarder','وكيل الشحن'],['unclear','Unsure','غير متأكد']])}`
}
function manual(){
 render('manual',h`${header(t('1 of 3 · Your call','١ من ٣ · قرارك'))}
 <form id="manual">
   <div class="kicker">${t('SAMPLE ORDER   /   RETAIL BOTTLES','طلب افتراضي   /   عبوات التجزئة')}</div>
   <h1>${t('The bank allows twelve days.','مهلة البنك اثنا عشر يوماً.')}</h1>
   <p>${t('A Dubai factory can replace an imported bottle for a serum shipment. The current supply costs','يمكن لمصنع في دبي استبدال عبوة مستوردة لشحنة مصل. التكلفة الحالية')}
      ${aed(exercise.original)}. ${t('Assume both offers meet the material requirements and are valid today. Delivery starts today.','افترض أن العرضين يفيان بمتطلبات المادة وصالحان اليوم. تبدأ مدة التوصيل اليوم.')}</p>
   <div class="rows">${exercise.offers.map(o=>h`<section class="offer">
    <h2>${t('Supplier','المورّد')} <bdi>${o.supplier}</bdi></h2>
    <b>${aed(o.aed)}</b>
    <p>${t('Price held for','صلاحية السعر')} ${days(o.quote_days)}<br>${t('Delivery in','التسليم خلال')} ${days(o.days)}</p>
   </section>`)}</div>
   ${choiceFields(false)}
   <div class="actions"><button type="submit">${t('Keep my answer and try the desk','احتفظ بإجابتي وجرّب المكتب')}</button></div>
 </form>`)
}
function desk(){
 render('work',h`<div class="bar">
   <h1>${t('2 of 3 · Review both standard quotes with twelve days. Stop at the cost split.','٢ من ٣ · راجع العرضين العاديين بمهلة ١٢ يوماً. توقّف عند توزيع التكاليف.')}</h1>
   <span id="live" role="status">${t('Opening…','جارٍ الفتح…')}</span>
   <button id="help" class="alt" type="button" aria-expanded="false" aria-controls="hint">${t('Hint','تلميح')}</button>
   <button id="finish" class="finish" type="button">${t('Finish or stop','إنهاء أو توقف')}</button>
 </div>
 <div id="hint" hidden>${t('Keep the serum sample. Find a supplier, approve the simulated request, then read its standard PDF. Follow the decision and repeat for the next supplier. No need to seal the record. If you get stuck, choose Finish or stop.',
  'استخدم مثال المصل. ابحث عن مورّد ووافق على الطلب الافتراضي ثم اقرأ عرض PDF العادي. اتبع القرار وكرّر مع المورّد التالي. لا يلزم ختم السجل. إذا تعذّر إكمال التجربة اختر إنهاء أو توقف.')}</div>
 <iframe id="desk" title="${t('Sample shipment desk','مكتب الشحن التجريبي')}" src="/?deskTrial=1${ar?'&lang=ar':''}"></iframe>`)
 $('#help').onclick=()=>{
   answers.used_hint=true
   const hide=!$('#hint').hidden
   $('#hint').hidden=hide
   $('#help').setAttribute('aria-expanded',String(!hide))
 }
 $('#finish').onclick=()=>{
   answers.desk_elapsed_s=elapsed()
   feedback()
 }
}
const validSteps=new Set(['outside_sample','opened','started','replanned','hold','review','sealed','pending','escalated'])
window.addEventListener('message',e=>{
 if(stage!=='work'||e.origin!==location.origin||e.source!==$('#desk')?.contentWindow||
    e.data?.kind!=='originbridge:desk-step'||!validSteps.has(e.data.step))return
 const step=e.data.step
 if(step!==answers.steps.at(-1)?.step&&answers.steps.length<160)answers.steps.push({step,at_s:elapsed()})
 $('#live').textContent=step==='review'?t('Ready for feedback','جاهز للتقييم'):step==='outside_sample'?t('Outside sample','خارج المثال'):t('Sample only','مثال فقط')
})
document.addEventListener('visibilitychange',()=>{
 if(document.hidden&&['manual','work','feedback'].includes(stage))answers.visibility_changes++
})
const nexts=[['none','I would not use this','لن أستخدمه'],['unsure','I need more evidence','أحتاج إلى مزيد من الأدلة'],
 ['trial','I would test another sample','سأختبر مثالاً آخر'],['conversation','I would discuss a private trial','أرغب في مناقشة تجربة خاصة']]
function feedback(){
 render('feedback',h`${header(t('3 of 3 · Your assessment','٣ من ٣ · تقييمك'))}
 <form id="feedback">
   <div class="kicker">${t('FEEDBACK   /   STAYS ON THIS PAGE','التقييم   /   يبقى في هذه الصفحة')}</div>
   <h1>${t('What would you do now?','ما قرارك الآن؟')}</h1>
   ${choiceFields(true)}
   ${select('result','How far did you get?','إلى أي نقطة وصلت؟',[
      ['done','I reached the cost split','وصلت إلى توزيع التكاليف'],['blocked','A step blocked me','توقفت عند إحدى الخطوات'],
      ['stopped','I chose to stop','اخترت التوقف'],['other','I tried something different','جرّبت شيئاً آخر']])}
   ${select('next','Would you take another step?','هل ترغب في خطوة أخرى؟',nexts)}
   <label for="comment">${t('What did the desk miss or make harder? Optional.','ما الذي أغفله المكتب أو جعله أصعب؟ اختياري.')}</label>
   <textarea id="comment" name="comment" maxlength="600" dir="auto" aria-describedby="limits"></textarea>
   <span id="limits" class="caption">${t('Omit names, company information and shipment details. No answer is an order or a purchase commitment.','لا تكتب الأسماء أو بيانات الشركات أو الشحنات. لا تشكّل الإجابات طلباً أو التزاماً بالشراء.')}</span>
   <div class="actions"><button type="submit">${t('Review my report','راجع تقريري')}</button></div>
 </form>`)
}
function report(){
 const observed=answers.steps.some(r=>r.step==='review')
 const values=answers.steps.map(s=>s.step)
 answers.reached_standard_review=observed
 answers.replanned=values.includes('replanned')
 answers.nonstandard_path=values.some(x=>['escalated','outside_sample','hold'].includes(x))
 const payload=JSON.stringify(answers,null,2)
 render('report',h`${header(t('Private report','تقرير خاص'))}
 <section class="saved">
    <div class="kicker">${t('NO FEEDBACK HAS BEEN SENT','لم يتم إرسال أي تقييم')}</div>
    <h1>${t('Your decision, before and after','قرارك قبل التجربة وبعدها')}</h1>
    <p>${t('Your answers are yours to keep. Check the report before choosing whether to share it with the person who invited you.',
      'يمكنك الاحتفاظ بإجاباتك. راجع التقرير قبل اختيار مشاركته مع من دعاك للتجربة.')}</p>
    <div class="readout">
      ${visibleChoice(t('First choice','الاختيار الأول'),offerNames,answers.independent.before)}
      ${visibleChoice(t('After review','بعد المراجعة'),offerNames,answers.assisted.after)}
      <div class="fact"><span class="caption">${t('Standard case reached review','وصل المثال العادي للمراجعة')}</span>
       <b>${observed?t('Yes','نعم'):t('Not observed','لم يُلاحظ')}</b></div>
    </div>
    <p>${t('The first step was a short decision. The second included operating the desk. Their times cannot establish time saved.',
      'الخطوة الأولى كانت قراراً قصيراً والثانية تشمل تشغيل المكتب. مقارنة المدّتين لا تثبت توفيراً للوقت.')}</p>
    <details><summary>${t('See everything in my file','اعرض كل ما في ملفي')}</summary><pre dir="ltr">${payload}</pre></details>
    <div class="actions"><button id="save" type="button">${t('Save my report','حفظ التقرير')}</button>
     <button type="button" class="alt" id="clear">${t('Discard answers','حذف الإجابات')}</button></div>
    <p class="caption">${t('Clearing answers does not delete a downloaded file or a sample case. Use case history in the desk to remove a case.',
      'حذف الإجابات لا يزيل الملف المنزّل أو الشحنة التجريبية. استخدم السجل في المكتب لحذف شحنة.')}</p>
 </section>`)
 $('#save').onclick=()=>{
   const link=document.createElement('a')
   link.href=URL.createObjectURL(new Blob([payload+'\n'],{type:'application/json'}))
   link.download='OriginBridge-desk-review.json'
   link.click()
   setTimeout(()=>URL.revokeObjectURL(link.href),4000)
 }
 $('#clear').onclick=()=>location.reload()
}
root.addEventListener('submit',evt=>{
 evt.preventDefault()
 const data=Object.fromEntries(new FormData(evt.target))
 if(stage==='start'){answers.reviewer=data;manual()}
 else if(stage==='manual'){answers.independent=data;answers.independent_elapsed_s=elapsed();desk()}
 else if(stage==='feedback'){answers.assisted=data;answers.feedback_elapsed_s=elapsed();report()}
})
async function run(){
 try{
   const res=await fetch('/api/exercises/desk',{signal:AbortSignal.timeout(20000)})
   if(!res.ok)throw new Error()
   exercise=await res.json()
   if(exercise.bank_days!==12||exercise.offers.length!==2)throw new Error()
   answers.case=exercise
   start()
 }catch{
   render('error',h`<h1>${t('Sample unavailable','المثال غير متاح')}</h1><a href="">${t('Try again','أعد المحاولة')}</a>`)
 }
}
run()
