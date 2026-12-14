from scripts.format_logs import format_log_line, format_logs


def test_formats_line():
    raw = "2026-01-01T10:00:00Z|INFO|agent|started"
    assert format_log_line(raw) == "[INFO ] 2026-01-01 10:00:00 agent: started"


def test_malformed_line_is_stripped():
    assert format_log_line("  not a log  ") == "not a log"


def test_multiline_skips_blanks():
    text = "2026-01-01T10:00:00Z|warn|db|slow\n\n2026-01-01T10:00:01Z|error|db|down\n"
    assert format_logs(text).splitlines() == [
        "[WARN ] 2026-01-01 10:00:00 db: slow",
        "[ERROR] 2026-01-01 10:00:01 db: down",
    ]
