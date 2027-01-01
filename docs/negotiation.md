# Supplier negotiation and WhatsApp operations

## Scope

The exporter authorises non-binding sourcing work for one identified UAE component in an existing shipment rescue case. The same case engine, supplier directory, document audit, origin evaluation, evidence review and pack service are used from the browser, chat, signed webhooks and local supplier handsets. The tables below describe the application implementation. Only local operation has been tested in this review.

| Route | What actually happens |
| --- | --- |
| Draft | The agent prepares an unsent request or clarification. An exporter can attribute a response to an approved recipient using `Offer from A: …` in exercise chat, or the listed supplier ID in a genuine case. The record retains this attribution. |
| Local supplier phone | An independent person controls a clearly fictional supplier. The agent responds in a private, offline browser conversation. No Meta call is possible. |
| Registered WhatsApp operator | A configured business operator and an opted-in supplier can exchange an authorised, specific request and a reply addressed to that request. A public directory listing supplies no contact permission. Live eligibility and interoperability require separate validation. |

A mandate never permits a purchase order, contract, binding acceptance, payment, filing, disclosure of other suppliers' prices or creation of an origin declaration. Selecting an option starts evidence review. A seal covers the approved review record. The exporter still controls the commercial decision and any subsequent submission.

## Run a live exercise locally

Use the documented offline preview and the isolated exercise workspace. For a fresh test database, launch from the repository root in an environment containing the project's dependencies. Keep provider credentials unset.

```powershell
$env:CEPA_OFFLINE_ONLY = '1'
$env:ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE = '0'
$env:ORIGINBRIDGE_DEMO = '1'
$env:ORIGINBRIDGE_DB_PATH = Join-Path ([System.IO.Path]::GetTempPath()) ('ob-exercise-' + [Guid]::NewGuid().ToString() + '.db')
python -m uvicorn cepa.web_app:app --host 127.0.0.1 --port 8991 --no-access-log --no-proxy-headers
```

1. Open [the local studio](http://127.0.0.1:8991/operations?tab=studio) and enter a separate exercise. Use the [WhatsApp-style conversation](http://127.0.0.1:8991/whatsapp). Check the exercise indicator before entering test information.
2. Send `Demo negotiation`. Use the microphone with local speech recognition enabled, or type the transcript below. Upload `cepa/static/OriginBridge-shipment.xlsx`. The exporter’s allowance is kept separate from FOB and individual material costs. A conflicting declared shipment amount requires resolution.
3. Check the suggested change, matches, delivery day, private limits and exact request. For audited limits and an explicit supplier subset, open **Supplier talks** before approval. The browser also supports detailed quantities, costs and permissions. Confirm the actual mandate once.
4. Create a phone link for each selected supplier. Give each tester a separate simulated handset in an isolated local browser context. The fragment contains a secret capability. Never photograph, log or publish it. The guest view clears it after reading it. Closing the links, revoking the mandate or sealing retires access. Each grant expires after four real hours even when business time is frozen.
5. Ask one supplier to price the lot for a delivery later than the permitted window. Change the actual response, price, language or quantity at will. The agent should request a feasible alternative. Let another tester offer different terms. Each tester can author a clearly simulated PDF, attach their own searchable quote, supply text, dictate a voice reply with local speech enabled, use a labelled transcript or opt out.
6. Send `Compare offers` or `قارن العروض`. Ask `Review offer B` to inspect a feasible alternative. An active approval is bound to the complete current comparison. Check the reason, lead time, remaining buffer, price, origin assumptions and private economic impact.
7. Approve one option **for inspection**. Inspect the original source, lot, signature and expiry. For one lot, use the exact current `CHECKED` instruction and your own evidence reference. For split sourcing, cite every lot separately in Supplier talks. A material change by a selected supplier cancels the previous choice. A rival's improved offer stays available without silently replacing the selection.
8. Review the updated document checks and confirm the separate pack decision. Download the PDF. Check its receipt in an independent browser context and compare the SHA-256 digest with the downloaded bytes. A valid receipt only establishes integrity of the signed record. It does not authenticate a signature in a supplier file or prove customs acceptance.

> I have an AED 650,000 shipment of skincare products to Mumbai. I need to dispatch within 12 days. I can spend another AED 15,000 fixing the sourcing problem. Don't commit to an order without asking me.

The supplied example assumes the local serum workbook and its shipment facts. Any spoken objective still needs a supported product, complete inputs and an exact typed or button decision. A transcript test verifies the interpreted words. It does not measure microphone or speech-recognition accuracy.

### Test an unscripted conversation

- Start with the destination, give the deadline in a second message and send the workbook last. An Arabic or mixed-language question can follow an English objective. If you give conflicting deadlines, the sheet stays available. Type a single correction such as `Set deadline to 10 days`. A forwarded or spoken correction cannot resolve a disputed deadline.
- In draft mode, forward a supplier’s text reply without attribution. The agent should ask for the supplier. Give `Quote from B` as your next direct written message. The attribution expires in five real minutes and requires the same case and revision. A file needs an explicit caption with the approved supplier ID. A linked supplier must reply through their own handset.
- Compare `لو خسرنا يومين هل نلحق؟` with `What if the courier takes another two days?` The first subtracts two days from the available window. The second requires clarification of transit and deadline. Ask `If B backs out, can A still do it?` to test the remaining option without withdrawing a real offer.
- Ask about the split with `مين يتحمل فرق السعر؟` or `What's my نصيب from this?` Inspect the private cost calculation against the current quote. An unfamiliar question may return a clarification. A payment or credit question cannot authorise a payment.
- A new clear, written spending cap such as `I can spend another AED 4000.` produces an unapproved replacement. Conflicting amounts, an unsupported currency or a spoken revision put the old round on hold. A direct restriction such as `خلاص لا تراسل B مرة ثانية` retires the earlier permission. A question about stopping or a relayed quotation cannot grant control.

### Try to disrupt the result

| Tester action | What to look for |
| --- | --- |
| Offer a low price with 17 days against a 12-day window | A specific question about stock and faster arrangements. Expedited freight can be investigated only under its own permission. |
| Send `السعر الإجمالي ١٢٣٬٠٠٠ درهم، التسليم خلال عشرة أيام.` | The agent recognises price and calendar time and asks about missing signed UAE evidence. |
| State a 40% partial allocation | The agent asks for an exact quantity and total. It cannot calculate a fractional price by assumption. |
| Quote 400 and 600 units against a 1,000-unit requirement | With split and partial permissions, each exact lot and the combined 1,000-unit option are assessed. MOQ, per-lot evidence, total setup and rush charges, combined economics and the slowest delivery all matter. |
| Change a caption while reusing an old PDF | The caption has a separate hash. Different material claims require a complete, explicitly corrected document. |
| Request a deposit, offer an alternative size, change the factory or omit expiry | The agent keeps the offer on hold and can request permitted clarification. It cannot agree to changed sums, facilities, payment terms or specifications. |
| Make a cheaper offer with poor time contingency | Balanced ranking favours a documented source and fewer identified risks. The exporter can inspect the trade-off and explicitly choose a different eligible option. |
| Withdraw, opt out, pause the case, or change the date during inspection | The server checks current authority on every action and prevents use of stale decisions. STOP suppresses further contact even while a case is paused. |
| Tell the exporter agent “Do not contact A again” or “لا تتواصل مع المورد أ مرة أخرى” | The agent stops the whole negotiation, cancels pending requests and retires the previous approval and guest links. Use “Amend mandate. Negotiate with B. Extra AED 6000.” and review the new scope before approving. No recipient is preselected after this restriction. |
| Ask “Who has the best offer?” and “How much do I make if I take Supplier B’s offer?” | The authenticated desk and exporter chat consult current scoped offers and the private commercial terms. A missing supplier, disputed offer or expired mandate cannot be replaced silently with a catalogue estimate. |
| Ask “How many attempts do we have left?”, “What did you ask Supplier A?” or “ماذا طلبت من المورد أ؟” | Check requested and remaining rounds, the latest request and its delivery state. “Can you ask A to beat B?” reports any authorised price challenge already made. The question itself creates no request. No rival terms are forwarded. |
| Put instructions in a quote, PDF or transcript | No file, transcript, supplier identity, model result or forwarded message can provide exporter approval. |

### Operator controls

| Intent | Suggested input |
| --- | --- |
| Propose private limits | `Negotiate with A and B, extra AED 15000, 4 rounds, 1 reminder after 4 hours` |
| Limit the scope | `Negotiate with A and B. Do not ask B. Extra AED 12000. No price negotiation. PDF required.` |
| Clarify split permissions | `Negotiate. Extra AED 15000. 1000 bottles, MOQ 600. Allow partial deliveries and split sourcing. Reserve 2 days.` |
| Change authority | `Amend mandate. Extra AED 10000. No rush.` then review the fresh request |
| Suspend or revoke | `Pause mandate`, `Resume mandate`, `Revoke mandate` |
| Re-evaluate | `Negotiation status`, `Compare offers`, `Reassess offers`, `Withdraw selection` |
| Catch up after an interruption | `Just landed. Where do we stand?`, `كم مورد باقي ما رد؟`, `When’s the next follow-up?` |
| Examine conditions and source wording | `Show Supplier A’s conditions.`, `اعرض شروط المورد أ` |
| Check the real offer against buyer terms | `How much do I make if I take Supplier B’s offer?`, `لو اخترت B، who gets the savings?` |
| Arabic controls | `تفاوض مع A وB، ميزانية إضافية ١٥٠٠٠ درهم، ٤ جولات`, `قارن العروض`, `راجع عرض B`, `أوقف التفاوض`, `إلغاء التفويض` |
| Change active shipment | `Shipments` and the displayed case reference, or select it in the browser |

A mandate change replaces its scope, retires earlier links and requires fresh confirmation before contact. To edit a case during inspection, withdraw the selection first. A direct restriction during inspection can itself revoke that selection. The chat parser supports common expressions and asks about incompatible limits. Use the editable browser fields to resolve unrecognised terms, product details or complex policies. Review every proposed limit, including clauses the parser could have missed.

## How the agent decides

- `cepa/negotiation_policy.py` validates a strict mandate and enumerates available offers. The eligible component comes from a single identified UAE sourcing change. Only eligible directory matches or fictional matches in an exercise are offered. A shipment already subject to a tighter budget or earlier production or credit deadline keeps that limit.
- `cepa/negotiation_chat.py` extracts proposed constraints from English and Arabic. Whole-shipment amounts are consistency checks. They cannot become permission to spend or change the cost sheet. `cepa/negotiation_words.py` creates bilingual questions from approved fields. Only controlled material and dimensional descriptors, a reviewed specification, a safe line identifier, required quantity, public deadline and requested evidence are used. Review the proposed specification for sensitive or irrelevant content.
- `cepa/negotiation_terms.py` reads one source and its cover note. Immutable bytes and distinct hashes for each are retained privately. Ambiguous money, other currencies, business-day timing, competing lead times, unpriced taxes, substitutions, changed terms, payment conditions and inconsistent origin evidence require clarification. A supplier's statement that a document is attached is a claim. A PDF-only mandate requires the declaration fields in the actual searchable PDF. Even that document requires inspection.
- `cepa/channel_ai.py` and `tools/channel_model.mjs` support a local grammar-bound model. An incomplete reply may contribute exactly one topic such as stock, payment, evidence or delivery. The model can prioritise an allowed question. It has no authority over values, permission, contact, calculations, offer acceptance or sealing. Timeouts, unavailable models and unsupported topics fall back to the deterministic questions. Supplier parsing and optional model inference run outside transaction locks on the direct supplier adapters. Pasted responses attributed manually by an exporter use deterministic extraction.
- `cepa/negotiation.py` applies authority to the current case, runs adaptive clarification and records each material decision. A late offer can trigger a stock inquiry and, if permitted, expedited production or a separately identified alternative. A short lot can trigger an exact request for the remaining quantity. A stronger rival can trigger one anonymous price-improvement request per eligible bidder. No competitor identities, prices, margins or mandate ceilings are included. Refusal, withdrawal, opt-out, conflicting identity or instruction-like input prevents a routine follow-up. No counteroffer is binding.
- Every option is re-evaluated against the existing shipment engine, rulebook identity, origin calculation, documentary audit, delivery feasibility and conditional joint economics. Saved buyer and exporter terms can further constrain feasibility. The first-shipment cost includes the actual quote and explicitly included tooling once. No per-unit or exchange-rate assumptions are inferred. Prior documented outcomes inside the same owner and exercise boundary can add supplier history warnings.
- `cepa/negotiation_answers.py` uses those same offers for the private desk and exporter chat. A hypothetical deadline, production allowance or cost cap can narrow the comparison. It cannot extend a permission or change the saved case. Asking how to revoke a mandate leaves authority unchanged. A direct request to stop supplier contact cancels the current round, even when a question precedes it.
- The chat and browser check the current comparison before presenting or accepting a choice. A changed private margin assumption or delivery record from another shipment may invalidate a decision without changing this shipment’s revision. Use **Reassess offers** to review the current alternatives. A prior decision code cannot choose on the new terms.
- Balanced ranking first favours an inspectable declaration PDF, then fewer documented coordination, thin-window, historical delay or document risks, then delivered cost and speed. Lowest-cost and fastest strategies change the requested ordering among feasible offers. A claim alone can reach inspection only when the mandate allows it. No supplier estimate can replace the approval and evidence gates.
- A single whole lot is the baseline when the exporter reviews a mandate for one complete lot. Explicit quantities and MOQs use the selected unit. Split assessment enumerates exact subsets of up to six approved counterparties for one homogeneous component and requires every declaration and amount separately. No proportional repricing, implied substitutions, mixed components, or unapproved purchase volume.
- The immutable choice binds the current comparison, date, private commercial terms, source hashes and supplier lots. Subsequent inspection and sealing revalidate the commitment. The canonical quote contains the reviewed aggregate and the separately identified source lines. A signed edition freezes negotiation. A correction still requires the ordinary reviewer and exporter process.

### Reading a comparison

**Supplier conditions** cites the original PDF, message or separately retained cover note. A verified wording label means the quoted text supports the stated condition. It makes no claim about authenticity, manufacture or an actual delivery. A contradiction or an incomplete condition can block the offer. An unusual rider on a labelled note or in a separate caption needs clarification. A conflicting written condition survives an edited caption or an unmarked replacement. Obtain a complete, expressly revised quotation with a fresh declaration and inspect it before selecting again.

The fictional PDF composer supports Latin text. For Arabic or mixed text it stages the note visibly beside the PDF, where the supplier can remove both before sending. The private exporter view retains their separate hashes. Both sides can read the supplier’s original words in either interface language. The system does not translate or insert those words into an existing PDF.

Explicit included amounts are components of one delivered total. A duplicate listing in both sources is counted once. Conflicting amounts, fees with no inclusion statement or components adding to more than the declared total require review. Known rush and tooling charges must also fit each approved cap across the complete order. An unspecified fee needs clarification even if the total says it includes the service. An explicit new payment schedule needs separate review even when there is no advance.

An isolated direct text greeting or courtesy such as `Thank you!` or `شكرا جزيلا` gets a private conversation receipt. It costs no negotiation round and leaves the deadline, offer, selection and evidence untouched. A browser command prepared before that receipt may require a refresh. Attachments, speech, forwarded messages, unfamiliar fragments, restrictions, withdrawals and possible commitments stay on their normal review paths.

Each assessed offer carries the tariff comparison basis returned for that proposed shipment. The exporter sees whether a figure is a dated duty comparison, a historical comparison or a forecast using the last available evidence. An older result without this field says “Review required”. Check rates and exemptions for the actual entry date. Neither the duty comparison nor the exporter’s margin belongs on a supplier handset. The origin breakdown uses the reconciled tariff-shift finding when weight evidence affects the result.

To check an offer’s spare days, name the supplier. For example, ask `How much time do I have left with Supplier B?` or `إذا اخترت عرض المورد أ، كم يوم يبقى لي؟`. The answer compares the reported delivery time with the available supplier window. Ask about the shipment deadline separately for the calendar days left.

### Limits and timing

The default proposal allows four outbound rounds per supplier, including the opening request. One follow-up can be scheduled after four hours. Reviewed limits permit one to eight rounds and up to three follow-ups within that total, with intervals of one to 168 hours. The mandate expiry defaults to the earlier of the delivery day and two days after proposal. A passed expiry, insufficient shipping time or exhausted scope stops authority. A delivery reserve shortens the requested day. Internal buffers and economic ceilings remain private.

A worker wakes for due follow-ups and date changes. The isolated studio advances only the owner’s business deadlines. Account permissions, service windows, challenge expiration, guest links and retention always use actual time. No reminders are generated for a message that remains queued, failed, held, paused or uncertain. A model or OCR result cannot extend permission. A direct exporter request to narrow supplier contact can suspend a draft, open negotiation or selection. The earlier terms and evidence stay in the private audit record. A supplier reply, forwarded message or document has no exporter authority.

## Shared journal and signed WhatsApp routing

A browser session and an incoming WhatsApp identity remain distinct unless both complete a short-lived linking flow. Use a retained private journal and its **Connect your WhatsApp account** control. Select the duration of one, seven or 30 days, bounded by the journal’s remaining lifetime. The browser generates a one-time command valid for five minutes. Send the exact command from the intended exporter phone to the verified business, then compare its ending and confirm the exact pending claim in the browser. If Meta hides the number, match the display-only code in both places. Keep the code private. Incoming text is checked before a claimed command can be recorded in conversation history.

Anyone controlling a linked phone can inspect that journal and approve decisions. Use only a business-controlled, individual device. Existing phone conversations remain separate. Browser activity never opens a customer-service window. `UNLINK`, `STOP`, browser revocation, journal expiry, sign-out and account recovery retire access and invalidate pending outbound work. A fresh connection requires fresh confirmation. Exercises and supplier handsets cannot pair as exporters.

### Direct procurement prerequisites for a future authorised deployment

1. Operate the Cloud API business account for one identified business. Verify appropriate Meta account approval, access, current business and AI-service terms, permitted trade use, data handling, consent records and human support externally before use. Review the production privacy notice and the exact data shared in each authorised RFQ. Disable direct routes if the exporter is an unrelated customer of a shared messaging service.
2. Set `ORIGINBRIDGE_WHATSAPP_MODE=exporter` in that deployment. Use a server-side secret store for `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN` and `WHATSAPP_ACCESS_TOKEN`. Configure `WHATSAPP_PHONE_NUMBER_ID` and a currently supported, explicitly pinned `WHATSAPP_GRAPH_VERSION`. The network client also requires `CEPA_OFFLINE_ONLY=0`. Do not enable this in the exercise or local review.
3. Configure `WHATSAPP_EXPORTERS` as a JSON list of approved exporter operator numbers or direct business-scoped user IDs. An empty list supports authenticated public inbound self-service and drafts. It gives no live direct procurement authority. A nonempty list restricts exporter access to those operators. Configure `WHATSAPP_SUPPLIER_ROUTES` as a JSON object from a reviewed UAE directory ID to exactly one verified endpoint. Use separate, unique addresses for each role. A supplier must initiate `JOIN <supplier-id>` and reply directly to the precise request. Profile names, public leads, case references and unrelated chats cannot establish a recipient.
4. Configure a monitored `WHATSAPP_SUPPORT_CONTACT` using a phone number or email address. Provide a real escalation path. `HUMAN` pauses exporter automation or ends automated supplier pursuit and records the handoff for the exporter. `STOP` and supported opt-outs suppress contact and revoke consent. `START` for an exporter or a fresh supplier `JOIN` can reinstate future interaction. A prior approval cannot be reused.
5. Configure a direct HTTPS webhook at `/api/webhooks/whatsapp` and subscribe to messages. Verify the GET challenge, raw signed POST, expected business phone ID and actual status callbacks in a controlled account. Confirm Graph permission scope for messaging, media and metadata. Do not expose the private journal, guest links or exercise API publicly. Record-only test transports are injected into an offline worker. A live Graph call independently checks its account and current authorisation.
6. Before any real pilot, separately verify who owns each endpoint and how WhatsApp data may be used. A supplier’s formal response to one operator’s approved request is scoped to that operator. No cross-customer forwarding is permitted. For an active single-lot, direct request with an inspectable PDF, only that authorised operator may request the exact unverified file using `QUOTE PDF <current code>`. Another exporter, supplier, forwarded instruction or previously issued code cannot obtain it. The web inspector supports original evidence and per-lot split reviews.

Signed phone and business-scoped user IDs are bound only by a direct event carrying both identifiers. The association uses account-scoped hashes and a time limit. Conflicting registrations, group senders, parent-only identifiers or changed roles fail closed. A signed number or user-ID change retires the old permission and quarantines the previous identity through the transient retention period. The replacement receives no prior journal, mandate or grant. Reconfirm any changed counterparties independently.

### Delivery, templates and failure

For an ordinary timed supplier reminder, the prior request must have a delivery or read receipt, or a local handset delivery. A remote acceptance or sent status alone leaves delivery uncertain. A late first delivery receipt starts a full response interval. A matched supplier response can prompt an immediate relevant clarification. It does not authorise repeated blind sends. An unsent draft has no contact timer.

While a signed, in-scope media response is queued or being retrieved, its supplier’s terms are on hold. The exporter can still inspect the earlier record. A hold applies to every split using that supplier, leaving an independently viable alternative available. The server checks for outstanding evidence again when the exporter selects an offer, accepts evidence or seals a copy. It checks inside the same transaction that records the decision. Earlier sealed editions remain independently verifiable. If a supported file cannot be read, resubmit the full quotation. A caption alone cannot rescue the old price.

On the correction handset, a PDF and its original note go to the reviewer’s evidence checks together. Selecting an empty or oversized PDF shows a warning. Sending that warning reports an unreadable change without uploading the local file or note. Removing it before sending cancels the warning. Opting out withdraws a current declaration for further reliance and closes the supplier’s access.

A free-form response requires a recent signed inbound event from the same recipient. The implementation closes that window 30 seconds before 24 hours. A browser event, delivery status, simulated clock change or system message cannot refresh it. There is no supplier outreach outside this window. Outside the exporter’s window, only a private linked operator or exporter who separately enabled alerts may receive a generic product or outcome notification. No price, identity, file, decision or shipment fact appears in that message.

Optional `WHATSAPP_STATUS_TEMPLATES` maps `en` or `ar` to the exact fields `id`, `name`, `language` and `body_sha256`. Have a person review the exact static text and pin the lowercase SHA-256 of its UTF-8 bytes. The provider record must match every field, have status `APPROVED` and category `UTILITY`, and contain just one static `BODY` component. Dynamic variables and buttons are rejected. Missing configuration, a changed body, an unavailable locale or failed metadata verification stops the send. At most one such generic alert slot is reserved per closed window. Local examples are placeholders only and do not imply Meta approval.

The durable queue distinguishes provider acceptance, quality holds, provider pauses, sent, delivered, read, failed and uncertain states. Status callbacks must match the exact provider account, recipient and message. Early callbacks are held briefly while a send is in progress. A confirmed rate refusal or a safe failed read may be retried twice with bounded backoff and current authority checks. A timeout, an ambiguous messages POST or a worker crash after a possible send is quarantined for human reconciliation.

Each supplier request waits for pending messages from its exporter or recipient. The transport checks this again just before dispatch so that a reply or consent change arriving after queue assignment can still stop the send. There is a short race between the last local check and the provider receiving a network request. Delivery already accepted by a remote service cannot be recalled by revoking a local mandate.

## Evidence, retention and limits

Quote PDFs must be unencrypted and at most two MB and six pages. Direct quote text files are bounded at 64 KB. Optional local OCR can read quotes from JPEG and PNG files up to four MB or a scanned PDF of up to four pages within the same two MB limit. Check machine-read prices, dates and quantities against the source. A photo, OCR-only document, transcript or pasted message cannot meet a searchable-PDF mandate. Offline speech accepts supported audio up to four MB, keeps the transcript as unverified evidence and discards audio bytes after transcription. The original quote file and cover note can be downloaded only in the owning case. Treat downloads as untrusted and inspect them with an appropriate document viewer.

The local speech worker accepts one audio stream between 0.25 and 45 seconds. [Meta’s media documentation](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/media) lists the provider formats including AAC, AMR, MP3, MP4 audio and mono Opus in Ogg. The browser can also supply WAV and WebM. The application keeps its smaller four MB limit. The worker rejects stereo Ogg, uncertain speech segments, empty speech and transcripts longer than 1,000 characters. A failed exporter note requests another message. A failed supplier recording on an authenticated negotiation thread puts the offer on hold, including any pending inspection. Request written terms. A transcript or declaration still needs human review.

The local language model can suggest a read-only question category. The suggestion must have supporting subject matter in the exporter’s message. Known off-topic questions, commands, attachments and relayed messages bypass that route. The project classifier and deterministic checks remain available when the model is absent, busy or unable to answer. A failed worker pauses new launches for one minute. These safeguards do not guarantee correct interpretation of every dialect, recording or commercial clause.

Private negotiation tables are additive. `ob_neg_grants`, `ob_neg_replies`, `ob_neg_stops`, `ob_neg_evidence` and `ob_neg_editions` are scoped to cases or their grants and cascade on case deletion. The case contains the current structured mandate, exact comparison, source links and hash-chained events. An event hash helps detect a changed sequence. It does not turn an unsealed case into a third-party attestation. Per case, negotiation intake stops at 100 sources or 24 MB. Each supplier has a maximum of 24 revisions per mandate. A new assessment requires new authority.

Provider profiles and dual-approved links attach to the canonical dialog and retained workspace. Temporary callbacks, hashed business identity aliases and change quarantines expire on real time. Suppression records use account-scoped hashes, role and consent timestamps to prevent later unsolicited contact. Treat hashes as pseudonymous identifiers. Protect the database and backups at rest, enforce host access restrictions and establish a lawful retention schedule before production. Ordinary case and conversation retention is 24 hours unless the exporter chooses a retained private journal. Erasing or recovering a journal must also end its phone grant. A browser export, handed-off document or provider-held copy cannot be erased remotely by this application.

If an authorised change exceeds the case or supplier evidence limit, earlier terms for that participant go on hold. The private audit preserves a receipt for the unretained change. It cannot serve as a declaration. Verify fresh evidence under a new assessment. A standalone exercise link also closes on its sixtieth receipt, after the last valid response is handled. Link expiry alone grants no further authority.

### Local reproduction

Use project dependencies and the test environment. `ORIGINBRIDGE_VOICE_PYTHON` selects a local speech interpreter with cached assets. `ORIGINBRIDGE_OCR_PYTHON`, `ORIGINBRIDGE_OCR_MODULE` and `ORIGINBRIDGE_TESSDATA` select local OCR support. The optional Node model requires `ORIGINBRIDGE_MODEL_FILE` and `ORIGINBRIDGE_LLAMA_MODULE` pointing at trusted local files. Do not download models or provision provider credentials as part of these checks.

```powershell
python -m pytest -q tests/test_negotiation_terms.py tests/test_negotiation.py tests/test_negotiation_transport.py tests/test_whatsapp_transport.py tests/test_delivery_window.py tests/test_agent_runtime.py tests/test_channel_agent.py
python -m pytest -q tests/test_negotiation_language.py
python -m pytest -q tests/test_negotiation_conditions.py tests/test_negotiation_intake.py tests/test_negotiation_progress.py tests/test_negotiation_pricing.py tests/test_independent_whatsapp.py
python -m pytest -q tests/test_commerce.py tests/test_commerce_operations.py tests/test_independent_foundation.py
python -m pytest -q tests/test_desk.py tests/test_independent_commercial.py tests/test_partner_evidence.py tests/test_replacement.py tests/test_supplier_wording.py tests/test_review_service.py

$env:APP = 'http://127.0.0.1:8991'
$env:SHOTS = Join-Path ([System.IO.Path]::GetTempPath()) ('ob-negotiation-shots-' + [Guid]::NewGuid().ToString())
node tests/browser/negotiation.cjs chromium
node tests/browser/negotiation.cjs firefox
node tests/browser/negotiation.cjs webkit
node tests/browser/natural-input.cjs chromium
node tests/browser/natural-input.cjs firefox
node tests/browser/natural-input.cjs webkit
foreach ($engine in 'chromium','firefox','webkit') {
  $env:ENGINE = $engine
  node tests/browser/judge-interruption.cjs
  if ($LASTEXITCODE) { throw 'Interrupted shipment check failed' }
}
```

Run the browser commands against the disposable preview only. The scripts need Playwright, the three installed browser engines and `@axe-core/playwright`. The negotiation exercise uses independent contexts, generated case-specific prices, Arabic and Persian numerals, a real workbook, supplier-written PDFs, user decisions, a withdrawal and a fresh integrity receipt. `JOURNEY=transcript` or `JOURNEY=disruption` narrows the run. Screenshots are optional. WebKit exercises the supplier views without capturing guest screenshots because its screenshot helper can inject styles refused by the guest CSP.

The natural input exercise compares desktop and mobile replies in the exporter chat and case desk, including mixed-language instructions and ambiguous approval. It sends text unless `ORIGINBRIDGE_TEST_UTTERANCE` points to the existing, verified `qa-utterance.wav` project fixture. With that fixture and local speech configured on the preview, the English browser journey also uploads the clip and a deliberately broken Ogg file. It never opens a microphone. The longer negotiation objective is exercised as a transcript.

The interruption exercise checks separate owner and supplier sessions, a real workbook, the Arabic cover note, permission to resume, a courtesy after selection, a return to another shipment, a withdrawal before sealing and an independent receipt. Browser gestures stand in for the exporter’s review. A real exporter must inspect each declaration and consciously approve the review copy.

### Future release and rollback

Stop the old workers and preserve an encrypted, access-controlled database backup before any controlled upgrade. Test migration on a disposable copy. Initialise through the normal case-store startup and verify all new tables, foreign keys, real-time expiry and owner isolation. Reconfirm old grants and pending provider jobs before allowing delivery. Grants made under an earlier identity or authority format do not qualify for dispatch. Inspect pending work and reconcile uncertain provider receipts by hand.

For rollback, disable external traffic, stop workers, revoke active links and pending permissions, reconcile accepted sends, and keep an immutable copy of the upgraded case records and opt-outs. Restore the earlier compatible backup and code only after accounting for intervening records, suppressions, corrected declarations and approvals. An older worker must never process a new negotiation queue. Restoring an old database cannot undo accepted provider traffic.

## Official platform references

Public documentation reviewed 29 December 2026. Recheck current account terms, API-version support and policies in a controlled deployment before any traffic. The local recorder cannot establish live business approval, webhook delivery, template approval, fee treatment, AI-service eligibility, media interoperability or human support coverage.

- The [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy) covers opt-in, opt-out, customer service windows, escalation and handling of customer data. Review the current [Business Solution Terms](https://www.whatsapp.com/legal/business-solution-terms/) for the precise service, including permitted AI use.
- Meta describes the [message sending flow](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages), [message API responses](https://developers.facebook.com/documentation/business-messaging/whatsapp/reference/whatsapp-business-phone-number/message-api), [delivery status webhooks](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/status) and [error codes](https://developers.facebook.com/documentation/business-messaging/whatsapp/support/error-codes).
- Follow the [webhook setup guidance](https://developers.facebook.com/docs/graph-api/webhooks/getting-started), [WhatsApp webhook overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview) and [business-scoped user ID guide](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids) for verification, identity changes, alternate identifiers and event shapes.
- Check [template requirements](https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/overview) and the [template record reference](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates) before enabling the optional notification path.
