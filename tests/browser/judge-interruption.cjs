// Offline only. The permission, quote, approval and seal gestures below simulate
// separate humans. No exporter cookies, links or sale prices enter guest logs.
'use strict'
const assert=require('node:assert/strict')
const {createHash}=require('node:crypto')
const path=require('node:path')
const playwright=require('playwright')
const base=new URL(process.env.APP||'http://127.0.0.1:8991')
assert.ok(['localhost','127.0.0.1'].includes(base.hostname) && !base.username && !base.password)
const engine=process.env.ENGINE||'chromium'
assert.ok(['chromium','firefox','webkit'].includes(engine))
const digest=b=>createHash('sha256').update(b).digest('hex')
const indic=n=>String(n).replace(/\d/g,d=>'٠١٢٣٤٥٦٧٨٩'[+d])
const A='AE-SAMPLE-A',B='AE-SAMPLE-B'
const note='السعر ما يشمل التوصيل، عليكم أجرة الشحن.'
let phase='launch'
const mark=label=>{phase=label; console.log(engine,label)}
const shot=async(page,name,element=null)=>{
  if(!process.env.SHOTS)return
  // WebKit injects style for screenshot synchronisation, rejected on this
  // guest page. Keep CSP and all behavioural checks. Other engines capture it.
  if(engine==='webkit' && new URL(page.url()).pathname==='/supplier-handset')return
  const prior=phase
  phase='screenshot '+name
  await page.evaluate(()=>document.fonts.ready)
  // No inline screenshot styles in this strict-CSP page. Capture the guest
  // page after the fragment is gone, or a single exporter condition only.
  assert.equal((await (element||page).locator('[data-ng-reveal],.gate-row').count()),0)
  assert.ok(!new URL(page.url()).hash)
  if(element)await element.scrollIntoViewIfNeeded()
  const clip=element?await element.boundingBox():null
  if(clip)assert.ok(clip.x>=0&&clip.y>=0&&clip.height+clip.y<=page.viewportSize().height)
  await page.screenshot({
    ...(clip?{clip}:{}),caret:'initial',path:path.join(process.env.SHOTS,'judge-room-'+engine+'-'+name+'.png')
  })
  phase=prior
}
async function run(browser,withVoice=false){
  const errors=[]
  async function screen(width=1366) {
    const ctx=await browser.newContext({baseURL:base.origin,viewport:{width,height:width>500?900:844},
      reducedMotion:'reduce',timezoneId:'Asia/Dubai',locale:'en-US'})
    ctx.setDefaultTimeout(12500)
    await ctx.route('**/*',r=>{
      const url=new URL(r.request().url())
      if(url.origin===base.origin||['data:','blob:'].includes(url.protocol))return r.continue()
      errors.push('unexpected remote asset')
      return r.abort()
    })
    const page=await ctx.newPage()
    page.on('pageerror',()=>errors.push(phase+' client exception'))
    page.on('response',r=>{if(r.status()>=500)errors.push(phase+' HTTP '+r.status())})
    page.on('console',m=>{if(m.type()==='error')errors.push(phase+' console error '+
      m.text().replace(/(?:https?:\/\/|#|Bearer )\S+/g,'[address]').replace(/[A-Za-z0-9_-]{35,}/g,'[redacted]').slice(0,140))})
    return page
  }
  const owner=await screen()
  const state=async()=> (await owner.request.get('/api/cases/chat/state')).json()
  const ask=async(text=null,attachment=null)=>{
    if(text)await owner.fill('#note',text)
    if(attachment)await owner.setInputFiles('#upload',attachment)
    const [res]=await Promise.all([
      owner.waitForResponse(r=>r.url().endsWith('/chat/'+(attachment?'attachment':'message'))),
      owner.locator(text||attachment?'button.send':'.gate-row [data-do="approve"]').click()])
    assert.equal(res.status(),200)
    const data=await res.json()
    assert.equal(data.workspace,'demo')
    assert.equal(data.external_enabled,false)
    await owner.waitForFunction(()=>!document.querySelector('button.send')?.disabled)
    return data
  }
  const choose=async name=>owner.click('[data-studio="'+name+'"]')
  const panel=id=>owner.locator('[data-peer="'+id+'"]')
  mark('interrupted intake')
  await owner.goto('/operations?tab=studio&lang=en')
  await choose('demo')
  await choose('blank')
  await owner.waitForSelector('#note')
  if(withVoice){
    mark('voice question, Dubai to Mumbai')
    const fixture=process.env.ORIGINBRIDGE_TEST_UTTERANCE
    assert.ok(fixture && path.basename(fixture)==='qa-utterance.wav')
    const bytes=await require('node:fs/promises').readFile(fixture)
    assert.equal(digest(bytes),'3710b15da1937afb59e3ab3e4b9aab68267d8c11661f6dc7e30c6a2619fba3ee')
    owner.setDefaultTimeout(65000)
    const initialVoice=await ask(null,{name:'question.wav',mimeType:'audio/wav',buffer:bytes})
    assert.ok(initialVoice.collecting && /9 calendar days/.test(initialVoice.messages.at(-1).en))
    assert.ok(!initialVoice.gate)
    assert.ok(initialVoice.messages.at(-2).voice)
    assert.match(initialVoice.messages.at(-2).en,/9 days/i)
    await shot(owner,'voice-intake')
    owner.setDefaultTimeout(12500)
  }
  const intake=await ask(withVoice
    ?'We’re shipping skincare from Dubai to Mumbai, worth AED 650,000. The 9 days are firm.'
    :'We’re shipping skincare from Dubai to Mumbai, worth AED 650,000. I need to dispatch within 12 days.')
  assert.ok(intake.collecting&&!intake.gate)
  await owner.reload()
  await ask('Negotiate with suppliers A and B only. Extra spend up to AED 14,600. No orders.')
  const prepared=await ask(null,path.resolve(__dirname,'../../cepa/static/OriginBridge-shipment.xlsx'))
  const key=prepared.active
  assert.equal(prepared.gate.type,'mandate')
  assert.equal(prepared.case.negotiation.max_extra_aed,14600)
  assert.equal(prepared.case.remaining,withVoice?9:12)
  const shipment=await (await owner.request.get('/api/cases/'+key)).json()
  const price=shipment.original_shipment.bom_lines.find(v=>v.line_id===shipment.target_line_id).cost_aed
  const jitter=parseInt(key.slice(-3),16)%399
  const aPrice=price+4100+jitter,bPrice=price+7050+jitter
  const mandate=async()=> (await (await owner.request.get('/api/cases/ops/state?tab=negotiate&case_id='+key)).json()).data.mandate
  const go=async lang=>{
    await owner.goto('/operations?tab=negotiate&case='+key+'&lang='+lang)
    await panel(A).waitFor()
  }
  await owner.reload()
  assert.deepEqual(Object.keys((await mandate()).peers).sort(),[A,B])
  assert.equal((await mandate()).status,'draft')
  const active=await ask()
  assert.equal(active.case.negotiation.status,'active')
  await owner.click('#turns a[href*="tab=negotiate"]')
  mark('isolated fictional supplier phones')
  async function handset(id,width){
    const peer=panel(id)
    await peer.locator('[data-neg=handset]').click()
    const link=await peer.locator('[data-ng-reveal] a').getAttribute('href')
    assert.ok(/^\/supplier-handset#[a-zA-Z0-9_-]{43}$/.test(link))
    const phone=await screen(width)
    phone.on('request',r=>{
      const url=new URL(r.url())
      if(url.pathname.startsWith('/api/cases')||url.href.includes(link.split('#')[1]))errors.push('guest isolation')
    })
    await phone.goto(link)
    const reply=phone.locator('#phone-reply')
    await reply.waitFor()
    assert.ok(!new URL(phone.url()).hash)
    assert.equal((await phone.context().cookies()).length,0)
    const lang=async code=>{
      if(await phone.locator('html').getAttribute('lang')!==code)await phone.click('#phone-language')
      await phone.locator('html[lang="'+code+'"]').waitFor()
    }
    const send=async message=>{
      if(message)await reply.locator('[name=text]').fill(message)
      const [posted]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith(message?'/reply':'/media')),
        reply.locator('[type=submit]').click()])
      assert.equal(posted.status(),200)
      await phone.locator('#phone-file a').waitFor({state:'detached'})
      await phone.waitForFunction(()=>!document.querySelector('#phone-reply [type=submit]')?.disabled)
    }
    async function compose(amount,days,cover='',amend=false){
      const maker=phone.locator('#phone-offer')
      const arabic=await phone.locator('html').getAttribute('lang')==='ar'
      const asText=arabic?indic:String
      await phone.locator('.ng-maker summary').click()
      await maker.locator('[name=amount]').fill(asText(amount))
      await maker.locator('[name=days]').fill(asText(days))
      await maker.locator('[name=quantity]').fill(asText(1))
      await maker.locator('[name=signed]').check()
      await maker.locator('[name=amended]').setChecked(amend)
      await maker.locator('[name=expiry]').fill(shipment.ship_by)
      await maker.locator('[name=note]').fill(cover)
      const [res]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith('/compose')),
        maker.locator('[type=submit]').click()])
      assert.equal(res.status(),200)
      const data=res.request().postDataJSON()
      assert.deepEqual([data.amount,data.days,data.quantity],[amount,days,1])
      assert.ok(!data.note)
      assert.equal((await res.body()).subarray(0,5).toString(),'%PDF-')
      await phone.locator('#phone-file a').waitFor()
      if(cover)assert.equal(await phone.locator('[data-phone-cover] p').innerText(),cover)
      return digest(await res.body())
    }
    return {phone,reply,compose,send,lang}
  }
  const a=await handset(A,390), b=await handset(B,375)
  mark('Arabic quote note staged, removed, relinked and reviewed')
  await a.lang('ar')
  const dateCheck=await a.phone.locator('.ng-messages .ng-in p').first().evaluate(el=>
    Array.from(el.querySelectorAll('bdi.ob-ref'),r=>[r.textContent,getComputedStyle(r).direction,r.getClientRects().length]))
  assert.ok(dateCheck.some(([s,d,n])=>s===shipment.ship_by&&d==='ltr'&&n===1))
  const text='عرض <sender> مع التسليم ٢٠٢٧-٠١-١٠، AED −12,345.50, HS 392330. BOM-04.'
  const result=await a.phone.evaluate(async phrase=>{
    const {messageText}=await import('/static/ui.js')
    const p=document.createElement('p')
    p.innerHTML=String(messageText(phrase))
    return [p.textContent,[...p.children].map(n=>[n.tagName,n.dir,n.textContent])]
  },text)
  assert.deepEqual(result,[text,['٢٠٢٧-٠١-١٠','AED −12,345.50','HS 392330','BOM-04'].map(v=>['BDI','ltr',v])])
  await a.compose(aPrice,6,note)
  await a.phone.click('#phone-file button')
  assert.equal(await a.phone.locator('[data-phone-cover]').count(),0)
  const firstHash=await a.compose(aPrice,6,note)
  await shot(a.phone,(withVoice?'voice-':'')+'arabic-cover-staged')
  await a.lang('en')
  assert.equal(await a.phone.locator('[data-phone-cover] p').innerText(),note)
  assert.match(await a.phone.locator('[data-phone-cover]').innerText(),/Separate from the PDF/)
  assert.equal((await mandate()).peers[A].reply_count,0)
  await a.lang('ar')
  await a.send()
  const bubbles=a.phone.locator('.ng-messages .ng-out')
  await bubbles.first().waitFor()
  assert.ok((await bubbles.first().innerText()).includes(note))
  assert.match(await bubbles.first().innerText(),/النص المرافق/)
  await a.phone.reload()
  await a.lang('en')
  assert.match(await bubbles.first().innerText(),/Cover note/)
  assert.ok((await bubbles.first().innerText()).includes(note))
  const findings=(await mandate()).commercial_review[A]
  assert.equal(findings.find(v=>v.cover&&v.status==='contradicted').sha256,digest(note))
  for(const code of ['ar','en']){
    await go(code)
    const row=panel(A).locator('.ng-conditions [data-condition="contradicted"]').filter({hasText:'أجرة الشحن'}).first()
    await row.waitFor()
    assert.ok((await row.innerText()).includes('أجرة الشحن'))
    const url=await row.locator('a').getAttribute('href')
    assert.ok(url.endsWith(digest(note)))
    assert.equal(await (await owner.request.get(url)).text(),note)
    assert.equal(digest(await (await owner.request.get('/api/cases/'+key+'/negotiation/evidence/'+firstHash)).body()),firstHash)
    await shot(owner,(withVoice?'voice-':'')+'condition-'+code,panel(A).locator('.ng-conditions'))
  }
  assert.ok(!((await b.phone.locator('body').innerText()).includes(note)))
  assert.ok(!(await mandate()).preferred)
  mark('shipment pause, interruption, explicit resumption')
  await owner.goto('/whatsapp?lang=en&case='+key)
  const before=(await mandate()).peers
  assert.ok((await ask('Pause')).paused)
  await a.phone.reload()
  await a.phone.locator('.ng-paused').waitFor()
  assert.equal(await a.reply.locator('[name=text]').isDisabled(),true)
  assert.equal(await a.reply.locator('[data-stop]').isDisabled(),false)
  await owner.reload()
  const frozen=await ask('رجعت. Any updates?')
  assert.ok(frozen.paused)
  assert.match(frozen.messages.at(-1).en,/Shipment paused/)
  assert.equal(frozen.messages.at(-1).tool,'negotiation_progress')
  const request=await ask('Resume')
  assert.equal(request.gate.type,'mandate')
  assert.equal(request.case.negotiation.status,'paused')
  await a.phone.reload()
  await a.phone.locator('.ng-paused').waitFor()
  await owner.reload()
  assert.equal((await ask()).case.negotiation.status,'active')
  const after=(await mandate()).peers
  for(const id of [A,B])assert.equal(after[id].rounds.length,before[id].rounds.length)
  await a.phone.reload()
  await a.reply.waitFor()
  assert.equal(await a.reply.locator('[name=text]').isDisabled(),false)
  mark('revised signed PDF and second supplier')
  const bHash=await b.compose(bPrice,8)
  await b.send()
  const winner=async()=>{
    const spec=await mandate()
    return spec.options.find(o=>o.option_id===spec.preferred)
  }
  assert.equal((await winner()).total_aed,bPrice)
  await a.lang('ar')
  await a.compose(aPrice,6,'التوصيل شامل. لا نطلب أي دفعة مقدمة.',true)
  await a.send()
  assert.equal((await winner()).total_aed,aPrice)
  assert.ok((await mandate()).commercial_review[A].every(r=>r.status==='verified'&&!r.earlier))
  const suggestion=await ask('Review offer A')
  assert.ok(suggestion.gate)
  const selected=await ask()
  assert.equal(selected.case.state,'AWAITING_EVIDENCE')
  assert.equal(selected.gate.type,'check')
  assert.equal(selected.case.selected_supplier_id,A)
  mark('courtesy leaves terms and inspection intact')
  const approved=await mandate()
  await a.send('شكراً جزيلاً')
  const received=await mandate()
  assert.equal(received.events.at(-1).kind,'courtesy')
  assert.equal(received.selected,approved.selected)
  assert.deepEqual(received.peers,approved.peers)
  assert.equal((await state()).gate.type,'check')
  await go('en')
  const conversation=panel(A).locator('.ng-thread')
  await conversation.locator('..').locator('summary').click()
  assert.match(await conversation.innerText(),/Courtesy message. No change to terms./)
  assert.ok((await conversation.innerText()).includes('شكراً جزيلاً'))
  assert.ok(!((await b.phone.locator('body').innerText()).includes('شكراً جزيلاً')))
  mark('second case, buyer price and credit')
  await owner.goto('/operations?tab=studio&lang=en')
  await choose('sample_margin')
  await owner.waitForURL(url=>url.searchParams.get('tab')==='margin'&&url.searchParams.get('case')!==key)
  const other=new URL(owner.url()).searchParams.get('case')
  assert.ok(other)
  await owner.goto('/whatsapp?lang=en')
  const question='How much room do I have to raise the invoice if my buyer needs to save AED 70,000?'
  const pricing=await ask(question)
  assert.equal(pricing.active,other)
  const answer=pricing.messages.at(-1)
  assert.equal(answer.tool,'commercial_advice')
  assert.match(answer.en,/73,000/)
  assert.match(answer.en,/credit/i)
  mark('selected supplier withdraws while exporter is away')
  await a.send('سامحونا، اسحبوا عرضنا الأخير. المصنع وقف.')
  assert.equal((await state()).active,other)
  assert.equal((await mandate()).peers[A].state,'withdrawn')
  assert.equal((await winner()).total_aed,bPrice)
  assert.equal((await ask(question)).messages.at(-1).en,answer.en)
  await owner.reload()
  await owner.click('[data-do=history]')
  const [focused]=await Promise.all([owner.waitForResponse(r=>r.url().endsWith('/chat/focus')),
    owner.click('dialog[open] [data-do=focus][data-value="'+key+'"]')])
  assert.equal((await focused.json()).active,key)
  const recap=await ask('توّي رجعت، وين وصلنا؟')
  assert.equal(recap.messages.at(-1).tool,'negotiation_progress')
  assert.match(recap.messages.at(-1).en,/withdr[ae]w/i)
  assert.ok(!recap.case.selected_supplier_id)
  assert.ok(!recap.messages.at(-1).en.includes('73,000'))
  const stale=await ask(selected.gate.command+' '+shipment.ship_by+' Former A declaration checked')
  assert.ok(!stale.case.selected_supplier_id)
  assert.notEqual(stale.case.state,'AWAITING_FINAL_APPROVAL')
  mark('fresh human approval and independent verification')
  const ready=await ask('Review offer B')
  assert.ok(ready.gate)
  const final=await ask()
  assert.equal(final.gate.type,'check')
  assert.equal(final.case.selected_supplier_id,B)
  const original=await owner.request.get('/api/cases/'+key+'/negotiation/evidence/'+bHash)
  assert.equal(digest(await original.body()),bHash)
  const checked=await ask(final.gate.command+' '+shipment.ship_by+' Supplier B test declaration page 2 checked')
  assert.equal(checked.gate.type,'seal')
  await a.phone.close()
  await b.phone.close()
  const sealed=await ask()
  assert.equal(sealed.case.state,'PACK_GENERATED')
  assert.equal(sealed.case.selected_supplier_id,B)
  assert.equal(sealed.case.negotiation.status,'sealed')
  const pack=await owner.request.get(sealed.case.pdf_url)
  const publicReceipt=await b.phone.context().request.get('/api/verify-seal/'+key+'?seal='+sealed.case.seal_hash)
  assert.equal(publicReceipt.status(),200)
  const proof=await publicReceipt.json()
  assert.equal(proof.valid,true)
  assert.equal(proof.pdf_sha256,digest(await pack.body()))
  assert.doesNotMatch(JSON.stringify(proof),/Supplier [AB]|price_aed|margin|buyer_gross|أجرة الشحن/)
  assert.deepEqual(errors,[])
}
;(async()=>{
  const browser=await playwright[engine].launch({headless:true})
  try{
    await run(browser)
    if(process.env.ORIGINBRIDGE_TEST_UTTERANCE){
      for(const ctx of browser.contexts())await ctx.close()
      await run(browser,true)
    }
    mark('passed')
  }finally{await browser.close()}
})().catch(e=>{
  console.error(engine,phase,String(e.stack||e).replace(/(?:https?:\/\/|#|Bearer )\S+/g,'[address]').replace(/[A-Za-z0-9_-]{35,}/g,'[redacted]').slice(0,800))
  process.exitCode=1
})
