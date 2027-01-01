# Finding a supplier for an actual component

A shipment can have a supplier problem before anyone asks for a quote. For every eligible cost-sheet line the agent reads the component description, HS code when present, destination and existing supplier. It looks for alternative products and keeps the evidence in the exporter's private workspace. It can also start from a specification before a shipment exists.

Try the [WhatsApp agent](https://originbridge-web-production.up.railway.app/), the [supplier desk](https://originbridge-web-production.up.railway.app/suppliers) or the [Arabic desk](https://originbridge-web-production.up.railway.app/suppliers?lang=ar). The browser demo uses packaged public evidence with external messaging disabled.

## See it work

| Goal | English | العربية |
| --- | --- | --- |
| Open a simulated shipment | Demo serum | تجربة السيروم |
| Check the packaging line | Find suppliers for BOM-04 | ابحث عن موردين BOM-04 |
| Review the evidence behind the current first result | Vet 1 | افحص ١ |
| Isolate the pump | Part 2 | الجزء ٢ |
| Restrict the source area | Only in Dubai | فقط في دبي |
| Widen the location again | All countries | كل الدول |
| Limit to published makers | Manufacturers only | المصانع فقط |
| Get a non-binding enquiry | Draft 1 | مسودة ١ |
| Check a copied reply privately | Check reply 1: Total AED 72000. Delivery in 60 days. | افحص الرد ١: الإجمالي ٧٢٠٠٠ درهم. التسليم خلال ٦٠ يوماً. |
| Keep a candidate for that line | Save lead 1 | احفظ المرشح ١ |
| Exclude it from that line | Hide lead 1 | أخف المرشح ١ |
| See the latest automatic check | Supplier updates | تحديثات الموردين |

Positions refer to the latest results in the current conversation. Review the first result again after narrowing the part or area. A changed search, shipment, decision or edition can invalidate a previous number. The desk shows a product breakdown, source page, date, published reference, scope, evidence digest and reasons for any hold. The exporter can restore a hidden lead there.

For the sample serum, the agent separates a 50 ml airless PET bottle, a lotion pump and an outer closure. On the 30 December edition there are 41 possible firms. The three separate searches find 31, 11 and 11. A company can appear against several parts. No listing states every detail across the line. [Reachem's assembled bottle](https://reachem.cl/producto/frasco-airless-transparente-diferentes-tamanos/) has a pump and cap. The listing leaves the lotion use, outer closure and separate supply unconfirmed. The agent requests evidence of the fit and never treats the assembly as an offer to sell three independent components.

## What the agent checks

- **Which inputs can change.** Locked lines, indirect materials and transport packaging are skipped. The incumbent, attempted and excluded suppliers are checked against their known directory identities. The original 20 firms, including 13 UAE entries, remain intact in [the original catalogue](../cepa/suppliers.py). An overlapping firm can also appear in the new index. The counts cannot be added.
- **Which item the evidence covers.** Names, sectors and broad HS families alone do not qualify a product. The agent compares the part, material, grade, size, thread, use, accessory relationships and exclusions. A complete listing states the requested details. A partial listing leaves details unresolved. A subset supports only some parts. Distinct independent publishers may corroborate the same terms. Conflicting, expired, future or inactive evidence is held. If the location, exclusions or fit are ambiguous, the agent asks for clarification. A missing result means evidence is missing.
- **Who claims to supply it.** The agent separates manufacturers, distributors, exporters and unknown roles. It distinguishes business listings, active registrations when explicitly published and exact legal-name and country matches in [GLEIF](https://www.gleif.org/en/lei-data/gleif-api/). The packaged edition has seven exact LEI records. A company identity source cannot fill in missing product features.
- **What still needs a person.** The local [UN consolidated list](https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list) check compares normalised organisation names and aliases. Possible name matches are held. The check covers 275 entities in this edition, with a seven-day age limit. A human still checks the [UAE list](https://www.uaeiec.gov.ae/en-us/un-page?p=2), owners, individuals, trade restrictions, registration, factory and documents. A name screen cannot clear a transaction. A seller's address cannot establish manufacturing origin, cumulation, tariff eligibility or proof of origin.
- **Whether the enquiry makes commercial sense.** A draft includes technical terms safe to share, published product references where supported and a request for price, quantity, tooling, freight, timing, capacity, samples, expiry and origin documents. Missing private details are marked for confirmation. A copied reply can flag a refusal, withdrawal, opt-out, partial lot, late delivery, high minimum, missing charges, expired quote or budget problem. Exact price comparisons need a comparable lot and current terms. A pasted message never records a quote, grants permission, opts a user out or changes the shipment.
- **What has changed.** The notebook is separate from the signed record. A new case or replan triggers a check. The local monitor rechecks when public evidence or the Dubai business date changes. Desk sessions use the existing three-minute observation window. A transient WhatsApp case is checked on the normal monitoring loop without enrolling it in a desk session. Near-expiry declarations are reconsidered in the renewal window. The latest change appears in the owning workspace. The monitor compares the full set of eligible matches for each line, including changes beyond the first page. A replacement can leave the lead count unchanged. Where a new or revised lead is available, the update identifies it. “Supplier updates” brings that lead to the top of the reply so “Vet 1” inspects it. “Review current evidence” opens the matching desk entry. A changed bill, exclusion or decision starts a new comparison. Paused and sealed cases stay protected.

No public lead can automatically become a priced alternative, a negotiation participant, a verified supplier, a contact route or a purchase. The [negotiation rules](negotiation.md), [supplier evidence](supplier-evidence.md), [reviewer access](review.md), [shared demand permissions](industry.md) and [commercial decisions](commerce.md) still apply. The original supplier and signing paths remain available.

## Published evidence as checked on 30 December 2026

The package groups 4,501 organisation names and aliases. Of those, 1,477 have at least one current product record and 678 have a current manufacturer designation. Counts measure coverage of the reviewed publications only. The five EAEU partner countries share a single corridor, so 24 foreign countries plus the UAE cover 20 export corridors. Sources range from company catalogues to dated government and trade directories. They have uneven detail and freshness.

The last column gives a real product used in a blind replay. One organisation per country was withheld from an isolated index along with its aliases. Parsing the captured source material again recovered all 25. This tests whether the agent can find newly indexed businesses. It does not establish completeness of the local market.

| Supplier country | Corridor | Current product evidence | Listed makers | Replay query |
| --- | --- | ---: | ---: | --- |
| United Arab Emirates | Domestic | 456 | 224 | aluminium aerosol monobloc cans |
| India | UAE-IN | 69 | 13 | solar panel |
| Australia | UAE-AU | 153 | 132 | iron ore |
| Türkiye | UAE-TR | 46 | 6 | cable tray |
| Indonesia | UAE-ID | 14 | 5 | solar water heater |
| South Korea | UAE-KR | 47 | 1 | HBM high bandwidth memory |
| Malaysia | UAE-MY | 18 | 12 | sandwich panel |
| Vietnam | UAE-VN | 13 | 8 | ball bearing |
| Chile | UAE-CL | 77 | 21 | glass containers |
| New Zealand | UAE-NZ | 15 | 6 | aluminium extrusions |
| Jordan | UAE-JO | 20 | 3 | olive oil |
| Serbia | UAE-RS | 29 | 14 | pasta |
| Mauritius | UAE-MU | 59 | 43 | sugar sticks |
| Costa Rica | UAE-CR | 106 | 1 | folding carton |
| Georgia | UAE-GE | 48 | 47 | cookies |
| Cambodia | UAE-KH | 26 | 9 | nonwoven fabric |
| Azerbaijan | UAE-AZ | 20 | 11 | cotton |
| Ukraine | UAE-UA | 85 | 8 | office furniture |
| Israel | UAE-IL | 9 | 6 | plastic pipe |
| Armenia | UAE-EAEU | 15 | 15 | hosiery |
| Belarus | UAE-EAEU | 21 | 17 | cable fittings |
| Kazakhstan | UAE-EAEU | 27 | 27 | power cables |
| Kyrgyzstan | UAE-EAEU | 71 | 40 | tomato paste |
| Russia | UAE-EAEU | 20 | 5 | animal casings |
| DR Congo | UAE-CD | 13 | 4 | specialty coffee |

Emirate filters require an explicit location on the source record. Some UAE profiles have only a national location.

| Emirate | Filter | Current product evidence | Listed makers |
| --- | --- | ---: | ---: |
| Abu Dhabi | AE-AZ | 59 | 23 |
| Ajman | AE-AJ | 15 | 9 |
| Dubai | AE-DU | 146 | 71 |
| Fujairah | AE-FU | 45 | 45 |
| Ras Al Khaimah | AE-RK | 23 | 16 |
| Sharjah | AE-SH | 33 | 22 |
| Umm Al Quwain | AE-UQ | 12 | 7 |

The source register has 398 entries. Its 389 refreshable feeds returned 375 verified captures and 14 failures on the most recent check. The other nine entries are seven legal identity references and two historical UAE publications. The UN file is kept separately. Failed sources retain the last dated evidence with a warning. A fresh download cannot make an old publication current. The product age limit is 180 days from the earliest applicable date, and explicit expiry can be earlier.

For source-level detail see the [UAE](discovery-gulf.md), [Fujairah and Umm Al Quwain](discovery-emirates.md), [eastern markets](discovery-east.md), [western markets](discovery-west.md), [model variants](discovery-precision.md), [packaging](discovery-packaging.md) and [fittings](discovery-fittings.md) notes.

## Running and maintaining the evidence

The packaged sources work offline. The application reads its checksummed edition on demand. A replacement edition is loaded as a whole or rejected. A bad overlay triggers a visible warning and leaves the packaged sources available. A failed feed never acquires a new observation date. Dated documents retain their publication dates even when they are downloaded again.

A separate public-only worker can collect new listings from the approved sites. It should run in a process with no case database access, session data, service keys or messaging credentials, using a dedicated absolute cache directory outside the checkout. The operator chooses whether to enable public HTTPS access. The following example assumes a public-data directory already selected by the operator.

```powershell
python -m tools.discovery.collect --cache $publicFolder --public
python -m tools.discovery.collect --cache $publicFolder --public --serve
```

The first command performs one pass over due sources. The second keeps the worker running. Directory checks are normally daily and product profiles weekly. Review restrictions, rate limits and back-off still apply. The default budget is 24 public organisation checks per day. Use `--identity-budget 0` to disable those. A controlled subset can be tested with `--source` in one-pass mode. The worker reads fixed publisher URLs and public names for identity lookups. The case never supplies a URL, company search phrase or part number to an external site.

The web service can read the same absolute directory through `ORIGINBRIDGE_SUPPLIER_CACHE`. Read-only access suffices. An optional `ORIGINBRIDGE_SUPPLIER_WAKE=1` requires permission to create a single fixed `refresh.request` file containing only the word `refresh` followed by a newline. This asks a running worker to check due data. No search terms are written. The private preview uses an offline mirror and has no wake file or public worker enabled. Public feed maintenance is separate from agent-side matching and monitoring.

Source additions go through [the provider allowlist](../tools/discovery/providers.py), strict product and country validation, isolated parsers, review of captured facts and a new manifest. The collector passes catalogue response bodies to isolated readers. The case service reads validated facts. Use `python tools/pin_supplier_sources.py` on a reviewed local edition, then `python tools/pin_supplier_sources.py --receipt $publicFolder` after a complete recheck against that edition. Keep the raw captures and the public cache outside the release. Pinning a manifest never grants contact or origin authority.

### Service contracts

- `GET /api/suppliers` preserves the original directory, exercise suppliers and prior research fields. The additive `research` register gives coverage, observation dates, source warnings and list status.
- `POST /api/cases/ops/research` is private to the exporter's session. Provide either a component specification or the case ID, current revision and a replaceable line. Search terms stay out of URLs. Focus, maker and source-country filters are optional. A request for evidence may include the selected lead and the current search identifier. A pasted reply is a private pre-check.
- The existing action endpoint accepts scoped supplier notes. A revision, source edition and evidence fingerprint protect the selection. The notebook cannot alter the signed shipment or grant outreach. Deleting a case deletes its notebook.
- The original MCP tool `find_uae_suppliers` still accepts its HS-only form. A `component` argument activates product-level discovery. Optional `location`, `corridor`, `hs_code`, `manufacturer_only`, `focus`, `limit`, `offset` and `lead` narrow or page the same result. `focus` starts at zero. The existing 11 tools and separate signing authorisation remain in place.

### Local proof

Run `python -m pytest -q` from the application checkout with the pinned dependencies. The discovery tests exercise public-data parsing, age limits, maker and identity claims, bilingual requests and exclusions, changing feeds, private session isolation, copied replies, compatibility with the original 20, subcomponent fit, revised terms and the MCP contract. Both `tests/browser/discovery.cjs` and `tests/browser/supplier-chat.cjs` use the existing local browser test harness with `APP` set to a disposable loopback instance. They block remote page requests. `tests/release_rehearsal.py` also exercises the packaged application without the private cache and checks database migration and recovery.
