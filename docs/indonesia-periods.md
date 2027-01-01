# Indonesia · A second reading of PMK 87/2023

**All 124,289 ordinary period entries matched the existing schedule.** These include 112,574 printed percentages and 11,715 instructions to use MFN. All 594 lettered subentry periods matched. The quota comparison also matched the 89 printed headings, the 979 in-quota or no-quota period entries, the 89 outside terms and the quantities for 56 separate or shared pools. No published value in the existing schedule needed correction. The 63 text-layer leads without corresponding printed items remain excluded.

## What the comparison establishes

The [Ministry of Finance text](https://jdih.kemenkeu.go.id/dok/pmk-87-tahun-2023) covers goods from the UAE entering Indonesia. The [signed PDF](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf) and [INSW mirror](https://api.insw.go.id/assets/upload/intr/1693816885461.pdf) in the 29 December 2026 source archive contain identical bytes. They constitute a single legal instrument. Independence comes from reading the printed pixels afresh.

[Articles 1–5, pages 3–5](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=3) set the period and registration context. Column 5 runs from 1 September to 31 December 2023. Columns 6–14 cover the calendar years 2024–2032. Column 15 starts on 1 January 2033. A future column reports what this instrument prints. Subsequent laws, ordinary duty where lower, transitional provisions, product classification and origin still require separate checks. See the [original register](indonesia-index.md), [origin limitations](independent-id-jo.md) and [import procedures under PMK 88](https://jdih.kemenkeu.go.id/dok/pmk-88-tahun-2023). Nothing here establishes entitlement, a current effective rate, a quota allocation, a saving or a price.

| Printed control | Count | Disposition |
| --- | ---: | --- |
| [Annex A](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=7) main identifiers | 11,414 | Serial 1 to 11,414, exact national code and source page |
| Ordinary rows | 11,299 | 124,289 matches, zero unresolved. 116,559 optical agreements and 7,730 visually adjudicated cells |
| Split markers | 26 × 11 | All 286 explicitly say SPLIT. No branch is selected |
| Lettered rows | 54 × 11 | 594 percentages compared separately, all visually checked |
| Quota headings | 89 × 11 | 923 TRQ markers and 56 printed final-column zeroes |
| [Annex B](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=490) | 27 + 33 + 14 + 15 | All 979 periods and 89 outside terms checked separately. Pool quantities retain their printed grouping |

The ordinary denominator includes the earlier scan, transcription and reviewed subsets of 123,464, 561 and 264 cells. The 24 previously reviewed controls are a subset of the comparison. Group membership, product-specific origin rules and other conditions in a trade agreement remain distinct questions from accurate transcription.

## Reproduction

Run from the application root. Use an offline build interpreter with PyMuPDF, NumPy and OpenCV. The replay here used versions 1.27.2.3, 1.26.4 and 4.13.0 respectively, one worker, and about 498 MiB peak working set without the optional gallery. The application reader needs none of the image packages.

```powershell
$Q = "../full-review-20261229"
python -B -X utf8 tools/check_id_periods.py --evidence "$Q/research"
../qa/release/Scripts/python.exe -B -X utf8 -m pytest -q tests/test_id_periods.py
```

The first command reads `ID.pdf` and `ID.pdf.json` from the evidence folder. It also checks `$Q/partner-id2/insw-87.pdf` and its receipt. Use `--mirror PATH` for a different local arrangement. The default compares the reconstructed payload to the stored one. `--write` only replaces the local supplement after the checks pass. A changed input, unexpected row count, unresolved reading, altered annual term or different pool causes the replay to stop. Keep changed editions separate.

| Verification point | SHA-256 |
| --- | --- |
| Either 28,799,803-byte PDF | `c12e0bdec9a059f38896fd88ecd8489a4f112a1f3b63d45d69bd33e64bb80c04` |
| Pinned visual notes, LF | `944cfd0358583610102018616835db06dcec5c8a90f68ecf63912f6c27026f95` |
| Independent transcript before comparison | `ca34a9fd6f43c7a0c505f5178bf418121e4b377c858dc1ea08200ef1f8fee460` |
| Decoded `id-periods.json.gz` | `c49e867cfb48960b2bc6267367676e2c099c26a0887d2f411514f17da5eb4a74` |

## Reading and adjudication

1. The reader opens only the receipts, signed image and recorded visual observations during recognition. It ignores text layers, old OCR output, earlier cell coordinates, likely tariff paths and previous tables. The original independent transcript was frozen before comparing to the existing schedules. The replay must reproduce its hash before comparison begins.
2. On pages 7–489, horizontal and vertical rules locate each cell independently across the page. The reader matches each printed year and column number against examples from 36 visually checked pages. It rejects gaps in a populated row, stray rates without a serial, out-of-sequence identifiers and detached lettered items. There are 11,468 priced or marked rows including subentries. Of these, 11,258 identities use segmented glyphs and 210 use direct visual readings.
3. The reader uses separate sets of digit examples from the identification and tariff columns, a check of percent signs and decimal positions, and whole-token comparison to 360 labelled marks. It preserves weak marks for direct review. An adjudicated label takes precedence over a pilot label, including during training. For example the isolated pilot label 3 on page 7, row 15, column 6 was corrected from the signed image to 3.6% for 01022919. The adjudicated value was already in the independent transcript. Repeating recognition with the correction applied to the training set also reproduced the same transcript.
4. Across all 126,148 Annex A annual cells, `W` records whole-token agreement (118,338). `D` records agreement of both digit readings with a weaker competing whole-token result and direct visual review (7,149). `V` records a direct visual decision for rare, weak or ambiguous marks (661). The 594 subentry cells also received a separate complete visual pass. Those can overlap any of the three counts. The public reader reports these subentries as visually checked.
5. Pages 490–498 use a different layout. Direct readings retain the printed serial, code, full 11-period terms and merged quota quantities. A separate grid pass checks annual and outside marks by shape and digit examples. The visual record controls units, volumes, continuations and the separate schedule in table 3.2. A group 2 inside mark of **50% of MFN** is a multiplier. It is never stored as a 50% ad valorem rate.
6. Only after capture, the builder checks all annual cells against the pinned original schedule, split supplement, staging entries and quota ledger. It compares decimal values exactly and symbolic terms distinctly. It then stores the 51 distinct annual vectors once, retaining every location, serial, method and reference to its vector. Compression never fills a blank.

### How to inspect an exception

```powershell
python -B -X utf8 tools/check_id_periods.py --evidence "$Q/research" --review "$Q/full-periods-ID/new-read"
```

Use a fresh folder. The gallery captions omit suggested answers. Read the printed marks, then compare against `cells.csv`. This optional local export produced 82 images and 150,330 distinct cell records. Re-extracting all 150,330 crops from the source reproduced every stored crop hash. The CSV digest on this replay was `dd2f334248cf8e4dc77770cfb31b8305ceeb1bdbf2a1f0de5ef57e32d464aa87`. Merged volume cells and table 3.2 remain visible on the full Annex B panels. They are not separate per-line quantities in the CSV.

- Page, physical row and printed column are one-based. Annex A row numbers count intervening headings. Annex B restarts the physical count for each table on a page. Tariff identifiers should be imported as text.
- Coordinates are zero-based, right and lower limits excluded. Each hash covers the row-major bytes of the 0/1 crop at `[y0:y1, x0:x1]` returned by `tools.id_periods.vision.binary`. Pages 7 and 498 are doubled from 1950 × 1275 before applying the threshold of 153. All reviewed images use the 3900 × 2550 grid.
- In `tools/id_periods/visuals.json`, identity keys give page and row. Annual label keys add a crop slot. Slots 1 and 2 are the serial and tariff code. Slots 3–13 map to printed columns 5–15. Percent tokens omit the percent sign and trailing decimal zero. `M` is MFN, `M50` is half of MFN, `Q1` to `Q4` indicate quota groups and `S` indicates a split.

## Reading one item

`cepa.indonesia_periods.detail(code, when)` takes an eight-digit string and a Python registration date. It returns no result for unknown items and locator-only leads. Before entry, the full observation remains visible but the selected column and observed term are absent. From entry, `confirmed` refers only to transcription. `scope` stays `transcription_only`, `origin_confirmed` stays false, and quota records always have `allocation_confirmed` false. `coverage()` counts the ordinary entries separately from the split and quota checks. `guidance(record)` returns English and Arabic cautions.

Three controls exercise the most consequential distinctions.

- [38085919, pages 138–139](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=138) carries a split heading. The two 2023 observations, 4.0% and 8.0%, are on the next page. The description controls which applies.
- [Serials 3478–3480, page 492](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=492) share 1,771,608 kg for the opening months of 2023 and 5,314,823 kg per full quota year. Never sum the same pool once per code.
- [Tables 3.1 and 3.2, pages 495–497](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=495) share 33,333,333 kg across 14 codes for 2023 against a full-year reference of 100,000,000 kg. The printed allowance reaches 521,500,000 kg in 2027. [Table 4, pages 497–498](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=497) has a single 15-code pool across both pages. From 2033 the instrument prints zero without quota in groups 1, 3 and 4. [Group 2, pages 493–495](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=493) continues with 50% of MFN inside the quantity limit and MFN outside.
