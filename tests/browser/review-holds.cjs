/* Private loopback exercise. One scoped handset, one exporter, disposable synthetic data. */
'use strict'
const {randomUUID}=require('node:crypto')
require('./journey.cjs')('review-holds', async({context,audit,wait,loaded,view,assert})=>{
  const c=await context(1300,930),owner=await c.newPage()
  const post=async(path,data,headers={})=>{
    const r=await c.request.post(path,{data,headers})
    assert.equal(r.status(),200)
    return r.json()
  }
  await post('/api/cases/ops/session',{action:'demo'})
  let shipment=await post('/api/cases',{})
  const key=shipment.case_id,api='/api/cases/'+key+'/'
  for(const scenario of ['supplier_quote','expired_declaration','supplier_quote']){
    if(shipment.state!=='AWAITING_EVIDENCE')shipment=await post(api+'approve-outreach',{
      revision:shipment.revision,supplier_id:shipment.selected_supplier_id})
    shipment=await post(api+'supplier-reply',{revision:shipment.revision,scenario})
  }
  const original=await post(api+'approve-pack',{revision:shipment.revision,
    acknowledge_cost:true,approver_name:'Private operator',quote_sha256:shipment.latest_quote.sha256,transfer_aed:0})
  const state=async()=>(await c.request.get('/api/cases/ops/state?tab=review&case_id='+key)).json()
  const act=async(action,payload)=>{
    const s=await state()
    return post('/api/cases/ops/action',{room:s.session.kind,tab:'review',case_id:key,
      event_id:randomUUID(),revision:s.case.revision,workspace_revision:s.session.revision,action,payload})
  }
  const invitation=await act('grant',{name:'Private adviser',minutes:30,versions:[1],role:'origin',
    purpose:'origin_check',challenge:true,confirmed:true,share_costs:false})
  const challenge=await post('/api/review/determine',{event_id:randomUUID(),version:1,item:'declaration',
    decision:'dispute',copy_sha256:original.reviewer_hashes.origin,note:'Verify the lot and declaration.'},
    {'X-OriginBridge-Review':invitation.url.split('#')[1]})
  const opened=await act('open',{request_id:challenge.request.id,mode:'handset',confirmed:true,
    suppliers:[shipment.selected_supplier_id]})
  const phone=await c.newPage()
  await phone.setViewportSize({width:390,height:840})
  await phone.goto(opened.handsets[0].url).catch(()=>{throw Error('Private supplier page unavailable')})
  const reply=phone.locator('#phone-reply')
  await reply.waitFor()
  assert.equal(new URL(phone.url()).hash,'')
  const endpoint='/api/supplier-handset/'
  const date=(Number(shipment.ship_by.slice(0,4))+1)+'-12-31'
  const statement=ref=>'Signed origin declaration ref DX-'+ref+', line BOM-04, made in UAE, valid until '+date+', page 2.'
  const send=async(method,text)=>{
    if(text)await reply.locator('[name=text]').fill(text)
    const [r]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith(endpoint+method)),
      reply.locator('button[type=submit]').click()])
    assert.equal(r.status(),200)
    await reply.locator('[name=text]:not([readonly])').waitFor()
    return r
  }
  const current=async()=> (await state()).data.requests[0]
  await send('reply',statement(204))
  assert.ok((await current()).selection.ready)
  const oversize={name:'update.pdf',mimeType:'application/pdf',buffer:Buffer.alloc(2*1024*1024+1,32)}
  const input=reply.locator('input[type=file]')
  await reply.locator('[name=text]').fill('Private cover must stay local')
  await input.setInputFiles(oversize)
  await phone.locator('#phone-file [data-phone-issue]').waitFor()
  assert.ok((await current()).selection.ready)
  await phone.locator('#phone-file button').click()
  assert.ok((await current()).selection.ready)
  await input.setInputFiles(oversize)
  const posted=await send('review-issue')
  const sent=posted.request().postDataJSON()
  assert.deepEqual(Object.keys(sent).sort(),['event_id','reason'])
  assert.equal(sent.reason,'over_limit')
  assert.match((await posted.json()).feedback.en,/on hold/)
  assert.equal((await current()).selection.ready,false)
  const desk=async(lang)=>owner.goto('/desk?case='+key+'&lang='+lang)
  const link=owner.locator('.intro a[href*="tab=review"]').first()
  await desk('ar')
  await link.waitFor()
  assert.equal(await owner.locator('#respond').count(),0)
  await audit(owner,'desk-pending-ar')
  await link.click()
  await wait(owner,'review')
  const hold=owner.locator('[data-review-hold]')
  await hold.first().waitFor()
  assert.equal(await hold.locator('a').count(),0)
  assert.equal(await owner.locator('[data-command=accept]').count(),0)
  await owner.setViewportSize({width:375,height:830})
  const order=owner.locator('.rv-request .eyebrow > bdi[dir=ltr]').last()
  assert.match(await order.innerText(),/1.*→.*2/)
  const margin=owner.locator('.rv-request .rv-metrics strong[dir=ltr]').first()
  assert.match(await margin.innerText(),/50.*→.*30/)
  await audit(owner,'held-ar')
  await phone.bringToFront()
  await send('reply',statement(205))
  await phone.close()
  await owner.bringToFront()
  await owner.reload()
  await wait(owner,'review')
  const form=action=>owner.locator('form[data-command='+action+']').first()
  const submit=async action=>{
    const f=form(action)
    await f.locator('[name=confirmed]').check()
    await loaded(owner,()=>f.locator('[type=submit]').click(),'review')
  }
  const reconcile=async()=>{
    const check=form('accept')
    await check.waitFor()
    await check.locator('[name=resolution]').fill('Confirmed fresh issuance directly against the lot reference.')
    await check.locator('[name=fit]').check()
    await submit('accept')
    await form('revisit').waitFor()
  }
  await reconcile()
  const banner=owner.locator('#notice')
  await banner.getByRole('button',{name:'إغلاق التنبيه'}).click()
  await banner.waitFor({state:'hidden'})
  await form('revisit').scrollIntoViewIfNeeded()
  await audit(owner,'reopen-ar')
  await desk('en')
  await link.waitFor()
  assert.match(await link.innerText(),/reopen/i)
  await link.click()
  await wait(owner,'review')
  await submit('revisit')
  await banner.getByRole('button',{name:'Dismiss notification'}).waitFor()
  await owner.keyboard.press('Escape')
  await banner.waitFor({state:'hidden'})
  assert.equal((await current()).selection.ready,false)
  assert.equal(await form('sign').count(),0)
  assert.equal(await form('accept').count(),0)
  await audit(owner,'reopened-en')
  const manual=async(input)=>{
    const upload=form('upload')
    if(!await upload.isVisible())await upload.locator('xpath=ancestor::details[1]/summary').click()
    await input(upload)
    await submit('upload')
  }
  await manual(async f=>{
    await f.locator('[name=text]').fill('Private cover must stay local')
    await f.locator('[name=pdf]').setInputFiles(oversize)
  })
  assert.equal((await current()).records[0].source,'unavailable')
  assert.equal((await current()).records[0].conflicts[0],'over_limit')
  assert.ok(!JSON.stringify((await current()).records).includes('Private cover'))
  await manual(f=>f.locator('[name=text]').fill(statement(206)))
  await reconcile()
  await owner.setViewportSize({width:1280,height:920})
  await audit(owner,'fresh-check')
  await form('sign').locator('[name=approver]').fill('Test operator')
  await form('sign').locator('[name=cost]').check()
  await submit('sign')
  const signed=await view(owner,'review')
  assert.equal(signed.case.version,2)
  assert.equal(signed.case.latest_quote.evidence_review.reference,'DX-206')
  assert.equal(signed.case.history[0].seal,original.seal_hash)
  assert.notEqual(signed.case.seal_hash,original.seal_hash)
  assert.deepEqual(signed.data.grants[0].versions,[1])
  assert.equal(await form('revisit').count(),0)
  for(const seal of [original.seal_hash,signed.case.seal_hash]){
    const receipt=await (await c.request.get('/api/verify-seal/'+key+'?seal='+seal)).json()
    assert.ok(receipt.valid)
    assert.equal(receipt.historical,seal===original.seal_hash)
  }
  await audit(owner,'held-records-returned')
})
