# Handover to the BOS team: what this ops kit is, what's ready, what isn't

Three weeks of RiseUp 2027 (DevOps) built one kit around BOS v1.5: infrastructure as code (Week 1),
self-hosted model serving (Week 2) and an incident-triage agent (Week 3). Everything ran in a sandbox
AWS account (and a capped GCP project); **nothing touched the BOS account, Helios or live services.**
How to run each piece is in README.md; the reasons behind every choice are in DECISIONS.md (D1 to D41).

## Ready to adopt (with the effort it takes)

| Piece | What you get | To adopt | Effort |
|---|---|---|---|
| **Terraform module library** (`modules/aws-*`, 9 modules with examples) | Network, the Compose host (IMDSv2, encrypted disk, SSM only, own settings prefix), secrets in Parameter Store with write-only values, snapshots, alarms, schedule, budget, GitHub OIDC deploy role, model dashboard | Point a root at your account and prefixes (`/salesops-dev`, `/salesops-v15` are refused today on purpose: change the policy rule with the decision) | 1-2 days per environment, plus importing the existing hosts |
| **Single-click apply with approval** (`scripts/aws/tf.sh`) | Plan, review summary, typed approval, apply exactly that plan, destroy gate, approval log with the plan's sha256, account guard | Use as is; add your account to `config.aws.env` | hours |
| **Policy gate** (`policy/`) | checkov plus 3 BOS rules (account pin, no open ports but 80/443, no production prefixes), a self-test and an exceptions register | Add to CI (`ci/github-actions/checks.yml`) | hours |
| **Guardrail templates for agents** (`agentops/templates/`) | A runbook template and a checklist of 16 guardrails, each enforced in code and tested | Read before letting any agent near a server | reading |
| **Model gateway** (`llmops/gateway`) | A Gemini-format front door (the Brain needs only a URL change), per-client hashed keys, rate limits, health, latency/tokens/cost metrics, tested (26 tests) | Run it next to whatever serves the model | 1 day |

## Not ready (and what would close the gap)

| Piece | Why not yet | What it would take |
|---|---|---|
| **The triage agent acting on BOS production** | Tested on 15 incidents in a sandbox (8 scored: 7/8 then fixes, see agentops/results/); one model; no incident with two faults at once; it can't see server-mode pieces it never ran with (mail reader, TLS, Google sign-in) | Run it **read-only** against BOS dev for a month alongside people, record each real incident into the library, and only then consider the approval gate for one runbook (restart_service) |
| **Runbooks beyond the four** | No runbook kills processes, renews certificates, edits files or touches data: those are escalated to a person by design | Write each new one from the template, with preconditions, dry run, rollback and a test of what it must refuse |
| **The fine-tuned model in BOS** | It tags news well (91% vs Gemini's 73% on the public dataset) but lost tool calling, and BOS doesn't tag news today | Label a few hundred real BOS headlines with reps; if it still wins, use it only for tagging (llmops/results/RECOMMENDATION.md) |
| **Self-hosting the Brain's model** | Gemini stays cheaper and better for the Brain's agent work at BOS's volume | Revisit at millions of requests a month (break-even tables in llmops/results/) |
| **Staging in server mode** | Needs Google sign-in, the Gmail reader and real staff lists, all outside the bootcamp | A test OAuth client and synthetic lists (docs/STAGING-SERVER-MODE.md) |

## What we found about BOS's own ops along the way

- **Docker forgets.** It keeps only the last 256 events in memory, and BOS's health checks make two
  every few seconds, so a container that died minutes ago leaves no trace in `docker events`. A
  small systemd unit (`agentops/collect/event-logger.sh`) keeps them; worth adding to every BOS host.
- **A latency metric must start the clock on arrival.** Our gateway first measured after a request got
  a model slot, so under overload its p95 alarm could never fire. Check any queueing service's metrics
  for the same mistake.
- **Same alert, different fix.** "Preflight failed (brain unreachable)" was a stopped container once and a
  bad config change another time; restarting fixes the first and does nothing for the second. The
  host's change log (`/var/log/bos-changes.log`, written by releases and runbooks) is what tells them apart.
- **A destructive fix needs evidence for its target**: the agent once guessed a log file's name right
  from a hint. The gate now refuses any path the evidence didn't show.

## Costs, for planning

Week 1 environments: about $0.32 an hour for staging plus serving, torn down after each use. Week 2: about
$1.30 on AWS, $26 on GCP (mostly a GPU service left warm overnight: the lesson is in DECISIONS.md and
memory). Week 3: under $1 of AWS and about $3 of Gemini (a triage costs about $0.10). The GCP project has a
$50 cap that cuts billing off; AWS has a $75 budget with alerts.
