# The WhatsApp sourcing agent

## Try the browser demo

Start a fictional shipment with **Demo serum** in the [exporter chat](https://originbridge-web-production.up.railway.app/) or [Arabic chat](https://originbridge-web-production.up.railway.app/?lang=ar). The server processes chat and attachments. Use redacted copies only. Supplier replies are simulated. The [two-phone test](#running-a-separate-development-checkout) is a separate local exercise.

For private trials, try `Shipment example MY`, `مثال شحنة JO`, `Test shipment MY 3901109900 2027-01-11 customs AED 50000` or the [cost sheet and evidence controls](shipment-assessment.md). To continue a real case in the private journal, use a redacted exercise copy and confirm every field requested by the agent. No supplier can grant the exporter’s authority.

### Running a separate development checkout

The browser chat opens at `/` or `/whatsapp`. The analyst desk is at `/desk`. The [supplier negotiation exercise](negotiation.md) uses an isolated workspace with independently controlled fictional supplier phones. The older two-phone transport test runs in a separate loopback process. Both exercises work without a Meta account. Use only fictional or redacted inputs.

From the project root with Python 3.11, install the pinned test dependencies once. Start the two commands in separate terminals in the same environment.

```sh
python -m pip install -r requirements-test.txt
python tools/launch.py --port 8981 --no-browser
# Second terminal
python -m tools.handsets.server
```

* [Exporter chat](http://127.0.0.1:8981/) · [Arabic](http://127.0.0.1:8981/?lang=ar) · [Shipment desk](http://127.0.0.1:8981/desk)
* [Two-way test](http://127.0.0.1:8982/) · [Open a file from this test](http://127.0.0.1:8982/reviewer)

Set `ORIGINBRIDGE_LOCAL_HANDSETS=1` in the local exporter service to add the second link to the scenarios and conversation menus. Always open the corresponding reviewer for that process. The default signing keys are ephemeral and independent.

### Follow the shipment

Send **Demo serum** to start before shipping papers arrive. Approve the request to A. Leave the server running and close the page if desired. The agent reads a simulated quotation valid for seven days with delivery in eighteen. It compares the 12-day window and asks before approaching B. B's first declaration expires too early. The simulator produces a replacement and the missing shipping records. The agent recomputes eligibility, timing and cost, then waits for a separate decision to seal.

In the [two-way test](http://127.0.0.1:8982/), you control the supplier. The two sides exchange real messages and documents inside a test transport. The lab signs inbound test events, posts them to `/api/webhooks/whatsapp` and processes the app's outbox. The transport stores data in memory and generates delivery callbacks. No network calls go to Meta. The trace includes the simulated opt-ins and the actual application responses. Each new test isolates the case. The test view expires after an hour.

1. Approve a recipient on the exporter side. On the supplier phone change the total, days, or declaration and reply with a generated PDF, an independently written PDF or typed terms.
2. To see a different path, let A offer nine days instead of eighteen. To test evidence recovery, send an expired declaration. An approved request covers a single reminder or correction, with no authority to switch recipient.
3. On the exporter phone, obtain the file and inspect the sample declaration, quantity and specification before recording a rehearsal check. The test file is fictional. No issuer or supplier identity is verified.
4. Acknowledge the exporter cost to generate the PDF. Keep it private. Request **Chamber copy** for invoice review or **Origin copy** for the separate origin review. The files are returned to the exporter only.
5. Save the limited copy and open it in the local reviewer. Pick a field and save the request. Attach it back in the exporter chat. The agent checks case, version, scope and the signed copy reference. The reviewer’s identity still needs separate verification. Confirm reopening, supply the requested values and pages, check them, then decide whether to seal v2. The previous edition stays intact.

### Try it with your own fictional figures

Open **New test** in the two-phone preview. Select **Start with my own fictional costs** and choose the shipment window. Use the exporter paperclip to download or attach the planning workbook, or paste a cost breakdown in the conversation. The agent asks for missing facts. It sends no request until the exporter approves one supplier.

On the supplier side choose **Attach PDF** for a searchable offer up to 2 MB. Use one delivered total in AED, calendar days to delivery, and a signed test declaration with an expiry date. Use synthetic evidence. When the exporter retrieves the file, the review asks for an evidence reference. A revised workbook that adds weights triggers a new check. The original offer is retained. Ask for **Activity** to inspect what went to the test recipients. **Status** after sealing does not resend the private PDF. Use **Pack** to request the file again.

Custom two-phone tests are confined to the offline process. The provider sandbox prepares user-supplied shipments for manual forwarding. Only the fictional sample supports automatic test handset routing in that sandbox. The two-phone interface uses a separate temporary SQLite database per exercise. Its transport holds files in memory. The interface closes access after one hour. The temporary directory is removed on a clean shutdown.

For an unscripted negotiation, use the isolated exercise workspace and [Supplier talks](negotiation.md). Open **Demo negotiation** from chat, describe the shipment and extra spending limit, and attach the planning workbook. Inspect the proposed supplier list, specification, timing, permitted tactics and private limits before authorising the local requests. Each supplier receives a separate guest link. A guest has no exporter authority. A forwarded reply, photo or file never authorises a decision.

### What can change the plan

| Send this | What happens |
| --- | --- |
| `Demo serum 5 days` | Stops without a supplier and tests the smallest feasible extension. |
| `Demo serum quiet` | Demonstrates one follow-up on an accelerated test clock. |
| `Demo serum manual` | Uses your own forwarded text or PDF. There is no automatic supplier response. |
| `New shipment` | Starts from your facts. A deadline, redacted costs, origin and manufacturing evidence can arrive in separate messages. |
| `Compare B and C` | Shows available prices and lead times. Received offers take precedence over estimates. |
| `12 days total. 3 days for production. Max AED 9,000 extra. What can we do?` | Tests time and cost alternatives against the available credit and evidence. Your case stays unchanged. |
| `Set deadline to 9 days`, `Reserve 3 days` | Each changes one constraint. The original shipping date and earlier credit expiry remain binding. |
| `Skip A`, `Set limit AED 9000`, `Reset sourcing` | Decline the current unapproved option, cap additional cost, or remove exclusions and budget. |
| `Status`, `Activity`, `Pause`, `Resume` | Review the current decision, check delivery evidence, or suspend and resume a case. A pause cannot recall an already dispatched message. |
| `Buyer draft` | Draft a cost-sharing request. No buyer is messaged. |
| `Shipments`, `Open <reference>`, `English`, `العربية` | Find another case belonging to this sender or switch reply language. |

[Planning workbook](../cepa/static/OriginBridge-planning.xlsx) · [Workbook with shipment fields](../cepa/static/OriginBridge-shipment.xlsx). Use an updated workbook for the same shipment to supply new shipping fields. A change to costing or destination requires a separate assessment. A quantity change requires a fresh human check. Optional local OCR accepts supported JPEG and PNG photos. Verify extracted figures against the source. Use a searchable quote PDF up to 2 MB and six pages. Audio and photo uploads have a 4 MB limit. [Evidence limits and operator checks](negotiation.md#evidence-retention-and-limits) cover ambiguous and unsupported inputs.

## What runs the agent

The [conversation](../cepa/channel.py) uses one stateful [case engine](../cepa/agent_runtime.py). It records an inbound event, applies a bounded tool, observes the new case and [chooses what to do next](../cepa/channel_policy.py). A [worker](../cepa/channel_worker.py) handles due work independently of the browser. SQL transactions protect case events and pending work together. An offer can change the proposed supplier. Revised constraints can make a previously reviewed offer viable again. [Recovery search](../cepa/recovery.py) tests alternative deadlines and cost limits against the same evidence before proposing a change.

The policy owns consequential actions. A local bilingual classifier routes questions. Optional [Qwen3 1.7B](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) runs on CPU through `node-llama-cpp` (tested with 3.22.5). It can select read-only checks and approved clarification topics. It cannot invent amounts, set terms, approve, sign or send. Optional `faster-whisper` uses the already cached multilingual `base` model for voice notes up to 45 seconds. Voice can start collection, ask questions or suspend supplier contact. Approvals require a current button or an exact typed response. See [.env.example](../.env.example) for the local paths. These helpers are local development options and are absent from the standard container.

The review launcher sets `ORIGINBRIDGE_WARM_LOCAL_MODEL=1` for this offline demonstration only. It warms separate exporter and supplier prompts with fixed, noncommercial text. While the model is loading, busy or unavailable, local language rules remain active. A timeout pauses fresh model attempts. Ordinary turns cannot use this path to confer authority. The camera reader processes supported images locally when configured. Low-confidence evidence still needs inspection.

Speech availability requires the configured interpreter, dependencies and cached model. Restart after changing the speech installation. The worker runs offline, drops the audio and retains any transcript as unverified input. A failed exporter recording asks for another message. A linked supplier’s unreadable voice reply holds the prior offer for clarification. Exact approvals containing additional instructions, messages marked as forwarded and speech cannot approve contact. In an approved draft round, a relayed text can be attributed only by a separate written supplier identification in the same case, immediately after the prompt and within five minutes.

Try the [unscripted conversation checks](negotiation.md#test-an-unscripted-conversation). Read-only questions can move between Arabic and English. A direct contact restriction can retire the entire negotiation, while a supplier’s personal opt-out removes that supplier from further requests. If a deadline, price or speaker is uncertain, provide the requested clarification before relying on the result.

Supplier decisions expire after 30 minutes or at the Dubai date change, whichever comes first. The approval is scoped to the sender, case, revision, selected route and terms. A casual yes, a forwarded file, an old code or a model suggestion cannot sign anything. The agent sends no purchase orders, files no customs claim and issues no certificate.

## Transport boundary

The default launcher sets offline mode and clears WhatsApp credentials. A browser cookie and WhatsApp sender are separate identities. The [private journal link](negotiation.md) requires independent confirmation on both devices and expires automatically. A demo, test phone or supplier cannot pair as an exporter. Standard cases expire after 24 hours. A private journal may retain records longer on the exporter’s explicit request. SQLite is not application-encrypted. Local deletion cannot remove a copy held on another device or by a provider.

The [transport implementation](../cepa/whatsapp_graph.py) is disabled by default. The distinct `exporter` mode requires a configured business account, authorised operator, registered supplier route and supplier consent for direct sourcing. An unregistered operator has no authority to initiate procurement traffic. [Provider setup and safety limits](negotiation.md) describe role separation, the optional generic status notification, suppression, revocation, retries and held messages. Signed synthetic callbacks, HTTP fixtures and simulated two-phone exchanges exercise the application locally. Provider registration, cloud delivery and real handset interoperability remain unverified.

An authorised provider test requires a separately configured service, an approved test business number, app secret and verify token, Graph API version and token, a monitored phone number or email in `WHATSAPP_SUPPORT_CONTACT`, `ORIGINBRIDGE_WHATSAPP_MODE=sandbox`, and an explicit `WHATSAPP_TEST_CONTACTS` JSON object. Its `exporters` array and `suppliers` dictionary contain distinct digits-only test numbers. Permitted keys are `AE-SAMPLE-A`, `AE-SAMPLE-B`, `AE-SAMPLE-C`. No credentials or example real numbers are supplied here. Graph traffic requires `CEPA_OFFLINE_ONLY=0`. External document extraction has an independent opt-in and is unnecessary. Keep the offline preview separate.

A supplier test phone opts in with `JOIN TEST A` (or B or C) and can send `STOP`. The exporter starts `Demo serum paired`. Only a direct reply to the approved request or its one follow-up is eligible for that case. The service enforces a conservative 24-hour inbound window with a safety margin and suppresses automatic retries when a send is uncertain. Read the [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy) before any provider test. The service supports no outreach list or template campaigns.

[Message adapter](../cepa/whatsapp_adapter.py) · [Meta reply buttons](https://www.postman.com/meta/whatsapp-business-platform/request/ne00kt6/send-reply-button) · [Meta media retrieval](https://www.postman.com/meta/whatsapp-business-platform/request/ptjyi84/retrieve-media-url) · [Media download](https://www.postman.com/meta/whatsapp-business-platform/request/zsq66eh/download-media) · [Documents by ID](https://www.postman.com/meta/whatsapp-business-platform/request/zjtbdpz/send-document-message-by-id) · [Delivery statuses](https://www.postman.com/meta/whatsapp-business-platform/http-request/13382743-6716a047-77e9-470c-af51-8a4f70f90ac3)

Exporter mode can route a registered WhatsApp [business-scoped user ID](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids) when the webhook omits a phone number. The address is scoped to the business and the configured participant. Distinct registered identifiers are never merged based on a display name. Verify both inbound and delivery identifiers with the approved provider before enabling the integration. Sandbox test numbers still use the digits-only format.

The reviewer attachment uses the signed JSON bytes with a plain-text filename. The local reader accepts either extension and verifies the signature. The transport follows the documented [plain-text media type](https://docs.aws.amazon.com/social-messaging/latest/userguide/supported-media-types.html). The recipient must check signer identity independently.

Read the [controlled publication guide](publication.md) for release checks, key separation, data upgrades, tested rollback and the remaining provider gates.

## Reproduce the checks

Run `python -m pytest -q` in the project root. For the browser checks install the locked dependencies under `tests/browser` with `npm ci` and the Playwright browsers. Set `APP=http://127.0.0.1:8981` in the test shell and run `node conversation.cjs` and `node handsets.cjs` from `tests/browser`. The second suite expects port 8982. Point them only at disposable local cases. The browser tests create synthetic records. There is no live provider traffic.
