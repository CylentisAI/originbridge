# Reviewing and correcting a signed shipment

## Run the two-edition exercise

Use an isolated offline demonstration workspace. Open a signed shipment in `/operations?tab=review`. The [browser exercise](../tests/browser/review-journey.cjs) creates the serum example with a rejected offer, an expired declaration, a corrected quote and an exporter-approved version 1. A supplier change requires a current, eligible offer. The existing-bill exercise below covers shipments that qualify with their original inputs.

1. As exporter, preview **Calculation review** on version 1. Enter the intended reviewer and allow findings. Confirm that material costs, invoice values and the duty calculation may be shared. Create the invitation and open it locally. Protect the private link, which appears once.
2. As reviewer, select `BOM-04`. Ask why the input counted as originating, inspect the declaration, check the treaty rule and ask what would happen if its origin claim were rejected. Try `هل انتهت صلاحية إقرار المورد؟` to check the date against both the day of review and shipment. The signed check and the new trial remain separate.
3. In **Findings**, select **Supplier declaration** and dispute the check. Explain the missing evidence and confirm. The exporter sees the affected field, the reason, the impact of holding the input and the proposed request. No supplier is contacted by that decision.
4. As exporter, review the exact supplier, input and prompt. Choose manual collection or the fictional supplier handset. Confirm opening a revision. The local handset option requires the demonstration session, an exercise shipment and previously approved fictional suppliers. It sends nothing externally.
5. For a demonstration, submit the following from the handset. Adjust the reference, line and validity to match the exercise. A message reports a page. An uploaded searchable PDF supplies its own page position.

   > Signed origin declaration ref DX-204, line BOM-04, made in UAE, valid until 2028-10-12, page 2.

   > إقرار منشأ موقّع. المرجع DX-204. المادة BOM-04. صنع في الإمارات. صالح حتى 2028-10-12. صفحة 2.

6. As exporter, inspect the original response for every agreed lot. Check the actual signature, issuer, specification, quantity, origin and validity. A new response following a contradiction also requires an explicit explanation of how it was resolved. Confirming the evidence reruns the existing shipment and document checks. This leaves the original commercial offer in place.
7. Inspect the rerun. If the checks pass, confirm the agreed amount, cost and approver to sign version 2. Review the disclosure again and **Share next edition** with the existing invitation. Signing alone keeps the new edition private.
8. In the reviewer tab, **Check for updates** and compare versions. Verify both copies. To close the exact original question, choose the same check and line under **Findings**, select **No further question**, link the earlier finding and explain what changed. Both decisions remain visible. A later signature by itself never closes a finding.
9. As exporter, revoke the invitation. The server refuses new access immediately. An open tab clears its view on the next access check. Revocation cannot withdraw saved copies. Supplier access has separate stop and reissue controls.

## Review a shipment with its original inputs

The [current materials tests](../tests/test_review_current_materials.py) use a second fictional shipment to Korea. An exporter confirms the original bill, manufacturing records, reference and page. The first signed edition contains no replacement supplier, order or price quote.

1. Preview **Origin evidence** before issuing the invitation. This scope discloses all input identifiers, descriptions, countries, recorded origin checks and expiry dates. The bill's private attestation reference, supporting file names and material costs stay out of this release. **Calculation review** adds costs, document checks and valuation assumptions. The invoice/application reader receives no bill.
2. In the portable origin reader, inspect **Existing bill of materials**. In the conversational review, select a material and ask `ما الإقرار الداعم لهذا المدخل؟`. A reported check or date does not authenticate an issuer. Ask for the original through an approved channel.
3. In **Findings**, choose **Evidence for the current inputs**. Select one input or the entire bill. Include the missing evidence and why it matters. The request goes to the exporter. The system cannot open a supplier handset or accept a supplier response against this check.
4. The exporter reopens the exact version, checks the originals and records a shareable bill reference and page. Keep private notes and prices out of these fields. This answer describes the bill as a whole, even when the question identifies a specific input.
5. Review the recalculated screen, dates, bill hash and evidence hash. Confirm the original records and sign separately. The approval must use the same bill reference and page as the correction. A stale version, mismatched hash or changed reference stops the signature. A correction to another check, such as evidence of production, still needs a private bill attestation.
6. Release the revised edition only after an explicit permission check. Compare and verify both signed versions, then record the follow-up against the matching finding. An attested reference alone cannot fix an incorrect country, changed process, outdated input declaration or materially different bill. Reassess changed inputs and obtain fresh evidence before relying on them.

## Reading the result

For the signed India serum fixture with HS 33049990, the original regional value content is 50%. The threshold is 35%. With `BOM-04` disputed, the best result falls to 30%, leaving AED 31,000 short. The change in tariff subheading still passes. The screen holds the origin claim and removes the conditional buyer saving from the supported result. The AED 143,000 comparison is a modelled importer exposure. It is neither cash realised nor exporter revenue.

Changing **only** the HS of `BOM-01` to 3304.99 fails the transformation test even with the value threshold met. Replacing the FOB estimate with the recorded FOB invoice leaves the AED 650,000 basis unchanged in this fixture. A new declaration at unchanged price can therefore change the evidence and leave both the original value content and conditional economics unchanged. Compare shows these headline values first, then the individual field changes.

In a calculation release, `gross_duty_difference_aed` compares priced rates. `conditional_duty_difference_aed` also requires a passing origin screen. At unchanged prices only the recorded payer receives a party-specific conditional amount. A buyer-paid term assigns it to the buyer. DDP assigns it to the seller. An unresolved term or an older record without a recorded payer leaves both party amounts absent. The legacy `buyer_gross_aed` key stores the gross difference regardless of payer. Keep historical and forecast comparisons distinct from a current duty entitlement. Existing document controls still require a non-FOB invoice to be reconciled to FOB. [Allocation tests](../tests/test_review_duty.py) assess these alternatives privately without approving those invoices.

For a non-FOB term, ask “Has the exporter reconciled this invoice to FOB?” or “هل طابق المصدّر الفاتورة مع قيمة فوب؟”. Only a calculation grant can disclose a confirmed reconciliation and its receipt hash from that signed edition. The exporter’s private supporting reference and adjustment details stay private. If the receipt is absent, the service says so. A hypothetical change cannot inherit this approval. The reviewer still needs to check the customs valuation separately.

When an exporter opens a new edition of a non-FOB shipment, the earlier invoice check expires. For an unchanged bill, use **Review invoice and FOB**, inspect and confirm the charges, then return to Review and answer the finding. A requested replacement supplier declaration changes the evidence underlying the invoice check. Inspect and accept that declaration first if the only other outstanding check is the invoice reconciliation. The case still requires the exporter’s confirmation against the updated evidence in **Buyer terms** before signing. If you checked the invoice earlier, repeat that confirmation after the replacement. A page reference by itself cannot satisfy the declaration request.

If a supplier withdraws or corrects the new evidence before the invoice check, choose **Reopen evidence**. The previous approval and supplier access remain retired. Obtain fresh evidence for each lot, explain what changed and review the invoice only after checking the replacement. [The edition tests](../tests/test_review_invoice.py) exercise both sequences, withdrawal before the invoice check, signature controls and separate permission for the next edition.

English and Arabic labels describe familiar product formulas on screen. Unrecognised formulas retain their submitted wording. The underlying signed text, source references and digital checks remain unchanged.

The reviewer can test one assumption at a time. The model reads the signed inputs, checks the bill of materials hash, runs the installed rulebook and schedule again and reports any version differences. The signed result always comes from the archived decision. Ambiguous inputs require clarification. An unavailable rate stays unavailable. An unchanged invoice or declaration date is identified as unchanged. The invoice trial requires a specific non-draft FOB invoice with a recorded AED value and FOB shipment terms. It cannot infer a customs value, additional freight, insurance or a currency conversion.

The local English and Arabic question handler uses the evidence fields and supported operations directly. It can cite a sample declaration sentence when matched to the original demonstration PDF. It can otherwise return the released reference, page, hash, evidence time or field location when available. A missing original, page or expiry remains unknown. Full supplier messages, files and cover notes stay with the exporter. A declaration statement in a message or PDF is a claim for inspection. The software cannot authenticate a supplier signature.

The supporting material references for India are [Articles 3.1–3.2, pp. 28–30](https://www.trade.gov.ae/documents/d/guest/final_agreement_uae_india_cepa#page=28) on origin and value tests and [Articles 3.7–3.10, pp. 32–33](https://www.trade.gov.ae/documents/d/guest/final_agreement_uae_india_cepa#page=32) on cumulation, packing and indirect materials. For Australia see [DFAT Chapter 3, Arts. 3.2, 3.4–5, 3.7–8, 3.10 and 3.12](https://www.dfat.gov.au/trade/agreements/in-force/australia-uae-comprehensive-economic-partnership-agreement-cepa/australia-uae-cepa-official-text/chapter-3-rules-origin). A product-specific rule for the exported item does not by itself establish origin for its constituent materials.

The reviewer can change one assumption at a time. A request to translate an invoice between FOB and another trade term, or between currencies, needs the additional commercial facts. The reader asks for clarification before calculating in these cases, when a request contains a double negative or when it combines a denial with a new country of manufacture.

An apparently signed declaration can still be unusable. The evidence reader checks the full text, other pages and the covering note for a different production lot, contradictory place of manufacture, copied signatures, examples, cancellation or an issue in error. A conflicting record blocks release until fresh evidence has been inspected and the resolution explained. The reader cannot authenticate an issuer or recognise every misleading phrase. Check the original against the approved order. [Adversarial examples](../tests/test_review_adversarial.py) cover both languages, the supplier handset and manual review.

## Scope and sources

Use synthetic or redacted data only. The reviewer examines a private simulation. The software has no delegated authority to act as a chamber, ministry, customs service, certifier or broker. It makes no official filing or purchase.

The [existing offline reader and return workflow](reviewer.md) stays available at `/reviewer`. The additional `/review` page uses a temporary invitation issued by the exporter for specified signed editions. The [role register](../cepa/review_sources.py) and `GET /api/review/authorities` provide English and Arabic notes, source URLs and article or page references for all 20 planning corridors. References were reviewed on 29 December 2026. The register uses treaty names as published. A current certificate service and a designation in an earlier treaty are separate evidence. Verify the current notified issuer, implementation dates, proof format and importing-country process before use. No live interoperability was tested.

[Dubai Chambers](https://www.dubaichambers.com/en/issuing-a-certificate-of-origin) describes a member certificate service based on the commercial invoice and supporting records. The [UAE Ministry of Foreign Trade](https://www.trade.gov.ae/web/guest/w/issue-a-certificate-of-origin-1) describes the federal preferential and non-preferential service for locally made goods. [Dubai Customs](https://www.dubaicustoms.gov.ae/en/mobile/pages/ServiceDescription.aspx?serviceid=18) handles local declaration and clearance procedures. The importer seeks any preference with the authorities of the destination. A supplier declaration is evidence for a material. It does not replace proof for the exported product.

### UAE export direction

The links below refer to the particular instrument consulted. Page numbers count PDF sheets, including front matter. See the register for bilingual counterpart agencies, additional documents, current-designation caveats and proof routes. Status in the planning register is separate from treaty implementation or eligibility.

| Market | Destination customs and proof checks | Primary reference |
| --- | --- | --- |
| India | CBIC receives the import claim. Annex 3D names the UAE Ministry of Economy for issuance. | [Chapter 3](https://www.commerce.gov.in/files/2025-04/Chapter-3.pdf), [Annex 3D p. 60](https://www.trade.gov.ae/documents/d/guest/final_agreement_uae_india_cepa#page=60) |
| Australia | Australian Border Force. Check approved exporter status before relying on a declaration. | [Arts. 3.1 and 3.21–24](https://www.dfat.gov.au/trade/agreements/in-force/australia-uae-comprehensive-economic-partnership-agreement-cepa/australia-uae-cepa-official-text/chapter-3-rules-origin), [ABF](https://www.abf.gov.au/importing-exporting-and-manufacturing/fta/free-trade-agreements/uae) |
| Türkiye | Ministry of Trade. Use the TR–UAE proof or an authorised declaration where applicable. | [Chapter 7 pp. 44 and 55–61](https://www.trade.gov.ae/documents/d/guest/uae_turkey_cepa_eng#page=44) |
| Indonesia | Directorate General of Customs and Excise. Check IUAE domestic form and import process. | [Chapter 3 pp. 28, 39, 45](https://www.trade.gov.ae/documents/d/guest/uae_indonesia_cepa_eng#page=28), [PMK 88/2023 pp. 12, 29](https://jdih.kemenkeu.go.id/api/download/2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf#page=12) |
| South Korea | Korea Customs Service. Check authorisation or proof from the competent authority. | [Definitions and Arts. 3.19–22 pp. 3, 547, 559](https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/full_agreement_Eng.pdf#page=547) |
| Malaysia | Royal Malaysian Customs Department. MITI is the named Malaysian origin counterpart. | [Definitions pp. 2, 21](https://www.trade.gov.ae/documents/d/guest/uae_malaysia_cepa_eng#page=2), [Malaysian order pp. 6, 14–15, 98](https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perjanjian/PUA238_2025_perintah_duti_kastam_barang_di_bawah_perjanjian_perkongsian_ekonomi_komprehensifmalaysia_emiriah_arab_bersatu.pdf#page=6) |
| Vietnam | Viet Nam Customs. Check domestic acceptance of any small-value statement. | [Arts. 3.1 and 3.20–23 pp. 22, 31–33](https://www.trade.gov.ae/documents/d/guest/uae_vn_cepa#page=22) |
| Chile | National Customs Service. Wider self-certification depends on Joint Committee approval. | [Arts. 2.2, 3.1, 3.20–25 pp. 5, 15, 25–27](https://www.trade.gov.ae/documents/d/guest/uae_chile_cepa_ar-1#page=15) |
| New Zealand | New Zealand Customs Service. Distinguish designated issuers from customs. | [Definitions and Arts. 3.20–23 pp. 7, 241, 252–253](https://www.mfat.govt.nz/assets/Trade-agreements/UAE-CEPA/Full-Text-of-the-Agreement.pdf#page=241) |
| Jordan | Jordan Customs Department. Check Arabic certificate requirements. | [Chapter 7 pp. 335, 343–346](https://www.trade.gov.ae/documents/d/guest/uae-jordan-cepa#page=335) |
| Serbia | Customs Administration, Ministry of Finance. Confirm approved exporter implementation. | [Arts. 3.1 and 3.19–22 pp. 15, 26–27](https://www.trade.gov.ae/documents/d/guest/uae_serbia_cepa__arabic#page=15) |
| Mauritius | Mauritius Revenue Authority, Customs Department. | [Arts. 2.1, 3.1, 3.18–21 pp. 10, 20, 32–35](https://www.trade.gov.ae/documents/d/guest/uae_mauritius_cepa_eng#page=20) |
| Costa Rica | Servicio Nacional de Aduanas. PROCOMER is the named local origin counterpart. | [Arts. 2.1, 3.1, 3.19–22 pp. 9, 21, 31](https://www.trade.gov.ae/documents/d/guest/uae_costa_rica_cepa_eng#page=21) |
| Georgia | Revenue Service, Ministry of Finance. | [Definitions and Arts. 3.20–23 pp. 11, 23–24, 37–39](https://www.economy.ge/uploads/files/sagareo_vachroba/2024/geo_uae_cepa_geo_1_.pdf#page=23) |
| Cambodia | General Department of Customs and Excise. Check the Ministry of Commerce or notified counterpart. | [Chapter 3 pp. 17, 27–29, 35](https://www.khmersme.gov.kh/wp-content/uploads/2025/01/Comprehensives-Economic-Partnership-Agreement-between-UAE-and-Cambodia_EN_.pdf#page=17) |
| Azerbaijan | State Customs Committee. The cited proof rule identifies authority-issued certificates. | [Arts. 2.1, 3.1 and 3.18–20 pp. 8, 16, 26](https://www.trade.gov.ae/documents/d/guest/uae_azerbaijan_cepa#page=16) |
| Ukraine | State Customs Service. Annex 3B is the UAE direction, EUR.1 the opposite direction. | [Arts. 3.1, 3.21–24 pp. 1242, 1251–1252](https://www.trade.gov.ae/documents/d/guest/uae-ukraine-cepa_eng_fully-executed-1#page=1242) |
| Israel | Customs Directorate of the Israel Tax Authority. | [Arts. 3.1, 3.18–20 pp. 665, 672–673](https://www.trade.gov.ae/documents/d/guest/israel_uae_cepa_eng#page=665) |
| Eurasian Economic Union | Identify the importing member state and designated bodies. The EEC exchanges notices, and the treaty does not by itself give a current UAE issuer list. | [Chapters 3 and 4 pp. 456, 464–468, 472, 487](https://eec.eaeunion.org/upload/medialibrary/55b/ql3zzje0crbhq1dftfp6kls8w5rv7pnp/EAEU_UAE-EPA-for-website.pdf#page=472) |
| DR Congo | General Directorate of Customs and Excise. The treaty names the UAE Ministry of Foreign Trade. | [Arts. 2.1, 3.1 and 3.21–25 pp. 8, 276, 285–286](https://www.trade.gov.ae/documents/d/guest/uae-drc_cepa_eng#page=276) |

## Permissions and evidence integrity

A reviewer link is a time-limited bearer credential scoped to one owner, shipment, role and specific signed editions. The name is a label. Possession of the link establishes access without proving the individual's real-world identity or designation. Never enter live credentials, personal information or confidential documents into the exercise. Production use would require institutional identity verification, lawful disclosure and retention arrangements, a trusted key distribution process and controlled document intake.

| Permission | What the invitation releases |
| --- | --- |
| Invoice & application (`chamber`) | Portable invoice and application checks including relevant transport, membership and licence references. |
| Origin evidence (`origin`) | Portable origin copy and product rule. A substitution shows the selected input and declaration history. An unchanged bill shows the reported checks and origin fields for all inputs. Material costs stay private. |
| Calculation review (`calculation`) | Origin evidence plus material lines, costs and values, selected supporting fields, duty assumptions and recalculation. Each edition needs explicit cost disclosure. |
| Allow findings | An optional, separate permission to record a private finding. It conveys no power to sign, edit an exporter record, open supplier access, submit a claim or approve a purchase. |

The exporter chooses 15 minutes, one hour, four hours or 24 hours in the interface. The API accepts 5 through 1,440 minutes. Access ends with the workspace or earlier expiry, using real time even in a simulated business clock. The browser removes the fragment from its address and keeps the credential in page memory. Reopening after a reload requires the original link. The reviewer client sends no exporter cookies. The service stores the credential digest, access counts and signed decision events. Successful command replays cannot recover previously issued private links.

On reading an edition the service verifies its archived dossier, PDF, receipt, signed portable reader and the hashes of the reader files. The original reader is preserved byte for byte. Extra origin and calculation fields are a separately signed disclosure made at read time, tied to the original reader and key fingerprints. The **Signatures** view distinguishes server checks from local Web Crypto verification. To establish trust, compare the signing-key fingerprint with a reference obtained independently. An intact signature demonstrates integrity under that key. It says nothing about supplier identity, official authority or shipment eligibility.

Review events are signed and linked by the preceding event digest. The owner can export the chain. Retain the last trusted digest and expected keys separately if preservation beyond the workspace lifetime matters. A complete local database and its own keys cannot serve as independent evidence of external time, identity or non-deletion. Original receipts remain independently checkable through the existing verification routes while that case is retained. Case deletion or workspace expiry limits server-side availability.

### Remediation boundaries

* The finding is bound to the signed check, version and reader hash. Follow-up closure requires a later shared edition, the same invitation, item and line, an explicit earlier finding ID and the current signed edition. Unrelated questions remain open. If an invitation expires, issue a new one for further inspection. A new holder cannot silently close another invitation's finding.
* The owner can request updated evidence for the selected input. Only previously authorised fictional suppliers can receive a local handset. It carries a separate revocable credential and a specific evidence question. Supplier feedback discloses neither the private note nor the assessment or competing offers. Stopping one kind of access does not revoke the other.
* A searchable PDF needs a uniquely identifiable evidence page with origin and expiry. A cover note can contradict an attachment and can never repair its missing fields. Originals and covers can be downloaded through the owner session only. Message page numbers are reported, not independently extracted. Optical character recognition and signature authentication are outside this reader.
* Intake tests the selected input, date, reference, manufacturing claim, incompatible terms and explicit denials. For negotiated lots it also checks the stated quantity and unit against each supplier allocation. Omitted details still need a human check. Only the latest complete evidence for **every** authorised lot may be accepted. An earlier contradiction remains in the record and requires a written resolution. The earliest expiry limits the combined input.
* The correction keeps the original commercial quote hash and agreed terms. New prices or sourcing choices require a new commercial assessment. Other checks use the existing document field and source-reference workflow. A changed declaration cannot be accepted merely by supplying a new page pointer. Final approval, subsequent release and review closure are distinct actions. The original ten-edition limit still applies.

### When a supplier revises or withdraws evidence

If a declaration changes after a check, leave the record unsigned. In **Review**, choose **Reopen evidence**, confirm withdrawal of your check and obtain a new declaration for every affected lot. Inspect each original, explain the discrepancy, confirm the evidence, then take a separate signing decision. Reopening sends no message and restores no retired link. Opening a new handset still requires explicit approval. If the record is already signed, arrange a finding against the current edition and open the next version.

The supplier can explicitly send a correction as text or as a searchable PDF up to 2 MiB and six pages. The exporter can also report evidence manually, with PDFs up to 1,200,000 bytes within the operation's total size allowance. A staged file stays on the device until the user confirms the action. A supplier who sends an empty or oversized attachment through the handset reports only the problem. An unreadable, unsafe or oversized submission to an authenticated open request places the earlier declaration for that lot on hold. The failed attempt contributes a signed reason, time, lot reference and event metadata. Its file and cover are discarded. No download link appears for that attempt. A supplier's STOP also closes their access and holds that lot. Independent collection must respect the opt-out.

To recover, supply fresh complete evidence. Changing only the event ID or cover on a retired source does not restore it. Resolve earlier conflicts in writing. The case accepts up to 64 attempts and 20 MiB of stored evidence including covers. A further attempt at capacity records a terminal hold for the affected lot without retaining additional source bytes. The count limit requires a fresh assessment. At the byte limit a smaller valid submission can still fit if capacity remains. An unauthorised, malformed or undelivered request cannot act on another user's record. If a device never confirmed delivery, check the request in Review and report any discrepancy before signing.

Validation, acceptance and signing are ordered by the case's write transaction. A committed correction invalidates a stale approval. When acceptance commits first, the supplier route closes. Later messages on that retired route cannot change the record. Use **Reopen evidence** for a new concern before signature. Every signing path verifies the selected source bytes and covers, their signed event history, applicable declaration dates and the active quote and lot bindings. This includes later editions that reuse checked evidence. Live message-delivery receipts stay separate from the signed submission.

## HTTP and MCP use

The exporter uses the authenticated `review` tab in the existing operations API. Its read-only chat adapter reports progress in English and Arabic. Approvals remain explicit in the controls. A guest uses `GET /api/review` and the following `POST /api/review/` operations with `X-OriginBridge-Review` supplied as a private HTTP header. The same header on `POST /mcp` makes `tools/list` advertise the following additional read-only tools according to the grant. Do not put the credential in a query, tool argument or conversation. The original public tools and resources and their existing draft-signing authorisation remain separate.

| Method | Additional MCP tool | Request fields beyond integer `version` |
| --- | --- | --- |
| `evidence` | `retrieve_review_evidence` | None |
| `explain` | `explain_submission` | `question`, optional `line_id`, `language` and `compare_to` |
| `calculation` | `inspect_review_calculation` | Calculation permission required |
| `counterfactual` | `test_review_counterfactual` | Calculation permission and one `change` |
| `changes` | `review_submission_changes` | `compare_to` names the earlier shared version |
| `verify` | `verify_submission_version` | None |
| `draft` | `prepare_review_draft` | Returns an unsigned review memo limited to released fields |

For example, the following JSON-RPC call requires a calculation invitation for version 1.

```json
{
  "jsonrpc": "2.0",
  "id": "trial-1",
  "method": "tools/call",
  "params": {
    "name": "test_review_counterfactual",
    "arguments": {"version": 1, "change": {"kind": "reject_origin", "line_id": "BOM-04"}}
  }
}
```

A change contains `kind` and exactly its required inputs.

| Kind | Inputs |
| --- | --- |
| `reject_origin`, `exclude_declaration` | `line_id` |
| `declaration_expiry` | `line_id`, `expires` in YYYY-MM-DD form |
| `material_hs` | `line_id`, `hs` |
| `product_hs` | `hs` |
| `material_value` | `line_id`, `value_aed` |
| `customs_value`, `fob_value`, `ex_works_value` | `value_aed` |
| `invoice_value` | `doc_id` |

Only the web API exposes `determine`. It requires permission to record findings and a version, signed `copy_sha256`, unique `event_id`, check `item`, `decision` and `note`. Where applicable include the selected `line_id` and an explicit `responds_to` for closure. Decisions are `request_evidence`, `dispute` and `satisfied`. Different payloads cannot reuse an existing event ID.

## Reproduce the checks

Run from the repository root with the project's Python environment.

```powershell
python -m pytest -q tests/test_review_holds.py tests/test_review_service.py tests/test_review_calculations.py tests/test_reviewer.py tests/test_mcp_and_v2.py tests/test_restored_product.py
```

The HTTP tests use separate exporter, reviewer and supplier sessions. They include a contradictory supplier reply, a corrected page-two PDF with a separate cover note, refusal of stale responses, approval controls, archive verification, event signatures, role boundaries, expiry and revocation. Calculation tests cover the eight question families in both languages, ten trial types, missing evidence, negotiated quantities and damaged archives.

For the browser exercise use a fresh disposable loopback server, `ORIGINBRIDGE_DEMO=1`, `CEPA_OFFLINE_ONLY=1` and an isolated database. Set `APP` to its loopback URL. Set `SHOTS` to an existing local folder if screenshot and scan files are wanted. Install Playwright browsers and `@axe-core/playwright` in the test environment.

```powershell
node tests/browser/review-journey.cjs chromium
node tests/browser/review-journey.cjs firefox
node tests/browser/review-journey.cjs webkit
node tests/browser/review-holds.cjs chromium
node tests/browser/review-holds.cjs firefox
node tests/browser/review-holds.cjs webkit
```

Each main journey checks 22 layouts and 22 automated accessibility scans. The additional hold exercise checks six layouts and six automated scans per engine. It covers an oversized attachment, held evidence, the shipment desk and its Review links, a corrected supplier response, withdrawal of the exporter's check, a second manual hold and separate approval of a fresh v2. The tests include Arabic and English, desktop and narrow widths. The guest page retains its strict content security policy. Guest scans disable axe's optional CSS preloader. WebKit guest screenshots are skipped because the screenshot helper injects inline CSS. The layout and accessibility checks still run in WebKit. Automated checks alone cannot establish full accessibility.
