# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:42 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **138.5 person-weeks** against the SOW estimate of 95 (+45.8%).
- **Budget flag:** Plan is 45.8% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11.75 FTE** in P2.
- Roles to fill: 8. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | 1 | 2 | 2 | 1 | 24 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 2.4, 2.6 |
| DevOps engineer | mid | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 7.1 |
| QA engineer | mid | 0.25 | 1.75 | 1.75 | 0.75 | 19.5 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 6.1, 6.2, 6.3 |
| Data engineer | senior | · | 0.25 | 0.25 | · | 2.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 5.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 3.25 | 3 | 1.75 | 35.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3, 7.1 |
| **Team FTE** | | **4.25** | **11.75** | **11.5** | **6.5** | **138.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Dispatcher web console changes (done by Client's in-house web team) | Frontend engineer | client owned | 2.6 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Post-launch hosting operations | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance (separate support agreement) | - | later phase | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | third party owned | 8.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should be used for build, signing and distribution to internal test tracks and for the Azure deployment pipelines? (blocks: DevOps engineer)
- **Load-test tool:** Which load-test tool should be used for the 3x telematics ingest test, and is a Trakvia test topic able to produce that volume? (blocks: QA engineer, Integration engineer)
- **On-device offline storage:** Which local database or storage approach should the app use for offline queuing and sync? (blocks: Mobile engineer)
- **Navigation and maps:** Which navigation or maps provider should the driver app use? (blocks: Mobile engineer)
- **Arabic content:** Who supplies and reviews the Arabic translations? (blocks: Mobile engineer)

## Workstreams found in the SOW

- **W1 Project management and governance** (Delivery manager, S, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W2 Technical leadership and architecture** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W3 Driver app (jobs, navigation, proof of delivery, exceptions) for Android and iOS** (Mobile engineer, L, P2, P3, P4) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W4 Offline-first operation and conflict-safe sync** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job while the driver is offline.
- **W5 English and Arabic localisation with full right-to-left layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W6 Backend services for jobs, proof of delivery, location and sync** (Backend engineer, M, P1, P2, P3, P4) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL)  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure (AKS, Azure Database for PostgreSQL) in the Client's subscription.
- **W7 Dispatch REST and WebSocket API including live truck positions** (Backend engineer, M, P2, P3) · clause 2.6 · stack: NestJS, REST and WebSocket endpoints  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W8 Trakvia telematics stream ingest and normalisation** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed, normalises it
- **W9 Telematics ingest load test at 3 times fleet volume** (QA engineer, S, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W10 Automated UI testing on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W11 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal, and fix pilot defects before M3.
- **W12 CI/CD and backend deployment pipelines on Azure** (DevOps engineer, M, P1, P2, P3, P4) · clause 7.1 · stack: Azure (AKS, Azure Database for PostgreSQL)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W13 App store publishing under the Client's developer accounts** (Mobile engineer, S, P4) · clause 7.1 · stack: Google Play and Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W14 Read replicas and data dictionary for the Client's BI team** (Data engineer, S, P2, P3) · clause 5.2 · stack: PostgreSQL 15  
  > builds all reporting and BI dashboards from the DriverLink database; Orbitline provides read replicas and a data dictionary only.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance and change control** [MUST] · clause 4.1

Question: The staffing plan for Cobaltway DriverLink totals 138.5 person-weeks against 95 in the SOW estimate, which is 45.8% over. What do you do before kickoff, and what do you take to the Cobaltway sponsor?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overrun or cutting testing without naming which scope changes; does not mention a change request. | Says a scope trim or change request is needed but gives no options, or does not link them to milestones M1 to M4. | Presents at least two options (trim a named scope item, or raise a change request) with person-weeks for each, says which milestone each affects, and names the decision needed from the client before kickoff. | As three, and also identifies which phase drives the overrun from the plan loads, sets a decision date with a fallback if the client declines, and says how the variance will be reported each week. |

**Milestone plan and critical path** [MUST] · clause 4.1

Question: Walk through M1 to M4 for DriverLink. What could make M2 (feature-complete app on internal test tracks) slip, and what do you track each week to see it early?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the milestones but names no dependencies or risks, or tracks only task completion percentages. | Names one or two risks to M2 but no leading indicator, owner or trigger for escalation. | Names at least three dependencies for M2 (for example offline sync, Arabic translations, CI/CD to the test tracks), gives each an owner and a weekly indicator, and states when it escalates. | As three, and also shows how a slip in M2 propagates to the pilot (M3) and store release (M4), with a pre-agreed response such as a scope trade or a resource move. |

**Open decision tracking** [nice] · clause 4.1

Question: Five decisions are open: CI/CD service, load-test tool and whether Trakvia can supply a test topic at that volume, on-device offline storage, navigation or maps provider, and who supplies and reviews the Arabic translations. How do you get each closed, and by when?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will decide as they go; no owner or need-by date for any item. | Lists the open items and assigns owners but gives no need-by date linked to a phase. | For each of the five items names the owner, the decision-maker (Orbitline or Cobaltway), and a need-by date tied to the phase that is blocked without it. | As three, and also ranks the five by the work they block, proposes an interim assumption for each, and says how a late answer changes the plan. |

**Pilot and rollout readiness** [MUST] · clause 6.2

Question: M3 is a pilot with 40 drivers in the Al Ain depot, with ride-alongs on at least 3 routes including a desert route with no signal. M4 is store release under the client's developer accounts. What must be true to sign off M3 and to start M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a general statement that testing must pass; does not mention the routes, the 40 drivers or the developer accounts. | Mentions either the pilot criteria or the store release needs, but not both, or gives no named evidence. | Lists sign-off evidence for M3 (3 routes ridden including the desert route, pilot defects fixed, 40 drivers active) and prerequisites for M4 (access to the client's Google Play and Apple App Store accounts, release approval), each with an owner. | As three, and also schedules the client's account access and approvals ahead of need, and defines what happens if pilot defects remain open at M3. |

Red flags: Treats the 45.8% budget variance as something to hide or absorb rather than raise with the client.; Gives dates for M3 or M4 without confirming access to the client's store accounts.; Cannot say who owns each open decision or when it is needed.; Reports status as percent complete with no risks, dependencies or decisions.

### Tech lead

**End-to-end architecture for offline sync** [MUST] · clause 2.2

Question: Draw the architecture you would put forward for M1: driver app, backend services and the Trakvia feed. Where do duplicates and lost records get prevented when a driver comes back online after dispatch reassigned the job?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Draws components without any data flow for offline work, or relies on the app alone to avoid duplicates. | Includes a sync path but does not say where duplicates are detected or how a reassigned job is resolved. | Shows the sync path, states that the server detects duplicates with a client-generated identifier, and states a rule for a reassigned job (for example reject the late update and tell the driver) with the user-visible outcome. | As three, and also covers partial uploads of proof of delivery, retry behaviour, and how the design will be tested on the desert no-signal route. |

**Ingest capacity reasoning** [MUST] · clause 2.5

Question: About 1,150 devices report every 30 seconds through Trakvia's Kafka feed, and the SOW requires a 2-hour load test at 3 times that volume without message loss. Work out the rates and say what your design must guarantee.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no figures, or gets the rate wrong by more than a factor of two. | Gets roughly 38 messages per second now and about 115 at 3 times, but gives no design implication. | States about 38 and about 115 messages per second (at least, if engine events add more), says what must not be lost, and names where loss could occur (consume, normalise, store). | As three, and also proposes how loss will be measured (counts produced against stored), headroom beyond 3 times, and what the team does if the test topic cannot produce the volume. |

**Release architecture across Android and iOS** [nice] · clause 7.1

Question: Android is about 90 percent of the fleet and iOS is also required. How does that shape the release plan from internal test tracks to store release under the client's developer accounts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats both platforms the same with no reference to the fleet split or the test tracks. | Says Android is primary but gives no consequence for test devices, sequencing or release order. | Gives Android priority in device coverage and release order, names internal test tracks as the gate before store release, and says who holds the signing and account access. | As three, and also defines a rollback or staged-release approach for the fleet rollout and the criteria used to move between stages. |

**Technical decision records for open items** [MUST] · clause 2.2

Question: The offline storage approach and the navigation or maps provider are not yet chosen. How do you make and record those decisions, and what criteria do you use?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Picks a tool by preference without stating criteria or alternatives. | States criteria but does not compare alternatives or record the decision for the team. | States criteria tied to this project (works with no signal, handles sync conflicts, Arabic right-to-left support, cost to the client), compares at least two options, and records the decision with its reasons. | As three, and also proves the choice with a small spike on a low-end Android handset and says what result would reverse the decision. |

Red flags: Designs sync so that duplicates are prevented only on the device.; Cannot compute message rates from the stated fleet size and reporting interval.; Names tools for open items before stating criteria.; Does not distinguish Android primary from iOS in test and release planning.

### Backend engineer

**NestJS service design on Node.js 20** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: Outline how you would structure the NestJS services on Node.js 20 for jobs, proof of delivery, location and sync. What are the module boundaries and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes one large service or lists endpoints without module boundaries. | Separates modules by name but does not explain the dependencies between them or what is shared. | Defines modules for jobs, proof of delivery, location and sync with their responsibilities, says how validation and error handling are applied consistently, and explains which module owns which data. | As three, and also explains how the modules scale independently, how long-running work such as photo upload is kept off the request path, and how tests are structured per module. |

**Conflict-safe sync in PostgreSQL 15** [MUST] · clause 2.4 · tests PostgreSQL 15

Question: A driver submits proof of delivery from a queue after being offline, but dispatch reassigned the job meanwhile, and the app retries the same request twice. How do you design the PostgreSQL 15 tables and write path so nothing is duplicated or lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the app should avoid retrying; does not use any database constraint. | Mentions a unique key or transaction but not the reassignment case. | Uses a client-generated request identifier with a unique constraint so retries are safe, checks the current job assignment within a transaction, and states what is returned to the app in the reassigned case. | As three, and also keeps the rejected submission for audit, makes the proof of delivery upload resumable, and shows a test that replays the same request concurrently. |

**Redis for live position data** [nice] · clause 2.4 · tests Redis

Question: How would you use Redis so dispatch sees the latest truck positions over the WebSocket endpoint, given about 1,150 devices reporting every 30 seconds?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses Redis as the only store for positions with no thought to loss or expiry. | Caches the latest position per truck but does not say how it reaches WebSocket clients or what happens on restart. | Keeps the latest position per truck in Redis with an expiry for stale data, pushes updates to WebSocket subscribers, and says PostgreSQL remains the system of record. | As three, and also quantifies write load from the stated fleet size, handles a Redis restart by rebuilding from the database, and defines how stale positions are shown. |

**Azure AKS and Azure Database for PostgreSQL deployment** [nice] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: The services run on AKS with Azure Database for PostgreSQL in the client's subscription. What do you need from Cobaltway and what do you build in the services so they run safely there?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the client's subscription or what access is needed. | Mentions access to the subscription but not configuration, secrets or health checks in the service. | Lists the access and quotas needed from Cobaltway, keeps configuration and secrets outside the code, and adds health and readiness endpoints for AKS. | As three, and also covers database connection limits under many pods, migration safety on deploy, and how the team works within the client's policies. |

**Documented REST and WebSocket API for dispatch** [MUST] · clause 2.6 · tests NestJS, REST and WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints, and the in-house team consumes them. How do you design and document them so the client's team can integrate without our help?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Provides endpoint names only, no schemas, errors or examples. | Documents request and response shapes but not errors, authentication, or the WebSocket message types. | Documents each REST and WebSocket endpoint with request and response examples, error cases, authentication, and WebSocket reconnect and message ordering behaviour, and generates the docs from the NestJS code. | As three, and also defines a versioning and change-notice rule for the client's team, and tests the documented examples automatically. |

Red flags: Cannot explain how a retried request is kept from creating a duplicate record.; Treats Redis as the system of record for jobs or proof of delivery.; Ignores that hosting is in the client's subscription and needs their access.; Leaves the REST and WebSocket endpoints undocumented or documented only in code comments.

### DevOps engineer

**Build, sign and distribute pipeline for test tracks** [MUST] · clause 7.1

Question: The SOW requires CI/CD that builds, signs and distributes the app to internal test tracks, and the CI/CD service is not yet chosen. How would you choose, and what must the pipeline do for Android and iOS builds?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a preferred service without criteria, or describes only a build step. | Describes build, sign and distribute but gives no selection criteria or per-platform differences. | States selection criteria tied to this project (Android and iOS builds, signing secrets, client accounts, cost to the client), then describes build, sign and distribute to internal test tracks for both platforms. | As three, and also gives build time targets, a way to reproduce a past build, and an approach to getting a decision on the service from Cobaltway in time for P2. |

**Backend deployment on Azure** [MUST] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Design the backend deployment pipeline to AKS with Azure Database for PostgreSQL in the client's subscription. How do you promote a build, and how do you roll back?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Deploys directly to production from a developer machine, or has no rollback. | Has an automated deploy but a single environment, or a rollback that is manual and untested. | Has automated stages with a promotion gate, handles database migrations in the pipeline, and defines a tested rollback for the services. | As three, and also separates permissions for the client's subscription, runs smoke checks after deploy, and records what ran for audit. |

**Signing credentials and the client's developer accounts** [MUST] · clause 7.1

Question: The app is published under the client's Google Play and Apple App Store developer accounts. How do you handle signing keys and account access in the pipeline?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Keeps keys in the code repository or on a personal machine. | Stores keys in a secret store but does not say who can use them or how access is granted by the client. | Keeps signing material in a managed secret store, limits use to the pipeline, defines who at Cobaltway grants and revokes access, and documents key recovery. | As three, and also rotates credentials on a schedule, logs each signing use, and plans for the end of the project when Orbitline access is removed. |

**Pilot defect turnaround** [nice] · clause 7.1

Question: During the Al Ain pilot, defects must be fixed before M3. How should the pipeline let the team ship a fix to pilot drivers quickly without breaking the build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says fixes will be built by hand when needed. | Says the pipeline will run on each change but sets no turnaround or checks. | Describes a path from fix to internal test track with automated tests as a gate, and states a target turnaround. | As three, and also handles a hotfix branch, notes which pilot drivers get which build, and defines how a bad build is withdrawn. |

Red flags: Stores signing keys or secrets in the code repository.; Proposes a pipeline that deploys to the client's subscription without agreed access.; Chooses a CI/CD service without stating selection criteria.; No rollback approach for backend deployments.

### QA engineer

**Real-device UI automation matrix** [MUST] · clause 6.1 · tests React Native

Question: The SOW requires automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices. How do you choose the devices and organise the test runs for the React Native app?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to test on emulators only, or picks devices with no link to the fleet. | Plans real devices but does not tie the choice to the fleet's three most common models. | Gets the handset models from Cobaltway fleet data, assigns at least 2 devices per common model for the 6 Android devices, adds 2 iOS devices, and lists the journeys to automate (jobs, proof of delivery, exceptions). | As three, and also covers Arabic right-to-left runs, low storage and low battery conditions, and how flaky tests are tracked and fixed. |

**Ingest load test at 3 times fleet volume** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: Design the 2-hour load test of the Trakvia Kafka ingest at 3 times current fleet volume, which must show no message loss. The load-test tool is not yet chosen and it is not known whether a Trakvia test topic can produce this volume.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes running load for a short period with no loss measurement. | Gets the volume right but does not say how loss is detected, or ignores the open tool and test topic questions. | States at least about 115 messages per second for 2 hours (3,450 devices every 30 seconds, about 828,000 messages), proves no loss by comparing messages produced with messages stored, and lists what is needed on the test topic and tool. | As three, and also checks ordering and duplicates, includes engine events, defines pass and fail thresholds, and says what to do if the topic cannot produce the rate. |

**Offline and sync scenario testing** [nice] · clause 6.2

Question: Write the test scenarios for a driver who loses signal on the desert route, completes jobs, and regains signal after dispatch reassigned one of them.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only the case where signal is always present. | Includes one offline case but not reassignment or repeated submissions. | Covers offline completion with proof of delivery, sync on return, a job reassigned while offline, and a retry, with the expected result for each. | As three, and also covers a restart of the app while offline, a long offline period, and how the scenarios are repeated on the pilot ride-alongs. |

**Pilot ride-alongs and defect closure** [MUST] · clause 6.2

Question: You ride along on at least 3 routes in the Al Ain pilot, including a desert route with no signal. What do you observe and record, and how do you get defects fixed before M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Records general impressions with no structure or ownership. | Logs defects but does not link them to a route, device or reproduction steps. | Records route, handset, signal state and steps for each defect, rates severity, assigns an owner, and tracks closure against M3. | As three, and also feeds each defect back into automated tests and reports a fix and retest result to the delivery manager. |

Red flags: Proposes emulators in place of the required real devices.; Cannot say how message loss in the load test will be detected.; Chooses devices without checking the fleet's handset models.; Records pilot defects without route, device or reproduction steps.

### Data engineer

**Read replicas for the client's BI team** [MUST] · clause 5.2 · tests PostgreSQL 15

Question: Cobaltway's data team will query the DriverLink PostgreSQL 15 database through read replicas that Orbitline provides. How do you set this up so their queries cannot harm driver-facing performance, and how do you monitor it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives the BI team access to the primary database. | Provides a replica but does not address lag, long queries or monitoring. | Provides a replica, sets read-only access, limits long-running queries, monitors replication lag, and says what the data team sees when the replica is behind. | As three, and also sizes the replica against expected query load, handles failover of the replica, and agrees lag thresholds with the data team. |

**Data dictionary** [MUST] · clause 5.2

Question: What goes into the data dictionary for jobs, proof of delivery, location and sync records, and how do you keep it correct as the schema changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists table names only. | Lists tables and columns with types but no meaning, units or allowed values. | For each table and column gives meaning, type, units or allowed values, and the source system, and names an owner who updates it on each schema change. | As three, and also notes how sync and reassigned jobs affect the values, and checks the dictionary against the live schema automatically. |

**Read-only access and sensitive data** [nice] · clause 5.2

Question: The data contains driver positions and proof of delivery photos and signatures. What access rules do you set for the BI team's read replicas?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives all users full access to every table. | Uses a shared read-only account but does not address sensitive fields. | Creates named read-only roles, identifies the sensitive fields in the dictionary, and agrees with Cobaltway which fields the data team may see. | As three, and also audits access, removes or masks fields not agreed, and documents the approval trail. |

Red flags: Gives the client's team write access or access to the primary database.; Delivers a data dictionary with names but no meanings.; Ignores replication lag when describing what the data team will see.

### Integration engineer

**Reliable consumption of the Trakvia Kafka feed** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Orbitline consumes Trakvia's position and engine-event stream through Kafka. How do you design the consumer so a crash or restart does not lose messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Commits offsets before processing or says restarts are not a concern. | Knows offsets matter but does not say when they are committed relative to storage. | Commits offsets only after the message is stored, explains that this gives at-least-once delivery, and says how a restart resumes from the last committed point. | As three, and also covers rebalancing, consumer lag monitoring with an alert, and a dead-letter path for messages that fail repeatedly. |

**Normalisation of position and engine events** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: How do you normalise Trakvia's position and engine-event messages into the DriverLink data model, and what do you do with a malformed message?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes messages through unchanged or drops malformed ones silently. | Maps fields but does not validate, or logs malformed messages without keeping them. | Defines a mapping with validation of required fields, units and time zones, stores rejected messages with a reason, and counts them. | As three, and also versions the mapping for upstream changes, tests it with sample messages from Trakvia, and reports rejection rates to Cobaltway. |

**Duplicates, ordering and replay** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Messages may arrive twice or out of order. How does your ingest keep the latest truck position correct and allow a replay after a fault?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses arrival time as the position time and has no handling for duplicates. | Handles duplicates but not out-of-order messages, or has no replay approach. | Uses the device event time and a unique key to drop duplicates, ignores older positions for the latest-position view, and describes how to replay from the feed safely. | As three, and also keeps replay from changing downstream results twice, and tests duplicates and reordering with generated data. |

**Throughput headroom** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: About 1,150 devices report every 30 seconds. How do you size and tune the ingest so it has headroom, and what do you do if Trakvia sends a burst?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no figures or assumes the current rate is the maximum. | Gets about 38 messages per second but sets no headroom or burst plan. | States about 38 messages per second now, sizes for at least 3 times that, and describes how the consumer handles a burst without dropping messages. | As three, and also separates ingest from slower downstream writes, and defines the lag level at which the team is alerted. |

Red flags: Commits Kafka offsets before the message is stored.; Drops malformed messages without a record.; Uses arrival time rather than device event time for positions.; Gives no plan for a burst or a replay.

### Mobile engineer

**React Native driver app for Android and iOS** [MUST] · clause 2.1 · tests React Native

Question: Drivers receive jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions in a React Native app where Android is about 90 percent of the fleet. How do you structure the app and handle platform differences and low-end handsets?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes screens only; does not mention platform differences or device limits. | Names platform differences but does not plan for low-end Android handsets or the camera and scan features. | Structures shared code with platform-specific parts for camera, scan and signature, tests on low-end Android handsets first, and handles image size and permission denial. | As three, and also gives performance targets for start-up and job-list load on the common handsets, and explains how crashes are surfaced to the team. |

**Offline-first operation and conflict-safe sync** [MUST] · clause 2.2 · tests React Native

Question: A driver is offline on the desert route, completes two jobs with proof of delivery, and dispatch reassigns one of them. What does the app do from the moment signal returns, and what does the driver see?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries uploads without identifiers and does not consider the reassigned job. | Queues work offline and retries, but the reassigned job is not handled or the driver is not told. | Keeps a durable queue with a unique identifier per action, retries without duplicates, handles the reassigned job by showing the driver a clear outcome, and keeps the proof data until the server confirms it. | As three, and also resumes interrupted photo uploads, survives an app restart mid-sync, and explains how the offline storage choice was made against the constraints. |

**English and Arabic with full right-to-left layout** [MUST] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout. What breaks in a React Native app when switching to Arabic, and how do you find and fix it, including on the signature and barcode scan screens?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says translated text is enough. | Mentions layout mirroring but not icons, mixed English and Arabic text, or numbers. | Covers mirrored layout, direction-aware icons and gestures, mixed-direction text such as English job numbers inside Arabic, and testing every screen in both languages on real handsets. | As three, and also has the translation review step built into release (who supplies and reviews is a client decision) and flags truncation and font fallback issues. |

**Publishing to Google Play and Apple App Store** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: You must publish under the client's Google Play and Apple App Store developer accounts for M4. What do you prepare, and how do you avoid a store rejection delaying rollout?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to submit on the last day with no account preparation. | Knows both stores need submission but does not list the prerequisites or review time. | Lists listing content, privacy and permission declarations, screenshots in English and Arabic, and the client's account access, and submits a test release early to learn store review feedback. | As three, and also plans a staged release, a rollback path, and a named owner at Cobaltway for account actions. |

**Navigation and maps provider selection** [nice] · clause 2.1

Question: The navigation or maps provider has not been chosen. What criteria would you use for DriverLink, and how would you test the options?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Picks the most familiar option without criteria. | Lists criteria such as cost but not the offline and Arabic needs of this project. | Uses criteria tied to this project (behaviour with no signal, Arabic labels, Android handset performance, cost to the client), compares at least two options, and tests them on a handset. | As three, and also tests along a real route in the Al Ain depot area and records the result for the tech lead's decision. |

Red flags: Retries uploads without a unique identifier per action.; Treats Arabic as translated text with no layout testing.; Tests only on emulators or high-end handsets.; Leaves store prerequisites to the last days before M4.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Kickoff pack reviewed: phases P1 to P4, milestones M1 to M4, and the role plan understood and walked through with the tech lead. | One-page summary of milestones and role loads, confirmed by the tech lead in writing. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Budget variance raised with the client sponsor, with options for trimming scope or a change request. | Note sent with person-week figures per option; decision owner and need-by date recorded. | W1 |
| End of week 2 | Fri 19 Feb 2027 | Register of the five open decisions (CI/CD service, load-test tool, offline storage, maps provider, Arabic translations) with owners and need-by dates. | Register shared with the team and the client; each item has an owner and a date. | P1 |
| Day 30 | Tue 09 Mar 2027 | Weekly status reporting running, covering milestone progress, variance, risks and decisions, with a draft pilot plan for the Al Ain depot. | Status reports issued each week to date; draft pilot plan names routes, drivers and sign-off criteria. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | SOW technical clauses read and the architecture questions for M1 listed, including offline sync and the Trakvia feed. | List of architecture questions agreed with the delivery manager. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Draft architecture covering app, backend services, Trakvia Kafka ingest and the dispatch API, with the sync conflict rule stated. | Architecture draft reviewed by backend, integration and mobile leads, with comments recorded. | W2 |
| End of week 2 | Fri 19 Feb 2027 | Release plan and architecture submitted for M1 approval, with decision records for open technical items. | M1 pack submitted to Cobaltway; decision records exist for each item resolved so far. | P1 |
| Day 30 | Tue 09 Mar 2027 | Engineering practices in place for the Build phase: code review rule, definition of done, and weekly technical risk review. | Written practice note; review log shows the first reviews done; risk list updated. | P2 |

### Backend engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Access to the code repository and the client's Azure environment requested, and the SOW backend clauses read. | Access requests logged with the delivery manager; summary of clauses 2.4 and 2.6 shared with the tech lead. | W6 |
| End of week 1 | Fri 12 Feb 2027 | NestJS service skeleton on Node.js 20 running locally with PostgreSQL 15 and Redis. | Skeleton runs from a clean checkout; a health endpoint returns a response. | W6 |
| End of week 2 | Fri 19 Feb 2027 | Draft data model and sync write path with a unique request identifier, and a draft outline of the REST and WebSocket endpoints. | Model and outline reviewed by the tech lead; duplicate-submission test case written. | P1 |
| Day 30 | Tue 09 Mar 2027 | First job and proof-of-delivery endpoints working end to end, with documented examples for the dispatch API. | Automated tests pass for the endpoints; documentation published with request and response examples. | W7 |

### DevOps engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Pipeline requirements listed from clause 7.1, and access to the client's Azure subscription requested. | Requirement list shared with the tech lead; access request logged. | W12 |
| End of week 1 | Fri 12 Feb 2027 | CI/CD service options compared against project criteria and brought to the tech lead and delivery manager for decision. | Comparison note with a recommendation and a decision owner and date. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Backend build and deploy pipeline design for AKS and Azure Database for PostgreSQL agreed, including rollback and secret handling. | Design reviewed and signed off by the tech lead. | W12 |
| Day 30 | Tue 09 Mar 2027 | First automated backend deployment to a non-production environment and a first mobile build distributed to an internal test track. | Pipeline run records show both runs; the rollback has been exercised once. | P2 |

### QA engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Test obligations from clauses 6.1 to 6.3 listed: real-device UI tests, pilot ride-alongs, and the ingest load test. | Obligation list reviewed with the tech lead. | W10 |
| End of week 1 | Fri 12 Feb 2027 | Fleet handset models requested from Cobaltway and the device list for 6 Android and 2 iOS devices drafted. | Request logged; draft list names models and quantity per model. | W10 |
| End of week 2 | Fri 19 Feb 2027 | Test strategy covering UI journeys, offline sync scenarios, and a load-test plan with open questions on tool and test topic stated. | Strategy document reviewed by the tech lead and integration engineer. | P1 |
| Day 30 | Tue 09 Mar 2027 | First automated UI tests running on at least one real Android device against a build from the internal test track. | Test run report with device model, build and pass or fail results. | P2 |

### Data engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | SOW data clause 5.2 read and the schema and backend plan obtained from the tech lead and backend engineer. | Written list of data entities expected in the DriverLink database. | W14 |
| End of week 1 | Fri 26 Feb 2027 | Contact established with Cobaltway's data team and their access and query needs recorded. | Meeting notes naming the contacts, expected query patterns and lag tolerance. | W14 |
| End of week 2 | Fri 05 Mar 2027 | Read replica design agreed, with read-only roles and monitoring of lag. | Design note approved by the tech lead. | P2 |
| Day 30 | Tue 23 Mar 2027 | First version of the data dictionary published for tables available so far, and a replica available in a non-production environment. | Dictionary shared with the client's data team; test query against the replica succeeds with a lag reading. | W14 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Trakvia feed documentation and the SOW clause 2.5 reviewed, and access to a Trakvia test feed requested. | Access request logged; list of questions on message format sent to the tech lead. | W8 |
| End of week 1 | Fri 26 Feb 2027 | Sample position and engine-event messages obtained and the mapping to the DriverLink model drafted. | Sample messages stored; draft mapping reviewed by the backend engineer. | W8 |
| End of week 2 | Fri 05 Mar 2027 | Consumer running against the test feed and storing messages, with offsets committed after storage. | Run log shows messages consumed and stored with matching counts after a forced restart. | W8 |
| Day 30 | Tue 23 Mar 2027 | Normalisation, duplicate and out-of-order handling in place, with rejected-message storage and the question on test topic volume for the 3 times test settled with the QA engineer. | Tests with generated duplicate and reordered messages pass; rejected messages are counted; written answer on test topic volume. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | SOW mobile clauses 2.1 to 2.3 and 7.1 read, and access to the repository and test handsets obtained. | Handset list confirmed with the QA engineer; summary of clauses shared with the tech lead. | W3 |
| End of week 1 | Fri 26 Feb 2027 | React Native app skeleton running on a low-end Android handset and an iOS device, with English and Arabic switching in place. | Screen recording on both platforms showing the skeleton in both languages with right-to-left layout. | W5 |
| End of week 2 | Fri 05 Mar 2027 | Offline queue and sync approach drafted, with the storage and maps decisions raised with the tech lead. | Design note reviewed by the tech lead and backend engineer; decision records opened. | W4 |
| Day 30 | Tue 23 Mar 2027 | Job list, job detail and a first proof-of-delivery capture flow working with the queue, tested offline and online. | Demo of the flow with signal turned off and on; automated tests running on the internal test track build. | P2 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
