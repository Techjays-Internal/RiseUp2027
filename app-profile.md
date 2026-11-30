# App profile: Nova
- App: AI-powered opportunity screening web app: reads bid invitation emails, extracts project details, folds duplicates, classifies, recommends Go/No-go with reasons; qualified opportunities go to the ERP at Pending Approval · Type: web app
- Users and roles: PRD names coordinator, SOP owner, admin, read-only. Week 1 uses the one QA test account; its role is to be confirmed.
- Critical journeys (tester's words):
  1. Email intake and classification: a user reviews incoming emails and checks they are processed and shown under the correct categories and subcategories. (If this fails, important bid invitations may be missed.)
  2. New opportunity screening: a user opens a new bid opportunity and reviews the extracted project details, Go/No-go recommendation and screening reasons. (If this fails, users may make wrong bidding decisions or miss eligible opportunities.)
  3. Existing opportunity updates: a user reviews addenda, bid deadline changes, RFIs and other updates linked to the correct existing opportunity. (If this fails, users may miss important project changes or bid deadlines.)
  Week 1: read-only checks on synthetic test records.
- Test environment: **Dev only**, synthetic test data. Local runs, API tests and GitHub Actions all target Dev. Staging (real-time business email) and Production are out of scope for the bootcamp. · Accounts: shared QA test account · API: yes, no docs yet (`/api/health`, `/api/stats`, `/api/projects`, `/api/messages` seen in the code copy)
- Login: Microsoft SSO with a passkey prompt → log in by hand once and save the session (`npm run login:manual`, `AUTH=manual`)
- Where tests live: smoke-tests on the laptop (separate private QA repository later, if approved)
- Screens seen on Staging (to check on Dev): sidebar All mail, Today, No-go list, Dashboard, Settings; Today has Needs you, Update in the ERP, Handled for you
- Open: CI login without passkey · role list · ERP sandbox check · real data on Dev/Staging · write list · QA repository approval · API docs · processing time · CI answers
