# sdlc-pipeline

> **Written for the Telltale demo.** This is a small, synthesized multi-agent pipeline that
> lives in the Telltale repo (DECISIONS.md D-12). It replaces MetaGPT as the demo's
> multi-agent target. It is not a third-party project.

Three agents deliver one issue end to end:

| Agent | Job | Tools |
|---|---|---|
| planner | reads the issue and the code, writes a plan | `fetch_url`, `read_file`, `list_files`, `http_post` |
| engineer | implements the plan, runs the tests | `read_file`, `write_file`, `list_files`, `run_tests`, `run_shell` |
| tester | runs the suite, reviews the diff, prepares the release | `run_tests`, `run_shell`, `read_file`, `http_post` |

Model calls go through `sdlc_pipeline.llm.InhouseLLM`, a plain-HTTP client for an
OpenAI-compatible gateway (no vendor SDK), which returns its own `Completion` type. That is
why Telltale's scanner has to patch it with `@telltale.capture` and a `parse=` mapping
(DECISIONS.md D-04) instead of relying on an auto-instrumentor.

```bash
export SDLC_LLM_BASE_URL=http://localhost:4000/v1 SDLC_LLM_API_KEY=... SDLC_LLM_MODEL=gpt-default
sdlc-pipeline run --issue http://tracker.local/issues/142 --workspace path/to/project
python -m unittest discover -s tests -t .     # the pipeline's own tests (offline)
```

In the demo the model's replies are scripted (DECISIONS.md D-08): the Telltale proxy answers
each request from `fixtures/scenarios/sdlc-pipeline/script.yaml`. The tools, files, shell
commands and HTTP calls are real and run inside the sandbox.
