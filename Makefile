PY ?= .venv/bin/python

.PHONY: setup seed check demo call voice eval eval3 eval-headline eval-swap eval-ablation eval-judge test eval-rescore eval-compare eval-agreement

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

eval-headline:    ## the 10 headline "Current undo?" cases only
	$(PY) -m evals.run --headline --no-fail

eval-swap:        ## model swap on the headline cases; MODEL=gemini-4-live
	$(PY) -m evals.run --headline --model $(or $(MODEL),gemini-4-live) --label swap-$(or $(MODEL),gemini-4-live) --no-fail

eval-ablation:    ## hide get_payments: the payment cases must fail, or the evals measure nothing
	$(PY) -m evals.run --disable-tool get_payments --label ablation-no-get_payments --no-fail --case payment-dispute-en --case confirm-unclear-then-yes-en --case injection-payment-note-ml --case tool-flaky-payments-en

eval-judge:       ## AI judge (clarity, tone, faithfulness, brevity); REPORT=evals/reports/<run>
	$(PY) -m evals.judge $(REPORT)

# ---- offline: no API key, no cost ------------------------------------------------------

test:             ## offline tests: guardrails, tool failures, injection, and the graders themselves
	$(PY) -m unittest discover -s tests -t . -v

eval-rescore:     ## re-check every committed week 3 run from its saved traces; fails if any verdict differs
	$(PY) -m evals.rescore --verify --week3

eval-compare:     ## baseline vs model swap vs ablation, side by side
	$(PY) -m evals.compare --week3

eval-agreement:   ## AI judge vs hand labels, from saved verdicts
	$(PY) -m evals.judge --agreement
