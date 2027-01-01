# OriginBridge: Dubai AI Agent Championship Portal Answers

Track: Best Business AI Agent
Live Judge App (No Install or Login): `https://originbridge-web-production.up.railway.app/`
Public MIT GitHub Repository: `https://github.com/CylentisAI/originbridge`
Live AI Plug-In Endpoint (MCP): `https://originbridge-web-production.up.railway.app/mcp`
Open Treaty Rule-Packs (JSON): `https://originbridge-web-production.up.railway.app/api/v1/rulepacks`
Developer API Docs: `https://originbridge-web-production.up.railway.app/docs`
License: MIT Open Source (free forever for Dubai businesses, developers, and Dubai Chambers)

---

## Part 1: AI Agent Business Canvas (All 12 Sections / 48 Official Questions)

### 1. Problem & Opportunity

1. **What specific problem are you solving?**
   The UAE has signed nearly 40 trade agreements (Comprehensive Economic Partnership Agreements, or CEPAs), with **20 officially in force** as of late 2026 (including India, Australia, Türkiye, Indonesia, Malaysia, Vietnam, Chile, South Korea, New Zealand, the 5-country Eurasian bloc, and DR Congo). Those agreements drop foreign import taxes to 0%. Yet everyday Dubai factories and exporters still lose 11% to 22% tariff breaks because checking product origin rules across multi-currency cost sheets, phased tariff schedules, excluded product lists, transit rules, and foreign customs audits is too slow and risky to do by hand for every shipment. When a product falls even 4% short of the local UAE content cutoff, the exporter loses the entire duty break.
2. **Who experiences this problem most acutely?**
   Export managers and owners of Dubai manufacturing businesses in Jebel Ali Free Zone, Dubai Investments Park, Dubai Industrial City, DMCC, and mainland industrial areas, along with Dubai freight forwarders and customs brokers clearing hundreds of shipments a month across UAE trade lanes.
3. **Why is this problem urgent now?**
   Dubai Chamber of Commerce issued **852,184 Certificates of Origin in 2025** (+7.7% year on year) across **AED 356.5 billion** in member exports and **292,486 active member companies**, while UAE non-oil foreign trade passed **AED 3.8 trillion** ($1.03T USD). The Australia-UAE trade deal took effect on 1 October 2025, the UAE-India deal hits its Year-5 tariff cuts in 2026/2027, and foreign customs authorities actively audit Certificates of Origin for back taxes (such as India's origin-verification rules). Exporters need practical software right now to turn signed treaties into real cash flow and local UAE factory orders.
4. **What happens if it remains unsolved?**
   Dubai businesses keep paying 11% to 22% standard import taxes on goods that are one local supplier swap away from 0% duty. Parts budgets keep flowing to overseas suppliers instead of *Make it in the Emirates* factories in Jebel Ali and Dubai Investments Park, and exporters who guess on paperwork risk retroactive customs fines and port storage holds.

---

### 2. Customer Segment

1. **Who is the primary buyer or user?**
   **Primary Users (Free Forever):** Export teams at small and mid-sized Dubai factories and customs clerks at freight forwarders.
   **Paying Customers:** (a) Large Dubai freight forwarders, logistics providers, customs brokers, and AED 50M+ exporters paying for private custom software integrations and monthly treaty maintenance; and (b) Dubai Chambers, Free Zone authorities (Jebel Ali, Dubai Investments Park, Dubai Industrial City, KEZAD), and trade councils sponsoring hands-on exporter workshops.
2. **What defines this customer group?**
   The UAE's national freight association (NAFL) represents **450+ freight forwarders**, Jebel Ali Free Zone houses **650+ logistics firms** out of **11,000+ registered companies**, and roughly 95% of Dubai Chamber's 292,486 active members are small and mid-sized businesses. Our paying commercial buyers are the roughly 300 high-volume Dubai freight forwarders and large industrial exporters (out of ~2,500 across the wider UAE) moving regular cargo who need automated compliance inside their own shipping systems rather than manual spreadsheets or a public web page.
3. **What jobs are they trying to get done?**
   Check before shipping whether a product legally qualifies for 0% duty; spot missing supplier origin letters or packing-list conflicts before foreign customs or banks reject the shipment; find the cheapest UAE factory swap that turns a failing shipment into 0% duty; and assemble a tamper-proof evidence pack for a Dubai Chamber Certificate of Origin.
4. **How do they currently handle this task?**
   Manual Excel spreadsheets, slow WhatsApp and email chasing of suppliers for origin letters, paying trade consultants AED 15,000 to AED 45,000 per product review, or simply paying full standard tariffs because the rules feel too risky.

---

### 3. Value Proposition

1. **What outcome does the agent deliver?**
   OriginBridge turns a messy Excel or CSV product cost sheet, or an English and Arabic WhatsApp note, into an exact UAE trade-deal verdict in under 2 milliseconds. When a shipment falls short, it calculates the lowest-cost local supplier swap, matches verified operating UAE factories, drafts a held-unsent English and Arabic quote and origin-letter request, and seals a tamper-proof Certificate of Origin evidence pack.
2. **How is it meaningfully better than existing options?**
   Plain AI chat tools guess on detailed tariff tables, miss conflicting carton marks on packing lists, and cannot match real UAE factories or produce offline-verifiable audit receipts. In our blind 10-case test (24 to 40 multi-currency part lines per shipment), OriginBridge scored **10/10** in **7.0 milliseconds** versus **8/10** in **75.5 seconds** for raw `gpt-6.3-astra` (more than 10,000x faster, removing a 20% tariff-schedule error rate).
3. **What measurable benefit does the user gain?**
   In our flagship Dubai Investments Park skincare example (export value AED 650,000 to Mumbai), swapping one Chinese bottle supplier (AED 118,000) to a verified Jebel Ali factory lifts local UAE content from 31.0% to 50.2%. That removes **AED 143,000** in Indian import tax per container (**AED 135,920 net** after an estimated AED 7,080 local price difference, or **AED 1.63M/year** across 12 shipments) while redirecting AED 118,000 per shipment to a UAE factory.
4. **Why would customers switch to your agent?**
   Small exporters face zero price barrier because the core tool is free open source forever. Large freight forwarders pay because wiring OriginBridge privately into their daily shipping software lets them stop bank document rejections and offer instant 0% duty savings to hundreds of exporter clients without hiring extra trade lawyers.

---

### 4. AI Agent Solution & Capabilities

1. **What specific tasks does the agent perform?**
   Covers the full Dubai export workflow across **all 20 active UAE trade agreements** (plus 6 signed deals waiting on ratification):
   - **Product Code Check & 20-Country 0% Market Radar:** Flags excluded look-alike customs codes early and scans all 20 active UAE trade deals across 5 continents in under 15 ms (clearly separating 4 flagship corridors with full 8-digit 2027 tariff tables from 16 corridors running verified origin rules, while blocking deals not yet in force like Philippines, Kenya, and Nigeria).
   - **Messy Multi-Format Intake & Exact Origin Checks:** Reads ugly multi-tab Excel workbooks (even when logos push headers down to Row 8, with Arabic and English columns, Qty x Unit Price, mixed USD/EUR/CNY/INR/AED currencies, and Subtotal/Grand Total rows auto-stripped), supplier PDFs, Word tables, WhatsApp chat exports and pasted notes, JSON exports, and phone invoice photos (via Vision OCR when connected, failing closed offline) without ever guessing blank countries. Enforces 2027 phased tariff tables, import quotas and extra customs surcharges, special gold-jewellery margins (3.5% to 7%), third-country transit controls, retail vs. transport packaging rules, textile weight allowances, all 9 non-qualifying minimal-processing blocks (like simple repackaging or basic screwdriver assembly), per-treaty certificate expiry windows (including Israel's 6-month limit vs. 12 months elsewhere), Vietnam's factory-price valuation rule and 20% small-parts allowance, Indonesia's required government form, self-certification bans on India and Indonesia, and automatic blocks when packing-list origin stamps contradict the cost sheet.
   - **Local UAE Sourcing:** Calculates the lowest-cost supplier swap, matches verified *Make it in the Emirates* factories, and holds a bilingual English and Arabic quote request for human sign-off.
   - **Autonomous WhatsApp Trade-Rescue Loop (AI proposes · Trade Engine verifies · Durable Runtime authorises):** Persists every export case in a durable SQLite state machine (`RECEIVED → ANALYSED → AWAITING_OUTREACH_APPROVAL → WAITING_FOR_QUOTES → REVALIDATING → [Conflict -> REPLAN] → AWAITING_FINAL_APPROVAL → PACK_GENERATED`) wired to both a live Meta WhatsApp Cloud API webhook (`POST /api/webhooks/whatsapp`, HMAC-SHA256 verified) and a live interactive browser WhatsApp desk. When Supplier #1 replies with a real PDF quote whose delivery lead time misses the buyer's bank Letter of Credit deadline, the agent autonomously catches the clash, pivots to Backup UAE Factory #2, checks origin proof and net profit, holds for explicit human sign-off, and generates a **Bilingual English/Arabic Pre-Filing Evidence Pack PDF** with a privacy-safe scannable QR integrity seal (`/verify/{case_id}` — proves authenticity without exposing supplier prices; clearly stamped *Pre-Filing Pack — Not an Official Certificate* so it feeds official Dubai Chamber / UAE Ministry of Economy portals).
   - **Pre-Port Export Document & Bank Letter-of-Credit Audit:** Cross-checks the commercial invoice, packing list, shipping bill, Certificate of Origin dates, third-party invoicing rules, and bank letter of credit before cargo leaves Jebel Ali.
   - **Currency Drift Guard & 5-Year Audit Vault:** Tests how much Euro or Yuan cost spikes can rise before a product quietly loses 0% status, alerts 45 days before UAE supplier origin letters expire, and exports a tamper-proof 5-year customs audit pack.
2. **What decisions can it make autonomously?**
   Runs every treaty calculation deterministically, spots packing-list contradictions against claimed UAE parts, pinpoints the single missing origin country that flips a shipment, ranks local UAE replacement factories by net profit (`Tax Saved minus Estimated Local Switch Cost`), and seals digital integrity receipts.
3. **What actions does it execute across tools?**
   Runs both as a browser workspace and as an open developer platform: a live AI tool server (`POST /mcp`, exposing **10 tools** for ChatGPT, Claude, or Dubai Chamber AI Hub agents), a fast stateless web API (`/api/v1/check`, `/api/triage-hs`, `/api/drift-test`, `/api/audit-vault`), versioned public treaty rule-packs (`/api/v1/rulepacks`), and an offline command-line receipt verifier (`tools/verify_origin_receipt.py`).
4. **How does it handle exceptions or uncertainty?**
   Fail-closed on every compliance risk. Blank origin countries pause the check and ask one plain English and Arabic question instead of guessing. Packing-list markings that contradict a claimed "UAE" part block filing immediately. Simple repackaging or labeling is blocked even when local value exceeds 50%. Excluded or quota-controlled items stop before showing misleading savings.

---

### 5. Technical Architecture

1. **What models, frameworks, and tools power it?**
   Python 3.11, FastAPI, Pydantic v2, Ed25519 digital signatures, `openpyxl` Excel parsing, a deterministic trade-rule engine and exact supplier-swap optimizer, plus an optional OpenAI text parser strictly limited to reading messy notes (never allowed to perform legal or tariff math). Packaged as a stateless Docker container deployed live on Railway.
2. **How are memory, data, and orchestration structured?**
   Stateless per request by default so sensitive supplier prices and factory margins are never saved on third-party servers. Every check records a step-by-step trace, a cryptographic fingerprint of the cost sheet and treaty rules used, and a verifiable audit receipt.
3. **What external APIs or systems does it integrate with?**
   Plugs into existing Dubai operations cleanly: live Model Context Protocol (`POST /mcp`) for AI assistants, OpenAPI web API (`/api/v1/check`) for CargoWise, SAP, Odoo, NetSuite, Zoho Books, Tally, and Xero during custom forwarder builds, plus ready-to-file customs declaration codes for UAE Ministry of Economy / Dubai Chamber, Indian customs (ICEGATE), and Australian customs (ICS).
4. **How does the architecture scale reliably?**
   Because all legal math and supplier-swap solving run deterministically in under 2 milliseconds at $0 AI token cost, one modest server handles thousands of shipment checks per minute and deploys privately inside any freight forwarder's UAE cloud.

---

### 6. Trust, Safety & Human Oversight

1. **What are the main risks or failure modes?**
   Filing a 0% origin certificate based on an unverified local trader claim (causing retroactive customs penalties); claiming duty savings on an excluded product or simple repackaging; treating estimated local factory price differences as binding quotes; sending unapproved emails to suppliers; or editing an audit file after manager sign-off.
2. **Where are human-in-the-loop checkpoints?**
   Three mandatory human checkpoints: (1) confirming any missing origin country with supplier evidence before a verdict unlocks; (2) reviewing and manually sending all English and Arabic supplier quote drafts (always held unsent); and (3) reviewing and lodging the final Certificate of Origin through official UAE Ministry of Economy / Dubai Chamber portals.
3. **What guardrails ensure safety and compliance?**
   Hard legal blocks (minimal-processing blocks, 8-digit exclusion lists, import-quota holds, packing-list conflict scans, locked-IP protection so proprietary formulas are never suggested for swapping), plain labels noting supplier price deltas are estimates pending quote, and offline digital signatures that flag any 1-character post-approval edit.
4. **How are outputs audited, logged, and governed?**
   Every run logs exact timings, cost-sheet and treaty fingerprints, and a signed `.openorigin.json` receipt that any Dubai Chamber officer or customs auditor can verify completely offline with `tools/verify_origin_receipt.py`.

---

### 7. Data & Defensibility

1. **What data does the agent rely on?**
   Published UAE trade-agreement texts and origin rules across **all 20 active corridors**:
   - **4 Flagship Corridors with Full 8-Digit 2027 Tariff Tables:** India (May 2022), Australia (Oct 2025), Türkiye (Sep 2023), and Indonesia (Sep 2023), including exclusion lists, surcharges, gold-jewellery rules, and import-quota gates.
   - **16 Additional Active Corridors with Per-Treaty Origin Rules:** Malaysia (Oct 2025), Chile (Nov 2025), Vietnam (Feb 2026), South Korea (May 2026), New Zealand, Jordan, Serbia, Mauritius, Costa Rica, Georgia, Cambodia, Azerbaijan, Ukraine, Israel, the 5-country Eurasian bloc (Oct 2026), and DR Congo (Oct 2026), clearly labeled to confirm exact 8-digit tariff lines on the partner customs portal.
   - **6 Signed-Pending Guardrails:** Kenya, Philippines, Nigeria, Gabon, Sierra Leone, and Central African Republic (held from premature 0% claims until ratification).
   - Plus 20 operating UAE (*Make it in the Emirates* factories in Jebel Ali, Dubai Investments Park, Dubai Industrial City, and KEZAD) and partner suppliers.
2. **Is the data proprietary, licensed, or customer-supplied?**
   Treaty rules and tariff tables are public law structured into versioned, open JSON rule-packs. Shipment cost sheets and packing lists are provided by the user per check and never stored on our demo server. Supplier plant profiles come from verified public industrial registries.
3. **What creates long-term competitive defensibility?**
   Following the GitHub and Docker open-core playbook: (1) becoming the open standard trusted by Dubai Chambers and freight forwarders; (2) maintaining audited, annually updated tariff schedules across all 20 to 40 UAE trade agreements as phased rates change every January; (3) deep private CargoWise and accounting-system integrations inside major Dubai logistics firms; and (4) a growing directory of verified UAE factories built through Chamber workshops.
4. **How does the system improve over time?**
   New trade deals, updated annual customs notices, and newly verified UAE factories plug straight into versioned rule-packs backed by automated legal regression tests without rewriting the core engine.

---

### 8. Performance Metrics & Proof

1. **What metrics prove the agent works?**
   - **Blind Head-to-Head Test vs. Raw `gpt-6.3-astra`:** OriginBridge scored **10/10** in **7.0 ms** total across 10 multi-currency shipments (24 to 40 part lines each), versus **8/10** in **75.5 seconds** for raw `gpt-6.3-astra` (which missed 2027 phased tariff rates by 40% on Australia and 33% on India).
   - **6 / 6 Real Published Customs Rulings Passed (`/api/v1/rulings-validation`):** Audited against 6 real trade court rulings and customs notices from 2022 through 2026 across India and Australia (petrochemical Light Naphtha tariff rate, gold bullion quota and extra import cess, platinum-gold alloy loophole ban, roasted nut exclusion vs. sorting, pre-port product-code mismatch and copper wire quota, and Australian Customs October 2025 filing codes and Free Zone eligibility).
   - **65 / 65 Automated Legal & Agent Tests Passing (`~2.4s`):** Covers 6 real customs rulings, all 20 active UAE trade treaties (26 real legal gaps closed), universal messy real-world file intake (multi-tab Arabic/English Excel, PDF, Word, WhatsApp, JSON, photos), the durable Trade-Rescue Agent state machine, Meta WhatsApp Cloud API HMAC-SHA256 webhook, Step-6 autonomous bank-deadline conflict replanning, untrusted supplier PDF prompt-injection defense, outbound numeric grounding checks, 48-hour timeout nudges, bilingual QR PDF generation, and privacy-safe public QR seal verification.
   - **Complete Workflow Delivery:** `10/10` verified UAE factory matching, held bilingual quote drafts, and offline receipts versus `0/10` for plain AI chat.
2. **What accuracy, speed, or quality targets are achieved?**
   100% deterministic legal accuracy across covered rules; under 2 ms median check time on 40-line cost sheets; $0.000 AI token cost per check; 100% offline detection of any 1-character post-approval edit.
3. **How do you measure ROI or business impact?**
   Net tariff saved per shipment (`Standard Duty minus Trade-Deal Duty minus Confirmed Local Switch Cost`), hours saved per shipment review (days down to minutes), bank rejection fees and customs penalties avoided, and AED parts spend shifted from overseas vendors into UAE factories.
4. **What proof exists from testing or pilots?**
   The live public web app, live AI tool server, reproducible benchmark scorecard (`results/benchmark_results.json`), published-rulings audit (`/api/v1/rulings-validation`), and offline command-line receipt verifier are all live and testable now with zero login. Sample exporters are clearly marked as samples, and we are collecting direct Dubai freight forwarder and Australia-UAE customs broker reviews prior to 4 January 2027.

---

### 9. Business Model & Unit Economics

1. **How does the business generate revenue?**
   **Free Open Core for Dubai Businesses + Sponsored Workshops + Custom Forwarder Builds (the Docker Playbook):**
   We do not charge small Dubai exporters monthly fees. The core software, self-hosted container, and AI tool server stay **free open source (MIT, AED 0 forever)** so Dubai Chambers and local factories can adopt it with zero friction. Our Dubai-licensed company earns revenue from two commercial groups who gladly pay for real value:
   - **Stream 1: Sponsored Practical Exporter Workshops.** Dubai Chambers, Free Zones (Jebel Ali, Dubai Investments Park, Dubai Industrial City, KEZAD), and trade councils sponsor hands-on "Bring Your Real Shipment" workshops (15 to 25 Dubai businesses per room, free for attendees) at **AED 15,000 to 25,000 per workshop**.
   - **Stream 2: Custom Private Builds for Large Freight Forwarders, Customs Brokers, and AED 50M+ Exporters.** Large logistics firms will not have staff uploading files to a public website. They pay **AED 60,000 to 120,000** for a private UAE cloud setup wired straight into CargoWise, SAP, Odoo, NetSuite, or their customs desk and approved UAE supplier network.
   - **Stream 3: Monthly Treaty & System Maintenance Retainers.** **AED 10,000 to 15,000 per month** per enterprise partner so tariff tables across all 20 to 40 UAE trade deals, annual customs notices, and private software connectors stay current year-round.
2. **What is the pricing structure?**
   Small-business open core: **AED 0 forever**. Sponsored Chamber / Free Zone workshop: **AED 15,000 to 25,000**. Custom forwarder or enterprise build: **AED 60,000 to 120,000** (fixed scope). Monthly treaty and system maintenance: **AED 10,000 to 15,000 / month**.
3. **What are the unit economics and operating costs?**
   At just **7 large freight forwarders** on maintenance (under 1.5% of Dubai's freight forwarding market) plus **8 sponsored workshops a year**:
   - **Recurring revenue alone:** `7 x AED 12.5k/mo x 12` (**AED 1.05M/yr**) + `8 x AED 20k` (**AED 160k/yr**) = **AED 1.21M / year** (even with zero new builds).
   - **Including 7 custom builds (`7 x AED 85k` midpoint):** **AED 1.81M** ramp-year total.
   - **Lean annual operating costs:** **~AED 581k / year** (AED 18k cloud hosting, AED 55k Dubai Free Zone license and accounting, AED 88k quarterly Sydney-to-Dubai trips, AED 240k for 1 full-time UAE trade specialist hired at partner #3, AED 180k contract integration engineering).
   - **Net profit:** **~AED 629k / year** steady-state recurring (**52% net margin**) and **~AED 1.22M** during the build year (**68% net margin**).
4. **What makes the model financially sustainable and scalable?**
   **1-to-Many Multiplier:** Wiring OriginBridge into **one** Dubai freight forwarder serving ~150 exporters puts automated trade-deal checks across **1,050+ Dubai businesses** from just 7 paying logistics partners. Because 85% of every deployment reuses the shared open-source engine at near-$0 compute cost, scaling to 20 partners reaches **AED 3.0M / year** recurring revenue with a lean 3 to 4 person team and no venture burn.

---

### 10. Go-to-Market Strategy

1. **How will you acquire your first customers?**
   (1) **Dubai Chambers & Free Zone Workshops:** Gift the free open-source tool to Dubai Chambers and Free Zones and run practical workshops where exporters test live shipments. The bigger exporters and forwarders in those rooms become warm custom-build buyers. (2) **Direct Dubai Freight Forwarder Outreach:** Live demos to Dubai's 450+ freight association members and 650+ Jebel Ali logistics firms showing how OriginBridge stops bank document rejections and unlocks 0% tariffs for every shipper they clear. (3) **Australia-UAE Dual-Corridor Wedge:** Using our Sydney base to onboard shippers and brokers on both ends of the October 2025 Australia-UAE trade deal.
2. **What channels or partnerships matter most?**
   Dubai Chamber of Digital Economy, Dubai Chamber of Commerce (852,184 Certificates of Origin/year), the UAE National Association of Freight & Logistics (NAFL), Jebel Ali Free Zone, Dubai Investments Park, Dubai Industrial City, KEZAD, and *Make it in the Emirates* factory networks.
3. **What is the customer onboarding journey?**
   Small exporters test any real shipment in the open browser app in 60 seconds with zero sign-up. Large forwarders and exporters start with a 30-minute review of 3 live client shipments, move to a fixed-scope private cloud + CargoWise/ERP integration, and stay on the monthly treaty-maintenance retainer.
4. **How will adoption expand over time?**
   Starts across all 20 active UAE trade deals (expanding full 8-digit tariff schedules from 4 flagship corridors to 20+ as pending treaties enter force), and compounds as every UAE factory receiving structured local quote requests joins the verified local supplier directory.

---

### 11. Roadmap & Execution Plan

1. **What has been built and validated so far?**
   Full working web app & autonomous WhatsApp Trade-Rescue Agent live on Railway (`https://originbridge-web-production.up.railway.app`) and published as public MIT open source on GitHub (`https://github.com/CylentisAI/originbridge`), covering **all 20 officially in-force UAE trade agreements + 6 signed-pending guardrails**, universal real-world file intake, durable SQLite state-machine agent runtime with Meta WhatsApp Cloud API webhook, Step-6 autonomous supplier-deadline conflict replanning, bilingual English/Arabic Pre-Filing PDF + scannable QR verification (`/verify/{case_id}`), per-treaty verified legal rules, pre-port export document and bank letter-of-credit audit, currency drift simulator, 20 verified UAE and partner factories, live 10-tool AI plug-in server, `6/6` real customs rulings verified, `65/65` passing tests (26 legal gaps closed), and `10/10` blind benchmark accuracy versus `gpt-6.3-astra`.
2. **What are the next 6 to 12 month milestones?**
   - **Q1 2027 (Months 1 to 3):** Open Dubai Free Zone trade license; launch co-branded exporter clinics with Dubai Chambers around the public MIT repository (`github.com/CylentisAI/originbridge`); run the first 2 to 3 Free Zone workshops; close the first 2 custom freight forwarder builds.
   - **Q2 2027 (Months 4 to 6):** Hire 1 dedicated UAE trade-compliance specialist; expand full 8-digit tariff schedules from 4 to 12 active UAE trade deals; grow the verified *Make it in the Emirates* factory directory from 20 to 200+ plants; deliver forwarder builds #3 to #5.
   - **Q3 to Q4 2027 (Months 7 to 12):** Reach **7+ paying freight forwarders and large exporters** on maintenance (~AED 1.21M recurring run-rate reaching 1,000+ Dubai businesses), cover 20+ active UAE trade deals, and pilot offline digital receipt verification with Dubai Chamber Certificate of Origin teams.
3. **What key risks or dependencies exist?**
   Keeping 8-digit tariff schedules synced with annual foreign customs updates (solved by versioned open rule-packs plus a dedicated UAE trade specialist) and forwarder IT integration lead times (solved by stateless Docker and web API connectors that plug beside CargoWise or ERPs without altering legacy databases).
4. **What resources are needed to execute?**
   Dubai Chamber and Free Zone workshop introductions, Dubai trade license setup, 1 full-time UAE trade specialist (funded from partner #3 cash flow), and contract integration engineers during peak forwarder builds.

---

### 12. Team & Execution Fit

1. **Who is building this solution?**
   **Aaron Bost**, Founder & Principal AI Systems Engineer at Cylentis AI (Sydney, Australia; Finalist, 2026 Financial Review BOSS Most Innovative Companies; former engineering leader at GitHub and Docker).
2. **What domain or technical strengths do you bring?**
   Proven track record shipping audited, deterministic + AI business tools inside live industrial and mid-market companies (construction claims, multi-site finance reconciliation, regulated reporting) where hallucinations cost real money, paired with open-source platform experience from GitHub and Docker.
3. **Why is this team uniquely able to execute?**
   OriginBridge matches Aaron's exact playbook: free open-source infrastructure (GitHub/Docker DNA) paired with builder-led custom implementations inside real operating companies (Cylentis AI DNA), anchored on both ends of the brand-new Australia-UAE trade corridor.
4. **What gaps will you fill as you grow?**
   Fly quarterly between Sydney and Dubai for workshops and enterprise launches during Months 1 to 4, then hire a UAE-based trade specialist once partner #3 signs to co-sign annual treaty updates and manage local Dubai Chamber relationships.

---

## Part 2: Official AI Agent Card (All 13 Points)

| # | Official Agent Card Field | OriginBridge Entry |
|---|---|---|
| 1 | **Agent Name** | OriginBridge |
| 2 | **Agent Role** | Free Open-Source UAE Trade-Deal Origin & Local UAE Factory Sourcing Agent |
| 3 | **Primary Users** | Dubai manufacturing exporters (free forever), Dubai freight forwarders and customs brokers, and Dubai Chamber / Free Zone exporter teams |
| 4 | **Core Problem Solved** | Dubai exporters losing 11% to 22% tariff breaks, facing bank document rejections at port, or failing customs origin audits because checking trade-treaty rules and finding local UAE suppliers by hand is too slow and error-prone |
| 5 | **Key Tasks Performed** | Product-code trap check and 20-country 0% Market Radar; Excel/CSV and English/Arabic WhatsApp intake; exact origin-rule calculation across all 20 active UAE trade deals; cheapest UAE factory swap and held English/Arabic quote draft; pre-port invoice, packing list, shipping bill, and bank letter-of-credit audit; exchange-rate drift testing, supplier-letter expiry alerts, and tamper-proof 5-year audit pack |
| 6 | **Inputs Required** | Destination country, product customs code, export/factory price, UAE manufacturing process, product cost sheet in any real-world format (multi-tab Excel, CSV, PDF invoice, Word doc, WhatsApp chat/text, JSON, or paper invoice photo), and optional shipping or bank documents |
| 7 | **Outputs Produced** | Clear eligibility verdict (Qualifies / Falls Short / Hold / Blocked / Excluded), exact AED import-tax savings, ranked local UAE replacement factories, held English/Arabic supplier quote drafts, pre-port document discrepancy fixes, and a tamper-proof Dubai Chamber evidence pack |
| 8 | **Tools & Systems Used** | Python 3.11 / FastAPI deterministic trade-rule engine, exact supplier-swap optimizer, pre-port document auditor, currency drift simulator, live AI tool server (`POST /mcp`, 10 tools for ChatGPT/Claude), stateless web API, offline Ed25519 digital signature verifier, optional OpenAI parser for messy text |
| 9 | **Autonomy Level** | **Supervised Execution (Fail-Closed Human-in-the-Loop):** Autonomous legal math, conflict scanning, and local swap calculations; mandatory human click for missing origins, supplier quote emails (held unsent), and official UAE portal filing |
| 10 | **Human-in-the-Loop Points** | (1) Confirming blank part origins with supplier evidence; (2) Reviewing and manually sending English/Arabic quote requests to UAE factories; (3) Reviewing and submitting the final Certificate of Origin on official UAE Ministry of Economy / Dubai Chamber portals |
| 11 | **Key Risks & Guardrails** | Risks: unverified trader origin claims, simple repackaging, excluded tariff codes, unapproved supplier emails, post-approval file edits. Guardrails: fail-closed legal blocks, packing-list conflict scans, estimate disclosures on supplier prices, held-unsent quote drafts, and offline tamper detection |
| 12 | **Success Metrics** | `10/10` blind test vs. `8/10` raw `gpt-6.3-astra`; `7.0 ms` runtime (10,780x faster); `6/6` real customs rulings passed and `26` legal gaps fixed across all 20 treaties; `65/65` automated tests passing across autonomous WhatsApp conflict replanning, bilingual QR PDF sealing, all real-world file formats, and 10 live AI tools; up to AED 135,920 net duty saved per container; 100% offline tamper detection |
| 13 | **Business Value Delivered** | Free open-source infrastructure helping Dubai businesses export at 0% duty and buy more from UAE factories, funded sustainably by Chamber workshops and custom private deployments plus maintenance retainers for large freight forwarders |
