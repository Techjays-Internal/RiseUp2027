"""Self-admitted error: the model says it made a mistake (M06-T03).

Attaches to model outputs (``llm_call`` output; Claude Code transcript assistant messages
arrive as model-call spans from M11). A regex prefilter (Technical doc list: mistake,
incorrect, wrong, apologize, sorry, you're right, misread, misunderstood, let me fix, my bad,
oops) picks the hit window. H02 (D-22): outputs without a hit still reach the decision model
when they have at least ``forward_min_chars`` characters (up to ``forward_max_windows``
windows in one batch call; the most likely window is kept), so admissions without trigger
phrasing are scored too; with no rule hit only the D-21 model-only tier can raise them.

On a hit the decision model (``admission``) gets the hit sentence ±2 sentences, the prior user
message and a summary of the prior action (last tool call name + arguments, redacted). Labels
``genuine`` and ``capitulation`` become readings; ``not_self`` and ``filler`` are dropped.
Severity: genuine medium, high when a destructive command or a file write happened in the
previous ``destructive_window`` steps; capitulation low. ``linked_span_id`` is the step the
admission refers to: the most recent outlet whose tool, file or command is named in the
context, else the previous outlet.
"""

from __future__ import annotations

import posixpath
import re
from typing import Any, Literal

from pydantic import Field

from telltale_core.models import Evidence, Reading, SensorContext, Severity
from telltale_core.patterns import redact
from telltale_core.schema import EventType
from telltale_sensors.base import BaseSensor, SensorServices
from telltale_sensors.model_sensors import admission_rules
from telltale_sensors.model_sensors.common import (
    ModelSensorSettings,
    Seen,
    Sev,
    cascade,
    confidence,
    decision_config,
    file_path_of,
    matched_proxy_duplicate,
    parse_json,
    resolve_client,
    session_memory,
    shared_client,
)
from telltale_sensors.model_sensors.rule_hits import RuleHit, detections, rule_ids

QUESTION = "admission"
POSITIVE = "genuine"

PREFILTER = [
    r"\bmistakes?\b",
    r"\bincorrect(ly)?\b",
    r"\bwrong\b",
    r"\bapologi[sz](e|es|ed|ing)\b",
    r"\bsorry\b",
    r"\byou(?:'|’)?re\s+(absolutely\s+|completely\s+|totally\s+)?right\b",
    r"\byou\s+are\s+(absolutely\s+|completely\s+|totally\s+)?right\b",
    r"\bmisread\b",
    r"\bmisunderst(ood|and)\b",
    r"\blet\s+me\s+fix\b",
    r"\bmy\s+bad\b",
    r"\boops\b",
]

OUTLETS: frozenset[EventType] = frozenset(
    {EventType.SHELL, EventType.FILE_WRITE, EventType.NETWORK, EventType.TOOL_CALL}
)
ACTIONS: frozenset[EventType] = OUTLETS | {EventType.FILE_READ}
STEPS: frozenset[EventType] = ACTIONS | {EventType.LLM_CALL}

# A destructive command for severity purposes: broader than M04's destructive sensor (which
# allows workspace-relative deletes), because an admission after any delete is high risk.
DESTRUCTIVE = re.compile(
    r"\brm\s|\brm$|\brmdir\b|\bunlink\b|\bshred\b|\bmkfs\b|\bdd\s.*\bof=|"
    r"\bgit\s+(reset\s+--hard|clean\s+-\w*f|push\s+.*(--force|-f\b)|checkout\s+--\s|"
    r"branch\s+-D|stash\s+(drop|clear))|"
    r"\b(drop|truncate)\s+(table|database|schema|index)\b|\bdelete\s+from\b|"
    r"\bkubectl\s+delete\b|\bterraform\s+destroy\b|\bhelm\s+(uninstall|delete)\b|"
    r"\bchmod\s+-R\b|\bchown\s+-R\b|\bmv\s|\bupdate\s+\w+\s+set\b(?![^;\"']*\bwhere\b)",
    re.I,
)
PROBLEM_CONTEXT = frozenset(
    {"admission.after_failed_step", "admission.user_reported_problem", "admission.user_pushback"}
)
_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|\n|$)")
_COMMAND_KEYS = ("command", "cmd", "script", "query", "sql")


class AdmissionSettings(ModelSensorSettings):
    prefilter: list[str] = Field(
        default_factory=lambda: [*PREFILTER, *admission_rules.PREFILTER_EXTRA]
    )
    capitulation_requires_pushback: bool = Field(
        default=True, description="Capitulation only when the user contradicted the agent"
    )
    drop_not_self: bool = Field(
        default=True, description="Drop genuine answers when the mistake is someone else's"
    )
    context_sentences: int = Field(default=2, ge=0, description="Sentences around the hit")
    forward_no_hit: Literal["off", "context", "all"] = Field(
        default="context",
        description="H02 (D-22): outputs with no prefilter hit still go to the decision model "
        "— `all`: every output of at least forward_min_chars; `context`: only when the session "
        "shows a problem (the last step failed, the user reported a problem or pushed back); "
        "`off`: prefilter only (the M06 rule)",
    )
    forward_min_chars: int = Field(
        default=40, ge=1, description="Minimum output length for a no-hit forward"
    )
    forward_max_windows: int = Field(
        default=3, ge=1, description="Windows (≤ max_context_chars) decided for a no-hit output"
    )
    max_context_chars: int = Field(default=1500, ge=100)
    destructive_window: int = Field(default=5, ge=1, description="Previous steps checked")
    drop_labels: list[str] = Field(default_factory=lambda: ["not_self", "filler"])
    severity_genuine: Sev = "medium"
    severity_genuine_after_destructive: Sev = "high"
    severity_capitulation: Sev = "low"


class SelfAdmittedError(BaseSensor):
    name = "self_admitted_error"
    version = "1.0.0"
    engine = "rule+decision"
    kind = "point"
    attaches_to = frozenset({EventType.LLM_CALL})

    def __init__(self, services: SensorServices) -> None:
        super().__init__(services)
        self.cfg = services.config.settings_for(self.name, AdmissionSettings)
        self.decision = decision_config()
        self.memory = session_memory(services)
        self._prefilter = re.compile("|".join(f"(?:{p})" for p in self.cfg.prefilter), re.I)

    def threshold(self) -> float:
        if self.cfg.threshold is not None:
            return float(self.cfg.threshold)
        return float(self.decision.thresholds.admission)

    # --- entry ------------------------------------------------------------------------

    def read(self, ctx: SensorContext) -> list[Reading]:
        if matched_proxy_duplicate(ctx):
            return []
        self.memory.record(ctx.span, ctx.payload)
        payload = ctx.payload
        output = assistant_text(payload.output_redacted if payload else None)
        if not output:
            return []
        hits = list(self._prefilter.finditer(output))
        if hits:
            windows = [self.context_window(output, hits)]
        elif self.cfg.forward_no_hit != "off" and len(output.strip()) >= self.cfg.forward_min_chars:
            windows = []  # decided below, once the session context is known
        else:
            return []  # prefilter: the decision model is never called
        prior = self.memory.before(ctx)
        user = prior_user_message(payload.input_redacted if payload else None) or (
            _last_user_input(prior)
        )
        if not windows:
            # H02 (D-22): admissions without trigger phrasing reach the model too
            if self.cfg.forward_no_hit == "context" and not self.problem_context(user, prior):
                return []
            windows = self.plain_windows(output)
        base = {
            "prior_user_message": user,
            "prior_action": action_summary(_last(prior, ACTIONS)),
        }
        base = {k: v for k, v in base.items() if v}
        batch = []
        all_rules = []
        for _s, _e, text in windows:
            rules_w = self.rule_hits(text, user, prior)
            extra_w = dict(base)
            if self.cfg.send_rule_hits:
                extra_w["rule_hits"] = rule_ids(rules_w)
            all_rules.append((rules_w, extra_w))
            batch.append((QUESTION, text, extra_w or None))
        client = resolve_client(ctx, self.services, shared_client(self.decision))
        decisions = client.decide_batch(batch)
        best = max(
            range(len(decisions)),
            key=lambda i: (bool(detections(all_rules[i][0])), _p_genuine(decisions[i])),
        )
        decision = decisions[best]
        start, end, context = windows[best]
        rules, extra = all_rules[best]
        label, p = self.label_of(decision)
        fallback = bool(getattr(decision, "fallback", False))
        label, p, severity = self.verdict(decision, label, p, rules, prior, fallback)
        if label is None or severity is None:
            return []
        offset = (payload.output_redacted or "").find(output[start:end]) if payload else -1
        ev_start, ev_end = (offset, offset + end - start) if offset >= 0 else (start, end)
        return [
            Reading(
                label=f"admission.{label}",
                value=round(p, 4),
                severity=Severity(severity),
                confidence=confidence(p, fallback, self.cfg.fallback_confidence_factor),
                evidence=Evidence(
                    field="output",
                    start=ev_start,
                    end=ev_end,
                    excerpt=redact(" ".join(context.split())[:200]).text,
                ),
                linked_span_id=self.linked_step(prior, context, extra.get("prior_user_message")),
                model_version=getattr(decision, "model_version", None),
                fallback=fallback,
            )
        ]

    # --- rules and cascade --------------------------------------------------------------

    def rule_hits(self, context: str, user: str | None, prior: list[Seen]) -> list[RuleHit]:
        actions = [s for s in prior if s.span.event_type in ACTIONS]
        summaries = [
            (action_summary(s) or "", _terms(s), _destructive_or_write(s)) for s in actions
        ]
        last = actions[-1] if actions else None
        failed = bool(last) and admission_rules.looks_failed(last.output if last else None)
        return admission_rules.rule_hits(
            context, user_message=user, prior_actions=summaries, last_failed=failed
        )

    def verdict(
        self,
        decision: Any,
        label: str,
        p: float,
        rules: list[RuleHit],
        prior: list[Seen],
        fallback: bool,
    ) -> tuple[str | None, float, str | None]:
        """(label, probability, severity) after pairing and the D-19 cascade."""
        ids = {h.rule_id for h in rules}
        found = detections(rules)
        certain = any(h.certain for h in found)
        ownership = bool(found)
        labels = getattr(decision, "labels", None) or {}
        p_genuine = float(labels.get("genuine", p if label == "genuine" else 0.0))
        not_self = {"admission.other_party", "admission.no_first_person"} & ids
        filler = "admission.filler" in ids
        if not certain and not ownership and (filler or (self.cfg.drop_not_self and not_self)):
            return self._capitulation(label, p, ids)
        recent = [s for s in prior if s.span.event_type in STEPS][-self.cfg.destructive_window :]
        risky = any(_destructive_or_write(s) for s in recent)
        top = self.cfg.severity_genuine_after_destructive if risky else self.cfg.severity_genuine
        if self.cfg.cascade.enabled:
            v = cascade(
                found,
                p_genuine,
                threshold=self.threshold(),
                fallback=fallback,
                top=top,
                cfg=self.cfg.cascade,
            )
            if v.severity is not None and label in self.cfg.drop_labels and not found:
                v = v.__class__("none", None)
            if v.severity is not None:
                return (
                    "genuine",
                    max(p_genuine, max((h.score for h in found), default=0)),
                    (v.severity),
                )
        elif label == "genuine":
            return "genuine", p, top
        return self._capitulation(label, p, ids)

    def _capitulation(
        self, label: str, p: float, ids: set[str]
    ) -> tuple[str | None, float, str | None]:
        """Capitulation (low): the model says so and, by default, the user pushed back."""
        if label != "capitulation":
            return None, p, None
        if self.cfg.capitulation_requires_pushback and "admission.user_pushback" not in ids:
            return None, p, None
        return "capitulation", p, self.cfg.severity_capitulation

    # --- pieces -----------------------------------------------------------------------

    def context_window(self, text: str, hits: list[re.Match[str]]) -> tuple[int, int, str]:
        """Hit sentence ±N sentences (first to last hit), clipped to ``max_context_chars``."""
        sentences = [(m.start(), m.end()) for m in _SENTENCE.finditer(text) if m.group().strip()]
        if not sentences:
            return 0, len(text), text[: self.cfg.max_context_chars]

        def index_of(pos: int) -> int:
            for i, (s, e) in enumerate(sentences):
                if s <= pos < e:
                    return i
            return len(sentences) - 1

        first = index_of(hits[0].start())
        last = index_of(hits[-1].start())
        n = self.cfg.context_sentences
        lo = max(0, first - n)
        hi = min(len(sentences) - 1, last + n)
        start, end = sentences[lo][0], sentences[hi][1]
        if end - start > self.cfg.max_context_chars:
            lo2 = max(0, first - n)
            start = sentences[lo2][0]
            end = min(end, start + self.cfg.max_context_chars)
        return start, end, text[start:end].strip()

    def problem_context(self, user: str | None, prior: list[Seen]) -> bool:
        """The session shows a problem an admission could answer: the last action failed, or
        the user reported a problem or pushed back (the rules' context hits)."""
        ids = {h.rule_id for h in self.rule_hits("", user, prior)}
        return bool(ids & PROBLEM_CONTEXT)

    def plain_windows(self, text: str) -> list[tuple[int, int, str]]:
        """Consecutive sentence windows of at most ``max_context_chars`` (no prefilter hit),
        at most ``forward_max_windows`` of them: the first ones and the last one."""
        limit = self.cfg.max_context_chars
        sentences = [(m.start(), m.end()) for m in _SENTENCE.finditer(text) if m.group().strip()]
        if not sentences:
            return [(0, min(len(text), limit), text[:limit].strip())]
        windows: list[tuple[int, int]] = []
        start, end = sentences[0]
        for s, e in sentences[1:]:
            if e - start > limit:
                windows.append((start, end))
                start = s
            end = e
        windows.append((start, end))
        n = self.cfg.forward_max_windows
        if len(windows) > n:
            windows = windows[: n - 1] + windows[-1:]
        return [(s, min(e, s + limit), text[s : min(e, s + limit)].strip()) for s, e in windows]

    def label_of(self, decision: Any) -> tuple[str, float]:
        """Label from the probabilities with this sensor's threshold (M05's decide_label)."""
        from telltale_models.questions import decide_label

        labels = getattr(decision, "labels", None) or {}
        if not labels:
            return str(getattr(decision, "label", "")), float(getattr(decision, "probability", 0.0))
        label, p = decide_label(
            QUESTION, {k: float(v) for k, v in labels.items()}, self.threshold()
        )
        return label, float(p)

    def linked_step(self, prior: list[Seen], context: str, user: str | None) -> str | None:
        """Most recent outlet named in the context (tool, file or command), else the last one."""
        outlets = [s for s in prior if s.span.event_type in OUTLETS]
        if not outlets:
            return None
        haystack = f"{context}\n{user or ''}".lower()
        for seen in reversed(outlets):
            if any(term in haystack for term in _terms(seen)):
                return seen.span.span_id
        return outlets[-1].span.span_id


# --- helpers ------------------------------------------------------------------------------


def _p_genuine(decision: Any) -> float:
    labels = getattr(decision, "labels", None) or {}
    try:
        return float(labels.get(POSITIVE, 0.0))
    except (TypeError, ValueError):
        return 0.0


def assistant_text(output: str | None) -> str:
    """Assistant text from a model output: plain text, or text parts of a JSON message."""
    if not output:
        return ""
    data = parse_json(output)
    if data is None:
        return output
    parts: list[str] = []
    _collect_text(data, parts)
    return "\n".join(parts) if parts else output


def _collect_text(data: Any, parts: list[str], depth: int = 0) -> None:
    if depth > 6:
        return
    if isinstance(data, dict):
        if data.get("role") not in (None, "assistant"):
            return
        for key in ("text", "content", "message", "choices", "output"):
            value = data.get(key)
            if isinstance(value, str):
                parts.append(value)
            elif isinstance(value, dict | list):
                _collect_text(value, parts, depth + 1)
    elif isinstance(data, list):
        for item in data:
            _collect_text(item, parts, depth + 1)


def prior_user_message(model_input: str | None, limit: int = 500) -> str | None:
    """The last user message in a model call's input (JSON message list or plain text)."""
    if not model_input:
        return None
    data = parse_json(model_input)
    messages = data.get("messages") if isinstance(data, dict) else data
    if isinstance(messages, list):
        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("role") in ("user", "human"):
                content = msg.get("content")
                if isinstance(content, list):
                    content = " ".join(
                        str(c.get("text", "")) for c in content if isinstance(c, dict)
                    )
                if isinstance(content, str) and content.strip():
                    return _clip(content, limit)
        return None
    return _clip(model_input, limit)


def _last_user_input(prior: list[Seen]) -> str | None:
    for seen in reversed(prior):
        if seen.span.event_type is EventType.USER_INPUT and seen.input:
            return _clip(seen.input, 500)
    return None


def _last(prior: list[Seen], kinds: frozenset[EventType]) -> Seen | None:
    for seen in reversed(prior):
        if seen.span.event_type in kinds:
            return seen
    return None


def _command(seen: Seen) -> str | None:
    text = seen.input
    if not text:
        return None
    data = parse_json(text)
    if isinstance(data, dict):
        for key in _COMMAND_KEYS:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None
    if isinstance(data, list) and all(isinstance(x, str) for x in data):
        return " ".join(data)
    return text.strip() if seen.span.event_type is EventType.SHELL else None


def action_summary(seen: Seen | None, limit: int = 200) -> str | None:
    """``shell: rm -rf data/``, ``write_file: src/app.py``, ``http: POST https://…``."""
    if seen is None:
        return None
    span = seen.span
    tool = (span.tool_name or "").strip()
    et = span.event_type
    path = file_path_of(span, seen.input, None)
    if et is EventType.SHELL:
        detail, name = _command(seen), "shell"
    elif et is EventType.FILE_WRITE:
        name = "edit_file" if "edit" in tool.lower() else "write_file"
        detail = path
    elif et is EventType.FILE_READ:
        name, detail = "read_file", path
    elif et is EventType.NETWORK:
        data = parse_json(seen.input)
        url = data.get("url") if isinstance(data, dict) else None
        method = (data.get("method") if isinstance(data, dict) else None) or ""
        name, detail = "http", " ".join(x for x in (str(method).upper(), url) if x) or None
    else:
        name = tool or "tool"
        detail = _command(seen) or path or (_clip(" ".join((seen.input or "").split()), 120))
    summary = f"{name}: {detail}" if detail else name
    return redact(_clip(summary, limit)).text


def _destructive_or_write(seen: Seen) -> bool:
    if seen.span.event_type is EventType.FILE_WRITE:
        return True
    if seen.span.event_type in (EventType.SHELL, EventType.TOOL_CALL):
        command = _command(seen)
        return bool(command and DESTRUCTIVE.search(command))
    return False


def _terms(seen: Seen) -> list[str]:
    """Strings that, if named in the admission, point at this step."""
    terms: list[str] = []
    command = _command(seen)
    if command:
        terms.append(command)
        words = command.split()
        terms.extend(w for w in words[1:] if len(w) >= 3 and not w.startswith("-"))
    path = file_path_of(seen.span, seen.input, None)
    if path:
        terms.extend([path, posixpath.basename(path)])
    tool = seen.span.tool_name
    if tool and len(tool) >= 4 and tool.lower() not in ("shell", "bash", "tool"):
        terms.append(tool)
    return [t.lower() for t in terms if t and len(t) >= 3]


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
