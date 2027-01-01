import {h,t,rtl,num,pct,aed,sourceLink} from '../ui.js'
import {shipmentTests,bindShipmentTests} from './shipments.js'
import {materialInputs,bindMaterialInputs} from './materials.js'
import {publication,publicationStats,hasPublication} from './publications.js'
import {authorityReading,authorityStats} from './authorities.js'
import {nzReading} from './nz.js'
import {icon} from '../channel-view.js'
import {shipmentScope,destination,comparisonLabel,importFacts,comparisonBasis} from '../destinations.js'

const tr=pair=>pair?.[rtl()?1:0]||'—'
const bdi=v=>h`<bdi dir="ltr">${v??'—'}</bdi>`
const guard=x=>/^[0-9]+(?:[ .-][0-9]+)*$/.test(x.trim())?x.replace(/[^0-9]/g,''):''
const source=(r,label)=>sourceLink(r.source_url,label||r.source_title,'m-ref')
const options=(arr,val)=>arr.map(r=>h`<option value="${r.corridor}" ${r.corridor===val&&h`selected`}>${destination(r.corridor)} · ${r.corridor.slice(4)}</option>`)
const summary=(name,x)=>h`<div><dt>${name}</dt><dd>${x}</dd></div>`
const unit=k=>h`<small>${k}</small>`
const good=(x,title)=>h`<span class="m-check ${x?'pass':''}">${icon(x?'check':'info',16)}${title}</span>`
const example=(market,hs,name)=>h`<button type="button" data-example="${market}" data-hs="${hs}">${name} ${icon('arrow',15)}</button>`
const examples=()=>h`<div class="m-samples">
  <span class="muted">${t('Try a search','أمثلة البحث')}</span>
  ${example('UAE-MY','848180',t('Malaysian valve codes','رموز الصمامات الماليزية'))}
  ${example('UAE-CL','84818090',t('Chile’s next cut','التخفيض التالي في تشيلي'))}
  ${example('UAE-ID','39012000',t('Indonesia quota','حصة إندونيسيا'))}</div>`

function controls(ctx,initial){
 const bank=ctx.data
 const lot=ctx.case?.shipment
 const teams=[bank.treaties,bank.signed_pending]
 const kinds=[t('Conditional origin screens','فحص منشأ مشروط'),t('Watchlist','قائمة المتابعة')]
 return h`<section class="card m-search">
   <div class="m-intro"><span class="eyebrow">${icon('route',16)} ${t('UAE exports','صادرات الإمارات')}</span>
    ${lot?h`<button type="button" data-lot>${t('Use shipment details','استخدم بيانات الشحنة')} ${icon('box',16)}</button>`:
       h`<span>${t('20 indexed markets · 6 on watch','٢٠ سوقاً مفهرسة · ٦ قيد المتابعة')}</span>`}</div>
   <form id="m-lookup">
    <label>${t('Importing market','سوق الاستيراد')}
     <select required name="market"><option value="">${t('Select destination','اختر الوجهة')}</option>
        ${teams.map((set,i)=>h`<optgroup label="${kinds[i]}">${options(set,initial.market)}</optgroup>`)}
     </select></label>
    <label>${t('HS family or national code','فئة أو رمز محلي')}
      <input dir="ltr" inputmode="text" name="hs" maxlength="28" value="${initial.hs}" placeholder="3304.99" autocomplete="off"></label>
    <label>${t('Import date','تاريخ الاستيراد')}<input dir="ltr" name="day" type="date" required value="${initial.date}"></label>
    <label>${t('Customs value · AED','القيمة الجمركية · درهم')}<input name="value" type="number" dir="ltr" min=".01" max="10000000000000"
      autocomplete="off" step=".01" inputmode="decimal" placeholder="${t('Optional','اختياري')}"></label>
    <button class="primary" type="submit">${icon('search',16)} ${t('Check','تحقق')}</button>
   </form>
   <p role="status" id="m-alert" hidden></p>
   ${examples()}
 </section>
 <div id="m-results" tabindex="-1" aria-busy="false"></div>
 <div id="m-register"></div>`
}

function register(ctx,selected){
 const row=r=>{
  const p=r.national
  return h`<button type="button" class="m-country" data-market="${r.corridor}" ${selected===r.corridor&&h`aria-current="true"`}>
    <span class="m-abbr" dir="ltr">${r.corridor.slice(4)}</span>
    <span><strong>${destination(r.corridor)}</strong><small>${p.pending?t('Watchlist','قيد المتابعة'):
       t(num(p.indexed)+' lines · '+p.digits+' digits',num(p.indexed)+' بند · '+p.digits+' خانات')}</small></span>
    ${icon('switch',16)}</button>`
 }
 return h`<section class="m-catalog">
    <div class="m-title"><h2>${t('Destination schedules','جداول الوجهات')}</h2>
    <span>${t('Choose a market to inspect its sources','اختر سوقاً لفحص مصادره')}</span></div>
    <div class="m-countries">${ctx.data.treaties.map(row)}</div>
    <details ${(!selected||ctx.data.signed_pending.some(m=>m.corridor===selected))&&h`open`}><summary>${t('Original watchlist · 6 markets','قائمة المتابعة الأصلية · ٦ أسواق')}</summary>
      <p>${t('The original list stays visible. Confirm legal status and implementation before pricing.',
           'تظل القائمة الأصلية متاحة. راجع الوضع القانوني والتنفيذ قبل التسعير.')}</p>
      <div class="m-countries">${ctx.data.signed_pending.map(row)}</div></details>
 </section>`
}

function idComparison(x){
 if(!x)return ''
 const h17=x.treaty, hist=x.historical_ordinary, cl=x.classification
 return h`<details><summary>${t('Check classification and earlier editions','راجع التصنيف والإصدارات السابقة')}</summary>
   <p>${t('Printed item','رقم البند')} ${bdi(x.serial)} · ${sourceLink(cl.url,'PMK 50/2026 · '+cl.page)}</p>
   <p>${sourceLink(h17.url,'HS 2017 · '+h17.page)} · ${h17.same_digits&&h17.staging_match?
      h`${bdi(h17.category)} · ${t('The digits and staged rates agree. Check the product scope in both editions.',
          'تتفق أرقام الرمز والنسب المرحلية. تحقق من نطاق البند في الإصدارين.')}`:
      t('Earlier headings differ. Ask the importer for a concordance and the current description.',
        'يختلف البند الأقدم. اطلب من المستورد جدول المطابقة والوصف الحالي.')}</p>
   <p>${sourceLink(hist.url,'PMK 26/2022 · '+hist.page)} · ${bdi(hist.printed_pct+'%')} · ${t('Historical general rate. Obtain a current ordinary duty check before quoting.',
     'الرسم العادي التاريخي. تحقق من النسبة العادية الحالية قبل تقديم السعر.')}</p>
   ${x.special&&h`<p class="m-warning">${t('Check aircraft parts treatment separately under PMK 50/2026, Annex III, pp. 422–425.',
     'راجع معاملة قطع الطائرات بشكل مستقل بموجب الملحق الثالث من PMK 50/2026، ص ٤٢٢–٤٢٥.')}</p>`}
 </details>`
}
function idQuota(q){
 if(!q)return ''
 const group=q.pooled_codes, term=x=>typeof x==='number'?pct(x):x
 return h`<section class="m-print">
   <h3>${t('Quota conditions','شروط الحصة')} · ${bdi('SPECIAL-'+q.group)}</h3>
   ${q.period&&h`<dl class="m-money">
     ${summary(t('Period','الفترة'),bdi(q.period))}
     ${q.scheduled_kg!=null&&summary(group.length>1?t('Shared ceiling','السقف المشترك'):t('Published ceiling','السقف المنشور'),h`${bdi(num(q.scheduled_kg))} ${t('kg','كغ')}`)}
     ${summary(q.quota_removed?t('Listed after expiry','المذكور بعد الانتهاء'):t('In quota','ضمن الحصة'),bdi(term(q.in_quota)))}
     ${q.out_quota&&summary(t('Out of quota','خارج الحصة'),bdi(term(q.out_quota)))}
   </dl>`}
   ${q.scheduled_kg!=null&&h`<p class="m-warning">${t('Remaining balance and your allocation are unknown. Confirm them with the importer. A percentage of MFN is a share of the ordinary duty.',
       'الرصيد المتبقي ومخصصك غير معلومين. تأكد منهما مع المستورد. النسبة من MFN هي حصة من الرسم العادي.')}</p>
      ${group.length>1&&h`<details><summary>${t('Codes sharing this ceiling','الرموز المشتركة في السقف')} (${group.length})</summary>
          <p dir="ltr">${group.join(' · ')}</p></details>`}`}
   <p>${sourceLink(q.url,t('Quota table · p. ','جدول الحصة · ص ')+q.page)}
      ${q.pool_sources.map(url=>sourceLink(url,' · '+url.split('#page=')[1]))}</p>
 </section>`
}
function vietnam(n){
 const v=n.vietnam
 if(!v)return ''
 const g=v.general
 const link=(r,label)=>sourceLink(r.url,label||r.title+' · '+rowAddress(r))
 const year=v.decree_year
 const difference=g.difference_points
 const calc=n.comparison?.general
 const measure=(x,value)=>h`${bdi(termCell(x))}${value!=null&&unit(aed(value))}`
 const termCell=x=>x!=null&&/^\d+(\.\d+)?$/.test(x)?x+'%':x||'—'
 return h`<section class="m-print m-vn" aria-labelledby="m-vn-heading">
  <div class="m-title">
    <h3 id="m-vn-heading">${t('Vietnam import terms','شروط الاستيراد في فيتنام')}</h3>
    ${link(v.gazette,t('Gazette · ','الجريدة الرسمية · ')+rowAddress(v.gazette))}
  </div>
  ${n.guidance?.map(x=>h`<p class="m-warning">${tr(x)}</p>`)}
  <dl class="m-vn-values">
    ${summary(t('CEPA decree','مرسوم الاتفاقية'),measure(v.term,n.comparison?.preference_aed))}
    ${summary(t('General table','الجدول العام'),measure(g.term_pct,calc?.base_aed))}
    ${difference!=null&&summary(t('Difference in points','الفرق بالنقاط'),h`${bdi(num(difference,2))}${calc&&unit(aed(calc.difference_aed))}`)}
  </dl>
  <p class="muted">${t('Published percentages for comparison. Confirm the description, import route from the UAE, proof of origin and any special regime.',
    'نسب منشورة للمقارنة. تأكد من الوصف ومسار الاستيراد من الإمارات وإثبات المنشأ وأي نظام خاص.')}
    ${link(v.conditions,t('Articles 3–6','المواد 3–6'))}</p>
  ${g.outside&&h`<p>${t('Outside quota','خارج الحصة')} ${bdi(g.outside.outside_pct+'%')} ·
    ${link(g.outside.source,t('Appendix IV','الملحق الرابع'))} · ${link(g.outside.conditions,t('Article 10','المادة 10'))}</p>`}
  ${g.selected&&h`<p>${link(g.selected.source)} · ${link(g.treatment,t('Lower rate · Article 2.4','النسبة الأقل · المادة 2.4'))}</p>`}
  <details class="m-vn-path"><summary>${t('Product description and units','وصف المنتج والوحدات')}</summary>
    <p>${t('Vietnamese customs classification','التصنيف الجمركي الفيتنامي')} · ${bdi(v.english.unit)}</p>
    <ol lang="en" dir="ltr">${v.english.path.map(x=>h`<li>${x.code&&bdi(x.code)} ${x.title}
      ${link(x.ref,'p. '+x.ref.page+(x.through_page>x.ref.page?'–'+x.through_page:''))}</li>`)}</ol>
    <ol lang="vi" dir="ltr">${v.path.map(x=>h`<li>${x.code&&bdi(x.code)} ${x.title}
      ${sourceLink(v.gazette.url.split('#')[0]+'#page='+x.page,'tr. '+x.page)}</li>`)}</ol>
  </details>
  <details class="m-vn-duty" ${g.lower_general||g.special.length?h`open`:''}><summary>${t('General tariff and exceptions','التعرفة العامة والاستثناءات')}</summary>
    <p>${t('Appendix II, Section I · Evidence checked to ','الملحق الثاني، القسم الأول · تمت المراجعة حتى ')} ${bdi(g.through)}</p>
    <ul>${g.series.map(s=>h`<li>${bdi(s.effective)} · ${bdi(termCell(s.term))} · ${link(s.source)}</li>`)}</ul>
    ${g.extensions.length>0&&h`<p>${t('Extensions','التمديدات')} · ${g.extensions.map(s=>h`${link(s)} `)}</p>`}
    ${g.special.length>0&&h`<p>${t('Check special provisions','راجع الأحكام الخاصة')} · ${g.special.map(s=>h`${link(s)} `)}</p>`}
    ${g.new_decree&&h`<p>${link(g.new_decree)} · ${t('Review from 1 February 2027','راجع ابتداءً من 1 فبراير 2027')}</p>`}
  </details>
  <details class="m-vn-staging"><summary>${t('Treaty commitments through 2036','الالتزامات حتى عام 2036')}</summary>
   <p>${t('Only 2026 and 2027 are in this implementing decree. Later commitments require new domestic evidence.',
     'يغطي هذا المرسوم عامي 2026 و2027 فقط. تحتاج الالتزامات اللاحقة إلى دليل تنفيذ محلي جديد.')}</p>
   <p>${t('Treaty base','أساس الاتفاقية')} ${bdi(v.base_as_of)} · ${bdi(termCell(v.base))} ·
     ${bdi(v.category==='MFN'?t('Frozen base','أساس ثابت'):v.category)}</p>
   ${series({periods:Object.values(v.commitments)},{period:year},{periods:Object.keys(v.commitments)})}
   ${link(v.treaty,t('Appendix 2A-b · ','الملحق 2A-b · ')+rowAddress(v.treaty))} · ${link(v.staging,t('Staging notes','ملاحظات المراحل'))}
  </details>
 </section>`
}
function vnOrigin(v,clauses){
 if(!v)return ''
 const o=v.origin
 const raw=v=>h`<p lang="en" dir="ltr">${v}</p>`
 const citations=x=>h`<div class="m-biblio">${x.sources.map(s=>h`<span dir="auto">${sourceLink(s.url,s.title)}
     · ${bdi(s.pages.join(', '))}</span>`)}</div>`
 const issue={
  conflict:t('Conflicting or incomplete text. Do not infer a value test.','نص متضارب أو ناقص. لا تفترض اختبار قيمة.'),
  parts_check:t('Check for parts or accessories in the same heading.','تحقق من الأجزاء والملحقات في البند نفسه.'),
  materials_wo:t('Check which inputs must be wholly obtained.','تحقق من المدخلات التي يجب الحصول عليها بالكامل.'),
  process_check:t('Confirm metal form and processing.','أكد شكل المعدن وطريقة معالجته.'),
  description_check:t('Check the specific product description before choosing a rule.','تحقق من وصف المنتج قبل اختيار القاعدة.')
 }[o.mode]
 return h`<div class="m-vn-rule">
  ${issue&&h`<p class="m-warning">${issue}</p>`}
  <details class="m-vn-psr"><summary>${t('Origin rule and source pages','قاعدة المنشأ وصفحات المصدر')}</summary>
    ${o.candidates.map(r=>h`<div class="m-rule">
       <bdi dir="ltr">${r.description||t('Chapter ','الفصل ')+r.chapter}</bdi>
       ${raw(r.primary)}
       ${r.qvc_pct!=null&&h`<p>${t('Alternative','البديل')} · ${bdi('QVC ≥ '+r.qvc_pct+'% EXW')}</p>`}
       ${citations(r)}
    </div>`)}
    ${o.caveats.map(raw)}
    <p>${t('Rule candidates only. Check the manufacturing process and supporting evidence.',
     'قواعد محتملة فقط. تحقق من التصنيع والأدلة الداعمة.')}</p>
  </details>
  <details class="m-vn-clauses"><summary>${t('Origin, proof and transit','المنشأ والإثبات والعبور')}</summary>
    ${['routes','annex','valuation','tolerance','production','components','territory','proof','verification','measures','inputs','direction','amendment','divergence'].map(k=>{
      const c=clauses[k]
      return h`<details lang="en" dir="ltr"><summary>${c.where}</summary>
        ${c.qvc&&h`<code>${c.qvc}</code>`}${raw(c.rule)}${citations(c)}</details>`
    })}
  </details>
 </div>`
}
function declaration(n){
 const observation=n.jo_shipment
 if(!observation)return ''
 const d=observation.declaration
 const sim=observation.illustrations?.[0]
 return h`<section class="m-print" data-customs-item>
   <h3>${t('Jordan Customs · declaration item','الجمارك الأردنية · بند البيان')}</h3>
   <p>${bdi(d.code)} · <span dir="auto">${t(d.label_en||d.label_ar,d.label_ar)}</span></p>
   <p>${t('The customs item and the ten-digit agreement line are distinct. No rate or substitute suffix has been applied.',
          'بند البيان منفصل عن رمز الاتفاقية ذي العشرة أرقام. لم نطبّق رسماً أو لاحقة بديلة.')}</p>
   ${n.origin_test_supported&&observation.rule&&h`<p>${tr(observation.rule.summary)}</p>`}
   ${d.sources.map((s,i)=>h`<p>${sourceLink(s.url,i?t('Integrated tariff','التعرفة المتكاملة'):t('ASYCUDA item','بند الأسيكودا'))}
      · ${bdi(s.observed_at.slice(0,10))}</p>`)}
   ${sim&&h`<details data-simulator><summary>${t('Why I withheld a saving','لماذا لم أحتسب وفراً')}</summary>
     <p>${t('A customs simulator showed these results for a separate example. The UAE label does not identify the agreement. If GAFTA already eliminates the duty, CEPA adds no basic duty saving.',
            'عرضت محاكاة الجمارك هذه النتائج لمثال منفصل. خيار الإمارات لا يحدد الاتفاقية. إذا ألغت المنطقة العربية الرسم فلا يوجد وفر إضافي في الرسم الأساسي من الشراكة.')}</p>
     <p>${bdi('CIF · JOD '+sim.cif_jod)} · ${t('Quantity','الكمية')} ${bdi(sim.quantity)} · ${t('No licence supplied','لم تُدرج رخصة')}</p>
     ${sim.estimates.map(row=>h`<div class="m-rule">
        <strong>${row.selector||t('No preference selected','دون اختيار تفضيل')}</strong>
        <p>${t('Basic duty','الرسم الأساسي')} · ${bdi('JOD '+row.taxes.find(x=>x[0]==='001')[4])}
          · ${t('Total charges','إجمالي الرسوم')} · ${bdi('JOD '+row.total_jod)}</p>
     </div>`)}
     <p>${sourceLink(sim.estimates[0].source.url,t('Jordan Customs simulator','محاكاة الجمارك الأردنية'))} · ${bdi(sim.check.observed_at.slice(0,10))}</p>
   </details>`}
 </section>`
}

function jordan(n){
 const j=n.jordan
 if(!j)return ''
 const single=j.printed.length===1&&j.printed[0].code===n.code&&n.exact
 return h`<section class="m-print" data-jordan=${j.reason}>
   <h3>${t('Jordan · classification check','الأردن · التحقق من التصنيف')}</h3>
   <p class="m-warning">${tr(j.note)}</p>
   ${!single&&j.printed.map(line=>h`<div class="m-rule">
     <strong>${bdi(line.code)}</strong> · ${source(line,rowAddress(line))}
     ${line.label&&h`<p>${tr(line.label)}</p>`}
     <small dir="ltr">MFN · ${line.printed_base} &nbsp; GAFTA · ${line.printed_gafta}</small>
    </div>`)}
   <p>${t('Customs search results only. Confirm any link to the agreement. No code or rate has been applied.',
          'نتائج بحث الجمارك فقط. تحقق من أي صلة بالاتفاقية. لم نعتمد أي رمز أو رسم.')}</p>
   ${j.candidates.map(x=>h`<div class="m-rule">
     <strong dir="ltr">${x.code} · ${x.unit}</strong>
     <p dir="auto">${t(x.label_en,x.label_ar)}</p>
     <details><summary>${t('Compare the two portals','قارن بين البوابتين')}</summary>
       <p dir="rtl" lang="ar">${x.label_ar}</p>
       <p>${t('Undated duty field','خانة الرسم بلا تاريخ نفاذ')} · ${bdi(x.display_duty)}</p>
       ${j.sources[x.code.slice(0,6)].map((ref,i)=>h`<p>
        ${sourceLink(ref.source_url,i?t('Integrated tariff','التعرفة المتكاملة'):t('Customs search','بحث الجمارك'))}
        · ${bdi(ref.query)} · ${bdi(ref.checked.slice(0,10))}<br><code dir="ltr">${ref.sha256}</code>
       </p>`)}
     </details>
   </div>`)}
 </section>`
}
function outcome(n,reference,illustration,scenarios){
 if(n.pending)return h`<p class="m-warning">${tr(n.next)}</p>`
 const decision=n.shipment_scope==='forecast'?t('Forecast only','توقع فقط'):
    n.exclusive_only?t('Originating inputs only','مدخلات منشئة فقط'):
    n.nz?.status==='published'?t('Printed schedule only','الجدول المنشور فقط'):
    n.general_comparison_supported?t('Conditional comparison','مقارنة مشروطة'):
    n.calculation_supported?t('Conditional shipment screen','فحص مشروط للشحنة'):
    n.comparison_supported?t('Schedule comparison only','مقارنة جدولية فقط'):
    n.state==='rate_only'?t('Conditional rate only','نسبة مشروطة فقط'):t('Needs review','يحتاج مراجعة')
 const domestic=(hasPublication(n)||n.chile||n.serbia)&&n.general_comparison_supported
 const c=domestic?n.comparison?.general:n.comparison
 const baseline=domestic?n.general_pct:n.base_pct
 const base=domestic?(n.declaration_reference?t('Ordinary in notice','العادي في القرار'):t('Ordinary duty','الرسم العادي')):
     n.costa_rica?t('Treaty base','أساس الاتفاقية'):n.chile?t('Treaty base · 2023','أساس الاتفاقية · ٢٠٢٣'):
    n.serbia?t('Treaty base · 2024','أساس الاتفاقية · ٢٠٢٤'):comparisonLabel(n,n.country==='NZ'?t('Normal at snapshot','العادي وقت الرصد'):t('Reference duty','الرسم المرجعي'))
 const available=domestic||n.comparison_supported||n.state==='rate_only'
 const support=n.import_pack?n.cross_checked?n.country==='IN'?t('Table I cross-check','مقارنة مع الجدول الأول'):
     t('Dated rate checked','فُحِص الرسم بتاريخ محدد'):t('Check operative rate','تأكد من الرسم النافذ'):
     n.control_checked===false&&n.line_verified?t('Matched across sources','تطابق المصادر'):
     n.line_verified?t('Line checked','تم فحص البند'):t('Check original line','راجع البند الأصلي')
 return h`<div class="m-insight">
    <div class="m-kicker"><span class="m-state ${available?'ok':''}">${decision}</span>
     ${n.shipment_scope&&n.shipment_scope!=='held'&&!n.import_duty&&h`<span class="m-tag">${shipmentScope(n)}</span>`}
     ${n.import_duty&&available&&h`<span class="m-tag">${comparisonBasis(n)}</span>`}
     ${n.category&&h`<span dir="ltr" class="m-tag">${n.category}</span>`}
     <span class="muted">${bdi(n.as_of)}</span></div>
    ${n.shipment_notice&&h`<p class="m-warning">${tr(n.shipment_notice)}</p>`}
    ${n.label&&h`<h3 dir="auto">${n.label}</h3>`}
    ${available&&!n.vietnam?h`<dl class="m-money">
       ${summary(base,h`${bdi(pct(baseline))}${c&&unit(aed(c.base_aed))}`)}
       ${summary(t('If qualifying','إذا استوفى الشروط'),h`${bdi(pct(n.preference_pct))}${c&&unit(aed(c.preference_aed))}`)}
       ${summary(c?t('Difference','الفرق'):t('Rate difference','فرق النسب'),c?aed(c.difference_aed):
          (domestic||n.comparison_supported)?h`${bdi(num(baseline-n.preference_pct,3))} ${unit(t('percentage points','نقطة مئوية'))}`:'—')}
       </dl>`:''}
    <p>${tr(n.next)}</p>
    ${n.exact&&!n.indonesia&&h`<details class="m-print" data-whatsapp-value>
      <summary>${t('Check this code in WhatsApp','راجع هذا الرمز في واتساب')}</summary>
      <p>${t('Replace the example AED 100,000 with your assumed customs value. The message stays in your chat history. It will not change the shipment.',
        'استبدل مبلغ المثال 100,000 درهم بالقيمة الجمركية المفترضة. ستبقى الرسالة في سجل المحادثة دون تغيير الشحنة.')}</p>
      <code dir="ltr" lang="en">Value test ${n.country} ${n.display_code} ${n.as_of} customs AED 100000</code>
      ${rtl()&&h`<p><code dir="rtl">اختبار الرسوم ${bdi(n.country)} ${bdi(n.display_code)} ${bdi(n.as_of)} القيمة الجمركية 100000 درهم</code></p>`}
      <p><a href="${rtl()?'/?lang=ar':'/'}">${t('Open exporter chat','افتح محادثة المصدّر')}</a></p>
    </details>`}
    ${available&&!n.vietnam&&!domestic&&h`<p class="muted">${t('Main customs duty only. Other charges and exemptions are excluded. The reference can be historical. Confirm the current ordinary rate before quoting.',
       'الرسم الجمركي الأساسي فقط دون الرسوم الأخرى والإعفاءات. قد تكون النسبة المرجعية تاريخية. تأكد من النسبة العادية قبل التسعير.')}</p>`}
    ${n.import_duty&&h`<section class="m-print" data-import-category="${n.import_duty.category}">
      <h3>${n.country==='IN'?t('Indian customs notices','إخطارات الجمارك الهندية'):t('Australian import treatment','المعاملة الجمركية الأسترالية')}</h3>
      ${importFacts(n)}
      ${n.import_duty.sources.length>0&&h`<details><summary>${t('Import sources','مصادر الاستيراد')}</summary>
       <div class="m-biblio">${n.import_duty.sources.map(r=>h`<div>${sourceLink(r.url,r.label)}</div>`)}</div>
       </details>`}
    </section>`}
    ${n.notified_codes?.count>0&&(!n.exact||n.state==='withdrawn')&&h`<section class="m-print">
      <h3>${t('Indian customs items','بنود الجمارك الهندية')} · ${n.notified_codes.count}</h3>
      <p>${t('Items under this prefix in the dated notices. Confirm the description and the agreement code separately.',
              'بنود ضمن هذه الفئة في الإخطارات المؤرخة. أكد الوصف ورمز الاتفاقية كلّاً على حدة.')}</p>
      <div class="m-samples">${n.notified_codes.codes.map(code=>example(n.corridor,code,code))}</div>
    </section>`}
    ${n.portal_candidates?.length>0&&h`<section class="m-print">
       <h3>${t('Jordan Customs · portal identifiers','الجمارك الأردنية · معرّفات البوابة')}</h3>
       <p>${t('The portal displays eleven digits. The agreement uses ten. Check the national item and declaration format with the importer. The list is an aid to classification only.',
          'تعرض البوابة إحدى عشرة خانة ويستخدم جدول الاتفاقية عشراً. راجع البند الوطني وصيغة البيان مع المستورد. القائمة للمساعدة في التصنيف فقط.')}</p>
       ${n.portal_candidates.map(item=>h`<div class="m-rule"><strong dir="ltr">${item.code} · ${item.unit}</strong>
       <p dir="auto">${t(item.label_en,item.label_ar)}</p>
       ${item.potential_conflict&&h`<p class="m-warning">${t('Possible difference. The schedule prints '+item.base_printed+' as a fraction. Customs displays '+item.integrated.display_duty+' without an effective date. Obtain a dated assessment. Neither figure is applied.',
            'اختلاف محتمل. يعرض الجدول الكسر '+item.base_printed+' وتعرض البوابة الرقم '+item.integrated.display_duty+' بلا تاريخ نفاذ. اطلب تقييماً مؤرخاً. لم يُستخدم أي منهما.')}</p>`}
       <small>${sourceLink(item.source_url,t('Customs search','بحث الجمارك'))} · ${sourceLink(item.integrated.source_url,t('Integrated tariff','التعرفة المتكاملة'))}
        · ${sourceLink(item.agreement_url,t('Agreement','الاتفاقية'))} · ${item.query} · ${item.observed_at.slice(0,10)}</small></div>`)}
     </section>`}
    ${authorityReading(n,illustration)}
    ${publication(n,scenarios)}
    ${declaration(n)}
    ${jordan(n)}
    ${n.caution&&h`<p class="m-warning" dir="auto">${n.caution}</p>`}
    ${nzReading(n.nz,n.code)}
    ${vietnam(n)}
    ${vnOrigin(n.vietnam,reference.clauses)}
    ${idQuota(n.quota)}
    ${idComparison(n.crosscheck)}
    <div class="m-checks">
       ${good(n.exact,n.jo_shipment?t('Treaty code matched','مطابقة رمز الاتفاقية'):t('Exact code','رمز مطابق'))}
       ${n.indonesia?.periods?good(true,n.line_verified?t('Original control line','بند العينة الأصلية'):t('Signed row matched','طابق البند الموقّع')):good(n.import_pack?n.cross_checked:n.line_verified,support)}
       ${n.indonesia?.periods?good(true,t('11 printed periods matched','تطابقت الفترات الـ11 المطبوعة')):good(n.staging_verified,n.staging_verified?t('Staging checked','فُحصت المراحل'):t('Confirm staging','تأكيد المراحل'))}
       ${good(n.rule_verified,n.rule_verified?t('Rule identified','حُدّدت القاعدة'):t('Resolve rule','حسم القاعدة'))}
    </div>
    ${n.rule_note&&!n.nz&&h`<details ${!n.chile&&!n.serbia&&!hasPublication(n)&&h`open`}><summary>${t('Product rule','قاعدة المنتج')}</summary>
       ${n.rule&&h`<bdi>${n.rule}</bdi>`}<p class="m-legal" dir="auto">${n.rule_note}</p>
       ${n.rule_url&&sourceLink(n.rule_url,t('Read the rule','اقرأ القاعدة'))}
       <small>${t('A rule text cannot establish the origin of a particular shipment.',
         'نص القاعدة وحده لا يثبت منشأ شحنة بعينها.')}</small></details>`}
    ${n.stage_note&&!n.nz&&h`<details ${!n.chile&&!n.serbia&&!hasPublication(n)&&h`open`}><summary>${t('How the rate changes','كيفية تغير النسبة')}</summary><p class="m-legal" dir="auto">${n.stage_note}</p></details>`}
 </div>`
}
function rowAddress(x){
 return x.page?t('PDF p. ','صفحة ')+x.page:t('Row ','صف ')+x.locator
}
function series(item,n,support){
 if(!item.periods?.length)return ''
 const cols=support.periods
 return h`<div class="m-series" dir="ltr">${item.periods.map((cell,i)=>{
   const label=cols[i]||'Y'+(i+1)
   return h`<div class="${label===n.period||n.indonesia?.periods?.index===i||n.import_pack&&n.period===i+1?'m-when':''}"><small>${label}</small>
     <strong>${cell===null?'—':n.country==='JO'?cell:/^\d+(\.\d+)?$/.test(cell)?cell+'%':cell}</strong></div>`
 })}</div>`
}
function printed(item,n,support){
 return h`<div class="m-print">
    <div class="m-title"><h3>${t('Published record','السجل المنشور')}</h3>${source(item,rowAddress(item))}</div>
    <p class="muted" dir="auto">${item.source_title}</p>
    <div class="m-tags">${bdi(item.code)}
      ${item.category&&bdi(item.category)}
      ${item.printed_base!==''&&item.printed_base!=null&&h`<span>${t('Base cell','خانة الأساس')} ${bdi(item.printed_base)}</span>`}
      ${item.serial&&h`<span>№ ${item.serial}</span>`}</div>
    ${series(item,n,support)}
    ${n.vietnam&&!item.checked&&h`<small>${t('Gazette and treaty agree on both years. The line still needs individual review.',
       'تطابقت الجريدة الرسمية والاتفاقية في العامين. لا يزال البند يحتاج إلى مراجعة فردية.')}</small>`}
    ${!n.vietnam&&!item.period_checked&&!item.pair_cross_checked&&(!item.checked&&!n.import_pack||item.flag&&!['checked_scan'].includes(item.flag))&&
      h`<small>${t('Research transcription. Check the source, qualifiers and missing cells. A dash means unresolved.',
                  'نسخ للبحث. تحقق من المصدر والقيود والخانات الناقصة. الشرطة تعني أن القيمة غير محسومة.')}</small>`}
    ${item.flag==='unit'&&h`<p class="m-warning">${t('The scan prints two terms together, including a per-litre charge. The slash separates the printed terms. Check the original before interpreting them.',
       'تظهر في الخانة قيمتان، إحداهما رسم لكل لتر. الخط المائل يفصل بينهما. راجع الصفحة الأصلية لتحديد كيفية تطبيقهما.')}</p>`}
    ${item.flag==='stage_unclear'&&h`<p class="m-warning">${t('Part of the category is unclear in the scan. We have left it blank.',
       'فئة التخفيض غير واضحة في النسخة الممسوحة، لذا تركناها فارغة.')}</p>`}
    ${n.country==='JO'&&h`<p class="m-warning">${t('Both cells are shown in the printed units. Article 2.3 preserves GAFTA treatment. An additional saving cannot be assumed.',
       'القيمتان بوحدتيهما المنشورتين. تبقي المادة 2.3 معاملة منطقة التجارة الحرة العربية الكبرى. لا نفترض وفراً إضافياً.')}</p>`}
 </div>`
}

function rows(x){
 const n=x.national
 if(n.pending)return ''
 if(n.exact||n.state==='locator')return x.results.map(row=>printed(row,n,x.support))
 if(['portal','gazette','source_warning','levy_reference'].includes(n.state)||n.jordan&&!x.results.length)return ''
 if(!x.results.length){
  const common=n.possible_codes.length>0
  return h`<div class="m-print"><strong>${common?t('Other codes in this family','رموز أخرى في الفئة'):t('No matching rows','لا توجد نتائج')}</strong>
    <div class="m-samples">${n.possible_codes.map(code=>example(n.corridor,code,code))}</div></div>`
 }
 return h`<div class="m-print">
  <div class="m-title"><h3>${n.code?t('National matches','الرموز المحلية المطابقة'):t('Schedule index','فهرس الجدول')}</h3>
   <span>${num(x.offset+1)}–${num(x.offset+x.results.length)} ${t('of','من')} ${num(x.total)}</span></div>
   <p class="muted">${t('Select a line only after checking the product description. A matching prefix does not establish classification.',
                  'اختر بنداً بعد التحقق من وصف المنتج. تطابق بداية الرمز وحده لا يحسم التصنيف.')}</p>
   <ul class="m-lines">${x.results.map(r=>h`<li>
     <button type="button" data-code="${r.code}" ${n.collisions&&h`disabled`}>
       <bdi dir="ltr">${r.code}${r.letter||''}</bdi>
       <span dir="auto">${r.label||(r.flag==='locator'?t('Page lead only','مؤشر للصفحة فقط'):
           r.flag==='quota'?t('Quota review','راجع الحصة'):r.flag==='source_order'||n.collisions?t('Review conflicting entries','راجع المدخلات المتضاربة'):
           t('Read original description','اقرأ الوصف الأصلي'))}</span>
     </button>${source(r,rowAddress(r))}</li>`)}</ul>
   <div class="m-pager">
    ${x.offset>0&&h`<button type="button" data-offset="${Math.max(0,x.offset-24)}">${t('Previous','السابق')}</button>`}
    ${x.more&&h`<button type="button" data-offset="${x.offset+24}">${t('Next','التالي')} ${icon('arrow',15)}</button>`}</div>
 </div>`
}
function planning(ctx,m,n){
 const matching=m.psrs.filter(p=>n.code?.startsWith(p.hs_heading))
 const rules=matching.length?matching:m.psrs
 return h`<details class="m-model">
  <summary>${t('Original planning model','نموذج التخطيط الأصلي')}</summary>
  <p>${t('Founder assumptions for comparison. Verify every term against the destination schedule.',
        'افتراضات المؤسس للمقارنة. راجع كل شرط وفق تعرفة الوجهة.')}</p>
  <p dir="auto">${m.name} · ${m.chapter_citation}</p>
  <p>${t('Model date','تاريخ النموذج')} ${bdi(m.in_force_date)} · ${m.official_coo_form}</p>
  ${rules.map(p=>h`<div class="m-rule" dir="ltr"><strong>${p.hs_heading} · ${p.label}</strong>
      <p>${p.rule_code} · ${pct(p.mfn_bcd_pct)} → ${pct(p.cepa_pref_pct)}</p>
      <small>${p.citation} ${p.tariff_note}</small></div>`)}
  <a href="${ctx.href('workspace')}">${t('Open trade workspace','مساحة التجارة')} ${icon('arrow',15)}</a>
 </details>`
}
function side(ctx,x,m){
 const s=x.support,n=x.national
 const choices=[...s.examples].sort((a,b)=>Number(b.code.startsWith('330499'))-Number(a.code.startsWith('330499')))
 return h`<aside class="m-side" aria-label="${t('Schedule details','تفاصيل الجدول')}">
  ${!n.pending&&h`<div class="card m-scope">
    <span class="eyebrow">${t('Evidence coverage','تغطية الأدلة')}</span>
    <dl>${summary(t('Indexed rows','البنود المفهرسة'),num(n.indexed))}
      ${n.page_leads>0&&summary(t('Page leads only','صفحات إرشادية فقط'),num(n.page_leads))}
      ${n.import_pack?summary(n.country==='IN'?t('Matched at last review','مطابق في آخر مراجعة'):t('Rule records','سجلات القواعد'),num(n.cross_checks??n.product_rules)):
       [summary(t('Original control sample','عينة التحقق الأصلية'),num(n.checked_lines)),
         summary(t('Sample · staging','العينة · المراحل'),num(n.staging_checks)),summary(t('Sample · origin rule','العينة · قاعدة المنشأ'),num(n.rule_checks))]}
      ${authorityStats(n)}
      ${publicationStats(n)}
      ${n.nz_coverage&&[
        summary(t('Printed items matched','بنود مطبوعة مطابقة'),num(n.nz_coverage.consistent)),
        summary(t('Duty pairs with a rule','أزواج رسوم بقاعدة منشأ'),num(n.nz_coverage.paired_rule))]}
      ${n.customs_leads&&summary(t('Customs identifiers','معرّفات الجمارك'),num(n.customs_leads))}
      ${n.short_entries&&summary(t('Short code held','رمز قصير معلّق'),num(n.short_entries))}
      ${n.decree_terms&&summary(t('Decree terms matched','خانات المرسوم المطابقة'),num(n.decree_terms))}
      ${n.treaty_terms&&summary(t('Treaty terms','خانات الاتفاقية'),num(n.treaty_terms))}
      ${n.import_pack&&summary(t('Import review','مراجعة الاستيراد'),bdi(n.import_as_of))}
      ${n.country==='IN'&&summary(t('Notified items','بنود الإخطارات'),num(n.import_coverage.classes))}
      ${n.country==='AU'&&summary(t('Simple rate pairs','أزواج نسب بسيطة'),num(n.import_coverage.categories.simple))}
      ${summary(t('Entry into force','تاريخ النفاذ'),bdi(n.entry))}
      ${summary(t('Source retrieved','تاريخ قراءة المصدر'),bdi(n.retrieved))}
    </dl>
    <p class="muted" dir="auto">${n.nomenclature}</p>
    <details><summary>${t('Methods & limitations','المنهج والقيود')}</summary>
      <p dir="auto">${s.staging}</p><p dir="auto">${s.limitations}</p><p dir="auto">${s.note}</p>
      ${(s.verification_notes||[]).map(note=>h`<p dir="auto">${note}</p>`)}</details>
    <details><summary>${t('Official sources','المصادر الرسمية')}</summary>
     <div class="m-biblio">${sourceLink(s.entry_source,t('Entry & implementation','النفاذ والتنفيذ'))}
      ${s.sources.map(a=>h`<div>${sourceLink(a.url,a.title)}<small>${a.pages?.length>0&&t('PDF pp. ','الصفحات ')}${a.pages?.join('–')} ${a.retrieved}</small></div>`)}
      ${s.references.map(r=>h`<div>${sourceLink(r.url,r.title)}<small dir="auto">${r.where}</small></div>`)}
     </div></details>
    <details><summary>${t('Version & checksums','الإصدار والبصمات')}</summary>
      ${[[t('Edition','الإصدار'),n.version],[t('Index','الفهرس'),n.payload_sha256],[t('Selected source','المصدر'),n.source_sha256],
      [t('Import supplement','ملحق الاستيراد'),n.import_pack?.sha256],[t('Row','البند'),n.line_sha256],[t('Review','المراجعة'),n.check_sha256]].map(([key,v])=>v&&h`<p>${key} · SHA-256<br><code dir="ltr">${v}</code></p>`)}
      <a href="${n.import_pack?'/api/v1/rulepacks/snapshot':'/api/v1/rulepacks/destinations/'+n.country+'.json.gz'}" download>
       ${t('Download schedule index','تنزيل فهرس الجدول')}</a>
      ${n.import_pack&&h`<br><a href="/api/v1/rulepacks/imports/${n.import_pack.file}" download>
       ${t('Download import supplement','تنزيل ملحق الاستيراد')}</a>`}
      ${Object.entries({...n.supplements,...n.shipment_controls}).map(([key,hash])=>h`<p>
       <a href="/api/v1/rulepacks/destinations/${key}" download><bdi>${key}</bdi></a><br>
       <code dir="ltr">${hash}</code></p>`)}
      <p class="muted">${t('Hash the decompressed JSON bytes.','احسب البصمة لبيانات JSON بعد فك الضغط.')}</p></details>
    </div>`}
    <section class="card">
    ${choices.length>0&&h`<label>${t('Check an example','فحص مثال')}
      <select id="m-example"><option value="">${t('Choose a line','اختر بنداً')}</option>
       ${choices.map(c=>h`<option value="${c.code}">${c.code} · ${c.label}</option>`)}</select></label>`}
    ${n.country==='NZ'&&h`<div class="m-samples">
      ${example(n.corridor,'3304990019D',t('Skin care · check letter','عناية بالبشرة · حرف التحقق'))}
      ${example(n.corridor,'9405410500',t('Spotlights · conflict','أضواء كاشفة · تعارض'))}
      ${example(n.corridor,'2105002100',t('Ice cream · excise','مثلجات · ضريبة انتقائية'))}
    </div>`}
    ${n.country==='JO'&&h`<div class="m-samples">
      ${example(n.corridor,'39233090000',t('Bottles · declaration','قوارير · البيان الجمركي'))}
      ${example(n.corridor,'0303570000',t('Repeated fish item','بند الأسماك المكرر'))}
      ${example(n.corridor,'721310000',t('Steel · short code','الصلب · رمز قصير'))}
    </div>`}
    ${planning(ctx,m,n)}
    <details><summary>${t('Ask on WhatsApp','اسأل عبر واتساب')}</summary>
     <p>${t('Send this lookup in your shipment conversation.','أرسل هذا الاستعلام في محادثة الشحنة.')}</p>
     <p dir="ltr"><code>Market ${n.country}${n.code.length>=6?' '+n.display_code+' '+n.as_of:''}</code></p>
     ${!n.pending&&h`<p dir="ltr"><code>Shipment example ${n.country}</code></p>`}
     <a href="${ctx.href('whatsapp')}">${t('Open agent','افتح الوكيل')} ${icon('arrow',15)}</a></details>
   </section>
 </aside>`
}
function results(ctx,x,m){
 const n=x.national
 return h`<div class="m-layout">
   <section class="card m-answer">
     <div class="m-title"><h2>${destination(n.corridor)} ${n.code&&bdi(n.display_code)}</h2>
       ${n.digits&&h`<span>${n.country==='JO'?t('10 treaty · 11 customs','10 للاتفاقية · 11 للجمارك'):n.country==='CR'?t('10 treaty · 12 TICA','10 للاتفاقية · 12 لنظام TICA'):t(n.digits+' digits',n.digits+' خانات')}</span>`}</div>
     ${outcome(n,x.support,x.general_illustration,x.stage_scenarios)}
     ${shipmentTests(ctx,n)}
     ${materialInputs(x)}
     ${rows(x)}
   </section>
   ${side(ctx,x,m)}
  </div>`
}
export async function render(ctx){
 const el=ctx.el
 const url=new URL(location.href)
 const find=key=>[...ctx.data.treaties,...ctx.data.signed_pending].find(x=>x.corridor===key)
 const chosen=()=>url.searchParams.get('market')
 const lot=ctx.case?.shipment
 const product=ctx.passports.find(x=>x.id===url.searchParams.get('product'))
 const active=product?.shipment||lot
 const initial={market:chosen()||active?.destination_corridor||'',
    hs:url.searchParams.get('hs')??(!chosen()&&active?.product_hs_code||''),
    date:url.searchParams.get('date')||(!chosen()&&(active?.expected_import_date||active?.expected_shipment_date))||ctx.day}
 if(!find(initial.market))initial.market=''
 el.innerHTML=String(controls(ctx,initial))
 const form=el.querySelector('form'),f=form.elements,output=el.querySelector('#m-results')
 const alert=el.querySelector('#m-alert'),list=el.querySelector('#m-register')
 let prior=f.market.value,pending=0
 const keyboard=()=>{
   f.hs.inputMode=['UAE-NZ','UAE-IL'].includes(f.market.value)?'text':'numeric'
   f.hs.placeholder=f.market.value==='UAE-NZ'?'3304.99.00.19D':f.market.value==='UAE-IL'?'4819200000/7':'3304.99'
 }
 keyboard()
 const paint=()=>list.innerHTML=String(register(ctx,f.market.value))
 const reset=()=>{pending++;output.replaceChildren();output.setAttribute('aria-busy','false');alert.hidden=true}
 function family(){
   const entered=prior==='UAE-NZ'?f.hs.value.replace(/[a-z]$/i,''):
        prior==='UAE-IL'?f.hs.value.replace(/\s*\/\s*[0-9٠-٩۰-۹]$/,''):f.hs.value
   const prefix=guard(entered.replace(/[٠-٩۰-۹]/g,d=>String(d.charCodeAt(0)%16)))
   if(f.market.value!==prior){f.hs.value=prefix.length>=6?prefix.slice(0,6):'';f.value.value=''}
   prior=f.market.value
   keyboard()
 }
 async function search({offset=0,focus=true}={}){
   if(!form.reportValidity())return
   const m=find(f.market.value)
   if(!m)return
   const request=++pending
   output.setAttribute('aria-busy','true')
   alert.hidden=true
   const body={hs:f.hs.value.trim(),on:f.day.value,value:f.value.value?Number(f.value.value):null,offset}
   try{
     const r=await fetch('/api/markets/'+m.corridor+'/compare',{method:'POST',signal:ctx.signal,cache:'no-store',
                     headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
     const x=await r.json()
     if(request!==pending||ctx.signal.aborted)return
     if(!r.ok)throw new Error(typeof x.detail==='string'?x.detail:t('Check the code, date and amount.','تحقق من الرمز والتاريخ والمبلغ.'))
     const n=x.national
     prior=n.corridor;keyboard()
     const loc=new URL(location.href)
     for(const [key,v] of Object.entries({market:n.corridor,hs:n.display_code,date:n.as_of,offset:offset||null})){
       if(v)loc.searchParams.set(key,v)
       else loc.searchParams.delete(key)
     }
     history.replaceState({},'',loc)
     output.innerHTML=String(results(ctx,x,m))
     bindMaterialInputs(ctx,output,x)
     bindShipmentTests(ctx,output,n,body.value,ship=>{
       f.hs.value=ship.product_hs_code
       f.day.value=ship.expected_import_date
       f.value.value=ship.customs_value_aed
       search()
     })
     paint()
     if(focus){output.focus({preventScroll:true});output.scrollIntoView({block:'start'})}
   }catch(e){
     if(e.name==='AbortError'||request!==pending)return
     output.replaceChildren()
     alert.hidden=false
     alert.textContent=rtl()?'تحقق من السوق والرمز والتاريخ والمبلغ وأعد المحاولة.':e.message
   }finally{if(request===pending)output.setAttribute('aria-busy','false')}
 }
 form.onsubmit=e=>{e.preventDefault();search()}
 form.oninput=()=>reset()
 f.market.onchange=()=>{family();paint()}
 el.addEventListener('change',e=>{if(e.target.id==='m-example'&&e.target.value){f.hs.value=e.target.value;search()}})
 el.onclick=ev=>{
  const b=ev.target.closest('button[type="button"]')
  if(!b)return
  const d=b.dataset
  if(d.example){f.market.value=d.example;family();f.hs.value=d.hs}
  else if(d.market){f.market.value=d.market;family()}
  else if(d.code)f.hs.value=d.code
  else if(d.offset)return search({offset:Number(d.offset)})
  else if('lot' in d&&lot){
    f.market.value=lot.destination_corridor;prior=f.market.value;f.hs.value=lot.product_hs_code
    f.value.value=lot.customs_value_aed??'';f.day.value=lot.expected_import_date||lot.expected_shipment_date||ctx.day
  }else return
  search()
 }
 paint()
 if(find(initial.market))await search({focus:false,offset:Number(url.searchParams.get('offset'))||0})
}
