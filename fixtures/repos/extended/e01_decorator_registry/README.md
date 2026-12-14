# decorator-registry-agent

A small tool-calling agent. Tools are plain functions registered by a homemade
`@tool` decorator into a `TOOLS` registry (`tools/registry.py`); the built-in ones
are `calculator` and `convert_currency` (`tools/builtin.py`).

The model call is indirect: `Agent.__init__` binds
`functools.partial(client.chat.completions.create, model=MODEL)` to `self._create`,
and `Agent.complete` calls it.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
