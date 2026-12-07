"""Parse and format data sizes."""

FACTORS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}


def parse_size(text):
    text = text.strip().upper()
    for unit in ("GB", "MB", "KB", "B"):
        if text.endswith(unit):
            number = text[: -len(unit)].strip()
            return int(float(number) * FACTORS[unit])
    raise ValueError(f"unknown unit in {text!r}")


def human(n):
    for unit in ("GB", "MB", "KB"):
        if n >= FACTORS[unit]:
            return f"{n / FACTORS[unit]:.1f}{unit}"
    return f"{n}B"


def fits(sizes, limit):
    return sum(parse_size(s) for s in sizes) <= parse_size(limit)
