"""HTTP transport for the subAPI gateway: split timeouts, one retry.

A 429, 502 or 503, or a refused connection, gets one more try after
Retry-After (at most 30 s) or 2 s. A read timeout does not: the gateway
may still be working, and a second wait could pass the run's time limit.
"""

from __future__ import annotations

import logging
import os
import time

import httpx

from agent.errors import ModelError

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_S = 5.0
RETRY_STATUSES = frozenset({429, 502, 503})
DEFAULT_WAIT_S = 2.0
# A longer Retry-After means a plan limit, not a busy queue.
MAX_RETRY_AFTER_S = 30.0


def timeout() -> httpx.Timeout:
    """Connect within 5 s; read within SUBAPI_TIMEOUT_S, default 180."""
    return httpx.Timeout(
        float(os.environ.get("SUBAPI_TIMEOUT_S", "180")), connect=CONNECT_TIMEOUT_S
    )


def post(client: httpx.Client, path: str, body: dict) -> httpx.Response:
    """Post JSON to the gateway, retrying once if it is busy or refuses.

    Args:
        client: Gateway client built with `timeout()`.
        path: Path under the base URL.
        body: JSON request body.

    Returns:
        The reply: a 200, or an error status not worth retrying again.

    Raises:
        ModelError: The gateway could not be reached or timed out.
    """
    attempt = 1
    while True:
        try:
            resp = client.post(path, json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            if attempt > 1:
                log.error("subAPI unreachable at %s (try %d): %s", client.base_url, attempt, exc)
                raise ModelError(
                    f"could not reach subAPI at {client.base_url} (is `npm start` running?)"
                ) from exc
            log.warning("subAPI unreachable at %s; retrying: %s", client.base_url, exc)
            wait = DEFAULT_WAIT_S
        except httpx.ReadTimeout as exc:
            log.error("subAPI gave no answer within %s s: %r", client.timeout.read, exc)
            raise ModelError(
                f"subAPI did not answer within {client.timeout.read:.0f} s "
                "(queue busy or slow model); try again later"
            ) from exc
        except httpx.HTTPError as exc:
            log.error("subAPI request to %s failed: %r", client.base_url, exc)
            raise ModelError(f"subAPI request failed: {type(exc).__name__}") from exc
        else:
            wait = _retry_wait(resp) if attempt == 1 else None
            if wait is None:
                return resp
            log.warning("subAPI answered %s; retrying in %.1f s", resp.status_code, wait)
        time.sleep(wait)
        attempt += 1


def _retry_wait(resp: httpx.Response) -> float | None:
    """Seconds to wait before retrying; None means do not retry."""
    if resp.status_code not in RETRY_STATUSES:
        return None
    header = resp.headers.get("Retry-After")
    try:
        wait = float(header) if header else DEFAULT_WAIT_S
    except ValueError:
        log.warning("subAPI sent Retry-After %r, not seconds; waiting the default", header)
        wait = DEFAULT_WAIT_S
    return max(wait, 0.0) if wait <= MAX_RETRY_AFTER_S else None
