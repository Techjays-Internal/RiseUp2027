# Web app

A Next.js app that signs people in with Google, stores deals in Neon, and runs the same Gap Finder
engine as the command-line tool. Hosted on Vercel.

## What it does

1. **Sign in** with your Techjays Google account.
2. **New deal:** upload the sales side (pitch deck, RFP response, SOW draft, call notes). Optionally
   upload the delivery side (architecture doc, delivery notes).
3. **Run gap analysis:** each promise from the sales side is checked against what the platform can do
   and, if uploaded, against the delivery side.
4. **Report:** readiness score, the questions delivery must answer, and suggested SOW wording you can
   copy. A person decides what goes into the SOW. The tool does not edit contracts.

Use fictional or anonymised documents only until the company has approved real client data.

## Layout

| Path | Purpose |
|---|---|
| `app/` | Pages and server actions (Next.js App Router) |
| `auth.ts` | Google sign-in and the domain check |
| `lib/db.ts` | Neon connection (reads `DATABASE_URL`) |
| `lib/config.ts` | Reality base and categories, shared with the Python engine |
| `api/analyse.py` | Vercel Python function that runs `gapfinder` |
| `db/schema.sql` | Database tables (two document roles: sales, delivery) |
| `scripts/migrate.mjs` | Applies the schema |

## Setup

### 1. Environment variables

Local: copy `.env.example` to `.env` and fill it in.
Vercel: add the same names under **Settings → Environment Variables** (Production).

| Name | Where to get it |
|---|---|
| `DATABASE_URL` | Neon dashboard, pooled connection string (mark as Sensitive) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Auth Platform, Clients |
| `AUTH_SECRET` | Random, 32+ characters |
| `ANALYSE_SECRET` | Random, 32+ characters |
| `ALLOWED_EMAIL_DOMAIN` | Optional, default `techjays.com` |
| `ANTHROPIC_API_KEY` | Optional. Without it the rules engine runs |

Generate a random value (Windows PowerShell):

```powershell
-join ((48..57) + (65..90) + (97..122) | Get-Random -Count 40 | ForEach-Object { [char]$_ })
```

### 2. Create the tables

Run once against the Neon database (uses `DATABASE_URL` from `.env`):

```bash
npm install
npm run db:migrate
```

### 3. Google redirect URIs

Both must be listed on the Google OAuth client:

- `http://localhost:3000/api/auth/callback/google`
- `https://<your-vercel-domain>/api/auth/callback/google`

### 4. Run locally

```bash
npm run dev
```

Open http://localhost:3000. The Python function only runs on Vercel, so for local analysis set
`ANALYSE_SECRET` in `.env` and run `vercel dev`, or test on the Vercel preview.

## Notes

- Analysis can take 30 to 40 seconds with Claude. The function is allowed 120 seconds in `vercel.json`.
  Vercel's free plan may cap this lower.
- Every signed-in Techjays account sees every deal. Agreed for the working model; per-deal access is a later refinement.
- The Python function refuses calls without the `ANALYSE_SECRET` header.
