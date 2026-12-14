# layered-assistant

A small assistant with deep wrapping: `app.handle` calls
`service.Assistant.answer`, which calls `core.Engine.run`, which calls
`transport.ClaudeTransport.send`. Only `send` talks to Anthropic
(`client.messages.create`); every other layer just forwards or reshapes data.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
