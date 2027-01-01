import {h, $, t, rtl, aed, pct, num, date, sourceLink, stateName, originName, originExplanation, messageText} from '../ui.js'
import {allocation} from './supply.js'
import {icon} from '../channel-view.js'
import {comparisonBasis,basisTitle} from '../destinations.js'
import {ruleText} from '../rule-text.js'
import {carriedInputs,lotForm,pendingForm,bindLots,readLot,lotEvidence,downloadOriginal} from './lot-facts.js'
import {archive as renewals,panel as renewal,clickRenewal,submitRenewal} from './renewals.js'
const name=(raw)=>String(raw||'').replaceAll('_',' ')
const memo=new Map()
const ui=(en,ar)=>t(en,ar)
const btn=(a,label,id='',cls='pp-action')=>h`<button type="button" class="${cls}" data-pp="${a}" data-id="${id}">${label}</button>`
const input=(label,key,v='',type='text',attrs=h``)=>h`<label>${label}
  <input name="${key}" type="${type}" value="${v??''}" ${attrs} dir="auto"></label>`
const number=(label,key,v,step='0.01')=>input(label,key,v,'number',h`min="0" step="${step}"`)
const check=(label,key,value=false)=>h`<label class="pp-box"><input type="checkbox" name="${key}" ${value&&h`checked`}>${label}</label>`
const select=(title,k,options,current)=>h`<label>${title}<select name="${k}">${options.map(o=>{
 const [key,label]=Array.isArray(o)?o:[o,name(o)]
 return h`<option value="${key}" ${String(key)===String(current)&&h`selected`}>${label}</option>`
})}</select></label>`
const area=(title,k,value='',size=2)=>h`<label class="pp-wide">${title}
  <textarea name="${k}" rows="${size}" dir="auto">${value}</textarea></label>`
const submit=(label)=>h`<div class="actions"><button type="submit" class="primary">${label}</button></div>`
const shift=(day,n)=>new Date(Date.parse(day)+n*86400000).toISOString().slice(0,10)
const stage=k=>({
  sent:t('In chat','في المحادثة'),queued:t('Prepared','تم التحضير'),read:t('Acknowledged','تم الاطلاع'),
  resolved:t('Resolved','تمت المعالجة'),suppressed:t('Muted','مكتوم'),snoozed:t('Snoozed','مؤجل')
})[k]||name(k)
const status=k=>k==='HOLD_EVIDENCE'?t('Held for evidence','معلّق بانتظار الإثبات'):originName(k)
const plain=v=>v==null?'—':typeof v==='object'?JSON.stringify(v):String(v)
const table=(headers,rows)=>h`<div class="scrolltable" role="region" aria-label="${headers[0]}" tabindex="0"><table><thead><tr>${headers.map(v=>h`<th scope="col">${v}</th>`)}</tr></thead>
  <tbody>${rows.map(r=>h`<tr>${r.map(v=>h`<td>${v}</td>`)}</tr>`)}</tbody></table></div>`
function reasonLabel(value){
  const known={'Shipment assessment':'تقييم الشحنة','Documented outcome':'نتيجة موثّقة',
    'Signed shipment edition':'نسخة الشحنة الموقّعة','Updated shipment assessment':'تقييم الشحنة المحدّث'}
  return rtl()&&Object.hasOwn(known,value)?known[value]:rtl()&&value.startsWith('Declaration renewal · ')?
    value.replace('Declaration renewal · ','تجديد الإقرار · '):value
}
function versions(p){
  return h`<ol class="pp-editions">${p.history.map(v=>h`<li>
    <div><span class="eyebrow">${t('Effective','السريان')}</span>
      <strong><bdi dir="ltr">v${v.version}</bdi> · ${date(v.effective)}</strong></div>
    <div><span class="eyebrow">${t('Classification','التصنيف')}</span>
      <bdi dir="ltr">${v.market} · ${v.hs}</bdi></div>
    <div><span class="eyebrow">${t('Decision','القرار')}</span>${status(v.status)}</div>
    ${btn('inspect',t('Replay','إعادة')+' v'+v.version,v.version)}
    <small>${messageText(reasonLabel(v.reason))}</small>
  </li>`)}</ol>`
}
function claims(p){
 const v=p.verdict
 return h`<dl class="pp-status">
   <div><dt>${t('Assessment','التقييم')}</dt><dd>${status(v.status)}</dd></div>
   <div><dt>${t('Value content / test','القيمة / الشرط')}</dt><dd dir="ltr">${v.rvc_checks?.length?num(v.best_rvc_pct)+'% / '+num(v.best_rvc_required_pct)+'%':'—'}</dd></div>
   <div><dt>${t('Conditional duty difference','فرق الرسوم المشروط')}</dt><dd>${aed(v.economics?.buyer_gross_aed)}${v.economics?.available&&h`<br><small class="muted">${comparisonBasis(v.evidence?.national)}</small>`}</dd></div>
   </dl>`
}
function spec(row,index,values={}){
 const p='s'+index+'_'
 return h`<details><summary>${row.line_id} · <span dir="auto">${row.description}</span>${values.key?' · '+values.key:''}</summary>
  <div class="pp-grid">
  ${input(t('Matching key','رمز المطابقة'),p+'key',values.key||'', 'text',h`maxlength="52"`)}
  ${input(t('Exact specification','المواصفات الدقيقة'),p+'label',values.label||'')}
  ${number(t('Units per shipment','كمية لكل شحنة'),p+'qty',values.quantity,'any')}
  ${select(t('Unit','الوحدة'),p+'unit',[['each',t('Each','قطعة')],'kg','m','litre','tonne'],values.unit)}
  </div></details>`
}
function specs(ship,components={}){
 return h`<details class="pp-items"><summary>${t('Compatible components for investment modelling','مواد متوافقة لنمذجة الاستثمار')}</summary>
   <p class="muted">${t('Only use the same key for the same specification and unit. A blank key keeps the line separate. This does not share demand.','استخدم الرمز نفسه فقط لوحدة ومواصفات متطابقة. اتركه فارغاً للفصل. الطلب يبقى خاصاً.')}</p>
   ${ship.bom_lines.map((b,i)=>spec(b,i,components[b.line_id]))}</details>`
}
function readSpecs(f,ship){
 const values={}
 ship.bom_lines.forEach((b,i)=>{
   const p='s'+i+'_',key=String(f.get(p+'key')||'').trim().toUpperCase()
   if(key)values[b.line_id]={key,label:String(f.get(p+'label')||'').trim(),unit:f.get(p+'unit'),quantity:Number(f.get(p+'qty'))}
 })
 return values
}
function textAbout(p={}){
 return h`${input(t('Variant','الطراز'),'variant',p.variant)}${area(t('Product description','وصف المنتج'),'description',p.description)}`
}
function create(ctx,linked){
 const c=ctx.case
 if(!c)return h`<p class="card pp-hint">${t('Open a shipment to save your first assessment.','افتح شحنة لحفظ تقييم المنتج.')} <a href="${ctx.href('whatsapp')}">${t('WhatsApp agent','وكيل واتساب')}</a></p>`
 if(linked)return h`<div class="actions pp-hint">${btn('select',t('Shipment linked to ','الشحنة مرتبطة بـ ')+linked.sku,linked.id)}${btn('capture',t('Save updated assessment','حفظ التقييم المحدّث'))}</div>`
 return h`<details class="card pp-add" ${!ctx.passports.length&&h`open`}>
  <summary>${icon('plus',17)} ${t('Save current shipment as a product','حفظ الشحنة كمنتج')} · ${c.shipment.product_name}</summary>
  <form data-pp-form="create">
    <div class="pp-grid">
    ${input(t('Private SKU','رمز المنتج الخاص'),'sku','', 'text',h`required minlength="2" maxlength="60" placeholder="SER-50" pattern="[a-zA-Z0-9._\\/\\-]+"`)}
    ${textAbout()}
    </div>
    ${specs(c.shipment)}
    ${check(t('Notify me of changes and expiring evidence','نبهني بالتغييرات وقرب انتهاء الأدلة'),'monitor',true)}
    ${check(t('I confirm this assessment and its evidence for private reuse.','أؤكد حفظ التقييم وأدلته للاستخدام الخاص.'),'confirmed')}
    ${submit(t('Save first version','حفظ النسخة الأولى'))}
  </form></details>`
}
function settings(config){
 return h`<details class="card pp-add"><summary>${t('Notification preferences','تفضيلات التنبيه')}</summary>
 <form data-pp-form="preferences">
 ${check(t('Monitor saved products','متابعة المنتجات المحفوظة'),'enabled',config.enabled)}
 ${check(t('Deliver alerts to the shipment’s conversation','إيصال التنبيهات إلى محادثة الشحنة'),'chat',config.chat)}
 <div class="pp-grid">
 ${number(t('Quiet from · Dubai hour','بداية الهدوء · ساعة دبي'),'quiet_start',config.quiet_start,1)}
 ${number(t('Quiet until · Dubai hour','نهاية الهدوء · ساعة دبي'),'quiet_end',config.quiet_end,1)}
 ${number(t('Evidence notice · days','مهلة تنبيه الأدلة بالأيام'),'days_notice',config.days_notice,1)}
 ${number(t('Shipment notice · days','مهلة تنبيه الشحنة بالأيام'),'shipment_days',config.shipment_days,1)}
 ${number(t('Threshold buffer · points','هامش التنبيه بالنقاط'),'threshold_points',config.threshold_points)}
 ${number(t('Minimum cost move · %','أدنى تغير تكلفة · ٪'),'min_change_pct',config.min_change_pct)}
 ${select(t('Minimum chat priority','أدنى أولوية للمحادثة'),'min_priority',[[1,t('All','الكل')],[2,t('Important','مهم')],[3,t('Critical','عاجل')]],config.min_priority)}
 </div>
 <small>${t('Hours use a 0–23 clock. Equal hours turn off quiet time. Alerts stay here while chat is quiet.','استخدم من ٠ إلى ٢٣. تطابق الساعتين يلغي فترة الهدوء. تبقى التنبيهات هنا خلال الهدوء.')}</small>
 ${submit(t('Save preferences','حفظ التفضيلات'))}</form></details>`
}
function alertCard(a){
 const activate=a.monitored&&['queued','sent'].includes(a.status)
 const estimate=(value,basis)=>value==null?t('Unpriced','غير محدد'):h`${aed(value)} · ${basisTitle(basis)}`
 const refreshed='current_aed' in a&&(a.current_aed!==a.exposure_aed||a.current_basis!==a.exposure_basis)
 return h`<article class="pp-alert" data-alert="${a.id}" tabindex="-1">
   <span class="eyebrow">${a.monitored?stage(a.status):t("Monitoring paused","المتابعة متوقفة")} · ${a.priority===3?t('Urgent','عاجل'):t('Important','مهم')} · ${a.market} · v${a.version}</span>
   <h3>${messageText(t(a.en,a.ar))}</h3>
   <p>${t('Saved conditional duty difference','فرق الرسوم المشروط في السجل')} · ${estimate(a.exposure_aed,a.exposure_basis)} · ${a.shipment}
     ${refreshed&&h`<br>${t('Recheck','إعادة الفحص')} · ${estimate(a.current_aed,a.current_basis)} · ${status(a.current)}`}</p>
   <p>${messageText(t(a.action,a.action_ar))}</p>
   ${a.trial&&h`<p class="${a.trial==='QUALIFIES'?'pp-summary':'warning'}">${t('Saved assessment','التقييم المحفوظ')} · ${status(a.screened)}
     <br>${t('Trial only','تجربة فقط')} · ${status(a.trial)} · ${t('Input cost change','تغير التكلفة')} ${aed(a.delta_aed)}
     <br>${t('Conditional duty difference in this trial','فرق الرسوم المشروط في هذه التجربة')} · ${estimate(a.revised_aed,a.revised_basis)}</p>`}
   ${a.timing&&activate&&h`<div class="actions">${btn('compare-due',t('Compare editions','مقارنة الإصدارين'),a.id)}</div>`}
   ${a.draft&&h`<details data-draft><summary>${a.renewal?.request?t('Renewal replies and alternatives','ردود التجديد والبدائل'):t('Review renewal draft and alternatives','راجع طلب التجديد والبدائل')}</summary>
     ${!a.renewal?.parts&&h`<label>${a.renewal?.request?t('Request','الطلب'):t('Private draft · unsent','مسودة خاصة لم تُرسل')} · <bdi>${a.recipient}</bdi>
       <textarea readonly rows="5">${a.renewal?t(a.renewal.prompt.en,a.renewal.prompt.ar):t(a.draft,a.draft_ar)}</textarea></label>
     ${(!a.renewal||a.renewal.available)&&h`<div class="actions">${btn('copy',t('Copy request','نسخ الطلب'),a.id)}</div>`}`}
     ${renewal(a)}
     <h4>${t('Other leads · estimated, subject to specification','جهات بديلة تقديرية تتطلب مطابقة المواصفات')}</h4>
     ${a.alternatives.length?table([t('Lead','المورد'),t('Days','الأيام'),t('Minimum','الحد الأدنى')],a.alternatives.map(p=>[sourceLink(p.source,p.name),p.days,p.moq==='Confirm by RFQ'?t('Confirm by RFQ','يُحدّد بطلب تسعير'):p.moq])):
       h`<p>${t('No compatible alternate lead in the directory.','لم يعثر الدليل على مورد بديل مطابق.')}</p>`}
   </details>`}
   <details><summary>${t('Evidence and basis','الأدلة والأساس')}</summary>
   <p><bdi>${ruleText(a.rule)}</bdi> · ${messageText(a.evidence.map(plain).join(' · '))}</p>
   <code dir="ltr">${a.basis_digest}</code>
   ${a.observations&&table([t('Line','البند'),t('Before','السابق'),t('Proposed','المقترح'),t('Source','المصدر')],
     a.observations.map(o=>[o.line_id,o.kind==='supplier'?o.previous:aed(o.prior_aed),o.kind==='supplier'?o.supplier:aed(o.new_aed),o.source]))}
   ${a.observations&&h`<details><summary>${t('Full observation','التفاصيل الكاملة')}</summary><pre>${JSON.stringify(a.observations,null,2)}</pre></details>`}
   </details>
   <div class="actions">${activate?[btn('acknowledge',t('Acknowledge','تم الاطلاع'),a.id),btn('snooze',t('Remind in 24h','ذكّرني بعد ٢٤ ساعة'),a.id),
    btn('suppress',t('Mute this change','كتم هذا التغيير'),a.id)]:a.monitored&&a.status!=='resolved'&&btn('reopen',t('Reopen','إعادة فتح'),a.id)}
    ${a.proposed&&activate&&btn('adopt',t('Review changed inputs','مراجعة المواد المتغيرة'),a.id)}</div></article>`
}
function editLine(b,i){
 const k='l'+i+'_'
 return h`<details><summary>${b.line_id} · ${b.description} · ${aed(b.cost_aed)}</summary><div class="pp-grid">
   ${input(t('Description','الوصف'),k+'description',b.description)}
   ${input(t('Supplier','المورد'),k+'supplier_name',b.supplier_name)}
   ${input(t('Material HS code','الرمز الجمركي للمادة'),k+'hs_code',b.hs_code)}
   ${input(t('Origin · ISO 2','المنشأ · رمز البلد'),k+'origin_country',b.origin_country)}
   ${number(t('Cost · AED','التكلفة بالدرهم'),k+'cost_aed',b.cost_aed,'any')}
   ${input(t('Currency','العملة'),k+'currency',b.currency)}
   ${number(t('Original amount','مبلغ العملة الأصلية'),k+'cost_foreign',b.cost_foreign,'any')}
   ${input(t('Evidence reference','مرجع الإثبات'),k+'source_reference',b.source_reference)}
   ${input(t('Declaration expiry','انتهاء الإقرار'),k+'declaration_expiry_date',b.declaration_expiry_date,'date')}
   ${check(t('Evidence checked','تم التحقق من الدليل'),k+'origin_verified',b.origin_verified)}
   ${check(t('Allow sourcing alternatives','السماح ببحث بدائل'),k+'swappable',b.swappable)}
 </div></details>`
}
function arrivalControls(s={}){
 return h`${input(t('Customs entry date · optional, otherwise dispatch','تاريخ التخليص · اختياري، وإلا يُفترض تاريخ الشحن'),'expected_import_date',s.expected_import_date,'date')}
   ${select(t('EAEU member at customs','دولة التخليص في الاتحاد الأوراسي'),'import_country',[
     ['',t('Choose the importing member','اختر الدولة المستوردة')],
     ['KZ',t('Kazakhstan','كازاخستان')],['AM',t('Armenia','أرمينيا')],['BY',t('Belarus','بيلاروسيا')],
     ['KG',t('Kyrgyzstan','قيرغيزستان')],['RU',t('Russia','روسيا')]],s.import_country||'')}
   ${select(t('Do the goods and their parts or accessories share a four-digit HS heading?','هل السلعة وأجزاؤها أو ملحقاتها في البند الجمركي نفسه من أربع خانات؟'),'parts_heading',[
     ['',t('Unconfirmed or not applicable','غير مؤكد أو لا ينطبق')],
     ['same_heading',t('Yes · same heading','نعم · البند نفسه')],['otherwise',t('No · different headings','لا · بندان مختلفان')]],s.parts_heading||'')}
   <p class="muted pp-wide" data-pp-member hidden>${t('Only Kazakhstan has domestic duty coverage. Other members require local review.',
      'تتوفر الرسوم المحلية لكازاخستان فقط. يلزم التحقق محلياً للدول الأخرى.')}</p>
   <p class="warning pp-wide" role="status" data-pp-change hidden>${t('The destination changed. Confirm the national code and review each supplier’s origin under this agreement. Earlier declarations will not carry over automatically.',
     'تغيّرت الوجهة. أكّد الرمز الوطني وراجع منشأ كل مورّد بموجب هذه الاتفاقية. لن تنتقل الإقرارات السابقة تلقائياً.')}</p>`
}
function bindArrival(form,s){
 const fields=form.elements,revise=form.dataset.ppForm==='revise'
 const market=fields.market||fields.destination_corridor,dispatch=fields.due||fields.expected_shipment_date
 const code=fields.hs||fields.product_hs_code
 const member=fields.import_country,parts=fields.parts_heading
 function changed(reset=false){
   const eaeu=market.value==='UAE-EAEU'
   member.closest('label').hidden=member.disabled=!eaeu
   member.required=eaeu
   form.querySelector('[data-pp-member]').hidden=!eaeu
   parts.closest('label').hidden=parts.disabled=!['UAE-KR','UAE-AZ','UAE-MU','UAE-VN'].includes(market.value)
   const moved=market.value!==s.destination_corridor||eaeu&&member.value!==String(s.import_country||'')
   form.querySelector('[data-pp-change]').hidden=!(reset||moved)
   if(reset&&revise){
     for(const b of form.querySelectorAll('[name$="_origin_verified"]'))b.checked=false
     for(const b of form.querySelectorAll('[name$="_declaration_expiry_date"]'))b.value=''
     form.dataset.reviewOrigins='true'
   }
 }
 function dates(){fields.expected_import_date.min=dispatch.value}
 market.addEventListener('change',()=>{
   member.value=parts.value=fields.expected_import_date.value=''
   code.value=''
   changed(true)
 })
 member.addEventListener('change',()=>changed(true))
 dispatch.addEventListener('input',dates)
 dates();changed()
}
function editProduct(ctx,p,proposed){
 const s=proposed||p.shipment
 return h`<form data-pp-form="revise" class="pp-revision">
   <p class="muted">${t('Earlier editions remain intact. A changed supplier, product or origin needs a fresh reference or an unverified status.','تبقى الإصدارات السابقة محفوظة. يتطلب تغيير مورّد أو منتج أو منشأ مرجعاً جديداً أو حالة غير متحقق منها.')}</p>
   ${proposed&&h`<p class="warning">${t('Proposed input changes are loaded. Verify the source and costs before saving.','حُمّلت تغييرات مقترحة. تحقق من المصدر والتكلفة قبل الحفظ.')}</p>`}
   <div class="pp-grid">
   ${input(t('Effective from','يسري من'),'effective',ctx.day,'date',h`required min="${ctx.day}"`)}
   ${input(t('Product','المنتج'),'product_name',s.product_name)}
   ${textAbout(p)}
   ${input(t('Production site','موقع التصنيع'),'exporter_zone',s.exporter_zone)}
   ${select(t('Manufacturing process','عملية التصنيع'),'manufacturing_operation',ctx.data.operations,s.manufacturing_operation)}
   ${select(t('Destination','الوجهة'),'destination_corridor',ctx.data.markets,s.destination_corridor)}
   ${input(t('National HS','رمز التعرفة الوطني'),'product_hs_code',s.product_hs_code)}
   ${number(t('FOB · AED','سعر التسليم على السفينة'),'fob_value_aed',s.fob_value_aed)}
   ${number(t('Ex works · AED','سعر المصنع بالدرهم'),'ex_works_value_aed',s.ex_works_value_aed)}
   ${number(t('Customs value · AED','القيمة الجمركية بالدرهم'),'customs_value_aed',s.customs_value_aed)}
   ${number(t('Labour · AED','العمل بالدرهم'),'direct_labor_aed',s.direct_labor_aed)}
   ${number(t('Overhead · AED','المصاريف العامة بالدرهم'),'direct_overhead_aed',s.direct_overhead_aed)}
   ${number(t('Annual shipments','الشحنات السنوية'),'annual_shipments',s.annual_shipments,1)}
   ${input(t('Shipment date','تاريخ الشحنة'),'expected_shipment_date',s.expected_shipment_date,'date')}
   ${arrivalControls(s)}
   ${select(t('Final production in UAE','الإنتاج النهائي في الإمارات'),'confirmed_final_manufacture_uae',
          [['',t('Unconfirmed','غير مؤكد')],['true',t('Confirmed','مؤكد')],['false',t('No','لا')]],s.confirmed_final_manufacture_uae??'')}
   </div>
   <h3 class="pp-items">${t('Bill of materials','قائمة المواد')}</h3>
   ${s.bom_lines.map(editLine)}
   ${specs(s,p.opportunity.components)}
   <details><summary>${t('Supporting evidence · document fields','الأدلة الداعمة · حقول المستندات')}</summary>
   <p>${t('Keep only documents covering this edition. Edit a source reference or date in the existing document structure.','احتفظ فقط بمستندات هذا الإصدار. عدل مرجعاً أو تاريخاً ضمن بنية المستند.')}</p>
   ${area(t('Document records · JSON','سجلات المستندات'),'supporting_docs',JSON.stringify(s.supporting_docs,null,2),11)}</details>
   ${area(t('Reason for this revision','سبب التعديل'),'reason',proposed?t('Confirmed observed input change','تأكيد تغيير في المواد'):'')}
   ${check(t('I checked the changes and their evidence.','راجعت التعديلات وأدلتها.'),'confirmed')}
   ${submit(t('Recalculate and save a new version','إعادة الحساب وحفظ إصدار جديد'))}</form>`
}

function newShipment(ctx,p){
 const s=p.shipment
 const ref=p.sku+'-'+ctx.day.replaceAll('-','')+'-'+String(p.cases.length+1)
 return h`<form data-pp-form="start"><p>${t('Reuse the production inputs. Customs value, customer and shipment documents, transit declarations and all permissions must be confirmed anew.','يُعاد استخدام مدخلات التصنيع. أكّد مجدداً القيمة الجمركية والعميل ووثائق الشحن وإقرارات العبور وجميع الموافقات.')}</p>
 ${(s.au_profit_aed!=null||s.au_other_export_costs_aed!=null)&&h`<p class="muted">${t('This new lot excludes the earlier sale’s Australian profit and export cost assumptions. Review the build-up calculation separately.',
       'تستبعد الشحنة الجديدة افتراضات الربح وتكاليف التصدير الأسترالية للبيع السابق. راجع حساب القيمة المضافة بصورة مستقلة.')}</p>`}
 <div class="pp-grid">${input(t('New shipment reference','مرجع الشحنة الجديدة'),'shipment_id',ref,'text',h`required minlength="3" maxlength="96"`)}
   ${input(t('Required shipment date','تاريخ الشحن المطلوب'),'due',shift(ctx.day,30),'date',h`required min="${shift(ctx.day,1+s.post_delivery_days)}" max="${shift(ctx.day,180)}"`)}
   ${select(t('Market','السوق'),'market',ctx.data.markets,s.destination_corridor)}
   ${input(t('National code for that market','الرمز الوطني للسوق'),'hs',s.product_hs_code,'text',h`required maxlength="24"`)}
   ${arrivalControls()}
 </div><p class="warning" data-pp-scheduled hidden role="status"></p>${carriedInputs(s)}${lotForm(ctx,ref,s.destination_corridor)}
 ${check(t('I reviewed the code and saved inputs.','راجعت الرمز ومدخلات المنتج.'),'confirmed')}
 ${submit(t('Start a new plan','بدء خطة جديدة'))}</form>`
}
function detail(ctx,p,proposed){
 const s=p.shipment, v=p.verdict
 return h`<div class="card">
    <div class="pp-title"><div><span class="eyebrow"><bdi>${p.sku} · v${p.version}</bdi> · ${p.basis==='exercise'?t('Exercise','محاكاة'):p.basis}</span><h2 dir="auto">${p.name}</h2>
    <p class="muted"><bdi>${p.variant}</bdi> · <bdi>${s.destination_corridor}</bdi> · <bdi>${s.product_hs_code}</bdi> · <bdi dir="${rtl()?'rtl':'ltr'}">${date(p.effective_on)}</bdi></p></div>
    ${btn('monitor',p.monitored?t('Pause alerts','إيقاف التنبيهات'):t('Resume alerts','استئناف التنبيهات'),p.id)}</div>
    ${p.description&&h`<p dir="auto">${p.description==='Fictional production case · simulated only'?t(p.description,'حالة إنتاج افتراضية للمحاكاة فقط'):p.description}</p>`}
    ${claims(p)}
    <p>${originExplanation(v,s)}</p>
    ${rtl()&&v.plain_english_summary&&h`<details><summary>النص الإنجليزي الأصلي</summary><p lang="en" dir="ltr">${v.plain_english_summary}</p></details>`}
    <div class="actions">${btn('start',t('Use for new shipment','استخدام لشحنة جديدة'),'','primary')}
       ${btn('revise',t('New version','نسخة جديدة'))}${btn('observe',t('Log a change','تسجيل تغير'))}</div>
    ${p.latest>p.version&&h`<p class="warning">${t('A later dated version is scheduled. Compare it in the history before editing.','يوجد إصدار لاحق مجدول. راجعه في السجل قبل التعديل.')}</p>`}
    ${ctx.data.timing?.product===p.id&&ctx.data.timing.changes.length>0&&h`<div class="warning">
       <p>${t('This shipment still uses','لا تزال الشحنة تستخدم')} v${ctx.data.timing.version} · ${ctx.data.timing.shipment}.</p>
       ${ctx.data.timing.changes.map(v=>h`<p>v${v.version} · ${date(v.effective)} · ${v.reason}</p>`)}
       <p>${t('Compare before release. Start a fresh assessment if the actual inputs have changed.','قارن قبل الإفراج. ابدأ تقييمًا جديدًا إذا تغيرت المدخلات الفعلية.')}</p></div>`}
    ${pendingForm(ctx,p)}
    <details id="pp-start"><summary>${t('Next shipment','الشحنة التالية')}</summary>${newShipment(ctx,p)}</details>
    <details id="pp-revise" ${proposed&&h`open`}><summary>${t('Revise the product or evidence','تعديل المنتج أو الدليل')}</summary>${editProduct(ctx,p,proposed)}</details>
    <details id="pp-observe"><summary>${t('Test a supplier, cost or exchange-rate change','اختبر تغيّر المورد أو التكلفة أو سعر الصرف')}</summary>
      <form data-pp-form="observe"><p class="muted">${t('Enter a sourced observation. The agent reruns the screen. No saved version or approval changes. FX uses the original amount where available, otherwise an illustrative conversion.','سجّل ملاحظة موثقة لإعادة الفحص دون تعديل النسخ المحفوظة أو الأذونات. يعتمد سعر الصرف على المبلغ الأصلي عند توفره وإلا يستخدم تحويلاً توضيحياً.')}</p>
      <div class="pp-grid">${select(t('Changed input','المادة المتغيّرة'),'line_id',s.bom_lines.map(b=>[b.line_id,b.line_id+' · '+b.currency+' · '+b.description]),s.bom_lines[0]?.line_id)}
      ${select(t('Observation','نوع التغيير'),'kind',[['cost',t('Cost · AED total','التكلفة الإجمالية بالدرهم')],['fx',t('FX · AED per currency unit','الدرهم لكل وحدة عملة')],['supplier',t('Different supplier','مورد مختلف')]],'cost')}
      ${number(t('New amount or rate','المبلغ أو السعر الجديد'),'amount','','any')}
      ${input(t('New supplier, if changed','اسم المورد الجديد إن تغير'),'supplier')}
      ${input(t('Source and date','المصدر والتاريخ'),'source')}</div>
      ${check(t('I checked the source.','راجعت المصدر.'),'confirmed')}${submit(t('Reassess and notify','إعادة الفحص والتنبيه'))}
      </form></details>
    <details><summary>${t('Materials, evidence and production','المواد والأدلة والتصنيع')}</summary>
      <p>${s.exporter_zone} · ${name(s.manufacturing_operation)}</p>
      <p>${t('Rule','القاعدة')} · ${ruleText(v.psr_rule_code)} · ${s.product_hs_code}</p>
      ${table([t('Material','المادة'),t('Supplier & origin','المورد والمنشأ'),t('Cost','التكلفة'),t('Evidence','الدليل')],
         s.bom_lines.map(b=>[b.line_id+' · '+b.description,(b.supplier_name||'—')+' · '+(b.origin_country||'?'),
           h`${aed(b.cost_aed)}<small> · ${b.currency}</small>`,h`${b.source_reference} · ${b.origin_verified?t('Checked','تم الفحص'):t('Unconfirmed','غير مؤكد')}<br>${date(b.declaration_expiry_date)}`]))}
      ${allocation(p.supply)}
      <div class="pp-list">${s.supporting_docs.map(doc=>h`<div><strong>${doc.doc_id} · ${name(doc.doc_type)}</strong>
        <p dir="auto">${doc.text}</p><small>${name(doc.evidence_status)} · ${date(doc.doc_expiry_date)}</small></div>`)}</div>
      <div class="actions"><a href="${ctx.href('markets')}">${t('Check national schedule','فحص التعرفة الوطنية')}</a>
      <a href="${ctx.href('invest')}">${t('Compare production options','مقارنة خيارات التصنيع')}</a></div>
    </details></div>
    <section class="card"><h2>${t('Version history','سجل النسخ')}</h2>
      <p class="muted">${t('Open a snapshot to inspect its original inputs, compare editions and replay with the installed rules.','افتح السجل لفحص المدخلات الأصلية ومقارنة الإصدارات وإعادة الحساب بالقواعد المثبتة.')}</p>
      ${versions(p)}
      <details><summary>${t('Shipments, reviews and outcomes','الشحنات والمراجعات والنتائج')}</summary>
      <div class="pp-list">${p.cases.map(c=>h`<div><a href="${ctx.href('today',c.case_id)}"><bdi>${c.shipment_id||c.case_id.slice(-8)}</bdi></a>
        · <bdi>${c.market} · ${c.hs}</bdi> · ${t('Product','منتج')} v${c.version} · ${stateName(c.stage)}
        ${c.supplier_ids?.length>0&&h`<p>${c.supplier_ids.length>1?t('Signed suppliers','الموردون المعتمدون'):t('Signed supplier','المورد المعتمد')} · <bdi>${c.supplier_ids.join(' · ')}</bdi></p>`}
        ${c.review?.map(r=>h`<p><a href="${ctx.href('review',c.case_id)}">${name(r.decision)}</a> · <bdi>${r.line_id}</bdi> · ${name(r.status)}</p>`)}
        ${lotEvidence(c)}</div>`)}
      ${!p.cases.some(c=>c.case_id===p.case_id)&&p.review?.map(r=>h`<div>${name(r.decision)} · ${r.line_id} · ${name(r.status)}</div>`)}
      ${p.outcomes.map(o=>h`<div><a href="${ctx.href('outcomes',o.case_id)}"><bdi>${o.shipment_id||o.case_id.slice(-8)}</bdi> · ${o.label?.[rtl()?1:0]||name(o.status)}</a>
         · <bdi>${o.market} · ${o.hs}</bdi> · ${t('Product','منتج')} v${o.product_version} · ${t('Book','السجل')} v${o.version}
         <p>${t('Combined net','الصافي المشترك')} · ${aed(o.metrics?.net_combined_aed)}</p></div>`)}
      </div></details>
      ${renewals(p)}
      <details><summary>${t('Remove passport','حذف الجواز')}</summary>
      <p>${t('Erases this retained product history, observations, alerts and saved portfolio assumptions. Separate shipment files stay in your session.','يحذف سجل المنتج والملاحظات والتنبيهات وافتراضات المحفظة المحفوظة. تبقى ملفات الشحنات المستقلة في جلستك.')}</p>
      ${btn('delete',t('Delete product history','حذف سجل المنتج'),p.id,'danger')}</details>
    </section>`
}
function readRevision(form,p,proposed){
 const f=new FormData(form),s=structuredClone(proposed||p.shipment)
 for(const key of ['product_name','exporter_zone','manufacturing_operation','destination_corridor','product_hs_code'])
   s[key]=f.get(key).trim()
 for(const key of ['fob_value_aed','ex_works_value_aed','customs_value_aed','direct_labor_aed','direct_overhead_aed','annual_shipments'])
   s[key]=f.get(key)===''?null:Number(f.get(key))
 s.expected_shipment_date=f.get('expected_shipment_date')||null
 s.expected_import_date=f.get('expected_import_date')||null
 s.parts_heading=f.get('parts_heading')||null
 if(s.destination_corridor==='UAE-EAEU')s.import_country=f.get('import_country')||null
 else if(form.dataset.reviewOrigins)s.import_country=null
 const made=f.get('confirmed_final_manufacture_uae')
 s.confirmed_final_manufacture_uae=made?made==='true':null
 s.bom_lines.forEach((b,i)=>{
   const k='l'+i+'_'
   for(const key of ['description','supplier_name','hs_code','source_reference','currency'])b[key]=f.get(k+key).trim()
   b.origin_country=f.get(k+'origin_country').trim().toUpperCase()||null
   b.declaration_expiry_date=f.get(k+'declaration_expiry_date')||null
   b.cost_aed=Number(f.get(k+'cost_aed'))
   b.cost_foreign=f.get(k+'cost_foreign')===''?null:Number(f.get(k+'cost_foreign'))
   for(const key of ['origin_verified','swappable'])b[key]=f.has(k+key)
   if(form.dataset.reviewOrigins||b.supplier_name!==p.shipment.bom_lines[i]?.supplier_name){
     for(const child of b.sub_bom||[])child.origin_verified=false
   }
 })
 try{s.supporting_docs=JSON.parse(f.get('supporting_docs'))}catch{throw new Error(t('Check the document JSON.','راجع بنية بيانات المستندات.'))}
 return {product:p.id,version:p.version,shipment:s,components:readSpecs(f,s),variant:f.get('variant'),description:f.get('description'),
         reason:f.get('reason'),effective:f.get('effective'),confirmed:f.has('confirmed')}
}
function saveJSON(data,key){
 const a=document.createElement('a')
 a.download='OriginBridge-'+key+'.json';a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
async function inspect(ctx,p,n,other){
 const result=await ctx.api('products/'+encodeURIComponent(p.id)+'/'+n+(other?'?other='+other:''))
 const modal=ctx.el.querySelector('dialog')
 const compare=(d)=>table([t('Field','الحقل'),t('Before','قبل'),t('After','بعد')],d.map(x=>[x.field,plain(x.before),plain(x.after)]))
 modal.innerHTML=String(h`<div class="actions"><h2>${p.sku} · v${n}</h2>${btn('close',t('Close','إغلاق'))}</div>
   <p>${date(result.summary.effective)} · ${result.summary.market} · ${result.summary.hs} · ${result.summary.reason}</p>
   ${claims(result.snapshot)}
   <p class="${result.replay_matches?'pp-summary':'warning'}">${result.replay_matches?
     t('Saved inputs and installed rules reproduce the original assessment.','أعادت المدخلات والقواعد المثبّتة إنتاج التقييم الأصلي.'):
     t('Current calculation differs from the preserved decision. Review before reuse.','الحساب الحالي مختلف عن القرار المحفوظ. راجع قبل الاستخدام.')}</p>
   ${!result.replay_matches&&compare(result.replay_changes)}
   ${p.history.length>1&&select(t('Compare with','المقارنة مع'),'compare',[[0,'—'],...p.history.filter(h=>h.version!==n).map(v=>[v.version,'v'+v.version+' · '+v.effective])],result.compare_from)}
   ${result.compare_from&&compare(result.changes)}
   <details><summary>${t('Original record and integrity link','السجل الأصلي ورابط السلامة')}</summary>
    <p>SHA-256 · <code>${result.summary.digest}</code></p><p>${t('Predecessor','السابق')} · <code>${result.previous||'—'}</code></p>
    <p>${t('Local history integrity check only. This is not an official origin certificate.','فحص سلامة محلي فقط. لا يمثل شهادة منشأ رسمية.')}</p>
    <pre dir="ltr">${JSON.stringify(result.snapshot,null,2)}</pre></details>
   <div class="actions">${btn('json',t('Download this private record','تنزيل السجل الخاص'))}</div>`)
 modal.querySelector('[data-pp=close]').onclick=()=>modal.close()
 modal.querySelector('[data-pp=json]').onclick=()=>saveJSON(result,p.sku+'-v'+n)
 const chooser=modal.querySelector('[name=compare]')
 if(chooser)chooser.onchange=()=>{if(chooser.value!=='0')inspect(ctx,p,n,Number(chooser.value))}
 if(!modal.open)modal.showModal()
}

export function render(ctx){
 const {el,passports:items,data:d}=ctx
 const linked=items.find(p=>p.cases.some(x=>ctx.case?.case_id===x.case_id))
 const key=ctx.session.kind+'-'+ctx.case?.case_id
 const query=new URLSearchParams(location.search)
 const requested=items.find(p=>p.id===query.get('product'))
 let selected=requested||items.find(p=>p.id===memo.get(key))||linked||items[0], proposed=null
 const draw=()=>{
   const urgent=d.alerts.filter(a=>a.monitored&&['sent','queued'].includes(a.status))
   const old=d.alerts.filter(a=>!urgent.includes(a))
   el.innerHTML=String(h`${!ctx.data.retained&&h`<p class="warning pp-hint">${t('Temporary session. Use Session to keep product history and notifications beyond 24 hours.','جلسة مؤقتة. افتح إعدادات الجلسة لحفظ سجل المنتج والتنبيهات لأكثر من ٢٤ ساعة.')}</p>`}
    ${create(ctx,linked)}
    <section class="card pp-alerts">
     <div class="pp-title"><div><span class="eyebrow">${t('Product watch','متابعة المنتجات')}</span>
      <h2>${urgent.length?t(urgent.length===1?'1 item to check':urgent.length+' items to check','عناصر للمراجعة · '+urgent.length):t('No open alerts','لا تنبيهات مفتوحة')}</h2></div>
      ${btn('check',t('Recheck products','إعادة الفحص'))}</div>
     ${!d.prefs.enabled&&h`<p class="warning">${t('Monitoring paused in preferences.','المتابعة متوقفة في التفضيلات.')}</p>`}
     ${urgent.slice(0,3).map(alertCard)}
     ${urgent.length>3&&h`<details><summary>${t('Further alerts','تنبيهات إضافية')} · ${urgent.length-3}</summary>${urgent.slice(3).map(alertCard)}</details>`}
     ${old.length>0&&h`<details><summary>${t('Past and muted notifications','تنبيهات سابقة ومكتومة')} · ${old.length}</summary>${old.map(alertCard)}</details>`}
    </section>
    ${settings(d.prefs)}
    ${selected&&h`<div class="pp-layout"><div class="pp-index">
      <span class="eyebrow">${t('Your products','منتجاتك')} · ${items.length}</span>
      ${items.map(p=>h`<button type="button" data-pp="select" data-id="${p.id}" aria-pressed="${String(selected.id===p.id)}">
       <strong>${p.sku}</strong><span>v${p.version}</span><small dir="auto">${p.name}</small></button>`)}</div>
      <div class="pp-work">${detail(ctx,selected,proposed)}</div></div>`}
    <dialog class="pp-proof" aria-label="${t('Saved product version','نسخة المنتج المحفوظة')}"></dialog>`)
   el.querySelectorAll('form').forEach(form=>form.addEventListener('input',()=>form.dataset.dirty='true'))
   bindLots(el)
   for(const form of el.querySelectorAll('[data-pp-form=start],[data-pp-form=revise]'))bindArrival(form,selected.shipment)
   const due=el.querySelector('[data-pp-form=start] [name=due]')
   if(due){
     const warning=el.querySelector('[data-pp-scheduled]')
     const show=()=>{
       const at=selected.history.find(v=>v.effective<=due.value)
       warning.hidden=!at||at.version<=selected.version
       warning.textContent=warning.hidden?'':t(
         'This plan uses v'+selected.version+'. Version '+at.version+' takes effect on '+at.effective+', by dispatch. Check which inputs apply. The plan stays on the selected version.',
         'تعتمد الخطة الإصدار '+selected.version+'. يسري الإصدار '+at.version+' بتاريخ '+at.effective+' بحلول موعد الشحن. راجع المدخلات المطلوبة. ستبقى الخطة على الإصدار المحدد.')
     }
     show();due.addEventListener('input',show)
   }
   el.querySelectorAll('[name="kind"]').forEach(o=>{const change=()=>{
     const f=o.closest('form')
     f.elements.amount.closest('label').hidden=o.value==='supplier'
     f.elements.supplier.closest('label').hidden=o.value!=='supplier'
   };change();o.onchange=change})
 }
 const focus=id=>{
   const block=$('#pp-'+id,el)
   block.open=true;block.scrollIntoView({block:'start'});block.querySelector('summary').focus({preventScroll:true})
 }
 function choose(p){
   if(!p)return
   if(el.querySelector('form[data-dirty]')&&!confirm(t('Discard unsaved edits?','تجاهل التعديلات غير المحفوظة؟')))return false
   selected=p;memo.set(key,p.id);proposed=null;draw();return true
 }
 el.onclick=async e=>{
   const use=e.target.closest('[data-renew]')
   if(use)return clickRenewal(ctx,use)
   const b=e.target.closest('[data-pp]')
   if(!b||b.closest('dialog'))return
   const {pp:act,id}=b.dataset
   if(act==='select'){
     if(choose(items.find(p=>p.id===id)))el.querySelector('.pp-work')?.scrollIntoView({block:'start'})
     return
   }
   if(act==='compare-due'){
     const a=d.alerts.find(x=>x.id===id)
     const p=items.find(x=>x.id===a.product)
     if(p&&a.timing)await inspect(ctx,p,a.timing.expected,a.version)
     return
   }
   if(act==='adopt'){
     const a=d.alerts.find(x=>x.id===id)
     if(choose(items.find(p=>p.id===a.product))){proposed=a.proposed;draw();focus('revise')}
     return
   }
   if(act==='copy'){
     const area=b.closest('details').querySelector('textarea')
     try{await navigator.clipboard.writeText(area.value);ctx.notice(t('Copied. Nothing was sent.','تم النسخ فقط.'))}
     catch{area.select();ctx.notice(t('Copy the selected draft.','انسخ النص المحدد.'))}
     return
   }
   if(['start','revise','observe'].includes(act)){focus(act);return}
   if(act==='inspect'){await inspect(ctx,selected,Number(id));return}
   if(act==='lot_source'){
     b.disabled=true
     try{await downloadOriginal(ctx,selected,b)}finally{b.disabled=false}
     return
   }
   let body={id}
   if(act==='capture'){
     const s=ctx.case.shipment
     if(!confirm([t('Adopt this lot as the new product baseline?','اعتماد هذه الشحنة كأساس جديد للمنتج؟'),
        linked.sku+' · '+s.shipment_id+' · '+s.destination_corridor+' · '+s.product_hs_code,
        t('Future plans will use its market, materials and assessment. The previous version remains in history.',
          'ستعتمد الخطط القادمة سوق الشحنة وموادها وتقييمها. يبقى الإصدار السابق في السجل.')].join('\n')))return
     body={confirmed:true}
   }
   if(act==='monitor')body={product:id,enabled:!selected.monitored}
   if(act==='delete'){
     const sku=prompt(t('Type the SKU to erase all retained versions.','أدخل رمز المنتج لحذف جميع النسخ المخزنة.'))
     if(!sku)return
     body={product:id,confirm_sku:sku}
   }
   b.disabled=true
   try{
     const result=await ctx.act(act,body)
     if(act==='check')ctx.notice(t('Product checks completed. New alerts · ','اكتملت المراجعة. التنبيهات الجديدة · ')+result.prepared)
     await ctx.refresh()
   }finally{b.disabled=false}
 }
 el.onsubmit=async e=>{
   e.preventDefault()
   if(e.target.dataset.renewForm)return submitRenewal(ctx,e.target,id=>memo.set(key,id))
   const form=e.target, f=new FormData(form),action=form.dataset.ppForm
   let data=Object.fromEntries(f.entries())
   if(action==='preferences'){
     for(const k of Object.keys(d.prefs))data[k]=typeof d.prefs[k]==='boolean'?f.has(k):Number(f.get(k))
   }else if(action==='start'||action==='supplement'){
     if(action==='start'&&!f.has('confirmed')){ctx.notice(t('Confirm the saved product and national code.','أكّد المنتج المحفوظ والرمز الوطني.'),true);return}
     const save=form.querySelector('button[type=submit]')
     save.disabled=true
     try{
       data={product:selected.id,version:selected.version,...await readLot(ctx,form)}
       if(action==='start')for(const key of ['expected_import_date','import_country','parts_heading'])if(f.get(key))data[key]=f.get(key)
       const result=await ctx.act(action,data)
       await ctx.go('today',result.case_id)
     }catch(err){ctx.notice(err.message,true)}finally{save.disabled=false}
     return
   }else{
     data.confirmed=f.has('confirmed')
     if(!data.confirmed){ctx.notice(t('Check and confirm the source facts first.','راجع وأكّد بيانات المصدر أولاً.'),true);return}
     if(action==='create')data={sku:f.get('sku'),variant:f.get('variant'),description:f.get('description'),components:readSpecs(f,ctx.case.shipment),confirmed:true,monitor:f.has('monitor')}
     else if(action==='revise')data=readRevision(form,selected,proposed)
     else {
       Object.assign(data,{product:selected.id,version:selected.version})
       if(action==='observe')data.amount=data.kind==='supplier'||!data.amount?null:Number(data.amount)
     }
   }
   const b=form.querySelector('button[type=submit]')
   b.disabled=true
   try{
     const result=await ctx.act(action,data)
     if(result.product)memo.set(key,result.product)
     await ctx.refresh();ctx.notice(t('Saved. The previous record stays in history.','تم الحفظ. بقي السجل السابق في التاريخ.'))
   }finally{b.disabled=false}
 }
 draw()
 if(['#alert','#passport'].includes(location.hash)&&query.has('product')){
   if(requested){
     memo.set(key,requested.id)
     const id=query.get('alert')
     const matching=d.alerts.find(a=>a.product===requested.id&&a.id===id)
     const target=matching?[...el.querySelectorAll('[data-alert]')].find(b=>b.dataset.alert===id):el.querySelector('.pp-work')
     if(target){
       const parent=target.closest('details')
       if(parent)parent.open=true
       const draft=target.querySelector('details[data-draft]')
       if(draft)draft.open=true
       target.tabIndex=-1
       target.focus({preventScroll:true})
       target.scrollIntoView({block:id?'center':'start'})
     }
     if(id&&(!matching||!matching.monitored||!['sent','queued'].includes(matching.status)))ctx.notice(t('That alert is no longer active. Check the current passport.','التنبيه لم يعد نشطاً. راجع الجواز الحالي.'),true)
   }else ctx.notice(t('That passport is no longer available.','الجواز لم يعد متاحاً.'),true)
   history.replaceState({},'',ctx.href('products'))
 }
 if(location.hash==='#new-shipment'&&query.has('product')){
   const held=query.get('held')
   if(requested&&(!held||(d.pending_lot?.product===requested.id&&d.pending_lot.case_id===held))){
     memo.set(key,requested.id)
     focus(held?'supplement':'start')
   }else ctx.notice(t('This estimate or product has changed. Check the current shipment before continuing.',
                     'تغيّر التقدير أو المنتج. راجع الشحنة الحالية قبل المتابعة.'),true)
   history.replaceState({},'',ctx.href('products'))
 }
}
