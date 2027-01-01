# Packaging model and component evidence

This optional catalogue adds evidence from 23 first-party pages covering seven businesses in Indonesia, Vietnam, Malaysia, Israel and New Zealand. The 30 December 2026 capture has 137 product records and two company profiles. Of those product records, 127 carry a published identifier. A mould code can appear on multiple materials or closure options. It is unsafe to count these records as unique SKUs, factories or suppliers.

## How to read a match

A search for a 50 mL airless PET bottle with a pump yields **no fully stated match in this catalogue alone**. The Indonesian 50 mL PET bottles have a 24 mm neck, with the closure available on request. The Vietnamese 50 mL airless models are polypropylene. Neither proves the complete requested assembly. Separately catalogued pumps and caps have their own references. A shared supplier or neck diameter leaves actual fit unconfirmed.

The role describes the business as identified by the publisher. A company profile can support the location of the seller or production facilities. Each unit's producer, preferential origin, stock, price, minimum order and lead time still need evidence. None of these listings grants permission for supplier outreach or purchasing.

## Source notes

| Market | Source | What can be established |
| --- | --- | --- |
| Indonesia | PT Jayatama Selaras [company](https://www.jayatama.co.id/about), [PET cards](https://www.jayatama.co.id/produk/material/pet), [Tiger](https://www.jayatama.co.id/produk/btl-tiger-50-ml-clear) and [Boston Round](https://www.jayatama.co.id/produk/boston-round-50ml) | The catalogue parser requires an explicit bottle designation and matching volume on a single card. Detailed cosmetic models `9B31701CT0` and `CAT-P25-03` both specify 50 mL PET and D24 necks. Their body dimensions differ. D24 leaves the thread finish open. |
| Vietnam | Vietnam Plastics Joint Stock Company [F002](https://nhuavietnam.com.vn/product/f002-airless-cosmetic-bottle/), [F006](https://nhuavietnam.com.vn/product/f006-airless-cosmetic-bottle/) and [F009](https://nhuavietnam.com.vn/product/f009-airless-cosmetic-bottle/) | Eight capacity and height combinations across three airless PP models. F009 in 50 mL has a 42 mm diameter and a 120 mm height. A dose per stroke is separate from bottle capacity. |
| Vietnam | Vietnam Plastics [lotion pumps 1](https://nhuavietnam.com.vn/product-category/lotion-pumps-voi-bom-lotion/), [2](https://nhuavietnam.com.vn/product-category/lotion-pumps-voi-bom-lotion/page/2/), [3](https://nhuavietnam.com.vn/product-category/lotion-pumps-voi-bom-lotion/page/3/) and [closures](https://nhuavietnam.com.vn/product-category/caps-closures-nap-va-nut-nhua/) | 55 pump models and 11 cap models. Each neck finish comes from the same product card as the identifier. F186 identifies a 24/410 flip top. Resin is unspecified on these cards. |
| Malaysia | A&A Plastic Industries [miniature bottles](https://aaplastic.com.my/category/miniature-bottles/) and [personal care](https://aaplastic.com.my/category/beauty-personal-care/) | WS50PE is a 50 mL LDPE miniature. The two SR40 screw-cap listings preserve separate HDPE and PVC options. Unspecified materials remain open. A bottle with a cap stays a single product. |
| New Zealand | Comag [20/410](https://comag.co.nz/product/standard-pet-bottle-50ml-20-410/) and [24/410](https://comag.co.nz/product/standard-pet-bottle-50ml-24-410/) | 50 mL PET SKUs `A051400100` and `A051400200` differ by finish and height. Labelled product fields take precedence over the unrelated shipping dimension placeholders. |
| New Zealand | Flexicon [Bt0050](https://www.flexicon.co.nz/catalog/detail/id/15) and [flip tops](https://www.flexicon.co.nz/catalog/detail/id/39) | Bt0050 offers HDPE or LDPE with a 20/415 finish and optional closures. Cap `Cp24410FtpRib` specifies PP, a ribbed 24/410 finish and a 2.8 mm orifice. Comag and Flexicon model pages leave the specific maker unconfirmed. |
| New Zealand | ELS Plastics [company](https://www.elsplastics.co.nz/about) and [closure range](https://www.elsplastics.co.nz/caps-and-closures) | 24/410 and 28/410 closures and a 63 mm tamper-evident design. The page groups flip and disc tops together, so each thread's available style needs confirmation. |
| Israel | Gil Pack [PET bottles](https://www.gilplastic.com/product-category/bottles/pet-bottles-for-cosmetics-and-spa-products/), [PE bottles](https://www.gilplastic.com/product-category/bottles/cosmetic-bottles-made-of-pe-ldpe-or-hdpe/), [flip and disc tops](https://www.gilplastic.com/product-category/plastic-caps-and-closures/disc-top-and-flip-top-closures/) and [overcap](https://www.gilplastic.com/product-category/plastic-caps-and-closures/over-cap-for-cosmetic-bottles-closures/) | The [existing company profile](https://www.gilplastic.com/about/) identifies the business in Israel. The new tables give nine bottle references. The PP outer closure requires the shoulder of a specific 250 mL bottle. Fit with a 50 mL container is unproved. |

## Collection and audit

The provider lives in `tools.discovery.packs` and uses the `packaging:` source prefix. Each public GET is restricted to a configured URL. No client query, bill of materials or company data is sent. The parser accepts one response of at most two million bytes. It checks identifiers and product fields, blocks ambiguous variants and ignores forms, scripts, hidden text and unrelated products. This catalogue can discover changed models on known publisher pages. The separate multi-company directory importers discover new firms.

The released file contains short factual search fields with attributed links, observation dates, locators and SHA-256 hashes. Keep publisher pages, receipts and hash-indexed evidence in the private capture directory. The Gil Pack and Comag pages are used for reference and search, with no model training. The catalogue omits marketing copy, commercial offers, personal contact details and images.

For local review, replay the original captured responses and run the offline tests. Replay preserves observation dates and checks original URLs and response hashes.

```shell
python -m tools.discovery.packs --cache PRIVATE_PACKAGING_DIR --out proposed.json
python -m pytest -p no:cacheprovider -q tests/test_discovery_packaging.py
```
