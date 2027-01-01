/* OriginBridge v2 — Flexport × Ramp × Linear × Stripe Interactive Client */
const {
  isArabic, tr, token, localPath, marketLabel, cityLabel, locationLabel, sampleLabel,
  localStatus, explanation, docLabel, issueLabel, issueAction, filingLabel,
  latinDigits, numberText, numberEditors, feedback,
} = workspaceLanguage

const state = {
  health: null,
  scenarios: [],
  treaties: [],
  signedPending: [],
  activeId: null,
  originalShipment: null,
  shipment: null,
  result: null,
  centerTab: "bom",
  fxShockPct: 0,
  pendingDrift: null,
  signing: null,
  liveDrift: null,
  editingLineIdx: null,
  pendingLine: null,
  rfqLang: isArabic() ? "ar" : "en",
  rfqChosen: false,
  inlineTampered: false,
  protocolTab: "mcp",
  lastSignedBundle: null,
  benchmark: null,
  rulepack: null,
  activeCase: null,
  agentLang: "en",
};

const CORRIDOR_PORTS = {
  "UAE-IN": { destCode: "IN · BOM", destPort: "Mumbai (Nhava Sheva)" },
  "UAE-AU": { destCode: "AU · SYD", destPort: "Sydney (Port Botany)" },
  "UAE-TR": { destCode: "TR · IST", destPort: "Istanbul (Ambarli)" },
  "UAE-ID": { destCode: "ID · JKT", destPort: "Jakarta (Tanjung Priok)" },
};

// Only display names are editorial. Every figure and status comes from a run.
const SAMPLE_NAMES = {
  skincare_india: "Skincare Serum",
  valves_australia: "HVAC Valves",
  carotar_audit: "Night Serum (Audit)",
  chocolate_trap: "Artisan Chocolate",
  aluminum_india: "Aluminium Frames",
};

const FILING_LABELS = {
  portal: "Customs Portal",
  agreement_code: "Treaty / Notice",
  origin_country: "Origin Country",
  proof_document: "Proof Document",
  ics_preference_rule: "ICS Preference Rule",
  tariff_preference_code: "Tariff Code",
  export_origin_country: "Origin Country",
};
const formatFilingKey = (k) => FILING_LABELS[k] || k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

const decimal = n => Number(n).toLocaleString("en-US", {maximumFractionDigits: 2})
const fmtAED = n => n == null ? "—" : tr(`AED ${decimal(n)}`, `${token(decimal(n))} د.إ`);
const fmtPct = n => n == null ? "—" : token(`${decimal(n)}%`);
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// Translate only the supplied example labels, never free-form shipment data.
const displayName = text => state.activeId ? sampleLabel(text) : workspaceLanguage.importLabel(text)

/* --- Init --- */
function warn(message) {
  const dialog = document.querySelector("dialog[open] .modal-head")
  let alert = document.getElementById("workspace-error")
  const local = document.querySelector(".dialog-alert")
  local?.remove()
  if (dialog && message) {
    alert = document.createElement("p")
    alert.className = "verify-fail dialog-alert"
    alert.setAttribute("role", "alert")
    dialog.after(alert)
  }
  alert.textContent = feedback(message) || ""
  alert.hidden=!message
  clearTimeout(warn.timer)
  if(message) warn.timer=setTimeout(()=>warn(''),11000)
}
async function safeFetch(path,init) {
  const r=await fetch(path,init)
  if(!r.ok){
    const content=await r.json().catch(()=>({}))
    const reason=typeof content.detail==='string'?content.detail:content.detail?.[0]?.msg
    throw Error(reason||'Check the shipment details and try again.')
  }
  warn('')
  return r
}
window.addEventListener('unhandledrejection',e=>{
  warn(e.reason?.message || 'This action did not complete. Recheck the input.')
})
async function rpcTool(name,args) {
  const r=await safeFetch('/mcp',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})})
  const msg=await r.json()
  if(msg.error) throw Error(msg.error.message)
  return msg.result.structuredContent
}
function planning(shipment, action = "run", options = {}) {
  return safeFetch("/api/planning/" + action, {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({shipment, ...options}),
  }).then(r => r.json())
}
function marketPath(shipment) {
  const date = shipment.expected_import_date || shipment.expected_shipment_date || shipment.assessment_date
  return localPath("/markets?market=" + encodeURIComponent(shipment.destination_corridor)
    + "&hs=" + encodeURIComponent(shipment.product_hs_code) + (date ? "&date=" + encodeURIComponent(date) : ""))
}

function updateScreen(data) {
  const view=data.schedule_verdict
  document.getElementById("screen-summary").textContent = view
    ? "· " + localStatus(view) + tr(". Check rates before pricing.", ". تحقّق من الرسوم قبل التسعير.")
    : tr("· Check rates and evidence.", "· راجع الرسوم والأدلة.")
  document.getElementById("look-up").href = marketPath(data.shipment)
}
let edition=0
async function init() {
  const [health, scenRes, bmRes, trRes] = await Promise.all([
    fetch("/api/health").then((r) => r.json()),
    safeFetch("/api/planning/scenarios").then((r) => r.json()),
    safeFetch("/api/planning/benchmark").then((r) => r.json()),
    fetch("/api/treaties").then((r) => r.json()),
  ]);
  state.treaties = trRes.treaties || [];
  state.signedPending = trRes.signed_pending || [];
  [...state.treaties, ...state.signedPending].forEach((t) => {
    CORRIDOR_PORTS[t.corridor] = {
      destCode: `${t.partner_country} · ${t.dest_code || t.partner_country}`,
      destPort: t.dest_city || t.partner_name,
      market: t.partner_name,
    };
  });
  state.health = health
  if (bmRes.available) state.benchmark = bmRes
  refreshHeader()

  state.scenarios = scenRes.scenarios.map(({id, shipment, title, badge, summary})=>({
    id, shipment, original_brief:{title, badge, summary, archive:scenRes.archive}
  }));
  // Snapshot the pristine examples for the inactive rows. A failed example
  // stays selectable for a retry. No exporter data enters this set.
  const examples = await Promise.allSettled(state.scenarios.map(s => planning(s.shipment)))
  state.scenarios.forEach((s, i) => { s.preview = examples[i].value })
  if (edition || !state.scenarios.length) return renderQueue()
  const first = state.scenarios[0]
  if (!first.preview) {
    renderQueue()
    return selectScenario(first.id)
  }
  useResult(first.preview, first)
}

function refreshHeader() {
  if (!state.health) return
  const {health, benchmark} = state
  const pending = (health.signed_pending_corridors || []).length
  document.getElementById("stat-corridors").textContent = tr(
    `${health.corridors.length} corridor models (+${pending} Pending)`,
    `مسارات التخطيط ${health.corridors.length} · قيد التحقق ${pending}`
  )
  document.querySelector("#stat-suppliers span").textContent = tr(
    `${health.directory_suppliers} supplier leads ·`, `${health.directory_suppliers} مورّداً محتملاً ·`
  )
  if (benchmark) {
    const count = token(benchmark.originbridge_totals.perfect + "/" + benchmark.total_cases)
    document.getElementById("bm-nav-label").textContent = tr("Saved test", "الاختبار المحفوظ") + " (" + count + ")"
  }
  populateCorridorSelects()
}

function populateCorridorSelects() {
  const from = tr("UAE → ", "الإمارات ← ")
  const activeOpts = state.treaties.map(t => {
    const tier = t.coverage_tier === "DEEP_8DIGIT_VERIFIED" ? tr("Product rules", "قواعد المنتج") : tr("Origin model", "نموذج المنشأ")
    return `<option value="${esc(t.corridor)}">${from}${esc(marketLabel(t.corridor, t.partner_name))} (${tier} · ${esc(token(t.in_force_date))})</option>`
  }).join("")
  const pendingOpts = state.signedPending.map(t => {
    const held = tr(t.in_force_date, "بانتظار تأكيد النفاذ")
    return `<option value="${esc(t.corridor)}">${from}${esc(marketLabel(t.corridor, t.partner_name))} (${esc(held)})</option>`
  }).join("")
  const total = state.treaties.length
  const html = `<optgroup label="${tr("All " + total + " corridor models", "جميع مسارات التخطيط (" + total + ")")}">${activeOpts}</optgroup>
    <optgroup label="${tr("Held for confirmation", "مسارات قيد التحقق")}">${pendingOpts}</optgroup>`
  for (const id of ["e-corridor", "triage-corridor"]) {
    const el = document.getElementById(id)
    const value = el.value
    el.innerHTML = html
    if (value) el.value = value
  }
}

// Switch only the view. Carry any unsaved editor values and expanded sections
// across the refresh. No calculation is requested and no case is re-created.
document.getElementById("switch-language").addEventListener("click", () => {
  const controls = [...document.querySelectorAll(".app-shell input")]
    .map(field => [field.id ? "#" + field.id : '[name="' + field.name + '"]', field.value, field.checked])
  const expanded = [...document.querySelectorAll(".app-shell details:not(.source-note)")].map(el => el.open)
  workspaceLanguage.setLocale(!isArabic(), true)
  if (!state.rfqChosen) state.rfqLang = isArabic() ? "ar" : "en"
  refreshHeader()
  warn("")
  if (!state.result) return
  renderQueue()
  renderCenter()
  renderRight()
  for (const [selector, value, checked] of controls) {
    const el = document.querySelector(selector)
    if (!el) continue
    el.value = value
    el.checked = checked
  }
  numberEditors(document.getElementById("canvas-center"))
  document.querySelectorAll(".app-shell details:not(.source-note)").forEach((el, i) => { el.open = Boolean(expanded[i]) })
  announceResult()
})

/* --- Left Shipment Queue --- */
// Return focus to the same logical control after refreshing an individual panel.
// If the action discharged a question, keep focus at its result in this panel.
function afterRefresh(root) {
  const current = document.activeElement
  if (!current || current === root || !root.contains(current)) return () => {}
  const row = current.closest("[data-row-idx]")
  const key = ["id", "data-id", "data-lang", "data-ctab"].find(k => current.hasAttribute(k))
  const target = row ? `[data-row-idx="${row.dataset.rowIdx}"] .bom-main`
    : key ? `[${key}="${CSS.escape(current.getAttribute(key))}"]` : ""
  return () => {
    const control = target && root.querySelector(target)
    if (control) control.focus({preventScroll: true})
    else {
      root.focus({preventScroll: true})
      root.scrollTop = 0
    }
  }
}

// The queue and the detail strip use one projection of the same planning
// result. An illustrative model pass does not clear independent filing checks.
function modelSummary(data) {
  const v = data.verdict
  const count = v.blocking_questions?.length || 0
  const gap = v.rvc_shortfall_pct > 0 ? tr(decimal(v.rvc_shortfall_pct) + " pp short", "النقص " + token(decimal(v.rvc_shortfall_pct)) + " نقطة مئوية") : ""
  const checks = data.current_review?.discrepancies?.length || 0
  const wouldPass = v.status === "QUALIFIES"
  const constrained = wouldPass && !data.current_review?.planning_allowed
  const plan = v.status === "DOES_NOT_QUALIFY" ? v.swap_plans?.[0] : null
  const showStake = v.status === "HOLD_MISSING_ORIGIN_FACTS" || v.status === "DOES_NOT_QUALIFY"
  const fallback = {
    BLOCKED_INSUFFICIENT_OPERATION: "Insufficient processing",
    BLOCKED_ORIGIN_CONTRADICTION: "Origin conflict",
    EXCLUDED_FROM_CEPA: "Excluded",
    HOLD_TRQ_AUTH_REQUIRED: "Quota permit required",
    HOLD_TREATY_NOT_IN_FORCE: "Watchlist hold",
    BLOCKED_DIRECT_CONSIGNMENT: "Transit blocked",
    HOLD_CLASSIFICATION: "Confirm classification",
    HOLD_EVIDENCE: "Evidence needed",
    HOLD_SCOPE: "Scope on hold",
  }[v.status] || v.status.replaceAll("_", " ")
  const note = {
    QUALIFIES: constrained ? tr("Model passes · signature on hold", "اجتاز النموذج · التوقيع معلّق") : tr("Model passes", "اجتاز النموذج"),
    DOES_NOT_QUALIFY: gap || tr("Transformation fails", "لم يتحقّق شرط التحوّل"),
    HOLD_MISSING_ORIGIN_FACTS: count ? tr(`${count} origin ${count === 1 ? "fact" : "facts"} needed`, "بيانات المنشأ الناقصة " + count)
      : tr("Origin on hold", "المنشأ معلّق"),
  }[v.status] || localStatus(v, fallback)
  const tone = v.status.startsWith("HOLD_") || constrained ? "amber" : wouldPass ? "emerald" : "crimson"
  const verdict = wouldPass ? note + " · " + fmtPct(v.effective_cepa_rate_pct) + tr(" model rate", " وفق النموذج")
    : v.status === "DOES_NOT_QUALIFY" && gap && !v.ctc_passed ? note + tr(" · transformation fails", " · لم يتحقّق التحوّل") : note
  const amount = plan ? plan.net_savings_per_shipment_aed
    : wouldPass || showStake ? v.duty_at_stake_per_shipment_aed : null
  const money = amount != null ? fmtAED(amount) + (plan ? tr(" net", " صافي") : wouldPass ? tr(" model", " تقديري") : tr(" at stake", " معرّضة للخطر"))
    : checks ? tr(`${checks} to review`, `${checks} للمراجعة`) : tone === "amber" ? tr("Held", "معلّق") : tr("Blocked", "موقوف")
  const label = plan ? tr("Est. switch net", "صافي الوفر المتوقّع")
    : wouldPass ? tr("Modelled duty cut", "الخفض التقديري") : tr("Duty at stake", "الرسوم المعرّضة للخطر")
  const annual = fmtAED(v.duty_at_stake_annual_aed)
  const trips = data.shipment.annual_shipments
  const cost = fmtAED(plan?.estimated_switch_cost_aed)
  const sub = plan ? tr(`Est. after ${cost} switch cost`, `بعد خصم تكلفة الاستبدال المقدّرة بـ ${cost}`)
    : wouldPass ? tr(`${annual} / year (${trips} shipments)`, `${annual} سنوياً لعدد ${trips} من الشحنات`)
    : showStake ? tr(`${annual} / year at stake`, `${annual} سنوياً معرّضة للخطر`) : note
  return {tone, note, verdict, money, label, amount, sub}
}

function queueItem(sample, isCurrent) {
  const result = isCurrent ? state.result : sample.preview
  const s = result?.shipment || sample.shipment
  const name = sample && sample.shipment.product_name === s.product_name
    ? sampleLabel(SAMPLE_NAMES[sample.id] || s.product_name) : displayName(s.product_name)
  const destination = cityLabel(s.destination_corridor, CORRIDOR_PORTS[s.destination_corridor]?.destPort)
    || s.destination_corridor || tr("Unspecified", "غير محدّدة")
  const view = result ? modelSummary(result) : {tone: "slate", note: tr("Select to calculate", "اختر لإجراء الحساب"), money: ""}
  const details = `
    <span class="qi-top">
      <span class="qi-name" dir="auto">${esc(name)}</span>
      <span class="qi-lane">${tr("Dubai →", "دبي ←")} ${esc(destination.split(" (")[0])}</span>
    </span>
    <span class="qi-sub">
      <span class="qi-status"><span class="dot dot-${view.tone}"></span>${esc(view.note)}</span>
      <span class="qi-money ${view.amount == null || view.amount <= 0 ? "muted" : view.tone === "amber" ? "amber" : ""}">${esc(view.money)}</span>
    </span>`
  if (!sample) return `<div class="queue-item active" aria-current="true"><span class="qi-source">${tr("Imported shipment", "شحنة مستوردة إلى النظام")}</span>${details}</div>`
  return `<button class="queue-item ${isCurrent ? "active" : ""}" data-id="${esc(sample.id)}" aria-current="${isCurrent}">${details}</button>`
}

function renderQueue() {
  const host = document.getElementById("queue-list")
  const restore = afterRefresh(host)
  const imported = !state.activeId && state.result ? queueItem(null, true) : ""
  host.innerHTML = imported + state.scenarios.map(s => queueItem(s, s.id === state.activeId)).join("")
  host.querySelectorAll("button.queue-item").forEach(btn => btn.addEventListener("click", () => selectScenario(btn.dataset.id)))
  restore()
}

function selectScenario(id) {
  const sample = state.scenarios.find(s => s.id === id)
  if (sample) return runCheck(sample.shipment, {sample})
}

function useResult(result, source) {
  if (source) {
    state.activeId = source.id || null
    state.originalShipment = structuredClone(result.shipment)
    state.centerTab = source.id === "carotar_audit" ? "docs" : "bom"
  }
  state.shipment = structuredClone(result.shipment)
  state.result = result
  state.editingLineIdx = state.pendingLine = null
  state.liveDrift = result.drift_guard || null
  state.fxShockPct = 0
  state.pendingDrift = state.signing = null
  state.inlineTampered = false
  renderQueue()
  renderCenter()
  renderRight()
  announceResult()
}

function announceResult() {
  const result = state.result
  const view = modelSummary(result)
  document.getElementById("planning-feedback").textContent = [
    displayName(result.shipment.product_name), token(result.verdict.corridor), view.note, view.money,
  ].join(" · ")
}

// Commit all three panes together. The last completed selection remains
// authoritative while an edit is pending or if validation rejects it.
async function runCheck(shipment = state.shipment, {sample, action, fields} = {}) {
  const version = ++edition
  const panel = document.getElementById("canvas-center")
  panel.setAttribute("aria-busy", "true")
  try {
    const result = await planning(shipment, action, fields)
    if (version === edition) useResult(result, sample)
  } catch (error) {
    if (version === edition) warn(error.message || "Could not check that change. Please try again.")
  } finally {
    if (version === edition) panel.removeAttribute("aria-busy")
  }
}

function applySwap(planId, overrides = {}) {
  return runCheck(state.shipment, {
    action: "apply-swap",
    fields: {plan_id: planId, supplier_overrides: overrides, reviewer_name: "Export Operations Manager"},
  })
}

function resolveOrigin(lineId, country, verified) {
  return runCheck(state.shipment, {
    action: "resolve-origin",
    fields: {line_id: lineId, origin_country: country, origin_verified: verified},
  })
}

/* --- Center Hero Workspace (Zero Form Wall!) --- */
function updateDrift(host) {
  const drift = state.liveDrift
  if (!drift) return
  const slider = host.querySelector("#fx-shock-slider")
  if (!slider) return
  const shock = state.pendingDrift?.shock ?? state.fxShockPct
  slider.value = shock
  slider.setAttribute("aria-valuetext", shock + "%")
  const badge = host.querySelector("#drift-status")
  badge.className = "tag " + (drift.shocked_still_qualifies ? "tag-emerald" : "tag-crimson")
  badge.textContent = drift.shocked_still_qualifies ? tr("MODEL HOLDS", "لا يزال مستوفياً") : tr("MODEL SHORTFALL", "النتيجة غير مستوفية")
  const thin = drift.risk_level === "WATCH"
  const reason = drift.risk_level === "ALREADY_SHORT" ? "لا تستوفي الشحنة الحالية الشروط. راجع سبب التعليق قبل اختبار التكاليف."
    : thin ? "هامش الأمان ضيّق. اختبر أثر ارتفاع التكاليف." : "اختبر الزيادة التي يمكن أن تتحمّلها الشحنة قبل فقدان المعاملة التفضيلية."
  host.querySelector("#drift-headline").textContent = tr(drift.headline, reason)
  const rise = token("+" + shock + "%")
  if (state.pendingDrift) {
    host.querySelector("#drift-impact").textContent = tr("Checking ", "جارٍ فحص الزيادة ") + rise + "…"
    return
  }
  const value = fmtPct(drift.shocked_rvc_pct)
  const duty = fmtAED(drift.shocked_duty_exposure_aed)
  host.querySelector("#drift-impact").textContent = tr(`${rise} jump → Origin value ${value} · Duty ${duty}`, `زيادة ${rise} ← القيمة الإقليمية ${value} · الرسم ${duty}`)
}

// Evidence excerpts and signed artefacts are copied as supplied, not localized.
function excerpt(value) {
  const language = /[\u0600-\u06ff]/u.test(value) ? "ar" : "en"
  return `<bdi class="original-text" lang="${language}" dir="auto">${esc(value)}</bdi>`
}

function originalNote(text, label = "النص الأصلي") {
  if (!isArabic() || !text) return ""
  return `<details class="source-note"><summary>${esc(label)}</summary>${excerpt(text)}</details>`
}

function reviewSummary(review) {
  if (!isArabic()) return review.summary
  const matched = review.checks_total ? "الحقول المتطابقة " + token(review.checks_passed + "/" + review.checks_total)
    : "لم تُقارن أي حقول بعد"
  return `أنواع المستندات المتاحة ${token(review.present + "/" + review.required)} · المسوّدات ${review.drafts.length} · ${matched} · الاختلافات ${review.discrepancies.length}. تحقّق من صحة المستندات وقبول البنك لها بصورة مستقلة.`
}

function auditSummary(audit) {
  if (!isArabic()) return audit.summary
  if (!audit.docs_checked) return "أرفق مستندات الشحن لإجراء المقارنة."
  return audit.discrepancies.length ? `تجب مراجعة ${audit.discrepancies.length} من الاختلافات قبل الشحن.`
    : "الفحوص المجتازة " + token(audit.checks_passed + "/" + audit.checks_total)
}

function radarAction(c) {
  if (!isArabic()) return c.action_label
  if (c.qualifies_now) return "اجتاز النموذج · وفر محتمل " + fmtAED(c.duty_saved_now_aed)
  if (c.status === "DOES_NOT_QUALIFY" && c.swaps_needed > 0) {
    return "تغييرات التوريد " + c.swaps_needed + " · صافي " + fmtAED(c.net_savings_with_swap_aed)
  }
  return localStatus(c)
}

function renderCenter() {
  updateScreen(state.result);
  const host = document.getElementById("canvas-center");
  const s = state.shipment;
  const v = state.result.verdict;
  const port = CORRIDOR_PORTS[v.corridor] || { destCode: v.corridor, destPort: v.corridor };
  const isModified = JSON.stringify(s) !== JSON.stringify(state.originalShipment);

  const restore = afterRefresh(host)
  const summary = modelSummary(state.result)
  const heldOut = ["HOLD_TREATY_NOT_IN_FORCE", "HOLD_SCOPE", "HOLD_CLASSIFICATION", "EXCLUDED_FROM_CEPA"].includes(v.status)
  const parts = state.pendingLine ? [...s.bom_lines, state.pendingLine] : s.bom_lines

  const topPlan = v.swap_plans && v.swap_plans.length ? v.swap_plans[0] : null;
  const topSwapMap = {};
  if (topPlan) {
    topPlan.swaps.forEach((sw) => { topSwapMap[sw.line_id] = { planId: topPlan.plan_id, sw, plan: topPlan }; });
  }
  const conflictIds = new Set((v.contradictions || []).map((c) => c.line_id));
  const questionIds = new Set((v.blocking_questions || []).map((q) => q.line_id));

  // Visual bar segments
  const qualPct = Math.min(100, Math.max(0, v.best_rvc_pct || 0));
  const cumPct = Math.min(qualPct, (v.bilateral_cumulation_aed / Math.max(s.fob_value_aed, 1)) * 100);
  const uaeOnlyPct = Math.max(0, qualPct - cumPct);
  const barStateCls = v.status === "QUALIFIES" ? "" : v.status === "HOLD_MISSING_ORIGIN_FACTS" ? "hold" : "shortfall";
  const reqPinLeft = Math.min(92, Math.max(8, v.best_rvc_required_pct));

  const fmtRvcMethod = (m) => {
    if (m.includes("FOB Build-Down")) return tr("Port-Price Test", "اختبار قيمة التصدير");
    if (m.includes("Ex-Works Build-Down")) return tr("Factory-Price Test", "اختبار سعر المصنع");
    if (m.includes("Build-Up")) return tr("Local Build-Up", "تجميع القيمة المحلية");
    return m;
  };
  const plainRuleNote = v.rule_logic === "AND"
    ? tr(`Needs ${fmtPct(v.best_rvc_required_pct)} + product transform`, `المطلوب ${fmtPct(v.best_rvc_required_pct)} مع تحقّق التحوّل`)
    : tr(`Needs ${fmtPct(v.best_rvc_required_pct)} OR product transform`, `المطلوب ${fmtPct(v.best_rvc_required_pct)} أو تحقّق التحوّل`);

  host.innerHTML = `
    <div class="eyebrow-row">
      <span><bdi>${esc(displayName(s.exporter_name))}</bdi> · <bdi>${esc(locationLabel(s.exporter_zone))}</bdi></span>
      <div class="row-gap">
        ${isModified ? `<button class="btn btn-ghost btn-xs" id="btn-reset-orig">${tr("↺ Reset Original", "↺ استعادة الأصل")}</button>` : ""}
        <button class="btn btn-ghost btn-xs" id="btn-open-edit" aria-haspopup="dialog" aria-controls="edit-overlay">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
          ${tr("Edit Shipment", "تعديل الشحنة")}
        </button>
      </div>
    </div>

    <h1 class="hero-title" dir="auto">${esc(displayName(s.product_name))}</h1>

    <!-- VISUAL TRADE CORRIDOR RIBBON -->
    <div class="corridor-ribbon">
      <div class="port-node">
        <span class="port-code" dir="ltr">AE · DXB</span>
        <span class="port-city">${tr("Dubai", "دبي")} (<bdi>${esc(locationLabel(s.exporter_zone).split(/[,،]/)[0].split("(")[0].trim())}</bdi>)</span>
      </div>
      <div class="route-line">
        <span class="route-label"><bdi dir="ltr">${esc(v.corridor)}</bdi> · ${tr("Code", "الرمز")} <bdi dir="ltr" class="mono">${esc(s.product_hs_code)}</bdi> · ${tr("Value", "القيمة")} <span class="mono">${fmtAED(s.fob_value_aed)}</span></span>
        <div class="route-track ${v.status === "QUALIFIES" ? "active-emerald" : ""}"></div>
        <span class="tag tag-${summary.tone}">${esc(summary.verdict)}</span>
      </div>
      <div class="port-node" style="text-align:end;">
        <span class="port-code" dir="ltr">${esc(port.destCode)}</span>
        <span class="port-city">${esc(cityLabel(v.corridor, port.destPort))}</span>
      </div>
    </div>

    <!-- BORDERLESS HAIRLINE FINANCIAL LEVER -->
    <div class="metric-strip">
      <div class="metric-cell">
        <div class="metric-k">${tr("Baseline duty", "الرسم الأساسي")}</div>
        <div class="metric-v ${v.status === "QUALIFIES" ? "struck" : ""}">${fmtAED(v.mfn_duty_aed)}</div>
        <div class="metric-s">${fmtPct(v.effective_mfn_rate_pct)} ${tr("standard rate", "النسبة العادية")}${v.surcharge_rate_pct ? tr(" (incl. surcharge)", " (تشمل الرسم الإضافي)") : ""}</div>
      </div>
      <div class="metric-cell">
        <div class="metric-k">${tr("Deal duty · 2027", "رسم الاتفاقية · 2027")}</div>
        <div class="metric-v ${v.status === "QUALIFIES" ? "emerald" : ""}">${heldOut ? "—" : fmtAED(v.cepa_duty_aed)}</div>
        <div class="metric-s">${heldOut ? esc(summary.note) : fmtPct(v.effective_cepa_rate_pct) + " · " + (v.tariff_treatment === "STAGED_2027" ? tr("Phased 2027 rate", "النسبة المرحلية لعام 2027") : tr("Trade-deal rate", "النسبة التفضيلية"))}</div>
      </div>
      <div class="metric-cell">
        <div class="metric-k">${esc(summary.label)}</div>
        <div class="metric-v ${summary.amount > 0 && summary.tone !== "amber" ? "emerald" : ""}">${fmtAED(summary.amount)}</div>
        <div class="metric-s">${esc(summary.sub)}</div>
      </div>
      <div class="metric-cell">
        <div class="metric-k">${tr("Product Transform", "التحوّل الجمركي")}</div>
        <div class="metric-v ${heldOut ? "" : v.ctc_passed ? "emerald" : "crimson"}">${heldOut ? "—" : v.ctc_passed ? tr("PASS", "مستوفى") : tr("FAIL", "غير مستوفى")}</div>
        <div class="metric-s">${heldOut ? tr("No decision", "لا قرار") : v.de_minimis_applied ? tr("Small-parts rule", "نسبة السماح") + ` (${fmtPct(v.de_minimis_pct_used)})` : tr("Origin assumptions apply", "وفق فرضيات المنشأ")}</div>
      </div>
    </div>

    <!-- LIVE STACKED ORIGIN THRESHOLD BAR -->
    <div class="threshold-section">
      <div class="threshold-head">
        <span class="threshold-title">${tr("Regional value content", "القيمة الإقليمية")} · <span class="muted" style="font-weight:500;">${esc(plainRuleNote)}</span></span>
        <span class="threshold-ratio ${v.best_rvc_pct >= v.best_rvc_required_pct ? "text-emerald" : ""}" style="color:${v.best_rvc_pct >= v.best_rvc_required_pct ? "var(--emerald)" : "var(--crimson)"};">${fmtPct(v.best_rvc_pct)} ${tr("/", "مقابل")} ${fmtPct(v.best_rvc_required_pct)} ${tr("required", "مطلوبة")}</span>
      </div>
      <div class="bar-wrap">
        <div class="bar-track">
          <div class="bar-seg bar-seg-uae ${barStateCls}" style="width:${uaeOnlyPct}%"></div>
          ${cumPct > 0 ? `<div class="bar-seg bar-seg-cum" style="width:${cumPct}%"></div>` : ""}
        </div>
        <div class="cutoff-pin" style="inset-inline-start:${reqPinLeft}%">
          <span class="cutoff-label">${fmtPct(v.best_rvc_required_pct)} ${tr("cutoff", "الحدّ الأدنى")}</span>
        </div>
      </div>
      <div class="rule-pills">
        ${v.rvc_checks
          .map(
            (c) => `<span class="rule-pill ${c.passed ? "ok" : ""}">${esc(fmtRvcMethod(c.method))}: ${fmtPct(c.computed_pct)} ${c.passed ? "✓" : `(${token((c.margin_pct > 0 ? "+" : "") + c.margin_pct)} ${tr("pp", "نقطة مئوية")})`}</span>`
          )
          .join("")}
        ${v.indirect_neutral_excluded_aed > 0 ? `<span class="rule-pill ok">${tr("Indirect Costs Excluded:", "التكاليف غير المباشرة المستثناة")} ${fmtAED(v.indirect_neutral_excluded_aed)}</span>` : ""}
      </div>
    </div>

    <!-- LIFECYCLE SUB-TABS: BOM / 0% MARKET RADAR / EXPORT DOCS & LC / FX DRIFT GUARD -->
    ${(() => {
      const radar = state.result.radar || { qualifies_today_count: 0, total_corridors_scanned: 4, corridors: [] };
      const docAudit = state.result.doc_audit || { overall_status: "NO_DOCS_ATTACHED", discrepancies: [], documents: [], checks_passed: 0, checks_total: 0 };
      const drift = state.liveDrift || state.result.drift_guard || { risk_level: "ALREADY_SHORT", expiring_declarations: [], break_even_foreign_cost_rise_pct: 0, break_even_foreign_cost_rise_aed: 0 };
      const discCount = (docAudit.discrepancies || []).length
      const review=state.result.current_review
      const flags=review.discrepancies.length
      const expCount = (drift.expiring_declarations || []).length;

      const radarPill = radar.qualifies_today_count > 0
        ? `<span class="ctab-pill emerald">${token(radar.qualifies_today_count + "/" + radar.total_corridors_scanned)} ${tr("modelled", "وفق النموذج")}</span>`
        : `<span class="ctab-pill">${radar.total_corridors_scanned} ${tr("CEPAs", "اتفاقية")}</span>`;
      const docPill = flags > 0
        ? `<span class="ctab-pill crimson">${flags} ${tr("to review", "للمراجعة")}</span>`
        : discCount > 0
        ? `<span class="ctab-pill crimson">${discCount} ${tr("issues", "ملاحظات")}</span>`
        : docAudit.overall_status === "CLEAR_FOR_PORT"
        ? `<span class="ctab-pill emerald">${token(review.checks_passed + "/" + review.checks_total)} ${tr("checked", "مطابقة")}</span>`
        : `<span class="ctab-pill">${tr("0 docs", "لا مستندات")}</span>`;
      const driftPill = expCount > 0
        ? `<span class="ctab-pill amber">${expCount} ${tr("expiring", "قاربت الانتهاء")}</span>`
        : drift.risk_level === "HEALTHY"
        ? `<span class="ctab-pill emerald">${token("+" + drift.break_even_foreign_cost_rise_pct + "%")} ${tr("buffer", "هامش أمان")}</span>`
        : `<span class="ctab-pill">${drift.risk_level === "WATCH" ? tr("Thin", "هامش ضيّق") : tr("Stress", "خطر")}</span>`;

      let tabBody = "";
      if (state.centerTab === "bom") {
        tabBody = `
          <div class="bom-head-row">
            <h2>${tr("Parts &amp; Costs", "المكوّنات والتكاليف")} <span class="muted mono" style="font-weight:400;">(${tr(`${s.bom_lines.length} lines · select a row to edit`, `عدد البنود ${s.bom_lines.length} · اختر بنداً لتعديله`)})</span></h2>
            <button class="btn btn-ghost btn-xs" id="btn-add-line">${tr("+ Add Part", "+ إضافة مكوّن")}</button>
          </div>
          <div class="bom-list" id="bom-list">
            ${parts
              .map((l, idx) => {
                const isSwapTarget = Boolean(topSwapMap[l.line_id]);
                const isConflict = conflictIds.has(l.line_id);
                const isQuestion = questionIds.has(l.line_id);
                const cc = (l.origin_country || "").toUpperCase();
                const isAE = (cc === "AE" || cc === v.corridor.split("-")[1]) && l.origin_verified && !isConflict;
                const sharePct = Math.min(100, (l.cost_aed / Math.max(s.fob_value_aed, 1)) * 100);
                const dotCls = isConflict ? "crimson" : isQuestion || !cc ? "amber" : isAE ? "emerald" : "slate";
                const rowCls = isConflict ? "highlight-conflict" : isQuestion ? "highlight-hold" : isSwapTarget ? "highlight-swap" : "";
                const ccCls = isConflict ? "conflict" : !cc || !l.origin_verified ? "missing" : isAE ? "ae" : "";

                let rightAction = `<span class="muted" style="font-size:11.5px;">${isAE ? tr("Origin marked ✓", "المنشأ مسجّل ✓") : !cc || !l.origin_verified ? tr("Unverified", "غير موثّق") : l.swappable ? tr("Foreign", "مستورد") : tr("Locked IP", "محميّ")}</span>`;
                if (isSwapTarget) {
                  const topSup = topSwapMap[l.line_id].sw.recommended_suppliers[0];
                  rightAction = `<button class="btn btn-emerald btn-xs btn-inline-swap" data-plan="${esc(topSwapMap[l.line_id].planId)}" data-line="${esc(l.line_id)}" data-sup="${esc(topSup.supplier_id)}">⇄ ${tr("Swap to", "استبدال بمورّد")} <bdi>${esc(topSup.name.split("(")[0].trim())}</bdi></button>`;
                } else if (isQuestion) {
                  rightAction = `<button class="btn btn-primary btn-xs btn-inline-confirm" data-line="${esc(l.line_id)}">${tr("Confirm UAE Origin", "تأكيد المنشأ الإماراتي")}</button>`;
                } else if (isConflict) {
                  rightAction = `<span class="tag tag-crimson">${tr("Origin conflict", "تعارض في المنشأ")}</span>`;
                }

                if (state.pendingLine === l) rightAction = `<span class="tag tag-amber">${tr("Unsaved part", "مكوّن غير محفوظ")}</span>`
                const editorHtml =
                  state.editingLineIdx === idx
                    ? `<form class="bom-editor" id="part-${idx}" data-edit-idx="${idx}" aria-label="${tr("Edit part", "تعديل المكوّن")} ${esc(l.line_id)}">
                        <label>${tr("Description", "الوصف")}<input type="text" name="ed-desc" dir="auto" value="${esc(l.description)}" required /></label>
                        <label>${tr("HS code", "رمز السلعة")}<input type="text" name="ed-hs" dir="ltr" class="mono" value="${esc(l.hs_code)}" required /></label>
                        <label>${tr("Origin", "المنشأ")}<input type="text" name="ed-cc" dir="ltr" class="mono" value="${esc(l.origin_country || "")}" placeholder="AE" /></label>
                        <label>${tr("Cost (AED)", "التكلفة بالدرهم")}<input type="number" name="ed-cost" dir="ltr" class="mono" value="${l.cost_aed}" min="0" step="any" required /></label>
                        <div class="row-gap">
                          <label class="checkbox-inline"><input type="checkbox" name="ed-ver" ${l.origin_verified ? "checked" : ""} /> ${tr("Proof", "إثبات")}</label>
                          <button class="btn btn-primary btn-xs btn-save-line" type="submit">${tr("Save", "حفظ")}</button>
                          <button class="btn btn-ghost btn-xs btn-cancel-line" type="button">${tr("Cancel", "إلغاء")}</button>
                          ${state.pendingLine ? "" : `<button class="btn btn-ghost btn-xs btn-del-line" type="button">${tr("Delete", "حذف")}</button>`}
                        </div>
                      </form>`
                    : "";

                return `
                  <div class="bom-row ${rowCls}" data-row-idx="${idx}">
                    <button type="button" class="bom-main" aria-expanded="${Boolean(editorHtml)}" ${editorHtml ? `aria-controls="part-${idx}"` : ""}>
                      <span class="dot dot-${dotCls}"></span>
                      <span>
                        <span class="bom-desc" dir="auto">${esc(displayName(l.description))}</span>
                        <span class="bom-meta"><bdi>${esc(l.line_id)}</bdi> · <bdi>${esc(l.supplier_name || tr("Supplier TBD", "المورّد غير محدّد"))}</bdi>${!l.swappable ? tr(" · Locked IP", " · ملكية فكرية محميّة") : ""}${l.declaration_expiry_date ? ` · ${tr("Decl exp", "ينتهي الإقرار في")} ${esc(token(l.declaration_expiry_date))}` : ""}</span>
                        <span class="sr-only">${tr("Edit part", "تعديل المكوّن")}</span>
                      </span>
                    </button>
                    <div class="mono muted" dir="ltr">${esc(l.hs_code)}</div>
                    <div><span class="cc-pill ${ccCls}">${esc(cc || "??")}</span></div>
                    <div class="cost-cell">
                      <div class="cost-aed">${fmtAED(l.cost_aed)}</div>
                      <div class="cost-share-bar"><div class="cost-share-fill" style="width:${sharePct}%"></div></div>
                    </div>
                    <div class="inline-action">${rightAction}</div>
                    ${editorHtml}
                  </div>`;
              })
              .join("")}
          </div>`;
      } else if (state.centerTab === "radar") {
        const pend = radar.signed_pending || [];
        tabBody = `
          <div class="stack" style="gap:10px;">
            <div class="row-between">
              <div>
                <strong>${esc(tr(radar.headline, `مسارات اجتازت النموذج ${radar.qualifies_today_count} · تتطلّب تغييراً في التوريد ${radar.unlockable_with_swap_count ?? 0}`))}</strong>
                <div class="muted" style="font-size:12px;">${tr(`Same Dubai product cost sheet scanned across all ${radar.total_corridors_scanned} corridor models. Check each national schedule before quoting.`, `فحصنا كشف التكلفة نفسه عبر ${radar.total_corridors_scanned} مساراً من دبي. راجع جدول التعرفة في كل بلد قبل تقديم عرض سعر.`)}</div>
              </div>
            </div>
            <div class="radar-list">
              ${radar.corridors
                .map(
                  (c) => `
                <div class="radar-row ${c.qualifies_now ? "ready-lane" : c.is_current ? "current-lane" : ""}">
                  <div>
                    <div style="font-weight:600; font-size:13px;">${esc(marketLabel(c.corridor, c.partner_name))} <span class="mono muted">${tr("Dubai →", "دبي ←")} ${esc(token(c.dest_code))}</span> ${c.coverage_tier === "DEEP_8DIGIT_VERIFIED" ? `<span class="tag tag-emerald" style="margin-inline-start:4px; font-size:10px;">${tr("Product rules", "قواعد المنتج")}</span>` : `<span class="tag tag-neutral" style="margin-inline-start:4px; font-size:10px;">${tr("Origin model", "نموذج المنشأ")}</span>`}${c.is_current ? `<span class="tag tag-neutral" style="margin-inline-start:4px; font-size:10px;">${tr("Current", "الحالي")}</span>` : ""}</div>
                    <div class="muted" style="font-size:11.5px;">${esc(locationLabel(c.region || ""))} · ${tr("Model date", "تاريخ النموذج")} ${esc(token(c.in_force_date))} · ${tr("", "صيغة القاعدة الأصلية ")}<bdi dir="ltr" lang="en">${esc(c.rule_summary)}</bdi></div>
                  </div>
                  <div class="mono" style="font-size:12px;">
                    <strong>${fmtPct(c.effective_mfn_rate_pct)} ${tr("→", "←")} ${fmtPct(c.effective_cepa_rate_pct)}</strong>
                    <div class="muted" style="font-size:10.5px;">${tr("RVC", "القيمة الإقليمية")} ${fmtPct(c.best_rvc_pct)}</div>
                  </div>
                  <div>
                    <span class="tag ${c.qualifies_now ? "tag-emerald" : c.swaps_needed > 0 ? "tag-amber" : "tag-crimson"}">${esc(radarAction(c))}</span>
                    ${c.top_swap_supplier && !c.qualifies_now ? `<div class="muted" style="font-size:11px; margin-top:2px;">${tr("Top UAE factory:", "المصنع الإماراتي المقترح")} <bdi>${esc(c.top_swap_supplier.split("(")[0].trim())}</bdi></div>` : ""}
                  </div>
                  <div style="text-align:end;">
                    ${c.is_current ? `<span class="muted" style="font-size:11.5px;">${tr("Active", "المسار الحالي")}</span>` : `<button class="btn btn-ghost btn-xs btn-switch-corridor" data-corridor="${esc(c.corridor)}" aria-label="${tr("Switch to", "اختيار مسار")} ${esc(marketLabel(c.corridor, c.partner_name))}">${tr("Switch →", "اختيار ←")}</button>`}
                  </div>
                </div>`
                )
                .join("")}
            </div>
            ${
              pend.length
                ? `<div class="doc-card" style="margin-top:4px;">
                    <div class="row-between">
                      <strong>${tr(`Held for confirmation (${pend.length} Countries)`, `وجهات قيد التحقق (${pend.length})`)}</strong>
                      <span class="tag tag-amber">${tr("Blocked Early", "معلّقة قبل الفحص")}</span>
                    </div>
                    <div class="muted" style="font-size:11.5px;">${tr("These markets are held out of the model. Select one to inspect the hold.", "هذه الأسواق خارج نطاق الحساب حالياً. اختر سوقاً لمعرفة سبب التعليق.")}</div>
                    <div class="row-gap" style="margin-top:4px;">
                      ${pend.map((p) => `<button class="btn btn-ghost btn-xs btn-switch-corridor" data-corridor="${esc(p.corridor)}">${esc(marketLabel(p.corridor, p.partner_name))} (${esc(token(p.dest_code))})</button>`).join("")}
                    </div>
                  </div>`
                : ""
            }
          </div>`;
      } else if (state.centerTab === "docs") {
        tabBody = `
          <div class="stack" style="gap:10px;">
            <div class="doc-card ${flags?"disc":review.release_ready?"ok":""}">
              <strong>${tr("Current case review", "مراجعة الشحنة الحالية")}</strong>
              <p>${esc(reviewSummary(review))}</p>${originalNote(review.summary, "نصّ المراجعة بالإنجليزية")}
              ${review.discrepancies.map(x=>`<p><strong>${esc(token(x.doc_ids.join(', ')))} · ${esc(issueLabel(x))}</strong><br>${tr("", "المتوقّع ")}${excerpt(x.expected)} / ${tr("", "الوارد ")}${excerpt(x.found)}</p>`).join("")}
            </div>
            <div class="doc-card ${discCount > 0 ? "disc" : docAudit.overall_status === "CLEAR_FOR_PORT" ? "ok" : ""}">
              <div class="row-between">
                <strong>${tr("Planning checks", "فحوص التخطيط")} · ${esc(auditSummary(docAudit))}</strong>
                ${discCount > 0 ? `<span class="tag tag-crimson">${tr("Est. Risk: USD $", "تكلفة متوقّعة ")}${token(decimal(docAudit.estimated_bank_fee_usd))} ${tr("bank fees +", "دولار لرسوم البنك و")} ${fmtAED(docAudit.estimated_demurrage_risk_aed)} ${tr("port hold", "للتأخير في الميناء")}</span>` : `<span class="tag tag-emerald">${docAudit.docs_checked ? tr("Model checks passed", "اجتاز فحوص النموذج") : tr("No documents", "لا مستندات")}</span>`}
              </div>
              <div class="muted" style="font-size:11.5px;">${tr(`Checked ${docAudit.docs_checked} attached documents (Commercial Invoice, Packing List, Shipping Bill, Bank Letter of Credit). ${esc(docAudit.fee_disclosure || "")}`, `عدد المستندات المفحوصة ${docAudit.docs_checked}. رسوم البنك وتكاليف التأخير تقديرات استرشادية.`)}</div>
              ${originalNote(docAudit.summary, "نتيجة فحص التخطيط بالإنجليزية")}
            </div>
            ${
              discCount > 0
                ? `<div class="stack" style="gap:8px;">
                    ${docAudit.discrepancies
                      .map(
                        (d) => `
                      <div class="doc-card disc">
                        <div class="row-between">
                          <strong style="color:#7f1d1d;">${esc(issueLabel(d))}</strong>
                          <span class="tag tag-crimson mono">${esc(token(d.doc_ids.join(" / ")))}</span>
                        </div>
                        <div style="font-size:12px;"><strong>${tr("Expected:", "المتوقّع")}</strong> ${excerpt(d.expected)} · <strong>${tr("Found:", "الوارد")}</strong> ${excerpt(d.found)}</div>
                        <div class="muted" style="font-size:11.5px;"><strong>${tr("Fix before port:", "قبل الشحن")}</strong> ${esc(issueAction(d))} (${excerpt(d.reference)})</div>
                        ${originalNote(d.fix_action, "إجراء التصحيح بالنص الأصلي")}
                      </div>`
                      )
                      .join("")}
                  </div>`
                : ""
            }
            ${
              (docAudit.documents || []).length
                ? `<div class="bom-list">
                    ${docAudit.documents
                      .map(
                        (doc) => `
                      <div class="bom-row" style="grid-template-columns: 120px 1fr 120px auto;">
                        <div class="mono" style="font-weight:600;">${esc(token(doc.doc_id))}</div>
                        <div>
                          <div style="font-weight:600; font-size:12.5px;">${esc(docLabel(doc.doc_type, doc.doc_type.replace(/_/g, " ").toUpperCase()))}</div>
                          <div class="muted" style="font-size:11.5px;">${tr("", "نصّ المستند الأصلي · ")}${excerpt(doc.text)}</div>
                        </div>
                        <div dir="ltr" class="mono muted" style="font-size:11px;">${doc.doc_hs_code ? `HS ${esc(doc.doc_hs_code)}` : ""}${doc.doc_incoterm ? ` · ${esc(doc.doc_incoterm)}` : ""}${doc.doc_net_weight_kg ? ` · ${doc.doc_net_weight_kg}kg` : ""}</div>
                        <div><span class="tag tag-neutral">${tr("Attached", "مرفق")}</span></div>
                      </div>`
                      )
                      .join("")}
                  </div>`
                : `<p class="muted" style="font-size:12.5px;">${tr("Select", "اختر")} <strong>${sampleLabel("Skincare Serum")}</strong> ${tr("to inspect the original sample documents or", "لمراجعة مستندات المثال الأصلي أو")} <strong>${sampleLabel("Night Serum (Audit)")}</strong> ${tr("to investigate document conflicts.", "للتحقق من التعارضات.")}</p>`
            }
          </div>`;
      } else {
        // Currency & Cost Drift Guard
        tabBody = `
          <div class="stack" style="gap:12px;">
            <div class="drift-box">
              <div class="row-between">
                <div>
                  <strong>${tr("Currency &amp; Cost Spike Guard", "مراقبة تغيّر العملة والتكلفة")}</strong>
                  <div class="muted" id="drift-headline" style="font-size:12px;"></div>
                </div>
                <span id="drift-status"></span>
              </div>
              <div>
                <div class="row-between" style="font-size:12px; margin-bottom:4px;">
                  <span>${tr("Test Imported Parts / Exchange-Rate Spike (Euro, Yuan, Yen)", "اختبر ارتفاع تكلفة الواردات أو سعر الصرف (اليورو واليوان والين)")}</span>
                  <span class="mono" id="drift-impact" role="status" style="font-weight:700;"></span>
                </div>
                <input type="range" aria-label="${tr("Imported cost increase", "زيادة تكلفة المكوّنات المستوردة")}" aria-valuetext="${state.fxShockPct}%" min="0" max="100" step="2" value="${state.fxShockPct}" id="fx-shock-slider" class="drift-slider" />
                <div class="row-between muted mono" style="font-size:10.5px;">
                  <span>${tr("0% (Today)", "0% حالياً")}</span>
                  <span>${tr("Safety buffer:", "هامش الأمان")} ${token("+" + drift.break_even_foreign_cost_rise_pct + "%")} (${tr("+", "")}${fmtAED(drift.break_even_foreign_cost_rise_aed)})</span>
                  <span dir="ltr">+100%</span>
                </div>
              </div>
              <div class="muted" style="font-size:11.5px;">${esc(tr(drift.monitoring_note, "يرتبط الدرهم بالدولار الأمريكي، وتتغيّر أسعار الصرف للعملات الأخرى."))} ${tr("Non-USD foreign spend exposed:", "الإنفاق الأجنبي المعرّض لتغيّر الصرف")} <strong class="mono">${fmtAED(drift.floating_fx_exposure_aed)}</strong>.</div>
            </div>

            <div class="stack" style="gap:6px;">
              <div class="row-between">
                <strong style="font-size:13px;">${tr("Expiring UAE Supplier Origin Letters (Next 45 Days)", "إقرارات المنشأ التي تنتهي خلال 45 يوماً")}</strong>
                <span class="tag ${expCount > 0 ? "tag-amber" : "tag-emerald"}">${expCount > 0 ? tr(`${expCount} Expiring Soon`, `${expCount} قاربت الانتهاء`) : tr("All Current", "كلّها سارية")}</span>
              </div>
              ${
                expCount > 0
                  ? drift.expiring_declarations
                      .map(
                        (ex) => `
                    <div class="doc-card" style="border-color:var(--amber-line); background:var(--amber-soft);">
                      <div class="row-between">
                        <div>
                          <strong>${esc(token(ex.line_id))} · ${esc(displayName(ex.description))}</strong>
                          <div class="muted" style="font-size:11.5px;">${excerpt(ex.supplier_name)} · ${tr("Expires", "ينتهي في")} <strong class="mono">${esc(token(ex.expiry_date))}</strong> (${tr(`${ex.days_remaining} days left`, ex.days_remaining < 0 ? "منتهي الصلاحية" : `الأيام المتبقية ${ex.days_remaining}`)} · ${fmtAED(ex.value_at_risk_aed)} ${tr("at risk", "معرّضة للخطر")})</div>
                        </div>
                        <button class="btn btn-primary btn-xs btn-renew-decl" data-line="${esc(ex.line_id)}">${tr("Model renewal (+12 mo)", "محاكاة التجديد لسنة")}</button>
                      </div>
                    </div>`
                      )
                      .join("")
                  : `<p class="muted" style="font-size:12px;">${tr("No UAE or partner supplier origin letters expiring within 45 days.", "لا تنتهي صلاحية أي إقرار منشأ لمورّدي الإمارات أو البلد الشريك خلال 45 يوماً.")}</p>`
              }
            </div>
          </div>`;
      }

      return `
        <div class="canvas-tabs" role="group" aria-label="${tr("Shipment views", "طرق عرض الشحنة")}">
          <button class="ctab ${state.centerTab === "bom" ? "active" : ""}" data-ctab="bom">${tr("Parts &amp; Costs", "المكوّنات والتكاليف")} <span class="ctab-pill">${s.bom_lines.length}</span></button>
          <button class="ctab ${state.centerTab === "radar" ? "active" : ""}" data-ctab="radar">${tr("Market Radar", "مقارنة الأسواق")} ${radarPill}</button>
          <button class="ctab ${state.centerTab === "docs" ? "active" : ""}" data-ctab="docs">${tr("Shipping Docs &amp; Bank", "المستندات والبنك")} ${docPill}</button>
          <button class="ctab ${state.centerTab === "drift" ? "active" : ""}" data-ctab="drift">${tr("Cost Drift &amp; Expiry", "التكاليف والصلاحية")} ${driftPill}</button>
        </div>
        ${tabBody}
      `;
    })()}
  `;

  // Bind center controls
  numberEditors(host)
  const btnReset = host.querySelector("#btn-reset-orig");
  if (btnReset) {
    btnReset.addEventListener("click", () => {
      runCheck(state.originalShipment)
    });
  }
  host.querySelector("#btn-open-edit").addEventListener("click", openEditDrawer);

  host.querySelectorAll(".ctab").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.ctab === state.centerTab))
    b.addEventListener("click", () => {
      state.editingLineIdx = state.pendingLine = null
      state.centerTab = b.dataset.ctab;
      renderCenter();
    });
  });

  host.querySelectorAll(".btn-switch-corridor").forEach((b) => {
    b.addEventListener("click", () => {
      runCheck({...state.shipment, destination_corridor: b.dataset.corridor})
    });
  });

  const slider = host.querySelector("#fx-shock-slider");
  if (slider) {
    updateDrift(host)
    slider.addEventListener("input", async (e) => {
      // A language change rebuilds the controls while the same calculation
      // remains pending. A different shipment or newer input supersedes it.
      const request = {shock: Number(e.target.value || 0)}
      state.pendingDrift = request
      updateDrift(host)
      try {
        const res = await safeFetch("/api/planning/drift-test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ shipment: state.result.shipment, fx_shock_pct: request.shock }),
        }).then(r => r.json())
        if (state.pendingDrift !== request) return
        state.fxShockPct = request.shock
        state.liveDrift = res
      } catch (error) {
        if (state.pendingDrift === request) warn(error.message)
      } finally {
        if (state.pendingDrift === request) {
          state.pendingDrift = null
          updateDrift(host)
        }
      }
    });
  }

  host.querySelectorAll(".btn-renew-decl").forEach((b) => {
    b.addEventListener("click", () => {
      const shipment = structuredClone(state.shipment)
      const target = shipment.bom_lines.find((l) => l.line_id === b.dataset.line);
      if (!target?.declaration_expiry_date) return
      const [year, month, day] = target.declaration_expiry_date.split("-").map(Number)
      const last = new Date(Date.UTC(year + 1, month, 0)).getUTCDate()
      const expiry = new Date(Date.UTC(year + 1, month - 1, Math.min(day, last)))
      target.declaration_expiry_date = expiry.toISOString().slice(0, 10)
      runCheck(shipment)
    });
  });

  const btnAddLine = host.querySelector("#btn-add-line");
  const editRow = idx => {
    state.editingLineIdx = idx
    renderCenter()
    host.querySelector('[name="ed-desc"]')?.focus()
  }
  if (btnAddLine) {
    btnAddLine.addEventListener("click", () => {
      if (state.pendingLine) {
        host.querySelector('[name="ed-desc"]')?.focus()
        return
      }
      state.pendingLine = {
        line_id: "BOM-"+String(1+Math.max(0,...state.shipment.bom_lines.map(x=>Number(x.line_id.match(/^BOM-(\d+)$/)?.[1])||0))).padStart(2,"0"),
        description: tr("New Component", "مكوّن جديد"),
        hs_code: "3923.30",
        category: "cosmetic_packaging",
        origin_country: "CN",
        supplier_name: tr("Imported Supplier", "مورّد خارجي"),
        cost_aed: 50000,
        origin_verified: false,
        source_reference: "Manual",
        swappable: true,
      }
      editRow(state.shipment.bom_lines.length)
    });
  }

  host.querySelectorAll(".btn-inline-swap").forEach((b) => {
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      applySwap(b.dataset.plan, { [b.dataset.line]: b.dataset.sup });
    });
  });
  host.querySelectorAll(".btn-inline-confirm").forEach((b) => {
    b.addEventListener("click", (e) => {
      e.stopPropagation();
      resolveOrigin(b.dataset.line, "AE", true);
    });
  });

  host.querySelectorAll(".bom-main").forEach((el) => {
    el.addEventListener("click", () => {
      const idx = Number(el.closest(".bom-row").dataset.rowIdx);
      const closing = state.editingLineIdx === idx
      state.pendingLine = null
      editRow(closing ? null : idx)
      if (closing && !host.querySelector(`[data-row-idx="${idx}"]`)) host.querySelector("#btn-add-line").focus()
    });
  });

  const ed = host.querySelector(".bom-editor");
  if (ed) {
    const idx = Number(ed.dataset.editIdx);
    const cancel = () => {
      const pending = state.pendingLine
      state.editingLineIdx = state.pendingLine = null
      renderCenter()
      if (pending) host.querySelector("#btn-add-line").focus()
    }
    ed.addEventListener("keydown", e => { if (e.key === "Escape") cancel() })
    ed.querySelector(".btn-cancel-line").addEventListener("click", cancel)
    ed.addEventListener("submit", e => {
      e.preventDefault()
      const l = structuredClone(parts[idx])
      l.description = ed.querySelector('[name="ed-desc"]').value.trim() || l.description;
      l.hs_code = latinDigits(ed.querySelector('[name="ed-hs"]').value.trim()) || l.hs_code;
      l.origin_country = ed.querySelector('[name="ed-cc"]').value.trim().toUpperCase() || null;
      const cost = Number(numberText(ed.querySelector('[name="ed-cost"]')))
      if (l.cost_aed !== cost) l.cost_foreign = null
      l.cost_aed = cost
      l.origin_verified = ed.querySelector('[name="ed-ver"]').checked;
      const shipment = structuredClone(state.shipment)
      shipment.bom_lines[idx] = l
      runCheck(shipment)
    });
    ed.querySelector(".btn-del-line")?.addEventListener("click", () => {
      const shipment = structuredClone(state.shipment)
      shipment.bom_lines.splice(idx, 1)
      runCheck(shipment)
    });
  }
  restore()
}

/* --- Right Contextual Action Rail --- */
function questionArabic(data, question) {
  const part = data.shipment.bom_lines.find(row => row.line_id === question.line_id)
  if (!part) return question.question_ar
  return `في أي بلد صُنّع هذا المكوّن؟ ${displayName(part.description)} (${token(part.line_id)})، بقيمة ${fmtAED(part.cost_aed)}. إذا كان البلد مختلفاً، افتح المكوّن وعدّل رمز بلد المنشأ.`
}

function renderRight() {
  const host = document.getElementById("rail-right");
  const restore = afterRefresh(host)
  const data = state.result;
  const v = data.verdict;
  let html = "";

  // 1. ORIGIN CONTRADICTION DIFF (if present)
  if (v.contradictions && v.contradictions.length) {
    const c = v.contradictions[0];
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${tr("Document Origin Conflict", "تعارض منشأ في المستندات")}</span><span class="tag tag-crimson">${esc(token(c.doc_id))}</span></div>
        <h2 class="action-h">${tr("Conflicting origin on", "تعارض في منشأ المكوّن")} ${esc(token(c.line_id))}</h2>
        <div class="diff-box">
          <div><strong>${tr("Cost Sheet Claimed:", "المنشأ في كشف التكلفة")}</strong> ${esc(token(c.claimed_origin))}</div>
          <div style="margin-top:4px;"><strong>${esc(docLabel(c.doc_type, c.doc_type.replace("_", " ").toUpperCase()))}</strong> ${excerpt(c.evidence_excerpt)}</div>
        </div>
        <p class="action-p">${esc(tr(c.action_taken, `يُظهر المستند منشأً مختلفاً (${token(c.conflicting_origin)}). استبعد النموذج الادّعاء إلى أن يؤكّد المصنع المنشأ.`))}</p>
        ${originalNote(c.action_taken, "الإجراء المسجّل بالإنجليزية")}
      </div>`;
  }

  // 2. HUMAN GATE: MISSING ORIGIN QUESTION
  if (v.status === "HOLD_MISSING_ORIGIN_FACTS" && v.blocking_questions.length) {
    const q = v.blocking_questions[0];
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${tr("Human Check Required", "بانتظار مراجعتك")}</span><span class="tag tag-amber">${token("+" + decimal(q.impact_if_originating_pct) + "%")} ${tr("impact", "الأثر المحتمل")}</span></div>
        <h2 class="action-h">${tr("Confirm the origin of", "أكّد منشأ المكوّن")} ${esc(token(q.line_id))}</h2>
        <p class="action-p">${isArabic() ? "أكّد بلد التصنيع وفق إقرار المورّد. الإجابة تعدّل النموذج فقط ولا تعتمد الشحنة." : esc(q.question_en)}</p>
        <p class="doc-preview rtl" dir="rtl" lang="ar" tabindex="0">${esc(isArabic() ? questionArabic(data, q) : q.question_ar)}</p>
        ${originalNote(q.question_en, "السؤال الأصلي بالإنجليزية")}
        <div class="stack" style="gap:8px;">
          <button class="btn btn-emerald" id="btn-r-confirm-ae">${tr("Confirm UAE Origin + Supplier Letter", "تأكيد المنشأ الإماراتي وإقرار المورّد")}</button>
          <button class="btn btn-ghost" id="btn-r-confirm-cn">${tr("Confirm China (Imported Part)", "تأكيد المنشأ الصيني للمكوّن المستورد")}</button>
        </div>
      </div>`;
  }

  // 3. BLOCKED INSUFFICIENT OPERATION / SIGNED-NOT-YET-IN-FORCE GUARDRAIL
  if (v.status === "BLOCKED_INSUFFICIENT_OPERATION") {
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${tr("Trade Rule Block", "شرط التصنيع")}</span><span class="tag tag-crimson">${tr("Blocked", "موقوف")}</span></div>
        <h2 class="action-h">${tr("Processing is insufficient for this model", "عملية التصنيع لا تكفي في هذا النموذج")}</h2>
        <p class="action-p">${esc(explanation(v))}</p>${originalNote(v.plain_english_summary)}
        <button class="btn btn-ghost" id="btn-r-sim-roast">${tr("Simulate Real UAE Manufacturing →", "محاكاة التصنيع في الإمارات ←")}</button>
      </div>`;
  }
  if (v.status === "HOLD_TREATY_NOT_IN_FORCE") {
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${esc(marketLabel(v.corridor, CORRIDOR_PORTS[v.corridor]?.market || v.corridor))}</span><span class="tag tag-amber">${tr("Held", "معلّق")}</span></div>
        <h2 class="action-h">${esc(localStatus(data.schedule_verdict || v, data.schedule_verdict?.headline || "Watchlist destination"))}</h2>
        <p class="action-p">${esc(explanation(data.schedule_verdict || v) || tr("Confirm current entry into force and treatment before considering relief.", "أكّد دخول الاتفاقية حيّز النفاذ قبل احتساب أي إعفاء."))}</p>
        <a class="btn btn-ghost" tabindex="0" href="${esc(marketPath(data.shipment))}">${tr("Check the destination record →", "مراجعة بيانات الوجهة ←")}</a>
        <details class="model-note">
          <summary>${tr("Original planning assumptions", "فرضيات التخطيط الأصلية")}</summary>
          <p class="action-p">${tr("This illustration uses the original dates and rates. Keep any forecast out of pricing until verified.", "يعرض المثال تواريخ ونسب النموذج الأصلي. تحقّق منها قبل استخدام أي تقدير في التسعير.")}</p>
          <p class="action-p original-text" dir="ltr" lang="en">${esc(v.headline)}</p>
          <p class="action-p original-text" dir="ltr" lang="en">${esc(v.plain_english_summary)}</p>
        </details>
        <button class="btn btn-ghost" id="btn-r-back-in">${tr("Switch to the India model →", "الانتقال إلى نموذج الهند ←")}</button>
      </div>`;
  }
  if (v.status === "BLOCKED_DIRECT_CONSIGNMENT") {
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${tr("Transit Rule Block", "متطلبات العبور")}</span><span class="tag tag-crimson">${tr("Blocked", "موقوف")}</span></div>
        <h2 class="action-h">${esc(localStatus(v))}</h2>
        <p class="action-p">${esc(explanation(v))}</p>${originalNote(v.plain_english_summary)}
      </div>`;
  }

  // 4. RECOMMENDED LOCAL UAE SUPPLIERS + HELD BILINGUAL QUOTE DRAFT
  if ((v.status === "DOES_NOT_QUALIFY" || v.status === "BLOCKED_ORIGIN_CONTRADICTION") && v.swap_plans.length) {
    const plan = v.swap_plans[0];
    const sw = plan.swaps[0];
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${tr("Supplier leads · estimates", "مورّدون محتملون · تقديرات")}</span><span class="tag tag-emerald">${tr("Make in UAE", "صناعة إماراتية")}</span></div>
        <h2 class="action-h">${tr("Model a switch · net", "صافي الوفر المقدّر عند الاستبدال")} ${fmtAED(plan.net_savings_per_shipment_aed)}</h2>
        <p class="action-p">${tr("Lifts regional value content from", "ترتفع نسبة القيمة الإقليمية من")} <strong>${fmtPct(v.best_rvc_pct)}</strong> ${tr("to", "إلى")} <strong>${fmtPct(plan.new_best_rvc_pct)}</strong>. ${tr("Est. switch cost", "تكلفة الاستبدال المقدّرة")} ${fmtAED(plan.estimated_switch_cost_aed)} ${tr("vs", "مقابل وفر في الرسوم قدره")} ${fmtAED(plan.duty_saved_per_shipment_aed)}${tr(" tax saved.", ".")}</p>
        <div class="sup-list">
          ${sw.recommended_suppliers
            .map(
              (sup, i) => `
            <div class="sup-row">
              <div>
                <div class="sup-name">${excerpt(sup.name)}</div>
                <div class="sup-sub"><bdi>${esc(locationLabel(sup.zone_or_city))}</bdi> · ${tr("Est.", "تقدير")} ${token("+" + sup.indicative_price_delta_pct + "%")} · ${sup.estimated_lead_time_days}${tr("d", " يوم")}</div>
              </div>
              <button class="btn ${i === 0 ? "btn-emerald" : "btn-ghost"} btn-xs btn-r-swap" data-plan="${esc(plan.plan_id)}" data-line="${esc(sw.line_id)}" data-sup="${esc(sup.supplier_id)}" aria-label="${tr("Apply", "تطبيق")} ${esc(sup.name)}">${tr("Apply", "تطبيق")}</button>
            </div>`
            )
            .join("")}
        </div>
      </div>`;

    if (data.rfq_drafts && data.rfq_drafts.length) {
      const rfq = data.rfq_drafts[0];
      html += `
        <div class="action-section">
          <div class="section-kicker"><span>${tr("Draft Quote &amp; Origin Request", "مسوّدة طلب عرض سعر وإقرار منشأ")}</span><span class="tag tag-amber">${tr("Held Unsent", "لم تُرسل")}</span></div>
          <div class="row-between">
            <div class="seg" role="group" aria-label="${tr("Draft language", "لغة المسوّدة")}">
              <button class="${state.rfqLang === "en" ? "active" : ""}" data-lang="en" lang="en" dir="ltr" aria-pressed="${state.rfqLang === "en"}">English</button>
              <button class="${state.rfqLang === "ar" ? "active" : ""}" data-lang="ar" aria-pressed="${state.rfqLang === "ar"}" dir="rtl" lang="ar">العربية</button>
            </div>
            <button class="btn btn-ghost btn-xs" id="btn-copy-rfq">${tr("Copy Draft", "نسخ المسوّدة")}</button>
          </div>
          <pre class="doc-preview ${state.rfqLang === "ar" ? "rtl" : ""}" id="rfq-box" tabindex="0" role="region" aria-label="${state.rfqLang === 'ar' ? 'طلب عرض سعر' : 'Draft quote request'}" lang="${state.rfqLang}" dir="${state.rfqLang === "ar" ? "rtl" : "ltr"}">${esc(
            state.rfqLang === "ar" ? `${rfq.subject_ar}\n\n${rfq.body_ar}` : `${rfq.subject_en}\n\n${rfq.body_en}`
          )}</pre>
        </div>`;
    }
  }

  const proposal=data.current_review.hs_proposal
  if(proposal){
    html+=`<div class="action-section">
      <div class="section-kicker"><span>${tr("Check classification", "مراجعة التصنيف")}</span></div>
      <p class="action-p">${tr("Your cost sheet has", "رمز السلعة في كشف التكلفة")} ${esc(token(data.shipment.product_hs_code))}. ${esc(token(proposal.doc_ids.join(', ')))} ${tr("use", "تستخدم الرمز")} ${esc(token(proposal.hs))}. ${tr("Confirm the product and destination before using the longer code.", "تحقّق من المنتج والوجهة قبل اعتماد الرمز الأطول.")}</p>
      <button class="btn btn-ghost" id="confirm-code">${tr("Use", "استخدام")} ${esc(token(proposal.hs))} ${tr("and recheck", "وإعادة الفحص")}</button>
    </div>`
  }
  if(v.status==="QUALIFIES"&&!data.receipt_bundle && !data.current_review.planning_allowed){
    html+=`<div class="action-section"><h2 class="action-h">${tr("Draft signature on hold", "توقيع المسوّدة معلّق")}</h2><p class="action-p">${tr("Reconcile document fields before signing.", "طابق الحقول المتعارضة في المستندات قبل التوقيع.")}</p><button class="btn btn-ghost" id="view-checks">${tr("Review checks", "مراجعة الفحوص")}</button></div>`
  }else if(v.status==="QUALIFIES"&&!data.receipt_bundle){
    html += `<div class="action-section">
      <div class="section-kicker"><span>OpenOrigin · MCP</span></div>
      <h2 class="action-h">${tr("Review the modelled result", "راجع نتيجة النموذج")}</h2>
      <p class="action-p">${tr("A signature records this planning draft and its assumptions. Shipment approval stays in the agent.", "يوثّق التوقيع مسوّدة التخطيط وفرضياتها. اعتماد الشحنة يتطلب موافقة مستقلة في محادثة الوكيل.")}</p>
      <label class="draft-label">${tr("Reviewer name", "اسم المراجع")}<input id="draft-reviewer" maxlength="96" autocomplete="off" dir="auto" placeholder="${tr("Your name", "اسمك")}"></label>
      <button class="btn btn-emerald" id="sign-draft" ${state.signing === data ? "disabled" : ""}>${tr("Sign planning draft", "توقيع مسوّدة التخطيط")}</button>
      <p class="action-p" role="status" id="draft-result"></p></div>`
  }
  if(["HOLD_EVIDENCE", "HOLD_CLASSIFICATION", "HOLD_SCOPE", "HOLD_TRQ_AUTH_REQUIRED", "EXCLUDED_FROM_CEPA"].includes(v.status)){
    html += `<div class="action-section"><h2 class="action-h">${esc(localStatus(v))}</h2><p class="action-p">${esc(explanation(v))}</p>${originalNote(v.plain_english_summary)}<button class="btn btn-ghost" id="complete-input">${tr("Edit shipment", "تعديل الشحنة")}</button></div>`
  }
  // 5. QUALIFIES -> DUBAI CHAMBER COO DOSSIER + INLINE ED25519 TAMPER TEST
  if (v.status === "QUALIFIES" && data.dossier_text && data.receipt_bundle) {
    state.lastSignedBundle = {
      dossier_text: data.dossier_text,
      receipt: data.receipt_bundle.receipt,
      public_key_hex: data.receipt_bundle.public_key_hex,
      bom_sha256: v.bom_sha256,
    };
    const codes = Object.entries(v.customs_filing_codes)
      .slice(0, 4)
      .map(([k, val]) => `<div class="trace-row"><span class="muted" style="white-space:nowrap;">${esc(filingLabel(k, formatFilingKey(k)))}</span><span class="mono" style="text-align:end;">${excerpt(val)}</span></div>`)
      .join("");

    html += `
      <div class="action-section">
        <div class="section-kicker"><span>${tr("Pre-submission draft", "مسوّدة قبل التقديم")}</span><span class="tag tag-emerald">${tr("Digitally Sealed", "مختومة رقمياً")}</span></div>
        <h2 class="action-h">${tr("Signed planning dossier", "ملف التخطيط الموقّع")}</h2>
        <div class="stack" style="gap:5px;">${codes}</div>
      </div>

      <div class="action-section">
        <div class="section-kicker"><span>${tr("Verify draft integrity", "التحقق من سلامة المسوّدة")}</span></div>
        <div class="proof-strip ${state.inlineTampered ? "tampered" : ""}">
          <div style="font-weight:600; font-size:12.5px; color:${state.inlineTampered ? "var(--crimson)" : "var(--emerald)"};">
            ${state.inlineTampered ? tr("✕ TAMPER DETECTED — Signature Rejected", "✕ اكتُشف تعديل ورُفض التوقيع") : tr("✓ Original · Seal ", "✓ النص الأصلي · الختم ") + token(data.receipt_bundle.receipt.dossier_sha256.slice(0, 14)) + "…"}
          </div>
          <div class="row-gap">
            <button class="btn ${state.inlineTampered ? "btn-emerald" : "btn-ghost"} btn-xs" id="btn-inline-tamper">
              ${state.inlineTampered ? tr("Restore Valid", "استعادة الأصل") : tr("Tamper Test", "اختبار العبث")}
            </button>
            <button class="btn btn-ghost btn-xs" id="btn-dl-dossier">${tr("Summary .txt", "الملخّص (.txt)")}</button>
            <button class="btn btn-ghost btn-xs" id="btn-dl-receipt">${tr("Seal .json", "الختم (.json)")}</button>
            <button class="btn btn-ghost btn-xs" id="btn-dl-key">${tr("Key .txt", "المفتاح (.txt)")}</button>
          </div>
        </div>
        ${isArabic() ? '<span id="signed-language" class="muted">نصّ الملف الموقّع بالإنجليزية</span>' : ""}
        <pre class="doc-preview" tabindex="0" lang="en" dir="ltr" role="region" ${tr('aria-label="Planning dossier preview"', 'aria-labelledby="signed-language"')}>${esc(state.inlineTampered ? data.dossier_text + " [edited]" : data.dossier_text)}</pre>
      </div>

      <div class="action-section">
        <div class="section-kicker"><span>${tr("5-Year Customs Audit Pack", "حزمة التدقيق الجمركي لخمس سنوات")}</span><span class="tag tag-neutral">${tr("5-Yr Record", "سجلّ 5 سنوات")}</span></div>
        <div class="vault-box">
          <input type="text" id="vault-decl-ref" dir="auto" aria-label="${tr("Supplier letter reference", "مرجع إقرار المورّد")}" placeholder="${tr("Supplier letter ref (e.g. CAPACO-2027.pdf)", "مرجع إقرار المورّد مثل CAPACO-2027.pdf")}" />
          <button class="btn btn-primary btn-xs" id="btn-dl-vault">${tr("Download 5-Year Audit Pack (.json)", "تنزيل حزمة التدقيق لخمس سنوات (.json)")}</button>
        </div>
      </div>`;
  }

  if (data.schedule_verdict && v.status !== "HOLD_TREATY_NOT_IN_FORCE") {
    const screen = data.schedule_verdict
    html += `<details class="model-note">
      <summary>${tr("Destination check", "فحص الوجهة")} · ${esc(token(v.corridor))}</summary>
      <strong>${esc(localStatus(screen))}</strong>
      <p class="action-p">${esc(explanation(screen))}</p>${originalNote(screen.plain_english_summary)}
      <a class="btn btn-ghost" tabindex="0" href="${esc(marketPath(data.shipment))}">${tr("Inspect the tariff and evidence →", "فحص التعرفة والأدلة ←")}</a>
    </details>`
  }
  const archived = state.scenarios.find(sample=>sample.id===state.activeId)?.original_brief
  html += `
    <details class="trace-foot">
      <summary>${tr("Run log", "سجلّ الفحص")} · ${token(data.telemetry.total_duration_ms)} ${tr("ms", "مللي ثانية")} · ${token("US$" + data.telemetry.estimated_cost_usd.toFixed(5))} · ${token("BOM " + v.bom_sha256.slice(0, 10))}</summary>
      <div class="trace-items">
        ${data.trace.map((t) => `<div class="trace-row"><span>${t.step}. ${esc(workspaceLanguage.stageLabel(t.stage))}</span><span class="mono">${token(t.duration_ms)}${tr("ms", " مللي ثانية")}</span></div>`).join("")}
      </div>
      ${archived?`<details class="source-note" data-original-brief>
        <summary>${tr("Original exercise brief · archive", "وصف التمرين الأصلي · الأرشيف")} · ${esc(archived.archive)}</summary>
        <p class="action-p">${tr("Historical wording. Use the results above for this run. Check suppliers, rates and eligibility separately.",
          "النص التاريخي للتمرين. استخدم النتائج أعلاه لهذا الفحص وتحقق من الموردين والرسوم والأهلية بشكل مستقل.")}</p>
        <strong class="original-text" lang="en" dir="ltr">${esc(archived.title)}</strong>
        <p class="original-text" lang="en" dir="ltr">${esc(archived.summary)}</p>
      </details>`:''}
    </details>`;

  host.innerHTML = html;
  restore()

  // Bind right-rail events
  host.querySelectorAll(".btn-r-swap").forEach((b) => {
    b.addEventListener("click", () => applySwap(b.dataset.plan, { [b.dataset.line]: b.dataset.sup }));
  });
  const cAE = host.querySelector("#btn-r-confirm-ae");
  if (cAE) cAE.addEventListener("click", () => resolveOrigin(v.blocking_questions[0].line_id, "AE", true));
  const cCN = host.querySelector("#btn-r-confirm-cn");
  if (cCN) cCN.addEventListener("click", () => resolveOrigin(v.blocking_questions[0].line_id, "CN", true));

  const simRoast = host.querySelector("#btn-r-sim-roast");
  if (simRoast) {
    simRoast.addEventListener("click", () => {
      runCheck({...state.shipment, manufacturing_operation: "roasting_conching_processing"})
    });
  }
  const backIn = host.querySelector("#btn-r-back-in");
  if (backIn) {
    backIn.addEventListener("click", () => {
      runCheck({...state.shipment, destination_corridor: "UAE-IN"})
    });
  }
  host.querySelectorAll(".seg button").forEach((b) => {
    b.addEventListener("click", () => {
      state.rfqLang = b.dataset.lang;
      state.rfqChosen = true
      renderRight();
    });
  });
  const btnCopy = host.querySelector("#btn-copy-rfq");
  if (btnCopy) {
    btnCopy.addEventListener("click", async () => {
      await navigator.clipboard.writeText(host.querySelector("#rfq-box").textContent);
      btnCopy.textContent = tr("Copied ✓", "تمّ النسخ ✓");
      setTimeout(() => (btnCopy.textContent = tr("Copy Draft", "نسخ المسوّدة")), 1300);
    });
  }
  host.querySelector('#confirm-code')?.addEventListener('click',()=>{
    runCheck({...state.shipment, product_hs_code: proposal.hs})
  })
  host.querySelector('#view-checks')?.addEventListener('click',()=>{
    state.centerTab='docs'
    renderCenter()
    document.querySelector('.ctab.active').focus()
    document.querySelector('.ctab.active').scrollIntoView({block:'nearest'})
  })
  host.querySelector('#complete-input')?.addEventListener('click',openEditDrawer)
  host.querySelector('#sign-draft')?.addEventListener('click',async e=>{
    if (document.getElementById("canvas-center").getAttribute("aria-busy") === "true") {
      host.querySelector("#draft-result").textContent = tr("Wait for the planning result before signing.", "انتظر اكتمال حساب النتيجة قبل التوقيع.")
      return
    }
    const reviewer_name=host.querySelector('#draft-reviewer').value.trim()
    if(!reviewer_name){ host.querySelector('#draft-result').textContent=tr("Enter a reviewer name to sign.", "أدخل اسم المراجع للتوقيع.");return }
    if (state.signing === data) return
    state.signing = data
    e.currentTarget.disabled=true
    try{
      const signed=await rpcTool('sign_openorigin_dossier',{shipment:state.shipment,reviewer_name,expected_bom_sha256:v.bom_sha256,basis:'planning'})
      if(state.result!==data)return
      if(!signed.signed){host.querySelector('#draft-result').textContent=tr(signed.reason, "تعذّر توقيع المسوّدة. راجع أدلة الشحنة وشروط التوقيع.");return}
      data.dossier_text=signed.dossier_text
      data.receipt_bundle={receipt:signed.receipt,public_key_hex:signed.public_key_hex}
      state.inlineTampered=false; renderRight()
    } catch (error) {
      if (state.signing === data) warn(error.message)
    } finally {
      if (state.signing === data) {
        state.signing = null
        const button = host.querySelector("#sign-draft")
        if (button) button.disabled = false
      }
    }
  })
  host.querySelector('#btn-dl-key')?.addEventListener('click',()=>downloadText('public-key.txt',data.receipt_bundle.public_key_hex))
  const btnTamper = host.querySelector("#btn-inline-tamper");
  if (btnTamper) {
    btnTamper.addEventListener("click", async () => {
      const verify = await rpcTool('verify_openorigin_receipt',{dossier_text:data.dossier_text+(state.inlineTampered?"":" [edited]"),
        ...data.receipt_bundle,expected_bom_sha256:v.bom_sha256})
      if(state.result!==data)return
      state.inlineTampered = !verify.valid;
      
      renderRight();
    });
  }
  const dlD = host.querySelector("#btn-dl-dossier");
  if (dlD && state.lastSignedBundle) {
    dlD.addEventListener("click", () => downloadText(`${v.shipment_id}-coo-dossier.txt`, state.lastSignedBundle.dossier_text));
  }
  const dlR = host.querySelector("#btn-dl-receipt");
  if (dlR && state.lastSignedBundle) {
    dlR.addEventListener("click", () =>
      downloadText(`${v.shipment_id}.openorigin.json`, JSON.stringify({ receipt: state.lastSignedBundle.receipt, public_key_hex: state.lastSignedBundle.public_key_hex }, null, 2))
    );
  }
  const dlV = host.querySelector("#btn-dl-vault");
  if (dlV) {
    dlV.addEventListener("click", async () => {
      dlV.textContent = tr("Sealing 5-Yr Vault…", "جارٍ ختم الحزمة…");
      const declRef = host.querySelector("#vault-decl-ref")?.value || "";
      const vault = await safeFetch("/api/planning/audit-vault", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shipment: state.shipment, supplier_declaration_ref: declRef, proof: {dossier_text:data.dossier_text, ...data.receipt_bundle} }),
      }).then((r) => r.json());
      downloadText(`${v.shipment_id}-5yr-audit-vault.json`, JSON.stringify(vault, null, 2));
      dlV.textContent = tr("5-Yr Vault Downloaded ✓", "نُزّلت حزمة التدقيق ✓");
      setTimeout(() => (dlV.textContent = tr("Download 5-Yr Audit Response Pack (.json)", "تنزيل حزمة التدقيق لخمس سنوات (.json)")), 1800);
    });
  }
}

function downloadText(filename, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

/* --- Modals & Slide-Over Handlers --- */
// A real modal keeps keyboard focus in the active tool and restores it on close.
let opener
let importRequest = 0
let triageRequest = 0
function openOverlay(id) {
  const dialog = document.getElementById(id)
  opener = document.activeElement
  dialog.classList.remove("hidden")
  dialog.showModal()
  dialog.querySelector(".modal-head h2").focus({preventScroll: true})
  const body = dialog.querySelector(".modal-body, .slideover-body")
  if (body) body.scrollTo(0, 0)
}
function closeOverlay(id) {
  const dialog = document.getElementById(id)
  if (id === "drop-overlay") importRequest++
  if (id === "triage-overlay") triageRequest++
  dialog.querySelector(".dialog-alert")?.remove()
  if (id === "verifier-overlay") clearVerification()
  if (dialog.open) dialog.close()
  dialog.classList.add("hidden")
  if (opener?.isConnected) opener.focus({preventScroll: true})
  opener = null
  if (id === "agent-desk-overlay") document.getElementById("agent-desk-body").replaceChildren()
}

document.querySelectorAll("[data-close]").forEach(b => b.addEventListener("click", () => closeOverlay(b.dataset.close)))
document.querySelectorAll("dialog.overlay").forEach(dialog => {
  dialog.addEventListener("click", e => { if (e.target === dialog) closeOverlay(dialog.id) })
  dialog.addEventListener("cancel", e => { e.preventDefault(); closeOverlay(dialog.id) })
  const button = document.querySelector('[aria-controls="' + dialog.id + '"]')
  if (button) button.setAttribute("aria-haspopup", "dialog")
})

function openEditDrawer() {
  const s = state.shipment;
  document.getElementById("e-corridor").value = s.destination_corridor;
  document.getElementById("e-hs").value = s.product_hs_code;
  document.getElementById("e-annual").value = s.annual_shipments;
  document.getElementById("e-product").value = s.product_name;
  document.getElementById("e-fob").value = s.fob_value_aed;
  document.getElementById("e-exw").value = s.ex_works_value_aed ?? "";
  document.getElementById("e-labor").value = s.direct_labor_aed ?? "";
  document.getElementById("e-overhead").value=s.direct_overhead_aed ?? ""
  document.getElementById("e-final").value=s.confirmed_final_manufacture_uae==null ? "" : s.confirmed_final_manufacture_uae?"yes":"no"
  document.getElementById("e-op").value = s.manufacturing_operation;
  document.getElementById("e-exporter").value = s.exporter_name;
  document.getElementById("e-zone").value = s.exporter_zone;
  numberEditors(document.getElementById("edit-overlay"))
  openOverlay("edit-overlay");
}

document.getElementById("btn-save-shipment").addEventListener("click", () => {
  for (const field of document.querySelectorAll('#edit-overlay input')) {
    if (!field.reportValidity()) return
  }
  const s = structuredClone(state.shipment)
  s.destination_corridor = document.getElementById("e-corridor").value;
  s.product_hs_code = latinDigits(document.getElementById("e-hs").value.trim()) || s.product_hs_code;
  s.annual_shipments = Number(numberText(document.getElementById("e-annual")));
  s.product_name = document.getElementById("e-product").value.trim() || s.product_name;
  s.fob_value_aed = Number(numberText(document.getElementById("e-fob")));
  const exw = numberText(document.getElementById("e-exw"));
  s.ex_works_value_aed = exw ? Number(exw) : null;
  s.direct_labor_aed = Number(numberText(document.getElementById("e-labor")) || 0)
  s.direct_overhead_aed = Number(numberText(document.getElementById("e-overhead")) || 0)
  const manufacturing=document.getElementById("e-final").value
  s.confirmed_final_manufacture_uae=manufacturing ? manufacturing==="yes" : null
  s.manufacturing_operation = document.getElementById("e-op").value||s.manufacturing_operation;
  s.exporter_name = document.getElementById("e-exporter").value.trim() || s.exporter_name;
  s.exporter_zone = document.getElementById("e-zone").value.trim() || s.exporter_zone;
  closeOverlay("edit-overlay");
  runCheck(s)
});

/* --- Drop BOM / Messy Note Modal --- */
document.getElementById("btn-open-drop").addEventListener("click", () => openOverlay("drop-overlay"));
function refreshImport() {
  ++importRequest
  warn("")
  const field = document.getElementById("upload-feedback")
  field.className = "hidden"
  field.textContent = ""
}
document.getElementById("messy-note-input").addEventListener("input", refreshImport)
document.getElementById("use-live-llm").addEventListener("change", refreshImport)
document.getElementById("btn-sample-note").addEventListener("click", () => {
  refreshImport()
  document.getElementById("messy-note-input").value = isArabic() ?
    "السلام عليكم، شحنة مصل للعناية بالبشرة HS ٣٣٠٤٩٩٩٠ من مدينة دبي الصناعية إلى مومباي في الهند. قيمة التصدير ٥٨٠٬٠٠٠ درهم.\n- مركّب ببتيدات HS ٢٩٣٦٫٩٠ من فرنسا ١٩٥٬٠٠٠ درهم\n- عبوات بمضخة HS ٣٩٢٣٫٣٠ من الصين ١٣٥٬٠٠٠ درهم\n- مثبّت بوليمري HS ٣٤٠٢٫٤٢ من ألمانيا ٦٢٬٠٠٠ درهم\n- عطر العود HS ٣٣٠٢٫٩٠ من الإمارات ٤٨٬٠٠٠ درهم" :
    "السلام عليكم — Exporting brightening serum HS 33049990 from Dubai Industrial City to Mumbai, India. FOB AED 580,000.\n" +
    "- Peptide active base HS 2936.90 from France AED 195,000\n" +
    "- Airless cosmetic pump bottles HS 3923.30 from China AED 135,000\n" +
    "- Stabilizer polymer HS 3402.42 from Germany AED 62,000\n" +
    "- Oud fragrance blend HS 3302.90 from UAE AED 48,000 (verified)";
});

document.getElementById("btn-parse-note").addEventListener("click", async () => {
  const raw_text = document.getElementById("messy-note-input").value.trim();
  if (!raw_text) { warn(tr("Paste a shipment note first.", "الصق رسالة الشحن أولاً.")); return }
  const sequence = ++importRequest
  const btn = document.getElementById("btn-parse-note");
  btn.textContent = tr("Extracting…", "جارٍ استخراج البيانات…");
  btn.disabled = true;
  try {
    const parsed = await safeFetch("/api/parse-note", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_text, use_live_llm: document.getElementById("use-live-llm").checked }),
    }).then((r) => r.json());
    if (sequence === importRequest) await useImport(parsed.shipment, sequence)
  } catch (error) {
    if (sequence === importRequest) warn(error.message)
  } finally {
    btn.textContent = tr("Read & Check Origin", "قراءة الرسالة وفحص المنشأ");
    btn.disabled = false;
  }
});

async function handleUploadedFile(file) {
  if (!file) return
  refreshImport()
  const sequence = importRequest
  const fd = new FormData()
  fd.append("file", file)
  fd.append("use_live_llm", String(document.getElementById("use-live-llm").checked))
  try {
    const resp = await safeFetch("/api/upload-bom", {method: "POST", body: fd})
    const result = await resp.json()
    if (sequence === importRequest) await useImport(result.shipment, sequence)
  } catch (error) {
    if (sequence !== importRequest) return
    const fb = document.getElementById("upload-feedback")
    fb.className = "verify-fail"
    fb.textContent = feedback(error.message, tr("Could not read that file. Please check the format or paste the text below.", "تعذّر قراءة الملف. تحقّق من صيغته أو الصق النص أدناه."))
    fb.scrollIntoView({block: "nearest"})
  }
}

async function useImport(shipment, sequence) {
  const result = await planning(shipment)
  if (sequence !== importRequest) return
  ++edition
  document.getElementById("canvas-center").removeAttribute("aria-busy")
  closeOverlay("drop-overlay")
  useResult(result, {id: null})
}

document.getElementById("bom-file-input").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  await handleUploadedFile(file);
  e.target.value = "";
});

const dropzoneEl = document.getElementById("file-dropzone");
if (dropzoneEl) {
  dropzoneEl.addEventListener("dragover", (e) => { e.preventDefault(); dropzoneEl.style.borderColor = "var(--emerald)"; });
  dropzoneEl.addEventListener("dragleave", () => { dropzoneEl.style.borderColor = ""; });
  dropzoneEl.addEventListener("drop", async (e) => {
    e.preventDefault();
    dropzoneEl.style.borderColor = "";
    const file = e.dataTransfer?.files?.[0];
    await handleUploadedFile(file);
  });
}

/* --- Connect MCP / API Modal --- */
document.getElementById("btn-open-protocol").addEventListener("click", () => {
  openOverlay("protocol-overlay");
  renderProtocolTab();
});
document.querySelectorAll(".mtab").forEach((t) => {
  t.addEventListener("click", () => {
    document.querySelectorAll(".mtab").forEach((x) => x.classList.toggle("active", x === t));
    state.protocolTab = t.dataset.ptab;
    renderProtocolTab();
  });
});

async function renderProtocolTab() {
  const body = document.getElementById("protocol-body");
  body.scrollTo(0, 0)
  document.querySelectorAll(".mtab").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.ptab === state.protocolTab)))
  const origin = window.location.origin;

  if (state.protocolTab === "mcp") {
    const mcpConfig = JSON.stringify(
      { mcpServers: { "originbridge-uae-cepa": { url: `${origin}/mcp`, transport: "streamable-http" } } },
      null,
      2
    );
    body.innerHTML = `
      <p class="action-p">${tr("Connect your AI client to MCP tools for origin screening, tariff lookup, suppliers, English and Arabic quote requests, market radar, document checks, cost drift, classification, draft signing and verification. Draft signing requires an authorised caller. Only the case workflow can approve a pack.", "اربط المساعد بأدوات MCP لفحص المنشأ والتعرفة والمورّدين، وطلبات الأسعار باللغتين، ومقارنة الأسواق وفحص المستندات والتكلفة والتصنيف. توقيع المسوّدات يتطلّب صلاحية. اعتماد حزمة الشحنة يتمّ داخل ملف الشحنة فقط.")}</p>
      <pre class="code-dark" dir="ltr" aria-label="${tr("MCP configuration", "إعدادات الربط بأدوات MCP")}" role="region" tabindex="0">${esc(mcpConfig)}</pre>
      <div class="row-between">
        <span class="muted mono" dir="ltr">POST ${esc(origin)}/mcp · JSON-RPC</span>
        <div class="row-gap">
          <button class="btn btn-emerald btn-sm" id="btn-test-mcp">${tr("Run supplier lookup →", "البحث عن مورّد ←")}</button>
          <button class="btn btn-ghost btn-sm" id="btn-copy-mcp">${tr("Copy Config", "نسخ الإعدادات")}</button>
          <a tabindex="0" class="btn btn-ghost btn-sm" href="${localPath("/protocol")}" target="_blank" rel="noopener">${tr("Protocol guide ↗", "دليل البروتوكول ↖")}</a>
        </div>
      </div>
      <pre class="code-dark hidden" dir="ltr" id="mcp-live-out" aria-label="${tr("Supplier lookup result", "نتيجة البحث عن المورّدين")}" role="region" tabindex="0"></pre>
    `;
    body.querySelector("#btn-copy-mcp").addEventListener("click", (e) => {
      navigator.clipboard.writeText(mcpConfig);
      e.target.textContent = tr("Copied ✓", "تمّ النسخ ✓");
    });
    body.querySelector("#btn-test-mcp").addEventListener("click", async () => {
      const outEl = body.querySelector("#mcp-live-out");
      outEl.classList.remove("hidden");
      outEl.textContent = tr("Calling POST /mcp -> tools/call (find_uae_suppliers)...", "جارٍ البحث عبر find_uae_suppliers…");
      const resp = await fetch("/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 42,
          method: "tools/call",
          params: { name: "find_uae_suppliers", arguments: { corridor: "UAE-IN", category: "cosmetic_packaging", hs_code: "3923.30" } },
        }),
      }).then((r) => r.json());
      outEl.textContent = JSON.stringify(resp.result.structuredContent, null, 2);
    });
  } else if (state.protocolTab === "rest") {
    const curl = `curl -X POST ${origin}/api/v1/check \\\n  -H "Content-Type: application/json" \\\n  -d '{"shipment": {"exporter_name":"Al Noor DIP","destination_corridor":"UAE-IN","product_name":"Serum","product_hs_code":"33049990","fob_value_aed":650000,"bom_lines":[]}}'`;
    const docker = `docker build -t originbridge-uae-cepa .\ndocker run -p 8080:8080 originbridge-uae-cepa`;
    body.innerHTML = `
      <p class="action-p">${tr("Use the stateless check in your existing ERP or host the service in your own environment.", "نفّذ فحصاً مستقلاً من نظام تخطيط الموارد لديك أو استضف الخدمة في بيئتك الخاصة.")}</p>
      <div class="row-between"><strong>${tr("Web API Endpoint (/api/v1/check)", "نقطة اتصال واجهة البرمجة <bdi dir='ltr'>/api/v1/check</bdi>")}</strong><a tabindex="0" href="/docs" target="_blank" class="btn btn-ghost btn-xs">${tr("Open API Docs ↗", "مرجع البرمجة بالإنجليزية ↖")}</a></div>
      <pre class="code-dark" dir="ltr" aria-label="${tr("Example API request", "نموذج طلب برمجي")}" role="region" tabindex="0">${esc(curl)}</pre>
      <strong>${tr("1-Command Private Self-Host (MIT License)", "الاستضافة الخاصة برخصة MIT")}</strong>
      <pre class="code-dark" dir="ltr" aria-label="${tr("Self-host commands", "أوامر الاستضافة")}" role="region" tabindex="0">${esc(docker)}</pre>
    `;
  } else {
    if (!state.rulepack) state.rulepack = await safeFetch("/api/planning/rulepacks").then((r) => r.json());
    if (state.protocolTab !== "rulepack") return
    body.innerHTML = `
      <div class="row-between">
        <p class="action-p">${tr("Versioned planning assumptions and product rules", "إصدار فرضيات التخطيط وقواعد المنتجات")} (<span class="mono">${esc(state.rulepack.schema)}</span>).</p>
        <span class="tag tag-emerald mono">${esc(state.rulepack.rulepack_sha256.slice(0, 14))}…</span>
      </div>
      <pre class="code-dark" dir="ltr" aria-label="${tr("Planning rules", "قواعد التخطيط")}" role="region" tabindex="0" style="max-height:360px;">${esc(JSON.stringify(state.rulepack, null, 2))}</pre>
    `;
  }
}

/* --- Standalone Receipt Verifier Modal --- */
document.getElementById("btn-open-verifier").addEventListener("click", () => {
  clearVerification()
  if (state.lastSignedBundle) {
    document.getElementById("v-dossier").value = state.lastSignedBundle.dossier_text;
    document.getElementById("v-receipt").value = JSON.stringify(state.lastSignedBundle.receipt, null, 2);
    document.getElementById("v-pubkey").value = state.lastSignedBundle.public_key_hex;
    document.getElementById("v-bomhash").value = state.lastSignedBundle.bom_sha256;
  }
  openOverlay("verifier-overlay");
});

let verificationRequest = 0
function clearVerification() {
  verificationRequest++
  const banner = document.getElementById("verify-banner")
  banner.className = "hidden"
  banner.textContent = ""
}
document.getElementById("verifier-overlay").addEventListener("input", clearVerification)
async function verifyModalReceipt() {
  clearVerification()
  const sequence = verificationRequest
  const banner = document.getElementById("verify-banner");
  let receipt;
  try { receipt = JSON.parse(document.getElementById("v-receipt").value); }
  catch { banner.className = "verify-fail"; banner.textContent = tr("Invalid receipt JSON.", "صيغة إيصال JSON غير صالحة."); return; }
  const res = await safeFetch("/api/verify-receipt", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      dossier_text: document.getElementById("v-dossier").value,
      receipt,
      public_key_hex: document.getElementById("v-pubkey").value.trim(),
      expected_bom_sha256: document.getElementById("v-bomhash").value.trim() || null,
    }),
  }).then((r) => r.json());
  if (sequence !== verificationRequest) return
  banner.className = res.valid ? "verify-ok" : "verify-fail";
  banner.textContent = res.valid
    ? tr(`✓ SIGNATURE VALID (${res.profile}) — Dossier SHA-256 ${res.dossier_sha256.slice(0, 16)}… matches the supplied key.`,
      `✓ التوقيع صحيح مع المفتاح المقدّم (${res.profile}). بصمة الملف ${res.dossier_sha256.slice(0, 16)}…`)
    : tr(`✕ VERIFICATION FAILED: ${res.reasons.join(" · ")}`, "✕ فشل التحقق. راجع النص والإيصال والمفتاح العام والبصمة.")
  if (isArabic() && !res.valid) {
    const detail = document.createElement("span")
    detail.lang = "en"
    detail.dir = "ltr"
    detail.textContent = res.reasons.join(" · ")
    banner.append(document.createElement("br"), detail)
  }
}
document.getElementById("btn-modal-verify").addEventListener("click", verifyModalReceipt);
document.getElementById("btn-modal-tamper").addEventListener("click", () => {
  const el = document.getElementById("v-dossier");
  if (!el.value) return;
  el.value = el.value.includes("0.0%") ? el.value.replace("0.0%", "0.1%") : el.value + " ";
  verifyModalReceipt();
});

/* --- Upstream HS Code Triage Modal --- */
document.getElementById("btn-open-triage").addEventListener("click", () => {
  const qEl = document.getElementById("triage-query");
  if (!qEl.value && state.shipment) qEl.value = displayName(state.shipment.product_name);
  if (state.shipment) document.getElementById("triage-corridor").value = state.shipment.destination_corridor;
  openOverlay("triage-overlay");
  runHsTriage();
});
async function runHsTriage() {
  const sequence = ++triageRequest
  const q = document.getElementById("triage-query").value.trim();
  const corridor = document.getElementById("triage-corridor").value;
  const host = document.getElementById("triage-results");
  if (!q) {
    host.textContent = tr("Enter a product description first.", "أدخل وصف السلعة أولاً.")
    return
  }
  host.innerHTML = `<p class="muted">${tr("Checking 2027 UAE trade-deal schedules and excluded look-alikes…", "جارٍ فحص بنود نموذج 2027 والسلع المشابهة المستثناة…")}</p>`;
  const res = await safeFetch("/api/planning/triage-hs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ product_description: workspaceLanguage.catalogueQuery(q), corridor }),
  }).then((r) => r.json());
  if (sequence !== triageRequest) return
  host.innerHTML = `
    ${!res.candidates.length ? `<p>${tr("No matches in this shortlist. Try another description or a heading number.", "لا يوجد تطابق في دليل الأمثلة. جرّب وصفاً آخر أو رقم البند.")}</p>` : ""}
    ${res.candidates
      .map(
        (c) => `
      <div class="doc-card ${c.risk_tag === "EXCLUDED" ? "disc" : c.risk_tag === "PREFERENTIAL_0" ? "ok" : ""}">
        <div class="row-between">
          <div><span class="mono" style="font-weight:700; font-size:13px;">${tr("Code", "الرمز")} <bdi dir="ltr">${esc(c.hs8)}</bdi></span> · <strong>${esc(workspaceLanguage.productLabel(c))}</strong></div>
          <button class="btn btn-ghost btn-xs btn-use-hs" aria-label="${tr("Use code", "استخدام الرمز")} ${esc(c.hs8)}" data-hs="${esc(c.hs8)}">${tr("Use Code", "استخدام الرمز")}</button>
        </div>
        <div style="font-size:12px;"><strong>${tr("2027 Tariff Rule", "نموذج التعرفة لعام 2027")} (<bdi dir="ltr">${esc(c.corridor)}</bdi>)</strong> ${esc(workspaceLanguage.productTreatment(c))}</div>
        <div class="muted" style="font-size:11.5px;"><strong>${tr("Look-Alike Trap Watch:", "تنبيه للسلع المشابهة")}</strong> ${esc(workspaceLanguage.productCaution(c))}</div>
        ${originalNote([c.title, c.cepa_2027_treatment, c.adjacent_trap_warning].join(" · "), "الوصف والافتراضات بالنص الإنجليزي الأصلي")}
      </div>`
      )
      .join("")}
    <p class="muted" style="font-size:11px; margin:0;">${esc(tr(res.notice, "هذه رموز استرشادية فقط. أكّد البند الوطني الكامل مع مخلّص جمركي مرخّص قبل الاعتماد عليه."))}</p>
  `;
  host.querySelectorAll(".btn-use-hs").forEach((b) => {
    b.addEventListener("click", () => {
      closeOverlay("triage-overlay")
      runCheck({...state.shipment, product_hs_code: b.dataset.hs, destination_corridor: corridor})
    });
  });
}
document.getElementById("btn-run-triage").addEventListener("click", runHsTriage);
document.querySelectorAll(".triage-chip").forEach((b) => {
  b.addEventListener("click", () => {
    document.getElementById("triage-query").value = tr(b.dataset.q, b.dataset.ar);
    runHsTriage();
  });
});

/* --- Honest Benchmark Modal --- */
document.getElementById("btn-open-benchmark").addEventListener("click", () => {
  openOverlay("benchmark-overlay");
  showBenchmark("saved");
});

// Several historical tests recorded different outcomes for each branch.
// Preserve them as separate observations, including explicit zero rates.
function historicalOutcomes(record) {
  const labels = {
    status: tr("Outcome", "النتيجة"),
    status_without_trq: tr("Without quota authority", "دون تصريح الحصة"),
    status_with_trq: tr("With quota authority", "مع تصريح الحصة"),
    status_india_roasted: tr("India · roasted", "الهند · بعد التحميص"),
    status_simple_sorting: tr("Simple sorting", "الفرز البسيط"),
    ctc_passed_for_roasting: tr("Roasting transformation passed", "استوفى التحميص شرط التحوّل"),
    doc_audit_status: tr("Document review", "مراجعة المستندات"),
    copper_trq_status_without_auth: tr("Copper without quota authority", "النحاس دون تصريح الحصة"),
    effective_mfn_pct: tr("Effective MFN rate", "نسبة الدولة الأولى بالرعاية المطبّقة"),
    effective_cepa_pct: tr("Effective CEPA rate", "النسبة التفضيلية المطبّقة"),
    effective_cepa_pct_with_trq: tr("CEPA rate with quota", "نسبة الاتفاقية ضمن الحصة"),
    duty_saved_aed: tr("Model duty saving", "وفر الرسوم وفق النموذج"),
    duty_saved_aed_with_trq: tr("Model saving with quota", "الوفر ضمن الحصة وفق النموذج"),
    ics_rule_type: tr("ICS rule", "قاعدة نظام ICS"),
    free_zone_eligible: tr("Free zone eligible", "أهلية المنطقة الحرّة"),
  }
  const format = (key, value) => {
    if (typeof value === "boolean") return value ? tr("Yes", "نعم") : tr("No", "لا")
    if (key.includes("_aed")) return fmtAED(value)
    if (key.includes("_pct")) return fmtPct(value)
    return String(value).replaceAll("_", " ")
  }
  return Object.entries(labels)
    .filter(([key]) => record[key] != null)
    .map(([key, label]) => `<div class="trace-row" data-outcome="${key}">
      <dt>${label}</dt><dd><bdi ${key.includes("status") ? 'dir="ltr" lang="en"' : 'dir="auto"'}>${esc(format(key, record[key]))}</bdi></dd>
    </div>`).join("")
}

let benchmarkRequest = 0
async function showBenchmark(view) {
  const request = ++benchmarkRequest
  document.querySelectorAll("#bm-tabs button").forEach(b => {
    const selected = b.dataset.view === view
    b.setAttribute("aria-pressed", String(selected))
    b.classList.toggle("active", selected)
  })
  const host = document.getElementById("bm-body")
  const title = document.getElementById("bm-title")
  const sub = document.getElementById("bm-sub")
  host.scrollTo(0, 0)
  if (view === "saved") {
    title.textContent = tr("Saved comparison", "المقارنة المحفوظة")
    sub.textContent = tr("Original ten-case comparison from b63f6c4. Historical results are separate from current automated checks.", "عشر حالات من الإصدار b63f6c4. بقيت عناوين الحالات ورموز النتائج بالإنجليزية كما وردت في السجلّ الأصلي.")
    return renderBenchmarkModal()
  }
  const historical = view === "rulings"
  const url = historical ? "/api/planning/rulings" : "/api/v1/rulings-validation"
  title.textContent = historical ? tr("Historical ruling examples", "أمثلة من الأحكام السابقة") : tr("Current engineering checks", "الفحوص التقنية الحالية")
  sub.textContent = historical
    ? tr("Examples from the original archive. Citations, findings and model outcomes are reproduced as recorded. Confirm the current legal text separately.", "هذه أمثلة من الأرشيف. تُعرض المراجع والنتائج بنصّها الإنجليزي الأصلي. تحقّق من النص القانوني الساري بصورة مستقلة.")
    : tr("These checks compare the engine with written test expectations. They do not establish legal accuracy.", "تقارن الفحوص نتائج المحرّك بالتوقّعات المكتوبة للاختبارات. لا تثبت وحدها الدقّة القانونية.")
  host.innerHTML = `<p role="status">${tr("Loading results…", "جارٍ تحميل النتائج…")}</p>`
  try {
    const data = await safeFetch(url).then(r => r.json())
    if (request !== benchmarkRequest) return
    if (!data.available || !data.cases?.length) throw Error()
    const raw = `<a tabindex="0" class="btn btn-ghost btn-xs" target="_blank" rel="noopener" href="${url}">${tr("View data ↗", "عرض البيانات ↖")}</a>`
    if (historical) {
      host.innerHTML = `
        <div class="row-between">
          <strong role="status">${data.cases.length} ${tr("records · archive", "سجلّات · الأرشيف")} ${esc(token(data.archive))}</strong>
          ${raw}
        </div>
        ${data.cases.map(c => `
          <article class="doc-card ruling-record">
            <div class="row-between">
              <span class="mono" dir="ltr">${esc(c.id)}${c.hs_code ? " · HS " + esc(c.hs_code) : ""}</span>
              <span class="tag tag-neutral">${tr("Historical test", "اختبار سابق")} · ${c.passed === true ? tr("Passed", "نجح") : c.passed === false ? tr("Failed", "أخفق") : tr("No result", "لا نتيجة")}</span>
            </div>
            <h3 class="original-text" dir="ltr" lang="en">${esc(c.case_name)}</h3>
            <div class="original-text" dir="ltr" lang="en">${esc(c.forum_and_citation)}</div>
            <div class="muted original-text" dir="ltr" lang="en">${esc(c.statute)}</div>
            ${c.gap_caught_before_fix ? `<p><strong>${tr("Original issue", "الملاحظة الأصلية")}</strong> · ${excerpt(c.gap_caught_before_fix)}</p>` : ""}
            <dl class="ruling-outcomes" aria-label="${tr("Recorded outcomes", "النتائج المسجّلة")}">${historicalOutcomes(c)}</dl>
          </article>
        `).join("")}`
    } else {
      const passed = data.passed === data.total_cases && data.negative_control_rejected
      host.innerHTML = `
        <div class="row-between">
          <strong role="status">${esc(data.passed)} ${tr("of", "من")} ${esc(data.total_cases)} ${tr("checks passed", "فحصاً ناجحاً")} · ${esc(token(data.version))}</strong>
          ${raw}
        </div>
        <div class="doc-card ${passed ? "ok" : "disc"}">
          <strong>${tr("Negative control", "حالة الاختبار السلبية")} ${data.negative_control_rejected ? tr("rejected", "رُفضت كما هو متوقّع") : tr("needs review", "تحتاج إلى مراجعة")}</strong>
          ${Object.entries(data.topics || {}).map(([topic, count]) =>
            `<div class="trace-row"><span>${esc(tr(topic.replaceAll("_", " "), ({schedule:"التعرفة", origin_rule:"قاعدة المنشأ", quote:"عرض السعر", decision:"القرار"})[topic] || topic))}</span><strong>${esc(count)}</strong></div>`).join("")}
          ${data.cases.filter(c => c.passed !== true).map(c => `<div>${tr("Review", "مراجعة")} ${esc(token(c.id))}</div>`).join("")}
          <div class="muted">${esc(tr(data.scope, "النتائج المتوقّعة أعدّها الفريق يدوياً. لا تمثّل اعتماداً من مخلّص جمركي أو عميل أو اختباراً أعمى أو مقارنة بين النماذج."))}</div>${originalNote(data.scope)}
        </div>`
    }
  } catch {
    if (request === benchmarkRequest) host.innerHTML = `<p role="alert">${tr("Results unavailable. Select this view again to retry.", "النتائج غير متاحة. اختر هذا العرض لإعادة المحاولة.")}</p>`
  }
}

document.querySelectorAll("#bm-tabs button").forEach(b => b.addEventListener("click", () => showBenchmark(b.dataset.view)))

function renderBenchmarkModal() {
  const d = state.benchmark;
  const host = document.getElementById("bm-body");
  if (!d) { host.innerHTML = `<p class="muted">${tr("No benchmark results found.", "لا توجد نتائج مقارنة محفوظة.")}</p>`; return; }
  const ob = d.originbridge_totals;
  const llm = d.raw_llm_totals;
  document.getElementById("bm-title").textContent = tr(`Original benchmark · OriginBridge vs. ${d.benchmark_model}`, `المقارنة الأصلية بين OriginBridge و${token(d.benchmark_model)}`);

  host.innerHTML = `
    <div class="metric-strip" style="margin-bottom:8px;">
      <div class="metric-cell"><div class="metric-k">${tr("All checks passed", "اجتياز جميع الفحوص")}</div><div class="metric-v emerald">${ob.perfect}/${d.total_cases}</div><div class="metric-s">${tr("Raw", "النموذج")} ${esc(token(d.benchmark_model))}: ${llm.perfect}/${d.total_cases}</div></div>
      <div class="metric-cell"><div class="metric-k">${tr("2027 Tariff Math", "حساب رسوم 2027")}</div><div class="metric-v emerald">${ob.duty}/${d.total_cases}</div><div class="metric-s">${tr("Raw", "النموذج")} ${esc(token(d.benchmark_model))}: ${llm.duty}/${d.total_cases}</div></div>
      <div class="metric-cell"><div class="metric-k">${tr("Total Speed", "الوقت الإجمالي")}</div><div class="metric-v">${ob.total_ms ?? "—"} ${tr("ms", "مللي ثانية")}</div><div class="metric-s">${tr("Raw", "النموذج")} ${esc(token(d.benchmark_model))}: ${llm.total_ms ? (llm.total_ms / 1000).toFixed(1) + tr(" s", " ث") : "—"}</div></div>
      <div class="metric-cell"><div class="metric-k">${tr("Archived run", "الإصدار المؤرشف")}</div><div class="metric-v">b63f6c4</div><div class="metric-s">${tr("Original fixtures", "حالات الاختبار الأصلية")}</div></div>
    </div>
    <div class="bm-grid" tabindex="0" role="region" aria-label="${tr("Original comparison table", "جدول المقارنة الأصلي")}">
    <table class="bm-table" aria-label="${tr("Historical case results", "نتائج الحالات السابقة")}">
      <thead><tr><th>${tr("Enterprise Case", "حالة الشركة")}</th><th>${tr("Expected", "المتوقّع")}</th><th>OriginBridge</th><th>${tr("Raw", "النموذج")} ${esc(token(d.benchmark_model))}</th><th>${tr("Delta / Failure", "الفارق أو الإخفاق")}</th></tr></thead>
      <tbody>
        ${d.cases
          .map((c) => {
            const g = c.raw_llm || {};
            const fails = [];
            if (!g.status_ok) fails.push(`Status: ${g.pred_status}`);
            if (!g.rvc_ok) fails.push(`RVC: ${g.pred_rvc_pct}% vs ${c.expected.rvc_pct}%`);
            if (!g.duty_ok) fails.push(`Duty: ${fmtAED(g.pred_duty_aed)} vs ${fmtAED(c.expected.duty_aed)}`);
            if (!g.swap_ok) fails.push(`Swaps: ${(g.pred_swaps || []).join(",")}`);
            return `<tr>
              <td dir="ltr" lang="en"><strong>${esc(c.case_id)}</strong><div class="muted">${esc(c.title)}</div></td>
              <td class="mono"><bdi dir="ltr" lang="en">${esc(c.expected.status)}</bdi><div class="muted">${c.expected.rvc_pct}% · ${fmtAED(c.expected.duty_aed)}</div></td>
              <td><span class="tag ${c.originbridge?.all_ok ? "tag-emerald" : "tag-crimson"}">${c.originbridge?.all_ok ? tr("PASS", "ناجح") : tr("Check", "راجع")}</span></td>
              <td><span class="tag ${g.all_ok ? "tag-emerald" : "tag-crimson"}">${g.all_ok ? tr("PASS", "ناجح") : tr("FAIL", "إخفاق")}</span></td>
              <td style="color:${fails.length ? "var(--crimson)" : "var(--emerald)"};">${fails.length ? excerpt(fails.join(" · ")) : tr("Exact match", "تطابق تام")}</td>
            </tr>`;
          })
          .join("")}
      </tbody>
    </table></div>`;
}

// All shipment views use the same local cases and conversation history.
const overlay = document.getElementById('agent-desk-overlay')
const chatHost = document.getElementById('agent-desk-body')
const startCase = document.getElementById('btn-agent-new-case')
function showAgent(key='') {
  chatHost.innerHTML = `<iframe title="${tr("WhatsApp agent preview", "معاينة وكيل واتساب")}" allow="microphone \'self\'"></iframe>`
  const frame = chatHost.querySelector("iframe")
  // Escape doesn't cross frame boundaries. The agent's own open dialogs get
  // first refusal, then one further keypress returns to the parent workspace.
  frame.addEventListener("load", () => {
    const inner = frame.contentDocument
    inner?.addEventListener("keydown", e => {
      if (e.key !== "Escape" || e.defaultPrevented || e.isComposing || e.repeat) return
      if (!overlay.open || !frame.isConnected || inner.querySelector("dialog[open]")) return
      e.preventDefault()
      closeOverlay(overlay.id)
    })
  })
  frame.src = localPath("/whatsapp" + (key ? "?case=" + encodeURIComponent(key) : ""))
  startCase.textContent = tr("Another shipment", "شحنة أخرى")
}
function showOptions() {
  chatHost.innerHTML=`
    <div class="conversation-start">
      <h3>${tr("Work with the agent", "العمل مع الوكيل")}</h3>
      <p>${tr("Bring the current cost sheet into a private case, or start an exercise. Every contact and final signature needs your approval.", "انقل كشف التكلفة الحالي إلى ملف خاص أو ابدأ تجربة. كل تواصل والتوقيع النهائي يتطلّبان موافقتك.")}</p>
      <div class="chat-card">
        <strong>${esc(displayName(state.shipment?.product_name) || tr("Current shipment", "الشحنة الحالية"))} · ${esc(token(state.shipment?.destination_corridor || ""))}</strong>
        <p>${tr("The agent checks the exact materials, classification and deadlines again. Draft signatures and model estimates stay here.", "يعيد الوكيل فحص المواد والتصنيف والمواعيد. تبقى تواقيع المسوّدات وتقديرات النموذج في لوحة التخطيط.")}</p>
        <label>${tr("Delivery window in days", "مهلة التسليم بالأيام")} <input id="days" dir="ltr" type="number" min="1" max="180" step="1" value="15" required></label>
        <button class="btn btn-primary" data-work="current">${tr("Use this shipment", "استخدام هذه الشحنة")}</button>
      </div>
      <div class="chat-card">
        <strong>${tr("Supplier search · 15 days", "البحث عن مورّدين · 15 يوماً")}</strong>
        <p>${tr("Rank the original supplier directory for an Indian skincare shipment. Review the bilingual request, then supply a reply yourself.", "قارن مورّدي الدليل الأصلي لشحنة عناية بالبشرة إلى الهند. راجع الطلب باللغتين ثم أدخل ردّ المورّد بنفسك.")}</p>
        <button class="btn btn-emerald" data-work="named">${tr("Use named suppliers", "استخدام مورّدي الدليل")}</button>
      </div>
      <div class="chat-card">
        <strong>${tr("Original rescue · 12 days", "الإنقاذ الأصلي · 12 يوماً")}</strong>
        <p>${tr("Choose the reply yourself. Try the original CAPACO and MPI roles, ask for a missing declaration or bring a redacted PDF. All offers are simulated.",
          "اختر الرد بنفسك. جرّب دوري CAPACO وMPI أو اطلب الإقرار المفقود أو أرفق ملفاً منقحاً. جميع العروض تجريبية.")}</p>
        <button class="btn btn-ghost" data-work="founder">${tr("Choose the supplier replies", "اختيار ردود الموردين")}</button>
      </div>
      <div class="chat-card">
        <strong>${tr("Practice a late quote · 12 days", "تجربة عرض متأخّر · 12 يوماً")}</strong>
        <p>${tr("Work through an 18-day reply, switch suppliers, check proof and sign a pack with practice documents.", "راجع عرضاً بمهلة 18 يوماً، ثم غيّر المورّد وتحقّق من الأدلة ووقّع حزمة من مستندات تدريبية.")}</p>
        <button class="btn btn-ghost" data-work="practice">${tr("Start the exercise", "بدء التجربة")}</button>
      </div>
    </div>`
  numberEditors(chatHost)
  startCase.textContent = tr("Back to messages", "العودة للرسائل")
  for(const btn of chatHost.querySelectorAll('button[data-work]')) btn.addEventListener('click',async ()=>{
    const days=chatHost.querySelector('#days')
    if(btn.dataset.work==='current' && !days.reportValidity())return
    for(const el of chatHost.querySelectorAll('button'))el.disabled=true
    try {
      const before=await safeFetch('/api/cases/chat/state').then(r=>r.json())
      const current=btn.dataset.work==='current'
      const payload=current ? {shipment:state.shipment,bank_lc_max_lead_days:Number(numberText(days))} :
        {expected:before.active||'',mid:crypto.randomUUID(),text:btn.dataset.work === "named" ? tr("Source serum 15 days", "توريد السيروم 15") :
          btn.dataset.work==="founder"?tr("Original rescue","تجربة الإنقاذ الأصلية"):tr("Demo serum", "تجربة السيروم")}
      const response=await safeFetch(current?'/api/cases':'/api/cases/chat/message',{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
      }).then(r=>r.json())
      if(btn.isConnected)showAgent(current?response.case_id:response.active)
    }finally{for(const el of chatHost.querySelectorAll('button'))el.disabled=false}
  })
}
startCase.addEventListener('click',()=>chatHost.querySelector('iframe')?showOptions():showAgent())
document.getElementById('btn-open-agent-desk').addEventListener('click',()=>{
  openOverlay('agent-desk-overlay')
  showAgent()
})
init()
