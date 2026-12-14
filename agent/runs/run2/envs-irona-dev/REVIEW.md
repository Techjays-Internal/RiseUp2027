# irona-dev: infrastructure review
**Platform:** Vercel + Supabase + Trigger.dev (from `docs/ARCHITECTURE.md:17`)
**Verdict:** GO WITH CONDITIONS

## What gets created
| resource | purpose | cost note |
|---|---|---|
| Vercel project | Next.js app hosting | Hobby fine for dogfood |
| Supabase project | Postgres database, Auth, RLS | micro size, free tier |

## Wired automatically
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`

## Values a person must fill
`make secret ID=irona-dev-anthropic-api-key` Anthropic API key
`make secret ID=irona-dev-bos-service-key` BOS service key
`make secret ID=irona-dev-data-kek` Data KEK
`make secret ID=irona-dev-gchat-sa-key` Google Chat service account key
`make secret ID=irona-dev-loopmessage-auth-key` LoopMessage auth key
`make secret ID=irona-dev-loopmessage-secret-key` LoopMessage secret key
`make secret ID=irona-dev-loopmessage-webhook-secret` LoopMessage webhook secret
`make secret ID=irona-dev-openai-api-key` OpenAI API key
`make secret ID=irona-dev-pipedream-client-secret` Pipedream client secret
`make secret ID=irona-dev-supabase-jwt-secret` Supabase JWT secret
`make secret ID=irona-dev-trigger-secret-key` Trigger.dev secret key
`make secret ID=irona-dev-typesafe-api-key` Typesafe API key
`make secret ID=irona-dev-google-client-id` Google OAuth client ID
`make secret ID=irona-dev-google-secret` Google OAuth secret
`make secret ID=irona-dev-azure-client-id` Azure OAuth client ID
`make secret ID=irona-dev-azure-secret` Azure OAuth secret
`make secret ID=irona-dev-app-url` App URL
`make secret ID=irona-dev-bos-hourly-cap` BOS hourly cap
`make secret ID=irona-dev-bos-url` BOS URL
`make secret ID=irona-dev-gchat-project-number` Google Chat project number
`make secret ID=irona-dev-gchat-sa-email` Google Chat service account email
`make secret ID=irona-dev-jev-enabled` JEV enabled flag
`make secret ID=irona-dev-loopmessage-sender` LoopMessage sender
`make secret ID=irona-dev-mcp-allowed-emails` MCP allowed emails
`make secret ID=irona-dev-pipedream-client-id` Pipedream client ID
`make secret ID=irona-dev-pipedream-environment` Pipedream environment
`make secret ID=irona-dev-pipedream-project-id` Pipedream project ID
`make secret ID=irona-dev-portfolio-preview-file` Portfolio preview file
`make secret ID=irona-dev-step-approve` Step approve flag

## Repo rules
- `CLAUDE.md:24`: **NEVER use the service-role key on a user-facing request** (it bypasses RLS). Service role only in trusted server jobs / Trigger.dev tasks. (Enforced by app code)
- `CLAUDE.md:48`: The production worker runs `main` only: deploy it from a clean checkout of `main` (`trigger.config.ts` refuses anything else). (Condition on the person deploying)
- `docs/ARCHITECTURE.md:47`: Supabase client uses the publishable/anon key + the user's session (RLS enforced). Service-role key only in trusted server jobs. (Enforced by app code)
- `docs/SECURITY.md:31`: (service-role) access is confined to background jobs and is never exposed to a user request. (Enforced by app code)
- `docs/SECURITY.md:51`: the application runtime's secret store — never in the database, never in the logs. (Enforced by Vercel secret env vars)
- `docs/bos/ONBOARDING.md:35`: Never onboard or test on [redacted client]'s account (tenant [redacted-tenant-id]). It is a client's production tenant. No invites, no switches, no trial runs. (Condition on the person testing)
- `docs/specs/00-foundations.md:74`: Every tenant-scoped query goes through RLS. NEVER use the service-role key on a user-facing request. NEVER write raw SQL that bypasses `tenant_id`. (Enforced by app code)
- `docs/specs/07-proactive-delivery.md:19`: `SUPABASE_JWT_SECRET` must be added to `.env.local` and the Trigger.dev env (operator action, flagged in the plan). (Enforced by Terraform wiring it to Vercel)

## Not managed by Terraform
1. `Trigger.dev dashboard` (Create Trigger.dev project)
2. `npx trigger.dev deploy` (Deploy Trigger.dev worker)
3. `supabase link --project-ref <project_ref> && supabase db push` (Apply Supabase migrations)

## Checks
- Validate: passed
- Policy: passed
- Plan: did not run (missing `VERCEL_API_TOKEN`, `SUPABASE_ACCESS_TOKEN`)

## Assumptions and open questions
- Supabase instance size is micro for dev.
