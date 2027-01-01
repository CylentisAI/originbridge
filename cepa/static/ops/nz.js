import {h,t,num,pct,aed,sourceLink} from '../ui.js'

const left=value=>h`<bdi dir="ltr">${value}</bdi>`
const field=(name,x)=>h`<div><dt>${name}</dt><dd>${x}</dd></div>`
const ref=(a,title=a.title)=>sourceLink(a.url,title+(a.page?' · '+a.page:''))
const formula=r=>r?h`<bdi dir="ltr">${r.formula}${r.factor&&(' · A '+Number(r.factor))}
 ${r.other.map((factor,i)=>factor&&' · '+['Excise','B','C','D','E','F'][i]+' '+Number(factor))}</bdi>`:'—'

function ruleCard(x){
 const r=x.psr
 if(x.issue)return ''
 if(!r)return h`<p class="m-warning">${t('No unique product rule for this code. Confirm the HS edition and rule with Customs.',
   'لا توجد قاعدة منتج فريدة لهذا الرمز. راجع إصدار النظام المنسق والقاعدة مع الجمارك.')}</p>`
 const change={CC:t('Change of chapter · 2 digits','تغيير الفصل · خانتان'),
  CTH:t('Change of heading · 4 digits','تغيير البند · ٤ خانات'),
  CTSH:t('Change of subheading · 6 digits','تغيير البند الفرعي · ٦ خانات')}[r.ctc]
 return h`<section class="m-print" data-nz-rule>
  <div class="m-title"><h3>${t('Origin alternatives','بدائل المنشأ')} · ${left('HS '+r.key)}</h3>${ref(r.sources[0])}</div>
  <p dir="ltr">${r.rule}</p>
  ${r.structured?h`<dl class="m-money">
    ${change&&field(t('Tariff shift','التحول الجمركي'),change)}
    ${r.fob&&field(t('FOB content','المحتوى على أساس FOB'),left(pct(r.fob)))}
    ${r.exw&&field(t('Ex-works content','المحتوى بسعر المصنع'),left(pct(r.exw)))}
   </dl>
   ${r.ctc&&h`<p>${t('Check each non-originating input. The 15% tolerance counts only the inputs missing the shift. Their value still counts in any content test.',
                    'تحقق من كل مدخل غير منشأ. ينطبق سماح ١٥٪ على المدخلات التي لم تستوفِ التحول فقط وتبقى قيمتها ضمن اختبار المحتوى.')}</p>`}
   ${r.fob&&h`<p>${t('Choose one price basis. Subtract the Article 3.4 value of non-originating materials from that price and divide by the same price.',
                     'اختر أساساً واحداً للسعر. اطرح منه قيمة المواد غير المنشأة وفق المادة ٣.٤ ثم اقسم الفرق على السعر نفسه.')}</p>`}
   ${r.process.length>0&&h`<p>${t('A process alternative needs a separate technical review.',
                              'يتطلب بديل التصنيع مراجعة فنية مستقلة.')}</p>`}`:
   h`<p class="m-warning">${t('Special wording. Review the complete clause before calculation.',
                             'صياغة خاصة. راجع النص الكامل قبل الحساب.')}</p>`}
  <p class="muted">${t('Confirm substantial processing, transit and supporting records even when one alternative is met.',
                      'تأكد من التصنيع والعبور والمستندات حتى عند استيفاء أحد البدائل.')}</p>
  <details><summary>${t('Import and proof checklist','قائمة الاستيراد وإثبات المنشأ')}</summary>
   <ul>
    <li>${t('Free-zone production still has to qualify. Keep transport and non-alteration evidence.',
           'يلزم استيفاء قواعد المنشأ في المناطق الحرة أيضاً. احتفظ بأدلة النقل وعدم التغيير.')}</li>
    <li>${t('Proof in English, valid one year from issue. Check the competent authority’s certificate or the approved exporter’s authorisation. Confirm availability before relying on an electronic exchange.',
           'إثبات باللغة الإنجليزية صالح لسنة من الإصدار. راجع شهادة السلطة المختصة أو تفويض المصدر المعتمد. تحقق من توفر التبادل الإلكتروني قبل الاعتماد عليه.')}</li>
    <li>${t('The importer must hold valid proof when claiming. Keep records at least five years from issue for exporters and from import for importers. Local law may require longer.',
           'يجب أن يكون الإثبات بحوزة المستورد عند الطلب. احتفظ بالسجلات خمس سنوات على الأقل من الإصدار للمصدرين ومن الاستيراد للمستوردين وقد يتطلب القانون المحلي مدة أطول.')}</li>
    <li>${t('Keep your own archive. This workspace can expire earlier.','احتفظ بأرشيفك الخاص. قد تنتهي صلاحية مساحة العمل قبل ذلك.')}</li>
   </ul>
  </details>
 </section>`
}

export function nzReading(x,code){
 if(!x)return ''
 const i=x.item,w=x.printed,c=x.illustration
 const mismatch=x.issue
 const rules=x.psr?.sources||[]
 return h`<section class="m-print" data-nz="${x.status}">
   <div class="m-title">
    <h3>${t('NZ Customs','جمارك نيوزيلندا')} · ${left(x.snapshot)}</h3>
    ${w&&ref(x.sources[0])}
   </div>
   <div class="m-tags">
    ${x.supplied&&h`<span>${t('Entered','المُدخل')} · ${left(code+x.supplied)}</span>`}
    ${left('CusMod · '+x.customs_code+i.letter)}
    ${w&&left((w.part==='A'?'Part A':'WTD')+' · '+x.printed_code+w.letter)}
    ${i.unit&&left(i.unit)}
    ${i.supplement&&left(i.supplement)}
   </div>
   ${mismatch==='section'&&h`<p class="m-warning">${t('Section discrepancy','اختلاف القسم')} · ${left('CusMod '+i.section+' · WTD '+w.section.slice(8).toUpperCase())}</p>`}
   ${mismatch==='code'&&h`<p class="m-warning">${t('Two different items describe ozone generators. No replacement was selected.',
       'رمزان مختلفان لمولدات الأوزون. لم يتم اختيار بديل.')}</p>`}
   ${x.status==='published'&&h`<strong>${t('Printed tariff scenario','سيناريو التعرفة المنشورة')} · ${left(x.edition)}</strong>
     <dl class="m-money">
      ${field(t('Normal','العادي'),h`${left(pct(x.pair.normal))}${c&&h`<small>${aed(c.base_aed)}</small>`}`)}
      ${field(t('If qualifying','إذا استوفى الشروط'),left(pct(x.pair.preference)))}
      ${field(t('Difference','الفرق'),c?aed(c.difference_aed):t(num(x.pair.normal)+' percentage points',num(x.pair.normal)+' نقطة مئوية'))}
     </dl>
     <p class="muted">${t('Assumes the cited printed terms still apply. The dated CusMod extract covers 29 December only. Other charges excluded.',
       'بافتراض سريان الشروط المنشورة المذكورة. يخص سجل الجمارك يوم ٢٩ ديسمبر فقط. لا تشمل المقارنة الرسوم الأخرى.')}</p>`}
   ${i.levies?.length>0&&h`<p class="m-warning">${t('Separate levies to check','رسوم مستقلة للتحقق')} · ${left([...new Set(i.levies.map(v=>v.type))].join(', '))}</p>`}
   ${w?.part_b&&h`<p class="m-warning">${t('Check excise and excise-equivalent duties, Part B.','راجع الضريبة الانتقائية والرسوم المعادلة في الجزء ب.')}</p>`}
   <details><summary>${t('Formulas and source pages','الصيغ وصفحات المصادر')}</summary>
    <p dir="ltr">NML ${formula(i.NML)} · UAE ${formula(i.UAE)}</p>
    <p>${t('Formula 1 means free, 2 requires manual calculation, 3 uses a percentage, 4 uses quantities and 5 combines terms. A missing UAE entry does not establish a concession.',
           'الصيغة ١ تعني الإعفاء و٢ تتطلب حساباً يدوياً و٣ نسبة مئوية و٤ كميات و٥ تجمع بينهما. غياب سجل للإمارات لا يثبت منح إعفاء.')}</p>
    <div class="m-biblio">${[...x.sources,...rules].map(a=>h`<div>${ref(a)}</div>`)}</div>
   </details>
  </section>
  ${ruleCard(x)}`
}
