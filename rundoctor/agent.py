"""One function to diagnose a run: used by the CLI, the evals and (later) the UI."""

import uuid

import openai
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from .config import LLM_ATTEMPTS, MAX_GRAPH_STEPS, ConfigError, llm_settings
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


def _new_tracer_and_config(run_id: str, on_event):
    try:
        model = llm_settings()["model"]
    except ConfigError as e:
        raise AgentError(str(e))
    tracer = Tracer(run_id, model, on_event)
    config = {"configurable": {"thread_id": str(uuid.uuid4()), "tracer": tracer, "llm": make_llm()},
              "recursion_limit": MAX_GRAPH_STEPS}
    return tracer, config


def _invoke(graph_input, config, tracer):
    """GRAPH.invoke with every failure turned into a one-line AgentError (trace saved)."""
    try:
        return GRAPH.invoke(graph_input, config)
    except ToolError as e:  # only reading the run itself (adapt_input) can stop the run
        msg = e.message
    except openai.APITimeoutError:  # (a subclass of APIConnectionError, so it comes first)
        msg = (f"The LLM call timed out {LLM_ATTEMPTS} times in a row. Check SubAPI is healthy "
               "(npm run doctor) and try again.")
    except openai.APIConnectionError:
        msg = (f"Can't reach SubAPI at LLM_BASE_URL (tried {LLM_ATTEMPTS} times). "
               "Start it: cd ~/Developer/subAPI && npm start")
    except openai.APIStatusError as e:
        msg = f"SubAPI returned an error ({e.status_code}): {e.message}"
    except GraphRecursionError:  # backstop: the node counters should always stop it first
        msg = (f"The investigation passed {MAX_GRAPH_STEPS} graph steps and was stopped. "
               "This is a bug in the routing; the trace shows the loop.")
    except LLMOutputError as e:
        msg = str(e)
    except Exception as e:  # a bug: still a one-line message and a saved trace, never a traceback
        msg = f"Unexpected error ({type(e).__name__}: {str(e)[:150]}). Details are in the trace."
    raise AgentError(msg, tracer.save(error=msg))


def diagnose_run(run_id: str, on_event=None) -> tuple[Diagnosis, "Path"]:
    """Diagnose a run non-interactively (CLI, evals). Returns (diagnosis, trace path)."""
    tracer, config = _new_tracer_and_config(run_id, on_event)
    state = _invoke({"run_id": run_id, "interactive": False}, config, tracer)
    diagnosis = Diagnosis(**state["diagnosis"])
    return diagnosis, tracer.save(diagnosis.model_dump())


class Investigation:
    """An interactive investigation (the UI): the same graph, with interactive=True, so the Ask
    operator node pauses (LangGraph interrupt) until the operator answers, at most 2 rounds.

        inv = Investigation("RUN-0019")
        out = inv.start(on_event)          # {"waiting": {"questions": [...], "round": 1}}
        out = inv.answer(answers, on_event) # ... or {"diagnosis": Diagnosis, "trace": Path}
        out = inv.answer(None, on_event)    # skip: finish with the best answer so far

    The paused state lives in the graph's checkpointer under this investigation's thread ID.
    One trace file covers the whole investigation (re-saved at each pause and at the end)."""

    def __init__(self, run_id: str):
        self.run_id = run_id
        self.tracer, self.config = _new_tracer_and_config(run_id, None)

    def start(self, on_event=None) -> dict:
        return self._go({"run_id": self.run_id, "interactive": True}, on_event)

    def answer(self, answers: list[dict] | None, on_event=None) -> dict:
        """answers: [{"ask", "answer"}] (text, or the OCR / text of an uploaded file);
        None or [] means the operator skipped: finish with the best answer so far."""
        return self._go(Command(resume={"answers": answers or []}), on_event)

    def _go(self, graph_input, on_event) -> dict:
        self.tracer.on_event = on_event
        state = _invoke(graph_input, self.config, self.tracer)
        pending = [i.value for task in GRAPH.get_state(self.config).tasks for i in task.interrupts]
        if pending:
            return {"waiting": pending[0], "trace": self.tracer.save()}
        diagnosis = Diagnosis(**state["diagnosis"])
        return {"diagnosis": diagnosis, "trace": self.tracer.save(diagnosis.model_dump())}
