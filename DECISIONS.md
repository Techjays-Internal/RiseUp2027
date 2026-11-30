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
