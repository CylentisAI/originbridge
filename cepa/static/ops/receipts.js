import {h,t,rtl,date,aed} from '../ui.js'
const label=x=>x?.[rtl()?1:0]||'—'
export const sourceName=k=>({
 web:t('Web','الويب'),whatsapp:t('WhatsApp','واتساب'),exercise:t('Exercise','محاكاة'),
 integration:t('Authorised import','استيراد مصرّح')
})[k]||k
const input=(k,title,value='',attrs=h``)=>h`<label>${title}
  <input name="${k}" value="${value??''}" dir="auto" ${attrs}></label>`
function fact(k,f,doc){
 const suggested=doc.suggestions[k]||[]
 const choice=doc.decision.facts?.[k]||(suggested.length===1?suggested[0]:{})
 const v=choice.value||''
 return h`<fieldset class="o-point">
   <legend>${label(f.label)}</legend>
   ${suggested.length>1&&h`<p class="warning">${t('More than one labelled amount. Check for conflicting totals.','وُجد أكثر من مبلغ بهذا الاسم. راجع التضارب.')}</p>`}
   <div class="o-inputs">
     ${f.type==='boolean'?h`<label>${t('Finding','النتيجة')}<select name="v-${k}">
      <option value="">—</option><option value="yes" ${v==='yes'&&h`selected`}>${t('Yes','نعم')}</option>
      <option value="no" ${v==='no'&&h`selected`}>${t('No','لا')}</option></select></label>`:
      input('v-'+k,f.type==='days'?t('Days','الأيام'):t('Source amount','المبلغ الأصلي'),v,h`inputmode="decimal" maxlength="22"`)}
     ${input('p-'+k,t('Page','الصفحة'),choice.page||1,h`type="number" min="1" max="${doc.pages.length}"`)}
     ${input('l-'+k,t('Line','السطر'),choice.line,h`type="number" min="1" max="96000"`)}
   </div>
   <small data-excerpt="${k}" dir="auto"></small>
 </fieldset>`
}
function form(ctx,d,spec){
 const prior=d.decision,files=ctx.data.receipts
 const unit=prior.currency||d.printed_currency||'AED'
 const foreign=unit!=='AED'
 const allowed=[d.kind,...d.kind==='adjustment'?['payment','assessment','rejection']:[]]
 const old=files.filter(x=>allowed.includes(x.kind)&&x.id!==d.id&&['confirmed','disputed'].includes(x.status))
 const match=d.pages.join('\n').toLowerCase().includes(ctx.case.shipment.shipment_id.toLowerCase())
 const title=t('Check against the original','تحقّق من الأصل')
 const supplied=d.pages.join('\n').match(/(?:^|\n)(?:reference|ref|المرجع)\s*[:=]\s*([^\n]{2,100})/i)?.[1]
 const issued=d.pages.join('\n').match(/(?:^|\n)(?:issued|date|التاريخ)\s*[:=]\s*(\d{4}-\d{2}-\d{2})\b/i)?.[1]
 return h`<form data-decision="confirm">
   <h3>${title}</h3>
   <p class="muted">${t('Use the printed field label, one final amount with its currency or one yes/no, and the page and line. Leave unknown values blank. A mixed or unclear line needs a clearer statement.',
   'استخدم تسمية الحقل كما وردت ومبلغاً نهائياً واحداً مع عملته أو إجابة واحدة بنعم أو لا وحدد الصفحة والسطر. اترك المجهول فارغاً واطلب مستنداً أوضح عند الالتباس.')}</p>
   <div class="pairs">
     ${input('reference',t('Reference as printed','المرجع كما ورد'),prior.reference||supplied,h`required minlength="2" maxlength="120"`)}
     ${input('issued',t('Issued on','تاريخ الإصدار'),prior.issued||issued,h`type="date" max="${ctx.day}" required`)}
   </div>
   ${!match&&input('association',t('Explain which reference links this source to the shipment','اشرح المرجع الذي يربط الإثبات بهذه الشحنة'),prior.association,h`required minlength="10" maxlength="180"`)}
   ${Object.values(spec.fields).some(f=>f.type==='money')&&h`<details class="o-fx" ${foreign&&h`open`}><summary>${t('Source currency','عملة المصدر')} · <bdi data-unit>${unit}</bdi></summary>
    ${foreign&&h`<small>${t('Check the printed currency and enter a dated conversion source.','تحقّق من العملة المطبوعة وأدخل مصدرًا مؤرخًا لسعر الصرف.')}</small>`}
    <div class="pairs">${input('currency',t('Currency code','رمز العملة'),unit,h`minlength="3" maxlength="3" required`)}
    ${input('rate',t('AED per source unit','درهم لكل وحدة'),prior.rate||(foreign?'':'1'),h`type="number" min="0.000000001" max="999999.999999999" step="any" inputmode="decimal" required`)}</div>
    ${input('rate_source',t('FX source name and date · YYYY-MM-DD','اسم مصدر سعر الصرف وتاريخه · YYYY-MM-DD'),prior.rate_source,h`maxlength="140" ${foreign&&h`required`}`)}
   </details>`}
   ${Object.entries(spec.fields).map(([k,f])=>fact(k,f,d))}
   ${old.length>0&&h`<fieldset><legend>${t('Replaces these earlier records only','يستبدل فقط السجلات السابقة المحددة')}</legend>
      ${old.map(r=>h`<label class="o-check"><input type="checkbox" name="supersedes" value="${r.id}">${r.decision.reference} · ${r.kind} · ${r.id.slice(-6)}</label>`)}
      <small>${t('Leave blank to retain independent records. Conflicts will pause totals.','اتركها دون اختيار للاحتفاظ بالسجلات المستقلة. يعلّق التضارب الإجمالي.')}</small>
    </fieldset>`}
   ${input('note',t('Explanation for a correction or dispute','تفسير التصحيح أو الاعتراض'),'',h`maxlength="320"`)}
   <label class="o-check"><input type="checkbox" name="confirm" required>${label(spec.statement)}</label>
   <button type="submit" class="primary">${t('Confirm these source lines','اعتماد هذه الأسطر')}</button>
  </form>`
}
export async function review(ctx,id,modal,focusLine){
 const path='outcomes/'+ctx.case.case_id+'/files/'+id
 const d=await ctx.api(path),spec=ctx.data.catalog[d.kind],original=d.decision
 const closed=['withdrawn','superseded'].includes(d.status)
 const values=Object.entries(original.facts||{})
 const flag=d.source_conflict
 const allow=!flag&&['pending','disputed'].includes(d.status)
 modal.innerHTML=String(h`<header class="o-title"><div>
   <span class="eyebrow">${sourceName(d.origin)} · ${id}</span><h2>${label(spec.name)}</h2></div>
   <button type="button" data-result="close">${t('Close','إغلاق')}</button></header>
   <p dir="auto">${d.name} · ${date(d.created,true)} · ${Math.ceil(d.size/1024)} KB</p>
   <div role="alert" hidden></div>
   ${flag&&h`<div class="warning" role="status">
     <strong>${t('Source conflict','تعارض في المصدر')} · ${t('Page','صفحة')} ${flag.page} · ${t('Line','سطر')} ${flag.line}</strong>
     <p>${label(flag.text)}</p>
     ${!closed&&h`<p>${t('Check the original. Withdraw this record and upload the corrected source to continue.','راجع الأصل. اسحب هذا السجل ثم ارفع المستند المصحح للمتابعة.')}</p>`}
   </div>`}
   ${!flag&&d.allocation&&h`<p><strong>${d.allocation.mode==='combined'?t('Whole order only','إجمالي الطلب فقط'):t('Invoice for','فاتورة تخص')}</strong>
    ${d.allocation.supplier_ids.length>0&&h` · <bdi>${d.allocation.supplier_ids.join(' · ')}</bdi>`} · <bdi>${d.allocation.line}</bdi>
    ${d.allocation.mode==='current_line'&&h`<br>${t('Original material only. No purchase order or supplier rating is created.','هذا البند من قائمة المواد الأصلية. لا ينشئ طلب شراء أو تقييماً للمورّد.')}`}
    ${d.allocation.mode==='combined'&&h`<br>${t('These totals do not establish an individual supplier’s performance.','لا تثبت المجاميع أداء مورّد بعينه.')}`}
    ${d.allocation.named===false&&h`<br>${t('No explicit supplier name matched. Check the sole selected supplier against the original invoice before confirming.','لم نجد اسم مورد مطابقاً. طابق المورد الوحيد المختار مع أصل الفاتورة قبل التأكيد.')}`}
    </p>`}
   <div class="o-split ${!allow?'o-read':''}"><div>
     <section class="o-paper">
       <div class="o-title"><h3>${t('Extracted text','النص المستخرج')}</h3>
       <a href="/api/cases/ops/${path}?download=true" download>${t('Download original','تنزيل الأصل')}</a></div>
       <p><small>${t('Untrusted source. Check the original for missed text and altered values.','مصدر غير موثوق. قارن النص والأرقام مع الأصل.')}</small></p>
       <div class="o-pages" role="region" tabindex="0" aria-label="${t('Source lines','أسطر المصدر')}">
       ${d.pages.map((page,n)=>h`<div><strong>${t('Page','صفحة')} ${n+1}</strong>
         <ol>${page.split(/\r?\n/).map((s,i)=>h`<li data-n="${n+1}-${i+1}">${flag&&flag.page===n+1&&flag.line===i+1?h`<mark dir="auto">${s}</mark>`:h`<span dir="auto">${s}</span>`}</li>`)}</ol></div>`)}
       </div>
       <p>SHA-256 · <code dir="ltr">${d.signature}</code></p>
       ${values.length>0&&h`<section><h3>${original.reference} · ${date(original.issued)}</h3>
         ${values.map(([k,x])=>h`<p>${label(spec.fields[k].label)} · <strong>${spec.fields[k].type==='money'?aed(x.amount):
            spec.fields[k].type==='boolean'?x.amount?t('Yes','نعم'):t('No','لا'):x.amount}</strong> · ${x.page} / ${x.line}</p>`)}
         ${original.note&&h`<p dir="auto">${original.note}</p>`}</section>`}
       ${d.history.length>0&&h`<details><summary>${t('Source history','سجل المصدر')}</summary>
           <pre dir="ltr">${JSON.stringify(d.history,null,2)}</pre></details>`}
     </section>
   </div><div>
    ${allow&&form(ctx,d,spec)}
    ${!closed&&h`<details ${!allow&&h`open`}><summary>${t('Dispute or withdraw','اعترض أو اسحب')}</summary><form data-decision="reason">
      <p>${t('A dispute suspends reliance on this result. Withdrawal keeps the previous record in history only.','يوقف الاعتراض الاعتماد على النتيجة. يبقى المستند المسحوب في السجل فقط.')}</p>
      ${input('note',t('Reason','السبب'),'',h`required minlength="5" maxlength="320"`)}
      <div class="actions">
      ${d.status==='confirmed'&&h`<button type="submit" value="dispute">${t('Dispute amount','اعترض على المبلغ')}</button>`}
      <button type="submit" class="danger" value="withdraw">${t('Withdraw record','سحب السجل')}</button></div>
    </form></details>`}
    ${closed&&h`<p>${t('Historical only. This source no longer contributes to current results.','للسجل فقط. لم يعد هذا المصدر ضمن النتائج الحالية.')}</p>`}
   </div></div>`)
 if(!modal.open)modal.showModal()
 function focusSource(coords){
   if(!/^\d{1,2}-\d{1,6}$/.test(coords))return
   const src=modal.querySelector('[data-n="'+coords+'"]')
   if(!src)return
   modal.querySelectorAll('[data-active]').forEach(x=>delete x.dataset.active)
   src.dataset.active='yes'
   const box=src.closest('.o-pages')
   box.scrollTop+=src.getBoundingClientRect().top-box.getBoundingClientRect().top-30
 }
 if(flag||focusLine)focusSource(flag?flag.page+'-'+flag.line:focusLine)
 modal.scrollTop=0
 const message=modal.querySelector('[role=alert]')
 function show(msg){message.textContent=msg;message.hidden=false;message.scrollIntoView({block:'nearest'})}
 function anchor(k,focus){
   const f=modal.querySelector('[data-decision=confirm]')
   const page=Number(f.elements['p-'+k].value),line=Number(f.elements['l-'+k].value)
   const preview=modal.querySelector('[data-excerpt="'+k+'"]')
   const src=modal.querySelector('[data-n="'+page+'-'+line+'"]')
   preview.textContent=src?.textContent||''
   if(focus)focusSource(page+'-'+line)
 }
 if(allow){
   const fx=modal.querySelector('[data-decision=confirm]')?.elements
   if(fx?.currency)fx.currency.oninput=()=>{
     const foreign=fx.currency.value.toUpperCase()!=='AED'
     modal.querySelector('[data-unit]').textContent=fx.currency.value.toUpperCase()
     if(window.OriginBridgeNumbers)window.OriginBridgeNumbers.set(fx.rate,foreign?'':'1')
     else fx.rate.value=foreign?'':'1'
     fx.rate_source.value=''
     fx.rate_source.required=foreign
   }
   for(const k of Object.keys(spec.fields))anchor(k,false)
   for(const input of modal.querySelectorAll('.o-inputs :is(input,select)')){
     input.oninput=input.onfocus=()=>anchor(input.name.slice(2),true)
   }
 }
 for(const f of modal.querySelectorAll('[data-decision]'))f.onsubmit=async e=>{
   e.preventDefault()
   const a=f.dataset.decision==='reason'?e.submitter.value:'confirm'
   const data=new FormData(f)
   let payload={id,note:data.get('note'),confirm:true}
   if(a==='confirm'){
     Object.assign(payload,{reference:data.get('reference'),issued:data.get('issued'),association:data.get('association')||'',
       rate_source:data.get('rate_source')||'',currency:String(data.get('currency')||'AED').toUpperCase(),
       rate:data.get('rate')??'1',supersedes:data.getAll('supersedes'),entries:{}})
     for(const k of Object.keys(spec.fields)){
        const v=String(data.get('v-'+k)||'').trim()
        if(v!=='')payload.entries[k]={page:Number(data.get('p-'+k)),line:Number(data.get('l-'+k)),value:v}
     }
     if(!Object.keys(payload.entries).length)return show(t('Choose at least one anchored field.','اختر حقلاً واحداً على الأقل مع مرجعه.'))
   }else if(!confirm(t('Record this decision and recalculate the shipment?','تسجيل القرار وإعادة حساب الشحنة؟')))return
   const buttons=f.querySelectorAll('button')
   for(const b of buttons)b.disabled=true
   try{
     await ctx.act(a,payload)
     modal.close()
     await ctx.refresh()
     ctx.notice(t('Evidence decision recorded and totals recalculated.','سُجل القرار وأعيد حساب المجاميع.'))
   }catch(err){show(err.message)}
   finally{for(const b of buttons)b.disabled=false}
 }
}
