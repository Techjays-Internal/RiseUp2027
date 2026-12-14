# shop-assistant

A shopping assistant on the OpenAI chat completions API. Its tools are methods of a
`Toolbox` class (`search_products`, `add_to_cart`), registered by name in a dict returned by
`Toolbox.registry()` and dispatched from the tool-calling loop.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
