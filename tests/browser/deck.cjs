const {chromium,firefox,webkit}=require('playwright')
const {AxeBuilder}=require('@axe-core/playwright')
const path=require('path')
const assert=require('assert').strict
;(async()=>{
 const engine=process.argv[2]||'chromium',fast=process.argv.includes('short')
 const b=await ({chromium,firefox,webkit})[engine].launch({...(process.env.CHANNEL?{channel:process.env.CHANNEL}:{})})
 try{
 const ctx=await b.newContext({viewport:{width:1440,height:920},deviceScaleFactor:1,reducedMotion:'reduce'})
 const p=await ctx.newPage()
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,280))})
 p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])})
 const base=process.env.APP||'http://127.0.0.1:8911'
 assert.ok(['127.0.0.1','[::1]','localhost'].includes(new URL(base).hostname))
 p.setDefaultTimeout(7000)
 await p.goto(base+'/deck/')
 const id=s=>p.locator('#'+s)
 async function ready(){
   await p.waitForFunction(()=>document.querySelector('#still').naturalWidth>0)
   await p.evaluate(()=>document.fonts.ready)
 }
 await ready()
 const shot=async name=>process.env.SNAP_DIR && p.screenshot({path:path.join(process.env.SNAP_DIR,'present-'+engine+name+'.png'),fullPage:true})
 const axe=async label=>{
   if(engine!=='chromium'||fast)return
   const a=await new AxeBuilder({page:p}).analyze()
   for(const row of a.violations)errors.push([label,row.id,row.nodes.slice(0,3).map(q=>q.target)])
 }
 await shot('wide')
 await axe('opening')
 for(let i=0;i<(fast?1:14);i++){
  await p.locator('#bars button').nth(i).click()
  await ready()
  assert.equal(await id('still').getAttribute('src'),'assets/slide-'+String(i+1).padStart(2,'0')+'.png')
  for (const [w,h] of [[320,700],[390,824],[740,380],[850,820],[1440,920]]){
    await p.setViewportSize({width:w,height:h})
    await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    const check=await p.evaluate(()=>[document.body.scrollWidth>innerWidth+1,document.querySelector('#frame').getBoundingClientRect().bottom>innerHeight+1])
    if(check.some(Boolean))errors.push([i,w,check,await p.evaluate(()=>[innerHeight,innerWidth,document.body.scrollWidth,document.querySelector('#frame').getBoundingClientRect().bottom,...[...document.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>e.id||e.nodeName).slice(0,5)])])
  }
 }
 await p.keyboard.press('Home')
 await p.keyboard.press('ArrowRight')
 await p.setViewportSize({width:390,height:824})
 await id('words').evaluate(e=>e.open=true)
 await shot('phone')
 await p.goto(base+'/deck/#5')
 await id('watch').waitFor({state:'visible'})
 await ready()
 await axe('demo')
 assert.equal(await id('watch').isVisible(),true)
 const response=await p.request.get(base+'/deck/assets/OriginBridge_Demo.mp4',{headers:{Range:'bytes=1014-2047'}})
 assert.equal(response.status(),206)
 assert.equal((await response.body()).length,1034)
 await id('watch').click()
 await p.waitForTimeout(1500)
 const status=await id('film').evaluate(v=>({status:v.readyState,canplay:v.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"'),width:v.videoWidth,t:v.currentTime,dur:v.duration,err:v.error?.message}))
 console.log(engine,JSON.stringify(status))
 if(status.t>0){
  assert.equal(status.dur,115)
  assert.ok(status.width>=356)
  if(engine==='webkit'){
    await p.setViewportSize({width:1440,height:930})
    await p.waitForTimeout(340)
    console.log('WebKit at desktop',await id('film').evaluate(v=>[v.clientWidth,v.clientHeight,v.videoWidth,v.videoHeight]))
  }
  assert.equal(await id('film').locator('track[kind="captions"][default]').count(),1)
  assert.equal(await id('film').evaluate(v=>v.textTracks[0].mode),'showing')
  await id('film').evaluate(v=>{v.currentTime=40})
  await p.waitForFunction(()=>document.querySelector('video').currentTime>40.1)
  await p.waitForTimeout(350)
  await shot('film')
  if(engine==='webkit')await p.setViewportSize({width:390,height:824})
  await p.waitForFunction(()=>[...document.querySelector('video').textTracks[0].cues].some(c=>c.text.includes('valid for seven days')))
  await id('next').click()
  assert.equal(await id('film').evaluate(v=>v.paused),true)
 }else if(status.canplay||engine==='chromium')errors.push(status)
 console.log('errors',JSON.stringify(errors).slice(0,920))
 if(errors.length)process.exitCode=1
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
