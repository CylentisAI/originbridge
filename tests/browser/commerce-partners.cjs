/* Run only via commerce_partners.py, which starts and stops its own server and supplies fictional records. */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { randomUUID } = require('node:crypto')
const engines = require('playwright')
const AxeBuilder = require('@axe-core/playwright').default
const { APP, SHOTS, TEST_SHIPMENTS, BROWSER = 'chromium' } = process.env
assert.equal(APP, 'http://127.0.0.1:8994')
assert.equal(process.env.CEPA_OFFLINE_ONLY, '1')
assert.equal(process.env.ORIGINBRIDGE_DEMO, '1')
assert.ok(['chromium', 'webkit', 'firefox'].includes(BROWSER))
const fixtures = JSON.parse(fs.readFileSync(TEST_SHIPMENTS, 'utf8'))
const ops = '/api/cases/ops/'

async function test() {
  const browser = await engines[BROWSER].launch()
  const context = await browser.newContext({
    baseURL: APP, viewport: { width: 1390, height: 952 }, timezoneId: 'Asia/Dubai',
    reducedMotion: 'reduce', serviceWorkers: 'block'
  })
  const { request } = context
  const p = await context.newPage()
  p.setDefaultTimeout(12000)
  const errors = [], captures = []
  let key
  p.on('pageerror', e => errors.push(e.message))
  p.on('dialog', d => d.accept())
  await context.route('**/*', route => {
    const url = route.request().url()
    if (url.startsWith(APP + '/') || url.startsWith('blob:' + APP)) return route.continue()
    errors.push('External request blocked')
    return route.abort()
  })
  const $ = s => p.locator(s).first()
  const input = id => $('[name="' + id + '"]')
  const btn = id => $('[data-do="' + id + '"]')
  const inv = id => $('[data-inv="' + id + '"]')
  const body = async r => {
    const data = await r.json()
    assert.equal(r.status(), 200, String(data.detail || 'Request failed'))
    return data
  }
  const state = async tab => body(await request.get(ops + 'state?tab=' + tab + '&case_id=' + key))
  const make = async code => {
    const shipment = fixtures[code]
    const created = await body(await request.post('/api/cases', { data: { shipment } }))
    key = created.case_id
  }
  const open = async id => {
    const box = $('details[data-panel="' + id + '"]')
    if (await box.getAttribute('open') === null) await box.locator('summary').click()
  }
  async function go(tab, lang = 'en') {
    await p.goto('/operations?tab=' + tab + '&lang=' + lang + '&case_id=' + key)
    await $('#section[aria-busy="false"] [data-section="' + tab + '"]').waitFor()
    assert.equal(await p.locator('html').getAttribute('lang'), lang)
  }
  async function capture(label, axe = false, center = null) {
    if (axe && BROWSER === 'chromium') {
      const results = await new AxeBuilder({ page: p }).include('#section').analyze()
      const bad = results.violations.filter(v => ['serious', 'critical'].includes(v.impact))
      assert.deepEqual(bad.map(v => [v.id, v.nodes[0].target]), [])
    }
    await p.evaluate(async () => {
      await document.fonts.ready
      window.scrollTo({ top: 0, behavior: 'instant' })
      await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))
    })
    const excess = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    assert.ok(excess <= 1, label + ' layout exceeds the viewport by ' + excess + 'px')
    if (center) await center.evaluate(n => n.scrollIntoView({ block: 'center', behavior: 'instant' }))
    if (SHOTS) await p.screenshot({ path: path.join(SHOTS, BROWSER + '-' + label + '.png') })
    captures.push(label)
    console.log(BROWSER, label)
  }
  async function submit(control) {
    const node = await control.elementHandle()
    const [r] = await Promise.all([
      p.waitForResponse(r => r.url() === APP + ops + 'action'), control.click()
    ])
    const result = await body(r)
    await p.waitForFunction(n => !n.isConnected, node)
    await node.dispose()
    await $('#section[aria-busy="false"]').waitFor()
    return result
  }
  async function exercise(code) {
    await p.goto('about:blank')
    await context.clearCookies()
    await body(await request.post(ops + 'session', { data: { action: 'demo' } }))
    await make(code)
    await body(await request.post('/api/cases/chat/focus', { data: { case_id: key } }))
  }
  async function setupPlan(code) {
    const current = await state('products')
    const component = fixtures[code].bom_lines[0].line_id
    await body(await request.post(ops + 'action', { data: {
      action: 'create', tab: 'products', event_id: randomUUID(), room: current.session.kind,
      case_id: key, workspace_revision: current.session.revision, revision: current.case.revision,
      payload: { sku: 'FICT-' + code, confirmed: true, components: {
        [component]: { key: 'FRAME', unit: 'each', label: 'Fictional input', quantity: 1 }
      } }
    } }))
    const settings = await state('invest')
    const { plan, token } = settings.data
    Object.assign(plan.controls, { budget_aed: 2000, rate_pct: 0, horizon_years: 1,
      max_risk: 3, permit_new_terms: true })
    Object.assign(plan.lots[0], { shipments: 12, value_link: 'independent', capture_pct: 25,
      valuation_reference: 'Fixed customs amount' })
    plan.projects = [{ id: 'A', name: 'Fictional machine', enabled: true, route: 'in_house',
      key: 'FRAME', country: 'AE', origin: 'assumption', capex_aed: 1200, fixed_aed: 240,
      unit_cost_aed: fixtures[code].bom_lines[0].cost_aed - 1000, capacity: 12, lead_months: 0, risk: 2 }]
    await body(await request.post(ops + 'action', { data: {
      action: 'save', tab: 'invest', event_id: randomUUID(), room: settings.session.kind,
      case_id: key, workspace_revision: settings.session.revision, revision: settings.case.revision,
      payload: { plan, token }
    } }))
  }
  async function market(iso, hs) {
    await open('lot-0')
    await input('lots.0.destination').selectOption('UAE-' + iso)
    assert.equal(await input('lots.0.hs').inputValue(), '')
    assert.equal(await input('lots.0.price_aed').inputValue(), '')
    assert.equal(await input('lots.0.customs_aed').inputValue(), '')
    assert.equal(await input('lots.0.valuation_reference').inputValue(), '')
    await input('lots.0.hs').fill(hs)
    await input('lots.0.price_aed').fill('102000')
    await input('lots.0.customs_aed').fill('118000')
    await input('lots.0.value_link').selectOption('independent')
    await input('lots.0.valuation_reference').fill('Rechecked for ' + iso)
    await submit(inv('save'))
    assert.deepEqual((await state('invest')).data.result.pricing_holds, ['market_match'])
  }
  try {
    await body(await request.post(ops + 'session', { data: { action: 'demo' } }))
    await make('MY')
    await go('margin')
    assert.deepEqual((await state('margin')).data.issues, ['value_link'])
    await open('valuation')
    await input('value_link').selectOption('independent')
    await input('tax_basis').selectOption('excluded')
    await input('valuation_reference').fill('Private review XYZ-47')
    await open('terms')
    await input('place').fill('Jebel Ali')
    await open('pricing')
    await input('price_change_aed').fill('100')
    await $('[name=strategy][value=negotiated]').check()
    await open('review')
    await input('assumptions_confirmed').check()
    const estimate = await submit(btn('preview'))
    assert.equal(estimate.evidence.comparison_basis, 'forecast')
    assert.equal(estimate.selected.exporter_delta_aed, 100)
    assert.equal(estimate.selected.importer_delta_aed, 14900)
    assert.ok(!JSON.stringify(estimate.buyer).includes('XYZ-47'))
    assert.ok((await $('[data-heading]').innerText()).toLowerCase().includes('forecast'))
    await capture('my-forecast', true)
    await submit(btn('save'))
    await input('ack').waitFor()
    assert.ok(await btn('approve').isDisabled())
    await input('ack').check()
    await submit(btn('approve'))
    await btn('download').waitFor()
    assert.equal((await state('margin')).data.approved, true)
    await submit(btn('revoke'))
    assert.equal((await state('margin')).data.approval, 'revoked')
    await p.setViewportSize({ width: 390, height: 854 })
    await go('margin', 'ar')
    await open('pricing')
    const formula = await p.evaluate(async () => {
      const { ruleText } = await import('/static/rule-text.js')
      return [
        'CTSH or non-originating materials ≤ 50% EXW',
        'QVC 35% EXW / 40% FOB or CTH',
        'CTSH for same-heading parts or CTH for other parts + QVC 25% EXW',
        'CTSH + all materials ≤ 50% EXW · check the separate 30% EXW same-heading limit',
        'PE · production exclusively from originating materials',
        'Ex-Works QVC Build-Down + CTH', 'No content test', 'Customs value Build-Up',
        'Quoted source · 40 or 45 under review'
      ].map(ruleText)
    })
    assert.ok(formula[0].includes('50%') && formula[0].includes('غير ذات المنشأ'))
    assert.equal(formula[1], 'QVC 35% EXW / 40% FOB أو CTH')
    assert.ok(formula[2].includes('CTSH للأجزاء') && formula[2].includes('25% EXW'))
    assert.ok(formula[3].includes('جميع المواد') && formula[3].includes('30%'))
    assert.ok(formula[4].includes('بالكامل') && formula[5].includes('سعر المصنع'))
    assert.ok(formula[6].includes('للمحتوى') && formula[7].includes('بالجمع'))
    assert.equal(formula[8], 'Quoted source · 40 or 45 under review')
    await input('price_change_aed').fill('٢١٢٫٥٠')
    const ar = await submit(btn('preview'))
    assert.equal(ar.selected.exporter_delta_aed, 212.5)
    assert.equal(ar.selected.importer_delta_aed, 14787.5)
    await capture('my-forecast-ar')
    await go('outcomes', 'ar')
    const first = (await state('outcomes')).data
    assert.equal(first.forecast.original.comparison_basis, 'forecast')
    assert.equal(first.forecast.original.gross_aed, 15000)
    assert.equal(first.book.metrics.paid_aed, null)
    const form = $('[data-deposit]')
    if (!(await form.isVisible())) await $('#add-source>summary').click()
    await form.locator('select').selectOption('payment')
    const payment = Buffer.from('Reference: PM-2026\nShipment: FICT-07-MY\nصافي الرسم المدفوع: USD ٥٠٠')
    await form.locator('[type=file]').setInputFiles({ name: 'payment.txt', mimeType: 'text/plain', buffer: payment })
    await form.locator('button[type=submit]').click()
    await $('[data-decision=confirm]').waitFor()
    assert.equal(await input('currency').inputValue(), 'USD')
    assert.equal(await input('v-paid_aed').inputValue(), '500')
    assert.equal(await input('l-paid_aed').inputValue(), '3')
    assert.ok(await input('rate').isVisible())
    assert.equal(await input('rate').inputValue(), '')
    await input('reference').fill('PM-2026')
    await input('issued').fill('2026-12-30')
    await input('currency').fill('AED')
    assert.equal(await input('rate').inputValue(), '1')
    await input('currency').fill('USD')
    assert.equal(await input('rate').inputValue(), '')
    await input('rate').fill('٣٫٦٧٢٥')
    await input('rate_source').fill('المصرف ٢٩ ديسمبر ٢٠٢٦')
    await $('[data-decision=confirm] [name=confirm]').check()
    await submit($('[data-decision=confirm] button[type=submit]'))
    const actual = (await state('outcomes')).data
    assert.equal(actual.book.metrics.paid_aed, 1836.25)
    assert.equal(actual.book.metrics.net_combined_aed, null)
    assert.equal(actual.book.metrics.documented_duty_reduction_aed, null)
    assert.equal(actual.impact[0].converted, 0)
    await capture('my-partial-payment-ar', true)
    await make('CL')
    await go('margin', 'ar')
    const held = (await state('margin')).data
    assert.equal(held.evidence.comparison_basis, 'historical')
    assert.ok(held.cautions.includes('historical_benchmark'))
    assert.equal(held.can_approve, false)
    await go('outcomes', 'ar')
    const old = (await state('outcomes')).data
    assert.equal(old.forecast.original.benchmark_only, true)
    assert.equal(old.forecast.original.gross_aed, null)
    await capture('cl-history-ar')
    await make('UA')
    await go('margin', 'ar')
    const unpriced = (await state('margin')).data
    assert.equal(unpriced.evidence.national.shipment_scope, 'origin_only')
    assert.equal(unpriced.can_approve, false)
    const current = await state('products')
    await body(await request.post(ops + 'action', { data: {
      action: 'create', tab: 'products', event_id: randomUUID(), room: current.session.kind,
      case_id: key, workspace_revision: current.session.revision, revision: current.case.revision,
      payload: { sku: 'FICT-UA', confirmed: true, components: {
        'BOM-01': { key: 'MATCH', unit: 'each', label: 'Fictional component', quantity: 1 }
      } }
    } }))
    await p.setViewportSize({ width: 1390, height: 952 })
    await go('invest')
    for (const [key, amount] of Object.entries({ budget_aed: 2000, rate_pct: 0, horizon_years: 1, max_risk: 3 })) {
      await input('controls.' + key).fill(String(amount))
    }
    await open('lot-0')
    assert.equal(await input('lots.0.destination').locator('option').count(), 20)
    assert.equal(await input('lots.0.hs').inputValue(), '8418102010')
    await input('lots.0.value_link').selectOption('independent')
    await input('lots.0.valuation_reference').fill('Private alternative 27')
    await input('lots.0.capture_pct').fill('25')
    await inv('new').click()
    await open('project-0')
    await input('projects.0.origin').selectOption('assumption')
    for (const [name, value] of Object.entries({
      key: 'MATCH', name: 'Fictional machine', unit_cost_aed: 69000,
      capex_aed: 1200, fixed_aed: 240, lead_months: 0, risk: 2, capacity: 12
    })) await input('projects.0.' + name).fill(String(value))
    const hold = await submit(inv('preview'))
    assert.equal(hold.result.unpriced, true)
    assert.deepEqual(hold.result.failure_counts, { schedule: 1 })
    assert.equal(hold.result.recommended, null)
    await capture('ua-unpriced', true)
    await input('controls.manufacturing_only').check()
    const trial = await submit(inv('preview'))
    assert.equal(trial.result.recommended.npv_aed, 10560)
    assert.equal(trial.result.recommended.annual_duty_aed, null)
    assert.equal(trial.result.recommended.annual_buyer_aed, null)
    assert.equal(trial.result.recommended.annual_revenue_aed, 0)
    await submit(inv('save'))
    await p.setViewportSize({ width: 390, height: 854 })
    await go('invest', 'ar')
    assert.ok(await input('controls.manufacturing_only').isChecked())
    assert.equal((await state('invest')).data.result.recommended.npv_aed, 10560)
    await capture('ua-production-only-ar', true)
    await exercise('SIGNED')
    const bill = await body(await request.get('/api/cases/' + key))
    assert.equal(bill.materials_request.ready, true)
    await body(await request.post('/api/cases/' + key + '/approve-materials', { data: {
      revision: bill.revision, bom_sha256: bill.materials_request.bom_sha256, checked: true,
      evidence_sha256: bill.materials_request.evidence_sha256, reference: 'Fictional 27', page: 1
    } }))
    await go('margin', 'ar')
    assert.ok(await $('[data-current-bill]').isVisible())
    assert.equal(await p.locator('[name=replacement_total]').count(), 0)
    await capture('my-unchanged-ar', true, $('[data-current-bill]'))
    await go('outcomes')
    assert.ok(await $('[data-original-bill]').isVisible())
    assert.equal((await state('outcomes')).data.book.closed, false)
    await capture('my-unchanged-ledger', true, $('[data-original-bill]'))
    await setupPlan('SIGNED')
    await go('invest')
    const baseline = (await state('invest')).data.result.recommended
    assert.equal(baseline.npv_aed, 10560)
    assert.equal(baseline.annual_duty_aed, 0)
    await market('TR', '848180400000')
    await p.goto('/whatsapp?lang=ar')
    await $('#note').fill('شو نصنّع؟')
    const [msg] = await Promise.all([
      p.waitForResponse(r => r.url() === APP + '/api/cases/chat/message'), $('button.send').click()
    ])
    const answer = (await body(msg)).messages.at(-1)
    assert.equal(answer.investment_review, true)
    assert.ok(answer.ar.includes('848180400000'))
    const link = $('a.text-btn[href*="tab=invest"]')
    await link.waitFor()
    await capture('my-tr-hold-chat-ar', false, link)
    await link.click()
    await inv('market').click()
    const card = $('[data-market-card]')
    assert.ok((await card.innerText()).includes('tyres'))
    assert.ok((await card.locator('a').getAttribute('href')).startsWith('https://ticaret.gov.tr/'))
    assert.equal(await input('lots.0.market_classification').isChecked(), false)
    await capture('my-tr-hold-ar', true, card)
    await exercise('FRAMES')
    await p.setViewportSize({ width: 1390, height: 952 })
    await setupPlan('FRAMES')
    await go('invest')
    await market('RS', '7610100000')
    await inv('market').click()
    assert.ok((await card.innerText()).includes('windows'))
    await capture('cl-rs-check', true, card)
    await input('lots.0.market_classification').check()
    await input('lots.0.hs').fill('7610100010')
    assert.ok(await card.isHidden())
    await input('lots.0.hs').fill('7610100000')
    const reconsider = await submit(inv('preview'))
    assert.deepEqual(reconsider.result.pricing_holds, ['market_match'])
    await inv('market').click()
    await input('lots.0.market_classification').check()
    await submit(inv('save'))
    const frames = (await state('invest')).data.result.recommended
    assert.deepEqual(frames.markets, ['UAE-RS'])
    assert.ok(frames.products[0].obligations.includes('new_proof'))
    await capture('cl-rs-confirmed', true)
    await exercise('DDP')
    await p.setViewportSize({ width: 390, height: 844 })
    await p.goto('/whatsapp?lang=ar')
    await $('#note').fill('كيف أطابق الفاتورة مع فوب؟')
    const [question] = await Promise.all([
      p.waitForResponse(r => r.url() === APP + '/api/cases/chat/message'), $('button.send').click()
    ])
    const reply = (await body(question)).messages.at(-1)
    assert.ok(reply.read_only && reply.invoice_review)
    const invoiceLink = $('a.text-btn[href*="#invoice-basis"]')
    await invoiceLink.waitFor()
    await capture('my-ddp-chat-ar', false, invoiceLink)
    await invoiceLink.click()
    const invoice = id => $('[data-invoice="' + id + '"]')
    const source = name => $('[data-invoice-dialog] [name="' + name + '"]')
    const preview = async () => {
      const [response] = await Promise.all([
        p.waitForResponse(r => r.url() === APP + ops + 'action'), invoice('preview').click()
      ])
      const result = await body(response)
      await $('[data-invoice-dialog] [data-calculation] p').waitFor()
      return result.calculation
    }
    await invoice('open').click()
    assert.equal(await p.locator('html').getAttribute('lang'), 'ar')
    await source('export_point').fill('جبل علي')
    await source('reference').fill('فاتورة التجربة ١٨٨')
    assert.equal(await source('page').isEditable(), false)
    let index = 0
    for (const [name, amount] of Object.entries({ freight: '٢٥٠٠', import_clearance: '٥٠٠', duty: '٩٩٩٩', tax: '١٠٠٠' })) {
      await source('amount.' + name).fill(amount)
      await source('reference.' + name).fill('سجل تكاليف ' + (++index))
      await source('page.' + name).fill(String(index))
    }
    assert.equal((await preview()).difference_aed, -1)
    assert.equal(await invoice('confirm').isVisible(), false)
    await source('amount.duty').fill('١٠٠٠٠')
    assert.equal((await preview()).balanced, true)
    await source('checked').check()
    await source('reference').fill('فاتورة تجريبية معدلة ١٨٩')
    assert.equal(await invoice('confirm').isVisible(), false)
    assert.equal((await preview()).computed_aed, 100000)
    assert.equal(await invoice('confirm').isEnabled(), false)
    const dialog = $('[data-invoice-dialog]')
    assert.ok(await dialog.evaluate(n => n.scrollWidth <= n.clientWidth + 1))
    await capture('my-ddp-records-ar', true, dialog.locator('[data-calculation]'))
    await source('checked').check()
    const receipt = await submit(invoice('confirm'))
    assert.equal(receipt.invoice, 'confirmed')
    assert.equal((await state('margin')).case.materials_request.ready, true)
    await p.setViewportSize({ width: 1390, height: 952 })
    await go('margin')
    await open('fob-record')
    await capture('my-ddp-reconciled', true, $('#invoice-basis'))
    await invoice('withdraw').click()
    await source('checked').check()
    assert.equal((await submit(invoice('confirm'))).invoice, 'withdrawn')
    assert.equal((await state('margin')).case.materials_request.ready, false)
    await invoice('copy').click()
    assert.equal(await input('price_aed').inputValue(), '114000')
    assert.equal(await input('incoterm').inputValue(), 'DDP')
    assert.equal(await input('assumptions_confirmed').isChecked(), false)
    assert.ok(await $('[data-dirty]').isVisible())
    await invoice('open').click()
    assert.equal(await dialog.isVisible(), false)
    assert.deepEqual(errors, [])
    console.log(BROWSER, browser.version(), captures.length + ' captures, no external requests or page errors')
  } catch (err) {
    if (errors.length) console.error(errors)
    console.error('Invalid fields', await p.locator('#section input:invalid').evaluateAll(nodes => nodes.map(n => n.name)))
    throw err
  } finally {
    await context.close()
    await browser.close()
  }
}
test().catch(e => { console.error(e.message); process.exitCode = 1 })
