# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:33 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **144.5 person-weeks** against the SOW estimate of 147.5 (-2%).
- Peak: **8.75 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | · | · | 1 | 12 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 1.75 | 1.25 | · | · | 21.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5, 7.3 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | · | 21 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1 |
| QA engineer | mid | · | 1.25 | 1.5 | 1 | 0.5 | 22 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | · | 1 | · | 2 | Mon 03 May 2027 | Mon 12 Apr 2027 | 7.2 |
| **Team FTE** | | **3** | **8.5** | **8.75** | **4** | **5** | **144.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design (design system and final screens supplied by Fernhill Studio) | UX designer | third party owned | 2.6 |
| Okta tenant configuration | Platform admin | client owned | 2.5 |
| Epic configuration | Integration engineer | client owned | 5.3 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should be used for the build and release pipelines (the SOW names none)? (blocks: DevOps engineer)
- **Monitoring tool:** Which monitoring and alerting tooling is expected, given Tessaro Cloud will operate it after hypercare? (blocks: DevOps engineer)

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18 with TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in
- **W2 Provider portal web application** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18 with TypeScript  
  > A responsive web application in the same codebase where providers submit claims (CMS-1500 data set)
- **W3 Portal API backend service** (Backend engineer, M, P2, P3) · clause 2.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, S, P2) · clause 2.4 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages and next steps.
- **W5 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Member and provider sign-in through the Client's existing Okta tenant using OIDC
- **W6 Accessibility testing and fixes (WCAG 2.2 AA)** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver)
- **W7 Epic FHIR integration layer (read and claim write-back with retry)** (Integration engineer, L, P2, P3) · clause A.1 · stack: FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping
- **W8 Legacy claims history ETL and migration** (Data engineer, L, P3, P5) · clause 6.2 · stack: PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W9 Infrastructure as code, CI/CD and monitoring** (DevOps engineer, M, P1, P2, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5
- **W10 Penetration-test remediation and HIPAA security risk questionnaire** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W11 Member-record audit logging with 6-year retention and export** (Backend engineer, S, P2, P3) · clause 7.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W12 Delivery management** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W13 Technical leadership** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone plan and critical path** [MUST] · clause 4.1

Question: ClaimsBridge has five milestones, from M1 (backlog and architecture signed off) to M5 (go-live and hypercare exit). M3 includes a passed migration dress rehearsal, and M4 includes security sign-off after an independent penetration test that the Client engages. Walk me through how you would build the plan and which items you would put on the critical path.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a generic phase list and does not name any of M1 to M5 or the dress rehearsal or penetration-test dependencies. | Names the milestones and builds a sequence, but misses either the migration dress rehearsal in M3 or the penetration-test and security sign-off dependency in M4 as a critical-path item. | Names M1 to M5, puts the migration dress rehearsal and the independent penetration test and remediation on the critical path, and says what slips if each one is late. | Does everything in three, and also sets early-warning checkpoints before M3 and M4, states the trade-off options (scope, sequencing, added capacity), and says who must approve each. |

**Weekly status and SteerCo reporting** [MUST] · clause 4.1

Question: You are accountable for the weekly status and the SteerCo pack on ClaimsBridge. Two things are true this reporting cycle: the CI/CD service decision is still open, and the Okta sign-in work depends on the Client's identity team. What goes in the status report and the SteerCo pack, and how do you word each item?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a status report as a list of tasks completed, with no risks, decisions or asks. | Includes progress and risks but does not name an owner or a needed-by date for the open CI/CD decision or the Okta dependency. | Reports progress against milestone, lists the CI/CD decision and the Okta dependency each with a named owner, a needed-by date and the impact if late, and separates the SteerCo decisions from the team-level detail. | Does everything in three, and also shows budget burn against the 5,900-hour budget and a forecast to M5, and says how it would escalate an overdue Client item and by when. |

**Managing Client-owned and third-party dependencies** [MUST] · clause 2.5

Question: On this SOW the Client's identity team configures Okta, the Client's Epic team owns Epic configuration, Fernhill Studio supplies the designs, and Tessaro Cloud takes over hosting after hypercare. How do you track these dependencies and keep the team from absorbing them as unplanned work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will handle it as issues come up, or proposes that Orbitline do the Client's or third parties' work. | Lists some of the four parties but gives no owner, needed-by phase or escalation route for them. | Builds a dependency register with the Okta identity team, Epic team, Fernhill Studio and Tessaro Cloud each with an owner, a needed-by phase and an escalation path, and records a change request when a dependency is late and affects scope. | Does everything in three, and also agrees acceptance criteria with each party up front (for example what the Okta tenant must provide before sign-in work starts) and schedules a handover rehearsal with Tessaro Cloud before M5. |

**Capacity and budget control** [nice] · clause 4.1

Question: The team peaks in Build 2, when the provider portal and the legacy claims history migration overlap. The budget is 5,900 hours. How do you detect and respond if burn runs ahead of plan?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will monitor the budget but names no measure or trigger. | Tracks hours against budget but only at project level, with no per-phase or per-role view and no trigger. | Tracks hours per phase and role against plan, names a variance trigger, and states the options (descope, resequence, request more budget) with who decides. | Does everything in three, and also ties burn to milestone progress (earned progress, not just hours spent) and names Build 2 as the highest-risk period with a specific pre-emptive check. |

Red flags: Treats Okta tenant setup, Epic configuration, UI design or post-hypercare hosting as Orbitline deliverables.; Cannot name the milestones or what each one requires.; Reports status only as completed tasks with no risks, owners or decisions requested.; Proposes to absorb a Client-side delay silently rather than recording it.

### Tech lead

**Architecture ownership for the portal** [MUST] · clause 4.2

Question: You own architecture decisions on ClaimsBridge: a React 18 and TypeScript front end, a Python 3.12 FastAPI service, PostgreSQL 16 as system of record, all deployed on AWS in the Client's account, with Okta OIDC sign-in and an Epic FHIR R4 integration. What must be decided and recorded before M1 sign-off, and what would you leave open?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the technologies in general terms without naming decisions to be made or recorded. | Lists the main components and some decisions, but omits sign-in, the integration layer or the data-ownership boundary between PostgreSQL and Epic. | Names the decisions to record before M1 (service boundaries, system of record in PostgreSQL, Okta OIDC flow, FHIR integration layer ownership, deployment in the Client's AWS account), and says which are deferred and why. | Does everything in three, and also names the main alternatives rejected for at least two decisions with the reasoning, and how the decision log is kept for the Client and the team. |

**Code review standards** [MUST] · clause 7.3

Question: A change is submitted that adds a member-record view endpoint. Audit logs of every member-record view must be retained for 6 years and be exportable. What do you check in the code review?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions style and formatting only, or approves if tests pass. | Checks that an audit entry is written, but not retention, export, or failure behaviour. | Checks that every code path that returns a member record writes an audit entry, that the entry identifies who, which record and when, that the retention and export requirements are not broken, and that a test proves it. | Does everything in three, and also asks what happens when the audit write fails, checks that audit data is not editable by the application, and says how reviewers are made to apply this check consistently. |

**One codebase for member and provider portals** [MUST] · clause 2.2

Question: The provider portal lives in the same codebase as the member portal, but M2 (member portal) comes before M3 (provider portal). How do you structure the code and the release approach so Build 2 does not destabilise what was signed off at M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes separate codebases, or does not address the M2 to M3 sequence. | Accepts the shared codebase but gives no mechanism for isolating provider work from the member features already accepted. | Names a structure for shared and role-specific code, a way to keep provider features out of the member release until ready, and regression checks on member flows before each release. | Does everything in three, and also defines ownership boundaries between the frontend and backend engineers for shared types and contracts, and a rule for who may change shared code. |

**Technical risk across integration and migration** [nice] · clause A.1

Question: The FHIR integration layer and the legacy claims history ETL both run in Build 1 and Build 2 and both feed the M3 dress rehearsal. What are the top two technical risks you would track, and what early evidence would you require?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names generic risks (delays, bugs) with no link to the integration or migration. | Names a risk for one of the two workstreams, with no early evidence or checkpoint. | Names a specific risk for each (for example FHIR authentication or paging failures, and migration data quality) and states the early evidence required (a working authenticated read, a reconciled sample load). | Does everything in three, and also sequences a spike or early prototype for each risk before the dress rehearsal and says what result would trigger a plan change. |

Red flags: Cannot explain where the system of record sits or what Orbitline owns in the FHIR integration.; Treats code review as a style check only.; Wants to change the stack or add technology not in the SOW without a decision recorded.; Proposes to configure Epic or Okta rather than the application side.

### DevOps engineer

**Terraform for the AWS footprint** [MUST] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront), Terraform

Question: You must describe the ClaimsBridge environments in Terraform: ECS Fargate, RDS, S3 and CloudFront, in the Client's AWS account, handed over at M5. How do you structure the Terraform and the environments, and what makes it safe for someone else to take it over?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes manually creating resources in the console, or gives no structure for Terraform. | Names the four AWS services and writes Terraform for them, but does not separate environments or address handover. | Names modules or a clear structure covering ECS Fargate, RDS, S3 and CloudFront, separates staging and production, explains state handling and access in the Client's account, and states what documentation is handed over at M5. | Does everything in three, and also describes drift detection, a review gate on infrastructure changes, and a test that the environment can be rebuilt from code only. |

**CI/CD pipeline design without a chosen tool** [MUST] · clause 6.3

Question: The SOW does not name a CI/CD service and the decision is still open with the Client. Without assuming a product, describe the build and release pipeline stages for ClaimsBridge, and say what questions you must have answered before you build it.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a specific product as the choice, or cannot describe stages without one. | Describes build, test and deploy stages but does not identify what the Client must decide or who operates the pipeline afterwards. | Describes stages from build and test through to deploy to the AWS environments, lists the questions for the Client (which service, who has access, who operates it after hand over), and does not build until answered. | Does everything in three, and also defines promotion rules between staging and production, secret handling, and how the pipeline definition is portable if the Client's choice changes. |

**Monitoring and alerting built for handover** [MUST] · clause 6.3

Question: Monitoring and alerting tooling is not yet decided, and Tessaro Cloud will operate it after hypercare. What do you monitor for the ClaimsBridge portal, and how do you make it usable by a team you have not worked with?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to monitor everything, with no signals or audience in mind. | Lists signals (availability, errors) but does not consider the Client's open decision or the operator taking over. | Lists signals for the web tier, API service and database, defines which alerts need action, asks the Client which tooling is expected before building, and plans a handover walkthrough for Tessaro Cloud. | Does everything in three, and also ties alerts to runbook steps, keeps the alert definitions in code, and defines what hypercare exit requires of the monitoring. |

**Working inside the Client's AWS account** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: Everything is deployed in the Client's own AWS account, not Orbitline's. What access and guardrails do you ask for on day one, and how do you keep the data in RDS and S3 protected while the team builds?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Asks for full administrator access and gives no guardrails. | Asks for scoped access but does not address data protection in RDS or S3. | Requests a scoped role for infrastructure work, separates build roles from data access, and names encryption and access controls for RDS and S3. | Does everything in three, and also describes how access is removed or transferred at M5 and how changes made in the account are audited. |

Red flags: Names a CI/CD or monitoring product as decided without the Client's answer to the open question.; Plans to run hosting operations after hypercare.; Creates or changes infrastructure by hand with no code record.; Asks for unrestricted access in the Client's AWS account.

### Backend engineer

**FastAPI service on PostgreSQL 16** [MUST] · clause 2.3 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: The ClaimsBridge API is a Python 3.12 FastAPI service with PostgreSQL 16 as system of record. Most claim data is read from the Client's Epic system through the integration layer. How do you decide what is stored in PostgreSQL, and how do you structure the API and its data access?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints in general with no view on what PostgreSQL stores. | Structures the API sensibly but does not distinguish stored data from data read through the integration layer. | States what lives in PostgreSQL as system of record and what is read through the integration layer, describes request validation, data-access structure and schema change handling in the FastAPI service. | Does everything in three, and also explains transaction boundaries, indexing choices for member and provider claim lookups, and how the API contract is shared with the frontend. |

**Configurable claims status rules module** [MUST] · clause 2.4 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: You must map the Client's 61 internal adjudication codes to member-friendly status messages and next steps, configurable through an admin screen. How do you model this, and what happens when a code arrives that has no mapping?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the mappings in application code, or does not address unmapped codes. | Stores mappings in a table, but does not cover the unmapped case or change control. | Models code, message and next step as data editable through the admin screen, defines a safe default for an unmapped code, validates that all 61 codes are covered, and records who changed a mapping. | Does everything in three, and also versions the mapping so a status shown to a member can be reproduced later, and says who may edit messages and how changes are reviewed. |

**Okta OIDC sign-in, application side** [MUST] · clause 2.5 · tests Okta OIDC

Question: Members and providers sign in through the Client's existing Okta tenant using OIDC. The Client's identity team configures Okta; you build the application side. What do you need from them, and how does the API decide a caller is a member or a provider and what they may see?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a custom login with its own passwords, or cannot explain the OIDC flow. | Explains the OIDC flow but does not say how roles are determined or what is requested from the identity team. | Lists what is needed from the identity team (client registration, redirect addresses, claims for role), validates tokens in the API, and maps member and provider to different permissions. | Does everything in three, and also handles session expiry and sign-out, prevents a member from reading another member's records, and describes how this is tested without a live tenant. |

**Audit logging with 6-year retention and export** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Every member-record view must be logged, retained for 6 years and be exportable for compliance review. How do you design the audit log so it is complete, cannot be quietly altered, and can be exported at that volume?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Writes view events to the application log with no retention or export design. | Stores audit entries in PostgreSQL but does not cover completeness, protection from change or export. | Defines the audit entry (who, which record, when), writes it for every view path, stores it separately from editable data, plans retention for 6 years and an export that filters by date and member. | Does everything in three, and also plans table growth (partitioning or archiving), decides what happens if the audit write fails, and tests that export results match the entries written. |

**Deploying the service on AWS** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The API runs on ECS Fargate with RDS for PostgreSQL in the Client's AWS account. What does the service need to behave well in that environment (configuration, health, database connections, secrets)?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the service will run the same as locally and names nothing environment-specific. | Names configuration and health checks but not database connection limits or secret handling. | Names environment-based configuration, health checks for Fargate, bounded database connections to RDS, and secrets kept out of the code. | Does everything in three, and also handles graceful shutdown on task replacement and describes how schema changes are applied safely during a release. |

Red flags: Plans to build custom authentication instead of using Okta OIDC.; Cannot say how one member is prevented from seeing another member's records.; Treats audit logging as ordinary application logging.; Hard-codes status messages in code rather than making them configurable.

### Frontend engineer

**React 18 and TypeScript member portal** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: Members sign in and view claim status in a React 18 and TypeScript application. How do you type the data coming from the API, and how do you structure components so the member portal can be reviewed and extended in Build 2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses loosely typed data throughout, or cannot describe component structure. | Types props and responses, but does not share types with the API contract or describe reuse. | Defines types for claim and status data from the API contract, separates presentational from data-loading components, and explains how members' views are kept reusable for the provider portal. | Does everything in three, and also describes how API changes break the build visibly (generated or shared types) and how components are tested. |

**Provider claim submission form** [MUST] · clause 2.2 · tests React 18 with TypeScript

Question: Providers submit claims using the CMS-1500 data set in the same codebase as the member portal. How do you design the form for a long data set, including validation, saving progress and error display?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds one long form with validation only on submit. | Validates fields as the user goes but does not address a long form's structure or server-side rejections. | Breaks the CMS-1500 data set into logical sections, validates per field and per section, shows server-side rejection messages beside the field concerned, and prevents double submission. | Does everything in three, and also preserves entered data across a session timeout or navigation, and describes how the form schema is kept aligned with the backend. |

**Data loading, loading states and errors for claim status** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: Claim status data may be slow or may fail when the Epic integration is retrying. What does the member see in each case, and how do you build for it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Shows a blank page or raw error in slow or failing cases. | Shows a loading indicator and a generic error, with no retry or explanation to the member. | Defines loading, empty, partial and failure states with plain-language messages, a retry action, and does not show another state's stale data as current. | Does everything in three, and also distinguishes member-correctable problems from system problems in the message, and tests each state. |

**Responsive implementation of supplied designs** [nice] · clause 2.1 · tests React 18 with TypeScript

Question: The design system and final screens come from Fernhill Studio and you implement them as a responsive web application. A supplied screen does not show how it behaves on a narrow phone width. What do you do?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Invents a layout without consulting anyone, or leaves the screen unfinished. | Chooses a layout and tells the team afterwards. | Implements the supplied design as given, raises the gap with the design owner through the agreed route, proposes a layout following the design system, and records the decision. | Does everything in three, and also builds components from the design system tokens so the answer is reusable and checks the result with the QA engineer's accessibility criteria. |

Red flags: Redesigns screens instead of implementing the supplied design.; Uses untyped data throughout the TypeScript code.; Duplicates code between the member and provider portals rather than sharing it.; Shows raw technical errors to members.

### Integration engineer

**FHIR R4 resource mapping** [MUST] · clause A.1 · tests FHIR R4 API

Question: You read Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit through Epic's FHIR R4 API and map them to the portal data model. How do you approach the mapping, and what do you do when a field a member needs is absent or populated differently than expected?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes the FHIR resources through to the portal unchanged, or cannot say how they relate. | Maps the five resources to portal fields but does not handle missing or unexpected values. | Documents a field-level mapping for each of the five resources, defines a rule for missing or unexpected values, and records unresolved differences for the Client's Epic team. | Does everything in three, and also isolates the mapping in one layer so changes affect one place, and checks the mapping against example payloads in automated tests. |

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: The integration authenticates to Epic using SMART Backend Services. Describe how the service obtains and renews access, how credentials are protected, and what happens when authentication fails mid-run.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a shared password or a fixed key embedded in the service. | Describes the token flow but does not cover renewal, credential storage or failure. | Describes the signed token request, caching and renewal before expiry, credential storage outside the code, and a defined behaviour on authentication failure (stop, alert, retry safely). | Does everything in three, and also covers key rotation without downtime and what is logged so authentication failures can be diagnosed without exposing secrets. |

**Paging, retry and claim write-back** [MUST] · clause A.1 · tests FHIR R4 API

Question: Providers submit claims and the integration writes them back to Epic with retry. A write times out and you do not know whether Epic received it. What do you do, and how do you read long result lists reliably?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries blindly, which may create duplicate claims, or gives up silently. | Retries with a delay but cannot say how duplicates are prevented. | Uses an idempotency approach or a lookup before resubmitting, retries with backoff and a limit, surfaces final failure to the portal and to an operator, and follows paging until complete. | Does everything in three, and also stores the write-back state so that interrupted runs resume, and defines how the provider sees a pending versus a failed claim. |

**Diagnosing integration failures** [nice] · clause A.1 · tests FHIR R4 API, SMART Backend Services authentication

Question: A member reports that a claim they know exists is not shown. How do you determine whether the cause is in the portal, in your integration layer, or in the data returned by Epic?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Suggests restarting the service or asking the Client to look into it. | Checks the portal and the integration logs, but has no way to trace a single request end to end. | Traces the request through the portal, integration layer and FHIR call using a correlation identifier, compares the returned resource with the mapped value, and reports the finding with evidence. | Does everything in three, and also has the diagnosis steps written as a runbook and ensures logs for the diagnosis exclude unnecessary personal data. |

Red flags: Plans to change Epic configuration instead of building the integration layer.; Retries claim write-back without protection against duplicates.; Stores integration credentials in code or logs.; Cannot name the five FHIR resources in scope.

### QA engineer

**WCAG 2.2 Level AA test planning** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. How do you build a test plan for it, and how do you decide that a screen has passed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the portal will be checked for accessibility, without naming criteria or a pass rule. | Plans to run automated checks and treats a clean result as a pass. | Builds the plan from WCAG 2.2 Level AA success criteria across the member portal's key journeys, combines automated checks and manual checks, and defines pass as no open failures against any criterion for that screen. | Does everything in three, and also notes which criteria automated checks cannot cover, maps each to a manual test, and keeps a conformance record per screen for sign-off. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver

Question: You will run manual screen-reader passes with NVDA and VoiceOver. Take the member claim status page. What do you test, in what way, and what would you log as a defect?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Turns on a screen reader and reads the page without specific checks. | Checks that content is read, but not headings, form labels, status changes or focus. | Tests headings and landmarks, form labels and error announcements, focus order, and whether status updates are announced, on both NVDA and VoiceOver, and logs differences between them as defects with steps to reproduce. | Does everything in three, and also tests with keyboard-only operation, records which defects are screen-reader specific, and agrees expected spoken output with the frontend engineer. |

**Defect triage and fix verification before UAT exit** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: During UAT and hardening you find accessibility defects. How do you report them, decide which block M4 (UAT exit), and verify the fixes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports defects as general descriptions and closes them when the developer says they are fixed. | Logs defects with steps, but does not link them to WCAG criteria or decide which block exit. | Logs each defect with the WCAG 2.2 criterion, steps and screen, proposes severity against the Level AA requirement, retests each fix in the same assistive technology, and re-checks nearby screens. | Does everything in three, and also tracks the defect trend over phases, identifies recurring root causes with the frontend engineer, and feeds them back into acceptance criteria. |

**Automated accessibility checks in delivery** [nice] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The SOW says conformance is tested with automated tools as well as manual passes. Where in the delivery flow do you run automated checks, and what do you do with their results?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs automated checks once near the end. | Runs automated checks regularly but does not act on results or know what they miss. | Runs automated checks on each build of the member portal screens that exist, tracks results over time, and states which criteria they cannot verify and routes those to manual testing. | Does everything in three, and also sets a rule that new failures block a release candidate, and keeps known exceptions with an owner and review date. |

Red flags: Treats a clean automated report as proof of WCAG conformance.; Tests with only one screen reader.; Cannot name any WCAG 2.2 Level AA criterion relevant to forms or status messages.; Closes accessibility defects without retesting in the assistive technology.

### Data engineer

**ETL design for legacy claims history into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: You build the jobs that map, cleanse and load the Client's legacy claims history into PostgreSQL 16. How do you structure the extract, transform and load stages so they can be re-run, and where do you keep rejected records?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes one script that reads the source and writes to the target. | Separates stages but cannot be re-run safely or keeps no record of rejected rows. | Separates extract, transform and load, makes each load re-runnable without duplicates, keeps rejected records with a reason in a separate place, and logs counts per stage. | Does everything in three, and also loads in batches that can resume after failure and measures run time against the cutover window. |

**Reconciliation and validation of migrated data** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: After a load, how do you prove to the Client that the history in PostgreSQL matches the legacy source, and what do you do when counts do not match?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the data will be spot-checked. | Compares total row counts only. | Reconciles counts and key totals per table and per period, explains each difference as rejected, transformed or error, and presents the result in a report the Client can sign. | Does everything in three, and also samples records field by field against the source, and sets agreed tolerances before the dress rehearsal. |

**Dress rehearsal and cutover readiness** [MUST] · clause 6.2

Question: M3 requires a passed migration dress rehearsal, and the final load runs in go-live. How do you plan the rehearsal so that passing it means the final load will succeed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats the rehearsal as a test of the scripts only, with no pass criteria. | Runs a rehearsal on a subset of data, with no timing or pass criteria. | Runs the rehearsal on full-volume data in an environment like production, defines pass criteria (reconciliation, duration, error rate) before running, and records what changed before the final load. | Does everything in three, and also rehearses rollback or re-run after a failed load, and plans a freeze on source changes between rehearsal and cutover. |

**Handling sensitive member claims history** [nice] · clause 6.2 · tests PostgreSQL 16

Question: The legacy history contains member claims data. How do you handle it in development and test while building and testing the ETL?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Copies real data to developer machines for convenience. | Uses real data only in the Client's environment, but does not limit access or logs. | Uses sanitised or synthetic data for development, restricts real data to the agreed environment, keeps personal data out of job logs, and removes temporary files after each run. | Does everything in three, and also records who accessed the real data and when, and tests the sanitising approach for leakage. |

Red flags: Loads data with no reconciliation against the source.; Uses real member data on local machines or in logs.; Cannot re-run a load without creating duplicates.; Treats the dress rehearsal as optional.

### Security engineer

**Triage of penetration-test findings** [MUST] · clause 7.2

Question: An independent firm engaged by the Client delivers penetration-test findings on ClaimsBridge during UAT and hardening. How do you triage them in the first days, and who do you involve?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Forwards the report to the team without prioritising. | Orders the findings by the firm's severity but does not check whether they apply or assign owners. | Validates each finding, confirms or adjusts severity with a stated reason, assigns an owner and target date to each critical and high finding, and shares the register with the tech lead and delivery manager. | Does everything in three, and also groups findings by root cause, flags findings that need Client or third-party action, and tracks the register daily. |

**Remediation of critical and high findings before M4** [MUST] · clause 7.2

Question: All critical and high findings must be remediated before M4. A fix is large and the window is short. How do you decide between fixing, mitigating or escalating, and how do you show it is closed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Marks the finding as accepted risk without Client agreement. | Fixes what is easy first, and has no rule for large fixes. | Fixes critical and high findings first, escalates to the tech lead and delivery manager when a fix threatens M4, never closes without retest evidence, and gets Client agreement for any mitigation instead of a fix. | Does everything in three, and also finds the same weakness elsewhere in the codebase, and gives a dated plan for lower-severity findings after M4. |

**HIPAA security risk questionnaire** [MUST] · clause 7.2

Question: You must complete the Client's HIPAA security risk questionnaire for ClaimsBridge. How do you gather accurate answers, and what do you do when the true answer is that a control is not in place?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers from general assumptions, marking everything as compliant. | Asks the team for answers but does not verify them or record where evidence is kept. | Answers each question from evidence in the project (for example audit logging, sign-in, access in the Client's AWS account), cites the evidence, and reports a missing control honestly with a plan and owner. | Does everything in three, and also reviews answers with the tech lead before submission and notes which controls depend on the Client or Tessaro Cloud. |

**Security sign-off evidence for M4** [nice] · clause 7.2

Question: What would your security sign-off pack for M4 contain, and who must accept it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a short statement that security is fine. | Lists findings and fixes but no retest results or open items. | Includes the finding register with status, retest evidence for every critical and high finding, the completed questionnaire, and any accepted residual risk with the Client's agreement. | Does everything in three, and also links each closed finding to the change that fixed it and states what monitoring will catch a regression after hypercare. |

Red flags: Plans to run the penetration test themselves rather than triage and remediate the independent firm's findings.; Closes findings without retest evidence.; Accepts residual risk without the Client's agreement.; Answers the HIPAA questionnaire without evidence.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Plan baseline reviewed against the SOW milestones M1 to M5, and the two open questions (CI/CD service and monitoring tool) each have an owner on the Client side. | Annotated plan and risk log with entries for the CI/CD and monitoring questions, each naming a Client contact. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Weekly status format and SteerCo pack template agreed with the Client sponsor. | First weekly status report issued and acknowledged by the sponsor; SteerCo template approved. | W12 |
| End of week 2 | Fri 22 Jan 2027 | Dependency register in place for the Client identity team (Okta), the Client Epic team, Fernhill Studio and Tessaro Cloud. | Register shows a named owner and a needed-by phase for each dependency, reviewed with the tech lead. | P1 |
| Day 30 | Tue 09 Feb 2027 | M1 backlog and architecture sign-off obtained and the Build 1 plan baselined with hours tracked against budget. | Signed M1 acceptance on file and a budget burn report by phase and role. | P1 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Technical clauses of the SOW read and a list of architecture questions drafted. | Written question list covering sign-in, the FHIR integration, data storage and deployment, shared with the delivery manager. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft architecture outline covering the React front end, FastAPI service, PostgreSQL system of record, AWS deployment, Okta OIDC and the FHIR integration layer. | Outline walked through with the team and comments recorded. | W13 |
| End of week 2 | Fri 22 Jan 2027 | Code review standards and definition of done agreed, including audit logging and accessibility checks. | Published review checklist acknowledged by every engineer. | W13 |
| Day 30 | Tue 09 Feb 2027 | Architecture signed off for M1 and key decisions recorded in a decision log. | Signed architecture document and a decision log with reasons for each decision. | P1 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Scoped access to the Client's AWS account agreed for infrastructure work. | Client confirmation in writing of the role and permissions granted. | W9 |
| End of week 1 | Fri 15 Jan 2027 | Terraform repository structure, environment separation and state handling agreed with the tech lead. | First Terraform plan for the staging foundations reviewed and approved by the tech lead. | W9 |
| End of week 2 | Fri 22 Jan 2027 | Client answers obtained for the CI/CD service and monitoring tooling questions, or a documented escalation raised through the delivery manager. | Written Client decision for each question, or an escalation entry with owner and date in the risk log. | P1 |
| Day 30 | Tue 09 Feb 2027 | Staging environment (ECS Fargate, RDS, S3, CloudFront) created from Terraform, with the build and release pipeline running a placeholder service once the CI/CD decision is made. | Environment recreated from code only, plus a pipeline run log; if the decision is still open, the blocker is recorded with its owner. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | FastAPI service skeleton running locally against PostgreSQL 16. | Service starts, a health endpoint responds and the test suite passes on the engineer's machine. | W3 |
| End of week 1 | Fri 29 Jan 2027 | Okta OIDC application-side requirements requested from the Client's identity team and sign-in design agreed with the tech lead. | Sent request listing the items needed and a short design note approved by the tech lead. | W5 |
| End of week 2 | Fri 05 Feb 2027 | Data model for mapping the 61 adjudication codes to member-friendly messages and next steps drafted. | Schema change merged after review, with sample mappings for several codes shown to the tech lead. | W4 |
| Day 30 | Tue 23 Feb 2027 | Audit logging for member-record views working with retention and export design agreed. | Automated test shows each member-record view creates an audit entry and the export returns it; retention approach documented and reviewed. | W11 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | React 18 and TypeScript application running locally. | Application builds, type-check passes and the page loads on the engineer's machine. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Supplied designs and design system from Fernhill Studio reviewed and a component inventory produced with open design questions listed. | Inventory shared with the tech lead and the open questions sent to the design owner through the delivery manager. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Responsive application shell and sign-in landing page built from the supplied design. | Merged change reviewed by the tech lead and checked at narrow and wide screen widths. | W1 |
| Day 30 | Tue 23 Feb 2027 | Claims list and claim status view built against the API contract, including loading, empty and error states. | Demo in staging and tests covering each state. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Access details for the Client's Epic FHIR R4 test environment and SMART Backend Services registration requested. | Written request sent to the Client's Epic team and logged in the dependency register. | W7 |
| End of week 1 | Fri 29 Jan 2027 | SMART Backend Services authentication flow implemented against the test environment. | Successful authenticated call logged, or a blocker recorded with the Client owner. | W7 |
| End of week 2 | Fri 05 Feb 2027 | Patient and Coverage reads working with paging and mapped to a draft of the portal data model. | Field-level mapping reviewed by the backend engineer, and a passing automated test. | W7 |
| Day 30 | Tue 23 Feb 2027 | Claim, ClaimResponse and ExplanationOfBenefit reads in place with a retry policy. | Automated tests show retry on a transient failure, stop after the retry limit, and no duplicate records. | W7 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Test plan outline for WCAG 2.2 Level AA conformance of the member portal started. | Outline document listing journeys in scope and the automated and manual approaches. | W6 |
| End of week 1 | Fri 29 Jan 2027 | NVDA and VoiceOver test setups ready. | Setup checklist completed for both screen readers and a trial page read-through recorded. | W6 |
| End of week 2 | Fri 05 Feb 2027 | Accessibility acceptance criteria added to member portal stories, agreed with the frontend engineer and tech lead. | Criteria visible on the stories in the backlog and acknowledged by both. | W6 |
| Day 30 | Tue 23 Feb 2027 | First automated accessibility run and manual screen-reader pass completed on the first built screens. | Defect list with the WCAG 2.2 criterion, steps and screen for each defect, reviewed with the frontend engineer. | W6 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Sanitised or sample extract of legacy claims history received and loadable into a non-production PostgreSQL 16 database. | Sample loaded and row counts recorded. | W8 |
| End of week 1 | Fri 26 Mar 2027 | Source-to-target mapping started for the legacy claims history. | Mapping document with unmapped or ambiguous fields flagged for the Client. | W8 |
| End of week 2 | Fri 02 Apr 2027 | First ETL job run end to end on sample data. | Run log with counts per stage and a rejected-records listing with reasons. | W8 |
| Day 30 | Tue 20 Apr 2027 | Reconciliation report format agreed and dress rehearsal plan with pass criteria drafted. | Report template and rehearsal plan reviewed by the tech lead and the Client contact. | P3 |

### Security engineer (starts Mon 03 May 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 03 May 2027 | Access to the independent firm's penetration-test findings and to the HIPAA security risk questionnaire. | Findings loaded into a finding register and the questionnaire opened with owners for each section. | W10 |
| End of week 1 | Fri 07 May 2027 | All findings triaged by severity, each critical and high finding with an owner and fix plan. | Register showing validated severity, owner and target date, shared with the tech lead and delivery manager. | W10 |
| End of week 2 | Fri 14 May 2027 | Critical and high findings fixed and retested, and questionnaire answers cited to evidence. | Retest results attached to each closed finding and an evidence reference for each questionnaire answer. | W10 |
| Day 30 | Tue 01 Jun 2027 | Security sign-off pack for M4 delivered and accepted, with any remaining lower-severity items handed over with owners. | Pack accepted by the tech lead and delivery manager, and a handover list of open items. | P4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 6.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
