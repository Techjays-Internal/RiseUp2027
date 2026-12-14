# csv-enrich-pipeline

A plain batch data pipeline: reads customer rows from a CSV file, enriches each row
with country data from a REST API (`requests.get`), and writes the result as JSON.
It does network and file I/O but has no LLM, no agent loop and no tools.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
