# ollama-getattr-dispatch

A tiny agent that talks to a local Ollama server with plain `requests.post`
(`http://localhost:11434/api/chat`, no LLM SDK). Tool calls returned by the
model are dispatched dynamically with `getattr(ToolBox, name)`. Tools:
`lookup_user` (in-memory) and `ping_host` (runs `ping -c 1`).

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
