# Shared demand and research permissions

This optional service groups a single approved component per participating business for local manufacturing research. The [independent operations checks](independent-ops.md) cover the separate private-installation controls. The local exercise uses fictional businesses in isolated study groups. It sends no invitations to suppliers or external organisations.

## What an exporter can do

1. In **Shared demand**, select a compatible component from the current product record. Select one linked shipment only when its documented outcome should contribute. Check the quantity, annual runs, unit, planned versus confirmed demand, area, capability gap, purpose and retention period.
2. Ask for a preview. Only the exact approved fields enter the study. A change to the selected source, time limit or permission requires a fresh review. Consent to research, consent to receive introduction requests and approval to disclose a contact for a particular introduction are separate decisions.
3. **Shared demand** in WhatsApp reports whether the group is available, how many requests are pending and how many approved contact releases remain active. The reply omits mailboxes, supplier prices and individual records. The private workspace shows the relevant decisions.
4. To retract one contact, use its own introduction card. To remove the contribution and dependent introductions, use **Withdraw & delete contribution** or type **Withdraw research consent** or **اسحب موافقة الدراسة**. A written, explicit study command works even when the shipment is paused or a supplier negotiation is active. It leaves those shipment and supplier permissions in place. A dedicated withdrawal does not end product monitoring.
5. Direct commands accept common polite forms and final punctuation. Questions, negated or conditional requests, forwarded quotations, voice notes, attachments and combined instructions cannot authorise a study withdrawal. Send separate instructions for other changes. Chat cannot enable participation or share contact details.

Withdrawal removes future access through the system. Someone who already saw a contact may have kept a copy. A previously issued group cannot be reconstructed minus one company. Correcting a linked actual outcome invalidates the contribution that included it. Changing the underlying product can suspend the entire group. Restoring an old quantity does not revive the old consent. A participant whose group has closed can still delete the contribution.

## Which shipment evidence can be included

Selecting a component and sharing its plan leaves each shipment outcome private. The exporter may opt in separately to the settled claim result, duty change and change in UAE purchases for one matching shipment. The app checks the linked case, signed version, original projection and current evidence digest each time it validates the contribution.

A substitution must identify the targeted input. An unchanged bill must contain exactly one direct input matching the approved component. Its frozen review identifiers, bill digest, recorded lines and closed reconciliation must agree. A whole-bill spending total covering multiple inputs, nested materials, indirect inputs or transport packing cannot support an amount for one component. The participant can still share the plan when the specification is eligible. No supplier record or price is inferred. Superseding or disputing a settled source ends the contribution that incorporated it. See the [single-input and multi-input checks](../tests/test_industry_materials.py).

## What authorised roles see

Researchers see only fixed, disjoint groups and approved ranges. Each group needs at least five distinct businesses. Smaller categories and remainders are suppressed, as are single-category breakdowns and amounts dominated by one or two enterprises. The researcher has no arbitrary filter, contact list or negotiation workspace. Annual quantities, participant-confirmed plans, one indicative shipment per business and documented outcomes have separate bases. No city-wide estimate follows from these groups.

An introductions coordinator can propose a candidate from that group's approved list. Another coordinator cannot assume ownership of that request, see its responses or duplicate it. Repeating a request from the original role is safe. A release belongs only to the specific request and role. Closing a request, ending a role, retracting permission or withdrawing participation cuts off access. A fresh proposal needs a fresh decision.

Each institution page uses an expiring role separate from exporter and reviewer sessions. Access is checked when retrieving the report, on return to the tab and periodically while visible. The page discards outdated responses. **End access** clears the local page immediately and requests server revocation. If that request cannot be confirmed, the issuer should check the role. The exporter workspace signals changes so a stale approval cannot overwrite a later decision.

## What the agreement breakdown means

Each row covers a range of participants who shared a reconciled shipment. The two outcome bands describe those same participants. One covers granted preferences. The other combines entries explicitly recorded without a claim and entries where a claim was denied. These observations can prompt an investigation into why an agreement goes unused. They cannot establish that an unclaimed shipment qualified.

The separate missing-outcome band counts participating businesses without a shared, closed result. It includes unresolved cases and businesses that chose to share plans only. Absence of a result provides no evidence of a failure to claim. Neither count represents all exporters. The service never divides independently rounded bands to present a utilisation rate.

The service withholds the breakdown unless known and missing groups each reach five. Each agreement shown must have five or more participants on each side of the outcome split. The combined unpublished remainder for each outcome must be empty or reach five as well. Showing these bands replaces counts by market, because subtracting a known denominator from its market total could single out a participant. The unconfirmed portion of demand also has to pass the concentration checks before a confirmed subtotal can be released. [Disclosure tests](../tests/test_industry_disclosure.py) check these boundaries and the effect of withdrawal on a previously authorised audience.

## Limits and retention

Contributions last at most 90 days and can end earlier with the journal. An introduction request lasts at most seven days and expires no later than its group or role. Institutional access lasts one to eight hours. A one-way identifier prevents overlapping contributions for 365 days after inclusion. Institutional access audit entries are pruned after 90 days. The private journal retains its own permission history. Time controls use wall time independently of the shipment exercise clock.

The study is a proposed service. A directory match needs a capability check. A confirmed purchasing plan is still a forecast. A receiving organisation remains responsible for access management, local retention and any downstream handling. These controls do not establish statutory compliance or institutional endorsement.

## Local checks

The [permission tests](../tests/test_industry_permissions.py) cover study withdrawal during negotiation and pause, message provenance, delayed repeats, mixed instructions, independent roles and closure affecting another participant. The [existing study tests](../tests/test_study.py) check consent, thresholds and synthetic separation. The [browser journey](../tests/browser/study.cjs) checks the live views in English and Arabic and deliberately releases a delayed report after the role has ended, to confirm that access stays closed.
