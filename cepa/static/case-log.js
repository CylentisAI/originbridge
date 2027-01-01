// The English text is the original event. Never rewrite the sealed history.
// The Arabic summary is derived from this event's code and contemporaneous
// facts. A revised cost, route or deadline cannot leak back into an older step.
import {h,t,rtl,days,aed,vendor} from './ui.js'

const titles={
  ORIGIN_SCREEN:'فحص منشأ المنتج',REQUEST_PROPOSED:'طلب عرض بانتظار موافقتك',
  RECIPIENT_APPROVED:'اعتماد الجهة المستلمة',REQUEST_STAGED:'تجهيز طلب العرض',
  AUTONOMOUS_TIMEOUT_NUDGE:'تجهيز تذكير بعد ٤٨ ساعة في المحاكاة',
  QUOTE_RECEIVED:'استلام عرض',RECHECK_TERMS:'فحص السعر والمهلة وإثبات المنشأ',
  CONFLICT_DETECTED_REPLANNING:'تعذّر استخدام العرض وإعادة تقييم البدائل',
  UNANSWERED_REQUEST_RETIRED:'إغلاق طلب لم يُجب عنه',AUTONOMOUS_REPLAN_PROPOSED:'بديل بانتظار موافقتك',
  DOCUMENTS_REQUIRED:'مستندات مطلوبة قبل المراجعة',REVIEW_REQUESTED:'مراجعة التكلفة والاتفاق قبل الختم',
  RECORD_APPROVED:'اعتماد سجل المراجعة وختمه',DOCUMENTS_UPDATED:'تعديل معلومات المستندات',
  DOCUMENTS_RECHECKED:'إعادة فحص المستندات',DOCUMENT_CONFLICT:'توقف بسبب تعارض المستندات',
  EVIDENCE_HOLD:'تعليق العرض لحين استكمال الأدلة',REFERENCE_REVIEWED:'تسجيل فحص الإثبات',
  CALENDAR_RECHECK:'إعادة فحص التواريخ',CONSTRAINT_CHANGED:'تعديل قيد من المصدّر',
  CORRECTION_IMPORTED:'وصول طلب تصحيح من المراجع',SOURCES_CONFIRMED:'تأكيد مراجع الإثبات',
  OFFER_RECONSIDERED:'إعادة تقييم عرض سابق',RECHECK_OFFER:'إعادة فحص العرض',
  HUMAN_REVIEW_REQUIRED:'يلزم تدخل بشري',
  REPLACEMENT_DECLARATION_REVIEWED:'فحص المصدّر الإقرار البديل لكل دفعة',
  NEGOTIATION_PROPOSED:'اقتراح حدود التفاوض',NEGOTIATION_AUTHORISED:'اعتماد صلاحيات التفاوض',
  NEGOTIATION_OPENED:'بدء التفاوض',NEGOTIATION_RESUMED:'استئناف التفاوض',
  NEGOTIATION_SELECTION_WITHDRAWN:'سحب الاختيار السابق',NEGOTIATION_RESTRICTED:'تقييد التواصل',
  NEGOTIATION_RESPONSE:'وصول ردّ من المورد',NEGOTIATION_SELECTED:'تسجيل العرض المختار',
  NEGOTIATION_CLOCK:'التحقق من مهلة التفاوض',NEGOTIATION_PAUSED:'إيقاف التفاوض مؤقتاً',
  NEGOTIATION_OPT_OUT:'إيقاف التواصل بطلب المورد',NEGOTIATION_CLOSED:'إنهاء التفاوض',
  NEGOTIATION_COMPARED:'مقارنة العروض المتاحة'
}

export const eventName=e=>rtl()?(titles[e.event_type]||'تحديث سجل الشحنة'):e.event_type.replaceAll('_',' ')
export const eventActor=e=>rtl()?({
  'Agent':'الوكيل','WhatsApp exporter':'المصدّر عبر واتساب','Exporter':'المصدّر',
  'Export operations':'عمليات التصدير','Reviewer':'المراجع'
}[e.actor]||vendor(e.actor)):e.actor

export function eventBody(e){
  if(!rtl()||!e.event_type)return h`<span dir="auto">${e.summary}</span>`
  const f=e.figures||e.payload||{}
  const facts=[
    ['supply_days','مهلة التوريد',days],['lead_days','المدة التقديرية',days],
    ['remaining_days','المهلة المتبقية',days],['estimated_extra_aed','التكلفة الإضافية المقدّرة',aed],
    ['quoted_price_aed','السعر المعروض',aed],['lead_time_days','مدة التسليم',days],
    ['available_days','المدة المتاحة',days],['joint_aed','المنفعة المشتركة المتوقعة',aed],
    ['deadline_slack_days','هامش الوقت',days],
  ].flatMap(([k,label,show])=>Number.isFinite(f[k])?[h`<span> · ${label} ${show(f[k])}</span>`]:[])
  return h`<span lang="ar" dir="rtl">${eventName(e)}${facts}</span>
    <small class="log-source"><span>النص الأصلي</span> · <bdi dir="auto">${e.summary}</bdi></small>`
}

export function delivery(c){
  const rows=c?.receipts||c?.conversation?.receipts
  if(!rows?.length)return ''
  const named=c.sourcing_mode==='directory'||c.original_shipment?.sourcing_mode==='directory'
  return h`<section class="log-entry">
    <h3>${named?t('Supplier delivery receipts','إيصالات الرسائل للموردين'):t('Test handset receipts','إيصالات هواتف الاختبار')}</h3>
    <ul>${rows.map(row=>h`<li dir="auto">${t(row.en,row.ar)}</li>`)}</ul>
    <p>${t('Provider acceptance alone does not confirm delivery. No purchase or filing.','قبول المزوّد وحده لا يؤكد التسليم. لا شراء ولا تقديم رسمي.')}</p></section>`
}

export function deskScope(c){
  if(c?.conversation?.receipts?.length||c?.conversation?.mode==='paired'){
    return h`${t('WhatsApp','واتساب')}<span> · ${t('Check receipts','راجع الإيصالات')}</span>`
  }
  if(c?.negotiation)return t('Supplier talks','مفاوضات الموردين')
  if(c?.original_shipment?.sourcing_mode==='directory')return t('Sourcing plan','خطة التوريد')
  return h`${t('Simulation','محاكاة')}<span>${t(' · No orders',' · لا شراء')}</span>`
}
