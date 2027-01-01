# Indonesia in the tariff explorer

The Indonesian importer’s registration date and eight-digit national item select the evidence. A family search offers codes and descriptions. It never selects a suffix. The exporter can compare two basic duty amounts, check the printed period and try a separate general content formula. **The product-specific rule remains unconfirmed. No result changes eligibility, quotes, shipments or quota balances.**

## Try the two calculations

Open the local tariff explorer with [18069010 on 29 December 2026](/markets?market=UAE-ID&hs=18069010&date=2026-12-29). Enter a customs value of AED 100,000. [PMK 26, page 279](https://jdih.kemenkeu.go.id/api/download/04d90736-33d5-4b72-92a3-0d2b7c6bb8bd/26~PMK.010~2022Per.pdf#page=279) gives 20% and [PMK 87, page 62](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=62) gives 8.6% for 2026. The illustrative basic duties are AED 20,000 and AED 8,600. Their AED 11,400 difference assumes the goods qualify and no other arrangement applies. The calculation preserves the lower ordinary rate under [article 3(2)](https://jdih.kemenkeu.go.id/api/download/4c80abfe-9780-4cc5-a8ad-631b880a7187/2023pmkeuangan087.pdf#page=5) and rounds each side to fils before subtracting. Other duties, safeguards, taxes, exemptions and official IDR conversion require separate checks.

In **Try the general formula**, select FOB and enter AED 100,000 for the price and AED 60,000.01 for non-originating inputs. This is one fils over the general 40% content boundary. The displayed result is 39.9999%. At EXW the general 35% boundary instead permits AED 65,000 of non-originating input for the same stated price. A declaration that every such input changed four-digit heading is optional and separate. No tolerance is assumed. [PMK 88, article 4](https://jdih.kemenkeu.go.id/api/download/2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf#page=8) makes the general alternatives subject to the applicable product rule. [Annex A, pages 24–28](https://jdih.kemenkeu.go.id/api/download/2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf#page=24) governs valuation. The importer’s customs value and the manufacturer’s selected price are separate inputs.

## Where figures go

The explorer sends values in private POST bodies. It does not add a chat message. In the exporter’s WhatsApp conversation, an explicit calculation request and response are retained in that exporter’s history. They do not populate a buyer draft, supplier request, reviewer evidence or shipment fields. The lookup link carries only the market, code and date. Use the private form when the figures should stay outside chat. The examples below are synthetic.

```text
Market ID 18069010 2026-12-29
Value test ID 18069010 2026-12-29 customs AED 100000
Origin test ID 18069010 2026-12-29 FOB 100000 VNM 60000.01 CTH no
اختبار المنشأ ID ٣٣٠٤٩٩٩٠ ٢٠٢٦-١٢-٢٩ القيمة الجمركية درهم ١٢٠٬٠٠٠
اختبار المنشأ ID ١٨٠٦٩٠١٠ ٢٠٢٦-١٢-٢٩ سعر المصنع ١٠٠٬٠٠٠ مواد غير منشأة ٦٥٠٠٠٫٠١ تغير البند نعم
```

## Evidence and interface

- The original sample remains 24 lines. `national.indonesia.initial_control` distinguishes it from the additional independently matched lines. `national.indonesia.periods` identifies the row, annual terms, visual or optical dispositions, references and independent reading hash. The [replay guide](indonesia-periods.md) explains the 124,289 matched ordinary periods, 594 subentry rates, 979 quota periods and 63 excluded locators.
- `national.indonesia.law` gives classification, ordinary treatment, general alternatives, a conditional pair where available, dated safeguards and the underlying pages. The [law register](indonesia-law.md) and [importer procedure checks](indonesia-customs.md) cover valuation and exceptions. The source cut-off is 29 December 2026. Later published columns remain visible without a dated comparison. Before 1 September 2023 the agreement supplies no applicable column.
- On the evidence date 9,890 lines support a conditional basic-duty illustration. They include 8,168 positive differences, 1,719 equal rates and 3 lower ordinary rates. No amount is calculated for the other 1,524 lines. These include quotas, split descriptions, MFN references, specific units and overlapping import treatments.
- `POST /api/markets/UAE-ID/compare` accepts `hs`, `on` and optional `value`. Only an available pair and explicit value produce `general_illustration`. `general_terms.control` binds the evidence edition, item and date. Use it as `edition` in `POST /api/markets/UAE-ID/materials` with `hs`, `on`, `basis`, `price_aed`, `vnm_aed` and optional boolean `all_shifted`. A changed item or date requires a fresh lookup.
- MCP `inspect_schedule` uses `corridor`, `hs_code`, `on`, optional `value` and a `materials` object. It returns `general_test` for this formula. The product-rule fields `origin_terms` and `origin_test` stay absent. Both private results remain outside `national` and `evidence.national`.

## Local verification

Run from the application root using the test environment. Set `APP` to your disposable offline loopback and use an isolated database before running the browser checks.

```powershell
python -B -X utf8 tools/check_materials.py ID
python -B -X utf8 -m pytest -q tests/test_indonesia_market.py tests/test_id_periods.py
node tests/browser/indonesia.cjs chromium
node tests/browser/indonesia.cjs firefox
node tests/browser/indonesia.cjs webkit
```

The all-line check exercises 11,414 FOB and 11,414 EXW illustrations separately from the product-rule population. The browser checks cover both languages, Arabic-Indic entry, 340-pixel layout, evidence, held amounts and clearing stale values. The API tests also use separate exporter sessions and compare the shipment before and after chat.
