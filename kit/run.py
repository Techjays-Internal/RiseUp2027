"""Pipeline: SOW -> facts (model, checked) -> staffing plan (code) -> scorecards
and onboarding (model, checked) -> Markdown pack.

Usage:
    python -m kit.run inputs/sow-halvern-claims.md
    python -m kit.run inputs/sow-halvern-claims.md --model haiku --out runs/haiku-halvern
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from . import llm
from .check import check_facts, check_pack
from .render import render
from .schemas import Facts, Pack
from .sizing import size

PROMPTS = Path(__file__).parent / "prompts"
MAX_ROUNDS = 4


def _p(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _short_validation(e: ValidationError) -> str:
    out = []
    for err in e.errors()[:15]:
        loc = ".".join(str(x) for x in err["loc"])
        out.append(f"- {loc}: {err['msg']}")
    return "\n".join(out)


def _loop(stage, base_prompt, system, model, log, validate, trace):
    """Ask, validate (schema + checker), feed failures back, up to MAX_ROUNDS."""
    prompt = base_prompt
    last_answer = ""
    for rnd in range(1, MAX_ROUNDS + 1):
        answer = llm.ask(prompt, system, model, log, label=f"{stage}#{rnd}")
        last_answer = answer
        try:
            data = llm.parse_json(answer)
            obj, fails = validate(data)
        except ValidationError as e:
            obj, fails = None, ["Schema errors:\n" + _short_validation(e)]
        except ValueError as e:
            obj, fails = None, [f"Could not read your JSON: {e}"]
        trace.append({"stage": stage, "round": rnd, "failures": fails})
        if not fails:
            return obj, rnd
        prompt = (base_prompt + "\n\nYOUR PREVIOUS ANSWER:\n" + answer[:20000] +
                  "\n\nIT FAILED THESE CHECKS. Fix every one and return the full corrected JSON object:\n- " +
                  "\n- ".join(fails))
    raise RuntimeError(f"{stage}: still failing checks after {MAX_ROUNDS} rounds: {trace[-1]['failures'][:5]}\nLast answer starts: {last_answer[:300]}")


def run(sow_path: Path, out_dir: Path, model: str = "sonnet") -> dict:
    sow_text = sow_path.read_text(encoding="utf-8")
    sow_id = sow_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    log = llm.CallLog()
    trace: list[dict] = []

    # Stage 1: facts
    ext_prompt = _p("extract.md").replace("{sow_id}", sow_id).replace("{sow_text}", sow_text)

    def v_facts(data):
        data["sow_id"] = sow_id
        f = Facts.model_validate(data)
        return f, check_facts(f, sow_text)

    facts, r1 = _loop("extract", ext_prompt, _p("extract_system.md"), model, log, v_facts, trace)
    (out_dir / "facts.json").write_text(facts.model_dump_json(indent=2), encoding="utf-8")

    # Stage 2: staffing plan (code only)
    plan = size(facts)
    (out_dir / "staffing_plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    # Stage 3: scorecards + onboarding
    w_prompt = (_p("write.md").replace("{sow_id}", sow_id)
                .replace("{facts_json}", facts.model_dump_json(indent=1))
                .replace("{plan_json}", plan.model_dump_json(indent=1)))

    def v_pack(data):
        data["sow_id"] = sow_id
        p = Pack.model_validate(data)
        return p, check_pack(p, facts, plan, sow_text)

    pack, r3 = _loop("write", w_prompt, _p("write_system.md"), model, log, v_pack, trace)
    (out_dir / "pack.json").write_text(pack.model_dump_json(indent=2), encoding="utf-8")

    meta = {"generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "model": model}
    (out_dir / "team-sizing-pack.md").write_text(render(facts, plan, pack, meta), encoding="utf-8")
    summary = {
        "sow_id": sow_id, "model": model, "status": plan.status,
        "extract_rounds": r1, "write_rounds": r3, "llm_calls": len(log.calls),
        "cost_usd": log.cost_usd, "seconds": round(sum(c["seconds"] for c in log.calls), 1),
        "total_person_weeks": plan.total_person_weeks, "budget_variance_pct": plan.budget_variance_pct,
        "roles": [r.role_family for r in plan.roles],
    }
    (out_dir / "run_log.json").write_text(json.dumps({"summary": summary, "checks": trace, "calls": log.calls}, indent=2), encoding="utf-8")
    return summary


def _safe_console():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None):
    _safe_console()
    ap = argparse.ArgumentParser(description="Turn a SOW into a staffing plan, interview scorecards and onboarding milestones.")
    ap.add_argument("sow", type=Path, help="SOW as a Markdown or text file (see INPUTS.md)")
    ap.add_argument("--model", default="sonnet", help="Claude model alias for `claude -p` (default: sonnet)")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: runs/<sow-name>)")
    a = ap.parse_args(argv)
    out = a.out or Path("runs") / a.sow.stem
    try:
        s = run(a.sow, out, a.model)
    except (llm.LLMError, RuntimeError) as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    print(json.dumps(s, indent=2))
    print(f"\nPack written to {out / 'team-sizing-pack.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
