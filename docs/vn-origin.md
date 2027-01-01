# Vietnam origin and treaty evidence

Reviewed 29 December 2026 for **UAE goods entering Vietnam**. The result is a reproducible research input. It identifies the relevant origin tests and scheduled treaty commitments. An actual import still requires confirmed classification, a dated domestic rate, supporting production records, valid proof and review of other applicable measures.

## What the evidence supports

Each of the **11,414 eight-digit lines** in Vietnam’s treaty schedule has a matching English and Vietnamese code in the official customs nomenclature. Each code has one or more linked product-specific rules (PSRs), with page numbers in four official editions. The 24 earlier Vietnamese sample checks in `cepa/data/partners/reviewed-3.json` agree on both initial annual rates and the origin rule. The new register covers all 96 listed chapters, including 15 headings with more specific entries. Chapter 77 does not occur. Domestic headings outside this universe receive no inferred matches.

| Mode in `origin.json` | HS8 lines | Meaning for an exporter |
|---|---:|---|
| `direct` | 6,702 | A specified tariff shift or the printed ex-works qualifying value content (QVC) test. All common conditions still apply. |
| `parts_check` | 3,646 | The relationship of the good and its same-heading parts or accessories changes the shift test. |
| `materials_wo` | 967 | Check the specified wholly obtained animals or materials. There is no QVC alternative in that row. |
| `description_check` | 53 | Match the product description before selecting an `ex` exception or chapter rule. |
| `process_check` | 20 | Confirm the form and actual processing of the precious metal. |
| `conflict` | 26 | The nut entries have an unlabelled percentage. Eighteen also have a scope discrepancy between the authentic English text and Vietnamese publications. |

These counts describe origin rules independently of tariff availability. Of the 6,702 direct rows, 57 are excluded from treaty concessions. Of the remaining 6,645, 360 hold the historic base and a further 107 carry the plant-material note. This leaves **6,178 direct rows without a line-specific caution**. None of these counts establishes a positive duty saving.

A conditional shipment screen is supportable for straightforward rows once the missing shipment evidence below is supplied. Keep each test visible and keep unverified inputs unresolved. For example, a missing material HS code blocks the shift calculation. It does not establish that the QVC route fails. A certificate request, an exporter's narrative and a privately signed OriginBridge working file do not substitute for proof accepted by customs.

## Which instrument governs each question

The [UAE Ministry’s CEPA record](https://www.moet.gov.ae/en/cepa_vietnam?p_p_resource_id=Notification) dates signature to 28 October 2024 and entry into force to **3 February 2026**. The [signed agreement](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=7) at Articles 2.4–2.6 and [Vietnam’s chapter 2](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/2.%20Hang%20hoa-clean.pdf#page=2) identify Appendix 2A-b as the Vietnamese schedule. The signed scan contains a title page for that appendix on PDF p. 19. The operative line table comes from the Vietnamese ministry’s [published Appendix 2A-b](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/2.3.Tieu%20Phu%20luc%202A-b-%20Bieu%20cam%20ket%20thue%20cua%20VN.pdf).

* **Domestic application** follows [Decree 143/2026/NĐ-CP, Articles 1–6, pp. 2–3](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/4/143-ndcp.signed.pdf#page=2). The first column applies to declarations from 3 February through 31 December 2026, the second to calendar 2027. The decree took effect 5 May 2026. Article 6(2) provides for handling an overpayment on an earlier qualifying declaration. The domestic `*` denies the CEPA rate for the relevant period. Check import from the UAE, inclusion in the table, origin and proof under Article 4. Article 5 separately covers Vietnamese non-tariff zones. Later domestic rates require a further instrument.
* **Treaty staging** follows [Annex 2A, A.1–5 and C.1–3](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/2.1.%20Hang%20hoa%20-%20Phu%20luc%202A-clean.pdf#page=4). The base is the applied MFN tariff on **15 July 2023**. Under Article 2.4(3), a reduced applied MFN rate governs while lower. Check it independently. The 2028–2036 columns are treaty commitments, conditional on later implementation and any changes, acceleration or safeguards.
* **Classification** follows the eight-digit Vietnamese export and import classification nomenclature (EICN) and its interpretive notes. The [18 gazetted volumes of Circular 31/2022/TT-BTC](https://congbao.chinhphu.vn/van-ban/thong-tu-so-31-2022-tt-btc-37431.htm) align with the six-digit HS 2022 and eight-digit AHTN 2022 editions described by the [Ministry of Industry and Trade](https://moit.gov.vn/tin-tuc/thi-truong-trong-nuoc/lui-thoi-gian-ap-dung-danh-muc-hang-hoa-xuat-nhap-khau-viet-nam-moi-den-29-12-2022.html). [Circular 72/2022](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2022/11/38279/42504-1-2022901-90272-2022-tt-btc.pdf) suspended application through 29 December 2022. This crosswalk matches identical codes. A newer tariff revision, a UAE national subdivision or a generic six-digit input needs separate confirmation under Article 2.6 and Decree Article 3(2).
* **Origin** is checked against the [signed Annex 3A, PDF pp. 39–50](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=39), Vietnam’s [Annex 3A](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/3.1.%20QTXX%20-%20Phu%20luc%203A%20-%20clean.pdf) and [Circular 24/2026/TT-BCT, Appendix I](https://congbaocdn.chinhphu.vn/180507251028987904/2026/5/21/469491-1779090405_v1_1779325478_signed.pdf#page=17). [Consolidation 49/VBHN-BCT](https://congbaocdn.chinhphu.vn/180507251028987904/2026/6/19/469723-1781856369_v1_1781864241_signed.pdf) reproduces these rules at Gazette 342, printed pp. 106–115, PDF pp. 18–27. [Circular 26, Article 20 as consolidated in 77/2026](https://congbaocdn.chinhphu.vn/180507251028987904/2026/9/17/470484-1789639906_v1_1789640873_signed.pdf#page=16) changes Article 4(2) on Vietnam’s certificate issuers from 29 May. The three Vietnamese PSR tables agree in tariff tests. Check subsequent guidance under Article 35.
* **Conflicting text** is addressed by [Article 18.6](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/18.%20Cac%20dieu%20khoan%20cuoi%20cung%20-%20VN%20paper%20-%20clean.pdf). English prevails among divergent authentic treaty texts. Escalate an unresolved domestic application to the competent authority.
* **Separate measures** can affect otherwise matching goods. Review [Annex 2B](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/2.4.%20Hang%20hoa%20-%20Phu%20luc%202B%20-%20clean.pdf) for import restrictions, including certain vehicles and used goods. [Chapter 5, Articles 5.2–5.4](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/5.%20Phong%20ve%20thuong%20mai%20-%20clean.pdf#page=3) covers trade remedies and safeguards. A transitional safeguard can pause cuts or change the rate. The register does not verify current measures, licences, quota availability, taxes or ordinary duty for an individual transaction.

### Quota watch

Of the 64 treaty exclusions, **31 lines** overlap four headings or sublines in Vietnam’s separate 2026 tariff-quota notices. [Circular 03/2026/TT-BCT](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/01/03-bct.pdf) identifies six commercial egg codes (04072100, 04072910, 04072990, 04079010, 04079020 and 04079090) and heading 2501 for salt, covering six treaty lines. [Circular 04/2026/TT-BCT, Gazette 101 p. 101](https://congbaocdn.chinhphu.vn/180507251028987904/2026/2/11/cong-bao-so-101-ngay-11-02-46999signed-17708023519882094426173.pdf#page=101) covers raw tobacco under 2401, with 13 treaty lines. The [Ministry’s November 2026 sugar allocation](https://moit.gov.vn/tin-tuc/thong-bao-ket-qua-phien-phan-giao-han-ngach-thue-quan-nhap-khau-duong-nam-2026-theo-phuong-thuc-dau-gia.html) identifies heading 1701, with six treaty lines. This overlap is a review flag only. Product descriptions, importer permissions, applicable exclusions, period and remaining quota require separate verification. No allocation is assumed and these notices do not turn X into a CEPA rate.

## Independent check of every scheduled year

The program reads all eleven cells as printed. A separate decimal calculation checks every one of the **125,554 annual entries**. Year 1 starts at entry into force. Years 2–11 start on 1 January 2027 through 1 January 2036. The explicit rounding cases in [signed Annex 2A, A.4, PDF p. 15](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=15) retain one decimal and round a second digit of five upward. The calculation starts from the original base every year. It never fills missing data.

| Printed category | Lines | Audit test |
|---|---:|---|
| A | 3,564 | Immediate zero |
| B3 | 554 | Four equal cuts |
| B5 | 617 | Six equal cuts |
| B5* | 5 | Five equal cuts to 7%, then zero in year 6 |
| B5** | 17 | Three equal cuts to 7%, hold for years 4–5, then zero |
| B5*** | 33 | Hold base for years 1–5, then zero |
| B7 | 3,894 | Eight equal cuts |
| B10 | 1,381 | Eleven equal cuts |
| Hold base | 1,021 | The normalized category is `MFN` and the `base_frozen` flag is mandatory. Check today’s applied rate separately. |
| X | 64 | Excluded from commitments. Preserve the printed X in all eleven cells. |
| CKD | 264 | The EICN still identifies the goods. Annex 2A C.3(k) makes those treaty entries ineffective. |

For example, Appendix 2A-b PDF pp. 121–122 includes 27101211, 27101221 and 27101231 in the three distinct starred B5 categories. Their initial two annual pairs are 17.4/14.8, 9/8 and 7/7 percent. The stars here belong to the treaty category. A domestic decree `*` has the separate meaning above.

## How to use the product rules

The [origin chapter](https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/3.%20QTXX%20-%20clean.pdf), Articles 3.2–3.4, separates wholly obtained goods, sufficient working and production entirely from originating materials. For the sufficient-working route, the product-specific rule takes priority over the general test. Annex 3A notes 1–8 make columns 3 and 4 **alternatives** where both are specified. CC, CTH and CTSH require changes at 2, 4 and 6 digits respectively. Compare every relevant non-originating material with the finished good at the specified level.

A `rule_ids` list resolves to one rule for simple chapter cases. Where the first entry has scope `ex`, inspect its description first. The second entry is the chapter fallback for goods outside that description. The two non-`ex` precious-metal entries are distinct form tests. A list of candidates is never a pick-the-easiest menu.

| Existing samples | Count | Treaty schedule PDF pages | Signed Annex 3A PDF page | Gazette 342 PDF page | Product test |
|---|---:|---|---:|---:|---|
| 180690 | 4 | 87 | 42 | 21 | CTSH or QVC ≥ 35% |
| 3304 | 7 | 176–177 | 44 | 22 | CTH or QVC ≥ 35% |
| 392330 | 2 | 217 | 44 | 22 | CTH or QVC ≥ 35% |
| 761010 | 2 | 416 | 47 | 25 | CTH or QVC ≥ 35% |
| 848180 | 9 | 498–499 | 48 | 25 | CTH, with CTSH for same-heading parts or accessories, or QVC ≥ 35% |

Page numbers are one-based within the specified PDF. [Ministry scan 49/VBHN-BCT](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/6/49-vbhn-bct.pdf#page=19) and the Gazette edition have different pagination. Use the cited edition for each reference.

### Cases that require a decision

* Chapters 1–8, 10 and 12 have chapter-specific wholly obtained tests. Verify what the rule covers. Note 9 addresses aquatic fry or larvae. Note 10 addresses certain agricultural or horticultural goods in Chapters 6–14 grown from imported plant material.
* Chapter 9 uses CC or 35% QVC. Coffee and tea exceptions use CTSH or 35% QVC. For 09019020, check the coffee-substitute description before applying the coffee exception. Similarly, 25151220 requires confirmation of marble before applying `ex 2515`. The heading also covers other stones.
* [English Annex 3A p. 42](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=42) includes other nuts at `ex 0802`. The [Vietnamese table p. 20](https://congbaocdn.chinhphu.vn/180507251028987904/2026/6/19/469723-1781856369_v1_1781864241_signed.pdf#page=20) prints both heading references with a description limited to the `0801` nut group. Both sources put CTSH in column 3 and bare `35%` in column 4. The register preserves that fraction, leaves `qvc_pct` null and flags all 26 rows. For an `08021100` shipment, escalate the additional scope conflict even if an arithmetic test would pass.
* [Chapter 71, signed pp. 46–47](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=46) has a 30% QVC alternative at chapter level. Worked stones at `ex 7102`, `ex 7103` and `ex 7104` change the shift from CTH to CTSH. The alternative remains 30%. Headings 7106, 7108 and 7110 have dedicated form and processing rules. For unwrought metal, inspect the excluded inputs and listed separation, fusion, alloying and purification paths. For semi-manufactured metal or powder, verify manufacture from unwrought precious metal. No chapter QVC fallback is supplied for those 20 lines. Check the separate clad-metal exception in `ex 7107`, `ex 7109` and `ex 7111`.
* [Chapters 84, 85, 87, 90 and 94, signed pp. 48–49](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=48) require a part or accessory relationship and the same heading for the special CTSH branch. This is separate from the standard-accessory provision for goods supplied together.

### Shipment facts required before a conclusion

1. **Valuation.** Verify the ex-works price paid to the last producer, including all materials and net of refundable internal taxes. Calculate `100 × (EXW − VNM) / EXW` without rounding up to the threshold. For imported non-originating material use customs value including transport and insurance to the port, or the first ascertainable exporting-party price if that value cannot be established. For local purchases of such material remove the supplier-to-producer delivery costs described in Article 3.4(3). An invoice total, FOB price or generic supplier quote alone is insufficient.
2. **Production.** Assess the complete production record against [Articles 3.5–3.8](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=26). Check originating intermediates and bilateral cumulation before counting inputs. Simple packing, mixing, assembly or relabelling alone or combined with other listed insufficient work cannot qualify the goods. The tariff-shift tolerance applies to aggregate non-originating inputs that fail the shift, up to and including **20% of EXW**. Their value stays in VNM for QVC. Keep that calculation separate from the rule for sets.
3. **Material treatment.** Under Articles 3.9–3.15, handle neutral elements, ordinary accessories, retail packaging, transport packaging, units of classification, fungible stock and sets separately. Check customary quantity and value, common classification, invoicing and Rule 5 where relevant. A line left out of the shift comparison can still affect value content.
4. **Transport.** Articles 3.16–3.19 require territorial continuity and evidence for any third-country transit or storage. Confirm customs control, absence of local exploitation, permitted handling, transport records, free-zone production and any non-party invoice declaration.
5. **Proof.** [Circular Articles 22–26](https://congbaocdn.chinhphu.vn/180507251028987904/2026/6/19/469723-1781856369_v1_1781864241_signed.pdf#page=11) cover UAE goods imported into Vietnam. Check an authorised UAE-VN certificate, an approved UAE exporter’s declaration or the prescribed any-exporter declaration for eligible originating consignments of at most USD 500 subject to anti-splitting rules. Confirm issuer authority, English language, authenticity and one-year presentation period. Check retrospective issuance separately. Preserve supporting records for at least five years from the role-specific starting date under Article 34. A working packet or private digital signature provides no customs authorisation.

## Reproduce the evidence offline

The [source register](../tools/vn-origin-pins.json) contains the direct official PDF URLs, byte lengths, page counts, SHA-256 values, reviewed English locators and special-rule inputs. The commands below use the local research layout. Each command also accepts a different source folder. Name each verified PDF with its source ID plus `.pdf`. The existing archived `U-VN.pdf`, `VN-Main.pdf` and `VN-Cons.pdf` can remain one directory above the other files. No script calls a provider, mutates a shipment or changes any runtime data pack.

Use Python 3.11, pypdf and PyMuPDF. Only rebuilding the EICN labels requires PyMuPDF. Run from the project root with the research libraries locally available.

```powershell
$evidence = '../full-review-20261229/research/vn-origin'
python tools/vn_treaty.py --evidence $evidence --output "$evidence/treaty.json"
python tools/vn_eicn.py --evidence $evidence --output "$evidence/eicn.json"
python tools/vn_origin.py --evidence $evidence --output "$evidence/origin.json"
python -m pytest -q tests/test_vn_origin.py
```

Omit `--output` for verification alone. All three builds pin their canonical UTF-8 JSON with sorted keys and a single final newline. The compressed or reformatted representation would have a different digest. An edition change, ambiguous alignment or altered input fails the check and needs source review.

| File | Data and validation | SHA-256 |
|---|---|---|
| `treaty.json` | Code to source page, base, category, 11 values, literal terms and flags. Verified both by native text stream order and independent geometric column alignment on all 673 pages. | `8acbb28626a2c4b970cfc3df763730810b2d78a8f716a5f6736f9d17ec4b7c84` |
| `eicn.json` | Code to English title, unit and ordered parent labels with source and start/end pages. All 18 volumes, 1,768 pages, 1,493 table headers and 84 English continuations. | `c65bf3cae06ec1f5902b1408653ee94d8effaf5d73eb933d6bad2d7389864eb1` |
| `origin.json` | Exact-code index, 106 rule entries, caveat explanations, common clauses, source locators and year starts. Includes checksums for the treaty register, label register and reviewed pins. | `0b997cc7fa63bee6cd95db0035379d622482b0cf87bf4502c397b0b459b7fa51` |

For `treaty.json` all rates are percentage strings. `raw` keeps the dotted source code, literal category and printed decimal commas. Keep `X` and `CKD` as strings. Never turn them into zero.

For English labels, display each ordered `parents` title followed by the leaf `title`. This matters for a terminal “Other”. Uncoded grouping rows have an empty parent code. The column parser reconstructs the physical grid of the bilingual document and checks the English words and units independently with pypdf. Both code columns, hierarchy depth and coded ancestors must agree. It handles two missing outer edges and ten glassware lines with a merged unit/code token, validating the exact prefix and code. Display normalization strips indentation and trailing grouping colons and rejoins split hyphens. Refer to the full official entry for interpretation.

For each HS8, `origin.json` provides `index[code].mode`, `rule_ids` and `flags`. Resolve these via `rules` and `caveats`, then display `clauses` for common conditions. Each rule’s `pages` keys map to `sources`. The signed scan was read visually across all ten table pages. The tool independently checks the Vietnamese treaty, original circular and consolidated circular across all 96 chapter blocks. It verifies rule terms, percentage labels and special processing language against the reviewed transcription.

The 64 focused tests cover malformed cells, shifted columns, wrapped labels, special rows, page continuity, proof references, tampered inputs and incomplete classification paths. The three complete builds also reproduced identical checksums with pypdf 6.19.0 and 7.4.2. The label extractor used PyMuPDF 1.27.2.3.

The 36-document register verifies the identified editions through the review date. It cannot establish the absence of later notices or shipment-specific exceptions. No runtime grant, comparator data, post-2027 domestic tariff table or official ruling is supplied by these research tools.
