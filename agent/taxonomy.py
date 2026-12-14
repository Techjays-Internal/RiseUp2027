"""Attack classes Sherlog reports on, with the keywords used to recognise them in free text.

Shared by the agent prompt and the eval graders. Free-text `attack_types` in a report are
mapped to these classes by keyword, so graders do not depend on exact wording.
"""
from __future__ import annotations

CLASSES: dict[str, dict] = {
    "sqli": {
        "capec": "CAPEC-66",
        "name": "SQL Injection",
        "keywords": ["sql injection", "sqli", "capec-66", "sql"],
    },
    "xss": {
        "capec": "CAPEC-63",
        "name": "Cross-Site Scripting",
        "keywords": ["xss", "cross-site scripting", "cross site scripting", "capec-63", "script injection"],
    },
    "path_traversal": {
        "capec": "CAPEC-126",
        "name": "Path Traversal / File Inclusion",
        "keywords": ["traversal", "capec-126", "file inclusion", "lfi", "local file", "directory"],
    },
    "scanning": {
        "capec": "CAPEC-310",
        "name": "Scanning for Vulnerable Software",
        "keywords": ["scan", "probe", "probing", "reconnaissance", "capec-310", "nmap", "enumeration"],
    },
}


def classify(text: str) -> set[str]:
    """Map free text (an attack_types entry or technique string) to class keys."""
    t = text.lower()
    return {k for k, v in CLASSES.items() if any(kw in t for kw in v["keywords"])}
