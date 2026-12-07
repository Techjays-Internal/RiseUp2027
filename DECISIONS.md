# Decisions

Dated log of the main choices in this project and the reasons for them.

## 2026-12-01: Problem is staffing questions, framed around the hard cases

**Choice:** Build an agent that answers staffing questions for a delivery manager, built around questions like "Replace Vikram on Project X, he leaves on 20 Dec".

**Why:** Simple lookups ("Who knows React?") are a single query and do not need an agent. Replacing someone, staffing a whole team or handling "nobody fits" need several lookups whose order depends on what each one returns. That is where an LLM deciding the next step adds value over a fixed script.

## 2026-12-01: Synthetic data only

**Choice:** 15 made-up people and 4 made-up projects in `data/`, shaped so the README examples play out (nobody with Node.js fully free on 20 Dec, two people 50% free, one person fully free from 3 Jan).

**Why:** The submission repo is public and the bootcamp rule is no real or customer data. Shaping the data around known cases also means the right answer is known, which makes evaluation possible.

## 2026-12-04: Hand-written loop, no framework (yet)

**Choice:** Write the agent loop by hand (`src/agent.mjs`, about 150 lines) instead of using LangGraph, CrewAI, Mastra or similar.

**Why:** To see what a framework actually does before picking one. The playbook asks for a raw loop first.

**Options considered:** LangGraph, Mastra, OpenAI Agents SDK. Not chosen this week: the goal was to understand the loop first. A framework comparison is planned for next.

## 2026-12-04: Claude Code CLI as the model, JSON replies instead of native tool calling

**Choice:** Call the Claude Code CLI in headless mode (`claude -p`) for each step. Claude is told to reply with one JSON object: either `{"tool": ..., "args": ...}` or `{"final": ...}`. The loop parses that JSON.

**Why:** It runs on the existing Claude subscription with no API key to manage. The CLI does not expose the API's native tool calling, so the loop asks for JSON and parses it. Built-in CLI tools are switched off (`--tools ""`) so Claude can only use our tools.

**Trade-off:** Each step starts a new CLI process, about 16 seconds per step. A run of "Replace Vikram" took about 108 seconds. Calling the API directly would be much faster.

## 2026-12-04: Two tools, plain functions

**Choice:** `get_person(name)` and `find_people(skill, free_percent, date)`. Pure functions over the JSON data, with input checks (date format, percent range) that return clear errors.

**Why:** Small tool set, so the model's choices are easy to follow in the trace. Errors are returned to the model as data, not thrown as crashes, so it can correct itself.

## 2026-12-04: Guardrails in the loop

**Choice:** A 6-step limit. Replies that are not valid JSON, unknown tool names and tool errors are all sent back to the model instead of crashing the run. Every run writes a trace (decision, tool, args, result, latency, tokens, cost) to `traces/`.

**Why:** Stop runaway loops, keep runs observable, and give the model a chance to recover from its own mistakes.

## 2026-12-04: First run finding

On "Replace Vikram", the agent correctly found nobody fully free and switched to people 50% free (Priya, Karthik). It then spent two steps on details, hit the 6-step limit and answered without checking who becomes free soon. It missed Arun, who is free from 3 Jan. It did not invent anything, and it said what it had not checked.

**Planned fix:** Change `find_people` to also return when each person becomes fully free, so "free now" and "free soon" come back in one call. A better tool should be more reliable than a stricter prompt. Re-run and compare before and after.

## 2026-12-04: First eval run, 8/10, and a leak found

**Result:** 8 of 10 cases passed (`evals/golden.json`, code-based checks on the answer and the tools used).

- `replace-vikram` failed: it missed Arun (free from 3 Jan) again. This is the known gap above; the tool fix is planned.
- `meena-move` failed, and it exposed a real bug. The headless Claude CLI was also loading the MCP servers configured on this machine, so the agent tried to call a real capacity tool instead of our synthetic-data tools. Permission blocked it, so no real data was read.

**Fix:** Pass `--strict-mcp-config` so the CLI loads no MCP servers. The agent can now only see the tools this project defines. `meena-move` passes after the fix.

**Side effect:** Cost per case dropped about 10× (about $0.23 to $0.02), because the MCP tool descriptions were no longer sent on every call.

**Lesson:** "Only our tools" has to be enforced by the harness, not assumed. The eval set caught a problem that a single manual run did not.

## Reflection: what was tedious to hand-roll

- Getting the model to reply in a strict format, and recovering when it does not.
- Keeping and resending the history on every step (the CLI is stateless).
- Writing the trace and totals by hand.
- Choosing the step limit: too low cuts answers short, too high is slow and costly.

These are exactly the parts a framework would handle, which is what to compare next.

## 2026-12-11: Better tools beat a stricter prompt (Week 1 failures fixed)

**Choice:** `find_people` now returns two lists: `free_on_date` and `free_later` (with the date each person becomes free enough). New `list_skills` tool. An unknown skill (like "QA") returns the real skill list instead of an empty result.

**Why:** Week 1's "Replace Vikram" missed Arun because "who is free soon" needed extra searches the agent ran out of steps for. Now the tool does that date logic in code, in one call. Exact logic (dates, percentages) belongs in tools, not in the model.

**Result:** "Replace Vikram" on the hand-written loop went from 6 steps, ~108 s, Arun missed, to 3 steps, 27 s, Arun found.

**Also:** the hand-written loop now forces a final answer on its last step (and refuses a tool call there), so it can no longer end with no answer.

## 2026-12-11: Framework choice: Claude Agent SDK

**Needs (from the Week 1 tedium notes):** native tool calling instead of parsing JSON from text; no new process per step (each step cost ~16 s); built-in turn limit and cost tracking; a clean place to put guardrails before a risky action; must run on the existing Claude subscription (no paid API key without approval).

**Shortlist:**

| Framework | Fit | Verdict |
|---|---|---|
| Claude Agent SDK (TypeScript) | Native tool calling over in-process MCP tools, hooks before/after every tool call, `maxTurns`, `maxBudgetUsd`, cost and tokens on every result. Runs on the logged-in Claude Code, so no API key. | **Spiked, chosen** |
| LangGraph.js | Explicit graph (nodes + edges), good for fixed workflows and human-in-the-loop interrupts. Needs an API-style model endpoint; reached through SubAPI (see below). | **Spiked** (`src/agent-langgraph.mjs`) |
| OpenAI Agents SDK | Simple agent + tools + guardrails, good speed/cost in other demos. Could also run via SubAPI. | Not spiked: two spikes was the playbook's ask, and time |

**Spikes:** rebuilt the same agent twice, on the Agent SDK (`src/agent-sdk.mjs`) and on LangGraph.js (`src/agent-langgraph.mjs`), with the same tools, data and system prompt, and ran all three (with the Week 1 loop) on the same 15 golden cases. Results are in the README comparison table.

**Trade-offs we accept:** the SDK is the Claude Code harness, so it brings things we must switch off (built-in tools, the machine's settings and MCP servers, see the date finding below). It is Claude-only, so a model swap to another vendor would mean a rewrite of the loop (not the tools).

## 2026-12-11: Context finding: the framework leaked the real date

On the first Agent SDK eval run, one answer said "the system context also mentions 2026-12-11", while evals fix today to 2026-12-04. The framework adds the machine's current date to the context. **Fix:** the system prompt pins our date as the only "today". Re-run: no leak. Same lesson as Week 1's MCP leak: anything the harness does not control, the framework may add.

**Context controls in place:** no built-in tools (`tools: []`), only our 4 tools allowed, `strictMcpConfig` (no machine MCP servers), `settingSources: []` (no ~/.claude settings or CLAUDE.md), a fresh session each run (`persistSession: false`), a pinned date.

## 2026-12-11: Guardrail on the one action that changes things

**Choice:** a `book_person` tool, guarded by a `PreToolUse` hook. The hook first checks hard rules in code (person and project exist, not past their leaving date, never over 100% on any day), then asks the manager "Approve booking? [y/N]" in the terminal. With nobody at the terminal (evals, CI), it always refuses.

**Why:** reads are safe to automate; a write that changes someone's project is not. The model can propose, only a person can approve, and the rules can't be argued with because they are code, not prompt.

**Seen in evals:** the model usually catches leaving dates and overbooking itself and doesn't even try. The code rules are the backstop for when it doesn't.

## 2026-12-11: Memory and feedback

- **Memory:** approved bookings are saved to `memory/bookings.json`, and availability checks read them, so a booking made in one run is respected in the next. Evals use a throwaway file so every case starts from the same data.
- **Feedback (runtime):** after every answer, the harness checks that every person named came back from a tool. If not, it adds a visible warning to the answer and marks the trace. The eval runner applies the same grounding check to every case.

## 2026-12-11: Eval fixes: three false failures

After `find_people` started returning "free later" people, three cases failed with "answer mentions Divya but should not". Reading the answers: all three were right ("Divya is booked until April"). The check, not the agent, was wrong. Replaced "must not mention" with "the person recommended first must be X". Lesson: read the failing answers before changing the agent.

## 2026-12-11: LangGraph spike through SubAPI

**How:** LangGraph needs an OpenAI/Anthropic-style API. We have no approved key, so it talks to Arjun's SubAPI gateway (`http://127.0.0.1:8787/v1`), which turns each call into a `claude -p` run on the logged-in Claude Code. Set up on Windows with a one-off Node 22 (`npx node@22`, SubAPI needs 22; the project stays on 20) and `SUBAPI_CLAUDE_BIN` pointing at the native `claude.exe`. `npm run doctor` passed for Claude.

**Built as an explicit graph**, not the prebuilt agent: an `agent` node (the model), a `tools` node, a conditional edge (tool calls → tools, else → end), and a last-step rule in the agent node (no tools on the last step, so it must answer). That is the same harness logic as the other two agents, written the LangGraph way.

**First run (Replace Vikram):** correct, found Arun, 27.6 s, ~19.5k input tokens. The Agent SDK did the same in ~7 s with ~7.4k tokens.

**Why it is slower and heavier:** not LangGraph itself. Every model call goes through SubAPI, which starts a fresh CLI process, resends the whole history, and emulates tool calling with a JSON envelope. Same cost as the Week 1 loop. The lesson: how the agent reaches the model matters more than which framework runs the loop.

**Why the Agent SDK stays the choice:** same accuracy, ~5× faster, a third of the tokens, and hooks for the approval guardrail. LangGraph's strength (explicit graphs, interrupts for human approval) would matter with a real API key and a more fixed workflow; we would revisit it for a model swap in Week 3.

**Caveat:** SubAPI is a development gateway on a personal subscription, provided by the bootcamp POC. Production would use an API key.

## 2026-12-11: A web UI for the demo

**Choice:** a small local page (`npm run ui`, `src/server.mjs` + `ui/index.html`, no new packages) over the same Agent SDK agent. The agent emits events (tool call, tool result, blocked, approval needed, done) and takes its approval from a function, so the same guardrail asks in the terminal (y/N), in the browser (Approve / Reject), or refuses when nobody is there (evals).

**Why:** the harness is the point of Week 2, and it is easier to see than to read: the live trace shows observability, the approval card shows the guardrail, the memory table shows memory. Mocked first in the Techjays design system, then built to match.

**Checked:** approve saves the booking and a follow-up question no longer offers Arun; reject saves nothing; evals still pass.

## 2026-12-11: The agent asks the manager back

**Choice:** a fifth tool, `ask_manager(question, options)`. The agent calls it when the request is too vague to look anything up (no role, a project it can't find), or when the manager asked it to book and there is a real choice between people or dates. The answer comes from the terminal, the web UI (option buttons or free text), or a script in the evals.

**Why:** a manager's request is often half a request ("find someone for Project Q"). Before, the agent could only answer "Project Q doesn't exist". Now it asks the one thing it needs, then does the lookup. For bookings it looks up first, then asks with real options (e.g. "Arun from 3 Jan, or Karthik at 50% now?"), so the question is a decision, not a form.

**Limits, in code:** at most 2 questions per run; a third gets "limit reached, decide yourself". If nobody answers, the tool result tells the agent not to guess a missing role or person.

**Found while testing:** the first version, with nobody answering, guessed "Node.js at 50%" for Project Q and recommended people for the guess. The old `project-q` eval caught it. It also asked a question on plain "Replace Vikram" (no booking asked), which the new `max_asks: 0` check caught. Both fixed by narrowing when to ask and by the no-answer rule above.

**Checked:** 20/20 evals, including two new cases (vague project → asks then searches; "book whoever is best" → looks up, asks, then books, still blocked without approval). In the UI, ask → answer → booking → approval → saved worked end to end.
