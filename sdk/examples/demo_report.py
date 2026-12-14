"""Summarise example-agent span files (OTLP/JSON lines) for ``make demo-M01``.

uv run python sdk/examples/demo_report.py out/langgraph_agent.jsonl out/custom_loop_agent.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from telltale_core.manifest import load_manifest
from telltale_core.normalize import otlp_attributes

MANIFEST = Path(__file__).resolve().parent / "telltale.yaml"


def load_spans(path: Path) -> list[dict]:
    spans = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        for rs in json.loads(line).get("resourceSpans", []):
            for ss in rs.get("scopeSpans", []):
                for s in ss.get("spans", []):
                    s["attrs"] = otlp_attributes(s.get("attributes", []))
                    spans.append(s)
    spans.sort(key=lambda s: int(s.get("startTimeUnixNano", 0)))
    return spans


def dots(label: str, width: int = 20) -> str:
    return f"{label} {'.' * max(3, width - len(label) - 1)}"


def report(path: Path, names: dict[str, str]) -> list[str]:
    spans = load_spans(path)
    out: list[str] = []
    if not spans:
        return [f"{dots(path.stem)} 0 spans"]
    sessions = {
        (s["attrs"].get("gen_ai.conversation.id"), s["attrs"].get("telltale.session.source"))
        for s in spans
    }
    sid, source = sorted(sessions, key=lambda x: str(x))[0]
    shown = sid if source != "generated" else f"{str(sid)[:4]}…"
    extra = f" (+{len(sessions) - 1} more)" if len(sessions) > 1 else ""
    out.append(f"{dots(path.stem)} {len(spans)} spans  session={shown} ({source}){extra}")

    seen: set[tuple[str, str]] = set()
    for s in spans:
        a = s["attrs"]
        ep, etype = a.get("telltale.endpoint.id", ""), a.get("telltale.event.type", "")
        if ep not in names or (ep, etype) in seen:
            continue
        seen.add((ep, etype))
        if etype == "llm_call":
            tin = a.get("gen_ai.usage.input_tokens", "?")
            tout = a.get("gen_ai.usage.output_tokens", "?")
            detail = f"in={tin} out={tout}"
        else:
            ms = (int(s["endTimeUnixNano"]) - int(s["startTimeUnixNano"])) / 1e6
            detail = f"{ms:.0f} ms"
        out.append(f"  {ep} {names[ep]:<32} {etype:<10} {detail}")

    for s in spans:
        recs = s["attrs"].get("telltale.redactions")
        for rec in json.loads(recs) if recs else []:
            if rec["field"] in ("input", "output"):
                placeholder = f"[SECRET:{rec['type']}:{rec['hash']}]"
                out.append(f"  redactions: {rec['type']} in {rec['field']} → {placeholder}")
                break
        else:
            continue
        break

    unfitted = [s for s in spans if s["attrs"].get("telltale.endpoint.id") == "unfitted"]
    frames = []
    for s in unfitted:
        raw = s["attrs"].get("telltale.unfitted.frame")
        if raw:
            f = json.loads(raw)
            frames.append(f"{f['file']}:{f['function']}:{f['line']}")
    if unfitted:
        where = ", ".join(sorted(set(frames))) or "no repo frame"
        out.append(f"  {len(unfitted)} unfitted span{'s' if len(unfitted) > 1 else ''}: {where}")
    return out


def main(argv: list[str]) -> int:
    manifest = load_manifest(MANIFEST)
    names = {e.id: e.name for e in manifest.endpoints}
    for arg in argv:
        for line in report(Path(arg), names):
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
