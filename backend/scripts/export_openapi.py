"""Writes the API's OpenAPI schema to a file. No running server needed.

    uv run python scripts/export_openapi.py ../frontend/openapi.json

The frontend's typed client is generated from that file.
"""

import argparse
import json
import pathlib

from utility_driven_rag_agent import api


def main() -> None:
    """Exports the schema of the app exactly as production builds it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=pathlib.Path, help="File to write.")
    target: pathlib.Path = parser.parse_args().target

    schema = api.create_app().openapi()
    target.write_text(json.dumps(schema, indent=2) + "\n")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
