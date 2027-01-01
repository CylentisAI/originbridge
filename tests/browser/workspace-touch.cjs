// Exercise touch-sized controls and the scroll area in short mobile dialogs.
const assert = require("node:assert/strict")
const path = require("node:path")
const fs = require("node:fs/promises")
const engine = process.env.ENGINE || process.env.BROWSER || "chromium"
const arabic = process.env.WORKSPACE_LANG === "ar"
const origin = new URL(process.env.APP || "http://127.0.0.1:8981")
assert.ok(["localhost", "127.0.0.1", "[::1]"].includes(origin.hostname) && origin.protocol === "http:")
const check = async () => {
  const browser = await require("playwright")[engine].launch()
  const errors = [], checks = []
  try {
    for (const [width, height] of [[320, 568], [568, 320]]) {
      const context = await browser.newContext({
        baseURL: origin.origin, viewport: {width, height}, locale: arabic ? "ar-AE" : "en-GB",
        hasTouch: true, isMobile: engine !== "firefox", reducedMotion: "reduce", serviceWorkers: "block",
      })
      context.setDefaultTimeout(9500)
      await context.route("**/*", route => {
        const url = new URL(route.request().url())
        if (url.origin === origin.origin || ["blob:", "about:", "data:"].includes(url.protocol)) return route.continue()
        errors.push("external request")
        return route.abort()
      })
      const page = await context.newPage()
      page.on("pageerror", () => errors.push("page exception"))
      page.on("response", r => { if (r.status() >= 400) errors.push(r.status()) })
      await page.goto("/workspace")
      await page.locator(".queue-item").first().waitFor()
      await page.evaluate(() => document.fonts.ready)
      assert.ok(await page.evaluate(() => matchMedia("(pointer: coarse)").matches))
      const tap = s => page.locator(s).first().tap()
      const inspect = async name => {
        const result = await page.evaluate(() => {
          const root = document.querySelector("dialog[open]") || document
          const elements = [document.documentElement, ...root.querySelectorAll(
            ".rail-left,.rail-right,.canvas-center,.modal-body,.slideover-body,.modal-tabs,.modal,.modal-foot," +
            ".modal-head,.topbar,.bom-row,.bom-editor,.radar-row,.eyebrow-row,.row-gap,.stack,.conversation-start"
          )]
          const overflow = elements.filter(e => e.clientWidth && e.scrollWidth > e.clientWidth + 2)
          const target = [...root.querySelectorAll("button, a, summary")]
            .filter(e => e.offsetHeight && !e.closest(".skip-links"))
          return {
            overflow: overflow.map(e => e.className || e.tagName),
            minHeight: Math.min(...target.map(e => e.offsetHeight)),
            panelHeight: root.querySelector(".modal-body,.slideover-body")?.clientHeight,
          }
        })
        assert.deepEqual(result.overflow, [], name)
        assert.ok(result.minHeight >= 44, name + " target " + result.minHeight)
        if (await page.locator("dialog[open]").count()) assert.ok(result.panelHeight >= 58, name)
        if (!result.panelHeight) delete result.panelHeight
        checks.push({width, height, name, ...result})
      }
      assert.equal(await page.locator("html").getAttribute("lang"), "en")
      if (arabic) {
        await tap("#switch-language")
        await page.locator('html[lang="ar"][dir="rtl"]').waitFor()
      }
      await inspect("queue")
      for (const id of ["edit", "drop", "benchmark", "protocol", "triage", "verifier", "agent-desk"]) {
        await tap("#btn-open-" + id)
        if (id === "triage") await page.locator(".btn-use-hs").first().waitFor()
        if (id === "agent-desk") {
          await page.frameLocator("#agent-desk-body iframe").locator("#agent-name").waitFor()
          await tap("#btn-agent-new-case")
        }
        await inspect(id)
        if (arabic && id === "benchmark") {
          await tap("[data-view=rulings]")
          await page.locator(".ruling-record").first().waitFor()
          await inspect("history")
        }
        if (arabic && id === "drop") {
          await tap("#btn-sample-note")
          assert.match(await page.locator("#messy-note-input").inputValue(), /قيمة التصدير/)
        }
        if (arabic && id === "edit") {
          assert.equal(await page.locator("#e-fob").getAttribute("inputmode"), "decimal")
        }
        if (arabic && id === "protocol") {
          await tap("[data-ptab=rulepack]")
          await page.locator("#protocol-body pre").first().waitFor()
          await inspect("rules")
        }
        await tap('[data-close="' + id + '-overlay"]')
        await page.locator("dialog[open]").waitFor({state: "hidden"})
      }
      await tap(".bom-main")
      await inspect("edit-part")
      await tap(".btn-cancel-line")
      await tap("[data-ctab=radar]")
      await inspect("radar")
      if (arabic) {
        await tap("[data-ctab=docs]")
        await tap(".source-note summary")
        await inspect("source")
        await tap("[data-ctab=drift]")
        await inspect("drift")
        await tap("#switch-language")
        await page.locator('html[lang="en"][dir="ltr"]').waitFor()
        await inspect("english-again")
      }
      await context.close()
    }
    assert.deepEqual(errors, [])
    if (process.env.SHOTS) await fs.writeFile(path.join(process.env.SHOTS, (arabic ? "workspace-arabic-" : "workspace-") + engine + "-touch.json"), JSON.stringify(checks, null, 2))
    console.log(arabic ? "Workspace Arabic touch" : "Workspace touch", engine, "PASS", checks.length)
  } finally {
    await browser.close()
  }
}
check().catch(error => {console.error(error); process.exitCode = 1})
