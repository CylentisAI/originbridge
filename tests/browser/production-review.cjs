// A private factory reference must come from the exporter, even if a file contains a plausible one.
const run=require('./journey.cjs')
run('production-review',async({context,assert,audit,view})=>{
  for(const [lang,iso,hs] of [['en','MU','28011000'],['ar','GE','33049900000']]){
    const c=await context(...(lang==='ar'?[390,844]:[1280,900]))
    const p=await c.newPage(),get=key=>p.locator(key).first()
    await p.goto('/whatsapp?lang='+lang)
    await get('#note').waitFor()
    const day=(await view(p,'today')).day
    const plus=n=>new Date(Date.parse(day+'T00:00:00Z')+86400000*n).toISOString().slice(0,10)
    const sample=await p.request.post('/api/cases/markets/UAE-'+iso+'/shipment',{data:{}})
    assert.ok(sample.ok())
    const raw=(await sample.json()).input
    Object.assign(raw,{shipment_id:'TRAIN-'+iso+'-088',product_name:iso==='MU'?'Workshop exercise':'تمرين التصنيع',
      product_hs_code:hs,assessment_date:day,expected_shipment_date:plus(9),expected_import_date:plus(12)})
    Object.assign(raw.bom_lines[0],{description:iso==='MU'?'Workshop material':'مادة مفترضة',hs_code:'271019',cost_aed:42000})
    const probe=await p.request.post('/api/run',{data:{shipment:raw}})
    assert.ok(probe.ok(),await probe.text().then(x=>x.slice(0,130)))
    const pending=(await probe.json()).verdict
    assert.equal(pending.status,'HOLD_EVIDENCE')
    const record=pending.evidence.national.process_check
    assert.ok(record.question)
    raw.process_record={scope_sha256:record.scope_sha256,page:88,finding:'exception_documented',reference:'Imported page'}
    const file={name:'exercise.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(raw))}
    const submit=async(selector,url)=>{
      const [r]=await Promise.all([p.waitForResponse(r=>r.url().endsWith(url)),get(selector).click()])
      assert.equal(r.status(),200,(await r.text()).slice(0,180))
      return r.json()
    }
    const chat=async(message)=>{
      if(!message)await get('#upload').setInputFiles(file)
      else await get('#note').fill(message)
      const x=await submit('button.send',message?'/chat/message':'/chat/attachment')
      await p.waitForFunction(()=>!document.querySelector('button.send')?.disabled)
      await get('[data-turn="'+x.messages.at(-1).id+'"] .bubble').waitFor()
      assert.equal(x.external_enabled,false)
      return x
    }
    const ask=await chat()
    assert.ok(!ask.active&&!ask.gate)
    assert.ok(ask.messages.at(-1)[lang].includes(lang==='ar'?'إنتاج':'PROCESS'))
    await audit(p,iso+'-owner-check')
    const data=await chat(lang==='ar'?'إنتاج آخر ٧ ملف المصنع':'PROCESS OTHER 7 Factory record')
    assert.equal(data.case?.state,'SCREEN_COMPLETE',data.messages.at(-1).en)
    assert.ok(!data.case.has_pack&&!data.gate)
    await audit(p,iso+'-result')
    const key=data.active
    const read=async()=> (await p.request.get('/api/cases/'+key)).json()
    const original=await read()
    assert.equal(original.shipment.process_record.page,7)
    assert.equal(original.verdict.evidence.national.process_check.finding,'not_caused_by_separation')
    assert.ok(!JSON.stringify(original.verdict).includes(original.shipment.process_record.reference))
    await p.goto('/desk?lang='+lang+'&case='+key)
    await get('#decision').waitFor()
    if(!await get('[data-act=import]').isVisible())await get('[data-act=menu]').click()
    await get('[data-act=import]:visible').click()
    await get('#upload input[type=file]').setInputFiles(file)
    const held=await submit('#upload button[type=submit]','/upload-bom')
    await p.waitForFunction(()=>!document.querySelector('dialog[open]'))
    assert.equal(held.verdict.status,'HOLD_EVIDENCE')
    assert.ok(!held.shipment.process_record)
    const field=name=>get('#edit [name=production_'+name+']')
    const change=async(choice,page)=>{
      await p.waitForFunction(()=>!document.body.classList.contains('loading'))
      await get('[data-act=edit]:visible').click()
      await field('finding').selectOption(choice)
      await field('reference').fill(lang==='ar'?'سجل المصنع':'Plant record')
      await field('page').fill(page)
      await audit(p,iso+'-'+choice)
      return submit('#edit button[type=submit]','/run')
    }
    const denied=await change('separation_without_exception','8')
    assert.notEqual(denied.verdict.status,'QUALIFIES')
    assert.equal(denied.verdict.duty_at_stake_per_shipment_aed,null)
    const ok=await change('not_caused_by_separation',lang==='ar'?'٩':'9')
    assert.equal(ok.verdict.status,'QUALIFIES',ok.verdict.headline)
    assert.equal(ok.shipment.process_record.page,9)
    await audit(p,iso+'-checked')
    assert.deepEqual((await read()).shipment,original.shipment)
    await c.close()
  }
})
