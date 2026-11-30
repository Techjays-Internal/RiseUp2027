# App profile: DentalCare
- App: a dental care platform that connects doctors, dental practices, staff and patients (referrals, virtual consultations, patient communication, care workflows) · Type: web app
- Users and roles: Doctor (Admin), Doctor (Practice Member), Practice Staff, Patient
- Critical journeys:
  1. User login and dashboard access: each role logs in and reaches its own dashboard (users must be able to access the application and their permitted features).
  2. Practice-to-practice referral workflow: a doctor or practice staff member creates and shares a patient referral with another practice (referral management is a core healthcare workflow).
  3. Virtual evaluation workflow: a doctor or practice staff member manages and shares a virtual evaluation with the patient (it supports remote patient assessment and communication).
- Test environment: yes (QA and STG reachable; smoke tests use QA) · Accounts: four automation accounts, one per role, created by the tester in QA · API: exists, docs not known yet
- Login: normal email and password, no OTP → automatic login through the set-up step
- Where tests live: smoke-tests on the laptop
- Read-only for now: journeys 2 and 3 create and share records; until the DM agrees the write list, the tests check only what these pages show.
- Open: test accounts (to create), project context (not shared yet), test mailbox and API docs (asked the dev lead), write list (asked the DM), CI answers and CI secrets (asked DevOps via the dev lead)
