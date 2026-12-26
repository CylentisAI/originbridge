# OriginBridge — Free Open-Source UAE Trade-Deal & Local Sourcing Agent

OriginBridge is a free, MIT-licensed tool built for Dubai factories, exporters, and freight forwarders. Drop in whatever product cost sheet you actually have — messy multi-tab Excel workbooks (English or Arabic headers, mixed currencies, `Qty × Unit Price`, subtotal rows stripped), supplier PDFs, Word tables, WhatsApp chat exports, JSON, or paper invoice photos — and it checks all **20 active UAE free-trade agreements (CEPAs)** in under 15 milliseconds, finds local *Make it in the Emirates* factory swaps when a shipment falls short of 0% duty, audits shipping and bank documents before port, and seals a tamper-proof 5-year audit pack.

- **Live Demo (No Login Required):** `https://originbridge-web-production.up.railway.app/`
- **Public MIT Repository:** `https://github.com/CylentisAI/originbridge`
- **Pitch Deck & API Docs:** `/deck` · `/docs` · `/mcp` · `/api/v1/rulepacks`

## What It Does (Start to Finish)

1. **Autonomous WhatsApp Trade-Rescue Agent (`AI proposes · Trade Engine verifies · Runtime authorises`):** Durable SQLite finite state machine wired to both a production Meta WhatsApp Cloud API webhook (`POST /api/webhooks/whatsapp`, HMAC-SHA256 verified) and an interactive browser WhatsApp desk. When Supplier #1 replies with a real PDF quote whose delivery lead time misses the buyer's bank Letter of Credit deadline, the agent catches the clash autonomously, pivots to Backup UAE Factory #2, verifies the signed UAE Origin Letter, holds for human sign-off, and generates a **Bilingual English/Arabic Pre-Filing Evidence Pack PDF** with a privacy-safe scannable QR integrity seal (`/verify/{case_id}`).
2. **20-Country 0% Market Radar & Product Code Check:** Scans one product cost sheet across all **20 officially in-force UAE trade agreements** across 5 continents in under 15 ms, catches excluded look-alike customs codes early, and blocks 6 signed deals not yet in force (Kenya, Philippines, Nigeria, Gabon, Sierra Leone, Central African Republic) so exporters never make an invalid 0% claim.
3. **Exact Local UAE Factory Swap + Draft Quote Request:** When a shipment falls short of the local UAE content cutoff (for example, 31% vs. 35% into India), OriginBridge solves the lowest-cost supplier swap, matches real operating factories in Jebel Ali, Dubai Investments Park, Dubai Industrial City, and KEZAD, and drafts a bilingual English/Arabic quote and origin-letter request held unsent for human approval.
4. **Pre-Port Export Document & Bank Check:** Cross-checks the commercial invoice, packing list, shipping bill, Certificate of Origin dates, third-party invoicing rules, and bank letter of credit before cargo hits Jebel Ali, catching mismatched weights, product codes, shipping terms, and conflicting "Made in China" box markings.
5. **Currency Drift Guard & 5-Year Audit Pack:** Simulates Euro/Yuan/Yen cost spikes live to show exact headroom before a product silently loses 0% status, flags UAE supplier origin letters expiring within 45 days, and seals an offline-verifiable 5-year audit pack.
6. **Plugs Into Any AI or Shipping System:** Runs as a zero-login web app, a live 10-tool AI plug-in (`POST /mcp` for ChatGPT, Claude, Cursor, or Dubai Chamber AI Hub), a fast stateless web API (`/api/v1/check`, `/docs`), and a self-hosted Docker container for CargoWise, SAP, Odoo, Xero, or Zoho Books.

## UAE Trade Agreement Coverage (All 20 Active Deals + 6 Pending Guardrails)

- **4 Flagship Corridors with Full 8-Digit 2027 Tariff Tables:** UAE–India (May 2022), Australia–UAE (Oct 2025), UAE–Türkiye (Sep 2023), and UAE–Indonesia (Sep 2023), including 2027 phased rates, exclusion lists, extra customs surcharges, gold-jewellery margins (3.5% to 7%), and import-quota permits.
- **16 Additional Active Corridors with Per-Treaty Origin Rules:** Malaysia (Oct 2025), Chile (Nov 2025), Vietnam (Feb 2026), South Korea (May 2026), New Zealand (Aug 2025), Jordan (May 2025), Serbia (Jun 2025), Mauritius (Apr 2025), Costa Rica (Apr 2025), Georgia (Jun 2024), Cambodia (Jan 2024), Azerbaijan (Apr 2026), Ukraine (Jul 2026), Israel (Apr 2023), the 5-country Eurasian Economic Union bloc (Oct 2026, covering Armenia, Belarus, Kazakhstan, Kyrgyzstan, and Russia), and DR Congo (Oct 2026). Each enforces its treaty's verified valuation basis, small-parts allowance, certificate expiry window (including Israel's 6-month limit vs. 12 months elsewhere), self-certification eligibility, and Free Zone rules, while clearly noting exporters confirm exact 8-digit tariff sub-lines on the partner customs portal.
- **6 Signed Deals Blocked Until Ratification:** Kenya, Philippines, Nigeria, Gabon, Sierra Leone, and Central African Republic.

## Blind Head-to-Head Test vs. Raw `gpt-6.3-astra`

Across 10 complex multi-currency shipments (24 to 40 part lines each, with all hints removed):

| Metric | OriginBridge | Raw `gpt-6.3-astra` Prompt |
|---|---|---|
| **Exact Legal Accuracy** | **10 / 10** | 8 / 10 |
| **2027 Tariff Schedule Math** | **10 / 10** | 8 / 10 (off by 40% on Australia, 33% on India) |
| **Total Speed (10 Big Shipments)** | **7.0 ms** (10,780× faster) | 75.5 seconds |
| **Verified UAE Factory Match + Draft Quote** | **10 / 10** | 0 / 10 |
| **Offline Tamper-Proof Audit Receipt** | **10 / 10** | 0 / 10 |

Full scorecard: [`results/benchmark_results.json`](results/benchmark_results.json). Connecting ChatGPT, Claude, or Gemini to `POST /mcp` upgrades them to **10 / 10** immediately.

## Tested Against 6 Real Customs Rulings (2022–2026) & All 20 Treaties

Before open-source release, OriginBridge was tested against 6 real court and customs rulings across India and Australia plus every one of the 20 active UAE trade treaties, all messy real-world file formats, and the autonomous WhatsApp Trade-Rescue Agent loop. That audit caught and fixed **26 real legal gaps** (`65/65` automated tests passing):

| # | Real Ruling / Government Notice | Product | Verified Behavior |
|---|---|---|---|
| 1 | Haldia Petrochemicals (Indian Customs Tribunal, Jul 2026) | Light Naphtha (`2710.12.21`) | Qualifies at `0.0%` vs exact `2.75%` standard rate |
| 2 | Tikka Jewellers (Gujarat High Court) & May 2026 Customs Notice | Gold Bullion (`7108.12.00`) | Holds without quota permit; calculates exact `15%` vs `14%` quota rate |
| 3 | Indian Trade Regulator Notices (2025) | Platinum / Gold Alloys (`7110.11.10`) | Blocks gold-blended loophole alloys unless ≥99% pure platinum or licensed |
| 4 | Shahnaz Commodities (Mumbai Advance Ruling / Madras HC) | Roasted Areca Nuts (`2008.19.20`) | Separates real roasting from simple sorting; flags India exclusion & price floor |
| 5 | Rebanta International & Veekay Diamants (2026) + Copper Quota | Apparel / Copper Wire (`7408.11.90`) | Catches mismatched product codes pre-port, seals 5-year audit pack, gates copper quota |
| 6 | Australian Customs Notices (Oct 2025) | Aluminium Frames (`7610.10.00`) | Emits exact Australian filing codes (`PE` vs `PSR`) and confirms UAE Free Zones qualify |

Live JSON report: [`results/published_rulings_validation.json`](results/published_rulings_validation.json) and `GET /api/v1/rulings-validation`.

## Run Locally or via Docker

No API keys are required for the deterministic trade engine, file intake, or WhatsApp simulator. Copy `.env.example` to `.env` only if you want optional Vision OCR for paper invoice photos or live Meta WhatsApp Cloud API webhook delivery.

```powershell
# Local Python 3.11+
git clone https://github.com/CylentisAI/originbridge.git
cd originbridge
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn cepa.web_app:app --host 127.0.0.1 --port 8890

# Self-Hosted Docker Container
docker build -t originbridge-uae-cepa .
docker run -p 8080:8080 originbridge-uae-cepa
```

## Run Tests & Offline Signature Checker

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools\verify_origin_receipt.py dossier.txt receipt.openorigin.json public-key.txt
```

## Transparency Disclosures

- Sample shipments in the app use real published UAE treaty rules and real operating UAE, Indian, and Australian factories, clearly marked as `(Sample SME)`. Indicative local supplier price differences are estimates until confirmed by quote.
- Draft supplier emails and evidence packs remain **held unsent** for human approval. Final Certificates of Origin are filed through official UAE Ministry of Economy / Dubai Chamber portals.
