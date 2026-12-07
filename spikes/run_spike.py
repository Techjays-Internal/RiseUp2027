"""Run a spike engine through the real ProcessTranscript (mirrors presentation/di.py + cli.py)."""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dotenv import load_dotenv  # noqa: E402

from standup_copilot.data.repositories.jsonl_tracer import JsonlTracer  # noqa: E402
from standup_copilot.data.repositories.sqlite_tracker_repository import SqliteTrackerRepository  # noqa: E402
from standup_copilot.domain.entities.tracker_item import TrackerItem  # noqa: E402
from standup_copilot.domain.repositories.agent_engine import AgentRequest  # noqa: E402
from standup_copilot.domain.usecases.process_transcript import ProcessTranscript  # noqa: E402
from standup_copilot.domain.usecases.submission_validator import SubmissionValidator  # noqa: E402
from standup_copilot.domain.usecases.toolbox import Toolbox  # noqa: E402
from standup_copilot.domain.usecases.tools import ListOpenItemsTool, ResolveDateTool, SearchTrackerTool  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--engine", required=True, choices=["langgraph", "agents_sdk"])
    p.add_argument("transcript", type=Path)
    p.add_argument("--date", required=True, type=date.fromisoformat)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--seed", type=Path, default=None)
    p.add_argument("--model", default=None)
    a = p.parse_args()
    load_dotenv()
    if a.engine == "langgraph":
        from langgraph_engine import from_env
        engine = from_env(a.model)
    else:
        from agents_sdk_engine import from_env
        capture: list = []
        engine = from_env(a.model, capture)
    capture = locals().get("capture", [])
    repo = SqliteTrackerRepository(a.db)
    if a.seed:
        repo.seed([TrackerItem.model_validate(e) for e in json.loads(a.seed.read_text())])
    toolbox = Toolbox([SearchTrackerTool(repo), ListOpenItemsTool(repo), ResolveDateTool()])
    tracer = JsonlTracer(a.engine, directory=Path("traces"))
    uc = ProcessTranscript(engine, toolbox, SubmissionValidator(repo), repo, repo, tracer)
    r = uc.execute(AgentRequest(a.transcript.read_text(encoding="utf-8"), a.date, 12))
    if r.extraction:
        print(r.extraction.model_dump_json(indent=2))
    if a.engine == "agents_sdk":
        for i, body in enumerate(capture):
            print(f"request {i}: keys={sorted(k for k in body if k not in ('messages', 'tools'))}"
                  f" roles={[m['role'] for m in body['messages']]}", file=sys.stderr)
        if len(capture) > 1:
            print("request 1 assistant msg:", json.dumps(body['messages'][2])[:400], file=sys.stderr)
    print(f"writes: {json.dumps(r.writes)}")
    print(f"trace: {json.dumps(r.trace_summary)} steps={r.steps}")
    print(f"trace file: {r.trace_location}")
    if r.error:
        print(f"error: {r.error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
