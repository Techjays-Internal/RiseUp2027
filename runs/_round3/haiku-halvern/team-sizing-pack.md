# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:46 · model `haiku`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **194.5 person-weeks** against the SOW estimate of 147.5 (+31.9%).
- **Budget flag:** Plan is 31.9% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **12.25 FTE** in P2.
- Roles to fill: 9. Not staffed on purpose: 9 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Integration engineer | senior | 0.25 | 2 | 2.5 | · | · | 31.5 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 2.5, A.1, A.2, A.3 |
| QA engineer | mid | 0.25 | 1.75 | 1.5 | 1 | 0.5 | 26.5 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 2.7 |
| Backend engineer | mid | · | 2 | 1 | · | · | 22 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4 |
| Data engineer | senior | · | 1.5 | 1.5 | · | 1.5 | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 6.2 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Security engineer | senior | · | 1 | 1 | 1.25 | · | 16.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 7.2, 7.3 |
| **Team FTE** | | **3.5** | **12.25** | **11.5** | **5.25** | **5** | **194.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| UI/UX design services and design system (supplied by Fernhill Studio) | UX designer | out of scope | 2.6 |
| Configuration inside Epic | - | client owned | 5.3 |
| FHIR API credentials and non-production Epic environment | - | client owned | 5.2 |
| Named product owner | - | client owned | 5.1 |
| UAT testers (minimum 6) | - | client owned | 5.4 |
| Penetration test execution in Week 17 | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare | - | third party owned | 6.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should Orbitline use for the release pipelines described in clause 6.3? (blocks: DevOps engineer)
- **Monitoring tooling:** Which monitoring and logging tool should Orbitline set up for handover to Tessaro Cloud at M5? (blocks: DevOps engineer)
- **Test and load-test tooling:** Which automated test and load-test tools should be used, and is a formal load test required before go-live? (blocks: QA engineer)
- **Local development database:** Which local database should developers use for development and testing of the portal API? (blocks: Backend engineer)
- **Penetration test coordination:** Who is the independent penetration-test firm, and what remediation turnaround applies to findings found in the Week 17 test? (blocks: Security engineer)
- **HIPAA questionnaire timing:** Which phase should the HIPAA security risk assessment questionnaire be completed in, given the clause says only before go-live? (blocks: Security engineer)
- **Document service access:** Will the Client provide the REST API specification and access for the existing document service used for explanation-of-benefits PDFs, and by when? (blocks: Integration engineer)
- **Epic FHIR environment:** Which FHIR R4 version and Epic environment details will be provided, given the SOW notes payload variance between Epic environments? (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Member portal (React web app)** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18, TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W2 Provider portal (React web app, same codebase)** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > where providers submit claims (CMS-1500 data set), attach documents, and track adjudication status.
- **W3 Portal API backend (FastAPI, PostgreSQL, AWS)** (Backend engineer, M, P2, P3) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2) · clause 2.4 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages and next steps.
- **W5 Application-side OIDC sign-in with Okta** (Integration engineer, S, P1, P2) · clause 2.5 · stack: OIDC, Okta  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W6 Epic FHIR read integration layer** (Integration engineer, L, P2, P3) · clause A.1 · stack: FHIR R4, SMART Backend Services, Epic  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping to the portal data model.
- **W7 Provider claim submission to Epic with queue and retry** (Integration engineer, M, P3) · clause A.2 · stack: FHIR R4, SMART Backend Services, Epic  
  > Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss.
- **W8 Legacy claims history ETL and dress rehearsals** (Data engineer, L, P2, P3, P5) · clause 6.2 · stack: AS/400 claims system, Fixed-width export files, PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL, and runs two dress rehearsals in Build 2 before the production load in Week 19.
- **W9 Explanation-of-benefits PDF retrieval via document service** (Integration engineer, S, P2) · clause A.3 · stack: REST API (document service)  
  > Orbitline calls its REST endpoint and does not build PDF generation.
- **W10 WCAG 2.2 AA conformance testing and fixes** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA, VoiceOver  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT, and fixes failures.
- **W11 Penetration-test triage and remediation** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W12 HIPAA security risk assessment questionnaire** (Security engineer, S, P4) · clause 7.2 · stack: HIPAA security risk assessment  
  > Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control.
- **W13 Member-record view audit logging with 6-year export** (Security engineer, M, P2, P3) · clause 7.3 · stack: PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W14 Infrastructure as code, CI/CD pipelines and monitoring, handed over at M5** (DevOps engineer, M, P1, P2, P3, P4, P5) · clause 6.3 · stack: Terraform, AWS ECS Fargate, AWS RDS, AWS S3, AWS CloudFront  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W15 Delivery management, weekly status and SteerCo pack** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W16 Technical lead: architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone control and gate reporting** [MUST] · clause 4.1

Question: The SOW gates the portal on M2, member portal feature-complete in staging, and on M4, UAT exit and security sign-off, before go-live at M5. How would you track each gate every week, and what goes into the SteerCo pack when M2 is at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports progress only as task completion and names no milestone or escalation route. | Names M1 to M5 but gives no slippage trigger, or does not link a risk to the SteerCo pack. | Names M2 and M4 as gating milestones, states how slippage shows up in the weekly status, and says what the SteerCo pack shows and when a change request is raised. | Meets the bar and also shows how an M2 slip changes the P3 and P4 load on the team, and names the change control step that comes before any scope cut. |

**Client dependency management** [nice] · clause 4.1

Question: The Client owns FHIR API credentials and a non-production Epic environment needed in P1, a named product owner at least 50 percent of the time, and at least six UAT testers for P4. Which of these would you track, and what do you do when one is late?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention any Client-owned dependency. | Names one dependency without an owner or a response to late delivery. | Names the FHIR credentials, the non-production Epic environment, the product owner and the six UAT testers, each with a Client owner, a regular check and a plan change if late. | Meets the bar and also names the escalation step and the point at which each late dependency moves a milestone, and records the agreed change. |

**Budget and scope variance control** [MUST] · clause 4.1

Question: The staffing plan totals 194.5 person-weeks against an SOW budget of 147.5, a 31.9 percent variance. What do you put in front of the sponsor before kickoff, and which options do you present?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the plan fits the budget or does not mention the variance. | Notes the overrun but offers no option or no decision point before kickoff. | States that the variance must be resolved before kickoff by trimming scope or raising a change request, and names the workstreams or phases where scope could move. | Meets the bar and also costs each option in person-weeks against the 147.5 budget, recommends one, and shows its effect on M2 and M5. |

Red flags: Treats the plan as fitting the budget without addressing the 31.9 percent variance flag.; Proposes starting build before the scope or change request decision is made.; Cannot name the gating milestones M2 and M4 or the go-live milestone M5.; Assumes Orbitline operates hosting after hypercare, which the Client's managed service provider takes over.

### Tech lead

**Architecture boundaries for the portal and Epic integration** [MUST] · clause 4.2

Question: The portal API is FastAPI on PostgreSQL 16 as the system of record, and Epic data arrives as FHIR R4 resources through a SMART Backend Services layer with paging and retry. Where do you draw the boundary between Epic resources and the portal data model, and how do you record that decision?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the technologies but states no boundary. | States a boundary but does not say where Epic resource mapping lives or how failures cross it. | Places the FHIR mapping inside the integration layer, makes the portal data model the system of record, and records the decision in a written architecture note reviewed with the team. | Meets the bar and also names which decisions are reversible, the test that would reveal a boundary breach, and the sign-off needed for M1. |

**Code review standard across both portals and the API** [MUST] · clause 4.2

Question: Two React 18 TypeScript portals share one codebase, and the API and integration layer are separate Python FastAPI services. What must every code review check before merge, and what does a reviewer reject on sight?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes review as a general quality check with no defined checks. | Names some checks, such as tests, but not architecture boundaries, security or accessibility. | Lists checks for architecture boundaries, the shared codebase, data access through the API, and the accessibility and audit requirements, and names what causes a rejection. | Meets the bar and also applies the standard to the retry and queue code in the integration layer and tracks review outcomes over time. |

**Client environment risk and sequencing** [nice] · clause 4.2

Question: The SOW notes payload variance between Epic environments, and the FHIR credentials and non-production environment are due in P1. What is your plan if they arrive late or the environments disagree?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the environment dependency or the payload variance. | Names the variance or the late-arrival risk without a plan. | Keeps environment-specific mapping behind the integration layer, tracks the credentials as a P1 blocker, and states what work continues in staging while it waits. | Meets the bar and also defines a check that compares each environment's payloads against the mapping before P2 depends on them, and the trigger that changes the plan. |

Red flags: Adds Epic configuration work to the Orbitline plan, which the SOW excludes.; Changes FastAPI, PostgreSQL 16 or the AWS services without a change request.; Lets the React portals call Epic directly rather than through the API.; Proposes building PDF generation in-house, which the SOW excludes.

### DevOps engineer

**Terraform for the AWS footprint** [MUST] · clause 6.3 · tests Terraform, AWS ECS Fargate, AWS RDS, AWS S3, AWS CloudFront

Question: Orbitline sets up the infrastructure as code in Terraform for ECS Fargate, RDS, S3 and CloudFront in the Client's AWS account. How do you structure that code so staging and production come from the same definitions, and how do you detect drift?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names Terraform but describes no structure for the four AWS services. | Covers some of ECS Fargate, RDS, S3 and CloudFront, or does not separate the environments. | Defines all four services in Terraform, runs staging and production from one set of definitions with environment inputs, and names how drift is detected and corrected. | Meets the bar and also documents the state and access controls so the code can be handed to Tessaro Cloud at M5 without rework. |

**CI/CD promotion to production** [MUST] · clause 6.3 · tests Terraform, AWS ECS Fargate

Question: The CI/CD service is still open (Q1). Without naming a product, how would you design the pipeline that promotes a build from staging to the production ECS Fargate services for the M2 and M5 releases, and what gates each promotion?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building and deploying with no gates or promotion stages. | Describes staging and production deploys with no automated tests or approval before production. | Sets out promotion stages with automated tests and a named approval before production, ties the stages to M2 and M5, and shows how the pipeline definition is handed over at M5. | Meets the bar and also describes the rollback path for the ECS Fargate services and the test that proves rollback works before go-live. |

**Monitoring and hypercare handover** [nice] · clause 6.3

Question: Monitoring tooling is still open (Q2). Without naming a product, what would you monitor for the ECS Fargate services, RDS, S3 and CloudFront during hypercare, and what do you hand to Tessaro Cloud at M5?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no monitoring target and no handover. | Lists metrics without alerts, owners or a handover. | Covers service health, database health and error rates for the ECS Fargate services and RDS, names an owner for each alert, and lists the handover items for Tessaro Cloud at M5. | Meets the bar and also sets alert thresholds tied to the hypercare exit criteria and tests alert routing before go-live. |

Red flags: Makes production changes by hand in the console rather than through the code.; Names a CI/CD service or monitoring tool as decided before Q1 and Q2 are answered.; Assumes Orbitline runs hosting operations after hypercare, which Tessaro Cloud takes over.; Plans infrastructure outside the Client's AWS account.

### Integration engineer

**SMART Backend Services FHIR read path** [MUST] · clause A.1 · tests FHIR R4, SMART Backend Services, Epic

Question: Epic exposes Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit through its FHIR R4 API, and claim and member data must be read in near real time. How do you implement SMART Backend Services authentication, paging and retry, and where does the mapping to the portal data model sit?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names FHIR R4 but not authentication, paging or retry. | Covers one of SMART Backend Services authentication, paging or retry, but not all three. | Explains how the SMART Backend Services token is obtained and refreshed, how all five resource types are read page by page, how failed reads retry within bounds, and that mapping happens in the integration layer. | Meets the bar and also explains how an authentication failure is raised rather than retried silently, and how payload differences between Epic environments are caught in tests. |

**Provider claim submission queue and retry** [MUST] · clause A.2 · tests FHIR R4, SMART Backend Services, Epic

Question: Provider claim submissions are posted to Epic as FHIR Claim resources, and failures must queue and retry without data loss. Walk me through how a claim is protected when Epic is unavailable in the middle of a submission.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a direct post with no queue or retry. | Describes a queue or retry but does not say whether the claim is stored before the provider is acknowledged, or what happens on replay. | Stores each claim durably before acknowledging the provider, retries with bounded backoff, prevents duplicate posts on replay, and shows stuck items to an operator. | Meets the bar and also reconciles submitted claims against Epic ClaimResponse results and proves the recovery path in a tested drill. |

**Okta OIDC application-side sign-in** [nice] · clause 2.5 · tests OIDC, Okta

Question: Members and providers sign in through the Client's existing Okta tenant using OIDC, and the Client's identity team configures Okta. What do you configure on the application side, and what do you need from that team before testing?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names Okta or OIDC with no application-side configuration. | Describes some application settings but not the separate member and provider sign-in paths or the inputs needed from the identity team. | Lists the application-side OIDC settings, shows separate sign-in paths for members and providers, and lists the Okta inputs the identity team must supply before tests. | Meets the bar and also explains how token validation and session expiry are verified, and how a wrong redirect setting is caught before UAT. |

**Explanation-of-benefits PDF retrieval** [nice] · clause A.3 · tests REST API (document service)

Question: Explanation-of-benefits PDFs come from the Client's existing document service through its REST endpoint, and Orbitline does not build PDF generation. What must you have before you can build this, and what does a member see when a PDF fetch fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes building PDF generation in-house. | Plans to call the endpoint but names no specification or access dependency. | Names the REST specification and access as Client prerequisites, calls the existing endpoint without generating PDFs, and shows the member a clear retry or unavailable state. | Meets the bar and also sets timeout and retry bounds and checks the calls against the specification once it is received. |

Red flags: Assumes FHIR credentials or a non-production Epic environment exist before the Client provides them.; Assumes a single Epic payload shape across environments, despite the variance noted in the SOW.; Configures Epic itself, which the Client's Epic team owns.; Treats the Okta setup as the identity team's job alone, with no application-side work.

### QA engineer

**WCAG 2.2 Level AA conformance for the member portal** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. How do you split conformance checking between automated scanning and manual review for sign-in and claim viewing, and how do you record a failure against its criterion?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Refers to accessibility in general terms with no criteria. | Names WCAG 2.2 but relies on automated checks alone. | States which criteria automated scanning covers and which need manual review for sign-in and claim viewing, and records each failure against its criterion. | Meets the bar and also sets a regression check that reruns the failed criteria after each fix. |

**Screen-reader passes before UAT** [MUST] · clause 2.7 · tests NVDA, VoiceOver

Question: Before UAT, the SOW requires manual screen-reader passes with NVDA and VoiceOver, and fixes for any failures. How do you plan both passes, which flows does each cover, and how do you track findings to closure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the screen readers with no plan. | Plans one reader only, or records findings without tracking them to closure. | Plans NVDA and VoiceOver passes over sign-in and claim viewing before UAT, records each failure, and tracks each fix to closure before UAT exit. | Meets the bar and also sets the scope of the post-fix pass for each reader and reports pass rates by flow to the delivery manager. |

**Automated test gate and load-test decision** [nice] · clause 2.7

Question: Test and load-test tooling is still open (Q3), and whether a formal load test is required before go-live is unresolved. Without naming a product, what gate must a build pass before UAT, and what would make you ask for a formal load test?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes no gate and no basis for a load-test decision. | Describes a gate without pass criteria, or a load-test decision with no basis. | Defines gate criteria that include the accessibility and screen-reader results, and names the load conditions that would trigger a formal load test, to be confirmed with the Client. | Meets the bar and also proposes a load profile for the claim submission path and a readiness check that compares staging with production. |

Red flags: Treats automated scanning alone as WCAG 2.2 Level AA conformance.; Plans a screen-reader pass with only one of NVDA or VoiceOver.; Names a test or load-test product as decided before Q3 is answered.; Assumes Orbitline supplies the UAT testers, which the Client provides.

### Backend engineer

**Portal API data model on PostgreSQL 16** [MUST] · clause 2.3 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: The portal API is a Python 3.12 FastAPI service with PostgreSQL 16 as the system of record. How do you model claims and member data so that Epic-mapped reads and provider submissions persist in the same authoritative store, and which writes must share a transaction?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names FastAPI and PostgreSQL but gives no model for claims or members and no transaction boundary. | Describes tables for claims and members but does not say which writes must commit together or how Epic-mapped data is stored. | Describes claim and member tables in PostgreSQL 16 as the system of record, names the writes that must share a transaction (such as a claim row and its status history), and states how Epic-mapped records are stored with their source identifiers. | Meets the bar and also explains the indexing for member-scoped queries, how schema changes are migrated without downtime, and the test that proves a failed write leaves no partial claim. |

**Claims status rules module** [MUST] · clause 2.4 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: The Client's 61 internal adjudication codes map to member-friendly status messages and next steps through a configurable rules module. How do you store that mapping so the Client can change a message without a code release, and how do you prove all 61 codes are covered?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes status text in application code with no configuration. | Stores the mapping in configuration but does not check coverage of the 61 codes or does not say who can change it. | Stores the mapping as versioned configuration served through the FastAPI service, checks that each of the 61 codes has a message and a next step, and names who can change a message through the admin screen. | Meets the bar and also flags unknown or new codes at runtime rather than failing silently, and shows an audit record of each mapping change. |

**Portal API contract for both portals** [nice] · clause 2.3 · tests FastAPI

Question: The same FastAPI service backs the member portal in Build 1 and the provider portal in Build 2. How do you version the API and handle paging and error responses so the React 18 portals can change without breaking each other?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints with no versioning, paging or error format. | Names versioning or paging but not error responses or the impact on both portals. | Sets out an endpoint versioning rule, a paging scheme and a consistent error response shape, and states how a breaking change is caught before the provider portal in Build 2 depends on it. | Meets the bar and also publishes a contract test that both portals run in the automated pipeline, and a deprecation window for old versions. |

Red flags: Lets the React portals or the Epic integration read PostgreSQL directly rather than through the portal API.; Changes FastAPI, PostgreSQL 16 or the AWS services without a change request.; Names a local development database as decided before Q4 is answered.; Hard-codes adjudication status messages in code rather than in the configurable rules module.

### Data engineer

**AS/400 fixed-width history mapping** [MUST] · clause 6.2 · tests AS/400 claims system, Fixed-width export files

Question: Legacy claims history arrives as fixed-width export files from the AS/400 claims system and must be mapped, cleansed and loaded into PostgreSQL 16. How do you define the field positions and the cleansing rules, and how do you keep each run reproducible?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes loading the export files without describing field positions or cleansing. | Describes parsing the files but not how field positions are versioned or how cleansing rules are applied. | Defines field positions per record layout from the export specification, applies cleansing rules as versioned steps, and makes each run reproducible from the same input files. | Meets the bar and also profiles a sample of the export files for layout drift and records each rule's rejection count. |

**Two dress rehearsals and production load gate** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: The SOW requires two dress rehearsals in Build 2 and a passed migration dress rehearsal at M3, before the production load after go-live. What do you measure to call a rehearsal passed, and what do you check in PostgreSQL 16 before the production load runs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans a single load with no rehearsal. | Plans rehearsals but gives no pass criteria or no pre-load check. | Sets pass criteria for each rehearsal (row counts, reject rate, load time against the window), names checks on PostgreSQL 16 before the production load, and states that a failed rehearsal blocks M3. | Meets the bar and also shows the rollback procedure for the load and times it in the second rehearsal. |

**Reconciliation of loaded history to the export** [nice] · clause 6.2 · tests Fixed-width export files, PostgreSQL 16

Question: How do you reconcile loaded legacy claims against the AS/400 export counts and totals, and what happens when a record is rejected during cleansing?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes no reconciliation or silently drops rejected records. | Describes counts only, with no totals or no handling of rejected records. | Reconciles record counts and control totals between the export and PostgreSQL 16 for each run, and writes every rejected record to a report that a person must clear before the load is accepted. | Meets the bar and also reconciles sampled records field by field and shows the reconciliation result in the dress rehearsal sign-off. |

Red flags: Loads legacy history into production before both dress rehearsals have passed.; Drops rejected records during cleansing without a report.; Assumes the AS/400 export layout never changes between extracts.; Runs the production load in a window with no tested rollback.

### Frontend engineer

**React 18 member portal sign-in and claim viewing** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: Members sign in and view claims in the React 18 TypeScript member portal. How do you structure the components and state so the member portal and the provider portal can share one codebase?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names React and TypeScript but describes no component or state structure. | Describes components for the member portal but does not separate shared code from portal-specific code. | Separates shared components and state from member-only screens, types the claim view with TypeScript, and states how the provider portal will reuse the shared parts in Build 2. | Meets the bar and also names the boundary rule that stops portal-specific code leaking into shared code, and the review check that enforces it. |

**Typed CMS-1500 claim submission** [MUST] · clause 2.2 · tests TypeScript, CMS-1500 data set

Question: Providers submit claims on the CMS-1500 data set, attach documents and track adjudication status. How do you type the CMS-1500 fields in TypeScript so invalid claims are caught before they reach the API?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a form with no field types or validation. | Types some CMS-1500 fields but leaves validation to the API alone. | Defines a TypeScript type for each CMS-1500 field the form captures, validates against it before submission, and shows which validation errors are returned to the provider. | Meets the bar and also keeps the type definitions in step with the portal API contract and shows a test that fails when they diverge. |

**Responsive, accessible member portal components** [nice] · clause 2.1 · tests React 18

Question: The member portal must be responsive and conform to WCAG 2.2 Level AA, and the designs come from Fernhill Studio. How do you build the components so the layout and focus behaviour hold before QA testing?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions responsive layout without describing breakpoints or accessibility. | Names WCAG 2.2 or responsive layout but does not say how components are checked against either. | Builds components that adapt across screen sizes, keeps focus order and labels in the component code, and checks each component against the supplied Fernhill Studio designs. | Meets the bar and also names the component-level accessibility checks run before a build reaches the QA engineer. |

Red flags: Calls the Epic FHIR API or the document service directly from React rather than through the portal API.; Builds UI/UX design or a design system instead of implementing the supplied Fernhill Studio designs.; Plans a mobile app in this build, which the SOW excludes.; Changes the React 18 or TypeScript baseline without a change request.

### Security engineer

**Member-record view audit logging with 6-year export** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Every member-record view must be logged and the logs retained for 6 years and exportable for compliance review. How do you design the audit record in PostgreSQL 16 so the export is complete, and how do you prove the 6-year retention is met?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes logging in general terms with no record fields or retention rule. | Names the audit log but not the fields captured for each view, or not the 6-year retention. | Defines the fields captured for each member-record view in PostgreSQL 16, sets 6-year retention, and shows how a compliance export returns complete records for a given member. | Meets the bar and also prevents application users from editing or deleting audit rows and shows the test that proves the export matches the stored records. |

**Penetration-test triage and remediation before M4** [MUST] · clause 7.2

Question: An independent firm engaged by the Client runs a penetration test in P4, and Orbitline must remediate all critical and high findings before M4. How do you triage the findings and what do you do when a critical finding arrives late in P4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes Orbitline runs the penetration test itself or has no triage method. | Describes triage but not the severity rule, or does not state the rule for critical and high findings before M4. | Sorts findings by severity, assigns each critical and high finding to an owner with a fix date before M4, and states what happens to a critical found late in P4. | Meets the bar and also names the retest step that confirms each fix and the sign-off record needed for the M4 security gate. |

**HIPAA risk assessment evidence for encryption, audit logging and access control** [nice] · clause 7.2 · tests HIPAA security risk assessment

Question: The Client's HIPAA security risk assessment questionnaire covers encryption, audit logging and access control for this application. Which build evidence do you cite for each area, and how do you handle the open question on when the questionnaire is completed (Q6)?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the questionnaire with no evidence for any of its three areas. | Cites evidence for one or two areas, or does not address the timing question. | Cites specific build evidence for encryption, audit logging and access control, and records the Q6 timing question as open until the Client answers it. | Meets the bar and also maps each questionnaire answer to the controlling configuration or code so a reviewer can trace it. |

Red flags: Assumes Orbitline runs the penetration test itself rather than the independent firm engaged by the Client.; Fixes the HIPAA questionnaire timing before Q6 is answered.; Accepts open critical or high findings past M4, which the SOW does not allow.; Lets application users edit or delete member-record audit entries.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Holds the staffing plan, the open questions and the SteerCo pack template, and has confirmed the sponsor contact. | Budget flag and open questions Q1 to Q8 read and acknowledged in writing by the delivery manager. | W15 |
| End of week 1 | Fri 15 Jan 2027 | Budget variance options prepared for the sponsor before kickoff, covering scope trims and a change request. | Options paper shows each option in person-weeks against the 147.5 budget. | W15 |
| End of week 2 | Fri 22 Jan 2027 | Client dependency tracker set up with a named Client owner for each dependency. | Tracker lists FHIR credentials, the non-production Epic environment, the product owner and the UAT testers, each with an owner and check date. | P1 |
| Day 30 | Tue 09 Feb 2027 | M2 and M4 tracked in the weekly status with slippage triggers. | Two consecutive weekly status reports show M2 and M4 status and the trigger for each. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read clauses 4.2 and A.1 and the open questions list. | Tech lead confirms in writing that Q1 to Q8 are logged and understood. | W16 |
| End of week 1 | Fri 15 Jan 2027 | Architecture note drafted covering the portal API, the Epic integration boundary and the portal data model. | Note reviewed with the team and records where the FHIR mapping sits. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Code review checklist agreed for both portals and the API. | Written checklist lists the checks and the causes for rejection, reviewed by the team. | W16 |
| Day 30 | Tue 09 Feb 2027 | Code review applied to every merge in Build 1. | Review log shows each merge checked against the agreed checklist. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has access to the Client's AWS account and the infrastructure code repository. | Access confirmed and a plan run against staging shows no unexpected changes. | W14 |
| End of week 1 | Fri 15 Jan 2027 | Terraform definitions drafted for ECS Fargate, RDS, S3 and CloudFront. | Definitions for all four services reviewed and merged. | W14 |
| End of week 2 | Fri 22 Jan 2027 | Staging and production defined from the same code using environment inputs. | Plan output shows the same resource set for both environments. | P1 |
| Day 30 | Tue 09 Feb 2027 | CI/CD and monitoring tools chosen once Q1 and Q2 are answered. | Written decision record names the chosen tools and the approver. | P2 |

### Integration engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read clauses 2.5 and A.1 to A.3 and the Okta and Epic input needs. | Input list for the Client's identity team and the Epic environment is written and shared. | W5 |
| End of week 1 | Fri 15 Jan 2027 | Okta inputs agreed with the Client's identity team, including redirect settings. | Confirmed list of Okta inputs received before any sign-in test. | W5 |
| End of week 2 | Fri 22 Jan 2027 | FHIR credentials and the non-production Epic environment tracked as P1 dependencies. | Dependency status logged against each item with its Client owner. | P1 |
| Day 30 | Tue 09 Feb 2027 | SMART Backend Services read path returns all five resource types in staging. | Staging read test returns Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit results. | W6 |

### QA engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has staging access to the member portal build and has read clause 2.7. | Access confirmed and clause 2.7 summarised in the test plan. | W10 |
| End of week 1 | Fri 15 Jan 2027 | Accessibility criteria mapped for sign-in and claim viewing, split into automated and manual coverage. | Criteria list marks each item as automated, manual or both. | W10 |
| End of week 2 | Fri 22 Jan 2027 | Screen-reader test plan drafted for NVDA and VoiceOver, with the test and load-test decision logged under Q3. | Plan lists the flows and each reader's pass, and Q3 is logged with a Client owner. | P3 |
| Day 30 | Tue 09 Feb 2027 | Automated accessibility checks running on the member portal build. | Check results recorded against each WCAG 2.2 Level AA criterion. | P3 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read access to clauses 2.3 and 2.4 and to the staging environment. | Access confirmed by the tech lead and both clauses summarised. | W3 |
| End of week 1 | Fri 29 Jan 2027 | Local API service runs against a development database chosen under Q4. | Documented local setup starts the FastAPI service and passes its smoke test. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Claims and member data model drafted and reviewed with the tech lead. | Approved model note lists the writes that share a transaction. | P2 |
| Day 30 | Tue 23 Feb 2027 | Claims status rules module and member endpoints running in staging. | All 61 adjudication codes map to a message and a next step in staging. | W4 |

### Data engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read access to the AS/400 export files and the PostgreSQL 16 test instance. | Access confirmed and one sample export file stored in a restricted location. | W8 |
| End of week 1 | Fri 29 Jan 2027 | Field-position specification for each export record type agreed with the Client. | Signed-off layout note for each record type. | W8 |
| End of week 2 | Fri 05 Feb 2027 | First mapping and cleansing job runs on a sample extract into a test database. | Sample run produces a reject report and reproducible output. | P2 |
| Day 30 | Tue 23 Feb 2027 | Build 1 test history loads and passes reconciliation counts. | Reconciliation report shows no unexplained differences. | W8 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has access to the React 18 TypeScript repository and the supplied Fernhill Studio designs. | Repository cloned and the member portal designs opened. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Member portal shell runs locally with sign-in stubbed. | Local build succeeds and passes the team's type checks. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Claim list screen built against the portal API contract. | Screen renders claims from the staging API in a demo to the tech lead. | P2 |
| Day 30 | Tue 23 Feb 2027 | Provider portal claim form fields mapped to the CMS-1500 data set. | Reviewed field list covers every CMS-1500 field the form captures. | W2 |

### Security engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read clauses 7.2 and 7.3 and has access to the staging environment. | Access confirmed by the tech lead and both clauses summarised. | W13 |
| End of week 1 | Fri 29 Jan 2027 | Audit record design drafted for member-record views. | Design note lists the fields captured for each view and the retention rule. | W13 |
| End of week 2 | Fri 05 Feb 2027 | Penetration-test triage process drafted, with the independent firm still to be named under Q5. | Process note sets severity categories and the rule for critical and high findings before M4. | W11 |
| Day 30 | Tue 23 Feb 2027 | HIPAA evidence map drafted, with questionnaire timing still open under Q6. | Map links encryption, audit logging and access control to build evidence. | P4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 10.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
