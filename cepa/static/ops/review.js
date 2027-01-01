// Exporter workspace. No bearer URLs, supplier originals or approval state are cached here.
import {h, $, t, date, ic, aed, pct, stateName} from '../ui.js'
import {entry as priorDeclaration} from './renewals.js'
import {ruleText} from '../rule-text.js'
import {comparisonBasis, basisTitle} from '../destinations.js'
import {access, attachAuthorities, authorityNotes, cite, complete, decision, dutyPayer, fixed,
  format, info, kind, local, rate, recordTime, released, role, roles, save, stage, tag, vlabel, yes} from '../review-parts.js'

const purpose={chamber:'invoice_check',origin:'origin_check',calculation:'professional_audit'}
const optional=(name,label)=>h`<label class="rv-check"><input type="checkbox" name="${name}"> <span>${label}</span></label>`
const confirm=(label,name='confirmed')=>h`<label class="rv-check"><input type="checkbox" name="${name}" required> <span>${label}</span></label>`
const costs=()=>confirm(t('I authorise disclosure of material costs, values and the duty calculation.',
  'أُجيز كشف تكاليف المواد والقيم وحساب الرسوم.'),'costs')
const submit=(name,icon='check',tone='primary')=>h`<div class="actions">
    <button type="submit" class="${tone}">${ic(icon,17)} ${name}</button></div>`
const btn=(id,label,glyph='',value='')=>h`<button type="button" data-review="${id}" data-id="${value}">
    ${glyph&&ic(glyph,16)} ${label}</button>`
const external=(url,name,icon='external')=>h`<a href="${url}" target="_blank" rel="noopener noreferrer">${ic(icon,16)} ${name}</a>`
const supplier=s=>s?.startsWith('AE-SAMPLE-')?t('Supplier ','المورّد ')+s.slice(-1):s
const approved=r=>r.suppliers?.map(supplier).join(' · ')
const portrait=(c,r)=>h`<div class="rv-row"><span class="eyebrow">${t('Finding','ملاحظة')} ${fixed(r.id.slice(0,8))}
  · <bdi dir="ltr">${vlabel(r.version)} ${r.opened_version&&h`→ ${vlabel(r.opened_version)}`}</bdi></span>
  ${tag(stage(r.status),r.status==='conflict'?'stop':['requested','pending','incomplete','hold'].includes(r.status)?'wait':'')}</div>
  <h2>${local(r.check.title)} ${r.line_id&&h`· ${fixed(r.line_id)}`}</h2>
  <p class="rv-muted"><bdi>${r.audience}</bdi> · ${decision(r.decision)} · ${date(r.created,true)}</p>
  <blockquote dir="auto">${r.note}</blockquote>`

function invitations(data){
  return h`<form id="rv-invite" data-command="grant" class="rv-form" autocomplete="off">
    <label>${t('Intended reviewer','المراجع المقصود')}
      <input name="audience" required dir="auto" minlength="2" maxlength="80" placeholder="${t('Reviewer name or team','اسم المراجع أو الفريق')}">
    </label>
    <label>${t('What can they inspect?','ماذا يمكنهم فحصه؟')}
      <select name="role">${roles.map(r=>h`<option value="${r}" ${r==='origin'&&h`selected`}>${role(r)}</option>`)}</select>
    </label>
    <div class="rv-rights"></div>
    <div class="rv-choices">
      <label>${t('Signed edition','النسخة الموقّعة')}
        <select name="edition">${data.editions.map(e=>h`<option value="${e.version}">${t('Version','الإصدار')} ${e.version}</option>`)}</select>
      </label>
      <label>${t('Access period','فترة الوصول')}
        <select name="minutes">${[[15,t('15 minutes','١٥ دقيقة')],[60,t('1 hour','ساعة')],[240,t('4 hours','٤ ساعات')],[1440,t('24 hours','٢٤ ساعة')]].map(([value,label])=>h`
          <option value="${value}" ${value===60&&h`selected`}>${label}</option>`)}</select>
      </label>
    </div>
    ${btn('preview',t('Preview the disclosure','معاينة الحقول المكشوفة'),'search')}
    ${optional('challenge',t('Allow findings and evidence requests','السماح بتسجيل الملاحظات وطلبات الإثبات'))}
    ${confirm(t('Share only this edition and permission level with the intended reviewer.',
      'مشاركة هذه النسخة ومستوى الصلاحيات المحدد فقط مع المراجع المقصود.'))}
    ${submit(t('Create private invitation','إنشاء دعوة خاصة'),'lock')}
    <small>${t('Anyone holding the link has this access until revoked, expired or the workspace closes. Protect it. No invitation is sent automatically.',
      'يمنح الرابط حامله هذا الوصول حتى الإلغاء أو انتهاء المدة أو إغلاق مساحة العمل. احفظه بسرية. لا تُرسل أي دعوة تلقائياً.')}</small>
  </form>`
}

function previewHint(key,current){
  return h`<p class="rv-muted">${access(key,current)}</p>${key==='calculation'&&costs()}`
}

function invitationPanel(data){
  return h`<div class="rv-row">
    <h2>${t('Invite a reviewer','دعوة مراجع')}</h2>${ic('user',19)}
    </div>${invitations(data)}`
}

function grantPanel(g,editions,current){
  const available=editions.filter(e=>!g.versions.includes(e.version))
  const count=g.activity.filter(a=>a.method!=='summary').reduce((sum,a)=>sum+a.uses,0)
  return h`<div class="rv-grant">
    <div class="rv-row"><h3><bdi>${g.name}</bdi></h3>
      ${tag(g.active?t('Active','نشط'):g.revoked?t('Revoked','ملغى'):t('Expired','منتهي الصلاحية'),g.active?'':'quiet')}</div>
    <p>${role(g.role)} · ${g.versions.map(v=>'v'+v).join(', ')} ·
      ${g.challenge?t('Findings allowed','يمكن تسجيل الملاحظات'):t('Read only','للقراءة فقط')}</p>
    <p class="rv-muted">${g.revoked?t('Revoked','أُلغي'):t('Expires','ينتهي')} ${recordTime(g.revoked||g.expires)}</p>
    ${g.active&&available.length>0&&h`<form data-command="extend" data-id="${g.id}" class="rv-form rv-tinted">
      <label>${t('Additional edition','نسخة إضافية')}
        <select name="edition">${available.map(e=>h`<option value="${e.version}">${t('Version','الإصدار')} ${e.version}</option>`)}</select></label>
      ${previewHint(g.role,current)}
      ${btn('preview',t('Preview these fields','معاينة الحقول'),'search',g.id)}
      ${confirm(t('Release this copy under the same grant and expiry.','مشاركة هذه النسخة بنفس الصلاحية والمدة.'))}
      ${submit(t('Share next edition','شارك النسخة التالية'),'docs')}
    </form>`}
    ${complete(h`${t('Access log','سجل الوصول')} · ${count} ${t('checks','فحوص')}`,h`
        <p class="rv-muted">${t('Server requests grouped by tool. Background status checks count separately.',
          'طلبات الخادم مجمّعة حسب الأداة. تُعرض فحوص الحالة التلقائية منفصلة.')}</p>
        ${g.activity.length?info(g.activity.map(a=>[
          h`${kind(a.method)} ${a.version>0&&vlabel(a.version)} · ${a.via}`,
          h`${a.uses} × <small>${date(a.seen,true)}</small>`])):t('No use recorded.','لم يُسجّل أي استخدام.')}
      `)}
    ${g.active&&complete(t('Revoke access','إلغاء الوصول'),h`<form class="rv-form" data-command="revoke" data-id="${g.id}">
      <p class="rv-muted">${t('This blocks further reads and findings. Downloads already held by the reviewer cannot be recalled. Separately approved supplier requests remain under your control.',
      'يمنع هذا مزيداً من القراءة والملاحظات. لا يمكن سحب النسخ المنزّلة مسبقاً. تبقى طلبات الموردين المعتمدة بصورة مستقلة تحت إدارتك.')}</p>
      ${confirm(t('Withdraw this invitation now.','إلغاء هذه الدعوة الآن.'))}
      ${submit(t('Revoke this link','إلغاء الرابط'),'lock','danger')}
    </form>`)}
  </div>`
}

function signedCopies(c,data,href){
  return h`<section class="card"><div class="rv-row">
      <h2>${t('Signed editions','النسخ الموقّعة')}</h2>${tag(String(data.editions.length),'quiet')}</div>
    <p class="rv-muted">${t('Keep the full pack and PDF private. Export only the appropriate portable file for offline review.',
       'احتفظ بالحزمة الكاملة وملف PDF بسرية. صدّر فقط الملف المناسب للمراجعة دون اتصال.')}</p>
    <div class="rv-editions">
    ${data.editions.map(e=>{
      const path='/api/cases/'+c.case_id+'/'
      return h`<div>
        <div class="rv-row"><strong>${vlabel(e.version)} · ${e.current?t('Current signed copy','النسخة الموقّعة الحالية'):t('Archived','مؤرشفة')}</strong>
          ${external(e.verify_url,t('Verify seal','تحقّق من الختم'),'shield')}</div>
        ${complete(t('Files and hash','الملفات والبصمة'),h`
          <code dir="ltr">${e.seal}</code>
          <div class="actions">
            ${external(path+'pdf?seal='+e.seal,t('Review PDF','ملف PDF'),'file')}
            <a download href="${path}bundle?seal=${e.seal}">${ic('download',16)} ${t('Private ZIP','حزمة ZIP خاصة')}</a>
          </div>
          ${['origin','chamber'].map(scope=>h`<div class="actions">${external(path+'reviewer/'+scope+'?seal='+e.seal,role(scope),'book')}
            <a download href="${path}reviewer/${scope}?seal=${e.seal}&amp;download=html">HTML</a>
            <a download href="${path}reviewer/${scope}?seal=${e.seal}&amp;download=json">JSON</a>
          </div>`)}`)}
      </div>`
    })}
    </div>
    <div class="actions">
      ${external(href('reader'),t('Portable reader','قارئ الملفات'),'book')}
      <a href="${href('desk')}">${ic('docs',16)} ${t('Shipment desk','مكتب الشحنة')}</a>
    </div>
  </section>`
}

function priorEvents(data){
  if(!data.history.length)return ''
  return h`<section class="card">
  ${complete(h`${t('Signed review history','سجل المراجعة الموقّع')} · ${data.history.length}`,h`
      <p class="rv-muted">${t('The event chain verifies against the recorded keys. The export includes confidential findings and evidence references.',
        'تطابق سلسلة الأحداث المفاتيح المسجلة. يتضمن التصدير الملاحظات السرية ومراجع الأدلة.')}</p>
      ${btn('audit',t('Save private event proofs','حفظ إثباتات الأحداث الخاصة'),'download')}
      <div class="rv-timeline">${[...data.history].reverse().map(r=>h`<div>
        <strong>${kind(r.kind)}</strong> · ${date(r.at,true)} · ${fixed((r.issue_id||r.grant_id).slice(0,8))}
        <br><code dir="ltr">${r.digest}</code></div>`)}</div>`)}
  </section>`
}



function assessment(r){
  const impact=r.impact
  if(!impact)return ''
  const trial=impact.calculation
  return h`<div class="rv-consequence">
    <h3>${t('What would resolve this?','كيف تُحل الملاحظة؟')}</h3>
    <p>${local(impact.resolution)}</p>
    ${impact.source&&h`<p class="rv-muted">${t('Earlier source','المصدر السابق')} · ${cite(impact.source,impact.page)}
        ${impact.valid_to&&h` · ${t('Valid through','ساري حتى')} ${date(impact.valid_to)}`}</p>`}
    ${impact.recalculation_unavailable&&h`<p class="rv-alert">${t('This release cannot replay that assumption. Inspect the original calculation.',
        'لا يمكن إعادة حساب هذا الافتراض بالإصدار الحالي. راجع الحساب الأصلي.')}</p>`}
    ${trial&&h`<div class="rv-tinted">
      <div class="rv-row"><strong>${t('If the origin claim is rejected','إذا رُفض ادعاء المنشأ')}</strong>${tag(t('Hypothetical','افتراضي'),'wait')}</div>
      <div class="rv-metrics">
        <div><small>${t('Value content','نسبة القيمة')}</small><strong dir="ltr">${rate(trial.before)} → ${rate(trial.after)}</strong></div>
        <div><small>${t('Shortfall','العجز')}</small><strong>${aed(trial.after?.rvc_shortfall_aed)}</strong></div>
        <div><small>${t('Conditional duty difference at risk','فرق الرسوم المشروط المعرّض للخطر')}</small><strong>${aed(trial.previous_conditional_exposure_aed)}</strong></div>
      </div>
      <p>${kind(trial.verdict)} · ${fixed(trial.rule)}</p>
      <p>${basisTitle(trial.comparison_basis)} · ${t('Duty payer','مَن يتحمّل الرسم')} · ${dutyPayer(trial.duty_payer)}</p>
      ${complete(t('Inspect the decision basis','افحص أساس القرار'),h`
        <p dir="auto">${trial.citation}</p>
        <p>${t('Tariff shift','تغيّر البند')} · ${fixed(trial.shift?.ctc_required)} · ${yes(trial.shift?.ctc_passed)}</p>
        <p>${t('Evidence field','حقل الإثبات')} <code dir="ltr">${impact.field}</code></p>
        <p><code dir="ltr">${impact.sha256}</code></p>
        ${trial.remaining.length>0&&format(trial.remaining)}`)}
    </div>`}
  </div>`
}

function prompt(r){
  if(!r.prompt)return ''
  return h`<div class="rv-outbound">
    <div class="rv-row"><strong>${t('Prepared question','السؤال المُعدّ')}</strong>${tag(t('Unsent','غير مرسل'),'quiet')}</div>
    <p>${approved(r)}</p><p>${t(r.prompt.en,r.prompt.ar)}</p>
    ${complete(t('Other language','اللغة الأخرى'),h`<p dir="auto">${t(r.prompt.ar,r.prompt.en)}</p>`)}
  </div>`
}

function requestApproval(r,action='open'){
  const open=action==='open'
  if(open&&!r.grant_active)return h`<p class="rv-alert">${t('This invitation ended. Keep the finding for reference and ask for a new review before reopening.',
         'انتهت الدعوة. احتفظ بالملاحظة للرجوع إليها واطلب مراجعة جديدة قبل إعادة الفتح.')}</p>`
  return h`<form class="rv-form" data-command="${action}" data-id="${r.id}">
      ${prompt(r)}
      ${r.handset_available&&h`<label>${t('How should evidence return?','كيف يُستلم الإثبات؟')}
        <select name="mode">
          <option value="manual">${t('I will provide the response','سأضيف الرد بنفسي')}</option>
          <option value="handset">${t('Open local supplier handset','فتح هاتف المورد المحلي')}</option>
        </select></label>
        <small>${t('The local handset is limited to the named fictional supplier and this question. No message leaves this installation.',
          'يقتصر الهاتف المحلي على المورد الافتراضي المحدد وهذا السؤال. لا تغادر أي رسالة هذا النظام.')}</small>`}
      ${confirm(open?
        (r.suppliers?.length?t('Open a revision and approve this exact question and selected route for the listed supplier lots.',
           'فتح تعديل وإجازة هذا السؤال والمسار المحدد لكميات الموردين المدرجة.'):
          t('Reopen the shipment to answer this check. Keep the earlier signed record.','إعادة فتح الشحنة للإجابة عن هذا الحقل مع حفظ السجل الموقّع السابق.')):
        t('Retire the previous supplier links and approve this route for the listed lots.',
          'إلغاء روابط الموردين السابقة وإجازة هذا المسار للكميات المدرجة.'))}
      ${submit(open?t('Approve and open revision','الموافقة وفتح التعديل'):t('Update response route','تحديث مسار الرد'),'edit')}
    </form>`
}

import {scopeIssues} from './scope.js'
function explainCode(code){
  return local({
    ...scopeIssues,
    unreadable:['Unreadable or unsafe response. No original retained.','تعذّر قراءة الرد أو حفظه بأمان. لم يُحفظ الأصل.'],
    over_limit:['Attachment too large. No original retained.','المرفق أكبر من الحد المسموح. لم يُحفظ الأصل.'],
    withdrawn:['Supplier withdrew access. Verify their latest position independently.','أوقف المورّد التواصل. تحقّق من موقفه الأخير بشكل مستقل.'],
    storage_limit:['Case file storage full. Check with the exporter before sending another source.','امتلأت مساحة ملفات الشحنة. راجع المصدّر قبل إرسال إثبات آخر.'],
    reply_limit:['Response limit reached. A fresh assessment is required.','بلغنا حد الردود. يلزم بدء تقييم جديد.'],
    instructions:['Unexpected instructions','تعليمات غير متوقعة'],denial_or_uncertainty:['Uncertainty or denial','غموض أو نفي'],
    origin_conflict:['Conflicting origin','تعارض المنشأ'],changed_terms:['Commercial terms changed','تغيّرت الشروط التجارية'],
    wrong_material:['Different material','مادة مختلفة'],wrong_case:['Different shipment','شحنة مختلفة'],
    wrong_supplier:['Different supplier','مورد مختلف'],inconsistent_terms:['Inconsistent terms','شروط متعارضة'],
    expired:['Expires before required date','تنتهي الصلاحية قبل التاريخ المطلوب'],invalid_date:['Invalid date','تاريخ غير صالح'],
    cover_differs:['Cover note conflicts with PDF','الملاحظة المرفقة تتعارض مع الملف'],
    quantity_conflict:['Conflicting quantity','تعارض في الكمية'],quantity_unit:['Different unit','وحدة مختلفة'],
    quantity:['Wrong quantity for this lot','كمية لا تطابق هذه الدفعة'],
    partial_unknown:['Unclear partial lot','دفعة جزئية غير واضحة'],moq_conflict:['Order minimum conflicts','تعارض الحد الأدنى للطلب'],
    reference:['Document reference','مرجع المستند'],reported_page:['Page number','رقم الصفحة'],
    material:['Material ID','رمز المادة'],evidence_page:['Evidence page','صفحة الإثبات'],expiry:['Expiry date','تاريخ الانتهاء'],
    signature_statement:['Signed statement','إفادة موقّعة'],manufacturing_origin:['Country of manufacture','بلد الصنع'],
    declaration:['Declaration','إقرار']
  }[code]) || (code.startsWith('multiple_')?t('Several values for ','قيم متعددة لـ ')+explainCode(code.slice(9)):kind(code))
}

function receipts(c,r){
  const data=r.selection
  return h`<div class="rv-timeline">
    ${r.records.map(x=>{
      const latest=data.latest[x.supplier_id]===x.id&&r.retired_ids?.[x.supplier_id]!==x.id
      if(x.source==='unavailable')return h`<div data-review-hold>
        <div class="rv-row"><strong>${supplier(x.supplier_id)} · ${t('Evidence hold','تعليق الإثبات')}</strong>
          ${tag(latest?t('On hold','معلّق'):t('Earlier response','رد سابق'),latest?'stop':'quiet')}</div>
        <p class="rv-muted">${date(x.received_at,true)} · ${fixed(x.line_id)}</p>
        <p class="rv-alert">${x.conflicts.map(explainCode).join(' · ')}</p>
      </div>`
      const stale=latest&&(data.superseded?.includes(x.supplier_id)||data.expired?.includes(x.supplier_id))
      const status=stale?t('Fresh declaration required','يلزم إقرار جديد'):x.status==='review'?t('Ready to inspect','جاهز للفحص'):stage(x.status)
      return h`<div>
        <div class="rv-row"><strong>${supplier(x.supplier_id)} · ${kind(x.source)}</strong>
          ${tag(latest?status:t('Earlier response','رد سابق'),latest?x.status==='review'&&!stale?'':'wait':'quiet')}</div>
        <p class="rv-muted">${date(x.received_at,true)} · ${fixed(x.line_id)}</p>
        ${x.missing.length>0&&h`<p>${t('Missing','ناقص')} · ${x.missing.map(explainCode).join(' · ')}</p>`}
        ${x.conflicts.length>0&&h`<p class="rv-alert">${x.conflicts.map(explainCode).join(' · ')}</p>`}
        ${info([
          [t('Declaration','الإقرار'),cite(x.reference,x.page,x.page_basis==='reported')],
          [t('Recorded origin','المنشأ المسجل'),x.country||'—'],
          ...(x.quantity?[[t('Agreed lot','الكمية المتفق عليها'),fixed(x.quantity+' '+x.unit)],
             [t('Reported quantity','الكمية المذكورة'),format(x.stated_quantity)]]:[]),
          [t('Valid through','ساري حتى'),date(x.valid_until)],
          [t('Signature stated','ذُكر توقيع'),format(x.signed_statement)]
        ])}
        <a download href="/api/cases/${c.case_id}/review-source/${r.id}/${x.id}">${ic('download',16)} ${t('Inspect private original','افحص الأصل الخاص')}</a>
        ${x.cover_sha256&&h`<p><a download href="/api/cases/${c.case_id}/review-source/${r.id}/${x.id}?part=cover">
          ${ic('download',16)} ${t('Inspect cover note','افحص الملاحظة المرافقة')}</a></p>`}
        ${complete(t('Source fingerprints','بصمات المصدر'),h`
          <p>${t('Response','الرد')} <code dir="ltr">${x.sha256}</code></p>
          <p>${t('Approved quote','العرض المعتمد')} <code dir="ltr">${x.quote_sha256}</code></p>`)}
      </div>`
    })}
  </div>`
}

function upload(r){
  return h`<form class="rv-form" data-command="upload" data-id="${r.id}">
    <label>${t('Source supplier','المورّد المصدر')}
      <select name="supplier">${r.suppliers.map(s=>h`<option value="${s}">${supplier(s)}</option>`)}</select>
    </label>
    <label>${t('Response or PDF cover note','الرد أو ملاحظة مرافقة لملف PDF')}
      <textarea name="text" dir="auto" rows="4" maxlength="32000"
        placeholder="${t('Paste the response as received.','الصق الرد كما ورد.')}"></textarea>
    </label>
    <label>${t('Searchable PDF up to 1.2 MB','ملف PDF قابل للبحث حتى ١٫٢ ميغابايت')}
      <input type="file" name="pdf" accept="application/pdf,.pdf">
    </label>
    <p class="rv-muted">${t('Sending an unreadable or oversized file will place earlier evidence on hold. Only the reason for the hold is kept.',
      'عند إرسال ملف غير مقروء أو يتجاوز الحد المسموح سيُعلّق الإثبات السابق ولن يُحفظ سوى سبب التعليق.')}</p>
    ${confirm(t('I received this response for the stated lot. Check it privately and hold earlier evidence if needed.',
       'تلقيت الرد للكمية المحددة. افحصه على انفراد وعلّق الإثبات السابق عند الحاجة.'))}
    ${submit(t('Check response','فحص الرد'),'search')}
  </form>`
}

function acceptance(r){
  if(!r.selection.ready)return h`<p class="rv-alert">${t('Each approved lot needs a complete current response. Resolve the missing or conflicting evidence first.',
    'يلزم رد ساري ومكتمل لكل كمية معتمدة. عالج الإثباتات الناقصة أو المتعارضة أولاً.')}</p>`
  return h`<form class="rv-form rv-tinted" data-command="accept" data-id="${r.id}">
    <h3>${t('Confirm the replacement','تأكيد البديل')}</h3>
    <p>${r.records.filter(x=>r.selection.latest[x.supplier_id]===x.id).map(x=>h`
      <span>${supplier(x.supplier_id)} · ${cite(x.reference,x.page,x.page_basis==='reported')} · ${date(x.valid_until)}</span>`)}</p>
    ${r.selection.conflicts&&h`<p class="rv-alert">${t('Earlier evidence was disputed or superseded. Inspect the available originals and resolve the discrepancy before accepting.',
       'هناك إثبات سابق متنازع عليه أو مستبدل. افحص الأصول المتاحة وعالج التعارض قبل القبول.')}</p>
      <label>${t('How did you resolve the conflict?','كيف عالجت التعارض؟')}
        <textarea name="resolution" dir="auto" minlength="12" maxlength="400" rows="3" required></textarea>
      </label>`}
    ${confirm(t('I checked the original declaration, item, quantity, specification and origin for every approved lot.',
      'فحصت أصل الإقرار والمادة والكمية والمواصفات والمنشأ لكل كمية معتمدة.'),'fit')}
    ${confirm(t('Use the latest listed evidence, close the supplier links and rerun the assessment.',
      'استخدام أحدث الإثباتات المدرجة وإغلاق روابط المورّد وإعادة التقييم.'))}
    ${submit(t('Accept evidence and recalculate','قبول الإثبات وإعادة الحساب'),'calc')}
    <small>${t('This records your check only. OriginBridge cannot authenticate a supplier signature.',
      'يُسجّل فحصك فقط. لا يمكن لأوريجن بريدج توثيق توقيع المورد.')}</small>
  </form>`
}

function invoiceGate(c,r,href){
  const basis=c.doc_audit?.invoice_basis
  if(!basis||basis.status==='confirmed'||r.declaration_first||c.correction?.review_request!==r.id||c.has_pack)return ''
  const blocked=basis.status==='blocked'||c.doc_audit.discrepancies?.length>0
  return h`<div class="rv-tinted" data-invoice-hold>
    <h3>${t('Check the invoice for this edition','تحقّق من فاتورة هذا الإصدار')}</h3>
    <p>${blocked?
      t('Check the invoice, credit and delivery term in the shipment documents. Then reconcile the corrected invoice to FOB.',
        'راجع الفاتورة والاعتماد وشرط التسليم في مستندات الشحنة. ثم طابق الفاتورة المصحّحة مع قيمة فوب.'):
      t('A previous reconciliation cannot cover a changed edition. Check the invoice and its adjustments to FOB, then return here. Any later change to the bill or declaration requires another check.',
        'لا تسري مطابقة سابقة على إصدار معدّل. تحقّق من الفاتورة وتعديلات قيمة فوب ثم عُد إلى هنا. يتطلب أي تغيير لاحق في قائمة المواد أو الإقرار فحصاً جديداً.')}</p>
    <div class="actions"><a class="primary" href="${blocked?href('desk'):href('margin')+'#invoice-basis'}">
      ${blocked?t('Check documents','افحص المستندات'):t('Review invoice and FOB','راجع الفاتورة وقيمة فوب')} ${ic('arrow',16)}
    </a></div></div>`
}

function respond(c,r,href,invoiceHeld){
  if(r.item!=='declaration'){
    if(invoiceHeld)return ''
    const field=r.check.source!=null
    return h`<form class="rv-form" data-command="answer" data-id="${r.id}">
      ${r.item==='materials'&&h`<p class="rv-muted">${t('Check the original bill and the evidence for the requested material. The reference and page you enter here will appear on the next origin copy. Keep private notes and prices out.',
        'راجع أصل قائمة المواد وأدلة المادة المطلوبة. سيظهر المرجع والصفحة اللذان تدخلهما في نسخة المنشأ التالية. تجنّب إدخال الملاحظات الخاصة والأسعار.')}</p>`}
      ${field?h`<p>${t('Check the current document and enter any missing field and page in the shipment desk before returning.',
        'افحص المستند الحالي وأدخل أي حقل أو صفحة ناقصة في مكتب الشحنة قبل الرد.')}</p>
        <div class="actions">${external(href('desk'),t('Check documents','افحص المستندات'),'docs')}</div>
        ${info([[kind(r.check.field),format(c.shipment.supporting_docs[r.check.source]?.[r.check.field])]])}`:
        h`<label>${t('Original document reference','مرجع المستند الأصلي')}<input name="ref" dir="auto" minlength="2" maxlength="100" required></label>
        <label>${t('Page','الصفحة')}<input name="page" type="number" min="1" max="9999" required></label>`}
      ${confirm(t('I checked the original for this request and confirm its current reference and page.',
          'فحصت الأصل لهذا الطلب وأؤكد مرجعه وصفحته الحالية.'))}
      ${submit(t('Record answer and recalculate','تسجيل الرد وإعادة الحساب'),'calc')}
    </form>`
  }
  return h`<div>
    ${r.declaration_first&&h`<p class="rv-muted" data-declaration-first>${t(
      'Check the replacement declaration first. Then reconcile the revised invoice to FOB before signing.',
      'تحقّق أولاً من الإقرار البديل. ثمّ طابق الفاتورة المعدّلة مع قيمة فوب قبل التوقيع.')}</p>`}
    <div class="rv-row">
      <h3>${approved(r)}</h3>
      ${btn('refresh',t('Check for replies','تحقق من الردود'),'reload')}
    </div>
    ${r.mode==='handset'&&h`<p class="rv-muted">${t('A local link was prepared. Refresh after the supplier responds. Replace the link if it was lost or expired.',
      'أُعدّ رابط محلي. حدّث الصفحة بعد رد المورّد. استبدل الرابط عند فقده أو انتهاء صلاحيته.')}</p>`}
    ${r.records.length>0&&receipts(c,r)}
    ${r.records.length>0&&!invoiceHeld&&acceptance(r)}
    ${complete(t('Add a response yourself','إضافة رد بنفسك'),upload(r),r.mode==='manual'&&!r.records.length)}
    ${r.mode==='manual'&&!r.handset_available&&prompt(r)}
    ${r.handset_available&&complete(t('Review or replace the response route','مراجعة مسار الرد أو استبداله'),requestApproval(r,'rotate'))}
    ${r.mode==='handset'&&complete(t('Close supplier access','إغلاق وصول المورّد'),h`
      <form class="rv-form" data-command="stop" data-id="${r.id}">
        ${confirm(t('Withdraw all supplier links for this question. The evidence request will stay open.',
           'إلغاء كل روابط الموردين لهذا السؤال. سيبقى طلب الإثبات مفتوحاً.'))}
        ${submit(t('Close access','إغلاق الوصول'),'lock','danger')}
      </form>`)}
  </div>`
}



function materialsApproval(c,r){
  const request=c.materials_request,v=c.verdict,answer=c.correction?.answers?.materials
  if(c.state!=='SCREEN_COMPLETE'||!request?.ready)return h`<p class="rv-alert">${request?.reason||c.next_action}</p>`
  return h`<form class="rv-form" data-command="sign" data-id="${r.id}" autocomplete="off">
    <h3>${t('Review the existing bill','مراجعة قائمة المواد الحالية')} · ${vlabel(c.version)}</h3>
    ${info([
      [t('Origin screen','فحص المنشأ'),kind(v.status)],
      [t('Product rule','قاعدة المنتج'),h`<bdi>${ruleText(v.psr_rule_code)}</bdi>`],
      [t('Duty comparison','أساس مقارنة الرسوم'),basisTitle(v.economics?.comparison_basis)],
      [t('Duty payer','مَن يتحمّل الرسم'),dutyPayer(v.economics?.duty_payer)],
      [t('Potential duty reduction','التخفيض الجمركي المحتمل'),aed(v.economics?.gross_duty_difference_aed)],
      ...(v.economics?.lower_duty_aed!=null?[[t('Lower ordinary duty','الرسم العادي الأدنى'),aed(v.economics.lower_duty_aed)],
        [t('Agreement amount','مبلغ الاتفاقية'),aed(v.economics.preference_aed)]]:[]),
      [t('Document fields','حقول المستندات'),kind(c.doc_audit.overall_status)],
      [t('Planned shipment','الشحنة المخططة'),date(c.ship_by)]
    ])}
    ${complete(t('Materials and evidence hashes','بصمتا المواد والأدلة'),h`
      ${c.shipment.bom_lines.map(m=>h`<p>${fixed(m.line_id)} · <bdi>${m.description}</bdi> · ${fixed(m.origin_country||'—')}
        ${m.declaration_expiry_date&&h` · ${date(m.declaration_expiry_date)}`}</p>`)}
      <p>${t('Bill','قائمة المواد')} <code dir="ltr">${request.bom_sha256}</code></p>
      <p>${t('Evidence','الأدلة')} <code dir="ltr">${request.evidence_sha256}</code></p>`,true)}
    ${answer?h`<p>${t('Returned bill reference','مرجع قائمة المواد المعادة')} · ${cite(answer.reference,answer.page,true)}</p>`:
      h`<label>${t('Private original bill reference','مرجع الأصل الخاص لقائمة المواد')}
        <input name="reference" required dir="auto" minlength="2" maxlength="120"></label>
      <label>${t('Page','الصفحة')}<input name="page" type="number" required min="1" max="9999" step="1"></label>`}
    <label>${t('Approver name','اسم المعتمِد')}<input name="approver" dir="auto" required minlength="2" maxlength="90"></label>
    ${confirm(t('I checked this exact bill, the production records and the original supporting evidence for every input.',
      'راجعت قائمة المواد هذه وسجلات التصنيع وأصول الأدلة الداعمة لكل مادة.'),'checked')}
    ${confirm(t('Sign only this revised simulation record. Sharing needs separate permission. No supplier or purchase is authorised.',
      'توقيع سجل المحاكاة المعدّل فقط. تتطلّب المشاركة إذناً منفصلاً. لا يشمل ذلك تفويضاً لمورّد أو إذناً بالشراء.'))}
    ${submit(t('Sign revised record','توقيع السجل المعدّل'),'shield')}
  </form>`
}

function approval(c,r){
  if(c.review_basis==='current_materials')return materialsApproval(c,r)
  const v=c.verdict,q=c.latest_quote
  return h`<form class="rv-form" data-command="sign" data-id="${r.id}">
    <h3>${t('Recalculated edition','النسخة المعاد حسابها')} · ${vlabel(c.version)}</h3>
    ${info([
      [t('Origin screen','فحص المنشأ'),kind(v.status)],
      [t('Value content / threshold','نسبة القيمة / الحد الأدنى'),h`${rate(v)} / ${fixed(pct(v.best_rvc_required_pct))}`],
      [t('Tariff shift','تغيّر البند'),h`${fixed(v.ctc_required)} · ${yes(v.effective_ctc_passed??v.ctc_passed)}`],
      [t('Document fields','حقول المستندات'),kind(c.doc_audit.overall_status)],
      [t('Current quote','العرض الحالي'),aed(q.quoted_price_aed)],
      [t('Additional exporter cost','تكلفة المصدّر الإضافية'),aed(c.deal.switch_cost_aed)],
      [t('Duty comparison','أساس مقارنة الرسوم'),comparisonBasis(v.evidence?.national)],
      [t('Duty payer','مَن يتحمّل الرسم'),dutyPayer(c.deal.duty_payer)],
      [t('Conditional duty difference','فرق الرسوم المشروط'),aed(c.deal.gross_duty_difference_aed??c.deal.buyer_gross_aed)],
      [t('Declaration through','الإقرار ساري حتى'),date(q.origin_declaration_valid_until)]
    ])}
    ${complete(t('Review quote and source identifiers','راجع معرّفات العرض والمصدر'),h`
      <p>${q.evidence_review?.reference}</p>
      <p><code dir="ltr">${q.sha256}</code></p>
      ${r.records?.length>0&&receipts(c,r)}`)}
    <label>${t('Approver name','اسم المعتمِد')}
      <input name="approver" dir="auto" required minlength="2" maxlength="80" autocomplete="off">
    </label>
    ${c.deal.duty_payer==='buyer'&&h`<label>${t('Assumed buyer contribution (AED)','مساهمة المشتري المفترضة بالدرهم')}
      <input name="transfer" type="number" min="0" max="${c.deal.buyer_gross_aed}" step="0.01" value="0" required>
    </label>`}
    ${confirm(t('I acknowledge the exporter cost and conditional terms. This illustration does not establish buyer consent.',
      'أقرّ بتكلفة المصدّر والشروط المعلّقة. لا تثبت المحاكاة موافقة المشتري.'),'cost')}
    ${confirm(t('Sign only this revised simulation record. A separate permission is required to share it.',
      'توقيع سجل المحاكاة المعدّل فقط. تتطلب المشاركة إذناً منفصلاً.'))}
    ${submit(t('Sign revised record','توقيع السجل المعدّل'),'shield')}
  </form>
  ${r.item==='declaration'&&r.accepted&&reopen(r)}`
}

function reopen(r){
  return h`<form class="rv-form rv-tinted" data-command="revisit" data-id="${r.id}">
    <h3>${t('Has the evidence changed?', 'هل تغيّر الإثبات؟')}</h3>
    <p>${t('Reopen before signing if a supplier corrects or withdraws the declaration. Previous records remain available. No message will be sent.',
      'أعد فتح طلب الإثبات قبل التوقيع إذا صحّح المورّد الإقرار أو سحبه. ستبقى السجلات السابقة متاحة ولن تُرسل أي رسالة.')}</p>
    ${confirm(t('Withdraw my evidence check and require a fresh declaration for each lot.',
      'أسحب اعتمادي للإثبات وأطلب إقراراً جديداً لكل كمية.'))}
    ${submit(t('Reopen evidence','إعادة فتح طلب الإثبات'),'reload')}
  </form>`
}

function correctionActions(c,r,href){
  const gate=invoiceGate(c,r,href)
  if(gate&&r.item==='declaration'&&r.accepted){
    return h`${gate}${receipts(c,r)}${r.withdraw_before_invoice&&reopen(r)}`
  }
  if(r.status==='ready')return gate||approval(c,r)
  if(r.status==='hold')return gate||h`<h3>${stateName(c.state)}</h3><p>${c.next_action}</p>`
  return h`${gate}${respond(c,r,href,!!gate)}`
}

function requestCard(c,r,href){
  return h`<section class="card rv-request" data-request="${r.id}">
    ${portrait(c,r)}
    ${r.renewal_conflicts?.length>0&&h`<aside class="rn-ledger">
      <h3>${t('Earlier supplier evidence','أدلة سابقة من المورد')}</h3>
      <p class="rv-alert">${t('A renewal for this material produced conflicting or incomplete evidence. Check the originals and explain how the new response resolves it.',
        'وردت أدلة متعارضة أو ناقصة عند تجديد هذا الإقرار. راجع الأصول واشرح كيف يعالج الرد الجديد التعارض.')}</p>
      ${r.renewal_conflicts.map(x=>priorDeclaration(x.product,x))}
    </aside>`}
    ${r.status==='requested'?h`<div class="rv-grid">
      <div>${assessment(r)}</div>
      <div>${requestApproval(r)}</div></div>`:
      h`<div class="rv-grid">
        <div>${assessment(r)}
         <div class="actions">${external(href('desk'),t('Shipment desk','مكتب الشحنة'),'docs')}</div>
        </div>
        <div>${correctionActions(c,r,href)}</div>
       </div>`}
  </section>`
}

function priorFindings(rows,c,grants){
  if(!rows.length)return ''
  return h`<section class="card">
    <div class="rv-row"><h2>${t('Previous findings','الملاحظات السابقة')}</h2>${tag(String(rows.length),'quiet')}</div>
    ${rows.map(r=>{
      const releasedTo=grants.find(g=>g.id===r.grant_id)
      const shared=releasedTo?.versions.includes(r.returned_version)
      return complete(h`${vlabel(r.version)} · ${local(r.check.title)} · ${stage(r.status)}`,h`
        <p>${decision(r.decision)} · ${r.audience} · ${date(r.created,true)}</p>
        <blockquote dir="auto">${r.note}</blockquote>
        ${r.returned_version&&h`<p>${vlabel(r.returned_version)} · ${shared?t('Released to this invitation','مشاركة مع هذه الدعوة'):
          t('Not shared with this invitation. Choose access below.','لم تُشارك مع هذه الدعوة. اختر الوصول أدناه.')}</p>`}
        ${r.accepted&&h`<p>${cite(r.accepted.reference,r.accepted.page)} · ${date(r.accepted.checked_at,true)}</p>
          ${r.accepted.conflict_resolution&&h`<p dir="auto">${r.accepted.conflict_resolution}</p>`}`}
        ${r.records?.length>0&&receipts(c,r)}`)
    })}
  </section>`
}

function standard(c,data,href){
  const items=data.requests
  const closed=['satisfied','follow_up','returned','resolved']
  const waiting=items.filter(r=>!closed.includes(r.status))
  const earlier=items.filter(r=>closed.includes(r.status))
  const members=data.grants
  const unresolved=earlier.filter(r=>r.status==='follow_up')
  const invite=invitationPanel(data)
  const pendingShare=earlier.find(r=>r.returned_version&&members.some(g=>g.active&&g.id===r.grant_id&&!g.versions.includes(r.returned_version)))
  return h`<div class="rv">
    <div class="rv-stack">
      ${unresolved.length>0&&h`<div class="rv-alert">
        <strong>${t('Earlier findings still open','ملاحظات سابقة لا تزال معلّقة')} · ${unresolved.length}</strong>
        <p>${t('A separate correction does not settle these findings. Review each response and explicitly share the new edition for follow-up.',
          'لا يعالج تصحيح منفصل هذه الملاحظات. راجع كل رد ثم شارك النسخة الجديدة صراحةً للمتابعة.')}</p>
        <ul>${unresolved.map(r=>h`<li>${vlabel(r.version)} · ${r.audience} · ${local(r.check.title)} · <bdi>${r.note}</bdi></li>`)}</ul>
      </div>`}
      ${waiting.map(row=>requestCard(c,row,href))}
      ${pendingShare&&h`<div class="rv-info-box"><div>
        <strong>${vlabel(pendingShare.returned_version)} · ${t('Signed and ready to share','موقّعة وجاهزة للمشاركة')}</strong>
        <p>${t('This reviewer still needs separate access to the revision. Check the invitation before sharing it.',
         'ما زال المراجع بحاجة إلى إذن منفصل للنسخة المعدّلة. افحص الدعوة قبل مشاركتها.')}</p>
        </div>${btn('locate',t('Review access','مراجعة الوصول'),'lock',pendingShare.grant_id)}</div>`}
      ${!data.editions.length?h`<section class="card rv-empty">
        <div class="rv-crest">${ic('shield',24)}</div>
        <div><h2>${c?t('Complete a signed record first','أكمل سجلاً موقّعاً أولاً'):t('Select a shipment to review','اختر شحنة للمراجعة')}</h2>
          <p>${t('Once the exporter has checked and signed a simulation record, invite a reviewer to inspect specific fields and request evidence.',
            'بعد فحص المصدّر لسجل المحاكاة وتوقيعه يمكنك دعوة مراجع لفحص حقول محددة وطلب إثبات.')}</p>
          <div class="actions"><a class="primary" href="${href(c?'desk':'today')}">${ic('docs',17)} ${c?t('Continue shipment','متابعة الشحنة'):t('My shipments','شحناتي')}</a>
            ${external(href('reader'),t('Read a signed file','افتح ملفاً موقّعاً'),'file')}
          </div>
        </div>
      </section>`:h`
        <div class="rv-grid">
          <div class="rv-stack">
            ${members.length>0?h`<section class="card">
              <div class="rv-row"><h2>${t('Reviewer access','وصول المراجعين')}</h2>
                ${tag(members.filter(g=>g.active).length+' '+t('active','نشط'))}</div>
              ${members.map(g=>grantPanel(g,data.editions,c.review_basis==='current_materials'))}
              ${complete(t('Create another invitation','إنشاء دعوة أخرى'),invitations(data))}
            </section>`:h`<section class="card">${invite}</section>`}
          </div>
          <div class="rv-stack">
            ${signedCopies(c,data,href)}
            ${priorFindings(earlier,c,members)}
            ${priorEvents(data)}
          </div>
        </div>`}
      <section class="card">
        ${complete(t('Who handles certificates and customs?','من يتولى الشهادات والجمارك؟'),
          authorityNotes(data.corridors,c?.shipment.destination_corridor||'UAE-IN'))}
      </section>
      <p class="rv-muted">${t('Private simulation only. OriginBridge has no authority to issue certificates, file declarations or decide preferences.',
        'محاكاة خاصة فقط. لا يملك أوريجن بريدج سلطة إصدار الشهادات أو تقديم البيانات أو البت في المعاملة التفضيلية.')}</p>
    </div>
  </div>`
}

function modal(ctx,heading,body){
  const dialog=document.createElement('dialog')
  dialog.className='rv rv-dialog'
  dialog.setAttribute('aria-labelledby','rv-title')
  dialog.innerHTML=String(h`<div class="rv-row"><h2 id="rv-title">${heading}</h2>
    <button type="button" data-dismiss aria-label="${t('Close','إغلاق')}">${ic('x',18)}</button></div>
    ${body}<div class="actions"><button type="button" data-dismiss>${t('Done','تم')}</button></div>`)
  ctx.el.append(dialog)
  dialog.querySelectorAll('[data-dismiss]').forEach(button=>{button.onclick=()=>dialog.close()})
  ctx.signal?.addEventListener('abort',()=>dialog.close(),{once:true})
  dialog.addEventListener('close',()=>dialog.remove(),{once:true})
  dialog.showModal()
  return dialog
}

function privateLinks(ctx,result){
  const guest=Boolean(result.url)
  const entries=guest?[{url:result.url,name:result.grant.name,expires:result.grant.expires}]:
    result.handsets.map(h=>({url:h.url,name:supplier(h.supplier_id),expires:h.expires_at}))
  const dialog=modal(ctx,guest?t('Private reviewer link','رابط المراجعة الخاص'):t('Local supplier link','رابط المورد المحلي'),h`
    <p>${t('Open or copy the private link now. It will not be shown again. Anyone with the link has the access you approved.',
       'افتح الرابط الخاص أو انسخه الآن. لن يعرض ثانية. يحصل حامله على الوصول الذي أجَزته.')}</p>
    ${entries.map((row,i)=>h`<div class="rv-tinted">
      <h3>${row.name}</h3><p>${t('Expires','ينتهي')} ${recordTime(row.expires)}</p>
      <div class="actions">
        <button type="button" class="primary" data-open="${i}">${ic('external',17)}
          ${guest?t('Open reviewer','افتح المراجعة'):t('Open supplier handset','افتح هاتف المورد')}</button>
        <button type="button" data-clipboard="${i}">${ic('docs',16)} ${t('Copy link','نسخ الرابط')}</button>
      </div></div>`)}
    <p role="status">${t('No external message was sent.','لم تُرسل أي رسالة خارجية.')}</p>`)
  for(const button of dialog.querySelectorAll('[data-open]')){
    button.onclick=()=>{
      const target=new URL(entries[button.dataset.open].url,location.origin)
      if(ctx.lang==='ar')target.searchParams.set('lang','ar')
      window.open(target.href,'_blank','noopener,noreferrer')
    }
  }
  for(const button of dialog.querySelectorAll('[data-clipboard]')){
    button.onclick=async()=>{
      const status=$('[role=status]',dialog)
      const url=new URL(entries[button.dataset.clipboard].url,location.origin)
      if(ctx.lang==='ar')url.searchParams.set('lang','ar')
      try{
        await navigator.clipboard.writeText(url.href)
        status.textContent=t('Copied. Share privately and clear the clipboard afterwards.',
          'نُسخ الرابط. شاركه بشكل خاص ثم امسح الحافظة.')
      }catch{
        status.textContent=t('Clipboard unavailable. Use the open button on this device.',
          'الحافظة غير متاحة. استخدم زر الفتح على هذا الجهاز.')
      }
    }
  }
  dialog.addEventListener('close',()=>{
    entries.length=0
    if(!ctx.signal?.aborted)ctx.refresh()
  },{once:true})
}



async function PDF(file){
  if(!file?.name)return {}
  if(!file.size||file.size>1200000)return {problem:file.size?'over_limit':'unreadable'}
  return new Promise(resolve=>{
    const reader=new FileReader()
    reader.onload=()=>resolve({pdf:reader.result.split(',')[1]})
    reader.onerror=reader.onabort=()=>resolve({problem:'unreadable'})
    reader.readAsDataURL(file)
  })
}

async function payload(form,ctx){
  const action=form.dataset.command,fd=new FormData(form),id=form.dataset.id
  const checked=fd.has('confirmed'),version=Number(fd.get('edition')),r=ctx.data.requests.find(x=>x.id===id)
  if(action==='grant'){
    const key=fd.get('role')
    return {name:fd.get('audience').trim(),role:key,purpose:purpose[key],versions:[version],minutes:Number(fd.get('minutes')),
      challenge:fd.has('challenge'),share_costs:fd.has('costs'),confirmed:checked}
  }
  if(action==='extend')return {version,grant_id:id,share_costs:fd.has('costs'),confirmed:checked}
  if(action==='revoke')return {grant_id:id,confirmed:checked}
  const common={request_id:id,confirmed:checked}
  if(action==='open'||action==='rotate')return {...common,mode:fd.get('mode')||'manual',suppliers:r.suppliers||[]}
  if(action==='upload'){
    const text=fd.get('text'),file=await PDF(fd.get('pdf'))
    if(!text.trim()&&!file.pdf&&!file.problem)throw Error(t('Provide the original reply or a PDF.','أضف الرد الأصلي أو ملف PDF.'))
    form.dataset.event ||= crypto.randomUUID()
    // Keep within the operation envelope even with long non-ASCII captions.
    const report=file.problem||new TextEncoder().encode(JSON.stringify({text,...file})).length>1699000
    return {...common,supplier_id:fd.get('supplier'),event_id:form.dataset.event,
      ...(report?{problem:file.problem||'over_limit'}:{text,...file})}
  }
  if(action==='revisit')return {...common,ids:r.accepted.accepted_ids,quote_sha256:ctx.case.latest_quote.sha256}
  if(action==='accept')return {...common,ids:r.selection.latest,fit_checked:fd.has('fit'),resolution:fd.get('resolution')||''}
  if(action==='answer')return {...common,sources:fd.has('ref')?[{item:r.item,reference:fd.get('ref'),page:Number(fd.get('page'))}]:[]}
  if(action==='sign'&&ctx.case.review_basis==='current_materials'){
    const {bom_sha256,evidence_sha256}=ctx.case.materials_request,answer=ctx.case.correction?.answers?.materials
    return {...common,bom_sha256,evidence_sha256,checked:fd.has('checked'),approver_name:fd.get('approver'),
      reference:answer?.reference??fd.get('reference'),page:answer?.page??Number(fd.get('page'))}
  }
  if(action==='sign')return {...common,quote_sha256:ctx.case.latest_quote.sha256,acknowledge_cost:fd.has('cost'),
    transfer_aed:Number(fd.get('transfer')),approver_name:fd.get('approver')}
  return common
}

const success=cmd=>local({
  grant:['Private invitation created.','أُنشئت الدعوة الخاصة.'],
  open:['Revision opened. The earlier edition is preserved.','فُتح تعديل وحُفظت النسخة السابقة.'],
  extend:['Additional signed edition released.','شُوركت نسخة موقّعة إضافية.'],
  revoke:['Further access is blocked.','أُوقف الوصول اللاحق.'],
  stop:['Supplier access closed.','أُغلق وصول المورد.'],
  rotate:['Response route updated.','حُدّث مسار الرد.'],
  revisit:['Earlier evidence retired. Obtain fresh declarations before signing.','أُلغي اعتماد الإثبات السابق. احصل على إقرارات جديدة قبل التوقيع.'],
  upload:['Response checked. Inspect the original before accepting.','فُحص الرد. افحص الأصل قبل القبول.'],
  accept:['Evidence recorded and assessment recalculated.','سُجّل الإثبات وأُعيد التقييم.'],
  answer:['Answer recorded and assessment recalculated.','سُجّل الرد وأُعيد التقييم.'],
  sign:['Revised record signed. Share it separately.','وُقّعت النسخة المعدّلة. شاركها بصورة منفصلة.']
}[cmd])

export async function render(ctx){
  const {el,data,case:c,href,act,notice}=ctx
  el.innerHTML=String(standard(c,data,href))
  attachAuthorities(el,data.corridors)
  const invite=$('#rv-invite',el)
  if(invite){
    const field=invite.elements.namedItem('role')
    const update=()=>{$('.rv-rights',invite).innerHTML=String(previewHint(field.value,c.review_basis==='current_materials'))}
    update()
    field.onchange=update
  }
  let busy=false
  async function run(fn,button){
    if(busy)return
    busy=true
    if(button)button.disabled=true
    try{await fn()}catch(e){
      if(!ctx.signal?.aborted)notice(e.message||t('Review the evidence and try again.','افحص الإثبات وحاول مجدداً.'),true)
    }finally{
      busy=false
      if(button)button.disabled=false
    }
  }
  el.addEventListener('input',e=>{
    const form=e.target.closest('[data-command]')
    if(!form)return
    delete form.dataset.event
    const attestations=['confirmed','costs','cost','fit','checked']
    if(!attestations.includes(e.target.name)){
      for(const name of attestations){
        const field=form.elements.namedItem(name)
        if(field)field.checked=false
      }
    }
  })
  el.addEventListener('submit',async e=>{
    e.preventDefault()
    const form=e.target,cmd=form.dataset.command
    if(!cmd||busy)return
    await run(async()=>{
      const input=await payload(form,ctx)
      const result=await act(cmd,input)
      if(ctx.signal?.aborted||result.replayed)return
      if(result.url||result.handsets?.length){
        privateLinks(ctx,result)
        return
      }
      const held=cmd==='sign'&&!result.signed,blocked=cmd==='upload'&&result.record?.source==='unavailable'
      notice(blocked?explainCode(result.record.conflicts[0]):
        held?t('Recheck failed. Review the open issue.','تعذّر اجتياز الفحص. راجع الملاحظة المعلّقة.'):success(cmd),blocked||held)
      await ctx.refresh()
      const target=document.querySelector('[data-section=review] :is(.rv-request,.rv-info-box,.rv-grant)')
      if(target)target.scrollIntoView({block:'nearest'})
    },e.submitter)
  })
  el.addEventListener('click',e=>{
    const button=e.target.closest('[data-review]')
    if(!button||busy)return
    const cmd=button.dataset.review,id=button.dataset.id
    if(cmd==='refresh')return ctx.refresh()
    if(cmd==='locate'){
      const target=$('[data-command=extend][data-id="'+id+'"]',el)
      if(target){$('select',target).focus({preventScroll:true});target.scrollIntoView({block:'center'})}
      return
    }
    if(cmd==='audit')return run(async()=>{
      const result=await act('audit',{})
      if(!result.replayed)save('OriginBridge-review-events-'+c.case_id+'.json',result.events)
    },button)
    if(cmd==='preview')return run(async()=>{
      const values=new FormData(button.closest('form'))
      const audience=id?data.grants.find(g=>g.id===id).role:values.get('role')
      const result=await act('preview',{role:audience,version:Number(values.get('edition'))})
      if(result.replayed||ctx.signal?.aborted)return
      delete result._workspace_revision
      modal(ctx,t('What the reviewer can inspect','ما يستطيع المراجع فحصه'),h`
        <p class="rv-muted">${access(audience)}</p>${released(result)}`)
    },button)
  })
}
