# chat-service-factory

A small chat service. `chatsvc.providers.get_client()` is a factory that returns an
`openai.OpenAI` client; `ChatService` keeps it as `self._client` and calls
`self._client.chat.completions.create` in `ChatService.reply`. The model may call one
tool, `summarize_thread`, which reads the stored messages of the conversation (an
in-memory list).

Run: `OPENAI_API_KEY=... python -m chatsvc.service`

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
