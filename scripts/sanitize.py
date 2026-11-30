#!/usr/bin/env python3
"""Mask what should not be committed from command output before it becomes evidence.

    python scripts/sanitize.py < raw.txt > clean.txt
    python scripts/sanitize.py file ...                 rewrite the files in place

Masks: AWS account IDs (keeps the last 4 digits), public IPv4 addresses and their sslip.io hostnames, email addresses,
access key IDs, and SSO/assumed-role session names. Keeps private, documentation and the offline plan's fake values
(10.x, 172.16-31.x, 192.168.x, 203.0.113.x, 198.51.100.x, 192.0.2.x, 000000000000) so plans stay readable.
Standard library only.
"""

from __future__ import annotations

import ipaddress
import re
import sys
from pathlib import Path

DOC_NETS = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def _keep_ip(text: str) -> bool:
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return True  # not an address (a version number, say)
    return ip.is_private or ip.is_loopback or ip.is_unspecified or ip.is_link_local or any(ip in n for n in DOC_NETS)


def _ip(match: re.Match[str]) -> str:
    return match.group(0) if _keep_ip(match.group(0)) else "x.x.x.x"


def _sslip(match: re.Match[str]) -> str:
    dotted = match.group(1).replace("-", ".")
    return match.group(0) if _keep_ip(dotted) else "x-x-x-x.sslip.io"


def _account(match: re.Match[str]) -> str:
    value = match.group(0)
    return value if value == "000000000000" else "********" + value[-4:]


RULES = [
    (re.compile(r"\b((?:\d{1,3}-){3}\d{1,3})\.sslip\.io\b"), _sslip),
    (re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"), _ip),
    (re.compile(r"(?<!\d)\d{12}(?!\d)"), _account),
    (re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"), lambda m: m.group(1) + "****************"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), lambda m: m.group(0) if m.group(0).endswith("@example.com") else "<email>"),
    (re.compile(r"(assumed-role/[^/\s\"]+/)[^\s\"]+"), lambda m: m.group(1) + "<session>"),
]


def sanitize(text: str) -> str:
    for pattern, repl in RULES:
        text = pattern.sub(repl, text)
    return text


def main(argv: list[str]) -> int:
    if not argv:
        sys.stdout.write(sanitize(sys.stdin.read()))
        return 0
    for name in argv:
        path = Path(name)
        path.write_text(sanitize(path.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
