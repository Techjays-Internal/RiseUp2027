"""Short attack references the model fetches with `lookup_attack_pattern`, so the system prompt stays small.

Hand-written, kept brief and factual. The rule names are read from signatures.RULES so they cannot drift.
"""
from __future__ import annotations

from agent.signatures import RULES
from agent.taxonomy import CLASSES

REFERENCES: dict[str, dict[str, list[str] | str]] = {
    "sqli": {
        "what": "Input crafted to change a database query: extract data, bypass logins, or probe the schema.",
        "looks_like": [
            "UNION SELECT, OR 1=1, quote then -- or # (comment tail), sleep()/benchmark() for blind timing",
            "information_schema, @@version, load_file(): probing what the database is",
            "payloads in query parameters, form bodies, cookies or headers; often URL- or double-URL-encoded",
        ],
        "benign_lookalikes": [
            "a blog or forum search for the words 'union select' or 'or 1=1' from an ordinary visitor",
            "SQL tutorial pages and code snippets posted to a documentation site",
        ],
        "campaign_evidence": "decoded SQL in a parameter that is not free text, repeated from one source, often with "
                             "mutating variants; error-status responses or timing differences show it is being tried",
    },
    "xss": {
        "what": "Script or HTML injected so it runs in another user's browser.",
        "looks_like": [
            "<script> tags, inline handlers (onerror=, onload=), javascript: URIs",
            "payloads reflected in search, comment or redirect parameters; entity- or URL-encoded to dodge filters",
        ],
        "benign_lookalikes": [
            "rich-text editors and CMS saves that legitimately submit HTML to an authenticated endpoint",
            "a developer testing their own site",
        ],
        "campaign_evidence": "decoded script payload aimed at parameters that echo input, from the same source, "
                             "with variants that try different tags or encodings",
    },
    "path_traversal": {
        "what": "Path sequences that try to read files outside the web root, or include a file the server should not.",
        "looks_like": [
            "../ or ..\\ chains, often encoded (%2e%2e%2f, double-encoded, overlong)",
            "targets such as /etc/passwd, win.ini, wp-config; %00 null-byte tricks to cut an extension",
        ],
        "benign_lookalikes": [
            "relative links or file-manager tools that contain a single ../ in a normal path",
        ],
        "campaign_evidence": "several traversal depths or encodings aimed at the same parameter, or a sensitive "
                             "file name as the target; 200 responses with large bodies are especially serious",
    },
    "scanning": {
        "what": "Automated probing for vulnerable software, exposed files or admin panels, or command injection.",
        "looks_like": [
            "known scanner user agents (nmap, nikto, sqlmap, gobuster, wpscan and others)",
            "many requests to paths that do not exist (404 bursts), /.git/, /.env, phpmyadmin, /server-status",
            "shell metacharacters (; cat, $(...), backticks) in parameters",
        ],
        "benign_lookalikes": [
            "uptime monitors and health checks hitting a fixed path on a schedule",
            "search-engine crawlers and link checkers: many requests, but real paths and honest user agents",
            "a crawler-like visitor browsing many pages with normal status codes",
        ],
        "campaign_evidence": "a burst of distinct missing or sensitive paths from one source, a scanner signature, "
                             "or a probe path hit by several sources; high volume alone is not evidence",
    },
}


def lookup(attack_class: str) -> dict:
    ref = REFERENCES[attack_class]
    meta = CLASSES[attack_class]
    return {
        "class": attack_class, "capec": f"{meta['capec']} {meta['name']}", **ref,
        "sherlog_rules": [{"rule": r.name, "detects": r.note} for r in RULES if r.cls == attack_class],
        "reminder": "A rule hit is a lead, not proof. Check the parameter, the sender and how often it repeats.",
    }
