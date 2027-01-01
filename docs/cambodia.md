# Cambodia | Imports of UAE goods

The [Cambodian Ministry of Commerce schedule](https://storageftaportal.moc.gov.kh/1271_UAE%20Cambodia%20CEPA%20Legal%20Text-compressed%C2%A0(1).pdf#page=18) is the signed Cambodian offer. Use the first complete run on PDF pages 18–687. Keep its base column separate from the dated ordinary duty and the customs value supplied by the importer. The [legal text](https://www.khmersme.gov.kh/wp-content/uploads/2025/01/Comprehensives-Economic-Partnership-Agreement-between-UAE-and-Cambodia_EN_.pdf#page=9) supplies the lower-rate instruction in Article 2.4(3). The agreement entered into force on 31 January 2024.

## What was checked

* The source uses HS 2022. The original 11,414 eight-digit lines, 26 individually checked examples and all 171,210 annual cells remain intact. A second pass rendered 194,038 rate, base and category crops. The printed grid is a scan. Template matching used the existing class labels and visual inspection of 77 base, 21 category and 633 rate samples. This is cross-checking, not 194,038 independent manual readings. The faint category for 82078000, serial 7,233 on PDF page 418, resolved to A0. Both readings are retained. Mixed fuel charges stay separate.
* The [General Department of Customs and Excise](https://customs.gov.kh/en/publications/14043-customs-tariff-of-cambodia-km-2022) heading records contain 11,427 full codes and English and Khmer descriptions. 11,411 codes match the offer and the dated ordinary percentages. The three lines under 6603 have treaty and [ordinary-rate evidence](https://www.whitehouse.gov/wp-content/uploads/2025/10/3-Cambodia-Art-Schedule-1-Treaty-Size-1.pdf#page=148) but no matching Customs entry for controls. Sixteen domestic Chapter 98 entries remain outside the treaty list. The loader verifies 90160000 and 90330000 by exact code under the preceding headings. Displayed import conditions reflect observation on 29 December 2026. Export and transit flags remain separate.
* The [general notes, paragraph 2](https://www.whitehouse.gov/wp-content/uploads/2025/10/Annex-1.pdf#page=2) date Cambodia’s published applied MFN column to 1 January 2025. The US host publishes the Cambodian table. Only this general column is used. All bilateral US preferences, staging and eligibility rules are excluded. Two PDF readers checked the rates. The [source register](../cepa/data/partners/kh-sources.json) links the five Cambodian sub-decrees 229, 122, 265, 255 and [52](https://data.mef.gov.kh/api/v1/public-datasets/pd_69c8ed36b207380007f1cb0b/file#page=3). The history stores 1,368 edits on 1,343 codes. The two 2026 changes touched 347 distinct codes, eight twice. Check the ordinary duty for microwave ovens 85165000 on 31 December 2025, 1 January and 1 April 2026. It changes from 35% to 15% to 0%. Staging a saving against the old rate in April would overstate the benefit.
* The [origin text, Articles 3.3–3.8](https://www.khmersme.gov.kh/wp-content/uploads/2025/01/Comprehensives-Economic-Partnership-Agreement-between-UAE-and-Cambodia_EN_.pdf#page=19) and [Annex 3A, pp. 38–42](https://www.khmersme.gov.kh/wp-content/uploads/2025/01/Comprehensives-Economic-Partnership-Agreement-between-UAE-and-Cambodia_EN_.pdf#page=38) give 25 listed rows spanning 167 headings. Outside the exceptions the general test is a change of heading or qualifying value content of at least 40% FOB or 35% ex works. The deduction method retains non-shifting inputs in total non-originating material. The separate allowance for the change test is 10% FOB or 15% ex works. Hold narrower descriptions, wholly obtained inputs, insufficient operations and documentary questions for review. A numerical trial proves neither manufacturing nor transit.

## What the exporter receives

On 29 December 2026, 6,287 lines support a conditional basic-duty comparison. There are 5,095 possible positive differences and 1,192 with no additional saving. The 5,127 withheld cases are grouped by the first blocking issue.

| First reason | Lines |
|---|---:|
| Import permit | 1,843 |
| Phytosanitary check | 96 |
| Prohibition | 85 |
| Mixed-unit fuel | 14 |
| Other exclusion | 943 |
| Missing Customs record | 3 |
| Narrow product description | 48 |
| Wholly obtained evidence | 284 |
| Annual cutover needs confirmation | 1,811 |

The controls can overlap. In particular, the Customs register lists 1,879 import permissions, 97 health requirements and 85 prohibition flags. A missing flag gives no positive permission. Special taxes, VAT, relief programmes and exact mixed fuel terms require separate checks. The general comparison window runs from 1 January 2025 through 31 December 2026. The last date marks the evidence window used here. It does not imply a statutory expiry.

The printed schedule has Year 1 through Year 15. The annual rollover lacks an established implementing rule in this archive. For changing amounts the private comparison shows both calendar and anniversary assumptions and never selects one, even when both agree. For 72159091 at AED 100,000 on 5 January 2026, they indicate AED 1,400 and AED 930 respectively. Neither enters pricing or shipment evidence. In chat try `Tariff KH 01012100 2026-12-29` or `Origin test KH 33049920 2026-12-29 FOB 100000 VNM 70000 failed 11000`. In the latter example switching to EXW changes the shift allowance while the content test still falls short.

## Reproduction

Use the frozen evidence directory `Q` for the reviewed edition. The raw PDFs and GDCE captures remain outside the distribution. The optional public capture script `node tools/acquire_kh.cjs "$Q/research"` takes a fresh sequence of public headings with backoff. Use a new location for a later edition. Retain and inspect visual exceptions before repinning any source.

```powershell
python tools/check_kh_cells.py "$Q/research" "$Q/research/cambodia"
python tools/kh_history.py "$Q" --output "$Q/kh-rebuilt.json"
python tools/build_kh.py "$Q" "$Q/checked-kh"
python tools/check_materials.py KH
python -m pytest -q tests/test_kh_index.py tests/test_cambodia.py
```

[Historical transcription](../tests/test_kh_index.py) · [Full joins and boundary dates](../tests/test_cambodia.py) · [Browser journey](../tests/browser/cambodia.cjs) · [Import reader](../cepa/cambodia.py) · [Origin reader](../cepa/cambodia_origin.py)
