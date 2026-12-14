# async-anthropic-assistant

An assistant built on `AsyncAnthropic`, split over several modules:

- `agent/loop.py` awaits `client.messages.create` each turn and runs requested tools.
- `agent/registry.py` holds the tool schemas and a dict mapping tool names to functions.
- `agent/tools/calendar.py` has `create_event`, which appends to an in-memory list.
- `agent/tools/email.py` has `send_email`, which posts to a mail API with `httpx.AsyncClient`.

Set `ANTHROPIC_API_KEY` (and optionally `MAIL_API_URL`, `MAIL_API_KEY`) in the environment.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
