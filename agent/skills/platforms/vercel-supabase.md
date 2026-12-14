# Platform: Vercel + Supabase (+ Trigger.dev) (Irona)

Use this when the app is a Next.js app on Vercel with Supabase for Postgres, Auth and RLS.

- Compose `modules/vercel-nextjs-project` and `modules/supabase-project`. Wire Supabase's
  `url`, `anon_key` and `service_role_key` outputs into Vercel's env vars; never ask a
  person for values Terraform already knows.
- Keep the region the app pins (vercel.json `regions`) and put Supabase next to it
  (`syd1` with `ap-southeast-2`); `policy_check` enforces the pairing.
- GCP project `var.secrets_project` holds hand-filled values: read each with
  `data "google_secret_manager_secret_version"` and list every ID in `secrets.txt`.
  Variables always supplied by `scripts/plan.sh`: `secrets_project`, `vercel_team_id`,
  `supabase_organization_id`.
- Configure the sign-in providers the app uses (Irona: Google and Microsoft only);
  their client IDs and secrets are hand-filled.
- The repo may point at live projects: a Supabase `project_ref` in `.mcp.json`, a
  Trigger.dev `project` in `trigger.config.ts`. Create new ones for the new environment.
  Trigger.dev has no Terraform provider: the review must name the live project and say
  how the worker deploys to a new one instead, and which env vars that project needs.
  (Runs 1 and 2 on Irona told the person to run `npx trigger.dev deploy`, which targets
  the live project. `write_env_file` now rejects a review that doesn't name it.)
- Not managed by Terraform: Supabase migrations (`supabase link` then `supabase db push`),
  the Trigger.dev project and worker deploy, the OAuth apps at Google and Microsoft.
