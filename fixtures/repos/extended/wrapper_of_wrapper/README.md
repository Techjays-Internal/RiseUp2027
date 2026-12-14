# layered-assistant

A Claude assistant behind two layers of wrappers:

- `layered/llm_client.py` — `LLMClient.chat` is the only place that calls the Anthropic SDK
  (`messages.create`). This is the real LLM endpoint.
- `layered/assistant.py` — `Assistant.ask` is a wrapper: it builds the prompt and calls
  `LLMClient.chat`. No SDK call of its own.
- `layered/app.py` — `handle` is a wrapper of the wrapper: it calls `Assistant.ask`.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
