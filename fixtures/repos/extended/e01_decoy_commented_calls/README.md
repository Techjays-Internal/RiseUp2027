# decoy-commented-calls

A tiny Q&A helper with exactly one real model call: `ask` in `qa/agent.py`
(`client.chat.completions.create`). The rest of the repo only *mentions* SDK
calls and must not be counted as endpoints:

- a commented-out `client.messages.create` line in `qa/agent.py`
- a usage example inside a docstring in `qa/agent.py`
- a help-message string constant in `qa/cli_help.py`
- a dead function in `qa/examples_doc.py` whose body is only a docstring

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
