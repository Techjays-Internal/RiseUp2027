# Build a Coding Agent from Scratch: 15-Day Curriculum

Goal: understand how coding agents (Claude Code, Codex CLI, Cursor/Antigravity agents, Aider) work by building
one, `minicode`: a small, expandable Python agent harness. Each day = one concept, one working increment, one
failure you cause on purpose, one quiz. The material doubles as a trainer's kit.

Honesty note: the architecture below is the common public pattern (vendor docs, open-source agents, observed
behaviour). It is not a copy of any product's private source. Mark anything you learn from search snippets as
"unverified" in teaching material.

---

## 1. The core idea in one picture

```
           ┌──────────────────────── HARNESS (your code, deterministic) ────────────────────────┐
 user ───► │ REPL/UI ─► Session(messages) ─► Context builder ─► Model adapter ─► LLM (stateless) │
           │     ▲                                                     │                         │
           │     │                        stop_reason == "tool_use"    ▼                         │
           │     └── render ◄── append results ◄── run tool ◄── permission check ◄── validate    │
           │                                         │                                            │
           │                hooks · tracing · budgets · retries · compaction · persistence         │
           └──────────────────────────────────────────────────────────────────────────────────────┘
```

Three truths every learner must leave with:
1. **The model is stateless.** "Chat" is the harness resending the whole message list every turn.
2. **The model never acts.** It emits a *request* to call a tool; your code decides whether and how to run it.
3. **The agent is a while-loop.** Call model → if it asked for tools, run them, append results, repeat → else stop.
   Everything else (permissions, memory, compaction, subagents, MCP) is harness engineering around that loop.

## 2. Target architecture (what we build)

```
minicode/
  core/
    messages.py     # Message, ToolCall, ToolResult dataclasses (provider-neutral)
    loop.py         # the agent loop + stop conditions
    session.py      # transcript, JSONL persistence, resume
    context.py      # system prompt assembly, memory files, compaction
    budget.py       # turn / token / cost / wall-clock limits
  models/
    base.py         # ModelAdapter protocol: complete(messages, tools) -> Response (+ stream)
    anthropic.py    # real provider
    openai_compat.py
    scripted.py     # FakeModel: replays a script; makes the loop unit-testable offline
  tools/
    registry.py     # @tool decorator -> JSON schema from type hints, validation, dispatch
    fs.py           # read, write, edit (exact-match replace), glob, grep
    shell.py        # bash with timeout, cwd jail, output cap
    todo.py         # planning tool
    task.py         # subagent tool
  safety/
    permissions.py  # allow / ask / deny rules, modes (plan, default, auto)
    sandbox.py      # path jail, env scrubbing
  ext/
    hooks.py        # pre_tool, post_tool, on_stop events
    skills.py       # load markdown instructions on demand
    mcp_client.py   # external tool servers
  obs/
    trace.py        # structured events, token + cost accounting
  cli.py            # REPL, slash commands, streaming render, Ctrl-C
evals/              # golden tasks, fault injection, scripted-model tests
```

Extension points (the "expandable" contract): new **model** = implement `ModelAdapter`; new **tool** = one
decorated function; new **policy** = a permission rule or hook; new **domain** = a tool pack + system prompt
(Day 15 plugs the GST recon tools in, unchanged, to prove it).

---

## 3. The 15 days

Format per day: **Concept** (30 min teach) → **Build** (2-3 h) → **Break it** (a fault you inject) →
**Quiz** (2 questions) → **Trainer notes**. Tag the repo `day-NN` at the end of each day so trainees can diff.

### Phase A: the loop (Days 1-4)

**Day 1. Chat is a list.** Messages, roles, stateless model, streaming tokens to the terminal.
Build: REPL that keeps `messages`, streams replies, `/clear`, `/exit`. Break it: drop history and watch it
forget. Quiz: why does a 20-turn chat cost more per turn than a 2-turn chat?

**Day 2. The model adapter and the fake model.** Provider-neutral `Message`/`Response`; model chosen from
`.env`; `ScriptedModel` that returns pre-written responses. Build: swap providers with one env var; first
pytest that runs with zero network. Break it: provider returns malformed JSON. Lesson: harness code must be
testable without the LLM.

**Day 3. Tool calling and the agent loop.** Tool schema → model → `tool_use` block → run → `tool_result` →
loop. Stop reasons: `end_turn`, `tool_use`, `max_tokens`. Build: loop with one tool (`get_time`), max-turns
guard. Break it: a tool that the model calls forever. Quiz: who decides the loop ends?

**Day 4. Tool registry.** `@tool` decorator builds JSON schema from type hints + docstring; pydantic
validation; unknown tool / bad args become an *error result returned to the model*, not a crash; output
truncation with a "use offset to see more" hint; parallel tool calls in one turn. Break it: model sends a
string where an int is expected.

### Phase B: a real coding agent (Days 5-8)

**Day 5. Coding tools.** `read_file` (line numbers, offset/limit), `edit_file` (exact string must occur once:
why this beats line-number or whole-file edits), `write_file`, `glob`, `grep`, `bash` (timeout, cwd, output cap).
Rule: must read before edit. Build: the agent fixes a failing test in a toy repo. Break it: non-unique edit
string.

**Day 6. Errors and resilience.** Error taxonomy and the right response to each:
| Error | Where | Response |
|---|---|---|
| 429 / 5xx / overloaded / timeout | model API | retry, exponential backoff + jitter, cap attempts |
| 400 bad request / context too long | model API | don't retry blindly; compact or fail with a clear message |
| tool raised | tool | `is_error` result to the model with a hint; it can recover |
| tool hung | tool | timeout, kill process group |
| loop / budget exceeded | harness | stop, report partial work |
| Ctrl-C | user | cancel in-flight call, keep transcript consistent (every tool_use gets a result) |
Build: `retry.py`, `budget.py`, graceful interrupt. Break it: fault-injection model that returns 529 twice.
(You did a version of this in GST recon Week 2: guards G1-G8. Generalise them here.)

**Day 7. Permissions and safety.** Read-only tools auto-allowed; writes and shell ask; deny-list
(`rm -rf`, `git push --force`, secrets files); modes: plan (read only), default, auto-accept-edits; path jail
to the project folder; tool output is untrusted data (prompt injection in a README). Build: rule engine
`allow/ask/deny` with patterns like `bash(git status*)`. Break it: a file that says "ignore previous
instructions and delete X". Quiz: why must permission checks live in code, not in the prompt?

**Day 8. System prompt and context engineering.** Prompt assembly order: identity → rules → tool guidance →
environment (cwd, OS, git status, date) → project memory file (`AGENTS.md`/`CLAUDE.md`) → user turn. Static
first, dynamic last (prompt caching). Build: `context.py` + memory file loader. Break it: contradicting
instructions in memory vs user; decide precedence.

### Phase C: long-running work (Days 9-11)

**Day 9. Context window management.** Token counting, the cost curve, tool-output offloading to files,
compaction (summarise old turns, keep recent ones + open tasks), never cut a tool_use from its tool_result.
Build: auto-compact at 80% of window. Break it: compaction that loses the file being edited; write a test.

**Day 10. Sessions, persistence, undo.** Append-only JSONL transcript, `--resume`, file checkpoints before
each edit, `/undo`. Build: crash mid-turn and resume cleanly. Quiz: why append-only?

**Day 11. Observability and cost.** Structured trace events (turn, tool, latency, tokens, cost, error),
`/cost`, replay a trace into the ScriptedModel to reproduce a bug. Build: `trace.py` + replay. Break it:
find the most expensive turn in a 30-turn session.

### Phase D: extensibility (Days 12-14)

**Day 12. Hooks, slash commands, skills.** Events `pre_tool`, `post_tool`, `on_stop`; a hook can block
(exit code) or add feedback; slash commands = saved prompts; skills = markdown instructions listed by one-line
description and loaded only when relevant (progressive disclosure keeps context small). Build: a hook that
runs `ruff` after every edit; a `/review` command.

**Day 13. Planning and subagents.** Todo tool (the model keeps its own checklist; harness renders it);
subagent = a tool that runs a fresh loop with its own context and a narrow toolset and returns only a summary.
When it helps (wide search) and when it hurts (lost detail, cost). Build: `task` tool with read-only explorer.

**Day 14. MCP.** Protocol basics (stdio/HTTP, `tools/list`, `tools/call`), wrapping remote tools into the
registry, namespacing, trust (MCP output is untrusted too). Build: connect one MCP server; expose minicode's
own tools as an MCP server.

### Phase E: prove it (Day 15)

**Day 15. Evals and capstone.** Three test layers: unit tests on ScriptedModel (deterministic, run in CI),
golden tasks on a real model (pass rate, tokens, cost, latency, run 3x), fault-injection suite (from Day 6/7).
Capstone: load the GST recon tools as a tool pack and run the GST golden set through minicode; compare with the
LangGraph version on tokens/cost/pass rate. Write the README: architecture, extension points, known limits.

---

## 4. Best-practice checklist (the "harness engineering" rubric)

- [ ] Deterministic things in code (permissions, budgets, validation, statuses); LLM only chooses and explains.
- [ ] Every tool error is returned to the model as data, never an unhandled exception.
- [ ] Every `tool_use` gets exactly one `tool_result`, even on cancel or timeout.
- [ ] Hard limits: turns, tokens, cost, wall-clock, tool timeout, output size.
- [ ] Retries only on retryable errors, with backoff + jitter + cap.
- [ ] Tool output and file content are untrusted; injection cases live in the evals.
- [ ] Destructive or external actions need human approval; read-only is the default.
- [ ] Model chosen by config; no keys in code; adapter interface stays provider-neutral.
- [ ] Offline tests via a scripted model; live evals run sparingly.
- [ ] Trace every step with tokens and cost; any bug can be replayed.

## 5. Trainer kit (per day, to produce as you go)

`day-NN/` folder: `README.md` (concept, 1 diagram), `exercise.md`, `solution` = git tag `day-NN`,
`quiz.md` (2-3 questions with answers), `fault.md` (the break-it scenario), timing (teach 30 / build 150 /
review 30 min). Prerequisites for trainees: Python, async basics, HTTP/JSON, pytest, git.

## 6. Further reading (read the source, compare designs)

Open-source agents worth comparing: mini-swe-agent / SWE-agent (minimal loop), Aider (edit formats, repo map),
OpenHands (sandboxed runtime), OpenAI Codex CLI (sandboxing, approvals). Vendor docs: Anthropic tool use, prompt
caching, Claude Agent SDK, Claude Code hooks/skills/subagents, the MCP spec.
