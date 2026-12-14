"""ModSecurity audit-log parser: a hand-written two-transaction sample, no download needed."""
from evals.modsec import attack_class, parse_audit

SAMPLE = """--aaa11111-A--
[01/Aug/2025:00:03:24 +0200] TX1 100.102.149.187 4709 100.115.127.60 80
--aaa11111-B--
GET /.env HTTP/1.1
Host: db67d3a.com
User-Agent: curl/8.0
Referer: http://x.example/

--aaa11111-F--
HTTP/1.1 404 Not Found
Content-Length: 1234
Content-Type: text/html

--aaa11111-H--
Message: Warning. Matched phrase ".env" [id "930130"] [msg "Restricted File Access Attempt"] [tag "attack-lfi"] [tag "OWASP_CRS/WEB_ATTACK/FILE_INJECTION"]
Apache-Error: [file "apache2_util.c"] ModSecurity: Warning. [id "930130"] [tag "attack-lfi"]

--aaa11111-Z--

--bbb22222-A--
[01/Aug/2025:23:59:59 -0100] TX2 100.64.0.9 5000 100.115.127.60 80
--bbb22222-B--
POST /index.php?id=1 HTTP/1.1
Host: db67d3a.com
User-Agent: sqlmap/1.7

--bbb22222-C--
a=1' OR '1'='1&b=2

--bbb22222-F--
HTTP/1.1 403 Forbidden
Transfer-Encoding: chunked

--bbb22222-H--
Message: Access denied [id "942100"] [msg "SQL Injection Attack Detected via libinjection"] [tag "attack-sqli"] [tag "OWASP_CRS/WEB_ATTACK/SQL_INJECTION"]

--bbb22222-Z--
"""


def test_parses_a_get_with_headers_status_and_rule_info():
    a, _ = list(parse_audit(SAMPLE))
    assert a["request_id"] == "TX1" and a["src_ip"] == "100.102.149.187"
    assert a["method"] == "GET" and a["path"] == "/.env" and a["protocol"] == "HTTP/1.1"
    assert a["host"] == "db67d3a.com" and a["user_agent"] == "curl/8.0" and a["referer"] == "http://x.example/"
    assert a["status"] == 404 and a["bytes"] == 1234 and a["body"] is None
    assert a["rule_ids"] == ["930130"] and "attack-lfi" in a["tags"]
    assert a["ts"].isoformat() == "2025-07-31T22:03:24+00:00"          # +0200 -> UTC


def test_parses_a_post_body_and_normalises_the_timezone():
    _, b = list(parse_audit(SAMPLE))
    assert b["method"] == "POST" and b["path"] == "/index.php?id=1" and b["body"] == "a=1' OR '1'='1&b=2"
    assert b["status"] == 403 and b["bytes"] is None                      # chunked: no length
    assert b["ts"].isoformat() == "2025-08-02T00:59:59+00:00"           # -0100 -> UTC


def test_attack_class_from_crs_tags():
    assert attack_class(["attack-sqli", "OWASP_CRS/WEB_ATTACK/SQL_INJECTION"]) == "sqli"
    assert attack_class(["attack-xss"]) == "xss"
    assert attack_class(["attack-lfi", "OWASP_CRS/WEB_ATTACK/FILE_INJECTION"]) == "file_probe"
    assert attack_class(["attack-injection-php"]) == "php_injection"
    assert attack_class(["attack-rce"]) == "command_injection"
    assert attack_class([], ["444444"]) == "bad_bot"
    assert attack_class([]) == "other"


def test_a_truncated_or_garbled_transaction_is_skipped_not_fatal():
    broken = "--zzz-A--\nnot a header line\n--zzz-B--\n\n--zzz-Z--\n" + SAMPLE
    assert [t["request_id"] for t in parse_audit(broken)] == ["TX1", "TX2"]
