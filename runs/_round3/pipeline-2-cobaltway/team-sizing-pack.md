# Team-sizing pack: Cobaltway DriverLink

SOW `sow-cobaltway-tracking` · project start Mon 08 Feb 2027 · generated 2026-12-17 12:42 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **113.5 person-weeks** against the SOW estimate of 95 (+19.5%).
- **Budget flag:** Plan is 19.5% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10.25 FTE** in P2.
- Roles to fill: 8. Not staffed on purpose: 6 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-12) | P4 (13-14) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 14 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 4.1 |
| DevOps engineer | mid | 1 | 1 | · | 1 | 12 | Mon 08 Feb 2027 | Mon 18 Jan 2027 | 7.1 |
| Backend engineer | mid | · | 1.25 | 1 | · | 12 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.4, 2.6 |
| Data engineer | senior | · | 0.25 | · | · | 2 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 5.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | 15 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.5 |
| Mobile engineer | senior | · | 2.75 | 2.5 | 0.25 | 27.5 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 2.1, 2.2, 2.3, 7.1 |
| QA engineer | mid | · | 1.5 | 1.5 | 1 | 17 | Mon 22 Feb 2027 | Mon 01 Feb 2027 | 6.1, 6.2, 6.3 |
| **Team FTE** | | **3** | **10.25** | **8.5** | **4.25** | **113.5** | | | |

Phases: P1 Inception (Mon 08 Feb 2027 to Fri 19 Feb 2027); P2 Build (Mon 22 Feb 2027 to Fri 16 Apr 2027); P3 Field pilot (Mon 19 Apr 2027 to Fri 30 Apr 2027); P4 Rollout (Mon 03 May 2027 to Fri 14 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Customer-facing shipment tracking website | Frontend engineer | later phase | 8.1 |
| Route optimisation | Backend engineer | third party owned | 8.2 |
| Reporting and BI dashboards | BI analyst | client owned | 5.2 |
| Procuring and installing devices and phone mounts | - | client owned | 5.3 |
| Hosting operations after launch | DevOps engineer | client owned | 7.2 |
| Post-M4 maintenance | Backend engineer | later phase | 7.2 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should be used for build, sign, distribute and backend deployment pipelines on Azure? (blocks: DevOps engineer)
- **Load-test tool:** Which tool should be used for the telematics ingest load test at 3 times fleet volume? (blocks: QA engineer)
- **On-device offline storage:** Which local database or storage should the app use to queue captures offline? (blocks: Mobile engineer)
- **Navigation provider:** Which maps or navigation provider should the driver app use for turn-by-turn navigation? (blocks: Mobile engineer)

## Workstreams found in the SOW

- **W1 Driver app: jobs, navigation, proof of delivery, exceptions (Android and iOS)** (Mobile engineer, M, P2, P3) · clause 2.1 · stack: React Native  
  > Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.
- **W2 Offline-first operation and duplicate-free sync with conflict handling** (Mobile engineer, L, P2, P3) · clause 2.2 · stack: React Native  
  > The app must work fully offline, queue all captures locally, and sync without duplicates or lost records
- **W3 English and Arabic localisation with full right-to-left layout** (Mobile engineer, S, P2) · clause 2.3 · stack: React Native  
  > The app ships in English and Arabic, with full right-to-left layout for Arabic.
- **W4 Backend services behind the driver app (jobs, proof of delivery, sync)** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Node.js 20 with NestJS, PostgreSQL 15, Redis  
  > Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure
- **W5 Dispatch REST and WebSocket endpoints with documentation** (Backend engineer, S, P2) · clause 2.6 · stack: Node.js 20 with NestJS, REST and WebSocket endpoints  
  > Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.
- **W6 Trakvia telematics ingest from Kafka, normalisation and live positions** (Integration engineer, L, P2, P3) · clause 2.5 · stack: Trakvia Kafka feed  
  > Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds)
- **W7 Telematics ingest load test at 3 times fleet volume for 2 hours** (QA engineer, S, P3) · clause 6.3 · stack: Trakvia Kafka feed  
  > Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.
- **W8 Automated UI tests on real Android and iOS devices** (QA engineer, M, P2, P3, P4) · clause 6.1 · stack: React Native  
  > Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models
- **W9 Field pilot ride-alongs and pilot defect fixing** (QA engineer, S, P3) · clause 6.2  
  > Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal
- **W10 Azure infrastructure, CI/CD and backend deployment pipelines** (DevOps engineer, M, P1, P2, P4) · clause 7.1 · stack: Azure (AKS, Azure Database for PostgreSQL)  
  > sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.
- **W11 App store publishing under the Client's developer accounts** (Mobile engineer, S, P4) · clause 7.1 · stack: Google Play and Apple App Store  
  > Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts
- **W12 Read replicas and data dictionary for the Client's data team** (Data engineer, S, P2) · clause 5.2 · stack: PostgreSQL 15, Azure (AKS, Azure Database for PostgreSQL)  
  > Orbitline provides read replicas and a data dictionary only.
- **W13 Project management for the engagement** (Delivery manager, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.
- **W14 Technical leadership from Inception through Rollout** (Tech lead, M, P1, P2, P3, P4) · clause 4.1  
  > Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance handling before kickoff** [MUST] · clause 4.1

Question: The DriverLink plan is 113.5 person-weeks against a 95 person-week SOW estimate (19.5% over). Walk us through what you would do before kickoff and who you would take it to.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overrun silently or asking the team to work faster, and names no decision-maker or document. | Says the overrun must be raised with the client but gives no options or numbers. | Quantifies the 18.5 person-week gap, offers two options (trim scope or raise a change request), names who approves each, and says this happens before kickoff. | Does everything in three and also identifies which workstreams or phases carry the overrun (for example the Build phase peak), and states what evidence the client needs to decide. |

**Milestone tracking M1 to M4** [MUST] · clause 4.1

Question: Describe how you would track DriverLink against M1 (architecture and release plan approved), M2 (feature-complete on internal test tracks), M3 (Al Ain pilot with 40 drivers signed off) and M4 (store release and fleet rollout). What do you report and how often?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes generic status meetings and does not mention any of the four milestones. | Names the milestones but reports only task percent complete, with no exit criteria per milestone. | Names an exit criterion for each of M1 to M4, a reporting cadence, and what triggers escalation when a milestone is at risk. | Does everything in three and also links each milestone to its predecessor dependencies (for example M3 needs M2 builds and a pilot depot ready) and states the earliest warning sign for each. |

**Pilot sign-off and field readiness** [MUST] · clause 6.2

Question: The pilot with 40 drivers in the Al Ain depot needs sign-off, and ride-alongs must cover at least 3 routes including one desert route with no signal. How do you plan and evidence this so sign-off is not disputed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats sign-off as a verbal agreement at the end and does not mention ride-alongs. | Mentions ride-alongs and sign-off but does not say who signs, what they sign, or what the evidence is. | Names the signer, lists the 3 routes including the no-signal desert route as scheduled items, and states that sign-off is against recorded defect and ride-along results. | Does everything in three and also defines the severity of open defects that would block sign-off, and schedules a defect-fix window before the M3 date. |

**Client-account and decision dependencies** [nice] · clause 7.1

Question: Store publishing happens under the Client's developer accounts and hosting is in the Client's Azure subscription. Which client-side access and decisions do you chase in Inception, and how do you track the still-open choices on CI/CD service, load-test tool, on-device storage and navigation provider?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not identify any client-side dependency, or leaves the open choices untracked. | Names the developer accounts or the subscription but not both, and has no owner or due date for the open choices. | Names both the developer accounts and the Azure subscription access, and keeps a log of the four open choices with an owner and a needed-by milestone each. | Does everything in three and also states which open choice blocks which role's work and sequences the chasing by that impact. |

Red flags: Cannot say what the plan's budget variance is or what to do about it.; Describes only task lists and never exit criteria or evidence for milestones.; Proposes to start the pilot before ride-alongs on the desert no-signal route are planned.; Treats client-held accounts and subscription access as something to sort out during Rollout.

### Tech lead

**Offline-first architecture across app and backend** [MUST] · clause 2.2

Question: The app must work fully offline, queue all captures locally and sync without duplicates or lost records. Describe the end-to-end design across the React Native app and the NestJS services, including what happens when the same proof of delivery is sent twice.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a plain request and response flow with no local queue or retry handling. | Describes a local queue and retries but has no mechanism to prevent duplicates or loss. | Describes a client-generated identifier per capture, server-side duplicate rejection, acknowledgement before the app deletes the local record, and a rule for conflicting edits. | Does everything in three and also describes how the team will prove it (for example a test that cuts connectivity mid-sync) and what the app shows the driver while records are pending. |

**Telematics ingest design for the Trakvia Kafka feed** [MUST] · clause 2.5

Question: About 1,150 devices report every 30 seconds through Trakvia's Kafka feed, and the load test is 3 times that volume for 2 hours with no message loss. Sketch the ingest and say where you would look for loss.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no volume estimate and has no loss-detection approach. | Estimates volume roughly but only says to monitor the service, with no specific loss checkpoint. | Calculates about 38 messages per second now and about 115 per second at 3 times, and names checkpoints for loss (consumer offsets and lag, count of messages in versus stored). | Does everything in three and also states what a pass looks like for the 2-hour test (zero gap between offsets read and records stored) and what the ingest does when a message is malformed. |

**Release plan and environment ownership** [MUST] · clause 7.1

Question: M1 requires an approved architecture and release plan. What must that plan say about building, signing and distributing to internal test tracks, deploying the backend to AKS in the Client's subscription, and publishing to Google Play and the Apple App Store under the Client's accounts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a plan that covers only code delivery and omits signing or store accounts. | Covers builds and store publishing but not who holds access in the Client's accounts and subscription. | Covers build, sign, internal distribution, backend deployment and both stores, and says who holds the credentials and who approves a release. | Does everything in three and also says how a bad release is rolled back on the backend and how a bad app build is withdrawn or superseded. |

**Engineering standards across mobile and backend** [nice] · clause 4.1

Question: What do you require in every pull request on DriverLink, and what do you do when two engineers disagree on an approach for the dispatch API contract?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says reviews are done by whoever is free and makes decisions by seniority. | Lists review rules but does not say how disagreements are resolved or recorded. | States concrete merge requirements (tests, review by a named owner, contract documented) and records design decisions with the reason in writing. | Does everything in three and also describes how the standards are checked automatically in the pipeline and reviewed with the team after the first month. |

Red flags: Proposes a sync design with no duplicate prevention or no acknowledgement step.; Cannot estimate message rate from device count and reporting interval.; Leaves signing keys and store credentials ownership undefined.; Decides architecture alone with no written record.

### DevOps engineer

**AKS deployment pipeline in the Client's subscription** [MUST] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: Design the backend deployment pipeline to AKS in Cobaltway's Azure subscription. How do you promote a build, and how do you roll back one that breaks proof-of-delivery sync?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes manual deployment from a developer machine with no rollback. | Describes an automated deployment but has no promotion stages or rollback method. | Describes stages from build to test to pilot environments, deploys a tagged immutable version to AKS, and rolls back by redeploying the previous version with a stated check afterwards. | Does everything in three and also covers database migration ordering with Azure Database for PostgreSQL so a rollback does not break the schema. |

**Build, sign and distribute mobile builds** [MUST] · clause 7.1

Question: The pipeline must build, sign and distribute Android and iOS builds to internal test tracks. Where do signing keys live, who can use them, and how does a tester get a build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Stores signing keys in the repository or on a personal laptop. | Keeps keys out of the repository but does not say who can use them or how builds reach testers. | Keeps keys in a managed secret store with named access, signs only in the pipeline, and publishes each build to the internal track with a version number testers can see. | Does everything in three and also explains key loss recovery and how the keys are handed to the Client's accounts for the store release. |

**Azure Database for PostgreSQL provisioning and access** [nice] · clause 2.4 · tests Azure (AKS, Azure Database for PostgreSQL)

Question: How would you provision Azure Database for PostgreSQL for DriverLink, and how would the AKS services connect to it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives the database a public address open to all with a shared admin login. | Restricts network access but uses one shared credential for all services and people. | Uses private network access, a separate credential per service, backups switched on, and states who can reach the database. | Does everything in three and also states the restore test you would run and how a read replica is added without changing app credentials. |

**Secrets and access in the Client's subscription** [nice] · clause 7.1

Question: You are working inside the Client's subscription. What access do you ask for in Inception, and how do you show the Client what you changed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Asks for full owner access and keeps no change record. | Asks for limited access but has no way to show the Client what changed. | Asks for the minimum roles needed, defines infrastructure in versioned files, and gives the Client a list of what was created. | Does everything in three and also describes how access is removed or reduced at handover. |

Red flags: Keeps signing keys or secrets in source control.; No rollback plan for a bad backend release.; Asks for full ownership of the Client's subscription without a reason.; Assumes the pipeline tooling choice is settled when it is an open question.

### Backend engineer

**Duplicate-free proof-of-delivery sync in NestJS** [MUST] · clause 2.4 · tests Node.js 20 with NestJS

Question: A driver's app resends the same proof of delivery three times after a dropped connection. Show how a NestJS service on Node.js 20 handles it so nothing is lost or duplicated.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Inserts every request as a new record. | Checks for an existing record with a lookup but has a race when two requests arrive together. | Uses a client-supplied identifier with a database uniqueness rule, returns the original result on repeats, and returns a clear acknowledgement. | Does everything in three and also handles a partial upload (record sent, photo not yet) and states how the app learns the final state. |

**PostgreSQL 15 schema for jobs and proof of delivery** [MUST] · clause 2.4 · tests PostgreSQL 15

Question: Design the PostgreSQL 15 tables for assigned jobs, proof of delivery (photo, signature, barcode scan) and exceptions. Which constraints and indexes do you add and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Puts all data in one table with no constraints. | Separates tables but adds no uniqueness or foreign key rules and no indexes beyond the primary key. | Defines relationships, a uniqueness rule that supports duplicate rejection, and indexes tied to named queries such as a driver's open jobs. | Does everything in three and also describes how a schema change is rolled out without downtime and how photos are referenced rather than stored in rows. |

**Redis use for DriverLink** [nice] · clause 2.4 · tests Redis

Question: Where in the DriverLink backend would you use Redis, and what happens to the system if Redis is empty after a restart?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses Redis as the only copy of important records. | Names a use (such as caching) but has no answer on what happens after a restart. | Names a specific use, keeps PostgreSQL as the source of truth, and shows the service still works correctly with an empty Redis. | Does everything in three and also gives expiry rules and describes how stale cached data is avoided for live truck positions. |

**Documented dispatch REST and WebSocket endpoints** [MUST] · clause 2.6 · tests REST and WebSocket endpoints

Question: Orbitline delivers documented REST and WebSocket endpoints for the dispatch console, and the in-house team makes all console changes. What must the documentation contain so they can build against it without asking you?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the code is the documentation. | Provides a list of endpoints with no request or response examples or error cases. | Documents each REST endpoint and WebSocket message with fields, example payloads, error responses and authentication, and versions the contract. | Does everything in three and also describes how the documentation is checked against the running service and how reconnect and missed messages work on the WebSocket. |

Red flags: Relies on the app to avoid duplicates rather than enforcing it on the server.; Treats Redis as a durable store.; Cannot explain a database constraint in terms of a specific failure it prevents.; Plans to document the endpoints after the console team starts using them.

### Data engineer

**Read replicas on Azure Database for PostgreSQL** [MUST] · clause 5.2 · tests PostgreSQL 15, Azure (AKS, Azure Database for PostgreSQL)

Question: Orbitline provides read replicas for the Client's data team on Azure Database for PostgreSQL 15. How do you set one up, and how do you make sure their queries cannot slow down driver sync?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives the data team access to the primary database. | Creates a replica but does not address replica lag or limiting heavy queries. | Creates a read-only replica with its own credentials, states expected replication lag, and limits query load so the primary is unaffected. | Does everything in three and also states how you monitor lag and what you tell the data team when lag exceeds an agreed level. |

**Data dictionary for the Client's data team** [MUST] · clause 5.2

Question: What goes into the DriverLink data dictionary for jobs, proof of delivery and exceptions, and how do you keep it correct when the schema changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists table names only. | Lists tables and columns with types but not meanings or allowed values. | For each table and column gives meaning, type, allowed values, and relationships, and updates it as part of each schema change. | Does everything in three and also marks fields that are sensitive and notes how offline and late-synced records affect timestamps. |

**Data access controls and sensitive data** [nice] · clause 5.2 · tests PostgreSQL 15

Question: Driver names, signatures and delivery photos are in the DriverLink PostgreSQL database. What do you restrict or mask on the replica and how do you record that decision?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Exposes all columns because the data team is internal. | Restricts some columns without a written reason or a review with the Client. | Names the sensitive columns, restricts or masks them for the replica role, and records the decision with the Client's approval. | Does everything in three and also describes how access is audited and removed when a person leaves the data team. |

Red flags: Gives the data team write access or access to the primary.; Delivers a data dictionary that is names only.; Does not know that offline sync means timestamps can arrive late.

### Integration engineer

**Consuming the Trakvia Kafka feed without loss or duplicates** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Orbitline consumes Trakvia's position and engine-event stream. How do you configure the consumer so a restart or crash does not lose or double-count messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Has no plan for offsets or restarts. | Knows offsets exist but commits them before processing finishes, or does not handle repeats. | Commits offsets only after the message is stored, tolerates redelivery with a duplicate check, and monitors consumer lag. | Does everything in three and also covers rebalancing during deployment and a replay procedure for a window of missed data. |

**Normalising position and engine events** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Trakvia sends position and engine events from about 1,150 devices. What does your normalised record look like and what do you do with a message that is malformed, out of order or has an impossible position?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes messages through unchanged. | Defines a common record but drops bad messages silently. | Defines a common record with device identity and event time, keeps bad messages in a visible rejected store with a reason, and handles out-of-order arrival by event time. | Does everything in three and also versions the record format and reports rejection rates so Trakvia can be asked to fix them. |

**Live truck positions for the dispatch API** [MUST] · clause 2.5 · tests Trakvia Kafka feed

Question: Devices report every 30 seconds and the normalised data is exposed as live truck positions to the dispatch API. How do you decide that a truck's position is stale, and what does dispatch see when it is?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Always shows the last position with no sign of age. | Shows a timestamp but sets no threshold for stale. | States a stale threshold based on the 30-second interval (for example several missed reports), shows the position age, and marks the truck as stale in the output. | Does everything in three and also distinguishes a device that stopped reporting from a delay in the pipeline, using consumer lag. |

**Behaviour at 3 times fleet volume** [nice] · clause 2.5 · tests Trakvia Kafka feed

Question: The ingest will be load-tested at 3 times fleet volume for 2 hours. What do you change or measure beforehand so it passes with no message loss?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to see what happens during the test. | Expects higher volume but names no measure or limit. | Calculates about 115 messages per second, states the lag and processing time you expect to stay within, and checks storage write capacity. | Does everything in three and also describes how you scale the consumers and what you do if the Kafka feed rate itself spikes. |

Red flags: Commits offsets before data is stored.; Silently drops messages that do not fit the expected format.; Has no concept of position age for stale data.; Cannot work out message rate from device count and interval.

### Mobile engineer

**Offline queue and duplicate-free sync** [MUST] · clause 2.2 · tests React Native

Question: In the React Native driver app, a driver captures 12 proofs of delivery in a no-signal desert area, then the app regains signal part way through uploading. Explain how the queue behaves so nothing is lost or sent twice.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Sends captures directly and shows an error when offline. | Queues captures locally and retries but cannot say how repeats or half-finished uploads are handled. | Assigns an identifier at capture time, keeps each record until the server acknowledges it, resumes from where it stopped, and keeps order and survives an app restart. | Does everything in three and also describes retry spacing, what the driver sees for pending and failed items, and how the queue is tested by cutting connectivity mid-upload. |

**Conflict handling in sync** [nice] · clause 2.2 · tests React Native

Question: A dispatcher reassigns a job while the driver, offline, completes it. What does the app do when it syncs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Overwrites whichever record arrives last without telling anyone. | Detects the conflict but has no rule for which record wins or what the driver sees. | States a rule (for example the completed capture is kept and the reassignment flagged), keeps both records, and informs the driver and dispatch. | Does everything in three and also says which cases need a person to decide and how the app records the audit trail. |

**Proof-of-delivery capture and exceptions** [MUST] · clause 2.1 · tests React Native

Question: Drivers capture proof of delivery with a photo, a signature and a barcode scan, and report exceptions. How do you build the capture flow so a driver on a low-end Android handset can finish it quickly, and what is stored when the driver abandons it half way?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes screens only and does not mention storage or handset limits. | Describes all three capture types but ignores image size or an abandoned flow. | Handles all three capture types, compresses photos before queuing, saves a draft that can be resumed, and validates the barcode against the assigned job. | Does everything in three and also covers camera permission denial, and what happens when storage on the device is low. |

**English and Arabic with right-to-left layout** [MUST] · clause 2.3 · tests React Native

Question: The app ships in English and Arabic with full right-to-left layout for Arabic. What breaks when a screen is mirrored, and how do you verify it is correct?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Translates strings only. | Mirrors the layout but misses icons, directional arrows, or mixed text such as numbers and barcodes inside Arabic. | Mirrors layout, icons and navigation direction, handles mixed-direction text, keeps all strings out of code, and checks every screen in both languages. | Does everything in three and also tests a language switch at runtime and long Arabic strings, and names who reviews the Arabic text. |

**Publishing under the Client's developer accounts** [MUST] · clause 7.1 · tests Google Play and Apple App Store

Question: You must publish to Google Play and the Apple App Store under Cobaltway's developer accounts. What do you need from the Client before M4, and what can delay a store release?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to submit on the day of rollout using whatever account is available. | Knows accounts are needed but does not mention store review or listing requirements. | Lists the account access, app listing content, signing and privacy information needed, allows time for store review, and schedules submission ahead of M4. | Does everything in three and also describes a staged release for Android (about 90 percent of the fleet) and a plan if a store rejects the build. |

Red flags: Deletes local records before the server confirms them.; Treats Arabic as translation only and does not test mirrored layouts.; Assumes connectivity during capture or navigation.; Has no plan for store review time or account access.

### QA engineer

**Automated UI tests on real devices** [MUST] · clause 6.1 · tests React Native

Question: The SOW requires automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus iOS. How do you choose the devices, decide which flows to automate, and keep the tests stable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to test on emulators or a single device. | Uses real devices but does not tie the choice to the fleet's three most common models or iOS. | Chooses at least 6 real Android devices covering the three most common models, includes an iOS device, and automates the main driver flows (job, proof of delivery, exception) in both English and Arabic. | Does everything in three and also runs offline and reconnect scenarios on the devices and describes how flaky failures are tracked and removed. |

**Telematics ingest load test** [MUST] · clause 6.3 · tests Trakvia Kafka feed

Question: Design the load test for the Trakvia telematics ingest: 3 times the current fleet volume for 2 hours without message loss. How do you generate the load and prove nothing was lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Sends a burst for a few minutes and checks that the service stays up. | Runs for 2 hours but only checks error rates, not whether every message arrived. | Works out the volume (about 115 messages per second, roughly 828,000 messages in 2 hours), numbers each message, and compares count sent with count stored to show zero loss. | Does everything in three and also tracks consumer lag throughout, records results as evidence for sign-off, and says what a fail looks like. |

**Field pilot ride-alongs** [MUST] · clause 6.2

Question: You will ride along with pilot drivers on at least 3 routes, including one desert route with no signal. What do you prepare, observe and record on each?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to watch drivers and write notes afterwards. | Lists things to observe but has no preparation or no way to reproduce what is found. | Prepares a checklist covering offline captures and sync after signal returns, records device, route and time for each finding, and covers all 3 routes with the desert route included. | Does everything in three and also compares what the driver saw with what reached the server after the route. |

**Pilot defect triage and verification** [nice] · clause 6.2

Question: During the Al Ain pilot, a driver reports a lost proof of delivery. How do you triage it and confirm the fix before it reaches the other drivers?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Logs it and waits for the developer to respond. | Reproduces it but gives no severity or no re-test plan. | Assigns a severity, gets device and app logs, reproduces it, and re-tests the fix on the same handset model before release to the pilot drivers. | Does everything in three and also adds a regression test and checks whether other records from the same driver or period were affected. |

Red flags: Treats emulators as a substitute for the real-device requirement.; Cannot say how message loss would be detected in a load test.; Plans ride-alongs without covering the no-signal route.; Closes defects without re-testing on the affected handset model.

## Onboarding milestones

### Delivery manager (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the SOW and the staffing plan, and has a list of the four milestones with their exit criteria and the 19.5% budget variance flagged. | A one-page milestone and risk sheet shared with the tech lead that lists M1 to M4 and the budget variance. | W13 |
| End of week 1 | Fri 12 Feb 2027 | Kickoff held with the Client; budget variance taken to the Client with options; access requests for developer accounts and Azure subscription sent. | Kickoff notes with a named Client approver for the variance decision and a dated request log for account and subscription access. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Reporting cadence agreed and the open questions (CI/CD service, load-test tool, on-device storage, navigation provider) each have an owner. | A decision log with the four open questions, each with an owner and a needed-by milestone, shared with the Client. | P1 |
| Day 30 | Tue 09 Mar 2027 | Architecture and release plan approved as M1 and the Build phase is running with team members onboarded. | Signed M1 approval and a status report showing progress against M2 exit criteria. | P2 |

### Tech lead (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has read the SOW clauses on the app, sync, telematics and release, and has listed the architecture questions to resolve in Inception. | A written list of architecture questions mapped to the workstreams, reviewed with the delivery manager. | W14 |
| End of week 1 | Fri 12 Feb 2027 | Draft architecture covering offline sync, the Trakvia ingest, the dispatch endpoints and hosting in the Client's subscription. | A draft architecture document with sync flow, ingest flow and environment layout, circulated to the team for comment. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Release plan covering build, sign, internal distribution, backend deployment and store publishing; engineering standards agreed. | A release plan document submitted for M1 approval and a pull request standard written in the repository. | P1 |
| Day 30 | Tue 09 Mar 2027 | Build phase underway with the team following the standards and the first end-to-end slice (a job through to proof of delivery) running. | A demo of one job assigned, captured offline and synced to the backend, and a list of merged pull requests following the standard. | P2 |

### DevOps engineer (starts Mon 08 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 08 Feb 2027 | Has access requested to the Client's Azure subscription and has read the hosting and release clauses. | An access request log naming the roles requested and the contact at the Client. | W10 |
| End of week 1 | Fri 12 Feb 2027 | Environment layout drafted for AKS and Azure Database for PostgreSQL, with a plan for secrets and network access. | A diagram and a written list of environments, secrets handling and network rules reviewed by the tech lead. | P1 |
| End of week 2 | Fri 19 Feb 2027 | Initial environments created in the Client's subscription from versioned definitions, and a pipeline skeleton agreed for builds and backend deployment. | A repository with the environment definitions and a successful run of the pipeline skeleton that deploys a placeholder service to AKS. | P1 |
| Day 30 | Tue 09 Mar 2027 | Android and iOS builds are signed and distributed to the internal test tracks by the pipeline, and backend deployment runs with rollback tested. | A tester installs a pipeline-built version from the internal track, and a recorded rollback of a test backend release. | P2 |

### Backend engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has repository and environment access and has read the backend and dispatch endpoint clauses. | Can clone, build and run the NestJS service locally and has confirmed access in the project channel. | W4 |
| End of week 1 | Fri 26 Feb 2027 | Has proposed the PostgreSQL schema for jobs, proof of delivery and exceptions, including the uniqueness rule for duplicate rejection. | A schema proposal reviewed by the tech lead, with the uniqueness rule and indexes tied to named queries. | W4 |
| End of week 2 | Fri 05 Mar 2027 | First proof-of-delivery endpoint merged with duplicate handling and a draft of the dispatch REST and WebSocket contract. | A merged pull request with a test that sends the same record twice and gets one stored record, and a draft contract document. | W5 |
| Day 30 | Tue 23 Mar 2027 | Jobs, proof of delivery and sync services working end to end against the mobile app in a test environment. | A demo in which a queued capture from the app syncs once and appears in PostgreSQL, and the contract document published to the in-house team. | P2 |

### Data engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has read the data clause and has access to the schema design under way. | Access confirmed to the schema repository and a note of which tables the data team will need. | W12 |
| End of week 1 | Fri 26 Feb 2027 | Meets the Client's data team to agree what the read replica and data dictionary must contain. | Meeting notes listing required tables, the data team contacts and the sensitive fields to restrict. | W12 |
| End of week 2 | Fri 05 Mar 2027 | Data dictionary format agreed and first tables documented with meaning, type and allowed values. | A data dictionary draft covering jobs and proof of delivery, reviewed by the backend engineer. | W12 |
| Day 30 | Tue 23 Mar 2027 | Read replica created on Azure Database for PostgreSQL with a read-only role, and the dictionary updated with the schema. | The data team runs a query on the replica with their own credentials, and the replica lag measurement is recorded. | P2 |

### Integration engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has read the telematics clause and has requested access to the Trakvia Kafka feed and its message format. | A request log with the Trakvia contact and a copy of the feed's documented message format. | W6 |
| End of week 1 | Fri 26 Feb 2027 | Has a working consumer reading sample messages from the Trakvia Kafka feed in a test environment. | A log showing messages received with device identity and event time, and offsets recorded. | W6 |
| End of week 2 | Fri 05 Mar 2027 | Normalised record format and the rejected-message handling designed and reviewed. | A written record format with a rejected-message store design, approved by the tech lead. | W6 |
| Day 30 | Tue 23 Mar 2027 | Ingest runs continuously, stores normalised positions and engine events, and exposes live positions with a stale marker to the dispatch API. | A demo showing live positions for test devices, a count of messages in versus stored, and a stale truck flagged after the agreed threshold. | P2 |

### Mobile engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has the React Native project building on an Android and an iOS device and has read the app and offline clauses. | A screenshot or build log showing the app running on one real Android handset and one iOS device. | W1 |
| End of week 1 | Fri 26 Feb 2027 | Offline queue design drafted with the capture identifier, acknowledgement and conflict rule, and the on-device storage question raised with the tech lead. | A design note reviewed by the tech lead and an entry in the decision log for the on-device storage choice. | W2 |
| End of week 2 | Fri 05 Mar 2027 | Job list and one capture type working with the English and Arabic string set and mirrored layout set up. | A demo of the job list and one capture in both languages with right-to-left layout on a device. | W3 |
| Day 30 | Tue 23 Mar 2027 | Proof of delivery captured offline and synced once to the backend, and the developer account access for store publishing requested. | A test run with connectivity cut mid-upload that results in one stored record, and a request log for the store accounts. | P2 |

### QA engineer (starts Mon 22 Feb 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Feb 2027 | Has read the quality clauses and has the device list and test approach drafted. | A draft list of at least 6 real Android devices covering the three most common fleet handset models plus an iOS device, shared with the tech lead. | W8 |
| End of week 1 | Fri 26 Feb 2027 | Test plan written covering the driver flows, the offline and reconnect scenarios, and both languages. | A test plan document reviewed by the tech lead listing flows, devices and pass criteria. | W8 |
| End of week 2 | Fri 05 Mar 2027 | First automated UI test running on a real device against the test build, and the load-test approach drafted with the tool question raised. | A passing test run recorded on a real device and a load-test outline showing the volume calculation and a decision log entry for the tool choice. | W7 |
| Day 30 | Tue 23 Mar 2027 | Automated tests for the main driver flows running on the full device set, and the ride-along route plan drafted including the no-signal desert route. | A test report across the device set and a route plan listing at least 3 routes with the desert route included. | P2 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
