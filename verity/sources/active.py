"""ACTIVE probes: SQL injection, XSS, path traversal and an open-port check.

Runs only on the company's own domain and only after the owner says yes (same permission as the exposed-files
check). Each probe is one ordinary GET or TCP connect; nothing is written, guessed or brute-forced.

Each probe has a guard that stops a false finding:
- SQL injection: an error word counts only if it is NOT already on the normal page (many pages say "MySQL").
- Directory traversal: needs real /etc/passwd content ("root:x:0:0"); words like "localhost" match any page.
- Sensitive files: passive.EXPOSURE_PATHS checks file content (single-page sites answer 200 to any path).
- A login page answering 200 is not an authentication bypass, so that is not probed.
- Version disclosure is check_http_headers' job; certificates are check_tls's.
"""
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from verity.sources.passive import clean, opener  # no redirects (stay on the company's host); certificates verified

HEADERS = {"User-Agent": "verity-active-check (owner-approved)"}
TIMEOUT = 5


def _get(url: str) -> str:
    try:
        with opener.open(urllib.request.Request(url, headers=HEADERS), timeout=TIMEOUT) as r:
            return r.read(200_000).decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.read(200_000).decode(errors="replace") if e.fp else ""
    except Exception:
        return ""


def check_sql_injection(url: str) -> str | None:
    """Check for SQL injection vulnerabilities"""
    payloads = ["'", "\"", "1' OR '1'='1", "1\" OR \"1\"=\"1"]
    sql_errors = ["sql syntax", "mysql", "oracle", "postgresql", "sqlite",
                  "sql server", "microsoft ole db", "odbc", "jdbc"]
    baseline = _get(f"{url}?id=1").lower()  # words already on the normal page don't count
    for payload in payloads:
        content = _get(f"{url}?id={urllib.request.quote(payload)}").lower()
        new = [e for e in sql_errors if e in content and e not in baseline]
        if new:
            return f"SQL injection probe (?id={payload}): database error text appeared: {', '.join(new)}"
    return None


def check_xss_vulnerability(url: str) -> str | None:
    """Check for XSS vulnerabilities"""
    payloads = ["<script>alert('xss')</script>", "javascript:alert('xss')", "<img src=x onerror=alert('xss')>"]
    for payload in payloads:
        if payload in _get(f"{url}?search={urllib.request.quote(payload)}"):
            return f"XSS probe (?search=): payload reflected unescaped: {payload}"
    return None


def check_directory_traversal(url: str) -> str | None:
    """Check for directory traversal vulnerabilities"""
    payloads = ["../../../../etc/passwd", "..%2f..%2f..%2f..%2fetc%2fpasswd", "/etc/passwd"]
    for payload in payloads:
        if "root:x:0:0" in _get(f"{url}?file={payload}"):  # real passwd content only
            return f"Directory traversal probe (?file={payload}): system file contents returned (root:x:0:0)"
    return None


PORTS = {21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 80: "HTTP", 443: "HTTPS", 3306: "MySQL",
         3389: "Remote Desktop", 5432: "PostgreSQL", 8080: "HTTP-alt", 8443: "HTTPS-alt"}
RISKY = {21, 23, 3306, 3389, 5432}  # plaintext logins, databases and remote desktop should not face the internet


def scan_ports(host: str) -> list[int]:
    """Simple port scanner over a short list of common ports, in parallel."""
    def is_open(port):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            return port if s.connect_ex((host, port)) == 0 else None
    with ThreadPoolExecutor(max_workers=len(PORTS)) as pool:
        return sorted(p for p in pool.map(is_open, PORTS) if p)


def run(domain: str) -> list[str]:
    """All probes; one line each. Caller has already checked ownership and that the host is public."""
    url = f"https://{domain}/"
    lines = []
    for name, check in (("SQL injection", check_sql_injection), ("XSS", check_xss_vulnerability),
                        ("Directory traversal", check_directory_traversal)):
        try:
            lines.append(clean(check(url) or f"{name} probe: no sign of it"))
        except Exception:
            lines.append(f"{name} probe: could not be checked")
    try:
        ports = scan_ports(domain)
        lines.append("Open ports: " + (", ".join(f"{p} ({PORTS[p]})" for p in ports) or "none of the common ones"))
        lines += [f"Risky service port open: {p} ({PORTS[p]})" for p in ports if p in RISKY]
    except Exception:
        lines.append("Port check: could not be checked")
    return lines
