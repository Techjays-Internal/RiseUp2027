"""Runs a local Temporal dev server, without Docker.

    uv run python scripts/dev_temporal.py

The first run downloads the Temporal CLI. Workflows are kept in memory and
are gone when the server stops. Stop it with Ctrl+C.
"""

import asyncio
import contextlib

import temporalio.testing

_GRPC_PORT = 7233
_UI_PORT = 8233


async def main() -> None:
    """Starts the server and keeps it running until cancelled."""
    environment = await temporalio.testing.WorkflowEnvironment.start_local(
        port=_GRPC_PORT, ui=True, ui_port=_UI_PORT
    )
    # The server prints its own banner with the addresses.
    async with environment:
        await asyncio.Event().wait()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
