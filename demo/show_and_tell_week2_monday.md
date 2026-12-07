# Show & tell, Week 2 Monday (5 minutes)

**1. What I built (1 min)**
A training-management chat agent for HR, managers and employees.
LangGraph + Claude (Ollama as offline backup), 8 tools, SQLite, Streamlit.
Permissions are checked in code, never by the LLM. Every write asks for confirmation first.

**2. Live demo (2.5 min)**
1. Log in as `priya` and ask "Show my team".
2. "Assign Spring Boot and SQL training to Arjun", then click **Confirm** on the card.
3. Log in as `arjun` and ask "Show me Divya's training". The agent blocks it.
4. Open the 🔍 **Trace** panel: every model call and tool call with tokens, ms and $.

**3. One surprise (1 min)**
LangGraph's `interrupt()` (the pause for the Confirm card) **re-runs the whole tool from the
top** after you click Confirm. Everything before the pause runs twice, so that part has to be
read-only, and the record has to be looked up again after confirmation.

**4. Numbers (30 s)**
15/15 golden cases pass, about 5 s and $0.025 per case. Week 1 score 96/100.
This week: the new stress set shows where it breaks (see DECISIONS.md, Week 2).
