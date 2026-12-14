# crewai-newsdesk

A small CrewAI crew: one analyst `Agent`, one `Task`, and two tools declared with
`crewai.tools.tool`. `scrape_site` fetches a page with `requests.get`; `save_summary`
writes the summary to a text file. `run_crew` builds the crew and calls `crew.kickoff()`.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
