# Staging in server mode: what it takes

> **Deferred (D21, 2026-12-03).** For the bootcamp, staging stays in local mode: its
> infrastructure is production-shaped, which is what Week 1 evaluates, and BOS's owner
> offered local mode. Server mode would turn on the Gmail reader and need real-staff lists,
> both outside the bootcamp rules. This page stays as the plan if it's ever needed.

Today staging runs BOS in **local mode** (D18), like dev. "Shaped like production" for the
app means server mode (`docker-compose.yml` + `docker-compose.server.yml`): Caddy on 80/443
with a real certificate, Memory in Google mode, no dev sign-in. The infrastructure is
already production-shaped (t4g.medium, always on, termination protection, 4-hourly
snapshots, 1-minute metrics); the app mode is what's pending.

## What server mode needs, and where each piece stands

| Need | Status | Who |
|---|---|---|
| Ports 80 and 443 open for Caddy and Let's Encrypt | Done (security group); nothing listens there until server mode | |
| Hostname for the certificate | Known: `18-213-114-188.sslip.io` (Elastic IP, stable) | |
| Google sign-in: our own **test OAuth client**, Testing mode, test users only (Ishwarya, 3 Dec) | Not created | The lead, in GCP project `riseup-devops-sandbox` (steps below) |
| `GOOGLE_OAUTH_CLIENT_ID` / `_SECRET` in `/bos-staging/` | `unset` | The lead, with `aws ssm put-parameter --overwrite` (values never in chat or git) |
| `PERSON_TOKEN_ENCRYPTION_KEY` (a Fernet key) | `unset` | Generated straight into SSM, never printed |
| The reps and reading lists `reps.py merge` writes to `local/generated/` (org directory, reading people, leadership list, HubSpot owners) | **Open.** With `BOS_ENV=prod`, BOS expects server-only lists of real staff; those must never come to the sandbox | Ishwarya: which synthetic lists are safe (dev uses made-up ones) |
| Gmail reader off | The server file turns it on; a staging override keeps `salesops-reader` off | Ready to write once the above is settled |
| Test account domain | Memory allows `techjays.com` only | Ishwarya (question 2) |

## Creating the test OAuth client (the lead)

1. Google Cloud console, project `riseup-devops-sandbox` → **Google Auth Platform**.
2. **Branding:** app name "BOS sandbox (RiseUp)", support email yours.
3. **Audience:** External, publishing status **Testing**; add only test accounts as test users.
4. **Clients → Create client → Web application**, authorised redirect URI:
   `https://18-213-114-188.sslip.io/v15/auth/google/callback`
5. Store both values yourself:
   ```
   aws ssm put-parameter --profile riseup-sandbox --region us-east-1 --overwrite --type SecureString \
     --name /bos-staging/GOOGLE_OAUTH_CLIENT_ID --value '<client id>'
   ```
   and the same for `GOOGLE_OAUTH_CLIENT_SECRET`.
