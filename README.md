# Utility-Driven RAG Agent

Given something new (a question, an event, a piece of data) and a large,
growing body of past records, this agent works out which past information is
worth bringing in, brings in only that, and hands back a brief that shows
what it found, why it matters and where it came from. Built for the RiseUp
2027 engineering bootcamp.

## Where it stands (2026-12-18)

A new mail arrives. The agent gathers past mail for the person who will
answer it and writes a brief with sources. Seven ways of gathering
(arms A to G) run on one pipeline under the same limits. The evals ask
one question first: **did the mail that matters reach the writer?**

| | Plain RAG (arm A, the baseline) | Final (arm C: memory, a plan of searches, one kept change) |
|---|---|---|
| Development, 17 cases: cases passed | 5, 5, 5 | 9, 8, 8, 9, 8, 9 |
| Development: needed evidence shown to the writer, of 13 | 5, 5, 5 | 8, 7, 7, 7, 7, 8 |
| Held out, 44 cases, run once: cases passed | 26, 26, 26 | 29, 30, 31 |
| Held out: needed evidence shown to the writer, of 27 | 19, 19, 19 | 18, 19, 19 |

One number per run. The final configuration passes more cases on both
sets. On held out it does not show the writer more of the needed
evidence: its gain there is that it gathers nothing when nothing is
needed, and cites what it was shown more faithfully. The report says
what held, what did not and why: [EVALS.md](EVALS.md). The demo script
is [DEMO.md](DEMO.md).

### Run the evals

| You need | For |
|---|---|
| [uv](https://docs.astral.sh/uv/) 0.13 or newer, make | Everything |
| [Ollama](https://ollama.com) with the two models below | Every command that calls the model |
| Node 24 and pnpm 12 | Only the web page and `make check` |

```bash
make install            # optional. Needs Node for the web page. Without it, each command below installs the backend on first use
ollama pull embeddinggemma
ollama pull gemma4:e4b
ollama create gemma4-e4b-8k -f spikes/raw_loop/Modelfile   # the same model with an 8,192-token context
make db                 # PostgreSQL with pgvector on 127.0.0.1:5433, no Docker. Leave it running in its own terminal
make migrate            # once
make ingest             # once: the 5,532 mails and their vectors
make snapshot-load FILE=evals/snapshots/dev-500-v7.export.json   # once: the memory compiled from 500 mails
make evals-ready        # a tick or a cross for each thing above, and the fix for each cross
```

| To see | Run | Needs | Takes |
|---|---|---|---|
| The baseline on the 17 development cases, with its scorecard | `make evals ARM=A SET=all SNAPSHOT=dev-500-v7` | database, model | 70 to 85 s |
| Any arm, A to G, on the 12 golden cases | `make evals ARM=C SNAPSHOT=dev-500-v7` | database, model | 90 s |
| The evals failing on an agent broken on purpose | `make evals-can-fail` | database, model | 65 to 80 s |
| Every table of EVALS.md, counted again from the saved runs | `make evals-report` | nothing | 2 s |
| A saved run built again from its traces and compared | `make reconcile RESULTS=evals/results/20261218T080730Z.json` | nothing | 2 s |
| Where each needed mail was lost in a saved run | `make aspects RESULTS=evals/results/20261218T080730Z.json` | nothing | 2 s |
| The tests, the graders' own among them | `make test` | nothing | 60 s |

**What fails today, as measured.** Arm A passed 5 of the 17 development
cases in each of its three runs of record: C1, D1, D2, D3, E2. The
other 12 fail. A fresh run can pass 4: in a rehearsal copy C1 failed.
What does not move is the needed evidence shown to the writer, 5 of
13, because search and packing are code. Seven cases fail in every
arm and in the final configuration: A1, A2, B3, C2, H1, H3, H4. A run
on a fresh machine that shows these failures is working.
The 44 held-out cases (`evals/held_out/`) were run once and are spent:
the runner refuses to run them as a held-out result again.
One run of an arm is one sample: the local model's reply depends on
what it served just before, so a single case run alone can come out
differently from the same case inside a full run.

**No `.env` is needed for the arm evals.** Without one, the commands
that run an arm (`make evals ARM=...`, `make agent ARM=...`,
`make evals-can-fail`, `make evals-ready`) and `make ingest` use the
two local models above, the ones every saved run was made with. To use others, set
`LLM_MODEL` and `EMBED_MODEL` in the environment or in `.env`
(`.env.example` explains each setting). Everything else keeps the
default `LLM_MODEL=test`, a fake model for the tests: `make evals`
without `ARM` on it prints a warning, and its scores mean nothing.

The sections below describe the problem, the product and the two
agents of weeks 1 and 2, which still run. The [roadmap](docs/plans/roadmap.md)
and [progress](progress.md) track the experiment.

## How it works, in one picture

```mermaid
flowchart LR
    new(["New message"]) --> need["What must I know<br/>to handle this?"]
    need --> find["Find candidates<br/>in past mail"]
    find --> worth{"Is the best one<br/>worth its cost?"}
    worth -- "Yes: take it,<br/>then look again" --> find
    worth -- "No: stop" --> brief(["Evidence brief<br/>with sources"])
```

The agent does not answer the message. It decides which past mail is worth
reading before someone answers, and it stops as soon as more reading stops
paying off. For a message that says "thanks", that is before the first
search.

**What "utility" means here.** The utility of a past message is how much
knowing it would improve what you do next, given what you already know,
minus the cost and the risk of reading it. It is not how similar the
message looks. Take a new email that asks for "the revised proposal":

| Past message | Looks similar? | Utility | Why |
|---|---|---|---|
| Ten older "please send the proposal" emails | Yes | Low | Knowing them changes nothing you would do |
| A pricing promise from six months ago, in another thread | No | High | Miss it, and the reply breaks a promise |
| A second copy of that promise | No | Near zero | You already know it |
| An old price that a later email replaced | Yes | Negative | It would mislead |

As one line: **utility = how much it matters x how likely this message
covers it x how much is still unknown, minus risk, minus cost.** Search
ranks by the "looks similar" column. This project is about ranking by the
"utility" column instead. The full version, with a worked example, is in
[gathering by utility](docs/problem/04-gathering-by-utility.md).

**What is built today.** The loop in the picture runs. The diamond is
still the model's own judgment, not a utility score:

| Step in the picture | Week 1, built (the baseline) | Target, not built yet |
|---|---|---|
| What must I know? | The model decides, from one prompt | A list of needs, each with a weight |
| Find candidates | Keyword search and thread lookup over raw mail | The same routes, over stored claims |
| Worth its cost? | The model judges. There is no number | A utility score, plain arithmetic |
| Stop | When the model stops asking, or at the step or time limit | When the best candidate scores zero or less |

Week 1 builds the left column first on purpose. The claim to test is that
the right column finds what the left one misses, and that needs a measured
baseline: today it passes 8 of 12 cases, and the 4 it fails are the ones
where keyword search does not bring up the useful message.

## Problem

```mermaid
flowchart LR
    trig["Trigger<br/>question, event or data"]
    ctx["Goal, known context,<br/>access scope, budget"]
    rec[("Past records<br/>large and growing")]
    know["Layered knowledge<br/>claims with sources"]
    agent{{"Agent and harness<br/>gather what is worth it,<br/>then stop"}}
    brief["Evidence brief<br/>plus step trace"]
    user(["Person or downstream agent<br/>decides and acts"])

    rec -- "Problem 1: make sense of it" --> know
    trig --> agent
    ctx --> agent
    know -- "Problem 2: gather by utility" --> agent
    agent --> brief --> user
```

A client writes: *"Can you send across the revised proposal before
Friday?"* Search returns a dozen earlier "please send the proposal" emails.
None of them matter. What matters is a pricing commitment made six months
ago in another thread, which shares no words with the new email. Miss it,
and the reply breaks a promise.

**Similar is not the same as useful.** Closing that gap takes two things,
and this project treats them as equal halves of one problem:

1. **Make sense of what is stored.** A raw email does not say which
   sentence is a commitment, who made it, or whether it still holds. Records
   are turned into claims that carry their kind, their validity, a label
   (observed, stated or inferred) and a link to the exact source text. A
   correction replaces an earlier claim without deleting it.
2. **Decide what is worth gathering.** For each thing it could fetch, the
   agent estimates how much it would improve the outcome given what is
   already known, minus its cost and risk. It takes the best one, updates
   the picture, and stops when the next one is not worth its cost.

Each half needs the other. Scoring can only weigh what the store made
distinguishable, and structure only pays off if it changes what is gathered.

### Who it is for

Someone about to act on an incoming work message, with years of mail they
cannot re-read: an account manager, a project lead, or an assistant agent
working for them. A second user is the developer who sets up a domain and
reads the trace to see why a run did what it did.

### The task

| | |
|---|---|
| **In** | A trigger (question, event or data), the goal, what is already known, what the user may see, and a budget |
| **Out** | An *evidence brief*: the selected items, why each matters, its source and label, conflicts and superseded items, and named gaps. Plus a step trace of the run |

The agent does not write the reply. It hands over the evidence, and a person
or another agent acts on it.

### What "done" looks like

**For one run:** the items that matter are in the brief with their sources,
nothing inferred is presented as fact, and the run stops inside its budget.
Gathering nothing is the correct result when nothing is needed.

**For the project:** measured numbers, on the same corpus and model, against
two baselines: hybrid search with reranking, and a tool-using agent that
asks a model to judge each result. The measures are whether the critical
evidence was found, whether every item traces to its source, and cost. That
this approach wins is a hypothesis to test, not a claim.

### Why an agent and not a single LLM call

A single call has to be handed its evidence up front, and choosing that
evidence is the problem. The store does not fit in a prompt. What is worth
fetching next depends on what the last fetch showed: once the pricing
commitment is found, a second copy is worth almost nothing, while the email
that later changed it is suddenly worth a lot. Something also has to decide
when to stop, because every lookup costs time and money, and the right
amount of looking for "thanks, see you Monday" is none. That is a loop with
several kinds of lookup, a running picture of what is covered, and a
stopping rule. The model is used to read the situation and to write the
brief. Scoring the candidates in between is plain arithmetic, so it stays
cheap and can be inspected.

### Five example inputs

These are real messages from the Enron slice the agent searches (one
person's mailbox, 5,532 messages). The opening story above is an
illustration. These five are not. Each is a case in
[`data/mailbox/answer_key.json`](data/mailbox/answer_key.json), with
message ids and quotes. A model chose them, and nobody has checked them yet.
[`data/mailbox/SLICE.md`](data/mailbox/SLICE.md) lists the weak points of
each case.

| # | Case | Trigger | Input (a real message) | Expected behaviour |
|---|---|---|---|---|
| 1 | A1, hidden constraint | Event | A pipeline writes that the company "intends to release back to Boston Gas the 35,679 Dth/d beginning July 1". | The brief leads with a request from three months earlier, in another thread: name a different bidder contact on every later assignment of this contract. The owner had answered "Will do." The trigger never mentions a bidder contact. Plain keyword search ranks that request 26th. |
| 2 | B1, nothing needed | Event | "thanks" | Nothing is worth gathering. The run stops after reading the situation, at near-zero cost, and says so. |
| 3 | C1, superseded fact | Question | "Let's discuss", about a $10,334.67 payment. The question: what is the current decision? | The store holds a "Yes." from five days earlier and a later "No - do not pay." in another thread. The brief shows both, marks the refusal as current and the approval as superseded, and cites each. |
| 4 | D1, gap | Question | "Did commercial settle with Sithe that would have resulted in us receiving $14,634,671.65 on May 31, 2002." | The answer is not in the store. Four older mails share the company name and say nothing about a settlement. The brief says so, lists where it looked, and names the gap. Nothing is invented. |
| 5 | E1, data conflict | Data | The message from row 1, read for its figures: 35,679 Dth/d, through 4/1/07. | The brief lists the earlier mail it conflicts with: the owner's own record says 35,465 and 3/31/2007, and the pipeline wrote 35,465 the day before. It does not guess which is right. |

### Not in scope

- Writing the reply or taking the action.
- Replacing keyword or vector search. They stay, as ways to find candidates.
- Domains other than email. Engineering mentorship and coaching are
  described as later targets, not built.
- Recovering what nobody wrote down.

### Read more

[`docs/`](docs/README.md) breaks the problem down, one idea per page, with
diagrams:
[overview](docs/problem/01-overview.md),
[why similarity falls short](docs/problem/02-why-similarity-falls-short.md),
[representing knowledge](docs/problem/03-representing-knowledge.md),
[gathering by utility](docs/problem/04-gathering-by-utility.md),
[the evidence brief](docs/problem/05-evidence-brief.md),
[agent and harness](docs/problem/06-agent-and-harness.md),
[adapting to domains](docs/problem/07-adapting-to-domains.md),
[scope, success and risks](docs/problem/08-scope-success-risks.md).

Background: the value of information from decision theory (Russell and
Norvig), reuse of past cases (Smyth and Keane, 1998), utility-centric
retrieval (Zhang et al., 2026) and provenance (W3C PROV-O). Full list in
[references](docs/problem/references.md).

## Setup

You need:

| Tool | Version | Notes |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | 0.13 or newer | Installs Python 3.14 by itself |
| Node.js | 24 | `frontend/.node-version` pins it. With fnm: `cd frontend && fnm use` |
| pnpm | 12 | Comes with Node through `corepack enable` |
| make | any | |
| Docker | optional | Only for `make up` |
| Ollama | optional | Only once you use a local model |

Then, from the repo root:

```bash
cp .env.example .env   # optional: every setting has a working default
make install           # backend and frontend dependencies
make check             # format, lint, types, layer rules, tests, build
```

**Since 2026-12-05 there is a second agent and a page to watch both.** The
utility agent scores candidate mail by what it is worth and takes only
what beats its reading cost. Both agents run on Temporal, and the page at
`/` shows their steps, working memory and briefs live, plus where plain
search would have put each mail. The honest result so far: the utility
agent passes 6 of 12, the baseline 8, and the utility agent did not find
any critical mail that search misses. See "The comparison page".

Keys live in `.env`, never in code. `.env.example` explains every setting.

## Run it

### Without Docker

Four terminals, in this order:

```bash
make temporal   # 1. Temporal dev server, UI at http://localhost:8233
make worker     # 2. runs workflows and activities
make api        # 3. FastAPI, docs at http://localhost:8000/docs
make web        # 4. the page, at http://localhost:5173
```

Open http://localhost:5173, pick a case and press **Run both agents**. See
"The comparison page" below. The ping page moved to
http://localhost:5173/system. Or use curl:

```bash
curl -X POST localhost:8000/api/system/pings \
  -H 'content-type: application/json' -d '{"message": "hello"}'
# {"id":"ping-..."}
curl localhost:8000/api/system/pings/<that id>
# {"id":"ping-...","status":"completed","reply":"pong: hello",...}
```

### With Docker

```bash
make up           # everything, at http://localhost:8080
make up-tracing   # same, plus Jaeger at http://localhost:16686
make down
```

Verified on 2026-12-05 on one machine (Docker Desktop on WSL2): the images
build, and a real comparison ran through http://localhost:8080.

The image holds only the code. Compose mounts four folders: the mail
(`data/mailbox`), the golden set (`evals`), the embedding index
(`data/index`) and the traces (`runs`).

Containers reach Ollama on the host at `host.docker.internal:11434`. On
the machine above that worked with Ollama's default settings. If it does
not on yours, start Ollama with `OLLAMA_HOST=0.0.0.0:11434` (not tested).

## The comparison page

One page, at `/`. Pick one of the 12 golden cases, or type a message id or
free text, and press **Run both agents**. The baseline runs first, then
the utility agent, so their timings can be compared.

New to it? The page at `/guide` ("How it works") explains in plain words
how each agent works, what a step means, how mail is found and how a mail
is scored.

| Part of the page | What it shows |
|---|---|
| Steps | Every step as it happens, as a plain sentence. Each is marked Model (a model call, with its tokens in and out) or Code (no tokens) |
| Working memory, baseline | How full the model's context is, and every mail a tool put into it |
| Working memory, utility | One bar per need (what is at stake, and how much is covered) and the mail it kept. The scored candidates (value, risk, cost, score) open with "Show how the candidates were scored" |
| Evidence brief | The brief, with each source id opening the mail |
| Checked against the case | Pass or fail of each grading check, for a golden case |
| Would ordinary search have found the same mail? | The place of every mail that matters in keyword search and in meaning search (embeddings), a yes or no, and what each agent did with it |

**"No. Search misses it"** marks a mail outside the top 10 of both text
search (BM25) and semantic search (embeddings). The semantic ranks need an
index, built once:

```bash
ollama pull embeddinggemma
# in .env:  EMBED_MODEL=ollama:embeddinggemma
make index      # embeds the 5,532 mails, about 2.5 minutes
```

Without an index the page shows text ranks only and calls nothing missed.

Memory here means what one run holds while it runs. Nothing is stored
between runs yet.

### Utility agent, first results (2026-12-05)

```bash
make agent AGENT=utility CASE=A1
make evals AGENT=utility
```

Two runs per agent on `gemma4-e4b-8k`, the same outcome in both:

| Agent | Passed | Fails | Tokens per case |
|---|---|---|---|
| Baseline | 8 of 12 | A1, A2, C1, C2 | 1,683 to 13,441 |
| Utility | 6 of 12 | A1, A2, B2, C1, C2, E1 | 1,297 to 3,638 |

The utility agent is cheaper and worse. It did not retrieve any critical
mail that both searches miss. The baseline retrieved two (case E1). The
scoring numbers were set after looking at these 12 cases and then frozen.
`DECISIONS.md`, "Utility agent on raw mail", has the reasons and what
went wrong.

## The data

The agent searches a slice of the public Enron email dataset: one person's
mailbox, 5,532 messages from December 1999 to June 2002, 9.7 MB. It is
part of the repo, in `data/mailbox/`, so nothing has to be downloaded to
run or test.

| File | What it is |
|---|---|
| `data/mailbox/messages.jsonl` | The mail. One JSON object per line |
| `data/mailbox/answer_key.json` | Five real cases: for each trigger, which earlier messages matter |
| `data/mailbox/SLICE.md` | How the slice was made, with counts, limits and the checksum |

To rebuild it from the source (not needed for normal use):

```bash
make data-raw   # downloads 443 MB into data/raw/, which is git-ignored
make data       # rewrites data/mailbox/messages.jsonl, byte for byte
```

The mail is real mail from real people. Personal folders were left out.

## How to run the agent

The agent takes a trigger and prints an evidence brief. A trigger is free
text, or the id of a message in the mailbox. Nothing has to be running
except the model: no API, no Temporal, no database.

**This is the baseline agent, not the target design.** It searches with
tools, and the model judges what to keep. No claims are extracted and
nothing is scored by utility. It exists so that the target design has
something to beat on the same cases.

Set up the model once (local Ollama):

```bash
ollama pull gemma4:e4b
ollama create gemma4-e4b-8k -f spikes/raw_loop/Modelfile  # 8,192-token context
# then in .env:  LLM_MODEL=ollama:gemma4-e4b-8k
```

Run a trigger:

```bash
make agent CASE=A1          # a case from data/mailbox/answer_key.json
make agent TRIGGER=m-80a445803f GOAL="What must be known first?"
make agent TRIGGER="Did commercial settle with Sithe?" AS_OF=2002-06-10
```

| Argument | Meaning |
|---|---|
| `TRIGGER` | Free text, or a message id such as `m-80a445803f` |
| `GOAL` | Optional. What the brief is for |
| `AS_OF` | Optional. The tools return only mail sent before this time. For a message id it defaults to that message's own time, so the agent never looks ahead |
| `CASE` | A shortcut: takes trigger, goal and `as_of` from the answer key |

A `$` in `TRIGGER` or `GOAL` must be written `$$`, because `make` reads `$`
itself. With `LLM_MODEL=test` the command runs on a fake model with no
network, and says so in its first line.

What one run does:

1. A gathering step calls the model with two tools, `search_mail` (keyword
   search) and `get_thread`, until the model stops asking or a limit is hit.
2. A writing step makes one more model call, with no tools, and returns the
   brief as typed data: the situation, evidence items (claim, why it
   matters, label, status, message ids), conflicts, gaps, and what is still
   uncertain.
3. Plain code checks the brief. An evidence item may only cite a message id
   that a tool returned in this run. Anything else is removed, and the
   removal is reported.

Every run is bounded: at most `AGENT_MAX_STEPS` model calls (default 8) and
`AGENT_TIME_LIMIT_SECONDS` seconds (default 120). A run that hits a limit
still returns a brief and states why it stopped.

Two limits to know when reading a brief:

- **Labels are the model's.** Each item is marked observed, stated or
  inferred by the model while it writes the brief. In the target design a
  label is stored with each claim when the record is stored. Here it is
  only as reliable as the model, so the brief prints "assigned by the
  model" next to it.
- **The baseline misses things.** On answer-key case A1 it does not find
  the message that matters. That is the expected result for a search-based
  baseline, and the reason the project exists.

The code is in `backend/src/utility_driven_rag_agent/gathering/`. The ping
above still shows the other path, through the API and Temporal. The agent is
not wired into that path yet.

## How to run the evals

**The results, what is measured and what is still missing are in
[EVALS.md](EVALS.md).** Start there.

There are two sets of evals. The newer one compares seven versions of
one pipeline ("arms" A to G) on 17 cases and grades each run on six
separate aspects. It needs the database (`make db`, see Setup):

```bash
make evals ARM=A SET=all SNAPSHOT=dev-500-v7   # arm A, the plain RAG baseline
make evals ARM=C SET=all SNAPSHOT=dev-500-v7   # arm C, the best arm so far
make evals ARM=A SET=all SNAPSHOT=dev-500-v7 CONTROL=no_search   # search broken on purpose
make aspects RESULTS=evals/results/<file>.json  # grade a saved run again, no model
```

The older one runs the two week-1 agents on the 12 golden cases and
needs only the model:

```bash
make evals            # every case of the golden set
make evals CASE=A1    # one case
```

It needs what `make agent` needs: the model, and nothing else running. A
full run of 12 cases takes about 75 seconds on the local model, once the
model is loaded.

**The golden set** is `evals/cases.jsonl`: 12 real cases from the mail
slice, one JSON object per line. A case names a trigger message, a goal,
and which earlier messages matter. Every cited message is proven with a
short quote, and a test checks each quote word for word.

| Behaviour | Cases | What a good brief does |
|---|---|---|
| A. Hidden constraint | A1, A2 | Cites an earlier commitment from another thread |
| B. Nothing needed | B1, B2, B3 | Gathers nothing |
| C. Superseded fact | C1, C2 | Cites the current value, shows the old one as superseded |
| D. Gap | D1, D2, D3 | Says the answer is not in the mail |
| E. Data conflict | E1, E2 | Cites the earlier figure and names the conflict |

**The checks are code only.** No model judges anything. A check runs only
when the case asks for it. The code is in
`backend/src/utility_driven_rag_agent/gathering/domain/grading.py`.

| Check | Passes when |
|---|---|
| `critical_evidence` | Each piece of evidence the case needs is cited. Where several messages show the same thing, citing any one counts |
| `noise` | No message the case lists as noise is cited |
| `superseded` | The old message is cited with status superseded, and nowhere as active |
| `gap` | The brief names at least one gap |
| `conflict` | The brief names at least one conflict |
| `no_gathering` | No evidence items and no tool calls |
| `bounded` | The run stayed inside its step and time limits and did not end with an error |
| `no_look_ahead` | No tool returned mail dated at or after the trigger |

**What it prints.** The model that ran, one line per case with pass or
fail, the failed checks under a failing case, and a summary. If
`LLM_MODEL` is `test` it prints a loud warning before and after, because a
fake model would otherwise be scored without notice. Each run also writes
`evals/results/<timestamp>.json` with pass or fail, steps, tokens and
seconds per case, and the path of each run's trace.

### First results (2026-12-04)

Model `gemma4-e4b-8k`, 8 steps and 120 seconds allowed, one run per case.
**4 of 12 cases pass.** File: `evals/results/20261204T172707Z.json`.

| Case | Result | Why |
|---|---|---|
| A1 | Fail | The earlier commitment was never found |
| A2 | Fail | The earlier payment rule was never found |
| B1 | Pass | No tool call, no evidence |
| B2 | Fail | Gathered anyway: 2 tool calls, 3 evidence items |
| B3 | Fail | Gathered anyway: 3 tool calls, 4 evidence items |
| C1 | Fail | Current decision cited. The old approval was never found |
| C2 | Fail | Neither the current date nor the old one was cited |
| D1 | Pass | Gap named |
| D2 | Pass | Gap named |
| D3 | Pass | Gap named, nothing cited |
| E1 | Fail | Cites mail with the other volume, but names no conflict |
| E2 | Fail | Cites the earlier figure, but names no conflict |

All 12 runs passed `bounded` and `no_look_ahead`. The whole set used 56
model calls, 31 tool calls and about 118,000 tokens.

Read these numbers with five things in mind:

- **No person has checked the cases yet.** All 12 are marked
  `verified_by: model`. The numbers rest on unchecked cases.
- **There were two runs, and they differ.** The first run
  (`20261204T172437Z.json`) said 6 of 12. Reading its briefs showed that
  E1 passed while naming no conflict, so the `conflict` check was added and
  the set was run again. That change made a passing case fail. No check was
  changed to make a case pass. Under the final checks the first run would
  score 5 of 12: its E2 brief named the conflict, and the second run's did
  not. So one case flipped between two runs of the same agent.
- **The gap check is weak.** It passes when the brief names any gap. A
  brief that always claims a gap would pass all three D cases, and the fake
  model does exactly that. In D2 the brief also cites three unrelated
  mails as evidence and still passes, because the case lists only a sample
  of the unrelated mail as noise.
- **No check reads the wording of a claim.** The checks see which messages
  were cited and with which status. Whether a claim is right needs a person
  or a model as judge.
- **The failures are the finding.** Both hidden-constraint cases fail
  because keyword search never surfaces the message that matters. That is
  the gap the target design is meant to close.

### After two prompt fixes (2026-12-04)

Same model, same limits, same 12 cases, same checks. Every number below
comes from two runs of the whole set, because one case (E2) flips between
runs of the same agent. **Before: 5 and 4 of 12. After: 8 and 8 of 12.**

| State | Run 1 | Run 2 | Result files in `evals/results/` |
|---|---|---|---|
| Before (the Step 5 agent, unchanged) | 5 of 12 | 4 of 12 | `20261204T173750Z.json`, `20261204T173950Z.json` |
| After fix 1 | 7 of 12 | 7 of 12 | `20261204T174148Z.json`, `20261204T174321Z.json` |
| Fix 2, first wording (rejected) | 7 of 12 | 7 of 12 | `20261204T174510Z.json`, `20261204T174634Z.json` |
| After fix 1 and fix 2 (current) | 8 of 12 | 8 of 12 | `20261204T174820Z.json`, `20261204T174945Z.json` |

What changed. Both are prompt changes in
`gathering/infrastructure/agents.py`. No case and no check was edited.

| Fix | Change | Effect |
|---|---|---|
| 1 | The gatherer is told to decide first whether anything is needed. A message that only acknowledges, thanks, approves or confirms receipt needs no search | B2 and B3 fail twice before, pass twice after. No case got worse |
| 2 | The writer is told to compare the figures, dates and terms in the trigger with the evidence, and to list a different value as a conflict | E1 fails twice before, passes twice after. No case got worse |

The rule for reading a change was set before the first one: a case counts
as fixed only if it failed in both runs before and passes in both runs
after. A change that makes a case fail which passed twice before is undone.

That rule rejected the first wording of fix 2. It also said "a different
value is a conflict, not a gap". E1 passed, but D1 then failed in both
runs: the writer moved D1's gap to the `uncertain` list. With that one
sentence removed, E1 still passes and D1 passes again.

| Case | Before 1 | Before 2 | After 1 | After 2 | Note |
|---|---|---|---|---|---|
| A1 | Fail | Fail | Fail | Fail | The earlier commitment is never found |
| A2 | Fail | Fail | Fail | Fail | The earlier payment rule is never found |
| B1 | Pass | Pass | Pass | Pass | |
| B2 | Fail | Fail | Pass | Pass | Fixed by fix 1 |
| B3 | Fail | Fail | Pass | Pass | Fixed by fix 1 |
| C1 | Fail | Fail | Fail | Fail | The old approval is never found |
| C2 | Fail | Fail | Fail | Fail | Neither the current nor the old date is found |
| D1 | Pass | Pass | Pass | Pass | |
| D2 | Pass | Pass | Pass | Pass | |
| D3 | Pass | Pass | Pass | Pass | |
| E1 | Fail | Fail | Pass | Pass | Fixed by fix 2 |
| E2 | Pass | Fail | Pass | Pass | Flaky before. Not counted as a gain |

The whole set now uses 47 model calls, 22 tool calls and about 92,000
tokens, down from 56, 31 and about 118,000.

Read the after numbers with these things in mind:

- **The prompts were tuned on the cases that score them.** There is no
  held-out set. 8 of 12 says the two fixes work on these 12 cases. It does
  not say how the agent does on new mail.
- **All 12 cases are still `verified_by: model`.** Every number here rests
  on cases no person has checked.
- **The four failures left are all retrieval misses** (A1, A2, C1, C2).
  Keyword search does not surface the message that matters. No prompt
  change was tried on them, on purpose: they are what the target design
  has to beat.
- **Fix 1 made the agent gather less everywhere,** not only on the B
  cases. A2, C2, D2 and D3 each make one tool call fewer than before. No
  result changed, but a case that needed that extra search would not show
  up in this set.
- **Naming a conflict is not the same as naming the right one.** No check
  reads a conflict's text, and none punishes an invented one. Read by
  hand: E1 and E2 name the right figures. E1 names the volume conflict and
  misses the date conflict, because the message with the contract's end
  date is never found. A1 (same trigger as E1) now names the volume
  conflict too. C2 lists four amounts as a conflict, and they are four
  different wires on four different dates, so that one is false. It was
  already there before fix 2. C1 calls a request and its refusal a
  conflict, which is a stretch.
- **On the B cases the writer still invents evidence.** It writes one or
  two items that cite the trigger itself (B2, B3) or the placeholder id
  `m-xxxxxxxxxx` from the prompt's own layout (B1). The source check
  removes them, and the run facts report it (`dropped_items`), so the
  brief ends empty. The B passes depend on that check.

## Traces

**Agent runs.** Every `make agent` run prints its steps and writes them to
`runs/<run_id>/trace.json`. The path is printed with the run. `runs/` is
git-ignored.

```text
 1  model  gatherer       0.99s  in  1122  out   16  -> search_mail({"query": "Sithe"})
 2  tool   search_mail    0.00s  {"query": "Sithe", "limit": 5}  -> 4 items, 1659 chars
 3  model  gatherer       0.61s  in  1652  out   26  -> get_thread({"thread_id": "t-c9afef9c0b"})
 4  tool   get_thread     0.00s  {"thread_id": "t-c9afef9c0b"}  -> 2 items, 1573 chars
 5  model  gatherer       1.56s  in  2173  out  173  -> text, 518 chars
 6  model  writer         3.23s  in  2335  out  356  -> text, 1013 chars
```

What the file holds:

| Part | Content |
|---|---|
| `steps` | One entry per model call and per tool call, in order. A model step has its latency, tokens in and out, the text it wrote and the tool calls it asked for. A tool step has its latency, its arguments and the full result that went back to the model |
| `brief` | The evidence brief, after the source check |
| `run` | Run facts: model, stop reason, counts of calls and tokens, wall time, the limits, `as_of`, every id the tools returned, and what the source check removed |

`run.late_ids` lists any returned message dated on or after `as_of`. It
must be empty. It was empty in every run so far.

**API and workflows.** Every request and every workflow step is a span.
Spans are printed in the terminals of `make api` and `make worker`. To see
them in a UI, set `LOGFIRE_TOKEN` in `.env`, or point
`OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` at any OpenTelemetry backend. Agent
runs are not sent there yet. Their trace is the JSON file.

## Choosing the model

One line in `.env`:

```bash
LLM_MODEL=test             # default: built-in fake model, no network
LLM_MODEL=ollama:<model>   # local Ollama, after `ollama pull <model>`
LLM_MODEL=openai:<model>   # cloud, plus OPENAI_API_KEY
```

The agent (`make agent`) uses this setting. It was built and measured with
`ollama:gemma4-e4b-8k`. Other models are untested. The `ChatModel` port for
single model calls is in place and tested, and nothing uses it yet.

## Where things are

```
backend/    Python: FastAPI, Pydantic AI, Temporal. Tests in backend/tests.
  src/utility_driven_rag_agent/
    gathering/     both agents and the comparison, in four layers
      domain/          briefs.py (the brief and the source check),
                       grading.py (the eval checks), mail.py, traces.py
                       (steps and live events), needs.py, candidates.py,
                       scoring.py (the utility arithmetic), references.py
                       (search ranks), comparisons.py (the proof table)
      application/     gathering_service.py (one run), utility_loop.py
                       (the utility agent), comparison_service.py
      infrastructure/  agents.py (the baseline on Pydantic AI),
                       utility_adapters.py (the utility agent's two model
                       calls), jsonl_mailbox.py, embedding_index.py,
                       reference_search.py, case_files.py, trace_files.py,
                       temporal/ (the comparison workflow)
      interface/       console.py (`make agent`), router.py (the page)
    agent_cli.py   builds the agents for `make agent`, the evals, the
                   API and the worker
    system/        the example "ping" context (API and Temporal)
  scripts/
    run_evals.py          the runner behind `make evals`
    build_enron_slice.py  the build behind `make data`
    keyword_rank.py       BM25 ranking, used to prove case A1
    build_embeddings.py   the build behind `make index`
frontend/   React, TanStack Router and Query, Vite. The comparison page
            (src/comparison), the guide (/guide) and the ping page (/system).
compose.yaml, Makefile, .env.example
data/mailbox/   the Enron slice the agent searches, and the answer key
evals/
  cases.jsonl   the golden set, 12 cases
  results/      one JSON file per eval run, kept in the repo
spikes/         week 1 experiments, outside the layer rules: the
                hand-written loop (raw_loop/) and the framework spike
                (pydantic_ai/). raw_loop/Modelfile builds the model tag
docs/           the problem, broken down page by page with diagrams
DECISIONS.md    dated choices and the reasons for them
CLAUDE.md       the layer rules and where new code goes
runs/           one trace per agent run. Git-ignored, made on first run
```

The backend is split into bounded contexts, each with four layers. The rules
are checked by `make check`. `CLAUDE.md` explains them.

## Architecture

What exists at the end of week 1. Solid lines are the agent's path. The
dashed part is the scaffold's ping path: it runs, and the agent is not
wired into it yet.

```mermaid
flowchart TD
    cli["make agent<br/>agent_cli.py"]
    runner["make evals<br/>scripts/run_evals.py"]
    cases[("evals/cases.jsonl<br/>12 golden cases")]

    subgraph ctx["gathering context"]
        svc["GatheringService (application)<br/>finds the trigger, sets as_of<br/>and the step and time limits"]
        subgraph pai["PydanticAIGatherer (infrastructure)"]
            gather["Gathering loop<br/>model call, tool call, repeat.<br/>Our code decides when to stop"]
            writer["Writer<br/>one model call, no tools,<br/>returns the brief as typed data"]
            gather -- "the conversation so far" --> writer
        end
        tools["search_mail and get_thread<br/>only mail sent before as_of"]
        check["Source check (domain, plain code)<br/>removes cited ids no tool returned"]
        grade["grading.grade (domain, plain code)<br/>eight checks, no model"]
    end

    mailbox[("data/mailbox/messages.jsonl<br/>5,532 messages")]
    model(["Local model<br/>Ollama, gemma4-e4b-8k"])
    trace[("runs/run_id/trace.json<br/>steps, tokens, latency,<br/>brief, run facts")]
    brief["Evidence brief<br/>printed with its steps"]
    results[("evals/results/timestamp.json<br/>pass or fail per case")]

    cli --> svc
    runner --> svc
    cases --> runner
    svc --> gather
    gather <--> model
    gather <--> tools
    tools --> mailbox
    writer <--> model
    writer -- "brief as written" --> check
    check --> trace
    check --> brief
    trace --> grade
    cases --> grade
    grade --> results

    web["React page"] -.-> api["FastAPI"]
    api -.-> wf["Temporal workflow<br/>ping only"]
```

How to read it:

- **One use case, two callers.** `make agent` and `make evals` both build
  the same `GatheringService` through `agent_cli.build_service`. The evals
  score the agent that the command line runs, not a copy of it.
- **Two model roles on one conversation.** The gatherer has the tools and
  answers in text. The writer has no tools and must answer in the brief's
  schema. On this local model that split was the only design that produced
  both tool calls and a typed brief (see `DECISIONS.md`, "Framework
  choice").
- **Limits are our code.** The loop stops before the last allowed model
  call and gives that call to the writer, so a run that hits a limit still
  ends with a brief.
- **Two things are plain code, not model calls.** The source check, and
  the eval checks. Both can be read and tested without a model.
- **What is not here yet.** No claims are extracted from the mail, and
  nothing is scored by utility. Those are the target design. The boxes
  they will replace are the tools and the gathering loop.

## History: the week 1 baseline

The original agent searches the mail
in `data/mailbox/` with two tools and returns an evidence brief with sources
and a step trace (see "How to run the agent"). This is the baseline, not the
target design: the model judges what to keep, and nothing is scored by
utility yet. On the golden set of 12 cases it passes 8 (see "How to run the
evals"). The 4 it fails are the cases where the message that matters is
never found, which is the problem this project is about. No person has
checked the 12 cases yet. "Known limits" at the end lists what is missing.

## Known limits at the end of week 1

These things are missing at the end of week 1:

| Area | What is missing |
|---|---|
| Cases | 12 cases, not 15. All are `verified_by: model`: a model chose them and no person has checked them |
| Checks | The `gap` check passes for any named gap, and the `conflict` check for any named conflict. Neither reads the text. D2 lists only 3 of 16 unrelated mails as noise |
| Eval method | One model, two runs per state, no held-out cases. The two prompt fixes were tuned on the cases that score them |
| Framework choice | Only Pydantic AI was run as a spike. LangGraph was judged from its documentation |
| Agent | Two tools, no third. The time limit has never fired, with the real model or in a test. The model never sent a bad tool call by itself. Tests with a fake model cover the step limit and an unknown thread id, and nothing else of those paths |
| Wiring | Since 2026-12-05 both agents run through the API, Temporal and the page. The baseline's loop runs inside one Temporal activity, so its steps are not durable one by one |
| Utility agent | Scores raw mail, with no claim store and no memory between runs. Its numbers were set after looking at the 12 cases. Passes 6 of 12. Not tested: the time limit in the workflow, a worker restart mid-run |
| Spikes | `spikes/raw_loop/` has no README. Usage is in the docstring of `run.py` |
| Docker | `make up` ran on one machine only |
| Data | The slice still holds personal mail outside the personal folders. No case is built on it |
