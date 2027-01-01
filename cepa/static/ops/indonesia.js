// PMK 87 transcription, dated ordinary evidence and general origin arithmetic.
import {h,t,aed,pct,num,sourceLink} from '../ui.js'

const bdi=x=>h`<bdi dir="ltr">${x}</bdi>`
const cell=(name,value)=>h`<div><dt>${name}</dt><dd>${value}</dd></div>`
const shortLink=s=>sourceLink(s.url,(s.title.match(/PMK [0-9]+(?:\/PMK\.010)?\/[0-9]{4}/)?.[0]||
    t('Read the measure','اقرأ التدبير'))+(s.page?' · '+s.page:''))
export function idStats(id,numeric){
 return [numeric('Periods matched · ordinary lines','فترات متطابقة للبنود العادية',id.period_confirmed),
    numeric('Matched split rates','نسب البنود الفرعية المتطابقة',id.period_split_cells),
    numeric('Matched quota periods','فترات الحصص المتطابقة',id.period_quota_in_cells),
    numeric('General duty lines','بنود الرسم العام',id.ordinary_lines),
    numeric('Shared or individual pools','حصص مشتركة أو فردية',id.period_quota_pools),
    numeric('Safeguard orders','أوامر الحماية',id.safeguard_instruments)]
}

const period=j=>j===10?'2033+':String(2023+j)
const method=key=>key==='visual_match'?t('Visual check','فحص بصري'):t('Optical match','مطابقة آلية')
function audit(i){
 const w=i.periods,law=i.law,o=law.ordinary,c=law.classification
 return h`
   <details data-id-trace>
    <summary>${t('How the 11 columns were checked','كيف تحقّقنا من الأعمدة الـ11')}</summary>
    <p>${t('A second reading of the signed schedule matched each printed period. This checks the transcription only.',
           'طابقت قراءة مستقلة للجدول الموقّع كل فترة مطبوعة. يقتصر هذا الفحص على دقة النسخ.')}</p>
    <p>${sourceLink(w.sources[0].url,'PMK 87 · '+w.page)} · ${t('Serial','الرقم التسلسلي')} ${bdi(w.serial)}
      · ${t('Column','العمود')} ${bdi(w.column)}</p>
    <dl class="m-phases">${w.series.map((v,j)=>h`<div class="${w.index===j?'m-now':''}">
       <dt>${bdi(period(j))}</dt><dd>${bdi(v)}<small>${method(w.dispositions[j])}</small></dd></div>`)}</dl>
    ${w.quota&&h`<p>${t('Annex B was checked separately. Shared quantities are counted once. No allocation is established.',
            'تم فحص الملحق ب على حدة. تُحسب الكمية المشتركة مرة واحدة. لم يُثبت أي تخصيص.')}</p>`}
    ${w.splits.length>0&&h`<p>${t('Each lettered subentry was checked separately. Confirm which description applies.',
            'فُحص كل بند فرعي بحرف على حدة. أكّد الوصف المنطبق.')}</p>`}
    <small>${t('Independent reading','القراءة المستقلة')} · SHA-256</small>
    <p lang="en" dir="ltr"><code>${w.reading_sha256}</code></p>
   </details>
   <details data-id-classification>
     <summary>${t('Check the classification and description','تحقق من التصنيف والوصف')}</summary>
     <p>${t(...c.summary)}</p>
     ${c.path.map(v=>h`<div class="m-clause">
        ${v.code&&h`<strong>${bdi(v.code)}</strong>`}
        <p dir="ltr" lang="en">${v.en}</p><p dir="ltr" lang="id" class="muted">${v.id}</p>
     </div>`)}
     <div class="m-biblio">${c.sources.map(s=>h`<div>${sourceLink(s.url,s.title+' · '+s.page)}</div>`)}</div>
   </details>
   ${(o.history.length>1||o.alternatives.length>0)&&h`<details data-id-history>
    <summary>${t('Ordinary duty history and other routes','تاريخ الرسم العادي والمسارات الأخرى')}</summary>
    ${o.history.map(v=>h`<p>${bdi(v.from)} · ${bdi(v.display)}
      · ${sourceLink(v.source.url,v.source.title+' · '+v.source.page)}
      ${v.recheck&&h`<small>${t('Recheck by','أعد التحقق بحلول')} ${bdi(v.recheck)}</small>`}</p>`)}
    ${o.alternatives.length>0&&h`<p>${t('Separate classifications and approval conditions to verify. No alternative is applied.',
       'تصنيفات وشروط موافقة مستقلة تحتاج إلى التحقق. لم يُطبَّق أي بديل.')}</p>
      ${o.alternatives.map(v=>h`<p>${bdi(v.code)} · ${bdi(v.from)} ${v.until&&h`– ${bdi(v.until)}`}
         ${v.sources?.map(s=>sourceLink(s.url,' · '+s.page))}</p>`)}`}
   </details>`}
 `
}

export function idLaw(i,illustration,sources){
 const law=i.law,o=law.ordinary,q=law.comparison,w=i.periods
 return h`<div data-id-law="${q.status}">
   <h3>${q.available?t('Basic duty illustration','مثال على الرسم الأساسي'):t('Printed terms · calculation held','الشروط المطبوعة · الحساب معلّق')}</h3>
   <small>${t('Import period','فترة الاستيراد')} ${bdi(i.period)} ·
     ${t('Evidence through','الأدلة حتى')} ${bdi(law.checked)}</small>
   <dl class="m-money">
     ${cell(t('Ordinary duty','الرسم العادي'),bdi(o.pct==null?o.display??'—':pct(o.pct)))}
     ${cell(t('PMK 87 · printed','المطبوع في PMK 87'),bdi(w.observed))}
     ${cell(t('Conditional difference','الفرق المشروط'),q.available?h`${bdi(num(q.spread_pct))} <small>${t('percentage points','نقطة مئوية')}</small>`:'—')}
   </dl>
   <p>${t(...q.reason)}</p>
   ${q.available&&!illustration&&h`<p class="muted">${t('Enter a customs value above to compare the two amounts privately in AED.',
      'أدخل القيمة الجمركية أعلاه لمقارنة المبلغين بشكل خاص بالدرهم.')}</p>`}
   ${illustration&&h`<div data-id-duty>
     <strong>${t('Assumed customs value','القيمة الجمركية المفترضة')} · ${aed(illustration.customs_value_aed)}</strong>
     <dl class="m-money">
      ${cell(t('Ordinary amount','المبلغ العادي'),aed(illustration.normal_aed))}
      ${cell(t('Lower amount if eligible','المبلغ الأقل عند التأهل'),aed(illustration.lower_aed))}
      ${cell(t('Difference','الفرق'),aed(illustration.difference_aed))}
   </dl><p>${t(...illustration.summary)}</p></div>`}
   ${o.checks.map(r=>h`<div class="m-warning" data-id-check="${r.id}"><p>${t(...r.summary)}</p>
     ${r.sources[0]&&shortLink(r.sources[0])}</div>`)}
   ${['context','missing'].includes(law.classification.customs_match)&&h`<p class="m-warning">${t(...law.classification.summary)}</p>`}
   <div class="m-samples">
    ${sourceLink(w.sources[0].url,'PMK 87 · '+w.page)}
    ${o.display&&sourceLink(o.source.url,t('Ordinary source','مصدر الرسم العادي')+' · '+o.source.page)}
    ${sourceLink(law.general.source.url,'PMK 88 · 4')}
   </div>
   <p class="muted">${law.general.available?t(...law.general.summary):
      t('The general origin example is outside the evidence period. Check the operative product rule.',
        'يقع مثال المنشأ العام خارج فترة الأدلة. راجع قاعدة المنتج السارية.')}</p>
   ${audit(i)}
   ${sources(law.sources,t('Duty and origin sources','مصادر الرسم والمنشأ'))}
 </div>`
}

export function generalInputs(x,amount){
 const terms=x.general_terms
 return h`<details class="m-print m-math" data-id-general>
  <summary>${t('Try the general formula · product rule unknown','جرّب المعادلة العامة · قاعدة المنتج غير معروفة')}</summary>
  <p>${t(...terms.summary)}</p>
  <p>${t('Use prices and inputs for the same goods. Include inputs of unknown origin. This calculation is separate from customs value.',
      'استخدم الأسعار والمدخلات للسلع نفسها. أدرج المدخلات مجهولة المنشأ. هذا الحساب مستقل عن القيمة الجمركية.')}</p>
  <form id="m-general-trial" autocomplete="off">
    <div class="m-trial-fields">
      <label>${t('Price basis','أساس السعر')}
       <select name="basis" required>
        <option value="">${t('Choose a basis','اختر الأساس')}</option>
        ${Object.entries(terms.basis).map(([name,threshold])=>h`<option value="${name}">${name} · ${pct(threshold)}</option>`)}
       </select>
      </label>
      ${amount('price_aed',t('Price · AED','السعر · درهم'))}
      ${amount('vnm_aed',t('Non-originating materials · AED','المواد غير المنشئة · درهم'))}
      <label>${t('All non-originating inputs changed four-digit heading?','هل تغير البند ذو الأربعة أرقام لكل مدخل غير منشئ؟')}
        <select name="all_shifted">
          <option value="">${t('Unknown · value only','غير معروف · القيمة فقط')}</option>
          <option value="yes">${t('Yes','نعم')}</option>
          <option value="no">${t('No','لا')}</option>
        </select>
      </label>
    </div>
    <button class="secondary" type="submit">${t('Calculate general content','احسب المحتوى العام')}</button>
    <div data-math-result role="status" aria-live="polite"></div>
  </form>
  <details><summary>${t('Valuation and evidence','التقييم والأدلة')}</summary>
    <p>${t('Content = (price − non-originating materials) ÷ price × 100. No heading-change tolerance is assumed.',
       'المحتوى = (السعر − قيمة المواد غير المنشئة) ÷ السعر × 100. لا نفترض سماحاً لتغيّر البند.')}</p>
    ${terms.assumptions.map(r=>h`<p>${t(...r)}</p>`)}
    <div class="m-biblio">${terms.sources.map(s=>h`<div>${sourceLink(s.url,s.title+' · '+s.page)}</div>`)}</div>
  </details>
  <details><summary>${t('Ask the WhatsApp agent','اسأل وكيل واتساب')}</summary>
    <p>${t('Examples only. Replace the figures. Omit CTH if unknown. Values sent in chat stay in the exporter’s chat history. The private forms here do not add messages or edit the shipment.',
       'أمثلة فقط. استبدل الأرقام واحذف تغيّر البند إذا لم يتأكد. تُحفظ الرسائل في محادثة المصدّر. لا تضيف النماذج الخاصة هنا رسائل ولا تعدّل الشحنة.')}</p>
    <p dir="auto"><code>${t('Origin test ID ','اختبار المنشأ ID ')}${x.national.code} ${x.national.as_of} ${t('FOB 100000 VNM 60000 CTH yes','FOB 100000 مواد غير منشأة 60000 تغير البند نعم')}</code></p>
    ${x.national.indonesia.law.comparison.available&&h`<p dir="auto"><code>${t('Value test ID ','اختبار المنشأ ID ')}${x.national.code} ${x.national.as_of} ${t('customs AED 120000','القيمة الجمركية درهم 120000')}</code></p>`}
  </details>
 </details>`
}
export function generalResult(data){
 const c=data.content
 return h`<div class="m-gap">
   <strong>${t('General formula only','المعادلة العامة فقط')} · ${bdi(data.code)} · ${bdi(data.date)}</strong>
   <p>${bdi(c.basis+' · '+c.displayed_pct+'%')} · ${t('Required','المطلوب')} ${bdi(pct(c.required_pct))}</p>
   <p>${t('Non-originating limit','حد المواد غير المنشئة')} ${aed(c.limit_aed)} ·
    ${c.within?t('Within limit · room','ضمن الحد · الهامش'):t('Over by','تجاوز بقيمة')} ${aed(c.within?c.room_aed:c.excess_aed)}</p>
   <p>${t('Four-digit change as declared','تغيّر البند حسب التصريح')} ·
     ${!data.shift?t('Unknown','غير معروف'):data.shift.within?t('Yes','نعم'):t('No','لا')}</p>
   <p>${t(...data.summary)}</p>
 </div>`
}
