/* Numeric entry for Arabic and English forms.
 *
 * Call OriginBridgeNumbers.install() once. New number inputs are observed.
 * enhance(root) is synchronous for a freshly rendered subtree. Use is(field)
 * for type checks, number(field) for valueAsNumber, and set(field, value)
 * for programmatic edits or copies. User input, change and form submission
 * expose canonical decimal strings through .value. An unfinished or malformed
 * value stays visible and invalid. data-native-number opts out before setup.
 *
 * Browsers can strip Arabic-Indic digits from a number input before even
 * firing beforeinput. Keep the labelled input, its ID, name and default, but
 * use a text editor with a numeric keyboard and a native validation probe.
 */
(() => {
  "use strict"
  if (globalThis.OriginBridgeNumbers) return
  const fields = 'input[type="number"],input[data-ob-number]'
  const limits = ["min", "max", "step", "required"]
  const editors = new WeakMap()
  let watching = false

  const is = field => Boolean(field?.matches?.(fields))
  const latinDigits = value => String(value)
    .replace(/[٠-٩۰-۹]/g, digit => String(digit.charCodeAt(0) & 15))
    .replaceAll("٫", ".")
  const plain = value => latinDigits(value).replaceAll("−", "-")
  function parse(value) {
    const raw = plain(value).trim().replace(/^[\u061c\u200e\u200f\u2066-\u2068]+|[\u061c\u200e\u200f\u2069]+$/g, "")
    if (!raw) return ""
    // Accept only complete groups of three using a single separator.
    // A comma cannot silently turn ١٢،٣٤ into 1234.
    const valid = /^-?(?:(?:[0-9]{1,3}([,٬،])[0-9]{3}(?:\1[0-9]{3})*|[0-9]+)(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/
    if (!valid.test(raw)) return null
    const result = raw.replace(/[,٬،]/g, "")
    return Number.isFinite(Number(result)) ? result : null
  }
  const text = field => parse(field.value)
  function number(field) {
    const value = text(field)
    return value ? Number(value) : NaN
  }

  function message(field, probe, value) {
    const lang = field.closest("[lang]")?.lang || document.documentElement.lang
    const arabic = lang ? /^ar(?:-|$)/i.test(lang) : document.documentElement.dir === "rtl"
    const v = probe.validity
    if (value === null || (value && !probe.value)) {
      return arabic ? "أدخل رقماً مثل ١٢٣٤٫٥٠ أو 1234.50." : "Enter a number, for example 1234.50."
    }
    if (v.valueMissing) return arabic ? "أدخل قيمة لهذا الحقل." : "A value is required."
    if (v.rangeUnderflow) return arabic ? "الحد الأدنى \u2066" + probe.min + "\u2069" : "Minimum " + probe.min
    if (v.rangeOverflow) return arabic ? "الحد الأقصى \u2066" + probe.max + "\u2069" : "Maximum " + probe.max
    if (v.stepMismatch) {
      const step = probe.step || "1"
      if (step === "1") return arabic ? "أدخل عدداً صحيحاً." : "Enter a whole number."
      return arabic ? "استخدم زيادة مقدارها \u2066" + step + "\u2069." : "Use increments of " + step + "."
    }
    return ""
  }

  function rewrite(field, value) {
    if (field.value === value) return
    const old = field.value
    const cursor = field.selectionStart
    const end = field.selectionEnd
    field.value = value
    if (cursor !== null && document.activeElement === field) {
      const offset = n => old.length === value.length ? n : old.slice(0, n).replace(/[,٬،\s]/g, "").length
      field.setSelectionRange(offset(cursor), offset(end))
    }
  }

  // ARIA decimal attributes require a leading digit and no exponent.
  // Shift the decimal point as text so exact input digits stay intact.
  function ariaDecimal(value) {
    const digits = /^(-?)([0-9]*)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$/.exec(value)
    if (!digits || (!digits[2] && !digits[3])) return ""
    const [, sign, whole, fraction = "", exponent = "0"] = digits
    const shift = Number(exponent)
    if (!Number.isSafeInteger(shift) || Math.abs(shift) > 1024) return ""
    const all = whole + fraction
    const at = whole.length + shift
    if (at <= 0) return sign + "0." + "0".repeat(-at) + all
    if (at >= all.length) return sign + all + "0".repeat(at - all.length)
    return sign + all.slice(0, at) + "." + all.slice(at)
  }

  function validate(field) {
    const editor = editors.get(field)
    if (!editor || field.readOnly) return
    const {probe} = editor
    const value = text(field)
    if (value && /[,٬،]/.test(field.value)) editor.grouped = {raw: plain(field.value), value}
    else if (editor.grouped?.value !== field.value) editor.grouped = null
    rewrite(field, value ?? plain(field.value))
    for (const key of limits) {
      if (field.hasAttribute(key)) probe.setAttribute(key, field.getAttribute(key))
      else probe.removeAttribute(key)
    }
    // The default value is the native step base when min is absent.
    probe.defaultValue = parse(field.defaultValue) || ""
    probe.value = value ?? ""
    if (!editor.mode) {
      const step = Number(probe.step || "1")
      field.inputMode = Number.isInteger(step) && step > 0 ? "numeric" : "decimal"
    }
    if (field.getAttribute("role") === "spinbutton") {
      for (const [attr, val] of [["aria-valuenow", probe.value], ["aria-valuemin", probe.min], ["aria-valuemax", probe.max]]) {
        const decimal = ariaDecimal(val)
        if (decimal) field.setAttribute(attr, decimal)
        else field.removeAttribute(attr)
      }
    }
    // Leave application-specific errors intact.
    if (!field.validity.customError || field.validationMessage === editor.error) {
      editor.error = message(field, probe, value)
      field.setCustomValidity(editor.error)
    }
  }

  function prepare(field) {
    if (field.readOnly || field.closest("[data-native-number]")) return
    if (!editors.has(field)) {
      const probe = document.createElement("input")
      probe.type = "number"
      editors.set(field, {probe, mode: field.inputMode, error: ""})
      const current = field.value
      const initial = field.defaultValue
      field.type = "text"
      field.dataset.obNumber = ""
      if (!field.hasAttribute("dir")) field.dir = "ltr"
      if (!field.hasAttribute("role")) field.setAttribute("role", "spinbutton")
      // A native editor may already have discarded a localized HTML default.
      const visible = current || (/[٠-٩۰-۹٫٬،,−]/.test(initial) ? initial : "")
      if (visible !== field.value) field.value = visible
    }
    validate(field)
  }

  function enhance(root = document) {
    if (is(root)) prepare(root)
    root.querySelectorAll?.(fields).forEach(prepare)
  }
  function set(field, value) {
    if (is(field)) prepare(field)
    field.value = value ?? ""
    validate(field)
  }

  function input(event) {
    const field = event.target
    if (event.isComposing || !is(field)) return
    // Once a complete group is canonicalized, a second typed separator
    // continues the same grouping instead of starting a malformed new number.
    const previous = editors.get(field)?.grouped
    if (previous && /^[,٬،]$/.test(event.data) && field.value === previous.value + event.data) {
      field.value = previous.raw + event.data
    }
    prepare(field)
  }

  function keyboard(event) {
    const field = event.target
    if (event.key === "Enter" && field.form) enhance(field.form)
    const editor = editors.get(field)
    if (!editor || field.readOnly || event.isComposing || event.defaultPrevented) return
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return
    event.preventDefault()
    validate(field)
    const probe = editor.probe
    if (field.value && !probe.value) return
    if (probe.step === "any") {
      // Move one whole unit from this price. A 0.01 lower bound must not
      // snap e.g. 120.75 to 121.01 or even 120.01 when pressing Up.
      probe.step = "1"
      probe.removeAttribute("min")
      probe.removeAttribute("max")
      probe.defaultValue = probe.value || "0"
    }
    if (event.key === "ArrowUp") probe.stepUp()
    else probe.stepDown()
    if (field.min && probe.valueAsNumber < Number(field.min)) probe.value = field.min
    if (field.max && probe.valueAsNumber > Number(field.max)) probe.value = field.max
    if (field.value === probe.value) return
    set(field, probe.value)
    field.dispatchEvent(new Event("input", {bubbles: true}))
    field.dispatchEvent(new Event("change", {bubbles: true}))
  }

  function install() {
    if (watching) return enhance()
    watching = true
    for (const name of ["input", "change", "compositionend"]) document.addEventListener(name, input, true)
    document.addEventListener("keydown", keyboard, true)
    document.addEventListener("click", event => {
      const submitter = event.target.closest?.("button,input")
      if (submitter?.type === "submit" && submitter.form) enhance(submitter.form)
    }, true)
    document.addEventListener("submit", event => enhance(event.target), true)
    // Reset is cancellable. Browsers may run microtasks before performing
    // the default action, so refresh once that action has completed.
    document.addEventListener("reset", event => {
      if (event.defaultPrevented) return
      for (const field of event.target.querySelectorAll(fields)) {
        const editor = editors.get(field)
        if (editor?.error && field.validationMessage === editor.error) field.setCustomValidity("")
      }
      setTimeout(() => enhance(event.target), 0)
    })
    new MutationObserver(records => {
      for (const record of records) {
        if (record.type === "attributes") enhance(record.target)
        else for (const node of record.addedNodes) {
          if (node.nodeType === Node.ELEMENT_NODE) enhance(node)
        }
      }
    }).observe(document, {
      subtree: true, childList: true, attributes: true,
      attributeFilter: [...limits, "readonly", "lang", "dir", "value", "type"],
    })
    enhance()
  }

  globalThis.OriginBridgeNumbers = Object.freeze({install, enhance, is, parse, text, number, set, latinDigits})
})()
