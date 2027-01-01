# Customs value in the exporter conversation

From **Tariff explorer** open a code and expand **Check this code in WhatsApp**. The example is fixed so a confidential amount never enters a URL or the example. Enter the assumed customs value in the exporter conversation only if you intend to keep it in that account's chat history. Use the private web form to avoid a chat record.

- `Value test KH 85165000 2026-01-05 customs AED 100000` compares a dated general amount of AED 15,000 with an illustrative preferential amount of zero. Try 1 April 2026 to see why the benefit disappears.
- `اختبار الرسوم KH ٣٣٠٤٩٩٢٠ ٢٠٢٦-١٢-٢٩ القيمة الجمركية ١٢٣٤٥٦٫٧٨ درهم` uses a dated ordinary comparison and keeps the assumptions in the exporter's own conversation.
- `Value test IN 33049990 2026-12-29 customs AED 100000` explicitly labels the historical comparative basis. This cannot establish actual payable duty or current savings.
- `Duty test KH 24041100 2026-12-29 customs AED 100000` reports the import restriction and authority and withholds a cash result.
- `Value test ID 18069010 2026-12-29 customs AED 100000` illustrates the basic-duty difference only, with the product rule still unconfirmed.

The [comparison selector](../cepa/market_value.py) reads the national evidence for the supplied date. Where supported, the separately dated ordinary rate takes priority over the historical basis. The New Zealand point comparison and the separate printed editions keep distinct labels. A reference-only calculation never becomes a current general rate. The [replay](../tools/report_coverage.py) uses the same selector. [Tests](../tests/test_market_value.py) cover all 20 destinations, Arabic and English, boundaries, incomplete keys and private case continuity.

The words `Origin test` with price basis and non-originating inputs refer to a separate [materials calculation](material-values.md). No value test changes an offer, selects a product suffix, approves an action or posts a result. Additional charges, taxes, exemptions, production, transport and proof still need separate checks.
