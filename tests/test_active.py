"""The guards that stop the probes from flagging ordinary sites."""
from verity.sources import active


def test_sql_error_word_already_on_the_page_is_not_a_finding(monkeypatch):
    monkeypatch.setattr(active, "_get", lambda url: "We host on MySQL and PostgreSQL. Welcome!")
    assert active.check_sql_injection("https://x.example/") is None


def test_sql_error_that_appears_only_for_the_probe_is_a_finding(monkeypatch):
    monkeypatch.setattr(active, "_get", lambda url: "Welcome" if url.endswith("id=1") else "You have an error in your SQL syntax")
    assert "database error text appeared: sql syntax" in active.check_sql_injection("https://x.example/")


def test_traversal_needs_real_passwd_content(monkeypatch):
    monkeypatch.setattr(active, "_get", lambda url: "Runs on Windows and localhost dev servers")
    assert active.check_directory_traversal("https://x.example/") is None
    monkeypatch.setattr(active, "_get", lambda url: "root:x:0:0:root:/root:/bin/bash")
    assert "system file contents returned" in active.check_directory_traversal("https://x.example/")


def test_escaped_reflection_is_not_xss(monkeypatch):
    monkeypatch.setattr(active, "_get", lambda url: "You searched for &lt;script&gt;alert('xss')&lt;/script&gt;")
    assert active.check_xss_vulnerability("https://x.example/") is None
