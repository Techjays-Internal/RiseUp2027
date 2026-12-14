# Everything here runs locally with the Python 3 standard library. No cloud, no GPU, no API key.
PY ?= python3

.PHONY: help check test tables eval-rules eval-replay demo incidents live-demo clean-state

help:
	@echo "make check        unit tests (gate, store, agent, library) + tables regenerate identically from committed raw results"
	@echo "make demo         offline end-to-end demo: triage -> propose -> denied attempts -> human approval -> execute -> audit"
	@echo "make eval-rules   run the rule-based baseline over the incident library (instant, no LLM)"
	@echo "make eval-replay  replay every recorded LLM variant from evidence/cassettes (no model, no key)"
	@echo "make tables       regenerate evidence/reports/* from evidence/results/*"
	@echo "make incidents    regenerate the synthetic incident library (deterministic)"
	@echo "make live-demo    needs the Week 2 Docker stack (Colima + bos-ollama): real restart_service through the gate"

test:
	cd tests && $(PY) -m unittest discover -s .

check: test tables
	@echo "check OK"

tables:
	$(PY) scripts/make_tables.py > /dev/null

eval-rules:
	$(PY) -m bosops eval --variant v0-rules

eval-replay:
	@for v in $$($(PY) -c "import sys; sys.path.insert(0,'.'); from bosops.variants import VARIANTS; print(' '.join(VARIANTS))"); do \
	  $(PY) -m bosops eval --variant $$v --llm cassette --out-name replay-$$v | tail -n 1; done
	@rm -rf evidence/results/replay-*.json evidence/traces/replay-*

incidents:
	$(PY) scripts/generate_incidents.py

demo:
	bash scripts/demo.sh

live-demo:
	bash scripts/live_demo.sh

clean-state:
	rm -rf state/proposals state/audit.jsonl state/approver.key
