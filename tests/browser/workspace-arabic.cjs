// Run in a disposable offline loopback environment with synthetic examples.
// The shared runner rejects unexpected requests and checks WCAG A/AA rules.
process.env.ENGINE ||= process.env.BROWSER || "chromium"
require("./journey.cjs")("workspace-arabic", async ({context, audit, assert, fs}) => {
  const browser = await context(1440, 900)
  const page = await browser.newPage()
  // Test the exact draft handed to Copy without touching the system clipboard.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {writeText: async value => { window.copiedDraft = value }},
    })
  })
  const node = s => page.locator(s).first()
  const press = key => page.keyboard.press(key)
  const enter = async selector => {
    await node(selector).focus()
    await press("Enter")
  }
  const has = (selector, text) => page.waitForFunction(([s, value]) =>
    document.querySelector(s)?.innerText.includes(value), [selector, text])
  const focus = selector => page.waitForFunction(s => document.activeElement.matches(s), selector)
  const open = async id => {
    await enter("#btn-open-" + id)
    await focus("#" + id + "-overlay[open] h2")
  }
  const close = async id => {
    await press("Escape")
    await page.locator("dialog[open]").waitFor({state: "hidden"})
    await focus("#btn-open-" + id)
  }
  const data = async (path, action) => {
    const [http] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname === path),
      action(),
    ])
    assert.ok(http.ok(), path + " = " + http.status())
    return http.json()
  }
  const plan = async (selector, task = "run") => {
    const result = await data("/api/planning/" + task,
      typeof selector === "function" ? selector : () => enter(selector))
    await page.locator('#canvas-center[aria-busy=true]').waitFor({state: "hidden"})
    await page.locator("#drop-overlay[open]").waitFor({state: "hidden"})
    await has(".route-label", result.verdict.corridor)
    assert.equal(await page.locator(".queue-item[aria-current=true]").count(), 1)
    return result
  }
  const language = async lang => {
    await enter("#switch-language")
    await focus("#switch-language")
    assert.equal(await node("html").getAttribute("lang"), lang)
    assert.equal(await node("html").getAttribute("dir"), lang === "ar" ? "rtl" : "ltr")
    assert.equal(new URL(page.url()).searchParams.get("lang"), lang === "ar" ? lang : null)
  }
  const inspect = async (label, photo = false, axe = true) => {
    const trouble = await page.evaluate(() => {
      const host = document.querySelector("dialog[open]") || document
      const panels = ".modal,.modal-head,.modal-foot,.modal-body,.slideover-body,.modal-tabs," +
        ".rail-left,.rail-right,.canvas-center,.bom-editor,.bom-row,.radar-row,.queue-list," +
        ".route-line,.eyebrow-row,.doc-preview,.proof-strip,.triage-search,.topbar,#model-bar,.doc-card"
      const failures = [...host.querySelectorAll(panels)]
        .filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 2)
        .map(n => [n.className, n.clientWidth, n.scrollWidth])
      if (/\[object Object\]|\bundefined\b|\bNaN\b/.test((host.body || host).innerText)) failures.push("missing value")
      for (const el of host.querySelectorAll("button, [aria-label], textarea[placeholder]")) {
        if (!el.offsetHeight || el.closest("[lang=en]")) continue
        const text = el.getAttribute("aria-label") || el.getAttribute("placeholder") || el.innerText
        if (/[a-z]{4}/i.test(text) && !/[ء-ي]/.test(text)) failures.push(["unlabelled", el.id || el.className])
      }
      return failures
    })
    assert.deepEqual(trouble, [], label)
    await audit(page, label, photo, axe)
  }
  const download = async selector => {
    const [file] = await Promise.all([page.waitForEvent("download"), enter(selector)])
    return fs.readFile(await file.path(), "utf8")
  }
  const hold = async route => {
    let unlock, signal
    const pending = new Promise(resolve => { unlock = resolve })
    const entered = new Promise(resolve => { signal = resolve })
    await page.route(route, async request => {
      signal()
      await pending
      await request.continue()
    }, {times: 1})
    return {entered, unlock}
  }

  // English stays the default, including when the language changes in place.
  const active = ".queue-item.active"
  const serum = '[data-id="skincare_india"]'
  const posts = []
  page.on("request", r => { if (r.method() === "POST") posts.push(new URL(r.url()).pathname) })
  await page.goto("/workspace?test=1#canvas-center")
  await has("#rail-right", "CAPACO")
  const draft = await node("#rfq-box").textContent()
  const count = posts.length
  assert.equal(await node("html").getAttribute("lang"), "en")
  await language("ar")
  assert.equal(posts.length, count)
  assert.equal(new URL(page.url()).hash, "#canvas-center")
  assert.equal(new URL(page.url()).searchParams.get("test"), "1")
  await has("h1", "مصل")
  await has(active, "مومباي")
  await has(active, "135,920")
  await has(active, "4.03")
  assert.equal(await page.locator("#e-corridor option").count(), 26)
  assert.equal(await page.locator('#model-bar a[href*="lang=ar"]').count(), 4)
  assert.ok((await node('#model-bar a[href*="#suppliers"]').getAttribute("href")).startsWith("/markets?"))
  await page.evaluate(() => scrollTo(0, 0))
  await inspect("desktop", true)
  const geometry = await page.evaluate(() => {
    const box = s => document.querySelector(s).getBoundingClientRect()
    return {
      right: box(".rail-left").left >= box(".canvas-center").right - 2,
      left: box(".rail-right").right <= box(".canvas-center").left + 2,
      pin: (box(".bar-track").right - box(".cutoff-pin").right) / box(".bar-track").width,
      bar: (box(".bar-track").right - box(".bar-seg-uae").left) / box(".bar-track").width,
    }
  })
  assert.ok(geometry.left && geometry.right)
  assert.ok(Math.abs(geometry.pin - 0.35) < 0.01, "35% reference from the right")
  assert.ok(Math.abs(geometry.bar - 0.3097) < 0.01, "30.97% fill from the right")
  const ar = await node('#rfq-box[dir=rtl][lang=ar]').textContent()
  assert.match(ar, /طلب عرض سعر/)
  await enter("#btn-copy-rfq")
  assert.ok(await page.evaluate(value => window.copiedDraft === value, ar))
  await enter("[data-lang=en]")
  assert.ok(await node('#rfq-box[dir=ltr][lang=en]').textContent() === draft)
  await language("en")
  await language("ar")
  assert.ok(await node("#rfq-box").textContent() === draft, "Explicit draft language retained")
  await enter("[data-lang=ar]")

  await open("edit")
  await inspect("editor", true)
  const prices = await Promise.all(["#e-fob", "#e-exw"].map(s => node(s).boundingBox()))
  assert.ok(Math.abs(prices[0].y - prices[1].y) < 2, "align paired price fields")
  await page.fill("#e-annual", "١٫٥")
  await enter("#btn-save-shipment")
  await focus("#e-annual:invalid")
  assert.match(await node("#e-annual").evaluate(el => el.validationMessage), /صحيح/)
  await page.fill("#e-annual", "٢٤")
  await press("ArrowUp")
  assert.equal(await node("#e-annual").inputValue(), "25")
  await page.fill("#e-fob", "١٢٬٣٤")
  await enter("#btn-save-shipment")
  await focus("#e-fob:invalid")
  await has(".route-label", "650,000")
  await page.fill("#e-fob", "٧٢٠٬٠٠٠٫٢٥")
  await page.fill("#e-exw", "۶۲۰۰۰۰")
  await page.fill("#e-hs", "٣٣٠٤٫٩٩")
  await page.fill("#e-product", "مصل تجريبي <بيانات>")
  const edited = (await plan("#btn-save-shipment")).shipment
  assert.equal(edited.product_name, "مصل تجريبي <بيانات>")
  assert.equal(edited.annual_shipments, 25)
  assert.equal(edited.fob_value_aed, 720000.25)
  assert.equal(edited.ex_works_value_aed, 620000)
  assert.equal(edited.product_hs_code, "3304.99")
  await has(active, edited.product_name)
  await plan("#btn-reset-orig")
  await has(active, "135,920")
  await enter("#btn-add-line")
  await focus('[name="ed-desc"]')
  await page.fill('[name="ed-desc"]', "زجاجة <100 مل>")
  await page.fill('[name="ed-hs"]', "٣٩٢٣٫٣٠")
  await page.fill('[name="ed-cost"]', "٢٬٣٠٠٫٧٥")
  await inspect("part")
  await language("en")
  assert.equal(await node('[name="ed-cost"]').inputValue(), "2300.75")
  await language("ar")
  assert.equal(await node('[name="ed-desc"]').inputValue(), "زجاجة <100 مل>")
  const parts = (await plan(".btn-save-line")).shipment.bom_lines
  assert.equal(parts.length, 6)
  assert.equal(parts.at(-1).description, "زجاجة <100 مل>")
  assert.equal(parts.at(-1).cost_aed, 2300.75)
  assert.equal(parts.at(-1).hs_code, "3923.30")
  await plan("#btn-reset-orig")

  // Exercise a delayed calculation through a mid-request language change.
  await enter("[data-ctab=drift]")
  const drift = await hold("**/api/planning/drift-test")
  await node("#fx-shock-slider").focus()
  await press("End")
  await drift.entered
  try {
    await has("#drift-impact", "جارٍ")
    await language("en")
    await has("#drift-impact", "Checking")
  } finally {
    drift.unlock()
  }
  await has("#drift-impact", "+100% jump")
  await language("ar")
  await has("#drift-impact", "+100%")
  await node("#fx-shock-slider").focus()
  const zero = await data("/api/planning/drift-test", () => press("Home"))
  assert.ok(Number.isFinite(zero.shocked_rvc_pct))
  await has("#drift-impact", "+0%")
  assert.equal(await node("#fx-shock-slider").getAttribute("aria-valuetext"), "0%")
  await inspect("drift")
  const renewed = await plan(".btn-renew-decl")
  assert.ok(renewed.shipment.bom_lines.some(b => b.declaration_expiry_date))
  await plan("#btn-reset-orig")
  await enter("[data-ctab=docs]")
  await enter("#canvas-center .source-note summary")
  const evidence = await node("#canvas-center .source-note .original-text").textContent()
  assert.match(evidence, /[A-Za-z]{3}/)
  await has("#canvas-center", "المستند")
  await inspect("documents", true)
  await enter("[data-ctab=radar]")
  assert.equal(await page.locator(".btn-switch-corridor").count(), 25)
  await inspect("radar")
  const vn = await plan('[data-corridor="UAE-VN"]')
  assert.equal(vn.verdict.corridor, "UAE-VN")
  const link = new URL(await node("#look-up").getAttribute("href"), page.url())
  assert.equal(link.searchParams.get("lang"), "ar")
  assert.equal(link.searchParams.get("market"), "UAE-VN")
  assert.equal(link.searchParams.get("hs"), vn.shipment.product_hs_code)
  const pending = await plan('[data-corridor="UAE-CF"]')
  await has(active, "بانغي")
  assert.doesNotMatch(await node(active).innerText(), /مومباي|135,920/)
  assert.equal(await node(".metric-cell:nth-child(3) .metric-v").innerText(), "—")
  await enter(".model-note summary")
  await has(".model-note", pending.verdict.headline)
  await language("en")
  await language("ar")
  assert.equal(await node(".model-note").getAttribute("open"), "")
  await inspect("watchlist")
  const australia = await plan('[data-id="valves_australia"]')
  assert.equal(australia.verdict.status, "HOLD_MISSING_ORIGIN_FACTS")
  await has("#rail-right", "في أي بلد")
  await inspect("origin-question")
  const confirmed = await plan("#btn-r-confirm-ae", "resolve-origin")
  assert.notEqual(confirmed.verdict.status, "HOLD_MISSING_ORIGIN_FACTS")
  await plan('[data-id="chocolate_trap"]')
  await has(active, "تصنيع")
  await inspect("processing")
  await plan('[data-id="aluminum_india"]')
  await has(active, "105,700")
  const contradiction = await plan('[data-id="carotar_audit"]')
  await has(active, "تعارض")
  await has(".diff-box", contradiction.verdict.contradictions[0].evidence_excerpt)
  await inspect("conflict")
  await plan(serum)

  await open("triage")
  await node(".btn-use-hs").waitFor()
  await page.fill("#triage-query", "إطارات ألمنيوم")
  const results = await data("/api/planning/triage-hs", () => enter("#btn-run-triage"))
  assert.ok(results.candidates.some(c => c.hs8 === "7610.10.00"))
  const useCode = '.btn-use-hs[data-hs="7610.10.00"]'
  await node(useCode).waitFor()
  await has("#triage-results", "ألمنيوم")
  await enter("#triage-results .source-note summary")
  assert.ok((await node("#triage-results .source-note").innerText()).includes(results.candidates[0].title))
  await inspect("triage")
  const triaged = await plan(useCode)
  assert.equal(triaged.shipment.product_hs_code.replaceAll(".", ""), "76101000")
  await plan("#btn-reset-orig")
  await open("triage")
  await node(".btn-use-hs").waitFor()
  for (const chip of await page.locator(".triage-chip").all()) {
    const result = await data("/api/planning/triage-hs", () => chip.click())
    assert.ok(result.candidates.length, await chip.textContent())
    await has("#triage-results", result.candidates[0].hs8)
  }
  await page.fill("#triage-query", "صنف لا يرد في الدليل")
  await enter("#btn-run-triage")
  await has("#triage-results", "لا يوجد تطابق")
  await close("triage")

  await page.setViewportSize({width: 390, height: 844})
  await page.goto("/workspace?lang=ar")
  await has("#rail-right", "CAPACO")
  await inspect("mobile", true)
  await press("Tab")
  await focus('.skip-links a[href="#canvas-center"]')
  await press("Enter")
  await focus("#canvas-center")
  await press("Tab")
  await focus("#btn-open-edit")
  await page.evaluate(() => document.getElementById("canvas-center").scrollIntoView())
  await inspect("mobile-shipment", true)
  await open("benchmark")
  await node(".bm-table tbody tr").waitFor()
  assert.equal(await page.locator(".bm-table tbody tr").count(), 10)
  await inspect("saved-results")
  const history = await data("/api/planning/rulings", () => enter("[data-view=rulings]"))
  await node(".ruling-record").waitFor()
  assert.equal(await page.locator(".ruling-record").count(), 6)
  assert.equal(history.archive, "b63f6c4")
  for (const [i, record] of history.cases.entries()) {
    const card = page.locator(".ruling-record").nth(i)
    assert.equal(await card.locator('h3[lang="en"][dir="ltr"]').innerText(), record.case_name)
    assert.ok((await card.innerText()).includes(record.forum_and_citation))
    for (const key of Object.keys(record).filter(k => k.includes("status"))) {
      const value = card.locator('[data-outcome="' + key + '"] dd bdi')
      assert.equal(await value.getAttribute("dir"), "ltr")
      assert.equal(await value.textContent(), record[key].replaceAll("_", " "))
    }
  }
  await inspect("historic-records", true)
  const current = await data("/api/v1/rulings-validation", () => enter("[data-view=current]"))
  await has("#bm-body", current.passed + " من " + current.total_cases)
  await inspect("current-results")
  await close("benchmark")
  await open("protocol")
  await node('#protocol-body a[href="/protocol?lang=ar"]').waitFor()
  const config = JSON.parse(await node('#protocol-body pre[dir="ltr"]').textContent())
  const address = new URL(Object.values(config.mcpServers)[0].url)
  assert.equal(address.origin, new URL(page.url()).origin)
  assert.equal(address.pathname, "/mcp")
  await inspect("connection")
  await enter("[data-ptab=rest]")
  await node('#protocol-body a[href="/docs"]').waitFor()
  await inspect("api")
  await enter("[data-ptab=rulepack]")
  await node('#protocol-body pre[aria-label="قواعد التخطيط"]').waitFor()
  assert.ok(JSON.parse(await node("#protocol-body pre").textContent()).rulepack_sha256)
  await inspect("rules")
  await close("protocol")

  // Carry a pending authorisation safely through both interface languages.
  await plan(".btn-r-swap", "apply-swap")
  await node("#confirm-code").waitFor()
  await inspect("signature-hold")
  await plan("#confirm-code")
  await enter("#sign-draft")
  await has("#draft-result", "أدخل اسم المراجع")
  const reviewer = "ليلى · تمرين محلي"
  await page.fill("#draft-reviewer", reviewer)
  const signing = await hold("**/mcp")
  await enter("#sign-draft")
  await signing.entered
  try {
    await language("en")
    assert.equal(await node("#draft-reviewer").inputValue(), reviewer)
    assert.ok(await node("#sign-draft").isDisabled())
    await language("ar")
    assert.ok(await node("#sign-draft").isDisabled())
  } finally {
    signing.unlock()
  }
  await has("#rail-right", "ملف التخطيط الموقّع")
  await inspect("signed")
  const signed = await node('pre[aria-labelledby="signed-language"]').textContent()
  const dossier = await download("#btn-dl-dossier")
  assert.ok(dossier === signed, "Signed dossier bytes match the preview")
  const bundle = await download("#btn-dl-receipt")
  const key = await download("#btn-dl-key")
  assert.ok(key === JSON.parse(bundle).public_key_hex)
  const reference = "إقرار-المورّد-٤٥.pdf"
  await page.fill("#vault-decl-ref", reference)
  await language("en")
  assert.ok(signed === await node('pre[aria-label="Planning dossier preview"]').textContent())
  assert.ok(dossier === await download("#btn-dl-dossier"))
  assert.ok(bundle === await download("#btn-dl-receipt"))
  await language("ar")
  assert.equal(await node("#vault-decl-ref").inputValue(), reference)
  const vault = await download("#btn-dl-vault")
  assert.ok(JSON.stringify(JSON.parse(vault)).includes(reference))
  await enter("#btn-inline-tamper")
  await has(".proof-strip", "رُفض التوقيع")
  await inspect("tamper")
  await enter("#btn-inline-tamper")
  await has(".proof-strip", "النص الأصلي")
  await open("verifier")
  assert.ok((await node("#v-dossier").inputValue()).replaceAll("\r", "") === signed.replaceAll("\r", ""))
  await enter("#btn-modal-verify")
  await has("#verify-banner", "التوقيع صحيح")
  await inspect("verified")
  await enter("#btn-modal-tamper")
  await has("#verify-banner", "فشل التحقق")
  await node("#verify-banner [lang=en][dir=ltr]").waitFor()
  await inspect("changed")
  await page.fill("#v-dossier", signed)
  assert.equal(await node("#verify-banner").isVisible(), false)
  await page.fill("#v-receipt", "{")
  await enter("#btn-modal-verify")
  await has("#verify-banner", "غير صالحة")
  await close("verifier")

  // An invalid message must not silently replace the last accepted example.
  await open("drop")
  await enter("#btn-parse-note")
  await has(".dialog-alert", "الصق رسالة الشحن")
  await page.fill("#messy-note-input", "مادة خام من فرنسا HS ٢٩٣٦٩٠ بعملة الدرهم ١٢٠٠")
  await enter("#btn-parse-note")
  await has(".dialog-alert", "قيمة التصدير")
  await node("#btn-parse-note:enabled").waitFor()
  await node("#bom-file-input").setInputFiles({
    name: "missing.txt", mimeType: "text/plain",
    buffer: Buffer.from("قيمة التصدير ١٠٠٠٠ درهم\nعبوات من دبي ١٢٣ درهم", "utf8"),
  })
  await has("#upload-feedback", "بلد الوجهة")
  assert.equal(await page.locator(".queue-item").count(), 5)
  await enter("#btn-sample-note")
  assert.equal(await node("#upload-feedback").isVisible(), false)
  const example = await node("#messy-note-input").inputValue()
  assert.match(example, /شحنة مصل/)
  assert.match(example, /٥٨٠٬٠٠٠ درهم/)
  assert.doesNotMatch(example, /Exporting/)
  assert.match(await node("#messy-note-input").evaluate(el => getComputedStyle(el).fontFamily), /Noto/)
  await inspect("paste", true)
  const incoming = (await plan("#btn-parse-note")).shipment
  assert.equal(incoming.product_hs_code, "33049990")
  assert.equal(incoming.destination_corridor, "UAE-IN")
  assert.equal(incoming.fob_value_aed, 580000)
  assert.deepEqual(incoming.bom_lines.map(b => b.cost_aed), [195000,135000,62000,48000])
  assert.ok(incoming.bom_lines.every(l => !l.origin_verified))
  await has(active, "شحنة تصدير")
  assert.equal(await page.locator(".queue-item").count(), 6)
  await inspect("pasted")
  await open("drop")
  const upload = () => node("#bom-file-input").setInputFiles({
    name: "note-ar.txt", mimeType: "text/plain", buffer: Buffer.from(example, "utf8"),
  })
  const sheet = (await plan(upload)).shipment
  assert.equal(sheet.product_hs_code, incoming.product_hs_code)
  assert.equal(sheet.fob_value_aed, incoming.fob_value_aed)
  assert.deepEqual(sheet.bom_lines, incoming.bom_lines)
  await plan(serum)

  await open("agent-desk")
  const agent = page.frameLocator("#agent-desk-body iframe")
  await agent.locator("#agent-name").waitFor()
  await agent.locator('html[lang=ar][dir=rtl]').waitFor()
  const menu = agent.getByRole("button", {name: "خيارات إضافية"})
  await menu.focus()
  await press("Enter")
  await agent.locator("dialog[open]").waitFor()
  await press("Escape")
  await agent.locator("dialog[open]").waitFor({state: "hidden"})
  assert.equal(await node("#agent-desk-overlay").isVisible(), true)
  await menu.focus()
  await close("agent-desk")
  await open("agent-desk")
  await agent.locator("#agent-name").waitFor()
  await enter("#btn-agent-new-case")
  await page.fill("#days", "١٨١")
  await enter("[data-work=current]")
  await focus("#days:invalid")
  await page.fill("#days", "١٥")
  await inspect("agent-options")
  const created = await data("/api/cases", () => enter("[data-work=current]"))
  assert.ok(created.case_id)
  await agent.locator('html[lang=ar][dir=rtl] #agent-name').waitFor()
  await enter("#btn-agent-new-case")
  const exercise = await data("/api/cases/chat/message", () => enter("[data-work=practice]"))
  assert.ok(exercise.active)
  await agent.locator('html[lang=ar][dir=rtl] #agent-name').waitFor()
  await enter("#btn-agent-new-case")
  const named = await data("/api/cases/chat/message", () => enter("[data-work=named]"))
  assert.ok(named.active)
  await agent.locator('html[lang=ar][dir=rtl] #agent-name').waitFor()
  await close("agent-desk")

  for (const width of [320, 768, 961, 1191, 1280]) {
    await page.setViewportSize({width, height: width === 320 ? 568 : 820})
    for (const tab of ["bom", "radar", "docs", "drift"]) {
      await enter("[data-ctab=" + tab + "]")
      await inspect(tab + "-" + width, false, width === 320)
    }
    await open("edit")
    await inspect("editor-" + width, false, width === 320)
    await close("edit")
  }
  await language("en")
  await has("h1", "Desert Botanical")
  await browser.close()
})
