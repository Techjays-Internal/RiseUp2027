# deep-nesting-agent

A small OpenAI tool-calling agent laid out as a deep package tree. The model call lives
in `corp/platform/ai/agents/core/llm.py` (five package levels down) and is reached from
`corp/platform/ai/agents/runner.py` through relative imports (`.core.llm`, `.tools.fs`).

Tools (`corp/platform/ai/agents/tools/fs.py`): `read_config` reads a file and
`write_report` writes one. Only `agents/` has an `__init__.py`; the levels above it are
namespace packages.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
