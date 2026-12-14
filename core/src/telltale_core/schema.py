"""Span attribute names and enums shared by the SDK, ingest, sensors, scanner and API.

OpenTelemetry GenAI semantic-convention names are used where one exists; everything else
lives in the ``telltale.*`` namespace. Source: LLD "Span schema".
"""

from __future__ import annotations

from enum import StrEnum

# --- OpenTelemetry GenAI attributes -------------------------------------------------------
GEN_AI_OPERATION_NAME = "gen_ai.operation.name"  # chat, execute_tool, invoke_agent
GEN_AI_PROVIDER_NAME = "gen_ai.provider.name"  # anthropic, openai, ...
GEN_AI_REQUEST_MODEL = "gen_ai.request.model"
GEN_AI_RESPONSE_MODEL = "gen_ai.response.model"
GEN_AI_USAGE_INPUT_TOKENS = "gen_ai.usage.input_tokens"
GEN_AI_USAGE_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
GEN_AI_CONVERSATION_ID = "gen_ai.conversation.id"  # the Telltale session ID
GEN_AI_TOOL_NAME = "gen_ai.tool.name"
GEN_AI_TOOL_CALL_ID = "gen_ai.tool.call.id"

# --- Telltale attributes ------------------------------------------------------------------
TELLTALE_ENDPOINT_ID = "telltale.endpoint.id"  # ep_xxxxxx or "unfitted"
TELLTALE_SESSION_SOURCE = "telltale.session.source"  # e.g. langgraph.thread_id
TELLTALE_EVENT_TYPE = "telltale.event.type"  # see EventType
TELLTALE_USAGE_CACHE_READ = "telltale.usage.cache_read"
TELLTALE_USAGE_CACHE_WRITE = "telltale.usage.cache_write"
TELLTALE_INPUT = "telltale.input"  # redacted content; moved to payloads by ingest
TELLTALE_OUTPUT = "telltale.output"
TELLTALE_REDACTIONS = "telltale.redactions"  # JSON list of {type, field, hash}
TELLTALE_CAPTURE_LAYER = "telltale.capture.layer"  # L0..L4
TELLTALE_REPO_COMMIT = "telltale.repo.commit"
TELLTALE_LOOP_STEP = "telltale.loop.step"

# Additions required by task files (see DECISIONS.md, M00-T02 entry).
TELLTALE_UNFITTED_FRAME = "telltale.unfitted.frame"  # JSON {file, function, line} (M01-T05)
TELLTALE_TRUNCATED = "telltale.truncated"  # payload truncated (M01-T06)
TELLTALE_REPLAY = "telltale.replay"  # proxy span served from a cassette (M02-T04)
TELLTALE_AGENT = "telltale.agent"  # agent name, for per-agent baselines (M04-T03/T06)
TELLTALE_WORKSPACE = "telltale.workspace"  # workspace root, for destructive paths (M04-T05)
TELLTALE_FILE_PATH = "telltale.file.path"  # file read/write target (M06-T02)
TELLTALE_DROPPED_SPANS = "telltale.sdk.dropped_spans"  # exporter drop counter (M01-T01)
# L0 proxy span matched to this SDK span (M03 matching); set by whoever builds the sensor
# context, so content sensors skip the duplicate (M06-Q2).
TELLTALE_PROXY_MATCH = "telltale.proxy.sdk_span_id"

SERVICE_NAME = "service.name"  # OTel resource attribute
UNFITTED = "unfitted"  # endpoint ID placeholder for spans with no manifest match

# Headers used between the SDK and the proxy (M01-T05, M02-T02).
HEADER_ENDPOINT = "X-Telltale-Endpoint"
HEADER_SESSION = "X-Session-Id"


class EventType(StrEnum):
    """What a span represents. Derived by ingest; set directly by the SDK and bridges."""

    LLM_CALL = "llm_call"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    SHELL = "shell"
    FILE_WRITE = "file_write"
    FILE_READ = "file_read"
    NETWORK = "network"
    HANDOFF = "handoff"
    USER_INPUT = "user_input"


INLET_EVENTS: frozenset[EventType] = frozenset(
    {EventType.TOOL_RESULT, EventType.FILE_READ, EventType.USER_INPUT}
)
OUTLET_EVENTS: frozenset[EventType] = frozenset(
    {
        EventType.LLM_CALL,
        EventType.TOOL_CALL,
        EventType.SHELL,
        EventType.FILE_WRITE,
        EventType.NETWORK,
    }
)


class CaptureLayer(StrEnum):
    L0 = "L0"  # proxy
    L1 = "L1"  # provider SDK instrumentor
    L2 = "L2"  # framework instrumentor / callback
    L3 = "L3"  # @telltale.capture on custom code
    L4 = "L4"  # CLI agent hooks (Claude Code)


class Position(StrEnum):
    INLET = "inlet"
    OUTLET = "outlet"
    JUNCTION = "junction"


class EndpointKind(StrEnum):
    LLM = "llm"
    TOOL = "tool"
    SHELL = "shell"
    FILE = "file"
    NETWORK = "network"
    HANDOFF = "handoff"


class EndpointStatus(StrEnum):
    ACTIVE = "active"
    REMOVED = "removed"
    PROVISIONAL = "provisional"
    UNFITTED = "unfitted"


class NameSource(StrEnum):
    LLM = "llm"
    RULE = "rule"
    HUMAN = "human"
    RUNTIME = "runtime"


class SensorName(StrEnum):
    """The seven demo sensors. Future sensors register their own names."""

    TOKEN_COUNTER = "token_counter"
    SECRET_LEAK = "secret_leak"
    DESTRUCTIVE_COMMAND = "destructive_command"
    LOOP_DETECTOR = "loop_detector"
    PROMPT_INJECTION = "prompt_injection"
    TEST_TAMPERING = "test_tampering"
    SELF_ADMITTED_ERROR = "self_admitted_error"


ALL_ATTRIBUTES: tuple[str, ...] = tuple(
    value
    for name, value in dict(globals()).items()
    if name.isupper()
    and isinstance(value, str)
    and (value.startswith("gen_ai.") or value.startswith("telltale."))
)
