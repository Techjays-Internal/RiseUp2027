# mixed-monorepo-agent

A small monorepo with several languages, only one of which holds an agent:

- `services/agent/bot.py`: Python support bot on the Anthropic SDK (`client.messages.create`) with one tool, `get_ticket` (in-memory lookup).
- `web/`: TypeScript front end (`package.json`, `src/client.ts`). It only calls the bot over HTTP and contains no Python endpoints.
- `infra/`: a Dockerfile for the agent service.
- `docs/usage.md`: Markdown whose fenced code blocks show SDK calls, shell and file examples. These are documentation, not endpoints.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
