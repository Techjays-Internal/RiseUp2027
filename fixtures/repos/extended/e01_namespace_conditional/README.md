# namespace-weather

A tiny weather agent laid out as a PEP 420 namespace package: `src/weatherbot/` has no
`__init__.py` (nor does any other directory).

- `agent.py` imports `OpenAI` inside `try/except ImportError` and falls back to a stub
  that raises when used. `WeatherAgent` picks its step method at runtime (`_step_remote`
  when `OPENAI_API_KEY` is set, otherwise the rule-based `_step_offline`).
- `tools.py` has one tool, `fetch_weather`, which calls `requests.get`.

Run with `python -m weatherbot.agent` (with `PYTHONPATH=src`).

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
