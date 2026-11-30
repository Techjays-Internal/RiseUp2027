# Project summary: Nova

Sources read (all on this laptop, read-only): the PRD (v5.2, 5 Nov), the bid entry SOP, and the README, API routes and main screen of the source code copy. Real email samples were moved out of project-context and not read.

## Features
- Reads every email in the estimating mailboxes (Microsoft Graph), around the clock.
- Gives each email one type (about 40 types), folds duplicate copies and forwards, unpacks digests, reads the job code in forward subjects.
- Screens new invitations against five checks, with a written reason; tags the company entity: ELC (prevailing wage) or EPL (open shop). No wage signal: a person picks, never a default.
- Finds rebids, and links addenda, date changes and RFI answers to the right opportunity.
- Qualified opportunities go into the ERP automatically at Pending Approval, never further. The branch manager decides in the ERP.
- Drafts replies and forwards (missing landscape sheets, wrong company, "are you bidding?"); a person sends them.
- Screens: Today (three tabs: Needs you, Update in the ERP, Handled for you), email card with "Why" and "Every step I took", Opportunities, Pre-quals, Design requests, No-go list, All mail, Dashboard, Settings, Users, Help.
- Rules everywhere: every action can be undone for 6 seconds; nothing is hidden or deleted; low confidence goes to a person.

## User roles
- PRD: four roles: coordinator, SOP owner, admin, read-only. Users screen is admin only.
- SOP (manual process today): sales coordinator, estimating coordinator, chief or senior estimator.
- Week 1 tests use the one QA test account; its role is still to be confirmed.

## Where bugs cluster
- No ticket export shared, so no bug counts yet.
- Risk areas named in the PRD: classification of all email types, duplicate folding (the same invite arrives up to 8 times), ELC/EPL tagging, rebid matching (false links), ERP entry fields.

## Smoke candidates (from the PRD acceptance scenarios, read-only only)
- S-01: Today opens; the three tab counts add up to the All mail total.
- S-03: switching main and secondary tabs works; the choice is remembered.
- S-31: any card shows Why and "Every step I took".
- S-32: All mail filters and search combine; "X of N emails shown".
- API: `/api/health` (no login needed), `/api/stats`, `/api/projects`, `/api/messages` (login needed).

## Test environment for the bootcamp
- Dev only, synthetic test data. Staging (real-time business email) and Production are out of scope.

## What Staging shows today (tester, 1 Dec; check the same on Dev)
- Today follows the PRD: three main categories (Needs you, Update in the ERP, Handled for you), each with subcategories by email type and action.
- Sidebar: All mail, Today, No-go list, Dashboard, Settings.
- Not in the sidebar yet, but in the PRD: Opportunities, Pre-quals, Design requests, Users, Help.
- The source code copy is a different (older) version. Expected behaviour comes from the PRD; actual behaviour from the deployed app.

## Open questions
- Opportunities, Pre-quals, Design requests, Users and Help are in the PRD but not in the Staging sidebar. Not built yet, or hidden for this role?
- The code copy showed a confidence percent; the PRD says none on screen. Check on Staging.
- Which role does the QA test account have?
- Is Dev or Staging connected to the ERP sandbox only? (asked, request 1)
- Login: Microsoft Entra ID in front of UI and API (README). Unattended login for CI is asked (request 1).
- Project context: no existing test cases or ticket export shared.
