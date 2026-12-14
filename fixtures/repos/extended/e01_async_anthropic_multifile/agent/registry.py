"""Tool registry: Anthropic tool schemas plus a name -> coroutine function dict."""

from agent.tools.calendar import create_event
from agent.tools.email import send_email

TOOL_FUNCS = {
    "create_event": create_event,
    "send_email": send_email,
}


def _schema(name: str, description: str, props: dict[str, str]) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {key: {"type": "string", "description": desc} for key, desc in props.items()},
            "required": list(props),
        },
    }


TOOLS = [
    _schema("create_event", "Add an event to the calendar", {"title": "Event title", "start": "ISO start time"}),
    _schema(
        "send_email",
        "Send an email",
        {"to": "Recipient address", "subject": "Subject line", "body": "Plain text body"},
    ),
]
