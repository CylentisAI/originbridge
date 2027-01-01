import {h,t,button,go,note,details,a} from './ui.js'
import {productionForm,productionRecord} from './production.js'
import {markets,watch,destination} from './destinations.js'
const operationCodes = ['unconfirmed','substantial_manufacturing','chemical_formulation_blending','machining_assembly_testing','extrusion_fabrication','roasting_conching_processing','simple_repackaging_labeling','simple_dilution_mixing','simple_sorting_washing','simple_preservation_freezing_drying','simple_assembly_disassembly','simple_cutting_slicing_peeling','simple_painting_polishing_ironing','simple_slaughter_of_animals','simple_combining_sets']
const option = (key,label,selected)=>h`<option value="${key}" ${key===selected&&h`selected`}>${label}</option>`
export function corridor(value, unknown=false) {
  return h`<label>${t('Destination','الوجهة')}<select name="corridor">
    ${unknown && option('UAE-UNSET',t('Read from file','من الملف'),value)}
    <optgroup label="${t('National shipment screens','فحوص الشحنات الوطنية')}">${markets.map(k=>option('UAE-'+k,destination(k),value))}</optgroup>
    <optgroup label="${t('Watchlist','قائمة المتابعة')}">${watch.map(k=>option('UAE-'+k,destination(k),value))}</optgroup></select></label>`
}
const operationNames={
  unconfirmed:'لم يتأكد بعد',substantial_manufacturing:'تصنيع جوهري',
  chemical_formulation_blending:'تركيب ومزج كيميائي',machining_assembly_testing:'تشغيل وتجميع واختبار',
  extrusion_fabrication:'بثق وتصنيع',roasting_conching_processing:'تحميص ومعالجة وخلط',
  simple_repackaging_labeling:'إعادة تعبئة ووضع ملصقات فقط',simple_dilution_mixing:'تخفيف أو مزج بسيط',
  simple_sorting_washing:'فرز وغسل بسيط',simple_preservation_freezing_drying:'حفظ أو تجميد أو تجفيف بسيط',
  simple_assembly_disassembly:'تجميع أو تفكيك بسيط',simple_cutting_slicing_peeling:'تقطيع أو تقشير بسيط',
  simple_painting_polishing_ironing:'طلاء أو تلميع أو كي بسيط',simple_slaughter_of_animals:'ذبح الحيوانات فقط',
  simple_combining_sets:'جمع السلع في مجموعات فقط'
}
const operation = value => h`<label class="full">${t('Manufacturing process','عملية التصنيع')}<select name="manufacturing_operation">
  ${operationCodes.map(k=>option(k,t(k.replaceAll('_',' '),operationNames[k]),value))}</select></label>`
const box = (field,text,checked)=>h`<label class="check"><input name="${field}" type="checkbox" ${checked&&h`checked`}>${text}</label>`
const text = (field,title,v,props=null)=>h`<label>${title}<input type="text" name="${field}" value="${v}" dir="auto" ${props}></label>`
const amount = (field,title,v,required=false)=>h`<label>${title}<input name="${field}" type="number" dir="ltr" min="0" max="10000000000000" step="0.01" value="${v??''}" ${required&&h`required`}></label>`
const submit = label=>h`<button class="btn primary" type="submit">${go(label)}</button>`
const warning = ()=>note(t('Use fictional or redacted data only. Files are processed on this server. No external AI service is needed. Check extracted values before relying on them.',
  'استخدم بيانات تجريبية أو منقحة فقط. تتم المعالجة على هذا الخادم دون الحاجة لخدمة ذكاء اصطناعي خارجية. راجع القيم المستخرجة.'),'warm','shield')
const originBox = (line,i) => h`<section class="fieldline"><strong dir="auto">${line.line_id} · ${line.description}</strong>
  <div class="grid">
    ${amount(i+'-value',t('Cost · AED','التكلفة بالدرهم'),line.cost_aed,true)}
    ${text(i+'-origin',t('Origin · ISO country','بلد المنشأ'),line.origin_country||'',h`maxlength="2" pattern="[a-zA-Z]{2}"`)}
    ${text(i+'-hs',t('Input HS','رمز المدخل'),line.hs_code)}
    <label>${t('Declaration expiry','انتهاء الإقرار')}<input type="date" name="${i}-expiry" value="${line.declaration_expiry_date||''}"></label>
    ${box(i+'-verified',t('Origin supported by evidence','يوجد إثبات منشأ'),line.origin_verified)}
    ${box(i+'-switch',t('Approved to seek a replacement','مصرّح بالبحث عن بديل'),line.swappable)}
  </div></section>`

function edit(s) {
  const x=(s.c||s.run).shipment
  return h`${warning()}
    <p>${t('Changes create a separate analysis. Existing case approvals and documents stay unchanged. If a new value conflicts with a document, resolve it in the full input below.',
      'يؤدي التعديل إلى إنشاء تحليل منفصل دون تغيير موافقات الملف الحالي أو مستنداته. عدّل المدخل الكامل أدناه لحل تعارض المستندات.')}</p>
    <p class="micro">${t('Only enable replacements the buyer permits. Changing the origin or HS resets the evidence and permission on that line.',
      'اسمح بالتبديل بموافقة المشتري فقط. تغيير المنشأ أو الرمز يمسح إثبات ذلك المكوّن والإذن باستبداله.')}</p>
    <form id="edit" class="stack"><div class="grid">
      ${text('product_name',t('Product','المنتج'),x.product_name,h`required`)}
      ${corridor(x.destination_corridor,true)}
      ${text('product_hs_code',t('HS · full destination code','الرمز الجمركي الكامل للوجهة'),x.product_hs_code)}
      <label>${t('Planned export date','تاريخ التصدير المتوقع')}<input name="expected_shipment_date" type="date" value="${x.expected_shipment_date||''}"></label>
      <label>${t('Expected customs entry','تاريخ الاستيراد المتوقع')}<input name="expected_import_date" type="date" value="${x.expected_import_date||''}">
         <small>${t('Leave blank to use the dispatch date as an assumption.','اتركه فارغاً لاستخدام تاريخ الشحن كافتراض.')}</small></label>
      <label data-member ${x.destination_corridor!=='UAE-EAEU'&&h`hidden`}>${t('Importing EAEU member','الدولة المستوردة في الاتحاد الأوراسي')}
        <select name="import_country">${option('',t('Confirm the member','أكّد الدولة العضو'),x.import_country)}
          ${['KZ','AM','BY','KG','RU'].map(k=>option(k,k==='KZ'?destination('EAEU'):k,x.import_country))}</select>
        <small>${t('Domestic duty evidence covers Kazakhstan only.','الدليل الجمركي المحلي متاح لكازاخستان فقط.')}</small></label>
      <label>${t('Days after materials arrive','الأيام بعد وصول المواد')}
        <input name="post_delivery_days" type="number" min="0" max="180" step="1" inputmode="numeric" dir="ltr" required value="${x.post_delivery_days || 0}" aria-describedby="reserve-help">
        <small id="reserve-help">${t('Reserve calendar days for production, checks and dispatch. Evidence must last through shipment.','احجز أياماً تقويمية للإنتاج والفحص والإرسال. يجب أن تظل الأدلة سارية حتى الشحن.')}</small>
      </label>
      ${amount('fob_value_aed','FOB · AED',x.fob_value_aed,true)}
      ${amount('ex_works_value_aed','EXW · AED',x.ex_works_value_aed)}
      ${amount('customs_value_aed',t('Assumed customs value · AED','القيمة الجمركية المفترضة'),x.customs_value_aed)}
      ${amount('assumed_surcharge_pct',t('Assumed surcharge · % of duty','رسم إضافي مفترض %'),x.assumed_surcharge_pct,true)}
      ${amount('direct_labor_aed',t('Direct labour · AED','العمل المباشر'),x.direct_labor_aed,true)}
      ${amount('direct_overhead_aed',t('Direct overhead · AED','المصروفات المباشرة'),x.direct_overhead_aed,true)}
      ${operation(x.manufacturing_operation)}
    </div>
    ${productionForm((s.c||s.run).verdict,x)}
    ${box('confirmed_final_manufacture_uae',t('Final manufacturing takes place in the UAE.','التصنيع النهائي تم في الإمارات.'),x.confirmed_final_manufacture_uae)}
    ${details(t('Parts classification and optional rules','تصنيف القطع والقواعد الاختيارية'),h`<label>${t('Do the parts share the product’s four-digit heading?','هل تقع القطع تحت بند المنتج نفسه من أربع خانات؟')}
      <select name="parts_heading">${option('',t('Unconfirmed or not applicable','غير مؤكّد أو لا ينطبق'),x.parts_heading)}
      ${option('same_heading',t('Same heading','نفس البند'),x.parts_heading)}
      ${option('otherwise',t('Different heading','بند مختلف'),x.parts_heading)}</select>
      <small>${t('Used only where the product rule distinguishes parts.','يُستخدم فقط عندما تميز قاعدة المنتج بين أنواع القطع.')}</small></label>`)}
    <p hidden data-destination-warning role="status">${t('New market. Confirm the full destination code, customs value, import date and evidence. Previous sourcing permissions stay with the original case.','سوق جديدة. أكّد الرمز الكامل والقيمة الجمركية وتاريخ الاستيراد والأدلة. تبقى أذونات التوريد في الملف السابق.')}</p>
    ${details(t('Edit materials','تعديل المواد')+' · '+x.bom_lines.length,x.bom_lines.map(originBox))}
    ${submit(t('Run a fresh check','ابدأ فحصاً جديداً'))}</form>
    ${details(t('Full input · JSON','المدخل الكامل · JSON'),jsonForm(x))}`
}
function jsonForm(ship) {
  return h`<form id="json-edit" class="stack"><label>${t('Complete shipment input','بيانات الشحنة كاملة')}
    <textarea class="source-text" name="source" dir="ltr" rows="16" spellcheck="false" required>${ship?JSON.stringify(ship,null,2):''}</textarea></label>
    ${submit(t('Check JSON','فحص JSON'))}</form>`
}
function upload(s) {
  return h`${warning()}
    <p>${t('Start with a cost sheet, a short note or a full shipment. Check destination schedules across 20 markets. Enter the destination’s full code to check the material rule and any supported duty comparison.',
      'ابدأ بكشف تكلفة أو رسالة قصيرة أو شحنة كاملة. يمكنك مراجعة جداول ٢٠ سوقاً. أدخل رمز الوجهة الكامل لفحص قاعدة المواد ومقارنة الرسوم المتاحة.')}</p>
    ${details(t('Upload cost sheet','رفع قائمة التكاليف'),h`<form id="upload" class="stack">
      <label>${t('Choose file · 4 MB maximum','اختر ملفاً بحجم 4 ميغابايت كحد أقصى')}<input type="file" name="file" required accept=".csv,.xlsx,.tsv,.txt,.json,.docx,.pdf"></label>
      <small>CSV · XLSX · TXT · JSON · DOCX · ${t('text PDF only','ملف PDF نصي')}</small>
      <small>${t('For other tables, use a Swappable column with Yes or No. Missing permission keeps an input locked. You can review it in Edit shipment.',
        'في الجداول الأخرى أضف عمود «يمكن استبداله» بقيمة نعم أو لا. يبقى المكوّن مقفلاً دون إذن. راجعه في تعديل الشحنة.')}</small>
      ${a('/static/OriginBridge-planning.xlsx',t('Download planning workbook · no shipping documents','تحميل نموذج التخطيط دون مستندات الشحن'),'inline','download',true)}
      ${a('/static/OriginBridge-shipment.xlsx',t('Download the editable shipment workbook','تنزيل نموذج الشحنة القابل للتعديل'),'inline','download',true)}
      <small>${t('Use the two-sheet workbook before shipping. The full workbook adds document fields. Both use workbook values instead of the optional fields below.','استخدم نموذج التخطيط بورقتين قبل الشحن. يضم النموذج الكامل حقول المستندات. لقيم الملف الأولوية على الحقول أدناه.')}</small>
      <div class="grid">
        ${corridor('UAE-UNSET',true)}
        ${text('product_hs_code',t('Product HS','رمز المنتج'),'')}
        ${amount('fob_value_aed','FOB · AED',null)}
        ${text('product_name',t('Product name','اسم المنتج'),'')}
        ${operation('unconfirmed')}
      </div>
      ${submit(t('Read cost sheet','اقرأ قائمة التكاليف'))}
    </form>`,true)}
    ${details(t('Paste an English or Arabic note','ألصق رسالة عربية أو إنجليزية'),h`<form id="note" class="stack">
      <div class="actions">${button('template',t('English example','مثال إنجليزي'),'choice','','en')}
        ${button('template',t('Arabic example','مثال عربي'),'choice','','ar')}</div>
      <label>${t('Exporter’s message','رسالة المصدّر')}<textarea id="note-text" dir="auto" rows="7" name="raw_text" minlength="4" maxlength="32000" required></textarea></label>
      ${submit(t('Read message','اقرأ الرسالة'))}
      </form>`)}
    ${details(t('Paste complete JSON','ألصق JSON كاملاً'),jsonForm(null))}
    ${button('edit',t('Or edit the current shipment','أو عدّل الشحنة الحالية'),'inline','edit')}`
}
function reply(c) {
  return h`${warning()}
    <p>${t('The raw file is discarded after parsing. A case keeps the file name, digest and extracted evidence including text fragments. Use one response at a time.',
      'يُستبعد الملف الخام بعد التحليل. يُحتفظ باسمه وبصمته والأدلة المستخرجة بما فيها أجزاء النص. استخدم رداً واحداً في كل مرة.')}</p>
    <form class="stack" id="external-quote">
      <label>${t('Text PDF · maximum 2 MB','ملف PDF نصي بحد أقصى 2 ميغابايت')}<input name="file" type="file" accept="application/pdf,.pdf"></label>
      <label>${t('Or paste one supplier’s terms','أو ألصق شروط مورد واحد')}<textarea name="raw_text" dir="auto" rows="6" maxlength="32000" placeholder="Total AED 126,850. Delivery in 10 calendar days. Signed UAE origin declaration attached. Origin declaration valid until YYYY-MM-DD."></textarea></label>
      <small>${t('Include the full AED total, calendar days, declaration status and expiry. Check the actual item, quantity and declaration yourself.','أدخل الإجمالي بالدرهم وأيام التسليم وحالة الإقرار وتاريخ الصلاحية. تحقّق بنفسك من المكوّن والكمية والإقرار.')}</small>
      ${submit(t('Check this response','تحقق من الرد'))}
    </form>`
}
export function inspectScreen(key,s) {
  if(key==='reply') return [t('Review a supplier reply','مراجعة رد مورد'),reply(s.c)]
  if(key==='edit') return [t('Edit a copy','تعديل نسخة'),edit(s),true]
  return [t('Check a shipment','فحص شحنة'),upload(s)]
}
export function editPayload(form,s) {
  const data=Object.fromEntries(new FormData(form))
  if(form.id==='json-edit') {
    let json
    try {json=JSON.parse(data.source)} catch {throw new Error(t('Review the JSON syntax.','تحقق من صيغة JSON.'))}
    if(!json || !Array.isArray(json.bom_lines)) throw new Error(t('Include a shipment with bom_lines.','أدخل شحنة مع قائمة bom_lines.'))
    return {...json,scenario_kind:'submitted'}
  }
  const x=structuredClone((s.c||s.run).shipment)
  x.scenario_kind='submitted'
  const newMarket=x.destination_corridor!==data.corridor
  x.destination_corridor=data.corridor
  x.expected_import_date=data.expected_import_date||null
  x.import_country=data.corridor==='UAE-EAEU'?data.import_country||null:null
  x.parts_heading=data.parts_heading||null
  if(x.process_record||(s.c||s.run).verdict?.evidence?.national?.process_check){
    x.process_record=newMarket?null:productionRecord(data,(s.c||s.run).verdict)
  }
  x.confirmed_final_manufacture_uae=!!data.confirmed_final_manufacture_uae
  for(const field of ['product_name','product_hs_code','manufacturing_operation']) x[field]=data[field].trim()
  for(const field of ['fob_value_aed','ex_works_value_aed','customs_value_aed','assumed_surcharge_pct','direct_labor_aed','direct_overhead_aed']) x[field]=data[field]===''?null:Number(data[field])
  x.expected_shipment_date=data.expected_shipment_date||null
  x.assessment_date=null
  x.post_delivery_days=Number(data.post_delivery_days)
  x.bom_lines.forEach((line,i)=>{
    const country=data[i+'-origin'].trim().toUpperCase()||null
    const price=Number(data[i+'-value'])
    const hs=data[i+'-hs'].trim()
    const checked=!!data[i+'-verified']
    if(newMarket)for(const sub of line.sub_bom||[]){sub.origin_verified=false;sub.swappable=false}
    if (country!==line.origin_country || hs!==line.hs_code || checked!==line.origin_verified || price!==line.cost_aed ||
        !!data[i+'-switch']!==line.swappable ||
        (data[i+'-expiry']||null)!==line.declaration_expiry_date) {
      if (price!==line.cost_aed) {line.cost_foreign=null; line.currency='AED'}
      if (country!==line.origin_country) line.supplier_name=''
      line.source_reference='User change · independent evidence required'
    }
    Object.assign(line,{origin_country:country,hs_code:hs,cost_aed:price,swappable:!!data[i+'-switch'],
      origin_verified:!!country&&checked,declaration_expiry_date:data[i+'-expiry']||null})
  })
  return x
}
export function uploadPayload(data) {
  if (data.get('file').size>4194304) throw new Error(t('Choose a file under 4 MB.','اختر ملفاً أقل من 4 ميغابايت.'))
  for(const k of ['fob_value_aed','product_name','product_hs_code']) if (!data.get(k)) data.delete(k)
  return data
}
