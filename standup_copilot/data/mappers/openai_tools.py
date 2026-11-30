"""Maps domain tools and the submit schema to OpenAI function-calling specs."""
from standup_copilot.domain.usecases.submission_validator import (
    SUBMIT_TOOL_NAME,
    SubmissionValidator,
)
from standup_copilot.domain.usecases.toolbox import Toolbox

_SUBMIT_DESCRIPTION = (
    "Deliver the final extraction. Call this exactly once when done; "
    "it delivers the final extraction and ends the run."
)


def to_openai_tools(toolbox: Toolbox, validator: SubmissionValidator) -> list[dict]:
    tools = [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.args_model.model_json_schema(),
            },
        }
        for tool in toolbox.specs()
    ]
    tools.append(
        {
            "type": "function",
            "function": {
                "name": SUBMIT_TOOL_NAME,
                "description": _SUBMIT_DESCRIPTION,
                "parameters": validator.schema(),
            },
        }
    )
    return tools
