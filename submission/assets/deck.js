'use strict'
const slides=window.OriginBridgeSlides
const el=key=>document.getElementById(key)
const stage=document.querySelector('main')
// Keep the visible header and the slide's available height in the same layout mode
// when a mobile browser rotates while the next slide is decoding.
const header=document.querySelector('header')
function fitDeck(){
  header.hidden=innerHeight<=515 && innerWidth>innerHeight
}
window.addEventListener('resize',fitDeck)
fitDeck()
const film=el('film')
// Some browsers ignore the default caption track. Respect the viewer's choice after first play.
film?.addEventListener('playing',()=>{
  const captions=film.textTracks[0]
  if(captions)captions.mode='showing'
},{once:true})
const player=el('watch')
const still=el('still')
const num=n=>String(n).padStart(2,'0')
const url=i=>'assets/slide-'+num(i+1)+'.png'
let index=-1
el('transcript').querySelector('p').textContent="A Dubai factory has 12 days to get bottles for a shipment of serum to Mumbai. Can it still qualify for lower duty? Let's give OriginBridge the factory's cost sheet. This example uses simulated orders and suppliers.\n\nThe factory misses the 35% threshold by 25,000 dirhams. Changing one part could fix that. The bottle. The agent compares three suppliers and drafts a request in English and Arabic. A person must approve it.\n\nHere's a trap we caught in testing. The price is valid for seven days. Delivery takes 18. Mixing those up would take us straight past the bank's deadline. Watch the agent rule out Supplier A and ask permission to approach B.\n\nB can deliver in ten days. But this declaration has expired. The agent stops. Replace it with current evidence, and local value reaches 50%. Now ask what happens if the bank gives us 20 days. A wins on price.\n\nThe buyer could save 143,000 dirhams. The factory, though, would spend 8,850 more. If the buyer covers that cost, the factory breaks even on the switch. The buyer keeps the difference.\n\nWe approve the final review. The seal confirms the file is intact. Customs still decides eligibility. Try five days yourself. When nobody fits, OriginBridge hands the decision back to you."
const stops=slides.map((s,i)=>{
  const node=document.createElement('button')
  node.type='button'
  node.title=(i+1)+' · '+s.title
  node.setAttribute('aria-label','Slide '+node.title)
  node.addEventListener('click',()=>show(i))
  el('bars').append(node)
  return node
})
function show(i){
  if(!Number.isInteger(i)||i<0||i>=slides.length)i=0
  if(i===index) return
  if(index>=0&&location.hash!=='#'+(i+1)) history.replaceState(null,'','#'+(i+1))
  film.pause()
  film.classList.remove("prime")
  if (film.readyState) film.currentTime=0
  index=i
  const movie=i===4
  const s=slides[i]
  document.title=s.title+' · OriginBridge'
  el('video-error').hidden=true
  still.hidden=false
  still.src=url(i)
  still.alt=s.copy.join('. ')
  player.hidden=!movie
  film.hidden=true
  el('transcript').hidden=!movie
  el('place').textContent=num(i+1)+' / '+num(slides.length)+'   ·   '+s.section
  el('prev').disabled=i===0
  el('next').disabled=i===slides.length-1
  stops.forEach((b,j)=>{
    b.toggleAttribute('data-done',j<i)
    if(j===i)b.setAttribute('aria-current','step')
    else b.removeAttribute('aria-current')
  })
  const content=el('copy')
  content.replaceChildren()
  for(const sentence of s.copy){
    const part=document.createElement('p')
    part.textContent=sentence
    content.append(part)
  }
  const links=el('links')
  links.replaceChildren()
  for(const [title,href] of s.links){
    const a=document.createElement('a')
    a.href=href
    a.rel='noopener noreferrer'
    if(href.endsWith('.vtt')||href.endsWith('.mp4'))a.download=''
    else if(!href.startsWith('mailto:'))a.target='_blank'
    a.textContent=title
    links.append(a)
  }
  if(i+1<slides.length){
    const prefetch=new Image()
    prefetch.src=url(i+1)
  }
}
async function watch(){
  if(index!==4)show(4)
  player.hidden=true
  film.classList.toggle('prime',film.readyState<2)
  film.hidden=false
  try{
    await film.play()
    if(index===4)film.focus({preventScroll:true})
  }catch(error){
    if(index===4&&error.name!=='AbortError'&&error.name!=='NotAllowedError')el('video-error').hidden=false
  }finally{
    film.classList.remove('prime')
    if(index===4&&!film.hidden)still.hidden=true
  }
}
function fromHash(){show(Number(location.hash.slice(1))-1)}
function move(by){if(index+by>=0&&index+by<slides.length)show(index+by)}
el('prev').addEventListener('click',()=>move(-1))
el('next').addEventListener('click',()=>move(1))
player.addEventListener('click',watch)
el('demo').addEventListener('click',e=>{e.preventDefault();watch()})
window.addEventListener('hashchange',fromHash)
document.addEventListener('keydown',e=>{
  if(e.defaultPrevented||e.metaKey||e.ctrlKey||e.altKey||e.target.closest('video'))return
  if(e.key==='ArrowRight'||e.key==='PageDown'){e.preventDefault();move(1)}
  if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();move(-1)}
  if(e.key==='Home'){e.preventDefault();show(0)}
  if(e.key==='End'){e.preventDefault();show(slides.length-1)}
  if(e.key===' '&&!e.target.closest('button,a,summary')){
    e.preventDefault()
    if(index===4 && film.hidden)watch()
    else move(1)
  }
})
const toggle=el('expand')
toggle.hidden=!document.fullscreenEnabled
toggle.addEventListener('click',async()=>{
  try {
    if(document.fullscreenElement)await document.exitFullscreen()
    else await stage.requestFullscreen()
  }catch{toggle.hidden=true}
})
document.addEventListener('fullscreenchange',()=>{
  toggle.setAttribute('aria-label',document.fullscreenElement?'Exit full screen':'Full screen')
})
fromHash()
if(matchMedia('(max-width:750px)').matches)el('words').open=true
