"""Telltale's own agent harness (H03): the guards around the scanner's LangGraph loop and
the LLM adapter every Telltale LLM call goes through. See ``docs/harness/README.md``.

- ``guard``: per-run step cap, node-visit cap, cost cap and the fix-loop loop guard.
- ``confirm``: the confirmation gate before the instrument branch and commit.
- ``context``: what goes into prompts (fix-loop history truncated to a token budget).
- ``selfwatch``: Telltale's self-trace of a scan, with its own sensors run on it
  (loop_detector, token_counter, prompt_injection; dogfooding, DECISIONS.md H03 Q5).
- ``costs``: per-run cost and latency by node and by model.
- ``failures``: failure categories for the failure analysis (``docs/harness/FAILURE_ANALYSIS.md``).

None of this applies to the agents Telltale watches: it guards Telltale's own runs only.
"""
