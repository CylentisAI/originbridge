// Shared by the offline reading copy and the local-only JSON reader.
// No requests, cookies, storage, dynamic code or remote assets.
'use strict'
;(() => {
  const root = document.querySelector('#review')
  const embedded = JSON.parse(document.querySelector('#evidence').textContent)
  let textReturn = false
  const trustedKey = document.body.dataset.key
  const state = {ar:new URLSearchParams(location.search).get('lang')==='ar', data:null,
    proof:null, note:'', selected:new Set(), error:null, fingerprint:'', application:{}, differences:new Set()}
  const t = (en,ar) => state.ar ? ar : en
  const $ = id => document.getElementById(id)
  class Markup { constructor(value) { this.value=value } }
  const safe = v => v instanceof Markup ? v.value : Array.isArray(v) ? v.map(safe).join('') :
    v == null || v===false ? '' : String(v).replace(/[&<>"']/g, x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
  const h = (p,...args) => new Markup(p.reduce((s,x,i)=>s+safe(args[i-1])+x))
  const format = v => v==null ? '—' : typeof v==='number' ? v.toLocaleString('en-US',{maximumFractionDigits:4}) : v
  const hex = buffer => Array.from(new Uint8Array(buffer),v=>v.toString(16).padStart(2,'0')).join('')
  function bytes(value,length) {
    if(typeof value!=='string'||value.length!==length*2||!/^[0-9a-f]+$/.test(value)) throw Error()
    return Uint8Array.from(value.match(/../g), pair=>parseInt(pair,16))
  }
  async function load(file) {
    state.data=null
    state.selected.clear()
    state.note=''
    state.application={}
    state.differences.clear()
    state.error=null
    try {
      if (!crypto.subtle) throw new DOMException('', 'NotSupportedError')
      const {proof,data} = file
      if (proof.algorithm!=='Ed25519'||typeof data!=='string'||data.length>1800000) throw Error()
      const payload=Uint8Array.from(atob(data),x=>x.charCodeAt(0))
      const key=bytes(proof.public_key_hex,32)
      const publicKey=await crypto.subtle.importKey('raw',key,'Ed25519',false,['verify'])
      if(!await crypto.subtle.verify('Ed25519',publicKey,bytes(proof.signature_hex,64),payload)
         || proof.payload_sha256!==hex(await crypto.subtle.digest('SHA-256',payload))) throw Error()
      const body=JSON.parse(new TextDecoder().decode(payload))
      if(body.format!=='OriginBridge/reviewer/1'||!['chamber','origin'].includes(body.scope)||
         !Number.isInteger(body.version)||body.version<1||body.version>10||
         !Array.isArray(body.checks)||!Array.isArray(body.documents)||!/^OB-[0-9A-F]{24}$/.test(body.case_id)) throw Error()
      state.fingerprint=hex(await crypto.subtle.digest('SHA-256',key))
      state.proof=proof
      state.data=body
      draw()
    } catch(e) {
      state.data=null
      state.error=e.name==='NotSupportedError'?'unsupported':'invalid'
      draw()
    }
  }
  const label = kind => ({
    commercial_invoice:t('Commercial invoice','الفاتورة التجارية'),
    bill_of_lading:t('Bill of lading','بوليصة الشحن'),packing_list:t('Packing list','قائمة التعبئة')
  })[kind] || kind
  const basis = kind => kind==='issued' ? t('Reported issued','صادر حسب الإفادة') : t('Entered fields','حقول مدخلة')
  const status = row => row.answer ? t('Returned for review','رد للمراجعة') : ({
    match:t('Fields agree','متطابق'), reported:t('Check original','راجع الأصل'), needed:t('Unconfirmed','غير مؤكد'),
    conditional:t('If applicable','حسب الحالة')
  })[row.status]
  const doc = id => state.data.documents.find(d=>d.id===id)
  const cite = (ref,page) => h`<bdi>${ref}</bdi>${page ? h` · ${t('p.','ص.')} ${page}` : ''}`
  function header() {
    return h`<header><div class="bar">
      <strong lang="en" dir="ltr"><svg viewBox="0 0 40 40" width="32" height="32" aria-hidden="true">
        <rect width="40" height="40" rx="11" fill="#075e4f"/>
        <path d="M8 29V21a12 12 0 0 1 24 0v8M5 29H35" stroke="white" stroke-width="3" fill="none"/>
        <path d="M14 27V21a6 6 0 0 1 12 0v6" stroke="#a9f0d4" stroke-width="3" fill="none"/>
      </svg>OriginBridge</strong>
      <span>${t('Reviewer copy','نسخة المراجع')}</span>
      <div class="utility">${state.data && h`<button id="print">${t('Print','طباعة')}</button>`}
        <button id="language" lang="${t('ar','en')}">${t('العربية','English')}</button></div>
    </div></header>`
  }
  function picker() {
    return h`<main class="reader">
      <p class="label">${t('Private file reader','قارئ محلي')}</p>
      <h1>${t('Review an evidence copy','مراجعة نسخة الأدلة')}</h1>
      ${state.error && h`<p class="alert" role="alert">${state.error==='unsupported'
        ? t('This browser cannot verify the signature. Open the file in a current browser with Ed25519 support.',
            'لا يمكن لهذا المتصفح التحقق من التوقيع. افتح الملف في متصفح حديث يدعم Ed25519.')
        : t('Could not verify this copy. Ask the exporter for the intact reviewer JSON file.',
            'تعذر التحقق من النسخة. اطلب ملف المراجعة الأصلي بصيغة JSON من المصدّر.')}</p>`}
      <p>${t('Choose the chamber or origin file (.json or .txt) from the exporter. It stays on this device.',
        'اختر ملف المراجعة بصيغة JSON أو TXT من المصدّر. يبقى الملف على هذا الجهاز.')}</p>
      <label for="open">${t('Reviewer JSON','ملف المراجعة JSON')}</label>
      <input id="open" type="file" accept="application/json,.json,.txt,.text,text/plain">
      <p class="hint">${t('Keep the full commercial ZIP and private dossier with the exporter.','تبقى حزمة التكاليف والسجل الخاص مع المصدّر.')}</p>
    </main>`
  }
  function currentMaterials(rows) {
    return h`<section class="change" id="materials">
      <p class="label">${t('Exporter check','فحص المصدّر')}</p>
      <h2>${t('Existing bill of materials','قائمة المواد الحالية')}</h2>
      <p class="hint">${t('The exporter reports checking the original evidence. Check each input independently. This copy contains no supplier change, prices or separate supplier declarations.',
        'أفاد المصدّر بمراجعة الأدلة الأصلية. تحقّق من كل مدخل بشكل مستقل. لا تتضمن هذه النسخة تغيير مورّد أو أسعاراً أو إقرارات منفصلة من المورّدين.')}</p>
      ${rows.map(row=>h`<article class="doc">
        <div class="spread"><b><bdi>${row.line}</bdi> · <bdi>${row.input}</bdi></b>
          <span>${t('Reported origin','المنشأ المُبلّغ عنه')} · <bdi>${row.country||'—'}</bdi></span></div>
        <p>${row.verified?t('Origin check reported','أُفيد بفحص المنشأ'):
          t('No origin confirmation recorded','لم يُسجّل تأكيد المنشأ')}
          · ${t('Reported expiry','انتهاء الصلاحية المُبلّغ عنه')} <bdi dir="ltr">${row.expiry||'—'}</bdi></p>
      </article>`)}
      <p><a href="#check-materials">${t('Review the materials check','راجع فحص المواد')}</a></p>
    </section>`
  }
  function change(c) {
    const offers=c.offers
    const pct=(value) => value==null?'—':(value<c.threshold && Number(value.toFixed(2))>=c.threshold?'<':'')+
      value.toLocaleString('en-US',{maximumFractionDigits:2})+'%'
    return h`<section class="change" id="change">
      <p class="label">${t('Proposed input change','تغيير المدخل المقترح')} · <bdi>${c.line}</bdi></p>
      <h2><bdi>${c.input}</bdi></h2>
      <div class="numbers">
        <div><span>${t('Prior input','المدخل السابق')} · ${c.before || '—'}</span><strong><bdi>${pct(c.old_percent)}</bdi></strong>${c.old_method}</div>
        <div><span>${t('Proposed input','المدخل المقترح')} · ${c.after || '—'}</span><strong><bdi>${pct(c.new_percent)}</bdi></strong>${c.method}</div>
        <div><span>${t('Rule threshold','حد القاعدة')}</span><strong><bdi>${pct(c.threshold)}</bdi></strong>${c.rule}</div>
      </div>
      <p class="hint">${t('Modelled value content of the finished product. Verify the calculation, process and evidence separately.',
        'تقدير محتوى القيمة للمنتج النهائي. تحقق من الحساب والعملية والأدلة بشكل مستقل.')}</p>
      <h3>${t('Which declaration applies?','أي إقرار يُستخدم؟')}</h3>
      <p class="hint">${t('Selected supplier only. Planned shipment','المورّد المختار فقط. الشحنة المخططة')} <bdi>${state.data.ship_by}</bdi></p>
      ${offers.map(o=>h`<article class="offer ${o.status==='selected'?'chosen':''}">
        <div class="spread"><b>${t('Reply','الرد')} ${o.number} · <bdi>${o.valid_to || t('No expiry supplied','لا يوجد تاريخ انتهاء')}</bdi></b>
          <span class="badge ${o.status==='selected'?'match':'needed'}">${({
            selected:t('Selected for review','مختار للمراجعة'),expired:t('Expires before shipment','ينتهي قبل الشحن'),
            missing:t('Declaration missing','الإقرار مفقود'),superseded:t('Superseded','استُبدل')
          })[o.status]}</span></div>
        ${o.same_terms && h`<p>${t('Same price and lead time as the selected reply.','السعر والمهلة مطابقان للرد المختار.')}</p>`}
        ${o.replacement ? h`<p>${t('The exporter checked a replacement for this quote. Inspect each original separately.','راجع المصدّر إقراراً بديلاً لهذا العرض. افحص كل أصل بشكل مستقل.')}</p>
          ${o.replacement.map(r=>h`<details><summary>${cite(r.reference,r.page)} · <bdi>${r.valid_until}</bdi></summary>
          <p>${r.page_basis==='reported'?t('Page reported by supplier','الصفحة بحسب إفادة المورد'):t('Page located in supplied PDF','صفحة محددة في ملف مرفق')}</p>
          <code>SHA-256 · ${r.sha256}</code></details>`)}
          <details><summary>${t('Original quote fingerprint','بصمة العرض الأصلي')}</summary><code>SHA-256 · ${o.sha256}</code></details>`
          : o.citation ? h`<details><summary>${t('Read sample excerpt','عرض مقتطف المحاكاة')} · ${cite('quote-'+o.number+'.pdf',o.citation.page)}</summary>
            <blockquote lang="en" dir="ltr">${o.citation.excerpt}</blockquote>
            <p>${t('Extract from a simulated declaration. The commercial page is withheld.','مقتطف من إقرار محاكاة. الصفحة التجارية محجوبة.')}</p>
            <code>SHA-256 · ${o.sha256}</code></details>`
          : h`<p>${t('Source page unavailable here. Request the original separately.','صفحة المصدر غير متوفرة هنا. اطلب الأصل بشكل منفصل.')}</p>
            <details><summary>${t('Source fingerprint','بصمة المصدر')}</summary><code>SHA-256 · ${o.sha256}</code></details>`}
      </article>`)}
    </section>`
  }
  function field(row) {
    const source=doc(row.source)
    const answer=row.answer
    return h`<div class="field ${answer?'answered':''}" id="check-${row.id}">
      <div class="fieldhead"><span class="badge ${answer?'answered':row.status}">${status(row)}</span>
        ${source && h`<a class="source-link" href="#doc-${source.id}">${cite(source.reference,row.page)}</a>`}
      </div>
      <label class="selection"><input type="checkbox" value="${row.id}" name="issue" ${state.selected.has(row.id) && h`checked`}>
        <span>${t(...row.title)}</span></label>
      <div class="inset">
        ${row.value!=null && h`<p class="reported-value"><bdi>${format(row.value)}</bdi></p>`}
        ${row.expected!=null && h`<p class="hint">${t('Shipment','الشحنة')} · <bdi>${format(row.expected)}</bdi></p>`}
        ${answer && h`<div class="response">
          <p>${t('Previous','السابق')} · <bdi>${answer.before || t('Unconfirmed','غير مؤكد')}</bdi>
          ${answer.previous_ref && cite(answer.previous_ref,answer.previous_page)}</p>
          <b>${t('Exporter now cites','يشير المصدّر الآن إلى')} ${cite(answer.reference,answer.page)}</b>
          <p>${t('Check the cited page independently.','تحقق من الصفحة المشار إليها بشكل مستقل.')}</p>
        </div>`}
        <p>${t(...row.hint)}</p>
      </div>
    </div>`
  }
  function checks() {
    const r=state.data
    const groups=[
      [t('Returned items','البنود المردودة'),r.checks.filter(x=>x.answer)],
      [t('Invoice and transport fields','حقول الفاتورة والنقل'),r.checks.filter(x=>!x.answer&&x.source!=null)],
      [t('Supporting evidence','المستندات الداعمة'),r.checks.filter(x=>!x.answer&&x.source==null)]
    ]
    return h`<section id="checks">
      <p class="label">${t('Field review','مراجعة الحقول')}</p>
      <h2>${t('What needs clarification?','ما الذي يحتاج إلى توضيح؟')}</h2>
      <p class="hint">${t('Select any fields to request together. A match refers only to the entered shipment values.',
        'اختر الحقول المطلوب توضيحها معاً. التطابق يقتصر على بيانات الشحنة المدخلة.')}</p>
      ${groups.map(([title,items])=>items.length>0&&h`<h3>${title} <small>${items.length}</small></h3>${items.map(field)}`)}
    </section>`
  }
  // Optional local cross-check. Never include entered application values in a request or signature.
  const applicationFields=()=>[
    ['issuer',t('Exporter trade name','الاسم التجاري للمصدّر')],
    ['date',t('Application date','تاريخ الطلب')],
    ['origin',t('Origin · ISO 2','المنشأ · حرفان')],
    ['buyer',t('Consignee','المرسل إليه')],
    ['hs',t('HS code','رمز التصنيف')]
  ]
  function compareView() {
    return h`<details class="compare" ${Object.keys(state.application).length>0&&h`open`}>
      <summary>${t('Compare with an application','مقارنة مع طلب')}</summary>
      <p>${t('Enter the application fields for this invoice. These values stay on this device, outside the signed copy and return file.',
        'أدخل حقول الطلب للفاتورة. تبقى القيم على هذا الجهاز ولا تضاف إلى النسخة الموقعة أو طلب التصحيح.')}</p>
      <form id="compare" autocomplete="off">
        <label>${t('Invoice','الفاتورة')}<select name="invoice">
          ${state.data.documents.filter(d=>d.kind==='commercial_invoice').map(d=>
             h`<option value="${d.id}" ${String(d.id)===state.application.invoice&&h`selected`}>${d.reference}</option>`)}
        </select></label>
        ${applicationFields().map(([key,title])=>h`<label>${title}<input dir="auto" name="${key}" value="${state.application[key]||''}"
          ${key==='date'?h`type="date"`:key==='origin'?h`maxlength="2" pattern="[A-Za-z]{2}"`:
            key==='hs'?h`maxlength="20" pattern="[0-9. ]+"`:h`maxlength="180"`}></label>`)}
        <div><button type="submit">${t('Compare fields','مقارنة الحقول')}</button>
          <button id="clear-app" type="button">${t('Clear','مسح')}</button></div>
      </form>
      <div id="comparison" aria-live="polite"></div>
    </details>`
  }
  function compare() {
    const app=state.application
    const results=[]
    state.differences.clear()
    const norm=x=>String(x).trim().replace(/\s+/g,' ').toLowerCase()
    for(const [k,name] of applicationFields()) {
      if(!app[k]?.trim()) continue
      const id='d'+app.invoice+'.'+k
      const row=state.data.checks.find(x=>x.id===id)
      if(!row) continue
      const digits=s=>String(s).replace(/[. ]/g,'')
      const value=row.value
      const ok=k==='date'? value<=app.date : k==='hs'?
         digits(value)===digits(app.hs) : norm(value)===norm(app[k])
      if(!ok&&value) state.differences.add(id)
      results.push(h`<div class="local-result">
        <a href="#check-${id}">${name}</a>
        <span class="badge ${ok&&value?'match':'needed'}">${!value?t('Missing on record','ناقص في السجل'):
          ok?k==='date'?t('Issued by application date','صدر بتاريخ الطلب أو قبله'):t('Agrees','متطابق'):
          k==='date'?t('Issued after application','صدر بعد الطلب'):t('Differs','مختلف')}</span>
        <span>${t('Invoice','الفاتورة')} · <bdi>${value || '—'}</bdi></span>
        <span>${t('Application','الطلب')} · <bdi>${app[k]}</bdi></span>
      </div>`)
    }
    $('comparison').innerHTML=h`<p class="hint">${results.length?
      t('Local comparison only. A request can flag differences without sharing application values.',
        'مقارنة محلية فقط. يمكن الإشارة إلى الاختلافات دون مشاركة بيانات الطلب.'):
      t('Enter at least one application field to compare.','أدخل حقلاً واحداً على الأقل للمقارنة.')}</p>
      ${results}${state.differences.size>0&&h`<button id="differences">${t('Select differences','اختيار الاختلافات')} · ${state.differences.size}</button>`}`.value
    if($('differences')) $('differences').onclick=()=>{
      state.differences.forEach(id=>state.selected.add(id))
      refresh()
      $('request').focus()
    }
  }
  function sourceList() {
    const r=state.data
    const links=r.links.filter(([, ,url])=>/^https:\/\/(www\.dubaichambers\.com|dlp\.dubai\.gov\.ae|www\.moet\.gov\.ae|www\.trade\.gov\.ae)\//.test(url))
    return h`<section id="index">
      <p class="label">${t('Evidence index','فهرس الأدلة')}</p>
      <h2>${t('Find the source','تحديد المصدر')}</h2>
      <p class="hint">${t('These are field records. Originals stay with the exporter. Page numbers are supplied by the exporter.',
        'هذه بيانات حقول. يحتفظ المصدّر بالأصول ويقدم أرقام الصفحات.')}</p>
      ${r.documents.map(d=>h`<article class="doc" id="doc-${d.id}" tabindex="-1">
        <div class="spread"><b>${label(d.kind)}</b><span>${basis(d.basis)}</span></div>
        <p>${cite(d.reference,d.page)}${!d.page && h` · ${t('No page supplied','لم تحدد الصفحة')}`}</p>
        <div class="indexlinks">${r.checks.filter(x=>x.source===d.id).map(x=>
          h`<a href="#check-${x.id}">${t(...x.title)}${x.page&&h` · ${t('p.','ص.')} ${x.page}`}</a>`)}</div></article>`)}
      ${r.change && h`<p><a href="#change">${t('Supplier declaration history','سجل إقرارات المورد')}</a></p>`}
      ${r.materials && h`<p><a href="#materials">${t('Existing bill of materials','قائمة المواد الحالية')}</a></p>`}
      ${links.length>0 && h`<h3>${t('Official guidance','إرشادات رسمية')}</h3>
        ${links.map(([en,ar,url])=>h`<p><a href="${url}" rel="noopener noreferrer" target="_blank">${t(en,ar)} ↗</a></p>`)}`}
    </section>`
  }
  function integrity() {
    const matched=trustedKey && trustedKey===state.proof.public_key_hex
    return h`<details class="integrity">
      <summary>${t('Signature and version','التوقيع والإصدار')}</summary>
      <p>${matched ? t('The signature matches the current service key.','يتطابق التوقيع مع مفتاح الخدمة الحالي.') :
        t('Signature checks against the supplied key. Confirm its fingerprint independently.',
          'التوقيع مطابق للمفتاح المرفق. تحقق من بصمته بشكل مستقل.')}</p>
      <p>${t('The signature covers this simulation copy. It cannot authenticate the issuer or the originals.',
        'يشمل التوقيع نسخة المحاكاة فقط ولا يوثق الجهة المصدرة أو الأصول.')}</p>
      <code>${state.data.case_id} / v${state.data.version}</code>
      <code>UTC · ${state.data.created}</code>
      <code>${state.proof.key_mode} · Ed25519<br>Key SHA-256 · ${state.fingerprint}</code>
      <code>Copy SHA-256 · ${state.proof.payload_sha256}</code>
      ${state.data.previous && h`<code>v${state.data.previous.version} · ${state.data.previous.copy_sha256}</code>`}
    </details>`
  }
  function requestPanel() {
    return h`<aside>
      <section id="request" tabindex="-1">
        <p class="label">${t('Return to exporter','إعادة إلى المصدّر')}</p>
        <h2>${t('Request clarification','طلب توضيح')}</h2>
        <p class="hint">${t('Choose fields or sources, then give the saved request to the exporter through an agreed channel.',
          'اختر الحقول أو المصادر ثم سلّم ملف JSON المحفوظ إلى المصدّر عبر قناة متفق عليها.')}</p>
        <div id="selection" aria-live="polite"></div>
        <label for="note">${t('Note for exporter','ملاحظة للمصدّر')} <small>${t('Optional','اختياري')}</small></label>
        <textarea id="note" rows="3" maxlength="500" placeholder="${t('Describe the correction needed…','وضّح التصحيح المطلوب…')}">${state.note}</textarea>
        <button id="download" class="primary">${t('Save request','حفظ الطلب')}</button>
        <div id="status" role="status"></div>
        <details id="text-request" hidden><summary>${t('Request as text','الطلب كنص')}</summary>
          <label for="plain">${t('For an existing channel','للقناة الحالية')}</label>
          <textarea id="plain" readonly rows="8"></textarea>
          <button id="copy">${t('Copy text','نسخ النص')}</button>
        </details>
        <p class="hint">${t('Nothing is sent. This request records no official decision. The exporter needs the current session to import it.',
          'لا يرسل أي شيء ولا يمثل هذا الطلب قراراً رسمياً. يحتاج المصدّر إلى الجلسة الحالية لاستيراد الملف.')}</p>
      </section>
    </aside>`
  }
  function dashboard() {
    const r=state.data, chamber=r.scope==='chamber'
    const missing=r.checks.filter(x=>x.source!=null && x.status==='needed')
    const conflicts=r.checks.filter(x=>x.answer).length
    return h`<main>
      <div class="summary">
        <div class="spread"><span class="label">${t('Simulation','محاكاة')} · ${t('Version','الإصدار')} ${r.version} · <bdi>${r.corridor}</bdi></span>
          <code>${r.case_id}</code></div>
        <h1>${chamber?t('Invoice review','مراجعة الفاتورة'):t('Origin evidence','أدلة المنشأ')}</h1>
        <p>${chamber?t('Dubai Chambers · Non-preferential preparation only. No tariff preference or official submission.',
                        'غرف دبي · إعداد غير تفضيلي فقط. لا يمنح تفضيلاً جمركياً ولا يقدّم طلباً رسمياً.') :
          t('Preferential origin · Broker review only. Eligibility and any certificate remain with the competent authority.',
            'منشأ تفضيلي · للمراجعة فقط. تحديد الأهلية وإصدار الشهادة من اختصاص الجهة المختصة.')}</p>
        <div class="shipment"><bdi>${r.exporter}</bdi><bdi>${r.product}</bdi><bdi>HS ${r.hs}</bdi></div>
      </div>
      <nav><a href="#checks">${t('Review fields','مراجعة الحقول')}</a>
        <a href="#index">${t('Evidence index','فهرس الأدلة')}</a>
        <a href="#request" id="jump">${t('Request','الطلب')}</a>
      </nav>
      ${trustedKey && trustedKey!==state.proof.public_key_hex && h`<p class="alert" role="alert">${t(
        'The signing key differs from the current service key. Confirm the fingerprint before relying on this copy.',
        'مفتاح التوقيع مختلف عن المفتاح الحالي. تحقق من بصمة المفتاح قبل الاعتماد على النسخة.')}</p>`}
      <div class="columns"><div class="body">
        ${conflicts>0 && h`<div class="returned"><b>${t('Exporter response','رد المصدّر')} · ${conflicts}</b>
          <p>${t('Compare the previous fields and the new references before deciding.','قارن الحقول السابقة بالمراجع الجديدة قبل اتخاذ القرار.')}</p>
          <a href="#checks">${t('See changes','عرض التغييرات')}</a></div>`}
        ${chamber&&missing.length>0&&h`<div class="alert">
          <b>${t('Missing from this record','ناقص في هذا السجل')} · ${missing.length}</b>
          <p>${missing.map(row=>t(...row.title)).join(' · ')}</p>
          <button id="add-missing">${t('Select for clarification','اختيار لطلب توضيح')}</button>
        </div>`}
        ${chamber&&compareView()}
        ${r.change&&change(r.change)}
        ${r.materials&&currentMaterials(r.materials)}
        ${checks()}${sourceList()}${integrity()}
      </div>${requestPanel()}</div>
      <footer>${t('Private simulation · No filing, certification or agency endorsement.','محاكاة خاصة · دون تقديم أو إصدار شهادات أو اعتماد رسمي.')}
        ${!embedded&&h`<button id="another">${t('Open another copy','فتح نسخة أخرى')}</button>`}</footer>
    </main>`
  }
  function requestText(){
    const r=state.data, groups=new Map()
    for(const x of r.checks.filter(x=>state.selected.has(x.id))){
      const ref=doc(x.source)?.reference||t('Supporting records','المستندات الداعمة')
      if(!groups.has(ref)) groups.set(ref,[])
      groups.get(ref).push(t(...x.title)+(state.differences.has(x.id)?t(' (application differs)',' (اختلاف مع الطلب)'):''))
    }
    const intro=t('Please check the following against the originals and provide the relevant page numbers.',
      'يرجى التحقق من البنود التالية بمقارنتها بالأصول وتزويدنا بأرقام الصفحات ذات الصلة.')
    return [r.case_id+' · v'+r.version,t('Simulation · Clarification request','محاكاة · طلب توضيح'),intro,
      ...Array.from(groups,([name,fields])=>'• '+name+' — '+fields.join(t(', ','، '))),state.note.trim()].filter(Boolean).join('\n')
  }
  function refresh() {
    const rows=state.data.checks.filter(x=>state.selected.has(x.id))
    $('jump').textContent=t('Request','الطلب')+' ('+rows.length+')'
    $('download').disabled=!rows.length
    $('text-request').hidden=!rows.length
    $('plain').value=requestText()
    $('selection').innerHTML=rows.length?h`<div class="spread"><b>${t('Selected','المحدد')} · ${rows.length}</b>
      <button id="clear">${t('Clear','مسح')}</button></div><ul>${rows.map(x=>h`<li><a href="#check-${x.id}">${t(...x.title)}</a>
        ${x.source!=null&&h` · <bdi>${doc(x.source).reference}</bdi>`}${state.differences.has(x.id)&&h` · ${t('Application differs','الطلب مختلف')}`}</li>`)}</ul>`.value:
      h`<p>${t('No fields selected','لم تحدد حقولاً')}</p>`.value
    $('status').textContent=''
    document.querySelectorAll('input[name=issue]').forEach(box=>{box.checked=state.selected.has(box.value)})
    if($('clear')) $('clear').onclick=()=>{state.selected.clear();refresh();$('request').focus()}
  }
  function save() {
    const r=state.data
    const file={format:'OriginBridge/return/1',scope:r.scope,case_id:r.case_id,version:r.version,
      copy_sha256:state.proof.payload_sha256,items:[...state.selected],note:state.note.trim(),
      differences:[...state.differences].filter(id=>state.selected.has(id))}
    const link=document.createElement('a')
    const url=URL.createObjectURL(new Blob([JSON.stringify(file,null,2)],{type:textReturn?'text/plain':'application/json'}))
    link.href=url
    link.download=r.case_id+'-v'+r.version+'-'+r.scope+'-request.'+(textReturn?'txt':'json')
    document.body.append(link)
    link.click()
    link.remove()
    setTimeout(()=>URL.revokeObjectURL(url),5000)
    $('status').textContent=t('Request prepared. Return the file to the exporter.','تم إعداد الطلب. أعد الملف إلى المصدّر.')
  }
  function draw() {
    document.documentElement.lang=t('en','ar')
    document.documentElement.dir=t('ltr','rtl')
    const r=state.data
    const pageTitle=r?.scope==='chamber'?t('Invoice review','مراجعة الفاتورة'):t('Origin evidence','أدلة المنشأ')
    document.documentElement.style.setProperty('--print-id',r?JSON.stringify(
      ['OriginBridge',pageTitle,r.case_id,'v'+r.version,t('Simulation','محاكاة')].join(' · ')):'none')
    root.innerHTML=h`${header()}${state.data?dashboard():picker()}`.value
    $('language').onclick=()=>{state.ar=!state.ar;draw();$('language').focus()}
    if(!state.data) {
      $('open').onchange=async e=>{
        const file=e.target.files[0]
        if(!file) return
        let copy=null
        if(file.size<=2000000) try { copy=JSON.parse(await file.text()) } catch {}
        textReturn=/\.(txt|text)$/i.test(file.name)
        await load(copy)
      }
      return
    }
    $('print').onclick=()=>window.print()
    if($('compare')) {
      if(state.application.invoice!=null) compare()
      $('compare').onsubmit=e=>{
        e.preventDefault()
        state.application=Object.fromEntries(new FormData(e.target))
        compare()
        refresh()
      }
      $('compare').oninput=e=>{
        state.application=Object.fromEntries(new FormData(e.currentTarget))
        state.differences.clear()
        $('comparison').replaceChildren()
        refresh()
      }
      $('clear-app').onclick=()=>{
        state.application={}
        state.differences.clear()
        for(const el of $('compare').querySelectorAll('input')) el.value=''
        $('comparison').replaceChildren()
        refresh()
      }
    }
    $('note').oninput=e=>{state.note=e.target.value;$('plain').value=requestText();$('status').textContent=''}
    $('copy').onclick=async()=>{
      try{
        await navigator.clipboard.writeText(requestText())
        $('status').textContent=t('Request text copied.','تم نسخ نص الطلب.')
      }catch{
        $('plain').focus()
        $('plain').select()
        $('status').textContent=t('Text selected. Copy it from the box.','تم تحديد النص. انسخه من الحقل.')
      }
    }
    $('download').onclick=save
    if($('another')) $('another').onclick=()=>{state.data=null;draw();$('open').focus()}
    if($('add-missing')) $('add-missing').onclick=()=>{
      state.data.checks.filter(x=>x.source!=null && x.status==='needed').forEach(x=>state.selected.add(x.id))
      refresh()
      $('request').focus()
    }
    document.querySelectorAll('input[name=issue]').forEach(box=>{
      box.onchange=()=>{if(box.checked) state.selected.add(box.value);else state.selected.delete(box.value); refresh()}
    })
    refresh()
  }
  if(embedded) load(embedded)
  else draw()
})()
