import {h,t,button,tag,note,days,aed,vendor,details,ic} from './ui.js'

const names = () => ({
  commercial_invoice:t('Commercial invoice','الفاتورة التجارية'),
  bill_of_lading:t('Bill of lading','بوليصة الشحن'),
  packing_list:t('Packing list','قائمة التعبئة'),
  letter_of_credit:t('Letter of credit','الاعتماد المستندي')
})
const owners = () => ({
  Exporter:t('Exporter','المصدّر'),Warehouse:t('Warehouse','المستودع'),
  Carrier:t('Carrier','الناقل'),'Trade finance':t('Trade finance','التمويل التجاري')
})
const stages = () => ({
  fields:t('Entered fields','حقول مدخلة'),draft:t('Draft','مسودة'),issued:t('Reported issued','صادر حسب الإفادة'),
  missing:t('Missing','ناقص'),conflict:t('Conflict','تعارض'),incomplete:t('Incomplete','غير مكتمل')
})
const labels = () => ({
  doc_id:t('Document reference','مرجع المستند'),source_page:t('Source page','صفحة المصدر'),
  doc_consignee:t('Consignee','المرسل إليه'),doc_hs_code:t('HS code','رمز التصنيف'),
  doc_incoterm:t('Trade term','شرط التجارة'),doc_value_aed:t('Amount · AED','القيمة بالدرهم'),
  doc_issue_date:t('Issue date','تاريخ الإصدار'),doc_expiry_date:t('Valid through','تاريخ الانتهاء'),
  doc_net_weight_kg:t('Net weight · kg','الوزن الصافي · كغ'),doc_issuer_name:t('Exporter trade name','الاسم التجاري للمصدّر'),
  doc_origin_country:t('Origin on invoice · ISO 2','المنشأ في الفاتورة · حرفان'),
  consignee_name:t('Shipment consignee','المرسل إليه في الشحنة'),
  declared_origin_country:t('Declared origin · ISO 2','المنشأ المصرح به · حرفان'),
  declared_net_weight_kg:t('Declared net kg','الوزن المصرح به بالكيلوغرام')
})
const attributes = key => ({
  doc_issue_date:h`type="date"`,doc_expiry_date:h`type="date"`,doc_id:h`maxlength="120" required`,
  source_page:h`type="number" min="1" max="9999" step="1" inputmode="numeric"`,
  doc_net_weight_kg:h`type="number" min="0.001" step="any"`,doc_value_aed:h`type="number" min="0.01" step="any"`,
  declared_net_weight_kg:h`type="number" min="0.001" step="any"`,
  declared_origin_country:h`pattern="[a-zA-Z]{2}" maxlength="2" placeholder="AE"`,
  doc_origin_country:h`pattern="[a-zA-Z]{2}" maxlength="2" placeholder="AE"`,
  doc_hs_code:h`maxlength="20"`,doc_incoterm:h`maxlength="32"`
})[key] || h`maxlength="180"`
const editable = c => !c.has_pack && c.state!=='ESCALATED' && !c.early && !c.exercise

export const counts = d => h`<span class="doc-count"><b>${d.present}/${d.required} ${t('documents','مستندات')}</b>
  <span>${d.checks_total?t(`${d.checks_passed}/${d.checks_total} checks agree`,`${d.checks_passed}/${d.checks_total} فحصاً متطابقاً`)
    : t('No fields checked','لم تفحص حقول')}</span>
  ${d.drafts.length>0&&tag(t('Drafts','مسودات')+' · '+d.drafts.length,'warn')}</span>`

export function readiness(c) {
  const d=c.doc_audit
  if (c.has_pack || ['DOCUMENT_HOLD','AWAITING_DOCUMENTS','ESCALATED'].includes(c.state)) return ''
  if (d.release_ready && !c.correction) return ''
  return h`<div class="phase">
    <div>${counts(d)}
      <small>${c.correction ? t('Revised record','سجل منقح')+' · v'+c.version :
        t('Planning only. Finish the checklist before sealing.','للتخطيط فقط. أكمل القائمة قبل اعتماد السجل.')}</small>
    </div>${button('panel',t('Review documents','مراجعة المستندات'),'inline','docs','docs')}
  </div>`
}

export function checklist(c) {
  const d=c.doc_audit, docs=c.shipment.supporting_docs
  return h`<div class="doc-list">
    ${d.checklist.map(row=>{
      const positions=docs.map((x,i)=>x.doc_type===row.kind?i:null).filter(i=>i!==null)
      return h`<div class="doc-row">
        <div class="line-head"><b>${names()[row.kind]}</b>
          ${tag(stages()[row.status],['issued','fields'].includes(row.status)?'good':'warn')}</div>
        <small>${owners()[row.owner]}${row.missing.length>0&&h` · ${row.missing.map(key=>labels()[key]).join(' · ')}`}</small>
        ${positions.map(i=>h`<div class="line-head"><bdi>${docs[i].doc_id}${docs[i].source_page&&h` · ${t('p.','ص.')} ${docs[i].source_page}`}</bdi>
          ${editable(c)&&button('document',t('Update','تعديل'),'inline','edit',i)}</div>`)}
        ${positions.length===0 && editable(c) && button('document',t('Add fields','إضافة حقول'),'inline','plus',row.kind)}
      </div>`
    })}
    ${d.missing_fields.some(x=>x.startsWith('Shipment · '))&&note(t('Enter the shipment consignee and declared weight to compare the records.','أدخل اسم المرسل إليه والوزن المصرح به لمقارنة المستندات.'),'warm')}
    ${editable(c)&&button('document',t('Shipment declarations','بيانات الشحنة'),'inline','edit','shipment')}
  </div>`
}
export function currentFields(row) {
  return Object.entries(labels()).filter(([name])=>row[name]!=null&&row[name]!==''&&name!=='doc_id')
    .map(([name,title])=>[title,h`<bdi>${row[name]}</bdi>${row.field_pages?.[name]&&h` · ${t('p.','ص.')} ${row.field_pages[name]}`}`])
}
export function documentForm(c,value) {
  const s=c.original_shipment || c.shipment
  const index=/^\d+$/.test(value)?Number(value):null
  const base=index===null?{}:s.supporting_docs[index]
  const kind=base.doc_type || value
  const row=c.doc_audit.checklist.find(x=>x.kind===kind)
  const requests=new Set((c.correction?.issues||[]).filter(x=>x.source===index && index!==null).map(x=>x.field))
  if(requests.size) requests.add('source_page')
  const title=kind==='shipment'?t('Shipment declarations','بيانات الشحنة'):names()[kind]
  const field=(name,source=base)=> h`<label class="${requests.has(name)?'requested':''}">
    ${labels()[name]}${requests.has(name)?h`<small>${t('Requested','مطلوب للمراجعة')}</small>` :
      row?.required.includes(name)&&h`<small>${t('For release','للإصدار')}</small>`}
    <input name="${name}" dir="auto" value="${source[name]??''}" ${attributes(name)}
      ${source[name]!=null && source[name]!=='' && name!=='doc_id' && h`required`}>
    </label>`
  const declarationFields=['consignee_name','declared_net_weight_kg','declared_origin_country']
  const optional=['doc_issue_date','doc_expiry_date','doc_hs_code','doc_incoterm','doc_net_weight_kg']
    .filter(x=>!row?.required.includes(x)&&(x!=='doc_net_weight_kg'||base[x]!=null))
  const citations=kind==='shipment'?[]:[...new Set([
    ...(kind==='commercial_invoice'?['doc_issuer_name','doc_issue_date','doc_origin_country']:[]),
    ...(row?.required||[]),...optional.filter(k=>base[k]!=null)
  ])]
  const required=[...(row?.required||[])].sort((a,b)=>Number(requests.has(b))-Number(requests.has(a)))
  const pending=c.doc_audit.discrepancies.filter(x=>x.doc_ids.includes(base.doc_id))
  return [title,h`<p>${t('Use redacted practice data. Save partial fields as you go. Each update rechecks the shipment and any offer.',
    'استخدم بيانات تجريبية منقحة. يمكنك حفظ الحقول تدريجياً. يعاد فحص الشحنة والعرض عند كل تعديل.')}</p>
    ${pending.map(x=>note(h`${x.category} · ${t('Expected','المتوقع')} <bdi>${x.expected}</bdi> · ${t('Found','الفعلي')} <bdi>${x.found}</bdi>`,'warm','warn'))}
    <form class="stack shipment-doc" id="document-edit" data-kind="${kind}" data-index="${index}">
      ${kind==='shipment'?h`<div class="grid">${declarationFields.map(k=>field(k,s))}</div>`:h`
      <div class="grid">
        ${field('doc_id')}
        <label>${t('Evidence status','حالة المستند')}<select name="evidence_status" required>
          ${!base.evidence_status&&h`<option value="">${t('Choose status','اختر الحالة')}</option>`}
          ${['fields','draft','issued'].filter(k=>k!=='fields'||!base.evidence_status||base.evidence_status==='fields')
            .map(k=>h`<option value="${k}" ${base.evidence_status===k&&h`selected`}>${stages()[k]}</option>`)}
        </select></label>
        ${field('source_page')}
        ${kind==='commercial_invoice'&&h`${field('doc_issuer_name')}${field('doc_issue_date')}${field('doc_origin_country')}`}
        ${required.map(k=>field(k))}
        ${optional.filter(k=>(kind!=='commercial_invoice'||k!=='doc_issue_date')&&base[k]!=null).map(k=>field(k))}
      </div>
      ${citations.length>0&&details(kind==='commercial_invoice'?t('Invoice spans several pages','فاتورة من عدة صفحات'):
        t('Document spans several pages','مستند من عدة صفحات'),h`
        <p>${t('Use page numbers here only where a field is on a different page.','أدخل رقم الصفحة هنا فقط إذا كان الحقل في صفحة مختلفة.')}</p>
        <div class="grid">${citations.map(key=>h`<label>${labels()[key]}
          <input type="number" min="1" max="9999" name="page-${key}" inputmode="numeric"
            value="${base.field_pages?.[key]??''}" ${base.field_pages?.[key]&&h`required`}></label>`)}</div>`,
          !!Object.keys(base.field_pages||{}).length)}
      ${details(t('Additional fields','حقول إضافية'),h`<div class="grid">
        ${optional.filter(k=>(kind!=='commercial_invoice'||k!=='doc_issue_date')&&base[k]==null).map(k=>field(k))}
        ${declarationFields.filter(k=>!s[k]).map(k=>field(k,s))}
      </div>`)}
      <p class="micro">${t('A draft blocks release. Entered fields and reported issue status remain unverified. Keep originals separately.',
        'تمنع المسودة إصدار السجل. تبقى الحقول وحالة الإصدار غير موثقة. احتفظ بالأصول منفصلة.')}</p>`}
      <div class="actions"><button class="btn primary" type="submit">${t('Save and recheck','حفظ وإعادة الفحص')}</button>
        ${button('panel',t('Cancel','إلغاء'),'inline','','docs')}</div>
    </form>`]
}

export function documentPayload(form) {
  const body={}, item={}
  for(const [k,val] of new FormData(form)) {
    const raw=val.trim()
    if(!raw) continue
    const value=globalThis.OriginBridgeNumbers.is(form.elements.namedItem(k))?Number(raw):k.endsWith('_country')?raw.toUpperCase():raw
    if(k.startsWith('page-')) (item.field_pages??={})[k.slice(5)]=value
    else if(k==='consignee_name'||k.startsWith('declared_')) body[k]=value
    else item[k]=value
  }
  if(form.dataset.kind!=='shipment'){
    item.kind=form.dataset.kind
    if(form.dataset.index!=='') item.index=Number(form.dataset.index)
    body.changes=[item]
  }
  return body
}

export function invoiceReview(c) {
  const status=c.doc_audit?.invoice_basis?.status
  const confirmed=status==='confirmed'
  if(!c.case_id||(!confirmed&&(!['needed','stale'].includes(status)||
      !['SCREEN_COMPLETE','AWAITING_DOCUMENTS','AWAITING_FINAL_APPROVAL'].includes(c.state))))return ''
  return h`<div class="actions">
    <a class="btn" href="/operations?tab=margin&lang=${t('en','ar')}&case=${encodeURIComponent(c.case_id)}#invoice-basis">
      ${confirmed?t('Review invoice reconciliation','راجع مطابقة الفاتورة'):t('Reconcile invoice to FOB','طابق الفاتورة مع قيمة فوب')}
    </a>
  </div>`
}

export function prepare(c) {
  const held=c.state==='DOCUMENT_HOLD'
  const d=c.doc_audit
  return h`<div class="intro">
    <h2 id="decision" tabindex="-1">${held?t('Resolve the conflict','حل التعارض'):t('The offer fits. Complete the documents.','العرض مناسب. أكمل المستندات.')}</h2>
    ${held?d.discrepancies.map(x=>note(h`<bdi>${x.doc_ids.join(' · ')}</bdi> · ${x.category}<br>
      ${t('Expected','المتوقع')} <bdi>${x.expected}</bdi> · ${t('Found','الفعلي')} <bdi>${x.found}</bdi>`,'warm','warn')):
      h`<p class="lead">${vendor(c.selected_supplier)} · ${days(c.latest_quote.lead_time_days)} · ${aed(c.latest_quote.quoted_price_aed)}</p>`}
    <div class="phase">${counts(d)} ${tag(t('Release on hold','الإصدار متوقف'),'warn')}</div>
    <p>${held?t('Sourcing and release are paused. Correct the source fields below. If the underlying order changed, start a new case.',
      'تم إيقاف التوريد والإصدار. صحح بيانات المصدر أدناه. ابدأ ملفاً جديداً إذا تغير الطلب الأصلي.'):
      t('Add the remaining evidence to this case. OriginBridge will check the dates and quote again before you approve.',
        'أضف الأدلة المتبقية إلى الملف. سيعاد التحقق من التواريخ والعرض قبل الاعتماد.')}</p>
    ${c.sample_fields_available&&h`<div class="actions">${button('complete-sample',t('Add sample documents','إضافة مستندات تجريبية'),'btn primary','docs')}</div>`}
    ${invoiceReview(c)}
    ${checklist(c)}
    ${button('panel',t('Inspect checks','تفاصيل الفحوص'),'inline','list','docs')}
  </div>`
}
