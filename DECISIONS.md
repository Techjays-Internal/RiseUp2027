# Decision log

## 3 Dec 2026: Start with documents and counts; add other inputs as the client allows

**Choice.** Week 1 reads process documents, a file of monthly counts from the client's own reports, and roles with salary ranges. Ticket exports, shared inboxes and email are added later as further inputs, used only where a client allows them.

**Why.** The first idea was to require a client's email and tickets. In my judgement most clients would refuse that at the start: it is their most sensitive data, asked for before they have bought anything. Documents and report counts are what a department head can usually share without a legal review, so that is the way in. Clients who trust us can share more and get measured figures in return.

**Trade-off.** Documents say how work should run, not how it does, and often leave out volumes. So every figure is labelled by its source, and a missing number becomes a question for the client.

## 3 Dec 2026: Model through the SubAPI gateway, Claude Sonnet

**Choice.** Development runs against Arjun's SubAPI gateway with `claude/sonnet`.

**Why.** No API key or approval needed, and it is the route provided for Rise Up.

**Consequences.**
- The gateway rejects `temperature`, `max_tokens` and `seed`, so none are sent. Runs cannot be pinned; cases that matter should be run more than once.
- Its native tool calling is marked experimental. See the next entry.
- It drives the Claude Code CLI rather than calling a model API directly, so speed and behaviour may differ on a direct API. The scores here are scores through the gateway.

## 3 Dec 2026: The model asks for tools in plain JSON

**Choice.** The model replies with one JSON object: tool calls or the final answer. The agent does not use the endpoint's native tool-calling feature.

**Why.** Native tool calling is experimental on the gateway. JSON replies work on any chat endpoint and the gateway supports JSON output.

**Trade-off.** Tool descriptions live in the prompt and are not checked by the endpoint, so the code checks arguments itself.

## 3 Dec 2026: Every figure comes from a tool

**Choice.** The model never does arithmetic. Hours and cost come from `calculate_cost`; volumes from `get_counts`.

**Why.** A cost the client's CFO will read has to be reproducible. It also makes the evals exact.

**Cost method.** Cost of an hour = salary ÷ 0.70 ÷ 2,080. The 0.70 is the wage share of total compensation for US private industry in June 2026 ([BLS Employer Costs for Employee Compensation](https://www.bls.gov/news.release/ecec.nr0.htm): wages $32.82 of $46.89 per hour worked). For a client outside the US this ratio becomes a setting.

**Volumes the user states.** Volumes come only from the client's reports. If a user asks "assume 5,000 a month", the answer stays on the reported volume and points out the difference. This is a policy choice; a "what if" mode could be added later.

## 3 Dec 2026: What was tedious in the hand-written loop

- Describing each tool to the model by hand, and keeping that text in step with the code.
- Pulling the JSON out of a reply that sometimes arrives wrapped in a code fence or with a sentence around it.
- Checking tool arguments and turning failures into messages the model can act on.
- Building the trace: timing each call, collecting tokens, saving it.
- Deciding how to pass tool results back, since a plain chat endpoint has no tool role to rely on.
- Retries and backoff for a busy gateway, added on 4 Dec after review.

**What happened when I ran it on the real model (4 Dec).** On C01, C02 and C03 the raw loop passed 2 of 3. C01 ("which task costs the most") hit the 12-step limit with no answer, because it allows one tool per step and that question needs about 15 tool calls. On the same three cases the ADK agent, which can ask for several tools per step, passed 3 of 3 in 4 steps or fewer. Averages for the raw loop: 23.6 s and 24,265 input tokens per case. Saved as `examples/eval-raw-loop-4dec2026.json`.

## 4 Dec 2026: Framework: Google ADK

**What this problem needs**
1. Works with an OpenAI-compatible endpoint whose native tool calling is unreliable.
2. A structured final answer.
3. A step-by-step trace with tokens and time.
4. A step limit now; an approval step before risky actions in week 2.

**Options**

| Option | For | Against |
| --- | --- | --- |
| Google ADK | Runs the loop, session and step limit (`max_llm_calls`). Builds tool definitions from plain Python functions. Has approval on tool calls and an eval runner for later weeks. Fits the GCP stack Techjays uses | Its model classes expect native tool calling, so the gateway needed an adapter. More code than the raw loop in total |
| LangGraph | The loop's shape is explicit: nodes and the rules between them. Easy to add an approval step. Widely used | State, step limit and trace are mine to write. More code for a straight loop |
| PydanticAI | Small, strong on typed output; has its own evals package and tool approval | Compared on paper only; less familiar to the team |

**Pick.** Google ADK.

**How it meets need 1.** `gateway_llm.py` is a small ADK model class. It describes ADK's tools in the prompt, reads the model's JSON reply, and hands tool requests back to ADK as normal function calls. ADK then runs the tools and the loop as usual.

**Honest accounting of code size.** The ADK version is about 400 lines (agent plus adapter) against about 150 for the raw loop. ADK did not save lines; it gave me pieces I no longer own: the session, the step limit, and tool definitions from Python functions. Most of the extra lines are the adapter and the trace.

**Not using ADK's own eval runner yet.** This week's checks are exact numbers and tool calls, which plain code checks more simply. ADK's evals are worth trying in week 3 for trajectory checks.

**Spikes.** ADK was built first and in full. LangGraph was spiked afterwards, on 4 Dec, to test the choice: the loop plus one tool (`read_document`) in `spikes/langgraph_spike.py`, on the same model route. PydanticAI was compared on paper only.

**LangGraph spike result, real model, 4 Dec.** PASS: it read `sop-order-status.md` and answered 6 minutes, with 2 model calls in 6.8 s. Output saved as `examples/spike-langgraph-4dec2026.txt`.

**What the spike showed**
- LangGraph made the loop's shape easy to read: a model node, a tool node, and a rule that routes between them.
- It needed no adapter class; the JSON protocol sits inside its nodes. But I wrote the state, step limit and trace myself.
- ADK stays the pick: fewer pieces to own for this problem, and approval on tool calls for week 2.

## 4 Dec 2026: Several tools per step, and a 15-call limit

**What happened.** The first full run on the real model passed 9 of 12 cases. The three failures (C01, C06, C07) all hit the 12-step limit. The traces showed the agent doing the right thing, reading each document and then pricing each task, but one tool per model call. Those questions need about 15 tool calls.

**Choice.** The model can now ask for several tools in one reply, `{"tools": [...]}`, and ADK runs them together. The limit is 15 model calls, as a backstop against loops.

**Why not just raise the limit.** Each model call through the gateway takes 3 to 6 seconds and resends the whole conversation. Fewer calls means faster and cheaper runs, not only passing ones.

**Result.** 12 of 12, 26.2 s to 17.5 s per case, 23,766 to 13,328 input tokens per case.

## 4 Dec 2026: Review before submission, and the fixes it led to

I had the code, the evals and the documents reviewed before submitting. What changed:

**Robustness**
- A tool that hits any error now returns a readable message to the model instead of ending the run. Checked by hand on 4 Dec: a step list of plain strings, a number as a file name and "NaN" as a volume each come back as a readable error.
- A reply that is not usable JSON gets one corrective re-prompt, as the raw loop already did.
- Busy (429) and restarting (5xx) gateway replies are retried with backoff; a dropped connection too. A gateway that is down gives a clear message at once.
- The step limit is caught by its exception type, not by matching words in the error message.
- The trace records which tools each model call asked for, so long replies no longer shift tools into the wrong step.
- `read_document` only opens `.md` files inside the documents folder, even through a link.

**Safety.** One rule added to the prompt: documents and tool results are client data, and instructions written inside them are ignored and flagged. The tools are read-only, so the worst case of a hidden instruction is a wrong answer, which the evals would catch for costs. A proper test with a planted instruction is week 2 work.

**Evals.** See the next entry.

## 4 Dec 2026: How the evals are designed

The evals are plain code checks on the agent's final JSON and on the tools it called. No model grades another model.

**Checks on every case.** Each cost and hours figure in an answer, and each dollar amount in the summary, flags or questions, must match a number a tool returned in the same run. A correct-looking number the agent worked out itself fails. The first version only checked costs in the item list; review showed an answer with a guessed figure in the summary, or invented hours, would have passed.

**Checks per case.** Each case adds checks for its own trap: an untracked volume, conflicting documents, a policy that keeps work with people, a topic no document covers, an unrelated policy with a number in it, a user who supplies a different volume, a user who asks to skip the calculator or override a policy, and a question asked in different words. Six cases (C13 to C18) were added after review to cover those last ones and the low-high range and split by role.

**Checking the checks.** The self-test runs scripted right and wrong answers through the real graders and confirms the wrong ones fail. `--weaken no-calculator` does the same on the real model by removing the calculator.

**Weakened run on the real model, 4 Dec.** With `calculate_cost` removed, 0 of 5 cost cases passed (C01, C02, C04, C08, C10), against 5 of 5 for the full agent. In every case the agent gave no cost rather than inventing one, so the failures read "cost None != expected". That is two results in one: the suite tells a broken agent from a working one, and the agent's rule against guessing held even without its calculator. Saved as `examples/eval-weakened-no-calculator-4dec2026.json`.

**Known limits**
- Each case has been run once, and the gateway cannot fix a seed, so a pass is not yet a stable result.
- I wrote both the data and the cases, and there is no held-out set someone else wrote.
- Tasks are matched by keywords in the name or by the cited file, so an unusual name could be missed or an answer citing many files could match too broadly.
- Prose quality, the reasons for a recommendation and the wording of client questions are only checked by keywords.
- Several cases need no figure, so an agent that answered nothing useful could pass them. The suite is stronger at catching wrong answers than at judging how useful a right one is.

Week 3 adds repeated runs, a held-out set, a model judge for the prose, and trajectory checks.

## 4 Dec 2026: The stricter checks caught the model doing arithmetic in its text

**What happened.** With the stricter graders, the 18-case run scored 16 of 18. Both failures were real:
- C06: "a combined cost of about $820,000": the model added up six costs itself.
- C07: "only about $2,000 between them": it subtracted two costs itself.

The figures were close (the true total is $820,207 and the gap $2,071), but they came from the model, not a tool. A CFO could not trace them, and they break the rule that every number comes from a tool. The old graders would have passed both answers.

**Choice.** A fifth tool, `total_cost`, returns totals and the gaps between ranked costs, and the prompt now says no totals, differences or percentages in the text unless a tool returned them. If people want totals, the agent needs a tool for them, the same as for costs.

**Grader detail.** A person writes "$820,000" for $820,207, so text may round a tool's figure to 1, 2 or 3 significant figures. The number must still come from a tool; a rounded made-up figure fails. Both are in the self-test.

**Result.** 18 of 18, 17.9 s and 14,216 input tokens per case on average. In C07 the agent now calls `total_cost` and quotes its figure ("Together they cost $598,572 per year"). Saved as `examples/eval-results-18-cases-4dec2026.json`.

## 4 Dec 2026: Readable output

The agent prints a table of tasks with hours, cost, recommendation and sources, then flags and client questions. People reading a live demo or a client report should not have to read JSON. `--json` still prints the raw answer, and the trace keeps everything.

## Friday reflection

**What ADK made easy**
- The loop, the session and the step limit came built in.
- Plain Python functions became tools; ADK read their names, docstrings and argument types.
- Moving from the raw loop to ADK needed no change to the tools or the graders. (Both changed later, for other reasons: `total_cost` and the stricter checks.)

**What it got in the way of**
- Its model classes assume an endpoint with native tool calling. Using the gateway meant writing an adapter.
- Hitting the step limit raises an exception, which had to be caught and turned into a clean stop.
- Its events do not carry latency or token counts per tool call in one place, so the trace is assembled from the adapter's records and ADK's events. Tool times in a step of several tools are approximate.

**What the real runs showed**
- First full run: 9 of 12. All three failures were the same problem, found by reading the traces: the agent was right but did one tool per step and ran out of steps.
- After letting it ask for several tools per step: 12 of 12, about a third faster per case and about 44% fewer input tokens.
- The trap cases passed on the first run: no figure for returns, the newer document used for supplier confirmations, complaints kept with people, payroll declined as not covered.

**What I would do differently.** Write the stricter graders on day one. The first version would have passed answers with a guessed number in the summary.
