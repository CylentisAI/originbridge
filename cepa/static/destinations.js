import {h,t,rtl,pct,num,aed,kv,details,tag,sourceLink,note} from './ui.js'

// Same ordering as the original exporter models. The final six are watchlist entries.
export const markets='IN AU TR ID KR MY VN CL NZ JO RS MU CR GE KH AZ UA IL EAEU CD'.split(' ')
export const watch='KE PH NG GA SL CF'.split(' ')
const locales=new Map()
export function destination(key){
 const iso=key?.replace(/^UAE-/,'')
 if(iso==='EAEU')return t('Kazakhstan · EAEU','كازاخستان · الاتحاد الاقتصادي الأوراسي')
 if(iso==='UNSET')return t('Select a destination','اختر الوجهة')
 if(!(markets.includes(iso)||watch.includes(iso)))return key
 const lang=rtl()?'ar':'en'
 if(!locales.has(lang))locales.set(lang,new Intl.DisplayNames([lang],{type:'region'}))
 return locales.get(lang).of(iso)
}

export function shipmentScope(n) {
 if(n?.exclusive_only&&n.shipment_scope==='full')return t('Originating inputs only · dated duty','مدخلات منشئة فقط · رسم مؤرخ')
 switch(n?.shipment_scope){
  case 'full':return t('Origin and dated duty','المنشأ والرسم المؤرّخ')
  case 'benchmark':return t('Origin and historical comparison','المنشأ ومقارنة تاريخية')
  case 'forecast':return t('Origin and duty forecast','المنشأ وتوقع الرسوم')
  case 'origin_only':return t('Origin only · no duty estimate','المنشأ فقط · دون تقدير للرسم')
  default:return t('Shipment needs review','تجب مراجعة الشحنة')
 }
}
export function nationalReading(r){
 if(!r)return ''
 const paired=r.general_comparison_supported
 const calc=paired?r.comparison?.general:r.comparison
 const tr=pair=>pair[rtl()?1:0]
 const link=r.link+'&lang='+document.documentElement.lang
 const description=r.pending?t('Watchlist','قيد المتابعة'):
   r.exact?t('Exact schedule entry','بند مطابق في الجدول'):t('Check classification','راجع التصنيف')
 const label=r.general_comparison_supported?t('Dated comparison','مقارنة بتاريخ محدد'):
    r.state==='screen'?t('Conditional shipment screen','فحص مشروط للشحنة'):
    r.comparison_supported?t('Conditional schedule comparison','مقارنة مشروطة بالجدول'):
    r.state==='rate_only'?t('Conditional rate only','المعدل المشروط فقط'):t('Review required','تجب المراجعة')
 return h`<section data-national="${r.state}">
    <h4>${destination(r.corridor)} · <bdi dir="ltr">${r.display_code||r.code}</bdi></h4>
    <div class="picks">${tag(description)} ${tag(r.shipment_scope&&r.shipment_scope!=='held'?shipmentScope(r):label)}</div>
    <p>${tr(r.next)}</p>
    ${r.shipment_notice&&note(tr(r.shipment_notice))}
    ${r.jordan&&note(tr(r.jordan.note))}
    ${r.label&&h`<p dir="auto">${r.label}</p>`}
    ${r.candidate_count>0&&!r.exact&&h`<p>${t(num(r.candidate_count)+' possible national codes. Confirm the exact item before using a rate.',
        num(r.candidate_count)+' من الرموز المحتملة. أكد البند قبل استخدام النسبة.')}</p>`}
    ${r.vietnam&&h`${kv([
       [t('CEPA table','جدول الاتفاقية'),r.vietnam.term==='*'?'*':pct(r.vietnam.term==null?null:Number(r.vietnam.term))],
       [t('General table','الجدول العام'),pct(r.vietnam.general.term_pct)],
       ...(calc?[[t('Difference before other charges','الفرق قبل الرسوم الأخرى'),aed(calc.difference_aed)]]:[])])}
       ${importGuidance(r)}`}
    ${!r.vietnam&&(paired||r.comparison_supported||r.state==='rate_only'||r.state==='rule_review')&&kv([
      [comparisonLabel(r,t('Reference rate','المعدل المرجعي')),pct(paired?r.general_pct:r.base_pct)],
      [t('Rate if qualifying','المعدل عند الاستيفاء'),pct(r.preference_pct)],
      ...(calc&&calc.difference_aed!=null?[[t('Difference before other charges','الفرق قبل الرسوم الأخرى'),aed(calc.difference_aed)]]:[])])}
    ${calc&&!paired&&!r.vietnam&&h`<p class="micro">${t('Historical reference where shown. Verify the ordinary duty, product rule and evidence before pricing.',
     'المعدل المرجعي تاريخي عند عرضه. تحقق من الرسم العادي وقاعدة المنتج والأدلة قبل التسعير.')}</p>`}
    ${importFacts(r)}
    ${r.quota&&sourceLink(r.quota.url,t('Check quota conditions','راجع شروط الحصة'))}
    ${r.caution&&h`<p class="micro" dir="auto">${r.caution}</p>`}
    ${r.portal_candidates?.some(x=>x.potential_conflict)&&note(t('An undated customs display may differ from the agreement. Verify the current item and duty.',
     'قد يختلف عرض الجمارك غير المؤرخ عن الاتفاقية. تحقق من البند والرسم الحاليين.'),'warm')}
    ${r.rule_note&&details(t('Origin rule','قاعدة المنشأ'),h`<p dir="auto">${r.rule_note}</p>`)}
    <div class="actions"><a class="btn" href="${link}">${t('View lines and sources','عرض البنود والمصادر')}</a></div>
   </section>`
}

export function importResult(v){
 const result=v.evidence?.import_screen
 if(!result)return ''
 const status=row=>row.passed?t('Meets the calculation','مستوفٍ للحساب'):t('Unmet or incomplete','غير مستوفٍ أو ناقص')
 return h`<h4>${t('Australian implementation','التطبيق الأسترالي')}</h4>
   ${kv([[t('Import calculation','حساب الاستيراد'),status(result.domestic)],
     [t('Treaty calculation','حساب الاتفاقية'),status(result.treaty)]])}
   <p>${t('The domestic check uses Australian customs value or ex-works price, including the tariff shift tolerance. FOB remains a separate treaty reference.',
     'يعتمد الفحص المحلي على القيمة الجمركية الأسترالية أو سعر المصنع، بما في ذلك سماح تغيّر البند. وتبقى قيمة FOB مرجعاً مستقلاً للاتفاقية.')}</p>
   ${result.decision_differs&&note(t('The two calculations disagree. Reconcile the values before relying on either result.',
     'اختلفت نتيجة الحسابين. راجع القيم قبل الاعتماد على أي منهما.'),'warm')}
   ${result.missing_customs_value&&note(t('Customs value was not supplied. Only independent routes can support the domestic test.',
     'لم تُقدّم القيمة الجمركية. لا يعتمد الفحص المحلي إلا على طرق أخرى مستقلة.'),'warm')}`
}


export function comparisonLabel(n, fallback){
 const p=n?.import_duty
 if(!p&&n?.general_comparison_supported)return t('Dated ordinary duty','الرسم العادي المؤرّخ')
 if(!p&&n?.shipment_scope==='benchmark')return t('Historical treaty base','أساس الاتفاقية التاريخي')
 if(!p&&n?.shipment_scope==='forecast')return t('Last verified ordinary rate','آخر نسبة عادية موثّقة')
 if(!p)return fallback
 if(n.country==='AU')return p.forecast?t('Last general rate','آخر رسم عام'):t('Australian general duty','الرسم العام الأسترالي')
 if(n.country==='IN')return p.general_verified?t('Ordinary basic duty','الرسم الأساسي العادي'):
    p.comparison_label==='Historical effective rate in Annex 2A'?t('Annex reference · historical','مرجع الملحق التاريخي'):fallback
 return fallback
}

export function importGuidance(n){
 return (n?.guidance||[]).map(pair=>h`<p class="micro" dir="auto">${pair[rtl()?1:0]}</p>`)
}

function levy(note){
 const s=note?.sws
 if(!s)return ''
 const labels={
   waived:t('Class exemption listed','إعفاء مدرج للفئة'),
   conditional:t('Check the conditions','تحقق من الشروط'),
   unmatched:t('No class match','لم تطابق فئة'),
   review:t('Review required','يلزم التحقق')
 }
 const prior=s.last_observation
 return h`<details class="import-notice" data-sws="${s.state}" ${['conditional','waived'].includes(s.state)&&h`open`}>
   <summary>${t('Social welfare surcharge','رسم الرعاية الاجتماعية')} · ${labels[s.state]}</summary>
   <p><bdi dir="ltr">11/2018${s.serial?' · № '+s.serial:''}${s.prefix?' · HS '+s.prefix:''}</bdi></p>
   ${s.reviewed_from&&h`<p>${t('Period checked','الفترة المراجعة')} · <bdi dir="ltr">${s.reviewed_from} – ${s.reviewed_through}</bdi></p>`}
   ${s.condition&&h`<p dir="auto">${t(s.condition,s.condition_ar||s.condition)}</p>`}
   ${s.supplements?.map(r=>h`<p dir="auto"><bdi>${r.serial}</bdi> · ${t(r.condition,r.condition_ar||r.condition)}</p>`)}
   ${prior&&h`<p>${t('Last observation','آخر رصد')} · <bdi dir="ltr">${prior.as_of}</bdi> · ${labels[prior.state]}</p>`}
   ${note.sws_exempt_from&&h`<p>${t('Also check the exemption recorded from','راجع الإعفاء المسجل من')} <bdi>${note.sws_exempt_from}</bdi></p>`}
   <p>${t('The statutory 10% applies to eligible duties and other covered charges. Confirm the actual amount and exemptions separately. The tariff table shows basic duty. Any shipment surcharge is a separate assumption.',
           'يُحسب الرسم القانوني بنسبة 10٪ من مجموع الرسوم المشمولة. أكد المبلغ الفعلي والإعفاءات على حدة. يعرض جدول التعرفة الرسم الأساسي. رسم الشحنة الإضافي افتراض مستقل.')}</p>
   ${s.sources.map(r=>h`<div>${sourceLink(r.url,r.label)}</div>`)}
 </details>`
}
export function importFacts(n){
 const note=n?.import_duty
 if(!note)return ''
 return h`<div class="import-facts">
   ${importGuidance(n)}
   ${note.description&&h`<p dir="auto">${note.description}</p>`}
   ${note.annex?.effective&&h`<p dir="auto">${t('Annex 2A · historical effective rate','الملحق 2أ · الرسم الفعلي التاريخي')} · <bdi dir="ltr">${note.annex.effective}${/^\d+(\.\d+)?$/.test(note.annex.effective)?'%':''}</bdi></p>`}
   ${n.country==='AU'&&h`<p>${t('Agreement base','أساس الاتفاقية')} · <bdi dir="ltr">${note.annex_base_text||pct(n.annex_base_pct)}</bdi></p>`}
   ${note.ordinary&&h`<p>${note.ordinary.category==='statutory_reference'?t('Historical statutory check','مرجع قانوني تاريخي'):t('Ordinary duty source','مصدر الرسم العادي')} · <bdi dir="ltr">${note.ordinary.reference_date} ${note.ordinary.standard_text}</bdi></p>
    <p dir="auto">${note.ordinary.reason}</p>`}
   ${note.correction&&h`<small>${t('Rechecked against the original cells. Earlier extraction','أُعيد فحص الخانات الأصلية. الاستخراج السابق')} · ${note.correction.original[2]}</small>`}
   ${(note.notices||[]).map(row=>h`<details class="import-notice" ${(row.table==='III'||row.amendment)&&h`open`}>
     <summary><bdi dir="ltr">${row.source} · ${row.table} · № ${row.serial} · ${row.effective}</bdi></summary>
     ${row.description&&h`<p dir="auto">${row.description}</p>`}
     ${row.table==='I'&&h`<p>${t('Listed basic duty','الرسم الأساسي المدرج')} · <bdi>${row.bcd}%</bdi></p>`}
     ${(row.options||[]).map(option=>h`<p dir="ltr">${option.description}</p>
        <p dir="ltr">BCD ${option.bcd} · AIDC ${option.aidc} · p. ${option.page}</p>`)}
     ${row.table==='III'&&h`<p>${t('Quota entry','بند الحصة')} ${row.pool} · ${t('Conditions','الشروط')} ${row.condition}</p>
        <p dir="ltr">${row.pool_codes.join(' · ')}</p>
        <p>${t('The quantity is shared within the entry. A published ceiling does not establish an importer’s balance.',
           'الكمية مشتركة ضمن البند. لا يثبت السقف المنشور الرصيد المتاح للمستورد.')}</p>`}
     ${sourceLink(row.ref.url,row.ref.label)}
     ${row.amendment&&h`<br>${sourceLink(row.amendment.url,row.amendment.label)}`}
    </details>`)}
   ${levy(note)}
   ${note.schedule16&&h`<details><summary>${t('Australia · Schedule 16','أستراليا · الجدول 16')} · ${note.schedule16.item}</summary>
    ${note.schedule16.rates.map(line=>h`<p dir="ltr">${line}</p>`)}
    <p>${t('Read against the indexed charges in force on entry.','راجع الرسوم المعدلة النافذة عند الاستيراد.')}</p>
    </details>`}
 </div>`
}


// A passing origin screen does not establish today's ordinary duty. Keep that
// distinction visible on each commercial figure, even in the compact views.
export function basisTitle(code){
 switch(code){
  case 'dated':return t('Dated duty comparison','مقارنة رسوم مؤرخة')
  case 'historical':return t('Historical comparison','مقارنة تاريخية')
  case 'forecast':return t('Forecast using last evidence','توقع وفق آخر الأدلة')
  default:return t('Review required','تجب المراجعة')
 }
}

export function comparisonBasis(n){
 if(n?.comparison_basis)return basisTitle(n.comparison_basis)
 const p=n?.import_duty
 if(!n?.comparison_supported||p?.issue)return t('Review required','تجب المراجعة')
 if(p?.forecast)return t('Forecast using last evidence','توقع وفق آخر الأدلة')
 if(p?.general_verified&&p?.preference_checked)return t('Dated duty comparison','مقارنة رسوم مؤرخة')
 return t('Historical comparison','مقارنة تاريخية')
}
