# Review a split purchase

One material line can cover different suppliers. Each numbered lot is a position within the selected offer of one signed edition. The calculation grant reveals each documented share of the material cost. The origin grant shows the declaration evidence without cost. The invoice and application grant does not show material lots or allow trials.

## Try it locally

1. In an isolated exercise, approve a negotiation for 1,000 units with partial and split supply enabled. Use two simulated supplier phones. Offer 600 units for AED 73,000 from A and 400 units for AED 49,000 from B. Include a current declaration with each offer.
2. Choose the combined offer, check the quantity, reference and expiry for each part, and approve the review record. Create a **Calculation review** invitation for the signed version with cost disclosure.
3. Open **Check each lot**. Identify the two entries by their recorded amounts, positions and declaration dates. Ask **What if I reject lot 2’s declaration?** or **ماذا لو رفضت إقرار الدفعة الثانية؟**. The same selector is available under **Test one assumption**. Choose one lot or the whole line explicitly.
4. Repeat for the other lot and the entire material. Each trial starts with the unchanged signed version. Compare the numerical test, held evidence and any conditional duty figure.
5. If corrections are requested, check both new supplier sources. Have the exporter sign and explicitly release the next edition to the same reviewer. Ask for each new declaration, then inspect the previous edition. A previous version cannot inherit a later source.

For the fictional serum in this example, the signed Ex-Works Build-Down calculation is AED 310,000 divided by AED 620,000. Removing the AED 73,000 declaration changes the numerical result to 38.23%. Removing the AED 49,000 declaration alone gives 42.10%. Removing both gives 30.32%. The first two exceed the modelled 35% value threshold. The loss of a required declaration still puts evidence on hold. The exercise makes no determination about actual origin or customs treatment.

## What the calculation uses

The authorised reader verifies the signed edition and its released copy first. The selected offer number and digest locate the same quote in that edition. An isolated trial requires matching participants, quantity totals, units, inspected offer hashes, declaration dates and a balanced allocation of the recorded AED amount. A corrected source must also match its supplier, lot, quantity and release fields. An entry without an original page or reference is identified as an exporter check. A correction can supply its own shared reference, page and digest.

The existing evaluator receives a detached bill of materials with the selected line separated into the signed AED amounts. It tests one change against the complete shipment. Every other lot and every other material keeps its original cost, classification and origin claim. The source edition, current quotation, approval, supplier contact permissions and reviewer decisions remain unchanged. A separate formal finding concerns the material line. The exporter controls any correction, re-signing and subsequent release.

A calculation request can specify an integer lot_number alongside line_id for a material variation. The HTTP counterfactual endpoint and the similarly named scoped MCP tool use the same validator. For example, a calculation reviewer can try this change in version 2.

~~~json
{
  "version": 2,
  "change": {
    "kind": "exclude_declaration",
    "line_id": "BOM-04",
    "lot_number": 2
  }
}
~~~

Omitting lot_number keeps the whole-line calculation. The reviewer can ask for a released correction by its exact unique reference. Only explicitly simulated handsets in an exercise support the fictional A/B labels. The release does not export supplier identities, negotiations, contacts, quantities or freight terms through the lot summary.

An ambiguous participant, unallocated price, incomplete original, contradictory release or unsupported product rule cannot justify a lot trial. The service also declines to divide a line's linked documents, subcomponents, foreign-currency inputs or weight without suitable evidence. It does not infer amounts from quantities. A question never creates an order, modifies a record or authenticates a supplier.

## Regression checks

Run the following from the repository root in the project's offline test environment.

~~~powershell
python -B -m pytest -q -p no:cacheprovider tests/test_review_lots.py tests/test_review_calculations.py tests/test_review_entities.py tests/test_review_holds.py tests/test_review_service.py tests/test_reviewer.py
~~~

The lot tests create fictional signed editions, give the two suppliers different prices and expiration dates, compare the calculations against the independent denominator, and verify that an unapproved role cannot inspect costs or run a trial.
