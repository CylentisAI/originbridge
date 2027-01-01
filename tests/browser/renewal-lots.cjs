// Build a genuine paired order over the offline API and renew it in the exporter UI.
const {randomUUID}=require('node:crypto')
require('./journey.cjs')('lots',async({context,audit,loaded,wait,assert,view})=>{
  const c=await context(1280,960),p=await c.newPage(),ops='/api/cases/ops/',guest='/api/supplier-handset/'
  const read=async (r,step)=>{
    const s=await r
    assert.equal(s.status(),200,step+' '+s.status())
    return s.json()
  }
  const request=(url,data)=>read(c.request.post(url,{data}),url)
  await request(ops+'session',{action:'demo'})
  const key=(await request('/api/cases',{})).case_id
  const state=tab=>read(c.request.get(ops+'state?tab='+tab+'&case_id='+key),tab)
  const act=async(tab,action,payload={})=>{
    const s=await state(tab),m=s.data.mandate
    return read(c.request.post(ops+'action',{data:{action,tab,event_id:randomUUID(),room:'demo',workspace_revision:s.session.revision,
      case_id:key,revision:s.case.revision,payload:{...(m&&{mandate_id:m.id,terms_hash:m.terms_hash}),...payload}}}),action)
  }
  const ng=(action,payload)=>act('negotiate',action,payload)
  const parties=['AE-SAMPLE-A','AE-SAMPLE-B']
  await act('products','create',{sku:'C50',monitor:true,confirmed:true,components:{'BOM-04':{key:'PET-50ML',label:'50ml PET pump assembly',quantity:1000,unit:'each'}}})
  const initial=await state('negotiate')
  await ng('propose',{terms:{...initial.data.defaults,approved:parties,max_extra_aed:15000,quantity:1000,unit:'units',max_moq:1000,allow_split:true,allow_partial:true}})
  await ng('activate',{confirmed:true})
  for(const [i,supplier_id] of parties.entries()){
    const supplier=await context(385,850),access=await ng('handset',{supplier_id})
    const headers={Authorization:'Bearer '+access.url.split('#')[1]}
    const quote=await supplier.request.post(guest+'compose',{headers,data:{
      quantity:i?400:600,amount:i?49000:73000,days:4,signed:true,expiry:initial.case.ship_by,amended:false,note:''}})
    assert.equal(quote.status(),200)
    await read(supplier.request.post(guest+'media',{headers,multipart:{event_id:randomUUID(),text:'',
       file:{name:'Offer.pdf',mimeType:'application/pdf',buffer:await quote.body()}}}),'receive quote')
    await supplier.close()
  }
  const m=(await state('negotiate')).data.mandate
  await ng('choose',{option_id:m.preferred,choice_token:m.choice_token,confirmed:true})
  const q=(await read(c.request.get('/api/cases/'+key),'read order')).latest_quote
  await ng('attest',{quote_sha256:q.sha256,confirmed:true,fit_checked:true,reference:'Both original declarations checked',
      valid_until:q.origin_declaration_valid_until,references:Object.fromEntries(q.negotiated.lines.map(r=>[r.supplier_id,
      {reference:'Page two for '+r.supplier_id,checked:true,sha256:r.sha256,quantity:r.quantity,expires:r.declaration_until}]))})
  const chat=await read(c.request.get('/api/cases/chat/state'),'read release')
  await request('/api/cases/chat/message',{expected:chat.active||'',mid:randomUUID(),action:chat.gate.action})
  await act('studio','advance',{hours:24,minutes:0,confirm:true})
  const visit=async(lang='en')=>{
    await p.goto('/operations?tab=products&case='+key+'&lang='+lang)
    await wait(p,'products')
    const area=p.locator('[data-draft]').filter({has:p.locator('[data-lots]')}).first()
    await area.locator(':scope > summary').click()
  }
  p.on('dialog',d=>d.accept())
  await visit()
  const first=p.locator('[data-lots]').first()
  const party=i=>first.locator('[data-rn-part]').nth(i)
  const an=async l=>l.evaluate(node=>node.scrollIntoView({block:'center'}))
  const requirePanel=async i=>{
    if(await party(i).getAttribute('open')===null)await party(i).locator(':scope > summary').click()
  }
  assert.equal(await first.locator('[data-rn-part]').count(),2)
  const year=Number((await view(p,'products')).data.alerts.find(a=>a.renewal?.parts).due.slice(0,4))+1
  await an(first)
  await audit(p,'both')
  for(const i of [0,1]){
    await requirePanel(i)
    const part=party(i)
    await part.locator('[data-renew=handset]').click()
    const link=await p.locator('[data-rn-launch]').getAttribute('href')
    const f=await context(382,810),phone=await f.newPage()
    await phone.goto(link)
    await loaded(p,'[data-rn-back]','products')
    const answer=phone.locator('#phone-reply [name=text]')
    await answer.waitFor()
    const text=await phone.locator('.ng-messages').innerText()
    assert.ok(text.includes(i?'400 units':'600 units')&&!text.includes(i?'600 units':'400 units'))
    const reply='Supplier '+(i?'B. 400':'A. 600')+' units. Signed declaration BOM-04. Made in UAE. Reference DOC-132'+i+'. Page 1. Valid until '+year+'-09-2'+i+'.'
    await answer.fill(reply)
    const [r]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith(guest+'reply')),phone.locator('#phone-reply button[type=submit]').click()])
    assert.equal(r.status(),200)
    await f.close()
    await loaded(p,()=>part.locator('[data-renew=refresh]').click(),'products')
    await part.locator('[data-renewal=review]').waitFor()
    if(!i){
      assert.equal(await first.locator('form[data-renew-form=group]').count(),0)
      await an(part.locator('.rn-record'))
      await audit(p,'partial')
    }
  }
  const confirm=first.locator('.rn-checks')
  await confirm.locator('summary').click()
  await an(confirm)
  await audit(p,'checks')
  await p.setViewportSize({width:365,height:860})
  await visit('ar')
  await an(first)
  await audit(p,'both-ar')
  await confirm.locator('summary').click()
  for(const i of [0,1]){
    const field=key=>confirm.locator('[name=p'+i+'-'+key+']')
    await field('reference').fill('DOC-132'+i)
    await field('expiry').fill(year+'-09-2'+i)
    await field('issuer_checked').check()
    await field('lot_checked').check()
    if(i)await audit(p,'checks-ar')
  }
  await loaded(p,()=>confirm.locator('button[type=submit]').click(),'products')
  await p.locator('.rn-archive[open]').waitFor()
  const v=(await state('products')).passports[0]
  assert.equal(v.version,3)
  assert.equal(v.renewals.length,2)
  assert.deepEqual(v.supply.lots.map(r=>r.declaration_ref),['DOC-1320','DOC-1321'])
  await audit(p,'archive-ar')
})
