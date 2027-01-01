# OriginBridge preservation ledger

The 3.2.0 shipment build adds [national shipment assessments](shipment-assessment.md) across all 20 original corridors. The earlier limits and counts below are dated checkpoints. The original data, interactive editing, planning models, gestures and public tool names are regression-tested separately from the new evidence paths. The private review also compares against `0bedf1e` and tests its upgrade and restoration.

Historical tests, developer checkpoints and recovery evidence are retained separately. The public repository contains the reviewed application, test suite and selected historical examples. Private recordings, working databases and deployment keys are excluded.

The original founder baseline is b63f6c4 (61 tracked files). The initial release and earlier deck revision remain in the bundle. The improved release 2b3cad8 (140 files) introduced early cases and reviewer editions. The WhatsApp-first local baseline b2e3f2a (167 files) connected simulated handsets, Graph messages and case decisions. The original planning model and current evidence screen are deliberately separate.

## Capability and test map at restoration

Source names refer to the cepa package. Test names are relative to tests, with test_ and .py omitted. The four handset routes belong to tools/handsets/server.py. Browser tests refer to tests/browser/*.cjs.

| Capability | Original | Later change and current implementation | Reachable path and tool | Regression coverage |
|---|---|---|---|---|
| Five shipments and editable product, materials, costs and transformations | Seeded scenarios, editable queue and editor | Improved validation and date handling retained. planning/examples and static/workspace serve the original queue. The original inputs stay unchanged, with explicit sample manufacturing flags at the demo boundary | /workspace, /api/planning/scenarios, run and resolve-origin | restored_product, engine, hard_engine, browser/workspace |
| 20 corridors, pending six, product rules and tariff assumptions | All twenty and six watchlist entries | The narrower schedule screen is preserved alongside planning/treaties, schedules and engine. Coverage has a separate source status | /api/treaties, /api/planning/rulepacks, check_cepa_origin, inspect_schedule | all_20_cepas_statutory, statutory_gaps, published_rulings, restored_product |
| Multi-corridor radar, counterfactual switch, cost drift, declaration expiry, HS triage | Interactive model, stress controls and lifecycle | planning/lifecycle and lifecycle expose the model and screen with independent limitations | /workspace, /api/planning/drift-test, triage-hs, scan_all_cepa_corridors, stress_test_origin_drift, triage_hs_code | lifecycle, browser/workspace, restored_product |
| 20 named leads, contact details, supplier matching, least-cost substitutions, bilingual quote drafts | Supplier-specific recommendations and alternatives | suppliers, agent, sourcing and engine restore the original names and estimates, keep 20 fictional contacts separate, and require permission before contact | /api/suppliers, /api/planning/apply-swap, find_uae_suppliers, optimize_local_swap, draft_bilingual_rfq | restored_product, replacement, hard_engine, browser/workspace |
| Manufacturing eligibility, RVC, valuation alternatives and origin contradictions | Transform tests, content tests, exclusions, roll-up, conflicting declarations | Original formulae in planning/engine. The separate engine, origins, controls and economics reject weak evidence and unsupported lines | /api/run, /api/v1/check, /api/planning/run, check_cepa_origin | engine, hard_engine, statutory_gaps, material_evidence, restored_product |
| Messy notes, supported documents and cost sheets | Parse and upload | intake, documents, material_columns, material_values and workbook_input add evidence location and conflict checks and leave missing data unset | /api/parse-note, /api/upload-bom, WhatsApp attachments, /desk, /workspace | universal_intake, workbook_input, material_sources, material_values, browser/check |
| Bank and transport documents, LC checks, shipment timing | Planning document audit and estimated exposure | controls, collection and agent_runtime cover draft fields, missing evidence, delivery and production windows. Document-suggested HS refinements need confirmation | /api/check-documents, /api/cases/{case_id}/documents, audit_export_doc_pack | delivery_window, planning, material_evidence, browser/workspace |
| Early exporter planning and guided desk | Added subsequently | desk, agent_runtime and sample_terms keep early and full flows and evidence collection | /desk, /trial, /api/cases, chat | desk, planning, observer, browser/trial |
| Exporter and supplier conversations, Arabic and English, inbound and outbound WhatsApp | Signed webhook, reply attempts and case approvals | channel, graph transport and adapter restore routing, opt-in, replay handling, account isolation and current decision gates. Separate practice handsets exercise the same runtime | /, /whatsapp, /api/webhooks/whatsapp, /api/cases/chat, /workspace agent, handset port | whatsapp_transport, channel_agent, browser/handsets, browser/conversation |
| Voice, photos, real quote PDFs and forwarded replies | PDF parsing and simulator | channel_ai, channel_input, quotes, paired and agent_runtime handle untrusted evidence, expiry, follow-up and reassessment | chat, supplier phone, /api/cases/{case_id}/supplier-reply and upload-quote-pdf | supplier_wording, material_evidence, channel_agent, browser/handsets |
| Deadline monitoring, escalation, rescue, nudge and alternative supplier | Late offer, missing declaration, escalation and approval | agent_runtime, channel_policy, channel_worker, channel_store, recovery. Practice quotes use fictional parties. Named suppliers require a genuine or explicitly user-supplied response, with no invented endorsements | chat, /desk, handset lab, approve-outreach, nudge, confirm-evidence and approve-pack | agent_runtime, replacement, channel_agent, delivery_window, whatsapp_transport |
| Signed case dossiers, QR, private reviewer copies, signed returns, version differences | Bilingual pack, signed record, QR, audit response | pdf_pack, receipt, reviewer and case_store retain immutable editions and scoped evidence. Public verification exposes integrity only | /verify/{case_id}, /reviewer, /api/cases/{case_id}/pdf, bundle, reviewer, corrections and respond | agent_runtime, reviewer, browser/handoff, browser/handsets |
| Standalone MCP draft signing and independent verification | OpenOrigin 0.1, tools and resource URIs | mcp_server and planning/drafts restore signing with independent key, named reviewer, computed content and scope checks. receipt and tools/verify_origin_receipt accept 0.1 and 0.2 | /mcp, /api/mcp, /workspace, sign_openorigin_dossier, verify_openorigin_receipt, /api/planning/audit-vault | mcp_and_v2, restored_product, browser/workspace |
| Original benchmark suites, published cases and evidence | Two benchmark generators, saved results and published rulings | Exact originals in history/b63f6c4 and founder archive. Original tests replay separately. No paid benchmark generation. Current validation uses reference_checks | /workspace saved comparison, /api/planning/benchmark and rulings, /api/v1/rulings-validation, tools/replay_founder.py | published_rulings, original 65 tests, browser/workspace |
| Original and improved decks, demonstrations and assets | Deck, teleprompter, collateral and two recordings | Both recordings in the private archive. Historical deck and materials in history/b63f6c4/submission. Improved presentation, captions, export and trial kept | /deck/, /trial, private historical assets and original checkout | public_deck, observer, browser/deck and trial |

## Audit trail

All original and newer route names were found in the restored application or its handset service. An endpoint name alone does not prove behaviour. The baseline fixtures include the original catalogue in order and 130 shipment-market observations including status, RVC, amounts, BOM and rule fingerprints, swap choices and candidate IDs. Draft receipt edits are checked by the verifier. The unchanged archived tests remain distinct from the current suite.

The initial audit found removal or narrowing of model coverage, named supplier details, the interactive planner, draft signing and phone-based workflows. The remedies and tests are listed above. Historical claims are retained with their context. The current workflow does not represent a modelled pass as a verified entitlement. Production interoperability, legal validation of each national schedule and real supplier performance cannot be inferred from a local exercise.

## Active mandate

Keep a durable record of each subsequent capability, cross-channel integration, evidence, new tests and outstanding external dependency. Do not alter the preservation package or publish from the local development worktree.

## Second comparison after the first restoration

The release archives are the source of `tests/fixtures/interface-history.json`. The fixture contains no offers, contacts, recordings or credentials. The integrity and structural tripwires in `test_interface_history.py` compare three distinct snapshots. Counts are per surface. Some identifiers and routes overlap.

| Frozen source | Application routes | Lab routes | App control IDs | Presentation control IDs | Lab control IDs | Module-level Python definitions in cepa |
|---|---:|---:|---:|---:|---:|---:|
| Founder b63f6c4 | 42 | 0 | 81 | 33 | 0 | 116 |
| Improved 2b3cad8 | 63 | 0 | 71 | 15 | 0 | 211 |
| WhatsApp b2e3f2a | 70 | 5 | 90 | 15 | 50 | 292 |

A definition here means a public callable at module scope. The last snapshot has two different `snapshot` functions. Every former HTTP method and path is still registered. Implementation moves, including the consent-aware Graph sender, are explicit in the regression fixture. Static IDs include partial dynamic prefixes. Their presence alone cannot prove that a control works. Browser checks and behavioural replays are separate.

### What this audit caught

The automatic rehearsal had the two main prices but had lost individual controls for timeout, declaration, pivot, PDF replacement and approval. A missing-declaration example also used a different price. The original deck, interactive slides and teleprompter were preserved on disk but needed a usable local route. The public teleprompter redirect from the second release stays in place. The original interfaces are directly available in the offline studio at `/presenter/` and `/presenter/deck/`. No original media is exposed by filename. See `test_presentation.py` and `browser/presentation.cjs`.

In `/workspace` open the agent, choose **Another shipment** and **Original rescue**. The same exercise starts in WhatsApp with **Original rescue** or **تجربة الإنقاذ الأصلية**. The caller can choose original inputs, attach an independent document or adjust the time and spending constraints. The engine reads the generated PDFs, compares current dates and numbers, and decides what to do. The historic scenarios are explicit practice inputs. They do not run on a live phone. The judge handset for independently supplied responses is a different interface on the same case engine.

| Input or decision | Restored result | Evidence |
|---|---|---|
| Original 12-day case | Six milestones show actual steps, skipped alternatives, elapsed time budget and replans. Log shows actor, sequence, timestamp, reason and state transition | `channel.py`, `case_activity.py`, `static/case-log.js` |
| One 48-hour reminder | One unsent rehearsal per selected supplier. Stale buttons cannot advance another request | `founder_replay.py`, `test_founder_replay.py` |
| CAPACO role, AED 124,200 in 18 days | At 12 days the next recipient needs permission. At 20 days the agent reconsiders the earlier, cheaper offer | `agent_runtime.py`, `test_founder_replay.py` |
| AED 125,500 in 10 days without origin evidence | Held. A correction travels as a distinct second document. No issuer verification implied | `founder_replay.py`, `quotes.py` |
| MPI role, AED 126,850 in 10 days | AED 8,850 extra. AED 134,150 joint sensitivity on a conditional buyer saving of AED 143,000. The manufacturer pays the premium at unchanged prices. Requires final approval | `test_founder_replay.py`, `browser/founder.cjs` |
| Original signed record | Each message points to that version's full QR seal, chamber copy, PDF and complete ZIP. Mismatched PDF rejected. Earlier links survive correction | `channel-view.js`, `browser/founder.cjs`, `browser/review-journey.cjs` |
| Uploaded quote | Manual input ends automatic replies. A PDF referencing another shipment stops progress. Edits, pauses and stale actions cannot manufacture evidence | `channel_input.py`, `channel.py`, `test_case_activity.py`, `test_founder_replay.py` |
| Delivery status | An approval only grants authority. A stored transport receipt reports the result. English and Arabic owner surfaces use the same status | `case_activity.py`, `test_case_activity.py`, `test_whatsapp_transport.py` |

The names CAPACO and MPI label historical roles. To prevent inventing endorsements or documents from real firms, rehearsal PDFs identify fictional suppliers A and B. The named directory and the user-supplied offer path remain intact. Dispatch context is separate from the quotation's delivery promise. The archived expiry is 31 December 2027. After that date the original dated evidence must fail. The continuous practice flow uses its own relative dates. The test freezes its assessment day and does not alter real clocks, signatures or retention.
