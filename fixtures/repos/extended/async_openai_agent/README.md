# async-research

An async research agent on `AsyncOpenAI`: each turn awaits
`client.chat.completions.create` and runs all requested tools concurrently with
`asyncio.gather`. Tools: an in-memory doc search and an async page fetcher (httpx).

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
