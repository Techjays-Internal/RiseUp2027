# irona-dev: infrastructure review

**Platform:** Vercel + Supabase + Trigger.dev (Vercel hosts Next.js, Supabase for Postgres/Auth/RLS, Trigger.dev for tasks, based on `vercel.json`, `docs/specs/00-foundations.md:8`, and `trigger.config.ts`)
**Verdict:** GO WITH CONDITIONS

## What gets created
| resource | purpose | cost note |
| --- | --- | --- |
| Vercel project | Hosts the Next.js application | check the plan's pricing |
| Supabase project | Postgres database, Auth, and RLS | check the plan's pricing |

## Wired automatically
- `NEXT_PUBLIC_SUPABASE_URL` (from Supabase)
- `NEXT_PUBLIC_SUPABASE_ANON_KEY` (from Supabase)
- `SUPABASE_SERVICE_ROLE_KEY` (from Supabase)
- `NEXT_PUBLIC_APP_URL` (set to `https://irona-dev.vercel.app`)

## Values a person must fill
`make secret ID=irona-dev-anthropic-api-key` (Anthropic API key)
`make secret ID=irona-dev-openai-api-key` (OpenAI API key)
`make secret ID=irona-dev-bos-service-key` (BOS service key)
`make secret ID=irona-dev-bos-url` (BOS URL)
`make secret ID=irona-dev-data-kek` (Data Key Encryption Key)
`make secret ID=irona-dev-gchat-project-number` (Google Chat project number)
`make secret ID=irona-dev-gchat-sa-email` (Google Chat service account email)
`make secret ID=irona-dev-gchat-sa-key` (Google Chat service account key)
`make secret ID=irona-dev-loopmessage-auth-key` (LoopMessage auth key)
`make secret ID=irona-dev-loopmessage-secret-key` (LoopMessage secret key)
`make secret ID=irona-dev-loopmessage-webhook-secret` (LoopMessage webhook secret)
`make secret ID=irona-dev-mcp-allowed-emails` (MCP allowed emails list)
`make secret ID=irona-dev-pipedream-client-id` (Pipedream client ID)
`make secret ID=irona-dev-pipedream-client-secret` (Pipedream client secret)
`make secret ID=irona-dev-pipedream-project-id` (Pipedream project ID)
`make secret ID=irona-dev-supabase-jwt-secret` (Supabase JWT secret)
`make secret ID=irona-dev-trigger-secret-key` (Trigger.dev secret key)
`make secret ID=irona-dev-typesafe-api-key` (TypeSafe API key)
`make secret ID=irona-dev-google-oauth-client-id` (Google OAuth client ID)
`make secret ID=irona-dev-google-oauth-secret` (Google OAuth secret)
`make secret ID=irona-dev-azure-oauth-client-id` (Azure OAuth client ID)
`make secret ID=irona-dev-azure-oauth-secret` (Azure OAuth secret)

## Repo rules
- `CLAUDE.md:23`: `tenant_id` defaults to `auth.uid()` at the DB; app code never sends it. (Enforced by Supabase RLS)
- `CLAUDE.md:24`: NEVER use the service-role key on a user-facing request. (Enforced by Terraform passing `SUPABASE_SERVICE_ROLE_KEY` as a secret env var)
- `CLAUDE.md:48`: Worker code ships with `npx trigger.dev deploy`. (Condition on the person: deploy Trigger.dev worker)
- `docs/ARCHITECTURE.md:47`: Supabase client uses the publishable/anon key + the user's session. (Enforced by Terraform wiring `NEXT_PUBLIC_SUPABASE_ANON_KEY` as public and `SUPABASE_SERVICE_ROLE_KEY` as secret)
- `docs/SECURITY.md:13`: Email bodies are encrypted at rest with a per-tenant key whose master key never... (Enforced by `DATA_KEK` being a secret)
- `docs/SECURITY.md:31`: (service-role) access is confined to background jobs. (Enforced by `SUPABASE_SERVICE_ROLE_KEY` being a secret)
- `docs/STATE.md:42`: For always-on, `npx trigger.dev@latest deploy`. (Condition on the person: deploy Trigger.dev worker)
- `docs/STATE.md:73`: Migration 0011 applied in `supabase/migrations/0011_channel_messages.sql`. (Condition on the person: run Supabase migrations)
- `docs/bos/ONBOARDING.md:35`: Never onboard or test on [redacted client]'s account (tenant [redacted-tenant-id]). (Condition on the person: do not test on [redacted client]'s account)
- `docs/specs/00-foundations.md:8`: Google + Microsoft only. (Enforced by configuring only Google and Azure OAuth in Supabase)
- `docs/specs/00-foundations.md:64`: SUPABASE_SERVICE_ROLE_KEY= server jobs only, never user requests. (Enforced by `SUPABASE_SERVICE_ROLE_KEY` being a secret)
- `docs/specs/07-proactive-delivery.md:19`: `SUPABASE_JWT_SECRET` must be added to `.env.local` and the Trigger.dev env. (Enforced by `SUPABASE_JWT_SECRET` being a secret)

## Not managed by Terraform
1. `supabase link --project-ref <project_ref> && supabase db push` (Supabase migrations)
2. Create a NEW Trigger.dev project (the repo's `trigger.config.ts` points at the live project `[redacted-live-trigger-project]`).
3. Set the required environment variables in the new Trigger.dev project dashboard (e.g., `SUPABASE_JWT_SECRET`, `DATA_KEK`, `SUPABASE_SERVICE_ROLE_KEY`).
4. `npx trigger.dev deploy --project-ref <new_project_ref>` (Deploy the worker to the new project, avoiding the live one).

## Left at code default
- `BOS_HOURLY_CAP`: `120` (`src/lib/decide/run.ts:111`)
- `JEV_ENABLED`: off (`src/lib/classify/jev.ts:44`)
- `LOOPMESSAGE_SENDER`: `"+17374294452"` (`src/app/api/channels/imessage/link/route.ts:25`)
- `PIPEDREAM_ENVIRONMENT`: `"development"` (`src/lib/pipedream/client.ts:11`)
- `STEP_APPROVE`: off (`src/lib/plays/step-flag.ts:7`)

## Skipped
- `BACKFILL_TENANT`, `BOOKING_URL`, `CHAT_EVAL`, `CHAT_EVAL_TENANT`, `CHAT_WORK`, `CI`, `COMPOSE_CAP`, `COMPOSE_TENANT`, `DHARMA_CAP`, `DHARMA_DAYS`, `DHARMA_OUT`, `DHARMA_PROBE`, `DHARMA_SIM`, `DIGEST_COMPARTMENT_ID`, `DIGEST_TENANT_ID`, `EVAL_BRAIN`, `EVAL_TENANT_ID`, `EXPECT_AUTO`, `GROUND`, `GROUND_DEV_MIN`, `INGEST_CONNECTION`, `INGEST_TENANT`, `IRONA_WORKER_PLAYS_ONLY`, `LIVE_TESTS`, `OBSERVE_ONLY`, `OFFERS_TENANT`, `OUT`, `PEEK_TENANT`, `PERSONA_EVAL`, `PLAYWRIGHT_BASE_URL`, `PORTFOLIO_PREVIEW_FILE`, `PREP_REF`, `PREP_TENANT`, `PROBE_ACCOUNT`, `PROBE_ACCT`, `PROBE_APPROVE`, `PROBE_DAYS`, `PROBE_DONE`, `PROBE_DRAFT`, `PROBE_EMAIL`, `PROBE_EVENT`, `PROBE_HANDOFF`, `PROBE_MAX`, `PROBE_MEETING`, `PROBE_MSG`, `PROBE_NAME`, `PROBE_OUT`, `PROBE_PLAY`, `PROBE_TASK`, `PROBE_TENANT`, `PROBE_THREAD`, `PROBE_TIER`, `PROBE_TO`, `REFRESH_TENANT`, `REPLAY_BOARD`, `REPLAY_DAYS`, `REPLAY_EMAIL`, `REPLAY_LIMIT`, `REPLAY_PERSONA`, `REPLAY_TENANT`, `RESCORE_TENANT_ID`, `REVIEW_URL`, `RUN_PLAYS`, `RUN_TENANT`, `SEED`, `SEED_ONLY`, `SENDBLUE_API_KEY`, `SENDBLUE_API_SECRET`, `SEND_TEST_MAIL`, `SENTRY_AUTH_TOKEN`, `SENTRY_ORG`, `SENTRY_PROJECT`, `SHOW_PLAY`, `SHOW_TENANT`, `SIM_EVAL`, `SIM_FULL_OUT`, `SIM_NO_DRAFT`, `SIM_ONLY`, `SIM_OUT`, `SIM_RUNS`, `SIM_TIER`, `SMOKE_AUTH`, `SMOKE_CANCEL`, `SMOKE_INVITE`, `SURVEY_TENANT`, `TITLE_DAYS`, `TITLE_EMAIL`, `TITLE_LIMIT`, `TITLE_NAME`, `TITLE_OUT`, `TITLE_TENANT`, `URL` (read only by tests, evals, scripts, or never read)

## Checks
- Validate: passed
- Policy: passed
- Plan: did not run because `VERCEL_API_TOKEN` and `SUPABASE_ACCESS_TOKEN` are missing.

## Assumptions and open questions
- Assumed Vercel region `syd1` pairs with Supabase region `ap-southeast-2`.
