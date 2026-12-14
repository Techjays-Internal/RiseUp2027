# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:34 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **105.5 person-weeks** against the SOW estimate of 95 (+11.1%).
- **Budget flag:** Plan is 11.1% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **9.75 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| DevOps engineer | mid | 1 | 1 | · | · | 10 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 7.1 |
| Backend engineer | mid | · | 1 | 1 | · | 10 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 2.75 | 2.5 | 0.25 | 27.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3, 7.1 |
| QA engineer | mid | · | 1.5 | 1.25 | 0.25 | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2 |
| **Team FTE** | | **3** | **9.75** | **8.25** | **2.5** | **105.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Changes to the dispatcher web console | Frontend engineer | client owned | 2.6 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Procuring and installing devices and phone mounts | - | client owned | 5.3 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance | - | later phase | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | out of scope | 8.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should be used for the mobile build, sign and distribute pipelines and the Azure backend deployment pipelines? (blocks: DevOps engineer)
- **Load-test tool:** Which load-test tool should be used for the 3x fleet volume, 2-hour telematics ingest test? (blocks: Integration engineer, QA engineer)
- **Offline local database:** Which local storage or database should the React Native app use for the offline capture queue? (blocks: Mobile engineer)
- **UI test automation tool:** Which automation framework or device farm should be used for UI tests on the real Android and iOS devices? (blocks: QA engineer)

## Workstreams found in the SOW

- **W1 Driver app: jobs, navigation, proof of delivery, exceptions** (Mobile engineer, M, P2, P3) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first capture queue and sync with conflict handling** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job while the driver is offline.
- **W3 English and Arabic localisation with right-to-left layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services for jobs, proof of delivery and sync, including dispatch REST/WebSocket endpoints and read replicas with data dictionary** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Node.js 20 with NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL), REST and WebSocket endpoints  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W5 Trakvia telematics ingest, normalisation, live positions and 3x volume load test** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds)
- **W6 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W7 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal, and fix pilot defects before M3.
- **W8 CI/CD and backend deployment pipelines on Azure** (DevOps engineer, M, P1, P2) · clause 7.1 · stack: Azure (AKS, Azure Database for PostgreSQL)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W9 Store publishing and fleet rollout release** (Mobile engineer, S, P4) · clause 7.1 · stack: Google Play and Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W10 Project management** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W11 Technical leadership** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance and change control** [MUST] · clause 4.1

Question: The staffing plan for Cobaltway DriverLink comes out 11.1% over the SOW estimate before kickoff. Walk us through what you do in the first days: what you check, what options you put to the client, and what you will not do.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overrun silently or cutting QA or testing effort without naming the trade-off; does not mention a change request. | Says the overrun should be raised with the client but gives no options and does not say what evidence supports the request. | Names at least two options (trim scope or raise a change request), says which workstream or phase drives the overrun, and says the decision is taken with the client before kickoff. | Meets the 'three' bar and also quantifies the effect of each option on the milestones M1 to M4, and says how the agreed decision is recorded and tracked afterwards. |

**Milestone governance for pilot sign-off** [MUST] · clause 6.2

Question: M3 is a pilot with 40 drivers in the Al Ain depot, including a desert route with no signal, and pilot defects must be fixed before sign-off. How do you plan, run and evidence the sign-off with Cobaltway?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes sign-off as a meeting at the end of the pilot; does not mention defect criteria, the no-signal route or who signs. | Mentions a defect list and a client sign-off but gives no entry or exit criteria and does not cover the no-signal route. | Defines exit criteria (for example defects fixed or accepted by severity), names the client signatory, includes the desert no-signal route in the evidence, and says how defects are tracked daily during the pilot. | Meets the 'three' bar and also describes a fallback if criteria are not met by the deadline, including what is escalated and to whom. |

**Open decision and dependency tracking** [MUST] · clause 4.1

Question: Four tool choices are still open: the CI/CD service, the load-test tool, the local database for the app's offline queue, and the UI test automation tool. How do you make sure each is decided in time and does not block the engineers?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the engineers will decide themselves when needed; names no owner or deadline. | Lists the open decisions and says they need to be decided, but does not tie any of them to the role or the phase it blocks. | Assigns each decision an owner and a decide-by point tied to the role it blocks and the phase that role starts in, and says unresolved items are reported in status. | Meets the 'three' bar and also describes what the team does in the meantime (for example technology-neutral work) and how a late decision is converted into a schedule risk with a stated impact. |

**Release readiness under client-owned accounts** [nice] · clause 7.1

Question: Orbitline publishes DriverLink through Google Play and the Apple App Store under the Client's developer accounts. What do you arrange with Cobaltway before the store release in the Rollout phase, and how do you track it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the team can publish without client involvement; does not mention account access. | Mentions that client account access is needed but gives no timing and no owner. | Names the access and approvals needed from the Client for both stores, sets a request date well before the release phase, and names who on each side owns it. | Meets the 'three' bar and also lists what happens if a store review is rejected or delayed, and how the fleet rollout plan reacts. |

Red flags: Treats the budget overrun as the delivery team's problem to hide rather than a decision for the client.; Cannot name the four milestones or what each one requires as evidence.; Promises dispatcher console work, BI dashboards or hosting operations after launch to the client without a change request.; Reports status only as 'on track' without naming a risk, owner or date.

### Tech lead

**End-to-end architecture for M1** [MUST] · clause 4.1

Question: For M1 you must get an architecture and release plan approved. Describe the architecture you would propose for DriverLink, covering the React Native app, the NestJS services, the Trakvia Kafka feed and the dispatch API, and name the two riskiest interfaces.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes components as a list without showing how data flows between app, backend, Trakvia feed and dispatch API. | Shows the data flow but misses one of the four parts, or names no risky interface. | Shows the flow across all four parts, names two risky interfaces with a reason each (for example offline sync and the telematics volume), and says what is decided at M1 versus later. | Meets the 'three' bar and also ties each risk to a test or proof-of-concept done in the Build phase with a stated pass condition. |

**Offline sync conflict design review** [MUST] · clause 2.2

Question: A driver completes a delivery offline, and while offline dispatch reassigns that job to another driver. When signal returns, what should happen to the proof of delivery, and how do you review the design so records are neither duplicated nor lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the latest write wins without discussing the proof of delivery already captured. | Recognises that the conflict must be detected and that the record must be kept, but does not say who resolves it or how duplicates are prevented. | Keeps the captured record, flags the reassignment conflict to dispatch for resolution, uses a unique client-generated identifier to prevent duplicates on retry, and names the test that proves it. | Meets the 'three' bar and also covers partial uploads of photo and signature, retry ordering and what the driver sees, and says how both app and backend implementations are reviewed against the same rules. |

**Tool decisions with explicit criteria** [MUST] · clause 4.1

Question: The CI/CD service, load-test tool, offline local database and UI test automation tool are not yet chosen. Pick one of them and show how you would decide, including what you would test first.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a favourite tool without criteria. | Gives general criteria (cost, popularity) without tying them to DriverLink constraints. | Gives criteria tied to the project (for example Azure subscription owned by the Client, real Android and iOS devices, 3x telematics volume, offline use with no signal), and names a short trial that decides it. | Meets the 'three' bar and also says who must agree, how the choice is recorded, and what it costs to reverse. |

**Load test acceptance for the telematics ingest** [nice] · clause 2.5

Question: The ingest must handle 3x the fleet's volume (about 1,150 devices reporting every 30 seconds today) in a 2-hour test. What pass criteria would you require before accepting it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the test passes if the system does not crash. | Names throughput as the criterion but does not derive the target rate or name a second measure. | Derives the target (about 3,450 devices, roughly 115 messages per second), and sets criteria for sustained throughput, no lost or duplicated positions and live-position delay across the full 2 hours. | Meets the 'three' bar and also requires resource usage and recovery after a feed interruption to be reported, and says what is changed if the test fails. |

**Pilot defect triage and quality gate** [nice] · clause 6.2

Question: During the field pilot, defects arrive from ride-alongs on at least 3 routes. How do you triage them, decide what must be fixed before M3 and keep fixes from breaking the app?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says all defects are fixed in the order reported. | Uses severity labels but does not say what must be fixed before M3 or how fixes are regression-tested. | Defines severity levels, states which must be fixed before M3, requires the real-device automated tests to pass on each fix, and names who decides acceptance. | Meets the 'three' bar and also describes how pilot defects are grouped by root cause, and how the no-signal route findings feed back into offline sync tests. |

Red flags: Proposes technology outside the agreed stack or revisits the stack without a reason tied to a requirement.; Cannot explain how duplicates and lost records are prevented in offline sync.; Takes on dispatcher web console, BI dashboard or route optimisation work.; Decides tool choices alone without recording criteria or consulting the affected role.

### DevOps engineer

**Mobile build, sign and distribute pipeline** [MUST] · clause 7.1

Question: DriverLink needs a pipeline that builds, signs and distributes the React Native app for Android and iOS to internal test tracks before the M2 milestone. Describe the stages, where signing credentials live, and how a tester gets a build.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single build step with no signing or distribution stage. | Covers build, sign and distribute for one platform only, or keeps signing credentials in the source repository. | Covers build, sign and distribute for both Android and iOS, keeps signing credentials in a protected secret store outside the code, and says how testers receive each build on internal test tracks. | Meets the 'three' bar and also describes build versioning, traceability from a tracked build back to a code change, and what happens if signing fails. |

**Backend deployment pipeline on Azure** [MUST] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: The backend runs on Azure (AKS and Azure Database for PostgreSQL) inside the Client's subscription. How do you design the deployment pipeline, including what you need from Cobaltway before the first deployment?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes deploying manually from a developer machine; does not mention the Client's subscription. | Describes an automated pipeline but assumes full access to the subscription and does not list what is needed from Cobaltway. | Describes an automated pipeline deploying to AKS with database changes applied to Azure Database for PostgreSQL, lists the access and permissions to request from Cobaltway, and separates environments. | Meets the 'three' bar and also uses least-privilege access in the Client's subscription, and describes a rollback path for a failed release including the database. |

**Choosing the CI/CD service with criteria** [MUST] · clause 7.1

Question: The CI/CD service has not been chosen. What criteria would you use for DriverLink and what would you check before recommending one?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a favourite service without criteria. | Lists generic criteria such as cost and familiarity without linking them to the project. | Ties criteria to the project (mobile builds with signing for both stores, deployment to Azure in the Client's subscription, Client-owned developer accounts), and names a short trial to check them. | Meets the 'three' bar and also says who at Cobaltway and Orbitline must approve and how the choice is documented for the team. |

**Release gating and verification** [nice] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: A backend release goes to AKS and fails a health check after deployment. What does your pipeline do, and what evidence do you leave for the team?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says someone would investigate after users report problems. | Runs a health check but has no automatic action on failure. | Runs health checks after deployment, rolls back automatically or stops the rollout on failure, and records the result in the pipeline output for the team. | Meets the 'three' bar and also includes a gate that blocks promotion to the next environment and notifies the owner with the failing check named. |

Red flags: Stores signing keys or secrets in the source repository or shared chat.; Plans ongoing hosting operations after launch as part of this engagement.; Insists on a specific tool without checking Client subscription and account constraints.; Cannot describe how a failed deployment is rolled back.

### Backend engineer

**NestJS services for jobs, proof of delivery and sync** [MUST] · clause 2.4 · tests Node.js 20 with NestJS

Question: Design the NestJS service on Node.js 20 that receives completed deliveries synced from drivers' phones after they were offline. How do you structure modules and validate payloads, and how do you stop the same delivery being stored twice if the app retries?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single endpoint that inserts whatever it receives; no validation or retry handling. | Validates the payload but handles retries only by checking whether a record exists in application code with no unique constraint. | Separates modules for jobs, proof of delivery and sync, validates payloads, and uses a client-generated unique identifier enforced by a database constraint so a retry returns the existing record. | Meets the 'three' bar and also handles the case where the job was reassigned while the driver was offline, returning a conflict that dispatch can resolve. |

**PostgreSQL 15 schema, read replicas and data dictionary** [MUST] · clause 2.4 · tests PostgreSQL 15

Question: Cobaltway's data team will build their own reports from DriverLink's PostgreSQL 15 database using read replicas and a data dictionary you provide. How do you model jobs and proof of delivery, protect the primary, and write the dictionary?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a table list without keys or relationships; does not mention replicas or the dictionary. | Gives a schema with keys and indexes but does not explain replica use or what the dictionary contains. | Gives a schema with keys, constraints and indexes for the main queries, directs reads from the data team to the read replica, and says the dictionary lists each table and column with meaning and allowed values. | Meets the 'three' bar and also covers replication lag for readers, a read-only role for the data team and how schema changes update the dictionary. |

**Dispatch REST and WebSocket endpoints** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: The in-house team will build all dispatcher console changes and depends on your documented REST and WebSocket endpoints. How do you design, document and version them so they can work without you?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the endpoints will be explained verbally when asked. | Documents REST endpoints but says nothing about WebSocket messages or versioning. | Documents both REST endpoints and WebSocket messages with request and response examples and error cases, and says how breaking changes are versioned. | Meets the 'three' bar and also describes reconnect behaviour and missed-message recovery for WebSocket clients and contract tests that check the documentation matches behaviour. |

**Redis for live data** [nice] · clause 2.4 · tests Redis

Question: Where in DriverLink would you use Redis, for example for live truck positions pushed to dispatch, and what happens when a cached value is stale or Redis is unavailable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says Redis will cache everything for speed; no expiry or fallback. | Names a use and an expiry but does not say what happens when Redis is down. | Names a specific use, sets an expiry tied to the 30-second reporting interval, and falls back to PostgreSQL or an explicit 'unknown' state when Redis is unavailable. | Meets the 'three' bar and also keeps the source of truth in PostgreSQL, and says how cache invalidation is tested. |

**Azure hosting of the backend** [nice] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Your services run on AKS with Azure Database for PostgreSQL in the Client's subscription. What do you build into the services so they deploy and run cleanly there?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the services will run on the developer's machine and be moved later. | Mentions configuration through environment variables but not health checks or the managed database connection. | Provides health checks, configuration by environment, graceful shutdown and connection settings for Azure Database for PostgreSQL, and agrees with the DevOps engineer what the deployment pipeline needs from the services. | Meets the 'three' bar and also handles database connection limits and reconnects during failover, and logs in a form the Client can search. |

Red flags: Builds or proposes work on the dispatcher web console, BI dashboards or route optimisation.; Relies on application-only checks to prevent duplicate records.; Leaves WebSocket behaviour or the data dictionary undocumented.; Treats the read replica as writable or lets reporting queries hit the primary.

### Integration engineer

**Consuming the Trakvia Kafka feed at the stated rate** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: About 1,150 devices report every 30 seconds through Trakvia's Kafka feed. What message rate does that mean, and how do you design the consumer so no positions or engine events are lost if it restarts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot estimate the rate, or consumes without tracking progress. | Estimates roughly 38 messages per second but does not explain how progress is tracked after a restart. | Estimates about 38 messages per second, commits progress only after a message is processed, and explains that a restart resumes from the last committed position. | Meets the 'three' bar and also handles reprocessing after a restart without duplicate side effects, and sets up lag monitoring with an alert threshold. |

**Normalisation of position and engine events** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: The feed carries position and engine events from devices. How do you normalise them for the dispatch API, and how do you treat malformed, duplicate, out-of-order or missing messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes messages through unchanged and assumes all are valid. | Maps fields to one internal format but has no handling for malformed or duplicate messages. | Defines one internal format, rejects malformed messages to a reviewable store, discards duplicates, and uses device timestamps to handle out-of-order messages. | Meets the 'three' bar and also handles clock errors on devices, devices that stop reporting, and records counts of each rejection type for the team. |

**3x volume load test of the ingest** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: You must prove the ingest handles 3x the fleet's volume in a 2-hour test, and the load-test tool is not yet chosen. How do you design the test, what do you measure, and what do you do until the tool is decided?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the test is run once and passes if nothing crashes; gives no target rate. | Derives a higher target rate but measures only throughput and does not say what the 2-hour duration is for. | Derives about 3,450 devices at one message per 30 seconds (roughly 115 per second), generates that load into the Kafka topic for the full 2 hours, and measures sustained throughput, consumer lag and lost or duplicated positions. | Meets the 'three' bar and also writes the test plan so it is independent of the tool choice, injects a feed interruption, and states the pass thresholds before the run. |

**Live truck positions for dispatch** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: Dispatch needs live truck positions from the normalised feed. How do you decide what the dispatch API exposes as the current position, and what does dispatch see when a truck has stopped reporting?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Exposes the last message received with no indication of its age. | Exposes the latest position with a timestamp but has no rule for a truck that stops reporting. | Exposes the latest valid position with its device timestamp, marks a truck stale after a stated number of missed 30-second reports, and shows the stale state to dispatch. | Meets the 'three' bar and also separates engine events from positions in the interface and tests the stale rule with a simulated silent device. |

Red flags: Commits Kafka progress before processing, accepting lost messages.; Treats a 3x load test as a one-off run without a stated pass threshold.; Cannot explain how malformed or duplicate messages are kept out of dispatch.; Takes on dispatcher console or BI dashboard work.

### Mobile engineer

**Proof of delivery capture and exception reporting** [MUST] · clause 2.1 · tests React Native

Question: In the React Native driver app, a driver must capture proof of delivery with a photo, a signature and a barcode scan, or report an exception. How do you structure that flow, and what do you do on a low-end Android handset when the camera fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single screen that submits whatever is entered; no handling of camera failure or missing parts. | Covers photo, signature and scan but gives no behaviour when one part fails or is skipped. | Covers photo, signature, scan and exception reporting as defined states, saves partial progress, tells the driver which part is missing, and names how Android is tested first as about 90 percent of the fleet. | Meets the 'three' bar and also describes image size and memory limits on low-end handsets and how a failed capture is reported to dispatch. |

**Offline-first capture queue and sync** [MUST] · clause 2.2 · tests React Native

Question: A driver in a no-signal area completes several deliveries, and dispatch reassigns one of the jobs meanwhile. How do you design the app's offline queue so records sync without duplicates or loss, given that the local storage choice is still open?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Stores nothing locally or retries by resending everything; no duplicate prevention. | Queues records locally and retries but has no unique identifier per record and no conflict handling. | Queues each record with a client-generated unique identifier, syncs in order with retry, keeps the record on a reassignment conflict and shows the driver the outcome, and states what storage properties it needs without naming a product. | Meets the 'three' bar and also handles app kill during sync, partial upload of photo and signature, and a queue that survives a restart, with a test for each. |

**English and Arabic with right-to-left layout** [MUST] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout. How do you build and check the screens so Arabic is correct, including the proof-of-delivery and signature screens?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Translates strings only; layout, icons and numbers are left unchanged. | Mirrors the main layout but does not cover icons, directional gestures, numbers or mixed text. | Mirrors layout and directional icons, handles mixed Arabic and English text such as barcodes and addresses, uses translation resources for all text, and checks each screen in both languages on a device. | Meets the 'three' bar and also describes how an Arabic-speaking reviewer signs off and how new screens are checked for right-to-left in review. |

**Store publishing and fleet rollout** [nice] · clause 7.1 · tests Google Play and Apple App Store

Question: You publish DriverLink through Google Play and the Apple App Store under the Client's developer accounts for the fleet rollout. What do you prepare, and how do you handle a store rejection?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to upload on the release day with no preparation or client access. | Lists store listing items but does not cover Client account access or review time. | Prepares builds, listings and required declarations for both stores using the Client's accounts, requests access early, and allows time for store review before the rollout date. | Meets the 'three' bar and also describes a staged release on Android, how a rejection is fixed and resubmitted, and how drivers are told which version to use. |

Red flags: Uses the latest write to overwrite a proof of delivery captured offline.; Treats Arabic as a translation task only.; Cannot say how duplicate records are avoided on retry.; Plans to publish under a developer account that is not the Client's.

### QA engineer

**Automated UI tests on real devices** [MUST] · clause 6.1 · tests React Native

Question: You must run automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices. How do you plan the device set, choose which flows to automate, and handle the fact that the automation tool is not yet chosen?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans tests on emulators only, or tests one device. | Uses real devices but does not tie the Android set to the fleet's three most common models or cover iOS. | Selects at least 6 Android devices covering the three most common fleet models plus two iOS devices, automates the delivery, proof of delivery and exception flows, and states tool-independent criteria for choosing the automation tool. | Meets the 'three' bar and also describes how failures are tied to a device model, how flaky tests are handled, and how results are shown to the team on each build. |

**No-signal and sync scenarios** [MUST] · clause 6.2 · tests React Native

Question: How do you test that the app behaves correctly with no signal, including the desert route in the pilot, and that records sync without duplicates when signal returns and dispatch has reassigned a job?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests offline behaviour by turning the network off once and checking the app does not crash. | Tests offline capture and sync but does not cover duplicates or a job reassigned during the offline period. | Tests capture offline, sync on return, no duplicate or lost records and the reassignment conflict, repeated on real devices, and plans the same checks on the desert route. | Meets the 'three' bar and also tests interrupted sync, app restart mid-sync and a slow weak signal, and compares pilot findings with the automated cases. |

**Pilot ride-alongs and defect fixing** [MUST] · clause 6.2

Question: You will ride along with pilot drivers on at least 3 routes, including one desert route with no signal. What do you prepare, what do you record, and how do you get defects fixed before M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Rides along and reports problems verbally afterwards. | Records defects but without route, device, steps or severity, and without a retest. | Prepares a checklist for each route, records each defect with route, device, steps and severity, hands it to the team the same day, and retests each fix before M3. | Meets the 'three' bar and also groups defects by cause, covers the no-signal route with a plan for recording without connectivity, and reports a defect trend to the delivery manager. |

**Arabic right-to-left verification** [nice] · clause 6.1 · tests React Native

Question: The app ships in English and Arabic with right-to-left layout. How do you include Arabic in your automated UI tests and manual checks on the devices?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests the app in English only. | Runs one check in Arabic but only on one device. | Runs the core flows in both languages on the real device set and checks mirrored layout, truncated text and mixed Arabic and English content. | Meets the 'three' bar and also keeps screenshots for comparison between builds and reports layout regressions by screen. |

Red flags: Relies on emulators in place of the required real devices.; Reports pilot defects without route, device or steps to reproduce.; Skips the no-signal route.; Signs off M3 readiness without retesting the fixes.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Read the SOW, staffing plan and phase milestones M1 to M4, and meet the client contact and the tech lead. | A one-page summary of milestones, owners and the budget variance is shared with the tech lead and the client contact. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Raise the 11.1% budget variance and the four open tool decisions with the client as decisions with owners. | A decision log lists each item, owner and decide-by point, and the client has acknowledged it in writing. | W10 |
| End of week 2 | Fri 19 Feb 2027 | Agree the M1 approval path and a status reporting routine with Cobaltway. | M1 approval criteria and the status report template are agreed in writing and the first report is sent. | P1 |
| Day 30 | Tue 09 Mar 2027 | Run the Build phase with tracked risks and the Client account access for store publishing requested. | The risk log has owners and dates, and the store access request has been sent to Cobaltway and acknowledged. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Review the SOW technical clauses and the stack, and meet the delivery manager and DevOps engineer. | A list of technical risks and open questions is shared with the delivery manager. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Draft the architecture covering the app, NestJS services, Trakvia Kafka feed and dispatch API. | A reviewed architecture draft names the data flow and the two riskiest interfaces. | W11 |
| End of week 2 | Fri 19 Feb 2027 | Get the architecture and release plan ready for M1 approval with decision criteria for the open tool choices. | The architecture and release plan are submitted for M1 approval, and a criteria note exists for each open tool decision. | P1 |
| Day 30 | Tue 09 Mar 2027 | Set code review rules and the offline sync rules shared by the app and backend teams. | Review rules are in place, and a written sync rule set is agreed by the mobile and backend engineers. | W11 |

### DevOps engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Get access to the repositories and request access to the Client's Azure subscription. | Repository access works and the Azure access request is logged with Cobaltway. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Evaluate the CI/CD service against the project criteria with the tech lead. | A short trial result and a recommendation note are recorded in the decision log. | W8 |
| End of week 2 | Fri 19 Feb 2027 | Have a first pipeline that builds the app and the backend and stores signing credentials in a protected store. | A pipeline run is visible to the team and no credentials exist in the repository. | W8 |
| Day 30 | Tue 09 Mar 2027 | Deliver distribution of signed Android and iOS builds to internal test tracks and a backend deployment to AKS with a rollback path. | Testers installed a build from an internal track, and a deployment and a rollback were demonstrated to the tech lead. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get access to the repository and read the SOW clauses on NestJS services, PostgreSQL, Redis and endpoints. | Access is confirmed and a list of questions on the backend scope is sent to the tech lead. | P2 |
| End of week 1 | Fri 26 Feb 2027 | Run a NestJS service skeleton for jobs, proof of delivery and sync locally against PostgreSQL 15. | The service starts, passes a health check and a first migration is merged. | W4 |
| End of week 2 | Fri 05 Mar 2027 | Implement the sync endpoint with a database-enforced unique identifier and a documented REST contract. | A test shows a retried upload returns the existing record, and the endpoint is documented. | W4 |
| Day 30 | Tue 23 Mar 2027 | Provide the first data dictionary, read replica usage notes and a documented WebSocket message set. | The dictionary and WebSocket documentation are published to the team and reviewed by the tech lead. | W4 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get access to the Trakvia Kafka feed details and read the clause on position and engine events. | Feed access or an access request is logged and a list of questions on message formats is sent to the tech lead. | P2 |
| End of week 1 | Fri 26 Feb 2027 | Consume the feed in a development environment and compute the expected rate from the fleet size. | A consumer reads messages and a note shows the rate of about 38 messages per second. | W5 |
| End of week 2 | Fri 05 Mar 2027 | Normalise position and engine events into one internal format with rejection of malformed and duplicate messages. | Automated tests cover malformed, duplicate and out-of-order messages and pass. | W5 |
| Day 30 | Tue 23 Mar 2027 | Expose live positions to the dispatch API and write the 3x volume test plan with pass thresholds. | Live positions appear through the dispatch API and the test plan is approved by the tech lead. | W5 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get the app repository, build the React Native app and run it on an Android device. | The app runs on a real Android device and the build steps are written down. | P2 |
| End of week 1 | Fri 26 Feb 2027 | Implement job list and job detail screens in both English and Arabic strings. | A merged change shows the screens working on a device in both languages. | W1 |
| End of week 2 | Fri 05 Mar 2027 | Implement the offline capture queue with a unique identifier per record and a sync retry. | A test on a device shows a record captured offline syncs once without duplicates. | W2 |
| Day 30 | Tue 23 Mar 2027 | Complete proof of delivery capture with photo, signature and barcode scan, and check right-to-left layout on the main screens. | The capture flow passes review on an Android and an iOS device, and an Arabic layout check is recorded. | W1 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get the real device list and access to the app builds and requirements. | A device inventory lists the Android models and iOS devices needed and what is missing. | P2 |
| End of week 1 | Fri 26 Feb 2027 | Write the test plan for the core flows covering the fleet's three most common handset models and two iOS devices. | The plan is reviewed by the tech lead and names the flows and devices. | W6 |
| End of week 2 | Fri 05 Mar 2027 | Run the first automated UI test on a real Android device and record the criteria for the automation tool decision. | A test result from a real device is shared and the criteria note is in the decision log. | W6 |
| Day 30 | Tue 23 Mar 2027 | Have an offline and sync test set and a ride-along checklist ready for the pilot, including the desert route. | The test set runs on the device set, and the checklist is approved by the delivery manager. | W7 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 7.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
