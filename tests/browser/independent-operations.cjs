// Private loopback integration. Run via python tests/browser/commerce.py operations.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {randomUUID,createHash} = require('node:crypto')
const {chromium,firefox,webkit} = require('playwright')
const axe = require('axe-core')
const baseURL='http://127.0.0.1:8993'
assert.equal(process.env.APP,baseURL)
assert.equal(process.env.CEPA_OFFLINE_ONLY,'1')
assert.equal(process.env.ORIGINBRIDGE_DEMO,'1')
const target=process.env.QA_COMMERCE
const errors=[], summaries=[]
const ops='/api/cases/ops/', msg='/api/cases/chat/'
const must=async r=>{
  assert.ok(r.ok(),'Loopback request returned '+r.status())
  return r.json()
}
const steps=async(browser,engine,lang,width)=>{
 const rtl=lang==='ar', ref=rtl?'LAB-FICT-R2':'LAB-FICT-M1'
 const context=await browser.newContext({baseURL,viewport:{width,height:816},timezoneId:'Asia/Dubai',
   locale:rtl?'ar-AE':'en-GB',reducedMotion:'reduce',serviceWorkers:'block'})
 try{
   const p=await context.newPage()
   p.setDefaultTimeout(8500)
   await context.route('**/*',r=>{
     if(r.request().url().startsWith(baseURL+'/'))return r.continue()
     errors.push('external request blocked')
     return r.abort()
   })
   p.on('pageerror',e=>errors.push(e.name+' '+e.message.slice(0,75)))
   const post=(url,data)=>context.request.post(url,{data}).then(must)
   const get=url=>context.request.get(url).then(must)
   const state=(case_id,tab='products')=>get(ops+'state?tab='+tab+(case_id?'&case_id='+case_id:''))
   const act=async(tab,action,payload={},case_id)=>{
     const s=await state(case_id,tab)
     return post(ops+'action',{tab,action,payload,event_id:randomUUID(),room:s.session.kind,
       case_id:s.case?.case_id||null,revision:s.case?.revision??null,workspace_revision:s.session.revision})
   }
   const verify=async(where,selector)=>{
     assert.equal(await p.locator('html').getAttribute('dir'),rtl?'rtl':'ltr')
     const geometry=await p.evaluate(()=>({viewport:innerWidth,page:document.documentElement.scrollWidth}))
     assert.ok(geometry.page<=geometry.viewport+1,where+' overflow '+geometry.page+'/'+geometry.viewport)
     if(!await p.evaluate(()=>Boolean(window.axe)))await p.evaluate(axe.source)
     const problems=await p.evaluate(async sel=>(await window.axe.run(sel,{
       runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}
     })).violations.map(v=>[v.id,v.nodes.map(n=>n.target[0]).slice(0,3)]),selector)
     if(problems.length)errors.push([engine,where,problems])
     summaries.push({engine,lang,where,geometry,issues:problems.length})
     if(target&&engine==='chromium')await p.screenshot({path:path.join(target,'lot-'+lang+'-'+where+'.png')})
   }
   const send=async question=>{
     await p.locator('#note').fill(question)
     const wait=p.waitForResponse(r=>r.url().endsWith('/chat/message'))
     await p.locator('#compose .send').click()
     assert.ok((await wait).ok())
     await p.locator('#turns a[href*="product="]').last().waitFor()
   }
   await post(ops+'session',{action:'demo'})
   await act('studio','portfolio',{confirm:true})
   const seeded=await state()
   assert.equal(seeded.passports[0].sku,'DF50')
   await p.goto('/whatsapp?lang='+lang+'&case='+seeded.case.case_id)
   await send(rtl?'استخدم جواز DF50 ١٢ يوم':'Open passport DF50')
   const link=p.locator('#turns a[href*="product="]').last()
   const url=await link.getAttribute('href')
   assert.equal(url.includes('&held='),rtl)
   await link.click()
   const form=p.locator('[data-pp-form="'+(rtl?'supplement':'start')+'"]')
   await form.waitFor()
   const field=key=>form.locator('[name="'+key+'"]')
   if(!rtl){
     await field('shipment_id').fill(ref)
     assert.ok(!await form.locator('[data-lot-fields]').isVisible())
     await field('with_facts').check()
   }
   const lot=rtl?(await state()).case.shipment.shipment_id:ref
   const retained=await form.locator('[data-lot-inputs] dd').allTextContents()
   const initial=seeded.passports[0].shipment
   assert.deepEqual(retained.map(v=>Number(v.replace(/[^0-9.]/g,''))),
                    [initial.fob_value_aed,initial.ex_works_value_aed,initial.annual_shipments])
   assert.equal((await form.locator('[data-lot-ref]').first().textContent()).trim(),lot)
   const day=seeded.day
   await field('lot_value').fill(rtl?'٩٧٥١٠٠٫٤٠':'975100.40')
   await field('lot_made').selectOption('yes')
   const files={}
   for(const [k,line,id] of [
     ['valuation',rtl?'القيمة الجمركية = ٩٧٥٬١٠٠٫٤٠ درهم':'Customs value = AED 975,100.40','VAL-382'],
     ['production',rtl?'التصنيع النهائي في الإمارات = نعم':'Final manufacture in UAE = Yes','WRK-201']
   ]){
     await field(k+'_issuer').fill(rtl?'مؤسسة تجريبية':'Fictional organization')
     await field(k+'_reference').fill(id)
     await field(k+'_issued').fill(day)
     const text=(rtl?'الشحنة · ':'Shipment · ')+lot+'\n'+id+'\n'+day+'\n'+line
     await field(k+'_excerpt').fill(text)
     const raw=Buffer.from(text)
     files[k]=createHash('sha256').update(raw).digest('hex')
     await field(k+'_file').setInputFiles({name:k+'.txt',mimeType:'text/plain',buffer:raw})
   }
   await field('facts_checked').check()
   if(!rtl)await field('confirmed').check()
   await field('facts_checked').scrollIntoViewIfNeeded()
   await verify('sources','[data-pp-form="'+(rtl?'supplement':'start')+'"]')
   const wait=p.waitForResponse(r=>r.url().endsWith('/ops/action'))
   await form.locator('[type=submit]').click()
   const receipt=await must(await wait)
   const key=receipt.case_id
   await p.waitForURL(/tab=today/)
   const sets=await state(key), c=sets.case
   assert.equal(c.state,'AWAITING_OUTREACH_APPROVAL')
   assert.equal(c.original_shipment.shipment_id,lot)
   assert.equal(c.shipment.customs_value_aed,975100.40)
   assert.equal(c.target_line_id,'BOM-04')
   assert.equal(c.approved_recipients.length,0)
   const selected=sets.passports.find(p=>p.sku==='DF50')
   assert.equal(selected.digest,seeded.passports[0].digest)
   const original=selected.cases.find(x=>x.case_id===key)
   for(const k of Object.keys(files))assert.equal(original.facts[k].original.sha256,files[k])
   await p.goto('/operations?tab=products&lang='+lang+'&case='+key)
   const download=p.locator('button[data-pp="lot_source"][data-kind="valuation"]').first()
   await download.waitFor({state:'attached'})
   await download.evaluate(b=>{for(let node=b.parentElement;node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true})
   await download.scrollIntoViewIfNeeded()
   await verify('history','.pp-work')
   const pending=p.waitForEvent('download')
   await download.click()
   const item=await pending
   assert.equal(createHash('sha256').update(fs.readFileSync(await item.path())).digest('hex'),files.valuation)
   await item.delete()
   if(rtl)assert.ok(!(await get(msg+'state')).messages.some(m=>m.held_lot))
   if(engine==='chromium'){
     // The individual records are fictional. The browser steps confirm only
     // the public-field preview and matching private shipment, not a release.
     await act('studio','advance',{hours:32*24,confirm:true},key)
     const docs={
       certificate:'Certificate issued: Yes',
       export:'Shipment dispatched: Yes',
       import:'Preference claimed: Yes\nDeclared customs value: AED 733000',
       assessment:'Assessed customs value: AED 733000\nDuty assessed: AED 7500\nPreference granted: Yes',
       payment:'Net duty paid: AED 7500',
       broker:'Identical entry value: AED 733000\nDuty without preference: AED 12800',
       supplier:'Final line cost: AED 125000\nUAE purchases for this line: AED 65000\nDelivery lead days: 9 days\nSupplier documents complete: Yes',
       invoice:'Net invoice amount: AED 700000',
       production:'Total production cost: AED 655000.05',
       freight:'Actual freight: AED 1990.44\nActual insurance: AED 300.56\nSeller transport share: AED 900',
       buyer:'Buyer confirmed price: AED 700000\nOther buyer costs: AED 1200',
       settlement:'Price settled: AED 700000\nOther seller costs: AED 800.77\nSeller duty share: AED 2500',
       baseline:'Alternative selling price: AED 695000\nAlternative seller costs ex duty: AED 650000.33\n'+
                'Alternative buyer extras ex duty: AED 10300\nAlternative customs value: AED 725000\n'+
                'Alternative payable duty: AED 19500\nAlternative seller duty share: AED 500\n'+
                'Alternative line cost: AED 121000\nAlternative UAE purchases for this line: AED 22000'
     }
     for(const [kind,text] of Object.entries(docs)){
       const s=await state(key,'outcomes')
       const reference='FICT-DOC-'+kind
       const blob=Buffer.from('Reference: '+reference+'\nShipment: '+lot+'\n'+text)
       const file={name:kind+'.txt',mimeType:'text/plain',buffer:blob}
       const added=await context.request.post(ops+'outcomes/files',{multipart:{
         kind,file,room:s.session.kind,case_id:key,revision:s.case.revision,workspace_revision:s.session.revision}}).then(must)
       const source=await get(ops+'outcomes/'+key+'/files/'+added.id)
       const entries=Object.fromEntries(Object.entries(source.suggestions).map(([k,v])=>[k,v[0]]))
       await act('outcomes','confirm',{id:added.id,reference,entries,issued:s.day,confirm:true},key)
     }
     const study=(await state(key,'intelligence')).data
     const selected=study.options.find(item=>item.lot===key&&item.with_outcome)
     assert.ok(selected?.linked)
     assert.equal(selected.with_outcome.relief,5300)
     assert.equal(selected.with_outcome.uae_change,43000)
     await p.goto('/operations?tab=intelligence&lang='+lang+'&case='+key)
     const preview=p.locator('[data-share=preview]'), source=preview.locator('[name=source]')
     assert.equal(await source.inputValue(),selected.source)
     assert.ok((await preview.locator('[data-source-detail]').textContent()).includes(lot))
     const other=study.options.find(item=>item.lot!==key&&!item.with_outcome)
     const flags=['confirmed','invitations','procurement','local_gap']
     for(const flag of flags)await preview.locator('[name='+flag+']').check()
     await source.selectOption(other.source)
     for(const flag of flags)assert.ok(!(await preview.locator('[name='+flag+']').isChecked()))
     assert.ok(!(await preview.locator('[data-actuals]').isVisible()))
     await source.selectOption(selected.source)
     await preview.locator('[name=area]').selectOption('south')
     await preview.locator('[name=procurement]').check()
     const receipt=p.waitForResponse(r=>r.url().endsWith('/ops/action'))
     await preview.locator('[type=submit]').click()
     const allowed=await must(await receipt)
     assert.equal(allowed.fields.relief,5300)
     assert.equal(allowed.fields.uae_change,43000)
     assert.equal(allowed.fields.confirmed,false)
     assert.ok(!JSON.stringify(allowed.fields).includes(lot))
     await p.locator('[data-share=consent]').waitFor()
     await verify('study','[data-section=intelligence]')
     await source.selectOption(other.source)
     assert.ok(!(await p.locator('[data-share=consent]').count()))
     // A late preview response for a different shipment must never restore
     // the old selector's permissions after the exporter has switched lots.
     let matched,resume
     const requested=new Promise(resolve=>{matched=resolve})
     const pause=new Promise(resolve=>{resume=resolve})
     await p.route(baseURL+ops+'action',async route=>{
       const result=await route.fetch()
       matched()
       await pause
       await route.fulfill({response:result})
     },{times:1})
     await preview.locator('[type=submit]').click()
     await requested
     try{await source.selectOption(selected.source)}finally{resume()}
     await p.waitForFunction(()=>!document.querySelector('[data-share=preview] [type=submit]').disabled)
     assert.ok(!(await p.locator('[data-share=consent]').count()))
     assert.equal((await state(key,'intelligence')).data.current,null)
   }
   console.log(engine,lang,'source check, eligibility, link and original verified')
 }finally{await context.close()}
}
async function main(){
 for(const [engine,type] of Object.entries({chromium,firefox,webkit})){
   if(process.env.BROWSER&&process.env.BROWSER!==engine)continue
   const browser=await type.launch()
   try{
      await steps(browser,engine,'en',1280)
      await steps(browser,engine,'ar',320)
   }finally{await browser.close()}
 }
 assert.ok(summaries.length)
 assert.deepEqual(errors,[])
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>{
 if(target)fs.writeFileSync(path.join(target,'lot-qa.json'),JSON.stringify({summaries,errors},null,2))
})
