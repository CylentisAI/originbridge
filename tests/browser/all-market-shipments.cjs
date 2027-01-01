// Regression values for AED 112,000 of customs value. Official source checks live in
// the separate tariff/rule tests. These values measure UI and cross-channel consistency.
const run=require('./journey.cjs')
const samples={
 AU:['76101000',5600,5600], AZ:['7610100000',16800,16800], CD:['48191000',560,null],
 CL:['76101000',6720,6720], CR:['950510000010',16800,16800], EAEU:['4819300001',1904,3696],
 GE:['39233090100',13440,13440], ID:['33049990',9632,11984], IL:['2008199100/0',2352,null],
 IN:['48239090',11200,11200], JO:['3923309000',null,null], KH:['33049920',39200,39200],
 KR:['3304991000',1456,2912], MU:['46021900',8400,8400], MY:['8481807100',9296,14000],
 NZ:['3304990019D',5600,5600], RS:['7610100000',6720,10080], TR:['848180400000',2464,2464],
 UA:['8418102010',1904,null], VN:['76101010',2128,4144],
}
run('all-market-shipments',async({context,audit,wait,assert})=>{
 const c=await context(),p=await c.newPage(),$=s=>p.locator(s)
 let i=0
 for(const [iso,[hs,dated,later]] of Object.entries(samples)){
   const lang=(i++%2)?'ar':'en', market='UAE-'+iso
   await p.setViewportSize(lang==='ar'?{width:375,height:812}:{width:1280,height:880})
   await p.goto('/markets?lang='+lang+'&market='+market+'&date=2026-12-29&hs='+encodeURIComponent(hs))
   await wait(p,'markets')
   assert.equal(await $('html').getAttribute('dir'),lang==='ar'?'rtl':'ltr',iso)
   const check=async (button,date,amount,scope)=>{
     const [resp]=await Promise.all([p.waitForResponse(r=>r.url().endsWith('/shipment')), $(button).click()])
     const x=await resp.json()
     assert.equal(resp.status(),200,iso+' '+JSON.stringify(x.detail))
     assert.equal(x.exercise,true)
     assert.equal(x.case_changed,false)
     const v=x.result,n=v.evidence.national
     assert.equal(n.corridor,market,iso)
     assert.equal(n.as_of,date,iso)
     assert.equal(n.display_code,hs,iso)
     assert.equal(n.shipment_scope,scope,iso)
     assert.equal(v.status,'QUALIFIES',iso)
     assert.equal(v.duty_at_stake_per_shipment_aed,amount,iso)
     assert.equal(v.economics.available,amount!==null,iso)
     assert.equal(x.input.customs_value_aed,112000)
     assert.ok(v.evidence.sources.length>1)
     await $('[data-shipment-result][aria-busy=false] h4').waitFor()
     assert.ok((await $('.m-preview').innerText()).includes(date),iso)
     assert.equal(await $('.m-trial-edit [name=on]').inputValue(),date)
   }
   await check('[data-shipment-test=example]','2026-12-29',dated,dated===null?'origin_only':'full')
   await audit(p,iso+'-'+lang)
   await $('.m-trial-edit [name=on]').fill('2027-01-11')
   await check('.m-trial-edit button','2027-01-11',later,later===null?'origin_only':
     iso==='RS'?'full':iso==='CL'?'benchmark':'forecast')
 }
 assert.equal(i,20)
 const history=await c.request.get('/api/cases')
 assert.deepEqual(await history.json(),{cases:[]})
})
