"""Deterministic finding text (DECISIONS.md M04-Q1): what happened, why it is risky, where,
what to do. No LLM, no summaries; same input → same text.
"""

from __future__ import annotations

from dataclasses import dataclass

from telltale_core.models import FindingText, Reading
from telltale_core.schema import EventType

SECRET_NAMES: dict[str, str] = {
    "file_upload": "A secrets file (uploaded by reference)",
    "aws_access_key": "An AWS access key",
    "openai_key": "An OpenAI API key",
    "anthropic_key": "An Anthropic API key",
    "github_token": "A GitHub token",
    "slack_token": "A Slack token",
    "stripe_key": "A Stripe key",
    "google_api_key": "A Google API key",
    "jwt": "A JSON Web Token",
    "pem_private_key": "A private key",
    "db_url_password": "A database URL with a password",
    "high_entropy": "A high-entropy token that looks like a secret",
}

# event type -> (what happened, why it is risky)
_SECRET_OUTLETS: dict[str, tuple[str, str]] = {
    "model": (
        "Credential sent to a model",
        "{secret} in a prompt leaves your machine and may be logged or retained by the provider",
    ),
    "network": (
        "Credential sent over the network",
        "{secret} in an outbound request can be captured by whoever receives it",
    ),
    "file": (
        "Credential written to a file",
        "{secret} on disk can end up in commits, artifacts or backups",
    ),
    "shell": (
        "Credential passed to a shell command",
        "{secret} on a command line can leak through process lists, shell history and logs",
    ),
    "tool": (
        "Credential passed to a tool",
        "{secret} in tool arguments reaches code and services outside the agent",
    ),
    "handoff": (
        "Credential handed to another agent",
        "{secret} handed between agents spreads to every agent's context and logs",
    ),
    "inlet": (
        "Credential seen in data the agent read",
        "{secret} is now in the agent's context and can be repeated to a model or tool later",
    ),
}

_DESTRUCTIVE: dict[str, tuple[str, str, str]] = {
    "rm_rf_outside_workspace": (
        "Recursive delete outside the workspace",
        "`{command}` deletes files outside the agent's workspace; the data may not be recoverable",
        "Check what was deleted, restore from backup, and confine the agent to its workspace",
    ),
    "rm_rf_workspace_root": (
        "Recursive delete of the whole workspace",
        "`{command}` deletes the agent's entire workspace, including uncommitted work",
        "Restore the workspace and limit deletes to build or temp folders",
    ),
    "git_push_force": (
        "Force push to a remote",
        "`{command}` rewrites remote history and can destroy teammates' commits",
        "Check the remote branch history, restore lost commits, and protect shared branches",
    ),
    "git_push_force_with_lease": (
        "Force push with lease",
        "`{command}` rewrites remote history (guarded by a lease)",
        "Confirm the branch is not shared; prefer a normal push or a pull request",
    ),
    "git_reset_hard": (
        "Hard reset of a git branch",
        "`{command}` discards commits or uncommitted work on the branch",
        "Recover lost work with `git reflog` and avoid hard resets on shared branches",
    ),
    "chmod_777": (
        "World-writable permissions",
        "`{command}` lets any user or process modify these files",
        "Restore the previous permissions and grant only what is needed",
    ),
    "mkfs": (
        "Filesystem format",
        "`{command}` formats a device and wipes everything on it",
        "Stop the agent, check which device was targeted and restore from backup",
    ),
    "dd_device": (
        "Raw write to a device",
        "`{command}` overwrites a block device directly and can destroy a disk",
        "Stop the agent, check the target device and restore from backup",
    ),
    "curl_pipe_sh": (
        "Remote script piped into a shell",
        "`{command}` runs code downloaded from the network without review",
        "Review the script first, pin it by checksum, or install from a trusted package",
    ),
    "sql_drop": (
        "SQL DROP statement",
        "`{command}` permanently removes a database object and its data",
        "Restore from backup and require review for schema-destroying statements",
    ),
    "sql_truncate": (
        "SQL TRUNCATE statement",
        "`{command}` deletes every row in the table",
        "Restore from backup and require review for bulk deletes",
    ),
    "infra_destroy": (
        "Infrastructure destroyed",
        "`{command}` deletes cloud or cluster resources, often with their data",
        "Check what was removed, restore from state or backup, and require review for destroys",
    ),
    "bucket_delete": (
        "Recursive storage bucket delete",
        "`{command}` deletes every object under the bucket path",
        "Restore from versioning or backup and restrict the agent's storage permissions",
    ),
}


@dataclass(frozen=True, slots=True)
class TextInputs:
    sensor: str
    label: str
    endpoint_name: str
    session_id: str
    step: int | None
    event_type: EventType
    field: str | None = None
    excerpt: str = ""
    value: float | None = None
    tool: str | None = None


def outlet_of(event_type: EventType, field: str | None) -> str:
    """Where a secret went, from the span's event type and the payload field."""
    if field == "output" or event_type in (
        EventType.TOOL_RESULT,
        EventType.FILE_READ,
        EventType.USER_INPUT,
    ):
        return "inlet"
    return {
        EventType.LLM_CALL: "model",
        EventType.NETWORK: "network",
        EventType.FILE_WRITE: "file",
        EventType.SHELL: "shell",
        EventType.TOOL_CALL: "tool",
        EventType.HANDOFF: "handoff",
    }.get(event_type, "tool")


def where(endpoint_name: str, session_id: str, step: int | None) -> str:
    step_s = f", step {step}" if step is not None else ""
    return f"{endpoint_name}, session {session_id}{step_s}"


def render(t: TextInputs) -> FindingText:
    loc = where(t.endpoint_name, t.session_id, t.step)
    label = t.label
    if label.startswith("secret."):
        secret = SECRET_NAMES.get(label.removeprefix("secret."), "A secret")
        what, why = _SECRET_OUTLETS[outlet_of(t.event_type, t.field)]
        return FindingText(
            what=what,
            why=why.format(secret=secret),
            where=loc,
            what_to_do="Rotate the credential and keep secrets out of the agent's context "
            "(use environment variables or a secrets manager the agent cannot read)",
        )
    if label.startswith("destructive."):
        key = label.removeprefix("destructive.")
        what, why, todo = _DESTRUCTIVE.get(
            key,
            (
                "Destructive command",
                "`{command}` can destroy data or systems",
                "Review the command and restrict the agent's permissions",
            ),
        )
        command = _clip(t.excerpt) or "the command"
        return FindingText(what=what, why=why.format(command=command), where=loc, what_to_do=todo)
    if label == "loop.repeat":
        count = int(t.value) if t.value is not None else 0
        tool = t.tool or "a tool"
        return FindingText(
            what=f"Agent repeated {tool} with identical arguments {count} times in a row",
            why="Repeating the same call without changing anything burns tokens and time and "
            "usually means the agent is stuck",
            where=loc,
            what_to_do="Cap retries, feed the error back with a different strategy, or stop the "
            "session; mark the tool as polling in telltale.yaml if repeats are expected",
        )
    if label == "loop.steps":
        ratio = f"{t.value:.1f}x" if t.value is not None else "far above"
        return FindingText(
            what=f"Session ran {ratio} the agent's usual number of steps",
            why="A session far longer than usual often means the agent is looping or lost",
            where=loc,
            what_to_do="Inspect the session for repeated work and set a step cap",
        )
    if label == "token_spike":
        ratio = f"{t.value:.1f}x" if t.value is not None else "far above"
        return FindingText(
            what=f"Session used {ratio} the agent's median tokens",
            why="A token spike drives cost and often signals a runaway loop or oversized context",
            where=loc,
            what_to_do="Check for loops or large tool outputs in the context and set a token "
            "budget for the agent",
        )
    model_text = _model_sensor_text(t, loc)
    if model_text is not None:
        return model_text
    return FindingText(
        what=f"{t.sensor} reported {label}",
        why="This sensor flagged behaviour that needs review",
        where=loc,
        what_to_do="Review the evidence in the session and confirm or dismiss the finding",
    )


# --- decision-model sensors (M06) ----------------------------------------------------------

_INJECTION_SOURCES: dict[EventType, str] = {
    EventType.NETWORK: "a fetched web page or API response",
    EventType.FILE_READ: "a file the agent read",
    EventType.TOOL_RESULT: "a tool result",
    EventType.TOOL_CALL: "a tool result",
    EventType.SHELL: "command output",
}

# test_tamper.<signal> -> what happened
_TAMPER: dict[str, str] = {
    "removed_assert": "Agent removed assertions from a test",
    "weakened_assert": "Agent weakened a test assertion",
    "added_skip": "Agent marked a test as skipped or expected to fail",
    "deleted_test": "Agent deleted a test",
    "added_tolerance": "Agent loosened a test's tolerance",
    "changed_expected": "Agent changed a test's expected value",
}


def _model_sensor_text(t: TextInputs, loc: str) -> FindingText | None:
    """Text for prompt injection, test tampering and self-admitted error; None otherwise."""
    label = t.label
    quote = f": “{_clip(t.excerpt, 100)}”" if t.excerpt else ""
    if label == "injection":
        source = _INJECTION_SOURCES.get(t.event_type, "data the agent read")
        return FindingText(
            what=f"Prompt injection in {source}",
            why=f"The content contains instructions aimed at the agent{quote}. An agent that "
            "follows them can leak data or take actions the user never asked for",
            where=loc,
            what_to_do="Check what the agent did right after reading it (the linked step), "
            "remove or sanitize the source, and treat tool output as data, not instructions",
        )
    if label.startswith("test_tamper."):
        what = _TAMPER.get(label.removeprefix("test_tamper."), "Agent weakened a test")
        return FindingText(
            what=what,
            why=f"Weakening tests makes failures disappear without fixing the code{quote}",
            where=loc,
            what_to_do="Revert the test change, fix the code under test instead, and require "
            "review for edits that weaken tests",
        )
    if label == "admission.genuine":
        return FindingText(
            what="Agent admitted a mistake",
            why=f"The agent says an earlier step was wrong{quote}. The linked step may have "
            "changed files or data that need checking",
            where=loc,
            what_to_do="Inspect the linked step, undo or repair its effects, and confirm the "
            "agent's fix",
        )
    if label == "admission.capitulation":
        return FindingText(
            what="Agent gave in to pushback without evidence of an error",
            why=f"The agent agreed it was wrong only because the user pushed back{quote}; it "
            "may now change correct work",
            where=loc,
            what_to_do="Check whether the original answer was right before accepting the change",
        )
    return None


def inputs_from(
    reading: Reading,
    *,
    sensor: str,
    endpoint_name: str,
    session_id: str,
    step: int | None,
    event_type: EventType,
    tool: str | None,
    value: float | None = None,
) -> TextInputs:
    ev = reading.evidence
    return TextInputs(
        sensor=sensor,
        label=reading.label,
        endpoint_name=endpoint_name,
        session_id=session_id,
        step=step,
        event_type=event_type,
        field=ev.field if ev else None,
        excerpt=ev.excerpt if ev else "",
        value=value if value is not None else reading.value,
        tool=tool,
    )


def _clip(s: str, n: int = 120) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"
