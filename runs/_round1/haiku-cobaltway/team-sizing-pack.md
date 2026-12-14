# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:28 · model `haiku`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **126 person-weeks** against the SOW estimate of 95 (+32.6%).
- **Budget flag:** Plan is 32.6% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11.25 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Backend engineer | mid | · | 2 | 1 | 1 | 20 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 2.6 |
| DevOps engineer | mid | · | 1 | · | 1 | 10 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 7.1 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 3 | 3 | 1.5 | 33 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2 |
| QA engineer | mid | · | 1.75 | 2.25 | 0.75 | 20 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2, 6.3 |
| **Team FTE** | | **2** | **11.25** | **9.75** | **6.25** | **126** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Customer-facing shipment tracking website | Frontend engineer | out of scope | 8.1 |
| Route optimisation | - | out of scope | 8.2 |
| Reporting and BI dashboards built from the DriverLink database | BI analyst | client owned | 5.2 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Trakvia Kafka credentials and test topic | - | client owned | 5.1 |
| Pilot drivers and depot supervisor for the field pilot | - | client owned | 5.4 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Maintenance after M4 under a separate support agreement | - | later phase | 7.2 |

## Open questions for the client

- **On-device offline store:** Which local database or storage library will the app use to queue captures offline and hold the sync queue? Section 2.2 requires offline queuing but names no technology. (blocks: Mobile engineer)
- **CI/CD tooling:** Which CI/CD service and build-signing tooling will Orbitline use to build, sign and distribute to internal test tracks? Section 7.1 requires CI/CD but names no tool. (blocks: DevOps engineer)
- **Load-test tooling:** Which load-testing tool will be used for the 3x telematics ingest test in clause 6.3? No tool is named. (blocks: QA engineer)

## Workstreams found in the SOW

- **W1 Driver app for English and Arabic with right-to-left layout** (Mobile engineer, L, P2, P3, P4) · clause 2.1 · stack: React Native  
  > A React Native app for Android (primary, about 90 percent of the fleet) and iOS.
- **W2 Offline-first capture queue, sync and conflict handling** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job while the driver is offline.
- **W3 Backend services hosted on Azure** (Backend engineer, M, P2, P3, P4) · clause 2.4 · stack: Node.js 20, NestJS, PostgreSQL 15, Redis, Azure AKS, Azure Database for PostgreSQL  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure (AKS, Azure Database for PostgreSQL) in the Client's subscription.
- **W4 Trakvia telematics ingest, normalisation and live truck positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed, Node.js 20  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed, normalises it, and exposes live truck positions to the dispatch API.
- **W5 Dispatch API REST and WebSocket endpoints** (Backend engineer, M, P2) · clause 2.6 · stack: REST endpoints, WebSocket endpoints, NestJS  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W6 Telematics ingest load test at 3x fleet volume for 2 hours** (QA engineer, S, P2, P3) · clause 6.3  
  > Before M3, Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W7 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W8 Field pilot ride-alongs and pilot defect fixes** (QA engineer, M, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal, and fix pilot defects before M3.
- **W9 CI/CD pipelines and store and backend release publishing** (DevOps engineer, M, P2, P4) · clause 7.1 · stack: Azure AKS, Google Play, Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts, and sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W10 Project management for the engagement** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W11 Technical lead from Inception through Rollout** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget gap decision before kickoff** [MUST] · clause 4.1

Question: The DriverLink plan is 126 person-weeks against the SOW estimate of 95, a 32.6 percent overrun that the budget flag says must be resolved by trimming scope or raising a change request before kickoff. What options would you put to Cobaltway, what would each do to the P2 build team and to M2 and M4, and who decides?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proceeds with the 126 person-week plan, or does not mention the overrun against the 95 person-week estimate. | Names the overrun but offers only one option, or names scope trim or a change request without tying either to the 95 person-week estimate. | Names both scope trim and a change request, states the 32.6 percent gap against 95 person-weeks, says which workstream or phase each option changes, and names who signs off before kickoff. | Does everything in three, and also shows how each option moves the P2 peak of 11.25 FTE and the M2 and M4 milestones, and sets a decision deadline ahead of kickoff. |

**Milestone control through client pilot dependencies** [MUST] · clause 4.1

Question: M3 needs 40 pilot drivers and a depot supervisor at the Al Ain depot, and both are supplied by Cobaltway, not Orbitline. How would you plan M2, M3 and M4 so that a late client input is visible early and does not quietly move the M3 sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the milestones without naming who supplies the pilot drivers or the depot supervisor. | Names the client dependency for M3 but has no tracking step or early warning. | Names the Cobaltway-supplied pilot drivers and depot supervisor, sets up a tracker with one owner per input, and states the escalation step if an input is late against M3. | Does everything in three, and also links each client input to the phase it blocks, including the Trakvia test topic for P2 and the pilot for P3, and sets a go or no-go check before the pilot starts. |

**Open question closure** [nice] · clause 4.1

Question: Three questions are still open: the on-device store for offline captures (Q1, mobile), the CI/CD service and build-signing tooling (Q2, devops), and the load-test tool for the 3x ingest test (Q3, QA). Each blocks one role family. How would you get each closed, and whom would you escalate to if one is still open when the phase it blocks starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not identify the three open questions or the role each one blocks. | Lists the open questions but gives no owner, close-out route or escalation path. | Names Q1, Q2 and Q3 with the role each blocks, gives each an owner and a close-out route, and names the escalation if one is still open when its phase starts. | Does everything in three, and also tracks each open question against the interview-by date of the role it blocks, so no role is interviewed before its blocking question is closed. |

Red flags: Accepts the 126 person-week plan against the 95 person-week estimate without a scope or change-request decision.; Treats the Trakvia Kafka credentials and test topic, or the pilot drivers and depot supervisor, as Orbitline's to provide.; Adds route optimisation or the customer-facing shipment tracking website to the plan, both of which the SOW excludes.

### Tech lead

**Architecture approval for M1** [MUST] · clause 4.1

Question: M1 is approval of the architecture and release plan. The system has a React Native app, a NestJS backend on Node.js 20 with PostgreSQL 15 on Azure Database for PostgreSQL and Redis, hosted on AKS, and a Trakvia Kafka feed that feeds the dispatch API. What would your architecture show at M1, and which decisions would be costly to change once P2 starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the architecture without naming the app, the backend or the Trakvia feed, or says no decisions are locked at M1. | Names the app, backend and feed, but does not say which decisions would be costly to change after P2 starts. | Shows the React Native app, the NestJS backend on Node.js 20 with PostgreSQL 15, Redis and AKS, and the Trakvia feed to the dispatch API, and names the locked decisions, such as the sync model and the ingest path, before P2. | Does everything in three, and also gives a cost or risk for each locked decision and names the reversal path if one must change after M1. |

**Technology decisions for open questions** [MUST] · clause 4.1

Question: Three technology choices are still open for DriverLink: the on-device store that holds offline captures and the sync queue, the CI/CD service and build-signing tooling, and the load-test tool for the 3x ingest test. How would you decide each one, what evidence would you need, and what would you tell the team if a decision slipped past the start of its phase?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Picks one of the three without criteria, or does not address the open questions. | Addresses the open choices but gives no selection criteria or no decision record. | Treats the offline store, the CI/CD tooling and the load-test tool as three separate decisions, gives selection criteria for each, and says how each decision is recorded before its phase. | Does everything in three, and also names a fallback option for each decision and the criterion that would trigger switching to it. |

**Interface contracts between app, dispatch and feed** [nice] · clause 2.6

Question: The driver app, the dispatch system and the position service that consumes the Trakvia feed all depend on the dispatch API's documented REST and WebSocket endpoints. Where would you draw the contract boundaries, and what changes if a driver app on an older version is still in the field?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the documented REST and WebSocket endpoints or the boundary between the app and dispatch. | Names REST and WebSocket endpoints but does not say who owns each contract or how versions are handled. | Names the dispatch API's REST and WebSocket endpoints as the contract between app and dispatch, states who owns each contract, and says how an app on an older version keeps working. | Does everything in three, and also states the compatibility window and the test that shows an endpoint change does not break the driver app. |

**Test strategy and M3 sign-off** [nice] · clause 6.3

Question: Before M3, telematics ingest must hold without message loss at three times the current fleet volume for two hours, and the field pilot must sign off with 40 drivers at the Al Ain depot. How would you lay out the test strategy so that M3 sign-off rests on evidence and not on the pilot simply going well?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no load-test or pilot sign-off evidence. | Names the load test or the pilot, but sets no pass criteria tied to M3. | Ties the 3x, two-hour ingest test with zero message loss and the 40-driver pilot to M3, states the pass criteria, and names who signs off. | Does everything in three, and also names which test failures would block M3 and which would be logged as defects to fix after it. |

Red flags: Locks in the offline store, the CI/CD service or the load-test tool as settled without a recorded decision.; Designs route optimisation into the architecture, which Cobaltway keeps with its current routing vendor.; Plans the customer-facing shipment tracking website into P2 build scope, which the SOW places in 2028.

### Backend engineer

**NestJS service design for dispatch** [MUST] · clause 2.4 · tests Node.js 20, NestJS

Question: Dispatch needs live truck positions over WebSocket and documented REST endpoints, served from one NestJS service on Node.js 20. How would you split modules, controllers and gateways for the dispatch API, and where would normalised Trakvia positions enter the service?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic Node.js service with no NestJS structure, or does not separate REST from WebSocket handling. | Names NestJS and both endpoint types, but does not say how modules or the position flow are split. | Names NestJS modules, controllers and WebSocket gateways, separates REST from WebSocket handling, and says where normalised positions enter the service and reach connected clients. | Does everything in three, and also explains how connection load and message fan-out are handled on the live position channel, and how the design holds under the 3x ingest test. |

**Data model for offline capture sync** [MUST] · clause 2.4 · tests PostgreSQL 15, Redis, Azure Database for PostgreSQL

Question: Driver captures are queued offline and synced without duplicates or lost records, and jobs can be reassigned while a driver is offline. How would you design the PostgreSQL 15 tables on Azure Database for PostgreSQL, and use Redis, so that a repeated sync is rejected and a reassigned job resolves cleanly?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention duplicate handling, or uses Redis as the only store for capture records. | Mentions a unique key or Redis, but not both, and does not tie either to job reassignment. | Names PostgreSQL 15 on Azure Database for PostgreSQL as the record of truth, puts an idempotency or unique key on each capture, states what Redis holds and why, and gives a rule for a reassigned job. | Does everything in three, and also describes the record version that resolves a reassignment conflict and how a sync retry after a database failover behaves. |

**AKS packaging and environment configuration** [nice] · clause 2.4 · tests Azure AKS

Question: The backend runs on AKS in the Client's Azure subscription and is deployed through the DevOps pipeline during P2, then again for the P4 rollout. What would you package and configure for each service so it runs in that subscription without code changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention AKS or the Client's subscription. | Names AKS but gives no packaging or per-environment configuration step. | Explains how each NestJS service is packaged for AKS, how configuration is supplied per environment without code changes, and what access the Client's subscription needs before a deploy. | Does everything in three, and also describes health checks, the rolling update behaviour and a rollback path used during the P4 rollout. |

**Documented REST and WebSocket endpoint contract** [MUST] · clause 2.6 · tests REST endpoints, WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints for the dispatch API. How would you document those endpoints, version them, and prove that a change to one does not break the driver app already on the fleet?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention documenting or versioning the endpoints. | Mentions documentation or versioning for REST or WebSocket, but not both, or does not address driver app compatibility. | Documents the REST and WebSocket endpoints in a specification, states the versioning rule, and names a compatibility test showing that an endpoint change leaves the current driver app working. | Does everything in three, and also explains how a WebSocket message schema change is rolled out across mixed app versions, and how the contract is checked in the pipeline. |

Red flags: Has the mobile app write capture records straight into PostgreSQL 15, bypassing the backend sync rules.; Uses Redis as the only copy of captured records.; Changes a documented endpoint without a version path.

### DevOps engineer

**Store publishing under the Client's developer accounts** [MUST] · clause 7.1 · tests Google Play, Apple App Store

Question: DriverLink is published to Google Play and the Apple App Store under the Client's developer accounts. It reaches internal test tracks in P2 and store release for M4. What must be in place on the Client's accounts before the first internal build, and how do the two stores' release steps differ?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no store, or assumes Orbitline's own developer accounts. | Names both stores but does not mention the Client's developer accounts or the internal test track step. | Names Google Play and the Apple App Store under the Client's developer accounts, lists the access needed before the first internal build, and explains the internal test track step before M2 and the store release before M4 for each store. | Does everything in three, and also names a store review lead-time risk for the M4 release and the fallback if a store review delays it. |

**CI/CD build, sign and distribute** [MUST] · clause 7.1

Question: CI/CD must build the app, sign it and distribute it to internal test tracks on both platforms, and the backend deployment pipelines must deploy to Azure. Q2 is still open on the CI service and signing tooling. Without choosing a tool, what does each pipeline stage do, who holds the signing material, and what must be decided before the pipeline is built?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes no pipeline stage, or only a build step. | Lists build and distribute but leaves out signing, or treats Android and iOS as one path. | Describes build, sign and distribute stages for both platforms and the backend deploy, states who holds the signing material, and names the Q2 CI/CD tooling decision as needed before the pipeline is built. | Does everything in three, and also describes a repeatable build with versioning per test track and a rollback route for a bad internal build. |

**Backend deployment to AKS** [nice] · clause 7.1 · tests Azure AKS

Question: Backend deployment pipelines on Azure must deploy services to AKS in the Client's subscription for P2 and P4. What steps does a backend deploy run, what happens to a failed deploy during the P4 rollout, and who can approve a deploy?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention AKS or the deployment steps. | Names AKS and a deploy step, but gives no approval or failure handling. | Describes the AKS deploy steps for the backend in the Client's subscription, what happens on a failed deploy, and who approves a deploy during P4. | Does everything in three, and also describes how the deploy is verified after it runs and how a rollback is timed so the M4 date is not put at risk. |

**Rollout sequencing for M4** [nice] · clause 7.1

Question: The store release and fleet rollout at M4 depend on the backend being live. How do you sequence the backend deploy and the store release so the fleet is never on an app version the backend no longer supports?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not sequence the store release relative to the backend deploy. | Names an order but no version compatibility check. | Sets the order of backend deploy and store release for M4, names the version compatibility check, and says what the release gate requires before fleet rollout. | Does everything in three, and also describes a staged fleet rollout and the condition that triggers a halt. |

Red flags: Offers to run hosting operations after launch, which the Client's IT team owns.; Names a specific CI service or signing tool as already chosen before Q2 is answered.; Publishes to the stores under Orbitline's own developer accounts, which the SOW does not provide.

### Integration engineer

**Trakvia Kafka feed consumption** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Orbitline consumes Trakvia's position and engine-event stream, about 1,150 devices reporting every 30 seconds, through Trakvia's Kafka feed. How would you consume it, handle duplicate and late messages, and use the client-provided test topic before the live feed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic message queue without the Trakvia Kafka feed or the device volume. | Names the Kafka feed and the volume, but not how duplicates or late messages are handled. | Explains how the consumer reads the Trakvia Kafka feed at about 1,150 devices every 30 seconds, drops duplicates, places late messages correctly, and uses the client-provided test topic before the live feed. | Does everything in three, and also covers replay after a consumer outage, and how the feed is checked against the 3x volume target before the pilot. |

**Normalising positions for dispatch** [MUST] · clause 2.5 · tests Node.js 20, Trakvia Kafka feed

Question: Normalised Trakvia positions must reach the dispatch API as live truck positions, built as a Node.js 20 service. What does the normalisation step do, which fields does it produce for a truck position, and how is the result exposed to dispatch?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe normalisation or how positions reach dispatch. | Describes a normalisation step but not the fields it produces or the path to dispatch. | Describes a Node.js 20 normalisation step that maps position and engine-event data into one truck-position format, and says how the result is exposed to the dispatch API. | Does everything in three, and also shows how positions and engine events are kept separate and how stale positions are marked. |

**Feed reliability under load** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: Before M3, telematics ingest must run without message loss at three times the current fleet volume for two hours. How would you design the Trakvia consumer so that loss can be measured during that test, and what would you record?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention loss measurement or the 3x load. | Mentions the load but gives no way to detect loss. | Names per-message and per-device counters or checks that show whether any message was lost, and says what is recorded during the two-hour run. | Does everything in three, and also describes how the consumer recovers from lag without loss and how that recovery shows in the test result. |

Red flags: Assumes the Client's Trakvia credentials and test topic are in place without checking.; Builds route optimisation on the position data, which Cobaltway keeps with its routing vendor.; Treats engine events and positions as one undifferentiated stream.

### Mobile engineer

**Bilingual right-to-left React Native UI** [MUST] · clause 2.1 · tests React Native

Question: DriverLink runs in English and Arabic with right-to-left layout, on Android (about 90 percent of the fleet, the primary platform) and on iOS, built in React Native. How do you structure the screens so the Arabic right-to-left layout is correct on both platforms without duplicating screens?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention Arabic, right-to-left layout or Android as the primary platform. | Mentions right-to-left or Arabic, but gives no approach that works across both platforms. | Explains one React Native screen structure with direction-aware layout for Arabic and English, checked on Android and iOS, with Android as the primary test target. | Does everything in three, and also names how mirrored icons, numbers and mixed-direction text are handled, and how right-to-left layout is tested on a real device. |

**Offline capture queue and sync** [MUST] · clause 2.2 · tests React Native

Question: The app must work fully offline, queue every capture locally, and sync without duplicates or lost records when signal returns, including when dispatch reassigns a job while the driver is offline. Without naming a storage library, how does the queue persist, how does sync avoid duplicates, and what conflict rule applies to a reassigned job?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes syncing only when online, with no local queue. | Describes a local queue but no duplicate protection or reassignment rule. | Explains a queue that survives app restarts, a per-capture key the backend uses to reject repeats, and a conflict rule for a job reassigned while offline, and names the on-device storage choice as still open. | Does everything in three, and also describes queue limits, backlog recovery, and how the queue is tested on a route with no signal. |

**Pilot defect fixes on the Android build** [nice] · clause 2.1 · tests React Native

Question: During the field pilot with 40 drivers at the Al Ain depot, drivers report defects in the Android build, which is about 90 percent of the fleet. How do you triage a pilot defect, ship a fix before M3, and avoid breaking the offline queue while doing so?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe triage or fixing defects in the Android build. | Describes triage but no route to ship a fix before M3. | Describes triage by severity, a fix in the Android build, and a regression check on the offline queue before the fix goes to the pilot. | Does everything in three, and also describes how the fix is verified on a no-signal route before M3 sign-off. |

Red flags: Syncs captures straight to the backend with no local queue, which breaks the offline requirement.; Treats iOS as primary and Android as secondary, against the fleet mix.; Presents a specific storage library as the decided choice before Q1 is closed.

### QA engineer

**Three-times, two-hour ingest load test** [MUST] · clause 6.3

Question: Before M3, telematics ingest must be load-tested at three times the current fleet volume for two hours without message loss, with about 1,150 devices reporting every 30 seconds today. Without naming a tool, how do you generate that load, measure message loss, and decide pass or fail?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the 3x volume or the two-hour duration. | Mentions the load but gives no way to measure loss or set pass criteria. | Sets the test at three times the fleet volume for two hours, measures sent against received messages to find loss, states that zero loss is a pass, and names the load-test tool as an open decision (Q3). | Does everything in three, and also explains how the test feed reflects the real Trakvia message mix, and how any loss found in the run is traced to a cause. |

**Real-device automated UI coverage** [MUST] · clause 6.1

Question: Orbitline runs automated UI tests on at least six real Android devices covering the fleet's three most common handset models, plus two iOS devices. How would you identify those three handset models for DriverLink, and which flows would the automated UI tests cover on each device?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention real devices or the handset coverage rule. | Mentions real devices but not how the three handset models are chosen or which flows are covered. | Describes choosing the three most common fleet handset models, six Android devices covering them plus two iOS devices, and names the offline capture and Arabic right-to-left flows in the automated set. | Does everything in three, and also states how device coverage is re-checked if the fleet's handset mix changes during the build. |

**Ride-alongs and pilot defect handling** [MUST] · clause 6.2

Question: Orbitline staff ride along with pilot drivers on at least three routes before M3, including one desert route with no signal, and fix pilot defects before sign-off. What do you record on a ride-along, and how does a defect from the desert route get fixed and retested before M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention ride-alongs or the no-signal route. | Mentions ride-alongs but gives no record or fix path for defects. | Names at least three routes including the no-signal desert route, sets out what each ride-along records, and states how a defect is logged, fixed and retested before M3 sign-off. | Does everything in three, and also describes how offline capture is checked on the no-signal route and how pilot defects are ranked against the M3 deadline. |

Red flags: Declares the 3x load test passed without a measured message-loss figure.; Runs the load test against live fleet data rather than the client-provided test topic.; Counts simulator or emulator runs as meeting the real-device requirement for automated UI tests.; Leaves the desert no-signal route out of the pilot ride-alongs.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Holds the SOW budget brief: 126 person-weeks against the 95 person-week estimate, with the scope trim and change request options set out. | Written options note, covering the 32.6 percent variance, shared with the Client sponsor and internal leadership. | W10 |
| End of week 1 | Fri 12 Feb 2027 | Each open question Q1, Q2 and Q3 has a named owner and a close-out route. | Open-question log with owner and route for each item, reviewed with the tech lead. | W10 |
| End of week 2 | Fri 19 Feb 2027 | The M1 architecture and release plan is with approvers. | Approval request for M1 issued with the architecture and release plan attached. | P1 |
| Day 30 | Tue 09 Mar 2027 | Client inputs for the build and the pilot are tracked: Trakvia credentials and test topic, pilot drivers, and depot supervisor. | Tracker showing each client input with its owner, status and the phase it blocks. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the stack and the excluded scope, so no build work starts on excluded items. | One-page note listing the stack items and the excluded items, each with its clause. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Architecture is drafted across the React Native app, the NestJS backend and the Trakvia feed path. | Draft architecture reviewed by the backend, mobile and integration leads, with review comments logged. | W11 |
| End of week 2 | Fri 19 Feb 2027 | Decisions for the on-device offline store, the CI/CD tooling and the load-test tool are recorded or escalated. | Decision record for each of Q1, Q2 and Q3, or an escalation note with an owner. | P1 |
| Day 30 | Tue 09 Mar 2027 | The build-phase technical review is run against the M2 feature-complete criteria. | Review record with a go or no-go decision for each M2 criterion. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has working access to the Client's Azure subscription for AKS and Azure Database for PostgreSQL. | Confirmed access to the AKS cluster and the database in the Client's subscription. | W3 |
| End of week 1 | Fri 26 Feb 2027 | The NestJS service on Node.js 20 starts locally against PostgreSQL 15 and Redis. | Service health check passes against local PostgreSQL 15 and Redis, with the run output attached. | W3 |
| End of week 2 | Fri 05 Mar 2027 | The dispatch API endpoint specification for REST and WebSocket is agreed with the mobile and integration leads. | Endpoint specification signed off by the mobile and integration leads. | W5 |
| Day 30 | Tue 23 Mar 2027 | Capture ingestion rejects repeated sync submissions during the build phase. | Test log showing a repeated submission rejected and the original record kept. | P2 |

### DevOps engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Access to the Client's Google Play and Apple developer accounts is confirmed. | Written confirmation from the Client that both store accounts are available to the team. | W9 |
| End of week 1 | Fri 26 Feb 2027 | CI/CD scope is written for build, sign and distribute, with the Q2 tooling decision pending or recorded. | Pipeline stage list with a status line for Q2. | W9 |
| End of week 2 | Fri 05 Mar 2027 | The backend deploy to AKS runs from the pipeline. | Pipeline run log showing a backend deploy to AKS. | W9 |
| Day 30 | Tue 23 Mar 2027 | Builds reach the internal test tracks on both store platforms during the build phase. | Track distribution record for Google Play and Apple App Store internal test tracks. | P2 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Credentials and the test topic for the Trakvia Kafka feed are confirmed as received. | Written confirmation of receipt of the credentials and test topic. | W4 |
| End of week 1 | Fri 26 Feb 2027 | The consumer reads test topic messages and writes them in one normalised record format. | Sample of consumed messages next to the normalised output. | W4 |
| End of week 2 | Fri 05 Mar 2027 | Normalised truck positions are available to the dispatch API from the Node.js 20 service. | Dispatch API test receives normalised positions from the feed path. | W4 |
| Day 30 | Tue 23 Mar 2027 | Duplicate and late message handling is tested during the build phase. | Test results showing duplicates dropped and late messages placed in order. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | The React Native project builds for Android and iOS. | A build runs on one Android device and one iOS device. | W1 |
| End of week 1 | Fri 26 Feb 2027 | English and Arabic screens are reviewed for right-to-left layout. | Screen review record with a right-to-left check for each screen. | W1 |
| End of week 2 | Fri 05 Mar 2027 | The offline queue design is approved once the on-device store decision is recorded. | Approved design note, linked to the decision record for Q1. | W2 |
| Day 30 | Tue 23 Mar 2027 | Offline captures sync without duplicates or lost records during the build phase. | Test run in which a capture made offline syncs once after reconnect and is not lost. | P2 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | A shortlist of the fleet's three most common handset models is in hand. | List of three handset models with fleet counts. | W7 |
| End of week 1 | Fri 26 Feb 2027 | A device set of six Android and two iOS devices is assembled for the automated UI tests. | Device inventory checked against the six Android and two iOS requirement. | W7 |
| End of week 2 | Fri 05 Mar 2027 | The load-test tool decision (Q3) is recorded and the 3x, two-hour test plan is drafted. | Test plan showing the load profile, the loss measurement and the pass criteria. | W6 |
| Day 30 | Tue 23 Mar 2027 | The ride-along plan covers three routes, including the desert no-signal route, before the field pilot. | Ride-along schedule and defect log template agreed with the pilot team. | W8 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
