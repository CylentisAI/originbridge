# OriginBridge | Controlled publication and recovery

**Public browser demo · 3.2.0**. The hosted demonstration uses fictional shipment data, a packaged supplier catalogue, temporary storage and an ephemeral signing identity. External messaging, the exercise room, the public feed worker, private retention and institutional studies are disabled. The remaining instructions describe separate rehearsals and the additional requirements for a restricted installation.

## What has been exercised

The local drill reads a committed context, verifies its independent file inventory, starts the packaged service twice and checks 16 URLs, the PDF reader, MCP permissions, key continuity and the historical presenter boundary. The 3-table `2b3cad8`, 9-table `b2e3f2a` and 60-table `0bedf1e` snapshots run separately on fictional data. Each upgrade reaches 60 tables, verifies the previous signed pack and reviewer copies, preserves the signing identity and restarts cleanly. A second migration to the same target must fail without changing its contents. Each original database reopens against its own code after rollback.

A rulebook change leaves the original deadline and late quotation visible. The new evaluation withdraws prior authority and asks for fresh approval. The unchanged India rulebook in `0bedf1e` keeps the existing inquiry active only for the originally approved supplier. The replacement supplier still requires a new decision. These checks concern synthetic cases created in the old applications. They do not validate any production records.

The rehearsal used Python 3.11 on Windows. It exercised the packaged files, SQLite and application under test. The Docker engine was unavailable. A built Linux image, mounted production storage, proxy, live provider, real tenant identities and actual production data remain unverified.

## 1 · Freeze and reproduce

1. Record the reviewed revision, approval, scope, intended audience, maintenance interval, data owner, incident contact, backup location and previous release fingerprint. Keep the previous image, configuration, public keys and restoration instructions available. Use independent secrets for each environment.
2. Review the [preservation ledger](preservation-ledger.md), [national evidence](national-3.md) and acceptance records. Refresh date-sensitive law and valuation inputs before presenting a claim. The existing captioned recording and deck predate this build. Keep the previously published deck and silent film separate from any new recordings.
3. From a clean checkout, use an empty directory outside the checkout for every export. The final argument below is the private directory holding the preserved predecessor ZIPs. Keep those ZIPs, review evidence, test recordings, the historical presenter, private keys, optional models and databases outside the build context.

```sh
python -m pip install -r requirements-test.txt
python -m pip check
python -m pytest -q tests
python tools/release_context.py ../reviewed-candidate
python tests/release_rehearsal.py ../reviewed-candidate ../private-baselines
```

`REVISION` and `SHA256SUMS` accompany `context/`. The [exporter](../tools/release_context.py) reads committed paths. The [drill](../tests/release_rehearsal.py) rejects extra files or changed bytes. Only `context/` is a container input. Rebuild for any change. Run the [browser journeys](../tests/browser) against disposable synthetic data with messaging off.

4. On an authorised build host, resolve and record the base-image digest, dependency inventory and image digest. Inspect licenses, package advisories, secret exclusions and the signed-off media list. Build from the isolated context. Verify non-root startup, fonts, Arabic PDFs, embedded samples, file parser subprocess, memory and disk limits and writable persistent storage. Keep the evidence worker available even when model workers are absent. Run the route and review checks again inside that image before directing traffic to it.

## 2 · Configure one restricted instance

Use the [configuration inventory](../.env.example). Make outbound network denial the default at the host. Start one ASGI process with one background worker set and one persistent database on a local volume. Keep other revisions and processes off that volume. The image listens on `PORT`, default 8080. A private ingress must terminate HTTPS, restrict hosts and trusted proxy forwarding, enforce operator identity and request limits, and prevent caching and recording of sensitive requests. Verify the application sees the right HTTPS scheme and client. Do not expose the raw process port.

| Concern | Configuration and proof required |
| --- | --- |
| Offline presentation | `CEPA_OFFLINE_ONLY=1`, `ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE=0`, `ORIGINBRIDGE_DEMO=0`. Leave all provider settings, DEMO_KEY_FILE, LOCAL_PROFILE and LOCAL_HANDSETS unset. Keep the exercise room on an offline loopback machine. An internet-facing deployment cannot reproduce that room by turning on an environment switch. |
| Identity and link safety | Set `ORIGINBRIDGE_PUBLIC_URL` to the approved canonical HTTPS origin. Verify constrained hosts, same-origin writes, expiry, recovery, revocation, guest separation and account-bound webhook routing. Redact query strings, share codes, documents, headers, phone numbers and chat bodies from logs and analytics. Session and invitation secrets alone do not provide enterprise identity verification. |
| Storage and privacy | Set `ORIGINBRIDGE_DB_PATH` to a file on the approved volume. Give only the service account access to the directory and SQLite sidecars. Encrypt the disk and backups. SQLite data is unencrypted at the application layer. Check remaining disk, restore access and deletion including retained workspaces, opt-outs and backup expiry. Standard cases last 24 hours. Confirm a written retention and access policy before any longer-lived real journal. |
| Signing | Provision `ORIGINBRIDGE_SIGNING_KEY_HEX` through a secret store as the hex encoding of a 32-byte Ed25519 private key. Require `key_mode=configured`. Check the public fingerprint independently before and after a restart, retain old public keys by edition and rehearse loss and rotation. Never use the demonstration identity. Drafts have a separate ephemeral signer. A valid signature establishes integrity under a key. |
| MCP and reviewers | Restrict `/mcp` at ingress. Leave `ORIGINBRIDGE_MCP_TOKEN` unset unless a named operator requires remote draft signing. If used, give that client a high-entropy secret of at least 24 characters through a secret manager. `X-OriginBridge-Review` is a separate scoped reviewer grant. Verify invoice-only tools cannot inspect cost inputs or sign a case. No drafting permission grants a commercial action. |
| Longer retention and research | Leave `ORIGINBRIDGE_PRIVATE_INSTANCE` and `ORIGINBRIDGE_INDUSTRY` at 0 for a public trial. Private retention requires HTTPS for remote requests. A private study requires both switches at 1, verified independent business groups and separate research and introductions credentials. The [enrolment tool](../tools/study_access.py) supports `admit`, `role`, `prepare`, `history` and `revoke`. Run it only on the private installation with the selected database. Protect the one-time output. Test opt-in, small-group suppression, challenge withdrawal and coordinator isolation. |
| Language and documents | The standard image supports structured chat, workbooks and supported searchable PDFs. Offline model routing needs Node, the tested llama module and a local GGUF model. Speech needs a dedicated Python with faster-whisper and a cached multilingual model. Scan reading needs a compatible OCR interpreter, tesserocr and English and Arabic data. See [local options](whatsapp.md). Ship these only after separate packaging, resource and licensing checks. Test unavailable and ambiguous inputs. Keep external intake off. |

## 3 · Migrate without replacing the original

1. Measure the current schema, size, free space, last accepted message and outstanding queue. Freeze writes and external callbacks at the boundary. Stop all writers, workers and timer processes. Record unsettled deliveries, remaining deadlines, withdrawals, revocations and opt-outs. Take a consistent, restricted SQLite backup including committed WAL content. Verify a recovery copy with the previous service and key. Copying a live main file alone can miss transactions.
2. Work from the verified offline backup. Choose a new, empty path on protected storage. With the intended release interpreter, without transport credentials, run the [preparation tool](../tools/prepare_database.py).

```sh
python tools/prepare_database.py /private/backup/previous.sqlite /private/candidate/new.sqlite
```

3. Save its result with the cutover record. It opens the source read-only, verifies integrity and foreign keys, fingerprints previous records, uses the SQLite backup API and runs initialisation twice on the new file. It compares the new schema to a fresh reference, checks preserved contents, checkpoints the new file and records its digest. A failure or missing table stops the cutover. Isolate any partial candidate and investigate before using a fresh destination.
4. In a closed environment, point only the new revision at the new copy. Keep outbound disabled. Check sealed files byte-for-byte, private and public scopes, signed links, retention, consent and queued work. Reassess changed rules explicitly. Preserve the original edition and deadlines. A historical approval cannot renew itself. Test only with lawful, protected data. Keep real data out of the exercise room.
5. Rehearse restart and rollback. Before switching traffic, reconcile any intervening changes or repeat from a new frozen snapshot. A rehearsal digest covers the exact snapshot tested.

## 4 · Separate WhatsApp approval

No provider account was connected in this review. Configuration readiness only states whether local settings pass the checks. Confirm the [Business Messaging Policy](https://business.whatsapp.com/policy), [Business Solution Terms](https://www.whatsapp.com/legal/business-solution-terms/), supported API version, fees, escalation ownership and permitted use on the intended account. Follow the [transport instructions and primary references](negotiation.md#official-platform-references).

- Use an approved isolated test number and consenting test contacts first. Supply `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_GRAPH_VERSION` and a monitored `WHATSAPP_SUPPORT_CONTACT`. For `ORIGINBRIDGE_WHATSAPP_MODE=sandbox` provide the [disjoint test contacts](whatsapp.md#transport-boundary). The provider transport needs `CEPA_OFFLINE_ONLY=0` in that authorised instance only. Keep external document intake disabled.
- Verify `/api/webhooks/whatsapp` subscription, signature, account separation, duplicate events, direct replies, media, statuses, delayed and out-of-order callbacks, window expiry, consent, opt-out, escalation, restart and provider outage. Check both handset receipts and provider records. Reconcile uncertain sends before retrying.
- For an approved restricted exporter pilot use `ORIGINBRIDGE_WHATSAPP_MODE=exporter`, a **nonempty** `WHATSAPP_EXPORTERS` list and distinct verified `WHATSAPP_SUPPLIER_ROUTES`. An empty list permits authenticated inbound self-service. A directory entry cannot supply consent. Require fresh supplier registration and an exact exporter mandate.
- The service closes free-form delivery 30 seconds before its 24-hour window. The optional `WHATSAPP_STATUS_TEMPLATES` path is limited to a separately authorised generic status notice after checking the approved language, text and provider metadata. Test a mismatch and an absent template. Hold the message if authority is missing. Record actual delivery separately from acceptance.

## 5 · Go or hold

With the private instance running, verify `/api/health`, the expected public fingerprint, 20 suppliers, 20 corridors and `outbound=false` for the disconnected release. Check `/`, `/desk`, `/workspace`, `/markets`, `/operations`, `/protocol`, `/reviewer`, `/industry` and the approved deck. Assert private exercises and historical media stay unavailable externally. Check English and Arabic on mobile, a spreadsheet, changed offer, late supplier, rejected evidence, blocked approval, refreshed page, separate reviewer copy, offline PDF verification, dispute, withdrawn permission and an old signed edition after restart.

Record sign-off for the release, database, key, account and exact enabled features separately. Monitor failures, latency, disk growth, worker age, queue depth, missing callbacks, stuck reviews, suppression and signature verification without logging private contents. Stop on a scope leak, unexplained send, incorrect assessment, lost record, failed integrity check or mismatched identity.

## 6 · Recovery

1. Restrict ingress immediately. Disable provider egress independently, stop all workers and writes, record the event boundary, and preserve the upgraded database and sidecars, key identifiers, audit history and unprocessed callbacks.
2. **Before any post-cutover writes**, restore the previous image, configuration, key reference and its verified snapshot into an isolated location. Check signatures, owner separation and queues again before switching traffic.
3. **After any new writes**, maintain a hold until every new approval, expiry, correction, payment, dispute, opt-out, link revocation and delivery is reconciled. Preserve old and new editions and merge the required changes under review or repair forward. Never connect old workers to the new database, replay accepted sends or overwrite newer evidence. No general reverse migration is claimed.
4. Verify the restored service privately, recheck time-sensitive mandates, then obtain the release owner’s decision on resuming. Re-enable outbound only after independent reconciliation and explicit approval.

### Scope of this preparation

A deployment handling real transactions still needs an operated identity and recovery process, deployment-specific controls, load and restore objectives, an independent privacy and trade review, and a successful provider exercise for any messaging claim. The app has no inherent authority to issue a certificate, commit funds or file for preference.

## 7 · Review the delivered PDF

Keep the pinned Hangul fallback and its Open Font License together under `cepa/fonts/hangul`. The [font preparation tool](../tools/build_hangul_font.py) accepts the checked [upstream font and licence](https://github.com/google/fonts/tree/main/ofl/notosanskr) for an offline rebuild. The runtime loads the fallback only when the page uses that script. Retain the base Arabic and Latin fonts. For the target operating system, inspect a Korean tariff worksheet citation, an Arabic attestation with a date and a long rule identifier on a freshly sealed page. A signature cannot verify the readability of text. Unsupported characters are listed as Unicode code points. Inspect the original master record for exact text, diacritics, other scripts and any visually shortened labels. Recheck the signed reviewer files separately. Never rewrite a stored PDF in place.
