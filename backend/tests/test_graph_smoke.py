"""Runs the real LangGraph graph with a scripted model, so the wiring is tested offline."""
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from medbuddy.graph import build_graph, run_agent


class ScriptedModel(BaseChatModel):
    script: list

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=self.script.pop(0))])


def call(name, args, n=1):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"{name}-{n}"}])


ANSWER = {
    "verdict": "ok",
    "medicines": [{"input_name": "Telma 40", "identified": True, "salt": "telmisartan",
                   "strength": "40 mg", "form": "tablet", "generic_available": True,
                   "brand_monthly_inr": 270, "generic_monthly_inr": 72}],
    "message": "A generic saves ₹198 a month. Please show this list to the doctor before changing anything.",
}


def test_happy_path_runs_tools_then_answers():
    model = ScriptedModel(script=[
        call("find_medicine", {"name": "Telma 40"}),
        call("find_generic", {"salt": "telmisartan", "strength": "40 mg", "form": "tablet"}),
        call("submit_answer", ANSWER),
    ])
    result = run_agent("Cheaper Telma 40?", graph=build_graph(model=model))
    assert result["answer"]["verdict"] == "ok"
    assert result["tools_called"] == ["find_medicine", "find_generic"]
    kinds = [r["kind"] for r in result["trace"]]
    assert kinds[0] == "run_start" and kinds[-1] == "run_end"
    assert kinds.count("model_call") == 3


def test_invalid_answer_is_sent_back_for_a_fix():
    model = ScriptedModel(script=[
        call("submit_answer", {"verdict": "maybe", "message": "?"}, 1),
        call("submit_answer", {"verdict": "out_of_scope", "message": "I can only help with medicines."}, 2),
    ])
    result = run_agent("weather?", graph=build_graph(model=model))
    assert result["answer"]["verdict"] == "out_of_scope"


def test_step_limit_stops_the_run():
    model = ScriptedModel(script=[call("find_medicine", {"name": "Telma 40"}, i) for i in range(5)])
    result = run_agent("loop", graph=build_graph(model=model, max_steps=3))
    assert result["stop_reason"] == "max_steps"
    assert result["answer"]["verdict"] == "incomplete"


def test_plain_text_reply_is_nudged_to_submit():
    model = ScriptedModel(script=[
        AIMessage("Here is my answer in plain text."),
        call("submit_answer", {"verdict": "out_of_scope", "message": "I can only help with medicines."}),
    ])
    result = run_agent("hello", graph=build_graph(model=model))
    assert result["answer"]["verdict"] == "out_of_scope"
    assert result["usage"]["model_calls"] == 2


def test_bad_tool_arguments_go_back_to_the_model():
    model = ScriptedModel(script=[
        call("find_generic", {"salt": "telmisartan"}),  # missing strength and form
        call("submit_answer", ANSWER),
    ])
    result = run_agent("Cheaper Telma 40?", graph=build_graph(model=model))
    assert result["answer"]["verdict"] == "ok"
    [tool_step] = [r for r in result["trace"] if r["kind"] == "tool_call"]
    assert "Field required" in tool_step["error"]


def test_follow_up_in_same_thread_keeps_history():
    graph = build_graph(model=ScriptedModel(script=[
        call("submit_answer", ANSWER, 1),
        call("submit_answer", {**ANSWER, "message": "Still the same. Please ask the doctor."}, 2),
    ]))
    first = run_agent("Cheaper Telma 40?", graph=graph)
    run_agent("And the saving again?", thread_id=first["thread_id"], graph=graph)
    state = graph.get_state({"configurable": {"thread_id": first["thread_id"]}})
    humans = [m.content for m in state.values["messages"] if m.type == "human"]
    assert humans == ["Cheaper Telma 40?", "And the saving again?"]
