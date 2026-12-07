from verity import check


def test_check_reports_each_item_and_fails_when_endpoint_is_down(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:9/v1")  # nothing listens on port 9
    results = check.run_checks(live=True, root=tmp_path)  # tmp_path has no .env and no eval cases
    text = "\n".join(t for _, t in results)
    assert ".env missing" in text and "no eval cases" in text
    assert "not reachable" in text and "skipped the model call" in text
    assert not all(ok for ok, _ in results)


def test_check_passes_on_this_repo_with_a_working_endpoint(monkeypatch):
    monkeypatch.setattr(check, "_endpoint", lambda: (True, "endpoint ok"))
    results = check.run_checks(live=False)
    assert all(ok for ok, _ in results), results


def test_endpoint_refuses_non_http_urls_and_hides_credentials(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "file:///etc/passwd")
    ok, text = check._endpoint()
    assert not ok and "http" in text and "passwd" not in text
    monkeypatch.setenv("OPENAI_BASE_URL", "http://user:hunter2@127.0.0.1:9/sk-pathkey/v1?key=sk-secret")
    ok, text = check._endpoint()
    assert not ok and "127.0.0.1:9" in text
    assert not any(x in text for x in ("hunter2", "sk-secret", "sk-pathkey"))


def test_model_call_failure_does_not_echo_the_error_text(monkeypatch):
    class Boom(Exception):
        status_code = 401

    class Bad:
        def complete(self, *a):
            raise Boom("Incorrect API key provided: sk-live-123456")
    monkeypatch.setattr("verity.agent.llm.OpenAICompatModel", lambda: Bad())
    ok, text = check._one_call()
    assert not ok and "sk-live" not in text and "HTTP 401" in text
