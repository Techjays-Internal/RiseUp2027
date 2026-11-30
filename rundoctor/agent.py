"""One function to diagnose a run: used by the CLI, the evals and (later) the UI."""

import uuid

import openai

from .config import ConfigError, llm_settings
from .graph import build_graph
from .llm import LLMOutputError, make_llm
from .schemas import Diagnosis
from .tools import ToolError
from .trace import Tracer

GRAPH = build_graph()


class AgentError(Exception):
    """A failure explained in plain words (no traceback for the user)."""

    def __init__(self, message: str, trace_path=None):
        super().__init__(message)
        self.trace_path = trace_path


def diagnose_run(run_id: str, on_event=None) -> tuple[Diagnosis, "Path"]:
    """Diagnose a run non-interactively. Returns (diagnosis, trace path)."""
    try:
        model = llm_settings()["model"]
    except ConfigError as e:
        raise AgentError(str(e))
    tracer = Tracer(run_id, model, on_event)
    config = {"configurable": {"thread_id": str(uuid.uuid4()), "tracer": tracer, "llm": make_llm()},
              "recursion_limit": 30}
    try:
        state = GRAPH.invoke({"run_id": run_id, "interactive": False}, config)
    except ToolError as e:
        raise AgentError(str(e), tracer.save(error=str(e)))
    except openai.APIConnectionError:
        msg = "Can't reach SubAPI at LLM_BASE_URL. Start it: cd ~/Developer/subAPI && npm start"
        raise AgentError(msg, tracer.save(error=msg))
    except openai.APITimeoutError:
        msg = "The LLM call timed out. Check SubAPI is healthy and try again."
        raise AgentError(msg, tracer.save(error=msg))
    except openai.APIStatusError as e:
        msg = f"SubAPI returned an error ({e.status_code}): {e.message}"
        raise AgentError(msg, tracer.save(error=msg))
    except LLMOutputError as e:
        raise AgentError(str(e), tracer.save(error=str(e)))
    diagnosis = Diagnosis(**state["diagnosis"])
    return diagnosis, tracer.save(diagnosis.model_dump())
