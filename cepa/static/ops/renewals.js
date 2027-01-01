// Renewal decisions have no general authority to contact a supplier or change a shipment.
import {h,t,rtl,messageText} from '../ui.js'

const label=state=>({
  prepared:t('Draft only','مسودة فقط'),
  review_route:t('In reviewer correction','قيد تصحيح المراجع'),
  review:t('Check original','افحص الأصل'),conflict:t('Conflicting evidence','أدلة متعارضة'),
  incomplete:t('Missing evidence','أدلة ناقصة'),applied:t('New version saved','تم حفظ إصدار جديد'),
  paused:t('Request paused','الطلب متوقّف'),waiting:t('Awaiting response','بانتظار الرد'),
  withdrawn:t('Supplier opted out','انسحب المورّد'),expired:t('Expiry does not cover this lot','الصلاحية لا تغطي الدفعة')
})[state]||t('Ready to review','جاهز للمراجعة')

import {scopeIssues} from './scope.js'
const issues={
  ...scopeIssues,
  lot_amount:['Quantity and unit for this share','الكمية والوحدة لهذه الحصة'],issuer:['Named supplier','اسم المورّد'],
  quantity:['Different quantity','كمية مختلفة'],quantity_unit:['Different unit','وحدة مختلفة'],
  quantity_conflict:['Quantity conflict','تعارض في الكمية'],
  expired:['Date too early','التاريخ مبكر'],invalid_date:['Invalid date','تاريخ غير صالح'],
  changed_terms:['Commercial terms changed','تغيّرت الشروط التجارية'],denial_or_uncertainty:['Unclear or denied','غير مؤكد أو منفي'],
  wrong_material:['Different material','مادة أخرى'],wrong_supplier:['Different supplier','مورّد آخر'],
  wrong_case:['Another shipment','شحنة أخرى'],superseded:['Previously superseded','مستند سبق استبداله'],
  old_reference:['Old reference reused','أُعيد استخدام المرجع القديم'],instructions:['Instructions in the document','تعليمات داخل المستند'],
  origin_conflict:['Origin conflict','تعارض في المنشأ'],material:['Material ID','رمز المادة'],
  signature_statement:['Signature statement','إفادة التوقيع'],manufacturing_origin:['Manufacturing origin','بلد التصنيع'],
  expiry:['Valid until','ساري حتى'],cover_differs:['Cover note conflicts','تعارض النص المرافق'],
  declaration:['Declaration','إقرار'],inconsistent_terms:['Inconsistent terms','شروط متعارضة'],
  reference:['Document reference','مرجع المستند'],evidence_page:['Page containing the evidence','صفحة الدليل'],
  reported_page:['Page number','رقم الصفحة'],storage_limit:['Evidence storage full','امتلأ مخزن الأدلة'],
  reply_limit:['Response limit','بلوغ حد الردود'],unreadable:['Unreadable or unsafe','غير مقروء أو غير آمن'],
  over_limit:['Attachment too large','المرفق كبير جدًا']
}

function reason(code){
  const line=issues[code.replace(/^multiple_/,'')]
  const name=line?t(...line):t('Check supplier terms','راجع شروط المورّد')
  return code.startsWith('multiple_')?t('Multiple values for ','عدة قيم لحقل ')+name:name
}
const button=(action,title,primary=false)=>h`<button type="button" data-renew="${action}" class="${primary?'primary':'pp-action'}">${title}</button>`
const checkbox=(key,text)=>h`<label class="pp-box"><input type="checkbox" required name="${key}">${text}</label>`
function received(raw){
  const time=new Date(raw)
  return !Number.isFinite(time.getTime())?raw:time.toLocaleString(rtl()?'ar-AE-u-nu-latn':'en-GB',{
    timeZone:'Asia/Dubai',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
  })
}
export function entry(product,r,accepted=false){
  const path='/api/cases/ops/renewals/'+encodeURIComponent(product)+'/'+encodeURIComponent(r.id)
  const readable=r.source!=='unavailable',pdf=r.source==='supplier_pdf'
  return h`<div class="rn-record" data-proof="${r.id}">
     <div class="pp-title"><strong>${accepted?t('Accepted by exporter','اعتمده المصدّر'):label(r.status)}</strong>
       <small>${r.via==='handset'?t('Local handset','الهاتف المحلي'):t('Manually supplied','أضافه المصدّر')} · <time datetime="${r.received_at}"><bdi>${received(r.received_at)}</bdi> ${t('Dubai','دبي')}</time></small>
     </div>
     ${r.conflicts.length>0&&h`<p class="warning">${r.conflicts.map(reason).join(' · ')}</p>`}
     ${r.missing.length>0&&h`<p>${t('Check','تحقّق من')} · ${r.missing.map(reason).join(' · ')}</p>`}
     ${readable?h`<p><bdi>${r.reference||'—'}</bdi> · ${pdf?t('PDF page','صفحة الملف'):t('Reported page','الصفحة المذكورة')} ${r.page||'—'}
       · ${t('Valid through','ساري حتى')} <bdi>${r.valid_until||'—'}</bdi></p>
       <div class="actions"><a data-rn-original href="${path}" download>${pdf?t('Download original PDF','تنزيل الملف الأصلي'):t('Download original message','تنزيل النص الأصلي')}</a>
         ${r.cover_sha256&&h`<a href="${path+'?cover=1'}" download>${t('Cover note','النص المرافق')}</a>`}
       </div>
       <details><summary>${t('Check document digests','بصمات المستندات')}</summary>
       <small>SHA-256</small><code dir="ltr">${r.file_hash}</code>
       ${r.cover_sha256&&h`<small>${t('Cover note','النص المرافق')}</small><code dir="ltr">${r.cover_sha256}</code>`}</details>`:
       h`<p>${t('Held. No readable original was retained.','معلّق. لم يُحفَظ مستند أصلي قابل للقراءة.')}</p>`}
    </div>`
}
function records(product,rows,accepted=false){
  return rows.length?h`${entry(product,rows[0],accepted)}
     ${rows.length>1&&h`<details><summary>${t('Earlier replies','الردود السابقة')} · ${rows.length-1}</summary>
       ${rows.slice(1).map(r=>entry(product,r))}</details>`}`:null
}
export function archive(p){
  return p.renewals?.length?h`<details class="rn-archive">
    <summary>${t('Approved renewals','التجديدات المعتمدة')} · ${p.renewals.length}</summary>
    ${p.renewals.map(v=>h`<section class="rn-ledger">
      <h4><bdi dir="ltr">v${v.from} → v${v.version}</bdi> · <bdi>${v.supplier}</bdi> · <bdi>${v.line}</bdi> ${v.lot&&quantity(v.lot)}</h4>
      <p>${t('The exporter confirmed the issuer and production lot. Each linked shipment keeps its own version.',
        'أكّد المصدّر الجهة المُصدِرة ودفعة الإنتاج. تحتفظ كل شحنة بإصدارها الخاص.')}</p>
      ${v.resolution&&h`<p dir="auto">${v.resolution}</p>`}
      ${records(p.id,v.records,true)}</section>`)}
    </details>`:null
}
function checks(r,prefix=''){
  return h`<div class="pp-grid">
       <label>${t('Reference from the original','المرجع كما ورد في الأصل')}
         <input name="${prefix}reference" required maxlength="96" autocomplete="off" dir="ltr"></label>
       <label>${t('Expiry from the original','الانتهاء كما ورد في الأصل')}
         <input name="${prefix}expiry" required type="date" min="${r.through}" dir="ltr"></label>
     </div>
     ${r.needs_resolution&&h`<label>${t('How did you resolve the earlier evidence issues?','كيف عالجت إشكالات الأدلة السابقة؟')}
       <textarea name="${prefix}resolution" required minlength="18" maxlength="420" dir="auto"></textarea></label>`}
     ${checkbox(prefix+'issuer_checked',t('I checked the original, issuer and signature.','تحقّقت من الأصل والجهة المُصدِرة والتوقيع.'))}
     ${checkbox(prefix+'lot_checked',t('I checked the UAE production site, covered goods, dates and exact lot.','تحقّقت من موقع الإنتاج في الإمارات والسلع والتواريخ والدفعة المعنية.'))}
     <p>${t('Valid through','ساري حتى')} · <bdi dir="ltr">${r.records[0].valid_until}</bdi></p>`
}
function quantity(lot){
  const unit=rtl()?({units:'وحدة',sets:'طقم',lots:'دفعة',kg:'كغ',metres:'متر',rolls:'لفات',cartons:'صناديق'})[lot.unit]||lot.unit:lot.unit
  return h`<bdi>${lot.quantity} ${unit}</bdi>`
}
function acceptance(a,r){
  const next=r.parts?[...r.carried.map(z=>z.declaration_until),...r.parts.map(z=>z.records[0].valid_until)].sort()[0]:r.records[0].valid_until
  return h`<details class="rn-checks"><summary>${t('Verify and renew this material','التحقّق من المادة وتجديدها')}</summary>
   <form data-renew-form="${r.parts?'group':'accept'}">
     <p>${t('Read the original. A signature statement alone cannot authenticate the issuer.',
          'اقرأ الأصل. عبارة التوقيع وحدها لا تثبت هوية جهة الإصدار.')}</p>
     ${r.parts?r.parts.map((p,i)=>h`<fieldset><legend><bdi>${p.recipient}</bdi> · ${quantity(p.lot)}</legend>
        ${checks(p,'p'+i+'-')}</fieldset>`):checks(r)}
     <p>${r.parts?t('Earliest expiry across all shares','أقرب تاريخ انتهاء بين جميع الحصص'):t('Expiry','الانتهاء')} · <bdi dir="ltr">${a.due} → ${next}</bdi></p>
     <p class="muted">${t('Existing shipments and signed packs will stay unchanged. Review those separately.',
       'تبقى الشحنات والحزم الموقّعة الحالية دون تغيير. راجع كلًا منها على حدة.')}</p>
     <button class="primary" type="submit">${t('Save product version','حفظ إصدار المنتج')} ${a.version+1}</button>
   </form></details>`
}
function manual(){
  return h`<details class="rn-manual"><summary>${t('Record a reply received separately','تسجيل رد وصل بشكل مستقل')}</summary>
   <form data-renew-form="file">
     <label>${t('Exact original text or PDF cover note','النص الأصلي أو الرسالة المرافقة للملف')}
      <textarea name="text" dir="auto" maxlength="5000"></textarea></label>
     <label>${t('Searchable PDF up to 1 MB','ملف PDF قابل للبحث حتى 1 ميغابايت')}
      <input type="file" name="original" accept="application/pdf,.pdf"></label>
     ${checkbox('confirmed',t('This is the supplier’s reply. A later reply can put the earlier evidence on hold.',
          'هذا ردّ المورّد. قد يعلّق الرد الجديد الأدلة السابقة.'))}
     <button type="submit">${t('Check evidence','فحص الأدلة')}</button>
   </form></details>`
}

function splitOrder(a,r){
  return h`<div class="rn-lots" data-lots="${r.state}">
    ${r.carried.map(lot=>h`<p><bdi>${lot.name}</bdi> · ${quantity(lot)} · ${t('Current declaration retained through','الإقرار الحالي ساري حتى')} <bdi>${lot.declaration_until}</bdi></p>`)}
    ${r.parts.map(p=>h`<details data-rn-part="${p.basis}">
      <summary><bdi>${p.recipient}</bdi> · ${quantity(p.lot)} · ${label(p.state)}</summary>
      <label>${p.request?t('Request','الطلب'):t('Private draft · unsent','مسودة خاصة لم تُرسل')} · <bdi>${p.recipient}</bdi>
        <textarea readonly rows="5">${t(p.prompt.en,p.prompt.ar)}</textarea></label>
      ${p.available&&h`<div class="actions"><button type="button" class="pp-action" data-pp="copy" data-id="${a.id}">${t('Copy this request','نسخ هذا الطلب')}</button></div>`}
      ${panel({...a,recipient:p.recipient,renewal:p})}
    </details>`)}
    ${r.ready&&h`<div class="rn-ledger">${acceptance(a,r)}</div>`}
  </div>`
}
export function panel(a){
  const r=a.renewal
  if(!r)return null
  if(r.parts)return splitOrder(a,r)
  const open=r.request&&!['paused','withdrawn','applied','review_route'].includes(r.state)
  const initial=!open&&!r.records.length
  return h`<div class="rn-ledger" data-renewal="${r.state}">
    <p><strong>${label(r.state)}</strong> · ${messageText(r.explanation[rtl()?1:0])}</p>
    ${records(a.product,r.records,r.state==='applied')}
    ${r.available&&h`${r.state==='review'&&!r.lot&&acceptance(a,r)}
      ${open&&r.route==='manual'&&manual()}
      ${open&&h`<div class="actions">
         ${button('refresh',t('Check replies','تحديث الردود'))}
         ${button('pause',t('Pause request','إيقاف الطلب مؤقتاً'))}
      </div>`}
      ${!open&&r.handset&&h`<p class="muted">${t('Exercise only. The linked supplier can see just this message.','محاكاة فقط. يرى المورّد المرتبط هذه الرسالة وحدها.')}</p>`}
      <div class="actions">
        ${r.handset&&button('handset',open&&r.open_phone?t('Replace handset link','استبدال رابط الهاتف'):t('Approve local handset','اعتماد الهاتف المحلي'),initial)}
        ${(!open||r.route!=='manual')&&button('manual',t('Approve manual handoff','اعتماد التسليم اليدوي'),initial&&!r.handset)}
      </div>`}
    ${!r.available&&open&&button('pause',t('Close renewal link','إغلاق رابط التجديد'))}
  </div>`
}

async function refocus(ctx,a,result){
  await ctx.refresh()
  if(ctx.signal?.aborted&&ctx.el.isConnected)return
  const el=document.querySelector('#section [data-section="products"]')
  if(!el)return
  if(result?.version){
    const history=el.querySelector('.rn-archive')
    if(history){
      history.open=true
      history.querySelector('summary').focus({preventScroll:true})
      history.scrollIntoView({block:'start'})
    }
    ctx.notice(t('New passport version saved. Check the separate shipment before relying on it.',
      'حُفظ إصدار جديد من الجواز. افحص الشحنة بشكل مستقل قبل الاعتماد عليها.'))
    return
  }
  const target=[...el.querySelectorAll('[data-alert]')].find(x=>x.dataset.alert===a.id)
  if(target){
    const card=target.querySelector('[data-draft]')
    const parent=target.closest('details')
    if(parent)parent.open=true
    if(card)card.open=true
    target.focus({preventScroll:true})
    const share=[...target.querySelectorAll('[data-rn-part]')].find(row=>row.dataset.rnPart===a.renewal.basis)
    if(share)share.open=true
    const focus=share?.querySelector('.rn-ledger')||target.querySelector('.rn-ledger')||target
    focus.scrollIntoView({block:'center'})
  }
}
function display(ctx,a,result){
  const modal=ctx.el.querySelector('.pp-proof')
  if(!modal?.isConnected)return
  const text=t('Local supplier handset','هاتف المورّد المحلي')
  modal.setAttribute('aria-label',text)
  modal.innerHTML=String(h`<h2>${text}</h2><p><bdi>${a.recipient}</bdi> · <bdi>${a.line_id}</bdi></p>
    <p>${t('Private exercise link. It appears here once and expires in four real hours or when you close this request. No external message has been sent.',
       'رابط خاص بالمحاكاة يُعرض هنا مرة واحدة وتنتهي صلاحيته بعد أربع ساعات فعلية أو عند إغلاق الطلب. لم يُرسل شيء إلى الخارج.')}</p>
     <div class="actions">
       <a data-rn-launch class="primary" href="${result.handset.url}" target="_blank" rel="noopener noreferrer">${t('Open supplier handset','فتح هاتف المورّد')}</a>
       <button type="button" data-rn-back>${t('Return to replies','العودة إلى الردود')}</button>
     </div>`)
  modal.querySelector('[data-rn-back]').onclick=()=>modal.close()
  modal.addEventListener('close',()=>{
    modal.replaceChildren()
    if(ctx.el.isConnected)refocus(ctx,a)
  },{once:true})
  modal.showModal()
}
function decision(a){return {alert:a.id,basis:a.renewal.basis,confirmed:true}}
function confirmRoute(a,route){
  const r=a.renewal
  return confirm([
    route==='handset'?t('Show this exact request on the fictional handset?','عرض هذا الطلب على الهاتف الافتراضي؟'):
       t('Prepare to record a manual reply? You control any external handoff.','تجهيز مسار تسجيل الردّ اليدوي؟ أي تسليم خارجي يتم بمعرفتك.'),
    a.recipient+' · '+a.line_id,t(r.prompt.en,r.prompt.ar),
    r.open_phone?t('This closes the existing handset link.','سيتم إغلاق رابط الهاتف الحالي.'):null,
    t('No order, price change or external message.','لن يصدر طلب شراء أو تغيير للسعر أو رسالة خارجية.')
  ].filter(Boolean).join('\n\n'))
}
function find(ctx,node){
  const id=node.closest('[data-alert]')?.dataset.alert
  const a=ctx.data.alerts.find(row=>row.id===id)
  const part=node.closest('[data-rn-part]')?.dataset.rnPart
  if(!part)return a
  const r=a?.renewal?.parts?.find(x=>x.basis===part)
  if(r)return {...a,recipient:r.recipient,renewal:r}
}
function canReplace(ctx,node){
  const dirty=[...ctx.el.querySelectorAll('form[data-dirty]')].some(f=>!f.contains(node))
  return !dirty||confirm(t('Discard unsaved edits in other forms?','تجاهل التعديلات غير المحفوظة في النماذج الأخرى؟'))
}
export async function clickRenewal(ctx,b){
  if(!canReplace(ctx,b))return
  const a=find(ctx,b),route=b.dataset.renew
  if(!a?.renewal)return
  const r=a.renewal
  b.disabled=true
  try{
    if(route==='refresh')return await refocus(ctx,a)
    if(route==='pause'){
      await ctx.act('renew_pause',decision(a))
      return await refocus(ctx,a)
    }
    if(!confirmRoute(a,route))return
    const result=await ctx.act('renew_open',{...decision(a),route,supplier:r.recipient,through:r.through})
    if(result.handset)display(ctx,a,result)
    else await refocus(ctx,a)
  }catch(e){ctx.notice(e.message,true)}finally{b.disabled=false}
}

async function encoded(file){
  if(!file?.name)return ''
  if(!file.size||file.size>1048576||!file.name.toLowerCase().endsWith('.pdf'))
    throw new Error(t('Choose a nonempty PDF up to 1 MB.','اختر ملف PDF غير فارغ حتى 1 ميغابايت.'))
  const bytes=new Uint8Array(await file.arrayBuffer())
  let binary=''
  for(let n=0;n<bytes.length;n+=8192)binary+=String.fromCharCode(...bytes.subarray(n,n+8192))
  return btoa(binary)
}
export async function submitRenewal(ctx,form,selected){
  const a=find(ctx,form),action=form.dataset.renewForm
  if(!a?.renewal||!canReplace(ctx,form))return
  const r=a.renewal, f=new FormData(form),save=form.querySelector('[type=submit]')
  save.disabled=true
  try{
    const data=decision(a)
    if(action==='file'){
      Object.assign(data,{text:f.get('text'),pdf:await encoded(f.get('original')),confirmed:f.has('confirmed')})
      if(!data.text.trim()&&!data.pdf)throw new Error(t('Provide the original reply or PDF.','أضف نص الرد الأصلي أو ملف PDF.'))
    }else if(action==='accept'||action==='group'){
      const approval=(part,prefix)=>{
        const proof=part.records[0], fields={
          ...decision({...a,renewal:part}),receipt:proof.id,reference:f.get(prefix+'reference').trim(),
          expiry:f.get(prefix+'expiry'),issuer_checked:f.has(prefix+'issuer_checked'),lot_checked:f.has(prefix+'lot_checked'),
          resolution:f.get(prefix+'resolution')||''}
        if(fields.reference!==proof.reference||fields.expiry!==proof.valid_until)throw new Error(
           part.recipient+' · '+t('The reference or expiry differs. Recheck the original before approval.',
          'المرجع أو تاريخ الانتهاء مختلف. راجع الأصل قبل الاعتماد.'))
        return fields
      }
      if(action==='group')data.parts=r.parts.map((p,i)=>approval(p,'p'+i+'-'))
      else Object.assign(data,approval(r,''))
    }else return
    const result=await ctx.act('renew_'+action,data)
    if(result.product)selected(result.product)
    await refocus(ctx,a,result)
  }catch(e){ctx.notice(e.message,true)}finally{save.disabled=false}
}
