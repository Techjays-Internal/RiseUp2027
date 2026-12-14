# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:26 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **106 person-weeks** against the SOW estimate of 95 (+11.6%).
- **Budget flag:** Plan is 11.6% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | · | 1.25 | 1 | · | 12 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 5.2 |
| DevOps engineer | mid | · | 1 | · | · | 8 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 7.1 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 2.75 | 2.5 | 0.25 | 27.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3, 7.1 |
| QA engineer | mid | · | 1.5 | 1.5 | 0.25 | 15.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2, 6.3 |
| **Team FTE** | | **2** | **10** | **8.5** | **2.5** | **106** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Dispatcher web console changes (done by the Client's in-house web team) | Frontend engineer | client owned | 2.6 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance under a separate support agreement | Backend engineer | later phase | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | ML engineer | third party owned | 8.2 |

## Workstreams found in the SOW

- **W1 Driver app (jobs, navigation, proof of delivery, exceptions)** (Mobile engineer, M, P2, P3) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first capture and conflict-safe sync** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records when signal returns
- **W3 English and Arabic localisation with right-to-left layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services, including documented dispatch REST and WebSocket endpoints** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15 (Azure Database for PostgreSQL), Redis, Azure (AKS), REST and WebSocket endpoints  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure (AKS, Azure Database for PostgreSQL) in the Client's subscription.
- **W5 Trakvia telematics ingest and live truck positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds)
- **W7 Telematics ingest load test at 3x fleet volume** (QA engineer, S, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Before M3, Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W8 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models
- **W9 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W10 CI/CD and backend deployment pipelines on Azure** (DevOps engineer, M, P2) · clause 7.1 · stack: CI/CD and backend deployment pipelines on Azure, Azure (AKS)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W11 Store publishing under the Client's developer accounts** (Mobile engineer, S, P4) · clause 7.1 · stack: Google Play and Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W12 Read replicas and data dictionary for the Client's data team** (Backend engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15 (Azure Database for PostgreSQL)  
  > Orbitline provides read replicas and a data dictionary only.
- **W13 Project management** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W14 Technical leadership and architecture** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone sign-off planning (M1 to M4)** [MUST] · clause 4.1

Question: DriverLink has four milestones: M1 architecture and release plan approved, M2 feature-complete app on internal test tracks, M3 pilot with 40 drivers in the Al Ain depot signed off, M4 store release and fleet rollout. For M3, what evidence do you assemble, who at Cobaltway signs, and what do you do if the pilot still has open defects?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the milestones but names no evidence and no Cobaltway signatory, and does not say what happens to open defects. | Names either the evidence or a signatory, but not both, and gives no rule for open defects. | Names the M3 evidence (pilot results from the 40 drivers, ride-along findings, ingest load-test result, defect list with severities), names a Cobaltway signatory agreed in advance, and states which open defects block sign-off. | Does everything in three, and also agrees the sign-off criteria in writing before the pilot starts and explains how a slip in M3 would move M4 and what the Client is told. |

**Handling the over-budget plan** [MUST] · clause 4.1

Question: The computed plan is 106.0 person-weeks against a SOW estimate of 95.0, which is 11.6% over, and the peak is 10.0 FTE in Build. Before kickoff, what do you do, and what do you tell Cobaltway?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes to absorb the overrun silently, or to change the plan numbers without a Client decision. | Says the overrun must be raised but offers only one option (trim scope or ask for more budget) with no reasoning. | States the variance with the figures, presents both options (trim scope or raise a change request) to the Client before kickoff, and names which workstreams drive the Build peak. | Does everything in three, and also describes the effect of each option on the milestones, asks for a written Client decision, and records it as an open item with an owner until it is closed. |

**Tracking Client-side dependencies** [nice] · clause 7.1

Question: Orbitline publishes under the Client's Google Play and Apple App Store developer accounts and hosts on Azure in the Client's subscription. Which Client-side access and decisions do you need, by which phase, and how do you track them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a generic answer such as 'ask the client for access' with no items or phases. | Names some items (store accounts or Azure subscription) but not when each is needed or who owns it. | Lists the store accounts, Azure subscription access, Trakvia feed access and pilot depot access, each with a Cobaltway owner and the phase in which it is needed, in a register reviewed at status meetings. | Does everything in three, and also defines escalation when an item is late and links each item to the milestone it would delay. |

**Pilot risk management** [nice] · clause 6.2

Question: The pilot has 40 drivers in the Al Ain depot, with ride-alongs on at least 3 routes including a desert route with no signal. What are the top three pilot risks and how do you manage them before and during the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names generic risks (delays, bugs) with no link to the pilot or any mitigation. | Names pilot-specific risks (such as the no-signal route) but gives no mitigation or owner. | Names at least three pilot-specific risks (such as loss of signal on the desert route, driver adoption, defect backlog before M3), and gives a mitigation and an owner for each. | Does everything in three, and also sets trigger points (for example a defect count) that cause escalation to Cobaltway, and a daily pilot check-in with defined outputs. |

Red flags: Reports status as green without pointing to milestone evidence.; Would absorb the budget variance without telling the Client.; Treats the staffing plan numbers as negotiable internally instead of raising a change request.

### Tech lead

**Architecture and release plan for M1** [MUST] · clause 4.1

Question: M1 requires the architecture and release plan to be approved. What goes into the DriverLink architecture document, and which decisions must be made before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives generic layers (app, server, database) with no project-specific decisions. | Names the main components (React Native app, NestJS services on AKS, Trakvia ingest) but not the decisions or the risks. | Names the components and at least three decisions with reasons: how offline captures sync without duplicates, how the Trakvia feed reaches the dispatch API, how REST and WebSocket endpoints are split, and how builds go to internal test tracks and then the stores under the Client's accounts. Names the top risk for each. | Does everything in three, and also says what the Client must approve at M1 and what would be cut first if the over-budget plan has to be trimmed. |

**Reviewing the offline sync design** [MUST] · clause 2.2

Question: A mobile engineer proposes last-write-wins for syncing offline captures. The SOW says sync must have no duplicates or lost records when signal returns. In design review, what do you ask, and what would you accept?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts or rejects the proposal without giving a reason. | Says last-write-wins can lose data but offers no alternative or test. | Names a concrete failure (for example an exception report overwritten, or a retry creating a duplicate), asks for a conflict rule per record type and a unique id per capture for safe retries, and asks for a test showing no duplicates or lost records after an interrupted sync. | Does everything in three, and also proposes example rules (captures append-only, job status decided by the server) and asks for proof under signal loss in the middle of a sync. |

**Telematics path to the dispatch API** [MUST] · clause 2.5

Question: Trakvia reports about 1,150 devices every 30 seconds, and live truck positions must reach the dispatch API. Where do you draw the boundary between the ingest service and the backend services, and what happens when the Kafka feed lags or the consumer restarts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes ingest and backend as one block, with no boundary and no failure behaviour. | Draws a boundary but does not say what happens on lag or restart. | Separates ingest (consume, normalise) from the backend (serve positions through REST and WebSocket), says the consumer resumes without losing messages after a restart, and says how lag is detected and what dispatch sees while it lags. | Does everything in three, and also ties the design to the 3x load-test criterion before M3 and says which interface contract the integration and backend engineers must agree first. |

**Build-to-release continuity** [nice] · clause 7.1

Question: CI/CD builds, signs and distributes to internal test tracks, and Orbitline publishes under the Client's store accounts. How do you make sure a build that reaches M2 can become the M4 store release without rework?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'we will publish at the end' with no link between the test-track builds and the store release. | Says the same pipeline should be used for both but not how signing or accounts differ. | Says the same signed build path is used from internal test tracks to the stores, names where signing credentials live under Client control, and lists store-side steps to complete before M4. | Does everything in three, and also defines a release checklist reviewed at M2, with a rollback step for the fleet rollout. |

Red flags: Gives architecture answers with no reference to the project's offline, telematics or store-release constraints.; Dismisses the no-duplicates, no-lost-records requirement as an edge case.; Cannot say which decisions the Client must approve at M1.

### Backend engineer

**NestJS services on Node.js 20 with retry-safe writes** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: DriverLink's backend is Node.js 20 services using NestJS. How would you structure modules for jobs, proof-of-delivery submissions and dispatch, so that a duplicate submission from an app retrying after offline sync is handled safely?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single controller or generic layers, and does not address duplicate submissions. | Describes separate modules for jobs, submissions and dispatch, but handles duplicates only vaguely ('check if it exists'). | Describes separate NestJS modules with clear responsibilities, requires a client-generated unique id on each submission, and returns the same result when it is repeated, with the check enforced in the database as well as in code. | Does everything in three, and also explains how interrupted multi-part submissions (record then photo) are completed on retry, and how the module tests would prove it. |

**Dispatch REST and WebSocket endpoints** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints for the dispatcher console, which the Client's in-house web team builds against. How do you decide what goes over REST versus WebSocket, and what do you hand the web team so they can work without asking you?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not distinguish REST from WebSocket, or leaves documentation until after the console work starts. | Puts live updates on WebSocket and other calls on REST, but gives no handover content. | Puts live truck positions and job status pushes on WebSocket and job and driver operations on REST, and hands over documentation with request and response examples, error responses and reconnect behaviour. | Does everything in three, and also states how a breaking change is announced to the web team and how the documentation is kept in step with the code. |

**PostgreSQL 15 data model for sync-safe records** [MUST] · clause 2.4 · tests PostgreSQL 15 (Azure Database for PostgreSQL)

Question: Design the tables for jobs, proof-of-delivery captures and sync status in PostgreSQL 15 on Azure Database for PostgreSQL, so that a retried capture can never create a second row. Which constraints and indexes do you add?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists tables without constraints, or relies only on application code to avoid duplicates. | Adds a primary key and foreign keys but no constraint that prevents a repeated capture. | Adds a unique constraint on the client-generated capture id, foreign keys from captures to jobs, and indexes for the main lookups (jobs by driver and status), and explains how a conflicting insert is handled. | Does everything in three, and also covers keeping history of status changes, and the migration approach that avoids downtime on a change after the app is in use. |

**Redis for live data** [nice] · clause 2.4 · tests Redis

Question: About 1,150 devices report every 30 seconds. Which DriverLink data belongs in Redis and which in PostgreSQL, and what happens to the service if Redis is lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'cache everything in Redis' or gives no split between the two stores. | Gives a split (latest positions in Redis, records in PostgreSQL) but not what happens when Redis is lost. | Puts short-lived data such as latest truck positions in Redis and records that must not be lost in PostgreSQL, and says Redis can be rebuilt from the feed or database and the service degrades without losing records. | Does everything in three, and also gives expiry choices with reasons, and says how the WebSocket endpoint behaves while Redis is recovering. |

**Running services on Azure AKS in the Client's subscription** [nice] · clause 2.4 · tests Azure (AKS)

Question: The services run on AKS in Cobaltway's own Azure subscription. What access do you need from Cobaltway's IT before the first deployment, and how do configuration and secrets reach your NestJS services without being stored in the repository?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the Client's subscription or says secrets can be kept in the repository. | Asks for subscription access but does not say what level or how secrets are supplied. | Names the specific access needed (a limited-role account for deployment, database access to the Azure-hosted PostgreSQL) and says configuration and secrets are injected at deploy time and never committed. | Does everything in three, and also says how access is removed or reduced after handover, and how a failed deployment is rolled back. |

**Read replicas and data dictionary for the Client's data team** [nice] · clause 5.2 · tests PostgreSQL 15 (Azure Database for PostgreSQL)

Question: Orbitline provides read replicas and a data dictionary only. What do you set up so the Client's data team can query the DriverLink database without slowing driver sync, and what goes in the data dictionary?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives the data team access to the primary database, or does not mention a dictionary. | Sets up a read replica but gives no access controls and a vague dictionary ('table names'). | Provides a read-only replica with read-only credentials, says replica lag is monitored, and lists in the dictionary each table and column with its meaning, type, units and allowed values. | Does everything in three, and also says how the dictionary is updated when the schema changes and how heavy queries on the replica are limited. |

Red flags: Relies on application code alone to prevent duplicate records.; Proposes to give the Client's data team access to the primary database.; Offers to build reports for the data team beyond the replicas and data dictionary.

### DevOps engineer

**Mobile build, sign and distribute pipeline** [MUST] · clause 7.1 · tests CI/CD and backend deployment pipelines on Azure

Question: The SOW requires CI/CD that builds, signs and distributes the React Native app to internal test tracks, for both Android and iOS. Describe the pipeline stages for one commit, and where the signing credentials live.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes builds run by hand on a developer machine, or keeps signing credentials in the repository. | Describes automated build and distribution but signing is manual or the credential location is not stated. | Describes stages for each platform (build, test, sign, distribute to internal test tracks), keeps signing credentials in a secured store outside the repository, and says who can trigger a signed build. | Does everything in three, and also numbers builds so testers can tell which version they have, and says how a bad build is withdrawn from the test tracks. |

**Backend deployment pipelines on Azure** [MUST] · clause 7.1 · tests CI/CD and backend deployment pipelines on Azure, Azure (AKS)

Question: Design the deployment pipeline for the NestJS services onto AKS in the Client's Azure subscription. What gates a change before it reaches the pilot environment, and how do you roll back?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes manual deployment, or has no gate and no rollback. | Automates deployment but has no test gate, or rollback is 'redeploy the old version' with no detail. | Describes automated stages with a test gate before deployment, separate environments, deployment into AKS in the Client's subscription, and a tested rollback to the previous version. | Does everything in three, and also covers database changes during deployment, health checks that stop a bad rollout, and a record of what version is running in each environment. |

**AKS environments and access in the Client's subscription** [nice] · clause 2.4 · tests Azure (AKS)

Question: You need working AKS environments in Cobaltway's subscription before the build phase pipelines can deploy. What do you request from Cobaltway's IT, in what order, and how do you keep access limited?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Asks for full owner access without explaining why, or does not list any requests. | Lists some requests (subscription, cluster) but not the order or the access limits. | Lists the requests in order (subscription access, cluster and database environments, pipeline identity), asks for the least access needed for each, and names who at Cobaltway approves. | Does everything in three, and also defines how environments are described in code so they can be recreated, and what is checked when access is handed back. |

**Signing credentials and secrets handling** [nice] · clause 7.1 · tests CI/CD and backend deployment pipelines on Azure

Question: Builds are signed for stores that belong to the Client's developer accounts. Who holds the signing credentials, how does the pipeline use them, and what happens if one is lost or exposed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the credentials are held on a team member's own machine or in the repository. | Says credentials are in a secured store but does not say who owns them or what happens if lost. | Says the credentials belong to the Client's accounts and are held in a secured store the pipeline reads at build time, with named people who can access them, and gives a recovery step for loss or exposure. | Does everything in three, and also logs each use of the credentials and describes how they are rotated without blocking a release. |

Red flags: Stores signing credentials or secrets in the repository or on a personal machine.; Relies on manual deployments with no rollback.; Requests broader Client subscription access than the pipeline needs, with no reason.

### Integration engineer

**Consuming the Trakvia Kafka feed** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Orbitline consumes Trakvia's position and engine-event stream: about 1,150 devices reporting every 30 seconds, which is about 38 messages per second. How do you design the consumer so no message is lost when it restarts, and how do you handle messages that arrive twice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes reading messages in a loop with no mention of restarts or duplicates. | Mentions tracking position in the feed but not when it is committed, or does not cover duplicates. | Says position in the feed is committed only after a message has been processed and stored, so a restart resumes without loss, and handles repeats by using a unique key per device and time so reprocessing is safe. | Does everything in three, and also says how consumers scale with the feed's partitions, and what is done with messages that fail processing so they are kept and not blocking the stream. |

**Normalising position and engine events** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia's position and engine events must be normalised before they reach the dispatch API. How do you define the normalised shape, and what do you do with a message that is malformed, late or out of order?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes the feed through unchanged, or has no rule for bad messages. | Defines a normalised shape but drops bad messages silently, or does not handle late or out-of-order messages. | Defines the normalised shape with agreed fields and units, keeps the device time as well as the received time, quarantines malformed messages with a reason, and ignores older positions arriving after a newer one. | Does everything in three, and also versions the normalised shape so the backend can change safely, and reports counts of rejected messages for dispatch operations. |

**Ingest resilience under 3x fleet volume** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Before M3, Orbitline load-tests telematics ingest at 3 times current fleet volume for 2 hours without message loss. What do you build into the ingest service so that test passes, and how will you see it falling behind?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the service 'should handle it' with no design change or measurement. | Mentions scaling or batching but names no measurement of falling behind. | States the target rate (about 115 messages per second at 3x), names the measure of falling behind (lag in the feed and processing time), and describes a specific design response such as batching writes or adding consumers. | Does everything in three, and also explains how to find the bottleneck by stage, and agrees test acceptance details with the QA engineer ahead of time. |

**Exposing live truck positions to the dispatch API** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: The ingest service exposes live truck positions to the dispatch API. What does the interface to the backend look like, what does dispatch see when a truck stops reporting, and how do you agree it with the backend engineer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not define an interface or says dispatch reads the feed directly. | Defines an interface but does not say what dispatch sees when a truck stops reporting. | Defines the interface with fields and update behaviour, shows the age of each position so dispatch can see stale data after a set silence period, and agrees it in writing with the backend engineer. | Does everything in three, and also provides a recorded sample of feed messages so the backend engineer and QA can test without the live feed. |

Red flags: Commits feed position before the message is safely stored.; Silently drops malformed or late messages.; Has no way to measure that ingest is falling behind.

### Mobile engineer

**Offline-first capture and conflict-safe sync** [MUST] · clause 2.2 · tests React Native

Question: A driver on the desert route with no signal captures 12 proofs of delivery (photo, signature, barcode scan). The phone reconnects twice during sync before it completes. How do you design the local queue and sync so the server ends with no duplicates and no lost records?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Saves a capture only after a successful network call, or retries blindly, and does not mention duplicates or interrupted syncs. | Describes a persistent local queue that retries on reconnect, but does not explain how duplicates are prevented or how an interrupted sync resumes. | Describes a persisted queue, a client-generated unique id per capture so retries are safe, resuming after interruption, marking a record as synced only after server confirmation, and a stated rule for a conflict such as a job reassigned while the phone was offline. | Does everything in three, and also uploads large photos separately from record data, shows the driver which items are pending or synced, and tests by cutting signal and killing the app mid-sync. |

**Proof of delivery, navigation and exceptions** [MUST] · clause 2.1 · tests React Native

Question: Design the proof-of-delivery flow in the DriverLink React Native app: photo, signature, barcode scan and exception reporting. Android is primary (about 90 percent of the fleet) and iOS is also supported. What does the driver do if a barcode will not scan, and what do you test on low-end Android handsets?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the screens but gives no behaviour for a failed scan and no handset testing. | Covers the screens and a manual fallback for a failed scan, but testing on handsets is only 'test on a few phones'. | Describes the capture steps and a fallback for failed scans (manual entry with a reason recorded), a way to report an exception on the same job, and tests on low-end Android handsets for camera, memory and scan speed, with Android treated as primary. | Does everything in three, and also covers what happens if the driver leaves mid-flow (draft preserved), photo size limits for slow sync, and a plan to check iOS behaviour for each flow. |

**English and Arabic with right-to-left layout** [nice] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout. Walk through what changes for a job list, a signature screen and a barcode scan overlay when the language switches to Arabic.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Only translates strings and does not mention layout direction. | Mirrors layouts but misses directional icons, or mixed-direction text such as job ids. | Mirrors layout and directional icons, handles mixed English and Arabic text (job ids, plate numbers) inside right-to-left text, keeps strings out of code, switches language without losing an in-progress capture, and checks both languages on a device. | Does everything in three, and also allows for longer Arabic text overflowing layouts, number and date formats, and review of Arabic wording by a native speaker before the pilot. |

**Store publishing under the Client's developer accounts** [nice] · clause 7.1 · tests Google Play and Apple App Store

Question: Orbitline publishes the app through Google Play and the Apple App Store under Cobaltway's developer accounts. What do you need from Cobaltway before the M4 release, and what could block it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes Orbitline's own accounts will be used, or does not mention access. | Lists store listing material but does not mention account roles, signing or review time. | Names the access needed in the Client's accounts, who holds the signing credentials, store review time, listing and privacy declarations, and says the build is first proven on internal test tracks. | Does everything in three, and also plans a staged release to the fleet, defines how a faulty release is stopped, and prepares for a store rejection before M4. |

Red flags: Treats offline as an error state instead of the normal case.; Saves captures only after a network call succeeds.; Treats Arabic as a translation task only, with no layout work.

### QA engineer

**Automated UI tests on real devices** [MUST] · clause 6.1 · tests React Native

Question: Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, and also covers iOS. How do you choose the devices, which flows do you automate first, and what stays manual?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes emulators only, or chooses devices without reference to the fleet. | Uses real devices but chooses by convenience and has no priority order for flows. | Asks Cobaltway for fleet handset data to pick the three most common models, runs at least 6 Android devices covering them, automates proof-of-delivery capture, offline-then-sync and English and Arabic right-to-left screens first, and names what stays manual. | Does everything in three, and also adds iOS devices, runs the suite on every build in the pipeline, and reports flaky tests and device-specific failures separately. |

**Telematics ingest load test at 3x fleet volume** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: Before M3, ingest must be load-tested at 3 times current fleet volume for 2 hours without message loss. The fleet is about 1,150 devices reporting every 30 seconds. What rate do you generate, how do you prove that no message was lost, and what do you do if one is?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs a short burst, or does not say how loss would be measured. | Gives a rate or a duration but no method to compare messages sent with messages stored. | Calculates about 38 messages per second now and about 115 at 3x, runs the full 2 hours, reconciles messages sent with messages stored by unique id, records feed lag, and on a loss reports the failing window to the integration engineer and reruns the full test. | Does everything in three, and also mixes position and engine events, restarts a consumer during the run, and attaches the results report as M3 evidence. |

**Field pilot ride-alongs** [MUST] · clause 6.2

Question: Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal. How do you prepare, what do you observe in the cab, and how do you record findings?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to watch the driver generally and take informal notes. | Plans specific routes and some observations, but has no checklist and no way to link findings to defects. | Agrees the 3 routes with the depot including the no-signal desert route, prepares a checklist (captures made offline, sync after signal returns, barcode scans, Arabic screens), records timestamps and device model, and logs each finding as a defect with route and steps. | Does everything in three, and also compares what the driver sees with what the backend recorded after sync, and shares findings with the team the same day. |

**Pilot defect triage** [nice] · clause 6.2

Question: During the pilot with 40 drivers in the Al Ain depot, 15 defects are reported in one day. How do you triage them and decide which must be fixed before M3 sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Fixes defects in the order they arrived, with no severity. | Assigns severities but without criteria tied to driver impact or data loss. | Defines severity by impact (lost or duplicated records and blocked deliveries first), groups duplicates, assigns owners, and proposes which block M3 for agreement with the delivery manager. | Does everything in three, and also retests each fix on the same device and route where it failed, and reports open defects trending by day. |

Red flags: Tests only on emulators.; Cannot say how message loss would be detected.; Treats the no-signal route as optional.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the SOW and staffing plan, and the open budget variance (106.0 against 95.0 person-weeks) is logged as an open item with its two options and an owner. | Risk log entry showing the variance, the options (trim scope or raise a change request) and a named owner, and kickoff notes listing a Cobaltway owner for each milestone M1 to M4. | P1 |
| End of week 1 | Fri 12 Feb 2027 | A Client dependency register exists covering developer accounts, Azure subscription access, Trakvia feed access and pilot depot access. | Register shared with Cobaltway showing each item with an owner and the phase it is needed in. | W13 |
| End of week 2 | Fri 19 Feb 2027 | The M1 approval pack (architecture and release plan) is submitted to Cobaltway, with the Client's decision on the budget variance recorded. | Submission email with the pack, and a written Client decision on the variance filed in the project record. | P1 |
| Day 30 | Tue 09 Mar 2027 | A regular status cadence is running against M2 with risks, dependencies and the forecast. | Two consecutive status reports issued to Cobaltway showing M2 forecast, open dependencies and top risks with owners. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has repository and environment access and has read the SOW clauses behind every workstream. | Access confirmations for the repository and the Client environments, and a one-page list of workstreams with their SOW clauses. | W14 |
| End of week 1 | Fri 12 Feb 2027 | Draft architecture covers offline sync, the backend services on AKS, Trakvia ingest and the release path to the stores. | Draft architecture document circulated to the team with decisions and open risks marked. | W14 |
| End of week 2 | Fri 19 Feb 2027 | Architecture and release plan submitted for M1 approval after team review. | Review comments resolved in the document and written Cobaltway approval for M1 recorded. | P1 |
| Day 30 | Tue 09 Mar 2027 | Engineering standards and code review are in operation and the first changes have reached the internal test environment through the pipeline. | Written review checklist in use, and merged changes from at least two engineers visible in the pipeline history. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has repository access and a limited-role account for the Client's Azure environment, and has read the SOW clauses for the backend and the read replicas. | Access confirmation messages and a short note listing the backend scope and the data dictionary scope. | W4 |
| End of week 1 | Fri 26 Feb 2027 | A NestJS service runs locally against PostgreSQL 15 and Redis, with the first job endpoint merged. | Merged change with tests passing in the pipeline and a short run-through shown to the tech lead. | W4 |
| End of week 2 | Fri 05 Mar 2027 | First dispatch REST and WebSocket endpoints are documented and reviewed by the tech lead. | Endpoint documentation with request and response examples and review comments closed. | W4 |
| Day 30 | Tue 23 Mar 2027 | A read replica with read-only credentials exists and a first data dictionary covers all tables built so far. | Replica connection test with a read-only account, and a data dictionary listing each table and column with meaning and type. | W12 |

### DevOps engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has named access to the repositories and the Client's Azure subscription at the least level needed. | Access list approved by the tech lead and Cobaltway IT, showing the role granted to each identity. | W10 |
| End of week 1 | Fri 26 Feb 2027 | The mobile build pipeline produces a signed build from the main branch. | Pipeline run log and a signed build artefact, with signing credentials held in a secured store outside the repository. | W10 |
| End of week 2 | Fri 05 Mar 2027 | A build is distributed to the internal test tracks and installed by testers. | Internal test track listing showing the build number, and confirmation from a tester that it installed and launched. | W10 |
| Day 30 | Tue 23 Mar 2027 | The backend pipeline deploys the NestJS services to AKS in the Client's subscription, and a rollback has been exercised. | Deployment log for a service on AKS and a recorded rollback to the previous version. | W10 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has Trakvia feed documentation and non-production access, and has read the SOW on the telematics ingest. | Access confirmation from Cobaltway and Trakvia, and a note listing the message types in the feed. | W5 |
| End of week 1 | Fri 26 Feb 2027 | A consumer reads the Trakvia Kafka feed in a non-production environment and logs message counts. | Log showing message counts per message type for a continuous run, with no loss on a restart. | W5 |
| End of week 2 | Fri 05 Mar 2027 | The normalised shape for position and engine events is agreed with the tech lead and the backend engineer. | Written interface description with fields and units, signed off in review comments by both. | W5 |
| Day 30 | Tue 23 Mar 2027 | Live truck positions reach the dispatch API with throughput measured against about 1,150 devices reporting every 30 seconds. | Test run output showing messages received, stored and lag, and positions visible through the dispatch API. | W5 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | The React Native app skeleton builds and runs on a real Android device and an iOS device. | Screen recording of the skeleton running on both devices and the merged skeleton in the repository. | W1 |
| End of week 1 | Fri 26 Feb 2027 | First vertical slice works: assigned job list to job detail on a device. | Merged change with tests passing, and a demo to the tech lead on a real device. | W1 |
| End of week 2 | Fri 05 Mar 2027 | A prototype offline queue keeps captures through app kill and loss of signal, and sync does not create duplicates. | Test run showing a capture made offline, the app killed, and exactly one record on the server after signal returns. | W2 |
| Day 30 | Tue 23 Mar 2027 | Proof of delivery (photo, signature, barcode scan) works end to end including offline. | Recording of a proof of delivery captured offline and synced, plus passing automated test on a device. | W1 |
| Day 30 | Tue 23 Mar 2027 | The main driver screens display in English and Arabic with right-to-left layout. | Screenshots of the main screens in both languages on a device, reviewed by the tech lead. | W3 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | A test device inventory exists with at least 6 real Android devices covering the fleet's three most common handset models. | Device list showing model and OS version, matched to the handset data supplied by Cobaltway. | W8 |
| End of week 1 | Fri 26 Feb 2027 | A test plan traces to SOW clauses 6.1 to 6.3 and lists the flows to automate first. | Test plan reviewed by the tech lead, with each test area linked to a clause. | W8 |
| End of week 2 | Fri 05 Mar 2027 | The first automated UI test runs on real devices from the pipeline. | Pipeline run result showing the test passing on at least two physical devices. | W8 |
| Day 30 | Tue 23 Mar 2027 | A draft ingest load-test plan states the 3x volume, 2 hour duration and the method to prove no message loss. | Plan agreed with the integration engineer showing the target message rate and the reconciliation method. | W7 |
| Day 30 | Tue 23 Mar 2027 | A ride-along plan covers at least 3 routes, including a desert route with no signal, with an observation checklist. | Route plan agreed with the delivery manager and the depot, and the checklist stored with the test plan. | W9 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
