# report-writer

Drafts weekly status reports with LiteLLM `completion(...)`, falling back through a list of
models (`fallbacks=[...]`) if the primary provider fails. The model can call a
`save_report` tool that writes the report to the `reports/` folder.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
