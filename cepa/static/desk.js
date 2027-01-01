import {comparisonBasis,destination as marketName} from './destinations.js'
import {h, t, num, aed, pct, threshold, date, days, rtl, ic, sourceLink, button, a, go, note, tag, details, table, labels, vendor, originName, stateName, originExplanation} from './ui.js'
import {ruleText} from './rule-text.js'
import {deskScope} from './case-log.js'
import {caseView} from './review.js'
import {readiness,counts} from './shipping.js'
import {versions} from './handoff.js'

export const github = 'https://github.com/CylentisAI/originbridge'
export function sidebar(s) {
  const names = labels()
  return h`<div class="navigation">
    <a href="/" class="wordmark" lang="en" dir="ltr"><img src="/static/logo.svg" width="34" height="34" alt="">OriginBridge</a>
    <a class="wa-return" href="/whatsapp?lang=${t('en','ar')}${s.c?'&case='+s.c.case_id:''}">${ic('chat')}${t('WhatsApp agent','وكيل واتساب')}</a>
    <nav aria-label="${t('Shipments','الشحنات')}">
    <a class="nav-btn" href="/operations?lang=${t('en','ar')}${s.c?'&case='+s.c.case_id:''}">${ic('list')}${t('Export operations','عمليات التصدير')}</a>
    ${button('import', t('Check a shipment','فحص شحنة'), 'btn add', 'plus')}
    ${button('history', t('Case history','سجل الملفات'), 'nav-btn', 'history')}
    ${button('plan',t('Plan before shipping','التخطيط قبل الشحن'),'nav-btn','clock','',s.run?.early&&!s.c&&h`aria-current="page"`)}
    <h2>${t('Sample shipments','شحنات تجريبية')}</h2>
    ${s.all.map((example,i)=>button('sample', h`<span><strong>${names[i]?.[1] || example.title}</strong><small>${names[i]?.[2] || example.badge}</small></span>`,
       'nav-btn sample', names[i]?.[0] || 'box', i, !s.run?.early && s.index===i && h`aria-current="page"`))}
    <div class="more">
      ${a('/reviewer'+(rtl()?'?lang=ar':''),t('Open reviewer file','فتح ملف المراجعة'),'nav-btn','docs')}
      ${button('panel',t('Tests & sources','الاختبارات والمصادر'),'nav-btn','test','tests')}
      ${button('panel',t('Developer tools','أدوات المطوّر'),'nav-btn','code','api')}
      ${a('/deck/',h`${t('Pitch deck','العرض التقديمي')}${ic('external',14)}`,'nav-btn','deck')}
    </div>
    </nav>
    <div class="credit">${button('panel', t('Privacy & limits','الخصوصية والحدود'),'nav-btn','shield','privacy')}
    <span dir="ltr">Cylentis AI · v${s.health.version}</span></div>
  </div>`
}

function hero(s) {
  const ship = s.c?.original_shipment || s.run.shipment
  const id = s.index
  const place = marketName(ship.destination_corridor)
  const route = id < 0 ? [t('UAE','الإمارات'), place] :
    [t('Dubai','دبي'), [t('Mumbai','مومباي'), t('Sydney','سيدني'), place, place, t('Mumbai','مومباي')][id]]
  const product = [t('Botanical serum, 50 ml','مصل نباتي، 50 مل'),t('HVAC control valves','صمامات تحكم'),t('Chocolate gift tins','علب شوكولاتة'),t('Curtain wall frames','إطارات واجهات'),t('Night serum, 50 ml','مصل ليلي، 50 مل')][id] || ship.product_name
  const compact = !!s.c || s.run.early || s.index !== 0 || s.run.shipment.scenario_kind === 'what_if'
  return h`<div class="route ${compact && 'compact'}">
    <div><h1>${route[0]}${ic('arrow',32)}<bdi>${route[1]}</bdi></h1>
      <p><bdi>${product}</bdi><bdi dir="ltr">HS ${ship.product_hs_code || '—'}</bdi><bdi dir="ltr">FOB ${aed(ship.fob_value_aed)}</bdi></p>
    </div>
    ${button('panel', t('Shipment details','تفاصيل الشحنة'),'btn photo-link','box','materials')}
  </div>`
}

function steps(s) {
  let stage = s.c?.state
  const labels = [t('Plan','خطّط'), t('Prepare','جهّز'), t('Verify','تحقّق'), t('Record','السجل')]
  if (stage === 'DOCUMENT_HOLD') labels[1]=t('On hold','متوقف')
  if (stage === 'ESCALATED') labels[2] = t('Escalated','تدخل بشري')
  const i = !s.c ? 0 : stage==='PACK_GENERATED' ? 3 : ['AWAITING_FINAL_APPROVAL','ESCALATED','SCREEN_COMPLETE'].includes(stage) ? 2 : 1
  return h`<ol class="steps" aria-label="${t('Progress','التقدم')}">${labels.map((name,k)=> h`<li class="${k<i?'done':''}" ${k===i && h`aria-current="step"`}>
    <span>${k<i ? ic('check',14) : k+1}</span>${name}</li>`)}</ol>`
}

function valueChart(v, plan) {
  if (!v.rvc_checks.length || !v.best_rvc_required_pct) return ''
  const second = plan && plan.new_best_rvc_method === v.best_rvc_method
  const limit = v.best_rvc_required_pct
  const scale = Math.max(60, Math.ceil(Math.max(limit, v.best_rvc_pct, second ? plan.new_best_rvc_pct : 0) / 10 + 0.15)*10)
  const bar = (title, x, tone) => h`<div class="bar-row ${tone}"><span>${title}</span>
    <div class="track"><i style="--width:${Math.max(0,x)/scale*100}%"></i></div><b dir="ltr">${threshold(x,limit)}</b></div>`
  return h`<div class="value-chart">
    <div class="axis-row"><span class="axis"><span style="--point:${limit/scale*100}%">${t(pct(limit)+' required','المطلوب '+pct(limit))}</span></span></div>
    ${bar(t('Current bill','حالياً'), v.best_rvc_pct, v.best_rvc_pct<limit?'short':'')}
    ${second && bar(t('With swap','بعد التبديل'),plan.new_best_rvc_pct,'possible')}
    <div class="marker" aria-hidden="true"><div style="--point:${limit/scale*100}%"></div></div>
  </div>`
}

function duty(v) {
  const e = v.economics
  if (!e?.available) return ''
  return h`<div class="duty">
    <div>${e.lower_duty_aed!=null?t('Ordinary duty is lower. No additional saving.','الرسم العادي أقل. لا وفر إضافياً.'):h`<strong>${aed(e.buyer_gross_aed)}</strong> ${t('in potential duty relief','وفر جمركي محتمل')}`}<br><small class="muted">${comparisonBasis(v.evidence?.national)}</small></div>
    ${button('panel',t('View calculation','عرض الحساب'),'inline','calc','tariff')}
  </div>`
}

function canStart(run) {
  const swaps=run.verdict.swap_plans[0]?.swaps
  return run.doc_audit.planning_allowed && run.verdict.status==='DOES_NOT_QUALIFY' && swaps?.length===1 &&
    swaps[0].recommended_suppliers.some(row=>row.country==='AE'&&row.supplier_id&&row.estimated_lead_time_days>0)
}

function start(s) {
  const v = s.run.verdict
  const p = v.swap_plans[0]
  const isSample = s.index === 0 && s.run.shipment.scenario_kind === 'sample'
  const target = p.swaps[0]
  const rescue = canStart(s.run)
  const d=s.run.doc_audit
  const credit=d.checklist.some(x=>x.kind==='letter_of_credit'&&x.ids.length)
  const reserve = s.run.shipment.post_delivery_days
  const description = isSample ? t('bottles and closures','العبوات والأغطية') : target.description
  const destination = target.target_origin==='AE' ? t('UAE','إماراتي') : target.target_origin
  const changes = p.swaps.map(x=>x.line_id).join(' + ')
  const single = p.swaps.length===1
  const shift = v.ctc_required && v.ctc_required!=='NONE'
  const title = v.rvc_shortfall_aed>0 && v.rvc_shortfall_pct < .01 ?
    t(h`Local value is ${aed(v.rvc_shortfall_aed)} short`, h`فجوة القيمة المحلية ${aed(v.rvc_shortfall_aed)}`) :
    v.rvc_shortfall_pct>0 ? t(`Local value falls ${num(v.rvc_shortfall_pct)} points short`, `القيمة المحلية أقل من المطلوب بـ ${num(v.rvc_shortfall_pct)} نقطة`) : originName(v.status)
  return h`<div class="intro">
    <h2 tabindex="-1" id="decision">${title}</h2>
    <p class="lead">${single ?
      t(h`${v.rvc_shortfall_aed > 0 && v.rvc_shortfall_pct >= .01 ? h`The gap is <bdi>${aed(v.rvc_shortfall_aed)}</bdi>. ` : ''}The factory could meet the rule by switching the <strong dir="auto">${description}</strong> to a supplier with documented ${destination} origin.`,
      h`${v.rvc_shortfall_aed > 0 && v.rvc_shortfall_pct >= .01 ? h`تبلغ الفجوة ${aed(v.rvc_shortfall_aed)}. ` : ''}قد يسد المصنع الفجوة بشراء <strong dir="auto">${description}</strong> من مورد لديه إثبات منشأ ${destination}.`) :
      t(h`Test these inputs together with documented origin, <strong>${changes}</strong>. Recheck each source before proceeding.`,
        h`اختبر هذه المدخلات معاً بإثبات المنشأ <strong>${changes}</strong>. تحقق من كل مصدر قبل المتابعة.`)}</p>
    ${valueChart(v,p)}
    <div class="under">${button('panel',h`${ruleText(v.best_rvc_method) || t('Rule','القاعدة')}${shift && h` · ${v.ctc_required} ${(v.effective_ctc_passed??v.ctc_passed)?t('passed','مستوفى'):t('review','مراجعة')}`} ${ic('next',14)}`,'inline muted','','origin')}
    ${button('panel',h`${changes}${single&&h` · ${aed(target.current_cost_aed)}`} ${ic('next',14)}`,'inline muted','','materials')}</div>
    ${duty(v)}
    ${rescue&&s.run.shipment.sourcing_mode!=='exercise'&&h`<div class="actions">
      ${button('swap',go(t('Test this sourcing change','اختبر هذا التغيير')),'btn','',p.plan_id)}
      ${button('panel',t('Sourcing assumptions','افتراضات التوريد'),'btn','','candidates')}</div>`}
    ${rescue&&!d.release_ready&&h`<div class="phase">
      <div>${counts(d)}<small>${t('Compare suppliers now. Add evidence before release.','قارن الموردين الآن وأضف الأدلة قبل الإصدار.')}</small></div>
      ${button('panel',t('Checklist','القائمة'),'inline','docs','docs')}</div>`}
    ${rescue ? h`<form id="start" class="start">
      <label><span>${!credit?t('Buyer deadline · shipment window','مهلة الشحن المحددة من المشتري'):reserve ? t('Letter of credit · shipment window','مهلة الشحن في الاعتماد المستندي') : t('Letter of credit · delivery window','مهلة التسليم في الاعتماد المستندي')}</span>
        <span class="number"><input type="number" name="days" min="1" max="180" step="1" value="${s.days}" inputmode="numeric" required dir="ltr"><span>${t('calendar days','يوماً تقويمياً')}</span></span>
      </label>
      <button class="btn primary" type="submit">${go(t('Find a supplier','ابحث عن مورّد'))}</button>
      </form>
      ${reserve>0 && h`<div class="under"><span>${t('Reserved after delivery','محجوزة بعد التسليم')} · <b>${days(reserve)}</b></span>
        ${button('edit',t('Adjust time','تعديل المهلة'),'inline','edit')}</div>`}
      <div class="picks"><span>${t('Try another window','جرّب مهلة أخرى')}</span>
      ${[5,9,12,20].map(d=>button('window',days(d),'choice','',d,h`aria-pressed="${s.days===d?'true':'false'}"`))}
      ${!reserve && button('reserve',t('Add production time','أضف وقت الإنتاج'),'inline')}</div>
      ${isSample&&d.release_ready&&button('plan',t('Try this order before the documents arrive','جرّب الطلب قبل وصول المستندات'),'inline early-link','clock')}
      ${s.run.early&&button('sample',t('Return to full sample','العودة إلى المثال الكامل'),'inline early-link','reload','0')}` :
      h`<div class="actions">${button('swap',go(t('Test this sourcing change','اختبر هذا التغيير')),'btn primary','',p.plan_id)}
      ${button('panel',t('Sourcing assumptions','افتراضات التوريد'),'btn','','candidates')}</div>
      ${note(t('Sourcing requires a single approved change, a matching UAE supplier and no conflicting evidence. This is a cost sensitivity only.','يلزم تغيير مكوّن واحد معتمد ومورّد إماراتي مناسب وعدم وجود أدلة متعارضة. هذه محاكاة للتكلفة فقط.'))}`}
    </div>`
}

function noticeReplay({source,control},audit) {
  const observed = audit.documents.flatMap(doc=>doc.observations.map(o=>[doc.doc_id,o.value]))
  return h`<div class="evidence-replay">
    <h3>${t('One yarn, two records','خيط واحد وسجلان')}</h3>
    <div class="grid">${observed.map(([id,value])=>h`<div class="fieldline">
      <small>${id==='LAB'?t('Lab report','تقرير المختبر'):t('Declared fibre','الألياف المصرح بها')}</small>
      <strong>${t(value,value==='nylon'?'نايلون':'بوليستر')}</strong>
    </div>`)}</div>
    <p>${control ? t('Fictional comparison. Only the lab result changed. Matching labels cannot authenticate a product.',
       'مقارنة افتراضية تغيّرت فيها نتيجة الفحص فقط. تطابق الاسمين لا يثبت صحة المنتج.') :
       t('Mundra Customs described a discrepancy in a show cause notice. This exercise recreates the allegation only. The parties, terms and figures are fictional.',
       'وصفت جمارك موندرا اختلافاً في إخطار لطلب الإيضاح. يعيد هذا التمرين تمثيل الادعاء فقط. الأطراف والشروط والأرقام افتراضية.')}</p>
    <p>${t('Practice date · 31 January 2025. From 2 February the duty on this fabric also needs weight and customs currency evidence.',
        'تاريخ التمرين 31 يناير 2025. من 2 فبراير يتطلب رسم هذا النسيج أيضاً إثبات الوزن وعملة الجمارك.')}</p>
    <div class="actions">${button('exercise',control?t('Restore the mismatch','استعادة الاختلاف'):t('Try a matching report','جرّب تقريراً مطابقاً'),
       'btn','book',control?'mismatch':'control')}
      ${sourceLink(source.url,t('Mundra notice 42 · para. 46','إخطار موندرا 42 · الفقرة 46'),'inline')}</div>
  </div>`
}

function screen(s) {
  const {verdict:v,doc_audit:d} = s.run
  if (v.status === 'DOES_NOT_QUALIFY' && v.swap_plans.length) return start(s)
  const question = v.blocking_questions[0]
  const conflict = d.discrepancies.length>0
  const mismatch = v.status==='HOLD_EVIDENCE' && d.discrepancies.some(x=>x.code==='MATERIAL_MISMATCH')
  const pass = v.status === 'QUALIFIES'
  const manual = s.index === -1
  return h`<div class="intro">
    <div class="subline">${tag(pass?t('Preliminary','مبدئي'):t('Review required','تلزم المراجعة'),pass?'good':'warn')}
      ${s.run.shipment.scenario_kind === 'what_if' && tag(t('What-if','محاكاة'))}</div>
    <h2 id="decision" tabindex="-1">${mismatch?t('Two records disagree','تعارض بين مستندين'):originName(v.status)}</h2>
    <p class="lead" dir="auto">${mismatch?t('Check which material went into this batch. The percentage alone cannot resolve the conflict.','تحقق من المواد المستخدمة في هذه الدفعة. النسبة لا تحسم التعارض.') : question ? t(question.question_en, question.question_ar) : originExplanation(v,s.run.shipment)}</p>
    ${s.run.exercise && noticeReplay(s.run.exercise,d)}
    ${s.run.exercise && mismatch && valueChart(v)}
    ${question && h`<p dir="auto">${question.why_it_changes_decision}</p>
      <form id="resolve" class="stack">
        <input type="hidden" name="line_id" value="${question.line_id}">
        <label>${t('Manufacturing country · 2 letters','بلد الصنع · حرفان')}<input name="origin_country" maxlength="2" minlength="2" pattern="[a-zA-Z]{2}" dir="ltr" placeholder="AE" required></label>
        <label class="check"><input type="checkbox" required>${t('I have checked the origin evidence or I am testing a sample assumption.','راجعت إثبات المنشأ أو أختبر افتراضاً تجريبياً.')}</label>
        <button class="btn primary" type="submit">${go(t('Check this answer','تحقق من الإجابة'))}</button>
      </form>`}
    ${conflict && h`<div class="issues">${d.discrepancies.map(x=>h`<div>${ic('warn',16)}<span dir="auto">${x.category}</span><bdi>${x.doc_ids.join(', ')}</bdi></div>`)}</div>
      ${button('panel',go(t('Compare document fields','قارن حقول المستندات')),'btn primary','','docs')}`}
    ${!conflict && !question && (pass || v.status==='DOES_NOT_QUALIFY') && h`${valueChart(v)}${duty(v)}`}
    ${!conflict&&!question&&pass&&s.run.shipment.scenario_kind!=='what_if'&&h`<form id="start" class="start">
       <label><span>${t('Shipment window','مهلة الشحن')}</span>
       <span class="number"><input type="number" name="days" min="1" max="180" value="${s.days}" required dir="ltr">
       <span>${t('calendar days','يوماً تقويمياً')}</span></span></label>
       <button class="btn primary" type="submit">${go(t('Save to shipment desk','حفظ في مكتب الشحن'))}</button>
    </form>`}
    ${!conflict&&!question&&!pass && v.status!=='DOES_NOT_QUALIFY' && note(t('This screen cannot support a claim. Keep the reason for the hold with the source documents.','لا يمكن الاعتماد على هذا الفحص لتقديم طلب. احتفظ بسبب التوقف مع مستندات المصدر.'),'warm','warn')}
    <div class="actions">
      ${!conflict && !question && button('panel',t('Inspect the origin rule','راجع قاعدة المنشأ'),'btn primary','book','origin')}
      ${button('edit',v.evidence?.national?.process_check?.question?t('Check production record','راجع سجل الإنتاج'):manual?t('Edit shipment','تعديل الشحنة'):t('Edit a copy','تعديل نسخة'),'btn','edit')}
      ${s.previous && button('undo',t('Undo change','تراجع'),'btn','left')}
    </div></div>`
}

const questionLabels = () => ({
  origin:t('Why did my shipment fail?','لماذا لم نتأهل؟'), duty:t('How much import duty is at stake?','كم يوفر المستورد من الجمارك؟'),
  split:t('Who pays for the switch?','من يتحمل التكلفة؟'), supplier:t('Why change the bottles?','لماذا نغيّر العبوات؟'),
  sources:t('Show me the legal sources','أرني المصادر الرسمية'), deadline:t('What if we had 20 days?','ماذا لو كان لدينا ٢٠ يوماً؟'),
  fast:t('What if we only had 9 days?','لو كانت المهلة ٩ أيام؟'), quote:t('What does the quote say?','ماذا قال المورد؟'),
  privacy:t('Who can see my case?','من يمكنه رؤية ملفي؟'), documents:t('Do my documents agree?','هل يوجد تعارض؟'),
  reserve:t('Reserve 3 days for production','احجز ٣ أيام للتصنيع'),
  control:t('What does the QR code prove?','ماذا يثبت رمز التحقق؟')
})
function suggestions(s) {
  const c = s.c
  if (!c) return s.index===0 ? ['split','fast','sources'] : ['sources','documents','privacy']
  if (c.has_pack) return ['control','deadline','reserve']
  if (c.state==='SCREEN_COMPLETE')return ['documents','duty','sources']
  if (c.deal&&c.state!=='AWAITING_DOCUMENTS') return ['deadline','split','reserve']
  if (['ESCALATED','DOCUMENT_HOLD','AWAITING_DOCUMENTS'].includes(c.state)) return ['deadline','documents','sources']
  if (c.latest_quote.sha256) return ['deadline','split','quote']
  return ['fast','split','sources']
}
export function askView(s) {
  const q = s.ask
  const shortcuts = questionLabels()
  return h`<div class="questions">
    <h2>${ic('chat',20)}${t('Ask OriginBridge','اسأل OriginBridge')}</h2>
    ${q ? h`<div class="reply">
      <div><strong dir="auto">${q.text}</strong>${button('clear-answer',h`<span class="sr">${t('Clear answer','مسح الإجابة')}</span>`,'square','x')}</div>
      <p lang="${q.language}" dir="${q.language==='ar'?'rtl':'ltr'}">${q.answer}</p>
      ${q.sources.length>0 && h`<div class="links">${q.sources.map(ref=>sourceLink(ref.url,ref.label))}</div>`}
      ${q.projection?.rows?.length>0 && table([t('Option','الخيار'),t('Days','الأيام'),t('Basis','الأساس')],q.projection.rows.map(row=>[
        vendor(row.name),row.lead_days||'—',row.eligible ? (row.basis==='quote'?t('Quote','عرض سعر'):t('Estimate','تقدير')) : t('Out','مستبعد')]))}
      ${details(t('How this was answered','كيف تم الرد'), h`<p>${t('Local bilingual classifier → read-only tool. The match score measures similarity to an example, never trade confidence.','مصنّف ثنائي اللغة يختار أداة للقراءة فقط. تقيس الدرجة التشابه مع مثال تدريبي.')}</p>
        <code dir="ltr">${q.classifier} · ${q.nearest_similarity}<br>${q.tool}</code>`)}
    </div>` :
    h`<div class="prompts">${suggestions(s).map(k=>button('suggest',h`${shortcuts[k]}${ic('next',14)}`,'prompt','',shortcuts[k]))}</div>`}
    <form id="ask" class="ask-bar"><input name="question" autocomplete="off" dir="auto" maxlength="360" minlength="2" required
      placeholder="${t('Ask about this shipment…','اسأل عن هذه الشحنة…')}" aria-label="${t('Question about shipment','سؤال عن الشحنة')}">
      <button type="submit" class="square" aria-label="${t('Ask','اسأل')}">${ic('ask')}</button></form>
    <div class="read-only">${t('Local model · Read-only · English / العربية','نموذج محلي · قراءة فقط · عربي / English')}</div>
  </div>`
}

function evidence(s) {
  const {verdict:v,doc_audit:d,shipment} = s.c || s.run
  const lines = [
    ['origin','calc',t('Origin rule','قاعدة المنشأ'),v.best_rvc_required_pct? pct(v.best_rvc_required_pct) : v.ctc_required],
    ['materials','box',t('Materials','المواد'),shipment.bom_lines.length===1?t('1 input','مدخل واحد'):t(shipment.bom_lines.length+' inputs',shipment.bom_lines.length+' مدخلات')],
    ['docs','docs',t('Documents','المستندات'),h`<span class="check-count">${d.present}/${d.required}
      <span>${d.checks_total?t(`${d.checks_passed}/${d.checks_total} checks`,`${d.checks_passed}/${d.checks_total} فحصاً`):t('No checks','بلا فحوص')}</span></span>`],
    ['tariff','book',t('Tariff & sources','التعرفة والمصادر'), v.evidence.schedule ? t('Year ','سنة ')+v.evidence.schedule.year : '—'],
    ['activity','list',t('Decision log','سجل القرارات'),s.c ? s.c.events.length : s.run.trace.length]
  ]
  if (s.c?.quotes?.length) lines.unshift(['quotes','file',t('Quote evidence','أدلة العروض'),s.c.quotes.length])
  return h`<div class="evidence"><h2>${t('Shipment evidence','أدلة الشحنة')}</h2>
    ${lines.map(([key, icon, title, sub])=>button('panel',h`<span>${title}</span><small>${sub}</small>${ic('next',15)}`,'e-link',icon,key))}
    ${button('panel',h`<span>${t('More checks','فحوص إضافية')}</span>${ic('next',15)}`,'e-link','branch','other')}
  </div>`
}

export function layout(s) {
  const run = s.c || s.run
  return h`<a class="skip" href="#decision">${t('Skip to decision','انتقل إلى القرار')}</a>
  <div class="workspace">
    <aside class="rail">${sidebar(s)}</aside>
    <div class="stage">
      <header class="top">
        ${button('menu',h`<span class="sr">${t('Open navigation','افتح القائمة')}</span>`,'square mobile','menu')}
        <span class="mobile mobile-brand" lang="en" dir="ltr">OriginBridge</span>
        <div class="crumb"><strong>${t('Shipment desk','مكتب الشحن')}</strong>${ic('next',14)}
         <span dir="ltr">${s.c ? s.c.case_id.slice(0,11) : run.shipment.shipment_id}</span>
         ${s.c && button('history',t('History','السجل'),'inline muted','history')}</div>
        <div class="tools">
          <a class="wa-mini" aria-label="${t('WhatsApp agent','وكيل واتساب')}" href="/whatsapp?lang=${t('en','ar')}${s.c?'&case='+s.c.case_id:''}">${ic('chat',20)}</a>
          ${button('panel',deskScope(s.c),'sandbox','lock',s.c?.conversation?.receipts?.length||s.c?.conversation?.mode==='paired'?'activity':'privacy')}
          ${button('language',t('العربية','English'),'language','world','',h`lang="${t('ar','en')}"`)}
        </div>
      </header>
      <main>
        ${hero(s)}
        <div class="spread">
          <section class="primary-col" aria-label="${t('Decision','القرار')}">
            ${(s.c || canStart(s.run)) ? steps(s) : ''}
            ${s.c && readiness(s.c)}
            ${s.c ? caseView(s) : screen(s)}
            ${s.c&&versions(s.c)}
            <div class="footlinks">
              ${s.c ? button('restart',t('Start over','بدء جديد'),'inline muted','reload') : s.run.verdict.status==='DOES_NOT_QUALIFY' && s.run.verdict.swap_plans.length>0 && button('edit',t('Edit shipment','تعديل الشحنة'),'inline muted','edit')}
              ${s.c ? button('panel', t('Decision log','سجل القرارات'),'inline muted','list','activity') :
                button('panel',t('Decision log','سجل القرارات'),'inline muted','list','activity')}
              ${s.c && button('remove', t('Delete case','حذف الملف'),'inline muted','trash',s.c.case_id)}
            </div>
          </section>
          <aside class="context" aria-label="${t('Questions and evidence','الأسئلة والأدلة')}">
            <div id="ask-area">${askView(s)}</div>${evidence(s)}
          </aside>
        </div>
        <footer>${ic('shield',16)}${t('Planning simulation. Confirm classification, origin, valuation and terms with a qualified reviewer before acting.','محاكاة للتخطيط. تأكد مع مختص من التصنيف والمنشأ والقيمة والشروط قبل اتخاذ إجراء.')}</footer>
      </main>
    </div>
  </div>`
}
