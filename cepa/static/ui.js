import './numbers.js'

if(typeof document!=='undefined')globalThis.OriginBridgeNumbers.install()

// Dynamic values always render as text. Only a tagged template can create markup.
class HTML {
  constructor(value) { this.value = value }
  toString() { return this.value }
}
const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
function esc(v) {
  if (v instanceof HTML) return v.value
  if (Array.isArray(v)) return v.map(esc).join('')
  if (v === false || v == null) return ''
  return String(v).replace(/[&<>"']/g, c => entities[c])
}
export const h = (parts, ...values) => new HTML(parts.reduce((s, p, i) => s + esc(values[i - 1]) + p))
// Direction is a rendering concern. Keep every character of the source for
// copying and comparison. In RTL paragraphs, hyphens and minus signs alone
// cannot reliably establish the direction of an ISO date or an AED figure.
const reference = /((?<!\p{N})(?:\p{Nd}{4}-\p{Nd}{2}-\p{Nd}{2}|\b(?:HS|BOM)[ -]\d{2,12}|\bAED[ \u00a0]{1,2}[+−-]?(?:\p{Nd}{1,3}(?:[,٬]\p{Nd}{3}){1,4}|\p{Nd}{1,15})(?:[.٫]\p{Nd}{1,2})?)(?!\p{N}|[.,٬٫]\p{Nd}))/iu
export function messageText(value) {
  return h`${String(value??'').split(reference).map((part,i)=>
    i%2?h`<bdi dir="ltr" class="${part.length<=19?'ob-ref':''}">${part}</bdi>`:part)}`
}
export const $ = (s, parent = document) => parent.querySelector(s)
export const rtl = () => document.documentElement.lang === 'ar'
export const t = (en, ar) => rtl() ? ar : en
export const num = (n, p = 2) => Number.isFinite(n) ? n.toLocaleString('en-US', {maximumFractionDigits:p}) : '—'
export const pct = n => Number.isFinite(n) ? num(n) + '%' : '—'
export const threshold = (x, floor) => Number.isFinite(x) && x < floor && Number(x.toFixed(2)) >= floor ? '<'+pct(floor) : pct(x)
export const aed = n => Number.isFinite(n) ? h`<bdi dir="ltr">${n < 0 ? '−' : ''}AED ${num(Math.abs(n))}</bdi>` : '—'
export const days = n => n == null ? '—' : t(n === 1 ? '1 day' : n + ' days', n + (n > 2 && n < 11 ? ' أيام' : ' يوماً'))
export function date(s, time = false) {
  if (!s) return '—'
  return new Date(s).toLocaleString(t('en-GB', 'ar-AE'), {day:'numeric', month:'short', year:'numeric',
    ...(time ? {hour:'2-digit', minute:'2-digit'} : {timeZone:'UTC'})})
}
export const sourceLink = (href, title, cls = '') => /^https:\/\/[^"\s]+$/.test(href)
  ? h`<a class="${cls}" target="_blank" rel="noopener noreferrer" href="${href}"><span dir="auto">${title}</span>${ic('external', 15)}</a>` : title
export const a = (href, title, cls = 'btn', icon = 'external', download = false) =>
  h`<a class="${cls}" href="${href}" ${download ? h`download` : h`target="_blank" rel="noopener noreferrer"`}>${icon && ic(icon)}${title}</a>`
export const button = (action, title, cls = 'btn', icon = '', value = '', extra = null) =>
  h`<button type="button" class="${cls}" data-act="${action}" data-val="${value}" ${extra}>${icon && ic(icon)}${title}</button>`
export const go = title => h`${title}${ic('arrow', 18)}`
export const note = (text, tone = '', icon = 'info') => h`<div class="note ${tone}">${ic(icon,18)}<div>${text}</div></div>`
export const tag = (text, tone = '') => h`<span class="tag ${tone}">${text}</span>`
export const kv = items => h`<dl class="values">${items.map(([key,value])=>h`<div><dt>${key}</dt><dd>${value}</dd></div>`)}</dl>`
export const full = data => h`<pre dir="ltr">${JSON.stringify(data, null, 2)}</pre>`
export const details = (title, body, open = false, cls = '') =>
  h`<details class="${cls}" ${open && h`open`}><summary><span>${title}</span>${ic('down', 16)}</summary><div class="inside">${body}</div></details>`
export const table = (heads, rows, label = '') => h`<div class="table-wrap"><table><caption class="sr">${label || heads[0]}</caption>
    <thead><tr>${heads.map(x=>h`<th scope="col">${x}</th>`)}</tr></thead>
    <tbody>${rows.map(row=>h`<tr>${row.map(x=>h`<td>${x}</td>`)}</tr>`)}</tbody></table></div>`

// Single, consistent 24-unit outline icon set.
const icons = {
  plus:'M5 12h14M12 5v14', minus:'M5 12h14', x:'M6 6l12 12M18 6L6 18',
  arrow:'M3 12h17m-6-6 6 6-6 6', next:'m9 6 6 6-6 6', down:'m6 9 6 6 6-6',
  external:'M14 4h6v6M20 4 10 14M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5',
  left:'M21 12H4m6 6-6-6 6-6', menu:'M3 6h18M3 12h18M3 18h18',
  history:'M3 11a9 9 0 1 1 2.4 7M3 5v6h6M12 7v6l4 2',
  list:'M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1',
  calc:'M5 2h14v20H5zM8 6h8v3H8zM8 13h.5M12 13h.5M16 13h.5M8 17h.5M12 17h.5M16 17h.5',
  book:'M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1v14',
  file:'M6 2h8l5 5v15H5V2h1ZM14 2v6h5M8 12h8M8 16h6',
  docs:'M9 2h11v15H9zM5 6H4v16h12v-1M12 6h5M12 10h5',
  test:'M8 2h8M10 2v7L3 20q0 1 2 1h14q2 0 2-1L14 9V2M8 13h8',
  certificate:'M15 3H4v17h7M8 7h5M8 11h3M21 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Zm-6 4-1 6 3-2 3 2-1-6',
  shield:'M12 2 3.5 5v6c0 5 4 9 8.5 11 4.5-2 8.5-6 8.5-11V5L12 2Zm-4 9 3 3 5-5',
  lock:'M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm1 0V7a5 5 0 0 1 10 0v3m-5 4v3',
  info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 11v5m0-9v.5',
  check:'m4 12 5 5L20 6', circle:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM7 12l3 3 7-7',
  warn:'M11 4 2 20h20L13 4q-1-2-2 0ZM12 9v4m0 3.5v.2',
  box:'M12 2 2 7v10l10 5 10-5V7L12 2ZM2 7l10 5 10-5M12 12v10M7 4.5l10 5v4',
  bottle:'M9 3h6M12 3v4M9 7h6v3l2 2v9H7v-9l2-2V7Zm-1 7h8',
  valve:'M7 3h10M12 3v6M3 8v12l18-12v12L3 8Zm-1-1h2M20 7h2M2 21h2M20 21h2',
  tin:'M3 8h18v4H3zM5 12v9h14v-9M12 8v13M12 8C1 8 6-3 12 8c6-11 11 0 0 0Z',
  frame:'M3 3h18v18H3zM8 3v18M16 3v18M8 12h8',
  chat:'M6 4h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3h-8l-6 3v-4a3 3 0 0 1-1-2V7a3 3 0 0 1 3-3ZM8 10h8M8 14h5',
  ask:'M12 20V4m-6 6 6-6 6 6', branch:'M5 20v-4a5 5 0 0 1 5-5h4a5 5 0 0 0 5-5V3m-4 4 4-4 4 4M5 14V3M1 7l4-4 4 4',
  download:'M12 3v13M7 11l5 5 5-5M4 16v5h16v-5',
  code:'m7 6-6 6 6 6M17 6l6 6-6 6M14 3l-4 18',
  deck:'M2 4h20M4 4v12h16V4M12 16v5M9 22l3-2 3 2M7 12l3-3 3 2 4-4',
  world:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20Z',
  edit:'M4 16 17 3l4 4L8 20l-5 1 1-5Zm10-10 4 4',
  trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21c0-8 16-8 16 0',
  reload:'M3 11a9 9 0 1 1 2.4 7M3 5v6h6', ship:'M2 13l10-4 10 4-3 6H5L2 13Zm4-2V6h12v5M9 6V3h6v3M12 9v7M3 22h18',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6', clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 6v6l4 2'
}
export const ic = (key, size = 18) => h`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" class="i i-${key}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${icons[key]}"/></svg>`
export const stateName = state => ({
  AWAITING_OUTREACH_APPROVAL: t('Review request','مراجعة الطلب'),
  AWAITING_REPLAN_APPROVAL: t('New supplier','مورد بديل'),
  WAITING_FOR_QUOTES: t('Awaiting quote','بانتظار العرض'),
  AWAITING_DOCUMENTS: t('Prepare documents','تجهيز المستندات'),
  DOCUMENT_HOLD: t('Conflicting evidence','تعارض الأدلة'),
  RECHECKING_DOCUMENTS: t('Rechecking documents','إعادة فحص المستندات'),
  AWAITING_EVIDENCE: t('Evidence needed','دليل مطلوب'),
  AWAITING_FINAL_APPROVAL: t('Review terms','مراجعة الشروط'),
  PACK_GENERATED: t('Record sealed','تم ختم السجل'),
  SCREEN_COMPLETE: t('Origin screen passed','اجتاز فحص المنشأ'),
  ESCALATED: t('Human review','مراجعة بشرية')
})[state] || state
export const vendor = s => (s?.name || s || '').toString().replace(/^Supplier /, t('Supplier ', 'المورد '))
export const labels = () => [
  ['bottle', t('Serum to Mumbai','مصل إلى مومباي'), t('Supplier search','بحث الموردين')],
  ['valve', t('Valves to Sydney','صمامات إلى سيدني'), t('Missing origin','المنشأ غير معلوم')],
  ['tin', t('Chocolate tins','علب الشوكولاتة'), t('Repacking','إعادة التعبئة')],
  ['frame', t('Aluminium frames','إطارات ألمنيوم'),t('Higher threshold','حد أعلى')],
  ['docs', t('Conflicting files','مستندات متعارضة'), t('Document review','مراجعة المستندات')]
]
export const originName = status => ({
  QUALIFIES: t('Passes the origin screen','يجتاز فحص المنشأ'),
  DOES_NOT_QUALIFY: t('Short of the origin rule','لا يستوفي قاعدة المنشأ'),
  BLOCKED_INSUFFICIENT_OPERATION: t('Check the production process','راجع عملية الإنتاج'),
  BLOCKED_DIRECT_CONSIGNMENT: t('Transit evidence needed','يلزم توثيق العبور'),
  HOLD_EVIDENCE: t('Complete the shipment facts','أكمل بيانات الشحنة'),
  HOLD_TREATY_NOT_IN_FORCE: t('Check the treaty date','تحقق من تاريخ الاتفاقية'),
  BLOCKED_ORIGIN_CONTRADICTION: t('Conflicting origin evidence','تعارض في إثبات المنشأ'),
  HOLD_MISSING_ORIGIN_FACTS: t('Origin evidence needed','يلزم إثبات المنشأ'),
  HOLD_CLASSIFICATION: t('Check the product code','تحقق من الرمز الجمركي'),
  HOLD_TRQ_AUTH_REQUIRED: t('Confirm the quota','تحقق من الحصة'),
  EXCLUDED_FROM_CEPA: t('Excluded in the schedule','مستثنى في الجدول'),
  HOLD_SCOPE: t('Outside verified scope','خارج النطاق المتحقق منه')
})[status] || t('Needs review','يلزم التحقق')

/** One explanation on the exporter desk and the dated product record. */
export function originExplanation(v,shipment){
  if(!rtl())return v.plain_english_summary
  const record=v.evidence?.national?.process_check
  if(record?.required&&v.status==='HOLD_EVIDENCE')return record.note[1]+' '+record.place[1]
  const question=v.blocking_questions?.find(q=>q.question_ar)
  if(question&&v.status!=='QUALIFIES')return question.question_ar
  return ({
    QUALIFIES:'تجتاز المدخلات المحفوظة فحص المنشأ المبدئي وفق القاعدة الموضحة. راجع المستندات والتعرفة الحالية مع مختص قبل الاعتماد.',
    DOES_NOT_QUALIFY:shipment?.bom_lines?.some(row=>row.swappable)?
      'لا تجتاز قائمة المواد قاعدة المنشأ. قارن مصادر بديلة وتحقق من الأدلة والتكلفة قبل أي التزام.':
      'لا تجتاز قائمة المواد قاعدة المنشأ. لا يوجد إذن بالاستبدال. راجع المشتري قبل السماح بالبحث عن بديل.',
    BLOCKED_INSUFFICIENT_OPERATION:'لا تكفي العملية الموصوفة لإثبات المنشأ. راجع خطوات التصنيع الفعلية مع مختص.',
    BLOCKED_DIRECT_CONSIGNMENT:'يلزم توثيق مسار العبور والرقابة الجمركية وعدم التلاعب بالشحنة.',
    HOLD_CLASSIFICATION:'أكّد الرمز الوطني الكامل للمنتج وفق تصنيف بلد الوجهة.',
    HOLD_SCOPE:'لا يتوفر فحص تلقائي للقاعدة أو التعرفة في هذه الحالة. راجعها مع مختص.',
    HOLD_EVIDENCE:!shipment?.confirmed_final_manufacture_uae||shipment?.manufacturing_operation==='unconfirmed'?
      'أكّد التصنيع النهائي في الإمارات وحدّد عملية الإنتاج الفعلية وراجع بقية المستندات المطلوبة.':
      'راجع المستندات المطلوبة وقيمة الشحنة والتصنيع قبل استكمال الفحص.',
    BLOCKED_ORIGIN_CONTRADICTION:'تتناقض أدلة بلد التصنيع. طابق المستندات مع الفواتير الأصلية قبل المتابعة.',
    HOLD_MISSING_ORIGIN_FACTS:'حدّد منشأ كل مادة مع الدليل المؤيد. تظل النتيجة معلّقة حتى اكتمال الحقائق.',
    EXCLUDED_FROM_CEPA:'هذا البند مستثنى من المعاملة التفضيلية وفق الجدول المطبّق.',
    HOLD_TRQ_AUTH_REQUIRED:'تحقّق من استحقاق الحصة وأن التفويض ساري لهذه الشحنة قبل افتراض الرسم التفضيلي.',
    HOLD_TREATY_NOT_IN_FORCE:'تحقّق من نفاذ الاتفاقية في التاريخ المعني قبل احتساب أي وفر.'
  })[v.status]||originName(v.status)
}
