# notebot

A small note-taking agent using the Anthropic SDK, laid out with a `src/` package
(`src/notebot/`). Pytest finds it through `pythonpath = ["src"]` in `pyproject.toml`.

Tools: `take_note` appends a note to an in-memory list, and `search_notes` finds notes
containing a query.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
