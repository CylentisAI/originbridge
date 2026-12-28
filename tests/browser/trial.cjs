const {chromium,firefox,webkit}=require('playwright')
const {AxeBuilder}=require('@axe-core/playwright')
const path=require('node:path'),fs=require('node:fs/promises'),assert=require('node:assert/strict')
const base=process.env.APP||'http://127.0.0.1:8911'
assert.ok(['127.0.0.1','localhost','[::1]'].includes(new URL(base).hostname))
const engine=process.argv[2]||'chromium'
const errors=[]
;(async()=>{
 const b=await ({chromium,firefox,webkit})[engine].launch()
 try{
 const ctx=await b.newContext({viewport:{width:1366,height:810},acceptDownloads:true,reducedMotion:'reduce'})
 const p=await ctx.newPage()
 p.setDefaultTimeout(16000)
 p.on('pageerror',e=>errors.push(e.message))
 p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,250))})
 const canary='NOT_TO_SERVER_5397'
 const net=[]
 p.on('request',r=>{
   if(r.url().includes(canary)||r.postData()?.includes(canary))errors.push('feedback sent')
   if(r.url().startsWith('http')&&!r.url().startsWith(base))errors.push(r.url())
   net.push(r.url())
 })
 const inspect=async label=>{
  for(const width of [320,390,707,1366]){
    await p.setViewportSize({width,height:810})
    await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    const overflow=await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1)
    if(overflow)errors.push(label+' width '+width)
    if(process.env.SNAP_DIR&&(width===390||width===1366)&&engine==='chromium'){
      await p.screenshot({path:path.join(process.env.SNAP_DIR,'trial-'+label+'-'+width+'.png'),fullPage:true})
    }
  }
  if(engine==='chromium'){
    const a=await new AxeBuilder({page:p}).analyze()
    for(const row of a.violations)errors.push([label,row.id,row.nodes.slice(0,3).map(n=>n.target)])
  }
 }
 for(const lang of ['en','ar']){
  await p.goto(base+'/trial/?lang='+lang)
  await p.waitForSelector('#intro')
  await inspect('intro'+lang)
  await p.selectOption('#role','observer')
  await p.selectOption('#seen','yes')
  await p.locator('#intro button').click()
  await inspect('manual'+lang)
  await p.selectOption('#before','a')
  await p.selectOption('#cost','unclear')
  await p.locator('#manual button').click()
  const desk=p.frameLocator('#desk')
  await desk.locator('#decision').waitFor()
  await p.click('#help')
  await inspect('working'+lang)
  if(lang==='en'){
    const click=async sel=>{await desk.locator(sel).first().click();await desk.locator('body:not(.loading)').waitFor()}
    await click('#start button[type=submit]')
    for(const n of [0,1]){
      await click('[data-act=approve]')
      await click('#quote button[type=submit]')
    }
    await desk.locator('#seal').waitFor()
    await p.getByText('Ready for feedback',{exact:true}).waitFor()
  }
  await p.click('#finish')
  await p.waitForSelector('#feedback')
  const count=net.length
  await inspect('assessment'+lang)
  for (const [key,v] of Object.entries({after:'b',cost:'exporter',result:lang==='en'?'done':'stopped',next:'none'}))await p.selectOption('#'+key,v)
  await p.fill('#comment',canary+' <img src=x onerror=throw(1)>')
  await p.locator('#feedback button').click()
  await p.click('summary')
  await inspect('export'+lang)
  const dow=p.waitForEvent('download')
  await p.click('#save')
  const d=await dow
  const review=JSON.parse(await fs.readFile(await d.path(),'utf8'))
  assert.equal(review.independent.before,'a')
  assert.equal(review.used_hint,true)
  assert.equal(review.assisted.after,'b')
  assert.equal(review.assisted.next,'none')
  assert.equal(review.replanned,lang==='en')
  assert.equal(review.reached_standard_review,lang==='en')
  assert.ok(review.assisted.comment.includes(canary))
  assert.ok(!JSON.stringify(review).includes('case_id'))
  assert.deepEqual(net.slice(count).filter(url=>url.startsWith('http')),[])
  console.log(lang,review.steps.map(o=>o.step))
  await p.click('#clear')
  await p.waitForSelector('#intro')
  assert.equal(await p.inputValue('#role'),'')
 }
 assert.deepEqual(errors,[])
 console.log(engine,'complete and incomplete observer trials passed')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
