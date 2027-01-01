# UAE shipment checks for six destinations

The date for these fictional production examples is **29 December 2026**. The comparison is basic duty on the same customs value. A difference is available only if the importer can use the preference and the shipment satisfies the production, transport, proof and entry conditions. The commercial agreement decides who benefits. No supplier was contacted or authority filing made for these checks.

| Destination and national register | UAE production exercise and input HS6 | Ordinary → conditional duty | 15 January 2027 conditional column for planning | Control that must hold |
| --- | --- | --- | --- | --- |
| [Indonesia](indonesia-shipment.md) | 33049990 skin cream, verified originating glycerol 290545 | 15% → 6.4% | 4.3% | 76101010 excluded. Imported non-originating glycerol also stops the positive cream screen |
| [Malaysia](malaysia.md) | 8481807100 plastic ball valve, 2 cm bore, resin 390210 | 25% → 16.7% | 12.5% | 8409991300 scope or unit conflict |
| [Republic of Korea](korea.md) | 3304991000 skin cream, glycerol 290545 | 6.5% → 5.2% | 3.9% | 8481802000 historical line split |
| [New Zealand](new-zealand.md) | 3304990019D non-aerosol skin cream, glycerol 290545 | 5% → 0% | 0% | 9605000000 travel set lacks a unique product rule |
| [Vietnam](vietnam-shipment.md) | 76101010 aluminium door frame, alloy profiles 760421 | 15% → 13.1% | 11.3% | 04072100 excluded. Separate quota evidence needed |
| [Mauritius](mauritius.md) | 46021900 handwoven palm basket, plaiting materials 140190 | 15% → 7.5% | 7.5% | 76101000 tariff quota allocation unknown |

An expected entry date after the last ordinary-duty observation uses a forecast where the instrument and classification permit. Recheck the actual import date, customs valuation, ordinary reliefs, end use, trade measures and any intervening amendments. A negative rate gap never becomes a positive saving. Neither local manufacture alone nor a supplier's address establishes originating status.

## Reading the materials

`cepa/partner_east.py` records chapter-level conditions, PDF page references and SHA-256 values. `cepa/partner_screen.py` and `cepa/partner_materials.py` combine them with the exact national reader and the bill of materials. The linked registers above contain the underlying national schedules, dates and source checks. Page references below are PDF pages counted from one.

* For a production route using exclusively originating materials, verify every relevant input under this particular agreement. Bilateral cumulation covers qualifying originating inputs from the destination. Require sufficient working in the UAE and confirm the actual site, operations, sources and lot. Evidence from an unrelated trade agreement cannot be copied into the new analysis.
* Classify materials and the finished product in the applicable nomenclature. Change of chapter, heading and subheading compare two, four and six digits respectively. A tolerance applies to the inputs that fail that change. Their value stays in non-originating value when a content test applies. Confirm any additional process, exception, alternative or same-heading ceiling.
* The manufacturer's ex-works price includes material costs and excludes refundable internal taxes. Use the applicable supplier or customs values under the cited article. Free-on-board, ex-works and import customs values answer different questions. Shipping containers are disregarded for origin. Retail packing classified with the goods is generally disregarded for tariff shift and counted in value content. Verify the specified HS rule and any exclusive-production exception. Indirect inputs must be genuine production aids, with no incorporation into the good.
* Proof remains a separate importer check. The screen never issues a certificate, approves an exporter or presumes a waiver. Verify the accepted form, issuer, English text, invoice treatment, issue date, validity, route and importer procedures. Retain customs-control and handling records for any transit.

| Primary source | Where to verify the production and input treatment | Important limit and proof |
| --- | --- | --- |
| [Indonesia chapter 3](https://www.trade.gov.ae/documents/d/guest/uae_indonesia_cepa_eng#page=30) and [PMK 88/2023](https://jdih.kemenkeu.go.id/api/download/2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf#page=8) | Articles 3.2–3.7, 3.12–3.13, pp. 30–37. Accumulation p. 35, indirect inputs p. 33, packing p. 37 | PMK Article 4(1)(c) supports the exclusive route. Article 4(3) requires the product rule for other inputs. The missing applicable annex keeps the private general arithmetic advisory. Check Form IUAE under Articles 5–7, pp. 9 onward and p. 30 |
| [Malaysia Customs Order P.U. (A) 238/2025](https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perjanjian/PUA238_2025_perintah_duti_kastam_barang_di_bawah_perjanjian_perkongsian_ekonomi_komprehensifmalaysia_emiriah_arab_bersatu.pdf#page=7) | First Schedule Articles 2–9 and Annex A. Accumulation p. 9, disregard indirect inputs p. 10, retail and transport pp. 11–12 | 20% ex-works tolerance. Check transit Article 17 and proof Articles 20–23, pp. 13–14 onward |
| [Republic of Korea chapter 3](https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/eng/3.%20RULES%20OF%20ORIGIN_Eng.pdf#page=2) | Articles 3.2–3.9 and Annex 3-A. Accumulation p. 5, indirect inputs p. 8, retail and transport pp. 9–10 | 15% ex works. Chapters 50–63 use 10% weight or 10% ex works separately. Check Articles 3.17, 3.19–3.22, pp. 12–16 |
| [New Zealand chapter 3](https://www.mfat.govt.nz/assets/Trade-agreements/UAE-CEPA/Chapter-3-Rules-of-Origin.pdf#page=2) | Articles 3.2–3.9 and Annex 3A. Accumulation p. 5, indirect inputs p. 7, retail and transport pp. 8–9 | 15% on the relevant basis. The ex-works threshold is five percentage points below the printed FOB threshold. Check Articles 3.17 and 3.20–3.23, pp. 11–12 onward |
| [Vietnam chapter 3](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/3.%20QTXX%20-%20clean.pdf#page=2) and [49/VBHN-BCT](https://congbaocdn.chinhphu.vn/180507251028987904/2026/6/19/469723-1781856369_v1_1781864241_signed.pdf#page=11) | Articles 3.2–3.9 and Annex 3-A. Accumulation p. 4, indirect inputs p. 6, packing p. 7. The special rule for parts tests same-heading parts separately | 20% ex works. Check transit Article 3.17 and domestic Articles 22–24, including Form UAE-VN and any qualifying low-value exception. The [Vietnam register](vietnam-shipment.md) records the 1 February 2027 change |
| [Mauritius signed agreement](https://www.mauritiustrade.mu/ressources/pdf/UAE-MRU-CEPA-Signed.pdf#page=22) | Articles 3.2–3.9, Annex 3A and Appendix I. Accumulation p. 24, indirect inputs p. 27, both packing rules p. 28 | 15% ex works. Rule 5(b) retail packing has an exclusive-production exception. Check the separate chemical same-heading ceiling and all process conditions. Transit Article 3.14 and proof Articles 3.18–3.21, pp. 29–32 onward |

## Coverage and replay

This is a row count before checking any exporter's facts. For 29 December 2026 the national reader returned the following scopes. The positive column counts the subset with the ordinary rate above the conditional rate. It does not count qualifying shipments, and does not price an origin-only row.

| Country | Printed lines | Origin check with dated rates | Positive difference | Origin check only | Held |
| --- | ---: | ---: | ---: | ---: | ---: |
| Indonesia | 11,414 | 9,085 | 7,617 | 0 | 2,329 |
| Malaysia | 11,432 | 10,558 | 3,813 | 0 | 874 |
| Republic of Korea | 11,293 | 8,554 | 6,474 | 0 | 2,739 |
| New Zealand | 16,853 | 6,353 | 6,352 | 9,807 | 693 |
| Vietnam | 11,414 | 8,953 | 5,586 | 1,116 | 1,345 |
| Mauritius | 6,874 | 198 | 198 | 4,561 | 2,115 |

Indonesia has another 63 locator-only entries outside the printed totals. Every enabled shipment line there is restricted to the exclusively originating route.

Mauritius includes origin-only lines whose ordinary duty is already free. These cannot support a positive financial claim. Of 971 lines that require production checks, 969 sit within the 2,115 public holds with a separate route for a reviewed shipment record. Under [Appendix I, Rule 7](https://www.mauritiustrade.mu/ressources/pdf/UAE-MRU-CEPA-Signed.pdf#page=64), check whether separation caused the classification change. If so, the exception requires evidence of a qualifying reaction in one or both parties. Satisfying that safeguard still leaves the material and evidence checks.

For reproduction iterate the published rows in `national_data._rows(iso)`, skip rows ending in `"locator"`, call `national.reading("UAE-" + iso, row[0], date(2026, 12, 29))`, and count `shipment_scope`. Compare `shipment_ordinary_pct` with `shipment_preference_pct` only on dated rows. Inspect `separation_review` and `additional_process_route` separately. Future planning uses the distinct `forecast` scope.

Run the following offline regression from the project root.

```text
python -m pytest -q tests/test_partner_east.py tests/test_partner_east_parts.py tests/test_partner_east_mu.py tests/test_partner_east_vietnam.py tests/test_indonesia_origin.py tests/test_indonesia_advisory.py tests/test_partner_east_flow.py
```

The flow test uses one isolated Korean shipment, two fictional suppliers, a challenged quote and a changed selection. It checks approval gates, declaration review, the verification receipt and the passport reminder. The projected AED 16,900 gross difference on AED 650,000 is 2.6 percentage points. An AED 4,400 extra sourcing cost leaves AED 12,500 jointly before any further costs, subject to actual preference use.
