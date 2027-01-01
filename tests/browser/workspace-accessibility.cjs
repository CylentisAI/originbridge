// Requires an isolated, offline loopback app. No real participants or messages.
const path = require("node:path")
process.env.ENGINE ||= process.env.BROWSER || "chromium"
require("./journey.cjs")("workspace", async ({context, audit, assert, engine, fs}) => {
  const browser = await context(1440, 900)
  const page = await browser.newPage()
  const node = s => page.locator(s).first()
  const click = s => node(s).click()
  const press = key => page.keyboard.press(key)
  const has = (selector, text) => page.waitForFunction(([s, x]) =>
    document.querySelector(s)?.innerText.includes(x), [selector, text])
  const here = s => page.waitForFunction(selector =>
    document.activeElement.matches(selector), s)
  const keyboard = async s => {
    await node(s).focus()
    await press("Enter")
  }
  const size = async (width, height = 844) => {
    await page.setViewportSize({width, height})
    await page.evaluate(() => document.fonts.ready)
  }
  const load = async () => {
    await page.goto("/workspace")
    await has("#rail-right", "CAPACO")
    await page.evaluate(() => document.fonts.ready)
  }
  const inspect = async (name, photo = false, axe = true) => {
    // Document width alone misses grid overflow inside independently scrolled panels.
    const issues = await page.evaluate(() => {
      const root = document.querySelector("dialog[open]") || document
      const checks = ".modal,.modal-body,.slideover-body,.modal-head,.modal-foot,.modal-tabs," +
        ".rail-left,.rail-right,.canvas-center,.bom-editor,.bom-row,.radar-row,.queue-list," +
        ".route-line,.eyebrow-row,.doc-preview,.proof-strip,.triage-search,.topbar,#model-bar"
      const problems = [...root.querySelectorAll(checks)]
        .filter(e => e.clientWidth && e.scrollWidth > e.clientWidth + 2)
        .map(e => [e.className, e.clientWidth, e.scrollWidth])
      const body = root.body || root
      if (/\[object Object\]|\bundefined\b|\bNaN\b/.test(body.innerText)) problems.push("missing value")
      return problems
    })
    assert.deepEqual(issues, [], name)
    await audit(page, name, photo, axe)
  }
  const data = async (pathname, action) => {
    const [response] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname === pathname),
      action(),
    ])
    assert.ok(response.ok(), pathname)
    return response.json()
  }
  const planning = async (action, endpoint = "run") => {
    const d = await data("/api/planning/" + endpoint, action)
    // The response may reach Playwright before the page consumes its body.
    // A resolved origin can change the status without changing name or route.
    await page.locator('#canvas-center[aria-busy=true]').waitFor({state: "hidden"})
    await has(".hero-title", d.shipment.product_name)
    await has(".route-label", d.verdict.corridor)
    assert.equal(await page.locator(".queue-item[aria-current=true]").count(), 1)
    return d
  }
  const open = async (id, trigger = "#btn-open-" + id) => {
    await keyboard(trigger)
    await here("#" + id + "-overlay[open] h2")
    await press("Tab")
    await here("#" + id + "-overlay[open] button")
  }
  const close = async trigger => {
    await press("Escape")
    await page.locator("dialog[open]").waitFor({state: "hidden"})
    await here(trigger)
  }

  await load()
  await inspect("desktop", true)
  assert.equal(await page.locator("button.queue-item").count(), 5)
  assert.equal(await page.locator("#e-corridor option").count(), 26)
  assert.equal(await node(".queue-item.active .qi-lane").innerText(), "Dubai → Mumbai")
  assert.match(await node(".queue-item.active .qi-status").innerText(), /4\.03 pp short/)
  assert.match(await node(".queue-item.active .qi-money").innerText(), /135,920 net/)
  for (const url of ["/markets#suppliers", "/desk", "/operations"]) {
    assert.equal(await page.locator('#model-bar a[href="' + url + '"]').count(), 1)
  }
  const jump = '.skip-links a[href="#canvas-center"]'
  await press("Tab")
  await here(jump)
  await press("Enter")
  await here("#canvas-center")
  await press("Tab")
  await here("#btn-open-edit")

  await open("edit")
  await inspect("editor")
  await page.fill("#e-fob", "-100")
  await keyboard("#btn-save-shipment")
  await here("#e-fob:invalid")
  await has(".route-label", "650,000")
  await page.fill("#e-fob", "650000")
  await close("#btn-open-edit")
  await keyboard(".bom-main")
  await here('[name="ed-desc"]')
  await inspect("inline-part")
  assert.equal(await node(".bom-main").getAttribute("aria-expanded"), "true")
  await press("Escape")
  await here(".bom-main")
  assert.equal(await node(".bom-main").getAttribute("aria-expanded"), "false")
  await keyboard("#btn-add-line")
  await here('[name="ed-desc"]')
  await page.fill('[name="ed-desc"]', "Unsaved part for keyboard check")
  await press("Escape")
  await here("#btn-add-line")
  assert.equal(await page.locator(".bom-row").count(), 5)
  await keyboard("[data-lang=ar]")
  await here("[data-lang=ar][aria-pressed=true]")
  const arabic = await node('#rfq-box[lang=ar][dir=rtl]').innerText()
  assert.match(arabic, /[\u0600-\u06ff]/)
  await inspect("arabic-draft", true)
  await keyboard("[data-lang=en]")
  await node('#rfq-box[lang=en][dir=ltr]').waitFor()

  await keyboard("[data-ctab=drift]")
  await here("[data-ctab=drift][aria-pressed=true]")
  await node("#fx-shock-slider").focus()
  for (const [key, percentage] of [["ArrowRight", 2], ["ArrowRight", 4], ["End", 100]]) {
    const response = await data("/api/planning/drift-test", () => press(key))
    await has("#drift-impact", "+" + percentage + "% jump")
    assert.ok(Number.isFinite(response.shocked_rvc_pct))
    await here("#fx-shock-slider")
    assert.equal(await node("#fx-shock-slider").getAttribute("aria-valuetext"), percentage + "%")
  }
  await inspect("drift")
  await keyboard("[data-ctab=docs]")
  await inspect("documents")
  await keyboard("[data-ctab=radar]")
  await inspect("radar")
  assert.equal(await page.locator(".btn-switch-corridor").count(), 25)
  const selected = ".queue-item.active"
  const rate = await planning(() => keyboard('[data-corridor="UAE-VN"]'))
  assert.equal(rate.verdict.corridor, "UAE-VN")
  assert.doesNotMatch(await node(selected).innerText(), /Mumbai|135,920/)
  const marketUrl = new URL(await node("#look-up").getAttribute("href"), page.url())
  assert.equal(marketUrl.searchParams.get("market"), "UAE-VN")
  assert.equal(marketUrl.searchParams.get("hs"), rate.shipment.product_hs_code)
  const held = await planning(() => click('[data-corridor="UAE-CF"]'))
  assert.equal(held.verdict.status, "HOLD_TREATY_NOT_IN_FORCE")
  assert.match(await node(selected).innerText(), /Bangui/)
  assert.match(await node(selected).innerText(), /Watchlist hold/)
  assert.doesNotMatch(await node(selected).innerText(), /AED|short/)
  assert.equal(await node(".metric-cell:nth-child(3) .metric-v").innerText(), "—")
  await has("#rail-right .action-h", held.schedule_verdict.headline)
  await has("#rail-right", held.schedule_verdict.plain_english_summary)
  assert.equal(await node(".model-note").getAttribute("open"), null)
  await inspect("watchlist", true)
  await keyboard(".model-note summary")
  await has(".model-note", held.verdict.headline)
  await inspect("historic-watchlist-assumptions")

  await planning(() => keyboard('[data-id="skincare_india"]'))
  await here('[data-id="skincare_india"][aria-current=true]')
  await open("edit")
  await page.fill("#e-product", "Updated shipment <cost sheet>")
  await page.fill("#e-fob", "720000")
  const revised = await planning(() => keyboard("#btn-save-shipment"))
  await has(selected, "Updated shipment <cost sheet>")
  const amount = revised.verdict.swap_plans[0]?.net_savings_per_shipment_aed ??
    revised.verdict.duty_at_stake_per_shipment_aed
  await has(selected, amount.toLocaleString("en-US", {maximumFractionDigits: 2}))
  assert.doesNotMatch(await node(selected).innerText(), /135,920/)
  // An edit rejected by the server must leave the last accepted shipment intact.
  await page.route("**/api/planning/run", route => route.fulfill({
    status: 422, contentType: "application/json", body: JSON.stringify({detail: "Input check rejected"}),
  }), {times: 1})
  await open("edit")
  await page.fill("#e-product", "Rejected edit")
  await keyboard("#btn-save-shipment")
  await has("#workspace-error", "Input check rejected")
  await has(selected, revised.shipment.product_name)
  await open("edit")
  assert.equal(await node("#e-product").inputValue(), revised.shipment.product_name)
  await close("#btn-open-edit")
  const original = await planning(() => keyboard("#btn-reset-orig"))
  assert.equal(original.shipment.fob_value_aed, 650000)
  await has(selected, "135,920")
  await planning(() => keyboard('[data-id="valves_australia"]'))
  await node("#rail-right [lang=ar][dir=rtl]").waitFor()
  await has(selected, "origin fact needed")
  await keyboard(".model-note summary")
  await inspect("origin-hold")
  const confirmed = await planning(() => keyboard("#btn-r-confirm-ae"), "resolve-origin")
  assert.notEqual(confirmed.verdict.status, "HOLD_MISSING_ORIGIN_FACTS")
  assert.doesNotMatch(await node(selected).innerText(), /origin fact needed/)
  await planning(() => keyboard('[data-id="chocolate_trap"]'))
  await has(selected, "Insufficient processing")
  await inspect("processing-hold")
  await planning(() => keyboard('[data-id="aluminum_india"]'))
  await has(selected, "105,700")
  await planning(() => keyboard('[data-id="carotar_audit"]'))
  await has(selected, "Origin conflict")
  await inspect("origin-conflict")

  await size(390)
  await planning(() => keyboard('[data-id="skincare_india"]'))
  await inspect("mobile-queue", true)
  await page.evaluate(() => document.querySelector("#canvas-center").scrollIntoView())
  await inspect("mobile-shipment", true)
  await keyboard(".bom-main")
  await inspect("mobile-part", true)
  await press("Escape")
  await open("agent-desk")
  const agent = page.frameLocator("#agent-desk-body iframe")
  await agent.locator("#agent-name").waitFor()
  await inspect("agent-preview")
  const menu = agent.getByRole("button", {name: /more options/i})
  await menu.focus()
  await press("Enter")
  await agent.locator("dialog[open]").waitFor()
  await press("Escape")
  await agent.locator("dialog[open]").waitFor({state: "hidden"})
  assert.equal(await node("#agent-desk-overlay").isVisible(), true)
  await menu.focus()
  await close("#btn-open-agent-desk")
  await open("agent-desk")
  await agent.locator("#agent-name").waitFor()
  await keyboard("#btn-agent-new-case")
  await inspect("agent-options")
  await close("#btn-open-agent-desk")

  await open("benchmark")
  await node(".bm-table tbody tr").waitFor()
  assert.equal(await page.locator(".bm-table tbody tr").count(), 10)
  await inspect("saved")
  const history = await data("/api/planning/rulings", () => keyboard("[data-view=rulings]"))
  await node(".ruling-record").waitFor()
  assert.equal(await page.locator(".ruling-record").count(), 6)
  assert.equal(history.archive, "b63f6c4")
  for (const record of history.cases) {
    await has("#bm-body", record.id)
    const card = page.locator(".ruling-record").filter({hasText: record.id})
    for (const key of Object.keys(record).filter(k => k.includes("status"))) {
      const observed = await card.locator('[data-outcome="' + key + '"] dd').textContent()
      assert.equal(observed, record[key].replaceAll("_", " "))
    }
  }
  assert.equal(await node('[data-outcome=effective_cepa_pct] dd').textContent(), "0%")
  await inspect("historical-rulings", true)
  const current = await data("/api/v1/rulings-validation", () => keyboard("[data-view=current]"))
  await has("#bm-body", current.passed + " of " + current.total_cases)
  assert.equal(await page.locator(".ruling-record").count(), 0)
  await inspect("current-checks")
  await keyboard("[data-view=saved]")
  await node(".bm-table").waitFor()
  await close("#btn-open-benchmark")

  await open("protocol")
  await node('#protocol-body a[href="/protocol"]').waitFor()
  await inspect("protocol")
  await keyboard("[data-ptab=rest]")
  await node('#protocol-body a[href="/docs"]').waitFor()
  await inspect("api")
  await keyboard("[data-ptab=rulepack]")
  await node('#protocol-body pre[aria-label="Planning rules"]').waitFor()
  await inspect("rules")
  await close("#btn-open-protocol")
  await open("triage")
  await node(".btn-use-hs").waitFor()
  await inspect("triage")
  await close("#btn-open-triage")
  await open("drop")
  await press("Tab")
  await here("#bom-file-input")
  await inspect("upload")
  await close("#btn-open-drop")

  await planning(() => keyboard(".btn-r-swap"), "apply-swap")
  await has("#rail-right", "Draft signature on hold")
  await inspect("signature-hold")
  await planning(() => keyboard("#confirm-code"))
  await page.fill("#draft-reviewer", "Local check")
  // Hold a second calculation open long enough to check the signing interlock.
  let unlock, entered
  const hold = new Promise(resolve => { unlock = resolve })
  const started = new Promise(resolve => { entered = resolve })
  await page.route("**/api/planning/run", async route => {
    entered()
    await hold
    await route.continue()
  }, {times: 1})
  await open("edit")
  await keyboard("#btn-save-shipment")
  await started
  try {
    assert.equal(await node("#canvas-center").getAttribute("aria-busy"), "true")
    await keyboard("#sign-draft")
    await has("#draft-result", "Wait for the planning result")
  } finally {
    unlock()
  }
  await page.locator('#canvas-center[aria-busy=true]').waitFor({state: "hidden"})
  await page.fill("#draft-reviewer", "Local check")
  await keyboard("#sign-draft")
  await has("#rail-right", "Signed planning dossier")
  await inspect("signed")
  await open("verifier")
  await keyboard("#btn-modal-verify")
  await has("#verify-banner", "SIGNATURE VALID")
  await inspect("verify")
  await page.fill("#v-dossier", "Changed after verification")
  assert.equal(await node("#verify-banner").isVisible(), false)
  await keyboard("#btn-modal-verify")
  await has("#verify-banner", "VERIFICATION FAILED")
  await inspect("invalid")
  await close("#btn-open-verifier")

  await open("drop")
  await keyboard("#btn-sample-note")
  assert.match(await node("#messy-note-input").inputValue(), /[\u0600-\u06ff]/)
  const uploaded = await planning(() => keyboard("#btn-parse-note"))
  await has(selected, uploaded.shipment.product_name)
  assert.equal(await page.locator("button.queue-item").count(), 5)
  await inspect("imported")
  await planning(() => keyboard('[data-id="skincare_india"]'))

  for (const width of [320, 768, 961, 1191, 1280]) {
    await size(width, width === 320 ? 568 : 820)
    await keyboard("[data-ctab=bom]")
    await inspect("base-" + width, false, width === 320)
    await keyboard(".bom-main")
    await inspect("cost-" + width, false, false)
    await press("Escape")
    await keyboard("[data-ctab=radar]")
    await inspect("lanes-" + width, false, width === 320)
    await keyboard("[data-ctab=docs]")
    await inspect("docs-" + width, false, false)
    await open("edit")
    await inspect("edit-" + width, false, width === 320)
    await close("#btn-open-edit")
  }

  // Force the old request to finish last. A newer selection must win in all
  // three panes even if the earlier calculation was successful.
  const run = "**/api/planning/run"
  let resume, notify
  const arrived = new Promise(resolve => { notify = resolve })
  const gate = new Promise(resolve => { resume = resolve })
  await page.route(run, async route => {
    if (route.request().postDataJSON().shipment.destination_corridor !== "UAE-AU") return route.continue()
    const response = await route.fetch()
    notify()
    await gate
    await route.fulfill({response})
  })
  await keyboard('[data-id="valves_australia"]')
  await arrived
  await planning(() => keyboard('[data-id="aluminum_india"]'))
  await data("/api/planning/run", resume)
  await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
  assert.match(await node(selected).innerText(), /105,700/)
  assert.match(await node(".hero-title").innerText(), /Aluminium/)
  assert.doesNotMatch(await node("#rail-right").innerText(), /Confirm the origin of/)
  await page.unroute(run)
  await inspect("latest-result")
  await browser.close()
})
