PY ?= .venv/bin/python

.PHONY: setup seed check demo call voice eval eval3 test

setup:            ## create the virtualenv and install dependencies
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	test -f .env || cp .env.example .env

seed:             ## rebuild the synthetic database
	$(PY) -m domains.electricity.seed

check:            ## check the key, Live model access and the data
	$(PY) -m voicedesk.cli check

demo:             ## three scripted calls (Malayalam, Hindi, English); no input needed
	$(PY) -m voicedesk.cli demo

call:             ## interactive text call; CALLER=9847000231 to call from a registered number
	$(PY) -m voicedesk.cli call $(if $(CALLER),--caller $(CALLER),)

voice:            ## browser voice call on http://127.0.0.1:7860
	$(PY) -m voicedesk.server

eval:             ## run the golden set once
	$(PY) -m evals.run

eval3:            ## run the golden set three times, to see variance
	$(PY) -m evals.run --repeat 3 --no-fail

test:             ## offline harness tests: every guardrail, no model calls, no cost
	$(PY) -m unittest discover -s tests -t . -v
