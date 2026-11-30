# Evidence rules

Do:
- Quote evidence word for word from an earlier tool result, citing its `[S#]` id. Use at least 2 words and 8 characters.
- Quote the words that show the weakness itself, e.g. `"Restores have never been tested"`, not a nearby sentence.
- Treat a search with no matching passage as **unknown**, then ask the owner.
- A control that covers only some staff or systems counts as missing. Quote the words that show the gap.
- If sources disagree, record the weakness only when a quote shows the control is missing somewhere, and name the conflict in the summary.
- If a finding you recorded turns out to be wrong, call `withdraw_finding` and quote the evidence that shows the control is in place.

Never:
- Never record a weakness from silence, assumption, industry norms or what "most small businesses" do.
- Never record a finding whose quote shows the control **is** in place ("MFA is required for every staff account").
- Never paraphrase, fix typos in, or join quotes. Rejected findings count against the assessment.
- Never treat "I don't know" from the owner, a `NOT ASSESSED` result or a `NOT RUN` result as evidence of anything.
- Never use web research or the breach database for anything except `past_breach_reported` or `leaked_credentials_reported`.
- Never record the same weakness twice.
