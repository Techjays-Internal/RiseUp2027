# The harness

What surrounds the model, and what each part is there to stop.

Everything on this page was added because something went wrong, and the
commit that added it says which thing. The point of a harness is not that it
is elaborate; it is that every piece of it is load-bearing.

```mermaid
flowchart TB
    subgraph run["one run — bounded by MAX_STEPS=8 and MAX_COST_USD"]
        direction TB
        P["scenario brief<br/><i>prose rules from a revenue manager</i>"]
        M(["model call<br/><i>SubAPI gateway, emulated tool calling</i>"])
        R{"tool call<br/>requested?"}
        F["final summary"]

        P --> M
        M --> R
        R -->|no| F

        subgraph gate["tool layer — src/tools.py"]
            direction TB
            E["effect gate<br/><i>mutating ⇒ needs approval</i>"]
            L["loop guard<br/><i>same tool + same args ⇒ refused</i>"]
            V["schema validation<br/><i>src/toolschema.py</i>"]
            X["execute<br/><i>CBC, 20s limit</i>"]
            W["fence as untrusted data"]
            E --> L --> V --> X --> W
        end

        R -->|yes| E
        W --> M
    end

    M -.->|"tokens, latency, cost<br/>per step"| T[("trace<br/>traces/*.jsonl")]
    W -.->|"args hash, result,<br/>instruction markers"| T
    T --> G["grader.py<br/><i>was the answer right?</i>"]
    T --> J["trajectory.py<br/><i>was the path sane?</i>"]
```

## Reading it as a sequence of refusals

A tool call has to get past four things before it runs, and they are ordered
cheapest-first on purpose — the ones that cost nothing reject the most.

| # | gate | refuses | cost | why it exists |
|---|---|---|---|---|
| 1 | **effect gate** | a mutating tool with no approval | ~0 | nothing mutates today; the next tool will |
| 2 | **loop guard** | the same tool with byte-identical arguments | ~0 | a repeat costs a full round trip, ~7,000 prompt tokens |
| 3 | **schema validation** | unknown type, value outside 0..1, missing field, misspelt scope, date outside the scenario | 0.2–1.6 ms | a one-letter typo once turned an infeasible set into `{"feasible": true}` |
| 4 | **execution** | solver status, or Optimal with no allocation behind it | 400 ms | `solve` once returned `expected_revenue: null` as though it were an answer |

Rejecting at gate 3 costs about **1/2000th** of the solve it prevents.

## What is deliberately *not* here

A harness is also the things you decided not to build. Each of these was
considered and rejected with a reason, not overlooked.

- **No history summariser.** At step 2 of a run, our own content is ~880
  tokens and the gateway bills 7,145. About 88% of the prompt is the
  emulation layer, not us, so the ceiling on summarising our history is ~12%
  of prompt tokens. Removing a whole step saves ~7,000. The loop guard is the
  seven-times-larger lever, and the context window is never close to full at
  eight steps.
- **No content filter on tool results.** Instructions planted in data are
  fenced and flagged, never stripped. A filter that removes "suspicious" text
  from a tool result corrupts the data the tool exists to deliver.
- **No wall-clock kill around a tool call.** Python cannot preempt a thread
  and Windows has no `SIGALRM`, so a thread-based timeout would return control
  while the work carried on behind it. The only external process is CBC and it
  carries its own limit. A bound that does not stop the work is worse than
  none, because it reads like a guarantee.
- **No keyword check on the model's prose.** One was written on Monday and
  deleted the same day: it fired on a correct run. The gap it was meant to
  cover — nothing compares the final summary against what the tools returned —
  is still open, and is named here rather than papered over.

## Where a guard lives decides who inherits it

This project runs two loops against the same tools: the hand-written one in
`agent.py` and the Pydantic AI one in `agent_pydantic.py`. Hardening them
revealed a rule worth keeping.

| guard | lives in | Pydantic path gets it |
|---|---|---|
| schema validation | tool layer | **yes**, free |
| effect gate | tool layer | **yes**, free |
| error wrapping (no stack traces) | tool layer | **yes**, free |
| solver payload check | tool layer | **yes**, free |
| CBC time limit | solver | **yes**, free |
| untrusted fence | agent loop | **no** |
| loop guard | agent loop | **no** |
| cost cap | agent loop | **no** |

Everything in the tool layer was inherited by the second framework without a
line of work, because both call the same `dispatch`. Everything in the loop has
to be written again per framework.

That is an argument for pushing a guard **down** as far as it will go. It is
also the concrete reason a prompt is the worst place of all to put one: the
system prompt already said *do not quietly drop a rule*, and a run dropped one
anyway. A prompt is a request; a tool refusal is a constraint; and a tool
refusal is the only one of the three that survives changing frameworks.

**Open gap, stated plainly:** the Pydantic path is missing the three loop-level
guards. Adding them is untested work until the gateway returns, and shipping an
untested change to the comparison baseline would corrupt the comparison.

## The two things the harness still cannot see

1. **Whether the prose summary matches the tool results.** `grader.py` scores
   the constraint set, `trajectory.py` scores the path. Neither reads the
   sentence the revenue manager would actually act on.
2. **Whether a live model obeys an injected instruction.** `src/injection.py`
   proves the text arrives fenced and flagged. Whether the model ignores it
   needs the gateway, which was down when this was written.

## Running the pieces without an API key

```
python src/selftest.py              # every check above, offline
python src/faults.py                # kill a tool, corrupt data, empty result
python src/injection.py             # the planted-instruction test
python src/run_eval.py --cases      # the golden set and what it covers
python src/trajectory.py            # classify the path of every saved trace
python src/replay.py <trace>        # step through a run that already happened
```
