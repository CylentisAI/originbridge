/* Run via tests/browser/commerce.py. Uses a disposable Uvicorn and no external traffic. */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { randomUUID } = require('node:crypto')
const { chromium, firefox, webkit } = require('playwright')
const AxeBuilder = require('@axe-core/playwright').default
const origin = process.env.APP
assert.equal(origin, 'http://127.0.0.1:8993')
assert.equal(process.env.CEPA_OFFLINE_ONLY, '1')
assert.equal(process.env.ORIGINBRIDGE_DEMO, '1')
const shots = process.env.QA_COMMERCE
const browsers = { chromium, firefox, webkit }

async function walkthrough(name) {
  const engine = browsers[name]
  assert.ok(engine, 'Use Chromium, Firefox or WebKit')
  const b = await engine.launch()
  const ctx = await b.newContext({
    baseURL: origin, viewport: { width: 1440, height: 940 }, timezoneId: 'Asia/Dubai',
    reducedMotion: 'reduce', acceptDownloads: true, serviceWorkers: 'block'
  })
  const p = await ctx.newPage()
  p.setDefaultTimeout(13000)
  const violations = [], errors = [], checks = [], saved = []
  const el = s => p.locator(s).first()
  const input = key => el('[name="' + key + '"]')
  const btn = action => el('[data-do="' + action + '"]')
  const inv = action => el('[data-inv="' + action + '"]')
  const key = value => el('[name="strategy"][value="' + value + '"]')
  const heading = () => el('[data-inv-heading],[data-heading]')
  const check = message => {
    checks.push(message)
    console.log(name + ' · ' + message)
  }
  p.on('pageerror', error => errors.push(error.message))
  const blocked = []
  await ctx.route('**/*', route => {
    const url = route.request().url()
    if (url.startsWith(origin + '/') || url.startsWith('blob:' + origin)) return route.continue()
    blocked.push(new URL(url).origin)
    return route.abort()
  })
  const snapshot = async label => {
    if (!shots) return
    await p.evaluate(() => document.fonts.ready)
    for (let attempt = 0; attempt < 3; attempt++) {
      // Give the compositor an actual rendered frame after a viewport change.
      await p.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
      try {
        await p.screenshot({ path: path.join(shots, name + '-' + label + '.png') })
        break
      } catch (error) {
        if (!error.message.includes('Unable to capture screenshot') || attempt === 2) throw error
      }
    }
    saved.push(label)
  }
  const go = async (tab, lang = 'en') => {
    await p.goto('/operations?tab=' + tab + '&lang=' + lang)
    await p.waitForSelector('#section[aria-busy="false"] [data-section="' + tab + '"]')
  }
  const atTop = async () => {
    await p.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }))
  }
  const section = async id => {
    const item = el('details[data-panel="' + id + '"]')
    if (await item.getAttribute('open') === null) await item.locator('summary').click()
  }
  const state = async tab => {
    const r = await ctx.request.get('/api/cases/ops/state?tab=' + tab)
    assert.ok(r.ok(), 'Cannot read ' + tab + ' ' + r.status())
    return await r.json()
  }
  const perform = async (tab, action, values = {}) => {
    const ready = await state(tab)
    const m = ready.data.mandate
    const payload = tab === 'negotiate'
      ? { ...(m && { mandate_id: m.id, terms_hash: m.terms_hash }), ...values }
      : { confirm: true, ...values }
    const r = await ctx.request.post('/api/cases/ops/action', { data: {
      action, tab, event_id: randomUUID(), room: ready.session.kind,
      workspace_revision: ready.session.revision, case_id: ready.case?.case_id ?? null,
      revision: ready.case?.revision ?? null, payload
    } })
    assert.equal(r.status(), 200, 'Failed exercise action ' + action)
    return await r.json()
  }
  const seed = action => perform('studio', action)
  const fixtureBid = async (supplier, amount, days) => {
    const grant = await perform('negotiate', 'handset', { supplier_id: supplier })
    assert.equal(grant.status, 'local_only')
    const other = await b.newContext({ baseURL: origin, serviceWorkers: 'block' })
    try {
      const headers = { Authorization: 'Bearer ' + grant.url.split('#')[1] }
      const expiry = (await state('negotiate')).case.ship_by
      const doc = await other.request.post('/api/supplier-handset/compose', {
        headers, data: { amount, days, expiry, quantity: 1, signed: true, amended: false, note: '' }
      })
      assert.equal(doc.status(), 200)
      const submitted = await other.request.post('/api/supplier-handset/media', {
        headers, multipart: { event_id: randomUUID(), text: '', file: {
          name: 'Fictional.pdf', mimeType: 'application/pdf', buffer: await doc.body()
        } }
      })
      assert.equal(submitted.status(), 200)
    } finally { await other.close() }
  }
  const submit = async (target, success = true) => {
    // API completion can race the UI render. Anchor to the actual control
    // submitted and wait for its replacement, including repeated previews.
    const control = await target.elementHandle()
    const [response] = await Promise.all([
      p.waitForResponse(r => r.url() === origin + '/api/cases/ops/action'),
      target.click()
    ])
    const data = await response.json()
    if (success) assert.equal(response.status(), 200, data.detail || 'Commercial action failed')
    else assert.ok(response.status() >= 400, 'Invalid assumption was accepted')
    if (success) await p.waitForFunction(node => !node.isConnected, control)
    await control.dispose()
    if (success && (data.saved || data.approval === 'approved' || data.approval === 'revoked')) {
      await p.waitForFunction(() => document.querySelector('#section')?.getAttribute('aria-busy') === 'false' &&
        !document.querySelector('#section form[inert],#section button:disabled[aria-busy="true"]'))
    }
    return data
  }
  const layout = async id => {
    const bounds = await p.evaluate(() => {
      const root = document.documentElement
      const bad = Array.from(document.querySelectorAll('#section input,#section button,#section select,#section summary'))
        .filter(el => {
          const r = el.getBoundingClientRect()
          return r.width && r.height && (r.x < -2 || r.right > root.clientWidth + 2)
        }).map(el => el.name || el.dataset.do || el.dataset.inv || el.tagName)
      return { viewport: root.clientWidth, page: root.scrollWidth, bad }
    })
    assert.ok(bounds.page <= bounds.viewport + 2, id + ' page width ' + JSON.stringify(bounds))
    assert.deepEqual(bounds.bad, [], id + ' controls outside viewport')
  }
  const audit = async id => {
    const result = await new AxeBuilder({ page: p }).analyze()
    for (const v of result.violations) violations.push([id, v.id, v.impact, v.nodes.map(node => node.target).slice(0, 4)])
  }
  const switchLocale = async (lang, tab) => {
    await el('#locale').click()
    await p.waitForSelector('html[lang="' + lang + '"] #section[aria-busy=false] [data-section="' + tab + '"]')
    await heading().waitFor()
    await p.waitForFunction(expected => document.querySelector('#section').innerText.includes(expected),
      lang === 'ar' ? (tab === 'invest' ? 'المحفظة' : 'درهم') : (tab === 'invest' ? 'Portfolio' : 'Buyer'))
    assert.equal(await p.locator('html').getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr')
  }
  const readDownload = async (action, extension) => {
    const [download] = await Promise.all([p.waitForEvent('download'), btn(action).click()])
    assert.equal(download.suggestedFilename(), 'OriginBridge-proposal.' + extension)
    const text = fs.readFileSync(await download.path(), 'utf8')
    assert.match(text, /Jebel Ali/)
    assert.match(text, /SIMULATION/i)
    assert.match(text, /المشتري/)
    assert.doesNotMatch(text, /BOM-04|Ningbo|supplier premium|margin change|8,000\.00|Internal comparison/i)
    await download.delete()
  }
  try {
    const session = await ctx.request.post('/api/cases/ops/session', { data: { action: 'demo' } })
    assert.equal(session.status(), 200)
    await go('invest')
    assert.ok((await state('invest')).data.empty)
    await layout('empty investment')
    await go('margin')
    assert.ok((await state('margin')).data.empty)
    await layout('empty pricing')
    check('Empty workspaces')
    await seed('shipment')
    await go('margin')
    assert.match(await heading().innerText(), /7,080/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /Historical comparison/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /Assumed surcharge of 10% on basic duty only/)
    await atTop()
    await layout('margin desktop')
    await snapshot('margin-en')
    await audit('margin desktop')
    const handles = p.locator('[data-panel="source"] summary')
    await handles.focus()
    await p.keyboard.press('Space')
    await input('currency').waitFor()
    await input('currency').selectOption('USD')
    assert.equal(await input('fx_to_aed').inputValue(), '')
    await input('currency').selectOption('AED')
    assert.equal(await input('fx_to_aed').inputValue(), '1')
    await input('floor_aed').fill('50000')
    let preview = await submit(key('protect'))
    assert.equal(preview.selected.price_aed, 743000)
    assert.ok(preview.selected.issues.includes('credit'))
    assert.match(await heading().innerText(), /50,000/)
    await snapshot('margin-lc')
    await section('valuation')
    await input('customs_aed').fill('')
    preview = await submit(btn('preview'))
    assert.ok(preview.issues.includes('customs'))
    assert.equal(await p.locator('[data-buyer]').count(), 0)
    await input('customs_aed').fill('650000')
    await input('import_tax_pct').fill('18')
    preview = await submit(btn('preview'))
    assert.ok(preview.issues.includes('recovery'))
    await input('recoverable_pct').fill('100')
    await input('basis').selectOption('reviewed')
    await submit(btn('preview'), false)
    await el('#section [data-error]:not([hidden])').waitFor()
    await input('valuation_reference').fill('Internal comparison')
    await section('terms')
    await input('before.freight').fill('3600')
    await btn('match').click()
    assert.equal(await input('after.freight').inputValue(), '3600')
    await input('place').fill('Jebel Ali')
    await section('source')
    await input('replacement_total').fill('126000')
    await input('supplier_once_aed').fill('1000')
    await input('minimum_margin_aed').fill('-8000')
    preview = await submit(key('hold'))
    assert.equal(preview.selected.exporter_delta_aed, -8000)
    assert.equal(preview.selected.importer_delta_aed, 143000)
    assert.equal(preview.selected.one_off_aed, 1000)
    assert.equal(preview.selected.annual_exporter_aed, -85000)
    await section('bridge')
    await section('proof')
    await section('sensitivity')
    await section('finance')
    await section('review')
    await layout('margin all panels')
    if (name === 'chromium') await audit('margin all panels')
    await input('assumptions_confirmed').check()
    await submit(btn('save'))
    await input('ack').waitFor()
    await p.reload()
    await input('ack').waitFor()
    assert.equal(await input('place').inputValue(), 'Jebel Ali')
    assert.equal(await input('replacement_total').inputValue(), '126000')
    assert.ok(await btn('approve').isDisabled())
    await section('buyer-en')
    await section('buyer-ar')
    await input('ack').check()
    await submit(btn('approve'))
    await btn('download').waitFor()
    await readDownload('text', 'txt')
    await readDownload('download', 'html')
    await submit(btn('revoke'))
    await input('ack').waitFor()
    assert.equal(await btn('download').count(), 0)
    assert.equal((await state('margin')).data.approval, 'revoked')
    check('Price limits, evidence holds, keyboard, approval, confidential downloads, revocation and recovery')
    await p.setViewportSize({ width: 390, height: 844 })
    await switchLocale('ar', 'margin')
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /مقارنة تاريخية/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /رسم إضافي مفترض/)
    await atTop()
    await snapshot('margin-ar')
    for (const id of ['pricing', 'valuation', 'terms', 'source', 'finance', 'review', 'bridge', 'sensitivity', 'proof', 'buyer-en', 'buyer-ar']) await section(id)
    await layout('margin rtl')
    if (name === 'chromium') await audit('margin rtl')
    await p.setViewportSize({ width: 320, height: 760 })
    await layout('margin compact rtl')
    await input('minimum_margin_aed').fill('−٨٬٠٠٠٫٢٥')
    await input('before.freight').fill('۳٬۶۰۰٫۵۰')
    await btn('match').click()
    assert.equal(await input('after.freight').inputValue(), '3600.50')
    preview = await submit(btn('preview'))
    assert.equal(preview.terms.minimum_margin_aed, -8000.25)
    assert.equal(preview.terms.after.freight, 3600.50)
    await p.setViewportSize({ width: 1440, height: 940 })
    await seed('portfolio')
    await go('invest', 'en')
    await heading().waitFor()
    await atTop()
    assert.match(await heading().innerText(), /Dubai bottle cell/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /Forecast using last evidence/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /Historical comparison/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /Assumed surcharge of 10% on basic duty only/)
    await snapshot('invest-en')
    await layout('investment desktop')
    await audit('investment desktop')
    const initial = await state('invest')
    assert.equal(initial.data.inventory.count, 225)
    assert.equal(initial.data.result.recommended.capital_aed, 1620000)
    await inv('show-why').click()
    await snapshot('invest-returns')
    await section('cash')
    await section('impacts')
    await section('supplier-risk')
    await section('search')
    await section('constraints')
    await section('lot-0')
    await section('project-0')
    await inv('show-components').click()
    await layout('investment open panels')
    if (name === 'chromium') await audit('investment all panels')
    await input('controls.budget_aed').fill('600000')
    preview = await submit(inv('preview'))
    assert.equal(preview.result.recommended.capital_aed, 545000)
    assert.match(await heading().innerText(), /Shared PET line/)
    await snapshot('invest-budget')
    await input('controls.budget_aed').fill('0')
    preview = await submit(inv('preview'))
    assert.equal(preview.result.status, 'keep_current')
    assert.equal(preview.result.recommended, null)
    await input('controls.budget_aed').fill('4000000')
    await section('constraints')
    await input('controls.renewals').uncheck()
    preview = await submit(inv('preview'))
    assert.ok(preview.result.failure_counts.renewals)
    assert.equal(preview.result.recommended, null)
    await input('controls.renewals').check()
    await section('components')
    await input('links.0.quantity').fill('12000')
    await section('lot-0')
    await input('lots.0.destination').selectOption('UAE-AU')
    assert.equal(await input('lots.0.hs').inputValue(), '')
    assert.equal(await input('lots.0.customs_aed').inputValue(), '')
    await input('lots.0.hs').fill('33049900')
    await input('lots.0.price_aed').fill('975000')
    await input('lots.0.customs_aed').fill('980000')
    preview = await submit(inv('preview'))
    const heldMarket = preview.inventory.products[0].market_check
    assert.equal(heldMarket.ready, false)
    assert.equal(heldMarket.code, '33049900')
    assert.ok(heldMarket.description && heldMarket.url && heldMarket.materials.length)
    assert.ok(preview.result.failure_counts.market_match > 0)
    assert.deepEqual(preview.result.recommended.markets, ['UAE-IN'])
    await inv('market').click()
    const market = el('[data-market-card="0"]')
    assert.ok((await market.innerText()).includes(heldMarket.description))
    assert.equal(await market.locator('a').first().getAttribute('href'), heldMarket.url)
    assert.equal(await input('lots.0.market_classification').isChecked(), false)
    assert.equal(await input('lots.0.market_origins').isChecked(), false)
    await snapshot('invest-au-hold')
    await input('lots.0.market_classification').check()
    preview = await submit(inv('preview'))
    assert.ok(preview.result.failure_counts.market_match > 0)
    assert.deepEqual(preview.result.recommended.markets, ['UAE-IN'])
    await inv('market').click()
    assert.equal(await input('lots.0.market_classification').isChecked(), true)
    assert.equal(await input('lots.0.market_origins').isChecked(), false)
    await input('lots.0.market_origins').check()
    preview = await submit(inv('preview'))
    assert.ok(preview.result.recommended.markets.includes('UAE-AU'))
    assert.ok(preview.result.recommended.products.find(x => x.market === 'UAE-AU').obligations.includes('new_proof'))
    await snapshot('invest-au-rechecked')
    await submit(inv('defaults'))
    await el('[data-projects] [data-project-id="demo_cell"]').waitFor()
    await el('[data-block="components"] [data-key="PET-50ML"]').click()
    const extra = p.locator('[data-projects] [data-index]').last()
    await extra.locator('[name$=".name"]').fill('Fictional local pilot')
    await extra.locator('[data-route]').selectOption('redesign')
    assert.ok(await extra.locator('[name$=".operation"]').isVisible())
    await extra.locator('[name$=".operation"]').selectOption('chemical_formulation_blending')
    preview = await submit(inv('preview'))
    assert.ok(preview.inventory.excluded.some(row => row.fields.includes('origin')))
    await extra.locator('[data-inv="remove"]').click()
    assert.equal(await p.locator('[data-projects] [data-index]').count(), 6)
    await input('controls.max_risk').fill('2')
    await submit(inv('save'))
    await p.waitForFunction(() => document.querySelector('[data-inv-heading]')?.innerText.includes('Saved assumptions'))
    await p.reload()
    await input('controls.max_risk').waitFor()
    assert.equal(await input('controls.max_risk').inputValue(), '2')
    assert.match(await heading().innerText(), /Contract moulding/)
    check('Exact portfolio, budgets, failed renewals, market change, incomplete route, risk and saved plan')
    await p.setViewportSize({ width: 390, height: 844 })
    await switchLocale('ar', 'invest')
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /توقع وفق آخر الأدلة/)
    assert.match(await heading().locator('[data-duty-basis]').innerText(), /رسم إضافي مفترض/)
    await atTop()
    await snapshot('invest-ar')
    for (const id of ['cash', 'impacts', 'supplier-risk', 'search', 'lot-0', 'lot-1', 'constraints', 'components', 'project-0']) await section(id)
    await layout('investment rtl')
    if (name === 'chromium') await audit('investment rtl')
    await p.setViewportSize({ width: 320, height: 760 })
    await layout('investment compact rtl')
    await input('controls.budget_aed').fill('١٢،٣٤')
    assert.equal(await input('controls.budget_aed').evaluate(field => field.validity.valid), false)
    await input('controls.budget_aed').fill('٤٠٠٬٠٠٠')
    preview = await submit(inv('preview'))
    assert.equal(preview.plan.controls.budget_aed, 400000)
    assert.ok((preview.result.recommended?.capital_aed || 0) <= 400000)
    await seed('shipment')
    const round = await state('negotiate')
    const approved = ['AE-SAMPLE-A', 'AE-SAMPLE-B']
    await perform('negotiate', 'propose', { terms: { ...round.data.defaults, max_extra_aed: 15000, approved } })
    await perform('negotiate', 'activate', { confirmed: true })
    await go('margin')
    await el('[data-offer]').waitFor()
    assert.equal(await p.locator('[data-buyer]').count(), 0)
    assert.doesNotMatch(await heading().innerText(), /7,080|135,920/)
    await fixtureBid(approved[0], 131000, 12)
    await fixtureBid(approved[1], 122000, 5)
    await go('margin')
    assert.match(await heading().innerText(), /Supplier B/)
    assert.match(await heading().innerText(), /139,000/)
    await layout('conditional bid')
    await section('source')
    assert.equal(await p.locator('[name="replacement_total"]').count(), 0)
    await input('minimum_margin_aed').fill('-4000')
    preview = await submit(btn('preview'))
    assert.equal(preview.selected.exporter_delta_aed, -4000)
    assert.equal(preview.buyer, null)
    assert.equal(preview.can_approve, false)
    await submit(btn('save'))
    await p.waitForFunction(() => document.querySelector('[data-mode]')?.innerText.includes('Saved'))
    await switchLocale('ar', 'margin')
    await atTop()
    await layout('conditional bid rtl')
    if (name === 'chromium') await audit('conditional bid rtl')
    await snapshot('margin-offer-ar')
    await btn('offers').click()
    await p.waitForSelector('#section[aria-busy="false"] [data-section="negotiate"]')
    check('Pending supplier comparison and mobile Arabic return to Negotiations')
    assert.deepEqual(blocked, [], 'Unexpected external traffic')
    assert.deepEqual(errors, [], 'Browser script errors')
    assert.deepEqual(violations, [], 'Accessibility findings')
    check('English and RTL Arabic, 1440 / 390 / 320 widths, accessibility, no external requests')
  } catch (error) {
    await snapshot('failure').catch(() => {})
    if (violations.length) console.error(JSON.stringify(violations))
    if (errors.length) console.error(JSON.stringify(errors))
    throw error
  } finally {
    await ctx.close()
    const version = b.version()
    await b.close()
    if (shots) fs.writeFileSync(path.join(shots, name + '-report.json'), JSON.stringify({
      name, version, checks, screenshots: saved, violations, errors, externalRequests: blocked.length,
      completed: checks.length === 5 && !errors.length && !violations.length
    }, null, 2))
  }
}

;(async () => {
  if (shots) fs.mkdirSync(shots, { recursive: true })
  const engines = process.env.BROWSER ? [process.env.BROWSER] : Object.keys(browsers)
  for (const browser of engines) await walkthrough(browser)
})().catch(error => {
  console.error(error)
  process.exitCode = 1
})
