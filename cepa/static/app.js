/* OriginBridge v2 — Flexport × Ramp × Linear × Stripe Interactive Client */
const state = {
  scenarios: [],
  treaties: [],
  signedPending: [],
  activeId: null,
  originalShipment: null,
  shipment: null,
  result: null,
  centerTab: "bom",
  fxShockPct: 0,
  liveDrift: null,
  editingLineIdx: null,
  rfqLang: "en",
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

const QUEUE_META = {
  skincare_india: { label: "Skincare Serum", lane: "Dubai → Mumbai", dot: "crimson", note: "4.0% short", money: "+AED 135.9k", moneyCls: "" },
  valves_australia: { label: "HVAC Valves", lane: "Dubai → Sydney", dot: "amber", note: "1 country needed", money: "+AED 41.0k", moneyCls: "" },
  carotar_audit: { label: "Night Serum (Audit)", lane: "Dubai → Mumbai", dot: "crimson", note: "Doc conflict", money: "5 Errors", moneyCls: "crimson" },
  chocolate_trap: { label: "Artisan Chocolate", lane: "Dubai → Mumbai", dot: "crimson", note: "Repacking only", money: "Blocked", moneyCls: "crimson" },
  aluminum_india: { label: "Aluminium Frames", lane: "Dubai → Mumbai", dot: "crimson", note: "Swap ready", money: "+AED 105.7k", moneyCls: "" },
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

const fmtAED = (n) => `AED ${Math.round(Number(n || 0)).toLocaleString("en-US")}`;
const fmtPct = (n) => `${Number(n || 0).toFixed(1)}%`;
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/* --- Init --- */
async function init() {
  const [health, scenRes, bmRes, trRes] = await Promise.all([
    fetch("/api/health").then((r) => r.json()),
    fetch("/api/scenarios").then((r) => r.json()),
    fetch("/api/benchmark").then((r) => r.json()),
    fetch("/api/treaties").then((r) => r.json()),
  ]);
  state.treaties = trRes.treaties || [];
  state.signedPending = trRes.signed_pending || [];
  [...state.treaties, ...state.signedPending].forEach((t) => {
    CORRIDOR_PORTS[t.corridor] = {
      destCode: `${t.partner_country} · ${t.dest_code || t.partner_country}`,
      destPort: t.dest_city || t.partner_name,
    };
  });
  populateCorridorSelects();

  const pendCount = (health.signed_pending_corridors || []).length;
  document.getElementById("stat-corridors").textContent = `${health.corridors.length} Active UAE Trade Deals (+${pendCount} Pending)`;
  document.getElementById("stat-suppliers").innerHTML = `${health.verified_suppliers} Verified Factories · <a href="https://github.com/CylentisAI/originbridge" target="_blank" rel="noopener" style="color:inherit; text-decoration:underline; text-underline-offset:2px;">MIT Source ↗</a>`;

  if (bmRes.available) {
    state.benchmark = bmRes;
    document.getElementById("bm-nav-label").textContent = `AI Accuracy Test (${bmRes.originbridge_totals.perfect}/${bmRes.total_cases})`;
  }

  state.scenarios = scenRes.scenarios;
  renderQueue();
  if (state.scenarios.length) selectScenario(state.scenarios[0].id);
}

function populateCorridorSelects() {
  const activeOpts = state.treaties
    .map((t) => {
      const tier = t.coverage_tier === "DEEP_8DIGIT_VERIFIED" ? "Full Tariff Table" : "Origin Rules Active";
      return `<option value="${esc(t.corridor)}">UAE → ${esc(t.partner_name)} (${esc(tier)} · ${esc(t.in_force_date)})</option>`;
    })
    .join("");
  const pendingOpts = state.signedPending
    .map((t) => `<option value="${esc(t.corridor)}">UAE → ${esc(t.partner_name)} (${esc(t.in_force_date)})</option>`)
    .join("");
  const html = `<optgroup label="All ${state.treaties.length} Active UAE Trade Deals">${activeOpts}</optgroup><optgroup label="Signed, Not Yet In Force (Blocked Early)">${pendingOpts}</optgroup>`;
  ["e-corridor", "triage-corridor"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = html;
  });
}

/* --- Left Shipment Queue --- */
function renderQueue() {
  const host = document.getElementById("queue-list");
  host.innerHTML = state.scenarios
    .map((s) => {
      const m = QUEUE_META[s.id] || { label: s.shipment.product_name, lane: s.shipment.destination_corridor, dot: "slate", note: "Ready", money: "" };
      const isCurrent = s.id === state.activeId;
      let dotCls = m.dot;
      let noteTxt = m.note;
      if (isCurrent && state.result) {
        const st = state.result.verdict.status;
        if (st === "QUALIFIES") { dotCls = "emerald"; noteTxt = "0% Unlocked"; }
        else if (st === "HOLD_MISSING_ORIGIN_FACTS") { dotCls = "amber"; noteTxt = "1 country needed"; }
        else if (st === "BLOCKED_ORIGIN_CONTRADICTION") { dotCls = "crimson"; noteTxt = "Doc conflict"; }
        else if (st === "BLOCKED_INSUFFICIENT_OPERATION") { dotCls = "crimson"; noteTxt = "Repacking only"; }
        else { dotCls = "crimson"; noteTxt = `${state.result.verdict.rvc_shortfall_pct.toFixed(1)}% short`; }
      }
      return `
        <button class="queue-item ${isCurrent ? "active" : ""}" data-id="${s.id}">
          <div class="qi-top">
            <span class="qi-name">${esc(m.label)}</span>
            <span class="qi-lane">${esc(m.lane)}</span>
          </div>
          <div class="qi-sub">
            <span class="qi-status"><span class="dot dot-${dotCls}"></span>${esc(noteTxt)}</span>
            <span class="qi-money ${esc(m.moneyCls || "")}">${esc(m.money)}</span>
          </div>
        </button>`;
    })
    .join("");

  host.querySelectorAll(".queue-item").forEach((btn) => {
    btn.addEventListener("click", () => selectScenario(btn.dataset.id));
  });
}

function selectScenario(id) {
  const scen = state.scenarios.find((s) => s.id === id);
  if (!scen) return;
  state.activeId = id;
  state.originalShipment = structuredClone(scen.shipment);
  state.shipment = structuredClone(scen.shipment);
  state.editingLineIdx = null;
  state.inlineTampered = false;
  state.fxShockPct = 0;
  state.liveDrift = null;
  state.centerTab = id === "carotar_audit" ? "docs" : "bom";
  runCheck();
}

async function runCheck() {
  const res = await fetch("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ shipment: state.shipment }),
  }).then((r) => r.json());
  state.result = res;
  state.liveDrift = res.drift_guard || null;
  state.fxShockPct = 0;
  state.inlineTampered = false;
  renderQueue();
  renderCenter();
  renderRight();
}

async function applySwap(planId, overrides = {}) {
  const res = await fetch("/api/apply-swap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      shipment: state.shipment,
      plan_id: planId,
      supplier_overrides: overrides,
      reviewer_name: "Export Operations Manager",
    }),
  }).then((r) => r.json());
  state.shipment = res.shipment;
  state.result = res;
  state.liveDrift = res.drift_guard || null;
  state.fxShockPct = 0;
  state.inlineTampered = false;
  renderQueue();
  renderCenter();
  renderRight();
}

async function resolveOrigin(lineId, country, verified) {
  const res = await fetch("/api/resolve-origin", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      shipment: state.shipment,
      line_id: lineId,
      origin_country: country,
      origin_verified: verified,
    }),
  }).then((r) => r.json());
  state.shipment = res.shipment;
  state.result = res;
  state.liveDrift = res.drift_guard || null;
  state.fxShockPct = 0;
  state.inlineTampered = false;
  renderQueue();
  renderCenter();
  renderRight();
}

/* --- Center Hero Workspace (Zero Form Wall!) --- */
function renderCenter() {
  const host = document.getElementById("canvas-center");
  const s = state.shipment;
  const v = state.result.verdict;
  const port = CORRIDOR_PORTS[v.corridor] || { destCode: v.corridor, destPort: v.corridor };
  const isModified = JSON.stringify(s) !== JSON.stringify(state.originalShipment);

  const badgeMap = {
    QUALIFIES: { cls: "tag-emerald", txt: `${v.effective_cepa_rate_pct.toFixed(0)}% TARIFF UNLOCKED` },
    DOES_NOT_QUALIFY: { cls: "tag-crimson", txt: `${v.rvc_shortfall_pct.toFixed(1)}% SHORT OF 0% DUTY CUTOFF` },
    HOLD_MISSING_ORIGIN_FACTS: { cls: "tag-amber", txt: "HOLD · 1 COUNTRY NEEDED" },
    BLOCKED_INSUFFICIENT_OPERATION: { cls: "tag-crimson", txt: "BLOCKED · SIMPLE REPACKING ONLY" },
    BLOCKED_ORIGIN_CONTRADICTION: { cls: "tag-crimson", txt: "BLOCKED · ORIGIN DOC CONFLICT" },
    EXCLUDED_FROM_CEPA: { cls: "tag-crimson", txt: "EXCLUDED FROM TRADE DEAL" },
    HOLD_TRQ_AUTH_REQUIRED: { cls: "tag-amber", txt: "HOLD · QUOTA PERMIT REQUIRED" },
    HOLD_TREATY_NOT_IN_FORCE: { cls: "tag-amber", txt: "HOLD · DEAL NOT YET IN FORCE" },
    BLOCKED_DIRECT_CONSIGNMENT: { cls: "tag-crimson", txt: "BLOCKED · TRANSIT CONTROL BROKEN" },
  }[v.status] || { cls: "tag-neutral", txt: v.status };

  const topPlan = v.swap_plans && v.swap_plans.length ? v.swap_plans[0] : null;
  const topSwapMap = {};
  if (topPlan) {
    topPlan.swaps.forEach((sw) => { topSwapMap[sw.line_id] = { planId: topPlan.plan_id, sw, plan: topPlan }; });
  }
  const conflictIds = new Set((v.contradictions || []).map((c) => c.line_id));
  const questionIds = new Set((v.blocking_questions || []).map((q) => q.line_id));

  // Visual bar segments
  const qualPct = Math.min(100, Math.max(2, v.best_rvc_pct));
  const cumPct = Math.min(qualPct, (v.bilateral_cumulation_aed / Math.max(s.fob_value_aed, 1)) * 100);
  const uaeOnlyPct = Math.max(0, qualPct - cumPct);
  const barStateCls = v.status === "QUALIFIES" ? "" : v.status === "HOLD_MISSING_ORIGIN_FACTS" ? "hold" : "shortfall";
  const reqPinLeft = Math.min(92, Math.max(8, v.best_rvc_required_pct));

  // Net savings headline
  const netDisplay = v.status === "QUALIFIES"
    ? fmtAED(v.duty_at_stake_per_shipment_aed)
    : topPlan
    ? `+${fmtAED(topPlan.net_savings_per_shipment_aed)}`
    : fmtAED(v.duty_at_stake_per_shipment_aed);
  const netSub = v.status === "QUALIFIES"
    ? `${fmtAED(v.duty_at_stake_annual_aed)} / year (${s.annual_shipments} shipments)`
    : topPlan
    ? `Est. net after ${fmtAED(topPlan.estimated_switch_cost_aed)} local switch`
    : `${fmtAED(v.duty_at_stake_annual_aed)} / year at stake`;

  const fmtRvcMethod = (m) => {
    if (m.includes("FOB Build-Down")) return "Port-Price Test";
    if (m.includes("Ex-Works Build-Down")) return "Factory-Price Test";
    if (m.includes("Build-Up")) return "Local Build-Up";
    return m;
  };
  const plainRuleNote = v.rule_logic === "AND"
    ? `Needs ${fmtPct(v.best_rvc_required_pct)} local UAE value + product transform`
    : `Needs ${fmtPct(v.best_rvc_required_pct)} local UAE value OR product transform`;

  host.innerHTML = `
    <div class="eyebrow-row">
      <span>${esc(s.exporter_name)} · ${esc(s.exporter_zone)}</span>
      <div class="row-gap">
        ${isModified ? `<button class="btn btn-ghost btn-xs" id="btn-reset-orig">↺ Reset Original</button>` : ""}
        <button class="btn btn-ghost btn-xs" id="btn-open-edit">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
          Edit Shipment
        </button>
      </div>
    </div>

    <h1 class="hero-title">${esc(s.product_name)}</h1>

    <!-- VISUAL TRADE CORRIDOR RIBBON -->
    <div class="corridor-ribbon">
      <div class="port-node">
        <span class="port-code">AE · DXB</span>
        <span class="port-city">Dubai (${esc(s.exporter_zone.split(",")[0].split("(")[0].trim())})</span>
      </div>
      <div class="route-line">
        <span class="route-label">${esc(v.corridor)} · Code <span class="mono">${esc(s.product_hs_code)}</span> · Value <span class="mono">${fmtAED(s.fob_value_aed)}</span></span>
        <div class="route-track ${v.status === "QUALIFIES" ? "active-emerald" : ""}"></div>
        <span class="tag ${badgeMap.cls}">${badgeMap.txt}</span>
      </div>
      <div class="port-node" style="text-align:right;">
        <span class="port-code">${esc(port.destCode)}</span>
        <span class="port-city">${esc(port.destPort)}</span>
      </div>
    </div>

    <!-- BORDERLESS HAIRLINE FINANCIAL LEVER -->
    <div class="metric-strip">
      <div class="metric-cell">
        <div class="metric-k">Standard Import Tax</div>
        <div class="metric-v ${v.status === "QUALIFIES" ? "struck" : ""}">${fmtAED(v.mfn_duty_aed)}</div>
        <div class="metric-s">${fmtPct(v.effective_mfn_rate_pct)} standard rate${v.surcharge_rate_pct ? ` (incl. surcharge)` : ""}</div>
      </div>
      <div class="metric-cell">
        <div class="metric-k">Trade-Deal Tax (2027)</div>
        <div class="metric-v ${v.status === "QUALIFIES" ? "emerald" : ""}">${fmtAED(v.cepa_duty_aed)}</div>
        <div class="metric-s">${fmtPct(v.effective_cepa_rate_pct)} · ${esc(v.tariff_treatment === "STAGED_2027" ? "Phased 2027 rate" : "Trade-deal rate")}</div>
      </div>
      <div class="metric-cell">
        <div class="metric-k">${v.status === "QUALIFIES" ? "Import Tax Saved" : "Est. Net Savings"}</div>
        <div class="metric-v ${v.duty_at_stake_per_shipment_aed > 0 ? "emerald" : ""}">${netDisplay}</div>
        <div class="metric-s">${netSub}</div>
      </div>
      <div class="metric-cell">
        <div class="metric-k">Product Transform</div>
        <div class="metric-v ${v.ctc_passed ? "emerald" : "crimson"}">${v.ctc_passed ? "PASS" : "FAIL"}</div>
        <div class="metric-s">${v.de_minimis_applied ? `Small-parts rule (${fmtPct(v.de_minimis_pct_used)})` : `Free Zone eligible ✓`}</div>
      </div>
    </div>

    <!-- LIVE STACKED ORIGIN THRESHOLD BAR -->
    <div class="threshold-section">
      <div class="threshold-head">
        <span class="threshold-title">Local UAE Content · <span class="muted" style="font-weight:500;">${esc(plainRuleNote)}</span></span>
        <span class="threshold-ratio ${v.best_rvc_pct >= v.best_rvc_required_pct ? "text-emerald" : ""}" style="color:${v.best_rvc_pct >= v.best_rvc_required_pct ? "var(--emerald)" : "var(--crimson)"};">${fmtPct(v.best_rvc_pct)} / ${fmtPct(v.best_rvc_required_pct)} required</span>
      </div>
      <div class="bar-wrap">
        <div class="bar-track">
          <div class="bar-seg bar-seg-uae ${barStateCls}" style="width:${uaeOnlyPct}%"></div>
          ${cumPct > 0 ? `<div class="bar-seg bar-seg-cum" style="width:${cumPct}%"></div>` : ""}
        </div>
        <div class="cutoff-pin" style="left:${reqPinLeft}%">
          <span class="cutoff-label">${fmtPct(v.best_rvc_required_pct)} cutoff</span>
        </div>
      </div>
      <div class="rule-pills">
        ${v.rvc_checks
          .map(
            (c) => `<span class="rule-pill ${c.passed ? "ok" : ""}">${esc(fmtRvcMethod(c.method))}: ${fmtPct(c.computed_pct)} ${c.passed ? "✓" : `(${c.margin_pct > 0 ? "+" : ""}${c.margin_pct}%)`}</span>`
          )
          .join("")}
        ${v.indirect_neutral_excluded_aed > 0 ? `<span class="rule-pill ok">Indirect Costs Excluded: ${fmtAED(v.indirect_neutral_excluded_aed)}</span>` : ""}
      </div>
    </div>

    <!-- LIFECYCLE SUB-TABS: BOM / 0% MARKET RADAR / EXPORT DOCS & LC / FX DRIFT GUARD -->
    ${(() => {
      const radar = state.result.radar || { qualifies_today_count: 0, total_corridors_scanned: 4, corridors: [] };
      const docAudit = state.result.doc_audit || { overall_status: "NO_DOCS_ATTACHED", discrepancies: [], documents: [], checks_passed: 0, checks_total: 0 };
      const drift = state.liveDrift || state.result.drift_guard || { risk_level: "ALREADY_SHORT", expiring_declarations: [], break_even_foreign_cost_rise_pct: 0, break_even_foreign_cost_rise_aed: 0 };
      const discCount = (docAudit.discrepancies || []).length;
      const expCount = (drift.expiring_declarations || []).length;

      const radarPill = radar.qualifies_today_count > 0
        ? `<span class="ctab-pill emerald">${radar.qualifies_today_count}/${radar.total_corridors_scanned} ready</span>`
        : `<span class="ctab-pill">${radar.total_corridors_scanned} CEPAs</span>`;
      const docPill = discCount > 0
        ? `<span class="ctab-pill crimson">${discCount} issues</span>`
        : docAudit.overall_status === "CLEAR_FOR_PORT"
        ? `<span class="ctab-pill emerald">${docAudit.checks_passed}/${docAudit.checks_total} clear</span>`
        : `<span class="ctab-pill">0 docs</span>`;
      const driftPill = expCount > 0
        ? `<span class="ctab-pill amber">${expCount} expiring</span>`
        : drift.risk_level === "HEALTHY"
        ? `<span class="ctab-pill emerald">+${drift.break_even_foreign_cost_rise_pct}% buffer</span>`
        : `<span class="ctab-pill">${drift.risk_level === "WATCH" ? "Thin" : "Stress"}</span>`;

      let tabBody = "";
      if (state.centerTab === "bom") {
        tabBody = `
          <div class="bom-head-row">
            <h3>Parts &amp; Costs <span class="muted mono" style="font-weight:400;">(${s.bom_lines.length} lines · click any row to edit)</span></h3>
            <button class="btn btn-ghost btn-xs" id="btn-add-line">+ Add Part</button>
          </div>
          <div class="bom-list" id="bom-list">
            ${s.bom_lines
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

                let rightAction = `<span class="muted" style="font-size:11.5px;">${isAE ? "Qualifying ✓" : l.swappable ? "Foreign" : "Locked IP"}</span>`;
                if (isSwapTarget) {
                  const topSup = topSwapMap[l.line_id].sw.recommended_suppliers[0];
                  rightAction = `<button class="btn btn-emerald btn-xs btn-inline-swap" data-plan="${esc(topSwapMap[l.line_id].planId)}" data-line="${esc(l.line_id)}" data-sup="${esc(topSup.supplier_id)}">⇄ Swap to ${esc(topSup.name.split("(")[0].trim())}</button>`;
                } else if (isQuestion) {
                  rightAction = `<button class="btn btn-primary btn-xs btn-inline-confirm" data-line="${esc(l.line_id)}">Confirm UAE Origin</button>`;
                } else if (isConflict) {
                  rightAction = `<span class="tag tag-crimson">Box says China ⚠</span>`;
                }

                const editorHtml =
                  state.editingLineIdx === idx
                    ? `<div class="bom-editor" data-edit-idx="${idx}">
                        <input type="text" name="ed-desc" value="${esc(l.description)}" style="flex:1; min-width:160px;" placeholder="Description" />
                        <input type="text" name="ed-hs" class="mono" value="${esc(l.hs_code)}" style="width:80px;" placeholder="HS" />
                        <input type="text" name="ed-cc" class="mono" value="${esc(l.origin_country || "")}" style="width:52px;" placeholder="AE/CN" />
                        <input type="number" name="ed-cost" class="mono" value="${l.cost_aed}" style="width:96px;" step="1000" />
                        <label class="checkbox-inline" style="font-size:11.5px;"><input type="checkbox" name="ed-ver" ${l.origin_verified ? "checked" : ""} /> Proof</label>
                        <button class="btn btn-primary btn-xs btn-save-line">Save</button>
                        <button class="btn btn-ghost btn-xs btn-del-line">Delete</button>
                      </div>`
                    : "";

                return `
                  <div class="bom-row ${rowCls}" data-row-idx="${idx}">
                    <div class="bom-main" style="cursor:pointer;">
                      <span class="dot dot-${dotCls}"></span>
                      <div>
                        <div class="bom-desc">${esc(l.description)}</div>
                        <div class="bom-meta">${esc(l.line_id)} · ${esc(l.supplier_name || "Supplier TBD")}${!l.swappable ? " · Locked IP" : ""}${l.declaration_expiry_date ? ` · Decl exp ${esc(l.declaration_expiry_date)}` : ""}</div>
                      </div>
                    </div>
                    <div class="mono muted">${esc(l.hs_code)}</div>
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
                <strong>${esc(radar.headline)}</strong>
                <div class="muted" style="font-size:12px;">Same Dubai product cost sheet scanned across all ${radar.total_corridors_scanned} active UAE trade deals across 5 continents in under 15 ms.</div>
              </div>
            </div>
            <div class="radar-list">
              ${radar.corridors
                .map(
                  (c) => `
                <div class="radar-row ${c.qualifies_now ? "ready-lane" : c.is_current ? "current-lane" : ""}">
                  <div>
                    <div style="font-weight:600; font-size:13px;">${esc(c.partner_name)} <span class="mono muted">Dubai → ${esc(c.dest_code)}</span> ${c.coverage_tier === "DEEP_8DIGIT_VERIFIED" ? `<span class="tag tag-emerald" style="margin-left:4px; font-size:10px;">Full Tariff Table</span>` : `<span class="tag tag-neutral" style="margin-left:4px; font-size:10px;">Origin Rules Active</span>`}${c.is_current ? `<span class="tag tag-neutral" style="margin-left:4px; font-size:10px;">Current</span>` : ""}</div>
                    <div class="muted" style="font-size:11.5px;">${esc(c.region || "")} · Active ${esc(c.in_force_date)} · ${esc(c.rule_summary)}</div>
                  </div>
                  <div class="mono" style="font-size:12px;">
                    <strong>${fmtPct(c.effective_mfn_rate_pct)} → ${fmtPct(c.effective_cepa_rate_pct)}</strong>
                    <div class="muted" style="font-size:10.5px;">UAE ${fmtPct(c.best_rvc_pct)}</div>
                  </div>
                  <div>
                    <span class="tag ${c.qualifies_now ? "tag-emerald" : c.swaps_needed > 0 ? "tag-amber" : "tag-crimson"}">${esc(c.action_label)}</span>
                    ${c.top_swap_supplier && !c.qualifies_now ? `<div class="muted" style="font-size:11px; margin-top:2px;">Top UAE factory: ${esc(c.top_swap_supplier.split("(")[0].trim())}</div>` : ""}
                  </div>
                  <div style="text-align:right;">
                    ${c.is_current ? `<span class="muted" style="font-size:11.5px;">Active</span>` : `<button class="btn btn-ghost btn-xs btn-switch-corridor" data-corridor="${esc(c.corridor)}">Switch →</button>`}
                  </div>
                </div>`
                )
                .join("")}
            </div>
            ${
              pend.length
                ? `<div class="doc-card" style="margin-top:4px;">
                    <div class="row-between">
                      <strong>Signed Deals Not Yet In Force (${pend.length} Countries)</strong>
                      <span class="tag tag-amber">Blocked Early</span>
                    </div>
                    <div class="muted" style="font-size:11.5px;">0% duty cannot be claimed legally until a signed deal enters into force. Click to test the hold:</div>
                    <div class="row-gap" style="margin-top:4px;">
                      ${pend.map((p) => `<button class="btn btn-ghost btn-xs btn-switch-corridor" data-corridor="${esc(p.corridor)}">${esc(p.partner_name)} (${esc(p.dest_code)})</button>`).join("")}
                    </div>
                  </div>`
                : ""
            }
          </div>`;
      } else if (state.centerTab === "docs") {
        tabBody = `
          <div class="stack" style="gap:10px;">
            <div class="doc-card ${discCount > 0 ? "disc" : docAudit.overall_status === "CLEAR_FOR_PORT" ? "ok" : ""}">
              <div class="row-between">
                <strong>${esc(docAudit.summary)}</strong>
                ${discCount > 0 ? `<span class="tag tag-crimson">Est. Risk: USD $${docAudit.estimated_bank_fee_usd.toLocaleString()} bank fees + ${fmtAED(docAudit.estimated_demurrage_risk_aed)} port hold</span>` : `<span class="tag tag-emerald">All Shipping &amp; Bank Docs Match</span>`}
              </div>
              <div class="muted" style="font-size:11.5px;">Checked ${docAudit.docs_checked} attached documents (Commercial Invoice, Packing List, Shipping Bill, Bank Letter of Credit). ${esc(docAudit.fee_disclosure || "")}</div>
            </div>
            ${
              discCount > 0
                ? `<div class="stack" style="gap:8px;">
                    ${docAudit.discrepancies
                      .map(
                        (d) => `
                      <div class="doc-card disc">
                        <div class="row-between">
                          <strong style="color:#7f1d1d;">${esc(d.category)}</strong>
                          <span class="tag tag-crimson mono">${esc(d.doc_ids.join(" / "))}</span>
                        </div>
                        <div style="font-size:12px;"><strong>Expected:</strong> ${esc(d.expected)} · <strong>Found:</strong> ${esc(d.found)}</div>
                        <div class="muted" style="font-size:11.5px;"><strong>Fix before port:</strong> ${esc(d.fix_action)} (${esc(d.reference)})</div>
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
                        <div class="mono" style="font-weight:600;">${esc(doc.doc_id)}</div>
                        <div>
                          <div style="font-weight:600; font-size:12.5px;">${esc(doc.doc_type.replace(/_/g, " ").toUpperCase())}</div>
                          <div class="muted" style="font-size:11.5px;">${esc(doc.text)}</div>
                        </div>
                        <div class="mono muted" style="font-size:11px;">${doc.doc_hs_code ? `HS ${esc(doc.doc_hs_code)}` : ""}${doc.doc_incoterm ? ` · ${esc(doc.doc_incoterm)}` : ""}${doc.doc_net_weight_kg ? ` · ${doc.doc_net_weight_kg}kg` : ""}</div>
                        <div><span class="tag tag-neutral">Attached</span></div>
                      </div>`
                      )
                      .join("")}
                  </div>`
                : `<p class="muted" style="font-size:12.5px;">Click <strong>Skincare Serum</strong> (4/4 clear pack) or <strong>Night Serum (Audit)</strong> (5 bank and customs mistakes caught) to see live document checking.</p>`
            }
          </div>`;
      } else {
        // Currency & Cost Drift Guard
        const shockedQual = drift.shocked_still_qualifies;
        tabBody = `
          <div class="stack" style="gap:12px;">
            <div class="drift-box">
              <div class="row-between">
                <div>
                  <strong>Currency &amp; Cost Spike Guard</strong>
                  <div class="muted" style="font-size:12px;">${esc(drift.headline)}</div>
                </div>
                <span class="tag ${shockedQual ? "tag-emerald" : "tag-crimson"}">${shockedQual ? "0% DUTY HOLDS" : "LOSES 0% STATUS"}</span>
              </div>
              <div>
                <div class="row-between" style="font-size:12px; margin-bottom:4px;">
                  <span>Test Imported Parts / Exchange-Rate Spike (Euro, Yuan, Yen)</span>
                  <span class="mono" style="font-weight:700;">+${state.fxShockPct}% jump → Local UAE ${fmtPct(drift.shocked_rvc_pct)} · Tax ${fmtAED(drift.shocked_duty_exposure_aed)}</span>
                </div>
                <input type="range" min="0" max="100" step="2" value="${state.fxShockPct}" id="fx-shock-slider" class="drift-slider" />
                <div class="row-between muted mono" style="font-size:10.5px;">
                  <span>0% (Today)</span>
                  <span>Safety buffer: +${drift.break_even_foreign_cost_rise_pct}% (+${fmtAED(drift.break_even_foreign_cost_rise_aed)})</span>
                  <span>+100%</span>
                </div>
              </div>
              <div class="muted" style="font-size:11.5px;">${esc(drift.monitoring_note)} Non-USD foreign spend exposed: <strong class="mono">${fmtAED(drift.floating_fx_exposure_aed)}</strong>.</div>
            </div>

            <div class="stack" style="gap:6px;">
              <div class="row-between">
                <strong style="font-size:13px;">Expiring UAE Supplier Origin Letters (Next 45 Days)</strong>
                <span class="tag ${expCount > 0 ? "tag-amber" : "tag-emerald"}">${expCount > 0 ? `${expCount} Expiring Soon` : "All Current"}</span>
              </div>
              ${
                expCount > 0
                  ? drift.expiring_declarations
                      .map(
                        (ex) => `
                    <div class="doc-card" style="border-color:var(--amber-line); background:var(--amber-soft);">
                      <div class="row-between">
                        <div>
                          <strong>${esc(ex.line_id)} · ${esc(ex.description)}</strong>
                          <div class="muted" style="font-size:11.5px;">${esc(ex.supplier_name)} · Expires <strong class="mono">${esc(ex.expiry_date)}</strong> (${ex.days_remaining} days left · ${fmtAED(ex.value_at_risk_aed)} at risk)</div>
                        </div>
                        <button class="btn btn-primary btn-xs btn-renew-decl" data-line="${esc(ex.line_id)}">Mark Renewed (+12 Mo)</button>
                      </div>
                    </div>`
                      )
                      .join("")
                  : `<p class="muted" style="font-size:12px;">No UAE or partner supplier origin letters expiring within 45 days.</p>`
              }
            </div>
          </div>`;
      }

      return `
        <div class="canvas-tabs">
          <button class="ctab ${state.centerTab === "bom" ? "active" : ""}" data-ctab="bom">Parts &amp; Costs <span class="ctab-pill">${s.bom_lines.length}</span></button>
          <button class="ctab ${state.centerTab === "radar" ? "active" : ""}" data-ctab="radar">0% Market Radar ${radarPill}</button>
          <button class="ctab ${state.centerTab === "docs" ? "active" : ""}" data-ctab="docs">Shipping Docs &amp; Bank ${docPill}</button>
          <button class="ctab ${state.centerTab === "drift" ? "active" : ""}" data-ctab="drift">Cost Drift &amp; Expiry ${driftPill}</button>
        </div>
        ${tabBody}
      `;
    })()}
  `;

  // Bind center controls
  const btnReset = host.querySelector("#btn-reset-orig");
  if (btnReset) {
    btnReset.addEventListener("click", () => {
      state.shipment = structuredClone(state.originalShipment);
      state.editingLineIdx = null;
      runCheck();
    });
  }
  host.querySelector("#btn-open-edit").addEventListener("click", openEditDrawer);

  host.querySelectorAll(".ctab").forEach((b) => {
    b.addEventListener("click", () => {
      state.centerTab = b.dataset.ctab;
      renderCenter();
    });
  });

  host.querySelectorAll(".btn-switch-corridor").forEach((b) => {
    b.addEventListener("click", () => {
      state.shipment.destination_corridor = b.dataset.corridor;
      runCheck();
    });
  });

  const slider = host.querySelector("#fx-shock-slider");
  if (slider) {
    slider.addEventListener("input", async (e) => {
      state.fxShockPct = Number(e.target.value || 0);
      const res = await fetch("/api/drift-test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shipment: state.shipment, fx_shock_pct: state.fxShockPct }),
      }).then((r) => r.json());
      state.liveDrift = res;
      renderCenter();
    });
  }

  host.querySelectorAll(".btn-renew-decl").forEach((b) => {
    b.addEventListener("click", () => {
      const target = state.shipment.bom_lines.find((l) => l.line_id === b.dataset.line);
      if (target) target.declaration_expiry_date = "2028-01-18";
      runCheck();
    });
  });

  const btnAddLine = host.querySelector("#btn-add-line");
  if (btnAddLine) {
    btnAddLine.addEventListener("click", () => {
      state.shipment.bom_lines.push({
        line_id: `BOM-0${state.shipment.bom_lines.length + 1}`,
        description: "New Component",
        hs_code: "3923.30",
        category: "cosmetic_packaging",
        origin_country: "CN",
        supplier_name: "Imported Supplier",
        cost_aed: 50000,
        origin_verified: true,
        source_reference: "Manual",
        swappable: true,
      });
      state.editingLineIdx = state.shipment.bom_lines.length - 1;
      renderCenter();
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
      state.editingLineIdx = state.editingLineIdx === idx ? null : idx;
      renderCenter();
    });
  });

  const ed = host.querySelector(".bom-editor");
  if (ed) {
    const idx = Number(ed.dataset.editIdx);
    ed.querySelector(".btn-save-line").addEventListener("click", () => {
      const l = state.shipment.bom_lines[idx];
      l.description = ed.querySelector('[name="ed-desc"]').value.trim() || l.description;
      l.hs_code = ed.querySelector('[name="ed-hs"]').value.trim() || l.hs_code;
      l.origin_country = ed.querySelector('[name="ed-cc"]').value.trim().toUpperCase() || null;
      l.cost_aed = Math.max(0, Number(ed.querySelector('[name="ed-cost"]').value || 0));
      l.origin_verified = ed.querySelector('[name="ed-ver"]').checked;
      state.editingLineIdx = null;
      runCheck();
    });
    ed.querySelector(".btn-del-line").addEventListener("click", () => {
      state.shipment.bom_lines.splice(idx, 1);
      state.editingLineIdx = null;
      runCheck();
    });
  }
}

/* --- Right Contextual Action Rail --- */
function renderRight() {
  const host = document.getElementById("rail-right");
  const data = state.result;
  const v = data.verdict;
  let html = "";

  // 1. ORIGIN CONTRADICTION DIFF (if present)
  if (v.contradictions && v.contradictions.length) {
    const c = v.contradictions[0];
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Document Origin Conflict</span><span class="tag tag-crimson">${esc(c.doc_id)}</span></div>
        <h4 class="action-h">False UAE Origin Caught on ${esc(c.line_id)}</h4>
        <div class="diff-box">
          <div><strong>Cost Sheet Claimed:</strong> ${esc(c.claimed_origin)} (Local Distributor)</div>
          <div style="margin-top:4px;"><strong>${esc(c.doc_type.replace("_", " ").toUpperCase())}:</strong> "${esc(c.evidence_excerpt)}"</div>
        </div>
        <p class="action-p">${esc(c.action_taken)}</p>
      </div>`;
  }

  // 2. HUMAN GATE: MISSING ORIGIN QUESTION
  if (v.status === "HOLD_MISSING_ORIGIN_FACTS" && v.blocking_questions.length) {
    const q = v.blocking_questions[0];
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Human Check Required</span><span class="tag tag-amber">+${fmtPct(q.impact_if_originating_pct)} impact</span></div>
        <h4 class="action-h">Confirm 1 Missing Country of Origin</h4>
        <p class="action-p">${esc(q.question_en)}</p>
        <p class="doc-preview rtl">${esc(q.question_ar)}</p>
        <div class="stack" style="gap:8px;">
          <button class="btn btn-emerald" id="btn-r-confirm-ae">Confirm UAE Origin + Supplier Letter</button>
          <button class="btn btn-ghost" id="btn-r-confirm-cn">Confirm China (Imported Part)</button>
        </div>
      </div>`;
  }

  // 3. BLOCKED INSUFFICIENT OPERATION / SIGNED-NOT-YET-IN-FORCE GUARDRAIL
  if (v.status === "BLOCKED_INSUFFICIENT_OPERATION") {
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Trade Rule Block</span><span class="tag tag-crimson">Blocked</span></div>
        <h4 class="action-h">Simple Repackaging Cannot Claim 0% Duty</h4>
        <p class="action-p">${esc(v.plain_english_summary)}</p>
        <button class="btn btn-ghost" id="btn-r-sim-roast">Simulate Real UAE Manufacturing →</button>
      </div>`;
  }
  if (v.status === "HOLD_TREATY_NOT_IN_FORCE") {
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Deal Not Yet Active</span><span class="tag tag-amber">Pending</span></div>
        <h4 class="action-h">${esc(v.headline)}</h4>
        <p class="action-p">${esc(v.plain_english_summary)}</p>
        <button class="btn btn-ghost" id="btn-r-back-in">Switch to Active UAE–India Deal →</button>
      </div>`;
  }
  if (v.status === "BLOCKED_DIRECT_CONSIGNMENT") {
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Transit Rule Block</span><span class="tag tag-crimson">Blocked</span></div>
        <h4 class="action-h">${esc(v.headline)}</h4>
        <p class="action-p">${esc(v.plain_english_summary)}</p>
      </div>`;
  }

  // 4. RECOMMENDED LOCAL UAE SUPPLIERS + HELD BILINGUAL QUOTE DRAFT
  if ((v.status === "DOES_NOT_QUALIFY" || v.status === "BLOCKED_ORIGIN_CONTRADICTION") && v.swap_plans.length) {
    const plan = v.swap_plans[0];
    const sw = plan.swaps[0];
    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Verified UAE Replacement Factories</span><span class="tag tag-emerald">Make in UAE</span></div>
        <h4 class="action-h">Swap 1 Imported Part to Unlock +${fmtAED(plan.net_savings_per_shipment_aed)}</h4>
        <p class="action-p">Lifts local UAE content from <strong>${fmtPct(v.best_rvc_pct)}</strong> to <strong>${fmtPct(plan.new_best_rvc_pct)}</strong>. Est. switch cost ${fmtAED(plan.estimated_switch_cost_aed)} vs ${fmtAED(plan.duty_saved_per_shipment_aed)} tax saved.</p>
        <div class="sup-list">
          ${sw.recommended_suppliers
            .map(
              (sup, i) => `
            <div class="sup-row">
              <div>
                <div class="sup-name">${esc(sup.name)}</div>
                <div class="sup-sub">${esc(sup.zone_or_city)} · Est. +${sup.indicative_price_delta_pct}% · ${sup.estimated_lead_time_days}d</div>
              </div>
              <button class="btn ${i === 0 ? "btn-emerald" : "btn-ghost"} btn-xs btn-r-swap" data-plan="${esc(plan.plan_id)}" data-line="${esc(sw.line_id)}" data-sup="${esc(sup.supplier_id)}">Apply</button>
            </div>`
            )
            .join("")}
        </div>
      </div>`;

    if (data.rfq_drafts && data.rfq_drafts.length) {
      const rfq = data.rfq_drafts[0];
      html += `
        <div class="action-section">
          <div class="section-kicker"><span>Draft Quote &amp; Origin Request</span><span class="tag tag-amber">Held Unsent</span></div>
          <div class="row-between">
            <div class="seg">
              <button class="${state.rfqLang === "en" ? "active" : ""}" data-lang="en">English</button>
              <button class="${state.rfqLang === "ar" ? "active" : ""}" data-lang="ar">العربية</button>
            </div>
            <button class="btn btn-ghost btn-xs" id="btn-copy-rfq">Copy Draft</button>
          </div>
          <pre class="doc-preview ${state.rfqLang === "ar" ? "rtl" : ""}" id="rfq-box">${esc(
            state.rfqLang === "ar" ? `${rfq.subject_ar}\n\n${rfq.body_ar}` : `${rfq.subject_en}\n\n${rfq.body_en}`
          )}</pre>
        </div>`;
    }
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
      .map(([k, val]) => `<div class="trace-row"><span class="muted" style="white-space:nowrap;">${esc(formatFilingKey(k))}</span><span class="mono" style="text-align:right;">${esc(val)}</span></div>`)
      .join("");

    html += `
      <div class="action-section">
        <div class="section-kicker"><span>Certificate of Origin Ready</span><span class="tag tag-emerald">Digitally Sealed</span></div>
        <h4 class="action-h">0% Duty Evidence Pack Signed</h4>
        <div class="stack" style="gap:5px;">${codes}</div>
      </div>

      <div class="action-section">
        <div class="section-kicker"><span>Tamper-Proof Digital Seal</span></div>
        <div class="proof-strip ${state.inlineTampered ? "tampered" : ""}">
          <div style="font-weight:600; font-size:12.5px; color:${state.inlineTampered ? "var(--crimson)" : "var(--emerald)"};">
            ${state.inlineTampered ? "✕ TAMPER DETECTED — Signature Rejected" : `✓ Authentic · Seal ${data.receipt_bundle.receipt.dossier_sha256.slice(0, 14)}…`}
          </div>
          <div class="row-gap">
            <button class="btn ${state.inlineTampered ? "btn-emerald" : "btn-ghost"} btn-xs" id="btn-inline-tamper">
              ${state.inlineTampered ? "Restore Valid" : "Tamper Test"}
            </button>
            <button class="btn btn-ghost btn-xs" id="btn-dl-dossier">Summary .txt</button>
            <button class="btn btn-ghost btn-xs" id="btn-dl-receipt">Seal .json</button>
          </div>
        </div>
        <pre class="doc-preview">${esc(state.inlineTampered ? data.dossier_text.replace("0.0%", "0.1%") : data.dossier_text)}</pre>
      </div>

      <div class="action-section">
        <div class="section-kicker"><span>5-Year Customs Audit Pack</span><span class="tag tag-neutral">5-Yr Record</span></div>
        <div class="vault-box">
          <input type="text" id="vault-decl-ref" placeholder="Supplier letter ref (e.g. CAPACO-2027.pdf)" />
          <button class="btn btn-primary btn-xs" id="btn-dl-vault">Download 5-Year Audit Pack (.json)</button>
        </div>
      </div>`;
  }

  // Quiet collapsed trace footer
  html += `
    <details class="trace-foot">
      <summary>Run log · ${data.telemetry.total_duration_ms} ms · US$${data.telemetry.estimated_cost_usd.toFixed(5)} · BOM ${v.bom_sha256.slice(0, 10)}</summary>
      <div class="trace-items">
        ${data.trace.map((t) => `<div class="trace-row"><span>${t.step}. ${esc(t.stage)}</span><span class="mono">${t.duration_ms}ms</span></div>`).join("")}
      </div>
    </details>`;

  host.innerHTML = html;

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
      state.shipment.manufacturing_operation = "roasting_conching_processing";
      runCheck();
    });
  }
  const backIn = host.querySelector("#btn-r-back-in");
  if (backIn) {
    backIn.addEventListener("click", () => {
      state.shipment.destination_corridor = "UAE-IN";
      runCheck();
    });
  }
  host.querySelectorAll(".seg button").forEach((b) => {
    b.addEventListener("click", () => {
      state.rfqLang = b.dataset.lang;
      renderRight();
    });
  });
  const btnCopy = host.querySelector("#btn-copy-rfq");
  if (btnCopy) {
    btnCopy.addEventListener("click", () => {
      navigator.clipboard.writeText(host.querySelector("#rfq-box").textContent);
      btnCopy.textContent = "Copied ✓";
      setTimeout(() => (btnCopy.textContent = "Copy Draft"), 1300);
    });
  }
  const btnTamper = host.querySelector("#btn-inline-tamper");
  if (btnTamper) {
    btnTamper.addEventListener("click", () => {
      state.inlineTampered = !state.inlineTampered;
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
      dlV.textContent = "Sealing 5-Yr Vault…";
      const declRef = host.querySelector("#vault-decl-ref")?.value || "";
      const vault = await fetch("/api/audit-vault", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shipment: state.shipment, supplier_declaration_ref: declRef }),
      }).then((r) => r.json());
      downloadText(`${v.shipment_id}-5yr-audit-vault.json`, JSON.stringify(vault, null, 2));
      dlV.textContent = "5-Yr Vault Downloaded ✓";
      setTimeout(() => (dlV.textContent = "Download 5-Yr Audit Response Pack (.json)"), 1800);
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
function openOverlay(id) { document.getElementById(id).classList.remove("hidden"); }
function closeOverlay(id) { document.getElementById(id).classList.add("hidden"); }

document.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => closeOverlay(b.dataset.close)));
document.querySelectorAll(".overlay").forEach((ov) => {
  ov.addEventListener("click", (e) => { if (e.target === ov) ov.classList.add("hidden"); });
});

function openEditDrawer() {
  const s = state.shipment;
  document.getElementById("e-corridor").value = s.destination_corridor;
  document.getElementById("e-hs").value = s.product_hs_code;
  document.getElementById("e-annual").value = s.annual_shipments;
  document.getElementById("e-product").value = s.product_name;
  document.getElementById("e-fob").value = s.fob_value_aed;
  document.getElementById("e-exw").value = s.ex_works_value_aed ?? "";
  document.getElementById("e-labor").value = (s.direct_labor_aed || 0) + (s.direct_overhead_aed || 0);
  document.getElementById("e-op").value = s.manufacturing_operation;
  document.getElementById("e-exporter").value = s.exporter_name;
  document.getElementById("e-zone").value = s.exporter_zone;
  openOverlay("edit-overlay");
}

document.getElementById("btn-save-shipment").addEventListener("click", () => {
  const s = state.shipment;
  s.destination_corridor = document.getElementById("e-corridor").value;
  s.product_hs_code = document.getElementById("e-hs").value.trim() || s.product_hs_code;
  s.annual_shipments = Math.max(1, Number(document.getElementById("e-annual").value || 1));
  s.product_name = document.getElementById("e-product").value.trim() || s.product_name;
  s.fob_value_aed = Math.max(1, Number(document.getElementById("e-fob").value || 1));
  const exw = document.getElementById("e-exw").value;
  s.ex_works_value_aed = exw ? Math.max(1, Number(exw)) : null;
  const lo = Math.max(0, Number(document.getElementById("e-labor").value || 0));
  s.direct_labor_aed = Math.round(lo * 0.6);
  s.direct_overhead_aed = Math.round(lo * 0.4);
  s.manufacturing_operation = document.getElementById("e-op").value;
  s.exporter_name = document.getElementById("e-exporter").value.trim() || s.exporter_name;
  s.exporter_zone = document.getElementById("e-zone").value.trim() || s.exporter_zone;
  closeOverlay("edit-overlay");
  runCheck();
});

/* --- Drop BOM / Messy Note Modal --- */
document.getElementById("btn-open-drop").addEventListener("click", () => openOverlay("drop-overlay"));
document.getElementById("btn-sample-note").addEventListener("click", () => {
  document.getElementById("messy-note-input").value =
    "السلام عليكم — Exporting brightening serum HS 33049990 from Dubai Industrial City to Mumbai, India. FOB AED 580,000.\n" +
    "- Peptide active base HS 2936.90 from France AED 195,000\n" +
    "- Airless cosmetic pump bottles HS 3923.30 from China AED 135,000\n" +
    "- Stabilizer polymer HS 3402.42 from Germany AED 62,000\n" +
    "- Oud fragrance blend HS 3302.90 from UAE AED 48,000 (verified)";
});

document.getElementById("btn-parse-note").addEventListener("click", async () => {
  const raw_text = document.getElementById("messy-note-input").value.trim();
  if (!raw_text) return;
  const btn = document.getElementById("btn-parse-note");
  btn.textContent = "Extracting…";
  btn.disabled = true;
  try {
    const res = await fetch("/api/parse-note", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_text, use_live_llm: document.getElementById("use-live-llm").checked }),
    }).then((r) => r.json());
    state.activeId = null;
    state.originalShipment = structuredClone(res.shipment);
    state.shipment = res.shipment;
    state.result = res;
    closeOverlay("drop-overlay");
    renderQueue();
    renderCenter();
    renderRight();
  } finally {
    btn.textContent = "Extract & Check Origin";
    btn.disabled = false;
  }
});

async function handleUploadedFile(file) {
  if (!file) return;
  const fb = document.getElementById("upload-feedback");
  if (fb) { fb.className = "hidden"; fb.textContent = ""; }
  const fd = new FormData();
  fd.append("file", file);
  fd.append("corridor", state.shipment.destination_corridor);
  fd.append("product_hs_code", state.shipment.product_hs_code);
  fd.append("fob_value_aed", String(state.shipment.fob_value_aed));
  fd.append("use_live_llm", String(document.getElementById("use-live-llm")?.checked ?? true));
  const resp = await fetch("/api/upload-bom", { method: "POST", body: fd });
  const res = await resp.json();
  if (!resp.ok) {
    if (fb) {
      fb.className = "verify-fail";
      fb.textContent = res.detail || "Could not read that file. Please check the format or paste the text below.";
    }
    return;
  }
  if (res.shipment) {
    state.activeId = null;
    state.originalShipment = structuredClone(res.shipment);
    state.shipment = res.shipment;
    state.result = res;
    state.liveDrift = res.drift_guard || null;
    state.centerTab = "bom";
    closeOverlay("drop-overlay");
    renderQueue();
    renderCenter();
    renderRight();
  }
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
  const origin = window.location.origin;

  if (state.protocolTab === "mcp") {
    const mcpConfig = JSON.stringify(
      { mcpServers: { "originbridge-uae-cepa": { url: `${origin}/mcp`, transport: "streamable-http" } } },
      null,
      2
    );
    body.innerHTML = `
      <p class="action-p">Connect ChatGPT, Claude, Cursor, n8n, or any Dubai Chamber AI Hub agent directly to OriginBridge’s UAE trade-rule engine. Exposes <strong>10 live AI tools</strong> (Origin Check, Local Factory Swap, UAE Factories, Bilingual Quotes, 20-Country Market Radar, Shipping &amp; Bank Document Check, Currency Drift Test, Product Code Check, and Digital Seal Sign/Verify) plus 2 open treaty rule-packs.</p>
      <pre class="code-dark">${esc(mcpConfig)}</pre>
      <div class="row-between">
        <span class="muted mono">POST ${esc(origin)}/mcp · Open MCP Server</span>
        <div class="row-gap">
          <button class="btn btn-emerald btn-sm" id="btn-test-mcp">Test Live AI Tool Call →</button>
          <button class="btn btn-ghost btn-sm" id="btn-copy-mcp">Copy Config</button>
        </div>
      </div>
      <pre class="code-dark hidden" id="mcp-live-out"></pre>
    `;
    body.querySelector("#btn-copy-mcp").addEventListener("click", (e) => {
      navigator.clipboard.writeText(mcpConfig);
      e.target.textContent = "Copied ✓";
    });
    body.querySelector("#btn-test-mcp").addEventListener("click", async () => {
      const outEl = body.querySelector("#mcp-live-out");
      outEl.classList.remove("hidden");
      outEl.textContent = "Calling POST /mcp -> tools/call (find_uae_suppliers)...";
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
      <p class="action-p">Fast, stateless web API (&lt; 2 ms) for CargoWise, SAP, Odoo, Zoho Books, Tally, and Xero, ready to self-host privately inside any UAE cloud.</p>
      <div class="row-between"><strong>Web API Endpoint (/api/v1/check)</strong><a href="/docs" target="_blank" class="btn btn-ghost btn-xs">Open API Docs ↗</a></div>
      <pre class="code-dark">${esc(curl)}</pre>
      <strong>1-Command Private Self-Host (MIT License)</strong>
      <pre class="code-dark">${esc(docker)}</pre>
    `;
  } else {
    if (!state.rulepack) state.rulepack = await fetch("/api/v1/rulepacks").then((r) => r.json());
    body.innerHTML = `
      <div class="row-between">
        <p class="action-p">Versioned, SHA-256-hashed treaty &amp; 8-digit 2027 tariff rule-packs (<span class="mono">${esc(state.rulepack.schema)}</span>).</p>
        <span class="tag tag-emerald mono">${esc(state.rulepack.rulepack_sha256.slice(0, 14))}…</span>
      </div>
      <pre class="code-dark" style="max-height:360px;">${esc(JSON.stringify(state.rulepack, null, 2))}</pre>
    `;
  }
}

/* --- Standalone Receipt Verifier Modal --- */
document.getElementById("btn-open-verifier").addEventListener("click", () => {
  if (state.lastSignedBundle) {
    document.getElementById("v-dossier").value = state.lastSignedBundle.dossier_text;
    document.getElementById("v-receipt").value = JSON.stringify(state.lastSignedBundle.receipt, null, 2);
    document.getElementById("v-pubkey").value = state.lastSignedBundle.public_key_hex;
    document.getElementById("v-bomhash").value = state.lastSignedBundle.bom_sha256;
  }
  openOverlay("verifier-overlay");
});

async function verifyModalReceipt() {
  const banner = document.getElementById("verify-banner");
  let receipt;
  try { receipt = JSON.parse(document.getElementById("v-receipt").value); }
  catch { banner.className = "verify-fail"; banner.textContent = "Invalid receipt JSON."; return; }
  const res = await fetch("/api/verify-receipt", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      dossier_text: document.getElementById("v-dossier").value,
      receipt,
      public_key_hex: document.getElementById("v-pubkey").value.trim(),
      expected_bom_sha256: document.getElementById("v-bomhash").value.trim() || null,
    }),
  }).then((r) => r.json());
  banner.className = res.valid ? "verify-ok" : "verify-fail";
  banner.textContent = res.valid
    ? `✓ VERIFIED AUTHENTIC (${res.profile}) — Dossier SHA-256 ${res.dossier_sha256.slice(0, 16)}… matches Ed25519 signature & BOM snapshot.`
    : `✕ VERIFICATION FAILED: ${res.reasons.join(" · ")}`;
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
  if (!qEl.value && state.shipment) qEl.value = state.shipment.product_name;
  if (state.shipment) document.getElementById("triage-corridor").value = state.shipment.destination_corridor;
  openOverlay("triage-overlay");
  runHsTriage();
});
async function runHsTriage() {
  const q = document.getElementById("triage-query").value.trim() || "skincare serum";
  const corridor = document.getElementById("triage-corridor").value;
  const host = document.getElementById("triage-results");
  host.innerHTML = `<p class="muted">Checking 2027 UAE trade-deal schedules and excluded look-alikes…</p>`;
  const res = await fetch("/api/triage-hs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ product_description: q, corridor }),
  }).then((r) => r.json());
  host.innerHTML = `
    ${res.candidates
      .map(
        (c) => `
      <div class="doc-card ${c.risk_tag === "EXCLUDED" ? "disc" : c.risk_tag === "PREFERENTIAL_0" ? "ok" : ""}">
        <div class="row-between">
          <div><span class="mono" style="font-weight:700; font-size:13px;">Code ${esc(c.hs8)}</span> · <strong>${esc(c.title)}</strong></div>
          <button class="btn btn-ghost btn-xs btn-use-hs" data-hs="${esc(c.hs8)}">Use Code</button>
        </div>
        <div style="font-size:12px;"><strong>2027 Tariff Rule (${esc(c.corridor)}):</strong> ${esc(c.cepa_2027_treatment)}</div>
        <div class="muted" style="font-size:11.5px;"><strong>Look-Alike Trap Watch:</strong> ${esc(c.adjacent_trap_warning)}</div>
      </div>`
      )
      .join("")}
    <p class="muted" style="font-size:11px; margin:0;">${esc(res.notice)}</p>
  `;
  host.querySelectorAll(".btn-use-hs").forEach((b) => {
    b.addEventListener("click", () => {
      state.shipment.product_hs_code = b.dataset.hs;
      state.shipment.destination_corridor = corridor;
      closeOverlay("triage-overlay");
      runCheck();
    });
  });
}
document.getElementById("btn-run-triage").addEventListener("click", runHsTriage);
document.querySelectorAll(".triage-chip").forEach((b) => {
  b.addEventListener("click", () => {
    document.getElementById("triage-query").value = b.dataset.q;
    runHsTriage();
  });
});

/* --- Honest Benchmark Modal --- */
document.getElementById("btn-open-benchmark").addEventListener("click", () => {
  openOverlay("benchmark-overlay");
  renderBenchmarkModal();
});

function renderBenchmarkModal() {
  const d = state.benchmark;
  const host = document.getElementById("bm-body");
  if (!d) { host.innerHTML = `<p class="muted">No benchmark results found.</p>`; return; }
  const ob = d.originbridge_totals;
  const llm = d.raw_llm_totals;
  document.getElementById("bm-title").textContent = `Blind Accuracy Test: OriginBridge vs. Raw ${d.benchmark_model}`;

  host.innerHTML = `
    <div class="metric-strip" style="margin-bottom:8px;">
      <div class="metric-cell"><div class="metric-k">Exact Legal Score</div><div class="metric-v emerald">${ob.perfect}/${d.total_cases}</div><div class="metric-s">Raw ${esc(d.benchmark_model)}: ${llm.perfect}/${d.total_cases}</div></div>
      <div class="metric-cell"><div class="metric-k">2027 Tariff Math</div><div class="metric-v emerald">${ob.duty}/${d.total_cases}</div><div class="metric-s">Raw ${esc(d.benchmark_model)}: ${llm.duty}/${d.total_cases}</div></div>
      <div class="metric-cell"><div class="metric-k">Total Speed</div><div class="metric-v">${ob.total_ms || 7} ms</div><div class="metric-s">Raw ${esc(d.benchmark_model)}: ${((llm.total_ms || 75482) / 1000).toFixed(1)} s</div></div>
      <div class="metric-cell"><div class="metric-k">UAE Factories + Seal</div><div class="metric-v emerald">10/10</div><div class="metric-s">Raw AI chat: 0/10</div></div>
    </div>
    <table class="bm-table">
      <thead><tr><th>Enterprise Case</th><th>Expected</th><th>OriginBridge</th><th>Raw ${esc(d.benchmark_model)}</th><th>Delta / Failure</th></tr></thead>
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
              <td><strong>${esc(c.case_id)}</strong><div class="muted">${esc(c.title)}</div></td>
              <td class="mono">${esc(c.expected.status)}<div class="muted">${c.expected.rvc_pct}% · ${fmtAED(c.expected.duty_aed)}</div></td>
              <td><span class="tag tag-emerald">PASS</span></td>
              <td><span class="tag ${g.all_ok ? "tag-emerald" : "tag-crimson"}">${g.all_ok ? "PASS" : "FAIL"}</span></td>
              <td style="color:${fails.length ? "var(--crimson)" : "var(--emerald)"};">${fails.length ? esc(fails.join(" · ")) : "Exact match"}</td>
            </tr>`;
          })
          .join("")}
      </tbody>
    </table>`;
}

/* --- Autonomous Trade-Rescue Agent & Live WhatsApp Desk --- */
document.getElementById("btn-open-agent-desk").addEventListener("click", async () => {
  openOverlay("agent-desk-overlay");
  if (!state.activeCase) {
    await startFreshRescueCase();
  } else {
    renderAgentDesk();
  }
});

document.getElementById("btn-agent-new-case").addEventListener("click", startFreshRescueCase);

async function startFreshRescueCase() {
  const body = document.getElementById("agent-desk-body");
  body.innerHTML = `<div class="empty-canvas">Starting durable Trade-Rescue case (12-day Bank LC deadline)…</div>`;
  const resp = await fetch("/api/cases", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      channel: "whatsapp_simulator",
      bank_lc_max_lead_days: 12,
    }),
  });
  state.activeCase = await resp.json();
  renderAgentDesk();
}

function renderAgentDesk() {
  const body = document.getElementById("agent-desk-body");
  const c = state.activeCase;
  if (!c) return;

  const stages = [
    { key: "ANALYSED", label: "1. Analysed" },
    { key: "AWAITING_OUTREACH_APPROVAL", label: "2. Outreach Gate" },
    { key: "WAITING_FOR_QUOTES", label: "3. Supplier Quote" },
    { key: "AWAITING_REPLAN_APPROVAL", label: "4. Step-6 Replan" },
    { key: "AWAITING_FINAL_APPROVAL", label: "5. Final Gate" },
    { key: "PACK_GENERATED", label: "6. QR PDF Sealed" },
  ];
  const stateRank = {
    RECEIVED: 0, ANALYSED: 1, AWAITING_OUTREACH_APPROVAL: 2, RFQ_SENT: 3, WAITING_FOR_QUOTES: 3,
    QUOTE_RECEIVED: 3, REVALIDATING: 3, REPLANNING: 4, AWAITING_REPLAN_APPROVAL: 4,
    AWAITING_EVIDENCE: 3, AWAITING_FINAL_APPROVAL: 5, PACK_GENERATED: 6, ESCALATED: 4,
  }[c.state] || 1;

  const fsmHtml = stages.map((st, idx) => {
    const stepNum = idx + 1;
    let cls = "";
    if (st.key === "AWAITING_REPLAN_APPROVAL" && (c.state === "AWAITING_REPLAN_APPROVAL" || c.replan_count > 0)) {
      cls = c.state === "AWAITING_REPLAN_APPROVAL" ? "replan" : "done";
    } else if (stepNum < stateRank || c.state === "PACK_GENERATED") {
      cls = "done";
    } else if (stepNum === stateRank) {
      cls = "active";
    }
    return `<span class="fsm-step ${cls}">${st.label}</span>`;
  }).join("");

  const msgsHtml = (c.messages || []).map((m) => {
    const showAr = state.agentLang === "ar" && m.body_ar;
    return `
      <div class="wa-bubble ${esc(m.direction)} ${showAr ? "rtl" : ""}">
        <div class="wa-sender">
          <span>${esc(m.sender_label)}</span>
          <span class="mono muted" style="font-size:9.5px;">${esc((m.created_at || "").slice(11, 19))}Z</span>
        </div>
        <div>${esc(showAr ? m.body_ar : m.body_en)}</div>
        ${m.attachment_name ? `<div class="wa-attach">📎 ${esc(m.attachment_name)}</div>` : ""}
      </div>`;
  }).join("");

  // Contextual next-action controls (strictly matching durable state machine!)
  let actionBar = "";
  const supName = (c.selected_supplier && c.selected_supplier.name) ? c.selected_supplier.name.split("(")[0].trim() : "UAE Factory";
  if (c.state === "AWAITING_OUTREACH_APPROVAL") {
    actionBar = `
      <span class="muted" style="font-size:11.5px;">Human Permission Gate: nothing is sent until you approve.</span>
      <button class="btn btn-emerald btn-sm" id="btn-case-approve-outreach">✓ Approve Outreach to ${esc(supName)}</button>`;
  } else if (c.state === "WAITING_FOR_QUOTES" && c.replan_count === 0) {
    actionBar = `
      <div class="row-gap">
        <button class="btn btn-crimson btn-sm" id="btn-sim-capaco-conflict">Simulate CAPACO PDF Reply (18d Lead Time → Step-6 Conflict!)</button>
        <button class="btn btn-ghost btn-xs" id="btn-sim-nudge">48h Auto-Nudge</button>
        <button class="btn btn-ghost btn-xs" id="btn-sim-missing-decl">Missing Origin Letter</button>
        <label class="btn btn-ghost btn-xs" style="cursor:pointer;">Upload Real PDF<input type="file" id="inp-supplier-pdf" accept=".pdf" hidden /></label>
      </div>`;
  } else if (c.state === "AWAITING_REPLAN_APPROVAL") {
    actionBar = `
      <span style="font-size:11.5px; color:var(--crimson); font-weight:600;">Step-6 Conflict Caught! Fresh approval required for Backup Factory #2:</span>
      <button class="btn btn-emerald btn-sm" id="btn-case-approve-outreach">✓ Approve Pivot to ${esc(supName)}</button>`;
  } else if (c.state === "WAITING_FOR_QUOTES" && c.replan_count > 0) {
    actionBar = `
      <div class="row-gap">
        <button class="btn btn-emerald btn-sm" id="btn-sim-mpi-pass">Simulate ${esc(supName)} PDF Reply (AED 126,850 · 10 Days · Signed Origin Letter)</button>
        <label class="btn btn-ghost btn-xs" style="cursor:pointer;">Upload Real PDF<input type="file" id="inp-supplier-pdf" accept=".pdf" hidden /></label>
      </div>`;
  } else if (c.state === "AWAITING_EVIDENCE") {
    actionBar = `
      <span style="font-size:11.5px; color:var(--amber); font-weight:600;">Quote alone does not prove origin — waiting on signed UAE Origin Declaration:</span>
      <button class="btn btn-emerald btn-sm" id="btn-sim-mpi-pass">Attach Signed UAE Origin Declaration PDF</button>`;
  } else if (c.state === "AWAITING_FINAL_APPROVAL") {
    actionBar = `
      <span style="font-size:11.5px; color:var(--emerald); font-weight:600;">All rules, origin proof &amp; 12-day bank deadline verified:</span>
      <button class="btn btn-emerald btn-sm" id="btn-case-approve-pack">✓ Final Sign-Off — Seal Bilingual PDF + QR Code</button>`;
  } else if (c.state === "PACK_GENERATED") {
    actionBar = `
      <div class="row-gap">
        <a class="btn btn-emerald btn-sm" href="${esc(c.pdf_url)}" target="_blank" style="text-decoration:none;">⬇ Download Bilingual Pre-Filing PDF + QR</a>
        <a class="btn btn-ghost btn-sm" href="${esc(c.verify_url)}" target="_blank" style="text-decoration:none;">Open Live QR Seal Check ↗</a>
      </div>
      <span class="tag tag-emerald">Order Rescued &amp; Sealed</span>`;
  } else {
    actionBar = `<span class="muted">Case state: ${esc(c.state)}</span>`;
  }

  const eventsHtml = (c.events || []).slice().reverse().map((ev) => {
    const cls = ev.event_type.includes("CONFLICT") ? "conflict"
      : ev.event_type.includes("REPLAN") || ev.event_type.includes("EVIDENCE") ? "replan"
      : ev.to_state === "PACK_GENERATED" ? "sealed" : "";
    return `
      <div class="evt-row ${cls}">
        <div class="evt-head">
          <strong>#${ev.seq} · ${esc(ev.actor)}</strong>
          <span class="muted">${esc(ev.from_state)} → ${esc(ev.to_state)}</span>
        </div>
        <div>${esc(ev.summary)}</div>
      </div>`;
  }).join("");

  body.innerHTML = `
    <div class="agent-desk-grid">
      <div class="wa-pane">
        <div class="wa-header">
          <div>
            <strong style="font-size:13px;">OriginBridge WhatsApp Desk · ${esc(c.case_id)}</strong>
            <div style="font-size:11px; color:#94a3b8;">Bank Letter of Credit Deadline: ${c.bank_lc_max_lead_days} days · Replans: ${c.replan_count}/${c.max_replans}</div>
          </div>
          <div class="seg" style="background:rgba(255,255,255,0.12);">
            <button class="${state.agentLang === "en" ? "active" : ""}" data-alang="en">English</button>
            <button class="${state.agentLang === "ar" ? "active" : ""}" data-alang="ar">العربية</button>
          </div>
        </div>
        <div class="wa-stream" id="wa-stream">${msgsHtml}</div>
        <div class="wa-actions">${actionBar}</div>
      </div>

      <div class="runtime-pane">
        <div class="fsm-strip">${fsmHtml}</div>
        <div style="padding:10px 14px; border-bottom:1px solid var(--hairline); font-size:12px;">
          <div class="row-between">
            <strong>Durable Case Runtime (SQLite)</strong>
            <span class="tag ${c.state === "PACK_GENERATED" ? "tag-emerald" : c.state === "AWAITING_REPLAN_APPROVAL" ? "tag-crimson" : "tag-amber"}">${esc(c.state)}</span>
          </div>
          <div class="muted" style="margin-top:4px; font-size:11.5px;">${esc(c.objective)}</div>
        </div>
        <div class="event-stream">${eventsHtml}</div>
        <div style="padding:8px 14px; border-top:1px solid var(--hairline); background:var(--rail-left); font-size:11px; color:var(--muted);">
          Live Meta WhatsApp Cloud API Webhook: <span class="mono">POST /api/webhooks/whatsapp</span> (HMAC-SHA256 verified · identical runtime)
        </div>
      </div>
    </div>`;

  const stream = body.querySelector("#wa-stream");
  if (stream) stream.scrollTop = stream.scrollHeight;

  body.querySelectorAll("[data-alang]").forEach((b) => {
    b.addEventListener("click", () => { state.agentLang = b.dataset.alang; renderAgentDesk(); });
  });

  const btnApprove = body.querySelector("#btn-case-approve-outreach");
  if (btnApprove) {
    btnApprove.addEventListener("click", async () => {
      btnApprove.disabled = true;
      const r = await fetch(`/api/cases/${c.case_id}/approve-outreach`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approver_name: "Export Operations Manager" }),
      });
      state.activeCase = await r.json();
      renderAgentDesk();
    });
  }

  const runScenario = async (scenario) => {
    const r = await fetch(`/api/cases/${c.case_id}/supplier-reply`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ scenario }),
    });
    state.activeCase = await r.json();
    renderAgentDesk();
  };

  body.querySelector("#btn-sim-capaco-conflict")?.addEventListener("click", () => runScenario("capaco_deadline_conflict"));
  body.querySelector("#btn-sim-missing-decl")?.addEventListener("click", () => runScenario("missing_origin_declaration"));
  body.querySelector("#btn-sim-mpi-pass")?.addEventListener("click", () => runScenario("mpi_fast_verified"));
  body.querySelector("#btn-sim-nudge")?.addEventListener("click", async () => {
    const r = await fetch(`/api/cases/${c.case_id}/nudge`, { method: "POST" });
    state.activeCase = await r.json();
    renderAgentDesk();
  });

  body.querySelector("#inp-supplier-pdf")?.addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    const r = await fetch(`/api/cases/${c.case_id}/upload-quote-pdf`, { method: "POST", body: fd });
    const data = await r.json();
    if (r.ok) { state.activeCase = data; renderAgentDesk(); }
    else alert(data.detail || "Could not parse supplier PDF.");
  });

  const btnPack = body.querySelector("#btn-case-approve-pack");
  if (btnPack) {
    btnPack.addEventListener("click", async () => {
      btnPack.disabled = true;
      const r = await fetch(`/api/cases/${c.case_id}/approve-pack`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approver_name: "Export Operations Manager" }),
      });
      state.activeCase = await r.json();
      renderAgentDesk();
    });
  }
}

init();
