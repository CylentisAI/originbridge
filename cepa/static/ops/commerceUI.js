/* Local helpers for private commercial screens. No external assets or inline handlers. */
import {comparisonBasis, importGuidance, shipmentScope} from '../destinations.js'

export function controls(ctx) {
  const {esc:e,t}=ctx
  const number=(v,max=2,min=0)=>v===null||v===undefined||!Number.isFinite(Number(v))?'—':
    new Intl.NumberFormat(t('en-AE','ar-AE'),{maximumFractionDigits:max,minimumFractionDigits:min}).format(Number(v))
  const money=(v,signed=false)=>v==null?'—':'<bdi class="money">'+
    (signed&&v>0?'+':'')+e(number(v,2,Number.isInteger(v)?0:2))+'</bdi>'
  const pct=(v,precision=2)=>v==null?'—':'<bdi class="money">'+e(number(v,precision))+'%</bdi>'
  const select=(name,label,value,values,extra='')=>`<label>${e(label)}<select name="${e(name)}" ${extra}>
    ${values.map(([id,text])=>`<option value="${e(id)}" ${String(id??'')===String(value??'')?'selected':''}>${e(text)}</option>`).join('')}</select></label>`
  const field=(name,label,value,options={})=>{
    const {type='number',required=false,min=0,max=1e13,step='0.01',limit=140,integer=false,hint='',placeholder='',extra=''}=options
    const input=type==='number'?`dir="ltr" inputmode="${integer?'numeric':'decimal'}" step="${integer?'1':step}" min="${min}" max="${max}"`:
      `maxlength="${limit}" dir="${type==='date'?'ltr':'auto'}"`
    return `<label>${e(label)}<input type="${e(type)}" name="${e(name)}" value="${e(value??'')}" ${input}
      ${required?'required':''} placeholder="${e(placeholder)}" ${integer?'data-integer':''} ${extra}>
      ${hint?`<small>${e(hint)}</small>`:''}</label>`
  }
  const check=(name,label,value,extra='')=>`<label class="ob-check"><input type="checkbox" name="${e(name)}" ${value?'checked':''} ${extra}><span>${e(label)}</span></label>`
  const safeLink=(url,label)=>String(url||'').startsWith('https://')?
    `<a href="${e(url)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${e(label)} ↗</a>`:e(label)
  function disclosure(id,title,content,open=false) {
    return `<details data-panel="${e(id)}" ${open?'open':''}><summary>${e(title)}</summary>${content}</details>`
  }
  function dutyBasis(...contexts){
    const unique=new Set()
    for(const status of contexts){
      const note=status?.import_duty
      if(!status?.country||!note)continue
      unique.add(comparisonBasis(status))
      if(note.ordinary_lower)unique.add(t('Ordinary duty is lower','الرسم العادي أقل'))
      if(status.comparison_supported&&note.forecast&&note.comparison_label==='Historical effective rate in Annex 2A'){
        unique.add(t('Historical comparison','مقارنة تاريخية'))
      }
      if(note.alternative_pct!=null)unique.add(t('Check separate DCS eligibility','تحقق من أهلية نظام DCS المنفصل'))
      if(status.surcharge_hold){
        unique.add(t('Check the surcharge exemption. Enter zero to compare basic duty alone.',
          'تحقّق من الإعفاء من الرسم الإضافي. أدخل صفراً لمقارنة الرسم الأساسي وحده.'))
      }else if(status.assumed_surcharge_pct>0){
        const rate=number(status.assumed_surcharge_pct,4)
        unique.add(t('Assumed surcharge of '+rate+'% on basic duty only',
          'رسم إضافي مفترض بنسبة '+rate+'٪ على الرسم الأساسي فقط'))
      }
    }
    return unique.size?`<span class="ob-duty-basis" data-duty-basis>${[...unique].map(e).join(' · ')}</span>`:''
  }
  function sourceLinks(ev){
    const status=ev?.national||{}
    const labels={rule:t('Product rule','قاعدة المنتج'),chapter:t('Origin chapter','فصل المنشأ'),schedule:t('Tariff schedule','جدول التعرفة'),
      notification:t('Implementing notice','إشعار التنفيذ'),surcharge:t('Surcharge','الرسم الإضافي'),staging:t('Staging','مراحل التخفيض')}
    const states=[['exact',t('Exact line','البند المحدد')],['line_verified',t('Line verified','البند مُراجع')],
      ['staging_verified',t('Staging verified','المرحلة مُراجعة')],['rule_verified',t('Rule verified','القاعدة مُراجعة')],
      ['calculation_supported',t('Calculation supported','الاحتساب مدعوم')]]
    return `<p>${e(ev?.source||'')} · <bdi>${e(ev?.as_of||'—')}</bdi></p>
      ${dutyBasis(status)}
      ${status.shipment_scope?`<p><b>${e(shipmentScope(status))}</b> · <bdi>${e(status.display_code||'—')}</bdi></p>`:''}
      ${importGuidance(status).join('')}
      <div class="ob-links">${(ev?.sources||[]).map(row=>safeLink(row.url,['notification','surcharge'].includes(row.kind)&&row.label?row.label:labels[row.kind]||row.label)).join('')}</div>
      ${status.country?`<p>${safeLink(status.source_url,t('National evidence','الأدلة الوطنية'))} · <bdi>${e(status.version||'—')}</bdi></p>
        <dl class="ob-pairs">${states.map(([key,label])=>`<div><dt>${label}</dt><dd>${status[key]===true?t('Yes','نعم'):t('Unconfirmed','غير مؤكّد')}</dd></div>`).join('')}</dl>`:
        `<p class="muted">${t('National review outstanding. The agreement screen remains conditional.','المراجعة الوطنية معلّقة. يبقى فحص الاتفاقية مشروطًا.')}</p>`}`
  }
  return {number,money,pct,select,field,check,safeLink,disclosure,dutyBasis,sourceLinks}
}

export function setNumber(field,value) {
  if(window.OriginBridgeNumbers)window.OriginBridgeNumbers.set(field,value)
  else field.value=value??''
}

export function formValues(form) {
  const numbers=window.OriginBridgeNumbers
  numbers?.enhance(form)
  const values=new Map()
  for(const input of form.elements){
    if(!input.name||input.disabled||input.type==='radio'&&!input.checked) continue
    if(input.type==='checkbox') values.set(input.name,input.checked)
    else if(numbers?.is(input)??(input.type==='number')){
      const raw=numbers?numbers.text(input):input.value
      const amount=numbers?numbers.number(input):input.valueAsNumber
      if(raw===null||raw!==''&&!Number.isFinite(amount)||!input.validity.valid){
        input.reportValidity()
        return null
      }
      values.set(input.name,raw===''?null:amount)
    }
    else if(input.type==='date') values.set(input.name,input.value||null)
    else values.set(input.name,input.value.trim())
  }
  return Object.fromEntries(values)
}

export function interaction(ctx,root) {
  const {t}=ctx
  let pending=false
  return async (target,fn)=>{
    if(pending) return
    pending=true
    const original=target.textContent
    target.disabled=true
    target.textContent=t('Checking…','جاري الفحص…')
    const message=root.querySelector('[data-error]')
    if(message) message.hidden=true
    const form=target.closest('form')
    if(form) form.inert=true
    try {
      await fn()
    } catch(error) {
      if(message){
        message.hidden=false
        message.textContent=error?.message||t('Check the values and try again.','راجع القيم وحاول مجددًا.')
        message.focus()
      }
    } finally {
      pending=false
      if(form) form.inert=false
      if(target.isConnected){
        target.disabled=false
        target.textContent=original
      }
    }
  }
}

export function retainPanels(before,after) {
  // Wide tariff and reconciliation tables need their own keyboard target
  // when a narrow viewport requires horizontal scrolling.
  for(const table of after.querySelectorAll('.scrolltable')){
    const title=table.closest('details')?.querySelector('summary')?.textContent
    const product=table.closest('article')?.querySelector('h3')?.textContent
    table.tabIndex=0
    table.setAttribute('role','region')
    table.setAttribute('aria-label',[title,product].filter(Boolean).join(' · '))
  }
  if(!before)return
  const open=new Set([...before.querySelectorAll('details[open][data-panel]')].map(node=>node.dataset.panel))
  for(const panel of after.querySelectorAll('details[data-panel]')){
    if(open.has(panel.dataset.panel)) panel.open=true
  }
}

export function downloadLocal(text,type,file) {
  const url=URL.createObjectURL(new Blob(['\ufeff',text],{type:type+';charset=utf-8'}))
  const anchor=document.createElement('a')
  anchor.href=url; anchor.download=file
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(()=>URL.revokeObjectURL(url),30000)
}
