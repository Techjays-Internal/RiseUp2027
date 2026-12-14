# threadpool-lint-agent

An Anthropic tool-use agent that fixes lint problems. Each turn calls
`client.messages.create`; when the model requests several tools at once they run
concurrently in a `concurrent.futures.ThreadPoolExecutor`.

Tools: `run_lint` (`subprocess.run(["ruff", "check", ...])`), `read_source`
(`Path.read_text`) and `write_fix` (`Path.write_text`).

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
