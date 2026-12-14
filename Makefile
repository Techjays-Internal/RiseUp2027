PY ?= python
PROMPT ?= v2
INC ?= INC-05
.PHONY: library check eval eval-record compare demo
library:      ; $(PY) incidents/build_library.py
check:        ; $(PY) -m unittest discover -s tests
eval:         ; $(PY) eval/run_eval.py --prompt v1 && $(PY) eval/run_eval.py --prompt v2 && $(PY) eval/compare.py
eval-record:  ; $(PY) eval/run_eval.py --prompt $(PROMPT) --mode record
compare:      ; $(PY) eval/compare.py
demo:         ; $(PY) runbooks/cli.py $(INC)
