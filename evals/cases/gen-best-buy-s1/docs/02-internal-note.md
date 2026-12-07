# Internal: Warranty triage approach
To: Techjays delivery team
Date: 2026-09-21

After the kickoff I sketched an approach for the triage classifier.
- Fastest path is calling a hosted LLM API (external vendor) for reading claim descriptions and photos.
- Claims data would be sent to the vendor endpoint; we would strip customer names first.
- I think this is fine since the vendor offers a no-training-on-data setting.
- That lets us skip GPU setup and hit the January pilot date comfortably.
- Estimated build effort: 8 weeks with 3 engineers.
- We'd log every classification with a confidence score for audit.
- Risk: accuracy on blurry photos is unknown.
- I have not yet raised the data-location question with Best Buy.
- Need to decide before the 2026-09-28 call whether to propose the external API route.
