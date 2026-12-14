# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 19:27 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **167.5 person-weeks** against the SOW estimate of 147.5 (+13.6%).
- **Budget flag:** Plan is 13.6% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **11 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | 1 | · | 1 | 18 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 2.5 | 2.25 | 1 | · | 35.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5, 7.3 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | 1.5 | · | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1 |
| QA engineer | mid | · | 1.25 | 1.75 | 1 | 0.5 | 23.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | · | 0.25 | · | 0.5 | Mon 03 May 2027 | Mon 12 Apr 2027 | 7.2 |
| **Team FTE** | | **3** | **9.25** | **11** | **5.75** | **5** | **167.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design and design system (supplied by Fernhill Studio) | UX designer | client owned | 2.6 |
| Okta configuration (Client identity team) | Platform admin | client owned | 2.5 |
| Epic configuration | Integration engineer | client owned | 5.3 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | later phase | 6.5 |
| Explanation-of-benefits PDF generation (Client's document service) | Backend engineer | client owned | A.3 |
| Independent penetration test | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare (Tessaro Cloud) | DevOps engineer | third party owned | 6.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service or tool should the pipelines be built on (the SOW names CI/CD pipelines but no product)? (blocks: DevOps engineer)
- **Monitoring tool:** Which monitoring and alerting tooling is required (the SOW names monitoring but no product), and what will Tessaro Cloud operate after handover? (blocks: DevOps engineer)
- **Epic environments:** Which Epic non-production environment and FHIR credentials will be available, and when, given the expected payload variance between Epic environments? (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18, TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in
- **W2 Provider portal web application** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > A responsive web application in the same codebase where providers submit claims
- **W3 Portal API backend** (Backend engineer, M, P2, P3, P4) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin mapping** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes
- **W5 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Member and provider sign-in through the Client's existing Okta tenant using OIDC.
- **W6 Audit logging, 6-year retention and export** (Backend engineer, S, P2, P3) · clause 7.3 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years
- **W7 Epic FHIR integration layer (read and write-back with retry queue)** (Integration engineer, L, P2, P3, P4) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication
- **W8 Legacy claims history ETL and migration** (Data engineer, L, P3, P5) · clause 6.2 · stack: AS/400 fixed-width export files, PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W9 Infrastructure as code, CI/CD and monitoring** (DevOps engineer, M, P1, P2, P3, P5) · clause 6.3 · stack: Terraform, CI/CD pipelines, monitoring, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W10 WCAG 2.2 AA accessibility testing** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen-reader testing  
  > Orbitline tests conformance with automated tools and manual screen-reader passes
- **W11 Pen-test remediation and HIPAA security questionnaire** (Security engineer, S, P4) · clause 7.2 · stack: HIPAA / Business Associate Agreement  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W12 Delivery management** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W13 Technical leadership** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Budget variance handling before kickoff** [MUST] · clause 4.1

Question: The ClaimsBridge staffing plan comes out at 167.5 person-weeks against a 147.5 person-week SOW estimate, 13.6% over, and peaks at 11.0 FTE in Build 2. What do you do before kickoff, and who do you take it to?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overrun silently or cutting QA or review time without telling the client. | Says the overrun must be raised but gives no options or numbers, or names only one option. | Names both options (trim scope or raise a change request), quantifies the 20 person-week gap, and says it goes to the client sponsor in writing before kickoff. | Does everything in three, and also points to where the load sits (Build 2 peak and the L workstreams), proposes a specific trade-off per phase, and states which milestone dates would move under each option. |

**Milestone plan and weekly status** [MUST] · clause 4.1

Question: Walk me through how you would run weekly status and the SteerCo pack across M1 to M5 for ClaimsBridge. What goes on the page, and what triggers an escalation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic status report with no link to the M1-M5 milestones and no escalation rule. | Links status to milestones but gives no escalation trigger or owner for actions. | Reports against each milestone (M1 to M5), shows RAG status with owners and dates for actions, and states a concrete escalation trigger such as a milestone at risk. | Does everything in three, and also shows a forecast against the budget in person-weeks and lists decisions needed from the client at the next SteerCo. |

**Managing client-owned dependencies** [MUST] · clause 4.1

Question: The Epic non-production environment and FHIR credentials have no confirmed date, Epic configuration belongs to the client's Epic team, and the Okta tenant is configured by the client's identity team. How do you plan around these, and what do you put in front of the SteerCo?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the dependencies will arrive on time and does not log them. | Logs the dependencies but has no owner, due date or fallback. | Logs each dependency with a client owner and a need-by date tied to the phase that needs it, and states what slips if it is late. | Does everything in three, and also proposes a fallback that lets work continue, and agrees a latest-acceptable date with the client after which the milestone date is re-baselined. |

**Go-live and hypercare readiness** [nice] · clause 4.1

Question: M5 is go-live and hypercare exit, and the infrastructure, pipelines and monitoring are handed over at M5. What does your readiness checklist look like, and who signs off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a checklist with no owners and no mention of the handover or the hypercare exit. | Lists go-live tasks but omits either the handover or the hypercare exit criteria. | Lists go-live, handover of infrastructure code, pipelines and monitoring, and hypercare exit criteria, each with an owner and a named sign-off. | Does everything in three, and also defines how hypercare defects are triaged and what evidence is needed to exit hypercare. |

Red flags: Treats the 13.6% budget overrun as something to hide or absorb quietly; Cannot name the five milestones or what each one requires; Reports status as percentage complete with no evidence; Takes ownership of client-owned Epic or Okta configuration instead of escalating it

### Tech lead

**Architecture decisions for M1 sign-off** [MUST] · clause 4.2

Question: For M1 you must get the architecture signed off: React 18 and TypeScript front end, a Python 3.12 FastAPI service on PostgreSQL 16 as system of record, deployed on ECS Fargate in the client's AWS account, with Okta OIDC sign-in. Which decisions do you record, and what do you leave open?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the stack as a list of components with no decisions or reasons. | Records decisions but without alternatives or consequences, or ignores the client's AWS account constraint. | Records each decision with the reason and consequence, shows where the Epic integration, ETL and audit logging sit, and states the client's AWS account and Okta tenant as constraints. | Does everything in three, and also flags the decisions that are expensive to reverse and the ones still waiting on client input, with an owner and date for each. |

**Code review standard** [MUST] · clause 7.3

Question: A pull request adds the audit record for every member-record view, which must be retained for 6 years. What do you check in review, and what makes you block the merge?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reviews only style and naming, and approves if tests pass. | Checks that a record is written but not whether every view path is covered or what is stored. | Checks that every code path that reads a member record writes an audit entry, that the entry identifies who viewed what and when, that the write cannot be skipped on error, and that retention is not set below 6 years. | Does everything in three, and also checks that the audit data holds no more PHI than needed, that export is covered by a test, and asks for evidence from a failing-path test. |

**Epic integration risk ownership** [MUST] · clause A.1

Question: Orbitline owns the Epic FHIR integration layer, and payloads are expected to differ between Epic environments. How do you structure the design and the review so that this does not surface for the first time in UAT?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to test against whichever Epic environment is available and fix differences later. | Acknowledges the variance but has no design response beyond more testing. | Separates Epic payload handling from portal data model mapping, requires recorded sample payloads per environment, and makes mapping tests part of review. | Does everything in three, and also sets a schedule to run the integration layer against each Epic environment before M3 and escalates a missing environment as a milestone risk. |

**Migration readiness judgement** [nice] · clause 6.2

Question: M3 includes the migration dress rehearsal passing for the AS/400 claims history load into PostgreSQL. What evidence would you require before you say the rehearsal has passed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts the load finishing without errors as proof. | Asks for row counts but nothing else, or does not say what counts as passed. | Requires source-to-target record counts and field-level checks on a sample, a list of rejected records with reasons, and a repeatable run. | Does everything in three, and also requires timing against the cutover window and a tested rollback or re-run, and has the result reviewed by someone other than the author. |

Red flags: Makes architecture decisions without recording them; Approves pull requests without reading the diff; Dismisses payload differences between Epic environments as a test-time detail; Does not treat client-owned configuration as a dependency to be managed

### DevOps engineer

**Terraform for the client's AWS account** [MUST] · clause 6.3 · tests Terraform, CI/CD pipelines, monitoring, AWS (ECS Fargate, RDS, S3, CloudFront)

Question: You are asked to define the ClaimsBridge infrastructure in Terraform inside the client's own AWS account: ECS Fargate services, RDS, S3 and CloudFront. How do you structure the code, state and environments, and how do you stop drift?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes creating the resources by hand in the console and exporting them later. | Uses Terraform but with one flat configuration, local state, or no separation between environments. | Separates environments, uses shared remote state with locking, covers ECS Fargate, RDS, S3 and CloudFront, and says changes go through review and plan output. | Does everything in three, and also describes drift detection, how secrets are kept out of code, and how the client could apply the code after handover. |

**Pipeline design independent of product choice** [MUST] · clause 6.3 · tests Terraform, CI/CD pipelines, monitoring

Question: The SOW calls for CI/CD pipelines but the pipeline product has not been chosen. Without naming a product, describe the stages you need for the member portal and the API to reach staging for M2, and how you would roll back a bad release.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes only a build step or only a manual deployment. | Lists build, test and deploy but gives no promotion gate or rollback method. | Lists build, test, security checks and deploy, with promotion from non-production to staging gated on test results, and a stated rollback to the last good version. | Does everything in three, and also names what must be decided before the product is chosen (for example where secrets and approvals live) and shows how the design can move between products. |

**Monitoring and alerting design** [nice] · clause 6.3 · tests Terraform, CI/CD pipelines, monitoring

Question: The monitoring product is not yet decided. What signals and alerts do you need for ClaimsBridge during hypercare, and how do you decide which ones page someone?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names only server CPU and memory. | Names application and database health signals but no alert thresholds or owners. | Names user-facing signals (sign-in failures, API errors and latency), the database, and the Epic integration retry backlog, and gives paging rules tied to member impact. | Does everything in three, and also defines who acts on each alert after handover, and tests the alerts before go-live. |

**Least privilege and PHI protection in AWS** [nice] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The data in RDS and S3 includes member claims under a Business Associate Agreement. What controls do you put in the infrastructure code?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the data is protected by the AWS account being private. | Mentions encryption but not access scope, network exposure or logging. | Specifies encryption at rest for RDS and S3, least-privilege roles per service, no public access to the database and storage, and access logging. | Does everything in three, and also describes how a change to these controls is reviewed and how a violation would be detected. |

Red flags: Cannot explain what Terraform state is or why it needs locking; Commits secrets to repositories or pipeline definitions; Chooses a pipeline or monitoring product without recognising that it is an open client decision; Treats production deployment as a manual step with no rollback

### Backend engineer

**FastAPI service on PostgreSQL 16 as system of record** [MUST] · clause 2.3 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: You are building the ClaimsBridge portal API in Python 3.12 with FastAPI, with PostgreSQL 16 as the system of record. How do you design the schema changes, transaction boundaries and endpoint validation for the member claims-status endpoint?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints without validation or any schema change process. | Describes validation or migrations but not transaction boundaries, or ignores that PostgreSQL holds the authoritative data. | Defines request and response models, versioned schema migrations, transactions around multi-table writes, and indexes for the claim lookup. | Does everything in three, and also explains how the service behaves when Epic data and PostgreSQL data differ, and how migrations are rolled out without downtime. |

**Configurable claims status rules** [MUST] · clause 2.4 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: The rules module must map the client's 61 internal adjudication codes to portal statuses and be configurable through an admin mapping. How do you model this, and how do you handle a code that has no mapping?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the mapping in a conditional block. | Stores the mapping in a table but has no behaviour for unmapped codes or change history. | Stores mappings in PostgreSQL with admin edit, defines a safe default for an unmapped code, and tests every one of the 61 codes. | Does everything in three, and also records who changed a mapping and when, validates a mapping before it takes effect, and alerts on unmapped codes arriving in live data. |

**Okta OIDC sign-in on the application side** [MUST] · clause 2.5 · tests Okta OIDC

Question: Members and providers sign in through the client's existing Okta tenant using OIDC, and the client's identity team configures Okta. What must your service validate, and how do you separate member and provider access?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Trusts the user identifier sent by the browser. | Validates the token signature but not issuer, audience or expiry, or does not separate the two user types. | Validates signature, issuer, audience, expiry and nonce, maps the identity to a member or provider record, and enforces access by type on every endpoint. | Does everything in three, and also lists the exact settings to request from the client's identity team and describes behaviour on a failed or expired session. |

**Audit logging with 6-year retention and export** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Audit logs of every member-record view must be retained for 6 years and be exportable. How do you capture them, store them, and make them hard to alter?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Writes to the application log file. | Stores audit rows in PostgreSQL but without a defined content, retention rule or export. | Writes an audit row for every member-record view with user, record, time and action, retains it for at least 6 years, and provides an export. | Does everything in three, and also protects the rows from update or delete, plans the table growth over 6 years (for example partitioning), and tests that no view path is missed. |

**Running the service on ECS Fargate** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: Your FastAPI service will run on ECS Fargate and connect to RDS in the client's AWS account. What does the service need to behave well as a container there?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it runs the same as on a laptop. | Mentions environment variables but not health checks, shutdown or connection handling. | Provides a health endpoint, takes configuration and secrets from the environment, handles graceful shutdown, and limits database connections per container. | Does everything in three, and also sets a log format that carries a request identifier and explains how to scale tasks without exhausting RDS connections. |

Red flags: Hard-codes adjudication code mappings or secrets; Does not validate Okta tokens beyond signature; Cannot say what is logged when a member record is viewed; Proposes storing PHI in application log files

### Frontend engineer

**Member portal in React 18 and TypeScript** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: Members sign in and see claim status in the portal you build in React 18 and TypeScript, from designs supplied by the client's design studio. How do you structure the claim status screen, type the API data, and handle loading and error states?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes components with no data typing or error handling. | Types the data or handles errors, but not both, or ignores the supplied designs. | Types the API responses, covers loading, empty and error states, handles an expired session, and matches the supplied designs. | Does everything in three, and also describes how the types stay in step with the backend contract and how a status unknown to the portal is displayed. |

**Provider claim submission with the CMS-1500 data set** [MUST] · clause 2.2 · tests React 18, TypeScript, CMS-1500 data set

Question: Providers submit claims using the CMS-1500 data set, attach documents and track adjudication status. How do you build the submission form so that errors are caught before submit and a half-finished claim is not lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds a single long form validated only on the server. | Validates on the client but does not map to CMS-1500 fields, or has no handling for an interrupted session. | Breaks the form into sections matching CMS-1500 fields, validates each field on the client and server, shows errors by field, and keeps a draft through a session timeout. | Does everything in three, and also handles document attachment failures separately from claim data and describes how the form is tested against sample claims. |

**One codebase for member and provider portals** [nice] · clause 2.2 · tests React 18, TypeScript

Question: The provider portal is built in the same codebase as the member portal, and the member portal reaches feature-complete first. How do you organise the code so provider work does not break the M2 member portal?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Copies member code into provider screens. | Shares some components but has no boundary for routes, permissions or tests. | Separates shared components from member and provider modules, routes by user type, and runs member regression tests on every change. | Does everything in three, and also controls bundle size per user type and states how a shared component change is reviewed. |

**Accessible components** [nice] · clause 2.1

Question: The member portal must conform to WCAG 2.2 Level AA and will have manual screen-reader passes before UAT. How do you build a claims table with filters and a sign-in form so they pass?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says accessibility will be fixed after QA reports issues. | Mentions labels and alternative text but not keyboard operation or focus handling. | Uses native semantic elements, makes every control keyboard-operable with visible focus, announces filter results and errors, and checks contrast. | Does everything in three, and also names WCAG 2.2 criteria that apply (for example target size or focus not obscured), and checks the work with the keyboard and a screen reader before handing to QA. |

Red flags: Treats accessibility as a QA-only task; Ignores supplied designs and redesigns screens; Uses untyped data from the API; Cannot say which fields CMS-1500 claims need

### Integration engineer

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: Orbitline builds and owns the Epic integration layer, including SMART Backend Services authentication. Walk me through how the service gets and renews access, and what happens when a token request fails.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it will store a username and password for Epic. | Describes obtaining a token but not how the service proves its identity, or does not handle expiry. | Describes the service authenticating with a signed assertion using a registered key, requests scoped access, caches tokens until expiry, and retries a failed request with limits. | Does everything in three, and also covers key rotation, differing credentials per Epic environment, and what the portal shows when Epic is unreachable. |

**FHIR R4 resource reading and mapping** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: You read Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit from the Epic FHIR R4 API and map them to the portal data model. How do you handle paging, missing fields and differences between environments?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reads the first page of results and assumes fields are always present. | Follows paging but has no plan for missing fields or environment differences. | Follows paging to the end, defines a mapping per resource with explicit handling of absent fields, and keeps sample payloads from each environment as tests. | Does everything in three, and also logs unmapped or unexpected elements without PHI, and explains how a payload change is detected before it reaches members. |

**Write-back with retry queue** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: The integration layer also writes back to Epic through a retry queue. How do you design it so that a claim is never sent twice or silently lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries immediately in a loop until it works. | Uses a queue with retries but cannot prevent duplicates or has no limit. | Gives each write a stable idempotency key, uses backoff with a maximum, moves exhausted items to a visible failed state, and records the outcome. | Does everything in three, and also describes manual reprocessing, an alert on queue age, and how ordering is kept for the same claim. |

**Working with unconfirmed Epic access** [nice] · clause A.1 · tests Epic FHIR R4 API

Question: The Epic non-production environment and credentials have no confirmed date and the client's Epic team owns all Epic configuration. How do you make progress and what do you ask them for?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits until access is granted. | Builds against assumptions without recording them or asking for specifics. | Builds against recorded sample payloads and a stub, lists the specific access, resources and scopes needed, and gives the client team a need-by date. | Does everything in three, and also defines tests that confirm the stub matches the real environment once access arrives. |

Red flags: Proposes configuring Epic directly rather than requesting it from the client's Epic team; Retries writes without idempotency; Logs PHI in integration traces; Assumes all Epic environments return identical payloads

### QA engineer

**WCAG 2.2 Level AA criteria** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. For the Okta sign-in page and the claims-status table with filters, which success criteria do you test and how do you decide a page fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it will check that the page looks accessible. | Names general topics (contrast, alt text) but not specific success criteria or pass rules. | Names specific criteria (for example keyboard operation, focus visibility, contrast, error identification, and the new 2.2 criteria such as target size or accessible authentication), and states a fail rule for each. | Does everything in three, and also maps criteria to the actual screens, notes which ones are new in 2.2, and records the result per criterion for the UAT exit. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen-reader testing

Question: You must run manual screen-reader passes with NVDA and VoiceOver before UAT. How do you plan them, what do you do in a pass, and how do you report differences between the two?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a screen reader will be turned on and the page read through. | Names both readers but has no script, or tests only one journey. | Writes scripts for the main journeys (sign in, view claims, filter, open a claim), runs them on both readers, and records each failure with the reader and the steps. | Does everything in three, and also separates a portal defect from a reader quirk, retests fixes on both readers, and keeps the scripts as a regression set. |

**Automated plus manual test strategy** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA, NVDA and VoiceOver screen-reader testing

Question: Orbitline tests conformance with automated tools and manual screen-reader passes before UAT. What does each catch, what does neither catch, and how do you sequence them across Build 2 and UAT and hardening?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says automated tools cover everything and manual testing is optional. | Says both are needed but cannot say what automated tools miss. | States that automated tools catch a subset (such as missing labels or contrast), that manual passes catch reading order, focus and meaning, and schedules both before UAT. | Does everything in three, and also runs automated checks on every build, scopes manual effort by risk, and states what evidence goes into the UAT exit. |

**Defect handling to UAT exit** [nice] · clause 2.7

Question: At M4, UAT exit is needed. How do you report accessibility defects so developers can fix them quickly, and how do you decide whether remaining ones block exit?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports defects with a screenshot only. | Reports the page and the problem but no criterion, severity or steps. | Reports each defect with the criterion, steps, expected result and severity, and states that any Level AA failure on a core journey blocks exit. | Does everything in three, and also tracks defects by criterion to show trends and proposes the retest plan with dates. |

Red flags: Cannot name any WCAG 2.2 criterion; Plans only automated checking; Tests with a single screen reader; Reports accessibility defects with no steps to reproduce

### Data engineer

**Reading AS/400 fixed-width exports** [MUST] · clause 6.2 · tests AS/400 fixed-width export files

Question: The legacy claims history arrives as fixed-width export files from the client's AS/400 claims system. How do you read them reliably, and what do you do with a record that does not fit the layout?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Splits lines on spaces or commas. | Uses field positions but has no check on record length, encoding or numeric and date formats. | Drives parsing from a documented layout with offsets and lengths, checks record length, character encoding and date and signed-number formats, and writes bad records to a reject file with the reason. | Does everything in three, and also checks header and trailer control counts, reports reject rates per file, and gets layout changes confirmed in writing by the client. |

**Cleanse, map and load into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: The ETL jobs map, cleanse and load this history into PostgreSQL. How do you design the load so it can be re-run safely and so that you can prove nothing was lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Loads rows directly into the production tables with no checks. | Loads through staging tables but cannot be re-run safely or lacks reconciliation. | Loads into staging, applies documented mapping and cleansing rules, makes the load repeatable without duplicates, and reconciles source and target counts and key totals. | Does everything in three, and also samples field-level comparisons, records the lineage of each loaded row to its source file and line, and reports reconciliation in a form the client can sign. |

**Dress rehearsal and cutover** [MUST] · clause 6.2 · tests AS/400 fixed-width export files, PostgreSQL 16

Question: M3 requires the migration dress rehearsal to pass, and the final load happens during go-live and hypercare. What do you run in the rehearsal, what counts as a pass, and what is your plan if the final load fails halfway?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs a small test file and calls it a rehearsal. | Runs a full-size load but has no pass criteria or recovery plan. | Runs the full volume, defines pass criteria (counts, rejects within an agreed limit, time within the window), and has a documented rerun or rollback step. | Does everything in three, and also rehearses more than once, records timings for each stage, and has the client confirm the pass criteria before the rehearsal. |

**Protecting PHI in migration work** [nice] · clause 6.2

Question: Claims history files contain member information. Where do the files sit during the work, who can see them, and what do you remove from the logs and reject files?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Copies files to a laptop for convenience. | Says files are kept safe but does not say where, who has access or what is logged. | Keeps files only in the approved environment in the client's account, limits access to named people, and keeps member data out of logs and reject-file messages. | Does everything in three, and also deletes working copies at the end of each stage with a recorded confirmation. |

Red flags: Parses fixed-width files by delimiter; Has no reconciliation between source and target; Copies production-like claims data to personal machines; Cannot explain how a failed load is re-run

### Security engineer

**HIPAA and Business Associate Agreement duties** [MUST] · clause 7.1 · tests HIPAA / Business Associate Agreement

Question: Orbitline works under the Business Associate Agreement signed with the MSA. During hardening, a finding shows that a member's claim data could be read by another signed-in member. What do you do first, who do you tell, and what do you check in the agreement?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Fixes the issue quietly and moves on. | Escalates internally but does not mention the client or the agreement's notification terms. | Contains the issue, notifies the delivery manager and tech lead, checks the signed agreement for notification duties and timelines, and records what data could have been exposed. | Does everything in three, and also checks audit logs for actual access, drafts the client notification, and identifies the control that failed to prevent a recurrence. |

**Triage and remediation of critical and high findings** [MUST] · clause 7.2 · tests HIPAA / Business Associate Agreement

Question: The client's independent firm reports its penetration test findings, and Orbitline must remediate all critical and high findings before M4. How do you triage them, assign them, and prove closure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists findings and sends them to the team with no priorities. | Ranks findings by the firm's severity but has no owners, deadlines or evidence of closure. | Confirms each finding's severity and exploitability in the portal context, assigns an owner and date before M4, and closes each only after a retest or the tester's confirmation. | Does everything in three, and also groups findings by root cause, proposes fixes for the whole class, and records any accepted lower-severity risks with client agreement. |

**HIPAA security questionnaire** [nice] · clause 7.2 · tests HIPAA / Business Associate Agreement

Question: You must complete the HIPAA security questionnaire for ClaimsBridge. How do you make sure each answer is true and can be shown with evidence?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers yes to every question to move quickly. | Answers from memory without checking the system or the team. | Checks each answer against the system, configuration or a named person, attaches evidence such as audit logging and access controls, and marks gaps honestly. | Does everything in three, and also lists remediation actions for each gap with owners and dates and has the tech lead review the answers before submission. |

Red flags: Gives a yes to questionnaire items without evidence; Treats the pen test report as something to argue away; Does not know what the Business Associate Agreement requires of Orbitline; Closes findings without retest

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW, the staffing plan and the milestone list for M1 to M5, and has access to the plan and reporting tools. | Written one-page summary of scope, milestones and exclusions confirmed by the tech lead. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Has raised the 13.6% budget overrun (167.5 against 147.5 person-weeks) with the client sponsor with options. | Sent note listing the trim-scope and change-request options with the person-week effect of each, and the sponsor's reply. | W12 |
| End of week 2 | Fri 22 Jan 2027 | Open questions on the CI/CD service, the monitoring tool and the Epic environments are logged with a client owner and a need-by date each. | Decision log showing three items, each with an owner and a date, reviewed with the client. | P1 |
| Day 30 | Tue 09 Feb 2027 | Weekly status and the first SteerCo pack are running against the milestones. | Two consecutive weekly status reports and one SteerCo pack showing RAG status, dependencies and a budget forecast. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has access to the repository, the client's AWS account requests are raised, and has read the SOW technical sections. | Access confirmation list and a written list of architecture questions for the client. | P1 |
| End of week 1 | Fri 15 Jan 2027 | First architecture decision records drafted for the front end, API, data, hosting and sign-in. | Decision records in the repository, each with the reason, alternatives and consequences. | W13 |
| End of week 2 | Fri 22 Jan 2027 | Architecture and backlog presented for M1 sign-off. | Signed M1 acceptance from the client. | P1 |
| Day 30 | Tue 09 Feb 2027 | Review standard is in use and the first build-phase changes have been reviewed against it. | Review checklist in the repository and at least ten pull requests reviewed with recorded comments. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has access requested to the client's AWS account and has read the hosting and handover sections of the SOW. | Access request ticket and a written list of environments needed. | W9 |
| End of week 1 | Fri 15 Jan 2027 | Terraform structure agreed with the tech lead, with separate environments and remote state with locking. | Reviewed Terraform repository layout, and a plan output for a first non-production network. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Open questions on the CI/CD service and the monitoring tool are written up with options and recommendations. | Decision note delivered to the delivery manager with a client owner assigned for each question. | P1 |
| Day 30 | Tue 09 Feb 2027 | A pipeline stage set builds, tests and deploys a first service to a non-production environment, with a rollback step proven. | Recorded pipeline run to non-production and a recorded rollback run. | W9 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has repository access, a working local environment, and has read the BAA and PHI handling rules. | Local FastAPI service starts against local PostgreSQL 16 and signed acknowledgement of PHI rules. | W3 |
| End of week 1 | Fri 29 Jan 2027 | First API endpoint with request validation and a schema migration is merged. | Merged pull request with tests passing and the tech lead's review. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Okta OIDC sign-in validated in a non-production environment, and the list of settings needed from the client's identity team sent. | Demonstrated sign-in with token validation tests, and the request sent to the client. | W5 |
| Day 30 | Tue 23 Feb 2027 | Audit write for member-record views and the first slice of the 61-code status mapping are working. | Tests showing an audit row per view path, and a mapping test covering the codes delivered so far. | W6 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has repository access, the supplied designs, and a running local React 18 and TypeScript app. | Local app runs and the designs are linked from the backlog. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Portal shell with routing for member and provider areas is merged, with typed API client scaffolding. | Merged pull request reviewed by the tech lead. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Sign-in route and first claim status screen are working against a stub of the API. | Demo of the screen with loading, empty and error states and keyboard navigation. | W1 |
| Day 30 | Tue 23 Feb 2027 | Member claim status flow is running in staging against the real API. | Demo in staging accepted by the product owner and no open critical defects on that flow. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the integration appendix and the list of FHIR resources, and has a list of access needs for Epic. | Written list of Epic environment, credential and scope requests. | W7 |
| End of week 1 | Fri 29 Jan 2027 | Epic access questions are sent to the client's Epic team with a need-by date, and a stub built from recorded sample payloads is in place. | Sent request and a working stub returning sample payloads for the five resources. | W7 |
| End of week 2 | Fri 05 Feb 2027 | SMART Backend Services authentication design is reviewed with the tech lead. | Design note covering key management, token caching, expiry and failure behaviour, with the tech lead's approval. | W7 |
| Day 30 | Tue 23 Feb 2027 | First resource reads with paging and mapping work, and the retry queue design is agreed. | Mapped Patient and Coverage reads passing tests, and the retry queue design note with its idempotency approach reviewed. | P2 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has the supplied designs and the member portal build in a test environment, and has read the accessibility requirement. | Access confirmed and the WCAG 2.2 Level AA requirement linked in the test plan. | W10 |
| End of week 1 | Fri 29 Jan 2027 | Success criteria checklist for the member portal screens is drafted. | Checklist mapping each criterion to a screen and a pass or fail rule, reviewed by the tech lead. | W10 |
| End of week 2 | Fri 05 Feb 2027 | NVDA and VoiceOver test setups are ready, and the first built screen has a baseline pass. | Recorded baseline results for both screen readers and logged defects with steps. | W10 |
| Day 30 | Tue 23 Feb 2027 | Automated accessibility checks run on every member portal build, with manual scripts for sign-in and claim status. | Build results showing automated checks and an executed manual script run on both readers. | P2 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Has a sample AS/400 fixed-width export and its layout documentation, and the rules for handling PHI. | Files in the approved location and signed acknowledgement of the PHI rules. | W8 |
| End of week 1 | Fri 26 Mar 2027 | Parser reads the sample file against the layout and rejects bad records with reasons. | Run output showing record counts matching the file's control totals, and a reject file. | W8 |
| End of week 2 | Fri 02 Apr 2027 | Mapping specification to PostgreSQL 16 tables is agreed. | Mapping document reviewed and approved by the tech lead and the client's data owner. | W8 |
| Day 30 | Tue 20 Apr 2027 | Trial load into a non-production PostgreSQL 16 with a reconciliation report. | Reconciliation report showing source and target counts and key totals, and a successful re-run with no duplicates. | P3 |

### Security engineer (starts Mon 03 May 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 03 May 2027 | Has read the BAA, the security clauses of the SOW and the current state of audit logging and sign-in. | Written list of obligations and open security questions sent to the tech lead. | W11 |
| End of week 1 | Fri 07 May 2027 | Pen-test findings received from the client are triaged by severity and exploitability. | Triage table with severity, owner and target date for every critical and high finding. | W11 |
| End of week 2 | Fri 14 May 2027 | HIPAA security questionnaire draft completed with evidence for each answer. | Draft questionnaire with evidence references and a list of gaps and actions, reviewed by the tech lead. | W11 |
| Day 30 | Tue 01 Jun 2027 | All critical and high findings are closed with evidence, ready for the M4 security sign-off. | Closure list showing a retest result or tester confirmation for each critical and high finding. | P4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 9.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
