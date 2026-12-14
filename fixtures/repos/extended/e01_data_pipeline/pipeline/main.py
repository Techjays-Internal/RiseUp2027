"""Run the pipeline: CSV -> enrich -> JSON."""

import sys

from pipeline.enrich import enrich_rows
from pipeline.reader import read_rows
from pipeline.writer import write_json


def run(src: str, dst: str) -> int:
    rows = enrich_rows(read_rows(src))
    write_json(rows, dst)
    return len(rows)


if __name__ == "__main__":
    count = run(sys.argv[1], sys.argv[2])
    print(f"wrote {count} rows")
