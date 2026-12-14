# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:25 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **154.5 person-weeks** against the SOW estimate of 147.5 (+4.7%).
- Peak: **9.75 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | · | · | 1 | 12 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 1.5 | 1 | 1 | · | 20 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.75 | 2.5 | 1.5 | · | 32 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1, A.2, A.3 |
| QA engineer | mid | · | 1.25 | 1.5 | 1 | 0.5 | 22 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | 0.25 | 0.5 | · | 2.5 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 7.2, 7.3 |
| **Team FTE** | | **3** | **8.5** | **9.75** | **6** | **5** | **154.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | later phase | 6.5 |
| UI/UX design and design system | UX designer | third party owned | 2.6 |
| Configuration inside Epic | Platform admin | client owned | 5.3 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18, TypeScript  
  > members sign in, view claims, download explanation-of-benefits PDFs, and see deductible and out-of-pocket progress
- **W2 Provider portal web application** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript  
  > providers submit claims (CMS-1500 data set), attach documents, and track adjudication status
- **W3 Portal API backend service** (Backend engineer, M, P2, P3, P4) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, S, P2) · clause 2.4 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > maps the Client's 61 internal adjudication codes to member-friendly status messages and next steps
- **W5 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W6 Accessibility testing and fixes (WCAG 2.2 AA)** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT, and fixes failures.
- **W7 Epic FHIR R4 read integration layer** (Integration engineer, L, P2, P3, P4) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping to the portal data model.
- **W8 Claim submission write-back to Epic with queue and retry** (Integration engineer, M, P3) · clause A.2 · stack: Epic FHIR R4 API  
  > Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss.
- **W9 Explanation-of-benefits document service integration** (Integration engineer, S, P2) · clause A.3 · stack: Client document service REST endpoint  
  > Orbitline calls its REST endpoint and does not build PDF generation.
- **W10 Legacy claims history ETL and migration** (Data engineer, L, P3, P5) · clause 6.2 · stack: AS/400 fixed-width export files, PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL, and runs two dress rehearsals in Build 2 before the production load in Week 19.
- **W11 Infrastructure as code, CI/CD pipelines and monitoring** (DevOps engineer, M, P1, P2, P5) · clause 6.3 · stack: Terraform, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W12 Penetration-test triage and remediation** (Security engineer, S, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W13 HIPAA security risk assessment questionnaire** (Security engineer, S, P4) · clause 7.2 · stack: HIPAA security risk assessment  
  > Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control.
- **W14 Audit logging with 6-year retention and export** (Security engineer, S, P3) · clause 7.3  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W15 Delivery management and governance** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W16 Technical leadership, architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Plan and budget tracking against phases** [MUST] · clause 4.1

Question: The ClaimsBridge plan totals 154.5 person-weeks against a 147.5 person-week budget (+4.7%) and peaks at 9.75 FTE in Build 2. How would you report this in the weekly status, and what would you track to stay inside the plan?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the variance or the Build 2 peak, or proposes changing roles or hours without a rule or SOW change. | Mentions the variance or the peak but not both, and names no tracking measure such as burn per phase or forecast to M5. | States the variance is within the flag threshold, names Build 2 as the peak risk, and describes weekly burn-versus-plan reporting by phase. | Does everything in three and also names a trigger for escalation, says how to forecast to M5, and says changes go through the SOW facts or rules rather than ad hoc edits. |

**Milestone governance and SteerCo reporting** [MUST] · clause 4.1

Question: Walk through how you would prepare the SteerCo pack ahead of M2 (member portal feature-complete in staging). What goes in it, and what would make you report amber?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic status report with no reference to M2 or the member portal. | References M2 but lists only progress percentages, with no risks, decisions needed or dependencies. | Lists M2 exit criteria, progress against them, top risks with owners, and decisions needed from the Client. | Does everything in three and defines explicit amber and red thresholds tied to M2 criteria and shows how a slip in M2 would affect M3. |

**Managing client-side dependencies** [nice] · clause 2.5

Question: Orbitline configures the application side of Okta sign-in while the Client's identity team configures Okta, and the Epic FHIR integration needs Client access. How do you make sure these client-side inputs do not block Build 1?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says dependencies will be handled as they come up and names no owner or need-by date. | Names the client teams but sets no need-by dates and no escalation path. | Lists each client input, its owner, a need-by date tied to a phase, and a named escalation path. | Does everything in three and raises the inputs at project start, tracks them as a dependency log in the weekly status, and says what the team would do while waiting. |

Red flags: Describes status only as green or on track with no reference to milestones M1 to M5.; Proposes adding roles, hours or dates without going back to the SOW facts or the sizing rules.; Treats client-owned tasks as Orbitline tasks, or leaves them unowned.

### Tech lead

**Architecture decisions for the portal platform** [MUST] · clause 4.2

Question: For ClaimsBridge, the architecture has to be signed off at M1. Which decisions would you record, covering the React and TypeScript front end, the FastAPI service on PostgreSQL 16, and AWS in the Client's own account, and how would you record them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes architecture in general terms and names none of the project's components. | Names the components but records no decisions, alternatives or consequences. | Lists specific decisions (service boundaries, data ownership, deployment in the Client's AWS account) each with a rationale and a named approver. | Does everything in three and records the trade-offs, the risks to later phases (Build 2 integrations, migration) and a trigger for revisiting each decision. |

**Code review for health-claims data** [MUST] · clause 7.3

Question: Audit logs of every member-record view must be kept for 6 years and be exportable. What do you check in a pull request that adds a new member-record endpoint?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reviews only style or naming and does not mention audit logging. | Mentions audit logging but not what is logged, retention or export. | Checks that every view of a member record writes an audit entry, that the entry meets the 6-year retention and export need, and that tests cover it. | Does everything in three and also checks for access-control and error paths that skip the audit write, and wants an automated check so the rule cannot regress. |

**Integration ownership boundaries** [MUST] · clause A.1

Question: Orbitline owns the Epic FHIR integration layer but calls the Client's document service for explanation-of-benefits PDFs and does not build PDF generation. How do you set and enforce that boundary in the design and in code review?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot state which side owns the integration layer or the PDF generation. | States the boundary but gives no design or review mechanism for it. | States that Orbitline owns the Epic integration layer and only calls the document service, and describes an interface boundary and a review check that rejects PDF-building code. | Does everything in three and adds how failures on either side are surfaced and who owns them, and where contract tests would sit. |

**Technical leadership across phases** [nice] · clause 4.2

Question: You are the only tech lead from Discovery through hypercare. How do you split your time across design, review and unblocking the team as the team grows to its Build 2 peak?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no allocation or says they will do whatever is urgent. | Names activities but with no priorities or limits on review turnaround. | Names a review turnaround target, a regular design checkpoint and a way to find blockers early, with a different emphasis in Build 2. | Does everything in three and says what they would delegate or stop doing at the peak and how they would make sure knowledge is shared rather than held by one person. |

Red flags: Makes architecture decisions with no written record or client sign-off.; Reviews code for style only and ignores audit logging and PHI handling.; Suggests Orbitline builds PDF generation or configures systems the Client owns.

### DevOps engineer

**Terraform infrastructure in the Client's AWS account** [MUST] · clause 6.3 · tests Terraform, AWS (ECS Fargate, RDS, S3, CloudFront)

Question: You must define ECS Fargate, RDS, S3 and CloudFront for ClaimsBridge in Terraform, in the Client's AWS account. How would you structure the code, state and environments?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the AWS services but not how Terraform is organised, or suggests creating resources by hand. | Mentions Terraform modules or environments but not state handling or access to the Client's account. | Describes modules for the named services, separate staging and production environments, remote state with locking, and how access to the Client's account is granted and limited. | Does everything in three and also covers review of plans before apply, drift detection and how the code will be handed over and understood by others at M5. |

**CI/CD pipelines to staging** [MUST] · clause 6.3

Question: M2 requires the member portal to be feature-complete in staging. What would the pipeline stages be for the React front end and the FastAPI service, and what would stop a release?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a pipeline that builds and deploys with no tests, gates or rollback. | Lists build, test and deploy stages for one component only, or names no stop conditions. | Covers both components, with test and security-check gates before deploy to staging, a named stop condition and a rollback approach. | Does everything in three and adds how secrets are handled, how database changes are applied and how pipeline run time and failures are monitored. |

**Monitoring and handover at M5** [MUST] · clause 6.3

Question: Infrastructure code, pipelines and monitoring are handed over at M5. What would you set up for monitoring in Build 1, and what would the handover contain so the receiving team can run it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions monitoring without saying what is monitored, or leaves handover until the end. | Names some monitored items or some handover documents, but not both. | Names monitored items and alerts for the service, database and delivery path, and lists handover contents (runbooks, access, pipeline docs) prepared before M5. | Does everything in three and describes a rehearsed handover with the receiving team and acceptance criteria agreed in advance. |

Red flags: Creates or changes cloud resources by hand outside code.; Plans monitoring and handover documents only in the last phase.; Offers to take on hosting operations beyond the handover.

### Backend engineer

**FastAPI service on PostgreSQL 16** [MUST] · clause 2.3 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: Design the Python 3.12 FastAPI endpoints and the PostgreSQL 16 schema behind the member claims list and claim detail. How do you handle paging, validation and who can see which claims?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints with no schema, paging or access rule. | Describes endpoints and schema but handles only paging or only authorisation, not both. | Gives endpoint and schema design with paging, request validation and a rule that a member sees only their own claims, enforced in the service. | Does everything in three and adds indexes for the access pattern, a plan for schema migrations and error responses that do not leak PHI. |

**Claims status rules and admin screen** [MUST] · clause 2.4 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: The module maps 61 internal adjudication codes to member-friendly status messages and next steps. How would you store the mapping, expose an admin screen for editing it, and handle a code with no mapping?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the mapping or has no handling for an unmapped code. | Stores the mapping in the database but has no editing rules, history or unmapped-code behaviour. | Stores all 61 codes with message and next step in PostgreSQL, restricts admin edits, and shows a safe default message and raises an alert on an unmapped code. | Does everything in three and adds change history for edits, a test that every known code has a mapping and a way to review messages before they go live. |

**Okta OIDC sign-in, application side** [MUST] · clause 2.5 · tests Okta OIDC

Question: Orbitline configures the application side of sign-in through the Client's Okta tenant using OIDC, while the Client's identity team configures Okta. What do you build and what do you ask the identity team for?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot separate application-side work from Okta-side configuration. | Describes the sign-in redirect but misses token validation or the list of requests to the identity team. | Describes the authorisation flow, token validation, mapping the signed-in user to a member or provider record, and the specific settings requested from the identity team. | Does everything in three and adds session expiry and sign-out behaviour, handling for tokens that fail validation, and how members and providers are told apart. |

**Deployment of the service on AWS** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The API runs on ECS Fargate with RDS in the Client's AWS account. What does the service need to behave correctly there, such as configuration, health checks and database connections?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention configuration, health checks or connections. | Mentions one of them without how it would work in ECS Fargate or RDS. | Describes environment-based configuration, a health check endpoint and connection handling suited to RDS, and shuts down cleanly when a task is replaced. | Does everything in three and adds how the service is load-tested for peak use and how secrets stay out of the code. |

Red flags: Proposes building explanation-of-benefits PDF generation in the backend.; Hard-codes status messages or credentials.; Does not enforce member-level access in the service.

### Frontend engineer

**Member portal in React 18 and TypeScript** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: Describe how you would structure the member portal in React 18 and TypeScript for sign-in, the claims list, explanation-of-benefits download and the deductible and out-of-pocket progress view. How do you type and test the data from the API?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names screens but no structure, types or tests. | Describes components but gives no typed API layer or tests. | Describes the component structure, typed API models, loading and error states, and tests for the claims list and progress view. | Does everything in three and adds how a download failure is handled, a shared API client and how PHI is kept out of logs and local storage. |

**Provider portal claim submission and tracking** [MUST] · clause 2.2 · tests React 18, TypeScript

Question: Providers submit claims (the CMS-1500 data set), attach documents and track adjudication status. How would you build the submission form, handle validation, and show a claim that is still being processed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a simple form with no validation or status handling. | Covers validation or status tracking but not both, or ignores attachments. | Covers a multi-section form for the CMS-1500 data set, field validation, document attachment with error handling and a status view that distinguishes pending from failed. | Does everything in three and adds saving drafts, preventing duplicate submission and showing the user what to do when the submission is queued for retry. |

**Accessible components for WCAG 2.2 Level AA** [nice] · clause 2.1

Question: The member portal must conform to WCAG 2.2 Level AA. What do you do while building a claims table and a download button so that screen-reader and keyboard users can use them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says accessibility will be tested later by QA. | Mentions labels or alt text but not keyboard use, focus or table structure. | Describes semantic table markup, keyboard operation, visible focus and a named accessible label and status announcement for the download action. | Does everything in three and adds automated accessibility checks in the build and a plan to fix findings from the QA screen-reader passes. |

Red flags: Treats accessibility as only QA's job.; Stores or logs member data in the browser without need.; Redesigns screens instead of implementing the supplied designs.

### Integration engineer

**SMART Backend Services authentication to Epic FHIR R4** [MUST] · clause A.1 · tests SMART Backend Services authentication, Epic FHIR R4 API

Question: Explain how the integration layer authenticates to the Client's Epic FHIR R4 API using SMART Backend Services. What do you need from the Client, how are credentials stored and rotated, and what happens when authentication fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot describe the SMART Backend Services flow or treats it as a user login. | Describes the system-to-system flow but not credential storage, rotation or failure handling. | Describes the flow, lists what is needed from the Client's Epic team, states how keys and tokens are stored and refreshed, and what the layer does on an authentication failure. | Does everything in three and adds key rotation without downtime and alerts for repeated authentication failure. |

**Paging, retry and mapping in the FHIR read layer** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: The portal reads from Epic in near real time. How do you design paging, retry and the mapping of FHIR R4 resources to the portal data model so that a slow or failing Epic response does not break the member portal?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Calls the API directly from the front-end path with no paging or retry. | Covers paging or retry but not the mapping or what the member sees on failure. | Covers paging through large results, retry with backoff and limits, a documented mapping to the portal data model and a defined member-facing behaviour on failure. | Does everything in three and adds a test with recorded responses, handling for missing or unexpected fields and a latency measure for near real time. |

**Claim write-back with queue and retry** [MUST] · clause A.2 · tests Epic FHIR R4 API

Question: Provider claim submissions are posted to Epic as FHIR Claim resources, and failures must queue and retry without data loss. How would you design this, and how do you avoid posting the same claim twice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Posts directly and returns an error on failure, with no durable queue. | Describes a queue but does not state durability, duplicate prevention or what happens after repeated failure. | Describes a durable queue written before the post, retry with limits, an idempotency key to prevent duplicates and a status the provider can see. | Does everything in three and adds handling for a claim that is permanently rejected, alerts for queue age and a reconciliation check against Epic. |

**Calling the Client's document service** [nice] · clause A.3 · tests Client document service REST endpoint

Question: Explanation-of-benefits PDFs come from the Client's document service through a REST endpoint, and Orbitline does not build PDF generation. How do you integrate it and handle slow or failed responses?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to generate the PDF in the portal or does not handle failure. | Calls the endpoint but sets no timeout, retry or member-facing message. | Calls the endpoint with a timeout and limited retry, passes the document to the member without storing more than needed, and returns a clear error message on failure. | Does everything in three and adds a contract test against the endpoint's documented behaviour and monitoring of its error rate. |

Red flags: Describes SMART Backend Services as a user sign-in flow.; Posts claims to Epic with no durable queue or duplicate protection.; Proposes configuring Epic or building PDF generation.

### QA engineer

**WCAG 2.2 Level AA conformance test plan** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. Describe your test plan for the claims list, claim detail, explanation-of-benefits download and deductible progress screens, and how you decide a criterion fails.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will run an automated scan and report the score. | Lists WCAG principles but does not map them to the named member portal screens. | Maps Level AA criteria to the named screens, combines automated checks with manual checks, and records each failure with the criterion, the screen and the steps to reproduce it. | Does everything in three and says which criteria automation cannot cover, sets severity rules for fixes before UAT and tracks the failures to closure. |

**NVDA and VoiceOver manual screen-reader passes** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: Manual screen-reader passes with NVDA and VoiceOver are required before UAT. Which journeys do you run, and what would you check at each step?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot say how a screen-reader pass differs from an automated scan. | Names the screen readers but runs only one journey or checks only that text is read. | Runs sign-in, claims list, claim detail and download with both screen readers and checks reading order, labels, focus, status messages and error announcements, noting differences between the two. | Does everything in three and adds a repeatable script, pairing results with browser versions and a retest after each fix. |

**Failure triage, fixes and UAT readiness** [nice] · clause 2.7

Question: Orbitline tests conformance and fixes failures before UAT. How do you triage the failures, work with the developers on fixes and show that the member portal is ready for UAT?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports failures and leaves their handling to others with no readiness measure. | Prioritises failures but does not verify fixes or define when testing is complete. | Prioritises by user impact, verifies each fix and runs a regression pass, and states an exit rule such as no open critical failures against Level AA. | Does everything in three and adds accessibility checks that run on every change so regressions are caught before they reach the manual passes. |

Red flags: Relies on automated scanning alone for conformance.; Tests only one screen reader or one journey.; Closes accessibility defects without retesting.

### Data engineer

**Reading AS/400 fixed-width export files** [MUST] · clause 6.2 · tests AS/400 fixed-width export files

Question: Legacy claims history comes as fixed-width export files from the Client's AS/400 claims system. How do you build the parsing, and how do you handle bad records, shifted columns or unusual character data?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes the files are clean and uses no layout definition. | Uses a layout definition but rejects whole files on a bad record and has no record of what failed. | Defines the layout from the Client's file specification, validates record length and types, sends bad records to a reject output with reason and counts them per file. | Does everything in three and adds checks for numeric and date formats and character data, and a way to compare the file control totals against the parsed rows. |

**Mapping, cleansing and loading into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: The ETL jobs map, cleanse and load the claims history into PostgreSQL 16. How do you document the mapping, make a load safe to rerun, and prove the loaded data matches the source?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Loads data with no mapping document, rerun safety or comparison with the source. | Documents the mapping but cannot rerun safely or reconcile afterwards. | Maintains a field-level mapping agreed with the Client, makes loads rerunnable without duplicates, and reconciles row counts and key totals with the source. | Does everything in three and adds sampling of individual claims, a rollback approach and a record of cleansing rules and exceptions for the Client to approve. |

**Dress rehearsals and production load** [MUST] · clause 6.2

Question: Two dress rehearsals run in Build 2 before the production load, and M3 requires the migration dress rehearsal to pass. What are the pass criteria, and what do you record in each rehearsal to be ready for the production load?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats a rehearsal as a copy of the load with no criteria. | States criteria such as row counts but does not record run time or issues for the next rehearsal. | Sets pass criteria (reconciliation, reject rate, run time within the cutover window), records issues and fixes after each rehearsal and has a runbook for the production load. | Does everything in three and adds a go or no-go decision point with the Client, a rollback plan and a check that rehearsal volume matches production volume. |

Red flags: Treats legacy files as clean and does not keep a reject record.; Cannot show how loaded claims reconcile to the source.; Plans the production load without a rehearsed runbook.

### Security engineer

**Penetration-test triage and remediation** [MUST] · clause 7.2

Question: An independent firm engaged by the Client runs the penetration test and Orbitline triages and remediates all critical and high findings before M4. How do you triage a findings report, assign the fixes and show closure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to wait for the final report and has no triage method. | Ranks findings by the firm's severity only and does not assign owners or verify fixes. | Reviews each finding for validity and severity, assigns an owner and a fix, verifies each critical and high finding is closed and records the evidence before M4. | Does everything in three and agrees retest steps with the firm, deals with disputed or duplicate findings and reports status to the delivery manager. |

**HIPAA security risk assessment questionnaire** [MUST] · clause 7.2 · tests HIPAA security risk assessment

Question: You must complete the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control. How do you gather evidence for each section and avoid overstating controls?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Fills in answers from memory with no evidence. | Gathers evidence for one or two sections and answers the rest as assumed. | Takes each of encryption, audit logging and access control, finds evidence (configuration, code or test results), answers only what the evidence supports and lists gaps. | Does everything in three and adds owners and dates for the gaps, reviews with the tech lead and keeps the evidence so answers can be reviewed again. |

**Audit logging with 6-year retention and export** [MUST] · clause 7.3

Question: Audit logs of every member-record view must be kept for 6 years and be exportable for compliance review. What would you log, how would you protect it, and how would a reviewer export it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Logs only sign-ins or logs without who viewed which record. | Logs record views but says nothing on retention, tamper protection or export. | Logs who viewed which member record and when, protects the logs from change, enforces the 6-year retention and describes an export that a reviewer can run. | Does everything in three and adds a test showing every record-view path writes a log entry, and checks the export for completeness and that logs hold no more PHI than needed. |

Red flags: Plans to run the penetration test themselves instead of triaging the independent firm's findings.; Answers the questionnaire with no evidence.; Logs sign-ins only and not member-record views.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has the SOW, staffing plan, phase milestones M1 to M5 and the client contact list, and has held a kickoff with the Client. | Kickoff held with the Client's sponsor; milestone list and contact list stored in the project space. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Reporting rhythm agreed: weekly status format, SteerCo pack template, and a risk and dependency log with owners. | Template for the weekly status and SteerCo pack approved by the sponsor; risk and dependency log has owners and need-by points. | W15 |
| End of week 2 | Fri 22 Jan 2027 | Plan, backlog and architecture sign-off route agreed with the tech lead and Client for M1. | M1 sign-off checklist circulated; the first weekly status issued against the plan. | P1 |
| Day 30 | Tue 09 Feb 2027 | Running a steady weekly status with burn against plan by phase and the Build 1 risks tracked. | Several consecutive weekly statuses issued; burn-versus-plan view shows the variance against the budget. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW and facts, and has access to the code repository, the Client's AWS account details and the Client's technical contacts. | Access confirmed in writing; list of open technical questions raised with the delivery manager. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft architecture covering front end, API, database, AWS deployment and the Epic integration boundary is ready for review. | Architecture draft with component diagram and decision log shared with the team. | W16 |
| End of week 2 | Fri 22 Jan 2027 | Architecture and backlog reviewed with the Client and a code review standard agreed, including audit logging checks. | Written review standard in the repository; M1 sign-off checklist items on architecture closed. | P1 |
| Day 30 | Tue 09 Feb 2027 | Code review running within the agreed turnaround and design checkpoints held with Build 1 developers. | Review turnaround report; recorded design checkpoint notes; decisions logged. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has access to the Client's AWS account at the agreed permission level and to the code repository. | Access confirmed by the Client's AWS contact; access recorded in the project space. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Terraform repository structure, state storage and environment layout agreed with the tech lead. | Terraform repository created with a documented layout and first plan reviewed. | W11 |
| End of week 2 | Fri 22 Jan 2027 | A first environment is defined in code and the pipeline skeleton builds and tests a placeholder service. | A pipeline run is visible and passes; the environment was created from Terraform with no manual steps. | P1 |
| Day 30 | Tue 09 Feb 2027 | Pipeline deploys the front end and API to a staging environment with basic monitoring and alerts. | Successful deploy of both components to staging; alert test shown to the tech lead. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has repository, development environment and the architecture draft, and knows the Build 1 backlog. | Service builds and tests run locally; backlog items assigned. | P2 |
| End of week 1 | Fri 29 Jan 2027 | First FastAPI endpoint with PostgreSQL 16 schema migration merged through code review. | Merged pull request with tests and a migration that runs in the development environment. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Claims status mapping table design agreed, covering the 61 adjudication codes, and the Okta OIDC settings list sent to the Client's identity team. | Mapping design reviewed by the tech lead; written request to the identity team acknowledged. | W4 |
| Day 30 | Tue 23 Feb 2027 | Sign-in against the Client's Okta tenant works in a development environment and the status mapping is served through the API. | Demo of a sign-in and a claim returning a member-friendly status message; tests passing in the pipeline. | W5 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has repository, development environment and the supplied designs, and can run the React app locally. | Local build and tests run; design files confirmed as received from the Client. | P2 |
| End of week 1 | Fri 29 Jan 2027 | Component structure, typed API client and shared layout are agreed with the tech lead. | Short design note reviewed; first shared component merged with tests. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Claims list screen is built against API contracts, with loading and error states and keyboard operation. | Screen demonstrated against a stub API; component tests pass in the pipeline. | W1 |
| Day 30 | Tue 23 Feb 2027 | Member claim detail and deductible progress screens are working in the development environment ahead of the provider portal work. | Demo to the tech lead and QA; open accessibility issues from QA logged and assigned. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has the SOW integration clauses, the repository and a list of what is needed from the Client's Epic team and document service team. | Request list sent to the delivery manager and acknowledged by the Client contacts. | P2 |
| End of week 1 | Fri 29 Jan 2027 | Design of the FHIR R4 read layer is drafted: authentication, paging, retry and mapping to the portal data model. | Design note reviewed by the tech lead and the mapping table started. | W7 |
| End of week 2 | Fri 05 Feb 2027 | SMART Backend Services authentication is working against the Client's non-production Epic endpoint, or a dated blocker is raised. | A token request succeeds in the test environment, or the blocker is logged in the dependency log with an owner. | W7 |
| Day 30 | Tue 23 Feb 2027 | First FHIR read mapped to the portal model and the document service call for explanation-of-benefits working in a development environment. | Demo showing a mapped claim from Epic data and a document returned from the REST endpoint; tests pass in the pipeline. | W9 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has the SOW accessibility clause, the supplied designs and access to the staging and test environments. | Access confirmed; accessibility requirement summarised in the project space. | P2 |
| End of week 1 | Fri 29 Jan 2027 | Draft WCAG 2.2 Level AA test plan for the member portal screens, with automated and manual checks and the severity rules. | Test plan reviewed by the tech lead and the delivery manager. | W6 |
| End of week 2 | Fri 05 Feb 2027 | Screen-reader setup ready for NVDA and VoiceOver, with a first script for sign-in and the claims list. | Both screen readers run on test devices; the first script is run and notes recorded. | W6 |
| Day 30 | Tue 23 Feb 2027 | Accessibility checks are run on completed Build 1 screens and findings are raised with developers. | Findings logged with criterion and reproduction steps; automated checks running in the pipeline. | P2 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Has the SOW migration clause, repository and the Client's contact for the AS/400 exports. | Contact confirmed; list of questions about the exports sent. | P3 |
| End of week 1 | Fri 26 Mar 2027 | Sample fixed-width files and their layout specification received, and the field-level mapping started. | Sample files stored securely under the Client's agreed handling; first mapping draft shared. | W10 |
| End of week 2 | Fri 02 Apr 2027 | Parser for the sample files runs with a reject output and per-file counts. | Parse run report showing record counts and rejects with reasons. | W10 |
| Day 30 | Tue 20 Apr 2027 | Load into a PostgreSQL 16 test database works and is rerunnable, with reconciliation checks, ready for the first dress rehearsal. | Reconciliation report matches the source totals; rehearsal plan and pass criteria agreed with the Client. | P3 |

### Security engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Has the SOW security clauses, the architecture draft and the questionnaire from the Client. | Questionnaire and clauses stored in the project space; owner for each section named. | P3 |
| End of week 1 | Fri 26 Mar 2027 | Audit logging requirement turned into a specification covering what is logged, retention and export. | Specification reviewed by the tech lead and the backend engineer. | W14 |
| End of week 2 | Fri 02 Apr 2027 | Evidence list started for encryption, audit logging and access control questionnaire sections, with gaps noted. | Evidence tracker with a source for each answer and a gap list with owners. | W13 |
| Day 30 | Tue 20 Apr 2027 | Triage process for penetration-test findings agreed with the tech lead and delivery manager, and audit logging verified in a test environment. | Written triage process with owners and closure evidence rules; test showing a record view creating an audit entry. | W12 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 7.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
