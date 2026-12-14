# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:33 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **112 person-weeks** against the SOW estimate of 95 (+17.9%).
- **Budget flag:** Plan is 17.9% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10.25 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | · | 1.5 | 1.25 | · | 14.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 2.6, 5.2 |
| DevOps engineer | mid | · | 1 | · | 1 | 10 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 7.1 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 2.75 | 2.5 | 1 | 29 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3 |
| QA engineer | mid | · | 1.5 | 1.5 | 0.25 | 15.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2, 6.3 |
| **Team FTE** | | **2** | **10.25** | **8.75** | **4.25** | **112** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Dispatcher web console changes | Frontend engineer | client owned | 2.6 |
| Procuring and installing devices and phone mounts | - | client owned | 5.3 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | third party owned | 8.2 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance | - | later phase | 7.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service (for example Azure DevOps or GitHub Actions) should the build, sign and distribute pipelines use? (blocks: DevOps engineer)
- **Load-test tool:** Which load-testing tool should be used for the 3x telematics ingest test, and does the Client have a preference? (blocks: QA engineer)
- **Navigation and maps provider:** Which map and turn-by-turn navigation provider should the driver app use? (blocks: Mobile engineer)
- **Local offline storage:** Which on-device database or storage should the app use to queue captures offline? (blocks: Mobile engineer)

## Workstreams found in the SOW

- **W1 Driver app: jobs, navigation, proof of delivery, exceptions** (Mobile engineer, M, P2, P3, P4) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first operation and conflict-safe sync** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job while the driver is offline
- **W3 English and Arabic localisation with RTL layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL)  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W5 Trakvia telematics ingest and live truck positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed
- **W6 Dispatch REST and WebSocket endpoints with documentation** (Backend engineer, S, P2, P3) · clause 2.6 · stack: REST and WebSocket endpoints  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W7 Read replicas and data dictionary for client BI** (Backend engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15, Azure (AKS, Azure Database for PostgreSQL)  
  > Orbitline provides read replicas and a data dictionary only.
- **W8 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W9 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W10 Telematics ingest load test at 3x fleet volume** (QA engineer, S, P2, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W11 CI/CD, deployment pipelines and store release** (DevOps engineer, M, P2, P4) · clause 7.1 · stack: Azure (AKS, Azure Database for PostgreSQL), Google Play and Apple App Store, CI/CD and deployment pipelines on Azure  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W12 Project management** (Delivery manager, S, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W13 Technical leadership** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone planning with unresolved decisions** [MUST] · clause 4.1

Question: DriverLink has four milestones, M1 to M4. Four decisions are still open: the CI/CD service, the load-test tool, the map and navigation provider, and the on-device storage for offline captures. How do you keep M2 (feature-complete app on internal test tracks) on track while they are open? Name the decisions you would chase first and why.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will 'work around' the open items, or does not name any of the four decisions or tie them to a milestone. | Names the open decisions but gives no owner, no needed-by point, and does not link them to M1 or M2. | Lists the four decisions, assigns each an owner (client or tech lead) and a needed-by point before the work it blocks starts, and says which milestone slips if each stays open. | Also ranks the decisions by which blocks the most workstreams, states a fallback or interim assumption for each, and sets an escalation trigger with the client contact. |

**Budget variance and change control** [MUST] · clause 4.1

Question: The computed plan is 17.9% over the SOW estimate, and the flag says to trim scope or raise a change request before kickoff. Walk us through what you do in the first week, and what you tell the client.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overrun silently or asking the team to work faster, with no client conversation. | Says to raise a change request but does not say what evidence goes in it or who approves it. | Sets out both options (trim scope or change request), states what goes in the request (the plan, the per-phase FTE, the variance), names who at Cobaltway approves it, and says it must be settled before kickoff. | Also identifies which workstreams or phases are the cost drivers, offers a priced trim option and a priced change-request option, and records the decision and its effect on M1 to M4. |

**Field pilot governance and sign-off** [MUST] · clause 4.1

Question: M3 is a pilot with 40 drivers in the Al Ain depot, signed off by the client. How do you agree the sign-off criteria, run the pilot communications, and handle a severe defect found mid-pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the pilot as 'testing with drivers' with no sign-off criteria and no defect handling. | Mentions sign-off but gives criteria that cannot be checked (for example 'drivers are happy'), or has no severity-based escalation. | Agrees written, checkable sign-off criteria with Cobaltway before the pilot starts, sets a communication routine with the depot, and defines a severity scale with who decides on a fix or rollback. | Also links criteria to the ride-along routes (including the no-signal route), sets a defect-fix turnaround target, and plans how the pilot results feed the M4 rollout decision. |

**Status reporting and risk escalation** [nice] · clause 4.1

Question: Build is the peak phase and the team grows from 2 FTE in Inception to over 10 FTE. What do you report each week, to whom, and what makes you escalate a risk instead of just logging it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic weekly update without content, audience or any escalation rule. | Lists report contents (progress, risks) but has no thresholds and no named audience. | Names the audience, the report contents tied to M2 progress, the risk-log fields (owner, impact, date), and a concrete escalation trigger such as a milestone at risk or a blocked decision past its needed-by point. | Also separates the client report from the internal one, shows how the report would reveal ramp-up problems as roles join, and explains how risks are closed out. |

Red flags: Plans to absorb the budget over-run without telling the client; Cannot name the four open technical decisions or who owns them; Treats pilot sign-off as informal or unwritten; Offers to take on work the SOW assigns to the client without a change request

### Tech lead

**End-to-end architecture for the M1 approval** [MUST] · clause 4.1

Question: In the two Inception weeks you must get an architecture and release plan approved for M1. DriverLink has a React Native app, NestJS services on Azure, and Trakvia's Kafka feed. What do you put in the architecture, and where do you expect the hardest risks?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes components as a list of technologies without data flows, interfaces or risks. | Draws app, backend and feed components but misses at least one of: offline sync, the Trakvia feed volume, or the store release path. | Covers app, backend services, the Trakvia feed ingest, live positions to dispatch, and the release path through the stores, and names offline sync with reassignment and ingest volume as the main risks. | Also records the architecture decisions with their alternatives, states the interface contracts between roles, and lists what the client must approve for M1. |

**Offline sync and reassignment conflict design review** [MUST] · clause 4.1

Question: The mobile and backend engineers each propose a rule for what happens when dispatch reassigns a job while the driver is offline and then syncs a proof of delivery. How do you decide between the proposals and make sure no record is lost or duplicated?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Picks the rule from preference, or accepts 'latest write wins' without discussing lost records. | Identifies that a conflict exists but does not define the server's response or what the driver sees. | Requires a rule that keeps the captured proof of delivery, defines the server response to a reassigned job, makes sync replays idempotent, and says how the driver is told. | Also asks for a test scenario (offline reassignment, then sync) to be written before the build, and ties the rule to the QA device tests. |

**Deciding open technical choices** [MUST] · clause 4.1

Question: The SOW leaves four choices open: map and navigation provider, on-device storage for offline captures, CI/CD service and load-test tool. How do you decide each one without delaying Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a favourite option for each without criteria or consulting the client. | Gives criteria for some choices but not all, or does not involve the client's preferences or accounts. | Sets written criteria per choice (for example offline behaviour, Android-first support, the client's existing accounts), checks the client's preference, and records the decision with a date before the dependent work starts. | Also time-boxes any proof-of-concept, states a default if the client does not respond, and notes the cost or lock-in of each choice. |

**Quality gates before M2** [nice] · clause 4.1

Question: What must be true before you will call the app feature-complete on the internal test tracks for M2? Name the gates you would enforce.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'all features done and tested' without naming gates. | Names gates such as code review and tests but not the SOW's real-device or ingest load-test requirements. | Names gates tied to the SOW: automated UI tests passing on the real Android and iOS devices, the 3x ingest load-test criteria met, and no open severity-1 defects, with who signs each off. | Also defines how gates are measured in the pipeline, who can waive one and how a waiver is recorded. |

Red flags: Defers all design decisions to individual engineers without setting contracts between them; Accepts last-write-wins for offline conflicts; Chooses technology for the open items without checking the client's preference; Proposes work on items the SOW leaves to the client

### Backend engineer

**NestJS service design on Node.js 20** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: Design the NestJS module layout on Node.js 20 for DriverLink's job assignment, reassignment and proof-of-delivery sync. Where do you put validation, and how do you make the sync endpoint safe when the app replays the same request after losing signal?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single service or controller with no module boundaries, validation or handling of repeated requests. | Splits modules sensibly but does not explain repeated requests, or validates only in the database. | Separates modules (for example jobs, assignments, proof of delivery, sync), validates input at the boundary, and makes the sync endpoint idempotent using a client-generated id that the server stores. | Also describes the error responses the app needs to tell the driver what happened, how reassigned jobs are reported back in a sync response, and how to test replays. |

**PostgreSQL 15 data model and concurrency** [MUST] · clause 2.4 · tests PostgreSQL 15

Question: Sketch the PostgreSQL 15 tables for jobs, assignments and proof-of-delivery records. Dispatch reassigns a job at the same moment the original driver's offline capture syncs. How does the database stay consistent and keep the capture?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists tables without keys or relations, or ignores the simultaneous change. | Defines keys and relations but handles the clash only by 'locking' without saying what is locked or what the outcome is. | Defines tables with keys, a unique constraint that prevents duplicate captures, an assignment history rather than overwriting, and a transaction rule with a defined outcome that keeps the capture. | Also covers indexes for the app's main queries, migration approach on live data, and how the model supports the data dictionary and read replicas. |

**Redis for live positions and short-lived data** [nice] · clause 2.4 · tests Redis

Question: Which DriverLink data would you keep in Redis, for example last-known truck positions for dispatch, and which data must never live only in Redis? What happens to the system when Redis restarts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says Redis is 'for speed' without naming data, or puts records of proof of delivery only in Redis. | Names cache data but does not say what happens on restart or how stale values are handled. | Keeps last-known positions and short-lived state in Redis with expiry, keeps durable records in PostgreSQL, and explains that the service rebuilds or tolerates an empty Redis after restart. | Also covers key design per device, expiry matched to the 30-second reporting interval, and what dispatch sees for a device that stops reporting. |

**Documented REST and WebSocket endpoints for dispatch** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: Cobaltway's in-house web team makes all dispatcher console changes and will rely on your REST and WebSocket endpoints. How do you design and document them so they can build against them without your help, and how do you handle WebSocket reconnects and later changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Offers to 'write some docs at the end' with no contract, examples or change handling. | Produces documentation for REST only, or documents endpoints without error cases or WebSocket message formats. | Provides a written contract for REST and WebSocket (requests, responses, errors, message types with examples), defines reconnect behaviour and missed-message recovery, and a versioning rule for changes. | Also gives the in-house team a test environment and example client, reviews the docs with them before M2, and defines how breaking changes are announced. |

**Read replicas and data dictionary for the client's BI team** [nice] · clause 5.2 · tests PostgreSQL 15, Azure (AKS, Azure Database for PostgreSQL)

Question: Cobaltway's data team builds its own reports from the DriverLink database, and you provide read replicas and a data dictionary only. How do you set up read-only access on Azure Database for PostgreSQL in the Client's subscription, and what goes in the data dictionary?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Offers to give the data team write or admin access, or does not describe a dictionary. | Describes a read replica but not the access controls, or a dictionary that only lists table names. | Sets up a read-only replica with a dedicated read-only role, limits access to what the data team needs, and defines a dictionary with each table and column's meaning, type, units and example values. | Also states how the dictionary is kept in step with migrations, how replica lag is explained to the data team, and how personal data fields are marked. |

Red flags: Gives the client's data team write access to the production database; Stores proof-of-delivery records only in a cache; Plans to write the endpoint documentation after delivery; Offers to build dashboards or console screens that the client's own teams own

### DevOps engineer

**Mobile build, sign and distribute pipeline** [MUST] · clause 7.1 · tests CI/CD and deployment pipelines on Azure

Question: Describe the pipeline from a merged commit to an Android and an iOS build on the internal test tracks, including signing. The CI/CD service has not been chosen yet. What do you need to know to choose it, and what would you do in the meantime?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes manual builds on a laptop, or names a service without describing stages. | Describes stages (build, sign, distribute) but not where signing credentials live, or does not address the open service choice. | Describes build, test, sign and distribute stages for both platforms, keeps signing credentials in a secret store rather than the repository, and lists selection criteria for the CI/CD service (the client's existing accounts, support for both platforms, Azure access). | Also covers build reproducibility, build numbering for the test tracks, and a way to keep pipeline definitions portable if the service choice changes. |

**Store release under the Client's developer accounts** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: Orbitline publishes the app through Google Play and the Apple App Store under Cobaltway's developer accounts. How do you get the access you need, release for M4, and roll the app out to a fleet that is about 90 percent Android?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to publish from Orbitline's own accounts or does not mention account access. | Mentions the client's accounts but gives no access request, no release steps, or no staged approach. | Requests named roles in the client's accounts with minimum permissions, lists the release steps for each store including review time, and uses a staged rollout with a way to halt it. | Also plans for review rejection, keeps the Android release first given the fleet mix, and prepares release notes and a rollback or hotfix path. |

**Backend deployment pipelines on Azure** [MUST] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL), CI/CD and deployment pipelines on Azure

Question: Deploy the NestJS services to AKS with Azure Database for PostgreSQL, all inside Cobaltway's Azure subscription. How do you structure environments, handle database migrations, and roll back a bad release?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Deploys by hand to one environment, or has no rollback plan. | Has separate environments but runs migrations manually or has a rollback that ignores the database. | Defines separate environments in the client's subscription, runs migrations as a pipeline step with a defined rollback, deploys with a health check that stops a bad release, and uses least-privilege access. | Also covers promotion with approvals, how a schema change stays compatible with the previous service version, and handover documentation for the client's IT team. |

**Credentials and access in client-owned accounts** [nice] · clause 7.1 · tests Google Play and Apple App Store, CI/CD and deployment pipelines on Azure

Question: Your pipelines need store credentials, signing material and Azure access that all belong to Cobaltway. How do you request, store, rotate and revoke them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Shares credentials in chat or stores them in the repository. | Uses a secret store but has no rotation, revocation or named owner. | Requests access in writing from a named client owner, stores secrets in a secret store with restricted access, and states how access is revoked when team members leave. | Also describes rotation, an audit trail of who used what, and a documented process for handing credentials back to the client. |

Red flags: Keeps signing keys or store credentials in source control; Plans to publish under Orbitline's own developer accounts; Picks the CI/CD service without checking the client's preference; Offers to run hosting after launch, which the SOW assigns to the client's IT team

### Integration engineer

**Reliable consumption of the Trakvia Kafka feed** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia's Kafka feed carries position and engine events from about 1,150 devices reporting every 30 seconds. How do you design the consumer so that no message is lost and duplicates or restarts do not corrupt the data? Cover offsets and ordering.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reads messages and writes them, with no mention of offsets, duplicates or restarts. | Mentions offsets or retries but not both duplicate handling and restart behaviour, or ignores ordering. | Commits offsets only after the message is safely stored, handles redelivery by de-duplicating on device id and event time, keeps ordering per device, and describes what happens on restart. | Also covers consumer group scaling, a dead-letter route for malformed messages, and lag alerts. |

**Live truck positions pipeline** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Describe how a position message becomes a live truck position that dispatch sees. Where is the latest position held, how do you detect a device that has stopped reporting, and what do you hand to the backend engineer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says positions are 'pushed to the console' with no description of storage or hand-off. | Describes a latest-position store but not stale-device detection or the interface to the backend. | Describes latest-position storage per device, flags a device silent beyond a threshold based on the 30-second interval, handles out-of-order messages, and defines a clear interface to the backend engineer. | Also quantifies end-to-end latency targets, and shows how position history is kept without slowing live reads. |

**Capacity for 3x fleet volume** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: QA will load-test the ingest at 3 times the current fleet volume for 2 hours without message loss. Estimate the message rate you must handle, and explain how you would design for it and know you are keeping up.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the system 'should scale' without a number or a measure. | Gives a rate estimate but no plan for partitions, consumers or lag, or no way to measure it. | Calculates that 3x is about 3,450 devices, or about 115 position messages per second before engine events, sets consumers and partitions for it, and uses consumer lag as the measure of keeping up. | Also includes engine-event volume in the estimate, plans for backpressure on the database, and agrees measurable pass criteria with the QA engineer. |

**Data quality of position and engine events** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: What bad data do you expect from the feed (late, duplicated, out-of-range or malformed messages) and how does your ingest treat each case?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the feed is clean. | Names one or two bad-data cases but without a defined treatment. | Names late, duplicate, out-of-range and malformed cases, gives each a defined treatment (accept, drop with a count, or quarantine), and logs counts per type. | Also proposes alerts when bad-data rates rise, and a way to replay quarantined messages after a fix. |

Red flags: Commits offsets before data is stored; Has no plan for duplicates or out-of-order messages; Cannot estimate message rate at 3x volume; Assumes feed access is available without requesting it through the client

### Mobile engineer

**Offline-first capture and conflict-safe sync** [MUST] · clause 2.2 · tests React Native

Question: A driver captures a proof of delivery on the desert route with no signal. Before signal returns, dispatch reassigns that job to another driver. Walk us through how the React Native app queues the capture, what happens on sync, and how you guarantee no duplicates and no lost record.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes retrying an upload only, with no unique ids and no handling of the reassignment. | Describes a queue and retries, or ids for repeats, but does not say what happens to the capture when the job was reassigned. | Describes a durable on-device queue, a unique id per capture so replays are safe, a clear rule for the reassigned job that keeps the capture, and how the driver sees the sync state. | Also handles a failure partway through uploading a photo, ordering of queued items, retry with backoff, a way to test with signal loss, and states the criteria for the open choice of on-device storage. |

**Proof of delivery and job flow in React Native** [MUST] · clause 2.1 · tests React Native

Question: Build proof of delivery with photo, signature and barcode scan for an Android-first app (about 90 percent of the fleet) that also ships on iOS. How do you handle camera and scanner permissions, low-end handsets, and the app being killed mid-capture?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the screens only, with no permissions handling, device limits or recovery. | Handles capture but not permission denial, or not recovery after the app is killed. | Handles permission denial with a clear driver message, limits photo size for low-end handsets, saves capture progress so a killed app resumes, and tests on Android first and then iOS. | Also describes how scan failures are handled with manual entry, and how the exception report reuses the capture flow. |

**English and Arabic localisation with full RTL** [MUST] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout. How do you structure the app so layout mirrors correctly, and how do you handle mixed-direction content such as Latin job numbers or barcodes inside Arabic text? How do you check it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to translate strings, with no layout, mirroring or mixed-direction handling. | Handles mirroring for layout but not icons, mixed text or checks by an Arabic reader. | Uses start/end layout rather than left/right, mirrors directional icons, handles mixed-direction text such as job numbers, and tests every screen in both languages on devices. | Also covers number and date formatting, Arabic text length and truncation, review of the Arabic copy by a native reader, and keeping RTL checks in the automated UI tests. |

**Choosing navigation for an Android-first app** [nice] · clause 2.1 · tests React Native

Question: The map and turn-by-turn navigation provider has not been chosen. What criteria would you use to recommend one for these drivers, and how would you structure the app so the choice can be made late?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a favourite provider without criteria or without noting that the SOW leaves it open. | Gives criteria such as cost or features but does not cover offline, Android-first behaviour or the Arabic language. | States criteria covering Android-first support, offline behaviour on the no-signal route, Arabic support and cost, and isolates navigation behind an app interface so the choice can change. | Also proposes a short comparison on real handsets, asks the client about existing provider contracts, and states a default and a deadline for the decision. |

Red flags: Uses last-write-wins and discards a captured proof of delivery on conflict; Treats RTL as string translation only; States a navigation provider or on-device storage as settled when the SOW leaves them open; Has no recovery plan for the app being killed mid-capture

### QA engineer

**Automated UI tests on real devices** [MUST] · clause 6.1 · tests React Native

Question: You must run automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices. How do you choose the devices, which flows do you automate first, and how do you cover Arabic right-to-left screens?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes emulators only, or chooses devices without reference to the fleet. | Chooses real devices but not from fleet data, or automates flows without a priority order. | Gets the fleet's handset share from the client, covers the three most common models with real Android devices (6 or more) plus two iOS, automates job receipt, proof of delivery and exceptions first, and runs the same flows in Arabic RTL. | Also plans for different OS versions, handles flaky tests with a stated rule, and reports results per device in the pipeline. |

**3x ingest load test with no message loss** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: Design the load test for telematics ingest at 3 times current fleet volume for 2 hours without message loss. The load-test tool has not been chosen. What are your pass criteria, how do you prove no message was lost, and what do you need to decide about the tool?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to 'send lots of messages' with no criteria or loss check. | Sets the volume and duration but cannot show how loss is counted, or ignores the open tool choice. | Generates 3x volume (about 3,450 devices at 30 seconds) for 2 hours, counts messages sent against messages stored by id, passes only on zero loss, and lists selection criteria for the tool such as Kafka feed support and the client's preference. | Also includes a ramp-up and a restart during the run, tracks consumer lag and resource use, and agrees pass criteria with the integration engineer before the run. |

**Field pilot ride-alongs** [MUST] · clause 6.2

Question: You ride along with pilot drivers on at least 3 routes, including a desert route with no signal. How do you prepare, what do you observe and record, and how do you turn findings into fixes during the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to 'watch drivers use the app' with no checklist or defect handling. | Has a checklist but it omits offline behaviour on the no-signal route, or findings have no severity or owner. | Selects 3 or more routes including the no-signal route, uses a checklist covering job receipt, proof of delivery, exceptions and offline sync, and logs each defect with a severity, evidence and an owner. | Also compares what drivers do with what was designed, verifies fixes on the next ride-along, and feeds results into the M3 sign-off criteria. |

**Offline reassignment test cases on real devices** [nice] · clause 6.1 · tests React Native

Question: Write the test cases for this scenario: a driver goes offline, captures a proof of delivery, dispatch reassigns the job, and signal returns. How do you run it on real devices and what do you check?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives one test case such as 'sync works' with no steps or expected result. | Gives steps for the scenario but checks only that the app does not crash. | Gives steps with expected results: capture kept, no duplicate record, reassigned job outcome as designed, driver message shown, and runs it by cutting signal on a real device. | Also adds variations such as multiple queued captures, signal dropping mid-upload and app restart, and automates the scenario in the device suite. |

Red flags: Relies on emulators for the device tests; Cannot say how message loss would be detected in the load test; Picks a load-test tool without asking the client's preference; Plans ride-alongs without covering the no-signal route

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has the SOW, phase plan with milestones M1 to M4 and the staffing plan, and has logged the budget flag and the four open questions as items with owners. | Risk and decision log exists and lists the budget over-run flag and open questions Q1 to Q4, each with an owner. | W12 |
| End of week 1 | Fri 12 Feb 2027 | Kickoff held with Cobaltway and the reporting routine agreed. | Kickoff notes accepted by the Cobaltway contact, and the status report template and cadence recorded. | P1 |
| End of week 2 | Fri 19 Feb 2027 | M1 submitted for approval with the budget variance decision recorded. | Architecture and release plan sent to the client with the tech lead, and a record of the chosen option (trim scope or change request) for the over-run. | P1 |
| Day 30 | Tue 09 Mar 2027 | First Build-phase status report issued, tracking progress toward M2 and the state of the open decisions. | Status report delivered to the client, with each open question closed or escalated to a named owner. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the SOW clauses for each workstream and has repository and environment access. | Written list of assumptions and questions per workstream shared with the delivery manager. | W13 |
| End of week 1 | Fri 12 Feb 2027 | Draft architecture covers the app, backend services, the Trakvia feed ingest and the release path. | Architecture draft with data flows and interface contracts reviewed by each engineer who has joined. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Architecture and release plan ready for M1 approval, with the offline conflict rule and the four open choices recorded as decisions or dated open items. | Approved or submitted M1 document containing a decision log with criteria for each open choice. | P1 |
| Day 30 | Tue 09 Mar 2027 | Build-phase engineering standards are in use: review rules, definition of done, and quality gates for M2. | Written standards, and the first sprint's merged changes show review records. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has repository access, least-privilege access requested in the client's Azure subscription, and a local NestJS service running with PostgreSQL and Redis. | Local health endpoint responds, and the access request is logged with a named client approver. | W4 |
| End of week 1 | Fri 26 Feb 2027 | Data model for jobs, assignments and proof-of-delivery records drafted, including the reassignment-while-offline case. | Schema draft reviewed by the tech lead, with the unique constraint for duplicate captures noted. | W4 |
| End of week 2 | Fri 05 Mar 2027 | First documented REST endpoint and WebSocket message type for dispatch are ready for review. | Endpoint documentation with example requests and responses, reviewed by the tech lead. | W6 |
| Day 30 | Tue 23 Mar 2027 | Read-only replica access verified in a non-production environment and a first data dictionary draft published for the client's data team. | Read-only role connects to the replica and cannot write, and the dictionary draft lists tables and columns with meanings. | W7 |

### DevOps engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Access requests made for the client's Azure subscription and for the Google Play and Apple App Store developer accounts. | Request log with the role requested, the client owner and the status of each. | W11 |
| End of week 1 | Fri 26 Feb 2027 | CI/CD service decision (Q1) obtained from the client, or escalated with selection criteria. | Decision record naming the service and who decided, or an escalation note sent through the delivery manager. | W11 |
| End of week 2 | Fri 05 Mar 2027 | First pipeline run builds and signs an Android build and posts it to an internal test track. | Pipeline run link and the build installed on one test device, with signing credentials held in a secret store. | W11 |
| Day 30 | Tue 23 Mar 2027 | Backend deployment pipeline deploys a NestJS service to a non-production Azure environment with a tested rollback, and an iOS build reaches the internal test track. | Deployment run record with a rollback rehearsal result, and an iOS build installed on a test device. | P2 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Access to Trakvia's Kafka feed in a test setting requested through the client. | Access request logged with the Trakvia and Cobaltway contacts and the delivery manager informed. | W5 |
| End of week 1 | Fri 26 Feb 2027 | Sample position and engine-event messages captured and the message format documented. | Message format document with real examples and notes on fields that may be missing or late. | W5 |
| End of week 2 | Fri 05 Mar 2027 | First consumer reads the feed in non-production with offset handling and de-duplication. | Run log showing sustained consumption with no gaps, the consumer lag figure and a restart test result. | W5 |
| Day 30 | Tue 23 Mar 2027 | Live truck positions flow to the backend interface in non-production, with lag monitoring and a capacity estimate at 3x fleet volume. | Capacity note (about 115 position messages per second at 3x, before engine events) reviewed by the QA engineer who will run the load test. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | React Native app skeleton builds and runs on one Android device and one iOS device. | Screen recording of the app running on both devices from the team repository. | W1 |
| End of week 1 | Fri 26 Feb 2027 | English and Arabic strings and RTL layout work on the first screens. | Screenshots of the same screens in both languages showing mirrored layout and a Latin job number inside Arabic text. | W3 |
| End of week 2 | Fri 05 Mar 2027 | Offline queue and sync design note written, covering reassignment while offline, and the on-device storage criteria. | Design note reviewed by the tech lead and backend engineer, with the reassignment rule agreed. | W2 |
| Day 30 | Tue 23 Mar 2027 | Proof of delivery capture (photo, signature, barcode scan) works on a real Android handset and resumes after the app is killed. | Recording on a real handset showing all three capture types and a resumed capture after a forced app kill. | W1 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Draft test device list: at least 6 Android devices covering the fleet's three most common handset models, plus two iOS devices. | Device list with model, OS version and who procures each, with the handset share data requested from the client. | W8 |
| End of week 1 | Fri 26 Feb 2027 | UI automation plan covering job receipt, proof of delivery, exceptions, offline sync and Arabic RTL. | Plan with priority order and expected results, reviewed by the tech lead. | W8 |
| End of week 2 | Fri 05 Mar 2027 | Load test plan for 3x ingest volume for 2 hours with pass criteria and tool selection criteria for Q2. | Plan stating zero message loss as the pass criterion, how loss is counted, and Q2 raised with the client. | W10 |
| Day 30 | Tue 23 Mar 2027 | First automated UI test run completes on real devices for at least one core flow. | Test report listing the devices used, the flow run and results per device. | W8 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
