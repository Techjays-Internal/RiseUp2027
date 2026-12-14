# git-log-agent

A single-file agent (`agent.py`, no package) built on the OpenAI Responses API
(`client.responses.create`). It exposes one tool, `git_log`, which runs
`git log -n 5` through `subprocess.run` with an argument list.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
