/* Local-only journey. All prices, timing and PDF contents originate in these
 * independent browser contexts. The server receives no script or scenario ID.
 * Set APP to a disposable offline preview. ENGINE defaults to chromium. */
const {chromium,firefox,webkit} = require('playwright')
const {AxeBuilder} = require('@axe-core/playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')
const {createHash}=require('node:crypto')
const objective="I have an AED 650,000 shipment of skincare products to Mumbai. I need to dispatch within 12 days. I can spend another AED 15,000 fixing the sourcing problem. Don't commit to an order without asking me."

const app = new URL(process.env.APP || 'http://127.0.0.1:8991')
assert.ok(['127.0.0.1','localhost','[::1]'].includes(app.hostname) && app.protocol==='http:',
          'Use a disposable local HTTP server')
const engine = process.env.ENGINE || process.argv[2] || 'chromium'
const driver = {chromium,firefox,webkit}[engine]
assert.ok(driver)
let layouts=0, scans=0
const errors=[]
const shots=process.env.SHOTS
const indic=(amount,decimals=0)=>new Intl.NumberFormat('ar-EG-u-nu-arab',{
  minimumFractionDigits:decimals,maximumFractionDigits:decimals
}).format(amount)
const pageKey = k => '[data-neg="'+k+'"]'
const localAsset = u => ['data:','blob:','about:'].includes(new URL(u).protocol) || new URL(u).origin===app.origin
const wait = async (p,selector) => p.locator(selector).first().waitFor()
const noLeaks = /max_extra_aed|terms_hash|choice_token|buyer_gross|exporter_delta|importer_delta|comparison_basis|workspace_revision|ob-demo|[A-Z0-9_-]{20,}#/
const basis = {
  dated: ['Dated duty comparison','مقارنة رسوم مؤرخة'],
  historical: ['Historical comparison','مقارنة تاريخية'],
  forecast: ['Forecast using last evidence','توقع وفق آخر الأدلة'],
  review: ['Review required','تجب المراجعة']
}

async function exercise(browser,transcript=false){
  async function context(viewport) {
    const ctx=await browser.newContext({baseURL:app.origin,viewport,reducedMotion:'reduce',
      timezoneId:'Asia/Dubai',locale:'en-US',acceptDownloads:true})
    ctx.setDefaultTimeout(12500)
    await ctx.route('**/*',r=>{
      if(!localAsset(r.request().url())){
        errors.push('Unexpected remote request')
        return r.abort()
      }
      return r.continue()
    })
    return ctx
  }
  async function screen(ctx) {
    const p=await ctx.newPage()
    p.on('pageerror',e=>errors.push(e.message))
    p.on('response',r=>{if(r.status()>=500)errors.push('HTTP '+r.status()+' '+new URL(r.url()).pathname)})
    p.on('console',m=>{if(m.type()==='error')errors.push(m.text().replace(/(?:https?:\/\/|#)\S+/g,'[address]').slice(0,160))})
    return p
  }
  const desktop={width:1366,height:900}, mobile={width:390,height:844}
  const owner=await context(desktop), p=await screen(owner)
  const session=await owner.request.post('/api/cases/ops/session',{data:{action:'demo'}})
  assert.equal(session.status(),200)
  assert.equal((await session.json()).mode,'demo')
  async function talk({text,attachment,approve=false}){
    if(text)await p.fill('#note',text)
    if(attachment)await p.setInputFiles('#upload',attachment)
    const [res]=await Promise.all([
      p.waitForResponse(r=>r.url().endsWith('/chat/'+(attachment?'attachment':'message')),
        {timeout:attachment?65000:12500}),
      p.locator(approve?'.gate-row [data-do="approve"]':'button.send').click()])
    assert.equal(res.status(),200)
    const view=await res.json()
    assert.equal(view.workspace,'demo')
    assert.equal(view.external_enabled,false)
    await p.waitForFunction(()=>!document.querySelector('button.send')?.disabled)
    return view
  }
  async function fromChat(){
    await p.goto('/whatsapp?lang=en')
    await wait(p,'#note')
    await wait(p,'#profile a[href*="tab=studio"]')
    await layout(p,'chat-start',[320,390,768,1366])
    await p.click('[data-do="menu"]')
    const dialog=p.locator('dialog[open]')
    assert.equal(await dialog.locator('a[href="/markets#suppliers"]').count(),1)
    await dialog.locator('[data-do=prefill][data-value="Outcome payment"]').click()
    assert.equal(await p.inputValue('#note'),'Outcome payment')
    await p.fill('#note','')
    await p.click('[data-do="language"]')
    await layout(p,'chat-start',[320,390,768,1366])
    await p.click('[data-do="language"]')
    await talk({text:'Demo negotiation'})
    // A typed verbatim transcript, so speech model quality remains a separate check.
    const intake=await talk({text:objective})
    assert.ok(!intake.gate && intake.collecting)
    const state=await talk({attachment:path.resolve(__dirname,'../../cepa/static/OriginBridge-shipment.xlsx')})
    assert.equal(state.gate.type,'mandate')
    assert.equal(state.messages.filter(item=>item.gate?.action).length,1)
    assert.equal(state.case.negotiation.max_extra_aed,15000)
    assert.equal(state.case.remaining,12)
    await layout(p,'chat-permission',[320,390,1366])
    const fresh=await (await owner.request.get('/api/cases/'+state.active)).json()
    const active=await talk({approve:true})
    assert.equal(active.case.negotiation.status,'active')
    assert.equal(active.gate,null)
    // A real offline voice attachment in the live negotiation. Only the private
    // test recording is allowed. The what-if must leave the authority intact.
    const fixture=process.env.ORIGINBRIDGE_TEST_UTTERANCE
    if(fixture){
      assert.equal(path.basename(fixture),'qa-utterance.wav')
      const raw=await fs.readFile(fixture)
      assert.equal(createHash('sha256').update(raw).digest('hex'),
        '3710b15da1937afb59e3ab3e4b9aab68267d8c11661f6dc7e30c6a2619fba3ee')
      assert.ok(active.capabilities.voice)
      const heard=await talk({attachment:{name:'qa-utterance.wav',mimeType:'audio/wav',buffer:raw}})
      assert.ok(heard.messages.at(-2).voice)
      assert.match(heard.messages.at(-2).en,/(?:9|nine) days/)
      assert.match(heard.messages.at(-1).en,/9 supplier days/)
      assert.equal(heard.case.revision,active.case.revision)
      assert.equal(heard.case.remaining,12)
      assert.equal(heard.case.negotiation.status,'active')
      assert.equal(heard.case.negotiation.max_extra_aed,15000)
      assert.equal(heard.gate,null)
      console.log(engine,'Voice what-if held the live 12-day mandate at AED 15,000')
    }
    await p.click('#turns a[href*="tab=negotiate"]')
    await wait(p,'[data-peer="AE-SAMPLE-A"]')
    return fresh
  }
  const c=transcript?await fromChat():await (await owner.request.post('/api/cases',{data:{}})).json()
  assert.equal(c.state,'AWAITING_OUTREACH_APPROVAL')
  const key=c.case_id
  const priceBase=c.original_shipment.bom_lines.find(row=>row.line_id===c.target_line_id).cost_aed
  const jitter=parseInt(key.slice(-3),16)%450
  const asked=priceBase+4500+jitter, alternate=priceBase+7100+jitter, extra=transcript?15000:15001.5+jitter
  const data=async()=> (await owner.request.get('/api/cases/ops/state?tab=negotiate&case_id='+key)).json()
  const mandate=async()=> (await data()).data.mandate
  const go=async lang=>{
    await p.goto('/operations?tab=negotiate&case='+key+'&lang='+lang)
    await wait(p,'.ng-root')
  }
  const click=async k=>p.locator(pageKey(k)).first().click()
  async function layout(page,label,widths,scroll=null) {
    const before=page.viewportSize()
    const lang=await page.locator('html').getAttribute('lang')
    await page.evaluate(()=>document.fonts.ready)
    for(const width of widths) {
      await page.setViewportSize({width,height:width<500?844:900})
      if(scroll)await page.locator(scroll).first().evaluate(el=>el.scrollIntoView({block:'start'}))
      else await page.evaluate(()=>window.scrollTo(0,0))
      if(label.startsWith('chat-')&&label!=='chat-start')
        await page.locator('#scroll').evaluate(el=>el.scrollTop=el.scrollHeight)
      const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)
      assert.ok(overflow<=1,label+' '+lang+' overflows by '+overflow+' at '+width)
      layouts++
      // WebKit's screenshot implementation injects a temporary "body {}"
      // inline style for animation synchronisation. The guest CSP disallows
      // that. Exercise every width there, but capture just the exporter.
      if(shots && (width===390 || width===1366) && !(engine==='webkit' && page!==p)){
        assert.equal(await page.locator('body').innerText().then(t=>t.includes('/supplier-handset#')),false)
        await page.screenshot({caret:'initial',path:path.join(shots,['judge',label,lang,engine,width].join('-')+'.png')})
      }
    }
    await page.setViewportSize(before)
    if(engine==='chromium'){
      const axe=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze()
      for(const v of axe.violations)errors.push([label,lang,v.id,v.nodes.slice(0,3).map(n=>n.target)])
      scans++
    }
  }
  const panel=id=>'[data-peer="AE-SAMPLE-'+id+'"]'
  async function handset(id){
    const peer=p.locator(panel(id))
    await peer.locator(pageKey('handset')).click()
    const link=await peer.locator('[data-ng-reveal] a').getAttribute('href')
    assert.ok(/^\/supplier-handset#[a-zA-Z0-9_-]{43}$/.test(link))
    const guest=await context(mobile), phone=await screen(guest)
    const secret=link.split('#')[1]
    phone.on('request',r=>{
      const u=new URL(r.url())
      if(u.pathname.startsWith('/api/cases') || u.search.includes(secret) || u.pathname.includes(secret))
        errors.push('Supplier context was given an exporter or secret-bearing HTTP URL')
    })
    await phone.goto(link)
    await wait(phone,'#phone-reply')
    assert.equal(new URL(phone.url()).hash,'')
    assert.equal((await guest.cookies()).length,0)
    const state=async()=> {
      const r=await guest.request.get('/api/supplier-handset/current',{headers:{Authorization:'Bearer '+secret}})
      if(!r.ok())return {status:r.status()}
      const s=await r.json()
      assert.equal(s.role,'supplier')
      assert.equal(s.label,'Supplier '+id)
      assert.doesNotMatch(JSON.stringify(s),noLeaks)
      assert.ok(!JSON.stringify(s).includes(extra.toString()))
      return s
    }
    assert.equal((await state()).messages.length,1)
    assert.equal((await guest.request.get('/api/cases/'+key)).status(),404)
    const send=async(text,voice=false)=>{
      const form=phone.locator('#phone-reply')
      if(voice)await form.locator('[name=transcript]').check()
      await form.locator('[name=text]').fill(text)
      const [r]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith('/reply')),
        form.locator('[type=submit]').click()])
      assert.equal(r.status(),200)
      await phone.waitForFunction(()=>!document.querySelector('#phone-reply [type=submit]')?.disabled)
    }
    const pdf=async(amount,days,amend=false)=>{
      const maker=phone.locator('#phone-offer')
      await phone.locator('.ng-maker summary').click()
      const arabic=await phone.locator('html').getAttribute('lang')==='ar'
      if(arabic) {
        const cost=maker.locator('[name=amount]')
        await cost.fill('١٢،٣٤')
        assert.equal(await cost.evaluate(el=>el.validity.valid),false)
        await cost.fill(indic(amount,2))
        await maker.locator('[name=days]').fill(indic(days))
        await maker.locator('[name=quantity]').fill('١')
      } else {
        await maker.locator('[name=amount]').fill(String(amount))
        await maker.locator('[name=days]').fill(String(days))
      }
      await maker.locator('[name=signed]').check()
      if(amend)await maker.locator('[name=amended]').check()
      await maker.locator('[name=expiry]').fill(c.ship_by)
      const [r]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith('/compose')),
        maker.locator('[type=submit]').click()])
      const issued=r.request().postDataJSON()
      assert.deepEqual([issued.amount,issued.days,issued.quantity],[amount,days,1])
      assert.equal(r.status(),200)
      assert.equal((await r.body()).subarray(0,5).toString(),'%PDF-')
      await wait(phone,'#phone-file a')
      const [posted]=await Promise.all([phone.waitForResponse(r=>r.url().endsWith('/media')),
        phone.locator('#phone-reply [type=submit]').click()])
      assert.equal(posted.status(),200)
      await phone.locator('#phone-file a').waitFor({state:'detached'})
      await phone.waitForFunction(()=>!document.querySelector('#phone-reply [type=submit]')?.disabled)
    }
    return {phone,guest,state,send,pdf}
  }
  const widths=[320,390,768,1024,1366]
  if(transcript){
    const a=await handset('A'),b=await handset('B')
    await a.send('Our price is AED '+(priceBase+1100)+'. Delivery in 19 days.')
    assert.match((await a.state()).messages.at(-1).en,/12 calendar days/)
    await b.pdf(alternate,10)
    await a.pdf(asked,8,true)
    const m=await mandate()
    assert.equal(m.options.filter(item=>item.eligible).length,2)
    const offer=m.options.find(item=>item.option_id===m.preferred)
    assert.equal(offer.total_aed,asked)
    assert.equal(offer.origin.status,'QUALIFIES')
    assert.ok(offer.origin.rvc_after>offer.origin.rvc_before)
    await p.goto('/whatsapp?lang=en&case='+key)
    await wait(p,'.gate-row [data-do=approve]')
    await layout(p,'chat-compare',[320,390,1366])
    const selected=await talk({approve:true})
    assert.equal(selected.case.state,'AWAITING_EVIDENCE')
    assert.equal(selected.gate.type,'check')
    const document=await owner.request.get('/api/cases/'+key+'/negotiation/evidence/'+offer.lines[0].sha256)
    assert.equal(createHash('sha256').update(await document.body()).digest('hex'),offer.lines[0].sha256)
    const checked=await talk({text:selected.gate.command+' '+c.ship_by+' Supplier A test declaration page 2 checked'})
    assert.equal(checked.gate.type,'seal')
    assert.equal(checked.case.state,'AWAITING_FINAL_APPROVAL')
    assert.equal(checked.case.comparison_basis,offer.origin.comparison_basis)
    assert.equal((await p.locator('[data-duty-basis]').first().textContent()).trim(),basis[checked.case.comparison_basis][0])
    await layout(p,'chat-cost',[390,1366])
    await a.phone.close()
    await b.phone.close()
    const sealed=await talk({approve:true})
    assert.equal(sealed.case.state,'PACK_GENERATED')
    assert.equal(sealed.case.negotiation.status,'sealed')
    assert.equal(sealed.case.selected_supplier_id,'AE-SAMPLE-A')
    await layout(p,'chat-signed',[390,1366])
    const pack=await owner.request.get(sealed.case.pdf_url)
    assert.equal(pack.status(),200)
    const receipt=await b.guest.request.get('/api/verify-seal/'+key+'?seal='+sealed.case.seal_hash)
    assert.equal(receipt.status(),200)
    const proof=await receipt.json()
    assert.equal(proof.valid,true)
    assert.equal(proof.pdf_sha256,createHash('sha256').update(await pack.body()).digest('hex'))
    assert.doesNotMatch(JSON.stringify(proof),/Supplier A|price_aed|margin|buyer_gross/)
    assert.ok([403,404].includes((await a.state()).status))
    await a.guest.close()
    await b.guest.close()
    await owner.close()
    assert.deepEqual(errors,[])
    console.log(JSON.stringify({engine,layouts,scans,flow:'exporter transcript and workbook',
      asked,alternate,selected:'Supplier A',sealed:true,verifiedSHA256:true}))
    return
  }
  await go('en')
  await layout(p,'mandate',widths)
  await go('ar')
  await layout(p,'mandate',widths)
  const field=name=>p.locator('#ng-terms [name='+name+']')
  await field('max_extra_aed').fill('١٬٢٬٣')
  assert.equal(await field('max_extra_aed').evaluate(el=>el.validity.valid),false)
  await field('max_extra_aed').fill(indic(extra,2))
  await field('quantity').fill('١٬٠٠٠')
  assert.equal(await field('max_moq').inputValue(),'1000')
  await field('max_moq').fill('٦٠٠')
  await field('quantity').fill('۹۰۰')
  assert.equal(await field('max_moq').inputValue(),'600')
  await field('max_moq').fill('٩٠٠')
  await field('quantity').fill('١')
  assert.equal(await field('max_moq').inputValue(),'1')
  await p.locator('#ng-terms .ng-fold summary').click()
  await field('max_followups').fill('٢')
  await field('max_rounds').fill('١')
  assert.equal(await field('max_followups').inputValue(),'0')
  await field('max_rounds').fill('٤')
  await field('max_followups').fill('١')
  await field('max_expedite_aed').fill('٨٨٫٥٠')
  assert.ok(await field('allow_expedite').isChecked())
  await field('allow_expedite').uncheck()
  assert.equal(await field('max_expedite_aed').inputValue(),'0')
  await p.selectOption('#ng-terms [data-id="AE-SAMPLE-C"]','exclude')
  await p.locator('#ng-terms [type=submit]').click()
  await wait(p,pageKey('activate'))
  const preview=await mandate()
  assert.equal(preview.status,'draft')
  assert.equal(preview.terms.max_extra_aed,extra)
  assert.equal(preview.terms.quantity,1)
  assert.equal(preview.terms.max_moq,1)
  assert.equal(preview.terms.max_rounds,4)
  assert.equal(preview.terms.max_followups,1)
  assert.equal(preview.terms.max_expedite_aed,0)
  assert.equal(preview.terms.allow_expedite,false)
  assert.deepEqual(preview.terms.approved,['AE-SAMPLE-A','AE-SAMPLE-B'])
  assert.deepEqual(preview.terms.excluded,['AE-SAMPLE-C'])
  assert.equal(preview.peers['AE-SAMPLE-A'].rounds.length,0)
  await go('en')
  await layout(p,'permission',[320,390,1366])
  await click('activate')
  await wait(p,panel('A'))
  assert.equal(await p.locator(panel('C')).count(),0)
  const a=await handset('A'),b=await handset('B')
  await layout(a.phone,'supplier',[320,390,600])
  await a.phone.click('#phone-language')
  await layout(a.phone,'supplier',[320,390,600])
  await a.phone.click('#phone-language')
  await a.send('I can offer AED '+(priceBase+1000)+' all in. Lead time 16 days.')
  const counter=await a.state()
  assert.equal(counter.messages.at(-1).sender,'agent')
  assert.match(counter.messages.at(-1).en,/12 calendar days/)
  assert.equal((await b.state()).messages.length,1)
  await layout(a.phone,'counter',[320,390])
  await p.bringToFront()
  await p.locator('.ng-banner h2').click()
  await wait(p,'.ng-offer[data-eligible=false]')
  assert.equal(await p.locator(pageKey('choose')).count(),0)
  assert.equal(await p.locator('[data-ng-reveal] a').count(),2,'Do not lose issued links on pulse')
  await b.send('AED '+alternate+', delivery in 10 days.', true)
  const voice=await mandate()
  assert.ok(voice.peers['AE-SAMPLE-B'].latest.issues.includes('voice'))
  assert.ok(!voice.preferred)
  await b.pdf(alternate,10,true)
  let current=await mandate()
  assert.deepEqual(current.options.find(row=>row.option_id===current.preferred).names,['Supplier B'])
  await a.phone.click('#phone-language')
  assert.equal(await a.phone.locator('html').getAttribute('lang'),'ar')
  await a.pdf(asked,8,true)
  await a.phone.click('#phone-language')
  current=await mandate()
  assert.equal(current.options.filter(o=>o.eligible).length,2)
  const best=current.options.find(row=>row.option_id===current.preferred)
  assert.equal(best.names[0],'Supplier A')
  assert.equal(best.total_aed,asked)
  assert.equal(best.slack_days,4)
  assert.equal(best.origin.status,'QUALIFIES')
  assert.equal(best.origin.conditional,true)
  assert.ok(best.origin.rvc_after>best.origin.rvc_before)
  assert.equal(best.extra_aed,asked-priceBase)
  assert.ok(!(JSON.stringify(await a.state()).includes(String(alternate))))
  const evidence='/api/cases/'+key+'/negotiation/evidence/'+best.lines[0].sha256
  assert.equal((await a.guest.request.get(evidence)).status(),404)
  assert.ok((await owner.request.get(evidence)).ok())
  await go('ar')
  await layout(p,'comparison',widths,'.ng-offer')
  assert.equal(await p.locator('.ng-offer [data-duty-basis]').first().innerText(),basis[best.origin.comparison_basis][1])
  await go('en')
  await layout(p,'comparison',widths,'.ng-offer')
  assert.equal(await p.locator('.ng-offer [data-duty-basis]').first().innerText(),basis[best.origin.comparison_basis][0])
  async function choose(supplier){
    await click('choose')
    assert.match(await p.locator('.ng-confirm').innerText(),new RegExp(supplier))
    await p.click('[data-confirm]')
    await wait(p,'#ng-inspection')
  }
  await choose('Supplier A')
  await p.fill('#ng-inspection [name=ref-0]','Private in-progress inspection')
  await a.send('We have to withdraw the offer.')
  await p.bringToFront()
  await wait(p,'#changed:visible')
  assert.equal(await p.inputValue('#ng-inspection [name=ref-0]'),'Private in-progress inspection')
  assert.equal((await data()).case.state,'WAITING_FOR_QUOTES')
  current=await mandate()
  assert.equal(current.selected,null)
  assert.equal(current.options.find(row=>row.option_id===current.preferred).names[0],'Supplier B')
  await go('en')
  await choose('Supplier B')
  await layout(p,'inspection',[320,390,1366],'[data-ng-inspection]')
  const form=p.locator('#ng-inspection')
  await form.locator('[name=ref-0]').fill('Fictional supplier B · declaration p2')
  await form.locator('[name=lot-0]').check()
  await form.locator('[name=fit]').check()
  await form.locator('button').click()
  await form.waitFor({state:'detached'})
  assert.equal((await data()).case.state,'AWAITING_FINAL_APPROVAL')
  // Stop polling before sealing. Then explicitly check the retired capability
  // over the guest API, without turning its expected 403 into a browser error.
  await a.phone.close()
  await b.phone.close()
  await p.click('[data-ng-inspection] a[href^="/desk"]')
  await wait(p,'#seal')
  await p.check('#seal input[type=checkbox]')
  const [r]=await Promise.all([p.waitForResponse(r=>r.url().endsWith('/approve-pack')),
    p.click('#seal button[type=submit]')])
  assert.equal(r.status(),200)
  const sealed=await r.json()
  assert.equal(sealed.case_id,key)
  assert.equal(sealed.negotiation.status,'sealed')
  assert.equal(sealed.latest_quote.supplier_id,'AE-SAMPLE-B')
  assert.ok(sealed.seal_hash && sealed.pdf_url && sealed.verify_url)
  const pack=await owner.request.get(sealed.pdf_url)
  assert.equal(pack.status(),200)
  assert.equal((await pack.body()).subarray(0,5).toString(),'%PDF-')
  assert.ok([403,404].includes((await b.state()).status))
  await a.guest.close()
  await b.guest.close()
  await owner.close()
  assert.deepEqual(errors,[])
  console.log(JSON.stringify({engine,layouts,scans,priceBase,asked,alternate,
    revisedWinner:'Supplier A',afterWithdrawal:'Supplier B',status:'sealed',verifiedLocalOnly:true,
    arabicNumbers:{budget:extra,quantity:preview.terms.quantity,offer:asked}}))
}

;(async()=>{
  if(shots)await fs.mkdir(shots,{recursive:true})
  const browser=await driver.launch({headless:true})
  try{
    if(process.env.JOURNEY!=='disruption')await exercise(browser,true)
    if(process.env.JOURNEY!=='transcript')await exercise(browser)
  }finally{await browser.close()}
})().catch(e=>{
  console.error(String(e.stack || e).replace(/#[-\w]{43,}/g,'#[redacted]'))
  process.exitCode=1
})
