"""Week 1 Thursday: the same agent rebuilt on Pydantic AI, talking to subAPI over Chat Completions."""

import json
import re
import time
from dataclasses import replace

from pydantic import BaseModel, Field
from pydantic_ai import (Agent, ModelHTTPError, ModelRetry, RunContext, UnexpectedModelBehavior, UsageLimitExceeded,
                         UsageLimits)
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.messages import ModelMessage, ModelRequest, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.openai import OpenAIProvider

from .config import MAX_STEPS, MODEL, make_async_client
from .prompts import INSTRUCTIONS
from .tools import BookletItem, RunState, stub_page_result
from .tracing import Tracer

# Week 2: 2 -> 4. On some steps (e.g. the final answer when no store matches) subAPI's emulated output fails
# to parse about half the time, but independently per attempt; 3 failures in a row happened in ~1 of 4 runs.
RETRIES_ON_BAD_OUTPUT = 4


class TracedModel(WrapperModel):
    """Wraps the real model so every model call lands in our trace with tokens and latency."""

    def __init__(self, wrapped, tracer: Tracer, state: RunState):
        super().__init__(wrapped)
        self.tracer = tracer
        self.state = state

    async def request(self, messages, model_settings, model_request_parameters):
        self.state.check_budget()  # week 2: stop before a call that would break the cost cap
        for attempt in range(1 + RETRIES_ON_BAD_OUTPUT):
            start = time.perf_counter()
            try:
                response = await super().request(messages, model_settings, model_request_parameters)
                break
            except ModelHTTPError as exc:
                self.tracer.model_call((time.perf_counter() - start) * 1000, None, None, [], error=repr(exc))
                # subAPI emulates tool calls by parsing the CLI's text; now and then the CLI's output can't be
                # parsed (502 invalid_provider_output). The same request usually works on a second try.
                if exc.status_code != 502 or "invalid_provider_output" not in str(exc.body) \
                        or attempt == RETRIES_ON_BAD_OUTPUT:
                    raise
                self.tracer.log("model_retry", attempt=attempt + 1, reason="invalid_provider_output")
            except Exception as exc:
                self.tracer.model_call((time.perf_counter() - start) * 1000, None, None, [], error=repr(exc))
                raise
        self.tracer.model_call(
            (time.perf_counter() - start) * 1000,
            response.usage.input_tokens, response.usage.output_tokens,
            [{"name": p.tool_name, "args": p.args} for p in response.parts if isinstance(p, ToolCallPart)],
            text="".join(p.content for p in response.parts if isinstance(p, TextPart)) or None,
        )
        return response


class RunSummary(BaseModel):
    booklet_created: bool = Field(description="True only if create_booklet was called and returned created=true")
    offers_found: int = Field(description="Number of offers put in the booklet (0 if none)")
    summary: str = Field(description="Short summary for the shopper: stores checked, offers, skipped stores and why")


def trim_history(ctx: RunContext[RunState], messages: list[ModelMessage]) -> list[ModelMessage]:
    """Week 2 context trimming: after the booklet is created, replace fetched page contents with short stubs."""
    if ctx.deps.booklet is None:
        return messages
    trimmed, saved = 0, 0
    out = []
    for msg in messages:
        if isinstance(msg, ModelRequest):
            parts = []
            for part in msg.parts:
                stub = isinstance(part, ToolReturnPart) and part.tool_name == "fetch_store_page" \
                    and stub_page_result(part.content)
                if stub:
                    saved += len(json.dumps(part.content, default=str)) - len(json.dumps(stub))
                    trimmed += 1
                    part = replace(part, content=stub)
                parts.append(part)
            msg = replace(msg, parts=parts)
        out.append(msg)
    if trimmed:
        ctx.deps.tracer.log("context_trimmed", pages=trimmed, chars_saved=saved)
    return out


# str is allowed as well as RunSummary: with structured output only, Pydantic AI sends tool_choice="required",
# and subAPI fails (502 invalid_provider_output) any reply without a tool call, e.g. "which area do you mean?".
# Seen in the week 2 evals on no-match cases (kkd_fashion, vague_location), repeatedly on the same request.
agent = Agent(deps_type=RunState, output_type=[RunSummary, str], instructions=INSTRUCTIONS, retries=2,
              capabilities=[ProcessHistory(trim_history)])


# "the store lookup tool is unavailable", "find_stores is failing", "tool returned an error"...
TOOL_EXCUSE = re.compile(r"\b(tool|find_stores|fetch_store_page|create_booklet)s?\b.{0,80}"
                         r"\b(unavailable|not available|isn't available|fail|error|not responding|isn't responding)",
                         re.IGNORECASE | re.DOTALL)


def plain_text_answer(ctx: RunContext[RunState], text: str) -> RunSummary:
    """Accept a plain-text final answer, unless products were read, no booklet was tried, and the answer is an
    excuse about a tool (the "gave up early" pattern). "None of these are real offers" is a fair answer."""
    booklet = ctx.deps.booklet
    if booklet is None and ctx.deps.seen_products and TOOL_EXCUSE.search(text) and not any(
            e["event"] == "tool_call" and e["tool"] == "create_booklet" for e in ctx.deps.tracer.events):
        ctx.deps.tracer.log("output_rejected", reason="plain-text answer after reading products, no booklet tried")
        raise ModelRetry("You read store pages but gave a plain-text answer without trying create_booklet. If "
                         "there are offers, request create_booklet as a tool call. Then give your final answer "
                         "with final_result.")
    return RunSummary(booklet_created=booklet is not None, offers_found=len(booklet["offers"]) if booklet else 0,
                      summary=text)


@agent.output_validator
def matches_what_happened(ctx: RunContext[RunState], out: RunSummary | str) -> RunSummary:
    """Catch the agent claiming a booklet it never created (seen in evals: it described the booklet in its
    summary without calling create_booklet). Compares the claim to the actual tool calls."""
    booklet = ctx.deps.booklet
    if "no such tool" in (out if isinstance(out, str) else out.summary).lower():
        # The signature of subAPI's CLI refusing a tool the model tried to run itself (kal_grocery: "the
        # fetch_store_page tool call is failing with 'No such tool available'"). Never a real tool error.
        ctx.deps.tracer.log("output_rejected", reason="gave up after 'No such tool available'")
        raise ModelRetry("'No such tool available' means you tried to run a tool yourself. The tools work: "
                         "request the next tool you need as a tool call in your reply, exactly as you requested "
                         "find_stores.")
    if isinstance(out, str):
        if not any(e["event"] == "tool_call" for e in ctx.deps.tracer.events) and TOOL_EXCUSE.search(out):
            out = RunSummary(booklet_created=False, offers_found=0, summary=out)  # checked as an excuse below
        else:
            out = plain_text_answer(ctx, out)
    if out.booklet_created and booklet is None:
        ctx.deps.tracer.log("output_rejected", reason="claimed a booklet that was never created")
        raise ModelRetry("You said a booklet was created, but create_booklet was never called successfully. "
                         "Call create_booklet now with the offers, or report that no booklet was created.")
    tools_called = [e["tool"] for e in ctx.deps.tracer.events if e["event"] == "tool_call"]
    text = out.summary if isinstance(out, RunSummary) else ""
    if not tools_called and TOOL_EXCUSE.search(text):
        # Seen in the week 2 evals (two_locations): a final answer on step 1 saying "the store lookup tool is
        # unavailable", without calling anything. Only excuses about tools are rejected: a clarifying question
        # before any call ("which area do you mean?" for "near me") is a fair answer (vague_location).
        ctx.deps.tracer.log("output_rejected", reason="answered without calling any tool")
        raise ModelRetry("You answered without calling any tool. The tools are available: request find_stores "
                         "with the shopper's location as a tool call in your reply. Do not try to run it "
                         "yourself (that gives 'No such tool available').")
    tried = "create_booklet" in tools_called
    if out.offers_found > 0 and booklet is None and not tried:
        # Seen in the week 2 evals (kkd_all, landmark): offers found, then "No such tool available:
        # create_booklet". The model tried to run the tool inside subAPI's CLI (started with no native tools)
        # instead of returning it as an emulated tool call, so the retry says how to call it.
        ctx.deps.tracer.log("output_rejected", reason="found offers but never called create_booklet")
        raise ModelRetry(f"You found {out.offers_found} offers but create_booklet was never called. It is "
                         "available, but you cannot run it yourself (that gives 'No such tool available'). "
                         "Request create_booklet as a tool call in your reply, the same way you requested "
                         "fetch_store_page, with those offers.")
    if booklet is not None and (not out.booklet_created or out.offers_found != len(booklet["offers"])):
        ctx.deps.tracer.log("output_rejected", reason="summary does not match the booklet that was created")
        raise ModelRetry(f"create_booklet did run, with {len(booklet['offers'])} offers. "
                         "Report booklet_created=true and that offer count.")
    return out


@agent.tool
def find_stores(ctx: RunContext[RunState], location: str) -> dict:
    """Find stores in or near a location. Returns store ids, names, categories and whether each store
    has an online offers page. If nothing matches, returns the known locations.

    Args:
        location: Area or landmark, e.g. 'Kakkanad'.
    """
    return ctx.deps.call("find_stores", location=location)


@agent.tool
def fetch_store_page(ctx: RunContext[RunState], store_id: str, page: int = 1) -> dict:
    """Fetch one page of a store's offers website and return its products (name, current price,
    previous/struck price, full card text), page banners and has_next_page.

    Args:
        store_id: A store_id returned by find_stores.
        page: Page number, starting at 1.
    """
    return ctx.deps.call("fetch_store_page", store_id=store_id, page=page)


@agent.tool
def create_booklet(ctx: RunContext[RunState], title: str, items: list[BookletItem]) -> dict:
    """Create the offers booklet (HTML + PDF) from the products you judged to be real, current offers.
    Call once, with every offer. Prices are filled in from the fetched pages.

    Args:
        title: Booklet title, e.g. 'Offers near Kakkanad'.
        items: Every offer to include.
    """
    return ctx.deps.call("create_booklet", title=title, items=[i.model_dump() for i in items])


def run_framework(user_input: str, state: RunState, model=None) -> str:
    """model: only for tests (a scripted model); normally subAPI wrapped in TracedModel."""
    if model is None:
        base = OpenAIChatModel(MODEL, provider=OpenAIProvider(openai_client=make_async_client()))
        model = TracedModel(base, state.tracer, state)
    for attempt in (1, 2):
        used = sum(e["event"] == "model_call" for e in state.tracer.events)
        if used >= MAX_STEPS:
            return f"Stopped: reached the limit of {MAX_STEPS} steps before finishing."
        try:
            # a restart gets only the steps that are left, so the step cap still holds for the whole run
            result = agent.run_sync(user_input, deps=state, model=model,
                                    usage_limits=UsageLimits(request_limit=MAX_STEPS - used))
            break
        except UsageLimitExceeded:
            return f"Stopped: reached the limit of {MAX_STEPS} steps before finishing."
        except UnexpectedModelBehavior:
            # Seen in the week 2 evals (kal_grocery, vyt_empty): stuck on "No such tool available". Each retry
            # sees its own earlier excuses in the history and repeats them. Restart once from a clean history;
            # facts already gathered stay in RunState, cost keeps counting.
            stuck = [e for e in state.tracer.events if e["event"] == "output_rejected"][-1:]
            if attempt == 2 or not stuck or "No such tool" not in stuck[0]["reason"]:
                raise
            state.tracer.log("run_restart", reason="stuck on 'No such tool available'; clean history")
            state.forget_call_history()
    return result.output.summary if isinstance(result.output, RunSummary) else result.output

