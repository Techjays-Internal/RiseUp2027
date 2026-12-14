# async-stream-transcript

An async generator, `stream_tokens`, streams tokens from
`litellm.acompletion(stream=True)`. `record` consumes it, joins the tokens and
writes the transcript to disk with a plain `open()` run in a worker thread via
`asyncio.to_thread`.

Set `STREAM_MODEL` to choose the model; provider keys come from the environment.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
