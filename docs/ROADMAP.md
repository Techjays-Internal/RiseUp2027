# Roadmap

Goal: turn the prototype into a tool a sales and delivery team can use on real deals, with
results stored so variance can be tracked over time.

## Decisions so far

| Decision | Choice | Why |
|---|---|---|
| Core language | Python, standard library only | No package approvals needed to roll out inside a company |
| Model access | Anthropic API, or any OpenAI-compatible gateway (subAPI, Gemini) | Works on a key or a subscription |
| Persistence | Neon (serverless Postgres), via an optional extra | Keeps run history and variance trends; the core still runs without a database |
| Source of truth for judgement | `config/reality_base.json`, versioned in the database | Every result can be traced to the reality-base version it used |
| Sample data | Fictional only, in `samples/` | Real deals stay out of the repository |

## Phases

### Phase 1: Foundations (now)
- [x] Working CLI, offline and model-backed engines, manual mode
- [x] Five fictional deals with labels, tests, evaluation script
- [x] Git repository with the first commit
- [ ] Push to GitHub (needs the repository name and owner)
- [ ] Neon database created, schema applied (`db/schema.sql`)

### Phase 2: Persistence
- [ ] `gapfinder/store.py`: save each run, its commitments and assessments to Postgres
- [ ] Store the reality base as a versioned row, so each run records which version it used
- [ ] `python3 -m gapfinder --save` writes the run; without `--save` nothing changes
- [ ] Tests run against a throwaway database branch, never the main one

### Phase 3: Variance and history
- [ ] Compute the variance ratio (weights in `config/categories.json`)
- [ ] Per-deal and per-run history, so re-running a deal after SOW changes shows movement
- [ ] Re-run the five-deal evaluation through the database and keep the scores

### Phase 4: A usable interface
- [ ] Small web app (Python, reads from Neon): upload documents, start a run, see the report
- [ ] Review screen: change a status and add a note, recorded with who changed it
- [ ] Export the report for the sales and delivery meeting

### Phase 5: Rollout
- [ ] Access control and who may upload real documents (depends on company policy)
- [ ] Reality-base ownership process: delivery adds a limit after each bad deal
- [ ] Measure against real, anonymised deals with known outcomes

## Open questions

1. GitHub: which owner and repository name, and should it be private?
2. Neon: which project and region? The connection string goes into a local `.env`, never into chat or the repository.
3. Model route for the 25-run comparison: subAPI first, or wait for a key?
4. Who reviews changes to the reality base before they go live?
