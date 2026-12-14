"""Reads agent traces (``YYYYMMDD-HHMMSS-<agent>[-n].jsonl``) into run summaries."""
import json
import re
from datetime import datetime
from pathlib import Path

from standup_copilot.domain.entities.trust import AgentRun
from standup_copilot.domain.repositories.trust_sources import RunLogReader

_NAME = re.compile(r"^(\d{8}-\d{6})-([a-z_]+?)(?:-\d+)?\.jsonl$")


class JsonlRunLog(RunLogReader):
    def __init__(self, trace_dir: Path) -> None:
        self._dir = Path(trace_dir)

    def list_runs(self) -> list[AgentRun]:
        runs = []
        for path in sorted(self._dir.glob("*.jsonl")):
            m = _NAME.match(path.name)
            if not m:
                continue
            try:
                runs.append(self._read(path, m.group(2),
                                       datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")))
            except OSError:
                continue
        return runs

    @staticmethod
    def _read(path: Path, agent: str, started: datetime) -> AgentRun:
        calls = tools = t_in = t_out = latency = errors = retries = outages = 0
        accepted = False
        rejections: list[str] = []
        call_tokens: list[tuple[int, int]] = []
        run_error = ""
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue  # a torn last line from a crashed run
            if not isinstance(e, dict):
                continue
            kind = e.get("kind")
            calls += kind == "model"
            tools += kind == "tool"
            errors += kind == "error"
            t_in += e.get("tokens_in") or 0
            t_out += e.get("tokens_out") or 0
            latency += e.get("latency_ms") or 0
            if kind == "model":
                call_tokens.append((e.get("tokens_in") or 0, e.get("tokens_out") or 0))
            if kind == "error":
                text = str(e.get("error") or "")
                if e.get("name") == "run":
                    run_error = text
                elif text.startswith("retry "):
                    retries += 1
                elif e.get("name") == "model":
                    outages += 1
            if kind == "submit":
                if e.get("error") is None and e.get("output") == "ok":
                    accepted = True
                else:
                    rejections.append(str(e.get("error") or e.get("output")))
        return AgentRun(agent, started, calls, tools, t_in, t_out, latency, accepted,
                        tuple(rejections), errors, retries=retries, outages=outages,
                        run_error=run_error, call_tokens=tuple(call_tokens))
