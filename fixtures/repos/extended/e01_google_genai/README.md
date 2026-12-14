# genai-summarizer

A small summarizer built on the Google Gen AI SDK (`from google import genai`).
`Summarizer.summarize` calls `client.models.generate_content` to condense text,
and a `translate` tool makes a second `generate_content` call with a different
prompt to translate the result.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
