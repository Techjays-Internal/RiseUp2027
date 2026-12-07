# model-picker

Answers shop questions with the OpenAI chat completions API. The model name is not fixed in
code: it is picked at runtime per task tier from environment variables (`PICKER_MODEL_FAST`,
`PICKER_MODEL_SMART`) with defaults in `picker/config.py`. One price-lookup tool.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
