# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:37 · model `haiku`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **160 person-weeks** against the SOW estimate of 147.5 (+8.5%).
- Peak: **10.25 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 9 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | · | · | · | 1 | 4 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 2 | 1 | · | · | 22 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 2 | 3 | · | · | 34 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.5, A.1, A.2, A.3 |
| QA engineer | mid | · | 1.25 | 1.75 | 1 | 0.5 | 23.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Security engineer | senior | · | 1 | · | 1.25 | · | 10.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 7.2, 7.3 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| **Team FTE** | | **3** | **9.25** | **10.25** | **4.25** | **5** | **160** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design services | UX designer | out of scope | 2.6 |
| Design system and final screen designs for both portals (supplied by Fernhill Studio) | - | third party owned | 2.6 |
| Configuration inside Epic | - | client owned | 5.3 |
| Okta tenant configuration | - | client owned | 2.5 |
| PDF generation for explanation-of-benefits documents | Backend engineer | out of scope | A.3 |
| iOS and Android mobile applications | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| Hosting operations after hypercare (Tessaro Cloud) | - | third party owned | 6.3 |
| UAT testers (minimum 6) for Weeks 17–18 | - | client owned | 5.4 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service should the release pipelines run on? Clause 6.3 requires CI/CD pipelines but names no tool. (blocks: DevOps engineer)
- **Monitoring tooling:** Which monitoring and alerting tool should be used? Clause 6.3 requires monitoring but names no tool. (blocks: DevOps engineer)
- **ETL tooling for legacy migration:** Which tool or framework should build the extract-transform-load jobs for the AS/400 history load? Clause 6.2 names none. (blocks: Data engineer)
- **Automated accessibility testing tool:** Which automated accessibility scanner should be used before the screen-reader passes? Clause 2.7 says 'automated tools' without naming one. (blocks: QA engineer)
- **Retry queue for failed FHIR submissions:** Which queue or persistence mechanism should hold failed Claim submissions until retry? Appendix A.2 requires queuing without naming a service. (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Member portal** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18, TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims, download explanation-of-benefits PDFs
- **W2 Provider portal** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > A responsive web application in the same codebase where providers submit claims (CMS-1500 data set), attach documents
- **W3 Portal API** (Backend engineer, M, P2, P3) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2) · clause 2.4 · stack: Python 3.12, FastAPI  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Okta OIDC sign-in (application side)** (Integration engineer, S, P2) · clause 2.5 · stack: Okta (OIDC)  
  > Member and provider sign-in through the Client's existing Okta tenant using OIDC
- **W6 Accessibility conformance testing and fixes** (QA engineer, M, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > The member portal must conform to WCAG 2.2 Level AA.
- **W7 Epic FHIR read integration** (Integration engineer, L, P2, P3) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping
- **W8 Epic FHIR claim submission write-back with queue and retry** (Integration engineer, L, P3) · clause A.2 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss.
- **W9 Explanation-of-benefits document service integration** (Integration engineer, S, P2) · clause A.3 · stack: Client document service REST endpoint  
  > Explanation-of-benefits PDFs are generated by the Client's existing document service; Orbitline calls its REST endpoint
- **W10 Legacy claims history ETL and dress rehearsals** (Data engineer, L, P3, P5) · clause 6.2 · stack: PostgreSQL 16, AS/400 fixed-width claims history export files  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W11 Infrastructure as code, CI/CD pipelines and monitoring, handed over at M5** (DevOps engineer, M, P1, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W12 Audit logging of member-record views, 6-year retention and export** (Security engineer, M, P2) · clause 7.3  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W13 Penetration-test triage and remediation of critical and high findings** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W14 HIPAA security risk assessment questionnaire** (Security engineer, S, P4) · clause 7.2 · stack: HIPAA security risk assessment questionnaire  
  > Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control.
- **W15 Delivery management, plan, weekly status and SteerCo pack** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W16 Technical lead: architecture decisions and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Plan and SteerCo reporting against M1 to M5** [MUST] · clause 4.1

Question: The plan runs five phases to go-live (M5) with M3 requiring the provider portal feature-complete and the migration dress rehearsal passed. How would you structure the weekly status and the SteerCo pack so that a slip on M3 is visible to the SteerCo before it becomes a missed milestone?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes status only as task lists or effort logs, with no link to milestones M1 to M5 or to phase end points. | Names the phases and milestones and a weekly status format, but does not say how a slip on M3 reaches the SteerCo or who acts on it. | Names the five phases and milestones M1 to M5, sets a weekly status format that tracks each milestone's RAG status, and explains how an M3 or dress-rehearsal slip becomes a SteerCo decision with a named owner. | Meets the three bar and also names the client-owned inputs needed ahead of M4, with the escalation path and the phase by which each is needed. |

**Tracking client-owned dependencies** [MUST] · clause 4.1

Question: Which inputs does the SOW place with the client, and which of them does the plan depend on before the UAT exit at M4? How would you track them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot name any client-owned input, or treats every dependency as Orbitline delivery risk. | Names one client-owned input but does not link it to a phase or to the milestone it blocks. | Names at least two client-owned inputs the plan depends on, such as the UAT testers needed in the P4 window, and for each states the phase, the milestone it blocks and the person who chases it. | Meets the three bar and proposes a tracking cadence with a fallback, such as re-planning M4 if testers are late, and states the SteerCo decision that fallback would need. |

**Hours budget variance reporting** [nice] · clause 4.1

Question: The plan carries 160 person-weeks against a budget of 147.5 person-weeks, an 8.5% variance. How would you report that variance, and what would trigger a change request?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Quotes the budget as a single number with no comparison to the planned person-weeks. | Compares 160 with 147.5 but does not say what variance is acceptable or who decides. | States 160 planned against 147.5 budget person-weeks (5,900 hours at 40 hours per person-week), gives the 8.5% variance, and says it is inside the tolerance, so a change request is needed only above the +10% threshold. | Meets the three bar and shows how hours burn is tracked per phase against the plan, identifying where variance would surface first, such as the P3 peak at 10.25 FTE. |

Red flags: Treats the plan's FTE or milestone dates as negotiable without a change request; Cannot name milestones M1 to M5 or the phase they close; Plans to hold status only in verbal updates

### Tech lead

**Architecture decisions for the portal API and Epic integration** [MUST] · clause 2.3

Question: Architecture must be signed off at M1. Which decisions do you need settled for the Portal API on PostgreSQL 16 and for the Epic FHIR integration under SMART Backend Services, and which would you decide first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists components with no decision, trade-off or owner. | Names the Portal API, PostgreSQL 16 and the Epic integration but gives no decision and no rationale. | Names the decisions needed for the FastAPI portal API, the PostgreSQL 16 system of record and the Epic FHIR read and write-back paths, and for each gives the chosen option, the trade-off and the owner. | Meets the three bar and identifies which decisions are still open in the SOW, such as the retry queue for failed Claim submissions, and sets the phase by which each must close. |

**Code review standards for sensitive paths** [MUST] · clause 4.2

Question: How would you run code review across the React 18 and TypeScript member portal and the FastAPI service so that a change to member-record views is reviewed before merge?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes review as optional or after merge, with no standard. | States that reviews happen and sets a general reviewer rule, but no extra check for sensitive paths. | Sets a review rule (at least one reviewer, no self-merge) and requires a second reviewer with a checklist for member-record view paths covering encryption, audit logging and access control. | Meets the three bar and explains how review findings feed back into architecture decisions and how open review items are tracked to close before the P4 UAT window. |

**Compliance constraints in the architecture** [MUST] · clause 7.3

Question: Audit logs of every member-record view must be kept for 6 years and be exportable. Where would you place audit logging in the Portal API so it cannot be bypassed, and how does that design support the HIPAA questionnaire answers on encryption and access control?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention audit logging or the HIPAA constraints in the architecture. | Mentions audit logging but puts it in the UI, or leaves out retention or export. | Places audit logging in the server-side service path for member-record views, covers 6-year retention and export, and maps the design to the encryption, audit logging and access control items. | Meets the three bar and names how the design is verified before the M4 security sign-off, and what evidence it produces for the questionnaire. |

**Read and write-back pattern for Epic** [nice] · clause A.1

Question: The Epic FHIR R4 API is read in near real time, and claims are written back as FHIR Claim resources. How would you split paging, retry and mapping between the read path and the write-back path so one failure cannot lose a provider submission?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the Epic calls without separating read and write paths or mentioning retry. | Separates the read and write paths but has no retry or no-data-loss mechanism. | Separates read paging and mapping from write-back, names the retry and queue behaviour for failed Claim submissions, and states that no submission is dropped. | Meets the three bar and explains how the choice of queue (still open) will be evaluated, and how read freshness is measured against the near real time requirement. |

Red flags: Makes architecture decisions with no recorded owner or trade-off; Approves a design in which a failed provider submission can be dropped; Skips review for member-record view code

### DevOps engineer

**Terraform infrastructure as code for AWS** [MUST] · clause 6.3 · tests Terraform, AWS (ECS Fargate, RDS, S3, CloudFront)

Question: How would you define the ECS Fargate services, RDS PostgreSQL 16, S3 and CloudFront resources in Terraform in the Client's AWS account, and how would you keep state and environments separate?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes provisioning by manual console steps or ad hoc scripts with no code-based definition. | Names Terraform and the AWS services but gives no state separation or environment handling. | Names Terraform with the ECS Fargate, RDS, S3 and CloudFront resources, explains separate state per environment, and describes how changes are reviewed and applied from code. | Meets the three bar and explains how the infrastructure is handed over at M5 in a form the Client's managed service provider can run, with ownership and runbooks. |

**CI/CD pipelines with the tool chosen against criteria** [MUST] · clause 6.3

Question: Clause 6.3 requires CI/CD pipelines but names no tool. How would you choose the CI/CD service for the release pipelines, and what must a pipeline prove before a release to staging?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a tool with no selection reason and describes no pipeline gates. | Names a selection criterion or a tool, but not the gates a release must pass. | Sets selection criteria (such as fit with AWS and Terraform, cost and team skills) and names the release gates (build, test, Terraform plan review and deploy to staging), with the choice recorded as an open decision. | Meets the three bar and explains how rollback is tested and how pipeline credentials are scoped to the Client's AWS account. |

**Monitoring and alerting handed over at M5** [nice] · clause 6.3

Question: Monitoring is required but no tool is named. What would you monitor for the ECS Fargate services and the RDS database during go-live and hypercare, and who receives each alert?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions monitoring in general terms with no signals or owners. | Lists signals such as service health but no alert routing or thresholds. | Lists service health, error rate and database signals for ECS Fargate and RDS, sets alert thresholds and routing, and states that monitoring is live before the M5 go-live. | Meets the three bar and describes a hypercare runbook and documentation that let the receiving team act on alerts without the build team. |

Red flags: Makes manual console changes that the Terraform code does not reflect; Hands over infrastructure with no runbook; Stores pipeline credentials in the code

### Backend engineer

**FastAPI service design for the Portal API** [MUST] · clause 2.3 · tests Python 3.12, FastAPI

Question: The Portal API is a Python 3.12 service on FastAPI serving the member portal in P2 and the provider portal in P3. How would you structure the routers and service layer so both portals share the API without provider submissions affecting member views?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints with no layering and no separation between the portals. | Names FastAPI routers but does not explain how member and provider paths are separated. | Names FastAPI routers and a service layer on Python 3.12, separates member read paths from provider submission paths, and uses typed request models to validate input before it reaches PostgreSQL 16. | Meets the three bar and explains how Epic integration failures are returned to callers without exposing member data, and how the service is tested at the integration boundary. |

**PostgreSQL 16 as system of record** [MUST] · clause 2.3 · tests PostgreSQL 16

Question: PostgreSQL 16 is the system of record for the portal. How would you model member, claim and document records and plan schema changes so the P3 provider release does not break P2 member views?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes storing data with no schema or migration approach. | Names PostgreSQL and a schema but no migration approach across the phase release. | Models member, claim and document records in PostgreSQL 16 with versioned migrations, and explains how a P3 schema change is applied and rolled back without breaking P2 member reads. | Meets the three bar and explains how indexing keeps the legacy-history joins from blocking live reads, and how backup and restore are verified. |

**Claims status rules module** [MUST] · clause 2.4 · tests Python 3.12, FastAPI

Question: The rules module maps the Client's 61 internal adjudication codes to member-friendly status messages through an admin screen. How would you make the mapping configurable without a code deploy, and what happens to an adjudication code that has no mapping?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hardcodes the mapping or does not address unmapped codes. | Describes a configuration table or screen but not how unmapped codes are handled. | Stores the 61-code mapping as data in PostgreSQL 16, edits it through the admin screen on FastAPI with validation that every code has a message, and falls back to a safe default for unmapped codes, logging them for review. | Meets the three bar and explains versioning and audit of mapping changes, and how the mapping is tested against historical codes before publication. |

**Running the API on ECS Fargate with RDS** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The API runs on ECS Fargate with RDS in the Client's AWS account. What does the service need from the platform for networking, secrets, health checks and scaling, and how do you confirm a deploy is healthy?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the AWS runtime, or treats it as entirely someone else's job with no stated interface. | Names ECS Fargate and RDS but not how secrets or health checks are wired. | Names the ECS Fargate task configuration, the RDS connection and secrets, the health-check endpoints, and how a deploy is confirmed healthy before traffic moves. | Meets the three bar and explains how the service configuration is expressed in infrastructure code and how scaling limits are set for peak P3 load. |

Red flags: Proposes building PDF generation in the API, which is out of scope; the document service is called instead; Hardcodes adjudication codes instead of making the mapping configurable; Puts audit logging in the UI rather than the service path

### Frontend engineer

**React 18 member portal structure** [MUST] · clause 2.1 · tests React 18

Question: The member portal is a React 18 application where members sign in, view claims and download explanation-of-benefits PDFs. How would you structure the claims list and the document download so a slow document call does not freeze the claims view?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes components with no state or loading handling. | Names React 18 components but no approach to slow or failed calls. | Builds the claims list and the document download as separate components with their own loading, error and retry states, so a slow document call leaves the claims list usable. | Meets the three bar and explains which React 18 rendering features are used, how claims list render time is measured, and how the portal behaves when claims data is stale. |

**TypeScript types for claim and member records** [nice] · clause 2.1 · tests TypeScript

Question: How would you type the claim and member records returned by the portal API in TypeScript so that a field change from the Epic mapping is caught at build time rather than in a member's browser?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses untyped or any-typed responses with no contract. | Declares types for claims but does not link them to the API contract. | Defines TypeScript types for claim and member records that match the API contract, and shows that a changed field fails the build. | Meets the three bar and explains how types are generated or checked against the API schema, and how optional fields such as a claim without an adjudication code are typed explicitly. |

**CMS-1500 provider claim submission form** [MUST] · clause 2.2 · tests CMS-1500 data set

Question: Providers submit claims on the CMS-1500 data set and attach documents in the provider portal. How would you model the form fields and attachments so an incomplete claim is blocked before it reaches the submission queue?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic form with no reference to the CMS-1500 data set. | Names the CMS-1500 data set but has no validation before submission. | Maps form fields to the CMS-1500 data set, validates required fields and attachments before submit, and shows the user which field is blocking submission. | Meets the three bar and explains how client-side rules stay in step with server-side rules, how an attachment failure is handled without losing the form, and how partial entries are tested. |

**Responsive, keyboard-usable layouts** [nice] · clause 2.1

Question: Both portals must be responsive web applications. Show how you would build the layout and focus handling so a keyboard user can complete a claim submission.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes layout with no responsiveness or keyboard handling. | Mentions responsive layout but no keyboard or focus handling. | Builds responsive layouts for both portals with keyboard-reachable controls, visible focus and labelled form fields, and says these are checked against the WCAG 2.2 AA bar before UAT. | Meets the three bar and explains how focus is managed after validation errors and route changes, and how the layout stays consistent with the supplied design system without redesigning screens. |

Red flags: Designs new screens instead of implementing the supplied designs; Stores member claim data in browser storage without a stated reason; Treats accessibility as a later pass

### Integration engineer

**Okta OIDC sign-in, application side** [MUST] · clause 2.5 · tests Okta (OIDC)

Question: Members and providers sign in through the Client's existing Okta tenant using OIDC. The identity team owns the tenant configuration. What does the application side need from them, and how would you test sign-in before the portal reaches staging?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes sign-in without separating application responsibilities from tenant responsibilities. | Names OIDC and Okta but does not say what must come from the identity team. | Names the application-side pieces (client registration inputs, redirect URIs, token validation, session handling), states what the identity team must supply, and describes testing member and provider sign-in in staging. | Meets the three bar and explains how member and provider roles from the token map to portal access, and how a failed sign-in is diagnosed from the token and logs. |

**SMART Backend Services authentication and Epic FHIR reads** [MUST] · clause A.1 · tests Epic FHIR R4 API, SMART Backend Services authentication

Question: The integration layer must authenticate to the Client's Epic FHIR R4 API using SMART Backend Services, then read claims and members in near real time with paging and mapping. Walk through the token flow and how paging and retries are handled on a read.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic API call with no SMART Backend Services flow. | Names SMART Backend Services or FHIR but not the token flow or paging. | Describes the SMART Backend Services token flow against the FHIR R4 endpoints, including token refresh, paging through result sets, retry with backoff on transient failures, and mapping of FHIR resources to the portal model. | Meets the three bar and explains how token and paging failures are observed and alerted, and how mapped data is checked against sample Epic records for freshness. |

**FHIR Claim write-back with queue and retry** [MUST] · clause A.2 · tests Epic FHIR R4 API

Question: Provider claim submissions are posted to Epic as FHIR Claim resources, and failures must queue and retry without data loss. Which queue or persistence mechanism would you use to hold a failed submission, and how would you prove no submission is lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Posts directly to Epic with no queue or retry. | Describes retry but not durable holding of failed submissions. | Names a queue or persistence mechanism for failed Claim submissions, describes durable enqueue before the provider is acknowledged, a bounded retry policy, and a reconciliation showing each submission is either in Epic or still queued. | Meets the three bar and explains idempotent resubmission so a retry does not duplicate a Claim, dead-letter handling for persistent failures, and how the queue choice, still open, is justified. |

**Document service REST integration** [nice] · clause A.3 · tests Client document service REST endpoint

Question: Explanation-of-benefits PDFs come from the Client's existing document service over its REST endpoint. What must the integration handle (authentication, timeouts, missing documents), and what do you deliberately leave out?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes generating PDFs in-house, or does not describe calling the endpoint. | Describes calling the REST endpoint but not timeouts or missing-document handling. | Calls the document service REST endpoint with timeouts and clear handling for missing or failed documents, and states that Orbitline does not build PDF generation. | Meets the three bar and explains how the portal shows a clear state while a document is fetched, and how failures are logged without exposing member content. |

Red flags: Proposes building PDF generation in-house; Proposes configuring inside Epic, which the Client's Epic team owns; Takes on Okta tenant configuration, which the identity team owns

### QA engineer

**WCAG 2.2 Level AA conformance testing plan** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA before UAT. How would you plan conformance testing: which automated checks, which manual checks, and how would you record results per success criterion?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names WCAG with no test plan. | Names automated or manual checks but does not say how results map to success criteria. | Plans automated checks plus manual checks against WCAG 2.2 Level AA for the member portal, records results per success criterion, and gives a rationale for the automated tool, which the SOW does not name. | Meets the three bar and explains how defects are prioritised against the critical and high bar before the M4 sign-off, with retest evidence for each fix. |

**Screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: Before UAT, the member portal needs manual screen-reader passes with NVDA and VoiceOver. Walk through a claims-view pass and what you would record.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions screen readers without naming NVDA or VoiceOver, or without a test script. | Names NVDA and VoiceOver but has no task script or recorded output. | Runs scripted tasks (sign in, open a claim, download an explanation of benefits) with both NVDA and VoiceOver, records the announced output and the defects per task, and completes both passes before UAT. | Meets the three bar and explains how each finding is reproduced with both screen readers and how the script is reused for regression after fixes. |

**Accessibility defect reporting and fixes** [nice] · clause 2.7

Question: How would you write an accessibility defect so a frontend engineer can fix it on the first attempt in the React 18 member portal?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Logs defects with no criterion and no reproduction steps. | Includes reproduction steps but no WCAG criterion or expected behaviour. | Writes each defect with the WCAG 2.2 criterion, the screen and element, reproduction steps with the assistive technology used, the expected behaviour, and a retest step. | Meets the three bar and triages defects by impact on member tasks, agrees the fix path with frontend engineers, and tracks retests to close before M4. |

Red flags: Reports accessibility as passed without naming the criteria tested; Runs only automated scans and calls the portal conformant; Skips the screen-reader passes to save time

### Security engineer

**Audit logging of member-record views** [MUST] · clause 7.3

Question: Every member-record view must be logged, retained for 6 years and exportable for compliance review. How would you capture the view event, store it, and produce an export a compliance reviewer can trust?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions logging without saying what is captured or for how long. | Names the view event and a store but not retention or export. | Captures each member-record view with who, what and when, stores it for 6 years, produces a compliance export, and explains how completeness of an export for a period is verified. | Meets the three bar and explains how the logs are protected from alteration, how access to the export is itself logged, and tests a retention and export run before the M4 security sign-off. |

**Penetration-test triage and remediation** [MUST] · clause 7.2

Question: Orbitline triages penetration-test findings and must remediate all critical and high findings before M4. How would you triage a set of findings, and how would you decide which fixes are retested?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to fix all findings with no severity triage. | Triages by severity but has no retest or verification step. | Triages findings by severity and exploitability, assigns owners, remediates all critical and high findings before M4, and retests each fix before closing it. | Meets the three bar and traces any finding touching member data to the affected code path, and records the residual risk of any deferred finding for the security sign-off. |

**HIPAA security risk assessment questionnaire** [nice] · clause 7.2 · tests HIPAA security risk assessment questionnaire

Question: The Client's HIPAA security risk assessment questionnaire covers encryption, audit logging and access control for this application. Which answers can you evidence from the build, and which would you escalate?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers from memory or without evidence. | Covers encryption or access control but gives no source of evidence. | Answers the encryption, audit logging and access control items with a named evidence source for each (configuration, logs or test output), and escalates any item the build cannot evidence before the security sign-off. | Meets the three bar and maps each answer to the controls in the build, notes which controls are client-owned, such as the Okta tenant configuration, and states what evidence the client must supply. |

Red flags: Answers the questionnaire without evidence; Leaves member-record views out of audit logging; Proposes deferring critical or high findings past M4

### Data engineer

**AS/400 fixed-width export parsing** [MUST] · clause 6.2 · tests AS/400 fixed-width claims history export files

Question: The 7-year claims history, about 22 million rows, arrives as fixed-width export files from the AS/400 claims system. How would you parse and validate the files, and what would you do with a row that does not match its field layout?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes delimited files or does not address the fixed-width layout. | Names fixed-width parsing but gives no validation or rejection handling. | Parses the fixed-width layout from the record definition, validates field lengths and types per row, and quarantines non-matching rows with a count reconciled to the source file total. | Meets the three bar and explains how the parse runs at about 22 million rows in checkpointed batches, and how row counts and totals are reconciled per file for the dress rehearsal. |

**ETL into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: The ETL jobs map, cleanse and load the legacy history into PostgreSQL 16. The SOW names no ETL tool. What would you choose and why, and how would you keep the load repeatable for the dress rehearsal and the go-live load?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a load with no mapping or cleansing steps. | Names mapping and cleansing but no repeatability, or no reason for the tool choice. | States the tool choice with a rationale against the SOW, describes the mapping and cleansing rules into PostgreSQL 16, and makes the load idempotent so a rerun produces the same result. | Meets the three bar and explains how the load avoids disrupting live member reads, and how results are compared between the dress rehearsal and go-live. |

**Migration dress rehearsal criteria** [nice] · clause 6.2

Question: The migration dress rehearsal must pass before M3, and the final load runs during go-live. What does a passing rehearsal prove, and what would you do if it fails late in P3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats the dress rehearsal as one test run with no success criteria. | Defines a run but no success criteria or failure plan. | Sets success criteria before M3 (row counts, reconciled totals, mapping error threshold), and says a failed rehearsal triggers a rerun with a go or no-go decision to the SteerCo. | Meets the three bar and explains how rehearsal evidence is reused for the go-live load and how any change between the two runs is logged and approved. |

Red flags: Loads data with no row reconciliation; Proposes parsing the AS/400 files as delimited without inspecting them; Runs the migration directly against the live database

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Knows the five phases, milestones M1 to M5, and the budget baseline. | Walks the delivery lead through the phases, the milestone sequence and the 147.5 person-week budget baseline without notes. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Has identified each client-owned input the plan depends on, with its owner and the phase it blocks. | A dependency register listing each client-owned input, its owner, the phase it blocks and the date it is needed, reviewed with the client sponsor. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Issues the first weekly status and the baseline SteerCo pack. | Weekly status shows RAG status for M1 and the M2 forecast, and the SteerCo pack is accepted at the M1 sign-off. | W15 |
| Day 30 | Tue 09 Feb 2027 | Tracks hours against budget per phase and raises any forecast beyond tolerance as a change request. | An hours-to-budget report per phase appears in the SteerCo pack, and any forecast above the +10% threshold has a change request raised. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the workstreams and listed the architecture decisions that must close before M1. | A written list of open architecture decisions per workstream, reviewed with the delivery manager. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Has the architecture for the Portal API, the PostgreSQL 16 schema approach and the SMART Backend Services flow agreed with the team. | Architecture decision records for these three areas, signed off at the M1 review. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Has set the code review rule and the second-reviewer path for member-record views. | The review rule is written into the team process, and a test change to a member-record view path shows the second reviewer is required. | W16 |
| Day 30 | Tue 09 Feb 2027 | Has the retry queue and CI/CD choices closed, or dated to a phase. | Decision records for the retry queue and the CI/CD tool, each with the phase by which it closes, shown in the SteerCo pack. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Knows the AWS resources in scope: ECS Fargate, RDS, S3 and CloudFront. | A list of the AWS resources in scope, with access to the Client's AWS account confirmed. | W11 |
| End of week 1 | Fri 15 Jan 2027 | Has a Terraform layout with separate state per environment. | A Terraform repository with per-environment state, and a plan run that completes with no manual console changes. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Has selected the CI/CD service against stated criteria. | A selection record covering fit with AWS and Terraform, cost and team skills, approved by the tech lead. | W11 |
| Day 30 | Tue 09 Feb 2027 | Has the pipeline deploying to staging and a monitoring baseline in place for handover at M5. | Pipeline run history shows a deploy to staging, and a monitoring view with a test alert routed to the agreed recipient. | W11 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Understands the Portal API scope and its boundary with the document service and PDF generation. | Walks through the Portal API responsibilities and states that PDF generation is not built in the API. | W3 |
| End of week 1 | Fri 29 Jan 2027 | Has a FastAPI service on Python 3.12 running against PostgreSQL 16 locally. | The service starts on Python 3.12, and a test member record is written and read from PostgreSQL 16 with the schema applied by migration. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Has the 61-code mapping model and validation rules agreed with the tech lead. | A reviewed mapping data model and validation rules, with a sample of codes mapped to messages and an unmapped code logged. | W4 |
| Day 30 | Tue 23 Feb 2027 | Has the member-view endpoints running in a staging ECS Fargate service. | The staging deployment is healthy with health checks passing, and member read endpoints return data from PostgreSQL 16. | P2 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Understands the member and provider portal scope, and that screens are implemented from supplied designs. | Walks through the two portal flows and states which screens are supplied designs and which work is new. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Has the React 18 and TypeScript member portal shell running. | The shell builds with TypeScript types and renders the sign-in route against a stub API. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Has the claims list and download states built. | The claims list shows loading, error and empty states, and the download component handles a slow document call without blocking the list. | P2 |
| Day 30 | Tue 23 Feb 2027 | Has the provider submission form mapped to the CMS-1500 data set. | Form fields map to the CMS-1500 data set, and required-field validation runs in the provider portal build. | W2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Knows what the integration layer builds and what the Client's identity and Epic teams own. | States the Orbitline deliverables (integration layer, application-side sign-in, document service calls) and the client-owned items without prompting. | P2 |
| End of week 1 | Fri 29 Jan 2027 | Has the application-side Okta inputs requested from the identity team. | A written request to the identity team listing the redirect and token inputs needed, with the reply logged. | W5 |
| End of week 2 | Fri 05 Feb 2027 | Has SMART Backend Services authentication working against a non-production Epic FHIR R4 endpoint. | A token is issued, and a read of a test claim returns through the integration layer. | W7 |
| Day 30 | Tue 23 Feb 2027 | Has the retry queue choice for failed Claim submissions in place and tested. | The queue or persistence decision is recorded, and a test submission that fails once is retried with no loss in a test run. | W8 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Knows the WCAG 2.2 Level AA scope for the member portal and the bar for UAT entry. | States the conformance target and which screens and tasks are in scope. | W6 |
| End of week 1 | Fri 29 Jan 2027 | Has the automated accessibility check selected and running against the member portal build. | A recorded automated check run with results for at least one screen. | P2 |
| End of week 2 | Fri 05 Feb 2027 | Has the NVDA and VoiceOver test scripts written. | Scripts for sign-in, claims view and document download, reviewed with the frontend lead. | W6 |
| Day 30 | Tue 23 Feb 2027 | Has run a first conformance pass with defects logged against WCAG criteria. | A defect log with the criterion, element and reproduction steps for each finding. | P3 |

### Security engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Knows the 6-year audit retention and export requirement and the questionnaire topics. | States the retention and export requirement and the questionnaire topics of encryption, audit logging and access control. | W12 |
| End of week 1 | Fri 29 Jan 2027 | Has the audit event for member-record views defined. | An event schema listing who, what and when for a member-record view, reviewed with the tech lead. | W12 |
| End of week 2 | Fri 05 Feb 2027 | Has the HIPAA questionnaire evidence list started. | Questionnaire answers drafted, with an evidence source for each encryption, audit logging and access control item. | W14 |
| Day 30 | Tue 23 Feb 2027 | Has the penetration-test triage process agreed for the P4 window. | Triage criteria and owners are written down, and remediation of critical and high findings is tracked to M4. | W13 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Knows the legacy claims history scope and the AS/400 export format. | States the 7-year, about 22 million row scope and the fixed-width export format source. | W10 |
| End of week 1 | Fri 26 Mar 2027 | Has sample AS/400 export files received and inspected. | Sample files are stored in a secure location, and the field layout is confirmed against the record definition. | W10 |
| End of week 2 | Fri 02 Apr 2027 | Has the ETL tool choice recorded against the SOW. | A decision record stating the choice and its rationale, approved by the tech lead. | P3 |
| Day 30 | Tue 20 Apr 2027 | Has a rehearsal load running into PostgreSQL 16 with row reconciliation. | Row counts and totals reconcile per file for the rehearsal run. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
