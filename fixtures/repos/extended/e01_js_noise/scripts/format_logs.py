"""Pure helper that reformats pipe-delimited log strings (no I/O)."""


def format_log_line(raw: str) -> str:
    """Turn 'ts|level|source|message' into a readable line.

    Lines that do not have four fields are returned stripped, unchanged.
    """
    parts = raw.strip().split("|", 3)
    if len(parts) != 4:
        return raw.strip()
    ts, level, source, message = parts
    date, _, clock = ts.rstrip("Z").partition("T")
    return f"[{level.upper():<5}] {date} {clock} {source}: {message}"


def format_logs(text: str) -> str:
    """Format every non-empty line of a multi-line log string."""
    return "\n".join(format_log_line(line) for line in text.splitlines() if line.strip())


if __name__ == "__main__":
    print(format_logs("2026-01-01T10:00:00Z|INFO|agent|started"))
