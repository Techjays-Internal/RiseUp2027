"""Trajectory checks: was the *path* sensible, not just the answer?

* right tools: a seeded tracker must be looked up before submitting (otherwise
  updates are guesses); research must search or read before answering, and in
  particular before claiming there is no record;
* order: every lookup happens before the final, accepted submission;
* no wasted steps: no identical tool call twice, no rejected submission, and no more
  model calls than the task needs.
"""
import json
from dataclasses import dataclass, field

from standup_copilot.domain.repositories.trace_reader import TraceStep

TRACKER_TOOLS = {"search_tracker", "list_open_items"}
ARCHIVE_TOOLS = {"search_meetings", "read_meeting", "list_meetings"}
MAX_EXTRACTION_MODEL_CALLS = 4  # lookups + submit; a clean run takes 2-3
MAX_RESEARCH_MODEL_CALLS = 8


@dataclass
class Trajectory:
    lookup_needed: bool = False
    lookup_before_submit: bool = True
    repeats: int = 0
    rejected_submits: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


def _key(step: TraceStep) -> str:
    return step.name + json.dumps(step.input, sort_keys=True, default=str)


def _common(steps: list[TraceStep], lookup_tools: set[str], lookup_needed: bool,
            max_model_calls: int, need_label: str) -> Trajectory:
    t = Trajectory(lookup_needed=lookup_needed)
    seen: set[str] = set()
    looked = False
    accepted_at = None
    for n, s in enumerate(steps):
        if s.kind == "model":
            t.model_calls += 1
        elif s.kind == "tool":
            t.tool_calls += 1
            if s.name in lookup_tools:
                looked = True
            k = _key(s)
            t.repeats += k in seen
            seen.add(k)
        elif s.kind == "submit":
            if s.error is None and s.output == "ok":
                accepted_at = accepted_at if accepted_at is not None else n
                t.lookup_before_submit = looked
            else:
                t.rejected_submits += 1
    if lookup_needed and not t.lookup_before_submit:
        t.issues.append(f"no {need_label} lookup before submitting")
    if t.repeats:
        t.issues.append(f"{t.repeats} repeated identical tool call(s)")
    if t.rejected_submits:
        t.issues.append(f"{t.rejected_submits} rejected submission(s)")
    if t.model_calls > max_model_calls:
        t.issues.append(f"{t.model_calls} model calls (more than {max_model_calls})")
    if accepted_at is not None and any(s.kind == "tool" for s in steps[accepted_at + 1:]):
        t.issues.append("tool calls after the accepted submission")
    return t


def check_extraction(steps: list[TraceStep], tracker_seeded: bool) -> Trajectory:
    return _common(steps, TRACKER_TOOLS, tracker_seeded, MAX_EXTRACTION_MODEL_CALLS,
                   "tracker")


def check_research(steps: list[TraceStep]) -> Trajectory:
    return _common(steps, ARCHIVE_TOOLS, True, MAX_RESEARCH_MODEL_CALLS, "meeting")
