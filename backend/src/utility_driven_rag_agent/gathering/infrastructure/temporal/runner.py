"""ComparisonRunner adapter: every comparison is one Temporal workflow."""

import asyncio
from collections.abc import Callable
import datetime

import temporalio.client
import temporalio.service

from utility_driven_rag_agent.gathering.application import comparison_service
from utility_driven_rag_agent.gathering.domain import comparisons
from utility_driven_rag_agent.gathering.infrastructure.temporal import workflows
from utility_driven_rag_agent.shared import errors

_WORKFLOW_TYPE = workflows.ComparisonWorkflow.__name__
# Two runs, each inside its own time limit, and what is around them.
_DEFAULT_RUN_TIMEOUT = datetime.timedelta(minutes=10)
# How long to wait for a worker to answer a question about a comparison.
_QUERY_SECONDS = 5.0

_RUNNING = temporalio.client.WorkflowExecutionStatus.RUNNING
_COMPLETED = temporalio.client.WorkflowExecutionStatus.COMPLETED


class TemporalComparisonRunner:
    """Starts comparison workflows and reads their state.

    Implements `comparison_service.ComparisonRunner`. The comparison id is
    the workflow id.
    """

    def __init__(
        self,
        get_client: Callable[[], temporalio.client.Client],
        task_queue: str,
        run_timeout: datetime.timedelta = _DEFAULT_RUN_TIMEOUT,
    ) -> None:
        """Initializes the runner.

        Args:
            get_client: Returns the connected Temporal client. Called on
                each use, so the runner can be built before it connects.
            task_queue: The queue the worker listens on.
            run_timeout: How long a comparison may take. One that is not
                done by then fails, so it cannot stay "running" forever
                when no worker is up.
        """
        self._get_client = get_client
        self._task_queue = task_queue
        self._run_timeout = run_timeout

    async def start(
        self, comparison_id: str, request: comparisons.ComparisonRequest
    ) -> None:
        """Starts a comparison workflow and returns without waiting."""
        await self._get_client().start_workflow(
            workflows.ComparisonWorkflow.run,
            request,
            id=comparison_id,
            task_queue=self._task_queue,
            execution_timeout=self._run_timeout,
        )

    async def fetch(
        self, comparison_id: str, cursor: int
    ) -> comparison_service.Comparison:
        """Returns a comparison's state and its events from `cursor` on.

        The state comes from the workflow itself, so a worker must be up
        to answer. When none answers in time, the comparison is returned
        with no events and a line that says so.

        Raises:
            errors.NotFoundError: No comparison workflow has this id.
        """
        handle = self._get_client().get_workflow_handle_for(
            workflows.ComparisonWorkflow.run, comparison_id
        )
        try:
            description = await handle.describe()
        except temporalio.service.RPCError as error:
            if error.status == temporalio.service.RPCStatusCode.NOT_FOUND:
                raise _not_found(comparison_id) from error
            raise
        if description.workflow_type != _WORKFLOW_TYPE:
            raise _not_found(comparison_id)

        if description.status == _RUNNING:
            status = comparisons.ComparisonStatus.RUNNING
        elif description.status == _COMPLETED:
            status = comparisons.ComparisonStatus.COMPLETED
        else:
            status = comparisons.ComparisonStatus.FAILED
        try:
            async with asyncio.timeout(_QUERY_SECONDS):
                progress = await handle.query(
                    workflows.ComparisonWorkflow.progress, cursor
                )
        except (
            TimeoutError,
            temporalio.service.RPCError,
            temporalio.client.WorkflowQueryFailedError,
            temporalio.client.WorkflowQueryRejectedError,
        ):
            progress = comparison_service.Progress(
                next_cursor=cursor,
                error=(
                    "No worker answered for this comparison. "
                    "Is the worker running?"
                ),
            )
        if status is comparisons.ComparisonStatus.FAILED and not progress.error:
            progress = progress.model_copy(
                update={"error": f"The workflow ended as {description.status}."}
            )
        return comparison_service.Comparison(
            id=comparison_id, status=status, progress=progress
        )


def _not_found(comparison_id: str) -> errors.NotFoundError:
    return errors.NotFoundError(f"No comparison with id {comparison_id!r}.")
