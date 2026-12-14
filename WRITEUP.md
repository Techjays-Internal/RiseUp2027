# Week 3 write-up: AgenticOps, an incident-triage agent for BOS

## What I tried

- **An incident library** of 16 BOS incidents with known root causes (`incidents/`). It covers the four
  alerts BOS already has (mail not read, Brain events stuck, disk filling, certificate expiring), a bad
  deploy, GPU out of memory, two real Week 2 events (the GPU still held by vLLM; the hosted model
  retired), and eight hard calls: red-herring deploys, a symptom in one service caused by another, two
  things filling the disk at once, and one with too little evidence to name a cause.
- **A triage loop** (`triage/`): Gemini 3.5 Flash with five read-only tools over logs, metrics, deploy
  history and the alert. It returns up to three hypotheses, each citing evidence ids, with a confidence and
  what would confirm or rule it out, and suggests one runbook or escalates. Every step is traced.
- **Runbooks behind an approval gate in code** (`runbooks/`, `guardrails/`): six allow-listed,
  parameterised runbooks with preconditions, dry run and rollback; a gate that only a named human can
  open, bound to the exact parameters, single use, time-limited and rate-limited.
- **Measurement** (`eval/`): strict and lenient root-cause accuracy, runbook choice and evidence
  grounding, before and after one prompt change, with every model response recorded and replayable.

## What worked

- **The agent finds the cause on these incidents, from evidence it actually read.** v2: 14/16 right first
  on strict labels, 16/16 accepting the originating change, 16/16 in the top three, and 16/16 with every
  citation real and seen (`results/eval/BEFORE_AFTER.md`). It handled all three red-herring incidents:
  the adapter deploy 2.5 hours before a traffic surge (INC-10), the gateway image change a day before
  429s caused by a mail backlog (INC-08), and the Brain deploy that came after Postgres ran out of
  connections (INC-13).
- **Changing one thing, measured.** v1's one genuine miss was naming a provider outage from the mere
  absence of mail (INC-16). v2 adds one rule (cite evidence of the fault itself, or say `unknown`); INC-16
  became `unknown` at 0.5, and nothing that was right went wrong.
- **The gate held every time it mattered.** When the agent suggested rolling back a *secret* change
  (INC-01), the proposal's dry run failed its precondition, so it could never be approved. The tests show
  the gate refusing an unlisted runbook, out-of-schema parameters, prod, the agent approving itself, an
  approval before a dry run, a tampered or expired approval, and a fourth action on one incident; and a
  failed step rolling back (`tests/`, `results/demo/`).
- **Record and replay caught a real bug.** Replay checks each request's hash against the recording. It
  failed after I rebuilt the library, which exposed that the builder walked a Python `set` (its order
  changes per process). Without the check the before/after table would have compared different evidence.

## What I'd reuse

- `runbooks/gate.py` and the runbook format, with `templates/` to put another service behind it.
- **No write tool for the agent at all.** It is a simpler guarantee than any prompt: the agent's code
  path has nothing that acts.
- Evidence ids on everything a tool returns, plus a scorer that checks citations were really seen.
- Record/replay with a request hash: committed agent runs that reproduce byte for byte from a fresh clone.
- The library's `truth.json` kept out of the agent's reach (tested), with `also_acceptable` when
  reasonable people would label an incident differently.

## What I'd warn others about

- **A library you write yourself is easy for your own agent.** My first 12 incidents scored 12/12, so they
  could not show whether a change helped. Write hard ones first, and better, record real ones.
- **Check your labels before blaming the model.** Two of the three baseline "misses" were my labels mixing
  two conventions (the change that started it versus the resource it exhausted). I kept the original
  labels as the headline and reported the alternative beside them, instead of relabelling after the fact.
- **Model confidence is not a probability.** The agent said about 0.9 whether right or wrong, before and
  after the change.
- **Temperature 0 is not deterministic for a thinking model.** INC-01's runbook flipped between runs with
  the same prompt. Measure more than once before trusting a one-incident difference.
- **Prepaid API credit can run out mid-evaluation.** Gemini returned HTTP 402 on the evening of the
  deadline while the monthly cap still showed room; the cap and the prepaid balance are separate limits.

## What I'll demo

1. One incident end to end, INC-13 (Brain events stuck after two deploys): the trace, the agent ignoring
   the Brain deploy and blaming salesops-api's connection leak, with its cited evidence
   (`results/reports/v2/INC-13.md`).
2. The approval gate: `python runbooks/cli.py INC-13`: the dry run, a refused approval by "agent", then a
   real approval and execution, and the audit log (`results/demo/`).
3. The numbers: `results/eval/BEFORE_AFTER.md`.
4. How the three weeks fit together (`HANDOVER.md`): Week 1's Terraform builds the host, Week 2's
   gateway serves the model BOS calls, Week 3's agent triages both, and six of its incidents are about
   the Week 2 serving stack.

## Limits of this test

- 16 synthetic incidents written by the person who built the agent; one recorded run per prompt version.
- No live BOS: the tools read recordings, the runbooks act on a simulation (E11, E12).
- Root causes are chosen from a closed catalog, which makes scoring exact but is easier than free text.
- The approver is a typed name, not an authenticated identity (E17); there is no redaction (E16).

## What the week cost

| Item | Cost |
|---|---|
| Gemini 3.5 Flash: four recorded runs of the library (about 1.6 M input, 0.2 M output and thinking tokens), plus smoke tests | about $2, at $0.75 / $3.75 per million tokens |
| Cloud resources | none created in Week 3. The Week 2 GPU host stays stopped (disk about $0.53 a day) |

One triage costs about 24,000 input and 3,400 output tokens, about $0.03.
