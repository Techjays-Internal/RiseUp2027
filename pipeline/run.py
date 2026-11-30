"""Run one load's emails through the LangGraph pipeline: mask -> guard -> keep/skip -> invoice -> intent -> summary.

    python -m pipeline.run examples/load_thread.json

Masking happens first, on this machine; every later step (and the local model) sees only masked
text. Prints a trace of what each step decided and how long it took.
"""

from __future__ import annotations

import json
import sys
import time

from .graph import run_load
from .llm import LocalLLM
from .mask import mask_text, org_code


def mask_email(e: dict) -> dict:
    dom = (e.get("from") or "").split("@")[-1].lower()
    return {"date": e.get("date"), "sender": org_code(dom), "subject": mask_text(e.get("subject") or "", dom),
            "body": mask_text(e.get("body") or "", dom), "files": [mask_text(f, dom) for f in e.get("files") or []],
            "domain_tag": f"dom_{org_code(dom)}"}


def run(emails: list[dict], llm: LocalLLM, keep_skip_threshold: float = 0.9) -> dict:
    """Runs the LangGraph pipeline in pipeline/graph.py on one load's emails."""
    return run_load([{"date": e.get("date", ""), "sender": e.get("from", ""), "subject": e.get("subject", ""),
                      "body": e.get("body", ""), "files": e.get("files") or []} for e in emails], llm, keep_skip_threshold)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "examples/load_thread.json"
    emails = json.load(open(path, encoding="utf-8"))["emails"]
    llm = LocalLLM()
    print(f"model: {llm.model_name()} (local)\n")
    out = run(emails, llm)
    for s in out["rows"]:
        extra = " ".join(f"{k}={s[k]}" for k in ("p_skip", "p_invoice", "p_new_load") if k in s)
        print(f"- {s['masked']['subject'][:60]:60} -> {s['route']:30} {extra}  ({s['ms'] / 1000:.1f} s)")
    print(f"\nsummary ({out['summary_ms'] / 1000:.0f} s):")
    for k, v in out["summary_restored"].items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
