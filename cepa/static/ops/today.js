import {h, $, t, rtl, aed, date} from '../ui.js'
import {eventBody,eventName,delivery} from '../case-log.js'
import {icon} from '../channel-view.js'
import {comparisonBasis} from '../destinations.js'

export function render(ctx){
  const {el,case:c,data:d,href,session:s}=ctx, v=c?.verdict, ship=c?.shipment, lab=s.kind==='demo'
  const name={markets:t('Check destination rates','مراجعة رسوم الوجهة'),negotiate:t('Supplier talks','مفاوضات الموردين'),review:t('Open review','فتح المراجعة'),whatsapp:t('WhatsApp agent','وكيل واتساب'),margin:t('Buyer terms','شروط المشتري'),desk:t('Shipment desk','مكتب الشحنة'),outcomes:t('Check outcome','مطابقة النتيجة')}
  const task=d.decision
  const invoice=task[0]==='margin'&&['needed','stale'].includes(c?.doc_audit?.invoice_basis?.status)
  const nextLink=href(task[0])+(invoice?'#invoice-basis':'')
  const stamp=s.kind==='private'?t('Private journal','سجل خاص'):lab?t('Exercise only · fictional activity','محاكاة فقط · نشاط خيالي'):t('24-hour session','جلسة لمدة ٢٤ ساعة')
  const language=rtl()?1:0
  const primary=h`<article class="card focus-card">
    <span class="eyebrow">${c?ship.destination_corridor+' · '+c.case_id.slice(-8):stamp}</span>
    <h2 dir="auto">${c?ship.product_name:t('What needs to ship?','ما الذي تريد تصديره؟')}</h2>
    <p class="directive">${t(task[1],task[2])}</p>
    ${!c&&h`<p class="muted">${t('Start with a voice note, a spreadsheet or a few facts. Keep the conversation, the numbers and the evidence with one shipment.','ابدأ برسالة صوتية أو جدول أو بعض التفاصيل. تبقى المحادثة والحسابات والأدلة مع شحنة واحدة.')}</p>`}
    ${c&&h`<dl>
      <div><dt>${t('Delivery deadline','موعد التسليم')}</dt><dd>${date(c.deliver_by)}</dd></div>
      <div><dt>${t('Potential duty reduction','التخفيض الجمركي المحتمل')}</dt><dd>${aed(v.economics?.buyer_gross_aed)}${v.economics?.available&&h`<br><small class="muted">${comparisonBasis(v.evidence?.national)}</small>`}</dd></div>
      <div><dt>${t('Product code','رمز المنتج')}</dt><dd dir="ltr">${ship.product_hs_code}</dd></div>
    </dl>`}
    <div class="actions"><a class="primary" href="${nextLink}">${invoice?t('Check invoice','مراجعة الفاتورة'):name[task[0]]} ${icon('arrow',17)}</a>
      ${task[0]!=='desk'&&h`<a href="${href('desk')}">${t('Shipment desk','مكتب الشحنة')}</a>`}
      ${c&&h`<a href="${href('products')}">${t('Origin passport','جواز المنشأ')}</a>`}
    </div>
    ${c&&h`<details id="goals"><summary>${t('Commercial objective','الهدف التجاري')}</summary>
      <form><label>${t('What would a good outcome look like?','ما النتيجة التجارية التي تريدها؟')}
        <textarea name="goal" dir="auto" maxlength="500" required>${d.objective.goal||c.objective}</textarea></label>
        <small>${t('Your goal sets context. Only an explicit mandate can authorise contact or change limits.','الهدف يوضح السياق. يتطلب التواصل أو تعديل الحدود تفويضاً صريحاً.')}</small>
        <div class="actions"><button type="submit">${t('Save objective','حفظ الهدف')}</button></div></form></details>`}
  </article>`
  const explanation={
    objective:t('Commercial goal saved','تم حفظ الهدف التجاري'),
    exercise:t('Exercise isolated','تم عزل التجربة'),
    action:t('Tool used','أداة مستخدمة'),
    observed:t('Shipment reassessed','أُعيد تقييم الشحنة'),
    alert:t('Product alert','تنبيه المنتج'),
    outcome:t('Outcome reviewed','مراجعة النتيجة'),
    passport:t('Product version saved','حفظ إصدار المنتج'),
    return_key_issued:t('New return key issued','إصدار مفتاح عودة جديد'),
    retention:t('Retention changed','تغيير مدة الاحتفاظ')
  }
  el.innerHTML=String(h`<div class="ops-layout"><div class="stack">${primary}
    ${d.progress.length>0&&h`<section class="card"><h2>${t('Open a shipment','افتح شحنة')}</h2>
    <div class="shipments">${d.progress.map(p=>h`<a href="${href('today',p.id)}" ${p.id===c?.case_id&&h`aria-current="true"`}>
      <span><strong dir="auto">${p.name}</strong><small dir="ltr">${p.corridor} · ${p.id.slice(-8)}</small></span>
      <span>${p.stage[language]}<small>${date(p.due)}</small></span>${icon('switch',17)}</a>`)}</div></section>`}
    ${c&&h`<section class="card"><h2>${t('Decision trail','سجلّ القرارات')}</h2>
      ${delivery(c)}
      ${[...c.events].reverse().map(e=>h`<details>
        <summary>${e.seq} · ${eventName(e)} · ${date(e.created_at,true)}</summary>
        <p>${eventBody(e)}</p>
        ${Object.keys(e.payload).length>0&&h`<pre dir="ltr">${JSON.stringify(e.payload,null,2)}</pre>`}</details>`)}</section>`}
  </div><div class="stack">
    ${d.alerts.length>0&&h`<section class="card"><h2>${t('Needs attention','يتطلب الانتباه')}</h2>
      ${d.alerts.map(a=>h`<p>${t(a.en,a.ar)}</p>`)}
      <a href="${href('products')}">${t('Check alerts','فحص التنبيهات')}</a></section>`}
    ${s.can_demo&&h`<section class="card lab-note"><span class="eyebrow">${t('Live exercise','تجربة حية')}</span>
      <h2>${t('Give the supplier the phone.','أعطِ الهاتف للمورّد.')}</h2>
      <p>${t('Change the price, deadline or evidence. Watch the agent decide what to do next.','غيّر السعر أو المهلة أو الأدلة. راقب قرار الوكيل التالي.')}</p>
      <a href="${href('studio')}">${lab?t('Continue exercise','واصل التجربة'):t('Open exercise room','افتح غرفة المحاكاة')} ${icon('arrow',16)}</a></section>`}
    <section class="card">
      <span class="eyebrow">${stamp}</span>
      <h2>${t('Product memory','ذاكرة المنتجات')}</h2>
      <p>${ctx.passports.length?t(ctx.passports.length+' current product versions.','إصدارات منتجات حالية · '+ctx.passports.length):t('Save a bill of materials once. Return to the evidence, changes and supplier history for the next shipment.','احفظ قائمة المواد مرة واحدة. استرجع الأدلة والتغييرات وسجل الموردين للشحنة التالية.')}</p>
      <a href="${href('products')}">${t('Origin passports','جوازات المنشأ')} ${icon('arrow',16)}</a>
    </section>
    ${d.history.length>0&&h`<section class="card"><h2>${t('Agent activity','نشاط الوكيل')}</h2>
      <ol class="activity">${d.history.slice(0,18).map(e=>h`<li>
        <small>${date(e.clock,true)} · ${e.digest.slice(0,8)}</small>
        <strong>${explanation[e.topic]||e.topic.replaceAll('_',' ')}</strong>
        ${e.event.reason?.[language]||e.event.action?.replaceAll('_',' ')||e.event.name||''}
        ${e.event.evidence&&h`<small>${t('Source','المصدر')} · ${e.event.evidence.slice(0,12)}</small>`}</li>`)}</ol></section>`}
  </div></div>`)
  const form=el.querySelector('#goals form')
  if(form)form.onsubmit=async e=>{
    e.preventDefault()
    await ctx.act('objective',{goal:form.elements.goal.value})
    ctx.notice(t('Goal saved. Your permissions are unchanged.','حُفظ الهدف ولم تتغير الأذونات.'))
    await ctx.refresh()
  }
}
