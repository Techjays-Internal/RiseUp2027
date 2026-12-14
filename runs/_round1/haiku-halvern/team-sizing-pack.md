# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:27 · model `haiku`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **167 person-weeks** against the SOW estimate of 147.5 (+13.2%).
- **Budget flag:** Plan is 13.2% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10.25 FTE** in P2.
- Roles to fill: 9. Not staffed on purpose: 8 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | · | · | 1 | 12 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 2.25 | 1 | · | · | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5 |
| Frontend engineer | mid | · | 1 | 1 | 1 | · | 16 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.75 | 2.5 | · | · | 29 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1, A.2, A.3 |
| QA engineer | mid | · | 1.25 | 1.5 | 1 | 0.5 | 22 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Security engineer | senior | · | 1 | · | 2 | · | 12 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 7.2, 7.3 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| **Team FTE** | | **3** | **10.25** | **9.5** | **6** | **5** | **167** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| UI/UX design services and screen design (supplied by Fernhill Studio) | UX designer | out of scope | 2.6 |
| Configuration inside Epic | - | client owned | 5.3 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |
| Okta tenant configuration | - | client owned | 2.5 |
| Hosting operations after hypercare | - | third party owned | 6.3 |
| FHIR API credentials and non-production Epic environment | - | client owned | 5.2 |

## Open questions for the client

- **CI/CD and monitoring tooling:** Which CI/CD platform and which monitoring tool should Orbitline use? The SOW names Terraform for infrastructure as code but does not name the pipeline or monitoring tools. (blocks: DevOps engineer)

## Workstreams found in the SOW

- **W1 Member portal (web application)** (Frontend engineer, M, P2, P4) · clause 2.1 · stack: React 18, TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W2 Provider portal (web application, same codebase)** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > A responsive web application in the same codebase where providers submit claims (CMS-1500 data set), attach documents
- **W3 Portal API backend and system of record** (Backend engineer, M, P2, P3) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16, AWS ECS Fargate, AWS RDS, AWS S3, AWS CloudFront  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2) · clause 2.4  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Application-side Okta OIDC sign-in configuration** (Backend engineer, S, P2) · clause 2.5 · stack: Okta, OIDC  
  > Member and provider sign-in through the Client's existing Okta tenant using OIDC.
- **W6 Epic FHIR inbound integration layer (read)** (Integration engineer, L, P2, P3) · clause A.1 · stack: FHIR R4, Epic, SMART Backend Services  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping to the portal data model
- **W7 Provider claim submission write-back to Epic (queue and retry)** (Integration engineer, M, P3) · clause A.2 · stack: FHIR R4, Epic  
  > Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss.
- **W8 Legacy claims history ETL and load into PostgreSQL** (Data engineer, L, P3, P5) · clause 6.2 · stack: Fixed-width export files, PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W9 Explanation-of-benefits PDF retrieval via document service REST call** (Integration engineer, S, P2) · clause A.3  
  > Orbitline calls its REST endpoint and does not build PDF generation.
- **W10 Penetration-test triage and remediation of critical and high findings** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4
- **W11 HIPAA security risk assessment questionnaire for the application** (Security engineer, M, P4) · clause 7.2  
  > Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control.
- **W12 Member-record view audit logging with 6-year retention and export** (Security engineer, M, P2) · clause 7.3  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W13 WCAG 2.2 AA accessibility testing and fixes for member portal** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA, VoiceOver  
  > The member portal must conform to WCAG 2.2 Level AA. Orbitline tests conformance with automated tools
- **W14 Infrastructure as code, CI/CD pipelines, monitoring and handover** (DevOps engineer, M, P1, P2, P5) · clause 6.3 · stack: Terraform, AWS ECS Fargate, AWS RDS, AWS S3, AWS CloudFront  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5
- **W15 Delivery management, weekly status and SteerCo pack** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W16 Technical lead: architecture decisions and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone and plan control** [MUST] · clause 4.1

Question: M2 requires the member portal to be feature-complete in staging, and M4 requires UAT exit plus security sign-off. How would you tell from weekly status that Build 1 is slipping toward M2, and what would you put in the SteerCo pack when it does?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes status only as percent complete and names no milestone, signal or escalation path. | Names M2 or M4 and says status will be reported, but gives no early-warning signal or escalation path. | Names M2 and M4, defines at least one early-warning signal (for example open blockers on staged features or burn against the 10.25 FTE Build 1 team) and explains what the SteerCo pack says when a slip is forecast, with a recovery option. | Meets the bar and also explains how a slip to M2 flows into the M3 and M4 dependencies, and sets the trigger that moves a decision to SteerCo. |

**Budget variance and change control** [MUST] · clause 4.1

Question: The staffing plan is 167 person-weeks against a SOW budget of 147.5 person-weeks, which is 13.2% over. What would you take to the client before kickoff, scope trims, a change request, or both, and in what order?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| States the overrun but proposes no trim option and no change request route. | Names trimming scope or a change request as options but does not say which items would move or how the client decides. | Names the 13.2% overrun against the 147.5 person-week budget, identifies at least one candidate trim and the change request route, and states the order in which they go to the client before kickoff. | Meets the bar and quantifies each trim option in person-weeks against the 19.5 person-week gap, and separates items the client must decide from items Orbitline can absorb. |

**Client dependency tracking** [nice] · clause 4.1

Question: SOW clause 5.2 makes FHIR API credentials and a non-production Epic environment client-owned dependencies. How would you track them, and what would you escalate if they arrive late?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention client-owned dependencies or treats them as Orbitline tasks. | Names the FHIR credentials or the non-production environment as dependencies but gives no owner, status tracking or escalation. | Names both the FHIR API credentials and the non-production Epic environment as client-owned, records them in a dependency register with a client owner, and states the escalation step if either is late. | Meets the bar and explains the impact of each late dependency on the P2 start and on the affected workstreams, with the SteerCo decision it needs. |

Red flags: Accepts the 13.2% over-budget position without a trim plan or change request.; Plans client-owned items (Okta tenant configuration, Epic configuration) as Orbitline tasks.; Reports status only as a percentage with no milestone links to M1 to M5.

### Tech lead

**Architecture sign-off for M1** [MUST] · clause 4.2

Question: M1 is backlog and architecture sign-off. Which architecture decisions must be closed before sign-off for the Epic read path, the provider claim write-back, and PostgreSQL 16 as the system of record?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists technologies or components without naming any decision that needs closing before sign-off. | Names one or two of the three areas (Epic read path, write-back, system of record) and gives no decision owner. | Names the Epic read path, the write-back of FHIR Claim resources and PostgreSQL 16 as system of record, states the decision each needs before M1, and names who signs each one off. | Meets the bar and states which decisions are reversible after M1 and which are not, with the cost of reversing each. |

**Code review for the shared portal codebase** [MUST] · clause 2.2 · tests React 18, TypeScript

Question: The member and provider portals ship from the same React 18 and TypeScript codebase (SOW 2.2). How would you structure code review so a change to the provider submission form cannot break member sign-in?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes code review in general terms with no mention of the shared codebase or the two portals. | Mentions shared code and review but gives no mechanism to protect the member sign-in path. | Explains that member and provider changes are reviewed with a checklist that covers the shared components and the sign-in path, and names how a change touching shared code triggers a wider review. | Meets the bar and names the specific shared components and the test or review gate that protects member sign-in from provider changes. |

**Audit logging design for member-record views** [MUST] · clause 7.3

Question: Every member-record view must be logged, retained for 6 years and exportable for compliance review (SOW 7.3). Where in the request path would you place that logging so that no view can skip it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention audit logging, or treats it as a later-phase item. | Mentions audit logging but places it inside feature code where it can be skipped, or names no retention or export requirement. | Places the audit record in a common path that every member-record view passes through, names the 6-year retention and the export requirement, and explains how a missing record would be detected. | Meets the bar and explains how the export is verified for completeness for a given member and how retention is enforced at the store. |

**Scope boundary enforcement** [nice] · clause 4.2

Question: Epic configuration, explanation-of-benefits PDF generation and UI/UX design are outside Orbitline scope. How would you keep those boundaries visible in the architecture and in code review?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention any out-of-scope item. | Names one out-of-scope item but has no mechanism to keep it out of the architecture or reviews. | Names Epic configuration, EOB PDF generation and UI/UX design as out of scope and describes where each boundary is recorded in the architecture and how a review rejects work that crosses it. | Meets the bar and states the interface each boundary sits behind (for example the document service REST call) so the boundary is enforced in code and not only in documents. |

Red flags: Proposes configuring Epic or the Okta tenant as Orbitline work.; Defers member-record view audit logging to a later phase.; Proposes separate codebases for the member and provider portals without raising it as a change request against SOW 2.2.

### DevOps engineer

**Infrastructure as code for the client AWS footprint** [MUST] · clause 6.3 · tests Terraform, AWS ECS Fargate, AWS RDS, AWS S3, AWS CloudFront

Question: The client's AWS account hosts ECS Fargate, RDS, S3 and CloudFront, and SOW 6.3 names Terraform for infrastructure as code. How would you structure Terraform state, modules and environments so that the non-production and production stacks stay identical?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name the infrastructure-as-code tool in SOW 6.3 or the AWS services. | Names the infrastructure-as-code tool and some AWS services but gives no approach to state, modules or environment parity. | Names the infrastructure-as-code tool from SOW 6.3 and the ECS Fargate, RDS, S3 and CloudFront services, and explains how state is stored, how modules are shared, and how the environments are kept identical. | Meets the bar and explains how drift between environments is detected and how a change is reviewed before it is applied to the client account. |

**Pipeline design with an open tooling decision** [MUST] · clause 6.3

Question: SOW 6.3 requires CI/CD pipelines. The pipeline tool is not yet decided for this engagement. Without naming a product, how would you design a pipeline that promotes the same build from non-production to production and gates it on the accessibility and security checks in SOW 2.7 and 7.2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a pipeline with no promotion path or no gates. | Describes a promotion path but omits the accessibility or security gates, or does not say how the tool decision is handled. | Describes one build promoted through each environment, names the accessibility and security checks as gates before promotion, and states that the tool choice is recorded as an open decision with an owner. | Meets the bar and states the criteria the tool must meet to support the gates and the rollback step, so the choice can be made without redesigning the flow. |

**Monitoring and handover at M5** [nice] · clause 6.3

Question: The monitoring tool is also not yet decided, and hosting operations pass to Tessaro Cloud after hypercare. What would you hand over at M5 so that Tessaro Cloud can operate the system without Orbitline?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention handover or describes monitoring with no link to operations. | Mentions monitoring and handover but gives no list of what is handed over. | Lists the monitoring setup, pipeline access, infrastructure code, runbooks and alert ownership handed to Tessaro Cloud at M5, and states that the monitoring tool choice is recorded before handover. | Meets the bar and states the acceptance test for handover and the point at which Orbitline support ends, consistent with hosting operations passing to Tessaro Cloud after hypercare. |

Red flags: Commits to a pipeline or monitoring tool before the open tooling question is answered and recorded.; Plans to run hosting operations after hypercare, which SOW 6.3 gives to Tessaro Cloud.; Proposes configuring the client AWS account outside infrastructure as code.

### Backend engineer

**FastAPI service on Python 3.12** [MUST] · clause 2.3 · tests Python 3.12, FastAPI

Question: The portal API is a backend service in Python 3.12 using FastAPI (SOW 2.3). How would you structure the endpoints for member claim views so that Build 1 can be feature-complete in staging by M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name FastAPI or Python 3.12, or describes the API without endpoints. | Names FastAPI and Python 3.12 but gives no endpoint structure or link to the M2 scope. | Names FastAPI on Python 3.12, lays out the member claim endpoints, and explains how the set is sequenced so the member portal scope is complete in staging by M2. | Meets the bar and explains how the endpoint contracts are versioned and tested so the provider portal endpoints added in Build 2 do not change member responses. |

**PostgreSQL 16 as system of record and migration** [MUST] · clause 2.3 · tests PostgreSQL 16

Question: PostgreSQL 16 is the system of record for the portal API (SOW 2.3). How would you run the schema migrations so that the M3 migration dress rehearsal result can be trusted for go-live?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention PostgreSQL 16 or migrations. | Names PostgreSQL 16 and migrations but does not connect the migration method to the dress rehearsal. | Names PostgreSQL 16 as the system of record, describes versioned migrations applied the same way in rehearsal and at go-live, and states how the dress rehearsal result is checked. | Meets the bar and explains how a failed migration is rolled back or forward-fixed, and how the rehearsal is timed against the go-live window. |

**Claims status rules module** [MUST] · clause 2.4

Question: The rules module maps the Client's 61 internal adjudication codes to member-friendly status messages (SOW 2.4). How would you guarantee that a code missing from the mapping never reaches a member as a raw code, and how would an admin change a mapping?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not explain how unmapped codes are handled or how the mapping is changed. | Explains either the unmapped-code handling or the admin change, but not both. | States that unmapped codes fall back to a defined safe message and are logged, and describes how the admin screen changes a mapping in configuration with an audit of who changed it. | Meets the bar and explains how the 61-code mapping is tested for completeness against the Client's code list before each release. |

**Application-side Okta OIDC sign-in** [nice] · clause 2.5 · tests Okta, OIDC

Question: Members and providers sign in through the Client's existing Okta tenant using OIDC (SOW 2.5). Which settings does Orbitline own on the application side, and which are the Client's identity team's to configure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate application-side settings from Okta tenant settings. | Names OIDC or Okta but does not say which settings are application-side. | Lists the application-side OIDC settings Orbitline configures (for example client registration, redirect and token handling) and names the Okta tenant settings as the Client's identity team's responsibility. | Meets the bar and explains how the application handles a token or claim change from the tenant without a code change, and how the settings are verified in staging. |

**AWS deployment target for the API** [nice] · clause 2.3 · tests AWS ECS Fargate, AWS RDS, AWS S3, AWS CloudFront

Question: The API runs on ECS Fargate with RDS, S3 and CloudFront in the Client's AWS account (SOW 2.3). What must be in place in that account before the first staging deployment, and what must Orbitline not configure there?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name the AWS services or the client account boundary. | Names the AWS services but does not say what must exist before deployment or what is out of Orbitline's hands. | Names ECS Fargate, RDS, S3 and CloudFront in the Client's account, lists the prerequisites for the first staging deployment, and states which account-level settings belong to the Client. | Meets the bar and explains how the API's configuration for each service is kept separate from infrastructure definitions owned by the infrastructure role. |

Red flags: Plans to configure the Okta tenant itself rather than the application side.; Builds PDF generation in the API instead of calling the document service's REST endpoint.; Shows raw adjudication codes to members with no fallback for unmapped codes.

### Frontend engineer

**Member portal in React 18 and TypeScript** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: The member portal is a responsive React 18 and TypeScript application where members sign in and view claims (SOW 2.1). How would you structure the sign-in and claims list screens so they can be complete in staging by M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name React 18 or TypeScript, or describes screens with no structure. | Names React 18 and TypeScript and lists the screens but gives no structure or link to M2. | Names React 18 and TypeScript, sets out the component structure for sign-in and claims list, and explains the order in which they reach staging by M2. | Meets the bar and explains how type definitions are shared with the API contract so a backend change is caught at build time. |

**Provider CMS-1500 claim submission** [MUST] · clause 2.2 · tests React 18, TypeScript, CMS-1500 data set

Question: Providers submit claims using the CMS-1500 data set in the same React 18 and TypeScript codebase (SOW 2.2). How would you model the CMS-1500 fields in TypeScript so that an invalid submission is blocked before it reaches the API?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the CMS-1500 data set or describes submission with no validation. | Names the CMS-1500 data set and validation but does not connect the types to the API or to the pre-submission block. | Models the CMS-1500 fields as typed structures, names the validation that runs before submission, and explains how invalid fields are shown and the submission is blocked. | Meets the bar and explains how the field types are generated from or checked against the API contract so the two cannot drift apart. |

**Responsive layout for portal screens** [nice] · clause 2.1 · tests React 18

Question: The member portal must be a responsive web application (SOW 2.1). How would you lay out a claim status page with long adjudication messages so it works on a small screen in React 18?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention responsive layout or small screens. | Mentions responsive layout but gives no approach for long text or small screens. | Describes a layout that reflows at small widths, explains how long adjudication messages wrap or collapse, and names how the layout is checked on at least one small-screen size. | Meets the bar and explains how the layout is kept consistent between the member and provider portals in the shared codebase. |

**Attachment handling on provider submissions** [nice] · clause 2.2

Question: Providers attach documents to a CMS-1500 submission (SOW 2.2). What states and checks would you build so a failed upload cannot be mistaken for a submitted claim?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe any upload state or check. | Describes upload but not how a failed upload is shown or kept separate from a submission. | Describes separate upload, failed and attached states, and explains that the claim is only shown as submitted once the upload and the claim are both confirmed. | Meets the bar and explains how a retry of a failed upload is kept idempotent so a provider cannot create duplicate attachments. |

Red flags: Redesigns screens instead of implementing the supplied Fernhill Studio designs.; Plans UI/UX design work as part of the Orbitline scope.; Treats a failed attachment upload as a submitted claim.

### Integration engineer

**SMART Backend Services authentication and FHIR R4 read** [MUST] · clause A.1 · tests FHIR R4, SMART Backend Services, Epic

Question: Claim and member data are read from Epic through its FHIR R4 API using SMART Backend Services authentication (SOW A.1). How would you obtain and refresh tokens against the non-production Epic environment, and what would you log when a token exchange fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name SMART Backend Services or FHIR R4. | Names SMART Backend Services and FHIR R4 but gives no token handling or failure logging. | Describes the SMART Backend Services token request and refresh against FHIR R4 in the non-production Epic environment, and states what is logged on a failed exchange without logging secrets. | Meets the bar and explains how token expiry is handled during a long paged read so the read does not restart from the beginning. |

**Paging, retry and mapping to the portal model** [MUST] · clause A.1 · tests FHIR R4, Epic

Question: The integration layer handles paging, retry and mapping from Epic FHIR R4 resources into the portal data model (SOW A.1). How would you handle a page that fails halfway through a near real-time read of claims?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention paging, retry or mapping. | Mentions paging or retry but does not say how a partial page is recovered or how mapping is checked. | Explains how a failed page is retried from its last good point, how partial results are kept from reaching the portal, and how each FHIR resource is mapped to the portal model with a check. | Meets the bar and explains how mapping errors are separated from transient failures so a bad resource does not block the whole read. |

**FHIR Claim write-back with queue and retry** [MUST] · clause A.2 · tests FHIR R4, Epic

Question: Provider claim submissions are posted back to Epic as FHIR Claim resources, and failures must queue and retry without data loss (SOW A.2). If Epic is unavailable for an extended period, how does the queue hold each submission and show that none was lost?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe a queue or retry for the write-back. | Describes a queue or retry but does not show how a lost submission would be detected. | Describes a durable queue of FHIR Claim submissions with retry, and explains how each submission is reconciled to an accepted or pending state so a loss is detectable. | Meets the bar and explains how duplicate posts are prevented on retry and how the reconciliation is reported to the delivery manager. |

**Explanation-of-benefits PDF retrieval by REST call** [nice] · clause A.3

Question: Explanation-of-benefits PDFs are generated by the Client's existing document service, and Orbitline only calls its REST endpoint (SOW A.3). How would you retrieve a PDF for a claim without building any PDF generation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes building PDF generation or does not describe the REST call. | Describes the REST call but not how a missing or failed document is handled. | Describes the REST call to the document service for each claim, and explains how a missing or failed document is shown to the member without any local PDF generation. | Meets the bar and explains how document references are cached and expired so repeated member views do not repeat the same call. |

Red flags: Plans Epic configuration work, which the Client's Epic team owns.; Builds PDF generation for explanation-of-benefits documents instead of calling the document service.; Starts integration build without the FHIR API credentials and non-production Epic environment being confirmed as client dependencies.

### QA engineer

**WCAG 2.2 Level AA conformance testing** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA, and conformance is tested with automated tools (SOW 2.7). How would you set up the automated checks in staging and report a failure against the specific WCAG 2.2 criterion?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name WCAG 2.2 Level AA or the automated tests. | Names WCAG 2.2 Level AA and automated tools but does not say how failures are mapped to criteria. | Names WCAG 2.2 Level AA, describes running automated checks on the member portal in staging, and reports each failure against the specific criterion. | Meets the bar and explains how automated results are checked for false negatives before sign-off, and which criteria automation cannot cover. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA, VoiceOver

Question: Manual screen-reader passes with NVDA and VoiceOver must run before UAT (SOW 2.7). How would you plan those passes for the sign-in and claims screens, and what would count as a pass?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name NVDA or VoiceOver, or treats automated checks as sufficient. | Names NVDA and VoiceOver but gives no test scripts or pass criteria. | Names NVDA and VoiceOver, sets test scripts for sign-in and claims screens, and defines a pass as completing each task with the announced content matching the screen. | Meets the bar and explains how the two screen readers' differences are recorded so a fix for one does not break the other. |

**Accessibility fixes and retest before UAT** [nice] · clause 2.7

Question: Orbitline fixes accessibility failures before UAT (SOW 2.7). How would you track a failure from report through fix and retest, and what exit criteria would you apply before UAT?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe any tracking or retest. | Describes reporting failures but not how each fix is retested. | Describes tracking each failure through fix and retest, and states the exit criteria before UAT as no open failures against the required criteria. | Meets the bar and explains how the retest set is kept in regression so fixes in Build 2 do not reopen Build 1 failures. |

Red flags: Treats automated checks as sufficient and skips the NVDA and VoiceOver passes.; Accepts fixes that are not retested before UAT.; Expands the accessibility scope to other items without a change request.

### Security engineer

**Penetration-test triage and remediation** [MUST] · clause 7.2

Question: Orbitline triages penetration-test findings and remediates all critical and high findings before M4 (SOW 7.2). How would you triage a finding on the member portal sign-in flow and decide whether it blocks M4?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe triage or the M4 remediation rule. | Describes triage but does not tie critical and high severity to the M4 blocker rule. | Describes assigning severity to a sign-in finding, states that critical and high findings must be remediated before M4, and explains the decision for a finding that is not yet fixed. | Meets the bar and explains how a fix to sign-in is retested and how the residual risk of any deferred medium finding is recorded for the sign-off. |

**HIPAA security risk assessment questionnaire** [MUST] · clause 7.2

Question: Orbitline completes the Client's HIPAA security risk assessment questionnaire covering encryption, audit logging and access control (SOW 7.2). Which answers can you evidence from the application, and which depend on controls owned by someone else?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention encryption, audit logging or access control, or treats the questionnaire as a document task only. | Names the three areas but does not separate evidenced answers from answers that depend on others. | Names encryption, audit logging and access control, maps each answer to evidence from the application, and marks each answer that depends on a control owned by the Client or another party. | Meets the bar and explains how each evidenced answer is traced to a test or configuration that a reviewer can repeat. |

**Member-record view audit logging with 6-year retention and export** [MUST] · clause 7.3

Question: Every member-record view must be logged, retained for 6 years and exportable for compliance review (SOW 7.3). How would you design the log store and the export so a reviewer can prove completeness for one member?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention the 6-year retention or the export. | Mentions retention or export but does not describe how completeness is shown for a member. | Describes a log store with 6-year retention, an export by member, and a completeness check that compares the export to the recorded views. | Meets the bar and explains how the log store is protected from change and how the export's integrity is verified for a compliance reviewer. |

**Remediation coordination with the build team** [nice] · clause 7.2

Question: Penetration-test remediation runs alongside Build 2 development (SOW 7.2). How would you coordinate fixes with the frontend and backend engineers so that a security fix does not stall feature work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe coordination with the build team. | Describes coordination in general terms with no way to sequence fixes. | Describes how each finding is assigned to a build owner, how fixes are sequenced against feature work, and how the status is reported to the delivery manager. | Meets the bar and explains how a fix that touches shared code is reviewed by the tech lead before merge. |

Red flags: Treats audit logging of member-record views as optional or later-phase.; Plans to answer the HIPAA questionnaire without evidence for each answer.; Accepts a critical or high finding as deferred past M4 without a documented exception.

### Data engineer

**Parsing fixed-width AS/400 export files** [MUST] · clause 6.2 · tests Fixed-width export files

Question: The legacy claims history arrives as fixed-width export files from the Client's AS/400 claims system (SOW 6.2). How would you confirm field positions against the layout and handle a record whose width does not match before any load?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention fixed-width files or field positions. | Mentions fixed-width files but does not say how the layout is confirmed or how a bad record is handled. | Describes confirming each field position against the supplied layout, and quarantining a record whose width does not match with its position and reason recorded. | Meets the bar and explains how the layout is checked against a sample of real records from each export so a layout error is found before the full load. |

**Map, cleanse and load into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16, Fixed-width export files

Question: The ETL jobs map, cleanse and load the legacy history into PostgreSQL 16 (SOW 6.2). How would you show that the migration dress rehearsal load for M3 reconciles to the source record counts and totals?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention PostgreSQL 16 or reconciliation. | Mentions the load and the database but does not show how counts or totals are reconciled. | Describes the map, cleanse and load steps into PostgreSQL 16, and reconciles record counts and totals from source to target for the dress rehearsal with a written result. | Meets the bar and explains how a reconciliation difference is traced to the transform rule that caused it, so the fix is made at the rule and not on the data. |

**Load defect support during hypercare** [nice] · clause 6.2

Question: During go-live and hypercare, a defect is found in loaded historical claims (SOW 6.2). How would you isolate it, correct it and rerun the affected load without changing live member-facing data directly?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe isolating or rerunning a load. | Describes a fix but not how the affected load is isolated or rerun. | Describes isolating the affected records, fixing the transform, rerunning only the affected load, and reconciling the result, with no direct edits to live data. | Meets the bar and explains how the rerun is rehearsed against a copy before it runs against the live store, and how the change is recorded for the hypercare exit. |

Red flags: Loads legacy history without reconciling record counts and totals to the source.; Plans to edit live member-facing data directly to correct a historical load defect.; Assumes the legacy export is a standard format without checking the fixed-width layout.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Reads the SOW and the staffing plan and confirms the budget overrun position is understood. | Written summary of the budget position and the two options (scope trim or change request) sent to the tech lead. | W15 |
| End of week 1 | Fri 15 Jan 2027 | Sets up the client dependency register covering the client-owned items in SOW 5.2. | Dependency register shared with the client sponsor, with each client-owned item named and assigned an owner. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Agrees the M1 sign-off pack with the tech lead and the client sponsor. | M1 sign-off pack reviewed and accepted in writing by the client sponsor. | P1 |
| Day 30 | Tue 09 Feb 2027 | Runs the first weekly status and SteerCo cycle with milestone tracking through M2. | SteerCo pack issued showing status against M2 and the budget position. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Reviews the architecture decisions needed for M1 and the scope boundaries in the SOW. | List of open architecture decisions, each with a named owner. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Sets code review rules for the single codebase shared by the member and provider portals. | Review checklist in use on the first merged changes. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Signs off the architecture for M1 with the integration, data and security leads. | Architecture sign-off record covering the system of record, the Epic read and write paths and the audit logging design. | P1 |
| Day 30 | Tue 09 Feb 2027 | Leads Build 1 design reviews for the member portal and the API. | Review notes recording each decision and any reversal for the P2 workstreams. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Confirms which items Orbitline configures in the client AWS account and which the client owns. | Written boundary note listing Orbitline-owned and client-owned items in the AWS footprint. | W14 |
| End of week 1 | Fri 15 Jan 2027 | Sets up the infrastructure-as-code layout and state handling for the AWS footprint. | Plan output for the non-production stack reviewed and accepted by the tech lead. | W14 |
| End of week 2 | Fri 22 Jan 2027 | Closes the open pipeline and monitoring tooling question with the delivery manager. | Written decision record naming the chosen CI/CD and monitoring tools, signed off by the client. | P1 |
| Day 30 | Tue 09 Feb 2027 | Runs the first pipeline build that promotes to the non-production stack. | Successful pipeline run record linked from the status report. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Reads the claims status rules requirements and the source of the 61 adjudication codes. | Short note listing the source of the code list and the named owner of the mapping. | W4 |
| End of week 1 | Fri 29 Jan 2027 | Sets up the FastAPI service skeleton on Python 3.12 connected to PostgreSQL 16. | Service runs in the development setup and passes its health check. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Agrees the application-side Okta OIDC settings with the client identity team. | Written list of application-side OIDC settings accepted by the client identity team. | W5 |
| Day 30 | Tue 23 Feb 2027 | Delivers the first member portal API endpoints for sign-in and claim views in staging. | Endpoints deployed to staging with a passing test run. | P2 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Reads the member and provider portal requirements alongside the supplied designs. | List of screens with the supplied design source recorded for each. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Sets up the shared React 18 and TypeScript codebase for both portals. | Shared build runs for both the member portal and the provider portal entry points. | W2 |
| End of week 2 | Fri 05 Feb 2027 | Builds the sign-in and claims list screens for the member portal. | Screens reviewed against the supplied designs with no open design gaps. | W1 |
| Day 30 | Tue 23 Feb 2027 | Demonstrates the member portal in staging with the API connected. | Staging demonstration recorded against the P2 scope list. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Reviews the FHIR R4 read and write scope and confirms that Orbitline does not configure Epic. | Note confirming the Epic boundary, with the client dependencies list attached. | W6 |
| End of week 1 | Fri 29 Jan 2027 | Requests the FHIR API credentials and the non-production Epic environment through the delivery manager. | Request logged with the client and recorded as a client dependency. | P1 |
| End of week 2 | Fri 05 Feb 2027 | Sets up SMART Backend Services authentication against the non-production environment once credentials arrive. | Token exchange succeeds and the outcome is logged. | W6 |
| Day 30 | Tue 23 Feb 2027 | Runs the provider claim write-back in the non-production environment with queue and retry. | Test run showing queued submissions retried and none lost. | W7 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Reads the WCAG 2.2 Level AA scope for the member portal. | Scope note confirming the member portal as the only portal in conformance scope. | W13 |
| End of week 1 | Fri 29 Jan 2027 | Sets up the automated conformance checks and the screen-reader test plan. | Test plan covering manual NVDA and VoiceOver passes with pass criteria. | P3 |
| End of week 2 | Fri 05 Feb 2027 | Runs the first automated conformance pass on the member portal in staging. | Defect list with each failure tagged to a WCAG 2.2 criterion. | P2 |
| Day 30 | Tue 23 Feb 2027 | Holds a joint review with the frontend engineers on screen-reader findings and fix ownership. | Review notes assigning an owner and a retest step to each open finding. | P3 |

### Security engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Reads the penetration-test and HIPAA questionnaire obligations and the audit logging requirement. | Obligations list with the source clause recorded for each item. | W10 |
| End of week 1 | Fri 29 Jan 2027 | Agrees the audit log store, retention and export design for member-record views. | Design note signed off by the tech lead covering the 6-year retention and the export. | W12 |
| End of week 2 | Fri 05 Feb 2027 | Starts the HIPAA risk assessment questionnaire with the tech lead and the client. | Questionnaire answers mapped to encryption, audit logging and access control, each with an owner. | W11 |
| Day 30 | Tue 23 Feb 2027 | Leads penetration-test triage for the member portal. | Triage log with a severity recorded for each finding. | P2 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Reads the legacy claims history layout and the AS/400 export files. | Field layout list received from the client and filed with the data team. | W8 |
| End of week 1 | Fri 26 Mar 2027 | Sets up the ETL job skeleton that reads the fixed-width files. | Job parses a sample file and reports the record counts. | W8 |
| End of week 2 | Fri 02 Apr 2027 | Agrees the reconciliation rules for the legacy claims history with the tech lead. | Signed reconciliation specification listing the counts and totals to match. | P3 |
| Day 30 | Tue 20 Apr 2027 | Runs the migration dress rehearsal load into PostgreSQL 16. | Reconciliation report showing the counts and totals match the source. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
