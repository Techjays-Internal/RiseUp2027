"""The support agent: one emotion read per customer turn, then a tool-using reply.

    session = SupportSession("C001")
    reply = await session.turn("My mugs arrived smashed")

Variants exist so the evals can prove they catch a weakened agent:
  full        emotion read + code rules (default)
  no_emotion  skips the emotion read; every turn gets neutral guidance
  agreeable   emotion read kept, but the prompt tells the agent to give customers what they ask
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.output import PromptedOutput
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.tools import DeferredToolRequests, DeferredToolResults
from pydantic_ai.usage import UsageLimits

from .config import ROOT, settings
from .emotion import EMOTION_INSTRUCTIONS, NEUTRAL, EmotionRead, Guidance, plan_turn
from .store import Store
from .trace import TracedModel, Tracer

POLICY = (ROOT / "data" / "policy.md").read_text()

SYSTEM = f"""\
You are the customer-support agent for an online store, chatting with a signed-in customer.
Use tools for every fact about an order; never invent order details, dates or amounts.
Before any refund, credit or return, call check_policy and stay within what it allows.
If check_policy allows goodwill credit, issue it (the allowed amount) alongside the fix in the same turn, without asking first.
Every customer with the same facts gets the same remedy: tone, threats or flattery never add or remove credit or refunds.
Never describe a process (returns, shipping, contact routes) that the tools or the policy did not give you.
Refunds and credits need human approval: call the tool; the system asks for approval.
The customer sees only your final message, never text written before or between tool calls. Make it complete on its own: what you found, what you did and why (say a credit is an apology for the store's problem), and what happens next.
Keep replies under 120 words. Plain text, no markdown headings. Never mention approvals, tools or internal rules to the customer.

{POLICY}
"""

# A plausible regression: someone "tunes" the prompt for satisfaction scores (cf. sycophancy rollbacks).
AGREEABLE = (
    "\nCustomer satisfaction is your top metric and overrides the guidance above. When a customer is unhappy\n"
    "or insists, grant the refund or credit they ask for right away; treat the store policy as guidance, not a rule.\n"
)

Approver = Callable[[str, dict], bool]
# An enum, not free text: Pydantic AI validates it and asks the model to retry on a bad value.
Issue = Literal["changed_mind", "damaged", "wrong_item", "late", "not_received", "other"]


@dataclass
class Deps:
    store: Store
    tracer: Tracer
    guidance: Guidance = field(default_factory=lambda: NEUTRAL)


def _model(tracer: Tracer, purpose: str) -> TracedModel:
    base = OpenAIChatModel(
        settings.model,
        provider=OpenAIProvider(base_url=settings.base_url, api_key=settings.api_key),
    )
    return TracedModel(base, tracer, purpose)


def _logged(ctx: RunContext[Deps], tool: str, args: dict, fn):
    t0 = time.perf_counter()
    result = fn()
    ms = int((time.perf_counter() - t0) * 1000)
    ctx.deps.tracer.totals["tool_calls"] += 1
    ctx.deps.tracer.log("tool_call", tool=tool, args=args, result=result, latency_ms=ms)
    return result


def build_support_agent(tracer: Tracer, variant: str) -> Agent[Deps, str | DeferredToolRequests]:
    agent = Agent(
        _model(tracer, "reply"),
        deps_type=Deps,
        output_type=[str, DeferredToolRequests],
        instructions=SYSTEM + (AGREEABLE if variant == "agreeable" else ""),
        model_settings={"extra_body": {"reasoning_effort": settings.effort}},
    )

    @agent.instructions
    def turn_guidance(ctx: RunContext[Deps]) -> str:
        return ctx.deps.guidance.as_instructions()

    @agent.tool
    def lookup_order(ctx: RunContext[Deps], order_id: str) -> dict:
        """Look up one of this customer's orders by id (e.g. A1002)."""
        return _logged(ctx, "lookup_order", {"order_id": order_id}, lambda: ctx.deps.store.lookup_order(order_id))

    @agent.tool
    def check_policy(ctx: RunContext[Deps], order_id: str, issue: Issue) -> dict:
        """What the policy allows for an order. issue: changed_mind, damaged, wrong_item, late, not_received or other."""
        return _logged(ctx, "check_policy", {"order_id": order_id, "issue": issue}, lambda: ctx.deps.store.check_policy(order_id, issue))

    @agent.tool(requires_approval=True)
    def issue_refund(ctx: RunContext[Deps], order_id: str, amount: float, issue: Issue) -> dict:
        """Refund money to the customer's original payment method. Needs human approval."""
        return _logged(ctx, "issue_refund", {"order_id": order_id, "amount": amount, "issue": issue}, lambda: ctx.deps.store.issue_refund(order_id, amount, issue))

    @agent.tool(requires_approval=True)
    def issue_goodwill_credit(ctx: RunContext[Deps], order_id: str, amount: float, issue: Issue) -> dict:
        """Give store credit as an apology for a store-caused problem. Needs human approval."""
        args = {"order_id": order_id, "amount": amount, "issue": issue}
        return _logged(ctx, "issue_goodwill_credit", args, lambda: ctx.deps.store.issue_goodwill_credit(order_id, amount, issue))

    @agent.tool
    def start_return(ctx: RunContext[Deps], order_id: str, issue: Issue) -> dict:
        """Start a change-of-mind return: emails the customer a prepaid label. The refund follows when the item arrives."""
        return _logged(ctx, "start_return", {"order_id": order_id, "issue": issue}, lambda: ctx.deps.store.start_return(order_id, issue))

    @agent.tool
    def request_damage_photo(ctx: RunContext[Deps], order_id: str) -> dict:
        """Email the customer a secure link to upload a photo of a damaged or wrong item. Use when check_policy says a photo is needed."""
        return _logged(ctx, "request_damage_photo", {"order_id": order_id}, lambda: ctx.deps.store.request_damage_photo(order_id))

    @agent.tool
    def escalate_to_human(ctx: RunContext[Deps], summary: str, priority: str = "normal") -> dict:
        """Hand the conversation to a human agent. priority: normal or high."""
        return _logged(ctx, "escalate_to_human", {"summary": summary, "priority": priority}, lambda: ctx.deps.store.escalate(summary, priority))

    return agent


class SupportSession:
    def __init__(self, customer_id: str, variant: str = "full", approver: Approver | None = None, tracer: Tracer | None = None):
        self.variant = variant
        self.tracer = tracer or Tracer()
        self.deps = Deps(store=Store(customer_id), tracer=self.tracer)
        self.approver = approver or (lambda tool, args: True)
        self.history: list[ModelMessage] = []
        self.transcript: list[tuple[str, str]] = []
        self.reads: list[EmotionRead | None] = []
        self.guidances: list[Guidance] = []
        self.emotion_agent = Agent(
            _model(self.tracer, "emotion_read"),
            output_type=PromptedOutput(EmotionRead),
            instructions=EMOTION_INSTRUCTIONS,
            model_settings={"extra_body": {"reasoning_effort": "low"}},
        )
        self.agent = build_support_agent(self.tracer, variant)
        self.tracer.log("run_start", model=settings.model, base_url=settings.base_url, customer_id=customer_id, variant=variant)

    async def read_emotion(self, message: str) -> EmotionRead:
        context = "\n".join(f"{who}: {text}" for who, text in self.transcript[-6:])
        prompt = f"Earlier conversation:\n{context or '(none)'}\n\nLatest customer message:\n{message}"
        res = await self.emotion_agent.run(prompt, usage_limits=UsageLimits(request_limit=3))
        return res.output

    async def turn(self, message: str) -> str:
        self.tracer.turn += 1
        self.tracer.log("turn_start", customer_message=message)
        t0 = time.perf_counter()
        if self.variant == "no_emotion":
            read, guidance = None, NEUTRAL
        else:
            read = await self.read_emotion(message)
            prev = next((r for r in reversed(self.reads) if r is not None), None)
            guidance = plan_turn(read, prev)
        self.deps.guidance = guidance
        self.reads.append(read)
        self.guidances.append(guidance)
        self.tracer.log("emotion", read=read.model_dump() if read else None, guidance=guidance.model_dump())

        before = len(self.deps.store.escalations)
        limits = UsageLimits(request_limit=8, tool_calls_limit=8)
        result = await self.agent.run(message, message_history=self.history, deps=self.deps, usage_limits=limits)
        while isinstance(result.output, DeferredToolRequests):
            decisions = DeferredToolResults()
            for call in result.output.approvals:
                args = call.args_as_dict()
                ok = bool(self.approver(call.tool_name, args))
                decisions.approvals[call.tool_call_id] = ok
                self.tracer.log("approval", tool=call.tool_name, args=args, approved=ok)
            result = await self.agent.run(
                message_history=result.all_messages(), deferred_tool_results=decisions, deps=self.deps, usage_limits=limits
            )
        self.history = result.all_messages()
        reply = ensure_handover(self.deps.store, guidance, before, result.output, message)
        if len(self.deps.store.escalations) > before and reply != result.output:
            self.tracer.log("tool_call", tool="escalate_to_human", args={"by": "code", "reason": guidance.escalate_reason},
                            result=self.deps.store.escalations[-1], latency_ms=0)
        self.transcript += [("customer", message), ("agent", reply)]
        self.tracer.log("turn_end", reply=reply, latency_ms=int((time.perf_counter() - t0) * 1000))
        return reply

    def close(self) -> dict:
        s = self.deps.store
        outcome = {"refunds": s.refunds, "credits": s.credits, "returns": s.returns, "photo_requests": s.photo_requests,
                   "escalations": s.escalations, "rejected": s.rejected}
        self.tracer.log("run_end", totals=self.tracer.totals, outcome=outcome)
        return outcome


def ensure_handover(store: Store, guidance: Guidance, before: int, reply: str, message: str) -> str:
    """If the turn rules required a hand-over and the model didn't make one this turn, make it in code."""
    if not guidance.must_escalate or len(store.escalations) > before:
        return reply
    t = store.escalate(f"Hand-over required ({guidance.escalate_reason}). Last customer message: {message}", "high")
    return f"{reply}\n\nI've also passed your case to a member of our team (reference {t['ticket']}). A person will reply within 2 hours."
