"""Passive, read-only checks on a company's own domain.

DNS, security headers and TLS: no payloads, no port scans, verified TLS, short timeouts.
"""
import ipaddress
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import dns.resolver

TIMEOUT = 10
SECURITY_HEADERS = [
    "Strict-Transport-Security", "Content-Security-Policy", "X-Frame-Options",
    "X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy",
]


class LookupFailed(Exception):
    pass


def _public_resolver() -> dns.resolver.Resolver:
    r = dns.resolver.Resolver(configure=False)
    r.nameservers = ["1.1.1.1", "8.8.8.8"]
    return r


HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")
MAX_EXTERNAL_CHARS = 300


def normalize_domain(domain: str) -> str | None:
    """Lowercase IDNA hostname, or None if it is not a plain hostname."""
    try:
        d = domain.strip().lower().rstrip(".").encode("idna").decode()
    except UnicodeError:
        return None
    return d if HOSTNAME_RE.match(d) else None


def clean(value: str) -> str:
    """Make an externally sourced string safe to show the model: one line, no control chars, bounded."""
    one_line = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value)).strip()
    return one_line[:MAX_EXTERNAL_CHARS] + ("..." if len(one_line) > MAX_EXTERNAL_CHARS else "")


def is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    return all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


REAL_ANSWERS = (ssl.SSLError, ConnectionRefusedError)  # a refused connection or a TLS failure: retrying changes nothing


def retry(fn, tries: int = 2, wait: float = 1.0, give_up_on: tuple = ()):
    """Call fn(); on an error, wait (doubling each time) and try again, then raise. For flaky network calls.
    Errors in give_up_on are real answers (a refused connection, a bad certificate), so they are raised at once;
    urllib wraps the real error as .reason, so that is checked too."""
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1 or isinstance(e, give_up_on) or isinstance(getattr(e, "reason", None), give_up_on):
                raise
            time.sleep(wait * 2 ** i)


def same_site(url: str, domain: str) -> bool:
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and (host == domain or host == f"www.{domain}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)


def _txt(name: str) -> list[str]:
    """TXT records for name. [] means the record truly does not exist; LookupFailed means we could not tell.

    Large TXT answers (e.g. big SPF records) break on some home routers, so fall back to public resolvers.
    """
    absent_votes = 0
    for resolver in (dns.resolver.get_default_resolver(), _public_resolver()):
        try:
            answers = resolver.resolve(name, "TXT", lifetime=TIMEOUT / 2)
            return [b"".join(r.strings).decode(errors="replace") for r in answers]
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            absent_votes += 1  # absence must be confirmed by a second resolver before we report it
        except Exception:
            continue
    if absent_votes == 2:
        return []
    raise LookupFailed(name)


def email_check(domain: str) -> dict:
    try:
        spf = next((t for t in _txt(domain) if t.lower().startswith("v=spf1")), None)
        dmarc = next((t for t in _txt(f"_dmarc.{domain}") if t.lower().startswith("v=dmarc1")), None)
    except LookupFailed as e:
        return {"spf": None, "dmarc": None, "error": f"DNS lookup failed for {e}"}
    return {"spf": spf, "dmarc": dmarc}


def tls_check(domain: str) -> dict:
    if not is_public_host(domain):
        return {"https": False, "error": "domain does not resolve to a public address"}
    def handshake():
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, 443), timeout=TIMEOUT) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as tls:
                cert = tls.getpeercert()
                expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), timezone.utc)
                days = (expires - datetime.now(timezone.utc)).days
                return {"https": True, "protocol": tls.version(), "days_left": days, "error": None}
    try:
        return retry(handshake, give_up_on=REAL_ANSWERS)
    except ssl.SSLCertVerificationError as e:
        return {"https": True, "protocol": None, "days_left": None, "error": f"certificate invalid: {e.verify_message}"}
    except Exception as e:
        return {"https": False, "error": type(e).__name__}


def _head(url: str) -> tuple[int, dict]:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "verity-passive-check"})
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:
            return resp.status, dict(resp.headers)
    except urllib.error.HTTPError as e:  # includes 3xx, since redirects are not followed
        return e.code, dict(e.headers)


def headers_check(domain: str) -> dict:
    """One HEAD to https://domain/, plus at most one redirect that stays on the company's own site."""
    if not is_public_host(domain):
        return {"status": None, "present": [], "missing": []}
    try:
        status, hdrs = retry(lambda: _head(f"https://{domain}/"), give_up_on=REAL_ANSWERS)
        location = hdrs.get("Location") or hdrs.get("location")
        if 300 <= status < 400 and location:
            nxt = urllib.parse.urljoin(f"https://{domain}/", location)
            host = urllib.parse.urlsplit(nxt).hostname or ""
            if same_site(nxt, domain) and is_public_host(host):
                status, hdrs = retry(lambda: _head(nxt), give_up_on=REAL_ANSWERS)
    except Exception:
        return {"status": None, "present": [], "missing": []}
    got = {k.lower(): v for k, v in hdrs.items()}
    present = [h for h in SECURITY_HEADERS if h.lower() in got]
    # Only a header value with a version number counts (e.g. "nginx/1.18.0", "PHP/7.4.3"); "nginx" alone is fine.
    disclosed = [f"{h}: {got[h.lower()]}" for h in ("Server", "X-Powered-By")
                 if re.search(r"\d+\.\d+", got.get(h.lower(), ""))]
    return {"status": status, "present": present, "missing": [h for h in SECURITY_HEADERS if h not in present],
            "disclosed": disclosed}


NOT_ASSESSED = "NOT ASSESSED"  # prefix decided by our code from structured results, never from external text
DEFINITIVE_TLS_ERRORS = {"ConnectionRefusedError"}  # port 443 actively refused = real evidence of no HTTPS


def format_email(d: dict) -> str:
    if d.get("error"):
        return f"{NOT_ASSESSED}: email security check failed ({clean(d['error'])}); SPF/DMARC status unknown"
    dmarc = d.get("dmarc")
    spf = d.get("spf")
    lines = [f"SPF record: {clean(spf) if spf else 'none found'}", f"DMARC record: {clean(dmarc) if dmarc else 'none found'}"]
    if dmarc:
        policy = next((p.strip() for p in dmarc.split(";") if p.strip().lower().startswith("p=")), "p=missing")
        lines.append(f"DMARC policy: {clean(policy).lower()}")
    return "\n".join(lines)


def format_tls(d: dict) -> str:
    if not d.get("https"):
        if d.get("error") not in DEFINITIVE_TLS_ERRORS:
            return f"{NOT_ASSESSED}: TLS check could not complete ({clean(d.get('error'))}); HTTPS status unknown"
        return "HTTPS: not available (port 443 refused the connection)"
    if d.get("error"):
        return f"HTTPS: available\nCertificate: {clean(d['error'])}"
    return f"HTTPS: available\nProtocol: {d['protocol']}\nCertificate expires in: {d['days_left']} days"


def format_headers(d: dict) -> str:
    if d.get("status") is None:
        return f"{NOT_ASSESSED}: homepage unreachable; security headers unknown"
    out = (f"Status: {d['status']}\nPresent: {', '.join(d['present']) or 'none'}\n"
           f"Missing: {', '.join(d['missing']) or 'none'}")
    for line in d.get("disclosed", []):
        out += f"\nSoftware version disclosed: {clean(line)}"
    return out


_SQL_DUMP = re.compile(r"CREATE TABLE|INSERT INTO|-- MySQL dump|PostgreSQL database dump", re.I)
# The body must look like the real file; a 200 with an HTML error page or SPA shell is not an exposure.
EXPOSURE_PATHS = {
    "/.env": lambda body: bool(re.match(r"\s*(#.*\n\s*)*[A-Za-z_][A-Za-z0-9_]*\s*=", body)),
    "/.git/HEAD": lambda body: body.startswith("ref: refs/"),
    # More sensitive files, each with a content check.
    "/.git/config": lambda body: "[core]" in body,
    "/backup.sql": lambda body: bool(_SQL_DUMP.search(body)),
    "/database.sql": lambda body: bool(_SQL_DUMP.search(body)),
    "/wp-config.php": lambda body: "DB_PASSWORD" in body or "DB_NAME" in body,
    "/config.php": lambda body: body.lstrip().startswith("<?php"),
    "/.htaccess": lambda body: bool(re.search(r"RewriteEngine|Deny from|Require all|AuthType", body)),
}


def exposure_check(domain: str) -> dict:
    """ACTIVE check (run only after the owner confirms): are well-known secret files downloadable?
    One GET per path, no redirects, first 2 KB only, content must match the file type."""
    if not is_public_host(domain):
        return {"error": "domain does not resolve to a public address"}
    out = {}
    for path, looks_right in EXPOSURE_PATHS.items():
        req = urllib.request.Request(f"https://{domain}{path}", headers={"User-Agent": "verity-exposure-check"})
        try:
            with opener.open(req, timeout=TIMEOUT) as resp:
                body = resp.read(2048).decode(errors="replace")
                out[path] = 200 if looks_right(body) else "200-not-the-file"
        except urllib.error.HTTPError as e:
            out[path] = e.code
        except Exception:
            out[path] = "error"
    return out


def format_exposure(d: dict) -> str:
    if d.get("error"):
        return f"{NOT_ASSESSED}: exposure check failed ({clean(d['error'])})"
    lines = []
    for path, status in d.items():
        if status == 200:
            lines.append(f"{path}: publicly accessible (file contents returned)")
        elif status == "error":
            lines.append(f"{path}: could not be checked")
        else:
            lines.append(f"{path}: not accessible ({status})")
    return "\n".join(lines)
