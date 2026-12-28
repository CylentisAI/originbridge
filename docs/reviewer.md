# Starting early and returning a correction

This walkthrough uses the fictional Dubai-to-Mumbai serum shipment. Use invented or redacted data only. The simulator has no government account, submission channel or authority to certify goods.

## Make the sourcing decision before shipment

1. [Start planning](https://originbridge-web-production.up.railway.app/?view=plan) with no shipping documents. For a spreadsheet, import the [planning workbook](../cepa/static/OriginBridge-planning.xlsx) through **Check a shipment**. Check Shipment and Materials, including the right to seek alternatives. Leave unknown values missing.
2. In the sample, approve A’s simulated request and inspect the 18-day reply. The shipment allows 12 days. Approve B, try the expired declaration and then supply B’s replacement. The desk retains the viable offer while the documents are outstanding.
3. Enter the fields from each record as it arrives. Keep drafts marked **Draft**. Try a packing weight of 1,250 kg against the 1,240 kg declaration. The conflict pauses sourcing and release. Correct it at source and recheck. In the fictional example only, **Add sample documents** fills absent records without replacing work already entered.
4. Inspect the checklist and cost split, then approve the simulation. The clock keeps its original deadline. Changes trigger fresh checks. A different supplier requires fresh permission.

The four records here are the commercial invoice, packing list, bill of lading and letter of credit for this example. The checklist is an internal control. The count of document types is separate from checks on supplied values. Blank fields, drafts and discrepancies can leave the pack on hold even when all comparisons made so far agree. Entered values and reported issuance are self-reported. A sealed simulation can still have unanswered questions for a professional.

## Give each recipient the relevant evidence

Keep **review.pdf** and the **full ZIP** private. They include commercial assumptions, supplier costs and approvals. Check the recipient and preview the specific copy before sharing. The files still identify the shipment. Keep original documents separately.

| Recipient | What to inspect |
| --- | --- |
| **Invoice review** for non-preferential preparation | Check the exporter, invoice, declared origin, consignee, HS code, shipment references and open questions. Compare the application locally, including whether the invoice date falls after the application date. Check membership, activity and any extra supporting evidence with the authority. See [Dubai Chambers](https://www.dubaichambers.com/en/issuing-a-certificate-of-origin) and [Resolution 7 of 2024, articles 2–4](https://dlp.dubai.gov.ae/Legislation%20Reference/2024/DC%20Board%20of%20Directors%20Resolution%20No.%20%287%29%20of%202024%20Approving%20%20Issuing%20Certificates%20of%20Origin.html). |
| **Origin evidence** for preferential broker review | Review the changed input, modelled percentages, rejected declaration and replacement. Inspect page references for the generated sample PDFs. Supplied documents require checking against the originals. For India consult the [federal service](https://www.moet.gov.ae/en/w/%D8%B4%D9%87%D8%A7%D8%AF%D8%A9-%D9%85%D9%86%D8%B4%D8%A3-%D9%84%D9%84%D9%87%D9%86%D8%AF) and [UAE–India CEPA, chapter 3](https://www.moet.gov.ae/documents/20121/1347101/Final%20Agreement_UAE%20India%20CEPA.pdf#page=37). |

Use **Save copy**. A trusted HTML file works offline in a current browser with Ed25519 support. For an unexpected attachment or an environment that blocks HTML, ask for the matching JSON and open it in the [reviewer](https://originbridge-web-production.up.railway.app/reviewer). The reader checks the file locally. Compare the key fingerprint through a separate trusted channel. A valid signature establishes integrity relative to that key. It cannot establish issuer identity, verify the originals or confer eligibility.

## Work through a return

1. In **Invoice review**, select the missing invoice fields. Under **Compare with an application**, try a different consignee. Select the difference and **Save request**. The comparison values stay in the browser. The exported request identifies the copy and selected fields and includes the note you write. Keep private values out of the note. **Request as text** provides a message for an existing channel. Only the JSON can reopen a case.
2. In the original exporter session, choose **Import a correction request**. Check the sender separately. The request is unsigned. Preview the fields against the sealed copy, then explicitly open v2. Requests for another case or an earlier edition cannot reopen this one.
3. Check the original invoice. Enter the trade name, issue date, country of origin and the page for each requested field. Reconcile any discrepancy against the source. If the information was correct, cite the page. For other supporting evidence, provide the record reference and page. Confirm the response and inspect the rechecked decision before approving again.
4. Give the reviewer the new copy. It shows the previous and returned evidence for their route. The earlier seal remains independently checkable from **Earlier sealed versions** while the session lasts.

Download each private ZIP promptly. The session lasts at most 24 hours from case creation. Deletion, losing the cookie or redeployment can end access sooner. The files remain readable offline. To check the record, PDF and all four reviewer files together, use the [standalone verifier](../README.md#check-a-downloaded-record).

[Browser scenario](../tests/browser/handoff.cjs) · [Planning tests](../tests/test_planning.py) · [Review and privacy tests](../tests/test_reviewer.py)
