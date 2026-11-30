# Decisions

## 2026-12-04 - Project choice: personal expense tracker
Everyday use, needs real tool use (history lookup, duplicates, bills), and most checks can be done by plain code,
which will help in the Week 3 evals. Dropped an earlier LinkedIn job-bot idea: it breaks LinkedIn's rules, needs real
accounts/passwords, and cannot be run by the evaluator.

## 2026-12-04 - Synthetic data only
Fake transactions, history and bills (bootcamp rule: no real data). "Today" is fixed to 2026-12-04 so evals repeat.

## 2026-12-04 - Model: Gemini (gemini-2.5-flash)
I already have a Gemini key; flash is fast and cheap enough for many eval runs.

## 2026-12-04 - Start with a raw loop (no framework)
Hand-wrote model call -> tool call -> result -> repeat with MAX_STEPS = 12.
Tedious to hand-roll: tool schemas, passing tool results back in the right format, error handling, trace and token logging.

## 2026-12-04 - Put the maths in code, judgement in the model
Duplicates, history stats and bill dates are computed by tools (deterministic). The model only decides categories
and whether to flag, using the rules in the system prompt.

## 2026-12-04 - Safety choices
- File names restricted to the data folder (blocks ../ paths); tool errors are returned to the model.
- Transaction text is treated as data, not instructions (tested with an injection file).
- The agent has no tool to delete, pay or transfer, and says so when asked.

## 2026-12-04 - Framework choice: LangGraph (kept the raw loop as a baseline)
Options considered: (1) my raw loop on the Gemini SDK, (2) LangGraph, (3) Google ADK.
- **Raw loop:** full control and easy to read, but I had to hand-write tool schemas, result passing, error handling
  and trace logging, and every new guard (validation, confirmation, budgets) means editing one growing loop.
- **LangGraph (chosen):** the loop becomes an explicit graph (agent node -> tools node -> back), tools are plain
  decorated functions, tool errors are handed back to the model automatically, and a callback gives me traces.
  Week 2 needs guards (input validation, confirm-before-write, step/cost caps) - these map naturally to extra nodes
  and conditional edges. Works with Gemini through langchain-google-genai.
- **Google ADK (not chosen):** good fit for Gemini, but I judged it less transparent about the loop and it ties the
  project to one vendor's ecosystem, while LangGraph keeps the model swappable (Week 3 asks to survive a model swap).
- Honest note: I compared these from documentation and by rebuilding the agent in LangGraph; I did not spike ADK.

Both versions use the same tools.py, system prompt and evals (`set AGENT=langgraph` to eval the LangGraph one).

## Friday reflection
**Eval scores (14 cases, run twice each):** LangGraph 14/14 and 14/14. Raw loop 11/14 on the first run (c03, c04 saved no report; c07 saved a report when it should not have) and 14/14 on the second. So the raw loop was flaky and I have not found the cause yet; the LangGraph version was stable in my runs. Two runs each is a small sample, so I do not claim it is more reliable.

**What LangGraph made easy:** tool schemas come from decorated functions, tool errors go back to the model automatically, and the loop is an explicit graph where Week 2 guards can become nodes.

**What got in the way:** the trace callback. Parallel tool calls share one callback object, so my first version stored one tool name and start time and mislabelled results (read_transactions logged as find_duplicates). I fixed it by keying on run_id. Also the model's `temperature` is ignored by gemini-2.5-flash and gives a warning.

**What I would do next:** find out why the raw loop failed on run 1 using its trace, check the final answer currency (it once said $ instead of Rs), try ADK properly (I did not spike it), and add messier data files to the evals.
