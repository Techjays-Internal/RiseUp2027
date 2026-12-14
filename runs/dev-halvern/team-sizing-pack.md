# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:21 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **196 person-weeks** against the SOW estimate of 147.5 (+32.9%).
- **Budget flag:** Plan is 32.9% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **12 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | · | · | 1 | 12 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | senior | · | 3.5 | 3 | 1.5 | · | 49 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5, 7.3 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 2 | 2.5 | 2.5 | · | 36 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1, A.2, A.3 |
| QA engineer | mid | · | 2 | 2 | 1 | 0.5 | 31 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | · | 1 | · | 2 | Mon 03 May 2027 | Mon 12 Apr 2027 | 7.2 |
| **Team FTE** | | **3** | **11.5** | **12** | **8** | **5** | **196** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design and design system (supplied by Fernhill Studio) | UX designer | client owned | 2.6 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | later phase | 6.5 |
| Epic configuration | Platform admin | client owned | 5.3 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |

## Workstreams found in the SOW

- **W1 Delivery management, weekly status and SteerCo** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W2 Technical leadership, architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.
- **W3 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18 with TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W4 Provider portal web application** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18 with TypeScript, CMS-1500 data set  
  > providers submit claims (CMS-1500 data set), attach documents, and track adjudication status
- **W5 Portal API backend service** (Backend engineer, L, P2, P3, P4) · clause 2.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W6 Claims status rules module and admin mapping screen** (Backend engineer, M, P2, P3) · clause 2.4 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages and next steps.
- **W7 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta (OIDC)  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W8 Audit logging of member-record views (6-year retention, exportable)** (Backend engineer, S, P2, P3) · clause 7.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W9 Epic FHIR R4 read integration layer** (Integration engineer, L, P2, P3, P4) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping to the portal data model.
- **W10 Claim submission write-back to Epic with queue and retry** (Integration engineer, M, P3, P4) · clause A.2 · stack: Epic FHIR R4 API  
  > Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss.
- **W11 Explanation-of-benefits PDF retrieval from client document service** (Integration engineer, S, P2) · clause A.3 · stack: Client document service REST endpoint  
  > Orbitline calls its REST endpoint and does not build PDF generation.
- **W12 Legacy claims history ETL (about 22 million rows) with two dress rehearsals and production load** (Data engineer, L, P3, P5) · clause 6.2 · stack: PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W13 Accessibility conformance testing (automated and screen-reader) and fixes** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT, and fixes failures.
- **W14 Infrastructure as code, CI/CD pipelines, monitoring and handover** (DevOps engineer, M, P1, P2, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W15 Penetration-test triage and remediation of critical and high findings** (Security engineer, S, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W16 HIPAA security risk assessment questionnaire** (Security engineer, S, P4) · clause 7.2 · stack: HIPAA security risk assessment  
  > Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Plan ownership and over-estimate handling** [MUST] · clause 4.1

Question: The ClaimsBridge staffing plan peaks at 12 FTE in Build 2 and comes out 32.9% over the SOW estimate, with milestones M1 to M5 and go-live fixed. Walk us through what you would take to the Client before kickoff.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes absorbing the overage silently or asking the team to work faster; names no option and no decision owner. | Names trimming scope or a change request but gives no figures from the plan and no way of choosing between them. | Names both options (trim scope or raise a change request), quotes the 32.9% overage and the Build 2 peak, says which milestones each option affects, and states who at the Client must decide and by when. | Does everything in three and also shows which workstreams could move between phases to lower the peak, and sets a trigger point for re-forecasting after kickoff. |

**Weekly status and SteerCo pack** [MUST] · clause 4.1

Question: The migration dress rehearsal for M3 fails on a row-count mismatch two weeks before the milestone. Describe what goes in that week's status report and SteerCo pack.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic status update with no mention of the milestone, the impact or a decision needed. | Reports the failure and the milestone at risk, but gives no recovery plan, owner or date. | States the failure and its effect on M3, gives a recovery plan with an owner and a date, and lists the decision or support requested from the SteerCo. | Does everything in three and also shows the effect on later phases and on the hours budget, and offers two recovery options with the cost of each. |

**Tracking Client-owned dependencies** [nice] · clause 4.1

Question: The Client's identity team configures Okta, the Client's Epic team owns Epic configuration, and the Client engages an independent firm for the penetration test. How do you track and escalate these so they don't stall the build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will chase the Client when something is late; no list, owners or dates. | Keeps a list of the Client dependencies but with no needed-by dates tied to phases. | Lists each Client dependency with an owner and a needed-by date linked to the phase that consumes it, and says when and how a late item is escalated. | Does everything in three and also agrees the dependency dates with the Client in writing at kickoff and shows the schedule effect of each slipping. |

**UAT exit and go-live readiness** [nice] · clause 4.1

Question: M4 requires UAT exit and security sign-off before go-live. How do you decide whether the project is ready to go live, and what do you do if it is not?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says go-live happens on the planned date unless someone objects. | Lists readiness criteria such as UAT defects and security findings but gives no thresholds or decision-maker. | Defines go/no-go criteria tied to M4 (UAT exit, critical and high findings closed), names who signs off, and gives a fallback if the criteria are not met. | Does everything in three and also describes the hypercare staffing and escalation path after go-live, and a rollback decision point. |

Red flags: Treats the budget overage as someone else's problem or hides it in status reporting.; Reports only green status and cannot give an example of a risk raised early.; Cannot explain the difference between a delivery risk and a scope change.; Gives no owners or dates for any action.

### Tech lead

**Architecture decisions for the portal** [MUST] · clause 4.2

Question: Design the ClaimsBridge architecture: React 18 front end, FastAPI service, PostgreSQL 16 as system of record, on AWS in the Client's account, reading from Epic. Which decisions would you record and get signed off before M1, and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the components without naming any decision that needs to be recorded or any alternatives. | Names some decisions (for example where data is stored) but gives no reasoning and ignores the Epic dependency. | Names at least four decisions (for example system of record boundaries, how the Epic integration layer sits in the service, authentication flow, deployment in the Client's account), gives the reason for each and who must approve. | Does everything in three and also names the trade-offs rejected for the riskiest decision and how it would be revisited if Epic behaviour differs from the assumption. |

**Code review standard** [MUST] · clause 4.2

Question: A review arrives for the claims status rules module. It hardcodes the mapping of the Client's 61 adjudication codes in a function with no tests. What do you say in the review and what do you require before merge?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Approves with minor style comments or rewrites the code without explaining. | Asks for the mapping to be configurable or tested, but not both, and gives no reason tied to the SOW. | Requires the mapping to be configurable (the SOW calls for a configurable rules module), requires tests covering all 61 codes plus unmapped-code behaviour, and explains these in the review comments. | Does everything in three and also proposes a review checklist the whole team uses and a way to detect new or changed codes. |

**Audit logging and access-control oversight** [MUST] · clause 7.3

Question: Audit logs of every member-record view must be kept for 6 years and be exportable. How do you make sure every code path that reads a member record is covered, and how do you check it in review?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says developers should remember to add logging. | Proposes logging in each endpoint but has no way of finding missed paths. | Proposes one enforced mechanism so reads cannot bypass logging, names a review or test check that catches a missed path, and covers retention and export. | Does everything in three and also covers log tamper-resistance and what the logs must contain for a compliance reviewer. |

**Integration boundary with the Client** [nice] · clause A.3

Question: Explanation-of-benefits PDFs come from the Client's document service, and Epic configuration belongs to the Client's Epic team. How do you set the integration boundaries so Orbitline neither builds what it should not nor waits on what it needs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes building the missing pieces ourselves to avoid delay. | States the boundaries but does not say how a boundary problem is raised. | States what Orbitline builds (the integration layer, the REST call to the document service) and what it does not, and defines the interface contract and the person to raise problems with at the Client. | Does everything in three and also describes how the contract is tested against the Client's systems early so failures show up in Build 1. |

Red flags: Makes architecture decisions without recording them or getting sign-off.; Rewrites other engineers' code instead of reviewing it.; Cannot name a trade-off made on a past project.; Ignores that the application runs in the Client's AWS account and depends on the Client's Epic team.

### DevOps engineer

**Terraform for the AWS footprint** [MUST] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront), Terraform

Question: Using Terraform, how would you structure the ClaimsBridge infrastructure on ECS Fargate, RDS, S3 and CloudFront in the Client's AWS account, so staging and production match?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes creating resources by hand in the console or names the services without describing how code is organised. | Describes Terraform for the services but with no separation of environments or state handling. | Names modules or equivalents for the ECS Fargate, RDS, S3 and CloudFront resources, separates staging and production, describes where state is stored, and says how changes are reviewed before apply. | Does everything in three and also explains how to detect and correct drift in the Client's account and how permissions are limited to what Terraform needs. |

**CI/CD pipelines** [MUST] · clause 6.3

Question: Describe the CI/CD pipeline you would have running so the member portal can be deployed to staging for M2, including how a bad release is rolled back.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a pipeline that builds and deploys with no tests, approvals or rollback. | Includes build, test and deploy stages but no rollback and no handling of secrets. | Describes build, test and deploy stages for the front end and the API, how secrets are kept out of the code, an approval step for production, and how a release is rolled back. | Does everything in three and also covers database change handling in the pipeline and how release timing avoids the Client's busy periods. |

**Monitoring for go-live and hypercare** [nice] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: What would you monitor and alert on for the ClaimsBridge service on ECS Fargate and RDS during hypercare, given that members and providers depend on it for claim status?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says CPU and memory alerts only. | Names service health and error rate but no thresholds or who is alerted. | Names specific signals for the API, the database and the Epic integration (errors, latency, queue growth), gives alert thresholds, and says who is notified and how. | Does everything in three and also ties alerts to runbook steps and shows how noisy alerts are kept down. |

**Handover at M5** [nice] · clause 6.3

Question: Orbitline hands over the infrastructure code, pipelines and monitoring at M5. What do you hand over, and how do you know the receiving team can operate it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the code is in the repository and the receiving team can read it. | Lists the artefacts but does not check that anyone else can use them. | Lists code, pipeline definitions, dashboards, alerts and runbooks, and has the receiving team perform a deployment and a rollback themselves before sign-off. | Does everything in three and also records known risks and a prioritised list of improvements. |

Red flags: Makes changes in the AWS console that are not captured in Terraform.; Stores secrets in code or pipeline files.; Has no view on how production access is controlled in the Client's account.; Cannot say how a deployment is rolled back.

### Backend engineer

**FastAPI service on PostgreSQL 16** [MUST] · clause 2.3 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: Design the portal API in Python 3.12 and FastAPI for members viewing claims, with PostgreSQL 16 as the system of record. How do you model claims and handle data that also lives in Epic?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists endpoints with no data model and no view on where Epic data fits. | Gives a data model and endpoints but does not say which data is stored locally and which is read from Epic. | Gives a PostgreSQL schema for claims and members, says which data is the portal's own and which is mapped from Epic, and describes input validation and error responses in FastAPI. | Does everything in three and also covers pagination and indexing for large claim histories and how schema changes are applied without downtime. |

**Running on AWS ECS Fargate and RDS** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The API runs on ECS Fargate against RDS in the Client's AWS account. What do you design into the service so it runs well there?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it will be deployed the same as on a laptop. | Mentions environment variables and a health check but nothing on database connections or scaling. | Covers configuration and secrets from the environment, a health check endpoint, database connection handling for RDS, and stateless instances for ECS Fargate. | Does everything in three and also covers graceful shutdown, retries on database failover and structured logs for monitoring. |

**Claims status rules module** [MUST] · clause 2.4 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: Build a configurable module that maps the Client's 61 internal adjudication codes to member-friendly messages and next steps, with an admin mapping screen. How do you store and change the mapping, and what happens to an unmapped code?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hardcodes the mapping in code or has no answer for unmapped codes. | Stores the mapping in the database but has no change control or unmapped-code behaviour. | Stores mappings in PostgreSQL editable through the admin screen, records who changed what and when, shows a safe default message for an unmapped code and flags it for an admin. | Does everything in three and also adds versioning with the ability to roll back a mapping and tests that every one of the 61 codes has a message. |

**Okta OIDC sign-in, application side** [MUST] · clause 2.5 · tests Okta (OIDC)

Question: The Client's identity team configures Okta; you configure the application side of the OIDC sign-in for members and providers. What do you do in the API, and what do you need from the identity team?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes storing usernames and passwords in the portal. | Describes redirecting to Okta but does not say how tokens are validated or what is needed from the identity team. | Describes OIDC sign-in with token validation in the API, mapping the Okta identity to a portal member or provider, handling expired sessions, and lists what is needed from the identity team (client details, redirect addresses, claims). | Does everything in three and also covers how members and providers are separated by role in the API and how sign-in failures are tested before the identity team is ready. |

**Audit logging of member-record views** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Every member-record view must be logged, retained for 6 years and be exportable for compliance review. How do you design the log in PostgreSQL 16 and the export?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Writes view events to the application log files. | Stores audit events in a table but with no retention plan or export. | Stores who viewed which record and when in a dedicated table, prevents edits or deletes from the application, plans 6-year retention including growth, and provides an export a compliance reviewer can use. | Does everything in three and also covers partitioning or archiving to keep queries fast and a test showing every read path writes an event. |

Red flags: Cannot explain how the portal behaves when Epic data is unavailable.; Designs audit logs that the application can edit or delete.; Handles sign-in by building own password handling instead of using the Client's Okta.; Proposes generating explanation-of-benefits PDFs in the API.

### Frontend engineer

**React 18 and TypeScript member portal** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: Describe how you would structure the member portal in React 18 and TypeScript for sign-in and viewing claims, and how you would type the API responses.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes screens only, with no component structure and any-typed API data. | Describes components and types but without handling loading, empty and error states. | Describes component structure, typed API response models, and loading, empty and error states for claim lists and details, including a session-expired state. | Does everything in three and also covers how types are kept in step with the backend and how large claim lists are paged. |

**Responsive and accessible implementation of supplied designs** [nice] · clause 2.1

Question: The supplied design for the claims table works on desktop but is not usable on a phone or with a keyboard. What do you do?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds it exactly as drawn. | Fixes the layout for phones but does not address the keyboard. | Implements the design faithfully, adapts the table for small screens and keyboard use, and raises the design gap with the Client's design contact with a proposed fix instead of changing the design alone. | Does everything in three and also checks the adapted version with a screen reader and records the decision. |

**Provider claim submission with CMS-1500 data set** [MUST] · clause 2.2 · tests React 18 with TypeScript, CMS-1500 data set

Question: Build the provider claim submission form for the CMS-1500 data set in React and TypeScript. How do you structure the form, validate it and handle a submission that fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds a single long form with no validation or failure handling. | Validates required fields but cannot say how the form maps to the CMS-1500 data set or what happens on failure. | Maps form sections to CMS-1500 data set fields, validates in the browser and shows server errors against fields, and keeps user input when a submission fails. | Does everything in three and also supports saving a draft and explains how the form handles a submission that the backend has queued for retry. |

**Documents and adjudication status tracking** [nice] · clause 2.2 · tests React 18 with TypeScript

Question: Providers attach documents and track adjudication status. How do you build upload and the status view, and how do you show a status that depends on the rules module's messages?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Shows the raw status code from the API. | Shows a status text but has no upload error handling or progress. | Shows the member-friendly status and next step from the API, handles upload progress and failure with retry, and states file size and type limits to the user. | Does everything in three and also handles a status that changes while the page is open and a partially completed upload. |

Red flags: Treats accessibility as something to add after the screens are built.; Uses untyped data from the API throughout.; Changes the supplied design without telling anyone.; Cannot describe how errors are shown to a user.

### Integration engineer

**SMART Backend Services authentication to Epic** [MUST] · clause A.1 · tests Epic FHIR R4 API, SMART Backend Services authentication

Question: Walk through how the integration layer authenticates to the Client's Epic FHIR R4 API using SMART Backend Services, and what you need from the Client's Epic team to make it work.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes using a shared username and password or a hardcoded token. | Knows that a signed credential is exchanged for an access token but cannot say how expiry or key storage is handled. | Describes the signed client assertion exchanged for a short-lived access token, token reuse and refresh before expiry, protected key storage, and the items needed from the Epic team (client registration, keys, scopes). | Does everything in three and also covers key rotation without downtime and how to diagnose an authentication failure. |

**Paging, retry and mapping from Epic to the portal data model** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: Claims data is read from Epic in near real time. How do you handle paged FHIR R4 results, failures and rate limits, and map resources to the portal data model?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reads the first page of results and retries in a tight loop on failure. | Follows pages and retries but does not separate retryable from non-retryable errors or say how mapping errors are handled. | Follows all pages, retries only retryable errors with backoff, handles rate limits, maps resources to the portal model in one place with tests, and logs unmappable records without stopping the whole read. | Does everything in three and also shows how to avoid unnecessary calls to Epic and how a change in Epic data is detected. |

**Write-back of claim submissions with queue and retry** [MUST] · clause A.2 · tests Epic FHIR R4 API

Question: Provider submissions are posted to Epic as FHIR Claim resources, and failures must queue and retry without data loss. Describe your design, including what happens if Epic is down for hours or a submission is sent twice.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Posts directly and shows an error to the user if it fails. | Queues failed submissions but has no answer for duplicates or for what happens after repeated failure. | Stores the submission durably before posting, retries with backoff, uses an idempotency approach so a retry does not create a duplicate, and surfaces permanently failed items for review. | Does everything in three and also gives the user a visible status, handles ordering, and describes how the queue is monitored and drained after an outage. |

**Explanation-of-benefits PDF retrieval** [nice] · clause A.3 · tests Client document service REST endpoint

Question: Explanation-of-benefits PDFs come from the Client's document service through a REST endpoint; Orbitline does not generate them. How do you retrieve and serve them to a member?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to build PDF generation in the portal. | Calls the endpoint but does not handle failures, large files or who may see which document. | Calls the REST endpoint, checks the signed-in member is allowed to view the document, handles timeouts and missing documents with a clear message, and does not store the PDF longer than needed. | Does everything in three and also streams large files and records document views for audit. |

**Working with the Client's Epic team** [nice] · clause A.1

Question: Epic behaves differently from the specification in the test environment, and the configuration is owned by the Client's Epic team. How do you handle it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Works around it in code without telling anyone. | Reports the problem informally with no evidence. | Captures the request and response showing the difference, raises it with the Epic team with a specific question, and agrees a workaround and who fixes what. | Does everything in three and also adds a test that fails if the behaviour changes again. |

Red flags: Treats Epic as always available.; Cannot describe how retries avoid duplicate claims.; Stores credentials or keys in code.; Proposes changing Epic configuration instead of asking the Client's Epic team.

### QA engineer

**WCAG 2.2 Level AA test approach** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. Describe your test approach: what you test automatically, what you test by hand, and how you report conformance.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says an automated scan will be run and the portal declared compliant. | Combines automated and manual checks but cannot say what automated tools miss or how results are reported. | Says automated checks cover a subset, lists what needs manual review (keyboard use, focus order, labels, error messages, contrast in states), and reports results per WCAG 2.2 AA criterion against the screens. | Does everything in three and also covers the criteria new in 2.2 and agrees pass and fail rules with the Client before testing. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: Before UAT you run manual passes with NVDA and VoiceOver. Which journeys do you test, how do you run them, and how do you record a failure so a developer can fix it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says screen-reader testing will be done at the end if time allows. | Names the journeys but does not say which screen reader and browser combinations are used or how failures are recorded. | Names journeys (sign-in, claim list, claim detail, status messages), tests each with NVDA and VoiceOver, and records each failure with the screen, the reader, the steps, the expected and the heard result. | Does everything in three and also notes behaviour differences between the two readers and retests every fix. |

**Automated accessibility checks in the pipeline** [nice] · clause 2.7 · tests WCAG 2.2 Level AA

Question: How would you put automated accessibility checks into the CI/CD pipeline for the portal so regressions are caught during Build 2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs a scan manually before the release. | Adds a scan to the pipeline but with no rule on whether failures block a build. | Runs automated checks on each change for key screens, sets which failures block a merge, and keeps results visible to developers. | Does everything in three and also tracks the number of open issues over time and keeps known issues from hiding new ones. |

**Fix verification before UAT exit** [nice] · clause 2.7

Question: Accessibility failures are found shortly before M4. How do you prioritise, verify the fixes and decide what blocks UAT exit?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes the build and lists failures as known issues. | Prioritises failures but has no rule for what blocks UAT exit. | Ranks failures by user impact, links each to a fix, retests every fix with the same reader and steps, and states which unresolved items would block UAT exit. | Does everything in three and also gives the Client a conformance summary with remaining issues and agreed dates. |

Red flags: Declares conformance from automated scans alone.; Has never used a screen reader.; Cannot explain a WCAG failure in terms of what a user experiences.; Records defects without steps to reproduce.

### Data engineer

**Legacy claims history ETL into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: About 22 million rows of legacy claims history must be mapped, cleansed and loaded into PostgreSQL 16. How do you design the jobs so they can be rerun and finish inside the cutover window?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes one script that loads everything in a single transaction. | Describes batches but cannot say how a failed batch is rerun without duplicates or how load time is estimated. | Describes staged extract, transform and load in batches, restartable and safe to rerun, bulk loading into PostgreSQL 16, an estimate of load time from the 22 million rows, and index and constraint handling during load. | Does everything in three and also shows how load speed is measured in the rehearsal and used to set the cutover plan. |

**Dress rehearsals and reconciliation** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: Two dress rehearsals are planned before the production load, and the first must pass for M3. What would you check after each rehearsal, and what would make you call it a fail?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Checks that the job finished without error. | Compares total row counts but not content or rejected rows. | Reconciles row counts per table, checks totals and samples of values against the source, reports rejected rows with reasons, and defines pass and fail thresholds with the Client beforehand. | Does everything in three and also automates the reconciliation so it is repeated identically for each rehearsal and the production load. |

**Data cleansing and rejects** [nice] · clause 6.2

Question: The legacy history has duplicate claims, missing dates and codes that don't exist in the new system. How do you decide what to fix, what to reject and who approves?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Drops bad rows without recording them. | Fixes some issues but keeps no record of what was changed or rejected. | Defines a rule for each issue type, keeps rejected and altered rows in a reviewable store with the reason, and gets Client approval of the rules. | Does everything in three and also measures the share of rows affected per rule and raises source-system fixes with the Client. |

**Production load and protection of member data** [nice] · clause 6.2 · tests PostgreSQL 16

Question: The claims history contains member data. How do you protect it in extract files, staging areas and rehearsal environments, and plan the production load during go-live?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Copies data to a convenient location for testing. | Mentions encryption but not where copies are kept or when they are removed. | Keeps data encrypted at rest and in transit, limits access to named people, removes staging copies after each run, and gives a production load plan with a go/no-go check and a rollback step. | Does everything in three and also covers an access record for the migration data and verifying deletion of copies. |

Red flags: Has no way to rerun a failed load safely.; Treats reconciliation as a row count only.; Leaves copies of member data in uncontrolled places.; Cannot estimate how long a load of this size will take.

### Security engineer

**HIPAA security risk assessment questionnaire** [MUST] · clause 7.2 · tests HIPAA security risk assessment

Question: You must complete the Client's HIPAA security risk assessment questionnaire for ClaimsBridge, covering encryption, audit logging and access control. How do you get accurate answers and the evidence behind them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers from memory or marks every item compliant. | Asks the team for answers but does not collect evidence or mark gaps. | Collects answers from the engineers for each area (encryption, audit logging, access control), checks each against the system, attaches evidence, and records gaps with an owner. | Does everything in three and also maps each answer to the SOW requirements, such as 6-year audit retention, and flags answers that depend on the Client's side. |

**Penetration-test finding triage** [MUST] · clause 7.2

Question: The Client's independent firm delivers its penetration-test findings and all critical and high ones must be fixed before M4. How do you triage the report in the first days?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Forwards the report to the developers. | Sorts findings by the firm's severity but does not check them against the system or assign owners. | Confirms each critical and high finding, assigns an owner and a date that fits M4, marks any disputed or duplicate finding with reasoning, and reports status daily. | Does everything in three and also groups findings by root cause so one fix closes several and agrees severity disagreements with the firm. |

**Remediation verification** [nice] · clause 7.2

Question: A developer says a high finding is fixed. What do you do before you close it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Closes it on the developer's word. | Reads the change but does not test the fix. | Reproduces the original issue, confirms it no longer works, checks for similar issues elsewhere, and records evidence on the finding. | Does everything in three and also asks the firm to retest where needed and adds a check so the issue can't return. |

**Audit logging evidence for assessment** [nice] · clause 7.2 · tests HIPAA security risk assessment

Question: The questionnaire asks about audit logging. What do you inspect to confirm that member-record views are logged, retained for 6 years and exportable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts the statement that logging exists. | Checks that some logs exist but not coverage or retention. | Views a sample of member-record reads against the log, checks retention settings and tests an export, and records the evidence. | Does everything in three and also tests that deletes and edits of the log are blocked. |

Red flags: Reports compliance without checking the system.; Cannot say what makes a finding critical rather than high.; Expects to run the penetration test itself instead of triaging the independent firm's report.; Cannot plan the work in the short time available in UAT and hardening.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW, the phase plan and the staffing plan, and knows the five milestones and the budget variance flag. | Delivery manager shares a one-page summary of milestones, phases and the plan's over-estimate flag that the tech lead confirms is accurate. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Kickoff held with the Client and the status and SteerCo reporting rhythm agreed, with named Client contacts for identity, Epic and documents. | Kickoff notes and a contacts and dependencies list with owners are circulated and acknowledged by the Client. | W1 |
| End of week 2 | Fri 22 Jan 2027 | The over-estimate has been taken to the Client as a scope trim or change request, and the backlog and architecture are ready for sign-off. | Written decision or open request from the Client on the budget flag, plus a sign-off pack for M1 with backlog and architecture. | P1 |
| Day 30 | Tue 09 Feb 2027 | Weekly status and a first SteerCo pack have been issued with milestone, risk and decision sections. | Two consecutive status reports and one SteerCo pack in the shared folder, each with an updated risk log and owners. | W1 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW technical sections and knows the stack, the Epic integration and the Client AWS account constraints. | List of open technical questions for the Client is sent to the delivery manager. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft architecture covering the portal, API, data store, Epic integration layer and deployment is ready for team review. | Architecture document with decision records circulated and reviewed by backend, integration and devops engineers. | W2 |
| End of week 2 | Fri 22 Jan 2027 | Architecture is signed off by the Client and the code review standard is agreed with the team. | Signed-off architecture for M1 and a written review checklist the team confirms. | P1 |
| Day 30 | Tue 09 Feb 2027 | Code review is running on every change and the team is building against the agreed architecture. | Review history shows every merged change reviewed against the checklist, and deviations from the architecture are recorded as decisions. | W2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has access to the Client's AWS account with agreed permissions and has read the infrastructure parts of the SOW. | Confirmed login to the account with least-privilege access and a list of unresolved access items. | W14 |
| End of week 1 | Fri 15 Jan 2027 | Terraform repository and state storage are created with a staging environment plan for ECS Fargate, RDS, S3 and CloudFront. | Reviewed Terraform plan for staging approved by the tech lead. | P1 |
| End of week 2 | Fri 22 Jan 2027 | A first pipeline builds and deploys a placeholder service to staging. | Pipeline run shows build, test and deploy stages and the deployed placeholder responds on its health check. | P1 |
| Day 30 | Tue 09 Feb 2027 | Pipelines deploy the portal and API to staging for developers and basic monitoring is in place. | Developers have deployed to staging through the pipeline, and a dashboard shows service health and error rate. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has access to the repository, staging environment and the signed-off architecture and backlog. | Local build runs and a test passes on the engineer's machine, confirmed in the team channel. | P2 |
| End of week 1 | Fri 29 Jan 2027 | First API endpoints are on the agreed PostgreSQL 16 schema, with the first change reviewed and merged. | Merged change with tests reviewed by the tech lead. | W5 |
| End of week 2 | Fri 05 Feb 2027 | Okta sign-in works end to end against the test tenant, using details supplied by the Client's identity team. | Demonstration of sign-in and a protected endpoint that rejects an invalid token. | W7 |
| Day 30 | Tue 23 Feb 2027 | The status rules module has a working mapping store and the audit log records member-record views. | Demo of an adjudication code mapping edited and shown to a member, and an audit log entry produced by a member-record view with an export sample. | W6 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has access to the repository, the supplied designs and the staging environment. | Local build of the front end runs and the engineer confirms access to the design files. | P2 |
| End of week 1 | Fri 29 Jan 2027 | Application shell with sign-in redirect and typed API client is merged. | Merged change reviewed by the tech lead, showing a signed-in state against the test environment. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Claim list screen is built from the supplied design and works on phone and keyboard. | Demonstration of the claim list at a phone width and by keyboard only, with loading, empty and error states. | W3 |
| Day 30 | Tue 23 Feb 2027 | Claim detail and status screens are complete, ready for accessibility testing by QA. | Screens deployed to staging and QA confirms they are ready to test, with design gaps logged with the Client. | W3 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the Epic integration clauses and received the Epic test environment details from the Client. | List of credentials and information needed from the Client's Epic team is sent to the delivery manager. | P2 |
| End of week 1 | Fri 29 Jan 2027 | SMART Backend Services authentication obtains an access token from the Epic test environment. | Logged successful token exchange with key stored outside the code. | W9 |
| End of week 2 | Fri 05 Feb 2027 | First FHIR R4 read works with paging and retry and maps to the portal data model. | Test run reading multiple pages with a simulated failure retried, plus mapping tests merged. | W9 |
| Day 30 | Tue 23 Feb 2027 | Retrieval of explanation-of-benefits PDFs from the Client's document service works for a signed-in test member. | Demonstration of a PDF retrieved through the REST endpoint, with a timeout and a missing document handled. | W11 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the accessibility clause and has access to staging and the backlog. | Confirmed access and a list of questions on the WCAG 2.2 AA scope sent to the delivery manager. | P2 |
| End of week 1 | Fri 29 Jan 2027 | Test approach is written covering automated checks, NVDA and VoiceOver passes, and failure reporting. | Test approach document reviewed by the tech lead and the front end engineer. | W13 |
| End of week 2 | Fri 05 Feb 2027 | Automated accessibility checks run in the pipeline against the first member portal screens. | Pipeline run shows accessibility results for sign-in and claim list, with blocking rules agreed. | W13 |
| Day 30 | Tue 23 Feb 2027 | First manual screen-reader pass with NVDA and VoiceOver is done on the completed screens. | Recorded results per screen for both readers, with each failure logged with steps and assigned. | W13 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Has access to the legacy data extract, its documentation and the target PostgreSQL 16 schema. | Confirmed read access to a sample extract and the schema, with data-handling rules acknowledged. | P3 |
| End of week 1 | Fri 26 Mar 2027 | Source-to-target mapping is drafted and the main data quality issues in the legacy history are identified. | Mapping document and a data quality summary reviewed by the backend engineer and Client data contact. | W12 |
| End of week 2 | Fri 02 Apr 2027 | Restartable ETL job loads a sample into a rehearsal database with reconciliation output. | Run output with per-table counts, rejected rows and the rerun of a failed batch without duplicates. | W12 |
| Day 30 | Tue 20 Apr 2027 | Full-volume dress rehearsal is run with timings and the pass and fail thresholds agreed with the Client. | Reconciliation report from the full-volume run, load time recorded, and Client agreement on thresholds. | P3 |

### Security engineer (starts Mon 03 May 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 03 May 2027 | Has read the security clauses and has access to the architecture, the code and the Client's HIPAA questionnaire. | Access confirmed and a list of owners for encryption, audit logging and access control is shared with the tech lead. | P4 |
| End of week 1 | Fri 07 May 2027 | Questionnaire is drafted with evidence for each answer and gaps listed. | Draft questionnaire with attached evidence and a gap list with owners. | W16 |
| End of week 2 | Fri 14 May 2027 | Critical and high penetration-test findings are triaged, owned and dated, and the remediation checks are running. | Findings register with severity confirmed, owner and date for each, and re-tests recorded for closed items. | W15 |
| Day 30 | Tue 01 Jun 2027 | Questionnaire is submitted and remaining finding status is handed to the tech lead and delivery manager for security sign-off. | Submitted questionnaire and a handover note listing all closed findings with evidence and any open items. | P4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.5, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.5
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 10.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
