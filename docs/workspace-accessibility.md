# Trade workspace follow-up

29 December 2026 · Local retest of `/workspace`. The [independent preservation assessment](independent-preservation.md) describes the earlier state. This report covers the planner's [markup](../cepa/static/workspace/index.html), [client](../cepa/static/workspace/app.js), [styles](../cepa/static/workspace/styles.css), local language support, number entry and the offline intake parser. The five original scenarios, server-side calculations and signing requirements are unchanged.

## What changed

### Planning results

* The client runs the five built-in examples through the existing planning endpoint to populate the inactive queue rows. It keeps the unmodified sample responses in memory for that page. If an example is unavailable its row invites the user to calculate it. Selecting a sample recalculates it.
* The selected row and shipment panel use a common interpretation of the latest accepted result. The destination comes from the corridor register. Edited names, origin questions, regional value gaps in percentage points, holds, duty at stake and modelled switch proceeds come from that run. An imported shipment has its own active row above the five examples. Switching examples restores the pristine sample rows.
* A pending destination shows a watchlist hold. There is no displayed saving for a blocked transaction. A model pass with a signing hold is labelled accordingly. Regional value includes the underlying model's treatment of partner materials. The separate national screening headline and link to the tariff explorer remain visible. The Destination check disclosure explains the current assessment. On the watchlist, the current hold leads the action panel and the original forecast stays available under Original planning assumptions.
* Edits are applied across the queue, shipment and action panels together. A superseded result cannot overwrite the newer choice. Rejected changes leave the preceding calculation in place. An active recalculation prevents draft signing. An unsaved part stays outside the cost sheet until Save. Cancel and Escape discard it. Changing AED cost invalidates a stale foreign amount. Modelled declaration renewals advance the selected letter's own expiry by 12 months, respecting leap years.
* Verification feedback clears when a field changes, on close and on reopen. An older reply cannot restore a result after the inputs change. The supplied public key identifies the signature being checked. Signer identity remains a separate check.

### Navigation and validation

The planning bar links to `/markets` with the current corridor and HS code, `/markets#suppliers`, `/desk` and `/operations`. Connect AI / API links to the local `/protocol` and `/docs` pages. Existing example requests, supplier lookup, rule packs and MCP configuration are available in that dialog.

The Saved test button now opens three views.

| View | Source | How to interpret it |
| --- | --- | --- |
| Saved test | `/api/planning/benchmark` | The original ten-case comparison, including the model output and failure detail. |
| Historical rulings | `/api/planning/rulings` | Six records from `b63f6c4`. Each shows its archived case, HS code, forum, statute, original finding and recorded outcomes. Quota authority, processing and document branches remain distinct. Zero rates remain visible. |
| Current checks | `/api/v1/rulings-validation` | Current fixture count, result, topic breakdown, version and negative-control outcome. These compare implementation behaviour with manually written expectations. |

The archive is historical evidence of what the earlier software reported. Users should independently confirm the operative legal text. The current checks do not validate the historical claims.

### Keyboard, language and layout

* Two page shortcuts lead to the selected shipment and to its actions. Native dialogs have titles, named close buttons, focus containment, Escape and return to the opener. The nested WhatsApp menu consumes its own Escape before the enclosing preview can close. The file input stays keyboard reachable.
* Parts use actual buttons with expanded state and labelled editing fields. The active queue item exposes its current state. Shipment views and language switches expose pressed state. The slider keeps its DOM node and keyboard focus through repeated recalculations. Results and validation errors appear in live regions.
* The document language, direction, title, controls and live feedback follow the selected language. Mixed-language pasted notes and edited product names use automatic direction.
* The three-pane desktop design reflows by available panel width. Smaller panels use wrapped labels, shorter grids and multirow part controls. The comparison table has a named keyboard-scrollable area. Scrollbars are visible. Field outlines, focus rings and muted text have stronger contrast. Touch controls have larger hit areas.

### Arabic workspace

Choose **العربية** or open `/workspace?lang=ar`. English remains the default. **English** returns to the original view. The switch updates the current URL, keeps the fragment and other parameters, and uses no account setting or remote translation. The local [interface dictionary](../cepa/static/workspace/language.js) contains the original product and material labels, destination names, statuses and explanations. The client applies them to current calculation fields. A view change never requests a fresh calculation or signature.

The queue moves to the right, the action panel moves to the left, and the regional value bar and threshold use the same right-hand origin. Trade lanes, amounts, dates, hashes and HS codes keep their reading order inside Arabic text. The model, documents, cost checks, classification, connection details, comparison, archived records, signing and verification controls all have Arabic labels and feedback. A new quote draft follows the interface by default. An explicit draft-language choice survives further interface changes.

Changing languages preserves unsaved part details, reviewer names, supplier references, selected panels and outstanding calculations. Signing stays disabled while the pending request completes. The archive, quotations from documents, technical payloads and signed preview retain the recorded language. The dossier, receipt and public key downloads use the original bytes. The browser tests compare the English and Arabic downloads and check that editing the signed text fails verification.

Arabic product search recognises terms in the existing demonstration catalogue. The request adds the corresponding catalogue keywords to the user's text. Candidates and treatment codes come from the same planning endpoint. An unmatched description invites another description or a heading. The catalogue and its example rates have the same limitations in both languages.

### Number entry

[Shared numeric entry](../cepa/static/numbers.js) accepts Western, Arabic-Indic and extended Arabic-Indic digits. A decimal mark such as `٫` and complete thousands groups such as `١٬٢٣٤٬٥٦٧٫٨٩` produce canonical decimal strings. A broken group such as `١٢٬٣٤` remains invalid. The editor preserves the label, ID, form name, submission value and default. It uses the existing minimum, maximum, required state and increment with a native number control for validation. Up and Down adjust the value by keyboard. Decimal attributes exposed to accessibility tools use a leading zero and expanded exponents without rounding the underlying input.

Load `/static/numbers.js` before the page controller and call `OriginBridgeNumbers.install()` once. It also observes numeric controls added later and changes to language or validation bounds. Repeated installation rechecks current values. Use `data-native-number` on a control or its ancestor before setup to keep native behaviour. Read-only controls, ranges and unmarked text fields retain their original behaviour.

| Operation | Use in the page controller |
| --- | --- |
| Check the control type | `OriginBridgeNumbers.is(field)` covers native and enhanced controls. Enhanced controls use a text editor with a numeric keyboard and spinbutton semantics. |
| Read a submitted value | Valid edits expose the canonical decimal string in `field.value`. `OriginBridgeNumbers.text(field)` returns an empty string for blank input and `null` for malformed text. |
| Read a number | `OriginBridgeNumbers.number(field)` replaces `field.valueAsNumber`. Empty or malformed values give `NaN`. Check form validity before using an amount. |
| Copy an amount | `OriginBridgeNumbers.set(target, source.value)` updates and validates the copy immediately. |
| Refresh immediately | `OriginBridgeNumbers.enhance(form)` after programmatic assignments, synchronous rendering or a form reset rechecks fields before immediate reads. Ordinary browser resets refresh after the default action. |
| Normalise a known HS field | `OriginBridgeNumbers.latinDigits(value)` keeps leading zeroes. Do not send identifiers, references, evidence or signed content through monetary conversion. |

### Arabic and mixed-language intake

The workspace sample uses an Arabic shipment heading and Arabic-Indic amounts. The [offline intake parser](../cepa/intake.py) handles the same note as pasted text or a text attachment. It separates product codes, shipment and factory prices, material costs, freight and subtotals. Multiple inconsistent values, unclear currency or mixed roles require clarification. A partial chat can still collect missing facts. Arabic names for the 26 destinations are routing hints. They do not determine the applicable tariff.

The [country parser](../cepa/origins.py) treats warehouses, dispatch points, supplier locations, packing locations and uncertain alternatives as insufficient to establish manufacture. A clear country in a free-text component remains unverified. The sample's four components total AED 440,000 against AED 580,000 FOB. No sample line gains verified origin or substitution permission through import.


## How to reproduce the checks

Use an isolated loopback service with temporary case storage, `CEPA_OFFLINE_ONLY=1`, `ORIGINBRIDGE_DEMO=1` and no live messaging credentials. The original journey creates exercise cases in that instance. Use the [browser check dependencies](../tests/browser/package.json). Set `APP` to its loopback URL. Set `SHOTS` to a writable local folder for optional screenshots and machine-readable layout, accessibility and touch reports. The checks were run sequentially.

```powershell
$env:APP = 'http://127.0.0.1:8994'
foreach ($browser in 'chromium', 'webkit', 'firefox') {
    $env:BROWSER = $browser
    $env:ENGINE = $browser
    node tests/browser/workspace.cjs
    node tests/browser/workspace-accessibility.cjs
    node tests/browser/workspace-arabic.cjs
    node tests/browser/workspace-touch.cjs
    node tests/browser/workspace-arabic-touch.cjs
    node tests/browser/workspace-numbers.cjs
}
python -m pytest -q tests/test_engine.py tests/test_universal_intake.py tests/test_material_sources.py `
    tests/test_replacement.py tests/test_workbook_input.py tests/test_web_app.py `
    tests/test_negotiation_language.py tests/test_intake_arabic.py tests/test_independent_preservation.py `
    tests/test_restored_product.py tests/test_mcp_and_v2.py tests/test_agent_runtime.py `
    tests/test_channel_agent.py tests/test_independent_commercial.py
```

### Results

| Playwright engine | Original journey | English layouts / axe | Arabic layouts / axe | Number form layouts / axe | English / Arabic touch |
| --- | --- | ---: | ---: | ---: | ---: |
| Chromium | Passed | 56 / 34 | 52 / 32 | 2 / 2 | 20 / 30 |
| WebKit | Passed | 56 / 34 | 52 / 32 | 2 / 2 | 20 / 30 |
| Firefox | Passed | 56 / 34 | 52 / 32 | 2 / 2 | 20 / 30 |

The workspace passed 324 layout checks and 150 touch checks. Its 198 axe scans returned no violations in the selected rules. The standalone number form passed six more layouts and six more axe scans. The smallest measured button, link or summary height in the touch sample was 44 CSS pixels. The shortest remaining body area of a tested dialog was 155 CSS pixels. Each engine produced seven local screenshots per language, two touch reports and three layout and axe reports. The exercise ran with Playwright 1.66.1 and @axe-core/playwright 4.14.1.

With `SHOTS` set, the Arabic views follow `workspace-arabic-<engine>-<view>.png`. The seven views are `desktop`, `editor`, `documents`, `mobile`, `mobile-shipment`, `historic-records` and `paste`. Layout results and axe findings are in `workspace-arabic-<engine>-checks.json`. The portrait and landscape measurements are in `workspace-arabic-<engine>-touch.json`. Downloads containing synthetic signed records stay inside the disposable browser session.

### Coverage

* [Original journey](../tests/browser/workspace.cjs) exercises the five shipments, 26 destination choices, English and Arabic RFQ, radar switching, drift, supplier swap, classification recheck, signing and tamper detection. It downloads the public key, receipt, dossier and vault, verifies the draft, uses the MCP supplier lookup, opens the saved comparison and triage, creates synthetic agent cases, imports a note and saves a part.
* [Accessibility and state checks](../tests/browser/workspace-accessibility.cjs) run at widths of 320, 390, 768, 961, 1191, 1280 and 1440 CSS pixels. The checks measure the document and its panels individually. They exercise skip links, focused controls, Escape and return focus, inline cancellation, successive keyboard adjustments to cost drift, named regions, both RFQ languages, the Arabic question and the nested agent menu. They compare the selected row with actual planning responses, open the watchlist disclosure and both historical and current results, check every archived status branch and preserve explicit zeroes. They cover an invalid input, a simulated rejected edit, an intentionally delayed calculation during signing, reordered results and clearing a now-stale verification. The shared runner checks WCAG 2.0 and 2.1 A/AA rules with axe.
* [Touch checks](../tests/browser/workspace-touch.cjs) exercise 320 × 568 and 568 × 320 viewports with coarse pointers. They tap each planner tool, inspect the remaining dialog scroll area and check that visible buttons, links and disclosure summaries outside the hidden skip navigation are at least 44 CSS pixels high. They also check for clipping in nested panels.
* [Arabic journey](../tests/browser/workspace-arabic.cjs) checks mirrored geometry, language and navigation, keyboard focus, bidirectional values, draft preservation, shipment editing, origin holds, in-flight calculations, source records, import errors, local agent entry, signature verification and file equality. The copy check intercepts a synthetic draft inside the isolated page. The system clipboard stays untouched.
* [Arabic touch checks](../tests/browser/workspace-arabic-touch.cjs) run the common touch tests with an Arabic locale and the explicit language switch. The additional actions open archived records, machine-readable rules, source text and the cost view.
* [Number controls](../tests/browser/workspace-numbers.cjs) use a standalone in-memory form. The tests cover grouping, precision, arrows, custom errors, programmatic copies, repeated setup, defaults, resets, changing validation bounds, incoming controls and locale changes.
* The Python regression run passed 674 tests. Its 137 [Arabic intake cases](../tests/test_intake_arabic.py) cover notes, routing and ambiguous origin claims. The remaining tests cover original inputs and archives, other intake formats, material prices, engine decisions, the chat runtime, commercial cases, the restored product and public MCP behaviour.

The originally reported muted text measured 4.20:1 against the left rail. With `#59626e` on `#f7f7f5`, the calculated ratio is 5.76:1. The same text on white measures 6.18:1. The retained benchmark table can scroll horizontally inside its named region. No unrelated pane requires horizontal scrolling in the tested states.

### Observed examples

| Interaction | Result |
| --- | --- |
| Open the original serum example | Regional value 30.97% against 35%, a 4.03 percentage point gap. The example's proposed switch is AED 135,920 net. |
| Use Market Radar to switch to the Central African Republic | The row reads Dubai → Bangui and Watchlist hold. Current screening asks the exporter to confirm entry into force. The duty reduction is unavailable. The original forecast is under Original planning assumptions. |
| Select another product while an Australian result is delayed | The aluminium case, its AED 105,700 net estimate and its own actions remain selected after the late reply arrives. |
| Change any input on a successfully verified record | The valid banner clears immediately. Rechecking an edited dossier fails. |
| Inspect the archived quota example | Separate outcomes appear for the cases with and without quota authority. The current engineering checks are available independently. |
| Enter `٧٢٠٬٠٠٠٫٢٥` and `۶۲۰۰۰۰` in the Arabic shipment editor | The submitted FOB and EXW amounts are AED 720,000.25 and AED 620,000. |
| Change language while signing | The reviewer name stays intact. The signing button stays disabled until the current request completes. |
| Paste the Arabic sample and upload it as text | Both yield product code 33049990, the UAE to India route, AED 580,000 FOB and the same four unverified components. |
| Describe a warehouse or dispatch point as `مخزن الإمارات` or `تشحن من الإمارات` | The country of manufacture stays unresolved. |

The scope of these checks is the locally served application and supplied synthetic examples. The tests used emulated browser sizes and input modes. They did not use a screen reader, physical mobile device or a live supplier channel. Automated findings alone cannot certify accessibility conformance.
