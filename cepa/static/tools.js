import {h,t,button,a,kv,full,note,sourceLink,details,tag,num,pct,aed,date,originName,stateName} from './ui.js'
import {corridor} from './intake.js'
import {nationalReading,destination} from './destinations.js'

function tests([report,treaties]) {
  return h`<h3>${report.passed}/${report.total_cases} ${t('internal checks matched','اختباراً داخلياً مطابقاً')}</h3>
    <p>${t('We pinned the expected answers before changing the engine. The app reruns the checks here. They measure specific examples. An independent broker has yet to review them.',
      'ثبّتنا الإجابات المتوقعة قبل تعديل محرك الحساب. تُعاد الاختبارات الآن. تمثل النتائج أمثلة محددة ولم يعتمدها وسيط مستقل.')}</p>
    ${note(report.negative_control_rejected ? t('Negative control passed. The comparison detected an intentionally wrong expectation.',
      'نجح الاختبار السلبي. اكتشفت المقارنة نتيجة متوقعة خاطئة عمداً.') : t('Negative control failed. Stop and check the release.','فشل الاختبار السلبي. راجع الإصدار.'), report.negative_control_rejected?'good':'warm',report.negative_control_rejected?'circle':'warn')}
    <p dir="ltr">${Object.entries(report.topics).map(([k,n])=>h`${tag(n+' '+k)} `)}</p>
    ${details(t('Public evidence exercise · Fabric from the UAE','تمرين من مستند عام · نسيج إماراتي'),h`
      <p>${t('A 2025 Mundra Customs notice described a mismatch between declared nylon and reported polyester. Try both results on a fictional shipment dated 31 January 2025. The inputs are hand-labelled. This is a fictional reconstruction of a disputed point, counted separately from the tests.',
        'وصف إخطار من جمارك موندرا عام 2025 اختلافاً بين النايلون المصرح به والبوليستر في الفحص. جرّب التطابق والتعارض لشحنة افتراضية بتاريخ 31 يناير 2025 بمدخلات موسومة يدوياً. هذه محاكاة افتراضية لنقطة نزاع منفصلة عن الاختبارات.')}</p>
      <div class="actions">${button('exercise',t('Compare the reports','قارن التقريرين'),'btn primary','test','mismatch')}
        ${a('/api/exercises/materials',t('Inspect exercise data','بيانات التمرين'),'inline','code')}</div>`)}
    ${details(t('What the checks cover','نطاق الاختبارات'),h`
      <p>${t('Inspect the inputs, expected results and observed outputs below. Try searching for 18 days or 18063100.',
        'افحص المدخلات والنتائج المتوقعة والفعلية أدناه. جرّب البحث عن الرمز 18063100.')}</p>
      <code dir="ltr">v${report.version}<br>SHA-256 ${report.fixture_sha256}</code>
      <div class="actions">${a('/api/benchmark',t('Raw results','النتائج الخام'),'inline','code')}</div>`)}
    ${details(t('Coverage and source limits','التغطية وحدود المصادر'),h`<p>${t('The totals include rows held for review. Only a supported code and rule can unlock a calculation.',
       'يشمل العدد بنوداً تحتاج إلى مراجعة يدوية. لا تقدَّم تعرفة افتراضية للرموز غير المدعومة.')}</p>
       ${kv(treaties.treaties.map(z=>[destination(z.corridor),num(z.lines)]))}
       ${a('/api/v1/rulepacks',t('Source manifest','قائمة المصادر'),'inline','external')}`)}
    <div class="filters"><input type="search" id="test-filter" placeholder="${t('Search by code, case or phrase','البحث بالرمز أو الملف أو العبارة')}" aria-label="${t('Filter checks','تصفية الاختبارات')}"><output id="match-count">${report.cases.length}</output></div>
    ${report.cases.map(row=>details(h`<small>${row.id}</small> <bdi>${row.reason}</bdi>
       ${tag(row.passed?t('Pass','مطابق'):t('Fail','فشل'),row.passed?'good':'warn')}`,
       h`<b>${t('Input','المدخل')}</b>${full(row.input)}
         <div class="grid"><div><b>${t('Expected','المتوقع')}</b>${full(row.expected)}</div><div><b>${t('Observed','الفعلي')}</b>${full(row.observed)}</div></div>
         ${row.url&&sourceLink(row.url,t('Check source','تحقق من المصدر'))}`,false,'test-row'))}`
}

function api([mcp,pack]) {
  return h`<h3>${t('Inspect the calculation','افحص الحساب')}</h3>
    <p>${t('The local bilingual classifier selects a read-only calculation. The policy engine and reviewer control approvals.',
      'يختار مصنّف الأسئلة المحلي حساباً للقراءة فقط. يتحكم محرك القواعد والمراجع بالموافقات.')}</p>
    <div class="actions">${a('/docs',t('API reference','مرجع API'),'btn','code')}
      ${sourceLink('https://github.com/CylentisAI/originbridge',t('Source on GitHub','المصدر على GitHub'),'inline')}</div>
    <h3>${t('Schedule snapshot','نسخة الجدول')} · ${pack.version}</h3>
    <p>${t('The manifest records source URLs, file digests and the snapshot signature. Demo signatures attest to integrity relative to the key. No government endorsement is implied.',
      'يتضمن السجل روابط وبصمات المصادر وتوقيع النسخة. يثبت التوقيع سلامة البيانات بالمقارنة مع المفتاح ولا يمثل اعتماداً حكومياً.')}</p>
    <div class="links">${Object.entries(pack.manifest.sources).map(([name,x])=>sourceLink(x.url,name))}</div>
    <div class="actions">${a('/api/v1/rulepacks',t('Manifest','السجل'),'btn','file')}
      ${a('/api/v1/rulepacks/snapshot',t('Download snapshot','تنزيل النسخة'),'inline','download',true)}</div>
    <h3>MCP · ${mcp.tools.length} ${t('tools','أدوات')}</h3>
    <div class="actions">${a('/protocol?lang='+document.documentElement.lang,t('Try MCP and draft signing','جرّب الأدوات وتوقيع المسودة'),'btn','shield')}</div>
    <p>${t('Use HTTP POST at /mcp with a JSON-RPC request. Authorised draft signing records a model. These tools cannot contact suppliers or approve a case.',
      'أرسل طلب JSON-RPC إلى مسار /mcp عبر HTTP POST. لا يمكن الاتصال بالموردين أو اعتماد السجلات هنا.')}</p>
    ${full({jsonrpc:'2.0',id:1,method:'tools/list'})}
    <ul dir="ltr">${mcp.tools.map(x=>h`<li><code>${x}</code></li>`)}</ul>`
}
function other(r) {
  const x=r.shipment
  const drift=r.drift_guard
  return h`<h3>${t('Stress the input costs','اختبار ارتفاع تكلفة المدخلات')}</h3>
    <p>${t('Change foreign non-originating inputs priced outside AED and USD, holding FOB and ex-works fixed. The origin test is separate from profitability.',
      'غيّر قيمة المدخلات الأجنبية غير المستوفية للمنشأ والمسعرة بغير الدرهم والدولار مع تثبيت سعر التصدير وسعر المصنع. يختلف شرط المنشأ عن الربحية.')}</p>
    <form class="form-pair" id="stress"><label>${t('Change · %','التغير · %')}<input type="number" step="0.1" name="fx" min="-95" max="500" value="10" required></label>
      <button class="btn" type="submit">${t('Recalculate','أعد الحساب')}</button></form>
    <div id="stress-result" tabindex="-1">${formResult('stress',drift)}</div>
    ${drift.expiring_declarations.length>0 && details(t('Upcoming expiries','تواريخ انتهاء قريبة'),kv(drift.expiring_declarations.map(row=>[row.line_id,date(row.expiry_date)])))}
    <h3>${t('Look up a tariff line','البحث عن بند تعرفة')}</h3>
    <form id="lookup" class="stack">
      <div class="grid">${corridor(x.destination_corridor)}
      <label>${t('HS family or national code','الفئة أو الرمز الوطني')}<input name="code" dir="ltr" maxlength="28" value="${x.product_hs_code}" required></label></div>
      <button class="btn" type="submit">${t('Check today’s schedule','تحقق من جدول اليوم')}</button>
    </form>
    <div id="lookup-result" tabindex="-1"></div>
    ${details(t('Find a candidate HS code','ابحث عن رمز جمركي مرشح'),h`<form class="stack" id="triage">
      ${corridor(x.destination_corridor)}
      <label>${t('Product description or code','وصف المنتج أو رمزه')}<input name="product_description" maxlength="500" dir="auto" value="${x.product_name}" required></label>
      <button class="btn" type="submit">${t('Find leads','ابحث')}</button></form>
      <div id="triage-result" tabindex="-1"></div>`)}
    ${details(t('Compare destination schedules','قارن جداول الوجهات'),h`<p>${r.radar.headline}</p>${full(r.radar.corridors)}`)}
    <div class="actions">${button('vault',t('Full analysis JSON','ملف التحليل الكامل'),'btn','download')}</div>`
}
export function formResult(id,res) {
  if(id==='stress') return h`${kv([[t('Exposed materials','المواد المعرضة للتغير'),aed(res.floating_fx_exposure_aed)],
      [t('Stress tested','التغير المختبر'),pct(res.fx_shock_tested_pct)],
      [t('Value added','القيمة المضافة'),pct(res.shocked_rvc_pct)],
      [t('Screen','الفحص'),originName(res.shocked_status)],
      [t('Cost rise at origin threshold','زيادة التكلفة عند حد المنشأ'),res.break_even_foreign_cost_rise_pct==null?'—':pct(res.break_even_foreign_cost_rise_pct)],
      [t('Cost rise requiring valuation review','زيادة التكلفة التي تتطلب مراجعة التقييم'),res.valuation_review_rise_pct==null?'—':pct(res.valuation_review_rise_pct)]])}${details(t('Calculation detail','تفاصيل الحساب'),full(res))}`
  if(id==='lookup') return h`${nationalReading(res.national)}
      ${res.evidence.schedule&&details(t('Agreement row','بند الاتفاقية'),full(res.evidence.schedule))}
      <div class="links">${res.evidence.sources.map(x=>sourceLink(x.url,x.label))}</div><p>${res.notice}</p>`
  return h`${note(res.notice)}
    ${res.national?.map(n=>nationalReading(n))}
    ${res.national?.length>0&&h`<h4>${t('Original planning leads','مقترحات التخطيط الأصلية')}</h4>`}
    ${res.candidates.length?res.candidates.map(x=>h`<div class="fieldline">${sourceLink(x.source_url,x.hs8+' · '+x.title)}<p>${x.rule}</p></div>`):t('No keyword candidates.','لم يُعثر على رمز.')}`
}
export function support(key,s,value,data) {
  switch(key) {
    case 'api': return [t('Developer tools','أدوات المطوّر'),api(data)]
    case 'other': return [t('More checks','فحوص إضافية'),other(data)]
    case 'tests': return [t('Tests & sources','الاختبارات والمصادر'),tests(data),true]
    case 'privacy': return [t('Privacy & limits','الخصوصية والحدود'),h`
      ${note(t('Use sample or redacted data only. Local handsets stay in the simulation. An authorised WhatsApp connection can contact approved recipients. Check the activity log for receipts. No purchase, customs claim or certificate is issued.',
        'استخدم بيانات تجريبية أو منقحة فقط. هواتف المحاكاة محلية. يمكن لاتصال واتساب المفوّض مراسلة المستلمين المعتمدين. راجع إيصالات النشاط. لا يتم شراء أو تقديم طلب جمركي أو إصدار شهادة.'),'warm','shield')}
      <h3>${t('What stays here','ما يتم الاحتفاظ به')}</h3>
      <p>${t('Analysis runs on this server. Case details, extracted quote evidence, input names and signed records are linked to a browser cookie. Anyone using this session can open them. This sandbox has no application-level database encryption or user accounts.',
        'يتم التحليل على الخادم. ترتبط تفاصيل الحالة والنصوص المستخرجة وأسماء الملفات والسجلات بملف تعريف ارتباط. تتاح لمن يستخدم الجلسة. لا توفر المحاكاة حسابات أو تشفير قاعدة البيانات على مستوى التطبيق.')}</p>
      <p>${t('Default sessions last up to 24 hours. An exercise or retained journal has a separate expiry. Check session settings. Expired records are removed on a later write. Delete a case from history to withdraw its online seal. Previously downloaded files remain with the recipient.',
        'مدة الجلسة الافتراضية ٢٤ ساعة. للمحاكاة والسجل المحفوظ تواريخ انتهاء مستقلة. راجع إعدادات الجلسة. تُزال السجلات المنتهية في عملية كتابة لاحقة. يمكن حذف الملف لإلغاء التحقق عبر الإنترنت، وتبقى النسخ المنزّلة لدى المستلم.')}</p>
      <p>${t('The PDF and full ZIP contain costs. Share only a reviewed recipient copy. The JSON reader runs locally. Importing a correction stores the selected fields and note in the case. Keep sensitive information out of free text.',
        'يحتوي ملف PDF والحزمة الكاملة على التكاليف. شارك نسخة المراجع بعد فحصها فقط. يعمل قارئ JSON محلياً. يحفظ استيراد التصحيح الحقول المطلوبة والملاحظة في الملف. تجنب النصوص الحساسة.')}</p>
      <h3>${t('What the seal proves','ماذا يثبت الختم؟')}</h3>
      <p>${t('Anyone with the full QR link can check record integrity and see the screening status and file fingerprints. The check hides names, costs and inputs. It does not authenticate the supplier, goods or issuer.',
        'يمكن لحامل رابط التحقق الاطلاع على نتيجة الفحص وبصمات الملفات دون الأسماء أو التكاليف أو المدخلات. لا يثبت الختم هوية المورد أو صحة البضائع أو الجهة المصدرة.')}</p>
      <h3>${t('Scope','النطاق')}</h3>
      <p>${t('All twenty markets support shipment checks. The exact code and date determine which product rules and duty comparisons are available. A reviewer must confirm classification, conditions, current law and commercial terms. Compare suppliers for one approved change before shipping documents arrive. Conflicts stop sourcing. Sealing requires four consistent document types.',
        'تتاح فحوص الشحنات في عشرين سوقاً. يحدد الرمز الدقيق والتاريخ قواعد المنتج ومقارنات الرسوم المتاحة. على مختص تأكيد التصنيف والشروط والقانون الجاري. يمكن مقارنة الموردين لتغيير مدخل واحد معتمد قبل وصول مستندات الشحن. يتوقف التوريد عند التعارض. يلزم توافق أربعة أنواع من المستندات لختم السجل.')}</p>
      ${button('history',t('Manage cases','إدارة الملفات'),'btn','history')}`]
    case 'history': return [t('Case history','سجل الملفات'),h`
      <p>${t('This workspace only. Download sealed records before access expires.','ملفات مساحة العمل الحالية فقط. نزّل السجلات قبل انتهاء الوصول.')}</p>
      ${data.cases.length?data.cases.map(c=>h`<div class="case-row">
        ${button('resume',h`<span>${stateName(c.state)}</span><small dir="ltr">${c.case_id.slice(0,11)} · ${date(c.updated_at,true)}</small>`,'','',c.case_id)}
        ${button('remove',h`<span class="sr">${t('Delete case','حذف ملف')} ${c.case_id.slice(0,11)}</span>`,'square','trash',c.case_id)}
      </div>`):note(t('No saved cases yet. Start a supplier search to create one.','لا توجد ملفات محفوظة.'))}`]
    case 'remove': return [t('Delete this case?','حذف هذا الملف؟'),h`<p dir="ltr">${value}</p>
      ${note(t('This deletes the server record and disables its online seal. Copies already downloaded will remain. This cannot be undone.',
        'سيُحذف السجل من الخادم ويتوقف رابط التحقق. ستبقى النسخ المنزّلة سابقاً. لا يمكن التراجع.'),'warm','warn')}
      <div class="actions">${button('close',t('Keep case','الاحتفاظ بالملف'),'btn')}
        ${button('confirm-delete',t('Delete permanently','حذف نهائي'),'btn loss','trash',value)}</div>`]
    default: throw new Error(t('Unknown review panel.','صفحة غير معروفة.'))
  }
}
