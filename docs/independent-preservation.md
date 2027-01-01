# Independent preservation assessment

Inspection date 29 December 2026. This review compares the three frozen baselines with checkpoint `7eab5f2` and checks the concurrent local application. It deliberately precedes my workspace changes. The independent test file is [test_independent_preservation.py](../tests/test_independent_preservation.py). Run `python -m pytest -q tests/test_independent_preservation.py`. Fourteen tests passed after the product-level hold correction. The integration lead owns the separate Python API and route inventory.

## What survived

All 368 file entries in the three frozen ZIPs matched the size and SHA-256 entries in the preserved inventories by archive and relative path. The same relative path may occur in several releases. The original, improved and WhatsApp ZIP hashes began `328b2c67`, `0c4b3c16` and `b64e2f69` respectively.

I compared Git blobs at the checkpoint to separate material that stayed at its path, moved into the historic directory or changed. The five archive text files differing only in line endings count in the historical column. The original presentation remains a separate artifact from its newer counterpart.

| Baseline | Files | Same content at original path | Historic copy only or alongside newer version | Revised at original path | Unaccounted for |
| --- | ---: | ---: | ---: | ---: | ---: |
| Founder `b63f6c4` | 61 | 3 | 22 | 36 | 0 |
| Improved `2b3cad8` | 140 | 99 | 0 | 41 | 0 |
| WhatsApp `b2e3f2a` | 167 | 120 | 0 | 47 | 0 |

The founder assets still in place are the licence and the factory and port images. The [history folder](../history/b63f6c4) preserves the original results, submission files, pitch, filming controls, visual evidence, two benchmark utilities and verification tools. The remaining founder files comprise seven build, configuration and documentation files, nineteen application files and ten test files. The full frozen checkout remains necessary for the authentic original run. [replay_founder.py](../tools/replay_founder.py) handles that separately.

A literal scan of the improved and WhatsApp frontends, including handset and presentation files, found all 83 and 144 earlier IDs, 170 and 224 named functions including simple arrow declarations, 55 and 69 named button or command arguments, and 73 and 90 string switch labels respectively. The checkpoint retained every one of their 152 and 195 distinct Python test names. Name checks detect disappearance. They cannot demonstrate equivalent behaviour.

## Data and decision checks

I read the founder data definitions and rule pack body from the pinned archive independently of the restoration fixture. I compared canonical JSON hashes after sorting object keys, retaining list order, using UTF-8 and removing separator whitespace. The scenario comparison projects only the original fields, keeping newer evidence fields in the live application. In the preservation tests the reference hashes are constants.

| Verified data | Result | Where to inspect |
| --- | --- | --- |
| Original directory | All fields in all 20 named profiles in the same order. Exercise IDs are disjoint. | `/api/suppliers`, `/markets#suppliers` |
| Original trade models | All 20 models and all 169 product rules, plus six watchlist entries, 21 FX assumptions and 32 planning tariff examples | `/api/planning/rulepacks` |
| All five original shipments | Names, order, details, full materials and original document fields match | `/workspace`, `/api/planning/scenarios` |
| Market radar | Each scenario returns exactly 20 original markets and six held entries. The active lane agrees with its detailed origin verdict. | `/api/planning/run` |
| Historical benchmark and published-ruling examples | Ten and six complete historical records match. Both responses identify the archive. | `/api/planning/benchmark`, `/api/planning/rulings` |
| Current validation | Independently identified current run and negative-control check | `/api/benchmark`, `/api/v1/rulings-validation` |

In scenario order the original radar produced 19, 0, 0, 19 and 0 modelled passes. These are preserved planning calculations. National classification and the current evidence screen can legitimately hold the same product.

I also exercised 33 deterministic founder test bodies from the statutory, product, complex bill and published-example files in memory. I mapped calculation functions to the restored planning module, supplied the founder’s former defaults explicitly for the old synthetic fixtures, and loaded only the data-building functions of the hard benchmark. The paid comparison and external transports did not run. This diagnostic is distinct from the unchanged 65-test founder suite. Initially 31 of 33 agreed. The corrected product gate brought that to 32 of 33.

The one remaining difference is intentional. The historical garment example attached a receipt obtained from a document-free copy to a record containing an invoice classification discrepancy. In the current application a fresh signature requires an explicit request. The independent test shows the discrepancy, refuses a signature on the conflicting input, signs a planning draft for the clean version and confirms that only its matching vault accepts it. This strengthens the origin and evidence boundary.

## Interaction evidence

I compared 81 literal control IDs in the original planning HTML and JavaScript. The restored workspace retained 73 directly. Eight belonged to the older embedded supplier simulator. I traced their replacements through the WhatsApp preview and Shipment desk. The original single-page demo is now split across more than one surface.

| Original interactions | Observed equivalent |
| --- | --- |
| WhatsApp stream and new shipment | Open the WhatsApp agent from the trade workspace. Another shipment offers current inputs, named leads or a practice 12-day shipment. |
| Authorise request, reminder, supplier PDF, missing origin proof | In Shipment desk, approve the request, simulate a 48-hour reminder, open the alternate upload or text form, or choose the missing declaration response. |
| Late reply, alternative signed quote, final approval | The sample quote reports 18 days against 12. Approve the next supplier and read the ten-day quote. A separate approval generates the sealed record with verification and bundle links. |

This interaction ran in isolated Chromium and WebKit at 390 × 844 and Firefox at 1366 × 768. The embedded practice start and the direct desk exercise were separate synthetic cases. The older commercial alternatives remain available through named directory leads, while simulated replies come from fictional suppliers. No supplier communication left the test environment. No page exceptions, HTTP errors or external asset requests occurred on those journeys.

I also opened the cost sheet, market radar, document checks, drift calculator, editing, intake, signed-record verifier, API and saved comparison panels. The four layout checks used Chromium at 320 and 1440 pixels, WebKit at 390 and Firefox at 1366. All five samples were selectable with no page overflow or visible undefined/NaN output in these checks. Keyboard and contrast findings follow.

## Findings at inspection time

* A missing bill hid the founder planning exclusion on five inputs. In the current application those five now show the planning exclusion with zero relief. Copper and gold show quota holds. Toggling authority alone still leaves origin evidence unresolved. The national assessment stays separate.
* The selected queue row could retain Mumbai, a 4% shortfall and AED 135.9k after switching to the Central African Republic watchlist. The centre correctly held the market. The row needed current source data.
* The saved ten-case panel was visible. The six historical ruling examples had no equivalent discovery link in that panel.
* The initial automated accessibility scan found a missing slider label, an unnamed market selector, poor grey text contrast, keyboard-inaccessible scrolling regions, duplicate landmarks and heading structure issues.
* In the offline browser, `/docs` rendered a blank page when a CDN dependency was blocked. The OpenAPI JSON was available. The prior `/teleprompter` path redirected to the later public deck. The original filming controls and deck assets remained archived, with historic external font references and two image paths outside the current public asset set. These findings were sent to the integration lead.

The [separate workspace implementation note](workspace-accessibility.md) covers subsequent changes and retests. This snapshot does not certify current external tariffs, authenticate supplier claims, test a live messaging connection or endorse historic benchmark claims.
