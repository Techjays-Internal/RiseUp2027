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
