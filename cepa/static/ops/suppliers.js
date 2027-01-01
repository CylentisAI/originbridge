import {h,t,rtl,num,days,sourceLink} from '../ui.js'
import {icon} from '../channel-view.js'
import {research} from './supplier-research.js'
import {destination} from '../destinations.js'

const market=k=>k==='AE'?t('United Arab Emirates','الإمارات العربية المتحدة'):destination(k)
const categoryNames={
 cosmetic_packaging:['Cosmetics packaging','عبوات مستحضرات التجميل'],
 plastic_caps_closures:['Caps and closures','الأغطية والسدادات البلاستيكية'],
 rigid_plastic_bottles:['Rigid bottles','العبوات البلاستيكية الصلبة'],
 food_packaging:['Food packaging','تغليف الأغذية'],
 flexible_barrier_packaging:['Barrier films','أغشية التغليف العازلة'],
 fragrance_oils_actives:['Oils and active ingredients','زيوت العطور والمكوّنات الفعّالة'],
 cosmetic_formulation:['Formulation','تركيبات التجميل'],
 aluminum_extrusions:['Aluminium extrusion','بثق الألمنيوم'],
 structural_profiles:['Structural profiles','المقاطع الإنشائية'],
 metal_enclosures:['Metal enclosures','الحاويات المعدنية'],
 hvac_components:['HVAC parts','قطع التكييف والتهوية'],
 copper_windings_cable:['Copper and cable','الملفات والكابلات النحاسية'],
 electrical_components:['Electrical components','المكوّنات الكهربائية'],
 valve_assemblies:['Valve assemblies','تجميعات الصمامات'],
 brass_steel_castings:['Metal castings','مسبوكات النحاس والفولاذ']
}
const cat=k=>categoryNames[k]?.[rtl()?1:0]||k.replaceAll('_',' ')
const clean=s=>String(s).normalize('NFKC').toLowerCase()
 .replace(/[٠-٩۰-۹]/g,d=>d.charCodeAt(0)%16).replace(/[أإآ]/g,'ا').replace(/[^\p{Letter}\p{Number}]+/gu,' ').trim()
const words=f=>clean([f.name,f.zone_or_city,f.supplier_id,market(f.country),...f.specialties,
 ...f.categories.flatMap(k=>[k,...(categoryNames[k]||[])]),...f.hs_prefixes].join(' '))
const delta=f=>{
 const x=f.indicative_price_delta_pct
 return Number.isFinite(x)?h`<bdi dir="ltr">${x>0?'+':''}${num(x)}%</bdi>`:'—'
}
const title=f=>h`<bdi dir="auto">${f.name}</bdi>`
const selected=f=>f?.supplier_id
const locationLine=f=>h`<bdi dir="auto">${f.zone_or_city}</bdi>`
const sourceLabel=()=>t('Original directory note','الملاحظة الأصلية في الدليل')
const pair=(label,content)=>h`<div><dt>${label}</dt><dd>${content}</dd></div>`
const notice=()=>t('Lead times and prices are planning assumptions. Confirm the factory, origin, capacity and terms directly before relying on a lead.',
 'المدة والسعر تقديرات للتخطيط. تحقّق من المصنع والمنشأ والطاقة الإنتاجية والشروط قبل الاعتماد على بيانات المورد.')
function matches(f,lot){
 if(!lot)return ''
 return h`<div class="s-links"><h3>${t('In this shipment','في هذه الشحنة')}</h3>
    ${f.related.length?f.related.map(m=>h`<p><bdi>${m.line}</bdi> · ${m.category&&m.heading?t('Category and HS match','تطابق الفئة والرمز'):
      m.heading?t('HS match only','تطابق الرمز فقط'):t('Category match only','تطابق الفئة فقط')}</p>`):
       h`<p>${t('No category or HS match on your cost sheet.','لا توجد فئة أو رمز متطابق في كشف التكلفة.')}</p>`}
   </div>`
}
function next(ctx,f){
 const lot=ctx.case?.shipment
 const candidate=lot?.sourcing_mode!=='exercise'&&ctx.case?.candidate_suppliers?.some(x=>x.supplier_id===f.supplier_id)
 const note=lot?.sourcing_mode==='exercise'?
    t('The exercise uses fictional suppliers. This directory stays separate from their phones.','تستخدم التجربة مورّدين افتراضيين. هذا الدليل منفصل عن هواتفهم.'):
    candidate?t('Review the approved list and your limits before allowing contact.','راجع القائمة والحدود قبل السماح بالتواصل.'):
      t('The agent checks product fit and sourcing limits before asking you to approve contact.','يتحقق الوكيل من ملاءمة المنتج وشروط التوريد قبل طلب إذن التواصل.')
 return h`<div class="s-next"><p>${note}</p>
  <div class="actions">
   ${candidate?h`<a class="primary" href="${ctx.href('negotiate')}">${t('Review supplier list','مراجعة قائمة الموردين')} ${icon('arrow',16)}</a>`:
      h`<a class="primary" href="${ctx.href('whatsapp')}">${icon('wa',18)} ${t('Ask about sourcing','اسأل عن التوريد')}</a>`}
   <a href="${ctx.href('workspace')}">${t('Model a substitution','محاكاة استبدال مكوّن')}</a>
  </div></div>`
}
function profile(ctx,f,other,n){
 return h`<div class="s-head">
   <span class="eyebrow">${market(f.country)} · ${t('Sourcing lead','مورد محتمل')}</span>
   ${n>1&&h`<button data-compare>${other?t('End comparison','إنهاء المقارنة'):t('Compare','مقارنة')} ${icon(other?'left':'switch',16)}</button>`}
   </div>
   <h2>${title(f)}</h2>
   <p class="muted">${locationLine(f)}</p>
   ${other?comparison(f,other):h`<dl class="s-facts">
    ${pair(t('Indicative lead time','فترة التوريد التقديرية'),days(f.estimated_lead_time_days))}
    ${pair(t('Modelled cost change','فرق التكلفة التقديري'),delta(f))}
    ${pair(t('Order size','حجم الطلب'),h`<bdi>${f.moq_tier}</bdi>`)}
   </dl>
   <div class="s-tags">${f.hs_prefixes.map(k=>h`<span dir="ltr">HS ${k}</span>`)}
   ${f.categories.map(k=>h`<span>${cat(k)}</span>`)}</div>
   <ul>${f.specialties.map(x=>h`<li><bdi>${x}</bdi></li>`)}</ul>
   ${sourceLink(f.website,t('Company website','موقع الشركة'),'s-site')}
   ${matches(f,ctx.case?.shipment)}
   <details><summary>${sourceLabel()}</summary>
     <p class="muted">${t('Historical lead. The company, website and figures need a fresh check.','بيانات تاريخية تتطلب تحققاً جديداً من الشركة والموقع والأرقام.')}</p>
     <p dir="auto">${f.source_note}</p>
     <code dir="ltr">${f.supplier_id}</code></details>
   ${next(ctx,f)}`}`
}
function comparison(f,o){
 const field=(name,fn)=>h`<div><dt>${name}</dt><dd>${fn(f)}</dd><dd>${fn(o)}</dd></div>`
 return h`<p class="s-vs">${t('Compared with','مقارنة مع')} <strong>${title(o)}</strong></p>
   <p class="muted">${t('Choose another lead from the list to change the second column.','اختر مورداً آخر من القائمة لتغيير العمود الثاني.')}</p>
   <dl class="s-pairs">
    ${field(t('Supplier','المورد'),title)}
    ${field(t('Location','الموقع'),locationLine)}
    ${field(t('Indicative lead time','فترة التوريد التقديرية'),r=>days(r.estimated_lead_time_days))}
    ${field(t('Modelled cost change','فرق التكلفة التقديري'),delta)}
    ${field(t('Order size','حجم الطلب'),r=>h`<bdi>${r.moq_tier}</bdi>`)}
    ${field(t('HS prefixes','بداية الرمز الجمركي'),r=>h`<bdi dir="ltr">${r.hs_prefixes.join(' · ')}</bdi>`)}
    ${field(t('Materials','المواد'),r=>r.categories.map(cat).join(' · '))}
   </dl>`
}
function row(f,a,b){
 const current=f===a||f===b
 return h`<button data-company="${f.supplier_id}" aria-pressed="${String(current)}" aria-controls="s-detail">
    <span class="s-flag" dir="ltr">${f.country}</span>
    <span>${title(f)}<small>${locationLine(f)}</small>
    ${f.related.length>0&&h`<small class="s-hit">${icon('box',14)} ${f.related.map(r=>r.line).join(' · ')}</small>`}</span>
    ${icon(current?'check':'switch',16)}</button>`
}
export async function render(ctx){
 const el=ctx.el,lot=ctx.case?.shipment,all=ctx.data.suppliers,find=k=>all.find(x=>selected(x)===k)
 const pre=new URLSearchParams(location.search).get('supplier')
 let a=find(pre),b
 const keys=[...new Set(all.flatMap(f=>f.categories))].sort((x,y)=>cat(x).localeCompare(cat(y),ctx.lang))
 el.innerHTML=String(h`<div id="sr" tabindex="-1"></div>
  <section class="sr-directory-head" id="sr-original" tabindex="-1">
   <div><span class="eyebrow">${t('Original directory','الدليل الأصلي')}</span>
    <h2>${t('20 original supplier leads','20 مورداً في الدليل الأصلي')}</h2></div>
    <button data-scout>${icon('search',16)} ${t('Component search','بحث المكوّنات')}</button>
  </section>
  <section class="card s-search">
   <div class="s-filters">
    <label>${t('Find a supplier','البحث عن مورّد')}
      <input dir="auto" id="find-firm" type="search" placeholder="${t('Name, location, product or HS','الاسم، الموقع، المنتج أو الرمز')}" autocomplete="off" maxlength="120"></label>
    <label>${t('Country','الدولة')}<select id="s-country"><option value="">${t('All locations','كل المواقع')}</option>
       ${[...new Set(all.map(f=>f.country))].map(k=>h`<option value="${k}">${market(k)}</option>`)}</select></label>
    <label>${t('Material','المواد')}<select id="s-cat"><option value="">${t('All categories','جميع الفئات')}</option>
       ${keys.map(k=>h`<option value="${k}">${cat(k)}</option>`)}</select></label>
   </div>
   <div class="s-head">
    <span role="status" id="s-count"></span>
    ${lot&&h`<label><input type="checkbox" id="s-match"> ${t('Related to this shipment','مرتبطة بالشحنة')}</label>`}
    <button data-clear-firms>${t('Clear filters','مسح التصفية')}</button></div>
  </section>
  <p class="s-notice">${icon('info',17)} <span>${notice()}</span></p>
  <div class="s-grid">
   <div class="card" id="s-list" tabindex="-1"></div>
   <section class="card" id="s-detail" tabindex="-1"></section>
  </div>
  <details class="card s-research"><summary>${t('More leads to investigate','موردون آخرون للبحث')}</summary>
    <p class="muted">${t('Additional research leads are outside the original directory and supplier shortlist.','جهات للبحث فقط خارج الدليل الأصلي وقائمة المورّدين المختصرة.')}</p>
    ${ctx.data.research_leads.map(r=>h`<p>${sourceLink(r.url,r.name,'s-site')} · <bdi>${r.focus}</bdi></p>`)}</details>`)
 const $=s=>el.querySelector(s),list=$('#s-list'),detail=$('#s-detail'),terms=$('#find-firm'),country=$('#s-country'),filterCat=$('#s-cat'),match=$('#s-match')
 const index=new Map(all.map(x=>[x,words(x)]))
 let rows=[]
 const narrow=()=>matchMedia('(max-width:790px)').matches
 function draw(){
   const url=new URL(location.href)
   if(a)url.searchParams.set('supplier',selected(a))
   else url.searchParams.delete('supplier')
   history.replaceState({},'',url)
   list.innerHTML=String(a?h`${rows.map(f=>row(f,a,b))}`:h`<p>${t('No leads match. Try a broader category or a shorter HS prefix.','لا توجد نتائج. جرّب فئة أوسع أو رمزاً أقصر.')}</p>`)
   detail.hidden=!a
   if(a)detail.innerHTML=String(h`<button class="s-back">${icon('left',16)} ${t('Supplier list','قائمة الموردين')}</button>${profile(ctx,a,b,rows.length)}`)
   else detail.replaceChildren()
 }
 function filter(){
    const q=clean(terms.value).split(' ')
    rows=all.filter(f=>(!country.value||f.country===country.value)&&(!match?.checked||f.related.length)&&
      (!filterCat.value||f.categories.includes(filterCat.value))&&q.every(k=>index.get(f).includes(k)||/^\d{4,12}$/.test(k)&&f.hs_prefixes.some(p=>k.startsWith(p))))
    if(!rows.includes(a))a=rows[0]
    b=null
    $('#s-count').textContent=t(rows.length+' of '+all.length+' leads',rows.length+' من '+all.length+' مورداً محتملاً')
    list.scrollTop=0
    draw()
 }
 function focusList(){
   const active=list.querySelector('[aria-pressed="true"]')||list
   active.focus({preventScroll:true})
   list.scrollIntoView({block:'start'})
   active.scrollIntoView({block:'nearest'})
 }
 function focusProfile(){
   detail.focus({preventScroll:true})
   if(narrow())detail.scrollIntoView({block:'start'})
 }
 terms.oninput=filter
 for(const node of [country,filterCat,match])if(node)node.onchange=filter
 el.onclick=e=>{
   const key=e.target.closest('button')
   if(!key)return
   if(key.matches('[data-scout]')){
      $('#sr').focus({preventScroll:true});$('#sr').scrollIntoView({block:'start'})
   }else if(key.matches('[data-clear-firms]')){
      terms.value=country.value=filterCat.value=''
      if(match)match.checked=false
      filter();terms.focus()
   }else if(key.matches('[data-company]')){
      const item=find(key.dataset.company)
      if(b&&item!==a)b=item
      else{a=item;b=null}
      draw()
      focusProfile()
   }else if(key.matches('[data-compare]')){
      b=b?null:rows.find(r=>r!==a)
      draw()
      focusProfile()
   }else if(key.matches('.s-back'))focusList()
 }
 function original(key){
   if(key&&find(key)){
     terms.value=country.value=filterCat.value=''
     if(match)match.checked=false
     a=find(key);filter()
     focusProfile()
   }else{
     $('#sr-original').focus({preventScroll:true})
     $('#sr-original').scrollIntoView({block:'start'})
   }
 }
 filter()
 await research(ctx,$('#sr'),original)
 if(pre&&find(pre))original(pre)
}
