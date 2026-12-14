"""Offline guard: refuse outbound connections to public addresses (replay "network off").

``install()`` patches ``socket.socket.connect``/``connect_ex`` and ``socket.create_connection``
so only loopback, private (RFC 1918 / ULA), link-local and Unix sockets are allowed; anything
else raises ``OfflineError`` (an ``OSError``). The launcher installs it in its own process
and, through ``sitecustomize`` on ``PYTHONPATH``, in the LiteLLM process (``--offline``).
"""

from __future__ import annotations

import ipaddress
import socket
from typing import Any

_INSTALLED = False
blocked: list[str] = []


class OfflineError(OSError):
    """An outbound connection to a public address was attempted in offline mode."""


def _allowed_host(host: Any) -> bool:
    if not isinstance(host, str):
        return True
    if host in ("localhost", ""):
        return True
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            return False
        return all(_allowed_host(info[4][0]) for info in infos)
    return ip.is_loopback or ip.is_private or ip.is_link_local


def _check(sock_family: int, address: Any) -> None:
    if sock_family == getattr(socket, "AF_UNIX", -1):
        return
    host = address[0] if isinstance(address, tuple) and address else None
    if not _allowed_host(host):
        blocked.append(str(host))
        raise OfflineError(f"telltale offline mode: outbound connection to {host} blocked")


def install() -> None:
    """Install the guard once per process (idempotent)."""
    global _INSTALLED
    if _INSTALLED:
        return
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def connect(self: socket.socket, address: Any) -> Any:
        _check(self.family, address)
        return original_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> Any:
        _check(self.family, address)
        return original_connect_ex(self, address)

    socket.socket.connect = connect  # type: ignore[method-assign]
    socket.socket.connect_ex = connect_ex  # type: ignore[method-assign]
    _INSTALLED = True


def is_installed() -> bool:
    return _INSTALLED
