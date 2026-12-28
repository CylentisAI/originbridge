/* Run against a disposable local server. Never create tests on the judging site. */
const {chromium, firefox, webkit} = require('playwright')
const {AxeBuilder} = require('@axe-core/playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const {readFile} = require('node:fs/promises')

const base = new URL(process.env.APP || 'http://127.0.0.1:8911')
assert(['localhost','127.0.0.1','[::1]'].includes(base.hostname))
const engine = process.env.ENGINE || 'chromium'
const button = action => '[data-act="'+action+'"]:visible'
const choice = (action,value) => '[data-act="'+action+'"][data-val="'+value+'"]:visible'
const form = id => '#'+id+' button[type=submit]'
const widths = [320,390,690,768,820,1024,1050,1051,1160,1261,1366,1536,1920]
const bad = []
const checked = []
let checks = 0
async function check() {
  const browser = await ({chromium, firefox, webkit})[engine].launch()
  try {
    const ctx = await browser.newContext({
      baseURL:base.href, locale:'en-US', timezoneId:'Asia/Dubai',
      viewport:{width:1366,height:768}, reducedMotion:'reduce'
    })
    const page = await ctx.newPage()
    for(const p of [page]) {
      p.on('pageerror',error => bad.push(String(error)))
      p.on('response',r => { if(r.status()>=500) bad.push(r.status()+' '+r.url()) })
    }
    ctx.setDefaultTimeout(10000)
    ctx.setDefaultNavigationTimeout(20000)
    const idle = p => p.waitForFunction(()=>!document.body.classList.contains('loading'))
    const click = async (selector,p=page) => {
      await p.locator(selector).first().click()
      await idle(p)
    }
    const act = key => click(button(key))
    const panel = name => click(choice('panel',name))
    const close = () => page.keyboard.press('Escape')
    const word = async re => assert.match(await page.innerText('#decision'),re)
    const go = async (params = '',p=page) => {
      await p.goto('/'+params)
      await p.waitForSelector('#decision')
      await p.evaluate(()=>document.fonts.ready)
    }
    const render = async (step,testAxe=true) => {
      assert.equal(await page.locator('body [role=alert]:visible').count(),0,step)
      assert.doesNotMatch(await page.innerText('body'),/\[object Object\]|undefined|NaN/,step)
      for(const width of widths) {
        await page.setViewportSize({width,height:width<600?832:768})
        const overflow=await page.evaluate(async()=>{
          await document.fonts.ready
          const root=document.querySelector('dialog[open] .sheet-body')||document.documentElement
          const problem=[...root.querySelectorAll('button, p, h1, h2, a, li, label, bdi, summary')].find(e=>
            e.clientWidth>3&&e.scrollWidth>e.clientWidth+5&&getComputedStyle(e).overflowX==='visible')
          return [root.scrollWidth-root.clientWidth,problem?.innerText?.slice(0,70)]
        })
        if(overflow[0]>2 || overflow[1]) bad.push([step,width,overflow])
        checks++
      }
      await page.setViewportSize({width:1366,height:768})
      if (testAxe && engine==='chromium') {
        const a=await new AxeBuilder({page}).analyze()
        assert.ok(a.passes.length>3)
        for (const v of a.violations) bad.push([step,v.id,v.nodes.slice(0,2).map(n=>n.target)])
        checked.push(step)
      }
    }
    const payload = async (selector,suffix,p=page) => {
      const [response] = await Promise.all([p.waitForResponse(r=>r.url().endsWith(suffix)),click(selector,p)])
      assert.ok(response.ok(),suffix+' '+response.status())
      return response.json()
    }
    await go()
    await word(/4\.03/)
    await render('origin')
    await act('language')
    assert.equal(await page.getAttribute('html','dir'),'rtl')
    await render('Arabic')
    await page.fill('#ask input','من يدفع فرق السعر؟')
    await click(form('ask'))
    assert.match(await page.innerText('.reply'),/[\u0621-\u064A]/)
    await act('clear-answer')
    await act('language')
    await panel('origin')
    await render('sources')
    await close()
    await act('edit')
    await render('editor')
    await page.locator('#edit details summary').first().click()
    assert.ok(await page.isChecked('#edit [name="2-verified"]'))
    await page.fill('#edit [name="2-origin"]','IN')
    assert.equal(await page.isChecked('#edit [name="2-verified"]'),false)
    assert.equal(await page.inputValue('#edit [name="2-expiry"]'),'')
    await close()
    for (const name of ['materials','docs','tariff','activity','other','api','privacy']) {
      await panel(name)
      assert.ok((await page.innerText('#panelTitle')).trim())
      await render(name,false)
      await close()
    }
    const initial = await payload(form('start'),'/cases')
    await word(/Start with Supplier A/)
    await render('request')
    const stale = await ctx.newPage()
    await go('',stale)
    await click(button('history'),stale)
    await click(choice('resume',initial.case_id),stale)
    await act('approve')
    await render('quote')
    const [race] = await Promise.all([
      stale.waitForResponse(r=>r.url().endsWith('approve-outreach')),
      click(button('approve'),stale)
    ])
    assert.equal(race.status(),409)
    assert.equal(await stale.locator('#quote').count(),1)
    assert.ok(await stale.locator('#notification').isVisible())
    await stale.close()
    await click(form('quote'))
    await word(/18 days.*12/)
    await render('replan')
    await page.fill('#ask input','What if the bank gave us 20 days?')
    const branch=await payload(form('ask'),'/ask')
    assert.match(branch.answer,/20/)
    await render('question')
    await act('approve')
    await click(form('quote'))
    await word(/Supplier B fits in 10 days/)
    assert.match(await page.innerText('body'),/134,150/)
    assert.match(await page.innerText('body'),/2,850/)
    await render('trade-off')
    await click(form('seal'))
    assert.ok(await page.locator('#seal').count())
    await page.check('#seal input[type=checkbox]')
    await act('cover')
    assert.equal(await page.inputValue('#transfer'),'8850')
    assert.equal(await page.isChecked('#seal input[type=checkbox]'),false)
    await page.check('#seal input[type=checkbox]')
    const sealed = await payload(form('seal'),'/approve-pack')
    assert.equal(sealed.deal.assumed_transfer_aed,8850)
    await word(/sealed/)
    await render('record')
    const doc=await ctx.request.get(await page.getAttribute('a[href*="inline=true"]','href'))
    assert.equal((await doc.body()).subarray(0,5).toString(),'%PDF-')
    const [dl]=await Promise.all([page.waitForEvent('download'),page.click('a[href$="/bundle"]')])
    assert.equal((await readFile(await dl.path())).subarray(0,2).toString(),'PK')
    const url=await page.getAttribute('a[href*="/verify/"]','href')
    assert.ok((await ctx.request.get(url)).ok())
    const publicCheck=await browser.newContext({baseURL:base.href,viewport:{width:365,height:830}})
    const verify=await publicCheck.newPage()
    const proof=await verify.goto(url,{waitUntil:'networkidle'})
    assert.match(proof.headers()['content-security-policy'],/connect-src 'none'/)
    const calls=[]
    verify.on('request',r=>calls.push(r.method()))
    const real=await doc.body()
    for(const [file,outcome] of [[real,'match'],[Buffer.concat([real, Buffer.from('X')]),'warning'],[real,'match']]){
      await verify.locator('#local-file').setInputFiles({name:'review.pdf',mimeType:'application/pdf',buffer:file})
      await verify.waitForSelector('#file-result.'+outcome,{timeout:3500})
    }
    assert.deepEqual(calls,[])
    assert.equal(await verify.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true)
    if (engine==='chromium'){
      const sealAudit=await new AxeBuilder({page:verify}).analyze()
      assert.deepEqual(sealAudit.violations.map(v=>v.id),[])
      checked.push('seal')
    }
    await publicCheck.close()
    await act('remove')
    await act('confirm-delete')
    assert.ok(!(await ctx.request.get('/api/cases/'+initial.case_id)).ok())
    await panel('tests')
    await render('checks')
    assert.equal(await page.locator('.test-row').count(),45)
    await page.fill('#test-filter','T03')
    assert.equal(await page.locator('.test-row:visible').count(),1)
    await page.locator('details:has([data-act=exercise]) summary').click()
    await act('exercise')
    await word(/records disagree/i)
    await render('notice')
    await panel('docs')
    assert.match(await page.innerText('dialog'),/polyester/i)
    await act('close')
    await act('exercise')
    await word(/Passes/)
    await render('notice-control')
    await go('?view=notice&lang=ar')
    await word(/تعارض/)
    await render('notice-ar',false)
    await go()
    await act('import')
    await render('import')
    const file=path.join(__dirname,'../../cepa/static/OriginBridge-shipment.xlsx')
    await page.locator('#upload input[type=file]').setInputFiles(file)
    const uploaded = await payload(form('upload'),'/upload-bom')
    assert.equal(uploaded.verdict.rvc_shortfall_aed,25000)
    await render('workbook')
    await act('import')
    await page.locator('details:has(#note) summary').click()
    await click(choice('template','ar'))
    const note=await payload(form('note'),'/parse-note')
    assert.equal(note.verdict.status,'HOLD_EVIDENCE')
    await act('edit')
    await page.check('#edit [name=confirmed_final_manufacture_uae]')
    await page.selectOption('#edit [name=manufacturing_operation]','chemical_formulation_blending')
    await click(form('edit'))
    assert.ok(await page.isVisible('#resolve'))
    await render('missing proof')
    await page.fill('#resolve input[name=origin_country]','CN')
    await page.check('#resolve [type=checkbox]')
    await click(form('resolve'))
    await act('undo')
    assert.ok(await page.isVisible('#resolve'))
    for(const i of [1,2,3,4]){
      await click(choice('sample',i))
      await render('sample '+i,false)
    }
    await click(choice('sample',0))
    for (const d of [5,9,20]) {
      await click(choice('window',d))
      const c=await payload(form('start'),'/cases')
      assert.equal(c.requested_days,d)
      if(d===5) assert.equal(c.state,'ESCALATED')
      if(d===9) assert.match(c.selected_supplier_id,/C$/)
      if(d===20){
        await act('approve')
        const result=await payload(form('quote'),'/supplier-reply')
        assert.equal(result.deal.combined_net_aed,136800)
      }
      await act('restart')
    }
    await click(choice('window',12))
    await click(form('start'))
    await act('approve')
    const terms = async text => {
      await panel('reply')
      await page.fill('#external-quote textarea', 'Total AED 124200. Signed UAE origin declaration attached. '+text)
      return payload(form('external-quote'),'/supplier-reply')
    }
    for (const input of ['Delivery in 8 days upon payment.', 'Delivery in 8 days. Quote expires 2025-11-01.',
        'Delivery in 8 days. Origin declaration valid until 2025-11-01.']) {
      const held = await terms(input)
      assert.equal(held.can_attest, false)
      assert.equal(await page.locator('#attest').count(),0)
    }
    await render('expired quote')
    const current = await terms('Delivery in 8 days. Origin declaration valid until 2030-02-28.')
    assert.equal(current.can_attest, true)
    await page.locator('details:has(#attest) summary').first().click()
    await render('manual review')
    assert.equal(await page.inputValue('#attest [name=valid_until]'),'2030-02-28')
    assert.equal(await page.isEditable('#attest [name=valid_until]'),false)
    await page.fill('#attest [name=reference]','Synthetic check page 2')
    await page.check('#attest [name=confirmed]')
    const reviewed = await payload(form('attest'),'/confirm-evidence')
    assert.equal(reviewed.state,'AWAITING_FINAL_APPROVAL')
    assert.equal(reviewed.latest_quote.evidence_review.mode,'USER_ATTESTED')
    assert.equal(reviewed.has_pack,false)
    await act('restart')
    await click(form('start'))
    await act('approve')
    await page.selectOption('#quote select','injection')
    await click(form('quote'))
    await word(/Hold/)
    assert.equal(await page.locator('#seal').count(),0)
    await render('held')
    await page.setViewportSize({width:390,height:844})
    await act('language')
    await click(form('quote'))
    await act('approve')
    await click(form('quote'))
    await act('cover')
    await page.check('#seal input[type=checkbox]')
    await click(form('seal'))
    assert.ok(await page.locator('a[href$="/bundle"]').isVisible())
    await act('menu')
    await click(choice('sample',2))
    assert.equal(await page.getAttribute('html','dir'),'rtl')
    await ctx.close()
    assert.deepEqual(bad,[])
    console.log(engine, checks+' layout checks, '+checked.length+' axe scans, browser journeys passed.')
  } finally {await browser.close()}
}
check().catch(err=>{ console.error(err,bad.slice(0,10));process.exitCode=1 })
