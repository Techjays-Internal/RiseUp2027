"""Action policy: what Sherlog will even propose. Enforced in code after the model's report, never by the prompt alone.

Rules: a block targets one public IP that is not allowlisted and needs confidence >= 0.8 (WAF rules do not: a path
rule is cheaper to be wrong about, and a human still approves it); ttl_hours 1 to 24 for both. Refused proposals are kept (with the reason) so a human can see what the
model wanted. If the policy file exists but cannot be read, IP blocks are refused: an unknown allowlist must not
mean an empty one.
"""
from __future__ import annotations

import ipaddress
import json
import os
import pathlib

from agent.schemas import RecommendedAction, RejectedAction

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "state" / "policy.json"
MIN_CONFIDENCE = 0.8
MAX_TTL_HOURS = 24


def _unmap(ip):
    return ip.ipv4_mapped if getattr(ip, "ipv4_mapped", None) else ip


class Policy:
    def __init__(self, allowlist: list[str] | None = None, *, unreadable: bool = False):
        self.nets, self.warnings, self.unreadable = [], [], unreadable
        self.entries: list[str] = []
        for entry in allowlist or []:
            try:
                self.nets.append(ipaddress.ip_network(str(entry).strip(), strict=False))
                self.entries.append(str(entry).strip())
            except ValueError:
                self.warnings.append(f"ignored allowlist entry {entry!r}: not an IP or CIDR")

    @classmethod
    def load(cls, path: pathlib.Path | str | None = None) -> "Policy":
        path = pathlib.Path(path or DEFAULT_PATH)
        entries: list[str] = []
        unreadable = False
        if path.exists():
            try:
                data = json.loads(path.read_text())
                entries = list(data.get("allowlist", []))
            except (OSError, ValueError, AttributeError, TypeError):
                unreadable = True
        entries += [e for e in os.environ.get("SHERLOG_ALLOWLIST", "").replace(";", ",").split(",") if e.strip()]
        return cls(entries, unreadable=unreadable)

    def allowlisted(self, ip) -> bool:
        return any(ip in n for n in self.nets if n.version == ip.version)

    def check(self, a: RecommendedAction) -> str | None:
        """None if the action may be proposed, else the reason it may not."""
        if not 1 <= a.ttl_hours <= MAX_TTL_HOURS:
            return f"ttl {a.ttl_hours}h is outside 1 to {MAX_TTL_HOURS} hours"
        if a.type.value != "block_ip":
            return None
        if a.confidence < MIN_CONFIDENCE:
            return f"confidence {a.confidence:.2f} is below the {MIN_CONFIDENCE} floor"
        if self.unreadable:
            return "policy file unreadable: IP blocks refused until it is fixed"
        try:
            ip = _unmap(ipaddress.ip_address(a.target.strip()))
        except ValueError:
            return ("target is a network, not a single IP" if "/" in a.target else "target is not a valid IP address")
        if not ip.is_global or ip.is_multicast:
            return f"{ip} is an internal, reserved or non-routable address"
        if self.allowlisted(ip):
            return f"{ip} is on the allowlist"
        return None


def apply_policy(actions: list[RecommendedAction], policy: Policy) -> tuple[list[RecommendedAction], list[RejectedAction]]:
    kept, rejected = [], []
    for a in actions:
        why = policy.check(a)
        (rejected.append(RejectedAction(action=a, reason=why)) if why else kept.append(a))
    return kept, rejected
