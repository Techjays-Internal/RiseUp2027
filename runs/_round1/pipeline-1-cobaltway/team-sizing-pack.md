# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:26 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **110.5 person-weeks** against the SOW estimate of 95 (+16.3%).
- **Budget flag:** Plan is 16.3% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| DevOps engineer | mid | 1 | 1 | · | · | 10 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 7.1 |
| Backend engineer | mid | · | 1.25 | 1.25 | 0.25 | 13 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 2.6, 5.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 2.75 | 2.5 | 0.25 | 27.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3, 7.1 |
| QA engineer | mid | · | 1.5 | 2.25 | 0.25 | 17 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2, 6.3 |
| **Team FTE** | | **3** | **10** | **9.5** | **2.75** | **110.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Changes to the dispatcher web console | Frontend engineer | client owned | 2.6 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Procurement and installation of devices and phone mounts | - | client owned | 5.3 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance under a separate support agreement | Backend engineer | later phase | 7.2 |
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | third party owned | 8.2 |

## Workstreams found in the SOW

- **W1 Driver app: jobs, navigation, proof of delivery and exceptions** (Mobile engineer, M, P2, P3) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first capture and sync with conflict handling** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records when signal returns
- **W3 English and Arabic localisation with right-to-left layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services for DriverLink** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Node.js 20 with NestJS, PostgreSQL 15, Redis, Azure (AKS, Azure Database for PostgreSQL)  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W5 Trakvia telematics ingest and live truck positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed
- **W6 Documented REST and WebSocket endpoints for the dispatch console** (Backend engineer, S, P2) · clause 2.6 · stack: REST and WebSocket endpoints  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W7 Telematics ingest load test at 3 times fleet volume** (QA engineer, S, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Before M3, Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W8 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.
- **W9 Field pilot ride-alongs and pilot defect fixing** (QA engineer, M, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W10 CI/CD and backend deployment pipelines on Azure** (DevOps engineer, M, P1, P2) · clause 7.1 · stack: Azure (AKS, Azure Database for PostgreSQL)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W11 Store publishing under the Client's developer accounts** (Mobile engineer, S, P4) · clause 7.1 · stack: Google Play and Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W12 Read replicas and data dictionary for the Client's data team** (Backend engineer, S, P3, P4) · clause 5.2 · stack: PostgreSQL 15  
  > Orbitline provides read replicas and a data dictionary only.
- **W13 Project management for the engagement** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W14 Technical leadership from Inception through Rollout** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance and scope trade-offs** [MUST] · clause 4.1

Question: The DriverLink staffing plan is 110.5 person-weeks against a 95 person-week SOW estimate, 16.3% over. What do you do with Cobaltway before the team starts, and what would you put in front of them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the overrun will be absorbed or recovered later, or only says to talk to the client, without naming an option or a figure. | Names a change request or a scope trim as options but does not state the size of the gap or which scope items or phases would change. | States the gap as about 15.5 person-weeks, offers both a change request and a scope trim, names at least one SOW scope item or phase affected, and says the decision is logged before work proceeds. | Does everything in three and also shows the effect of each option on milestones M1 to M4, names who at Cobaltway approves, and states what is paused if no decision arrives. |

**Milestone plan and client dependencies** [MUST] · clause 4.1

Question: DriverLink has four milestones, and M3 is a pilot with 40 drivers in the Al Ain depot. Which things that Cobaltway must provide would you track, and how do you escalate when one is late?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists only internal team tasks and names no Cobaltway-provided dependency. | Names one or two Cobaltway dependencies such as Trakvia feed access or developer accounts, but gives no owner, needed-by phase or escalation step. | Names at least three dependencies (Trakvia Kafka feed access, Azure subscription access, Google Play and Apple App Store developer accounts), gives each an owner and the phase it is needed by, and describes escalation to a named Cobaltway sponsor. | Does everything in three and also links each dependency to the milestone it would block and states the trigger, such as one missed check-in, at which escalation happens. |

**Pilot readiness for M3** [nice] · clause 6.3

Question: Before M3 the load test must run 2 hours at 3 times fleet volume with no message loss, and ride-alongs must cover at least 3 routes including a desert route with no signal. How do you plan and track these so M3 sign-off is not at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats both as QA tasks to report on at the end and has no tracking or gate. | Schedules both before M3 but gives no pass criterion or owner, or covers only one of the two. | Puts both in the plan with owners, states the pass criteria (zero message loss over 2 hours at 3 times volume; at least 3 routes including the no-signal route), and sets a go or no-go check before M3. | Does everything in three and also sequences the load test ahead of the pilot start, reserves time for fixing pilot defects, and names what is reported to Cobaltway if either is at risk. |

**Team ramp and roll-off across phases** [nice] · clause 4.1

Question: Planned team size peaks at 10 FTE in Build and falls to 2.75 FTE in Rollout, with several people starting at Build. How do you onboard the Build starters and hand over when people roll off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes no onboarding or handover, or says people will figure it out. | Mentions onboarding and handover in general terms but gives no artefact, owner or check that it is complete. | Describes a start-day checklist per role, a named buddy such as the tech lead, and a written handover note for each person who rolls off before Rollout. | Does everything in three and also ties each roll-off to the milestone the person delivered, and checks that the remaining team can cover that person's open items. |

Red flags: Treats the 16.3% budget overrun as something to sort out later.; Cannot say what each of M1 to M4 requires.; Reports status as green without naming a measure or evidence.; Agrees to extra work from Cobaltway without a logged change request.

### Tech lead

**Architecture and release plan for M1** [MUST] · clause 4.1

Question: For M1 you must get the architecture and release plan approved. Describe the main components between the driver app, the NestJS backend, the Trakvia Kafka feed and the dispatch console endpoints, and which decisions you settle in Inception.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists technologies only and does not show how data moves between the app, backend, Trakvia feed and endpoints. | Draws the app, backend and Trakvia feed but omits offline sync or the dispatch console endpoints, or names no decision to settle in Inception. | Shows data flow for all four parts, names offline sync and live truck positions as the hardest parts, and lists specific decisions to settle before M1, for example the record ID and conflict rule and how positions reach the console. | Does everything in three and also records each decision with its alternatives and owner and flags which ones Cobaltway must approve. |

**Review of offline sync design** [MUST] · clause 2.2

Question: The app must sync without duplicates or lost records when signal returns. How would you review the mobile and backend design to be sure of that before M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to test it later and names no design property to check. | Names one mechanism such as retry or a unique ID but not how the mobile and backend halves fit together. | Requires an ID created on the device for every captured record, a backend that accepts a repeat safely, and a stated conflict rule, and names a test that kills the app mid-sync. | Does everything in three and also covers partial photo uploads, clock drift on devices, and how a lost-record check is reported. |

**Ingest capacity and loss** [nice] · clause 2.5

Question: Trakvia reports from about 1,150 devices every 30 seconds. What message rate is that, and what does a later load test at 3 times that volume mean for how the ingest is designed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot estimate the message rate or says volume is not a design concern. | Estimates about 38 messages per second but does not apply the 3 times target or name where messages could be lost. | States about 38 messages per second now and about 115 at 3 times, names where messages could queue or be lost if the database slows, and says how loss is detected. | Does everything in three and also states headroom beyond 3 times, how the consumer recovers after a restart without gaps, and who owns the load test result. |

**Release path to the stores** [nice] · clause 7.1

Question: Describe the path from internal test tracks at M2 to the store release at M4 under Cobaltway's developer accounts. What must be agreed in Inception?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building the app only and does not mention internal test tracks or store accounts. | Mentions test tracks and store release but not who owns the developer accounts or who requests access. | Names the steps build, sign, internal test track, store review and release for both stores, says the publishing accounts belong to Cobaltway, and assigns who requests access in Inception. | Does everything in three and also plans for a store rejection or hotfix and keeps store review time in the Rollout plan. |

Red flags: Proposes tools or platforms outside the SOW stack without a reason tied to a SOW clause.; Does not address offline sync or duplicate records in the design.; Commits the team to work outside the SOW scope without telling the delivery manager.; Cannot name who approves the architecture and release plan at M1.

### DevOps engineer

**Mobile CI/CD to internal test tracks** [MUST] · clause 7.1

Question: Describe the pipeline that builds, signs and distributes the DriverLink app to internal test tracks on Google Play and the Apple App Store under Cobaltway's developer accounts. What triggers it and where do signing credentials live?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes only a build step, with no signing or distribution to a test track. | Covers build, sign and distribute for one platform only, or keeps signing credentials with an individual. | Covers build, sign and distribute for both Android and iOS, names the trigger, keeps signing credentials in a managed secret store rather than in the repository, and says a failed signing stops the run. | Does everything in three and also covers credential rotation, build numbering so test tracks never get a duplicate version, and how the team learns of a failed run. |

**Backend deployment pipeline on Azure** [MUST] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Design the deployment pipeline for the NestJS services onto AKS, using Azure Database for PostgreSQL, inside Cobaltway's Azure subscription. How do you run schema changes and roll back a bad release?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes copying files to a server by hand or names no rollback. | Describes an automated deploy to AKS but treats schema changes or rollback as manual and unplanned. | Describes an automated deploy to AKS with gated promotion between environments, schema changes run as a separate versioned step, and a rollback to the previous image that states what happens to a schema change. | Does everything in three and also shows a rollback rehearsal, health checks that stop a bad rollout, and limits pipeline access to the least needed in Cobaltway's subscription. |

**Environments and access before M1** [nice] · clause 7.1 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Before M1, what environments and access do you need in Cobaltway's Azure subscription, and how and from whom do you request them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot list environments or says access will be sorted out when needed. | Names environments but not the access roles needed or who at Cobaltway grants them. | Lists the environments (at least a non-production one and a production-like one), names the access roles needed, and routes the request through the delivery manager to a named Cobaltway contact. | Does everything in three and also states least-privilege scopes, a review of access at the end of Build, and what is blocked in the plan if access is late. |

Red flags: Keeps signing keys or passwords in the code repository or on a personal machine.; Has no rollback plan for a failed deployment or schema change.; Assumes admin rights across the whole Azure subscription.; Cannot say how a build gets from a pipeline run to an internal test track.

### Backend engineer

**NestJS service design for offline-submitted records** [MUST] · clause 2.4 · tests Node.js 20 with NestJS

Question: Outline the NestJS modules for jobs, proof of delivery and exceptions. Where do you put validation, and how does the service treat the same proof-of-delivery record arriving twice after a driver's app syncs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single controller with no separation of modules or validation, and no handling of a repeat submission. | Describes separate modules and validation but treats a repeated submission as a new record or leaves it to the app. | Describes modules for jobs, proof of delivery and exceptions, validates input at the boundary, and returns the stored result for a repeat submission with the same device-created ID. | Does everything in three and also covers large photo uploads and partial failure, and has tests that send the same record twice and at the same time. |

**PostgreSQL 15 schema on Azure** [MUST] · clause 2.4 · tests PostgreSQL 15, Azure (AKS, Azure Database for PostgreSQL)

Question: Design the tables for jobs, proof of delivery and exceptions on Azure Database for PostgreSQL 15. What constraint stops duplicate records, and how do you change the schema while older app versions are still in the field?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives tables with no keys or constraints and relies on application code to avoid duplicates. | Gives tables with keys but no unique constraint on the device-created ID, or changes the schema with no migration process. | Gives tables with a unique constraint on the device-created ID, indexes for the queries it names, and versioned migrations that stay compatible with older app versions. | Does everything in three and also names connection limits when many service instances connect, and keeps photo data out of the main tables with a stated reason. |

**Redis for live truck positions** [nice] · clause 2.4 · tests Redis

Question: Where would DriverLink use Redis, for example for live truck positions pushed to the dispatch console, and what happens to the system if Redis loses its data?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot name a use for Redis or treats it as the main store for records. | Names a use such as caching but does not say what expires or what happens if Redis is lost. | Names a concrete use such as the latest truck position or WebSocket fan-out, sets an expiry, and states that PostgreSQL or the ingest remains the source of truth so a Redis loss is recovered. | Does everything in three and also describes behaviour when Redis is slow and the order of events for a client that reconnects. |

**Documented REST and WebSocket endpoints** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints for the dispatch console, which Cobaltway's in-house team consumes. How do you document and version them, and what happens when a WebSocket client reconnects after missing live truck position updates?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the code is the documentation or has no versioning or reconnect behaviour. | Documents endpoints once but has no versioning rule, or does not explain what a reconnecting client receives. | Publishes a written contract with request and response examples and error codes, states a versioning rule, and explains that a reconnecting client sends its last-seen position or fetches current state over REST. | Does everything in three and also covers authentication, limits on connections and request rates, and a check that a contract change does not break the in-house team's calls. |

**Read replicas and data dictionary** [nice] · clause 5.2 · tests PostgreSQL 15

Question: Cobaltway's data team will read from replicas of the DriverLink database. What do you hand over, how do you protect personal driver data, and how do you keep the data dictionary correct as the schema changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Offers direct access to the main database or says no dictionary is needed. | Provides a replica and a dictionary once but has no read-only access control and no update process. | Provides a read-only role on a replica, a dictionary giving the meaning of each table and column, a rule that a schema change updates the dictionary in the same change, and notes replica lag. | Does everything in three and also generates part of the dictionary from the migrations, masks personal driver fields, and warns the data team before a breaking change. |

Red flags: Lets the dispatch console read the main database directly instead of using documented endpoints.; Treats Redis as the only copy of any record.; Says duplicate records can be fixed up later by hand.; Cannot explain a unique constraint or how a migration is run.

### Integration engineer

**Consuming the Trakvia Kafka feed reliably** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia's feed carries position and engine events from about 1,150 devices every 30 seconds. Describe your consumer: when do you commit offsets, what happens after a restart, and how do you handle the same event arriving twice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes reading messages in a loop with no offset handling or restart behaviour. | Commits offsets but cannot say what happens to messages processed after the last commit, or ignores duplicates. | Commits offsets only after the event is stored, explains that a restart can replay events, and makes storage safe for a repeat using a device and event timestamp key. | Does everything in three and also describes how the consumer group scales, how lag is monitored, and what happens to an event that fails parsing. |

**Ingest headroom** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: About 38 messages arrive each second from the fleet. The ingest will later be load-tested at 3 times that for 2 hours. What rate do you design for, and where do messages wait if the database slows?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no rate or says volume is small enough to ignore. | States about 38 messages per second but not the 3 times figure or where messages wait. | States about 38 and about 115 messages per second at 3 times, batches writes or buffers, and says the consumer slows rather than drops messages when the database is slow. | Does everything in three and also gives a measured or reasoned capacity limit and an alert threshold before it is reached. |

**Live truck positions with late and stale events** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: A truck's device goes quiet for five minutes and then sends a burst of old and new events. How does the live position of the truck stay correct, and when do you show it as stale?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses the order of arrival to decide the latest position. | Uses event time but names no rule for ignoring older events or no stale threshold. | Uses the event timestamp, ignores events older than the stored position, and marks a truck stale after a stated number of missed 30-second reports. | Does everything in three and also handles bad or impossible timestamps and keeps old events for history without moving the live position. |

**Proving no message loss** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: How would you show Cobaltway that no message from the Trakvia feed was lost between the feed and the DriverLink database?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says logs show it works, without counts or a comparison. | Counts messages received in total but not per device or against the stored count. | Compares messages received with messages stored per device over a time window, reports any gap, and keeps a count of rejected events with the reason. | Does everything in three and also reconciles against feed offsets or a count supplied by Trakvia, and alerts automatically on a gap. |

Red flags: Assumes the feed delivers each message exactly once with no duplicates.; Orders positions by arrival time rather than event time.; Drops unparseable messages silently.; Cannot say what happens to messages after a consumer restart.

### Mobile engineer

**Offline capture and sync** [MUST] · clause 2.2 · tests React Native

Question: A driver on a desert route with no signal captures 12 proofs of delivery (photo, signature, barcode scan) over three hours. Signal returns mid-upload and the app is killed. How does the app end with no duplicates and no lost records?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Saves nothing locally or retries the whole upload with no record of what was sent. | Queues captures locally but has no stable ID for each record or does not resume after the app is killed. | Gives each capture an ID created on the device, stores the queue durably, resumes after restart, marks a record sent only after the server confirms, and relies on the backend accepting a repeat safely. | Does everything in three and also handles photos uploaded in parts, retries with growing delay, and shows the driver how many records are waiting. |

**Conflict handling on sync** [MUST] · clause 2.2 · tests React Native

Question: While a driver is offline and completing a job, dispatch reassigns that job to another driver. What happens when the first driver's app syncs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Overwrites server data with the app's data or discards the driver's capture without telling anyone. | Names a winner (server or app) but does not keep the captured proof or tell anyone. | States a rule for who wins, keeps the captured proof, and shows the conflict to the driver and to dispatch instead of dropping it. | Does everything in three and also says how the rule is tested and handles several conflicting changes to one job. |

**Proof of delivery and exceptions on Android** [MUST] · clause 2.1 · tests React Native

Question: Android is about 90 percent of the fleet. How do you build photo, signature and barcode capture and exception reporting so they work on older and lower-memory handsets and when a permission is refused?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes screens only and does not mention handset limits or permissions. | Mentions permissions or memory but gives no concrete handling for them. | Handles a refused camera permission with a clear prompt, reduces photo size before storing, and says capture was tried on real Android handsets of different ages. | Does everything in three and also measures memory and battery on a low-end handset and keeps captured data safe if the app is killed mid-capture. |

**Arabic right-to-left layout** [nice] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout. Which parts of a proof-of-delivery screen need care, and how do you check them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says translating the text is enough. | Mentions mirroring the layout but not icons, numbers or mixed-direction text, or has no check. | Names mirrored layout, direction-specific icons and arrows, numbers and mixed Arabic and English text, and checks each screen on a device set to Arabic. | Does everything in three and also covers longer text that breaks layouts and the signature and barcode screens, and keeps a screenshot check for each release. |

**Store publishing** [nice] · clause 7.1 · tests Google Play and Apple App Store

Question: At M4 you publish through Google Play and the Apple App Store under Cobaltway's developer accounts. What must be ready, and what could block the release?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Has not released to a store or says the build only needs uploading. | Names store listings but not review rules, accounts or what blocks a release. | Names listing assets, privacy declarations, store review rules for both stores, the access needed on Cobaltway's accounts, and a staged release for the fleet. | Does everything in three and also plans for a rejection or hotfix and keeps a store review buffer in the Rollout plan. |

Red flags: Treats offline as a read-only cache and has no plan for queued captures.; Uses the device clock alone to decide which record is newer.; Treats Arabic support as translating strings only.; Has never released an app to a store.

### QA engineer

**Real-device UI automation** [MUST] · clause 6.1 · tests React Native

Question: The SOW requires automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices. How do you pick devices, and which flows do you automate first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes emulators only or does not mention the device counts. | Mentions real devices but not that the three most common fleet models must be covered, or lists no flows. | Covers at least 6 Android devices including each of the three most common fleet models and two iOS devices, and automates job acceptance, proof-of-delivery capture and exception reporting first, giving reasons. | Does everything in three and also runs Arabic right-to-left checks on the devices, tracks unstable tests separately, and reports results per device model. |

**Telematics ingest load test** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: Design the load test for telematics ingest: 3 times the current fleet volume for 2 hours without message loss. What load do you generate, what do you measure, and what counts as a pass?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no load figure or pass criterion, or treats average speed as the pass. | States 3 times volume and 2 hours but measures only response time or does not count messages. | Generates about 3,450 simulated devices reporting every 30 seconds (about 115 messages per second) for 2 hours, compares messages sent with messages stored per device, and passes only on zero loss. | Does everything in three and also restarts the consumer during the run, watches lag over time, and reports the result with evidence Cobaltway can review. |

**Offline sync test design** [nice] · clause 6.1 · tests React Native

Question: How do you test on a real device that the app sends no duplicates and loses no records when signal returns?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only with a good connection. | Turns the network off but checks only that the app does not crash, not the record counts. | Turns the network off during capture, captures a known number of records, restores signal and kills the app mid-sync, then compares the device count with the server count and shows no duplicates. | Does everything in three and also runs it with photos and with conflicting job changes, and keeps the test in the automated set. |

**Field pilot ride-alongs** [MUST] · clause 6.2

Question: You ride along with pilot drivers on at least 3 routes, including a desert route with no signal, in the Al Ain depot pilot. What do you prepare, what do you record, and how do you decide which defects must be fixed before M3 sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to watch drivers without a test plan or record, and treats all defects the same. | Plans a route list and notes defects but has no plan for the no-signal route and does not rank defects. | Prepares an offline test plan for the no-signal route, records captured items against synced items after signal returns, logs each defect with route, device and time, and ranks defects by effect on M3 sign-off. | Does everything in three and also agrees severity rules with Cobaltway beforehand, retests every fix on the route type where it failed, and reports pilot defect counts daily. |

Red flags: Plans to test only on emulators.; Defines a load test pass by average response time rather than message loss.; Plans ride-alongs only on routes with good signal.; Reports defects without device, route or steps to reproduce.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Confirms whether the 16.3% budget variance has been settled by a change request or a scope trim, and logs it as an open item if not. | Decision log entry naming the option chosen or the open item, its owner at Cobaltway, and the milestone it could affect. | P1 |
| End of week 1 | Fri 12 Feb 2027 | Sets up the status reporting rhythm and a risk and dependency log with Cobaltway. | Log shared with Cobaltway listing Trakvia feed access, Azure subscription access and developer accounts, each with an owner and a needed-by phase. | W13 |
| End of week 2 | Fri 19 Feb 2027 | Architecture and release plan are ready for M1 approval. | Approval request sent to Cobaltway with the tech lead's architecture and release plan attached and a named approver. | P1 |
| Day 30 | Tue 09 Mar 2027 | Build is running to plan with every Build starter onboarded and reporting. | First status report to Cobaltway showing effort against plan, open risks and readiness for M2. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the SOW sections on the app, backend, Trakvia feed, endpoints and testing, and listed open architecture questions. | Question list shared with the delivery manager and sent to Cobaltway. | W14 |
| End of week 1 | Fri 12 Feb 2027 | Draft architecture covers the driver app, backend services, Trakvia ingest, dispatch console endpoints and offline sync, with a list of decisions to settle. | Draft reviewed with the devops engineer and the decision list has an owner for each item. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Architecture and release plan submitted for M1 approval with review comments resolved. | Written submission to Cobaltway and a comment log showing each review comment closed. | P1 |
| Day 30 | Tue 09 Mar 2027 | Engineering standards, review rules and a definition of done are agreed with the mobile, backend, integration and QA engineers. | Written standards merged to the repository and the first pull requests reviewed against them. | P2 |

### DevOps engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Access requests raised for Cobaltway's Azure subscription and the Google Play and Apple developer accounts. | Request sent through the delivery manager to named Cobaltway contacts, listing each access role asked for. | W10 |
| End of week 1 | Fri 12 Feb 2027 | Pipeline design written for build, sign and distribute to internal test tracks, and for backend deployment to AKS. | Design document reviewed and commented on by the tech lead. | W10 |
| End of week 2 | Fri 19 Feb 2027 | A first signed build and a first backend deployment to a non-production environment run through the pipelines. | Pipeline run logs showing a signed build artifact and a successful AKS deployment, demonstrated to the tech lead. | P1 |
| Day 30 | Tue 09 Mar 2027 | The team uses the pipelines daily, signed builds reach internal test tracks on Android and iOS, and rollback has been tested. | Pipeline run history for both platforms and a written rollback rehearsal record. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Local development environment runs and the engineer has read the architecture and SOW clauses 2.4, 2.6 and 5.2. | Service starts locally and passes its health check, and a list of questions is logged with the tech lead. | P2 |
| End of week 1 | Fri 26 Feb 2027 | First NestJS service skeleton is merged with a PostgreSQL migration and a Redis connection and deployed to a non-production environment. | Merged pull request and a pipeline run showing the deployment to AKS. | W4 |
| End of week 2 | Fri 05 Mar 2027 | First documented REST endpoint for the dispatch console is written with its contract. | Contract reviewed by the tech lead and a sample call succeeding against the non-production environment. | W6 |
| Day 30 | Tue 23 Mar 2027 | Jobs, proof of delivery and exceptions data model accepts repeat submissions safely in the test environment, and the data dictionary is started. | Automated test showing a repeated submission creates one record, and dictionary entries for every table created so far. | W4 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Access to the Trakvia Kafka feed is requested and sample position and engine events are reviewed. | Access request submitted through the delivery manager and a written field list for the sample events. | W5 |
| End of week 1 | Fri 26 Feb 2027 | A consumer reads events into a non-production environment and the message rate is measured. | Rate chart or log showing events consumed compared with the expected rate of about 38 messages per second. | W5 |
| End of week 2 | Fri 05 Mar 2027 | Events are stored with duplicates and out-of-order events handled so the live truck position stays correct. | Replay test showing a repeated event creates one record and an older event does not overwrite a newer position. | W5 |
| Day 30 | Tue 23 Mar 2027 | Ingest runs continuously with per-device loss counters and a load test plan is agreed with the QA engineer. | Counter report of messages received against stored per device, and a load test plan for 3 times fleet volume reviewed by the QA engineer. | W5 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | The app builds and runs on a real Android device and an iOS device. | Demo or screen recording of the current build running on both devices. | W1 |
| End of week 1 | Fri 26 Feb 2027 | Offline capture design is written covering the local queue, device-created record IDs and the conflict rule. | Design note approved by the tech lead and the backend engineer. | W2 |
| End of week 2 | Fri 05 Mar 2027 | Job list and proof-of-delivery capture (photo, signature, barcode scan) work on a real Android device. | Demo on a real device with captured items saved in the local queue. | W1 |
| Day 30 | Tue 23 Mar 2027 | Offline capture syncs without duplicates on a real device and the first screens render in Arabic right-to-left. | Demo with the network switched off and on showing matching record counts, and screenshots of the main screens in Arabic. | W2 |
| Day 30 | Tue 23 Mar 2027 | Access to Cobaltway's Google Play and Apple developer accounts for later publishing is confirmed, with the roles needed. | Written list of the accounts, role needed and Cobaltway contact, shared with the delivery manager and devops engineer. | W11 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Device matrix agreed with Cobaltway: at least 6 Android devices covering the fleet's three most common handset models, plus two iOS devices. | Device list with model, OS version and owner, with any gap raised to the delivery manager. | W8 |
| End of week 1 | Fri 26 Feb 2027 | Test plan written for driver flows, offline sync, Arabic layout and the device matrix. | Test plan reviewed by the tech lead and the mobile engineer. | W8 |
| End of week 2 | Fri 05 Mar 2027 | First automated UI test runs on a real Android device against a test build. | Test run report from a real device, triggered from the pipeline. | W8 |
| Day 30 | Tue 23 Mar 2027 | Load test plan for telematics ingest at 3 times fleet volume for 2 hours is drafted with zero message loss as the pass criterion. | Plan reviewed by the integration engineer and the delivery manager, with the load model and counting method written down. | W7 |
| Day 30 | Tue 23 Mar 2027 | Pilot ride-along route plan is drafted for at least 3 routes including a desert route with no signal. | Route list and offline test script shared with the delivery manager for Cobaltway agreement. | W9 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
