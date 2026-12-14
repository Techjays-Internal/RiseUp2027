# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 19:29 · model `haiku`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **123 person-weeks** against the SOW estimate of 95 (+29.5%).
- **Budget flag:** Plan is 29.5% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11.5 FTE** in P2.
- Roles to fill: 8. Not staffed on purpose: 9 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | · | 2 | 2 | · | 20 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 2.6 |
| Data engineer | senior | · | 0.25 | · | · | 2 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 5.2 |
| DevOps engineer | mid | · | 1 | · | 1 | 10 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 7.1 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 3 | 3 | · | 30 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2 |
| QA engineer | mid | · | 1.75 | 2 | · | 18 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2 |
| **Team FTE** | | **2** | **11.5** | **10.5** | **3** | **123** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Dispatcher web console changes | Frontend engineer | client owned | 2.6 |
| Trakvia Kafka credentials and test topic | - | client owned | 5.1 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Devices and phone mounts procurement and installation | - | client owned | 5.3 |
| Pilot drivers and depot supervisor | - | client owned | 5.4 |
| Post-launch maintenance support agreement | - | later phase | 7.2 |
| Post-launch hosting operations | DevOps engineer | client owned | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | out of scope | 8.1 |
| Route optimisation | - | third party owned | 8.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service will build, sign and distribute the app? Clause 7.1 does not name one. (blocks: DevOps engineer)
- **Telematics load-test tool:** Which load-test tool will run the 3x fleet-volume ingest test in clause 6.3? (blocks: Integration engineer, QA engineer)
- **UI test framework and device lab:** Which UI test framework and device lab will cover the Android and iOS devices in clause 6.1? (blocks: QA engineer)
- **Offline local store:** Which local database will hold the offline capture queue? Clause 2.2 does not name one. (blocks: Mobile engineer)
- **Trakvia access handoff:** Trakvia Kafka credentials and a test topic are due by the end of Week 2 (clause 5.1). Who on the Client side owns this handoff? (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Driver app features and Arabic/English layout** (Mobile engineer, L, P2, P3) · clause 2.1 · stack: React Native  
  > A React Native app for Android (primary, about 90 percent of the fleet) and iOS.
- **W2 Offline-first capture queue and conflict-handling sync** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records
- **W3 Backend services on Azure** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL)  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W4 Trakvia telematics ingest, normalisation and live positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed
- **W5 Dispatch API REST and WebSocket endpoints** (Backend engineer, M, P2, P3) · clause 2.6 · stack: REST and WebSocket endpoints, NestJS  
  > Orbitline delivers documented REST and WebSocket endpoints for it
- **W6 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W7 Field pilot ride-alongs and pilot defect fixes** (QA engineer, M, P3) · clause 6.2 · stack: React Native  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W8 CI/CD, backend deployment pipelines and store publishing** (DevOps engineer, M, P2, P4) · clause 7.1 · stack: Google Play and Apple App Store, Azure (AKS, Azure Database for PostgreSQL)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure
- **W9 Project management for the engagement** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement
- **W10 Technical lead from Inception through Rollout** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W11 Read replicas and data dictionary for Client reporting** (Data engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15  
  > Orbitline provides read replicas and a data dictionary only

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone governance and sign-off** [MUST] · clause 4.1

Question: The SOW sets four milestones: M1 architecture and release plan approved, M2 feature-complete app on internal test tracks, M3 pilot with 40 drivers in the Al Ain depot signed off, and M4 store release and fleet rollout. How would you run each gate with Cobaltway, and what evidence would you require before you record a milestone as met?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the milestones but gives no sign-off evidence or Cobaltway approver for any of them. | Names M1 to M4 and a sign-off meeting for each, but does not say what evidence closes a gate. | Names M1 to M4, the Cobaltway approver for each, and the evidence that closes it, such as an approved architecture and release plan for M1 and a signed pilot report for M3. | Meets the three-level bar and also states the slip path for each gate, including who decides a partial sign-off and how a missed M3 changes the M4 rollout plan. |

**Budget and scope control against the SOW** [MUST] · clause 4.1

Question: The SOW budget is 3,800 hours, about 95 person-weeks at 40 hours each. The staffing plan is 123 person-weeks and is flagged as 29.5 percent over. What would you do before kickoff, and what would you tell Cobaltway?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not raise the variance, or treats it as a planning detail. | Notes the overrun but offers no option other than extra hours. | States the gap between 95 and 123 person-weeks, names at least one scope trim and the change request route, and identifies the decision needed from Cobaltway before kickoff. | Meets the three-level bar and compares the trim options by the milestones they affect (M2, M3, M4), with the cost of each to Cobaltway. |

**Pilot readiness and stakeholder communication** [nice] · clause 4.1

Question: The field pilot needs 40 drivers at the Al Ain depot and must be signed off at M3. Which risks would you raise with Cobaltway at the start of the pilot phase, and how would you structure status updates so the M3 sign-off is not a surprise?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no pilot risks or does not mention the M3 sign-off. | Names pilot risks but gives no update cadence or owner for each. | Names at least two pilot risks, such as driver availability and no-signal coverage on the desert route, with an update cadence and a named owner for each. | Meets the three-level bar and sets a decision date for each risk that would move M3, with the escalation path to Cobaltway's sponsor. |

Red flags: Commits to the M2 feature-complete date without checking the QA floor and mobile capacity in the staffing plan.; Expands scope to the dispatcher web console (clause 2.6) or the customer tracking website (clause 8.1) without a change request.; Treats the 29.5 percent budget flag as a formality rather than a decision to make before kickoff.

### Tech lead

**Architecture and release plan for M1** [MUST] · clause 4.1 · tests Node.js 20, NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL)

Question: Milestone M1 requires an approved architecture and release plan. Walk through the architecture you would take to Cobaltway for DriverLink: Node.js 20 services with NestJS, PostgreSQL 15 and Redis, hosted on AKS in the Client's subscription. Which decisions need Cobaltway's sign-off at M1?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the stack in general terms without showing how the pieces connect. | Names the stack and a service split, but names no decision that needs sign-off and no release path. | Names the services on Node.js 20 and NestJS, where PostgreSQL 15 and Redis sit, AKS hosting in the Client's subscription, and at least two decisions for M1 approval, such as the release path and the Trakvia data flow. | Meets the three-level bar and names the failure mode and fallback for each decision, for example Redis losing live state during the field pilot. |

**Seams between telematics, dispatch and the driver app** [MUST] · clause 2.5 · tests Trakvia Kafka feed, REST and WebSocket endpoints, React Native

Question: Trakvia's Kafka feed brings positions and engine events for about 1,150 devices reporting every 30 seconds into DriverLink. Dispatch exposes REST and WebSocket endpoints, and the driver app must work fully offline. Where would you place the seams between these three parts, and what would you test first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the three parts without any seam or contract between them. | Names one seam, such as the Kafka feed to backend, but not the contract for the dispatch endpoints or the offline sync boundary. | Names the seams from the Kafka feed to the backend, from the backend to the REST and WebSocket endpoints, and from the backend to app sync, and states which contract or test proves each. | Meets the three-level bar and sets an ordered test plan covering reconnection and duplicate delivery across all three seams. |

**Release and rollout gates to M4** [MUST] · clause 4.1 · tests Google Play and Apple App Store, Azure (AKS, Azure Database for PostgreSQL)

Question: Milestone M4 is the store release and fleet rollout through Google Play and the Apple App Store under Cobaltway's developer accounts. Which gates would you hold between the M3 pilot sign-off and M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a release but no gate between M3 and M4. | Names one or two gates, such as a store review, without the criteria that pass or fail them. | Names gates between M3 and M4 covering the store submission for both platforms, the fleet rollout order, and the pass criteria for each. | Meets the three-level bar and defines a rollback or halt rule for the fleet rollout, with the owner who can invoke it. |

**Technical scope and budget judgement** [nice] · clause 4.1

Question: The staffing plan is 123 person-weeks against a 95 person-week budget. Which features or workstreams would you challenge first, and why? Be specific to the dispatch, telematics and offline app work.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name any feature or workstream to challenge. | Names a feature to challenge but gives no technical reason. | Names at least one feature in the telematics, dispatch or offline app work, with the technical reason it can be simplified or deferred and its effect on M2. | Meets the three-level bar and ranks the trims by risk to M2, M3 and M4, noting which trims need a change request. |

Red flags: Approves a design that builds dispatcher web console changes, which the Client's web team maintains (clause 2.6).; Accepts the Trakvia Kafka handoff without a named Cobaltway owner (open question Q5).; Treats the CI/CD service or the device lab as settled without raising them as decisions (open questions Q1 and Q3).

### Backend engineer

**Node.js 20 and NestJS service design with PostgreSQL 15 and Redis** [MUST] · clause 2.4 · tests Node.js 20, NestJS, PostgreSQL 15, Redis

Question: DriverLink's backend runs as Node.js 20 services using NestJS, with PostgreSQL 15 as the system of record and Redis for live state, hosted on AKS. How would you split the services, and what goes in Redis versus PostgreSQL 15 for captures and live positions?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names Node.js 20 or NestJS but sets no clear boundary between the data stores. | Keeps captures in PostgreSQL 15 but uses Redis without saying what is lost if it fails. | Names the NestJS modules or services on Node.js 20, keeps captures and records in PostgreSQL 15 as the system of record, uses Redis only for live state or cache, and states the recovery path if Redis is lost. | Meets the three-level bar and gives the write path for an offline capture upload, showing where duplicates are rejected in PostgreSQL 15 before anything reaches Redis. |

**Dispatch REST and WebSocket endpoints for the existing console** [MUST] · clause 2.6 · tests REST and WebSocket endpoints, NestJS

Question: Clause 2.6 says Orbitline delivers documented REST and WebSocket endpoints for the Client's existing dispatcher web console, which the Client's own web team maintains. How would you version and document these endpoints so the console does not break during the field pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the endpoints without any documentation or versioning approach. | Says the endpoints will be documented but gives no versioning rule or change process for the console team. | Names REST and WebSocket endpoints built with NestJS, a published contract the console team can test against, and a versioning rule that keeps existing calls working during the pilot. | Meets the three-level bar and sets contract tests for the WebSocket messages and REST responses, run on every build, with a rollback rule if the console breaks. |

**Azure hosting and environment separation** [nice] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Backend services run on AKS, with Azure Database for PostgreSQL in the Client's subscription. How would you separate configuration and secrets between the internal test environment and the live fleet environment?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says Azure without naming AKS or the database service. | Names AKS and Azure Database for PostgreSQL but does not separate configuration by environment. | Names AKS and Azure Database for PostgreSQL in the Client's subscription, keeps configuration and secrets out of the service images, and separates the test and live environments. | Meets the three-level bar and states how a database credential rotation is done without a fleet outage. |

Red flags: Builds dispatcher web console UI changes, which are client-owned (clause 2.6).; Makes Redis the only store for capture records.; Proposes a runtime other than Node.js 20 with NestJS for the backend services.

### Data engineer

**Read replica for Client reporting** [MUST] · clause 5.2 · tests PostgreSQL 15

Question: Orbitline provides read replicas and a data dictionary only. Cobaltway's data team builds all reporting from the DriverLink database. How would you set up read replicas for PostgreSQL 15 so reporting never loads the primary database that drivers write to?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes reporting access but no replica, or proposes reports against the primary database. | Names a read replica but does not say how it is kept apart from driver writes or how lag is measured. | Sets up a read replica of PostgreSQL 15 for reporting, keeps reporting reads off the primary, and states how replication lag is measured and shown to Cobaltway's data team. | Meets the three-level bar and defines a read-only role for each Cobaltway team, with a test that the primary rejects writes from that role. |

**Data dictionary that matches the live schema** [MUST] · clause 5.2 · tests PostgreSQL 15

Question: The data dictionary is the only handover Cobaltway receives for DriverLink tables. How would you produce it from the PostgreSQL 15 schema so it stays accurate after each release through M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a dictionary written by hand with no link to the schema. | Lists tables and columns from the schema but has no process for keeping it current after release. | Generates or checks the dictionary against the PostgreSQL 15 schema, covers every table Cobaltway's team can read, and names the step that updates it at each release. | Meets the three-level bar and adds meaning and units for capture and position fields, with a release check that fails if a new column has no entry. |

**Reporting scope boundary** [nice] · clause 5.2

Question: Cobaltway's data team builds all reporting and BI dashboards. Which requests would you decline, and how would you explain the boundary to Cobaltway?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts dashboard work or does not know where the boundary is. | Says dashboards are out of scope but offers Cobaltway no alternative. | Declines dashboard and BI build citing clause 5.2, and offers the replica and the data dictionary as the deliverables. | Meets the three-level bar and lists the replica access and dictionary gaps Cobaltway must close before its data team starts. |

Red flags: Offers to build BI dashboards or reports for Cobaltway, which are client-owned (clause 5.2).; Gives reporting queries write access to the primary PostgreSQL 15 database.; Writes the data dictionary from memory without checking it against the schema.

### DevOps engineer

**Build, sign and distribute pipeline for the app** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: Clause 7.1 requires CI/CD that builds, signs and distributes the app to internal test tracks, with publishing through Google Play and the Apple App Store under the Client's developer accounts. The SOW does not name the CI/CD service (open question Q1). How would you set up the pipeline, and where would the signing keys live?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building only, with no signing or distribution step. | Covers build and distribution to internal test tracks, but keeps signing keys in the pipeline or repository, or in an Orbitline account. | Covers build, signing and distribution to internal test tracks for Android and iOS, keeps signing keys in Client-owned accounts, and raises the CI/CD service choice as a decision for approval. | Meets the three-level bar and explains how a signed release is rebuilt from a tagged commit, with a check that both store tracks receive the same build. |

**Backend deployment pipeline to AKS** [MUST] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Backend services run on AKS in the Client's subscription with Azure Database for PostgreSQL. What deployment pipeline would you build for M2, and what would it check before a release reaches the internal test environment?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes deploying by hand or without a defined pipeline. | Names a pipeline to AKS but no pre-release check or rollback. | Describes a pipeline that deploys to AKS in the Client's subscription, runs the PostgreSQL 15 migration before the new service starts, and rolls back to the previous release on failure. | Meets the three-level bar and explains how a failed migration is contained so the driver app stays connected, with the check that proves it. |

**Store release readiness for M4** [nice] · clause 7.1 · tests Google Play and Apple App Store

Question: M4 is the store release and fleet rollout. What would you check on the Google Play and Apple App Store listings before M4, and which Client-side person must approve the release?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no store checks or approvers. | Names store checks but no Client-side approver. | Names the checks for both stores, such as signing, listing and version match, and the Client-side approver for each. | Meets the three-level bar and sets the order of store submission and the rollback step if a store rejects the build during rollout. |

Red flags: Offers to run post-launch hosting operations, which the Client's IT team owns (clause 7.2).; Stores signing keys or store credentials under an Orbitline account or in the repository (clause 7.1).; Treats the CI/CD service as already chosen without raising open question Q1.

### Integration engineer

**Trakvia Kafka feed consumption at fleet scale** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia streams positions and engine events for about 1,150 devices reporting every 30 seconds through its Kafka feed. How would you consume the feed, normalise the events into DriverLink live positions, and handle duplicate or late messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes reading the feed with no normalisation or duplicate handling. | Covers consuming and normalising the feed but does not say how duplicate or late messages are handled. | Explains the consumer group and offset handling on the Kafka feed, a normalised position record, and a rule for duplicate and late messages, and how live positions stay current at the 30-second interval across 1,150 devices. | Meets the three-level bar and gives a throughput plan for the fleet, with backpressure handling and a replay path for a missed window. |

**Work plan around Client-provided Trakvia access** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia Kafka credentials and a test topic come from the Client (clause 5.1), and the handoff owner is not yet named (open question Q5). How would you plan the work so the team can start before the test topic arrives?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the credentials are in place, or does not plan for the wait. | Says the team will wait for credentials but gives no work to do in the meantime. | Names the work that can proceed without the test topic, such as normalisation tests on recorded or stub events, and states who must confirm the handoff owner before the feed is needed. | Meets the three-level bar and sets a time-boxed escalation path to the Client that the delivery manager can track. |

**Ingest load test at three times fleet volume** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: Clause 6.3 requires an ingest test at three times fleet volume, and the load-test tool is still open (Q2). How would you design the test, and what would count as a pass?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not design a load test, or treats it as optional. | Plans a load test but gives no pass criterion. | Designs an ingest test at three times the 1,150-device volume at the 30-second reporting interval, states pass criteria for lag and dropped messages, and records the tool choice as an open item. | Meets the three-level bar and adds duplicate and late messages to the 3x run, with results reported to the tech lead. |

Red flags: Proposes replacing Trakvia's feed with another telematics source.; Builds ingest that drops or duplicates position events on reconnect.; Assumes Trakvia credentials arrive without a named Client owner (open question Q5).

### Mobile engineer

**Offline capture queue and duplicate-free sync** [MUST] · clause 2.2 · tests React Native

Question: The app must work fully offline, queue all captures locally, and sync without duplicates or lost records (clause 2.2). The local store is not yet named in the SOW (open question Q4). How would you design the capture queue and sync so a record is never duplicated or lost after a no-signal run?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes queueing captures with no sync step or duplicate check. | Queues captures locally and retries sync, but gives each capture no unique key to stop duplicates. | Gives each capture a unique key, keeps the queue across app restarts, and reconciles on reconnect so a retry cannot create a second record, with a test that replays a no-signal run. | Meets the three-level bar and handles the case where the server has changed the same record, and states what the driver sees when a conflict is held for review. |

**Android-first React Native delivery with iOS parity** [MUST] · clause 2.1 · tests React Native

Question: The app is React Native for Android, which is about 90 percent of the fleet, and iOS. How would you organise the codebase and release checks so Android stays the release gate and iOS-only defects do not reach the internal test tracks?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single React Native build with no platform-specific checks. | Names Android as primary but has no check that iOS works before a build reaches the test track. | Explains a shared codebase with platform-specific code kept separate, Android as the release gate for the primary fleet, and an iOS check before each build goes to the internal test track. | Meets the three-level bar and sets a parity checklist for the Android handsets and the two iOS devices, with the rule that an iOS-only defect blocks the build. |

**Arabic and English layout** [nice] · clause 2.1 · tests React Native

Question: The driver app must support Arabic and English layouts for drivers at the Al Ain depot. How would you handle right-to-left layout in React Native so both languages work on the primary Android handsets?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention right-to-left layout, or treats the requirement as translation only. | Mentions right-to-left layout but names no test on the primary Android handsets. | Explains that layout direction is set per language, that icons and numbers are checked in both layouts, and that the check runs on the primary Android handsets. | Meets the three-level bar and names the layout defects most likely in capture forms and how they are caught before the field pilot. |

Red flags: Proposes a web view wrapper in place of the React Native app (clause 2.1).; Designs capture to need a connection, contrary to clause 2.2.; Picks a local store without noting that the SOW leaves it open (Q4).

### QA engineer

**Automated UI tests on real Android and iOS devices** [MUST] · clause 6.1

Question: Clause 6.1 requires automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices. The UI test framework and device lab are open (Q3). How would you choose the device matrix, and how would you keep the suite stable through the build phase?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes testing on emulators or does not name real devices. | Names real devices but does not tie them to the three most common handset models or the two iOS devices. | Sets a matrix of at least six real Android devices covering the three most common handset models plus two iOS devices, and names how flaky tests are quarantined before M2. | Meets the three-level bar and defines a pass rule per device and a report that shows which handset model failed, linked to the pilot defects in the pilot workstream. |

**Field pilot ride-alongs on the desert route** [MUST] · clause 6.2 · tests React Native

Question: Orbitline staff ride along with pilot drivers on at least three routes, including one desert route with no signal. What would you check on the React Native app during the desert route, and how would you tell a sync problem from a device problem?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to observe the route without defined checks. | Lists app checks for the route but has no way to separate sync problems from device problems. | Defines checks for capture, queue size and sync on the no-signal route, and separates a sync defect from a device defect using the logged queue state. | Meets the three-level bar and sets a triage rule that turns each ride-along defect into a fix with the route, device model and queue state attached. |

**Pilot defects and M3 sign-off evidence** [nice] · clause 6.2 · tests React Native

Question: The pilot runs with 40 drivers at the Al Ain depot and must be signed off at M3. What evidence would you bring to the sign-off, and which defects would block it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no sign-off evidence. | Names test results but not pilot defects or a blocking rule. | Brings ride-along notes, device and route results and an open defect list, with a stated severity rule for what blocks M3 sign-off. | Meets the three-level bar and shows the defect trend by route, so the sign-off rests on whether the fixes held on the desert route. |

Red flags: Covers the device matrix with emulators only and calls it complete, although clause 6.1 requires real devices.; Plans to supply pilot drivers or a depot supervisor, which are client-owned (clause 5.4).; Skips the desert route with no signal (clause 6.2).

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Holds the approved SOW, the staffing plan and the four milestones M1 to M4. | Signed SOW and a milestone table are filed in the project record. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Agrees with the tech lead the scope trims or change request needed for the 123 versus 95 person-week gap. | Written decision on trims or change request, linked to the budget variance. | W9 |
| End of week 2 | Fri 19 Feb 2027 | Records the Cobaltway approver for the M1 architecture and release plan. | Named approver and approval checklist recorded against M1. | P1 |
| Day 30 | Tue 09 Mar 2027 | Reports P2 progress to Cobaltway against the M2 feature list, with budget burn. | Progress report issued showing feature status for M2 and hours used against the budget. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Reads the architecture draft and lists the open decisions Q1 to Q5. | Written list of open decisions for the CI/CD service, load-test tool, test framework and device lab, local store and Trakvia owner. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Drafts the architecture on Node.js 20 with NestJS, PostgreSQL 15, Redis and AKS. | Architecture draft reviewed by the backend and integration leads. | W10 |
| End of week 2 | Fri 19 Feb 2027 | Gets the M1 architecture and release plan approved. | Approval from Cobaltway's approver is recorded against M1. | P1 |
| Day 30 | Tue 09 Mar 2027 | Confirms the build-phase split across mobile, backend, integration, QA and DevOps, with dependency order. | Workstream plan with owners and dependencies agreed by the team. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Runs the NestJS service skeleton on Node.js 20 locally, following the agreed architecture. | The service starts on a clean machine and passes its first health-check test. | W3 |
| End of week 1 | Fri 26 Feb 2027 | Models captures and records in PostgreSQL 15 with a unique key per capture. | Migration applies and a duplicate-insert test rejects the second write. | W3 |
| End of week 2 | Fri 05 Mar 2027 | Publishes the first REST and WebSocket contract for the dispatch endpoints. | The Client's web team has reviewed the contract, and a contract test runs in the build. | W5 |
| Day 30 | Tue 23 Mar 2027 | Connects Redis for live state and proves the recovery path if it is lost. | Test shows live positions rebuild from the feed after a Redis restart, with no loss of PostgreSQL records. | P2 |

### Data engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Reviews the PostgreSQL 15 schema against the scope of the data dictionary. | Schema inventory lists the tables Cobaltway's data team can read. | W11 |
| End of week 1 | Fri 26 Feb 2027 | Sets up the read replica for reporting, separate from the primary database. | Replica is connected and a read-only role for Cobaltway's data team is confirmed. | W11 |
| End of week 2 | Fri 05 Mar 2027 | Measures replication lag and publishes it as a visible number with an owner. | Lag report with a threshold and a named owner. | W11 |
| Day 30 | Tue 23 Mar 2027 | Completes the data dictionary and checks it against the live schema. | Dictionary check passes on the current schema, with no table missing an entry. | P2 |

### DevOps engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Gets access to the Client's Google Play and Apple App Store developer accounts and the Azure subscription. | Access confirmed for both stores and the Azure subscription, with no Orbitline-owned signing keys. | W8 |
| End of week 1 | Fri 26 Feb 2027 | Works through the CI/CD service choice (Q1) and records the decision. | Decision record approved by the tech lead. | W8 |
| End of week 2 | Fri 05 Mar 2027 | Produces a signed Android and iOS build from the pipeline and delivers it to the internal test track. | A signed build from a tagged commit is available on the internal test track. | W8 |
| Day 30 | Tue 23 Mar 2027 | Deploys backend services to AKS through the pipeline, including a rollback step. | Rollback has been exercised in the internal test environment. | P2 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Gets a named Client owner for the Trakvia handoff from the delivery manager. | The owner is recorded against open question Q5. | W4 |
| End of week 1 | Fri 26 Feb 2027 | Builds the normalisation step and tests it on recorded Trakvia-format events. | Normalisation tests pass on recorded events, including duplicate and late messages. | W4 |
| End of week 2 | Fri 05 Mar 2027 | Drafts the 3x load-test plan with pass criteria, with the tool choice (Q2) still open. | Plan with pass criteria, and Q2 listed as an open decision. | W4 |
| Day 30 | Tue 23 Mar 2027 | Connects to the Trakvia test topic and runs the live positions path for a set of test devices. | Live positions for the test devices update at the 30-second interval in the internal test environment. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Sets up the React Native app for Android and iOS on the shared codebase. | Android and iOS builds run in the team's internal test setup. | W1 |
| End of week 1 | Fri 26 Feb 2027 | Designs the capture queue and sync with a unique key per capture, with the local store (Q4) recorded as a decision. | Design note approved by the tech lead, with the local store decision recorded. | W2 |
| End of week 2 | Fri 05 Mar 2027 | Builds the Arabic and English layouts for the capture screens. | Layout check passes in both languages on the primary Android handset. | W1 |
| Day 30 | Tue 23 Mar 2027 | Runs a no-signal sync test that shows no duplicate or lost captures. | Test log shows the queue replayed with zero duplicates and zero lost records. | P2 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Sets the device matrix of at least six real Android devices and two iOS devices. | Matrix lists the handset models and is approved by the tech lead. | W6 |
| End of week 1 | Fri 26 Feb 2027 | Chooses the UI test framework and device lab (Q3) and records the decision. | Decision record approved by the tech lead. | W6 |
| End of week 2 | Fri 05 Mar 2027 | Writes the first automated UI tests for the capture flows. | Tests run on every device in the matrix, with results reported per device. | W6 |
| Day 30 | Tue 23 Mar 2027 | Agrees the three pilot ride-along routes, including the desert route with no signal, with Cobaltway. | Route plan agreed with Cobaltway and filed in the project record. | W7 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.5 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
