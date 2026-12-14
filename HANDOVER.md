# Handover note for the BOS team: the RiseUp 2027 DevOps ops kit

Three weeks, three pieces. This note says how to run each one, what is ready to adopt, what isn't, and
what it would take to close the gap. Everything is in this bootcamp's repos; nothing below needs a call
to the person who built it.

## The three weeks, and how they fit

| Week | What BOS gets | Where |
|---|---|---|
| 1 | Terraform for BOS hosts (dev and a prod-like staging) | Week 1 reference repo `RiseUp2027/` (the lead's) |
| 2 | A self-hosted model behind a gateway BOS can call (vLLM + LiteLLM, scoped keys, rate limits, Prometheus/Grafana), a QLoRA fine-tuning pipeline, and a measured comparison with hosted Gemini | `RISeUP_week2/` |
| 3 | An incident-triage agent with read-only evidence tools, allow-listed runbooks and an approval gate in code, plus templates to reuse it | `RISeUP_week3/` (this repo) |

The Week 3 agent triages both BOS alerts and the Week 2 serving stack: 6 of the 16 incidents are about
vLLM, the gateway or the GPU host, and two are real Week 2 events.

## How to run the Week 3 pieces

| Piece | Command | Needs |
|---|---|---|
| Rebuild the incident library | `python incidents/build_library.py` | Python 3.10+ |
| Tests (gate refusals, rollback, agent guardrails) | `python -m unittest discover -s tests` | Python |
| Replay and score the recorded runs | `python eval/run_eval.py --prompt v2` then `python eval/compare.py` | Python |
| Triage one incident | `python -m triage.agent incidents/INC-13` | Python (replay) |
| The approval gate with a human | `python runbooks/cli.py INC-05` | Python, a terminal |
| Record new runs | `python eval/run_eval.py --prompt v2 --mode record` | `GEMINI_API_KEY` in `.env` |
| Add another service | `templates/README.md` | |

## Ready to adopt

| What | Why it's ready |
|---|---|
| **The approval gate** (`runbooks/gate.py`, `guardrails/policy.json`) | Small, standard library only, 21 tests covering every refusal path: unlisted runbook, out-of-schema parameter, prod, self-approval, approval before a dry run, tampered or expired approval, rate limits, rollback on a failed step. Every call is in an audit log |
| **The runbook format and templates** (`runbooks/catalog/`, `templates/`) | Parameters are enums, bounded integers or anchored patterns, so free text never reaches a command; each has preconditions, the exact command shown in the dry run, and a rollback |
| **The "no write tool" design** | The agent can only read and report. There is no prompt that makes it act, because the code it runs has no tool that acts |
| **The evaluation harness** (`eval/`, record/replay) | Any change to the prompt, tools or model can be measured on the same incidents, and every committed run reproduces byte for byte |

## Not ready yet, and what it would take

| Gap | Why it matters | To close it |
|---|---|---|
| **No live backends.** Tools read recorded files; runbooks act on a simulated BOS (D69, E11, E12) | The agent has never seen real BOS logs | Implement `EvidenceStore` over Dozzle or `docker logs` (via SSM), Prometheus and the deploy log; implement `check()`/`act()` over SSM. About 2 days, plus a week shadowing real alerts in staging with actions disabled |
| **Synthetic incidents** written by the same person who wrote the agent | Accuracy on them overstates accuracy on real incidents | Record the next 10 to 20 real BOS staging alerts (logs, metrics, deploys around them) and a root cause agreed by the on-call, then rerun `eval/run_eval.py` |
| **Approver identity is a typed name** (E17) | Anyone at the terminal can type it | Bind approval to SSO (or a signed Slack/Teams action) and keep the hash binding |
| **No redaction** before evidence goes to a hosted model (E16) | Real logs contain customer mail addresses and content | Mask addresses and message bodies in the tools (K8sGPT's `--anonymize` pattern), or run the agent on a self-hosted model |
| **One root-cause label convention** not yet agreed (D73) | Origin vs exhausted resource changes the score by 2 incidents | Agree one rule with the on-call team and relabel |
| **Runbook coverage**: 6 runbooks; secrets, network, certificates and host changes always escalate | Most real fixes still need a human | Add runbooks only after the action has been done by hand a few times with a known rollback |

## Measured accuracy (see `results/eval/BEFORE_AFTER.md`)

| Measure (16 incidents, Gemini 3.5 Flash) | v1 baseline | v2 (one change) |
|---|---|---|
| Right root cause first, strict labels | 13/16 | **14/16** |
| Right root cause first, accepting the originating change | 15/16 | **16/16** |
| Right root cause in the top 3 | 16/16 | 16/16 |
| Right runbook or escalation | 16/16 | 15/16 |
| Every cited piece of evidence real and seen by the agent | 16/16 | 16/16 |
| Hard incidents, right first | 4/7 | 5/7 |

What to take from it: the agent finds the cause on these incidents and grounds every claim in evidence
it actually read. Its confidence is not calibrated (about 0.9 whether right or wrong), and it sometimes
suggests a runbook that does not fit (INC-01: rolling back a secret change); the gate's dry run caught
that every time. The incidents are synthetic and few, so this is not yet a production accuracy figure.


## Cost

Gemini 3.5 Flash with thinking: about 24,000 input and 3,500 output tokens per incident (11 tool calls on
average). At the gateway price used in Week 2 ($0.75 / $3.75 per million tokens) that is about $0.03 per
triage. Week 3 created no cloud resources.
