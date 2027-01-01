// The original register and control sample remain visible. These readings
// add the import authority's dated terms, product scope and filing details.
import {h,t,rtl,num,aed,pct,sourceLink} from '../ui.js'
import {idLaw,idStats} from './indonesia.js'

const tr=x=>x?.[rtl()?1:0]||'—'
const bdi=x=>h`<bdi dir="ltr">${x??'—'}</bdi>`
const stat=(name,x)=>h`<div><dt>${name}</dt><dd>${x}</dd></div>`
const numeric=(a,b,x)=>stat(t(a,b),num(x))
const link=(x,label)=>x&&sourceLink(x.url,label||x.title+(x.page?' · '+x.page:''))
function sources(refs,name=t('Read the source pages','اقرأ الصفحات الأصلية')){
 const seen=new Set()
 return h`<details><summary>${name}</summary><div class="m-biblio">
   ${refs.map(s=>{if(!s||seen.has(s.url))return ''
     seen.add(s.url)
     return h`<div>${link(s)}</div>`})}</div></details>`
}
export function authorityStats(n){
 const cl=n.chile_coverage,jo=n.jo_gazette_coverage,id=n.indonesia_coverage,rs=n.serbia_coverage
 if(cl)return [numeric('Customs matches','تطابق الجمارك',cl.matched),
   numeric('Recalculated rates','النسب المعاد حسابها',cl.stages),numeric('Description holds','أوصاف معلقة',cl.conflicts),
   numeric('Base comparisons','مقارنات الأساس',cl.cross_checked)]
 if(id)return [...idStats(id,numeric),numeric('Subentries','البنود الفرعية',id.split_subentries),
   numeric('Quota items','بنود الحصص',id.quota_lines),numeric('Temporary measures · items','بنود التدابير المؤقتة',id.temporary_lines)]
 if(jo)return [numeric('Gazette items','بنود الجريدة الرسمية',jo.items),
   numeric('Customs displays checked','عروض الجمارك المفحوصة',jo.agreement_views),
   numeric('Missing indicators','مؤشرات مفقودة',jo.missing_indicators)]
 if(rs){
   const e=rs.editions.find(v=>n.as_of>=v.start&&n.as_of<=v.through)
   return [numeric('Numbered concessions','تنازلات مرقمة',rs.annex_rows),
    numeric('Amendments traced','تعديلات موثقة',rs.amendment_checked),
    e&&numeric('Dated domestic codes','رموز وطنية مؤرخة',e.codes)]
 }
 return ''
}
function chile(c){
 if(c.archived)return h`<section class="m-authority" data-reader="CL">
   <h3>${t('Earlier item only','بند سابق فقط')}</h3>
   <p lang="es" dir="ltr">${c.earlier_label}</p>${link(c.sources[0])} · ${c.earlier_row}</section>`
 const q=c.customs,p=c.psr
 return h`<section class="m-authority" data-reader="CL">
   <h3>${t('Chilean Customs and Annex 2A','جمارك تشيلي والملحق ٢أ')}</h3>
   ${q.heading&&h`<p lang="es" dir="ltr" class="muted">${q.heading[1]}</p>`}
   ${q.label_issue&&h`<div class="m-warning">
     <strong>${t('Treaty','الاتفاقية')}</strong><p dir="ltr" lang="es">${c.agreement}</p>
     <strong>${t('Customs','الجمارك')}</strong><p dir="ltr" lang="es">${q.label}</p></div>`}
   ${c.schedule.length>0&&h`<dl class="m-phases">${c.schedule.map((s,i)=>h`<div class="${i===c.phase?'m-now':''}">
     <dt>${bdi(s.start)}</dt><dd>${bdi(s.percentage+'%')}${i===c.phase&&h`<small>${t('Selected period','الفترة المختارة')}</small>`}</dd></div>`)}</dl>`}
   ${c.schedule.length>0&&h`<p class="muted">${t('Published stages for qualifying goods. The final column continues. Check later changes and any lower applied duty.',
       'المراحل المنشورة للسلع المؤهلة. يستمر العمود الأخير. تحقق من التعديلات اللاحقة وأي رسم مطبق أقل.')}</p>`}
   <div class="m-biblio">${c.sources.slice(0,3).map(s=>h`<div>${link(s,s.title)}</div>`)}</div>
   ${q.earlier!=='aligned'&&h`<p class="m-warning">${q.earlier==='different'?
       t('The earlier 2022 list gives a different duty.','يختلف الرسم في قائمة ٢٠٢٢ السابقة.'):
       t('This item is absent from the earlier 2022 list.','هذا البند غائب من قائمة ٢٠٢٢ السابقة.')}</p>`}
   <div class="m-clause"><strong>${t('Origin test','اختبار المنشأ')} · ${bdi(p.key)}</strong>
     <p>${tr(p.summary)}</p>
     ${p.chemical&&h`<p class="muted">${tr(p.chemical)}</p>`}
     ${p.selectors.length>0&&h`<details><summary>${t('Original Spanish rule','القاعدة بالإسبانية')}</summary>
       ${p.selectors.map(x=>h`<div lang="es" dir="ltr"><strong>${x.key} · ${x.label}</strong>
        <p>${x.left}</p><p>${x.right}</p></div>`)}</details>`}
   </div>
   <details><summary>${t('Production, proof and records','التصنيع والإثبات والسجلات')}</summary>
    <p>${tr(c.production)}</p><p>${tr(c.proof)}</p>
    <p>${t('Use the controlling English text to resolve inconsistencies. Confirm the declaration procedure separately.',
        'عند التعارض يرجع للنص الإنجليزي. تأكد بصورة مستقلة من إجراءات البيان.')}</p>
   </details>
   ${sources([...c.sources,...p.sources,...c.formalities])}
 </section>`
}

function indonesia(i,illustration){
 if(i.phase==='before_entry')return ''
 return h`<section class="m-authority" data-reader="ID">
   ${idLaw(i,illustration,sources)}
   <h3>${t('Indonesian clearance checks','فحوص التخليص في إندونيسيا')}</h3>
   ${i.splits.length>0&&h`<p class="muted">${t('Printed alternatives for this period. No branch selected.',
      'بدائل مطبوعة لهذه الفترة. لم يُحدَّد بند فرعي.')} · ${bdi(i.period)}</p>
      ${i.splits.map(row=>h`<div class="m-clause"><strong>${tr(row.description)}</strong>
       <p>${link(row.source,row.serial)} · ${bdi(pct(row.rate_pct))}</p>
       <details><summary>${t('All stages','كل المراحل')}</summary>
       <p dir="ltr">${row.rates.map((v,j)=>h`<span class="m-tag">${j+2023}${j===10?'+':''} · ${pct(v)}</span>`)}</p></details>
      </div>`)}`}
   ${i.checks.filter(s=>['anti_dumping','plastics_certificate','first_come'].includes(s.id)).map(s=>
       h`<p>${tr(s.summary)}</p>`)}
   <details><summary>${t('Filing and documentary requirements','متطلبات التقديم والإثبات')} · ${num(i.checks.length)}</summary>
     ${i.checks.map(s=>h`<div class="m-clause" data-obligation="${s.id}"><p>${tr(s.summary)}</p>
       <div class="m-biblio">${s.sources.map(r=>h`<div>${link(r)}</div>`)}</div></div>`)}
   </details>
   ${sources(i.sources)}
 </section>`
}

function gazette(x){
 const r=x.rule,c=x.claim
 return h`<section class="m-authority" data-reader="JO">
   <h3>${t('Jordan · clearance and origin','الأردن · التخليص والمنشأ')}</h3>
   <p>${tr(c.summary)}</p>
   ${c.timing==='observed'&&h`<p>${t('Customs circular 28/2025 · field','تعميم الجمارك ٢٨/٢٠٢٥ · الحقل')} ${bdi(c.field)}
      · <bdi lang="ar">${c.code_ar}</bdi></p>`}
   ${x.lines.map(row=>h`<div class="m-clause">
     <strong lang="ar" dir="rtl">${row.label_ar}</strong>
     ${(row.context_only||row.excerpt)&&h`<p class="muted">${t('Read with parent heading and surrounding text.','راجع البند الرئيسي والنص المحيط.')}</p>`}
     <p>${link(row.source,t('Gazette p. ','الجريدة الرسمية ص. ')+row.printed_page)} · ${bdi(row.code)}</p>
     <small>${t('Printed only','مطبوع فقط')} · ${bdi('MFN '+row.mfn+' / GAFTA '+row.gafta)}</small>
   </div>`)}
   ${r&&h`<p>${tr(r.summary)}</p>
     <details><summary>${t('Origin alternatives and safeguards','بدائل المنشأ والضوابط')}</summary>
        <p>${tr(r.safeguards)}</p>
        ${r.alternatives.map(a=>h`<p class="m-clause">${tr(a.label)}</p>`)}
     </details>`}
   ${x.displays.length>0&&h`<details><summary>${t('Customs agreement columns','أعمدة الاتفاقيات الجمركية')} · ${x.displays.length}</summary>
     <p>${t('These generic labels do not identify the CEPA rate. A percent sign on its own supplies no value.',
          'هذه التسميات العامة لا تحدد رسم الشراكة. علامة النسبة المنفردة لا تقدم قيمة.')}</p>
     ${x.displays.map(s=>h`<div class="m-clause">${link(s.source,s.code)} · ${bdi(s.checked.slice(0,10))}
      <p>${t('Arab','العربية')} ${bdi(s.arab)} · ${t('Emirati','الإماراتية')} ${bdi(s.emirati)}</p></div>`)}
   </details>`}
   <details><summary>${t('Proof, free zones and records','الإثبات والمناطق الحرة والسجلات')}</summary>
     <p>${tr(c.proof)}</p><p>${tr(c.zones)}</p>
     <p>${t('Retain evidence for at least three years from issue for producers, exporters and issuers, from import for importers. Check longer local requirements.',
         'احفظ الأدلة ثلاث سنوات على الأقل من الإصدار للمنتجين والمصدرين وجهات الإصدار، ومن الاستيراد للمستوردين. تحقق من المدد الأطول محلياً.')}</p>
   </details>
   ${sources([...x.sources,...(r?.sources||[])])}
 </section>`
}

function serbia(r,n){
 const a=r.statutory,q=r.quota,chg=r.amendment,p=r.psr
 const variants={other:t('Other goods','سلع أخرى'),plant_based:t('Plant-based food','أغذية نباتية'),
   numerically_controlled:t('Numerically controlled','بتحكم رقمي')}
 return h`<section class="m-authority" data-reader="RS">
   <h3>${t('Serbian tariff · AE column','التعرفة الصربية · عمود الإمارات')}</h3>
   ${a&&h`<p>${bdi(a.start)} – ${bdi(a.through)} · ${link(a.general.source,t('Tariff page','صفحة التعرفة'))}</p>
    ${r.variants.length>0?r.variants.map(v=>h`<div class="m-clause">
      <strong>${variants[v.scope]} · ${bdi(v.category)}</strong>
      <p>${link(v.treaty.english.source,'No. '+v.treaty.english.serial)} · ${v.ae&&link(v.ae.source,
        v.ae.pct==null?v.ae.raw:pct(v.ae.pct))}</p></div>`):
      h`<p>${t('As printed','كما ورد')} · ${t('General','عام')} ${bdi(a.general.raw)}
        · AE ${bdi(r.ae_text.join(' / ')||'—')}</p>`}
    ${n.state==='comparison'&&r.pair&&h`<p>${t('Dated general duty','الرسم العام المؤرخ')} ${bdi(pct(r.pair.normal))}
      · AE ${bdi(pct(r.pair.preference))}
      ${r.illustration&&h` · ${t('Basic duty gap','فرق الرسم الأساسي')} ${aed(r.illustration.difference_aed)}`}</p>`}
   `}
   ${q&&h`<p>${t('Published ceiling','الحد المنشور')} ${bdi(num(q.quantity))} ${t('tonnes','طن')}
       · ${t('Within quota','داخل الحصة')} ${bdi(pct(q.within_pct))}
       · ${t('Outside','خارجها')} ${bdi(pct(q.outside_pct))} · ${link(q.source,t('Quota table','جدول الحصة'))}</p>`}
   ${chg&&h`<details><summary>${t('Change from','تعديل من')} ${bdi(chg.effective)}</summary>
      ${chg.explicit?h`<p>${t('Before','قبل')} ${bdi(pct(chg.before_pct))} · ${t('After','بعد')} ${bdi(pct(chg.after_pct))}</p>`:
       h`<p>${t('Confirm the amendment for this change.','تأكد من نص تعديل هذا التغيير.')}</p>`}
      <div class="m-biblio">${chg.sources.map(s=>h`<div>${link(s)}</div>`)}</div>
    </details>`}
   ${r.commitments.length>0&&h`<details><summary>${t('Annex I · numbered concessions','الملحق الأول · تنازلات مرقمة')}</summary>
     ${r.headings.map(x=>h`<p dir="ltr">${bdi(x.key)} · ${x.label}</p>`)}
     ${r.commitments.map(x=>h`<div class="m-clause"><strong dir="auto">${x.label}</strong>
       <p>${link(x.english.source,'EN '+x.english.code+' · '+x.english.serial)}
        · ${link(x.serbian.source,'SR '+x.serbian.code+' · '+x.serbian.serial)}</p>
       <p dir="ltr">${x.category} · ${x.years.join(' / ')}</p></div>`)}
     ${r.notice_codes.length>0&&h`<p>${t('Confirm the declaration code. No selection has been made.','أكد رمز البيان. لم يُحدد أي رمز.')} ${bdi(r.notice_codes.join(' / '))}</p>`}
   </details>`}
   ${p&&h`<div class="m-clause"><strong>${t('Origin test','اختبار المنشأ')} · ${bdi(p.key)}</strong>
      <p>${t(p.rule,p.rule_ar)}</p>
      ${p.issue&&h`<p class="m-warning">${t('Confirm the scope and controlling text.','تحقق من نطاق القاعدة والنص الحاكم.')}</p>`}
   </div>`}
   ${sources(r.sources)}
 </section>`
}

export function authorityReading(n,illustration){
 if(n.chile)return chile(n.chile)
 if(n.indonesia)return indonesia(n.indonesia,illustration)
 if(n.jo_gazette)return gazette(n.jo_gazette)
 if(n.serbia)return serbia(n.serbia,n)
 return ''
}
