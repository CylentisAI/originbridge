// Project only authorised server fields. All data goes through the escaping template tag.
import {materialCheck} from './material-check.js'
import {ruleText} from './rule-text.js'
import {basisTitle} from './destinations.js'
import {h, t, rtl, ic, date, num, aed, threshold, pct, sourceLink} from './ui.js'

export const local = text => Array.isArray(text) ? text[rtl() ? 1 : 0] : text
export const role = id => local({
  chamber: ['Invoice & application', 'الفاتورة والطلب'],
  origin: ['Origin evidence', 'إثبات المنشأ'],
  calculation: ['Calculation review', 'مراجعة الحساب'],
}[id]) || id
export const roles = ['chamber','origin','calculation']
export const access = (id,current=false) => local({
  chamber: ['Exporter, goods, invoice and transport checks, licence and membership references.',
    'المصدّر والسلع وفحوص الفاتورة والنقل ومراجع الترخيص والعضوية.'],
  origin: current?['Invoice, packing and transport checks, names, countries and origin checks for all inputs, reported expiry dates, returned references and the origin rule. Material costs stay private.',
    'فحوص الفاتورة والتعبئة والنقل، وأسماء جميع المدخلات وبلدانها وفحوص منشئها وتواريخ الانتهاء المبلّغ عنها والمراجع المعادة وقاعدة المنشأ. تبقى تكاليف المواد خاصة.']:
    ['Invoice, packing and transport checks, selected input, declaration history and origin rule. Prices stay private.',
    'فحوص الفاتورة والتعبئة والنقل والمدخل المختار وسجل الإقرارات وقاعدة المنشأ. تبقى الأسعار خاصة.'],
  calculation: ['Origin evidence, all material costs including verified splits, document checks, duty assumptions and non-binding recalculation.',
    'إثبات المنشأ وجميع تكاليف المواد بما فيها توزيع الدفعات المطابق للسجل، وفحوص المستندات وافتراضات الرسوم وإعادة الحساب غير الملزمة.'],
}[id])
export const decision = key => local({
  request_evidence:['Evidence requested','طلب إثبات'], dispute:['Disputed','اعتراض'],
  satisfied:['No further question','لا استفسار إضافي']
}[key])
export const stage = key => local({
  requested:['Awaiting exporter','بانتظار المصدّر'],pending:['Awaiting evidence','بانتظار الإثبات'],
  received:['Check originals','افحص الأصول'],incomplete:['More detail needed','يلزم تفصيل إضافي'],
  conflict:['Evidence conflicts','أدلة متعارضة'], ready:['Ready for signature','جاهز للتوقيع'],
  returned:['Revision signed','وُقّع التعديل'],follow_up:['Earlier finding still open','ملاحظة سابقة لا تزال معلّقة'],
  resolved:['No further question on the revision','لا استفسار إضافي عن النسخة المعدّلة'],
  satisfied:['Recorded','سُجّل'],hold:['On hold','معلّق']
}[key]) || key
export const kind = key => local({
  lot:['Lot','الدفعة'],valid_to:['Declaration valid through','الإقرار ساري حتى'],selected_lot:['Selected lot','الدفعة المختارة'],
  commercial_invoice:['Commercial invoice','الفاتورة التجارية'],packing_list:['Packing list','قائمة التعبئة'],
  bill_of_lading:['Bill of lading','بوليصة الشحن'],letter_of_credit:['Letter of credit','خطاب الاعتماد'],
  supplier_declaration:['Supplier declaration','إقرار المورد'],commercial_offer:['Offer','عرض'],
  declaration:['Supplier declaration','إقرار المورد'], production:['Production record','سجل الإنتاج'],
  sample_pdf:['Practice PDF','ملف محاكاة'],supplier_pdf:['Submitted PDF','ملف مرفق'],
  supplier_message:['Submitted message','رسالة مرفقة'],submitted_field:['Submitted field','حقل مدخل'],
  negotiated:['Negotiated offer','عرض متفاوض عليه'],
  needed:['Missing','ناقص'],match:['Matches','متطابق'],check:['Check','تحقق'],provided:['Supplied','متوفر'],
  review:['Review','مراجعة'],available:['Recorded','مُسجّل'],source:['Source','المصدر'],
  manual:['Manual','يدوي'], fields:['Reported fields','حقول مبلّغ عنها'],draft:['Draft','مسودة'],
  quote:['Quote','عرض السعر'],originating:['Originating input','مدخل ذو منشأ'],
  non_originating:['Non-originating','غير منشئ'],unknown:['Origin unresolved','المنشأ غير محدد'],
  indirect:['Indirect material','مادة غير مباشرة'],transport:['Transport packing','تغليف نقل'],
  retail:['Retail packaging','تغليف التجزئة'],
  selected:['Selected','مختار'],expired:['Expired','منتهي الصلاحية'],superseded:['Replaced','استُبدل'],
  rejected:['Declined','مرفوض'],evidence:['Evidence','إثبات'],explain:['Question','سؤال'],
  calculation:['Calculation','حساب'],verify:['Verification','تحقّق'],changes:['Comparison','مقارنة'],
  counterfactual:['Test','اختبار'],determine:['Finding','ملاحظة'],summary:['Access check','فحص الوصول'],
  grant:['Access created','مُنح الوصول'],shared:['Edition shared','مشاركة نسخة'],revoked:['Revoked','إلغاء'],
  determination:['Finding recorded','تسجيل ملاحظة'],opened:['Revision opened','فُتح تعديل'],
  routed:['Supplier access updated','تحديث وصول المورد'],handset_closed:['Supplier access closed','إغلاق وصول المورد'],
  reviewed:['Evidence checked','فُحص الإثبات'],signed:['Revision signed','توقيع النسخة'],held:['Held','تعليق'],
  reported:['Reported','حسب الإفادة'],resolved:['Reviewer follow-up','متابعة المراجع'],
  QUALIFIES:['Passes the screen','يجتاز الفحص'], DOES_NOT_QUALIFY:['Fails the screen','لا يجتاز الفحص'],
  HOLD_CLASSIFICATION:['Classification on hold','التصنيف معلّق'],HOLD_EVIDENCE:['Evidence on hold','الإثبات معلّق'],
  HOLD_MISSING_ORIGIN_FACTS:['Origin on hold','المنشأ معلّق'],HOLD_MISSING_INPUTS:['Missing inputs','مدخلات ناقصة'],
  FIELDS_CONSISTENT:['Checked fields agree','الحقول المفحوصة متوافقة'],
  HOLD_DISCREPANCIES_FOUND:['Discrepancies','تعارضات'],
  doc_value_aed:['Invoice value (AED)','قيمة الفاتورة بالدرهم'],doc_hs_code:['HS code','رمز التعرفة'],
  doc_net_weight_kg:['Net weight (kg)','الوزن الصافي بالكيلوغرام'],doc_incoterm:['Trade term','شرط التجارة'],
  doc_issue_date:['Issue date','تاريخ الإصدار'],doc_expiry_date:['Expiry','الصلاحية'],
  doc_issuer_country:['Issuing country','بلد الإصدار'],doc_origin_country:['Origin','المنشأ'],
  declaration_expiry_date:['Declaration expiry','انتهاء الإقرار'],source_reference:['Source reference','مرجع المصدر'],
  fob_value_aed:['FOB (AED)','فوب بالدرهم'],ex_works_value_aed:['Ex-works (AED)','سعر المصنع بالدرهم'],
  customs_value_aed:['Customs value (AED)','القيمة الجمركية بالدرهم'],cost_aed:['Input cost (AED)','تكلفة المدخل بالدرهم'],
  hs_code:['Material HS','تعرفة المادة'],product_hs_code:['Product HS','تعرفة المنتج'],origin_verified:['Origin check','فحص المنشأ'],
  reference:['Reference','المرجع'],page:['Page','الصفحة'],sha256:['Source hash','بصمة المصدر'],
  receipt_sha256:['Evidence hash','بصمة الدليل'],received_at:['Received','تاريخ الاستلام'],
  excerpt:['Quoted text','النص المقتبس'],basis:['Evidence basis','أساس الإثبات'],bom_sha256:['Materials hash','بصمة قائمة المواد'],
  answer:['Reply','الرد'],before:['Previous','السابق'],previous_page:['Previous page','الصفحة السابقة'],
  previous_ref:['Previous reference','المرجع السابق'],value:['Value','القيمة'],status:['Status','الحالة'],
  USER_ATTESTED:['Exporter checked','راجعه المصدّر'],SIMULATED:['Simulated','محاكاة'],
  current_materials:['Existing bill of materials','قائمة المواد الحالية'],materials:['Materials','المواد'],
  checked_on:['Checked on','تاريخ المراجعة'],disregarded:['Disregarded under the rule','مستبعد بموجب القاعدة'],
  legal_treatment:['Rule applied','القاعدة المطبّقة'],
  lines:['Inputs','المدخلات'],material:['Input','المدخل'],shipment:['Shipment','الشحنة'],
  document:['Document','مستند'],support:['Supporting source','مستند داعم'],rule:['Rule','القاعدة'],
  origin:['Origin','المنشأ'],schedule:['Schedule','الجدول'],costs:['Costs','التكاليف'],
  economics:['Duty','الرسوم'],manufacture:['Production','الإنتاج'],
  duty_payer:['Duty payer','مَن يتحمّل الرسم'],incoterm:['Delivery term','شرط التسليم'],
  psr_rule_code:['Product rule','قاعدة المنتج'],invoice_basis:['FOB reconciliation','مطابقة قيمة فوب'],
  gross_duty_difference_aed:['Gross duty difference','إجمالي فرق الرسوم'],
  lower_duty_aed:['Lower duty used','الرسم الأدنى المعتمد'],lower_duty_rule:['Lower rate provision','حكم الرسم الأدنى'],
  published_spread_aed:['Ordinary less published duty','الرسم العادي ناقص الرسم المنشور'],
  conditional_duty_difference_aed:['Conditional duty difference','فرق الرسوم المشروط'],
  conditional_buyer_saving_aed:['Conditional buyer saving','وفر المشتري المشروط'],
  conditional_seller_saving_aed:['Conditional seller saving','وفر البائع المشروط'],
}[key]) || String(key ?? '—').replaceAll('_',' ')

export const format = value => {
  if (value == null || value === '') return t('Unavailable','غير متاح')
  if (typeof value === 'boolean') return value?t('Yes','نعم'):t('No','لا')
  if (typeof value === 'number') return h`<bdi>${num(value,4)}</bdi>`
  if (Array.isArray(value)) return value.length ? h`<ul>${value.map(v=>h`<li>${format(v)}</li>`)}</ul>` : '—'
  if (typeof value === 'object') return info(Object.entries(value).map(([k,v])=>[kind(k),format(v)]))
  return h`<bdi dir="auto">${value}</bdi>`
}
export const info = pairs => h`<dl class="rv-info">${pairs.map(([name,value])=>h`<div><dt>${name}</dt><dd>${value??'—'}</dd></div>`)}</dl>`
export const tag = (label,tone='') => h`<span class="rv-tag ${tone}">${label}</span>`
export const yes = v => v == null ? '—' : v ? t('Pass','مستوفى') : t('Fail','غير مستوفى')
export const vlabel = n => h`<bdi dir="ltr">v${n}</bdi>`
export const fixed = n => h`<bdi dir="ltr">${n}</bdi>`
export const rate = row => row ? fixed(threshold(row.best_rvc_pct,row.best_rvc_required_pct)) : '—'
export const recordTime = sec => date(new Date(sec*1000).toISOString(),true)
export const cite = (ref,page,reported=false) => {
  if(page&&String(ref||'').endsWith(' · page '+page))ref=ref.slice(0,-(' · page '+page).length)
  return h`<bdi>${ref||t('No reference','لا يوجد مرجع')}</bdi> · ${page?
    h`${t('p.','ص.')} ${page} ${reported?t('(reported)','(بحسب الإفادة)'):''}`:t('Page unknown','الصفحة غير معلومة')}`
}
export const complete = (label,body,open=false) => h`<details class="rv-fold" ${open && h`open`}><summary>${label}</summary><div class="rv-content">${body}</div></details>`
export const links = references => h`<ul class="rv-links">${references.map(([label,url])=>h`<li>${sourceLink(url,label)}</li>`)}</ul>`

export function institutions(row){
  const roleRow = (name,body,sources=[]) => h`<div><strong>${local(name)}</strong>
    <p>${local(body)}</p>${sources.length>0&&links(sources)}</div>`
  return h`<div class="rv-institutions">
    <div class="rv-muted">${t('UAE exports','صادرات الإمارات')} · ${fixed(row.corridor)} · ${t('Sources checked','مراجعة المصادر')} ${date(row.checked)}</div>
    <p>${local(row.limits)}</p>
    ${roleRow(t('UAE authority named by the agreement','السلطة الإماراتية الواردة في الاتفاقية'),row.uae_authority)}
    ${roleRow(t('Proof route','مسار الإثبات'),row.proof)}
    ${roleRow(t('Import clearance and preference','التخليص عند الاستيراد والمعاملة التفضيلية'),row.destination_customs)}
    ${roleRow(t('Destination origin counterpart','الجهة النظيرة للمنشأ في الوجهة'),row.destination_competent,row.references)}
    ${row.common.map(args=>roleRow(...args))}
  </div>`
}

export function authorityNotes(rows,active) {
  return h`<label>${t('Agreement and destination','الاتفاقية والوجهة')}
      <select data-rv-route>${rows.map(r=>h`<option value="${r.corridor}" ${active===r.corridor&&h`selected`}>${r.corridor} · ${r.destination}</option>`)}</select>
    </label><div data-rv-authorities>${institutions(rows.find(r=>r.corridor===active)||rows[0])}</div>`
}

export function attachAuthorities(root,rows){
  const picker=root.querySelector('[data-rv-route]')
  if(picker)picker.onchange=()=>{root.querySelector('[data-rv-authorities]').innerHTML=institutions(rows.find(r=>r.corridor===picker.value))}
}

export function save(name, data){
  const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(blob)
  a.download=name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
}

export function checkName(check,docs=[]){
  const source=docs.find(d=>d.id===check.source)
  return h`<strong>${local(check.title)}</strong>${source&&h`<div class="rv-muted">${cite(source.reference,check.page)}</div>`}`
}

export function fields(checks,docs){
  return h`<div class="rv-register">${checks.map(row=>h`<div>
    <div>${checkName(row,docs)}<div class="rv-muted">${local(row.hint)}</div></div>
    <div>${tag(kind(row.status),row.status==='needed'?'wait':'')}
    ${row.value!=null&&h`<p>${format(row.value)}</p>`}
    ${row.expected!=null&&h`<div class="rv-muted">${t('Expected','المتوقع')} · ${format(row.expected)}</div>`}
    ${row.answer&&h`<p>${t('Answer','الرد')} · ${cite(row.answer.reference,row.answer.page)}</p>`}
    </div></div>`)}</div>`
}



export function documents(rows) {
  return h`<div class="rv-docs">${rows.map(d=>{
    const id=d.doc_id || d.reference
    const title=kind(d.doc_type||d.kind)
    const source=d.source_page||d.page
    return complete(h`${ic('file',16)} ${title} · <bdi>${id}</bdi>`,h`
      <p class="rv-muted">${kind(d.evidence_status||d.basis)} · ${cite(id,source)}</p>
      ${d.fields?.length>0?info(d.fields.map(r=>[kind(r.field),h`${format(r.value)}
        ${r.page&&h` · ${t('p.','ص.')} ${r.page}`}`])):
        h`<p>${t('No other extracted fields shared. Inspect the checklist and originals.','لا توجد حقول مستخرجة إضافية مشتركة. راجع قائمة الفحص والأصول.')}</p>`}
      ${d.checked?.length>0&&h`<ul>${d.checked.map(r=>h`<li>${r.field} · ${yes(r.passed)}</li>`)}</ul>`}
      ${d.location&&h`<code dir="ltr">${d.location}</code>`}`)
  })}</div>`
}

export function provisions(rows=[]) {
  return h`${rows.map(p=>h`<div class="rv-law">${sourceLink(p.url,p.reference)}
    <p>${t(p.en,p.ar)}</p></div>`)}`
}

const lotCitation=lot=>lot.reference?cite(lot.reference,lot.page,lot.page_basis==='reported'):t('Exporter check only','فحص المصدّر فقط')
function selectedLots(lots,day,selected){
  if(!lots)return ''
  if(!lots.length)return h`<p class="rv-alert">${t('The shared evidence does not establish a separate amount and declaration for each lot.',
    'لا تثبت الأدلة المشتركة توزيع القيم والإقرارات على الدفعات.')}</p>`
  return h`<div class="rv-lots">
    <strong>${t('Lots in this edition','الدفعات في هذه النسخة')}</strong>
    <p class="rv-muted">${t('Ask about a numbered lot to check its declaration. The signed line total stays unchanged.',
      'اذكر رقم الدفعة للسؤال عن إقرارها. يبقى إجمالي البند الموقّع دون تغيير.')}</p>
    ${lots.map(lot=>h`<div data-review-lot="${lot.number}">
      <div class="rv-row"><strong>${t('Lot','الدفعة')} ${lot.number}</strong>
        ${lot.number===selected&&tag(t('In this answer','في هذه الإجابة'))}
        ${lot.cost_aed!=null&&h`<strong>${aed(lot.cost_aed)}</strong>`}</div>
      <p>${lotCitation(lot)}
        · ${t('Valid through','ساري حتى')} ${date(lot.valid_to)}
        ${lot.valid_to&&day&&lot.valid_to<day&&tag(t('Expired','منتهي الصلاحية'),'wait')}</p>
      ${complete(t('Source location','موضع المصدر'),h`<code dir="ltr">${lot.location}</code>
        ${lot.sha256&&h`<p>SHA-256 <code dir="ltr">${lot.sha256}</code></p>`}`)}
    </div>`)}</div>`
}

export function material(row,day,selected){
  const ev=row.evidence
  const short=h`<strong>${kind(row.treatment)}</strong> · ${fixed(row.origin_country||'—')} ${row.hs_code&&h`· ${fixed('HS '+row.hs_code)}`}`
  const warning=ev.valid_to&&day&&ev.valid_to<day
  return h`<div class="rv-material">
    <div class="rv-row"><h3>${fixed(row.line_id)} · <bdi>${row.description}</bdi></h3>${row.cost_aed!=null&&h`<strong>${aed(row.cost_aed)}</strong>`}</div>
    <p>${short} ${row.packaging_role&&row.packaging_role!=='none'&&h`· ${kind(row.packaging_role)}`}</p>
    <div class="rv-citation">
      <div class="rv-row"><strong>${ic('file',17)} ${kind(ev.source)}</strong>
        ${tag(warning?t('Expired','منتهي الصلاحية'):ev.basis?kind(ev.basis):t('Reported','بحسب الإفادة'),warning?'wait':'quiet')}</div>
      ${ev.excerpt&&h`<blockquote dir="auto">“${ev.excerpt}”</blockquote>`}
      ${ev.source==='current_materials'?h`<p>${t('Checked by the exporter','راجعه المصدّر')} · ${date(ev.checked_on)}</p>
        <p>${ev.reference?h`${t('Bill reference','مرجع قائمة المواد')} · ${cite(ev.reference,ev.page,true)}`:
          t('No bill reference or page was shared.','لم يُشارَك مرجع قائمة المواد أو رقم الصفحة.')}</p>`:
        !ev.lots&&h`<p>${cite(ev.reference||(ev.number?t('Offer ','عرض ')+ev.number:null),ev.page,ev.page_basis==='reported')}</p>`}
      <div class="rv-muted">${ev.lots?.length?t('Earliest expiry','أقرب تاريخ انتهاء'):t('Valid through','ساري حتى')} ${date(ev.valid_to)}
        ${ev.received_at&&h` · ${t('Received','وارد')} ${date(ev.received_at,true)}`}</div>
      ${selectedLots(ev.lots,day,selected)}
      ${!ev.lots?.length&&ev.replacement?.length>0&&h`<div class="rv-lots">
        <strong>${t('Replacement declarations','إقرارات بديلة')}</strong>
        ${ev.replacement.map(lot=>h`<p>${cite(lot.reference,lot.page,lot.page_basis==='reported')} · ${date(lot.valid_until)}
          <br><code dir="ltr">${lot.sha256}</code></p>`)}
      </div>`}
      ${complete(t('Source location and hash','موضع المصدر وبصمته'),h`<code dir="ltr">${ev.location}</code>
        ${ev.sha256&&h`<p>SHA-256 <code dir="ltr">${ev.sha256}</code></p>`}
        ${ev.prior_quote_sha256&&h`<p>${t('Quote hash','بصمة العرض')} <code dir="ltr">${ev.prior_quote_sha256}</code></p>`}`)}
      <p class="rv-muted">${ev.source==='current_materials'?
        t('This records an exporter check of the bill. Confirm the original evidence for this input separately.',
          'يسجّل ذلك فحص المصدّر لقائمة المواد. تحقّق بشكل مستقل من الدليل الأصلي لهذا المدخل.'):
        t('Issuer and original signature unverified. Check the original for this lot.',
                             'لم يُتحقق من جهة الإصدار أو توقيعها. افحص الأصل الخاص بهذه الكمية.')}</p>
    </div>
    ${row.provisions?.length>0&&complete(t('Rules for this input','قواعد هذا المدخل'),provisions(row.provisions))}
  </div>`
}

export function offers(list){
  return h`<div class="rv-timeline">${list.map(o=>h`<div>
    <div class="rv-row"><strong>${t('Offer','العرض')} ${o.number} · ${kind(o.source)}</strong>
      ${tag(kind(o.status),o.status==='expired'?'wait':'')}</div>
    <p>${t('Valid through','ساري حتى')} ${date(o.valid_to)}
      ${o.same_terms&&h` · ${t('Same commercial terms as selected offer','نفس الشروط التجارية للعرض المختار')}`}</p>
    ${o.citation&&h`<p><bdi>“${o.citation.excerpt}”</bdi> · ${t('p.','ص.')} ${o.citation.page}</p>`}
    ${o.replacement?.length>0&&o.replacement.map(lot=>h`<p>${cite(lot.reference,lot.page,lot.page_basis==='reported')}</p>`)}
    <small>${t('Quote','العرض')} SHA-256</small> <code dir="ltr">${o.sha256}</code>
  </div>`)}</div>`
}

export function rulePanel(rule) {
  const ev=rule.evidence
  return h`<div class="rv-law">
    <strong>${rule.treaty_name} · <bdi>${ruleText(rule.psr_rule_code)}</bdi></strong>
    <p><bdi>${rule.treaty_citation}</bdi></p>
    <p>${t('Tariff screen','فحص التعرفة')} · <bdi>${rule.tariff_staging_label||rule.tariff_treatment||'—'}</bdi></p>
    ${ev.schedule&&info([
      [t('Schedule line','بند الجدول'),fixed(ev.schedule.code)],
      [t('Comparison / preference','المقارنة / التفضيل'),fixed(pct(ev.schedule.comparison_pct)+' / '+pct(ev.schedule.preference_pct))],
      [t('As of','في تاريخ'),date(ev.as_of)],
      [t('Snapshot','نسخة البيانات'),fixed(ev.version)],
    ])}
    ${ev.sources&&links(ev.sources.map(r=>[r.label,r.url]))}
    ${complete(t('Rule and tariff fingerprints','بصمات القاعدة والتعرفة'),h`
      <p>${t('Retrieved','تاريخ الاستخراج')} ${date(ev.retrieved)}</p>
      <p>${t('Rule','القاعدة')} <code dir="ltr">${rule.rulebook_sha256}</code></p>
      <p>${t('Schedule','الجدول')} <code dir="ltr">${ev.payload_sha256||'—'}</code></p>
      ${ev.national&&format(ev.national)}`)}
    <p class="rv-muted">${t('A schedule screen is conditional. Confirm the precise line, date and applicable notice before relying on a rate.',
                            'فحص الجدول مشروط. تأكد من البند الدقيق والتاريخ والإشعار الساري قبل الاعتماد على النسبة.')}</p>
  </div>`
}

export function method(row){
  if(!row)return '—'
  const name=rtl()?({'FOB Build-Down':'فوب بالخصم','FOB Build-Up':'فوب بالجمع',
      'Ex-Works Build-Down':'سعر المصنع بالخصم','Ex-Works Build-Up':'سعر المصنع بالجمع'})[row]||row:row
  return h`<bdi>${name}</bdi>`
}

export const dutyPayer=key=>key==='buyer'?t('Buyer','المشتري'):key==='seller'?t('Seller','البائع'):
  t('Unconfirmed','غير محسوم')
const dutyLabel=today=>today==='historical'?t('Historical duty difference','فرق الرسوم التاريخي'):
  t('Conditional duty difference','فرق الرسوم المشروط')

export function calcPanel(s) {
  const m=s.rvc, d=s.documents, econ=s.economics
  return h`<div class="rv-result"><div class="rv-row">
      <strong>${kind(s.verdict)}</strong>
      ${tag(s.mode==='signed'?t('Signed result','نتيجة موقعة'):t('Hypothetical','افتراضي'),s.mode==='signed'?'':'wait')}</div>
    ${info([
      [t('Value content','نسبة القيمة'),h`${rate(m)} · ${method(m?.best_rvc_method)}`],
      [t('Threshold','الحد الأدنى'),fixed(pct(m?.best_rvc_required_pct))],
      [t('Origin test','اختبار المنشأ'),s.shift?h`${fixed(s.shift.ctc_required)} · ${yes(s.shift.ctc_passed)}`:'—'],
      [t('Document checks','فحوص المستندات'),h`${d.checks_passed}/${d.checks_total} · ${kind(d.overall_status)}`],
      [t('Duty comparison','أساس مقارنة الرسوم'),basisTitle(econ.comparison_basis)],
      [t('Duty payer at unchanged prices','مَن يتحمّل الرسم عند ثبات الأسعار'),h`${dutyPayer(econ.duty_payer)}
        ${econ.incoterm&&h` · ${fixed(econ.incoterm)}`}`],
      [dutyLabel(econ.comparison_basis),aed(econ.conditional_duty_difference_aed)],
    ])}
    ${d.invoice_basis&&h`<div class="rv-citation" data-invoice-basis>
      <strong>${t('Invoice reconciled to FOB by the exporter','طابق المصدّر قيمة الفاتورة مع قيمة فوب')}</strong>
      <p>${t('This receipt covers the exporter’s check for this edition. Its reference and adjustments stay private. Customs value is a separate assumption.',
        'يوثّق الإيصال فحص المصدّر لهذا الإصدار فقط. تظلّ المراجع والتعديلات خاصة. القيمة الجمركية افتراض مستقل.')}</p>
      <code dir="ltr">${d.invoice_basis.receipt_sha256}</code>
    </div>`}
    ${s.unresolved?.length>0&&h`<ul class="rv-alert">${s.unresolved.map(msg=>h`<li dir="auto">${msg}</li>`)}</ul>`}
    ${s.shift?.ctc_failed_lines?.length>0&&h`<p class="rv-alert">${t('Classification conflicts','تعارض التصنيف')} · ${s.shift.ctc_failed_lines.join(', ')}</p>`}
    ${s.methods.length>0&&complete(t('Show working','عرض الحساب'),h`<div class="rv-math">${s.methods.map(r=>h`<div>
      <strong>${method(r.method)}</strong> · ${yes(r.passed)} · ${fixed(pct(r.required_pct))}
      <p dir="ltr">${r.explanation}</p><small dir="auto">${r.citation}</small>
    </div>`)}</div>`)}
    ${complete(t('Inputs and assumptions','المدخلات والافتراضات'),h`
      ${info([
        ['FOB',aed(s.costs.fob_value_aed)],['EXW',aed(s.costs.ex_works_value_aed)],
        [t('Originating materials','مواد ذات منشأ'),aed(s.costs.originating_materials_aed)],
        [t('Non-originating materials','مواد غير منشئة'),aed(s.costs.non_originating_materials_aed)],
        [t('Unverified materials','مواد غير موثقة'),aed(s.costs.unverified_materials_aed)],
        [t('Direct labour','العمالة المباشرة'),aed(s.costs.direct_labor_aed)],
        [t('Direct overhead','التكاليف المباشرة'),aed(s.costs.direct_overhead_aed)],
        [t('Customs basis','أساس القيمة الجمركية'),aed(econ.basis_aed)],
        [t('Assumed surcharge','الرسم الإضافي المفترض'),fixed(pct(econ.assumed_surcharge_pct))],
        [t('Comparison duty','رسوم المقارنة'),aed(econ.comparison_aed)],
        [t('Preferential duty','الرسوم التفضيلية'),aed(econ.preference_aed)],
        [t('Production','الإنتاج'),kind(s.manufacture?.manufacturing_operation)],
        [t('Final UAE production confirmed','تأكيد الإنتاج النهائي في الإمارات'),format(s.manufacture?.confirmed_final_manufacture_uae)],
      ])}
      <p class="rv-muted">${t('This calculation assumes valuation and stated terms. No preference is guaranteed. Verify production records, originals and surcharge exemptions separately.',
         'يفترض الحساب القيمة والشروط المسجلة. المعاملة التفضيلية غير مضمونة. افحص سجلات الإنتاج والأصول وإعفاءات الرسم الإضافي.')}</p>
      <p><small>${t('Materials','المواد')} SHA-256</small> <code dir="ltr">${s.bom_sha256}</code></p>`)}
    ${d.mismatches?.length>0&&complete(t('Document conflicts','تعارض المستندات'),format(d.mismatches))}
  </div>`
}



export function comparison(result){
  const earlier=result.earlier,revised=result.revised
  // Only the server can pair lots from the same signed offer across editions.
  const pairs=result.lots?.length?result.lots:null
  const declaration=r=>r.source==='negotiated'&&!r.reference&&!r.page
    ?t('Check the evidence for this edition','راجع أدلة هذه النسخة')
    :cite(r.reference||kind(r.source),r.page,r.page_basis==='reported')
  const lot=entry=>h`<strong>${lotCitation(entry)}<br>${date(entry.valid_to)}</strong>`
  const show=(field,value)=>format(field==='psr_rule_code'?ruleText(value):value)
  const change=(key,fn)=>h`<div><span>${key}</span><strong>${fn(earlier)}</strong><strong>${fn(revised)}</strong></div>`
  return h`<div class="rv-comparison">
    <div class="rv-row"><strong>${vlabel(result.from.edition)} · ${vlabel(result.to.edition)}</strong>
      ${tag(t('Both copies verified','تم التحقق من النسختين'))}</div>
    <p class="rv-muted">${t('The later signed record names this predecessor. Differences cover shared fields only.',
      'يشير السجل الموقّع اللاحق إلى هذه النسخة السابقة. تشمل الفروق الحقول المشتركة فقط.')}</p>
    ${revised?.source==='current_materials'&&h`<div class="rv-diff rv-highlights">
      <div><strong>${kind(revised.source)}</strong><strong>${vlabel(result.from.edition)}</strong><strong>${vlabel(result.to.edition)}</strong></div>
      ${change(t('Inputs','المدخلات'),r=>r.material_count)}
      ${change(t('Checked by the exporter','راجعه المصدّر'),r=>date(r.checked_on))}
      ${change(t('Bill reference','مرجع قائمة المواد'),r=>r.reference?cite(r.reference,r.page,true):t('Withheld','غير مشترك'))}
      ${revised.verdict&&change(t('Origin','المنشأ'),r=>kind(r.verdict))}
      ${Object.hasOwn(revised,'saving_aed')&&change(t('Duty payer','مَن يتحمّل الرسم'),r=>dutyPayer(r.duty_payer))}
      ${Object.hasOwn(revised,'saving_aed')&&change(t('Duty comparison','أساس مقارنة الرسوم'),r=>basisTitle(r.comparison_basis))}
      ${Object.hasOwn(revised,'saving_aed')&&change(t('Conditional duty difference','فرق الرسوم المشروط'),r=>aed(r.saving_aed))}
    </div>`}
    ${revised?.line_id&&h`<div class="rv-diff rv-highlights">
      <div><strong>${fixed(revised.line_id)}</strong><strong>${vlabel(result.from.edition)}</strong><strong>${vlabel(result.to.edition)}</strong></div>
      ${pairs?pairs.map(pair=>h`<div data-compared-lot="${pair.number}">
        <span>${t('Lot','الدفعة')} ${pair.number} · ${t('Declaration and expiry','الإقرار وانتهاء الصلاحية')}</span>
        ${lot(pair.earlier)}${lot(pair.revised)}</div>`)
        :change(t('Declaration','الإقرار'),declaration)}
      ${change(pairs?t('Earliest expiry','أقرب تاريخ انتهاء'):t('Valid through','ساري حتى'),r=>date(r.expiry))}
      ${change(t('Value content','نسبة القيمة'),r=>fixed(pct(r.rvc_pct)))}
      ${revised.verdict&&change(t('Origin','المنشأ'),r=>kind(r.verdict))}
      ${Object.hasOwn(revised,'saving_aed')&&change(t('Duty payer','مَن يتحمّل الرسم'),r=>dutyPayer(r.duty_payer))}
      ${Object.hasOwn(revised,'saving_aed')&&change(t('Duty comparison','أساس مقارنة الرسوم'),r=>basisTitle(r.comparison_basis))}
      ${Object.hasOwn(revised,'saving_aed')&&change(t('Conditional duty difference','فرق الرسوم المشروط'),r=>aed(r.saving_aed))}
    </div>`}
    ${result.changes.length?complete(t('All changed fields','جميع الحقول المتغيّرة')+' · '+result.changes.length,h`<div class="rv-diff">
      <div aria-hidden="true"><strong>${t('Field','الحقل')}</strong><strong>${t('Earlier','السابق')}</strong><strong>${t('Later','اللاحق')}</strong></div>
      ${result.changes.map(r=>h`<div><div><strong>${kind(r.field)}</strong>
        <div class="rv-muted">${kind(r.section)} ${r.reference!=null&&h` · <bdi>${r.reference}</bdi>`}</div></div>
        <div><small>${vlabel(result.from.edition)}</small> ${show(r.field,r.before)}</div>
        <div><small>${vlabel(result.to.edition)}</small> ${show(r.field,r.after)}</div>
      </div>`)}</div>`,!revised?.line_id):h`<p>${t('No shared field changed.','لم يتغير أي حقل مشترك.')}</p>`}
    ${complete(t('Signed copy hashes','بصمات النسختين الموقعتين'),[result.from,result.to].map(v=>h`
      <p>${vlabel(v.edition)} · ${date(v.issued_at,true)}</p><code dir="ltr">${v.copy_sha256}</code>`))}
    </div>`
}

export function synopsis(c) {
  if(!c)return ''
  const m=c.rvc
  return h`<div class="rv-summary">
    <div><small>${t('Value content','نسبة القيمة')}</small><strong>${rate(m)}</strong>
      <span>${method(m?.best_rvc_method)} · ${fixed(pct(m?.best_rvc_required_pct))}</span></div>
    <div><small>${t('Tariff shift','تغيّر البند')}</small><strong>${c.shift?yes(c.shift.ctc_passed):'—'}</strong>
      <span>${fixed(c.shift?.ctc_required||'—')}</span></div>
    <div><small>${dutyLabel(c.economics.comparison_basis)}</small>
      <strong>${aed(c.economics.conditional_duty_difference_aed)}</strong>
      <span>${t('Per shipment','لكل شحنة')} · ${basisTitle(c.economics.comparison_basis)}</span>
      <span>${t('Duty payer','مَن يتحمّل الرسم')} · ${dutyPayer(c.economics.duty_payer)}</span></div>
  </div>${materialCheck(c)}`
}

const assumption = key => local({
  other_lots_unchanged:['All other lots and the signed record are unchanged','بقية الدفعات والسجل الموقّع دون تغيير'],
  counted_as_unverified:['Counted conservatively as unverified','احتُسب بحذر كغير موثّق'],
  non_party_unverified:['Assumed non-originating input. A new country needs its own evidence.','مدخل غير منشئ افتراضياً. يتطلب بلد المنشأ الجديد دليلاً منفصلاً.'],
  origin_unchanged:['Origin claim unchanged','لم يتغير ادعاء المنشأ'],
  price_and_valuation_unchanged:['Sale price and valuation unchanged','لم يتغير سعر البيع أو التقييم'],
  invoice_fob_only:['Only the FOB estimate uses the invoice','تؤثر الفاتورة على تقدير فوب فقط'],
  invoice_basis_unconfirmed:['The signed FOB reconciliation does not apply to this scenario. Check the invoice again.',
    'لا تنطبق مطابقة قيمة فوب الموقّعة على هذه الفرضية. راجع الفاتورة من جديد.'],
  fob_unchanged:['FOB unchanged','فوب دون تغيير'],
  customs_value_unchanged:['Customs value unchanged','القيمة الجمركية لم تتغير'],
  rulebook_changed:['Rule snapshot changed','تغيرت نسخة القواعد'],
  schedule_changed:['Tariff snapshot changed','تغيرت نسخة التعرفة'],
  same_input:['The input already matches','المدخل مطابق بالفعل'],
}[key]) || key

export function trialPanel(r){
  const a=r.before,b=r.after
  const row=(label,from,to)=>h`<div><span>${label}</span><strong>${from}</strong><strong>${to}</strong></div>`
  return h`<div class="rv-trial">
    <div class="rv-row">${tag(t('Hypothetical only','اختبار افتراضي فقط'),'wait')}
      <strong>${vlabel(r.version)} ${r.change.line_id&&fixed(r.change.line_id)}</strong></div>
    ${r.lot&&h`<div class="rv-citation" data-trial-lot="${r.lot.number}">
      <div class="rv-row"><strong>${t('Lot','الدفعة')} ${r.lot.number} / ${r.lot.count}</strong>
        <strong>${aed(r.lot.cost_aed)}</strong></div>
      <p>${t('Signed line total','إجمالي البند الموقّع')} · ${aed(r.lot.line_cost_aed)}<br>
        ${t('Other lots unchanged','بقية الدفعات دون تغيير')} · ${aed(r.lot.unchanged_aed)}</p>
      ${r.lot.reference&&h`<p>${cite(r.lot.reference,r.lot.page,r.lot.page_basis==='reported')}</p>`}
      <p>${t('Origin formula in this test','معادلة المنشأ في هذا الاختبار')} · ${yes(b.math_passed)}</p>
      ${r.origin_evidence_held&&h`<p class="rv-alert">${t('Origin evidence on hold. The calculation alone cannot support release.',
        'إثبات المنشأ معلّق. لا يكفي الحساب وحده للإفراج.')}</p>`}
    </div>`}
    <div class="rv-diff">
      ${r.change.kind==='non_origin_country'&&row(t('Manufacturing country','بلد التصنيع'),r.old,r.new)}
      ${row(t('Test','الاختبار'),t('Signed','الموقّع'),t('Alternative','البديل'))}
      ${row(kind(r.field),format(r.old),format(r.new))}
      ${row(t('Assessment','التقييم'),kind(a.verdict),kind(b.verdict))}
      ${row(t('Value content','نسبة القيمة'),rate(a.rvc),rate(b.rvc))}
      ${row(t('Required','المطلوب'),fixed(pct(a.rvc?.best_rvc_required_pct)),fixed(pct(b.rvc?.best_rvc_required_pct)))}
      ${row(t('Shortfall','العجز'),aed(a.rvc?.rvc_shortfall_aed),aed(b.rvc?.rvc_shortfall_aed))}
      ${row(t('Tariff shift','تغيّر البند'),yes(a.shift?.ctc_passed),yes(b.shift?.ctc_passed))}
      ${row(t('Document fields','حقول المستندات'),kind(a.documents.overall_status),kind(b.documents.overall_status))}
      ${row(t('Duty payer','مَن يتحمّل الرسم'),dutyPayer(a.economics.duty_payer),dutyPayer(b.economics.duty_payer))}
      ${row(t('Duty comparison','أساس مقارنة الرسوم'),basisTitle(a.economics.comparison_basis),basisTitle(b.economics.comparison_basis))}
      ${row(t('Conditional duty difference','فرق الرسوم المشروط'),aed(a.economics.conditional_duty_difference_aed),aed(b.economics.conditional_duty_difference_aed))}
    </div>
    ${r.previous_conditional_exposure_aed!=null&&h`<p class="rv-alert">${t('Prior conditional benefit at risk','منفعة سابقة مشروطة معرضة للخطر')} ·
      ${aed(r.previous_conditional_exposure_aed)}. ${t('The revised saving is unsupported. No duty assessment has been made.',
          'الوفر المعدّل غير مدعوم. لم يُجرَ تقييم جمركي.')}</p>`}
    ${r.material_cost_delta_aed!=null&&h`<p>${t('Input cost change','تغيّر تكلفة المدخل')} · ${aed(r.material_cost_delta_aed)}</p>`}
    <p class="rv-muted">${r.assumptions.map(assumption).join(' · ')}</p>
    ${b.unresolved?.length>0&&h`<ul>${b.unresolved.map(s=>h`<li dir="auto">${s}</li>`)}</ul>`}
    ${complete(t('Recalculated origin and duties','حساب المنشأ والرسوم المعدّل'),calcPanel(b))}
    ${complete(t('Rule in this alternative','قاعدة هذا البديل'),rulePanel(b.rule))}
    </div>`
}

export function released(data){
  const copy=data.copy
  return h`<div class="rv-release">
    <div class="rv-row"><h3>${vlabel(copy.version)} · <bdi>${copy.product}</bdi></h3>${tag(role(data.role))}</div>
    <p>${copy.exporter} · ${fixed(copy.corridor)} · ${fixed('HS '+copy.hs)}</p>
    <p class="rv-muted">${t('Shipment','الشحنة')} ${date(copy.ship_by)} · ${t('Issued','الإصدار')} ${date(data.integrity.issued_at,true)}</p>
    ${data.calculation&&synopsis(data.calculation)}
    ${complete(t('Checks and reported values','الفحوص والقيم المبلّغ عنها'),fields(copy.checks,copy.documents))}
    ${complete(t('Documents','المستندات'),documents(data.documents||copy.documents))}
    ${data.materials&&complete(t('Material evidence','إثبات المواد'),data.materials.map(r=>material(r)))}
    ${copy.change&&complete(t('Offer history','سجل العروض'),offers(copy.change.offers))}
    ${data.rule&&complete(t('Treaty and tariff','الاتفاقية والتعرفة'),rulePanel(data.rule))}
    ${data.calculation&&complete(t('Calculation','الحساب'),calcPanel(data.calculation))}
    ${complete(t('Exact disclosed fields','الحقول المكشوفة بالكامل'),h`<pre dir="ltr">${JSON.stringify(data,null,2)}</pre>`)}
  </div>`
}
