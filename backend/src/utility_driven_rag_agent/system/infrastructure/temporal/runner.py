"""PingRunner adapter: every ping is one Temporal workflow."""

from collections.abc import Callable
import datetime

import temporalio.client
import temporalio.service

from utility_driven_rag_agent.shared import errors
from utility_driven_rag_agent.system.domain import ping
from utility_driven_rag_agent.system.infrastructure.temporal import workflows

_WORKFLOW_TYPE = workflows.PingWorkflow.__name__
_DEFAULT_RUN_TIMEOUT = datetime.timedelta(seconds=30)


class TemporalPingRunner:
    """Starts ping workflows and reads their state.

    Implements `ping_service.PingRunner`. The ping id is the workflow id.
    """

    def __init__(
        self,
        get_client: Callable[[], temporalio.client.Client],
        task_queue: str,
        run_timeout: datetime.timedelta = _DEFAULT_RUN_TIMEOUT,
    ) -> None:
        """Initializes the runner.

        Args:
            get_client: Returns the connected Temporal client. Called on each
                use, so the runner can be built before the client connects.
            task_queue: The queue the worker listens on.
            run_timeout: How long a ping may take from start to finish. A
                ping that is not done by then fails, so it cannot stay
                "running" forever when no worker is up.
        """
        self._get_client = get_client
        self._task_queue = task_queue
        self._run_timeout = run_timeout

    async def start(self, ping_id: str, request: ping.PingRequest) -> None:
        """Starts a ping workflow and returns without waiting for it."""
        await self._get_client().start_workflow(
            workflows.PingWorkflow.run,
            request,
            id=ping_id,
            task_queue=self._task_queue,
            execution_timeout=self._run_timeout,
        )

    async def fetch(self, ping_id: str) -> ping.Ping:
        """Returns the current state of a ping workflow.

        Raises:
            errors.NotFoundError: No ping workflow has this id.
        """
        handle = self._get_client().get_workflow_handle_for(
            workflows.PingWorkflow.run, ping_id
        )
        try:
            description = await handle.describe()
        except temporalio.service.RPCError as error:
            if error.status == temporalio.service.RPCStatusCode.NOT_FOUND:
                raise _not_found(ping_id) from error
            raise
        if description.workflow_type != _WORKFLOW_TYPE:
            raise _not_found(ping_id)

        match description.status:
            case temporalio.client.WorkflowExecutionStatus.RUNNING:
                return ping.Ping(
                    id=ping_id, status=ping.PingStatus.RUNNING, pong=None
                )
            case temporalio.client.WorkflowExecutionStatus.COMPLETED:
                return ping.Ping(
                    id=ping_id,
                    status=ping.PingStatus.COMPLETED,
                    pong=await handle.result(),
                )
            case _:
                return ping.Ping(
                    id=ping_id, status=ping.PingStatus.FAILED, pong=None
                )


def _not_found(ping_id: str) -> errors.NotFoundError:
    return errors.NotFoundError(f"No ping with id {ping_id!r}.")
