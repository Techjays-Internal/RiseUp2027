# vercel-nextjs-project

A Vercel project for a Next.js app, with its function region and environment variables.

- `env` for plain values, `secret_env` for secrets (stored as sensitive; they skip the
  `development` target because Vercel doesn't allow sensitive values there).
- Set `function_regions` to the region in the app's `vercel.json` and next to its database.
- Code deploys come from Git push (with `git_repository`) or `vercel deploy`; this
  module manages the project and its settings, not deployments.
- Provider auth: `VERCEL_API_TOKEN` in the environment.
