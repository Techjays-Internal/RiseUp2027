# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:45 · model `haiku`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **128.5 person-weeks** against the SOW estimate of 95 (+35.3%).
- **Budget flag:** Plan is 35.3% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **12.25 FTE** in P2.
- Roles to fill: 8. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | 1 | 2 | 1 | · | 20 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 2.4, 2.6 |
| QA engineer | mid | 0.25 | 2 | 2 | · | 20.5 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 6.1, 6.2 |
| Data engineer | senior | · | 0.25 | · | · | 2 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 5.2 |
| DevOps engineer | mid | · | 1 | · | 1 | 10 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 7.1 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 3.5 | 2.5 | · | 33 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3 |
| **Team FTE** | | **3.25** | **12.25** | **9** | **3** | **128.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-launch maintenance support agreement | - | later phase | 7.2 |
| Reporting and BI dashboards built from the DriverLink database | BI analyst | client owned | 5.2 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Trakvia Kafka credentials and test topic by end of Week 2 | - | client owned | 5.1 |
| 40 pilot drivers and a depot supervisor for the field pilot | - | client owned | 5.4 |
| A customer-facing shipment tracking website | Frontend engineer | out of scope | 8.1 |
| Route optimisation | - | out of scope | 8.2 |

## Open questions for the client

- **CI/CD tooling:** Which CI/CD service will Orbitline use for build, signing and distribution to internal test tracks? (blocks: DevOps engineer)
- **Load-test tool:** Which load-test tool will be used for the 3x telematics ingest test over 2 hours? (blocks: Integration engineer, QA engineer)
- **Local database on device:** Which local database will the driver app use to queue captures offline? (blocks: Mobile engineer)
- **Handset models for Android testing:** Which three most common handset models in the fleet will the Android device tests cover? (blocks: QA engineer)
- **Offline reassignment conflict rule:** What rule should decide the outcome when dispatch reassigns a job while the driver is offline? (blocks: Mobile engineer, Backend engineer)
- **Trakvia dependency timing:** Will Trakvia Kafka credentials and a test topic be in place by the end of Week 2? (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Driver app features (jobs, navigation, proof of delivery, exceptions)** (Mobile engineer, M, P2, P3) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first capture queue and sync with conflict handling** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records when signal returns
- **W3 English and Arabic app with right-to-left layout** (Mobile engineer, M, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services on Azure** (Backend engineer, M, P1, P2, P3) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure AKS, Azure Database for PostgreSQL  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure (AKS, Azure Database for PostgreSQL) in the Client's subscription.
- **W5 Trakvia telematics ingest, normalisation and live positions, including 3x volume load test** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed, Node.js 20, NestJS  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed, normalises it
- **W6 Documented dispatch REST and WebSocket endpoints** (Backend engineer, M, P2) · clause 2.6 · stack: REST and WebSocket endpoints, NestJS  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W7 Automated UI tests on 6 Android and 2 iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W8 Field pilot ride-alongs on at least 3 routes and pilot defect fixing** (QA engineer, M, P3) · clause 6.2 · stack: React Native  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal, and fix pilot defects before M3.
- **W9 CI/CD, backend deployment pipelines and store publishing** (DevOps engineer, M, P2, P4) · clause 7.1 · stack: Google Play and Apple App Store, Azure AKS  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts, and sets up CI/CD
- **W10 Read replicas and data dictionary for the Client's data team** (Data engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15, Azure Database for PostgreSQL  
  > Orbitline provides read replicas and a data dictionary only.
- **W11 Project management for the engagement** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W12 Technical lead from Inception through Rollout** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Mobile engineer

**Offline capture queue with no duplicates or lost records** [MUST] · clause 2.2 · tests React Native

Question: A driver captures a proof-of-delivery photo, signature and barcode scan with no signal, and dispatch reassigns that job while the phone is still offline. Walk through how the DriverLink React Native app queues those captures, identifies each one, and syncs them without duplicates or lost records. The offline reassignment rule is still open (Q5), so explain how you would keep the rule easy to change.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes offline capture only as saving to the device, with no mention of how each record is identified on sync, how retries behave, or how a reassigned job is handled. | Names a local queue and a retry on reconnect, but gives no per-capture identity that makes retries safe, or no handling for a job reassigned while offline. | Explains a client-generated identity on each capture so a retried upload is idempotent, describes how sync detects a reassigned job and applies a stated rule, and says the rule is pending Q5 and sits behind a single decision point. | Meets the three bar and also covers a partial upload or app kill mid-sync for each capture type (photo, signature, barcode), and proposes a test that shows zero duplicates and zero lost records on a no-signal route. |

**Driver workflow features: jobs, navigation, proof of delivery, exceptions** [MUST] · clause 2.1 · tests React Native

Question: Walk through how a driver in the DriverLink app receives an assigned job, navigates to it, captures proof of delivery (photo, signature, barcode scan) and reports an exception. Which parts would you build as shared React Native code, and which would you check separately on Android and iOS?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the four workflows but cannot describe the order of steps or the data captured at each one. | Describes the workflow steps in order, but treats Android and iOS as the same without naming any platform-specific check for camera, signature or barcode capture. | Describes the four workflows in order with the data captured at each step, names which capture steps need a platform-specific check, and places the Android-primary build (about 90 percent of the fleet) first in test order. | Meets the three bar and also states how each workflow behaves when the job list changes during navigation, and names a test for each exception path. |

**English and Arabic app with right-to-left layout** [nice] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout for Arabic. How do you structure strings and layout so the Arabic version is correct without duplicating screens, and how do you check the signature and barcode controls in right-to-left mode?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats Arabic as translated text only, with no mention of layout direction. | Mentions right-to-left layout and string translation, but gives no method to avoid duplicated screens or no check for the capture controls. | Explains one set of layout components that flip for Arabic, a string process that keeps both languages in sync, and a named check that the signature and barcode controls work in right-to-left mode. | Meets the three bar and also names a test on physical devices for mixed-direction text on the proof-of-delivery screen and how layout regressions are caught in future builds. |

**Android-primary delivery with iOS parity** [nice] · clause 2.1 · tests React Native

Question: The app is an Android app for about 90 percent of the fleet, with iOS also supported. How do you order build and test effort across the two platforms so the primary Android release is never blocked by iOS work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives equal priority to both platforms with no reason, or does not connect platform order to the fleet split. | Says Android comes first but gives no plan for how iOS work is kept from blocking the Android release. | States that Android is the primary release track, describes how iOS builds run in parallel without gating Android, and names the check that confirms feature parity before release. | Meets the three bar and also describes how platform-specific defects are triaged so that an iOS-only issue never holds the Android release, and how parity is tracked per workflow. |

Red flags: Treats the offline queue as solved by naming a storage choice but never explains how duplicates are prevented (the local store is still open under Q3).; Proposes a reassignment rule without tying it to the no-duplicates and no-lost-records requirement.; Plans Arabic as translated strings only, with no check of right-to-left layout on the capture screens.; Puts iOS ahead of Android even though about 90 percent of the fleet is on Android.

### Backend engineer

**Node.js 20 and NestJS service layout for dispatch and driver APIs** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: Design the backend services in Node.js 20 with NestJS that serve the driver app and the dispatch API. How would you split modules for jobs, captures and dispatch reassignment, and where does the Trakvia position feed plug in?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names NestJS but cannot describe how the services would be split or how the driver app and dispatch API would call them. | Gives a module split for jobs and captures, but does not say where reassignment logic sits or how the position feed connects. | Describes separate modules for jobs, captures and reassignment with stated boundaries, names where the live-position feed enters, and states how the services run as Node.js 20 on NestJS. | Meets the three bar and also explains how module boundaries let the reassignment rule (Q5) change without touching the capture module, and names the interface tests that protect that boundary. |

**Idempotent capture writes in PostgreSQL 15 on Azure Database for PostgreSQL** [MUST] · clause 2.4 · tests PostgreSQL 15, Azure Database for PostgreSQL

Question: Show how captures sent from the driver app are stored in PostgreSQL 15 on Azure Database for PostgreSQL so that a re-sent capture cannot create a duplicate. Include how you would detect a job reassigned while the driver was offline.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Stores captures without describing a key, constraint or check that prevents duplicates. | Names a unique key on the capture record, but does not explain what happens when the same capture is sent twice from a retry or after reassignment. | Explains a unique client-supplied key with a database constraint, states how a retried write returns the existing record, and describes how a reassigned job is marked so the stale capture is handled by the agreed rule. | Meets the three bar and also describes how the write path is tested under concurrent retries on Azure Database for PostgreSQL, and how the design supports the read replicas without changing write behaviour. |

**Redis caching and AKS deployment for backend services** [nice] · clause 2.4 · tests Redis, Azure AKS

Question: Redis and AKS in the Client's Azure subscription will host the DriverLink services. What would you use Redis for, what must never be cached for live truck positions, and how would a pod restart on AKS avoid losing work in progress?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names Redis or AKS without saying what each is used for. | Says what Redis is used for, but does not separate cached data from data that must stay fresh, or does not explain restart behaviour on AKS. | States what Redis caches and what it must not cache for live positions, and explains how AKS restarts are handled so no capture in progress is lost. | Meets the three bar and also sets time-to-live and eviction rules per data type, and names a restart test that proves no capture is lost during a rolling update on AKS. |

**Documented dispatch REST and WebSocket endpoints** [nice] · clause 2.6 · tests REST and WebSocket endpoints, NestJS

Question: Orbitline delivers documented REST and WebSocket endpoints for dispatch, and the Client's in-house team makes all console changes. How do you version and document those endpoints so the console team can change its side without breaking the app?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions endpoints but no documentation, versioning or change process. | Describes API documentation, but does not explain how REST and WebSocket changes are versioned or how the in-house console team is told about changes. | Explains versioned REST and WebSocket endpoints in NestJS, a documentation source the console team uses, and a change-notice step before any breaking change. | Meets the three bar and also describes contract tests that the console team can run, and how WebSocket message schemas are checked against the REST contract. |

Red flags: Includes hosting operations after launch in the design, which the Client's IT team owns.; Adds post-launch maintenance or BI dashboards to the build, which are outside this agreement.; Stores capture data without a duplicate-prevention key and does not mention the retry case.; Assumes the reassignment rule is settled without flagging it as open (Q5).

### Integration engineer

**Trakvia Kafka consumption and normalisation of position and engine events** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia streams position and engine-event data for about 1,150 devices reporting every 30 seconds through its Kafka feed. How would you consume it, normalise it into live truck positions for the dispatch API, and handle duplicate and out-of-order events?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes reading from the feed without saying how events are normalised or how duplicates are handled. | Explains consuming and normalising positions, but does not address duplicate or out-of-order events, or treats engine events the same as positions. | Explains consuming the Trakvia Kafka feed, separate normalisation for position and engine events, duplicate removal by device and timestamp, and handling of out-of-order events before the dispatch API sees them. | Meets the three bar and also sizes the consumer for the stated device count and reporting interval, and names a test that shows position freshness on the dispatch API under those conditions. |

**NestJS ingest service on Node.js 20** [nice] · clause 2.4 · tests Node.js 20, NestJS

Question: Describe how you would structure the ingest service in Node.js 20 with NestJS so that normalisation, storage of live positions and publishing to the dispatch API are separate, testable parts.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names NestJS but describes no separation between ingest, normalisation and publishing. | Separates ingest from publishing, but normalisation is mixed into one of them or is not testable on its own. | Describes separate NestJS providers for ingest, normalisation and publishing, with each testable in isolation and a clear input and output for each. | Meets the three bar and also explains how the service is kept stateless so it can scale on AKS under the stated load, and names the metrics that show when it is falling behind. |

**Three-times volume load test over two hours** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Describe how you would prove that the ingest path handles three times the current volume for two hours, for about 1,150 devices reporting every 30 seconds. What would you measure, and how would you choose the load-test tool without changing what is measured? The tool is still open under Q2.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a load test will be run but names no volume, duration or measure. | States the three-times volume and two-hour duration, but gives no measures such as lag, error rate or freshness, or no way to choose the tool. | States the volume and duration, names measures for lag, dropped or duplicate events and position freshness, and gives criteria for the tool choice (Q2) that keep those measures fixed. | Meets the three bar and also describes the test data profile that matches real engine-event bursts and a pass or fail rule for each measure, with the test repeatable before the field pilot. |

**Handling Client-supplied Kafka access dependency** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: The Trakvia Kafka credentials and a test topic come from the Client, and their timing is open (Q6). What do you do in the first days of Build if they arrive late, and how do you keep the ingest work moving?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the credentials will be in place and plans no fallback. | Notes the dependency and says it should be raised, but gives no step to keep work moving while it is pending. | Names the Client as the owner, states how to confirm the timing in writing, and describes a step that continues ingest work on stubbed or recorded data until access arrives. | Meets the three bar and also sets a date-based escalation path with the delivery manager and a test that proves the stub matches the real feed's message shape. |

Red flags: Assumes Trakvia credentials and a test topic are in place without confirming the open timing (Q6).; Designs ingest without separating normalisation of positions from engine events.; Plans the three-times load test without naming what is measured.; Makes console changes directly, when the Client's in-house team makes all console changes.

### QA engineer

**Automated UI tests on real Android and iOS devices** [MUST] · clause 6.1 · tests React Native

Question: Automate UI tests for the DriverLink app on at least 6 real Android devices covering the fleet's three most common handset models, plus 2 real iOS devices. The handset models are still open (Q4). How do you select devices, and what do you do until Q4 closes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes emulators or a generic device list without reference to real devices or to the fleet's handset models. | Plans real devices but does not explain how the handset models are chosen, or does not say what happens while Q4 is open. | States the 6 Android and 2 iOS real-device split, names how the fleet's three most common models will be confirmed under Q4, and describes an interim device set that is replaced once Q4 closes. | Meets the three bar and also describes how device coverage is mapped to the driver workflows and the offline and right-to-left checks, with a rule for when a new handset model triggers a test update. |

**Field pilot ride-alongs including a desert route with no signal** [MUST] · clause 6.2 · tests React Native

Question: Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal, in the Al Ain depot pilot. What do you record on those routes, and how do you turn what you see into defect fixes before the pilot sign-off milestone?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to observe the pilot without naming routes, the no-signal case or what is recorded. | Names the routes and the no-signal case, but does not say how defects are logged, prioritised or re-tested before sign-off. | States at least 3 routes including the desert no-signal route, lists what is recorded per capture and per workflow, and describes a defect log with a retest step before the pilot sign-off milestone. | Meets the three bar and also describes how capture sync is checked after each no-signal stretch and how repeat defects are grouped to find the root cause. |

**Offline and right-to-left checks on real devices** [nice] · clause 6.1 · tests React Native

Question: Which automated test cases would prove that the offline capture queue and the Arabic right-to-left layout behave correctly on the real devices? Name the cases you would automate first.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no test cases for offline or right-to-left behaviour. | Names one of the two areas with a generic test, but does not describe what is asserted on the device. | Names a test that takes a capture offline, reconnects, and checks for no duplicate or lost record, and a test that checks the proof-of-delivery screen mirrors in right-to-left mode, both run on real devices. | Meets the three bar and also adds a test for a job reassigned while offline and a test for mixed-direction text on the signature and barcode controls. |

Red flags: Plans emulators or a generic device list with no real handset models.; Skips the desert no-signal route or treats the pilot as observation only, with no defect re-test before sign-off.; Tests offline or right-to-left behaviour by reading the code rather than on the real devices.; Adds device coverage or screens beyond the agreed workstreams without a change request.

### Data engineer

**Read replicas that leave write behaviour unchanged** [MUST] · clause 5.2 · tests PostgreSQL 15, Azure Database for PostgreSQL

Question: Orbitline provides read replicas and a data dictionary only, on PostgreSQL 15 in Azure Database for PostgreSQL. How would you set up the read replicas so the Client's data team reads current data while the driver app's capture writes behave exactly as before?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes replicas without saying how writes are kept unchanged. | Names read replicas on the PostgreSQL 15 instance but does not describe replica lag or a check that writes are unaffected. | Describes read replicas on Azure Database for PostgreSQL with stated replica lag, and a write-path check that a capture write returns the same result before and after the replica is added. | Meets the three bar and also sets a lag threshold for the Client's reports and names a test that replays capture writes on the primary during replica load. |

**Data dictionary built from the live schema** [MUST] · clause 5.2 · tests PostgreSQL 15, Azure Database for PostgreSQL

Question: Write the data dictionary for the DriverLink database that the Client's data team will use. What do you base each entry on, and how do you keep it from drifting when the capture and job tables change during Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a dictionary with no source or update step. | Lists tables and columns, but takes them from memory or a design document, with no check against the live schema. | Generates or checks each entry against the live PostgreSQL 15 schema, states which tables are covered (jobs, captures, dispatch reassignment), and names the step that updates it when the schema changes. | Meets the three bar and also describes a schema-diff check that fails when the dictionary is out of date. |

**Scope boundary against client-owned reporting** [nice] · clause 5.2 · tests Azure Database for PostgreSQL

Question: The Client's data team builds all reporting and BI dashboards from the DriverLink database. Where do you stop, and what do you hand over?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Offers dashboards or reports as part of the deliverable. | Says dashboards are the Client's, but does not say what the handover includes. | States that Orbitline delivers the read replicas and data dictionary only, and lists the handover items, such as the replica access details, the dictionary and the replica lag notes. | Meets the three bar and also names a written sign-off from the Client's data team that the handover is complete. |

Red flags: Builds reporting or BI dashboards from the DriverLink database, which the Client's data team owns.; Changes write behaviour on the database to suit read replicas.; Writes the data dictionary from assumptions rather than the live schema.; Extends the data work beyond read replicas and the data dictionary without a change request.

### DevOps engineer

**CI/CD pipeline for internal test track distribution** [MUST] · clause 7.1 · tests Google Play and Apple App Store, Azure AKS

Question: Set up CI/CD for the DriverLink app and backend. The CI/CD service is still open (Q1). How does a build get signed and distributed to the internal test tracks on Google Play and Apple App Store, and what do you do until Q1 closes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building the app with no mention of signing or distribution. | Describes build and distribution, but leaves Q1 unresolved or does not separate Android from iOS signing. | Explains build, signing and distribution for Android and iOS to the internal test tracks under the Client's developer accounts, and states that the tooling choice is recorded under Q1 with a stated interim step. | Meets the three bar and also names a rollback step and a test that a failed signing step blocks distribution to both platforms. |

**Backend deployment to Azure AKS in the Client's subscription** [MUST] · clause 7.1 · tests Azure AKS

Question: Deploy the Node.js 20 NestJS services to Azure AKS in the Client's subscription, with Azure Database for PostgreSQL and Redis behind them. How do you release a new version without downtime, and how do you roll back a bad one?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names AKS without describing how a release is deployed or rolled back. | Describes a deployment to AKS, but gives no rollback path or no separation between the Client's subscription and test environments. | Describes a deployment to AKS in the Client's subscription with a stated rollback, a separate test environment, and a check that the database and Redis connections are reachable after each release. | Meets the three bar and also describes a rolling-update check that shows no capture is lost during release, with the result recorded. |

**Store publishing and Android-first release for M4** [nice] · clause 7.1 · tests Google Play and Apple App Store

Question: M4 is the store release and fleet rollout. Walk through publishing the app to Google Play and Apple App Store under the Client's developer accounts, including which Android build reaches the fleet first.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the app will be published without naming the store steps or accounts. | Names both stores but does not say Android goes first or who holds the Client's developer accounts. | States the Google Play and Apple App Store steps under the Client's developer accounts, puts the Android release first for about 90 percent of the fleet, and names the approval step before M4. | Meets the three bar and also describes staged rollout percentages for the Android release and a rollback path for the iOS release. |

Red flags: Plans hosting operations after launch, which the Client's IT team owns.; Starts CI/CD without addressing the open tooling question (Q1).; Publishes under Orbitline's own developer accounts instead of the Client's.; Gates the Android release on iOS builds.

### Tech lead

**Architecture and release plan approved at M1** [MUST] · clause 4.1 · tests React Native, Node.js 20, NestJS, PostgreSQL 15, Redis, Azure AKS, Azure Database for PostgreSQL, Trakvia Kafka feed, REST and WebSocket endpoints

Question: Architecture and release plan must be approved at M1 on 19 Feb. Describe the architecture across the React Native driver app, the Node.js 20 NestJS services with PostgreSQL 15 and Redis on Azure AKS, and the Trakvia Kafka ingest, showing where each piece runs and what it owns.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the stack pieces but does not say where each runs or who owns it. | Places the app, services and ingest in a diagram, but does not separate what runs in the Client's Azure subscription from what Orbitline owns, or leaves out the Kafka ingest. | Shows the app, the NestJS services with PostgreSQL 15 and Redis on Azure AKS and Azure Database for PostgreSQL in the Client's subscription, and the Trakvia Kafka ingest, with each component's owner and the dispatch API boundary. | Meets the three bar and also gives a release plan that maps the M2, M3 and M4 milestones to the architecture components, with a risk entry for each open item. |

**Interface contracts between driver app, dispatch endpoints and ingest** [MUST] · clause 2.6 · tests NestJS, Trakvia Kafka feed, REST and WebSocket endpoints

Question: The dispatch REST and WebSocket endpoints are documented by Orbitline, and the Client's in-house team makes all console changes. How do you set the contract between the driver app, the dispatch endpoints and the live positions from the Trakvia feed so each side can change without breaking the others?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the endpoints will be documented with no owner for changes. | Names the REST and WebSocket endpoints and an owner for each, but gives no versioning or change-notice rule for the in-house console team. | States the contract for each endpoint, a versioning rule, and a change-notice step to the in-house console team before any breaking change, and names the live-position data the dispatch API receives from the Trakvia feed. | Meets the three bar and also names contract tests that run on each side before M2 and who signs off the results. |

**Decision control for open questions Q1 to Q6** [nice] · clause 4.1

Question: Six questions are still open, including the offline reassignment rule (Q5), the local store on the device (Q3), the load-test tool (Q2) and the Trakvia credential timing (Q6). For each, what is the decision date and who decides it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the open items will be resolved as the work proceeds. | Names the open items and an owner, but gives no decision date relative to the start of Build or the role each item blocks. | Names each open item with a decision date set before the role it blocks starts, such as mobile and backend on Q5 and integration and QA on Q2. | Meets the three bar and also records each decision with the rule chosen and the changes that follow for the affected workstreams in a tracked log. |

Red flags: Approves an architecture at M1 that leaves the offline reassignment rule (Q5) or the local store decision (Q3) unassigned.; Lets the team add a customer-facing shipment tracking website or route optimisation without a change request.; Presents a plan that exceeds the budget flag without a trim or change request.; Commits Orbitline to making console changes that the Client's in-house team is responsible for.

### Delivery manager

**Budget and scope control against the SOW before kickoff** [MUST] · clause 4.1

Question: The staffing plan is 35.3 percent over the SOW estimate (128.5 person-weeks against 95), and the budget flag says trim scope or raise a change request before kickoff on 8 Feb. Which items would you trim or move to change requests, and how do you present that to the Client before kickoff?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports the budget as a number with no proposed trim or change request. | Names the 35.3 percent overrun and says a change request is needed, but gives no scope item to trim or no date to raise it before kickoff. | Names the overrun (128.5 against 95 person-weeks), lists at least one scope or staffing choice to trim or move to a change request, and sets a date before the 8 Feb kickoff for the Client's decision. | Meets the three bar and also shows the effect of each option on the M2 (16 Apr) and M4 (14 May) milestones and on the Build peak of 12.25 FTE. |

**Client dependency tracking** [MUST] · clause 4.1

Question: Trakvia Kafka credentials and a test topic are due by the end of Week 2, and 40 pilot drivers plus a depot supervisor are due for the Al Ain field pilot. How do you track each Client dependency, and what do you do when one is late?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans no tracking for Client-provided items. | Lists the Client items but has no owner, due point or escalation step. | Names each Client item with its owner and due point (end of Week 2 for Trakvia access, before the field pilot for drivers and supervisor), and a written escalation step to the Client's named contact if it slips. | Meets the three bar and also sets a weekly status check on each item with a fallback plan that protects the M2 and M3 dates. |

**Milestone and pilot sign-off governance** [nice] · clause 4.1

Question: Walk through how you track M2 (16 Apr, feature-complete on internal test tracks), M3 (30 Apr, pilot with 40 drivers signed off) and M4 (14 May, store release and fleet rollout), including who signs off each one.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the milestones with no owner or sign-off. | Names the milestones and a sign-off for each, but not the entry criteria or how pilot defects feed into M3. | States each milestone's entry criteria, names who signs it off on the Client and Orbitline side, and shows that pilot defects from the ride-alongs must be closed before M3. | Meets the three bar and also sets a go or no-go check before M4 that covers store approval on Google Play and Apple App Store and fleet rollout readiness. |

Red flags: Starts Inception with the 35.3 percent budget flag unresolved.; Assumes the Trakvia credentials and test topic will arrive on time, with no written confirmation.; Folds post-launch maintenance into this agreement instead of a separate support agreement.; Reports milestone status without the open defect log from the field pilot.

## Onboarding milestones

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Knows the four driver workflows (jobs, navigation, proof of delivery, exceptions) and has repository and device access. | Signed access checklist and a written list of the four driver workflows with the data captured at each step. | W1 |
| End of week 1 | Fri 26 Feb 2027 | Has a design note for the offline capture queue that flags the local store (Q3) and the reassignment rule (Q5) as pending decisions. | Design note reviewed by the tech lead, with both open questions marked and a single decision point in the code. | W2 |
| End of week 2 | Fri 05 Mar 2027 | Runs the driver app on a real Android device and a real iOS device in English and Arabic. | Screen captures from each device showing right-to-left layout on the proof-of-delivery screen. | W3 |
| Day 30 | Tue 23 Mar 2027 | All four driver workflows run on the internal test tracks in line with M2. | Internal test track build with the four workflows passing the agreed UI tests, and the open defect count reviewed with the QA engineer. | P2 |

### Backend engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has access to the Client's Azure subscription sandbox and has read SOW clauses 2.4 and 2.6. | Access confirmed, and a one-page note listing the NestJS modules for jobs, captures and reassignment. | W4 |
| End of week 1 | Fri 12 Feb 2027 | The PostgreSQL 15 capture table has a client-supplied unique key. | Migration reviewed, with a test showing that a repeated insert returns the existing record. | W4 |
| End of week 2 | Fri 19 Feb 2027 | The dispatch REST and WebSocket contract is published with a versioning rule and a change-notice step. | Contract document shared with the in-house console team, with a version tag on each endpoint. | W6 |
| Day 30 | Tue 09 Mar 2027 | Capture and dispatch services run on Azure AKS in the Client's subscription and pass the build-phase test set. | Build-phase test report showing zero duplicate captures under retry. | P2 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Knows the load profile of about 1,150 devices reporting every 30 seconds and the three-times, two-hour target. | Written load profile summary signed off by the tech lead. | W5 |
| End of week 1 | Fri 26 Feb 2027 | Trakvia Kafka access is confirmed in writing, or an approved recorded feed is in place as a stand-in. | Written confirmation of credentials and test topic from the Client, or a recorded feed sample approved as a stand-in. | W5 |
| End of week 2 | Fri 05 Mar 2027 | Position and engine-event normalisation are built as separate, testable components. | Unit tests for each normaliser passing on the recorded feed sample. | W5 |
| Day 30 | Tue 23 Mar 2027 | The ingest service publishes live truck positions to the dispatch API during Build. | Dispatch API receives positions with freshness recorded, and the load-test tool decision (Q2) is logged. | P2 |

### QA engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Holds the real-device list for 6 Android and 2 iOS devices and knows the handset models are still open (Q4). | Device inventory with the Android handset models marked as pending Q4. | W7 |
| End of week 1 | Fri 12 Feb 2027 | The first automated UI tests for the four driver workflows run on one Android device. | Test run report from that device, shared with the mobile team. | W7 |
| End of week 2 | Fri 19 Feb 2027 | The desert no-signal ride-along route and the defect logging template are ready. | Route list with at least 3 routes including the desert no-signal route, and the log template approved by the delivery manager. | W8 |
| Day 30 | Tue 09 Mar 2027 | Automated UI tests run on the full device set before M2. | Test run covering the 6 Android and 2 iOS devices, with any failures logged. | P2 |

### Data engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Understands the scope: read replicas and a data dictionary only, with reporting dashboards owned by the Client's data team. | Signed scope note listing reporting and BI dashboards as out of scope. | W10 |
| End of week 1 | Fri 26 Feb 2027 | A draft data dictionary is built from the live PostgreSQL 15 schema on Azure Database for PostgreSQL. | Draft dictionary generated from the live schema and reviewed with the backend engineer. | W10 |
| End of week 2 | Fri 05 Mar 2027 | Read replicas are set up without changing capture write behaviour. | Replica lag report and a write-path check showing unchanged write results. | W10 |
| Day 30 | Tue 23 Mar 2027 | The data dictionary and read replicas are handed to the Client's data team during Build. | Handover record accepted by the Client's data team. | P2 |

### DevOps engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has access to the Client's developer accounts for Google Play and Apple App Store, and the CI/CD tooling question (Q1) is logged as blocking. | Account access checklist agreed with the Client, with Q1 recorded as blocking. | W9 |
| End of week 1 | Fri 26 Feb 2027 | A CI/CD plan covers build, signing and distribution to internal test tracks, with the tooling choice recorded. | Approved plan naming the tool chosen under Q1. | W9 |
| End of week 2 | Fri 05 Mar 2027 | The backend deployment pipeline deploys the services to Azure AKS in the Client's subscription. | A successful deployment to the non-production AKS environment, with a tested rollback. | W9 |
| Day 30 | Tue 23 Mar 2027 | Android and iOS builds reach the internal test tracks from the pipeline. | A build on each platform delivered to the internal test tracks from the pipeline. | P2 |
| Day 30 | Tue 23 Mar 2027 | The store release checklist for Google Play and Apple App Store is ready for M4. | Store listing and release checklist approved by the Client's account owners. | P4 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has reviewed SOW clauses 2.1 to 2.6 and 7.1 and the full stack list. | Written list of each stack item with the role that owns it. | W12 |
| End of week 1 | Fri 12 Feb 2027 | A draft architecture for the M1 approval covers the app, the NestJS services and the Trakvia ingest. | Architecture document reviewed by the delivery manager. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Each open question Q1 to Q6 has a decision owner and a decision date set before the role it blocks starts. | Decision log with an owner and a date for each question. | W12 |
| Day 30 | Tue 09 Mar 2027 | Leads the build-phase design reviews and the interface contracts between the driver app, dispatch and ingest. | Contract review minutes with sign-offs from the mobile, backend and integration leads. | P2 |

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | The team has the SOW, the staffing plan and the budget flag in front of it, with the overrun of 35.3 percent (128.5 against 95 person-weeks) noted. | Budget decision memo on trim or change request, shared before kickoff. | W11 |
| End of week 1 | Fri 12 Feb 2027 | A Client dependency log lists the Trakvia access, the pilot drivers and the depot supervisor, each with an owner and a due point. | Log reviewed with the Client's named contact. | W11 |
| End of week 2 | Fri 19 Feb 2027 | M1 architecture and release plan approval is scheduled with named sign-off owners. | Sign-off invitation and approver list for M1. | P1 |
| Day 30 | Tue 09 Mar 2027 | M2 status is reported with open defects, and the field pilot schedule is confirmed. | Status report to the Client covering M2 readiness and the M3 pilot schedule. | P2 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 10.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
