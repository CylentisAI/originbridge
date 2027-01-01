# After dispatch

Open [Actual results](http://127.0.0.1:8981/operations?tab=outcomes) for the selected shipment. In a separate demonstration diary use Studio's signed shipment, then load the exercise. This advances the diary clock and creates 13 fictional statements. The app sends the statements through the same ingestion, fact verification and accounting functions as a file upload. The exercise supplies simulated human confirmations. The correction creates new evidence and preserves the old edition.

## Work with a real case locally

* Use redacted records only. The diary holds commercially sensitive files and has a finite lifetime. Download the evidence and JSON result before expiry. Signatures on an exporter submission establish its integrity. Receipt digests link local files to decisions. Neither authenticates a broker, issuer or payment.
* Add records on the web or attach one per WhatsApp message. For instance, use “Outcome payment”, “Outcome supplier”, “Outcome import”, “Outcome assessment”, “Outcome broker” or “النتيجة إيصال الرسم”. A clear, ordinary caption such as “Here is the customs duty payment receipt” also works on a packed shipment. Conflicting captions need a decision. An unsigned case may use an explicit outcome caption. The captions route files only.
* An authorised broker system may use a revocable, single-file, time-limited bearer grant. It is scoped to this diary, shipment and document type. Use multipart field `file` on `POST /api/evidence/deposit`. Retrying identical bytes is idempotent. A grant provides no retrieval or confirmation rights. The review machine accepts loopback only. No broker or government feed is connected.
* Check the original in Actual results. Match the reference, shipment association, date, currency and one labelled source line per fact. Supply an explicit dated rate source for foreign currency. Confirm only what the document establishes. The field guide contains no transaction data. Missing totals stay blank. Illegible, combined, ambiguous or discrepant entries require clarification, often a clearer record from the issuer.
* Scanning for contradictions includes text away from selected lines in the English and Arabic transcript. The interface identifies the page and line of a detected problem. OCR can miss fine print and the screen cannot recognise every paraphrase. Read the original. Dispute or withdraw a record with a reason and supply corrected evidence. A corrected assessment must establish the final net amount. The application never infers a refund from narrative.
* From the phone try “How much did we actually save?”, “How much went to my buyer?”, “Which document supports that?”, “كم دفعنا للجمارك؟” or “How far off was our forecast?”. Each answer reads current evidence. The expanded calculation on the web opens the exact statement lines. A result edition records its forecast and source decisions. A stronger later integrity check can put an old edition on hold without rewriting its stored digest.

## Interpretation

### Matching the entry and money

The [consignment checks](../cepa/outcome_scope.py) match labelled shipment, case, finished product, destination, national item and passport version references. They compare entry identifiers and dates across customs, broker, payment and correction records. The checks include cover text and contradictory statements away from the chosen amount. A dated or forecast tariff screen, scenario printout, unsigned price change or supplier proposal cannot evidence cash or serve as the identical-entry comparator. Training statements can exercise the workflow only in the separate exercise diary. A benchmark-only tariff screen supplies no forecast amount. The actual result needs its own sources.

For a single printed foreign currency the form can suggest that unit and its source amounts, including Arabic labels and numerals. Check each line and enter the exact rate in AED per printed unit plus a named, dated source. For example, USD 500 × 3.6725 gives AED 1,836.25. This is an arithmetic example. The agent does not fetch or infer a live exchange rate. Ambiguous currency, conflicting dates or unsupported amounts need a clearer record. A confirmed payment alone establishes no relief. See the [entry and currency tests](../tests/test_outcome_entry.py).

Within one diary, an explicit bank transaction identifier, transfer reference or UTR cannot support several products or serve as both customs payment and buyer settlement. A changed statement number, date or converted amount cannot rescue the same transaction. Separate payments for the same role require a final net statement. A discrepancy in earlier booked records can suspend both affected results without changing either source. Withdraw the wrong allocation or supply a superseding record before relying on the result. The checks run on confirmation and review. Distinct owners have separate records. See [payment controls](../tests/test_outcome_payments.py).

### Measures

| Measure | Evidence and calculation |
|---|---|
| Original and revised projections | Frozen at the relevant decision, anchored to the case and available quote or signed edition. A forecast is never recorded as payment. |
| Same-entry duty reduction | Broker's ordinary-duty comparison on an identical value and entry minus net payment, after matching declared and assessed value, assessed and paid duty, dispatch, claim and grant. A denial confers no preference benefit. Other relief needs explanation. |
| Commercial duty difference | Duty on the separately documented commercial alternative minus net duty paid. The two valuations may legitimately differ. |
| Exporter margin | Settlement less production, other seller costs and seller shares of transport and duty. The gain deducts alternative margin. |
| Buyer benefit | Alternative landed cost less actual landed cost. Freight, insurance and duty borne by the seller stay out of the buyer's share. |
| Combined effect | Exporter gain plus buyer benefit. The transfer price and apportionment of shared costs cancel. Never add the same-entry comparison to this number. |
| Sourcing and UAE spend | Matched component invoice and UAE purchases against their separate commercial baselines, after dispatch and settlement. Additional purchasing is a change in spend, never added to savings. |
| Forecast accuracy | Absolute error in same-entry reduction against its original projection, averaged over closed, comparable records only. Commercial duty and combined variances use the revised projection separately. |

The fictional example produces AED 150,260 same-entry duty relief and AED 135,060 combined benefit, split between a margin increase of AED 15,300 and a buyer benefit of AED 119,760. The simulated correction reduces the combined result to AED 133,410. Those amounts describe an exercise only.

Private impact records show their individual case, edition, projection, status, unresolved items and human interventions. A pursued opportunity has an engagement, quote, submission or documented outcome. A conversion requires a closed reconciliation with positive same-entry relief. Total realised amounts use closed editions only. A filed dispute or broken source chain withholds the result across the passport, commercial history and consented industry inputs. The supplier record also checks the actual supplier and selected quote hash before comparing cost, lead days and evidence completeness. No historical outcome changes treaty law.

See [accounting](../cepa/outcome_calc.py), [source checks](../cepa/outcome_evidence.py), [chain checks](../cepa/outcome_proof.py), [journal](../cepa/outcomes.py), [API](../cepa/outcome_api.py), [replays](../tests/test_actuals.py), [conflict tests](../tests/test_outcome_scope.py), [independent calculations](independent-ops.md), [browser journey](../tests/browser/outcomes.cjs) and [aggregate permissions](industry.md).

### A bill that already qualifies

For a signed **Current materials** assessment, confirm the actual production cost, total material purchases and UAE material purchases in a production ledger. Alternatively supply the material amounts on a complete set of final invoices, one per original line, and record the whole production cost separately. Each invoice must identify its original line. A different supplier name, another line, a partial delivery or conflicting totals need review. A production total and matching line invoices corroborate a single amount. The book checks each line against the frozen bill and never infers an individual supplier rating.

For the alternative comparison give the original seller cost plus its material and UAE material components. The components explain changes in sourcing and local procurement. The calculation deducts the full production cost once. Record actual price, freight, insurance, payment, customs assessment and the independently supported duty on that same entry. The signed origin pack and a forecast supply none of these payments.

The [unchanged materials replay](../tests/test_outcome_current.py) freezes an AED 13,900 conditional combined forecast and matches AED 13,700 relief at the actual entry to an AED 13,400 combined gain. A disputed production ledger suspends the result. Its replacement lowers the combined amount by another AED 500. A closed, current book informs that product's historical spend without adding purchases to the projected savings or attributing performance to an unnamed supplier. With no usable tariff projection, actual evidence can still substantiate a separate duty difference. The forecast variance stays blank.

### A shipment without a linked offer

An exporter can submit and confirm a receipt for the original line without ever running a negotiation. That line can contribute to the documented shipment cost and a permitted aggregate. The entry has no selected supplier, no offer hash and no supplier performance effect. A suggested contact cannot inherit the purchase. Check the original bill of materials, shipment and actual issuer when named. Conflicting line, partial-delivery and wrong-issuer evidence stays on hold. If a selected offer has been withdrawn, the previous offer history prevents that case from taking the unquoted path. See [unquoted-line checks](../tests/test_line_actuals.py) and [split purchases](../tests/test_purchase_lots.py).
