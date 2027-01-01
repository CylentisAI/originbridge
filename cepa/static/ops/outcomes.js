import {h,t,rtl,num,aed,date,days} from '../ui.js'
import {basisTitle} from '../destinations.js'
import {allocation} from './supply.js'
import {icon} from '../channel-view.js'
import {review,sourceName} from './receipts.js'
const label=x=>x?.[rtl()?1:0]||'—'
const link=(a,title,key='',cls='')=>h`<button type="button" data-result="${a}" data-key="${key}" class="${cls}">${title}</button>`
const table=(cols,rows)=>h`<div class="scrolltable" role="region" tabindex="0" aria-label="${cols[0]}"><table><thead><tr>${cols.map(k=>h`<th scope="col">${k}</th>`)}</tr></thead>
 <tbody>${rows.map(r=>h`<tr>${r.map(v=>h`<td>${v}</td>`)}</tr>`)}</tbody></table></div>`
const figures=items=>h`<dl class="o-figures">${items.map(([k,v])=>h`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>`
const chooser=(catalog,pick)=>h`<label>${t('Source type','نوع المصدر')}<select name="kind">
 ${Object.entries(catalog).map(([k,f])=>h`<option value="${k}" ${k===pick&&h`selected`}>${label(f.name)}</option>`)}</select></label>`
const word=k=>({
  pending:t('Needs review','يحتاج مراجعة'),disputed:t('Disputed','محل اعتراض'),withdrawn:t('Withdrawn','مسحوب'),
  confirmed:t('Checked','تمت المراجعة'),superseded:t('Superseded','استُبدل')
})[k]||k
const fields=d=>Object.assign({},...Object.values(d.catalog).map(c=>c.fields))
function costProof(data,key){
 const evidence=data.measure_sources?.[key]
 if(!evidence)return '—'
 const base=evidence.projection
 return h`<details data-measure="${key}"><summary>${t('Source lines','أسطر الإثبات')} · ${evidence.parts.length}</summary>
   ${base&&h`<p>${base.basis==='original'?t('Original projection','التوقع الأصلي'):t('Revised projection','التوقع المحدّث')}
     · ${aed(base.value)} · <code dir="ltr">${base.digest.slice(0,10)}</code></p>`}
   ${evidence.parts.map(item=>h`<p>${label(item.label)}<br>
     <button type="button" data-result="view" data-source-id="${item.id}" data-source-line="${item.page}-${item.line}">
       <bdi>${item.id.slice(-6)}</bdi> · ${t('Page','صفحة')} ${item.page} · ${t('Line','سطر')} ${item.line}
     </button></p>`)}
  </details>`
}
function headline(ctx){
 const {case:c,data:d}=ctx,b=d.book,m=b.metrics,s=b.supplier
 const group=d.forecast.original
 const resolved=b.closed
 const act=s=>link('view',t('Check','فحص')+' · '+s.id.slice(-6),s.id)
 const status=resolved?t('Reconciliation','المطابقة'):t('Evidence check','فحص الأدلة')
 const ready=d.can_sample
 const hint=b.pending.length?t('Check each new source before using these figures.','راجع كل مصدر جديد قبل استخدام الأرقام.'):
  b.issues.length?t('Resolve conflicting evidence before relying on a figure.','عالج التضارب قبل الاعتماد على أي قيمة.'):
  b.closed?t('All required amounts trace to supporting records.','جميع المبالغ المطلوبة مرتبطة بمستندات داعمة.'):
  t('The original estimate stays separate until you document the actual shipment.','يظل التقدير الأول منفصلاً حتى توثيق الشحنة الفعلية.')
 const explain=d.demo?t('Exercise amounts and participants are fictional.','المبالغ والمشاركون في التجربة خياليون.'):
   t('You check the originals. This service does not authenticate issuers.','تقع مراجعة الأصول على عاتقك. لا تتحقق الخدمة من هوية الجهات المصدرة.')
 return h`<section class="card o-head">
   <div class="o-title"><div><span class="eyebrow">${d.demo?t('Demonstration records','سجلات تجريبية'):status} · ${c.shipment.shipment_id}</span>
    <h2>${label(b.label)}</h2></div>${b.integrity!=='held'&&b.version&&link('book',t('Evidence trail','سجل الأدلة')+' · v'+b.version,b.version)}</div>
   <p>${hint} <strong>${explain}</strong></p>
   ${d.current_materials&&h`<p data-original-bill>${t('Current materials. No supplier change or individual supplier rating. Compare actual and alternative purchases across the entire bill.','المواد الحالية دون تغيير المورّد أو تقييمه. قارن المشتريات الفعلية والبديلة على مستوى قائمة المواد بأكملها.')}</p>`}
   ${b.issues.length>0&&h`<div class="warning">${b.issues.map(i=>h`<p>${label(i.text)}</p>`)}</div>`}
   ${figures([[t('Original potential relief','الوفر المحتمل الأولي'),h`${aed(group.gross_aed)}${group.gross_aed!=null&&h`<br><small>${basisTitle(group.comparison_basis)}${group.comparison_date&&h` · <bdi>${group.comparison_date}</bdi>`}</small>`}`],
     [t('Same-entry duty reduction','خفض الرسم للقيد نفسه'),aed(m.documented_duty_reduction_aed)],
     [t('Net gain vs alternative','صافي المكسب عن البديل'),aed(m.net_combined_aed)]])}
   ${group.benchmark_only&&h`<p class="muted">${t('A historical duty benchmark was available for review only. It is excluded from forecasts and documented outcomes.','كانت مقارنة الرسوم التاريخية متاحة للمراجعة فقط. استُبعدت من التوقعات والنتائج الموثقة.')}</p>`}
   ${!b.duty_supported&&h`<p class="muted">${t('Duty relief needs a matched declaration, decision, payment or explicit zero-duty release, and a comparable ordinary-duty statement.','يتطلب الوفر بياناً مطابقاً وقراراً ودليلاً على السداد أو إفراجاً صريحاً برسم صفري ومقارنة موثقة للرسم العادي.')}</p>`}
   ${b.pending.length>0&&h`<div class="actions">${d.receipts.filter(x=>x.status==='pending').map(act)}</div>`}
   ${ready&&h`<div class="o-lab"><strong>${t('Try a completed shipment','جرّب شحنة مكتملة')}</strong>
    <p>${t('Move this exercise forward by '+d.clock_days+' days and reconcile 13 fictional statements through the document reader. This runs any due reminders in this room.',
      'قدّم ساعة التجربة '+d.clock_days+' يوماً وطابق ١٣ مستنداً خيالياً عبر قارئ الملفات. تُفعّل تذكيرات هذه الغرفة المستحقة.')}</p>
      ${link('exercise',t('Load & reconcile sample','تحميل العينة ومطابقتها'),'','primary')}</div>`}
   ${d.can_correct&&h`<div class="actions">${link('correction',t('Test a later duty adjustment','تجربة تصحيح لاحق للرسم'))}
     <small>${t('Simulate an additional AED 1,650 and preserve the original result.','حاكِ رسماً إضافياً قدره ١٬٦٥٠ درهماً مع حفظ النتيجة الأولى.')}</small></div>`}
 </section>`
}
function economics(ctx){
 const d=ctx.data,b=d.book,s=b.supplier,m=b.metrics,ref=d.forecast,first=ref.original,latest=ref.revised||{}
 const price=(name,v)=>[name,aed(v)]
 const line=(key,base,forecast)=>[label(d.metrics[key]),aed(base),aed(forecast),aed(m[key])]
 return h`<section class="card">
   <span class="eyebrow">${t('Forecast and evidence','التوقعات والأدلة')} · ${t('One shipment','شحنة واحدة')}</span>
   <h2>${t('Who kept the benefit?','لمن عاد الوفر؟')}</h2>
   ${figures([price(t('Exporter margin change','تغيّر هامش المصدّر'),m.exporter_delta_aed),
    price(t('Importer cost reduction','انخفاض تكلفة المستورد'),m.importer_delta_aed),
    price(t('Additional UAE purchases','الشراء المحلي الإضافي'),m.additional_uae_procurement_aed)])}
   ${table([t('Measure','البند'),t('First forecast','التوقع الأول'),t('Revised forecast','التوقع المحدّث'),t('Documented','الموثق')],[
    [t('Duty comparison','أساس مقارنة الرسوم'),basisTitle(first.comparison_basis),latest.gross_aed==null?'—':basisTitle(latest.comparison_basis),
      m.assessed_aed==null?'—':t('Entry evidence','دليل القيد')],
    [t('Customs value','القيمة الجمركية'),aed(first.customs_aed),aed(latest.customs_aed),aed(m.declared_aed)],
    [t('Duty on alternative','رسم البديل'),aed(first.standard_aed),aed(latest.standard_aed),aed(m.alt_duty_aed)],
    [t('Preferential estimate / assessment','التقدير التفضيلي أو التقييم'),aed(first.preferential_aed),aed(latest.preferential_aed),aed(m.assessed_aed)],
    [t('Net duty paid','صافي الرسم المدفوع'),'—','—',aed(m.paid_aed)],
    line('commercial_duty_difference_aed',first.gross_aed,latest.gross_aed),
    line('additional_sourcing_aed',null,d.current_materials?null:latest.supplier_extra_aed),
    line('exporter_delta_aed',null,latest.exporter_delta_aed),
    line('importer_delta_aed',null,latest.importer_delta_aed),
    line('actual_exporter_margin_aed',null,null),
    line('net_combined_aed',null,latest.combined_delta_aed),
   ])}
   <p class="o-note">${t('Duty relief holds the actual entry value fixed. The commercial comparison uses the alternative price and customs basis. Source cost is already in production cost. Do not subtract it twice.',
       'يُحسب خفض الرسم عند ثبات القيمة الفعلية للقيد. للمقارنة التجارية سعر وقيمة جمركية بديلان. تكلفة التوريد ضمن الإنتاج فلا تُخصم مرتين.')}</p>
   ${(!ref.revised||!latest.approved||!latest.valid)&&h`<p class="muted">${!ref.revised?t('A revised price forecast is unavailable.','لا يتوفر توقع سعر محدّث.'):
     t('Revised model only. Commercial acceptance remains unconfirmed.','التعديل للنمذجة فقط. القبول التجاري غير مؤكّد.')} <a href="${ctx.href('margin')}">${t('Buyer terms','شروط المشتري')}</a></p>`}
   <details data-cost-sources><summary>${t('Calculation and forecast history','الحساب وسجل التوقعات')}</summary>
    <p>${t('Net duty reduction uses documented comparable duty less net duty paid on the same entry. Exporter margin equals the net settlement less production, other seller costs and seller shares of logistics and duty. Importer cost includes the settled price, buyer extras and the buyer’s shares of logistics and duty. The combined change adds the improvement on each side.',
      'خفض الرسم يساوي رسم المقارنة الموثق ناقص صافي رسم القيد نفسه. الهامش هو التسوية بعد الإنتاج وتكاليف البائع الأخرى وحصته من النقل والرسم. تكلفة المستورد تشمل السعر المسدد والإضافات وحصته من النقل والرسم. صافي التغيير يجمع التحسن للطرفين.')}</p>
    ${table([t('Calculation','الحساب'),t('Result','النتيجة'),t('Evidence','الأدلة')],
      Object.entries(d.metrics).map(([k,v])=>[label(v),aed(m[k]),costProof(d,k)]))}
    <p class="o-note">${t('Forecasts lock when evidence first arrives. Later price tests cannot rewrite these records.',
      'تُثبّت التوقعات عند وصول أول دليل. لا تغيّرها اختبارات السعر اللاحقة.')}</p>
    ${d.forecasts.map(x=>h`<details><summary>${date(x.created,true)} · ${x.digest.slice(0,10)} · ${aed(x.revised?.gross_aed)}</summary>
       <pre dir="ltr">${JSON.stringify(x,null,2)}</pre></details>`)}
   </details>
   ${!ref.quote_hash&&m.supplier_aed!=null&&h`<p>${t('The line cost is recorded against this shipment. Without a linked quote, it does not affect a supplier’s performance record.',
    'سُجّلت تكلفة البند على هذه الشحنة. من دون عرض مرتبط، لا تؤثر التكلفة في سجل أداء أي مورّد.')}</p>`}
   ${allocation(ref.supply,b.supplier_scope)}
   ${b.materials_scope&&h`<section class="o-supplier" data-materials>
    <h3>${t('Purchases for this shipment','مشتريات هذه الشحنة')}</h3>
    ${figures([price(t('All materials','كل المواد'),m.materials_aed),price(t('UAE materials','المواد المحلية'),m.uae_materials_aed)])}
    ${b.materials_scope.missing_lines.length>0&&h`<p>${t('Attach the production ledger with both material totals, or a complete final invoice per line. Print “Line” and the precise original ID on each invoice.','أرفق دفتر التصنيع بمجموعَي مشتريات المواد الكلية والمحلية أو الفاتورة النهائية الكاملة لكل بند. ضع عبارة «رقم البند» والمعرّف الأصلي الدقيق في كل فاتورة.')}</p>
     <p>${t('Unconfirmed lines','بنود غير مؤكدة')} · <bdi>${b.materials_scope.missing_lines.join(' · ')}</bdi></p>`}
    <p>${t('Keep these purchases inside total production cost. Enter separate whole-bill amounts for the commercial alternative.','احتسب هذه المشتريات ضمن إجمالي تكلفة التصنيع. أدخل مجاميع مستقلة للقائمة البديلة كاملةً.')}</p>
   </section>`}
   ${(b.supplier_records||(s?[s]:[])).map(s=>h`<section class="o-supplier"><h3>${t('Supplier record','سجل المورد')} · ${s.supplier_id}</h3>
    <p>${t('Quoted','العرض')} ${aed(s.quoted_aed)} · ${days(s.quoted_days)}. ${t('Invoiced','الفاتورة')} ${aed(s.invoiced_aed)} · ${days(s.lead_days)}.</p>
    <p>${s.late==null?t('No comparable delivery promise.','لا يوجد موعد تسليم قابل للمقارنة.'):s.late?t('Delivered late.','التسليم متأخر.'):t('Within the quoted lead time.','تم التسليم في الموعد.')}
      ${s.documents_complete?t('Documents complete.','المستندات مكتملة.'):t('Document gaps recorded.','سُجل نقص في المستندات.')}
      ${t('Future sourcing checks can use this observation. Customs rules are unchanged.','يمكن الاستفادة من الملاحظة في التوريد لاحقاً. لم تتغير القواعد الجمركية.')}</p>
    ${link('view',t('Check supplier evidence','فحص مستند المورد'),s.evidence[0].id)}
    ${d.passport&&h`<a href="${ctx.href('products')}">${t('Open passport','فتح الجواز')} · ${d.passport}</a>`}
   </section>`)}
 </section>`
}
function documents(ctx){
 const d=ctx.data,b=d.book,all=fields(d),cat=d.catalog
 const pick=Object.keys(cat).find(k=>b.missing.some(m=>Object.hasOwn(cat[k].fields,m)))||'payment'
 const open=b.missing.length>0&&d.receipts.length>0&&!b.pending.length&&!b.issues.length
 return h`<section class="card o-proof">
   <div class="o-title"><h2>${t('Source documents','مستندات الإثبات')} · ${d.receipts.length}</h2>
    ${d.versions.length>0&&link('export',t('Download result','تنزيل النتيجة'),b.version)}</div>
   ${b.missing.length>0&&h`<details ${open&&h`open`}><summary>${t('Evidence still needed','الأدلة المتبقية')} · ${b.missing.length}</summary>
   <ul class="o-list">${Object.entries(cat).map(([k,v])=>{
      const missing=b.missing.filter(m=>Object.hasOwn(v.fields,m))
      return missing.length>0&&k!=='adjustment'&&h`<li><strong>${label(v.name)}</strong> · ${missing.map(m=>label(all[m].label)).join(t(', ','، '))}</li>`
   })}</ul></details>`}
   <details id="add-source" ${!d.receipts.length&&h`open`}><summary>${t('Add evidence','إضافة دليل')}</summary>
    <p>${t('Attach a final record for this lot. In WhatsApp, use the caption “Outcome payment” or “Outcome assessment”. Check amounts here before they count.',
      'أرفق سجلاً نهائياً لهذه الدفعة. على واتساب استخدم «النتيجة إيصال الرسم» أو «النتيجة التقييم الجمركي». راجع المبالغ هنا قبل احتسابها.')}</p>
    <form data-deposit>
      <div class="pairs">${chooser(cat,pick)}<label>${t('PDF, text or photo · 4 MB','مستند أو نص أو صورة · ٤ ميغابايت')}
      <input name="file" type="file" accept=".txt,.pdf,.jpg,.jpeg,.png,.webp,.csv,.json,.md,.tsv" required></label></div>
      <div class="actions"><button type="submit" class="primary">${t('Read & review','اقرأ وراجع')}</button>${link('template',t('Get source fields','تنزيل حقول المصدر'))}</div>
      <small>${t('Include the reference and shipment ID. Use one amount per line with its currency. Never enter a missing amount as zero.','أدرج المرجع ورقم الشحنة. اكتب مبلغاً واحداً وعملته في كل سطر. لا تدخل صفراً لقيمة مفقودة.')}</small>
    </form></details>
   ${d.receipts.map(r=>h`<div class="o-source">
    <div><strong>${label(cat[r.kind].name)}</strong><small dir="auto">${r.name} · ${sourceName(r.origin)} · ${r.signature.slice(0,10)}</small></div>
    ${link('view',word(r.status)+' · '+r.id.slice(-6),r.id,r.status==='pending'?'primary':'')}</div>`)}
   ${d.versions.length>0&&h`<details><summary>${t('All reconciliation versions','جميع نسخ المطابقة')} · ${d.versions.length}</summary>
    ${d.versions.map(r=>h`<div class="o-source"><div>v${r.version} · ${label(r.label)} <small>${date(r.created,true)} · ${r.digest.slice(0,12)}</small></div>
      ${link('book',t('View','عرض'),r.version)}</div>`)}</details>`}
   <details data-connector><summary>${t('Authorise one evidence upload','تفويض رفع مستند واحد')}</summary>
    <p>${t('A broker or accounting system can deposit one file for this shipment. The key grants no read or approval rights. Nothing is sent automatically.',
    'يستطيع مخلّص أو نظام محاسبي إيداع ملف واحد للشحنة. لا يسمح المفتاح بالقراءة أو الموافقة ولا يرسل أي شيء تلقائياً.')}</p>
    <form data-grant>
     <div class="pairs">${chooser(cat,pick)}<label>${t('Hours of access · 1–24','ساعات الوصول · ١–٢٤')}<input name="hours" required value="1" min="1" max="24" step="1" type="number"></label></div>
     <div class="actions"><button type="submit">${t('Create one-time key','إنشاء مفتاح لمرة واحدة')}</button></div>
    </form>
    ${d.links.map(r=>h`<div class="o-source"><div>${label(cat[r.kind].name)} · ${r.id.slice(-6)} <small>${date(r.expires*1000,true)}</small></div>
      ${r.live?link('revoke',t('Revoke','إلغاء'),r.id,'danger'):r.received?t('Used','مستخدم'):t('Closed','منتهي')}</div>`)}
   </details>
 </section>`
}

function report(ctx){
 const d=ctx.data
 return h`<section class="card"><h2>${t('Impact across my shipments','الأثر عبر شحناتي')}</h2>
  <p class="muted">${t('Private to this workspace. Totals include only closed reconciliations. Forecasts include conditional opportunities with a recorded estimate. No extrapolation.',
    'خاص بمساحة العمل. المجاميع للمطابقات المكتملة فقط. تشمل التوقعات الفرص المشروطة ذات التقديرات المسجلة دون تعميم.')}</p>
  ${d.impact.map(g=>h`<details><summary>${g.demo?t('Fictional exercises','تجارب خيالية'):t('Exporter records','سجلات المصدّر')} · ${g.closed} / ${g.count} ${t('closed','مكتمل')}</summary>
    ${figures([[t('Conditional relief','الوفر المشروط'),aed(g.projected_aed)],
     [t('Duty reduction','خفض الرسم'),aed(g.confirmed_totals.documented_duty_reduction_aed)],
     [t('Combined benefit','المكسب المشترك'),aed(g.confirmed_totals.net_combined_aed)]])}
    ${table([t('Metric','المؤشر'),t('Recorded','المسجل')],[
      [t('Priced opportunities','فرص مسعّرة'),g.forecasted],[t('Pursued','تمت متابعتها'),g.pursued],
      [t('Converted with positive duty relief','تحققت مع وفر في الرسم'),g.converted],[t('Unresolved','غير مكتملة'),g.outstanding],
      [t('Needed intervention','احتاجت تدخلاً'),g.human_review],[t('Average hours from forecast to close','متوسط الساعات من التوقع للإغلاق'),num(g.mean_hours)],
      [t('Mean absolute duty forecast error','متوسط الخطأ المطلق لتوقع الرسم'),aed(g.mean_absolute_error_aed)],
      ...['exporter_delta_aed','importer_delta_aed','additional_uae_procurement_aed'].map(k=>[label(d.metrics[k]),aed(g.confirmed_totals[k])])])}
    ${table([t('Trace to shipment','تتبّع الشحنة'),t('Status','الحالة'),t('Projected','متوقع'),t('Net','صافي')],g.rows.map(r=>[
      h`<a href="${ctx.href('outcomes',r.id)}">${r.id.slice(-8)}</a>`,r.label?label(r.label):r.stage.replaceAll('_',' '),
      h`${aed(r.projected_aed)}${r.projected_aed!=null&&h`<br><small>${basisTitle(r.comparison_basis)} · ${r.comparison_date||'—'}</small>`}`,aed(r.closed?r.metrics.net_combined_aed:null)]))}
    <small>${t('Pursued includes supplier requests, offers, signed submissions and documented outcomes. A dispute or open evidence check is shown as intervention.',
      'تشمل المتابعة طلبات الموردين والعروض والملفات الموقّعة والنتائج الموثقة. يظهر الاعتراض أو فحص الأدلة المفتوح كتدخل.')}</small>
   </details>`)}
 </section>`
}
function download(data,name,type='application/json'){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([type==='application/json'?JSON.stringify(data,null,2):data],{type}))
 a.download='OriginBridge-'+name
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),4000)
}
function format(v,spec){
 return spec.type==='boolean'?v?t('Yes','نعم'):t('No','لا'):spec.type==='days'?days(v):aed(v)
}
async function trail(ctx,id,save){
 const x=await ctx.api('outcomes/'+ctx.case.case_id+'/books/'+id)
 if(save){download(x,'result-v'+id+'.json');return}
 const modal=ctx.el.querySelector('dialog'), d=ctx.data, b=x.result, all=fields(d)
 modal.innerHTML=String(h`<div class="o-title"><h2>${label(b.label)} · v${id}</h2>
    ${link('close',t('Close','إغلاق'))}</div>
    <p>${x.latest?t('Latest result','آخر نتيجة'):t('Historical calculation. Check the current evidence before relying on it.','حساب تاريخي. راجع الدليل الحالي قبل الاعتماد عليه.')}</p>
    <p>${b.demo?t('Fictional exercise','تجربة خيالية'):t('Exporter-checked records','سجلات راجعها المصدّر')} · ${date(b.created,true)}</p>
    <h3>${t('Amounts & findings','المبالغ والنتائج')}</h3>
    ${table([t('Measure','البند'),t('Amount','المبلغ')],Object.entries(d.metrics).map(([k,txt])=>[label(txt),aed(b.metrics[k])]))}
    <h3>${t('Source lines as checked','الأسطر كما تمت مراجعتها')}</h3>
    ${x.sources.map(r=>h`<details><summary>${label(d.catalog[r.kind].name)} · ${r.as_recorded.reference} · ${word(r.current_status)}</summary>
      <code dir="ltr">${r.hash}</code>
      ${Object.entries(r.as_recorded.facts).map(([k,f])=>h`<p><strong>${label(all[k].label)} · ${format(f.amount,all[k])}</strong>
         <small> ${t('Page','ص')} ${f.page} · ${t('line','سطر')} ${f.line}</small><br><span dir="auto">${f.text}</span></p>`)}
      ${link('view',t('Open source','فتح المصدر'),r.id)}</details>`)}
    <details><summary>${t('Snapshot & fingerprints','السجل والبصمات')}</summary>
      <pre dir="ltr">${JSON.stringify(x,null,2)}</pre></details>
    <div class="actions">${link('export',t('Download result','تنزيل النتيجة'),id)}</div>`)
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
export function render(ctx){
 const {el,data:d,case:c}=ctx
 if(!c){
    el.innerHTML=String(h`<section class="card"><h2>${t('Open a shipment to follow its outcome','افتح شحنة لمتابعة النتيجة')}</h2>
     <p>${t('After dispatch, match invoices, declarations and duty payments with the original estimate.',
       'بعد الشحن، طابق الفواتير والبيانات ومدفوعات الرسوم مع التقدير الأول.')}</p>
     <div class="actions"><a href="${ctx.href('whatsapp')}">${t('Start in WhatsApp','ابدأ في واتساب')}</a>
     ${ctx.session.can_demo&&h`<a href="${ctx.href('studio')}">${t('Try a completed shipment','جرّب شحنة مكتملة')}</a>`}</div></section>`)
    return
 }
 el.innerHTML=String(h`${headline(ctx)}
  <div class="o-columns">
   <div class="stack">${economics(ctx)}${report(ctx)}</div>
   ${documents(ctx)}
  </div>
  <dialog class="o-modal" aria-label="${t('Outcome record','سجل النتيجة')}"></dialog>`)
 const modal=el.querySelector('dialog')
 let opener=null
 modal.onclose=async()=>{
   const target=opener, refresh=modal.dataset.grant
   opener=null
   delete modal.dataset.grant
   modal.replaceChildren()
   if(refresh)await ctx.refresh()
   // A disabled control cannot receive native focus restoration.
   if(target?.isConnected)target.focus()
   else if(refresh)el.querySelector('[data-grant] [type=submit]')?.focus()
 }
 const act=async(b)=>{
   const {key,result:a}=b.dataset
   if(a==='close'){modal.close();return}
   if(a==='view'){await review(ctx,b.dataset.sourceId||key,modal,b.dataset.sourceLine);return}
   if(['book','export'].includes(a)){await trail(ctx,key,a==='export');return}
   if(a==='template'){
     const kind=el.querySelector('[data-deposit] select').value
     const lines=[t('Source field guide only. Attach the original evidence.','دليل للحقول فقط. أرفق الإثبات الأصلي.'),label(d.catalog[kind].name),
       t('Shipment','الشحنة')+' · '+c.shipment.shipment_id,t('Reference','المرجع')+' · ',t('Issue date','تاريخ الإصدار')+' · ',...Object.values(d.catalog[kind].fields).map(x=>label(x.label)+' · '+(x.type==='money'?'AED':x.type==='days'?t('days','يوم'):t('yes/no','نعم/لا'))),
       label(d.catalog[kind].statement)]
     download(lines.join('\n'),kind+'-guide.txt','text/plain')
     return
   }
   const message={
    exercise:t('Move the whole exercise clock by '+d.clock_days+' days and load fictional records? Open supplier deadlines in this room may also run.',
       'تقديم ساعة التجربة '+d.clock_days+' يوماً وتحميل سجلات خيالية؟ قد تتحرك كذلك مهل المورّدين في الغرفة.'),
    correction:t('Add a fictional corrected assessment and final payment? Earlier evidence stays in the trail.','إضافة تصحيح تجريبي للتقييم والدفع؟ سيبقى السجل السابق.'),
    revoke:t('Close this deposit key now?','هل تريد إلغاء مفتاح الإيداع الآن؟')
   }[a]
   if(!message||!confirm(message))return
   await ctx.act(a,{confirm:true,...(key?{id:key}:{})})
   await ctx.refresh()
 }
 el.onclick=async e=>{
   const b=e.target.closest('[data-result]')
   if(!b||b.disabled)return
   if(!modal.open&&['view','book'].includes(b.dataset.result))opener=b
   b.disabled=true
   try{await act(b)}finally{
     b.disabled=false
     if(b.isConnected&&b.dataset.result!=='close'&&(!modal.open||modal.contains(b)))b.focus({preventScroll:true})
   }
 }
 el.oninput=e=>{if(e.target.form)e.target.form.dataset.dirty='yes'}
 el.onsubmit=async e=>{
   const f=e.target
   if(!f.matches('[data-grant],[data-deposit]'))return
   e.preventDefault()
   const args=new FormData(f)
   const b=f.querySelector('[type=submit]')
   b.disabled=true
   try{
    if(f.hasAttribute('data-grant')){
      if(!confirm(t('Create a one-file key for the selected document type?','إنشاء مفتاح لملف واحد من النوع المحدد؟')))return
      const data=await ctx.act('grant',{kind:args.get('kind'),hours:Number(args.get('hours')),confirm:true})
      if(!data.token)return ctx.refresh()
      opener=b
      modal.dataset.grant='yes'
      modal.innerHTML=String(h`<div class="o-title"><h2>${t('One upload only','رفع واحد فقط')}</h2>${link('close',t('Close','إغلاق'))}</div>
        <p>${label(d.catalog[args.get('kind')].name)} · ${date(data.expires*1000,true)}</p>
        <p>${t('This key appears once. Give it only to your authorised integration. A loopback server accepts local uploads only.',
        'يظهر المفتاح مرة واحدة. شاركه فقط مع نظام مصرّح له. الخادم المحلي يقبل الرفع المحلي فقط.')}</p>
        <pre dir="ltr">POST ${location.origin}/api/evidence/deposit
Authorization: Bearer ${data.token}
multipart/form-data · file</pre>`)
      modal.showModal()
      return
    }
    for(const [k,v] of Object.entries({workspace_revision:ctx.session.revision,case_id:c.case_id,revision:c.revision,room:ctx.session.kind}))args.set(k,v)
    const data=await ctx.api('outcomes/files',args)
    await ctx.refresh()
    document.querySelector('[data-result=view][data-key="'+data.id+'"]')?.click()
   }finally{b.disabled=false}
 }
}
