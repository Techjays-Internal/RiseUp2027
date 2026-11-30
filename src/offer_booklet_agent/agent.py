"""Week 1 Thursday: the same agent rebuilt on Pydantic AI, talking to subAPI over Chat Completions."""

import time

from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelHTTPError, ModelRetry, RunContext, UsageLimitExceeded, UsageLimits
from pydantic_ai.messages import TextPart, ToolCallPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.openai import OpenAIProvider

from .config import MAX_STEPS, MODEL, make_async_client
from .prompts import INSTRUCTIONS
from .tools import RunState
from .tracing import Tracer

RETRIES_ON_BAD_OUTPUT = 2


class TracedModel(WrapperModel):
    """Wraps the real model so every model call lands in our trace with tokens and latency."""

    def __init__(self, wrapped, tracer: Tracer):
        super().__init__(wrapped)
        self.tracer = tracer

    async def request(self, messages, model_settings, model_request_parameters):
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


class BookletItem(BaseModel):
    store_id: str
    sku: str
    offer_label: str | None = Field(None, description="Short label for deals without a price drop, "
                                                      "e.g. 'Buy 1 Get 1 Free'")


class RunSummary(BaseModel):
    booklet_created: bool = Field(description="True only if create_booklet was called and returned created=true")
    offers_found: int = Field(description="Number of offers put in the booklet (0 if none)")
    summary: str = Field(description="Short summary for the shopper: stores checked, offers, skipped stores and why")


agent = Agent(deps_type=RunState, output_type=RunSummary, instructions=INSTRUCTIONS, retries=2)


@agent.output_validator
def matches_what_happened(ctx: RunContext[RunState], out: RunSummary) -> RunSummary:
    """Catch the agent claiming a booklet it never created (seen in evals: it described the booklet in its
    summary without calling create_booklet). Compares the claim to the actual tool calls."""
    booklet = ctx.deps.booklet
    if out.booklet_created and booklet is None:
        ctx.deps.tracer.log("output_rejected", reason="claimed a booklet that was never created")
        raise ModelRetry("You said a booklet was created, but create_booklet was never called successfully. "
                         "Call create_booklet now with the offers, or report that no booklet was created.")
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


def run_framework(user_input: str, state: RunState) -> str:
    base = OpenAIChatModel(MODEL, provider=OpenAIProvider(openai_client=make_async_client()))
    model = TracedModel(base, state.tracer)
    try:
        result = agent.run_sync(user_input, deps=state, model=model,
                                usage_limits=UsageLimits(request_limit=MAX_STEPS))
    except UsageLimitExceeded:
        return f"Stopped: reached the limit of {MAX_STEPS} steps before finishing."
    return result.output.summary

