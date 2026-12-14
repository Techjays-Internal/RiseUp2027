"""Local PostgreSQL with pgvector, without Docker (ADR-1217-2005).

    make db

Run by `uv` in its own Python 3.12 environment that holds only
`pgserver`, which ships PostgreSQL 16 and pgvector as a wheel. The
application's Python 3.14 environment is not touched: it reaches this
server through DATABASE_URL like any other PostgreSQL.

The data lives in `data/pg/` (git-ignored). The server listens on
127.0.0.1 only and trusts local connections: it is for development on
one machine. Stop it with Ctrl-C.
"""

import os
import pathlib
import signal
import subprocess
import sys
import time

# pgserver is installed only in this script's own Python 3.12 environment
# (see `make db`), never in the application's. So the type checker, which
# runs in the application's environment, cannot see it.
import pgserver  # pyright: ignore[reportMissingImports]
import pgserver.postgres_server  # pyright: ignore[reportMissingImports]

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_BIN = pgserver.postgres_server.POSTGRES_BIN_PATH
HOST = "127.0.0.1"
PORT = os.environ.get("DEV_POSTGRES_PORT", "5433")
DATABASE = os.environ.get("DEV_POSTGRES_DB", "utility_rag")
USER = "postgres"


def _tool(name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(_BIN / name), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )


def main() -> None:
    """Starts the server, makes the database, and waits until stopped."""
    data = pathlib.Path(os.environ.get("DEV_POSTGRES_DATA", _ROOT / "data/pg"))
    data.parent.mkdir(parents=True, exist_ok=True)
    if not (data / "PG_VERSION").exists():
        pgserver.initdb(
            ["--auth=trust", "--encoding=utf8", "-U", USER], pgdata=data
        )
    server = subprocess.Popen(
        [
            str(_BIN / "postgres"),
            "-D",
            str(data),
            "-h",
            HOST,
            "-p",
            PORT,
            # Keep the socket file inside the data folder.
            "-k",
            str(data),
        ]
    )

    def stop(*_: object) -> None:
        # SIGINT asks PostgreSQL for a fast, clean shutdown.
        server.send_signal(signal.SIGINT)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    for _ in range(100):
        if server.poll() is not None:
            sys.exit(f"PostgreSQL stopped at once, exit {server.returncode}.")
        ready = _tool("pg_isready", "-h", HOST, "-p", PORT, "-U", USER)
        if ready.returncode == 0:
            break
        time.sleep(0.2)
    else:
        stop()
        sys.exit("PostgreSQL did not become ready in 20 seconds.")

    made = _tool("createdb", "-h", HOST, "-p", PORT, "-U", USER, DATABASE)
    if made.returncode != 0 and "already exists" not in made.stderr:
        stop()
        sys.exit(f"Could not create the database: {made.stderr.strip()}")
    version = _tool("postgres", "--version").stdout.strip()
    print(f"{version}, data in {data}", flush=True)
    print(
        f"DATABASE_URL=postgresql://{USER}@{HOST}:{PORT}/{DATABASE}",
        flush=True,
    )
    sys.exit(server.wait())


if __name__ == "__main__":
    main()
