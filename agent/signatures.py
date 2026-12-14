"""Our own detection rules. Written from attack knowledge, not derived from dataset labels.

A rule hit is a lead, not a verdict: a blog search for "union select" matches too. The agent
is expected to look at the context (which field, which parameter, who sent it) before deciding.
"""
from __future__ import annotations

import re
import urllib.parse as up
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    name: str
    cls: str  # key in agent.taxonomy.CLASSES
    rx: re.Pattern
    note: str


def _r(p: str) -> re.Pattern:
    return re.compile(p, re.I)


RULES: list[Rule] = [
    Rule("sqli_union_select", "sqli", _r(r"union\s+(all\s+)?select"), "UNION-based extraction"),
    Rule("sqli_tautology", "sqli", _r(r"('|\")\s*or\s*('|\"|\d)|\bor\s+\d+\s*=\s*\d+|\band\s+\d+\s*=\s*\d+"), "boolean tautology"),
    Rule("sqli_time_based", "sqli", _r(r"sleep\s*\(|benchmark\s*\(|waitfor\s+delay|pg_sleep"), "time-based blind"),
    Rule("sqli_schema", "sqli", _r(r"information_schema|sysobjects|@@version|load_file\s*\("), "schema/version probing"),
    Rule("sqli_stacked", "sqli", _r(r";\s*(drop|insert|update|delete|select)\s"), "stacked query"),
    Rule("sqli_comment_tail", "sqli", _r(r"'\s*(--|#|/\*)"), "quote followed by SQL comment"),
    Rule("xss_script_tag", "xss", _r(r"<\s*script|</\s*script"), "script tag"),
    Rule("xss_event_handler", "xss", _r(r"\bon(error|load|mouseover|focus|click)\s*="), "inline event handler"),
    Rule("xss_js_uri", "xss", _r(r"javascript\s*:"), "javascript: URI"),
    Rule("traversal_dotdot", "path_traversal", _r(r"\.\.[/\\]"), "../ or ..\\ sequence"),
    Rule("traversal_sensitive_file", "path_traversal", _r(r"/etc/(passwd|shadow)|win\.ini|boot\.ini|wp-config"), "sensitive file target"),
    Rule("traversal_null_byte", "path_traversal", _r(r"%00|\x00"), "null-byte truncation"),
    Rule("scanner_user_agent", "scanning", _r(r"nmap|nikto|sqlmap|dirbuster|masscan|acunetix|wpscan|gobuster|nessus|zgrab"), "known scanner user agent"),
    Rule("scanner_probe_path", "scanning", _r(r"nmaplowercheck|/\.git/|/\.svn/|/\.env\b|phpmyadmin|/cfide/|/\.ds_store|/server-status|/manager/html"), "known probe path"),
    Rule("cmd_injection", "scanning", _r(r";\s*(cat|ls|id|wget|curl|nc)\b|\$\(|`[^`]+`|\|\s*(cat|id|ls)\b"), "shell metacharacters"),
]


def decode_all(s: str | None) -> str:
    """Decode up to 3 URL layers so double-encoded payloads are visible to the rules."""
    s = s or ""
    for _ in range(3):
        n = up.unquote_plus(s)
        if n == s:
            break
        s = n
    return s


def match_row(path: str | None, user_agent: str | None, referer: str | None, body: str | None) -> list[Rule]:
    hits: list[Rule] = []
    fields = {"path": decode_all(path), "user_agent": decode_all(user_agent),
              "referer": decode_all(referer), "body": decode_all(body)}
    blob = " \n ".join(fields.values())
    for rule in RULES:
        if rule.name == "scanner_user_agent":
            if rule.rx.search(fields["user_agent"]):
                hits.append(rule)
        elif rule.rx.search(blob):
            hits.append(rule)
    return hits
