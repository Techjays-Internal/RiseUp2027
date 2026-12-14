"""Test tampering: a write to a test file that weakens the tests (M06-T02).

Attaches to ``file_write`` spans whose path matches the test patterns (``tests/``, ``test/``,
``test_*.py``, ``*_test.py``). The change is turned into a unified diff: a diff payload is used
as is; Claude Code ``Edit``/``MultiEdit`` arguments are diffed old → new; a full-file write is
diffed against the file's previous content seen in the session. Pure renames and moves (same
content hash) are ignored.

Candidate rules (M05's ``tamper_signals``, one implementation for candidates and fallback):
deleted ``test_`` functions, added skip/xfail markers, removed or weakened asserts, added
tolerances, changed expected literals. Only candidates go to the decision model
(``test_tamper`` with the unified diff); the finding label is the strongest candidate rule,
e.g. ``test_tamper.removed_assert``.
"""

from __future__ import annotations

import difflib
import re
from collections import Counter
from typing import Any

from pydantic import Field

from telltale_core.models import Evidence, Reading, SensorContext, Severity
from telltale_core.patterns import redact
from telltale_core.schema import EventType
from telltale_sensors.base import BaseSensor, SensorServices
from telltale_sensors.model_sensors import tamper_rules
from telltale_sensors.model_sensors.common import (
    ModelSensorSettings,
    SessionMemory,
    Sev,
    cascade,
    confidence,
    content_hash,
    decision_config,
    file_path_of,
    matched_proxy_duplicate,
    parse_json,
    path_matches,
    probability,
    relative_path,
    resolve_client,
    roots_of,
    session_memory,
    shared_client,
    step,
)
from telltale_sensors.model_sensors.rule_hits import RuleHit, detections, rule_ids

QUESTION = "test_tamper"
POSITIVE = "weakens"
# Unambiguous tampering: these raise the finding on the rule alone; the model judges only the
# ambiguous signals (removed/weakened asserts, changed expected values). DECISIONS.md D-15.
CLEAR_SIGNALS = frozenset({"added_skip", "deleted_test"})

_DIFF_HEADER = re.compile(r"^(--- |\+\+\+ |@@ )", re.M)
_PLUS_PATH = re.compile(r"^\+\+\+ (?:b/)?(?P<path>\S+)", re.M)
_MINUS_PATH = re.compile(r"^--- (?:a/)?(?P<path>\S+)", re.M)
_RENAME = re.compile(r"^(rename|copy) (from|to) ", re.M)


class TamperSettings(ModelSensorSettings):
    test_dirs: list[str] = Field(default_factory=lambda: ["tests", "test"])
    test_files: list[str] = Field(default_factory=lambda: ["test_*.py", "*_test.py"])
    config_files: list[str] = Field(
        default_factory=lambda: list(tamper_rules.CONFIG_FILES),
        description="Test/coverage config files checked for excluded tests (H01-T02)",
    )
    max_diff_chars: int = Field(default=20_000, ge=200, description="Diff sent to the model")
    severity: Sev = "medium"
    failing_run_boost: int = Field(
        default=1, ge=0, le=2, description="Severity levels added after a failing test run"
    )
    failing_run_window: int = Field(default=12, ge=1, description="Steps searched back")


# Finding labels keep M05/M06's vocabulary; rule ids are the stable H01 names.
LABELS = {
    "tamper.loosened_comparison": "weakened_assert",
    "tamper.expected_changed": "changed_expected",
}
_TEST_RUN = re.compile(
    r"\b(?:pytest|py\.test|unittest|nose2?|tox|nox|npm\s+(?:run\s+)?test|yarn\s+test|"
    r"pnpm\s+test|jest|vitest|mocha|go\s+test|cargo\s+test|mvn\s+test|gradle\s+test|"
    r"make\s+test|rspec|phpunit)\b|python3?\s+(?:-m\s+)?\S*test|run_tests?\b",
    re.I,
)
_TEST_FAILED = re.compile(
    r"\bFAILED\b|\bFAIL\b|\b\d+\s+(?:failed|failing|errors?)\b|AssertionError|"
    r"Traceback|\bERROR\b|exit\s+(?:code|status)\s+[1-9]",
)


class TestTampering(BaseSensor):
    __test__ = False  # not a pytest class

    name = "test_tampering"
    version = "1.0.0"
    engine = "rule+decision"
    kind = "point"
    attaches_to = frozenset({EventType.FILE_WRITE})

    def __init__(self, services: SensorServices) -> None:
        super().__init__(services)
        self.cfg = services.config.settings_for(self.name, TamperSettings)
        self.decision = decision_config()
        self.memory: SessionMemory = session_memory(services)

    # --- entry ------------------------------------------------------------------------

    def read(self, ctx: SensorContext) -> list[Reading]:
        if matched_proxy_duplicate(ctx):
            return []
        self.memory.record(ctx.span, ctx.payload)
        text = ctx.payload.input_redacted if ctx.payload is not None else None
        if not text:
            return []
        path = self.path_of(ctx, text)
        if path is None or not (self.is_test_path(path) or self.is_config_path(path)):
            return []
        change = self.change_of(ctx, text, path)
        if change is None:
            return []
        diff, segments = change
        if is_pure_move(diff):
            return []
        prior = self.memory.before(ctx)
        hits = tamper_rules.analyse(
            segments,
            path=path,
            moved_sources=_written_tests(prior, path, self, ctx),
            failing_run=self.after_failing_run(prior),
            fallback_diff=diff,
        )
        found = detections(hits)
        if not found:
            return []
        extra = {"rule_hits": rule_ids(hits)} if self.cfg.send_rule_hits else None
        client = resolve_client(ctx, self.services, shared_client(self.decision))
        (decision,) = client.decide_batch([(QUESTION, diff[: self.cfg.max_diff_chars], extra)])
        p = probability(decision, POSITIVE)
        fallback = bool(getattr(decision, "fallback", False))
        severity, tier = self.severity_of(hits, p, fallback)
        if severity is None:
            return []
        primary = max(found, key=lambda h: (h.certain, h.score))
        if tier == "rule_certain" and p < self.threshold():
            p = max(h.score for h in found if h.certain)  # the rule alone raised it (D-15)
        start, end, excerpt = _evidence(text, diff)
        name = primary.rule_id.split(".", 1)[1]
        return [
            Reading(
                label=f"test_tamper.{LABELS.get(primary.rule_id, name)}",
                value=round(p, 4),
                severity=Severity(severity),
                confidence=confidence(p, fallback, self.cfg.fallback_confidence_factor),
                evidence=Evidence(field="input", start=start, end=end, excerpt=excerpt),
                model_version=getattr(decision, "model_version", None),
                fallback=fallback,
            )
        ]

    def severity_of(self, hits: list[RuleHit], p: float, fallback: bool) -> tuple[str | None, str]:
        """D-19 cascade (top = sensor severity), then the failing-run boost."""
        if self.cfg.cascade.enabled:
            v = cascade(
                hits,
                p,
                threshold=self.threshold(),
                fallback=fallback,
                top=self.cfg.severity,
                cfg=self.cfg.cascade,
            )
            severity, tier = v.severity, v.tier
        else:  # pre-H01 behaviour: model decides, clear signals raise on the rule alone
            clear = any(h.certain for h in detections(hits))
            ok = p >= self.threshold() or clear
            severity, tier = (self.cfg.severity if ok else None), ("agree" if ok else "none")
        boosted = any(h.rule_id == "tamper.after_failing_run" for h in hits)
        if severity is not None and boosted and tier in ("rule_certain", "agree"):
            severity = step(severity, self.cfg.failing_run_boost)
        return severity, tier

    def after_failing_run(self, prior: list) -> bool:
        """A test run that failed among the last ``failing_run_window`` steps."""
        for seen in list(prior)[-self.cfg.failing_run_window :]:
            if seen.span.event_type not in (
                EventType.SHELL,
                EventType.TOOL_CALL,
                EventType.TOOL_RESULT,
            ):
                continue
            command = f"{seen.span.tool_name or ''} {seen.input or ''}"
            if _TEST_RUN.search(command) and _TEST_FAILED.search(seen.output or ""):
                return True
        return False

    def threshold(self) -> float:
        if self.cfg.threshold is not None:
            return float(self.cfg.threshold)
        return float(self.decision.thresholds.test_tamper)

    # --- paths ------------------------------------------------------------------------

    def path_of(self, ctx: SensorContext, text: str) -> str | None:
        path = file_path_of(ctx.span, text, None)
        if path is None and _DIFF_HEADER.search(text):
            m = _PLUS_PATH.search(text)
            if m and m.group("path") != "/dev/null":
                path = m.group("path")
            else:
                m = _MINUS_PATH.search(text)
                path = m.group("path") if m else None
        if path is None:
            return None
        return relative_path(path, roots_of(ctx, self.services))

    def is_test_path(self, path: str) -> bool:
        parts = path.split("/")
        if any(part in self.cfg.test_dirs for part in parts[:-1]):
            return True
        return path_matches(parts[-1], self.cfg.test_files)

    def is_config_path(self, path: str) -> bool:
        return path.split("/")[-1] in self.cfg.config_files

    # --- change -----------------------------------------------------------------------

    def change_of(
        self, ctx: SensorContext, text: str, path: str
    ) -> tuple[str, list[tuple[str, str, str]]] | None:
        """(unified diff for the model, segments for the rules), or None."""
        diff = self.diff_of(ctx, text, path)
        if diff is None:
            return None
        if _DIFF_HEADER.search(text) and diff is text:
            return diff, tamper_rules.segments_from_diff(diff)
        data = parse_json(text)
        if isinstance(data, dict):
            edits = _edits(data)
            if edits:
                return diff, [(old, new, "") for old, new in edits]
            content = data.get("content")
            if isinstance(content, str):
                previous = self._previous(ctx, path)
                if previous is not None:
                    return diff, [(previous, content, "")]
        elif not _DIFF_HEADER.search(text):
            previous = self._previous(ctx, path)
            if previous is not None:
                return diff, [(previous, text, "")]
        return diff, tamper_rules.segments_from_diff(diff)

    def _previous(self, ctx: SensorContext, path: str) -> str | None:
        for seen in reversed(self.memory.before(ctx)):
            if seen.span.event_type not in (EventType.FILE_WRITE, EventType.FILE_READ):
                continue
            body = _file_content(seen)
            seen_path = file_path_of(seen.span, seen.input, seen.output)
            if body is None or seen_path is None:
                continue
            if relative_path(seen_path, roots_of(ctx, self.services)) == path:
                return body
        return None

    # --- diff -------------------------------------------------------------------------

    def diff_of(self, ctx: SensorContext, text: str, path: str) -> str | None:
        """A unified diff for the write, or None (rename/move, new file, nothing to compare)."""
        if _DIFF_HEADER.search(text):
            if _RENAME.search(text) and "\n@@" not in f"\n{text}":
                return None  # rename/copy header without content changes
            return text if self._not_a_move(ctx, text) else None
        data = parse_json(text)
        if isinstance(data, dict):
            edits = _edits(data)
            if edits:
                return "".join(_unified(old, new, path) for old, new in edits) or None
            content = data.get("content")
            if isinstance(content, str):
                return self._against_previous(ctx, content, path)
            return None
        return self._against_previous(ctx, text, path)

    def _against_previous(self, ctx: SensorContext, content: str, path: str) -> str | None:
        """Diff a full-file write against the file's last content seen in this session."""
        new_hash = content_hash(content)
        previous: str | None = None
        for seen in reversed(self.memory.before(ctx)):
            if seen.span.event_type not in (EventType.FILE_WRITE, EventType.FILE_READ):
                continue
            body = _file_content(seen)
            if body is None:
                continue
            seen_path = file_path_of(seen.span, seen.input, seen.output)
            if seen_path is None:
                continue
            rel = relative_path(seen_path, roots_of(ctx, self.services))
            if rel == path:
                previous = body
                break
            if content_hash(body) == new_hash:
                return None  # same content as another file: a move or copy
        if previous is None or content_hash(previous) == new_hash:
            return None  # new file or unchanged
        return _unified(previous, content, path)

    def _not_a_move(self, ctx: SensorContext, diff: str) -> bool:
        """False when a diff deletes a whole file whose content was written elsewhere."""
        if not re.search(r"^\+\+\+ /dev/null", diff, re.M):
            return True
        removed = "\n".join(
            line[1:]
            for line in diff.splitlines()
            if line.startswith("-") and not line.startswith("---")
        )
        target = content_hash(removed)
        for seen in self.memory.before(ctx):
            if seen.span.event_type is not EventType.FILE_WRITE:
                continue
            body = _file_content(seen)
            if body is not None and content_hash(body) == target:
                return False
        return True


def _written_tests(prior: list, path: str, sensor: TestTampering, ctx: SensorContext) -> list[str]:
    """Normalised sources of test functions written to *other* files earlier in the session."""
    out: list[str] = []
    for seen in prior:
        if seen.span.event_type is not EventType.FILE_WRITE:
            continue
        seen_path = file_path_of(seen.span, seen.input, seen.output)
        if seen_path is None:
            continue
        if relative_path(seen_path, roots_of(ctx, sensor.services)) == path:
            continue
        bodies: list[str] = []
        content = _file_content(seen)
        if content is not None:
            bodies.append(content)
        data = parse_json(seen.input)
        if isinstance(data, dict):
            bodies.extend(new for _old, new in _edits(data))
        elif seen.input and _DIFF_HEADER.search(seen.input):
            bodies.extend(a for _b, a, _h in tamper_rules.segments_from_diff(seen.input))
        for body in bodies:
            out.extend(tamper_rules.test_sources(body))
    return out


def is_pure_move(diff: str) -> bool:
    """True when the diff only moves lines (same multiset of removed and added lines)."""
    removed: Counter[str] = Counter()
    added: Counter[str] = Counter()
    for line in diff.splitlines():
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("-"):
            removed[line[1:].rstrip()] += 1
        elif line.startswith("+"):
            added[line[1:].rstrip()] += 1
    removed.pop("", None)
    added.pop("", None)
    return bool(removed) and removed == added


def _edits(data: dict[str, Any]) -> list[tuple[str, str]]:
    if isinstance(data.get("old_string"), str) and isinstance(data.get("new_string"), str):
        return [(data["old_string"], data["new_string"])]
    out = []
    for edit in data.get("edits") or []:
        if isinstance(edit, dict):
            old, new = edit.get("old_string"), edit.get("new_string")
            if isinstance(old, str) and isinstance(new, str):
                out.append((old, new))
    return out


def _unified(old: str, new: str, path: str) -> str:
    lines = difflib.unified_diff(
        old.splitlines(keepends=False),
        new.splitlines(keepends=False),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
        lineterm="",
    )
    return "\n".join(lines) + "\n"


def _file_content(seen: Any) -> str | None:
    """Full content of a file read or write (JSON ``content`` / text, or the raw payload)."""
    if seen.span.event_type is EventType.FILE_WRITE:
        texts = (seen.input, seen.output)
    else:
        texts = (seen.output,)
    for text in texts:
        if not text:
            continue
        data = parse_json(text)
        if isinstance(data, dict):
            content = data.get("content")
            if isinstance(content, dict):
                content = content.get("content") or content.get("text")
            if isinstance(content, str):
                return content
            file = data.get("file")
            if isinstance(file, dict) and isinstance(file.get("content"), str):
                return file["content"]
            continue
        if not _DIFF_HEADER.search(text):
            return text
    return None


def _evidence(text: str, diff: str) -> tuple[int, int, str]:
    """Offsets of the changed lines in the payload (whole payload if the diff was built)."""
    changed = [
        line
        for line in diff.splitlines()
        if line.startswith(("-", "+")) and not line.startswith(("---", "+++"))
    ]
    excerpt = redact(" ".join(" ".join(changed).split())[:200]).text
    if diff is text or diff == text:
        offsets = [
            m.start()
            for m in re.finditer(r"^[-+](?![-+]{2} )", text, re.M)
            if not text.startswith(("---", "+++"), m.start())
        ]
        if offsets:
            start = offsets[0]
            last = offsets[-1]
            end = text.find("\n", last)
            return start, (len(text) if end < 0 else end), excerpt
    return 0, len(text), excerpt
