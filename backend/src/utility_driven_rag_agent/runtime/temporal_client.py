"""The one place that knows how to connect to Temporal."""

from pydantic_ai.durable_exec import temporal as pai_temporal
import temporalio.client

from utility_driven_rag_agent.runtime import settings


async def connect(config: settings.Settings) -> temporalio.client.Client:
    """Connects to Temporal.

    `PydanticAIPlugin` makes Pydantic models work as workflow and activity
    arguments. `LogfirePlugin` traces workflows, so call
    `observability.configure()` before this. Workers built from this client
    inherit both plugins: do not add them to the worker again.
    """
    return await temporalio.client.Client.connect(
        config.temporal_address,
        namespace=config.temporal_namespace,
        plugins=[
            pai_temporal.PydanticAIPlugin(),
            pai_temporal.LogfirePlugin(),
        ],
    )


class ClientHolder:
    """Holds the client for adapters that are built before it connects.

    `api.create_app()` builds routes and adapters before the server's event
    loop exists, but connecting needs that loop. Adapters take `holder.get`
    and call it on each use.
    """

    def __init__(self, config: settings.Settings) -> None:
        """Initializes the holder without connecting.

        Args:
            config: Where and how to connect.
        """
        self._config = config
        self._client: temporalio.client.Client | None = None

    async def connect(self) -> None:
        """Connects. Call once, when the process starts."""
        self._client = await connect(self._config)

    def get(self) -> temporalio.client.Client:
        """Returns the connected client.

        Raises:
            RuntimeError: `connect()` has not been awaited yet.
        """
        if self._client is None:
            raise RuntimeError("Temporal client used before connect().")
        return self._client
