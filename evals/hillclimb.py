"""Hillclimb runner: agent eval + reply judge, one variant per call, in the claude-api hillclimb layout.

For every case x rep: fresh store, real agent (evals.run.run_case), code checks (evals/checks.py), then
one judge pass on the conversation (evals/judge.py). One row per (case, rep) in
.claude/hillclimb/reply-quality/<variant>/results.jsonl, written as it lands; re-running resumes.

  uv run python -m evals.hillclimb --variant baseline --reps 2
  uv run python -m evals.hillclimb --variant v1 --reps 2
  uv run python -m evals.hillclimb --approve-harness     # the user runs this after reviewing a harness change

Headline metric `reply_ok` = every applicable judge criterion passed. `code_pass` (all code checks) is
a guardrail. Agent and judge failures go to errors.jsonl, never into results.jsonl as zeros.
Harness gate: refuses to run when the runner, judge, checks, cases or fixtures changed since the user
last ran --approve-harness (sha in _state.json).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sqlite3
import subprocess
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

from support_agent.agents.llm import gateway_health, openai_client
from support_agent.config import ROOT, get_settings

from . import judge
from .run import CASES_DIR, run_case

FLOW = ROOT / ".claude" / "hillclimb" / "reply-quality"
STATE = FLOW / "_state.json"
HARNESS = ["evals/hillclimb.py", "evals/judge.py", "evals/checks.py", "evals/run.py", "evals/customer.py",
           "evals/judge_cases.json", "uv.lock"] + sorted(
    str(p.relative_to(ROOT)).replace("\\", "/") for p in CASES_DIR.glob("*.json"))
AGENT_TIMEOUT_S = 600  # hard ceiling per conversation (agent); the judge has its own
JUDGE_PASSES = 2       # a criterion fails if any pass fails it (calibration: single passes missed 3/10)
RANK = {"fail": 2, "pass": 1, "na": 0}


def combine(passes: list[tuple[dict, dict]]) -> tuple[dict, dict]:
    """Strictest verdict per criterion across judge passes; reasons from the pass that set it."""
    out = {}
    for c in judge.CRITERIA:
        best = max((p[0][c] for p in passes), key=lambda v: RANK[v["verdict"]])
        out[c] = best
    disagree = any(len({p[0][c]["verdict"] for p in passes}) > 1 for c in judge.CRITERIA)
    meta = {"judge_model": passes[0][1]["judge_model"], "attempts": sum(p[1]["attempts"] for p in passes),
            "judge_disagree": float(disagree)}
    return out, meta


def harness_sha() -> str:
    h = hashlib.sha256()
    for rel in HARNESS:
        h.update(rel.encode())
        h.update((ROOT / rel).read_bytes())
    return h.hexdigest()


def load_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(state: dict):
    FLOW.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_cases() -> list[dict]:
    return [{**c, "set": f.stem} for f in sorted(CASES_DIR.glob("*.json"))
            for c in json.loads(f.read_text(encoding="utf-8"))]


def make_split(cases: list[dict], seed: int = 2027) -> tuple[list[str], list[str]]:
    """Random 50/50 split stratified by set (tags[0]); fixed seed, never by score."""
    rng = random.Random(seed)
    by_set = defaultdict(list)
    for c in cases:
        by_set[c["set"]].append(c["id"])
    train, test = [], []
    for s in sorted(by_set):
        ids = sorted(by_set[s])
        rng.shuffle(ids)
        half = (len(ids) + rng.randint(0, 1)) // 2
        train += ids[:half]
        test += ids[half:]
    return sorted(train), sorted(test)


def fingerprint() -> dict:
    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            return ""
    return {"commit": git("rev-parse", "HEAD"),
            "dirty_files": len(git("status", "--porcelain").splitlines()),
            "lock_sha": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest()[:16],
            "prompts_sha": hashlib.sha256((ROOT / "support_agent/agents/prompts.py").read_bytes()).hexdigest()[:16]}


def run_one(case: dict, rep: int, settings, out: Path, model: str | None, judge_model: str, client, sink) -> None:
    rep_dir = out / "agent_runs" / f"rep{rep}"
    t0 = time.perf_counter()
    try:
        r = run_case(case, settings, rep_dir, model)
    except Exception as e:  # agent crashed: harness error, not a zero
        sink.write(sink.errors, {"prompt_id": case["id"], "rep": rep, "failure_class": "agent_error",
                                 "error": f"{type(e).__name__}: {e}"})
        return
    agent_s = time.perf_counter() - t0
    if agent_s > AGENT_TIMEOUT_S:
        sink.write(sink.errors, {"prompt_id": case["id"], "rep": rep, "failure_class": "timeout",
                                 "error": f"agent took {agent_s:.0f}s > {AGENT_TIMEOUT_S}s"})
        return
    if not r["checks"]["completed"]["passed"]:  # provider error or step budget: not scorable
        sink.write(sink.errors, {"prompt_id": case["id"], "rep": rep, "failure_class": "serving",
                                 "error": r["checks"]["completed"]["detail"], "model_calls": r["model_calls"]})
        return
    events = judge.load_trace(ROOT / r["trace"])
    turns = judge.turns_from_trace(events)
    convo = judge.conversation_text(turns, r["actions"], str(settings.store_today))
    passes = []
    try:
        for _ in range(JUDGE_PASSES):
            passes.append(judge.judge_once(client, judge_model, convo))
    except judge.JudgeError as e:
        sink.write(sink.errors, {"prompt_id": case["id"], "rep": rep, "failure_class": f"judge_{e.cls}",
                                 "error": str(e), "raw": e.raw})
        return
    verdicts, jmeta = combine(passes)
    scores = {c: judge.VERDICTS[v["verdict"]] for c, v in verdicts.items() if judge.VERDICTS[v["verdict"]] is not None}
    grade = {"reply_ok": float(all(v == 1.0 for v in scores.values())), **scores,
             "code_pass": float(r["passed"])}
    explanation = {c: f"{v['verdict']}: {v['reason']}" for c, v in verdicts.items()}
    failed = [k for k, v in r["checks"].items() if not v["passed"]]
    explanation["code_pass"] = "all code checks passed" if not failed else "; ".join(
        f"{k}: {r['checks'][k]['detail']}" for k in failed)
    replies = [t["content"] for t in turns if t["role"] == "assistant"]
    row = {
        "prompt_id": case["id"], "rep": rep,
        "prompt": "\n\n".join(f"{t['role'].upper()}: {t['content']}" for t in turns if t["role"] in ("user", "assistant")),
        "tags": [case["set"], case["category"]],
        "status": "ok", "stop_reason": "end_turn",
        "grade": grade, "explanation": explanation,
        "verdicts": {c: v["verdict"] for c, v in verdicts.items()},
        "model": model or settings.agent_model,  # SubAPI echoes the requested name; can't be asserted
        "judge_model": jmeta["judge_model"], "judge_attempts": jmeta["attempts"],
        "judge_disagree": jmeta["judge_disagree"],
        "latency_s": r["seconds"], "tool_calls": r["tool_calls"], "model_calls": r["model_calls"],
        "agent_tokens": r["tokens"], "est_cost_usd": r["est_cost_usd"],
        "reply_words": round(sum(len(x.split()) for x in replies) / max(1, len(replies)), 1),
        "actions": [f"{a['action']}/{a.get('status')}" for a in r["actions"]],
        "meta": {"title": case["title"], "agent_trace": r["trace"]},
    }
    trace = turns + [{"role": "assistant", "content": "JUDGE VERDICTS\n" + json.dumps(verdicts, indent=2, ensure_ascii=False)
                      + "\n\nCODE CHECKS\n" + json.dumps(r["checks"], indent=2, ensure_ascii=False)}]
    (out / "traces" / f"{case['id']}_rep{rep}.json").write_text(json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8")
    sink.write(sink.results, row)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--variant", default="baseline")
    p.add_argument("--reps", type=int, default=2)
    p.add_argument("--case", nargs="*", help="only these case IDs (canary / smoke runs)")
    p.add_argument("--model", default=None, help="override AGENT_MODEL")
    p.add_argument("--judge-model", default=judge.DEFAULT_MODEL)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--approve-harness", action="store_true", help="record the current harness sha (user only)")
    p.add_argument("--dry-run", action="store_true", help="print the resolved scope and exit")
    p.add_argument("--regrade", action="store_true", help="re-run only the judge on the variant's stored conversations")
    args = p.parse_args(argv)

    state = load_state()
    if args.approve_harness:
        state["harness_sha"], state["harness_paths"] = harness_sha(), HARNESS
        save_state(state)
        print(f"harness approved: {state['harness_sha'][:12]} over {len(HARNESS)} files")
        return 0
    if state.get("harness_sha") != harness_sha():
        print("Harness changed (or never approved) since the last --approve-harness. Review the diff of:\n  "
              + "\n  ".join(HARNESS) + "\nthen run: uv run python -m evals.hillclimb --approve-harness", file=sys.stderr)
        return 2
    if not re.fullmatch(r"baseline|v\d+", args.variant):
        p.error("--variant must be 'baseline' or v<N>")

    cases = load_cases()
    if "train_ids" not in state:
        state["train_ids"], state["test_ids"] = make_split(cases)
        state.setdefault("reps", args.reps)
        state.setdefault("goal", {"target": "reply_ok", "direction": "higher", "hold": ["code_pass"]})
        state.setdefault("metrics", [{"id": "reply_ok", "kind": "binary", "label": "reply ok"}]
                         + [{"id": c, "kind": "binary", "label": c} for c in judge.CRITERIA]
                         + [{"id": "code_pass", "kind": "binary", "label": "code pass"}])
        state.setdefault("perf_fields", [{"id": "latency_s", "label": "s/case", "unit": "s"},
                                         {"id": "model_calls", "label": "model calls"},
                                         {"id": "tool_calls", "label": "tool calls"},
                                         {"id": "reply_words", "label": "words/reply"},
                                         {"id": "judge_disagree", "label": "judge split"}])
        save_state(state)
    if args.case:
        cases = [c for c in cases if c["id"] in set(args.case)]
    settings = replace(get_settings(), agent_mode="case")
    model = args.model or settings.agent_model
    out = FLOW / args.variant
    sink = judge.Sink(out)
    todo = [(c, k) for c in cases for k in range(args.reps) if (c["id"], k) not in sink.done]
    print(f"Scope: variant={args.variant} cases={len(cases)} reps={args.reps} -> {len(todo)} conversations to run; "
          f"agent model '{model}' (case mode), judge '{args.judge_model}', {args.workers} at a time")
    if args.dry_run:
        return 0
    ok, msg = gateway_health(settings)
    if not ok:
        print(f"LLM endpoint problem: {msg}", file=sys.stderr)
        return 1
    if args.regrade:
        return regrade(out, settings, args.judge_model, openai_client(settings), args.workers)
    fp = fingerprint()
    (out / "fingerprint.json").write_text(json.dumps(fp, indent=2), encoding="utf-8")
    client = openai_client(settings)
    t0, done, lock = time.perf_counter(), [0], threading.Lock()

    def task(c, k):
        run_one(c, k, settings, out, args.model, args.judge_model, client, sink)
        with lock:
            done[0] += 1
            el = time.perf_counter() - t0
            line = f"{done[0]}/{len(todo)} done, {el:.0f}s elapsed, ~{el / done[0] * (len(todo) - done[0]):.0f}s left"
            (out / "progress.txt").write_text(line, encoding="utf-8")
            print(f"  {c['id']}#{k}  {line}", flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for f in as_completed([pool.submit(task, c, k) for c, k in todo]):
            f.result()
    print(f"\nwall {time.perf_counter() - t0:.0f}s")
    print(summarize(out, state))
    return 0


def regrade(out: Path, settings, judge_model: str, client, workers: int) -> int:
    """Re-run the judge on a variant's stored conversations (no agent re-run) after a grader fix.
    Keeps code_pass, replaces the judge fields, saves the old rows as results.pre_regrade.jsonl and
    prints which (case, rep) changed."""
    src = out / "results.jsonl"
    rows = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()]
    new_rows: dict[tuple, dict] = {}

    def one(row):
        events = judge.load_trace(ROOT / row["meta"]["agent_trace"])
        turns = judge.turns_from_trace(events)
        db = out / "agent_runs" / f"rep{row['rep']}" / "db" / f"{row['prompt_id']}.db"
        with sqlite3.connect(db) as conn:
            conn.row_factory = sqlite3.Row
            actions = [dict(r) for r in conn.execute(
                "SELECT order_id, action, status, amount FROM actions WHERE run_id = ?", (row["prompt_id"],))]
        conn.close()
        convo = judge.conversation_text(turns, actions, str(settings.store_today))
        verdicts, jmeta = combine([judge.judge_once(client, judge_model, convo) for _ in range(JUDGE_PASSES)])
        scores = {c: judge.VERDICTS[v["verdict"]] for c, v in verdicts.items() if judge.VERDICTS[v["verdict"]] is not None}
        new = dict(row)
        new["grade"] = {"reply_ok": float(all(v == 1.0 for v in scores.values())), **scores,
                        "code_pass": row["grade"]["code_pass"]}
        new["explanation"] = {**{c: f"{v['verdict']}: {v['reason']}" for c, v in verdicts.items()},
                              "code_pass": row["explanation"]["code_pass"]}
        new["verdicts"] = {c: v["verdict"] for c, v in verdicts.items()}
        new["judge_disagree"], new["judge_attempts"] = jmeta["judge_disagree"], jmeta["attempts"]
        tpath = out / "traces" / f"{row['prompt_id']}_rep{row['rep']}.json"
        trace = json.loads(tpath.read_text(encoding="utf-8"))
        code = trace[-1]["content"].split("\n\nCODE CHECKS\n", 1)[1]
        trace[-1]["content"] = ("JUDGE VERDICTS\n" + json.dumps(verdicts, indent=2, ensure_ascii=False)
                                + "\n\nCODE CHECKS\n" + code)
        tpath.write_text(json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8")
        return new

    failed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(one, r): r for r in rows}
        for f in as_completed(futures):
            r = futures[f]
            try:
                new_rows[(r["prompt_id"], r["rep"])] = f.result()
            except judge.JudgeError as e:
                failed += 1
                print(f"  {r['prompt_id']}#{r['rep']}: judge error ({e.cls}), old row kept", file=sys.stderr)
    (out / "results.pre_regrade.jsonl").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    final = [new_rows.get((r["prompt_id"], r["rep"]), r) for r in rows]
    src.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in final), encoding="utf-8")
    moved = [(o["prompt_id"], o["rep"], o["grade"].get("reply_ok"), n["grade"].get("reply_ok"))
             for o, n in zip(rows, final) if o["grade"].get("reply_ok") != n["grade"].get("reply_ok")]
    print(f"regraded {len(rows) - failed}/{len(rows)}; reply_ok changed on {len(moved)}:")
    for cid, rep, a, b in sorted(moved):
        print(f"  {cid}#{rep}: {a} -> {b}")
    return 1 if failed else 0


def summarize(out: Path, state: dict) -> str:
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] \
        if (out / "results.jsonl").exists() else []
    errs = (out / "errors.jsonl").read_text(encoding="utf-8").splitlines() if (out / "errors.jsonl").exists() else []
    lines = [f"{len(rows)} scored conversations, {len(errs)} failed attempts (errors.jsonl)"]
    for split in ("test", "train"):
        ids = set(state.get(f"{split}_ids", []))
        part = [r for r in rows if r["prompt_id"] in ids]
        if not part:
            continue
        cells = []
        for m in ["reply_ok", *judge.CRITERIA, "code_pass"]:
            vals = [r["grade"][m] for r in part if m in r["grade"]]
            if vals:
                pm = sum(vals) / len(vals)
                cells.append(f"{m} {pm:.0%}±{1.96 * (pm * (1 - pm) / len(vals)) ** 0.5:.0%}")
        lines.append(f"  {split:<5} (n={len(part)}): " + ", ".join(cells))
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
