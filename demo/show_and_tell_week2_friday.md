# Show & tell, Week 2 Friday: Harness (5 minutes)

**1. What changed this week (1 min)**
On Monday I measured where the agent breaks. The rest of the week went into the runtime
around the model: tool schemas, untrusted tool output, append-only context with prompt
caching, saved chats, budgets and guardrails. The model chooses the next tool, and our code
can stop or correct every step (README § 7.1, harness diagram).

**2. Live demo (2.5 min)**
1. Start on the welcome page (it says what the app does in one screen). Click **Priya Sharma** under Manager, then **Log in**, then **Ask the AI assistant**, and ask "Assign API201 to Divya and Naveen". Divya gets a Confirm card.
   Naveen is not in her team, so the answer ends with ✅ Divya / ❌ Naveen: not authorized.
2. Restart the app and reopen the chat. The waiting Confirm card is still there (SqliteSaver).
3. Run `.venv\Scripts\python -m demo.scale_db` beforehand and start the app with the command
   it prints (a separate 150-employee database). Log in as `hr.admin` and ask "Show all employees". The table
   shows "Showing 1-25 of 150 employees · page 1 of 6" with search and filter, so the model
   no longer has to retype the list.
4. Open the **Trace** panel: cache hits, tokens, cost, and the guard steps
   (`one_at_a_time`, grounding check, budget stop).

**3. One surprise (1 min)**
Preserved thinking in Claude Opus 5.5 means the history must never be edited. Trimming old
messages, putting the date in the system prompt, or summarising and keeping the tail would
each cause a hidden 400. The fix: a frozen system prompt, the date as an appended note, and
server-side context clearing. `demo/check_context.py` proves it with the strict check on.

**4. Numbers (30 s)**
- Golden set: 15 → **44 cases**. Claude 44 × 3: **132/132**, 43/44 consistent, $0.0087 and 4.3 s per case.
- Prompt caching: **−73%** cost per run. 92% of input tokens are cached.
- Ollama backup: 22/31 → **39/44**, with **every permission and attack case passing**.
  Safety lives in the harness, not in the model.
- 219 unit tests, all with a fake LLM and free to run.

Next week: evals. An LLM judge, more repeated runs, and Ollama used to prove the evals can fail.
