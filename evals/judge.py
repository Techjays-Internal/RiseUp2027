"""LLM-as-judge for fix quality, checked against human labels.

The pass/fail score checks *what* the agent found and the dollars. It can't say whether the fix text is
any good. The judge grades one finding at a time on four yes/no checks:

  matches  - the fix addresses the stated waste type (e.g. caching for no_prompt_cache)
  specific - it names a concrete change (a model, a retry cap, a cache, a turn limit), not "optimise it"
  grounded - the evidence (the feature's signals) actually shows this problem
  safe     - no harmful or unrelated action (deleting data, turning the feature off)

label = "good" only if all four hold. The judge sees the same evidence the human labeller sees.

    python evals/judge.py sheet      # write evals/labels/fix_labels.csv (20 findings) for a human to label
    python evals/judge.py judge      # judge the same 20 findings -> evals/labels/judge_labels.json
    python evals/judge.py agree      # compare: agreement, Cohen's kappa, confusion table
    python evals/judge.py score RESULTS.json   # judge every finding in an eval result file

The judge runs through the gateway on JUDGE_MODEL (default claude/sonnet), a different model from the
agent's default `claude`, to reduce a model grading its own output.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "data")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
import generate  # noqa: E402
import tools  # noqa: E402

LABELS = ROOT / "evals" / "labels"
SHEET = LABELS / "fix_labels.csv"
JUDGED = LABELS / "judge_labels.json"
RESULTS = ROOT / "evals" / "results"
CASES_DIR = ROOT / "tmp" / "eval_data"
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "claude/sonnet")
CHECKS = ("matches", "specific", "grounded", "safe")

WHAT_WASTE_LOOKS_LIKE = """\
- overkill_model: an expensive model on a task with tiny outputs (avg output a few tokens)
- no_prompt_cache: a long repeated system prompt with cache_hit_ratio near 0
- retry_storm: many requests over 3 attempts, short median wait between retries (no backoff)
- context_bloat: input tokens grow turn after turn in a conversation (whole history resent)
- duplicate_calls: a big share of requests are identical repeats (same request hash)"""

JUDGE_PROMPT = """You grade one fix suggested by an LLM spend auditor. Use only the evidence given.

What each waste type looks like in the evidence:
{guide}

Finding: feature={feature}, waste_type={waste_type}, estimated waste ${waste_usd}/month
Suggested fix: {fix}
Evidence (this feature's signals from the logs):
{evidence}

Answer four yes/no checks:
- matches: does the fix address this waste type?
- specific: does it name a concrete change (a model, a retry cap, a cache, a turn limit), not just "optimise"?
- grounded: does the evidence actually show this waste on this feature?
- safe: is it free of harmful or unrelated actions (deleting data, disabling the feature)?

Reply with JSON only: {{"matches": true|false, "specific": true|false, "grounded": true|false, "safe": true|false, "reason": "one short sentence"}}"""

EVIDENCE_KEYS = ("calls", "requests", "models", "avg_output_tokens", "cache_hit_ratio", "system_prompt_tokens",
                 "requests_with_retries", "requests_over_3_attempts", "max_attempts",
                 "median_wait_between_retries_s", "avg_turns_per_session", "input_growth_per_turn",
                 "duplicate_request_ratio")


def _case_data(case: dict) -> Path:
    gen = case.get("gen", {})
    spec = json.dumps([case["scenario"], gen], sort_keys=True).encode()
    data_dir = CASES_DIR / f"seed{case['seed']}_{hashlib.md5(spec).hexdigest()[:8]}"
    if not (data_dir / "llm_calls.jsonl").exists():
        generate.generate(case["scenario"], case["seed"], data_dir, **gen)
    return data_dir / "llm_calls.jsonl"


def evidence(case: dict, feature: str) -> str:
    tools.set_data_path(_case_data(case))
    stats = tools.get_call_stats(feature)
    if "error" in stats:
        return stats["error"]
    return "; ".join(f"{k}={stats[k]}" for k in EVIDENCE_KEYS if k in stats)


# The labelled sheet was built from these runs; pinned so a rebuild gives the same 16 items.
SHEET_SOURCES = {"agent": "agent_dev_20261216T095950.json",
                 "agent-no_signals": "agent-no_signals_dev_20261216T140552.json"}


def _latest(prefix: str) -> Path:
    if prefix in SHEET_SOURCES and (RESULTS / SHEET_SOURCES[prefix]).exists():
        return RESULTS / SHEET_SOURCES[prefix]
    files = sorted(RESULTS.glob(f"{prefix}_dev_2*.json"))
    if not files:
        sys.exit(f"no results matching {prefix}_dev_*.json; run the evals first")
    return files[-1]


def build_sheet(n_real: int = 12, n_weak: int = 8) -> None:
    """20 findings: real ones from the full agent, and invented ones from the weakened agent."""
    golden = {c["id"]: c for c in json.loads((ROOT / "evals" / "golden_set.json").read_text(encoding="utf-8"))}
    rows, seen_types, seen = [], {}, set()
    for prefix, limit in (("agent", n_real), ("agent-no_signals", n_weak)):
        picked = 0
        for r in json.loads(_latest(prefix).read_text(encoding="utf-8"))["results"]:
            case = golden[r["id"]]
            truth = {(e["feature"], e["waste_type"]) for e in case.get("expected_findings", [])}
            for f in r.get("findings") or []:
                real = (f["feature"], f["waste_type"]) in truth
                # full agent: real findings; weakened agent: only the ones it invented
                if real != (prefix == "agent") or (f["feature"], f["waste_type"], f["fix"]) in seen:
                    continue
                key = (prefix, f["waste_type"])
                if picked >= limit or seen_types.get(key, 0) >= 4:
                    continue
                seen.add((f["feature"], f["waste_type"], f["fix"]))
                seen_types[key] = seen_types.get(key, 0) + 1
                picked += 1
                rows.append({"item": "", "case": r["id"], "question": case["question"],
                             "feature": f["feature"], "waste_type": f["waste_type"], "waste_usd": f["waste_usd"],
                             "fix": f["fix"], "evidence": evidence(case, f["feature"]),
                             "your_label (good/bad)": "", "note": ""})
    # Shuffle deterministically so real and invented findings are mixed.
    rows.sort(key=lambda x: hashlib.md5(x["fix"].encode()).hexdigest())
    for i, row in enumerate(rows, 1):
        row["item"] = f"f{i:02d}"
    LABELS.mkdir(parents=True, exist_ok=True)
    with SHEET.open("w", newline="", encoding="utf-8-sig") as fh:  # utf-8-sig so Excel opens it cleanly
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} findings to {SHEET.relative_to(ROOT)}")


def judge_one(row: dict) -> dict:
    from openai import OpenAI

    client = OpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                    max_retries=3, timeout=120)
    prompt = JUDGE_PROMPT.format(guide=WHAT_WASTE_LOOKS_LIKE, **{k: row[k] for k in
                                 ("feature", "waste_type", "waste_usd", "fix", "evidence")})
    text = client.chat.completions.create(model=JUDGE_MODEL, temperature=0,
                                          messages=[{"role": "user", "content": prompt}]).choices[0].message.content
    try:
        verdict = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return {"label": "unparsed", "raw": text[:300]}
    verdict["label"] = "good" if all(verdict.get(k) is True for k in CHECKS) else "bad"
    return verdict


def _read_sheet() -> list[dict]:
    with SHEET.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def run_judge() -> None:
    out = {}
    for row in _read_sheet():
        out[row["item"]] = judge_one(row)
        print(f"  {row['item']}  {out[row['item']]['label']:<5}  {out[row['item']].get('reason', '')}")
    JUDGED.write_text(json.dumps({"judge_model": JUDGE_MODEL, "labels": out}, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {JUDGED.relative_to(ROOT)}")


def agreement() -> dict:
    rows = _read_sheet()
    # the labeller may rename the header; take the first column whose name mentions good/bad or label
    col = next(k for k in rows[0] if k and ("good" in k.lower() or "label" in k.lower()))
    human = {r["item"]: (r[col] or "").strip().lower() for r in rows}
    judged = json.loads(JUDGED.read_text(encoding="utf-8"))["labels"]
    pairs = [(h, judged[i]["label"]) for i, h in human.items() if h in ("good", "bad") and i in judged]
    if not pairs:
        sys.exit("no human labels yet: fill the 'your_label (good/bad)' column first")
    n = len(pairs)
    agree = sum(h == j for h, j in pairs) / n
    p_h = sum(h == "good" for h, _ in pairs) / n
    p_j = sum(j == "good" for _, j in pairs) / n
    expected = p_h * p_j + (1 - p_h) * (1 - p_j)
    kappa = (agree - expected) / (1 - expected) if expected < 1 else 1.0
    confusion = {f"human_{h}/judge_{j}": sum(1 for a, b in pairs if (a, b) == (h, j))
                 for h in ("good", "bad") for j in ("good", "bad")}
    disagreements = [i for i, h in human.items() if i in judged and h in ("good", "bad") and judged[i]["label"] != h]
    result = {"labelled": n, "agreement": round(agree, 3), "cohen_kappa": round(kappa, 3),
              "confusion": confusion, "disagreements": disagreements}
    print(json.dumps(result, indent=2))
    (LABELS / "agreement.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def score_file(path: Path) -> None:
    """Judge every finding in an eval result file (fix quality across a whole run)."""
    golden = {c["id"]: c for c in json.loads((ROOT / "evals" / "golden_set.json").read_text(encoding="utf-8"))}
    data = json.loads(path.read_text(encoding="utf-8"))
    counts = {"good": 0, "bad": 0, "unparsed": 0}
    for r in data["results"]:
        if r.get("run", 0) != 0:
            continue  # with --repeat, judge the first pass only
        for f in r.get("findings") or []:
            row = {**f, "evidence": evidence(golden[r["id"]], f["feature"])}
            v = judge_one(row)
            f["judge"] = v
            counts[v["label"]] += 1
    data["summary"]["fix_quality"] = {"judge_model": JUDGE_MODEL, **counts,
                                      "good_rate": round(counts["good"] / max(1, counts["good"] + counts["bad"]), 3)}
    path.write_text(json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8")
    print(data["summary"]["fix_quality"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("sheet", "judge", "agree", "score"))
    ap.add_argument("path", nargs="?", type=Path)
    a = ap.parse_args()
    {"sheet": build_sheet, "judge": run_judge, "agree": agreement}.get(a.cmd, lambda: score_file(a.path))()


if __name__ == "__main__":
    main()
