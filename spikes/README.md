# Framework spikes (Wednesday)

Both spikes used the same tools (`recova/tools.py`), the same prompt, the same
trace and the same test call: account A-1003 with a duplicate annual-fee
dispute. The model was `claude` (Sonnet) through the local SubAPI gateway,
an OpenAI-compatible Chat Completions endpoint.

| | Google ADK 2.16 (via LiteLLM) | LangGraph 1.2 (via langchain-openai) |
|---|---|---|
| Code | `spikes/adk_spike.py` | `recova/graph_agent.py` (kept) |
| Time per model call | 17.6 s, 31.9 s, 26.1 s | 3.7 s to 6.3 s |
| Tool round trip | Failed. The request after the first tool call came back `400 Only text message content is supported` from the gateway | Worked. verify_identity, get_account, raise_dispute and end_call all ran |
| Test call result | Stalled after verify_identity, no disposition | `dispute_raised` on CH-1003-2, ticket confirmed to the borrower |
| Setup issues | `google-adk` 2.16 also needed `opentelemetry-util-genai`, which is not in its dependencies | none |

Traces of both test calls are in `examples/traces/`. I did not find out why the ADK
calls were 4 to 8 times slower; the gateway log shows the same slow durations,
so the time was spent inside the model call, not in ADK. The 400 means LiteLLM
sent a message whose content was not plain text, which the gateway does not
accept. Both are problems with this model gateway, not with ADK in general:
ADK talks to Gemini natively and would not go through LiteLLM there.

To run the ADK spike again:

```bash
uv sync --extra spikes
uv run python -m recova.chat --impl adk --account A-1003 --say "Yes, this is Anita." --say "Anita Das, 28 January 1993." --say "I think the annual fee was charged twice."
```
