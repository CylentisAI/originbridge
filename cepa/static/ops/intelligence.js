import {h,t,rtl,days,aed,date,num} from '../ui.js'
import {icon} from '../channel-view.js'
import {basisTitle} from '../destinations.js'
const loc=a=>a?.[rtl()?1:0]||'—'
const role=k=>k==='research'?t('Research analyst','محلّل الأبحاث'):t('Introductions coordinator','منسّق التعارف')
const title=s=>rtl()?s.ar:s.label
// Consent, introductions and activity use the same wall clock as workspace access.
const studyTime=(d,when)=>h`${date(when,true)}${d.demo&&h` ${t('(real time)','(الوقت الفعلي)')}`}`
const btn=(a,label,key='',cl='')=>h`<button type="button" data-study="${a}" data-key="${key}" class="${cl}">${label}</button>`
const tick=(k,label,required=false)=>h`<label class="i-check"><input name="${k}" type="checkbox" ${required&&h`required`}>${label}</label>`
const pick=(k,title,opts,active='')=>h`<label>${title}<select name="${k}" required>${opts.map(([key,name])=>
  h`<option value="${key}" ${key===active&&h`selected`}>${name}</option>`)}</select></label>`
const yes=x=>x?t('Yes','نعم'):t('No','لا')
const units=s=>s.unit==='each'?t('units','قطعة'):s.unit
const range=b=>b?num(b[0])+' – '+num(b[1]):'—'
function scopeNote(scope,included=false){
 if(scope==='bill_excluded')return h`<p class="i-help">${t(
   'Only the plan is available. A bill covering multiple or indirect inputs cannot prove the purchase change for just this component.',
   'تتوفر الخطة فقط. لا تثبت قائمة تشمل عدة مدخلات أو مواد غير مباشرة التغير في مشتريات هذا المكوّن وحده.')}</p>`
 if(scope!=='single_input_bill')return ''
 return h`<p class="i-help">${included?
   t('This one-input bill covers the selected component. These fields include the shipment’s duty change, claim result and change in UAE purchases. No supplier performance or individual prices are shared.',
     'تغطي قائمة المدخل الواحد المكوّن المحدّد. تشمل هذه الحقول تغيّر الرسم ونتيجة المطالبة وتغيّر المشتريات الإماراتية للشحنة. لا تُشارك تفاصيل أداء الموردين أو الأسعار الفردية.'):
   t('This component is the only input on the bill. The sourcing change and claim result stay private unless you separately include a reconciled outcome.',
     'هذا المكوّن هو المدخل الوحيد في القائمة. يظل تغيّر المشتريات ونتيجة المطالبة خاصّين ما لم تختر مشاركة نتيجة تمت مطابقتها.')}</p>`
}
function proof(d,fields,category,invitations){
 const spec=d.capabilities[category]
 return h`<dl class="i-projection">${[
  [t('Shared component','المكوّن المشترك'),title(spec)],[t('Manufacturing area','منطقة التصنيع'),loc(d.areas[fields.area])],
  [t('Annual demand','الطلب السنوي'),num(fields.annual)+' · '+units(spec)],[t('Frequency','التكرار'),loc(d.frequencies[fields.frequency])],
  [t('Purchasing plan confirmed','تأكيد خطة الشراء'),yes(fields.confirmed)],
  [t('Market','السوق'),fields.corridor],[t('Modelled relief for one shipment','الوفر التقديري لشحنة'),aed(fields.estimate)],
  ...Object.entries(d.signals).map(([k,label])=>[loc(label),k==='unrealised'&&!fields.documented?t('Not shared','غير مشارك'):yes(fields[k])]),
  [t('Documented outcome included','مشاركة نتيجة موثقة'),yes(fields.documented)],
  ...(fields.documented?[[t('Change in local purchases','تغير المشتريات المحلية'),aed(fields.uae_change)],
    [t('Duty reduction','خفض الرسم'),aed(fields.relief)]]:[]),
  [t('Receive in-app invitations','تلقي طلبات داخل التطبيق'),yes(invitations)]
 ].map(([k,v])=>h`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>`
}
function declaration(d){
 const current=d.current
 return h`<section class="card">
    <span class="eyebrow">${d.demo?t('Fictional programme · isolated exercise','برنامج خيالي · محاكاة منفصلة'):t('Manufacturing research · optional','أبحاث التصنيع · اختيارية')}</span>
    <h2>${current?t('You approved one component','وافقت على مشاركة مكوّن واحد'):t('Your shipment stays private','تبقى شحنتك خاصة')}</h2>
    <p>${t('Dubai Chambers could use grouped demand to identify manufacturing needs and common export difficulties. This is a proposed research service. No information is sent to an institution.',
       'يمكن لغرف دبي الاستفادة من الطلب المجمّع لتحديد احتياجات التصنيع وصعوبات التصدير الشائعة. هذه خدمة بحثية مقترحة ولا تُرسل أي معلومات إلى جهة خارجية.')}</p>
    <p class="muted">${t('Only compatible specifications from at least '+d.threshold+' separate businesses can appear together. The analyst receives ranges. No business names, supplier names from your bill, quotes, files or identifiable shipment data enter the report.',
      'يلزم تطابق مواصفات من '+d.threshold+' شركات مستقلة على الأقل. يتلقى المحلل نطاقات فقط دون أسماء المنشآت أو موردي قائمتك أو العروض أو الملفات أو بيانات تحدد الشحنة.')}</p>
    <details><summary>${t('What is retained and who can see it','ما الذي يُحفظ ومن يطلع عليه')}</summary>
      <p>${t('Review the exact input fields below. Approved fields stay with this private installation for your chosen period or until your journal expires, whichever comes first. Research users see fixed groups only. Participants see a size and volume range for their own group.',
       'راجع الحقول المحددة أدناه. تحفظ الموافقة وحقولها في النظام الخاص حتى نهاية المدة المختارة أو انتهاء سجلك، أيهما أسبق. يرى الباحثون المجموعات الثابتة فقط، ويرى المشاركون نطاق حجم مجموعتهم وطلبها.')}</p>
      <p>${t('A coordinator can propose a supplier. You decide separately whether to share a business mailbox. Withdrawing removes the contribution and dependent view. A one-way identifier blocks a second contribution for a year after inclusion. Operator access events are kept for up to 90 days.',
       'يمكن للمنسق اقتراح مورد. توافق بشكل منفصل على مشاركة بريد العمل. يسحب الانسحاب المساهمة والعرض المرتبط. يمنع معرّف أحادي الاتجاه المساهمة مرة ثانية لعام بعد الإدراج. يُحفظ سجل وصول المشغلين مدة تصل إلى ٩٠ يوماً.')}</p>
      <small>${d.term} · ${t('Prior views or notes cannot be recalled.','لا يمكن سحب ما تمت مشاهدته أو تدوينه سابقاً.')}</small>
    </details>
  </section>`
}
function participation(ctx){
 const d=ctx.data,c=d.current,spec=c&&d.capabilities[c.component]
 if(c)return h`<section class="card">
   <span class="eyebrow">${c.closed?t('Protected group closed','أغلقت المجموعة المحمية'):c.held?t('Evidence on hold','الأدلة قيد المراجعة'):c.protected?t('Included in protected research','مدرج في أبحاث محمية'):t('Awaiting a protected group','بانتظار مجموعة محمية')}</span>
   <h2>${title(spec)}</h2>
   <p>${c.held||c.closed?t('Retention ends','ينتهي الاحتفاظ'):t('Approved until','مصرح حتى')} ${studyTime(d,c.expires*1000)} · v${c.version}</p>
   ${c.reference&&h`<p>${t('Private shipment reference','مرجع الشحنة الخاص')} · <bdi>${c.reference}</bdi></p>`}
   ${c.held&&!c.closed&&h`<p class="warning">${t('A source check is unresolved. Research and introductions are on hold. You can withdraw this contribution.',
     'تعذّر التحقق من مصدر البيانات. عُلّق البحث والتعارف. يمكنك سحب هذه المساهمة.')}</p>`}
   ${c.closed&&h`<p class="warning">${t('Researchers and coordinators no longer have access. Your original group cannot be recalculated or replaced during the protection period.',
     'لم يعد للباحثين والمنسقين حق الوصول. لا يمكن إعادة احتساب المجموعة الأصلية أو استبدالها خلال فترة الحماية.')}</p>`}
   ${c.protected&&h`<p data-visibility>${t('Researchers see grouped ranges only.','يرى الباحثون نطاقات مجمّعة فقط.')}
      ${c.referrals?t('Pending requests '+c.pending+' · Active contact releases '+c.released,
                       'طلبات بانتظار قرارك '+c.pending+' · أذونات سارية لمشاركة بيانات التواصل '+c.released)
                    :t('Invitations are off.','طلبات التعارف معطلة.')}</p>`}
   ${c.group&&h`<div class="i-range"><span>${t('Modelled annual demand · participating group','الطلب السنوي النموذجي للمجموعة المشاركة')}</span>
      <strong dir="ltr">${range(c.group.modelled_units)} ${spec.unit==='each'?t('units','قطعة'):spec.unit}</strong>
      <p>${t('Includes your plan. Other participants have not committed to buy. The investment model uses only your private volumes.',
         'يشمل خطتك. لا التزام بالشراء من الآخرين. يستخدم نموذج الاستثمار أحجامك الخاصة فقط.')}</p></div>
      <div class="actions">
       <a class="primary" href="${ctx.href('invest')}">${t('Assess making this component','قيّم تصنيع هذا المكوّن')} ${icon('arrow',15)}</a>
       <a href="${ctx.href('suppliers')}">${t('Explore sources','استكشف التوريد')}</a>
      </div>`}
   <details><summary>${t('Exactly what you approved','تفاصيل الحقول الموافق عليها')}</summary>
     ${scopeNote(c.outcome_scope,!!c.fields.documented)}
     ${c.held?t('A source check failed. The group and introduction requests are suspended. You can still withdraw this contribution.','تعذّر التحقق من المصدر. عُلقت المجموعة وطلبات التعارف. لا يزال بإمكانك سحب المساهمة.'):proof(d,c.fields,c.component,c.referrals)}
     <code dir="ltr">${c.checksum}</code></details>
   <div class="actions">${btn('withdraw',t('Withdraw & delete contribution','سحب الموافقة وحذف المساهمة'),'','danger')}</div>
   <p class="i-help">${t('In WhatsApp you can type “Withdraw research consent”. This removes future access. A coordinator may have kept a copy of details you already shared. Your shipment and supplier permissions stay unchanged.',
      'يمكنك كتابة «اسحب موافقة الدراسة» عبر واتساب لإيقاف الوصول مستقبلاً. قد يحتفظ منسّق بنسخة من بيانات شاركتها سابقاً. تبقى شحنتك وأذونات المورّدين دون تغيير.')}</p>
  </section>`
 if(!d.enrolled)return h`<section class="card"><h2>${t('Participation is by admission','المشاركة بدعوة')}</h2>
   ${d.available&&d.private?h`<form data-share="admit">
     <label>${t('One-time organisation admission','رمز تسجيل المنشأة لمرة واحدة')}
       <input type="password" name="key" maxlength="43" autocomplete="off" required></label>
     <button type="submit">${t('Register without sharing','سجّل دون مشاركة')}</button></form>`:
    h`<p>${t('Real contributions require a private installation, an enrolled business and explicit permission. The local exercise has separate fictional companies.',
      'تتطلب المشاركة الفعلية نظاماً خاصاً ومنشأة مسجلة وصلاحية صريحة. المحاكاة المحلية تستخدم منشآت خيالية منفصلة.')}</p>
      ${ctx.session.can_demo&&h`<a href="${ctx.href('studio')}">${t('Open the live exercise','افتح المحاكاة')}</a>`}`}</section>`
 if(d.cooldown)return h`<p class="card">${t('Contribution withdrawn. The original group has closed. A protected release cannot be recalculated with one business removed.',
   'سُحبت المساهمة وأُغلقت المجموعة. لا يمكن إعادة احتساب المجموعة بعد حذف منشأة واحدة.')}</p>`
 if(!d.options.length)return h`<section class="card">
   <h2>${t('Choose a matching specification first','اختر مواصفة مطابقة أولاً')}</h2>
   <p>${t('A passport needs a component key, exact specification, unit, quantity and annual shipment count. Review the supported specifications below.',
       'يحتاج الجواز إلى رمز مكوّن ومواصفة دقيقة ووحدة وكمية وعدد شحنات سنوي. راجع المواصفات المدعومة أدناه.')}</p>
   <div class="actions"><a class="primary" href="${ctx.href('products')}">${t('Open a passport','افتح جوازاً')}</a>
     ${d.demo&&h`<a href="${ctx.href('studio')}">${t('Load the bottles in F','حمّل العبوات من السيناريو F')}</a>`}</div>
 </section>`
 const selected=d.options.find(x=>x.lot===ctx.case?.case_id&&x.with_outcome)||d.options.find(x=>x.lot===ctx.case?.case_id)||d.options[0]
 return h`<section class="card">
    <span class="eyebrow">${t('Your contribution','مساهمتك')}</span>
    <h2>${t('Review one compatible component','راجع مكوّناً متوافقاً واحداً')}</h2>
    ${d.options.some(x=>x.linked)&&h`<p>${t('Choose one shipment as evidence for one annual plan. Multiple lots of the same product are alternatives. Shipment references stay private.',
       'اختر شحنة واحدة لتوثيق خطة سنوية واحدة. الشحنات المتعددة للمنتج خيارات بديلة وتبقى مراجع الشحنات خاصة.')}</p>`}
    <form data-share="preview">
      ${pick('source',t('Passport and specification','الجواز والمواصفة'),d.options.map(x=>[x.source,
         [x.sku+' · v'+x.version,title(d.capabilities[x.component]),x.reference,x.preview.corridor].filter(Boolean).join(' · ')]),selected.source)}
       <div data-source-detail class="muted"></div>
      <div class="pairs">${pick('area',t('Manufacturing area','منطقة التصنيع'),[['',t('Choose an area','اختر المنطقة')],...Object.entries(d.areas).map(([k,v])=>[k,loc(v)])])}
         ${pick('days',t('Retention limit','حد الاحتفاظ'),[7,30,90].map(n=>[n,days(n)]),30)}</div>
      ${tick('confirmed',t('I confirm this annual purchasing plan. This is not a purchase order.','أؤكد خطة الشراء السنوية. هذا ليس أمر شراء.'))}
      ${tick('local_gap',t('I still need a suitable local manufacturing option.','ما زلت أبحث عن خيار تصنيع محلي ملائم.'))}
      <div data-actuals>${tick('procurement',t('Include documented local sourcing, claim status and duty change for this shipment. A correction ends this consent.','أدرج التوريد المحلي الموثق وحالة الطلب وتغير الرسم. ينهي التصحيح هذه الموافقة.'))}</div>
      ${tick('invitations',t('Let a coordinator propose introductions here. Keep my contact details private for now.','اسمح للمنسق باقتراح تعارف هنا. أبقِ بيانات التواصل خاصة حالياً.'))}
      <div class="actions"><button type="submit">${t('Preview exact fields','راجع الحقول المحددة')}</button></div>
    </form>
    <div data-preview></div>
   </section>`
}
function requests(d){
 if(!d.current?.referrals||d.current.held)return ''
 return h`<section class="card">
   <h2>${t('Voluntary introductions','التعارف الاختياري')}</h2>
   ${!d.invitations.length&&h`<p class="muted">${t('No requests yet. The coordinator cannot see your identity.','لا طلبات حالياً. لا يستطيع المنسق معرفة هويتك.')}</p>`}
   ${d.invitations.map(r=>h`<article><h3 dir="auto">${r.supplier.name}</h3>
     <p>${t('Candidate only. Confirm compatibility and capacity separately. No quotation or order has been requested.','مرشح فقط. تحقق من التوافق والقدرة بشكل منفصل. لم يُطلب عرض أو طلب شراء.')}</p>
     ${r.approved===1?h`<p>${t('Contact released to coordinator','تم الإفصاح للمنسق عن وسيلة التواصل')} · <bdi>${r.contact} · ${r.mailbox}</bdi></p>
       ${btn('retract',t('Revoke access','إلغاء الإذن'),r.id,'danger')}`:
       h`<form data-share="contact" data-id="${r.id}">
       ${d.demo?h`<p>${t('Practice contact','تواصل تجريبي')} · <bdi>procurement@sidr.example</bdi></p>`:
         h`<div class="pairs"><label>${t('Business alias','اسم العمل')}<input name="contact" required maxlength="65" autocomplete="off"></label>
         <label>${t('Work mailbox','بريد العمل')}<input name="mailbox" type="email" maxlength="120" required autocomplete="off"></label></div>`}
       ${tick('confirm',t('I authorise the coordinator to use this contact only to arrange this introduction.','أصرّح للمنسق باستخدام بيانات التواصل لترتيب هذا التعارف فقط.'),true)}
       <div class="actions"><button type="submit" class="primary">${t('Release contact','إتاحة وسيلة التواصل')}</button>
       ${r.approved===0?t('Declined','مرفوض'):btn('decline',t('Decline','رفض'),r.id)}</div></form>`}
      <small>${t('Expires','ينتهي')} ${studyTime(d,r.expires*1000)}</small>
   </article>`)}
  </section>`
}
function lab(d){
 if(!d.demo)return ''
 const can=!d.has_group||d.current&&!d.current.protected&&!d.current.held&&!d.current.closed
 return h`<section class="card i-lab">
   <span class="eyebrow">${t('Isolated exercise','محاكاة مستقلة')}</span>
   <h2>${t('Investigate local manufacturing','استكشف التصنيع المحلي')}</h2>
   <p>${t('Run the origin and document checks on a fictional group. The exercise includes packaging, metal profiles and a group below the privacy threshold.',
     'نفّذ فحوص المنشأ والوثائق لمجموعة خيالية من شركات التغليف والمقاطع المعدنية وفئة لا تبلغ الحد الأدنى للخصوصية.')}</p>
   ${can&&h`<p>${d.current?t('Your approved exercise data will be included in a compatible group if the checks pass.','ستدخل بيانات المحاكاة الموافق عليها في مجموعة مطابقة عند اجتياز الفحوص.'):
     t('To include your test shipment, approve its exact fields first. You can also use the fictional group alone.',
        'لإدراج شحنتك التجريبية، اعتمد الحقول أولاً. يمكنك الاكتفاء بالمجموعة الخيالية.')}</p>
     ${btn('create',d.has_group?t('Prepare a separate group','تحضير مجموعة منفصلة'):t('Run the fictional study','تشغيل الدراسة الخيالية'),'','primary')}`}
   ${d.has_group&&h`<p>${t('Open a separate role in a new tab. Access lasts four hours in real time.','افتح دوراً منفصلاً في تبويب جديد. يستمر الوصول أربع ساعات بالتوقيت الفعلي.')}</p>
      <div class="actions">${btn('role',role('research'),'research')}${btn('role',role('introductions'),'introductions')}</div>
      <div data-invite></div>`}
   ${d.roles.length>0&&h`<details><summary>${t('Revoke a role','إلغاء صلاحية')}</summary>
     ${d.roles.map(x=>h`<div class="actions"><span>${role(x.capacity)} · ${x.id.slice(-5)}</span>${btn('close',t('Revoke','إلغاء'),x.id,'danger')}</div>`)}
    </details>`}
 </section>`
}

function specification(d){
 return h`<section class="card">
  <details><summary>${t('Supported component specifications','المواصفات المدعومة')}</summary>
  <p>${t('Use the exact label and key on your passport. Verify the detailed tolerances and certification with a supplier before ordering.','استخدم الاسم والرمز المطابقين في الجواز. تحقق من السماحات والشهادات مع المورد قبل الطلب.')}</p>
  ${Object.entries(d.capabilities).map(([k,s])=>h`<p><bdi>${k} · ${s.label}</bdi><br>${rtl()&&s.ar}
     <small dir="ltr">${s.hs} / ${s.unit} · ${s.product} · ${s.category}</small></p>`)}
  </details>
  <details><summary>${t('Your consent history','سجل الموافقات')}</summary>
   ${d.history.length?d.history.map(x=>h`<p>${studyTime(d,x.at)} · ${x.topic.replaceAll('_',' ')} · ${x.digest.slice(0,10)}</p>`):t('No decisions yet.','لا قرارات حالياً.')}
  </details>
 </section>`
}
export function render(ctx){
 const {el,data:d}=ctx
 el.innerHTML=String(h`<div class="i-space">
   <div class="stack">${declaration(d)}${participation(ctx)}${requests(d)}</div>
   <div class="stack">${lab(d)}${specification(d)}
     <section class="card"><h3>${t('Invest or source?','الاستثمار أم التوريد؟')}</h3>
       <p>${t('Test your own run sizes, margins and production capacity. Grouped research does not change your private forecast.',
        'اختبر أحجامك وهوامشك وقدرتك الإنتاجية. لا تغير الأبحاث توقعاتك الخاصة.')}</p>
       <a href="${ctx.href('invest')}">${t('Compare options','قارن الخيارات')} ${icon('arrow',14)}</a>
     </section></div>
 </div>`)
 const preview=el.querySelector('[data-share=preview]'),slot=el.querySelector('[data-preview]')
 let draft,active,generation=0
 function reset(){
    generation++
    const picked=d.options.find(x=>x.source===preview.elements.source.value)
    if(picked?.source!==active){
      active=picked?.source
      for(const k of ['confirmed','local_gap','procurement','invitations'])preview.elements[k].checked=false
    }
    const note=preview.querySelector('[data-source-detail]')
    note.innerHTML=String(picked?h`<bdi>${picked.reference||picked.sku}</bdi> · <bdi>${picked.preview.corridor} · ${picked.line}</bdi>
         ${picked.lot_version&&h` · ${t('Linked edition','الإصدار المرتبط')} v${picked.lot_version}`}
         · ${num(picked.preview.annual)} ${units(d.capabilities[picked.component])} ${t('per year','سنوياً')}
         <br>${basisTitle(picked.comparison_basis)} · ${t('Amounts rounded to whole dirhams','القيم مقرّبة لأقرب درهم')}
         ${picked.assumed_surcharge_pct>0&&h` · ${t('Assumed add-on on basic duty','زيادة مفترضة على الرسم الأساسي')} <bdi>${picked.assumed_surcharge_pct}%</bdi>`}
         ${scopeNote(picked.outcome_scope)}`:'')
    const box=preview.querySelector('[data-actuals]')
    box.hidden=!picked?.with_outcome
    if(box.hidden)preview.elements.procurement.checked=false
    draft=null;slot.replaceChildren()
 }
 if(preview){reset();preview.oninput=reset;preview.onchange=reset}
 el.onsubmit=async e=>{
   e.preventDefault()
   const f=e.target,cmd=f.dataset.share,button=f.querySelector('[type=submit]'),args=new FormData(f)
   button.disabled=true
   try{
     if(cmd==='preview'){
       const started=generation
       const payload={source:args.get('source'),area:args.get('area'),confirmed:args.has('confirmed'),local_gap:args.has('local_gap'),
         procurement:args.has('procurement'),invitations:args.has('invitations'),days:Number(args.get('days')),consent:false,purpose:d.term}
       const result=await ctx.act('preview',payload)
       if(started!==generation||!preview.isConnected)return
       if(!result.receipt)return ctx.refresh()
       draft={...payload,receipt:result.receipt,consent:true}
       slot.innerHTML=String(h`<section class="i-summary">
         <h3>${t('Confirm the release fields','تأكيد حقول المشاركة')}</h3>
         ${scopeNote(result.outcome_scope,!!result.fields.documented)}
         ${proof(d,result.fields,result.component,payload.invitations)}
         ${d.demo&&h`<p class="muted">${t('Consent expires in real time. Advancing the exercise clock leaves this deadline unchanged.',
            'تنتهي صلاحية الموافقة بحسب الوقت الفعلي. تقديم ساعة المحاكاة لا يغيّر هذا الموعد.')}</p>`}
         <form data-share="consent">
         ${tick('consent',t('Allow these fields only for grouped manufacturing research, for up to '+draft.days+' days. I can withdraw at any time.',
            'أسمح باستخدام هذه الحقول فقط لأبحاث التصنيع المجمعة لمدة تصل إلى '+draft.days+' يوماً. يمكنني الانسحاب في أي وقت.'),true)}
         <button class="primary" type="submit">${t('Approve contribution','اعتماد المساهمة')}</button>
         </form></section>`)
       slot.scrollIntoView({block:'start'})
       return
     }
     if(cmd==='consent'){
       if(!draft||!args.has('consent'))return
       await ctx.act('consent',draft)
     }else if(cmd==='contact'){
       await ctx.act('answer',{id:f.dataset.id,confirm:args.has('confirm'),decision:'approve',
         contact:args.get('contact'),mailbox:args.get('mailbox')})
     }else if(cmd==='admit'){
       await ctx.act('admit',{confirm:true,key:args.get('key')})
     }else return
     await ctx.refresh()
     ctx.notice(t('Your permissions have been recorded.','سُجلت الصلاحيات.'))
   }catch(error){
     if(error?.name!=='AbortError')ctx.notice(error.message,true)
   }finally{button.disabled=false}
 }
 el.onclick=async e=>{
   const b=e.target.closest('[data-study]')
   if(!b)return
   const {study:a,key}=b.dataset
   if(a==='withdraw'&&!confirm(t('Delete your contribution and any dependent group and introduction?','حذف المساهمة ومجموعتها وطلبات التعارف المرتبطة؟')))return
   if(a==='close'&&!confirm(t('Revoke this role now?','إلغاء هذا الدور الآن؟')))return
   b.disabled=true
   try{
     if(a==='role'){
       el.querySelector('[data-invite]').replaceChildren()
       const out=await ctx.act('role',{role:key,confirm:true})
       if(!out.key)return ctx.refresh()
       const link='/industry?lang='+ctx.lang+'#'+out.key
       await ctx.refresh()
       const target=document.querySelector('[data-section=intelligence] [data-invite]')
       if(target){
          target.innerHTML=String(h`<div class="i-enter"><span class="eyebrow">${role(key)} · ${out.id.slice(-5)}</span>
           <a target="_blank" rel="noopener noreferrer" data-capacity="${key}" class="primary" href="${link}">${t('Enter role in new tab','فتح الدور في تبويب جديد')} ${icon('arrow',16)}</a>
           <p>${t('Private link. Keep it in this exercise.','رابط خاص. أبقِه داخل التجربة.')}</p></div>`)
          target.querySelector('a').focus()
       }
       return
     }
     if(a==='retract'||a==='decline')await ctx.act('answer',{id:key,decision:a,confirm:true})
     else await ctx.act(a,{confirm:true,id:key})
     await ctx.refresh()
     if(a==='create')ctx.notice(t('Fixed groups are ready for the separate research view.','المجموعات جاهزة للعرض البحثي المنفصل.'))
   }catch(error){
     if(error?.name!=='AbortError')ctx.notice(error.message,true)
   }finally{b.disabled=false}
 }
}
