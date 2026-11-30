# Staffing Agent

## Problem

**User:** A delivery manager or project lead at a software company.

**Task:** They ask staffing questions in plain words, like "Replace Vikram on Project X, he leaves on 20 Dec" or "Staff a new project with 2 backend and 1 QA from 1 Feb". The agent looks up people, skills and current allocations, and suggests who fits, with reasons and trade-offs.

**Done looks like:**
- Every suggested person really has the skill and is really free for the dates and percentage asked.
- The agent never invents people, skills or availability.
- When nobody fits exactly, it says so clearly and offers alternatives (partly free people, people who become free soon).

All data in this project is synthetic. No real people or customer data.

## Why an agent

A simple question like "Who knows React?" needs only one search. A real staffing question doesn't.

Example: "Replace Vikram on Project X, he leaves on 20 Dec."

1. Look up Vikram: Backend, Node.js, 100%.
2. Search for a full-time Node.js person from 20 Dec: nobody found.
3. Because nobody was found, check who is partly free: Priya 50%, Karthik 50%.
4. Check who becomes free soon: Arun, from 3 Jan.
5. Answer with options and trade-offs.

Step 3 only happens because step 2 came back empty. The agent decides its own next step based on what each search returns. A fixed script can't cover every path, and a single LLM call doesn't have the data.

## How to run

### Requirements

- Node.js 20 or newer. No npm packages are needed.
- Claude Code CLI (native install), logged in. The agent uses it as the model, so it runs on your Claude subscription and needs no API key.

### Run the agent

```bash
node src/agent.mjs "Replace Vikram on Project X, he leaves on 20 Dec."
```

Each step is printed as it happens: the model's decision, the tool it called, the result and the time taken. At the end you get the answer and totals (steps, tool calls, time, tokens, cost).

The full step-by-step trace of every run is saved to `traces/trace-<timestamp>.json` (not submitted). A sample trace of a real run is in `demo/sample-trace-replace-vikram.json`.

### Settings (optional, via environment variables)

| Variable | Default | What it does |
|---|---|---|
| `CLAUDE_MODEL` | `claude-sonnet-5-5` | Model the agent uses |
| `MAX_STEPS` | `6` | Step limit before the agent is stopped |
| `TODAY` | today's date | Date the agent treats as today |
| `CLAUDE_BIN` | `~/.local/bin/claude(.exe)` | Path to the Claude CLI |

### Run the evals

```bash
node evals/run.mjs                  # all cases
node evals/run.mjs replace-vikram   # one case
```

The cases are in `evals/golden.json` (10 cases). Each case runs the real agent and is graded with code-based checks:

- `must_mention` / `must_not_mention`: names or facts the answer must or must not contain (catches missed people and suggestions of people who are not free)
- `tools_called`: tools the agent must have used (checks the path, not only the answer)
- `max_tool_calls`: catches wasted steps, and tool use on out-of-scope questions

"Today" is fixed to 2026-12-04 during evals so results are repeatable. Results are printed as PASS/FAIL per case and saved to `evals/results/`.

## How it works

- `data/`: synthetic people and projects.
- `src/tools.mjs`: the tools. Plain functions over the data, no AI: `get_person` and `find_people`.
- `src/agent.mjs`: the agent loop (a hand-written framework). It sends the question, history and tool list to Claude. Claude replies with JSON, either a tool call or a final answer. The loop runs the tool, adds the result to the history and asks again, until there is a final answer or the step limit is hit. It also handles bad replies, unknown tools and tool errors, and writes the trace.

## Example inputs

| # | Input | Expected behaviour |
|---|---|---|
| 1 | "Replace Vikram on Project X, he leaves on 20 Dec." | Looks up Vikram's role and skills, searches for a match, and when there is no exact match offers alternatives (partly free people, people free soon) with trade-offs. |
| 2 | "Who knows React?" | One search, returns the list. No extra steps. |
| 3 | "Staff a new project: 2 backend, 1 frontend, 1 QA from 1 Feb at 100%." | Searches each role, never books the same person twice, and lists any role it could not fill. |
| 4 | "Can Meena move from Project Y to Project Z next week?" | Checks Meena's current allocation and Project Y's needs, and says what gap her move would leave on Project Y. |
| 5 | "Find someone for Project Q." (Project Q does not exist) | Says it can't find Project Q and asks which project is meant. Does not guess or invent one. |
