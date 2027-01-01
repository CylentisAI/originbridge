// Local-only WhatsApp conversation, background wakeups, private files and desk continuity.
const pw=require('playwright'),assert=require('node:assert/strict'),fs=require('fs'),path=require('path')
const base = (process.env.APP||'http://127.0.0.1:8911').replace(/\/$/,'')
assert.ok(['localhost','127.0.0.1','[::1]'].includes(new URL(base).hostname))
const out=f=>path.join(process.env.SHOTS,f)
function safe(r){if(!r.ok())throw Error(String(r.status())+' '+r.url());return r}
async function run(kind,width,height,lang,index){
 const browser=await pw[kind].launch({headless:true})
 const name=kind+'-'+width+'-'+lang
 const trace=[],problems=[],a11y=[],traffic=[]
 const ctx=await browser.newContext({viewport:{width,height},locale:lang==='en'?'en-GB':'ar-AE',timeZoneId:'Asia/Dubai',reducedMotion:'reduce',hasTouch:width<500})
 ctx.setDefaultTimeout(10000)
 await ctx.route('**/*',route=>{
   const url=route.request().url()
   if(!url.startsWith(base+'/')){traffic.push(url.split('?')[0]);return route.abort()}
   return route.continue()
 })
 let p
 const wire=async()=>{
   p=await ctx.newPage()
   p.on('pageerror',e=>problems.push(e.message))
   p.on('console',m=>{if(m.type()==='error')problems.push(m.text().slice(0,125))})
   p.on('response',r=>{if(r.status()>=400)problems.push(String(r.status())+' '+r.url().split('?')[0])})
   await p.goto(base+'/?lang='+lang,{waitUntil:'networkidle'})
   await p.locator('#note').waitFor()
   await p.evaluate(()=>document.fonts.ready)
 }
 const mark=async stage=>{
   await p.evaluate(()=>document.fonts.ready)
   const values=await p.evaluate(()=>{
     let box=document.querySelector('#compose').getBoundingClientRect()
     return [innerWidth,innerHeight,document.documentElement.scrollWidth,Math.round(box.bottom),document.querySelector('#scroll').scrollWidth-document.querySelector('#scroll').clientWidth]
   })
   if(values[0]<values[2]||values[3]>values[1]+1||values[4]>2)problems.push([stage,values])
   if(process.env.SHOTS)await p.screenshot({path:out(name+'-'+stage+'.png'),animations:'disabled'})
   trace.push(stage)
 }
 const check=async stage=>{
   if(kind!=='chromium')return
   if(!(await p.evaluate(()=>Boolean(window.axe))))await p.evaluate(fs.readFileSync(require.resolve('axe-core/axe.min.js'),'utf8'))
   const found=await p.evaluate(async()=> (await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.impact,v.nodes.map(n=>n.target.join(' ')).slice(0,6)]))
   a11y.push([stage,found])
 }
 const get=async()=>await safe(await ctx.request.get(base+'/api/cases/chat/state')).json()
 const act=a=>p.locator('[data-do="'+a+'"]:visible').first()
 const click=async a=>{await act(a).click();await p.locator('#compose[aria-busy="true"]').waitFor({state:'hidden'})}
 const statement=async text=>{await p.locator('#note').fill(text);await p.locator('#note').press('Enter');await p.waitForFunction(()=>document.querySelector('#note').value==='')}
 try{
   await wire()
   await mark('welcome')
   await check('welcome')
   await click('demo')
   await act('approve').waitFor()
   const first=await get()
   assert.equal(first.case.state,'AWAITING_OUTREACH_APPROVAL')
   assert.equal(first.gate.type,'request')
   await mark('decision')
   await check('decision')
   await click('draft')
   await p.locator('#overlay .letter').waitFor()
   await click('close')
   await p.locator('#overlay').waitFor({state:'hidden'})
   // Queue native close and move directly to the composer before the queued
   // event fires. A late focus transfer would send Enter back to the draft.
   assert.equal(await p.evaluate(async()=>{
     const note=document.querySelector('#note'),dlg=document.querySelector('#overlay')
     const draft=document.querySelector('[data-do=draft]')
     draft.focus()
     draft.click()
     const closed=new Promise(resolve=>dlg.addEventListener('close',resolve,{once:true}))
     dlg.querySelector('[data-do=close]').click()
     note.focus()
     await closed
     return !dlg.open&&document.activeElement===note
   }),true)
   if(index===0){
     await statement('What if we had 9 days?')
     let test=await get()
     assert.equal(test.gate.action,first.gate.action)
     assert.equal(test.messages.at(-1).read_only,true)
     await statement('Yes')
     assert.deepEqual((await get()).case.approved_recipients,[])
   }
   await click('approve')
   assert.equal((await get()).case.state,'WAITING_FOR_QUOTES')
   await p.close()
   await new Promise(r=>setTimeout(r,4350))
   const pivot=await get()
   assert.equal(pivot.case.state,'AWAITING_REPLAN_APPROVAL')
   assert.equal(pivot.case.quotes[0].lead_time_days,18)
   await wire()
   await act('approve').waitFor()
   await mark('replan')
   if(index===0){
     const stale=await ctx.request.post(base+'/api/cases/chat/message',{data:{mid:'previous_approval',expected:first.active,action:first.gate.action}})
     assert.equal((await safe(stale).json()).case.revision,pivot.case.revision)
     await p.reload({waitUntil:'networkidle'})
   }
   await click('approve')
   await p.waitForFunction(()=>[...document.querySelectorAll('.kicker')].some(k=>k.textContent.includes('Correction')||k.textContent.includes('تصحيح')),{},{timeout:15000})
   await mark('correction')
   await p.waitForFunction(()=>[...document.querySelectorAll('[data-do=approve]')].some(k=>k.textContent.includes('seal')||k.textContent.includes('الختم')),{},{timeout:20000})
   await mark('costs')
   const ready=await get()
   assert.equal(ready.case.quotes.length,3)
   assert.equal(ready.case.deal.switch_cost_aed,8850)
   await check('costs')
   await click('approve')
   await p.locator('[href*="/bundle"]').first().waitFor({state:'attached'})
   await mark('sealed')
   await check('sealed')
   const end=await get()
   assert.equal(end.case.state,'PACK_GENERATED')
   const prefix=base+'/api/cases/'+end.active
   const pdf=await safe(await ctx.request.get(prefix+'/pdf')).body()
   const archive=await safe(await ctx.request.get(prefix+'/bundle')).body()
   assert.equal(pdf.toString('ascii',0,5),'%PDF-')
   assert.equal(archive.toString('ascii',0,2),'PK')
   if(index===0&&process.env.SHOTS){fs.writeFileSync(out('example-pack.pdf'),pdf);fs.writeFileSync(out('example-pack.zip'),archive)}
   for(const scope of ['chamber','origin']){
     const view=await ctx.newPage()
     safe(await view.goto(prefix+'/reviewer/'+scope,{waitUntil:'networkidle'}))
     const body=await view.locator('body').innerText()
     assert.ok(body.length>180)
     if(index===0&&process.env.SHOTS)await view.screenshot({path:out('review-'+scope+'.png')})
     await view.close()
   }
   await p.goto(base+'/desk?case='+end.active+'&lang='+lang,{waitUntil:'networkidle'})
   assert.match((await p.locator('body').innerText()),/Record|record|سجل|ملف|مراجعة|v1|Version/i)
   if(index===0&&process.env.SHOTS)await p.screenshot({path:out('desk-sealed.png')})
   await p.locator('a[href^="/whatsapp"]:visible').first().click()
   await p.locator('#note').waitFor()
   assert.equal((await get()).active,end.active)
   trace.push('desk-return')
   await click('history')
   await p.locator('#overlay .choice').first().waitFor()
   await click('close')
   assert.deepEqual(a11y.flatMap(t=>t[1]),[]);assert.deepEqual(traffic,[])
   assert.deepEqual(problems,[])
   console.log('PASS',name,trace.join(' '),JSON.stringify(a11y))
 }catch(e){
   console.log('FAIL',name,e.message.slice(0,430),trace.join(','),JSON.stringify(problems).slice(0,240),JSON.stringify(a11y).slice(0,440))
   if(process.env.SHOTS&&!p.isClosed())await p.screenshot({path:out(name+'-error.png')}).catch(()=>{})
   process.exitCode=1
 }finally{
   if(process.env.SHOTS)fs.writeFileSync(out(name+'.json'),JSON.stringify({name,trace,problems,a11y,traffic},null,2))
   await browser.close()
 }
}
;(async()=>{
 const list=[['chromium',1410,890,'en'],['chromium',390,844,'ar'],['webkit',375,812,'en'],['firefox',1220,780,'ar']]
 await Promise.all(list.map((k,i)=>!process.env.ENGINE||process.env.ENGINE===k[0]?run(...k,i):undefined))
})().catch(e=>{console.log(e.message);process.exit(1)})
