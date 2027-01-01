# Test a shipment from Dubai

Open [WhatsApp](http://127.0.0.1:8996/) or [the tariff explorer](http://127.0.0.1:8996/markets). Use fictional data. The local phone simulator records messages and delivery events. It cannot order goods or transmit a filing. Switch languages in either view. The buyer and supplier have separate roles.

## Go from a question to a check

1. Send `Shipment example RS` or `مثال شحنة RS`. You can use any of the [20 market keys](shipment-coverage.md). A sample uses an explicitly named product, one material and a fixed date, even when you open it later. It does not overwrite the open case or start supplier contact.
2. In [Serbia](http://127.0.0.1:8996/markets?market=UAE-RS&hs=7610100000&date=2026-12-29), choose **Try a shipment**. The frame example has an imported input of AED 42,000 and an assumed customs value of AED 112,000. The basic-duty difference is AED 6,720 on 29 December 2026. Move the material cost to AED 90,000 and the evidence hold removes the price. Set it to AED 48,000 and change customs value to AED 213,123.45. The price becomes AED 12,787.41. Follow the source links before relying on any comparison.
3. A different market can have a different tariff suffix, import event and customs value. With a private shipment already open, try `Test shipment MY 3901109900 2027-01-11 customs AED 50000` only for goods matching that classification. **Test my shipment** lets you carry over the bill and enter new assumptions. A trial never transfers a verified national suffix or proof to a different country. A six-digit heading can help you find the right line.
4. To change a saved assessment, edit the shipment itself and run the check again. The commercial authority, current evidence and signed copies keep separate version histories. A different input can invalidate a previous quote or attestation.

## Start before the shipping papers arrive

Use the [planning workbook](http://127.0.0.1:8996/static/OriginBridge-planning.xlsx) for a first bill or the [shipment workbook](http://127.0.0.1:8996/static/OriginBridge-shipment.xlsx) for document checks. Keep codes as text, especially leading zeros, the New Zealand statistical key with its letter, the Israeli check character and a Costa Rican declaration item. Check the market, importing member, manufacture, cost, quantity, unit, Incoterm, shipment date and expected customs entry. Record the customs value separately. A FOB price alone cannot establish a customs base. Weight-based rules also need the required weights. Use the original currencies and valuation rules when preparing the AED inputs.

Send a sheet, a question and a commercial objective in chat. Check the extracted fields, production process and contested inputs. An unsupported national suffix, unverified material or missing denominator should lead to a specific question. A positive materials result alone cannot settle consignment conditions, non-qualifying operations, proof validity, safeguards, quota access or customs acceptance. The [founder workbench](http://127.0.0.1:8996/workspace) remains available for the original comparative simulations.

## Inspect the decision

| Evidence returned by the national reader | What can be used |
| --- | --- |
| `full` | A conditional origin route and a duty comparison supported on the indicated basis and date, after all input gates pass. Read the basis and any condition attached to the rate. |
| `benchmark` | An origin route and a historical or treaty comparison. Refresh the ordinary duty before making a commercial commitment. |
| `forecast` | A conditional planning scenario that carries a stated assumption into a later period. Confirm the operative rate, stage and rule at import. |
| `origin_only` | A production test can be performed. The missing duty basis is unknown, including for an eligible bill. |
| `held` | Resolve the exact code, destination, rule, restriction or other named condition before proceeding. |

`shipment_scope` describes the line’s capacity. `status` describes the actual bill. A dated line can still yield a hold. A permitted forecast can never supply direct evidence of a payment. Check where the lower ordinary rate, a zero difference, or a genuinely missing price explains the result. The programme uses the expected import date first, then dispatch, assessment and finally the current Dubai business day. Choose the actual entry date for a decision. Scenario carry-forwards from the 29 December 2026 control are bounded by 31 December 2027, with shorter market restrictions and published calendars taking precedence. The six separate watchlist entries cannot be selected as active national treatments.

## Two ways to obtain a private signed record

**Existing materials.** When the current bill qualifies without an RFQ or substitution and the supporting records are ready, inspect the originals. In chat reply `CHECKED <code> 4 MAT-27` or `تحققت <الرمز> ٤ ملف المواد`. Use the actual page and document reference. Read back the evidence citation and approve the fresh challenge with `APPROVE BILL <code>` or `اعتماد المواد <الرمز>`. Follow the current prompt after a correction. Voice or uploaded text cannot approve a version. The exporter can also inspect and approve the same bill in the desk. The server checks the owner, current bill, evidence, dates, rule edition and pending reviewer questions.

**Replacement materials.** Where a change could help, review the [scope of supplier authority](negotiation.md), approve the allowed recipients and terms, and inspect the evidence on each selected lot. Contact, negotiation, commercial acceptance and signing are distinct decisions. Incomplete, changed, withdrawn or contradictory offers require fresh evaluation. Inspect the updated shipment and the revised proposal before giving any final approval.

The agent must ask about an exceptional operation if the rule depends on one. For affected chemical chapters, inspect the plant record and answer the exact process question. For example, `PROCESS OTHER 7 REC-16` identifies a page where the reason for the change is documented. This is a personal assertion by the authorised exporter. The agent cannot convert an uploaded claim into one automatically.

Use the [review and correction room](review.md) to challenge a particular input. A question alone leaves the active shipment and supplier withdrawal route intact. Starting a correction creates a successor and retires incompatible authority. Download and verify both editions using the [standalone verifier](../tools/verify_origin_receipt.py) and a separately trusted public key. A successful check establishes integrity under that key. It cannot validate a supplier’s statement or grant customs preference.

## How to reproduce the register

Run `python -m tools.build_market_directory` to compare the public discovery snapshot with all 20 underlying readers. Rebuild with `--write` only when changing the reviewed evidence, check each difference and pin the printed digest in `cepa/markets.py`. A missing, damaged or mismatched entry falls back to the reader. Private checks and line decisions always use primary readers.

For a dated export, use `python tools/report_coverage.py <empty-output-folder> --day 2026-12-29`. The per-market compressed CSV files preserve national strings and separate legal flags. The report includes independent controls for the declaration indexes. Repeat for the entry date being assessed, including a new-year boundary. Protect trial data and release only the public schedule evidence.
