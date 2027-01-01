// Standalone browser test. The form is fulfilled in memory and the helper is
// read from this checkout. No running application or network access is needed.
const path = require("node:path")
process.env.ENGINE ||= process.env.BROWSER || process.argv[2] || "chromium"
require("./journey.cjs")("workspace-numbers", async ({context, audit, assert}) => {
  const helper = path.resolve(__dirname, "../../cepa/static/numbers.js")
  const fixture = `<!doctype html><html lang="en" dir="ltr"><head>
    <meta charset="utf-8"><title>Local number entry</title></head>
    <body><main><h1>Local number entry</h1><form id="test">
      <p><label>Days <input name="days" type="number" required min="1" max="180" step="1" value="15"></label></p>
      <p><label>Price <input name="price" type="number" min="0.01" step="0.01" value="1234.50"></label></p>
      <p><label>Copy <input name="copy" type="number" min="0.01" step="any"></label></p>
      <p><label>Change <input name="delta" type="number" min="-95" max="500" step="0.1" value="-10.4"></label></p>
      <p><label>Unit <input name="step" type="number" step="0.5" value="2.25"></label></p>
      <p><label>Exchange rate <input name="fx" type="number" min="1e-9" max="1e+9" step="any" value="2.34567890123456789e-8"></label></p>
      <p><label>Fine amount <input name="fine" type="number" min="-.25" max=".50" step="any" value=".01"></label></p>
      <p><label>Localized default <input name="local" type="number" value="٣٥"></label></p>
      <p><label>Position <input name="position" type="range" min="0" max="100" value="50"></label></p>
      <p><label>Locked <input name="locked" type="number" value="18" readonly></label></p>
      <p><label>Native <input name="opt" type="number" data-native-number value="12"></label></p>
      <p data-native-number><label>Nested native <input name="nested" type="number" value="2"></label></p>
      <p><label>Code <input name="code" type="text" inputmode="numeric" value="٠٠١٢٠٣"></label></p>
      <p><label>Record <textarea name="raw" dir="auto">د.إ ١٬٠٠٠٫٥٠  //  123.00</textarea></label></p>
      <button id="submit" type="submit">Confirm</button>
      <button id="reset" type="reset">Reset</button>
    </form></main></body></html>`
  const browser = await context(860, 850)
  const page = await browser.newPage()
  await page.route("**/numeric-fixture", r => r.fulfill({status: 200, contentType: "text/html", body: fixture}))
  await page.goto("/numeric-fixture")
  const field = name => page.locator('[name="' + name + '"]')
  const value = name => field(name).inputValue()
  const attr = (name, key) => field(name).getAttribute(key)
  const valid = name => field(name).evaluate(f => f.validity.valid)
  const check = (name, expected) => field(name).evaluate((f, n) => Object.is(OriginBridgeNumbers.number(f), n), expected)
  await page.evaluate(() => {
    const form = document.querySelector("form")
    form.elements.days.value = "37"
    form.elements.price.value = "172.70"
    window.entries = []
    form.addEventListener("submit", event => {
      event.preventDefault()
      window.entries.push(Object.fromEntries(new FormData(form)))
    })
    form.addEventListener("input", event => { window.lastInput = event.target.value })
  })
  for (let i = 0; i < 2; i++) {
    await page.addScriptTag({path: helper})
    await page.evaluate(() => {
      OriginBridgeNumbers.install()
      OriginBridgeNumbers.install()
      OriginBridgeNumbers.enhance(document.querySelector("form"))
    })
  }
  assert.equal(await value("days"), "37")
  assert.equal(await value("price"), "172.70")
  assert.equal(await value("local"), "35")
  assert.equal(await attr("local", "value"), "٣٥")
  assert.equal(await attr("days", "value"), "15")
  assert.equal(await attr("fx", "aria-valuemin"), "0.000000001")
  assert.equal(await attr("fx", "aria-valuemax"), "1000000000")
  assert.equal(await attr("fx", "aria-valuenow"), "0.0000000234567890123456789")
  assert.equal(await value("fx"), "2.34567890123456789e-8")
  assert.equal(await attr("fx", "min"), "1e-9")
  assert.equal(await attr("fine", "aria-valuemin"), "-0.25")
  assert.equal(await attr("fine", "aria-valuemax"), "0.50")
  assert.equal(await attr("fine", "aria-valuenow"), "0.01")
  assert.equal(await value("fine"), ".01")
  assert.equal(await attr("days", "inputmode"), "numeric")
  assert.equal(await attr("price", "inputmode"), "decimal")
  await field("step").evaluate(f => { f.defaultValue = "2.75" })
  assert.equal(await value("step"), "2.75", "Untouched input follows its updated default")
  await field("step").evaluate(f => { f.defaultValue = "2.25" })
  assert.equal(await attr("price", "dir"), "ltr")
  assert.equal(await attr("position", "type"), "range")
  for (const name of ["opt", "nested", "locked"]) {
    assert.equal(await attr(name, "type"), "number")
    assert.equal(await attr(name, "data-ob-number"), null)
  }
  assert.equal(await field("code").evaluate(f => OriginBridgeNumbers.is(f)), false)
  assert.equal(await field("price").evaluate(f => OriginBridgeNumbers.is(f)), true)
  assert.ok(await check("copy", NaN))
  assert.deepEqual(await page.evaluate(() => [
    "", "٠٠١٢٠٣", "1,234,567.89", "١٬٢٣٤٬٥٦٧٫٨٩", "۱۲،۳۴۵٫۰۵", "−٣٫١",
    "۱.۲e۲", "١٢٬٣٤", "١٢،٣٤", "1٬200,670", "5.0.0", "١٢ ٣٤", "1e999", "AED500", "١٠/٢٠",
  ].map(OriginBridgeNumbers.parse)), [
    "", "001203", "1234567.89", "1234567.89", "12345.05", "-3.1", "1.2e2",
    null, null, null, null, null, null, null, null,
  ])
  await audit(page, "english", false)
  await field("days").fill("")
  for (const character of "١٨") await page.keyboard.insertText(character)
  assert.equal(await value("days"), "18")
  await page.keyboard.press("ArrowUp")
  assert.equal(await value("days"), "19")
  await page.keyboard.press("ArrowDown")
  assert.equal(await value("days"), "18")
  await field("price").fill("")
  for (const character of "١٬٢٣٤٬٥٦٧٫٨٩") await page.keyboard.insertText(character)
  assert.equal(await value("price"), "1234567.89")
  await field("copy").fill("\u2066١٢٣٬٤٥٦٫٧٥\u2069")
  assert.equal(await value("copy"), "123456.75")
  await field("copy").press("ArrowUp")
  assert.equal(await value("copy"), "123457.75")
  await field("copy").press("ArrowDown")
  assert.equal(await value("copy"), "123456.75")
  await field("price").fill("٦٥٠٬٠٠٠٫٢٥")
  assert.equal(await value("price"), "650000.25")
  assert.equal(await page.evaluate(() => window.lastInput), "650000.25")
  assert.ok(await check("price", 650000.25))
  await field("copy").fill("١٢٬٣٤")
  assert.equal(await valid("copy"), false)
  assert.equal(await field("copy").evaluate(f => OriginBridgeNumbers.text(f)), null)
  await page.locator("#submit").click()
  assert.equal(await page.evaluate(() => window.entries.length), 0)
  await page.evaluate(() => {
    const fields = document.querySelector("form").elements
    OriginBridgeNumbers.set(fields.copy, fields.price.value)
    document.documentElement.lang = "ar-AE"
    document.documentElement.dir = "rtl"
  })
  assert.equal(await valid("copy"), true)
  assert.equal(await value("copy"), "650000.25")
  await field("delta").fill("−۵٫۴")
  assert.ok(await check("delta", -5.4))
  await field("step").fill("2.50")
  assert.equal(await valid("step"), false, "Use the actual default value for the step base")
  await field("step").fill("٢٫٧٥")
  assert.equal(await valid("step"), true)
  await field("days").fill("١٨١")
  assert.equal(await valid("days"), false)
  assert.match(await field("days").evaluate(f => f.validationMessage), /الحد الأقصى/)
  await field("days").fill("٠")
  assert.match(await field("days").evaluate(f => f.validationMessage), /الحد الأدنى/)
  await field("days").fill("")
  assert.match(await field("days").evaluate(f => f.validationMessage), /أدخل/)
  await field("days").fill("٢٥")
  await field("days").evaluate(f => { f.max = "20" })
  assert.equal(await valid("days"), false)
  await page.evaluate(() => { document.documentElement.lang = "en" })
  assert.match(await field("days").evaluate(f => f.validationMessage), /Maximum 20/)
  await field("days").evaluate(f => { f.max = "180" })
  assert.equal(await valid("days"), true)
  await page.evaluate(() => {
    document.documentElement.lang = "ar"
    const parent = document.querySelector("form")
    parent.insertAdjacentHTML("beforeend", '<label>وزن <input name="later" type="number" min="0" step="0.001" value="0.005"></label>')
    parent.elements.locked.readOnly = false
  })
  await field("later").waitFor()
  assert.equal(await attr("later", "inputmode"), "decimal")
  assert.equal(await attr("locked", "inputmode"), "numeric")
  await field("later").fill("۳٫۰۲۱")
  await page.locator("#submit").click()
  const saved = await page.evaluate(() => window.entries[0])
  assert.equal(saved.price, "650000.25")
  assert.equal(saved.copy, "650000.25")
  assert.equal(saved.later, "3.021")
  assert.equal(saved.delta, "-5.4")
  assert.equal(saved.code, "٠٠١٢٠٣")
  assert.equal(saved.raw, "د.إ ١٬٠٠٠٫٥٠  //  123.00")
  await page.setViewportSize({width: 390, height: 844})
  await audit(page, "arabic", false)
  await field("price").fill("-٣")
  assert.equal(await valid("price"), false)
  await page.locator("#reset").click()
  await page.waitForFunction(() => document.querySelector("form").elements.local.value === "35")
  assert.equal(await value("price"), "1234.50")
  assert.equal(await valid("price"), true)
  assert.equal(await value("days"), "15")
  assert.equal(await value("local"), "35")
  assert.equal(await value("copy"), "")
  assert.equal(await value("later"), "0.005")
  await field("copy").evaluate(f => {
    f.setCustomValidity("Existing application validation")
    OriginBridgeNumbers.set(f, "٢٥")
    OriginBridgeNumbers.install()
  })
  assert.equal(await field("copy").evaluate(f => f.validationMessage), "Existing application validation")
  assert.equal(await value("copy"), "25")
  assert.equal(await attr("copy", "value"), null)
  await browser.close()
})
