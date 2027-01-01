import {h,$,t,rtl,date} from '../ui.js'
import {icon} from '../channel-view.js'
export function render(ctx){
 const {el,case:c,session:s,data:d,href}=ctx
 const resume=s.has_demo
 const b=(act,title,cl='',id='')=>h`<button type="button" class="${cl}" data-studio="${act}" data-mode="${id}">${title}</button>`
 const link=(tab,title)=>h`<a href="${href(tab)}">${title} ${icon('arrow',15)}</a>`
 const card=(l,title,details,actions,extra='')=>h`<div class="s-scene"><h3><span class="s-letter">${l}</span>${title}</h3><p>${details}</p><div class="actions">${actions}</div>${extra}</div>`
 const ready=c?.has_pack
 const cap=(key,label,active,off)=>h`<div class="s-cap"><dt>${label}</dt><dd class="${d.tools[key]?'':'off'}">${d.tools[key]?active:off}</dd></div>`
 const doclink=h`<a download href="/static/OriginBridge-shipment.xlsx">${icon('download',16)} ${t('Sample cost sheet','جدول تكلفة تجريبي')}</a>`
 const startGoal=t('I need to ship this serum to Mumbai in 15 days. I can spend AED 15,000 extra if it protects delivery.','أحتاج شحن السيروم إلى مومباي خلال ١٥ يوماً. أستطيع دفع ١٥ ألف درهم إضافية لضمان التسليم.')
 const instructions=t('Use a fictional objective. For example, say “'+startGoal+'” and attach the sheet. Check the quantities and mandate before activating the supplier phones.','قل على سبيل المثال «'+startGoal+'» ثم أرفق الجدول. تحقق من الكميات والتفويض قبل تفعيل هواتف الموردين.')
 const label=resume?t('Resume exercise','استئناف المحاكاة'):t('Enter isolated exercise','فتح محاكاة مستقلة')
 const status=new Date(s.clock).toLocaleString(t('en-GB','ar-AE'),{timeZone:'Asia/Dubai',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'})
 const tools=h`<section class="card"><h3>${t('What’s connected','حالة الاتصال')}</h3>
   <dl class="s-tools">
   <div class="s-cap"><dt>${t('WhatsApp','واتساب')}</dt><dd>${t('Local transport','نقل محلي')}</dd></div>
   ${cap('voice',t('Voice notes','رسائل صوتية'),t('Local reader','قارئ محلي'),t('Type your objective','اكتب هدفك'))}
   ${cap('model',t('Language','اللغة'),t('On-device model configured','نموذج محلي مهيأ'),t('Built-in intents','أوامر مدمجة'))}
   ${cap('photos',t('Photos','الصور'),t('Local OCR','قراءة محلية'),t('PDF or text','مستند أو نص'))}
   </dl>
   <p><small>${t('No external conversations, orders or filings. Signatures prove local record integrity only.','لا محادثات خارجية أو طلبات أو تقديمات. التوقيع يثبت سلامة السجل المحلي فقط.')}</small></p>
   <div class="actions">
     <a href="/protocol?lang=${ctx.lang}">${t('Try MCP & signatures','تجربة الأدوات والتوقيع')}</a>
     <a href="/docs">${t('API reference','مرجع الواجهة')}</a></div>
   ${s.can_demo&&h`<details class="s-archive"><summary>${t('Presentation materials','مواد العرض')}</summary>
     <p>${t('Your original script and figures are preserved for reference. Check current claims against this exercise.',
             'النص والأرقام الأصلية محفوظة للرجوع إليها. راجع الادعاءات الحالية في المحاكاة.')}</p>
     <div class="actions">
      <a href="/presenter/">${t('Teleprompter','شاشة التلقين')}</a>
      <a href="/presenter/deck/">${t('Founder deck','عرض المؤسس')}</a>
      <a href="/deck/">${t('Release deck','عرض الإصدار')}</a>
     </div></details>`}
   </section>`
 el.innerHTML=String(h`<section class="studio-intro">
   <span class="eyebrow">${d.active?t('Isolated exercise · fictional organisations and evidence','محاكاة مستقلة · منشآت وأدلة خيالية'):t('Local exercise room','غرفة محاكاة محلية')}</span>
   <h2>${d.active?t('Can you save the shipment?','هل يمكنك إنقاذ الشحنة؟'):t('Hand the supplier phone to a judge.','أعطِ هاتف المورد للمحكّم.')}</h2>
   <p>${d.active?t('Change the quote, break a deadline or challenge the evidence. Your decisions, supplier replies and signed editions stay in this exercise for up to seven days.','غيّر العرض أو المهلة أو اعترض على الأدلة. تبقى قراراتك وردود الموردين والإصدارات الموقعة في التجربة لمدة سبعة أيام كحد أقصى.'):
      t('Switch all exporter tabs in this browser into a separate practice room. Only sample documents belong here. Private shipments stay in the original session.','انقل تبويبات المصدّر في هذا المتصفح إلى غرفة منفصلة للتدريب. استخدم مستندات تجريبية فقط. تبقى الشحنات الخاصة في جلستك الأصلية.')}</p>
   <div class="actions">${d.active?[link('whatsapp',t('Resume WhatsApp','العودة إلى واتساب')),b('leave',t('Leave exercise','مغادرة المحاكاة'))]:
      s.can_demo?b('demo',label):t('Exercises require an offline loopback installation.','المحاكاة متاحة فقط في تثبيت محلي بلا اتصال.')}</div>
 </section>
 ${!d.active?tools:h`<div class="s-demo-grid">
  <article class="card">
   ${card('A',t('Rescue a shipment','إنقاذ شحنة'),instructions,
      [b('blank',t('Start in WhatsApp','ابدأ عبر واتساب'),'primary'),doclink],
      h`<small>${t('Starting fresh clears the unfinished intake only. Saved shipments stay available.','البدء من جديد يمسح الإدخال غير المكتمل فقط. تبقى الشحنات المحفوظة متاحة.')}</small>`)}
   ${card('B',t('Let the supplier change the deal','دع المورّد يغيّر العرض'),
      t('Approve an exact mandate, then open each supplier link in a separate tab. Try a late offer, a partial delivery, an Arabic refusal or a conflicting PDF.','اعتمد تفويضاً محدداً ثم افتح رابط كل مورّد في تبويب منفصل. جرّب عرضاً متأخراً أو تسليماً جزئياً أو رفضاً بالعربية أو مستنداً متعارضاً.'),
      [c&&link('negotiate',t('Open this negotiation','فتح المفاوضة الحالية')),b('shipment',t('Load unquoted shipment','تحميل شحنة دون عرض'))])}
   ${card('C',t('Who keeps the benefit?','من يحصل على الوفر؟'),
      t('Test a price increase, a minimum buyer saving and the letter of credit. Check exporter margin and buyer costs separately.','اختبر رفع السعر والحد الأدنى لوفر المشتري والاعتماد المستندي. راجع هامش المصدّر وتكلفة المشتري منفصلين.'),
      [c&&link('margin',t('Compare buyer terms','قارن شروط المشتري')),b('sample_margin',t('Load pricing case','تحميل حالة تسعير'))])}
   ${card('D',t('Challenge the declaration','اعترض على الإقرار'),
      t('Grant a calculation reviewer access to one signed edition. Challenge BOM-04, find the evidence gap, then review and verify the correction.','امنح مراجع الحسابات صلاحية إصدار موقّع محدد. اعترض على BOM-04 وحدد الدليل الناقص ثم راجع التصحيح وتحقق منه.'),
      [ready&&link('review',t('Review this edition','راجع هذا الإصدار')),b('signed',t('Prepare signed sample','تحضير سجل تجريبي موقّع'))])}
   ${card('E',t('Catch an expiry','رصد انتهاء صلاحية'),
      t('Load a declaration with 18 days remaining. Advance seven days and check the draft renewal, exposure and alternate sources. Quiet hours hold chat delivery.','حمّل إقراراً يتبقى له ١٨ يوماً. قدّم الوقت سبعة أيام وراجع طلب التجديد والمبلغ والبدائل. الهدوء يؤجل الرسالة.'),
      [b('renewal',t('Load monitored SKU','تحميل منتج مراقب')),b('advance',t('Advance 7 days','تقديم ٧ أيام'),'',168),link('products',t('Inspect alerts','راجع التنبيهات'))])}
   ${card('F',t('Make the bottle in Dubai?','تصنيع العبوة في دبي؟'),
      t('Load two fictional product lines. Compare sourcing and manufacturing, then open a restricted industry view of compatible demand.','حمّل خطي إنتاج خياليين. قارن الشراء بالتصنيع ثم افتح العرض المقيد للطلب المتوافق.'),
      [b('portfolio',t('Load product lines','تحميل المنتجات')),link('intelligence',t('Shared demand','الطلب المشترك')),link('invest',t('Model investment','نمذجة الاستثمار'))])}
   ${card('G',t('What actually happened?','ما الذي تحقق؟'),
      t('Load clearly marked sample declarations, invoices and duty evidence. Check the forecasts against an actuals ledger, then dispute a figure.','حمّل أمثلة واضحة للإقرارات والفواتير وأدلة الرسوم. قارن التوقعات بالسجلات الفعلية ثم اعترض على رقم.'),
      [ready&&link('outcomes',t('Reconcile this case','طابق هذه الشحنة')),b('sample_outcome',t('Start with signed sample','ابدأ بسجل تجريبي موقّع'))])}
   <small>${t('Prepared samples use fictional approvals for a starting state. Scenes A and B leave every supplier response to you.','تستخدم السجلات المحضّرة موافقات خيالية كنقطة بدء. في الجزءين أ و ب تختار كل رد من المورد.')}</small>
  </article>
  <div class="stack">
   <section class="card"><span class="eyebrow">${t('Exercise clock · Dubai','ساعة التجربة · دبي')}</span>
    <strong class="s-clock">${status}</strong><p>${t('Time moved forward by ','قُدّمت الساعة بمقدار ')}${Math.floor(s.offset/3600)} h ${(s.offset%3600)/60} min</p>
    <div class="actions">${[1,24,48,168].map(hours=>b('advance','+'+hours+' h','',hours))}</div>
    <form id="advance"><div class="pairs"><label>${t('Hours','الساعات')}<input name="hours" type="number" min="0" max="8784" value="0"></label>
       <label>${t('Minutes','الدقائق')}<input name="minutes" type="number" min="0" max="59" value="30"></label></div>
       <div class="actions"><button type="submit">${t('Advance clock','تقديم الساعة')}</button></div></form>
    <small>${t('Runs due work for this room only. It cannot be undone. Your computer clock is unchanged.','ينفذ المهام المستحقة لهذه الغرفة فقط. لا يمكن التراجع. تبقى ساعة الجهاز دون تغيير.')}</small>
   </section>
   ${tools}
   <section class="card"><h3>${t('Recent tool activity','آخر نشاط للأدوات')}</h3>
    <ul class="s-list">${d.history.slice(0,10).map(x=>h`<li><small>${date(x.clock,true)} · ${x.digest.slice(0,8)}</small>
    ${x.event.reason?.[rtl()?1:0]||x.event.name||x.event.action||x.topic}</li>`)}</ul></section>
   <section class="card"><h3>${t('Begin again','البدء من جديد')}</h3>
    <p>${t('Reset erases only this room, revokes its links and restores real time.','إعادة الضبط تمسح هذه الغرفة فقط وتلغي روابطها وتعيد الوقت الحقيقي.')}</p>
    ${b('reset_demo',t('Reset exercise','إعادة ضبط التجربة'),'danger')}</section>
  </div>
 </div>`}`)
 const run=async(action,hours=0,minutes=0)=>{
   if(['leave','demo','reset_demo'].includes(action)){
     if(action==='reset_demo'&&!confirm(t('Erase this exercise and all its temporary records?','هل تريد مسح التجربة وجميع سجلاتها؟')))return
     await ctx.api('session',{action,confirm:true,room:s.kind,revision:s.revision})
     location.replace(href(action==='leave'?'today':'studio',null))
     return
   }
   if(action==='advance'){
     const result=await ctx.act('advance',{hours,minutes,confirm:true})
     await ctx.refresh()
     ctx.notice(t('Clock advanced. New product alerts · ','تم تقديم الوقت. تنبيهات جديدة · ')+result.observed.products.prepared)
     return
   }
   const signed=['signed','sample_outcome'].includes(action)
   if(signed&&!confirm(t('Generate a clearly labelled practice record with fictional supplier replies and a local exercise signature?','إنشاء سجل تدريبي واضح بردود موردين خيالية وتوقيع محلي؟')))return
   const result=await ctx.act(signed?'signed':action==='sample_margin'?'shipment':action,{confirm:true})
   const next={blank:'whatsapp',shipment:'negotiate',renewal:'products',portfolio:'invest',signed:'review',sample_margin:'margin',sample_outcome:'outcomes'}
   if(result.replayed)return ctx.refresh()
   return ctx.go(next[action],result.case_id||null)
 }
 el.querySelectorAll('[data-studio]').forEach(b=>b.onclick=async()=>{
   b.disabled=true
   try{await run(b.dataset.studio,Number(b.dataset.mode))}finally{b.disabled=false}
 })
 const form=$('#advance',el)
 if(form)form.onsubmit=async e=>{
   e.preventDefault()
   await run('advance',Number(form.elements.hours.value),Number(form.elements.minutes.value))
 }
}
