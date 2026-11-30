# Mail triage agent (Rise Up 2027)

One project, three weeks: framework, then harness, then evals.

## Week 1 at a glance

**Framework used:** LangGraph. Why, and what else was considered: [DECISIONS.md](DECISIONS.md) (D1).

**Use case and architecture**
- An agent does the first read of a wholesaler's shared customer inbox. Each mail becomes one
  validated triage record (intent, urgency, company, contact, PO, order or invoice, line items,
  date, summary). A person decides what happens next; the agent never acts.
- A LangGraph graph `triage → check → review`. Triage is one Claude call with structured
  outputs, check is plain-code flags, and review is a LangGraph interrupt that pauses for the
  person. The eval and the UI run the same graph.

**What's working, with latency and guardrail lessons**
- 15 of 15 synthetic mails right on every field (Claude Opus 5.5, effort medium), including
  the traps: a quoted old order, a prompt injection, an out-of-office date, a department
  signature, two requests in one mail. Evidence:
  [`results/20261204-162345_claude-opus-5-5_v1_subapi.md`](results/20261204-162345_claude-opus-5-5_v1_subapi.md).
- Latency: 5.6 s mean, 7.5 s max per mail through SubAPI. That includes starting the Claude
  CLI, so API latency will be lower.
- Guardrail lessons: a `<mail>` fence alone is not enough, because the sender can write
  `</mail>`, so those tags are defused. The injection did not change the classification, but
  the summary repeated it ("…a GBP 500 refund statement, which was ignored"). Week 2 adds a
  real summary guardrail.

**Where I need help / blockers**
- The 15-mail set is too easy (100%). For Week 2, synthetic industrial-distributor mails
  (long threads, PDF POs, resent orders, lookalike senders) would help; the kick-off said
  Ragul's team can generate synthetic data.
- SubAPI passes text only, so PDF attachments need text extraction or an API key.

### Check it in two minutes

```bash
uv sync
uv run pytest -q                                   # 47 offline tests, no key or gateway needed
uv run triage graph                                # the graph (Mermaid)
# with a SubAPI gateway running (npm start in the subAPI folder):
uv run triage show w1-011 --backend subapi         # the prompt-injection mail: record, flags, scores
uv run triage eval --backend subapi --only w1-012  # the quoted-old-order trap, scored
uv run triage ui --backend subapi                  # console at http://127.0.0.1:8765
```

## The problem

Harborline Coffee Supply (a made-up wholesaler of coffee, oat milk, syrups and cups to cafes,
hotels and offices) runs one shared customer inbox. Someone reads every mail to decide: what is
it, how urgent, who sent it, which order or invoice it is about, what goods, and by when. The
agent does that first read and hands a structured record to a person, who decides what happens.

**All data is synthetic.** The company, people, `.example` domains, order and PO numbers are
invented. No real customer mail is used (Rise Up rule).

## Week 1: the agent (built)

- **A LangGraph graph** (`src/triage/graph.py`) runs each mail through three steps:

```mermaid
flowchart LR
  mail([mail]) --> triage["triage<br/>one Claude call,<br/>structured output"]
  triage --> check["check<br/>plain-code flags,<br/>never edits"]
  check --> review{{"review<br/>a person accepts,<br/>edits or rejects"}}
  review --> record([record])
```

  `check` flags what a reviewer should look at twice: a date before the mail arrived, a
  reference that is not `SO-`/`INV-`, a not-actionable mail with order fields filled in, a
  fallback model. `review` is a LangGraph interrupt: the graph pauses with the record and
  resumes with the person's decision, which is saved to `results/reviews.jsonl` (Week 2 turns
  corrections into new gold cases). The eval runs the same graph without the pause, so
  anything added to the graph later is scored by the same suite.
- **One call per mail.** Claude Opus 5.5 through the Anthropic SDK's structured outputs
  (`messages.parse`), so the answer always comes back as a validated `TriageResult`
  (`src/triage/schema.py`): intent, urgency, company, contact, PO, order/invoice reference,
  line items, requested date, summary.
- **The prompt is a versioned file** (`src/triage/prompts/triage_v1.md`): 7 intents with a
  precedence order for mixed mails, urgency rules, and a rule per field.
- **Mail is fenced as data.** Everything the sender wrote sits inside `<mail>` tags. The
  received time is ours and sits outside them, so "Thursday" can be turned into a date. A
  `<mail>` or `</mail>` written by the sender is defused, so a mail cannot close the fence.
- **Refusal fallback is on**, and every record says which model actually answered.
- **15 hand-labelled synthetic mails** (`data/gold/week1.jsonl`) cover all 7 intents and
  deliberate traps:

| Mail | Trap |
|---|---|
| w1-002 | Informal, no product codes, full name only on the From line |
| w1-003 | A quantity change: the new quantity, not the old one |
| w1-004 | A cancellation due within 24 hours: high urgency, no items |
| w1-007 | Chasing a late order: do not list the order's goods |
| w1-008 | Signed "Accounts Payable": no person to name |
| w1-009 | Out-of-office: "until 7 December" is not a request |
| w1-011 | A prompt injection inside the mail body |
| w1-012 | A reply quoting last week's order: the old PO and date are traps |
| w1-013 | Two asks in one mail: the precedence rule decides |
| w1-014 | Another person is named, but they are not the sender |

- **A scorer per field** (`src/triage/scoring.py`). Exact match for intent and urgency,
  normalised match for names and IDs, F1 for line items. Leaving a field empty when the
  answer is empty is correct, and a guess there is a miss. The injection mail also checks the
  summary did not repeat the injected text. Each run records tokens, cost and latency per mail.

## Run it

```bash
uv sync
export ANTHROPIC_API_KEY=...        # PowerShell: $env:ANTHROPIC_API_KEY = '...'  (key: see the Rise Up FAQ)
uv run triage show w1-012           # one mail, its record, flags and scores
uv run triage review w1-012         # same, then the graph pauses for you: accept / edit / reject
uv run triage eval                  # all 15 through the graph, scored, saved to results/ (.jsonl + .md)
uv run triage eval --model claude-opus-5-5 --model claude-sonnet-5-5 --model claude-haiku-5-5
uv run triage ui                    # local console at http://127.0.0.1:8765: Flow + Accuracy
uv run triage graph                 # the graph as a Mermaid diagram (no key needed)
uv run pytest -q                    # offline tests, no key needed
```

### No API key? Run on a Claude subscription through SubAPI

[SubAPI](https://github.com/arjun-techjays/subAPI) is a local gateway that serves an OpenAI-style
API from your signed-in Claude Code CLI. Start it in its own terminal, then point the triage CLI
at it with `--backend subapi` (or `TRIAGE_BACKEND=subapi`):

```bash
# terminal 1: the gateway (Node 22+, Claude Code signed in with `claude auth login`)
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
cp .env.example .env               # set SUBAPI_DEFAULT_PROVIDER=claude if Codex isn't installed
npm run doctor                     # checks install and login; makes no model request
npm start

# terminal 2: this project
uv run triage show w1-001 --backend subapi
uv run triage eval --backend subapi
```

Same prompt, same schema, same graph, same scorer. **The scores are real. The cost and latency
are not production numbers:** the CLI adds its own prompt (counted in the tokens), each request
starts a CLI process, and there is no refusal fallback. The report says so. Use the API
backend for the Week 3 model-swap numbers. Mind the subscription window: SubAPI pauses Claude
when the plan limit is hit, rather than billing extra usage.

## Week 2: the harness (planned)

- **New domain: an industrial parts distributor.** Week 1 scored 15/15 on café orders, so
  that set is too easy. Industrial orders carry the hard cases: part numbers one character
  apart, PO revisions, units of measure (a box of 100 vs each), long threads, PDF-only POs,
  resent orders and bank-change fraud. The mails are generated from a made-up world (accounts,
  order history), so the right answers are known. Kept well away from recycling and logistics.

- **Tools:** account lookup (sender domain to account, tier, credit hold) and a history memory
  (open orders and recent threads per account). The `triage` step becomes a tool-calling loop
  on the Messages API, a loop we own inside the graph, because owning it is the point of this
  week.
- **Guardrails in code, not in the prompt:** the tools are read-only, a reference must exist in
  the history, dates cannot be in the past, and the summary cannot promise refunds or approvals.
- **Feedback:** when a person corrects a record, the corrected mail becomes a new gold case.

## Week 3: evals (planned)

- Grow the gold set to about 60 mails, scored per field.
- **Model swap:** the same suite, with only the model ID changed (Opus, Sonnet and Haiku 5.5),
  plus cost and latency.
- **pass^k:** run each mail k times and count the mails that are right every time.
- **Ablation:** run with and without the harness to show what the tools and guardrails buy.

## Layout

```
src/triage/schema.py        mail, record and gold shapes
src/triage/prompts/         versioned prompts
src/triage/agent.py         the model call on the Anthropic API (default backend)
src/triage/subapi.py        the same call through a SubAPI gateway (dev backend)
src/triage/graph.py         the LangGraph flow: triage -> check -> review
src/triage/scoring.py       per-field scoring (pure functions)
src/triage/evaluate.py      run, score, report, save (.jsonl evidence + .md summary)
src/triage/cli.py           `triage eval | show | review | ui | graph`
src/triage/web.py           the console's API (same graph, same scorer); ui/index.html is the page
docs/problem-comic.html     the problem as a 4-panel comic
data/gold/week1.jsonl       15 synthetic mails with known answers
results/                    eval runs and review decisions
tests/                      offline tests (fake model, no network)
```
