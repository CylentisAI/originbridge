/* The private owner record is separate from buyer pricing and public intake. */
import {controls,formValues,interaction} from './commerceUI.js'

const statuses=t=>({
  blocked:t('Correct the documents first','صحّح المستندات أولًا'),
  needed:t('Confirmation required','يلزم التأكيد'),
  stale:t('Recheck this edition','راجع هذه النسخة'),
  confirmed:t('Exporter confirmed','أكّد المصدّر')
})

export function invoiceRegion(ctx,root,data,copyInvoice){
  const doc=data.invoice_basis
  if(!doc)return
  const {esc:e,t}=ctx
  const {money:m,check,field}=controls(ctx)
  const table=rows=>`<dl class="ob-pairs">${rows.map(([key,value])=>`<div><dt>${key}</dt><dd>${value}</dd></div>`).join('')}</dl>`
  const label=o=>t(...o.label)
  const title=t('Reconcile invoice to FOB','مطابقة الفاتورة مع فوب')
  const page=number=>number?' · '+t('p. ','ص. ')+e(number):''
  const button=(key,name,main=false)=>`<button type="button" class="${main?'primary':'secondary'}" data-invoice="${key}">${e(name)}</button>`
  const charge=doc.add?t('Add costs up to export loading','أضف التكاليف حتى التحميل للتصدير'):
    t('Deduct charges after export loading','اطرح المصاريف بعد التحميل للتصدير')
  const result=calc=>table([
    [charge,m(calc.adjustments_aed)],
    [t('Calculated FOB','قيمة فوب المحسوبة'),m(calc.computed_aed)],
    [t('Declared less calculated FOB','فوب المصرّح بها ناقص المحسوبة'),m(calc.difference_aed,true)]
  ])
  const privateRows=sheet=>`<p><bdi>${e(sheet.export_point)} · ${e(sheet.reference)}</bdi> · ${t('page','صفحة')} ${e(sheet.page)}</p>
    <ul>${sheet.entries.map(row=>`<li>${e(label(doc.entries.find(k=>k.kind===row.kind)))} · ${m(row.amount_aed)}
      <br><small><bdi>${e(row.reference)}</bdi> · ${t('page','صفحة')} ${e(row.page)}</small></li>`).join('')}</ul>`
  const actionText=t('Review the original charges','راجع المصاريف الأصلية')
  const region=document.createElement('section')
  region.className='card'
  region.id='invoice-basis'
  region.tabIndex=-1
  region.innerHTML=`
    <div class="ob-line"><h2>${title}</h2><strong>${e(doc.term)}${page(doc.term_page)} · ${statuses(t)[doc.status]}</strong></div>
    ${!doc.error?`<p><small>${t('AED · One shipment','بالدرهم · شحنة واحدة')}</small></p>
      ${table([
        [t('Invoice','الفاتورة')+' · <bdi>'+e(doc.invoice_id)+'</bdi>'+page(doc.invoice_page),m(doc.invoice_aed)],
        [t('Credit ceiling','سقف الاعتماد')+' · <bdi>'+e(doc.credit_id)+'</bdi>'+page(doc.credit_page),m(doc.credit_aed)],
        [t('Declared FOB','قيمة فوب المصرّح بها'),m(doc.fob_aed)]
      ])}`:''}
    ${doc.help?`<p class="warning">${e(t(...doc.help))}</p>`:''}
    ${doc.worksheet?`<details data-panel="fob-record"><summary>${t('Private evidence','الأدلة الخاصة')} · ${e(doc.checked_on)}</summary>
       ${privateRows(doc.worksheet)}${result(doc.calculation)}
       <small>${t('Receipt','إيصال المطابقة')} · <bdi>${e(doc.receipt_sha256.slice(0,16))}</bdi></small></details>`:''}
    <p class="muted">${t('Use the invoice and actual charges at the export point. Import customs value is a separate figure. The buyer copy excludes these records.',
      'استخدم الفاتورة والمصاريف الفعلية عند نقطة التصدير. القيمة الجمركية عند الاستيراد مبلغ مستقل. لا تتضمن نسخة المشتري هذه السجلات.')}</p>
    ${doc.can_withdraw?`<p class="muted">${t('Saving a different invoice price or delivery term withdraws this check. Reconcile the amended evidence before signing.',
      'حفظ سعر فاتورة أو شرط تسليم مختلف يسحب هذه المطابقة. راجع الأدلة المعدّلة قبل التوقيع.')}</p>`:''}
    <div class="actions">
     ${doc.can_review?button('open',actionText,true):''}
     ${doc.can_withdraw?button('withdraw',t('Withdraw confirmation','سحب التأكيد')):''}
     ${!doc.error&&doc.status!=='blocked'?button('copy',t('Copy invoice into a fixed-price draft','نسخ الفاتورة إلى مسودة بسعر ثابت')):''}
     ${ctx.case?.correction?.review_request?button('review',t('Return to review','العودة إلى المراجعة')):''}
     ${button('desk',t('Open shipment','افتح الشحنة'))}
    </div>
    <dialog aria-labelledby="inv-review-heading" data-invoice-dialog></dialog>`
  root.querySelector('[data-model]').before(region)
  const get=k=>region.querySelector('[data-invoice="'+k+'"]')
  get('desk').onclick=()=>ctx.go('desk')
  if(get('review'))get('review').onclick=()=>ctx.go('review')
  if(get('copy'))get('copy').onclick=()=>copyInvoice(doc)
  const dialog=region.querySelector('dialog')
  const idPage={integer:true,min:1,max:9999,required:true}
  function row(item){
    const kind=item.kind
    const include=item.required?`<strong>${e(label(item))}</strong>`:check('use.'+kind,label(item),false,'data-extra="'+kind+'"')
    return `<div class="ob-inset">${include}
       <div data-charge="${kind}" ${item.required?'':'hidden'}>
        <div class="ob-fields">
         ${field('amount.'+kind,t('Amount · AED','المبلغ بالدرهم'),null,{required:true})}
         ${field('page.'+kind,t('Page','صفحة'),null,idPage)}
        </div>
        ${field('reference.'+kind,t('Charge record','مستند المصروف'),'',{type:'text',limit:120,required:true})}
       </div>
      </div>`
  }
  function open(withdraw){
    if(!root.querySelector('[data-dirty]').hidden){
      ctx.notice(t('Save or discard the edited buyer terms before reviewing the original invoice.',
        'احفظ تعديلات شروط المشتري أو ألغها قبل مراجعة الفاتورة الأصلية.'),true)
      return
    }
    const caption=withdraw?t('Withdraw this reconciliation','سحب هذه المطابقة'):title
    const consent=withdraw?t('I withdraw this exact check. Require fresh reconciliation before signing.',
      'أسحب هذه المطابقة بالتحديد. يلزم التحقق مجددًا قبل التوقيع.'):
      t('I inspected the originals. These charges cover this shipment once, including any documented zero. I confirm this calculation only.',
        'راجعت المستندات الأصلية. هذه المصاريف تخص الشحنة مرة واحدة، بما فيها أي مبلغ صفري موثّق. أؤكد هذه المطابقة فقط.')
    dialog.innerHTML=`
     <div class="ob-line"><h2 id="inv-review-heading">${caption}</h2>${button('close',t('Close','إغلاق'))}</div>
     <p><bdi>${e(doc.term)} · ${e(doc.invoice_id)}</bdi> · ${m(doc.invoice_aed)} · FOB ${m(doc.fob_aed)}</p>
     <div data-error role="alert" tabindex="-1" hidden class="warning"></div>
     <form>
      ${withdraw?privateRows(doc.worksheet):`
       ${field('export_point',t('Named export point','نقطة التصدير المحددة'),'',{type:'text',required:true,limit:120})}
       <div class="ob-fields">
        ${field('reference',t('Original invoice reference','مرجع الفاتورة الأصلية'),'',{type:'text',required:true,limit:120})}
        ${field('page',t('Invoice page','صفحة الفاتورة'),doc.invoice_page,{...idPage,extra:doc.invoice_page?'readonly':''})}
       </div>
       <h3>${charge}</h3>
       <small>${t('Enter a supported amount for each required item, even zero. Select only extra items charged separately. Record each cost once.',
         'أدخل مبلغًا موثّقًا لكل بند مطلوب ولو كان صفرًا. اختر البنود الإضافية المحسوبة منفصلة فقط. سجّل كل تكلفة مرة واحدة.')}</small>
       ${doc.entries.map(row).join('')}
       <div class="actions"><button type="submit" class="primary" data-invoice="preview">${t('Check the amounts','تحقّق من المبالغ')}</button></div>`}
      <div data-calculation tabindex="-1" aria-live="polite"></div>
      <div data-decision ${withdraw?'':'hidden'}>
       <p class="warning">${t('This rechecks the shipment and cancels any earlier buyer-text approval. No order, filing or message is sent.',
        'ستُراجع الشحنة ويُلغى أي اعتماد سابق لنص المشتري. لا يُرسل طلب أو إقرار أو رسالة.')}</p>
       ${check('checked',consent,false)}
       <div class="actions"><button type="button" class="primary" data-invoice="confirm" disabled>
        ${withdraw?t('Withdraw','سحب'):t('Confirm reconciliation','تأكيد المطابقة')}</button></div>
      </div>
     </form>`
    const form=dialog.querySelector('form')
    const output=dialog.querySelector('[data-calculation]')
    const decision=dialog.querySelector('[data-decision]')
    const confirm=get('confirm')
    const consentBox=form.elements.namedItem('checked')
    const run=interaction(ctx,dialog)
    const toggle=box=>{
      const part=dialog.querySelector('[data-charge="'+box.dataset.extra+'"]')
      part.hidden=!box.checked
      for(const field of part.querySelectorAll('input'))field.disabled=!box.checked
    }
    for(const box of dialog.querySelectorAll('[data-extra]')){
      toggle(box)
      box.onchange=()=>toggle(box)
    }
    let preview=null
    get('close').onclick=()=>dialog.close()
    form.oninput=event=>{
      if(event.target===consentBox){confirm.disabled=!consentBox.checked;return}
      preview=null
      decision.hidden=true
      consentBox.checked=false
      confirm.disabled=true
      output.textContent=''
    }
    form.onsubmit=event=>{
      event.preventDefault()
      if(withdraw)return
      const fields=formValues(form)
      if(!fields)return
      const entries=doc.entries.filter(item=>item.required||fields['use.'+item.kind]).map(({kind})=>({
        kind,amount_aed:fields['amount.'+kind],reference:fields['reference.'+kind],page:fields['page.'+kind]
      }))
      const worksheet={export_point:fields.export_point,reference:fields.reference,page:fields.page,entries}
      run(get('preview'),async()=>{
        const reply=await ctx.act('invoice_preview',{token:data.token,worksheet})
        if(reply.replayed||!dialog.open)return
        preview=reply
        output.innerHTML=result(reply.calculation)+(reply.calculation.balanced?
          `<p>${t('Matches the declared FOB. Review each record below.','تطابق قيمة فوب المصرّح بها. راجع السجلات أدناه.')}</p>${privateRows(reply.worksheet)}`:
          `<p class="warning">${t('The amounts do not agree. Check the source records and enter the evidenced charges.',
            'المبالغ غير متطابقة. راجع المستندات وأدخل المصاريف الموثّقة.')}</p>`)
        decision.hidden=!reply.calculation.balanced
        confirm.disabled=true
        consentBox.checked=false
        requestAnimationFrame(()=>{if(dialog.open)output.focus()})
      })
    }
    confirm.onclick=()=>{
      if(!consentBox.checked||!withdraw&&!preview?.calculation.balanced)return
      const args=withdraw?{receipt_sha256:doc.receipt_sha256}:{worksheet:preview.worksheet,preview_sha256:preview.preview_sha256}
      run(confirm,async()=>{
        const reply=await ctx.act(withdraw?'invoice_withdraw':'invoice_confirm',{token:data.token,checked:true,...args})
        if(reply.replayed)return
        dialog.close()
        await ctx.refresh()
        ctx.notice(withdraw?t('Reconciliation withdrawn. The shipment needs a new check.',
          'سُحبت المطابقة. يلزم فحص جديد للشحنة.'):t('Invoice reconciled. Review the remaining shipment checks before signing.',
          'تمّت المطابقة. راجع فحوص الشحنة المتبقية قبل التوقيع.'))
        document.getElementById('invoice-basis')?.focus()
      })
    }
    window.OriginBridgeNumbers?.enhance(form)
    dialog.showModal()
  }
  if(get('open'))get('open').onclick=()=>open(false)
  if(get('withdraw'))get('withdraw').onclick=()=>open(true)
  if(location.hash==='#invoice-basis'&&!doc.preview)requestAnimationFrame(()=>{
    if(region.isConnected){region.focus();region.scrollIntoView({block:'center'})}
  })
}
