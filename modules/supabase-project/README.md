# supabase-project

A Supabase project (Postgres, Auth, RLS) with auth settings and the API keys as outputs.

- Wire `url` and `anon_key` into the app as `NEXT_PUBLIC_SUPABASE_URL` and
  `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `service_role_key` as a **sensitive, server-only**
  variable (it bypasses RLS).
- The database password is generated and kept in Terraform state (the provider has no
  write-only option), so the state bucket must stay private.
- Migrations are not applied here. After apply: `supabase link --project-ref <project_ref>`
  then `supabase db push` from the app repo.
- Provider auth: `SUPABASE_ACCESS_TOKEN` in the environment.
