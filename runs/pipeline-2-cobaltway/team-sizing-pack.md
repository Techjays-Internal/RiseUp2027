# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 19:27 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **123.5 person-weeks** against the SOW estimate of 95 (+30%).
- **Budget flag:** Plan is 30.0% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11.25 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | 1 | 2.25 | 2 | · | 24 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 2.4, 2.6, 5.2 |
| DevOps engineer | mid | 1 | 1 | · | 1 | 12 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 7.1 |
| QA engineer | mid | 0.25 | 1.75 | 1.5 | · | 17.5 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 6.1, 6.2, 6.3 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 2.75 | 2.5 | · | 27 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3 |
| **Team FTE** | | **4.25** | **11.25** | **9.5** | **3** | **123.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Dispatcher web console changes | Frontend engineer | client owned | 2.6 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance | - | later phase | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | third party owned | 8.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should be used for build, signing and distribution (for example Azure DevOps or GitHub Actions)? (blocks: DevOps engineer)
- **Load-test tool:** Which tool should be used for the telematics ingest load test, and is a Kafka test topic able to take 3x volume? (blocks: QA engineer, Integration engineer)
- **On-device offline storage:** Which local database or storage library should the React Native app use for offline queuing? (blocks: Mobile engineer)
- **Navigation and maps provider:** Which maps and navigation provider should the driver app use for in-app navigation? (blocks: Mobile engineer)

## Workstreams found in the SOW

- **W1 Project management** (Delivery manager, S, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead
- **W2 Technical leadership and architecture** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead
- **W3 Driver app (jobs, navigation, proof of delivery, exceptions)** (Mobile engineer, M, P2, P3) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W4 Offline-first capture and conflict-safe sync** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job
- **W5 English and Arabic localisation with RTL layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W6 Backend services (jobs, proof of delivery, sync)** (Backend engineer, M, P1, P2, P3) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure AKS, Azure Database for PostgreSQL  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W7 Dispatch REST and WebSocket API** (Backend engineer, M, P2, P3) · clause 2.6 · stack: REST and WebSocket endpoints  
  > Orbitline delivers documented REST and WebSocket endpoints for it
- **W8 Read replicas and data dictionary** (Backend engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15, Azure Database for PostgreSQL  
  > Orbitline provides read replicas and a data dictionary only
- **W9 Trakvia telematics ingest (Kafka stream, normalisation, live positions)** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds)
- **W10 Telematics ingest load test at 3x fleet volume** (QA engineer, S, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W11 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models
- **W12 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W13 CI/CD, deployment pipelines and store release** (DevOps engineer, M, P1, P2, P4) · clause 7.1 · stack: Azure AKS, Google Play and Apple App Store  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Plan-versus-estimate variance handling** [MUST] · clause 4.1

Question: The staffing plan for Cobaltway DriverLink comes to 123.5 person-weeks against a 95 person-week SOW estimate, which is 30% over. What do you do before kickoff, and who do you need to involve?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not treat the overage as a problem to resolve, or proposes absorbing it without telling the client. | Mentions trimming scope or raising a change request but gives no owner, no sequence and no link to specific phases or roles. | Names both options (trim scope, raise a change request), identifies which phases or roles drive the overage, says who must approve it and that it is settled before kickoff. | As three, and lays out at least two options with their person-week effect and states which milestone content (M2 or M3) is affected under each option. |

**Milestone risk tracking and escalation across M1 to M4** [MUST] · clause 4.1

Question: DriverLink has four milestones: M1 architecture and release plan approved, M2 feature-complete app on internal test tracks, M3 pilot with 40 drivers in the Al Ain depot signed off, M4 store release and fleet rollout. Which risks would you track for these, and what triggers escalation to the Client?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives generic risks (scope creep, resource shortage) with no tie to a DriverLink milestone, and no trigger. | Names one or two project-specific risks but gives no owner or no escalation trigger for them. | Names at least three project-specific risks tied to specific milestones (for example the unresolved offline storage choice before M2, depot and driver access for M3, store accounts for M4), each with an owner and a measurable trigger. | As three, and also says how the risk list is reviewed with the tech lead, states the escalation path on the Client side, and gives an example of a risk that moves a milestone date versus one that only moves scope. |

**Field pilot coordination with the Client** [nice] · clause 6.2

Question: The pilot needs 40 drivers at the Al Ain depot and Orbitline ride-alongs on at least 3 routes, including one desert route with no signal. What do you need from Cobaltway, and what must be agreed before the pilot starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention driver or depot access, route selection or sign-off criteria. | Mentions driver access or routes but not both, and does not define what sign-off at M3 means. | Lists driver and depot access, the three routes including the no-signal desert route, device availability from the Client, and a written sign-off criterion for M3 agreed before the pilot begins. | As three, and also states how pilot defects are triaged and who on the Client side accepts a defect as fixed, and what happens to pilot days lost to weather or no-signal conditions. |

**Store release coordination under Client accounts** [nice] · clause 7.1

Question: Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts. What do you arrange with Cobaltway, and in what order, so that M4 store release is not blocked?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention that the accounts belong to the Client or what access is needed. | Says access to the Client's accounts is needed but gives no owner or timing relative to the build phase. | States that access and roles on both Client developer accounts are requested early, names who at the Client grants it, and schedules a store submission rehearsal before the M4 window. | As three, and also names store review lead time as a schedule risk with a fallback, and says who at Orbitline holds signing responsibilities versus the Client. |

Red flags: Describes status reporting without naming a milestone, owner or date trigger.; Treats the 30% budget overage as the Client's or the tech lead's problem to resolve.; Commits to milestone dates without checking feasibility with the tech lead.

### Tech lead

**Architecture and release plan for M1** [MUST] · clause 4.1

Question: M1 requires an approved architecture and release plan. For DriverLink, which decisions must be in that document, and which of the open decisions (offline storage on the device, maps and navigation provider, CI/CD service, load-test tool) do you close first and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic architecture document with no DriverLink-specific decision and does not mention the open decisions. | Names some open decisions but gives no order, no criteria and no owner for closing them. | Names the four open decisions, orders them by what they block (for example the offline storage choice blocks the mobile sync work, the CI/CD choice blocks the devops engineer), and states a selection criterion for each. | As three, and also says what evidence will be gathered to decide (a spike, a Client constraint, a cost check), who signs off at the Client, and what changes in the plan if a decision slips. |

**Offline sync design that avoids duplicates and lost records** [MUST] · clause 2.2

Question: Drivers lose signal on desert routes. When signal returns, the app must sync without duplicates or lost records, including when dispatch reassigned the job in the meantime. How would you split responsibility for this between the app and the backend services, and what rule decides a conflict?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the app will retry uploads, with no mention of duplicates or of the reassigned-job conflict. | Addresses duplicates or the reassignment conflict but not both, or names no rule that decides the outcome. | Describes a unique client-generated identifier per record so repeats are recognised, states which side decides when a job was reassigned (the server) and what the driver sees, and says what happens to work already captured offline on the reassigned job. | As three, and also covers partial uploads of photos and signatures, ordering of queued actions, and a test scenario the QA engineer can run for the reassigned-job case. |

**Telematics ingest capacity reasoning** [MUST] · clause 6.3

Question: Trakvia reports from about 1,150 devices every 30 seconds, and ingest must be load-tested at 3 times that volume for 2 hours without message loss. What message rates does that imply, and which design choices in the ingest service would you review first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot estimate a rate, or states a rate that is off by an order of magnitude. | Estimates roughly 38 messages a second today but does not derive the 3x figure, or lists design choices with no link to message loss. | States about 38 messages a second now and about 115 at 3x, and names at least two design choices tied to no message loss (when offsets are committed, handling of slow consumers or restarts). | As three, and also states how loss would be detected at the end of the 2-hour run (counts in versus counts out) and flags the open question of whether the Kafka test topic can take 3x volume. |

**Bilingual and right-to-left delivery quality** [nice] · clause 2.3

Question: The app ships in English and Arabic with full right-to-left layout. What do you put in the definition of done for any screen so that Arabic is not left to the end?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats Arabic as translation of text only, to be done at the end. | Mentions mirrored layout but sets no per-screen check or owner. | Adds a per-screen done check covering mirrored layout, Arabic text with numbers and mixed-direction content, and text length differences, reviewed on a device before a screen is accepted. | As three, and also assigns who reviews Arabic wording, includes the barcode and signature capture screens in the check, and makes the check part of the automated or review gate. |

Red flags: Proposes an architecture with no stated rule for the reassigned-job conflict.; Picks technologies for the open decisions by preference without stating criteria.; Plans to add scope covered by the Client's separately owned systems into the design.

### Backend engineer

**Sync and proof-of-delivery services on Node.js 20 with NestJS** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: A driver's app uploads a proof of delivery after signal returns, and the request is retried three times because the response was lost. Describe how a NestJS service on Node.js 20 handles this so there is one record, and what it returns if dispatch has reassigned the job meanwhile.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the service will accept the request each time, or says retries are the app's problem. | Mentions deduplication but does not say on what key or where it is enforced, or does not address the reassigned job. | States a unique client-supplied identifier enforced by the database, returns the original result on a repeat, and returns an explicit conflict response for the reassigned job with the data the app needs to resolve it. | As three, and also covers a retry that arrives while the first request is still running, validation of a partially uploaded proof of delivery, and where in NestJS (guard, interceptor, service) each concern sits. |

**PostgreSQL 15 schema and the read-replica and data-dictionary boundary** [MUST] · clause 5.2 · tests PostgreSQL 15, Azure Database for PostgreSQL

Question: Orbitline provides read replicas and a data dictionary only, and Cobaltway's data team builds its own reports from the DriverLink database on Azure Database for PostgreSQL. How do you design and document the schema and the replica access so their queries cannot harm the live app, and how do you keep the data dictionary correct as the schema changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives Cobaltway access to the primary database, or does not mention the data dictionary. | Uses a read replica but gives no isolation of the Client's access and no process to keep the dictionary current. | Points the Client's data team to a read replica with a read-only role, notes replica lag and what it means for their reports, and ties dictionary updates to each schema change. | As three, and also limits Client query cost on the replica, names the tables or columns that are unstable during the build phase, and states how breaking schema changes are announced. |

**Redis use and failure behaviour** [nice] · clause 2.4 · tests Redis

Question: Redis sits alongside PostgreSQL 15 in the DriverLink services. Choose one thing in the jobs, proof-of-delivery, sync or live-position flow that you would keep in Redis, say what you would not keep there, and say what the service does when Redis is unavailable.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names Redis as a cache with no specific DriverLink data and no failure behaviour. | Names a specific use but gives no expiry or does not say what happens when Redis is down. | Names a specific use, says PostgreSQL stays the record for proof of delivery and sync results, gives an expiry or refresh rule, and states that the service degrades to PostgreSQL or returns a defined error when Redis is down. | As three, and also quantifies the load Redis removes from PostgreSQL, or describes how stale data would be detected by a dispatcher or driver. |

**Deploying services on Azure AKS in the Client's subscription** [nice] · clause 2.4 · tests Azure AKS

Question: The backend runs on Azure AKS in Cobaltway's subscription. What do you need from the services to deploy them safely and what is different about working in the Client's subscription rather than your own?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes deployment generally, with no mention of health checks or Client subscription constraints. | Mentions health checks or configuration but not both, and does not mention the Client's subscription. | Names readiness and liveness checks for each service, configuration and secrets kept out of the code, and access, quota or permission approvals needed from the Client. | As three, and also describes a rolling update that keeps open WebSocket connections recoverable, and a rollback step the devops engineer can run. |

**Dispatch REST and WebSocket API** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints for the Client's existing dispatcher web console, which the Client's team maintains. How do you design and document these endpoints so the Client's team can integrate without us, and what does a WebSocket client see when its connection drops and returns?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints with no documentation plan, and does not address reconnecting. | Plans documentation but does not say how changes are communicated, or addresses reconnecting without saying what the client receives. | Provides a documented contract that is reviewed with the Client's web team, states a rule for compatible and breaking changes, and says a reconnecting WebSocket client gets the current state or the missed updates and how it knows which. | As three, and also describes authentication on both REST and WebSocket, limits on live position update rates to the console, and contract tests that fail when the documentation and the service differ. |

Red flags: Cannot explain how a retried upload produces one record.; Proposes giving the Client's data team access to the primary database.; Describes WebSocket behaviour with no reconnect or missed-update handling.

### DevOps engineer

**Build, sign and distribute pipeline to internal test tracks** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: You must set up CI/CD that builds, signs and distributes the React Native app to internal test tracks for Android and iOS, before the CI/CD service itself is chosen. How do you structure the pipeline so it is independent of that choice, and what do testers receive on each build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building only, with no signing or distribution step and no platform difference. | Covers build, sign and distribute but treats Android and iOS identically, or ties the design to one service with no alternative. | Defines stages (build, test, sign, distribute) for both platforms, keeps pipeline logic in versioned scripts so the service can change, and states what testers get on each build (version, build number, change list). | As three, and also states how the same build artifact is promoted from internal test track toward store release without rebuilding, and how a broken build is blocked from distribution. |

**Store release under the Client's developer accounts** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: Orbitline publishes through Google Play and Apple App Store under the Client's developer accounts. How do you handle signing keys, account access and the release steps so that M4 is not blocked and the Client keeps control of its accounts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not say whose accounts or keys are used, or proposes using Orbitline's own accounts. | Names the Client's accounts but gives no plan for key storage or for who can press release. | States that signing credentials are held in a secret store and not in the repository, lists the roles needed on each store account, and describes a rehearsal release to a test track before M4. | As three, and also states how credentials are handed to the Client at the end, how access is revoked from Orbitline staff, and what the release checklist covers for each store. |

**Backend deployment pipeline to Azure AKS** [MUST] · clause 7.1 · tests Azure AKS

Question: You build backend deployment pipelines on Azure targeting AKS in the Client's subscription. What environments do you propose for build, pilot and rollout, and how does a release move between them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names one environment or deploys manually, with no promotion rule. | Names several environments but gives no promotion criterion and no rollback. | Names the environments, states a promotion rule between them, describes an automated deployment into AKS and a rollback to the last good version, and lists the Client approvals or permissions required in its subscription. | As three, and also covers database changes in the pipeline and how they are applied safely, and a pilot-time check that the deployment is healthy before drivers use it. |

**Pipeline failure and rollback readiness during the pilot** [nice] · clause 7.1 · tests Azure AKS

Question: During the pilot with 40 drivers a bad backend release reaches AKS. Walk through what you do in the first hour and what you change in the pipeline afterward.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would fix it in place and has no rollback step. | Rolls back but does not tell the team or check that the rollback worked. | Rolls back to the last good version, confirms health checks pass, informs the tech lead and delivery manager, and records a pipeline change to catch the cause. | As three, and also explains how drivers with queued offline work are protected during the incident and how the release gets a canary or staged step afterward. |

Red flags: Keeps signing keys or store credentials in the code repository.; Assumes Orbitline owns the store accounts or the Azure subscription.; Has no rollback step for backend deployments.

### QA engineer

**Telematics ingest load test at 3x fleet volume** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: You must load-test telematics ingest from the Trakvia Kafka feed at 3 times current fleet volume (about 1,150 devices reporting every 30 seconds) for 2 hours without message loss. How do you design the test, generate the load and prove no message was lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs a load generator and watches for errors, with no count of messages sent versus processed. | States the 3x and 2-hour parameters but cannot compute the rate or does not define how loss is measured. | Computes about 115 messages a second at 3x, runs for the full 2 hours, compares messages produced to messages stored, and sets pass as zero loss. | As three, and also includes a consumer restart or broker interruption in the run, raises the open question on the tool and on whether the Kafka test topic can take 3x volume, and reports duplicates separately from loss. |

**Automated UI tests on real Android and iOS devices** [MUST] · clause 6.1 · tests React Native

Question: Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus iOS. How do you select the devices, decide what is automated for the React Native app, and handle a test that fails on one handset only?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes emulators only, or does not say how devices are chosen. | Uses real devices but does not link selection to the fleet's three most common handset models or ignore the iOS share. | Gets the three most common models from the Client, includes at least 6 Android devices across them plus iOS, lists the automated flows (job accept, proof of delivery capture, exception report) and requires failures to be reproduced per handset. | As three, and also covers handset-specific camera, barcode scan and signature behaviour, tracks flaky tests separately, and checks that Arabic right-to-left screens are included in the automated run. |

**Offline and reassigned-job scenarios on devices** [nice] · clause 6.1 · tests React Native

Question: Design the device tests that show the app syncs without duplicates or lost records when signal returns and when dispatch has reassigned the job while the driver was offline.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only online behaviour or turns signal off once with no data check. | Tests going offline and back but checks only that the app does not crash, not the records. | Captures several proofs of delivery offline, restores signal, and checks the server record count with no duplicates or missing items; runs a case where dispatch reassigns the job meanwhile and checks the app's result. | As three, and also interrupts the sync mid-upload, repeats it with a repeated sync trigger, and tests with the Arabic interface. |

**Pilot ride-alongs and defect fixing** [MUST] · clause 6.2

Question: Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal. What do you prepare, what do you observe and record in the cab, and how do findings turn into fixed defects before M3 sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to observe the driver in general and has no record format or follow-up process. | Plans an observation list but has no preparation of the no-signal route or no link to defect triage. | Prepares test scripts and a record template, covers the no-signal desert route with a check on what the driver sees and the later sync, logs defects with route and device details, and follows each defect to retest. | As three, and also prioritises defects against the M3 sign-off criteria, gets driver feedback in a repeatable form, and tracks defects reopened after retest. |

Red flags: Measures load-test success by absence of errors rather than by counting messages.; Uses emulators as the only evidence for device coverage.; Plans to test offline behaviour without checking the stored records.

### Integration engineer

**Consuming the Trakvia Kafka feed reliably** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Orbitline consumes Trakvia's position and engine-event stream through Kafka from about 1,150 devices reporting every 30 seconds. How do you configure consumption so no message is lost across a service restart, and what do you do about messages processed twice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the consumer will read the topic and does not mention offsets or restarts. | Mentions committing offsets but not when relative to processing, or does not mention duplicates. | Commits offsets only after the message is processed and stored, explains that restart can reprocess messages, and makes processing safe to repeat using a device and timestamp key. | As three, and also says how consumer group scaling relates to partitions, how lag is monitored with an alert threshold, and what happens to messages that fail repeatedly. |

**Normalising position and engine-event messages** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia sends position and engine events that must be normalised before the dispatch API exposes live truck positions. What does your normalised model contain, and how do you treat malformed, late and out-of-order messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes messages through without a defined model or error handling. | Defines a model but handles only malformed messages, or states no rule for late and out-of-order ones. | Defines one model for positions and engine events with device identity and event time, rejects and records malformed messages, and ignores or stores late messages without overwriting a newer position. | As three, and also covers unit and time zone conversions, a version field for the model, and a test set built from real or sample Trakvia messages. |

**Live positions served to the dispatch API** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: Devices report every 30 seconds, and the live truck position feeds the dispatch API. How do you decide a position is stale, and what does the dispatch API show for a truck that has stopped reporting?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not define stale and shows the last position with no marker. | Defines a threshold but without relation to the 30-second reporting cycle, or has no marker in the API. | Sets a staleness threshold as a multiple of the 30-second cycle, includes the last-reported time in the data passed to dispatch, and shows a clear stale status. | As three, and also separates a silent device from a delayed feed using a feed-wide check, and says how the API consumer is told which one it is. |

**Ingest capacity at 3x fleet volume** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Ingest must hold up at 3 times the current fleet volume for 2 hours without message loss. Which parts of your ingest service become the bottleneck first, and how do you find that before the formal load test?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the service will scale without saying what limits it. | Names a bottleneck (consumer, database writes) but has no way to measure it. | Estimates about 115 messages a second at 3x, names the likely limits (consumer throughput, database write rate, normalisation cost), and measures each with a test earlier than the formal run. | As three, and also describes backpressure behaviour when the downstream store is slow, how lag recovers after a pause, and agrees the test topic and tool with QA. |

Red flags: Commits offsets before processing is complete.; Overwrites a newer position with an older message.; Cannot say how the service shows that a message was lost or processed twice.

### Mobile engineer

**Offline-first capture and conflict-safe sync in React Native** [MUST] · clause 2.2 · tests React Native

Question: In the React Native driver app, a driver captures three proofs of delivery in a desert area with no signal, and dispatch reassigns one of those jobs. Describe how the app queues the work, syncs when signal returns without duplicates or lost records, and what the driver sees for the reassigned job.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the app will upload when online, with no queue design, no duplicate protection and no reassigned-job behaviour. | Describes a queue and retry but not identifiers for duplicates, or does not say what happens to the reassigned job. | Assigns a unique identifier to each captured record on the device, queues in the order of capture, retries safely, handles the server's conflict response for the reassigned job, and tells the driver what happened to the captured work. | As three, and also covers the app being killed mid-upload, large photo uploads resuming, queue size limits on the device, and a visible sync status the driver can trust. |

**Proof of delivery capture: photo, signature and barcode scan** [MUST] · clause 2.1 · tests React Native

Question: Drivers capture proof of delivery with a photo, a signature and a barcode scan. How do you structure these in React Native on handsets in the Cobaltway fleet, and what do you do when a capture step fails, for example the camera does not open or the scan does not read?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the three captures with no failure handling and no device consideration. | Handles failures for one capture but not all three, or has no idea about handset differences. | Describes each capture as a step with a defined fallback (retake, manual code entry, reason for no signature), keeps the captured data locally until it is synced, and tests on the fleet's common handsets. | As three, and also controls photo size and storage use on low-end devices, handles permission denial and interrupted captures, and ties each capture to the job record so it cannot attach to the wrong job. |

**English and Arabic with right-to-left layout** [MUST] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout. In the React Native app, how do you build screens so Arabic works from the start, and which screens in the driver flow are most at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to translate strings at the end and does not mention mirrored layout. | Mentions mirrored layout but not text, number and icon direction, or no screen is named as at risk. | Builds with direction-aware layout from the first screen, keeps all text in translation files, and names at-risk screens (job list, proof of delivery with signature, barcode scan overlays, mixed Arabic and Latin text such as job numbers). | As three, and also states how the app switches language and direction at runtime, how navigation and back gestures mirror, and the checks run on a device in Arabic before a screen is done. |

**Android-first delivery on the fleet's handsets** [nice] · clause 2.1 · tests React Native

Question: Android is primary, about 90 percent of the fleet, with iOS also supported. How do you decide what to build and test on Android first without letting the iOS version fall behind?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds Android only and leaves iOS to the end. | Builds both but does not say how the iOS version is kept in step or tested. | Develops shared code for both platforms, tests each feature on Android handsets first and on iOS in the same cycle, and keeps a list of platform-specific differences. | As three, and also uses the fleet's most common handset models to set performance and memory limits, and names features where behaviour on iOS differs (permissions, background behaviour). |

Red flags: Has no unique record identifier on the device for offline captures.; Treats right-to-left support as a text translation task only.; Assumes constant connectivity for core driver flows.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Read the SOW, the staffing plan and the phase milestones M1 to M4, and meet the tech lead and the Client's project contact. | A one-page summary of milestones, owners and Client contacts is shared with the team and confirmed by the tech lead. | W1 |
| End of week 1 | Fri 12 Feb 2027 | Agree with the Client how the budget variance (plan over the SOW estimate) is resolved, by scope trim or change request. | A written decision or a change request draft with person-week effect, sent to the Client for approval. | W1 |
| End of week 2 | Fri 19 Feb 2027 | Set up the risk and decision log, including the open decisions on CI/CD service, load-test tool, offline storage and maps provider, each with an owner and a decision date. | A shared log with all four decisions, an owner for each and a target date, reviewed with the tech lead. | P1 |
| Day 30 | Tue 09 Mar 2027 | Run a regular status cadence against the Build phase plan and agree the pilot requirements with the Client for the Al Ain depot. | Status reports issued on the agreed cadence, and a pilot requirements note listing drivers, depot access and routes signed off by the Client contact. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Review the SOW stack and workstreams and list the architecture decisions needed for M1, including the four open decisions. | A decision list with options, owner and the workstreams each decision blocks, shared with the delivery manager. | W2 |
| End of week 1 | Fri 12 Feb 2027 | Draft the architecture covering mobile, backend services, telematics ingest and the sync conflict rule for reassigned jobs. | A draft architecture document with a data flow for ingest and sync, reviewed by the backend and integration engineers. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Close the open decisions and finalise the architecture and release plan for the M1 approval. | Recorded decisions for each open item with reasons, and an architecture and release plan submitted to the Client for M1 approval. | P1 |
| Day 30 | Tue 09 Mar 2027 | Establish engineering standards for review and for definition of done, including the right-to-left check and the offline sync tests. | A written definition of done in use on merged work, and a review record for at least one mobile and one backend change. | W2 |

### Backend engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Get access to the repositories and the Client's Azure subscription environment, and read the SOW clauses for the backend services and API. | Access confirmed by logging in to each system, and a note listing any permissions still missing. | W6 |
| End of week 1 | Fri 12 Feb 2027 | Draft the data model for jobs, proof of delivery and sync records on PostgreSQL 15, with the data dictionary format agreed. | A reviewed schema draft and a first data dictionary page for each table, reviewed by the tech lead. | W8 |
| End of week 2 | Fri 19 Feb 2027 | Define the dispatch REST and WebSocket contract and the sync endpoint behaviour for retries and reassigned jobs. | A written API contract with the conflict response defined, reviewed by the tech lead and the mobile engineer's counterpart. | P1 |
| Day 30 | Tue 09 Mar 2027 | Have a first NestJS service deployed to AKS in the build environment, backed by PostgreSQL and Redis, with the sync endpoint tested for repeat requests. | A running deployment with passing automated tests showing a repeated upload creates one record, and a link to the deployment pipeline run. | W6 |

### DevOps engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Get access to the Client's Azure subscription and the Client's Google Play and Apple App Store accounts, or the request for them. | A list of access requests with the Client approver for each, and confirmation of any granted. | W13 |
| End of week 1 | Fri 12 Feb 2027 | Prepare the CI/CD options for the open service decision with criteria, and define the pipeline stages independent of the service. | A short options note and a stage diagram (build, test, sign, distribute, deploy) sent to the tech lead for the decision. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Define the environments and the release plan inputs for the M1 release plan, including store release steps and signing key handling. | A release plan section reviewed by the tech lead and included in the M1 submission. | P1 |
| Day 30 | Tue 09 Mar 2027 | Have the app pipeline distributing builds to the internal test tracks and a backend deployment pipeline deploying to AKS. | A build installed from an internal test track on one Android and one iOS device, and a backend deployment run recorded with a rollback tested once. | W13 |

### QA engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Read the SOW clauses on testing (device tests, pilot ride-alongs, ingest load test) and the staffing plan. | A checklist of the three test obligations with the pass criterion for each, shared with the tech lead. | W11 |
| End of week 1 | Fri 12 Feb 2027 | Request from the Client the fleet's three most common handset models and the list of devices available for testing. | A written device list of at least 6 Android devices covering the three models, plus the iOS devices, with source and owner. | W11 |
| End of week 2 | Fri 19 Feb 2027 | Draft the test strategy covering real-device UI tests, offline and reassigned-job scenarios, the ingest load test design and the pilot ride-along plan. | A test strategy document reviewed by the tech lead, with the open load-test tool and test topic questions raised with the owner. | P1 |
| Day 30 | Tue 09 Mar 2027 | Have the first automated UI tests running on real devices against an internal test track build. | A recorded test run on at least two handset models with results and any failures logged as defects. | W11 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Read the architecture and the SOW integration clause, and get access to the Trakvia feed documentation and a sample of messages. | Access confirmed and a sample set of position and engine-event messages saved for development. | W9 |
| End of week 1 | Fri 26 Feb 2027 | Define the normalised model for positions and engine events and the rules for malformed, late and out-of-order messages. | A model document reviewed by the tech lead and backend engineer, and a test set of sample messages covering each rule. | W9 |
| End of week 2 | Fri 05 Mar 2027 | Have a consumer reading the Trakvia Kafka feed in a development environment with offsets committed after processing. | A run that survives a deliberate restart with no lost messages and repeated messages handled, with counts recorded. | W9 |
| Day 30 | Tue 23 Mar 2027 | Expose live truck positions to the dispatch API with a staleness marker and agree the load-test approach with QA. | A demo of live positions through the API, and a joint note with QA on the test topic and expected rate at 3x volume. | W9 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get the app repository, the architecture document and device access, and read the SOW clauses on the driver app, offline sync and localisation. | The app builds and runs on one Android and one iOS device, and a note lists open questions on storage and maps provider. | W3 |
| End of week 1 | Fri 26 Feb 2027 | Design the offline queue and the sync flow with the tech lead and backend engineer, including the reassigned-job response. | A reviewed design note with the record identifier, queue order, retry rule and conflict handling, and the offline storage decision recorded. | W4 |
| End of week 2 | Fri 05 Mar 2027 | Build the first driver flow (job list and job detail) with English and Arabic and right-to-left layout in place. | A demo on a device in both languages showing mirrored layout, and a merged change reviewed by the tech lead. | W5 |
| Day 30 | Tue 23 Mar 2027 | Have proof of delivery capture (photo, signature, barcode scan) working offline and syncing against the backend in the build environment. | A demo capturing proofs with signal off and syncing with signal on, with the server showing the correct record count and a build on an internal test track. | W4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
