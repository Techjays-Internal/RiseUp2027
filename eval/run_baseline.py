#!/usr/bin/env python3
"""Run the LLM-only baseline: the same pack and the same section headings, with no compute step, no checker and
no rules, and mark it on the same scoreboard.

The model works in a clean folder outside the repo (a copy of data/ only), so it sees no skill, no CLAUDE.md and
no scripts. Its page is copied to runs/baseline/ and marked.

Usage
  python eval/run_baseline.py                    run it (needs a signed-in claude command line)
  python eval/run_baseline.py --model sonnet     the same on another model
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parent / "week2-baseline-workspace"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=None)
    ap.add_argument("--run", default="baseline")
    args = ap.parse_args()
    if WORK.exists():
        shutil.rmtree(WORK)
    shutil.copytree(ROOT / "data", WORK / "data")
    (WORK / "out").mkdir()
    settings = {"permissions": {"allow": ["Read(./data/**)", "Edit(./out/**)", "Write(./out/**)"],
                                "deny": ["Read(../**)", "Bash(*)"]}}
    (WORK / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    prompt = (ROOT / "eval" / "baseline-prompt.md").read_text(encoding="utf-8")
    cmd = ["claude", "-p", prompt, "--settings", "settings.json", "--output-format", "text"]
    if args.model:
        cmd += ["--model", args.model]
    print("Running the baseline in", WORK)
    proc = subprocess.run(cmd, cwd=WORK, capture_output=True, text=True, encoding="utf-8", shell=sys.platform == "win32")
    print(proc.stdout[-2000:])
    page = WORK / "out" / "steerco-internal.md"
    if not page.exists():
        print("No page written:", proc.stderr[-2000:])
        return 1
    run = ROOT / "runs" / args.run
    run.mkdir(parents=True, exist_ok=True)
    shutil.copy(page, run / "steerco-internal.md")
    label = "LLM-only baseline" + (f" ({args.model})" if args.model else "")
    return subprocess.run([sys.executable, str(ROOT / "eval" / "run_eval.py"), str(run), "--label", label]).returncode


if __name__ == "__main__":
    sys.exit(main())
