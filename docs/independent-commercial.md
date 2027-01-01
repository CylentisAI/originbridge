# Independent commercial checks

On 29 December 2026, all 23 tests passed locally in 29.30 seconds. This includes 2,700 independently enumerated assignments over 12 investment scenarios and the refusal and authority checks below.

Run `python -m pytest -q tests/test_independent_commercial.py` from the checkout with the QA dependencies installed. These are local HTTP exercises against the FastAPI application. Each test gets a disposable database. The two supplier phones use separate short-lived grants for fictional recipients. No provider, paid model, customer account, purchase or public link is required.

The test file imports the application boundary. Its reference arithmetic uses integer fils for commercial comparisons and an independent exhaustive search with one cash flow per month for investment. The fixture prices, volumes and supplier terms are deliberately hypothetical. Results check consistency and guardrails for these inputs. They supply no evidence of actual demand, production capability, customs acceptance or realised savings.

## Supplier exercise

Open the serum exercise. Allow AED 15,000 above the incumbent AED 118,000 and limit the local exercise to suppliers A and B. The 12-day clock starts when the shipment is opened.

| Intervention | Required result |
| --- | --- |
| A quotes AED 131,000 in 12 days. B quotes AED 122,000 in five days. Each submits a simulated signed PDF. | B leads with AED 4,000 extra and seven days spare. Both English and Arabic supplier questions use the live negotiation. The indicative AED 7,080 estimate cannot substitute for a named supplier. |
| Select B for inspection | The case awaits evidence. The additional expense reduces the exporter’s margin by AED 4,000 at unchanged price. The combined conditional improvement is AED 139,000. Buyer approval stays blocked until inspection. |
| B withdraws after selection | Selection clears. A can be reviewed. The prior selection request fails. No pack or order results from the substitution. |
| Add conflicting signed notes, one per fresh exercise | A demand for 30% upfront, a half-volume offer, Chinese resale, excluded freight, provisional price, four-week delivery or a 40 mL item prompts a hold and clarification. |
| Set two rounds and no reminder. End with revised totals of AED 133,050 and AED 133,075. | Both options exceed the extra-cost limit. No third round or preferred supplier. The exporter sees exhaustion. |
| Limit recipients while the draft is awaiting approval | Replaying the old approval cannot contact any of the three suppliers. |
| Withdraw authority during negotiation in English or Arabic | Further contact stops, the local phone loses access, and no new request appears after advancing five hours past the four-hour reminder. |

Initial tests reproduced unsupported positive decisions for the deposit, partial-volume and resale exceptions. They also reproduced a conflict between the active quotes and chat estimates and a stale approval after consent changed. These are retained as regressions. The submitted declaration is evidence to inspect. A simulated signature does not establish provenance.

## Margin, valuation and pricing

The base exercise compares a 20% benchmark with a conditional 0% concession. Its assumed surcharge is 10% of basic duty. At AED 650,000 the potential buyer saving is AED 143,000. Retaining AED 50,000 for the buyer leaves a theoretical AED 93,000 increase before the AED 650,000 credit ceiling. The tests also ask about foreign currencies, ranges, competing amounts, absent tax recovery and unsupported valuation. They require clarification or a hold where the calculation lacks a basis.

The non-default FOB check uses a USD 35,000 supplier quote at 3.6725 AED per USD, including AED 2,400 nonrecurring supplier cost. Independent setup and tooling add AED 2,150 once. The invoice moves from AED 650,000 to AED 674,000. The two freight and insurance totals are AED 6,400 and AED 7,875. Financing uses 9% on 15 and 75 days with a 365-day denominator. The tax example uses 18% with a 75% recoverable share. These are test inputs.

| Measure | Independent calculation in AED |
| --- | ---: |
| Delivered supplier total | 128,537.50 |
| Prior duty including assumed surcharge | 144,408.00 |
| New customs value | 681,875.00 |
| Recoverable tax on new value, rounded to the nearest fil | 92,053.13 |
| Exporter change on the first shipment | −372.77 |
| Buyer improvement after recovery | 123,459.99 |
| Combined improvement on the first shipment | 123,087.22 |
| Exporter change over seven shipments | 24,690.61 |
| Lowest break-even invoice on the first shipment | 674,379.80 |
| Highest invoice leaving the buyer at least AED 50,000 | 744,296.64 |

The test prices one fil outside both boundaries independently. The credit ceiling still prevents a profitable first shipment at the indicated terms. In the separate DDP exercise, duty is the exporter’s expense. At a fully recoverable 18% tax and AED 935,740 gross price, a discount of AED 50,000 leaves AED 85,920 of conditional exporter benefit. The buyer receives exactly the discount.

The post-swap bill includes AED 515,080 in materials. At that ex-works value the equality check passes. One fil below it, the system holds the valuation and removes the modelled relief. A cut of AED 240,000 previously produced a misleading 81.86% build-up figure on AED 380,000 ex-works. This remains a separate regression.

## Manufacturing decision

The independent reference evaluates five bottle choices and three carton choices for each of two products including retaining the existing source. That yields 225 assignments per scenario, with unchanged sourcing as a zero-NPV reference. A carton-only switch cannot unlock origin in these two fixtures. SF50 uses 12,000 units per shipment and DF50 uses 18,000. Their baseline frequencies of 12 and eight generate 288,000 units per year for each shared input.

The reference charges capital once per selected asset. Fixed expenses start after each asset’s lead time. Each affected product earns a benefit only after its last required input is available. Month-end cash is discounted by `(1 + annual rate) ^ (month / 12)`. The test compares feasible counts, the top five reported NPVs where available, selected asset loads, annual flows, undiscounted closing cash and whole-month payback.

| Case | Feasible changes | Capital AED | Annual exporter change AED | NPV AED | Payback months |
| --- | ---: | ---: | ---: | ---: | ---: |
| Five years, 10%, AED 4 million | 144 | 1,620,000 | 2,394,800 | 6,697,615.35 | 15 |
| AED 600,000 | 49 | 545,000 | 1,765,000 | 5,869,599.55 | 8 |
| Arabic request for AED 400,000 | 36 | 370,000 | 1,314,200 | 4,509,050.74 | 7 |
| Payback strictly under one year | 76 | 780,000 | 2,009,600 | 6,522,776.95 | 9 |
| No buyer price increase | 135 | 1,620,000 | 1,365,200 | 3,119,544.35 | 21 |
| No price increase, three years, zero discount rate | 93 | 780,000 | 980,000 | 1,831,666.67 | 14 |
| Revised lead time, capacity, hours, volumes, costs and discount rate | 34 | 370,000 | 882,125 | 2,108,778.84 | 9 |
| Risk at most 2, annual fixed costs at most AED 44,000 and a higher DF50 buyer floor | 4 | 90,000 | 577,600 | 2,102,813.10 | 4 |

Three more cases have no feasible change. These are zero capital, unavailable declaration renewals and a ban on new terms with a positive uplift still in the inputs. In the final case every asset costs AED 3.5 million and the horizon is one year. All 11 feasible changes have negative NPV. Even the best loses AED 2,417,543.02 in present value. Keeping the existing source is preferable.

The chat checks address initial results that ignored a verbal payback limit, a condition against raising prices or the absence of a budget. A request for low risk without a stated ceiling requires clarification. The fixed-price case retains the same physical plant while lowering NPV. Capital alone would have missed that distinction.

## Evidence and boundaries

The following Indian pages were checked directly in the separate government-document archive. SHA-256 identifies the reviewed local PDF. These checks confirm the selected example and the calculation definitions. They do not establish current applied MFN duties, applicability of the exercise surcharge, tax credits or a valid certificate for a real shipment.

| Source and locator | Finding | SHA-256 |
| --- | --- | --- |
| [India tariff offer, Annex 2A, p. 72, item 3950](https://www.commerce.gov.in/files/2025-04/Chapter-2-Annex-2A-Copy-of-India-UAE-CEPA-Final-Offer-to-UAE-Schedule-of-Tariff-Concessions-As-shared-on-20.12.21-1045AM.pdf#page=72) | HS 33049990 with reference rate 20 and immediate concession | `0149d5a38096ef731cd6f28c29afec8de11ac975b589299036816215718904ac` |
| [Indian Gazette, notification 09/2026, Table I, p. 515, item 3615](https://egazette.gov.in/WriteReadData/2026/271472.pdf#page=515) | HS 33049990, all goods, zero | `05a561d08b6943656ef0386f51128e886e06fc271c5cce5ded27a038476b1ede` |
| [Annex 3B, Rule 1 and chapter 33, pp. 1 and 4](https://www.commerce.gov.in/files/2025-04/Chapter-3-Annex-3B.pdf#page=4) | Subheading change and 40% FOB or 35% ex-works value addition | `604edc3595c239e1ab237d4b3ae148bdd0ba17f87494f16c75333c5f2ef5de89` |
| [India–UAE Chapter 3, Articles 3.1 and 3.2, pp. 1, 3 and 4](https://www.commerce.gov.in/files/2025-04/Chapter-3.pdf) | Factory-gate material basis and both value calculations | `a6a07fa60f863b89e5388efd7543a3a0052f67b8b40b9b906c8a2137e33bd17a` |

The separate [Australian DFAT origin chapter](https://www.dfat.gov.au/trade/agreements/in-force/australia-uae-comprehensive-economic-partnership-agreement-cepa/australia-uae-cepa-official-text/chapter-3-rules-origin) was checked for the valuation issue. Article 3.4(2) includes material values in ex-works price and deducts domestic taxes repayable on export. Articles 3.8, 3.10, 3.12 and 3.15–3.17 distinguish indirect materials, retail and shipping packaging, intermediates and adjustments. The numerical fixtures above use the Indian corridor. Australian eligibility requires its own rule and evidence.

These exercises check locally generated supplier PDFs and in-process conversations. Live sender registrations, provider deliveries, independent signature identity checks, historical performance of a real manufacturer and realised returns are outside this test.
