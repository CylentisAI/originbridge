import {h,t,aed,date,pct,num} from '../ui.js'

const sourceName=k=>k==='valuation'?t('Customs valuation','التقييم الجمركي'):t('Production record','سجل الإنتاج')
const kinds=['valuation','production']
export function carriedInputs(s){
 return h`<section class="pp-summary" aria-label="${t('Carried planning inputs','مدخلات التخطيط المنقولة')}">
   <strong>${t('Check the product inputs used for this lot','راجع مدخلات المنتج المستخدمة لهذه الشحنة')}</strong>
   <dl class="pp-status" data-lot-inputs>
     <div><dt>FOB</dt><dd>${aed(s.fob_value_aed)}</dd></div>
     <div><dt>${t('Ex-Works','سعر المصنع')}</dt><dd>${aed(s.ex_works_value_aed)}</dd></div>
     <div><dt>${t('Annual shipments','الشحنات السنوية')}</dt><dd>${s.annual_shipments?num(s.annual_shipments):'—'}</dd></div>
   </dl>
   <p><bdi>${s.exporter_zone}</bdi> · ${t('Labour','العمالة')} ${aed(s.direct_labor_aed)}
     · ${t('Overhead','المصاريف العامة')} ${aed(s.direct_overhead_aed)}</p>
   <p class="muted">${t('The saved process and materials carry forward. Material origin is unverified if its declaration is undated or expires before the required date. If any saved inputs changed, create a new product version first.',
      'يُعاد استخدام عملية التصنيع والمواد المحفوظة. يبقى منشأ المادة غير مؤكد إذا كان الإقرار بلا تاريخ صلاحية أو ينتهي قبل الموعد المطلوب. أنشئ أولاً إصداراً جديداً للمنتج إذا تغيّرت المدخلات.')}</p>
 </section>`
}
function citation(k,day,ref) {
 const title=sourceName(k)
 return h`<fieldset class="pp-items">
   <legend>${title}</legend>
   <div class="pp-grid">
     <label>${t('Issuer','الجهة المصدرة')}<input name="${k}_issuer" required minlength="2" maxlength="128" dir="auto"></label>
     <label>${t('Record reference','مرجع السجل')}<input name="${k}_reference" required minlength="2" maxlength="96" dir="auto"></label>
     <label>${t('Issued on','تاريخ الإصدار')}<input type="date" name="${k}_issued" required max="${day}"></label>
     <div class="pp-wide">
       <p class="muted">${t('Example only. Use consecutive lines from your own record, including its reference, this shipment and the date in YYYY-MM-DD format.',
         'مثال فقط. اقتبس أسطراً متتالية من سجلك تتضمن مرجعه ورقم هذه الشحنة وتاريخ الإصدار بصيغة YYYY-MM-DD.')}</p>
       <div class="pp-summary">
         ${t('Shipment','الشحنة')} · <bdi data-lot-ref>${ref}</bdi><br>
         ${t('Reference','المرجع')} · <bdi>${k==='valuation'?'VAL-101':'WO-502'}</bdi><br>
         ${t('Date','التاريخ')} · <bdi>${day}</bdi><br>
         ${k==='valuation'?t('Customs value = AED 250,000.00','القيمة الجمركية = ٢٥٠٬٠٠٠٫٠٠ درهم'):
                t('Final manufacture in UAE = Yes','التصنيع النهائي في الإمارات = نعم')}
       </div>
     </div>
     <label class="pp-wide">${t('Verbatim excerpt','اقتباس حرفي')} · ${title}
       <textarea name="${k}_excerpt" rows="5" dir="auto" maxlength="2400" required></textarea>
     </label>
     <label class="pp-wide">${t('Original file, optional · searchable PDF or UTF-8 text, up to 512 KiB',
                                'الملف الأصلي اختياري · PDF قابل للبحث أو نص UTF-8 بحد أقصى ٥١٢ كيلوبايت')}
       <input type="file" name="${k}_file" accept=".pdf,.txt,.tsv,.csv,.md,.json">
     </label>
     <label hidden>${t('Page in original file','الصفحة في الملف الأصلي')}<input type="number" disabled required min="1" max="12" step="1" value="1" name="${k}_page"></label>
   </div>
 </fieldset>`
}

export function lotForm(ctx,ref,market,pending=false){
 return h`${!pending&&h`<label class="pp-box"><input type="checkbox" name="with_facts">
       ${t('I have current valuation and production records for this lot.','لديّ سجلات التقييم والتصنيع الحالية لهذه الشحنة.')}</label>
       <p class="muted">${t('Leave this unchecked to open a held estimate. If the market and code are supported, add the missing records here before the deadline, other edits or external review.',
                          'اترك هذا الخيار دون تحديد لبدء تقدير معلّق. إذا كان السوق والرمز مدعومين، أضف السجلات هنا قبل الموعد النهائي وأي تعديل آخر أو مراجعة خارجية.')}</p>`}
   <fieldset data-lot-fields ${!pending&&h`disabled hidden`}>
     <legend>${t('Fresh facts for shipment','البيانات الجديدة للشحنة')} · <bdi data-lot-ref>${ref}</bdi></legend>
     <p>${t('These private records support planning. Pasted excerpts and file matches cannot authenticate the issuer. No document approval, supplier request or customs filing follows.',
            'السجلات الخاصة تدعم التخطيط. الاقتباس أو تطابق الملف لا يثبت صحة الجهة المصدرة. لا تنتج موافقة أو مراسلة مورد أو تقديم جمركي.')}</p>
     <div class="pp-grid">
       <label>${t('Customs value · AED','القيمة الجمركية بالدرهم')}
         <input type="number" min="0.01" max="10000000000000" step="0.01" required name="lot_value"></label>
       <label>${t('Final manufacture in UAE','التصنيع النهائي في الإمارات')}
         <select name="lot_made" required>
           <option value="">${t('Check the record','راجع السجل')}</option>
           <option value="yes">${t('Yes','نعم')}</option>
           <option value="no">${t('No','لا')}</option>
         </select>
       </label>
       <label data-lot-addon ${market!=='UAE-IN'&&h`hidden`}>${t('Assumed surcharge on basic duty · %','زيادة مفترضة على الرسم الأساسي · ٪')}
         <input type="number" min="0" max="100" step="0.01" value="0" required name="lot_addon"></label>
       <p class="pp-wide muted" data-lot-addon ${market!=='UAE-IN'&&h`hidden`}>${t('Zero excludes this add-on from the estimate. Confirm any charge and waivers separately.',
               'الصفر يستبعد الزيادة من التقدير. تحقّق من الرسم والإعفاءات بصورة مستقلة.')}</p>
     </div>
     ${kinds.map(k=>citation(k,ctx.day,ref))}
     <label class="pp-box"><input type="checkbox" name="facts_checked" required>
       <span>${t('I checked both records for this exact lot today and confirm these planning inputs.','راجعت السجلين لهذه الشحنة بالتحديد اليوم وأؤكد مدخلات التخطيط.')}
       <br><bdi dir="ltr">${ctx.day}</bdi></span></label>
   </fieldset>`
}

export function pendingForm(ctx,p){
 const k=ctx.data.pending_lot
 if(!k||p.id!==k.product||p.version!==k.version||ctx.case?.case_id!==k.case_id)return ''
 const s=ctx.case.original_shipment
 return h`<details id="pp-supplement"><summary>${t('On hold · add shipment facts','معلّق · أضف بيانات الشحنة')} · <bdi>${s.shipment_id}</bdi></summary>
   <form data-pp-form="supplement">
     <p><bdi>${s.destination_corridor} · ${s.product_hs_code} · ${s.shipment_id}</bdi> · ${date(s.expected_shipment_date)}</p>
     <p>${t('Confirm once on this unedited estimate. The original deadline still applies. Recheck documents and approvals separately.',
            'أكّد مرة واحدة على التقدير غير المعدّل. يبقى الموعد النهائي الأصلي سارياً. راجع المستندات والموافقات بصورة مستقلة.')}</p>
     ${carriedInputs(s)}
     ${lotForm(ctx,s.shipment_id,s.destination_corridor,true)}
     <div class="actions"><button type="submit" class="primary">${t('Confirm and recalculate','تأكيد وإعادة الحساب')}</button></div>
   </form></details>`
}

export function bindLots(el){
 for(const form of el.querySelectorAll('form[data-pp-form="start"],form[data-pp-form="supplement"]')){
   const fields=form.querySelector('[data-lot-fields]'),f=form.elements
   for(const k of kinds){
     const file=f[k+'_file'],page=f[k+'_page']
     file.onchange=()=>{page.closest('label').hidden=page.disabled=!file.files[0]}
   }
   if(f.with_facts){
     f.with_facts.onchange=()=>{
       fields.hidden=fields.disabled=!f.with_facts.checked
       f.facts_checked.checked=false
     }
     f.shipment_id.oninput=()=>form.querySelectorAll('[data-lot-ref]').forEach(ref=>ref.textContent=f.shipment_id.value.trim())
     f.market.onchange=()=>{
       f.hs.value=''
       form.querySelectorAll('[data-lot-addon]').forEach(a=>a.hidden=f.market.value!=='UAE-IN')
       f.lot_addon.disabled=f.market.value!=='UAE-IN'
       if(f.lot_addon.disabled)window.OriginBridgeNumbers.set(f.lot_addon,0)
     }
   }
   form.addEventListener('input',e=>{
     if(e.target!==f.facts_checked&&e.target!==f.confirmed){
       f.facts_checked.checked=false
       if(f.confirmed)f.confirmed.checked=false
     }
   })
 }
}

async function readOriginal(file,page){
 if(!file)return null
 if(!file.size||file.size>524288)throw new Error(t('Use a nonempty file up to 512 KiB.','استخدم ملفاً غير فارغ بحد أقصى ٥١٢ كيلوبايت.'))
 const bytes=new Uint8Array(await file.arrayBuffer())
 let value=''
 for(let i=0;i<bytes.length;i+=8192)value+=String.fromCharCode(...bytes.subarray(i,i+8192))
 return {name:file.name,page,content:btoa(value)}
}

export async function readLot(ctx,form){
 const f=form.elements, values=new FormData(form)
 const num=key=>window.OriginBridgeNumbers.number(f[key])
 let data,market,ref
 if(form.dataset.ppForm==='start'){
   ref=values.get('shipment_id').trim()
   market=values.get('market')
   data={shipment_id:ref,market,hs:window.OriginBridgeNumbers.latinDigits(values.get('hs').trim()),
         confirmed:values.has('confirmed'),due:values.get('due')}
   if(!values.has('with_facts'))return data
 }else{
   data={...ctx.data.pending_lot}
   ref=ctx.case.original_shipment.shipment_id
   market=ctx.case.original_shipment.destination_corridor
 }
 data.facts={shipment_id:ref,as_of:ctx.day,confirmed:values.has('facts_checked'),
             customs_value_aed:num('lot_value'),assumed_surcharge_pct:market==='UAE-IN'?num('lot_addon'):0,
             confirmed_final_manufacture_uae:values.get('lot_made')==='yes'}
 await Promise.all(kinds.map(async k=>{
    const v=name=>values.get(k+'_'+name).trim()
    data.facts[k]={issuer:v('issuer'),reference:v('reference'),issued_on:v('issued'),excerpt:v('excerpt'),
                   original:await readOriginal(f[k+'_file'].files[0],num(k+'_page'))}
 }))
 return data
}

export function lotEvidence(link){
 const facts=link.facts
 if(!facts)return ''
 if(facts.held)return h`<p class="warning">${t('Planning sources need an integrity review.','تحتاج مصادر التخطيط إلى مراجعة السلامة.')}</p>`
 return h`<details>
   <summary>${t('Confirmed planning inputs','مدخلات التخطيط المؤكدة')} · <bdi>${facts.shipment_id} · v${facts.edition}</bdi> · ${date(facts.as_of)}</summary>
   <p>${t('At entry · customs value','عند الإدخال · القيمة الجمركية')} · ${aed(facts.customs_value_aed)}
    ${facts.destination_corridor==='UAE-IN'&&h` · ${t('assumed add-on','الزيادة المفترضة')} ${pct(facts.assumed_surcharge_pct)}`}</p>
   <p>${t('Final manufacture in UAE','التصنيع النهائي في الإمارات')} · ${facts.confirmed_final_manufacture_uae?t('Yes','نعم'):t('No','لا')}</p>
   ${kinds.map(k=>{
      const src=facts[k],file=src.original
      return h`<details><summary>${sourceName(k)} · <bdi>${src.reference}</bdi></summary>
       <p><bdi>${src.issuer}</bdi> · ${date(src.issued_on)}</p>
       <p class="muted">${file?t('Matched to supplied file. Issuer unverified.','طابق الملف المرفق. لم يتم التحقق من الجهة المصدرة.'):
                t('Manual excerpt only. Issuer unverified.','اقتباس يدوي فقط. لم يتم التحقق من الجهة المصدرة.')}</p>
       <div class="pp-summary">${src.excerpt.split('\n').map(line=>h`<div dir="auto">${line}</div>`)}</div>
       ${file&&h`<p><bdi>${file.name}</bdi> · ${t('p.','ص.')} ${file.page}</p>
         <p><small dir="ltr">SHA-256 · ${file.sha256}</small></p>
         <button type="button" class="pp-action" data-pp="lot_source" data-id="${link.case_id}" data-kind="${k}">
         ${t('Download original','تنزيل الأصل')}</button>`}
      </details>`
   })}
 </details>`
}

export async function downloadOriginal(ctx,p,b){
 const link=p.cases.find(c=>c.case_id===b.dataset.id)
 const res=await ctx.act('lot_source',{product:p.id,case_id:link.case_id,kind:b.dataset.kind,digest:link.facts.digest})
 if(!res.content)return
 const bytes=Uint8Array.from(atob(res.content),c=>c.charCodeAt(0))
 const a=document.createElement('a')
 a.download=res.name
 a.href=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}))
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
