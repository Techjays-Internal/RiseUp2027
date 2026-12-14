# Run `make` or `make help` to list the targets.
.DEFAULT_GOAL := help
.PHONY: help install generate check check-backend check-frontend format \
        test temporal api worker web up up-tracing down data data-raw agent \
        evals index compile compile-check db migrate ingest ingest-check \
        replay reconcile aspects early-stops untrusted-probe \
        judge judge-sheet judge-agreement judge-control judge-repeat \
        judge-memory \
        compare arms-check memory-share snapshot-plan snapshot-freeze snapshot-check snapshot-load \
        review-sheet review-new review-split review-status

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-16s %s\n", $$1, $$2}'

# --- Setup --------------------------------------------------------------------

install: ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && pnpm install

generate: ## Rebuild the typed API client from the backend's routes
	cd backend && uv run python scripts/export_openapi.py ../frontend/openapi.json
	cd frontend && pnpm run generate

# --- Data (see data/mailbox/SLICE.md) -----------------------------------------

ENRON_URL := https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz
ENRON_TAR := data/raw/enron_mail_20150507.tar.gz
ENRON_MAILBOXES := mann-k germany-c shackleton-s kitchen-l taylor-m farmer-d

data-raw: ## Download the Enron corpus (443 MB) into the ignored data/raw/
	mkdir -p data/raw
	test -f $(ENRON_TAR) || curl -fL --retry 3 -o $(ENRON_TAR) $(ENRON_URL)
	tar -xzf $(ENRON_TAR) -C data/raw --no-same-owner \
		$(addprefix maildir/,$(ENRON_MAILBOXES))

data: ## Rebuild data/mailbox/messages.jsonl from data/raw/
	cd backend && uv run python -I scripts/build_enron_slice.py

# --- Checks -------------------------------------------------------------------

check: check-backend check-frontend ## Run every check (do this before committing)

check-backend: ## Format, lint, types, layer rules, tests
	cd backend && uv run ruff format --check .
	cd backend && uv run ruff check .
	cd backend && uv run pyright
	cd backend && uv run lint-imports
	cd backend && uv run pytest

check-frontend: generate ## Lint, types, production build
	cd frontend && pnpm run check

format: ## Auto-format and auto-fix both sides
	cd backend && uv run ruff format .
	cd backend && uv run ruff check --fix .
	cd frontend && pnpm run format

test: ## Run backend tests only
	cd backend && uv run pytest

# --- The agent (needs only the model: Ollama, or LLM_MODEL=test) --------------
# make agent CASE=A1                          a case from the answer key
# make agent TRIGGER=m-80a445803f GOAL="..."  a message id (as_of = its time)
# make agent TRIGGER="free text" AS_OF=2002-06-10
# make agent AGENT=utility CASE=A1            the utility agent (default: baseline)

# An arm of the shared pipeline measures nothing on the fake model, which
# is what LLM_MODEL is without a .env. So with no .env, a command that
# runs an arm, and the ingest that embeds the mail for it, use the local
# models the saved runs were made with, unless the environment names
# others. Everything else keeps the fake default.
ifeq ($(wildcard .env),)
ARM_MODELS = LLM_MODEL=$${LLM_MODEL:-ollama:gemma4-e4b-8k} \
	EMBED_MODEL=$${EMBED_MODEL:-ollama:embeddinggemma}
endif

agent: ## Run one trigger: TRIGGER="text or message id" [GOAL= AS_OF=] or CASE=A1. ARM=A: the shared pipeline (needs make db)
	cd backend && $(if $(ARM),$(ARM_MODELS)) PYDANTIC_AI_NO_BANNER=1 uv run python -m \
		utility_driven_rag_agent.agent_cli \
		$(if $(AGENT),--agent "$(AGENT)") $(if $(ARM),--arm "$(ARM)") \
		$(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)") \
		$(if $(MEMORY_TOKENS),--memory-tokens "$(MEMORY_TOKENS)") \
		$(if $(CASE),--case "$(CASE)") $(if $(GOAL),--goal "$(GOAL)") \
		$(if $(AS_OF),--as-of "$(AS_OF)") $(if $(TRIGGER),-- "$(TRIGGER)")

# --- The evals (see evals/cases.jsonl) ----------------------------------------
# make evals              every case of the golden set
# make evals CASE=A1      one case
# make evals AGENT=utility   the utility agent (default: baseline)
# make evals ARM=A           arm A of the shared pipeline (needs make db)
# make evals ARM=A SET=search_hard   the five search-hard cases
# make evals ARM=A SET=all           all 17 seen cases
# make evals ARM=B SET=all SNAPSHOT=dev-500-v7   arm B: A plus the memory slice.
#   SNAPSHOT holds the search to that snapshot's mail, for any arm, so two
#   arms on one label see the same mail. MEMORY_TOKENS: memory's share
# make evals ARM=D SET=all SNAPSHOT=dev-500-v7   arms C to G: a controller
#   (the writer's model) plans the lookups and, from D on, decides after
#   each one. G draws its numbers from ADVICE_SEED (a setting, default 0).
# make evals ARM=F SET=all SNAPSHOT=dev-500-v7 [REPETITION=1]
#   Arm F first asks DECISION_MODEL about every case, one request each,
#   saves the answers under evals/decision/, then runs the cases on them.
#   DECISION_BATCH=evals/decision/<file>.json uses saved answers again.
#   CONTROL=no_search (or keyword_only, vector_only) weakens the search on
#   purpose, to check that the graders notice. The file says so.
#   CHANGE=no_memory_when_nothing_planned (arms C to G) runs a change under
#   test: a plan of no lookup also keeps the memory read from the writer.

evals: ## Run a case set through one agent or arm: pass or fail per case
	cd backend && $(if $(ARM),$(ARM_MODELS)) PYDANTIC_AI_NO_BANNER=1 uv run python scripts/run_evals.py \
		$(if $(AGENT),--agent "$(AGENT)") $(if $(ARM),--arm "$(ARM)") \
		$(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)") \
		$(if $(MEMORY_TOKENS),--memory-tokens "$(MEMORY_TOKENS)") \
		$(if $(SET),--set "$(SET)") $(if $(CASE),--case "$(CASE)") \
		$(if $(REPETITION),--repetition "$(REPETITION)") \
		$(if $(CONTROL),--control "$(CONTROL)") \
		$(if $(CHANGE),--change "$(CHANGE)") \
		$(if $(HELD_OUT_RUN),--held-out-run "$(HELD_OUT_RUN)") \
		$(if $(HELD_OUT_CLOSE),--held-out-close) \
		$(if $(DECISION_BATCH),--decision-batch "$(abspath $(DECISION_BATCH))")

# make evals-can-fail   runs arm A twice for real, as it is and weakened
#   on purpose, and prints both scorecards. Exit 1 when the weakened one
#   is not lower. CONTROL=no_search (default), keyword_only, vector_only
#   or bare_writer (the writer's instructions gone). SET=golden (default,
#   12 cases, about 80 seconds) or all. Needs make db and the model.
evals-can-fail: ## Run an arm as it is and weakened on purpose, and check that the scores fall
	cd backend && $(ARM_MODELS) PYDANTIC_AI_NO_BANNER=1 uv run python scripts/evals_can_fail.py \
		$(if $(ARM),--arm "$(ARM)") $(if $(SET),--set "$(SET)") \
		$(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)") \
		$(if $(CONTROL),--control "$(CONTROL)")

# make evals-report   every table of EVALS.md, counted again from the result
#   files that evals/report.json lists. GROUP=held prints only the groups
#   whose title contains that text. No model, no database.
evals-report: ## Print the tables of EVALS.md from the saved result files
	@cd backend && uv run python scripts/eval_report.py \
		$(if $(GROUP),--group "$(GROUP)")

evals-ready: ## Check what the arm evals need: the models, the database, the mail, the snapshot
	cd backend && $(ARM_MODELS) uv run python scripts/check_ready.py

# make replay TRACE=runs/<run_id>/trace.json
#   Searches and packs a saved arm run again, without the model, and checks
#   that the ranked ids, the spans and the writer input are the same and
#   that every cited mail was shown. Needs make db.

replay: ## Replay the search and packing of a saved arm run: TRACE=path
	cd backend && PYDANTIC_AI_NO_BANNER=1 uv run python \
		scripts/replay_trace.py "$(abspath $(TRACE))" \
		$(if $(LABEL),--label "$(LABEL)") \
		$(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)")

reconcile: ## Rebuild a results file's rows from their saved traces and compare: RESULTS=evals/results/<file>.json
	cd backend && uv run python scripts/reconcile_results.py \
		"$(abspath $(RESULTS))" $(if $(LABEL),--label "$(LABEL)") \
		$(if $(PACK),--pack)

aspects: ## Grade a saved results file on six separate aspects, from its traces, no model: RESULTS=evals/results/<file>.json
	cd backend && uv run python scripts/grade_aspects.py \
		"$(abspath $(RESULTS))" $(if $(LABEL),--label "$(LABEL)")

# make compare A=evals/results/<a>.json B=evals/results/<b>.json
#   Pairs the runs of two arms case by case: per needed thing, whether its
#   sentence reached each writer and by which way, and why memory lacked it.
#   Refused when the two were not held to the same mail. No model.

compare: ## Compare two arms case by case from their saved runs, no model: A=results.json B=results.json
	cd backend && uv run python scripts/compare_arms.py \
		"$(abspath $(A))" "$(abspath $(B))" \
		$(if $(LABEL),--label "$(LABEL)")

# make arms-check RESULTS="evals/results/<a>.json evals/results/<b>.json"
#   Checks, from saved runs, that several arms can be compared: same model,
#   mail, memory and ceilings, every charge inside them, each arm's own
#   signs (plan before search, where its advice numbers come from), and for
#   arm F that each run read the decision model's answer made for it.
arms-check: ## Check that saved runs of several arms are comparable, no model: RESULTS="a.json b.json"
	cd backend && uv run python scripts/check_arms.py \
		$(foreach one,$(RESULTS),"$(abspath $(one))") \
		$(if $(LABEL),--label "$(LABEL)")

# make memory-share   what each share of the evidence tokens for memory
#   delivers to arm B's writer, on the development cases, without the model.
#   The share in the code (pipeline.MEMORY_TOKENS) was chosen from it.

memory-share: ## Measure what each memory share delivers to arm B's writer, no model: [SNAPSHOT=dev-500-v7 SHARES="0 500 1000"]
	cd backend && uv run python scripts/memory_share_sweep.py \
		$(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)") \
		$(if $(SHARES),--shares $(SHARES))

early-stops: ## Show on real mail that a run stopped by a ceiling earns no credit and keeps its row (needs make db and the model)
	cd backend && uv run python scripts/early_stop_check.py

judge: ## Judge whether the claims of saved briefs are stated by the mail they cite, blind to the arm (RESULTS="a.json b.json", needs the model)
	cd backend && uv run python scripts/judge_claims.py run $(abspath $(RESULTS))

judge-sheet: ## Write the owner's label sheet for a fixed draw of judged claims (SIZE=18, ticks are kept)
	cd backend && uv run python scripts/judge_claims.py sheet --size $(or $(SIZE),18)

judge-agreement: ## Compare the owner's labels with the judge's verdicts
	cd backend && uv run python scripts/judge_claims.py agreement

judge-control: ## Ask the judge about claims made wrong on purpose, to see whether it notices (SIZE=20, needs the model)
	cd backend && uv run python scripts/judge_claims.py control --size $(or $(SIZE),20)

judge-memory: ## Judge the memory claims shown to the writers of one arm B results file against their mail, blind (RESULTS=file, needs the model)
	cd backend && uv run python scripts/judge_claims.py memory "$(abspath $(RESULTS))"

judge-repeat: ## Ask the judge about every item a second time and count the verdicts that stayed the same (needs the model)
	cd backend && uv run python scripts/judge_claims.py repeat

untrusted-probe: ## Ask the writer about invented mail that imitates a second message, marked and unmarked (needs the model, TIMES=3)
	cd backend && uv run python scripts/untrusted_probe.py --times $(or $(TIMES),3)

# --- Database (PostgreSQL 16 with pgvector, see ADR-1217-2005) ----------------
# make db        starts it without Docker, in its own Python 3.12 environment.
#                Leave it running in one terminal. Data: data/pg/ (ignored).
# make migrate   brings the schema up to date. Safe to repeat.

PGSERVER_VERSION := 0.1.4

db: ## PostgreSQL with pgvector on 127.0.0.1:5433, no Docker
	cd backend && uv run --no-project --python 3.12 \
		--with pgserver==$(PGSERVER_VERSION) python scripts/dev_postgres.py

migrate: ## Apply pending schema migrations
	cd backend && uv run python scripts/migrate.py

# make ingest    imports data/mailbox/messages.jsonl and its vectors. Uses the
#                cache of `make index` when it matches the mailbox file, and
#                EMBED_MODEL for the rest. Safe to stop and to repeat.

ingest: ## Import the mailbox and its vectors into the database
	cd backend && $(ARM_MODELS) PYDANTIC_AI_NO_BANNER=1 uv run python scripts/ingest.py

ingest-check: ## Check stored mail and vectors against the mailbox file (changes nothing; embeds 40 mails again)
	cd backend && PYDANTIC_AI_NO_BANNER=1 uv run python scripts/check_ingest.py $(if $(SAMPLE),--sample $(SAMPLE))

# --- Compiled memory (needs the model; resumes where it stopped) ---------------
# make compile SAMPLE=100        a spread of mail, to time the compiler
# make compile PILOT=1           the 20 mails of the extraction pilot
# make compile ALL=1             the whole mailbox (hours: see progress.md)
# make compile-check             recheck every stored claim's references

compile: ## Compile mail into claims: SAMPLE=100 | PILOT=1 | ALL=1 | PLAN=file [LIMIT=]
	cd backend && PYDANTIC_AI_NO_BANNER=1 uv run python scripts/compile_mail.py \
		run $(if $(SAMPLE),--sample "$(SAMPLE)") $(if $(PILOT),--pilot) \
		$(if $(ALL),--all) $(if $(PLAN),--plan "$(abspath $(PLAN))") \
		$(if $(LIMIT),--limit "$(LIMIT)") $(if $(LABEL),--label "$(LABEL)")

compile-check: ## Check every stored claim: ids, spans, times, links
	cd backend && uv run python scripts/compile_mail.py check

# A snapshot is a fixed part of the mailbox with the memory compiled from
# exactly that part. LABEL names it (default dev-500-v7: the 500 mails of
# dev-500 under the present compiler). In order:
# make snapshot-plan             choose the mails (never replaces a plan)
# make compile PLAN=evals/snapshots/dev-500-v7.plan.json
# make snapshot-freeze           store it (needs make db), write the manifest
# make snapshot-check            check the manifest's claims (needs EMBED_MODEL)
# make snapshot-load FILE=...    store a saved copy in another database

# Not named SNAPSHOT: that is the label a person passes to `make evals`.
SNAPSHOT_SCRIPT = cd backend && PYDANTIC_AI_NO_BANNER=1 uv run python \
	scripts/memory_snapshot.py

snapshot-plan: ## Choose the mails of a development snapshot: [LABEL=] [SAME_AS=label, the mails of that plan]
	$(SNAPSHOT_SCRIPT) plan $(if $(LABEL),--label "$(LABEL)") \
		$(if $(SAME_AS),--same-as "$(SAME_AS)")

snapshot-freeze: ## Store the plan's compiled memory and write its manifest
	$(SNAPSHOT_SCRIPT) freeze $(if $(LABEL),--label "$(LABEL)")

snapshot-check: ## Check a frozen snapshot: sources, search, slices
	$(SNAPSHOT_SCRIPT) check $(if $(LABEL),--label "$(LABEL)")

snapshot-load: ## Store a saved snapshot copy in the database: FILE=path
	$(SNAPSHOT_SCRIPT) load "$(abspath $(FILE))"

# --- Case review and the two splits (see evals/REVIEW_PROCESS.md) -------------
# New cases live in evals/held_out/, which is sealed: these targets print
# counts and fingerprints of them, never a case.

REVIEW = cd backend && uv run python scripts/review_cases.py

review-sheet: ## Write the review sheet of the 17 development cases (ticks are kept)
	$(REVIEW) sheet

# SNAPSHOT=dev-500-v7 refuses a new case that names mail outside that
# snapshot. UNREVIEWED=1 splits also the cases no person has ticked (never
# a rejected one), and the record says how many.
review-new: ## Check the new cases and write their sealed review sheet
	$(REVIEW) new $(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)")

review-split: ## Put the accepted new cases into development or held out, by rule
	$(REVIEW) split $(if $(SNAPSHOT),--snapshot "$(SNAPSHOT)") \
		$(if $(UNREVIEWED),--unreviewed)

review-status: ## Review counts, and whether the held-out file is as recorded
	$(REVIEW) status

index: ## Embed the mailbox for the semantic ranks (EMBED_MODEL, a few minutes)
	cd backend && uv run python scripts/build_embeddings.py

# --- Run locally (one terminal each, in this order) ---------------------------

temporal: ## 1. Temporal dev server (gRPC :7233, UI http://localhost:8233)
	cd backend && uv run python scripts/dev_temporal.py

worker: ## 2. Temporal worker
	cd backend && uv run worker

api: ## 3. FastAPI with auto-reload (http://localhost:8000/docs)
	cd backend && uv run uvicorn utility_driven_rag_agent.api:create_app \
		--factory --reload --reload-dir src

web: ## 4. Vite dev server (http://localhost:5173)
	cd frontend && pnpm run dev

# --- Run in Docker ------------------------------------------------------------

up: ## Build and start everything (http://localhost:8080)
	docker compose up --build

up-tracing: ## Same, plus Jaeger for traces (http://localhost:16686)
	COMPOSE_TRACES_ENDPOINT=http://jaeger:4318/v1/traces \
		docker compose --profile tracing up --build

down: ## Stop everything
	docker compose --profile tracing down
