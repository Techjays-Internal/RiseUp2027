"""Run Forkcast: `uv run python -m forkcast` then open http://localhost:8000."""

import copy
import ipaddress
import logging
import os
from urllib.parse import unquote_plus

import uvicorn
import uvicorn.config

from forkcast.config import Settings, load_settings
from forkcast.server import MAX_WS_MESSAGE_BYTES, create_app
from forkcast.telemetry import configure_logging

# Query parameters whose values must never reach the access log.
SECRET_PARAMS = {"token", "user", "api_key", "key"}


def redact_query(path: str) -> str:
    """`/?token=abc&x=1` -> `/?token=REDACTED&x=1`."""
    base, sep, query = path.partition("?")
    if not sep:
        return path
    pairs = []
    for pair in query.split("&"):
        name, eq, _ = pair.partition("=")
        secret = eq and unquote_plus(name).lower() in SECRET_PARAMS
        pairs.append(f"{name}=REDACTED" if secret else pair)
    return f"{base}?{'&'.join(pairs)}"


class RedactQueryFilter(logging.Filter):
    """Redacts secret query values in uvicorn's access log (the path is one of the args)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                redact_query(a) if isinstance(a, str) and a.startswith("/") else a for a in record.args
            )
        return True


def uvicorn_log_config(fmt: str = "text") -> dict:
    config = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    if fmt == "json":
        for name in ("default", "access"):
            config["formatters"][name] = {"()": "forkcast.telemetry.JsonFormatter"}
    config.setdefault("filters", {})["redact_query"] = {"()": RedactQueryFilter}
    config["loggers"]["uvicorn.access"]["filters"] = ["redact_query"]
    return config


def is_loopback(host: str) -> bool:
    if host.lower() in ("localhost", "localhost."):
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def check_bind(host: str, settings: Settings) -> None:
    """Anything beyond this machine must present the access token."""
    if not is_loopback(host) and not settings.access_token:
        raise SystemExit(
            f"Refusing to listen on {host} without an access token: anyone who can reach it could "
            "use your Gemini key and read the food log. Set FORKCAST_ACCESS_TOKEN to a long random "
            "string (e.g. `python -c 'import secrets; print(secrets.token_urlsafe(32))'`), "
            "or use FORKCAST_HOST=127.0.0.1."
        )


def main() -> None:
    settings = load_settings()
    configure_logging(settings.log_format)
    host = os.environ.get("FORKCAST_HOST", "127.0.0.1")
    port = int(os.environ.get("FORKCAST_PORT", "8000"))
    check_bind(host, settings)
    uvicorn.run(
        create_app(settings),
        host=host,
        port=port,
        ws_max_size=MAX_WS_MESSAGE_BYTES,
        log_config=uvicorn_log_config(settings.log_format),
    )


if __name__ == "__main__":
    main()
