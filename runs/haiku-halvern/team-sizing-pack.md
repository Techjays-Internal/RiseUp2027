# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 19:29 · model `haiku`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **154.5 person-weeks** against the SOW estimate of 147.5 (+4.7%).
- Peak: **9.25 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| Backend engineer | senior | 0.25 | 2.75 | 1.5 | · | · | 31.5 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 2.3, 2.4, 2.5 |
| DevOps engineer | mid | 1 | · | · | · | 1 | 4 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| QA engineer | mid | 0.25 | 1.5 | 1.25 | 1 | 0.5 | 23 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 2.7 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.75 | 1 | · | · | 20 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1, A.2, A.3 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | 1 | 2 | · | 10 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 7.2 |
| **Team FTE** | | **3.5** | **9** | **9.25** | **5** | **5** | **154.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| iOS and Android mobile applications | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| UI/UX design services and final screen designs | UX designer | third party owned | 2.6 |
| Configuration inside Epic | - | client owned | 5.3 |
| Okta tenant configuration | - | client owned | 2.5 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |
| Hosting operations after hypercare | Platform admin | third party owned | 6.3 |

## Open questions for the client

- **CI/CD tooling:** Which CI/CD service should the release pipelines use? (blocks: DevOps engineer)
- **Monitoring tooling:** Which monitoring and logging tool should be set up for handover to Tessaro Cloud at M5? (blocks: DevOps engineer)
- **Audit log storage:** Where should the 6-year member-record view audit logs be stored, and how should exports for compliance review be delivered? (blocks: Security engineer)
- **Epic non-production access:** Will the FHIR API credentials and non-production Epic environment be provided by the end of Week 2? (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18, TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W2 Provider portal web application** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > A responsive web application in the same codebase where providers submit claims
- **W3 Portal API backend and system of record** (Backend engineer, L, P2, P3) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16, AWS, ECS Fargate, RDS  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2) · clause 2.4 · stack: Python 3.12, FastAPI  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Okta OIDC sign-in, application side** (Backend engineer, S, P1, P2) · clause 2.5 · stack: Okta, OIDC  
  > Member and provider sign-in through the Client's existing Okta tenant using OIDC
- **W6 Epic FHIR read integration layer** (Integration engineer, L, P2) · clause A.1 · stack: FHIR R4, Epic, SMART Backend Services  
  > Claim and member data are read in near real time from the Client's Epic system through its FHIR R4 API
- **W7 Provider claim write-back to Epic with queue and retry** (Integration engineer, M, P3) · clause A.2 · stack: FHIR Claim resources, FHIR R4  
  > Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss
- **W8 Legacy claims history ETL and dress rehearsals** (Data engineer, L, P3, P5) · clause 6.2 · stack: AS/400 claims system, PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W9 Explanation-of-benefits document service call** (Integration engineer, S, P2) · clause A.3 · stack: REST API (document service)  
  > Explanation-of-benefits PDFs are generated by the Client's existing document service; Orbitline calls its REST endpoint
- **W10 WCAG 2.2 AA accessibility testing and fixes** (QA engineer, M, P2, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT
- **W11 Penetration-test triage and remediation** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4
- **W12 HIPAA security risk assessment questionnaire and compliance controls** (Security engineer, M, P3, P4) · clause 7.2 · stack: HIPAA security risk assessment  
  > Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application
- **W13 Infrastructure as code, CI/CD pipelines and monitoring with handover** (DevOps engineer, M, P1, P5) · clause 6.3 · stack: Terraform, AWS, ECS Fargate, S3, CloudFront  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5
- **W14 Delivery management, weekly status and SteerCo pack** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack
- **W15 Technical leadership, architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone and dependency control** [MUST] · clause 4.1

Question: The SOW commits to M1 backlog and architecture sign-off, M2 member portal feature-complete in staging, M3 provider portal feature-complete with the migration dress rehearsal passed, M4 UAT exit and security sign-off, and M5 go-live. If the migration dress rehearsal for M3 slips, how do you show that risk to the SteerCo and protect M4 and M5?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the milestones without linking them to dependencies, or reports status only as a percentage complete. | Names the milestones and says status is reported weekly, but does not say which dependency, such as the migration dress rehearsal before M3, would trigger escalation. | Names the migration dress rehearsal as an M3 dependency and the P4 UAT and security window that relies on it, and states a specific escalation trigger to the SteerCo before P3 closes. | Gives the escalation trigger from the three-level answer and also names the recovery option for each milestone, such as which scope is deferred and which hardening time is cut, and how the SteerCo pack shows that choice. |

**Budget variance reporting** [MUST] · clause 4.1

Question: The approved budget is 5,900 hours, which is 147.5 person-weeks at 40 hours per person-week. The staffing plan totals 154.5 person-weeks, a 4.7 percent variance. How do you report that variance in the weekly status, and when do you raise a change request?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Quotes the 5,900 hours but does not convert them to person-weeks or mention the planned total. | Converts to 147.5 person-weeks and reports the planned total, but does not state the variance or the threshold for escalation. | States the plan is 154.5 person-weeks, a 4.7 percent variance against 147.5, inside the plus 10 percent flag threshold, and reports actual person-weeks against each phase's team load every week. | Gives the three-level report and also names the plus 10 percent threshold that triggers a change request, and shows where the variance comes from by role, for example backend at 31.5 person-weeks. |

**Managing client-owned dependencies** [nice] · clause A.1

Question: Epic non-production access and FHIR API credentials (open question Q4) are needed by the integration work, and the Client's Epic team owns all configuration inside Epic. How do you track this dependency in the weekly status and escalate it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists Q4 as an open item without naming an owner, a trigger or an escalation route. | Names the Client's Epic team as owner, but does not say what happens to integration work if Q4 is late. | Names the Client's Epic team as owner of Q4 and of Epic configuration, shows integration work blocked by Q4 in the weekly status, and escalates to the SteerCo if the answer has not arrived in time for the integration build. | Also shows the effect on M2 for each day of delay and proposes a recovery option agreed with the tech lead before the SteerCo meets. |

Red flags: Reports progress only as a percentage complete, with no milestone or dependency named.; Plans to configure Epic or the Okta tenant, which the Client owns (X4, X5).; Treats the 4.7 percent variance as not needing a report or change request, without stating a threshold.

### Tech lead

**Architecture ownership across the portal stack** [MUST] · clause 4.2

Question: The portal has a React 18 and TypeScript frontend in one codebase for member and provider portals, a Python 3.12 FastAPI service with PostgreSQL 16 as system of record, and Okta OIDC sign-in. Which architecture decisions do you sign off at M1, and which do you defer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the stack in general terms without naming an architecture decision to sign off at M1. | Names one or two decisions, such as the FastAPI service or the React 18 frontend, but does not say what is deferred or why. | Names the single codebase for member and provider portals, the FastAPI and PostgreSQL 16 system-of-record boundary, and the Okta OIDC application-side boundary, and states which are signed at M1 and which wait for P2 results. | Also names the Epic FHIR read path and the write-back queue as separate decisions with a trigger for revisiting each, and states how the M1 sign-off record is kept for the SteerCo. |

**Review standard for integration boundaries** [MUST] · clause 4.2

Question: Provider claim submissions post back to Epic as FHIR Claim resources, and failures must queue and retry without data loss. How do you review the retry design before the code is merged?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says code will be reviewed but names no check for the queue and retry requirement. | Names retry or the queue as something to check, but does not say what shows that no data is lost. | States the review checks that failed submissions are queued and retried without data loss, names the FHIR Claim resource path, and requires a test that simulates an Epic failure before the change is approved. | Also specifies the review evidence kept for the M3 migration dress rehearsal and a decision record for each boundary choice. |

**Trade-offs for penetration-test fixes before M4** [nice] · clause 7.2

Question: All critical and high penetration-test findings must be remediated before M4. A finding in the member-record view touches the audit log design, which is still open (Q3). How do you decide between fixing it now and deferring it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says all findings will be fixed without a method for ranking them. | Ranks findings by severity and says critical and high must close before M4, but does not say how the open audit log question affects the decision. | States that critical and high findings must close before M4, names the open audit log storage question as a blocker to that fix, and records the decision in the architecture log with an owner. | Also states the fallback path if the storage decision is not closed in time, and what goes to the SteerCo for approval. |

Red flags: Signs off architecture at M1 without naming the boundary between Orbitline's Okta application side and the Client's identity team.; Assumes Epic configuration will be done by Orbitline, which the Client owns.; Introduces a technology outside the agreed stack without raising a change request.

### Backend engineer

**FastAPI service over PostgreSQL 16 as system of record** [MUST] · clause 2.3 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: The portal API is a Python 3.12 FastAPI service with PostgreSQL 16 as the system of record, on ECS Fargate with RDS. Which data model decisions do you make for member and claim records, and how do you keep the system of record separate from the Epic-sourced read data?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a FastAPI endpoint without naming a PostgreSQL 16 data decision. | Names PostgreSQL 16 and an endpoint, but does not separate the system of record from the Epic-sourced data. | Names the PostgreSQL 16 schema for member and claim records, states that PostgreSQL is the system of record and Epic data is a read copy, and names the mapping to the portal data model. | Also states the migration approach for the RDS instance, the request validation approach in FastAPI on Python 3.12, and the rollback point before the M3 dress rehearsal. |

**Running the API on ECS Fargate and RDS** [nice] · clause 2.3 · tests AWS, ECS Fargate, RDS

Question: The API runs on ECS Fargate with RDS in the Client's AWS account. What configuration do you need from the devops engineer before the member portal reaches staging in P2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the service will be deployed without naming ECS Fargate or RDS. | Names ECS Fargate or RDS but does not say what must be configured in the account. | Names the ECS Fargate service and the RDS instance, the Client's AWS account boundary, and the configuration handover needed from the devops engineer before staging. | Also states how the service connects to RDS and handles credentials, and the staging check that proves the service reads and writes the PostgreSQL system of record. |

**Configurable claims status rules module** [MUST] · clause 2.4 · tests Python 3.12, FastAPI

Question: The rules module maps the Client's 61 internal adjudication codes to member-friendly status messages, and the mapping must be configurable. How do you keep the mapping configurable without a code change, and how do you test it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the mapping will be hard-coded, or does not explain how a code mapping is configured. | Describes a configurable mapping but does not address all 61 codes or how they are tested. | States the mapping covers all 61 internal adjudication codes, that changes are made in the admin screen without a code change, and that each code has a test case with its member-friendly message. | Also states how an unmapped code is handled at runtime and how each admin screen change is recorded. |

**Okta OIDC sign-in on the application side** [nice] · clause 2.5 · tests Okta, OIDC

Question: Member and provider sign-in goes through the Client's existing Okta tenant using OIDC, and the Client's identity team configures Okta. What do you need from them, and what do you build on the application side?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says sign-in will be built with Okta but does not separate what the Client configures from what Orbitline builds. | Names OIDC and Okta and the application side, but does not say what must be requested from the Client's identity team. | States the Client's identity team configures the Okta tenant, Orbitline builds the OIDC callback, token validation and session handling for members and providers, and names the redirect and client registration inputs needed from the identity team. | Also states the test that shows member and provider sessions are kept separate, and the behaviour when the tenant is unavailable. |

Red flags: Proposes configuring the Okta tenant or Epic themselves (X4, X5).; Plans to build explanation-of-benefits PDF generation inside the API, rather than calling the document service REST endpoint (X6).; Hard-codes the 61 adjudication codes instead of building a configurable mapping.

### DevOps engineer

**Terraform modules for the AWS estate** [MUST] · clause 6.3 · tests Terraform, AWS, ECS Fargate

Question: Orbitline sets up infrastructure as code in Terraform for ECS Fargate, RDS, S3 and CloudFront in the Client's AWS account. How do you lay out the Terraform modules and state, and how do you keep the Client's account separate from other environments?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says infrastructure will be scripted without naming Terraform or the AWS resources. | Names Terraform and some AWS resources, but does not say how state or environments are separated. | Names Terraform modules for ECS Fargate, RDS, S3 and CloudFront, states where state is stored within the Client's AWS account, and states how environments are separated. | Also states how each change is planned and reviewed before it is applied, and how the M5 handover lists each module and its owner. |

**S3 and CloudFront delivery for the web applications** [nice] · clause 6.3 · tests S3, CloudFront

Question: The member and provider web applications are served from S3 through CloudFront in the Client's AWS account. How do you set up the origin and cache rules so the built web application and the API calls are routed separately?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names S3 or CloudFront without describing how the web application is served. | Describes serving static files from S3 through CloudFront, but does not separate the API path. | States the S3 origin for the built web application output, the CloudFront distribution in front of it, API calls routed separately to the ECS Fargate service, and cache rules that do not cache member data. | Also states the cache invalidation step at each release and the rollback approach. |

**CI/CD pipeline shape while the tool is open** [MUST] · clause 6.3 · tests AWS, ECS Fargate

Question: Open question Q1 asks which CI/CD service the release pipelines should use, and it is not yet confirmed. How do you propose the pipeline to deploy to ECS Fargate in the Client's AWS account while Q1 is open?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a pipeline tool as settled without noting the open question. | Describes build and deploy stages but does not say the tool choice is pending or how it will be confirmed. | States the tool choice is open under Q1, proposes build, test, staging and production stages for ECS Fargate, and names the decision needed from the Client before the pipeline is built. | Also states how the pipeline applies the Terraform modules only after a reviewed plan, and how the tool choice is recorded for the M5 handover. |

**Monitoring handover at M5** [nice] · clause 6.3 · tests ECS Fargate, CloudFront

Question: Open question Q2 asks which monitoring and logging tool is set up for handover to Tessaro Cloud at M5. What goes into the handover, and what does Orbitline not run after hypercare?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says monitoring will be set up without naming what is handed over. | Names the handover to Tessaro Cloud but not the monitoring items or the boundary of Orbitline's scope. | States the monitoring items handed over at M5 for ECS Fargate and CloudFront, that Q2 stays open until confirmed, and that hosting operations after hypercare belong to Tessaro Cloud. | Also states the alert owner and runbook for each item, and the acceptance check the Client performs at M5. |

Red flags: Names a CI/CD service or monitoring tool as decided while Q1 and Q2 are still open.; Plans to run hosting operations after hypercare, which belongs to Tessaro Cloud (X7).; Creates Terraform state or environments outside the Client's AWS account.

### QA engineer

**WCAG 2.2 Level AA conformance for the member portal** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA, and the provider portal shares the same codebase. Which checks do you run in P2 on the member sign-in and claims-view screens, and which do you defer to P3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says conformance will be tested without naming WCAG 2.2 Level AA or the screens. | Names WCAG 2.2 Level AA and automated checks, but does not name the screens or what is deferred. | Names WCAG 2.2 Level AA for the member sign-in and claims-view screens, runs automated checks in P2, and states that the provider submission screens are deferred to P3 with their own pass. | Also states how each criterion failure is logged and traced to a fix, and how the automated results are kept with the manual pass. |

**Manual screen-reader passes before UAT** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: Manual screen-reader passes with NVDA and VoiceOver must happen before UAT in P4, and failures must be fixed. How do you plan the passes, and what counts as a pass for the claims-view screens?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says screen readers will be tested without naming NVDA or VoiceOver. | Names NVDA and VoiceOver but does not say what counts as a pass or when the passes run. | States that both NVDA and VoiceOver passes run before UAT in P4, names the sign-in and claims-view flows as the pass scope, and defines a pass as the flow completed with each status announced and no blocking failure. | Also states how failures are triaged to an owned fix and retested, and that retest evidence is returned before UAT exit. |

**Accessibility defect trail to M4** [nice] · clause 2.7 · tests WCAG 2.2 Level AA

Question: M4 requires UAT exit. How do you track accessibility defects from first failure to closed, and what do you bring to the M4 review?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says defects will be logged without describing a status path. | Describes a defect log but not the closure evidence needed for M4. | States each WCAG 2.2 Level AA failure is logged with its criterion, reproduced, fixed and retested, and shows the open failure count at M4. | Also separates release-blocking failures from known issues agreed with the delivery manager, and shows the trend of failures from P2 through P4. |

Red flags: Treats automated checks alone as proof of WCAG 2.2 Level AA conformance.; Skips the manual NVDA or VoiceOver passes or moves them after UAT.; Proposes changing supplied screen designs to fix contrast or layout, which Orbitline does not own (X3).

### Frontend engineer

**React 18 member portal with responsive claims views** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: Members sign in, view claims and track status in a responsive web app built with React 18 and TypeScript. How do you structure the components and state for the claims list, and how does it show status messages from the rules module?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building screens without naming React 18 or TypeScript. | Names React 18 and TypeScript but does not say how the claims view handles data or status. | States the claims list uses typed React 18 components, how status messages from the rules module are displayed, and how the layout adapts to different screen sizes for sign-in and claims view. | Also states how typed contracts are checked against API changes, and how the layout is tested at the breakpoints members use. |

**Provider CMS-1500 submission flow** [MUST] · clause 2.2 · tests React 18, TypeScript, CMS-1500 data set

Question: Providers submit claims in the CMS-1500 data set, attach documents and track adjudication status, in the same codebase as the member portal. How do you model a CMS-1500 claim in TypeScript and build the submission flow?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a claim form without naming the CMS-1500 data set. | Names CMS-1500 but does not model the fields in TypeScript or cover attachments. | States the CMS-1500 fields are modelled as TypeScript types shared with the member codebase, the flow covers document attachment and adjudication status tracking, and validation errors are shown to the provider. | Also states how the provider flow reuses components from the member portal without duplication, and how a partly completed submission is saved and resumed. |

**Accessibility built into the React 18 screens** [nice] · clause 2.1 · tests React 18

Question: The member portal must conform to WCAG 2.2 Level AA, and the QA engineer runs screen-reader passes before UAT. Which semantic structure and focus handling do you build into the React 18 screens?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says accessibility will be checked later without naming semantics or focus. | Names semantic HTML or focus handling but does not connect it to WCAG 2.2 Level AA. | States the sign-in and claims-view screens use semantic landmarks, labelled form controls and a logical focus order, and names WCAG 2.2 Level AA as the target the screen-reader passes check. | Also states how focus is managed on route changes and when claim status updates, and how this is verified before the QA pass. |

Red flags: Builds separate member and provider codebases, which the SOW does not allow.; Makes UI/UX design decisions or builds final screens, which the Client supplies (X3).; Leaves accessibility to the QA pass rather than building it into the screens.

### Integration engineer

**Epic FHIR R4 read path with SMART Backend Services** [MUST] · clause A.1 · tests FHIR R4, Epic, SMART Backend Services

Question: Claim and member data are read from Epic in near real time through its FHIR R4 API, with SMART Backend Services authentication, paging, retry and mapping to the portal data model. How do you structure the token flow, paging and retry for the read path?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes calling the Epic API without naming FHIR R4 or SMART Backend Services. | Names FHIR R4 and SMART Backend Services but does not explain paging, retry or the data mapping. | Describes SMART Backend Services token acquisition and refresh, paged FHIR R4 reads, retry on transient failures, and the mapping from FHIR resources to the portal data model. | Also states how read latency is measured against the near-real-time requirement, and how a token failure is kept apart from the retry handling. |

**FHIR Claim write-back with queue and retry** [MUST] · clause A.2 · tests FHIR Claim resources, FHIR R4

Question: Provider claim submissions are posted back to Epic as FHIR Claim resources, and failures must queue and retry without data loss. How do you design the queue, and how do you prove that no claim is lost when Epic is unavailable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says failed posts will be retried without describing a queue or a test for loss. | Describes a queue or retry but does not show how no-data-loss is proven. | States failed FHIR Claim resource posts are persisted in a queue, retried with backoff, and removed only after Epic acknowledges, and names a test that takes Epic offline and confirms each claim is posted once. | Also states how duplicate posts are prevented on retry, and how the queue backlog is reported to the delivery manager before M3. |

**Calling the document service for explanation-of-benefits** [nice] · clause A.3 · tests REST API (document service)

Question: Explanation-of-benefits PDFs are generated by the Client's existing document service, and Orbitline calls its REST endpoint without building PDF generation. How do you call the REST endpoint and handle its failures?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes building PDF generation inside the portal. | Names the REST endpoint but does not say how failures or timeouts are handled. | States the portal calls the existing document service REST endpoint, does not build PDF generation, and handles timeouts and error responses with a defined retry and a message the member can see. | Also names a contract test against the document service and how each call is logged for the M3 dress rehearsal. |

Red flags: Proposes configuring Epic or FHIR settings inside Epic, which the Client's Epic team owns (X4).; Starts the write-back build without a confirmed non-production Epic environment (Q4).; Builds explanation-of-benefits PDF generation inside the portal (X6).

### Data engineer

**AS/400 fixed-width ETL into PostgreSQL 16** [MUST] · clause 6.2 · tests AS/400 claims system, PostgreSQL 16

Question: Legacy claims history arrives as fixed-width export files from the AS/400 claims system, and the ETL must map, cleanse and load it into PostgreSQL 16. How do you parse the fixed-width layout, validate it and load it without corrupting the system of record?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes loading the data without naming the fixed-width export or PostgreSQL 16. | Names the AS/400 export and PostgreSQL 16 but does not address parsing or validation of the fixed-width layout. | States the fixed-width layout is parsed from a documented field map, each file is checked for record count and field types before load, and records load into a staging schema in PostgreSQL 16 before merging into the system of record. | Also states how rejected records are kept with reasons for the Client to review, and how a load can be repeated safely. |

**Migration dress rehearsal that counts toward M3** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: M3 requires the migration dress rehearsal to pass. What do you run in the rehearsal, and how do you know it is good enough to sign off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the rehearsal will run without defining what a pass is. | Describes a test load but no reconciliation or pass criteria. | States the rehearsal runs the full ETL against a copy of the legacy export into PostgreSQL 16, reconciles record counts and totals against the source, and passes only when every check matches or each exception is signed off. | Also states the rollback and re-run approach for the production load, and the evidence pack that supports the M3 sign-off. |

**Cleansing and mapping legacy history to the portal model** [nice] · clause 6.2 · tests AS/400 claims system

Question: The legacy history is mapped into the portal's claim model. Which fields do you cleanse first, and how do you agree the mapping with the Client?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the data will be cleansed without naming any fields or a mapping method. | Names some fields to cleanse but does not say how the mapping is agreed with the Client. | Names the claim identifier, date and status fields to cleanse first, and states the mapping is agreed with the Client through a signed field map with examples. | Also states how cleansing rules are versioned and re-run, and how disputed mappings are recorded for the delivery manager. |

Red flags: Loads legacy history straight into the system of record without a staging step.; Plans to connect to the AS/400 claims system live, rather than using the supplied fixed-width export files.; Declares the rehearsal passed without a reconciliation against the source.

### Security engineer

**Penetration-test triage and remediation before M4** [MUST] · clause 7.2

Question: Orbitline triages penetration-test findings and remediates all critical and high findings before M4. What is your triage method, and how do you show that every critical and high finding is closed for the M4 security sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says findings will be fixed without a triage method or severity scale. | Describes a severity ranking but does not show the closure evidence needed for M4. | States findings are ranked by severity, each critical and high has an owner and a fix, retest evidence is attached, and the M4 security sign-off pack lists no open critical or high findings. | Also states how medium findings are accepted or deferred with a record for the Client, and that retest results are checked by someone other than the person who made the fix. |

**HIPAA security risk assessment mapped to controls** [MUST] · clause 7.2 · tests HIPAA security risk assessment

Question: Orbitline completes the Client's HIPAA security risk assessment questionnaire for the application. Which portal controls do you map to the questionnaire, and what evidence do you attach to each?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the questionnaire will be completed without mapping controls to its items. | Maps some controls to questionnaire items but does not attach evidence. | Maps each questionnaire item to a named portal control, such as sign-in through Okta OIDC or encryption of stored data, and records the evidence location for each before M4. | Also flags questionnaire items the portal cannot meet, with the compensating control and the decision needed from the Client, and checks the answers against the penetration-test results. |

**Audit log design for member-record views** [nice] · clause 7.2

Question: Open question Q3 asks where the 6-year audit logs of member-record views should be stored and how exports for compliance review are delivered. Which options do you bring to the Client, and what must be decided before M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| States a storage location as decided without the Client's answer. | Names audit logging but gives no retention period or Client decision point. | States the 6-year retention requirement for member-record view logs, lists storage and export options, and names Q3 as open with the decision needed from the Client before M4. | Also states the export format and access control for compliance review, and a test that proves each member-record view is logged. |

Red flags: Treats Q3 audit log storage as decided and builds it without the Client's answer.; Signs off security at M4 with open critical or high penetration-test findings.; Answers questionnaire items as compliant without recording an evidence location.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Understands the five phases, their milestones and the approved budget of 147.5 person-weeks. | Walks the tech lead through the phase table and the budget conversion without notes. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Owns the weekly status template and the open questions log for the SteerCo pack. | Status template issued, and Q1 to Q4 each show a named owner and a decision point. | W14 |
| End of week 2 | Fri 22 Jan 2027 | Gets the Epic non-production access question (Q4) answered by the Client, or escalated. | Written answer from the Client's Epic team logged, or an escalation raised at the SteerCo with the impact on integration recorded. | P2 |
| Day 30 | Tue 09 Feb 2027 | Delivers a variance report against the 147.5 person-week budget with actuals by role. | Report shows actual person-weeks by role, the variance to plan, and any change request raised. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Confirms the in-scope stack and the excluded items that Orbitline does not build. | Written confirmation of in-scope items S1 to S23 and excluded items X1 to X7, reviewed by the delivery manager. | W15 |
| End of week 1 | Fri 15 Jan 2027 | Gets the architecture signed off for M1, with deferred decisions listed. | Architecture decision record signed by the Client, with each deferred decision and its trigger listed. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Sets the code review standard for the portal API and the integration layer. | Review checklist covering the write-back queue and the FHIR read path, agreed with the integration engineer. | P2 |
| Day 30 | Tue 09 Feb 2027 | Reviews the member portal and API before feature-complete is reported at M2. | Review record for the member portal changes showing no open critical findings. | P2 |

### Backend engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has repository access and a walkthrough of the portal API and its system-of-record design. | Engineer runs the service locally against PostgreSQL 16 and lists the system-of-record tables. | W3 |
| End of week 1 | Fri 15 Jan 2027 | Confirms the inputs needed from the Client's identity team for the sign-in build. | Written list of the OIDC redirect and client registration inputs sent to the identity team, each with an owner. | W5 |
| End of week 2 | Fri 22 Jan 2027 | Confirms the source of the 61 adjudication codes for the rules module. | Source list of the 61 codes received from the Client and checked against the Client's export. | W4 |
| Day 30 | Tue 09 Feb 2027 | Deploys the member API endpoints for sign-in and claims status to staging. | Staging deployment of the endpoints, with tests passing against the system-of-record schema. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has confirmed access to the Client's AWS account for the in-scope services. | Read-only check of ECS Fargate, RDS, S3 and CloudFront in the Client's account, recorded in the team log. | W13 |
| End of week 1 | Fri 15 Jan 2027 | Gets the open CI/CD and monitoring tool questions (Q1 and Q2) answered by the Client. | Written answers to Q1 and Q2 recorded in the open questions log. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Plans the Terraform modules for the in-scope services in the Client's account. | Terraform plan output reviewed by the tech lead, with no changes outside the Client's AWS account. | W13 |
| Day 30 | Tue 09 Feb 2027 | Drafts the M5 handover checklist for pipelines, infrastructure code and monitoring. | Checklist lists each item with an owner, and is reviewed by the delivery manager. | W13 |

### QA engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has the list of member screens in scope for WCAG 2.2 Level AA, with provider screens marked for P3. | Screen list reviewed with the tech lead, and provider screens marked as deferred. | W10 |
| End of week 1 | Fri 15 Jan 2027 | Agrees the test setup for the NVDA and VoiceOver passes. | Test setup document listing both screen readers and their browsers, reviewed by the tech lead. | W10 |
| End of week 2 | Fri 22 Jan 2027 | Writes the test plan for the P2 member portal. | Plan lists the WCAG 2.2 Level AA criteria and both screen-reader passes, approved by the delivery manager. | P2 |
| Day 30 | Tue 09 Feb 2027 | Runs the first automated conformance check on member screens in staging. | Report with each failure logged against its criterion and an owner. | P2 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Understands the member portal scope and the supplied screen designs. | Engineer lists each W1 screen against the supplied designs and flags any design that is missing. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Sets up the React 18 and TypeScript project in the shared codebase. | Project builds and the TypeScript type check passes in the shared codebase. | P2 |
| End of week 2 | Fri 05 Feb 2027 | Builds the sign-in and claims-list screens against the API contract. | Screens render against a stub or staging API, showing status messages from the rules module. | W1 |
| Day 30 | Tue 23 Feb 2027 | Demonstrates the member portal in staging with the accessibility checks in place. | Staging demo, with the QA engineer's first report showing each failure owned. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Understands the Epic read and write paths and what the Client's Epic team owns. | Written summary of W6 and W7, with Epic configuration listed as Client-owned. | W6 |
| End of week 1 | Fri 29 Jan 2027 | Chases Q4 for non-production Epic access and FHIR API credentials. | Written confirmation from the Client's Epic team, or an escalation to the delivery manager recorded. | P2 |
| End of week 2 | Fri 05 Feb 2027 | Sets up a non-production read test against the Epic FHIR R4 API. | Test read returns a claim and a member record from the non-production environment. | W6 |
| Day 30 | Tue 23 Feb 2027 | Runs a write-back queue prototype through a simulated Epic outage. | Test log shows queued claims retried and posted once after the outage, with no claim lost. | W7 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Understands the legacy claims export and the AS/400 fixed-width layout. | Engineer explains the field map from the sample export without notes. | W8 |
| End of week 1 | Fri 26 Mar 2027 | Gets sample export files from the Client's AS/400 team. | Sample files received and stored in the agreed location, with record counts logged. | P3 |
| End of week 2 | Fri 02 Apr 2027 | Builds the parser and validation for the fixed-width export. | Parser loads the sample file, and rejected records are listed with reasons. | W8 |
| Day 30 | Tue 20 Apr 2027 | Runs a first partial load into a staging copy of PostgreSQL 16. | Load report shows reconciliation counts for each file against the source. | P3 |

### Security engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Understands the HIPAA questionnaire scope and the penetration-test triage rule for M4. | Scope summary listing the questionnaire items and the critical and high remediation rule before M4. | W12 |
| End of week 1 | Fri 26 Mar 2027 | Sends the Q3 audit log questions to the Client. | Written questions on storage location and export delivery logged, each with an owner. | P3 |
| End of week 2 | Fri 02 Apr 2027 | Maps the first questionnaire sections to portal controls. | Control map with an evidence location for each item in the first sections, reviewed by the tech lead. | W12 |
| Day 30 | Tue 20 Apr 2027 | Sets the penetration-test triage and remediation tracker before P4 starts. | Tracker lists each finding with severity, owner and status, with no finding left untriaged. | P4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 7.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
