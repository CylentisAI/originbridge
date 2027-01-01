// Each publication keeps its own language, units and reference date.
// These views consume server decisions. No rate is inferred from a label.
import {h,t,rtl,num,pct,sourceLink} from '../ui.js'

import {cambodia} from './cambodia.js'
const loc=x=>Array.isArray(x)?x[rtl()?1:0]||'':x||''
const txt=x=>loc(x?.summary||x)
const rate=x=>x!=null&&/^\d+(?:[.]\d+)?$/.test(String(x))?String(x)+'%':x
const ltr=x=>h`<bdi dir="ltr">${x??'—'}</bdi>`
const metric=(name,value)=>h`<div><dt>${name}</dt><dd>${value}</dd></div>`
const detail=(name,x)=>h`<details><summary>${name}</summary>${x}</details>`
const ref=(s,name)=>s?.url&&sourceLink(s.url,name||s.title+(s.page?' · '+s.page:'')+(s.row?' · '+s.row:''))
const codeButton=(code,label=code)=>h`<button type="button" data-code="${code}">${label}</button>`
const registered=n=>n.cambodia||n.israel||n.mauritius||n.ukraine||n.eaeu||n.azerbaijan||n.dr_congo||n.turkiye||n.malaysia||n.korea||n.georgia||n.costa_rica
export function hasPublication(n){return !!registered(n)}
export function publicationStats(n){
 const cr=n.costa_rica_coverage,kr=n.korea_coverage,ge=n.georgia_coverage,my=n.malaysia_coverage
 const stat=(en,ar,x)=>x!=null&&metric(t(en,ar),num(x))
 const az=n.azerbaijan_coverage,cd=n.dr_congo_coverage,tr=n.turkiye_coverage
 const ee=n.eaeu_coverage,il=n.israel_coverage,ua=n.ukraine_coverage,mu=n.mauritius_coverage
 if(n.cambodia_coverage){
    const kh=n.cambodia_coverage
    return [stat('Dated ordinary rows','بنود الرسوم العادية المؤرخة',kh.ordinary_lines),stat('Customs matches','مطابقات الجمارك',kh.ordinary_overlap),
      stat('Annual cells checked','خانات سنوية متحقق منها',kh.annual_cells),stat('Exception rows','بنود الاستثناء',kh.psr_entries)]
 }
 if(il)return [stat('National rows','البنود المحلية',il.national),stat('Shared codes','الرموز المشتركة',il.shared_codes),
    stat('Product rules','قواعد المنتجات',il.origin_rows)]
 if(ua)return [stat('Ukrainian tariff lines','بنود التعرفة الأوكرانية',ua.distinct_codes),
     stat('Annual cells checked','خانات سنوية متحقق منها',ua.annual_cells),stat('Product rules','قواعد المنتجات',ua.psr_entries)]
 if(mu)return [stat('Integrated tariff lines','البنود المتكاملة',mu.statutory_paths),
     stat('Shared codes','الرموز المشتركة',mu.ordinary_overlap),stat('Product rules','قواعد المنتجات',mu.psr_entries)]
 if(ee)return [stat('Common tariff','التعرفة المشتركة',ee.statutory_paths),stat('Kazakhstan WTO items','بنود كازاخستان',ee.wto),
    stat('Quota pools','الحصص',ee.annual_pools)]
 if(az)return [stat('Domestic tariff items','بنود محلية',az.national),stat('Shared codes','رموز مشتركة',az.shared_codes)]
 if(cd)return [stat('Ordinary matches','مطابقات التعرفة العادية',cd.ordinary_overlap),stat('Product rules','قواعد المنتجات',cd.psr_entries)]
 if(tr)return [stat('Current GTİP items','بنود GTİP الحالية',tr.distinct_codes),stat('Additional duty rows','صفوف الرسوم الإضافية',tr.additional),
      stat('Tariff quota pools','الحصص التعريفية المشتركة',tr.tariff_pools)]
 if(cr)return [stat('Treaty lines reconciled','بنود الاتفاقية المطابقة',cr.cross_checked),
   stat('TICA references','مراجع TICA',cr.filing_items),stat('Movements checked','تعديلات مفحوصة',cr.movements)]
 if(ge)return [stat('Domestic tariff items','بنود محلية',ge.national),stat('Shared codes','رموز مشتركة',ge.shared_codes),
    stat('Statutory exemptions','إعفاءات قانونية',ge.code_exemptions)]
 if(my)return [stat('Rules indexed','القواعد المفهرسة',my.psr_entries),stat('Ordinary items only','بنود عادية فقط',my.ordinary_only)]
 if(kr)return [stat('Schedules by scope','جداول حسب النطاق',kr.statutory_paths),stat('Rules indexed','القواعد المفهرسة',kr.psr_entries)]
 return ''
}
const dated=(x,y)=>h`<span>${ltr(x)}${y&&h` – ${ltr(y)}`}</span>`
function references(v,more=[]){
 const unique=new Map()
 for(const s of [...v.sources,...(v.psr?.sources||[]),...more]){
   if(s?.url&&!unique.has(s.url))unique.set(s.url,s)
 }
 return detail(t('Open the source pages','افتح صفحات المصادر'),h`<div class="m-biblio">
    ${[...unique.values()].map(s=>h`<div>${ref(s)}</div>`)}</div>`)
}
function origin(v){
 const p=v.psr
 if(!p)return ''
 const notes=[p.valuation,p.tolerance_note,p.assumptions,...(p.exceptions||[])].map(txt).filter(s=>typeof s==='string'&&s)
 return h`<div class="m-clause">
   <strong>${t('Origin test','اختبار المنشأ')} · ${ltr(p.key)}</strong>
   <p>${txt(p.summary)}</p>
   ${p.weight_tolerance&&h`<p>${t('Weight and value are separate alternatives at ','الوزن والقيمة بديلان منفصلان بنسبة ')}${ltr(p.weight_tolerance+'%')}.</p>`}
   ${notes.length>0&&detail(t('Value and processing conditions','شروط القيمة والمعالجة'),notes.map(s=>h`<p>${s}</p>`))}
 </div>`
}
function language(v){
 if(!v.headings?.length)return ''
 return detail(t('Read the classification tree','تصفّح تسلسل التصنيف'),
    v.headings.map(x=>h`<p dir="auto">${ltr(x.key)} · ${x.label}</p>`))
}
function period(v){
 const s=v.statutory
 return v.date_in_scope&&s?.start&&h`<p>${t('Tariff period checked','فترة التحقق من التعرفة')} · ${dated(s.start,s.through)}</p>`
}
function malaysia(v){
 const a=v.commitment,s=v.statutory,p=v.pair
 const forms=v.formalities||[]
 return h`<section class="m-authority" data-reader="MY">
   <h3>${t('Malaysia Customs','جمارك ماليزيا')}</h3>${period(v)}
   ${(a||s)&&h`<dl class="m-data">
     ${a&&metric(t('Printed CEPA column','عمود الاتفاقية المطبوع')+' · '+a.period,ltr(rate(a.printed_term)))}
     ${s?.general&&metric(t('Ordinary duty','الرسم العادي'),ltr(rate(s.general.raw)))}
     ${(a?.unit||s?.unit)&&metric(t('Unit','الوحدة'),ltr(a?.unit||s.unit))}
   </dl>`}
   ${p?.lower_applied_mfn&&h`<p class="m-warning">${t('Use the lower ordinary rate. The scheduled margin is no longer available.',
      'تطبّق النسبة العادية الأقل. لم يعد الفرق المجدول متاحاً.')}</p>`}
   ${s?.label&&a?.label!==s.label&&h`<p dir="auto">${s.label}</p>`}
   ${language(v)}${origin(v)}
   ${forms.length>0&&detail(t('Before filing','قبل تقديم البيان'),forms.map(x=>h`<p>${txt(x)}</p>`))}
   ${references(v,forms.flatMap(x=>x.sources||[]))}
 </section>`
}
function georgia(v){
 const s=v.statutory,a=v.treaty,b=v.national
 return h`<section class="m-authority" data-reader="GE">
    <h3>${t('Georgia · import tax','جورجيا · ضريبة الاستيراد')}</h3>${period(v)}
    ${b&&h`<p dir="ltr" lang="ka">${b.label_ka}</p>`}
    ${s&&h`<dl class="m-data">
      ${a&&metric(t('Treaty base','أساس الاتفاقية'),ltr(rate(a.base_raw)))}
      ${s.listed_charge&&metric(t('Article 197','المادة 197'),ltr(s.listed_charge))}
      ${s.exempt&&metric(t('Article 199 exemption','إعفاء المادة 199'),ltr(pct(s.general_pct)))}
     </dl>`}
    ${s?.exempt&&h`<p>${t('The exemption removes the ordinary duty even without a CEPA claim.',
       'يعفي النص القانوني الرسم العادي حتى دون المطالبة بموجب الاتفاقية.')}</p>`}
    ${v.scope_confirmation&&h`<p class="m-warning">${t('Confirm current classification and scope before relying on this comparison.',
        'أكد التصنيف والنطاق الحاليين قبل الاعتماد على هذه المقارنة.')}</p>`}
    ${a&&!v.date_in_scope&&a.scheduled_pct!=null&&h`<p>${t('Published concession only','التنازل المنشور فقط')} · ${ltr(pct(a.scheduled_pct))}</p>`}
    ${origin(v)}
    ${v.proof?.submit&&detail(t('Filing evidence','إثباتات التقديم'),h`<p>${txt(v.proof.submit)}</p>`)}
    ${references(v,v.proof?.sources||[])}
 </section>`
}
function korea(v){
 const s=v.statutory,a=v.treaty,b=v.classification
 return h`<section class="m-authority" data-reader="KR">
   <h3>${t('Korea · HSK and implementing decree','كوريا · رمز HSK والمرسوم التنفيذي')}</h3>${period(v)}
   ${b&&h`<p dir="ltr" lang="ko">${b.ko}</p><p dir="ltr" lang="en">${b.en}</p>`}
   ${a&&h`<dl class="m-data">
     ${metric(t('Treaty base','أساس الاتفاقية')+' · '+a.base_year,ltr(rate(a.base_raw)))}
     ${a.scheduled_pct!=null&&metric(t('Scheduled rate','النسبة المجدولة'),ltr(pct(a.scheduled_pct)))}
     ${s?.general&&metric(t('Customs column','عمود الجمارك')+' · '+s.general.tag,ltr(rate(s.general.raw)))}
   </dl>`}
   ${v.quota?.map(q=>h`<p class="m-warning">${ref(q.source,t('Check quota and scope','تحقق من الحصة والنطاق'))} · ${dated(q.start,q.through)}</p>`)}
   ${v.commitments?.length>1&&detail(t('Treaty subdivisions','تقسيمات الاتفاقية'),v.commitments.map(c=>h`<div class="m-clause">
      <p dir="auto">${c.label}</p>${ltr(rate(c.base_raw))} · ${ltr(c.category)} · ${ref(c.source)}</div>`))}
   ${s?.ae?.length>0&&detail(t('Statutory CEPA rows','بنود الاتفاقية في المرسوم'),s.ae.map(z=>h`<div class="m-clause">
      <p dir="ltr" lang="ko">${z.label}</p><p>${ltr(rate(z.raw))} · ${ref(z.source)}</p>
      <p dir="ltr">${z.years.map((cell,j)=>h`<span class="m-tag">${2026+j}${j===9?'+':''} · ${cell}</span>`)}</p></div>`))}
   ${s?.ordinary?.length>0&&detail(t('Ordinary duty columns','أعمدة الرسوم العادية'),s.ordinary.map(z=>h`<p>
      ${ltr(z.tag)} · ${ltr(rate(z.raw))} · ${dated(z.start,z.through)} ${ref(z.source)}</p>`))}
   ${language(v)}${origin(v)}${references(v)}
 </section>`
}

const meaning={
 historical:['2022 reference','مرجع 2022'],duplicate:['Repeated in 2022','مكرر في 2022'],
 introduced:['Added','تمت الإضافة'],amended:['Amended','معدّل'],withdrawn:['Withdrawn','ملغى'],
 unmarked:['Action unspecified','التعديل غير محدد'],forthcoming:['Later notice','قرار لاحق'],
 technical:['Technical note','ملاحظة فنية'],will_close:['Scheduled for removal','إلغاء مرتقب'],
 conflict:['Check conflicting instructions','تحقق من التعليمات المتعارضة']
}
function filing(v){
 const f=v.filing
 if(!f)return ''
 const r=f.change
 return h`<div class="m-clause">
   <strong>${txt(meaning[f.state])} · ${ref(f.source)}</strong>
   ${r&&h`<p>${r.business_days?t('Calculated date','التاريخ المحسوب'):t('Notice date of effect','تاريخ نفاذ القرار')} · ${ltr(r.starts)}</p>
     ${r.business_days&&h`<small>${t('Check local business days and the TICA update.','تحقّق من أيام العمل المحلية وتحديث TICA.')}</small>`}
     ${['introduced','amended','unmarked'].includes(f.state)&&h`<dl class="m-data">
       ${metric('DAI',ltr(r.dai==null?'—':r.dai+'%'))}
       ${metric('Ley 6946',ltr(r.levy==null?'—':r.levy+'%'))}
       ${metric('EAU',ltr(r.uae==null?'—':r.uae+'%'))}
       ${metric(t('VAT · separate','القيمة المضافة · منفصلة'),ltr(r.vat==null?'—':r.vat+'%'))}
       ${metric('NT',ltr(r.notes))}
     </dl>`}`}
   ${f.technical.map(z=>h`<p dir="ltr" lang="es">${z.note} · ${z.starts} ${ref(z.source)}</p>`)}
   ${v.technical_status==='suspended'&&h`<p>${t('Three technical notes are suspended to 31 December 2026 inclusive. Recheck for January imports.',
      'تعليق ثلاث ملاحظات فنية حتى 31 ديسمبر 2026 شاملاً. تحقق لواردات يناير.')}</p>`}
   ${v.technical_status==='restored'&&h`<p>${t('Technical notes 0369, 0370 and 0387 resume on 1 January 2027.',
      'تعود الملاحظات الفنية 0369 و0370 و0387 في 1 يناير 2027.')}</p>`}
   ${f.history.length>0&&detail(t('Earlier workbook · 2022','جدول سابق · 2022'),h`
       ${f.history.map(x=>h`<p dir="ltr" lang="es">${x.row} · ${x.label} · DAI ${x.dai??'—'} · Ley 6946 ${x.levy??'—'} · IVA ${x.vat??'—'}</p>`)}
       <p>${t('Historical percentages only. A dash means the cell was blank.','نسب تاريخية فقط. الشرطة تشير إلى خانة فارغة.')}</p>`)}
 </div>`
}
function costaRica(v){
 const a=v.treaty
 return h`<section class="m-authority" data-reader="CR">
   <h3>${t('Costa Rica · treaty and TICA','كوستاريكا · الاتفاقية ونظام TICA')}</h3>
   ${a&&h`<p dir="ltr" lang="es">${v.treaty_code} · ${a.label} · ${a.category}</p>`}
   ${a&&v.filing&&h`<div class="m-samples">${codeButton(v.treaty_code,t('Open the 10-digit treaty line','افتح بند الاتفاقية من 10 خانات'))}</div>`}
   ${filing(v)}
   ${v.candidates.length>0&&detail(t('Check related TICA items','تحقّق من بنود TICA ذات الصلة')+' · '+v.candidates.length,h`
    <p>${t('Historical rows and selected changes. Confirm the product and current suffix. No code is chosen for you.',
       'بنود تاريخية وتعديلات محددة. تحقق من المنتج واللاحقة الحالية. لم يتم اختيار أي رمز تلقائياً.')}</p>
    ${v.candidates.map(x=>h`<div class="m-samples">${codeButton(x.code,ltr(x.code))}
     <span>${txt(meaning[x.state])}</span><span dir="ltr" lang="es">${x.label}</span></div>`)}`)}
   ${language(v)}${origin(v)}
   ${v.psr?.kind==='scope'&&v.psr.alternatives.map(x=>h`<p dir="ltr">${x.key} · ${x.title} · ${x.rule} ${x.alternative||''}</p>`)}
   ${detail(t('Evidence for a qualifying declaration','إثباتات التصريح المؤهل'),h`
      <p>${t('Check an English proof valid for one year. Send one document per declaration. Confirm authorisation for an invoice declaration. Keep the original electronic record.',
      'تحقق من إثبات باللغة الإنجليزية صالح لعام. استخدم وثيقة واحدة لكل بيان. أكد تفويض إقرار الفاتورة واحتفظ بالأصل الإلكتروني.')}</p>
      <dl class="m-data">${['C13','C14','C15'].map(k=>metric(k,ltr(v.declaration[k])))}</dl>
      <p>${ltr('G5 · 0432')} ${t('certificate or','شهادة أو')} ${ltr('0433')} ${t('invoice declaration','إقرار الفاتورة')}</p>
      ${ref(v.formalities[0])}`)}
   ${references(v,v.formalities)}
 </section>`
}
function proof(v){
 return v.proof?.summary&&detail(t('Filing evidence','إثباتات التقديم'),h`<p>${txt(v.proof)}</p>`)
}
function azerbaijan(v){
 const a=v.treaty,s=v.statutory,b=v.national
 const tree=b?.parents||a?.parents||[]
 return h`<section class="m-authority" data-reader="AZ">
   <h3>${t('Azerbaijan · Decision 500','أذربيجان · القرار 500')}</h3>${period(v)}
   ${b&&h`<p>${ref(b.source,t('Table','الجدول')+' '+b.table+' · '+t('row','الصف')+' '+b.row)}</p>
    <p dir="ltr" lang="az">${b.label_az}</p>`}
   ${tree.length>0&&detail(t('Read the classification tree','تصفّح تسلسل التصنيف'),
      tree.map(([k,label])=>h`<p dir="ltr" lang="az">${k} · ${label}</p>`))}
   ${(a||s)&&h`<dl class="m-data">
    ${a&&metric(t('Treaty base','أساس الاتفاقية')+' · '+a.reference_date,ltr(rate(a.base_raw)))}
    ${s?.printed&&metric(t('Published duty cell','خانة الرسم المنشورة'),ltr(rate(v.date_in_scope?s.raw:s.printed)))}
    ${v.date_in_scope&&s?.annotation_end&&metric(t('Temporary provision ends','انتهاء الحكم المؤقت'),ltr(s.annotation_end))}
    ${s?.changes?.length>0&&metric(t('Amending decision','قرار التعديل'),ltr(s.changes.join(' · ')))}
   </dl>`}
   ${v.controls.includes('truncated')&&h`<p class="m-warning">${t('The published description is clipped. Check the complete legal wording.','الوصف المطبوع مبتور. تحقق من النص القانوني الكامل.')}</p>`}
   ${v.scope_confirmation&&h`<p>${t('Confirm the current product scope before using this item.','أكد نطاق المنتج قبل استخدام البند.')}</p>`}
   ${origin(v)}${proof(v)}${references(v,v.proof?.sources||[])}
 </section>`
}
function drCongo(v){
 const a=v.treaty,s=v.statutory,g=s?.general
 return h`<section class="m-authority" data-reader="CD">
    <h3>${t('DR Congo · import duty','الكونغو الديمقراطية · رسوم الاستيراد')}</h3>
    ${a&&h`<p>${ref(a.source,t('Annex 2A','الملحق 2A')+' · '+a.source.page)} · ${ltr(a.category_cell+' + '+a.duration_cell)}</p>
    ${a.print_clipped&&h`<p class="muted">${t('The printed description is clipped. Verify the goods with DGDA.','الوصف المطبوع مبتور. تحقق من المنتج مع DGDA.')}</p>`}
    ${['A5','B10'].includes(a.category)&&h`<p>${t('Year 1 is confirmed from 30 October through 31 December 2026. Confirm the next cutover.',
       'السنة الأولى مؤكدة من 30 أكتوبر إلى 31 ديسمبر 2026. تحقق من موعد التغيير التالي.')}</p>`}
    ${a.annual_pct?.some(val=>val!=null)&&detail(t('Printed annual rates','النسب السنوية المطبوعة'),
        h`<dl class="m-data">${a.annual_pct.map((p,i)=>metric(t('Year','السنة')+' '+(i+1),ltr(pct(p))))}</dl>`)}
    `}
    ${g&&h`<dl class="m-data">
      ${a?.base_pct!=null&&metric(t('Treaty base','أساس الاتفاقية')+' · '+a.base_on,ltr(pct(a.base_pct)))}
      ${metric(t('Ordinary tariff reference','مرجع التعرفة العادية'),ltr(g.selector))}
      ${g.pct!=null&&metric(t('Printed ordinary rate','النسبة العادية المطبوعة'),ltr(pct(g.pct)))}
    </dl>
    ${period(v)}
    ${g.scope!=='line'&&h`<p>${t('Check the parent provision and all exceptions against this item.',
       'راجع البند الأعلى وكل استثناءاته لهذا الرمز.')}</p>`}`}
    ${!a&&v.psr&&h`<p class="m-warning">${t('An origin rule alone does not establish a tariff concession.',
       'لا تكفي قاعدة المنشأ وحدها لإثبات التخفيض الجمركي.')}</p>`}
    ${origin(v)}${proof(v)}${references(v,[...(s?.sources||[]),...(v.proof?.sources||[])])}
 </section>`
}
function turkiye(v){
 const m=v.main,x=v.additional,c=m?.component,q=v.tariff_quota,o=v.origin_quota
 const s=v.catalog?.label_tr||v.catalog?.label
 const forms=v.formalities||[]
 return h`<section class="m-authority" data-reader="TR">
    <h3>${t('Türkiye · import regime','تركيا · نظام الاستيراد')}</h3>
    ${s&&h`<p dir="ltr" lang="tr">${s}</p>`}${language(v)}
    ${v.date_in_scope&&m&&h`<p>${ref(m.source,t('List','القائمة')+' '+m.list+' · '+m.sheet+' · '+m.cell+' / '+m.normal_cell)}</p>
    <dl class="m-data">
      ${metric(t('Printed main term · UAE','البند الأساسي المطبوع · الإمارات'),ltr(m.precision?m.raw:rate(m.raw)))}
      ${m.notes&&metric(t('Main notes','الملاحظات'),ltr(m.notes))}
      ${c&&metric(t('Agricultural component','المكوّن الزراعي'),ltr(c.ae+' · '+c.unit))}
      ${x&&metric('İGV · '+x.cell,ltr(x.precision?x.ae:rate(x.ae)))}
      ${x?.notes&&metric(t('İGV notes','ملاحظات İGV'),ltr(x.notes))}
    </dl>
    ${x&&h`<p class="m-warning">${ref(x.source,'İGV · '+x.sheet+' · '+x.cell)} · ${t('Check the additional charge separately. It is excluded from the illustration.','تحقق من الرسم الإضافي بشكل منفصل. لم يُحتسب في المثال.')}</p>`}
    ${c&&h`<p>${t('Use the agricultural tables and net weight to check this component.','راجع الجداول الزراعية والوزن الصافي للتحقق من المكوّن.')}</p>`}`}
    ${(q||o)&&h`<div class="m-clause">
       ${q&&h`<p>${t('Tariff quota','الحصة التعريفية')} · ${ltr(q.group+' · '+num(q.tonnes)+' t · '+q.period)}</p>`}
       ${o&&h`<p>${t('Origin quota','حصة المنشأ')} · ${ltr(num(o.tonnes)+' t')} · ${t('Special proof required','يلزم إثبات خاص')}</p>`}
       <p>${t('Check each allocation separately with the importer. No remaining balance is assumed.','تحقق من كل تخصيص على حدة مع المستورد. لم نفترض وجود رصيد متاح.')}</p>
    </div>`}
    ${v.safeguards.map(x=>h`<p>${t('Safeguard','تدبير وقائي')} · ${ltr(x.label)}
      ${v.date_in_scope&&x.stage&&h` · ${ltr(x.stage.raw+' '+x.stage.unit)} · ${dated(x.stage.start,x.stage.through)}`}</p>`)}
    ${origin(v)}
    ${forms.length>0&&detail(t('Before filing','قبل تقديم البيان'),forms.map(x=>h`<p>${txt(x)}</p>`))}
    ${references(v,forms.flatMap(x=>x.sources||[]))}
 </section>`
}
function eaeu(v){
 const rate=term=>/^\d+(?:[,.]\d+)?$/.test(term)?String(term).replace(',','.')+'%':term
 const c=v.statutory,w=v.wto,p=v.pool,b=v.implementation,a=v.offers[0]
 return h`<section class="m-authority" data-reader="EAEU">
   <h3>${t('Kazakhstan · EAEU tariff','كازاخستان · تعرفة الاتحاد الأوراسي')}</h3>
   ${c&&h`<p dir="ltr" lang="ru">${c.label}</p>${language(v)}`}
   ${v.successors.length>0&&h`<div class="m-samples">${v.successors.map(k=>codeButton(k))}</div>`}
   ${v.issue==='special'&&h`<p class="m-warning">
     ${t('Check the importer’s special document and the actual bar, powder or other form.',
      'راجع وثيقة المستورد الخاصة والشكل الفعلي للمنتج من سبائك أو مسحوق أو غيرهما.')}</p>`}
   ${v.offers.length>1&&v.offers.map(s=>h`<p dir="ltr" lang="en">${ref(s.source,s.label)} · ${s.periods[0]}</p>`)}
   ${(a||c)&&h`<dl class="m-data">
     ${a&&metric(t('Treaty base · 2022','أساس الاتفاقية · 2022'),ltr(rate(a.base)))}
     ${c&&metric(t('CET · published term','التعرفة المشتركة المطبوعة'),ltr(rate(c.printed)))}
     ${c?.note?.applied&&metric(t('CET · temporary term','الرسم المؤقت للاتحاد'),ltr(rate(c.effective)))}
     ${w&&metric(t('WTO list · printed','قائمة المنظمة · المطبوع'),ltr(rate(w.printed)))}
   </dl>`}
   ${!c?.active&&c&&h`<p class="muted">${t('Check the import tariff for the selected date. The figures above are documentary references.',
       'راجع تعرفة الاستيراد في التاريخ المختار. الأرقام أعلاه مراجع منشورة.')}</p>`}
   ${c?.note&&h`<p>${ref(c.note.source, c.note.number+'C')} · ${c.note.scope==='RU'?
     t('Russia only','روسيا فقط'):h`${t('Through','حتى')} ${ltr(c.note.end)}`}</p>`}
   ${w&&h`<div class="m-clause">
     <strong>${t('Separate Kazakhstan route','مسار كازاخستان المنفصل')}</strong>
     ${w.note&&h`<p>${ref(w.sources.at(-1),t('Note','ملاحظة')+' '+w.note)} ·
       ${w.date_change.route==='cet'?t('Common tariff from','التعرفة المشتركة من'):t('Kazakhstan rate from','نسبة كازاخستان من')}
       ${ltr(w.date_change.when)}</p>`}
     <p>${w.date_in_scope?t('Check conditional release, end use and movement to other members. The two routes cannot be combined.',
       'تحقق من الإفراج المشروط والاستخدام والنقل إلى بقية الدول الأعضاء. لا يمكن الجمع بين المسارين.'):
       t('The printed alternative is unconfirmed for this date.','لم يتأكد تطبيق النسبة البديلة المطبوعة في هذا التاريخ.')}</p>
     ${v.wood_wording&&h`<p>${t('Confirm both dimensions in the wood descriptions.','تحقق من البعدين في وصفي الأخشاب.')}</p>`}
   </div>`}
   ${v.conditions.length>0&&detail(t('Documents for this classification','مستندات هذا التصنيف'),
     v.conditions.map(r=>h`<p>${ref(r.source,t('Note','ملاحظة')+' '+r.number)} · ${txt(r)}</p>`))}
   ${p&&h`<div class="m-clause">
     <strong>${t('Annual quota','حصة سنوية')} · ${ltr(p.tonnes.map(z=>num(z)).join(' / ')+' t')}</strong>
     <p>${p.tonnes.length>1?t('Year 1, year 2 and year 3 onward. ','السنة الأولى والثانية ثم الثالثة فصاعداً. '):''}
       ${t('0% on the licensed amount. MFN outside. Check the importing member’s allocation and available balance.',
       '0٪ على الكمية المرخّصة. يسري رسم الدولة الأولى بالرعاية خارجها. تأكد من حصة البلد المستورد والكمية المتبقية.')}</p>
     ${detail(num(p.codes.length)+' · '+t('Codes in the pool','رموز الحصة'),h`<p dir="ltr">${p.codes.join(' · ')}</p>`)}
   </div>`}
   ${a&&v.offers.length===1&&detail(t('Read the signed schedule','اقرأ الجدول الموقّع'),h`
     <p>${ref(a.source)} · ${ref(b.source)}</p>
     <dl class="m-data">${a.periods.map((term,i)=>metric(i===7?'2033+':i===0?'2026-10-06':String(2026+i),ltr(rate(term))))}</dl>
     ${!b.default&&v.period_index!=null&&h`<p>${t('Decision 113 · printed period','القرار 113 · الفترة المطبوعة')} · ${ltr(rate(b.selected))}</p>`}
     <p class="muted">${t('Signed columns alone do not establish eligibility or current charges.','أعمدة الاتفاقية وحدها لا تثبت الاستحقاق أو الرسوم الحالية.')}</p>`)}
   ${origin(v)}${proof(v)}${references(v,[...v.proof.sources,...v.headings.map(x=>x.source)])}
 </section>`
}
function ukraine(v){
 const a=v.commitment,s=v.statutory,view=v.outlook
 const printed=x=>/^\d+(?:[,.]\d+)?$/.test(x)?String(x).replace(',','.')+'%':x
 const forms=v.formalities||[]
 const option=x=>ltr(x.column+' · Y'+x.year+' · '+printed(x.raw))
 return h`<section class="m-authority" data-reader="UA">
   <h3>${t('Ukraine · Customs Tariff','أوكرانيا · التعرفة الجمركية')}</h3>
   ${a&&h`<p lang="uk" dir="ltr">${a.description_uk}</p>${language(v)}`}
   <dl class="m-data">
     ${s&&metric(t('Law 2697-IX · WTO column','القانون 2697-IX · عمود منظمة التجارة'),ltr(s.metric==='percent'?printed(s.raw):s.raw))}
     ${s&&metric(t('Checked through','تم التحقق حتى'),ltr(s.verified_through))}
     ${a&&metric(t('Annex 2A · row','الملحق 2A · الصف'),ltr(a.row+' · '+a.category))}
     ${a?.active_column&&metric(t('Applicable column','العمود المطبق'),ltr(a.active_column))}
   </dl>
   ${s&&h`<p>${ref(s.source,'пільгова · '+s.page)} · ${ref(a?.source,'Аркуш1 · '+a?.row)}
      ${a?.signed_source&&h` · ${ref(a.signed_source,t('Signed line','البند الموقّع'))}`}</p>`}
   ${view&&h`<p class="m-warning">${t('Projections only. Confirm the changeover and current tariff before quoting.',
      'توقعات فقط. أكّد موعد الانتقال والتعرفة الحالية قبل التسعير.')}</p>
     <dl class="m-data">
       ${metric(t('Calendar reading','حسب السنة الميلادية'),option(view.calendar))}
       ${metric(t('Anniversary reading','حسب ذكرى النفاذ'),option(view.anniversary))}
     </dl>`}
   ${a&&detail(t('Five signed columns','الأعمدة الخمسة الموقعة'),h`<dl class="m-data">
      ${a.periods.map((x,i)=>metric('Y'+(i+1)+' · '+String.fromCharCode(69+i),ltr(printed(x))))}</dl>`)}
   ${origin(v)}
   ${forms.length>0&&detail(t('Documents and conditions','المستندات والشروط'),forms.map(f=>h`<p>${ref(f.sources[0],f.articles)} · ${txt(f)}</p>`))}
   ${references(v,forms.flatMap(x=>x.sources))}
 </section>`
}
function israel(v){
 const a=v.treaty,b=v.national,s=v.statutory,p=s?.annual_pool,x=s?.amendment
 return h`<section class="m-authority" data-reader="IL">
   <h3>${t('Israel · Customs Book','إسرائيل · سجل الجمارك')}</h3>
   ${b&&h`<p>${ltr(b.full_code)} · <bdi dir="rtl" lang="he">${b.label_he}</bdi></p>
     ${b.parents?.length>0&&detail(t('Classification and units','التصنيف والوحدات'),h`
       ${b.parents.map(([k,en,,he])=>h`<p>${ltr(k)} · <bdi lang="he" dir="rtl">${he}</bdi> · <bdi lang="en" dir="ltr">${en}</bdi></p>`)}
       <p dir="ltr">${b.description} · ${b.unit}</p>`)}`}
   <dl class="m-data">
      ${b&&metric(t('Ordinary duty · publication','الرسم العادي · الإصدار'),h`<bdi lang="he" dir="rtl">${b.raw}</bdi>`)}
      ${a?.nominal_pct!=null&&metric(t('Treaty only','الاتفاقية فقط'),ltr((a.period||a.category)+' · '+pct(a.nominal_pct)))}
      ${s?.list&&metric(t('Schedule 19 · list','الجدول 19 · القائمة'),ltr(s.list))}
      ${s?.reduction_pct!=null&&metric(t('Reduction on duty','نسبة تخفيض الرسم'),ltr(pct(s.reduction_pct)))}
      ${b?.purchase_tax&&metric(t('Purchase tax · separate','ضريبة الشراء · منفصلة'),h`<bdi lang="he" dir="rtl">${b.purchase_tax}</bdi>`)}
      ${b?.duty_end&&metric(t('Duty end','نهاية الرسم'),ltr(b.duty_end))}
   </dl>
   ${b&&h`<p class="muted">${t('National tariff checked for','تم التحقق من التعرفة المحلية ليوم')} ${ltr(v.edition)}.
      ${t('Verify the slash digit and purchase tax with the importer.','راجع رقم التحقق بعد الشرطة المائلة وضريبة الشراء مع المستورد.')}</p>`}
   ${p&&h`<p class="m-warning">${ref(p.source,t('Annual pool','الحصة السنوية المشتركة'))} · ${ltr(num(p.amount)+' '+p.unit)}.
      ${t('Confirm the licence and remaining share.','تحقق من الرخصة والرصيد المتبقي.')}</p>`}
   ${x&&h`<p>${ref(x.source,t('Gazette','الجريدة الرسمية')+' '+x.gazette)} · ${ltr(x.effective)}
      ${x.prior?.length>0&&h` · ${ltr(x.prior.join(', ')+' → '+x.replacement)}`}</p>`}
   ${v.scope_review?.reason&&detail(t('Why these captions match','سبب تطابق الوصفين'),h`<p>${loc(v.scope_review.reason)}</p>`)}
   ${(a||v.archive)&&detail(t('Treaty and earlier publication','الاتفاقية والإصدار السابق'),h`
      ${a&&h`<p lang="en" dir="ltr">${ref(a.source,'Annex 2B · '+a.page+' · '+a.category)} · ${a.description}</p>`}
      ${v.archive&&h`<p>${t('Earlier code','الرمز السابق')} · ${ltr(v.archive.printed)}
          · ${ltr(v.archive.code+(v.archive.check_digit!=null?'/'+v.archive.check_digit:''))}</p>`}`)}
   ${origin(v)}${proof(v)}
   ${references(v,[...(s?.sources||[]),...(v.archive?.sources||[]),...(v.proof?.sources||[])])}
 </section>`
}
function mauritius(v){
 const a=v.treaty,s=v.statutory
 const rateCell=x=>x&&x.pct!=null?pct(x.pct):x?.raw
 return h`<section class="m-authority" data-reader="MU">
   <h3>${t('Mauritius · Integrated Tariff','موريشيوس · التعرفة المتكاملة')}</h3>
   ${s&&h`<p dir="ltr">${s.label}${s.unit&&h` · ${s.unit}`}</p>
     <p>${ref(s.source,'MRA')} · ${dated(s.start,s.through)}
       ${s.changes_only&&t(' · amended lines only',' · البنود المعدلة فقط')}</p>
     ${!s.active_window&&h`<p class="m-warning">${t('Reference outside the selected period.','المرجع خارج الفترة المختارة.')}</p>`}
     <dl class="m-data">
       ${s.general&&metric(t('General column','العمود العام'),ltr(rateCell(s.general)))}
       ${s.uae&&metric(t('UAE column','عمود الإمارات'),ltr(rateCell(s.uae)))}
       ${a?.base_pct!=null&&metric(t('Treaty base','أساس الاتفاقية'),ltr(pct(a.base_pct)))}
       ${s.agency&&metric(t('Clearance','التخليص'),ltr(s.agency))}
     </dl>
     <p class="muted">${t('The MRA guide is informational. Recheck legislation and charges before quoting.',
       'دليل هيئة الإيرادات استرشادي. تحقق من التشريع والرسوم قبل التسعير.')}</p>
     ${detail(t('Classification and other charges','التصنيف والرسوم الأخرى'),h`
       ${v.headings.map(x=>h`<p lang="en" dir="ltr">${ref(x.source,x.label)}</p>`)}
       <dl class="m-data">
       ${s.vat!=null&&metric(t('VAT','ضريبة القيمة المضافة'),ltr(rate(s.vat)))}
       ${s.excise!=null&&metric(t('Excise','الضريبة الانتقائية'),ltr(s.excise))}
       ${s.levy!=null&&metric(t('Levy','الرسم الإضافي'),ltr(s.levy))}</dl>`)}`}
   ${v.variants.length>0&&h`<div class="m-samples">${v.variants.map(x=>codeButton(x.code,x.code+' · '+x.label))}</div>`}
   ${v.quota.map(q=>h`<p class="m-warning">${ref(q.source,t('Quota','الحصة'))} · ${ltr(num(q.kg)+' kg · '+pct(q.pct))}
        ${q.over_pct!=null&&h` · ${t('Over quota','فوق الحصة')} ${ltr(pct(q.over_pct))}`}.
        ${t('Allocation unconfirmed.','لم يتأكد التخصيص.')}</p>`)}
   ${a&&detail(t('Signed schedule','الجدول الموقّع'),h`<p dir="ltr">${ref(a.source,a.category_cell||a.category)} · ${a.label}</p>
     <dl class="m-data">${a.annual_cells.map((x,i)=>metric('Y'+(i+1),ltr(rate(x))))}</dl>`)}
   ${origin(v)}${proof(v)}
   ${references(v,[...(s?.sources||[]),...v.quota.map(q=>q.source),...(v.proof?.sources||[])])}
 </section>`
}
export function publication(n,scenarios){
 if(n.cambodia)return cambodia(n.cambodia,scenarios,origin,references)
 if(n.ukraine)return ukraine(n.ukraine)
 if(n.israel)return israel(n.israel)
 if(n.mauritius)return mauritius(n.mauritius)
 if(n.eaeu)return eaeu(n.eaeu)
 if(n.azerbaijan)return azerbaijan(n.azerbaijan)
 if(n.dr_congo)return drCongo(n.dr_congo)
 if(n.turkiye)return turkiye(n.turkiye)
 if(n.costa_rica)return costaRica(n.costa_rica)
 if(n.korea)return korea(n.korea)
 if(n.georgia)return georgia(n.georgia)
 if(n.malaysia)return malaysia(n.malaysia)
 return ''
}
