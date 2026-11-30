# Context-Aware DevOps Agent

**Primary tool — a real LangGraph agent, run on the CLI:**

```sh
./devops-agent/run.sh
```

This is `graph.py` + `checks.py` + `llm.py` + `fixes.py` — the same
architecture style as the Coverage Agent (`backend/app/coverage/graph.py`),
applied to infra instead of SO ranking:

1. **`scan`** (deterministic, no LLM) — `checks.py` inspects the actual repo
   filesystem: Dockerfiles, compose, `.dockerignore`, `config.py`'s secret
   handling, `.github/workflows`, the health endpoint, restart policy,
   `import logging` usage, dependency pinning in `requirements.txt`, the
   seed's fixed RNG, `.python-version`/`.nvmrc`, and whether it's a git repo.
   Each check reports PRESENT / PARTIAL / MISSING with real evidence.
2. **`process_one`** (the human-in-the-loop cycle) — a LangGraph node that
   handles one non-PRESENT finding, asks you **fix / explain / skip / quit**
   in a live terminal prompt, and loops back to itself (a real conditional
   self-edge, not a Python `for` loop) until every finding is handled.
   - *explain* → one bounded LLM call (`llm.py`), falls back to canned
     guidance if the model's unavailable — same resilience pattern as the
     Coverage Agent.
   - *fix* → if the check is one of the three with a safe, mechanical patch
     (`git init`, scaffold a CI workflow, write `.python-version`/`.nvmrc` —
     see `fixes.py`), it's applied directly. Everything else gets an
     LLM-drafted fix **shown to you, never written automatically** — a
     multi-file or judgment-heavy change isn't safe to apply unattended.
3. **`summary`** — recap of what was applied, drafted, or skipped.

First real run (2026-12-05) applied: a CI workflow
(`.github/workflows/ci.yml`, runs pytest + evals + frontend build, needs no
API key since everything's mocked/offline-safe), `.python-version` +
`.nvmrc` matching the Dockerfiles, and `git init`.

---

## Shell-based variant (claude -p, not LangGraph)

The rest of this doc covers an earlier, simpler version of the same idea —
a bash script that calls `claude -p` directly instead of a custom agent.
Kept because it's a useful comparison point and still works, but `run.sh`
above is the real deliverable.


W1 DevOps deliverable ("context-aware infrastructure delivery"). The agent
**is** Claude Code itself, invoked headlessly — `audit.sh` calls `claude -p`
with a prompt that makes it explore this specific repo and report what
DevOps pieces are missing or suggested, grounded in what it actually finds,
not generic checklist advice.

## Run it

Two modes, same exploration, different endings:

```sh
./devops-agent/audit.sh              # automated: report, then exit
./devops-agent/audit-interactive.sh  # interactive: report, then it asks YOU what to act on
```

`audit.sh` is read-only by design — `--allowedTools` is restricted to
`Read`/`Glob`/`Grep` and a few read-only `Bash` patterns, with
`--permission-prompts none` so it never blocks waiting for a confirmation it
can't get in an unattended script. It writes `devops-agent/report.md` and
also prints to stdout. Use this one for CI or a quick re-check.

`audit-interactive.sh` drops the `-p`/print flag, so instead of printing and
exiting it opens a live Claude Code session: same findings, but then it asks
you directly which ones to act on (fix, explain, or skip) rather than
assuming priority itself, and can actually make the fix once you say go
(it's allowed `Edit`/`Write`/full `Bash`, since a human is present to
approve each action live, unlike the unattended script). Use this one when
you want to work through the findings with it, not just read a report.

## Why this counts as "context-aware"

It isn't a static checklist — it reads the actual Dockerfiles, compose file,
`.dockerignore`, env handling, and source before saying anything, and
re-running it after the project changes re-evaluates against the current
state. The first real run (2026-12-05) caught two genuine issues that got
fixed as a direct result: a committed port-override file that silently
diverged from the documented ports, and an `OPENAI_API_KEY` variable shared
between the subAPI dev-chat client and the Coverage Agent's real OpenAI
client (a real key-leak path, not just a style nit) — see `app/config.py`
and `app/agent.py`.

## What's left open (by design, not oversight)

`report.md` also flagged lower-urgency items not fixed this pass: no CI
workflow (the project isn't a git repo yet), unpinned backend dependency
versions, the health check not verifying the database, and the test suite
reseeding the real dev database rather than an isolated one. These are
real, just lower-value-per-minute than the two fixed above given the
submission deadline — left in the report rather than silently dropped.
