"""Command line: luna scenes | clashes | run | apply | web."""
from __future__ import annotations

import argparse
import json
import sys

from . import geometry, trace
from .scene import list_scene_ids, load_scene


def _fmt_edit(e) -> str:
    """One edit as a short readable line."""
    if not isinstance(e, dict):
        return str(e)
    op = e.get("op")
    if op == "move":
        parts = [f"{k} {e[k]:+d} mm" for k in ("dx", "dy", "dz") if isinstance(e.get(k), int) and e[k]]
        return f"move {e.get('element')} " + (", ".join(parts) or "by 0 mm")
    if op == "resize":
        return f"resize {e.get('element')} to {e.get('width')} x {e.get('height')} mm (width x height)"
    if op == "opening":
        return f"cut a web opening in {e.get('host')} for {e.get('through')}"
    return json.dumps(e)


def _print_clashes(scene) -> None:
    clashes = geometry.detect(scene)
    if not clashes:
        print("No clashes.")
        return
    rows = [("ID", "KIND", "ELEMENT A", "ELEMENT B", "GAP", "NEED", "OVERLAP dx,dy,dz")]
    for c in clashes:
        rows.append((c.id, c.kind, f"{c.a} {scene.elements[c.a].name}", f"{c.b} {scene.elements[c.b].name}",
                     f"{c.gap_mm}", f"{c.required_mm}", ",".join(map(str, c.overlap_mm)) if c.overlap_mm else "-"))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for n, r in enumerate(rows):
        print("  ".join(v.ljust(widths[i]) for i, v in enumerate(r)).rstrip())
        if n == 0:
            print("  ".join("-" * w for w in widths))
    print(f"{len(clashes)} clash(es). Gaps and clearances in mm.")


def _print_options(submission: dict) -> None:
    for i, opt in enumerate(submission.get("options") or [], start=1):
        print(f"\nOption {i}: {opt.get('title', '')}")
        for e in opt.get("edits", []):
            print(f"    - {_fmt_edit(e)}")
        if opt.get("why"):
            print(f"    why: {opt['why']}")


# ---------------------------------------------------------------- commands

def cmd_scenes(args) -> int:
    for sid in list_scene_ids():
        try:
            s = load_scene(sid)
            print(f"{sid}  {len(geometry.detect(s))} clash(es)  {s.title}")
        except Exception as ex:  # one bad file should not hide the others
            print(f"{sid}  (could not load: {ex})")
    return 0


def cmd_clashes(args) -> int:
    s = load_scene(args.scene)
    print(f"{s.id}: {s.title}\n{s.description}\nCeiling void z {s.void_bottom}-{s.void_top} mm\n")
    _print_clashes(s)
    return 0


def cmd_run(args) -> int:
    from .runner import run_agent

    r = run_agent(args.scene, args.request, mode=args.mode, max_steps=args.max_steps, echo=True)
    print()
    if r.error:
        print(f"Error: {r.error}")
    sub = r.submission
    if sub is None:
        print(f"No answer submitted (stopped: {r.stopped_reason}).")
    else:
        print(f"Verdict: {sub['verdict']}" + (f" for clash {sub['clash_id']}" if sub.get("clash_id") else ""))
        print(f"Luna: {sub['message']}")
        _print_options(sub)
    print(f"\nrun_id: {r.run_id}  ({r.steps} steps, {r.model_calls} model calls, {r.tool_calls} tool calls, "
          f"tokens {r.input_tokens} in / {r.output_tokens} out, {r.latency_ms / 1000:.1f} s)")
    if sub and sub.get("options"):
        print(f"To apply one: luna apply {r.run_id} --option 1")
    return 0 if r.stopped_reason == "submitted" else 1


def cmd_apply(args) -> int:
    from .runner import load_result, result_path

    try:
        result = load_result(args.run_id)
    except FileNotFoundError:
        print(f"No result file {result_path(args.run_id)}. Check the run_id (see runs/).")
        return 1
    sub = result.get("submission") or {}
    options = sub.get("options") or []
    if sub.get("verdict") != "fixed" or not options:
        print(f"Run {args.run_id} has no fix to apply (verdict {sub.get('verdict')}).")
        return 1
    if not 1 <= args.option <= len(options):
        print(f"Option must be between 1 and {len(options)}.")
        return 1
    opt = options[args.option - 1]

    # Check again with geometry on a freshly loaded scene before anything changes.
    scene = load_scene(result["scene_id"])
    clash = geometry.clash_by_id(scene, sub["clash_id"])
    if clash is None:
        print(f"Clash {sub['clash_id']} no longer exists in scene {scene.id}. Nothing to apply.")
        return 1
    check = geometry.verify(scene, clash.a, clash.b, opt["edits"])
    print(f"Option {args.option}: {opt.get('title', '')}  (clash {clash.id}: {clash.a} vs {clash.b})")
    for e in opt["edits"]:
        print(f"    - {_fmt_edit(e)}")
    print(f"Re-check: {check['summary']}")
    if not check["ok"]:
        print("This option no longer verifies. Not applying it.")
        return 1

    try:
        answer = input(f"Apply option {args.option} to scene {scene.id}? This changes the model. [y/N] ")
    except EOFError:
        answer = ""
    if not sys.stdin.isatty():  # piped answer: the terminal did not echo a newline
        print(answer.strip())
    if answer.strip().lower() not in ("y", "yes"):
        print("Aborted. Nothing was changed.")
        return 1

    edited, violations, _ = geometry.apply_edits(scene, opt["edits"])
    if violations:  # verify passed, so this should not happen
        print(f"Edits broke a rule while applying: {violations}. Nothing was written.")
        return 1
    out = trace.RUNS_DIR / f"{args.run_id}.applied.json"
    out.write_text(json.dumps(edited.to_dict(), indent=2) + "\n")
    print(f"Applied. Edited scene written to {out}\n\nClashes that remain:")
    _print_clashes(edited)
    return 0


def cmd_web(args) -> int:
    try:
        from .web.app import serve
    except ImportError as ex:
        print(f"The web UI is not available yet ({ex}).")
        return 1
    serve()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="luna", description="Luna suggests clash fixes; the geometry code checks them.")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("scenes", help="list the scenes").set_defaults(fn=cmd_scenes)

    c = sub.add_parser("clashes", help="table of clashes in a scene")
    c.add_argument("scene", help="scene id, e.g. S01")
    c.set_defaults(fn=cmd_clashes)

    r = sub.add_parser("run", help="run the agent on a request")
    r.add_argument("scene", help="scene id, e.g. S01")
    r.add_argument("request", help='what to do, e.g. "Fix clash C1"')
    r.add_argument("--mode", choices=["raw", "graph"], default="graph", help="raw loop or LangGraph agent")
    r.add_argument("--max-steps", type=int, default=None, help="cap on model calls (default LUNA_MAX_STEPS)")
    r.set_defaults(fn=cmd_run)

    a = sub.add_parser("apply", help="apply one verified option from a run (asks for confirmation)")
    a.add_argument("run_id")
    a.add_argument("--option", type=int, required=True, help="option number, 1-based")
    a.set_defaults(fn=cmd_apply)

    sub.add_parser("web", help="start the web UI").set_defaults(fn=cmd_web)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        code = args.fn(args)
    except FileNotFoundError as ex:
        print(f"Not found: {ex.filename or ex}")
        code = 1
    except (RuntimeError, ValueError) as ex:
        print(f"Error: {ex}")
        code = 1
    sys.exit(code)
