# async-market-agent

An async market assistant on `AsyncOpenAI`. Each turn awaits one chat completion and
runs every requested tool concurrently with `asyncio.gather`. The agent loop
(`market/agent.py`), the tools (`market/tools.py`) and the function schemas
(`market/schemas.py`) live in separate modules. Tools: `get_stock_price` and `get_news`,
both using `httpx.AsyncClient`.

Set `OPENAI_API_KEY` and optionally `QUOTE_API_URL` / `NEWS_API_URL` before running.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
