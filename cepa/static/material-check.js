import {h, t, kv, details, aed, pct, tag, threshold, sourceLink} from './ui.js'

import {productionSummary} from './production.js'
import {ruleText} from './rule-text.js'

const routes = {
  shift:['Classification change','تغيّر التصنيف'],
  content:['Value content','نسبة القيمة'],
  shift_and_content:['Change and content','التغيّر والقيمة معاً'],
  materials_ceiling:['Materials limit','سقف المواد'],
  shift_and_ceiling:['Change and materials limit','تغيّر البند وسقف المواد معاً'],
  shift_and_alternate_ceiling:['Change and alternative limit','تغيّر البند والسقف البديل معاً'],
}
const label = (v) => routes[v] ? t(...routes[v]) : v
const test = (name, row) => row && h`<div class="fieldline">
   <strong>${name} · ${pct(row.percentage)}</strong>
   ${kv([[t('Input','المدخل'),aed(row.input_aed)],[t('Maximum','الحد الأقصى'),aed(row.limit_aed)],
      [row.within?t('Room left','الهامش المتبقي'):t('Over limit','التجاوز'),aed(row.within?row.room_aed:row.excess_aed)]])}
   </div>`
// Private exporter view. Reviewer copies are independently scoped.
export function generalRule(result){
 if(result?.national?.process_check)return productionSummary(result.national.process_check)
 const r=result?.indonesia_advisory
 if(!r?.private||r.eligibility_determined!==false||r.use_for_pricing!==false)return ''
 return h`<section class="market-test conditional-rule">
   <h3>${t('Check the Indonesian product rule','تحقّق من قاعدة المنتج الإندونيسية')}</h3>
   <p>${t(...r.summary)}</p>
   <ul>${r.details.map(pair=>h`<li>${t(...pair)}</li>`)}</ul>
   <p>${t(...r.next)}</p>
   ${details(t('Official references','المراجع الرسمية'),h`<ul>${r.sources.map(x=>h`<li>${sourceLink(x.url,x.label+' · p. '+x.page)}</li>`)}</ul>`)}
 </section>`
}
export function materialCheck(result){
 const record=result?.material_test
 if(!record?.measurements?.length&&!record?.exclusive)return ''
 return h`<section class="market-test">
   ${!result.national?.process_check&&productionSummary(record.process_check)}
   <h3>${t('Product rule by price basis','قاعدة المنتج حسب أساس السعر')}</h3>
   <p class="micro">${t('These are the numerical tests. The shipment decision also requires supporting evidence.','هذه اختبارات حسابية. يتطلب قرار الشحنة أيضاً الإثباتات الداعمة.')}</p>
   ${record.exclusive&&h`<p>${tag(record.exclusive_met?t('All relevant inputs originating','جميع المدخلات المعنية منشئة'):
         t('Exclusive origin unconfirmed','لم يتأكد منشأ جميع المدخلات'))}
         <bdi dir="auto">${ruleText(record.exclusive)}</bdi></p>`}
   ${record.manual_review&&h`<p>${t(...record.manual_review)}</p>`}
   ${record.measurements.map(m=>details(h`<bdi dir="ltr">${m.basis} · ${aed(m.price_aed)}</bdi>`,
      h`<div class="picks">${m.routes_met.length?m.routes_met.map(x=>tag(label(x))):tag(t('No tested route met','لم يتحقق أي مسار مختبر'))}</div>
         ${m.content&&kv([[t('Content','نسبة القيمة'),threshold(Number(m.content.displayed_pct),m.content.required_pct)],[t('Required','المطلوب'),pct(m.content.required_pct)]])}
         ${m.combined&&m.shift_met===false&&m.combined.content.within&&h`<p>${t('Value threshold met. The required classification change failed.','تحقّق شرط القيمة، ولم يتحقّق تغيّر التصنيف المطلوب.')} <bdi>${record.shift}</bdi></p>`}
         ${m.combined&&kv([[t('Required with the shift','المطلوب مع تغيّر البند'),pct(m.combined.required_pct)]])}
         ${m.tolerance&&test(t('Inputs without a change','مدخلات دون تغيّر')+' · '+m.tolerance.basis,m.tolerance)}
         ${m.weight&&kv([[t('Non-shifting weight · g','وزن المواد التي لم تتغيّر · غ'),m.weight.failed_g],[t('Maximum · g','السقف · غ'),m.weight.limit_g]])}
         ${test(t('Same heading · EXW','نفس البند · سعر المصنع'),m.same_heading)}
         ${test(m.ceiling?.materials==='all'?t('All materials','جميع المواد'):t('Non-originating inputs','المدخلات غير المنشئة'),m.ceiling)}
         ${test(t('Alternative with a shift','البديل المشروط بتغيّر البند'),m.parallel?.ceiling)}
         ${m.relief&&m.relief.state!=='unused'&&h`<p>${t('Tolerance also requires checking the maximum for all non-originating materials.','لاستعمال السماحية يجب التحقق أيضاً من سقف مجموع المدخلات غير المنشئة.')}</p>`}`,
         record.measurements.length===1))}
    ${record.omitted_routes?.map(note=>h`<p dir="auto" class="micro">${note}</p>`)}
   </section>`
}
