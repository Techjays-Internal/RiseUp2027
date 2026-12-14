# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 19:28 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **160 person-weeks** against the SOW estimate of 147.5 (+8.5%).
- Peak: **9.5 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 2 | 1 | 1 | · | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.75 | 1.5 | 1.5 | · | 26 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.5, A.1 |
| QA engineer | mid | · | 1.25 | 1.25 | 1 | 0.5 | 20.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | 0.25 | 1 | · | 3.5 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 7.2, 7.3 |
| **Team FTE** | | **3** | **9** | **9.5** | **7.5** | **5** | **160** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design (supplied by Fernhill Studio) | UX designer | third party owned | 2.6 |
| Epic configuration | Platform admin | client owned | 5.3 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |
| Okta tenant configuration | Platform admin | client owned | 2.5 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should Orbitline use for the build and release pipelines? (blocks: DevOps engineer)
- **Monitoring tooling:** Which monitoring and alerting tool should be set up for hand-over to Tessaro Cloud? (blocks: DevOps engineer)

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18 with TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W2 Provider portal web application** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18 with TypeScript  
  > A responsive web application in the same codebase where providers submit claims
- **W3 Portal API backend service** (Backend engineer, M, P2, P3, P4) · clause 2.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2) · clause 2.4 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Okta OIDC sign-in (application side)** (Integration engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Member and provider sign-in through the Client's existing Okta tenant using OIDC.
- **W6 Epic FHIR R4 integration layer (read and claim post-back with queue and retry)** (Integration engineer, L, P2, P3, P4) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping to the portal data model.
- **W7 Legacy claims history ETL migration (22 million rows)** (Data engineer, L, P3, P5) · clause 6.2 · stack: PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W8 WCAG 2.2 AA accessibility testing and fixes** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA with NVDA and VoiceOver  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT, and fixes failures.
- **W9 Infrastructure as code, CI/CD pipelines and monitoring** (DevOps engineer, M, P1, P2, P3, P4, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W10 Penetration-test remediation and HIPAA security risk questionnaire** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W11 Audit logging with 6-year retention and export** (Security engineer, S, P3) · clause 7.3  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W12 Delivery management, status and SteerCo** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W13 Technical lead: architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone planning and slippage detection** [MUST] · clause 4.1

Question: M3 needs the provider portal feature-complete and the migration dress rehearsal passed by the end of Build 2, while the Epic FHIR integration layer (W6) and the 22-million-row ETL (W7) both run through that phase. How would you build the plan for M1 to M5 and detect slippage early?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic task list with no link to M1-M5 or to W6 and W7, and names no slippage signal. | Maps work to the milestones but treats W6 and W7 as ordinary tasks, or names only a vague signal such as 'regular check-ins'. | Maps work to M1-M5, names W6 and W7 as the critical dependencies for M3, and defines at least two measurable slippage signals (for example, burn against plan or rehearsal readiness) with a named trigger and owner for escalation. | Does everything in three, and also sequences a trial migration run and an integration test before the M3 rehearsal, and states the scope or staffing trade-off offered to the client if a trigger fires. |

**Weekly status and SteerCo reporting** [MUST] · clause 4.1

Question: Describe the weekly status and SteerCo pack you would produce for ClaimsBridge if M2 (member portal in staging) were at risk because Epic FHIR access was delayed. What goes in it and what decision do you ask the SteerCo for?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists status headings only (green/amber/red) with no content for this project and no decision requested. | Includes progress and risks but does not tie them to M2 or the FHIR delay, or states no ask. | Names the M2 risk and its cause, gives the impact on the milestone, lists owner and due date for each mitigation, and asks the SteerCo for a specific decision. | Does everything in three, and also shows the options with cost and schedule impact for each, and says how the next weekly pack will show whether the decision worked. |

**Capacity and budget control** [MUST] · clause 4.1

Question: The staffing plan totals 160 person-weeks against a 147.5 person-week budget (8.5% over) and peaks at 9.5 FTE in Build 2. How do you report this and keep it under control?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not state the variance or says it is acceptable without a reason. | States the variance and that it must be watched but gives no action or threshold. | States the 8.5% variance and the Build 2 peak, names where the hours sit by role, and sets a review point with an action if the variance grows. | Does everything in three, and also quantifies one or two levers (for example, ramp timing of roles that start late) and what each would cost in scope or risk. |

**Planning the hand-over at M5** [nice] · clause 6.3

Question: Infrastructure as code, pipelines and monitoring are handed over at M5. How do you make sure the hand-over is planned from the start and accepted at go-live and hypercare?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions hand-over only as a closing activity with no content. | Lists hand-over documents but sets no owner, no acceptance step or no timing. | Schedules hand-over tasks inside the plan before M5, names the owner of each item, and defines acceptance by the receiving party. | Does everything in three, and also schedules a rehearsal of the hand-over in hypercare and records open items with owners at exit. |

Red flags: Cannot name the five milestones or what each requires.; Reports only 'on track' with no measure behind it.; Treats the staffing plan variance as someone else's problem.; Blames the client without proposing a mitigation or decision request.

### Tech lead

**Architecture for a shared member and provider codebase** [MUST] · clause 4.2

Question: The member portal and provider portal live in the same React 18 and TypeScript codebase and share one FastAPI backend on PostgreSQL 16. What architecture decisions would you take to M1 sign-off and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a generic layered diagram with no decision specific to a shared member/provider codebase. | Names a split (for example, shared components, separate routes) but gives no reason or trade-off. | Makes at least three explicit decisions (for example, module boundaries between member and provider code, API versioning, role-based access), gives the reason and one trade-off for each. | Does everything in three, and also records each decision with its alternatives and says what evidence would make the team revisit it. |

**Code review standard** [MUST] · clause 4.2

Question: You own code review on a regulated health-claims portal. What must a pull request show before you approve it, and what do you block outright?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says reviews check 'quality' with no specific checks. | Lists general checks (tests pass, readable) but nothing about claims data or security. | Lists specific checks including tests for changed behaviour, no member data in logs, and error handling on external calls, and names at least two block conditions. | Does everything in three, and also describes how review load is shared, the turnaround expected, and how recurring review findings turn into team rules. |

**Integration and data design review** [MUST] · clause A.1

Question: The Epic FHIR R4 integration layer (W6) maps Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit to the portal data model. What would you review in that design before it is built?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the mapping or failure behaviour. | Mentions the mapping or retries but not both, and does not say how to check it. | Checks the mapping for each of the five resources, failure behaviour (retry, queue, paging) and who owns each part, and names what would stop the design going ahead. | Does everything in three, and also asks how the same model serves the 22-million-row migration and how mapping changes will be versioned. |

**Audit and security alignment in design** [nice] · clause 7.3

Question: Every member-record view must be logged and kept for 6 years with export. Where in the architecture do you place that, and how do you prevent a developer from bypassing it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Suggests logging 'somewhere' with no placement or control. | Places the logging in one layer but does not address bypass or export. | Places logging at a single enforced point, explains how bypass is prevented (for example, review check or test), and covers export. | Does everything in three, and also covers growth of the log over 6 years and how its integrity is protected. |

Red flags: Proposes architecture without naming a trade-off.; Wants to approve all code personally with no delegation plan.; Ignores audit logging or member data protection as a design concern.; Cannot explain how a design decision is recorded and revisited.

### DevOps engineer

**Terraform for the AWS target** [MUST] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront), Terraform

Question: Using Terraform, how would you structure the infrastructure for ECS Fargate, RDS, S3 and CloudFront in the Client's AWS account, so it can be handed over at M5?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes creating resources by hand or names Terraform with no structure. | Describes Terraform code for the services but with no separation of environments, state handling or hand-over. | Defines modules or layers for the four AWS services, separate environments, remote state with locking, and a hand-over document or runbook. | Does everything in three, and also covers plan review before apply, drift detection, and least-privilege access given the code runs in the Client's account. |

**Tool-neutral CI/CD pipeline design** [MUST] · clause 6.3

Question: The CI/CD service for ClaimsBridge is not yet chosen. Which pipeline stages and gates would you define so they work on any service, and what would you ask the Client to decide?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names only 'build and deploy' with no gates, or assumes a specific service. | Lists stages and gates but does not say what stays portable, or asks no decision question. | Defines stages (build, test, security checks, deploy to staging, promote) with a pass/fail gate for each, keeps pipeline logic outside service-specific syntax where possible, and asks the Client for the service decision and by when. | Does everything in three, and also defines rollback, approvals for production, and how pipeline credentials are scoped. |

**Monitoring and hand-over readiness** [MUST] · clause 6.3

Question: The monitoring and alerting tool is not yet chosen. What would you monitor for ClaimsBridge (Epic FHIR calls, retry queue, API, migration) and what must be in the monitoring hand-over at M5?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'monitor CPU and memory' only. | Names service health signals but none for the FHIR calls, retry queue or migration. | Names signals for each of API errors and latency, FHIR call failures, retry queue depth and database health, with an alert threshold and owner for each, and lists the hand-over items. | Does everything in three, and also separates tool-specific from tool-neutral parts so the choice does not delay setup, and tests alerts before hand-over. |

**AWS data store safeguards** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: RDS holds PostgreSQL 16 as the system of record and takes the migrated history. What backup, restore and access settings do you put in place before the migration dress rehearsal?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'enable backups' with no restore test or access control. | Names backups or encryption but not restore testing or who can access. | Sets backup retention, proves a restore, encrypts storage, and restricts network and user access to named services and roles. | Does everything in three, and also sizes the instance for the load run and plans a snapshot before each rehearsal and cutover. |

Red flags: Assumes or recommends a specific CI/CD or monitoring service before the Client decides.; Builds infrastructure by hand in the Client's account.; Has no plan for hand-over of the code, pipelines and monitoring.; Gives no secrets handling approach.

### Backend engineer

**FastAPI service on PostgreSQL 16** [MUST] · clause 2.3 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: You are building the portal API in Python 3.12 with FastAPI where PostgreSQL 16 is the system of record. How do you structure the service, the data access and the error handling for claims endpoints used by both member and provider portals?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints only, with no structure for data access or errors. | Describes layers but not transactions, validation or error responses. | Describes request validation, a data access layer with transactions, consistent error responses, and separate rules for member and provider access. | Does everything in three, and also covers pagination for large claim lists, idempotency for writes and API versioning. |

**Claims status rules module** [MUST] · clause 2.4 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: A configurable rules module maps 61 internal adjudication codes to member-friendly status messages, with an admin screen. How would you model the rules, handle a code that has no mapping, and control who edits them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the 61 mappings or has no answer for unmapped codes. | Stores mappings in the database but has no fallback for unmapped codes or no edit control. | Stores mappings as data, defines a safe default for an unmapped code and makes it visible, restricts edits to a role and records who changed what. | Does everything in three, and also validates changes before they go live, supports rollback of a rules change, and tests all 61 codes. |

**Running on ECS Fargate and RDS** [MUST] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The API runs on ECS Fargate against RDS. What does the service need to behave correctly there (configuration, health checks, database connections, shutdown)?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats the deployment as someone else's concern. | Mentions a health check or configuration but not database connection limits or shutdown. | Covers environment-based configuration with no secrets in code, a health endpoint, connection pool sizing against RDS limits and clean shutdown on task stop. | Does everything in three, and also covers how tasks scale, startup ordering with migrations, and logs without member data. |

**Querying migrated claims history** [nice] · clause 2.3 · tests PostgreSQL 16

Question: About 22 million legacy claim rows will sit in PostgreSQL 16 beside live data. How do you keep member claim-list queries fast and correct?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the database will 'handle it'. | Suggests indexes without naming the query patterns they serve. | Names the main query patterns, the indexes for each, and checks the plans on realistic data volume. | Does everything in three, and also considers partitioning or archiving and the write cost of the extra indexes. |

Red flags: Cannot explain what happens to an adjudication code with no mapping.; Puts business rules in code with no way to change them.; Logs member data in clear text.; Ignores connection limits and database load.

### Frontend engineer

**Typed React 18 member portal** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: In the React 18 and TypeScript member portal, how do you type and handle claim data from the API so a changed or missing field does not break the claim list?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses loose types or 'any' for API data and does not discuss missing fields. | Defines types for the claim model but trusts the API response without checks. | Defines types for the claim model, validates or narrows the response at the boundary, and shows a defined state for missing or unknown fields. | Does everything in three, and also derives types from a shared API contract and tests the unhappy paths. |

**Provider portal in the same codebase** [MUST] · clause 2.2 · tests React 18 with TypeScript

Question: The provider portal is built in the same codebase as the member portal. How do you share components and keep provider-only features, such as claim submission, from appearing to members?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Copies member screens for the provider portal or has no access separation. | Shares components but relies only on hiding provider links in the UI. | Shares components with clear module boundaries, uses role-based route guards, and relies on the API to enforce access. | Does everything in three, and also covers bundle splitting by audience and tests that a member cannot reach provider routes. |

**Claims status display and failure states** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: Members view claims whose status messages come from the rules module, and data may arrive slowly or fail. How do you design the claim list and detail screens for loading, empty, error and long-text cases?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Designs only the success case. | Handles loading and error with a generic message. | Defines distinct loading, empty, error-with-retry and long-text states, and shows the status message text exactly as the API supplies it. | Does everything in three, and also avoids exposing internal codes or technical detail to the member and covers session expiry mid-use. |

**Responsive behaviour on claim tables** [nice] · clause 2.1 · tests React 18 with TypeScript

Question: Claim lists and provider claim submission forms must be responsive. How do you handle a wide claims table and a long form on a small screen?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the layout will 'shrink'. | Adapts one of the two but leaves the other unusable on a small screen. | Gives a specific small-screen layout for both the table and the form, with the breakpoint approach and keyboard and focus order preserved. | Does everything in three, and also tests at several screen sizes and checks touch target size. |

Red flags: Trusts API data without checks.; Enforces provider access only by hiding UI elements.; Shows internal adjudication codes to members.; Treats screen-reader and keyboard use as a later QA task.

### Integration engineer

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: Walk through how the integration layer authenticates to the Epic FHIR R4 API using SMART Backend Services, including key handling and what happens when a token expires.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a username and password or a static key, or cannot describe the flow. | Describes the signed-assertion token flow in outline but not key storage or expiry handling. | Describes the signed client assertion exchange for an access token, where the private key is stored, token caching and refresh before expiry, and the response to an auth failure. | Does everything in three, and also covers key rotation without downtime and logging that never records tokens. |

**FHIR R4 reads, paging and mapping** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: You read Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit and map them to the portal data model. How do you handle paging, missing or partial data and mapping changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reads the first page only or maps without handling missing fields. | Follows paging but gives no handling for missing data or versioning of mapping. | Follows paging links to completion, defines handling for missing or partial fields per resource, and keeps the mapping in one place with tests. | Does everything in three, and also uses contract tests on recorded samples of each resource and covers a mapping change with live data. |

**Claim post-back with queue and retry** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: Providers submit claims that are posted back to Epic through a queue with retry. How do you prevent duplicate or lost claims when Epic is slow or returns an error?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries immediately in a loop or drops failed claims. | Retries with a delay but has no duplicate protection or failure state. | Persists each claim before sending, uses backoff retry with a limit, prevents duplicates with an idempotency key, and shows a visible failed state with an owner for manual follow-up. | Does everything in three, and also alerts on queue depth and age, and tests the behaviour when Epic is down for an extended period. |

**Okta OIDC sign-in on the application side** [nice] · clause 2.5 · tests Okta OIDC

Question: Members and providers sign in through the Client's existing Okta tenant using OIDC, and the Client's identity team configures Okta. What do you build on the application side, and what do you ask the identity team to provide?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds its own username and password sign-in or cannot describe the OIDC flow. | Describes the redirect sign-in but does not validate the returned tokens or handle session expiry and sign-out. | Describes the OIDC authorization flow, validation of the ID token (issuer, audience, expiry), mapping of the signed-in identity to member or provider access, session expiry and sign-out, and lists what is needed from the identity team. | Does everything in three, and also covers failure cases (denied sign-in, Okta unavailable) with a clear user message and tests the flow against a non-production tenant before staging. |

Red flags: Stores keys or tokens in code or logs.; Retries failed claim posts with no duplicate protection.; Reads only the first page of FHIR results.; Plans to configure Okta or Epic itself instead of asking the Client's teams.

### QA engineer

**WCAG 2.2 AA conformance test plan** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA with NVDA and VoiceOver

Question: You must show WCAG 2.2 Level AA conformance for the member and provider portals before UAT. How do you build the test plan, and which screens and journeys do you cover first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'run an accessibility tool' with no scope, criteria or journeys. | Lists tools and pages but does not tie them to WCAG 2.2 AA criteria or to the key member and provider journeys. | Covers sign-in, claim list, claim detail and provider claim submission, maps checks to WCAG 2.2 AA criteria, combines automated scans with manual checks, and states the pass condition. | Does everything in three, and also covers the criteria new in 2.2 (for example, focus not obscured and target size), and sets a regression check for every build. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA with NVDA and VoiceOver

Question: Describe a manual screen-reader pass of the claim list and the provider claim submission form using NVDA and VoiceOver. What do you listen for and record?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot describe how a screen reader is used or relies only on automated results. | Uses one screen reader or reads the page through but does not check forms, errors or status messages. | Uses both NVDA and VoiceOver, checks heading and landmark order, table and form labels, error announcement and focus order, and records each failure with steps to reproduce. | Does everything in three, and also checks dynamic changes such as loading and retry messages, and records which findings automated tools missed. |

**Failure triage and fix verification** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA with NVDA and VoiceOver

Question: The SOW says Orbitline fixes accessibility failures. How do you log, prioritise and verify a failure, such as an unlabelled field in the claim submission form, so it is closed before UAT?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports failures in a list with no priority or retest. | Logs failures with severity but does not assign an owner or retest the fix. | Logs each failure with criterion, location, steps and severity, assigns an owner, retests the fix with the same tool and screen reader, and records the result. | Does everything in three, and also adds an automated check to stop the same failure returning and reports open failures to the delivery manager with their effect on UAT entry. |

**Accessibility evidence for UAT entry** [nice] · clause 2.7 · tests WCAG 2.2 Level AA with NVDA and VoiceOver

Question: What evidence do you hand to the delivery manager and the Client at the end of the accessibility work so UAT can start?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'a test report' with no content. | Gives a count of passed and failed checks but no scope or open items. | Gives scope covered, tools and screen readers used, results by criterion, and open failures with owner and plan. | Does everything in three, and also states known limitations and what was not tested, with a recommendation on UAT entry. |

Red flags: Relies on automated tools alone.; Tests only one screen reader.; Cannot name a WCAG 2.2 AA criterion.; Reports failures without verifying fixes.

### Data engineer

**ETL design into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: You build the extract-transform-load jobs that map, cleanse and load 22 million legacy claim rows into PostgreSQL 16. How do you design the jobs and handle rows that fail to map or cleanse?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single load with no handling of bad rows. | Describes extract, transform and load steps but sends bad rows nowhere or drops them silently. | Documents the source-to-target mapping, sets cleansing rules, loads in batches, and writes rejected rows to a reviewable store with the reason. | Does everything in three, and also gets the Client to sign off the rules for ambiguous data and measures how many rows each rule changes. |

**Reconciliation of the 22 million rows** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: How do you prove that the 22 million rows loaded into PostgreSQL 16 match the legacy source before the dress rehearsal is passed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'check the row count'. | Compares row counts only. | Compares row counts and totals per defined key fields between source and target, samples records field by field, and reports unexplained differences with a pass threshold. | Does everything in three, and also automates the checks so each run produces a report and compares runs to show drift. |

**Dress rehearsal and cutover** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: M3 requires the migration dress rehearsal to pass, and the final load runs around go-live. How do you plan the rehearsal and the cutover run?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans one run at go-live with no rehearsal. | Plans a rehearsal but has no timing, rollback or success measure. | Runs the rehearsal on a production-sized copy, records duration against the cutover window, defines success criteria and a rollback step, and lists the steps in order with owners. | Does everything in three, and also rehearses a failed run and restart, and agrees the freeze of source changes with the Client. |

**Load performance and safe re-runs** [nice] · clause 6.2 · tests PostgreSQL 16

Question: A load job stops halfway through the 22 million rows. How do you make it safe to restart, and how do you keep the load fast without harming the live database?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Restarts from the beginning and risks duplicate rows. | Restarts from a checkpoint but does not prevent duplicates or consider the live database. | Makes each batch repeatable so a re-run does not duplicate rows, keeps a checkpoint, and sets batch size and timing with a stated effect on live queries. | Does everything in three, and also considers index and constraint handling during the bulk load and measures its effect on the load time. |

Red flags: Drops rows without recording them.; Accepts a row-count match as proof of correctness.; Plans no rehearsal or rollback.; Cannot say who signs off the cleansing rules.

### Security engineer

**Triage of penetration-test findings** [MUST] · clause 7.2

Question: An independent firm engaged by the Client runs the penetration test, and Orbitline must remediate all critical and high findings before M4. How do you triage the report and organise the fixes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Fixes findings in the order they appear with no severity check. | Sorts by severity but names no owners or dates, or ignores disputed findings. | Confirms each finding and its severity, assigns critical and high findings to owners with dates ahead of M4, and sends disputed findings to the testing firm with evidence. | Does everything in three, and also groups findings by root cause, agrees retest with the testing firm, and tracks the medium and low findings for the Client. |

**Verifying remediation before M4** [MUST] · clause 7.2

Question: How do you show the Client and the testing firm that a critical finding is fixed, and what evidence do you keep for the M4 security sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the developer confirmed the fix. | Retests the fix but keeps no record linked to the finding. | Retests each fix using the original steps, records the result against the finding, and keeps a list of closed findings with evidence for sign-off. | Does everything in three, and also adds a regression test for the fix and shows the coverage of critical and high findings in a summary for the SteerCo. |

**HIPAA security risk questionnaire** [MUST] · clause 7.2

Question: The Client requires a HIPAA security risk questionnaire. How do you answer it accurately for ClaimsBridge and keep your answers consistent with what is built?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers 'yes' to controls without checking the system. | Checks some answers with the team but keeps no evidence. | Checks each answer against the system design and configuration, records the evidence source for each, and marks controls that belong to the Client or hosting provider as not ours. | Does everything in three, and also asks the tech lead to review the answers and lists gaps with a remediation plan and owner. |

**Audit log with 6-year retention and export** [MUST] · clause 7.3

Question: Audit logs of every member-record view must be retained for 6 years and exportable for compliance review. What do you log, how do you protect it and how do you test the export?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Logs 'access events' with no fields, retention or export. | Names fields such as user and time but not the member record viewed, protection of the log, or export testing. | Logs who viewed which member record and when, keeps member data out of the log content, prevents edits to logs, sets 6-year retention, and tests an export for a given period and user. | Does everything in three, and also shows that no view path can skip logging, sizes the log growth over 6 years and tests the export at that size. |

Red flags: Treats the penetration test as someone else's job and does not plan remediation.; Marks a finding closed without a retest.; Answers the questionnaire without evidence.; Allows audit logs to be edited or deleted by application users.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Read the SOW and the staffing plan, and meet the client sponsor and the tech lead. | A one-page summary of the five milestones, the open questions on CI/CD and monitoring, and the plan variance, reviewed by the sponsor. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Publish the delivery plan with owners and a weekly status format. | The plan is shared with the team and the client, and the first status report is issued in the agreed format. | W12 |
| End of week 2 | Fri 22 Jan 2027 | Get M1 ready for sign-off and set the SteerCo cadence. | The backlog and architecture are submitted for approval, SteerCo dates are in diaries, and decisions on CI/CD and monitoring are requested from the client with a due date. | P1 |
| Day 30 | Tue 09 Feb 2027 | Run the first full reporting cycle against the plan and budget. | A SteerCo pack that shows burn against the budget, risks with owners, and decisions requested. | W12 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Read the SOW technical clauses and the Epic FHIR appendix, and meet the delivery manager. | A list of technical risks and open questions shared with the delivery manager. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft the architecture decisions for the shared codebase, API and data model. | A decision log with alternatives and trade-offs for each decision, reviewed with the team. | W13 |
| End of week 2 | Fri 22 Jan 2027 | Complete the architecture for M1 sign-off and set the code review rules. | Approved architecture document, a written review checklist, and a repository with review enforced. | P1 |
| Day 30 | Tue 09 Feb 2027 | Review the first pull requests from each role against the standard. | Review records showing checks applied, and a list of changes to the rules based on findings. | W13 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Get access to the Client's AWS account and read the infrastructure and hand-over clauses. | Access confirmed with least-privilege roles, and a list of questions on CI/CD and monitoring sent to the delivery manager. | W9 |
| End of week 1 | Fri 15 Jan 2027 | Create the Terraform structure and remote state for the first environment. | Code in the repository, a reviewed plan output, and the state stored remotely with locking. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Define tool-neutral pipeline stages and gates and the monitoring signal list. | A written stage and gate definition and a signal list with thresholds, shared with the tech lead and the client for their tool decisions. | W9 |
| Day 30 | Tue 09 Feb 2027 | Deploy a first build to the staging environment through the pipeline. | A pipeline run that builds, tests and deploys to staging, with a runbook for the steps. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Set up the local environment and read the portal API and rules module clauses. | The service runs locally against PostgreSQL 16 and the engineer has listed questions for the tech lead. | W3 |
| End of week 1 | Fri 29 Jan 2027 | Deliver the first claims endpoint with validation, error responses and tests. | A merged pull request that passed review, with tests for success and error paths. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Build the data model for the status rules module with an unmapped-code default. | A merged change that stores mappings as data and a test showing an unmapped code returns the default. | W4 |
| Day 30 | Tue 23 Feb 2027 | Run the service on the staging environment with the rules admin screen in progress. | A staging deployment with a health check passing and the first rules edits recorded with user and time. | P2 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Set up the local environment and read the supplied designs and the member portal clause. | The application runs locally and the engineer has listed design questions for the tech lead. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Deliver the sign-in shell and the typed claim list against a mocked API. | A merged pull request with typed claim models and loading, empty and error states shown. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Deliver the claim detail screen with status message display and the responsive layout. | A merged change checked on small and large screens with keyboard navigation working. | W1 |
| Day 30 | Tue 23 Feb 2027 | Connect the member screens to the real API in staging. | A demo of the member claim journey on staging and a list of remaining screens before M2. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Read the Epic FHIR appendix and the Okta clause, and list the access needed from the Client's Epic and identity teams. | A written request for Epic sandbox access, keys and Okta details sent to the delivery manager. | W6 |
| End of week 1 | Fri 29 Jan 2027 | Get the first authenticated call to the Epic FHIR R4 API using SMART Backend Services. | A logged successful token exchange and a read of one resource, with the private key stored outside the code. | W6 |
| End of week 2 | Fri 05 Feb 2027 | Read all five resources with paging and map them to the portal data model. | Mapping tests passing on recorded samples of each resource and a note of missing-field handling. | W6 |
| Day 30 | Tue 23 Feb 2027 | Complete the Okta OIDC sign-in on the application side in a non-production setting. | A demo of sign-in, session expiry and sign-out, with token validation tested. | W5 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Read the accessibility clause and the designs, and agree the toolset with the tech lead. | A written list of tools and the two screen readers to be used, and a list of environments needed. | W8 |
| End of week 1 | Fri 29 Jan 2027 | Write the WCAG 2.2 AA test plan covering the key member and provider journeys. | A plan reviewed by the tech lead that maps each journey to the criteria and the pass condition. | W8 |
| End of week 2 | Fri 05 Feb 2027 | Run the first automated scan and the first manual NVDA and VoiceOver pass on the available screens. | A log of failures with criterion, steps and severity, and results shared with the frontend engineer. | W8 |
| Day 30 | Tue 23 Feb 2027 | Set a regression check and a repeatable reporting format for each build. | An automated scan running on the build and a report showing open and closed failures. | P2 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Get access to the legacy source and the PostgreSQL 16 target, and read the migration clause. | Access confirmed in non-production and a list of data questions for the Client. | W7 |
| End of week 1 | Fri 26 Mar 2027 | Profile the legacy data and draft the source-to-target mapping and cleansing rules. | A mapping document and a profile report that show null, duplicate and malformed values, shared with the tech lead. | W7 |
| End of week 2 | Fri 02 Apr 2027 | Run the first load of a sample with rejected-row capture and a reconciliation report. | A load run report with row counts, rejected rows with reasons, and reconciliation results. | W7 |
| Day 30 | Tue 20 Apr 2027 | Run a full-volume trial load and measure its duration. | A trial run report with duration against the cutover window, unexplained differences, and a plan for the dress rehearsal. | P3 |

### Security engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Read the security clauses, the architecture and the audit requirement, and meet the tech lead. | A list of security questions and assumptions shared with the tech lead. | W11 |
| End of week 1 | Fri 26 Mar 2027 | Review how member-record views are served and agree where audit logging is enforced. | A written design note that names the enforced point, the fields logged, and the retention and export approach, accepted by the tech lead. | W11 |
| End of week 2 | Fri 02 Apr 2027 | Start the HIPAA security risk questionnaire with an evidence source for each answer. | A draft questionnaire with evidence references and a list of controls owned by the Client or hosting provider. | W10 |
| Day 30 | Tue 20 Apr 2027 | Test the audit log and export and prepare the findings triage process for the penetration test. | An export test for a given user and period passes, and a triage template with severity rules and owners is agreed with the delivery manager. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 7.5 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
