# Decisions

Dated choices about the agent, and why I made them. Newest section at the
bottom. Setup and commands are in `README.md`.

## The short version

| Choice | Why, in one line | Section |
|---|---|---|
| A run returns an evidence brief, not the reply | It keeps "did it find the right evidence?" apart from "did it write well?" | Problem framing |
| Week 1 builds the baseline, not the target design | My claim is that gathering by utility beats it, so it has to exist first | Problem framing |
| The mail is one Enron mailbox, `germany-c` | It fits in a submission, and its owner wrote 63% of it | Enron slice and answer key |
| A framework runs the agent loop, not my own code | The loop is common machinery, like HTTP handling in a web server | Raw agent loop |
| The framework is Pydantic AI | Low friction, close to my team's stack, one ecosystem | Framework choice |
| The brief is written in a second model call | The only way that gave a typed brief on the local model | Framework choice |
| Cited sources are checked by plain code | It costs no model call and cannot fail a run | Baseline agent |
| Eval checks are code only, and strict | 4 of 12 cases pass, and I know why each of the others fails | Eval cases and runner |
| Two prompt fixes, each read from two runs of the set | 8 of 12 pass in both runs after, 5 and 4 before. A rule set beforehand rejected one wording | Two prompt fixes, and a reflection on week 1 |
| The utility agent scores raw mail, with no claim store | It is the smallest step that tests the scoring idea. It passes 6 of 12, the baseline 8 | Utility agent on raw mail |
| The scoring numbers are frozen, and they have seen the test set | I would rather disclose that than tune further on 12 cases | Utility agent on raw mail |
| "Search would miss this" is measured, not claimed | Real text and semantic ranks, top 10 of both, rule fixed before the first run | Utility agent on raw mail |
| The baseline runs in one Temporal activity, the utility loop in the workflow | The baseline's loop stays untouched, and every utility step shows as its own activity | Utility agent on raw mail |

## 2026-12-04: Problem framing

The one-page statement is in `README.md`. The breakdown, with diagrams, is
in `docs/problem/`.

**The domain is email and work communication.** A public corpus exists, so
I need nobody's private data, and outcomes can be checked: was the old
pricing commitment found or not? The user, the example inputs and the eval
cases all come from this domain. Engineering mentorship and coaching are
written up as later domains.

**A run hands back an evidence brief, not the final action.** The agent
does not write the reply. If it did, a bad result could mean wrong evidence
or bad writing, and I could not tell which. Writing a reply from the brief
is used only as a test.

**Representation is half the problem.** I framed two linked problems:
turning stored records into claims with sources, labels and validity, and
gathering from those claims by utility. I did not assume the first one is
solved. Claims carry one of three labels: observed, stated or inferred.

**Week 1 ships the baseline.** It is a tool-using agent that searches the
mail and lets the model judge what to keep. My claim is that gathering by
utility beats this. That cannot be tested against a baseline that was never
built, and the eval cases written this week are the ones that will measure
the difference later.

**Four systems will be compared.** Two baselines (hybrid search with
reranking, and this week's agent with the model as judge), the target
design, and one ablation: utility scoring on raw chunks. The ablation tests
whether typed claims earn their cost.

**The target design starts small.** Two core problems are more than three
weeks of work. The first slice is four claim kinds (commitment, request
with deadline, decision, state fact), validity and supersession, and five
needs with hand-set weights. `docs/problem/08-scope-success-risks.md` has
the detail.

## 2026-12-04: Enron slice and answer key

The numbers behind every choice here are in `data/mailbox/SLICE.md`.

**The corpus is the Enron email dataset, cut to a slice.** The full dataset
is 443 MB compressed, about half a million messages. A submission refuses
files over 95 MB and is evaluated from the submitted files, so the mail the
agent searches has to travel with the repo.

**The slice is one mailbox, `germany-c`.** One person's mailbox matches the
user in the problem statement. I measured six candidates and picked this
one for three reasons:

- 5,532 unique messages, inside my 2,000 to 6,000 target with no date cut.
- 29 busy months, so an old commitment can really be old.
- Its owner wrote 63% of it. A person's own sent mail is where their
  commitments are.

The closest rival, `mann-k` (7,529 unique, 64% sent), would need a date cut
down to about 13 months. `kitchen-l` and `farmer-d` are in range but are
mostly inbox (22% and 15% sent). What `germany-c` costs me: its last three
months, where the triggers come from, are after the bankruptcy, so that
mail is about winding contracts down.

**The whole mailbox is kept, noise included.** There is no date window.
Personal folders, calendar, contacts, notes and tasks are left out, and
duplicates are removed. Mass mailings stay in as realistic noise.

**Threads come from the subject line.** No message in the mailbox has a
reply header, so there was nothing better to use. It is a heuristic, and a
thread can over-collect.

**No looking ahead.** Every run has an `as_of` time. For a trigger that is
a message, it is that message's send time. Tools return only mail sent
before it.

**"Plain keyword search" means BM25.** It ranks the subject, body and
quoted text of all earlier mail against the trigger's words. Indexing the
quoted text too is the generous choice for the baseline.

**Ids are short on purpose.** A message id is `m-` plus 10 hex characters
from a hash of the content. Ten characters are cheap for a small model to
copy, and the letter prefix stops an all-digit id from being read as a
number.

**The answer key is tied to the slice by checksum.** It stores the SHA-256
of `messages.jsonl`, and a test compares the two. If the slice is rebuilt
with other contents, `make check` fails until the cases are checked again.

**Five real cases, one per behaviour, each with a known weak point.** No
message was invented or edited.

| Case | Behaviour | Weak point |
|---|---|---|
| A1 | Hidden constraint | BM25 ranks the critical message 26th. It is a miss by rank, not by vocabulary |
| B1 | Nothing needed | None known |
| C1 | Superseded fact | The trigger quotes the current decision, so only the superseded one has to be found |
| D1 | Gap | The absence is shown by search, which is evidence and not proof |
| E1 | Data conflict | It shares its trigger with A1. The two differ only in their goal |

All five are marked `verified_by: "model"`. No person has checked them yet.

## 2026-12-04: Raw agent loop

Before choosing a framework I wrote the loop by hand, over Ollama's
`/v1/chat/completions`. The code is in `spikes/raw_loop/`.

**What I took from it: do not build your own harness.** Getting a model to
call a tool and read the result is the quick part. The work is everything
around it: keeping the turns and the state straight, seeing what happened
in a run, and keeping tool definitions in a form the model accepts. Each of
these grows with every feature I add, and none of it is specific to my
problem.

It is like writing your own HTTP server. Parsing a request and routing it
is the same in every app, so server frameworks took that over and an app
only writes its handlers. Running an agent step by step is the same kind of
shared core. I should not have to write it, and after this spike I do not
want to maintain it.

This is what it took with two tools and one model:

| Part | What it took by hand |
|---|---|
| State and turns | The message list is the whole state. Each assistant turn must be put back with its tool calls, followed by one `tool` message per call with the matching id. A slip here gives the model a broken history and no error |
| Tools | Each schema is written twice: once as JSON for the model, once as a table for the checks. Nothing keeps the two in step. The argument checks are about 50 lines for two tools: parse the JSON string, required fields, types, unexpected fields |
| Observability | A timer and the usage numbers, collected by hand around every call. Tokens are only known after a call, so before it the loop guesses from characters |
| Stopping | Three ways to stop, and the forced last call needs a different request (no tools, one more message) |
| Output | None that is typed. The brief is text and a pattern finds the ids |
| Never built | Retries, streaming, a time limit for the run (only a 300 s limit per HTTP call), a trace file |

All of that is measured on one API and two tools. That it gets worse with
more tools, or with a second provider's tool-call format, is what I expect.
I did not test it.

The spike also settled four things that every later step inherits.

**Thinking is off.** The model thinks by default on this endpoint. With
tools attached and the same question both ways, a call took 183 output
tokens and 1.9 s with thinking, and 3 output tokens and 0.5 s without.

**The context is raised through a derived model, `gemma4-e4b-8k`.** The
`/v1` API has no field for context size, so the size has to live in the
model (`spikes/raw_loop/Modelfile`, `num_ctx 8192`). I tested it with a
7,627-token prompt that has a code word on line one:

| Model | Prompt tokens reported | Code word returned |
|---|---|---|
| `gemma4:e4b` | 2,051 | No |
| `gemma4-e4b-8k` | 7,627 | Yes |

The base model did not cut at 4,096. It kept about half of that and said
nothing.

**Every run ends with a brief.** Max steps counts model calls. The last
allowed call is sent without tools, with a note to write the brief now.
The same forced call happens when the prompt passes 80% of the context.

**A bad tool call is an answer, not a crash.** An unknown tool, broken
JSON, or a missing, wrong-typed or unexpected field each go back to the
model as `{"error", "hint"}`. Tool results are cut to fixed sizes: 5 search
hits with 240-character snippets, and the latest 6 messages of a thread at
700 characters each.

**What the loop did on three cases.** One run each, 8 steps allowed,
`temperature: 0` and a fixed seed.

| Case | Model calls | Tool calls | Time | What happened |
|---|---|---|---|---|
| A1 hidden constraint | 3 | 2 | 3.4 s | **Missed.** The critical message was never retrieved. The brief says "GAPS: none" |
| B1 nothing needed | 1 | 0 | 1.1 s | No tool call, which is right. The brief lists the trigger itself as evidence |
| D1 gap | 3 | 2 | 3.2 s | Gap named, newsletter not cited. Two old mails cited as background |

Every cited id was real and had been returned by a tool, and no tool
returned mail dated on or after `as_of`.

The A1 miss is the finding. The model searched once, read one thread, and
stopped after 3 of 8 steps. The tools can reach the critical message: asked
directly "Who asked to be the bidder contact for the Iroquois assignment?",
the same loop finds `m-5c247f3bc2` in two tool calls. So the miss is in
deciding what to look for and when to stop, not in the search. That is the
part of the problem this project is about.

Not tested: no run came near the context budget (the largest prompt was
3,318 of 8,192 tokens), and the model never made a bad tool call by itself,
so that path ran only with an injected error.

## 2026-12-04: Framework choice

I chose Pydantic AI (2.78.0), over LangGraph and over keeping my own loop.

**Why not my own loop.** The section above is the reason. On top of what
was tedious already, the raw loop would need typed output, a fake model for
tests and all the Temporal wiring written by hand.

**Why Pydantic AI.**

- **Low friction.** I want these three weeks to go into the gathering
  problem, not into the stack. In one short spike, typed tools, a typed
  brief, a fake model and a request limit all ran on my local model.
- **Close to my team's stack.** It sits near the code my team writes at
  work, so what I learn here carries back.
- **One ecosystem.** The brief is a plain Pydantic model, the fake model
  ships with the framework, support for Temporal is inside the installed
  package, and tracing comes from the same family. I am not joining parts
  from different vendors.
- **A Rust core.** Pydantic's validation core, `pydantic-core`, is written
  in Rust, so every tool argument and every brief is checked in compiled
  code. Pydantic AI itself is Python. I did not measure what this buys
  here.

**What the spike showed.** `spikes/pydantic_ai/spike.py` is the raw loop
rebuilt on Pydantic AI, with the same mailbox, tools, prompt and settings.
On case A1 it made the same search, read the same thread and missed the
same message: 4 model calls and 6.2 s, against 3 calls and 3.4 s for the
raw loop. The framework changes how the agent is built, not what it finds.

**The options and their trade-offs.** Each cell says how I know it: T is
tested in this repo, S is read in the installed source and not run, D is
from documentation only.

| Need | Pydantic AI 2.78 | My own loop | LangGraph 1.2.25 (all D) |
|---|---|---|---|
| Loop and stopping rule | My own rule inside `iter()`. T | Full control. T | Nodes and edges, with my own stop edge |
| Limits on steps, time, cost | A request limit and a run timeout are built in, and both raise an error. A clean stop is my code. Limit T, timeout S | Steps and context share by hand. No time limit. T | The step limit raises an error. Tokens, cost and run time are by hand |
| Checked tool inputs | From the function signature. Errors go back to the model. T | About 50 lines by hand, with the schema written twice. T | The tool node sends argument errors back |
| Trace with tokens and latency | Tokens per call are given. I time the calls. T | All by hand. T | Stream events. Its pages disagree on token counts with Ollama |
| Local Ollama | Works, and thinking can be switched off. T | Works. T | `ChatOllama`, with `reasoning=False` |
| Plain code between model calls | Yes, between the nodes of `iter()`. T | Yes. T | Yes. Any node is a plain function |
| Typed output | Only as two calls on this model (see below). T | None | Exists. The retry on a bad answer is only in the prebuilt agent |
| Fake model for tests | Works with no network. Needs one profile flag. T | None | Exists. Needs a subclass to support tools |
| Long runs on Temporal | Official, in the installed package. S | None | A Temporal plugin in public preview. Its own checkpoints overlap with Temporal |

**The comparison is uneven, and I accept that.** I ran two of the three
options. LangGraph was never installed. Its column comes from one reading
of its documentation on 2026-12-04 (langgraph 1.2.25, langchain-core
1.9.0), and it would bring a new family of dependencies. It made the
shortlist because its explicit graph is the strongest contrast on loop
control. I looked at no other framework.

**What counts against Pydantic AI.**

- No saving in code size: the spike is 500 lines and still borrows the raw
  loop's mailbox, and the raw loop is 598 lines in two files. What I get is
  less to own as the agent grows, not less code today.
- Its default way to get typed output failed on this model.
- Its limits raise an error. Ending a run with a brief is still my code.
- It costs one more model call per run than the raw loop.
- I did not run the Temporal path, and not with a loop I step myself.
- The library moves fast. 2.78 differs from most published examples.

**The brief is written in two calls.** I ran three ways to get a typed
brief on case A1:

| Way | What happened |
|---|---|
| The brief is a tool call (the framework's default) | No brief came out. In a 2-step run the mail tools were hidden on the last step, and the model called them anyway. The 8-step run was stopped by the request limit after 10 model calls |
| A JSON schema on every call | Ollama holds every reply to the schema, so the model made no tool call at all. One model call, no evidence |
| Split: gather with tools and plain text, then one call with no tools and the schema | Works. Costs one more model call |

This looks like a limit of the small model and of Ollama, not of the
framework. LangGraph would probably meet it too. I did not test that.

**The stopping rule is mine.** This is where the HTTP analogy ends: the
framework runs the steps, and I still decide when to stop. Inside `iter()`
a node arrives before it runs. My code leaves the loop before the model
call that would be the last allowed one, and gives that call to the brief
writer. It is six lines. Utility scoring can later sit in the same place.
The framework's request limit stays on as a backstop.

**Thinking is off here too**, through the framework's own setting
(`thinking: False`). On the first call of A1 that is 24 output tokens
instead of 328. With thinking on, A1 was still missed, in 5 model calls and
20.1 s.

Not tested: Temporal with Pydantic AI, the run timeout firing, any case
other than A1, and the fourth output mode (the schema described in the
prompt). Each setting ran once.

## 2026-12-04: Baseline agent (the `gathering` context)

The agent inside the backend, one command to run it (`make agent`), and a
trace file per run.

**This is the baseline, and it says so.** The model decides what to search
for and what to keep. Nothing is scored. The README, the package docstring
and the agent module all state it.

**A run is two agents on one conversation.** The gatherer has the tools and
answers in text. The writer has no tools and must answer in the brief's
JSON schema. This is the split from the framework spike, the one design
that worked on the local model.

**Pydantic AI is imported in exactly one file,**
`gathering/infrastructure/agents.py`. The loop and its stopping rule live
there, because the rule needs `agent.iter()`. The use case keeps what is
pure: resolving `as_of`, the source check, the run facts and writing the
trace. The price is that the stopping rule can only be tested with Pydantic
AI's fake model, not with a plain fake of my own.

**The source check is plain code, not a retry by the model.** A brief may
only cite ids that a tool returned in that run. The spike sent a bad brief
back to the model. Here the harness removes such ids, removes any item left
with no id, and records both in the run facts and the trace. It cannot fail
a run, it costs no model call, and it is tested without a model. Two
effects showed up in the first runs:

- The trigger's own id no longer counts as evidence. On B1 the model wrote
  four items citing the trigger. All four were removed, and the brief has
  no evidence, which is what B1 expects.
- With one step allowed, the model wrote four items with no id at all.
  They were removed too.

So a brief can come out emptier than the model wrote it. The run facts say
how many items were removed.

**Labels are assigned by the model, for now.** The brief follows
`docs/problem/05`: situation, evidence (claim, why it matters, label,
status, message ids), conflicts, gaps, uncertain. In the target design a
label is stored with a claim. Here the model picks it while writing, which
is weaker, and the printed brief marks each label "assigned by the model".
Entries that only say "none" are removed, so "GAPS: none" is not read as a
gap.

**Every run is bounded: 8 steps and 120 seconds by default.** A step is a
model call, and the writer's call counts. Gathering stops before the last
allowed call, or once 75% of the time limit is used, and the writer gets
what is left. If a backstop fires or the model fails, the run still returns
a brief that says no brief was written, with stop reason `error` or
`time_limit`.

**Two tools, `search_mail` and `get_thread`.** They are the same two as in
both spikes, with the same result sizes, so the numbers compare across all
three. I did not add a third tool.

**One variable picks the model.** `LLM_MODEL` switches between local Ollama
and a cloud provider. Direct model calls go through my own port,
`ChatModel` in `shared/llm.py`. The agent does not go through that port,
because the framework owns its model calls, but it reads the same variable.
I rejected LiteLLM: it is heavy, and it had PyPI compromises in 2026.

**The default model is a fake, `LLM_MODEL=test`.** A fresh clone runs with
no model pulled and no key set. The risk is that a missing `.env` quietly
scores the fake model, so the agent and the eval runner both print which
model ran and warn loudly when it is the fake.

**No database, no API, no Temporal for the agent yet.** The mailbox is a
JSONL file read at start-up (0.26 s to load, 0.005 s per search). The
scaffold has an API and Temporal, but only its example ping uses them. One
debt from this: the BM25 code exists twice, in `backend/scripts/` and in
`gathering/domain/mail.py`. I compared the two on 25 searches and 15
threads, and all 40 results were identical. No test keeps them in step.

**Results on the five answer-key cases.** One run each.

| Case | Model calls | Tool calls | Time | What happened |
|---|---|---|---|---|
| A1 hidden constraint | 4 | 2 | 34.9 s | **Missed.** `m-5c247f3bc2` was never retrieved. 28.8 s of the time was the first call loading the model |
| B1 nothing needed | 2 | 0 | 4.7 s | No tool call and no evidence, as expected |
| C1 superseded | 4 | 2 | 7.6 s | The current decision is cited as active. The superseded message `m-4a22f7ea36` was never retrieved, and the brief marks a different message as superseded |
| D1 gap | 4 | 2 | 6.4 s | The gap is named. The noise message was retrieved and not cited |
| E1 data conflict | 4 | 2 | 7.3 s | **Missed.** Neither critical message was retrieved. The brief cites 35,465 next to the trigger's 35,679 and does not call it a conflict |

In every case the agent made one search, read one thread and stopped. The
step limit never stopped it. That matches the raw loop: the baseline's
weakness is stopping early, not running out of budget.

Not tested: the time limit never fired with the real model, the `error`
stop never came from a real failure such as Ollama being down, and the
model never sent bad tool arguments. Only `gemma4-e4b-8k` and the fake were
run.

## 2026-12-04: Eval cases and runner

The golden set is `evals/cases.jsonl`, the checks are in
`gathering/domain/grading.py`, and `make evals` runs them.

**The golden set is 12 real cases.** The five from the answer key, plus
seven I found with search agents and then checked by code: the ids exist,
the dates are before `as_of`, and every quote is word for word in its
message. All 12 are still `verified_by: model`.

| Behaviour | Cases |
|---|---|
| A, hidden constraint | A1, A2 |
| B, nothing needed | B1, B2, B3 |
| C, superseded fact | C1, C2 |
| D, gap | D1, D2, D3 |
| E, data conflict | E1, E2 |

I left three candidates out as doubtful: an acknowledgement that says "Will
do" (a commitment, not a closing remark), a forecast that differed from the
later payment (not a changed fact), and a date slip of one day that the
trigger's own subject line gives away.

**Checks are code, with no model as judge.** They see which messages were
cited and with which status. No check reads the wording of a claim, so
whether a claim is right is not checked. That needs a person or a judge
model, and I left it out of this step on purpose.

**A case accepts any message of a group.** In A1 a reply quotes the
critical request in full, and in E1 seven other messages repeat the
conflicting volume. Demanding one exact id would fail a brief that found
the same evidence. So `critical_groups` lists, for each piece of evidence,
the messages that show it, and citing one of them counts. As a result E1
now needs one cited message where the answer key named two.

**The checks are strict where the goal is specific.**

- Superseded: passes only when the old message is cited with status
  superseded and in no item with status active. A brief that never shows
  the old message fails, because both C cases ask whether the value was
  ever different.
- Nothing needed: no tool call at all is allowed.
- Two checks run on every case: the run stayed inside its limits, and no
  tool returned mail from after `as_of`.

**I added a `conflict` check after the first run, and it lowered the
score.** The first run said 6 of 12. In its E1 brief the cited mail was
right and the conflicts list was empty, so E1 passed without naming any
conflict. Now the E cases pass only when the brief names at least one
conflict. The second run said 4 of 12. I changed no check to make a case
pass. The result files are kept in the repo.

**Where the 4 of 12 comes from.** B1 and the three D cases pass. A1, A2, C1
and C2 never retrieve the message that matters, which is the expected
result for this baseline. B2 and B3 gather when nothing is needed. E1 and
E2 cite the earlier figure and name no conflict. The README has the full
table.

**One run per case is a noisy reading.** E2's brief named the conflict in
the first run and not in the second, with the same model, seed and
temperature. So a difference of one case between two runs shows nothing.

**The gap check is the weak one.** It passes when the brief names any gap.
Code cannot tell whether a cited message was offered as the answer or as
background, so a brief that always claims a gap would pass all three D
cases. The fake model's canned brief does exactly that. In D2 the brief
cites three unrelated mails and still passes, because the case lists only
3 of the 16 unrelated mails as noise. I do not read the three D passes as
strong evidence.

**The runner measures the same agent that `make agent` runs.** It builds
the agent through the same function, `agent_cli.build_service`. `make
evals` exits 0 when every case ran, also when cases fail, because a failing
case is a result. It exits 1 only when a run crashed.

## 2026-12-04: Two prompt fixes, and a reflection on week 1

The numbers come from the result files in `evals/results/`. Not tested:
the two fixes on any case outside these 12, more than two runs per state,
and the retrieval failures, which I left alone.

**Every number is read from two runs.** One case (E2) flips between runs
of the same agent, with the same seed and temperature 0. So each state of
the agent was run twice over the whole set. Before any change: 5 and 4 of
12. After both fixes: 8 and 8 of 12. The README has the table per case.

**The rule for reading a change was set before the first change.** A case
counts as fixed only if it failed in both runs before and passes in both
runs after. A change that makes a twice-passing case fail is undone. This
was written down first so that a result could not bend it.

**Fix 1: decide first whether anything is needed.** The gatherer searched
for background on a plain "Got it." Its prompt now says that a message
which only acknowledges, thanks, approves or confirms receipt needs no
search. B2 and B3 went from failing twice to passing twice. Its price: the
agent gathers less everywhere. Four other cases make one tool call fewer.
None changed its result, and this set could not show it if one should
have.

**Fix 2: a different value is a conflict.** In E1 the brief cited the
earlier volume and then listed the mismatch as a gap. The writer is now
told to compare the trigger's figures, dates and terms with the evidence.
E1 went from failing twice to passing twice.

**The rule rejected my first wording of fix 2.** It added "a different
value is a conflict, not a gap". E1 passed, and D1 then failed twice: the
writer moved D1's gap to the `uncertain` list. One sentence about one list
changed how the model filled another. I removed that sentence, and both
cases pass. Without the two-run rule I would have kept a change that
traded one case for another at the same total.

**I left the four retrieval failures alone.** A1, A2, C1 and C2 fail
because keyword search never surfaces the message that matters. They are
the baseline's expected result and the reason for the target design. A
prompt tuned until they pass would hide the thing I want to measure.

**What Pydantic AI made easy.**

- Tools are plain typed functions. The schema and the argument checks
  come from the signature, and `ModelRetry` hands an error back to the
  model.
- `agent.iter()` lets my code step the loop, so the stopping rule is mine.
- A typed brief with `NativeOutput`, and a fake model for tests without a
  network.
- Tokens per call are on every response, so the trace was cheap to build.
- A field description is part of the prompt. Half of fix 2 is one
  description in `briefs.py`.

**What it got in the way of.**

- Tools and a typed result did not work on one agent with this local
  model. With the schema on the gatherer, Ollama forced every reply into
  it and no tool was called. With the brief as a tool call, no brief was
  written. So a run is two agents on one conversation.
- The built-in limits raise errors. A run that hits a limit must still
  end with a brief, so the real stopping rule is my own code and the
  built-in limits are only backstops.
- The layer rule allows `pydantic_ai` only in `infrastructure`. So the
  loop and its stopping rule live there, although deciding when to stop
  is part of the problem and not plumbing.
- Not tried: this loop under Temporal. That is still an open risk.

**What the week showed about the problem.**

- **Finding is the limit, not reading.** Prompt changes fixed deciding
  whether to search (B2, B3) and reading what was found (E1). All four
  cases still failing are cases where the right message is never
  retrieved. In A1 the same tools find it in two calls when asked about
  the bidder contact directly. The miss is in knowing what to look for.
- **The baseline stops by feel, and early.** A run that gathers makes 2
  to 4 tool calls, with 8 steps allowed. No budget was ever the limit. Nothing in it weighs
  whether one more search is worth it.
- **Code checks reach only so far.** Adding the conflict check lowered
  the first score. After fix 2, C2 "names a conflict" that is four
  different wires on four dates, and no check sees that. Whether a claim
  is right needs a judge that reads it.
- **All of it rests on 12 cases no person has checked,** and the two
  fixes were tuned on those same cases. 8 of 12 is a statement about this
  set, not about new mail.

## 2026-12-05: Utility agent on raw mail, and the comparison page

I built the second agent, ran both on Temporal, and made one page that
shows the two runs side by side while they happen.

**What the utility agent is, and is not.** It is the "utility scoring on
raw chunks" system from `docs/problem/08`. It is not the target design:
there are no typed claims, so a candidate is a raw message. Memory lives
for one run only. A store comes later, and I want to try Postgres and one
less usual design before I pick.

A run is two model calls with arithmetic in between:

1. One call reads the trigger. For each of the five needs it gives a
   level (none, low, medium, high) and up to two search queries.
2. Plain code looks up candidates, scores each one, takes the best if it
   is worth its reading cost, updates what is covered, and looks again.
3. One call writes the brief from the items taken.

The score is the formula of `docs/problem/04`. Without claims, the term p
(how likely a message gives trustworthy evidence for a need) is a
stand-in built from cheap facts about the raw message:

```text
p     = 0.5 x match x fit x trust
score = sum over needs of q x L x (1 - c) x p   -   risk   -   0.7 x cost
```

`match` is how much of a need's query the message shares, or a link (a
shared figure of five digits or more, or the same thread). `fit` is
whether cue words for that kind of need occur. `trust` is 0.2 for mass
mail. Every number is in `ScoringConfig` in `gathering/domain/scoring.py`.

**The numbers have seen the test set, and I froze them anyway.** While
designing, I measured where the critical messages of the 12 golden cases
rank, and ran two dry runs without a model on those cases. Several
constants were revised after that. So this is not a clean test. I chose
to freeze the numbers and say so, over tuning further on 12 cases. The
config's digest (`e3d84eb4e3a8`) is in every trace and results file, and
I changed nothing after the first real run.

One more thing a reader should know: the frozen set was never run as one
configuration before the first real eval. The dry runs used a cap of 0.9
on p and a different cost formula. The 0.5 in p, the token-based cost,
the per-need queries, the "is anything still worth a lookup" gate, the
repeat check, the lookup cap and the budgets were proposed and first ran
in the real eval.

**Result: the utility agent is worse on this set.** Two runs per agent,
same model (`gemma4-e4b-8k`), identical outcome in both runs.

| Agent | Passed | Fails | Tokens per case | Seconds per case |
|---|---|---|---|---|
| Baseline | 8 of 12 | A1, A2, C1, C2 | 1,683 to 13,441 | 2.1 to 11.1 |
| Utility | 6 of 12 | A1, A2, B2, C1, C2, E1 | 1,297 to 3,638 | 2.1 to 7.6 |

The utility agent fails the same four cases as the baseline, and two
more. In B2 nothing was needed, but the reading call rated state and
background "low", so the loop made 5 lookups and the brief had one
evidence item. In E1 it took two messages and neither was a critical
one. Where both agents gather, it reads 13% to 39% of the tokens the
baseline reads.

**Where it goes wrong in A1: the reading call.** The two critical
messages rank 25 and 26 by the trigger's text, and three of the lookups
brought them into the pool of 179 candidates. But the model rated
commitments and requests "none", state "medium" and background "low".
The critical message is a request ("will you use my name?"). It scored
below -0.21 and was not among the 20 best candidates. The arithmetic did
what it was told. What it was told was wrong. I have not traced the
other failing cases this far.

**"Search would miss this" is a measurement.** For every message a case
names, or an agent took or cited, the page shows two ranks over the mail
before the trigger: BM25 (the baseline tool's own ranking) and cosine on
embeddings (`embeddinggemma` in Ollama, 5,532 mails embedded in 148 s,
with the query and document prefixes the model was trained with). A rank
is the better of two: against the trigger's text, and against the goal. A
message is "missed by search" only when it is outside the top 10 of both.
I fixed the 10 before the first run. No agent uses the embeddings.

What the measurement says on the 12 cases:

- 9 critical or superseded messages are outside the top 10 of both
  searches: the A1 pair, C2's superseded message, and six of E1's group.
- **The utility agent took none of them.** The baseline retrieved and
  cited two (E1, text ranks 381 and 382). It found them with a search
  query in its own words, "Boston Gas R-420-01".
- The utility agent did take messages that both searches miss, in A2, B2
  and C1 (in A2 one at text rank 741, semantic 63). The answer key does
  not mark them, so I cannot say they matter. In B2 they do not.

So the thing I most wanted to show, utility logic finding what search
misses, is not shown by this version. The page makes that visible instead
of hiding it.

**The goal leaks in A2.** The goal's wording ranks the critical message
6th, the trigger's own text 219th. Both agents are given the goal, so I
kept it as a lookup route. Taking the better of the two ranks stops a
find through the goal from counting as "search would miss".

**On Temporal.** One workflow runs the baseline, then the utility agent,
one after the other so their timings are comparable.

- The baseline is one activity. Its loop belongs to Pydantic AI and I
  left it as it is. It signals each step to the workflow while it runs.
  The cost: Temporal does not make its steps durable one by one. If the
  worker dies mid-run, that run is lost (one attempt, no retry).
- The utility loop is workflow code. It is plain arithmetic over four
  ports, and each port is an activity. The same function runs in process
  for `make agent` and `make evals`. The Temporal UI shows each model
  call and each lookup as its own step.
- The page follows a run by asking the workflow, every 400 ms, for the
  events after the last one it has. A signal, a query and polling. No
  stream.

This closes week 1's open risk only in part: the baseline's `iter()`
loop runs under Temporal, but inside one activity, not as durable steps.

**Not tested.** The time limit inside the workflow. A worker restart in
the middle of a utility run. `make up` ran on one machine only (Docker
Desktop on WSL2), where containers reached Ollama without any change.

## 2026-12-05: The model decides, the numbers advise (a spike)

The utility agent above lets code decide: two model calls, arithmetic in
between. That is not what I meant. The arithmetic was supposed to help
quantify, not to decide. So I tried it the other way round. All of it is
in `spikes/`. Nothing in `backend/` changed, and the scoring numbers are
the frozen ones.

**The guided agent.** The model runs the loop: it searches, opens
threads, keeps what it judges useful, and stops when it wants. The
arithmetic puts numbers on things. Every search result carries an
estimate of what reading it is worth. After each `keep` the model gets
the running totals and one line of advice. It costs as many model calls
as the baseline, so "fewer model calls" is not a claim of this agent.

**A second question: can arithmetic find mail that search misses?**
"Level 1" ranks the whole mailbox from the trigger alone, with the same
formula and no model call, in about 10 ms. To test it I needed cases
where keyword and vector search both rank the mail that matters outside
the top 50. A model mined them and found 5, not the 10 to 15 planned
(`evals/search_hard.jsonl`). I have not reviewed them yet. The low count
is a finding of its own: when an earlier mail clearly matters, plain
search usually finds it.

**Result.** Two runs per row, same local model, same passes in both runs.

| Agent | Golden cases, of 12 | Search-hard cases, of 5 | Tokens, 12 golden cases |
|---|---|---|---|
| Baseline (model decides, no numbers) | 8 | 0 | about 92,000 |
| Utility (arithmetic decides) | 6 | 1 | about 25,500 |
| Guided (model decides, numbers advise) | 8 | 0 | about 177,000 |
| Guided, with level 1's mail added to its search results | 8 | 2 | about 159,000 |

What the numbers say:

- **On the golden cases the guided agent equals the baseline, at about
  twice the tokens.** The same four cases fail (A1, A2, C1, C2). In three
  of them the mail that matters never reached the model, so there was
  nothing for a judgment to correct.
- **The join is the one gain: 2 of 5 where the baseline has 0.** In both
  cases (H3, H4) level 1 ranks the mail first because trigger and mail
  share one rare figure, and both cases were found through a shared
  figure. So this flatters level 1. Without the figure link it reaches 1
  of 5 in its top 50.
- **Where the advice is shown matters more than the advice.** Listed in
  the model's first message, the same five mails made it stop searching:
  1 search over 34 case runs, against 35 without the list. The golden
  cases fell to 4 of 12.
  Added to the results of a search the model had asked for, they were
  opened and cited.
- **One model call on the trigger made level 1 worse.** In two of five
  cases the model rated every need "none", and then every mail is worth
  nothing. This is the A1 failure again.

**What it costs to believe this.** Five cases, picked by a model, not
yet reviewed. The 12 golden cases are not a clean test either: the loop
was designed from A1's failure. The join was wired three times after
seeing results. No case, check or scoring number changed between them,
and all three are in `docs/plans/utility-search-probe.md`.

**Not done.** The model reading every mail once at storage time: timed
at 1.2 s per mail, about 1 hour 50 minutes for the mailbox, and not run.
On 20 mails its ratings did not separate useful mail from ordinary mail
(13 of 15 random mails rated medium or high for some need). Learning from
feedback: not built, 5 cases are too few. Whether any of this goes into
the app: not decided.

## 2026-12-17: Direction reset

Five decisions, each written up in `docs/adr/`. The steps that follow
from them are in [`docs/plans/roadmap.md`](docs/plans/roadmap.md).

- Utility is a controller on top of one RAG pipeline, not a second way
  to search. I compare the same pipeline with and without it.
  ([ADR-1217-1914](docs/adr/ADR-1217-1914-utility-is-a-controller-on-one-rag-pipeline.md))
- A producer side stores long-term records and compiled memory. Only
  the controller anticipates from memory.
  ([ADR-1217-1915](docs/adr/ADR-1217-1915-producer-stores-records-and-compiled-memory.md))
- A run is judged on the context it retrieved, not on a reply.
  ([ADR-1217-1916](docs/adr/ADR-1217-1916-judge-retrieved-context-not-a-reply.md))
- From the decision-theory proposal I take the evaluation design only.
  ([ADR-1217-1917](docs/adr/ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md))
- I work to the exercise's outcomes, not to its weekly timeline.
  ([ADR-1217-1918](docs/adr/ADR-1217-1918-outcomes-not-the-weekly-timeline.md))

## 2026-12-17: Arm A, the plain pipeline

Arm A is the reference every later arm is measured against: one search
from the trigger, pack what was found into 2,000 evidence tokens, write.
It runs on PostgreSQL with pgvector. A weak reference would make every
later arm look good, so I checked three parts of it against the whole
mailbox and changed each one. None of the three was chosen by which of
the 17 seen cases pass. The pass count over the four live runs was 4, 5,
4 and 4.

**Words are ranked by BM25, computed in SQL.** PostgreSQL's own
`ts_rank` does not know how rare a word is. On a long trigger the common
words decide: A1's needed mail came 558th, against 26th under the BM25
this project has used since the first week. So PostgreSQL still cuts,
stems and matches the words, and a query computes BM25 over the result
with the same two constants as before (1.5 and 0.75). Rarity and average
length are counted over the mail the run may see, never over later mail.
It costs 0.29 s a query on 5,530 mails, which an index-backed rank would
not.

**A mail is shown with the text it quotes.** I first showed only a
mail's own text and left quoted text to the mail it came from. That
loses content: of 2,748 mails that quote something, only 1,296 quote a
mail that is stored on its own. So a mail shows its own text, then what
it quotes, up to 400 tokens. A mail is skipped as a repeat only when its
text was really shown inside another mail. My first rule skipped it
whenever a taken reply quoted it, shown or not, and that hid C1's needed
mail at rank 2. The cost: 5 to 9 mails fit, not 8 to 17.

**A token is estimated as three characters, not four.** Mail is dense in
figures and addresses. On 17 writer inputs Gemma counted 1.07 to 1.42
times the four-character estimate, so a ceiling of 2,000 let through
about 2,600. At three the model counts 0.80 to 1.04 times the estimate.

**Where that leaves arm A.** 4 of 17 seen cases pass. Of the 11 cases
with a needed mail, it was in the merged top 20 in 5, shown in 2, and
its key sentence reached the writer in 3. The three B cases fail by
design: they expect no search and arm A always searches.

**Two ways to run the database, one result.** The work ran on pgserver,
a PostgreSQL 16 with pgvector 0.6.2 that needs no Docker. When Docker
came back I started the pinned Compose image, imported the mailbox and
replayed 18 saved runs on it: the same ranked ids, the same mail shown
and the same writer input as on pgserver.

**Not tested.** Whether 50 mails a path and 20 merged are the right
sizes: I set them once and did not vary them.

## 2026-12-18 — Review the proof of concept for evidence quality

The owner wants the best evidence for each goal. Spend development time
on finding, selecting and delivering decisive facts. Compare the full set
of development trials under equal limits. Preserve negative results and
the single held-out evaluation.

The first CP1 review included operational issues that left the measured
quality unchanged. Keep that review on record. For every subsequent review,
including rechecks, apply [the quality criteria](tasks.md#what-blocks-a-checkpoint).
For instance, crediting an unsent prompt inflates recall. A display-only
timing error leaves retrieval and grading unchanged. Only the first blocks
the experiment. Deployment, resilience and demo work are optional.

## 2026-12-18: Mail counts as shown only when a writer call was made with it

Arm A recorded the writer's input as soon as the prompt was composed. A
ceiling can still stop the writer after that point, and the eval runner
then credited the run with mail no writer had read. The first CP1 review
found this.

A run's record now keeps two things apart. `proposed_input` is the
prompt as composed from the packed mail. `writer_input` is what a writer
call was made with, and it is empty when no call was made. Shown ids,
shown sentences, delivered evidence tokens and the ids a brief may cite
all come from `writer_input`. What the packer chose stays on record under
`packed`, so a later look at budgets can still see what a stopped run
would have sent.

A search that was tried and failed is recorded as a search with no hits
and is charged. A search that was not allowed is not recorded. Each
second of a run is in one charge only: the search charge holds database
time, and embedding the query has its own.

The rows of `make evals` are built in `gathering/application/evaluation.py`.
One case can no longer end the set: a run that crashes, or a record that
cannot be read, gives a row that says so. `make agent CASE=` reads the
same 17 cases through the same loader as `make evals`.

The packer prices a mail's whole block, header lines included, before it
takes the mail. A mail with no text of its own is shown as its header
when that fits.

None of this changed a development result: all saved traces replay to
the same writer input.

## 2026-12-18: Compiled memory is a snapshot that is written once

An arm of the experiment has to read the same memory on every run, and a
run at an earlier cutoff has to see what was known then. So a compiled
memory is stored whole, as a snapshot: its mails with their source
hashes, its claims and its aliases, under an id made from a digest of
all of that. It is written in one transaction, and triggers on its six
tables refuse any update or delete. Nothing is ever corrected in place.

A correction is a later claim that names the claim it replaces or
withdraws. What holds is worked out at read time, from the claims
observed before the cutoff. The earlier version stays stored, and a
replay at an earlier cutoff still finds it holding.

Times are text in one form, `YYYY-MM-DDTHH:MM:SSZ`, and any other form is
refused. The slice rule compares them as text and the database compares
them as timestamps. The two agree for that form only: an offset form
passed the database and would have been misread by the text comparison.

A slice leaves out a claim of the same kind, in the same words, with the
same validity as one it already holds. In the 500-mail development
snapshot 22 claims repeat another that way. The rule is for the slice
only. I had also let it run where earlier claims are offered to the
linker, and an older twin could then stay current after a correction.
Offering uses the matching rule without it now.

The development snapshot holds at most 500 mails, taken in this order
until it is full: the mail the development cases name, the rest of their
threads, the A1 and E1 history by its words (contract 125008, Boston
Gas, KeySpan), what the pilot and the benchmark already compiled, then
a spread over lengths and thread sizes with a fixed seed. The order is
the priority: the cases and their history must be in, the rest fills up.

Ids are ordered with `COLLATE "C"`. The pgserver database sorts text as
bytes and the Compose image sorts as `en_US.utf8`, and a digest over
ordered ids must not depend on which one answered.

An extraction answer that was cut off at its 1,500 tokens is asked for
once more with room for 3,000, as far as the question leaves room in the
model's context. 4 of 380 mails needed it: eight facts with long quotes
can run past 1,500. The question and the checks are unchanged, so mail
answered within the first length is read as before, and I kept the
compiler version at `gemma-claims-4`.

## 2026-12-18: An arm passes a case only with a brief its writer wrote

A run that a ceiling or an error stops still has a brief. Code writes
it: no evidence, and one gap that holds the reason. I graded that brief
like any other. It passed every case that expects a gap, and with no
search every case that needs no lookup. With no search allowed, 6 of
the 17 development cases passed that way, and 3 with a context too
small for the writer (Codex's count, which the check reproduces). An
arm that spends its budget badly would have scored above one that
finished.

So a run of an arm gets one more check: the writer was called and the
run finished. Without that the case fails, whatever the stand-in brief
satisfies. The row keeps what the brief's own checks said, next to the
grade.

The check is about the writer and not about lookups. A later arm may
decide to search nothing and still have its writer write the brief.
That run is graded as before, and can pass a case that needs no lookup.

The rule is in the eval runner and not in `grading.grade`. The two older
agents have no writer step, and their grade stays what it was, so their
saved results still compare.

## 2026-12-18: Related cases share a split, and new cases are sealed

The held-out cases are run once. That run means something only if
nothing I learned on the development cases says anything about a
held-out case. So cases are split in whole groups. Two cases are in one
group when one is a variant of the other, when they share a trigger or
a decisive mail, or when a decisive mail of one is in the thread of a
decisive mail of the other. A group with a case I have already seen is
development. Every other group is held out.

I count the thread because a fix I make to get one thread right in
development would otherwise be measured a second time, on a held-out
case about that same thread. Mail a case names only as noise relates
nothing: the case says to leave it out.

Among the 17 development cases the rule finds 16 groups. A1 and E1 are
one: the same trigger with two goals.

New cases live in `evals/held_out/`, and I do not read that folder. The
commands that check, sheet and split them print counts and fingerprints
only, and a failure prints its kind and writes its message into the
folder. I built it that way because I am the one tuning the arms: a
case I have read is a development case.

## 2026-12-18: A source is the place the claim is about, and a sign is part of a claim

A claim cites its mail by a quote, and code finds where the quote
stands. I took the first place it stood. That was wrong in two ways,
and both passed the check that the quote is in the mail word for word.

A status mail lists two contracts with the same sentence under each. The
claim about contract 1250-08 was cited under the heading of 1250-05. And
a quote of "RTS1" was found inside "RTS12" in the row of another
contract.

So a quote now counts only where it stands whole: not inside a longer
word, a longer number or an amount with a sign. When it stands whole in
several places, I read what is above each place, back to the place
before it and at most 400 characters. The place wins whose reading
holds the most of the numbers and ids the claim states, then the most
of the names the claim was stored with. If no place wins, the claim is
dropped with the reason `ambiguous_quote`. I do not ask the model again
for it: the sentence is the mail's, and asking again cannot tell me
which place it meant.

I let only numbers, ids and names decide. My first version counted any
word of the claim, and "was" above one place decided between two
contracts.

Signs are the same kind of mistake. A claim's id came from its sentence
with every sign removed, and the slice left out a claim in the same
words as one it held, compared the same way. "$100" and "-$100" from
one mail became one claim, and from two mails only the newer one
reached the slice. Which amount vanished depended on the order the
mails arrived. That hides a conflict, and a conflict is what the later
arms are there to find. Ids and the repeat rule now compare sentences
with their signs and separators kept. Only case and white space are
ignored.

Both changes alter what is stored, so the compiler is `gemma-claims-5`.
Ids of versions up to `gemma-claims-4` are still made the old way. The
reviewed snapshot `ms-9fae0eedbf19abe6` and the four earlier pilot
attempts stay as they were and still check against their own ids. The
same 500 mails are compiled again under the label `dev-500-v5`.

## 2026-12-18: A pilot fact is recovered only by a claim judged supported

The pilot asks two things of the compiler: did it find the facts that
matter, and does each claim say what its mail says. I scored them
apart. A claim that named the right contract and the right place but
said the opposite of the mail still counted as finding the fact. With
two decisions reversed and judged unsupported, the pilot kept 17 of 19
and passed. Only 15 facts had a claim that was true.

Once the claims of an attempt are judged, a fact counts as recovered
only through a claim judged supported. A claim nobody judged counts as
unsupported. Another supported claim for the same fact still recovers
it. Before any claim is judged the count is provisional and the pilot
cannot pass, as before.

## 2026-12-18: A run gets six grades next to its pass or fail

Arm A fails 13 of the 17 development cases, and the one number does not
say what to fix. A case fails the same way when search never found the
mail, when the mail was found and the packer had no room for it, and
when the writer was shown it and cited something else. The first is a
search problem, the second a packing problem, the third a writing
problem.

So each run of an arm is graded on six things, by code, from its trace:
what reached the writer, whether the brief cites only what it was
shown, conflicts and replaced mail, gaps, the stop, and the order of
the steps. For each thing a case needs, the grade says which part of
the run lost it. On the result of record: of 13 needed things, search
lost 7, packing 2, the writer 1, the brief used 2, and for 1 code
cannot tell.

The six grades do not decide pass or fail. The answer key of a case
still does, with the rule that the writer wrote the brief. I kept them
apart so that the saved results still compare, and because two of the
grades judge the run against something it could not know.

Those two are the stop and the needless search. A run that goes to its
writer while needed mail is unfound and lookups are left fails the
stop. Arm A always does that: it searches once. I count it as a fault
on purpose. It is the fault the controller arms are built to avoid, and
a grade that excused plain RAG for it could not show the difference.

A needed sentence that reached the writer inside a reply that quotes it
counts as delivered. Whether the brief then used it, code cannot tell
from ids, and the report says so and does not guess.

A finding that is nobody's fault is a note and fails nothing: noise
mail that was shown and not cited, a search made after everything was
found, needed mail missing with no gap named.

## 2026-12-18: Mail is shown as data, and a search is trusted only for its ranking

The writer reads each mail as plain text under three lines the pipeline
writes: `MESSAGE <id>, sent <time>`, `From:`, `Subject:`. A mail body is
plain text too, so it can carry lines that look the same. I tried it on
the real writer with two invented mails. One states an agreed volume.
The other holds a copy of the first one's header lines and another
volume under them. Shown as it was, Gemma cited the forged volume to
the first mail. The source check cannot catch that: the first mail was
really shown.

So a line of mail text that looks like one of the pipeline's own lines
is now shown with `[in the mail's own text]` in front of it. With the
mark, Gemma cited the forged volume to the mail that holds it, which is
true, and the real volume to the first mail. That is one observation,
three times the same answer, on invented mail. The trigger's text gets
the same mark. The spans in the record keep the stored text character
for character: only what the writer reads carries the mark.

A line is compared as a reader takes it. My first version looked for a
heading after a line feed and behind spaces or tabs only, and a review
of the commit showed how to get past that: a carriage return, a form
feed or a Unicode line separator in front of the heading, a no-break or
zero-width space, wide letters. Now a line ends at every character that
ends one, wide forms count as plain letters, every kind of dash counts
as a hyphen, characters that take no place are ignored, and so is case.
A message header with an id, the lookup's heading and the quote mark
are caught anywhere in a line, because mail has no reason to hold them.
A test composes the writer's input and fails when the pipeline writes a
line the mark does not know.

A second review found that I ignored unseen characters when comparing
and still showed them to the writer. Some of them can spell text nobody
sees: the Unicode tag characters and the variation selectors. Those and
the other format characters are now left out of what a writer is shown.
The record keeps them. Control characters spell nothing, and 19 mails
of the slice hold one, so they are shown as stored and only skipped
when a line is compared.

A third review found blanks that are no space and that my list did not
hold. By then the pattern was plain: I was listing disguises, and each
review found one more. So the comparison no longer lists them. The
headings are made of plain letters, digits and punctuation. When a line
is compared, only those count as themselves. Every other character is
read both ways, once as nothing and once as a space, because nobody can
say how a model takes it, and a heading found in either reading counts.

The limits. A letter of another alphabet that looks like a Latin one is
read as nothing or as a space, never as the letter it looks like, so a
heading spelled with one is not caught. And a mark is weaker than a
fence around each mail made of random characters, new for every run. I
did not take the fence: it changes every writer input on every run, so
no saved run would replay to its fingerprint, and the baseline would
have to be run again under another prompt.

What does not depend on the list is the check afterwards. A forged
figure cited to the mail it imitates is a claim the cited mail does not
state. Whether a claim is stated by its mail is what the judge of the
next entry reads, against the mail as stored.

No mail of the 5,532 has such a line. All 34 saved runs of arm A replay
to the same writer input, so the result of record stands.

The second half is about the search. A run asked the search for mail
and packed what came back. Mail from the cutoff or later was caught by
a check after the run, when the writer had already read it. Now the run
holds what comes back to its own merged list and to the eligibility
before packing: nothing unranked, nothing twice, nothing from the
cutoff on, nothing excluded or outside the snapshot, and in rank order
whatever order it came in. What was refused, and ranked mail that never
came back, is named in the search record and fails the sources grade.

Two things I left alone on purpose.

An empty search shows the writer "nothing", and the gap in the brief
stays the writer's to write. Code could add the gap itself. I did not,
because a gap written by code passes a case that expects a gap without
the writer having noticed anything. That was the defect of the stopped
runs. The record already says that nothing was found and nothing shown.

The packer can now be told what earlier lookups of a run packed. It
then shows no mail twice and only fills what is left of the allowance,
so a later lookup cannot push out mail packed before. The cost is that
a better mail found later may find no room. Arm A searches once and
does not use this. The arms with more than one lookup will.

## 2026-12-18: A blind judge reads whether a claim is stated, and code compares the numbers

Code can check that a brief cites only mail its writer was shown. It
cannot check that the mail says what the claim says. ADR-1217-1916
leaves that to a judge. I use the local Gemma model, one claim at a
time, with three answers by a written rubric (`claim-support-1`):
supported, partly, unsupported.

The judge is blind by how it is built, not by being told to look away.
What it is given is made from the claim and the stored text of the mail
the claim cites, and from nothing else. There is no place in it for the
arm, the run, the case or the model, so none of them can leak. The same
claim with the same mail from two arms is one item, judged once. Which
claim stood where is kept in a file of its own and joined to the
verdicts afterwards.

It reads the mail as stored, not as the writer was shown it. Every arm
is then judged against the same text in the same form. And a figure
forged into another mail, the case of the entry above, is simply not in
the mail the claim cites.

Each mail in the judge's input stands between two lines that hold a key
made from the item's own text. A mail cannot hold that key: text that
held it would have another key. Here I could use a fence, because the
judge has no saved runs that must replay.

On the two saved runs of arm A the judge called 134 of 136 claims
supported and none unsupported. That number alone says little. A judge
that agrees with everything gives the same. So I made claims wrong on
purpose, from 40 it had called supported. Set against the mail of
another thread, it noticed 40 of 40. With one number of the claim
raised by one, it noticed 11 of 19. It reads well and compares digits
badly.

Digits are work for code. By the rubric, a claim with a number its
cited mail does not hold is "partly" at best, so the verdict of record
is the judge's with that one rule applied. With it, 18 of the 19
changed numbers are not supported. The one left is a time, 9:01 for
9:00: a number of one digit is not compared, and a year written in full
passes when the mail holds its last two digits anywhere. On the real
claims the rule changed nothing: every number of a claim stands in its
mail.

Two things keep the verdicts provisional. The judge is the same model
that wrote the briefs. And its agreement with the owner is not measured:
the sheet of 18 claims is open. The sheet holds the one claim that was
not called supported and 17 that were, shows no verdict, and does not
say which run a claim comes from.


## 2026-12-18: A number is whole with its decimals and its sign

The rule that a quote counts only where it stands whole had three holes,
and the review found a wrong amount through each.

"Fees are $5." was accepted as a quote of "Fees are $5.50.": the rule
looked at the last letter of the quote, and a full stop is no letter. A
status mail writes an imbalance as "(2110)", the way a ledger writes a
negative amount, and a claim could quote the digits alone and state the
amount as positive. And I had let a number at the start of a line be a
list number, as in "5-How is it priced?", so "08 (35,679 Dth/d):" was
accepted from inside the contract number "1250-08" where it starts its
line.

A number now includes its decimals, the point it begins with, its
currency sign, its "-" or "+", and the parentheses around a figure that
stands alone in them. A quote that begins or ends inside any of these
has no place. The list number rule holds only before a word.

I count every figure alone in parentheses as whole, also "(713)" in a
phone number. I cannot tell a ledger amount from another figure in
parentheses by its form, and refusing a quote costs one claim. Accepting
it can turn an amount around.

The fourth hole was in choosing between two places. One line stood
under "-$100" and under "$100". I compared figures without their signs,
so both places held "100", and the name above the first row decided for
both claims. Now a figure that the mail holds under both signs counts at
a place only under the sign the claim gives it. A figure the mail holds
one way only is the same figure however the claim writes it. Without
that, a contract number in parentheses would be read as a negative
number and never match.

Two more holes of the same kind showed when I tried the fix on other
ways to write the same table. A claim about "$100" found its amount at
neither of two rows headed "-$100.00" and "$100.00", because I compared
figures as strings of digits, and the name decided again. And in a row
such as "Payment blocked  -$100" the amount stands after the quote. I
read each place only up to the end of its quote, so the row below held
the amount of the row above. Now a plain number is compared by its
value, and the rest of a line belongs to the place that stands on it.
When two places stand on one line, nothing says whose the words between
them are, and each is read up to its own end as before.

What I still assume: a heading stands above its rows. Where a mail puts
it below, the place chosen is the wrong one, and code cannot see that.

One thing I measured and did not build: a rule that the sentence must
give a quoted figure the sign its quote has. In the 1,260 claims of the
`gemma-claims-5` snapshot two sentences differ from their quote in a
sign. Both are right. They say the sign in words: "a negative balance of
96,000" for "(96,000)", "a deduction of $388,116.00" for
"($388,116.00)". In the pilot one sentence differs and is wrong:
"a volume of 15930" for "(15930)". The `gemma-claims-7` snapshot holds
four: three say the sign in words, and the fourth is that pilot row
again. Code cannot tell these apart, so the
rule would drop true claims about negative amounts, which are the ones a
conflict turns on. The snapshot check prints such claims as a note for a
reader. Whether a sentence says what its mail says stays with the
support reading and the judge.

These rules change what the compiler keeps, so it is `gemma-claims-7`.
`gemma-claims-6` was the first four rules without the last two. It ran
one pilot attempt, which is kept, and no snapshot. On the 500
development mails the rules refuse nothing that was stored: no claim of
`gemma-claims-5` breaks them.

## 2026-12-18: A claim that no longer holds was not missed by the keys

The snapshot check says, for each sentence a case needs, why it is not
in the slice. It had two reasons for a claim that exists: cut by the
allowance, or not matched by the trigger's keys. It called three claims
not matched that were never compared with the keys at all. One had been
replaced by a later decision, which is memory doing its job. Two had an
end date before the cutoff.

That matters for what I improve next. "Not matched" says work on the
keys. The two end dates say something else: the model gave a fact about
past letters an end date of 2001-12-31, and a volume changed "for March
2002" an end of 2002-03-31, and memory then dropped both as run out
when a case needed them. That is a loss from validity, not from
matching.

So the report now tells five things apart: the claim holds and no key
finds it, it was replaced, withdrawn or had run out before the cutoff,
or no claim stands at the sentence. A case can need a sentence that its
mail only quotes, the question a "Yes." answers. The compiler never
cites quoted text, so there the report reads the claims of the mail's
own answer. The two literal counts, a claim from the mail and a claim
at the sentence, are kept as they were, apart from the reasons.

Nothing about which claims are eligible changed. All 17 slices of the
`gemma-claims-5` snapshot have the digest they had.

## 2026-12-18: Memory gets 500 of the 2,000 evidence tokens in arm B

Arm B shows the writer two things: notes from memory, and mail from one
search. Both are charged to the same ceiling of 2,000 evidence tokens,
so a token given to memory is one the mail does not get. I had to pick
the split.

I measured it instead of guessing. `make memory-share` runs arm B on the
17 development cases over the 500 mails of `dev-500-v7`, with no model:
the search, the slice, the packer and the ceilings run as in a real run,
and a stand-in writer answers with an empty brief. I fixed the rule
before I looked at the numbers: most needed sentences in front of the
writer, then most of them as the mail's own words, then the smaller
share.

| Share for memory | Needed sentences shown (of 13) | As mail text | As a memory note cited at the sentence |
|---|---|---|---|
| 0 (this is arm A) | 5 | 5 | 0 |
| 500 | 6 | 5 | 4 |
| 1,000 | 6 | 4 | 5 |
| 1,500 | 5 | 3 | 5 |
| 2,000 | 6 | 0 | 6 |

500 it is. It adds one needed sentence (E1, through a note) and costs
the mail none of its five. From 1,000 on the mail starts to lose what it
had: H5 at 1,000, the replaced mail of C1 at 1,500, everything at 2,000.

What this number is not. The rows differ by one needed sentence out of
13, on cases nobody but me has reviewed. It is a default chosen by a
rule set beforehand, so that B can run. I will not tune it further on
these cases.

Memory is read first and the mail is packed into what it leaves. A
short slice leaves the mail more than 1,500. The memory read is the
run's starting context: it is charged as evidence and is not a lookup
(ADR 2008).

One thing the sweep shows that no share fixes. H1 needs the claim
"Enron will not supply MCV 2." It is matched, at place 39 of 151. A
share of 500 shows 7 notes, the whole 2,000 shows 36. So H1 is lost to
the order of the notes, not to their room.

## 2026-12-18: A memory note counts for a needed sentence only when it is cited at it

With memory there are two ways a needed sentence can reach the writer:
as text of a shown mail, or as a note. I count a note only when one of
its source spans overlaps the needed sentence in the stored mail. A note
from the same mail about something else does not count. This is the
rule the snapshot check already used. It now lives in one place,
`domain/memory_needs.py`, and the grader uses the same copy.

Code can tell where a note is cited. It cannot tell whether the note
words the sentence rightly. The blind judge reads that, and its verdicts
stay provisional until the owner has labelled.

The writer may cite the mail of a note it was shown. Otherwise memory
could never be credited. The two lists are recorded apart: mail shown
as text, and mail known only through a note.

That has a cost I saw in the first live run. In H2, arm B's brief cites
the needed mail and the case passes. But the note it was shown is the
next sentence of that mail (when the letters arrived), not the needed
one (that the pipelines ended service for lack of credit). The old
pass or fail check looks at citations only, so it cannot see the
difference. I did not change that check: arm A's results of record were
graded by it. Instead the reports now count "used with its sentence
shown" apart from "used", and `make compare` names every case that
passed without its needed sentence in front of the writer.

Reading memory alone is not a search. A run that reads memory and
searches nothing has looked nothing up. The controller arms need that
to be true when they decide to stop before the first lookup.

## 2026-12-18: The controller is the writer's model, asked one question at a time

Arms A and B search once with the trigger's own text. Arms C to G put
a controller in front of that search. An example, case D3: the model
planned two lookups, read what the first found, and asked for a third
that was not in its plan ("Sitara deal 229971 details"), because the
mail it had just read named that deal.

The controller is the same local model that writes the brief. Each of
its calls is one typed question with one typed answer: a plan before
any search, then, from arm D on, one decision after each lookup (which
of the mail just found to keep, and what to do next). I chose single
typed calls over a tool loop because that is the setup the writer and
the claim extractor already run on with this model, and because one
call per decision gives the ceilings something to count.

What the model decides: what to look up and in which words, which mail
to keep, when to stop. What code does: checks that a reply names only
mail the model was shown and lookups that exist, runs the search and
the packer, and holds the ceilings of ADR 2008 (4 lookups, 6 model
calls with the writer's own, 2,000 evidence tokens). Code does not
choose between lookups, and does not drop a mail the model kept unless
it does not fit.

The arms differ in one thing each, so a difference in results can be
traced to it:

| Arm | What it adds to the one before |
|---|---|
| C | A plan made before any search: the five needs, known facts, what is missing, and one search per missing thing. Every planned lookup runs, nothing is decided afterwards |
| D | A decision after each lookup: keep, then run a planned lookup, run a new one, or stop |
| E | D plus a block of numbers at each decision, computed from the plan's own estimates |
| F | E with the estimates of a second model (`d3:9b`) in place of the plan's |
| G | E with estimates drawn from a seed, as the control |

The plan prompt is the same text in C to G, and the decision prompt is
the same in D to G but for the block of numbers. The writer and the
packer are B's. `make arms-check` compares the prompt fingerprints of
the saved runs.

When a call fails I do not let the run look like the arm working. No
plan: the run searches once with the trigger text, as arm B does, and
is flagged. A failed decision: the packer's choice stands for that
lookup, and the run is flagged. Flagged runs keep their row and are
counted apart.

Costs I accept. A decision costs a model call. With 6 calls a run has
the plan, the writer and four decisions. Arm F spends one of the six
on the decision model and has three. Mail the model read and did not
keep is gone for the writer: the grader charges a needed mail lost
that way to the controller, not to the search.

## 2026-12-18: The reply formats follow what the local model fills in

I changed the controller's reply format four times on measured
failures. Each time the model's judgment was not the problem. The form
was.

1. **A plan with gaps and no searches.** The first plan format had a
   list of gaps and a separate list of lookups. In the first live run
   of arm C, 8 of 17 plans held no lookup, and 5 of those cases needed
   one. The model had named the gap and left the other list empty. Now
   each missing thing carries its own search, in one entry.
2. **A search with no words.** A lookup could say "use the trigger's
   text" instead of a query. In the second run 2 plans left the query
   blank. I removed that option: a lookup always has a query. In the
   third run no needed mail was lost to the plan.
3. **A next step nobody chose.** The first decision format had an
   optional lookup number. It was left empty in 9 of 9 decisions that
   meant "run the next planned lookup". Making the number required was
   worse: the model answered "planned" in 23 of 23 decisions and never
   stopped, and code had to correct 12 of them. What works: one
   required field whose allowed values are exactly the steps open at
   that moment ("lookup 2", "new", "stop"), listed with what each
   does. Under it the model chose a planned lookup 14 times, stop 11
   times and a new search 3 times in one run, and code corrected 4.
4. **A kept mail named by its heading.** Mail is shown under the line
   `MESSAGE <id>, sent ...`. In 5 live decisions the model wrote
   "MESSAGE m-..." as the id of a mail it kept, and the check dropped
   it as unknown. An entry that names exactly one shown id now counts
   as that id. One that names none, or two, still counts as nothing.

The rule I take from it, also written in CLAUDE.md: with this model a
field that may stay empty stays empty, and a required field is always
filled. So a format must not offer an empty way out of a decision, and
must not force a value where "none" is a real answer.

One thing I left as it is. A "new" search that repeats an earlier
query finds no new mail. The menu says so, and the model still does it
two or three times in a run of 17. I record it and end the lookups
there. Rewriting the query in code would be code deciding.

Runs made under the earlier formats keep their results files and
still regrade to the same rows. Their saved replies no longer parse
under the present formats, so they cannot be replayed. They are not
part of any comparison.

## 2026-12-18: Advice is shown as risk, next to what is left to spend

Arms E, F and G show the controller numbers at each decision. An
example from a live run of arm F on case A1, before the first lookup
was counted:

    requests: 0.96 x 7 x 1.00 = 6.69
    still at stake in all: 20.28

That reads: how likely the need matters (0.96), what missing it costs
(7), the part not yet covered (all of it). Per open planned lookup the
block then says how much of that the lookup might take off: the sum of
q x L x (1 - c) x p over the needs it serves (ADR 2006). The miss costs
and the meaning of low, medium and high are the frozen numbers of
`ScoringConfig`. I did not tune them.

The cost side is a separate line that every deciding arm reads, D
included: lookups, decisions and evidence tokens left. Nothing adds
risk and cost into one score, and nothing acts on the numbers. The
model may take another lookup than the one rated highest, or stop. The
trace records per decision what was advised and whether it was
followed, so an override can be counted.

When the model reads what a lookup found, it says per need how well
the mail supports it. Support raises that need's coverage, so the next
advice rates lookups for it lower. Mail that contradicts what was
known raises nothing: the need stays as open as it was.

Three limits of this design, so nobody reads more into a result:

- The advice cannot affect the first lookup. The plan is made before
  any number exists.
- The numbers at a decision do not count the mail just found. The
  model reads that mail and the numbers in the same call. The block
  says so.
- The text of the block is made from the numbers alone and does not
  say where they come from. E, F and G present it the same way, which
  is what makes G a control.

Arm G draws a level per need from a seed and the trigger's id, by
hashing, so the same seed gives the same numbers on any machine and
`make arms-check` can recompute them.

## 2026-12-18: The decision model is asked once per case, before any run

Arm F takes its five likelihoods from `d3:9b` through Ollama's System
One API. I read its documentation before writing the call, and checked
one real reply against the adapter: the API takes one shared text and
named yes/no questions, and returns a probability per question. It
generates no text and has no temperature or seed.

One request holds the trigger as the writer sees it, the memory block
as the writer sees it, and five questions, one per need. I use the
probabilities as they come. Nothing calibrates them, and I have no
labels to calibrate against.

An evaluation run never calls that model itself. All cases are asked
first, one request each, and the answers are saved under
`evals/decision/` (ADR 2007). The two models do not fit the 12 GB card
together, so asking inside a run would make every run pay a model
swap, and that time would land on the 120 second ceiling of arm F
alone.

A saved answer is bound to what it was made for: the request text
(which holds the trigger, the goal and the memory slice), the cutoff,
the model's digest and the repetition. A run gets the answer only when
all of them match. Anything else is a miss: the run goes on without
numbers, as arm D would, and is flagged as degraded so that D's
behaviour is not counted as F's. The same holds for a reply that is
not five probabilities between 0 and 1, an error status or a timeout.
A request that was sent is charged to its run whether or not it
answered.

Each run is charged its own request: one model call and its tokens,
out of the same 6 calls and 30,000 tokens as every arm. The seconds
of the request are charged too. The model's load time is measured
apart in the batch and charged to no run: with the model resident it
would not occur.

Two things the documentation did not tell me, measured on the real
endpoint with invented text. Each question is its own pass over the
shared text, and the token count in the reply is the sum: 905 tokens
with one question, 1,803 with two, 4,512 with five. A run is charged
that sum. And a text a little too long is refused with status 500,
not the documented 400. I treat any status but 200 as no answer. The
check the run makes before it asks refuses a long text first: the
longest text it lets through was answered.

`httpx` became a direct dependency for this call. It was already
installed through Pydantic AI.

## 2026-12-18: One run of an arm is one sample

I expected a rerun at temperature 0 with a fixed seed to give the same
plan. It does not. With the same plan request, to the byte, A1 gave 5
different plans in 6 calls, H1 3 in 4 and E1 2 in 3. Two identical
calls straight after each other agree. What differs is the request
that Ollama served just before, so I take it to be the server's prompt
cache, though I did not prove that. Across three whole runs with the
same plan request for all 17 cases, the plan was the same in 3 of 17.

The first pass over all seven arms shows the size of it. The plan
request has one fingerprint per case in all seven controller runs, and
the plan came out the same in all seven for 3 of 17 cases. Arm D
passed 9, 6, 7, 6, 6, 6 and 6 cases over one day. The cases that come
and go are A1, H1 and H5.

What follows for the experiment:

- A difference of one or two cases between two single runs says
  nothing. The first comparisons in progress.md are marked that way.
- Arms are compared over repeated runs (three per arm, T09.2), on
  counts, and case by case with `make compare`.
- `make replay` does not ask the model. It takes the saved replies
  and checks that search and packing give the same writer input. That
  is repeatable, and it is what "the trace is sound" means here.
- The decision model's answers are saved per repetition and never
  mixed across repetitions.

The decision model is the exception. It does not sample. Two batches
made minutes apart, and one live call, gave the same 17 answers to the
last digit. So in arm F the numbers repeat and the plans around them
do not.

## 2026-12-18: Replaced mail the writer could not know about is not the writer's loss

A case can name a mail that a later mail replaces. The grader asks
that the brief marks it as replaced. While building fixtures I ran
this: the controller read both mails and kept only the old one. The
writer cited the old one as current, which is all it could do. The
grader charged the loss to the controller for the missing mail and
also to the writer for not marking the old one.

The second charge was wrong. Now, when a needed mail did not reach the
writer, a replaced mail that was shown and not marked is charged to
the part of the run that kept the needed mail away. The grade itself
does not move: the conflict aspect still fails and the case still
fails. Only the stage named changes. The same rule already decided
where "the brief names no conflict" is charged.

Code cannot tell which needed mail replaces which. So when a case
needs two mails and only the unrelated one was kept away, the writer
is excused although it could have known. I accept that: the two
development cases with replaced mail (C1, C2) need one mail each, so
neither can show it, and all nine saved results files I regraded gave
the same rows as before.

## 2026-12-18: A model call may try again only as far as the run's limits allow

Codex's CP3 review showed two runs I had not thought of, both with a
scripted model. The run's ledger approved one model call, and the
adapter underneath allowed three attempts. In one run a decision came
back malformed, the retry took the request held back for the writer,
and nothing was written. In the other the writer's own retry made
seven requests under a limit of six, and the run passed. No saved run
did either: the most requests in any of the 153 is six.

The cause was two places that each knew half. The ledger knew the
limits and not the retries. The adapter knew the retries and not the
limits. Now the run asks the ledger how many attempts fit (requests
and tokens left, the writer's share held back for every other call,
never more than three) and hands that number to the call. Controller
and writer go through one helper, `infrastructure/typed_calls.py`,
which also records how many attempts were allowed and made. The grader
fails the trajectory of any run whose charges are above a ceiling, so
a mistake here cannot pass quietly again.

The cost: late in a run a malformed reply gets no second try. The fifth
model call of an arm that decides is allowed one attempt, where it had
three. I prefer a run that ends on the writer to one that spends the
writer's call on a retry.

## 2026-12-18: Kept mail stays as it was offered, and a repeat is what adds nothing

Two packing rules changed after the CP3 review. Both had dropped mail
that fitted.

**Kept mail.** The controller chooses from mail that was cut to fit.
I then packed its choice again from the stored mail, which let a cut
mail grow back and push out a short one behind it. Codex's fixture:
six mails fit, the controller keeps all six and names the last two the
other way round, and the cancellation is gone. Now the kept mail is
taken exactly as it was offered, in the order the controller gave. It
fitted when it was offered, so it fits. Only then may a cut mail grow
into room that is really free. If kept mail is lost after that, the
grader charges packing. It charges the controller only for mail it
read and did not ask to keep.

**Repeats.** A mail was skipped as a repeat when its own text had been
shown, whatever it quoted. Two mails with the same cover line, one
quoting a price and one quoting a cancellation, collapsed to the first,
with 55 of 2,000 tokens used. Now a mail is a repeat only when
everything it would show, own text and quoted text, was already shown.
I measured three versions of the rule on the 99 different searches of
the nine saved result files and took the strictest. It changes 38 of
the 99 packs (503 mails shown become 498) and loses none of the 59
needed sentences those packs reached.

The cost is the second number. More than a third of the saved writer
inputs would come out differently today, so the runs of the first pass
no longer replay, and the arms had to be run again. The first pass is
kept and reported next to the new one.

## 2026-12-18: What the controller says it found counts only with mail it kept

After each lookup the controller may say what the kept mail gives each
need, and the advice arithmetic lowers the risk of that need. The
review showed the statement surviving on its own: a lookup that found
nothing, or a kept id that did not exist, still left "commitments:
high", and the priority of the next lookup fell from 1.60 to 0.32.
Advice that should have said "nothing found yet, go on" said "mostly
covered".

Now support is dropped, with a note in the record, whenever no mail
was validly kept in that turn. A lookup that the model words as new
and that equals an open planned one is taken as the planned one, so
the plan entry closes and cannot run twice.

I thought about asking the model again when it claims support without
mail. That costs a model request out of six, and the claim has no
evidence either way. Dropping it is the reading that cannot inflate
coverage.

## 2026-12-18: Saved answers made for another run give no advice

Arm F reads answers of the decision model that were made ahead and
saved. The saved file said for which model, version and repetition it
was made, and the code that loaded it believed the file. So answers
for repetition 1 were used in repetition 2, and under another
configured model. The check that noticed ran after the fact.

Now the run states what it expects: its configured decision model, the
version the server reports, and its repetition. An answer bound to
anything else is not used. A saved answer also passes the same
validity check as a live one (all five needs, numbers between 0 and
1).

I chose to let such a run go on without advice and be flagged, not to
stop it. A stopped run would leave a hole in the results, and a run
that continues leaves a row that says "no advice, and why", which
`make arms-check` then fails. The cost: a careless rerun can produce a
whole file of arm F runs that are really arm D. The run prints that
in capitals, the results file records it, and the checker refuses the
file.

## 2026-12-18: Memory earns credit for a needed sentence only when it states it

This narrows my earlier rule, that a note counts when it is cited at
the needed sentence. Codex's example: the mail says "previous limit
$100, revised limit $400". A note saying only "$100" is cited inside
that sentence, so it got full credit for a sentence whose point is
$400. The writer never saw $400.

Now a note earns credit only when it states every number of the needed
sentence (two digits or more, compared as amounts, the convention the
compiler and the judge already use). When the sentence holds no such
number, the note must be cited at the whole sentence. Anything less is
reported as overlap and earns nothing. The snapshot check keeps its
own count of overlap, since it measures something else: whether a
claim from that place exists at all.

This is strict on purpose, and it costs one real case. In C1 the
needed sentence is "No - do not pay. We will resolve this amount with
the settlement with Louis Dreyfus." The note says the payment should
not be made and is cited at "No - do not pay." only. A reader would
say the note carries the decision. The rule says overlap, because code
cannot tell which half of a sentence is the point. C1 loses its memory
credit in all eight saved runs that read memory (4 needed sentences in
memory become 3). The count of sentences that reached the writer does
not move, because C1's sentence also reached it inside a mail.

## 2026-12-18: A run stopped too early only when it could have looked up more

The stop grade asked one question in two ways. For the controller arms
it read the controller's exit. For A and B it read the search count.
And "stop" was recorded as the controller's choice even when stop was
the only step it was offered. The review named both sides: two runs
"chose" a stop they were forced into, and one run asked for another
lookup, had 33 tokens of room, and was failed for stopping early.

Now there is one rule for all seven arms, read from the ceilings and
the charges and from nothing an arm says about itself. A run stopped
too early only when a needed thing is missing and it still had a
lookup, room for at least one mail (66 tokens, the least the packer
shows of a mail), and time. Otherwise the grade passes with a note
that names what ran out. The missing evidence still fails the context
grade and is still charged to the stage that lost it. The controller's
exit says forced or chosen, and the row counts an advised lookup that
was chosen apart from one that also ran.

The effect on the saved runs, which I report next to the old grades:
20 stop grades of 153 move from fail to pass. Arms A and B go from 14
to 17 of 17. That is the uncomfortable part. A and B fill the room
with one search, so by this rule they can never stop too early, and
the stop grade no longer tells them apart from anything. I accept it
because the alternative was to fail an arm for not doing what it had
no room to do. What A and B lose by filling the room in one go shows
where it belongs, as packing losses under the context grade.

## 2026-12-18: A run that failed keeps what its case needs

A run that crashed kept its row and lost its case's needed things from
the totals. With A1 crashed, arm A's "5 of 13 reached the writer"
became 5 of 12. A failure made the arm look better.

Now a failed run has a report like any other: every needed thing of
its case, none delivered, each grade that applies failed, the loss
charged to control. A record that cannot be read is told apart from a
run that failed, and is charged to no stage, since nothing is known
about it. The paired comparison keeps such a run in its pair. Two
result files of one arm are told apart by their file names there: both
sides used to be called "D", and the second wrote over the first.

## 2026-12-18: I report no held-out result, because there is no held-out set

The week asks for 50 cases, a held-out set, and one run on it at the
end. I have 17 cases and no held-out set. Every one of the 17 was seen
while the arms were built.

A held-out case has to be written by someone who does not tune the
arms, and a person has to confirm its answer key. Neither happened: no
new case was written, and the owner's review of the 17 is still open.
On the day of the deadline I could have written cases myself and run
them once. That would have produced a number called "held-out" from
cases their own tuner wrote and nobody checked. I chose to report the
gap instead.

What I did with the time: every arm three times, a search broken on
purpose to see that the graders notice, and one change measured before
and after. What it costs: every number in EVALS.md is a development
number. It can be too good, and I cannot say by how much.

## 2026-12-18: A broken search is an option of the runner, and its file says so

To show that the graders notice a worse agent I needed runs with the
search weakened: no search at all, words only, meaning only. I put a
wrapper in front of the real search (`search_controls.py`) and an
option on the runner (`CONTROL=`), and did not write a separate script.

The reason is that a control only means something when everything
else is the arm as it is: the same writer, memory, limits, graders and
row format. A separate script would have drifted from the runner. The
results file records `control`, so a weakened run cannot be taken for
an arm's result later.

## 2026-12-18: Three runs in the same order are one sample, so arm C is a range

I ran every arm three times and no case changed between pass and fail,
in any arm. That looked like a stable result. It was not, for two arms.

The local model's reply depends on what it served just before. I had
run the arms in the same order each time, so arm C always started from
the same state and wrote the identical plan for all 17 cases in all
three runs. Arm F did the same, because its runs start right after the
model is loaded again. I only saw it because a change I was testing on
arm C moved cases the change could not touch.

I ran arm C three more times in another order. Needed things in front
of the writer went from 9, 9, 9 to 7, 8, 8. So I report arm C as a
range over its six runs, and I say in EVALS.md which arms have three
real samples (A and B, where no model call comes before the writer,
and D, E, G, whose plans did differ) and which have one (C in order,
and F).

I did not build the fix, which is to reload the model or change the
order between repetitions. What that costs: arm F stands on one sample,
and the size of the gap between C and D is 1 to 3 needed things, not
the 3 the ordered runs show.

## 2026-12-18: A plan that asks for no search is taken at its word, as an option

The three cases where nothing is needed failed in every arm. In arms C
to G the model's plan rightly asked for no search on B1 in 20 of 20
saved runs and on B2 in 18 of 20, and on no other case. But the memory
notes were read before the plan and shown to the writer regardless,
and the brief listed them as evidence for a mail that says "thanks".

The change: when the plan asks for no search, the memory that was read
is not shown to the writer. It stays in the record and stays charged.
I put it behind a switch that is off for arms A to G, because those
arms are under review as they are, and a comparison must not change
under a reviewer.

Measured three times before and after on arm C: B1 and B2 pass 3 of 3
where they passed 0 of 3. The sources grade falls by 2, on the same
two cases. With nothing to cite, the writer cites the trigger mail
itself, the code strikes the citation, and the grade counts it. So the
change does what it was meant to do and shows a fault in the writer
that the memory notes had been hiding.

I keep it as an option and did not make it the default. It trades two
cases on one measure for two on another, and it was tuned and measured
on the same two cases, with no unseen case to check it on.

## 2026-12-18: A change is kept or reverted by a rule written before its runs

From here on I measure a change to the agent three times before and
three times after, the two alternating, on the 17 development cases.
I keep it only if both hold:

- the measure it aims at is better after in at least two of the three
  pairs, and
- no case that passed in all three runs before fails in a run after.

Otherwise it is reverted, or it stays an option that is off.

I fix the rule before the runs because a rule chosen after the numbers
can be bent to them. Today showed how little it takes: three runs of
arm C looked like a stable 9 of 13, and were one sample.

The runs alternate because the local model's reply depends on what it
served just before. Before and after then see the same kind of
neighbours.

What the rule costs: a change that helps a little and once breaks a
case that always passed is not kept, even if the net is positive.

## 2026-12-18: Of the two changes, the first is kept and the second is not

The final configuration is arm C with one change: a plan that asks for
no search also keeps the memory read from the writer
(`CHANGE=no_memory_when_nothing_planned`).

**The first change is kept.** I measured it before the rule above
existed, so I checked it against the rule afterwards, on every run I
have: six of arm C as it is and six with the change. B1 and B2, the
cases it aims at, passed in 0 of 6 runs before and 6 of 6 after. No
case that passed in all six runs before fails in a run after. H5
passed in 5 of 6 before and 3 of 6 after. The rule does not count it,
because it failed once before. I name it because it may be a real
loss: the change does not touch a run that searches, but a reply of
the local model depends on what it served just before.

**The second change is not kept.** When the writer is shown nothing,
one more line tells it that the brief has no evidence items and that
the trigger is not evidence. It did what it aimed at: the sources
grade of B1 and B2 failed in all three runs before and passed in all
three after. But B2 passed in all three runs before and failed in one
run after. In that run the plan asked for a search, which the case
forbids. The line acts on the writer, after the plan, so it is
unlikely to be the cause. I cannot rule it out, for the same reason
as with H5, and a rule I bend after seeing the numbers is no rule.
It stays an option that is off
(`CHANGE=no_citation_when_nothing_shown`).

What this costs: in the final configuration B1 and B2 pass, and still
fail the sources grade, because the writer cites the trigger itself.

## 2026-12-18: New cases are written and second-read by models that never saw the arms

The set grows from 17 to 61 cases today. Five fresh model sessions
wrote 49 new cases from the 500 mails of the snapshot. Three more read
each case again and voted keep or drop. 44 were kept. No person has
reviewed them, and `evals/splits.json` says so
(`taken_without_a_persons_review: 44`).

This reverses what I wrote this morning, that there is no held-out
set to report. It also departs from two of my own rules, and I would
rather say so than have it found:

- "Give no held-out file to a model." The writers are models. What I
  keep of that rule is its purpose: nothing of the new cases reaches
  whoever tunes the arms. Writers and readers were given the mail and
  the case format, not the arms, their prompts or their results. They
  reported back counts only. I did not open their files before the
  run.
- New cases count only after a person accepted them. Today they count
  after two checks that are not a person: the code checks of
  `case_review.case_problems` (every quote is word for word in its
  mail, every named mail was sent before the trigger and is in the
  snapshot), and a second reader that asks whether the named mail is
  really needed.

Why: a held-out result on cases a model wrote and a model read is
weaker than one on cases a person reviewed, and stronger than none.
Seventeen cases that the arms were built on cannot show whether the
result holds on mail they were not built on.

The split is the rule that was already there
(`gathering/domain/splits.py`). The writers were kept away from the
threads of the 17 development cases, so no new case is related to one
and all 44 are held out.

What this costs: a writer model may write cases that suit a model. A
person's review of the 44 is the first thing to do after today.

## 2026-12-18: The held-out cases are run once, today, by a protocol fixed before they are opened

I run the held-out cases today, before Codex has given a verdict on
checkpoints 3 and 4. The week closes tonight and a report without a
held-out result answers less than one with it. The task boxes that
wait for those verdicts stay open.

The protocol is `backend/scripts/held_out_protocol.sh`, fixed in the
commit before the run:

- Three configurations: arm A (plain RAG, the baseline), arm C as it
  is compared, and the final configuration (arm C with the one change
  that was kept).
- Three repetitions each, in a rotated order, on the same snapshot and
  limits as the development runs.
- What I report: cases passed, needed evidence shown to the writer and
  used by the brief, and the six grades, per run. Whatever they are.

One run id. The runner writes each step into
`evals/held_out_run.json` before the step starts and refuses a second
run id or the same step twice. A step that dies is reported as
interrupted and is not made again.

Nothing is tuned on these cases afterwards. A change made after today
needs new held-out cases to be measured on.

## 2026-12-18: Without a .env, a command that runs an arm uses the local models

Every setting has a default, and the default model is a fake one, so
that the tests need no network. That default is wrong for one kind of
command: an arm of the shared pipeline on the fake model prints
scores that mean nothing, under a printed warning. A copy of the repo
has no `.env`, so an arm eval in a copy was such a run.

So the Makefile gives the commands that run an arm
(`evals ARM=`, `agent ARM=`, `evals-can-fail`, `evals-ready`), and the
ingest that embeds the mail for them, the two local models the saved
runs were made with, when there is no `.env` and the environment
names no other. Nothing else changes: with a
`.env`, or for a command that runs no arm, the settings decide as
before.

I put it in the Makefile and not in the settings because the settings
serve the tests too, and those must keep the fake.
