"""Command line entry point."""

import sys

from csvreport.report import generate_report, load_rows, save_report, summarise


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    src = args[0] if args else input("CSV file (prompt): ")
    text = generate_report(summarise(load_rows(src)))
    save_report(text, src + ".report.txt")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
