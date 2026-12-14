# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:37 · model `haiku`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **131.5 person-weeks** against the SOW estimate of 95 (+38.4%).
- **Budget flag:** Plan is 38.4% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11.75 FTE** in P2.
- Roles to fill: 8. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | 1 | 2 | 2 | · | 22 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 2.4, 2.6 |
| QA engineer | mid | 0.25 | 2 | 2 | 0.5 | 21.5 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 6.1, 6.2, 6.3 |
| Data engineer | senior | · | 0.25 | · | · | 2 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 5.2 |
| DevOps engineer | mid | · | 1 | · | 1 | 10 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 7.1 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 3 | 3 | 1.5 | 33 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2 |
| **Team FTE** | | **3.25** | **11.75** | **10.5** | **5** | **131.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Customer-facing shipment tracking website | Frontend engineer | out of scope | 8.1 |
| Route optimisation | - | out of scope | 8.2 |
| Reporting and BI dashboards built from the DriverLink database | BI analyst | client owned | 5.2 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance under a separate support agreement | - | later phase | 7.2 |
| Trakvia Kafka credentials and test topic | - | client owned | 5.1 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| 40 pilot drivers and a depot supervisor for the field pilot | - | client owned | 5.4 |

## Open questions for the client

- **CI/CD tool:** Which CI/CD service will run the build, signing and internal test track distribution, and the backend deployment pipelines? Clause 7.1 names no tool. (blocks: DevOps engineer)
- **Load-test tool:** Which load-test tool will be used for the 3x telematics ingest test in clause 6.3? The SOW names none. (blocks: QA engineer, Integration engineer)
- **Local development database:** Which local database should developers use? The SOW names only PostgreSQL 15 hosted on Azure. (blocks: Backend engineer)
- **Read replica timing:** By which phase must the read replicas and data dictionary be available? Clause 5.2 gives no date. (blocks: Data engineer)

## Workstreams found in the SOW

- **W1 Driver app (Android and iOS, English and Arabic with RTL, proof of delivery, exceptions)** (Mobile engineer, L, P2, P3, P4) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first sync with local capture queue and conflict handling** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records when signal returns
- **W3 Backend services on Azure** (Backend engineer, M, P1, P2, P3) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure AKS, Azure Database for PostgreSQL  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W4 Telematics ingest from Trakvia Kafka feed and live truck positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed, Node.js 20  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed
- **W5 Dispatch API endpoints (REST and WebSocket) for the Client's console** (Backend engineer, M, P2, P3) · clause 2.6 · stack: REST and WebSocket endpoints, NestJS  
  > Orbitline delivers documented REST and WebSocket endpoints for it
- **W6 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models
- **W7 Telematics ingest load test at 3x fleet volume** (QA engineer, M, P2, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss
- **W8 Field pilot ride-alongs and pilot defect fixes** (QA engineer, M, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W9 CI/CD, backend deployment pipelines and store publishing** (DevOps engineer, M, P2, P4) · clause 7.1 · stack: Google Play and Apple App Store, Azure AKS  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W10 Read replicas and data dictionary for the Client's BI team** (Data engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15  
  > Orbitline provides read replicas and a data dictionary only
- **W11 Project management for the engagement** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W12 Technical lead from Inception through Rollout** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance and scope control** [MUST] · clause 4.1

Question: The staffing plan needs 131.5 person-weeks against the SOW estimate of 95 person-weeks, which is 38.4% over. Before kickoff, what would you trim, what would go into a change request, and how would you present both options to Cobaltway?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name the gap against the 95 person-week estimate, or proposes starting Build with the plan unchanged. | Names the 38.4% gap and says a change request is needed, but offers no scope option to trim or no way to show Cobaltway the trade-off. | Names the 38.4% gap against the 95 person-week estimate, proposes at least one concrete scope trade, and explains that either a trim or a change request must be agreed before kickoff. | Meets the three bar, quantifies each option in person-weeks with its effect on M2 and M4, and names the Cobaltway approver for each decision. |

**Milestone readiness governance across M1 to M4** [MUST] · clause 2.5

Question: M2 requires a feature-complete app on internal test tracks, and M3 requires the 40-driver pilot at the Al Ain depot to be signed off. Which readiness signals would you track each week across the driver app, the telematics ingest and the dispatch endpoints, and what would trigger an escalation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the milestones without a readiness signal for any workstream, or names no escalation trigger. | Names readiness signals for some workstreams, such as the driver app, but misses the telematics ingest or the dispatch endpoints, or gives an escalation trigger with no decision owner. | Names a readiness signal for the driver app, the telematics ingest and the dispatch endpoints ahead of M2, and states a concrete escalation trigger together with who decides on it. | Meets the three bar and also sets signals for M3 and M4 (store release and fleet rollout), with a trigger and a named owner for each milestone and an explanation of how Cobaltway is informed. |

**Client dependency tracking** [nice] · clause 6.2

Question: The field pilot and the telematics feed both depend on inputs that Cobaltway provides. Which of these would you track as dependencies, and what early signal would tell you one of them is going to slip?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no client-provided dependency, or says dependencies will be handled when they become a problem. | Names one or two client-provided dependencies but gives no early signal or owner for either. | Names the feed access and the pilot inputs as dependencies, states an early signal for each, and names who on the Cobaltway side owns the input. | Meets the three bar and sets a date by which each dependency must be confirmed relative to the phase it blocks, with the escalation step if it is missed. |

**Field pilot readiness planning** [nice] · clause 6.2

Question: The field pilot needs ride-alongs on at least 3 routes, including one desert route with no signal, before M3 can be signed off. How would you plan those ride-alongs, and what evidence would you require before you agree the pilot is ready to sign off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the desert route with no signal or treats the pilot as ready without ride-along evidence. | Plans ride-alongs and names the desert route but gives no sign-off criteria, or lists criteria without a plan for the ride-alongs. | Plans at least 3 ride-alongs including the desert route with no signal, and states the sign-off evidence, such as recorded defects and their closure, before M3. | Meets the three bar and sequences the ride-alongs so that defect fixes can be retested before sign-off, with the owner for each fix named. |

Red flags: Plans to start Build without resolving the 38.4% over-budget flag (trim scope or raise a change request).; Adds the customer-facing shipment tracking website, route optimisation or post-launch hosting to the plan without a change request, although the SOW excludes them.; Cannot name what each milestone (M1 to M4) must show before it is signed off.

### Tech lead

**M1 architecture and release plan** [MUST] · clause 2.4

Question: M1 requires an approved architecture and release plan covering the Android and iOS driver app, the Node.js 20 services on Azure and the telematics ingest from Trakvia's Kafka feed. Which architecture decisions must be closed for M1, and which would you close first and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no specific decision, or lists components without saying which decisions block M1. | Names decisions for some components, such as the app or the backend, but omits the telematics ingest or gives no order for closing them. | Names a decision for the driver app, the Node.js 20 services on Azure and the telematics ingest, states which decision blocks the others, and explains the order in which to close them. | Meets the three bar and states the release-plan decisions that depend on M2 and M4, with the reason each one needs approval at M1. |

**Offline sync and integration contract ownership** [MUST] · clause 2.2

Question: Offline captures must sync without duplicates or lost records, and the Client's console uses documented REST and WebSocket endpoints. How would you specify the sync contract so the backend accepts each capture exactly once, and who owns each side of that contract?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe how the backend would recognise a repeated capture, or gives no owner for the contract. | Describes a duplicate check but leaves out lost-record handling or the link to the dispatch endpoints, or names an owner for only one side. | Describes a capture identifier that the backend uses to accept each capture once, covers lost records, and names the owner of the mobile side and the backend side. | Meets the three bar and states how the contract is versioned and tested against the documented REST and WebSocket endpoints before Build closes. |

**Open technical decisions** [nice] · clause 6.3

Question: The SOW names no CI/CD service, no load-test tool for the 3x telematics ingest test, and no local development database. For each one, what would you decide, what would you confirm with Cobaltway, and when would the decision be needed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats one or more of the three choices as already settled, or says none of them needs a decision. | Identifies the three choices but gives no client confirmation step or no point by which each is needed. | Identifies all three choices, proposes how each is decided, names the client confirmation step, and ties each one to the phase where it is first needed. | Meets the three bar and explains how each choice affects the M2 and M3 evidence, with a fallback if the client has not confirmed in time. |

**M4 release readiness** [nice] · clause 7.1

Question: Before the store release and fleet rollout at M4, which go/no-go checks would you put in front of Cobaltway, given that the app is published through Google Play and the Apple App Store under the Client's developer accounts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no go/no-go check or omits the store publishing step. | Names store publishing as a check but gives no criteria for the fleet rollout or no owner for the go decision. | Names checks for store publishing under the Client's accounts and for the fleet rollout, with a criterion for each and a named go decision owner. | Meets the three bar and states a rollback condition for the store release and the rollout, with the owner for each. |

Red flags: Names a CI/CD service, load-test tool or local database as decided when the SOW leaves all three open.; Plans hosting operations after launch as Build-phase work, although the Client's IT team handles them.; Cannot say which architecture decisions block M1.

### Backend engineer

**Node.js 20 and NestJS service design** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: How would you structure the DriverLink backend as Node.js 20 services using NestJS, with separate modules for jobs, proof-of-delivery captures, exceptions and the dispatch endpoints?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no module boundary, or describes a single service with no separation between the job, capture and dispatch logic. | Names some modules but does not explain how the dispatch endpoints are kept apart from the driver-facing logic, or names NestJS without explaining its role. | Names modules for jobs, captures, exceptions and dispatch in NestJS on Node.js 20, and explains how the dispatch endpoints are separated from driver-facing logic. | Meets the three bar and explains how the module boundaries let the telematics ingest and the dispatch endpoints scale independently under the 3x load test. |

**PostgreSQL 15 schema and duplicate handling** [MUST] · clause 2.4 · tests PostgreSQL 15, Azure Database for PostgreSQL

Question: Design the schema for jobs, proof-of-delivery captures and exceptions in PostgreSQL 15 on Azure Database for PostgreSQL. How do you keep a capture that is replayed from the driver's offline queue from being stored twice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe a key or constraint for captures, or does not mention the replay case. | Names a key for captures but does not explain how a replay is detected, or does not name the Azure-hosted database. | Names separate tables for jobs, captures and exceptions in PostgreSQL 15 on Azure Database for PostgreSQL, a unique capture identifier, and the way a replayed capture is rejected or merged. | Meets the three bar and explains how the constraint and the write path behave when two replays arrive at the same time, and how a rejected record is logged. |

**Redis use for live state** [nice] · clause 2.4 · tests Redis

Question: Where would Redis fit in the DriverLink backend, for example for live truck positions or short-lived state, and what would you deliberately keep out of it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot name a use for Redis in this system, or proposes storing the system of record in it. | Names a use for Redis but does not say what it must not hold or how stale data is handled. | Names a use for Redis such as live truck positions, states that the system of record stays in PostgreSQL 15, and explains how stale entries are expired. | Meets the three bar and explains how Redis data is rebuilt after a restart without affecting the dispatch endpoints. |

**Azure AKS service deployment** [nice] · clause 2.4 · tests Azure AKS

Question: How would you run the Node.js services on Azure AKS in the Client's subscription, covering health checks, configuration and secrets, and rolling deploys that keep the driver app and the dispatch endpoints working?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention AKS or gives no account of health checks, configuration or rolling deploys. | Names AKS and health checks but does not explain how configuration and secrets stay out of the image, or how a rolling deploy avoids downtime. | Names AKS in the Client's subscription, explains health checks, keeps configuration and secrets separate from the image, and describes a rolling deploy that keeps the dispatch endpoints available. | Meets the three bar and explains how a failed rollout is rolled back and how the Client's IT team is given what they need for hosting after launch. |

**Dispatch REST and WebSocket endpoints** [nice] · clause 2.6 · tests REST and WebSocket endpoints

Question: The Client's console consumes documented REST and WebSocket endpoints. How would you publish and version those endpoints, and push live job status over WebSocket without breaking an existing console?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe documentation or versioning, or does not separate the REST and WebSocket parts. | Describes documentation but gives no versioning approach, or explains WebSocket updates without saying how existing clients are protected. | Describes a published, versioned REST contract and WebSocket status updates, and explains how a change is made without breaking the existing console. | Meets the three bar and explains how the console team tests the contract before each release and how the WebSocket connection recovers after a drop. |

Red flags: Proposes a local development database or other data store not in the SOW without flagging it as an open decision.; Designs the dispatch endpoints without a documented, versioned contract for the Client's console.; Stores captures without explaining how a replayed offline capture is detected and rejected.

### QA engineer

**Automated UI tests on real Android devices** [MUST] · clause 6.1 · tests React Native

Question: How would you cover the React Native driver app with automated UI tests on at least 6 real Android devices that represent the fleet's three most common handset models?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes emulators or simulated devices in place of real devices, or names no handset coverage plan. | Names real devices but does not show how the six devices map to the three handset models, or leaves out the automated run. | Names at least 6 real Android devices covering the three handset models, explains how the automated UI tests run on each, and states how device failures are reported. | Meets the three bar and explains how the device set is updated when the fleet's handset mix changes, and how tests are run on Arabic and English builds. |

**Telematics ingest load test at 3x fleet volume** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: The telematics stream from Trakvia's Kafka feed covers about 1,150 devices reporting every 30 seconds. How would you show it handles 3 times that volume for 2 hours without message loss, given that the SOW does not name a load-test tool?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not state a message-loss check or treats a load run without a loss measurement as a pass. | States a loss check but gives no volume profile for the 3x load or no duration of 2 hours. | Describes a run at 3 times the current volume for 2 hours, measures sent against received messages to show zero loss, and says the load-test tool is to be confirmed with Cobaltway. | Meets the three bar and explains how the run is repeated after a failure, how lag and backlog are monitored, and how results are reported to the tech lead. |

**Field pilot ride-alongs and defect triage** [nice] · clause 6.2

Question: On a desert route with no signal, how would you check that captures are queued and synced correctly during a ride-along with a pilot driver, and how would you triage the defects you find before M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the no-signal condition or gives no way to record a defect. | Plans the no-signal check but does not state how a defect is logged or ranked before M3. | Describes checking queued captures and sync during the desert ride-along, records each defect with a severity, and names who fixes it before M3. | Meets the three bar and explains how each fixed defect is retested on the same route before sign-off. |

**Test readiness for M2 and M3** [nice] · clause 6.1

Question: What must be true about the automated UI tests, the load test and the pilot defect list for you to report test readiness at M2 and at M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no criterion for M2 or M3 readiness. | Names a criterion for one of the three test areas but not for the others, or gives no point at which readiness is reported. | Names a readiness criterion for the UI tests, the load test and the pilot defect list at M2, and the criteria for pilot sign-off at M3. | Meets the three bar and states which open defects would block M3, with the reason for each. |

Red flags: Reports the load test as passed without a message count showing zero loss.; Accepts simulated devices in place of real Android devices for handset coverage.; Treats the field pilot as complete without a desert-route ride-along on a route with no signal.

### Data engineer

**PostgreSQL 15 read replicas for the BI team** [MUST] · clause 5.2 · tests PostgreSQL 15

Question: How would you set up read replicas of the DriverLink PostgreSQL 15 database for the Client's BI team, so that they can read but not write, and how would you confirm the replicas are current?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention read-only access or any check on how current the replicas are. | Mentions read-only access but gives no check on replica lag, or describes a check with no access control. | Describes read replicas of PostgreSQL 15 with read-only access for the BI team, and explains how replica lag is measured and reported. | Meets the three bar and explains how replica access is audited and how a lag threshold triggers an alert to the tech lead. |

**Data dictionary for the BI team** [nice] · clause 5.2

Question: How would you write and maintain a data dictionary for the DriverLink tables that the Client's BI team will use, so that it stays accurate when the schema changes during Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe the content of the dictionary or any way to keep it current. | Describes the content of the dictionary but gives no way to keep it current as the schema changes. | Describes a dictionary covering the in-scope tables and columns, and a step in the change process that updates it for each schema change. | Meets the three bar and explains how the BI team confirms the dictionary against the replicas before it is handed over. |

**Replica availability agreed by phase** [MUST] · clause 5.2 · tests PostgreSQL 15

Question: The SOW gives no date for when the read replicas and data dictionary must be ready. How would you agree the phase for them with the tech lead and Cobaltway, and what would you need to start the work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts work without confirming a phase, or names no input needed to start. | Names a phase to target but does not confirm it with the tech lead or Cobaltway, or lists inputs with no owner. | Proposes a phase for the replicas and dictionary, gets it confirmed in writing by the tech lead and Cobaltway, and lists the inputs needed to start, each with an owner. | Meets the three bar and explains how the phase is re-checked if the Build schedule moves. |

Red flags: Builds BI dashboards or reports on the DriverLink database, which the Client's data team owns.; Gives BI users write access to the database or to the replicas.; Starts replica work without a confirmed phase for the replicas and dictionary.

### DevOps engineer

**Store publishing under the Client's developer accounts** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: How would you publish the driver app to Google Play and the Apple App Store under the Client's developer accounts, including distribution to internal test tracks before M2 and the store release at M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name the Client's developer accounts or omits internal test track distribution. | Names both stores and the Client's accounts but does not explain how internal test track builds reach testers before M2. | Names Google Play and the Apple App Store under the Client's accounts, describes internal test track distribution before M2, and describes the store release at M4. | Meets the three bar and explains how signing credentials are held and rotated without a personal account, and how a rejected store submission is handled. |

**Backend deployment pipeline to Azure AKS** [MUST] · clause 7.1 · tests Azure AKS

Question: Describe the pipeline that builds, tests and deploys the Node.js 20 services to Azure AKS in the Client's subscription. The SOW names no CI/CD service, so how would you choose one and get the choice confirmed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes no build, test and deploy stages, or names a CI/CD service as settled without confirmation. | Describes the stages but does not say how the CI/CD choice is made or confirmed with Cobaltway. | Describes build, test and deploy stages for the services to AKS in the Client's subscription, and explains the criteria for the CI/CD choice and the confirmation step. | Meets the three bar and explains how a failed deploy is rolled back and how the pipeline is kept the same across the non-production and production environments. |

**Environment separation and secrets in the Client's subscription** [nice] · clause 7.1 · tests Azure AKS

Question: How would you keep non-production and production environments separate in the Client's Azure subscription, and where would the secrets for the services live?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate environments or does not say where secrets are held. | Separates environments but holds secrets in a place that is shared or not named. | Separates non-production and production environments in the Client's subscription and states where secrets are held and who can read them. | Meets the three bar and explains how access is reviewed and how an exposed secret is replaced without a service outage. |

Red flags: Names a specific CI/CD service as decided without confirming it with Cobaltway, as the SOW names none.; Plans to run hosting operations after launch within the team, although the Client's IT team handles them.; Publishes the app under a developer account that is not the Client's.

### Integration engineer

**Trakvia Kafka feed consumption** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Consume Trakvia's position and engine-event stream from the Kafka feed, which covers about 1,150 devices reporting every 30 seconds. How would you handle ordering, duplicates and reconnects so that live truck positions stay correct?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention ordering, duplicates or reconnects, or treats the feed as always in order and complete. | Names one of ordering, duplicates or reconnects but does not show how the other two are handled. | Explains how the consumer handles ordering, duplicate messages and reconnects on the Trakvia Kafka feed, and how live truck positions are updated from them. | Meets the three bar and explains how a gap in a device's reports is detected and reconciled, and how the consumer resumes without losing messages. |

**Ingest consumer on Node.js 20** [MUST] · clause 2.5 · tests Node.js 20

Question: How would you build the telematics ingest consumer as a Node.js 20 service that keeps live truck positions and engine events current for the dispatch endpoints?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe how the consumer runs on Node.js 20 or how its output reaches the dispatch endpoints. | Describes the consumer but does not explain how positions reach the dispatch endpoints or how engine events are kept separate. | Describes the Node.js 20 consumer, how live truck positions and engine events are written, and how the dispatch endpoints read them. | Meets the three bar and explains how the consumer is kept from falling behind when the feed rate rises. |

**Feed failure and recovery** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: What would you check when a truck's position and engine events stop arriving from the Trakvia Kafka feed, and how would you tell a feed problem from a problem in your consumer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no check for a stalled feed, or cannot tell a feed fault from a consumer fault. | Names a check for the feed or the consumer but not a way to tell them apart. | Names a check on the feed and on the consumer for a stalled truck, and states how each one is ruled in or out. | Meets the three bar and explains the alert and the recovery step for each case, with the owner who is told. |

**Ingest throughput under 3x volume** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: What would you need to know about throughput and backlog before the telematics ingest can be run at 3 times the fleet volume for 2 hours without message loss?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no throughput or backlog measure for the ingest. | Names throughput but no backlog measure, or names a backlog measure with no volume figure. | Names throughput and backlog measures for the ingest at 3 times the current volume over 2 hours, and states what the consumer does when backlog grows. | Meets the three bar and explains how the consumer's capacity is planned from the measured rate and how that plan is checked with the load-test owner. |

Red flags: Treats the Kafka feed as reliable and skips duplicate and out-of-order handling.; Assumes the Trakvia credentials and test topic are available without a confirmed date and a named Client owner.; Picks a load-test tool for the 3x ingest test without noting that the SOW names none.

### Mobile engineer

**React Native app for Android and iOS** [MUST] · clause 2.1 · tests React Native

Question: How would you structure a React Native driver app for Android, which is primary and used by about 90 percent of the fleet, and for iOS, covering assigned jobs, navigation and proof of delivery?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate the Android and iOS work or does not cover jobs, navigation or proof of delivery. | Covers the Android and iOS work but not both of jobs and navigation, or does not say why Android is the priority. | Describes a React Native structure for Android (primary) and iOS covering assigned jobs, navigation and proof of delivery, and explains where the platforms differ. | Meets the three bar and explains how the Android-first priority affects the test and release plan for each platform. |

**Offline capture queue and sync** [MUST] · clause 2.2 · tests React Native

Question: How would you implement the local capture queue for proof-of-delivery captures so that nothing is lost and nothing is duplicated when signal returns, including on the desert route with no signal?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Relies on a live connection for capture, or does not explain how a queued capture is kept. | Describes a local queue but does not explain how duplicates are prevented on sync or how a lost capture is detected. | Describes a local queue that holds each capture until the backend confirms it, prevents duplicates on sync using a capture identifier, and reports any capture not confirmed. | Meets the three bar and explains how conflicts between two devices are resolved and how the queue behaves across an app restart with no signal. |

**Proof-of-delivery capture** [nice] · clause 2.1 · tests React Native

Question: How would you build the proof-of-delivery capture so that a driver can record a photo, a signature and a barcode scan, and so that an exception can be reported with the job it belongs to?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not cover all three capture types or does not link an exception to its job. | Covers the three capture types but does not explain how an exception is linked to its job. | Describes photo, signature and barcode capture, and explains how each capture and exception is linked to the job it belongs to. | Meets the three bar and explains how a capture is checked for completeness before the driver can leave the stop. |

**English and Arabic with right-to-left layout** [nice] · clause 2.1 · tests React Native

Question: How would you support English and Arabic in the driver app, including right-to-left layout for the job list, navigation and capture forms?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention Arabic or right-to-left layout. | Mentions Arabic and right-to-left layout but does not say how the layout is tested or how text direction is set per screen. | Explains how the app switches language and direction for the job list, navigation and capture forms, and how each screen is checked in both languages. | Meets the three bar and explains how mixed-direction content such as numbers and addresses is displayed correctly in both languages. |

Red flags: Relies on a live network connection for captures, which fails the offline requirement.; Accepts duplicate or lost records on sync without a way to detect them.; Ships English-only screens or leaves the right-to-left layout untested.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the scope, the four milestones, the budget flag and the excluded items. | A written summary sent to the tech lead that lists M1 to M4, the 38.4% budget flag and the excluded items. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Has an owner and a response date for each of the four open questions with Cobaltway. | An open-question log entry for the CI/CD tool, the load-test tool, the local development database and the read-replica timing, each with an owner. | W11 |
| End of week 2 | Fri 19 Feb 2027 | Has a scope trim or change-request decision ready for the M1 review. | A decision record on the budget flag, with the Cobaltway approver's sign-off or a change request submitted. | P1 |
| Day 30 | Tue 09 Mar 2027 | Runs a readiness review for the M2 signals across the driver app, the telematics ingest and the dispatch endpoints. | Review notes that give a status and an escalation decision for each workstream. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the architecture scope for the driver app, the Node.js 20 services on Azure and the telematics ingest. | A written list of the decisions that must be closed for M1. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Has a named owner and a decision date for the CI/CD tool, the load-test tool and the local development database. | Decision log entries for the three open technical choices, each with an owner and a Cobaltway confirmation step. | W12 |
| End of week 2 | Fri 19 Feb 2027 | Has a draft architecture and release plan reviewed with the delivery manager. | The draft plan in the project record, with review comments closed. | P1 |
| Day 30 | Tue 09 Mar 2027 | Has the sync contract and the dispatch endpoint contract agreed by the mobile and backend leads. | Integration review notes recording both contracts as agreed, with a named owner for each side. | W12 |

### Backend engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has access to the Azure-hosted PostgreSQL 15 development environment and the project repository. | A connection to the Azure-hosted database and a list of the tables in the current schema. | W3 |
| End of week 1 | Fri 12 Feb 2027 | Has an agreed schema for jobs, proof-of-delivery captures and exceptions, including the unique key for offline captures. | A schema review note signed off by the mobile lead and the tech lead. | W3 |
| End of week 2 | Fri 19 Feb 2027 | Has the dispatch endpoints documented as a versioned REST and WebSocket contract. | Versioned endpoint documentation in the repository, reviewed by the Client's console team. | W5 |
| Day 30 | Tue 09 Mar 2027 | Has a service running on Azure AKS in the Client's subscription, with Redis used for the agreed purpose. | The service running on AKS with its health checks passing, and Redis serving the agreed live-state data. | P2 |

### QA engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the test scope for the Android device coverage, the telematics load test and the field pilot. | A test scope note that lists the six Android devices by handset model and the load-test success criteria. | W6 |
| End of week 1 | Fri 12 Feb 2027 | Has a load-test tool options memo ready for the tech lead to take to Cobaltway. | A memo that lists candidate tools and the criteria for choosing one, with the choice marked as pending Cobaltway confirmation. | W7 |
| End of week 2 | Fri 19 Feb 2027 | Has a ride-along plan for at least 3 routes, including the desert route with no signal. | A ride-along plan in the project record that lists each route and the offline checks for it. | W8 |
| Day 30 | Tue 09 Mar 2027 | Runs the automated UI tests on real Android devices for the three handset models. | A test run log that lists each real device by handset model and shows the result for each. | W6 |

### Data engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has access to the PostgreSQL 15 environment in Azure and a list of the tables the BI team needs. | A list of the in-scope tables and columns, reviewed with the backend lead. | W10 |
| End of week 1 | Fri 26 Feb 2027 | Has the phase for the read replicas and the data dictionary agreed with the tech lead. | A decision log entry that fixes the phase for the replicas and the dictionary. | P2 |
| End of week 2 | Fri 05 Mar 2027 | Has read replicas set up for the Client's BI team with read-only access. | A read-only role tested from the BI side, with the replica lag measured and recorded. | W10 |
| Day 30 | Tue 23 Mar 2027 | Has the data dictionary for the in-scope tables complete and delivered to the Client's BI team. | The dictionary delivered and acknowledged in writing by the Client's data team. | W10 |

### DevOps engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has access to the Client's developer accounts for Google Play and the Apple App Store. | Access confirmed for both store consoles under the Client's accounts, with no personal accounts used. | W9 |
| End of week 1 | Fri 26 Feb 2027 | Has the CI/CD service decision logged with an owner. | A decision record for the CI/CD service, signed off by the tech lead and confirmed by Cobaltway. | W9 |
| End of week 2 | Fri 05 Mar 2027 | Has a pipeline that builds and deploys a backend service to Azure AKS in a non-production environment. | A pipeline run log showing the build and the deployment to AKS. | W9 |
| Day 30 | Tue 23 Mar 2027 | Distributes the Android and iOS builds to internal test tracks ahead of M2. | Internal test track builds distributed to the testers from the pipeline, with the distribution logged. | P2 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has confirmed the access status for the Trakvia Kafka feed test topic. | The access status recorded in the dependency log, with a named Client owner. | W4 |
| End of week 1 | Fri 26 Feb 2027 | Has a consumer that reads messages from the test topic and logs them. | A log of messages from the test topic, with counts per device. | W4 |
| End of week 2 | Fri 05 Mar 2027 | Has duplicate and out-of-order messages handled correctly on the test topic. | A test report that shows duplicate and out-of-order messages handled as designed. | W4 |
| Day 30 | Tue 23 Mar 2027 | Has live truck positions updated in the backend from the Node.js 20 consumer. | Positions visible through the dispatch endpoint in the internal environment. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has the React Native app project set up for Android and iOS. | The app build runs on an Android device and on an iOS device. | W1 |
| End of week 1 | Fri 26 Feb 2027 | Has the capture queue schema agreed with the backend. | The queue schema in the repository, reviewed and signed off by the backend lead. | W2 |
| End of week 2 | Fri 05 Mar 2027 | Has the job list and navigation screens running in English and Arabic with right-to-left layout. | Screenshots of the job list and navigation screens in both languages, reviewed by the tech lead. | W1 |
| Day 30 | Tue 23 Mar 2027 | Has the offline capture queue keeping proof-of-delivery captures across a signal loss, with each capture synced once. | A test run with signal off and then on, showing each capture synced exactly once and none lost. | W2 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
