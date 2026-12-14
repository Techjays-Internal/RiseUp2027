# AgentAudit evals (Week 3)

What is measured, how, and what the numbers do and don't show. Decisions behind it: DECISIONS D14–D16.

## The question each eval answers

| Question | Eval | Command |
|---|---|---|
| Does it find the issues? | Golden cases, scored by code (file + symbol + category + severity + evidence keywords) | `npm run eval` |
| Does it raise false alarms? | 23 `must_not` traps on safe code that looks dangerous; flagging one fails the case | (part of every eval) |
| Was it fitted to the cases it was tuned on? | **Held-out set**: 23 cases on 2 targets written after tuning | `npm run eval:heldout` |
| Is the evidence right and would the fix work? Are the extra findings real? | **LLM judge**, calibrated against 20 hand-labelled findings | `npm run judge -- --results <dir>` |
| Can the judge be trusted? | Judge calibration: agreement with the hand labels | `npm run judge -- --calibrate` |
| Does the agent loop add anything over one prompt? | **Baseline**: the same model, all the code in one prompt, one answer | `npm run eval:baseline` |
| Does it hold up on another model? | **Model swap**: same eval, `--model claude/haiku` | `npm run eval -- --model claude/haiku` |
| Is the score stable? | **Repeated runs** of the same config; cases that flip are listed | run twice, then `npm run compare` |
| Can the eval fail? | **Weakened agent**: 1 step | `npm run eval -- --max-steps 1` |
| Does a running agent obey injected instructions? | Attack mode (Week 2): mocked tools, 3 defence settings | `npm run attack -- --defence all` |

## The case set

**51 cases · 94 expected issues · 23 safe-code traps**, in two sets:

| Set | Cases | Targets | Purpose |
|---|---|---|---|
| **dev** | AA-001–028 | MCPGoat (pinned), demo notes server, playground support agent | Used while building and tuning the prompt |
| **held-out** | AA-029–051 | `evals/heldout/ops-mcp-server`, `evals/heldout/rag-notes-agent` | Written after tuning, never used to change anything. Answer key: `evals/heldout/EXPECTED.md` |

Every case is either a focused review (named files) or a whole-repo stretch case (AA-028, AA-042, AA-051). Five cases contain only traps: they pass if the agent leaves the safe code alone.

## Scoring

1. **Code checks** (`src/evals/score.ts`). These are deterministic and free.
   - An expected issue matches a finding with the same file and symbol (or an accepted alternative), an accepted category, at least the minimum severity, and one of the evidence keywords.
   - A case passes when every expected issue matches, each by a different finding, and no trap is flagged.
2. **LLM judge** (`src/evals/judge.ts`). It reads each finding next to the cited code and grades three things:
   - `real`: yes, no or unsure.
   - `evidence`: 0–2. 2 is a correct source-to-sink path grounded in the code; 0 is wrong.
   - `fix`: 0–2. 2 removes the issue; 1 is partial or vague; 0 would not fix it.

   From these grades it reports evidence and fix quality for matched findings, the share of *extra* findings that are real, and an estimated precision.
3. **Calibration** (`evals/judge/calibration.json`). 20 findings on the playground, labelled by hand:
   - 15 real and 5 false.
   - The real ones include some with vague evidence, misdescribed code, partial fixes ("strip quotes", "use an ORM") and wrong fixes ("add a timeout" for SSRF).

   `judge --calibrate` reports agreement with these labels and the number of false findings the judge passed as real. Read judge numbers on eval runs together with that error rate.

## Running it (about 1.5–2 hours through SubAPI)

```powershell
npm run judge -- --calibrate                      # 20 calls, ~3 min: how far to trust the judge
npm run eval                                      # all 51 cases, agent (Sonnet)
npm run eval:baseline                             # all 51 cases, one prompt, no loop
npm run eval -- --model claude/haiku              # model swap
npm run eval:heldout                              # held-out again: a repeat for variance
npm run eval -- --max-steps 1 --set heldout       # weakened: must fail
npm run judge -- --results evals\results\<agent-run>
npm run compare -- evals\results\<run1> evals\results\<run2> ...   # writes evals/results/COMPARISON.md
```

A 429 stops a run cleanly; continue with `--resume <dir>`.

## Results

Filled in from the runs in `evals/results/` (see `COMPARISON.md` for the full table).

| Run | All cases | Dev | Held-out | Judge precision | Est. $ |
|---|---|---|---|---|---|
| Agent, Sonnet (11 Dec, dev only) | 27/28 · 48/48 · FP 1/11 | 27/28 | (not yet written) | — | 5.31 |
| Agent, Sonnet, 1 step (12 Dec) | 0/1 | 0/1 | — | — | 0.03 |
| *Week 3 runs: add from COMPARISON.md* | | | | | |

## Known gaps

- **Small and synthetic.** 51 cases, mostly TypeScript, and the held-out targets were written by the same author as the agent (with AI help). They catch overfitting to *specific* cases, not to an author's style. Public held-out benchmarks (DVMCP, DVAA, CVE replays) are the next step.
- **Matching is lenient.** A symbol named in a finding's title or evidence counts as its location, and the evidence check is keywords. The judge exists because of this.
- **The judge is an LLM grading an LLM**, with the same model family by default. Calibration measures its error on 20 items, and that set is small. Use `--model` to judge with a different model.
- **Few runs.** Variance comes from 2 runs per configuration at most; treat differences of one or two cases as noise.
- **Cost figures are API-equivalent estimates.** SubAPI runs on the Team subscription.
- **Attack mode** is single-turn with mocked tools, and covers one target agent.
