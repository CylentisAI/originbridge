/* Run only against a disposable, offline preview. Optional voice exercise
 * reuses the existing project QA utterance. Never opens a microphone. */
const {chromium, firefox, webkit} = require('playwright')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const fs = require('node:fs/promises')
const path = require('node:path')

const base = new URL(process.env.APP || 'http://127.0.0.1:8991')
assert.ok(base.protocol === 'http:' && ['127.0.0.1','localhost','[::1]'].includes(base.hostname))
const engine = process.env.ENGINE || process.argv[2] || 'chromium'
const driver = {chromium, firefox, webkit}[engine]
const fixture = process.env.ORIGINBRIDGE_TEST_UTTERANCE
const sheet = path.resolve(__dirname, '../../cepa/static/OriginBridge-shipment.xlsx')

async function journey(browser, lang, viewport) {
  const ctx = await browser.newContext({
    baseURL: base.origin, viewport, reducedMotion: 'reduce', permissions: [], timezoneId: 'Asia/Dubai'
  })
  ctx.setDefaultTimeout(20000)
  const errors = []
  await ctx.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === base.origin || ['data:', 'blob:','about:'].includes(url.protocol)) return route.continue()
    errors.push('Unexpected external request')
    return route.abort()
  })
  const page = await ctx.newPage()
  page.on('pageerror', e => errors.push(e.name))
  page.on('response', r => { if (r.status() >= 500) errors.push(r.status()) })
  const session = await ctx.request.post('/api/cases/ops/session', {data:{action:'demo'}})
  assert.equal(session.status(), 200)
  assert.equal((await session.json()).mode, 'demo')
  const openChat = async () => {
    await page.goto('/whatsapp?lang=' + lang)
    await page.locator('#note').waitFor()
    assert.equal(await page.locator('html').getAttribute('lang'), lang)
  }
  const layout = async () => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    assert.ok(overflow <= 1, 'Page overflows by ' + overflow)
  }
  let turns = 0
  const send = async ({text, file, approve}) => {
    if (text) await page.fill('#note', text)
    if (file) await page.setInputFiles('#upload', file)
    const [reply] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/chat/' + (file ? 'attachment' : 'message')), {timeout:65000}),
      page.locator(approve ? '.gate-row [data-do="approve"]' : 'button.send').click()
    ])
    assert.equal(reply.status(), 200)
    const result = await reply.json()
    assert.equal(result.workspace, 'demo')
    assert.equal(result.external_enabled, false)
    await page.waitForFunction(() => !document.querySelector('button.send')?.disabled)
    const answer = result.messages.at(-1)
    const label = page.locator('[data-turn="' + answer.id + '"] .bubble')
    await label.waitFor()
    if (answer[lang]) assert.ok((await label.textContent()).includes(answer[lang].split('\n')[0]))
    await layout()
    turns++
    return result
  }
  await openChat()
  await send({text: lang === 'ar' ? 'تجربة التفاوض' : 'Demo negotiation'})
  await send({text:'Shipment to مومباي. FOB AED 650,000. Need to ship خلال ١٢ يوم.'})
  await send({text:'Extra budget ١٥٬٠٠٠ درهم. No orders.'})
  const state = await send({file:sheet})
  assert.equal(state.gate.type,'mandate')
  assert.equal(state.case.negotiation.max_extra_aed,15000)
  const mixed = await send({text:state.gate.command + ' إذا وافق المدير'})
  assert.equal(mixed.case.negotiation.status, 'draft')
  assert.equal(mixed.gate.action, state.gate.action)
  const started = await send({approve:true})
  assert.equal(started.case.negotiation.status,'active')
  const key = started.active, revision = started.case.revision
  const probes = [
    ['Where is my حساب?', 'clarify'],
    ['شو الجو عندكم؟', 'clarify'],
    ['هل البضاعة تعتبر إماراتية؟', 'evaluate_shipment'],
    ['What if the courier takes another 2 days?', 'clarify_window'],
    ['لو خسرنا يومين هل نلحق؟','negotiation_review']
  ]
  for (const [text, tool] of probes) {
    const r = await send({text})
    assert.equal(r.messages.at(-1).tool,tool)
    assert.equal(r.case.revision,revision)
  }
  let audioChecks = 0
  if (fixture && lang === 'en') {
    assert.equal(path.basename(fixture),'qa-utterance.wav')
    const raw = await fs.readFile(fixture)
    assert.equal(createHash('sha256').update(raw).digest('hex'),
      '3710b15da1937afb59e3ab3e4b9aab68267d8c11661f6dc7e30c6a2619fba3ee')
    assert.ok(started.capabilities.voice)
    const r = await send({file:{name:'qa-utterance.wav',mimeType:'audio/wav',buffer:raw}})
    assert.match(r.messages.at(-2).en,/(?:9|nine) days/)
    assert.ok(r.messages.at(-2).voice && !r.messages.at(-2).file)
    assert.ok(r.messages.at(-1).en.includes('9 supplier days'))
    assert.equal(r.case.revision,revision)
    const failed = await send({file:{name:'broken.ogg',mimeType:'audio/ogg',buffer:Buffer.from('OggSbroken')}})
    assert.equal(failed.messages.at(-1).tool,'unreadable')
    assert.equal(failed.case.revision,revision)
    audioChecks = 2
  }
  await page.goto('/desk?case='+key+'&lang='+lang)
  await page.locator('#ask input').waitFor()
  for (const [text, tool] of probes) {
    await page.fill('#ask input',text)
    const [packet] = await Promise.all([
      page.waitForResponse(r=>r.url().endsWith('/ask')), page.locator('#ask [type=submit]').click()
    ])
    assert.equal(packet.status(),200)
    const answer = await packet.json()
    assert.equal(answer.tool,tool)
    assert.equal(answer.revision,revision)
    assert.ok(answer.read_only)
    // Two unknown questions can legitimately receive the same clarification.
    // Wait for the matching question before interacting with the new form.
    await page.waitForFunction(([q,s]) =>
      document.querySelector('#ask-area .reply strong')?.textContent === q &&
      document.querySelector('#ask-area .reply p')?.textContent === s, [text,answer.answer])
    await layout()
  }
  await openChat()
  const stopped = await send({text:'خلاص لا تراسل B مرة ثانية.'})
  assert.equal(stopped.case.negotiation.status,'stale')
  assert.equal(stopped.gate,null)
  assert.deepEqual(errors,[])
  await ctx.close()
  console.log(JSON.stringify({engine,lang,width:viewport.width,turns,desk:probes.length,audioChecks,stopped:true}))
}

;(async () => {
  const browser = await driver.launch({headless:true})
  try {
    await journey(browser,'en',{width:1366,height:900})
    await journey(browser,'ar',{width:390,height:844})
  } finally {
    await browser.close()
  }
})().catch(e => { console.error(String(e.stack || e).replace(/#[-\w]{43,}/g,'#[redacted]')); process.exitCode=1 })
