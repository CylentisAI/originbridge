/* Real composer and agent, with no supplier account, no web access and no outreach. */
const run=require('./journey.cjs')
run('supplier-chat',async({context,audit,assert,view})=>{
 for(const lang of ['en','ar']){
   const ar=lang==='ar'
   const c=await context(ar?412:1440,ar?915:1024)
   const p=await c.newPage()
   const state=async()=>{
     const res=await c.request.get('/api/cases/chat/state')
     assert.equal(res.status(),200)
     return res.json()
   }
   await p.goto('/?lang='+lang,{waitUntil:'networkidle'})
   const ask=async(en,arabic,stage)=>{
     const note=p.locator('#note')
     await note.fill(ar?arabic:en)
     await note.press('Enter')
     await p.waitForFunction(()=>document.querySelector('#note').value===''&&
       document.querySelector('#compose').getAttribute('aria-busy')!=='true')
     const s=await state()
     const m=s.messages.at(-1)
     if(stage!=='case')assert.equal(m.tool,'supplier_research',m.en)
     await p.waitForFunction(t=>document.querySelector('#scroll').textContent.includes(t),m[lang].split('\n')[0].slice(0,32))
     const x=await p.evaluate(()=>document.querySelector('#scroll').scrollWidth-document.querySelector('#scroll').clientWidth)
     assert.ok(x<=2,'Message overflow '+stage)
     await audit(p,lang+'-'+stage)
     return m
   }
   await ask('Demo serum','تجربة السيروم','case')
   const initial=await state()
   assert.equal(initial.gate.type,'request')
   assert.equal(initial.case.state,'AWAITING_OUTREACH_APPROVAL')
   assert.ok(initial.case.research)
   const found=await ask('Find suppliers for BOM-04','ابحث عن موردين BOM-04','search')
   assert.ok(found.research.ids.length>0)
   const proof=await ask('Vet 1','افحص ١','evidence')
   assert.equal(found.research.ids[0],proof.research.ids[0])
   const part=await ask('Part 2','الجزء ٢','pump')
   assert.equal(part.research.part,1)
   const draft=await ask('Draft 1','مسودة ١','draft')
   assert.match(draft.en,/Unsent/)
   assert.match(draft.ar,/مسودة/)
   assert.match(draft.en,/lotion pump/i)
   assert.doesNotMatch(draft.en,/PET bottle/)
   const stopped=await ask('Check reply 1: STOP','افحص الرد ١: توقف','stop')
   assert.match(stopped.en,/Do not follow up/)
   assert.match(stopped.ar,/لا تتابع/)
   const saved=await ask('Save lead 1','احفظ المرشح ١','saved')
   assert.equal(saved.research_note.lead,part.research.ids[0])
   const snapshot=await state()
   assert.equal(initial.gate.action,snapshot.gate.action)
   for(const k of ['state','revision','quotes','approved_recipients','selected_supplier_id'])
     assert.deepEqual(initial.case[k],snapshot.case[k],k)
   const desk=await view(p,'suppliers')
   assert.equal(desk.data.research_choices['BOM-04'][part.research.ids[0]].decision,'shortlist')
   await c.close()
 }
})
