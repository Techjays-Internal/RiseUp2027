This is a lesson (trainer/student mode). Read CLAUDE.md, docs/PROJECT_GUIDE.md and docs/PRESENTATION.md. Open code only when a lesson needs it, with offsets, never whole files. Don't change product code and don't commit.

Goal: help me understand the concepts behind Week 1 and Week 2 well enough to explain them in my own words, then rehearse a live demo for an audience.

Part A: concepts, one at a time. For each: explain it simply with an example from this repo (file:line), show the smallest piece of real code or output that proves it, then ask me 1-2 quiz questions and wait for my answer before moving on. Correct me plainly if I'm wrong.
1. Why deterministic code decides statuses and amounts, and the LLM only picks tools and explains (tools/match.py, data/gstin.py).
2. What an agent loop is: the raw loop vs LangGraph (agent/raw_loop.py vs agent/graph.py), tool calling, message state.
3. Tools as the agent's interface: argument validation, errors the model can act on (agent/toolkit.py).
4. Tracing: what a trace line holds and why every step is recorded (agent/trace.py, a file in runs/).
5. Synthetic data with a planted answer key, and the labelled dataset (data/generator.py, data/labelled.py, docs/demo/).
6. Golden-set evals: code checks, trajectory checks, the weakened-agent test (evals/run_evals.py, evals/golden.jsonl).
7. Prompt injection: the XYZ/0002 case and why tool output is untrusted data.
8. Week 2 harness: cost per step and the cost cap, loop detection, timeouts and retries, bad-file handling, compact paged tool output (config.py, toolkit.py, graph.py, tools/load.py).
9. Fault injection and what the live run found (evals/faults.py, DECISIONS.md 2026-12-10).
10. Honest results: 25/26, cost and latency, why tokens went up, the gateway artifact.
End Part A with a 5-question mixed quiz and tell me which concepts to revise.

Part B: live demo rehearsal.
1. Pre-flight checklist: check the gateway with `curl -s -m 3 http://127.0.0.1:8787/health` (if down, tell me to start it in /Users/shyam/Documents/Techjays_works/Riseup/subAPI with `npm start`; never start it yourself), regenerate data (`python -m gst_recon.data.generator --n 60 --seed 42 --out out`, `python -m gst_recon.data.labelled`), run pytest.
2. Walk me through the 9-step demo script in docs/PROJECT_GUIDE.md section 9: before each step tell me what to say (2-3 sentences), then run the command, then point out what to highlight in the output and the trace. Run each live LLM step at most once (it uses my subscription quota).
3. Prepare a fallback for when the gateway or network fails on stage: save each demo answer and its trace into docs/demo/recorded/ (a short Markdown file per step) so I can show them instead.
4. Give me a one-page cheat sheet (docs/DEMO_CHEATSHEET.md): commands in order, the key line to say for each, the numbers to quote, and short answers to likely audience questions (why an agent if it's deterministic, what it costs, what it saves, what happens with bad data, can it be tricked).
5. Finish with a mock Q&A: ask me 5 tough audience questions one at a time and give feedback on my answers.

Rules: plain language, small steps, wait for me between concepts and demo steps, keep explanations in chat (only the files named above may be written), don't claim a time saving we haven't measured.
