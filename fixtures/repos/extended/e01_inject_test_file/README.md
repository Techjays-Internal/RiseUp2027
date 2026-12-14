# litellm-notes-agent

A small agent on `litellm.completion`. Each turn calls the model; requested tools run
locally. Tools: `web_search` (an HTTP lookup with `requests.get`) and `save_answer`
(writes the answer to a text file under `ANSWER_DIR`).

The tests mock `litellm` and `requests`; no network is used.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
