// Retrieve only printed public tariff headings via the GDCE's Summary of Chapter tab.
// No private login, tokens, bulk endpoints, browser profile, supplier or exporter information.
const fs=require("fs"),path=require("path"),crypto=require("crypto"),{chromium}=require("playwright")
const root=path.resolve(process.argv[2],'cambodia'),dir=path.join(root,'gdce')
fs.mkdirSync(dir,{recursive:true})
const pageUrl='https://customs.gov.kh/en/publications/14043-customs-tariff-of-cambodia-km-2022'

const digest=b=>crypto.createHash("sha256").update(b).digest('hex')
let last=0,calls=0,seen=0
function save(key,data,url){
 const x=path.join(dir,key)
 if(fs.existsSync(x)){if(digest(fs.readFileSync(x))!==digest(data))throw Error('source changed '+key)}
 else fs.writeFileSync(x,data)
 if(!fs.existsSync(x+'.json'))fs.writeFileSync(x+'.json',JSON.stringify({url:pageUrl,response:url,file:key,sha256:digest(data),retrieved:new Date().toISOString().slice(0,10),bytes:data.length},null,2)+'\n')
}
;(async()=>{
const b=await chromium.launch({headless:true})
try{
 const pg=await b.newPage()
 pg.setDefaultTimeout(17000)
 const pause=async()=>{const ms=3950-(Date.now()-last);if(ms>0)await pg.waitForTimeout(ms);last=Date.now()}
 const query=async (key,regex,open)=>{
  await pause()
  const wait=pg.waitForResponse(r=>r.url().startsWith("https://api.customs.gov.kh/api/hscode/2022/")&&regex.test(new URL(r.url()).pathname),{timeout:40000})
  const [r]=await Promise.all([wait,open()])
  if(!r.ok())throw Error('GDCE returned '+r.status()+' '+key)
  const data=await r.body(),obj=JSON.parse(data.toString("utf8"))
  if(!obj.status||!Array.isArray(obj.data))throw Error('Unavailable '+key)
  save(key,data,r.url());calls++
  return obj.data
 }
 const sections=await query("index",/\/2022\/sections$/,()=>pg.goto(pageUrl,{waitUntil:'domcontentloaded',timeout:35000}))
 await pg.getByText(/Summary of Chapter/).first().click()
 console.log(new Date().toISOString(),"sections",sections.length,Object.keys(sections[0]))
 for(const sec of sections){
  const id=Number(sec.code||sec.id), skey='s'+id
  if(fs.existsSync(path.join(dir,skey+'.done')))continue
  const s=pg.getByText(new RegExp('Section No\\.\\s*'+id+':','i')).first()
  const chapters=await query(skey,/\/sections\/\d+\/chapters$/,()=>s.click())
  console.log('section',id,chapters.length)
  for(const ch of chapters){
   const n=Number(ch.code),ckey='c'+String(n).padStart(2,'0')
   if(fs.existsSync(path.join(dir,ckey+'.done')))continue
   const which=pg.getByText(new RegExp('Chapter No\\.\\s*'+n+':','i')).first()
   const heads=await query(ckey,/\/chapters\/\d+\/heads$/,()=>which.click())
   if(!heads.length&&n!==77)throw Error('No heads '+n)
   console.log('chapter',n,'heads',heads.length)
   for (const h of heads) {
    if(!/^\d{4}$/.test(h.head)||h.head.slice(0,2)!==ckey.slice(1))throw Error('bad heading '+h.head+' '+ckey)
    const f='h'+h.head
    if(fs.existsSync(path.join(dir,f+'.json')))continue
    let link=pg.getByRole("link",{name:h.head,exact:true}).first()
    const lines=await query(f,/\/heads\/\d+\/tarrifs$/,()=>link.click())
    if(!lines.length||!lines.every(a=>a.head===h.head))throw Error('entries '+f+' '+lines.length)
    const modal=pg.locator('#tarrifsModal')
    await modal.waitFor({state:'visible'})
    const table=modal.locator('tbody tr')
    await table.first().waitFor({state:'visible'})
    const count=await table.count()
    if(lines.length!==count)console.log(f,"table difference",count,lines.length)
    const qs=await table.evaluateAll(rs=>rs.map(r=>[...r.cells].map(t=>t.innerText.trim())))
    fs.writeFileSync(path.join(dir,f+'.view'),JSON.stringify(qs)+'\n')
    await modal.locator('button[aria-label="Close"]').first().click()
    await modal.waitFor({state:'hidden'})
    seen+=lines.length
    if(calls<10||calls%25===0)console.log(new Date().toISOString(),f,calls,seen,count)
   }
   fs.writeFileSync(path.join(dir,ckey+".done"),''+heads.length)
  }
  fs.writeFileSync(path.join(dir,skey+".done"),''+chapters.length)
 }
 console.log('Finished',calls,seen,new Date().toISOString())
}finally{await b.close()}})().catch(e=>{console.error(e.message.slice(0,520));process.exitCode=1})
