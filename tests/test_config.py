import logging

import pytest

import forkcast.__main__ as main_module
from forkcast import config
from forkcast.config import Settings, load_settings
from forkcast.server import MAX_WS_MESSAGE_BYTES

ENV = [
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "FDC_API_KEY",
    "FORKCAST_LIVE_MODEL",
    "FORKCAST_DB",
    "FORKCAST_ALLOWED_HOSTS",
    "FORKCAST_LOG_TRANSCRIPTS",
    "FORKCAST_ACCESS_TOKEN",
    "FORKCAST_LOG_FORMAT",
    "FORKCAST_HOST",
    "FORKCAST_PORT",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    # Settings come only from the variables each test sets: no dotenv file, no shell leftovers.
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: False)
    for name in ENV:
        monkeypatch.delenv(name, raising=False)


def test_defaults():
    s = load_settings()
    assert s.gemini_api_key is None
    assert s.fdc_api_key == "DEMO_KEY"
    assert s.live_model == "gemini-4-live"
    assert s.allowed_hosts == ("localhost", "127.0.0.1")
    assert s.log_transcripts is False
    assert s.access_token is None
    assert s.log_format == "text"


def test_default_allowed_hosts_are_local_only():
    assert Settings(gemini_api_key=None).allowed_hosts == ("localhost", "127.0.0.1")


def test_extra_allowed_hosts(monkeypatch):
    monkeypatch.setenv("FORKCAST_ALLOWED_HOSTS", " forkcast.example.com , ,tunnel.test")
    assert load_settings().allowed_hosts == ("localhost", "127.0.0.1", "forkcast.example.com", "tunnel.test")


def test_transcript_logging_is_off_unless_asked(monkeypatch):
    assert load_settings().log_transcripts is False
    monkeypatch.setenv("FORKCAST_LOG_TRANSCRIPTS", "1")
    assert load_settings().log_transcripts is True


def test_access_token(monkeypatch):
    monkeypatch.setenv("FORKCAST_ACCESS_TOKEN", "  s3cret-token ")
    assert load_settings().access_token == "s3cret-token"
    monkeypatch.setenv("FORKCAST_ACCESS_TOKEN", "   ")
    assert load_settings().access_token is None


def test_log_format(monkeypatch):
    monkeypatch.setenv("FORKCAST_LOG_FORMAT", "JSON")
    assert load_settings().log_format == "json"
    monkeypatch.setenv("FORKCAST_LOG_FORMAT", "xml")
    with pytest.raises(ValueError, match="FORKCAST_LOG_FORMAT"):
        load_settings()


# --- python -m forkcast ----------------------------------------------------------


@pytest.fixture
def uvicorn_run(monkeypatch):
    calls = []
    monkeypatch.setattr(main_module.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    monkeypatch.setattr(main_module, "create_app", lambda settings: ("app for", settings))
    return calls


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1", "127.0.0.2"])
def test_main_binds_loopback_without_a_token(monkeypatch, uvicorn_run, host):
    monkeypatch.setenv("FORKCAST_HOST", host)
    monkeypatch.setenv("FORKCAST_PORT", "8123")
    main_module.main()
    [(app, kw)] = uvicorn_run
    assert app[0] == "app for"
    assert kw["host"] == host
    assert kw["port"] == 8123
    assert kw["ws_max_size"] == MAX_WS_MESSAGE_BYTES


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "::", "forkcast.example.com"])
def test_main_refuses_a_public_bind_without_a_token(monkeypatch, uvicorn_run, host):
    monkeypatch.setenv("FORKCAST_HOST", host)
    with pytest.raises(SystemExit) as exc:
        main_module.main()
    assert "FORKCAST_ACCESS_TOKEN" in str(exc.value)
    assert uvicorn_run == []


def test_main_binds_publicly_with_a_token(monkeypatch, uvicorn_run):
    monkeypatch.setenv("FORKCAST_HOST", "0.0.0.0")
    monkeypatch.setenv("FORKCAST_ACCESS_TOKEN", "s3cret-token")
    main_module.main()
    [(_, kw)] = uvicorn_run
    assert kw["host"] == "0.0.0.0"


def test_main_defaults_to_loopback(uvicorn_run):
    main_module.main()
    [(_, kw)] = uvicorn_run
    assert kw["host"] == "127.0.0.1"
    assert kw["port"] == 8000


# --- secrets stay out of the access log -------------------------------------------


def access_record(path: str) -> logging.LogRecord:
    # The shape of uvicorn's access record: '%s - "%s %s HTTP/%s" %d' with the path at index 2.
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:52100", "GET", path, "1.1", 200),
        None,
    )


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        ("/?token=s3cret", "/?token=REDACTED"),
        ("/api/today?user=u-0123abcd&x=1", "/api/today?user=REDACTED&x=1"),
        ("/x?api_key=AIza123&key=k2&keep=me", "/x?api_key=REDACTED&key=REDACTED&keep=me"),
        ("/x?Token=s3cret", "/x?Token=REDACTED"),
        ("/x?token", "/x?token"),
        ("/static/app.js", "/static/app.js"),
        ("/x?monkey=1", "/x?monkey=1"),
    ],
)
def test_access_log_filter_redacts_secret_query_values(path, logged):
    record = access_record(path)
    assert main_module.RedactQueryFilter().filter(record) is True
    assert record.args[2] == logged
    assert record.getMessage() == f'127.0.0.1:52100 - "GET {logged} HTTP/1.1" 200'


def test_access_log_filter_leaves_other_records_alone():
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "plain %s", ("text",), None)
    assert main_module.RedactQueryFilter().filter(record) is True
    assert record.getMessage() == "plain text"


def test_main_puts_the_filter_on_the_access_log(uvicorn_run):
    main_module.main()
    [(_, kw)] = uvicorn_run
    config = kw["log_config"]
    [name] = config["loggers"]["uvicorn.access"]["filters"]
    assert config["filters"][name]["()"] is main_module.RedactQueryFilter
    # uvicorn applies it with dictConfig; check that works and the filter ends up on the logger
    import logging.config

    access = logging.getLogger("uvicorn.access")
    saved = (access.filters[:], access.handlers[:], access.level, access.propagate)
    try:
        logging.config.dictConfig(config)
        assert any(isinstance(f, main_module.RedactQueryFilter) for f in access.filters)
    finally:
        access.filters[:], access.handlers[:] = saved[0], saved[1]
        access.setLevel(saved[2])
        access.propagate = saved[3]


def test_json_log_format_also_formats_uvicorn_logs():
    from forkcast.__main__ import uvicorn_log_config

    config = uvicorn_log_config("json")
    for name in ("default", "access"):
        assert config["formatters"][name] == {"()": "forkcast.telemetry.JsonFormatter"}
    assert config["loggers"]["uvicorn.access"]["filters"] == ["redact_query"]
    assert uvicorn_log_config("text")["formatters"]["default"] != {"()": "forkcast.telemetry.JsonFormatter"}
