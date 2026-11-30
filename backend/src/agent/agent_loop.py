"""The raw agent loop — no agent framework.

Flow per request:
  1. Build the conversation: system prompt + user question.
  2. Send conversation + tool definitions to the model.
  3. If the model requests tool calls, validate and execute each one through the
     registry, and append every result to the conversation as a `tool` message.
  4. Send the updated conversation back to the model.
  5. Stop when the model answers without tool calls, on a model error, or when
     the iteration limit is reached.

The model decides which tools to call and in what order; this loop never
hardcodes a tool sequence.
"""

import json
from dataclasses import dataclass
from typing import Protocol

from agent.tracing import USAGE_UNAVAILABLE, ModelCallRecord, RunTrace, ToolCallRecord
from services.llm_service import LLMResponse, LLMServiceError
from tools.tool_registry import ToolRegistry

SYSTEM_PROMPT = """You are FundLens AI, a research assistant for Indian mutual funds.

Rules:
- For any specific fund data (scheme codes, NAVs, dates), use the provided tools. Never invent or estimate scheme codes, NAV values or dates.
- If you need a NAV and do not have the scheme code from an earlier tool result, call search_mutual_funds first, then call get_mutual_fund_nav with a scheme code returned by the search.
- When a search returns several plans (Direct/Regular, Growth/IDCW), pick the most relevant one for the user's question and say which plan you used, or list the options briefly.
- If a search returns no results, say so clearly. You may try one alternative name if the fund is likely to have been renamed; otherwise ask the user to clarify. Do not make up a scheme.
- If a tool returns an error, explain the problem to the user instead of guessing.
- When reporting a NAV, always include the NAV date and mention the data source (MFapi.in).
- For general concept questions (e.g. "What is a mutual fund?"), answer directly without calling tools.
- Provide information only; do not give personalised investment advice."""


class ChatModel(Protocol):
    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse: ...


@dataclass
class AgentResult:
    final_answer: str
    status: str  # completed | max_iterations_reached | model_error | empty_response
    trace: RunTrace
    messages: list[dict]


def _assistant_message(response: LLMResponse) -> dict:
    """Convert a model response into an OpenAI-format assistant message for the history."""
    message: dict = {"role": "assistant", "content": response.content}
    if response.tool_calls:
        message["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": tc.arguments},
            }
            for tc in response.tool_calls
        ]
    return message


def run_agent(
    question: str,
    llm: ChatModel,
    registry: ToolRegistry,
    model_name: str,
    max_iterations: int = 5,
) -> AgentResult:
    trace = RunTrace(question=question, model=model_name)

    # Conversation state for this request only.
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    tool_definitions = registry.get_definitions()

    def finish(status: str, answer: str) -> AgentResult:
        trace.finish(status, answer)
        return AgentResult(final_answer=answer, status=status, trace=trace, messages=messages)

    for iteration in range(1, max_iterations + 1):
        # --- 1. Ask the model ---
        try:
            response = llm.chat(messages, tool_definitions)
        except LLMServiceError as exc:
            trace.record_error(f"iteration {iteration}: model error: {exc}")
            return finish("model_error", f"Sorry, the language model could not be reached: {exc}")

        trace.record_model_call(ModelCallRecord(
            iteration=iteration,
            latency_ms=response.latency_ms,
            finish_reason=response.finish_reason,
            usage=response.usage if response.usage is not None else USAGE_UNAVAILABLE,
            requested_tools=[{"name": tc.name, "arguments": tc.arguments} for tc in response.tool_calls],
            content_preview=(response.content or "")[:200] or None,
        ))
        messages.append(_assistant_message(response))

        # --- 2. No tool calls: this is the final answer ---
        if not response.tool_calls:
            answer = (response.content or "").strip()
            if not answer:
                trace.record_error(f"iteration {iteration}: model returned an empty response")
                return finish("empty_response", "Sorry, the model returned an empty response.")
            return finish("completed", answer)

        # --- 3. Execute every requested tool call and feed results back ---
        for tool_call in response.tool_calls:
            execution = registry.execute(tool_call.name, tool_call.arguments)
            status = "ok" if execution.ok else "error"
            trace.record_tool_call(ToolCallRecord(
                iteration=iteration,
                tool_call_id=tool_call.id,
                name=tool_call.name,
                arguments=execution.arguments,
                status=status,
                result=execution.result,
                latency_ms=execution.latency_ms,
            ))
            if not execution.ok:
                error = execution.result.get("error", {})
                trace.record_error(
                    f"iteration {iteration}: tool {tool_call.name} failed: "
                    f"{error.get('type')}: {error.get('message')}"
                )
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(execution.result, ensure_ascii=False),
            })

    # --- 4. Iteration limit reached without a final answer ---
    trace.record_error(f"maximum of {max_iterations} iterations reached without a final answer")
    return finish(
        "max_iterations_reached",
        f"Sorry, I could not complete this request within {max_iterations} steps. "
        "Please try a more specific question.",
    )
