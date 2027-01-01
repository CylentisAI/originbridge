/* Keep every request and participant on this disposable offline loopback. */
const assert=require('node:assert/strict')
const fs=require('node:fs/promises'),path=require('node:path')
const {AxeBuilder}=require('@axe-core/playwright')
const app=new URL(process.env.APP||'http://127.0.0.1:8981')
assert.ok(['127.0.0.1','localhost','[::1]'].includes(app.hostname)&&app.protocol==='http:')
const engine=process.env.ENGINE||process.argv[2]||'chromium'
const driver=require('playwright')[engine]
const shots=process.env.SHOTS
module.exports=async function run(name,exercise){
 const browser=await driver.launch()
 const errors=[],scans=[],layouts=[]
 const context=async (width=1380,height=960)=>{
    const c=await browser.newContext({baseURL:app.origin,viewport:{width,height},acceptDownloads:true,
      locale:'en-GB',reducedMotion:'reduce',timezoneId:'Asia/Dubai'})
    c.setDefaultTimeout(9500)
    await c.route('**/*',r=>{
      const url=new URL(r.request().url())
      if(url.origin!==app.origin&&!['blob:','data:','about:'].includes(url.protocol)){
        errors.push('unexpected external request');return r.abort()
      }
      return r.continue()
    })
    c.on('page',p=>{
      p.on('pageerror',err=>errors.push(err.message.slice(0,170)))
      p.on('response',r=>{if(r.status()>=500)errors.push(r.status()+' '+new URL(r.url()).pathname)})
      p.on('console',m=>{if(m.type()==='error'&&!/Failed to load resource/.test(m.text()))errors.push(m.text().replace(/(https?:\/\/|#)\S+/g,'[url]').slice(0,180))})
    })
    return c
 }
 const audit=async(p,k,photo=true,axe=true,strictStyles=false)=>{
   await p.evaluate(()=>document.fonts.ready)
   const test=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth,document.documentElement.dir])
   assert.ok(test[0]<=test[1]+1,k+' horizontal overflow '+test.join(' '))
   layouts.push([k,...test])
   if(shots&&photo)await p.screenshot({path:path.join(shots,name+'-'+engine+'-'+k+'.png'),animations:'disabled'})
   if(axe){
     const tags=['wcag2a','wcag2aa','wcag21a','wcag21aa']
     const checks=new AxeBuilder({page:p})
     // Do not inject preload styles into a strict verification document.
     if(strictStyles)checks.options({preload:false,runOnly:{type:'tag',values:tags}})
     else checks.withTags(tags)
     const report=await checks.analyze()
     const findings=report.violations
     if(strictStyles)assert.ok(report.passes.length>0)
     const details=findings.map(v=>[v.id,v.impact,v.nodes.map(n=>[n.target,n.failureSummary])])
     scans.push({k,details})
     if(details.length)console.log(k,JSON.stringify(details).slice(0,500))
   }
   console.log(k,test)
 }
 const wait=(p,tab)=>p.locator('#section[aria-busy=false] [data-section="'+tab+'"]').waitFor()
 const loaded=async(p,selector,tab)=>{
   await Promise.all([p.waitForResponse(r=>r.url().includes('/api/cases/ops/state?')&&r.status()===200),
    typeof selector==='function'?selector():p.locator(selector).first().click()])
   await wait(p,tab)
 }
 const open=async(p,tab='studio')=>{await p.goto('/operations?tab='+tab);await wait(p,tab)}
 const goto=(p,tab)=>loaded(p,'[data-tab="'+tab+'"]',tab)
 const studio=async(p,key,tab)=>loaded(p,'[data-studio="'+key+'"]',tab)
 const view=async(p,tab)=>{const s=await p.context().request.get('/api/cases/ops/state?tab='+tab+
   (new URL(p.url()).searchParams.get('case')?'&case_id='+new URL(p.url()).searchParams.get('case'):''));assert.equal(s.status(),200);return s.json()}
 const fixture=async(p,tab='studio')=>{await open(p,tab);if(tab==='studio')await studio(p,'demo','studio')}
 try{
   await exercise({context,audit,wait,open,goto,loaded,view,studio,fixture,fs,assert,engine})
   assert.deepEqual(errors,[])
   assert.equal(scans.filter(s=>s.details.length).length,0,'accessibility violations')
   console.log(name,engine,'PASS',layouts.length,'layouts',scans.length,'axe')
 }catch(err){
   console.error(errors)
   for(const c of browser.contexts())for(const p of c.pages()){
     console.log(new URL(p.url()).pathname,await p.locator('#notice:visible,[role=alert]:visible').allInnerTexts().catch(()=>[]))
     if(shots&&p.url().includes('/operations')&&!await p.locator('#manage output').count())
       await p.screenshot({path:path.join(shots,name+'-'+engine+'-error.png')}).catch(()=>{})
   }
   console.error(err);process.exitCode=1
 }finally{
   if(shots)await fs.writeFile(path.join(shots,name+'-'+engine+'-checks.json'),JSON.stringify({layouts,scans,errors},null,2))
   await browser.close()
 }
}
