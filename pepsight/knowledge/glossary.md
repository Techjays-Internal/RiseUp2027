# Pepcare business glossary

Definitions here come from the Pepcare backend (admin analytics service and Django
model choices). They override any interpretation inferred from table or column names.

## Practices and plans

- **Plans** (`subscription_plan_master`): 1 = Trial, 2 = Basic, 3 = Share, 4 = Plus, 5 = Pro.
- **Paying plans**: Share, Plus and Pro. Trial and Basic are not paying.
- **A practice's current plan**: the plan of its most recent (`created_on` DESC)
  `subscription_practice_details` row with `is_active = true`,
  `subscription_type = 1` (practice-level) and `user_id IS NULL`. Join
  `subscription_plan_details.subscription_plan_id` to get the plan.
  A practice with no such row counts as Basic.
- **Do NOT use `practice_master.subscription_plan_details_id`** for the current plan.
  It is not kept in sync and still points to old plans for some practices.
- **Do NOT count "any active row"**: a practice can have an old row still marked active
  next to a newer one. Only the most recent active row counts.
- Reference SQL for the current plan of every practice:

```sql
SELECT DISTINCT ON (s.practice_id) s.practice_id, d.subscription_plan_id
FROM subscription_practice_details s
JOIN subscription_plan_details d ON d.id = s.subscription_plan_details_id
WHERE s.is_active AND s.subscription_type = 1 AND s.user_id IS NULL
ORDER BY s.practice_id, s.created_on DESC
```

- `subscription_practice_details.subscription_change_type`: 1 = UPGRADE, 2 = DOWNGRADE,
  3 = NEW SUBSCRIPTION, 4 = CYCLE CHANGE, 5 = MEMBER COUNT CHANGE.
- `subscription_practice_details.payment_type`: 1 = CARD PAYMENT, 2 = US BANK ACCOUNT, 3 = OTHERS.
- `subscription_payment_details.payment_status`: 1 = PENDING, 2 = SUCCESS, 3 = IN-PROGRESS,
  4 = REQUIRES_ACTION, 5 = FAILED, 6 = OTHERS.
- `subscription_plan_terms.no_of_months`: 1 = monthly, 2 = yearly (12 months).
- `subscription_practice_team_members.role`: 1 = ADMIN, 2 = CO-ADMIN, 3 = MEMBER.

## Trials

- Trial length is 60 days. A practice's **trial end** = its most recent Trial
  (plan 1) practice-level row's `start_date` + 60 days. Do NOT use the stored
  `end_date` for trial-end questions.
- **Trial converted to paid**: the practice's latest practice-level subscription row
  (by `created_on`, active or not) is a paying plan (Share, Plus, Pro).
- **Trials ending soon** exclude practices whose latest row is already a paying plan.
- Trial dates are compared by **calendar day**, not timestamp, and windows include
  **both ends and today**:
  - "trial ended in the last N days": `current_date - N <= trial_end <= current_date`.
  - "trial ending in the next N days": `current_date <= trial_end <= current_date + N`
    (a trial ending today counts, 0 days left).

## Referrals

- **Referrals created**: rows in `patient_referral` excluding drafts (`status = 3`).
  Do not additionally filter on `is_active` unless asked.
- `patient_referral.referral_type`: 1 = TRADITIONAL, 2 = VIRTUAL.
- `patient_referral.status`: 1 = ACTIVE, 2 = INACTIVE, 3 = DRAFT.
- **Referral outcome / status** lives in `referral_user_mapping.status` (one row per
  doctor or staff member on the referral), not in `patient_referral`:
  1 = PENDING ACTION, 2 = REFERRAL SENT, 3 = ACTIVE, 4 = DECLINED TREATMENT,
  5 = ACCEPTED TREATMENT, 6 = LIMBO, 7 = PATIENT TO BE MONITORED,
  8 = TREATMENT NOT RECOMMENDED, 9 = CONTACTED, 10 = SCHEDULED.
- **Counting referral statuses** (for example "how many accepted treatment"): count
  `referral_user_mapping` rows with that status, as the admin portal does.
- `referral_user_mapping.user_type`: 1 = DOCTOR, 2 = STAFF.
- **Sent referral** (the admin portal's "Referrals > Sent"): a `referral_user_mapping`
  row with `user_type = 1` (doctor recipient; the staff copies don't count),
  `is_active = true`, on a `patient_referral` with `status = 1` (ACTIVE).
- **Opened**: a sent referral is opened when a `referral_activity` row exists for that
  mapping (`referral_user_mapping_id`) with `action_type = 2` (STATUS_CHANGED) and
  `new_value = 'Active'`. Do NOT use `referral_user_mapping.status` or
  `first_opened_at` to decide opened vs unopened: a referral can be opened and later
  move on to other statuses.
- **Unopened for N days**: a sent referral with no such activity row and mapping
  `created_on <= now() - interval 'N days'`.

## Virtual evaluations

- **Evaluations created**: all rows in `virtual_evaluation` (no status filter).
- **Evaluations completed**: `virtual_evaluation.is_consultation_completed = true`.
- `virtual_evaluation.patient_type`: 1 = CURRENT PATIENT, 2 = NEW PATIENT.
- `virtual_evaluation.interested_in_treatment`: 1 = INVISALIGN, 2 = BRACES, 3 = OPEN TO OPTIONS.

## Progress reports

- **Sent progress reports**: `progress_report` rows excluding drafts (`status = 3`).
- `progress_report.status`: 1 = ACTIVE, 2 = INACTIVE, 3 = DRAFT.
- `progress_report.report_type`: 1 = ORTHODONTICS, 2 = DENTAL.

## Users and doctors

- `user_type` / `user_profile_details.user_type_id`: 1 = Doctor, 2 = Staff, 3 = Patient.
- **Doctors activated** on a date: `user_profile_details.activated_on` on that date with
  `user_type_id = 1`.
- **Unclaimed provider placeholders**: `user_profile_details` with `user_type_id = 1`
  and `is_draft = true`. These are not real signed-up doctors.
- **Gone quiet doctors**: doctors (`user_type_id = 1`) whose `auth_user.is_active = true`,
  `activated_on IS NOT NULL`, and `auth_user.last_login < now() - interval '7 days'`.
  Doctors who have never logged in (`last_login IS NULL`) are NOT gone quiet: they are
  invited or unclaimed accounts, not inactive users.
- **Doctor sign-ups** in a period (the admin portal's "account created"): doctors
  (`user_type_id = 1`) whose `user_profile_details.activated_on` is in the period AND
  whose lowercased `auth_user.email` has a `signup_funnel_event` row with
  `step = 'step1_basic_info'` and `created_on` in the same period. Do NOT use
  `auth_user.date_joined` or `activated_on` alone: both also count invited and imported
  accounts that never went through the sign-up form.
- **Meaningful activity** (a user "did something meaningful"): the user appears, at any
  time, as the actor in at least one of these 8 sources:
  1. `patient_referral.created_by_id`
  2. `referral_user_mapping.user_id` where `first_opened_at IS NOT NULL`
  3. `virtual_evaluation.created_by_id`
  4. `virtual_evaluation_invite.sender_id` where `first_sent_at IS NOT NULL`
  5. `virtual_evaluation_activity.performed_by_id` where `action_type IN (5, 9)`
  6. `virtual_recall.created_by_id`
  7. `chat_messages.sender_id` for active messages (`is_active`) in chat rooms with a
     `virtual_recall_id`, where the sender's `user_type_id` is 1 or 2
  8. `progress_report.created_by_id`
  Logging in, editing a profile or only receiving referrals does not count.

## BAA

- `practice_baa.status`: 1 = none, 2 = pending_external, 3 = signed.
- `baa_sign_request.status`: 1 = pending, 2 = signed, 3 = expired.

## Time ranges

- "Last N days" / "past N days" is a rolling window: `created_on >= now() - interval 'N days'`.
- A named month (for example "November 2026") is `created_on >= '2026-11-01' AND
  created_on < '2026-12-01'`.

## Not in this database

- There is no appointments, scheduling or calendar table. Say so rather than guessing.
