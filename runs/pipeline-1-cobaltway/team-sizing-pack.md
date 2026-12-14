# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 19:27 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **129 person-weeks** against the SOW estimate of 95 (+35.8%).
- **Budget flag:** Plan is 35.8% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| DevOps engineer | mid | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 7.1 |
| Backend engineer | mid | · | 1.5 | 1.5 | 1 | 17 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 2.6, 5.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 3.25 | 3.25 | 1.75 | 36 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3, 7.1 |
| QA engineer | mid | · | 1.75 | 1.75 | 0.75 | 19 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2, 6.3 |
| **Team FTE** | | **3** | **11** | **11** | **6.5** | **129** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Changes to the dispatcher web console | Frontend engineer | client owned | 2.6 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Post-launch hosting operations | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance under a separate support agreement | - | later phase | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | third party owned | 8.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should be used for build, signing, distribution and backend deployment pipelines (for example Azure DevOps or GitHub Actions)? (blocks: DevOps engineer)
- **Load-test tool:** Which load-test tool should be used for the 3x telematics ingest test, and is a test environment available that can take that volume? (blocks: QA engineer)
- **On-device local database:** Which local database or storage library should the React Native app use for offline queuing of captures? (blocks: Mobile engineer)
- **In-app navigation:** Which maps or navigation provider or SDK should the driver app use for turn-by-turn navigation? (blocks: Mobile engineer)

## Workstreams found in the SOW

- **W1 Driver app: jobs, navigation, proof of delivery, exceptions** (Mobile engineer, L, P2, P3, P4) · clause 2.1 · stack: React Native (Android and iOS)  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first capture queue and conflict-safe sync** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native (Android and iOS)  
  > sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job
- **W3 English and Arabic localisation with full RTL layout** (Mobile engineer, S, P2, P3) · clause 2.3 · stack: React Native (Android and iOS)  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services for jobs, proof of delivery and location** (Backend engineer, M, P2, P3, P4) · clause 2.4 · stack: Node.js 20 with NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL)  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W5 Dispatch REST and WebSocket endpoints with documentation** (Backend engineer, S, P2, P3) · clause 2.6 · stack: REST and WebSocket endpoints  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W6 Trakvia telematics Kafka ingest and live truck positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds)
- **W7 Read replicas and data dictionary for client BI team** (Backend engineer, S, P2, P3) · clause 5.2 · stack: PostgreSQL 15  
  > Orbitline provides read replicas and a data dictionary only
- **W8 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native (Android and iOS)  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models
- **W9 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W10 Telematics ingest load test at 3x fleet volume** (QA engineer, S, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W11 CI/CD and backend deployment pipelines on Azure** (DevOps engineer, M, P1, P2, P3, P4) · clause 7.1 · stack: Azure (AKS, Azure Database for PostgreSQL)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W12 Store publication under client developer accounts** (Mobile engineer, S, P4) · clause 7.1 · stack: Google Play and Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W13 Project management** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W14 Technical leadership and architecture** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance and change control** [MUST] · clause 4.1

Question: The DriverLink staffing plan comes out 35.8 percent over the SOW estimate before kickoff. Walk us through what you do in the first week: what you put in front of Cobaltway, what options you offer, and what you do not change on your own.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overrun silently or cutting roles or QA without client discussion; does not mention a change request. | Says the overrun must be raised with the client but gives no options or numbers, or offers only one option (cut scope). | Names a change request or scope trim as the route, presents at least two options with their hour impact, and says the plan's roles and numbers stay unchanged until the client decides. | Does all of the above and also ties each option to the M1 to M4 milestones, states what the client loses under each, and says when the decision is needed to protect the start date. |

**Milestone and phase control across M1 to M4** [MUST] · clause 4.1

Question: DriverLink has four phases: Inception, Build, Field pilot and Rollout, each ending in a milestone, with the M3 pilot of 40 drivers at the Al Ain depot in the middle. How do you track progress against each milestone, and what do you do when the Build phase is slipping with two weeks left?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes generic status meetings; does not name the milestones or what must be true for each. | Names the milestones but gives no exit criteria or leading indicators; reacts to slippage by asking for overtime. | States an exit criterion for each of M1 to M4 (for example feature-complete on internal test tracks for M2), names a leading indicator, and describes a concrete slip response such as re-sequencing or escalating a scope decision. | Does all of the above and also shows how a Build slip compresses the two-week pilot, names who must approve any pilot change, and states what is reported to the client and when. |

**Resolving blocking open questions** [nice] · clause 4.1

Question: Four decisions are open: the CI/CD service, the load-test tool and test environment, the on-device storage for offline queuing, and the navigation provider. How do you get these closed, and in what order?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Leaves the decisions to the engineers or does not mention an owner or deadline. | Lists the open items and says they will be raised, but gives no owner, deadline or order. | Assigns each decision an owner and a due date tied to the start of the role it blocks, and orders them by what blocks work soonest. | Does all of the above and also states the cost of a late decision per item, gives the client a recommendation with trade-offs for each, and records the outcome in a decision log. |

**Pilot readiness and sign-off** [nice] · clause 6.2

Question: The M3 pilot includes ride-alongs on at least 3 routes, including a desert route with no signal. What do you need in place before the pilot starts, and how do you decide the pilot can be signed off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the pilot is signed off when the client is happy; no readiness checks. | Lists readiness items (devices, drivers) but no defect or sign-off criteria. | Names readiness items including the three routes and the no-signal route, and defines sign-off criteria such as open defect severity and driver count. | Does all of the above and also sets a defect triage cadence during the pilot, names who accepts risk for open defects, and plans how fixes reach the pilot drivers before Rollout. |

Red flags: Offers to change role numbers, dates or scope in the plan without a client-approved change request.; Cannot name the four milestones or what each one signs off.; Treats the budget overrun as someone else's problem.

### Tech lead

**Architecture and release plan for M1** [MUST] · clause 4.1

Question: M1 requires an approved architecture and release plan within Inception. For DriverLink, what goes in each document, and what decisions must be made before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic architecture diagram; does not mention the app, the backend, the telematics feed or the stores. | Covers the app and backend components but omits the release path or the open decisions. | Covers app, backend, Trakvia feed and store release; lists the decisions needed before Build (offline storage, navigation provider, CI/CD service) and who decides. | Does all of the above and also names the riskiest assumptions, states how each is tested early in Inception, and defines what would reopen the plan after M1. |

**End-to-end design from Trakvia feed to driver and dispatch** [MUST] · clause 2.5

Question: About 1,150 devices report every 30 seconds through Trakvia's Kafka feed, and the backend must serve live positions and jobs to dispatch and drivers. How would you split responsibilities between the ingest and the backend services, and where would you put the boundaries?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes the app or console reading directly from the feed, or does not separate ingest from services. | Separates ingest from services but does not address volume (about 38 messages per second), duplicates or failure. | Defines an ingest boundary, a store for current positions and one for history, states the rate, and says how duplicates and consumer failure are handled. | Does all of the above and also sizes for the 3x load-test target, names what is observable (lag, loss) and who owns each metric. |

**Offline sync design risk** [nice] · clause 2.2

Question: Clause 2.2 requires sync without duplicates or lost records, including when dispatch reassigns a job while the driver is offline. What contract between the app and the backend would you require, and how would you review it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the latest write wins or does not mention reassignment. | Mentions idempotency or conflict handling in general terms with no rule for the reassigned-job case. | Specifies a client-generated record identifier for de-duplication and a stated server rule for a reassigned job, including what the driver is told. | Does all of the above and also specifies a test that proves no loss or duplication under repeated retries and a mid-sync reassignment. |

**Engineering standards and review across roles** [nice] · clause 4.1

Question: You lead a team that peaks at 11 FTE across mobile, backend, integration and QA. What do you review personally, what do you delegate, and how do you keep interfaces consistent?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to review all code personally or none of it. | Delegates reviews but names no interfaces or standards. | Names the interfaces you own (app to backend, feed to backend), what is delegated, and a review rule such as required reviewers per change. | Does all of the above and also describes how decisions are recorded and how disagreements between roles are resolved within a set time. |

Red flags: Proposes technology outside the agreed stack without a reason tied to a clause.; Cannot explain how duplicates or lost records are prevented.; Treats architecture as a one-off document rather than something verified in Inception.

### DevOps engineer

**Mobile CI/CD: build, sign, distribute to internal test tracks** [MUST] · clause 7.1

Question: The SOW requires CI/CD that builds, signs and distributes the DriverLink app to internal test tracks, and the CI/CD service is still undecided. How would you design the pipeline so it works with whichever service the client picks, and what would you need from the client?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a tool preference without describing stages, or cannot describe signing. | Describes build and distribute stages but omits signing or where credentials live. | Describes build, sign and distribute stages for Android and iOS, keeps the pipeline definition independent of the service, and lists what is needed from the client (accounts, signing material). | Does all of the above and also describes how a failed build or expired signing credential is detected, who is alerted, and how a tester's build is traced to a commit. |

**Backend deployment pipelines on Azure AKS** [MUST] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: The backend runs on AKS with Azure Database for PostgreSQL in the Client's subscription. Describe your deployment pipeline from merge to running service, including how you roll back and what access you need in the client's subscription.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes manual deployment or does not mention AKS or the database. | Describes automated deployment to AKS but no rollback, or no mention of the client's subscription access. | Describes build, deploy to AKS, database migration handling and rollback, and names the minimum access needed in the client's subscription. | Does all of the above and also separates environments, describes handling of secrets, and states how the pipeline is handed over given that post-launch hosting is run by the client's IT team. |

**Signing keys and release access under client accounts** [nice] · clause 7.1

Question: The pipeline you build signs and distributes the app, and the stores are published under the Client's developer accounts. How do you handle signing keys and account access in the pipeline so Orbitline does not hold the client's credentials longer than necessary?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes storing keys in the repository or on a personal machine. | Uses a secrets store but does not say who owns the keys or how access is revoked. | States that the client owns the accounts and keys, describes pipeline access via a secrets store and scoped roles, and how access is removed after Rollout. | Does all of the above and also describes key rotation, an audit trail of who triggered a release, and a recovery path if a signing key is lost. |

Red flags: Names a CI/CD service as already decided when the client has not chosen.; Plans to keep client credentials in source control.; Proposes running hosting operations after launch, which the client's IT team owns.

### Backend engineer

**NestJS services for jobs, proof of delivery and location** [MUST] · clause 2.4 · tests Node.js 20 with NestJS

Question: Design the Node.js 20 and NestJS service for receiving proof of delivery from drivers whose phones retry after losing signal. How do you make the endpoint safe for duplicate submissions, and how do you structure the modules?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts each request as new; no duplicate handling. | Mentions idempotency but cannot say what key is used or what is returned on a repeat. | Uses a client-supplied identifier as an idempotency key, returns the original result on a repeat, and separates the work into NestJS modules with validation on input. | Does all of the above and also covers a reassigned job arriving late, the response the app needs, and tests for repeated and concurrent submissions. |

**PostgreSQL 15 data model and BI read replicas** [MUST] · clause 5.2 · tests PostgreSQL 15

Question: Orbitline provides read replicas and a data dictionary only, and Cobaltway's data team builds its own reporting. How do you design the PostgreSQL 15 schema and the replica so BI queries cannot slow down driver traffic, and what goes in the data dictionary?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives BI users access to the primary database or does not mention a dictionary. | Uses a read replica but gives no access limits, lag handling or dictionary content. | Directs BI to a read replica with a read-only role, notes replica lag, and lists dictionary content (tables, columns, meaning, units, status values). | Does all of the above and also describes how schema changes are communicated to the data team before they ship and how dictionary accuracy is checked. |

**Documented REST and WebSocket endpoints** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints, and the in-house team makes all console changes. How do you design and document the endpoints so the client's team can use them without us?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Documentation is a later task or only code comments. | Documents REST requests but not WebSocket messages, errors or versioning. | Documents each REST route and WebSocket message with fields, errors and authentication, and states how breaking changes are handled. | Does all of the above and also provides runnable examples, validates the documentation against the running service, and confirms usability with the client's team. |

**Redis usage** [nice] · clause 2.4 · tests Redis

Question: Where in the DriverLink backend would you use Redis, for example for current truck positions or job state, and what happens when Redis is empty or unavailable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses Redis as the only record of data that must not be lost. | Names a use but not expiry or the behaviour when Redis is unavailable. | Names a specific use, sets expiry, and says PostgreSQL stays the source of truth with a defined fallback. | Does all of the above and also describes cache warm-up after a restart and a way to detect stale entries. |

**Running on AKS and Azure Database for PostgreSQL** [nice] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: The services run on AKS with Azure Database for PostgreSQL in the Client's subscription. What do you configure in the services so they run well there (health checks, config, connections)?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention health checks, configuration or connection limits. | Mentions health checks or configuration but not database connection management. | Describes health and readiness checks, environment-based configuration, and connection pooling limits against the managed database. | Does all of the above and also describes graceful shutdown during a rollout and how a failed database failover is tolerated. |

Red flags: Gives BI users access to the primary database.; Offers to build dashboards or console changes, which the client owns.; Cannot explain how a repeated submission is handled.

### Integration engineer

**Consuming the Trakvia Kafka feed at fleet volume** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia's feed carries position and engine events from about 1,150 devices reporting every 30 seconds. How do you consume it, what rate does that imply, and how do you handle a consumer restart without losing or double-counting messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot estimate the rate or describe offsets and restarts. | Estimates the rate (about 38 messages per second) but treats restarts as a rerun from the start or does not discuss duplicates. | States about 38 messages per second, explains committed offsets and consumer groups, and makes processing safe to repeat. | Does all of the above and also covers ordering per device, malformed messages and a plan for catching up after an outage. |

**Live truck positions for dispatch** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Dispatchers need current truck positions from the stream. How do you decide what the latest position is when messages arrive late or out of order, and how do you show that a truck has stopped reporting?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses arrival order as the latest position and has no way to show a silent truck. | Uses the device timestamp to pick the latest position but sets no rule for a silent truck. | Compares the device event time to the stored one and keeps the newer, and flags a truck as stale after a stated number of missed 30-second reports. | Does all of the above and also handles device clock errors, separates engine events from positions, and says how dispatch is told a position is stale. |

**Capacity and failure behaviour of the ingest** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: The ingest will be load-tested at 3 times the current fleet volume for 2 hours without message loss. What would you change or measure in the consumer so that test passes, and what do you do if the downstream store is slow?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the consumer will simply be scaled up; names no measure. | Names consumer lag as a measure but has no rule for a slow downstream store. | States the target rate (about 115 messages per second at 3x), names consumer lag and error counts as measures, and applies back-pressure or batching without dropping messages. | Does all of the above and also sets an alert threshold on lag, shows how a replay after failure is tested, and gives the evidence QA needs to confirm zero loss. |

Red flags: Treats the feed as lossless and cannot explain offsets or duplicates.; Drops messages under load instead of applying back-pressure.; Has the app or dispatch console read directly from the feed.

### Mobile engineer

**Offline-first capture queue and conflict-safe sync** [MUST] · clause 2.2 · tests React Native (Android and iOS)

Question: A driver captures proof of delivery on the desert route with no signal, and dispatch reassigns that job before signal returns. How does the React Native app queue captures and sync them so there are no duplicates or lost records, and what does the driver see?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Sends captures only when online and drops or overwrites them on failure. | Queues captures on the device and retries, but has no record identifier and no rule for a reassigned job. | Gives each capture a client-generated identifier, retries safely, keeps photos and signatures until the server confirms, and states what the driver sees when the job was reassigned. | Does all of the above and also handles an app kill mid-sync, limits storage growth, and describes a test that repeats retries during a reassignment. |

**Driver app jobs, proof of delivery and exceptions** [MUST] · clause 2.1 · tests React Native (Android and iOS)

Question: Android is about 90 percent of the fleet and iOS is also supported. How do you build the proof of delivery flow (photo, signature, barcode scan) and exception reporting in React Native, and where do you accept platform-specific code?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds for one platform only or does not separate the capture steps. | Builds the three capture types but does not say how scanning, camera permissions or exceptions differ by platform. | Builds photo, signature and barcode capture and an exception path, tests on Android first, and names where platform-specific code or permission handling is needed. | Does all of the above and also handles a low-end handset, a denied camera permission and a scan that fails, with the driver able to finish the job. |

**Store publication under the client's developer accounts** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: Orbitline publishes DriverLink to Google Play and the Apple App Store under Cobaltway's developer accounts. What do you prepare, what do you need from the client, and how do you stage the release to the fleet?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to publish under an Orbitline account or has no checklist for either store. | Lists store listing and build upload but not review requirements, client account access or staging. | Uses the client's accounts, lists what each store requires (listing, privacy information, review time), and stages the release from the internal test track. | Does all of the above and also schedules review time before M4, plans a rollback or halted rollout, and describes what is checked after release. |

**English and Arabic with full RTL layout** [nice] · clause 2.3 · tests React Native (Android and iOS)

Question: The app ships in English and Arabic with full right-to-left layout. What breaks in a React Native screen when you switch to Arabic, and how do you check it before the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the translation strings are enough. | Mentions mirroring the layout but not icons, mixed-direction text or number formats. | Names mirrored layout, directional icons, and mixed Arabic and English text such as barcodes or addresses, and checks every screen in both languages. | Does all of the above and also tests the signature and scan screens in RTL, and has an Arabic reader review the text before the pilot. |

Red flags: Treats offline as an edge case and sends captures only when online.; Selects a navigation provider or local storage library as final before the client decision.; Plans to publish under an Orbitline account rather than the client's.

### QA engineer

**Automated UI tests on real devices** [MUST] · clause 6.1 · tests React Native (Android and iOS)

Question: The SOW requires automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus iOS. How do you choose the devices, decide what to automate in the React Native app, and keep the tests stable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans emulators only or manual testing only. | Uses real devices but does not say how the three handset models are identified or which flows are automated. | Gets handset model data from the client's fleet, covers all three models with at least 6 Android devices, automates proof of delivery, exceptions and Arabic RTL flows, and states how flaky tests are handled. | Does all of the above and also runs tests for each build from the pipeline, includes iOS devices, and reports results by device model. |

**Field pilot ride-alongs including no-signal route** [MUST] · clause 6.2

Question: You ride along with pilot drivers on at least 3 routes, including one desert route with no signal. What do you test on each, what do you record, and how do pilot defects get fixed before M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Observes the drivers and takes informal notes. | Has a list of flows to check but no plan for the no-signal route or for recording defects. | Plans the offline capture and later sync on the no-signal route, records each defect with device, route and steps, and agrees a fix and retest path. | Does all of the above and also compares queued captures to server records after signal returns, ranks defects by driver impact and confirms fixes with the same drivers. |

**Telematics ingest load test at 3x** [nice] · clause 6.3 · tests Trakvia Kafka feed

Question: Orbitline must load-test the Trakvia ingest at 3 times the current fleet volume for 2 hours without message loss. The tool and test environment are not yet chosen. How do you plan the test and prove no message was lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs a short test and checks that the system stays up. | States the 2-hour duration but not the rate or a way to count messages. | Calculates the rate (about 115 messages per second), counts messages sent and stored, and states a pass rule of zero missing. | Does all of the above and also states what the test environment needs, includes a consumer restart during the run, and reports consumer lag over time. |

**Defect reporting and release readiness** [nice] · clause 6.1

Question: Before M2 and before M3, how do you tell the project whether the app is ready to move on?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it is ready when testing is finished. | Reports a count of open defects without severity or device coverage. | Reports pass rate by device model, open defects by severity, and which flows are not yet covered. | Does all of the above and also recommends go or no-go with named risks and the defects that would change it. |

Red flags: Relies on emulators for the fleet handset coverage.; Has no plan to test the no-signal route.; Declares the load test passed without a count of messages sent and stored.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Read the SOW, staffing plan and milestones M1 to M4, and meet the Cobaltway sponsor. | A one-page summary of scope, exclusions and milestones is shared with the sponsor and confirmed. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Raise the budget overrun as a change request or scope-trim decision and log the four open questions with owners. | A written change request and a decision log with an owner and due date for each open question. | W13 |
| End of week 2 | Fri 19 Feb 2027 | Get the architecture and release plan to approval and confirm the reporting rhythm with the client. | M1 sign-off recorded, and a status report template agreed by the client. | P1 |
| Day 30 | Tue 09 Mar 2027 | Run the Build phase on tracked milestone criteria with a risk list. | Weekly status reports show progress against M2 exit criteria and a risk register with owners. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Review the SOW stack and clauses, and meet the client technical contacts for Trakvia and the Azure subscription. | A list of technical dependencies with a named client contact for each. | W14 |
| End of week 1 | Fri 12 Feb 2027 | Draft the architecture covering app, backend, Trakvia feed and store release, with open decisions listed. | A draft architecture document circulated for review with the open decisions and proposed deciders. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Complete the architecture and release plan and test the riskiest assumptions. | M1 documents approved, with results of early tests on offline sync and feed consumption recorded. | P1 |
| Day 30 | Tue 09 Mar 2027 | Interface contracts between app, backend and ingest are agreed and reviews are running. | Written contracts for the app-to-backend and feed-to-backend interfaces and review records for merged changes. | W14 |

### DevOps engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Get access to the repositories and request client Azure subscription access and CI/CD service decision. | Access requests logged with the client and repository access confirmed. | W11 |
| End of week 1 | Fri 12 Feb 2027 | Document the pipeline design for build, sign, distribute and backend deployment, independent of the CI/CD service. | A pipeline design document reviewed by the tech lead, listing client inputs still needed. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Have a first backend deployment path to AKS working in a non-production environment. | A service deploys from merge to AKS and a rollback is demonstrated. | W11 |
| Day 30 | Tue 09 Mar 2027 | Mobile builds are signed and distributed to the internal test tracks from the pipeline. | A tester installs a signed Android and iOS build from the internal track and can trace it to a commit. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get repository, environment and Azure access, and read clauses 2.4, 2.6 and 5.2. | A working local environment and access confirmed for the repository and non-production environment. | W4 |
| End of week 1 | Fri 26 Feb 2027 | Build the first NestJS module for jobs with the PostgreSQL 15 schema. | Merged code with a migration, and a request and response example reviewed by the tech lead. | W4 |
| End of week 2 | Fri 05 Mar 2027 | Proof of delivery endpoint accepts repeated submissions safely and the first REST and WebSocket documentation is published. | A test showing a repeated submission returns the original result, and documentation pages for the endpoints built so far. | W5 |
| Day 30 | Tue 23 Mar 2027 | A read replica and the first version of the data dictionary are available for the client data team. | A read-only role connects to the replica and the data dictionary is delivered to the client data team. | W7 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get access details for the Trakvia Kafka feed and read clause 2.5. | Feed connection details and a sample message format received from the client. | W6 |
| End of week 1 | Fri 26 Feb 2027 | A consumer reads messages from the feed in a test environment. | A recorded run showing messages consumed, with the rate compared to the expected 38 per second. | W6 |
| End of week 2 | Fri 05 Mar 2027 | Consumer restarts do not lose or double-count messages. | A test report that restarts the consumer and shows matching counts before and after. | W6 |
| Day 30 | Tue 23 Mar 2027 | Live truck positions are available to the backend with a stale-position rule. | A demo showing the latest position per truck, late messages handled, and a silent truck flagged. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Get repository access and a working React Native build on one Android device and one iOS device. | The app launches on both devices from a local build. | W1 |
| End of week 1 | Fri 26 Feb 2027 | The job list and job detail screens work against a stub backend. | A demo of assigned jobs displayed, with the code merged after review. | W1 |
| End of week 2 | Fri 05 Mar 2027 | The offline capture queue stores a proof of delivery with no signal and sends it on reconnect, using the storage option the client has approved. | A recorded test in airplane mode showing the capture queued and sent once, with a client-generated identifier. | W2 |
| Day 30 | Tue 23 Mar 2027 | Arabic with full RTL layout works on the screens built so far and the release steps for both stores are documented. | Screenshots of the screens in Arabic and English, and a store checklist reviewed with the client. | W3 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Request the fleet's handset model list and read clauses 6.1 to 6.3. | A request to the client for handset data is logged, with the test scope summarised. | W8 |
| End of week 1 | Fri 26 Feb 2027 | Choose the Android and iOS test devices and write the test plan for the flows in the app. | A device list covering the three most common handset models, and a test plan reviewed by the tech lead. | W8 |
| End of week 2 | Fri 05 Mar 2027 | The first automated UI test runs on a real device from the pipeline. | A test report from a real Android device for a build on the internal test track. | P2 |
| Day 30 | Tue 23 Mar 2027 | The pilot ride-along plan and the load-test plan are drafted with the open tool and environment questions listed. | A written ride-along plan for 3 routes including the no-signal route, and a load-test plan stating the target rate and the pass rule of zero lost messages. | W10 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
