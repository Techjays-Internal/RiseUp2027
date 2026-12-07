"""Dispatches tool calls by name; never raises."""
import json
import logging
from collections.abc import Sequence

from pydantic import ValidationError

from standup_copilot.domain.usecases.tools import Tool

_log = logging.getLogger(__name__)


class Toolbox:
    def __init__(self, tools: Sequence[Tool]) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"duplicate tool name: {tool.name}")
            self._tools[tool.name] = tool

    def specs(self) -> list[Tool]:
        return list(self._tools.values())

    def execute(self, name: str, raw_args: dict) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return json.dumps({"error": f"{name}: unknown tool"})
        try:
            args = tool.args_model.model_validate(raw_args)
            return json.dumps(tool.run(args))
        except ValidationError as e:
            return json.dumps({"error": f"{name}: {e}"})
        except Exception as e:  # tools must never crash the agent loop
            _log.exception("tool %s failed unexpectedly", name)
            return json.dumps({"error": f"{name}: {type(e).__name__}: {e}"})
