import {h,t,a,button,ic,go,note,tag,details,rtl,date} from './ui.js'

const role = scope => scope==='chamber'?t('Invoice review','مراجعة الفاتورة'):t('Origin evidence','أدلة المنشأ')
const route = scope => scope==='chamber'?t('Dubai Chambers · Non-preferential','غرف دبي · غير تفضيلي'):
  t('Broker · Preferential','المختص · تفضيلي')
const path = (c,scope) => '/api/cases/'+c.case_id+'/reviewer/'+scope+'?seal='+c.seal_hash
const preview = (c,scope) => path(c,scope)+(rtl()?'&lang=ar':'')
export function versions(c) {
  if(!c.history?.length) return ''
  return details(t('Earlier sealed versions','الإصدارات المختومة السابقة')+' · '+c.history.length,
    c.history.map(x=>h`<div class="prior">
      <bdi>v${x.version} · ${date(x.at,true)}</bdi>
      ${a('/api/cases/'+c.case_id+'/pdf?inline=true&seal='+x.seal,t('Open PDF','عرض الملف'),'inline','file')}
      ${a('/api/cases/'+c.case_id+'/bundle?seal='+x.seal,t('Private ZIP','الملف الخاص'),'inline','download',true)}
      ${a('/verify/'+c.case_id+'?seal='+x.seal,t('Check seal','تحقق من الختم'),'inline','shield')}
    </div>`))
}
export function handoff(c) {
  if(!c.reviewer_scopes?.length) return ''
  return h`<section class="handoff">
    <div class="line-head"><h3>${t('Reviewer copies','نسخ المراجعين')}</h3>${tag('v'+c.version)}</div>
    <p>${t('Preview one copy for the intended recipient. Supplier prices and the cost split stay private.',
      'عاين نسخة للجهة المقصودة. تظل أسعار الموردين وتوزيع التكاليف خاصة.')}</p>
    <div class="roles">${c.reviewer_scopes.map(scope=>h`<div>
      <small>${route(scope)}</small>
      ${a(preview(c,scope),role(scope),'inline','external')}
      ${button('release-copy',t('Save copy','حفظ نسخة'),'inline muted','download',scope)}
    </div>`)}</div>
    <div class="actions">${button('return',t('Import a correction request','استيراد طلب تصحيح'),'btn','file')}
      ${a('/reviewer'+(rtl()?'?lang=ar':''),t('Open JSON reader','فتح قارئ JSON'),'inline','external')}</div>
  </section>`
}
export function disclosure(c,scope) {
  return [role(scope), h`<h3>${route(scope)} · v${c.version}</h3>
    <p>${scope==='chamber'?t('This copy includes the exporter, product, invoice and transport fields and any references returned to the chamber reviewer.',
       'تشمل النسخة المصدّر والمنتج وحقول الفاتورة والنقل والمراجع المعادة لمراجع الغرفة.') :
       t('This copy includes shipment and consignee fields, the changed input, value-content percentages, declaration history and any references returned to the origin reviewer.',
         'تشمل النسخة حقول الشحنة والمرسل إليه والمدخل المعدل ونسب القيمة وسجل الإقرارات ومراجع رد المصدّر.')}</p>
    ${a(preview(c,scope),t('Preview this version','معاينة الإصدار'),'btn','external')}
    ${note(t('Keep the PDF and full ZIP private. Review names, descriptions and references for sensitive text. Only share through an authorised channel.',
       'احتفظ بالملف والحزمة الكاملة بشكل خاص. راجع الأسماء والأوصاف والمراجع للتأكد من عدم وجود معلومات حساسة. شارك عبر قناة معتمدة فقط.'))}
    <form id="disclosure" class="stack" data-scope="${scope}">
      <label class="check"><input type="checkbox" required>${t('I reviewed this copy and can share the included fields.',
        'راجعت النسخة ويمكنني مشاركة الحقول الواردة فيها.')}</label>
      <button class="btn primary" type="submit">${go(t('Show download options','عرض خيارات التنزيل'))}</button>
    </form>`]
}
export function downloads(c,scope) {
  return [role(scope),h`<h3>${t('Choose one format','اختر صيغة واحدة')}</h3>
    ${a(path(c,scope)+'&download=html',t('Save offline HTML','حفظ HTML دون اتصال'),'btn primary','download',true)}
    <p>${t('Opens directly in a current browser, with signature check, print view and correction request.',
      'تفتح مباشرة في متصفح حديث للتحقق من التوقيع والطباعة وطلب التصحيح.')}</p>
    ${a(path(c,scope)+'&download=json',t('Save signed JSON','حفظ JSON الموقع'),'btn','download',true)}
    <p>${t('For recipients who prefer to open the data in the local reader.','للجهات التي تفضل فتح البيانات في القارئ المحلي.')}</p>
    ${a('/reviewer',t('Open reader','فتح القارئ'),'inline','external')}
    ${note(t('Return files must be imported into this case before this workspace expires. Nothing is sent automatically.',
      'يجب استيراد طلب التصحيح في هذا الملف قبل انتهاء صلاحية مساحة العمل. لا يرسل أي شيء تلقائياً.'))}`]
}
export function loadReturn(c) {
  return [t('Import a correction request','استيراد طلب تصحيح'),h`
    <p>${t('Choose the request JSON from the reviewer. You can check it before you reopen this version.',
       'اختر ملف JSON لطلب المراجع. يمكنك معاينته قبل إعادة فتح الملف.')}</p>
    ${note(h`<bdi>${c.case_id} · v${c.version}</bdi>`)}
    <form id="return-file" class="stack">
      <label>${t('Request file','ملف الطلب')}<input type="file" name="file" accept=".json,application/json" required></label>
      <button class="btn primary" type="submit">${go(t('Check request','فحص الطلب'))}</button>
    </form>`]
}
function issues(q) {
  return h`<ul class="requested-items">${q.issues.map(x=>h`<li><b>${t(...x.title)}</b>
    ${x.original_ref && h` · <bdi>${x.original_ref}</bdi>`}${q.differences?.includes(x.id)&&h` · ${t('Application differs','اختلاف مع الطلب')}`}</li>`)}</ul>
    ${q.note&&h`<p class="return-note"><b>${t('Reviewer note','ملاحظة المراجع')}</b><br><bdi>${q.note}</bdi></p>`}`
}
export function previewReturn(q) {
  return [t('Review the request','مراجعة الطلب'),h`<h3>${role(q.scope)} · v${q.version}</h3>${issues(q)}
    ${note(t('The request refers to this version. Confirm the sender separately. The request itself is unsigned.',
      'يرتبط الطلب بهذا الإصدار. تحقق من هوية المرسل بشكل مستقل. الطلب نفسه غير موقع.'),'warm','warn')}
    <p>${t('The sealed version stays available. A new version needs a fresh check of the quote, deadline and documents, then approval.',
       'ستظل النسخة المختومة متاحة. يتطلب الإصدار الجديد إعادة التحقق من العرض والمهلة والمستندات ثم الموافقة.')}</p>
    <form id="accept-return" class="stack">
      <label class="check"><input type="checkbox" required>${t('I reviewed this request and want a working revision.',
        'راجعت الطلب وأرغب في إنشاء إصدار جديد.')}</label>
      <button class="btn primary" type="submit">${go(t('Open version ','فتح الإصدار ')+(q.version+1))}</button>
    </form>`]
}
export function returnDesk(c) {
  const q=c.correction, docs=c.shipment.supporting_docs
  if(q.review_request&&q.pending.includes('declaration')){
    const target='/operations?tab=review&case='+encodeURIComponent(c.case_id)+'&lang='+t('en','ar')
    return h`<div class="intro">
      <h2 id="decision" tabindex="-1">${t('Reconcile the supplier declaration','تسوية إقرار المورّد')}</h2>
      <div class="subline">${tag('v'+c.version)}<strong>${role(q.scope)}</strong></div>
      ${issues(q)}
      <p>${t('Open Review to inspect each supplier’s latest declaration and resolve any conflicts. A page reference alone cannot clear this request. Signing comes after the new assessment.',
        'افتح المراجعة لفحص أحدث إقرار من كل مورّد ومعالجة أي تعارض. لا يكفي ذكر رقم الصفحة وحده لإغلاق هذا الطلب. يأتي التوقيع بعد إعادة التقييم.')}</p>
      <div class="actions"><a class="btn primary" href="${target}">${ic('file')}${t('Open Review','فتح المراجعة')}</a></div>
    </div>`
  }
  const groups=[...new Set(q.issues.map(x=>x.source).filter(x=>x!==null))]
  const page=(source,k)=>source.field_pages?.[k]||source.source_page
  const missing=q.issues.some(x=>x.source!=null&&(!docs[x.source][x.field]||!page(docs[x.source],x.field)))
  return h`<div class="intro">
    <h2 id="decision" tabindex="-1">${t('Respond to the reviewer','الرد على المراجع')}</h2>
    <div class="subline">${tag('v'+c.version)}<strong>${role(q.scope)}</strong></div>
    ${issues(q)}
    <p>${t('Enter the requested fields and cite the page of each original. Only the references and updated fields go into this reviewer copy.',
      'أدخل الحقول المطلوبة وحدد رقم الصفحة لكل مستند أصلي. تظهر المراجع والحقول المحدثة فقط في نسخة المراجع.')}</p>
    ${groups.map(i=>h`<div class="doc-row">
      <div class="line-head"><bdi>${docs[i].doc_id}</bdi>
        ${button('document',t('Update document','تحديث المستند'),'btn','edit',i)}</div>
      ${q.issues.filter(x=>x.source===i).map(x=>h`<p>${t(...x.title)} · <bdi>${docs[i][x.field]||t('Missing','ناقص')}</bdi>
        · ${t('Page','صفحة')} ${page(docs[i],x.field)||t('Missing','ناقصة')}</p>`)}
    </div>`)}
    <form class="stack" id="respond">
      ${q.issues.filter(x=>x.source===null).map(x=>h`<fieldset class="locator" data-item="${x.id}">
        <legend>${t(...x.title)}</legend><p class="micro">${t(...x.hint)}</p>
        <div class="grid">
          <label>${t('Reference to share','مرجع للمشاركة')}<input name="reference" maxlength="100" minlength="2" required></label>
          <label>${t('Page','الصفحة')}<input name="page" type="number" min="1" max="9999" required></label>
        </div></fieldset>`)}
      ${missing?note(t('Complete all requested fields and page numbers first.','أكمل جميع الحقول المطلوبة وأرقام الصفحات أولاً.'),'warm'):
        h`<label class="check"><input type="checkbox" required>${t('I checked the cited pages and these references are safe to share.',
          'تحققت من الصفحات المذكورة ويمكن مشاركة هذه المراجع.')}</label>
          <button class="btn primary" type="submit">${go(t('Recheck for final review','إعادة الفحص للمراجعة النهائية'))}</button>`}
    </form></div>`
}
