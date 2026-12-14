"""Workflows: the durable outline of a run.

Temporal re-imports this file in a sandbox for every run. Keep it free of
side effects, and import our own modules inside `imports_passed_through()`
so they are loaded once instead of once per run.
"""

import datetime

from temporalio import common
from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from utility_driven_rag_agent.system.domain import ping
    from utility_driven_rag_agent.system.infrastructure.temporal import (
        activities,
    )


@workflow.defn
class PingWorkflow:
    """Answers one ping."""

    @workflow.run
    async def run(self, request: ping.PingRequest) -> ping.Pong:
        """Runs the ping and returns its pong."""
        # Always bound the retries. Temporal's default is to retry a failing
        # activity forever, which for a model call means paying forever.
        return await workflow.execute_activity_method(
            activities.PingActivities.answer_ping,
            request,
            start_to_close_timeout=datetime.timedelta(seconds=10),
            retry_policy=common.RetryPolicy(maximum_attempts=3),
        )
