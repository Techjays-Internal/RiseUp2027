# irona-dev: infrastructure review
**Platform:** Vercel + Supabase + Trigger.dev (matches the app's current stack, `vercel.json:3`, `trigger.config.ts:51`, `docs/STATE.md:27`).
**Verdict:** GO WITH CONDITIONS

## What gets created
| resource | purpose | cost note |
|---|---|---|
| Vercel Project | Hosts the Next.js application | Free tier for dev |
| Supabase Project | Postgres database, Auth, and RLS | Billed per hour if above micro |

## Wired automatically
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`

## Secrets a person must fill
`make secret ID=irona-dev-supabase-jwt-secret` (Supabase JWT secret)
`make secret ID=irona-dev-anthropic-api-key` (Anthropic API key)
`make secret ID=irona-dev-openai-api-key` (OpenAI API key)
`make secret ID=irona-dev-pipedream-client-id` (Pipedream client ID)
`make secret ID=irona-dev-pipedream-client-secret` (Pipedream client secret)
`make secret ID=irona-dev-trigger-secret-key` (Trigger.dev secret key)
`make secret ID=irona-dev-gchat-sa-key` (Google Chat service account key)
`make secret ID=irona-dev-bos-service-key` (BOS service key)
`make secret ID=irona-dev-data-kek` (Data KEK)
`make secret ID=irona-dev-loopmessage-auth-key` (LoopMessage auth key)
`make secret ID=irona-dev-loopmessage-secret-key` (LoopMessage secret key)
`make secret ID=irona-dev-loopmessage-webhook-secret` (LoopMessage webhook secret)
`make secret ID=irona-dev-typesafe-api-key` (Typesafe API key)

## Repo rules applied
- `CLAUDE.md:24`: "**NEVER use the service-role key on a user-facing request** (it bypasses RLS)." Enforced by passing `SUPABASE_SERVICE_ROLE_KEY` as a sensitive server-only variable.
- `CLAUDE.md:48`: "Worker code ships with `npx trigger.dev deploy`, separately from the Vercel push." Enforced by leaving Trigger.dev worker deploy to the operator.

## Not managed by Terraform
- **Database migrations:** Run `supabase link --project-ref <project_ref>` then `supabase db push`.
- **Trigger.dev worker deploy:** Run `npx trigger.dev deploy`.

## Checks
- **Validate:** Passed.
- **Policy:** Passed.
- **Plan:** Did not run. Missing `VERCEL_API_TOKEN` and `SUPABASE_ACCESS_TOKEN` in the environment.

## Assumptions and open questions
- `BOS_URL`, `GCHAT_PROJECT_NUMBER`, `GCHAT_SA_EMAIL`, `LOOPMESSAGE_SENDER`, `PIPEDREAM_PROJECT_ID`, `MCP_ALLOWED_EMAILS` are set to dummy values for dev.
