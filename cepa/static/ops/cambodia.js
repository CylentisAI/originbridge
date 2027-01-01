// Each amount here is a private what-if under a printed year. It is never a selected import rate.
import {h,t,rtl,pct,aed,sourceLink} from '../ui.js'

const ltr=x=>h`<bdi dir="ltr">${x??'—'}</bdi>`
const show=x=>x[rtl()?1:0]
const metric=(term,val)=>h`<div><dt>${term}</dt><dd>${val}</dd></div>`
const cite=(s,txt)=>sourceLink(s.url,txt||s.title+(s.page?' · '+s.page:''))
const check=kind=>({
 1:t('Import permission','تصريح بالاستيراد'),
 3:t('Import prohibited','يُحظر الاستيراد'),
 4:t('Import and export prohibited','يُحظر الاستيراد والتصدير'),
 6:t('Phytosanitary certificate','شهادة صحة نباتية')
})[kind]
const digits=(k,v)=>h`<span>${k} ${ltr(v)}</span>`

function history(s){
 const m=s.base
 return h`<details data-kh-timeline><summary>${t('Ordinary rate history','سجل الرسم العادي')}</summary>
   <p>${cite(s.baseline,t('Applied MFN column','عمود الدولة الأولى بالرعاية'))} · ${ltr(m.as_at)} · ${ltr(pct(m.pct))}
      · ${t('PDF page and row','صفحة الملف والسطر')} ${ltr(m.pdf_page+' / '+m.row)}</p>
   <p class="muted">${t('This source records Cambodia’s general tariff on 1 January 2025. Only the MFN column is used.',
    'يوثّق هذا المصدر التعرفة العامة لكمبوديا في 1 يناير 2025. يُستخدم عمود الدولة الأولى بالرعاية فقط.')}</p>
   ${s.changes.map(change=>h`<div class="m-clause">
     <strong>${cite(change.locator,t('Sub-Decree ','المرسوم الفرعي ')+change.sub_decree)}</strong>
     · ${ltr(change.effective)} · ${ltr(pct(change.old_pct)+' → '+pct(change.new_pct))}
     <p>${digits(t('Article','المادة'),change.article)} · ${digits(t('Bullet','الفقرة'),change.bullet)}
      · ${digits(t('PDF page','صفحة الملف'),change.pdf_page)}
      ${!change.effective_for_date&&h` · ${t('Later than this import','لاحق لتاريخ الاستيراد')}`}
      ${change.superseded_from&&h` · ${digits(t('Replaced from','استُبدل في'),change.superseded_from)}`}</p>
     </div>`)}
   <p>${t('Reconstruction window','فترة احتساب الرسم')} · ${ltr('2025-01-01 – '+s.through)}
     · ${t('Sources checked','آخر تحقّق')} ${ltr(s.observed)}</p>
   <p class="muted">${t('The end of this research window is not a legal expiry. Reconfirm changes with Customs on registration.',
     'لا يمثل انتهاء فترة البحث انتهاء الحكم القانوني. أكّد أي تعديل لدى الجمارك عند التسجيل.')}</p>
  </details>`
}
function duties(n){
 if(!n)return ''
 const flags=n.import
 return h`${flags.length>0&&h`<div class="m-warning" data-kh-import>
   ${flags.map(f=>h`<p><strong>${check(f.id)}</strong> · ${ltr(f.agency)}<br><span dir="ltr" lang="en">${f.name}</span></p>`)}
   ${digits(t('GDCE register observed','رُصد في السجل الجمركي'),n.observed)}
   </div>`}
  <details data-kh-class><summary>${t('Customs classification and charges','التصنيف والرسوم الجمركية')}</summary>
   <p>${cite(n.source)} · ${digits(t('Row','السطر'),n.row)} · ${ltr(n.observed)}</p>
   <p lang="en" dir="ltr">${n.chapter[0]}</p>
   ${n.path.map(r=>h`<div class="m-clause"><span dir="ltr" lang="en">${r[0]} ${r[1]}</span>
    <p dir="ltr" lang="km">${r[2]}</p></div>`)}
   <dl class="m-data">
     ${metric(t('Unit','الوحدة'),ltr(n.unit||'—'))}
     ${metric(t('Customs duty (CD)','الرسم الجمركي'),ltr(n.cd))}
     ${metric(t('Special tax field (ST)','حقل الضريبة الخاصة'),ltr(n.st))}
     ${metric(t('VAT field','حقل ضريبة القيمة المضافة'),ltr(n.vat))}
   </dl>
   <p class="muted">${t('Fields are shown as observed. Check current exemptions, additional charges and tax bases separately. An empty list cannot establish permission.',
    'تظهر الحقول كما وردت. تحقّق من الإعفاءات والرسوم الإضافية والأسس الضريبية بشكل منفصل. عدم ظهور متطلبات لا يثبت السماح.')}</p>
   ${n.requirements.some(([k])=>[2,8,9].includes(k))&&h`<p>${t('The register also contains export or transit controls. Those apply to separate movements.',
    'يتضمن السجل أيضاً ضوابط للتصدير أو العبور تُراجع بشكل مستقل.')}</p>`}
   </details>`
}
function staging(a,scenarios){
 if(!a.candidates.length)return ''
 const columns=a.candidates
 return h`<details data-kh-columns ${!a.stage_known&&h`open`}>
   <summary>${t('Check the annual changeover','مراجعة موعد الانتقال السنوي')}</summary>
   <p>${t('Two possible readings of the printed years. These figures do not establish the operative period.',
         'احتمالان لسنوات الجدول المطبوعة. لا تثبت الأرقام الفترة القانونية السارية.')}</p>
   ${columns.map(item=>{
      const pair=scenarios?.find(x=>x.method===item.method)
      return h`<div class="m-clause">
       <strong>${item.method==='anniversary'?t('If the year rolls on 31 January','إذا انتقلت السنة في 31 يناير'):t('If the year rolls on 1 January','إذا انتقلت السنة في 1 يناير')}</strong>
       · ${digits(t('Year','السنة'),item.year)} · ${item.pct==null?t('Outside printed years','خارج السنوات المطبوعة'):ltr(pct(item.pct))}
       ${pair&&h`<p>${pair.lower_applied_mfn?t('Lower ordinary rate under Article 2.4(3)','الرسم العادي الأقل وفق المادة 2.4(3)'):t('Assuming qualifying origin','بافتراض استيفاء المنشأ')}
        · ${ltr(pct(pair.effective_if_confirmed_pct))} · ${t('Illustrative difference','فرق توضيحي')} ${aed(pair.trial.difference_aed)}</p>`}
       </div>`
   })}
  </details>`
}
export function cambodia(v,scenarios,origin,references){
 const n=v.national,a=v.treaty,s=v.statutory
 return h`<section class="m-authority" data-reader="KH">
   <h3>${t('Cambodia · import check','كمبوديا · مراجعة الاستيراد')}</h3>
   ${s&&h`<dl class="m-data">
     ${metric(t('Historical treaty base','أساس الاتفاقية التاريخي'),ltr(a.unit?a.base:pct(Number(a.base))))}
     ${metric(t('Dated ordinary duty','الرسم العادي المؤرّخ'),s.general_pct==null?t('Outside coverage','خارج التغطية'):ltr(pct(s.general_pct)))}
     ${metric(t('Printed line','بند الجدول'),cite(a.source,a.serial+' · '+a.category))}
    </dl>`}
   ${s?.extra&&h`<p class="m-warning">${t('Additional amount printed separately per litre','الرسم الإضافي المطبوع منفصلاً لكل لتر')} · ${ltr(s.extra)}</p>`}
   ${a?.category_resolved&&h`<p>${t('The offer code was confirmed on the original page after an inconclusive first reading.',
      'تأكد رمز العرض في الصفحة الأصلية بعد قراءة أولى غير حاسمة.')}</p>`}
   ${duties(n)}
   ${a&&staging(a,scenarios)}
   ${s&&history(s)}
   ${origin(v)}
   ${v.proof&&h`<details><summary>${t('Production, transit and proof','الإنتاج والعبور والإثبات')}</summary>
     ${v.proof.checks.map(pair=>h`<p>${show(pair)}</p>`)}
     ${v.psr.annex_qvc_reference&&h`<p>${t('The annex refers to Article 3.4 for QVC. The trial uses that article’s thresholds and the deduction method.',
         'يحيل الملحق إلى المادة 3.4 للمحتوى المؤهل. يستخدم الاختبار حدود تلك المادة وطريقة الخصم.')}</p>`}
     ${v.invoice&&h`<p>${cite(v.invoice,t('Check the invoice description for this product','راجع وصف هذا المنتج في الفاتورة'))}</p>`}
    </details>`}
   ${references(v,[...(v.proof?.sources||[]),...(s?.changes||[]).map(c=>c.locator),...(v.invoice?[v.invoice]:[])])}
 </section>`
}
