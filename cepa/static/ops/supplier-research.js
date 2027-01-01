import {h,t,rtl,num,sourceLink} from '../ui.js'
import {icon} from '../channel-view.js'

const locale=()=>rtl()?'ar-AE':'en'
const places=new Map()
const emirates=new Map()
function country(code){
 if(emirates.has(code))return emirates.get(code)
 if(code==='UAE-EAEU')return t('All five EAEU members','دول الاتحاد الاقتصادي الأوراسي الخمس')
 if(!places.has(locale()))places.set(locale(),new Intl.DisplayNames([locale()],{type:'region'}))
 return places.get(locale()).of(code)
}
const lineOf=(c,code)=>c.data.research_lines.find(x=>x.id===code)
const text=s=>h`<bdi dir="auto">${s}</bdi>`
const words=(map,key)=>map[key]?t(...map[key]):String(key).replaceAll('_',' ')
const kind=k=>words({
 company:['Company page','صفحة الشركة'], trade_body:['Industry body','هيئة قطاعية'],
 government:['Government record','سجل حكومي'],directory:['Directory','دليل'],
 certifier:['Certificate issuer','جهة إصدار الشهادة'],lei:['Legal Entity Identifier','معرّف الكيان القانوني']
},k)
const band=k=>words({
 stated:['Details listed','التفاصيل مذكورة'],corroborated:['Multiple sources','عدة مصادر'],
 partial:['Confirm specifications','تحقّق من المواصفات'],subset:['Part of this line','جزء من البند'],hold:['On hold','معلّق']
},k)
const role=k=>words({
 manufacturer:['Listed as manufacturer','مدرج كمصنّع'],distributor:['Distributor','موزع'],
 exporter:['Exporter','مصدّر'],unknown:['Role to confirm','الدور غير مؤكد']
},k)
const concern=k=>words({
 clarify_measurement:['Use one value for each measurement, such as 1500 ml or 1.5 ml.','استخدم قيمة واحدة لكل قياس مثل 1500 مل أو 1.5 مل.'],
 incompatible_assembly:['These parts have different connection sizes. Confirm the required finish.','مقاسات الوصلات مختلفة. حدد المقاس المطلوب.'],
 clarify_market:['Choose one supplier country or emirate. Keep buyer destinations and exclusions separate.',
    'حدّد دولة أو إمارة واحدة للمورّد وافصل موقع المشتري والاستثناءات.'],
 clarify_exclusion:['Separate required features from exclusions. For example, “50 ml bottle (no PET)”.',
    'افصل المواصفات المطلوبة عن الاستثناءات. مثال «عبوة ٥٠ مل (بدون PET)».'],
 origin_required:['Company location alone cannot establish product origin. Search by component and request evidence of origin.',
   'موقع الشركة لا يثبت منشأ المنتج. ابحث عن المكوّن ثم اطلب دليل المنشأ.'],
 inactive:['Inactive record','سجل غير نشط'],stale:['Dated evidence','دليل قديم'],expired:['Expired evidence','دليل منتهي الصلاحية'],
 future:['Date outside review period','التاريخ خارج فترة المراجعة'],
 name_match:['Possible UN name match. Stop for review.','تشابه اسم مع قائمة الأمم المتحدة. أوقف الإجراء للمراجعة.'],
 registration_conflict:['Conflicting registration numbers','تعارض أرقام التسجيل'],
 website_conflict:['Different company domains','تضارب نطاقات الشركة'],
 ambiguous_alias:['Conflicting company identities','تعارض هويات الشركة'],
 sector_only:['Industry listed, item unproven','القطاع مذكور والمنتج غير مثبت'],
 family_only:['Only a broad product match','تطابق الفئة العامة فقط'],
 specification_conflict:['Conflicting specification','المواصفات متعارضة'],
 different_size_basis:['Nominal and measured sizes need a technical cross-check','يجب التحقق فنياً من المقاس الاسمي والمقاس الفعلي'],
 different_heading:['Different HS heading','بند جمركي مختلف'],excluded:['Excluded or previously approached','مستبعد أو سبق التواصل معه'],
 maker_unconfirmed:['Manufacturer unconfirmed','جهة التصنيع غير مؤكدة'],
 no_product_evidence:['No item evidence','لا دليل على المنتج'],
 current:['Current check','فحص حالي'],check_list:['Recheck the current list','راجع القائمة السارية'],
 recheck_source:['Latest refresh failed. Showing the last dated observation.','تعذر آخر تحديث. يظهر آخر سجل مؤرخ.'],
 confirm_lot:['Confirm quantity and units','تحقق من الكمية والوحدات'],partial_line:['Only part of the line is covered','تمت تغطية جزء من البند'],
 quantity:['Check quantity','راجع الكمية'],moq:['Check minimum order','راجع الحد الأدنى للطلب'],
 lead_time:['Missing delivery time','مدة التسليم غير مذكورة'],late:['Delivery misses the deadline','التسليم بعد المهلة'],
 over_budget:['Above the extra cost limit','تجاوز الحد المسموح للتكلفة الإضافية'],
 quote_validity:['Check quote validity','تحقق من صلاحية العرض'],price:['Check price basis','تحقق من أساس السعر'],
 cost_scope:['Check included charges','تحقق من التكاليف المشمولة'],unsafe:['Untrusted instructions','تعليمات غير موثوق بها'],
 withdrawn:['Offer withdrawn','عرض مسحوب'],refused:['Request declined','طلب مرفوض'],
 identity:['Different offer or supplier','عرض أو مورد مختلف'],uncertain:['Terms unclear','الشروط غير واضحة']
},k)
const status=k=>words({
 registry_active:['Active in a government source','نشط بحسب مصدر حكومي'],
 government_listing:['Government listing','مدرج في سجل حكومي'],
 external_listing:['Industry or certification listing','مسجل في قطاع أو لدى جهة اعتماد'],
 unconfirmed:['Registration unconfirmed','التسجيل غير مؤكد'],
 lei_active:['Active LEI record','سجل معرّف الكيان القانوني نشط'],
 inactive:['Reported inactive','غير نشط بحسب السجل']
},k)
const origin=k=>words({
 uae:['UAE location','موقع في الإمارات'], shipment_partner:['Shipment partner','شريك الشحنة'],
 other_market:['Outside this corridor','خارج ممر الشحنة'],overseas:['Overseas location','موقع خارجي']
},k)
const credential=k=>words({
 possible_match:['Possible name match. Manual review required.','تشابه محتمل في الاسم. يلزم التحقق اليدوي.'],
 stale:['Dated list. Recheck before proceeding.','القائمة قديمة. تحقّق قبل المتابعة.'],
 unavailable:['Name check unavailable','تعذر فحص الاسم'],
 no_exact_match:['No exact organisation name match','لا تطابق دقيق لاسم المؤسسة']
},k)
const fit=k=>words({stated:['Listed','مذكور'],partial:['To confirm','للتأكيد'],hold:['Held','معلّق']},k)
const tag=(s,flag='')=>h`<span class="sr-tag ${flag}">${s}</span>`
const lineOption=(s,k)=>h`<option value="${s.id}" ${s.id===k&&h`selected`}>${s.id} · ${s.description}</option>`
const iso=c=>h`<bdi dir="ltr" class="sr-iso">${c}</bdi>`
const tally=(count,en,ar)=>h`<bdi>${num(count)}</bdi> ${t(en,ar)}`
const samples=()=>[
 t('24/410 lotion pump','مضخة لوشن 24/410'),
 t('6063-T6 aluminium profiles','مقاطع ألمنيوم 6063-T6'),
 t('EPDM gaskets','حشيات EPDM'),
 t('Copper winding wire','سلك نحاسي للملفات')
]
function locations(register){
 for(const [code,place] of Object.entries(register.emirates))emirates.set(code,t(place.en,place.ar))
 const items=Object.keys(register.locations).filter(x=>x!=='AE').sort((a,b)=>country(a).localeCompare(country(b),locale()))
 return h`<option value="">${t('All 25 countries','كل الدول الـ25')}</option>
   <option value="AE">${country('AE')}</option>
   <optgroup label="${t('Specific emirate','إمارة محددة')}">
    ${Object.entries(register.emirates).map(([code,place])=>h`<option value="${code}">${country(code)} · ${num(place.current_product)}</option>`)}
   </optgroup>
   ${['UAE-EAEU',...items].map(code=>h`<option value="${code}">${country(code)}</option>`)}`
}
function intro(ctx,line){
 const book=ctx.data.research,rows=ctx.data.research_lines
 return h`<header class="sr-intro">
   <div class="sr-lead">
    <h2>${t('Find suppliers by component','ابحث عن مورّدين حسب المكوّن')}</h2>
    <p>${t('I check product listings and company records across the UAE and 20 trade corridors.',
      'أفحص سجلات الشركات وقوائم المنتجات في الإمارات و20 ممرّاً تجارياً.')}</p>
   </div>
   <button class="sr-jump" type="button" data-original>${icon('list',16)} ${t('Original directory','الدليل الأصلي')} <span>${book.original}</span></button>
  </header>
  <form id="sr-form" class="card" autocomplete="off">
    ${rows.length>0&&h`<div class="sr-switch">
      <button type="button" data-mode="line" aria-pressed="${String(!!line)}">${icon('box',16)}${t('This shipment','هذه الشحنة')}</button>
      <button type="button" data-mode="other" aria-pressed="${String(!line)}">${t('Another component','مكوّن آخر')}</button>
    </div>`}
    <div class="sr-fields">
      ${rows.length>0&&h`<label id="sr-line-label" ${!line&&h`hidden`}>${t('Replaceable bill line','بند قابل للاستبدال')}
        <select id="sr-line" dir="auto">${rows.map(v=>lineOption(v,line))}</select></label>`}
      <div id="sr-component-label" ${line&&h`hidden`}>
       <label>${t('Part, material or specification','القطعة أو المادة أو المواصفات')}
         <input dir="auto" id="sr-component" maxlength="640" type="search" autocomplete="off"
          placeholder="${t('e.g. 50 ml airless PET bottle','مثال عبوة PET بدون هواء 50 مل')}" ${!line&&h`required`}></label>
       <label>${t('HS · optional','الرمز · اختياري')}<input type="text" id="sr-hs" dir="ltr" inputmode="numeric" placeholder="392330" maxlength="16"></label>
      </div>
      <label>${t('Supplier location','موقع المورّد')}<select id="sr-country">${locations(book)}</select></label>
      <button type="submit" class="primary">${icon('search',17)}${t('Search','بحث')}</button>
    </div>
    <div class="sr-tools"><label><input id="sr-maker" type="checkbox"> ${t('Listed manufacturers only','المصنّعون المدرجون فقط')}</label>
       <small>${icon('lock',14)} ${t('Private search · no supplier contact','بحث خاص دون تواصل مع المورّدين')}</small>
    </div>
    <div class="sr-examples" ${line&&h`hidden`}>
      <span>${t('Try','جرّب')}</span>
      ${samples().map((s,i)=>h`<button type="button" data-example="${i}">${text(s)}</button>`)}
    </div>
    <div id="sr-saved"></div>
  </form>
  <div id="sr-alert" role="status" aria-live="polite"></div>
  <div id="sr-output"></div>
  <details class="sr-foot" id="sr-coverage"><summary>${icon('world',16)} ${t('Check country coverage and sources','استعرض التغطية والمصادر حسب الدولة')}</summary>
   <p>${t('Counts cover profiles with current product evidence. Company location alone cannot establish product origin.',
         'تشمل الأرقام الشركات التي لديها أدلة حالية على المنتجات. موقع الشركة وحده لا يثبت منشأ منتجاتها.')}</p>
   <div class="sr-regions">${Object.entries(book.locations).map(([k,v])=>h`<button type="button" data-place="${k}">
      ${iso(k)}<span>${country(k)} <small>${tally(v.current_product,'current profiles','ملفاً حالياً')}</small></span>
    </button>`)}</div>
   <p>${t('For an individual emirate, only listings naming that location are included.','عند اختيار إمارة محدّدة نعرض فقط السجلات التي تذكر موقعها.')}</p>
   <p>${t('Directory staff, companies and public bodies may describe different parts of the same group. Treat results as leads to investigate.',
         'قد تُدرج الأدلة والشركات والجهات العامة فروعاً مختلفة للمجموعة نفسها. تعامل مع النتائج كمصادر تحتاج إلى تحقق.')}</p>
   <p>${tally(book.current_product,'profiles with current product evidence','ملفاً مع دليل حالي على المنتج')} · ${tally(book.sources,'source pages and registers','صفحة وسجلاً')} ·
      ${t('Research edition','نسخة البحث')} <code>${book.edition.slice(0,12)}</code>
      ${book.refresh?.as_of&&h` · ${t('Last update','آخر تحديث')} ${text(book.refresh.as_of)}`}
    </p>
  </details>`
}
function partPanel(r,rows){
 const focus=r.request.focus
 return h`<section class="sr-parts" aria-label="${t('Component coverage','تغطية المكوّنات')}">
   ${r.parts.map((item,i)=>{
      const lead=rows.find(row=>row.id===item.best)
      return h`<div class="${focus===i?'sr-focused':''}">
        <span class="eyebrow">${t('Part','مكوّن')} ${i+1}</span>
        <b>${text(item.item)}</b>
        <small>${tally(item.leads,'possible matches','نتيجة محتملة')} · ${tally(item.stated,'with all details','بكل التفاصيل')}</small>
        ${lead?h`<button data-part="${i}" aria-pressed="${String(focus===i)}" aria-controls="sr-list">
          ${text(lead.name)}${icon('switch',14)}</button>`:
          h`<small class="sr-caution">${t('No supported supplier found','لم أجد مورّداً مدعوماً بالأدلة')}</small>`}
      </div>`
   })}</section>
   ${focus!=null&&h`<div class="sr-part-filter sr-between"><span>${t('Showing','عرض')} ${text(r.parts[focus].item)}</span>
    <button type="button" class="sr-mini" data-part="">${t('All parts together','كل المكوّنات معاً')}</button></div>`}`
}
function sourceProof(s){
 return h`<div class="sr-source" data-publisher="${s.source_id}">
    ${s.purpose==='identity'&&h`<small>${t('Company identity only','هوية الشركة فقط')}</small>`}
    ${sourceLink(s.record_url||s.url,s.title,'sr-link')}
    <small>${kind(s.kind)} · ${text(s.publisher)} · ${t('Checked','تم الفحص')} ${text(s.checked)}</small>
    <small>${text(s.listed_as)} · ${text(s.locator)}</small>
    ${s.registration&&h`<small>${t('Registration','التسجيل')} ${text(s.registration)}</small>`}
    ${s.reference&&h`<small>${text(s.reference)} ${text(s.standard||'')} ${text(s.lei_status||'')}</small>`}
    ${s.published&&h`<small>${t('Published','النشر')} ${text(s.published)}</small>`}
    ${s.expires&&h`<small>${t('Expiry or renewal','الانتهاء أو التجديد')} ${text(s.expires)}</small>`}
    ${s.codes?.length>0&&h`<small>HS ${text(s.codes.join(' · '))}</small>`}
    ${s.freshness!=='current'&&h`<small class="sr-caution">${concern(s.freshness)}</small>`}
    ${s.refresh_failed&&h`<small class="sr-caution">${concern('recheck_source')}</small>`}
    <details><summary>${t('Source fingerprint','بصمة المصدر')}</summary>
      ${s.record_url&&sourceLink(s.url,t('Original directory query','استعلام الدليل الأصلي'),'sr-link')}
      <code dir="ltr">SHA-256 ${s.sha256}</code></details>
 </div>`
}
function proof(r,lead){
 return h`<details class="sr-evidence"><summary>${t('Inspect sources','افحص المصادر')} · ${lead.sources.length}</summary>
    ${lead.sources.map(sourceProof)}
  </details><details class="sr-evidence"><summary>${t('Identity and name checks','فحص الهوية والاسم')}</summary>
   <p>${status(lead.identity)} · ${t('Confirm the actual selling entity and factory.','تحقّق من الجهة البائعة والمصنع الفعلي.')}</p>
   <p>${credential(lead.risk.result)} ${lead.risk.references.map(ref=>h`<bdi>${ref}</bdi> `)}</p>
   ${sourceLink(r.screen.url,t('UN consolidated list','قائمة الأمم المتحدة الموحّدة'),'sr-link')} ${text(r.screen.edition||'')}
   <p>${t('The check covers organisation names and aliases only. Review owners, related parties, local lists and restrictions separately.',
           'يفحص البحث أسماء المؤسسات وأسماءها البديلة فقط. راجع المالكين والجهات المرتبطة والقوائم والقيود المحلية بشكل منفصل.')}</p>
   ${sourceLink(r.screen.uae_check_url,t('UAE Executive Office','المكتب التنفيذي في الإمارات'),'sr-link')}
   <small>${text(lead.id)}</small>
 </details>`
}

function matchLine(r,row,i){
 const part=r.parts[i],hit=row.matches.find(x=>x.part===i)
 const labels=hit?.display[rtl()?'ar':'en']
 const evidence=hit&&row.sources.find(s=>s.source_id===hit.source_id)
 return h`<li>
   <div class="sr-between"><strong>${text(part.item)}</strong>${tag(hit?fit(hit.status):t('Missing','غير متوفر'),hit?.status!=='stated'?'pending':'')}</div>
   ${hit?h`<p>${text(hit.product)} · ${evidence&&sourceLink(evidence.record_url||evidence.url,evidence.publisher,'sr-link')}</p>
    ${hit.reference&&h`<small>${t('Reference','المرجع')} · ${text(hit.reference)}</small>`}
    ${hit.supplied_with!=null&&h`<small class="sr-caution">${t('Included in the assembly only. Separate supply is unconfirmed.','مدرج ضمن وحدة مجمّعة فقط. التوريد المنفصل غير مؤكد.')}</small>`}
    ${hit.unconfirmed.length>0&&h`<p class="sr-caution">${t('Confirm','تحقّق من')} ${text(labels.unconfirmed.join(' · '))}</p>`}
    ${hit.conflicts.length>0&&h`<p class="sr-caution">${t('Different specification','اختلاف المواصفات')} · ${text(labels.conflicts.join(' · '))}</p>`}
    ${hit.reason.map(w=>h`<small class="sr-caution">${concern(w)}</small>`)}
    ${hit.corroborated_family&&h`<small>${hit.corroborated_terms?
      t('Multiple sources list these details.','عدة مصادر تذكر التفاصيل نفسها.'):
      t('Other sources support the product family only.','تؤيد مصادر أخرى فئة المنتج فقط.')}</small>`}`:
    h`<small>${t('No supporting product listing.','لا توجد أدلة لهذا الجزء.')}</small>`}
 </li>`
}
function profile(r,row,canEdit,hasCase){
 const pick=r.choices[row.id],held=!!row.holds.length
 const id=row.id
 return h`<section id="sr-proof" aria-label="${t('Supplier evidence','أدلة المورّد')}" tabindex="-1" class="card">
  <button data-back-to-leads class="sr-back">${icon('left',14)} ${t('Results','النتائج')}</button>
  <div class="sr-between">
   <span class="eyebrow">${country(row.country)} · ${origin(row.scope)}</span>
   ${tag(band(row.band),held?'held':row.band==='subset'||row.band==='partial'?'pending':'')}
  </div>
  <h2>${text(row.name)}</h2>
  <p class="muted">${row.city&&h`${text(row.city)} · `}${row.roles.map(role).join(' · ')}</p>
  ${row.follow_up.includes('assembly_only')&&h`<p class="sr-note">${t('This listing is for an assembled product. Confirm the exact model and how the parts fit together.','الإدراج يخص منتجاً مجمّعاً. تحقق من الطراز وتوافق المكوّنات.')}</p>`}
  ${held&&h`<div class="sr-hold">${row.holds.map(k=>h`<p>${concern(k)}</p>`)}</div>`}
  <ul class="sr-statements">${r.parts.map((_,i)=>i).sort((a,b)=>Number(b===r.request.focus)-Number(a===r.request.focus)).map(i=>matchLine(r,row,i))}</ul>
  <div class="sr-checks">
    ${icon('shield',19)}
    <div><strong>${status(row.identity)}</strong>
      <small>${t('Verify the factory, origin, capacity, terms and permission before contact.',
                 'تحقّق من المصنع والمنشأ والطاقة والشروط والإذن قبل التواصل.')}</small>
      ${row.follow_up.includes('recheck_source')&&h`<small class="sr-caution">${concern('recheck_source')}</small>`}
      ${row.risk.result!=='no_exact_match'&&h`<small class="sr-caution">${credential(row.risk.result)}</small>`}
    </div>
  </div>
  ${pick&&h`<div class="sr-note">${pick.decision==='shortlist'?
    (pick.evidence===row.fingerprint?t('Saved for this component','محفوظ لهذا المكوّن'):
       t('Saved evidence has changed. Review again.','تغيّرت الأدلة المحفوظة. راجعها مجدداً.')):
       t('Excluded from this component','مستبعد من هذا المكوّن')}</div>`}
  ${(canEdit||!held)&&h`<div class="actions">
     ${!held&&h`<button class="primary" data-draft="${id}" aria-expanded="false" aria-controls="sr-draft">${icon('docs',17)}${t('Draft questions','صياغة الأسئلة')}</button>`}
     ${canEdit&&!held&&(!pick||pick.evidence!==row.fingerprint)&&h`<button data-pick="shortlist" data-lead-id="${id}">
       ${t('Save to shortlist','إضافة إلى القائمة المختصرة')}</button>`}
     ${canEdit&&pick&&h`<button data-pick="clear" data-lead-id="${id}">${t('Remove decision','إلغاء القرار')}</button>`}
     ${canEdit&&!held&&h`<button data-pick="exclude" data-lead-id="${id}">${t('Exclude for this line','استبعاد من هذا البند')}</button>`}
  </div>`}
  <section hidden id="sr-draft" tabindex="-1"></section>
  ${proof(r,row)}
  ${!held&&hasCase&&h`<details class="sr-evidence">
    <summary>${t('Check a supplier’s reply','فحص رد المورّد')}</summary>
    <form id="sr-reply" autocomplete="off">
       <label>${t('Proposed delivery, quantity, MOQ and total price','موعد التسليم والكمية والحد الأدنى للطلب والسعر الإجمالي')}
          <textarea required id="sr-terms" rows="4" dir="auto" maxlength="5000"></textarea>
       </label>
       <p class="muted">${t('This is a private check. It cannot replace an approved quote or change the bill.',
          'مراجعة خاصة لا تستبدل عرضاً معتمداً ولا تغيّر قائمة المواد.')}</p>
       <button type="submit">${t('Check against my limits','فحص ضمن حدودي')}</button>
       <div id="sr-response" role="status"></div>
    </form></details>`}
  ${row.directory_ids.map(k=>h`<button class="sr-history" data-original="${k}">${t('View original record','عرض السجل الأصلي')} ${text(k)}</button>`)}
 </section>`
}
function showDraft(draft,ar=rtl()){
 if(!draft)return h`<p>${t('This supplier needs a fresh check.','هذا المورد بحاجة إلى تحقق جديد.')}</p>`
 return h`<div class="sr-between">
    <b>${t('Unsent draft','مسودة غير مرسلة')}</b>
    <button class="sr-mini" data-language="${ar?'en':'ar'}">${ar?'English':'العربية'}</button>
  </div>
  <p dir="${ar?'rtl':'ltr'}" lang="${ar?'ar':'en'}" id="sr-message">${ar?draft.ar:draft.en}</p>
  ${draft.only_part_of_line&&h`<p class="sr-caution">${t('Covers the matched parts only.','يشمل الأجزاء المطابقة فقط.')}</p>`}
  <small>${t('Add the approved drawing, exact grade and order quantity before use. This draft contains no budget or contact details.',
     'أضف الرسم المعتمد والمواصفات والكمية الدقيقة قبل الاستخدام. لا تحتوي المسودة على ميزانية أو بيانات تواصل.')}</small>
  <div class="actions"><button data-copy-draft>${t('Copy draft','نسخ المسودة')}</button></div>`
}
function showReply(v){
 if(v.no_follow_up)return h`<h3>${t('Do not follow up on this request','لا تتابع هذا الطلب')}</h3>
   <ul>${v.labels[rtl()?'ar':'en'].map(f=>h`<li>${f}</li>`)}</ul>
   <small>${t('No offer recorded. Nothing was sent.','لم يتم تسجيل عرض أو إرسال رسالة.')}</small>`
 return h`<h3>${v.flags.length?t('Resolve before relying on this reply','يحتاج الرد إلى مراجعة'):
    t('Review the evidence','راجع الأدلة')}</h3>
   ${v.total_aed!=null&&h`<div>${t('Reported total','المجموع الوارد')} <bdi dir="ltr">AED ${num(v.total_aed)}</bdi></div>`}
   ${v.delivery_days!=null&&h`<div>${tally(v.delivery_days,'days to deliver','يوم للتسليم')} · ${t('Required by','المطلوب قبل')} ${text(v.deliver_by)}</div>`}
   ${v.extra_aed!=null&&h`<div>${t('Extra cost','التكلفة الإضافية')} <bdi dir="ltr">AED ${num(v.extra_aed)}</bdi></div>`}
   <ul>${v.labels[rtl()?'ar':'en'].map(f=>h`<li>${f}</li>`)}</ul>
   <small>${t('Confirm identity, origin and technical fit. No quote has been recorded.',
       'تحقّق من الهوية والمنشأ والمواصفات. لم يتم تسجيل عرض.')}</small>`
}
function rowButton(row,active,choice,focus){
 const entry=row.matches.find(m=>m.part===focus)||row.matches.find(m=>!m.reason)||row.matches[0]
 return h`<button type="button" data-lead="${row.id}" aria-pressed="${String(row.id===active)}" aria-controls="sr-proof">
  ${iso(row.country)}<span><b>${text(row.name)}</b>
   <small>${text(entry?.product)}</small>
   <small>${choice?.decision==='shortlist'?h`${t('Saved','محفوظ')} · `:''}${focus!=null&&!row.holds.length?fit(entry.status):band(row.band)}</small></span>
   ${icon('switch',15)}</button>`
}
function navigation(r,held){
 const total=held?r.hold_count:r.count,base=r.page.offset,size=held?Math.min(r.page.limit,5):r.page.limit
 return h`<div class="sr-between sr-toggle">
   <div><button data-show="leads" aria-pressed="${String(!held)}">${tally(r.count,'leads','مرشحاً')}</button>
   <button data-show="held" aria-pressed="${String(held)}">${tally(r.hold_count,'held','معلّقاً')}</button></div>
   ${total>size&&h`<div><button data-page="${Math.max(0,base-size)}" ${base<=0&&h`disabled`}
       aria-label="${t('Previous page','الصفحة السابقة')}">${icon('left',14)}</button>
     <small dir="ltr">${base+1}–${Math.min(total,base+size)}</small>
     <button data-page="${base+size}" ${base+size>=total&&h`disabled`}
       aria-label="${t('Next page','الصفحة التالية')}">${icon('switch',14)}</button></div>`}
 </div>`
}
function resultSummary(r,notebook){
 const change=notebook?.edition===r.edition&&notebook?.checked===r.checked?notebook.change:null
 const showUpdate=change&&change.line===r.request.line&&!r.request.location&&
    r.request.focus==null&&!r.request.manufacturer_only
 const count=r.count,focused=r.request.focus!=null
 const complete=focused?r.parts[r.request.focus].stated:r.counts_by_level.stated+r.counts_by_level.corroborated
 const single=focused||r.parts.length===1
 const headline=r.clarify.length?t('Check this specification','تحقق من المواصفات'):
    r.source_errors.includes('no_public_evidence')?t('Public evidence is unavailable','تعذر الحصول على الأدلة العامة'):
    !r.searched?t('No current product records in this area','لا تتوفر سجلات منتجات حالية في هذه المنطقة'):
    !count?t('No supported match yet','لا يوجد تطابق مدعوم حتى الآن'):
    !complete?t('The full specification still needs confirmation','لا تزال المواصفات الكاملة بحاجة إلى تأكيد'):
    t('Review product evidence','راجع أدلة المنتج')
 const detail=r.clarify.length?r.clarify.map(concern).join(' '):!count?t('Try a different technical term or widen the location. I kept conflicting and older records on hold.',
    'جرّب مصطلحاً فنياً آخر أو وسّع النطاق. أبقيت السجلات القديمة والمتعارضة معلّقة.'):
    single?t(complete+' of '+count+' leads list the requested details.',complete+' من '+count+' مرشحاً يذكرون التفاصيل المطلوبة.'):
    t(complete+' of '+count+' leads list every part and detail. Confirm that the components work together.',
      complete+' من '+count+' مرشحاً يذكرون كل الأجزاء والتفاصيل. تحقق من توافق المكوّنات.')
 return h`<div class="sr-results-intro">
   <span class="eyebrow">${r.request.line&&h`${text(r.request.line)} · `}
     ${r.request.location?country(r.request.location):tally(r.searched,'countries','دولة')} · ${text(r.checked)}</span>
   <h2>${headline}</h2><p>${detail}</p>
    ${showUpdate&&h`<div class="sr-note">${icon('reload',16)}
       <div>${text(change.checked)} · ${text(change[rtl()?'ar':'en'])}
         ${change.candidate&&h`<button type="button" class="sr-mini" data-review-change>
           ${t('Review this match','راجع هذا المرشّح')} ${icon('switch',14)}</button>`}
       </div></div>`}
   ${r.context?.incumbent_local&&h`<p>${t('The bill names a local distributor. Choose UAE to restrict the new search to local suppliers.',
       'تشير القائمة إلى موزّع محلي. اختر الإمارات لحصر البحث بالموردين المحليين.')}</p>`}
   ${r.context?.confirm_shared_material&&h`<p>${t('Check whether the stainless requirement applies across the assembly. Separate listings need a drawing and compatibility review.',
       'تحقّق مما إذا كان الفولاذ المقاوم للصدأ مطلوباً للتجميعة كلها. راجع الرسم والتوافق بين القطع المنفصلة.')}</p>`}
   ${r.context?.units&&h`<p>${t('Requested units','الوحدات المطلوبة')} ${num(r.context.units)} · ${t('Capacity unconfirmed','الطاقة غير مؤكدة')}</p>`}
   ${r.context?.number_to_confirm&&h`<p>${num(r.context.number_to_confirm)} · ${t('Confirm quantity and units. This number is outside the technical match.',
       'أكد الكمية والوحدة. لم يُستخدم الرقم لمطابقة المواصفات.')}</p>`}
   ${(r.searched<r.scope_size||!!r.source_errors.length||!!r.refresh?.failed)&&h`<small class="sr-caution">
     ${t('Some sources could not be checked. Review the date of each observation.',
          'تعذر فحص بعض المصادر. راجع تاريخ كل سجل.')}</small>`}
 </div>`
}

export async function research(ctx,el,showOriginal){
 const $=s=>el.querySelector(s),data=ctx.data
 const notebook=ctx.case?.supplier_research
 const initial=notebook?.change?.line||notebook?.lines?.[0]?.line
 let line=lineOf(ctx,initial)?.id||data.research_lines[0]?.id||''
 let report,selected='',held=false,query,ticket=0,working=false,delayed,checkedDraft
 el.innerHTML=String(intro(ctx,line))
 const form=$('#sr-form'),input=$('#sr-component'),countryBox=$('#sr-country'),maker=$('#sr-maker')
 const output=$('#sr-output'),alert=$('#sr-alert'),saved=$('#sr-saved')
 const small=()=>matchMedia('(max-width:790px)').matches
 function scroll(el){
   if(el){el.focus({preventScroll:true});el.scrollIntoView({block:'start',behavior:'instant'})}
 }
 function invalidate(){
   clearTimeout(delayed)
   report=query=checkedDraft=null
   ++ticket;working=false
   alert.textContent=''
   output.replaceChildren()
   form.setAttribute('aria-busy','false')
 }
 function drawSaved(){
   const picks=line&&data.research_choices[line]||{}
   const list=Object.entries(picks)
   saved.innerHTML=String(list.length?h`<details>
    <summary>${t('Decisions for this line','قرارات هذا البند')} · ${list.length}</summary>
    ${list.map(([id,p])=>h`<div class="sr-between">
      <div>${text(p.name||id)}<small>${p.decision==='shortlist'?t('Shortlisted for review','مرشح للمراجعة'):t('Excluded','مستبعد')} · ${text(p.reviewed)}</small></div>
      <div class="sr-row">
      <button type="button" class="sr-mini" data-saved="${id}">${t('Recheck','إعادة الفحص')}</button>
      ${!ctx.case?.correction&&h`<button type="button" class="sr-mini" data-pick="clear" data-lead-id="${id}">${t('Remove decision','إلغاء القرار')}</button>`}
      </div>
    </div>`)}
    <small>${t('Saving a lead never authorises a request. Exclusion applies to this research line only.',
        'حفظ جهة لا يسمح بإرسال طلب. الاستبعاد يخص البحث في هذا البند فقط.')}</small>
    </details>`:'')
 }
 function setLine(k){
   invalidate()
   line=k
   if($('#sr-line-label'))$('#sr-line-label').hidden=!line
   $('#sr-component-label').hidden=!!line
   input.required=!line
   $('.sr-examples').hidden=!!line
   for(const choice of el.querySelectorAll('[data-mode]'))choice.setAttribute('aria-pressed',String((choice.dataset.mode==='line')===!!line))
   drawSaved()
 }
 function figures(){
   return {location:countryBox.value,manufacturer_only:maker.checked,
      ...line?{case_id:ctx.case.case_id,revision:ctx.case.revision,line}:
              {component:input.value.trim(),component_hs:$('#sr-hs').value.trim()}}
 }
 function byId(id){
   return [report?.selected,...report?.leads||[],...report?.held||[],...report?.additional_leads||[]].find(v=>v?.id===id)
 }
 function drawProfile(){
   checkedDraft=null
   const entry=byId(selected)
   $('#sr-side').innerHTML=String(entry?profile(report,entry,!!line&&!ctx.case?.correction,!!line):'')
   for(const b of el.querySelectorAll('.sr-results [data-lead]'))b.setAttribute('aria-pressed',String(b.dataset.lead===selected))
 }
 function draw(){
   const r=report,entries=held?r.held:r.leads,others=[...r.leads,...r.additional_leads]
   if(!byId(selected))selected=entries[0]?.id||''
   output.innerHTML=String(h`${resultSummary(r,notebook)}${r.parts.length>1&&partPanel(r,others)}
     <div class="sr-grid">
       <section id="sr-list" class="card" tabindex="-1" aria-label="${t('Supplier results','نتائج البحث')}">
         ${navigation(r,held)}
         <div class="sr-results">${entries.map(row=>rowButton(row,selected,r.choices[row.id],r.request.focus))}
          ${!entries.length&&h`<p>${held?t('No leads on hold.','لا توجد نتائج معلّقة.'):
          t('No current product match in these sources. Availability remains unknown.',
            'لا يوجد تطابق حالي ضمن هذه المصادر. لا نعرف مدى التوفر.')}</p>`}
         </div>
       </section>
       <div id="sr-side"></div>
     </div>`)
   drawProfile()
 }
 function message(err){
   if(err?.name==='AbortError')return
   if(err?.status===409)ctx.notice(t('The case or evidence changed. Refresh before continuing.','تغيّرت الشحنة أو الأدلة. حدّث الصفحة قبل المتابعة.'),true)
   else ctx.notice(t('Check the component, HS digits and current line.','راجع المكوّن وأرقام الرمز والبند الحالي.'),true)
 }
 async function search({offset=0,lead='',useHeld=false,jump=false,focus=null,pinned=false}={}){
    clearTimeout(delayed)
    if(!line&&!input.value.trim()){invalidate();return}
    const mark=++ticket
    query={...figures(),focus}
    const search_id=pinned?report?.search_id||'':''
    working=true
    form.setAttribute('aria-busy','true')
    output.setAttribute('aria-busy','true')
    alert.textContent=t('Reviewing product evidence…','جارٍ فحص أدلة المنتجات…')
    try{
       const result=await ctx.api('research',{...query,offset,selected:lead,search_id},ctx.signal)
       if(mark!==ticket)return
       report=result
       alert.textContent=''
       held=lead?!!report.selected?.holds.length:useHeld
       selected=lead
       draw()
       if(jump)scroll(lead?$('#sr-proof'):$('#sr-list'))
    }catch(e){
       if(mark===ticket){
           alert.textContent=t('No current result. Check the specification and try again.','لا توجد نتيجة حالية. راجع المواصفات وحاول مجدداً.')
           output.replaceChildren();report=null;message(e)
       }
    }finally{
       if(mark===ticket){
         form.setAttribute('aria-busy','false')
         output.setAttribute('aria-busy','false')
         working=false
       }
    }
 }
 async function reviewChange(){
    const pick=notebook?.change?.candidate
    if(!pick||!report||working||!$('[data-review-change]'))return
    const size=report.page.limit,offset=Math.floor(pick.offset/size)*size
    await search({lead:pick.id,offset,jump:true,pinned:true})
 }
 async function review(lead,reply=''){
    if(!report||working)return
    const mark=++ticket
    try{
       const result=await ctx.api('research',{...query,selected:lead,reply,search_id:report.search_id},ctx.signal)
       if(ticket!==mark||selected!==lead||(reply&&$('#sr-terms')?.value!==reply))return
       if(reply)$('#sr-response').innerHTML=String(showReply(result.response))
       else{
         const slot=$('#sr-draft')
         checkedDraft=result.draft
         slot.innerHTML=String(showDraft(checkedDraft))
         slot.hidden=false
         $('[data-draft]').setAttribute('aria-expanded','true')
         scroll(slot)
       }
    }catch(e){if(mark===ticket)message(e)}
 }
 async function pick(action,id){
    if(!line||working||ctx.case?.correction)return
    const key=line,record=byId(id)
    const evidence=action==='clear'?data.research_choices[key]?.[id]?.evidence:record?.fingerprint
    if(!evidence)return
    const originalSearch=report
    try{
      const view=action==='clear'?{}:{location:query.location,manufacturer_only:query.manufacturer_only,focus:query.focus}
      const proof=await ctx.act(action,{line:key,lead:id,evidence,edition:report?.edition||data.research.edition,
        ...view,search_id:report?.search_id||''})
      if(proof.replayed)return
      const cache=data.research_choices[key]??={}
      if(action==='clear')delete cache[id]
      else cache[id]={decision:action,reviewed:ctx.day,name:record.name,evidence,view}
      if(key!==line||!el.isConnected)return
      ctx.notice(action==='shortlist'?t('Saved for review. Nothing sent.','تم الحفظ للمراجعة دون إرسال.'):
        action==='exclude'?t('Excluded for this research line. I rechecked the alternatives.','استُبعد لهذا البند. راجعت البدائل.'):
        t('Decision removed. No contact authorised.','أُلغي القرار دون إذن تواصل.'))
      drawSaved()
      if(report===originalSearch)await search({lead:action==='shortlist'?id:'',jump:true,focus:report?.request.focus??null})
    }catch(e){if(e.name==='AbortError')return}
 }
 form.onsubmit=e=>{e.preventDefault();search()}
 if($('#sr-line'))$('#sr-line').onchange=e=>{setLine(e.target.value);search()}
 for(const x of [input,$('#sr-hs')]){
   x.oninput=()=>{
     invalidate()
     if(input.value.trim()&&!$('#sr-hs').value.trim())delayed=setTimeout(()=>search(),550)
   }
 }
 for(const x of [countryBox,maker])x.onchange=()=>{invalidate();search()}
 output.oninput=e=>{
   if(e.target.id==='sr-terms'){
     if(!working)++ticket
     $('#sr-response')?.replaceChildren()
   }
 }
 output.onsubmit=e=>{
   e.preventDefault()
   if(e.target.id==='sr-reply'&&$('#sr-terms').value.trim())review(selected,$('#sr-terms').value)
 }
 el.addEventListener('click',async e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    const d=b.dataset
    if('original'in d){showOriginal(d.original);return}
    if(d.mode){
      setLine(d.mode==='other'?'':$('#sr-line').value)
      if(!line)input.focus()
      await search()
    }else if('example'in d){
      input.value=samples()[Number(d.example)]
      $('#sr-hs').value=''
      await search()
    }else if(d.place){
      countryBox.value=d.place
      $('#sr-coverage').open=false
      scroll(line?$('#sr-line'):input)
      await search()
    }else if(d.saved){
      const view=data.research_choices[line]?.[d.saved]?.view||{}
      countryBox.value=view.location||'';maker.checked=!!view.manufacturer_only
      await search({lead:d.saved,jump:true,focus:view.focus??null})
    }else if(d.pick)await pick(d.pick,d.leadId)
    else if(!report||working)return
    else if('reviewChange'in d)await reviewChange()
    else if('page'in d)await search({offset:Number(d.page),useHeld:held,jump:true,focus:report.request.focus,pinned:true})
    else if(d.show)await search({useHeld:d.show==='held',focus:report.request.focus,pinned:true})
    else if('part'in d)await search({focus:d.part===''?null:Number(d.part),jump:true})
    else if(d.lead){
      ++ticket
      selected=d.lead
      drawProfile()
      if(small()||b.closest('.sr-parts'))scroll($('#sr-proof'))
    }else if('backToLeads'in d)scroll($('.sr-results button[aria-pressed=true]')||$('#sr-list'))
    else if(d.language&&checkedDraft){
      $('#sr-draft').innerHTML=String(showDraft(checkedDraft,d.language==='ar'))
      $('[data-language]').focus({preventScroll:true})
    }else if(d.draft){
      if(!$('#sr-draft').hidden){
        $('#sr-draft').hidden=true;b.setAttribute('aria-expanded','false')
      }else await review(d.draft)
    }else if('copyDraft'in d){
       try{await navigator.clipboard.writeText($('#sr-message').textContent)
           ctx.notice(t('Draft copied. Nothing sent.','نُسخت المسودة دون إرسال.'))}
       catch{ctx.notice(t('Select the draft text to copy it.','حدد نص المسودة لنسخه.'))}
    }
 })
 ctx.signal.addEventListener('abort',()=>{clearTimeout(delayed);++ticket},{once:true})
 drawSaved()
 if(line){
   await search()
   if(location.hash==='#supplier-update')await reviewChange()
 }
}
