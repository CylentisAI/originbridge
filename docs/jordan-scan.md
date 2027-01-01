# Jordan · reading the printed import schedule

**UAE goods entering Jordan.** The [Arabic agreement](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=15), PDF pp. 15–155, is the Jordanian table. [Article 2.3](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=10) preserves existing GAFTA treatment for covered originating goods. A difference between the two printed columns cannot establish an incremental CEPA saving. [The source review](independent-id-jo.md) deals separately with entry on 15 May 2025, current customs evidence, sufficient processing and exceptions. The research snapshot is dated 29 December 2026 UTC.

## Scope of the transcription

- A separate count of the horizontal rules across 141 scanned pages produced 6,997 item rows. The ten-digit search index includes 6,996 observations under 6,995 unique keys. Every row retains the printed MFN and GAFTA cells. The remaining short steel item is separately searchable by the original string. No zero was added.
- Two optical readings, page boundaries, source order and image checks cover different risks. The supplement records 144 page and row transcriptions. The 15 line controls with a separate legal review remain a distinct set. Neither an optical match nor a count of ruled rows proves complete accuracy.
- 36 pairs carry amounts per litre. Two regular rows and the short steel item use an explicit percent sign in the MFN column. The other numeric cells retain their original notation. The code does not convert any of these to an applicable percentage.
- The [Customs classification portal](https://asytrade.customs.gov.jo/customs/tariff) and [Integrated Tariff](https://services.customs.gov.jo/JCcits/Search_Cits.aspx?parent=search) agree on the 11-digit identifiers and Arabic descriptions of 93 search observations. The original 31 remain tied to the 15 line controls. There are 62 more in the separate description register. English descriptions are working translations. Search results carry no operative date. A different classification, a different charge or a second instrument may apply. Ask for the importer’s current assessment, product description and declaration requirements before using an amount.

## Checks an exporter can try

| Message | What to check |
|---|---|
| `Market JO 0303570000` | [Swordfish, p. 18](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=18) and [rays and skates, p. 19](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=19) share a printed code. The portal results for 030357 and 030457 differ. Confirm species and preparation. |
| `Market JO 2102209000` | The [order on p. 35](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=35) conflicts with the tea and yeast families. The customs descriptions help the importer resolve the product and end use. |
| `Market JO 2203000000` | The [printed cells on p. 36](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=36) read 0.85 JD per litre. The two current searches distinguish three strengths. Zeroes displayed in the second service cannot prove duty-free import. |
| `Market JO 721310000` | [Page 102](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=102) shows nine digits, 25% and 0. The portal item 72131000000 is separate. Ask for a current declaration item. |
| `Market JO 8441590000` | [Page 137](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=137) places this item between 8541510000 and 8541600000. No usable 844159 record was recovered. Search results for 854159 are provided for review only. |
| `Market JO 4819200000` | [Page 76](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=76) prints 25%. The portal splits agricultural and other folding cartons. Confirm the goods before selecting any code. |

## Reproduction

Use the local research folder as `$Evidence`. The original and anonymous public observations stay in that folder. No live portal request is made during a rebuild. The two customs receipts for each group pin the reviewed response bytes and query. The integrated search has no reusable deep links. Enter the six-digit query on each form to inspect current results.

```powershell
python tools/partner_ocr/jordan_lookups.py "$Evidence/jo-check"
python tools/build_partner_schedules.py "$Evidence" JO
python -m pytest tests/test_jordan_decree.py tests/test_partner_evidence.py
```

The image reconciliation uses the saved grid and OCR files, re-renders each source page, checks all page totals, rejects discrepancies against earlier populated cells, and requires the same three source-order inversions. The companion browser test is `tests/browser/jordan.cjs`. The public evidence pack exposes only the curated JSON observations and digests. Raw HTML, temporary portal form values and research files stay outside the application.
