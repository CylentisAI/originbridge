import {h,t,rtl,aed,sourceLink} from '../ui.js'
import {generalInputs,generalResult} from './indonesia.js'

const ltr=x=>h`<bdi dir="ltr">${x}</bdi>`
const title=b=>b==='EXW'?t('Ex-works','سعر المصنع'):t('FOB','سعر FOB')
const amount=(key,label,optional=false)=>h`<label>${label}
 <input type="text" dir="ltr" inputmode="decimal" maxlength="17" name="${key}" autocomplete="off"
        ${!optional&&h`required`} placeholder="AED">
</label>`
const mass=(key,label)=>h`<label>${label}
 <input type="text" name="${key}" dir="ltr" maxlength="18" inputmode="decimal" autocomplete="off" placeholder="g">
</label>`
const trialKey=n=>n.display_code

export function materialInputs(x){
 if(x.general_terms)return generalInputs(x,amount)
 const terms=x.origin_terms
 if(!terms)return ''
 const bases=Object.keys(terms.basis)
 const content=Object.values(terms.basis).some(Boolean)
 const selectable=content||terms.cap
 const name=terms.combined&&!content?terms.shift+' + '+terms.method:terms.shift?terms.shift+(content?' / '+terms.method:''):terms.method
 return h`<details class="m-print m-math">
   <summary>${t('Test your material values','اختبر قيم المواد')} · ${ltr(name)}</summary>
   <p>${terms.route_summary?t(...terms.route_summary):terms.article==='7.3'?t('Use the same goods and quantities under Article 7.3 and Annex 7A. Enter AED. No customs amount is required.', 'استخدم نفس السلع والكميات وفق المادة ٧٫٣ والملحق ٧أ. أدخل القيم بالدرهم. لا يلزم مبلغ جمركي.'):t('Use AED for the same goods and quantity. Enter prices and material values under Article 3.4. Keep this separate from the customs value above.',
           'استخدم الدرهم للسلع والكمية نفسها. أدخل الأسعار وقيم المواد وفق المادة ٣.٤ بصورة مستقلة عن القيمة الجمركية أعلاه.')}</p>
   ${terms.route_summary&&h`<p>${t('Use AED for the same product and quantity throughout. Apply the valuation rules below.','استخدم الدرهم للمنتج والكمية نفسيهما. طبّق قواعد التقييم أدناه.')}</p>`}
   ${terms.combined&&content&&h`<p>${t('Two alternatives. Compare content alone, or meet both the shift test and the lower content threshold.',
      'خياران. افحص نسبة القيمة وحدها أو حقق شرط التحول مع نسبة القيمة الأقل.')}</p>`}
   ${terms.cap&&h`<p>${terms.combined_cap?
       t('Test the first limit independently. For the other route both the shift and the second limit must hold.',
         'اختبر الحد الأول بمفرده. يشترط المسار الآخر تحقيق التغيير والحد الثاني معاً.'):
      terms.cap_and_shift?t('The value limit and tariff shift must both be met.','يجب تحقيق حد القيمة وشرط تغيير التصنيف معاً.'):
      !terms.shift?t('Check the separate ex-works limit for non-originating materials.','تحقق من الحد المستقل للمواد غير المنشأة من سعر المصنع.'):
      terms.cap.materials==='all'?
      t('The printed limit applies to all materials. For a separate shift test, give the portion of non-originating inputs that did not change classification.',
        'الحد المطبوع يشمل جميع المواد. لاختبار التحول بصورة مستقلة، أدخل قيمة المدخلات غير المنشأة التي لم يتغير تصنيفها.'):
      t('Compare the ex-works limit or test the shift. The shift allowance cannot increase the value limit.',
        'قارن الحد بسعر المصنع أو اختبر التحول. لا يرفع سماح التحول حد القيمة.')}</p>`}
   ${terms.tolerance_by_basis&&h`<p>${t('Non-shifting materials stay in the total. Apply the allowance on the selected basis.',
         'تظل المواد التي لم تحقق التحول ضمن الإجمالي. طبّق السماح وفق أساس السعر المختار.')}
         <bdi dir="ltr">FOB ${terms.tolerance_by_basis.FOB}% · EXW ${terms.tolerance_by_basis.EXW}%</bdi></p>`}
   <form id="m-trial" autocomplete="off">
     <div class="m-trial-fields">
       <label>${t('Price basis','أساس السعر')}
        <select name="basis" required>${bases.length>1&&h`<option value="">${t('Choose a basis','اختر الأساس')}</option>`}
         ${bases.map(b=>h`<option value="${b}">${title(b)}${terms.basis[b]?' · '+terms.basis[b]+'%':''}</option>`)}
        </select>
       </label>
       ${amount('price_aed',t('Price · AED','السعر · درهم'))}
       ${amount('vnm_aed',t('Non-originating materials · AED','المواد غير المنشأة · درهم'))}
       ${terms.tolerance_basis==='EXW'&&bases.includes('FOB')&&h`<div data-exw hidden>
         ${amount('exw_aed',t('Ex-works price for the shift test · AED','سعر المصنع لاختبار التحول · درهم'),true)}
       </div>`}
       ${terms.shift_options&&h`<label>${t('Do the goods and their parts or accessories share a four-digit heading?','هل تشترك السلعة وأجزاؤها أو لوازمها في بند من أربعة أرقام؟')}
         <select name="parts_heading">
           <option value="">${t('Test value content only','اختبار المحتوى فقط')}</option>
           <option value="same_heading">${t('Yes · compare six digits (CTSH)','نعم · قارن ست خانات (CTSH)')}</option>
           <option value="otherwise">${t('No · compare four digits (CTH)','لا · قارن أربع خانات (CTH)')}</option>
         </select>
       </label>
       <div data-parts hidden>${amount('failed_shift_aed',t('Value failing the selected change · AED','قيمة المواد التي لم تحقق التغيير المختار · درهم'),true)}</div>`}
       ${terms.weight_tolerance_pct&&h`<div class="m-trial-weight">
        <details><summary>${t('Test by weight','اختبار الوزن')} · ${ltr(terms.weight_tolerance_pct+'%')}</summary>
          <p>${t('The weight and value allowances are alternatives. Use grams for the same quantity and up to three decimals.',
            'سماح الوزن وسماح القيمة بديلان. أدخل بالغرام للكمية نفسها حتى ثلاث منازل عشرية.')}</p>
          ${mass('good_g',t('Finished goods · g','السلع النهائية · غ'))}
          ${mass('failed_g',t('Non-originating inputs failing the change · g','مواد غير منشأة لم تحقق التغيير · غ'))}
        </details>
       </div>`}
       ${terms.shift&&amount('failed_shift_aed',
         h`${t('Of those, value failing ','منها قيمة ما لم يستوفِ ')}${ltr(terms.shift)}
           ${selectable&&t(' · optional',' · اختياري')}`,!!selectable)}
       ${terms.same_heading_exw_pct&&amount('same_heading_aed',
          t('All materials under the same heading · optional','جميع مواد البند نفسه · اختياري'),true)}
       ${terms.cap?.materials==='all'&&amount('all_materials_aed',
          t('All originating and non-originating materials · AED','إجمالي قيمة المواد ذات المنشأ وغير المنشأة · درهم'),true)}
     </div>
     ${terms.shift&&h`<p class="muted">${t('Compare the first '+terms.digits+' HS digits of each relevant input with the product. Include all non-shifting inputs in the total. Enter zero only if confirmed.',
            'قارن أول '+terms.digits+' خانات من رمز كل مدخل مع المنتج. أدرج قيمة كل المدخلات التي لم تتغير في المجموع. لا تدخل صفراً إلا بعد التأكد.')}</p>`}
     ${terms.tolerance_basis==='EXW'&&bases.includes('FOB')&&h`<p class="muted">${t('A tolerance always uses the ex-works price, even if you use FOB to test the regional content.',
       'يُحسب السماح دائماً على سعر المصنع حتى عند اعتماد سعر فوب لاحتساب القيمة الإقليمية.')}</p>`}
     ${terms.same_heading_exw_pct&&h`<p class="muted">${t('For the separate 20% test include all materials sharing the first four digits, regardless of origin. The allowances do not add up.',
       'يشمل اختبار ٢٠٪ المنفصل جميع المواد المتطابقة في أول أربع خانات مهما كان المنشأ. لا تجمع النسب.')}</p>`}
     <button class="secondary" type="submit">${t('Calculate headroom','حساب الهامش')}</button>
     <div data-math-result role="status" aria-live="polite"></div>
   </form>
   <details><summary>${t('Which amounts count?','ما هي القيم المحتسبة؟')}</summary>
    <p>${terms.route_summary?t('Use the valuation provision cited for this destination. Check input freight, insurance, local transport and refundable taxes before using the figures.',
       'استخدم قواعد التقييم المذكورة للوجهة. راجع الشحن والتأمين والنقل المحلي والضرائب القابلة للاسترداد قبل إدخال المبالغ.'):terms.article==='7.3'?t('Confirm valuation under the Arabic text and that the product description matches. Keep traceable production and input records.',
       'أكد التقييم وفق النص العربي وانطباق الوصف على المنتج. احتفظ بسجلات التصنيع والمدخلات.'):t('Check the customs value of each imported non-originating material, including freight and insurance to the import port. If unavailable and unascertainable, check the first ascertainable price. For local purchases exclude delivery costs as specified in Article 3.4.',
          'راجع القيمة الجمركية لكل مادة غير منشأة مستوردة بما فيها الشحن والتأمين حتى ميناء الاستيراد. إن تعذر تحديدها فراجع أول سعر يمكن التحقق منه. للمشتريات المحلية استبعد تكاليف التسليم وفق المادة ٣.٤.')}</p>
    <p>${t('Confirm accumulation, packaging and other input exclusions before entering amounts. A change in price basis requires the corresponding price.',
          'تأكد من التراكم والتغليف واستثناءات المدخلات الأخرى قبل إدخال القيم. عند تغيير أساس السعر أدخل السعر الموافق له.')}</p>
    <div class="m-biblio">${terms.sources.map(s=>h`<div>${sourceLink(s.url,s.title+' · '+(s.page||s.pages?.[0]))}</div>`)}</div>
   </details>
   <details><summary>${t('Ask the WhatsApp agent','اسأل وكيل واتساب')}</summary>
    <p>${t('Replace the sample amounts before sending. “Failed” is the subset missing the required tariff shift. Chat history is retained with the case.',
       'استبدل القيم التوضيحية قبل الإرسال. «لم تتحول» هي قيمة المدخلات التي لم تستوفِ التحول. تُحفظ المحادثة ضمن سجل الحالة.')}</p>
    <code dir="ltr">${'Origin test '+x.national.country+' '+trialKey(x.national)+' '+x.national.as_of+
      ' EXW 100000 VNM 65000'+(terms.shift?' failed 15000':'')+
      (terms.same_heading_exw_pct?' same 18000':'')+(terms.cap?.materials==='all'?' total 68000':'')+
      (terms.weight_tolerance_pct?' weight 1000g failed 99g':'')+(terms.shift_options?' parts same':'')}</code>
   </details>
 </details>`
}

function delta(m,hold=false){
 return h`<p class="${m.within&&!hold?'m-gap':'m-warning'}">
   ${t('Maximum','الحد الأعلى')} ${aed(m.limit_aed)} · ${m.within?t('Room','هامش متاح'):t('Excess','تجاوز')}
   <strong>${aed(m.within?m.room_aed:m.excess_aed)}</strong>
 </p>`
}
function toleranceDetail(r){
 const a=r.relief,b=r.parallel
 if(!a&&!b)return ''
 const notes={
   unused:t('The declared inputs all shift. No tolerance needed.','حققت جميع المدخلات المصرح بها التحول دون حاجة إلى السماح.'),
   available:t('Total non-originating materials also fall within the ceiling for using tolerance.','إجمالي المواد غير المنشأة ضمن سقف استخدام السماح.'),
   above_tolerance:t('The non-shifting amount exceeds the tolerance.','تتجاوز قيمة المواد التي لم تتحول حد السماح.'),
   above_cap:t('Tolerance unavailable. Total non-originating materials exceed the applicable ceiling.','السماح غير متاح. تتجاوز قيمة المواد غير المنشأة السقف المطبق.'),
   review:t('Hold tolerance. The total exceeds the lower of two ceilings. Check Article 3.7(2) with the importer.','أوقف السماح. تجاوز المجموع الحد الأقل من سقفين. راجع المادة 3.7(2) مع المستورد.')
 }
 const routes={
   missing:t('Confirm the value that fails the shift.','أكّد قيمة المدخلات التي لم تستوفِ التغيير.'),
   outside:t('At least one limit is exceeded.','تجاوزت القيم حدًا واحدًا على الأقل.'),
   within:t('Both figures are within limits.','الرقمان ضمن الحدود.'),
   review:t('Pending review of the tolerance.','بانتظار مراجعة السماح.')
 }
 return h`${a&&h`<p class="${a.state==='unused'||a.within?'muted':'m-warning'}">${notes[a.state]}
      ${a.state!=='unused'&&ltr(a.maximum_pct+'% EXW')}</p>`}
   ${b&&h`<h4>${t('Combined alternative','البديل المشترك')} · ${ltr(r.terms.shift+' + VNM ≤ '+b.ceiling.percentage+'% EXW')}</h4>
     <p>${routes[b.state]}</p>${delta(b.ceiling)}`}`
}
function result(r){
 const c=r.content,u=r.tolerance
 return h`<div class="m-print">
   ${c&&h`<h4>${ltr(r.terms.method+' '+c.displayed_pct+'%')} · ${t('Minimum','الحد الأدنى')} ${ltr(c.required_pct+'%')}</h4>
     ${delta(c)}<p class="muted">${t('Shown rounded down to four decimals. The test uses full precision.',
          'يُعرض الرقم مقرباً للأسفل إلى أربع منازل ويستخدم الاختبار الدقة الكاملة.')}</p>`}
   ${u?h`<h4>${ltr(u.shift)} · ${t('Tolerance','السماح')} ${ltr(u.percentage+'% '+u.basis)}</h4>${delta(u,r.relief?.state==='review'||r.relief?.state==='above_cap')}`:
      !r.weight&&r.terms.shift&&h`<p>${t('Tariff shift not tested. Confirm the amount that fails the change.',
       'لم يُفحص التحول الجمركي. أكّد قيمة المدخلات التي لم تستوفِ التغيير.')}</p>`}
   ${toleranceDetail(r)}
   ${r.weight&&h`<h4>${ltr(r.weight.shift+' · '+r.weight.percentage+'%')} · ${t('By weight','حسب الوزن')}</h4>
     <p class="${r.weight.within?'m-gap':'m-warning'}">${ltr(r.weight.failed_g+' g / '+r.weight.limit_g+' g')} ·
       ${r.weight.within?t('Within the weight limit','ضمن حد الوزن'):t('Exceeds the weight limit','يتجاوز حد الوزن')}</p>`}
   ${r.cap_test&&h`<p>${r.cap_test.both_within==null?t('Both tests are required. Check the missing input.','يلزم الاختباران. تحقق من المدخل الناقص.'):
       r.cap_test.both_within?t('Both figures are within limits.','الرقمان ضمن الحدود.'):t('At least one figure is outside the limits.','رقم واحد على الأقل خارج الحدود.')}</p>`}
   ${r.combined&&h`<h4>${c?t('Combined alternative','البديل المشترك'):t('Both tests required','يلزم الاختباران')} · ${ltr(r.terms.shift+' + '+r.terms.method+' '+r.combined.required_pct+'%')}</h4>
    <p>${r.combined.both_within==null?t('The shift test is missing.','لم يُحتسب التحول.'):
        r.combined.both_within?t('Both figures are within limits.','الرقمان ضمن الحدود.'):t('At least one figure is outside the limits.','رقم واحد على الأقل خارج الحدود.')}</p>
    <small>${t('Content portion','جزء القيمة')}</small>${delta(r.combined.content)}`}
   ${r.same_heading&&h`<h4>${t('All materials under the same heading','جميع مواد البند نفسه')} · ${ltr("20% EXW")}</h4>${delta(r.same_heading)}`}
   ${r.ceiling&&h`<h4>${r.parallel?t('Independent value limit','حد القيمة المستقل'):r.ceiling.materials==='all'?t('All materials','جميع المواد'):t('Non-originating materials','المواد غير المنشأة')} · ${ltr(r.ceiling.percentage+'% EXW')}</h4>${delta(r.ceiling)}`}
   ${r.terms.cap&&!r.ceiling&&h`<p>${t('All-materials limit not tested.','لم يختبر حد جميع المواد.')}</p>`}
   <small>${t('Arithmetic only. Check actual inputs, production, transit and proof. No shipment or submission changed.',
        'حساب توضيحي فقط. تحقق من المدخلات الفعلية والتصنيع والعبور والإثبات. لم تتغير الشحنة أو الطلب.')}</small>
 </div>`
}

export function bindMaterialInputs(ctx,output,x){
 const f=output.querySelector(x.general_terms?'#m-general-trial':'#m-trial')
 if(!f)return
 const view=f.querySelector('[data-math-result]'),button=f.querySelector('button[type="submit"]')
 const n=x.national
 let generation=0
 function clear(){
   generation++
   view.replaceChildren()
   button.disabled=false
   view.setAttribute('aria-busy','false')
 }
 f.addEventListener('input',clear)
 f.elements.basis.onchange=()=>{
   clear()
   f.elements.price_aed.value=''
   if(f.elements.exw_aed){
     f.elements.exw_aed.value=''
     f.querySelector('[data-exw]').hidden=f.elements.basis.value!=='FOB'
   }
 }
 if(f.elements.parts_heading)f.elements.parts_heading.onchange=()=>{
   clear()
   f.elements.failed_shift_aed.value=''
   f.querySelector('[data-parts]').hidden=!f.elements.parts_heading.value
 }
 f.onsubmit=async e=>{
   e.preventDefault()
   clear()
   const rev=generation
   const body={hs:trialKey(n),on:n.as_of,edition:(x.general_terms||x.origin_terms).control,basis:f.elements.basis.value}
   if(x.general_terms&&f.elements.all_shifted.value)body.all_shifted=f.elements.all_shifted.value==='yes'
   for(const k of ['price_aed','vnm_aed','failed_shift_aed','all_materials_aed','same_heading_aed','exw_aed','parts_heading','good_g','failed_g']){
     const value=f.elements[k]?.value.trim()
     if(value)body[k]=x.general_terms?(window.OriginBridgeNumbers?.parse(value)??value):
       value.replace(/[٠-٩۰-۹]/g,d=>String(d.charCodeAt(0)%16)).replace('٫','.')
   }
   const current=()=>rev===generation&&f.isConnected&&!ctx.signal.aborted
   button.disabled=true
   view.setAttribute('aria-busy','true')
   try{
     const reply=await fetch('/api/markets/'+n.corridor+'/materials',{method:'POST',
          cache:'no-store',signal:ctx.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
     const data=await reply.json()
     if(!current())return
     if(!reply.ok)throw new Error(!rtl()&&typeof data.detail==='string'?data.detail:
         t('Check the edition and amounts. Use AED with up to two decimals and no grouping.',
           'راجع الإصدار والقيم بالدرهم. استخدم منزلتين عشريتين كحد أقصى من دون فواصل الآلاف وتأكد أن الجزء لا يتجاوز الإجمالي.'))
     view.innerHTML=String(x.general_terms?generalResult(data):result(data))
   }catch(error){
     if(current())view.innerHTML=String(h`<p class="m-warning">${error.message}</p>`)
   }finally{
     if(current()){button.disabled=false;view.setAttribute('aria-busy','false')}
   }
 }
}
