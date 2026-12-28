# OriginBridge evidence file

**Review date 28 December 2026.** A working, open-source prototype for a UAE freight forwarder. Shipment decisions, requests and supplier responses are simulations. This file distinguishes published source material, internal tests and commercial assumptions.

[Open the shipment](https://originbridge-web-production.up.railway.app/) · [Try five days](https://originbridge-web-production.up.railway.app/?days=5) · [Inspect the checks](https://originbridge-web-production.up.railway.app/?view=tests) · [Watch the captioned silent walkthrough](https://originbridge-web-production.up.railway.app/deck/#5) · [Try the material check](https://originbridge-web-production.up.railway.app/?view=notice)

## The decision

Can a UAE factory change a retail bottle before a bank deadline, and on what terms would the exporter agree to do so? In the sample, a customer has ordered serum for Mumbai. The costing, countries, goods, names, values, shipping terms and suppliers are fictional. Procurement records are needed to verify a real source.

| What the reviewer can change | What the current sample does |
| --- | --- |
| Leave twelve days | The planner starts with A at an estimated eleven days. Approving its request creates a simulation event. |
| Read A’s PDF | AED 124,200, valid for seven days, supply in eighteen. The price window and delivery period have different meanings. A misses the deadline. |
| Compare the alternatives | B is the lowest-cost remaining estimate within the deadline. The approval for A cannot be reused for B. |
| Select an expired declaration for B | The model holds the quote. A replacement that covers the shipment date is needed. |
| Select Sample approval pending | The proposed delivery is on time, but an outstanding sample decision blocks the quote. A corrected reply is needed. |
| Read a current B reply | AED 126,850 and ten days. The system recalculates the origin screen and commercial impact. An operator must still approve the review. |
| Ask about twenty days **after** the two valid replies | The read-only tool reuses both quoted prices and delivery times. A now leads. The original case remains at twelve days. |
| Give a new case nine or five days | At nine days C can be examined. At five, no simulated option fits. The agent escalates. |

### Is the part actually interchangeable?

[Ashwani’s published private-label process](https://ashwanillc.com/private-labelling/) describes packaging and artwork samples, a bill of materials, minimum quantities that depend on packaging, and production after approval. This is an example of how a cosmetics order can work. We have no relationship with the company and no evidence about its use of this trade route.

The serum example assumes a pre-approved alternative and a comparable delivered total covering the entire order. The earlier importer treated missing replacement permission as a yes. The corrected planner requires explicit permission to seek an alternative. Permission to explore and acceptance of a specific quote are separate decisions.

* For the workbook use Materials H. For a simple table use one **Swappable** column with Yes or No. Blank permission stays off. Conflicting permission and lock fields require correction. In structured input use a Boolean `swappable` on the material. Notes and OCR cannot authorise a search.
* A response naming another input, disclosing a short quantity or indicating a pending sample can block a proposed supplier. The parser recognises selected phrases. It cannot check physical compatibility, count a consignment or detect every exception.
* The external quote review requires a matching SHA-256, a declaration reference and expiry, `checked: true` for the declaration and `fit_checked: true` for the specification, quantity and approvals. The record carries the input, quote digest and basis for that assertion. The sample PDF route records a simulation. Neither is issuer verification.
* [Replacement checks](../tests/test_replacement.py) test missing permission, scope, partial orders and review controls. The [large fixtures](../tests/test_hard_engine.py) are checked first with their original permissions omitted and again with all original alternatives explicitly enabled. The 36- and 40-line examples retain their expected optima.

### Time for production and certification

The base example uses twelve calendar days for the supplier decision. The actual shipment window is capped by any earlier explicit shipment or credit date. The user can [reserve three days for processing](https://originbridge-web-production.up.railway.app/?reserve=3). The supplier then has nine days. A’s 18 and B’s 10 are too slow. C is an eight-day **estimate** until an acceptable quote arrives. The model would leave one day unallocated after the three reserved days. Neither feasibility nor bank acceptance has been confirmed. With five days reserved, none of these options fits.

The [UAE Ministry of Economy and Tourism’s India certificate service](https://www.moet.gov.ae/en/w/%D8%B4%D9%87%D8%A7%D8%AF%D8%A9-%D9%85%D9%86%D8%B4%D8%A3-%D9%84%D9%84%D9%87%D9%86%D8%AF) describes factory approval, registration and commercial evidence. For a trading company, check the applicable purchase certificate from the factory. This is a separate manual step. Delivery of bottles alone cannot establish feasibility, an official certificate or acceptance. Check the applicable fees, production and testing plan, application time, loading cut-off and the bank’s actual terms. A credit expiry can differ from the last permitted shipment date. Enter the earlier operational constraint and a realistic allowance. The prototype never verifies government registration or an issuing authority’s decision. Its certificate costs, third-party processing and transport charges remain outside the illustrated difference.

### Origin calculations

The worked assumption is Indian tariff line **33049990**. Confirm classification, qualifying manufacture, customs valuation, direct consignment, records and the rules applicable on the relevant date with a professional.

* [India’s tariff schedule, p. 72, serial 3950](https://www.commerce.gov.in/files/2025-04/Chapter-2-Annex-2A-Copy-of-India-UAE-CEPA-Final-Offer-to-UAE-Schedule-of-Tariff-Concessions-As-shared-on-20.12.21-1045AM.pdf#page=72) supplies the 20% comparison and the concession schedule. The Indian [2026 notification, Table I, serial 3615, PDF p. 515](https://egazette.gov.in/WriteReadData/2026/271472.pdf#page=515) is the separate check on the 0% preferential rate for this example. The comparison is a treaty schedule value. It may differ from the rate otherwise payable today.
* [Annex 3B, chapter 33](https://www.commerce.gov.in/files/2025-04/Chapter-3-Annex-3B.pdf#page=4) and [Chapter 3](https://www.commerce.gov.in/files/2025-04/Chapter-3.pdf) provide the basis for this example’s tariff subheading change and 35% ex-works or 40% FOB value tests. The retail packing is counted in the value calculation. A supplier’s address alone cannot make the bottle originating.
* Ex-works value AED 620,000 less foreign inputs AED 428,000 leaves AED 192,000. Divide by AED 620,000 for 30.967742%. The threshold amount is AED 217,000. The gap is AED 25,000 or 4.032258 percentage points.
* Assume the AED 118,000 imported retail bottle line can be replaced by a documented originating line at unchanged ex-works value. The remaining non-originating inputs are AED 310,000. That gives 50%. Recalculate whenever prices, materials, quantities or evidence change.
* FOB is AED 650,000. This example separately assumes a customs value of AED 650,000 and a 10% surcharge on duty. The importer’s conditional comparison is 650,000 × (20% − 0%) × 1.10 = **AED 143,000**. Without that surcharge assumption the difference is AED 130,000. Check actual [surcharge treatment](https://www.cbic.gov.in/resources/htdocs-cbec/social_welfare_surcharge_levy.pdf), additional taxes and exemptions separately. No customs value means no monetary estimate.

| Offer at unchanged valuation | Input cost | Extra spend | Importer relief less extra spend | Fits 12 days? |
| --- | ---: | ---: | ---: | --- |
| A, original estimate | 125,080 | 7,080 | 135,920 | Estimated yes |
| A, simulated quote | 124,200 | 6,200 | 136,800 | No, 18 days |
| B, simulated quote | 126,850 | 8,850 | 134,150 | Yes, 10 days |

The buyer receives the duty relief. The factory pays for the input. The original listed costs are AED 508,000 in materials and AED 106,000 in labour and overhead. AED 620,000 less AED 614,000 leaves AED 6,000. B changes that remainder to **minus AED 2,850**. A contribution of AED 8,850 from the buyer restores the original AED 6,000 and leaves the buyer AED 134,150 in this fixed-value illustration. No one has agreed terms. Recheck the customs and origin consequences of any change to price or contract.

### Material inputs

* The [two-sheet planning workbook](../cepa/static/OriginBridge-planning.xlsx) starts a sourcing decision with Shipment and Materials. The three-sheet workbook adds Documents. The four records in the letter-of-credit example are an internal release check for this scenario. [See the review and correction process](reviewer.md) for what remains unresolved after a seal.
* The three-sheet workbook is the preferred way to carry a complete example. Provide values only. Formulas, conflicting totals or inconsistent currency labels require correction. For a generic sheet, use one description, HS, origin, proof, total cost and currency column each. Alternatively provide quantity and unit price. Review all extracted rows against the original.
* [The importer](../cepa/material_values.py) extends unit costs in their source currency, applies a fixed [illustration rate](../cepa/schedules.py) and rounds the total once to the nearest fil, with ties rounded up. At the illustrative USD rate, 100,000 × USD 0.01 × 3.6725 gives AED 3,672.50. Confirm the transaction rate and enter a reconciled AED value for an actual analysis. A currency label on an AED amount can describe exposure without implying that a conversion was performed. Bare tabular prices default to AED. Use ISO codes to avoid symbol ambiguity.
* Country codes use the [UN M49 alpha-2 table](https://unstats.un.org/unsd/methodology/m49/overview/) plus TW. An exact city in a dedicated origin column is an unverified hint. A message never supplies proof. Unrecognised or conflicting names require review. The list of [name variants](../cepa/origins.py) is limited. Missing inputs should not be resolved from a supplier address.
* Text, email, Word and searchable PDF intake is a first pass. Put one explicit amount and currency on each line, identify the FOB price separately and verify what was included. Layouts and wording can omit or misclassify rows. The analysis cannot establish that the original bill was complete.

### A problem grounded in public evidence

The [India–UAE joint committee report of 27 November 2025](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2195127&lang=2&reg=48) identifies origin certificates among issues the parties discussed. The [Dubai Chambers annual report, 2025, p. 17](https://www.dubaichambers.com/documents/20119/0/DC%2BAR%2B2025%2B-%2BEnglish%2B1.pdf/bf2038f4-6774-354f-5305-b26261068d82?t=1777356463009#page=17) reports 852,184 certificates of origin issued by the chamber. That figure spans many transactions and markets. It does not count CEPA errors or prospective customers.

[Mundra Customs show cause notice 42/2025–26, paragraph 46](https://gujaratcustoms.gov.in/juridictional_commissionerate/public/storage/pdfs/nAFt5nq4MoqJ8wZZrqUG1oX6u9a9ul4mn9FKFKZw.pdf#page=171) discusses an alleged inconsistency involving nylon in the input record and polyester in a fabric test. It is a notice, with allegations open to dispute. We infer no final decision or wrongdoing. The source host may be unavailable in some networks. The reference is GEN/ADJ/COMM/764/2025, 26 December 2025, PDF p. 171.

The [evidence exercise](https://originbridge-web-production.up.railway.app/?view=notice) places two hand-labelled observations against one input. All other facts, including price and manufacturing, are fictional. Both versions have 52.63% modelled local value. In the mismatched version the system holds the file. Change just the reported fibre in the [control](https://originbridge-web-production.up.railway.app/?view=notice&control=1) and the conditional origin screen passes. Both lack a duty estimate. The app compares fields a reviewer explicitly linked. It cannot infer chemistry, authenticate a report, or adjudicate that historical matter.

## Test evidence

| Test and scope | Result | Interpretation |
| --- | --- | --- |
| [Internal reference cases](../cepa/data/reference_cases.json), expected values committed in a8c3262 before the implementation changes | 45 expected results matched. A separate deliberately wrong expectation was rejected. | An internal regression suite. No external validation or model comparison. |
| [Question routing](../results/routing-2026-12-28.json) | 65 expected routes, one request for clarification, zero incorrect routes in 66 development examples | Tuned in house on English and Arabic. This measures tool choice only. |
| [Service timing for the earlier build](../results/journey-2026-12-28.json) | 30 runs. Median 288.56 ms, nearest-rank p95 343.08 ms. Three simulated approvals in each run. | One repeated sample in Python 3.11 on Windows after one warm-up. Includes workbook parsing, SQLite, both PDF quotes, an alternative deadline, a ZIP and a receipt check. Excludes browser, network, supplier and staff time. |
| [Browser scenarios](../tests/browser/check.cjs) | Chromium, Firefox and WebKit with thirteen viewport widths. Separate accessibility scans in Chromium. | Checks the displayed workflow, stale approvals, file comparison, English and Arabic. Re-run on a disposable local copy. |
| [Planning and handoff](../tests/browser/handoff.cjs) | Cost sheet alone, a weight conflict, a draft, a replaced declaration, an offline correction and a new seal. | Cross-browser development checks. No Chamber or broker participation implied. |
| [Rebuilt sources](../cepa/data/manifest.json) | 11,908 Indian and 6,752 Australian tariff lines in the agreement extracts | A line present in a schedule can still need specialist review. This is a fixed-date source snapshot. |

The old parser confused price validity and delivery. The current path looks for an explicit delivery term, checks conflicts and refuses to promote uncertain input. The previous display could treat an expired declaration as adequate. Evidence dates now have to cover the shipment. The former ten-case model comparison mixed self-assessment and inaccurate expected rates. It has been withdrawn. The reference suite includes changed schedules, borderline conditions, origin calculations and unwanted quote interpretations.

The question model uses local word and character TF-IDF features and nearest-neighbour classification. The planner chooses an action from current evidence and prior attempts using explicit rules. The model cannot send, approve, sign or change a case. This workflow needs no paid model call.

The review record is signed by the demo service. The QR checks the stored record and the browser can compare the exact PDF locally. A valid signature alone cannot authenticate the supplier or establish origin. The bundle verifier is most meaningful when the reviewer has separately pinned the issuer’s public key. A new ephemeral key may appear after restart. Access is scoped to the browser session. Cases expire for retrieval after 24 hours or earlier on reset or deletion. The routine purges expired rows during later database activity. The service does not encrypt the SQLite file at application level. Use fictional or redacted inputs only.

## Market

The first user hypothesis is the documentation lead at a freight forwarder near Jebel Ali. The director or owner controls the purchase. The India desk needs access to factory inputs, origin records and customer authority to negotiate. A forwarder that sees only the finished invoice may be a poor fit.

[Maersk’s UAE customs services](https://www.maersk.com/local-information/imea/uae/local-solutions/customs-services) describe support for origin documentation. The published export clearance checklist asks for commercial and delivery documents. It does not list the manufacturer’s bill of materials. One provider’s list cannot establish practices across the market. This is a reason to test timing before counting a prospect. Ask which desk receives the costed inputs with permission before procurement, who can approve a change, and whether the factory has enough time left to act. If the first contact receives paperwork after the order, try the manufacturer’s export team or a pre-shipment advisory desk.

On 28 December 2026 we counted only the Individual Members section of the [FIATA UAE directory](https://fiata.org/directory/ae/). Uppercase and collapse whitespace in each listed business name, then count distinct names. Of 478 listings, 474 names remain. Filtering the postal city to exactly DUBAI leaves 447 rows and 444 names. Filtering that subset to addresses including JEBEL ALI or JAFZA leaves 41 names. Other spellings and post-office addresses can miss a business. Branches and legal entities may represent one buyer.

[Aggregate count and checksum](../results/directory-2026-12-28.json) · [Recount script](../tools/count_directory.py). Its only optional research packages are beautifulsoup4 and requests. It prints aggregates. No contacts are needed. Live directory changes may give different results.

| Prospecting proxy | Count | Support fees at AED 150,000 per firm per full year |
| --- | ---: | ---: |
| UAE directory ceiling, TAM proxy | 474 names | 71,100,000 |
| Narrow geographic list, SAM proxy | 41 names | 6,150,000 |
| First 12 months, SOM target | 1 paying firm | 150,000 annualised |

TAM, SAM and SOM here describe a bounded list and a sales goal. The number of qualified desks, adoption, current spending and likely conversion are unknown. A contract signed late in the year contributes fewer than twelve months of fees.

[Al-Futtaim Logistics](https://www.aflogistics.com/en/our-services/freight-forwarding-and-customs-clearance) describes its brokerage work. [Badami Logistics](https://badamilogistics.com/) and [Bridgeway Shipping](https://bridgewayshipping.com/contact-us/) are two more directory prospects. No relationship, interest, endorsement or buying decision is implied.

[Trademo](https://www.trademo.com/global-trade-management/fta-qualification) already recalculates qualification when sourcing changes. [MIC](https://www.mic-cust.com/products-services/trade-compliance-software/free-trade-agreement-management/solicitation-of-supplier-declarations/) automates supplier declarations. Our proposed evaluation is a late reply with a hard deadline, a changed offer and separate buyer and factory economics. We have no comparative performance or price study. The code is open. Long-term value would depend on the quality of local review, integrations and customer-approved sourcing data.

There is evidence of adoption in a different market. [MIC reports a deployment at ZF](https://www.mic-cust.com/mic-blog/insights/nd/how-zf-benefits-from-the-new-eu-uk-trade-and-cooperation-agreement-from-the-start/) for preferential origin calculations. [ZF’s purchasing terms, China provisions, p. 15](https://www.zf.com/site/supplierboard/media/zf_media_import/purchasing/conditions_of_purchase/ZF_TERMS_AND_CONDITIONS_OF_PURCHASE_Version_May_2019_EN.pdf#page=15) show how one manufacturer puts origin documents into supplier terms. The deployment is vendor-reported and outside this corridor. It supports testing the manufacturer as a second buyer hypothesis. It says nothing about what a Dubai forwarder would pay.

## Economics

**Commercial hypotheses only.** No accepted price or revenue is claimed. The working prototype and MIT-licensed code can be examined free. A customer could pay for a private build and continuing maintenance.

| Proposed unit | AED | Condition |
| --- | ---: | --- |
| Private setup | 60,000–120,000 once | Confirm system, deployment, security, licensing and scope first. |
| Support and rule maintenance | 10,000–15,000 per firm per month | AED 12,500 used for arithmetic. Obtain explicit buying evidence. |
| Optional event | 15,000–25,000 per workshop | One-off only if a sponsor agrees. Excluded from base calculations. |

At seven supported firms for twelve full months, support fees would be AED 1,050,000. Eight separately sold workshops at AED 20,000 could add AED 160,000 **only in a year that they are sold**. Integration fees require separate scope and delivery. None of these is contracted.

The annual cost scenario at that scale assumes AED 18,000 for hosting, AED 55,000 for licensing and accounting, AED 88,000 for travel, AED 240,000 for a local specialist and AED 180,000 for integration engineering. Total AED 581,000. These are founder planning assumptions, before founder compensation, taxes, sales effort, insurance, customer-specific overruns and contingencies.

| Sensitivity at 100 completed reviews per firm per month | One firm | Four firms | Seven firms |
| --- | ---: | ---: | ---: |
| Annual support in AED | 150,000 | 600,000 | 1,050,000 |
| Annual reviews | 1,200 | 4,800 | 8,400 |
| Listed annual cost divided by completed reviews | 484.17 | 121.04 | 69.17 |
| Difference between support and full listed budget | −431,000 | 19,000 | 469,000 |

Holding the entire mature budget fixed exposes the risk at low utilisation. Four firms would only just cover those listed costs. A smaller launch would have to defer hires, work remotely and fund custom implementation from a signed customer scope. This table cannot establish net profit.

### Cost of completing a review

* The measured sample used zero paid model calls. Local parsing uses the same compute as the app. No separately metered external tool or message was used.
* At seven firms and 100 completed reviews per firm monthly, AED 18,000 / 8,400 = AED 2.14 hosting per review. This includes routine rechecks only while capacity remains within the budget. At 50 completions per month per firm it doubles. Retry frequency and burst capacity need measuring.
* The same allocation for all listed costs, including assumed maintenance engineering and specialist time, is AED 69.17. Hosting is inside that figure. Customer setup labour, staff time and infrastructure outside the shared allowance need separate quotes.
* The buyer pays AED 125 in support per completed review at 100 a month. At 50 it is AED 250. The team must recover at least that through faster decisions, incremental service fees or avoided errors. At 100 reviews a month, the first year’s setup adds AED 50–100 per review before staff time. Customer review cost equals total minutes spent on approvals, corrections and retries times the loaded hourly rate divided by 60. Neither input has been observed.

## Trial

[Run the voluntary exercise](https://originbridge-web-production.up.railway.app/trial/) or [open the Arabic version](https://originbridge-web-production.up.railway.app/trial/?lang=ar). Only the synthetic case is processed by the service. The exercise asks for the reviewer’s role and prior exposure, takes an unassisted decision and opens the working desk. It records progress and whether help was used. The reviewer can stop early and save a local report. No report is submitted automatically. The two steps require different work. Do not infer time saved, identity, a field deployment or a purchase from the exported answers.

No documented OriginBridge trial with a broker or exporter, willingness to pay, independent specialist review or committed pilot is claimed. The following is the protocol proposed to test demand.

1. Interview five documentation leads about the last comparable file. Obtain the decision owner, permission to use a redacted file, current process, elapsed and staff time, escalation rate and access to costs. A refusal or an inaccessible bill of materials is a finding.
2. Have an independent specialist record expected outcomes, missing evidence and mandatory holds for ten historical files before exposing the prototype to them. Use a private reviewed environment. Start with one file and proceed only with consent. Avoid names, account numbers and commercially sensitive terms.
3. Compare decision, explicit holds, first-choice fit, corrected quotes, time including manual checks, file completion, retries and corrections. Retain all errors. Stop on any missed critical hold, correct the cause and rerun both the original set and fresh examples. A small clean set would justify more testing only.
4. Ask the budget owner for a priced response with a concrete next step. Require local trade, security, access and retention review before a private pilot. Track return use without founder assistance after 30 days, renewal and observed cost per completed case. Stop if the paying desk cannot justify the cost even when the importer could save money.

## Team

[Aaron Bost](https://www.cylentis.com/about) leads engineering, delivery and discovery at Cylentis AI in Sydney. The [2026 AFR BOSS finalist recognition](https://www.cylentis.com/afr-most-innovative-2026) relates to Cylentis AI. It is separate from OriginBridge. A UAE specialist, Indian customs reviewer and cooperative freight desk are required for field validation.
