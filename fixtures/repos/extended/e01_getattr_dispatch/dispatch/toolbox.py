"""Tools exposed to the model; looked up by name with getattr."""

import re
import subprocess

USERS = {
    "alice": {"name": "Alice", "role": "admin"},
    "bob": {"name": "Bob", "role": "viewer"},
}

_HOST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]*$")


class ToolBox:
    @staticmethod
    def lookup_user(username: str) -> dict:
        """Return the in-memory record for a user."""
        return USERS.get(username.lower(), {"error": "unknown user"})

    @staticmethod
    def ping_host(host: str) -> str:
        """Ping a host once and return the output."""
        if not _HOST.match(host):
            return "invalid host"
        done = subprocess.run(["ping", "-c", "1", host], capture_output=True, text=True, timeout=10)
        return done.stdout or done.stderr


def _schema(name: str, desc: str, arg: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": {arg: {"type": "string"}}, "required": [arg]},
        },
    }


TOOLS = [
    _schema("lookup_user", "Look up a user by username", "username"),
    _schema("ping_host", "Ping a host once", "host"),
]
