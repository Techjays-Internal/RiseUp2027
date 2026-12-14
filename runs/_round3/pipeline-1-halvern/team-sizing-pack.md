# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:42 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **167.5 person-weeks** against the SOW estimate of 147.5 (+13.6%).
- **Budget flag:** Plan is 13.6% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10.25 FTE** in P2.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | · | · | 1 | 12 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | senior | · | 3 | 1.75 | · | · | 34.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5, 7.3 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.75 | 1.5 | 1.5 | · | 26 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1, A.3 |
| QA engineer | mid | · | 1.5 | 1.5 | 1 | 0.5 | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Data engineer | senior | · | · | 1.5 | 1.5 | 1.5 | 15 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| Security engineer | senior | · | · | · | 1 | · | 2 | Mon 03 May 2027 | Mon 12 Apr 2027 | 7.2 |
| **Team FTE** | | **3** | **10.25** | **9.25** | **7** | **5** | **167.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design and design system (supplied by Fernhill Studio) | UX designer | third party owned | 2.6 |
| Configuration inside Epic | Platform admin | client owned | 5.3 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | later phase | 6.5 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service or tooling should Orbitline use for the build and release pipelines (the SOW names none)? (blocks: DevOps engineer)
- **Monitoring tool:** Which monitoring and alerting tool should be set up, and does Tessaro Cloud require a specific one for handover? (blocks: DevOps engineer)
- **Accessibility test tooling:** Which automated accessibility testing tools are expected for the WCAG 2.2 AA conformance checks? (blocks: QA engineer)

## Workstreams found in the SOW

- **W1 Member portal (claims, EOB download, deductible and out-of-pocket progress)** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18 with TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W2 Provider portal (claim submission, attachments, adjudication tracking)** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18 with TypeScript, CMS-1500 data set  
  > A responsive web application in the same codebase where providers submit claims
- **W3 Portal API backend service** (Backend engineer, L, P2, P3) · clause 2.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin mapping screen** (Backend engineer, M, P2) · clause 2.4 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta (OIDC)  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W6 Member-record view audit logging, 6-year retention and export** (Backend engineer, S, P2, P3) · clause 7.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W7 Epic FHIR integration layer (near-real-time read, claim write-back with queue and retry)** (Integration engineer, L, P2, P3, P4) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping
- **W8 Explanation-of-benefits PDF retrieval from the Client's document service** (Integration engineer, S, P2) · clause A.3 · stack: Client document service REST endpoint  
  > Orbitline calls its REST endpoint and does not build PDF generation.
- **W9 Legacy claims history ETL (about 22 million rows, two dress rehearsals, production load)** (Data engineer, L, P3, P4, P5) · clause 6.2 · stack: PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W10 Accessibility testing and fixes (WCAG 2.2 AA, automated and screen-reader)** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT
- **W11 Infrastructure as code, CI/CD pipelines and monitoring, handed over at M5** (DevOps engineer, M, P1, P2, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W12 Penetration-test triage and remediation, HIPAA security risk assessment questionnaire** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W13 Delivery management (plan, weekly status, SteerCo pack)** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W14 Technical leadership (architecture decisions and code review)** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Plan, budget and milestone control** [MUST] · clause 4.1

Question: The staffing plan for ClaimsBridge is 13.6% over the SOW estimate, and M3 requires both the provider portal feature-complete and a passed migration dress rehearsal. Walk us through what you do before kickoff and how you keep M3 credible.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no concrete action on the overrun, or says the team will absorb it without naming scope, hours or a change request. | Names trimming scope or raising a change request but does not tie it to specific workstreams or to M3's two conditions. | Names the overrun decision (trim named workstreams or raise a change request) before kickoff, and lists the M3 conditions with an owner and a check date for each. | Does everything in three, and also sets an early-warning trigger such as hours burned against phase, and states what is cut first if the trigger fires. |

**Client-side dependency and open-question management** [MUST] · clause 2.5

Question: The Client's identity team configures Okta and the Client's Epic team owns Epic configuration, while the CI/CD service, monitoring tool and accessibility test tooling are still open questions. How do you track and chase these so they do not stall the build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats these as the engineers' problem and describes no tracking or escalation. | Keeps a list of dependencies but gives no owner, needed-by date or escalation route. | Logs each dependency with a Client owner and a needed-by date tied to a phase, and escalates unanswered items through the SteerCo or named sponsor. | Does everything in three, and also states the schedule impact of each late answer and agrees a fallback assumption with the Client in writing. |

**Weekly status and SteerCo pack** [MUST] · clause 4.1

Question: You are accountable for weekly status and the SteerCo pack on ClaimsBridge. What goes into the pack for a week when the Epic FHIR integration is behind but the member portal is on track?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic status report with no mention of the integration delay or its consequences. | Reports the delay but gives no impact on a milestone, no recovery action and no decision needed. | Reports the delay with the affected milestone, a recovery action with an owner, and the specific decision requested from the SteerCo. | Does everything in three, and also shows the trend over previous weeks and presents options with cost and schedule effects. |

**UAT exit, go-live and hypercare coordination** [nice] · clause 4.1

Question: M4 is UAT exit and security sign-off, and M5 is go-live then hypercare exit. How do you run the final phases so that go-live is a decision with explicit criteria rather than a date?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes go-live as following the calendar with no criteria. | Lists some criteria, such as UAT defects closed, but not security sign-off or the migration load. | Lists go/no-go criteria covering UAT exit, security sign-off and the migration, names who decides, and defines what hypercare exit means. | Does everything in three, and also defines a rollback or hold decision point and the daily hypercare reporting routine. |

Red flags: Cannot say what the weekly status would show beyond percent complete; Accepts the plan overrun without proposing a decision; Treats Client-owned work as something Orbitline will quietly do itself

### Tech lead

**Architecture decisions for the portal** [MUST] · clause 4.2

Question: Member and provider portals share one codebase, the backend is FastAPI with PostgreSQL 16 as system of record, and Epic data arrives through our own integration layer. What architecture decisions must be signed off at M1 and why?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists technologies from the SOW without naming any decision or trade-off. | Names decisions such as module boundaries but gives no reasoning tied to this project's constraints. | Names at least three decisions (for example the shared-codebase structure, the boundary of the Epic integration layer, and what is stored locally versus read from Epic) and gives a reason for each. | Does everything in three, and also records the decisions with alternatives rejected and states which decision is hardest to reverse. |

**Code review standard** [MUST] · clause 7.3

Question: In review you see a FastAPI endpoint that returns a member's claim record but does not write an audit entry. What do you do, and what checks do you want every pull request to pass for this project?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Approves with a comment or does not link the missing audit entry to a requirement. | Flags the missing audit entry but gives no project-wide checklist. | Blocks the change citing the requirement that every member-record view is audit-logged and retained for 6 years, and lists the checks every PR must pass. | Does everything in three, and also proposes an automated test or shared dependency that makes unaudited record access hard to write. |

**Cross-cutting technical risk on the Epic integration** [MUST] · clause A.1

Question: The Epic FHIR integration offers near-real-time reads and claim write-back with a queue and retry. Which failure modes would you make the team design for before M2, and how would you check they have?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says Epic should be reliable or that the team will test it. | Names a failure such as timeouts but gives no handling design or check. | Names at least three failure modes (for example token expiry, partial paging, duplicate write-back after retry) with the intended handling and how a review would verify it. | Does everything in three, and also defines what the portal shows members when Epic data is stale and who decides that wording. |

**Handover readiness** [nice] · clause 6.3

Question: Infrastructure as code, CI/CD pipelines and monitoring are handed over at M5. What would you review during the build so the handover needs no rework?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans handover documentation only at the end. | Mentions documentation during the build but names no specific artefacts. | Names artefacts to review before M5 (for example runbooks, pipeline definitions, alert ownership) and a date-independent check, such as a Client engineer deploying from them unaided. | Does everything in three, and also assigns who on the Client side accepts each artefact and records the acceptance. |

Red flags: Makes architecture decisions without recording reasons; Reviews code only for style, not for requirements such as audit logging; Cannot explain what the team owns versus what the Client owns

### DevOps engineer

**AWS topology in the Client's account** [MUST] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: ClaimsBridge runs on ECS Fargate, RDS, S3 and CloudFront in the Client's own AWS account and holds claims data. Sketch the layout and say how you would separate environments and limit access.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the AWS services without saying how they connect or how access is limited. | Connects the services but treats environments and access control generically. | Shows how CloudFront, ECS Fargate, RDS and S3 connect, separates environments, and states least-privilege access and encryption for claims data in the Client's account. | Does everything in three, and also covers how the Client's own team gets access and what you would ask the Client's cloud owner before starting. |

**Terraform for repeatable infrastructure and handover** [MUST] · clause 6.3 · tests Terraform

Question: You set up the infrastructure as code in Terraform and hand it over at M5. How do you structure the code, state and changes so another team can run it without you?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes writing Terraform without structure, state handling or review. | Mentions modules or remote state but not how changes are reviewed or applied. | Describes modules per environment, shared remote state with locking, plan review before apply, and a handover walk-through where the receiving team applies a change. | Does everything in three, and also covers drift detection and how secrets are kept out of the code. |

**Tool-neutral CI/CD pipeline design** [MUST] · clause 6.3

Question: The SOW names no CI/CD service. Describe the build and release pipeline stages for the React frontend and the FastAPI service in a way that works on whichever service the Client picks.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a favourite product or gives only the words build and deploy. | Lists stages for one component only, or omits tests or promotion. | Lists stages for both components (build, test, package, deploy to staging, approval, production) and says what would change with each choice of service. | Does everything in three, and also defines rollback, deployment evidence for compliance review, and how database changes are released. |

**Monitoring and alerting handover** [nice] · clause 6.3

Question: The monitoring tool is not yet chosen and must be handed over at M5. What would you monitor on ClaimsBridge and how do you make the setup survive the tool decision?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says monitor CPU and memory only. | Lists several signals but with no alert thresholds or owners. | Lists signals for the portal, API, database and the Epic integration, with an alert, an owner and a response for each, independent of the tool. | Does everything in three, and also defines service-level targets and an alert review during hypercare. |

Red flags: Insists on a particular CI/CD or monitoring product before the Client has chosen; Makes changes by hand in the console rather than in code; Does not ask who will own the infrastructure after handover

### Backend engineer

**FastAPI service design** [MUST] · clause 2.3 · tests Python 3.12 with FastAPI

Question: Design the Python 3.12 FastAPI service behind the member and provider portals. How do you structure routes, validation, error handling and tests for claims endpoints?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints without validation, error handling or tests. | Covers validation and errors but not how the service is layered or tested. | Describes typed request and response models, separation of route, service and data layers, a consistent error format, and tests for the claims endpoints. | Does everything in three, and also covers pagination for large claim lists, concurrency behaviour and API versioning for the two portals. |

**PostgreSQL 16 as system of record, with audit retention** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Every member-record view must be audit-logged, retained for 6 years and be exportable for compliance review. How do you model and store this in PostgreSQL 16 and make the export reliable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says logs go into a table with no retention or export approach. | Designs an audit table but ignores growth over 6 years or export. | Designs an append-only audit table with who, what, when and which record, plans for growth over 6 years (such as partitioning), and describes an export with a defined format and a test. | Does everything in three, and also protects the log from edits, controls who can export, and explains how the audit write cannot be skipped by a code path. |

**Configurable adjudication-code mapping** [MUST] · clause 2.4 · tests Python 3.12 with FastAPI, PostgreSQL 16

Question: The rules module maps the Client's 61 internal adjudication codes to member-friendly status messages, with an admin mapping screen. How do you store and apply the mappings, and what happens with an unmapped code?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the mapping or does not handle an unmapped code. | Stores the mapping in the database but does not cover unmapped codes or change tracking. | Stores the mappings in PostgreSQL, applies them in the API, defines a safe default for an unmapped code with an alert, and records who changed a mapping. | Does everything in three, and also adds validation so all 61 codes are covered before a mapping set goes live, with the ability to roll back. |

**Okta OIDC sign-in, application side** [nice] · clause 2.5 · tests Okta (OIDC)

Question: The Client's identity team configures Okta and you configure the application side using OIDC. How do you validate tokens and separate member from provider access, and what do you need from the identity team?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says Okta handles sign-in and names no application checks. | Describes the sign-in flow but not token validation or role separation. | Describes the OIDC flow, validates issuer, audience, signature and expiry, maps Okta claims to member and provider access, and lists what is needed from the identity team. | Does everything in three, and also covers session expiry, sign-out and behaviour when Okta is unavailable. |

Red flags: Treats the audit log as optional or best effort; Cannot explain how an unmapped adjudication code is handled; Proposes configuring Okta itself rather than the application side

### Frontend engineer

**Member portal in React 18 and TypeScript** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: Build the member portal screens for claims, EOB download and deductible and out-of-pocket progress in React 18 with TypeScript. How do you structure data fetching, types and loading and error states?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes screens only, with no typing, data handling or error states. | Uses types and fetching but does not handle loading and failure states. | Types the API responses, separates data fetching from components, and handles loading, empty and error states for claims, EOB download and progress bars. | Does everything in three, and also covers caching, partial failure on one panel and tests of the main member journeys. |

**Provider claim submission using the CMS-1500 data set** [MUST] · clause 2.2 · tests React 18 with TypeScript, CMS-1500 data set

Question: Providers submit claims using the CMS-1500 data set in the same codebase as the member portal. How do you build the form, validation and attachments, and share code without coupling the two portals?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Builds a single long form with no validation approach or code-sharing plan. | Validates fields but does not address attachments or sharing. | Splits the CMS-1500 fields into sections with typed validation, handles attachment upload and failures, and shares components through a common module with separate member and provider entry points. | Does everything in three, and also preserves partial input, shows server-side validation errors against the right fields and sets rules for what the shared module may contain. |

**Adjudication tracking and attachments for providers** [nice] · clause 2.2 · tests React 18 with TypeScript

Question: Providers track adjudication status after submission. How would you show status changes and what would you do when the status shown is out of date?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Shows the status as returned with no handling of staleness. | Shows the status and a refresh action but gives no timing or freshness information. | Shows status with a last-updated time, a refresh behaviour and a clear message when data cannot be loaded. | Does everything in three, and also distinguishes pending from failed submissions and gives providers a next action for each status. |

**Responsive, accessible implementation of supplied designs** [nice] · clause 2.1 · tests React 18 with TypeScript

Question: The portal must be responsive and designs are supplied. A supplied design has a custom dropdown that cannot be used by keyboard. What do you do?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Implements the design as given or says it is the designer's problem. | Notices the problem but only suggests testing later. | Builds the dropdown with keyboard and focus support, tests it by keyboard, and raises the gap with the design owner through the tech lead. | Does everything in three, and also proposes a reusable accessible component and a review checklist used on every screen. |

Red flags: Uses any for API types or ignores TypeScript errors; Duplicates code between the member and provider portals instead of sharing; Does not handle failed API calls in the UI

### Integration engineer

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: Explain how SMART Backend Services authentication works for our service calling Epic, and what you would build and test around token handling.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes user login or a static API key. | Mentions a signed assertion and access token but not renewal or storage. | Describes registering a client and key, signing a JWT assertion to get an access token, caching it until expiry and renewing it, and tests expiry and rejection. | Does everything in three, and also covers key rotation, secret storage and how scopes are limited to the resources needed. |

**FHIR R4 read and mapping** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: You read Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit from the Epic FHIR R4 API in near real time. How do you handle paging and map these resources to the portal data model?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it calls the API and stores the result with no paging or mapping approach. | Handles paging but maps fields informally without handling missing values. | Follows page links until complete, maps each named resource to defined portal fields, and handles missing or unexpected values with logging. | Does everything in three, and also uses contract tests with sample resources and limits calls so near-real-time reads do not overload Epic. |

**Claim write-back with queue and retry** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: Provider claims are written back to Epic through a queue with retry. How do you stop duplicates, handle permanent failure and let someone see what is stuck?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries until it works without limits or duplicate protection. | Uses retries with backoff but cannot explain duplicates or permanent failures. | Uses an idempotency key per claim, retries with backoff and a limit, moves permanent failures to a visible failed state, and exposes queue status for support. | Does everything in three, and also explains ordering, reprocessing after fixes and how the provider is told of the outcome. |

**EOB PDF retrieval from the document service** [nice] · clause A.3 · tests Client document service REST endpoint

Question: EOB PDFs come from the Client's document service REST endpoint. How do you retrieve them for a member, and what happens when the endpoint is slow or returns an error?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Calls the endpoint with no timeout or failure handling. | Sets a timeout but does not say what the member sees or how access is checked. | Checks the member may view that EOB, calls the endpoint with timeout and limited retry, and returns a clear error the portal can show. | Does everything in three, and also streams the file without storing it unnecessarily and logs each retrieval for audit. |

Red flags: Does not know how a token is obtained or renewed; Retries writes with no duplicate protection; Assumes Epic data is always complete and well formed

### QA engineer

**WCAG 2.2 Level AA test approach** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA and the automated tools are not yet chosen. How do you plan the conformance testing, and what do automated checks not cover?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says run an automated scan and fix what it reports. | Names a mix of automated and manual testing but gives no scope or criteria. | Plans automated checks plus manual checks per page and journey against WCAG 2.2 AA success criteria, and names what automation misses (such as focus order and meaningful labels). | Does everything in three, and also defines tool-selection criteria, a coverage matrix of journeys against criteria, and how results feed the fix cycle. |

**Screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: Before UAT you run manual screen-reader passes with NVDA and VoiceOver. Which member journeys do you test, and what do you record for each failure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says test with a screen reader without naming journeys or what is recorded. | Names journeys but uses one screen reader or records failures informally. | Tests sign-in, claim list, claim detail, EOB download and deductible progress with both NVDA and VoiceOver, and records screen, steps, what was announced and the expected result. | Does everything in three, and also tests error and form-validation messages and notes differences between the two screen readers. |

**Defect triage and fix verification** [nice] · clause 2.7

Question: Accessibility failures are fixed before UAT. How do you rank them, confirm a fix and show that no new failure was introduced?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Closes defects when the developer says they are fixed. | Retests the fixed item only, with no ranking. | Ranks failures by user impact, retests the fix with the same tool and steps, and reruns the affected journey for regressions. | Does everything in three, and also adds automated checks for repeated failure patterns and reports remaining failures to the tech lead at each phase. |

Red flags: Treats an automated scan result as proof of WCAG conformance; Tests with only one screen reader; Names a specific automated tool as required before the Client decides

### Data engineer

**ETL design for about 22 million rows into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: You build jobs to map, cleanse and load about 22 million rows of legacy claims history into PostgreSQL 16. How do you design the load so it can be repeated and finishes within a cutover window?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single script that loads everything in one go. | Uses batches but cannot explain restart or how the load time is estimated. | Uses batched, restartable stages (extract, transform, load), measures throughput in a rehearsal to estimate the production window, and handles indexes and constraints around the load. | Does everything in three, and also designs the job to be safely rerun without duplicates and tunes it from rehearsal measurements. |

**Cleansing rules and reconciliation** [MUST] · clause 6.2

Question: How do you prove the loaded claims history matches the legacy source, and what do you do with rows that fail cleansing?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Compares total row counts only. | Compares counts and some sums but has no plan for rejected rows. | Reconciles counts and key totals per table, writes rejected rows with reasons to a reviewable store, and agrees acceptable rejection levels with the Client. | Does everything in three, and also samples records end to end and produces a signed reconciliation report after each rehearsal. |

**Dress rehearsals and production load runbook** [MUST] · clause 6.2

Question: There are two dress rehearsals before the production load, and M3 needs a passed rehearsal. What defines a pass, and what is in the production runbook?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a rehearsal passes if the job finishes. | Defines a pass by completion and time but not data quality or rollback. | Defines pass criteria (completion, time within window, reconciliation within agreed limits), and a runbook with steps, owners, a go or stop point and a rollback. | Does everything in three, and also uses the first rehearsal's findings to change the second and records the changes. |

**Mapping to the portal data model** [nice] · clause 6.2 · tests PostgreSQL 16

Question: Legacy fields do not always match the portal data model. How do you document and agree the mapping and handle fields that have no target?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Maps fields in code with no documentation. | Documents the mapping but without Client review or handling of unmapped fields. | Keeps a field-level mapping document reviewed by the Client, with a decision recorded for each unmapped field. | Does everything in three, and also generates tests from the mapping document so code and document cannot drift. |

Red flags: Plans only one full load and no rehearsal learning; Cannot say how rejected rows will be reviewed; Reconciles only by row count

### Security engineer

**Penetration-test finding triage** [MUST] · clause 7.2

Question: An independent firm engaged by the Client runs the penetration test and we triage the findings. How do you assess severity and decide what must be fixed before M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts the firm's ratings without review or discussion. | Reviews ratings but does not link them to this portal's data or architecture. | Reviews each finding against how the ClaimsBridge portal handles claims data, confirms or disputes severity with reasons, and lists every critical and high finding as must-fix before M4. | Does everything in three, and also groups findings by root cause and states a time-boxed plan and owner for each. |

**Remediation and evidence for sign-off** [MUST] · clause 7.2

Question: All critical and high findings must be remediated before M4. How do you confirm each fix and what evidence goes to the security sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Marks a finding closed when the developer reports it fixed. | Retests some fixes and keeps no record. | Retests every critical and high fix against the original finding, records the evidence per finding, and lists any accepted residual risk with the approver. | Does everything in three, and also asks the independent firm to verify the fixes and tracks regression after the retest. |

**HIPAA security risk assessment questionnaire** [MUST] · clause 7.2

Question: You complete the HIPAA security risk assessment questionnaire for ClaimsBridge. How do you collect accurate answers and handle a question where the project falls short?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers from memory or generically and marks everything compliant. | Gathers some input from the team but cites no evidence for answers. | Gets answers from the owners of each area, attaches evidence such as design documents and test results, and records a gap with a remediation owner. | Does everything in three, and also identifies which gaps are Client-owned, raises them with the delivery manager, and keeps the answers current through go-live. |

Red flags: Treats the penetration test as a formality; Marks a gap as accepted without naming an approver; Offers to run the independent test itself

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Read the SOW, staffing plan and open questions Q1 to Q3, and meet the Client sponsor. | A one-page summary of milestones M1 to M5, the staffing plan and the open questions is shared with the tech lead and the sponsor. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Issue the delivery plan with the plan-overrun decision and a dependency log with Client owners. | The plan and the dependency log are shared with the tech lead and the sponsor, and the overrun decision is recorded. | W13 |
| End of week 2 | Fri 22 Jan 2027 | Run the first weekly status and agree the SteerCo pack format. | The first status report is sent and the SteerCo pack template is approved by the sponsor. | W13 |
| Day 30 | Tue 09 Feb 2027 | Have a stable reporting routine with all open questions answered or escalated. | Four consecutive status reports exist, and each open question has an answer or a logged escalation. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Read the SOW technical clauses and get access to repositories and the Client's environments. | Access is confirmed in writing and a list of architecture questions is sent to the delivery manager. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft the architecture decisions for M1 including the shared codebase and the Epic integration boundary. | A decision log with reasons and rejected alternatives is circulated to the team. | W14 |
| End of week 2 | Fri 22 Jan 2027 | Set the code review standard including the audit-logging check and get the architecture signed off. | The review checklist is in the repository and the Client sign-off for M1 is recorded. | W14 |
| Day 30 | Tue 09 Feb 2027 | Review pull requests across all active roles against the standard. | Every merged pull request shows a review against the checklist, and the decision log is up to date. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Get access to the Client's AWS account with agreed least-privilege roles. | Access is confirmed by the Client's cloud owner and the roles are listed in the handover notes. | W11 |
| End of week 1 | Fri 15 Jan 2027 | Create the first Terraform code and remote state for a development environment. | A reviewed Terraform plan and apply create the development environment from the repository alone. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Document pipeline stages for both components, neutral to the open CI/CD decision. | A pipeline design document is approved by the tech lead and sent to the Client with the question on the CI/CD service. | W11 |
| Day 30 | Tue 09 Feb 2027 | Have a working staging environment with a pipeline and basic monitoring on the agreed tools. | A change merged to the main branch reaches staging through the pipeline and the monitoring tool decision is recorded. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Set up the local environment and read clauses 2.3 to 2.5 and 7.3. | The FastAPI service starts locally against PostgreSQL 16 and questions on the clauses are logged. | W3 |
| End of week 1 | Fri 29 Jan 2027 | Deliver the first claims endpoint with tests and an audit entry on each member-record view. | The merged pull request includes tests showing an audit row is written on each view. | W6 |
| End of week 2 | Fri 05 Feb 2027 | Build the first version of the adjudication-code mapping store and Okta sign-in against the identity team's test setup. | A mapping can be changed without a code release, and a test user signs in through Okta. | W4 |
| Day 30 | Tue 23 Feb 2027 | Complete the core claims API and the audit export for the member portal. | The frontend consumes the API in staging, and a sample audit export is reviewed by the tech lead. | P2 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Set up the React 18 and TypeScript project and review the supplied designs. | The application runs locally and a list of design questions is sent to the tech lead. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Build the sign-in shell and claims list against the API contract. | The claims list renders from mocked responses with typed models and loading and error states. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Build claim detail with EOB download and deductible progress. | The screens are demonstrated to the tech lead with keyboard navigation working. | W1 |
| Day 30 | Tue 23 Feb 2027 | Run the member journeys against the real API in staging and prepare the shared module for the provider portal. | The member journeys work in staging and the shared module structure is agreed in review. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Read Appendix A and get the Client's Epic sandbox details and contacts. | Sandbox access details and a named contact in the Client's Epic team are recorded in the dependency log. | W7 |
| End of week 1 | Fri 29 Jan 2027 | Obtain a token using SMART Backend Services against the sandbox. | A test run shows a token obtained, cached and renewed after expiry. | W7 |
| End of week 2 | Fri 05 Feb 2027 | Read each of the five named FHIR resources with paging and map them to the portal model. | Contract tests with sample resources pass for Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit. | W7 |
| Day 30 | Tue 23 Feb 2027 | Demonstrate EOB PDF retrieval from the document service endpoint and the design for the write-back queue. | A member can download an EOB in staging and the queue design is approved by the tech lead. | W8 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Read clause 2.7 and set up NVDA and VoiceOver test machines. | Both screen readers run on test devices and a short set-up note is shared with the tech lead. | W10 |
| End of week 1 | Fri 29 Jan 2027 | Draft the accessibility test plan with a journey-to-criteria matrix, neutral on tools. | The plan is reviewed by the tech lead and the open question on test tooling is sent to the Client. | W10 |
| End of week 2 | Fri 05 Feb 2027 | Run the first manual accessibility checks on early member portal screens. | Defects with screen, steps and announced output are logged and assigned to the frontend engineer. | W10 |
| Day 30 | Tue 23 Feb 2027 | Complete a first full pass of the member journeys with both screen readers and the agreed automated checks. | A report lists results per journey, and every failure has an owner and a retest date. | P3 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Get access to the legacy claims history extract and read clause 6.2. | Read access is confirmed and the Client's data contact is named in the dependency log. | W9 |
| End of week 1 | Fri 26 Mar 2027 | Profile the legacy data and draft the field-level mapping. | A profiling summary and a draft mapping document are shared with the tech lead and the Client. | W9 |
| End of week 2 | Fri 02 Apr 2027 | Run the first load of a sample into PostgreSQL 16 with reconciliation. | The sample loads with a reconciliation report and a rejected-rows file with reasons. | W9 |
| Day 30 | Tue 20 Apr 2027 | Complete the first full dress rehearsal and a measured estimate of the production load window. | A rehearsal report shows timing, reconciliation results and changes for the next rehearsal. | P3 |

### Security engineer (starts Mon 03 May 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 03 May 2027 | Get access to architecture documents, the penetration-test scope and the HIPAA questionnaire. | A list of received documents is confirmed by the tech lead and the delivery manager. | W12 |
| End of week 1 | Fri 07 May 2027 | Set up the finding tracker and a severity review procedure with the tech lead. | The tracker exists with fields for severity, owner, fix and retest evidence, and the procedure is approved. | W12 |
| End of week 2 | Fri 14 May 2027 | Triage the first findings from the independent firm and agree the must-fix list. | Every critical and high finding has a confirmed severity, an owner and a fix plan in the tracker. | P4 |
| Day 30 | Tue 01 Jun 2027 | Retest remediated findings and complete the HIPAA questionnaire with evidence. | Retest evidence is attached per finding and the completed questionnaire is delivered for sign-off. | P4 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
