import {h,t,rtl,aed,sourceLink} from '../ui.js'
import {destination,shipmentScope} from '../destinations.js'
import {materialCheck,generalRule} from '../material-check.js'

const fact=(name,val)=>h`<div><dt>${name}</dt><dd>${val}</dd></div>`
const amount=(name,label,value)=>h`<label>${label}<input name="${name}" dir="ltr" type="number" inputmode="decimal"
  min=".01" max="10000000000000" step=".01" value="${value??''}" autocomplete="off" required></label>`
const tryButton=(mode,name)=>h`<button type="button" data-shipment-test="${mode}">${name}</button>`

const unionMember=(ctx,n)=>{
 if(n.country!=='EAEU'||!ctx.case||n.code.length<6)return ''
 const s=ctx.case.shipment
 const current=s.destination_corridor===n.corridor?s.import_country:''
 const states=[['AM','Armenia','أرمينيا'],['BY','Belarus','بيلاروسيا'],['KZ','Kazakhstan','كازاخستان'],
    ['KG','Kyrgyzstan','قيرغيزستان'],['RU','Russia','روسيا']]
 return h`<div class="m-union">
   <label>${t('Importing member for this shipment','الدولة العضو المستوردة لهذه الشحنة')}
     <select data-union-member>
       <option value="">${t('Confirm member','حدد الدولة العضو')}</option>
       ${states.map(([id,en,ar])=>h`<option value="${id}" ${current===id?'selected':''}>${t(en,ar)} · ${id}</option>`)}
     </select>
   </label>
   <p>${t('The tariff above and the example cover Kazakhstan. Other members require their own evidence.',
     'التعرفة أعلاه والمثال يخصان كازاخستان. يلزم دليل خاص لكل دولة عضو أخرى.')}</p>
   <div data-entry-fields hidden>
    <p>${t('Confirm the new national code, entry date and any customs value. The current bill stays unchanged.',
      'أكد الرمز المحلي الجديد وتاريخ الاستيراد وأي قيمة جمركية. تبقى بيانات الشحنة الأصلية كما هي.')}</p>
    <div class="m-entry-values">
     <label>${t('National code','الرمز المحلي')}<input data-entry-code dir="ltr" type="text" inputmode="numeric"
       autocomplete="off" maxlength="10" pattern="[0-9٠-٩۰-۹]{10}" required></label>
     <label>${t('Date of import','تاريخ الاستيراد')}<input data-entry-day dir="ltr" type="date" required></label>
     <label>${t('Customs AED · optional','القيمة بالدرهم · اختياري')}<input data-entry-value dir="ltr" type="number"
       inputmode="decimal" min=".01" max="10000000000000" step=".01" autocomplete="off"></label>
    </div>
   </div>
 </div>`
}

function surveillanceForm(n){
 const m=n.surveillance
 if(!m)return ''
 const exempt=m.exceptions[rtl()?1:0]
 return h`<section class="m-shipment m-surveillance">
  <h3>${t('Check the surveillance document','فحص وثيقة المراقبة')}</h3>
  <p>${t('Enter the USD customs value of the covered goods and their gross shipping weight. Do not use the net weight of the materials.',
    'أدخل القيمة الجمركية للسلع المعنية بالدولار ووزنها الإجمالي للشحن. لا تستخدم الوزن الصافي للمواد.')}</p>
  ${exempt&&h`<p>${exempt}</p>`}
  <form data-surveillance>
    <label>${t('Total customs value · USD','إجمالي القيمة الجمركية · دولار')}
     <input name="usd" type="number" dir="ltr" required min="0.01" max="9999999999999.99"
       step="0.01" autocomplete="off" inputmode="decimal"></label>
    <label>${t('Gross weight · kg','الوزن الإجمالي · كغ')}
     <input name="gross" type="number" dir="ltr" required min="0.000001" max="9999999999999"
        step="0.000001" autocomplete="off" inputmode="decimal"></label>
    <button type="submit">${t('Check threshold','افحص الحدّ')}</button>
  </form>
  <p role="status" data-surveillance-result aria-live="polite"></p>
  ${sourceLink(m.source.url,t('Notice 2026/37 · Articles 1, 2 and 7','القرار 2026/37 · المواد 1 و2 و7'))}
 </section>`
}

function bindSurveillance(ctx,el,n){
 const form=el.querySelector('[data-surveillance]')
 if(!form)return
 const result=el.querySelector('[data-surveillance-result]'),button=form.querySelector('button')
 let generation=0
 form.oninput=()=>{generation++;result.textContent='';button.disabled=false;result.removeAttribute('aria-busy')}
 form.onsubmit=async event=>{
  event.preventDefault()
  const id=++generation,m=n.surveillance
  const body={code:m.code,on:m.as_of,edition:m.edition,...Object.fromEntries(new FormData(form))}
  result.setAttribute('aria-busy','true')
  result.textContent=t('Checking the document threshold…','جارٍ فحص الحدّ…')
  button.disabled=true
  try{
   const response=await fetch('/api/cases/markets/'+n.corridor+'/surveillance',{method:'POST',signal:ctx.signal,
     cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
   if(!response.ok)throw new Error()
   const data=await response.json()
   if(id===generation&&form.isConnected)result.textContent=data.answer[rtl()?1:0]
  }catch{
   if(id===generation&&!ctx.signal.aborted)result.textContent=t('Refresh the line and check the USD value and gross kg.',
    'حدّث البند وراجع القيمة بالدولار والوزن الإجمالي بالكيلوغرام.')
  }finally{
   if(id===generation){button.disabled=false;result.removeAttribute('aria-busy')}
  }
 }
}

export function shipmentTests(ctx,n){
 if(n.pending||!n.shipment_screen)return ''
 return h`<section class="m-shipment" aria-label="${t('Shipment checks','فحوص الشحنة')}">
   <h3>${t('Test a bill of materials','اختبار قائمة المواد')}</h3>
   <p>${ctx.case?t('Check this item against your shipment or try a dated example. Neither changes your case.',
       'افحص هذا البند باستخدام شحنتك أو جرّب مثالاً مؤرّخاً. لن تتغير شحنتك.'):
      t('Try a fictional shipment for this market using a published rule and a dated tariff line.',
        'جرّب شحنة افتراضية لهذه السوق باستخدام قاعدة منشأ منشورة وبند تعرفة مؤرخ.')}</p>
   ${unionMember(ctx,n)}
   <div class="m-shipment-actions">
     ${ctx.case&&n.code.length>=6&&tryButton('case',t('Test my shipment','افحص شحنتي'))}
     ${tryButton('example',t('Try a shipment','جرّب شحنة')+' · '+destination(n.corridor))}
   </div>
   <div data-shipment-result tabindex="-1" role="region" aria-live="polite"
      aria-label="${t('Shipment result','نتيجة فحص الشحنة')}"></div>
 </section>${surveillanceForm(n)}`
}

function output(x){
 const v=x.result,n=v.evidence.national,s=x.input
 const origin=s?.bom_lines[0]?.origin_country
 const assumed=s?.bom_lines[0]?.origin_verified
 const english=x.summary.en,arabic=x.summary.ar
 const current=x.exercise?t('Fictional shipment','شحنة افتراضية'):t('What-if · shipment unchanged','سيناريو افتراضي · لم تتغير الشحنة')
 const reference=v.evidence.sources.find(x=>x.kind==='rule')
 const meaning=v.status==='QUALIFIES'?t('Passes the origin screen','استوفى فحص المنشأ'):
    v.status==='DOES_NOT_QUALIFY'?t('No tested route passed','لم يتحقق أي مسار مختبر'):t('Review required','تجب المراجعة')
 return h`<div class="m-preview">
   <span class="eyebrow">${current}</span>
   <h4>${meaning}</h4>
   <div class="m-tags"><bdi dir="ltr">${n.corridor} · ${n.display_code} · ${n.as_of}</bdi>
     <span class="m-tag">${shipmentScope(n)}</span></div>
   ${x.changed_market&&h`<p class="m-warning">${t('This market requires fresh evidence. Source permissions and customs values from the original destination are excluded.',
    'تتطلب السوق الجديدة أدلة مستقلة. لم نستخدم أذونات التوريد والقيم الجمركية من الوجهة الأصلية.')}</p>`}
   ${s&&h`<p dir="auto"><strong>${t(s.product_name,x.example_ar?.product||s.product_name)}</strong><br>${t(s.bom_lines[0].description,x.example_ar?.material||s.bom_lines[0].description)} · HS ${s.bom_lines[0].hs_code} · ${origin}</p>
     <p>${t('This example assumes substantial production in Dubai. Change the input or its evidence to test the result.',
       'يفترض المثال تصنيعاً جوهرياً في دبي. عدّل المدخل أو أدلته لاختبار النتيجة.')}</p>
     <form class="m-trial-edit">
       <label>${t('Material origin · example only','منشأ المادة · للمثال فقط')}
         <select name="sample_material">
           <option value="imported" ${origin==='CN'?'selected':''}>${t('China · non-originating','الصين · غير منشأ')}</option>
           <option value="domestic" ${assumed?'selected':''}>${t('UAE · declaration assumed','الإمارات · مع إقرار افتراضي')}</option>
           <option value="pending" ${origin==='AE'&&!assumed?'selected':''}>${t('UAE · evidence missing','الإمارات · الدليل مفقود')}</option>
         </select>
       </label>
       ${amount('input_cost',t('Material cost · AED','تكلفة المادة · درهم'),s.bom_lines[0].cost_aed)}
       ${amount('exw',t('Ex-works · AED','سعر المصنع · درهم'),s.ex_works_value_aed)}
       ${amount('value',t('Customs value · AED','القيمة الجمركية · درهم'),s.customs_value_aed)}
       <label>${t('Entry date','تاريخ الاستيراد')}<input dir="ltr" required name="on" type="date" value="${n.as_of}"></label>
       <button class="primary" type="submit">${t('Recalculate','أعد الحساب')}</button>
     </form>`}
   <dl class="m-money">
    ${s&&fact('FOB',aed(s.fob_value_aed))}
    ${fact(t('Non-originating','غير منشئ'),aed(v.non_originating_materials_aed))}
    ${fact(t('Potential duty reduction','التخفيض الجمركي المحتمل'),aed(v.duty_at_stake_per_shipment_aed))}
   </dl>
   <p class="m-explained">${(rtl()?arabic:english).split('\n').slice(s?2:1).join('\n')}</p>
   ${generalRule(v.evidence)}
   ${materialCheck(v.evidence)}
   <div class="m-shipment-actions">
     ${reference&&sourceLink(reference.url,t('Read the rule','اقرأ القاعدة'))}
     ${s&&h`<button type="button" data-shipment-evidence>${t('Inspect this tariff line','افحص هذا البند')}</button>
       <button type="button" data-shipment-download>${t('Download example JSON','تنزيل المثال بصيغة JSON')}</button>`}
   </div>
   ${v.evidence.legal_controls?.conditions?.length&&h`<details><summary>${t('Proof and conditions','الإثبات والشروط')}</summary><p dir="auto">${v.evidence.legal_controls.proof}</p>
     <ul>${v.evidence.legal_controls.conditions.map(s=>h`<li dir="auto">${s}</li>`)}</ul></details>`}
 </div>`
}

export function bindShipmentTests(ctx,el,n,value,inspect){
 bindSurveillance(ctx,el,n)
 const box=el.querySelector('.m-shipment')
 if(!box)return
 const region=box.querySelector('[data-shipment-result]')
 let version=0
 async function run(body){
   const id=++version
   region.setAttribute('aria-busy','true')
   box.querySelectorAll('button').forEach(b=>{b.disabled=true})
   try{
     const response=await fetch('/api/cases/markets/'+n.corridor+'/shipment',{method:'POST',signal:ctx.signal,
       cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
     const x=await response.json()
     if(ctx.signal.aborted||!box.isConnected||version!==id)return
     if(!response.ok)throw new Error(response.status===409?
         t('The shipment changed. Refresh to check the latest version.','تغيّرت الشحنة. حدّث الصفحة للتحقق من آخر إصدار.'):
         body.case_id?t('Reopen your shipment and check its item, date and amounts.',
            'أعد فتح الشحنة وراجع البند والتاريخ والمبالغ.'):
          t('Check the item, date and amounts. The example EXW cannot exceed FOB of AED 100,000.',
           'راجع البند والتاريخ والمبالغ. يجب ألا يتجاوز سعر المصنع في المثال قيمة FOB البالغة 100,000 درهم.'))
     region.innerHTML=String(output(x))
     if(x.exercise){
       region.querySelector('[data-shipment-evidence]').onclick=()=>inspect(x.input)
       region.querySelector('[data-shipment-download]').onclick=()=>{
         const anchor=document.createElement('a')
         anchor.href=URL.createObjectURL(new Blob([JSON.stringify(x.input,null,2)],{type:'application/json'}))
         anchor.download='originbridge-example-'+n.country+'.json'
         anchor.click()
         setTimeout(()=>URL.revokeObjectURL(anchor.href),1200)
       }
       const form=region.querySelector('form')
       form.onsubmit=e=>{
         e.preventDefault()
         const data=Object.fromEntries(new FormData(form))
         for(const key of ['exw','input_cost','value'])data[key]=Number(data[key])
         run(data)
       }
     }
     region.focus({preventScroll:true})
     region.scrollIntoView({block:'nearest'})
   }catch(e){
     if(e.name==='AbortError'||!box.isConnected||version!==id)return
     let warning=region.querySelector('[role="alert"]')
     if(!warning){warning=document.createElement('p');warning.role='alert';region.prepend(warning)}
     warning.textContent=e.message
   }finally{
     if(version===id){region.setAttribute('aria-busy','false');box.querySelectorAll('button').forEach(b=>{b.disabled=false})}
   }
 }
 const member=box.querySelector('[data-union-member]')
 const fields=box.querySelector('[data-entry-fields]')
 if(member){
   const current=ctx.case.shipment.destination_corridor===n.corridor?ctx.case.shipment.import_country:''
   const reset=()=>{
     version++
     region.replaceChildren()
     region.removeAttribute('aria-busy')
     box.querySelectorAll('button').forEach(b=>{b.disabled=false})
   }
   member.onchange=()=>{
     reset()
     fields.hidden=member.value!=='KZ'||current==='KZ'
     fields.querySelectorAll('input').forEach(input=>{input.value=''})
   }
   fields.oninput=reset
 }
 for(const b of box.querySelectorAll('[data-shipment-test]')){
    b.onclick=()=>{
     if(b.dataset.shipmentTest==='example')return run({on:n.as_of})
     const body={case_id:ctx.case.case_id,revision:ctx.case.revision,hs:n.display_code,on:n.as_of,value}
     if(member){
       if(!member.value){
         region.textContent=t('Choose the importing member first.','اختر الدولة العضو المستوردة أولاً.')
         member.focus()
         return
       }
       body.member=member.value
       if(!fields.hidden){
         for(const input of fields.querySelectorAll('input'))if(!input.reportValidity())return
         body.hs=fields.querySelector('[data-entry-code]').value
         body.on=fields.querySelector('[data-entry-day]').value
         const money=fields.querySelector('[data-entry-value]').value
         body.value=money?Number(money):null
       }else if(member.value!=='KZ'){
         body.value=null
       }
     }
     return run(body)
    }
 }
}
